"""Read only Session controls and a user-selected Puppetstring MIDI profile."""
import json,math,hashlib,re,copy
from pathlib import Path
from engine import uint,exact
from sessionmath import Expression,clamp

def extensions(path):
    known={}
    with path.open('rb') as f:
        if exact(f,8)!=b'TRNSRTS\0':raise ValueError('Expected classic INX or INP')
        f.seek(uint(f),1)
        if exact(f,8)!=b'TEX_SECT':raise ValueError('Texture header')
        count=uint(f)
        if count>16384:raise ValueError('Texture count')
        for _ in range(count):f.seek(uint(f)+1,1)
        if f.read(8)!=b'EXT_SECT':return known
        n=uint(f)
        if n>1024:raise ValueError('Extension count')
        for _ in range(n):
            size=uint(f)
            if size>4096:raise ValueError('Extension key length')
            k=exact(f,size).decode()
            size=uint(f)
            if k in ('com.inochi2d.inochi-session.bindings','com.inochi2d.inochi-session.animations'):
                if size>8000000:raise ValueError('Session extension length')
                known[k.split('.')[-1]]=json.loads(exact(f,size))
            else:f.seek(size,1)
    return known

def midi(path):
    if not path:return 39540,[]
    p=json.loads(Path(path).read_text(encoding='utf-8-sig'))
    m=p.get('midiInput',p)
    if not m.get('profiles'):raise ValueError('Choose Puppetstring user-preferences.json with MIDI profiles')
    events=m['profiles'][int(m.get('activeProfile',0))]['events']
    pads=[]
    for e in events:
        keys=e.get('keys',[]);values=e.get('values',[])
        if not (keys and len(values)==len(keys)+1 and e.get('blendShape')):continue
        for i,key in enumerate(keys):
            pads.append(dict(note=int(key),channel=str(e['blendShape']),value=float(values[i+1]),
                released=float(values[0]),mode='hold' if e.get('pressAndHold') else 'select' if len(keys)>1 else 'toggle'))
    return int(p.get('targetPort',39540)),pads

def varname(target):
    s='LP'+re.sub('[^A-Za-z0-9]','',target)
    return s if len(s)<=32 and len(s)>=4 and '_' not in target else s[:22]+hashlib.sha256(target.encode()).hexdigest()[:8]

def interpolate(x,keys,values):
    if x<=keys[0]:return values[0]
    for j,upper in enumerate(keys[1:]):
        if x<=upper:
            return values[j]+(values[j+1]-values[j])*(x-keys[j])/(upper-keys[j])
    return values[-1]

CUSTOM_LIMIT=100
HEAD_BONES={'BoneRotYaw':'Yaw','BoneRotPitch':'Pitch','BoneRotRoll':'Roll'}


def share_inputs(rules,links,clips,groups):
    """Share equal signal curves while retaining per-output smoothing in VTS."""
    separate={'ParamMouthOpenY','ParamMouthForm','ParamMouthWidth','ParamCheekPuff'}
    separate.update(key for group in groups for key in group)
    separate.update(lane['target'] for clip in clips for lane in clip['lanes'])
    owners={}
    for link in links:
        uid=link['OutputLive2D']
        q=rules[uid]
        if q['native'] or uid in separate or not ('source' in q or 'expression' in q):
            continue
        signature=json.dumps({k:v for k,v in q.items() if k not in ('input','dampen')},sort_keys=True)
        owner=owners.setdefault(signature,uid)
        if owner!=uid:
            q['sharedWith']=owner
            link['Input']=q['input']=rules[owner]['input']


def build(r,axes,vt,profile=None,options=None):
    options=options or {}
    ext=extensions(r.path);port,pads=midi(profile)
    byuuid={(r.params[a['source']]['uuid'],a['axis']):a for a in axes if a['source'] in r.params}
    rules={};ignored=[];clips=[];used=set()
    for b in ext.get('bindings',[]):
        a=byuuid.get((b.get('param'),b.get('axis',0)))
        label=b.get('name','?').strip('\0')
        if not a:ignored.append([label,'no exported axis']);continue
        uid=a['id']
        try:
            if uid in rules:raise ValueError('multiple drivers on one axis')
            if b['bindingType']=='ExpressionBinding':
                expr=b['expression'];fn=Expression(expr)
                used.update(fn.channels)
                rule={'expression':expr}
            elif b['bindingType']=='RatioBinding' and b.get('sourceName') and (
                    b.get('sourceType')=='Blendshape' or
                    (b.get('sourceType') in HEAD_BONES and b['sourceName'].lower()=='head')):
                src=b['sourceName']
                if b.get('sourceType') in HEAD_BONES:
                    src='@VMC.Head.'+HEAD_BONES[b['sourceType']]
                used.add(src)
                ir=list(map(float,b['inRange']));out=list(map(float,b['outRange']))
                if len(ir)!=2 or len(out)!=2 or ir[0]==ir[1]:raise ValueError('invalid range')
                rule=dict(source=src,inRange=ir,outRange=out,inverse=bool(b.get('inverse')))
            elif b['bindingType']=='RatioBinding' and not b.get('sourceName'):continue
            else:raise ValueError('unsupported source')
            rule.update(dampen=int(b.get('dampenLevel',0)))
            rules[uid]=rule
        except (ValueError,KeyError,IndexError,TypeError,RecursionError) as exc:
            ignored.append([label,str(exc)[:80]])
    for t in ext.get('animations',[]):
        if t.get('triggerType')!='Tracking':continue
        name=t.get('name');anim=r.j.get('animations',{}).get(name,{})
        if not anim or t.get('sourceType')!='Blendshape' or t.get('loop') or not t.get('sourceName'):
            ignored.append([name,'unsupported animation trigger']);continue
        lanes=[]
        for lane in anim.get('lanes',[]):
            a=byuuid.get((lane.get('uuid'),lane.get('target',0)))
            if not a or not lane.get('keyframes'):continue
            keys=[[float(k['frame']),float(k['value'])]for k in lane['keyframes']]
            lanes.append(dict(target=a['id'],keys=sorted(keys)))
            rules.setdefault(a['id'],dict(dampen=0))
        if lanes:
            used.add(t['sourceName'])
            clips.append(dict(channel=t['sourceName'],down=t.get('playThresholdDir')=='Down',
                    threshold=float(t.get('playThresholdValue',.5)),step=float(anim['timestep']),
                    length=int(anim['length']),lanes=lanes))
    if not rules:raise ValueError('No supported Session bindings. Export a standard VTube Studio rig instead.')
    native=copy.deepcopy(vt['ParameterSettings'])
    old={x['OutputLive2D']:x for x in native if x.get('OutputLive2D')}
    # Keep native tracking for compatible one-to-one inputs. Shared inputs and
    # extra axes get independent, zero-centred plugin channels.
    builtin={'ParamAngleX':'FaceAngleX','ParamAngleY':'FaceAngleY','ParamAngleZ':'FaceAngleZ',
             'ParamEyeLOpen':'EyeOpenLeft','ParamEyeROpen':'EyeOpenRight',
             'ParamBrowLY':'BrowLeftY','ParamBrowRY':'BrowRightY',
             'ParamMouthOpenY':'MouthOpen','ParamMouthForm':'MouthSmile'}
    for side in ('L','R'):
        for ax in 'XY':builtin['ParamEyeBall'+side+ax]='Eye'+('Left' if side=='L' else 'Right')+ax
    links=[];registered=set()
    for a in axes:
        uid=a['id']
        if uid not in rules:continue
        opt=options.get(uid,{})
        rule=rules[uid]
        reverse=bool(opt.get('invertSignal',False))
        if reverse:rule['inverse']=not rule.get('inverse',False)
        if 'outRange' in opt:rule['outRange']=opt['outRange']
        lo,hi,default=a['min'],a['max'],a['default']
        prev=old.get(uid,{})
        native_id=builtin.get(uid)
        native_ok=bool(native_id and prev.get('Input')==native_id and not reverse)
        row=dict(prev)
        if native_ok:
            inp=native_id
            il,ih=prev['InputRangeLower'],prev['InputRangeUpper']
            if uid=='ParamMouthForm':il,ih=0.,1.
        else:
            inp=varname(uid)
            il,ih=lo-default,hi-default
        if inp in registered:raise ValueError('Duplicate input '+inp)
        registered.add(inp)
        row.update(Name=a['label'],Input=inp,InputRangeLower=il,InputRangeUpper=ih,
            OutputRangeLower=lo,OutputRangeUpper=hi,ClampInput=True,ClampOutput=True,
            UseBlinking=False,UseBreathing=False,OutputLive2D=uid,
            Smoothing=int(opt.get('smoothing',min(20,max(0,rule['dampen'])))))
        links.append(row)
        rule.update(input=inp,native=native_ok,low=il,high=ih,neutral=il+(default-lo)*(ih-il)/(hi-lo),
            minimum=lo,maximum=hi,default=default,keys=a['sourceKeys'],values=a['targetKeys'])
    if sum(not q['native'] for q in rules.values())>CUSTOM_LIMIT:
        share_inputs(rules,links,clips,options.get('exclusiveGroups',[]))
    custom={q['input'] for q in rules.values() if not q['native']}
    if len(custom)>CUSTOM_LIMIT:
        raise ValueError(f'{len(custom)} distinct custom inputs after sharing. VTube Studio allows 100 per plugin. '
                         'Reduce independent signals in Session or export the rig without Session bindings.')
    vt['ParameterSettings']=links+[t for t in native if t.get('OutputLive2D') not in rules]
    for pad in pads:pad['linked']=pad['channel'] in used
    result=dict(version=1,model=Path(vt['FileReferences']['Model']).name,port=port,apiPort=8001,
                pads=pads,rules=rules,clips=clips,channels=sorted(used),skipped=ignored)
    if vt.get('ModelID'):result['modelID']=vt['ModelID']
    if options.get('exclusiveGroups'):result['exclusiveGroups']=options['exclusiveGroups']
    return result

def transfer(r,axes,stage,name,profile=None,options=None):
    def read(f):return json.loads(f.read_text(encoding='utf-8-sig'))
    def write(f,x):f.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf8')
    file=stage/(name+'.vtube.json')
    vt=read(file);original=copy.deepcopy(vt)
    config=build(r,axes,vt,profile,options)
    idle=vt['FileReferences'].get('IdleAnimation')
    if idle and Path(idle).name==idle:
        ids={c['Id'] for c in read(stage/idle)['Curves']}
        if ids and ids<=set(config['rules']):vt['FileReferences']['IdleAnimation']=''
    write(stage/'LayerPort-native.json',original)
    write(stage/'LayerPort-bridge.json',config)
    write(file,vt)
    return dict(linked=len(config['rules']),
                customInputs=len({v['input'] for v in config['rules'].values() if not v['native']}),
                sharedOutputs=sum('sharedWith' in v for v in config['rules'].values()),midi=config['pads'],skipped=config['skipped'],
                tracking=vt['ParameterSettings'],clips=len(config['clips']))

class Engine:
    def __init__(self,config):
        self.cfg=config
        self.fn={k:Expression(v['expression'])for k,v in config['rules'].items()if 'expression' in v}
        self.last={};self.live={};self.errors=set()
    def frame(self,signals,seconds):
        rules=self.cfg['rules'];values={}
        for k,q in rules.items():
            v=q['default']
            try:
                if k in self.fn:
                    t=clamp(self.fn[k](signals,seconds))
                    raw=q['keys'][0]+t*(q['keys'][-1]-q['keys'][0])
                    v=interpolate(raw,q['keys'],q['values'])
                elif 'source' in q and q['source'] in signals:
                    low,high=q['inRange']
                    t=clamp((signals[q['source']]-low)/(high-low))
                    if q['inverse']:t=1-t
                    a,b=q['outRange']
                    v=interpolate(a+t*(b-a),q['keys'],q['values'])
                if not math.isfinite(v):raise ValueError()
            except (ArithmeticError,ValueError,TypeError,KeyError,RecursionError):
                self.errors.add(k);v=q['default']
            values[k]=v
        # One-shot linear tracking animations. Release from each final key
        # back into the underlying expression, retaining the pad's active pose.
        for i,clip in enumerate(self.cfg['clips']):
            ch=clip['channel']
            if ch not in signals:continue
            x=signals[ch];threshold=clip['threshold']
            active=x<=threshold+1.e-6 if clip['down'] else x>=threshold-1.e-6
            if active and self.last.get(i,active)==False:
                self.live[ch]=(i,seconds)
            self.last[i]=active
            if self.live.get(ch,(-1,))[0]!=i:continue
            frame=(seconds-self.live[ch][1])/clip['step']
            end=clip['length']
            if frame>=end:self.live.pop(ch,None);continue
            for lane in clip['lanes']:
                k=lane['target'];q=rules[k];keys=lane['keys']
                frames=[t for t,v in keys];points=[interpolate(v,q['keys'],q['values'])for t,v in keys]
                if frames[0]>0:frames.insert(0,0);points.insert(0,values[k])
                if frames[-1]<end:frames.append(end);points.append(values[k])
                values[k]=interpolate(frame,frames,points)
        for group in self.cfg.get('exclusiveGroups',[]):
            leader=group[0]
            busy=clamp(values[leader])
            for other in group[1:]:values[other]*=1.-busy
        return values
    def packet(self,signals,seconds):
        frame=self.frame(signals,seconds)
        for k,q in self.cfg['rules'].items():
            if 'sharedWith' in q:continue
            if q.get('source','').startswith('@VMC.Head.') and q['source'] not in signals:continue
            t=clamp((frame[k]-q['minimum'])/(q['maximum']-q['minimum']))
            yield {'id':q['input'],'value':q['low']+t*(q['high']-q['low'])}

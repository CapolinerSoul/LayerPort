"""Readable, stable controls with recognized VTube Studio inputs and optional overrides."""
import re
from sampler import grid
import numpy as np

def token(s):return ''.join(re.findall('[a-z0-9]+',s.lower()))

def semantic(name,n):
    t=token(name)
    if t.startswith('param') and re.fullmatch(r'Param[A-Za-z0-9_]+',name) and n==1:return [name]
    both={
      'headyawpitch':('ParamAngleX','ParamAngleY'),'headangles':('ParamAngleX','ParamAngleY'),
      'headangle':('ParamAngleX','ParamAngleY'),'bodyyawpitch':('ParamBodyAngleX','ParamBodyAngleY'),
      'bodyangles':('ParamBodyAngleX','ParamBodyAngleY'),
      'mouthshape':('ParamMouthForm','ParamMouthOpenY'),'mouth':('ParamMouthForm','ParamMouthOpenY'),
      'puffexpression':('ParamPuffForm','ParamPuffOpen'),
      'eyemove':('ParamEyeBallX','ParamEyeBallY'),'eyeball':('ParamEyeBallX','ParamEyeBallY')}
    for stem in ('head','face'):
        for suffix in ('xy','yawpitch','rotationxy','anglesxy','anglexy'):
            both[stem+suffix]=('ParamAngleX','ParamAngleY')
    if n==2 and t in both:return both[t]
    if n==2 and t in ('bodyxy','bodyrotationxy','bodyanglesxy'):
        return ['ParamBodyAngleX','ParamBodyAngleY']

    if n==2 and 'eye' in t and ('move' in t or 'gaze' in t):
        side='L' if 'left' in t else 'R' if 'right'in t else ''
        return ['ParamEyeBall'+side+x for x in 'XY']
    single={'bodyroll':'BodyAngleZ','headroll':'AngleZ','headyaw':'AngleX','headpitch':'AngleY','headx':'AngleX','heady':'AngleY',
            'mouthwidth':'MouthWidth','mouthform':'MouthForm','mouthopen':'MouthOpenY',
            'eyeblinkleft':'EyeLOpen','eyeblinkright':'EyeROpen','eyeleftblink':'EyeLOpen','eyerightblink':'EyeROpen',
            'blinkleft':'EyeLOpen','blinkright':'EyeROpen','leyeopen':'EyeLOpen','reyeopen':'EyeROpen',
            'lbrow':'BrowLForm','rbrow':'BrowRForm','lbrowup':'BrowLY','rbrowup':'BrowRY',
            'cheekpuff':'CheekPuff','puffwidth':'PuffWidth','flameup':'FlameOn','jacket':'Jacket'}
    if n==2 and 'eye' in t and t.endswith('xy') and ('left' in t or 'right' in t):
        side='L' if 'left' in t else 'R'
        return ['ParamEyeBall'+side+x for x in 'XY']
    single.update({'headtilt':'AngleZ','facetilt':'AngleZ','faceroll':'AngleZ',
                   'faceyaw':'AngleX','facepitch':'AngleY','breathe':'Breath',
                   'jawopen':'MouthOpenY','mouthjawopen':'MouthOpenY'})
    for side,letter in [('left','L'),('right','R')]:
        for label in ('eye'+side+'open',side+'eyeopen','eyeopen'+side,'eye'+letter.lower()+'open'):
            single[label]='Eye'+letter+'Open'
    if n==1 and t in single:return ['Param'+single[t]]
    s=''.join(re.findall('[a-zA-Z0-9]+',name))[:42] or 'Control'
    return ['Param'+s+('XY'[i] if n>1 else '') for i in range(n)]

def schema(r,overrides):
    axes=[];index={};used=set()
    # Prefer an explicit form/open pair over a secondary jaw or viseme.
    paired=any(token(k) in ('mouthopenemotion','mouthopenform','mouthformopen','mouthshape','mouth')
               and len(grid(v))==2 for k,v in r.params.items())
    for name,p in r.params.items():
        rows=grid(p);ids=semantic(name,len(rows));index[name]=[]
        if len(rows)==2 and token(name) in ('mouthopenemotion','mouthopenform','mouthformopen'):
            form=0 if p['min'][0]<0<=p['min'][1] else 1 if p['min'][1]<0<=p['min'][0] else int(token(name)!='mouthformopen')
            ids=['ParamMouthForm','ParamMouthOpenY'][::1-2*form]
        if paired and token(name) in ('jawopen','mouthjawopen'):
            ids=['ParamJawOpen']
        # A one-dimensional gaze may drive either axis. Use the translations
        # to disambiguate it and leave ambiguous controls unassigned.
        t=token(name)
        if len(rows)==1 and 'eye' in t and ('move' in t or 'gaze' in t) and 'physics' not in t:
            dims={q['param_name'][-1] for q in p.get('bindings',[]) if q['param_name'] in ('transform.t.x','transform.t.y') and np.ptp(q['values'])>1.e-6}
            if len(dims)==1:
                side='L' if 'left' in t else 'R' if 'right' in t else ''
                ids=['ParamEyeBall'+side+next(iter(dims)).upper()]
        for j,raw in enumerate(rows):
            label=name+(' '+'XY'[j] if len(rows)>1 else '')
            opt=overrides.get(label,{})
            uid=opt.get('id',ids[j])
            if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,58}',uid):raise ValueError('Bad ID for '+label)
            if uid in used:uid+='_'+str(len(axes))
            if uid in used:raise ValueError('Parameter ID collision')
            used.add(uid)
            lo,hi,zero=[p[k][j] for k in ['min','max','defaults']]
            out=[lo,hi];neutral=zero
            if uid in ('ParamAngleX','ParamAngleY','ParamAngleZ'):out=[-30.,30.];neutral=0.
            if uid.startswith('ParamBodyAngle'):out=[-10.,10.];neutral=0.
            if uid in ('ParamMouthForm','ParamBrowLForm','ParamBrowRForm'):out=[-1.,1.];neutral=0.
            if uid in ('ParamEyeLOpen','ParamEyeROpen','ParamMouthOpenY'):out=[0.,1.]
            rev=opt.get('reverse','blink' in token(name) and uid in ('ParamEyeLOpen','ParamEyeROpen'))
            if 'range' in opt:out=opt['range']
            if len(out)!=2 or not out[1]>out[0]:raise ValueError('Bad target range')
            def convert(x):
                if lo<zero<hi and out[0]<neutral<out[1] and not rev:
                    return float(np.interp(x,[lo,zero,hi],[out[0],neutral,out[1]]))
                return float(np.interp(x,[lo,hi],out[::-1] if rev else out))
            vals=[convert(x) for x in raw]
            # An asymmetric range can put neutral between two source keys.
            # Keep the neutral pose exact without adding a phantom key.
            if len(vals)>2 and not rev and lo<zero<hi and out[0]<neutral<out[1] and zero not in raw:
                k=int(np.searchsorted(raw,zero))
                if 0<k<len(vals):
                    f=(zero-raw[k-1])/(raw[k]-raw[k-1])
                    if k>1 and (f<.5 or k==len(vals)-1):
                        corrected=(neutral-f*vals[k])/(1-f)
                        if vals[k-2]<corrected<vals[k]:vals[k-1]=corrected
                    elif k<len(vals)-1:
                        corrected=(neutral-(1-f)*vals[k-1])/f
                        if vals[k-1]<corrected<vals[k+1]:vals[k]=corrected
            index[name].append(len(axes))
            axes.append(dict(id=uid,label=label,source=name,axis=j,min=out[0],max=out[1],default=convert(zero),
                sourceKeys=raw,targetKeys=vals,keys=sorted(vals),reverse=bool(rev)))
    if not axes:
        axes.append(dict(id='ParamStatic',label='Static',source='',axis=0,min=0.,max=1.,default=0.,keys=[0.,1.],reverse=False))
    return axes,index

def tracking(axes):
    links=[]
    for a in axes:
        name=a['id'];bounds=[a['min'],a['max']]
        spec={'ParamAngleX':('FaceAngleX',[-30,30]),'ParamAngleY':('FaceAngleY',[-22,22]),
              'ParamAngleZ':('FaceAngleZ',[-30,30]),'ParamBodyAngleX':('FaceAngleX',[-45,45]),
              'ParamBodyAngleY':('FaceAngleY',[-45,45]),'ParamBodyAngleZ':('FaceAngleZ',[-35,35]),
              'ParamBreath':('',[0.,1.]),'ParamEyeLOpen':('EyeOpenLeft',[.13,.90]),
              'ParamEyeROpen':('EyeOpenRight',[.13,.90]),'ParamMouthOpenY':('MouthOpen',[.035,.8]),
              'ParamMouthForm':('MouthSmile',[-.55,.85]),'ParamPuffOpen':('MouthOpen',[.025,.7]),
              'ParamPuffForm':('MouthSmile',[-.25,.85])}.get(name)
        if name.startswith('ParamEyeBall') and name[-1] in 'XY':
            spec=('Eye'+('Left' if 'BallL' in name else 'Right')+name[-1],[-1,1])
        if name in ('ParamBrowLY','ParamBrowRY'):spec=('Brow'+name[-2:].replace('L','Left').replace('R','Right'),[.5,.95])
        if not spec:continue
        inp,(low,high)=spec
        links.append(dict(Name=a['label'],Input=inp,InputRangeLower=low,InputRangeUpper=high,
            OutputRangeLower=bounds[0],OutputRangeUpper=bounds[1],ClampInput=True,ClampOutput=True,
            UseBlinking=False,UseBreathing=name=='ParamBreath',OutputLive2D=name,Smoothing=0 if name=='ParamBreath' else 6 if 'Mouth' in name or 'Eye' in name else 15))
    return links
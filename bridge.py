"""Puppetstring (loopback VMC) to VTube Studio public plugin API."""
from pathlib import Path
import socket,struct,sys,time,json,math,os,secrets,argparse
from bindings import Engine,varname,CUSTOM_LIMIT
from version import VERSION
from websockets.sync.client import connect
from websockets.exceptions import ConnectionClosed,InvalidHandshake,InvalidStatus

IDENTITY=dict(pluginName='LayerPort Bridge',pluginDeveloper='CapolinerSoul')
API='VTubeStudioPublicAPI'
NATIVE={'FaceAngleX','FaceAngleY','FaceAngleZ','EyeOpenLeft','EyeOpenRight','MouthOpen',
        'MouthSmile','EyeRightX','EyeRightY','EyeLeftX','EyeLeftY','BrowLeftY','BrowRightY'}

def parse_osc(blob,depth=0):
    if depth>6 or len(blob)>65535:return
    if blob.startswith(b'#bundle\0'):
        pos=16
        while pos+4<=len(blob):
            size=struct.unpack_from('>I',blob,pos)[0];pos+=4
            if size==0 or pos+size>len(blob):return
            yield from parse_osc(blob[pos:pos+size],depth+1)
            pos+=size
        return
    bone=blob.startswith(b'/VMC/Ext/Bone/Pos\0')
    if not bone and not blob.startswith(b'/VMC/Ext/Blend/Val\0'):return
    def string(pos):
        end=blob.index(b'\0',pos)
        return blob[pos:end].decode('utf-8'),(end+4)&~3
    try:
        _,pos=string(0);fmt,pos=string(pos)
        if bone:
            if fmt!=',sfffffff':return
            name,pos=string(pos)
            if name.lower()!='head':return
            x,y,z,w=struct.unpack_from('>7f',blob,pos)[3:]
            length=math.hypot(x,y,z,w)
            if not math.isfinite(length) or length<1e-8:return
            x,y,z,w=(v/length for v in (x,y,z,w))
            # VMC uses Unity quaternions. Recover the signed Z-X-Y angles.
            pitch=math.asin(max(-1.,min(1.,2*(w*x-y*z))))
            yaw=math.atan2(2*(w*y+x*z),1-2*(x*x+y*y))
            roll=math.atan2(2*(w*z+x*y),1-2*(x*x+z*z))
            for axis,a in zip(('Yaw','Pitch','Roll'),(yaw,pitch,roll)):
                yield '@VMC.Head.'+axis,math.degrees(a)
            return
        if fmt not in (',sf',',sd',',si'):return
        key,pos=string(pos);value=struct.unpack_from('>'+fmt[-1],blob,pos)[0]
        if 0<len(key)<=130 and math.isfinite(value) and abs(value)<=1000000:
            yield key,round(float(value),6)
    except (ValueError,struct.error):return

def open_input(port):
    s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
    try:
        if hasattr(socket,'SO_EXCLUSIVEADDRUSE'):
            s.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
        s.setsockopt(socket.SOL_SOCKET,socket.SO_RCVBUF,1024*1024)
        s.bind(('127.0.0.1',port));s.setblocking(False)
    except OSError as ex:
        s.close()
        raise RuntimeError('Local UDP port %d unavailable. Close Session first, then try again.'%port) from ex
    return s

class Client:
    def __init__(self,sock):
        self.sock=sock
    def call(self,kind,data=None,timeout=6):
        req=secrets.token_hex(8)
        self.sock.send(json.dumps(dict(apiName=API,apiVersion='1.0',requestID=req,
                           messageType=kind+'Request',data=data or {}),allow_nan=False))
        stop=time.monotonic()+timeout
        while True:
            left=stop-time.monotonic()
            if left<=0:raise TimeoutError('VTube Studio timed out')
            msg=json.loads(self.sock.recv(timeout=left))
            if msg.get('requestID')!=req:continue
            if msg.get('apiName')!=API:raise ValueError('Unexpected WebSocket service')
            if msg.get('messageType')=='APIError':
                raise RuntimeError('VTube Studio rejected '+kind+' (API error '+str(msg['data'].get('errorID'))+').')
            if msg.get('messageType')!=kind+'Response':raise RuntimeError('Unexpected reply to '+kind)
            return msg['data']
    def login(self,tokenfile):
        def auth(token):
            return self.call('Authentication',dict(IDENTITY,authenticationToken=token)).get('authenticated')
        if tokenfile.exists() and auth(tokenfile.read_text('utf8').strip()):return
        print('Approve LayerPort Bridge in VTube Studio. Declining stops this run.',flush=True)
        token=self.call('AuthenticationToken',IDENTITY,120)['authenticationToken']
        if not auth(token):raise RuntimeError('Plugin authorization was refused.')
        tokenfile.parent.mkdir(parents=True,exist_ok=True)
        with os.fdopen(os.open(str(tokenfile),os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600),'w') as f:f.write(token)
    def matches(self,profile):
        model=self.call('CurrentModel')
        return (model.get('modelLoaded') and model.get('live2DModelName')==profile['model']
                and (not profile.get('modelID') or model.get('modelID')==profile['modelID']))
    def register(self,config):
        for k,q in config['rules'].items():
            if q['native'] or 'sharedWith' in q:continue
            self.call('ParameterCreation',dict(parameterName=q['input'],explanation='LayerPort Session input for '+k,
                min=q['low'],max=q['high'],defaultValue=q['neutral']))

def load_config(path):
    if path.stat().st_size>4000000:raise ValueError('Profile too large')
    cfg=json.loads(path.read_text(encoding='utf-8-sig'))
    if cfg.get('version')!=1 or not 1<=len(cfg['rules'])<=4096:raise ValueError('Invalid LayerPort bridge profile')
    if not 1024<=cfg['port']<=65535:raise ValueError('Choose an unprivileged VMC port')
    for k,q in cfg['rules'].items():
        owner=q.get('sharedWith',k)
        if 'sharedWith' in q:
            main=cfg['rules'].get(owner)
            if not main or 'sharedWith' in main or q['native'] or main['input']!=q['input']:
                raise ValueError('Invalid shared input')
            if {a:b for a,b in q.items() if a not in ('sharedWith','dampen')}!={a:b for a,b in main.items() if a!='dampen'}:
                raise ValueError('Incompatible shared input')
        if (q['input'] not in NATIVE if q['native'] else q['input']!=varname(owner)):raise ValueError('Unknown plugin channel')
        if not q['minimum']<q['maximum'] or not all(math.isfinite(q[x])and abs(q[x])<=1000000 for x in ('low','high','neutral')):
            raise ValueError('Invalid signal range')
    if len({q['input'] for q in cfg['rules'].values() if not q['native']})>CUSTOM_LIMIT:
        raise ValueError('VTube Studio custom input limit exceeded')
    return cfg


VOICE_KEYS=('VoiceVolume','VoiceA','VoiceI','VoiceU','VoiceE','VoiceO')

def read_voice(api):
    data=api.call('InputParameterList')
    return {p['name']:max(0.,min(1.,float(p['value'])))
            for p in data.get('defaultParameters',[]) if p.get('name') in VOICE_KEYS
            and isinstance(p.get('value'),(float,int)) and math.isfinite(p['value'])}

def mix_voice(values,rules,voice):
    """Modify only existing mouth inputs. The camera controls expression at rest."""
    inputs={v['id']:v for v in values}
    def channel(k):
        return inputs.get(rules.get(k,{}).get('input'))
    puff=channel('ParamCheekPuff')
    if puff and puff['value']>.35:return
    vowel=[voice.get(k,0.) for k in VOICE_KEYS[1:]]
    loud=max(0.,min(1.,(voice.get('VoiceVolume',0.)-.035)*1.8))
    strength=max(loud,max(vowel))
    if strength<=.025:return
    # Openness, width and form contributions from A, I, U, E and O.
    shapes=((1.,.12,.08),(.30,.85,.32),(.32,-.90,-.20),(.55,.56,.24),(.76,-.72,-.18))
    mass=sum(vowel)
    opening,width,form=([sum(w*s[i] for w,s in zip(vowel,shapes))/mass for i in range(3)]
                        if mass>.025 else (.7,0.,0.))
    for key,target in [('ParamMouthOpenY',opening),('ParamMouthWidth',width),('ParamMouthForm',form)]:
        row=channel(key)
        if row is None:continue
        rule=rules[key]
        lo,hi,zero=rule['low'],rule['high'],rule['neutral']
        if key=='ParamMouthOpenY':
            row['value']=max(row['value'],zero+(hi-zero)*target*strength)
        elif mass>.025:
            aim=zero+target*((hi-zero) if target>0 else (zero-lo))
            weight=min(1.,mass)*(.74 if key=='ParamMouthWidth' else .35)
            row['value']+=(aim-row['value'])*weight

def pump(api,cfg,udp,limit=None,voice=False):
    next_voice=0.;levels={};announced=False
    engine=Engine(cfg);start=time.monotonic();next_check=0;attached=None;registered=False
    signals={};last={};active=None;seen=set();sent=0;warnings=set();allowed=set(cfg['channels'])
    face={k for k in allowed if k.lower().startswith(('@vmc.head.','pshead','ftmouth','psmascot','eyeblink','jawopen'))}
    while limit is None or sent<limit:
        now=time.monotonic()
        if now>=next_check:
            ok=api.matches(cfg)
            if ok and not registered:
                api.register(cfg);registered=True
                print('Session inputs registered. Waiting for Puppetstring on port %s.'%cfg['port'],flush=True)
            if attached!=ok:
                print('Model connected.' if ok else 'Paused. Load '+cfg['model']+' in VTube Studio.',flush=True)
                levels={};next_voice=0.;engine=Engine(cfg);signals.clear();last.clear();active=None
            next_check=now+.25;attached=ok
        now=time.monotonic()
        for _ in range(2048):
            try:data,_=udp.recvfrom(65535)
            except (BlockingIOError,ConnectionResetError):break
            for key,val in parse_osc(data):
                if key in allowed:signals[key]=val;last[key]=now
        for k in list(last):
            if now-last[k]>1.0:del signals[k];del last[k]
        if bool(signals)!=active and attached:
            active=bool(signals)
            print('Puppetstring data received.' if active else 'No input. Check Puppetstring and close Inochi Session.',flush=True)
            if not active:engine=Engine(cfg)
        if attached and signals:
            values=list(engine.packet(signals,now-start))
            detected=bool(face.intersection(signals))
            if face and not detected:values=[q for q in values if q['id'] not in NATIVE]
            if voice:
                if now>=next_voice:
                    next_voice=now+.05
                    try:levels=read_voice(api)
                    except RuntimeError:
                        print('Voice data unavailable. Continuing camera tracking.',flush=True)
                        levels={};next_voice=now+5.
                    if not announced and any(x>.04 for x in levels.values()):
                        print('VTube Studio lipsync input received.',flush=True)
                        announced=True
                mix_voice(values,cfg['rules'],levels)
            msg=dict(mode='set',parameterValues=values)
            if detected:msg['faceFound']=True
            if values:api.call('InjectParameterData',msg);sent+=1
            if engine.errors-warnings:
                print('Using neutral for invalid math on',sorted(engine.errors-warnings));warnings.update(engine.errors)
        time.sleep(max(.002,1/40-(time.monotonic()-now)))
    return sent

def find_api(port,host='auto'):
    # A service with a loopback-only bind can shadow VTS's wildcard listener.
    # Only try local IPv4 loopback destinations.
    targets=('127.0.0.1','127.0.0.2') if host=='auto' else (host,)
    failures=[]
    for addr in targets:
        if addr not in ('127.0.0.1','127.0.0.2'):raise ValueError('Only loopback is supported')
        ws=None
        try:
            ws=connect('ws://%s:%d'%(addr,port),proxy=None,open_timeout=3,close_timeout=1,
                       max_size=2**20,compression=None)
            api=Client(ws)
            state=api.call('APIState',timeout=3)
            if state.get('active') is not True or not state.get('vTubeStudioVersion'):
                raise ValueError('Unexpected API state')
            api.host=addr
            api.version=state['vTubeStudioVersion']
            return api
        except (InvalidHandshake,OSError,ConnectionClosed,TimeoutError,RuntimeError,ValueError,TypeError,AttributeError)as exc:
            if ws is not None:ws.close()
            reason='HTTP '+str(exc.response.status_code) if isinstance(exc,InvalidStatus) else type(exc).__name__
            failures.append('%s:%d (%s)'%(addr,port,reason))
    raise ConnectionError('No active VTube Studio API at '+', '.join(failures))

def run(path,api_port=8001,state=None,api_host='auto',check=False,voice=False):
    cfg=load_config(path)
    # Store consent outside model exports. Never include this file when sharing a build.
    home=Path(sys.executable if getattr(sys,'frozen',False) else __file__).resolve().parent
    tokenfile=(state or home/'.layerport-private')/('consent-%s.txt'%api_port)
    print(f'LayerPort Bridge {VERSION}   |   '+cfg['model'],flush=True)
    for p in cfg['pads']:
        print('Note %s   %s   %s  %s'%(p['note'],p['channel'],p['mode'],p['value'] if p['linked'] else '(not linked)'))
    if not 1024<=api_port<=65535:raise ValueError('Invalid API port')
    if check:
        api=find_api(api_port,api_host)
        with api.sock:
            print('VTube Studio %s verified at %s:%s.'%(api.version,api.host,api_port),flush=True)
        return 0
    if voice:print('Voice mix enabled. Turn on Advanced Lipsync in VTube Studio.',flush=True)
    with open_input(cfg['port']) as udp:
        print('Open VTube Studio with Start API enabled. Keep this window open. Ctrl+C stops the bridge.',flush=True)
        waiting=False
        while True:
            try:
                api=find_api(api_port,api_host)
                with api.sock:
                    print('VTube Studio %s verified at %s:%s.'%(api.version,api.host,api_port),flush=True)
                    api.login(tokenfile);waiting=False
                    pump(api,cfg,udp,voice=voice)
            except (ConnectionError,ConnectionClosed,TimeoutError) as exc:
                if not waiting:print('Waiting for VTube Studio. Check Start API and port.',str(exc),flush=True)
                waiting=True;time.sleep(2)

def main(args):
    ap=argparse.ArgumentParser(description='Connect a LayerPort profile to local Puppetstring and VTube Studio.')
    ap.add_argument('profile',type=Path);ap.add_argument('--api-port',type=int,default=8001)
    ap.add_argument('--state',type=Path,help='Private local folder for VTS consent')
    ap.add_argument('--api-host',choices=('auto','127.0.0.1','127.0.0.2'),default='auto',help='Local VTube Studio address')
    ap.add_argument('--check-api',action='store_true',help='Verify the VTS API without login or MIDI capture and exit')
    ap.add_argument('--voice',action='store_true',help='Blend VTube Studio microphone lipsync with Puppetstring')
    a=ap.parse_args(args)
    try:return run(a.profile,a.api_port,a.state,a.api_host,a.check_api,a.voice)
    except KeyboardInterrupt:return 0
    except Exception as exc:
        print('Bridge stopped:',exc,flush=True)
        return 1
    return 0
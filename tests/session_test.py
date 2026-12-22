"""Run with Python 3.11. Simulated VMC sender, plugin host and synthetic avatar."""
from pathlib import Path
from tempfile import TemporaryDirectory
import struct,sys,json,os,threading,socket,time,subprocess
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from generic import fixture,u
from bindings import Engine
from sessionmath import Expression
from bridge import parse_osc,open_input,Client,connect,pump,load_config,find_api
from websockets.sync.server import serve

def osc(s):
    b=s.encode()+b'\0'
    return b+bytes(-len(b)%4)
def message(k,v):
    return osc('/VMC/Ext/Blend/Val')+osc(',sf')+osc(k)+struct.pack('>f',v)
def bundle(packets):
    return b'#bundle\0'+bytes(8)+b''.join(u(len(p))+p for p in packets)
def check(directory,command):
    src=directory/'fixture.inp'
    fixture(src,'PNG')
    key=b'com.inochi2d.inochi-session.bindings'
    rules=[
      dict(name='Alpha',param=88,axis=0,sourceName='PadChannel',sourceType='Blendshape',bindingType='RatioBinding',inRange=[0,1],outRange=[0,1]),
      dict(name='X',param=70,axis=0,bindingType='ExpressionBinding',expression='(function() local b=BLEND local x=b("tilt") if x>0.2 then return clamp(0.5+0.5*x,0,1) end return 0.5 end)()'),
      dict(name='Y',param=70,axis=1,bindingType='ExpressionBinding',expression='forbidden()')]
    val=json.dumps(rules).encode()
    with src.open('ab')as f:f.write(b'EXT_SECT'+u(1)+u(len(key))+key+u(len(val))+val)
    preferences=directory/'preferences.json'
    preferences.write_text(json.dumps({'secret':'PRIVATE_MARKER','midiInput':{'profiles':[{'events':[]},{'events':[
          {'keys':[44],'blendShape':'PadChannel','values':[0,1],'pressAndHold':True}]}],'activeProfile':1}}))
    out=directory/'Comet'
    subprocess.run(command+[str(src),str(out),'--puppetstring',str(preferences)],check=True)
    path=out/'LayerPort-bridge.json'
    cfg=load_config(path)
    assert 'PRIVATE_MARKER' not in path.read_text() and str(directory)not in path.read_text()
    assert len(cfg['skipped'])==1 and cfg['pads'][0]['mode']=='hold' and cfg['pads'][0]['linked']
    eng=Engine(cfg)
    assert eng.frame({'PadChannel':1.,'tilt':.4},1.)['ParamFade']==1.
    assert abs(eng.frame({'tilt':.4},1.)['ParamCometTailX']-.4)<.0001
    assert Expression('BLEND("v") >= 0.2 and BLEND("v") <= 0.21 and 1 or 0')({'v':.2},0)==1
    for code in ('os.execute("hello")','BLEND.__class__','require("io")','a[0]'):
        try:Expression(code)
        except ValueError:pass
        else:raise AssertionError('unexpected expression support')
    blob=bundle([message('PadChannel',1),bundle([message('tilt',.4)])])
    assert dict(parse_osc(blob))=={'tilt':.4,'PadChannel':1.}
    assert not list(parse_osc(blob[:25]))
    assert not list(parse_osc(b'bad-data'))
    received=[];made=[];token='fixture-token';calls=[]
    def handler(ws):
        for raw in ws:
            doc=json.loads(raw);kind=doc['messageType'][:-7];d=doc['data'];calls.append(kind)
            if kind=='APIState':reply=dict(active=True,vTubeStudioVersion='test')
            elif kind=='AuthenticationToken':reply=dict(authenticationToken=token)
            elif kind=='Authentication':reply=dict(authenticated=d['authenticationToken']==token)
            elif kind=='CurrentModel':reply=dict(modelLoaded=True,live2DModelName=cfg['model'])
            elif kind=='ParameterCreation':made.append(d['parameterName']);reply={'parameterName':made[-1]}
            elif kind=='InjectParameterData':received.append(d['parameterValues']);reply={}
            else:raise AssertionError(kind)
            doc.update(messageType=kind+'Response',data=reply);ws.send(json.dumps(doc))
    with serve(handler,'127.0.0.1',0) as host,open_input(0) as udp:
        port=host.socket.getsockname()[1]
        thread=threading.Thread(target=host.serve_forever,daemon=True);thread.start()
        try:
            api=find_api(port)
            with api.sock:
                assert api.host=='127.0.0.1' and calls==['APIState']
                temp=directory/'local-test-token'
                api.login(temp);api.login(temp)
                assert calls.count('AuthenticationToken')==1
                assert not api.matches(dict(cfg,modelID='mismatched-id'))
                with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sender:sender.sendto(blob,udp.getsockname())
                assert pump(api,cfg,udp,2)==2
        finally:host.shutdown()
    assert len(made)==2 and len(received)==2
    data={x['id']:x['value']for x in received[0]}
    assert data['LPParamFade']==1 and abs(data['LPParamCometTailX']-.4)<.0001
    # Reproduce a different service taking the primary loopback address.
    def deny(conn,request):
        return conn.respond(403,'Other local app')
    with serve(handler,'127.0.0.2',0) as vts:
        alt=vts.socket.getsockname()[1]
        with serve(handler,'127.0.0.1',alt,process_request=deny) as other:
            for srv in (other,vts):threading.Thread(target=srv.serve_forever,daemon=True).start()
            calls.clear()
            try:
                app=find_api(alt)
                with app.sock:
                    assert app.host=='127.0.0.2' and calls==['APIState']
            finally:other.shutdown();vts.shutdown()
    print('Session import, privacy, OSC, expression safety and mock WebSocket host passed.')
if __name__=='__main__':
    command=[sys.argv[1]] if len(sys.argv)>1 else [sys.executable,str(Path(__file__).resolve().parents[1]/'app.py')]
    with TemporaryDirectory()as folder:check(Path(folder),command)

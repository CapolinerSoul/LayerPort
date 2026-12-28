"""Exercise combined source poses and physics outputs against the local Cubism Core."""
import json, sys
from pathlib import Path
import numpy as np
from core import Core
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from engine import Rig,evaluate
from materials import prepare_reveals

def check(src,folder):
    r=Rig(src)
    prepare_reveals(r,{})
    data=json.loads((folder/'LayerPort-report.json').read_text(encoding='utf8'))
    c=Core(next(folder.glob('*.moc3')))
    axes={a['id']:a for a in data['axes']}
    labels=[int(s[4:]) for s in c.draw]
    scale=np.array([data['ppu'],-data['ppu']])
    ph=next(folder.glob('*.physics3.json'),None)
    outputs=set()
    if ph:
        groups=json.loads(ph.read_text(encoding='utf8'))['PhysicsSettings']
        for g in groups:
            assert all(i['Source']['Id'] in axes for i in g['Input'])
            for out in g['Output']:
                assert 0<out['VertexIndex']<len(g['Vertices'])
                outputs.add(out['Destination']['Id'])
        assert outputs<=axes.keys()
    results=[]
    for t in [0,.35,.75,1,-.75,-1]:
        pose={}
        for key,a in axes.items():
            short=key[5:]
            value={'AngleX':t,'AngleY':-.6*t,'AngleZ':.4*t,'BodyAngleX':.5*t,
                   'BodyAngleY':-.4*t,'MouthOpenY':abs(t)*.8,'MouthForm':t*.8,
                   'EyeLOpen':-abs(t)*.4,'EyeROpen':-abs(t)*.4}.get(short)
            if key in outputs:value=.55*t
            if value is not None:
                pose[key]=a['default']+abs(value)*(a['max' if value>0 else 'min']-a['default'])
        tests=[('combined',pose)]
        if t in (.35,1):
            tests.extend((key,dict(pose,**{key:axes[key]['max']*t})) for key in
                         ('ParamGamepad','ParamCheekPuff','ParamGoggle','ParamFlameOn','ParamArmLeftMove') if key in axes)
        for label,values in tests:
            source={}
            for key,val in values.items():
                a=axes[key];target=source.setdefault(a['source'],list(r.params[a['source']]['defaults']))
                step=-1 if a['reverse'] else 1
                target[a['axis']]=float(np.interp(val,a['targetKeys'][::step],a['sourceKeys'][::step]))
            native=evaluate(r,source)
            c.test(values)
            errors=[]
            for i,k in enumerate(labels):
                if c.alpha[i]<.04 or native[k][2]<.04:continue
                diff=np.linalg.norm(c.xy[i]*scale-native[k][0],axis=1)
                errors.append((float(np.mean(diff)),r.parts[k]['name'].strip(chr(0))))
            results.append((label,t,round(float(np.mean([e[0] for e in errors])),2),round(max(errors)[0],2),max(errors)[1]))
    print(folder.name,len(outputs),'physics axes',len(results),'cases',results,flush=True)
if __name__=='__main__':check(*map(Path,sys.argv[1:3]))

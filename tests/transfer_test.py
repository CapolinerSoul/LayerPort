"""Template-independent tests for scoped masks, neutral conversion and gaze."""
from pathlib import Path
import sys
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import numpy as np
from controls import schema, tracking
from materials import Stack

def test_controls():
    def param(axis):
        return dict(axis_points=[[0,.5,1],[0]],min=[-1,0],max=[1,1],defaults=[0,0],
                    bindings=[dict(param_name='transform.t.'+axis,values=[[-5],[0],[5]])])
    rig=SimpleNamespace(params={'Eye:: Left:: Move':param('x'),'Eye:: Right:: Move':param('y'),
        'Body:: Roll':param('x'),'Breath':param('y'),'Mouth:: Shape':dict(axis_points=[[0,.25,.5,1],[0,.5,1]],
        min=[0,0],max=[1,1],defaults=[.26,.37],bindings=[])})
    axes,_=schema(rig,{})
    links={a['OutputLive2D']:a for a in tracking(axes)}
    assert links['ParamEyeBallLX']['Input']=='EyeLeftX'
    assert links['ParamEyeBallRY']['Input']=='EyeRightY'
    assert links['ParamBodyAngleZ']['Input']=='FaceAngleZ'
    assert links['ParamBreath']['UseBreathing']
    form=next(a for a in axes if a['id']=='ParamMouthForm')
    assert abs(np.interp(form['default'],form['keys'],form['sourceKeys'])-.26)<1.e-8
    rig.params['Eye:: Left:: Move']['bindings'].append(param('y')['bindings'][0])
    assert schema(rig,{})[0][0]['id']!='ParamEyeBallLX'

def test_stack():
    def part(mode='Normal'):return dict(type='Part',zsort=0.,blend_mode=mode)
    parts={1:part(),2:part(),3:part('ClipToLower'),4:part('ClipToLower'),5:part()}
    nodes={**parts,6:dict(type='Composite',blend_mode='Normal',zsort=-.5),
        7:dict(type='Composite',blend_mode='Multiply',zsort=-.7,opacity=.6)}
    chain={1:[1],2:[2,6],3:[3,6],4:[4,3,6],5:[5,7]}
    stack=Stack(SimpleNamespace(nodes=nodes,parts=parts,lineage=lambda k:chain[k]),{i:(None,z)for i,z in enumerate([0,.4,-1,-2,-.8],1)})
    assert stack.clips=={3:2,4:2}
    assert stack.material(5)==('Multiply',.6)
    assert stack.key(1,0)>stack.key(2,.4)>stack.key(3,-1)>stack.key(4,-2)>stack.key(5,-.8)

def test_reveals():
    from materials import light_limit,prepare_reveals
    assert light_limit('HardLight',False,1.,{})==.18
    assert light_limit('HardLight',True,1.,{})==.64
    assert light_limit('Additive',False,.8,{})==.8
    assert light_limit('HardLight',False,.1,{})==.1
    n={'uuid':19,'name':'Lantern','zsort':5}
    def binding(field,x):
        return dict(node=19,param_name=field,interpolate_mode='Nearest',values=[[v] for v in x])
    b=[binding('opacity',[0,0,0,0,0,1]),binding('transform.t.y',[0,8,9,7,2,0])]
    p=dict(axis_points=[[0,.2,.4,.6,.8,1],[0]],bindings=b)
    r=SimpleNamespace(parts={19:n},nodes={19:n,1:dict(children=[n])},parents={19:1},
                      params={'Lift':p},lineage=lambda k:[k,1])
    assert not prepare_reveals(r,{})
    b.append(binding('screenTint.r',[0,0,.3,.6,1,0]))
    assert not prepare_reveals(r,{'animatedReveals':False})
    assert len(prepare_reveals(r,{}))==1
    assert b[0]['interpolate_mode']=='Linear' and 0<b[0]['values'][3][0]<1
    assert b[0]['values'][0]==[0.] and b[0]['values'][-1]==[1.]

def test_voice():
    from bridge import mix_voice,read_voice
    class Mock:
        def call(self,kind):
            assert kind=='InputParameterList'
            return {'defaultParameters':[dict(name='VoiceO',value=.8),dict(name='FaceAngleX',value=4)]}
    assert read_voice(Mock())=={'VoiceO':.8}
    rules={k:dict(input=k,low=-1.,high=1.,neutral=0.) for k in
           ['ParamMouthOpenY','ParamMouthForm','ParamMouthWidth','ParamCheekPuff']}
    def feed(voice,puff=0.):
        v=[dict(id=k,value=x) for k,x in zip(rules,[.1,.2,0.,puff])]
        mix_voice(v,rules,voice)
        return [r['value'] for r in v]
    assert feed({})==feed({'VoiceVolume':.01})==[.1,.2,0.,0.]
    assert feed({'VoiceA':1},1)==[.1,.2,0.,1]
    assert feed({'VoiceVolume':.5})[0]>.1
    assert feed({'VoiceI':1})[2]>0>feed({'VoiceU':1})[2]
    assert feed({'VoiceA':1})[0]>feed({'VoiceE':1})[0]

if __name__=='__main__':
    test_reveals()
    test_voice()
    test_controls()
    test_stack()
    print('Composite order, alpha masks, inherited blend, neutral, tracking and ambiguous gaze passed.')
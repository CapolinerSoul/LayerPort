"""Small original geometry fixture, independent of any real model.
Pass the executable path and a new test folder. Set VTSROOT for optional Core tests.
"""
import io,json,sys,struct,subprocess,os
from pathlib import Path
from PIL import Image
import numpy as np

def u(n):return struct.pack('>I',n)
def fixture(file,fmt):
    def node(n,k,x=0,y=0):
        return dict(uuid=n,type=k,name='Element '+str(n),zsort=0.,children=[],enabled=True,
            transform=dict(trans=[x,y,0.],rot=[0.,0.,0.],scale=[1.,1.]))
    def mesh(v):
        return dict(verts=v,indices=[0,1,2,0,2,3],uvs=[0.,0.,1.,0.,1.,1.,0.,1.])
    root=node(900,'Node')
    layer=node(810,'MeshGroup',10,-6)
    layer.update(mesh=mesh([-105,-105,105,-105,105,105,-105,105]),dynamic_deformation=True)
    base=node(30,'Part')
    base.update(mesh=mesh([-96,-96,96,-96,96,96,-96,96]),opacity=1.,blend_mode='Normal',textures=[0],zsort=7.)
    dot=node(53,'Part',-12,0)
    dot.update(mesh=mesh([-25,-25,25,-25,25,25,-25,25]),opacity=1.,blend_mode='Normal',textures=[1],masks=[dict(source=30,mode='Mask')])
    root['children']=[layer];layer['children']=[base,dot]
    def binding(id,prop,values):return dict(node=id,param_name=prop,values=values,interpolate_mode='Linear')
    axes=[[-1,0,1],[-1,0,1]]
    params=[dict(name='Comet Tail',uuid=70,min=[-1,-1],max=[1,1],defaults=[0.,0.],axis_points=[[0,.5,1],[0,.5,1]],is_vec2=True,
         bindings=[binding(53,'deform',[[[[38*x,22*y+5*x*y] for j in range(4)]for y in axes[1]]for x in axes[0]])]),
      dict(name='Fade',uuid=88,min=[0.,0.],max=[1.,1.],defaults=[0.,0.],axis_points=[[0,1],[0]],is_vec2=False,
         bindings=[binding(53,'opacity',[[1.],[0.]])]),
      dict(name='Lift',uuid=89,min=[0.,0.],max=[1.,1.],defaults=[0.,0.],axis_points=[[0,1],[0]],is_vec2=False,
         bindings=[binding(810,'deform',[[[[0.,-15.*t] for j in range(4)]]for t in [0,1]])])]
    data=json.dumps(dict(nodes=root,param=params)).encode()
    out=b'TRNSRTS\0'+u(len(data))+data+b'TEX_SECT'+u(2)
    for color in [(25,49,83,255),(250,161,45,255)]:
        im=Image.new('RGBA',(18,18),color);b=io.BytesIO();im.save(b,fmt);buf=b.getvalue()
        out+=u(len(buf))+bytes([int(fmt=='TGA')])+buf
    file.write_bytes(out)

def check(exe,d):
    d.mkdir(parents=True,exist_ok=False)
    for fmt,ext in [('PNG','inx'),('TGA','inp')]:
        file=d/('Case.'+ext);fixture(file,fmt);dest=d/fmt
        cfg=d/(fmt+'.json')
        cfg.write_text(json.dumps({'axes':{'Comet Tail X':{'id':'ParamReach'}},'expressions':{'Fade':True}}))
        run=[str(exe.resolve()),str(file),str(dest),'--config',str(cfg)]
        subprocess.run(run,check=True)
        raw=next(dest.glob('*.moc3')).read_bytes()
        assert raw[:4]==b'MOC3' and any(dest.glob('*.model3.json'))
        report=json.loads((dest/'LayerPort-report.json').read_text(encoding='utf8'))
        assert report['drawables']==2 and report['parameters']==4
        assert report['expressionFiles'][0]['File']=='expressions/ParamFade.exp3.json'
        assert subprocess.run(run,capture_output=True).returncode!=0
        assert next(dest.glob('*.moc3')).read_bytes()==raw
        if os.environ.get('VTSROOT'):
            from core import Core
            c=Core(next(dest.glob('*.moc3')));i=c.draw.index('Mesh53')
            c.test(dict(ParamReach=1.,ParamCometTailY=-1.,ParamFade=.3,ParamLift=1.))
            center=c.xy[i].mean(0)*[report['ppu'],-report['ppu']]
            assert np.allclose(center,[36.,-48.],atol=.01),center
            assert np.isclose(c.alpha[i],.7)
            print('Verified numeric motion, two-axis interaction, opacity and parent cage')
        print(fmt,'passed')
if __name__=='__main__':check(Path(sys.argv[1]),Path(sys.argv[2]))

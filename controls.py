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
    if n==2 and t in both:return both[t]
    if n==2 and 'eye' in t and ('move' in t or 'gaze' in t):
        side='L' if 'left' in t else 'R' if 'right'in t else ''
        return ['ParamEyeBall'+side+x for x in 'XY']
    single={'headroll':'AngleZ','headyaw':'AngleX','headpitch':'AngleY','headx':'AngleX','heady':'AngleY',
            'mouthwidth':'MouthWidth','mouthform':'MouthForm','mouthopen':'MouthOpenY',
            'eyeblinkleft':'EyeLOpen','eyeblinkright':'EyeROpen','eyeleftblink':'EyeLOpen','eyerightblink':'EyeROpen',
            'blinkleft':'EyeLOpen','blinkright':'EyeROpen','leyeopen':'EyeLOpen','reyeopen':'EyeROpen',
            'lbrow':'BrowLForm','rbrow':'BrowRForm','lbrowup':'BrowLY','rbrowup':'BrowRY',
            'cheekpuff':'CheekPuff','puffwidth':'PuffWidth','flameup':'FlameOn','jacket':'Jacket'}
    if n==1 and t in single:return ['Param'+single[t]]
    s=''.join(re.findall('[a-zA-Z0-9]+',name))[:42] or 'Control'
    return ['Param'+s+('XY'[i] if n>1 else '') for i in range(n)]

def schema(r,overrides):
    axes=[];index={};used=set()
    for name,p in r.params.items():
        rows=grid(p);ids=semantic(name,len(rows));index[name]=[]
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
              'ParamBodyAngleY':('FaceAngleY',[-45,45]),'ParamEyeLOpen':('EyeOpenLeft',[.13,.90]),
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
            UseBlinking=False,UseBreathing=False,OutputLive2D=name,Smoothing=6 if 'Mouth' in name or 'Eye' in name else 15))
    return links

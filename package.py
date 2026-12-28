"""Write a plain Cubism runtime package plus VTube Studio tracking settings."""
from pathlib import Path
import math,re,json
from controls import tracking,token

def dump(path,value):
    path.write_text(json.dumps(value,ensure_ascii=False,allow_nan=False,indent=2),encoding='utf8')

def physics(r,axes,skipped=None):
    controls={p['uuid']:n for n,p in r.params.items()}
    ids={a['id'] for a in axes}
    systems=[];names=[];bound=set()
    for n in r.nodes.values():
        if n.get('type')!='SimplePhysics' or not n.get('enabled',True):continue
        name=controls.get(n.get('param'))
        outputs=[a for a in axes if a['source']==name]
        if not outputs or name in bound:
            if skipped is not None:
                skipped.append(dict(node=n['uuid'],reason='duplicate target' if name in bound else 'no exported target'))
            continue
        inp=[(key,typ,weight)for key,typ,weight in [('ParamAngleX','X',45),('ParamAngleY','X',12),('ParamAngleZ','Angle',35)] if key in ids]
        if not inp:
            inp=[(key,typ,weight) for key,typ,weight in [('ParamBodyAngleX','X',45),('ParamBodyAngleY','X',12),('ParamBodyAngleZ','Angle',35)] if key in ids]
        if not inp:
            if skipped is not None:skipped.append(dict(node=n['uuid'],reason='no motion input'))
            continue
        bound.add(name)
        i='PhysicsSetting'+str(len(systems)+1)
        ins=[dict(Source=dict(Target='Parameter',Id=key),Weight=round(100*weight/sum(u[2] for u in inp),4),Type=typ,Reflect=False)for key,typ,weight in inp]
        outs=[]
        for particle,a in enumerate(outputs,1):
            j=a['axis'];sc=n.get('output_scale',[1.,1.])[j]
            strength=min(abs(sc),1.45)*max(abs(a['min']),abs(a['max']))
            outs.append(dict(Destination=dict(Target='Parameter',Id=a['id']),VertexIndex=particle,
                Scale=round(strength*(.55 if j else .95),5),Weight=90.,Type='Angle',Reflect=bool(sc<0)^bool(a.get('reverse'))))
        damping=min(1.,max(0.,n.get('angle_damping',.5)))
        delay=max(.12,min(.65,(n.get('length',100)/100)**.5*.32/max(n.get('frequency',1.),.5)**.4))
        origin=dict(X=0.,Y=0.)
        particles=[dict(Position=origin,Mobility=1.,Delay=1.,Acceleration=1.,Radius=0.),
                   dict(Position=dict(X=0.,Y=10.),Mobility=round(1.-.35*damping,3),Delay=round(delay,4),Acceleration=1.,Radius=10.)]
        if len(outputs)>1:
            # Relative angle of the second segment drives the second axis.
            # A raw vertical displacement would include the resting link length.
            drag=min(1.,max(0.,n.get('length_damping',damping)))
            particles.append(dict(Position=dict(X=0.,Y=17.),Mobility=round(1.-.4*drag,3),
                                  Delay=round(delay*.75,4),Acceleration=1.,Radius=7.))
        norm=dict(Minimum=-10.,Maximum=10.,Default=0.)
        systems.append(dict(Id=i,Input=ins,Output=outs,Vertices=particles,Normalization=dict(Position=norm,Angle=norm)))
        names.append(dict(Id=i,Name=name))
    if not systems:return None
    meta=dict(PhysicsSettingCount=len(systems),TotalInputCount=sum(len(s['Input'])for s in systems),
              TotalOutputCount=sum(len(s['Output'])for s in systems),VertexCount=sum(len(s['Vertices']) for s in systems),Fps=30.,
              EffectiveForces=dict(Gravity=dict(X=0.,Y=-1.),Wind=dict(X=0.,Y=0.)),PhysicsDictionary=names)
    return dict(Version=3,Meta=meta,PhysicsSettings=systems)

def idle(axes):
    curves=[]
    for a in axes:
        t=token(a['source'])
        if t not in ('flameflow','flameflicker'):continue
        rate=3 if t=='flameflow' else 7
        seg=[]
        for i in range(121):
            phase=2*math.pi*i/120
            y=.65*math.sin(phase*rate+a['axis']*1.57)+.21*math.sin(phase*(rate+2))
            if i:seg.append(0)
            seg.extend([round(i/30.,5),round(y,5)])
        curves.append(dict(Target='Parameter',Id=a['id'],Segments=seg))
    if not curves:return None
    return dict(Version=3,Meta=dict(Duration=4.,Fps=30.,Loop=True,AreBeziersRestricted=True,
           CurveCount=len(curves),TotalSegmentCount=len(curves)*120,TotalPointCount=len(curves)*121,
           UserDataCount=0,TotalUserDataSize=0),Curves=curves)

def sidecars(r,axes,textures,folder,name,settings,report):
    def save(suffix,doc):
        path=folder/(name+suffix);dump(path,doc);return path.name
    cdi=save('.cdi3.json',dict(Version=3,Parameters=[dict(Id=a['id'],GroupId='',Name=a['label'])for a in axes],
            ParameterGroups=[],Parts=[dict(Id='PartRoot',Name=name)]))
    refs=dict(Moc=name+'.moc3',Textures=textures,DisplayInfo=cdi)
    vtrefs={'Model':name+'.model3.json'}
    report['skippedPhysics']=[]
    ph=physics(r,axes,report['skippedPhysics'])
    if ph:refs['Physics']=save('.physics3.json',ph)
    report['physicsApproximation']=[p['Name']for p in ph['Meta']['PhysicsDictionary']] if ph else []
    idleDoc=idle(axes)
    if idleDoc:
        vtrefs['IdleAnimation']=save('.motion3.json',idleDoc)
        refs['Motions']={'Idle':[{'File':vtrefs['IdleAnimation']}]}
    exps=[];hots=[]
    opts=settings.get('expressions',{})
    for a in axes:
        p=r.params.get(a['source'])
        if p is None:continue
        choice=opts.get(a['label'])
        automatic=a['min']==0 and a['max']==1 and not p.get('is_vec2') and (
            any(q['param_name']=='opacity' for q in p['bindings']) or token(a['source']) in ('glassesup','jacket','cheekpuff','flameup','overdrive'))
        if choice is False or (choice is None and not automatic):continue
        value=float(choice) if type(choice) in (float,int) else (a['min'] if a['default']==a['max'] else a['max'])
        sub=folder/'expressions';sub.mkdir(exist_ok=True)
        filename=a['id']+'.exp3.json'
        exp=dict(Type='Live2D Expression',FadeInTime=.23,FadeOutTime=.23,
                 Parameters=[dict(Id=a['id'],Value=value,Blend='Overwrite')])
        dump(sub/filename,exp)
        exps.append(dict(Name=a['label'],File='expressions/'+filename))
        hots.append(dict(Name=a['label'],Action='ToggleExpression',File=filename,
              Triggers=dict(Trigger1='',Trigger2='',ScreenButton=-1),IsGlobal=False,IsActive=True,
              StopsOnLastFrame=False,DeactivateAfterKeyUp=False,DeactivateAfterSeconds=False,
              DeactivateAfterSecondsAmount=10.,FadeSecondsAmount=.23))
    if exps:refs['Expressions']=exps
    groups=[]
    for label,params in [('EyeBlink',['ParamEyeLOpen','ParamEyeROpen']),('LipSync',['ParamMouthOpenY'])]:
        found=[a['id'] for a in axes if a['id'] in params]
        if found:groups.append(dict(Target='Parameter',Name=label,Ids=found))
    save('.model3.json',dict(Version=3,FileReferences=refs,Groups=groups))
    links=tracking(axes)
    saved=dict(Position=dict(x=0.,y=0.,z=0.),Rotation=dict(x=0.,y=0.,z=0.,w=1.),Scale=dict(x=1.,y=1.,z=1.))
    save('.vtube.json',dict(Version=1,Name=name,FileReferences=vtrefs,SavedModelPosition=saved,
         ModelPositionMovement=dict(Use=True,X=4,Y=5,Z=4,SmoothingX=10,SmoothingY=10,SmoothingZ=10),
         PhysicsSettings=dict(Use=True,PhysicsStrength=60,WindStrength=0,DraggingPhysicsStrength=35),
         ParameterSettings=links,Hotkeys=hots,HotkeySettings=dict(UseOnScreenHotkeys=False,
            UseKeyboardHotkeys=True,SendOnScreenHotkeysToPC=False,OnScreenHotkeyAlpha=85)))
    report.update(axes=axes,expressionFiles=exps,tracking=links,texturePages=len(textures),
        limitations=['Secondary warp grids approximate independent key samples. Mixed positions may differ.',
         'Static material tints are baked. Dynamic tint, glow shaders and out-of-plane rotation are not reproduced.',
         'Simple pendulums and recognizable tracking channels are approximations. Session scripts and MIDI profiles stay in Inochi.',
         'Expression hotkeys have no physical shortcuts assigned. Avoid stacking conflicting gestures.'])
    from audit_transfer import audit
    report['propertyTransfer']=audit(r,axes,report)
    if report['propertyTransfer']['nodeTypes'].get('Composite'):
        report['limitations'].append('Composite groups are flattened in local order. Group blending, animated group order and overlapping translucent members can differ.')
    dump(folder/'LayerPort-report.json',report)
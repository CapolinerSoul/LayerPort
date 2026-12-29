"""Lower sampled poses into keyform bands, visibility gates and fitted warp grids."""
from collections import defaultdict
import itertools,math
from sampler import grid
from engine import tris
from controls import schema
from materials import Stack,light_limit
from mocwriter import Writer
import numpy as np

def ordered(a,ids,axes):
    shape=[len(axes[i]['keys']) for i in ids][::-1]
    a=a.reshape(*shape,*a.shape[1:])
    for i,aid in enumerate(ids):
        if axes[aid]['reverse']:a=np.flip(a,len(ids)-1-i)
    return a.reshape(math.prod(shape),*a.shape[len(ids):])

def gate(w,parent,axis,table,nearest,shared):
    # Every multiplicative opacity term gets its own identity transform.
    table=np.asarray(table,float)
    if not axis: return parent
    keys=[w.axes[i]['keys'] for i in axis]
    table=table.reshape(*[len(k) for k in keys])
    for j,aid in enumerate(axis):
        if w.axes[aid]['reverse']:table=np.flip(table,j)
    # Drop constant dimensions and encode nearest-neighbor switches with
    # a very narrow transition at their actual midpoint.
    axis=list(axis)
    for d in reversed(range(len(axis))):
        if np.ptp(table,axis=d).max()<1.e-6:
            table=np.take(table,0,d);axis.pop(d);keys.pop(d)
    if not axis:
        if abs(float(table)-1.)<1.e-6:return parent
        axis=[0];keys=[w.axes[0]['keys']];table=np.full(len(keys[0]),float(table))
        nearest=False
    if nearest:
        for j,row in enumerate(keys):
            k=[row[0]];which=[0]
            for i,(a,b) in enumerate(zip(row,row[1:])):
                if np.allclose(np.take(table,i,j),np.take(table,i+1,j)):continue
                eps=min(.0022*(row[-1]-row[0]),(b-a)*.22)
                k.extend([.5*(a+b)-eps,.5*(a+b)+eps]);which.extend([i,i+1])
            k.append(row[-1]);which.append(len(row)-1)
            keys[j]=k;table=np.take(table,which,j)
    band=tuple(w.map(a,k)for a,k in zip(axis,keys))
    alphas=tuple(np.clip(table.ravel(order='F'),0.,1.))
    key=(parent,band,alphas)
    if key not in shared:shared[key]=w.rotation(parent,band,[(a,0.,0.,0.,1.)for a in alphas])
    return shared[key]

def fit_grid(neutral,delta,ppu,detail=7):
    # Solve a regularized bilinear displacement field. Keep the identity
    # exact for neutral keys and extend the mean motion into unoccupied cells.
    low=neutral.min(0);high=neutral.max(0)
    span=np.maximum(high-low,4./ppu)
    start=low-.075*span;span=span*1.15
    nx,ny=np.clip(np.round(detail*span/np.max(span)),max(2,detail//2),detail).astype(int)
    u=(neutral-start)/span*[nx,ny]
    x,y=np.floor(u).astype(int).T;f,g=(u.T-[x,y])
    i=y*(nx+1)+x;n=(nx+1)*(ny+1)
    a=np.zeros((len(i),n))
    for j,weight in [(0,(1-f)*(1-g)),(1,f*(1-g)),(nx+1,(1-f)*g),(nx+2,f*g)]:
        a[np.arange(len(a)),i+j]=weight
    corners=np.array([(p/nx,q/ny)for q in range(ny+1)for p in range(nx+1)])*span+start
    mean=delta.mean(1,keepdims=True)
    if abs(delta-mean).max()<.0005/ppu:
        corners=np.array([[0,0],[1,0],[0,1],[1,1]])*span+start
        return start,span,1,1,corners[None,:,:]+mean,0.
    # Stabilize unobserved grid points using the local affine fit.
    d=(delta-mean).transpose(1,0,2).reshape(len(i),-1)
    basis=neutral-neutral.mean(0)
    linear=np.linalg.lstsq(basis,d,rcond=.015)[0]
    rem=d-basis@linear
    prior=(corners-neutral.mean(0))@linear
    lap=np.eye(n).reshape(ny+1,nx+1,n)
    smooth=np.concatenate([np.diff(lap,axis=0).reshape(-1,n),np.diff(lap,axis=1).reshape(-1,n)])
    field=np.linalg.solve(a.T@a+(.025 if detail==7 else .002 if detail==19 else .00004)*(smooth.T@smooth)+np.eye(n)*.00012,a.T@rem)+prior
    dev=(a@field-d).reshape(len(i),-1,2)
    err=float(np.sqrt(np.mean(dev**2))*ppu)
    forms=corners[None]+mean+field.reshape(n,-1,2).transpose(1,0,2)
    if detail==7 and (err>.35 or np.max(abs(dev))*ppu>3.0):return fit_grid(neutral,delta,ppu,19)
    return start,span,int(ny),int(nx),forms,err

def parameter_branch(r,k,names):
    """Keep all resting influences along the mesh's parent chain."""
    from types import SimpleNamespace
    lineage=r.lineage(k)
    children=[]
    for node in lineage:
        children=[dict(r.nodes[node],children=children)]
    controls={}
    for name,p in r.params.items():
        local=[b for b in p['bindings'] if b['node'] in lineage]
        if local or name in names:
            controls[name]=dict(p,bindings=local)
    return SimpleNamespace(j={'nodes':children[0]},params=controls)


class JointPoses:
    """Sample the source when local displacement depends on another keyed axis."""
    def __init__(self,r,k,axes,index,changes,affected):
        from sampler import coords
        self.r,self.k=r,k
        self.branch=None
        self.keys={}
        self.nonlinear=set()
        self.cache={}
        for node in r.lineage(k):
            for name,b in affected[node]:
                kind=b['param_name']
                if kind in ('transform.r.z','transform.s.x','transform.s.y') or (
                    kind=='deform' and r.nodes[node]['type']=='MeshGroup'):
                    self.nonlinear.add(name)
        for name in changes:
            rows=[axes[i]['sourceKeys'][::-1] if axes[i]['reverse'] else axes[i]['sourceKeys']
                  for i in index[name]]
            default=r.params[name]['defaults']
            self.keys[name]=[None if np.allclose(v,default[:len(v)],rtol=0,atol=1e-7)
                             else v+[0.]*(2-len(v)) for v in coords(rows)]

    def lookup(self,selected):
        from engine import evaluate
        key=tuple((name,j) for name,j in selected if self.keys[name][j] is not None)
        if len(key)<2 or not any(name in self.nonlinear for name,j in key):
            return None
        if key not in self.cache:
            if self.branch is None:
                self.branch=parameter_branch(self.r,self.k,self.keys)
            pose={name:self.keys[name][j] for name,j in key}
            self.cache[key]=evaluate(self.branch,pose)[self.k][0]
        return self.cache[key]


def reach_fit(r,k,v,changes,driver,second,parent,axes,index,ppu):
    """Sample the parent displacement along the limb's travel, including hidden poses."""
    from engine import evaluate
    from sampler import coords
    branch=parameter_branch(r,k,(driver,parent,second))
    def keys(name):
        return [p+[0.]*(2-len(p)) for p in coords([axes[i]['sourceKeys'][::-1] if axes[i]['reverse'] else axes[i]['sourceKeys']
                       for i in index[name]])]
    positions=[v]
    offsets=[changes[parent]]
    travel=changes[driver]
    distance=np.linalg.norm(travel,axis=2).mean(1)
    if second:
        i=int(distance.argmax())
        j=int(np.linalg.norm(changes[second],axis=2).mean(1).argmax())
        points=v+travel[i]+changes[second][j]
        pair={driver:keys(driver)[i],second:keys(second)[j]}
        positions.append(points)
        # Subtract the actual paired pose so the neutral parent stays an identity.
        rest=evaluate(branch,pair)[k][0]
        offsets.append(np.array([(evaluate(branch,{**pair,parent:other})[k][0]-rest)/ppu for other in keys(parent)]))
    for _ in range(3):
        j=int(distance.argmax())
        if distance[j]*ppu<12:break
        points=v+travel[j]
        value=keys(driver)[j]
        rest=evaluate(branch,{driver:value})[k][0]
        delta=[(evaluate(branch,{driver:value,parent:other})[k][0]-rest)/ppu for other in keys(parent)]
        positions.append(points)
        offsets.append(np.array(delta))
        distance=np.minimum(distance,np.linalg.norm(travel-travel[j],axis=2).mean(1))
    return fit_grid(np.vstack(positions),np.concatenate(offsets,axis=1),ppu,15)

def compile_model(r,samples,texture,overrides,settings,editor=None):
    base,slices,grids=samples
    axes,index=schema(r,overrides)
    ids=list(base);byid={k:j for j,k in enumerate(ids)}
    maxpos=np.maximum.reduce([np.max(np.abs(base[k][0]),0)for k in ids])
    width,height=map(float,settings.get('canvas',np.ceil(maxpos*2.06)))
    ppu=max(width,height)
    if min(width,height)<=0:raise ValueError('Invalid canvas')
    w=Writer(axes,[ppu,width/2,height/2,width,height])
    shared={};affected=defaultdict(list);issues=[];errors=[];plan=[]
    for name,param in r.params.items():
        for q in param['bindings']:affected[q['node']].append((name,q))
    def bindings(name):return [w.map(i,axes[i]['keys'])for i in index[name]]
    # Integer draw-order ranks preserve small fractional depth differences.
    depths={}
    for k in ids:
        ds={}
        for u in r.lineage(k):
            for name,q in affected[u]:
                if q['param_name']=='zSort':
                    z=np.asarray(q['values'],float).ravel(order='F')
                    if np.ptp(z)>1.e-5:ds[name]=ds.get(name,0)+ordered(z,index[name],axes)
        for name in ds:
            a=ds[name].reshape([len(axes[i]['keys']) for i in index[name]],order='F')
            for aid in index[name]:
                keys=axes[aid]['keys'];d=axes[aid]['default']
                j=np.clip(np.searchsorted(keys,d)-1,0,len(keys)-2);f=(d-keys[j])/(keys[j+1]-keys[j])
                a=a[j]*(1-f)+a[j+1]*f
            ds[name]-=float(a)
        depths[k]=ds
    stack=Stack(r,base)
    stack.prepare((k,base[k][1]+sum(z)) for k in ids for z in itertools.product(*depths[k].values()))
    issues.extend(stack.notes)
    for k in ids:
        n=r.nodes[k];v,z,oldalpha,_,_=base[k];v=v/ppu
        blend,group_alpha=stack.material(k)
        alpha=n.get('opacity',1.)*group_alpha
        limited=light_limit(blend,bool(n.get('masks') or k in stack.clips),alpha,settings)
        if limited!=alpha:issues.append([k,'Hard Light opacity limit',alpha,limited])
        alpha=limited
        parent=-1
        for u in r.lineage(k)[::-1]:
            if not r.nodes[u].get('enabled',True):alpha=0.
            if u!=k and r.nodes[u]['type']=='Part':continue
            for name,q in affected[u]:
                if q['param_name']=='opacity':
                    parent=gate(w,parent,index[name],q['values'],q.get('interpolate_mode')=='Nearest',shared)
        changes={}
        for name,arr in grids.items():
            d=arr[:,slices[k],:].astype(float)/ppu-v
            d[np.abs(d)<.0005/ppu]=0
            if np.max(abs(d))>.015/ppu:changes[name]=ordered(d,index[name],axes)
        exact=list(depths[k])
        size=math.prod(len(grids[name]) for name in exact)
        # Keep the strongest individual expression and the draw-order channels
        # on the indexed mesh. Put independent movements on parent grids.
        # Separate local expressions from global transforms. A world-space
        # translation on a small mesh must not pass through its eyelid warp.
        def transform_rank(name):
            ids1=[axes[i]['id'] for i in index[name]]
            if any(i.startswith('ParamBodyAngle') or i=='ParamBodyXMove' for i in ids1):return 0
            if 'ParamAngleZ' in ids1:return 1
            if 'ParamAngleX' in ids1 or 'ParamAngleY' in ids1:return 2
            return 3
        strength={a:float(np.max(abs(d))*ppu) for a,d in changes.items()}
        travel=any(transform_rank(a)==3 and not a.lower().endswith('physics') and val>max(90.,min(ppu*.085,np.ptp(v,axis=0).max()*ppu*.55)) for a,val in strength.items())
        if travel:
            for a in changes:
                if a not in exact and transform_rank(a)==1:
                    exact.append(a);size*=len(grids[a])
        # A narrow, independently deformed accessory with its own depth switch
        # cannot extrapolate a parent head warp reliably over a large rotation.
        pinned=set()
        if travel and depths[k] and len(v)<=160 and any(transform_rank(a)==1 for a in exact):
            for a,binding in affected[k]:
                if (a in changes and a not in exact and transform_rank(a)==2
                        and binding['param_name']=='deform' and size*len(grids[a])<=900):
                    exact.append(a)
                    size*=len(grids[a])
                    pinned.add(a)
        fitted={}
        def priority(a):
            rank=transform_rank(a)
            if rank==3:return strength[a]
            # If a smooth grid loses a sharp bend, spend spare mesh keys on it.
            fitted[a]=fit_grid(v,changes[a],ppu)
            if not travel and fitted[a][-1]>.10:return -1.+min(.99,fitted[a][-1]*.1)
            return -50 if rank==2 else -100
        budget=max(45,min(200,135000//max(len(v),1)))
        for name in sorted(changes,key=priority,reverse=True):
            if name in exact:continue
            precise=name in fitted and not travel and fitted[name][-1]>.10
            rank=transform_rank(name)
            if not precise and rank<2 and len(changes)>1:continue
            if not precise and rank==2 and exact:continue
            cap=max(500,budget) if travel else budget
            # A dense turn must stay inside the translation axes. Otherwise
            # the parent warp also rotates the translation about the origin.
            if travel and len(grids[name])>32 and any(
                b['node']==k and b['param_name']=='transform.r.z'
                for b in r.params[name]['bindings']):
                cap=max(cap,min(900,360000//len(v)))
            if precise:cap=max(cap,min(1800,560000//len(v)))
            if not exact or (size*len(grids[name])<=cap and sum(len(index[a])for a in exact)+len(index[name])<=(5 if precise else 4)):
                exact.append(name);size*=len(grids[name])
        if size*len(v)>4500000 or size>12000:raise ValueError('Excessive draw-order key combinations on '+str(k))
        lo=np.zeros(2);span=np.ones(2)
        # Depth is stored on the mesh. Apply global motion on its parent
        # even if that same parameter must key the mesh's draw order.
        separate = {a for a in depths[k] if a in changes and transform_rank(a)<3 and len(changes)>1}
        if any(transform_rank(a)==3 and a not in exact for a in changes):
            separate.update(a for a in exact if a in changes and a not in pinned and transform_rank(a)==2)
        def hierarchy(name):
            return -1 if axes[index[name][0]]['id']=='ParamBodyXMove' else transform_rank(name)
        reaches={}
        accessory=any(transform_rank(a)==3 and val>max(90.,np.ptp(v,axis=0).max()*ppu*.45) for a,val in strength.items())
        if travel or accessory:
            driver=max((a for a in changes if transform_rank(a)==3),key=strength.get)
            second=max((a for a in changes if a!=driver and transform_rank(a)==3 and strength[a]>25),key=strength.get,default=None)
        for name in sorted((t for t in changes if t not in exact or t in separate),key=hierarchy):
            if (travel or accessory) and transform_rank(name) in (0,2) and len(changes[name])<=64 and len(v)<=3000:
                reaches[name]=fitted[name]=reach_fit(r,k,v,changes,driver,second,name,axes,index,ppu)
            low,scale,rows,cols,forms,err=fitted.get(name) or fit_grid(v,changes[name],ppu)
            # Refine only after choosing direct keyforms so a better fit cannot displace an exact axis.
            if name not in reaches and err>.10 and len(v)<450 and len(changes[name])<=32:
                fine=fit_grid(v,changes[name],ppu,39)
                if fine[-1]<err:low,scale,rows,cols,forms,err=fine
            parent=w.warp(parent,bindings(name),(forms-lo)/span,rows,cols)
            lo,span=low,scale
            if err>.15:errors.append([int(k),name,round(err,3)])
        joint=JointPoses(r,k,axes,index,changes,affected)
        bands=[m for name in exact for m in bindings(name)]
        forms=[]
        for ix in itertools.product(*[range(len(grids[a])) for a in exact[::-1]]):
            active=[(a,j) for a,j in zip(exact,ix[::-1]) if a in changes and a not in separate]
            combined=joint.lookup(active)
            geom=v.copy() if combined is None else combined/ppu
            depth=z
            for name,j in zip(exact,ix[::-1]):
                if combined is None and name in changes and name not in separate:geom+=changes[name][j]
                if name in depths[k]:depth+=depths[k][name][j]
            forms.append((alpha,stack.rank(k,depth),(geom-lo)/span))
        masks=n.get('masks',[])
        if k in stack.clips:masks=[dict(source=stack.clips[k],mode='Mask')]
        neg={m.get('mode','Mask')!='Mask' for m in masks}
        if len(neg)>1:raise ValueError('Mixed positive and inverted masks on '+str(k))
        flag=4|(8 if True in neg else 0)
        flag|={'Multiply':2,'Additive':1,'Add':1,'LinearDodge':1,'Screen':1,'HardLight':1}.get(blend,0)
        if blend not in ('Normal','Multiply','Additive','Add'):issues.append([k,'Approximate blend',blend])
        page,uv=texture[k]
        if editor is not None:
            editor.collect(r,k,axes,index,(width,height),base,alpha,changes,depths[k],exact,separate|set(reaches),hierarchy,reaches,
                           affected,stack,[byid[m['source']] for m in masks],flag,blend,joint)
        w.drawable('Mesh'+str(k),parent,bands,forms,page,uv,tris(n),flag,[byid[m['source']]for m in masks])
        plan.append(dict(jointSamples=len(joint.cache),id='Mesh'+str(k),name=n['name'].strip(chr(0)),blend=blend,masks=[int(m['source']) for m in masks],composites=[int(i) for i,z in stack.groups[k]],direct=[a for a in exact if a not in separate],warps=[a for a in changes if a not in exact or a in separate]))
    return w.encode(),axes,dict(canvas=[width,height],ppu=ppu,parts=plan,drawables=len(ids),parameters=len(axes),deformers=len(w.s[11]),
        warpGrids=len(w.s[19]),keyforms=len(w.s[68]),approximations=issues,warpResiduals=sorted(errors,key=lambda x:-x[-1]))
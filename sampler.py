"""Sample independent source parameter grids including hidden geometry."""
from engine import Rig,evaluate,pts
import itertools,hashlib,json,time,math
from pathlib import Path
import numpy as np

def grid(p):
    # First axis changes fastest in an ordinary Cubism keyform band.
    axes=[]
    for j,a in enumerate(p['axis_points']):
        if not a or len(a)==1:continue
        lo=p['min'][j];hi=p['max'][j]
        if hi<=lo:raise ValueError('Invalid axis range')
        values=[lo+float(v)*(hi-lo) for v in a]
        if not np.isfinite(values).all() or np.any(np.diff(values)<=0):raise ValueError('Invalid key grid')
        axes.append(values)
    return axes

def coords(axes):
    return [list(v[::-1]) for v in itertools.product(*axes[::-1])]

def refine_rotations(r,samples):
    """Sample long rotation arcs between source keys, keeping the original cache reusable."""
    base,slices,groups=samples
    added={}
    remaining=max(0,min(256,(150000000//sum(len(item[0]) for item in base.values()))-
                            sum(len(g) for g in groups.values())-1))
    for name,p in r.params.items():
        xs,ys=p['axis_points']
        if remaining<1 or len(xs)<2 or len(ys)!=1:
            continue
        turns=[np.abs(np.diff(np.asarray(b['values'],float).ravel())) for b in p['bindings']
               if b['param_name']=='transform.r.z' and b.get('interpolate_mode')!='Nearest']
        if not turns:
            continue
        # Extra samples matter most where a long arc also stretches the mesh.
        # Refining every small turn can displace other axes from the key budget.
        rotating={b['node'] for b in p['bindings'] if b['param_name']=='transform.r.z'}
        coupled=any(b['node'] in rotating and b['param_name'] in ('transform.s.x','transform.s.y','deform')
                    for other in r.params.values() if other is not p for b in other['bindings'])
        step=.105 if coupled and np.max(np.sum(turns,axis=1))>=math.pi else .23
        steps=np.clip(np.ceil(np.max(turns,axis=0)/step),1,64 if step<.23 else 32).astype(int)
        if any(b.get('interpolate_mode')=='Nearest' for b in p['bindings']):
            # Odd counts preserve every original nearest-neighbour switch midpoint.
            steps+=1-steps%2
        extra=int(sum(steps)-len(steps))
        if not extra or extra>remaining:
            continue
        segments=[(i,j/n) for i,n in enumerate(steps) for j in range(n)]
        points=[float(xs[i]+(xs[i+1]-xs[i])*t) for i,t in segments]+[xs[-1]]
        rows=[]
        for (i,t),point in zip(segments,points):
            if t==0:
                rows.append(groups[name][i])
            else:
                value=p['min'][0]+point*(p['max'][0]-p['min'][0])
                pose=evaluate(r,{name:[value,0.]})
                rows.append(np.concatenate([pose[k][0] for k in base]))
        rows.append(groups[name][-1])
        groups[name]=np.asarray(rows,dtype=groups[name].dtype)
        p['axis_points'][0]=points
        for binding in p['bindings']:
            values=binding['values']
            def interpolate(i,t):
                if t==0 or binding.get('interpolate_mode')=='Nearest':
                    return values[i+int(t>.5)]
                return ((1-t)*np.asarray(values[i])+t*np.asarray(values[i+1])).tolist()
            binding['values']=[interpolate(i,t) for i,t in segments]+[values[-1]]
        remaining-=extra
        added[name]=extra
    return added


def sample(r,cache=None):
    base=evaluate(r,{})
    ids=list(base)
    total=sum(len(base[k][0]) for k in ids)
    frames=1+sum(int(np.prod([len(a) for a in grid(p)])) for p in r.params.values())
    if total==0 or frames>16000 or frames*total>150000000:
        raise ValueError('Source has no usable geometry or exceeds the 0.2 sampling budget')
    digest=hashlib.sha256(r.path.read_bytes()).hexdigest()
    data=None
    if cache and cache.exists():
        with np.load(cache,allow_pickle=False) as f:
            if str(f['digest'])!=digest:raise ValueError('Cache belongs to a different input. Choose an unused cache path.')
            data=f['samples']
            if data.shape!=(frames,total,2):raise ValueError('Incompatible pose cache')
    if data is None:
        data=np.empty((frames,total,2),np.float32)
        def row(i,state):
            data[i]=np.concatenate([state[k][0] for k in ids])
        row(0,base)
        at=1
        for name,p in r.params.items():
            axes=grid(p)
            for v in coords(axes):
                if np.allclose(v,p['defaults'][:len(v)],rtol=0,atol=1e-7):data[at]=data[0]
                else:row(at,evaluate(r,{name:v+[0.]*(2-len(v))}))
                at+=1
            print('Key poses',at,'/',frames,flush=True)
        if cache:
            with cache.open('xb') as f:np.savez(f,digest=digest,samples=data)
    if not np.isfinite(data).all():raise ValueError('Non-finite vertex positions')
    slices={};start=0
    for k in ids:
        n=len(base[k][0]);slices[k]=slice(start,start+n);start+=n
    groups={}
    start=1
    for name,p in r.params.items():
        count=len(coords(grid(p)));groups[name]=data[start:start+count];start+=count
    return base,slices,groups

if __name__=='__main__':
    import sys
    r=Rig(Path(sys.argv[1]))
    base,slices,groups=sample(r,Path(sys.argv[2]))
    print('sampled',len(base),len(groups))

"""Sample independent source parameter grids including hidden geometry."""
from engine import Rig,evaluate,pts
import itertools,hashlib,json,time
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

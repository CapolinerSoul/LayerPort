"""Read classic Inochi2D containers and evaluate a static 2D pose.
The extension section containing application settings is deliberately ignored.
"""
from pathlib import Path
import json,struct,io,sys,math
from collections import defaultdict
from PIL import Image
import numpy as np

def exact(f,n):
    if not 0 <= n <= 512*1024*1024:
        raise ValueError("Record size outside supported range")
    data=f.read(n)
    if len(data)!=n: raise ValueError("Truncated model")
    return data

def uint(f):
    return struct.unpack(">I",exact(f,4))[0]

def walk(n,parent=None):
    yield n,parent
    for child in n.get("children",[]): yield from walk(child,n)

class Rig:
    def __init__(self,path):
        self.path=path
        self.tex=[]
        with path.open("rb") as f:
            if exact(f,8)!=b'TRNSRTS\0':
                raise ValueError("Expected a classic Inochi2D INX or INP container")
            self.j=json.loads(exact(f,uint(f)))
            if exact(f,8)!=b'TEX_SECT': raise ValueError("No texture table")
            count=uint(f)
            if count>16384: raise ValueError("Texture count outside supported range")
            for i in range(count):
                size=uint(f)
                fmt=exact(f,1)[0]
                self.tex.append((fmt,f.tell(),size))
                f.seek(size,1)
            if f.tell()>path.stat().st_size: raise ValueError("Incomplete texture table")
        self.nodes={}
        self.parents={}
        for n,p in walk(self.j['nodes']):
            k=n['uuid']
            if k in self.nodes: raise ValueError("Duplicate node id")
            self.nodes[k]=n
            self.parents[k]=p['uuid'] if p else None
        self.params={}
        def leaves(items):
            for item in items:
                if 'groupUUID' in item and 'axis_points' not in item:
                    yield from leaves(item.get('children') or [])
                else:
                    yield item
        for p in leaves(self.j.get('param') or []):
            name=p['name'].strip('\0') or 'Control'
            if name in self.params:name+=' '+str(p['uuid'])
            if name in self.params:raise ValueError("Duplicate parameter ID and name")
            self.params[name]=p
        self.parts={k:n for k,n in self.nodes.items() if n['type']=='Part'}
        if not 1<=len(self.parts)<=8000: raise ValueError("Expected 1 to 8000 drawable parts")

    def img(self,i):
        fmt,start,size=self.tex[i]
        if fmt not in [0,1]: raise ValueError("Unsupported texture codec "+str(fmt))
        with self.path.open('rb') as f:
            f.seek(start)
            raw=exact(f,size)
        with Image.open(io.BytesIO(raw),formats=['PNG','TGA']) as im:
            if im.width*im.height>64000000: raise ValueError("Texture too large")
            return np.asarray(im.convert('RGBA'))

    def lineage(self,k):
        ret=[]
        while k is not None:
            ret.append(k);k=self.parents[k]
        return ret

def pts(n): return np.asarray(n['mesh']['verts'],float).reshape(-1,2)
def tris(n): return np.asarray(n['mesh']['indices'],int).reshape(-1,3)
def tri_areas(v,t):
 a,b,c=v[t].transpose(1,0,2);b=b-a;c=c-a
 return b[:,0]*c[:,1]-b[:,1]*c[:,0]
def basic(t):
 x,y=t['trans'][:2];a=t['rot'][2];c,s=math.cos(a),math.sin(a);sx,sy=t['scale']
 return np.array([[sx*c,-sy*s,x],[sx*s,sy*c,y],[0.,0.,1.]])
def tf(mat,v):return v@mat[:2,:2].T+mat[:2,2]
def weights(a,x):
 if len(a)==1:return [(0,1)]
 x=min(max(x,0.),1.)
 i=int(np.clip(np.searchsorted(a,x,'right')-1,0,len(a)-2))
 f=(x-a[i])/(a[i+1]-a[i])
 return [(i,1-f),(i+1,f)] if 1e-9<f<1-1e-9 else [(i+int(f>.5),1)]
def params(r,par):
 off=defaultdict(dict)
 for pname,p in r.params.items():
  val=par.get(pname,p['defaults'])
  if type(val) not in [list,tuple,np.ndarray]:val=[val,0]
  w=[weights(a,(val[i]-p['min'][i])/(p['max'][i]-p['min'][i])) if len(a)>1 else [(0,1.)] for i,a in enumerate(p['axis_points'])]
  for q in p['bindings']:
   key=q['param_name'];m=off[q['node']]
   if key not in ('opacity','zSort','deform') and not key.startswith(('transform.','tint.','screenTint.')):continue
   b=q['values']
   ws=[[max(row,key=lambda item:item[1])[:1]+(1.,)] for row in w] if q.get('interpolate_mode')=='Nearest' else w
   value=sum(np.asarray(b[i][j])*wi*wj for i,wi in ws[0] for j,wj in ws[1])
   if key.startswith('tint.') or key in ('opacity','transform.s.x','transform.s.y'):m[key]=m.get(key,1)*value
   else:m[key]=m.get(key,0)+value
 return off
def pose(n,o):
 t=n['transform'];t2={'trans':np.array(t['trans'])+[o.get('transform.t.'+a,0) for a in 'xyz'],'rot':np.array(t['rot'])+[o.get('transform.r.'+a,0) for a in 'xyz'],'scale':np.array(t['scale'])*[o.get('transform.s.'+a,1) for a in 'xy']}
 return basic(t2)
class Cage:
 def __init__(self,n,off,world):
  self.n=n;self.v=pts(n);self.w=world;self.inv=np.linalg.inv(world);self.dynamic=n.get('dynamic_deformation',False)
  self.t=tris(n);self.off=off
  self.zero=not len(self.t) or np.max(np.abs(off))<.0001
  if self.zero:return
  a,b,c=self.v[self.t].transpose(1,0,2);u=b-a;v=c-a
  self.a=a;den=(u[:,0]*v[:,1]-u[:,1]*v[:,0]);den[np.abs(den)<1e-12]=np.inf
  self.b=np.stack((v[:,1],-v[:,0]),1)/den[:,None]
  self.c=np.stack((-u[:,1],u[:,0]),1)/den[:,None]
 def move(self,p):
  if self.zero or not len(p):return np.zeros_like(p)
  step=max(1,450000//len(self.t))
  if len(p)>step:return np.vstack([self.move(p[j:j+step]) for j in range(0,len(p),step)])
  w=tf(self.inv,p);d=np.floor(w+1e-6)[:,None,:]-self.a
  a=np.einsum('ijk,jk->ij',d,self.b);b=np.einsum('ijk,jk->ij',d,self.c)
  ok=(a>=-1e-6)&(b>=-1e-6)&(a+b<=1.000001)
  ii,jj=np.nonzero(ok);d=w[ii]-self.a[jj];a=(d*self.b[jj]).sum(1);b=(d*self.c[jj]).sum(1)
  delta=np.zeros_like(p)
  delta[ii]=np.einsum('ij,ijk->ik',np.stack((1-a-b,a,b),1),self.off[self.t[jj]])
  return delta@self.w[:2,:2].T
def evaluate(r,par):
 """Return every part, including variants hidden at this pose."""
 for name in par:
  if name not in r.params:raise ValueError("Unknown parameter "+name)
 off=params(r,par);out={}
 def go(n,pre,z,g,opacity):
  k=n['uuid']
  enabled=opacity*bool(n.get('enabled',True))
  opacity=enabled*n.get('opacity',1.)*off[k].get('opacity',1.)
  o=off[k];mat=pre@pose(n,o);z+=n['zsort']+o.get('zSort',0)
  typ=n['type'];nextg=None
  if typ in ('Part','MeshGroup'):
   v=pts(n);orig=tf(mat,v);pos=tf(mat,v+o.get('deform',0))
   if g and len(v):pos+=g.move(pos if g.dynamic else orig)
   if typ=='MeshGroup' and len(v):nextg=Cage(n,(pos-orig)@np.linalg.inv(mat[:2,:2]).T,mat)
   elif typ=='Part':
    color=np.array(n.get('tint',[1.,1.,1.]))*[o.get('tint.'+c,1.) for c in 'rgb']
    screen=np.array(n.get('screenTint',[0.,0.,0.]))+[o.get('screenTint.'+c,0.) for c in 'rgb']
    nextg=g
    out[k]=(pos,float(z),float(opacity),np.clip(color,0,1),np.clip(screen,0,1))
  elif g and g.n.get('translate_children',False):
   mat[:2,2]+=g.move(pre[:2,2][None,:]+np.array(n['transform']['trans'][:2])@pre[:2,:2].T)[0]
  for child in n.get('children',[]):go(child,mat,z,nextg,enabled if typ=='Part' else opacity)
 go(r.j['nodes'],np.eye(3),0,None,1.)
 return out

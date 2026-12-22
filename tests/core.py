"""Run on Windows with a separately installed, user-specified Cubism Core.
Never included with the application. Validate file consistency before instantiation.
"""
import os,sys,ctypes as c
from pathlib import Path
import numpy as np
P=c.c_void_p
I=c.c_int
F=c.c_float
def allocate(n,alignment):
    data=c.create_string_buffer(n+alignment)
    return data,(c.addressof(data)+alignment-1)&-alignment
class Core:
    def __init__(self,path):
        self.lib=c.CDLL(str(Path(os.environ['VTSROOT'])/'VTube Studio_Data/Plugins/x86_64/Live2DCubismCore.dll'))
        def fn(n,r,*a):
            p=getattr(self.lib,'csm'+n)
            p.argtypes=list(a);p.restype=r
            return p
        raw=path.read_bytes()
        self.data,address=allocate(len(raw),64)
        c.memmove(address,raw,len(raw))
        ok=fn('HasMocConsistency',I,P,I)(address,len(raw))
        print('Core',hex(fn('GetVersion',I)()),'consistency',ok,flush=True)
        if not ok:raise ValueError('Runtime consistency check failed')
        handle=fn('ReviveMocInPlace',P,P,I)(address,len(raw))
        if not handle:raise ValueError('Core could not load model')
        size=fn('GetSizeofModel',I,P)(handle)
        self.mem,ptr=allocate(size,16)
        self.model=m=fn('InitializeModelInPlace',P,P,P,I)(handle,ptr,size)
        if not m:raise ValueError('Could not initialize')
        self.update=fn('UpdateModel',None,P)
        self.update(m)
        def get(k,t):return fn('Get'+k,t,P)(m)
        self.n=get('DrawableCount',I);self.p=get('ParameterCount',I)
        self.names=[b.decode() for b in get('ParameterIds',c.POINTER(c.c_char_p))[:self.p]]
        self.draw=[b.decode() for b in get('DrawableIds',c.POINTER(c.c_char_p))[:self.n]]
        def arr(k,n,typ=F):
            return np.ctypeslib.as_array(get(k,c.POINTER(typ)),shape=(n,))
        self.params=arr('ParameterValues',self.p)
        self.orig=arr('ParameterDefaultValues',self.p).copy()
        self.alpha=arr('DrawableOpacities',self.n)
        self.order=arr('DrawableRenderOrders',self.n,I)
        self.z=arr('DrawableDrawOrders',self.n,I)
        self.counts=arr('DrawableVertexCounts',self.n,I)
        ptrs=get('DrawableVertexPositions',c.POINTER(c.POINTER(F)))
        self.xy=[np.ctypeslib.as_array(ptrs[i],shape=(int(self.counts[i]),2))for i in range(self.n)]
        self.test({})
    def test(self,values):
        self.params[:]=self.orig
        for k,v in values.items():self.params[self.names.index(k)]=v
        self.update(self.model)
        if not np.all(np.isfinite(self.alpha)):raise ValueError('Nonfinite opacity')
        if not all(np.isfinite(d).all()for d in self.xy):raise ValueError('Nonfinite coordinates')
        if sorted(self.order.tolist())!=list(range(self.n)):raise ValueError('Invalid draw order')
if __name__=='__main__':
    core=Core(Path(sys.argv[1]))
    print('params',core.p,'meshes',core.n,'vertices',sum(core.counts),'visible',sum(core.alpha>.001),'first',core.xy[0][:2])
    if len(sys.argv)>2:
        for a,b in [(0,0),(0,1),(1,0),(1,1),(.5,.25)]:
            core.test({'X':a,'Y':b})
            print(a,b,core.xy[0].round(3).tolist(),core.alpha.tolist())

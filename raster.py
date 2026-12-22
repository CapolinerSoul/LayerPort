"""Rasterize the rig's indexed texture triangles at pixel centers.
Use bounded vector batches. Keep alpha coverage when triangles overlap.
"""
import numpy as np
from engine import tris

def raster(n,state,tex,scale,origin,samples):
    pos,z,opacity,tint,screen=state
    v=pos*scale+origin
    t=tris(n)
    uv=np.array(n["mesh"]["uvs"]).reshape(-1,2)
    if not len(v) or not len(t): return None
    if len(v)!=len(uv) or t.min()<0 or t.max()>=len(v): raise ValueError("Invalid part mesh")
    if not np.isfinite(v).all() or not np.isfinite(uv).all() or abs(v).max()>1000000:
        raise ValueError("Invalid coordinates")
    lo=np.floor(v.min(0)).astype(int)
    hi=np.ceil(v.max(0)).astype(int)
    w,h=map(int,hi-lo)
    if w<1 or h<1:return None
    if w>24000 or h>24000 or w*h>48000000:raise ValueError("Part exceeds safe dimensions")
    ss=samples if w*h*samples*samples<=16000000 else 1
    w*=ss;h*=ss
    vertices=(v-lo)*ss
    colors=np.zeros((h*w,4),np.uint8)
    th,tw=tex.shape[:2]
    tc=uv*[tw,th]-.5
    p=vertices[t]
    start=np.maximum(0,np.ceil(p.min(1)-.5000001).astype(np.int64))
    end=np.minimum([w,h],np.floor(p.max(1)+.5000001).astype(np.int64))
    a,b,c=p.transpose(1,0,2)
    bx,by=(b-a).T;cx,cy=(c-a).T
    det=bx*cy-by*cx
    dx,dy=np.maximum(0,end-start).T
    size=dx*dy
    size[abs(det)<1.e-9]=0
    sums=np.cumsum(size)
    if sums[-1]>500000000: raise ValueError("Excessive triangle fill cost")
    first=sums-size
    for left in range(0,int(sums[-1]),220000):
        q=np.arange(left,min(left+220000,sums[-1]),dtype=np.int64)
        it=np.searchsorted(sums,q,side="right")
        local=q-first[it]
        y,x=np.divmod(local,dx[it])
        x+=start[it,0];y+=start[it,1]
        X=x+.5-a[it,0];Y=y+.5-a[it,1]
        B=(X*cy[it]-Y*cx[it])/det[it]
        C=(Y*bx[it]-X*by[it])/det[it]
        m=(B>=-1.e-7)&(C>=-1.e-7)&(B+C<=1.0000001)
        if not m.any():continue
        ix=y[m]*w+x[m];B=B[m,None];C=C[m,None]
        i,j,k=t[it[m]].T
        pt=tc[i]*(1.-B-C)+tc[j]*B+tc[k]*C
        xx,yy=np.floor(pt).astype(np.int64).T
        f,g=(pt.T-[xx,yy]).astype(np.float32)
        f=f[:,None];g=g[:,None]
        X0=np.clip(xx,0,tw-1);X1=np.clip(xx+1,0,tw-1)
        Y0=np.clip(yy,0,th-1);Y1=np.clip(yy+1,0,th-1)
        value=((1-g)*((1-f)*tex[Y0,X0]+f*tex[Y0,X1])+g*((1-f)*tex[Y1,X0]+f*tex[Y1,X1]))
        value=np.clip(value+.5,0,255).astype(np.uint8)
        np.maximum.at(colors[:,3],ix,value[:,3])
        best=value[:,3]==colors[ix,3]
        colors[ix[best]]=value[best]
    data=colors.reshape(h,w,4)
    if ss>1:data=np.rint(data.reshape(h//ss,ss,w//ss,ss,4).mean(axis=(1,3),dtype=np.float32)).astype(np.uint8)
    mask=data[:,:,3]>0
    if not mask.any():return None
    y=np.flatnonzero(mask.any(1));x=np.flatnonzero(mask.any(0))
    data=data[y[0]:y[-1]+1,x[0]:x[-1]+1].copy()
    for j in range(0,len(data),192):
        d=data[j:j+192]
        rgb=d[:,:,:3].astype(np.float32)/np.maximum(d[:,:,3:],1)
        rgb*=tint
        rgb+=(1.-rgb)*screen
        d[:,:,:3]=np.clip(rgb*255+.5,0,255).astype(np.uint8)
        d[d[:,:,3]==0]=0
    return int(lo[0]+x[0]),int(lo[1]+y[0]),data

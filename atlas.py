"""Pack source diffuse textures with transparent outside-UV margins and material variants."""
import numpy as np
from collections import defaultdict
from PIL import Image
import math

def pack(r,base,directory,size=4096,straight=False):
    groups=defaultdict(list)
    for k in base:
        n=r.parts[k];ti=n['textures'][0]
        groups[ti,tuple(base[k][3]),tuple(base[k][4])].append(k)
    info=[]
    for key,ids in groups.items():
        ti,tint,screen=key
        if not 0<=ti<len(r.tex):raise ValueError('Missing diffuse texture for '+str(ids[0]))
        h,w=r.img(ti).shape[:2]
        coords=np.vstack([np.array(r.parts[k]['mesh']['uvs']).reshape(-1,2) for k in ids])
        if not np.isfinite(coords).all() or abs(coords).max()>16: raise ValueError('Bad UV range')
        x,y=np.floor(coords.min(0)*[w,h]).astype(int)-4
        right,bottom=np.ceil(coords.max(0)*[w,h]).astype(int)+4
        width=int(right-x);height=int(bottom-y)
        if width>8192 or height>8192:raise ValueError('Texture over 8192 pixels. Reduce source dimensions.')
        info.append((width,height,key,ids,int(x),int(y)))
    layouts=[]
    for rect in sorted(info,key=lambda e:-max(e[:2])):
        w,h=rect[:2]
        best=None
        for index,(cap,free,placed) in enumerate(layouts):
            for j,(x,y,fw,fh) in enumerate(free):
                if fw>=w and fh>=h:
                    score=(min(fw-w,fh-h),max(fw-w,fh-h),index,j)
                    if best is None or score<best:best=score
        if best is None:
            cap=max(size,1<<(max(w,h)-1).bit_length())
            index=len(layouts);free=[(0,0,cap,cap)];placed=[]
            layouts.append((cap,free,placed));j=0
        else:
            _,__,index,j=best
            cap,free,placed=layouts[index]
        x,y,_,__=free[j];placed.append((x,y,rect))
        next_free=set()
        for l,t,fw,fh in free:
            b=t+fh;rt=l+fw
            if rt<=x or l>=x+w or b<=y or t>=y+h:next_free.add((l,t,fw,fh));continue
            if l<x:next_free.add((l,t,x-l,fh))
            if t<y:next_free.add((l,t,fw,y-t))
            if rt>x+w:next_free.add((x+w,t,rt-x-w,fh))
            if b>y+h:next_free.add((l,y+h,fw,b-y-h))
        free[:]=[a for a in sorted(next_free) if not any(a!=b and b[0]<=a[0] and b[1]<=a[1] and b[0]+b[2]>=a[0]+a[2] and b[1]+b[3]>=a[1]+a[3] for b in next_free)]
    uvmap={};files=[]
    
    for page,(_,__,pieces) in enumerate(layouts):
        width=max(64,1<<(max(int(x+rec[0]) for x,y,rec in pieces)-1).bit_length())
        height=max(64,1<<(max(int(y+rec[1]) for x,y,rec in pieces)-1).bit_length())
        canvas=np.zeros((height,width,4),np.uint8)
        for x,y,(tw,th,(ti,tint,screen),ids,cx,cy) in pieces:
            arr=r.img(ti);h,w=arr.shape[:2]
            l,t=max(cx,0),max(cy,0);right,bottom=min(cx+tw,w),min(cy+th,h)
            if l>=right or t>=bottom:raise ValueError('UVs entirely outside source texture')
            for j in range(t,bottom,128):
                src=arr[j:min(j+128,bottom),l:right]
                rgb=src[:,:,:3].astype(np.float32)
                if straight:rgb/=255.
                else:rgb/=np.maximum(src[:,:,3:],1)
                rgb*=tint;rgb+=(1-rgb)*screen
                dx=x+l-cx;dy=y+j-cy
                region=canvas[dy:dy+len(src),dx:dx+right-l]
                region[:,:,:3]=np.clip(rgb*255.+.5,0,255).astype(np.uint8)
                region[:,:,3]=src[:,:,3]
                region[src[:,:,3]==0]=0
            for k in ids:
                uv=np.array(r.parts[k]['mesh']['uvs']).reshape(-1,2)
                coords=(uv*[w,h]+[x-cx,y-cy])/[width,height]
                if coords.min()<0 or coords.max()>1:raise ValueError('Atlas UV overflow')
                uvmap[k]=(page,coords)
        texdir='textures.'+str(max(width,height))
        (directory/texdir).mkdir(exist_ok=True)
        files.append(texdir+'/sheet_%02d.png'%page)
        Image.fromarray(canvas).save(directory/files[-1],compress_level=3)
        print('Packed texture page',page+1,width,height,flush=True)
    return files,uvmap

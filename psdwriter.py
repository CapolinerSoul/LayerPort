"""8-bit RGB layered PSD with a composite image and optional user masks."""
import struct
import numpy as np
from PIL import ImageCms
from psd_tools.compression import _rle

def big(spec,*args):return struct.pack('>'+spec,*args)
def block(s):return big('I',len(s))+s
def pad(s,n):return s+bytes(-len(s)%n)

def scanlines(a):
    rows=[_rle.encode(row.tobytes()) for row in a]
    return np.array([len(row) for row in rows],dtype='>u2').tobytes(),b''.join(rows)
def channel(a):return b'\0\1'+b''.join(scanlines(a))

def record(p,idx,bake):
    data=p['pixels']
    mask=p.get('mask')
    h,w=data.shape[:2];x,y=p['xy']
    bounds=big('iiii',y,x,y+h,x+w)
    opacity=data[:,:,3]
    if mask is not None and bake:
        opacity=((opacity.astype(np.uint16)*mask+127)//255).astype(np.uint8)
        mask=None
    channels=[(-1,channel(opacity))]+[(i,channel(data[:,:,i])) for i in range(3)]
    if mask is not None:channels.append((-2,channel(mask)))
    name=p['name'];ascii_name=name.encode('ascii','replace')[:240]
    info=block(bounds+bytes(4) if mask is not None else b'')+block(b'')
    info+=pad(bytes([len(ascii_name)])+ascii_name,4)
    unicode_name=name.encode('utf-16-be')
    info+=b'8BIMluni'+block(big('I',len(unicode_name)//2)+unicode_name)
    info+=b'8BIMlyid'+block(big('I',idx))
    head=bounds+big('H',len(channels))+b''.join(big('hI',i,len(c))for i,c in channels)
    head+=b'8BIM'+p['mode']+bytes([p['opacity'],0,0 if p['visible'] else 2,0])+block(info)
    return head,b''.join(c for _,c in channels)

def composite(pieces,w,h):
    dst=np.zeros((h,w,4),np.uint8)
    for p in pieces:
        if not p['visible']: continue
        src=p['pixels'];x,y=p['xy'];mask=p.get('mask')
        l=max(0,-x);r=min(w-x,src.shape[1]);t=max(0,-y);b=min(h-y,src.shape[0])
        if l>=r or t>=b:continue
        for j in range(t,b,128):
            sl=slice(j,min(j+128,b))
            region=dst[j+y:min(j+128,b)+y,l+x:r+x]
            a=region.astype(np.float32)/255.
            d=src[sl,l:r].astype(np.float32)/255.
            cb=a[:,:,:3];ab=a[:,:,3:];cs=d[:,:,:3];sa=d[:,:,3:]*(p['opacity']/255.)
            if mask is not None:sa*=mask[sl,l:r,None]/255.
            if p['mode']==b'mul ':blend=cs*cb
            elif p['mode']==b'hLit':blend=np.where(cs<.5,2*cs*cb,1-2*(1-cs)*(1-cb))
            elif p['mode']==b'scrn':blend=1-(1-cs)*(1-cb)
            elif p['mode']==b'lddg':blend=np.minimum(1,cs+cb)
            else:blend=cs
            alpha=sa+ab*(1-sa)
            rgb=(cb*ab*(1-sa)+cs*sa*(1-ab)+blend*sa*ab)/np.maximum(alpha,1.e-8)
            region[:,:,:3]=np.clip(rgb*255+.5,0,255).astype(np.uint8)
            region[:,:,3:]=np.clip(alpha*255+.5,0,255).astype(np.uint8)
    if not dst[:,:,3].any():raise ValueError('Nothing visible on canvas. Check the pose or use automatic bounds.')
    return dst

def save(f,pieces,merged,bake):
    h,w=merged.shape[:2]
    f.write(b'8BPS'+big('H6xHIIHH',1,4,h,w,8,3)+block(b''))
    srgb=ImageCms.ImageCmsProfile(ImageCms.createProfile('sRGB')).tobytes()
    f.write(block(b'8BIM'+big('H',1039)+bytes(2)+pad(block(srgb),2)))
    records=[];payload=[]
    for i,p in enumerate(pieces,1):
        head,data=record(p,i,bake)
        records.append(head);payload.append(data)
    heads=big('h',-len(pieces))+b''.join(records)
    size=len(heads)+sum(map(len,payload))
    if size>1800000000:raise ValueError('PSD limit reached. Reduce export scale.')
    f.write(big('II',size+size%2+8,size+size%2));f.write(heads)
    for part in payload:f.write(part)
    f.write(bytes(size%2+4))
    lines=[scanlines(merged[:,:,i])for i in range(4)]
    f.write(b'\0\1')
    for k in range(2):
        for item in lines:f.write(item[k])
    if f.tell()>2000000000:raise ValueError("PSD is over 2 GB. Reduce scale.")

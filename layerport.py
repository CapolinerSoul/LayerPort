"""LayerPort. Offline classic Inochi2D to layered Photoshop exporter."""
import argparse
import json
import sys
from pathlib import Path
import numpy as np
from engine import Rig,evaluate
from raster import raster
from psdwriter import composite,save

MODES={"Normal":b"norm","Multiply":b"mul ","HardLight":b"hLit","Screen":b"scrn","LinearDodge":b"lddg","AddGlow":b"lddg"}

def clean(s):
    return ' '.join(''.join(' ' if (ord(c)<32 or c in '/\\:') else c for c in s).split())[:100] or 'Part'

def poses(r,cfg):
    default=cfg.get("pose",{})
    current=evaluate(r,default)
    chosen={k:(v,"Base") for k,v in current.items()}
    # A layer-specific alternate pose lets a modeler recover hidden variants
    # even when the animation collapses their meshes in the base pose.
    for extra in cfg.get('alternates',[]):
        pose=evaluate(r,{**default,**extra["pose"]})
        for k in extra["parts"]:
            if current[k][2]>.001:raise ValueError("Alternate would move visible part "+str(k))
            chosen[k]=(pose[k],extra["name"])
    return current,chosen

def attach_masks(pieces,warnings):
    by_id={p["id"]:p for p in pieces}
    for p in pieces:
        masks=p['masks']
        if not masks:continue
        x,y=p["xy"];h,w=p['pixels'].shape[:2]
        gain=np.zeros((h,w),np.uint8)
        loss=np.zeros_like(gain)
        positive=False
        for item in masks:
            source=by_id.get(item['source'])
            if source is None:
                warnings.append(p['name']+' missing mask source')
                continue
            add=item.get('mode','Mask')=='Mask'
            positive|=add
            sx,sy=source["xy"];src=source["pixels"][:,:,3]
            dx=sx-x;dy=sy-y
            x0=max(0,dx);x1=min(w,dx+src.shape[1])
            y0=max(0,dy);y1=min(h,dy+src.shape[0])
            if x0>=x1 or y0>=y1:continue
            region=(gain if add else loss)[y0:y1,x0:x1]
            np.maximum(region,src[y0-dy:y1-dy,x0-dx:x1-dx],out=region)
        if not positive:gain[:]=255
        p['mask']=np.minimum(gain,255-loss)
        if not np.any((p['pixels'][:,:,3]>0)&(p['mask']>0)):
            warnings.append(p['name']+' outside mask at this pose')

def export(src,target,cfg,both=False,scale=1.,samples=1):
    if src.suffix.lower() not in ('.inx','.inp') or target.suffix.lower()!='.psd':
        raise ValueError("Expected an INX or INP input and a PSD output")
    if not .02<=scale<=8:raise ValueError("Use a scale from 0.02 to 8")
    files=[target]
    if both:files.append(target.with_name(target.stem+" - Cubism.psd"))
    files.append(target.with_suffix('.layers.json'))
    for path in files:
        if path.exists():raise FileExistsError("Choose another output name. Already exists: "+str(path))
    r=Rig(src);current,chosen=poses(r,cfg)
    print("Found",len(current),"parts and",len(r.params),"parameters",flush=True)
    if "canvas" in cfg:
        w,h=map(int,cfg["canvas"]);origin=np.array([w,h])/2
    else:
        bounds=[v[0]*scale for v,_ in chosen.values() if len(v[0])]
        lo=np.floor(np.min([a.min(0)for a in bounds],axis=0))-24
        hi=np.ceil(np.max([a.max(0)for a in bounds],axis=0))+24
        w,h=map(int,hi-lo);origin=-lo
    if w<1 or h<1 or max(w,h)>24000 or w*h>80000000:raise ValueError("Canvas too large. Try a smaller scale.")
    warnings=[];pieces=[];total=0
    for j,(k,(state,tag)) in enumerate(chosen.items()):
        n=r.nodes[k]
        name=clean(cfg.get("names",{}).get(str(k),n['name']))+" ["+str(k)+"]"
        texture=n.get("textures",[4294967295])[0]
        if texture<0 or texture>=len(r.tex):
            warnings.append(name+" has no diffuse texture")
            continue
        if j%10==0: print("Sampling",j+1,"of",len(current),flush=True)
        pixels=raster(n,state,r.img(texture),scale,origin,samples)
        if pixels is None:
            warnings.append(name+" is empty at the selected pose")
            continue
        x,y,rgba=pixels
        total+=rgba.size
        if total>1200000000:raise ValueError("Too much layer data. Try a smaller scale.")
        if x<0 or y<0 or x+rgba.shape[1]>w or y+rgba.shape[0]>h:
            warnings.append(name+" extends outside the canvas")
        mode=n.get("blend_mode","Normal")
        if mode not in MODES:warnings.append(name+" using Normal for "+mode)
        is_on=current[k][2]>.001
        alpha=state[2] if state[2]>.001 else n.get("opacity") or 1
        lineage=[clean(r.nodes[u]['name']) for u in r.lineage(k)[1:][::-1]]
        pieces.append(dict(id=k,name=name,path=lineage,pose=tag,z=state[1],visible=is_on,
                     opacity=int(round(min(alpha,1.)*255)),xy=[x,y],size=list(rgba.shape[:2][::-1]),
                     blend=mode,mode=MODES.get(mode,b'norm'),masks=n.get('masks',[]),pixels=rgba))
    pieces.sort(key=lambda p:-p["z"])
    attach_masks(pieces,warnings)
    report=dict(format=1,canvas=[w,h],origin=origin.tolist(),scale=scale,
         parameters=[{k:p[k] for k in ('name','min','max','defaults','axis_points') if k in p} for p in r.params.values()],
         layers=[{k:v for k,v in p.items() if k not in ('pixels','mask','mode')} for p in pieces],
         warnings=warnings)
    report['pose']=cfg.get('pose',{})
    for p in report['parameters']:p['name']=p['name'].strip('\0')
    print("Compositing",len(pieces),"layers at",w,"x",h,flush=True)
    merged=composite(pieces,w,h)
    made=[]
    try:
        for i,file in enumerate(files[:-1]):
            print("Writing",file,flush=True)
            with file.open('xb') as f:
                made.append(file)
                save(f,pieces,merged,bool(i))
        with files[-1].open('x',encoding='utf8') as f:
            made.append(files[-1])
            json.dump(report,f,ensure_ascii=False,indent=2,allow_nan=False)
    except BaseException:
        for file in made:
            try:file.unlink()
            except OSError:pass
        raise
    print("Finished.",len(warnings),"notes in layer index.")
    return files,len(warnings)

def main():
    parser=argparse.ArgumentParser(description="Extract editable artwork from a classic Inochi2D model.")
    parser.add_argument('source',type=Path,nargs='?')
    parser.add_argument('output',type=Path,nargs='?')
    parser.add_argument('--config',type=Path,help='Optional JSON pose settings')
    parser.add_argument('--scale',type=float,default=1.)
    parser.add_argument('--samples',type=int,default=1,choices=[1,2,3])
    parser.add_argument('--cubism',action='store_true',help='Also write a copy with masks applied')
    a=parser.parse_args()
    gui=a.output is None
    if gui:
        import tkinter as tk
        from tkinter import filedialog,messagebox
        root=tk.Tk();root.withdraw()
    try:
        if a.source is None:
            s=filedialog.askopenfilename(title='Choose an Inochi2D model',filetypes=[('Inochi2D','*.inx *.inp')])
            if not s:return 0
            a.source=Path(s)
        if gui:
            s=filedialog.asksaveasfilename(title='Save new layered PSD',initialdir=str(a.source.parent),
                 initialfile=a.source.stem+' - Layers.psd',defaultextension='.psd',filetypes=[('Photoshop','*.psd')])
            if not s:return 0
            a.output=Path(s)
            if not a.cubism:
                a.cubism=messagebox.askyesno('LayerPort','Also save a Cubism import copy with the layer masks applied?')
        settings=json.loads(a.config.read_text(encoding='utf-8-sig')) if a.config else {}
        results,count=export(a.source,a.output,settings,a.cubism,a.scale,a.samples)
        if gui:messagebox.showinfo('LayerPort','Saved '+str(len(results))+' files. Review the layer index for '+str(count)+' notes.\n\n'+str(a.output))
        return 0
    except Exception as err:
        print('Export failed:',str(err),file=sys.stderr)
        if gui:messagebox.showerror('LayerPort',str(err))
        return 1

if __name__=='__main__':sys.exit(main())

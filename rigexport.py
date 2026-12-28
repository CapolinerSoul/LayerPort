"""Convert a classic Inochi2D model to an experimental VTS folder."""
import argparse, json, sys, re
from pathlib import Path
from sampler import Rig,sample,refine_rotations
from atlas import pack
from geometry import compile_model
from package import sidecars,physics
from version import VERSION

def run(src,dest,settings=None,cache=None,session=False,profile=None,editable=False):
    settings=settings or {}
    if src.suffix.lower() not in ['.inp','.inx']:raise ValueError('Select a classic INX or INP model')
    if dest.exists():raise FileExistsError('Choose a new folder. Output already exists: '+str(dest))
    name=re.sub('[^A-Za-z0-9_-]+','_',dest.name).strip('_')[:48] or 'Avatar'
    r=Rig(src)
    print('Sampling',len(r.parts),'parts,',len(r.params),'source parameters',flush=True)
    from materials import prepare_reveals
    reveals=prepare_reveals(r,settings)
    samples=sample(r,cache)
    extra=refine_rotations(r,samples)
    stage=dest.with_name(dest.name+'.in-progress')
    stage.mkdir(parents=True,exist_ok=False)
    textures,tex=pack(r,samples[0],stage,straight=settings.get('straightAlpha',False))
    editor=None
    if editable:
        from editable import Editable
        editor=Editable(settings.get('straightAlpha',False))
    raw,axes,report=compile_model(r,samples,tex,settings.get('axes',{}),settings,editor)
    report['extraRotationKeys']=extra
    if editor:
        (stage/'Editable').mkdir()
        report['editable']=editor.write(stage/'Editable'/(name+'.cmo3'),axes,report['canvas'],physics(r,axes))
    (stage/(name+'.moc3')).write_bytes(raw)
    report["approximations"].extend(reveals)
    sidecars(r,axes,textures,stage,name,settings,report)
    if session or profile:
        from bindings import transfer
        result=transfer(r,axes,stage,name,profile,settings.get('session',{}))
        report['tracking']=result.pop('tracking')
        report['session']=result
        from audit_transfer import audit
        report['propertyTransfer']=audit(r,axes,report)
        report['limitations']=[s for s in report['limitations'] if 'Session scripts' not in s]
        report['limitations'].append('The optional bridge requires Puppetstring or a compatible VMC source. Damping and tracking clips are approximate.')
        (stage/'LayerPort-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf8')
        print('Session controls',result['linked'],'MIDI notes',len(result['midi']),'skipped',len(result['skipped']),flush=True)
    if dest.exists():raise FileExistsError(dest)
    stage.rename(dest)
    print('Exported',len(axes),'axes and',report['drawables'],'drawables to',dest,flush=True)
    return report

def main():
    api=argparse.ArgumentParser(description='Experimental Inochi2D to VTube Studio runtime exporter')
    api.add_argument('model',nargs='?',type=Path)
    api.add_argument('folder',nargs='?',type=Path)
    api.add_argument('--config',type=Path)
    api.add_argument('--cache',type=Path,help='New private NPZ path for sampled poses or a previous LayerPort cache')
    api.add_argument('--editable',action='store_true',help='Also write an experimental Cubism Editor project')
    api.add_argument('--session',action='store_true',help='Transfer supported Session controls to a local bridge profile')
    api.add_argument('--puppetstring',type=Path,help='Select Puppetstring user-preferences.json (implies --session)')
    args=api.parse_args();gui=args.folder is None
    if gui:
        import tkinter as tk
        from tkinter import filedialog,messagebox,simpledialog
        root=tk.Tk();root.withdraw()
    try:
        if args.model is None:
            p=filedialog.askopenfilename(title='Choose an Inochi model',filetypes=[('Inochi2D','*.inx *.inp')])
            if not p:return 0
            args.model=Path(p)
        if gui:
            p=filedialog.askdirectory(title='Choose a parent directory for the new VTS model folder',initialdir=str(args.model.parent))
            if not p:return 0
            name=simpledialog.askstring(f'LayerPort {VERSION}','New model folder name',initialvalue=args.model.stem+' VTS')
            if not name:return 0
            if name!=Path(name).name or name in ('.','..') or ':'in name:raise ValueError('Choose a simple folder name')
            args.folder=Path(p)/name
        if args.cache and (args.cache.suffix.lower()!='.npz' or args.cache.resolve()==args.model.resolve()):raise ValueError('Use a separate .npz file for cache')
        cfg=json.loads(args.config.read_text(encoding='utf-8-sig')) if args.config else {}
        report=run(args.model,args.folder,cfg,args.cache,args.session,args.puppetstring,args.editable)
        if gui:messagebox.showinfo(f'LayerPort {VERSION}','Runtime exported. Review LayerPort-report.json before streaming.\n\n'+str(args.folder))
        return 0
    except Exception as e:
        print(type(e).__name__,e,file=sys.stderr)
        if gui:messagebox.showerror(f'LayerPort {VERSION}',str(e))
        return 1
if __name__=='__main__':sys.exit(main())
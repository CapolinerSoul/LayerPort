"""Desktop launcher and command line. The optional bridge uses loopback only."""
import sys,os
from version import VERSION
from pathlib import Path
os.environ.setdefault('OPENBLAS_NUM_THREADS','1')

def desktop(source=None):
    import tkinter as tk
    from tkinter import filedialog,messagebox,ttk
    import json,threading,queue,contextlib
    import rigexport,layerport
    root=tk.Tk();root.title(f"LayerPort  {VERSION}");root.configure(bg='#15191f')
    root.resizable(True,False);root.minsize(590,420)
    root.columnconfigure(0,weight=1)
    base=tk.Frame(root,bg='#15191f',padx=26,pady=22)
    base.grid(sticky='nsew');base.columnconfigure(0,weight=1)
    def label(text,size=10,fg='#c1c9d5',bold=False):
        return tk.Label(base,text=text,font=('Segoe UI',size,'bold' if bold else 'normal'),
                        anchor='w',bg='#15191f',fg=fg,justify='left',bd=0)
    label('LayerPort',22,'#f0f5fc',True).grid(row=0,column=0,sticky='w')
    label(f'{VERSION}   /   WINDOWS',9,'#89d3c2',True).grid(row=0,column=1,sticky='e')
    label('Export a classic Inochi2D model to VTube Studio or Photoshop.').grid(row=1,columnspan=2,sticky='w',pady=(3,18))
    src=tk.StringVar(value=str(source or ''));out=tk.StringVar();cfg=tk.StringVar()
    def pick_src():
        x=filedialog.askopenfilename(filetypes=[('Inochi2D','*.inx *.inp')])
        if x:src.set(x);out.set(str(Path(x).parent))
    def pick_out():
        x=filedialog.askdirectory(initialdir=out.get() or None)
        if x:out.set(x)
    def pick_cfg():
        x=filedialog.askopenfilename(filetypes=[('JSON settings','*.json')])
        if x:cfg.set(x)
    if source:out.set(str(Path(source).parent))
    for j,(title,var,choose)in enumerate([('Model file',src,pick_src),('Save in',out,pick_out),('Optional JSON settings',cfg,pick_cfg)]):
        row=2+2*j
        label(title,9).grid(row=row,columnspan=2,sticky='w')
        tk.Entry(base,textvariable=var,bg='#282f3b',fg='white',insertbackground='white',relief='flat',
                 font=('Segoe UI',10),width=54).grid(row=row+1,column=0,sticky='ew',ipady=6,pady=(4,12))
        tk.Button(base,text='Browse',command=choose,relief='flat',bg='#343d4b',fg='white',width=11,
                  cursor='hand2').grid(row=row+1,column=1,padx=(10,0),pady=(4,12),ipady=2,sticky='ew')
    kind=tk.StringVar(value='VTube Studio rig')
    combo=ttk.Combobox(base,textvariable=kind,state='readonly',
           values=('VTube Studio rig','Editable PSD','Editable PSD and Cubism import PSD','VTS rig + Session bindings'),font=('Segoe UI',10))
    combo.grid(row=8,column=0,sticky='ew',ipady=4)
    editable=tk.BooleanVar(value=False)
    tk.Checkbutton(base,text='Include editable Cubism project (.cmo3, experimental) with rig exports',
                   variable=editable,bg='#15191f',fg='#c1c9d5',selectcolor='#343d4b',
                   activebackground='#15191f',activeforeground='white').grid(row=9,columnspan=2,sticky='w')
    info=label('Rig conversion is experimental. Check combined poses before use.',9,'#89d3c2')
    info.grid(row=10,columnspan=2,pady=(16,2),sticky='w')
    progress=ttk.Progressbar(base,mode='indeterminate')
    progress.grid(row=11,columnspan=2,sticky='ew',pady=(6,0))
    events=queue.Queue()
    class Stream:
        buf=''
        def write(self,s):
            self.buf+=s
            if '\n' in self.buf:events.put(('log',self.buf.strip()));self.buf=''
            return len(s)
        def flush(self):pass
    def go():
        model=Path(src.get().strip().strip('"'));parent=Path(out.get().strip().strip('"'))
        if not model.is_file() or not out.get() or not parent.is_dir():
            messagebox.showwarning('LayerPort','Choose a model and a destination directory.');return
        mode=combo.current()
        include_project=editable.get()
        profile=None
        if mode==3:
            want=messagebox.askyesnocancel('Session transfer','Include the active Puppetstring MIDI profile?\n\nYes opens the profile picker. No transfers only the Session controls. Keep Puppetstring running during use.')
            if want is None:return
            if want:
                start=Path(os.environ.get('APPDATA',''))/'Puppetstring'
                profile=filedialog.askopenfilename(title='Puppetstring user-preferences.json',initialdir=str(start) if start.is_dir() else None,filetypes=[('Puppetstring preferences','*.json')])
                if not profile:return
        linked=mode==3
        if linked:mode=0
        config=cfg.get().strip().strip('"')
        stem=model.stem+(' - VTS' if not mode else ' - Layers')
        stem=stem[:65]
        for i in range(10000):
            x=stem+((' '+str(i+1)) if i else '')
            path=parent/(x+('.psd' if mode else ''))
            if not any((parent/(x+tail)).exists()for tail in ('','.in-progress','.psd','.layers.json',' - Cubism.psd')):break
        btn.configure(state='disabled');progress.start(14)
        def work():
            try:
                settings=json.loads(Path(config).read_text(encoding='utf-8-sig')) if config else {}
                with contextlib.redirect_stdout(Stream()):
                    if mode:layerport.export(model,path,settings,mode==2)
                    else:rigexport.run(model,path,settings,session=linked,profile=profile,editable=include_project)
                events.put(('ok',str(path)))
            except Exception as exc:events.put(('error',str(exc) or type(exc).__name__))
        threading.Thread(target=work,daemon=False).start()
    btn=tk.Button(base,text='Export',command=go,font=('Segoe UI',10,'bold'),bg='#83e1c3',fg='#10261e',
        activebackground='#b5f5e3',relief='flat',cursor='hand2')
    btn.grid(row=8,column=1,padx=(10,0),sticky='ew',ipady=2)
    def pump():
        while not events.empty():
            status,msg=events.get()
            if status=='log':info.configure(text=msg[:74]);continue
            progress.stop();btn.configure(state='normal')
            if status=='ok':
                info.configure(text='Finished. Existing files were preserved.')
                messagebox.showinfo('LayerPort','Export complete\n\n'+msg)
            else:
                info.configure(text='Export stopped. Check your input or settings.')
                messagebox.showerror('LayerPort',msg)
        root.after(120,pump)
    def close():
        if str(btn['state'])=='disabled':messagebox.showinfo('LayerPort','Please let the current export finish.');return
        root.destroy()
    voice=tk.BooleanVar(value=False)
    tk.Checkbutton(base,text='Mix VTube Studio microphone vowels and volume with camera tracking',
        variable=voice,bg='#15191f',fg='#c1c9d5',selectcolor='#282f3b',activebackground='#15191f',
        activeforeground='#ffffff').grid(row=14,columnspan=2,sticky='w',pady=(6,0))
    def bridge():
        x=filedialog.askopenfilename(title='Connect a LayerPort bridge profile',filetypes=[('LayerPort bridge','LayerPort-bridge.json')])
        if not x:return
        import subprocess
        command=[sys.executable]+([] if getattr(sys,'frozen',False) else [str(Path(__file__).resolve())])
        subprocess.Popen(command+['--connect',x]+(['--voice'] if voice.get() else []),creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    tk.Button(base,text='Connect Puppetstring to VTube Studio',command=bridge,relief='flat',bg='#343d4b',fg='white',cursor='hand2').grid(row=13,columnspan=2,sticky='ew',pady=(15,0),ipady=4)
    import launcher
    tk.Button(base,text='Launcher settings',command=lambda:launcher.settings(root),bg='#343d4b',fg='white',relief='flat').grid(row=15,columnspan=2,sticky='ew',pady=(8,0),ipady=4)
    root.protocol('WM_DELETE_WINDOW',close);pump();root.mainloop()
    return 0

def bridge_window(args,root=None,apps=None):
    import tkinter as tk
    import contextlib,queue,threading
    import bridge
    root=root or tk.Tk()
    root.title('LayerPort Launcher' if apps else 'LayerPort Bridge')
    root.configure(bg='#15191f',padx=24,pady=20)
    root.resizable(False,False)
    def line(txt,color='#c1c9d5',size=10):
        v=tk.StringVar(value=txt)
        tk.Label(root,textvariable=v,anchor='w',justify='left',wraplength=440,
                 font=('Segoe UI',size),fg=color,bg='#15191f').pack(fill='x',pady=4)
        return v
    line('LayerPort Bridge','#83e1c3',16)
    line(Path(args[0]).parent.name if args else 'Choose a bridge profile','#ffffff',12)
    state=line('Connecting to VTube Studio…')
    voice='--voice' in args
    mic=line('Voice mix on. Enable Advanced Lipsync in VTube Studio.' if voice else 'Camera tracking only')
    line('Keep Puppetstring open and Inochi Session closed.','#98a9bc')
    events=queue.Queue()
    class Log:
        def write(self,s):
            if s.strip():events.put(s.strip())
            return len(s)
        def flush(self):pass
    def worker():
        with contextlib.redirect_stdout(Log()),contextlib.redirect_stderr(Log()):
            try:bridge.main(args)
            except Exception as ex:events.put('Bridge stopped. '+str(ex))
        events.put(None)
    def update():
        if closing:return
        while not events.empty():
            msg=events.get()
            if msg is None:
                state.set('Bridge stopped. See the log below.')
                return
            log(msg)
            if msg.startswith(('LayerPort Bridge','Note ','Voice mix enabled')):continue
            if 'lipsync input received' in msg:mic.set('Microphone lipsync received')
            elif msg.startswith('Voice data unavailable'):mic.set(msg)
            elif msg.startswith('Open VTube'):state.set('Waiting for VTube Studio. Enable Start API.')
            else:state.set(msg)
        root.after(100,update)
    from tkinter.scrolledtext import ScrolledText
    import launcher
    session=launcher.Session()
    logs=ScrolledText(root,width=78,height=14,bg='#0d1117',fg='#d7e4ef',font=('Consolas',9),wrap='word',state='disabled')
    logs.pack(fill='both',expand=True,pady=(10,0))
    def log(msg):
        logs.configure(state='normal')
        logs.insert('end',msg+'\n')
        if int(logs.index('end-1c').split('.')[0])>800:logs.delete('1.0','101.0')
        logs.see('end')
        logs.configure(state='disabled')
    closing=False
    def finish(ticks=0):
        pending=session.pending()
        if not pending:
            root.destroy()
        elif ticks<25:
            if ticks in (8,18):session.close()
            root.after(200,finish,ticks+1)
        else:
            state.set('Still open. Check for a save prompt or tray icon.')
            log('Please close manually: '+', '.join(pending))
            stop.configure(state='normal',text='Close launcher',command=root.destroy)
            root.protocol('WM_DELETE_WINDOW',root.destroy)
    def shutdown():
        nonlocal closing
        if closing:return
        closing=True
        stop.configure(state='disabled')
        state.set('Closing session...')
        session.close()
        finish()
    stop=tk.Button(root,text='Close session' if apps else 'Stop bridge',command=shutdown,bg='#236455',fg='white',
                   font=('Segoe UI',11,'bold'),relief='flat',cursor='hand2',pady=8)
    stop.pack(fill='x',pady=(15,0))
    root.protocol('WM_DELETE_WINDOW',shutdown)
    try:
        if apps:session.start(apps,log)
    except Exception as exc:
        state.set('Startup failed. Close this session and check Launcher settings.')
        log(str(exc))
    else:
        threading.Thread(target=worker,daemon=True).start()
        root.after(100,update)
    root.mainloop()
    return 0

def main():
    if sys.stdout is None:sys.stdout=open(os.devnull,'w')
    if sys.stderr is None:sys.stderr=open(os.devnull,'w')
    if (getattr(sys,'frozen',False) and Path(sys.executable).stem.lower()=='layerport launcher') or sys.argv[1:2]==['--launch']:
        import launcher
        return launcher.launch()
    if sys.argv[1:2]==['--connect']:return bridge_window(sys.argv[2:])
    if sys.argv[1:2]==['--bridge']:
        import bridge
        return bridge.main(sys.argv[2:])
    if len(sys.argv)==1 or (len(sys.argv)==2 and not sys.argv[1].startswith('-')):
        return desktop(sys.argv[1] if len(sys.argv)==2 else None)
    if '--psd' in sys.argv or (len(sys.argv)>2 and sys.argv[2].lower().endswith('.psd')):
        import layerport
        if '--psd' in sys.argv:sys.argv.remove('--psd')
        return layerport.main()
    import rigexport
    return rigexport.main()

if __name__=='__main__':sys.exit(main())
"""Windows companion launcher. Keep machine-specific paths outside the distribution."""
import ctypes as c
from ctypes import wintypes as w
import sys, os, json, subprocess
from pathlib import Path

HOME=Path(sys.executable if getattr(sys,'frozen',False) else __file__).resolve().parent
CONFIG=HOME/'.layerport-private'/'launcher.json'
FIELDS=('Puppetstring','VTube Studio','Bridge profile')

def read():
    try:
        data=json.loads(CONFIG.read_text(encoding='utf8'))
        if isinstance(data,dict):return data
    except (OSError,ValueError):pass
    return {}

def validate(data):
    import bridge
    paths=[]
    for key in FIELDS:
        p=Path(data.get(key,''))
        if not p.is_absolute() or not p.is_file() or p.suffix.lower()!=('.json' if key==FIELDS[2] else '.exe'):
            raise ValueError('Choose a valid file for '+key)
        paths.append(p.resolve())
    if paths[0]==paths[1] or any(p.parent==HOME and p.stem.lower().startswith('layerport') for p in paths[:2]):
        raise ValueError('Choose two distinct external applications.')
    bridge.load_config(paths[2])
    return paths

def settings(parent):
    import tkinter as tk
    from tkinter import filedialog,messagebox,ttk
    data=read()
    win=tk.Toplevel(parent)
    win.title('LayerPort Launcher settings')
    win.columnconfigure(0,weight=1)
    win.grab_set()
    entries={}
    def browse(key):
        path=filedialog.askopenfilename(parent=win,title='Select '+key,filetypes=[('Bridge profile','*.json')] if key==FIELDS[2] else [('Windows program','*.exe')])
        if path:entries[key].set(path)
    for i,key in enumerate(FIELDS):
        ttk.Label(win,text=key).grid(row=i*2,column=0,sticky='w',padx=16,pady=(12,3))
        entries[key]=tk.StringVar(win,value=data.get(key,''))
        ttk.Entry(win,textvariable=entries[key],width=66).grid(row=i*2+1,column=0,sticky='ew',padx=16)
        ttk.Button(win,text='Browse...',command=lambda k=key:browse(k)).grid(row=i*2+1,column=1,padx=(0,16))
    voice=tk.BooleanVar(win,value=data.get('voice',False))
    ttk.Checkbutton(win,text='Mix microphone vowels and volume with camera tracking',variable=voice).grid(row=6,column=0,padx=16,pady=12,sticky='w')
    ttk.Label(win,text='Run LayerPort Launcher.exe to start all three. Close Inochi Session first.').grid(row=7,columnspan=2,padx=16,sticky='w')
    saved=[]
    def save():
        try:
            data.update({k:v.get().strip().strip('"') for k,v in entries.items()},voice=voice.get())
            validate(data)
            CONFIG.parent.mkdir(parents=True,exist_ok=True)
            tmp=CONFIG.with_suffix('.tmp')
            tmp.write_text(json.dumps(data,indent=2),encoding='utf8')
            tmp.replace(CONFIG)
        except Exception as e:
            messagebox.showerror('Launcher settings',str(e),parent=win)
            return
        saved.append(True)
        win.destroy()
    ttk.Button(win,text='Save settings',command=save).grid(row=8,columnspan=2,sticky='e',padx=16,pady=16)
    win.protocol('WM_DELETE_WINDOW',win.destroy)
    parent.wait_window(win)
    return bool(saved)

def running():
    kernel=c.WinDLL('kernel32')
    kernel.OpenProcess.restype=w.HANDLE
    ids=(w.DWORD*16384)()
    size=w.DWORD()
    if not c.windll.psapi.EnumProcesses(ids,c.sizeof(ids),c.byref(size)):
        raise c.WinError()
    names=set()
    for pid in ids[:size.value//4]:
        h=kernel.OpenProcess(0x1000,False,pid)
        if not h:continue
        try:
            buf=c.create_unicode_buffer(32768)
            n=w.DWORD(len(buf))
            if kernel.QueryFullProcessImageNameW(w.HANDLE(h),0,buf,c.byref(n)):
                names.add(Path(buf.value))
        finally:kernel.CloseHandle(w.HANDLE(h))
    return names

def request_close(proc):
    user=c.windll.user32
    @c.WINFUNCTYPE(w.BOOL,w.HWND,w.LPARAM)
    def visit(hwnd,_):
        pid=w.DWORD()
        user.GetWindowThreadProcessId(w.HWND(hwnd),c.byref(pid))
        if pid.value==proc.pid and proc.poll() is None and user.IsWindowVisible(w.HWND(hwnd)):
            user.PostMessageW(w.HWND(hwnd),0x10,0,0)
        return True
    user.EnumWindows(visit,0)

class Session:
    def __init__(self):
        self.owned={}
    def start(self,apps,log):
        active=running()
        for index,path in enumerate(apps):
            if path in active:
                log(path.stem+' is already open and will stay open.')
                continue
            command=[str(path)]
            if index==0:command.append('--tracking-only')
            self.owned[path]=subprocess.Popen(command,cwd=path.parent,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            log('Started '+path.stem)
    def close(self):
        for proc in self.owned.values():
            if proc.poll() is None:request_close(proc)
    def pending(self):
        return [p.stem for p,proc in self.owned.items() if proc.poll() is None]

def launch():
    import tkinter as tk
    from tkinter import messagebox
    from app import bridge_window
    kernel=c.WinDLL('kernel32',use_last_error=True)
    kernel.CreateMutexW.restype=w.HANDLE
    lock=kernel.CreateMutexW(None,False,'Local\\LayerPortLauncher')
    duplicate=c.get_last_error()==183
    root=tk.Tk()
    root.withdraw()
    if duplicate or not lock:
        messagebox.showinfo('LayerPort','Launcher already open or unavailable.',parent=root)
        root.destroy()
        return 1
    try:
        try:validate(read())
        except Exception:
            if not settings(root):return 0
        cfg=read()
        puppet,vts,profile=validate(cfg)
        args=[str(profile)]
        if cfg.get('voice'):args.append('--voice')
        if cfg.get('state'):args+=['--state',cfg['state']]
        root.deiconify()
        return bridge_window(args,root,[puppet,vts])
    finally:
        kernel.CloseHandle(w.HANDLE(lock))

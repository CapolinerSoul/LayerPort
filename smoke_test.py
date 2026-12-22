"""Offline end-to-end check using two generated rectangles."""
from pathlib import Path
from tempfile import TemporaryDirectory
import sys, json, io, struct, subprocess
from PIL import Image
from psd_tools import PSDImage

def block(data):return struct.pack(">I",len(data))+data

def check(exe):
    def node(k,w,z):
        return dict(name="Test",uuid=k,type="Part",zsort=z,opacity=1.,enabled=True,
            transform=dict(trans=[0,0,0],rot=[0,0,0],scale=[1,1]),
            textures=[0],mesh=dict(verts=[0,0,w,0,w,32,0,32],
            uvs=[0,0,1,0,1,1,0,1],indices=[0,1,2,0,2,3]))
    back=node(80,16,4)
    front=node(81,32,-1)
    front["masks"]=[{"mode":"Mask","source":80}]
    back['children']=[front]
    doc=json.dumps(dict(nodes=back,param=[])).encode()
    raw=b'TRNSRTS\0'+block(doc)+b'TEX_SECT'+struct.pack(">I",1)
    with TemporaryDirectory() as d:
        for ext,fmt,codec in [('inx','PNG',0),('inp','TGA',1)]:
            data=io.BytesIO()
            Image.new("RGBA",(6,6),(219,103,32,255)).save(data,fmt)
            img=data.getvalue()
            f=Path(d)/('test.'+ext)
            out=Path(d)/(ext+'.psd')
            f.write_bytes(raw+struct.pack(">IB",len(img),codec)+img)
            call=[str(exe),str(f),str(out),'--cubism']
            subprocess.run(call,check=True)
            p=PSDImage.open(out)
            q=PSDImage.open(Path(d)/(ext+' - Cubism.psd'))
            assert p.size==(80,80) and len(p)==len(q)==2
            assert p[1].has_mask() and not q[1].has_mask()
            assert p[0].name!=p[1].name
            assert p[1].topil().getpixel((24,4))==(219,103,32,255)
            assert q[1].topil().getpixel((24,4))[3]==0
            assert q[1].topil().getpixel((4,4))==(219,103,32,255)
            assert q.topil().tobytes()==p.topil().tobytes()
            saved=out.read_bytes()
            assert subprocess.run(call,capture_output=True).returncode!=0
            assert saved==out.read_bytes()
    print('All smoke tests passed.')

if __name__=='__main__':check(Path(sys.argv[1]).resolve())

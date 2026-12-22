"""Small independent MOC3 v4.00 runtime writer. No project templates or SDK binaries.
The numbered arrays follow the published community layout in REFERENCES.md.
"""
import numpy as np
import struct,math

class Writer:
    def __init__(self,axes,canvas):
        self.s=[[] for _ in range(102)]
        self.canvas=canvas
        self.axes=axes
        self.maps=[{} for _ in axes]
        self.bands={}
        self.v=bytearray()
        self.ids=set()
        self.band(())
        for aid,axis in enumerate(axes):
            self.map(aid,axis['keys'])
        self.s[3].append('PartRoot')
        self.add(4,0,0,1,1,1,-1)
        self.s[58].append(500.)

    def add(self,n,*values):
        for i,v in enumerate(values,n):self.s[i].append(v)

    def map(self,axis,keys):
        vals=tuple(float(x) for x in keys)
        if len(vals)<2 or any(b<=a for a,b in zip(vals,vals[1:])):raise ValueError('Nonascending mapped keys')
        self.maps[axis].setdefault(vals,None)
        return (axis,vals)

    def band(self,bindings):
        bindings=tuple(bindings)
        if bindings not in self.bands:
            self.bands[bindings]=len(self.bands)
            self.add(73,len(self.s[72]) if bindings else 0,len(bindings))
            self.s[72].extend(bindings)
        return self.bands[bindings]

    def positions(self,v):
        a=np.asarray(v,dtype='<f4').reshape(-1,2)
        if not np.all(np.isfinite(a)):raise ValueError('Invalid geometry')
        start=len(self.v)//4
        if start>180000000:raise ValueError('Geometry budget exceeded')
        self.v.extend(a.tobytes())
        return start

    def deformer(self,parent,b,typ,specific):
        i=len(self.s[11])
        self.add(11,'Def'+str(i),b,1,1,0,parent,typ,specific)
        return i

    def rotation(self,parent,bindings,forms):
        # Each input is opacity, angle, x, y, uniform scale
        b=self.band(bindings)
        ix=self.deformer(parent,b,1,len(self.s[25]))
        self.add(25,b,len(self.s[61]),len(forms),0.)
        for f in forms:self.add(61,*f,0,0)
        return ix

    def warp(self,parent,bindings,forms,rows,cols):
        b=self.band(bindings)
        ix=self.deformer(parent,b,0,len(self.s[19]))
        self.add(19,b,len(self.s[59]),len(forms),(rows+1)*(cols+1),rows,cols)
        self.s[101].append(1)
        for f in forms:
            if f.size!=2*(rows+1)*(cols+1):raise ValueError('Bad warp grid')
            self.add(59,1.,self.positions(f))
        return ix

    def drawable(self,uid,parent,bindings,forms,texture,uv,tri,flags,masks):
        s=self.s
        uv=np.asarray(uv).reshape(-1,2);tri=np.asarray(tri).reshape(-1)
        if not len(tri) or len(tri)%3 or len(uv)>65535 or tri.max()>=len(uv) or tri.min()<0:raise ValueError('Invalid drawable triangles')
        if not np.isfinite(uv).all():raise ValueError('Invalid texture coordinates')
        self.add(33,uid,self.band(bindings),len(s[68]),len(forms),1,1,0,parent,texture,flags,
                 len(uv),len(s[78]),len(s[79]),len(tri),len(s[80]) if masks else 0,len(masks))
        s[78].extend(uv.ravel().tolist());s[79].extend(tri.tolist());s[80].extend(masks)
        for alpha,depth,v in forms:
            if v.size!=uv.size:raise ValueError('Mismatched keyform vertex count')
            self.add(68,alpha,depth,self.positions(v))

    def encode(self):
        s=self.s
        if not s[33]:raise ValueError('No drawables')
        if not s[80]:s[80]=[-1]
        if not s[72]:s[72]=[self.map(0,self.axes[0]['keys'])]
        for axis,maps in zip(self.axes,self.maps):
            self.add(50,axis['id'],axis['max'],axis['min'],axis['default'],0,3,len(s[75]),len(maps))
            for keys in maps:
                maps[keys]=len(s[75])
                self.add(75,len(s[77]),len(keys))
                s[77].extend(keys)
        s[72]=[self.maps[i][keys] for i,keys in s[72]]
        for m,n,b in [(34,36,33),(25,27,25),(19,21,19)]:
            for band,c in zip(s[m],s[n]):
                a=s[73][band];num=s[74][band]
                if c!=math.prod(s[76][ix] for ix in s[72][a:a+num]):raise ValueError('Keyform product mismatch')
        meshes=len(s[33])
        self.add(81,0,meshes,meshes,math.ceil(max(s[69])),math.floor(min(s[69])))
        for i in range(meshes):self.add(86,0,i,-1)
        sizes=[len(s[j]) if j!=71 else len(self.v)//4 for j in [3,11,19,25,33,50,58,59,61,68,71,72,73,75,77,78,79,80,81,86,90,98,100]]
        blob=bytearray(1984);blob[:6]=b'MOC3\x03\x00'
        def put(index,raw):
            struct.pack_into('<I',blob,64+4*index,len(blob))
            blob.extend(raw)
            blob.extend(bytes((-len(blob))%64))
        put(0,struct.pack('<23I36x',*sizes))
        put(1,struct.pack('<5fB',*self.canvas,0))
        for j in range(2,102):
            if j in (2,10,29,30,31,32,49,89):
                size={2:1,10:sizes[1],49:sizes[5],89:0}.get(j,meshes)
                raw=bytes(8*size)
            elif j in (3,11,33,50,90):
                if any(not i or len(i.encode('ascii'))>=64 for i in s[j]):raise ValueError('Invalid identifier')
                raw=b''.join(x.encode('ascii').ljust(64,b'\0')for x in s[j])
            elif j==71:raw=self.v
            else:
                dtype=('<f4' if j in (28,51,52,53,58,59,61,62,63,64,65,68,69,77,78,98,100)
                       else 'u1' if j==42 else '<u2' if j in (79,99) else '<i4')
                raw=np.asarray(s[j],dtype=dtype).tobytes()
            put(j,raw)
        return bytes(blob)+bytes(64)

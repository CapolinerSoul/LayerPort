"""Collect editable, canvas-space ArtMeshes before runtime warp fitting."""
import io
import itertools
import math
import re
import xml.etree.ElementTree as ET

import numpy as np
from PIL import Image

from cubism_writer import project, save
from geometry import ordered, fit_grid
from engine import tris


def clean(label):
    return re.sub(r'[\x00-\x1f\ud800-\udfff\ufffe\uffff]', '', label)


def numbers(values):
    if not np.isfinite(values).all():
        raise ValueError('Non-finite Cubism mesh')
    return values.ravel().round(7).tolist()


class Editable:
    def __init__(self, straight=False):
        self.straight = straight
        self.meshes = []
        self.expected = {}
        self.size = 0

    def collect(self, r, k, axes, index, canvas, base, alpha, changes, depths,
                exact, separate, hierarchy, reaches, affected, stack, masks, flag, blend, joint):
        n = r.parts[k]
        xy, z, _, tint, screen = base[k]
        origin = np.ceil(canvas)//2
        points = xy + origin
        triangles = tris(n)
        if len(points)>32767 or triangles.min()<0 or triangles.max()>=len(points):
            raise ValueError('Unsupported editable mesh indices on '+str(k))
        edges = sorted({tuple(sorted((a,b))) for row in triangles
                        for a,b in zip(row, (row[1],row[2],row[0])) if a!=b})
        uv = np.asarray(n['mesh']['uvs'], float).reshape(-1,2)
        if len(uv)!=len(points):
            raise ValueError('Inconsistent UV count on '+str(k))
        img = r.img(n['textures'][0])
        h,w = img.shape[:2]
        if not self.straight:
            img = img.copy()
            for start in range(0,h,128):
                tile = img[start:start+128]
                rgb = tile[:,:,:3].astype(np.float32)*255/np.maximum(1,tile[:,:,3:])
                tile[:,:,:3] = np.clip(rgb+.5,0,255).astype(np.uint8)
        buf = io.BytesIO()
        Image.fromarray(img).save(buf,format='PNG',compress_level=3)
        left,top = np.rint((points-uv*[w,h]).mean(0)).astype(int)

        # Opacity gates live on runtime parents. Bake them onto these keyforms.
        opacity = {}
        for u in r.lineage(k):
            if u!=k and r.nodes[u]['type']=='Part':
                continue
            for name,q in affected[u]:
                if q['param_name']=='opacity' and index[name]:
                    values = ordered(np.asarray(q['values'],float).ravel(order='F'),index[name],axes)
                    if np.ptp(values)<1e-6:
                        alpha *= values[0]
                    else:
                        opacity[name] = opacity.get(name,1)*values
        # Keep complete vector grids together. Limit the product for large rigs.
        selected = []
        overflow = []
        size = 1
        for name in dict.fromkeys([*depths,*opacity,*exact,*changes]):
            length = math.prod(len(axes[i]['keys']) for i in index[name])
            # Only mesh forms can carry draw order. The runtime compiler already
            # bounded these channels before calling collect().
            if name not in depths and (size*length>256 or size*length*len(points)>180000):
                overflow.append(name)
                continue
            size *= length
            selected.append(name)
        # Nested warp positions are expressed in the previous parent's local frame.
        warps = []
        offset_xy, span = np.zeros(2),np.ones(2)
        for name in sorted(dict.fromkeys([*overflow,*reaches,*(a for a in exact if a in separate)]),key=hierarchy):
            if name not in changes and name not in opacity:
                continue
            shape = tuple(len(axes[i]['keys']) for i in index[name])
            count = math.prod(shape)
            delta = changes[name]*max(canvas) if name in changes else np.zeros((count,len(points),2))
            if name in reaches:
                low,scale,rows,cols,grid,error=reaches[name]
                low,scale,grid=low*max(canvas)+origin,scale*max(canvas),grid*max(canvas)+origin
            else:
                low,scale,rows,cols,grid,error = fit_grid(points,delta,1.)
            visibility = np.ones(count) if name in selected else opacity.get(name,np.ones(count))
            warp_forms = [(np.unravel_index(j,shape,order='F'),float(np.clip(visibility[j],0,1)),
                           numbers((row-offset_xy)/span)) for j,row in enumerate(grid)]
            warps.append(dict(name=clean(name),axes=index[name],forms=warp_forms,row=rows,col=cols))
            offset_xy,span = low,scale
            self.size += grid.size//2
        self.size += size*len(points)
        if self.size>10000000:
            raise ValueError('Editable project exceeds 10 million sampled vertices. Try runtime only.')
        axis_ids = [i for name in selected for i in index[name]]
        forms = []
        # Cubism iterates the first bound axis fastest, including ArtMesh forms.
        for reverse_keys in itertools.product(*(range(len(axes[i]['keys'])) for i in reversed(axis_ids))):
            keys = reverse_keys[::-1]
            coords = points.copy()
            depth,visible = z,alpha
            offset = 0
            active = []
            for name in selected:
                j, stride = 0,1
                for i in index[name]:
                    j += keys[offset]*stride
                    offset += 1
                    stride *= len(axes[i]['keys'])
                if name in opacity:
                    visible *= opacity[name][j]
                if name in depths:
                    depth += depths[name][j]
                if name in changes and name not in separate:
                    active.append((name,j))
                    coords += changes[name][j]*max(canvas)
            combined = joint.lookup(active)
            if combined is not None:
                coords = combined + origin
            forms.append((keys,float(np.clip(visible,0,1)),stack.rank(k,depth),numbers((coords-offset_xy)/span)))
        self.expected['Mesh'+str(k)] = {i for key in set(depths)|set(opacity)|set(changes)
                                        for i in index[key]}
        self.meshes.append(dict(id='Mesh'+str(k), name=clean(n['name']) or 'Mesh'+str(k),
            points=numbers(uv*[w,h]+[left,top]), triangles=triangles.ravel().tolist(), uv=numbers(uv),
            edges=list(itertools.chain.from_iterable(edges)), tw=w,th=h,left=left,top=top,
            warps=warps, axes=axis_ids, forms=forms, clips=masks, invert=bool(flag&8), png=buf.getvalue(),
            colors=[('multiplyColor',tint),('screenColor',screen)],
            composition={'Multiply':'MULTIPLY','Add':'ADD','Additive':'ADD'}.get(blend,'NORMAL')))

    def write(self, path, axes, canvas, physics=None):
        axes = [dict(a,label=clean(a['label'])) for a in axes]
        xml, images = project(*map(math.ceil,canvas),self.meshes,axes,physics)
        root = ET.fromstring(xml)
        ids = {obj.attrib['xs.id']:obj.tag for obj in root.find('shared')}
        for el in root.iter():
            ref = el.get('xs.ref')
            if ref and ids.get(ref)!=el.tag:
                raise ValueError(f'Invalid editor reference {el.tag} {ref}')
        # Audit serialized mesh and parent grids against the sampled input channels.
        shared = {obj.attrib['xs.id']:obj for obj in root.find('shared')}
        params = {p.find('CParameterGuid').get('xs.ref'):i for i,p in enumerate(root.iter('CParameterSource'))}
        def field(obj,key):
            return obj.find(".//*[@xs.n='"+key+"']").get('xs.ref')
        warps = {field(w,'guid'):w for w in root.findall('shared/CWarpDeformerSource')}
        missing = []
        for mesh in root.findall('shared/CArtMeshSource'):
            name = mesh.find('.//CDrawableId').get('idstr')
            obj = mesh
            found = set()
            visited = set()
            while obj is not None:
                if obj in visited:
                    raise ValueError('Cycle in editable warp hierarchy')
                visited.add(obj)
                grid = shared[field(obj,'keyformGridSource')]
                for link in grid.find("./array_list[@xs.n='keyformBindings']"):
                    binding = shared[link.get('xs.ref')]
                    found.add(params[field(binding,'parameterGuid')])
                obj = warps.get(field(obj,'targetDeformerGuid'))
            missing.extend([name,axes[i]['id']] for i in sorted(self.expected[name]-found))
        save(path,xml,images)
        return dict(file='Editable/'+path.name,artMeshes=len(self.meshes),
                    physicsGroups=len(physics['PhysicsSettings']) if physics else 0,
                    parameters=len(axes),keyforms=sum(len(m['forms']) for m in self.meshes),
                    warpDeformers=sum(len(m['warps']) for m in self.meshes),
                    warpKeyforms=sum(len(w['forms']) for m in self.meshes for w in m['warps']),
                    bindingsChecked=sum(map(len,self.expected.values())), omittedBindings=missing,
                    limitations=['Experimental. Tested with Cubism Editor 5.3.05. Check your poses before use.',
                        'Linear ArtMesh keys and fitted warp grids approximate the source hierarchy.',
                        'Review blend modes, hidden poses, clipping, texture placement and combined motion.',
                        'Editable pendulums approximate source dynamics. Motion clips and tracking remain separate.'])

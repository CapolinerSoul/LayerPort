"""Flatten composite stacks in draw order and resolve simple alpha clipping."""
from collections import defaultdict
from bisect import bisect_left

class Stack:
    def __init__(self,r,base):
        self.groups={}
        self.blends={}
        self.clips={}
        self.notes=[]
        groups=defaultdict(list)
        for k in base:
            path=r.lineage(k)[::-1]
            anchor=[]
            mult=1.
            for i,u in enumerate(path[:-1]):
                n=r.nodes[u]
                if n['type']!='Part':mult*=float(n.get('opacity',1.))
                if n['type']=='Composite':
                    anchor.append((u,sum(float(r.nodes[p]['zsort']) for p in path[:i+1])))
            self.groups[k]=anchor
            groups[tuple(u for u,z in anchor)].append(k)
            mode=r.parts[k].get('blend_mode','Normal')
            parent_mode='Normal'
            for u,_ in anchor:
                parent_mode=r.nodes[u].get('blend_mode','Normal') if parent_mode=='Normal' else parent_mode
            self.blends[k]=(mode,parent_mode,mult)
        for members in groups.values():
            lower=None
            for k in sorted(members,key=lambda i:-base[i][1]):
                mode,parent_mode,_=self.blends[k]
                if mode=='ClipToLower':
                    if lower is not None and not r.parts[k].get('masks'):
                        self.clips[k]=lower
                    else:self.notes.append([k,'Unresolved or combined ClipToLower'])
                else:lower=k
        for k,n in r.nodes.items():
            if n['type']=='Composite':
                self.notes.append([k,'Flattened composite',n.get('blend_mode','Normal')])

    def key(self,k,z):
        # Members of an offscreen group must paint contiguously, even when
        # their local depths would otherwise put them behind the face.
        chain=tuple((round(x,5),i) for i,x in self.groups[k])
        return chain+((round(z,5),0),)

    def prepare(self,items):
        self.ranks=sorted({self.key(k,z) for k,z in items})

    def rank(self,k,z):
        i=bisect_left(self.ranks,self.key(k,z))
        return 100+round(850*(1-i/max(1,len(self.ranks)-1)))

    def material(self,k):
        blend,outer,mult=self.blends[k]
        if blend=='ClipToLower':blend='Normal'
        if blend=='Normal':blend=outer
        return blend,mult

def prepare_reveals(r,settings):
    """Approximate light on a hidden moving part with a transient additive copy."""
    import copy
    import numpy as np
    notes=[]
    if not settings.get('animatedReveals',True):return notes
    uid=4294967294
    seen=set()
    for name,p in r.params.items():
        xs,ys=p['axis_points']
        if len(xs)<5 or len(ys)!=1:continue
        groups=defaultdict(dict)
        for b in p['bindings']:groups[b['node']][b['param_name']]=b
        for key,group in list(groups.items()):
            op=group.get('opacity')
            if not op or key not in r.parts or key in seen:continue
            part=r.parts[key]
            if part.get('blend_mode','Normal')!='Normal' or part.get('children'):continue
            if op.get('interpolate_mode')!='Nearest':continue
            values=np.array(op['values'],float).reshape(-1)
            if len(values)!=len(xs) or values[-1]!=1 or np.any(values[:-1]):continue
            if not any(a.startswith(('transform.','deform')) for k in r.lineage(key)
                       for a in groups.get(k,{})):continue
            def lane(field,default):
                b=group.get(field)
                return np.asarray(b['values'],float).reshape(-1) if b else np.full(len(xs),default)
            rgb=np.clip(np.array([lane('screenTint.'+ch,0.) for ch in 'rgb']),0,1)
            energy=np.maximum(rgb.max(axis=0),np.clip(lane('emissionStrength',1.)-1.,0,1))
            peak=int(np.argmax(energy))
            if peak<2 or peak>=len(xs)-1 or energy[peak]<.15 or max(energy[0],energy[-1])>.05:continue
            if len(r.parts)>=8000:raise ValueError('Too many reveal layers. Disable animatedReveals.')
            seen.add(key)
            # Keep both end poses exact and reveal only during the source light pulse.
            x=np.asarray(xs)
            start=max(x[0],x[peak]-.42*(x[-1]-x[0]))
            t=np.clip((x-start)/(x[peak]-start),0.,1.)
            fade=t*t*(3.-2.*t)
            op.update(values=fade[:,None].tolist(),interpolate_mode='Linear')
            while uid in r.nodes:uid-=1
            parent=r.parents[key]
            layer=copy.deepcopy(part)
            hue=rgb[:,peak] if rgb[:,peak].max()>0 else np.ones(3)
            layer.update(uuid=uid,name=part['name'].strip(chr(0))+' glow',blend_mode='Additive',
                         zsort=part['zsort']-.01,tint=(.55*hue).tolist(),screenTint=(.42*hue).tolist())
            r.nodes[parent]['children'].append(layer)
            r.nodes[uid]=r.parts[uid]=layer
            r.parents[uid]=parent
            glow=.42*energy*np.sqrt(fade)*(1.-.60*fade)
            glow[[0,-1]]=0.
            for param in r.params.values():
                for b in param['bindings'][:]:
                    if b['node']!=key or b['param_name'].startswith(('tint.','screenTint.','emission')):continue
                    extra=dict(b,node=uid)
                    if b is op:extra['values']=glow[:,None].tolist()
                    param['bindings'].append(extra)
            notes.append([key,'Animated glow reveal',name,uid])
    return notes

def light_limit(blend,masked,alpha,settings):
    if blend!='HardLight':return alpha
    # Additive Cubism cannot darken midtones like Hard Light. Limit spill.
    cap=float(settings.get('maskedHardLightLimit' if masked else 'hardLightLimit',.64 if masked else .18))
    if not 0<=cap<=1:raise ValueError('Hard Light limits must be between 0 and 1')
    return min(alpha,cap)
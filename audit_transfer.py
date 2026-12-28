"""Record explicitly where each source property went. Keep private extensions out."""
from collections import Counter
import numpy as np

def audit(r,axes,report):
    ids={a['id'] for a in axes}
    linked={m['OutputLive2D']:m for m in report.get('tracking',[])}
    generated={x['Name'] for x in report.get('expressionFiles',[])}
    mapped=set(report.get('physicsApproximation',[]))
    rows=[]
    for name,p in r.params.items():
        bindings=p.get('bindings',[])
        methods=Counter(b.get('interpolate_mode','Linear') for b in bindings)
        properties=Counter(b['param_name'] for b in bindings)
        notes=[]
        if not bindings:notes.append('No source bindings')
        if methods.get('Cubic'):notes.append('Cubic interpolation sampled at source keys, linear between keys')
        if any(b.get('interpolate_mode')=='Nearest' and b['param_name']!='opacity' for b in bindings):
            notes.append('Nearest interpolation approximated for non-opacity properties')
        unsupported=set()
        for b in bindings:
            field=b['param_name']
            if b['node'] not in r.nodes:notes.append('Missing source node '+str(b['node']))
            if field in ('deform','opacity','zSort','transform.t.x','transform.t.y',
                          'transform.r.z','transform.s.x','transform.s.y'):continue
            if np.max(np.abs(b['values']),initial=0)>1.e-7:unsupported.add(field)
        if unsupported:notes.append('Not animated in this export: '+', '.join(sorted(unsupported)))
        outputs=[]
        for a in axes:
            if a['source']!=name:continue
            uid=a['id']
            m=linked.get(uid)
            driver=('Auto breath' if m.get('UseBreathing') else m['Input']) if m else (
                     'Approximate physics' if name in mapped else 'Expression' if a['label'] in generated else 'Manual')
            outputs.append(dict(id=uid,driver=driver,sourceAxis=a['axis'],default=a['default'],reversed=a.get('reverse',False)))
        if not outputs:notes.append('No variable axis')
        rows.append(dict(name=name,sourceId=p.get('uuid'),sourceMin=p.get('min'),sourceMax=p.get('max'),
                         sourceDefault=p.get('defaults'),bindings=len(bindings),properties=dict(properties),
                         interpolation=dict(methods),outputs=outputs,notes=notes))
    meta=r.j.get('meta') or {}
    credits={k:v.strip(chr(0)) for k,v in meta.items() if k in ('artist','rigger','name','copyright','licenseURL','version') and isinstance(v,str) and v.strip(chr(0))}
    simulators=[]
    skipped_physics={item['node'] for item in report.get('skippedPhysics',[])}
    for n in r.nodes.values():
        if n['type']!='SimplePhysics':continue
        param=next((name for name,p in r.params.items() if p.get('uuid')==n.get('param')),None)
        simulators.append(dict(name=n.get('name','').strip(chr(0)) or 'Physics '+str(n['uuid']),parameter=param,enabled=n.get('enabled',True),
              mode=n.get('map_mode'),model=n.get('model_type'),approximateOutput=param in mapped and n.get('enabled',True) and n['uuid'] not in skipped_physics))
    return dict(sourceCredits=credits,sourceParameters=len(rows),outputs=len(ids),
        nodeTypes=dict(Counter(n['type'] for n in r.nodes.values())),
        sourceBlendModes=dict(Counter(n.get('blend_mode','Normal') for n in r.parts.values())),
        sourceMasks=sum(len(n.get('masks',[])) for n in r.parts.values()),
        convertedMasks=sum(len(x['masks']) for x in report['parts']),
        parameters=rows,physics=simulators,
        unbound=[a['name'] for a in rows if not a['bindings']],
        otherSourceFeatures={n:bool(r.j.get(n)) for n in ('automation','animations')})
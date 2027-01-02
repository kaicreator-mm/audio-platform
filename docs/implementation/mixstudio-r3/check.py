"""Planning consistency and falsifiable reference cases only. No dispatch."""
import json,hashlib,re
from pathlib import Path
from graphlib import TopologicalSorter
p=Path(__file__).resolve().parent
a=json.loads((p/'dag.json').read_text())
ids={x['id'] for x in a}
assert len(ids)==len(a)==19
req=set(re.findall(r'\|(R\d\d)\|',(p/'PRD-L1.md').read_text()))
assert len(req)==12 and req=={r for x in a for r in x['requirements']}
assert hashlib.sha256((p/'MixStudio-R2.html').read_bytes()).hexdigest()=='5a1284f28fbd11f46948543759b75a04ce0eed34d0c53658561b8b120e281536'
g={x['id']:set(x['deps']) for x in a}
assert all(d<=ids for d in g.values())
anc={}
for i in TopologicalSorter(g).static_order():
 anc[i]=g[i].union(*(anc[j] for j in g[i]))
assert anc['V01']==ids-{'V01'}
for x in a:
 assert x['id']+' '+x['title'] in (p/'TASKS.md').read_text()
 for y in a:
  if x==y or y['id'] in anc[x['id']] or x['id'] in anc[y['id']]:continue
  for u in x['write']:
   for v in y['write']:
    assert not (u.startswith(v) or v.startswith(u))
def dirty(seed,edges):
 out={seed}
 for n in TopologicalSorter(edges).static_order():
  if out.intersection(edges.get(n,[])):out.add(n)
 return out
edges=dict(tag=['price'],sub=['price'],voice=['price'],mix=['voice','music','rain'],video=['shot','tag','sub'],master=['mix','video'],check=['master'])
assert dirty('price',edges)==set('price tag sub voice mix video master check'.split())
assert dirty('shot',edges)==set('shot video master check'.split())
def overlap(a,b):return max(a[0],b[0])<min(a[1],b[1])
assert [i for i in range(4) if overlap((i*144000,(i+1)*144000),(288000,432000))]==[2]
def accept(old,rev,base,lock):return old if lock or rev!=base else 'new'
assert [accept('old',2,r,l) for r,l in [(1,False),(2,True),(2,False)]]==['old','old','new']
print(len(req),'requirements',len(ids),'tasks',sum(map(len,g.values())),'edges; reference cases OK')

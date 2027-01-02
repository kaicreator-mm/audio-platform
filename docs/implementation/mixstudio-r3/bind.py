"""Reconcile native edges for this exact plan. Read only unless --apply."""
import sys,json,subprocess,re
from pathlib import Path
repo='kaicreator-mm/audio-platform'
def gh(*args):
 return json.loads(subprocess.check_output(['gh',*args]).decode('utf8'))
def need(cond,msg):
 if not cond:raise SystemExit(msg)
def main(sha,apply=False):
 need(re.fullmatch('[0-9a-f]{40}',sha),'expected full SHA')
 p=Path(__file__).resolve().parent
 root='docs/implementation/mixstudio-r3/'
 for name in ['dag.json','bind.py']:
  s=subprocess.check_output(['git','show',sha+':'+root+name])
  need(s==(p/name).read_bytes().replace(b'\r\n',b'\n'),'changed '+name)
 tasks=json.loads((p/'dag.json').read_text(encoding='utf8'))
 rows=gh('issue','list','-R',repo,'--state','all','--limit','1000','--search','"MixStudio R3" in:title','--json','number,title,body')
 idx={}
 for t in tasks:
  k=t['id']
  hits=[r for r in rows if r['title']=='[MixStudio R3] '+k+' '+t['title'] and sha in r['body']]
  need(len(hits)==1,'ambiguous or missing '+k)
  obj=gh('api',f"repos/{repo}/issues/{hits[0]['number']}")
  need(obj['title']==hits[0]['title'] and sha in obj['body'] and 'pull_request' not in obj,k)
  idx[k]=obj
 def diff():
  todo=[]
  for t in tasks:
   k=t['id']
   path=f"repos/{repo}/issues/{idx[k]['number']}/dependencies/blocked_by"
   current={x['id'] for page in gh('api','--paginate','--slurp',path) for x in page}
   need(current<={idx[d]['id'] for d in t['deps']},'unexpected dependencies '+k)
   todo.extend((k,d,path) for d in t['deps'] if idx[d]['id'] not in current)
  return todo
 todo=diff()
 print('Missing',[(k,d) for k,d,_ in todo])
 if apply:
  for k,d,path in todo:
   gh('api','--method','POST',path,'-F','issue_id='+str(idx[d]['id']))
  need(not diff(),'read-back mismatch')
 elif todo:raise SystemExit(2)
 print('Native dependency sets match. No readiness asserted.')
if __name__=='__main__':
 need(len(sys.argv)==2 or len(sys.argv)==3 and sys.argv[2]=='--apply','bind.py SHA [--apply]')
 main(sys.argv[1],len(sys.argv)==3)

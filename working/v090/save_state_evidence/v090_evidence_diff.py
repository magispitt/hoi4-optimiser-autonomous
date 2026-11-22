#!/usr/bin/env python3
"""Generic read-only canonical evidence differential."""
from __future__ import annotations
import argparse,json
from pathlib import Path

def flatten(x,p=''):
 out={}
 if isinstance(x,dict):
  for k,v in x.items(): out.update(flatten(v,f'{p}/{k}'))
 elif isinstance(x,list):
  for i,v in enumerate(x): out.update(flatten(v,f'{p}/{i}'))
 else: out[p or '/']=x
 return out

def main():
 ap=argparse.ArgumentParser(); ap.add_argument('before',type=Path); ap.add_argument('after',type=Path); ap.add_argument('--out',type=Path); a=ap.parse_args()
 A=json.loads(a.before.read_text()); B=json.loads(a.after.read_text()); fa,fb=flatten(A),flatten(B); rows=[]
 for p in sorted(set(fa)|set(fb)):
  if fa.get(p,'<ABSENT>')!=fb.get(p,'<ABSENT>'): rows.append({'path':p,'before':fa.get(p,'<ABSENT>'),'after':fb.get(p,'<ABSENT>')})
 # Domain summary stays generic: line IDs are discovered from payload rather than hard-coded.
 ma={x['line_id']:x for x in A.get('military_lines',[])}; mb={x['line_id']:x for x in B.get('military_lines',[])}; lines=[]
 for lid in sorted(set(ma)&set(mb)):
  x,y=ma[lid],mb[lid]; eff=sum(1 for a0,b0 in zip(x.get('factory_efficiencies',[]),y.get('factory_efficiencies',[])) if a0!=b0)
  lines.append({'line_id':lid,'active_before':x.get('active_factories'),'active_after':y.get('active_factories'),'requested_before':x.get('requested_factories'),'requested_after':y.get('requested_factories'),'queued_before':x.get('queued_factories'),'queued_after':y.get('queued_factories'),'changed_efficiency_slots':eff,'speed_before':x.get('speed'),'speed_after':y.get('speed'),'progress_before':x.get('produced_progress'),'progress_after':y.get('produced_progress')})
 result={'changed_path_count':len(rows),'changed_paths':rows,'military_line_summary':lines}
 txt=json.dumps(result,indent=2,sort_keys=True)+'\n'; (a.out.write_text(txt) if a.out else print(txt,end=''))
if __name__=='__main__': main()

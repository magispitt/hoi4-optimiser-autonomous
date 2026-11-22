from __future__ import annotations
import argparse,json
from pathlib import Path
from .compiler import CountryStateCompiler
from .index import SharedContextIndexCompiler
from .model import CountryStateRequest
from .timeline import simulate_timeline

def main(argv=None):
 p=argparse.ArgumentParser(prog="hoi4-context"); sub=p.add_subparsers(dest="cmd",required=True)
 c=sub.add_parser("compile-country"); c.add_argument("source"); c.add_argument("compiled"); c.add_argument("request"); c.add_argument("--output"); c.add_argument("--export",choices=["state","effects","air","tank","land-battalion","division-legality"],default="state")
 i=sub.add_parser("compile-index"); i.add_argument("source"); i.add_argument("compiled"); i.add_argument("--dlc",action="append",default=[]); i.add_argument("--output",required=True)
 t=sub.add_parser("simulate-timeline"); t.add_argument("state"); t.add_argument("compiled"); t.add_argument("request"); t.add_argument("--output")
 a=p.parse_args(argv)
 if a.cmd=="simulate-timeline":
  data=simulate_timeline(a.state,a.compiled,a.request); txt=json.dumps(data,indent=2,sort_keys=True); Path(a.output).write_text(txt+"\n") if a.output else print(txt); return
 cc=CountryStateCompiler(a.source,a.compiled)
 if a.cmd=="compile-country":
  req=CountryStateRequest.from_dict(json.loads(Path(a.request).read_text()))
  s=cc.compile(req)
  data={"state":s.to_dict,"effects":s.effects_dict,"air":s.air_designer_context,"tank":s.tank_designer_context,"land-battalion":s.land_battalion_context,"division-legality":s.division_legality_context}[a.export]()
  txt=json.dumps(data,indent=2,sort_keys=True)
  Path(a.output).write_text(txt+"\n") if a.output else print(txt)
 else:
  data=SharedContextIndexCompiler(cc).compile(a.dlc); Path(a.output).write_text(json.dumps(data,indent=2,sort_keys=True)+"\n")
if __name__=="__main__":main()

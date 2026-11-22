"""Diagnostic only: measure v0.79 complete materialization and downstream Macro."""
import sys, json, time, tracemalloc
from pathlib import Path
from math import comb
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'src'), str(ROOT/'tests')]
from test_existing_mil_reassignments_v079 import state, line, _macro
from hoi4_campaign_orchestrator.existing_mil_reassignments import existing_mil_reassignment_options, apply_existing_mil_reassignment

def run():
    rows=[]
    for n in range(2,7):
        s=state(*(line(f'line-{i}',14 if i==0 else 0,efficiency=.2+i*.03,resources={'steel':1}) for i in range(n)))
        tracemalloc.start(); started=time.perf_counter()
        # Explicit measurement of the COMPLETE legacy universe, not a production cap change.
        choices=existing_mil_reassignment_options(s,max_choices=comb(14+n-1,n-1))
        generation=time.perf_counter()-started; peak=tracemalloc.get_traced_memory()[1]; tracemalloc.stop()
        started=time.perf_counter()
        for action in choices:
            p=apply_existing_mil_reassignment(s.production,s.macro_continuation,s.checkpoint_date,action)
            _macro(s.macro_continuation,p['production_lines'],'1936-06-01','1936-06-01')
        row=dict(lines=n,assignments=len(choices),generation_seconds=generation,peak_generation_bytes=peak,evaluation_seconds=time.perf_counter()-started,macro_days=1)
        rows.append(row); print(json.dumps(row),flush=True)
    Path(sys.argv[1]).write_text(json.dumps({'boundary':'Diagnostic synthetic Macro one-day workload; no portable timing guarantee','rows':rows},indent=2)+'\n')
if __name__=='__main__': run()

"""Export a complete force-valued PlayalongOwnerState, without replaying its prefix."""
import argparse,json
from pathlib import Path
from hoi4_campaign_orchestrator.packed_acceptance import read_packed_json
from hoi4_campaign_orchestrator.land_air_terminal_artifacts import iter_terminal_owners

def main():
    root=Path(__file__).resolve().parents[1]
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--acceptance',type=Path,default=root/'reference/V081_LAND_AIR_ACCEPTANCE_1.19.2.packed.json')
    ap.add_argument('--terminals',type=Path,default=root/'reference/V081_LAND_AIR_TERMINALS_1.19.2.packed.json')
    ap.add_argument('--owner-fingerprint',required=True);ap.add_argument('--output',type=Path,required=True)
    a=ap.parse_args();found=None
    for owner,_ in iter_terminal_owners(read_packed_json(a.acceptance),a.terminals):
        if owner.fingerprint==a.owner_fingerprint:found=owner.to_dict()
    if found is None:raise ValueError('requested terminal owner is not in the complete acceptance')
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(found,sort_keys=True,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'status':'PASS','fingerprint':found['fingerprint'],'checkpoint':found['checkpoint_date']}))
if __name__=='__main__':main()

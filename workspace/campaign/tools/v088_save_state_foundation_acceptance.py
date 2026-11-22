#!/usr/bin/env python3
from __future__ import annotations
import argparse,json
from hashlib import sha256
from pathlib import Path

from hoi4_campaign_orchestrator.binary_save_import import IronmanSaveImportReceipt, RAKALY_0_8_19_LINUX_MUSL_PROVENANCE
from hoi4_campaign_orchestrator.playalong_owner_checkpoint import PlayalongOwnerState
from hoi4_campaign_orchestrator.save_state_foundation import (
    Hoi4SerializedClock, FoundationImportReceipt, FoundationSaveRoot, xp_observations_from_state,
    HOURLY_PRE_ROLLOVER,
)
from hoi4_campaign_orchestrator.save_state_v088 import ExactObservedClockBoundSliceEngine, foundation_split_resume_check

RAW_SERIES = [
    {"label":"1940.3.8.23","filename":"UK pre-midnight 23h.hoi4","sha256":"b2ca4f74fb9a95cb730eece1e7baa853a02cb97c54dda676e92337cc87f266b9","melted_bytes":71495646,"melted_sha256":"a783c3bfa9abd68037b67c70f4850c221290d588b254f9649a81d3d4ff3e8c88"},
    {"label":"1940.3.8.24","filename":"UK midnight tick.hoi4","sha256":"9d98fb58837ce881ae5ec6d4e9c2ed86e85ff759edca0479cd4f88da56402bd3","melted_bytes":71105580,"melted_sha256":"e28f46d6c834c07d8ab664c72b70dfc7d522d7627097d89e518ca0c9f6eb4b7b"},
    {"label":"1940.3.9.1","filename":"UK post-midnight +1h.hoi4","sha256":"b71fee2d79087c6b361c8911ada4ae52870464aa54498c7d119a5927b5febbe4","melted_bytes":71291491,"melted_sha256":"d35122b560525f63206ff2cb0655e4bb701db28438d2969454fad2afa395cabf"},
    {"label":"1940.3.9.2","filename":"UK post-midnight +2h.hoi4","sha256":"48dd1b116d3d09a161c1a7d1e06ff917e3dd715724aca2d26107eb85c4d24d36","melted_bytes":71021025,"melted_sha256":"4409cf0455f9fad509b9d05977e95f19089e3eddc3c8571951febdd5c2e083db"},
]

def canonical(value): return json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()

def generate(root: Path):
    v085=json.loads((root/'reference/V085_IRONMAN_SAVE_ACCEPTANCE_1.19.2.json').read_text())
    v086=json.loads((root/'reference/V086_REAL_SAVE_ROOTED_PLAYALONG_ACCEPTANCE_1.19.2.json').read_text())
    v087=json.loads((root/'reference/V087_THREE_POINT_EXECUTABLE_ACCEPTANCE_1.19.2.json').read_text())
    receipt=IronmanSaveImportReceipt.from_mapping(v085['receipt'])
    owner=PlayalongOwnerState.from_mapping(v086['root_owner'])
    clock=Hoi4SerializedClock.from_legacy_schema1(receipt.save_date,receipt.save_hour)
    imp=FoundationImportReceipt(legacy_receipt=receipt.to_dict(),clock=clock,xp_observations=xp_observations_from_state(receipt.observed_state))
    rootenv=FoundationSaveRoot(legacy_root=owner.save_root_owner,import_fingerprint=imp.fingerprint,clock=clock,xp_observations=imp.xp_observations,observation_phase=HOURLY_PRE_ROLLOVER)
    engine=ExactObservedClockBoundSliceEngine(rootenv)
    search=engine.search(owner,expected_owner_fingerprint=owner.fingerprint)
    rows=[]
    for row in RAW_SERIES:
        c=Hoi4SerializedClock.from_raw_label(row['label'])
        rows.append({**row,"clock":c.to_dict()})
    body={
        "schema_version":2,"release":"v0.88.0","status":"SAVE_STATE_FOUNDATION_CLOCK_OBSERVATION_RELEASE",
        "target":"HOI4 1.19.2",
        "predecessor":{
            "v087_acceptance":v087['fingerprint'],
            "v086_root_owner":owner.fingerprint,
            "v085_receipt":receipt.fingerprint,
            "preservation":"frozen schema-1 artifacts remain unchanged and are adapted explicitly",
        },
        "foundation_import":imp.to_dict(),"foundation_root":rootenv.to_dict(),
        "one_hour_search":search,"split_resume":foundation_split_resume_check(owner,rootenv),
        "decoded_midnight_microseries":{
            "evidence_status":"BYTE_DECODE_OBSERVED_EXACT_PINNED_RAKALY_0_8_19_LINUX_MUSL",
            "decoder_provenance":RAKALY_0_8_19_LINUX_MUSL_PROVENANCE,
            "known_exit1_unresolved_tokens":["0x0000","0x3f75","0x49d0"],
            "sequence":rows,
            "serial_deltas":[rows[i+1]['clock']['serial_hour']-rows[i]['clock']['serial_hour'] for i in range(3)],
        },
        "exactness":{
            "clock_serialization":"EXACT for schema-2 Foundation objects",
            "legacy_adapter":"EXACT for frozen schema-1 hours 1..23",
            "one_hour_transition":"unchanged v0.87 externally validated exact endpoint",
            "phase_labels":"observation-only; no transition effect",
            "daily_mechanics":"UNRESOLVED_FAIL_CLOSED",
            "prediction_horizon_hours":1,
        },
    }
    body['fingerprint']='v088savestate-'+sha256(canonical(body)).hexdigest()
    return body

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--project-root',type=Path,default=Path(__file__).resolve().parents[1]);ap.add_argument('--output',type=Path)
    args=ap.parse_args(); body=generate(args.project_root); data=json.dumps(body,indent=2,ensure_ascii=False,sort_keys=True)+"\n"
    if args.output: args.output.write_text(data,encoding='utf-8')
    else: print(data,end='')

if __name__=='__main__': main()

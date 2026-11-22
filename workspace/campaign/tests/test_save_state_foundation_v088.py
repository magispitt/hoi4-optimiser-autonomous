from __future__ import annotations
from pathlib import Path
import json
import pytest

from hoi4_campaign_orchestrator.binary_save_import import RAKALY_0_8_19_PROVENANCE, parse_melted_hoi4_save
from hoi4_campaign_orchestrator.observed_save_differential import read_campaign_identity, read_save_observation_metadata, validate_same_campaign
from hoi4_campaign_orchestrator.playalong_owner_checkpoint import PlayalongOwnerState
from hoi4_campaign_orchestrator.save_rooted_playalong import build_save_rooted_playalong_owner
from hoi4_campaign_orchestrator.save_state_foundation import (
    Hoi4SerializedClock, XpObservation, FoundationImportReceipt, FoundationSaveRoot, FoundationSliceState,
    SaveObservationMetadata, validate_observation_successor, PRESENT_ZERO, PRESENT_NONZERO, ABSENT,
    HOURLY_PRE_ROLLOVER, DATE_TURN_BATCH, POST_TURN_HOUSEKEEPING,
)
from hoi4_campaign_orchestrator.save_state_v088 import build_foundation_import_receipt, build_foundation_save_root, ExactObservedClockBoundSliceEngine, foundation_split_resume_check

FIXTURE = Path(__file__).parent / "fixtures/v085_minimal_1_19_2.melted.hoi4"
ROOT = Path(__file__).resolve().parents[1]


def _identity_melt(path: Path, raw_date: str, session: int) -> Path:
    path.write_text("\n".join(["HOI4txt", 'player="ENG"', f"date={raw_date}", 'version="Operation Postern v1.19.2.0.a729 (d245)"',
        "save_version=33", "minor_save_version=0", "dlcs=123456", f"session={session}", "game_unique_seed=987654321", 'game_unique_id="same-campaign-id"', ""]), encoding="utf-8")
    return path


def test_clock_23_24_next_date_1_2_and_roundtrip():
    # Synthetic clock-only sequence; real SHA-bound evidence lives in test_v088_source.py.
    labels = ["1941.1.10.23", "1941.1.10.24", "1941.1.11.1", "1941.1.11.2"]
    clocks = [Hoi4SerializedClock.from_raw_label(x) for x in labels]
    assert [x.normalized_timestamp for x in clocks] == ["1941-01-10T22:00:00", "1941-01-10T23:00:00", "1941-01-11T00:00:00", "1941-01-11T01:00:00"]
    assert [b.serial_hour-a.serial_hour for a,b in zip(clocks,clocks[1:])] == [1,1,1]
    assert all("T24:" not in x.normalized_timestamp for x in clocks)
    for x in clocks: assert Hoi4SerializedClock.from_mapping(x.to_dict()).to_dict() == x.to_dict()

def test_clock_one_based_endpoint_normalization_and_midnight_adjacency():
    hour1 = Hoi4SerializedClock.from_raw_label("1940.3.9.1")
    hour24 = Hoi4SerializedClock.from_raw_label("1940.3.8.24")
    assert hour1.normalized_timestamp == "1940-03-09T00:00:00"
    assert hour24.normalized_timestamp == "1940-03-08T23:00:00"
    assert hour1.serial_hour - hour24.serial_hour == 1
    assert "T24:" not in hour1.normalized_timestamp
    assert "T24:" not in hour24.normalized_timestamp

@pytest.mark.parametrize("label", ["1941.1.10.0", "1941.1.10.25", "1941.2.30.1", "1941.1.10", "bad"])
def test_clock_rejects_malformed(label):
    with pytest.raises(ValueError): Hoi4SerializedClock.from_raw_label(label)


def test_mixed_clock_schema_rejected():
    a = Hoi4SerializedClock.from_raw_label("1941.1.10.23")
    raw = a.to_dict(); raw["schema_version"] = 1
    with pytest.raises(ValueError, match="schema"): Hoi4SerializedClock.from_mapping(raw)


def test_legacy_schema1_adapter_is_explicit_and_preserves_v087_hour():
    clock = Hoi4SerializedClock.from_legacy_schema1("1940-03-07", 14)
    assert clock.normalized_timestamp == "1940-03-07T13:00:00"
    assert clock.epoch_diagnostics["adapter"] == "V087_SCHEMA1_DATE_HOUR_ADAPTER"
    with pytest.raises(ValueError, match="legacy schema-1"): Hoi4SerializedClock.from_legacy_schema1("1940-03-07", 24)


def test_import_hour24_via_foundation_envelope(tmp_path):
    altered = FIXTURE.read_text(encoding="utf-8").replace("date=1936.5.1.12", "date=1936.5.1.24")
    path=tmp_path/"hour24.melted.hoi4"; path.write_text(altered, encoding="utf-8")
    receipt=parse_melted_hoi4_save(path, raw_save_sha256="1"*64, raw_save_bytes=1000, external_filename="hour24.hoi4", decoder_provenance=RAKALY_0_8_19_PROVENANCE, decoder_exit_code=1, expected_country="ENG")
    envelope=build_foundation_import_receipt(receipt,path)
    assert envelope.clock.raw_label == "1936.5.1.24"
    assert envelope.clock.normalized_timestamp == "1936-05-01T23:00:00"
    assert FoundationImportReceipt.from_mapping(envelope.to_dict()).to_dict()==envelope.to_dict()

@pytest.mark.parametrize("value,state", [(None,ABSENT),(0.0,PRESENT_ZERO),(0,PRESENT_ZERO),(0.25,PRESENT_NONZERO),(-0.25,PRESENT_NONZERO)])
def test_xp_presence_states_roundtrip(value,state):
    obs=XpObservation.from_value("army_daily_training",value)
    assert obs.presence==state
    assert XpObservation.from_mapping(obs.to_dict()).to_dict()==obs.to_dict()


def test_absent_daily_xp_never_collapses_to_zero(tmp_path):
    altered=FIXTURE.read_text(encoding="utf-8").replace("\t\t\tarmy_experience_daily_training=0.1\n","").replace("\t\t\tnavy_experience_daily=0.2\n","").replace("\t\t\tair_experience_daily=0.3","\t\t\tair_experience_daily=0")
    path=tmp_path/"xp.melted.hoi4"; path.write_text(altered,encoding="utf-8")
    receipt=parse_melted_hoi4_save(path,raw_save_sha256="2"*64,raw_save_bytes=1000,external_filename="xp.hoi4",decoder_provenance=RAKALY_0_8_19_PROVENANCE,decoder_exit_code=1,expected_country="ENG")
    env=build_foundation_import_receipt(receipt,path)
    assert [x.presence for x in env.xp_observations] == [ABSENT,ABSENT,PRESENT_ZERO]
    assert [x.value for x in env.xp_observations] == [None,None,0.0]


def test_same_campaign_23_24_1_2_uses_clock_metadata(tmp_path):
    ids=[read_campaign_identity(_identity_melt(tmp_path/f"{i}.hoi4",label,100+i), include_clock_metadata=True) for i,label in enumerate(["1941.1.10.23","1941.1.10.24","1941.1.11.1","1941.1.11.2"])]
    for a,b in zip(ids,ids[1:]): assert validate_same_campaign(a,b)["elapsed_hours"]==1

@pytest.mark.parametrize("phase", [HOURLY_PRE_ROLLOVER, DATE_TURN_BATCH, POST_TURN_HOUSEKEEPING])
def test_phase_evidence_roundtrips_and_is_nonmutating(tmp_path, phase):
    melt=_identity_melt(tmp_path/f"{phase}.hoi4","1941.1.10.24",123)
    meta=read_save_observation_metadata(melt,receipt_fingerprint="ironmansaveimport-"+"a"*24,observation_phase=phase,epoch_diagnostics={"epoch":42})
    clone=SaveObservationMetadata.from_mapping(meta.to_dict())
    assert clone.to_dict()==meta.to_dict()
    assert clone.to_dict()["phase_semantics"]=="OBSERVATION_ONLY_NO_TRANSITION_EFFECT"


def test_invalid_phase_rejected(tmp_path):
    melt=_identity_melt(tmp_path/"badphase.hoi4","1941.1.10.24",123)
    with pytest.raises(ValueError,match="phase"): read_save_observation_metadata(melt,receipt_fingerprint="ironmansaveimport-"+"a"*24,observation_phase="pre_daily_tick")


def test_successor_rejects_stale_and_cross_campaign():
    p=SaveObservationMetadata(receipt_fingerprint="ironmansaveimport-"+"1"*24,campaign_fingerprint="campaign-"+"2"*24,country_tag="ENG",clock=Hoi4SerializedClock.from_raw_label("1941.1.10.24"),session=10,observation_phase=DATE_TURN_BATCH)
    c=SaveObservationMetadata(receipt_fingerprint="ironmansaveimport-"+"3"*24,campaign_fingerprint=p.campaign_fingerprint,country_tag="ENG",clock=Hoi4SerializedClock.from_raw_label("1941.1.11.1"),session=11,observation_phase=POST_TURN_HOUSEKEEPING)
    assert validate_observation_successor(p,c,require_session_increase=True)["elapsed_hours"]==1
    with pytest.raises(ValueError,match="chronology"): validate_observation_successor(c,p)
    wrong=SaveObservationMetadata(receipt_fingerprint="ironmansaveimport-"+"4"*24,campaign_fingerprint="campaign-"+"5"*24,country_tag="ENG",clock=Hoi4SerializedClock.from_raw_label("1941.1.11.2"))
    with pytest.raises(ValueError,match="campaign"): validate_observation_successor(c,wrong)


def test_v087_artifact_roundtrip_and_v088_root_slice_export_resume(tmp_path):
    baseline=json.loads((ROOT/"reference/V086_REAL_SAVE_ROOTED_PLAYALONG_ACCEPTANCE_1.19.2.json").read_text())
    owner=PlayalongOwnerState.from_mapping(baseline["root_owner"])
    # v0.87 historical bytes/identity remain stable.
    assert owner.to_dict()==baseline["root_owner"]
    legacy_root=owner.save_root_owner
    clock=Hoi4SerializedClock.from_legacy_schema1(legacy_root["save_date"],legacy_root["save_hour"])
    fake_import=FoundationImportReceipt(legacy_receipt={"schema_version":1,"save_date":legacy_root["save_date"],"save_hour":legacy_root["save_hour"],"fingerprint":legacy_root["receipt_fingerprint"]},clock=clock,xp_observations=(XpObservation.from_value("army_daily_training",None),XpObservation.from_value("navy_daily",None),XpObservation.from_value("air_daily",None)))
    root=FoundationSaveRoot(legacy_root=legacy_root,import_fingerprint=fake_import.fingerprint,clock=clock,xp_observations=fake_import.xp_observations,observation_phase=HOURLY_PRE_ROLLOVER)
    engine=ExactObservedClockBoundSliceEngine(root)
    initial=engine.initial_state(owner)
    half=engine.advance(owner,initial,action_id=engine.ACTION_ID,hours="0.5")
    resumed=FoundationSliceState.from_mapping(half.to_dict())
    terminal=engine.advance(owner,resumed,action_id=engine.ACTION_ID,hours="0.5")
    assert terminal.current_serial_hour==clock.serial_hour+1
    assert terminal.horizon.max_exact_hours==1
    assert "T24:" not in json.dumps(terminal.to_dict())
    assert foundation_split_resume_check(owner,root)["status"]=="PASS"
    with pytest.raises(Exception): engine.enumerate_legal_actions(owner,expected_owner_fingerprint="stale")

def test_v088_acceptance_regenerates_deterministically():
    from tools.v088_save_state_foundation_acceptance import generate
    frozen=json.loads((ROOT/"reference/V088_SAVE_STATE_FOUNDATION_ACCEPTANCE_1.19.2.json").read_text())
    assert generate(ROOT)==frozen
    assert frozen["fingerprint"]=="v088savestate-39214d4a5c3fb3c5a35c8bae35382617c644fdb5e3bc351edd048346aa0eaca1"
    assert frozen["predecessor"]["v087_acceptance"]=="v087threepointacceptance-34a59dfe009d603a0dc99e9b68acf446d26fb814e6cefcd496a6106ea77b3c59"
    assert frozen["exactness"]["prediction_horizon_hours"]==1

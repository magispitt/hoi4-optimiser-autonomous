from decimal import Decimal
import pytest

from hoi4_shared_context import macro_date_turn as macro


def test_three_construction_saved_speed_steps():
    rows = [
        (2696, "3750.75", "255.00", "7200", 15, 1, "4005.75"),
        (3136, "2564.71", "186.00", "3000", 15, 3, "2750.71"),
        (3137, "1406.00", "148.80", "2000", 12, 5, "1554.80"),
    ]
    for line, before, speed, cost, factories, qty, after in rows:
        r = macro.apply_construction_date_turn(macro.ConstructionDateTurnInput(
            line, before, speed, cost, factories, qty))
        assert r.status == macro.STATUS_APPLIED
        assert r.progress_after == Decimal(after)
        assert r.completed_units == 0


def test_construction_completion_fails_at_boundary():
    r = macro.apply_construction_date_turn(macro.ConstructionDateTurnInput(
        2696, "7199", "2", "7200", 15, 1))
    assert r.status == macro.STATUS_BOUNDARY
    assert r.blocker_reason == macro.CONSTRUCTION_COMPLETION_BOUNDARY
    assert r.mutations == ()


@pytest.mark.parametrize("line,equipment,before,speed,cost,factories,n,after", [
    (9,5245,"0.33047","4.87858","0.50634",1,10,"0.14565"),
    (706,5249,"3.10344","18.89721","4.074",4,5,"1.63065"),
    (11,5246,"2.45536","5.94","4.0",1,2,"0.39536"),
    (10,5180,"2.3258","5.1773","3.88",1,1,"3.6231"),
    (13,5353,"1.48266","13.78154","2.5",3,6,"0.26420"),
    (12,5133,"3.24267","6.31125","5.48",1,1,"4.07392"),
    (14,1377,"0.9266","5.94","3.5",1,1,"3.3666"),
    (1630,5233,"2.12997","48.9372","11.24",13,4,"6.10717"),
    (15,5231,"11.68254","4.82869","26.1",1,0,"16.51123"),
    (16,5031,"19.67229","5.94","43.0",1,0,"25.61229"),
    (334,5259,"18.35215","30.11811","24.0",7,2,"0.47026"),
    (363,5258,"16.18407","5.14622","27.5",1,0,"21.33029"),
    (364,5135,"11.91583","13.32957","25.0",3,1,"0.24540"),
    (380,5137,"2.7564","5.94","26.7",1,0,"8.6964"),
    (1629,5232,"17.31406","35.56292","81.0",11,0,"52.87698"),
])
def test_all_observed_military_completion_remainders(line,equipment,before,speed,cost,factories,n,after):
    r = macro.apply_military_production_date_turn(macro.MilitaryProductionDateTurnInput(
        line,equipment,before,speed,cost,factories))
    assert r.status == macro.STATUS_APPLIED
    assert r.completed_units == n
    assert r.progress_after == Decimal(after)
    assert Decimal("0") <= r.progress_after < Decimal(cost)
    e = r.events[0]
    assert e["completed_units"] == n
    assert e["stockpile_mutated"] is False
    assert e["consumed_progress"] == Decimal(n) * Decimal(cost)


def test_military_bad_cost_is_typed_malformed_result():
    r = macro.apply_military_production_date_turn(macro.MilitaryProductionDateTurnInput(
        9,5245,"0.3","4.8","0",1))
    assert r.status == macro.STATUS_ILLEGAL_OR_MALFORMED_INPUT
    assert r.blocker_reason == macro.MALFORMED_MACRO_DATE_TURN_STATE


def test_active_naval_progress_and_inactive_queue_nonprogress():
    rows = [
        (718,4819,"622.125","41.25","1293.75",10,0,"663.375"),
        (972,5139,"817.0","40.0","1351.25",10,0,"857.0"),
        (1199,4,"0.0","0.0","70.0",0,15,"0.0"),
    ]
    for line,equipment,before,speed,cost,active,queued,after in rows:
        r = macro.apply_naval_production_date_turn(macro.NavalProductionDateTurnInput(
            line,equipment,before,speed,cost,active,queued))
        assert r.status == macro.STATUS_APPLIED
        assert r.progress_after == Decimal(after)


def test_ship_completion_is_boundary_and_dockyard_allocation_stays_unresolved():
    r = macro.apply_naval_production_date_turn(macro.NavalProductionDateTurnInput(
        718,4819,"1290","5","1293.75",10,0))
    assert r.status == macro.STATUS_BOUNDARY
    assert r.blocker_reason == macro.SHIP_COMPLETION_BOUNDARY
    c = macro.post_turn_automatic_dockyard_allocation_contract()
    assert c["status"] == macro.STATUS_BLOCKED
    assert c["blocker_reason"] == macro.AUTOMATIC_DOCKYARD_ALLOCATION_UNRESOLVED

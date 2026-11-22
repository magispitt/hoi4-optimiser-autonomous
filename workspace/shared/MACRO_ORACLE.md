# Macroeconomic Oracle v0.6

Target: HOI4 1.19.2. Packaged with Shared Context v0.12.

The Macro Oracle evaluates explicit economic strategies. It does not choose an optimal construction/production/trade plan; the Campaign Orchestrator owns that search.

## v0.6 energy and powered-capacity model

Each simulated day resolves post-export/import coal, base country generation, coal-to-energy yield, scaled/capped demand for all owned CIVs, MILs and dockyards, and the fulfilled-demand ratio. Construction and production capacity interpolate from the unpowered base speed to fully powered modifier-bearing speed. `factory_energy_consumption`, `energy_gain_factor`, `out_of_power_impact_factor`, powered construction/output modifiers and trade-factory scaling are normalized inside Macro. The complete `FactoryEnergyBalance` is retained in daily audit and continuation state. State-local energy modifiers fail closed because the generic chronology does not yet preserve exact state placement for every factory.

## v0.5 resource and trade model

For each simulated day, dynamic Macro:
1. resolves dated source economic modifiers;
2. calculates consumer-goods factories;
3. computes domestic resources from the source-backed starting state snapshot;
4. reserves the source `min_export` fraction for the export market;
5. adds explicitly requested imports, limited by assigned/free civilian factories and delivery factor;
6. allocates actual owned MILs/dockyards to production-line targets in declared priority order;
7. allocates available resources to those active factories in line order;
8. applies the source `PRODUCTION_RESOURCE_LACK_PENALTY` to unsupported factory-equivalents;
9. advances production efficiency/output, construction and fuel continuously.

`TradeImportInput` records the resource, maximum CIV assignment, optional requested quantity, delivery factor, active date range and optional partner label. The standard price of eight resources per CIV is an explicit Macro constant because that semantic is not present in the supplied define snapshot.

`trade_factory_income` is an explicit scenario input. Macro does not guess whether foreign countries buy the resources placed on the export market.

## Audit surface

Each `MacroDay` records:
- actual trade CIV cost/income;
- domestic/import resource pool;
- exports reserved;
- resources used and shortages;
- per-line resource penalty factors;
- actual factories used by each production line;
- energy demand, maximum/actual generation, coal use, raw/effective power ratio and effective factory speeds;
- line/MIO IC output, stockpiles and fuel.

This permits campaign objectives to distinguish resource-efficient output from output purchased through imports or achieved while accepting shortages.

## Retained continuous state

`simulate_macro_dynamic` preserves construction progress, factory completions, production-line efficiency, cumulative production, stockpiles, fuel and the terminal energy balance across dated modifier changes and explicit strategy reallocations. Existing line IDs preserve state; omitted lines/orders pause; unsupported identity changes fail closed.

## Confidence boundary

Source constants, `min_export`, resource-lack penalty, equipment resource requirements, building costs, baseline owned-state resources and the v0.6 national energy/capacity formula are source-backed. The continuous resource-shortage allocation/rounding rule, eight-resources-per-CIV price, other Research/Macro arithmetic, world-market availability and convoy delivery are not claimed as executable parity.

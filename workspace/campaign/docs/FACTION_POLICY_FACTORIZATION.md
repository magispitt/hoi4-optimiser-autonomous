

# FactionPolicy factorization v0.4

Target: **HOI4 1.19.2**.

## Scope

v0.4 is an execution proof over the existing FactionPolicyFrontier v0.3 semantics. It
adds no new faction mechanic and does not alter `FactionState`.

The accepted universe remains the source-generated ENG/CAN 2×2 research-start boundary
on 1936-01-01.

## Reference versus factorized execution

The full v0.3 evaluator performs, per joint candidate:

- one research-sharing provider evaluation for CAN;
- one selected Shared Research simulation for CAN;
- one no-sharing CAN counterfactual;
- one selected Shared Research simulation for ENG.

Across four policies this is 4 sharing evaluations and 12 Research simulations.

The v0.4 evaluator proves that the same complete candidate set can be built from exact
fragments:

- each CAN option has one source-proven coupling interface and is evaluated once, including
  its no-sharing counterfactual;
- each ENG option is member-local and is evaluated once;
- all four CAN×ENG joint policies are still composed and Pareto-tested.

This yields 2 sharing evaluations and 6 Research simulations at the bounded acceptance.

## Exact equality barrier

The factorized result must match the full-Cartesian reference in all of the following:

- exact universe fingerprint;
- exact candidate fingerprints;
- exact policy IDs;
- exact metrics;
- exact nested Shared Research results;
- exact sharing/counterfactual payloads;
- exact archive/frontier partition;
- exact serialized frontier bytes after canonical JSON normalization;
- exact frozen v0.3 frontier fingerprint.

Frozen results:

- v0.3 frontier: `factionpolicyfrontier-e69e473cec33fad9b417e2c6`;
- v0.4 factorization audit: `exactfactorization-cb6a76a31fccedd52c4d1659`;
- v0.4 proof: `factionpolicyfactorization-5b56cc96574852362bb91cc5`;
- factorized result: `factorizedfactionpolicyresult-6b3929588f0eb3fb15ebe082`.

## Boundary

At this one-day model, provider state is a function of immutable starting holdings and
source-proven group membership. ENG's simultaneous newly selected research therefore does
not change CAN's provider set. A future faction model in which same-boundary actions can
change coupling state must include those actions in the recipient fragment dependency
payload and will receive separate cache entries.

This is computational factorization only. It does not create shared national state.


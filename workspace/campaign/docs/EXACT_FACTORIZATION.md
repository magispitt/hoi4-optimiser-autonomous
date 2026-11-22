

# Exact factorization v0.1

Target: **HOI4 1.19.2 Campaign Orchestrator v0.51**.

## Purpose

`ExactFactorizedProductExecutor` is a reusable computational factorization primitive for
Cartesian policy search. It reduces repeated expensive sub-evaluations while preserving
the complete declared policy universe.

It is deliberately **not** a heuristic optimizer.

## Exactness contract

For each joint policy and each axis, the caller supplies an `ExactFragmentRequest`. Its
canonical `dependency_payload` must contain every input that can affect the fragment.
The executor hashes that complete payload and reuses a previously evaluated fragment only
when the hash input is exactly identical.

The executor then:

1. recursively enumerates the complete Cartesian product;
2. independently enumerates the same product with `itertools.product`;
3. requires exact ordered equality of the two universes;
4. requests one fragment for every axis of every joint policy;
5. memoizes identical exact fragment requests;
6. composes **every** joint policy output;
7. reports request, unique-fragment and cache-hit counts.

No joint policy is removed by the factorization layer.

## What a cache key is not

A fragment fingerprint is not a statement that two countries, states, or policies are
"similar". It is an assertion that the caller supplied exactly the same complete fragment
input. If a future-relevant fact differs, it belongs in the dependency payload and the
fingerprint must differ.

This prohibits:

- tolerance merging;
- approximate transposition tables;
- assumed country symmetry;
- weighted-score pruning;
- omission of cross-axis coupling facts.

## Portable three-axis regression

The portable v0.50 regression uses three 3-option axes (27 joint policies). The B fragment
explicitly depends on both its own option and the selected A option, while A and C are
local. The complete run requests 81 fragments but evaluates only 15 unique exact requests:

- A: 3 exact fragments;
- B: 9 exact A×B coupled fragments;
- C: 3 exact fragments.

All 27 composed outputs equal an independent full-Cartesian reference.

## Intended single-country reuse

The same primitive is intended for major-country search. Candidate uses include exact
reuse of research/economic/force tails when a complete policy-state dependency payload is
identical. The country engine must prove and serialize those dependencies; this module
does not decide them automatically.


## v0.51 country-side application

`ExactFactorizedCountryPolicySearchEngine` uses the same exact dependency rule at Shared boundaries. It stores one canonical serialized result per dependency fingerprint and rematerializes the JSON payload on every hit, preserving mutation isolation while avoiding duplicate object graphs.

For major-country breadth, `CountryPolicyEvaluationShard` provides a stronger execution boundary than one long-lived cache. Each fresh worker reconstructs the same exact source-generated universe, evaluates one contiguous policy-index range with no pruning, serializes every candidate/rejection, and exits. `merge_exact_country_policy_shards()` rejects universe mismatches, gaps and overlaps before finalizing the complete frontier.

The frozen ENG 48-policy acceptance uses this pattern. The merge audit is `countrypolicyshardmerge-a30ee0f8e69017e576f8f825`.


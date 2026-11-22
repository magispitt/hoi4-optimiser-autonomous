# Independent audit records

This branch stores release-audit attestations separately from development.

The auditor must bind every audit to an exact candidate commit on `autonomous-dev`.

Path:
`audits/<milestone>/<candidate-sha>.json`

Development history is not rewritten from this branch. The hourly worker may consume a PASS attestation and perform a separate administrative promotion on `autonomous-dev`.

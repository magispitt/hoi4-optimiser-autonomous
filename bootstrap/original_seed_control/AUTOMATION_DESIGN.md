# AUTOMATION DESIGN

## Recommended architecture
Use this seed to initialize a **private GitHub repository**. The repository, not a scheduled chat transcript, is the mutable source of truth. A recurring ChatGPT automation should read the repo, make one bounded tested increment, update state/receipts, and commit/push.

Do not use a giant ZIP as the mutable state between runs. Keep this master ZIP as bootstrap/recovery only.

## Why one development loop
Use one main six-hour development automation rather than recreating all specialist chats as independent schedules. The state files encode ownership and priority; the worker may enter the appropriate owner directory for one bounded task. Separate independent audit from development.

## Recommended cadence
Every six hours is technically reasonable, but run cost matters. Begin at four runs/day and review after 2-3 days. If many runs end `NO_SAFE_PROGRESS`, reduce cadence to 12 or 24 hours.

Suggested exact local times in America/Edmonton: 00:00, 06:00, 12:00, 18:00. Exact clock time is less important than serialization through Git commits.

## Concurrency rule
Never allow two development runs to work from the same starting commit. Before modifying anything, fetch/re-read current HEAD. If HEAD changed since the run began or an unmerged worker branch exists, abort/rebase safely rather than overwriting another run.

## Git strategy
Preferred simple model:
- protected `main`: last independently certified release / curated project state;
- `autonomous-dev`: current recurring development branch;
- each run commits directly to `autonomous-dev` only if HEAD is unchanged;
- release candidate gets a tag/branch and independent audit before merge/promotion.

If connector permissions make direct writes awkward, use one branch per run and open/merge a PR only after automated checks. Avoid multiple simultaneous branches unless needed.

## Human-approval boundary
The recurring worker may perform low-risk repository reads/writes and tests. It should require user/auditor intervention for:
- enabling new gameplay capture;
- changing certified baseline authority;
- accepting a planning approximation as exact;
- overriding a failed regression;
- release certification;
- destructive repository history changes.

## Suggested scheduled prompt
See `SCHEDULED_AUTOMATION_PROMPT.txt`. Keep the scheduler prompt short and stable; detailed behavior belongs in version-controlled repository instructions.

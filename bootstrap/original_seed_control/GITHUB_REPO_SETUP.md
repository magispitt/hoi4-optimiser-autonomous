# GITHUB REPOSITORY SETUP

1. Create a **private** repository, suggested name `hoi4-optimizer-autonomous`.
2. Extract the master ZIP locally. Commit the **contents of this seed directory**, not the master ZIP itself.
3. Keep large binary evidence files as normal Git blobs initially; every included individual file is intended to remain below GitHub's 100 MB hard per-file limit. If GitHub rejects a file, do not silently omit evidence—record the problem and decide whether Git LFS is compatible with the automation before migrating it.
4. Create `main` from the seed. Treat it as the curated baseline/authority branch.
5. Create `autonomous-dev` from `main`. The recurring worker should operate there.
6. Connect the GitHub repository to ChatGPT after the account/repository exists.
7. Test a manual repository read first. Then test one manual bounded development run before enabling the recurring schedule.
8. Only after the manual run proves it can read, write, commit and re-read its result should the six-hour automation be enabled.

The seed includes `.gitattributes` for binary saves/ZIPs and `.gitignore` for scratch/test caches.

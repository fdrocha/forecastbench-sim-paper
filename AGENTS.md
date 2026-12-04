Read README.md, workflow.yaml and docs/BOUNDARIES.md. Use documented offline smoke/check-data commands. `fbsim-paper build` overwrites generated files in the manuscript checkout; run it only when asked. Never implicitly run simulators, model APIs, downloads or production helpers. Never alter data, normalization, panels or scores to make checks pass. Keep credentials, raw provider responses, datasets and personal or human-subject records out of files and Git ancestry. Production settings and producer scripts belong in production/, byte-for-byte with provenance. Preserve attribution and source hashes. Manuscript and data publication are separate tasks.

Releases follow the README's "Releasing a paper version".

Data archive (`~/fri/all-data`): `data/` is what we publish with the paper, `private-data/` (same paths under `datasets/`) is what we keep but do not publish, and `metadata/` is the record of how the September 2026 archive was assembled, kept but no longer maintained.
- Every `fbsim-paper` command takes the `data/` folder as `--data-root` (or `FBSIM_DATA_ROOT`), so it runs the same on the published data.
- `data/` holds everything the commands read, everything in the reviewer supplement and every model response behind the paper's results. Change it only when asked, report every deletion, and move what should not be published to `private-data/` rather than deleting it.
- `data/SHA256SUMS.txt` covers every file in `data/`. `fbsim-paper check-data` checks it and the scorer pin; after a deliberate change to `data/`, rewrite it with `fbsim-paper check-data --write`.
- The published zip of `data/` is made only with `fbsim-paper package-data`.
- The reviewer supplement is made only with `fbsim-paper supplement`, which anonymizes it with the rules in `private-data/datasets/supplement-anonymization`.

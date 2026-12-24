# Laboratorio de aprendizaje DEStack

Prerequisite: Python 3. Run commands from the repository root.

1. **Discover & invoke.** In a new Codex session say: “Read
`catalog/core/skills/destack-mode/SKILL.md` and route this DEStack request.”
Open its metadata and `reports/provenance-matrix.md`. The explicit file read is
observable; automatic discovery remains unverified due to inherited skills.
2. **Route.** Run the three commands below and inspect `labs/routing-decisions.jsonl`.
`python scripts/destack.py route --task "replay duplicate incremental data"`
`python scripts/destack.py route --task "rename a heading"`
`python scripts/destack.py route --task "improve data quality"`
Expected: replay selected, then two no-selection results.
3. **Audit.** Temporarily add a missing `depends_on` ID to a fixture copy of a
metadata file and run `python controls/validate_catalog.py`; restore it. The
failure identifies the canonical ID, not a generated page.
4. **Build & review.** Run `python -m unittest labs.cases.test_replay`.
Candidate A overwrites a duplicate; B ignores it. The test preserves an
intentional comment about the logical key in the fixture.
5. **Compare.** Read `labs/README.md`; candidates A/B share input and rubric.
This is a comparison of approaches, not a multimodel or parallel execution.
6. **Reflect & evolve.** Change a draft node, validate, rebuild, inspect
`git diff docs/map.json`, then update the consumer with dry-run/apply.
7. **Promote.** Run the sync commands in `distribution/README.md`. A file
outside `.destack/managed` is intentionally untouched.

Rebuild the map with `python scripts/build_map.py`, then open
`docs/index.html`. Search and click nodes to see their source records.

# DEStack

DEStack is a small, portable personal framework for engineering practices. Its
canonical catalogue is versioned, traceable, testable, renderable as a local
map, and distributable as a selected projection. v0.1.0 is deliberately a
laboratory, not an exhaustive Data Engineering standard.

## Quick start

```powershell
python controls/validate_catalog.py
python controls/validate_pstack.py
python scripts/build_map.py
python -m unittest discover -s tests
Start-Process docs/index.html
python scripts/destack.py route --task "design a replayable incremental load"
```

DEStack runs from repository instructions and the local filesystem in a normal
[OpenCode workspace](distribution/opencode/README.md). Use the
[consumer projection](distribution/README.md) to share the same locked base
without sharing repository contracts. See the [routing guide](docs/routing-guide.md),
[skill authoring standard](docs/skill-authoring.md) and
[Repository First evaluation](docs/evaluation.md#repository-first-t8t9). The
[Phase 1 evidence](reports/phase1.md) records the context and functional checks.
`docs/map.json` and `docs/index.html` are generated from `catalog/`.

## Research archive

The [historical research index](reports/research-checkpoint/README.md) links
the preserved experiments, blocked runs and measurement limits. The
[Loyalty Engineering Lab](reports/loyalty-engineering-lab/README.md) is a
reproducible synthetic case study with optional historical controls.

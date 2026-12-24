# DEStack

DEStack is a small, portable personal framework for engineering practices. Its
canonical catalogue is versioned, traceable, testable, renderable as a local
map, and distributable as a selected projection. v0.1.0 is deliberately a
laboratory, not an exhaustive Data Engineering standard.

## Quick start

```powershell
python controls/validate_catalog.py
python scripts/build_map.py
python -m unittest discover -s tests
Start-Process docs/index.html
python scripts/destack.py route --task "design a replayable incremental load"
```

See `docs/learning-guide.md` for the reproducible exercises and
`docs/routing-guide.md` for the router boundary. `docs/map.json` and
`docs/index.html` are generated from `catalog/`; never use them as the source
of truth.

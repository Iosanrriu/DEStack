# Consumer projection

The sample consumer receives only the two pilot skills, under its own
`.destack/managed` path. It cannot write outside that path and refuses a
modified managed file. Try:

```powershell
python scripts/sync.py dry-run --consumer labs/consumer
python scripts/sync.py apply --consumer labs/consumer
python scripts/sync.py check --consumer labs/consumer
```

`sync.py` supports a local checked-out source in v0.1. A future release/PR
workflow is intentionally only a proposal; no remote polling is configured.

# Repository First consumer projection

From a versioned DEStack checkout, copy [consumer.example.json](consumer.example.json)
to `consumer.json` in each consumer. Adapt [consumer-AGENTS.md](consumer-AGENTS.md)
as the consumer's own `AGENTS.md`, including its technologies, scope, domain
contract and acceptance commands. In the consumer's `opencode.json`, append
`".destack/managed/core/skills"` to `skills`; add optional team skills as
separate directories, with distinct IDs. Consumers can also read the local
`SKILL.md` directly without registering it. From the DEStack checkout:

```powershell
python scripts/sync.py dry-run --consumer ../my-project
python scripts/sync.py apply --consumer ../my-project
python scripts/sync.py check --consumer ../my-project
```

Commit `consumer.json`, the contract, `.destack/lock.json` and `.destack/managed/`
in each independent repository. `repository_first: true` projects the guide
and pinned Pstack slice alongside the selected catalogue nodes. The lock hashes
the copied files; the consumer uses only repo-relative paths at runtime. The
source checkout is needed for initial projection or an intentional update.
`sync.py` refuses modified managed files and leaves consumer-owned files alone.
Regenerate and review the lock against the chosen DEStack revision on updates.

Existing manifests without `repository_first` keep their catalogue-only
projection. `labs/consumer` is the legacy opt-in data-engineering example.

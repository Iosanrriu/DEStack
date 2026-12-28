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
Each selected node includes its regular files recursively, preserving their
relative paths. Catalogue packages cannot overlap or contain links (including
hardlinks and reparse points), hidden/cache entries or non-portable paths.
The validator checks inline Markdown file links against catalogue packages;
sync also requires their targets to be included in the selected packages.
`sync.py check` compares the entire managed inventory against the authorized
projection and lock. Extra, missing or modified files and links are divergences.
`apply` refuses a divergent tree; it only removes previously locked, unchanged
files that the new selection no longer includes. Resolve local changes explicitly.
The lock uses SHA-256 over raw file bytes with relative POSIX paths, sorted JSON
keys, two-space indentation, UTF-8 and a single final LF. The projection hash
is SHA-256 of those canonical lock bytes. A successful `apply` normalizes earlier
locks; `check` still understands the legacy key format.

The change-control policy and its Git gate are always projected and
lock-checked, regardless of profile, selected IDs or `repository_first`.
When updating an existing consumer, add the policy link from
[consumer-AGENTS.md](consumer-AGENTS.md) to its own `AGENTS.md` once.
Sync does not rewrite the consumer's instructions. Manifests without
`repository_first` otherwise keep their catalogue-only projection.
`labs/consumer` is the legacy opt-in data-engineering example.

For domain skills, opt into `core+data-engineering` and explicitly select the
pilot ID in `consumer.json`. After sync, run
`python -B .destack/managed/scripts/discover_skills.py` from the consumer root.
It lists authorized descriptors from the local lock and manifest. It does
not load skill bodies into the session or install them as ambient OpenCode
skills. Repository First consumers do not require the source checkout at
discovery time.

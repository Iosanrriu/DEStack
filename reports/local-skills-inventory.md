# Local skills inventory — 2026-12-24

This is an inventory of harness-visible locations only; no global directory was
modified. Version/author/license are `unknown` unless stated by the package.

| Origin | Count | Examples | Decision / risk |
|---|---:|---|---|
| Personal Codex `~/.codex/skills` | 40 plus 7 system | `data-engineering-reliability`, `python-data-pipeline-practices`, `etl-observability-codegen` | Keep in place; defer adaptation: provenance/licensing is not declared in the SKILL frontmatter. |
| Personal agents `~/.agents/skills` | 14 | `supabase`, `hyperframes` | Keep; exclude from v0.1 scope. |
| System skills | 7 | `openai-docs`, `skill-creator` | Exclude: supplied by harness. |
| Plugin/runtime skills | 134 | Figma, Notion, Pages, spreadsheet | Exclude: third-party/cache content. |

The three data skills above overlap on pipelines: reliability governs durable
state, Python stages govern structure, and observability governs long runners.
They remain **local-existing, unadapted** until the owner confirms reusable
rights and provenance. The clean pilot selection instead contains two new,
DEStack-owned skills under `catalog/`; nothing was copied from the original
skills. Full discoverability of global skills in a new session is observable
only from the harness UI; this filesystem inventory does not prove activation.

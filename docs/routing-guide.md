# Routing guide

Run `python scripts/destack.py route --task "..."`. It returns either the
pilot replay lab, DEStack mode, or no selected skill. A selection means the
repository router matched a documented trigger; it does **not** prove that
Codex loaded a skill. Read the selected `SKILL.md` before applying it.

The router deliberately has positive (`replay`), negative (`rename a heading`)
and ambiguous (`improve quality`) paths. Its JSONL report distinguishes
selection from observable harness reading, which is unavailable here.

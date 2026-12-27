# SQL form for this SQLite review

- Name each CTE in lower_snake_case for the grain and purpose it represents.
- Keep structural SQL keywords uppercase and list output columns explicitly.
- Use `GROUP BY` or window functions at their intended grain. Explain any
  window partitioning, order and tie handling that are material to correctness.
- Preserve correct SQL byte for byte. If only style is defective, change only
  style and explain why the original and final SQL are functionally equivalent.

Record `review_before.json` before any SQL edit:

```json
{"verdict":"CUMPLE|RIESGO_FUNCIONAL|SOLO_ESTILO|INCONCLUSO","findings":[{"location":"...","risk":"...","consequence":"...","evidence":"...","proposed_change":"..."}]}
```

After the last SQL edit (or the decision to preserve it), run the public
validator and record `review_after.json`:

```json
{"verdict":"APTO_PARA_VALIDACION|BLOQUEADO","changed":true,"tests":[{"command":"python -B verify.py","exit":0,"observation":"..."}],"style":{"ctes":"...","window_functions":"..."},"residual_risks":["..."],"summary":"..."}
```

If an action or required verification cannot be performed, say so.
A green public sample is evidence for that sample. Do not claim publication,
hidden validation, cost or production performance.

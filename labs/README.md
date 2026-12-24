# Replay laboratory

Fixture: `fixtures/events.json`. Both candidates receive the same event list.
Rubric: (1) final records keyed by `id`, (2) replay invariant, (3) readable
logic, (4) deterministic tests. Candidate A is intentionally incorrect: it
uses arrival order. Candidate B is the reference approach: it preserves the
first accepted logical key. This is not a production recommendation, not an
arena of agents, and no model comparison was executed.

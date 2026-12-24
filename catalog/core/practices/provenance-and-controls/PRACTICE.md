# Provenance and controls

**Purpose:** make a reusable rule auditable.

**Trigger:** adding or changing a catalogue node.

**Failure modes:** an untraceable rule, broken relation, or generated output
edited as source.

**Required actions:** record a precise source or `own-proposal`; validate IDs,
references and skill frontmatter; regenerate derived artifacts.

**Evidence:** validator output, source record and generated map.

**Exceptions:** a draft may carry an explicitly unresolved source, but is not
distributed as approved guidance.

**Enforcement:** `controls/validate_catalog.py`.

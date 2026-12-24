# Design decisions

1. JSON metadata plus type Markdown is the source of truth: JSON permits a
stdlib validator and avoids storing unsupported custom fields in skill
frontmatter.
2. Super Board stays an unmodified read-only checkout. The DEStack renderer is
independent because v0.1 needs a minimal local artifact, not an upstream fork.
3. Local skills are inventoried but not copied; ownership/provenance is a gate.
4. Distribution projects selected IDs into `.destack/managed`, with a lock and
refusal on managed-file conflicts.

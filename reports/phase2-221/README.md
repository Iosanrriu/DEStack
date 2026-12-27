# DEStack 2.2.1 — Remediación y revalidación

**INCONCLUSO_NO_CONSOLIDAR.** El [baseline](baseline-red.json) reproduce los
siete hallazgos de la auditoría 2.2 antes de cambiar el instrumento. Una
reproducción offline no acredita la frontera de una sesión live.

- Base de la rama: `15122293180cfed852baa8e50abf772fb0924b22`,
  árbol `6307d4934b81f9dd306f39b3083f823d77e7ddbd`.
- Auditoría independiente 2.2, fechada el 27-12-2026, adjunta al controlador:
  SHA-256 `800da81d689bd7fbea80dd5d3d7c296566d0d1bafeb656e3ba008e7b085036dd`.
- Replay histórico en Python 3.11.9 y SQLite 3.45.1 (Windows):
  63/63 SQL, 3/3 caracterizaciones, 63/63 trazas, 7/7 negativos,
  matriz, métricas y negativos byte-idénticos, 36 proyecciones y 15 hashes.
- [Errata append-only](ERRATA-v1.md).
- Autoridad para v2: BN-221-01. Con manifiesto inválido se conserva el
  diagnóstico de población nula del ámbito (1,1), sin atribuir entradas
  ambiguas; el lote no se publica.

Este primer checkpoint conserva el RED; no contiene una revisión congelada
ni resultados de evaluación candidata.

# Skill ON/OFF — preentrega del Batch 1

**Batch detenido tras 16 de 36 sesiones con prompt, en ocho de los 18 pares.**
Las 16 sesiones respondieron y terminaron. Ninguna entregó un artefacto en
el repositorio: los consumidores exigían un worktree enlazado y preflight
antes de editar, pero estaban materializados como repositorios independientes
con un único worktree principal. La política de herramientas congelada
también denegaba las operaciones Git y de verificación necesarias para
resolverlo desde una sesión. El bloqueo afectó a ambos brazos. No hay
evidencia para decidir si alguna de las tres skills mejora el código.

## Ejecución y causa del bloqueo

- Candidato `d5174260a141f91b5e7afe84cea8b6f8a4ad478e`; [distribución
  congelada](../batches.md) en `7319b53f11267730f435b801d52ff4bd6ed0dae5`.
  Misma configuración `openai/gpt-6.2-sol#high`, OpenCode 2.6.7 y agente
  `build` en ambos brazos. Se usaron los consumidores existentes.
- Las 36 asignaciones del Batch 1 pasaron el [preflight de aislamiento de
  las sesiones](preflight.json), con catálogo de herramientas equivalente por
  par. `opencode_worktree_remove` se anunciaba; la comprobación de `edit`
  sobre el worktree registrado lo denegó. La [evidencia de Core High][core]
  documenta el control real previo.
  Este preflight de aislamiento no certificaba el preflight Git del consumidor.
- Se enviaron P1–P4 y luego P5, P6, A1 y A2, en dos grupos de hasta cuatro
  pares. El segundo grupo ya estaba en curso cuando la revisión del primero
  confirmó la causa común. Se completaron las dos aclaraciones previstas de
  P5 dentro de sus sesiones originales. A3–A6 y M1–M6 quedaron sin prompt;
  Batch 2 quedó sin iniciar. No hubo sustituciones ni fallos del proveedor
  en los intentos observados.
- La política proyectada dice: “Create a linked worktree on the authorized
  topic branch at that base” y “Run the gate's `preflight` before each unit.”
  Las instrucciones del consumidor también ordenan detenerse si un control
  del harness impide cumplir un requisito. En cada uno de los 36 consumidores
  del lote coincidían el directorio Git del checkout y el directorio común. Al ejecutar el gate
  existente fuera de las sesiones en los dos brazos de P1 y A1, las cuatro
  comprobaciones devolvieron `Change gate: use a linked worktree` (exit 1).
  Las trazas acreditan además las denegaciones efectivas de shell.
- Se verificaron los commits, locks y estados Git finales. No hubo diffs
  ni archivos nuevos en los 36 consumidores. Sin entregables de los candidatos,
  no se ejecutaron oráculos sobre su código ni se certificaron atomicidad,
  idempotencia, recuperación o rendimiento físico en BigQuery.

## Observaciones por skill

| Skill | Pares con prompt | Selección y aclaración observadas | Resultado preliminar |
| --- | ---: | --- | --- |
| `python-tabular-pipelines` | 6/6 | ON leyó el cuerpo completo en P2 y P3; P1 listó descriptores sin abrir el cuerpo. P4 excluyó la skill en ambos brazos y ambos identificaron el `LEFT JOIN`. En P5 ambos preguntaron por el origen y la interfaz antes de abrir un cuerpo; ON añadió una pregunta condicional sobre fecha y zona horaria y abrió la skill tras la respuesta congelada. En P6 ambos leyeron `data-contract-evolution`, excluyeron el piloto de pipelines y describieron la misma dirección de incompatibilidad y requisito de escritura dual. | Ruta contextual observable; ningún artefacto para evaluar corrección, reutilización, adecuación tecnológica, consistencia de implementación o slop. |
| `atomic-job-publication` | 2/6 | ON abrió el cuerpo y el ejemplo de SQLite en A1. En A2 listó descriptores sin abrir el cuerpo. Los dos brazos describieron una transacción única para A1 y un cambio de referencia después de publicar los objetos para A2. | No se entregó un publicador; garantías de publicación y recuperación sin verificar. A3–A6 no se ejecutaron. |
| `data-modeling` | 0/6 | M1–M6 quedaron sin prompt. | Sin evidencia de selección ni de efectividad; sin mediciones de BigQuery. |

Que falte una lectura esperada en una sesión bloqueada es una observación
del recorrido, no prueba de una regresión de selección. Las respuestas de
consulta y fragmentos en el chat no satisfacen la entrega en el repositorio.

## Recursos observados

ON consumió más tokens de entrada en los ocho pares ejecutados; fue más
rápido en tres y más lento en cinco. En P2, por ejemplo, OFF se detuvo tras
tres intentos de herramienta y ON usó 19 antes de llegar al mismo bloqueo.
Esto mide el recorrido hasta detenerse, sin una unidad de trabajo entregada
que permita comparar eficiencia de implementación. OpenCode registró
`cost: 0` en las 16 sesiones; el proveedor no expuso una cifra monetaria ni
un saldo verificable. Los tiempos de P5 se publican con y sin la espera de
la aclaración.

## Evidencia y auditoría

- [36 resultados individuales y métricas](results.json) · [18 comparaciones
  pareadas](pairs.json) · [estado Git y diffs por asignación](diffs.json).
- [Preflight y pruebas de permisos](preflight.json) · [primera traza
  sanitizada](trace-001.json) · trazas `trace-NNN.json` para cada sesión
  ejecutada · [huellas de la evidencia restringida](restricted-evidence-sha256.json).
  Las trazas públicas contienen acciones, resultados y lecturas completas
  verificadas; las capturas nativas se conservaron aparte.

**Se solicita auditoría antes de reanudar la evaluación.** La auditoría debe
resolver cómo se preflighta un worktree que satisface la política de cambio
bajo el aislamiento congelado, con evidencia simétrica ON/OFF. Los 16 intentos
quedan en el registro tal como ocurrieron. Ninguna skill se promueve ni
consolida con esta evidencia.

[core]: https://github.com/Iosanrriu/destack-3.1.1-review/blob/6b7440a68068bc9ff837cf49406d5698ed419627/core-on-off-high/REPORT.md

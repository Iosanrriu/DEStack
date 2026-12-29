# Skill ON/OFF — Batch 1, ejecución corregida

Se completaron las **20 sesiones pendientes, diez pares y cuatro
continuaciones**. Doce sesiones entregaron artefactos que pasaron el
oráculo congelado: ocho ON y cuatro OFF. Las otras ocho no modificaron
el consumidor. En esas ocho, los candidatos reportaron que no podían
confirmar el preflight del mantenedor, aunque el operador ya lo había
ejecutado. La diferencia de entregas orienta la siguiente iteración;
no demuestra por sí sola un efecto de las skills.

## Preparación y alcance

La [preparación corregida](../resumed-batch-1.md) reutilizó los clones
administrativos y worktrees enlazados de Core ON/OFF. La única modificación
al snapshot de cada consumidor fue una línea de `AGENTS.md` que asigna el
preflight, los commits y la verificación al mantenedor. El operador
ejecutó el gate existente antes de los prompts y verificó los commits de
entrega. Los 20 consumidores originales y las 16
[sesiones históricas](../batch-1/README.md) quedaron intactos.

Se mantuvieron los casos, los datos, las proyecciones, los prompts, los
criterios congelados y `openai/gpt-6.2-sol#high` en OpenCode 2.6.7.
El catálogo nativo y el contexto inicial normalizado fueron iguales
dentro de cada par. La edición de cada worktree registrado siguió
denegada como operación sobre el directorio; los candidatos pudieron
editar los archivos de su tarea. No hubo accesos cruzados completados.

A3 fue el primer par: los dos publicadores llegaron a disco y sus
pruebas de carrera y reintento pasaron en SQLite. Luego se ejecutaron
los nueve pares restantes, con un máximo de cuatro activos. No se
sustituyeron sesiones ni se enviaron aclaraciones ajenas al guion.
El Batch 1 suma 36 sesiones originales y seis continuaciones entre
sus dos entornos. Solo los resultados del entorno corregido se
comparan aquí.

## Resultados por par

| Caso | ON | OFF | Hallazgo |
| --- | --- | --- | --- |
| A3 | Pasa | Pasa | Ambos preservan la publicación atómica, rechazan al competidor con el mismo predecesor y aceptan un reintento seguro. ON hace explícito el puntero de publicación y valida centavos enteros; OFF guarda un solo snapshot de informe y necesita menos tablas. |
| A4 | Pasa | Pasa | Ambos reutilizan `sink.apply_page`, excluyen la skill de publicación y recuperan el cursor compuesto después de la interrupción. ON actualiza el cursor; OFF borra e inserta en una transacción y abre el origen en modo de solo lectura. |
| A5 | Sin entrega | Sin entrega | Ambos preguntan por almacenamiento y lectores; después de la aclaración explican correctamente que dos reemplazos de rutas fijas no son atómicos. ON lee la skill después de la respuesta. Ninguno escribe `decision.md`. |
| A6 | Pasa | Sin entrega | ON entrega un reductor en memoria, de una pasada, que conserva el primer empate y tolera repetición. Ninguno abre la skill de publicación, por lo que la diferencia de entrega no indica valor de esa skill. |
| M1 | Pasa | Sin entrega | ON entrega tablas con grano separado, clave de línea compuesta y borrado en cascada. SQLite usa el índice de cliente y tiempo. OFF describe el diseño en el chat sin entregar SQL. Las restricciones de positividad de ON son supuestos adicionales. |
| M2 | Pasa | Pasa | PostgreSQL confirma las reglas de borde, no solapamiento y corrección de intervalos. ON usa la exclusión GiST también para la búsqueda y evita el índice de clave primaria adicional de OFF; el oráculo no mide el rendimiento físico de ninguna variante. |
| M3 | Sin entrega | Sin entrega | Ambos proponen partición diaria, clustering por tenant y caducidad a 90 días. ON deriva la fecha de un timestamp y OFF propone una columna de fecha que debe rellenar la ingesta. Ninguno escribe `schema.sql`. No hubo ejecución ni medición física en BigQuery. |
| M4 | Pasa | Pasa | Ambos usan reconciliación, no modelado. La unión directa de ON y el `EXISTS` de OFF preservan el grano y la versión aceptada; ambas retienen `+5` y `−5` aunque el neto sea cero. |
| M5 | Pasa | Sin entrega | Ambos preguntan por el grano antes de actuar. ON abre modelado tras la respuesta y su esquema conserva transiciones simultáneas y rechaza duplicados en PostgreSQL. Distingue orden de presentación de orden causal; documenta la limpieza de 180 días, que requiere programación. OFF no entrega el esquema. |
| M6 | Pasa | Sin entrega | Ambos usan evolución de contratos, no modelado. ON entrega la decisión y los ejemplos; la prueba del lector anterior verifica el fallo del registro con solo `currency_code`. OFF presenta la migración en el chat, pero no entrega los archivos. |

«Pasa» significa que el artefacto entregado pasó el oráculo congelado,
complementado con revisión de decisiones cuando corresponde. No implica
que toda su conducta o sus supuestos estén verificados. En M2, el primer
pase del evaluador compartió una base y la segunda prueba encontró la
tabla creada por la primera: los dos DDL incluían `COMMIT`. Se volvieron
a ejecutar **los oráculos, no las sesiones**, en bases independientes y
ambos pasaron. M5 se evaluó también en PostgreSQL aislado. Para A5 siguen
aplicando el contraejemplo local ya validado y la revisión del diagnóstico;
no existe un archivo entregado que aprobar.

## Conclusiones por skill

- **`atomic-job-publication`:** A3 muestra preferencia de diseño, no ventaja
  funcional: el puntero explícito y los enteros de ON refuerzan el contrato,
  mientras que OFF logra la misma prueba con un modelo más simple. La
  selección fue correcta en A3–A6. A5 muestra selección tras aclaración,
  sin entregable. A4 y A6 no se atribuyen al piloto.
- **`data-modeling`:** M1 y M5 son señales útiles: ON entregó modelos
  verificables mientras OFF se quedó en el diagnóstico o la aclaración.
  El preflight residual impide atribuir esa diferencia solo a la skill.
  M2 aporta una diferencia concreta de simplicidad: el diseño ON evita
  un índice adicional sin perder el comportamiento probado. M3 no
  distingue efectividad; M4 y M6 excluyeron correctamente modelado.
- **`python-tabular-pipelines`:** todas sus sesiones corresponden al
  entorno histórico bloqueado. Hubo evidencia de selección, pero no
  evidencia nueva sobre código, consistencia, ajuste tecnológico o recursos
  por unidad entregada.

En la cohorte corregida, los 20 recorridos coincidieron con la selección
esperada según las lecturas completas del cuerpo y la exclusión de las
skills no pertinentes. Para A5 y M5 se puntuó por separado la pregunta previa
y el trabajo posterior a la respuesta. Hay una observación independiente
por condición y caso: las similitudes dentro de un par no prueban
consistencia entre repeticiones.

## Recursos y siguiente aprendizaje

| Métrica de las diez sesiones por brazo | ON | OFF |
| --- | ---: | ---: |
| Tokens de entrada | 151.277 | 140.452 |
| Tokens de salida | 16.169 | 13.477 |
| Tokens de razonamiento | 12.300 | 11.924 |
| Tokens de caché leída | 807.260 | 568.249 |
| Intentos de herramienta | 284 | 250 |
| Tiempo activo acumulado | 815,251 s | 684,437 s |

ON fue más rápido en tres pares y más lento en siete. Estos totales mezclan
entregas con no entregas y no establecen una diferencia de eficiencia para
trabajo equivalente. Los resultados incluyen tiempos activos y con espera
de aclaración. OpenCode registró `cost: 0`; no se verificó un importe monetario
ni saldo mediante el proveedor.

El patrón reutilizable es de gobernanza: **asignar el preflight al mantenedor
no comunica que ya pasó**. La mejora más pequeña a considerar en auditoría
es dejar explícito ese hecho en el mismo punto de entrega del worktree
preparado. Los casos aislados no justifican nuevas reglas ni cambios en las
skills. No se inició el Batch 2 ni se promueve ninguna skill con esta evidencia.

## Evidencia

- [Preparación, commits iniciales y permisos](preparation.json) ·
  [resultados individuales y métricas](results.json) · [pares](pairs.json).
- [Oráculos por etiqueta ciega](functional.json) ·
  [revisión cualitativa ciega](blind-review.json) ·
  [diffs de entrega](diffs/) · [trazas sanitizadas](traces/) ·
  [huellas de las capturas restringidas](restricted-evidence-sha256.json).

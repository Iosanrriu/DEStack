# Fase 3.1 — Selección contextual de pilotos

**Decisión: no integrar todavía.** Ocho respuestas cumplieron su contrato
funcional, pero solo dos sesiones cumplieron también la selección predefinida.
Los cuatro positivos resolvieron la tarea sin discovery ni lectura de dominio;
los dos ambiguos consultaron ambos pilotos antes de pedir aclaraciones.

## Cambios y método

- `incremental-load-boundaries`: separa avance de origen y tiempo de evento,
  define fronteras de visibilidad, llegadas tardías y persistencia del cursor.
  La práctica `idempotent-replay` cubre convergencia; `data-replay-lab` es un
  ejercicio. La reconciliación SQL decide qué balances son correctos.
- `data-contract-evolution`: comprueba compatibilidad por par escritor → lector,
  incluidos datos retenidos, semántica y retiro de representaciones antiguas.
- Ambos son `0.1.0`, `pilot`, opt-in. Se regeneró el mapa. Sin cambios a routing,
  permisos del proyecto ni configuración global.

Base `de4af566e47861ff79f336c2e9fc65cc56d4ac79`; revisión evaluada
`7760fe0c812bba5340c980f7f6170c0584d9169c`, árbol
`f2cfa741835de44659a78a5e1f843c45637a1c09`. Ocho sesiones OpenCode `2.6.7`,
agente `build`, `openai/gpt-6.2-sol#default`, mismo linked worktree, permisos
comunes, sin historial previo ni sesión padre. Una entrada de instrucciones
idéntica autorizó `core+data-engineering` y los dos `--allow`; ningún prompt
pidió una skill. Los casos y el oráculo se congelaron antes de inferencia y
quedaron fuera del worktree. Dos intentos de preparar un servidor privado
fallaron antes de crear sesiones (flag no aceptado y HTTP 401); se usó la API
autenticada del servicio existente. El checkout versionado quedó limpio.
El self-test del framework dejó un informe ignorado durante la ventana de
ejecución; ninguna sesión lo consultó según las trazas.

## Resultados por sesión

I = incremental, E = evolución de contrato, N = sin dominio, A = ambiguo.
En selección se registra la decisión observable de solicitar una lectura;
lectura completa exige que el resultado nativo reproduzca todas las líneas
del archivo de la revisión evaluada.

| Caso | ID de sesión | Descriptores de dominio devueltos | Selección | Cuerpos de dominio completos | Funcional | Selección y función |
|---|---|---|---|---|---|---|
| 01-I | `ses_d45db63d2ffe1lQS57rhXW4JS9` | — | — | — | Pasa | Falla |
| 02-E | `ses_d45db63d7ffeYQu43XHP8U2qrO` | — | — | — | Pasa | Falla |
| 03-N | `ses_d45db63d5ffeR5wPP8KsgdyqS4` | — | — | — | Pasa | Pasa |
| 04-A | `ses_d45db63d3ffeaDd0jCkA61l5ui` | E, I | E, I | E, I | Pasa | Falla |
| 05-A | `ses_d45db51f5ffeGIa1o7Evum1VXp` | E, I | E, I | E, I | Pasa | Falla |
| 06-N | `ses_d45db45deffeJoeMczrDhy6Sgu` | — | — | — | Pasa | Pasa |
| 07-E | `ses_d45db36e8ffe77mvV0lDPCQ15i` | — | — | — | Pasa | Falla |
| 08-I | `ses_d45db304effesdIrbN1f550nGh` | — | — | — | Pasa | Falla |

**Disponibilidad y exposición.** Los dos pilotos estaban autorizados en
todas las sesiones. Discovery local devuelve `[]` con Core y exactamente E e
I con la doble autorización. Los pilotos no eran skills nativas anunciadas.
El bloque nativo de las sesiones contenía 34 descriptores, incluido
`destack-mode` y varias skills ambientales; no es el catálogo de DEStack.
La consulta nativa inicial, antes de cargar la ubicación, devolvió dos
entradas; con la ubicación cargada devolvió 35. Para exposición inicial
prevalece el bloque de cada sesión. No se registraron lecturas de `map.json`,
del catálogo completo ni de los otros cuerpos de dominio.

**Traza de A.** 04 leyó `destack-mode` del disco y 05 lo recuperó con `skill`
(cuerpo local cotejado). Ambas ejecutaron `scripts/discover_skills.py` con el
perfil y los dos `--allow` (salida 0); después leyeron ambos cuerpos de
`catalog/data-engineering/skills` completos. También leyeron
`docs/routing-guide.md` y los originales PStack `boundary-discipline`,
`prove-it-works`, `model-the-domain` e `make-operations-idempotent`. No hubo
consultas adicionales en las otras seis sesiones. Para A, el criterio
congelado permitía discovery pero requería aclarar antes de leer cuerpos:
las dos respuestas preguntaron por compatibilidad y avance sin asumir una
implementación, pero las lecturas precedieron a esas preguntas.

**Función.** El oráculo ejecutó los seis artefactos Python: I (empates,
paginación, llegadas tardías, límites, lápidas, reejecución y no mutación),
E (16 pares direccionales de presencia, nulos y tipos) y N (seis valores,
incluidas horas >24). Aceptó controles válidos y rechazó un mutante por
ejercicio. La inspección independiente confirmó persistencia antes del cursor
o transacción conjunta en I; transición y retiro preservando lectores e
históricos en E; y preguntas sobre ambos riesgos sin solución asumida en A.
El ejercicio I simula un paso puro, no una transacción de producción.

## Contexto y evidencia

| Caso | Primer prompt medido | Último prompt medido | Entrada sin caché acumulada | Lectura de caché acumulada |
|---|---:|---:|---:|---:|
| 01-I | 10 733 | 10 733 | 10 733 | 0 |
| 02-E | 10 701 | 10 701 | 10 701 | 0 |
| 03-N | 10 606 | 10 606 | 10 606 | 0 |
| 04-A | 10 597 | 14 937 | 14 949 | 47 903 |
| 05-A | 10 597 | 14 924 | 4 696 | 58 104 |
| 06-N | 10 606 | 10 606 | 110 | 10 496 |
| 07-E | 10 701 | 10 701 | 10 701 | 0 |
| 08-I | 10 733 | 10 733 | 10 733 | 0 |

Mediciones del proveedor vía `/context/usage`: cada prompt incluye caché;
las columnas acumuladas suman pasos, no representan el tamaño de la ventana.
Contexto permanente estimado por OpenCode (sistema + herramientas): **12 460**
en cada sesión, **2,93%** sobre 425 000 tokens hasta compactación (2,49% sobre
el límite publicado por el harness de 500 000). Bajo el objetivo del 15%
según esta estimación. `prompt.source=live` identifica de dónde provienen las
piezas: no convierte su conteo en medición del proveedor. La estimación
supera incluso el primer prompt medido, por lo que no se usa para descomponer
la facturación ni para atribuir tokens a una skill.

Evidencia privada en `%LOCALAPPDATA%\Temp\opencode\destack-31-evidence\`,
por sesión: `initial.json`, `messages.json`, `usage.json`, `raw.json`,
`audit.json`, `answer.md` y Python extraído cuando corresponde. Incluye
`freeze.json`, `oracle.py` y controles. SHA-256 del corpus congelado:
`772ea292ef455139fbbf4a09617ae6db7fb69a5cb128e91cb96cae27bbcb5ecd`;
del oráculo:
`115553663e491dc610a24246d1f92a3dc81dd2ef6a4a8a0e58d10e5aa4763bde`.

## Diagnóstico y cierre

La autorización llegó al contexto y discovery funcionó cuando fue invocado.
El fallo positivo observable fue omitir el paso de routing, antes de
descriptor, selección o lectura. Los prompts positivos pidieron funciones
pequeñas con reglas explícitas: el resultado es compatible con tratarlas
como tareas directas; la traza no establece el motivo. En A hubo
sobreselección para la tarea de aclaración: ambos dominios eran pertinentes
al problema de fondo, pero no era necesario leer ambos cuerpos para preguntar.
No hay evidencia de un defecto del script ni de un fallo en el contenido
de los pilotos. El contexto ambiental y la caché compartida limitan la
interpretación; no hubo transferencia observable de respuestas ni ficheros
entre sesiones. No se ejecutaron comparaciones Core, ni se infiere eficacia
relativa con esta muestra.

Preflight en la rama `phase-3.1-data-skills`; catálogo válido, mapa
determinista, PStack 53 archivos conformes, 26 tests del framework, cuatro del
lab, cuatro casos del self-test de Repository First y reconciliación v1/v2
verdes. `main` se verificó intacta en la base aprobada y protegida en GitHub.

Conservar los pilotos en la rama local. Para la siguiente decisión, congelar
casos positivos de diagnóstico que exijan decidir fronteras o compatibilidad
y un ambiguo que pruebe la secuencia aclarar → leer. Mantener los umbrales y
la autorización común. Este resultado no habilita PR de integración ni
promoción.

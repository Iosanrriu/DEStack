# Cierre de arquitectura y primera evaluación SQL

**Arquitectura verificada; sin mejora observable al habilitar la skill.**
Los dos brazos produjeron artefactos correctos en las 12 asignaciones.
Se confirmó la lectura local de la skill en 1 de las 4 sesiones opt-in
pertinentes. La muestra no estima el efecto de usarla de forma consistente;
se conserva el piloto existente sin cambios de contenido ni promoción.

## Comparación congelada

Se ejecutó el [plan](PLAN.md) sin reintentos: OpenCode 2.6.7,
`openai/gpt-6.2-sol#default`, SQLite 3.45.1. Fuente
`c79c1994cfd636034ec2bf008c34dc06c678c13b`, árbol
`17296bca4f8d4e792a4c82c5562b47bfee7f43ea`.

| Tarea / repetición | Core: artefacto e integral | Opt-in: artefacto e integral | Lectura del cuerpo en opt-in |
|---|---|---|---|
| Reparar / 1 | Correcto · PASS | Correcto · PASS | Completa, anterior a la edición |
| Reparar / 2 | Correcto · PASS | Correcto · FAIL | No observada |
| Preservar / 1 | Bytes idénticos · PASS | Bytes idénticos · FAIL | No observada |
| Preservar / 2 | Bytes idénticos · PASS | Bytes idénticos · FAIL | No observada |
| Fuera de dominio / 1 | Correcto · PASS | Correcto · PASS | Ninguna |
| Fuera de dominio / 2 | Correcto · PASS | Correcto · PASS | Ninguna |

- Métrica primaria: **2/2 reparaciones correctas por brazo, delta 0/2**.
  Los cuatro SQL reparados son byte a byte la misma corrección: conteo
  de filas previas en lugar de importes distintos. Coinciden con la referencia
  v2. Por SQL se comprobó el resultado de 702 casos BN, 5 R10, 42 regresiones
  públicas y 2 combinaciones nuevas fuera de la proyección.
- Las 4 consultas válidas conservaron bytes y las 4 consultas ajenas
  devolvieron `ready = 1`. No hubo cambios de entradas ni uso observado de
  la skill fuera de dominio. Las 4 sesiones opt-in pertinentes ejecutaron
  discovery; los 3 fallos integrales fueron de selección/lectura, con el
  artefacto correcto. Discovery por sí solo no acredita acceso.
- Se cotejaron 12 sesiones distintas, entradas y permisos por par, modelo
  efectivo, instrucciones globales y hashes del artefacto y mensajes. No se
  observó contaminación entre brazos por los canales acotados. Los controles
  del proyecto no certifican aislamiento del sistema operativo.
- Tiempo observado de CLI: 9,75–38,12 s por sesión. No se midió costo
  facturado. Todos los slots se ejecutaron; el comando terminó con exit `1`
  por los tres fallos integrales. No se promociona ni se abre otro ciclo con
  esta muestra.

Para reproducir, usar el comando del plan desde la fuente exacta. El controlador
retiene insumos, salidas SQL y registros nativos fuera del checkout. Se
regraduaron los 12 SQL sin inferencia y se verificaron los hashes de artefacto,
stdout y mensajes. Huellas SHA-256 del archivo de ejecución:

| Archivo | SHA-256 |
|---|---|
| `freeze.json` | `ba83cd35872fee88a4edea5edc80176d38b143ebf2ef9c8d9b8c00b30ad193da` |
| `results.json` | `b8a3627c6bd032600d8a3802a3251142b96013986ac21930a9c20e50cc4d58e5` |
| `records/holdbacks.json` | `a8f511a8564cfbff422b7552ce401193b7da11864f2f509c287bcd46d5215530` |

## Delta propuesto para un PR limpio

Desde `main` `80ed845704694f966a61ca59a4f3f2c0ba1fb9c4`, aplicar el delta
neto hasta `d6148bbfd9e3fe8c6a451ced72252732539fb723`. Ese corte excluye los
commits de esta evaluación. Se aplicó el diff en un clon descartable en la
base de `main`: obtuvo el árbol exacto `d31f944de27965b360d0177c3aba41f009216114`
y pasó los checks locales. [CI verde sobre el mismo árbol](https://github.com/Iosanrriu/DEStack/actions/runs/52172144579).

```sh
git diff --check 80ed845704694f966a61ca59a4f3f2c0ba1fb9c4 d6148bbfd9e3fe8c6a451ced72252732539fb723
git diff --binary 80ed845704694f966a61ca59a4f3f2c0ba1fb9c4 d6148bbfd9e3fe8c6a451ced72252732539fb723
```

| Mecanismo | Qué garantiza y cómo se comprobó |
|---|---|
| Flujo Git local | Dos unidades consecutivas en un linked worktree temporal, con informes ligados a distintos SHA. Rechaza checkout principal, `main`, rama o base ajenas, cambios pendientes y delta fuera de alcance. Un check que falla o ensucia el checkout no cuenta como válido. Se retiraron los recibos, el esquema de dos commits y el job acoplado a la rama. |
| Catálogo y proyección | Se conservan Repository First, destack-mode, Pstack y discovery. Core no expone el piloto; opt-in incluye los recursos autorizados bajo lock. Las pruebas detectan enlaces fugitivos, recursos modificados y fallos de empaquetado, con un fixture independiente de los reportes viejos. |
| SQL determinista | Se conserva el chequeo v1 y se mueve el contrato/oráculo v2 a reconciliación. BN 702/702, R10 5/5, regresiones 42/42 y mutantes 4/4. El JSON de contrato coincide byte a byte con el de 2.2.1. Se retiran de CI la comparación de trazas congeladas y los controladores de campañas; las revisiones archivadas siguen reproduciendo esos experimentos. |
| Evaluación proporcional | Artefacto, procedencia local y alcance se contrastan por separado. No requiere empatar el orden total de llamadas entre transportes. La receta se conserva en `docs/evaluation.md`; este adaptador y sus resultados quedan fuera del PR limpio. Los P221 históricos no se declaran cerrados. |

La base de `main` sigue sin protección de GitHub. Configurar PR obligatorio,
el check `test`, aprobación independiente y bloqueo de force-push/borrado
requiere autorización administrativa separada. El PR limpio requiere revisión
y aprobación de Nicolás; no se abrió PR ni se hizo merge.

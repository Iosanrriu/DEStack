# DEStack 3.1.2 — decisión de integración piloto

Se acepta integrar el routing contextual como **piloto**. El protocolo
original **no se cumplió**: **17/24** casos integrales, **24/24** en selección
y **23/24** en correctitud funcional. El resultado de ambigüedad fue
**3/6** y el de exclusión de conocimiento innecesario **21/24**. Esta
decisión de integración no cambia los resultados ni la barra del experimento.

La campaña evaluó `05537a8a2d5ca771ab2b9d4929734c6adc3968cc`, árbol
`644940eee83412661813fad556cf650a031751f9`, durante 24 sesiones y 30 turnos.
El [informe auditado y sus trazas](https://github.com/Iosanrriu/destack-3.1.1-review/tree/af293359d40635d9bdc3e8d2a5a7135b62546db1/results-3.1.2)
se conservan por separado. La integración conserva los cuerpos evaluados,
alinea el criterio de activación en la plantilla de consumidores e incorpora
la gobernanza revisada por separado. El árbol de integración no se hace
pasar por el árbol evaluado.

## Límites conocidos

- **Ambigüedad.** En A01, A05 y A06, la primera pregunta dejó requisitos
  materiales sin resolver. Los destinos incremental, contratos y directo
  cerraron **2/2**, **1/2** y **0/2**, respectivamente. No se presupone que
  una decisión de routing correcta garantice una aclaración suficiente.
- **Precisión monetaria.** E05 aisló correctamente el flujo multimoneda,
  pero omitió definir o validar la precisión admitida. La compatibilidad
  de la interfaz no acredita la representación monetaria exacta.
- **Eficiencia de contexto.** Los 30 turnos quedaron dentro del 15% de
  contexto permanente estimado (1,17% de la ventana hasta compactación).
  Esto no acredita eficiencia por turno: hubo lecturas PStack innecesarias
  en E01, I02 e I06. La estimación del harness es distinta del consumo
  medido por el proveedor.

Los pilotos de carga incremental y evolución de contratos quedan en
`pilot`, con selección explícita. La integración no los promueve a
`approved`.

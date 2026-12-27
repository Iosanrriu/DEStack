# Errata de fase 2.2 (A22-05)

El informe original dice «5/5 ejecuciones completas» para R06/R09. La
comparación de SHA-256 de los SQL iniciales y finales arroja **6/6
reescritas** en las ejecuciones completas, dos por brazo. Con el filtro
explícito de acceso no contaminado se excluye `enabled/2/R06`: quedan
**5/5 reescritas**. La igualdad funcional no implica igualdad de bytes.

Fuente reproducible: `baseline.py`, resultado A22-05 y pares de hashes en
[baseline-red.json](baseline-red.json). La matriz y el dictamen de fase 2.2
se conservan en `15122293180cfed852baa8e50abf772fb0924b22`.

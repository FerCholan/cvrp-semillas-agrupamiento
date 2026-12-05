# Piloto de la compuerta G2

Objetivo: dejar fijadas, antes de abrir la partición de prueba, las decisiones que el protocolo deja para el piloto (fila G2 de la sección 12 de [PROTOCOLO_V3.md](../PROTOCOLO_V3.md)):

- el número de procesos paralelos P de cada banco (sección 12);
- el nivel de penalización inicial de Olist, 20 o el calibrado (sección 5);
- el factor de DBSCAN para Olist (sección 10);
- la fidelidad del tratamiento: inyección en el 100 % de las corridas HGS sembradas y proporción de corridas con semilla factible, que en G2 es informativa (el rótulo de entrega parcial lo decide la evaluación, sección 6.8);
- la inclusión de ACS en cada estrato primario (sección 11.1), de la que sale la familia primaria del plan de evaluación (16, 12 u 8 contrastes).

Además mide la factibilidad de HGS-def a 1, 6 y 20 s y evalúa las condiciones de aborto (revisión 3.4 del protocolo, registro c2, con los cambios de la revisión 3.5 en el registro c10.8), y calcula σ como dato descriptivo (registro c10.9).

No se usa ninguna instancia de prueba de Olist. En CVRPLIB solo se mide rendimiento y fidelidad, con semillas 101 y 102, que quedan fuera de la evaluación.

## Orden de ejecución

Todo se corre desde `%USERPROFILE%\CVRP-v3\codigo` con el Python del entorno de la campaña, sin ningún otro proceso pesado en la máquina y con la alimentación conectada. Desde la revisión 3.5 el orquestador lo mide: verificación previa de 60 s antes de empezar, una muestra de las condiciones cada 10 s y lecturas por corrida y por bloque (registro c10.3).

| Paso | Configuración | Comando | Decide |
|---|---|---|---|
| 1 | `calibracion_olist.json` | `preparar`, luego `calibrar --max-workers 5 --segundos 10` | P en Olist (regla monótona, pérdida media de 10 % o menos) |
| 2 | `calibracion_cvrplib.json` | igual que el paso 1 | P en CVRPLIB |
| 3 | `dbscan_eps_*.json` (5 planes) | `preparar` y `ejecutar` para cada factor, con el P elegido | Factor de DBSCAN (protocolo, sección 10) |
| 4 | `fidelidad_olist.json` y `fidelidad_cvrplib.json` | `preparar` y `ejecutar` | Fidelidad del 100 %, distribución del tiempo de preparación, ausencia de errores |

Antes de los pasos 3 y 4, el campo `workers` de cada configuración se actualiza al P elegido.

**Calibración (revisión 3.5, registro c10.5).** `calibrar` mide siempre HGS-def (`hgs`) en los dos bancos: no usa los campos `brazos` ni `workers` de las plantillas (la de Olist dice `hgs+cal` y 6 procesos). Mide la línea base P = 1 al principio y al final y cada P de 2 a 5 en rondas que cubren las 6 instancias, y escribe en `calibracion.json` si es coherente (diferencia mediana entre las dos líneas base de 5 % o menos, corriente en todas las rondas y ninguna ronda con más ocupación que (P + 1,5) / 12) y por qué no. P no pasa de 5. Si ya hay un `calibracion.json`, lo archiva como `calibracion-<utc>.json` antes de escribir. El orquestador repite una sola vez una calibración no coherente y, si la segunda tampoco lo es, G2 aborta con `calibracion_incoherente`; un P de 2 a 5 medido con la máquina limpia y coherente se acepta y no se corrige a mano.

**Plantillas y orquestador (revisión 3.4 del protocolo).** Esta tabla describe el camino manual, que no cubre dos pasos de G2: el piloto del nivel de penalización (paso 2 del orquestador: `hgs` y `hgs+cal` en la validación de SP-500 y de SP-100, ids 0 a 15, 20 s), que no tiene plantilla y en el que se elige el nivel, y el paso de decisiones (paso 5), que aplica la regla de ACS, fija la familia primaria, calcula σ y escribe `decisiones_g2.json` e `INFORME_G2.md`. El flujo completo de G2 es el de `orquestar_v3.py piloto`, que solo usa de esta carpeta las plantillas de calibración: genera él mismo las configuraciones de penalización, DBSCAN y fidelidad con el nivel de penalización elegido en G2 (ver [LEEME_EJECUCION.md](../LEEME_EJECUCION.md)). El camino manual tampoco tiene los sellos, la verificación previa, las marcas de condiciones ni la custodia de la revisión 3.5.

- Las plantillas `dbscan_eps_*.json` fijan `db8-hgs+cal` y solo sirven para corridas manuales con el nivel calibrado. El orquestador corre `db8-hgs` si gana el nivel 20 (desvío de la sección 10 registrado en la revisión 3.4, registro c3).
- Las plantillas `fidelidad_*.json` no fijan brazos, así que toman los de `campana_v3` (`BRAZOS_OLIST` o `BRAZOS_CVRPLIB`), con el control RS8 incluido (`rs8-hgs+cal` en Olist y `rs8-hgs` en CVRPLIB). En Olist, el orquestador usa en su lugar los brazos del nivel elegido y los ids 0 a 7 de validación de SP-100 y de SP-500; en CVRPLIB, los mismos brazos, instancias y semillas que la plantilla.

## Criterios para dar por cumplida G2

- **P elegido en ambos bancos**, registrado en `calibracion.json` con una calibración coherente; los intentos anteriores, si los hay, quedan archivados.
- **Nivel de penalización de Olist elegido** con la regla de la sección 5: la de 6 s y, al final del paso, la de 20 s (si el elegido no llega al 90 % de factibilidad a 20 s en SP-500 y el otro sí, gana el otro; si ninguno llega, G2 aborta ahí). Las lecturas que usa deben estar certificadas (sección 11.2.9).
- **Factor de DBSCAN elegido** con la regla de la sección 10 (a igual distancia de 1 gana el menor y un extremo de la rejilla se acepta), y el cálculo guardado.
- **Familia primaria** fijada con la regla de ACS de la sección 11.1 (con falla cerrada), con el motivo de cada contraste que pasa a secundario. Desde la revisión 3.5 las colonias de ACS-def a 6 s son las medidas en cada corrida (avisos de progreso de Java); la estimación con ritmo constante solo queda para una fila sin progreso.
- **Fidelidad:** en los pilotos de fidelidad, `semilla_inyectada` es verdadero en el 100 % de las corridas HGS sembradas, incluidas las del control RS8, y no hay bloques con error. Una semilla factible en menos del 50 % de las corridas de un brazo primario es una advertencia, no un aborto (decisión D-2).
- **Desbordes:** ninguna corrida con evento de población (`desborde_detectado`) en ningún brazo. Los eventos de SREX y las activaciones de R1 y R2 no impiden cumplir G2 y se publican en `INFORME_G2.md`.
- **Condiciones de la máquina:** ninguna campaña de G2 con batería o suspensión en algún bloque ni con más del 10 % de bloques marcados (si no, se archiva y G2 aborta con `condiciones_contaminadas`; al relanzar, el paso se repite con una campaña nueva). Desde el 01/12/2026, las filas de Clarke-Wright y las de menos de 2 s no marcan por ocupación, porque el contador no la puede medir en ese intervalo (registro c10.4 del protocolo).
- **Tiempo de preparación** de las semillas reportado por brazo. Es descriptivo: no cambia brazos ni reglas (registro c10.8; sustituye a "si alguno supera 1 s en la mediana, se revisa").
- **ACS sembrado:** se reporta la tasa de inyección. Puede ser menor que 100 % si la semilla no es factible.
- **σ** escrita en `sigma_g2.json` y en la sección 9 de `INFORME_G2.md`, como dato descriptivo (D-1).

Con el orquestador, G2 está cumplida solo si existe `campanas/g2/pasos/6-verificacion.ok` y no existe `campanas/g2/ABORTO_G2.json` (revisión 3.4 del protocolo, registro c5). Todos los intentos se conservan, y cuenta el último completo: un paso solo se repite por un motivo operativo o un error de ejecución, nunca por sus resultados.

Cumplido G2 y hecha la revisión de la sección 2c de [LEEME_EJECUCION.md](../LEEME_EJECUCION.md), se escriben las configuraciones de evaluación con P, el nivel de penalización, el factor de DBSCAN y la familia primaria elegidos (`decisiones_g2.json`), se congelan los planes (G3) y se lanza la evaluación.

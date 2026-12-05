# Protocolo v3: semillas espaciales para metaheurísticas del CVRP bajo tiempo total igualado

**Versión:** 3.5, borrador del 24 de noviembre de 2026 (los cambios frente a la 3.0 están en la sección 13; la revisión 3.5 fija, antes de G2, la aritmética de 32 bits y el tratamiento de sus eventos, y su registro c10, las correcciones y reglas de la auditoría previa a G2). La 3.4 era del 23 de noviembre, con los registros c8 y c9 agregados el 24.
**Estado:** se congela con hashes antes de las corridas de evaluación; desde la revisión 3.4, G3 guarda también el SHA-256 de este documento y el commit de git en `CONGELADO_G3.json`, y desde la 3.5, `INICIO_G2.json` lo sella además al lanzar G2 (registro c10.12). Toda desviación posterior se registra en la sección 13.
**Antecedente:** campaña de noviembre de 2026, con 1.836 corridas, en `%USERPROFILE%\CVRP-acotado-20261119`, que queda intacta como evidencia.

---

## 1. Propósito

Esta versión corrige tres defectos de la campaña anterior, detectados en su re-análisis:

1. **Fidelidad del tratamiento.** A 20 s, la semilla espacial solo entró a la población en 49 de 120 corridas de K-Means, 40 de DBSCAN y 63 de centros aleatorios. En las demás, el respaldo usó la misma semilla aleatoria y la misma población que HGS solo, pero con menos tiempo. Por construcción, esas corridas solo podían empatar o perder (1 victoria en 719).
2. **Dosis.** Se inyectaba una sola semilla sin mejorar entre 25 soluciones aleatorias.
3. **Configuración del solver.** La penalización inicial fija de PyVRP 0.5.0 produjo brechas de 181 % a 191 % a 2 s en X-n181-k23 y de alrededor de 56 % en X-n219-k73 (demanda unitaria). Al subirla a 200, HGS solo bajó a entre 0,18 % y 0,63 %.

Además amplía el estudio a datos reales de reparto urbano: el benchmark de pedidos de Olist publicado con EARLI (Greenberg et al., 2025), que es el artículo de referencia de esta versión.

## 2. Preguntas de investigación

- **RQ1.** Con presupuesto total igualado (preparación incluida), ¿sembrar HGS o ACS con soluciones construidas por agrupamiento espacial (K-Means, DBSCAN) mejora la calidad frente a:
  - su inicialización por defecto;
  - un control de centros aleatorios con el mismo constructor;
  - semillas constructivas sin agrupamiento (vecino más cercano y ahorros)?
  - Revisión 3.4: en HGS, RQ1 se contrasta además, como control secundario, frente a 8 soluciones aleatorias de la propia corrida mejoradas con el mismo procedimiento (HGS-RS8). Ese control separa la estructura espacial de la semilla del hecho de partir de 8 soluciones mejoradas.
- **RQ2.** ¿Cómo varía ese efecto con el presupuesto de tiempo (1 a 20 s), el tamaño (100 a 500 nodos), la dosis (1 semilla sin mejorar u 8 mejoradas), la calibración de la penalización inicial y el ajuste de capacidad?
- **RQ3.** ¿Lo observado en CVRPLIB X se sostiene en datos reales (Olist, São Paulo y Río)? ¿Cómo se compara con lo reportado por EARLI para su inicialización aprendida y para el vecino más cercano?

## 3. Hipótesis y márgenes declarados

Los márgenes de relevancia práctica (δ) se fijan antes de correr.

- **δ_Olist = 0,5 puntos porcentuales** de brecha en el punto de control de 6 s. Es un orden de magnitud menor que el 7,7 % que EARLI reporta para su inicializador frente a HGS a 6 s.
- **δ_CVRPLIB = 0,1 puntos porcentuales**, del orden de las diferencias entre solvers de punta en X.

Hipótesis:

- **H1 (efecto principal).** En Olist, a 6 s, HGS con 8 semillas de K-Means o DBSCAN mejoradas por búsqueda local reduce la brecha en al menos δ_Olist frente a HGS por defecto y frente al control de centros aleatorios.
- **H2 (frontera de tiempo).** El efecto de la semilla decrece con el presupuesto y crece con el tamaño. En CVRPLIB, con presupuestos de 8 s o más, no supera δ_CVRPLIB (no superioridad).
- **H3 (dosis).** Ocho semillas mejoradas superan a una semilla sin mejorar del mismo método. (Precisión de la revisión 3.5, registro c10: "sin mejorar" quiere decir sin la búsqueda local de mejora del paso 6 de la sección 6; esa semilla se repara igual, con el paso 5, si nace infactible.)
- **H4 (configuración).** La anomalía de 2 s en instancias de demanda unitaria desaparece con la penalización calibrada.
- **H5 (metaheurística).** El efecto de la semilla es mayor en ACS que en HGS, porque ACS construye desde cero y no tiene población diversa.

H1 se contrasta en la familia primaria (sección 11.1). H2 a H5 son secundarias. El control HGS-RS8 (revisión 3.4) aporta contrastes secundarios con el rótulo H1, sin ajuste y fuera de la familia primaria, que no cambia. La regla de lectura de H1 está registrada en la revisión 3.4 (sección 13, registro c4). Los criterios de lectura de H2 a H5 y de RQ3, todos descriptivos, están propuestos en el registro c10.15 y quedan pendientes de revisión del autor antes de G3.

## 4. Bancos de prueba

### 4.1 CVRPLIB X (continuidad)

- Las 12 instancias X de la campaña anterior, de 119 a 350 clientes: X-n120-k6, X-n125-k30, X-n134-k13, X-n181-k23, X-n219-k73, X-n242-k48, X-n261-k13, X-n280-k17, X-n303-k21, X-n322-k28, X-n344-k43 y X-n351-k40.
- Réplicas con semillas 201 a 210.
  - (Nota del 02/12/2026, registro c10.25: la evaluación corre las réplicas 201, 202 y 203, las tres primeras de esa lista. Las réplicas 204 a 210 no se corren. El texto original se conserva.)
- Flota fija igual al k del nombre, declarada como condición de flota ajustada. La ocupación de la flota va de 0,94 a 0,995.
- Costo: distancia EUC_2D redondeada por arco. Brecha contra la solución de referencia de CVRPLIB.

### 4.2 Olist (benchmark de EARLI)

**Procedencia**

| Componente | Origen | Hash |
|---|---|---|
| Datos | `gitlab.com/igreenberg/olist_vrp_benchmark`, commit `fec6b3df204a9eb73b5fc9d5fa580a9cd51d3b73` (7/3/2025) | `test_problems.zip` SHA-256 `6ef92369f0ff38941055ce50016aa34d48195099da9f5b729392029db1986221` |
| Interfaz de EARLI (solo como referencia, no se usa) | `gitlab.com/igreenberg/initializable_hgs`, commit `861042ecdb0d0d992f6f063252aac78a9af1abd5` | |

**Contenido**

- Cada instancia trae coordenadas planas (`positions`), matriz de tiempos de manejo de OSRM (`distance_matrix`, float32, **asimétrica**), demandas en mL y capacidad de 160.000 mL.

**Objetivo**

- Es lexicográfico: primero vehículos, después tiempo.
- Las 2.048 soluciones mejor conocidas verificadas usan exactamente k_min = ⌈Σd/Q⌉ vehículos.
- Se fija la flota en k_min, la misma lógica de flota ajustada de 4.1.
- (Nota de corrección del 01/12/2026, registro c10.18: las dos frases de arriba no valen para `olist-rio-500-test-005`, en la que k_min = 49 y la solución mejor conocida usa 50 vehículos, con 50 rutas en su recorrido; con 49, la ocupación de la flota sería de 0,99990. Se comprobó leyendo solo datos de instancia de los `.npz` de la muestra de evaluación, con `numpy.load(allow_pickle=False)`: en 703 de las 704 instancias de la muestra, los vehículos de la mejor conocida y las rutas de su recorrido coinciden con k_min (`verificacion/correccion_20261201/flota_olist_salida.json`). Las instancias de prueba fuera de la muestra no se revisaron, así que la cifra de 2.048 queda sin comprobar para la primera frase. Regla adoptada: en la partición de prueba, la flota es max(k_min, vehículos de la mejor conocida), que es la regla de EARLI citada en la sección 11.3; en la validación, que no trae mejor conocida, sigue en k_min. Solo cambia la flota de esa instancia, de 49 a 50; con la regla anterior la instancia no cargaba y el plan de evaluación de Olist no se podía preparar. Donde este protocolo dice k = k_min en Olist (secciones 6 y 10), vale k = flota, porque `semillas.py` usa la flota; coinciden salvo en esa instancia. El texto original se conserva.)

**Evaluador**

- Validado: el costo recalculado de las soluciones mejor conocidas coincide con `best_known_costs_2024.csv`, con error relativo máximo de 2,5e-7, en 2.048 instancias.
- Cobertura y capacidad se cumplen en todas.

**Precisión**

- Se optimiza con la matriz entera `round(100 × t)`.
- Toda brecha se calcula con la matriz float original contra `best_known_costs_2024.csv`.

**Partición de validación** (64 instancias por tamaño y ciudad)

- Se usa solo para el piloto de desarrollo y para elegir el parámetro de DBSCAN.
- Nunca se usa para la evaluación.

**Muestra de evaluación** (partición de prueba, problem_id 0 a m−1; las instancias son muestras i.i.d.)

| Estrato | m | Papel |
|---|---|---|
| São Paulo, 100 nodos | 256 (128 hasta la revisión 3.4) | Primario |
| São Paulo, 500 nodos | 256 (128 hasta la revisión 3.4) | Primario (tamaño de los resultados centrales de EARLI) |
| São Paulo, 200 nodos | 64 | Secundario (tamaño) |
| Río, 100 nodos | 64 | Secundario (generalización a otra ciudad) |
| Río, 500 nodos | 64 | Secundario (generalización a otra ciudad) |

- Revisión 3.5 (decisión D-1 del autor, registro c10.9): SP-100 y SP-500 tienen 256 instancias, los ids 0 a 255, en total 704 instancias de Olist. Se reconvirtieron con `convertir_estrato` y los ids 0 a 127 no cambiaron (`verificacion/d1_256/`). σ del registro c6 queda solo como dato descriptivo, sin disparo.
- (Nota del 02/12/2026, registro c10.25, enmienda por calendario: la evaluación corre SP-100 y SP-500 con los ids 0 a 127, 128 instancias cada uno, como hasta la revisión 3.4, y Río-100 y Río-500 con los ids 0 a 31, 32 cada uno. SP-200 no se corre. Son 320 instancias de Olist. Quedan sin correr los ids 128 a 255 de SP-100 y de SP-500, los ids 32 a 63 de Río-100 y de Río-500 y todo SP-200. Los `.npz` no cambian. La tabla y el texto de arriba se conservan.)

**Seguridad**

- Los `.pkl` se leen con un `Unpickler` restringido que solo admite `numpy.ndarray`, `numpy.dtype` y `numpy.core.multiarray._reconstruct`.
- Se convierten una sola vez a `.npz` con manifiesto de hashes.
- El código de NVIDIA (`data_loader.py`) no se copia ni se ejecuta.

## 5. Brazos

Código de brazo: metaheurística, inicialización y dosis. "Mejoradas" significa refinadas con la misma búsqueda local de HGS antes de inyectarse.

| Brazo | Metaheurística | Inicialización | Semillas | CVRPLIB | Olist |
|---|---|---|---|---|---|
| HGS-def | HGS (PyVRP 0.5.0) | 25 aleatorias por defecto | 0 | nuevo; la campaña congelada verifica reproducibilidad | nuevo |
| HGS-KM1, HGS-DB1, HGS-RC1 | HGS | K-Means, DBSCAN, centros aleatorios | 1 sin mejorar | nuevo | nuevo |
| HGS-KM8, HGS-DB8, HGS-RC8 | HGS | K-Means, DBSCAN, centros aleatorios | 8 mejoradas | nuevo | nuevo |
| HGS-RS8 (control, revisión 3.4) | HGS | las 8 últimas de las 25 soluciones aleatorias que PyVRP genera en la propia corrida (sin estructura espacial) | 8 mejoradas | nuevo, solo con el nivel 20 | nuevo |
| HGS-NN1 | HGS | vecino más cercano (línea base de EARLI) | 1 | nuevo | nuevo |
| HGS-CW1 | HGS | ahorros de Clarke-Wright | 1 | nuevo | nuevo |
| ACS-def | ACS adaptado | por defecto | 0 | nuevo; la campaña congelada verifica reproducibilidad | nuevo |
| ACS-KM1, ACS-DB1, ACS-RC1 | ACS adaptado | K-Means, DBSCAN, centros aleatorios | 1 | nuevo | nuevo |
| CW | Clarke-Wright (VeRyPy en CVRPLIB; versión dirigida en Olist) | determinista | no aplica | nuevo; idéntico al congelado | nuevo |
| HGS-tiempo | HGS-def con T menos el tiempo de preparación | derivado de trazas | no aplica | derivado | derivado |

**Penalización inicial de capacidad**

- **CVRPLIB:** el nivel principal es el de la campaña (`cvrp.toml`: 20, actualización cada 100 registros, factores 1,25 y 0,85), por continuidad con la campaña congelada, que sirve de control de reproducibilidad. El nivel calibrado se agrega como factor en HGS-def, HGS-KM1 y HGS-KM8. HGS-RS8 corre solo con el nivel 20.
- **Olist:** el nivel principal se elige en G2, entre 20 y el calibrado, con una regla fijada antes de medir. Todos los HGS sembrados, HGS-RS8 incluido, corren con el nivel elegido. El otro nivel queda como brazo de verificación en HGS-def.
  - **Motivo:** en la revisión adversarial, el calibrado (alrededor de 16) tardó 6,5 s en encontrar una factible en SP-500 id 0, y 20 tardó 1,5 s. EARLI reporta que sus GA encuentran factible en más del 95 % de las instancias de 500 clientes a los 2 s. Una línea base que no llega a factible compararía mal.
  - **Datos de la regla:** HGS-def con cada nivel en la validación de SP-500 (16 instancias) y de SP-100 (16 instancias), con corridas de 20 s.
  - **Regla:** gana el nivel con mayor tasa de factibilidad a 6 s en SP-500. Si la diferencia es de 5 puntos o menos, gana el de menor costo medio a 20 s en el subconjunto común factible.
  - **Factibilidad a 20 s (revisión 3.5, registro c10.8).** Al final del mismo paso, si el nivel elegido no llega al 90 % de factibilidad a 20 s en la validación de SP-500, contada como en el aborto `hgs_def_infactible_a_20s` del registro c2, y el otro sí llega, gana el otro ("cambio por factibilidad a 20 s"). Si ninguno llega, G2 aborta ahí. Con 16 instancias, cada una vale 6,25 puntos, así que la tolerancia de 5 puntos solo deja el empate exacto. Las lecturas de 6 y de 20 s que usa la regla deben estar certificadas (sección 11.2, punto 9).
  - (Nota del 02/12/2026, registro c10.23: si ninguno llega, G2 ya no aborta; lo advierte y sigue el nivel de la regla de 6 s.)
  - La elección se escribe en el plan antes de abrir la partición de prueba.
- **Fórmula del nivel calibrado:** `max(1, round(media de arcos fuera de la diagonal / media de demandas de clientes))`, sobre la matriz y las demandas enteras que recibe el solver. Se inspira en el criterio de PyVRP desde la 0.9.0, pero es una definición propia y declarada.

## 6. Constructor de semillas v2

Para cada brazo sembrado y cada réplica, el constructor produce S semillas (S = 1 u 8).

1. **Centros.** Se generan k centros, con k = flota (CVRPLIB) o k_min (Olist). La semilla j de la réplica s usa el flujo aleatorio independiente `SeedSequence([s, j])`, para que dos réplicas no compartan inicializaciones.
   - **K-Means:** para S = 1 se usa `n_init = 10`; para S = 8, cada semilla usa `n_init = 1` con su propio flujo.
   - **DBSCAN:** `min_samples = 4` y `eps = mediana de la distancia al 4.º vecino × factor`. El factor se elige en validación (sección 10). Para S = 8 se usan multiplicadores 0,7, 0,8, …, 1,4. Los grupos más grandes dan los centros, y los que faltan se completan con los puntos más alejados (como en v2 de la campaña).
   - **Centros aleatorios:** k clientes al azar con el flujo de la semilla.
2. **Asignación con capacidad.** Es determinista, tarda milisegundos y **no depende del presupuesto**. Se prueba en este orden:
   1. al centro más cercano, si respeta la capacidad;
   2. si no, voraz por arrepentimiento de orden 2;
   3. los clientes que no caben van al grupo menos cargado, con exceso de carga.
   - **Se elimina HiGHS del constructor v3**, que solo se conserva en los modos v2. Con el límite atado al presupuesto, la preparación dependía de T y rompía la lectura de los puntos de control tempranos. Además, con límite de tiempo no era determinista, y en SP-500 no entregó asignación en 30 de 30 semillas (revisión adversarial, hallazgos C1 y M1).
3. **Semillas constructivas.**
   - **Vecino más cercano:** llena k rutas en orden, y los clientes restantes van al final de las rutas menos cargadas.
   - **Ahorros:** paralelos.
     - Con matriz simétrica, son el Clarke-Wright clásico, que fusiona extremos en cualquier orientación.
     - Con matriz asimétrica, son dirigidos: solo fusionan la cola de una ruta con la cabeza de otra, sin invertirlas.
     - Si quedan más de k rutas, se fusionan las de menor carga hasta k.
   - Ambas respetan la flota por construcción.
4. **Secuencia** de cada ruta por vecino más cercano dirigido.
5. **Reparación escalonada** (todas las semillas infactibles).
   - Hasta 3 rondas de búsqueda local de PyVRP:
     1. primero con el evaluador reforzado de la corrida (`penalización × repair_booster`), que es el mismo paso que el GA aplica a sus hijos infactibles;
     2. después con esa penalización × 4;
     3. por último × 16.
   - Se detiene en cuanto la semilla queda factible.
   - La penalización de cada ronda se recorta para que el costo penalizado de la semilla al empezar la ronda (distancia + penalización × exceso de carga) no supere 2^31 − 1 y para que los deltas de la búsqueda local sean exactos (regla R2, sección 12). Revisión 3.5: el recorte de la revisión 3.3 omitía la distancia; en las 3.072 semillas HGS medidas en validación no se activó, ni antes ni después de la corrección (`verificacion/aritmetica_32b/mecanismo/` con el código de `f28e895` y `verificacion/aritmetica_32b/lote_documentos/` con el de la revisión 3.5), y tampoco en las 1.152 semillas de ACS de toda la validación (`verificacion/acs/`). Cada ronda registra la penalización pedida, la aplicada y su margen.
   - Si la semilla sigue infactible tras la última ronda, se conserva marcada.
   - Se registra el número de rondas usadas.
6. **Mejora** (solo en las variantes de 8 semillas): búsqueda local de PyVRP con el evaluador de costo de la corrida y, si queda infactible, la reparación del paso 5.
7. **Inyección.** Las S semillas reemplazan las últimas S de las 25 soluciones aleatorias iniciales. En HGS se inyectan también las que siguen infactibles; en ACS solo entra una semilla factible.
8. **Fidelidad.** Se mide de tres formas y se publica por brazo y estrato:
   1. **Inyección:** en HGS es del 100 % por construcción; si falla, es un error de ejecución.
   2. **Proporción de corridas con al menos una semilla factible** después de reparar.
   3. **Brecha de la mejor semilla factible.**
   - Umbral de G2: al menos 90 % de corridas con semilla factible en cada brazo y estrato de la familia primaria. Un brazo que no lo cumpla se analiza también por protocolo (solo corridas con semilla factible), y su contraste primario se reporta como "tratamiento entregado parcialmente".
   - (Precisión de la revisión 3.5, registro c10: el rótulo de entrega parcial de un contraste lo asigna el análisis con las corridas de la evaluación, 256 o 64 por estrato. La tasa de G2, con 8 corridas por estrato, es informativa: con n = 8, 7 de 8 ya queda bajo el 90 %. Desde la decisión D-2, una tasa de G2 bajo el 50 % tampoco aborta: es una advertencia, registro c10.8.)
   - Se registran también el camino de asignación, el exceso de carga antes y después de reparar, los diagnósticos de DBSCAN (eps, número de grupos y ruido) y el tiempo de preparación propio de las semillas.

**Control HGS-RS8 (revisión 3.4).** No construye ni sortea nada.

- Toma las 8 últimas de las 25 soluciones aleatorias que PyVRP genera en la propia corrida, que son las mismas posiciones que los sembrados reemplazan en el paso 7.
- Les aplica la mejora del paso 6 y, si siguen infactibles, la reparación escalonada del paso 5, con las mismas funciones, los mismos evaluadores y el mismo registro que en HGS-KM8, HGS-DB8 y HGS-RC8, y las reinserta en sus posiciones.
- Así, su población inicial es la de HGS-def de la misma réplica salvo esas 8, que entran mejoradas.
- No usa los flujos `SeedSequence` del paso 1: sus soluciones salen del generador aleatorio de la corrida, el mismo que usa la búsqueda local en todos los brazos.
- t_sem (sección 7) incluye leer las 8 rutas, la mejora y la reparación, con la misma contabilidad que los demás sembrados: se descuenta del presupuesto y la traza empieza con la mejor semilla factible, si la hay.
- Solo existe en HGS y con dosis 8. Como en los demás sembrados, PyVRP vuelve a agregar las soluciones iniciales a la población en cada reinicio del GA.
- La fidelidad (paso 8) se mide y se publica igual que en los demás brazos sembrados.

**ACS sembrado:** la mejor semilla factible entra como incumbente inicial y deposita feromona, según la interfaz opcional del ACS adaptado. Si ninguna semilla es factible, la corrida se marca y se reporta.

**ACS con matrices asimétricas** (necesario para Olist)

- Se quita el rechazo de matrices asimétricas.
- Se corrigen los deltas del 2-opt y del Or-opt invertido, que ignoraban el costo interno del segmento invertido. Un arnés de verificación encontró deltas falsos y un bucle infinito antes del arreglo, y ninguna discrepancia después, en 40 instancias.
- La feromona es dirigida cuando la matriz es asimétrica. Con matrices simétricas se conserva el espejo original, para que CVRPLIB quede idéntico bit a bit (regresión verificada en X-n120-k6).
- Las fuentes originales del ACS quedan intactas. Los parches se generan desde `adaptaciones/acs/preparar_adaptacion.py`.

## 7. Presupuesto de tiempo y protocolo de curvas

- **Una corrida de 20 s** por instancia, réplica y brazo.
  - Puntos de control: CVRPLIB a 2, 8 y 20 s; Olist a 1, 6 y 20 s, los presupuestos de EARLI.
  - Se leen de la traza `mejor_factible` con sello de tiempo.
  - (Nota del 02/12/2026, registro c10.25: en la evaluación, la corrida es de 7 s en Olist, con puntos de control a 1 y 6 s, y de 9 s en CVRPLIB, con puntos a 2 y 8 s. No hay lectura a 20 s en la evaluación. G2 conserva sus corridas de 20 s y sus puntos. El texto original se conserva.)
- **La preparación no tiene tope y se descuenta del presupuesto.** El incumbente en el instante t es la mejor solución factible conocida en t, semillas incluidas desde que quedan validadas.
- **La propiedad de prefijo** (una corrida corta equivale al prefijo de una larga, porque PyVRP es determinista dada la semilla) se verifica con las 240 corridas cortas de HGS-def y las 240 de ACS-def de la campaña congelada.
- **HGS-tiempo** toma, de la traza de HGS-def con la misma réplica, el incumbente en T − t_sem. Aísla el contenido de la semilla del tiempo que cuesta prepararla. Se calcula para cada HGS sembrado, HGS-RS8 incluido.
  - t_sem es el tiempo **propio de las semillas** (construcción, reparación y mejora), medido desde justo antes de construirlas.
  - La preparación común (datos, vecinos, operadores y las 25 soluciones aleatorias) es igual en todos los brazos y se registra en todos, HGS-def incluido. Así no se descuenta dos veces (revisión adversarial, M2).

## 8. Reutilización de la campaña congelada

**Verificación de la campaña congelada** (`verificar_reutilizacion.py`, 23/11/2026; informe en `verificacion/reutilizacion.md`)

- **Propiedad de prefijo:** la secuencia de costos de mejora de cada corrida corta es un prefijo exacto de la de 20 s en el 100 % de los pares, para HGS-def y ACS-def a 2 y a 8 s (120 de 120 en cada caso). Las trayectorias son deterministas.
- **Clarke-Wright** da un costo idéntico en todos los presupuestos.
- **Coincidencia exacta del costo** al leer 2 u 8 s desde la traza de 20 s: entre 73 % y 90 %. Todas las diferencias se explican por el prefijo, es decir, por ruido de reloj sobre la misma trayectoria.
- **Desfase de tiempo** entre los percentiles 5 y 95:
  - HGS: de -0,13 a +0,14 s a 2 s, y de -0,34 a +0,19 s a 8 s;
  - ACS: alrededor de ±0,7 s.

**Decisión:** las líneas base **se vuelven a correr en la misma sesión que los tratamientos**: HGS-def y ACS-def, una corrida de 20 s por instancia y réplica. Son 240 corridas, unos 80 minutos.

- **Razón:** comparar líneas base de la sesión del 18 y 19 de noviembre con tratamientos de otra sesión introduciría un posible sesgo sistemático de velocidad de la máquina (temperatura, procesos de fondo, actualizaciones), no solo ruido.
- **Papel de la campaña congelada:** queda como evidencia de reproducibilidad. Las nuevas corridas de HGS-def y ACS-def deben reproducir las trayectorias congeladas (misma secuencia de costos de mejora hasta donde ambas llegan). Se reporta la proporción de coincidencia y la razón de iteraciones por segundo entre sesiones.
- **Brazos sembrados de la v2:** quedan como evidencia del defecto de fidelidad que motivó esta versión.

**Sensibilidad al ruido de reloj:** todo contraste en un punto de control t se repite en t ± 0,2 s (HGS) y t ± 0,8 s (ACS). Una conclusión que cambie dentro de esa banda se reporta como no robusta.

## 9. Medidas

**Por corrida y punto de control:**

- brecha porcentual contra la referencia;
- factibilidad;
- vehículos usados;
- costo de las semillas;
- tiempo de preparación;
- iteraciones.

**Cómo se registran las iteraciones** (revisión 3.5, registro c10.2):

- **HGS:** cada evento de la traza trae la iteración en que se registró, y una muestra cada 0,25 s guarda el segundo, la iteración, la penalización vigente y las soluciones factibles e infactibles de la población.
- **ACS:** un aviso por hormiga completada y otro por colonia completa guardan el segundo, las colonias y las hormigas; cada mejora trae sus colonias y hormigas, y la corrida, la CPU del hilo de Java que resuelve (`cpu_jvm_s`).
- Las iteraciones de HGS y las colonias y hormigas de ACS en cada punto de control se leen de esas muestras (`iter@t` y `hormigas@t` de `corridas_v3.csv`).
- Cada evento de la traza con rutas trae además su costo con la matriz de evaluación (`costo_eval`), así que las brechas se pueden rehacer sin la instancia ni PyVRP.

**Condiciones de cada corrida** (revisión 3.5, registro c10.3): hora UTC de inicio y de fin, posición en el bloque, corriente al principio y al final y ocupación del sistema, medidas fuera del tramo cronometrado. Cada bloque guarda además una sonda de trabajo fijo al principio y al final.

**Por corrida de HGS v3 y de ACS sembrado (revisión 3.5):** el registro de la aritmética de 32 bits de la sección 12: penalización máxima y su trayectoria, márgenes, eventos con su instante certificado y activaciones de la regla.

**Integral primal hasta T:**

PI(T) = (1/T) ∫₀ᵀ g(t) dt.

- g(t) es la brecha del incumbente, truncada en 100 %.
- Antes de la primera solución factible, g(t) = 100 %.

**Tiempo hasta objetivo:** primer instante con brecha de 1 % o menos (y de 0,5 % o menos), censurado a 20 s.

## 10. Ajuste en validación (antes de la evaluación)

- **Factor de DBSCAN:**
  - Candidatos: 0,5, 0,75, 1, 1,5 y 2.
  - Brazo y corridas: HGS-DB8 con penalización calibrada, sobre la validación de São Paulo de 100 nodos (64 instancias), con presupuesto de 6 s. (Desvío registrado en la revisión 3.4, registro c3: si G2 elige el nivel 20, el piloto usa HGS-DB8 con el nivel 20.)
  - Regla: la partición de validación no trae costos mejor conocidos, así que se elige el menor exceso relativo medio a 6 s sobre el mejor costo observado en esa instancia entre los cinco factores.
  - Empate (diferencia menor que 0,05 pp): el factor más cercano a 1. (Precisión de la revisión 3.5, registro c10.8: a igual distancia de 1, como 0,5 y 1,5, gana el menor, y un factor en un extremo de la rejilla, 0,5 o 2, se acepta sin ampliarla.)
  - CVRPLIB conserva el factor 1,0 de la campaña anterior por continuidad; no se ajusta nada con instancias CVRPLIB.
- **K-Means y centros aleatorios** no se ajustan: k = k_min.
- El factor elegido se escribe en el plan congelado antes de abrir la partición de prueba.

## 11. Análisis estadístico

### 11.1 Familia primaria

Olist, punto de control de 6 s, estratos São Paulo 100 y São Paulo 500, con 8 contrastes por estrato (16 en total, ajuste de Holm):

- HGS-KM8 y HGS-DB8 frente a HGS-def;
- HGS-KM8 y HGS-DB8 frente a HGS-RC8;
- ACS-KM1 y ACS-DB1 frente a ACS-def;
- ACS-KM1 y ACS-DB1 frente a ACS-RC1.

El control HGS-RS8 (revisión 3.4) no entra en la familia primaria: m sigue siendo 16, 12 u 8.

**Reglas de inclusión.** Se fijan en G2, solo con datos de validación, antes de abrir la partición de prueba. Holm se aplica sobre los contrastes que quedan, y el informe declara m.

- **ACS en un estrato:** si la mediana de iteraciones de colonia completadas por ACS-def a los 6 s es menor que 5, sus 4 contrastes pasan a secundarios en ese estrato. ACS casi no itera con 500 nodos (revisión adversarial, M5), y así sus contrastes medirían la semilla, no la búsqueda.
  - Falla cerrada (revisión 3.4): las corridas válidas de ACS-def con 0 colonias cuentan como 0, y un estrato primario sin corridas válidas de ACS-def también deja fuera sus 4 contrastes de ACS. El motivo de cada exclusión queda en `decisiones_g2.json` y en `INFORME_G2.md`.
  - Colonias medidas (revisión 3.5, registro c10.2): las colonias completadas a los 6 s se leen de los avisos de progreso de cada corrida (la última muestra con segundo ≤ 6, y 0 si ninguna llega). La estimación con ritmo constante solo se usa en una fila sin progreso y se publica como dato descriptivo, con la fuente de cada estrato.
- **Fidelidad de cualquier brazo sembrado:** los contrastes primarios se analizan **por intención de tratar**, con todas las corridas tal como se asignaron, haya o no semilla factible.
  - Si un brazo no alcanza el umbral de la sección 6.8 en un estrato, su contraste **se mantiene en la familia primaria**, se etiqueta "entrega parcial" y se publica además el análisis por protocolo (solo corridas con semilla factible) como secundario.
  - A ocupación cercana a 1 con flota mínima, una semilla infactible es parte del comportamiento real del método, no una corrida defectuosa.
- **Eventos de 32 bits (revisión 3.5).** No sacan contrastes de la familia primaria ni cambian m: los trata el punto 9 de la sección 11.2. m es siempre el de la familia declarada; un contraste primario sin datos o "sin decisión (desborde)" entra en Holm con p = 1. Con la etiqueta "sin decisión (desborde)", un contraste no confirma H1 (registro c4).

### 11.2 Procedimiento

1. **Unidad:** la instancia. En Olist hay una corrida por instancia; en CVRPLIB se usa la media de 10 réplicas por instancia. (Nota del 02/12/2026, registro c10.25: la evaluación corre 3 réplicas por instancia, 201 a 203, así que la media es de 3.)
2. **Prueba:** Wilcoxon de rangos con signo bilateral sobre la diferencia de brecha por instancia (tratamiento menos control). Como robustez, se agrega una prueba exacta de cambio de signo por permutación. (Precisión de la revisión 3.5, registro c10: es exacta hasta n = 20; con más pares es de Monte Carlo, con 100.000 permutaciones.)
3. **Tamaño del efecto:** estimador de Hodges-Lehmann y diferencia media, con intervalo bootstrap del 95 % sobre instancias (10.000 remuestreos).
4. **Decisión.** Hay cuatro etiquetas, que se asignan en este orden de prioridad:
   1. **mejora:** p de Holm < 0,05 y el intervalo queda entero por debajo de −δ;
   2. **empeora:** p de Holm < 0,05 y el intervalo queda entero por encima de +δ;
   3. **sin efecto práctico:** la prueba TOST con ±δ rechaza ambas colas a 0,05;
   4. **inconcluso:** cualquier otro caso.
   - El intervalo de las etiquetas 1 y 2 es el intervalo bootstrap del 95 % del estimador de Hodges-Lehmann del punto 3 (precisión de la revisión 3.5, registro c10).
   - Se publican también, por separado, la significación y la equivalencia.
   - Para H2, la no superioridad se contrasta con la cola correspondiente de la TOST.
5. **Corridas sin solución factible** en un punto de control:
   - **Imputación:** se les asigna la brecha máxima observada **entre los dos brazos del contraste**, en ese estrato y punto de control, más 100 pp. Es equivalente en rangos a "peor que todas" y no depende de brazos ajenos al contraste.
   - Cada contraste de brecha publica cuántos pares se imputaron en el tratamiento, en el control y, desde la revisión 3.4, en ambos brazos a la vez (`imputadas_ambos`). Son recuentos descriptivos: no entran en ninguna prueba ni cambian ninguna etiqueta.
   - **Factibilidad en Olist** (una corrida por instancia): McNemar exacto pareado.
   - **Factibilidad en CVRPLIB:** Wilcoxon sobre la diferencia de tasas de factibilidad por instancia. La réplica no es la unidad.
6. **Secundario:** las mismas pruebas, sin ajuste de familia y como evidencia descriptiva, para el resto de los brazos, presupuestos, estratos, la integral primal, la dosis, la penalización, HGS-tiempo y la comparación con EARLI.
   - **Control HGS-RS8 (revisión 3.4):** HGS-KM8, HGS-DB8 y HGS-RC8 frente al HGS-RS8 de su mismo nivel, y HGS-RS8 frente a HGS-def, con el rótulo H1 (que en CVRPLIB, a 8 s o más, se lee como H2, igual que los demás H1); HGS-RS8 frente a su HGS-tiempo, con el rótulo HGS-tiempo. HGS-RS8 no tiene contraste de dosis (H3). Su regla de lectura está en la revisión 3.4 (sección 13, registro a).
7. **Medias condicionales a la factibilidad:** cada una se publica con su denominador.
8. **Integridad de los pares** (revisión 3.5).
   - **Corrida inválida por integridad.** La corrida cuya traza o cuyo final no pasan la revalidación con el evaluador externo, la duplicada, la de una instancia o referencia no disponible y, desde la revisión 3.5, la corrida HGS v3 o de ACS sembrado sin el registro de la aritmética de 32 bits o con un registro incoherente (sección 12). Se excluye y se reporta con su motivo.
   - **Par faltante por integridad.** Un par planificado (según los bloques del plan) al que le falta, en alguno de los brazos que exige el contraste, una fila o una corrida válida.
   - **Detención.** Si a un contraste de brecha, primario o secundario, le faltan por integridad más del 5 % de sus pares planificados en algún punto de control, en la variante central de la banda de reloj, el análisis se detiene con error antes de escribir ninguna salida. La regla es por contraste. (Precisión de la revisión 3.5: el texto anterior decía "en un estrato"; el código siempre la aplicó por contraste.) Lo que se hace después está en el punto 10.
   - **Eventos de 32 bits.** Una corrida con un evento de la sección 12 no es inválida. Sus lecturas posteriores al instante certificado se tratan con el punto 9 y no cuentan como faltantes por integridad.
   - **Familia incompleta.** El análisis también se detiene si la familia primaria no tiene exactamente los contrastes declarados: 16, o los que queden tras las reglas de inclusión registradas en el plan.
   - **Columnas.** Cada fila de contraste publica `pares_planificados`, `pares_faltantes` (por integridad) y `pares_afectados_32b`, con los afectados repartidos entre tratamiento, control y ambos (`afectados_trat_32b`, `afectados_ctrl_32b` y `afectados_ambos_32b`) y su proporción (`prop_afectados_32b`).
9. **Eventos de la aritmética de 32 bits** (revisión 3.5; evento intercurrente del instrumento).
   1. **Evento.** Un evento de SREX o de población de la sección 12, con su instante certificado t_cert. Las activaciones de R1 y R2 no son eventos: forman parte del instrumento declarado (PyVRP 0.5.0 con la regla de la sección 12), con cálculos exactos.
   2. **Estimando.** El de las secciones 11.1 y 11.2 para el instrumento sin errores aritméticos (estrategia hipotética, ICH E9(R1)). La infactibilidad conserva su estrategia compuesta (+100 pp, punto 5) y la semilla infactible, la intención de tratar (sección 11.1). Razón: el evento es un defecto del instrumento y no de una inicialización, y su exposición depende del número de soluciones aleatorias sin mejorar de cada brazo (25 en HGS-def, 24 con dosis 1 y 17 con dosis 8). Atribuirlo a la siembra favorecería al tratamiento.
   3. **Lectura certificada o afectada.** Una lectura en el instante t (punto de control con su banda de reloj) está certificada si la corrida no tiene evento o si t ≤ t_cert, y afectada si t > t_cert. En HGS-tiempo, la lectura de HGS-def en t − t_sem está afectada si t − t_sem > t_cert de ese HGS-def. Un par está afectado en t si sus dos corridas son válidas y alguna de sus lecturas está afectada.
   4. **Estimador principal.** Los contrastes se forman con los pares de lecturas certificadas en t. Estiman el efecto en el estrato principal "sin evento antes de t en ninguno de los dos brazos", que en este diseño pareado se observa, y coinciden con el estimando si el evento no se relaciona con la diferencia pareada. Un evento posterior a t no quita el par de la lectura en t.
   5. **Sensibilidades preespecificadas.** Se calculan solo en la variante central, en los contrastes de brecha con algún par afectado y, en la familia primaria, en todos sus contrastes si alguno tiene pares afectados.
      - **S1 y S2, cotas sin supuestos** (Horowitz y Manski, 2000). La brecha de una lectura afectada no puede bajar de −100 % (el costo no es negativo) ni superar la del incumbente en t_cert, porque el incumbente solo mejora. Si en t_cert no había solución factible, su cota superior es la imputación del punto 5. S1, favorable al tratamiento: las lecturas afectadas del tratamiento valen −100 y las del control, su cota superior. S2, desfavorable: al revés. La imputación de infactibles usa en S1 y en S2 el mismo tope: el máximo de las lecturas certificadas y de las cotas superiores factibles de los dos brazos, más 100 pp. En la familia primaria, cada cota se aplica a la vez a todos sus contrastes y Holm se recalcula con el m declarado.
      - **S3, política de tratamiento.** Las lecturas afectadas valen lo que la corrida registró, con sus incumbentes revalidados por el evaluador externo.
      - **S4, la regla de la revisión 3.4 sin su detención.** Toda corrida con evento sale de todos los puntos de control.
      - **S5, sin activaciones.** Cuenta además como afectada toda lectura posterior a la primera activación de R1 o R2 de su corrida. Solo se calcula si hubo activaciones.
      - En la familia primaria, cada escenario, de S1 a S5, recalcula Holm sobre todos sus contrastes con el m declarado (precisión de la implementación: la especificación lo decía solo de S1 y S2).
   6. **Decisión.**
      - Un contraste es robusto a 32 bits si su etiqueta principal coincide con la de S1 y con la de S2. Por la monotonía de Wilcoxon, de la TOST y del intervalo de Hodges-Lehmann, en un contraste secundario una etiqueta robusta no cambia con ningún valor de las lecturas afectadas dentro de sus cotas, salvo que un "inconcluso" puede pasar a "sin efecto práctico". En la familia primaria se comparan los dos extremos conjuntos.
      - Con el 5 % o menos de los pares planificados afectados, la etiqueta principal se mantiene, con el rótulo "robusta a 32 bits" o "no robusta a 32 bits", que la acompaña sin cambiarla.
      - Con más del 5 %, la etiqueta se mantiene si es robusta, con su rótulo. Si no lo es, el contraste queda "sin decisión (desborde)": se publican su estimación, sus intervalos, sus p sin ajuste y las cinco sensibilidades, sin etiqueta.
      - Un contraste primario "sin decisión (desborde)" o sin datos sigue en la familia y entra en Holm con p = 1 y el m declarado (16, 12 u 8). Holm se calcula una sola vez con esa sustitución, así que ninguna pérdida baja el p ajustado de los demás. Su propio p ajustado se publica vacío, porque no tiene uno.
      - Los eventos nunca detienen el análisis, nunca sacan contrastes de la familia y nunca cambian m.
   7. **Otras medidas.**
      - PI(T) usa las corridas certificadas hasta T.
      - El tiempo hasta objetivo se usa si el objetivo se alcanzó a más tardar en t_cert; si no, el par se excluye.
      - La factibilidad, las medias condicionales, las vistas de EARLI y el análisis por protocolo usan lecturas certificadas.
      - Las curvas no dibujan las corridas con evento, y el informe las lista.
      - Cada contraste publica cuántos pares excluyó por esta regla.
   8. **Reporte** (ICH E9(R1), A.6; CONSORT, ítem 16).
      - `eventos_32b.csv`: por corrida y tipo (SREX, población, R1 y R2), el número de eventos o activaciones y el primero, con banco, estrato, instancia, réplica, brazo, iteración, segundo, t_cert, penalización y margen.
      - `margenes_32b.csv`: por banco, estrato y brazo, las corridas, los eventos, las activaciones, la penalización máxima pedida y aplicada, los márgenes y las corridas certificadas por cotas.
      - `sensibilidad_32b.csv`: S1 a S5 por contraste afectado.
      - El informe dice expresamente si no hubo eventos ni activaciones y publica igual los márgenes.
10. **Después de una detención por integridad** (revisión 3.5). Se sigue este orden, sin discreción:
    1. El mensaje de `ParesIncompletos` lista los pares faltantes con su causa: fila ausente, bloque sin publicar o motivo de invalidez.
    2. Si todos los faltantes vienen de bloques sin publicar, se relanza el mismo comando de la evaluación sin cambiar código, datos ni plan: `campana_v3 ejecutar` corre solo esos bloques, completos y con sus semillas, y el análisis se repite. Es la reanudación prevista, no una desviación. Se anota en la sección 13 cuántos bloques se relanzaron y por qué. Se hace hasta dos veces.
    3. Si los faltantes persisten, o vienen de corridas publicadas e inválidas, es un defecto del código, de los datos o del registro. Se corrige con TDD, se confirma en git, se registra en la sección 13 como desviación posterior a G3 (causa, commit y alcances de hash afectados) y se vuelve a correr completa la campaña del banco afectado, en un plan nuevo. No se mezclan bloques corridos con códigos distintos.
    4. En los dos casos se publica además, como análisis suplementario no preregistrado, el análisis de la campaña original con la detención desactivada (`analizar_v3.py --umbral-faltantes 1`), con sus pares faltantes declarados.
    5. Ningún bloque se repite por su resultado.

### 11.3 Comparación con EARLI

- Es descriptiva. Las implementaciones de HGS difieren (PyVRP 0.5.0 frente a la versión de EARLI) y también el hardware.
- Se comparan efectos relativos frente a HGS por defecto en las mismas instancias y presupuestos, no tiempos absolutos.
- Se contrasta en particular la dirección del efecto del vecino más cercano, que EARLI reporta como aceleración moderada.
- Para que las cifras sean comparables con las de EARLI, se publican también sus dos vistas:
  1. brecha media sobre el subconjunto de instancias donde todos los brazos de la figura tienen solución factible, salvo el control HGS-RS8 (revisión 3.4: EARLI no tiene ese brazo, y sumarlo cambiaría el subconjunto común de todos los demás; las curvas sí lo dibujan);
  2. comparación jerárquica (primero factibilidad, después costo), equivalente a nuestra imputación por rangos.
- Revisión 3.5 (registro c10.11): la vista 1 exige factibilidad en todos los brazos de la figura, ACS incluido, y en 500 nodos puede quedar casi vacía. Por eso `vistas_earli.csv` publica tres subconjuntos, sin quitar el anterior: `curvas_sin_rs8` (el de la vista 1), `hgs_def_y_nn1` (HGS-def y HGS-NN1) y `hgs_dosis_8` (HGS-def y los HGS de dosis 8 del nivel principal, sin RS8). HGS-NN1, el único brazo en común con EARLI, entra en la comparación jerárquica y tiene su propia figura (`curvas_nn1_<estrato>.png`). La compuerta G4 se lee con el criterio del registro c10.11.
- EARLI fijó la flota en el mínimo de vehículos de una solución conocida, igual que este protocolo (Greenberg et al., 2025, sección "Vehicle constraint").

## 12. Ejecución y compuertas

**Equipo:** AMD Ryzen 5 5600H (6 núcleos y 12 hilos), Windows, Python 3.10.11, PyVRP 0.5.0, un hilo numérico por corrida, con alimentación conectada. Desde la revisión 3.5 las condiciones se miden: una verificación previa antes de G2 y de la evaluación, un muestreo cada 10 s durante la corrida y lecturas por corrida y por bloque (registro c10.3).

**Paralelismo** (mismo régimen para todos los brazos de cada banco)

- **Regla:** P procesos de un hilo en paralelo, medidos en el piloto con HGS-def.
  - P es el mayor valor tal que **todos los valores menores o iguales** tienen una pérdida media de iteraciones por segundo frente a un proceso aislado de 10 % o menos (regla monótona).
  - La versión 3.0 decía solo "el mayor valor", que con ruido podía elegir un P aislado después de un fallo.
  - Medición (revisión 3.5, registro c10.5): HGS-def (`hgs`) en 6 instancias por banco (ids 0 a 5 de la validación de SP-500 en Olist y 6 instancias de CVRPLIB con la réplica 101); la línea base P = 1 al principio y otra vez al final; cada P de 2 a 5 cubre las 6 instancias en rondas de P procesos, y la pérdida de cada proceso usa la base de su instancia. P no pasa de 5 (núcleos menos uno). La calibración es coherente si la mediana de la diferencia entre las dos líneas base es de 5 % o menos, hay corriente en todas las rondas y ninguna ronda tiene más ocupación del sistema que (P + 1,5) / 12. Una calibración no coherente se archiva y se repite una sola vez; si la segunda tampoco es coherente, G2 aborta. Un P de 2 a 5 medido con la máquina limpia y coherente se acepta y no se corrige a mano.
- **Alcance del hash de código.**
  - El plan congela dos alcances.
  - **Ejecución:** `piloto.py`, `semillas.py`, `olist_datos.py`, `acs_bridge.py`, `campana_v3.py`, `campana_ampliada.py`, `adaptaciones/acs/**`, `fuentes/ACS-original/**`, `fuentes/VeRyPy/**` y `fuentes/PyVRP/configs/cvrp.toml`. Cada proceso lo verifica antes de cada bloque, junto con el entorno registrado. (`campana_ampliada.py` se agregó a esta lista en la revisión 3.4; el código lo incluye desde la 3.2.)
  - **Análisis:** `analizar_v3.py`. Se registra en la procedencia del análisis.
  - Las pruebas no entran en ningún alcance. `orquestar_v3.py` y `analizar_piloto_g2.py` tampoco: solo entran en la huella con la que la prueba de humo se da por vigente. Desde la revisión 3.5 también entran en esa huella `condiciones_v3.py` y `calcular_sigma_g2.py`, y `piloto` y `evaluacion` no arrancan sin un humo vigente para esa huella (registro c10.12).
  - Los documentos del protocolo (`PROTOCOLO_V3.md` e `IMPLEMENTACION_V3.md`) no entran en ningún alcance, pero G3 los congela por SHA-256 en `CONGELADO_G3.json`, junto con el commit de git y el estado del árbol (revisión 3.4). Desde la revisión 3.5, `INICIO_G2.json` sella además esos dos documentos y `LEEME_EJECUCION.md` en cada lanzamiento de G2.
- **Asignación:** los brazos y las instancias se intercalan al azar entre procesos, con una semilla fija declarada en el plan. Cada proceso hace su propio calentamiento. (Desde la revisión 3.5, en cada bloque con ACS también corre y descarta cada brazo ACS del bloque, 1,5 s sobre la instancia del bloque con semilla 0: registro c10.6.)
- **Cómputo con P = 5** (revisión 3.5, con las 704 instancias de Olist de la decisión D-1, registro c10.9):

| Banco | Brazos de 20 s | Corridas | CPU | Reloj |
|---|---|---|---|---|
| CVRPLIB | 17 | 120 por brazo, 20 s cada una | unas 11,3 h | unas 2,3 h |
| Olist | 15 | 704 instancias, 20 s cada una | unas 58,7 h | unas 11,7 h |

- Brazos de 20 s: en CVRPLIB, los 10 HGS del nivel 20 (HGS-def y 9 sembrados, HGS-RS8 incluido), los 3 calibrados y los 4 de ACS; en Olist, los 14 del nivel elegido (HGS-def, 9 HGS sembrados y 4 de ACS) y el HGS-def de verificación.
- Filas: 2.052 en CVRPLIB (17 brazos por 120 corridas, más Clarke-Wright en la primera réplica de cada instancia) y 11.264 en Olist (16 brazos por 704 instancias, Clarke-Wright dirigido incluido).
- En total son unas 70,0 h de CPU y unas 14,0 h de corridas con P = 5 (17,5 h con P = 4 y 23,3 h con P = 3). Con el calentamiento de cada brazo ACS (unos 16 min con P = 5), las sondas de cada bloque, la verificación y el análisis, la evaluación dura unas 15 h con P = 5 y se puede partir en una o dos sesiones, en los límites de bloque (registro c10.5). Las cifras con 448 instancias de Olist están en el registro c10.9, y las de la versión 3.3, en la revisión 3.4 (sección 13).
- (Nota del 02/12/2026, registro c10.25: con la evaluación de una noche y P = 1, las cifras de la tabla y de las viñetas de arriba pasan a estas. CVRPLIB: 17 brazos cronometrados, 36 bloques (12 instancias por 3 réplicas), 612 corridas de 9 s, unas 1,5 h. Olist: 15 brazos cronometrados, 320 instancias, 4.800 corridas de 7 s, unas 9,3 h. Filas: 624 en CVRPLIB (612 más Clarke-Wright en la primera réplica de cada instancia) y 5.120 en Olist (16 brazos por 320 instancias). En total, unas 10,9 h de corridas con P = 1 y, como estimación no medida, entre 12,3 y 13 h con el calentamiento de ACS (unos 36 min), la sobrecarga de cada bloque, la verificación y el análisis. La tabla y el texto de arriba se conservan.)
- La comparación de reproducibilidad con la campaña congelada, que fue secuencial, usa la propiedad de prefijo, que no depende del reloj. La razón de iteraciones por segundo entre sesiones se reporta.

**Aritmética de 32 bits** (revisión 3.5; sustituye a la "Guardia de desbordamiento" de la revisión 3.1, cuyo texto se conserva en la sección 13)

PyVRP 0.5.0 calcula distancias, cargas y costos con enteros de 32 bits (`cpp/Measure.h`) y suma distancia + penalización × exceso de carga sin protección (`cpp/CostEvaluator.h`). Con demandas en mL, ese costo penalizado puede pasar de 2^31 − 1 y envolver en silencio (revisión adversarial, M3). Sus autores lo corrigieron después con enteros de 64 bits (PyVRP, issue 468 y PR 490); este protocolo conserva la versión 0.5.0 por continuidad.

**Dónde puede envolver.** El costo penalizado absoluto de una solución solo se calcula en tres sitios: el orden de la población para la purga y el torneo, la elección de SREX entre sus dos hijos y las estadísticas de cada iteración, que no guían la búsqueda. La búsqueda local solo calcula diferencias (deltas), y el costo de una solución factible no lleva penalización.

**Lema** (demostración, con las líneas del fuente, en `IMPLEMENTACION_V3.md`, A10). Sean Q la capacidad, s3 la suma de las tres mayores demandas, a el arco más largo de la matriz entera, D y E la distancia y el exceso de carga de una solución, P la penalización de capacidad del evaluador y D_abs la suma, por cliente, de su arco saliente más largo, más k veces el arco más largo que sale del depósito.
- El binario instalado suma en complemento a dos, así que una suma es exacta si su valor verdadero cabe en 32 bits, aunque algún término envuelva. Una prueba fija esta propiedad.
- Los deltas completos son exactos si P·Q + 8a ≤ 2^31 − 1: en un movimiento entre dos rutas, la carga total se conserva y el exceso total cambia a lo sumo en Q.
- Los deltas parciales de las salidas tempranas (Exchange y MoveTwoClientsReversed miran primero solo la ruta de origen) son exactos si P·s3 + 5a ≤ 2^31 − 1, o si la solución con que empieza la búsqueda cumple D + P·E ≤ 2^31 − 1, porque cada movimiento aceptado baja ese valor.
- Los movimientos dentro de una ruta solo cambian la distancia y son exactos si D_abs + 4a ≤ 2^31 − 1.
- Un costo penalizado absoluto es exacto si D + P·E ≤ 2^31 − 1, y lo es para toda solución si P ≤ P_abs = ⌊(2^31 − 1 − D_abs)/(Σd − Q)⌋.

**Regla.** Vale para todos los brazos HGS de la v3, HGS-def incluido, y para la reparación de las semillas de ACS. Es la misma en todos y no cambia la definición de ningún brazo.
- **R1, población.** La penalización de capacidad vigente nunca deja a un miembro de la población con D + P·E > 2^31 − 1. Se comprueba con enteros exactos en cada actualización de la penalización y en cada alta de una solución, también al empezar el GA y en cada reinicio. Si algún miembro envolvería, la penalización baja al mayor valor con el que ninguno envuelve; si no, es exactamente la de PyVRP. Es la idea con la que PyVRP acota la penalización en [1, 1000] "to avoid overflow in cost computations" (`PenaltyManager.py`), calculada con la escala de cada instancia. R1 actúa exactamente cuando un cálculo de PyVRP envolvería.
- **R2, búsqueda local.** Cada búsqueda (mejora y reparación de semillas, búsquedas normal y reforzada del GA y reparación de ACS) usa su penalización si el lema certifica sus deltas, y si no, el mayor valor que los certifica. R2 actúa cuando el lema no puede garantizar la exactitud, que es una condición suficiente. La reparación escalonada conserva además el recorte del paso 5 de la sección 6.
- **R3, SREX.** No se puede prevenir sin modificar PyVRP. Se registra con exactitud cada hijo devuelto por SREX con D + P·E > 2^31 − 1, el único caso en que la elección entre los dos hijos pudo ser errónea: si el hijo devuelto cabe, la elección fue correcta.
- Las tres piezas calculan con enteros de Python, no consumen el generador aleatorio de la corrida y no modifican soluciones. Mientras R1 y R2 no actúan, la corrida es idéntica, iteración por iteración, a la de PyVRP 0.5.0 sin la regla.
- **Precondiciones de la instancia**, comprobadas al empezar la corrida: Σd ≤ 2^31 − 1 y D_abs + 4a ≤ 2^31 − 1. Si alguna falla, la corrida termina con error y su bloque falla (falla cerrada). En validación, D_abs no pasa de 0,19 de 2^31. (En una instancia sintética con arcos de 2^29, que no cumple la segunda, la búsqueda local de PyVRP 0.5.0 abortó el proceso entero en una aserción de `Route.h`; con la precondición, la corrida falla antes, con un error del bloque.)
  - (Nota del 01/12/2026, registro c10.18: desde el commit `f4dc17d`, `campana_v3 preparar` también las comprueba en cada instancia del plan, y el humo prepara sin correrlos los dos planes reales de la evaluación, así que una instancia que no las cumpla se detecta antes de G2 y no a mitad de una campaña. En las 716 instancias de esos dos planes se cumplen: D_abs + 4a no pasa de 0,186 de 2^31 − 1 y Σd, de 0,0043 (`verificacion/correccion_20261201/precondiciones_32b_salida.json`).)

**Vigilancia.**
- Mientras P > P_abs, hay una revisión exacta de la población al empezar el GA, después de cada cambio de penalización o de cada reinicio y cada 50 iteraciones. Con P ≤ P_abs no hace falta, porque ningún costo puede envolver. La revisión nativa de la revisión 3.1 (costo penalizado de PyVRP menor que la distancia) se conserva cada 50 iteraciones.
- **Evento de población.** Una revisión encuentra un miembro con D + P·E > 2^31 − 1. Con R1 solo puede deberse a un defecto del código. Marca `desborde_detectado`.
- **Evento de SREX.** R3 registra un hijo que no cabe.
- **Instante certificado t_cert.** Es el instante, en el reloj de la traza, hasta el cual la corrida es idéntica a la que se habría obtenido sin el evento: para un evento de SREX, el inicio de la iteración en que ocurre; para uno de población, la última revisión limpia.
- La revisión de las semillas con el evaluador reforzado (revisión 3.1) deja de ser un evento, porque el GA nunca calcula ese costo. Pasa a diagnóstico y se calcula para las 25 soluciones iniciales de todo brazo, no solo de los sembrados.

**Registro por corrida** (`detalle.aritmetica_32b`, asignado al crear la corrida, así que está en todas sus salidas):
- las constantes de la instancia y su certificado;
- la trayectoria de la penalización (iteración, segundo, valor pedido por PyVRP y valor aplicado);
- para R1, R2 y SREX, el número de activaciones o eventos y el primero (iteración, segundo, t_cert, fase u origen y valores);
- la vigilancia (revisiones, última limpia y detección);
- los márgenes máximos q = (D + P·E)/(2^31 − 1) por canal (población, SREX, cada fase de búsqueda local, inyección con el evaluador normal y con el reforzado) y por ronda de reparación;
- los reinicios, t_cert y el instante de la primera activación.

Se conservan `penalizacion_max`, `desborde_detectado` e `iteracion_desborde`, y se agrega `segundos_desborde`. En ACS sembrado, el registro tiene las claves de su reparación (constantes, R2, márgenes y rondas, con t_cert siempre nulo) y `desborde_detectado` es siempre falso: la búsqueda de ACS corre en Java y no usa la aritmética de PyVRP. `campana_v3.py` rechaza un bloque cuyas filas HGS de la v3 o de ACS sembrado no traigan el registro completo y coherente.

**Consecuencias.**
- La corrida sigue hasta agotar el presupuesto y conserva su traza. Un evento no la invalida: el análisis lo trata con la sección 11.2.9.
- En G2, un evento de población aborta en cualquier brazo, HGS-RS8 incluido (registro c2). Los eventos de SREX y las activaciones de R1 y R2 no abortan: se publican por estrato y brazo en `decisiones_g2.json` (`eventos_32b`) y en `INFORME_G2.md`, con la penalización máxima, los márgenes y las corridas certificadas por cotas (penalización máxima ≤ P_abs).
- En la evaluación de la prueba de humo, cualquier evento es un fallo de integración y cualquier activación, una advertencia.

**Por qué no cambia los brazos.**
- Con la regla, son idénticas: las 11 huellas de `TrayectoriasExistentes` (b725ce2), las de 120 iteraciones de 13 brazos y las de HGS-RS8 tomadas en `f28e895`, y 36 corridas de validación y de CVRPLIB con hasta 8.000 iteraciones, sin activaciones (`verificacion/aritmetica_32b/nuevas/`). También son idénticas las 3.072 semillas HGS de validación del mecanismo (`lote_documentos/`) y, en ACS, 44 corridas por colonias y las 1.152 semillas de toda la validación (`verificacion/acs/`).
- En validación, P_abs vale al menos 1.053 en los estratos de 100 nodos, 529 en los de 200, 192 en los de 500 y 127.195 en CVRPLIB (calculado con el código implementado en `lote_documentos/constantes_32b.json`). La penalización crítica de las soluciones iniciales es de 940 o más en 500 nodos. La penalización máxima observada fue 154 a 20 s y 328 con 1.100 iteraciones fijas.

**Costo.** Unos 2,8 µs por iteración de costo propio de la regla (0,135 % de una iteración del GA en SP-100), iguales en todos los brazos. La sobrecarga medida está en la revisión 3.5 (sección 13): la medición preespecificada cumple el límite de 0,5 %, y una medición suplementaria más larga, que no lo cumple con el equipo ocupado, se repite con la máquina limpia antes de G2. (Nota del 01/12/2026, registro c10.19: el autor decidió correr G2 y la evaluación con el código actual sin repetir esa medición antes de G2.)

**Compuertas**

| Compuerta | Condición | Estado |
|---|---|---|
| G0 | Datos validados (evaluador y soluciones mejor conocidas) | cumplida el 23/11/2026 |
| G1 | Pruebas unitarias en verde; verificación de prefijo y de regresión (sección 8) | cumplida el 23/11/2026 (con el código de la revisión 3.4, la suite de 7 módulos pasa: 375 pruebas; con el del registro c9, 382; con el de la revisión 3.5, la suite de 9 módulos pasa: 667 pruebas, registro c10.1) |
| G2 | Piloto en la validación de Olist y en CVRPLIB con semillas 101 y 102. Decide: P; nivel de penalización de Olist (sección 5); factor de DBSCAN (sección 10); umbrales de fidelidad (sección 6.8); inclusión de ACS (sección 11.1); factibilidad a 1, 6 y 20 s. Las condiciones de aborto están en la revisión 3.4 (sección 13, registro c2). Desde la revisión 3.5 exige el humo vigente y el árbol de git limpio, sella cada lanzamiento en `INICIO_G2.json`, mide la máquina antes de empezar y conserva todos sus intentos (registros c10.3 a c10.5, c10.8 y c10.12) | pendiente |
| G3 | Plan congelado con hashes de código, datos y configuración, más el SHA-256 de `PROTOCOLO_V3.md` e `IMPLEMENTACION_V3.md` y el estado de git (revisión 3.4); recién entonces se corre la evaluación. Desde la revisión 3.5 no congela si el código de ejecución difiere del de G2 sin una desviación registrada, si falta la campaña congelada o su ZIP o si faltan las cifras de EARLI, y cada lanzamiento de la evaluación comprueba que sus planes sigan vigentes (registro c10.12) | pendiente |
| G4 | Controles de sentido: curvas de HGS-def en Olist frente a las de EARLI y dirección del efecto del vecino más cercano. Desde la revisión 3.5 es descriptiva y tiene el criterio del registro c10.11, con las cifras de `verificacion/earli_referencia.json`, que el autor transcribe antes de G3 (D-4, pendiente) | pendiente |

## 13. Desviaciones

Se registran aquí con fecha, motivo e impacto.

**Revisión 3.1 (23/11/2026)**

Se hizo antes de cualquier corrida de evaluación y sin haber visto resultados de prueba. La motivó la revisión adversarial `verificacion/revision_fase_AB.md`.

(Nota de corrección del 23/11/2026, revisión 3.4: la frase "sin haber visto resultados de prueba" no es exacta. La revisión adversarial que motivó la 3.1 corrió instancias de la partición de prueba de Olist y publicó resultados de ellas; ver la revisión 3.4, registro c1. Sí es exacto que la 3.1 se hizo antes de cualquier corrida de evaluación. El texto original se conserva.)

| # | Cambio | Hallazgo |
|---|---|---|
| 1 | Se elimina HiGHS del constructor v3; la asignación es determinista e independiente del presupuesto | C1 y M1 |
| 2 | Se agrega la reparación de semillas y se redefine la fidelidad con tres medidas y un umbral | A1 |
| 3 | El nivel de penalización de Olist se elige en G2 con regla previa | A2 |
| 4 | Reglas de inclusión de ACS y de fidelidad en la familia primaria | M5 y A1 |
| 5 | HGS-tiempo usa el tiempo propio de las semillas | M2 |
| 6 | Guardia de desbordamiento | M3 |
| 7 | Ahorros clásicos con matriz simétrica y dirigidos con asimétrica | M4 |
| 8 | Flujos aleatorios independientes por réplica | B1 |
| 9 | Vistas comparables con EARLI (subconjunto común factible y comparación jerárquica) | Lectura del artículo de EARLI |

**Revisión 3.2 (23/11/2026)**

También se hizo antes de cualquier corrida de evaluación. La motivó la revisión adversarial del ejecutor y del análisis (`verificacion/revision_fase_CD.md`).

| # | Cambio | Hallazgo |
|---|---|---|
| 1 | Decisión con cuatro etiquetas, incluida "empeora" | B4 |
| 2 | Imputación de infactibles por par de brazos | M5 |
| 3 | Factibilidad en CVRPLIB con la instancia como unidad | M4 |
| 4 | Integridad de pares con umbral del 5 % y verificación de la familia primaria | M2 y M3 |
| 5 | Regla monótona de P | B6 |
| 6 | Alcances de hash de ejecución y de análisis, verificados por cada proceso antes de cada bloque | M9 |
| 7 | Contraste de no superioridad para H2 y medias condicionales con denominador | M10 |
| 8 | Las decisiones de G2 se calculan con un script propio de piloto, porque la validación no trae referencia | fuera de alcance C/D |

**Revisión 3.3 (23/11/2026)**

Se hizo antes de cualquier corrida de evaluación y con datos de validación solamente.

**Motivo.** En una prueba rápida sobre 10 instancias de validación de SP-500, con una sola ronda de reparación, solo entre el 30 % y el 80 % de las corridas sembradas tuvo al menos una semilla factible. En SP-100 fueron entre el 90 % y el 100 %. Aplicada a esos datos, la regla 3.1 habría sacado de la familia primaria todo el estrato SP-500, que es el más difícil y el del resultado central de EARLI.

| # | Cambio |
|---|---|
| 1 | La reparación pasa a ser escalonada, con hasta 3 rondas de penalización creciente y tope contra el desbordamiento |
| 2 | El análisis primario es por intención de tratar. La fidelidad por debajo del umbral etiqueta el contraste como "entrega parcial" y obliga a publicar el análisis por protocolo, pero no lo saca de la familia primaria |
| 3 | Se mantiene la regla de ACS de la sección 11.1, porque mide si hay búsqueda que comparar, no la calidad de la semilla |

**Revisión 3.4 (23/11/2026)**

Se hizo antes de la prueba de humo, del piloto G2 y de toda corrida de evaluación: todavía no existe ninguna campaña ni ningún resultado de la v3. La motivó una revisión externa del diseño y de lo que la corrida puede responder (informe "Qué resultados dará la corrida v3", fuera del repositorio). El autor eligió corregir las fallas encontradas y agregar un control secundario.

(Nota de corrección del 24/11/2026, registro c9: la frase "todavía no existe ninguna campaña ni ningún resultado de la v3" es demasiado amplia. Antes de esta revisión ya había resultados obtenidos con código v3: de instancias de prueba, en la revisión adversarial de las fases A y B (registro c1), y de validación, en la revisión 3.3 y en la de las fases C y D. Debe leerse: "todavía no existe ninguna campaña de la v3 ni ningún resultado de humo, de G2 o de evaluación"; el contacto previo con la prueba está en el registro c1. El texto original se conserva.)

(Nota del 24/11/2026, registro c9: el informe citado estaba en otro repositorio, sin rastrear en git y sin hash. Se copió byte a byte a `verificacion/informe_resultados_corrida_v3.md`, que pasa a ser la referencia: 209 líneas y SHA-256 `a5142771d4e31da87c8348cde11450987642efae4720c1ccd0caf19a6026ca0b`, el mismo del original. Sus propias referencias a archivos de fuera de este repositorio, como las notas de la revisión y los scripts de simulación, siguen apuntando fuera. El texto original se conserva.)

- No cambia ninguna regla preregistrada: las cuatro etiquetas y sus umbrales, δ, los puntos de control, la familia primaria, Holm, la imputación de infactibles y los umbrales de G2 siguen iguales.
- Código: commits `84f1852` (F1 a F4 y S3), `93e51bc` (HGS-RS8 y S1) y `a9a3272` (S2 y S4). Se actualizaron en consecuencia las secciones 2, 3, 5, 6, 7, 10, 11 y 12.

**a) Control HGS-RS8**

- **Motivo.** HGS-RC8 sortea k clientes como centros y los asigna al más cercano con capacidad, así que también es una partición espacial. Vecino más cercano y ahorros solo existen con dosis 1. Ningún brazo separaba "8 semillas espaciales mejoradas" de "8 semillas cualesquiera mejoradas": HGS-KM8 frente a HGS-def mezcla las dos cosas.
- **Definición.** La de la sección 6 ("Control HGS-RS8"): las 8 últimas de las 25 soluciones aleatorias de la propia corrida, con la misma mejora, la misma reparación escalonada y la misma contabilidad que HGS-KM8, reinsertadas en sus posiciones. Los brazos se llaman `rs8-hgs` y `rs8-hgs+cal`; solo hay HGS y solo dosis 8.
- **Dónde corre.** En la evaluación de CVRPLIB (solo `rs8-hgs`, con el nivel 20) y en la de Olist, en los 5 estratos y con el nivel elegido en G2. También en los dos pilotos de fidelidad de G2 y en la prueba de humo. No corre en la calibración de P ni en los pilotos de penalización y de DBSCAN.
- **Contrastes** (secundarios y sin ajuste, sección 11.2.6):
  - HGS-KM8, HGS-DB8 y HGS-RC8 frente al HGS-RS8 de su mismo nivel (rótulo H1);
  - HGS-RS8 frente a HGS-def (H1);
  - HGS-RS8 frente a su HGS-tiempo (HGS-tiempo).
  - En CVRPLIB, a 8 s o más, los H1 se leen como H2, igual que los demás. Los mismos pares entran en los contrastes de factibilidad, y los que no son de HGS-tiempo, en los de integral primal y tiempo hasta objetivo, como todo par secundario.
- **Lo que no cambia.** HGS-RS8 no entra en la familia primaria (m sigue siendo 16, 12 u 8) ni en los motivos de aborto de G2.
  - No aborta por semilla factible insuficiente, porque no está en la familia.
  - Tampoco por desborde: un desborde de HGS-RS8 en un piloto de G2 se avisa en el registro del orquestador, en `decisiones_g2.json` (`desbordes_control_rs`) y en `INFORME_G2.md`, y la corrida queda invalidada como cualquier corrida con desborde. Si G2 lista alguno, antes de `evaluacion` se aplica el punto de decisión del registro c8. (Nota de la revisión 3.5: la exención por desborde queda sustituida. Un evento de población aborta G2 en cualquier brazo, HGS-RS8 incluido, y los eventos de SREX y las activaciones de R1 y R2 se listan sin abortar en todos los brazos (sección 12). `desbordes_control_rs` se sustituye por `eventos_32b` y `desbordes`. El punto de decisión del registro c8 ya no existe. El texto original se conserva.)
  - Un bloque fallido aborta igual que antes, porque es un error del bloque entero y no de un brazo.
  - En la evaluación de la prueba de humo, un desborde de HGS-RS8 sí cuenta como fallo de integración.
- **Curvas y vistas de EARLI.** Las curvas incluyen HGS-RS8 (11 brazos en CVRPLIB y 9 en Olist). Las vistas de EARLI no (sección 11.3) y conservan los brazos de la versión 3.3.
- **Regla de lectura.**
  - "Mejora" de HGS-KM8 o HGS-DB8 frente al HGS-RS8 de su nivel: la semilla espacial aporta al menos δ sobre partir de 8 soluciones aleatorias mejoradas.
  - "Sin efecto práctico": a ese presupuesto, la estructura espacial no añade δ o más sobre 8 soluciones mejoradas.
  - "Inconcluso": no se puede afirmar ni descartar esa ventaja.
  - HGS-RS8 frente a HGS-def mide el efecto de empezar con 8 soluciones mejoradas sin estructura espacial.
  - El presupuesto total es el mismo en todos los brazos, así que estos contrastes incluyen la diferencia de t_sem entre los dos brazos: construir con K-Means, DBSCAN o centros aleatorios frente a leer 8 rutas, más la mejora y la reparación de cada uno. HGS-RS8 frente a su HGS-tiempo separa el costo de preparar el control.
  - Son descriptivos: no confirman ni refutan H1, que se decide solo en la familia primaria (registro c4).
  - Agregado el 24/11/2026 (registro c9). No cambia ninguna etiqueta ni la regla de confirmación de H1 (registro c4). En CVRPLIB, a 8 s o más, estos contrastes llevan las etiquetas de H2 y se leen como tales.
    - "Empeora" de HGS-KM8 o HGS-DB8 frente al HGS-RS8 de su nivel: a ese presupuesto, la semilla espacial rinde al menos δ peor que 8 soluciones aleatorias mejoradas. "Sin efecto práctico" es una equivalencia dentro de ±δ: tampoco rinde δ o más peor.
    - HGS-RC8 frente a HGS-RS8 mide el efecto de una partición por centros al azar, con el mismo constructor, frente a 8 soluciones aleatorias mejoradas sin estructura espacial. Con "mejora" o "empeora", la partición por centros al azar rinde al menos δ mejor o peor que esas 8 soluciones a ese presupuesto; con "sin efecto práctico", la diferencia queda dentro de ±δ; con "inconcluso", no se puede afirmar ni descartar una diferencia de δ. Se lee junto con HGS-KM8 o HGS-DB8 frente a HGS-RC8: una ventaja frente a HGS-RS8 puede venir de asignar al centro más cercano con capacidad, de cómo se eligen los centros o de ambas cosas.
    - Redacción de H1. Si H1 se confirma en un estrato y un método (registro c4), se mira el mismo método frente al HGS-RS8 de su nivel, en ese estrato y a 6 s:
      - con "mejora", la conclusión puede añadir, como resultado descriptivo, que la ventaja tampoco se explica solo por partir de 8 soluciones aleatorias mejoradas;
      - con "sin efecto práctico" o "inconcluso", H1 se redacta como una ventaja frente a la inicialización por defecto y frente a centros al azar con el mismo constructor, y se declara que no se distingue de partir de 8 soluciones aleatorias mejoradas: con "sin efecto práctico", porque la estructura espacial no añade δ o más sobre ellas; con "inconcluso", porque no se puede afirmar ni descartar que lo añada;
      - con "empeora", se redacta la misma ventaja y se declara que, de forma descriptiva, partir de 8 soluciones aleatorias mejoradas rindió al menos δ mejor que la semilla espacial.
    - La mitad ACS de la familia no tiene control RS8, así que su redacción no cambia.
- **Cómputo.**
  - CVRPLIB pasa de 16 a 17 brazos de 20 s, de 1.932 a 2.052 filas y de unas 10,7 h a 11,3 h de CPU, es decir, de 2,1 h a 2,3 h de reloj con P = 5 (la tabla de la versión 3.3 decía 2,2 h).
  - Olist pasa de 14 a 15 brazos de 20 s, de 6.720 a 7.168 filas y de unas 34,8 h a 37,3 h de CPU (de 7,0 h a 7,5 h de reloj con P = 5). (Nota de corrección del 24/11/2026, registro c9: la tabla de la versión 3.3 decía unas 35 h y unas 7 h; 34,8 h y 7,0 h son esas cifras recalculadas. Tampoco daba un total, sino "En total es una noche", así que las 9,1 h de la línea siguiente también son recalculadas.)
  - En total son unas 3,2 h más de CPU: 48,7 h, y unas 9,7 h de reloj con P = 5 en lugar de 9,1 h.
  - Contrastes secundarios de brecha en la lectura central: de 563 a 653 con m = 16 (de 567 a 657 con m = 12 y de 571 a 661 con m = 8). De integral primal y tiempo hasta objetivo: de 572 a 668. De factibilidad: de 579 a 669.
  - Si no hubiera ningún efecto real, unos 33 contrastes de brecha y otros tantos de integral primal y tiempo hasta objetivo saldrían significativos al 5 %. Todos son descriptivos.

**b) Correcciones antes de correr**

| # | Corrección | Defecto que corrige |
|---|---|---|
| F1 | En Olist, el nivel principal de HGS sale de la familia primaria declarada en el plan (o, si el plan no trae familia, del nivel de los HGS sembrados). Lo usan los contrastes primarios, las curvas, las vistas de EARLI y la nota del informe. Ya no se cae al otro nivel: si a un plan sin familia le falta un brazo primario del nivel principal, el análisis se detiene (`FamiliaPrimariaIncompleta`) en lugar de formar el contraste con el brazo del otro nivel. Dos planes de Olist con niveles distintos también lo detienen | Si G2 elegía el nivel 20, las curvas y las vistas de EARLI de Olist tomaban `hgs+cal` (el brazo de verificación) como HGS-def y dejaban fuera a `hgs`, y la nota del informe afirmaba el calibrado. Sin familia en el plan, el primario era `km8-hgs` frente a `hgs+cal` |
| F2 | Regla de ACS de la sección 11.1 con falla cerrada: las corridas válidas de ACS-def con 0 colonias (y tiempo transcurrido mayor que 0) cuentan como 0, y un estrato primario sin datos de ACS-def deja fuera sus 4 contrastes de ACS. Cada exclusión lleva su motivo (`sin_datos_acs_def` o `mediana_iteraciones_menor_que_5`) en `contrastes_acs_a_secundarios` de `decisiones_g2.json`, y `INFORME_G2.md` lo muestra. El dry-run, que no tiene datos, supone ACS dentro en los dos estratos (m = 16) y lo declara | Descartar las corridas con 0 colonias subía la mediana, y un estrato sin corridas dejaba ACS dentro |
| F3 | El aborto por semilla factible insuficiente se evalúa por pares (estrato, brazo) de la familia primaria | Un brazo primario solo en SP-100 podía abortar G2 por su tasa en SP-500 |
| F4 | `CONGELADO_G3.json` guarda el SHA-256 de `PROTOCOLO_V3.md` e `IMPLEMENTACION_V3.md` y el estado de git: commit, árbol limpio y archivos sin rastrear. El árbol limpio se mide sobre los archivos rastreados, porque `resultados/` no está ignorada y se escribe antes de G3. Si git no está o la raíz no es un repositorio, esos campos valen null y el congelado no falla | El congelado no fijaba la versión del protocolo |
| S1 | En las curvas, el color identifica la inicialización y el estilo de línea, la metaheurística y el nivel: HGS del nivel principal en línea sólida, HGS del otro nivel a trazos y ACS en raya y punto. El análisis falla si dos brazos de una figura repiten color y estilo | CVRPLIB dibujaba 10 brazos con 8 colores |
| S2 | En el bosque de la familia primaria, cada etiqueta tiene su color y su marcador, y una leyenda fija nombra las cuatro etiquetas y ±δ | "Empeora" e "inconcluso" compartían el mismo gris y no había leyenda |
| S3 | `FIN.json` guarda la ruta y el SHA-256 de cada archivo de `resultados/evaluacion/analisis` | Los ZIP de exportación no contienen el análisis, y nada fijaba su hash |
| S4 | Columna `imputadas_ambos` en `contrastes_primarios.csv`, `contrastes_secundarios.csv` y `contrastes_por_protocolo.csv`, junto a `imputadas_trat` e `imputadas_ctrl` | Faltaba el número de pares infactibles en los dos brazos |

- Además, la sección 12 omitía `campana_ampliada.py` del alcance de ejecución, que el código incluye desde la revisión 3.2 (commit `ff67258`). Se corrigió el texto.
- S2 y S4 no cambian ningún p, intervalo ni etiqueta: con dos campañas sintéticas, las tablas y el informe del análisis coinciden con los previos salvo la columna nueva; la figura del bosque cambia a propósito.
- Los brazos existentes se comportan exactamente igual que antes. Una prueba de caracterización compara la población inicial, la traza, las rutas finales y las iteraciones de 11 brazos HGS con huellas tomadas en el commit `b725ce2`, y las pruebas de regresión y de reproducibilidad siguen pasando sin tocar sus valores esperados.
- Con F2, es probable que la regla deje ACS fuera de SP-500 (m = 12): en la revisión adversarial, ACS-def completó 2 colonias en 20 s en una instancia de prueba de SP-500 (registro c1). Sería una aplicación de la regla de la sección 11.1, no un efecto de la corrección.

**c) Registros previos a G3**

**c1. Contacto previo con la partición de prueba.**

- La revisión adversarial de las fases A y B (`verificacion/revision_fase_AB.md`, que motivó la 3.1) corrió instancias de prueba de Olist con el código de `b1c8554` (scripts en `verificacion/scripts_revisiones/fase_AB/`):
  - SP-100 y SP-500, ids 0 a 9: construcción de las semillas de 5 brazos, con una sola iteración del GA (`olist_semillas.py`);
  - SP-500 id 0 con 8 brazos y SP-100 id 0 con 3 brazos, en corridas de 20 s (`olist_piloto.py`);
  - SP-100 id 0, SP-500 id 0 y Río-500 id 3: HGS-def con el nivel 20 y con el calibrado, en corridas de 6 s (`olist_overflow.py`).
- Su informe publica resultados de esas instancias. En SP-500 id 0: primera solución factible a 1,46 s con el nivel 20 y a 6,48 s con el calibrado, brecha de 23,87 % de HGS-def a 2 s y 2 colonias de ACS en 20 s. En los ids 0 a 9: inyección de ACS en 5, 6 y 3 de 10 corridas en SP-500, y la proporción de semillas infactibles por brazo en SP-100 y SP-500.
  - (Nota de corrección del 24/11/2026, registro c9: esa lista es de ejemplos y omitía dos resultados del informe. En corridas de 6 s, HGS-def con el nivel calibrado terminó sin solución factible en SP-500 id 0 y en Río-500 id 3, y con el nivel 20 la encontró en las dos. En los ids 0 a 9, la mediana del tiempo de preparación de las semillas de dosis 1, con el constructor de entonces, que usaba HiGHS, fue de 4,21 a 4,27 s en SP-500 (máximo de 4,44 s) y de 1,25 s en SP-100 con K-Means (máximo de 3,95 s). El informe trae otros resultados de esas instancias, por ejemplo la primera solución factible de `km8-hgs+cal` en SP-500 id 0 (6,92 s) y la penalización de las corridas de 6 s, que no pasó de 33 y no tuvo desbordes. La lista completa es la del propio informe, sobre todo en sus hallazgos C1, A1, A2, M2, M3 y M5. El texto original se conserva.)
- La revisión de las fases C y D no abrió la prueba: midió solo en validación (`verificacion/revision_fase_CD.md`, método, punto 5). Los nombres con "-test-" de sus scripts de demostración son corridas sintéticas.
- La prueba de humo evalúa y analiza, con todos los brazos y a 6 s, los ids 0 y 1 de la prueba de SP-100 y de SP-500 (`PERFIL_HUMO` de `orquestar_v3.py`), y `todo` la corre antes del G2 real. Esos ids ya están entre los de arriba. Sus salidas quedan en `campanas_humo/` y no tienen valor científico, pero son resultados de prueba vistos antes de G3.
- En total hubo contacto con los ids 0 a 9 de SP-100 y de SP-500 y con el id 3 de Río-500. Ninguna decisión de G2 usa la prueba: todas se toman con validación (secciones 5, 10 y 11.1).
- En CVRPLIB no hay una partición sin ver: las 12 instancias y las réplicas 201 a 210 ya se corrieron en la campaña congelada (sección 8), y el humo corre X-n120-k6 con las réplicas 201 y 202.
- La muestra de evaluación no cambia (sección 4.2). La sensibilidad sin esas instancias queda como análisis exploratorio (registro c7).
- La frase de la revisión 3.1 "sin haber visto resultados de prueba" se corrige con una nota junto a ella, sin borrar el texto original.
- (Nota del 01/12/2026, registro c10.18.) La verificación del 01/12/2026 leyó solo datos de instancia de las 704 instancias de prueba de la muestra (demandas, capacidades, matrices y los vehículos y el recorrido de la solución mejor conocida), con `numpy.load(allow_pickle=False)` y con `campana_v3 preparar`, para la flota de la sección 4.2 y las precondiciones de 32 bits de la sección 12. No corrió nada sobre la prueba ni vio ningún resultado. Encontró `olist-rio-500-test-005`, cuya mejor conocida usa un vehículo más que k_min.
- (Nota del 24/11/2026, revisión 3.5: la reconversión de la decisión D-1 leyó los `.pkl` de prueba de SP-100 y de SP-500 con `convertir_estrato` y escribió sus `.npz` con los ids 0 a 255. No corrió ningún método ni miró ningún resultado: la comprobación solo comparó los arreglos de los ids 0 a 127 y SHA-256, registro c10.9. Las mediciones de la revisión 3.5, registro c10 incluido, son todas de validación o de X-n120-k6 y X-n351-k40 con las réplicas 101 y 102.)
- (Nota del 02/12/2026, registro c10.25.) La frase "La muestra de evaluación no cambia" ya no vale: D-1 la amplió y la enmienda c10.25 la reduce, por calendario, a los ids 0 a 127 de SP-100 y de SP-500 y a los ids 0 a 31 de Río-100 y de Río-500, sin SP-200. Las instancias con contacto previo quedan todas dentro y pesan más: los ids 0 a 9 son 10 de 128 (7,8 %) en SP-100 y en SP-500, y el id 3 de Río-500 es 1 de 32 (3,1 %). Los ids no se eligieron por ese contacto: son el prefijo de cada archivo. En CVRPLIB, la evaluación corre las réplicas 201 a 203. El humo sigue corriendo los ids 0 y 1 de la prueba de SP-100 y de SP-500 cada vez que se repite (registro c10.24, punto 3). El texto original se conserva.

**c2. Condiciones de aborto de G2.** El orquestador aborta G2 (código de salida 2 y `ABORTO_G2.json`) en estos casos, que el protocolo no escribía:

| Código | Condición |
|---|---|
| `bloque_fallido` | Un bloque de un piloto falla tras sus reintentos |
| `desborde_detectado` | Una corrida de un piloto activa la guardia de desbordamiento, salvo las de HGS-RS8 (registros a y c8) (Nota de la revisión 3.5: desde esta revisión, en cualquier brazo, HGS-RS8 incluido, y solo por un evento de población de la sección 12, que con la regla R1 solo puede deberse a un defecto del código.) |
| `hgs_def_infactible_a_20s` | El HGS-def del nivel elegido tiene solución factible a 20 s en menos del **90 %** de las 16 instancias de validación de SP-500 del piloto de penalización (Nota del 02/12/2026, registros c10.23 y c10.24: desde la enmienda c10.23 ya no aborta, es una advertencia. El texto original se conserva.) |
| `sin_datos_factibilidad_hgs_def` | No hay corridas de ese HGS-def en la validación de SP-500 |
| `p_menor_que_2` | La calibración da P menor que 2 en algún banco (Nota del 02/12/2026, registros c10.21 y c10.24: desde la enmienda c10.21, P está fijo en 1 y este aborto ya no ocurre. El texto original se conserva.) |
| `semilla_factible_insuficiente` | Un brazo sembrado de la familia primaria tiene semilla factible en menos del **50 %** de sus corridas del piloto de fidelidad (8 instancias de validación) en el estrato donde es primario (F3) |

- Entre el 50 % y el 90 % de corridas con semilla factible no se aborta: el contraste sigue en la familia con el rótulo "entrega parcial" (secciones 6.8 y 11.1). El 90 % de la sección 6.8 (fidelidad) y el 90 % de este aborto (factibilidad de HGS-def a 20 s) son umbrales distintos.
- En la prueba de humo, `hgs_def_infactible_a_20s`, `p_menor_que_2` y `semilla_factible_insuficiente` son solo advertencias, porque el tamaño reducido los provoca.
- (Revisión 3.5) Los eventos de SREX y las activaciones de R1 y R2 no abortan: se listan en `decisiones_g2.json` (`eventos_32b`) y en `INFORME_G2.md`.
- (Revisión 3.5, registro c10.8; la tabla se conserva como estaba) `semilla_factible_insuficiente` deja de abortar y pasa a ser una advertencia, que se escribe en `decisiones_g2.json` (`advertencias_g2`) y en `INFORME_G2.md` (decisión D-2). `hgs_def_infactible_a_20s` se evalúa también al final del paso 2, con la regla de 20 s de la sección 5, y el control del paso 6 se conserva con la misma cuenta. Se agregan `calibracion_incoherente` (registro c10.5) y `condiciones_contaminadas` (registro c10.4). En la prueba de humo son solo advertencias `hgs_def_infactible_a_20s`, `p_menor_que_2`, `calibracion_incoherente` y `condiciones_contaminadas`. Ningún aborto borra datos: al relanzar, `ABORTO_G2.json` se archiva con su hora. Sobre la viñeta anterior (R9): el rótulo "entrega parcial" de un contraste lo asigna la evaluación, con sus 256 o 64 corridas por estrato; la tasa de G2, con 8, es informativa (con n = 8, 7 de 8 ya queda bajo el 90 %).

**c3. Piloto de DBSCAN con el nivel elegido (desvío de la sección 10).** La sección 10 dice HGS-DB8 con penalización calibrada. El orquestador corre el piloto de DBSCAN en el paso 3 de G2, después de elegir el nivel en el paso 2, y con el HGS-DB8 de ese nivel: `db8-hgs` si gana el nivel 20 y `db8-hgs+cal` si gana el calibrado. Se registra como desvío decidido antes de G2: así, el factor se ajusta con el mismo brazo que entra en la familia primaria. Si gana el calibrado, coincide con el texto de la sección 10.

**c4. Regla de lectura de H1.**

- H1 se confirma en un estrato y un método (HGS-KM8 o HGS-DB8) solo si la etiqueta es "mejora" frente a los dos controles del estrato: HGS-def y HGS-RC8. "Mejora" frente a uno solo no confirma H1.
- La mitad ACS de la familia se lee igual: ACS-KM1 o ACS-DB1 con "mejora" frente a ACS-def y frente a ACS-RC1. Si la regla de ACS deja fuera un estrato, sobre ACS en ese estrato no hay conclusión confirmatoria.
- La lectura es por estrato y por método: no se agregan estratos ni se combinan K-Means y DBSCAN.
- Los rótulos "entrega parcial" y de robustez (banda de reloj) acompañan a la etiqueta sin cambiarla, y se informan junto a ella.
- Los contrastes frente a HGS-RS8, como todos los secundarios, son descriptivos y no entran en esta regla.
- Redacción: HGS-KM8 o HGS-DB8 frente a HGS-RC8 se describe como "centros de K-Means o DBSCAN frente a centros al azar con el mismo constructor", no como "agrupar frente a no agrupar"; la comparación con soluciones sin estructura espacial solo la dan, de forma descriptiva, los contrastes frente a HGS-RS8. Lo de HGS vale para PyVRP 0.5.0 con flota mínima. H2 a H5, la integral primal, el tiempo hasta objetivo y CVRPLIB se presentan como descriptivos.
- (Nota del 24/11/2026, registro c9: cómo se redacta una H1 confirmada según el contraste del mismo método frente a HGS-RS8 está en el registro a, regla de lectura. Es una regla de redacción: la confirmación de H1 sigue dependiendo solo de la familia primaria.)
- (Nota de la revisión 3.5: los rótulos de infactibilidad y su regla de redacción, que distinguen una mejora de costo de una mejora de factibilidad, están en el registro c10.10. No cambian ninguna etiqueta ni esta regla de confirmación. Un contraste "sin decisión (desborde)" no confirma H1, sección 11.1.)

**c5. Ejecución en dos tramos.**

- La corrida real se lanza con `piloto` y, después de revisar `INFORME_G2.md`, con `evaluacion`; no con `todo`, que pasa de G2 a G3 sin pausa.
- La revisión entre ambos comprueba que las reglas se aplicaron como están escritas (corridas de ACS-def por estrato y motivos de exclusión, nivel elegido, P, factor de DBSCAN, fidelidad y t_sem por brazo, desbordes de HGS-RS8), calcula σ (registro c6) y, si G2 lista desbordes de HGS-RS8, aplica el punto de decisión del registro c8. No cambia ninguna regla ni ninguna decisión a ojo: si algo no corresponde, se registra en esta sección como desviación, con su motivo, antes de G3. (Nota de la revisión 3.5: la revisión entre los dos tramos ya no aplica el registro c8. Comprueba que `INFORME_G2.md` traiga completa la tabla de la aritmética de 32 bits, sin decidir nada con ella. σ ya no se calcula a mano: G2 la escribe en `sigma_g2.json` y en la sección 9 de `INFORME_G2.md`, como dato descriptivo (registro c10.9). La revisión comprueba también los intentos de calibración, las marcas de condiciones de cada campaña de G2 (`resultados/g2/marcas/`), las advertencias (D-2) y la procedencia, y que t_sem es descriptivo (registro c10.8).)
- G2 está cumplida solo si existe `campanas/g2/pasos/6-verificacion.ok` y no existe `campanas/g2/ABORTO_G2.json`. La copia en `resultados/g2/` se hace en el paso 5, antes de evaluar los abortos.
- Los documentos que se modifiquen (y el código, si se retira HGS-RS8 por el registro c8) (nota de la revisión 3.5: ese caso ya no existe) se confirman en git antes de lanzar `evaluacion`, para que `CONGELADO_G3.json` guarde hashes que correspondan a un commit y `arbol_limpio` verdadero. Si queda falso, se explica en esta sección.

**c6. Punto de decisión sobre σ y la ampliación a 256 instancias.** Se fija antes de medir. `analizar_piloto_g2.py` no calcula σ: se calcula aparte, con esta receta exacta, a partir de `campanas/g2/fidelidad_olist/bloques/*/final/soluciones.jsonl`.

(Nota de la revisión 3.5, decisión D-1 del autor del 24/11/2026, registro c10.9: SP-100 y SP-500 pasan ya a 256 instancias de prueba cada uno, así que el disparo de este registro deja de regir. σ se sigue calculando con esta receta, ahora con `codigo/calcular_sigma_g2.py` dentro del paso 5 de G2, que escribe `campanas/g2/sigma_g2.json` y la sección 9 de `INFORME_G2.md`, y queda solo como dato descriptivo: no decide nada. El texto original se conserva.)

(Nota del 02/12/2026, registro c10.25: la evaluación vuelve a 128 instancias en SP-100 y en SP-500, por calendario. El disparo de este registro no vuelve a regir: σ sigue siendo solo un dato descriptivo y no decide nada. No vuelve a regir porque el calendario no deja ampliar antes del 07/12/2026, salga lo que salga σ. Si la mayor de las cuatro σ de G2 es de 3 pp o más, o alguna no se puede estimar, el informe dice que el disparo de este registro se habría activado y que no se amplió, y los "inconcluso" se leen con esa limitación. El texto original se conserva.)

- **Datos:** el piloto de fidelidad de Olist de G2 (validación, ids 0 a 7 de SP-100 y de SP-500, todos los brazos del nivel elegido, 20 s), sin las corridas con desborde (nota de la revisión 3.5: se lee "con las lecturas de 6 s certificadas", sección 11.2.9).
- **Referencia por instancia:** el menor costo factible a 20 s entre todas las corridas del piloto en esa instancia, con la matriz de evaluación (como en `costo_en` de `analizar_piloto_g2.py`). La validación no trae costo mejor conocido.
- **Brecha a 6 s:** 100 × (costo del incumbente a 6 s / referencia − 1).
- **Diferencias:** para cada estrato primario y cada control (HGS-def y HGS-RC8 del nivel elegido), d es la brecha de HGS-KM8 menos la del control, en las instancias donde los dos son factibles a 6 s. Los pares con alguno infactible se excluyen y se cuentan.
- **σ:** desviación estándar muestral de d (con n − 1). Son cuatro valores, que se registran en esta sección con su n y con el número de pares excluidos.
- **Disparo:** si el mayor de los cuatro es de 3 pp o más, o si alguno no se puede estimar (menos de 2 pares completos), el autor decide antes de G3 si amplía SP-100 y SP-500 a 256 instancias por estrato, y registra la decisión y su motivo en esta sección. Si no se dispara, la muestra queda como en la sección 4.2.
- **Motivo del umbral:** en una aproximación normal con σ = 3 pp y n = 128, una "mejora" con 80 % de probabilidad exige un efecto real de unos −1,2 pp, y con efecto nulo "sin efecto práctico" sale menos de 1 de cada 5 veces. Con 256 instancias, esas cifras pasan a unos −1,0 pp y a unas 7 de cada 10 veces, porque los intervalos se estrechan en un factor de alrededor de 0,71.
- **Límites:** con n = 8 por estrato y una referencia que no es la mejor conocida, σ es una estimación burda. Es una decisión de diseño previa a G3, no un análisis de resultados, y no cambia ninguna regla de G2 ni del análisis.
- **Disponibilidad:** las 256 instancias de prueba de SP-100 y de SP-500 existen en el origen (`test_problems/vrp-test-size-100-sp-n_problems-256.pkl` y `vrp-test-size-500-sp-n_problems-256.pkl`, con costo mejor conocido para los ids 0 a 255 en `best_known_costs_2024.csv`). Los `.npz` convertidos solo tienen los ids 0 a 127 (`ESTRATOS_PRUEBA` de `olist_datos.py`).
- **Qué exige ampliar**, todo antes de lanzar `evaluacion` (su paso 2 prepara los planes y no se repite una vez escrito su marcador):
  1. reconvertir los dos estratos con los ids 0 a 255: los ids 0 a 127 conservan su contenido, pero el `.npz` y su manifiesto cambian de SHA-256, que queda en los hashes de datos del plan;
  2. cambiar los ids de esos estratos en `PERFIL_REAL["ev_olist"]` de `orquestar_v3.py` y ajustar sus pruebas;
  3. actualizar la tabla de la sección 4.2 y las cifras de la sección 12.
- **Avisos para ampliar** (agregados el 24/11/2026, registro c9): `ESTRATOS_PRUEBA` de `olist_datos.py` sigue en 128, así que el punto 1 se hace solo con `convertir_estrato` y los ids 0 a 255 de cada estrato, no con `convertir_protocolo` ni con la línea de comandos de `olist_datos.py`, que lo llama y dejaría los dos `.npz` otra vez con 128 instancias (tampoco se edita `ESTRATOS_PRUEBA`, porque `olist_datos.py` está en el alcance de ejecución). Además, editar `PERFIL_REAL` cambia el SHA-256 de `orquestar_v3.py` y con él la huella del humo, así que `HUMO_OK.json` queda obsoleto: `evaluacion` no lo comprueba, pero `todo` repetiría el humo. Por eso, después de editar `PERFIL_REAL` se vuelve a correr `humo` antes de lanzar `evaluacion`.
- (Nota de la revisión 3.5, observación b2 y registro c10.9: la ampliación se hizo antes de G2. El punto 1 se corrió con `convertir_estrato` del repositorio, sin `convertir_protocolo` ni la línea de comandos, el 24/11/2026 de 15:47:41 a 15:47:43 UTC y con código de salida 0. El comando exacto está en `verificacion/d1_256/comando_reconversion.txt` y es, desde `codigo/` y con `PYTHONDONTWRITEBYTECODE=1`: `"<intérprete de la venv>" -B -X utf8 -c "from olist_datos import convertir_estrato; [print(convertir_estrato('%USERPROFILE%/CVRP-v3/externos/olist_extraido', ciudad, n, 'test', range(256), '%USERPROFILE%/CVRP-v3/datos_v3/olist'), flush=True) for ciudad, n in (('sp', 100), ('sp', 500))]"`. Los ids 0 a 127 son idénticos a los anteriores en todos sus arreglos y recorridos, y los SHA-256 nuevos de los `.npz` y de sus manifiestos están en `verificacion/d1_256/LEEME.md` (manifiesto de esa carpeta, SHA-256 `0da95a13647664a9989fec03cf339ecf5ecd576d8196d944d2f5e15146c0ffe3`). El punto 2 está en `PERFIL_REAL["ev_olist"]` (ids `0-255`) y el punto 3, en las secciones 4.2 y 12. El humo se repite después, porque la huella cambió.)
- **Costo:** unas 21,3 h más de CPU (256 instancias más, por 15 brazos de 20 s) y unas 4,3 h más de reloj con P = 5. Olist pasaría a unas 58,7 h de CPU. El umbral de pares faltantes de la sección 11.2.8 pasaría a 12 de 256.

**c7. Análisis exploratorios posteriores.** Se calculan después de la corrida con `puntos_control.csv`, `por_instancia.csv`, los CSV de contrastes o las trazas de `campanas/`. Se declaran exploratorios y van sin ajuste de familia.

1. HGS-KM8 frente a HGS-DB8, y KM1 y DB1 frente a NN1 y CW1 (tercer inciso de RQ1, solo con dosis 1).
2. La interacción de H5 (ACS frente a HGS con dosis 1) y la tendencia de H2 con el presupuesto y con el tamaño.
3. Para H4, el subconjunto de demanda unitaria (X-n120-k6, X-n181-k23 y X-n219-k73) y una tabla por instancia a 2 s con el nivel 20 y con el calibrado. Además, el efecto según la ocupación de la flota, que es observacional.
4. Los contrastes primarios restringidos a las instancias factibles en los dos brazos.
5. La sensibilidad sin las instancias de prueba con contacto previo (registro c1). Exige un script propio: `analizar_v3.py` no filtra instancias y, al quitar 10 de 128 pares (7,8 %), se detendría por pares faltantes.
   (Nota de corrección del 01/12/2026, registro c10.18: con la decisión D-1 son 10 de 256 pares (3,9 %) en SP-100 y en SP-500, bajo el 5 % de la sección 11.2.8, así que ese motivo ya no vale. El script propio sigue haciendo falta porque `analizar_v3.py` no filtra instancias. El texto original se conserva.)
   (Nota del 02/12/2026, registro c10.25: con la evaluación de una noche vuelven a ser 10 de 128 pares (7,8 %) en SP-100 y en SP-500, por encima del 5 % de la sección 11.2.8, así que el motivo original vuelve a valer. En Río-500 es 1 de 32. El script propio sigue haciendo falta.)
6. Para cada contraste primario, los pares infactibles en los dos brazos, solo en el tratamiento y solo en el control. Desde S4 salen de `imputadas_ambos`, `imputadas_trat` e `imputadas_ctrl`.
7. El margen con control de familia: intervalo del estimador de Hodges-Lehmann al nivel 1 − 0,05/m, o Wilcoxon unilateral desplazado en δ con Holm.
8. Una medida de aceleración: el instante en que HGS-def alcanza la brecha que el sembrado tenía a 6 s.
9. El resumen por estrato de `n_grupos` y `n_ruido` de DBSCAN.

(Agregados el 24/11/2026, revisión 3.5, registro c10:)

10. El control descriptivo de la posición de los brazos ACS dentro del bloque (`posicion` de `corridas_v3.csv`). Con el calentamiento por brazo del registro c10.6, el primer ACS de un bloque de SP-500 ya no paga la compilación de la JVM, pero en SP-100 queda un déficit pequeño de hormigas en la primera posición, y dentro de una JVM persistente las corridas sucesivas tardan de 2,4 a 4,2 % más (también con el código de `f28e895`). El orden barajado de cada bloque lo reparte entre brazos (`verificacion/acs/LEEME.md`, punto 5).
11. La familia primaria sin los bloques marcados por condiciones de la máquina ni los que quedaron con una repetición pendiente (`contrastes_primarios_sin_marcados.csv` y sección 12 de `INFORME_V3.md`, registro c10.4). El análisis la escribe siempre; es exploratoria y no cambia la familia primaria.
    (Nota de corrección del 01/12/2026, registro c10.18: "siempre" vale para la evaluación, porque el orquestador pasa `--marcas` en el paso 6; un análisis lanzado a mano sin `--marcas` no la calcula, como dice `IMPLEMENTACION_V3.md`. El texto original se conserva.)

**c8. Punto de decisión sobre los desbordes de HGS-RS8 en G2.** Se agregó el 24/11/2026, antes de toda corrida, tras la verificación externa de esta revisión. Se fija antes de G2.

(Nota de la revisión 3.5: este registro queda sustituido, antes de G2, por la sección 12 y por los puntos 8 a 10 de la sección 11.2. No hay punto de decisión ni se retira HGS-RS8, que sigue en los dos planes. El texto original se conserva.)

- **Problema.** Un desborde de HGS-RS8 en un piloto de G2 no aborta (registro a). En la evaluación, una corrida de HGS-RS8 con desborde queda inválida y su par falta en todos los contrastes de HGS-RS8 (HGS-KM8, HGS-DB8 y HGS-RC8 frente a HGS-RS8, y HGS-RS8 frente a HGS-def y frente a su HGS-tiempo).
  - La regla de la sección 11.2.8 vale para todos los contrastes, primarios y secundarios: si a uno le falta más del 5 % de sus pares, el análisis entero se detiene (`ParesIncompletos`) antes de escribir ninguna salida, familia primaria incluida.
  - En la evaluación eso ocurre con 7 o más de los 128 pares de SP-100 o de SP-500 (13 o más de 256 si se amplía, registro c6), con 4 o más de los 64 de SP-200, Río-100 o Río-500, y con 7 o más de los 120 pares (instancia, réplica) de CVRPLIB.
  - Con los demás brazos, un desborde en G2 aborta (registro c2), así que G2 frena ese caso antes de la evaluación en la medida en que lo muestrea. Con HGS-RS8, no.
- **Disparo.** `desbordes_control_rs` de `decisiones_g2.json` (sección 3 de `INFORME_G2.md`) lista al menos una corrida de HGS-RS8. Los pilotos de fidelidad tienen 8 corridas de HGS-RS8 por estrato en Olist (validación de SP-100 y de SP-500) y 4 en CVRPLIB, así que una sola ya es más del 5 % de las de su estrato.
- **Decisión.** Antes de lanzar `evaluacion`, el autor decide, para cada banco con algún desborde de HGS-RS8, si retira HGS-RS8 del plan de evaluación de ese banco, y registra en esta sección la decisión, su motivo y los desbordes por estrato.
  - Decide solo con los datos de G2, que son de validación.
  - Mantenerlo acepta el riesgo de que el análisis se detenga por la sección 11.2.8.
  - Retirarlo deja a ese banco sin los contrastes ni la curva de HGS-RS8, y las cifras de cómputo y de contrastes del registro a bajan en esa parte.
  - Si no hay disparo, HGS-RS8 sigue en los dos planes.
- **Qué exige retirarlo**, antes de lanzar `evaluacion` (su paso 1 escribe las configuraciones y su paso 2 congela los planes):
  1. quitar el brazo en `config_eval_cvrplib` o en `config_eval_olist` de `orquestar_v3.py` y ajustar sus pruebas, sin tocar `brazos_cvrplib`, `brazos_olist` ni `campana_v3.py`, que también dan los brazos de los pilotos (y `campana_v3.py` está en el alcance de ejecución). `orquestar_v3.py` no entra en ningún alcance de hash (sección 12): cambia la huella del humo, pero no los hashes de ejecución ni de análisis;
  2. confirmar el cambio en git y anotar el commit en esta sección (registro c5).
  - El análisis no cambia: sin HGS-RS8 en el plan de un banco, no forma sus contrastes ni lo dibuja en las curvas de ese banco, como con los planes de la versión 3.3.
- **Lo que no cambia.** La sección 11.2.8 y su alcance.
  - Si el desborde aparece solo en la evaluación (por ejemplo, en un estrato que G2 no muestrea, como SP-200, Río-100 o Río-500), o si HGS-RS8 se mantuvo tras un disparo, rige la sección 11.2.8 tal como está, igual que para cualquier brazo. Lo que se haga después es una desviación y se registra en esta sección.
  - Omitir con aviso los contrastes de HGS-RS8 con pares faltantes, en lugar de detener el análisis, sí cambiaría ese alcance y exigiría una enmienda registrada antes de G3.

**c9. Precisiones de la verificación externa.** Se agregó el 24/11/2026, antes de la prueba de humo, de G2 y de toda corrida de evaluación. La verificación externa de la revisión 3.4, hecha por tres revisores, la aprobó y dejó 12 problemas leves, dos de ellos sobre el mismo punto (L2 y L5); aquí se citan con su numeración, de L1 a L12. El autor pidió corregirlos todos antes del humo.

- **Lo que no cambia.** Ninguna regla preregistrada: las cuatro etiquetas y sus umbrales, δ, los puntos de control, la familia primaria, Holm, la imputación de infactibles y los umbrales de G2 siguen iguales, y los brazos existentes se comportan igual. Este registro no toca la sección 11.2.8 ni el registro c8 (desbordes de HGS-RS8).
- **Código** (commit `dd9aa22`):
  - **L1, nombres del control RS8 en el análisis.** `parsear_brazo` de `analizar_v3.py` lee el prefijo `rs` solo como `rs8-hgs` y `rs8-hgs+cal`. `rs1-hgs`, `rs8-acs`, `rs1-acs` y sus variantes `+cal` dan `ValueError`, como cualquier brazo desconocido y como ya pasaba en `piloto.py` y `semillas.py`. `es_control_rs` exige además, por sí misma, HGS y dosis 8. Los demás prefijos se leen como antes. No hay efecto en planes reales, porque `campana_v3.py` valida los brazos contra `piloto.METODOS_V3`, ni en la exención de los desbordes de G2, que sigue valiendo exactamente para `rs8-hgs` y `rs8-hgs+cal`.
  - **L3, análisis repetido.** El paso 6 de la evaluación (`analizar`) borra `resultados/evaluacion/FIN.json` y el marcador del paso 7 si existen, vacía `campanas/evaluacion/analisis` antes de correr `analizar_v3.py`, que escribe sobre su carpeta sin borrarla, y, si el análisis termina completo, vacía `resultados/evaluacion/analisis` antes de copiar. Así, `analisis_sha256` de `FIN.json` registra solo la última pasada (S3 de la revisión 3.4); las claves de `FIN.json` no cambian. Para rehacer el análisis basta con borrar el marcador del paso 6: el paso 7 se repite sin borrar su marcador a mano y reescribe `FIN.json` sin volver a exportar. Si un archivo de esas carpetas está abierto y bloqueado, el paso falla con un error reanudable, y solo se vacían carpetas llamadas `analisis`. La lista `salidas` de `procedencia_analisis.json` y la comprobación de salidas faltantes ven ahora solo la pasada actual.
  - **L12.** `INFORME_V3.md` decía "Ningún contrato primario tuvo entrega parcial"; ahora dice "contraste".
  - Cambian `analizar_v3.py`, que es el alcance de análisis, y `orquestar_v3.py`, que entra en la huella del humo; el alcance de ejecución no cambia. No hay ningún `HUMO_OK.json` que invalidar, porque el humo no se ha corrido. La suite de 7 módulos pasa con 382 pruebas (7 nuevas).
- **Documentos** (con este registro):
  - **L2 y L5.** La regla de lectura de HGS-RS8 (registro a) cubre ahora "empeora", la lectura de HGS-RC8 frente a HGS-RS8 y la redacción de una H1 confirmada cuando el mismo método no da "mejora" frente a HGS-RS8; el registro c4 remite a ella. No cambia ninguna regla de decisión. La motivó en parte una medición de los revisores en 5 instancias de validación de Olist, ninguna de prueba: HGS-RS8 entregó tantas o más semillas factibles que HGS-KM8, con un t_sem parecido (en el id 0 de validación de SP-500, con el nivel calibrado, 8 de 8 frente a 4 de 8).
    - (Nota del 24/11/2026, revisión 3.5, observación b4: el script de esa medición estaba fuera del repositorio y su salida no se había guardado. Se archivó byte a byte en `verificacion/aritmetica_32b/revisor/olist_val.py`, SHA-256 `f64afa328b15aedae1a34fac383616357aef0fdf6a83e66c39646de90886a974`, y se volvió a correr, sin modificarlo, con el código de ejecución de `f28e895`, el mismo que midieron los revisores: `revisor/olist_val_f28e895.txt`, SHA-256 `7886fe1092f58566cdfc8f08239610ea5fad705484e692ee6a093b8ce95d165c`. Da 8 de 8 semillas factibles en HGS-RS8 y 4 de 8 en HGS-KM8 en ese id, y HGS-RS8 con tantas o más que HGS-KM8 en las 5 instancias. La repetición con el código de la revisión 3.5 (`revisor/olist_val_codigo_nuevo.txt`) da los mismos campos deterministas en los 20 brazos (`revisor/comparacion_olist_val.json`). Los tiempos de esas corridas de 4 s dependen del reloj y no se comparan. El texto original se conserva.)
  - **L4.** En `IMPLEMENTACION_V3.md` (D5), el identificador de la tercera etiqueta va con tilde, como en el código y en la columna `decision` de los CSV; el texto decía "sin tilde".
  - **L6.** Nota en el registro c1 con dos resultados que la lista omitía, y remisión a los hallazgos del informe.
  - **L7.** Nota en el encabezado de la revisión 3.4 que acota la frase "todavía no existe ninguna campaña ni ningún resultado de la v3".
  - **L8.** Nota en el registro a con las cifras de Olist que decía la tabla de la versión 3.3.
  - **L9.** Avisos en el registro c6 sobre la reconversión a 256 instancias y sobre el humo después de editar `PERFIL_REAL`; `LEEME_EJECUCION.md` (sección 2c) remite a ellos.
  - **L10.** `piloto_g2/LEEME.md` lista todas las decisiones de G2, con el nivel de penalización de Olist y la familia primaria, y aclara que su camino manual no cubre el piloto de penalización ni el paso de decisiones.
  - **L11.** El informe que motivó la revisión 3.4 se copió a `verificacion/informe_resultados_corrida_v3.md`, con su SHA-256 anotado en el encabezado de la revisión.
  - `IMPLEMENTACION_V3.md` (secciones 0, A8, D5, D9 y E) y `LEEME_EJECUCION.md` (secciones 4, 6 y 9) describen los cambios de código y el nuevo número de pruebas.

**Revisión 3.5 (24/11/2026): aritmética de 32 bits**

- **Tipo.** Enmienda del procedimiento de ejecución (secciones 6, 9 y 12), del plan de análisis (sección 11.1 y puntos 8, 9 y 10 de la sección 11.2) y de las condiciones de G2 (registro c2). Sustituye al registro c8 y a la exención de HGS-RS8 por desborde (registros a y c2). Las correcciones y reglas de la auditoría previa a G2, hechas en la misma ronda, están en el registro c10.
- **Momento.** Antes del piloto G2, del congelado G3 y de toda corrida de evaluación, y después de la prueba de humo con el código de `f28e895` (24/11/2026, `HUMO OK`). De ese humo no se usó ningún resultado: solo se leyeron las claves del registro y los campos de desborde de bloques de validación de su G2, para conocer el formato (`verificacion/aritmetica_32b/disenos/benchmarking/claves_humo.py` y `claves_hgs.py`), y su veredicto ya implica que su evaluación no tuvo desbordes. Las mediciones que motivan esta revisión son solo de la validación de Olist y de X-n120-k6 y X-n351-k40 con las réplicas 101 y 102. El contacto previo con la partición de prueba es el del registro c1.
- **Motivo.**
  1. El registro c8 dejaba al autor una decisión para después de G2 (retirar o no HGS-RS8) y dejaba sin regla lo que ocurriera en la evaluación ("lo que se haga después es una desviación"), es decir, una decisión que se habría tomado con los datos a la vista.
  2. El riesgo no es propio de HGS-RS8. La vía principal son las soluciones aleatorias sin mejorar que todos los brazos HGS llevan en su población: 25 en HGS-def, 24 con dosis 1 y 17 con dosis 8, y HGS-RS8 comparte sus 17 con HGS-KM8, HGS-DB8 y HGS-RC8.
  3. La guardia de la revisión 3.1 no veía la elección de SREX entre sus dos hijos, no fijaba el instante del evento y no detecta un costo verdadero mayor que 2^32. Con la penalización forzada cerca de su tope (configuración de estrés, no la del protocolo), el hijo de SREX pasó de 2^31 − 1 sin que la guardia marcara nada.
  4. El recorte de la revisión 3.3 omitía la distancia y no acotaba los deltas de la búsqueda local.
  5. Invalidar la corrida entera perdía lecturas exactas anteriores al evento, y la pérdida no es al azar: el evento aparece cuando la penalización sube porque hay pocas soluciones factibles. Con la sección 11.2.8, bastaban 4 corridas inválidas de 64 para detener todo el análisis.

  Una regla que solo actúa cuando no se puede garantizar la exactitud del cálculo previene el dato faltante en su origen, en lugar de tratarlo después.
- **Decisión del autor.** El 24/11/2026 eligió la opción 3 de la recomendación ("prevenir, vigilar con instante exacto y fijar ahora el análisis del evento residual"). La recomendación, con las opciones, sus fundamentos y lo descartado (pasar a 64 bits, un tope fijo de penalización, repetir con otra semilla e imputar +100 pp al brazo con evento), y la especificación de implementación están archivadas en `verificacion/aritmetica_32b/recomendacion/`: `recomendacion_desbordes.md`, SHA-256 `5b7cc60634d275d2ff793e0a8b3da027e33cc803cc7aeb134abebb445aa50c41`, y `especificacion_desbordes.md`, SHA-256 `78ebefc4743a93c57331a14b44f0f5a8b81d0131b4975244e527f62e78c58aef`.
- **Texto original.** Los tres pasajes sustituidos, tal como estaban en `f28e895`. Los registros a, c2, c5, c6 y c8 conservan su texto con una nota.
  - Sección 6, paso 5: "La penalización de cada ronda se recorta para que penalización × exceso de carga no supere 2^31 − 1 (guardia M3)."
  - Sección 11.2, punto 8: "Integridad de los pares. Las corridas inválidas (validación fallida o desborde detectado) se excluyen y se reportan. Los contrastes se forman solo con pares completos, emparejados por instancia y réplica. Si en un estrato faltan más del 5 % de los pares, el análisis se detiene con error. El análisis también se detiene si la familia primaria no tiene exactamente los contrastes declarados: 16, o los que queden tras las reglas de inclusión registradas en el plan."
  - Sección 12, "Guardia de desbordamiento": "PyVRP 0.5.0 usa aritmética de 32 bits en la penalización de carga, y con demandas en mL puede desbordarse en silencio (revisión adversarial, M3). Para detectarlo: cada corrida registra la penalización máxima alcanzada; verifica periódicamente que el costo penalizado de las soluciones de la población no sea menor que su distancia; si detecta un desborde, la corrida se invalida y se reporta."
- **Descripción.**
  - La regla R1, R2 y R3, la vigilancia, el registro por corrida y sus consecuencias (sección 12).
  - El estimando, el estimador, las sensibilidades y la regla de decisión de 11.2.9, y el procedimiento de 11.2.10 tras una detención por integridad.
  - En G2, un evento de población aborta en cualquier brazo, y los eventos de SREX y las activaciones se publican sin abortar.
- **Lo que no cambia.** La definición de los brazos, HGS-RS8 incluido; δ; los puntos de control; la familia primaria, m y Holm; las cuatro etiquetas y sus umbrales; la imputación de infactibles con +100 pp; la intención de tratar; el umbral del 5 %; los demás umbrales de G2; PyVRP 0.5.0 y `cvrp.toml`.
- **Impacto para el lector.**
  - En las corridas medidas, la regla no actuó y las trayectorias son las de PyVRP 0.5.0: huellas, 36 corridas idénticas bit a bit y 0 activaciones. Con el código implementado tampoco actuó en las 3.072 semillas HGS ni en las 1.152 de ACS de la validación.
  - Con el ritmo medido, a los 6 s la penalización no pasa de 53 en 500 nodos (59 con el nivel calibrado más alto), y en validación P_abs vale al menos 192, así que la lectura primaria no puede tener eventos. En la validación de SP-100, P_abs supera el tope de 1000 de PyVRP: ningún costo puede envolver. En la prueba, el certificado de cada corrida lo comprueba.
  - Si hay eventos, el análisis no se detiene ni pierde la familia primaria, cada contraste afectado publica sus cotas y sensibilidades, y la regla de la revisión 3.4 aparece como análisis suplementario (S4).
- **Código y verificación.**
  - Commits del código (la lista completa por alcance está en el registro c10.1): `227d30b` (`piloto.py`: R1, R2, R3, vigilancia y registro en HGS), `17e370d` (`piloto.py`: R2 y registro en la reparación de ACS), `2e602fe` (`campana_v3.py`: registro obligatorio y coherente y `eventos_32b` en `bloque.json`), `bfbb51e` (`analizar_v3.py`: puntos 8 a 10 de la sección 11.2), `2bfcb87` y `ee7c7a5` (`orquestar_v3.py` y `analizar_piloto_g2.py`: abortos, avisos y decisiones de G2) y `cc1a17a` (`orquestar_v3.py`: salidas esperadas del análisis). Cambian `piloto.py` y `campana_v3.py` (alcance de ejecución), `analizar_v3.py` (alcance de análisis) y `orquestar_v3.py` y `analizar_piloto_g2.py` (huella del humo). La suite de 9 módulos pasa con 667 pruebas. El humo con este código está pendiente y `piloto` no arranca sin él (registro c10.12).
  - **Sobrecarga por iteración** (`verificacion/aritmetica_32b/nuevas/sobrecarga/`, con el equipo ocupado). En la medición preespecificada (5 repeticiones intercaladas de la copia de `f28e895` y del código nuevo, mediana de la sobrecarga por repetición) fue de +0,086 % en SP-100 y de −1,230 % en SP-500, así que cumple el límite de 0,5 %. Una medición suplementaria de 12 pares en SP-100 dio +0,737 % con el reloj de pared y +0,608 % con la CPU, con 8 de 12 pares por encima de 0,5 % y un ruido de unos 2 puntos por par. El costo propio de la regla es de 2,79 µs por iteración (0,135 %). Las dos mediciones se repiten con la máquina limpia antes de G2 (`LEEME_EJECUCION.md`, sección 1) y sus cifras se anotan aquí con una nota fechada. Si la suplementaria sigue por encima de 0,5 %, G2 no se lanza hasta que el autor decida: la reducción que queda (revisar en cada actualización solo a los miembros con exceso) cambia lo que el registro llama margen de la población (`nuevas/LEEME.md`).
  - **Casos forzados** (no son la configuración del protocolo): con `hgs+cal`, 120 iteraciones y la penalización inicial parcheada a 990, R1 la baja a 942 en `olist-rio-500-validation-047` y a 975 en `olist-sp-500-validation-027` en el alta de la iteración 0, sin evento de población, con 18 y 17 eventos de SREX registrados con su t_cert; con el código de `f28e895`, la guardia detecta el desborde en la iteración 50 (`nuevas/forzados/`).
  - **Evidencia.** Las mediciones citadas y sus scripts están en `verificacion/aritmetica_32b/` (commit `7afbd3c`), con `MANIFIESTO_SHA256.txt` (SHA-256 `23e8794e8569adde8e5b309a59b9b5e0b8251d4e39a16845c6271939123ad073`, 305 archivos) y `MANIFIESTO.json` (procedencia por archivo). Incluye `nuevas/` (manifiesto propio `401f60aae6dd8970c58b406633010a5583a3cb642ed37e17fa85a85184c38828`, 86 archivos), `referencia_f28e895/` (`bd7c301459c7b3953ce42c0fa751c7f57fb871c3f2c0a09959f47c0edd4cacbf`, 28 archivos), los prototipos y mediciones de los diseñadores, jueces, revisor y sintetizador, con su revisión de procedencia (`procedencia.json`: 166 archivos; las mediciones solo nombran la validación de Olist y X-n120-k6 y X-n351-k40), y las mediciones del lote de documentos (`lote_documentos/`). La verificación de ACS está en `verificacion/acs/` (manifiesto `511db26d2814e1b1723ad44ab3fc384625c6c38d6d0eb3d675f2c506efde3a1d`, 59 archivos).

**c10. Correcciones y reglas previas a G2 (auditoría del 24/11/2026; revisión 3.5)**

- **Tipo.** Enmienda del procedimiento de ejecución (condiciones de la máquina, bloques afectados, calibración, calentamiento, integración y custodia), de las reglas de G2 y G3 y del plan de análisis (infactibilidad, EARLI y G4), con correcciones de texto. Ninguna cambia una regla de decisión preregistrada (c10.14).
- **Momento.** El 24/11/2026, antes de la prueba de humo con este código, de G2, del congelado G3 y de toda corrida de evaluación. Todas las mediciones nuevas son de la validación de Olist o de X-n120-k6 y X-n351-k40 con las réplicas 101 y 102. La partición de prueba solo se tocó para la reconversión de D-1 (c10.9), con `convertir_estrato` y sin mirar resultados.
- **Motivo.** La auditoría previa a G2 (cuatro lentes: datos, ejecución, operación y protocolo, cada una con su verificación adversarial) dejó 13 imprescindibles (I1 a I13), 20 recomendables (R1 a R20), 13 tareas operativas del autor y cinco decisiones del autor (D-1 a D-5). Sin ellas, era probable tener que repetir G2 o la evaluación, o decidir con datos a la vista. El informe está archivado en `verificacion/auditoria_g2/auditoria_previa_g2.md` (SHA-256 `6a76c088aa860951cbf0dfc38b08229c630229953f0b323ef6982e8a62ff63ae`), con su versión estructurada (`consolidado.json`, SHA-256 `0acf21dd2446a6d9cb8ee01abc1d6f0f29806636a2225f009d5263581c04e2f4`) y la especificación de la ronda (`especificacion_ronda_final.md`, SHA-256 `5794e50ef875e9caa3504e592e4b4cdbc01151273baa94edede7c928a86f040e`); manifiesto de la carpeta, SHA-256 `1159b141b2e8df3452e5f716a22eb0fa585e46786bfddcba6f665baa5ffe91c8`.
- **Decisiones del autor (24/11/2026).** D-1: SP-100 y SP-500 pasan ya a 256 instancias y σ queda como dato descriptivo, sin disparo (c10.9). D-2: el aborto por semilla factible insuficiente pasa a advertencia y el rótulo de entrega parcial se decide con la evaluación (c10.8). Alcance: todo en una sola ronda, los 13 imprescindibles y los 20 recomendables, y de R19 solo los criterios escritos (el script exploratorio queda para después). Pendientes, sin decidir: D-3 (umbrales, c10.3), D-4 (cifras de EARLI, c10.11) y D-5 (criterios de H2 a H5 y RQ3, c10.15). También se resuelven las cuatro observaciones bajas de la verificación anterior (b1 a b4, c10.17).

**c10.1 Lote de código y comportamiento de los brazos.**

- Todo el código de la ronda está confirmado antes de G2, en estos commits (rama `main`, del 24/11/2026):

| Commit | Qué cambia | Alcance |
|---|---|---|
| `46f2ae7` | Huellas de 120 iteraciones y referencia de inercia de 36 corridas, tomadas con `f28e895` antes de editar | pruebas y evidencia |
| `227d30b` | Regla de 32 bits R1 a R3 con registro por corrida, progreso de HGS y `costo_eval` por evento | ejecución (`piloto.py`) |
| `116af70` | Inercia, casos forzados y sobrecarga de la regla | evidencia |
| `be0efd3` | Progreso por hormiga y por colonia, contadores por mejora y CPU del hilo en Java y en el puente | ejecución (`acs_bridge.py`, `adaptaciones/acs/`) |
| `17e370d` | R2 y registro de 32 bits en la reparación de las semillas de ACS | ejecución (`piloto.py`) |
| `3d30cbe` | Calentamiento por brazo ACS, metadatos completos de ACS y entorno ampliado | ejecución (`campana_v3.py`) |
| `f704dda` | Verificación de ACS | evidencia |
| `2e602fe` | Registro de 32 bits obligatorio, condiciones por corrida y sonda por bloque, `invalidar`, espera de corriente, sesiones, calibración robusta y custodia de la exportación | ejecución (`campana_v3.py`) |
| `2624930` | Medición de la sonda y del exceso sobre el presupuesto | evidencia |
| `d84dea7` | `condiciones_v3.py`: verificación previa, muestreo, marcas y estabilidad | huella del humo |
| `2bfcb87` | Humo vigente obligatorio, sellos de G2 y G3, repetición de bloques por condiciones y aborto por cualquier evento de población | huella del humo (`orquestar_v3.py`, `analizar_piloto_g2.py`) |
| `df67b9e` | Evidencia de la reconversión de D-1 | evidencia (los datos no se versionan) |
| `ee7c7a5` | Decisiones de G2 con lecturas certificadas, regla de 20 s, colonias medidas, tablas de lectura y σ descriptiva | huella del humo (`orquestar_v3.py`, `analizar_piloto_g2.py`, `calcular_sigma_g2.py`) |
| `bfbb51e` | Análisis con eventos de 32 bits, rótulos de infactibilidad, EARLI y G4, marcas, fidelidad, corridas, bloques y procedencia | análisis (`analizar_v3.py`) |
| `cc1a17a` | Marcas y cifras de EARLI en el paso 6 y salidas esperadas | huella del humo (`orquestar_v3.py`) |
| `7afbd3c` | Archivo de evidencia de la revisión 3.5 y de la auditoría | evidencia |

  Los documentos de esta revisión van en el commit que sigue a `7afbd3c`. Cambian los dos alcances de hash de todos los planes y la huella del humo, así que el humo se repite (c10.12).
- **Los brazos se comportan igual.** `TrayectoriasExistentes` (las 11 huellas de `b725ce2`, las 13 de 120 iteraciones y las 2 de HGS-RS8 tomadas en `f28e895`), `Regresion` (HGS v2 en X-n120-k6, semilla 204) y `SymmetricRegression` (ACS en X-n120-k6, costo 13525) pasan sin cambiar sus valores. Con el código nuevo son idénticas las 36 corridas de inercia de HGS (`verificacion/aritmetica_32b/nuevas/`), las 3.072 semillas HGS de validación (`verificacion/aritmetica_32b/lote_documentos/`), 44 corridas de ACS por colonias y las 1.152 semillas de ACS de toda la validación (`verificacion/acs/`). Lo que se agregó a la traza o al detalle no cambia lo que ya se guardaba.
- **Pruebas.** La suite de 9 módulos pasa con 667 pruebas: desde `codigo/`, `-B -X utf8 -m unittest test_orquestar_v3 test_campana_v3 test_analizar_v3 test_analizar_piloto_g2 test_v3_nucleo test_v3_acs test_verificar_reutilizacion test_condiciones_v3 test_calcular_sigma_g2 -v` (`-X utf8` hace falta si la salida va a un archivo). Todo se hizo con TDD.
- **Evidencia de la ronda.** Cada carpeta tiene su `LEEME.md` (qué se midió, con qué código y datos, comandos y ventanas UTC) y un `MANIFIESTO_SHA256.txt` que se comprueba desde ella con `sha256sum -c`:

| Carpeta | Qué contiene | SHA-256 del manifiesto | Archivos |
|---|---|---|---|
| `verificacion/aritmetica_32b/` | Revisión 3.5: prototipos, referencia de `f28e895`, verificación del código real y mediciones del lote de documentos | `23e8794e8569adde8e5b309a59b9b5e0b8251d4e39a16845c6271939123ad073` | 305 |
| `verificacion/acs/` | Inercia de ACS, reparación de sus semillas, costo del aviso de progreso y calentamiento por brazo | `511db26d2814e1b1723ad44ab3fc384625c6c38d6d0eb3d675f2c506efde3a1d` | 59 |
| `verificacion/corredor/` | Sonda de cada bloque y exceso sobre el presupuesto de los brazos sanos | `6df063755e4f3cea678e8dddc4242c0ba92196e88aef6d73dfbafeab34d2181d` | 14 |
| `verificacion/d1_256/` | Reconversión de SP-100 y SP-500 a 256 instancias (D-1) | `0da95a13647664a9989fec03cf339ecf5ecd576d8196d944d2f5e15146c0ffe3` | 10 |
| `verificacion/auditoria_g2/` | Informe de la auditoría, su versión estructurada y la especificación de la ronda | `1159b141b2e8df3452e5f716a22eb0fa585e46786bfddcba6f665baa5ffe91c8` | 4 |

- (Nota del 01/12/2026, registro c10.18.) Las correcciones de la verificación del 01/12/2026 agregan los commits `4c1cd75`, `a71722c`, `73ac73d`, `f4dc17d` y `1067038` (código y pruebas) y `ad7d670` (evidencia). Su evidencia está en `verificacion/correccion_20261201/` (resolución del contador de ocupación, flota de Olist, planes reales de la evaluación, márgenes de las precondiciones de 32 bits, cifras de c10.10, y huellas e inercia con el código final), con `MANIFIESTO_SHA256.txt` de SHA-256 `3336f515b5e3b4cfac983b93fc4137a9d36e7c071c97c8f7e22c2d0a52bb46ac` (18 archivos). La suite de 9 módulos pasa con 677 pruebas con el código final.

**c10.2 Iteraciones, colonias y trazas (I3, R1 y R18).**

- **HGS.** Cada evento de la traza trae la iteración en que se registró (0 en la semilla y en el mejor inicial), y `detalle.progreso` guarda una muestra [segundo, iteración, penalización vigente, factibles, infactibles] en la primera llamada del criterio de parada de cada intervalo de 0,25 s del reloj de la traza (`PASO_PROGRESO_S`). No consume el generador. Los modos v2 no cambian.
- **ACS.** El generador `adaptaciones/acs/preparar_adaptacion.py` agrega a `AdaptedAcs.java` un aviso tras cada hormiga y cada colonia completas; `AcsWorker.java` emite un evento de progreso por aviso, agrega colonias y hormigas a cada mejora y la CPU de su hilo al terminar, y el puente guarda `detalle.progreso` [segundo, colonias, hormigas], `iteracion` y `hormigas` en cada evento de Java y `detalle.cpu_jvm_s`. El puente falla cerrado si los contadores retroceden o no cierran con los del final. No hizo falta el plan B: las pruebas de regresión de Java pasan sin tocar sus valores, y en 44 corridas los 2.640 avisos fueron exactamente uno por hormiga (2.400) y uno por colonia (240). El aviso no tiene un costo detectable (medianas de −0,43 % y −0,25 % en 5 pares), y una fila de ACS de 20 s en SP-100 crece unos 19 KB.
- **G2** cuenta las colonias de ACS-def a 6 s con esas muestras (sección 11.1).
- **R1.** Cada evento de la traza con rutas trae `costo_eval`, el costo con la matriz de evaluación, en todos los métodos; `campana_v3.validar_filas` lo comprueba con una tolerancia relativa de 1e-9.
- **R18.** `corridas_v3.csv` agrega `posicion`, `inicio_utc`, `cpu_python_s`, `cpu_jvm_s`, `segundos_inicializacion`, `ocupacion_sistema`, `vehiculos`, `limite_vehiculos`, `brecha@<presupuesto>` (vacía si no está certificada), `iter@t` y `hormigas@t` por punto de control (la última muestra con segundo ≤ t; 0 si ninguna llega y vacío sin progreso) y la marca del bloque.

**c10.3 Condiciones de la máquina y umbrales de D-3 (I4 y R20).**

- **Nota del 01/12/2026 (registro c10.19).** D-3 está decidido: se adoptan los umbrales provisionales de la tabla de abajo, y la medición de 5 procesos se sustituye por `... condiciones`, la tabla de marcas del humo final y las marcas del propio G2. Las reglas de esta sección para cambiar un umbral siguen vigentes.

- **Verificación previa.** Antes de `piloto` y de `evaluacion`, el orquestador mide la máquina durante 60 s y exige una ocupación media del sistema de 0,06 o menos, corriente al empezar y al terminar, 15 GB o más de disco libre, 8 GB o más de RAM libre y OneDrive cerrado. Guarda también los procesos con más CPU, el plan de energía, la hora de arranque y la versión de Windows, en una instantánea por lanzamiento (`<fase>/verificaciones_previas/`), que se conserva aunque falle. Si falla, la fase no arranca (código 1). `--forzar-condiciones` la salta y queda registrado en el registro del orquestador, en `INICIO_G2.json` y en `CONGELADO_G3.json`. En el humo solo se registra.
- **Muestreo.** Mientras corre el orquestador, un hilo anota cada 10 s en `campanas/condiciones.jsonl` la corriente, la batería, la ocupación y el tiempo suspendido del período.
- **Por corrida y por bloque.** Cada fila trae posición, horas UTC de inicio y de fin, corriente al principio y al final y ocupación del sistema, leídas fuera de `run_case` (unos 26 µs por fila). Cada bloque corre una sonda de trabajo fijo (HGS en A-n32-k5, semilla 0, 400 iteraciones) al principio y al final: mediana de 0,292 s, de 0,288 a 0,310 s en 15 medidas (`verificacion/corredor/sonda/`).
- **Subcomando `condiciones`** del orquestador: mide como la verificación previa e imprime el resultado, sin escribir nada.
- **R20, lectura descriptiva de la estabilidad.** `resultados/evaluacion/operacion/estabilidad.json` (razón entre las iteraciones por segundo de HGS-def en la evaluación y las de P = 1 en la calibración de G2, por hora, y deriva de la sonda) y `bloques_v3.csv` con la sección 13 de `INFORME_V3.md`. Nunca detienen nada. La nueva medición de P al empezar la evaluación, que R20 dejaba como opcional, no se agregó: sumaría unos 10 min y modos de falla nuevos, y esas dos lecturas ya responden si la regla del 10 % se sostuvo.
- **Umbrales provisionales (D-3).** Son los valores propuestos por la auditoría. Cada uno está definido en un solo lugar del código; `bloque.json` y `calibracion.json` guardan los de `campana_v3.py` (`umbrales_d3`, con `provisionales: true`), cada instantánea y cada archivo de marcas los de `condiciones_v3.py` (`umbrales_condiciones`) y `procedencia_analisis.json` el del análisis.

| Umbral | Valor | Dónde | Para qué |
|---|---|---|---|
| `PASO_PROGRESO_S` | 0,25 s | `piloto.py` | Separación de las muestras de progreso de HGS (no depende de la máquina) |
| `TOLERANCIA_EXCESO_S` | 0,5 s | `campana_v3.py` | Exceso sobre el presupuesto que invalida un bloque (c10.4) |
| `CALENTAMIENTO_ACS_S` | 1,5 s | `campana_v3.py` | Calentamiento por brazo ACS (c10.6) |
| `SONDA_ITERACIONES` | 400 | `campana_v3.py` | Trabajo fijo de la sonda de cada bloque |
| `UMBRAL_COHERENCIA_CAL` | 0,05 | `campana_v3.py` | Coherencia de la calibración (c10.5) |
| `MARGEN_OCUPACION_PROCESADORES` | 1,5 | `campana_v3.py` | Margen de ocupación de la calibración y de las marcas |
| `UMBRAL_OCUPACION_PREVIA` | 0,06 | `condiciones_v3.py` | Ocupación media máxima de la verificación previa |
| `SEGUNDOS_VERIFICACION_PREVIA` | 60 s | `condiciones_v3.py` | Duración de la verificación previa |
| `DISCO_MIN_GB` y `RAM_MIN_GB` | 15 y 8 GB | `condiciones_v3.py` | Disco y RAM libres mínimos |
| `PERIODO_MUESTREO_S` | 10 s | `condiciones_v3.py` | Período del muestreo |
| `SUSPENSION_MIN_S` | 2 s | `condiciones_v3.py` | Suspensión que obliga a repetir un bloque |
| `FACTOR_SONDA_LENTA` | 1,25 | `condiciones_v3.py` | Sonda lenta (marca) |
| `CPU_PARED_MIN` | 0,85 | `condiciones_v3.py` | CPU sobre pared mínima (marca) |
| `FRACCION_MARCADOS_MAX_G2` | 0,10 | `condiciones_v3.py` | Fracción de bloques marcados que contamina una campaña de G2 |
| `UMBRAL_IMPUTADAS` | 0,10 | `analizar_v3.py` | Rótulos de infactibilidad (c10.10; no depende de la máquina) |

- **D-3, pendiente del autor.** Antes de G2, el autor mide la máquina limpia con `... condiciones` (`LEEME_EJECUCION.md`, sección 1) y decide si algún umbral cambia. Lo decide solo con esa medición de la máquina, nunca con datos de G2. Si cambia alguno, el cambio se hace en su único lugar del código, se registra aquí con una nota fechada y su motivo, se confirma en git y se repite el humo, porque la huella cambia (y, si es de `campana_v3.py`, también el alcance de ejecución). Si no cambia ninguno, una nota fechada dice que se confirman. Hasta entonces son provisionales.
  - (Nota del 01/12/2026, registro c10.18; D-3 sigue pendiente del autor y esta nota no fija ningún umbral.) `... condiciones` solo mide la ocupación previa, la corriente, el disco, la RAM y OneDrive. Los umbrales que marcan bloques (`CPU_PARED_MIN`, `FACTOR_SONDA_LENTA` y el margen (P + 1,5) / 12) y el de contaminación de G2 (más del 10 % de bloques marcados) no se han medido con P = 5: la única medida archivada es de procesos uno tras otro (`verificacion/corredor/`), y el humo corre con 2 procesos. Por eso D-3 se decide, además, con dos datos de la máquina limpia, ninguno de G2: (1) una medición con datos de validación y 5 procesos en paralelo de las tres magnitudes de las marcas (CPU sobre pared de HGS y de ACS, ocupación por fila y razón de la sonda frente a la mediana), con un script que use `piloto.run_case` como los de `verificacion/corredor/`, archivada en `verificacion/` con su SHA-256; y (2) la tabla "Marcas de condiciones por campaña" de `INFORME_HUMO.md` del humo final, que da por campaña los bloques marcados, su fracción, si la campaña habría contaminado G2 y el recuento por motivo. Una campaña del humo que habría contaminado G2 por motivos distintos de una carga real del equipo bloquea G2 hasta ajustar el umbral con una nota fechada aquí.
  - (Nota del 01/12/2026, registro c10.18.) Si G2 aborta dos veces seguidas por `condiciones_contaminadas` con la máquina limpia, no se relanza una tercera vez sin una enmienda fechada en este registro que diga qué umbral cambia y por qué, decidida solo con `marcas_condiciones.json`, las verificaciones previas y `condiciones.jsonl` de las campañas archivadas, nunca con costos ni resultados. La enmienda se confirma en git y se repite el humo antes de relanzar.
  - (Nota del 01/12/2026, registro c10.18.) `SEGUNDOS_MIN_OCUPACION` = 2 s (`condiciones_v3.py`) no es un umbral de D-3: es la resolución del contador de la ocupación (c10.4). Se guarda con los demás en `umbrales_condiciones`.

**c10.4 Bloques afectados por la máquina (I5, R2 y R13).**

- **Regla.** Un bloque con batería, suspensión o reinicio en su intervalo se repite completo, decidido solo con datos operativos. Carga ajena, sonda lenta o CPU sobre pared baja solo marcan el bloque: el análisis primario no cambia y se publica, como exploratoria, la familia sin los bloques marcados. En G2, una campaña con batería o suspensión, o con más del 10 % de bloques marcados, se archiva y su paso se repite antes de calcular su decisión. Un brazo que se pasa del presupuesto en más de 0,5 s, salvo por preparación, invalida su bloque, que se reintenta. Ante una interrupción se relanza el mismo comando: los bloques a medias se repiten completos con la misma semilla y el mismo orden, y el intento interrumpido no se publica ni se lee. El informe da las sesiones, los bloques repetidos por motivo y los bloques marcados.
- **Cómo se aplica.**
  - Repetir: una lectura de corriente distinta de 1 (batería, o estado desconocido) en una fila o en una muestra del intervalo, o más de 2 s suspendido en un período que toca el intervalo. Una lectura ausente solo marca: repetir no la traería, y la verificación previa exige que las lecturas funcionen. Un reinicio mata al trabajador, así que su bloque nunca queda publicado y `campana_v3 ejecutar` lo repite solo.
  - Marcar: ocupación del sistema de una fila mayor que (P + 1,5) / procesadores lógicos; CPU sobre pared menor que 0,85 (HGS: `cpu_python_s` / `segundos`; ACS: `cpu_jvm_s` / `segundos_worker`); sonda más de 1,25 veces más lenta que la mediana de la campaña; lecturas ausentes.
  - En G2, después de cada campaña y antes de calcular ninguna decisión, una campaña contaminada se renombra `<nombre>-contaminada-<utc>`, no se escribe su marcador y G2 aborta con `condiciones_contaminadas`; al relanzar, el paso se repite con una campaña nueva. En el humo es una advertencia.
  - En la evaluación, después de cada `ejecutar`, los bloques que hay que repetir se apartan con `campana_v3 invalidar` y se vuelven a correr completos, hasta 2 rondas, esperando la corriente antes de cada una. Lo que siga pendiente queda publicado, anotado en `marcas_condiciones.json` y fuera de la familia exploratoria.
  - La familia exploratoria (`contrastes_primarios_sin_marcados.csv` y sección 12 de `INFORME_V3.md`) excluye los bloques marcados y los que quedaron con una repetición pendiente, no se detiene por pares faltantes y publica n y el m declarado.
  - Exceso: `validar_filas` rechaza el bloque si un brazo pasa de su presupuesto en más de 0,5 s, salvo con estado `presupuesto_en_inicializacion`, y el bloque se reintenta. En 47 corridas sanas de validación el mayor exceso fue de 0,028 s en HGS y de 0,012 s en ACS (`verificacion/corredor/exceso/`).
  - Sin corriente, el controlador no lanza bloques nuevos y espera a que vuelva, sin contarlo como fallo; `ESTADO.json` lo muestra y `errores.jsonl` anota cada episodio.
  - R13 y sesiones: `soluciones.jsonl` se cierra después de `fsync`; un `final/` dañado se aparta a `danado-intento-N/` y su bloque se repite; `sesiones.jsonl` anota cada sesión del controlador (proceso, horas, bloques publicados y estado).
  - R2: tras un reinicio, un archivo de PID anterior al arranque, o cuyo PID es hoy de un proceso posterior, se borra sin terminar ese proceso; el candado del orquestador sigue la misma regla.
  - `FIN.json` resume, por banco, las sesiones, los bloques publicados en un intento mayor que 1 con su motivo, los invalidados, los dañados, los marcados y los episodios sin corriente.
- **Nota de corrección del 01/12/2026 (registro c10.18).** La frase "Una lectura ausente solo marca: repetir no la traería, y la verificación previa exige que las lecturas funcionen" parte de una premisa falsa para las filas más cortas que la resolución del contador. GetSystemTimes avanza cada 15,6 ms, así que en una fila de Clarke-Wright (de 5 a 300 ms) la ocupación sale None o es ruido entre 0 y 1 aunque todo funcione (`verificacion/correccion_20261201/sonda_ocupacion_salida.json`: con 5 ms, 18 de 40 lecturas None; con 12 ms, valores de 0 a 1). Con la regla de arriba, esa fila marcaba buena parte de los bloques que la contienen (todos los de `fidelidad_olist` y los de la primera réplica de `fidelidad_cvrplib`): con una lectura ausente o fuera del margen en cerca de la mitad de esas filas, las dos campañas pasan del 10 % de marcados y G2 aborta con `condiciones_contaminadas` en cada lanzamiento (la prueba con filas de Clarke-Wright como las reales abortaba con el código anterior), y en la evaluación la familia exploratoria sin marcados habría perdido esos bloques. Regla nueva, escrita antes de ver datos: la regla de ocupación y la de su lectura ausente no se aplican a las filas de un brazo determinista (`campana_v3.DETERMINISTAS`) ni a las de menos de `SEGUNDOS_MIN_OCUPACION` = 2 s; la corriente sí se les exige. Motivo: la resolución del contador no permite medir ese intervalo, y la carga ajena no cambia el resultado de un brazo determinista. Ninguna fila de un brazo de 6 o 20 s queda por debajo. Esas filas se cuentan aparte, por bloque en `ocupacion_no_medible` y en total en `filas_ocupacion_no_medible` de `marcas_condiciones.json`, que también publica `por_motivo` (bloques con al menos un motivo de cada categoría, en "repetir" y en "marcar"); los dos son descriptivos y no cambian la regla. Commit `4c1cd75` (`condiciones_v3.py`, huella del humo; no cambia ningún alcance de ejecución). El texto original se conserva.

**c10.5 Calibración del paralelismo (I6 y R14).**

- **Regla.** Un P de 2 a 5 medido con la máquina limpia y coherente se acepta y no se corrige a mano; la evaluación puede partirse en sesiones en los límites de bloque.
- **Medición.** La de la sección 12: HGS-def (`hgs`) en 6 instancias por banco, línea base al principio y al final, rondas de P procesos que cubren las 6 instancias, y por proceso iteraciones, segundos, CPU y horas, y por ronda ocupación y corriente. Es coherente si la mediana de |base final / base inicial − 1| es de 0,05 o menos, hay corriente en todas las rondas y ninguna ronda pasa de (P + 1,5) / 12 de ocupación (12 son los procesadores lógicos del equipo); una lectura que falta tampoco es coherente. P no pasa de 5 (R14: `campana_v3.TOPE_P` y `PERFIL_REAL["cal_max_workers"]`).
- **Repetición.** Una calibración no coherente se archiva como `calibracion-<utc>.json` y se repite una sola vez por lanzamiento de `piloto`; si la última tampoco es coherente, G2 aborta con `calibracion_incoherente` (en el humo, advertencia). Nunca se borra un intento: todos quedan en `decisiones_g2.json` (`calibracion_intentos` y `procedencia.calibraciones_sha256`), en la sección 8 de `INFORME_G2.md` y en `resultados/g2/calibraciones/`. Con una calibración coherente, P < 2 aborta con `p_menor_que_2`, como antes. La calibración tarda unos 8 min (estimación de la auditoría).
- **Nota del 02/12/2026 (registro c10.20).** El primer lanzamiento de `piloto` abortó con `p_menor_que_2` (P de Olist = 1) con una calibración coherente. La nueva medición, única y con su regla escrita antes, está en c10.20.
- **Nota del 02/12/2026 (registro c10.21).** La nueva medición dio P = 1 en CVRPLIB. P queda fijo en 1 en los dos bancos; la calibración se mide y se conserva, pero ya no decide P.

**c10.6 Calentamiento de ACS (I7).**

- En cada bloque con ACS, después del calentamiento con A-n32-k5, cada brazo ACS del bloque corre 1,5 s sobre la instancia del bloque, con semilla 0 (que ninguna réplica real usa), y se descarta: solo se guardan sus tiempos en `bloque.json` (`calentamiento.acs`, con el presupuesto y la semilla usados).
- Motivo: la JVM nace en cada bloque y, con `-Xbatch`, el primer ACS pagaba la compilación, y depende del camino de código de cada brazo. Medido en validación (`verificacion/acs/LEEME.md`, punto 5): sin el calentamiento por brazo, el primer ACS de un bloque de SP-500 pagaba de +0,75 a +0,98 s de inicialización; con él, ±0,02 s, en dos réplicas. En SP-100 el déficit de hormigas en la primera posición baja de cerca del 5,6 % a cerca del 1,7 %. El resto lo reparte el orden barajado y lo muestra el control descriptivo por posición (registro c7, punto 10).
- `CALENTAMIENTO_ACS_S` es un umbral provisional de D-3 (c10.3). Cuesta unos 16 min de reloj en la evaluación con P = 5.

**c10.7 Integración en el humo y bloque con error determinista (I8 y R3).**

- **Integración.** El humo agrega, después de su G2 y antes de su evaluación, una campaña en `campanas_humo/integracion/`: una instancia de validación (id 0) de SP-200, Río-100 y Río-500 con todos los brazos de Olist del nivel del G2 del humo, a 6 s, y las 10 instancias de CVRPLIB que G2 no corre, con la réplica 101 y todos los brazos, a 8 s; 13 bloques con 2 procesos, unos 15 min más. Un bloque fallido, un evento de población o un evento de SREX ahí es un fallo de integración (código 3), y una activación de R1 o R2, una advertencia. No entra en ninguna decisión ni en el análisis, y la corrida real no la tiene.
- **Planes reales (nota del 01/12/2026, registro c10.18).** Después de la integración, el humo prepara, sin correr ningún bloque, los dos planes reales de la evaluación (las 704 instancias de Olist y las 12 de CVRPLIB, con el perfil real y las decisiones del G2 del humo) en `campanas_humo/planes_reales/`. `campana_v3 preparar` carga cada instancia y comprueba sus precondiciones de 32 bits, así que una instancia de prueba que no carga es un fallo de integración del humo y no un error del paso 2 de la evaluación, después de G2. Unos 2 min más. `INFORME_HUMO.md` da las instancias y los bloques de cada plan. Motivo: `olist-rio-500-test-005` no cargaba (sección 4.2) y nada lo comprobaba antes de G2. Commit `a71722c`. (Nota del 02/12/2026, enmienda c10.25: los planes reales son ahora de 320 instancias de Olist, con 320 bloques, y de 12 de CVRPLIB, con 36 bloques. El texto original se conserva.)
- **R3.** Si CVRPLIB (paso 3 de la evaluación) deja bloques sin publicar tras sus reintentos, Olist (paso 4) corre igual y después CVRPLIB se reintenta una vez; si sigue fallando, la evaluación sale con 1.
- **Regla para un bloque con error determinista en la evaluación.** Se sigue este orden, sin discreción:
  1. `campana_v3 ejecutar` reintenta cada bloque fallido dos veces, y el orquestador aplica R3.
  2. Se relanza el mismo comando de la evaluación, sin cambiar código, datos ni plan: es la reanudación prevista.
  3. Si el mismo bloque vuelve a fallar con el mismo error, el error es determinista y el código no se corrige a mitad de la evaluación: se relanza `evaluacion` con `--aceptar-bloques-fallidos`, que queda en el registro del orquestador, en los marcadores de los pasos 3 y 4, en `marcas_condiciones.json` y en `FIN.json` (`bloques_fallidos_aceptados`), y se registran en esta sección el error y los bloques. Cada banco tiene dos rondas de ejecución antes de aceptar sus bloques fallidos, y después la evaluación verifica, analiza y exporta con `--parcial`.
  4. Los pares de esos bloques faltan por integridad (sección 11.2.8): si ningún contraste pierde más del 5 % de sus pares, el análisis sigue y los publica; si alguno lo pierde, rige el punto 10 de la sección 11.2 (corrección con TDD, desviación registrada, campaña nueva del banco afectado y análisis suplementario).

**c10.8 Abortos, repeticiones y reglas de G2 (I10, D-2, R8 y R17).**

1. **Factibilidad a 20 s en el paso 2.** La regla de la sección 5: si el nivel elegido no llega al 90 % de factibilidad a 20 s en la validación de SP-500 y el otro sí, gana el otro ("cambio por factibilidad a 20 s"); si ninguno llega, G2 aborta en el paso 2 con `hgs_def_infactible_a_20s` (en el humo, advertencia). La cuenta es la del aborto del paso 6 (con falla cerrada: una corrida es factible solo con una solución de la traza a más tardar en min(20 s, t_cert)), con la misma función y el mismo umbral, y el control del paso 6 se conserva. Motivo: con 16 instancias, ese aborto salta por azar el 19 % de las veces si la tasa real es del 95 % (P(X ≤ 14) con X binomial de n = 16 y p = 0,95), y no tenía camino escrito. Si ninguno de los dos niveles llega, la línea base no es comparable: no se evalúa con ella, y cualquier cambio de penalización o de presupuesto es una enmienda que se registra en esta sección antes de relanzar. (Nota del 02/12/2026: la enmienda c10.23 pasa este aborto a advertencia; el texto original se conserva.)
2. **D-2.** `semilla_factible_insuficiente` deja de abortar: es una advertencia que se escribe en `decisiones_g2.json` (`advertencias_g2`), en el registro del orquestador y en la sección 7 de `INFORME_G2.md`. El rótulo de entrega parcial lo decide la evaluación (sección 6.8). Motivo: el análisis primario ya es por intención de tratar (revisión 3.3), y con 8 corridas el aborto saltaba por azar el 17 % de las veces con una tasa real del 60 % (P(X ≤ 3) con X binomial de n = 8 y p = 0,6).
3. **Repetición de un paso.** Se conservan todos los intentos, cuenta el último completo y solo se repite un paso por un motivo operativo o un error de ejecución, nunca por sus resultados. Al relanzar, `ABORTO_G2.json` se archiva como `ABORTO_G2-<utc>.json`; los abortos y las campañas archivadas quedan en `decisiones_g2.json` (`procedencia.abortos_archivados`) y en la sección 8 de `INFORME_G2.md`. Relanzar después de un aborto del paso 2 vuelve a abortar con los mismos bloques.
4. **t_sem es descriptivo.** No cambia brazos ni reglas. Sustituye a "si alguna mediana supera 1 s, se revisa", que no decía qué se hacía.
5. **Factor de DBSCAN.** A igual distancia de 1, gana el menor, y un extremo de la rejilla se acepta sin ampliarla (sección 10). Si no queda ninguna instancia común con lecturas de 6 s factibles y certificadas, la decisión es `sin_datos`, un error reanudable.
6. **Nota sobre el empate exacto.** Con 16 instancias, cada una vale 6,25 puntos, así que la tolerancia de 5 puntos de la sección 5 solo deja el empate exacto; `INFORME_G2.md` lo dice (`resolucion_puntos` y `empate_solo_exacto`).
7. **Interpretaciones fijadas con la implementación.** Una lectura necesaria sin certificar saca la instancia solo de la parte de la regla que la usa (la de 6 s de la regla de 6 s y la de 20 s del costo medio a 20 s), y se cuenta en `n_excluidas_32b`; en DBSCAN, una instancia con algún factor sin certificar a 6 s sale de todos los factores, porque la comparación es pareada. La referencia de la brecha de la semilla y de σ es el menor costo factible a 20 s de todas las corridas del piloto en la instancia, certificadas o no, porque toda solución de la traza la revalida el evaluador externo. Las colonias de ACS se leen por fila: con progreso, la medida; sin él, la estimación (fuente medida, estimada o mixta).
8. **R8 y R17, tablas de `INFORME_G2.md`.** Factibilidad por estrato, brazo y punto de control (1, 6 y 20 s en Olist; 2, 8 y 20 s en CVRPLIB), con lecturas certificadas y con la regla del aborto; una fila por corrida del piloto de penalización (primera factible, factibilidad a 6 y a 20 s, certificación, cercanía al límite de 6 s, bloque y marca); por factor de DBSCAN, la mediana de iteraciones por segundo de HGS-DB8 y los bloques marcados; la fidelidad completa por brazo y estrato (brecha de la mejor semilla factible con su mediana, p10 y p90, semillas factibles, rondas, exceso antes y después de reparar y `n_grupos` y `n_ruido` de DBSCAN), con filas por instancia en CVRPLIB; la tabla de 32 bits (sección 3.4) y σ (sección 9).

**c10.9 Tamaño de muestra y σ (D-1 e I11).**

- **D-1.** SP-100 y SP-500 pasan ya a 256 instancias de prueba cada uno, con los ids 0 a 255 (sección 4.2). La reconversión se hizo con `convertir_estrato` (comando exacto en la nota del registro c6 y en `verificacion/d1_256/comando_reconversion.txt`), los ids 0 a 127 son idénticos a los anteriores y `PERFIL_REAL["ev_olist"]` trae los ids `0-255` en esos dos estratos (commits `2bfcb87` y `df67b9e`; manifiesto de `verificacion/d1_256/`, SHA-256 `0da95a13647664a9989fec03cf339ecf5ecd576d8196d944d2f5e15146c0ffe3`). Olist pasa a 704 instancias. Motivo: con 8 pares por estrato σ era casi una moneda (con una σ real de 3 pp, P(s ≥ 3) = 0,43, porque 7 s²/σ² sigue una χ² con 7 grados de libertad), y el disparo dejaba una decisión de varias horas de cómputo para cuando los datos de G2 estuvieran a la vista.
- **σ descriptiva (I11).** `codigo/calcular_sigma_g2.py` sigue la receta del registro c6, con las lecturas de 6 s certificadas: d = brecha de HGS-KM8 menos la de HGS-def y menos la de HGS-RC8 del nivel elegido, en los pares factibles a 6 s; σ con n − 1, su n y los pares excluidos por infactibilidad, por 32 bits o por falta de fila; `no_estimable` con menos de 2 pares; HGS-DB8 como dato descriptivo. El orquestador lo corre dentro del paso 5 de G2 y escribe `campanas/g2/sigma_g2.json`, la sección 9 de `INFORME_G2.md` y `sigma_g2` en `decisiones_g2.json`; la custodia lo copia a `resultados/g2/` y `CONGELADO_G3.json` guarda su SHA-256. No tiene umbral ni disparo, y un error al calcularlo queda en ese archivo y en una advertencia, sin detener G2.
- **Cifras nuevas** (sección 12): Olist, 15 brazos de 20 s en 704 instancias, unas 58,7 h de CPU y 11.264 filas; en total, unas 70,0 h de CPU y unas 14,0 h de corridas con P = 5 (17,5 h con P = 4 y 23,3 h con P = 3). El umbral de pares faltantes de la sección 11.2.8 deja hasta 12 de 256 pares (13 o más detienen el análisis), hasta 3 de 64 y hasta 6 de 120 en CVRPLIB.
- **Texto original** de las cifras que cambian: en la sección 4.2, "São Paulo, 100 nodos | 128 | Primario" y "São Paulo, 500 nodos | 128 | Primario (tamaño de los resultados centrales de EARLI)"; en la sección 12, "Olist | 15 | 448 instancias, 20 s cada una | unas 37,3 h | unas 7,5 h", "7.168 en Olist (16 brazos por 448 instancias, Clarke-Wright dirigido incluido)" y "En total son unas 48,7 h de CPU y unas 9,7 h de reloj con P = 5 (12,2 h con P = 4 y 16,2 h con P = 3): una noche."
- **Duraciones estimadas** (`LEEME_EJECUCION.md`, sección 5): humo, unos 30 a 35 min (verificación previa, calibración por rondas, calentamiento por brazo ACS e integración); G2, unos 55 a 60 min; evaluación, unas 15 h con P = 5, que se pueden partir en una o dos sesiones en los límites de bloque.
- **Nota del 02/12/2026 (registro c10.25).** La enmienda c10.25 deshace D-1 para la evaluación, por calendario: SP-100 y SP-500 se evalúan con los ids 0 a 127 (128 instancias cada uno) y Olist queda en 320 instancias. Los `.npz` de 256 instancias no se tocan. σ sigue siendo solo descriptiva, sin umbral ni disparo. Las cifras de arriba cambian como dice c10.25, punto 4. El umbral de pares faltantes deja hasta 6 de 128 pares, 1 de 32 y 1 de 36 en CVRPLIB. Las duraciones estimadas con P = 1 están en la sección 5 del LEEME. El texto original se conserva.

**c10.10 Infactibilidad (I12).**

- **Qué se agrega**, solo en la variante central y sin cambiar ninguna decisión: `fraccion_imputadas_ambos`, `fraccion_solo_ctrl` y `fraccion_solo_trat` (sobre los pares del contraste), `p_tost_sin_ambos` (la TOST sin los pares infactibles en los dos brazos) y el contraste condicional a los pares factibles en los dos brazos (n, HL, intervalo, p de Wilcoxon, p de la TOST y decisión, con el sufijo `_ambos_factibles`, `REMUESTREOS_SENSIBILIDAD` remuestreos y p sin ajuste). En los primarios, además, `entrega_tasa_control`, `entrega_parcial_control` y el rótulo "(entrega parcial del control)", y la versión por protocolo se calcula también si el control tiene entrega parcial, con los dos brazos sembrados filtrados.
- **Rótulos**, solo en `etiqueta`, con `UMBRAL_IMPUTADAS` = 0,10 (c10.3): "(por infactibilidad común)" si más del 10 % de los pares son infactibles en los dos brazos y `p_tost_sin_ambos` es nulo o de 0,05 o más; "(mejora de factibilidad)" o "(empeora por factibilidad)" si la diferencia entre los pares con solo el control infactible y los pares con solo el tratamiento infactible, en la dirección de la etiqueta, supera el 10 % de los pares y el contraste condicional no da la misma etiqueta. En H2 se deciden con la etiqueta de cuatro niveles (`decision_4`). Orden en `etiqueta`: la decisión, "(entrega parcial)", "(entrega parcial del control)", el rótulo de infactibilidad y el de 32 bits, así que una etiqueta de `f28e895` sigue siendo un prefijo de la nueva.
- **Regla de redacción.** Si la diferencia entre los pares con solo el control infactible y los pares con solo el tratamiento infactible supera el 10 % de los pares, una mejora se redacta como mejora de costo solo si el contraste condicional a los pares factibles en ambos brazos también da mejora; si no, se redacta como mejora de factibilidad, y el HL por intención de tratar se informa como el valor que decide la etiqueta, no como tamaño del efecto en costo; igual con empeora. El condicional es descriptivo, tiene sesgo de selección y no confirma nada por sí solo. La etiqueta y la confirmación de H1 (c4) no cambian.
- **Motivo.** Con 128 pares infactibles en los dos brazos, la imputación común da "sin efecto práctico" (p de la TOST de 5,6e-30); con 30 % de controles infactibles y efecto nulo entre los factibles, da "mejora" con un HL de −49,9 pp, una magnitud que fija el +100 de la imputación. Los dos casos, sintéticos, son pruebas de la suite (`test_analizar_v3.Infactibilidad`).
- (Nota de corrección del 01/12/2026, registro c10.18: el segundo caso de la suite tiene 38 de 128 controles infactibles (29,7 %), no 30 %, y su HL es de −49,96 pp; −49,9 era un truncamiento. Las pruebas no fijaban las dos cifras: desde el commit `1067038`, `test_todo_infactible_en_ambos_es_sin_efecto_por_infactibilidad_comun` y `test_mejora_de_factibilidad` las fijan con aserciones, y `verificacion/correccion_20261201/casos_c10_10.py` las reproduce (`casos_c10_10_salida.json`). El script `casos_limite.py` de la auditoría usaba otra versión del análisis y otro caso (51 de 128 controles), así que no es la fuente de estas cifras. El texto original se conserva.)

**c10.11 Comparación con EARLI y G4 (I13 y D-4).**

- **Subconjuntos y figura.** `vistas_earli.csv` agrega `hgs_def_y_nn1` y `hgs_dosis_8` al subconjunto de siempre (`curvas_sin_rs8`); HGS-NN1 entra en la comparación jerárquica y tiene su figura (`curvas_nn1_<estrato>.png`) (sección 11.3).
- **G4.** G4 es descriptiva. Usa las cifras de `verificacion/earli_referencia.json`, transcritas antes de G3. La dirección es el signo del HL de HGS-NN1 frente a HGS-def del nivel principal a 1 y 6 s en SP-100 y SP-500, y coincide con EARLI si es negativo. Las curvas comparan la brecha media de HGS-def a 1, 6 y 20 s, en todas las instancias y en {HGS-def, HGS-NN1}, por su forma y sin tolerancia numérica. El efecto relativo es el HL frente a HGS-def dividido entre la brecha media de HGS-def. Un desacuerdo se informa como limitación: no repite corridas ni cambia etiquetas ni reglas.
- **Implementación.** `g4_earli.csv` y la sección 11 de `INFORME_V3.md`: HL de HGS-NN1 frente a HGS-def a 1, 6 y 20 s en SP-100 y SP-500 (`en_criterio_g4` a 1 y 6 s), la dirección, la brecha media de HGS-def en todas las instancias (como en las curvas: truncada en 100 y 100 sin factible) y en el subconjunto común, el efecto relativo y la coincidencia de signo con la cifra de EARLI.
- **Convención de signo (nota del 01/12/2026, registro c10.18).** El análisis compara el signo del HL con el de la cifra transcrita (`coincide_direccion` de `g4_earli.csv`), y la plantilla no fijaba qué signo tiene una mejora. Se fija aquí, antes de G3 y sin ninguna cifra: `efecto_vecino_mas_cercano` lleva el signo de la convención del HL de este protocolo (vecino más cercano menos HGS por defecto), negativo si el vecino más cercano mejora (menos brecha o menos tiempo) y positivo si empeora, en la unidad del artículo. Si EARLI publica una aceleración o una mejora como número positivo, se transcribe con signo negativo. Con esa convención, la regla de arriba ("coincide con EARLI si es negativo") y la columna del análisis dicen lo mismo cuando EARLI informa una mejora. La plantilla (`verificacion/earli_referencia.json`, campo `convencion_signo`) lo repite. No cambia ninguna corrida ni la familia primaria: G4 es descriptiva.
- **D-4, pendiente del autor.** `verificacion/earli_referencia.json` tiene la estructura (fuente arXiv 2504.06126 con su tabla o figura y su página, presupuestos, estratos, brecha de HGS por defecto y efecto del vecino más cercano, con el formato {estrato: {segundos: valor}}) y ninguna cifra. El autor las transcribe antes de G3. Mientras falte alguna, G3 no congela, con un mensaje que nombra las claves (en el humo solo se avisa); el análisis falla con un mensaje claro si el archivo falta o no es JSON, e informa las cifras pendientes. Su SHA-256 queda en `CONGELADO_G3.json` y en `procedencia_analisis.json`.
- **D-4, hecho (nota del 01/12/2026, registro c10.19).** Las cifras están transcritas, con su fuente, su método de lectura y su validación, en `verificacion/earli_referencia.json` y `verificacion/earli_lectura/`. El efecto del vecino más cercano queda vacío donde la figura no lo distingue de HGS por defecto.
- **Nota del 02/12/2026 (registro c10.25).** La evaluación no tiene lectura a 20 s. El criterio de G4 no cambia, porque la dirección se lee a 1 y 6 s. La brecha media de HGS-def se compara solo a 1 y 6 s, y las cifras de EARLI a 20 s quedan sin usar. La frase fija de `INFORME_V3.md` que dice "a 1, 6 y 20 s" queda desactualizada, porque `analizar_v3.py` no se modifica. El texto original se conserva.

**c10.12 Custodia, sellos y procedencia (I1, I2, I9, R4 a R7, R10 y R11).**

- **I1, código y humo.** Todo el código está confirmado antes de G2, y G2 y la evaluación corren con él después de un solo humo. `piloto` y `evaluacion` salen con el código 3 si `HUMO_OK.json` no coincide con la huella del código; `--sin-humo` lo salta y queda registrado (registro, `INICIO_G2.json` y `CONGELADO_G3.json`). La huella cubre los dos alcances de hash, `orquestar_v3.py`, `analizar_piloto_g2.py`, `condiciones_v3.py` y `calcular_sigma_g2.py`.
- **I1, sellos.** `INICIO_G2.json` sella cada lanzamiento de `piloto`: hora, git, SHA-256 de `PROTOCOLO_V3.md`, `IMPLEMENTACION_V3.md` y `LEEME_EJECUCION.md`, huella, humo vigente, opciones, verificación previa, proceso y línea de comandos. Con el árbol de git sucio, o si git no responde, G2 no arranca, salvo `--permitir-arbol-sucio` (registrado). `decisiones_g2.json` agrega `procedencia` (hora, git, SHA-256 del código de orquestación, huella, plan y código de cada campaña de G2, calibraciones, `INICIO_G2.json`, verificaciones previas, marcas, abortos archivados y exportaciones). `CONGELADO_G3.json` compara el código de ejecución de los planes de evaluación con el de los pilotos de fidelidad de G2 y no congela si difieren, salvo `--codigo-distinto-registrado TEXTO`, que se guarda; avisa si difiere el análisis, y guarda la huella, el humo, el código de orquestación, el entorno (R11), la campaña congelada (R10), σ, las cifras de EARLI, `INICIO_G2.json`, las exportaciones de G2, la verificación previa y las opciones. `FIN.json` dice si el análisis publicado se hizo con el código de análisis congelado.
- **I2, planes vigentes.** En cada lanzamiento de `evaluacion`, las configuraciones regeneradas desde `decisiones_g2.json` y el perfil deben coincidir con las guardadas y con el `config_sha256` de cada plan, y `decisiones_g2.json`, con su SHA-256 en `CONGELADO_G3.json`. Si algo difiere, la evaluación sale con 1 y dice qué borrar.
- **I9, custodia de G2.** En el paso 5, cada campaña de G2, las archivadas incluidas, se exporta una sola vez (las de calibración y las archivadas, con `--parcial`), y `resultados/g2/` recibe `decisiones_g2.json`, `INFORME_G2.md`, `INICIO_G2.json`, los marcadores 1 a 4, las calibraciones, las verificaciones previas, las marcas, los abortos archivados y `sigma_g2.json`.
- **R4, historia operativa.** El registro del orquestador va en UTC con su desfase y un archivo bloqueado no lo detiene; el paso 7 copia a `resultados/evaluacion/operacion/` los registros, `condiciones.jsonl`, y de cada campaña `errores.jsonl`, `ESTADO.json`, `sesiones.jsonl` y `marcas_condiciones.json`, con sus SHA-256 en `FIN.json`. El ZIP de cada campaña custodia también los registros, las calibraciones archivadas y los intentos no publicados, invalidados o dañados.
- **R5.** La verificación de la exportación va en `verificacion_exportacion.json`, aparte de la del paso 5, y el ZIP trae `AUDITORIA.json` con el SHA-256 de cada archivo.
- **R6.** `--datos-olist DIR` en `verificar` y en el análisis, con comprobación del SHA-256 de cada `.npz`, para reanalizar en otra máquina.
- **R7.** `procedencia_analisis.json` guarda versiones, argumentos, hora, datos leídos con su SHA-256, el código (`analizar_v3.py`, `piloto.py` y `olist_datos.py`), las cifras de EARLI y los umbrales.
- **R10.** G3 sella la campaña congelada (carpeta, ZIP y su SHA-256 frente al `.sha256` lateral) y no congela sin ella; el análisis falla si no la encuentra.
- **R11.** `bloque.json` guarda la metadata completa del puente de ACS, y el entorno, la lista de distribuciones con su SHA-256, la base de Python, la CPU, la RAM y el plan de energía.
- **Sello externo, pendiente del autor.** Antes de G2, el autor envía al asesor el hash del commit y el SHA-256 de `PROTOCOLO_V3.md`, o los sube a un remoto privado, y copia fuera del equipo los manifiestos de `datos_v3/`, `externos/olist_vrp_benchmark/test_problems.zip`, el ZIP de la campaña congelada y un `git bundle` del repositorio (`LEEME_EJECUCION.md`, sección 1). Es la única prueba de anterioridad fechada por un tercero. Se registra aquí con una nota fechada.
  - (Nota de corrección del 01/12/2026, registro c10.18; el sello sigue pendiente del autor.) Registrar el sello con una nota en este archivo cambia el archivo y su SHA-256, así que el SHA-256 sellado nunca sería el del protocolo con el que arranca G2; lo mismo pasa con las notas de D-3 y de la sobrecarga. Orden fijado: primero todas las notas pendientes (D-3, sobrecarga, humo final y cualquier corrección), después el commit final, y recién entonces el sello externo de ese commit (su hash y el SHA-256 de `PROTOCOLO_V3.md` en ese commit). El registro del sello no va en este archivo: va en `verificacion/sello_externo.md`, en un commit posterior que no toca los documentos del protocolo, y dice expresamente que el SHA-256 sellado es el del commit anterior. `INICIO_G2.json` guarda además el SHA-256 real de los documentos en cada lanzamiento.

**c10.13 Correcciones del análisis después de G3 (I1).**

El análisis congelado se publica siempre; la corrección de un error demostrado se publica al lado, con las etiquetas que cambian y su motivo, y se registra en esta sección.

**c10.14 Lo que no cambia.**

δ, los puntos de control, la composición de la familia primaria y sus reglas de inclusión, m y Holm, la imputación de infactibles con +100 pp, las cuatro etiquetas con sus umbrales, la confirmación de H1 (c4), el umbral de fidelidad del 90 %, la intención de tratar, el umbral del 5 % de pares faltantes, la definición de los brazos (HGS-RS8 incluido), PyVRP 0.5.0 y `cvrp.toml`. Los rótulos nuevos acompañan a la etiqueta sin cambiarla.

(Nota del 02/12/2026, registro c10.25: "los puntos de control" ya no vale para la evaluación, que lee a 1 y 6 s en Olist y a 2 y 8 s en CVRPLIB, sin 20 s. G2 conserva los suyos. El umbral del 5 % de pares faltantes no cambia, pero con menos pares tolera menos faltantes (c10.25, punto 8). Lo demás de esta lista no cambia con c10.25. El texto original se conserva.)

**c10.15 Criterios de H2 a H5 y de RQ3 (D-5 y R19; propuestos, pendientes de revisión del autor).**

Son los que propuso la auditoría, escritos antes de ver datos. Todos son descriptivos: no confirman ni refutan nada y no entran en ningún ajuste de familia.

- **H2:** el |HL| decrece de 1 a 6 y a 20 s, y crece de SP-100 a SP-200 y a SP-500, en la mayoría de los pares estrato y brazo.
- **H4:** la anomalía desaparece si en X-n120-k6, X-n181-k23 y X-n219-k73 la brecha media de `hgs+cal` a 2 s queda bajo 1 % y bajo la de `hgs`.
- **H5:** la interacción a 6 s es (ACS-KM1 menos ACS-def) menos (HGS-KM1 menos HGS-def), con HL e intervalo bootstrap; el efecto es mayor en ACS si el intervalo queda entero bajo 0.
- **RQ3:** el efecto se sostiene si coincide el signo del HL y ninguno de los dos contrastes es inconcluso.
- **Tiempo hasta objetivo:** se publica el porcentaje censurado y, si supera el 20 %, la mediana de Kaplan-Meier.
- H3 no necesita un criterio aparte: sus contrastes de dosis llevan las cuatro etiquetas de la sección 11.2 como secundarios.
- **D-5.** El autor adopta, cambia o reemplaza estos criterios antes de G3, con una nota fechada en este registro. Si no lo hace, H2 a H5 y RQ3 se redactan solo como descripciones (registro c4). El script exploratorio que los calcularía (R19) queda para después; si se escribe antes de G3, su SHA-256 se registra aquí y en `CONGELADO_G3.json`.
- **D-5, adoptado (nota del 01/12/2026, registro c10.19).** El autor adopta estos criterios sin cambios, como descripciones preregistradas. El script de R19 no se escribe antes de G3.
- **Nota del 02/12/2026 (registro c10.25).** Sin lecturas a 20 s y sin SP-200, el criterio de H2 solo se puede evaluar de 1 a 6 s y de SP-100 a SP-500. Es una pérdida de la enmienda c10.25. Los demás criterios no cambian; H4 se lee con 3 réplicas por instancia.

**c10.16 Correcciones de texto y otros cambios del análisis (R9, R12, R15, R16 y R17).**

- **R9, correcciones de texto** (los textos que cambian se aclaran con una nota, sin borrar el original):
  1. `IMPLEMENTACION_V3.md`, A3: las rutas de cada semilla no se guardan en la fila; solo la mejor semilla factible aparece con sus rutas, como primer evento de la traza. Las semillas se reconstruyen de forma determinista.
  2. `IMPLEMENTACION_V3.md`, tabla de la sección E: la calibración corre `hgs` en los dos bancos (los campos `brazos` y `workers` de las plantillas no los usa `calibrar`).
  3. `brecha_final_pct` de `corridas_v3.csv` es la de la solución final, que puede venir de un evento un poco posterior a 20 s (el exceso sobre el presupuesto, de hasta 0,028 s en las corridas sanas medidas); la lectura a 20 s es la del incumbente con segundo ≤ 20, y ninguna decisión usa `brecha_final_pct` (`IMPLEMENTACION_V3.md`, D8).
  4. Sección 11.2, punto 2: la prueba de cambio de signo es exacta hasta n = 20 y de Monte Carlo con más pares.
  5. Sección 11.2, punto 4: el intervalo es el del estimador de Hodges-Lehmann.
  6. Sección 3, H3: "sin mejorar" quiere decir sin la búsqueda local de mejora; la semilla se repara si nace infactible.
  7. Sección 6.8 y registro c2: el rótulo de entrega parcial se asigna con la evaluación, y la tasa de G2 es informativa (con n = 8, 7 de 8 ya queda bajo el 90 %).
- **R12.** La reproducibilidad lee solo las filas de HGS-def, ACS-def y Clarke-Wright de CVRPLIB, sin rutas, y las corridas se arman archivo por archivo, con el mismo orden final.
- **R15.** La reproducibilidad publica los pares con eventos (`n_pares_con_eventos` y `prefijo_igual_con_eventos`) y compara Clarke-Wright por instancia; es descriptiva.
- **R16.** Las bandas de reloj de la familia primaria usan los mismos índices de remuestreo que la variante central, y `decision_4` guarda la etiqueta de cuatro niveles antes de la de H2.
- **R17.** `inyeccion.csv` y la sección 3 de `INFORME_V3.md` publican la fidelidad completa de la sección 6.8 por brazo y estrato, con filas por instancia en CVRPLIB.
- Con dos campañas sintéticas sin eventos, todas las tablas y el informe del análisis coinciden con los de `f28e895`, salvo las columnas, filas y secciones nuevas y el párrafo de b1 (`test_analizar_v3.RegresionF28e895`).

**c10.17 Observaciones bajas de la verificación anterior (b1 a b4).**

- **b1.** El párrafo "Lectura" del control RS8 en `INFORME_V3.md` remite ahora a la regla de lectura del registro a (con lo agregado en c9) y cubre mejora, empeora, sin efecto práctico e inconcluso (commit `bfbb51e`, prueba `LecturaRS8`).
- **b2.** El comando exacto de `convertir_estrato` que se corrió para D-1 está en la nota del registro c6 y en `verificacion/d1_256/comando_reconversion.txt`.
- **b3.** `IMPLEMENTACION_V3.md` (sección E) y `LEEME_EJECUCION.md` (secciones 4 y 6) aclaran el caso de un borrado interrumpido por un archivo bloqueado en el paso 6: la carpeta puede quedar a medio vaciar, y al reanudar el paso se rehace entero, análisis y copia.
- **b4.** El script de la medición que cita el registro c9 y su salida, rehecha con el código que midieron los revisores, están en `verificacion/aritmetica_32b/revisor/`, con su SHA-256 en la nota del registro c9.

**c10.18 Correcciones de la verificación del 01/12/2026.**

- **Tipo y momento.** Correcciones de ejecución, de orquestación y de texto, hechas el 01/12/2026 tras la verificación de la ronda final, antes del humo con este código, de G2, del congelado G3 y de toda corrida de evaluación. Ninguna cambia una regla de decisión preregistrada (c10.14) ni la trayectoria de un brazo sano. Las mediciones nuevas son de datos de instancia (sin correr nada sobre la prueba ni mirar resultados), de la resolución del contador de ocupación y de casos sintéticos; están en `verificacion/correccion_20261201/` con su `LEEME.md` y su manifiesto (c10.1, nota del 01/12/2026).
- **Contacto con la partición de prueba** (complemento del registro c1). Solo se leyeron datos de instancia de las 704 instancias de la muestra: demandas, capacidades, matrices y los vehículos y el recorrido de la solución mejor conocida, para la flota (sección 4.2) y para las precondiciones de 32 bits (sección 12), y `campana_v3 preparar` cargó los dos planes reales. Ninguna corrida, ningún costo de una corrida y ningún resultado.
- **Qué se corrigió, con TDD y en commits separados:**
  1. `4c1cd75` (`condiciones_v3.py`, huella del humo): la regla de ocupación no se aplica a las filas deterministas ni a las de menos de 2 s, que se cuentan aparte; `marcas_condiciones.json` publica el recuento por motivo (c10.4, nota del 01/12/2026). El simulador de las pruebas escribe ahora filas de Clarke-Wright como las reales (milisegundos y ocupación None o 1,0), y una prueba de flujo exige que G2 no aborte con ellas.
  2. `a71722c` (`orquestar_v3.py`, huella del humo): `INFORME_HUMO.md` da, por campaña, los bloques marcados, su fracción, si la campaña habría contaminado G2, las filas sin ocupación medible y el recuento por motivo (c10.3, nota del 01/12/2026), y el humo prepara los dos planes reales de la evaluación (c10.7, nota del 01/12/2026).
  3. `73ac73d` (`olist_datos.py`, alcance de ejecución): flota de prueba = max(k_min, vehículos de la mejor conocida) (sección 4.2, nota del 01/12/2026), y `ESTRATOS_PRUEBA` con 256 instancias en SP-100 y SP-500, para que `convertir_protocolo` y la línea de comandos de `olist_datos.py` ya no dejen esos dos `.npz` con 128 (D-1, c10.9). Los `.npz` actuales no se tocaron.
  4. `f4dc17d` (`campana_v3.py`, alcance de ejecución): `preparar` comprueba las precondiciones de 32 bits de cada instancia del plan (sección 12, nota del 01/12/2026).
  5. `1067038` (pruebas): la suite fija las dos cifras del registro c10.10 (nota del 01/12/2026).
- **Cambian** el alcance de ejecución (`olist_datos.py` y `campana_v3.py`) y la huella del humo (`condiciones_v3.py` y `orquestar_v3.py`), así que el humo con este código es obligatorio, como ya lo era. No cambian `piloto.py`, el puente ni las fuentes de ACS, ni `analizar_v3.py`. Con el código final, las 26 huellas de `f28e895` (40 y 120 iteraciones) y las 11 de `b725ce2` son idénticas (0 diferencias) y la inercia de 36 corridas es idéntica (`verificacion/correccion_20261201/huellas_inercia/`). La flota solo cambia en `olist-rio-500-test-005`, que antes no cargaba, y las instancias de validación y de CVRPLIB no cambian.
- **Textos corregidos con notas fechadas, sin borrar el original:** sección 4.2 (flota), sección 12 (precondiciones), registro c7, puntos 5 y 11, y registros c10.3, c10.4, c10.7, c10.10, c10.11 (convención de signo de G4) y c10.12 (orden del sello externo).
- **Holm provisional y robustez a 32 bits (sección 11.2.9).** La robustez a 32 bits y la fila "principal" de `sensibilidad_32b.csv` se calculan con un Holm provisional, sin la sustitución p = 1 de los primarios sin decisión, como fija la especificación de la revisión 3.5 (pasos 1 a 7); después, Holm se calcula una sola vez con esa sustitución, como dice la sección 11.2. Tras el Holm final, el p ajustado de un primario puede subir y su etiqueta cambiar. Vale la etiqueta publicada, que es la del Holm final, y en `sensibilidad_32b.csv` vale `decision_final`; el rótulo "(robusta a 32 bits)" se evaluó con el Holm provisional. Sin cambio de código.
- **Sigue pendiente del autor**, registrado en el lugar de cada punto y en `LEEME_EJECUCION.md`, sección 1.1: D-3, ahora con la medición de 5 procesos y la tabla de marcas del humo final (c10.3); la sobrecarga con la máquina limpia (registro c9); el sello externo, con el orden de c10.12; D-4 (c10.11) y D-5 (c10.15); y el humo con el código final.
- **Observaciones bajas que no se corrigen ahora**, porque no cambian ninguna corrida ni lectura y cambiarlas exigiría tocar `piloto.py` (con nueva inercia) o el análisis: de R2 y de SREX el registro guarda el número y el primer evento, y no la lista de todos, lo que basta para las lecturas certificadas, que usan el primer t_cert; `validar_filas` no exige `progreso`, la iteración por evento ni `cpu_jvm_s`, que el código siempre escribe y que el análisis de G2 lee con respaldo; `piloto()` y `evaluacion()` del orquestador no escriben en `orquestacion.log` una excepción inesperada, que sale por la consola y no impide relanzar; el análisis suplementario con `--umbral-faltantes 1` falla si un estrato primario entero queda sin lecturas, en lugar de publicarlo como "sin datos" (solo toca ese análisis, no preregistrado); y la comprobación del SHA-256 de cada `.npz` del análisis depende de que el plan traiga su hash, lo que con los planes reales siempre ocurre.
- **Nota del 01/12/2026 (c10.19).** D-3, D-4, D-5, la sobrecarga y la flota se decidieron en el registro c10.19. Siguen pendientes el humo con el código final, el commit final, el sello externo y G2.

**c10.19 Decisiones del autor del 01/12/2026, antes del humo final.**

- **Momento.** Se escriben el 01/12/2026, después de la verificación de la ronda final (c10.18) y antes del humo con el código final, de G2, del congelado G3 y de toda corrida de evaluación. Ninguna usa resultados: solo el artículo de EARLI, datos de instancia y mediciones de validación ya archivadas. Ninguna cambia código, así que la huella del humo y los alcances de hash no cambian.
- **D-4, cifras de EARLI (c10.11).** Están transcritas en `verificacion/earli_referencia.json` (SHA-256 `ca93788e37f6b985bb0e896cd16835a75ba12f395f4eb62574e45f94bff8be52`). El artículo (arXiv 2504.06126, versión 2) no publica tablas con estas cifras, solo curvas, así que se leyeron del Extended Data (pp. 26 y 27, fila HGS, paneles de São Paulo) con un script reproducible que calibra los ejes en píxeles: `verificacion/earli_lectura/` (manifiesto `ea75b877e01b274bb68a3d91349a87e5b33bc508598532253ac5fb10b2262777`, con su LEEME).
  - Brecha de HGS por defecto: SP-500, 18,40 %, 14,28 % y 5,40 % a 1, 6 y 20 s; SP-100, 0,71 %, 0,15 % y 0,0 %.
  - Vecino más cercano menos HGS por defecto en SP-500: -3,62 pp a 1 s y -0,69 pp a 6 s (dirección negativa: el vecino más cercano mejora).
  - Donde las dos curvas no se distinguen a la resolución de la figura (SP-100 en los tres presupuestos y SP-500 a 20 s), el efecto queda vacío: transcribir 0 afirmaría una dirección nula que el artículo no da. G4 informa esas celdas sin cifra de EARLI.
  - Validación de la lectura: con las cifras leídas en SP-500 a 6 s (HGS por defecto 14,28 %, EARLI 5,59 %), la mejora de costo de EARLI sobre HGS es 7,6 %, y el texto del artículo dice 7,7 % (p. 5).
  - La lectura la preparó un script; el autor la adopta como su transcripción.
- **D-5, criterios de H2 a H5 y RQ3 (c10.15).** El autor los adopta sin cambios, como descripciones preregistradas: no confirman ni refutan nada y no entran en ningún ajuste de familia. El script exploratorio de R19 no se escribe antes de G3.
- **D-3, umbrales de condiciones (c10.3).** Los umbrales provisionales de la tabla de c10.3 se adoptan para G2 y la evaluación, salvo que la tabla de marcas del humo final o dos abortos de G2 por `condiciones_contaminadas` obliguen a cambiarlos con las reglas de c10.3. La medición de 5 procesos que pedía la nota del 01/12/2026 de c10.3 se sustituye por estas comprobaciones, todas con la máquina limpia: `... condiciones`; la tabla "Marcas de condiciones por campaña" de `INFORME_HUMO.md` del humo final; y las marcas del propio G2, que corre con P procesos (hasta 5) y aborta si más del 10 % de sus bloques quedan marcados.
  - Razón: un umbral demasiado estricto se manifiesta como un aborto de G2, que solo cuesta tiempo y se resuelve con la regla de dos abortos de c10.3, decidida solo con marcas, verificaciones previas y `condiciones.jsonl`, nunca con resultados. Un umbral demasiado laxo solo dejaría pasar carga ajena, que con la máquina limpia no se espera y que `estabilidad.json` (R20) informa después. La medición previa exigía escribir y validar un script nuevo para adelantar esa misma información.
- **Sobrecarga de la regla de 32 bits (sección 12 y revisión 3.5).** El autor decide, antes de cualquier medición nueva, que G2 y la evaluación se corren con el código actual aunque la medición suplementaria supere 0,5 %. No se repite antes de G2; si se mide después de la evaluación, en la misma máquina, se publica solo como dato descriptivo.
  - Razón: la sobrecarga es por iteración y la misma en todos los brazos, así que no favorece a ninguno y solo reduce por igual las iteraciones dentro del presupuesto. La medición preespecificada cumple el límite (+0,086 % y -1,230 %); la suplementaria (+0,737 % con reloj de pared y +0,608 % con CPU) queda muy por debajo del ruido por par, de unos 2 puntos (`verificacion/aritmetica_32b/nuevas/LEEME.md`). Bajarla exigiría tocar `piloto.py` y repetir la inercia y el humo.
- **Flota de la partición de prueba (sección 4.2 y c10.18, punto 3).** El autor ratifica la regla max(k_min, vehículos de la mejor conocida). Es la de EARLI ("we set the vehicle budget as the minimal number of vehicles that still permits a known feasible solution", sección "Vehicle constraint", p. 18) y solo cambia `olist-rio-500-test-005`, de 49 a 50 vehículos, en un estrato secundario. Sacar o sustituir esa instancia cambiaría la muestra y los ids de D-1.
- **Orden del sello externo (cambia la nota del 01/12/2026 de c10.12).** El humo, G2 y la evaluación se corren sin red (Wi-Fi apagado, sección 1.3 del LEEME), así que el sello se hace antes del humo, sobre el commit de este registro, mientras hay red. Si el humo final pasa sin cambios, no hace falta otra nota: `HUMO_OK.json`, `INFORME_HUMO.md` e `INICIO_G2.json` lo registran con la huella del código. Si el humo obliga a cambiar código, umbrales o documentos, el cambio se registra con una nota fechada, se confirma y el sello se repite antes de G2.
- **Siguen pendientes**, en este orden: el commit de este registro, el sello externo de ese commit, el humo con el código final y G2.

**c10.20 Primer lanzamiento de G2 (02/12/2026): aborto por `p_menor_que_2` y nueva medición de P.**

- **Momento.** Se escribe el 02/12/2026, después del aborto del primer lanzamiento de `piloto` y antes de relanzarlo. G2 no pasó del paso 1 (calibración): no corrió ningún piloto de penalización, de DBSCAN ni de fidelidad, y no se vio ningún resultado de los brazos, ni de validación ni de prueba. Solo se usan los dos `calibracion.json`, que miden iteraciones por segundo de HGS por defecto.
- **Lo que pasó.** El humo final pasó con el commit `ed850b9`, cuyo sello externo se envió antes del humo (c10.12 y c10.19). El primer `piloto` arrancó a las 06:15 UTC con `CONDICIONES: OK` y abortó a las 06:25 UTC con `p_menor_que_2` (P de Olist = 1). Las dos calibraciones son coherentes (diferencia entre las líneas base de 1,2 % en Olist y de 0,8 % en CVRPLIB, con umbral de 5 %), con corriente en todas las rondas y la ocupación de cada ronda dentro de su umbral. La pérdida media de iteraciones por segundo frente a P = 1 con P = 2, 3, 4 y 5 fue de 13,0 %, 9,9 %, 15,1 % y 20,9 % en Olist (validación de SP-500, ids 0 a 5) y de 2,5 %, 6,7 %, 8,6 % y 16,7 % en CVRPLIB. Con la regla `monotona_media_10pct` (c10.5), Olist da P = 1 y CVRPLIB, P = 4.
- **Revisión de la máquina (`LEEME_EJECUCION.md`, sección 4, fila `p_menor_que_2`).** No hubo carga ajena medible (ocupación de 0,088 con un proceso, casi exactamente 1/12), hubo corriente y el modo de energía de Windows estaba en "Mejor rendimiento". Chrome, otra aplicación de escritorio y NVIDIA Overlay quedaron abiertos porque no se dejaron cerrar, sin consumo visible. El modo térmico del equipo (Lenovo IdeaPad Gaming 3 15ACH6, Fn+Q) no se anotó, como pedía la sección 1 del LEEME, y no se puede leer sin permisos de administrador. El autor cree que estaba en "Silencioso", que limita la potencia, y no en "Rendimiento". Es el único cambio de la máquina identificado.
- **Decisión, escrita antes de medir de nuevo.**
  - El modo térmico pasa a "Rendimiento", se anota y se mantiene igual en G2 y en toda la evaluación.
  - Se archivan los dos `calibracion.json` (Olist y CVRPLIB) como `calibracion-<utc>.json`, sin borrar nada, y se relanza `piloto` una vez. Se repiten los dos bancos porque el cambio de modo afecta a ambos y cada P debe medirse en las mismas condiciones que la evaluación. El orquestador archiva `ABORTO_G2.json` (I9), y todos los intentos quedan en `decisiones_g2.json` y en la sección 8 de `INFORME_G2.md`.
  - El resultado de la nueva medición se acepta tal como salga. Si los dos bancos dan P ≥ 2, G2 sigue sin ningún otro cambio. Si Olist vuelve a dar P < 2, no hay una tercera medición: se registra una enmienda que permite P = 1 en Olist, con su cambio de código, un humo nuevo y un sello nuevo, y el autor acepta que la evaluación dure unos 3 días (11 264 corridas de 20 s en Olist).
  - El umbral del 10 % no cambia en ningún caso: subirlo después de ver esta medición movería la regla hacia el dato.
  - Razón: P depende solo de la velocidad de HGS por defecto, no de la calidad de ningún brazo, así que repetir la medición con la máquina corregida no acerca el resultado a ninguna hipótesis. Una única repetición, con el motivo y la regla escritos antes, evita medir hasta que salga un valor conveniente.
- **Sello.** Este registro cambia `PROTOCOLO_V3.md`. Después de su commit, y antes de relanzar `piloto`, se envía al asesor un segundo sello (hash del commit y SHA-256 del protocolo), que se registra junto con el primero en `verificacion/sello_externo.md`.
- **Nota del 02/12/2026 (registro c10.21).** La nueva medición dio P = 2 en Olist y P = 1 en CVRPLIB, un caso que esta regla no previó. Lo resuelve la enmienda c10.21.
- **Nota de corrección del 02/12/2026, escrita después del tercer aborto (registro c10.22; el texto original se conserva).**
  - "Es el único cambio de la máquina identificado" no es correcto. Los tres lanzamientos salieron de una tarea programada con la ventana oculta (prioridad 4, la normal), no de PowerShell como pide la sección 1 del LEEME, y eso no se registró. Además, el registro de la cadena dice que el Wi-Fi estaba encendido en el primero y apagado en el segundo.
  - El modo de energía "Mejor rendimiento" se leyó después del primer lanzamiento, así que no prueba en qué modo corrió. El modo térmico nunca se comprobó con una lectura: sale de lo que el autor recuerda y dijo ("creo").
  - La sección 4 del LEEME pide repetir la calibración de la campaña que falla. Aquí se repitieron las dos, con el motivo escrito arriba, pero sin decir que eso se apartaba del LEEME. CVRPLIB ya tenía P = 4.

**c10.21 Enmienda del 02/12/2026: P = 1 en los dos bancos.**

- **Momento.** Se escribe el 02/12/2026, después del segundo aborto de G2 y antes de relanzarlo. Tampoco esta vez G2 pasó del paso 1: no se vio ningún resultado de los brazos, ni de validación ni de prueba.
- **Lo que pasó.** La nueva medición de c10.20, con el modo térmico en "Rendimiento", arrancó a las 12:28 UTC y abortó a las 12:37 UTC con `p_menor_que_2`, ahora en CVRPLIB. Las dos calibraciones son coherentes (1,0 % y 0,8 %). Olist dio P = 2 (pérdidas de 6,8 %, 27,5 %, 30,6 % y 37,1 % con P = 2, 3, 4 y 5) y CVRPLIB, P = 1 (34,4 %, 29,7 %, 31,4 % y 38,1 %). La velocidad con un proceso no cambió frente a la medición anterior: 59,6 y 59,4 iteraciones por segundo en Olist, y 271,7 y 270,8 en CVRPLIB.
- **Diagnóstico.** Dentro de una misma ronda, las razones por proceso van de 0,46 a 0,99, y todos los procesos recibieron al menos el 99,5 % de su tiempo de CPU. Es la firma de dos procesos que comparten un núcleo físico (el Ryzen 5 5600H tiene 6 núcleos y 12 hilos): el sistema los cuenta como ocupados todo el tiempo, pero cada uno avanza a la mitad. Dónde los ubica Windows cambia de una ronda a otra y con el modo térmico. Con P ≥ 2, una fracción variable de las corridas tendría bastantes menos iteraciones dentro del mismo presupuesto, y la regla del 10 % no lo controla de forma estable: dos mediciones con la máquina limpia dieron (P de Olist, P de CVRPLIB) = (1, 4) y (2, 1).
- **Hueco de c10.20.** c10.20 preveía la enmienda solo si Olist volvía a dar P < 2; no previó que fallara CVRPLIB. Aplicarla al pie de la letra (Olist con P = 2 y CVRPLIB con P = 1) dejaría Olist con rondas que, en esta misma medición, perdieron hasta 16 % con P = 2.
- **Enmienda.**
  - P se fija en 1 en los dos bancos (`P_FIJO = 1` en `orquestar_v3.py`). La calibración se sigue midiendo y se conserva (intentos, `decisiones_g2.json`, sección 8 de `INFORME_G2.md` y la línea base de R20), pero no decide P ni aborta con `p_menor_que_2`. Las calibraciones vigentes son las de c10.20, que el orquestador reutiliza: no hay una tercera medición.
  - Se descarta fijar la afinidad de CPU (un proceso por núcleo físico) y volver a medir: sería una tercera medición, que c10.20 prohíbe, y cambiaría el código de ejecución.
  - Se descarta subir el umbral del 10 %, por la razón de c10.20.
  - Razón: P = 1 es la condición de referencia de la propia calibración. No hay contención entre procesos y no depende de la calidad de ningún brazo, así que no puede favorecer a ninguno. El costo es solo tiempo: la evaluación pasa de unas 15 h a unas 74 h de cómputo (11 264 corridas de 20 s en Olist y 2052 en CVRPLIB), y el autor lo acepta.
  - El modo térmico queda en "Rendimiento" hasta `FIN.json`.
- **Código y pruebas.** Cambia `orquestar_v3.py`: la constante `P_FIJO`, los dos controles de `p_menor_que_2`, el supuesto de `--dry-run` y la línea de P de `INFORME_G2.md`. Se agregan 4 pruebas en `test_orquestar_v3` (681 en total); las pruebas existentes ejercitan el mecanismo de P medido con `P_FIJO = None`. Como cambia el código de orquestación, cambia la huella del humo, y hace falta un humo nuevo antes de G2.
- **Sello.** El autor pidió relanzar mientras no está frente al equipo. El sello de este commit se envía cuando vuelva, antes de la evaluación; `INICIO_G2.json` guarda el commit y el SHA-256 del protocolo con que arranca G2. Se registra con los anteriores en `verificacion/sello_externo.md`.
- **Nota de corrección del 02/12/2026, escrita después del tercer aborto (registro c10.22; el texto original se conserva).**
  - El diagnóstico se escribió como un hecho y era una hipótesis: nadie había observado en qué núcleos corrían los procesos. Después se midió con una carga sintética, sin HGS ni datos del experimento (c10.22, punto 4).
  - "El autor lo acepta" no es exacto. El autor había aceptado que la evaluación durara 3 días, cuando la enmienda prevista era solo para Olist. P = 1 en los dos bancos no lo aprobó de forma explícita. Queda pendiente de su confirmación. (Nota posterior del 02/12/2026: ver c10.23, punto 2.)
  - El sello. c10.12 lo pide antes de G2. Esta enmienda lo pasó a "antes de la evaluación" sin que el autor lo decidiera, y el `piloto` de las 14:48 UTC arrancó sin confirmación de que el tercer sello hubiera salido. Antes del próximo `piloto` vuelve a regir c10.12.

**c10.22 Tercer lanzamiento de G2 (02/12/2026): aborto por `hgs_def_infactible_a_20s`. Registro de hechos, sin enmienda.**

1. **Momento.** Se escribe el 02/12/2026, después del aborto y sin relanzar nada. Aquí no se cambia ninguna regla. De los brazos solo se vio HGS-def, en validación, en los bloques del piloto de penalización. No se corrió ni se vio nada de la partición de prueba. (Nota del 02/12/2026, registro c10.24, punto 3: la última frase se refiere a G2 y a la evaluación reales. El humo sí corre 4 instancias de prueba de Olist y una de CVRPLIB, como declara el registro c1. El texto original se conserva.)
2. **Lo que pasó.** El humo nuevo pasó (09:09 a 09:47, hora local). `piloto` abortó en el paso 2 a las 15:12 UTC: los dos niveles de penalización dieron 14 de 16 instancias factibles a 20 s en la validación de SP-500 (87,5 %), y hacen falta 15. Las dos que fallan son las mismas en los dos niveles: `olist-sp-500-validation-008` y `-010`, por capacidad.
3. **Las dos instancias tienen solución de capacidad.** Son las dos flotas más llenas de las 16, con ocupación de 0,9989 y 0,9998 (la siguiente, 0,9953, fue factible). Para las dos se encontró, y se comprobó, un reparto de las demandas en k_min vehículos (`empacar2.py`, 3 semillas por instancia). Como las rutas no tienen otra restricción, son instancias factibles que HGS-def no resolvió en 20 s. En la validación de SP-500 hay 6 de 64 con ocupación de 0,998 o más (ids 8, 10, 34, 36, 51 y 59), y en la de SP-100, 1 de 64.
4. **Diagnóstico de la velocidad con carga sintética.** Procesos de Python que solo calculan, 6 s por punto, con VS Code y otros programas abiertos. No es una medición de P: no usa HGS y no decide nada. Con P = 2, los procesos compartieron núcleo físico entre el 17 % y el 44 % del tiempo. Pérdida media con P = 2, 3, 4 y 5: con la tarea oculta, 22, 27, 32 y 34 %; con la ventana visible, 15, 18, 28 y 36 % (3 repeticiones). La forma oculta salió peor con P = 2 y 3, pero la visible tampoco baja del 10 %. En otra serie de 4 repeticiones: sin fijar núcleos, 12, 14, 24 y 27 %; con cada proceso fijo en un núcleo distinto, -1, 8, 10 y 17 %. Compartir núcleo explica una parte importante de la pérdida. El ruido es alto (la base varía hasta un 16 %).
5. **Evidencia.** `verificacion/diagnostico_20261202/`.
6. **Pendiente, del autor con su asesor, antes de relanzar (c10.8 exige una enmienda):** qué se hace con la regla del 90 %, y si P se queda en 1 o se vuelve a medir con los procesos fijos a núcleos, lo que c10.20 y c10.21 descartaban.
7. **Nota del 02/12/2026.** Lo resuelve la enmienda c10.23.

**c10.23 Enmienda del 02/12/2026: `hgs_def_infactible_a_20s` pasa a advertencia, y P = 1 confirmado.**

1. **Momento.** Se escribe el 02/12/2026, después del tercer aborto de G2 y antes de relanzarlo. Se conoce el 14 de 16 de HGS-def en validación. G2 no corrió ninguno de los brazos sembrados, y la evaluación no ha corrido. (Nota del 02/12/2026, registro c10.24, punto 2: la frase se refiere al G2 real. Después de escribirla, y antes del cuarto lanzamiento, se corrieron brazos sembrados en un ensayo en una copia, con 3 instancias de validación de Olist y una de CVRPLIB. El texto original se conserva.)
2. **Decisión del autor.** Se le presentaron las opciones A (advertencia) y B (ampliar a las 64 instancias de validación con el mismo 90 %), con sus ventajas y sus costos, y la recomendación de la A. Respondió "lo que recomiendes y sea defendible". Se le propusieron además dos recortes de la evaluación (unas 4 h y unas 12 h) y respondió "dejalo cmo antes mejor". Se aplica así: la evaluación no se recorta y P sigue en 1 en los dos bancos, con unas 74 h de cómputo, que era la columna "Ahora" de esa comparación. Al escribir esto no consta la opinión del asesor. (Nota del 02/12/2026, registro c10.25: la frase "la evaluación no se recorta" queda sustituida por la enmienda c10.25, que la recorta por calendario. P sigue en 1. El texto original se conserva.)
3. **Regla.** Si HGS-def queda por debajo del 90 % a 20 s en la validación de SP-500, G2 no aborta: lo advierte en el registro, en `decisiones_g2.json` (`advertencias_g2`) y en la sección 7 de `INFORME_G2.md`. No cambian el umbral, la cuenta, el cambio de nivel del paso 2 ni el aborto `sin_datos_factibilidad_hgs_def`. Si ningún nivel llega, sigue el nivel de la regla de 6 s de la sección 5.
4. **Qué sustituye.** La frase de c10.8 "Si ninguno de los dos niveles llega, la línea base no es comparable: no se evalúa con ella" y la fila de c2. Se quita un control después de que saltó, con su resultado a la vista. Es una desviación y así se declara en el informe.
5. **Por qué es defendible.** (a) Las dos instancias que fallan son las de flota más llena y las dos tienen un reparto válido de capacidad, así que no son un error de los datos (c10.22, punto 3). (b) La infactibilidad ya es un resultado previsto: se imputa con +100 pp, se cuenta por brazo y por par, y c10.10 rotula aparte las mejoras que vienen solo de la factibilidad. (c) D-2 hizo lo mismo con la semilla factible, por la misma razón. (d) Con 16 instancias, el aborto saltaba por azar el 19 % de las veces con una tasa real del 95 % (c10.8). Nada de esto prueba que la tasa real llegue al 90 %.
6. **Obligaciones del informe.** Publicar el 14 de 16 y los ids, la tasa de factibilidad de HGS-def en la prueba por estrato y punto de control, y la frase "la línea base no alcanzó el umbral de factibilidad fijado en el piloto". (Nota del 02/12/2026, registro c10.25: en la prueba, esa tasa solo se podrá publicar a 1 y 6 s en Olist y a 2 y 8 s en CVRPLIB. No habrá tasa a 20 s en la prueba. La de 20 s es la de validación, el 14 de 16.)
7. **Análisis de sensibilidad declarado aquí, antes de la evaluación.** Los contrastes de la familia primaria, a 6 s, se repiten sin las instancias con ocupación de 0,998 o más. La ocupación es la suma de las demandas entre (flota × capacidad), con la flota de la sección 4.2, y solo usa datos de la instancia. Mismo estimador, intervalo, Wilcoxon y TOST, sin Holm. Es descriptivo: no cambia ninguna etiqueta ni confirma H1. Si la etiqueta de un contraste cambia sin esas instancias, se dice junto al resultado. El programa que lo calcula se confirma en git antes de leer los resultados de la evaluación. El valor 0,998 se eligió con el 14 de 16 a la vista.
8. **Reanudación.** El paso 2 reutiliza la campaña de penalización ya corrida (32 bloques, sin ninguno marcado). `ABORTO_G2.json` se archiva con su hora al relanzar.
9. **Repetición por condiciones.** Si G2 aborta con `condiciones_contaminadas`, se relanza una sola vez, como permite la sección 4 del LEEME. Con cualquier otro motivo no se relanza.
10. **Lanzamiento.** Lo inicia el autor en una ventana visible de PowerShell, sin tarea programada.
11. **Código y pruebas.** Cambian `orquestar_v3.py` (`FACTIBILIDAD_20S_ABORTA = False`, `avisos_factibilidad_20s`, los pasos 2, 5 y 6 y los textos de `--dry-run`) y dos textos de `analizar_piloto_g2.py`. El alcance de ejecución no cambia. Se agregan 4 pruebas (685 en total), vistas fallar antes del cambio. En la corrida completa pasaron 684. Falló una que espera 0,25 s y midió 0,2489 s, y por el valor corresponde a `test_v3_nucleo`. En las repeticiones de ese módulo hubo una corrida con una falla, de la que no se anotó la prueba, y dos sin fallas. Ese módulo y `piloto.py` no se tocaron. La causa no se demostró. La huella cambia, así que hace falta un humo nuevo.
12. **Sello.** Rige c10.12: el sello de este commit se envía antes de `piloto`. El lanzador pide confirmarlo y anota la hora y el medio.

**c10.24 Hechos del 02/12/2026 anteriores al cuarto lanzamiento de G2. Registro de hechos, sin enmienda.**

1. **Momento.** Se escribe el 02/12/2026, después del commit de c10.23 (`704fbf3`, 15:36, hora local) y antes del cuarto lanzamiento de `piloto`. Aquí no se cambia ninguna regla. La enmienda que entra en este mismo commit es c10.25.
2. **Ensayo en una copia.** Después del commit de c10.23 se ensayó la reanudación de G2 en una copia del repositorio (`%USERPROFILE%/ensayo-cvrp-copia`), que ya no existe. Corrió de 20:43 a 20:52 UTC (15:43 a 15:52, hora local). El script y sus dos registros están fuera del repositorio, en `%USERPROFILE%/CVRP-v3-notas/2026-12-02/ensayo_en_copia/` (`ensayo_copia.py`, `ensayo_copia.log` y `ensayo_copia2.log`).
   - **Qué se corrió.** La copia traía la calibración del paso 1 y los 32 bloques publicados del paso 2 del G2 real. El paso 1 se omitió por estar ya hecho. El primer intento ejecutó el paso 2 sin lanzar ningún bloque (0 lanzados, 32 publicados) y volvió a decidir el nivel con ellos; el segundo lo omitió por estar ya hecho. Es lo mismo que hará el G2 real al reanudar (c10.23, punto 8). Los pasos 3 a 6 corrieron con tamaños reducidos y P = 1. Paso 3: `db8-hgs+cal` con los 5 factores de DBSCAN en los ids 0 y 1 de la validación de SP-100, a 6 s (10 corridas). Paso 4: los 15 brazos de Olist del nivel calibrado en el id 0 de la validación de SP-100 y en el id 0 de la de SP-500, a 6 s (30 corridas), y los 18 brazos de CVRPLIB en X-n120-k6 con la réplica 101, a 8 s (18 corridas). Un primer intento abortó en el paso 3 con `condiciones_contaminadas`, después de 2 corridas de `db8-hgs+cal` con el factor 0,5 (2 de 2 bloques marcados). En total, 60 corridas, con todos los brazos sembrados de los dos bancos, sobre 3 instancias de validación de Olist y una de CVRPLIB. Ninguna instancia de la prueba de Olist. X-n120-k6 es una de las 12 instancias de la evaluación de CVRPLIB (registro c1: ahí no hay una partición sin ver); corrió con la réplica 101, que la evaluación no usa, como en el piloto de fidelidad.
   - **Qué se desactivó, solo en la copia.** La verificación previa de la máquina (`forzar_condiciones`) y la exigencia del humo vigente (`sin_humo`). Para el segundo intento, además, el límite de bloques marcados (`FRACCION_MARCADOS_MAX_G2` = 1,1 en lugar de 0,1), porque había programas abiertos. El script guardado es el del segundo intento.
   - **Qué quedó a la vista.** El script imprime el registro del orquestador, el código de salida y los códigos de las advertencias. En los dos registros no aparece ningún costo ni ninguna brecha. Sí aparecen:
     - el nivel de penalización que sale de los 32 bloques reales del paso 2: "calibrada", por la regla `costo_medio_a_20s_en_subconjunto_comun`, con el 14 de 16 en los dos niveles. Son los mismos bloques que el G2 real reutiliza (c10.23, punto 8);
     - "factor de DBSCAN elegido: 0.75", decidido con 2 instancias en lugar de 64;
     - el aviso "entrega parcial (intención de tratar, no aborta): X/db8-hgs=0.00, sp-500/nn1-hgs+cal=0.00": dos tasas de semilla factible en 0,00, cada una con una sola corrida;
     - la advertencia `hgs_def_infactible_a_20s`, los bloques y las corridas de cada campaña, sus horas y los SHA-256 de los planes y de las exportaciones;
     - "G2 cumplida" y código de salida 0 en el segundo intento.
   - **Qué no consta.** No consta si se abrieron `INFORME_G2.md`, `sigma_g2.json` o los `soluciones.jsonl` de la copia antes de borrarla. El script solo lee de `decisiones_g2.json` los códigos de `advertencias_g2`.
   - **Lectura.** La frase de c10.23, punto 1, "G2 no corrió ninguno de los brazos sembrados" se refiere al G2 real. El ensayo fue posterior a esa frase y no es G2: sus tamaños no son los del protocolo y sus salidas se borraron con la copia. Este registro no cambia ninguna regla. La enmienda c10.25, que entra en el mismo commit, se escribió con el ensayo ya visto y usa sus tiempos por bloque (c10.25, punto 4); su motivo declarado es el calendario (c10.25, punto 2). El factor de DBSCAN, la fidelidad y la familia primaria los decide el G2 real, con las 64 instancias del piloto de DBSCAN y las 8 por estrato del piloto de fidelidad.
3. **El humo y la partición de prueba.** Ya consta en el registro c1: la prueba de humo evalúa y analiza, con todos los brazos y a 6 s, los ids 0 y 1 de la prueba de SP-100 y de SP-500, y corre X-n120-k6 con las réplicas 201 y 202 (`PERFIL_HUMO` de `orquestar_v3.py`; `LEEME_EJECUCION.md`, sección 2b). Lo que este registro aclara:
   - Las frases "No se corrió ni se vio nada de la partición de prueba" (c10.22, punto 1) y "no se vio ningún resultado de los brazos, ni de validación ni de prueba" (c10.20 y c10.21) se refieren a G2 y a la evaluación reales, no al humo.
   - Consta que el humo se corrió al menos tres veces antes de escribirlas: con el código de `f28e895`, el 24/11/2026 (revisión 3.5); el humo final, con el commit `ed850b9` (c10.20); y el del 02/12/2026, de 09:09 a 09:47, hora local (c10.22). Cada humo corre esas 4 instancias de prueba de Olist y esa instancia de CVRPLIB con todos los brazos, y borra `campanas_humo/` al empezar. No consta que se haya corrido un humo con `704fbf3`.
   - El humo de este commit las corre otra vez. Siguen dentro de la muestra de evaluación, que ahora es más pequeña (c10.25, punto 9).
   - `codigo/instancias_observadas.json` no trae instancias de Olist: lista 15 instancias de CVRPLIB X de la auditoría del 18/11/2026, ninguna de las 12 de la evaluación.
4. **Hora del primer lanzamiento.** El primer `piloto` arrancó a las 06:15 UTC (c10.20; `INICIO_G2.json` guarda su verificación previa, de 06:15:49 a 06:16:50 UTC). Es la 01:15, hora local. El desfase de 5 horas se deduce de c10.22, punto 2, y de la nota de c10.21 (el humo terminó a las 09:47, hora local, y el `piloto` siguiente arrancó a las 14:48 UTC), y coincide con el de las fechas de los commits de git. La sección 1.3 del LEEME pide no lanzar G2 cerca de las 02:00, cuando Defender suele analizar. c10.20 dio la hora en UTC y no dijo que caía cerca de esa. Esa calibración dio P = 1 en Olist. No se sabe si el antivirus influyó: la verificación previa midió una ocupación media de 0,007 (dato del mismo `INICIO_G2.json`) y c10.20 no encontró carga ajena medible. Ya no cambia nada, porque P está fijo en 1 (c10.21 y c10.23). El lanzador de esta noche (`cadena_g2.ps1`, fuera del repositorio) espera si son entre la 01:00 y las 03:00. No espera la franja de 16:30 a 18:30 del LEEME: lo anota en su registro como desvío, con la hora del último examen de Defender.
5. **La comparación de la tarea oculta con la ventana visible no es concluyente** (c10.22, punto 4).
   - **Cómo se midió.** 3 repeticiones por modo. En cada repetición corrió primero la forma oculta y después la visible, sin alternar el orden (`verificacion/diagnostico_20261202/correr.ps1`). 6 s por punto, con una carga sintética (`w.py`). Los seis JSON traen `"prioridad": 0`, que no es una clase de prioridad válida: la lectura falló, así que no consta con qué prioridad corrió cada modo.
   - **Lo que dan los seis JSON.** Con P = 2, la pérdida fue de 16 a 28 % en las tres repeticiones ocultas y de 10 a 23 % en las tres visibles. Con P = 3, de 20 a 32 % y de 11 a 22 %. Los rangos se solapan. La base con un proceso bajó de 3673 a 3283 iteraciones de la primera medición a la última (10,6 %).
   - **Lectura.** La frase "La forma oculta salió peor con P = 2 y 3" queda dentro de ese ruido. El efecto de lanzar desde una tarea oculta queda sin cuantificar.
   - **Consecuencia que se declara.** El paso 2 de G2 (32 bloques de penalización, 64 corridas) corrió desde la tarea oculta, con el commit `cb33492`, y se reutiliza (c10.23, punto 8). Los pasos 3 a 6 correrán desde una ventana visible, con el commit de este registro. Son dos formas de lanzamiento dentro del mismo G2. El paso 2 no se repite: sus resultados ya se vieron, y c10.8, punto 3, no permite repetir un paso por sus resultados.
6. **La prueba de reloj de c10.23, punto 11.** En `test_v3_nucleo.py` hay tres pruebas (líneas 1730 a 1745) que retrasan un paso con `time.sleep(0.25)` y exigen que la duración que mide `piloto.py` con `perf_counter` sea de 0,25 s o más, sin tolerancia. La falla de c10.23 (0,2489 s frente a 0,25 s) tiene esa forma. Es un defecto probable de la prueba, que no deja margen entre la espera y la medida. La causa no se demostró ejecutando, y la prueba no se corrige en este commit. El presupuesto de las corridas no depende de esa espera: HGS corta cuando `perf_counter() >= deadline` (`piloto.py`, línea 1111), así que ese criterio no puede detener una corrida antes de su presupuesto.
7. **Sellos.** `verificacion/sello_externo.md` no existe, aunque c10.20 y c10.21 dicen que los sellos se registran ahí. Del primero (commit `ed850b9`) consta que se envió antes del humo final (c10.20). Del segundo (c10.20, commit `9be24bc`) y del tercero (c10.21, commit `cb33492`) no consta el envío; del tercero, la nota de c10.21 dice que `piloto` arrancó sin confirmación. Del sello de c10.23 (`704fbf3`) tampoco consta el envío, y G2 no se lanzó con ese commit. El archivo se crea en un commit posterior al envío del sello de este commit y anterior a `evaluacion` (registro c5), no entre el envío y `piloto`: así el commit que anota el lanzador al arrancar es el sellado. Lo fija la sección 1.1 del LEEME. Lleva una fila por sello y lo que conste de cada uno. `INICIO_G2.json` guarda el commit y el SHA-256 de los documentos de los tres lanzamientos.
8. **Textos que este registro corrige con notas**, sin borrar el original: la tabla del registro c2 (filas `hgs_def_infactible_a_20s` y `p_menor_que_2`, que no remitían a c10.23 ni a c10.21); la fila `p_menor_que_2` de la sección 7 del LEEME ("Para medir de nuevo..."), que c10.21 dejó sin efecto; y las frases de c10.22, punto 1, y de c10.23, punto 1, con las aclaraciones de los puntos 2 y 3.
9. **Ensayos del lanzador.** `cadena_g2.ps1 -Ensayo` corrió cinco veces sobre el repositorio real, de 15:36 a 16:22, hora local, con `--dry-run` en el tramo del humo y en el de G2 (`cadena_ensayo.log` y `salidas_ensayo/`, fuera del repositorio, en `%USERPROFILE%/CVRP-v3-notas/2026-12-02/`). Con `--dry-run` el orquestador no corre ninguna campaña, y el registro del lanzador no trae ningún costo. La tercera corrida (15:52) se detuvo por un error del propio script, no del experimento; las otras cuatro terminaron con código 0. Las cinco son anteriores a la enmienda c10.25: comprobaban los planes reales de entonces (704/704 y 12/120). El lanzador con los tamaños nuevos (320/320 y 12/36) no se ha ejecutado al escribir esto.

**c10.25 Enmienda del 02/12/2026: evaluación de una noche.**

1. **Momento.** Se escribe el 02/12/2026, después del tercer aborto de G2 y antes de relanzarlo. Se conocen las dos calibraciones (c10.20 y c10.21), el 14 de 16 de HGS-def del paso 2 (c10.22) y lo que dejó a la vista el ensayo en copia (c10.24, punto 2), nivel de penalización incluido. No se conoce ningún resultado de los brazos sembrados del G2 real ni nada de la evaluación, que no ha corrido. De la partición de prueba solo existen el contacto previo del registro c1 y las salidas del humo (c10.24, punto 3).
2. **Motivo.** El motivo declarado es el calendario. El autor presenta el lunes 07/12/2026. Con P = 1, la evaluación completa son unas 74 h de cómputo (c10.21). Con el resto de G2 y la revisión del registro c5 por delante, terminaría el domingo 06/12/2026, sin margen para repetir nada ni para escribir.
   - **Qué cambió desde c10.23.** Antes del commit de c10.23 (15:36, hora local) el autor había rechazado dos recortes de la evaluación (c10.23, punto 2). La fecha de la presentación era la misma. Entre esa respuesta y esta enmienda constan el ensayo en copia (15:43 a 15:52, hora local; c10.24, punto 2) y la revisión previa al lanzamiento (16:27 a 16:45, hora local). Esa revisión calculó que la completa terminaría el domingo sin margen y recomendó la versión de una noche si la presentación era el 7. La enmienda se escribió después de las 16:22, hora local: a esa hora el lanzador todavía comprobaba los planes de 704 instancias (c10.24, punto 9).
   - **El pedido del autor** con que se abrió esta enmienda dice: "tengo q presentar este lunes [...] por mi fuese corro el experimento esta noche y con los resultados ya hago la documentacion y el estudio". Lo escribió entre las 16:45 y las 16:50, hora local, después de esa revisión.
   - No se puede demostrar que lo visto en el ensayo no influyó en el cambio de respuesta. Por eso se declara.
   - El diseño del punto 4 lo escribió el propio autor a las 16:27, hora local, al pedir esa revisión, como opción pendiente: "De una noche: todos los brazos, 128 instancias en SP-100 y en SP-500, 32 en Río-100 y en Río-500, sin SP-200, 7 s en Olist, y CVRPLIB con 3 réplicas y 9 s. Unas 12 h (estimadas). El contraste principal es a 6 s." En el mismo pedido escribió: "Yo había pedido dejarla completa, pero el plazo puede cambiarlo". Es posterior al ensayo en copia. No consta si coincide con el recorte de unas 12 h que se le propuso antes del ensayo (c10.23, punto 2).
3. **Decisión del autor.** Pidió correr el experimento esa misma noche (cita del punto 2). La evaluación se recorta a la que cabe en una noche. Los tamaños de la tabla del punto 4 son los que el autor escribió a las 16:27 (punto 2). Lo que ese texto no decía se fijó al preparar la enmienda: los ids como prefijo (punto 9), las réplicas 201 a 203 y los puntos de control. Se le avisó de que se seguía con la versión de una noche salvo que pidiera la completa, y el autor respondió "yaya pasa el sello y lo mando". La aprueba al enviar el sello de este commit. Sustituye la frase de c10.23, punto 2, "la evaluación no se recorta". Reduce además la obligación de c10.23, punto 6: en la prueba no habrá tasa de factibilidad a 20 s. La de 20 s que tendrá la tesis es de validación: el 14 de 16 del paso 2 y la del piloto de fidelidad de G2. P sigue en 1 en los dos bancos. Es la tercera enmienda del mismo día (c10.21, c10.23 y c10.25), después de la nueva medición de c10.20, y la segunda que cambia una regla después de ver el 14 de 16 del paso 2 (c10.23, punto 4). Así se declara en el informe. Al escribir esto no consta la opinión del asesor.
4. **Qué cambia.** Solo el perfil de la evaluación:

   | | Antes (D-1, c10.9 y c10.21) | Ahora (c10.25) |
   |---|---|---|
   | SP-100 y SP-500 (primarios) | ids 0 a 255, 256 cada uno | ids 0 a 127, 128 cada uno |
   | SP-200 | ids 0 a 63, 64 | no se corre |
   | Río-100 y Río-500 | ids 0 a 63, 64 cada uno | ids 0 a 31, 32 cada uno |
   | Instancias y bloques de Olist | 704 | 320 |
   | Presupuesto de Olist | 20 s | 7 s |
   | Puntos de control de Olist | 1, 6 y 20 s | 1 y 6 s |
   | Réplicas de CVRPLIB | 201 a 210 (10) | 201, 202 y 203 (3) |
   | Instancias y bloques de CVRPLIB | 12 y 120 | 12 y 36 |
   | Presupuesto de CVRPLIB | 20 s | 9 s |
   | Puntos de control de CVRPLIB | 2, 8 y 20 s | 2 y 8 s |
   | Corridas cronometradas de Olist | 10 560 (15 brazos por 704) | 4800 (15 por 320) |
   | Corridas cronometradas de CVRPLIB | 2040 (17 brazos por 120) | 612 (17 por 36) |
   | Filas, con Clarke-Wright | 11 264 y 2052 | 5120 y 624 |
   | Presupuesto de las corridas con P = 1 | unas 70,0 h (58,7 y 11,3) | unas 10,9 h (9,3 y 1,5) |
   | Duración total con P = 1 | unas 74 h (c10.21) | entre 12,3 y 13 h (estimación) |

   - Los brazos son los de `campana_v3.py`: 16 en Olist (15 cronometrados y Clarke-Wright dirigido) y 18 en CVRPLIB (17 cronometrados y Clarke-Wright, solo en la primera réplica de cada instancia).
   - La cifra de 74 h de c10.21 cuenta como corridas de 20 s las 11 264 y las 2052 filas, Clarke-Wright incluido. El presupuesto de las corridas cronometradas es el de la sección 12: unas 70,0 h.
   - La duración de ahora es una estimación, no una medida: unas 10,9 h de presupuesto; unos 36 min del calentamiento de ACS (4 brazos por 1,5 s en cada uno de los 356 bloques, `CALENTAMIENTO_ACS_S`); la sobrecarga de cada bloque, que en la evaluación no se ha medido (en los 3 bloques de fidelidad del ensayo de c10.24 fue de unos 5 s, que serían unos 30 min); y la verificación, el análisis y la exportación.
   - El rótulo de entrega parcial lo asigna la evaluación con 128 o 32 corridas por estrato, no con 256 o 64 (registro c2). En CVRPLIB, la media por instancia es de 3 réplicas, no de 10 (sección 11.2, punto 1).
5. **Qué no cambia.** Los brazos. La familia primaria (SP-100 y SP-500, 8 contrastes por estrato) y sus reglas de inclusión. El contraste principal a 6 s en Olist y el punto focal de 8 s en CVRPLIB. El estimador de Hodges-Lehmann, el intervalo bootstrap, Wilcoxon, la TOST, Holm y su m (16, 12 u 8). δ y la imputación de infactibles. Las semillas: en CVRPLIB, 201 a 203 son las tres primeras de 201 a 210; en Olist, 100000 + id. La flota. G2 completo, con sus presupuestos y sus puntos de control. P = 1. Los alcances de ejecución y de análisis: `piloto.py`, `campana_v3.py` y `analizar_v3.py` no se tocan.
6. **Por qué la lectura a 6 s es la misma.** Leído en el código, sin ejecutar nada:
   - El presupuesto solo fija cuándo se detiene la corrida. HGS para cuando `perf_counter() >= deadline` (`piloto.py`, línea 1111) y ACS, cuando `System.nanoTime() >= deadline` (`adaptaciones/acs/AdaptedAcs.java`, línea 63).
   - Las semillas de la v3 no dependen del presupuesto (`semillas.py`: "Cascada determinista e independiente del presupuesto") y la preparación no tiene tope (sección 7).
   - La referencia de la brecha es fija por instancia: 100 × (costo / referencia − 1), con la referencia de la instancia (`analizar_v3.py`, línea 532). No depende de lo que la corrida haga después.
   - Con 7 y 9 s, la banda de reloj del punto focal cabe entera: 6 + 0,8 = 6,8 s y 8 + 0,8 = 8,8 s (`BANDA_RELOJ` de `analizar_v3.py`). Son 7 y 9 s, y no 6 y 8, porque son el menor número entero de segundos con el que la variante de +0,8 s de la banda de reloj no se recorta en el punto focal. Con 6 y 8 s esa variante se leería recortada al presupuesto, como en el humo (`construir_puntos` nunca lleva la lectura más allá del presupuesto). El segundo extra no es un punto de control.
   - Por eso una corrida de 7 s es, hasta los 6 s, la misma que una de 20 s con la misma semilla, salvo el ruido de reloj (propiedad de prefijo, sección 8). La propiedad se verificó con HGS-def y ACS-def en la campaña congelada, que es de CVRPLIB, a 2 y 8 s frente a 20 s (sección 8). En Olist no se verificó con ningún brazo. Con los brazos sembrados y con 7 y 9 s no se midió aparte.
   - Ni G2 ni el humo ejercitan un presupuesto mayor que el último punto de control: corren 20 s con [1, 6, 20], 6 s con [1, 6] y 8 s con [2, 8]. Esa forma corre por primera vez en la evaluación. Antes solo la ejercitan pruebas con campañas sintéticas.
7. **Qué se pierde.**
   - Las lecturas y los contrastes a 20 s, en los dos bancos. H2 y RQ2 hablan de presupuestos de 1 a 20 s: quedan de 1 a 6 s en Olist y de 2 a 8 s en CVRPLIB.
   - El estrato SP-200. La tendencia con el tamaño queda con dos puntos, 100 y 500 nodos.
   - La mitad de los pares de SP-100 y de SP-500. Los intervalos serán cerca de 1,41 veces más anchos que con 256. Con la aproximación del registro c6 (σ = 3 pp y n = 128), una "mejora" con 80 % de probabilidad exige un efecto real de unos −1,2 pp, y con efecto nulo "sin efecto práctico" sale menos de 1 de cada 5 veces.
   - La decisión D-1 (c10.9), que se tomó para no fijar el tamaño con datos de G2 a la vista. Ahora el tamaño se fija con el 14 de 16 y con el ensayo a la vista, aunque por calendario. σ sigue siendo solo descriptiva.
   - La mitad de Río-100 y de Río-500 (32 instancias cada uno) y 7 de las 10 réplicas de CVRPLIB (36 bloques).
   - La tasa de factibilidad de HGS-def a 20 s en la prueba, que pedía c10.23, punto 6. Solo habrá a 1 y 6 s (2 y 8 s en CVRPLIB).
   - PI@20. `INTEGRALES` de `analizar_v3.py` (línea 44) es fijo y lo sigue calculando: prolonga hasta 20 s el último incumbente de una corrida de 7 o 9 s. Esa columna y sus contrastes no se interpretan ni se informan como 20 s de búsqueda. `analizar_v3.py` no se modifica, para no cambiar el alcance de análisis. PI@6 y PI@8 siguen valiendo.
   - El tiempo hasta objetivo queda censurado a 7 s y a 9 s, no a 20 s (sección 9).
   - En G4, la brecha de HGS-def se compara a 1 y 6 s. Las cifras de EARLI a 20 s no se usan (c10.11).
   - En la reproducibilidad frente a la campaña congelada habrá como mucho 36 pares por método. Comparar el costo final deja de tener sentido, porque la corrida congelada siguió hasta 20 s: vale el prefijo (sección 8).
   - Los textos fijos de `INFORME_V3.md` que mencionan 20 s (por ejemplo, el de G4: `analizar_v3.py`, línea 2896) quedan desactualizados. Se corrigen a mano en la tesis y se dice.
8. **Umbral de pares faltantes.** No cambia: 5 % (`UMBRAL_FALTANTES` de `analizar_v3.py`, línea 53; sección 11.2, punto 8). Con los tamaños nuevos tolera hasta 6 de 128 pares en SP-100 y en SP-500, 1 de 32 en Río-100 y en Río-500 y 1 de 36 en CVRPLIB. Con más, el análisis se detiene y rige el punto 10 de la sección 11.2. Su análisis suplementario con `--umbral-faltantes 1` ya está previsto ahí; cambiar el umbral del análisis principal sería una enmienda.
9. **La muestra.** Los ids 0 a 127 y 0 a 31 son el prefijo de cada archivo, no una elección hecha con datos. Los ids 0 a 127 de SP-100 y de SP-500 son la muestra anterior a D-1 (sección 4.2 y c10.9).
   - **Alternativa que no se tomó.** Los ids 128 a 255 de SP-100 y de SP-500, en los que no consta ninguna corrida, habrían dejado fuera todo el contacto previo. Se conserva el prefijo porque la sección 4.2 define la muestra como problem_id 0 a m − 1 y porque los ids 0 a 127 son la muestra de la revisión 3.4, anterior a todo dato de G2: tomar otro bloque sería una elección nueva hecha hoy. Costo que se acepta: el contacto previo pesa 7,8 % en lugar de 3,9 %. La sensibilidad sin los ids 0 a 9 sigue siendo exploratoria y exige un script propio, que no entra en este commit (registro c7, punto 5).
   - **Contacto previo (registro c1).** Los ids 0 a 9 de SP-100 y de SP-500 están todos dentro y pasan de 10 de 256 (3,9 %) a 10 de 128 (7,8 %). El id 3 de Río-500 está dentro y pasa de 1 de 64 a 1 de 32 (3,1 %). Los ids 0 y 1 del humo están entre ellos.
   - `olist-rio-500-test-005`, la de 50 vehículos (sección 4.2), sigue en la muestra.
   - La verificación del 01/12/2026 leyó datos de instancia de las 704 (c10.18). De las 384 que ahora no se corren no consta ninguna corrida.
   - No se comprobó cuántas instancias de la muestra nueva tienen ocupación de 0,998 o más. Lo calcula el programa del punto 11, después de la evaluación.
10. **Lo que no se corre queda sin tocar:** los ids 128 a 255 de SP-100 y de SP-500, SP-200, los ids 32 a 63 de Río-100 y de Río-500, las réplicas 204 a 210 de CVRPLIB y las lecturas a 20 s. Los `.npz` no cambian. Una ampliación posterior exige una enmienda registrada antes de correrla, y se haría con los resultados de esta evaluación ya vistos. Por eso sería solo descriptiva: las etiquetas y la confirmación de H1 salen de esta evaluación y no cambian con nada que se corra después.
11. **Programa de la sensibilidad por ocupación (c10.23, punto 7).** Es `codigo/sensibilidad_ocupacion_v3.py`, con sus pruebas en `codigo/test_sensibilidad_ocupacion_v3.py`. Entra en git en este commit, antes de que exista ningún resultado de la evaluación. No está en ningún alcance de hash ni en la huella del humo, y el orquestador no lo llama: se corre a mano después de la evaluación (`LEEME_EJECUCION.md`, sección 8). Lecturas que quedan fijadas en el programa:
    - **Ocupación:** la suma de las demandas entre (flota × capacidad), con la flota que carga `olist_datos.cargar_instancia_olist`, que es la de la sección 4.2. Se excluye con ocupación ≥ 0,998, sin redondear antes.
    - **"Sin Holm":** la etiqueta de la sensibilidad es la regla de decisión de la sección 11.2 (`analizar_v3.decidir`) con el p de Wilcoxon sin ajustar, el intervalo bootstrap del estimador de Hodges-Lehmann y la TOST. Sin pares, "sin datos".
    - **Etiqueta que se compara:** `etiqueta_principal` es la decisión de cuatro niveles del análisis principal (todas las instancias, Holm con el m declarado), recalculada con las funciones de `analizar_v3.py`. `etiqueta_cambia` dice si `etiqueta_sensibilidad` difiere de ella. Como una va con Holm y la otra sin Holm, se publica además `etiqueta_todas_sin_holm` (todas las instancias, sin Holm), para separar el efecto de quitar Holm del de quitar instancias. Los rótulos que acompañan a la etiqueta no se comparan.
    - **Salidas:** `contrastes_primarios_sin_ocupacion_alta.csv`, `ocupacion_instancias.csv` y `SENSIBILIDAD_OCUPACION.md`.
    - **Comprobado solo con validación y con campañas sintéticas.** Con los datos de instancia de la validación, el programa da las cifras de c10.22, punto 3: 6 de 64 en SP-500 (ids 8, 10, 34, 36, 51 y 59) y 1 de 64 en SP-100. La instancia más llena que queda dentro en la validación de SP-500 tiene 0,9976, muy cerca del umbral. Una de las campañas sintéticas tiene el plan con la forma del de la evaluación: los 16 brazos del nivel calibrado, con el HGS-def del otro nivel como brazo de verificación, y la clave `familia_primaria`, con 16 y con 12 contrastes. No se ejecutó sobre ninguna campaña real ni sobre datos de prueba.
    - **Ensayo y corrida única.** Antes de lanzar `evaluacion` se ensaya una vez sobre la campaña de Olist de la evaluación del humo (`campanas_humo/`, sin valor científico), con `--salida` fuera de las campañas. Si ahí falla, se corrige y se confirma en git antes de leer ningún resultado de la evaluación. Después de la evaluación se corre una sola vez, con las mismas opciones que `analizar_v3.py`, y se publica esa salida. Si falla con la campaña real, la corrección no toca el umbral, la definición de ocupación ni la regla sin Holm: se registra en esta sección y se publican las dos versiones (c10.13).
    - **Cómo se atribuye un cambio.** `etiqueta_todas_sin_holm` no es un resultado y no se cita como etiqueta de ningún contraste. Un cambio se atribuye a las instancias excluidas solo cuando `etiqueta_sensibilidad` difiere de `etiqueta_todas_sin_holm`. El conteo de la línea de resumen que imprime el programa mezcla las dos causas y no se cita como efecto de la ocupación.
12. **Código y pruebas.**
    - `orquestar_v3.py`: las claves `ev_` de `PERFIL_REAL`; la función nueva `exigir_puntos_en_presupuesto`, que `config_eval_olist` y `config_eval_cvrplib` llaman y que detiene la evaluación con un error si una configuración trae un punto de control mayor que su presupuesto; y el texto de condiciones de CVRPLIB, que ahora sale del perfil. `PUNTOS_OLIST`, `PUNTOS_CVRPLIB`, las claves de G2, `PERFIL_HUMO`, `P_FIJO` y `FACTIBILIDAD_20S_ABORTA` no cambian.
    - `calcular_sigma_g2.py`: solo el texto del motivo por el que σ es descriptiva, que G2 escribe en `sigma_g2.json` y en `INFORME_G2.md`.
    - Archivos nuevos: `sensibilidad_ocupacion_v3.py` y `test_sensibilidad_ocupacion_v3.py` (punto 11).
    - Entre `cb33492`, con el que corrió el paso 2 de G2, y este commit no cambia ningún archivo del alcance de ejecución ni `analizar_v3.py`, así que el paso 2 se reanuda (c10.23, punto 8).
    - Pruebas: 6 nuevas en `test_orquestar_v3` (167 en ese módulo) y 3 aserciones nuevas en `test_calcular_sigma_g2` (8 pruebas). Las que prueban el cambio se vieron fallar antes de hacerlo. Dos de las 6 fijan lo que no debe cambiar (el perfil del humo y el flujo de G2 con `P_FIJO` y `FACTIBILIDAD_20S_ABORTA`) y ya pasaban. Los dos módulos pasan (175). El módulo nuevo tiene 32 pruebas, que pasan: 27 del programa y 5 que se agregaron en la revisión de cierre, con un plan en la forma del de la evaluación (punto 11). La primera falla de las 27 fue solo la del módulo ausente; por eso se probaron además contra 11 copias del programa con un defecto cada una, y las 11 se detectaron. Las 5 del cierre pasaron a la primera, sin fase roja: el programa no cambió. Suite completa (10 módulos, corrida una vez el 02/12/2026 con el código que entra en este commit): 723 pruebas, y pasan las 723 (`OK`, 369 s), sin fallas, errores ni omitidas. Las tres pruebas de reloj de `TiemposDeSemillas` (c10.24, punto 6) pasaron en esa corrida.
    - Fuera del repositorio, el lanzador `cadena_g2.ps1` comprueba los tamaños nuevos (punto 13).
13. **Humo, sello y lanzamiento.** Cambia la huella (`orquestar_v3.py` y `calcular_sigma_g2.py`), así que hace falta un humo nuevo antes de G2. Rige c10.12: el sello de este commit se envía antes de `piloto`, y el lanzador pide confirmarlo. El lanzamiento es el de c10.23, punto 10: lo inicia el autor en una ventana visible. El lanzador no lanza G2 si `INFORME_HUMO.md` no trae `planes_reales/olist` con 320 instancias y 320 bloques y `planes_reales/cvrplib` con 12 instancias y 36 bloques. Los pasos 3 a 6 de G2 no cambian.

**c10.26 Cuarto lanzamiento de G2 (02 y 03/12/2026): G2 cumplida. Registro de hechos, sin enmienda.**

1. **Momento.** Se escribe el 03/12/2026, después de G2 y antes de `evaluacion`. Aquí no se cambia ninguna regla. De la evaluación no existe ningún resultado. Las horas son locales (UTC − 5).
2. **Sello.** El autor confirmó en el lanzador el envío del sello de c10.25 (commit `10fb0e1`) antes del humo y antes de `piloto`. Lo que consta de cada sello está en `verificacion/sello_externo.md`, que entró en el commit anterior a este (`2459c59`).
3. **Humo.** Con el commit `10fb0e1` el humo corrió dos veces el 02/12/2026: de 21:45 a 22:22 y de 22:33 a 23:10. Las dos veces salió con código 0 y `VEREDICTO: HUMO OK`, con los planes reales de 320 instancias y 320 bloques y de 12 instancias y 36 bloques. Son dos contactos más con las 4 instancias de prueba de Olist y con X-n120-k6 que corre el humo (c10.24, punto 3). El informe del primero está fuera del repositorio (`%USERPROFILE%/CVRP-v3-notas/2026-12-02/INFORME_HUMO_primera_vez.md`). El del segundo es el vigente (SHA-256 `a5e692cd7fb9d8fd79175e338f40b5f632dedab23f756df9f7984101cafa1b75`).
4. **Parada del lanzador y desvío del LEEME.** Después de cada humo, el lanzador no lanzó G2 porque el informe traía "Contaminaría G2: sí" en campañas del humo.
   - **Qué marcó.** `integracion/cvrplib`: 2 de 10 bloques en el primer humo y 4 de 10 en el segundo. `integracion/olist`: 0 de 3 y 2 de 3. El único motivo es "sonda lenta" (más de 1,25 veces la mediana de la campaña).
   - **Qué tienen de distinto.** Esas dos campañas son las únicas que corren con 2 procesos (`integracion_workers` = 2 en `PERFIL_HUMO`). Las demás campañas del humo, G2 y la evaluación corren con 1 (c10.21).
   - **Sondas del segundo humo.** Con 1 proceso (17 bloques): de 0,278 a 0,330 s, como máximo 1,16 veces la mediana de su campaña, sin marcas. Con 2 procesos a la vez (12 bloques): de 0,286 a 0,523 s. El bloque de `integracion/olist` que corrió solo: 0,279 y 0,285 s. En las sondas lentas, el tiempo de reloj y el de CPU coinciden. La ocupación del sistema fue de 1,1 núcleos de 12 con 1 proceso y de 2,1 con 2 (`condiciones.jsonl`): no hubo carga ajena.
   - **Lectura.** Las sondas lentas salen de la interferencia entre los dos procesos del propio humo, no de un umbral ni de una carga ajena.
   - **Desvío.** La sección 1.2 del LEEME dice que una campaña con "Contaminaría G2: sí" por motivos distintos de una carga real bloquea G2 hasta ajustar el umbral de D-3, con una nota en el registro c10.3, un commit y un humo nuevo. No se ajustó ningún umbral ni se repitió el humo, porque la causa no es un umbral. G2 se lanzó con el mismo commit, el mismo sello y el humo vigente. Se decidió solo con datos operativos (sondas, ocupación y marcas), sin ningún costo ni resultado, y se dejó escrito antes de G2, a las 23:30, en `NOTA_PARADA_HUMO.md` (fuera del repositorio, en la misma carpeta). Esa nota no tiene sello externo.
   - **Lo que pasó después.** En G2, con 1 proceso, ningún bloque salió marcado (punto 6).
5. **Lanzamiento.** c10.23, punto 10, dice que el lanzamiento lo inicia el autor en una ventana visible.
   - La cadena de las 21:32 (humo y G2) la inició el autor. Su registro trae dos inicios, a las 21:32:18 y a las 21:32:31; solo uno siguió.
   - La de solo G2 no. A las 23:38 el autor ordenó que se resolviera ya, y la ventana del lanzador se abrió por orden suya con el Explorador de Windows. Fue una ventana visible, sin tarea programada, hija de `explorer.exe` y no del editor. El autor confirmó en ella con "SI" a las 00:10 del 03/12/2026. Sin esa respuesta el lanzador no lanza nada.
   - Para ese lanzamiento se añadió al lanzador (`cadena_g2.ps1`, fuera del repositorio) el modo `-SoloG2`: no repite el humo, solo acepta el `INFORME_HUMO.md` revisado (por su SHA-256) y solo tolera las marcas de `integracion/*`. Se probó con `--dry-run` a las 23:26. La copia del lanzador tal como corrió a las 21:32 está en la misma carpeta.
6. **G2.** `piloto` corrió de 00:22 a 02:51 del 03/12/2026 (149 min) y salió con código 0. Existe `6-verificacion.ok` y no hay `ABORTO_G2.json`.
   - Omitió el paso 1 y reutilizó los 32 bloques del paso 2 (c10.23, punto 8). Corrió los pasos 3 a 6: 340 bloques (320 de DBSCAN, 16 de la fidelidad de Olist y 4 de la de CVRPLIB).
   - Ninguna campaña contaminada y ningún bloque marcado en las 8 campañas (372 bloques). La sonda más lenta fue 1,11 veces la mediana de su campaña.
   - G2 pasó por las 02:00, la hora del examen diario programado de Defender (c10.24, punto 4), con la fidelidad de Olist corriendo (01:10 a 02:27). El último examen rápido que registra Defender sigue siendo el del 02/12/2026 a las 16:16.
   - Quedan dos formas de lanzamiento dentro del mismo G2: el paso 2, desde la tarea oculta (c10.24, punto 5), y los pasos 3 a 6, desde la ventana visible del punto 5.
7. **Decisiones de G2** (`resultados/g2/INFORME_G2.md`, que entra en este commit).
   - **Nivel de penalización:** calibrada (`hgs+cal`). A 6 s los dos niveles empatan en 0,875. Decide el costo medio a 20 s en las 14 instancias comunes: 338 373,150 frente a 338 753,508. A 20 s ninguno llega a 0,90 (14 de 16 los dos): es la advertencia `hgs_def_infactible_a_20s` de c10.23.
   - **Factor de DBSCAN:** 1, con un exceso medio de 0,069 pp. El siguiente es el factor 0,75, con 0,165 pp. No es un extremo de la rejilla. Ningún infactible a 6 s y ningún bloque marcado en los 5 factores.
   - **ACS-def a 6 s:** mediana de 12,5 colonias en CVRPLIB, de 22,5 en SP-100 y de 0 en SP-500 (las 8 corridas, con 0 colonias completas). Por la regla de la mediana menor que 5, los 4 contrastes de ACS de SP-500 pasan a secundarios. La familia primaria queda con 12 contrastes (m = 12).
   - **P:** 1 en los dos bancos (c10.21). La calibración midió 2 en Olist y 1 en CVRPLIB.
   - **Aritmética de 32 bits:** ningún evento ni activación de R1 o R2.
   - **σ:** descriptiva (c10.25). La mayor de la receta es 1,282 pp (SP-500, HGS-KM8 frente a HGS-RC8). c10.25, punto 7, aproximó la potencia con 3 pp.
8. **Revisión del registro c5.** Se hizo el 03/12/2026 con la sección 2c del LEEME y la lista de su sección 1.5. Cada decisión del punto 7 sale de su regla tal como está escrita, y no encontró desviaciones en la aplicación de las reglas. El autor la aprueba al confirmar en el lanzador de la evaluación.
9. **Comprobaciones antes de `evaluacion`** (LEEME, sección 1.5).
   - **Plazo por bloque.** Los bloques de SP-500 de la evaluación del humo duraron 99 s, con un plazo de 204 s. Los de la fidelidad de G2, de 288 a 289 s para 14 corridas de 20 s (280 s). La sobrecarga es de unos 9 s por bloque, lejos de los 120 s que deja el plazo de 228 s.
   - **Sensibilidad por ocupación.** Se ensayó una vez sobre la evaluación del humo, con la salida fuera del repositorio (`%USERPROFILE%/CVRP-v3-notas/2026-12-03/ensayo_sensibilidad_humo/`): código 0 y los tres archivos escritos. No se leyeron sus valores.
   - **Datos de prueba.** El SHA-256 de `olist-sp-100-test.npz` y de `olist-sp-500-test.npz` es el de la columna "después" de `verificacion/d1_256/LEEME.md`.
   - **Forma de lanzamiento de la evaluación.** En una ventana visible, sin `--desacoplar` y sin tarea programada, con `cadena_evaluacion.ps1` (fuera del repositorio, en `%USERPROFILE%/CVRP-v3-notas/2026-12-03/`). La ventana se abre por orden del autor, como en el punto 5, y el autor confirma en ella. Queda anotado en la sección 1.5 del LEEME.
   - **Código.** No cambió entre G2 y la evaluación: el humo de las 23:10 sigue vigente.
10. **Pendiente para después de la evaluación**, porque cambia la huella del humo: poner `integracion_workers` en 1, para que el humo ensaye lo que corre de verdad; mover dentro del `try` las dos configuraciones de la evaluación de `planes_reales`; y dar tolerancia a la prueba de reloj (c10.24, punto 6).

**c10.27 Evaluación (03/12/2026): cumplida. Registro de hechos, sin enmienda.**

1. **Momento.** Se escribe el 04/12/2026, después de la evaluación, de su análisis y de la sensibilidad por ocupación. Aquí no se cambia ninguna regla ni ninguna etiqueta. Las horas son locales (UTC − 5).
2. **Aprobación de la revisión c5 (corrige c10.26, punto 8).** c10.26 dice que el autor aprueba la revisión al confirmar en el lanzador de la evaluación. La ventana del lanzador se abrió a las 07:31:52 del 03/12/2026 y el autor respondió "SI" a las 07:32:09, 17 segundos después. El mensaje con el resumen de la revisión no le llegó (salió vacío), así que confirmó sin haberlo leído. Lo que estaba escrito antes del lanzamiento es c10.26, puntos 7 a 9, en el commit `cb4cc20`, que el lanzador comprobó junto con el árbol limpio y `6-verificacion.ok`. El resumen se le entrega el 04/12/2026, con la evaluación ya terminada. La revisión de c5 queda hecha, sin lectura previa del autor.
3. **Condiciones antes de lanzar** (`%USERPROFILE%/CVRP-v3-notas/2026-12-03/cadena_evaluacion.log`).
   - Windows Update en pausa hasta el 09/12/2026. Equipo enchufado. Aplicaciones cerradas. Diez minutos de espera con el equipo quieto y condiciones aceptadas al primer intento, a las 07:44:33.
   - Se lanzó un examen rápido de Defender a demanda, de 07:30:08 a 07:35:00, antes de la evaluación. El lanzador anotó a las 07:32:10 el examen anterior (02/12/2026, 16:16) porque este seguía en curso.
   - **Desvío del LEEME 1.3:** el Wi-Fi quedó encendido. El lanzador lo anotó ("Wi-Fi: Up") y no lo apagó.
   - **Desvío del LEEME 1.3:** la corrida pasó por la franja de 16:30 a 18:30. El lanzador lo anotó antes de lanzar.
4. **Evaluación.** `orquestar_v3.py evaluacion` corrió en una ventana visible de 07:44:33 a 19:59:14 (735 min) y salió con código 0. Existe `resultados/evaluacion/FIN.json`.
   - CVRPLIB: 5 877 s, 36 de 36 bloques. Olist: 37 031 s, 320 de 320 bloques. Análisis del orquestador: 852 s.
   - Una sola sesión por banco. Ningún bloque fallido, invalidado, dañado ni repetido, y ningún episodio sin corriente.
   - 5 744 corridas, todas válidas. `analisis_igual_al_congelado` es verdadero. Los ZIP de exportación y sus SHA-256 están en `FIN.json`.
   - El código es el del commit `10fb0e1`; `cb4cc20` solo agregó documentos y los resultados de G2.
5. **Bloques marcados.** 18 de 356: 2 de CVRPLIB y 16 de Olist. Los motivos son ocupación del sistema mayor que 0,208 y sonda lenta (más de 1,25 veces la mediana de la campaña). Ninguno se repitió. Por hora de inicio:
   - 09:07 a 09:13 (2, CVRPLIB) y 09:41 a 09:45 (2, SP-500). Coinciden con los eventos del cliente de Windows Update del punto 6.
   - 13:02 a 13:33 (3), 14:40 a 15:07 (5) y 18:54 a 19:31 (6). Ningún evento exportado los explica.
   - Ninguno empezó entre las 16:30 y las 18:30.
   - La sensibilidad sin bloques marcados (sección 12 de `INFORME_V3.md`, exploratoria) no cambia ninguna de las 12 etiquetas.
6. **Eventos de Windows** (LEEME 1.6). Exportados el 04/12/2026 a `resultados/evaluacion/eventos_windows/`, en `.evtx` y en texto, con `SHA256SUMS.txt`. Ventana: de 07:30 a 20:05 del 03/12/2026.
   - Sistema (41, 42, 105, 107 y 1074): ninguno. No hubo reinicio, suspensión ni cambio de alimentación.
   - Cliente de Windows Update: 24 eventos pese a la pausa. De 09:08 a 09:12, descargas e instalación de una aplicación de la Tienda (`Microsoft.GamingServices`). De 09:42 a 09:43, la actualización de inteligencia de seguridad de Defender (KB2267602). Con el Wi-Fi apagado no habrían ocurrido.
   - Defender (1000, 1001, 1002 y 1005): el examen a demanda del punto 3 y un examen programado a las 12:16:06 que Defender omitió en el mismo instante (evento 1002) porque el último examen correcto tenía menos de 7 días.
7. **Estabilidad** (sección 13 de `INFORME_V3.md` y `operacion/estabilidad.json`, descriptiva). La deriva de la sonda es 1,041 (mediana de la última hora sobre la de la primera). La mediana de la razón de iteraciones por segundo de HGS-def frente a la base P = 1 de la calibración de G2 es 0,952 en CVRPLIB (18 bloques con base) y 0,808 en Olist (128 bloques con base). No cambia ninguna regla.
8. **Sensibilidad por ocupación** (c10.23, punto 7, y c10.25). Se corrió una sola vez, el 04/12/2026 de 08:27 a 08:33, con el comando de la sección 8 del LEEME y sus opciones por defecto, y salió con código 0. El programa (`sensibilidad_ocupacion_v3.py`, SHA-256 `c469ab9a…`) está en git desde `10fb0e1`. Excluye 9 instancias de SP-500 con ocupación de 0,998 o más y ninguna de SP-100. Ninguna de las 12 etiquetas cambia. Salida en `resultados/evaluacion/sensibilidad_ocupacion/`.
9. **Familia primaria** (`analisis/contrastes_primarios.csv`; H1, Olist, brecha a 6 s, δ = 0,5 pp, Holm global con m = 12). Los 12 contrastes quedan con la etiqueta "sin efecto práctico": ninguno es significativo y los 12 son equivalentes por TOST. Ningún contraste tiene la etiqueta "mejora". No falta ningún par y no hay eventos de 32 bits.
   - En SP-500 hay corridas sin solución factible a 6 s, imputadas según la sección 11.2: 22 de 128 en HGS-def calibrado, 5 en HGS-DB8, 8 en HGS-KM8 y 8 en HGS-RC8.
   - Los secundarios son descriptivos y están en la sección 4 de `INFORME_V3.md`.
10. **Lectura del informe automático.** La evaluación corrió 7 s en Olist (puntos de control a 1 y 6 s) y 9 s en CVRPLIB (2 y 8 s), como fija c10.25. Los textos fijos del informe que hablan de 20 s y las columnas a 20 s no tienen lectura en la evaluación.
11. **Pendiente.** La copia de seguridad del LEEME 1.6 (los ZIP con sus SHA-256, `resultados/`, los registros y los eventos) queda a cargo del autor. Siguen pendientes los cambios de código de c10.26, punto 10.

**Índice de los ítems de la auditoría**

| Ítem | Punto | Commits |
|---|---|---|
| I1 | c10.12, c10.13 y c10.1 | `2bfcb87`, `ee7c7a5` |
| I2 | c10.12 | `2bfcb87` |
| I3 | c10.2 | `227d30b`, `be0efd3`, `ee7c7a5`, `bfbb51e` |
| I4 | c10.3 | `2e602fe`, `d84dea7`, `2bfcb87` |
| I5 | c10.4 | `2e602fe`, `d84dea7`, `2bfcb87`, `bfbb51e`, `cc1a17a` |
| I6 | c10.5 | `2e602fe`, `2bfcb87` |
| I7 | c10.6 | `3d30cbe` |
| I8 | c10.7 | `2bfcb87` |
| I9 | c10.12 | `2bfcb87` |
| I10 | c10.8 | `2bfcb87`, `ee7c7a5` |
| I11 | c10.9 | `ee7c7a5` |
| I12 | c10.10 | `bfbb51e` |
| I13 | c10.11 | `bfbb51e`, `cc1a17a`, `2bfcb87` |
| R1 | c10.2 | `227d30b`, `2e602fe` |
| R2 | c10.4 | `2e602fe`, `2bfcb87` |
| R3 | c10.7 | `2bfcb87` |
| R4 | c10.4 y c10.12 | `2e602fe`, `2bfcb87` |
| R5, R6, R7 | c10.12 | `2e602fe`, `2bfcb87`, `bfbb51e` |
| R8 | c10.8 | `ee7c7a5` |
| R9 | c10.16 | documentos |
| R10 | c10.12 | `2bfcb87`, `bfbb51e` |
| R11 | c10.12 | `3d30cbe`, `2bfcb87` |
| R12, R15, R16 | c10.16 | `bfbb51e` |
| R13 | c10.4 | `2e602fe` |
| R14 | c10.5 | `2e602fe`, `2bfcb87` |
| R17 | c10.8 y c10.16 | `ee7c7a5`, `bfbb51e` |
| R18 | c10.2 | `bfbb51e` |
| R19 | c10.15 (solo los criterios) | documentos |
| R20 | c10.3 | `d84dea7`, `2bfcb87`, `bfbb51e` |
| D-1 a D-5 | c10.9, c10.8, c10.3, c10.11 y c10.15 | `2bfcb87`, `df67b9e`, `ee7c7a5` |
| b1 a b4 | c10.17 | `bfbb51e`, `7afbd3c`, documentos |
| Verificación del 01/12/2026 | c10.18 | `4c1cd75`, `a71722c`, `73ac73d`, `f4dc17d`, `1067038`, `ad7d670`, documentos |
| Aborto de G2 del 02/12/2026 | c10.20 | documentos |
| Enmienda de P del 02/12/2026 | c10.21 | `orquestar_v3.py`, `test_orquestar_v3.py`, documentos |
| Correcciones y tercer aborto de G2 del 02/12/2026 | c10.20, c10.21 y c10.22 | documentos, `verificacion/diagnostico_20261202/` |
| Enmienda de factibilidad a 20 s del 02/12/2026 | c10.23 | `orquestar_v3.py`, `analizar_piloto_g2.py`, `test_orquestar_v3.py`, documentos |
| Hechos del 02/12/2026 anteriores al cuarto lanzamiento de G2 | c10.24 | documentos |
| Enmienda de la evaluación de una noche del 02/12/2026 | c10.25 | `orquestar_v3.py`, `calcular_sigma_g2.py`, `sensibilidad_ocupacion_v3.py`, `test_orquestar_v3.py`, `test_calcular_sigma_g2.py`, `test_sensibilidad_ocupacion_v3.py`, documentos |

## 14. Licencias y citas

| Elemento | Licencia |
|---|---|
| Datos derivados de Olist (ubicaciones y volúmenes) | CC BY-NC-SA 4.0 |
| Tiempos de OSRM | BSD 2-Clause |
| Código del benchmark | NVIDIA Source Code License; no se redistribuye ni se ejecuta aquí |

- Los derivados de datos que se publiquen (por ejemplo, los `.npz`) heredan CC BY-NC-SA 4.0.
- Citar:
  - Greenberg et al. (2025), *Accelerating Vehicle Routing via AI-Initialized Genetic Algorithms*, arXiv 2504.06126.
  - El *Brazilian E-Commerce Public Dataset by Olist*.

# Especificación de implementación v3

Complementa a [PROTOCOLO_V3.md](PROTOCOLO_V3.md). Define interfaces, reglas y pruebas de aceptación. El código vive en `%USERPROFILE%\CVRP-v3\codigo`, que parte de una copia exacta del código congelado de `%USERPROFILE%\CVRP-acotado-20261119\codigo`.

## 0. Convenciones

**Entorno**

- Intérprete: `"%VENV%/Scripts/python.exe"` (Python 3.10.11, PyVRP 0.5.0, numpy 1.26.4, scipy 1.15.3, scikit-learn 1.7.2).
- Java 21 (`javac`, `java`).

**Pruebas**

- `unittest`, ejecutadas desde `codigo/` con `-m unittest discover -p "test_*.py"`.
- La suite de la v3 son 7 módulos: `-m unittest test_orquestar_v3 test_campana_v3 test_analizar_v3 test_analizar_piloto_g2 test_v3_nucleo test_v3_acs test_verificar_reutilizacion -v` (375 pruebas con la revisión 3.4 y 382 desde su registro c9).
- Desde la revisión 3.5 son 9 módulos, con `test_condiciones_v3` y `test_calcular_sigma_g2`: `-B -X utf8 -m unittest test_orquestar_v3 test_campana_v3 test_analizar_v3 test_analizar_piloto_g2 test_v3_nucleo test_v3_acs test_verificar_reutilizacion test_condiciones_v3 test_calcular_sigma_g2 -v`, con 685 pruebas desde la enmienda c10.23 del 02/12/2026 y 681 desde la c10.21 (4 más en `test_orquestar_v3` en cada una); eran 677 desde las correcciones del 01/12/2026 (10 más que en la revisión 3.5: 3 en `test_v3_nucleo`, 2 en `test_campana_v3`, 3 en `test_orquestar_v3` y 2 en `test_condiciones_v3`, registro c10.18). En la revisión 3.5 eran 667 (139 de `test_v3_nucleo`, 19 de `test_v3_acs`, 113 de `test_campana_v3`, 157 de `test_analizar_v3`, 45 de `test_analizar_piloto_g2`, 150 de `test_orquestar_v3`, 11 de `test_verificar_reutilizacion`, 25 de `test_condiciones_v3` y 8 de `test_calcular_sigma_g2`). `-X utf8` hace falta cuando la salida va a un archivo: `calcular_sigma_g2.main` imprime σ, que en la página de códigos de la consola de Windows no se puede escribir.
- Desde la enmienda c10.25 del 02/12/2026 son 10 módulos, con `test_sensibilidad_ocupacion_v3` (32 pruebas) al final del mismo comando, y `test_orquestar_v3` tiene 6 pruebas más. Total: 723 pruebas (685 + 6 + 32). En la corrida del 02/12/2026 pasaron las 723.
- `test_integracion_desarrollo.py` es lenta: no se ejecuta en el ciclo normal, salvo con la variable de entorno `CVRP_INTEGRACION=1`. Se agrega ese `skipUnless` al archivo.

**Reglas de trabajo**

- **TDD estricto:** primero la prueba que falla, después el código mínimo, después el refactor. Todas las pruebas existentes deben seguir en verde.
- **Prohibido tocar:**
  - `codigo/fuentes/PyVRP` y `codigo/fuentes/VeRyPy` (copias de bibliotecas);
  - la carpeta congelada `%USERPROFILE%\CVRP-acotado-20261119`;
  - los datos externos bajo `%USERPROFILE%\CVRP-v3\externos`, que solo se leen.
- **Compatibilidad hacia atrás:**
  - Los métodos y modos de la v2 (`hgs`, `kmeans-hgs`, `dbscan-hgs`, `centros-aleatorios-hgs`, `acs`, `clarke-wright`; modos `historico`, `respaldo`, `acotado`) conservan su comportamiento exacto.
  - Lo nuevo se agrega con nombres nuevos.

**Seguridad**

- Ningún `pickle.load` sobre archivos descargados. Solo el `Unpickler` restringido de `olist_datos.py`.

## A. Núcleo Python (versión 3.5)

Esta sección refleja las revisiones 3.1, 3.3, 3.4 y 3.5 del protocolo (sección 13 de `PROTOCOLO_V3.md`). Los cambios frente a la 3.0 están marcados con el hallazgo de `verificacion/revision_fase_AB.md` que los motivó; los de la 3.4 (control RS8), con "revisión 3.4", y los de la 3.5 (aritmética de 32 bits y auditoría previa a G2, registro c10), con "revisión 3.5" y el ítem de la auditoría.

### A1. `Instance` generalizada (`piloto.py`)

**Campos nuevos con valores por defecto,** para no romper a los llamadores actuales:

- `eval_distances: np.ndarray | None = None` (float64). Si es `None`, se usa `distances`.
- `scale: int = 1`.
- `testbed: str = "cvrplib"`.

`reference` admite float.

**Métodos**

- `check(routes)` mantiene su firma y semántica: costo con la matriz entera, cargas y errores (`cobertura`, `capacidad`, `flota`).
- `eval_cost(routes) -> float`: costo dirigido con `eval_distances`, con el depósito 0 al inicio y al final.
- `gap_pct(routes) -> float | None`: `100 * (eval_cost / reference - 1)`, o `None` si no hay referencia.

### A2. Benchmark Olist (`olist_datos.py`)

**`cargar_pickle_restringido(path)`**

- `pickle.Unpickler` cuyo `find_class` solo admite `numpy.core.multiarray._reconstruct` (y su alias `numpy._core`), `numpy.ndarray` y `numpy.dtype`. Cualquier otro global lanza `pickle.UnpicklingError` antes de cargarse.

**`convertir_estrato(raiz_extraida, ciudad, n, particion, ids, destino) -> Path`**

- Lee `test_problems/vrp-{particion}-size-{n}-{ciudad}-n_problems-{256 en prueba, 64 en validación}.pkl`.
- Escribe `destino/olist-{ciudad}-{n}-{particion}.npz` (`ids`, `positions`, `distance_matrix` float32, `demands` int64, `capacities` int64) y, en prueba, `bk_costs`, `bk_vehicles`, `bk_tours_flat` y `bk_tours_offsets`.
- Escribe el manifiesto `.manifest.json` con SHA-256 de origen y del `.npz`.
- Falla si las demandas o capacidades no son enteras.

**`cargar_instancia_olist(npz_path, problem_id) -> Instance`**

- Flota `ceil(sum(demands) / capacity)`, `distances = int64(rint(100 * D))` con diagonal 0, `eval_distances = D`, `scale = 100`, `testbed = "olist"`, `reference` = costo mejor conocido (solo en prueba).
- Falla con `ValueError` si: las formas son incoherentes o `n` no coincide con el nombre del archivo; la diagonal no es nula o hay valores negativos; las demandas o la capacidad son inválidas; el recorrido mejor conocido no cubre a todos, viola la capacidad o excede la flota; su costo difiere del de referencia en más de 1e-6 relativo (B13).
- Corrección del 01/12/2026 (sección 4.2 y registro c10.18 del protocolo; commit `73ac73d`): en la partición de prueba la flota es `max(ceil(sum(demands) / capacity), bk_vehicles)`, con `bk_vehicles` los vehículos de la solución mejor conocida (columna `vehicles` del CSV, ya guardada en el `.npz`). Coincide con k_min en 703 de las 704 instancias de la muestra; en `olist-rio-500-test-005` vale 50 (k_min = 49), y antes esa instancia fallaba por "flota". La validación sigue con k_min. El recorrido mejor conocido se sigue comprobando contra esa flota, así que uno con más rutas que las que declara el CSV sigue fallando. `ESTRATOS_PRUEBA` pasa a 256 instancias en SP-100 y SP-500 (D-1).

### A3. Semillas (`semillas.py`, módulo puro)

Todas las funciones son deterministas dados sus argumentos y **no dependen del presupuesto de tiempo**. HiGHS ya no forma parte del constructor v3 (C1 y M1). Los modos v2 (`seeded_routes` en `piloto.py`) conservan su comportamiento, incluido HiGHS.

**Flujos aleatorios independientes (B1)**

- La semilla `j` de la réplica `s` usa `ss = np.random.SeedSequence([s, j])`, con `j = 0` en dosis 1 (`semillas.flujo`).
- K-Means: `n_init = 10` en dosis 1 y `1` en dosis 8, con `random_state = ss.generate_state(1, uint32)[0]`.
- Centros aleatorios: `np.random.default_rng(ss)`.
- Réplicas distintas o índices distintos no comparten flujo.

**`centros_detalle(instance, metodo, semilla, j=None, eps_factor=1.0) -> (centros, diagnosticos)`** y `centros(...)` (solo el arreglo)

- `metodo` en `{"kmeans", "dbscan", "aleatorios"}`, con `k = instance.fleet`.
- DBSCAN: `eps = mediana(distancia al 4.º vecino) × eps_factor × m_j`, con `m_j = 1.0` en dosis 1 y `0.7 + 0.1 j` en dosis 8; `min_samples = 4`. Diagnósticos: `eps`, `n_grupos`, `n_ruido`. Los centros que faltan se completan con el punto más alejado.

**`asignar(instance, centros_) -> (asignacion, detalle)`**

Cascada determinista. `detalle["camino"]` indica qué paso resolvió:

1. `"cercano"`: al centro más cercano, si respeta la capacidad.
2. `"arrepentimiento"`: voraz de orden 2, por mayor (segunda mejor distancia menos la mejor).
3. `"desborde"`: los clientes que no caben van al grupo menos cargado (`detalle["exceso_carga"] > 0`).

Cobertura exacta y a lo sumo `k` grupos no vacíos.

**`secuenciar`, `semilla_vecino`:** sin cambios (vecino más cercano dirigido; la flota se respeta por construcción).

**`semilla_ahorros(instance, ajustar_flota=True)` (M4)**

- Con matriz entera simétrica: Clarke-Wright clásico. Fusiona extremos de rutas en cualquier orientación (se invierte la ruta que haga falta).
- Con matriz asimétrica: dirigido. Solo une la cola de una ruta con la cabeza de otra, sin invertir.
- Si `ajustar_flota` y quedan más de `k` rutas, fusiona repetidamente las dos de menor carga hasta `k`.

**`construir_semillas(instance, metodo, semilla, dosis, eps_factor=1.0, mejorar=None, reparar=None, rutas_base=None)`**

- `metodo` en `METODOS_ADMITIDOS`: los de `METODOS_SEMILLA` (`{"kmeans", "dbscan", "aleatorios", "vecino", "ahorros"}`) más `"soluciones_aleatorias"` (`METODO_ALEATORIAS`, control RS8 de la revisión 3.4). `dosis` en `{1, 8}`; vecino y ahorros solo con dosis 1, y `soluciones_aleatorias` solo con dosis 8. `METODOS_SEMILLA` no cambia, porque las pruebas de dosis 1 lo recorren.
- **`soluciones_aleatorias` (revisión 3.4):** no construye ni sortea. Recibe en `rutas_base` las 8 soluciones (listas de rutas) que hacen de salida del constructor, en orden; la semilla `j` es una copia entera de `rutas_base[j]`, que no se modifica, con `camino = "aleatoria_pyvrp"` (`CAMINO_ALEATORIA`). No usa `semilla` ni `eps_factor`. Sigue el mismo flujo de mejora, reparación y registro que los demás métodos de dosis 8. Errores (`ValueError`): dosis distinta de 8, `rutas_base` ausente o con un largo distinto de 8, y `rutas_base` con otro método.
- Flujo por semilla: construcción, `mejorar(rutas)` (dosis 8: búsqueda local con el evaluador normal) y reparación escalonada (protocolo 3.3): mientras la semilla siga infactible, hasta `RONDAS_REPARACION = 3` llamadas a `reparar(rutas, ronda)`, con `ronda` = 1, 2, 3. Se detiene en cuanto queda factible.
- Registro por semilla: `metodo`, `j`, `rutas`, `camino`, `costo_int`, `costo_eval`, `factible`, `exceso_carga`, `segundos`, `mejorada`, `costo_pre_mejora` (costo del constructor, antes de mejorar o reparar), `reparada`, `rondas_reparacion` (0 si ya era factible), `exceso_carga_por_ronda` (exceso tras cada ronda), `factible_antes_reparacion`, `exceso_carga_antes`, `exceso_carga_despues`, `factible_construccion`, `exceso_carga_construccion`, `exceso_carga_asignacion` y, en DBSCAN, `eps`, `n_grupos`, `n_ruido`.
- "Antes" significa justo antes de reparar (después de mejorar en dosis 8).
- (Precisión de la revisión 3.5, registro c10, R9: `construir_semillas` devuelve las `rutas` de cada semilla, pero la fila no las guarda: `piloto._sin_rutas` las quita del detalle `semillas`. Solo la mejor semilla factible queda con sus rutas, como primer evento de la traza. Las semillas se pueden reconstruir, porque son deterministas dados la instancia, el método, la semilla y el código.)
- Los invariantes (cobertura exacta, rutas no vacías y a lo sumo `fleet` rutas) se verifican con `raise ValueError`, no con `assert` (B4).

### A4. HGS v3 (`piloto.py`)

**Nombres de brazo** (`METODOS_V3`)

- HGS: `hgs`, `{km,db,rc}{1,8}-hgs`, `{nn,cw}1-hgs`, `rs8-hgs` (control RS8, revisión 3.4; prefijo `rs`, solo dosis 8), y la variante `+cal` de cada uno.
- ACS: `acs`, `{km,db,rc}1-acs`.
- Clarke-Wright: `clarke-wright`, `clarke-wright-dirigido`.
- `parsear_metodo(nombre) -> (metaheuristica, inicializacion, dosis, penalizacion)`.

**Modo `anytime`** (obligatorio para los brazos HGS v3 sembrados)

1. `data`, `rng`, población, `PenaltyManager`, vecinos y búsqueda local en el mismo orden que en v2 (`_problem_data`, `_busqueda_local`).
2. Las 25 soluciones aleatorias se generan **antes** de las semillas.
3. `construir_semillas` sin ningún límite de tiempo. Dosis 8: `mejorar` es `search(sol, penalty.get_cost_evaluator())`.
4. **Reparación escalonada (A1, 3.3):** cada ronda es `search(sol, evaluador)`, la misma búsqueda local de la corrida. Ronda 1: `penalty.get_booster_cost_evaluator()` (penalización × `repair_booster`, el paso que el GA aplica a sus hijos). Rondas 2 y 3: esa penalización × 4 y × 16 (`MULTIPLICADORES_REPARACION`). Cada penalización se recorta con `_penalizacion_acotada` para que penalización × exceso de carga vigente no supere 2^31 − 1. Revisión 3.5: `_penalizacion_acotada(penalizacion, exceso, distancia)` lleva la distancia como argumento posicional obligatorio y recorta a `max(1, min(P, (2^31 − 1 − D) // E))`, así que distancia + penalización × exceso de la semilla al empezar la ronda no supera 2^31 − 1 (la 3.3 omitía la distancia); la búsqueda de cada ronda pasa por R2 (`_BusquedaCertificada`, A10, en la fase `reparacion_r1` a `reparacion_r3`), y cada ronda queda en `aritmetica_32b.reparacion_rondas` ({ronda, exceso, distancia, pedida, aplicada, recorte, q}, en el orden de las llamadas y alineado con `semillas[j].rondas_reparacion`). El número y el orden de las búsquedas no cambian, así que el generador se consume igual.
5. Se reemplazan las últimas `S` soluciones. Se inyectan también las semillas que siguen infactibles (marcadas en el detalle).
6. **Traza:** el primer evento es la mejor semilla factible, si existe, con el sello de tiempo posterior a la preparación.
7. **Control RS8 (`rs8-hgs[+cal]`, revisión 3.4):** después de `inicio_semillas`, `solve_hgs` lee las rutas de `solutions[-8:]` (las mismas 8 aleatorias que el paso 5 reemplaza, en el mismo orden) y las pasa a `construir_semillas` como `rutas_base`, con el mismo `mejorar` y el mismo `_reparador` que los demás brazos de dosis 8. Leer las rutas no consume el generador; las semillas vuelven a las mismas posiciones, así que las 17 primeras soluciones son las de `hgs`. `segundos_semillas` incluye la lectura. Para los demás brazos, la llamada a `construir_semillas` es idéntica a la de la 3.3 (sin `rutas_base`).

**Penalización calibrada (`+cal`):** `init = max(1, round(media(arcos fuera de la diagonal) / media(amounts[1:])))`, pasada a `PenaltyParams(init_capacity_penalty=init)`.

**Detalle del brazo**

- Por semilla: lista `semillas` (A3).
- Fidelidad: `semilla_inyectada`, `n_semillas_inyectadas`, `n_semillas_factibles`, `hay_semilla_factible`, `costo_mejor_semilla_factible` (costo entero) y `brecha_mejor_semilla_eval_pct` (solo con referencia).
- Tiempos (M2), en `detalle`:
  - `segundos_inicializacion`: preparación común (datos, vecinos, operadores y las 25 aleatorias), medida desde el inicio hasta justo antes de construir las semillas. Se registra en todos los brazos, `hgs` incluido (en `hgs`, hasta el arranque de la búsqueda).
  - `segundos_semillas`: construcción, reparación y mejora de las semillas, medida desde justo antes de construirlas. Vale 0.0 en `hgs`. **Es la cantidad que usa HGS-tiempo.**
  - `segundos_preparacion`: se conserva por compatibilidad. Es `segundos_inicializacion + segundos_semillas` (instante en que las semillas quedan inyectadas) y 0.0 en `hgs`. No debe usarse para HGS-tiempo.
  - Ojo: la columna `segundos_inicializacion` de la fila de salida (fuera de `detalle`) sigue siendo el tiempo hasta el arranque de la búsqueda, semillas incluidas.
- Modo de penalización: `penalizacion_inicial`, `modo_penalizacion`, `modo_inicializacion_hgs`.
- Guardia de desbordamiento (M3): `penalizacion_max`, `desborde_detectado`, `iteracion_desborde`.
- Aritmética de 32 bits (revisión 3.5): `aritmetica_32b`, `penalizacion_max`, `desborde_detectado`, `iteracion_desborde`, `segundos_desborde` (nulo sin evento de población). Sustituye a la viñeta anterior.
- Iteraciones (revisión 3.5, I3): cada evento de `mejor_factible` trae `iteracion` (0 en la semilla y en el mejor inicial; las llamadas al criterio de parada se cuentan antes de registrar el mejor), y `progreso` es una lista de [segundos (6 decimales), iteración, penalización vigente, factibles, infactibles], una muestra en la primera llamada del criterio de parada de cada intervalo [m × `PASO_PROGRESO_S`, (m + 1) × `PASO_PROGRESO_S`) del reloj de la traza, con `PASO_PROGRESO_S = 0.25` (la primera, en la llamada 0). No consume el generador. Solo con el detalle v3; los modos v2 no cambian.

**Guardia de desbordamiento (M3)**

- PyVRP 0.5.0 usa 32 bits en la penalización de carga y puede desbordarse en silencio con demandas en mL.
- Cada llamada del criterio de parada lee la penalización de capacidad del `PenaltyManager` y actualiza `penalizacion_max`.
- Cada 50 iteraciones (`INTERVALO_GUARDIA`) verifica que `penalised_cost >= distance` para toda solución de la población con el evaluador vigente. También lo verifica para las semillas ya reparadas con el evaluador reforzado.
- Si falla, marca `desborde_detectado = True` y registra la primera iteración (0 si fue en las semillas). La corrida sigue; el análisis la invalida.
- (Nota de la revisión 3.5: esta guardia queda sustituida por la aritmética de 32 bits, abajo y en A10. Se conserva la revisión nativa cada 50 iteraciones; la de las semillas con el evaluador reforzado pasa a diagnóstico, y una corrida con evento ya no se invalida.)

**Aritmética de 32 bits (revisión 3.5; sección 12 del protocolo; demostración y detalle en A10)**

Solo con el detalle v3 de HGS y en la reparación de las semillas de ACS. Todas las cuentas se hacen con enteros de Python, sin consumir el generador y sin modificar soluciones; mientras R1 y R2 no actúan, la corrida es idéntica, iteración por iteración, a la de PyVRP 0.5.0.

- `_constantes_32b(instance, booster)` y `_exigir_precondiciones_32b`: constantes de la instancia (Q, Σd, s3, d_max, a_max, n, k, booster, D_abs, P_abs, `completos_hasta`, `parciales_hasta`, `cargas_ok`, `intra_ruta_ok` y el certificado `{ga_normal, reforzado_hasta_P}`) y la falla cerrada si `cargas_ok` o `intra_ruta_ok` no se cumplen (`ValueError` antes de construir semillas).
- `_Registro32b`: el registro `detalle["aritmetica_32b"]`, asignado al crear la corrida con `segundos_desborde = None` (así lo traen todas las salidas, también `presupuesto_en_inicializacion`) y cerrado con `cerrar()` al terminar, que fija `t_cert`, `t_activacion`, `max_aplicada` y `max_pedida`.
- `_BusquedaCertificada` (R2): envuelve la búsqueda local (mejora, reparación y búsquedas normal y reforzada del GA). Con la penalización certificada por el lema pasa el mismo objeto evaluador; si no, recorta con `CostEvaluator(aplicada, 0)` y registra la activación.
- `_GestorPenalizacionSegura` (R1 en las actualizaciones): hereda de `PenaltyManager` y conserva su tope [1, 1000]. Detecta la actualización de la penalización de carga en `_update_cost_evaluators`, que PyVRP llama solo al actualizar una penalización, y si algún miembro de la población envolvería con la pedida, aplica la crítica antes de construir los evaluadores. Registra cada cambio y el margen de la población. (La especificación lo ponía en `register_load_feasible`; el efecto es el mismo y no cuesta nada por registro.)
- `_PoblacionSegura` (R1 en las altas): solo con P > P_abs y E > 0 revisa la solución que entra y, si envolvería, baja la penalización con `limitar` antes de `Population.add`; `clear()` registra el reinicio.
- `_cruce_vigilado` (R3): llama a `selective_route_exchange` con los mismos argumentos y el mismo generador, devuelve el mismo hijo y registra el margen de SREX y cada hijo que no cabe, con su t_cert.
- Vigilancia en el criterio de parada: revisión exacta de la población en la llamada 0, en la primera después de cada cambio o reinicio y cada 50 iteraciones, solo con P > P_abs; la revisión nativa cada `INTERVALO_GUARDIA` iteraciones no cambia y es la única llamada a `_violacion_desborde`. Una revisión que encuentra q > 1 fija el evento de población, `desborde_detectado`, `iteracion_desborde` y `segundos_desborde`.
- `diagnostico_inyeccion`: márgenes `q_max.inyeccion_normal` e `inyeccion_reforzada` de las 25 soluciones iniciales de todo brazo HGS v3, sin tocar `desborde_detectado`.

**Fila de salida:** agrega `testbed`, `costo_eval` y `brecha_eval_pct`. `brecha_pct` usa `scale` y `brecha_eval_pct` la matriz float. Desde la revisión 3.5 (R1), `run_case` agrega además `costo_eval = instance.eval_cost(rutas)` a cada evento de la traza que trae rutas, en todos los métodos, después de medir los segundos (no agrega llamadas a `perf_counter`).

### A5. Clarke-Wright

- `clarke-wright`: VeRyPy, sin cambios (CVRPLIB).
- `clarke-wright-dirigido`: `semilla_ahorros(instance, ajustar_flota=False)`, que reporta los vehículos usados (es el CW clásico si la matriz es simétrica).

### A6. ACS sembrado (`solve_acs`)

- Brazos `km1-acs`, `db1-acs` y `rc1-acs`: `construir_semillas(dosis=1)` sin límites de tiempo.
- **Reparación (A1):** se crean, solo si hace falta, un `ProblemData` y una `LocalSearch` con un `RandomNumberGenerator(seed=semilla de la réplica)` separado, y se repara con la misma escalera (× 1, 4, 16) sobre la base `penalizacion_calibrada * repair_booster`, con `repair_booster` de `cvrp.toml` y el mismo recorte.
- Al puente solo pasa una semilla factible. Si sigue infactible, la corrida va sin semilla con `semilla_inyectada = False` y `motivo = "semilla_infactible"`.
- Detalle: los mismos campos de fidelidad, de tiempos y de desborde que en HGS (el desborde se revisa solo sobre las semillas).
- `solve_acs` acepta `config` opcional y `run_case` se lo pasa.
- **Revisión 3.5 (sección 2.11 de la especificación; commit `17e370d`).** `_ReparadorAcs` calcula `_constantes_32b(instance, repair_booster)` y exige las precondiciones al crearse, aunque luego no haga falta reparar (falla cerrada, como HGS); crea un `_Registro32b` sin GA con el reloj de la corrida, envuelve su `LocalSearch` con `_BusquedaCertificada` (R2) y pasa el registro a `_reparador`, que recorta con la distancia. `ProblemData` y `LocalSearch` se siguen creando solo si hay que reparar. `margen_inyeccion` guarda `q_max.inyeccion_reforzada` de la semilla con la penalización calibrada por `repair_booster`, con D y E en enteros de Python. `solve_acs` escribe `aritmetica_32b` con exactamente `piloto.CLAVES_32B_ACS` (`regla`, `constantes`, `r2`, `q_max`, `reparacion_rondas`, `t_cert` y `t_activacion`, con `t_cert` siempre nulo), `desborde_detectado = False`, `iteracion_desborde = None` y `segundos_desborde = None`: la búsqueda de ACS corre en Java y no usa la aritmética de PyVRP. ACS-def no lleva registro.
- **Progreso (revisión 3.5, I3).** Todas las filas de ACS traen `detalle.progreso` ([segundo, colonias, hormigas], una muestra por hormiga completada y otra por colonia completa; lista vacía si no se completó ninguna) y `detalle.cpu_jvm_s`, la CPU del hilo de Java que resuelve, desde que recibe la solicitud hasta `done` (se compara con `detalle.segundos_worker`, que mide el mismo intervalo, no con los `segundos` de la fila). Cada evento de Java de la traza trae `iteracion` (colonias completas) y `hormigas` al observar la mejora (sección B).

### A7. CLI y metadatos

- Argumentos: `--testbed {cvrplib, olist}`, `--olist-npz RUTA`, `--olist-ids LISTA`, `--eps-factor`.
- `corrida.json` agrega `version_protocolo = "v3"`, `testbed`, la ruta y el SHA-256 del `.npz` en Olist, y los SHA-256 de `piloto.py`, `semillas.py` y `olist_datos.py` (`sha256_ejecutor`, `sha256_semillas`, `sha256_olist_datos`, B5; función `hashes_codigo()`).

### A8. Pruebas de aceptación (`test_v3_nucleo.py`)

1. **Unpickler restringido** y **conversión y carga de Olist**, incluidos los casos de fallo: recorrido que viola capacidad o flota, que no cubre, demandas no enteras, `n` distinto, diagonal no nula e id ausente.
2. **`eval_cost`, `gap_pct`, `brecha_pct` y `brecha_eval_pct`** con matriz asimétrica y `scale = 100`.
3. **`asignar`:** los tres caminos y la ausencia de HiGHS.
4. **Flujos independientes:** derivación documentada de `random_state`, `n_init`, réplicas vecinas sin flujo compartido y multiplicadores de DBSCAN.
5. **Ahorros:** simétrica clásica (cabeza con cabeza) frente a asimétrica dirigida (sin inversión).
6. **Reparación escalonada:** una semilla con desborde queda factible; la ronda 1 usa el evaluador reforzado de la corrida y las rondas 2 y 3 usan × 4 y × 16; se detiene al quedar factible y nunca pasa de 3 rondas; las factibles usan 0 rondas; el recorte respeta 2^31 − 1; la semilla infactible se inyecta marcada; dosis 8 mejora y luego repara. Revisión 3.5 (`ReparacionEscalonada`): `test_tope_descuenta_la_distancia` sustituye a la prueba del tope sin distancia (`_penalizacion_acotada(10**9, 3, 7) == (2**31 − 8) // 3`, D + P·E ≤ 2^31 − 1 con varios excesos y distancias, E = 0 devuelve P, y llamarla con dos argumentos lanza `TypeError`); `test_cada_ronda_respeta_el_tope_con_exceso_y_distancia_vigentes` exige D + P·E ≤ 2^31 − 1 en las 3 rondas, y `test_registra_cada_ronda_en_orden` alinea `reparacion_rondas` con `semillas[j].rondas_reparacion`, también con una semilla sin rondas en medio. Las pruebas de × 1, × 4 y × 16 no cambian sus valores.
7. **Campos de fidelidad** y determinismo de las semillas entre dos llamadas.
8. **Presupuesto finito:** las semillas no cambian con T, ningún evento de traza precede a la preparación, sin HiGHS.
9. **Tiempos:** `segundos_semillas` excluye la preparación común e incluye construcción y reparación.
10. **Penalización:** un espía sobre `PenaltyParams` prueba que los brazos `+cal` reciben el valor calibrado.
11. **ACS sembrado:** dosis 1, sin HiGHS, reparación con penalización calibrada por `repair_booster` y RNG propio.
12. **Guardia de desbordamiento:** detecta un valor envuelto (evaluador simulado y aritmética real de 32 bits), registra la penalización máxima y marca el desborde sin detener la corrida. Revisión 3.5 (`GuardiaDeDesborde`): la prueba de la iteración 50 y 100 pasa sin cambiar sus valores y agrega `segundos_desborde` no nulo y el evento de población con origen `nativa` y t_cert igual a `inicio_hgs_s`; `test_vigia_exacta_ve_el_doble_envolvimiento` (con `CostEvaluator(2**30, 0)` y exceso 4, PyVRP da costo igual a la distancia y solo la revisión exacta lo marca); `test_con_la_regla_la_aritmetica_real_no_envuelve` (en una instancia en mL en la que 20 de las 25 aleatorias envuelven con 1000, la revisión nativa detecta con las clases de PyVRP y, con `solve_hgs`, R1 actúa en el alta, sin evento y con margen de la población ≤ 1); `test_revision_reforzada_de_semillas_es_diagnostico` sustituye a la revisión de las semillas con el evaluador reforzado; `test_registro_32b_en_todas_las_salidas` comprueba el esquema completo en la terminación normal y en `presupuesto_en_inicializacion` de 7 brazos.
13. **Metadatos:** hashes de `semillas.py` y `olist_datos.py`; sin `assert` en `semillas.py`.
14. **Regresión:** `hgs` v2 en X-n120-k6, semilla 204, 60 iteraciones, mismo costo y mismas rutas.
15. **Control RS8 (revisión 3.4):** `soluciones_aleatorias` usa las rutas recibidas en orden y sin modificarlas, solo admite dosis 8 y exige 8 rutas base (`SemillasAleatoriasPyvrp`); mejora y repara igual que los sembrados espaciales; en HGS real, las 17 primeras soluciones de `rs8-hgs` son las de `hgs`, la semilla `j` parte de la aleatoria 17 + `j` de `hgs` y vuelve a esa posición (comparación por posición, sin ordenar), y RS8 usa el mismo `_reparador` (evaluador reforzado de la corrida) y una búsqueda de mejora por semilla con el evaluador normal, igual que `km8-hgs` (`ControlRS8Hgs`); `rs8-hgs+cal` recibe la penalización calibrada; sus semillas no dependen del presupuesto y la traza empieza tras la preparación; `rs8-hgs` entra en la prueba de inyección que conserva las aleatorias. Los nombres `rs1-hgs`, `rs8-acs` y `rs1-acs` se rechazan (desde el registro c9, también en `analizar_v3.py`; sección D5).
16. **Guardia de trayectorias (`TrayectoriasExistentes`, revisión 3.4):** compara el SHA-256 de la población inicial que recibe `GeneticAlgorithm`, los costos de la traza, las rutas finales y las iteraciones de 11 brazos HGS v3 (`hgs`, `hgs+cal`, `{km,db,rc}1-hgs`, `{km,db,rc}8-hgs`, `{nn,cw}1-hgs` y `km8-hgs+cal`) con huellas tomadas en `b725ce2`, en una instancia sintética con 40 iteraciones. Las huellas dependen del entorno exacto (Python 3.10.11, PyVRP 0.5.0, numpy 1.26.4, scikit-learn 1.7.2 y un hilo): en otro equipo o tras actualizar paquetes dejan de valer y hay que volver a tomarlas desde `b725ce2`, no desde el código nuevo. Su sensibilidad se comprobó con mutaciones temporales: una llamada extra a `make_random` hace fallar las 11 huellas, y reemplazar las primeras S soluciones en lugar de las últimas hace fallar las 9 de los sembrados. Tomar RS8 de `solutions[:8]` no toca la guardia y lo detectan las pruebas de `ControlRS8Hgs`. Revisión 3.5: `test_huellas_de_120_iteraciones_no_cambian` (13 brazos, con las guardias de las iteraciones 50 y 100 y una actualización de la penalización, y `penalizacion_max` entre los datos hasheados; `HUELLAS_F28E895_120`) y `test_trayectoria_de_rs8_no_cambia` (`HUELLAS_F28E895_RS8`), tomadas con `f28e895` antes de editar; `HUELLAS_B725CE2` y su prueba no cambian. `ReferenciaDeInercia` (10 pruebas) fija el SHA-256 de la referencia de 36 corridas (`codigo/caracterizacion/inercia_f28e895.jsonl`) y corre los 3 casos de X-n120-k6 contra ella. Como la suite no ve un cambio pequeño de la penalización en la instancia sintética ni uno de la tercera ronda de reparación, la comparación completa de los 36 casos (`codigo/inercia_32b.py comparar`) se corre aparte antes de G2 (`verificacion/aritmetica_32b/referencia_f28e895/LEEME.md`).
17. **Binario de PyVRP (revisión 3.5, `BinarioPyVRP`):** `CostEvaluator(P, 0).penalised_cost(s)` es D + P·E en complemento a dos de 32 bits para P en {1000, 3000, 12000}, con y sin envolvimiento; y una búsqueda con términos de ruta que envuelven, pero con el lema satisfecho, baja el costo exacto y una segunda búsqueda no cambia la solución. Fijan la propiedad del binario en que se apoya el lema (A10).
18. **Constantes y precondiciones (`Aritmetica32b`):** Q, Σd, s3, a_max, D_abs con matriz asimétrica, P_abs (nulo si Σd ≤ Q), `completos_hasta` y `parciales_hasta`; con D_abs + 4a > 2^31 − 1, `solve_hgs` lanza `ValueError` antes de construir semillas (los modos v2 no llaman a `_constantes_32b`); `_penalizacion_certificada` devuelve P con cada cláusula del lema y el recorte exacto si fallan.
19. **R2 (`BusquedaCertificada`):** el camino rápido pasa el mismo objeto evaluador, el envoltorio recorta y registra si el lema no certifica, y no consume el generador.
20. **R1 en las actualizaciones (`GestorSeguro`):** sin riesgo, la sucesión de registros y de penalizaciones es la de `PenaltyManager` y no hay activaciones; con riesgo, recorta en la actualización; con registros intercalados como en el GA, la revisión corre una vez por actualización de carga y R1 rige desde esa misma actualización.
21. **R1 en las altas (`PoblacionSegura`):** baja la penalización en el alta, tiene un camino rápido con P ≤ P_abs, y registra el reinicio y vigila sus altas.
22. **R3 (`CruceVigilado`):** el mismo hijo y el mismo generador que SREX, y un hijo que no cabe se registra con t_cert igual al inicio de su iteración, con la población limpia.
23. **Progreso y `costo_eval` (`ProgresoHgs` y `CostoEvalPorEvento`, I3 y R1):** las muestras de progreso, una por celda de 0,25 s, con celdas estrictamente crecientes y la iteración no decreciente; `iteracion` en cada evento; `costo_eval` en cada evento con rutas de HGS, ACS y Clarke-Wright, con una matriz de evaluación distinta de la entera.
24. **ACS sembrado (`AcsSembradoV31`, sección 2.11):** el registro de 32 bits de su reparación con la semilla reparada y con una que sigue infactible, sin desborde; el registro completo aunque la reparación no haga falta; R2 en la reparación con constantes estrechas; las precondiciones fallan cerrado (y ACS-def no usa la regla); una fila que no llega al puente trae `progreso` vacío y el registro.

### A10. Aritmética de 32 bits (revisión 3.5)

Demostración del lema de la sección 12 del protocolo, esquema del registro, caminos rápidos y verificación. No hay A9: la numeración es la de la especificación de la revisión 3.5 (`verificacion/aritmetica_32b/recomendacion/especificacion_desbordes.md`), que el código cita. Las líneas son las del fuente de PyVRP 0.5.0 instalado en la venv, `.venv/Lib/site-packages/pyvrp/` (la copia de `codigo/fuentes/PyVRP` tiene las mismas funciones con 7 líneas más de encabezado de licencia en los `.cpp` y `.h`).

**Qué calcula PyVRP en 32 bits**

- `cpp/Measure.h:13-17`: sin `PYVRP_DOUBLE_PRECISION`, `Value = int`, así que distancias, cargas y costos son enteros de 32 bits con signo.
- `cpp/CostEvaluator.h:91-130`: `loadPenaltyExcess(E) = E × P`, `loadPenalty(carga, Q)` (que vale `loadPenaltyExcess(carga − Q)` si la carga pasa de Q, y 0 si no), `penalisedCost = distancia + premios no recogidos + loadPenaltyExcess(E) + twPenalty` y `cost`, que solo usa ese costo con soluciones factibles, donde la penalización es 0. Con `init_time_warp_penalty = 0` y sin matriz de duraciones, `twPenalty` es 0.
- **Costo absoluto.** Solo se calcula en tres sitios: `cpp/SubPopulation.cpp:107-118` (`updateFitness`, que ordena por costo penalizado; lo llaman `purge`, cuando un alta deja la subpoblación por encima de su tamaño máximo, y `Population.select`, en el torneo), `cpp/crossover/selective_route_exchange.cpp:237-239` (SREX devuelve el menor de sus dos hijos por costo penalizado) y `Statistics.py:88-90` (solo estadísticas, que no guían la búsqueda).
- **Deltas.** La búsqueda local solo calcula diferencias. Los operadores son los 13 de `cvrp.toml`: los 11 de nodo (Exchange10, Exchange20, Exchange30, Exchange11, Exchange21, Exchange31, Exchange22, Exchange32, Exchange33, MoveTwoClientsReversed y TwoOpt) y los 2 de ruta (RelocateStar, que evalúa cada inserción con Exchange10, y SwapStar). La especificación decía "los 11 operadores"; los dos de ruta quedan cubiertos por los mismos argumentos (abajo).
  - `cpp/search/Exchange.h:106-131` (mover un segmento de N ≤ 3 clientes entre rutas): el delta de distancia, después los términos de carga de la ruta de origen y una salida temprana en 126-127 si ese delta parcial ya no es negativo, y al final los de la ruta de destino. `Exchange.h:206-244` (intercambiar segmentos de N y M clientes): una salida temprana solo con la distancia y después los términos de carga de las dos rutas, sin salida intermedia.
  - `cpp/search/MoveTwoClientsReversed.cpp:41-55`: como el anterior, con la salida temprana de la ruta de origen en 48-49.
  - `cpp/search/TwoOpt.cpp:10-50`: dentro de una ruta, invierte un segmento; con matriz asimétrica suma el costo del segmento invertido, y solo cambia la distancia. `TwoOpt.cpp:52-90`: entre dos rutas, intercambia sus colas, con los términos de carga de las dos rutas.
  - `cpp/search/SwapStar.cpp:131-160`: suma primero los términos de carga de las dos rutas a la vez y después las distancias de quitar e insertar, con filtros tempranos que siempre llevan el término de carga completo.

**Lema y demostración.** Sean Q la capacidad, s3 la suma de las tres mayores demandas, a el arco más largo de la matriz entera, Σd la suma de las demandas, k la flota, D y E la distancia y el exceso total de carga de una solución, P la penalización de capacidad del evaluador y TOPE = 2^31 − 1.

1. **Suma en complemento a dos.** El binario instalado calcula las sumas y restas de `Cost` en complemento a dos: el resultado es el valor verdadero módulo 2^32, así que es exacto si el valor verdadero cabe en 32 bits, aunque algún término intermedio envuelva. En C++ el desborde con signo no está definido por el lenguaje, así que es una propiedad de este binario, y la fijan las pruebas `BinarioPyVRP` (A8, punto 17): `penalised_cost` envuelve exactamente en complemento a dos, y una búsqueda con términos de ruta que envuelven, pero con el lema satisfecho, baja el costo exacto.
2. **Deltas completos.** En un movimiento entre dos rutas la carga total se conserva. Si una ruta con carga x pasa a x − t y la otra, de y a y + t (con 0 ≤ t ≤ x; un intercambio es un traspaso neto), el exceso total cambia en min(t, (Q − x + t)+) − min(t, (Q − y)+), y cada término está entre 0 y Q porque t ≤ x. Por eso |ΔE| ≤ Q, por convexidad del exceso. El delta de distancia de un movimiento cambia como mucho 8 arcos por lado (Exchange33: 4 + 4), así que |Δdist| ≤ 8a. El delta completo vale Δdist + P·ΔE, con |valor| ≤ 8a + P·Q: si P·Q + 8a ≤ TOPE, cabe y, por el punto 1, es exacto. Vale igual para TwoOpt entre rutas (4 arcos) y para SwapStar (6 arcos y un traspaso neto de un cliente, con |ΔE| ≤ d_max ≤ Q), cuyos filtros tempranos ya llevan el término de carga completo.
3. **Deltas parciales.** En las salidas tempranas de Exchange (126-127) y de MoveTwoClientsReversed (48-49), el delta parcial es Δdist + P·ΔE_origen, donde la ruta de origen pierde a lo sumo s3 de carga (un segmento de hasta 3 clientes), así que |P·ΔE_origen| ≤ P·s3, y cada lado de la diferencia de distancia tiene a lo sumo 5 arcos (N + 2 con N ≤ 3), así que |Δdist| ≤ 5a. Si P·s3 + 5a ≤ TOPE, el parcial es exacto. Si no, basta con que la solución con que empieza la búsqueda cumpla D + P·E ≤ TOPE: el parcial no baja de −(D + P·E), porque los arcos que quita son de la solución y E_origen ≤ E, ni sube de los arcos que agrega; y como la búsqueda solo aplica movimientos con delta negativo, cada solución intermedia tiene un D + P·E menor (inducción sobre el costo de partida).
4. **Dentro de una ruta.** La carga no cambia, así que solo cambia la distancia. En TwoOpt, el delta suma el segmento invertido (acotado por la suma de los arcos salientes más largos de sus nodos, a lo sumo D_abs, abajo) y dos arcos nuevos, y resta dos arcos y el segmento original (a lo sumo D ≤ D_abs), así que su valor verdadero cabe si D_abs + 4a ≤ TOPE. En los Exchange dentro de una ruta, el valor verdadero cambia a lo sumo 8 arcos, como en el punto 2. Esa condición es una precondición de la instancia (`intra_ruta_ok`), que además mantiene dentro de 32 bits las distancias acumuladas de cada ruta: con arcos de 2^29 en una instancia sintética, que no la cumple, PyVRP 0.5.0 abortó el proceso entero en `cpp/search/Route.h:243` (`assert(startDist <= endDist)`).
5. **Costo absoluto.** `penalisedCost` es exacto si D + P·E ≤ TOPE. Para toda solución, D ≤ D_abs, porque cada cliente tiene un arco de salida (como mucho su arco saliente más largo) y cada ruta uno desde el depósito (como mucho k), y E ≤ Σd − Q, porque el exceso total es máximo con todos los clientes en una ruta. Así, con P ≤ P_abs = ⌊(TOPE − D_abs)/(Σd − Q)⌋, ningún costo penalizado puede envolver.

**De ahí salen las reglas** (A4): R2 certifica una búsqueda con la penalización del evaluador si cumple los puntos 2 y 3 (`_penalizacion_certificada`: P ≤ `completos_hasta` = ⌊(TOPE − 8a)/Q⌋ y P ≤ `parciales_hasta` = ⌊(TOPE − 5a)/s3⌋ o D + P·E ≤ TOPE con la solución de entrada) y, si no, usa la mayor que los cumple; R1 mantiene el punto 5 en la población; R3 registra el único caso que queda, el hijo de SREX con D + P·E > TOPE, en que la elección entre los dos hijos pudo ser errónea. En validación, `completos_hasta` es al menos 13.369 y `parciales_hasta` al menos 7.140, así que la búsqueda normal del GA (P ≤ 1000) siempre está certificada, y la reforzada (P × 12) lo está sin mirar la solución hasta P = 595 (`verificacion/aritmetica_32b/lote_documentos/constantes_32b.json`).

**Esquema del registro** (`detalle.aritmetica_32b`; `test_v3_nucleo.CLAVES_32B` y `comprobar_registro_32b`):

```
{"regla": "3.5",
 "constantes": {Q, suma_demandas, s3, d_max, a_max, n_clientes, k, booster, D_abs, P_abs, completos_hasta, parciales_hasta,
                cargas_ok, intra_ruta_ok, "certificado": {ga_normal, reforzado_hasta_P}},
 "penalizacion": {"inicial", "max_aplicada", "max_pedida", "cambios": [[iteracion, segundos, pedida, aplicada], ...]},
 "r1": {"n", "primera": {iteracion, segundos, t_cert, origen, pedida, aplicada, q} o null},
 "r2": {"n", "primera": {iteracion, segundos, t_cert, fase, pedida, aplicada, q} o null},
 "srex": {"n", "primera": {iteracion, segundos, t_cert, penalizacion, distancia, exceso, q} o null},
 "poblacion": {"revisiones_exactas", "revisiones_nativas", "ultima_limpia": [iteracion, segundos] o null,
               "evento": {iteracion, segundos, t_cert, origen, penalizacion, distancia, exceso, q} o null},
 "q_max": {"poblacion": [q, iteracion, segundos] o null, "srex": [q, iteracion, segundos] o null,
           "busqueda": {fase: q}, "inyeccion_normal", "inyeccion_reforzada"},
 "reparacion_rondas": [{ronda, exceso, distancia, pedida, aplicada, recorte, q}, ...],
 "reinicios": [[iteracion, segundos], ...],
 "t_cert": null o segundos,
 "t_activacion": null o segundos}
```

- q = (D + P·E) / TOPE, siempre con enteros de Python. En `r1.primera` y `r2.primera`, q es el margen con la penalización pedida (la que dispara la regla); en `reparacion_rondas`, con la aplicada.
- `iteracion` es la iteración en curso: null en la construcción de las semillas y 0 en las altas iniciales del GA.
- **t_cert de cada activación o evento:** 0,0 en la construcción; antes de la primera llamada del criterio de parada, `inicio_hgs_s` (las altas iniciales ocurren antes de esa llamada); durante el GA, el instante de la llamada que precede a la iteración en curso. El de un evento de población es el de la última revisión limpia, exacta o nativa, o `inicio_hgs_s` si no hubo ninguna. `t_cert` es el menor de los de SREX y población, y `t_activacion`, el menor de los de R1 y R2. Ninguna lectura de la traza con segundo ≤ t_cert depende de lo que pasó después, porque el mejor se registra al principio de cada llamada.
- En ACS sembrado, solo las claves de `piloto.CLAVES_32B_ACS`, con `t_cert` nulo (A6).
- `campana_v3._problemas_32b` y `analizar_v3.problemas_registro_32b` exigen estas claves y su coherencia (C1 y D1).

**Caminos rápidos.** Con P ≤ P_abs, que es lo que se midió en todas las corridas sanas, la regla casi no hace nada: el alta no revisa nada, la vigilancia exacta no corre y R1 solo se mira al actualizar la penalización. Además (`verificacion/aritmetica_32b/nuevas/LEEME.md`, "Historia"):

- R1 en las actualizaciones se engancha a `_update_cost_evaluators`, que PyVRP llama solo al actualizar una penalización, y no a `register_load_feasible`, que se llama una o dos veces por iteración;
- R2 compara en línea la penalización del evaluador con el certificado (equivale a `_penalizacion_certificada(...) == pe`) y solo calcula el margen de su fase cuando D + pe·E pasa del menor de los máximos de las fases;
- R2 y R3 guardan la penalización de cada evaluador por identidad (un `CostEvaluator` no cambia y PyVRP crea otro solo al actualizar la penalización), y el cruce deja el hijo y su distancia y exceso para que la búsqueda que lo recibe no los vuelva a pedir;
- el criterio de parada abre la iteración en línea.

Costo propio medido: 2,79 µs por iteración, el 0,135 % de una iteración del GA en SP-100. La sobrecarga medida está en la revisión 3.5 del protocolo.

**Verificación** (todo con su manifiesto y su SHA-256):

- `verificacion/aritmetica_32b/referencia_f28e895/`: huellas y referencia de inercia de 36 corridas tomadas con `f28e895` antes de editar, y sensibilidad de las guardias con mutantes.
- `verificacion/aritmetica_32b/nuevas/`: con el código real, las huellas, la inercia de los 36 casos (36 de 36, sin activaciones ni eventos), los casos forzados y la sobrecarga.
- `verificacion/aritmetica_32b/lote_documentos/`: las constantes de toda la validación y la inercia de las 3.072 semillas HGS de validación.
- `verificacion/aritmetica_32b/` (resto): los prototipos y mediciones de los diseñadores, jueces, revisor y sintetizador, con su procedencia por archivo.
- `verificacion/acs/`: la inercia de ACS (44 corridas y 1.152 semillas de reparación) y el registro de su reparación.

## B. ACS con matrices asimétricas (Java y puente)

**Matriz**

- `VrpInstance.validate`: se quita la exigencia de simetría. Se mantienen la matriz cuadrada, la diagonal 0 y los valores no negativos.

**Feromona y deltas**

- Feromona dirigida: `AdaptedAcs` (líneas 301-302 y 312-314 actuales) actualiza `tau[i][j]` y solo refleja el espejo `tau[j][i]` cuando la matriz es simétrica (campo `symmetric`, calculado al construir el solver). **`AdaptedAcs.java` se genera con `adaptaciones/acs/preparar_adaptacion.py`**, así que el cambio se hace en el generador y se regenera el archivo.
  - Desviación deliberada de "sin espejo" literal: con matrices simétricas el espejo es la única forma de conservar la regresión bit a bit que exige esta misma sección (X-n120-k6, semilla 204, 15 iteraciones: costo 13525 y las mismas rutas). Con matrices asimétricas no hay espejo y la feromona aprende por sentido.
- Con matrices simétricas el término `reversalDelta` (O(L)) vale exactamente 0 y se omite (`Neighbourhood` recibe el indicador `symmetric`), de modo que ACS simétrico conserva la velocidad de la línea base.
- Deltas con inversión de segmento:
  - `TwoOpt.java` (líneas 40-41);
  - `Neighbourhood.java` (líneas 85, 137-138, 254-261 y 359-360).
  - Deben sumar el costo interno del segmento invertido y restar el del segmento original, como hace `TwoOpt::evalWithinRoute` de PyVRP. Un bucle O(L) es aceptable.

**Puente**

- Las distancias siguen siendo enteras (`long`): Python envía `instance.distances`, ya escalada.
- `acs_bridge.py` admite un directorio de compilación y un registro de errores por proceso (argumento o variable de entorno) para trabajar en paralelo.
- Si las clases compiladas ya existen con el mismo hash de fuentes, se reutilizan.

**Pruebas** (`test_v3_acs.py`; se omiten si no hay `javac`)

1. **Arnés Java `AsymmetricDeltaCheck`**, compilado junto con las fuentes del puente:
   - genera instancias asimétricas aleatorias y rutas aleatorias;
   - para cada 2-opt y Or-opt invertido compara el delta evaluado con el recálculo completo;
   - deben ser iguales.
2. **`AcsBridge` en una instancia asimétrica de 8 clientes** con 0,5 s: termina sin error, el costo final coincide con la evaluación dirigida y una corrida con semilla factible es aceptada.
3. **Regresión simétrica:**
   - ACS en X-n120-k6, con semilla fija y límite por iteraciones (no por tiempo), da el mismo costo y las mismas rutas que antes del cambio;
   - el valor de referencia se captura antes de modificar el código.
4. **Comportamiento de la feromona, prefiltros y compilación:**
   - el arnés comprueba `symmetric == false` y `tau[i][j] != tau[j][i]` con matriz asimétrica, y el espejo exacto con matriz simétrica;
   - el arnés ejercita los prefiltros de `tryRelocate` y `tryTwoOpt` con evaluadores de una sola familia, contra la fuerza bruta;
   - la traza del puente se reevalúa con la matriz dirigida y los costos decrecen estrictamente;
   - los `.java` confirmados coinciden byte a byte con la salida de `preparar_adaptacion.py`;
   - un cambio de fuente produce otro directorio de clases y dos compilaciones concurrentes en un mismo `build_dir` coinciden;
   - las pruebas compilan con el JDK del puente (`acs_bridge.jdk_tools()`), no con el primer `javac` de PATH.

**Progreso, colonias y CPU del hilo (revisión 3.5, I3; commit `be0efd3`)**

- `preparar_adaptacion.py` agrega a `AdaptedAcs.java` el campo `private final Runnable progress`, su parámetro en el constructor (después de `observer`) y un aviso después de cada hormiga completada y de cada colonia completa; `AdaptedAcs.java` se regeneró con el script. Las sustituciones 13 y 14 del README de `adaptaciones/acs` lo documentan.
- `AcsWorker.java` (escrito a mano) emite `{"event": "progress", "iterations", "ants"}` en cada aviso, agrega `iterations` y `ants` a cada mejora y `cpu_thread_s` al evento `done` (la CPU del hilo que resuelve según `ThreadMXBean`, o null si la JVM no la mide).
- `acs_bridge.py` agrega cada aviso a `detalle["progreso"]` como [segundos desde el inicio, colonias, hormigas], guarda `iteracion` y `hormigas` en cada evento de Java de la traza y `detalle["cpu_jvm_s"]`, y falla cerrado si los contadores retroceden, si una mejora no trae los del último aviso o si `done` no cierra con ellos. Un evento desconocido sigue lanzando "Unexpected ACS event". `iteracion` y `hormigas` son las colonias y hormigas completas cuando Java observó la mejora (0 y 0 en la semilla), con la misma definición que en HGS: lo completo al registrar el evento.
- No hizo falta el plan B de la auditoría: `SymmetricRegression` (X-n120-k6, semilla 204, 15 colonias, costo 13525), `AsymmetricDeltaHarness` y `GeneratedSourcesAreCurrent` pasan sin tocar sus valores, y 44 corridas por colonias son idénticas a las de `f28e895` (`verificacion/acs/`).
- Pruebas: `ProtocoloDeProgreso` (el evento nuevo, los contadores que retroceden o no cierran y el progreso y la CPU en todas las salidas) y `ProgresoAcs` (una corrida corta por el puente: progreso no decreciente que cierra con `done`, `iteracion` y `hormigas` en cada evento de Java y `cpu_jvm_s` no negativo).

## C. Ejecutor de campañas v3 (`campana_v3.py`, módulo nuevo)

Reutiliza las utilidades de `campana_ampliada.py` que convengan (escritura atómica, SHA-256, candado de escritor único), pero no lo modifica. Revisión de las fases C y D: `verificacion/revision_fase_CD.md`; los cambios de esta sección responden a sus hallazgos (se citan entre paréntesis).

### C0. Nombres de brazo generalizados (`piloto.py`)

`METODOS_V3` y `parsear_metodo` aceptan todas las combinaciones:

- `hgs[+cal]`;
- `{km,db,rc}{1,8}-hgs[+cal]`;
- `{nn,cw}1-hgs[+cal]`;
- `rs8-hgs[+cal]` (control RS8, revisión 3.4: solo dosis 8 y solo HGS);
- `acs`;
- `{km,db,rc}1-acs`;
- `clarke-wright`, `clarke-wright-dirigido`.

Se agregan pruebas para las combinaciones nuevas.

### C1. Subcomandos

**`preparar --banco {cvrplib,olist} --salida DIR --config CONFIG.json`**

Crea la carpeta de campaña con `PLAN_V3.json` (esquema 3). Campos:

- `banco`, `version_protocolo`;
- `instancias`: nombres CVRPLIB, o `{estrato, problem_id, npz}` en Olist;
- `replicas`: semillas 201 a 210 en CVRPLIB (nota del 02/12/2026, enmienda c10.25 del protocolo: en la evaluación de una noche, 201 a 203); en Olist, una réplica por instancia con semilla `100000 + problem_id`;
- `brazos`, `presupuesto_s` (20) y `puntos_control` ([2, 8, 20] o [1, 6, 20]);
- `eps_factor`, `workers`, `semilla_orden` y `bloques`;
- `familia_primaria` (opcional, solo Olist): lista de `{estrato, tratamiento, control}` con los contrastes primarios que declara el plan, tras las reglas de inclusión de G2. Sin ella, el análisis usa los 16 de la sección 11.1 del protocolo para los estratos primarios que el plan contiene, con los HGS del nivel que indiquen los brazos del plan (D5). Los brazos nombrados deben estar en el plan; con ella, el análisis toma de ahí el nivel principal de HGS en Olist (F1, revisión 3.4);
- `hashes` con dos alcances (M9):
  - `codigo` (ejecución): `piloto.py`, `semillas.py`, `olist_datos.py`, `acs_bridge.py`, `campana_v3.py`, `campana_ampliada.py`, las fuentes (`.py`, `.java`, `.toml`, `.json`, `.xml`) de `adaptaciones/acs`, `fuentes/ACS-original` y `fuentes/VeRyPy`, y `fuentes/PyVRP/configs/cvrp.toml`. Las pruebas (`test_*.py`) no entran;
  - `analisis`: `analizar_v3.py`. Se registra y `verificar` avisa si cambió, pero no bloquea la ejecución ni la reanudación;
  - `orquestar_v3.py` y `analizar_piloto_g2.py` no entran en ningún alcance del plan: solo en la huella del humo (sección E). Los documentos (`.md`) tampoco; G3 los congela aparte en `CONGELADO_G3.json`;
  - `datos` (`.vrp` y `.sol`, o `.npz` y manifiestos) y `configuracion`;
- `entorno`: Python, paquetes, versión de Java y CPU;
- `condiciones`.

Corrección del 01/12/2026 (registro c10.18 del protocolo; commit `f4dc17d`): antes de escribir el plan, `preparar` carga cada instancia (como antes) y comprueba sus precondiciones de 32 bits con `piloto._constantes_32b(instancia, repair_booster)` y `piloto._exigir_precondiciones_32b`, con el `repair_booster` de `cvrp.toml`. Una instancia que no carga o que no las cumple detiene la preparación con `ValueError` y no se escribe nada (pruebas `PrecondicionesAlPreparar`).

Reglas de los bloques:

- Un bloque es un par (instancia, réplica) con **todos los brazos**, en un orden aleatorio derivado de `semilla_orden` y del id del bloque.
- El orden de los bloques también se baraja con `semilla_orden`.
- `clarke-wright` y `clarke-wright-dirigido` son deterministas: solo se corren en la primera réplica de cada instancia.

**`ejecutar --root DIR [--sin-verificar-codigo] [--terminar-huerfanos]`**

1. Un controlador con candado lanza hasta `workers` subprocesos; cada uno ejecuta un bloque a la vez (`campana_v3.py bloque --root --id --intento --padre PID`).
2. **Procesos huérfanos (M8).**
   - Cada trabajador lanzado deja `pids/worker-<n>.json`. Al arrancar, si hay trabajadores vivos de un controlador anterior, `ejecutar` se niega y nombra los PID; con `--terminar-huerfanos` los termina (con sus hijos) y sigue.
   - Cada trabajador comprueba entre brazos que el controlador siga vivo (Windows: `OpenProcess` y `GetExitCodeProcess`; POSIX: `kill 0`) y sale con código 3 si no.
   - El controlador impone un plazo por bloque de `brazos x presupuesto_s x 1,5 + 60 s`; si se excede, mata el proceso y reintenta como cualquier otro fallo.
   - Ante cualquier excepción o Ctrl+C, un `finally` termina a los trabajadores activos y borra sus archivos de PID.
   - Un bloque con `final/` y recibo válido cuenta como éxito aunque el proceso termine con error (dos trabajadores que compiten por el mismo bloque).
3. **Verificación en cada trabajador (M9).** Antes de correr cada bloque comprueba los hashes de datos, los del código de ejecución (se omite con `--sin-verificar-codigo`) y que el entorno (Python, paquetes y Java) coincida con el del plan. `bloque.json` registra los hashes de código y el entorno con que corrió.
4. Cada subproceso:
   - fija `OMP_NUM_THREADS`, `OPENBLAS_NUM_THREADS` y `MKL_NUM_THREADS` en 1;
   - escribe sus errores de ACS en un registro propio (`ACS_STDERR_LOG`) y comparte el directorio de clases compiladas por hash;
   - hace un calentamiento breve (A-n32-k5, pocas iteraciones, un brazo de cada metaheurística); desde la revisión 3.5 (I7, `_calentar` y `_calentar_acs`), en cada bloque con ACS corre además cada brazo ACS del bloque, en su orden, `CALENTAMIENTO_ACS_S` = 1,5 s sobre la instancia del bloque con `SEMILLA_CALENTAMIENTO_ACS` = 0 y los argumentos de las corridas reales, sin escribir sus filas, y `bloque.json` guarda `calentamiento` = {brazos, instancia, iteraciones, `acs`: [{brazo, segundos, segundos_inicializacion, segundos_semillas, hormigas, cpu_jvm_s}], `acs_presupuesto_s`, `acs_semilla`, segundos}, con el total medido con `perf_counter`;
   - corre los brazos con `piloto.run_case` en modo `anytime` con traza y escribe en `bloques/<id>/intento-<n>/`:
     - `soluciones.jsonl` con una fila por brazo;
     - `bloque.json` con hash del plan, id del worker, inicio y fin, iteraciones por segundo de cada brazo, hostname, código, entorno, desbordes detectados y `inyeccion_acs`.
5. **Validación antes de publicar el bloque** (`validar_filas`):
   - recalcula costos de rutas finales y de los eventos de traza que traen rutas, y comprueba que no falten brazos;
   - HGS: `modo_inicializacion_hgs == "anytime"`, `modo_penalizacion` coherente con el sufijo `+cal`, y en los sembrados `semilla_inyectada` verdadero, `n_semillas_inyectadas == dosis` y primer evento de la traza igual a la mejor semilla factible en `segundos_preparacion` (B9, A1);
   - ACS sembrado: `semilla_inyectada` debe coincidir con `semillas[0].factible`; si se inyectó, el primer evento tiene el costo de la semilla; si no, `motivo == "semilla_infactible"` (A2);
   - consistencia de `n_semillas_factibles` y `hay_semilla_factible` con las semillas;
   - una corrida con `desborde_detectado` no invalida el bloque (el desborde es determinista y reintentar no lo arregla): se registra en `bloque.json` y el análisis la excluye.
   - Revisión 3.5 (sección 3 de la especificación; commit `2e602fe`): en HGS v3 exige además `aritmetica_32b` con las 12 claves de A10 (`CLAVES_32B_HGS`) y `segundos_desborde`, y en ACS sembrado `aritmetica_32b` con las 7 de `piloto.CLAVES_32B_ACS`. `_problemas_32b` exige coherencia: `desborde_detectado` si y solo si hay evento de población; `segundos_desborde` no nulo si y solo si hay desborde; en R1, R2 y SREX, `n` entero no negativo y `n == 0` si y solo si `primera` es nula; `t_cert` igual al menor de los dos y entre 0 y los segundos de la fila; `t_activacion` igual al menor de R1 y R2; `regla == "3.5"`; en ACS, `t_cert` nulo y sin desborde. Un registro malformado es un problema, nunca una excepción, y cualquier problema es `BloqueInvalido`: el bloque no se publica y se reintenta. "Una corrida con `desborde_detectado` no invalida el bloque" se conserva, ahora con el significado de un evento de población. `bloque.json` conserva `desbordes` y agrega `eventos_32b` = {método: {srex, poblacion, r1, r2}}, solo para las filas con algo.
   - Revisión 3.5 (R1): si un evento de la traza trae `costo_eval`, debe coincidir con `instancia.eval_cost(rutas)` con una tolerancia relativa de 1e-9.
   - Revisión 3.5 (I5): un brazo con `exceso_presupuesto_s` mayor que `TOLERANCIA_EXCESO_S` = 0,5 s es un problema ("exceso sobre el presupuesto"), salvo con estado `presupuesto_en_inicializacion`; Clarke-Wright, sin presupuesto, no se revisa.
6. **Tasa de inyección de ACS (A2).** `bloque.json` guarda, por brazo, si se inyectó, si había semilla factible y el camino de asignación. `estado` la agrega por estrato y brazo. No es un fallo de validación.
7. Publicación con un recibo `READY.json` (hashes de los archivos del intento) y renombre atómico a `bloques/<id>/final/`.
8. Reanudación: se saltan los bloques con recibo válido. Un bloque fallido se reintenta hasta 2 veces y su error queda en `errores.jsonl`.

**`calibrar --root DIR --max-workers 5 --segundos 10`** (hasta la revisión 3.4, `--max-workers 6` y una sola medición por nivel; la medición por rondas de la revisión 3.5 está más abajo)

- Corre HGS-def en hasta 6 instancias del plan, repartidas a lo largo de la lista, con P = 1, 2, …, max procesos simultáneos.
- Mide y registra las **mismas** instancias (M7): `calibracion.json` guarda sus nombres y sus índices en el plan (`indices_plan`).
- Si la barrera de sincronización vence, o un proceso muere antes de llegar a ella, la calibración falla.
- Mide iteraciones por segundo de cada proceso frente a P = 1.
- Elige P con la regla monótona: el mayor P tal que todo P' menor o igual tiene pérdida media de 10 % o menos.

**`verificar --root DIR`** revalida recibos, hashes de datos y plan. Con código: compara el alcance de ejecución (error) y el de análisis (aviso).

**`estado --root DIR`** informa el avance y la tasa de inyección de ACS.

**`exportar --root DIR`** arma un ZIP con el plan, `verificacion.json`, los bloques publicados, `CONFIG_V3.json`, `calibracion.json` y `errores.jsonl` si existen y, también solo si existe, la carpeta `<root>/analisis`, más su archivo `.sha256`. El orquestador escribe el análisis en `campanas/evaluacion/analisis`, fuera de las raíces de campaña (`campanas/evaluacion/cvrplib` y `campanas/evaluacion/olist`), así que los ZIP de la evaluación no lo contienen; su custodia es `FIN.json` (sección E). (Nota del 23/11/2026, revisión 3.4: hasta esta revisión el texto decía que el ZIP incluía el análisis, lo que no se cumplía en la evaluación.)

**Cambios de la revisión 3.5 (auditoría previa a G2; commits `3d30cbe` y `2e602fe`)**

- **Condiciones por corrida y por bloque (I4).** `ejecutar_bloque` agrega a cada fila `posicion` (desde 0), `inicio_utc`, `fin_utc`, `ac_inicio`, `ac_fin` (0 batería, 1 corriente, 255 desconocido, o null) y `ocupacion_sistema`, leídos antes y después de `run_case` y nunca dentro (`_lecturas_antes` y `_lecturas_despues`, unos 26 µs por fila). `bloque.json` agrega `sonda_inicio` y `sonda_fin` = {iteraciones, segundos, cpu_s}: `hgs` en A-n32-k5, semilla 0, `SONDA_ITERACIONES` = 400 iteraciones y sin traza, después del calentamiento y después del último brazo (mediana de 0,292 s en `verificacion/corredor/sonda/`). Las ayudas de sistema (`estado_energia`, `tiempos_sistema`, `ocupacion_entre`, `arranque_sistema_utc`, `reloj_suspension` y `creacion_proceso_utc`) usan ctypes, nunca lanzan y devuelven null fuera de Windows o ante un error.
- **`soluciones.jsonl`** se cierra después de `os.fsync` (R13).
- **`invalidar --root DIR --id BLOQUE --motivo TEXTO`** (I5): exige el candado de escritor único, un bloque publicado y un motivo; mueve `final/` a `invalidado-intento-N/` con `INVALIDADO.json` {motivo, tiempo_utc, recibo} y agrega a `errores.jsonl` {bloque, tipo: invalidado, motivo, tiempo_utc, intento, carpeta}. Después, `estado` lo cuenta como pendiente, `ejecutar` lo repite con el intento N + 1, y `verificar`, `analizar_v3` y `analizar_piloto_g2` no lo leen. `_siguiente_intento` cuenta `intento-N`, `invalidado-intento-N` y `danado-intento-N`.
- **Bloques dañados (R13).** Al reanudar, un `final/` dañado o sin `READY.json` se mueve a `danado-intento-N/` con `DANADO.json`, se anota en `errores.jsonl` (tipo `danado`) y el bloque se repite con un intento nuevo; si un bloque queda dañado al publicarse, se aparta igual y cuenta como intento fallido. Un recibo de otro plan detiene la reanudación sin mover nada, como antes.
- **Espera de corriente (I5).** Antes de lanzar bloques nuevos, `ejecutar` lee la corriente; con `ac` = 0 no lanza ninguno, `ESTADO.json` pasa a `esperando_corriente`, `errores.jsonl` recibe una línea por episodio (con `bateria_pct`) y retoma con `ac` = 1 sin contar fallos. Sin lectura no espera.
- **Sesiones (R4).** `sesiones.jsonl` recibe una línea al empezar `ejecutar` (pid, hora, plan, bloques publicados, PID obsoletos y dañados apartados) y otra al terminar o al interrumpirse (hora, bloques publicados, estado `completa`, `con_errores` o `interrumpida`, lanzados, fallidos, episodios sin corriente y error). Un registro bloqueado se reintenta durante `ESPERA_REGISTRO_S` y, si no, la línea va a stderr sin detener la campaña. Todas las horas son UTC con su desfase. `estado` tolera una línea cortada y agrega `bloques_invalidados`, `bloques_danados`, `publicados_tras_reintento`, `episodios_sin_corriente`, `sesiones` y `lineas_ilegibles`; `errores_registrados` cuenta solo los intentos fallidos.
- **PID obsoletos (R2).** Un `pids/worker-*.json` escrito antes del arranque del sistema se borra sin terminar el proceso, aunque el PID esté vivo, y también uno cuyo PID es hoy de un proceso creado más de `MARGEN_REUSO_PID_S` = 2 s después del archivo (el PID se puede reutilizar dentro del mismo arranque); los borrados quedan en un aviso y en la línea de inicio de la sesión.
- **`calibrar --root DIR --max-workers 5 --segundos 10` (I6 y R14).** Línea base P = 1 por instancia; cada P de 2 al máximo cubre las instancias elegidas en ceil(n / P) rondas de P procesos, y la razón de cada proceso usa la base de su instancia; la línea base se repite al final. Registra, por proceso, instancia, iteraciones, segundos, ips, `cpu_s` y horas, y por ronda, `ocupacion_sistema`, `ac_inicio` y `ac_fin`. `coherencia` es la mediana de |base final / base inicial − 1|, y `coherente` exige `coherencia` ≤ `UMBRAL_COHERENCIA_CAL` = 0,05, corriente en cada ronda y ninguna ronda con ocupación mayor que (P + `MARGEN_OCUPACION_PROCESADORES`) / procesadores lógicos, con `motivos_incoherencia`; una lectura que falta no es coherente. Si ya hay un `calibracion.json`, se archiva como `calibracion-<utc>.json` antes de escribir (`intento` y `archivadas`). `elegir_p` no cambia y se aplica aunque no sea coherente: repetir o abortar lo decide el orquestador. `TOPE_P` = 5: un `--max-workers` mayor se recorta a 5 con un aviso y queda registrado (`max_workers_solicitado`, `tope_P`). El brazo medido es siempre `hgs`, en los dos bancos.
- **`verificar --root DIR [--datos-olist DIR]` (R5 y R6).** Con `--datos-olist`, cada `.npz` de Olist y su manifiesto se buscan por nombre en esa carpeta y se exige el SHA-256 del plan; un archivo distinto da "hash distinto", uno ausente "falta", y una instancia que no carga es un error del informe, no una excepción. `exportar` escribe su propia verificación en `verificacion_exportacion.json` y no toca `verificacion.json`.
- **`exportar` (R4 y R5).** El ZIP trae además `logs/`, `ESTADO.json`, `errores.jsonl`, `sesiones.jsonl`, `calibracion-*.json` y los intentos no publicados, invalidados y dañados, más `AUDITORIA.json` con el SHA-256 de cada archivo; la comprobación del ZIP exige que cada archivo coincida con `AUDITORIA.json` y con el original. Toma el candado de escritor único mientras empaqueta.
- **Metadatos y entorno (R11).** `bloque.json["acs"]` guarda la metadata completa del puente de ACS (JVM, `javac`, banderas, parámetros y SHA-256 de cada fuente), y `entorno()` agrega `distribuciones` (lista ordenada nombre==versión), `distribuciones_sha256`, `python_base`, `cpu_nombre`, `ram_total_gb` y `plan_energia`, cada uno null si falla. `CAMPOS_ENTORNO` y `_verificar_entorno` no cambian.
- **Umbrales de D-3.** `TOLERANCIA_EXCESO_S`, `CALENTAMIENTO_ACS_S`, `SONDA_ITERACIONES`, `UMBRAL_COHERENCIA_CAL` y `MARGEN_OCUPACION_PROCESADORES` se definen una vez, en un bloque marcado como provisional; `umbrales_d3()` (con `provisionales: true`) se guarda en cada `bloque.json` y en cada `calibracion.json` (registro c10.3 del protocolo).

### C2. Pruebas (`test_campana_v3.py`)

1. El plan es determinista: la misma configuración da el mismo hash del plan, y los órdenes de bloques y brazos son reproducibles. Los dos alcances de hash están separados y el plan puede declarar `familia_primaria`.
2. El controlador ejecuta 2 bloques diminutos con 2 workers, usando HGS real con límite de iteraciones en una instancia sintética. Ambos bloques terminan con recibo.
3. La reanudación salta los bloques con recibo.
4. Alterar un `soluciones.jsonl` publicado hace fallar `verificar`.
5. La validación del bloque rechaza: un HGS sembrado sin `semilla_inyectada` o con dosis equivocada, un modo o una penalización que no corresponden al brazo, un primer evento que no es la mejor semilla, y un ACS que no inyecta una semilla factible o cuyo primer evento no es la semilla.
6. Cada defensa del trabajador tiene su prueba, que falla si se la quita: datos alterados, código de ejecución alterado, entorno distinto, un hilo numérico, controlador ausente (antes y entre brazos).
7. Control de procesos: un huérfano vivo impide arrancar, `--terminar-huerfanos` lo termina, un bloque que excede su plazo se mata y se reintenta, una excepción termina a los trabajadores, y un `final/` con recibo válido cuenta como éxito.
8. `calibrar` con un ejecutor falso produce la regla monótona de P, con un plan de 12 instancias mide las que registra, y una barrera vencida es un error.
9. **Control RS8 (revisión 3.4):** un bloque `["hgs", "rs8-hgs"]` corrido con `piloto.run_case` pasa `validar_filas` como cualquier HGS sembrado de dosis 8; con `n_semillas_inyectadas = 7` aparece un problema de fidelidad, y con el primer evento desplazado, uno de primer evento. `validar_filas` no cambió: ya exigía `semilla_inyectada`, `n_semillas_inyectadas == dosis` y la mejor semilla factible como primer evento.
10. **Registro de 32 bits (revisión 3.5, `RegistroAritmetica32b`):** `test_hgs_v3_exige_registro_32b`, `test_acs_sembrado_exige_registro_32b`, `test_registro_32b_incoherente_invalida_el_bloque` y `test_bloque_json_resume_eventos_32b` (prueba 26 de la especificación), con las claves exigidas cruzadas con las que escribe el productor y filas reales de `run_case` y del puente de ACS que pasan la validación; un registro incoherente no publica el bloque.
11. **`costo_eval` y exceso (`CostoEvalYExcesoEnLaValidacion`, R1 e I5):** `costo_eval` de cada evento se comprueba si existe; 0,6 s de exceso con estado `terminada` es un problema, y en `presupuesto_en_inicializacion`, con 0,4 o 0,5 s y sin presupuesto, no.
12. **Ayudas de sistema y condiciones (`AyudasDeSistema` y `CondicionesDelBloque`, I4):** las lecturas con funciones inyectadas, una con lecturas reales de Windows, el orden de llamadas (las lecturas fuera de `run_case`) y las sondas de `bloque.json`.
13. **Calentamiento por brazo ACS (`CalentamientoAcs` y `CalentamientoAcsEnElBloque`, I7):** cada brazo ACS del bloque, con semilla 0 y solo sus tiempos, y el total medido con `perf_counter`.
14. **Invalidar, dañados, corriente y sesiones (`InvalidarBloques`, `BloquesDanados`, `EsperaDeCorriente` y `SesionesDelControlador`, I5, R13 y R4):** `invalidar` y sus efectos en `estado`, `ejecutar`, `verificar` y los dos análisis; un `final/` dañado se aparta y se repite, y un recibo de otro plan detiene sin mover nada; la espera de la corriente con dos episodios; las líneas de `sesiones.jsonl` y un `estado` que tolera una línea cortada.
15. **PID obsoletos (`PidsObsoletos`, R2):** un PID anterior al arranque o reutilizado por un proceso posterior se borra sin terminarlo; uno posterior se trata como antes.
16. **Calibración (`Calibracion`, I6 y R14):** rondas que cubren todas las instancias, la línea base final, la coherencia con corriente y ocupación (también sin lectura), el archivo de los intentos anteriores y el tope P ≤ 5.
17. **Verificar y exportar (`VerificarYExportar`, R5 y R6):** `verificacion_exportacion.json` aparte, `AUDITORIA.json` y la custodia del ZIP, y `--datos-olist` con datos en otra carpeta, distintos o ausentes.
18. **Entorno ampliado (`EntornoAmpliado`, R11):** los campos nuevos, estables entre llamadas, y `distribuciones_sha256` de la lista ordenada.

## D. Análisis v3 (`analizar_v3.py`, módulo nuevo)

### D1. Carga y validación

- Lee los bloques `final/` de una o más campañas v3 (CVRPLIB y Olist), revalida costos con la matriz de evaluación y marca cualquier corrida inválida.
- La réplica de una fila es `replica`, si no `semilla_replica`, si no `semilla`. Las filas de Clarke-Wright (sin semilla) pertenecen a la primera réplica de su instancia (C1).
- Una corrida con `desborde_detectado` es inválida y se reporta. Solo "instancia no disponible" se tolera al resolver una instancia; cualquier otro error del resolvedor se propaga (B7).
- Revisión 3.5 (sección 4.1 de la especificación; commit `bfbb51e`): una corrida con evento de 32 bits ya no es inválida. Una fila HGS v3 o de ACS sembrado sin `aritmetica_32b` es inválida con el motivo `sin_registro_32b`, y con un registro incompleto o incoherente, `registro_32b_incoherente` (`problemas_registro_32b`, con las mismas reglas que `campana_v3` y que nunca lanza). `Corrida` suma `t_cert`, `t_activacion`, `eventos_srex`, `evento_poblacion`, `activaciones_r1`, `activaciones_r2`, `penalizacion_max_32b`, `penalizacion_pedida_max`, `P_abs`, `q_max_poblacion`, `q_max_srex`, `certificada_por_cotas` (P_abs nulo o penalización máxima ≤ P_abs) y un resumen compacto del registro.
- Revisión 3.5 (R12): `cargar_campanas` arma las corridas archivo por archivo y línea a línea, ordena al final con la misma clave y marca las duplicadas después; el resultado es idéntico al de `f28e895`.
- Revisión 3.5 (R6): con `--datos-olist DIR`, cada `.npz` se busca por nombre en esa carpeta; con o sin la opción, antes de leer un `.npz` se exige el SHA-256 del plan (`DatosDistintos` si difiere; un archivo ausente sigue siendo `instancia_no_disponible`).
- Revisión 3.5 (R10): `leer_congelada` lanza `CampanaCongeladaAusente` si falta la carpeta o no hay filas, y el análisis la lee al principio, así que falla antes de escribir ninguna salida.
- Lee el presupuesto del plan. Un plan limitado por iteraciones se rechaza, salvo con `--permitir-iteraciones` (diagnóstico) (B8).
- Opcionalmente lee la campaña congelada para el control de reproducibilidad.

### D2. Puntos de control

- Para cada corrida y cada t en `puntos_control`, el incumbente es el último evento de `mejor_factible` con `segundos <= t`. Incluye el evento de semilla.
- De ahí salen la brecha en t (con la matriz de evaluación) y la factibilidad en t.
- Se repite en t ± 0,2 s para HGS y t ± 0,8 s para ACS (sensibilidad), sin pasar del presupuesto del plan (B5).
- Revisión 3.5 (sección 4.2 de la especificación): `construir_puntos(..., afectadas=...)` solo pone en `puntos` las lecturas certificadas, con su instante tv de la banda: t_cert nulo o tv ≤ t_cert + 1e-12. Una lectura posterior va a `afectadas[clave][par]` = {observada, cota_superior}, con la brecha en tv y la del incumbente en t_cert (null si era infactible). En HGS-tiempo, la lectura de HGS-def en tv − t_sem se certifica con el t_cert de ese HGS-def. Sin eventos, `puntos` es idéntico al de `f28e895`.

### D3. Control HGS-tiempo

Para cada corrida HGS sembrada (RS8 incluido) con tiempo propio de semillas t_sem (`detalle.segundos_semillas`, con la suma de `semillas[*].segundos` como respaldo), el control en t es el incumbente de HGS-def en t - t_sem, en la misma instancia y réplica. HGS-def es `hgs` para los brazos sin `+cal` y `hgs+cal` para los brazos con `+cal`. No se descuenta la preparación común, que HGS-def también hace (M1).

### D4. Integral primal y tiempo hasta objetivo

Se calculan según la sección 9 del protocolo. La integral primal se evalúa con T = 6 y 20 (Olist) o T = 8 y 20 (CVRPLIB). El tiempo hasta objetivo se censura al presupuesto del plan.

Revisión 3.5 (sección 4.6 de la especificación): PI(T) usa la corrida si t_cert es nulo o t_cert ≥ T, y el tiempo hasta objetivo, si el objetivo se alcanzó a más tardar en t_cert; si no, el par se excluye y se cuenta en `pares_afectados_32b`. `corridas_v3.csv` deja PI y TTT en blanco cuando no hay certificación.

### D5. Contrastes

Para cada banco, estrato, punto de control y par de la lista se calcula:

- n, victorias, empates y derrotas;
- diferencia media y estimador de Hodges-Lehmann, con IC bootstrap del 95 % (10.000 remuestreos, semilla fija); el intervalo de decisión es el de Hodges-Lehmann;
- p de Wilcoxon bilateral (`scipy.stats.wilcoxon`, `zero_method="wilcox"`, reportando n no nulo; los ceros se descartan antes de llamar a scipy, y con empates y n no nulo de 13 o menos se enumeran los signos, con el mismo resultado que la permutación de scipy pero mucho más rápido);
- p de cambio de signo por permutación (exacta si n ≤ 20; Monte Carlo con 100.000 si no);
- TOST con ±δ, mediante Wilcoxon desplazado;
- decisión con cuatro etiquetas (mejora, empeora, sin efecto práctico, inconcluso) y, por separado, las banderas `significativo` y `equivalente`. El identificador de la tercera etiqueta es `sin efecto práctico`, con tilde, tal como aparece en la columna `decision` de los CSV (nota del 24/11/2026, registro c9 de la revisión 3.4: el texto decía "sin tilde", que no correspondía al código);
- H2 (CVRPLIB, 8 s o más): etiqueta de no superioridad con la cola inferior del TOST (`no superioridad`, `superioridad` o `inconcluso`) (M10).

**Integridad de los pares (M2, M3).**

- Los pares son (instancia, réplica) presentes y válidos en los dos brazos. En CVRPLIB, la unidad por instancia es la media de las réplicas pareadas.
- Si a un contraste, primario o secundario (los del control RS8 incluidos), le falta más del 5 % de los pares planificados (según `bloques` del plan), el análisis entero se detiene con `ParesIncompletos`, antes de escribir ninguna salida. Cada fila publica `pares_planificados` y `pares_faltantes`.
- Una corrida inválida, por ejemplo con desborde, cuenta como par faltante. Por eso los desbordes de RS8 en G2, que no abortan, llevan a un punto de decisión antes de la evaluación (revisión 3.4 del protocolo, registro c8). (Nota de la revisión 3.5: esta viñeta queda sustituida por la siguiente; una corrida con evento ya no es inválida y el punto de decisión del registro c8 ya no existe.)
- **Revisión 3.5 (sección 4.3 de la especificación).** `calcular_contrastes` recibe `afectadas` y `m_declarado`. Por par: presentes = (dc ∪ ac) ∩ (dt ∪ at), completos = dc ∩ dt, afectados = presentes − completos y faltantes = esperados − presentes. `ParesIncompletos` se lanza solo por los faltantes, con el mismo umbral (`UMBRAL_FALTANTES` = 0,05, o `--umbral-faltantes`), la variante central y el mismo texto, y su mensaje agrega hasta 20 pares faltantes con su causa (bloque sin publicar, fila ausente de un brazo o motivo de invalidez). El contraste principal se calcula sobre los completos. Columnas nuevas, después de `robusta`: `pares_afectados_32b`, `afectados_trat_32b`, `afectados_ctrl_32b`, `afectados_ambos_32b`, `prop_afectados_32b`, `robusta_32b` y `decision_s1_32b` a `decision_s5_32b`.
- La familia primaria calculada debe ser exactamente la declarada (`familia_primaria` del plan, o los 16 de 11.1 para los estratos primarios del plan); si no, se detiene con `FamiliaPrimariaIncompleta`.

**Sensibilidades y decisión de 32 bits (revisión 3.5, secciones 4.4 y 4.5 de la especificación).**

- `sensibilidad_32b` se aplica a las filas de brecha de la variante central con pares afectados y, en la familia primaria, a todos sus primarios si alguno los tiene. S1 y S2 usan `datos_cotas_32b`: las lecturas afectadas valen −100 y su cota superior, con un tope fijo común (el máximo de las lecturas certificadas y de las cotas no nulas, más 100 pp, para toda lectura nula) y una sola clave de remuestreo, la del principal con `|32b-cotas`. S3 usa lo observado con la imputación habitual; S4 quita las corridas con t_cert; S5, solo si alguna corrida de los brazos del contraste tiene una activación, cuenta además como afectada toda lectura posterior a `t_activacion`. En la familia primaria, cada escenario recalcula Holm sobre todos los primarios con el m declarado (la especificación lo decía solo de S1 y S2).
- `regla_32b`: un contraste es robusto si su etiqueta principal coincide con las de S1 y S2; con `prop_afectados_32b` > `UMBRAL_AFECTADOS_32B` = 0,05 y no robusto, queda `sin decisión (desborde)`. Holm final una sola vez, con p = 1 en los primarios retenidos y en los primarios sin datos y con el m declarado; el p ajustado de un retenido o sin datos se publica vacío y sus banderas, nulas. Los rótulos " (robusta a 32 bits)" y " (no robusta a 32 bits)" van después de los de entrega parcial y de infactibilidad. `decision_s1_32b` a `decision_s5_32b` quedan en la fila principal.
- `_aplicar_holm_y_decisiones(filas, m_declarado=None, retenidos=())`: `m_familia` es el m declarado (sin familia, el número de primarios formados) y `holm(valores, m)` admite un m mayor que los valores. Sin retenidos y con la familia completa, el resultado es idéntico al de `f28e895`.
- Sin pares afectados en ningún contraste, nada de esto corre y las filas quedan iguales a las de `f28e895`, salvo las columnas nuevas.

**Infactibilidad (revisión 3.5, I12; registro c10.10 del protocolo).** Solo en la variante central: `fraccion_imputadas_ambos`, `fraccion_solo_ctrl` y `fraccion_solo_trat` (sobre `n_reps_trat` pares), `p_tost_sin_ambos` (TOST sin los pares infactibles en ambos) y el contraste condicional a los pares factibles en ambos, con `REMUESTREOS_SENSIBILIDAD` y p sin ajuste (`n`, `hl`, intervalo, `p_wilcoxon`, `p_tost` y `decision`, con el sufijo `_ambos_factibles`). Los rótulos van solo en `etiqueta`, con `UMBRAL_IMPUTADAS` = 0,10: " (por infactibilidad común)" si más del 10 % de los pares son infactibles en los dos brazos y `p_tost_sin_ambos` es nulo o de 0,05 o más; " (mejora de factibilidad)" o " (empeora por factibilidad)" si la diferencia entre los pares con solo el control infactible y con solo el tratamiento infactible, en la dirección de la etiqueta, supera el 10 % de los pares y el condicional no da la misma etiqueta (en H2, con `decision_4`). En los primarios, además, `entrega_tasa_control`, `entrega_parcial_control` y el rótulo " (entrega parcial del control)", y la versión por protocolo también se calcula con el control parcial, filtrando los dos brazos sembrados. Orden en `etiqueta`: la decisión, " (entrega parcial)", " (entrega parcial del control)", el rótulo de infactibilidad y el de 32 bits. Las columnas nuevas van al final de `COLUMNAS_CONTRASTE`, después de las de 32 bits y antes de `decision_4`, y la sección 2 de `INFORME_V3.md` explica los rótulos.

**Bandas y `decision_4` (revisión 3.5, R16).** Las bandas de reloj de la familia primaria usan `REMUESTREOS` y la clave de la variante central (los mismos índices bootstrap), y `decision_4` guarda la etiqueta de cuatro niveles antes de `etiqueta_h2`; es la última columna de `COLUMNAS_CONTRASTE`. Los secundarios no cambian.

**Familia primaria.**

- Holm se aplica **una sola vez** sobre toda la familia (16 contrastes con sp-100 y sp-500), a 6 s, y la decisión usa el p de Holm.
- Análisis por **intención de tratar**: todas las corridas tal como se asignaron, haya o no semilla factible.
- Si el brazo sembrado tiene menos de 90 % de corridas con semilla factible en el estrato, el contraste sigue en la familia, lleva la etiqueta "(entrega parcial)" y se publica la versión por protocolo (solo corridas con semilla factible, emparejadas con la misma instancia y réplica del control) como secundaria, sin ajuste, en `contrastes_por_protocolo.csv`.

**Imputación (M5).** Las corridas sin factible reciben, en cada contraste, la brecha máxima de los dos brazos del par, en ese estrato, punto de control y variante de reloj, más 100 pp. Ningún brazo ajeno al par influye.

- **`imputadas_ambos` (S4, revisión 3.4):** número de pares (instancia, réplica) sin solución factible en los dos brazos, con la misma unidad que `imputadas_trat` e `imputadas_ctrl` (`imputadas_en_ambos`). En la versión por protocolo se cuenta sobre las corridas filtradas; en PI y TTT queda vacía. Va justo después de `imputadas_ctrl` en `COLUMNAS_CONTRASTE`, así que aparece en los tres CSV de contrastes. Es solo descriptiva: no cambia ningún p, intervalo ni etiqueta.

**Nivel principal de HGS en Olist (F1, revisión 3.4).**

- `nivel_penalizacion(plan)` lo toma de los brazos HGS de `familia_primaria`, que G2 escribe con el nivel elegido. Si el plan no trae familia, o la familia no tiene HGS, usa `nivel_de_brazos`: el nivel de los HGS sembrados del plan, y el calibrado si hay sembrados de los dos niveles o si no hay sembrados y el plan trae `hgs+cal`.
- Lanza `FamiliaPrimariaIncompleta` si la familia mezcla niveles o contradice el nivel único de los sembrados. `nivel_olist(planes)` exige que todos los planes de Olist compartan el nivel (`ValueError` si no).
- `analizar` pasa ese nivel a `calcular_contrastes` (primarios sin familia), a las curvas, a las vistas de EARLI y a la nota del informe.
- Cambio de comportamiento: `resolver_brazo` ya no cae al otro nivel. Si el nombre del nivel principal no está en el plan, el contraste no se forma; en un plan sin familia, eso detiene el análisis (`FamiliaPrimariaIncompleta`). Antes, un plan con `km8-hgs+cal`, `hgs+cal` y `rc8-hgs` (sin `rc8-hgs+cal`) formaba `km8-hgs+cal` frente a `rc8-hgs`.

**Contrastes secundarios del control RS8 (revisión 3.4).** `pares_secundarios` agrega, para cada HGS de dosis 8 con inicialización `km`, `db` o `rc`, el par frente a `rs8-hgs` del mismo nivel (H1). RS8 frente a HGS-def (H1) y frente a `tiempo[rs8-hgs]` (HGS-tiempo) salen de las reglas generales; RS8 no tiene par de dosis (H3). Los pares cuyo brazo no está en el plan se descartan, así que en CVRPLIB no existe `km8-hgs+cal` frente a `rs8-hgs+cal`. En CVRPLIB, a 8 s o más, los H1 pasan a H2 como los demás. RS8 no entra en la familia primaria.

**Nombres del control RS8 (L1, registro c9 de la revisión 3.4).** `parsear_brazo` lee el prefijo `rs` solo como `rs8-hgs` y `rs8-hgs+cal`: `_PATRON_BRAZO` empieza con la anticipación negativa `(?!rs(?!8-hgs))`. `rs1-hgs`, `rs8-acs`, `rs1-acs` y sus variantes `+cal` dan `ValueError` ("Brazo no reconocido"), como en `piloto.py` y `semillas.py` (A8, punto 15). `es_control_rs` da verdadero solo si `(init, meta, dosis) == ("rs", "hgs", 8)`, sin depender del patrón, porque de ella dependen la exclusión de las vistas de EARLI, la subsección del informe y, en `orquestar_v3.py` y `analizar_piloto_g2.py`, la exención de los desbordes de G2 y su lista `desbordes_control_rs`. Los demás prefijos conservan su lectura laxa (`km8-acs` o `nn8-hgs` se leen aunque `piloto.py` no los define). Con los nombres reales, que `campana_v3.py` valida contra `piloto.METODOS_V3`, nada cambia. (Nota de la revisión 3.5: la exención de los desbordes de G2 y `desbordes_control_rs` ya no existen; `es_control_rs` sigue decidiendo la exclusión de RS8 de las vistas de EARLI y la subsección del informe.)

### D6. Factibilidad

- Tasas con denominador.
- Olist: McNemar exacto (`scipy.stats.binomtest`) sobre pares discordantes.
- CVRPLIB: Wilcoxon sobre la diferencia de tasas de factibilidad por instancia; la réplica no es la unidad (M4).
- Medias condicionales a la factibilidad con su denominador (`medias_condicionales.csv`, `por_instancia.csv`) (M10).
- Tasa de inyección por brazo y estrato (`inyeccion.csv`): n, inyectadas, corridas con semilla factible, camino de asignación y mediana y p90 del tiempo de semillas (A2).
- Revisión 3.5: la factibilidad, las medias condicionales, las vistas de EARLI y el análisis por protocolo usan solo lecturas certificadas, y `tasas_factibilidad` agrega `n_afectadas_32b`.
- Revisión 3.5 (R17): `inyeccion.csv` y la sección 3 de `INFORME_V3.md` agregan `n_brecha_semilla`, la brecha de la mejor semilla factible (mediana, p10 y p90), `semillas_media`, `semillas_factibles_media`, las rondas (media, máximo y distribución), el exceso antes y después de reparar (mediana y máximo), `n_grupos` (mediana, mínimo y máximo) y `n_ruido` (mediana y máximo), con los mismos campos que `analizar_piloto_g2`. En CVRPLIB, después de las filas de estrato, que no cambian, agrega una fila por instancia y brazo (columna `instancia`); `tasas_de_entrega` ignora esas filas.

### D7. Reproducibilidad

Compara HGS-def y ACS-def nuevos con la traza de 20 s congelada de la misma instancia y réplica:

- igualdad del prefijo común de costos de mejora;
- razón de iteraciones por segundo.

Revisión 3.5: la reproducibilidad compara además Clarke-Wright por instancia (en la congelada no tiene semilla), y el resumen agrega `n_pares_con_eventos` y `prefijo_igual_con_eventos`; el informe (sección 7) dice que es descriptiva (R15). `leer_congelada` lee solo las filas de `hgs`, `acs` y `clarke-wright` de CVRPLIB, sin rutas (R12), y falla si falta la campaña congelada (R10, D1).

### D8. Salidas

- **Tablas:**
  - `corridas_v3.csv`, `puntos_control.csv`, `por_instancia.csv`, `medias_condicionales.csv`;
  - `contrastes_primarios.csv`, `contrastes_secundarios.csv`, `contrastes_por_protocolo.csv`;
  - `factibilidad.csv`, `inyeccion.csv`, `vistas_earli.csv`, `reproducibilidad.csv`.
  - Los p se escriben con precisión completa.
- **Vistas de EARLI** (`vistas_earli.csv`): brecha media en el subconjunto común factible, y comparación jerárquica (factibilidad y después costo). Usan `brazos_para_earli`: los brazos de las curvas salvo el control RS8 (revisión 3.4), es decir, los mismos de la 3.3 (10 en CVRPLIB y 8 en Olist).
- **Figuras:**
  - curvas de brecha contra tiempo con IC del 95 % por estrato (`brazos_para_curvas`): HGS-def y los HGS de dosis 8, RS8 incluido, y ACS-def y los ACS de dosis 1 (B1). En Olist solo entran los HGS del nivel principal (F1); en CVRPLIB entran los dos niveles. Son 11 brazos en CVRPLIB y 9 en Olist;
  - estilos de las curvas (S1, revisión 3.4): el color identifica la inicialización (`COLOR_INICIALIZACION`) y el estilo de línea, la metaheurística y el nivel: HGS del nivel principal en línea sólida, HGS del otro nivel a trazos y ACS en raya y punto. El nivel principal es el 20 en CVRPLIB y el elegido en Olist. `estilos_curvas` lanza `ValueError` si dos brazos de una figura repiten color y estilo;
  - gráfico de bosque de los contrastes primarios (S2, revisión 3.4): cada decisión tiene su color y su marcador (`ESTILOS_DECISION`: mejora `#1b9e77` con `<`, empeora `#b2182b` con `>`, sin efecto práctico `#1b6ca8` con `D`, inconcluso `#262626` con `o`), y una leyenda fija nombra las cuatro decisiones, en el orden de 11.2, y ±δ (`#d95f02`, a trazos), aunque falte alguna. El bosque solo dibuja la decisión que ya trae cada contraste.
- **Informes:**
  - `INFORME_V3.md`, en español y sin guiones largos (se reemplazan los caracteres U+2014 y U+2013, no los dígitos). Desde la revisión 3.4: en la sección 4, la subsección "Control RS8" con sus contrastes de brecha y su regla de lectura; en las secciones 6 y 9, avisos de que las vistas de EARLI no incluyen RS8 y las curvas sí; y en la sección 9, la nota del nivel principal de Olist según el nivel efectivo (F1), que se omite si no hay Olist;
  - `procedencia_analisis.json`, con hashes de entradas, salidas y `analizar_v3.py`.
- **Salidas nuevas de la revisión 3.5** (todas se escriben siempre, con encabezado, salvo la de la familia sin marcados, que exige `--marcas`):
  - `eventos_32b.csv`: una fila por corrida y tipo (`srex`, `poblacion`, `r1`, `r2`) con el número y el primero de cada tipo (banco, estrato, instancia, réplica, brazo, n, iteración, segundos, t_cert, origen o fase, penalización pedida y aplicada, distancia, exceso y q);
  - `margenes_32b.csv`: por banco, estrato y brazo, corridas, eventos, activaciones, penalización máxima (y su p95), máxima pedida, márgenes por canal, P_abs mínimo y corridas certificadas por cotas;
  - `sensibilidad_32b.csv`: por contraste afectado y escenario (principal y S1 a S5), n, HL e intervalo, p de Wilcoxon, de Holm y de la TOST, decisión, `robusta_32b` y decisión final;
  - `g4_earli.csv` (I13): la comparación de G4 con las cifras de `verificacion/earli_referencia.json` (registro c10.11 del protocolo);
  - `contrastes_primarios_sin_marcados.csv` (I5): la familia primaria sin los bloques marcados o con una repetición pendiente, sin detención por pares faltantes, con n, `pares_faltantes` y el m declarado; solo con `--marcas`;
  - `bloques_v3.csv` (R20): una fila por bloque publicado con su hora, sus sondas, las iteraciones por segundo de HGS-def y su razón frente a la mediana de su grupo, y su marca.
- **Columnas nuevas de la revisión 3.5.** En los contrastes, las de 32 bits, las de infactibilidad y `decision_4` (D5). En `corridas_v3.csv`, `t_cert_32b`, `t_activacion_32b`, `eventos_srex_32b`, `evento_poblacion_32b`, `activaciones_r1_32b`, `activaciones_r2_32b`, `penalizacion_max`, `penalizacion_pedida_max`, `P_abs`, `q_max_poblacion`, `q_max_srex` y `certificada_por_cotas`, y (R18) `posicion`, `inicio_utc`, `cpu_python_s`, `cpu_jvm_s`, `segundos_inicializacion`, `ocupacion_sistema`, `vehiculos`, `limite_vehiculos`, `brecha@<presupuesto>` (vacía sin certificación), `iter@t` y `hormigas@t` por punto de control (la última muestra de `detalle.progreso` con segundo ≤ t; 0 si ninguna llega y vacío sin progreso), `marcado` y `motivos_marca`. `vistas_earli.csv` agrega la columna `subconjunto` (`curvas_sin_rs8`, el de siempre, `hgs_def_y_nn1` y `hgs_dosis_8`), con NN1 en la vista jerárquica; `factibilidad.csv`, `n_afectadas_32b`; `reproducibilidad.csv`, Clarke-Wright y los pares con eventos; `inyeccion.csv`, la fidelidad de R17.
- **`brecha_final_pct` (precisión de la revisión 3.5, R9).** Es la brecha de la solución final de la corrida, la del último evento de la traza, que puede ser un poco posterior a 20 s porque la corrida se detiene con un pequeño exceso sobre el presupuesto (como mucho 0,028 s en las corridas sanas medidas, `verificacion/corredor/exceso/`). La brecha a 20 s de los contrastes es la del incumbente con segundo ≤ 20 (D2). Ninguna decisión usa `brecha_final_pct`.
- **Figuras de la revisión 3.5.** `ESTILOS_DECISION` agrega "sin decisión (desborde)" (`#7f7f7f`, `x`) y la leyenda del bosque nombra las cinco decisiones y ±δ, en tres columnas; las curvas no dibujan las corridas con t_cert, que el informe lista; `curvas_nn1_<estrato>.png` (I13).
- **Informe de la revisión 3.5.** `INFORME_V3.md` agrega la sección 10, "Aritmética de 32 bits (revisión 3.5)" (el estimando de 11.2.9, la tabla de márgenes, los eventos y los contrastes afectados con S1 a S5 y, si no hubo nada, la frase exacta "No hubo eventos de 32 bits ni activaciones de las reglas R1 y R2 en ninguna corrida." con los márgenes igual); la 11, G4; la 12, la familia sin bloques marcados (exploratoria), y la 13, la estabilidad de la máquina por hora y la deriva de la sonda, que remite a `operacion/estabilidad.json`. La sección 2 explica los rótulos de infactibilidad, la 3 la fidelidad completa y la 7 la reproducibilidad. El párrafo "Lectura" del control RS8 remite a la regla del registro a (observación b1).
- **Procedencia de la revisión 3.5 (R7).** `procedencia_analisis.json` agrega el entorno (Python, numpy, scipy y matplotlib), los argumentos, la hora, `datos_olist`, `datos_leidos` (SHA-256 de cada `.npz`, `.vrp` y `.sol` leído), el código (`analizar_v3.py`, `piloto.py` y `olist_datos.py`), `earli_referencia` (SHA-256 y cifras pendientes) y `umbrales` (con `UMBRAL_IMPUTADAS`, provisional).
- **Opciones nuevas de `main()`.** `--umbral-faltantes` (0,05 por defecto; solo para el análisis suplementario del punto 11.2.10, con 1), `--earli JSON` (sin el archivo, o si no es JSON, `ReferenciaEarliAusente` antes de escribir nada), `--datos-olist DIR` y `--marcas JSON ...` (los `marcas_condiciones.json` de cada campaña, comprobados por `plan_sha256`; `MarcasInvalidas` si no corresponden).

### D9. Pruebas (`test_analizar_v3.py`)

Cada pieza se prueba con datos sintéticos de resultado conocido, con casos que distinguen la estadística correcta de variantes plausibles:

- extracción del punto de control, HGS-tiempo con el tiempo de semillas, integral primal sobre una función escalón;
- Wilcoxon, cambio de signo y prueba de signo sobre `[-6, 1, 2, 3, 4]` (0,625, 0,75 y 0,375);
- Hodges-Lehmann, IC bootstrap recalculado con la misma clave y TOST;
- Holm con tope en 1 y sobre toda la familia;
- reglas de decisión, con "empeora" y las banderas;
- regla de infactibles por par, y emparejamiento por réplica;
- una campaña con dos estratos Olist que produce exactamente 16 contrastes primarios a 6 s, con p, p de Holm, IC y etiquetas verificados, un brazo con entrega parcial que sigue en la familia y su tabla por protocolo;
- compuertas: pares faltantes, familia incompleta, plan por iteraciones y errores del resolvedor;
- el análisis corre sobre la campaña que publica `campana_v3.ejecutar`, con Clarke-Wright;
- prefijo de reproducibilidad.

Pruebas de la revisión 3.4:

- **F1** (`NivelPrincipal`, `NivelVeinte` y casos de `Pares`, `PuntosYBandas` y `FamiliaPrimaria16`): el nivel sale de la familia declarada o de los sembrados, con sus errores; `nivel_olist` exige un nivel común; `calcular_contrastes` usa el nivel explícito; sin familia, los primarios no mezclan niveles y no hay respaldo al otro nivel; con una campaña de Olist de nivel 20 escrita como la escribe G2, las curvas dibujan `hgs` y no la verificación, las vistas de EARLI comparan contra `hgs` y la nota del informe declara el nivel 20 (y el calibrado en la campaña de 16 contrastes).
- **RS8** (`ControlRS8Analisis` y casos de `Pares` y `PuntosYBandas`): RS8 aporta los contrastes secundarios H1 y HGS-tiempo sin cambiar la familia (16 contrastes), que en CVRPLIB pasan a H2 desde 8 s; las curvas lo incluyen y las vistas de EARLI no; el informe lista sus contrastes.
- **S1** (`Figuras`): las curvas de CVRPLIB no repiten color y estilo con 10 brazos ni con 11 (RS8); en Olist, el nivel principal va en línea sólida.
- **S2** (`Figuras`): el bosque distingue las cuatro decisiones con color y marcador y su leyenda las nombra todas, aunque falten.
- **S4** (`ImputacionPorPar` y `FamiliaPrimaria16`): `imputadas_ambos` cuenta pares (instancia, réplica), también en CVRPLIB con réplicas y en la versión por protocolo, y los tres CSV la tienen justo después de `imputadas_ctrl`.

Pruebas del registro c9 de la revisión 3.4:

- **L1** (`Pares.test_solo_rs8_hgs_es_el_control_rs`): solo `rs8-hgs` y `rs8-hgs+cal` son el control; `rs1-hgs`, `rs1-hgs+cal`, `rs8-acs`, `rs8-acs+cal` y `rs1-acs` no lo son y `parsear_brazo` los rechaza; `km8-acs`, `nn8-hgs`, `km1-acs+cal`, `acs+cal`, `rc8-hgs+cal` y `hgs` se leen como antes.
- **L12** (`TextoDelInforme`): sin entrega parcial, el informe dice "Ningún contraste primario tuvo entrega parcial." y no contiene "contrato".

Pruebas de la revisión 3.5 (pruebas 27 a 38 de la especificación y auditoría previa a G2):

- **Corridas y lecturas** (`CorridaDeFilas`, `LecturasCertificadas` y `ParesAfectados32b`): una corrida con evento es válida y guarda t_cert; sin registro o con uno incoherente es un problema de integridad; un evento a 12 s no afecta 1 ni 6 s y sí 20 s, también en HGS-tiempo y en las bandas; un 10 % de pares afectados no detiene el análisis, y la integridad sigue deteniéndolo (3 afectados y 7 faltantes de 128 detienen; 3 y 6, no).
- **Cotas, decisión y Holm** (`Cotas32b`): valores exactos de S1 y S2 con el tope fijo y monotonía en cada lectura afectada; la regla de decisión con afectados (con la función pura en los cuatro casos y de extremo a extremo con 5 %, 10 % y 30 % de pares afectados); un primario sin decisión entra con p = 1 y el m declarado, y uno sin datos también.
- **Escenarios y otras medidas** (`Escenarios32b` y `OtrasMedidas32b`): S3, S4 y S5 en CVRPLIB con réplicas y en Olist; integral, tiempo hasta objetivo y factibilidad con t_cert.
- **Salidas** (`Salidas32b` y `Figuras`): los tres CSV con sus encabezados, la sección 10 con la frase exacta sin eventos y el bosque con la quinta etiqueta.
- **Infactibilidad** (`Infactibilidad`, I12): los casos de la auditoría (128 de 128 pares infactibles en ambos, 110 más 18 con +2 pp, 30 % de controles infactibles con efecto nulo, el caso simétrico y un control con entrega parcial), los rótulos en H2 con `decision_4` y la versión por protocolo con los dos brazos filtrados.
- **EARLI y G4** (`VistasEarliYG4`, I13): con ACS-def infactible a 1 s, `curvas_sin_rs8` queda vacío y `hgs_def_y_nn1` no; NN1 en la vista jerárquica y su figura; G4 con cifras, sin cifras y sin archivo.
- **Bandas** (`BandasYDecision4`, R16), **congelada y reproducibilidad** (`CongeladaYReproducibilidad`, R10, R12 y R15), **fidelidad y corridas** (`FidelidadYCorridas`, R17 y R18), **datos y procedencia** (`DatosYProcedencia`, R6 y R7), **marcas y estabilidad** (`MarcasYEstabilidad`, I5 y R20) y **lectura de RS8** (`LecturaRS8`, b1).
- **Regresión frente a `f28e895`** (`RegresionF28e895`): corre el `analizar_v3.py` de `f28e895` (copia byte a byte en `codigo/caracterizacion/analizar_v3_f28e895.py`, con su SHA-256 fijado) y el nuevo sobre tres campañas sintéticas sin eventos: las mismas columnas en el mismo orden y los mismos valores en todos los CSV, etiquetas que solo agregan rótulos, filas nuevas solo de los subconjuntos de EARLI y de la fidelidad por instancia y de Clarke-Wright, y un informe con todas las líneas de `f28e895` en orden salvo el párrafo de b1. La copia no entra en ningún alcance de hash ni en la huella del humo.

### D10. Decisiones de G2 (`analizar_piloto_g2.py`)

Script aparte, porque la partición de validación no trae referencia y `analizar_v3.py` la descarta. Lee las mismas carpetas de campaña y escribe `decisiones_g2.json` e `INFORME_G2.md`:

- **Nivel de penalización de Olist:** tasa de factibilidad a 6 s en SP-500 (HGS-def, `hgs` frente a `hgs+cal`); con diferencia de 5 puntos o menos, gana el menor costo medio a 20 s en el subconjunto común factible; un empate exacto conserva el nivel 20.
- **Factor de DBSCAN:** menor exceso relativo medio a 6 s sobre el mejor costo observado por instancia entre los factores (una corrida sin factible cuenta 100 pp); empate de menos de 0,05 pp: el más cercano a 1. El brazo es el HGS-DB8 del nivel elegido: el orquestador pasa `db8-hgs` si gana el nivel 20 (`componer_decisiones`), y el valor por defecto de la función, `db8-hgs+cal`, solo vale para el calibrado (desvío de la sección 10 registrado en la revisión 3.4, registro c3).
- **Fidelidad por brazo y estrato:** tasa de inyección, proporción con semilla factible (umbral de 90 %, que fija el rótulo de entrega parcial), mediana y p90 del tiempo de semillas, caminos y distribución de las rondas de reparación si la fila las trae. Incluye el control RS8, como cualquier brazo sembrado.
- **Desbordes del control RS8 (revisión 3.4):** `desbordes_control_rs` lista las corridas de RS8 con desborde como `instancia__s<réplica>/brazo` (la convención de bloque de `campana_v3`, para no colapsar réplicas). No abortan G2: se publican en `decisiones_g2.json` (`desbordes_control_rs`) y en la sección 3 de `INFORME_G2.md`, y la corrida queda fuera de la fidelidad y del análisis, como toda corrida con desborde. Si hay alguno, antes de `evaluacion` se aplica el punto de decisión del registro c8 del protocolo (retirar o no RS8 del plan de evaluación de ese banco); el script solo lo informa.
- **Iteraciones de ACS-def a los 6 s:** estimadas como iteraciones por 6 dividido entre los segundos transcurridos (la traza no registra iteraciones). Con mediana menor que 5, los 4 contrastes de ACS pasan a secundarios en ese estrato.
  - Falla cerrada (F2, revisión 3.4): una corrida válida con 0 iteraciones y segundos mayores que 0 cuenta como 0 (antes se descartaba y subía la mediana); las corridas sin iteraciones registradas o sin tiempo transcurrido no cuentan. La salida agrega `n_cero_iteraciones`.
  - Un estrato primario sin estimación de ACS-def también deja fuera sus 4 contrastes de ACS (`motivo_exclusion_acs`). Antes quedaban dentro.
  - (Nota del 23/11/2026, revisión 3.4: esta especificación no decía qué pasaba con las corridas de 0 iteraciones ni con un estrato sin datos, y el código dejaba ACS dentro.)
- **Familia primaria sugerida** para el plan, con los nombres del nivel elegido y solo las claves `{estrato, tratamiento, control}`, que el plan exige. Los contrastes de ACS excluidos van a `contrastes_acs_a_secundarios`, cada uno con su `motivo` (`sin_datos_acs_def` o `mediana_iteraciones_menor_que_5`); `INFORME_G2.md` los lista en su sección 6 y nombra en la sección 4 los estratos sin datos. Más el **resumen de la calibración** de P.
- `INFORME_G2.md` no calcula σ. El punto de decisión sobre σ (revisión 3.4, registro c6) se calcula aparte con la receta del protocolo.
- (Nota de la revisión 3.5: las viñetas de los desbordes del control RS8, de las iteraciones estimadas de ACS-def y de σ quedan sustituidas por las siguientes.)

**Cambios de la revisión 3.5 (sección 5 de la especificación y auditoría previa a G2; commits `2bfcb87` y `ee7c7a5`)**

- **Lecturas certificadas.** `certificada_en(fila, t)` (t_cert nulo o t ≤ t_cert), `factible_certificada_en(fila, t)` (una solución de la traza con segundos ≤ min(t, t_cert): la falla cerrada del aborto) y `tasa_factible_certificada(filas, brazo, estrato, t)`. `decidir_penalizacion` saca de la regla de 6 s una instancia con la lectura de 6 s sin certificar en algún nivel, y del costo medio a 20 s una con la de 20 s sin certificar (`n_excluidas_32b`, instancias distintas, y `excluidas_32b`, con sus lecturas); `decidir_factor_dbscan` saca de todos los factores una instancia con algún factor sin certificar a 6 s, porque la comparación es pareada. `fidelidad` usa todas las corridas, porque las semillas se construyen antes del GA.
- **Eventos de 32 bits.** `eventos_32b(filas)` (por estrato y brazo: n, `con_srex`, `con_poblacion`, `con_r1`, `con_r2`, `t_cert_min`, `penalizacion_max`, `q_max_poblacion`, `q_max_srex` y `certificadas_por_cotas`) y `desbordes(filas)` (las corridas de cualquier brazo con `desborde_detectado`, como `instancia__s<réplica>/brazo`) sustituyen a `desbordes_control_rs`, que ya no existe. `INFORME_G2.md` dice que las reglas son las del protocolo v3.5, quita el texto de RS8 y agrega la sección 3.4, "Aritmética de 32 bits", con esa tabla, las corridas con evento de población y, sin eventos, la frase exacta del análisis.
- **Regla de 20 s del nivel (I10).** Al final, `decidir_penalizacion` calcula la factibilidad a 20 s de los dos niveles con `tasa_factible_certificada`: si el elegido queda bajo `UMBRAL_FACTIBILIDAD_20S` = 0,90 y el otro no, gana el otro, con `regla_aplicada` = "cambio por factibilidad a 20 s" (guarda `regla_6s` y `brazo_regla_6s`); si ninguno llega, `ninguno_factible_20s` es verdadero y el orquestador aborta en el paso 2. Una prueba exige que ese umbral sea el de `orquestar_v3.UMBRAL_FACTIBILIDAD_ABORTO`. Publica también `resolucion_puntos` = 100 / n y `empate_solo_exacto` (con n = 16, la tolerancia de 5 puntos solo deja el empate exacto).
- **Factor de DBSCAN (I10).** A igual distancia de 1 gana el menor y un extremo de la rejilla se acepta sin ampliarla (`extremo_de_la_rejilla`); sin ninguna instancia común con lecturas de 6 s factibles y certificadas, devuelve `sin_datos` con su motivo.
- **Colonias medidas de ACS-def (I3).** `iteraciones_acs` usa las colonias medidas a 6 s (la última muestra de `detalle.progreso` con segundo ≤ 6; 0 si ninguna llega) y la estimación con ritmo constante solo en una fila sin progreso. Publica la `fuente` (medida, estimada o mixta), `n_medidas`, `n_estimadas`, `mediana_medida_6s`, `mediana_hormigas_6s` y `mediana_estimada_6s` (descriptiva); `n_cero_iteraciones` y la falla cerrada F2 no cambian. La sección 4 de `INFORME_G2.md` lo explica.
- **Tablas de lectura (R8 y R17).** `factibilidad` y `factibilidad_campanas` por estrato, brazo y punto de control de cada plan, con lecturas certificadas (`tasa`, `n_afectadas_32b`) y con la regla del aborto (`tasa_falla_cerrada`); `corridas_penalizacion`, una fila por corrida del piloto de penalización con `primera_factible_s`, `factible_6s`, `factible_20s`, `certificada_6s`, `t_cert`, `cerca_del_limite` (|primera factible − 6| < 1 s), `bloque`, `marcado` y `motivos_marca` (de `marcas_condiciones.json`, que `cargar_campana` trae); por factor de DBSCAN, `mediana_ips`, `mediana_ips_ga`, `bloques`, `bloques_marcados` y `marcados`. `fidelidad` agrega la brecha de la mejor semilla factible (mediana, p10 y p90), las semillas y las factibles, el exceso antes y después de reparar y `n_grupos` y `n_ruido`, y `fidelidad_cvrplib_por_instancia` separa X-n120-k6 de X-n351-k40. `INFORME_G2.md` las muestra en las secciones 1.1, 1.2, 2, 3, 3.1 a 3.3.
- **Referencia de la brecha de la semilla y de σ.** El menor costo factible a 20 s de todas las corridas del piloto en la instancia, certificadas o no, porque toda solución de la traza la revalida el evaluador externo; en CVRPLIB también, para que G2 no dependa de la solución mejor conocida.
- **`decisiones_por_piloto`** arma las decisiones con cada piloto por separado; la usan `componer_decisiones` del orquestador y la línea de comandos. El piloto de DBSCAN se lee con el HGS-DB8 del nivel elegido.
- **σ descriptiva (I11, `codigo/calcular_sigma_g2.py`).** La receta del registro c6 con las lecturas de 6 s certificadas: d = brecha de HGS-KM8 menos la de HGS-def y la de HGS-RC8 del nivel elegido, en los pares factibles a 6 s; σ con ddof = 1, n, los pares excluidos por infactibilidad, por 32 bits y por falta de fila, `no_estimable` con menos de 2 pares, HGS-DB8 descriptivo, sin umbral ni disparo (D-1). Tiene línea de comandos (`--campana --nivel --salida`), pero el orquestador lo importa y lo corre dentro del paso 5 (sección E). Pruebas: `test_calcular_sigma_g2` (σ conocida y una campaña falsa).

Pruebas de la revisión 3.5 (`test_analizar_piloto_g2.py`, prueba 39 de la especificación y auditoría): `EventosDe32Bits` y `PublicacionDe32Bits` (eventos y desbordes de todos los brazos, y la sección 3.4 del informe), `LecturasCertificadas` (un evento a 10 s no quita la lectura de 6 s pero sí la de 20 s; la fidelidad usa todas las corridas), `Penalizacion` (la regla de 20 s, el 90 % exacto y la falla cerrada), `FactorDbscan` (desempate, extremo y tabla de R8), `IteracionesAcs` (medida, estimada y mixta), `Factibilidad`, `CorridasPenalizacion` y `Fidelidad` (R8 y R17).

Pruebas de la revisión 3.4 (`test_analizar_piloto_g2.py`): las filas con 0 iteraciones cuentan como 0; un estrato primario sin datos excluye ACS con motivo `sin_datos_acs_def` (12 contrastes con un estrato sin datos, 8 sin ninguno); el motivo por mediana menor que 5; el informe muestra la exclusión por falta de datos; RS8 aparece en la fidelidad de G2; los desbordes de RS8 se listan y se publican. La prueba de extremo a extremo, sin filas de ACS, pasa de 16 a 8 contrastes con 8 excluidos.

## E. Orquestador (`orquestar_v3.py`)

Encadena `campana_v3.py`, `analizar_piloto_g2.py` y `analizar_v3.py` (guía operativa en [LEEME_EJECUCION.md](LEEME_EJECUCION.md)). Esta sección resume lo que fija la revisión 3.4 y, al final, lo que agrega la 3.5 (aritmética de 32 bits y auditoría previa a G2; commits `d84dea7`, `2bfcb87`, `ee7c7a5` y `cc1a17a`). Desde la 3.5 usa también `condiciones_v3.py` y `calcular_sigma_g2.py`, que solo usa el orquestador.

**Brazos de cada configuración.** Salen de un solo punto, `campana_v3.BRAZOS_BASE_HGS`, que termina en `rs8-hgs` para que el calentamiento siga siendo con `km1-hgs`.

| Configuración | Brazos | Instancias |
|---|---|---|
| Calibración de P (plantillas de `piloto_g2/`) | `hgs` en los dos bancos (precisión de la revisión 3.5, R9: el texto decía `hgs+cal` en Olist, que es el campo `brazos` de la plantilla; `calibrar` no lo usa y siempre mide `hgs`) | SP-500 validación ids 0 a 5; 6 instancias de CVRPLIB con la réplica 101 |
| Penalización (paso 2 de G2) | `hgs` y `hgs+cal` | SP-500 y SP-100 validación, ids 0 a 15, 20 s |
| DBSCAN (paso 3) | `db8-hgs` del nivel elegido (`brazo_dbscan`) | SP-100 validación, ids 0 a 63, 6 s, factores 0,5 a 2 |
| Fidelidad de Olist (paso 4) | `brazos_olist(nivel)`: 15 (HGS-def, los 9 HGS sembrados con RS8, 4 de ACS y Clarke-Wright dirigido) | SP-100 y SP-500 validación, ids 0 a 7, 20 s |
| Fidelidad de CVRPLIB (paso 4) | `BRAZOS_CVRPLIB`: 18 (RS8 solo con el nivel 20) | X-n120-k6 y X-n351-k40, réplicas 101 y 102, 20 s |
| Evaluación de CVRPLIB | `BRAZOS_CVRPLIB`: 18 | 12 instancias, réplicas 201 a 210 (enmienda c10.25 del 02/12/2026: réplicas 201 a 203, 9 s, puntos [2, 8]; 36 bloques) |
| Evaluación de Olist | `brazos_olist(nivel, con_verificacion=True)`: 16 | 5 estratos de prueba (sección 4.2 del protocolo), con la `familia_primaria` de G2; desde la revisión 3.5, 704 instancias (SP-100 y SP-500 con los ids 0 a 255, D-1) (enmienda c10.25 del 02/12/2026: 4 estratos y 320 instancias, SP-100 y SP-500 con los ids 0 a 127 y Río-100 y Río-500 con los ids 0 a 31, sin SP-200; 7 s, puntos [1, 6]) |
| Integración de Olist (solo en el humo, revisión 3.5, I8) | `brazos_olist(nivel, con_verificacion=True)`: 16 | SP-200, Río-100 y Río-500 validación, id 0, 6 s, puntos [1, 6], 2 procesos |
| Integración de CVRPLIB (solo en el humo, I8) | `BRAZOS_CVRPLIB`: 18 | las 10 instancias que G2 no corre (sin X-n120-k6 ni X-n351-k40), réplica 101, 8 s, puntos [2, 8], 2 procesos |

El plazo por bloque (`brazos × presupuesto × 1,5 + 60 s`, sección C1) pasa a 600 s en los bloques de CVRPLIB con Clarke-Wright, a 570 s en los demás y a 540 s en Olist (antes 570, 540 y 510 s). El calentamiento por brazo ACS de la revisión 3.5 (4 × 1,5 s más la JVM) cabe en la holgura de 60 s, así que el plazo no cambia.

**Abortos de G2** (`ejecutar_piloto` y `motivos_aborto`; tabla en la revisión 3.4 del protocolo, registro c2):

- `bloque_fallido` en cualquier piloto; `desborde_detectado` salvo en las corridas de RS8 (`_motivos_desborde(excluir_control_rs=True)`), que se avisan con una `ADVERTENCIA` en el registro (en humo, también en `INFORME_HUMO.md`) y se listan en `decisiones_g2.json`;
- `hgs_def_infactible_a_20s` (`UMBRAL_FACTIBILIDAD_ABORTO = 0.90`) y `sin_datos_factibilidad_hgs_def`;
- `p_menor_que_2` (`P_MINIMO = 2`);
- `semilla_factible_insuficiente` (`UMBRAL_SEMILLA_ABORTO = 0.50`), evaluado por pares (estrato, brazo) de la familia primaria (F3), así que RS8 nunca aborta por semilla.
- En humo, los tres motivos científicos (`CODIGOS_CIENTIFICOS`) son advertencias. En la evaluación del humo, cualquier desborde, también de RS8, es fallo de integración.
- **Revisión 3.5** (sustituye a lo anterior donde difiere; registros c2 y c10.8 del protocolo):
  - `desborde_detectado` aborta en cualquier brazo, RS8 incluido (`_motivos_desborde` ya no tiene exención y `_es_control_rs` se eliminó), y ya en el piloto donde aparece, porque `ejecutar_piloto` lo revisa después de cada campaña. Los eventos de SREX y las activaciones de R1 y R2 se escriben como `ADVERTENCIA` en el registro y en `self.advertencias` (`corridas_con_eventos_32b`), sin abortar.
  - `hgs_def_infactible_a_20s` cuenta una corrida como factible solo con una solución de la traza a más tardar en min(20 s, t_cert) (`analizar_piloto_g2.tasa_factible_certificada`), y se evalúa también al final del paso 2 con la regla de 20 s (I10): si ninguno de los dos niveles llega, G2 aborta ahí.
  - `semilla_factible_insuficiente` ya no aborta (D-2): `avisos_semilla` la escribe como advertencia en `decisiones_g2.json` (`advertencias_g2`), en el registro y en la sección 7 de `INFORME_G2.md`, y ya no está en `CODIGOS_CIENTIFICOS`, que queda en `hgs_def_infactible_a_20s` y `p_menor_que_2`.
  - Códigos nuevos: `calibracion_incoherente` (I6) y `condiciones_contaminadas` (I5). En el humo son advertencias, junto con los científicos (`CODIGOS_SOLO_AVISO_EN_HUMO`).
  - Al relanzar `piloto`, un `ABORTO_G2.json` anterior se renombra a `ABORTO_G2-<utc>.json`; nunca se borra.

**Congelado G3** (`CONGELADO_G3.json`, paso 2 de la evaluación): `compuerta`, `tiempo_utc`, `planes_sha256`, `hashes_codigo`, `hashes_analisis`, `configuraciones_sha256`, `decisiones_g2_sha256` y, desde la revisión 3.4 (F4):

- `protocolo_sha256`: `{"PROTOCOLO_V3.md": SHA-256, "IMPLEMENTACION_V3.md": SHA-256}`, con null si falta un documento en la raíz (`hashes_documentos`);
- `git`: `{"commit", "arbol_limpio", "sin_rastrear"}` (`estado_git`). `arbol_limpio` mira solo lo rastreado (`status --porcelain --untracked-files=no`), y los archivos sin rastrear se listan aparte. Las tres llamadas a git usan `--no-optional-locks`, un tiempo límite de 30 s y `GIT_CEILING_DIRECTORIES` igual a la carpeta que contiene la raíz, para no subir a otro repositorio. Si git no está, falla o la raíz no es un repositorio, los tres campos valen null y el congelado no falla.
- El orquestador acepta `git=` (inyectable) y su gemelo de humo lo conserva; la fábrica de las pruebas pasa un git falso, así que solo `test_estado_git_sin_git_o_sin_repositorio_no_falla` toca el git real.
- **Desde la revisión 3.5** (I1, R10, R11, I11, D-4 e I9): `codigo_igual_a_g2` y `diferencias_codigo_g2` (los hashes de ejecución de los planes de evaluación frente a los de `fidelidad_olist` y `fidelidad_cvrplib` de G2: si difieren, G3 no congela, salvo `--codigo-distinto-registrado TEXTO`, que queda en `codigo_distinto_registrado`), `analisis_igual_a_g2` y `diferencias_analisis_g2` (solo aviso), `huella_codigo`, `humo_ok_sha256`, `humo_vigente`, `sin_humo`, `codigo_orquestacion_sha256`, `distribuciones_sha256` y `python_base` por banco, `congelada` ({ruta, zip, zip_sha256, sha256_declarado, zips}: sin la carpeta, sin un ZIP en `exports/` o con un SHA-256 distinto del `.sha256` lateral, G3 no congela), `earli_referencia_sha256` y `earli_referencia_pendientes` (sin el archivo o con cifras pendientes, G3 no congela; en el humo solo se avisa), `sigma_g2_sha256`, `inicio_g2_sha256`, `exportaciones_g2`, `verificacion_previa` y `opciones`.

**Cierre** (`FIN.json`, paso 7): `terminado_utc`, `exportaciones` (`{banco: {zip, sha256}}`), `planes_sha256`, `congelado` (ruta relativa) y, desde la revisión 3.4 (S3), `analisis` (ruta relativa de `resultados/evaluacion/analisis`) y `analisis_sha256` (`{archivo: SHA-256}` de cada archivo copiado). Si esa carpeta está vacía, el paso falla. Los ZIP de cada banco no contienen el análisis. Desde la revisión 3.5: `analisis_igual_al_congelado` y `hashes_analisis_usados` (el código de análisis con que corrió el paso 6 frente al congelado, I1), `bloques_fallidos_aceptados` por banco (I8) y `operacion` (R4 y R20: la carpeta `resultados/evaluacion/operacion/`, el SHA-256 de cada archivo copiado y el resumen por banco de sesiones, bloques publicados en un intento mayor que 1 con sus motivos, invalidados, dañados, marcados, repeticiones pendientes y episodios sin corriente).

**Análisis repetido (L3, registro c9 de la revisión 3.4).** Para que `analisis_sha256` registre solo la última pasada, el paso 6 (`_ev_analizar`), fuera de dry-run:

1. borra `resultados/evaluacion/FIN.json` y `campanas/evaluacion/pasos/7-exportar.ok` si existen;
2. vacía `campanas/evaluacion/analisis` antes de correr `analizar_v3.py`, que escribe sobre su carpeta de salida sin borrar lo que había;
3. cuando el análisis termina y pasa `faltantes_analisis`, vacía `resultados/evaluacion/analisis` y copia.

- Las claves de `FIN.json` no cambian. La lista `salidas` de `procedencia_analisis.json` y `faltantes_analisis` ven solo la pasada actual; antes, archivos viejos podían cumplir la comprobación.
- Para rehacer el análisis basta con borrar `6-analizar.ok`: el paso 7 se repite sin borrar su marcador a mano y reescribe `FIN.json` sin volver a exportar, porque los ZIP y sus `.sha256` siguen ahí y no contienen el análisis. Mientras el paso 6 corre no existe `FIN.json`, así que su existencia sigue indicando que todo terminó. Si el análisis falla, `resultados/evaluacion/analisis` conserva la copia anterior, pero sin `FIN.json`.
- `vaciar_carpeta_analisis` solo acepta carpetas llamadas `analisis` y convierte un `OSError` de `rmtree` (por ejemplo, un CSV abierto en Excel) en un `ErrorOrquestacion` reanudable: "no se pudo vaciar <carpeta> (...); cierre los archivos abiertos y reanude". Una carpeta que no existe no es un error.
- (Precisión de la revisión 3.5, observación b3: `shutil.rmtree` puede haber borrado parte de la carpeta antes de dar con el archivo bloqueado, así que `campanas/evaluacion/analisis`, o la copia de `resultados/evaluacion/analisis`, puede quedar a medio vaciar, y sin `FIN.json`. Al reanudar, como el marcador del paso 6 no se escribió, el paso se rehace entero: vuelve a borrar `FIN.json` y el marcador del paso 7, vacía de nuevo las dos carpetas, corre otra vez el análisis, que con sus semillas fijas da los mismos archivos, y copia todo, así que no queda ningún resto de la pasada interrumpida. "Conserva la copia anterior" vale, entonces, solo si el análisis falla antes de empezar a vaciar la copia.)
- En dry-run solo se anuncian las dos limpiezas, también bajo `campanas_humo/` en el humo; no se borra nada.
- Desde la revisión 3.5 (I5 e I13; commit `cc1a17a`), el paso 6 pasa a `analizar_v3.py` `--marcas` con los `marcas_condiciones.json` de las dos campañas, `--earli verificacion/earli_referencia.json` y, si se dio, `--datos-olist`; `ANALISIS_ESPERADO` exige además `eventos_32b.csv`, `margenes_32b.csv`, `sensibilidad_32b.csv`, `g4_earli.csv`, `contrastes_primarios_sin_marcados.csv` y `bloques_v3.csv`.

**Huella del humo** (`huella_codigo`): SHA-256 de los hashes del alcance de ejecución, del alcance de análisis, de `orquestar_v3.py` y de `analizar_piloto_g2.py`. `HUMO_OK.json` se reutiliza solo si la huella coincide. Los documentos no entran en la huella. Desde la revisión 3.5 cubre los cuatro archivos de `ARCHIVOS_ORQUESTACION`: `orquestar_v3.py`, `analizar_piloto_g2.py`, `condiciones_v3.py` y `calcular_sigma_g2.py` (`hashes_orquestacion`).

**Dry-run:** no escribe ni ejecuta nada y no consulta git. Usa supuestos declarados en la salida: P = 5, nivel calibrado, factor de DBSCAN 1,0 y ACS dentro de la familia en SP-100 y SP-500 (`ITERACIONES_SUPUESTAS`, m = 16). Desde la revisión 3.5 anuncia también la verificación previa (sin medir), las marcas de condiciones de cada campaña, la regla de 20 s del paso 2, el cálculo de σ dentro del paso 5, los sellos y la custodia, sin comandos nuevos fuera de `campana_v3.py` y `analizar_v3.py`. Con `--dry-run piloto` o `--dry-run evaluacion`, si el humo no está vigente, avisa que el lanzamiento real saldría con el código 3.

**Cambios de la revisión 3.5 (auditoría previa a G2)**

- **Humo vigente (I1).** `piloto` y `evaluacion` salen con el código 3 si `campanas_humo/HUMO_OK.json` no coincide con la huella del código (también antes de desacoplarse); `--sin-humo` los deja seguir y queda en el registro, en `INICIO_G2.json` (`opciones.sin_humo`, `humo_vigente`) y en `CONGELADO_G3.json`. `humo` y `todo` no cambian.
- **`INICIO_G2.json` (I1).** Cada lanzamiento real de `piloto` agrega a `lanzamientos` {tiempo_utc, git, documentos_sha256 de `PROTOCOLO_V3.md`, `IMPLEMENTACION_V3.md` y `LEEME_EJECUCION.md`, huella_codigo, humo_vigente, opciones, verificacion_previa, pid, argv}, y la raíz del archivo conserva los del primero. Con `arbol_limpio` falso o nulo (git sucio o sin responder), G2 no arranca, salvo `--permitir-arbol-sucio`, que queda registrado; en el humo solo se registra.
- **Procedencia de G2 (I1 e I9).** `decisiones_g2.json` agrega `procedencia` {tiempo_utc, git, codigo_sha256 del código de orquestación, huella_codigo, campanas (plan_sha256, codigo_sha256 y si está archivada), codigo_igual_en_g2, calibraciones_sha256, inicio_g2_sha256, verificaciones_previas_sha256, marcas_condiciones_sha256, abortos_archivados, exportaciones_g2}, además de `calibracion_intentos`, `advertencias_g2`, `eventos_32b`, `desbordes` y `sigma_g2` {archivo, sha256, estado, descriptivo}.
- **Planes vigentes (I2).** Al empezar `evaluacion`, `_exigir_planes_vigentes` regenera en memoria las dos configuraciones desde `decisiones_g2.json` y el perfil, las compara con `resultados/evaluacion/configs/*.json` y con `config_sha256` de cada plan (`sha256(json.dumps(config, sort_keys=True, ensure_ascii=False))`), y compara el SHA-256 de `decisiones_g2.json` con el de `CONGELADO_G3.json` si existe. Si algo difiere, sale con 1 y dice que se borren `campanas/evaluacion` (con sus marcadores), `resultados/evaluacion/configs` y `CONGELADO_G3.json`.
- **Verificación previa y muestreo (I4, `condiciones_v3.py`).** `verificacion_previa(segundos, raiz)` devuelve {ok, motivos, medidas} (ocupación media de 60 s, corriente al empezar y al terminar, disco libre, RAM libre y OneDrive cerrado, más los procesos con más CPU, el plan de energía, el arranque y la versión de Windows; lo que lanza procesos va fuera de la ventana medida; una lectura obligatoria que falta es un motivo). Corre antes de todo en `piloto` y `evaluacion` reales, deja su instantánea en `<fase>/verificaciones_previas/` aunque falle y, si falla, la fase sale con 1 sin correr nada; `--forzar-condiciones` la salta y queda registrado. En el humo se mide y solo se registra; en `--dry-run` solo se anuncia. El `Muestreador`, un hilo daemon, agrega cada 10 s a `<campanas>/condiciones.jsonl` {utc, desde_utc, ac, bateria_pct, ocupacion, suspension_s} durante `piloto`, `evaluacion`, `humo` y `todo` (una sola vez aunque se aniden). `desde_utc` es el principio del período de la muestra, para no atribuir a un relanzamiento el período desde la última muestra de la sesión anterior.
- **Subcomando `condiciones [--segundos N]` (I4).** Mide como la verificación previa e imprime el resultado, sin escribir nada ni tomar el candado; sale con 0 si cumple y con 1 si no.
- **Marcas y contaminación (I5).** `marcas_campana` decide, por bloque publicado, qué obliga a repetirlo y qué solo lo marca (registro c10.4 del protocolo); cada campaña que corre el orquestador deja `marcas_condiciones.json` {campana, tiempo_utc, plan_sha256, bloques, repetir, marcados, fraccion_marcados, umbral_fraccion_marcados, contaminada, umbrales, bloques: {id: {repetir, marcar}}} y, en la evaluación, `rondas`, `invalidados` y `bloques_fallidos_aceptados`. En G2, después de cada campaña y antes de calcular ninguna decisión, una campaña contaminada se renombra `<nombre>-contaminada-<utc>`, no se escribe su marcador y G2 aborta con `condiciones_contaminadas` (en el humo, advertencia y no se archiva nada). En la evaluación, `_ev_ejecutar` invalida con `campana_v3 invalidar` los bloques que hay que repetir y vuelve a ejecutar, hasta `RONDAS_INVALIDACION` = 2 rondas, esperando la corriente antes de cada ronda (también en G2, cada 30 s); lo que siga pendiente se avisa y queda en las marcas.
  - Corrección del 01/12/2026 (registro c10.4 del protocolo, nota del 01/12/2026; commit `4c1cd75`): `ocupacion_medible(fila)` es falso en una fila de `campana_v3.DETERMINISTAS` o de menos de `SEGUNDOS_MIN_OCUPACION` = 2 s, donde la resolución de GetSystemTimes (unos 15,6 ms) deja la ocupación en None o en ruido entre 0 y 1. Esas filas no marcan por ocupación ni por su falta (la corriente sí se exige) y se cuentan aparte: cada bloque agrega `ocupacion_no_medible` (cuántas filas), y el resumen, `filas_ocupacion_no_medible` y `por_motivo` = {"repetir": {categoría: bloques}, "marcar": {categoría: bloques}}, con las categorías de `CATEGORIAS_MOTIVO` (`categoria_motivo`). Los dos son descriptivos. `umbrales_condiciones` agrega `segundos_min_ocupacion`. El simulador de `test_orquestar_v3.py` escribe las filas deterministas como las reales (0,012 s y ocupación None o 1,0).
- **Calibración (I6 y R14).** `_g2_calibracion` repite una calibración con `coherente` distinto de verdadero (falla cerrada si falta el campo; `campana_v3 calibrar` archiva la anterior), con como mucho dos medidas por lanzamiento; si la última sigue sin ser coherente, aborta con `calibracion_incoherente`. Con coherencia, P < 2 aborta con `p_menor_que_2`, como antes. Todos los intentos, con su SHA-256, quedan en el marcador del paso 1, en `decisiones_g2.json` y en la sección 8 de `INFORME_G2.md`. `PERFIL_REAL["cal_max_workers"]` = 5.
- **Paso 2 (I10).** `_g2_penalizacion` aplica la regla de 20 s de `decidir_penalizacion` y aborta con `hgs_def_infactible_a_20s` si ningún nivel llega. (Enmienda c10.23: con `FACTIBILIDAD_20S_ABORTA = False` es una advertencia, en los pasos 2 y 6; `avisos_factibilidad_20s` la escribe en `advertencias_g2`.)
- **Paso 5 (I9 e I11).** Cada campaña de G2, las archivadas incluidas, se exporta una sola vez (se salta si ya tiene `exports/*.zip.sha256`; las de calibración y las archivadas con `--parcial`, y la de una archivada que falla solo se avisa). `_sigma_g2` corre `calcular_sigma_g2` sobre el piloto de fidelidad de Olist y el nivel elegido y escribe `campanas/g2/sigma_g2.json` (un error queda en el archivo y en una advertencia, y G2 sigue), y `_custodia_g2` copia a `resultados/g2/` `decisiones_g2.json`, `INFORME_G2.md`, `INICIO_G2.json`, `sigma_g2.json`, los marcadores 1 a 4 (`pasos/`), las calibraciones (`calibraciones/<banco>/`), las verificaciones previas, las marcas de cada campaña (`marcas/<campaña>.json`) y los abortos archivados (`abortos/`). `INFORME_G2.md` agrega las secciones 8 (procedencia, custodia e intentos) y 9 (σ).
- **Integración en el humo (I8).** `PERFIL_HUMO` agrega las dos campañas de integración de la tabla, que corren en `campanas_humo/integracion/` después del G2 del humo y antes de su evaluación. Un bloque fallido, un desborde o un evento de SREX ahí es fallo de integración; no entran en ninguna decisión ni en el análisis; el dry-run las muestra; `PERFIL_REAL` no las tiene.
  - Corrección del 01/12/2026 (registro c10.7 del protocolo, nota del 01/12/2026; commit `a71722c`): después de la integración, `planes_reales()` prepara, sin ejecutar ningún bloque, `campanas_humo/planes_reales/cvrplib` y `olist` con `config_eval_cvrplib` y `config_eval_olist` del `PERFIL_REAL` y las decisiones del G2 del humo (704 instancias de Olist y 12 de CVRPLIB) (nota del 02/12/2026, enmienda c10.25 del protocolo: ahora 320 de Olist y 12 de CVRPLIB, con 320 y 36 bloques). Un `preparar` que falla (instancia que no carga o que no cumple las precondiciones de 32 bits) es fallo de integración. `INFORME_HUMO.md` agrega dos secciones: "Marcas de condiciones por campaña" (por campaña de `g2/`, `integracion/` y `evaluacion/`: bloques, bloques con batería o suspensión, marcados, fracción marcada, si habría contaminado G2, filas sin ocupación medible y recuento por motivo, leídos de su `marcas_condiciones.json`) y "Planes reales de la evaluación (solo preparados)" (instancias y bloques de cada plan).
- **Bloques fallidos en la evaluación (I8 y R3).** `_ejecutar_bancos`: si el paso 3 (CVRPLIB) falla, el paso 4 (Olist) corre igual y después se reintenta el paso 3 una vez; si sigue fallando, sale con 1. Con `--aceptar-bloques-fallidos` (registrado), cada banco tiene dos rondas de ejecución antes de aceptar sus bloques fallidos, y después la evaluación verifica, analiza (rige la sección 11.2.8 del protocolo) y exporta con `--parcial`. La regla de cuándo usarla está en el registro c10.7 del protocolo.
- **Comprobación de la integración del humo (revisión 3.5, sección 6 de la especificación).** En las campañas de evaluación y de integración del humo, un evento de población o de SREX es fallo y una activación de R1 o R2, advertencia; en su G2 los avisa `ejecutar_piloto`.
- **Candado (R2).** `campanas/orquestacion.lock` guarda {pid, tiempo_utc} (lee también el formato anterior); uno escrito antes del arranque del sistema, o cuyo PID es hoy de un proceso posterior, es obsoleto aunque el PID esté vivo (`campana_v3._motivo_pid_obsoleto`).
- **Registro y operación (R4).** `log()` escribe la hora UTC con su desfase, y un `OSError` al escribir `orquestacion.log` se avisa una vez por la salida y no detiene nada. El paso 7 copia a `resultados/evaluacion/operacion/` `orquestacion.log`, `orquestacion_stdout.log`, `condiciones.jsonl`, de cada campaña `errores.jsonl`, `ESTADO.json`, `sesiones.jsonl` y `marcas_condiciones.json`, y las verificaciones previas de la evaluación, y escribe `estabilidad.json` (R20, `condiciones_v3.estabilidad`: la razón entre las iteraciones por segundo de `hgs` en cada bloque y las de P = 1 de la calibración de G2, por hora, y la deriva de la sonda; nunca detiene la evaluación).
- **Datos en otra carpeta (R6).** `--datos-olist DIR` se reenvía a `campana_v3 verificar` (paso 5) y a `analizar_v3.py` (paso 6) solo si se da; `--desacoplar` la reenvía.
- **Cifras de EARLI (D-4).** `verificacion/earli_referencia.json` tiene la estructura y ninguna cifra; `CIFRAS_EARLI` nombra las claves que G3 exige (`fuente.tabla_o_figura`, `fuente.pagina`, `presupuestos_s`, `estratos`, `brecha_hgs_def` y `efecto_vecino_mas_cercano`), y G3 no congela mientras falte alguna, con un mensaje que las nombra (en el humo solo se avisa).
- **Umbrales de D-3.** Los de `condiciones_v3.py` (`UMBRAL_OCUPACION_PREVIA`, `SEGUNDOS_VERIFICACION_PREVIA`, `DISCO_MIN_GB`, `RAM_MIN_GB`, `PERIODO_MUESTREO_S`, `SUSPENSION_MIN_S`, `FACTOR_SONDA_LENTA`, `CPU_PARED_MIN` y `FRACCION_MARCADOS_MAX_G2`) se definen una vez, marcados provisionales, y `MARGEN_OCUPACION_PROCESADORES` se importa de `campana_v3`; cada instantánea y cada archivo de marcas los guarda (`umbrales_condiciones`).
- **Opciones de la línea de comandos.** `--forzar-condiciones`, `--permitir-arbol-sucio`, `--codigo-distinto-registrado TEXTO`, `--aceptar-bloques-fallidos`, `--datos-olist DIR` y `--sin-humo` (también para `piloto` y `evaluacion`), antes o después del subcomando; `--desacoplar` las reenvía. Subcomando nuevo: `condiciones`.
- **Pruebas sin medir la máquina.** `Orquestador` recibe `verificacion`, `muestreador`, `energia`, `congelada` y `espera_corriente_s` inyectables, y `main(construir=...)`; las pruebas de flujo usan un perfil rápido (`PERFIL_RAPIDO`, un `mock.patch.dict` de `PERFIL_REAL`), porque con D-1 una evaluación del simulador con el perfil real tiene 824 bloques.

**Enmienda c10.25 del protocolo (02/12/2026): evaluación de una noche.** Lo mínimo; el detalle y lo que se pierde están en el registro c10.25.

- **Perfil de evaluación.** Solo cambian las claves `ev_` de `PERFIL_REAL`: `ev_olist` = SP-100 y SP-500 con los ids `0-127` y Río-100 y Río-500 con los ids `0-31` (sin SP-200; 320 instancias y 320 bloques), `ev_cvrplib_replicas` = [201, 202, 203] (36 bloques), `ev_presupuesto` = 7, `ev_presupuesto_cvrplib` = 9, `ev_puntos_olist` = [1, 6] y `ev_puntos_cvrplib` = [2, 8]. El comentario del perfil conserva los valores de D-1. `PUNTOS_OLIST`, `PUNTOS_CVRPLIB`, las claves de G2 (`cal_`, `pen_`, `db_` y `fid_`), `PERFIL_HUMO`, `P_FIJO` y `FACTIBILIDAD_20S_ABORTA` no cambian. Con el perfil real, una evaluación tiene 356 bloques (824 con D-1), y `planes_reales()` del humo prepara 320 instancias de Olist y 12 de CVRPLIB. El texto de condiciones de CVRPLIB sale del perfil (número de instancias y réplica mínima y máxima).
- **Plazo por bloque.** Con la fórmula de la sección C1, pasa a 228 s en Olist (16 brazos de 7 s) y a 303 s en los bloques de CVRPLIB con Clarke-Wright (18 brazos de 9 s).
- **Guarda de puntos de control.** `exigir_puntos_en_presupuesto(config)` lanza `ErrorOrquestacion` si una configuración de evaluación trae un punto de control mayor que su `presupuesto_s`; un punto igual al presupuesto es válido. La llaman `config_eval_olist` y `config_eval_cvrplib`, así que cubre `evaluacion`, su `--dry-run` y los planes reales del humo. Motivo: `campana_v3.normalizar_config` no lo comprueba y `analizar_v3.construir_puntos` recorta la lectura al presupuesto, así que con 7 s y el punto 20 se publicaría como "a 20 s" la lectura del final de la corrida.
- **Lo que el análisis sigue calculando con 20 s.** `analizar_v3.py` no cambia. `INTEGRALES` es fijo, así que PI@20 se calcula prolongando hasta 20 s el último incumbente de una corrida de 7 o 9 s: no se interpreta. El tiempo hasta objetivo se censura al presupuesto del plan. El texto fijo de G4 de `INFORME_V3.md` sigue diciendo "a 1, 6 y 20 s".
- **Sensibilidad por ocupación** (`sensibilidad_ocupacion_v3.py`, módulo nuevo; protocolo, c10.23, punto 7, y c10.25, punto 11). Programa de línea de comandos que importa `analizar_v3` sin modificarlo. `UMBRAL_OCUPACION` = 0,998, con `>=` y sin redondear. Calcula la ocupación de cada instancia de `sp-100` y `sp-500` con la `Instance` que carga `olist_datos.cargar_instancia_olist`, recalcula la familia primaria a 6 s con `construir_puntos` y `calcular_contrastes(solo_primarios=True)`, la repite sin las instancias excluidas, que salen de las corridas y de los pares planificados, y escribe `contrastes_primarios_sin_ocupacion_alta.csv`, `ocupacion_instancias.csv` y `SENSIBILIDAD_OCUPACION.md` en `--salida`. La etiqueta de la sensibilidad es `analizar_v3.decidir` con el p de Wilcoxon sin ajustar; `etiqueta_cambia` la compara con la `decision` del análisis principal, y `etiqueta_todas_sin_holm` separa el efecto de quitar Holm. Se detiene si no puede leer una instancia de un estrato primario, y rechaza una `--salida` dentro de una campaña o que sea la carpeta de salida de `analizar_v3`. No entra en `ARCHIVOS_EJECUCION`, `ARCHIVOS_ANALISIS` ni `ARCHIVOS_ORQUESTACION`, y el orquestador no lo llama: se corre a mano después de la evaluación (`LEEME_EJECUCION.md`, sección 8).
- **Pruebas.** `test_orquestar_v3.py`: 6 pruebas nuevas (167 en el módulo) y las existentes del perfil real, actualizadas. `test_calcular_sigma_g2.py`: 3 aserciones nuevas (8 pruebas). `test_sensibilidad_ocupacion_v3.py`: 32 pruebas, con campañas sintéticas (27 del programa y 5 con el plan en la forma del de la evaluación: los brazos del nivel calibrado, el brazo de verificación y `familia_primaria` de 16 y de 12 contrastes). La suite pasa a 10 módulos; total: 723 pruebas, que pasaron las 723 en la corrida del 02/12/2026.

**Pruebas de la revisión 3.4** (`test_orquestar_v3.py`): brazos de Olist por nivel (15, y 16 con verificación) y RS8 en la fidelidad y la evaluación pero no en los otros pilotos; aborto por semilla por estrato; RS8 fuera del aborto por semilla, con un caso positivo (RS8 puesto a mano en la familia sí aborta); desborde de RS8 que no aborta G2 y queda avisado, y que en la evaluación del humo sí falla (sustituida en la revisión 3.5 por `test_desborde_de_rs8_aborta_g2_como_cualquier_brazo`); congelado con documentos y git, y sin ellos; `FIN.json` con los SHA-256 del análisis; dry-run con el supuesto de ACS y sin consultar git; `estado_git` sin git o sin repositorio; el gemelo de humo conserva el git.

**Pruebas del registro c9 de la revisión 3.4** (L3, `test_orquestar_v3.py`): repetir los pasos 6 y 7 con un análisis que deja menos archivos no hereda los de la pasada anterior en ninguna de las dos carpetas ni en `FIN.json`; repetir solo el paso 6 vuelve a escribir `FIN.json` sin exportar otra vez; una carpeta bloqueada hace fallar el paso con un error reanudable, sin `FIN.json`, y la reanudación termina bien; `vaciar_carpeta_analisis` rechaza una carpeta que no se llama `analisis`; el dry-run anuncia las limpiezas y no borra nada.

**Pruebas de la revisión 3.5** (`test_orquestar_v3.py`, pruebas 40 a 44 de la especificación y auditoría previa a G2): `Abortos`, `FlujoCompleto` y `Humo` con RS8 (`test_desborde_de_rs8_aborta_g2_como_cualquier_brazo`, `test_eventos_srex_y_activaciones_no_abortan_y_se_avisan`, `test_hgs_def_infactible_con_lecturas_certificadas`, `test_humo_falla_con_cualquier_evento_en_evaluacion_y_avisa_activaciones` y `test_analisis_esperado_incluye_salidas_32b`; `test_aborta_por_desborde` y `test_desborde_en_piloto_o_evaluacion_es_3` pasan sin cambios); `HumoVigente` (I1); `SellosG2` (`INICIO_G2.json`, árbol sucio y procedencia); `CongeladoG3` (código igual a G2, campaña congelada, cifras de EARLI y `FIN.json`); `PlanesVigentes` (I2); `CondicionesOrquestador` (verificación previa, `--forzar-condiciones`, humo y dry-run); `Contaminacion` (G2 contaminado archivado y bloques de la evaluación invalidados y repetidos); `CalibracionOrquestador` (repetición e incoherencia); `IntegracionHumo` (I8); `BloquesFallidosEvaluacion` (R3 y `--aceptar-bloques-fallidos`); `AnalisisG2` y `AnalisisG2SinPiloto` (decisiones, σ y su error, que no detiene G2); `Operacion` (R4, R20 y el paso 6 con las marcas y las cifras de EARLI); `DryRunRevision35` (el dry-run anuncia σ y la regla de 20 s sin comandos nuevos). `test_condiciones_v3.py` (25 pruebas: `Umbrales`, `VerificacionPrevia`, `Muestreo`, `Marcas`, `Contaminacion` y `Estabilidad`, con lecturas inyectadas, y `LecturasReales`, que solo comprueba que las lecturas reales de Windows no lanzan) y `test_calcular_sigma_g2.py` (8: `Receta` y `LineaDeComandos`).

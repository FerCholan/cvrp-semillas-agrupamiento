# Adaptación de ACS para el piloto CVRP

Se reutiliza el código GPL-3.0 de `afurculita/VehicleRoutingProblem`, commit
`9b491d55ee8ea9e428b3405cbed43c95d3ef45fd`. La copia sin modificar está en
`../../fuentes/ACS-original`, junto con su licencia y procedencia. Este ACS es
una implementación pública independiente; no representa GTG-ACO ni una réplica
exacta de un artículo. `AdaptedAcs.java` deriva de `AntColonySystemSolver.java`;
el resto de las clases algorítmicas se compila directamente de la copia original.
La adaptación y el puente que la acompaña se distribuyen bajo GPL-3.0.

## Ejecución y dependencia

Hace falta un JDK 21 o posterior, con `java` y `javac`. `JAVA_HOME`, si está
definido, selecciona el JDK; de lo contrario se usan los ejecutables de PATH.
Por ejemplo, en este equipo se puede seleccionar JDK 21 con:

```powershell
$env:JAVA_HOME = 'C:\Program Files\Java\jdk-21'
```

`AcsBridge` compila con `--release 21` al entrar en su contexto. No necesita
Maven, JCommander, entrenamiento, GPU ni conexión de red. El archivo original
`VRPRunner.java`, único que requiere JCommander, queda fuera de esta compilación.
El trabajador Java persiste entre corridas y anuncia que está listo antes de
iniciar sus presupuestos. La búsqueda es secuencial. Se fijan
`-XX:ActiveProcessorCount=1`, `-XX:+UseSerialGC` y `-Xbatch`, de modo que la
compilación JIT no se ejecute en segundo plano mientras avanza el algoritmo.
La primera corrida puede pagar compilación JIT y carga diferida de clases.
El lote preparado usa `--calentar`: ejecuta todos los métodos en A-n32-k5,
semilla 0 y tres iteraciones antes de la evaluación, y guarda esas corridas
por separado. La opción no promete eliminar todo efecto residual de JIT.
En la v3, cada trabajador de `campana_v3.py` calienta su JVM con A-n32-k5 y, en
un bloque con ACS, corre además cada brazo ACS del bloque 1,5 s sobre la
instancia del bloque con semilla 0 (`CALENTAMIENTO_ACS_S`, auditoría previa a
G2, I7). Esas corridas se descartan: `bloque.json` guarda solo sus tiempos y sus
hormigas.

El puente registra versiones reales de Java/javac, argumentos de JVM, parámetros,
SHA-256 de todas las fuentes compiladas y del propio puente, y tiempo de
preparación excluido. El registro de compilación está en `build/compilation.log` y el de errores del
trabajador en `build/worker.stderr.log`. Los archivos generados de `build/` no
son necesarios para reconstruir el programa.

Para trabajar en paralelo, `AcsBridge(build_dir=..., stderr_log=...)` (o las
variables de entorno `ACS_BUILD_DIR` y `ACS_STDERR_LOG`) separan el directorio de
compilación y el registro de errores de cada proceso. Las clases compiladas se
guardan en `classes-<hash>`, con un hash SHA-256 de todas las fuentes y de la
versión de `javac`; si ya existen con el mismo hash se reutilizan (`metadata
["compilation"]` vale `"reused"`), y la publicación es atómica, de modo que
varios procesos pueden compartir un mismo `build_dir`.

## Cambios respecto del original

1. Se reciben desde Python la matriz entera exacta, demandas, capacidad y máximo
   de vehículos. Java no recalcula ni redondea distancias y no recibe la solución
   de referencia de CVRPLIB.
2. Se mantienen los parámetros ACS predeterminados: alpha=1, beta=2, rho=0.1,
   omega=0.1, q0=0.9, diez hormigas, búsqueda local FULL y candidatos=30.
   En modo de tiempo, el tope de iteraciones es `Integer.MAX_VALUE`; en modo de
   iteraciones se respeta el número solicitado. Una iteración cuenta como
   completa solo cuando termina sus diez hormigas.
3. Los candidatos internos pueden exceder la flota. El mejor exportado y los
   eventos de mejora exigen cobertura, capacidad y número de rutas <= k. Se
   contabilizan las observaciones rechazadas por flota; no son necesariamente
   hormigas distintas, porque se inspeccionan varios estados de búsqueda local.
4. La feromona global refuerza el mejor factible cuando existe. Antes de hallar
   uno, utiliza un candidato auxiliar ordenado por número de rutas y luego
   distancia. Este criterio difiere del mínimo costo irrestricto del original.
   Los candidatos auxiliares nunca se exportan como soluciones factibles.
5. Se conserva un candidato factible tanto antes de la búsqueda local como tras
   cada movimiento aceptado. La copia es inmutable y se valida en Java. Esto
   evita perder una solución válida porque una mejora posterior consume el plazo.
6. Una solución inicial opcional se valida, conserva y refuerza una vez con la
   actualización global antes de construir hormigas. Es la adaptación que
   permite comparar centros aleatorios, K-Means y DBSCAN. No se impide que ACS
   abandone la partición inicial. No se emplean HGS, BKS ni un reparador oculto.
7. El plazo se comprueba por cliente construido, hormiga y movimiento de descenso.
   Una exploración completa del vecindario puede excederlo antes de devolver el
   control. No se aplica el movimiento si el plazo ya expiró. Python conserva
   también el tiempo total y permite excluir todo evento observado fuera del
   presupuesto. Un exceso no se convierte en tiempo gratis de búsqueda.

## Matrices asimétricas (v3)

El snapshot `../../fuentes/ACS-original` NO se modifica (conserva su hash de
procedencia). Las clases que suponían simetría se sustituyen por copias
parcheadas con la misma ruta de paquete, bajo `ro/uaic/info/...` en esta
carpeta. Las genera `preparar_adaptacion.py` con sustituciones de texto exactas
(cada una exige un número fijo de coincidencias, o el script falla) y llevan un
aviso de modificación; la licencia es GPL-3.0. `AcsBridge` compila las copias
parcheadas en lugar de los tres originales. Sustituciones:

8. `ro/uaic/info/VrpInstance.java`
   - `validate`: se elimina el rechazo de matrices no simétricas. Se conservan
     matriz cuadrada, diagonal 0, valores no negativos y no NaN.
   - El bucle interior recorre ahora todo `j` (antes solo el triángulo superior,
     que bastaba por la simetría), de modo que se validan todas las entradas.
   - La comprobación de longitud máxima usa `d(0,i) + d(i,0)` en lugar de `2*d(0,i)`.
   - Se actualiza el texto Javadoc.
9. `ro/uaic/info/local/TwoOpt.java`: el delta de invertir `route[i..j]` suma el
   costo interno del segmento invertido y resta el original (`bwd[j]-bwd[i]` menos
   `fwd[j]-fwd[i]`, con sumas prefijas por pasada, O(L)). Sin esto la búsqueda
   aplicaba inversiones con delta falso y podía ciclar.
10. `ro/uaic/info/local/Neighbourhood.java`
    - `relocate`: para el Or-opt invertido el delta y el crecimiento de la ruta
      destino usan `innerRev` (arcos internos recorridos al revés) en vez de
      reutilizar `inner` (hacia adelante).
    - `scanRelocations`/`tryRelocate`: se acumula `innerRev` y la variante
      invertida suma `innerRev - inner` (el filtro `promising` usa el delta correcto).
    - `twoOpt` y `tryTwoOpt`: se suma `reversalDelta(route, i, j)`, un bucle O(L)
      con el costo dirigido del segmento invertido, como `TwoOpt::evalWithinRoute` de PyVRP.
    - Los movimientos de intercambio y de intercambio de colas conservan el
      sentido de recorrido, por lo que su delta no cambia.
11. `AdaptedAcs.java` (generado): la feromona se actualiza por arco dirigido.
    El espejo `tau[j][i]` (actualización local y global) solo se aplica si la
    matriz es simétrica (campo `symmetric`, calculado al construir el solver).
    Desviación deliberada de "sin espejo" literal: así las instancias simétricas
    reproducen exactamente la ejecución anterior (prueba de regresión X-n120-k6) y
    las asimétricas aprenden por sentido.

12. `Neighbourhood` guarda el indicador `symmetric` (calculado una vez al construirlo) y
    `reversalDelta` devuelve 0 sin recorrer el tramo cuando la matriz es simétrica,
    donde ese término vale exactamente 0. Así ACS simétrico conserva la velocidad de
    la línea base y la regresión bit a bit.

### Limitaciones del vecindario con matrices asimétricas

Son limitaciones heurísticas de la búsqueda local, no errores de los deltas (que el
arnés verifica contra el recálculo completo):

- Se excluye la inversión de la ruta completa (`i == 1 && j == size - 2`). Con matrices
  simétricas no cambia el costo, pero con asimétricas sí puede cambiarlo, de modo que
  ese movimiento nunca se evalúa.
- Las listas de candidatos se ordenan por `d(u, ·)` (distancia saliente de `u`). En
  `relocate` se usan también para elegir arcos entrantes, para los que la cercanía
  relevante sería `d(·, u)`; un buen arco entrante puede quedar fuera de la lista.
- La feromona dirigida solo se aprende por sentido cuando la matriz es asimétrica; con
  una matriz simétrica se refleja (véase el punto 11).

## Progreso y CPU del hilo (auditoría previa a G2, I3)

13. `AdaptedAcs.java` (generado): un aviso de progreso, `Runnable progress`, que el
    constructor recibe después de `observer`. `solveLimited` lo llama justo después
    de contar cada hormiga completada (`antsCompleted++`) y justo después de contar
    cada colonia completa (`iterationsCompleted++`). El aviso no consume el generador
    aleatorio ni cambia el orden de ninguna operación del algoritmo: con un límite de
    iteraciones la corrida es la misma bit a bit (prueba de regresión X-n120-k6).
14. `AcsWorker.java` (escrito a mano):
    - cada aviso emite `{"event":"progress","iterations":N,"ants":M}`, con las colonias
      y las hormigas completas en ese momento; hay uno por hormiga y otro por colonia;
    - cada `improvement` agrega `iterations` y `ants`, los contadores en el momento en
      que se observó la mejora (la encontró la hormiga en curso, o es la semilla inicial
      con 0 y 0);
    - `done` agrega `cpu_thread_s`: la CPU del hilo que resolvió, según `ThreadMXBean`,
      desde que recibió la solicitud (`null` si la JVM no puede medirla). El
      `ThreadMXBean` se obtiene al cargar la clase, antes de `ready`, fuera de todo
      presupuesto.
    - `AsymmetricDeltaCheck.java` pasa un aviso vacío al constructor.

Con el ritmo medido en validación (unas 35 hormigas por segundo con 100 nodos y
alrededor de 1 con 500), una corrida de 20 s emite a lo sumo unos 800 avisos.

Las distancias siguen siendo enteras: Python envía `instance.distances` ya escalada.
`AsymmetricDeltaCheck.java` (arnés, compilado con las fuentes del puente) compara
cada delta de 2-opt y Or-opt, incluido el invertido, con el recálculo completo
sobre instancias y rutas aleatorias asimétricas; también comprueba que
`best(IMPROVING)` no pasa por alto un movimiento de mejora y que `TwoOpt.improve`
informa la ganancia real. Se ejecuta desde `test_v3_acs.py`.

## Tiempo y protocolo de comunicación

El presupuesto de cada llamada incluye validación de semilla, serialización,
transferencia, lectura de datos, matrices, candidatos, inicialización de feromona
y búsqueda. La compilación y el arranque de la JVM se separan y registran antes
del experimento, al igual que las importaciones de los otros solucionadores.
Una construcción agrupada hecha previamente debe compartir el mismo `start` y
`deadline` de la llamada para incluir su costo.

La entrada del trabajador es una línea de enteros ASCII: nanosegundos restantes
(-1 para iteraciones), dimensión, capacidad, flota, semilla, iteraciones, número
de rutas iniciales (-1 si no existen), demandas, matriz por filas y rutas
precedidas de su longitud. La salida es JSON por líneas, vaciado inmediatamente:
`ready`, `initialized`, `improvement`, `progress`, `done` o `error`. Cualquier otro
evento detiene la corrida con error.

Un lector de Python marca `perf_counter()` al recibir cada línea. Las trazas
guardan el tiempo relativo al `start` original, costo y rutas completas, incluso
cuando se solicita solo una salida resumida, y, en cada mejora de Java, `iteracion`
y `hormigas` (colonias y hormigas completas). `detalle["progreso"]` guarda
`[segundos, colonias, hormigas]` de cada `progress`, con el instante de recepción, y
`detalle["cpu_jvm_s"]`, el `cpu_thread_s` de `done`. Se comprueban de nuevo en Python
cobertura, capacidad, flota y costo, y que los contadores nunca retrocedan, que cada
mejora traiga los del último aviso y que `done` cierre con los del último aviso. El
tiempo de recepción es conservador: un retraso de comunicación no adelanta una
solución en el presupuesto.

La ausencia de solución factible se representa con rutas `None`, no con costo
cero ni con una solución que exceda la flota. El mismo proceso se mantiene vivo
después de esas corridas; cada solicitud crea instancia, generador aleatorio,
feromonas, auxiliares e incumbente nuevos. Solo persiste el entorno Java/JIT.

## Reconstrucción de la fuente adaptada

`preparar_adaptacion.py` permite regenerar `AdaptedAcs.java` (con el aviso de
progreso del punto 13) y las copias parcheadas de `VrpInstance`, `TwoOpt` y
`Neighbourhood` a partir de la copia original e identifica todas las sustituciones. Los archivos Java ya se entregan
generados y son los que compila el puente. No se modifica el snapshot original.

```powershell
.\.venv\Scripts\python.exe .\adaptaciones\acs\preparar_adaptacion.py
```

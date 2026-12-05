# Ejecución de G2 y de la evaluación v3

Guía operativa de `codigo/orquestar_v3.py`, que encadena la compuerta G2 (piloto de validación), el congelado G3 y la evaluación completa. Puede hacerlo de una vez, sin intervención manual, pero para la corrida real se recomienda en dos tramos, con una revisión entre el piloto y la evaluación (sección 2). Las reglas científicas están en [PROTOCOLO_V3.md](PROTOCOLO_V3.md) (secciones 4.2, 5, 6.8, 10, 11, 12 y 13; desde la revisión 3.5, también el registro c10, con las reglas de la auditoría previa a G2) y la implementación en [IMPLEMENTACION_V3.md](IMPLEMENTACION_V3.md).

G2 y la evaluación deben correr una sola vez. Por eso el orquestador comprueba lo que puede (sección 1.3) y registra todo lo que se salta, y esta guía dice qué hacer en cada caso, sin decisiones a ojo.

## 1. Antes de lanzar: lista de verificación operativa

Viene de la auditoría previa a G2 (sección 5 de `verificacion/auditoria_g2/auditoria_previa_g2.md`), actualizada con lo que ya hizo la ronda final del 24/11/2026. En los comandos, `...` abrevia el intérprete y `orquestar_v3.py`, como en la sección 2. El orquestador comprueba una parte: antes de `piloto` y de `evaluacion` mide la máquina 60 s (ocupación, corriente, disco, RAM y OneDrive) y no arranca si no cumple, exige el humo vigente para el código y, en G2, el árbol de git limpio. El resto depende de quien lanza.

Reglas generales, siempre:

- Laptop conectada a la corriente. Con batería, el procesador baja la frecuencia y las medidas no valen. Desde la revisión 3.5 el orquestador lo mide: sin corriente no lanza bloques nuevos y espera a que vuelva, y un bloque que corrió con batería se repite (registro c10.4 del protocolo).
- Nada pesado en el equipo y no tocarlo mientras corre: cualquier carga ajena afecta las iteraciones por segundo, que es lo que el protocolo mide.
- El orquestador mantiene el equipo despierto (Windows no se suspende mientras corre), pero no impide que alguien cierre la tapa o apague la pantalla manualmente con una política de energía distinta. Hay que configurar "Al cerrar la tapa: No hacer nada" (abajo).
- No modificar archivos de `codigo/` después de lanzar: los procesos verifican los hashes del código antes de cada bloque y se detendrían.

### 1.1 Decisiones y mediciones pendientes del autor

- [ ] **D-3, umbrales** (registro c10.3): con la máquina limpia (sección 1.3), medir con `... condiciones` y decidir si algún umbral provisional cambia. Si cambia, se cambia en su único lugar del código, se registra en el protocolo, se confirma en git y se repite el humo. Antes de G2.
  - Desde el 01/12/2026 (notas de c10.3), D-3 se decide además con: (1) una medición con la máquina limpia, datos de validación y 5 procesos en paralelo de las magnitudes de las marcas (CPU sobre pared de HGS y de ACS, ocupación por fila y razón de la sonda), con un script que use `piloto.run_case` como los de `verificacion/corredor/`, archivada en `verificacion/` con su SHA-256; y (2) la tabla "Marcas de condiciones por campaña" de `INFORME_HUMO.md` del humo final (sección 1.2). `... condiciones` no mide esos umbrales.
  - Si G2 aborta dos veces seguidas por `condiciones_contaminadas` con la máquina limpia, no se relanza sin una enmienda fechada en el registro c10.3 que diga qué umbral cambia y por qué, decidida solo con las marcas, las verificaciones previas y `condiciones.jsonl`, nunca con resultados; se confirma en git y se repite el humo.
  - **Decidido el 01/12/2026 (registro c10.19).** Se adoptan los umbrales provisionales. La medición de 5 procesos se sustituye por `... condiciones`, la tabla de marcas del humo final y las marcas del propio G2. Lo que queda antes de G2 es revisar esa tabla (sección 1.2); la regla de los dos abortos sigue vigente.
- [ ] **Sobrecarga de la regla de 32 bits** (revisión 3.5): con la máquina limpia, repetir `sobrecarga.py` y `sobrecarga_ampliada.py` con los comandos de `verificacion/aritmetica_32b/nuevas/LEEME.md` y anotar las dos cifras en la revisión 3.5. Si la ampliada sigue por encima de 0,5 %, G2 no se lanza hasta que el autor decida. Antes de G2.
  - **Decidido el 01/12/2026 (registro c10.19).** G2 y la evaluación se corren con el código actual aunque la suplementaria supere 0,5 % (la sobrecarga es igual en todos los brazos). No se repite antes de G2; después de la evaluación es opcional y solo descriptiva.
- [ ] **Sello externo** (registro c10.12): enviar al asesor el hash del commit y el SHA-256 de `PROTOCOLO_V3.md`, o subirlos a un remoto privado, y registrarlo en el protocolo. Antes de G2.
  - Orden (nota del 01/12/2026 de c10.12): primero todas las notas pendientes (D-3, sobrecarga, humo final y correcciones), después el commit final y recién entonces el sello de ese commit. El registro del sello va en `verificacion/sello_externo.md`, en un commit posterior que no toca `PROTOCOLO_V3.md`, `IMPLEMENTACION_V3.md` ni este archivo, y dice que el SHA-256 sellado es el del commit anterior.
  - **Cambio de orden del 01/12/2026 (registro c10.19).** Como el humo y G2 se corren sin red, el sello se hace antes del humo, sobre el commit del registro c10.19. Si el humo pasa sin cambios, no hace falta otra nota; si obliga a cambiar algo, se registra, se confirma y el sello se repite antes de G2.
  - (Nota del 02/12/2026, registros c10.23 y c10.24.) Vuelve a regir c10.12: el sello de cada commit nuevo se envía antes de `piloto`. `verificacion/sello_externo.md` todavía no existe: se crea en un commit posterior al envío del sello del commit de c10.25 y anterior a `evaluacion` (registro c5), no entre el envío y `piloto`, con una fila por sello y lo que conste de cada uno. Entre enviar el sello y lanzar `piloto` no se confirma nada en git: el lanzador anota como sellado el commit en que arranca.
- [x] **D-4, cifras de EARLI** (registro c10.11): transcribirlas en `verificacion/earli_referencia.json`. Antes de G3; sin ellas, G3 no congela. Hecho el 01/12/2026 (registro c10.19; evidencia en `verificacion/earli_lectura/`).
- [x] **D-5, criterios de H2 a H5 y RQ3** (registro c10.15): adoptarlos, cambiarlos o reemplazarlos. Antes de G3. Adoptados sin cambios el 01/12/2026 (registro c10.19).

### 1.2 Antes del humo final

- [ ] Todo el código y los documentos confirmados en git (G2 no arranca con el árbol sucio).
- [ ] Recomendado: repetir, desde `codigo/`, la comparación completa de inercia con el código final (unos 2,5 min; es determinista): `"%VENV%/Scripts/python.exe" -I -B inercia_32b.py comparar --procesos 4 --salida <carpeta nueva>/inercia.jsonl` debe decir 36 de 36 y salir con 0.
- [ ] Que no corra ninguna tarea automática, tarea programada ni prueba.
- [ ] Lanzar el humo con `--desacoplar` desde la terminal que se usará para G2 (mejor una terminal independiente, no la integrada de VS Code).
- [ ] Mientras corre, cerrar esa terminal y VS Code: así se comprueba que el modo desacoplado sobrevive.
- [ ] Comprobar `VEREDICTO: HUMO OK` en `campanas_humo/INFORME_HUMO.md`, y que sus advertencias no incluyen eventos de 32 bits ni activaciones de R1 o R2.
- [ ] Revisar la tabla "Marcas de condiciones por campaña" de `INFORME_HUMO.md` (desde el 01/12/2026). Una campaña con "Contaminaría G2: sí" por motivos distintos de una carga real del equipo (por ejemplo, CPU sobre pared baja en ACS o sondas lentas con la máquina quieta) bloquea G2 hasta ajustar el umbral de D-3 con una nota fechada en el registro c10.3, confirmarla en git y repetir el humo. Las filas de Clarke-Wright ya no marcan por ocupación: aparecen en "Filas sin ocupación medible".
- [ ] Comprobar en la tabla "Planes reales de la evaluación" de `INFORME_HUMO.md` que `planes_reales/olist` tiene 704 instancias y 704 bloques y `planes_reales/cvrplib`, 12 instancias y 120 bloques.
  - (Nota del 02/12/2026, enmienda c10.25.) Con la evaluación de una noche son 320 instancias y 320 bloques en `planes_reales/olist` y 12 instancias y 36 bloques en `planes_reales/cvrplib`. El lanzador de esa noche (`cadena_g2.ps1`, fuera del repositorio) lo comprueba y no lanza G2 si no coincide.

### 1.3 Antes de G2

**Sistema**

- [ ] Pausar Windows Update 7 días (Configuración, Windows Update, Pausar actualizaciones) y comprobar que no haya un reinicio pendiente.
- [ ] Cerrar VS Code y dejar que termine su actualización pendiente.
- [ ] Reiniciar una vez. Al volver, cerrar lo que se abre solo: OneDrive, Spotify, iCloud, ProtonVPN, Steam, Riot, Unified Remote, el icono de VMware, NVIDIA Overlay y FxSound.
- [ ] Cerrar también Chrome, Zoom y las demás aplicaciones de escritorio. Desconectar la pantalla USB.
- [ ] Esperar de 10 a 15 min con el equipo quieto.
- [ ] Panel de control, Opciones de energía, "Elegir el comportamiento del cierre de la tapa": "No hacer nada" para la tapa y para el botón de encendido, en batería y en corriente (powercfg oculta esa opción; el panel la muestra).
- [ ] Mantener el modo "Mejor rendimiento".
- [ ] Fijar el modo térmico de Lenovo (Fn+Q, por ejemplo Rendimiento), anotarlo y no tocarlo hasta `FIN.json`.
- [ ] Cargador firme en un enchufe que nadie apague; laptop sobre una superficie dura y ventilada.
- [ ] Cerrar ProtonVPN y apagar el Wi-Fi: el flujo no usa la red.
- [ ] Seguridad y mantenimiento, "Iniciar mantenimiento", y esperar a que termine.
- [ ] Hacer antes un análisis rápido de Defender y comprobar en el Administrador de tareas que MsMpEng no use CPU.
- [ ] Opcional, con costo de seguridad: exclusiones de Defender para la venv y para `CVRP-v3` (pide administrador).
- [ ] No lanzar G2 cerca de las 02:00 ni entre las 16:30 y las 18:30, cuando Defender suele analizar.
  - (Nota del 02/12/2026, registro c10.24.) El primer lanzamiento de G2 arrancó a la 01:15, hora local (06:15 UTC), cerca de las 02:00. c10.20 dio la hora en UTC y no lo señaló. El lanzador del 02/12/2026 espera si son entre la 01:00 y las 03:00. No espera la franja de 16:30 a 18:30: lo anota en su registro como desvío, con la hora del último examen de Defender.

**Comprobaciones**

- [ ] En el Administrador de tareas no queda ningún `python.exe` ni `java.exe`.
- [ ] Al menos 15 GB libres en C: y unos 16 GB de RAM libres (el orquestador exige 8 GB).
- [ ] `... condiciones` da `CONDICIONES: OK`, con una ocupación media bajo el umbral de D-3 (0,06 mientras sea provisional).
- [ ] `... estado` dice que el humo está vigente.
- [ ] Justo antes de lanzar, comprobar que el SHA-256 de `datos_v3/olist/olist-sp-100-test.npz` y de `olist-sp-500-test.npz` es el de la columna "después" de `verificacion/d1_256/LEEME.md` (por ejemplo con `sha256sum`). No correr la línea de comandos de `olist_datos.py` ni `convertir_protocolo`: reescribirían los `.npz` y su SHA-256 cambiaría aunque el contenido fuera el mismo.

**Sello y copia**

- [ ] Todo confirmado en git.
- [ ] El sello externo de la sección 1.1, hecho y registrado.
- [ ] Copiar a un disco externo o a la nube los manifiestos de `datos_v3/`, `externos/olist_vrp_benchmark/test_problems.zip`, el ZIP de la campaña congelada (`%USERPROFILE%/CVRP-acotado-20261119/exports/`) y un `git bundle` del repositorio.

**Lanzamiento**

- [ ] `... --desacoplar piloto` desde la terminal independiente, y cerrar la terminal.
- [ ] Los primeros minutos (verificación previa y calibración) son los más sensibles: no tocar la máquina.

### 1.4 Durante G2 y la evaluación

- [ ] No cerrar la tapa, no desenchufar, no apagar ni reiniciar, no cerrar la sesión. Bloquear con Win+L sí se puede.
- [ ] No editar `codigo/`, `datos_v3/` ni la venv, y no instalar nada en la venv. Ningún otro proceso la usa hasta `FIN.json`.
- [ ] No correr pruebas, `convertir_estrato` ni otros scripts.
- [ ] No abrir `soluciones.jsonl` ni los registros de bloques: muestran costos de instancias de prueba.
- [ ] No abrir CSV ni registros con Excel, porque los bloquea.
- [ ] Consultar `... estado` cada 1 o 2 h como mucho.
- [ ] No usar la laptop para otra cosa.

### 1.5 Después de G2 y antes de la evaluación

- [ ] Revisar `resultados/g2/INFORME_G2.md` con la sección 2c: nivel y regla aplicada, factor de DBSCAN, fidelidad, colonias de ACS, P y sus intentos de calibración, familia primaria, σ (descriptiva), tabla de 32 bits y advertencias.
- [ ] Copiar `campanas/g2` (o sus ZIP) y `resultados/g2` fuera de la laptop.
- [ ] Opcional: el tamaño medio por bloque de `campanas/g2/fidelidad_olist`, proyectado a los 704 bloques de Olist (320 desde la enmienda c10.25 del 02/12/2026), da una idea de la memoria del análisis. El análisis ya lee archivo por archivo (R12), así que no hay nada que cambiar.
- [ ] D-4 y D-5 (sección 1.1), si no se hicieron.
- [ ] Confirmar en git `resultados/g2` y lo que se haya registrado en la sección 13 del protocolo, y enviar el hash al asesor.
- [ ] No cambiar código entre G2 y la evaluación. Si hiciera falta, es una desviación que se registra antes, y hay que repetir el humo: `evaluacion` lo exige, y G3 no congela si el código de ejecución difiere del de G2 (salvo `--codigo-distinto-registrado TEXTO`).
- [ ] Elegir la hora de inicio para que el final ocurra con alguien presente: con 704 instancias de Olist, unas 15 h con P = 5 (unas 18,5 h con P = 4 y 24 h con P = 3). Se puede partir en dos sesiones (sección 4).
  - (Nota del 02/12/2026, registro c10.21.) P queda fijo en 1 en los dos bancos: la evaluación dura unas 74 h de cómputo, algo más de 3 días.
  - (Nota del 02/12/2026, enmienda c10.25.) Con la evaluación de una noche (320 instancias de Olist a 7 s y 36 bloques de CVRPLIB a 9 s, con P = 1), la estimación es de entre 12,3 y 13 h. No está medida (sección 5).
- [ ] Repetir la preparación de la sección 1.3 si pasó tiempo o si el equipo se reinició.
- [ ] (Desde el 02/12/2026, enmienda c10.25.) Mirar cuánto margen deja el plazo por bloque. Con 7 s, el plazo de un bloque de Olist baja de 540 s a 228 s (16 brazos × 7 s × 1,5 + 60 s) para 105 s cronometrados: quedan unos 120 s para la preparación de las semillas, el calentamiento, las sondas y la JVM, y antes eran unos 240 s. Con el humo vigente (`campanas_humo/`, su informe y su registro), ver cuánto duraron los bloques de SP-500 de su evaluación (plazo de 204 s, solo 2 instancias); en la fidelidad de G2, cuánto pasa cada bloque de SP-500 de sus 300 s cronometrados. Si la sobrecarga se acerca a 120 s, se decide antes de lanzar: un bloque que vence su plazo se reintenta y, si vuelve a fallar, la evaluación sale con 1.
- [ ] (Desde el 02/12/2026, enmienda c10.25, punto 11.) Ensayar una vez la sensibilidad por ocupación sobre la evaluación del humo, con el comando de la sección 8. Si falla, se corrige y se confirma en git antes de leer ningún resultado de la evaluación.
- [ ] `... --desacoplar evaluacion`.
  - (Nota del 02/12/2026.) No está decidido si la evaluación se lanza con `--desacoplar` o en una ventana visible, como G2 (c10.23, punto 10). Se decide y se anota aquí antes de lanzarla. El efecto de la forma de lanzamiento está sin cuantificar (c10.24, punto 5).
  - (Nota del 03/12/2026, registro c10.26.) Decidido: en una ventana visible, sin `--desacoplar` y sin tarea programada, con `cadena_evaluacion.ps1` (fuera del repositorio, en `%USERPROFILE%/CVRP-v3-notas/2026-12-03/`). La ventana se abre por orden del autor, y el autor confirma en ella (c10.26, puntos 5 y 9).

### 1.6 Después de la evaluación

- [ ] Exportar los eventos de Windows de la ventana de la corrida y guardarlos con su SHA-256, por ejemplo:
  `wevtutil qe System /q:"*[System[(EventID=41 or EventID=42 or EventID=105 or EventID=107 or EventID=1074)]]" /f:text > eventos_corrida.txt`
  Agregar también los de WindowsUpdateClient y los de Defender (1000 y 1001).
- [ ] Copia de seguridad: los ZIP con sus `.sha256`, `resultados/`, los registros del orquestador y los eventos. Verificar los SHA-256 en el destino.
- [ ] No correr `git clean -x` en el repositorio.
- [ ] Reactivar Windows Update y el Wi-Fi.
- [ ] (Desde el 02/12/2026, registro c10.23, punto 7, y enmienda c10.25.) Correr a mano la sensibilidad por ocupación, con el comando de la sección 8. El programa tiene que estar confirmado en git desde antes de la evaluación.

## 2. Comandos recomendados (en este orden)

En los comandos, `...` abrevia el intérprete y el script:

```
"%VENV%/Scripts/python.exe" "%USERPROFILE%/CVRP-v3/codigo/orquestar_v3.py"
```

La revisión 3.4 del protocolo (sección 13, registro c5) pide correr el piloto y la evaluación por separado, con una revisión de `INFORME_G2.md` entre ambos:

1. Medir la máquina limpia, sin escribir nada: `... condiciones` (60 s; `--segundos N` cambia la duración). Sale con 0 si cumple y con 1 si no, y dice por qué.
2. Ver el plan sin ejecutar ni escribir nada: `... --dry-run todo`.
3. Prueba de humo, desacoplada, unos 30 a 35 minutos (sección 2b): `... --desacoplar humo`. Tiene que terminar con `VEREDICTO: HUMO OK` en `campanas_humo/INFORME_HUMO.md`.
4. Piloto G2, desacoplado, unos 55 a 60 minutos: `... --desacoplar piloto`.
5. Revisión de `resultados/g2/INFORME_G2.md`, con σ ya calculada en su sección 9 (sección 2c). Si hace falta registrar algo en la sección 13 del protocolo, se registra y se confirman los cambios en git antes del paso 6.
6. Evaluación, desacoplada, unas 15 horas con P = 5 (con P = 1, registro c10.21, unas 74 h): `... --desacoplar evaluacion`.

(Nota del 02/12/2026, registro c10.24 y enmienda c10.25.) Con P = 1, G2 dura bastante más que 55 a 60 min: la estimación es de 3 a 4,5 h completo y de unas 2,5 h desde el paso 3, que es lo que falta correr. La evaluación de una noche dura unas 13 h. Las dos cifras son estimaciones, no medidas (sección 5). El lanzamiento del 02/12/2026 no usa `--desacoplar` ni una tarea programada: lo inicia el autor en una ventana visible de PowerShell (c10.23, punto 10), con `cadena_g2.ps1`, que corre el humo y G2 y se detiene antes de la evaluación.

**Humo vigente obligatorio (revisión 3.5).** `piloto` y `evaluacion` salen con el código 3 si `campanas_humo/HUMO_OK.json` no corresponde al código actual (ejecución, análisis y orquestación); `... estado` dice si está vigente. `--sin-humo` los deja seguir, y queda registrado en el registro del orquestador, en `INICIO_G2.json` y en `CONGELADO_G3.json`: no se usa en la corrida real salvo con una desviación registrada.

**Antes de empezar, `piloto` y `evaluacion` miden la máquina 60 s** (la verificación previa) y no arrancan si no cumple; `piloto` exige además el árbol de git limpio. Cada lanzamiento de `piloto` queda sellado en `campanas/g2/INICIO_G2.json` (commit, SHA-256 de los documentos, huella del código, humo vigente, opciones y verificación previa).

`--desacoplar` relanza el orquestador separado de la consola y de la sesión (Windows: `DETACHED_PROCESS` y `CREATE_NEW_PROCESS_GROUP`), imprime el PID y sale. Se puede cerrar la terminal o VS Code sin matar la corrida. Lo que el proceso desacoplado imprime va a `campanas/orquestacion_stdout.log`.

**Opciones que cambian una regla** (todas quedan registradas donde actúan, y valen antes o después del subcomando; `--desacoplar` las reenvía):

| Opción | Qué hace | Cuándo |
|---|---|---|
| `--sin-humo` | `piloto` y `evaluacion` se lanzan sin humo vigente, y `todo` no corre el humo | Solo con una desviación registrada |
| `--forzar-condiciones` | Salta la verificación previa de la máquina | Solo con una desviación registrada |
| `--permitir-arbol-sucio` | `piloto` arranca con cambios sin confirmar en git | Solo con una desviación registrada |
| `--codigo-distinto-registrado TEXTO` | G3 congela aunque el código de ejecución difiera del de G2; el texto queda en `CONGELADO_G3.json` | Solo con la desviación ya registrada en la sección 13 |
| `--aceptar-bloques-fallidos` | La evaluación sigue con los bloques que fallaron tras sus reintentos | Con un error determinista, según el registro c10.7 (sección 4) |
| `--datos-olist DIR` | `verificar` y el análisis buscan los `.npz` de Olist por nombre en DIR, con comprobación de SHA-256 | Para verificar o reanalizar en otra máquina |

**Todo de una vez (no recomendado para la corrida real).** `... --desacoplar todo` corre primero la prueba de humo (salvo que ya haya pasado con este mismo código), después el piloto G2 y, solo si lo cumple, la evaluación, sin pausa entre G2 y G3. Si el humo falla, se detiene con código 3 y no toca la corrida real. Con `--sin-humo` (por ejemplo, `... --desacoplar --sin-humo todo`) se omite el humo. Los subcomandos sueltos son `humo`, `piloto`, `evaluacion`, `estado` y `condiciones`.

## 2b. Prueba de humo (primero, unos 30 a 35 minutos)

```
... --desacoplar humo
```

Corre el pipeline REAL completo pero en miniatura, en `campanas_humo/` (ignorada por git y separada de `campanas/`): verificación previa (60 s, solo se registra), calibración de P (2 procesos, 2 s, 2 instancias por banco, por rondas como la real), nivel de penalización, factores de DBSCAN 1,0 y 1,5, fidelidad, decisiones (con σ), la campaña de integración, configuraciones de evaluación, congelado, evaluación reducida (Olist test SP-100 y SP-500 ids 0 y 1 a 6 s; CVRPLIB X-n120-k6 réplicas 201 y 202 a 8 s, para pasar por el punto focal del análisis; todos los brazos, el control RS8 incluido, y 2 workers), verificación, análisis completo y exportación. Su finalidad es que la primera ejecución real descubra los errores de integración antes de la corrida larga. Los números no valen científicamente.

- **Integración (revisión 3.5, I8).** Después del G2 del humo y antes de su evaluación corre `campanas_humo/integracion/`: una instancia de validación (id 0) de SP-200, Río-100 y Río-500 con todos los brazos de Olist, a 6 s, y las 10 instancias de CVRPLIB que G2 no corre, con la réplica 101 y todos los brazos, a 8 s; 13 bloques con 2 procesos, unos 15 min. Son los estratos y las instancias que, si no, correrían con los brazos v3 por primera vez en la evaluación. No entran en ninguna decisión ni en el análisis.
- **Planes reales (desde el 01/12/2026, registro c10.7).** Después de la integración, el humo prepara sin correrlos los dos planes reales de la evaluación en `campanas_humo/planes_reales/` (704 instancias de Olist y 12 de CVRPLIB): `preparar` carga cada instancia de prueba y comprueba sus precondiciones de 32 bits, así que una instancia que no carga es un fallo de integración antes de G2. Unos 2 min.
  - (Nota del 02/12/2026, enmienda c10.25.) Los planes reales son ahora de 320 instancias de Olist (320 bloques) y de 12 de CVRPLIB (36 bloques). El perfil del humo no cambia: su evaluación sigue a 6 y 8 s, y su integración sigue corriendo una instancia de validación de SP-200, aunque la evaluación ya no corre ese estrato.
- La familia primaria del humo es la que salga de su propio G2: 16, 12 u 8 contrastes. Con 6 s en SP-500, lo más probable es que la regla de ACS (con falla cerrada desde la revisión 3.4) deje ACS fuera de ese estrato. No es un fallo.
- El humo evalúa instancias de la partición de prueba (ids 0 y 1 de SP-100 y SP-500). Ese contacto está registrado en la revisión 3.4 del protocolo (registro c1).
- Siempre empieza de cero (borra `campanas_humo/`).
- **Advertencias.** En humo, los abortos científicos (`hgs_def_infactible_a_20s`, `p_menor_que_2`) y los de la máquina (`calibracion_incoherente`, `condiciones_contaminadas`) son solo advertencias, porque el tamaño reducido o el equipo de trabajo los provocan. Desde la decisión D-2, `semilla_factible_insuficiente` ya no aborta en ningún caso: es una advertencia. La verificación previa solo se registra.
  - (Nota del 01/12/2026.) Que `condiciones_contaminadas` sea solo una advertencia en el humo no quiere decir que sea esperable con la máquina limpia: el humo final se corre con la máquina limpia y su tabla "Marcas de condiciones por campaña" se revisa antes de G2 (sección 1.2). Hasta esta fecha, las filas de Clarke-Wright, que duran milisegundos, marcaban casi siempre su bloque por la ocupación y habrían hecho abortar G2 (registro c10.4); ya no marcan por ocupación.
- **Fallos de integración** (terminan con código 3): cualquier comando con código distinto de 0, un bloque fallido, salidas de análisis faltantes, una verificación fallida, una excepción y cualquier evento de 32 bits en la evaluación o en la integración (evento de población o de SREX). En el G2 del humo, como en el real, un evento de población aborta en cualquier brazo, y los eventos de SREX y las activaciones de R1 y R2 solo se avisan; en la evaluación del humo, cualquier evento es fallo de integración y cualquier activación, una advertencia en `INFORME_HUMO.md`.
- Deja `campanas_humo/INFORME_HUMO.md`: cada comando con su código y duración, bloques validados por campaña, archivos del análisis, advertencias y una línea final `VEREDICTO: HUMO OK` o `VEREDICTO: HUMO FALLO`. Desde el 01/12/2026, también las marcas de condiciones de cada campaña (bloques marcados, fracción, si habría contaminado G2, filas sin ocupación medible y recuento por motivo) y las instancias y bloques de los dos planes reales.
- Si pasa, escribe `campanas_humo/HUMO_OK.json` con la huella del código. `piloto`, `evaluacion` y `todo` lo exigen, y `todo` no repite el humo mientras el código (ejecución, análisis y los cuatro archivos de la orquestación: `orquestar_v3.py`, `analizar_piloto_g2.py`, `condiciones_v3.py` y `calcular_sigma_g2.py`) no cambie.
- Se puede ver el plan sin ejecutar con `--dry-run humo`.

Antes de lanzar de verdad conviene ver el plan completo, sin ejecutar ni escribir nada:

```
... --dry-run todo
```

Imprime cada comando y cada configuración. Los valores que dependen de resultados todavía inexistentes (P, nivel de penalización, factor de DBSCAN e inclusión de ACS en la familia primaria, que se supone dentro en los dos estratos, con m = 16) aparecen marcados como "supuesto para el plan". Anuncia la verificación previa, las marcas de condiciones, la regla de 20 s, σ y los sellos sin medirlos ni escribirlos. El dry-run no consulta git.

## 2c. Revisión entre el piloto y la evaluación

Antes de lanzar `evaluacion` se revisa que G2 aplicó sus reglas como están escritas. Esta revisión no cambia ninguna regla ni ninguna decisión a ojo: si algo no corresponde, se registra como desviación en la sección 13 del protocolo, con su motivo, antes de G3.

- **G2 cumplida:** existe `campanas/g2/pasos/6-verificacion.ok` y no existe `campanas/g2/ABORTO_G2.json`. La copia en `resultados/g2/` se hace en el paso 5, antes de evaluar los abortos, así que su existencia no prueba que G2 se cumplió.
- **`INFORME_G2.md`, sección 1:** nivel de penalización elegido y regla aplicada, incluido un "cambio por factibilidad a 20 s" (registro c10.8), las tasas a 20 s de los dos niveles y la nota del empate exacto con 16 instancias. Secciones 1.1 y 1.2: la factibilidad a 1, 6 y 20 s y una fila por corrida del piloto de penalización (primera factible, cercanía al límite de 6 s y marca del bloque).
- **Sección 2:** factor de DBSCAN y brazo usado (`db8-hgs` si ganó el nivel 20), con la mediana de iteraciones por segundo y los bloques marcados de cada factor, y si el elegido está en un extremo de la rejilla.
- **Sección 3:** fidelidad por brazo y estrato, el control RS8 incluido: tasa de semilla factible, entrega parcial, mediana y p90 de t_sem, brecha de la mejor semilla y excesos (secciones 3.1 a 3.3). t_sem es descriptivo: no cambia brazos ni reglas (registro c10.8). La tasa de G2 es informativa: el rótulo de entrega parcial lo decide la evaluación (sección 6.8 del protocolo).
- **Aritmética de 32 bits** (sección 3.4 de `INFORME_G2.md`): se comprueba que la tabla esté completa (eventos, activaciones, penalización máxima, márgenes y corridas certificadas por cotas). No se decide nada con ella: las reglas ya están en el protocolo (revisión 3.5). Un evento de población ya habría abortado G2.
- **Sección 4:** corridas de ACS-def por estrato (`n` y `n_cero_iteraciones`), sus colonias medidas a 6 s y su mediana, con la fuente (medida, estimada o mixta). Un estrato primario sin corridas válidas de ACS-def deja ACS fuera de la familia (falla cerrada).
- **Secciones 5 a 7:** P de cada banco, familia primaria (m = 16, 12 u 8), contrastes que pasan a secundarios con su motivo y las advertencias que no abortan, como la semilla factible bajo el 50 % (D-2).
- **Sección 8:** intentos de calibración (con su coherencia), commit, huella, exportaciones de las campañas de G2, campañas archivadas por condiciones y abortos anteriores archivados. Se conservan todos los intentos y cuenta el último completo.
- **Sección 9, σ** (`sigma_g2.json`, también en `resultados/g2/`): los cuatro valores del registro c6, calculados por `calcular_sigma_g2.py` dentro del paso 5, con su n y los pares excluidos. Desde la decisión D-1 (registro c10.9) son solo descriptivos: SP-100 y SP-500 ya tienen 256 instancias y no hay nada que decidir con σ. Si el cálculo falló, el archivo lo dice y G2 siguió.
  - (Nota del 02/12/2026, enmienda c10.25.) La evaluación corre 128 instancias de SP-100 y de SP-500, fijadas por calendario y no por σ. σ sigue siendo solo descriptiva, y el motivo que G2 escribe en `sigma_g2.json` lo dice.
- **Marcas de condiciones** (`resultados/g2/marcas/`): ninguna campaña de G2 contaminada (la contaminación habría abortado G2) y los bloques marcados de cada una.
- **Commit de los cambios:** lo que se haya registrado en `PROTOCOLO_V3.md` o `IMPLEMENTACION_V3.md` se confirma en git antes de lanzar `evaluacion`. `CONGELADO_G3.json` guarda los SHA-256 de los documentos y el estado de git; si `arbol_limpio` queda falso, se explica en la sección 13.

## 3. Cómo ver el avance

```
... estado
```

Muestra si el orquestador está corriendo (con su PID), los pasos hechos y pendientes de G2 y de la evaluación y, para cada campaña, los bloques publicados, las corridas, el tiempo restante estimado y si está archivada por condiciones; también cuántos lanzamientos tiene `INICIO_G2.json` y si el humo está vigente. Si G2 abortó, lista los motivos.

Registros:

- `campanas/orquestacion.log`: línea con hora UTC (y su desfase) por cada paso y cada comando. Si el archivo está bloqueado, se avisa una vez y el registro sigue en la salida.
- `campanas/orquestacion_stdout.log`: salida cruda del proceso desacoplado, incluida la de los subcomandos.
- `campanas/condiciones.jsonl`: una muestra cada 10 s de la corriente, la batería, la ocupación del sistema y el tiempo suspendido (revisión 3.5).
- `campanas/<fase>/verificaciones_previas/`: la instantánea de cada verificación previa, aunque haya fallado.
- `campanas/<fase>/<campaña>/ESTADO.json`, `errores.jsonl` (con el tipo de cada línea: fallo, invalidado, dañado o esperando corriente) y `sesiones.jsonl` (una línea al empezar y otra al terminar cada sesión del controlador): detalle de cada campaña.
- `campanas/<fase>/<campaña>/marcas_condiciones.json`: qué bloques hubo que repetir y cuáles quedaron marcados, con los umbrales usados.

## 4. Cómo reanudar tras una interrupción

Se vuelve a lanzar el mismo comando. No hay que borrar nada.

- Cada paso deja un marcador `campanas/g2/pasos/<n>-<nombre>.ok` o `campanas/evaluacion/pasos/<n>-<nombre>.ok`. Lo hecho se salta.
- Dentro de un paso, `campana_v3 ejecutar` salta los bloques que ya tienen recibo y repite completo, con la misma semilla y el mismo orden, el que quedó a medias; el intento interrumpido no se publica ni se lee. Un `final/` dañado se aparta a `danado-intento-N/` y su bloque se repite. El orquestador invoca `ejecutar` con `--terminar-huerfanos`, que elimina trabajadores vivos de una corrida anterior; desde la revisión 3.5, tras un reinicio no termina ningún proceso cuyo PID se haya registrado antes del arranque o que hoy sea de otro programa.
- Un candado (`campanas/orquestacion.lock`, con el PID y la hora) impide dos orquestadores a la vez. Si el anterior murió, o el candado es de antes del último arranque del equipo, se ignora. Si el mensaje dice que ya hay uno corriendo, usar `estado` para confirmarlo.
- Para detener a propósito: `taskkill /PID <pid> /T /F` con el PID que muestra `estado` (o el que imprimió `--desacoplar`), y relanzar cuando se quiera. En Windows, el `python.exe` de la venv es un lanzador que arranca el intérprete real como proceso hijo: el PID que imprime `--desacoplar` es el del lanzador y el de `estado`, el del intérprete; `/T` termina el árbol entero en los dos casos.
- **Partir la evaluación en dos sesiones** (registro c10.5): detenerla así entre bloques, repetir la preparación de la sección 1.3 y relanzar el mismo comando. El bloque a medias se repite completo, y `sesiones.jsonl` y `FIN.json` registran las sesiones.
- Sin corriente, el controlador no lanza bloques nuevos y espera; con la corriente de vuelta sigue solo, sin contar fallos. Los bloques que corrieron con batería o cruzaron una suspensión se apartan con `campana_v3 invalidar` y se repiten completos, hasta 2 rondas (registro c10.4).
- Código de salida: 0 todo bien, 1 error o interrupción (reanudable; también una verificación previa que no se cumple), 2 aborto de G2, 3 fallo de integración en el humo, o `piloto` y `evaluacion` sin humo vigente.

Si G2 abortó y se corrige la causa, se vuelve a lanzar. Al empezar, el `ABORTO_G2.json` anterior se renombra a `ABORTO_G2-<utc>.json` (nunca se borra) y la procedencia de G2 lo lista. Para repetir un paso entero, borrar su marcador (y la carpeta de la campaña si hay que rehacer sus datos); se repite solo por un motivo operativo o un error de ejecución, nunca por sus resultados (registro c10.8).

**Calibración.** Una calibración no coherente (con fondo, sin corriente o con la línea base inestable) se archiva sola como `calibracion-<utc>.json` y se repite una sola vez por lanzamiento de `piloto`; si la segunda tampoco es coherente, G2 aborta con `calibracion_incoherente`. Nunca se borra un intento.

Para rehacer el análisis de la evaluación basta con borrar `campanas/evaluacion/pasos/6-analizar.ok`. Desde el registro c9 de la revisión 3.4, ese paso borra al empezar `resultados/evaluacion/FIN.json` y el marcador `7-exportar.ok`, vacía `campanas/evaluacion/analisis` antes de analizar y, si el análisis termina completo, vacía `resultados/evaluacion/analisis` antes de copiar. Después se repite también el paso 7, sin borrar su marcador a mano, y reescribe `FIN.json` sin volver a exportar. Si un archivo de esas carpetas está abierto (por ejemplo, un CSV en Excel), el paso falla con "no se pudo vaciar ..."; se cierra el archivo y se relanza el mismo comando. El borrado puede haber quitado ya parte de la carpeta, así que queda a medio vaciar y sin `FIN.json`, pero al reanudar el paso 6 se rehace entero, análisis y copia, y no queda ningún resto (observación b3).

### Si un bloque falla siempre con el mismo error (registro c10.7)

1. `campana_v3 ejecutar` reintenta cada bloque dos veces; si CVRPLIB deja bloques sin publicar, Olist corre igual y después CVRPLIB se reintenta una vez. Si sigue fallando, la evaluación sale con 1.
2. Relanzar el mismo comando, sin cambiar nada.
3. Si el mismo bloque vuelve a fallar con el mismo error, no se corrige el código a mitad de la evaluación: se registra el error en la sección 13 del protocolo y se relanza `... --desacoplar --aceptar-bloques-fallidos evaluacion`. Cada banco tiene dos rondas más y después la evaluación verifica, analiza y exporta con los bloques que falten.
4. Sus pares faltan por integridad: si ningún contraste pierde más del 5 %, el análisis los publica; si alguno lo pierde, el análisis se detiene y rige el apartado siguiente.

### Si el análisis se detiene por pares faltantes (punto 10 de la sección 11.2 del protocolo)

1. Leer el mensaje de `ParesIncompletos`: lista hasta 20 pares faltantes con su causa (fila ausente, bloque sin publicar o motivo de invalidez).
2. Si todos vienen de bloques sin publicar, relanzar el mismo comando (`... --desacoplar evaluacion`), sin cambiar código, datos ni plan: `campana_v3 ejecutar` corre solo esos bloques y el análisis se repite. Anotar en la sección 13 cuántos bloques se relanzaron y por qué. Como mucho dos veces.
3. Si los faltantes persisten o vienen de corridas publicadas e inválidas, es un defecto: se corrige con TDD, se confirma en git, se registra en la sección 13 como desviación posterior a G3 (causa, commit y alcances de hash afectados) y se vuelve a correr completa la campaña del banco afectado, en un plan nuevo. La campaña original no se borra: se mueve fuera de `campanas/evaluacion/` con otro nombre y se conserva, porque su análisis es el suplementario del punto 4.
4. En los dos casos se publica además el análisis suplementario de la campaña original con la detención desactivada, en una carpeta propia (no en `analisis`, que el paso 6 vacía), por ejemplo:

```
"<intérprete>" "%USERPROFILE%/CVRP-v3/codigo/analizar_v3.py" --campanas %USERPROFILE%/CVRP-v3/campanas/evaluacion/cvrplib %USERPROFILE%/CVRP-v3/campanas/evaluacion/olist --congelada %USERPROFILE%/CVRP-acotado-20261119 --salida %USERPROFILE%/CVRP-v3/resultados/evaluacion/analisis_suplementario_umbral_1 --marcas %USERPROFILE%/CVRP-v3/campanas/evaluacion/cvrplib/marcas_condiciones.json %USERPROFILE%/CVRP-v3/campanas/evaluacion/olist/marcas_condiciones.json --earli %USERPROFILE%/CVRP-v3/verificacion/earli_referencia.json --umbral-faltantes 1
```

5. Ningún bloque se repite por su resultado.

**Planes vigentes (I2).** Cada lanzamiento de `evaluacion` regenera las configuraciones desde `decisiones_g2.json` y el perfil y las compara con las guardadas y con cada plan; si algo cambió (por ejemplo, el perfil), sale con 1 y dice qué borrar: `campanas/evaluacion` (con sus marcadores), `resultados/evaluacion/configs` y `CONGELADO_G3.json`. Así se empieza la evaluación de cero. Si ya hay bloques corridos, no se borran: se mueven fuera con otro nombre (por ejemplo, `campanas/evaluacion-archivada-<fecha>`) y el motivo se registra en la sección 13.

**Reanalizar en otra máquina (R6).** Con los `.npz` de Olist en otra carpeta: `campana_v3.py verificar --root <campaña> --datos-olist <carpeta>` y `analizar_v3.py ... --datos-olist <carpeta>`, que exigen el SHA-256 de cada `.npz` del plan.

## 5. Duraciones esperadas

| Fase | Duración |
|---|---|
| Humo (pipeline en miniatura con la integración, 2 workers) | unos 30 a 35 min (desde el 01/12/2026, unos 2 min más por los planes reales) |
| G2 (verificación previa, calibración por rondas, penalización, 5 factores de DBSCAN, fidelidad) | unos 55 a 60 min |
| Evaluación con P = 5 (CVRPLIB unas 2,3 h, Olist unas 11,7 h, más calentamientos, verificación y análisis) | unas 15 h |

Las cifras de la evaluación salen del protocolo (sección 12, con las 704 instancias de Olist de D-1): unas 70,0 h de CPU, que con P = 5 son unas 14,0 h de corridas (17,5 h con P = 4 y 23,3 h con P = 3). Si P resulta menor que 5, la duración crece de forma casi inversa. El calentamiento de cada brazo ACS agrega unos 16 min con P = 5, y las sondas de cada bloque, unos 2 min. Las del humo y de G2 son estimaciones de la auditoría: con el código de la revisión 3.5 todavía no se corrieron (el humo con el código de `f28e895` tardó unos 16 min, sin la integración ni las mediciones nuevas).

(Nota del 02/12/2026, registros c10.21 y c10.24 y enmienda c10.25.) Con P = 1 en los dos bancos, las duraciones de la tabla ya no valen. Son estimaciones, no medidas:

| Fase | Duración con P = 1 |
|---|---|
| Humo (con su propio perfil) | unos 40 min: el del 02/12/2026 tardó de 09:09 a 09:47, hora local (registro c10.22). Es la única cifra medida de esta tabla |
| G2 completo | de 3 a 4,5 h: lo de la fila siguiente más el paso 2 (64 corridas de 20 s, unos 21 min de presupuesto; el lanzamiento del 02/12/2026 llegó al final del paso 2 en unos 24 min, de 14:48 a 15:12 UTC, registros c10.21 y c10.22) y la calibración del paso 1 |
| G2 desde el paso 3, con el paso 2 ya corrido | unas 2,5 h: 320 corridas de 6 s del piloto de DBSCAN, 224 de 20 s de la fidelidad de Olist y 68 de 20 s de la de CVRPLIB (unas 2,2 h de presupuesto), más la sobrecarga de cada bloque |
| Evaluación de una noche (c10.25) | entre 12,3 y 13 h: Olist unas 9,3 h de presupuesto (4.800 corridas de 7 s) y CVRPLIB unas 1,5 h (612 de 9 s), más unos 36 min del calentamiento de ACS, la sobrecarga de cada bloque, la verificación y el análisis |

La evaluación completa de antes, con P = 1, eran unas 74 h (registro c10.21). La sobrecarga por bloque no se ha medido en la evaluación.

## 6. Dónde quedan los resultados

Carpetas con datos pesados, ignoradas por git:

- `campanas/g2/`: campañas del piloto (también las archivadas por condiciones, `<nombre>-contaminada-<utc>`), `decisiones_g2.json`, `INFORME_G2.md`, `INICIO_G2.json`, `sigma_g2.json`, las verificaciones previas, marcadores y, si aborta, `ABORTO_G2.json` (los anteriores, como `ABORTO_G2-<utc>.json`). Cada campaña tiene sus `exports/*.zip` y `.zip.sha256` desde el paso 5.
- `campanas/evaluacion/cvrplib` y `campanas/evaluacion/olist`: campañas de evaluación, con sus `exports/*.zip` y `.zip.sha256`, `marcas_condiciones.json` y `sesiones.jsonl`; los bloques invalidados o dañados quedan en `invalidado-intento-N/` y `danado-intento-N/`.
- `campanas/evaluacion/analisis/`: salida cruda del análisis. El paso 6 la vacía antes de cada pasada.
- `campanas/condiciones.jsonl` y los registros del orquestador.

Carpetas versionables (se pueden subir a git):

- `resultados/g2/`: `decisiones_g2.json` (con su procedencia), `INFORME_G2.md`, `INICIO_G2.json`, `sigma_g2.json`, los marcadores de los pasos 1 a 4 (`pasos/`), las calibraciones con todos sus intentos (`calibraciones/<banco>/`), las verificaciones previas, las marcas de cada campaña (`marcas/`) y los abortos archivados (`abortos/`).
- `resultados/evaluacion/configs/`: las dos configuraciones de evaluación generadas desde las decisiones de G2.
- `resultados/evaluacion/CONGELADO_G3.json` (congelado G3): hora; SHA-256 de los planes; hashes de código (alcance de ejecución) y de análisis de cada plan; SHA-256 de las dos configuraciones y de `decisiones_g2.json`; y, desde la revisión 3.4, el SHA-256 de `PROTOCOLO_V3.md` e `IMPLEMENTACION_V3.md` (`protocolo_sha256`) y el estado de git (`git`: commit, `arbol_limpio` medido sobre los archivos rastreados y `sin_rastrear`). Si git no está disponible, esos campos valen null y el congelado no falla. Desde la revisión 3.5, además: si el código es el de G2, la huella y el humo, el entorno, la campaña congelada con el SHA-256 de su ZIP, σ, las cifras de EARLI, `INICIO_G2.json`, las exportaciones de G2, la verificación previa y las opciones.
- `resultados/evaluacion/analisis/`: CSV, informe Markdown, figuras PNG y JSON de procedencia. Se vacía antes de cada copia, así que solo tiene la última pasada del análisis. Desde la revisión 3.5 agrega `eventos_32b.csv`, `margenes_32b.csv`, `sensibilidad_32b.csv`, `g4_earli.csv`, `contrastes_primarios_sin_marcados.csv` y `bloques_v3.csv`, y `INFORME_V3.md`, sus secciones 10 a 13.
- `resultados/evaluacion/operacion/` (revisión 3.5): copia de los registros del orquestador, `condiciones.jsonl`, y de cada campaña `errores.jsonl`, `ESTADO.json`, `sesiones.jsonl` y `marcas_condiciones.json`, las verificaciones previas de la evaluación y `estabilidad.json` (la estabilidad de la máquina frente a la calibración de G2, por hora).
- `resultados/evaluacion/FIN.json`: SHA-256 de las exportaciones y de los planes, la ruta de `CONGELADO_G3.json` y, desde la revisión 3.4, la ruta de `resultados/evaluacion/analisis` y el SHA-256 de cada uno de sus archivos (`analisis_sha256`). Su existencia indica que todo terminó. Desde el registro c9, `analisis_sha256` registra solo los archivos de la última pasada: si el paso 6 se repite, borra `FIN.json` al empezar y el paso 7 lo reescribe. Si el análisis falla antes de vaciar la copia, `resultados/evaluacion/analisis` conserva la copia anterior, sin `FIN.json`; si falla al vaciarla por un archivo bloqueado, puede quedar a medio vaciar, y al reanudar el paso 6 se rehace entero (sección 4). Desde la revisión 3.5 dice además si el análisis se hizo con el código de análisis congelado, los bloques fallidos aceptados y el resumen operativo con los SHA-256 de `operacion/`.
- Los ZIP de exportación de cada banco no contienen el análisis (se escribe fuera de las carpetas de campaña): su custodia es `analisis_sha256` de `FIN.json`. Sí contienen, desde la revisión 3.5, `verificacion_exportacion.json`, `AUDITORIA.json` y la historia operativa de la campaña. No conviene borrar `campanas/`, porque `procedencia_analisis.json` apunta a rutas de ahí.

## 6b. Resultados del humo

Todo queda dentro de `campanas_humo/` (ignorada por git): `INFORME_HUMO.md`, `HUMO_OK.json`, las campañas de `g2/`, `integracion/` y `evaluacion/` y una carpeta `resultados/` propia (decisiones, configuraciones, congelado y análisis de prueba). No toca `resultados/` ni `campanas/`.

## 7. Qué significa cada aborto de G2

El orquestador sale con código 2, escribe `campanas/g2/ABORTO_G2.json` con los motivos y no corre la evaluación (el piloto G2 y las decisiones quedan escritos, salvo en los abortos que ocurren antes del paso 5). Los motivos posibles:

| Código | Significado | Qué hacer |
|---|---|---|
| `bloque_fallido` | Una campaña del piloto tiene bloques que fallaron tras los reintentos. Ver `errores.jsonl` de la campaña. | Corregir la causa (código, datos, memoria) y relanzar. |
| `desborde_detectado` | Una corrida de un piloto, de cualquier brazo, tuvo un evento de población de 32 bits (revisión 3.5). Con la regla R1 solo puede ser un defecto del código. | Corregir con TDD y relanzar; se registra en la sección 13. |
| `hgs_def_infactible_a_20s` | HGS-def es factible a 20 s en menos del 90 % de las 16 instancias de validación de SP-500 del piloto de penalización, contado con falla cerrada (una solución a más tardar en min(20 s, t_cert)). Desde la revisión 3.5 se evalúa también al final del paso 2: si el nivel elegido no llega y el otro sí, gana el otro; si ninguno llega, G2 aborta ahí. La línea base no sería comparable. | Desde la enmienda c10.23 (02/12/2026) ya no aborta: es una advertencia. Antes: no se evalúa con esa línea base; cualquier cambio de penalización o de presupuesto es una enmienda que se registra en la sección 13 antes de repetir. |
| `sin_datos_factibilidad_hgs_def` | No hay corridas de HGS-def en SP-500 validación (el piloto de penalización quedó incompleto). | Repetir el paso 2. |
| `p_menor_que_2` | La calibración, coherente, dio P menor que 2 en algún banco: no hay paralelismo útil. | Revisar la máquina (procesos ajenos, energía). Para medir de nuevo, renombrar (nunca borrar) el `calibracion.json` de esa campaña a `calibracion-<utc>.json`, para que el intento quede, y relanzar; se registra en la sección 13. (Nota del 02/12/2026, registros c10.21 y c10.24: desde la enmienda c10.21, P está fijo en 1 y este aborto ya no ocurre. No se mide de nuevo: las calibraciones vigentes son las de c10.20 y no hay una tercera medición. El texto anterior se conserva.) |
| `calibracion_incoherente` | Dos calibraciones seguidas del mismo lanzamiento no fueron coherentes: la línea base final difiere de la inicial en más del 5 %, faltó la corriente o la ocupación pasó del límite en alguna ronda (los motivos están en `calibracion.json`). | Dejar la máquina limpia (sección 1.3) y relanzar `piloto`, que mide de nuevo; los intentos anteriores se conservan. |
| `condiciones_contaminadas` | Una campaña de G2 tuvo batería o una suspensión en algún bloque, o más del 10 % de sus bloques marcados por carga ajena, sonda lenta o CPU baja. Se archivó como `<nombre>-contaminada-<utc>` antes de calcular ninguna decisión. Desde el 01/12/2026, las filas deterministas y las de menos de 2 s no marcan por ocupación (registro c10.4); `marcas_condiciones.json` da el recuento por motivo. | Dejar la máquina limpia y relanzar: el paso se repite con una campaña nueva. Si aborta dos veces seguidas con la máquina limpia, no relanzar sin la enmienda fechada de D-3 de la sección 1.1. |

Desde la decisión D-2 (revisión 3.5), `semilla_factible_insuficiente` ya no aborta: un brazo sembrado de la familia primaria con semilla factible en menos del 50 % de sus corridas del piloto de fidelidad, en el estrato donde es primario, es una advertencia que queda en `decisiones_g2.json` (`advertencias_g2`), en el registro y en la sección 7 de `INFORME_G2.md`. Una fidelidad entre 50 % y 90 % tampoco aborta: se analiza por intención de tratar, queda etiquetada "entrega parcial" según la evaluación y se publica además el análisis por protocolo (protocolo 6.8 y 11.1). El orquestador lo avisa en el registro.

**Control RS8.** No tiene ninguna exención (revisión 3.5): no está en la familia primaria, así que no tiene contrastes primarios, pero un evento de población en una corrida de RS8 aborta G2 como en cualquier brazo, y un bloque fallido aborta igual. En la evaluación, sus eventos los trata el análisis como los de cualquier brazo (sección 11.2.9 del protocolo).

**Eventos de SREX y activaciones de R1 y R2.** No abortan G2: se avisan en el registro (`ADVERTENCIA ...`) y se publican por estrato y brazo en `decisiones_g2.json` (`eventos_32b`) y en la sección 3.4 de `INFORME_G2.md`. En la evaluación, una corrida con un evento sigue siendo válida: sus lecturas posteriores al instante certificado no entran en el análisis principal y se tratan con cotas y sensibilidades (sección 11.2.9).

**Regla de ACS con falla cerrada.** No es un aborto, pero cambia la familia: si un estrato primario no tiene corridas válidas de ACS-def en el piloto de fidelidad, o la mediana de sus colonias a 6 s (medidas desde la revisión 3.5) es menor que 5, sus 4 contrastes de ACS pasan a secundarios, con el motivo en `contrastes_acs_a_secundarios` (`sin_datos_acs_def` o `mediana_iteraciones_menor_que_5`). Las corridas válidas con 0 colonias cuentan como 0. m queda en 12 u 8.

Código 3: lo produce la prueba de humo o `todo` cuando el humo falla, y desde la revisión 3.5 también `piloto` y `evaluacion` sin humo vigente. Con el humo, abrir `campanas_humo/INFORME_HUMO.md`: la sección "Problemas de integración" dice qué comando o campaña falló. No lanzar la corrida real hasta que el humo dé `HUMO OK`.

## 8. Qué hace la evaluación (resumen)

1. Comprueba que G2 está cumplida y que los planes siguen vigentes (I2), mide la máquina (verificación previa) y genera las configuraciones desde `decisiones_g2.json`, que guarda en `resultados/evaluacion/configs/`:
   - CVRPLIB: las 12 instancias de 4.1, réplicas 201 a 210, los 18 brazos por defecto (HGS-def y 9 HGS sembrados del nivel 20, el control RS8 incluido; `hgs+cal`, `km1-hgs+cal` y `km8-hgs+cal`; 4 de ACS; y Clarke-Wright, solo en la primera réplica), factor de DBSCAN 1,0, P de CVRPLIB.
   - Olist: los 5 estratos de 4.2 (partición de prueba; SP-100 y SP-500 con 256 instancias y los demás con 64, en total 704), 16 brazos (los 15 del nivel elegido: HGS-def, 9 HGS sembrados con el control RS8, 4 de ACS y Clarke-Wright dirigido; más el HGS-def del otro nivel como verificación), factor de DBSCAN elegido, P de Olist y la `familia_primaria` explícita.
   - (Nota del 02/12/2026, enmienda c10.25: evaluación de una noche, por calendario. CVRPLIB: las 12 instancias, las réplicas 201, 202 y 203 (36 bloques), 9 s y puntos de control a 2 y 8 s. Olist: SP-100 y SP-500 con los ids 0 a 127 (128 cada uno) y Río-100 y Río-500 con los ids 0 a 31 (32 cada uno), sin SP-200; 320 instancias, 7 s y puntos a 1 y 6 s. Los brazos no cambian. P = 1 en los dos bancos (c10.21). No hay lecturas a 20 s. Una configuración con un punto de control mayor que su presupuesto detiene la evaluación con un error, antes de preparar nada. Lo que se pierde está en c10.25, punto 7. El texto de arriba se conserva.)
2. Prepara ambas campañas y escribe `CONGELADO_G3.json` (congelado G3, con los documentos del protocolo y el estado de git). No congela si el código difiere del de G2, si falta la campaña congelada o su ZIP o si faltan las cifras de EARLI. Este paso no se repite una vez escrito su marcador: cualquier cambio de documentos, datos o configuración tiene que estar hecho y confirmado en git antes.
3. Ejecuta CVRPLIB y después Olist (Olist corre aunque CVRPLIB falle, y CVRPLIB se reintenta una vez al final), repite los bloques afectados por la máquina, verifica ambas, corre `analizar_v3.py` contra la campaña congelada `%USERPROFILE%/CVRP-acotado-20261119` con las marcas de condiciones y las cifras de EARLI, copia los resultados, exporta los ZIP con su SHA-256, copia la historia operativa y escribe `FIN.json` con los SHA-256 del análisis copiado.

**Sensibilidad por ocupación (protocolo, c10.23, punto 7, y c10.25, punto 11; nota del 02/12/2026).** El orquestador no la corre. Se corre a mano, después de `FIN.json`, desde `codigo/`:

```
"%VENV%/Scripts/python.exe" -B -X utf8 sensibilidad_ocupacion_v3.py --campanas ../campanas/evaluacion/olist --salida ../resultados/evaluacion/sensibilidad_ocupacion
```

- Repite los contrastes de la familia primaria, a 6 s, sin las instancias de SP-100 y de SP-500 con ocupación de 0,998 o más. Es descriptiva: no cambia ninguna etiqueta.
- Escribe `contrastes_primarios_sin_ocupacion_alta.csv`, `ocupacion_instancias.csv` y `SENSIBILIDAD_OCUPACION.md`. No escribe dentro de una campaña ni en la carpeta del análisis, que el paso 6 vacía.
- Si el análisis se corrió con `--datos-olist` o con `--umbral-faltantes`, se le pasan las mismas opciones.
- El programa se confirma en git antes de leer los resultados de la evaluación: entra en el commit de c10.25. No está en ningún alcance de hash ni en la huella del humo.
- No se ha ejecutado sobre ninguna campaña real: está probado con campañas sintéticas (una con el plan en la forma del de la evaluación: brazos del nivel calibrado, brazo de verificación y `familia_primaria`) y con datos de instancia de validación.
- Ensayo previo (c10.25, punto 11): antes de lanzar `evaluacion` se corre una vez sobre la evaluación del humo, cambiando en el comando `../campanas/evaluacion/olist` por `../campanas_humo/evaluacion/olist` y con una `--salida` fuera del repositorio. Sus salidas no tienen valor científico. Si falla, se corrige y se confirma en git antes de leer ningún resultado de la evaluación.
- Sobre la evaluación se corre una sola vez y se publica esa salida. Si falla con la campaña real, la corrección no toca el umbral, la definición de ocupación ni la regla sin Holm, se registra en la sección 13 del protocolo y se publican las dos versiones (c10.13).
- Al documentar, un cambio de etiqueta se atribuye a las instancias excluidas solo si `etiqueta_sensibilidad` difiere de `etiqueta_todas_sin_holm`. El conteo de la línea de resumen que imprime el programa mezcla el efecto de quitar Holm con el de quitar instancias y no se cita como efecto de la ocupación.

## 9. Pruebas

Desde `codigo/`, sin correr ninguna campaña real, la suite completa de la v3 (9 módulos y 685 pruebas desde la enmienda c10.23 del 02/12/2026, 681 desde la c10.21, 677 desde las correcciones del 01/12/2026, 667 en la revisión 3.5; 7 módulos y 382 pruebas desde el registro c9 de la revisión 3.4):

```
"%VENV%/Scripts/python.exe" -B -X utf8 -m unittest test_orquestar_v3 test_campana_v3 test_analizar_v3 test_analizar_piloto_g2 test_v3_nucleo test_v3_acs test_verificar_reutilizacion test_condiciones_v3 test_calcular_sigma_g2 -v
```

(Nota del 02/12/2026, enmienda c10.25.) La suite tiene un módulo más, `test_sensibilidad_ocupacion_v3` (32 pruebas: 27 del programa y 5 con el plan en la forma del de la evaluación), y `test_orquestar_v3` tiene 6 pruebas más. Son 10 módulos. Total de la suite completa: 723 pruebas. En la corrida del 02/12/2026 pasaron las 723 (`OK`, 369 s), sin fallas, errores ni omitidas, incluidas las tres de reloj de `TiemposDeSemillas` (protocolo, c10.24, punto 6). El comando es:

```
"%VENV%/Scripts/python.exe" -B -X utf8 -m unittest test_orquestar_v3 test_campana_v3 test_analizar_v3 test_analizar_piloto_g2 test_v3_nucleo test_v3_acs test_verificar_reutilizacion test_condiciones_v3 test_calcular_sigma_g2 test_sensibilidad_ocupacion_v3 -v
```

Tarda unos 6 minutos. `-X utf8` hace falta si la salida va a un archivo. Las pruebas del orquestador usan un git falso y no miden la máquina; solo la de `estado_git` llama al git real, sobre una carpeta temporal, y `LecturasReales` comprueba que las lecturas reales de Windows no lanzan.

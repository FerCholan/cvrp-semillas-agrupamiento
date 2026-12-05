# Edición de publicación

Este repositorio es una edición de publicación del experimento. Se construyó el 4 de diciembre de 2026 a partir del registro completo del trabajo, en su commit `a97e03c`.

El registro completo, con su historial de versiones, las salidas crudas de las corridas, las evidencias internas de verificación y los registros de operación, se conserva en un repositorio privado. Está a disposición del asesor, del jurado y de quien necesite revisar el trabajo: basta pedirlo al autor.

## Qué se publica sin cambios

- **Todo `codigo/`** (402 archivos): el código del experimento, sus pruebas, las instancias de CVRPLIB y las copias de código de terceros. Es idéntico byte a byte al del registro. `resultados/evaluacion/CONGELADO_G3.json` guarda el SHA-256 de 113 archivos de código y del script de análisis tal como estaban al congelar la evaluación, y todos coinciden con los archivos publicados aquí.
- **Las plantillas de configuración** de `piloto_g2/` (9 archivos `.json`), que el código lee.
- **Los resultados** de `resultados/g2/` y `resultados/evaluacion/` que no figuran en la tabla de abajo, entre ellos todo el análisis de la evaluación (`resultados/evaluacion/analisis/`) salvo `procedencia_analisis.json`.
- `verificacion/earli_lectura/`, con el script y las figuras con que se leyeron las cifras de referencia de EARLI.

## Qué se redactó

En 11 archivos se hicieron estas sustituciones, y ninguna otra:

1. **Rutas del equipo.** La carpeta del usuario se reemplazó por `%USERPROFILE%` y la del entorno de Python por `%VENV%`. Una ruta ajena al experimento se reemplazó por "fuera del repositorio".
2. **Nombres de aplicaciones.** Los nombres de algunas aplicaciones de escritorio que estaban abiertas en el equipo se reemplazaron por `<aplicación>` o por una descripción general.
3. **Herramientas de apoyo y quién ejecutó cada paso.** Se quitaron los nombres de las herramientas de apoyo usadas en la programación, la revisión y la operación, y la identidad de quien ejecutó algunos pasos operativos. Los hechos de cada paso se conservan: qué se hizo, cuándo, y qué ordenó, aprobó o confirmó el autor.

No se cambió ninguna cifra, regla, hipótesis, margen, decisión, fecha ni hash. Las frases reescritas están en la sección 13 del protocolo (Desviaciones), en las listas de preparación de la guía de ejecución y en el campo `transcrito_por` de `verificacion/earli_referencia.json`.

| Archivo | SHA-256 en el registro | SHA-256 publicado | Sustituciones |
|---|---|---|---|
| `IMPLEMENTACION_V3.md` | `57e27b915b3f5607da4e3c16486d004e36583a8a58e0a4d4b05e91b209bc398b` | `427f48970a06e0a7b97e4426801516cffa28d3cabc77517c9cb5b196d09ff63b` | 1 ruta del entorno de Python, 4 rutas del equipo |
| `LEEME_EJECUCION.md` | `41522c6aec4fa4dded9967cf603eec1ad4d42024391484181a5082bfcebe3f6f` | `d276095020e954847396ae9768c4e07bf43e16a6ea1ab69b86438af8d7ea90fc` | 4 frases, 5 rutas del entorno de Python, 12 rutas del equipo |
| `PROTOCOLO_V3.md` | `1678c0055c11a510a4df80c50594dc25903199ff51adb1ba2e5bed54c278495b` | `e63937ef31a726e26aee15f42b902748b61499a6e6cf337eaaed658554efc19e` | 13 frases, 10 rutas del equipo |
| `piloto_g2/LEEME.md` | `d92c772a547c2df63d942409492f082d3f0a886e5c5aedb11cf1967a424dfdd8` | `2c362eb55ea238f9235b9e7c277ba72ddf04968f9b56a67bae4f650882f8ff98` | 1 ruta del equipo |
| `resultados/evaluacion/CONGELADO_G3.json` | `f00828043e2f7fbff7eb1103c6bb3a17adbb7afe231cef8428278557dd003ef8` | `d84d29af8e059ff49ea603c0dbfcf89475527591b26fa7fc1237a715b693c06b` | 3 rutas del equipo, 2 nombres de aplicación |
| `resultados/evaluacion/analisis/procedencia_analisis.json` | `2d314b712ad78e4679eb419799bcc5df9e85c3e82ce672ca066d9fa9048518d3` | `73ec7027226752ef7c3abbb72ea6d25edca5d1c940bea237f02f9bfced4ebe06` | 526 rutas del equipo |
| `resultados/evaluacion/configs/olist.json` | `e3ac2cb9b1b2ba205f2ccdd3d21bcc177f3dace83b5e1dcb0b6273dd0334b56c` | `bfa169e36178a219cce1c0aa97d79452f4f97ac310ef9281b7a42d5aed5fd2aa` | 4 rutas del equipo |
| `resultados/evaluacion/sensibilidad_ocupacion/SENSIBILIDAD_OCUPACION.md` | `362457c220a421dc3f5212759fd15e3df03ca600646ae91e49b21d5ea78f089f` | `9185daa9b9448733ad1d1106e6e1a9ca8299136c0ca82e6df16c07511effb7e1` | 4 rutas del equipo |
| `resultados/g2/INICIO_G2.json` | `493f4eff425145dc1e2b1540f91d945c7f5d80a1e550b308fe04042487999fe6` | `0227a064cd73a06d09daba37a382974834a89f339bf4509e5b887630c45fd4fb` | 4 rutas del equipo, 3 nombres de aplicación |
| `resultados/g2/decisiones_g2.json` | `5d66aa036f911cdfdd45d226443732ce8acbf2e4a4c94a023cbc0f40807e6b35` | `0b342d4e59c145a6cd407136ac465af9d4e0d5668ad23a951c4f015329f5e1e4` | 2 rutas del equipo |
| `verificacion/earli_referencia.json` | `ca93788e37f6b985bb0e896cd16835a75ba12f395f4eb62574e45f94bff8be52` | `b3e5b9720b5f7b413153625441d6e069d38cb686a1665197200cd981544b770a` | 1 frase |

## Qué no se incluye

- **Registros de operación del equipo**: `resultados/evaluacion/operacion/` (9 archivos), `resultados/evaluacion/eventos_windows/` (7) y `resultados/g2/verificaciones_previas/` (4). Son listas de procesos, sesiones del controlador y eventos de Windows de la máquina donde corrió el experimento.
- **Evidencias internas de verificación y auditoría**: 458 de los 465 archivos de `verificacion/`. Son revisiones del código y del protocolo, prototipos, mediciones y diagnósticos previos a la evaluación.
- **El historial de versiones.** Esta edición tiene un solo commit; el registro completo tiene 60.
- **Lo que el registro tampoco versiona**: las salidas crudas de las corridas (`campanas/`) y los datos de Olist (`externos/` y `datos_v3/`). Ver la sección Datos del [README](README.md).

## Cómo leer las referencias

- Los commits y los SHA-256 que citan los documentos corresponden al registro completo. Para los archivos de la tabla, el hash que citan otros documentos es el de la columna "SHA-256 en el registro".
- Los documentos citan rutas de `verificacion/` y de otras carpetas que no están en esta edición. Pertenecen al registro completo.
- El código conserva como valores por defecto las rutas del equipo original (`RAIZ_DEFECTO` y `CONGELADA_DEFECTO` en `codigo/orquestar_v3.py`), porque se publica sin tocar. La opción `--raiz` indica otra carpeta.

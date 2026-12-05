# Semillas de agrupamiento para metaheurísticas de CVRP

Experimento controlado de la tesis de Fernando Javier Cholán Jiménez (Universidad Nacional del Santa, Perú).

**Autor.** Fernando Javier Cholán Jiménez es el autor del código, del protocolo y del análisis de este repositorio.

**Pregunta.** ¿Sembrar un algoritmo genético híbrido (HGS, en PyVRP 0.5.0) y un sistema de colonia de hormigas (ACS) con soluciones iniciales construidas por agrupamiento espacial (K-Means y DBSCAN) mejora la calidad de las rutas del problema de rutas de vehículos con capacidad (CVRP), frente a la inicialización por defecto y frente a controles sin estructura espacial?

**Diseño.** Comparación pareada por instancia, con el tiempo de preparar la semilla descontado del presupuesto. Los controles son centros elegidos al azar con el mismo constructor, soluciones aleatorias mejoradas, vecino más cercano y ahorros de Clarke y Wright. Las hipótesis, los márgenes de equivalencia y las reglas de decisión están en el protocolo, junto con el registro fechado de sus revisiones, enmiendas y desviaciones.

**Resultado.** La evaluación corrió el 3 de diciembre de 2026: 356 bloques y 5.744 corridas válidas sobre 320 instancias del banco Olist y 12 de CVRPLIB. Los 12 contrastes de la familia primaria (brecha a 6 segundos, margen de 0,5 puntos porcentuales) quedaron "sin efecto práctico", de modo que la hipótesis principal no se confirma. Los análisis secundarios son descriptivos. El informe completo está en [resultados/evaluacion/analisis/INFORME_V3.md](resultados/evaluacion/analisis/INFORME_V3.md).

## Sobre esta edición

Este repositorio es la **edición de publicación** del experimento. El registro completo, con su historial de versiones, las salidas crudas y los registros de operación, se conserva en un repositorio privado y está a disposición de quien necesite revisar el trabajo.

- El código de `codigo/` es idéntico byte a byte al del registro completo.
- Los documentos y algunos archivos de resultados se publican con redacciones: las rutas del equipo se reemplazaron por marcadores y se quitaron los nombres de aplicaciones y de herramientas de apoyo.
- No se incluyen los registros de operación del equipo ni las evidencias internas de verificación.
- Los commits y los hashes que citan los documentos corresponden al registro completo.

El detalle, con la lista de archivos redactados y sus SHA-256, está en [EDICION_PUBLICA.md](EDICION_PUBLICA.md).

## Contenido

| Ruta | Qué contiene |
|---|---|
| [PROTOCOLO_V3.md](PROTOCOLO_V3.md) | Protocolo del experimento y registro de revisiones, enmiendas y desviaciones. |
| [IMPLEMENTACION_V3.md](IMPLEMENTACION_V3.md) | Descripción de la implementación. |
| [LEEME_EJECUCION.md](LEEME_EJECUCION.md) | Guía operativa: prueba de humo, piloto G2, congelado G3 y evaluación. |
| [EDICION_PUBLICA.md](EDICION_PUBLICA.md) | Qué es esta edición, qué se redactó y qué no se incluye. |
| `codigo/` | Código del experimento y sus pruebas. |
| `codigo/adaptaciones/acs/` | Adaptación en Java del sistema de colonia de hormigas. |
| `codigo/fuentes/` | Copias de código de terceros (PyVRP, VeRyPy y el ACS original), con sus licencias. |
| `codigo/datos/` | Instancias de CVRPLIB utilizadas, con su procedencia (`procedencia.json`). |
| `piloto_g2/` | Descripción del piloto G2 y sus configuraciones. |
| `resultados/g2/` | Salidas del piloto G2: informe, decisiones, calibraciones y marcas de condiciones. |
| `resultados/evaluacion/` | Salidas de la evaluación: congelado de G3, análisis y sensibilidad por ocupación. |
| `verificacion/` | Cifras de referencia de EARLI y el script con que se leyeron. |

## Requisitos

- Python 3.10 con las dependencias de `codigo/requirements.txt` (entre ellas `pyvrp==0.5.0`).
- JDK 21 o posterior para ACS (ver [codigo/adaptaciones/acs/README.md](codigo/adaptaciones/acs/README.md)).

La ejecución completa se describe en [LEEME_EJECUCION.md](LEEME_EJECUCION.md). El código toma por defecto la carpeta del equipo donde se corrió el experimento; la opción `--raiz` de `codigo/orquestar_v3.py` indica otra.

## Datos

- **Olist.** Las instancias provienen del banco publicado con EARLI (Greenberg et al., 2025, [arXiv:2504.06126](https://doi.org/10.48550/arXiv.2504.06126)). No se incluyen en este repositorio: se documentan por su hash. Los datos derivados del conjunto de Olist tienen licencia CC BY-NC-SA 4.0 y las duraciones de manejo calculadas con OSRM, licencia BSD de 2 cláusulas. Los resultados de este repositorio que derivan de ese banco deben usarse respetando esas licencias.
- **CVRPLIB.** Las 12 instancias de la serie X (Uchoa et al., 2017) y una instancia pequeña de piloto (A-n32-k5) están en `codigo/datos/`, con su origen y su SHA-256.

## Licencias

- El código propio se distribuye bajo la licencia GNU GPL versión 3 ([LICENSE](LICENSE)). La adaptación de ACS deriva de [afurculita/VehicleRoutingProblem](https://github.com/afurculita/VehicleRoutingProblem), que usa esa misma licencia.
- El código de terceros de `codigo/fuentes/` conserva su propia licencia: PyVRP (MIT), VeRyPy (MIT) y el ACS original (GPL versión 3).

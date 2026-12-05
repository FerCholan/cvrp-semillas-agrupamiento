# Lectura de las cifras de EARLI para G4 (D-4)

Evidencia de la transcripción de `verificacion/earli_referencia.json` (registro c10.19 del protocolo, 01/12/2026).

## Fuente

- Greenberg et al., *Accelerating Vehicle Routing via AI-Initialized Genetic Algorithms*, arXiv 2504.06126, versión 2 (revisada el 20/09/2025).
- PDF: `https://arxiv.org/pdf/2504.06126v2`, 31 páginas, fecha de creación 18/09/2025, SHA-256 `753694f3d25a9342121a3a3be14a9b842a6c2b1a8aa663c97fc355ccfeb3268c`. No se archiva el PDF (licencia del artículo); sí las dos figuras que se leen, extraídas tal cual del PDF.
- El artículo no publica tablas con las brechas de HGS ni del vecino más cercano: solo curvas. Se leen las del Extended Data, fila HGS, panel de São Paulo:
  - `extended_data_p26_500_clientes.png`: "Average cost gaps for 500 customers" (p. 26).
  - `extended_data_p27_100_clientes.png`: "Average cost gaps for 100 customers" (p. 27).
- Definiciones del artículo: la brecha es costo / mejor conocido menos 1, con el mejor conocido igual al menor costo entre todos los solvers, inicializaciones y presupuestos (p. 18); las medias usan solo las instancias factibles para todos los métodos de la figura (p. 19). La flota es el mínimo de vehículos que permite una solución conocida ("Vehicle constraint", p. 18), la misma regla que la sección 4.2 del protocolo.

## Método

`digitalizar_earli.py` extrae las imágenes incrustadas del PDF, calibra los ejes con las marcas detectadas en píxeles (eje x logarítmico: unos 32,6 px por duplicación en 500 clientes y unos 81 px por década en 100 clientes; eje y lineal desde el marco superior, que es 0) y lee, en 1, 6 y 20 s, la fila mediana de los píxeles de cada curva en tres columnas alrededor del presupuesto. Separa las curvas por color: "default" (gris, con TNT en cian y QBL en rosa superpuestas), "Nearest" (naranja) y EARLI (verde). En 100 clientes, EARLI va dibujado encima y tapa las demás curvas; la lectura de respaldo `mezcla_sin_earli` toma los trazos que no son el núcleo verde de EARLI ni la banda sombreada. `lectura_earli.json` guarda cada lectura, sus píxeles y la calibración.

Comando, con el PDF descargado de la dirección de arriba:

```
python -I digitalizar_earli.py <arXiv 2504.06126v2.pdf> <carpeta de salida>
```

Necesita PyMuPDF (`fitz`) y NumPy. Se corrió con el Python del sistema (3.10) el 01/12/2026.

## Resultado

| Estrato | t (s) | Brecha de HGS por defecto (%) | Vecino más cercano menos HGS por defecto (pp) |
|---|---|---|---|
| SP-500 | 1 | 18,40 | -3,62 |
| SP-500 | 6 | 14,28 | -0,69 |
| SP-500 | 20 | 5,40 | no se distingue |
| SP-100 | 1 | 0,71 | no se distingue |
| SP-100 | 6 | 0,15 | no se distingue |
| SP-100 | 20 | 0,0 (lectura visual: la curva coincide con el eje) | no se distingue |

- **Validación.** Con SP-500 a 6 s (HGS por defecto 14,28 %, EARLI 5,59 %), la mejora relativa de costo es (0,1428 - 0,0559) / 1,1428 = 7,6 %. El texto (p. 5) dice: "Compared to HGS alone with time budget of 6s, EARLI improves solution quality by 7.7% on real data". La calibración coincide dentro de 0,1 puntos.
- **Incertidumbre.** En 500 clientes un píxel son 0,125 pp y las curvas default, TNT y QBL se separan hasta unos 0,5 pp; en 100 clientes un píxel son 0,056 pp y todas las curvas quedan a menos de 0,2 pp. G4 compara las curvas por su forma y sin tolerancia numérica (registro c10.11), así que esta precisión alcanza.
- **Vacíos.** Donde la curva Nearest no se distingue de la de HGS por defecto, el efecto queda vacío: transcribir 0 diría "dirección nula", que el artículo no afirma. El análisis informa esas celdas como sin cifra de EARLI. En SP-500, la dirección a 1 y 6 s es negativa (el vecino más cercano mejora), coherente con la "moderate acceleration" que el artículo describe (p. 10).

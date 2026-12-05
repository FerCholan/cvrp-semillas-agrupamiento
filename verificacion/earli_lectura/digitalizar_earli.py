"""Lectura reproducible de las curvas de HGS de EARLI (Greenberg et al., 2025, arXiv 2504.06126v2).

Las cifras de EARLI para G4 (registro c10.11, decisión D-4) solo están publicadas como curvas: Extended Data,
"Average cost gaps for 500 customers" (p. 26) y "Average cost gaps for 100 customers" (p. 27), fila HGS,
panel "Sao Paulo". Este script extrae las imágenes incrustadas del PDF, calibra los ejes con las marcas
detectadas en píxeles y lee, en cada presupuesto, la fila mediana de los píxeles de cada curva:
"default" (gris, superpuesta con TNT cian y QBL rosa, que el artículo dibuja casi idénticas) y "Nearest"
(naranja). La banda sombreada (intervalo del 95 %) se excluye por color (es más clara).

Uso: python -I digitalizar_earli.py <pdf de arXiv 2504.06126v2> <carpeta de salida>
Salida: lectura_earli.json con cada lectura, sus píxeles y la calibración.
"""
import json
import math
import sys

import fitz
import numpy as np

PDF, SALIDA = sys.argv[1], sys.argv[2]

# Panel, marcas del eje x (valor en segundos -> columna en píxeles) y del eje y (valor en % -> fila).
# Columnas de las marcas x detectadas como trazos oscuros bajo el último marco de la columna izquierda;
# filas del eje y: 0 en el marco superior del panel HGS y la otra etiqueta leída en la imagen ampliada.
PANELES = {
    "sp-500": {"pagina": 26, "imagen": 0, "x": (95, 392), "y": (208, 384),
               "marcas_x": {1: 121, 2: 153.5, 4: 186, 8: 219, 15: 248, 30: 281, 60: 313.5},
               "marcas_y": {0: 208.3, 20: 368.3}},
    "sp-100": {"pagina": 27, "imagen": 0, "x": (79, 356), "y": (191, 352),
               "marcas_x": {0.3: 195, 1: 238, 3: 276, 10: 319, 20: 343},
               "marcas_y": {0: 191.3, 8: 335.0}},
}
PRESUPUESTOS = (1, 6, 20)


def imagen(doc, pagina, k):
    xref = doc[pagina - 1].get_images(full=True)[k][0]
    pix = fitz.Pixmap(doc, xref)
    if pix.n - pix.alpha > 3:
        pix = fitz.Pixmap(fitz.csRGB, pix)
    return np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)[:, :, :3].astype(int)


def columna(marcas, t):
    """Interpolación lineal en log(t) entre las dos marcas que rodean t (los dos ejes son logarítmicos)."""
    ks = sorted(marcas)
    for a, b in zip(ks, ks[1:]):
        if a <= t <= b:
            f = (math.log(t) - math.log(a)) / (math.log(b) - math.log(a))
            return marcas[a] + f * (marcas[b] - marcas[a])
    raise ValueError(f"{t} s fuera de las marcas {ks}")


def brecha(marcas_y, fila):
    (v0, f0), (v1, f1) = sorted(marcas_y.items())
    return v0 + (fila - f0) * (v1 - v0) / (f1 - f0)


def clases(px):
    r, g, b = px[..., 0], px[..., 1], px[..., 2]
    naranja = (r > 190) & (g > 120) & (g < 200) & (b < 90)
    rosa = (r > 200) & (g < 170) & (b > 140)
    cian = (r < 120) & (g > 140) & (b > 190)
    gris = (abs(r - g) < 18) & (abs(g - b) < 18) & (r > 80) & (r < 175)
    # Respaldo para paneles donde EARLI (verde, dibujado encima) tapa las demás curvas (SP-100): todo trazo
    # no blanco que no sea banda clara (mínimo de canales > 150) ni núcleo verde de EARLI (G - R > 25 y B < 60).
    minimo = px.min(axis=-1)
    mezcla = (minimo <= 150) & ~((g - r > 25) & (b < 60))
    earli = (g - r > 25) & (b < 60) & (minimo <= 150)
    return {"nearest": naranja, "default_grupo": rosa | cian | gris, "rosa": rosa, "cian": cian, "gris": gris,
            "mezcla_sin_earli": mezcla, "earli": earli}


doc = fitz.open(PDF)
resultado = {"fuente": "arXiv 2504.06126v2 (PDF fechado el 18/09/2025, revisión del 20/09/2025)",
             "metodo": __doc__.strip(), "lecturas": {}}
for estrato, p in PANELES.items():
    a = imagen(doc, p["pagina"], p["imagen"])
    y0, y1 = p["y"]
    filas = {}
    for t in PRESUPUESTOS:
        x = columna(p["marcas_x"], t)
        cols = [int(round(x)) + d for d in (-1, 0, 1)]
        tira = a[y0 + 2:y1 - 2, cols, :]
        c = clases(tira)
        lectura = {"columna_px": round(x, 1),
                   "pixeles_no_blancos": [[int(y0 + 2 + i), [int(v) for v in tira[i, 1]]]
                                          for i in range(tira.shape[0]) if tira[i, 1].min() < 235]}
        for nombre, m in c.items():
            ys = np.nonzero(m.any(axis=1))[0]
            if len(ys):
                f = float(np.median(ys)) + y0 + 2
                lectura[nombre] = {"fila_px": round(f, 1), "brecha_pct": round(brecha(p["marcas_y"], f), 2),
                                   "n_px": int(m.sum())}
        filas[str(t)] = lectura
    resultado["lecturas"][estrato] = {"pagina_pdf": p["pagina"], "panel": "HGS, Sao Paulo", "calibracion": p,
                                      "presupuestos": filas}

# Validación de la calibración contra el texto (p. 5): "Compared to HGS alone with time budget of 6s, EARLI
# improves solution quality by 7.7% on real data". Con brechas g = costo / mejor - 1, la mejora relativa de costo
# es (g_hgs - g_earli) / (1 + g_hgs).
l6 = resultado["lecturas"]["sp-500"]["presupuestos"]["6"]
g_h, g_e = l6["default_grupo"]["brecha_pct"] / 100, l6["earli"]["brecha_pct"] / 100
resultado["validacion_7_7"] = {"brecha_hgs_6s": g_h, "brecha_earli_6s": g_e,
                               "mejora_relativa_costo_pct": round(100 * (g_h - g_e) / (1 + g_h), 2),
                               "texto": "7.7% (p. 5, seccion 2.1)"}
print("validación 7,7 %:", resultado["validacion_7_7"])
with open(f"{SALIDA}/lectura_earli.json", "w", encoding="utf-8", newline="\n") as fh:
    json.dump(resultado, fh, ensure_ascii=False, indent=1)
for estrato, d in resultado["lecturas"].items():
    for t, l in d["presupuestos"].items():
        dg, nn = l.get("default_grupo", {}).get("brecha_pct"), l.get("nearest", {}).get("brecha_pct")
        print(f"{estrato} {t:>2} s  default={dg}  nearest={nn}  "
              f"efecto={None if dg is None or nn is None else round(nn - dg, 2)}  "
              f"(gris={l.get('gris', {}).get('brecha_pct')}, rosa={l.get('rosa', {}).get('brecha_pct')}, "
              f"cian={l.get('cian', {}).get('brecha_pct')}, mezcla_sin_earli={l.get('mezcla_sin_earli', {}).get('brecha_pct')})")

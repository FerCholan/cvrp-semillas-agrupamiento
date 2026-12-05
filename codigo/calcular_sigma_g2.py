"""σ de las diferencias a 6 s del piloto de fidelidad de Olist de G2 (protocolo, registro c6; auditoría previa a G2, I11).

Receta exacta del registro c6, con la nota de la revisión 3.5 (lecturas de 6 s certificadas, sección 11.2.9):

- datos: el piloto de fidelidad de Olist de G2 (validación de SP-100 y de SP-500, todos los brazos del nivel elegido,
  20 s), con todas sus corridas;
- referencia por instancia: el menor costo factible a 20 s entre todas las corridas del piloto en esa instancia, con la
  matriz de evaluación (`analizar_piloto_g2.costo_en` y `analizar_piloto_g2.referencias`);
- brecha a 6 s: 100 × (costo del incumbente a 6 s / referencia − 1);
- d: la brecha de HGS-KM8 menos la del control (HGS-def y HGS-RC8 del nivel elegido), en cada estrato primario, en las
  instancias donde los dos son factibles a 6 s. Los pares con alguno infactible a 6 s se excluyen y se cuentan; los que
  tienen alguna lectura de 6 s sin certificar (t_cert < 6 s) también, con su propia cuenta;
- σ: desviación estándar muestral de d (con n − 1), con su n; con menos de 2 pares, `no_estimable`.

Además, HGS-DB8 frente a los mismos controles, como dato descriptivo. Por la decisión D-1 del autor (24/11/2026), σ es
solo un dato descriptivo y no dispara nada (la salida no trae umbral ni decisión). Con la enmienda c10.25 (02/12/2026),
SP-100 y SP-500 tienen 128 instancias de prueba cada uno, fijadas por calendario y no por σ (con D-1 eran 256). El
orquestador lo corre en el paso 5 de G2, escribe `campanas/g2/sigma_g2.json` y su sección de `INFORME_G2.md`, y la
custodia lo copia a `resultados/g2/`.

Uso: python calcular_sigma_g2.py --campana campanas/g2/fidelidad_olist --nivel calibrada --salida campanas/g2/sigma_g2.json
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from hashlib import sha256
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import analizar_piloto_g2 as ag  # noqa: E402

PUNTO_S = 6.0
REFERENCIA_S = 20.0
ESTRATOS = ("sp-100", "sp-500")
SUFIJO_NIVEL = {"20": "", "calibrada": "+cal"}
RECETA = "registro c6 del protocolo (nota de la revisión 3.5: con las lecturas de 6 s certificadas, sección 11.2.9)"
# Enmienda c10.25 (02/12/2026): la evaluación corre 128 instancias de prueba de SP-100 y de SP-500. Texto original:
# "D-1 (decisión del autor del 24/11/2026): SP-100 y SP-500 ya tienen 256 instancias de prueba, así que σ es solo un
# dato descriptivo y no dispara ninguna ampliación ni decisión".
MOTIVO_DESCRIPTIVO = ("D-1 (decisión del autor del 24/11/2026) y enmienda c10.25 (02/12/2026): SP-100 y SP-500 tienen "
                      "128 instancias de prueba cada uno (256 con D-1), fijadas por calendario y no por σ, así que σ "
                      "es solo un dato descriptivo y no dispara ninguna ampliación ni decisión")
COLUMNAS = ("estrato", "tratamiento", "control", "papel", "estado", "n", "sigma_pp", "media_pp",
            "pares_excluidos_infactibles", "pares_excluidos_32b", "pares_sin_fila")


def brazos(nivel):
    """Brazos del nivel de penalización: los dos controles, el tratamiento de la receta (KM8) y el descriptivo (DB8)."""
    if nivel not in SUFIJO_NIVEL:
        raise ValueError(f"nivel de penalización desconocido: {nivel!r} (se espera '20' o 'calibrada')")
    sufijo = SUFIJO_NIVEL[nivel]
    return {"controles": ["hgs" + sufijo, "rc8-hgs" + sufijo], "receta": "km8-hgs" + sufijo,
            "descriptivo": "db8-hgs" + sufijo}


def _brecha(fila, referencia):
    costo = ag.costo_en(fila, PUNTO_S)
    return None if costo is None or not referencia else 100.0 * (costo / referencia - 1.0)


def _contraste(por_instancia, refs, est, tratamiento, control, papel):
    d, infactibles, sin_certificar, sin_fila = [], 0, 0, 0
    for clave in sorted((k for k in por_instancia if ag.estrato(k[0]) == est), key=ag._orden):
        filas = por_instancia[clave]
        trat, ctrl = filas.get(tratamiento), filas.get(control)
        if trat is None or ctrl is None:
            sin_fila += 1
            continue
        if not (ag.certificada_en(trat, PUNTO_S) and ag.certificada_en(ctrl, PUNTO_S)):
            sin_certificar += 1
            continue
        referencia = refs.get(clave[0])
        brecha_trat, brecha_ctrl = _brecha(trat, referencia), _brecha(ctrl, referencia)
        if brecha_trat is None or brecha_ctrl is None:
            infactibles += 1
            continue
        d.append({"instancia": clave[0], "replica": clave[1], "d_pp": brecha_trat - brecha_ctrl})
    valores = [x["d_pp"] for x in d]
    estimable = len(valores) >= 2
    return {"estrato": est, "tratamiento": tratamiento, "control": control, "papel": papel,
            "estado": "estimado" if estimable else "no_estimable", "n": len(valores),
            "sigma_pp": float(np.std(valores, ddof=1)) if estimable else None,
            "media_pp": float(np.mean(valores)) if valores else None,
            "pares_excluidos_infactibles": infactibles, "pares_excluidos_32b": sin_certificar,
            "pares_sin_fila": sin_fila, "d": d}


def calcular(campana, nivel, etiqueta=None):
    """σ del registro c6 a partir de una campaña cargada con `analizar_piloto_g2.cargar_campana` (o un diccionario con
    "raiz" y "filas"). `etiqueta` es el nombre con que se registra la campaña (por defecto, su raíz)."""
    nombres = brazos(nivel)
    filas = [f for f in campana["filas"] if ag._es_olist(f["instancia"]) and ag.estrato(f["instancia"]) in ESTRATOS]
    refs = ag.referencias(filas, REFERENCIA_S)
    por_instancia = defaultdict(dict)
    for f in filas:
        por_instancia[(f["instancia"], ag._replica(f))][f["metodo"]] = f
    contrastes = [_contraste(por_instancia, refs, est, tratamiento, control, papel)
                  for est in ESTRATOS
                  for tratamiento, papel in ((nombres["receta"], "receta_c6"), (nombres["descriptivo"], "descriptivo_db8"))
                  for control in nombres["controles"]]
    receta = [c for c in contrastes if c["papel"] == "receta_c6"]
    sigmas = [c["sigma_pp"] for c in receta if c["sigma_pp"] is not None]
    plan = Path(campana["raiz"]) / "PLAN_V3.json"
    return {"estado": "calculado", "receta": RECETA, "descriptivo": True, "motivo": MOTIVO_DESCRIPTIVO,
            "campana": etiqueta or str(campana["raiz"]),
            "plan_sha256": sha256(plan.read_bytes()).hexdigest() if plan.is_file() else None,
            "nivel": nivel, "brazos": nombres, "punto_s": PUNTO_S, "referencia_s": REFERENCIA_S,
            "estratos": list(ESTRATOS), "referencias": {i: refs[i] for i in sorted(refs)}, "contrastes": contrastes,
            "mayor_sigma_pp": max(sigmas) if sigmas else None,
            "algun_no_estimable": any(c["estado"] == "no_estimable" for c in receta)}


def informe(res):
    """Líneas de la sección 9 de INFORME_G2.md."""
    L = ["## 9. σ de las diferencias a 6 s (registro c6, descriptivo por D-1)", ""]
    if res.get("estado") != "calculado":
        return L + [f"σ no se pudo calcular ({res.get('error')}). Es un dato descriptivo (D-1): no detiene G2 y se puede "
                    "volver a calcular con `calcular_sigma_g2.py` sobre la misma campaña.", ""]
    L += [f"Receta: {res['receta']}. Nivel de penalización: {res['nivel']}. Referencia por instancia: el menor costo "
          f"factible a {res['referencia_s']:g} s de todas las corridas del piloto; brecha a {res['punto_s']:g} s; d es "
          f"la brecha del tratamiento menos la del control en los pares factibles a {res['punto_s']:g} s con lecturas "
          "certificadas; σ es la desviación estándar muestral de d (con n − 1) y con menos de 2 pares no es estimable.",
          f"Es descriptivo: {res['motivo']}. HGS-DB8 (papel descriptivo_db8) se agrega como dato descriptivo.", "",
          ag._tabla(res["contrastes"], list(COLUMNAS)), ""]
    if res.get("mayor_sigma_pp") is not None:
        L += [f"Mayor σ de la receta (HGS-KM8): {res['mayor_sigma_pp']:.3f} pp"
              + ("; algún contraste de la receta no es estimable." if res.get("algun_no_estimable") else "."), ""]
    return L


def escribir(ruta, res):
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(res, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--campana", required=True, type=Path, help="carpeta del piloto de fidelidad de Olist de G2")
    p.add_argument("--nivel", required=True, choices=sorted(SUFIJO_NIVEL), help="nivel de penalización elegido en G2")
    p.add_argument("--salida", required=True, type=Path, help="archivo de salida (sigma_g2.json)")
    a = p.parse_args(argv)
    res = calcular(ag.cargar_campana(a.campana), a.nivel)
    escribir(a.salida, res)
    print(f"σ del registro c6 (descriptivo) escrito en {a.salida}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

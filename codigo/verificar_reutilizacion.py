"""Verifica si las corridas cortas (2 s, 8 s) de una campana congelada pueden
reutilizarse leyendo la traza de la corrida de 20 s (protocolo "anytime").

Uso:
    python verificar_reutilizacion.py --campana RUTA --salida RUTA
"""
from __future__ import annotations

import argparse
import json
import statistics
from collections import defaultdict
from pathlib import Path

PRESUPUESTO_LARGO = 20
PRESUPUESTOS_CORTOS = (2, 8)
METODOS_TRAZA = ("hgs", "acs")
METODO_DETERMINISTA = "clarke-wright"


def cargar_corridas(campana):
    """Devuelve {(metodo, instancia, semilla): {presupuesto_s: fila}}."""
    corridas = defaultdict(dict)
    for ruta in sorted(Path(campana, "bloques").glob("*/datos-*/*s/soluciones.jsonl")):
        nombre = ruta.parent.name
        if not nombre.endswith("s") or not nombre[:-1].isdigit():
            continue
        presupuesto = int(nombre[:-1])
        with open(ruta, encoding="utf-8") as f:
            for linea in f:
                linea = linea.strip()
                if not linea:
                    continue
                fila = json.loads(linea)
                clave = (fila["metodo"], fila["instancia"], fila["semilla"])
                corridas[clave][presupuesto] = fila
    return corridas


def traza(fila):
    """Lista [(segundos, costo)] de mejoras del incumbente factible."""
    eventos = (fila.get("detalle") or {}).get("mejor_factible") or []
    return [(float(e["segundos"]), int(e["costo"])) for e in eventos]


def incumbente_en(tr, t):
    """Costo del ultimo evento con segundos <= t (None si no hay)."""
    costo = None
    for seg, c in tr:
        if seg <= t:
            costo = c
        else:
            break
    return costo


def analizar_par(fila_corta, fila_larga, presupuesto):
    corta, larga = traza(fila_corta), traza(fila_larga)
    costos_c = [c for _, c in corta]
    costos_l = [c for _, c in larga]
    largo = len(costos_c)
    prefijo = largo <= len(costos_l) and costos_c == costos_l[:largo]
    inc_larga = incumbente_en(larga, presupuesto)
    costo_corto = fila_corta.get("costo")
    coincide = inc_larga == costo_corto
    diferencia = None if (inc_larga is None or costo_corto is None) else costo_corto - inc_larga
    desfases = [corta[i][0] - larga[i][0] for i in range(largo)] if prefijo else []
    return {
        "instancia": fila_corta["instancia"],
        "semilla": fila_corta["semilla"],
        "presupuesto": presupuesto,
        "eventos_corta": largo,
        "eventos_larga": len(costos_l),
        "prefijo": prefijo,
        "costo_corta": costo_corto,
        "costo_larga_en_limite": inc_larga,
        "coincide": coincide,
        "diferencia": diferencia,
        "explicada_por_prefijo": (not coincide) and prefijo,
        "desfases_s": desfases,
    }


def resumir_desfases(valores):
    if not valores:
        return {"n": 0}
    v = sorted(valores)
    n = len(v)

    def pct(p):
        return v[min(n - 1, max(0, round(p * (n - 1))))]

    return {
        "n": n,
        "media": statistics.fmean(v),
        "mediana": statistics.median(v),
        "p05": pct(0.05),
        "p95": pct(0.95),
        "min": v[0],
        "max": v[-1],
        "mediana_abs": statistics.median(abs(x) for x in v),
    }


def verificar_metodo_traza(corridas, metodo):
    claves = sorted(k for k in corridas if k[0] == metodo)
    pares = [k for k in claves if PRESUPUESTO_LARGO in corridas[k]]
    resultado = {
        "metodo": metodo,
        "pares": len(pares),
        "sin_corrida_larga": len(claves) - len(pares),
        "por_presupuesto": {},
    }
    todos_prefijo = bool(pares)
    for b in PRESUPUESTOS_CORTOS:
        analisis = [
            analizar_par(corridas[k][b], corridas[k][PRESUPUESTO_LARGO], b)
            for k in pares if b in corridas[k]
        ]
        n = len(analisis)
        viol = [a for a in analisis if not a["prefijo"]]
        mism = [a for a in analisis if not a["coincide"]]
        desf = [d for a in analisis for d in a["desfases_s"]]
        if n == 0 or viol:
            todos_prefijo = False
        resultado["por_presupuesto"][str(b)] = {
            "pares_analizados": n,
            "prefijo_cumple": n - len(viol),
            "prefijo_fraccion": (n - len(viol)) / n if n else None,
            "violaciones_prefijo": [
                {k: a[k] for k in ("instancia", "semilla", "eventos_corta", "eventos_larga",
                                   "costo_corta", "costo_larga_en_limite")}
                for a in viol
            ],
            "anytime_coincidencias": n - len(mism),
            "anytime_fraccion": (n - len(mism)) / n if n else None,
            "discrepancias": [
                {k: a[k] for k in ("instancia", "semilla", "costo_corta",
                                   "costo_larga_en_limite", "diferencia",
                                   "explicada_por_prefijo")}
                for a in mism
            ],
            "discrepancias_explicadas": sum(1 for a in mism if a["explicada_por_prefijo"]),
            "desfase_tiempo_s": resumir_desfases(desf),
        }
    razones = []
    if not pares:
        razones.append("no hay pares con corrida de 20 s")
    for b, r in resultado["por_presupuesto"].items():
        if r["pares_analizados"] == 0:
            razones.append(f"sin corridas de {b} s")
        elif r["violaciones_prefijo"]:
            razones.append(
                f"propiedad de prefijo falla en {len(r['violaciones_prefijo'])} de "
                f"{r['pares_analizados']} pares a {b} s")
    resultado["veredicto"] = "reutilizable" if todos_prefijo else "no reutilizable"
    resultado["razones"] = razones
    return resultado


def verificar_determinista(corridas, metodo=METODO_DETERMINISTA):
    grupos = defaultdict(dict)
    for (m, inst, sem), por_b in corridas.items():
        if m == metodo:
            for b, fila in por_b.items():
                grupos[(inst, sem)][b] = fila.get("costo")
    discrepantes = []
    for (inst, sem), costos in sorted(grupos.items()):
        if len(set(costos.values())) > 1:
            discrepantes.append({"instancia": inst, "semilla": sem, "costos": costos})
    ok = bool(grupos) and not discrepantes
    razones = []
    if not grupos:
        razones.append("no hay corridas de este metodo")
    if discrepantes:
        razones.append(f"el costo cambia entre presupuestos en {len(discrepantes)} instancias")
    return {
        "metodo": metodo,
        "instancias": len(grupos),
        "costo_identico": len(grupos) - len(discrepantes),
        "discrepancias": discrepantes,
        "veredicto": "reutilizable" if ok else "no reutilizable",
        "razones": razones,
    }


def verificar(campana):
    corridas = cargar_corridas(campana)
    res = {m: verificar_metodo_traza(corridas, m) for m in METODOS_TRAZA}
    res[METODO_DETERMINISTA] = verificar_determinista(corridas)
    return res


def _pc(x):
    return "n/d" if x is None else f"{100 * x:.1f}%"


def a_markdown(res):
    L = ["# Verificacion de reutilizacion de corridas (protocolo anytime)", "",
         "Se comprueba si las corridas de 2 s y 8 s pueden leerse de la traza de la "
         "corrida de 20 s de la misma instancia y semilla.", ""]
    for m, r in res.items():
        L.append(f"## {m}: {r['veredicto']}")
        L.append("")
        if "por_presupuesto" in r:
            L.append(f"Pares con corrida de 20 s: {r['pares']}.")
            L.append("")
            L.append("| Presupuesto | Pares | Prefijo | Coincidencia anytime | "
                     "Discrepancias explicadas | Desfase mediano (s) | Desfase p05 / p95 (s) |")
            L.append("|---|---|---|---|---|---|---|")
            for b, x in r["por_presupuesto"].items():
                d = x["desfase_tiempo_s"]
                med = f"{d['mediana']:.4f}" if d["n"] else "n/d"
                ext = f"{d['p05']:.4f} / {d['p95']:.4f}" if d["n"] else "n/d"
                L.append(f"| {b} s | {x['pares_analizados']} | {_pc(x['prefijo_fraccion'])} "
                         f"({x['prefijo_cumple']}) | {_pc(x['anytime_fraccion'])} "
                         f"({x['anytime_coincidencias']}) | "
                         f"{x['discrepancias_explicadas']} de {len(x['discrepancias'])} | "
                         f"{med} | {ext} |")
        else:
            L.append(f"Instancias: {r['instancias']}; costo identico entre presupuestos en "
                     f"{r['costo_identico']}.")
        if r["razones"]:
            L.append("")
            L.append("Razones: " + "; ".join(r["razones"]) + ".")
        L.append("")
    return "\n".join(L) + "\n"


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--campana", required=True)
    p.add_argument("--salida", required=True)
    a = p.parse_args(argv)
    res = verificar(a.campana)
    salida = Path(a.salida)
    salida.mkdir(parents=True, exist_ok=True)
    (salida / "reutilizacion.json").write_text(
        json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
    (salida / "reutilizacion.md").write_text(a_markdown(res), encoding="utf-8")
    for m, r in res.items():
        print(m, r["veredicto"])
    return res


if __name__ == "__main__":
    main()

"""Decisiones de la compuerta G2 a partir de los pilotos de validación (protocolo, secciones 5, 6.8, 10, 11.1 y 12;
revisión 3.5 y auditoría previa a G2 del 24/11/2026).

La partición de validación no trae costos mejor conocidos, así que `analizar_v3.py` la descarta. Este script lee
las mismas carpetas de campaña (PLAN_V3.json, bloques/*/final y marcas_condiciones.json) y decide, con reglas fijadas
antes de medir:

- nivel de penalización de Olist: tasa de factibilidad a 6 s en SP-500 (HGS-def con cada nivel); si la diferencia es de
  5 puntos o menos, gana el menor costo medio a 20 s en el subconjunto común factible. Después, la factibilidad a 20 s
  de los dos niveles con la regla del aborto (I10): si el elegido no llega a 0,90 y el otro sí, gana el otro, y si
  ninguno llega, el orquestador aborta en el paso 2;
- factor de DBSCAN: menor exceso relativo medio sobre el mejor costo observado por instancia a 6 s (SP-100, HGS-DB8
  del nivel elegido: el orquestador pasa `db8-hgs` si gana el nivel 20); si la diferencia es menor que 0,05 pp, el
  factor más cercano a 1 y, a igual distancia, el menor; un extremo de la rejilla se acepta sin ampliarla (I10);
- fidelidad por brazo y estrato con todas las corridas, porque las semillas se construyen antes del GA: inyección,
  semilla factible, tiempo de las semillas (descriptivo, I10), rondas de reparación, brecha de la mejor semilla,
  semillas factibles, exceso antes y después de reparar y diagnósticos de DBSCAN, con CVRPLIB también por instancia
  (R17);
- colonias de ACS-def a los 6 s para la regla de inclusión de ACS: rigen las medidas con el progreso de cada corrida
  y la estimación con ritmo constante queda como dato descriptivo (I3). Falla cerrada: las corridas válidas con 0
  colonias cuentan como 0 y un estrato primario sin filas de ACS-def deja ACS fuera de la familia;
- aritmética de 32 bits (revisión 3.5): las decisiones usan lecturas certificadas (t <= t_cert) y cuentan las
  instancias que excluyen; los eventos y las activaciones se publican por estrato y brazo (`eventos_32b`), y las
  corridas con evento de población, de cualquier brazo, en `desbordes`;
- tablas de lectura (R8): factibilidad por punto de control en los pilotos de penalización y de fidelidad, tabla por
  corrida del piloto de penalización y, por factor de DBSCAN, iteraciones por segundo y bloques marcados;
- resumen de la calibración de P.

Salidas: `decisiones_g2.json` e `INFORME_G2.md` (español, sin guiones largos). El orquestador separa los pilotos con
`decisiones_por_piloto`; con `--campanas`, cada parte usa todas las campañas dadas.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from analizar_v3 import ESQUEMA_PRIMARIO, ESTRATOS_PRIMARIOS, parsear_brazo  # noqa: E402

PUNTO_FACTIBILIDAD_S = 6.0
PUNTO_COSTO_S = 20.0
EMPATE_FACTIBILIDAD_PUNTOS = 5.0
EMPATE_EXCESO_PP = 0.05
FACTORES_DBSCAN = (0.5, 0.75, 1.0, 1.5, 2.0)
EXCESO_INFACTIBLE_PP = 100.0           # techo de la sección 9 para una corrida sin factible a los 6 s
UMBRAL_ENTREGA = 0.90
UMBRAL_SEMILLA_S = 1.0
UMBRAL_ITERACIONES_ACS = 5.0
ITERACIONES_REFERENCIA_S = 6.0
# I10 (auditoría previa a G2): mínimo de factibilidad a 20 s del cambio de nivel del paso 2. Es el del aborto
# hgs_def_infactible_a_20s del registro c2 (orquestar_v3.UMBRAL_FACTIBILIDAD_ABORTO; una prueba exige que coincidan).
UMBRAL_FACTIBILIDAD_20S = 0.90
REGLA_CAMBIO_20S = "cambio por factibilidad a 20 s"
REGLA_FACTOR = ("menor exceso relativo medio a 6 s; empate (diferencia menor que 0,05 pp): el más cercano a 1 y, a "
                "igual distancia de 1, el menor; un extremo de la rejilla se acepta sin ampliarla")
# R8: una primera solución factible a menos de este margen de los 6 s del punto de decisión está cerca del límite.
CERCA_DEL_LIMITE_S = 1.0
NIVELES = ("hgs", "hgs+cal")
NOMBRE_NIVEL = {"hgs": "20", "hgs+cal": "calibrada"}
# Puntos de control por banco cuando el plan no los trae (los de campana_v3.PUNTOS_CONTROL).
PUNTOS_POR_BANCO = {"olist": (1, 6, 20), "cvrplib": (2, 8, 20)}
TOLERANCIA_T = 1e-12
# Motivos por los que los 4 contrastes de ACS de un estrato pasan a secundarios (protocolo 11.1, revisión 3.4).
MOTIVO_SIN_DATOS_ACS = "sin_datos_acs_def"
MOTIVO_POCAS_ITERACIONES = "mediana_iteraciones_menor_que_5"
FRASE_SIN_EVENTOS_32B = "No hubo eventos de 32 bits ni activaciones de las reglas R1 y R2 en ninguna corrida."


# ---------------------------------------------------------------------------
# Lectura
# ---------------------------------------------------------------------------

def leer_jsonl(ruta):
    with open(ruta, encoding="utf-8") as f:
        return [json.loads(linea) for linea in f if linea.strip()]


def cargar_campana(raiz):
    """{"raiz", "plan", "filas", "calibracion", "marcas"}: las filas son las de `bloques/*/final/soluciones.jsonl` (los
    intentos sin publicar, invalidados o dañados no se leen) y `marcas`, el `marcas_condiciones.json` que escribe el
    orquestador después de correr la campaña (I5), o None si no existe."""
    raiz = Path(raiz)
    plan = json.loads((raiz / "PLAN_V3.json").read_text(encoding="utf-8"))
    filas = []
    for ruta in sorted((raiz / "bloques").glob("*/final/soluciones.jsonl")):
        filas += leer_jsonl(ruta)
    calibracion = None
    if (raiz / "calibracion.json").is_file():
        calibracion = json.loads((raiz / "calibracion.json").read_text(encoding="utf-8"))
    marcas = None
    if (raiz / "marcas_condiciones.json").is_file():
        marcas = json.loads((raiz / "marcas_condiciones.json").read_text(encoding="utf-8"))
    return {"raiz": str(raiz), "plan": plan, "filas": filas, "calibracion": calibracion, "marcas": marcas}


def estrato(nombre):
    """`olist-sp-500-validation-003` -> `sp-500`; `X-n120-k6` -> `X`."""
    m = re.match(r"^olist-(sp|rio)-(\d+)-(?:test|validation)-\d+$", nombre)
    if m:
        return f"{m.group(1)}-{m.group(2)}"
    return nombre.split("-")[0]


def _es_olist(nombre):
    return re.match(r"^olist-(sp|rio)-\d+-(?:test|validation)-\d+$", str(nombre)) is not None


def _es_validacion(nombre, est):
    return str(nombre).startswith(f"olist-{est}-validation")


def es_valida(fila):
    return not (fila.get("detalle") or {}).get("desborde_detectado")


def _escala(fila):
    if fila.get("costo") and fila.get("costo_eval"):
        return fila["costo_eval"] / fila["costo"]
    return 1.0


def costo_en(fila, t):
    """Costo (matriz de evaluación) del último evento con segundos <= t; None si no hay solución factible."""
    eventos = [e for e in (fila.get("detalle") or {}).get("mejor_factible", []) if e["segundos"] <= t + TOLERANCIA_T]
    if not eventos:
        return None
    return float(eventos[-1]["costo"]) * _escala(fila)


def _replica(fila):
    for clave in ("semilla_replica", "semilla"):
        if fila.get(clave) is not None:
            return int(fila[clave])
    return None


def _bloque(fila):
    """Bloque de la fila: el campo `bloque` de campana_v3 o, si falta, `instancia__s<réplica>`."""
    return fila.get("bloque") or f"{fila['instancia']}__s{_replica(fila)}"


def _orden(clave):
    instancia, replica = clave
    return str(instancia), -1 if replica is None else replica


def _filas(campanas):
    return [f for c in campanas for f in c["filas"]]


def _nombre_campana(campana):
    return Path(campana["raiz"]).name


def _mediana(valores):
    return float(np.median(valores)) if valores else None


def _p90(valores):
    return float(np.quantile(valores, 0.9)) if valores else None


def _p10(valores):
    return float(np.quantile(valores, 0.1)) if valores else None


def _media(valores):
    return float(np.mean(valores)) if valores else None


def _maximo(valores):
    valores = [v for v in valores if v is not None]
    return max(valores) if valores else None


def _minimo(valores):
    valores = [v for v in valores if v is not None]
    return min(valores) if valores else None


def _dosis(metodo):
    try:
        return parsear_brazo(metodo)["dosis"]
    except ValueError:
        return 0


def brazo_dbscan(nivel):
    """HGS-DB8 del nivel de penalización (`db8-hgs` con el nivel 20; registro c3)."""
    return "db8-hgs" + ("+cal" if nivel == "calibrada" else "")


# ---------------------------------------------------------------------------
# Aritmética de 32 bits: lecturas certificadas (revisión 3.5, sección 11.2.9)
# ---------------------------------------------------------------------------

def _registro_32b(fila):
    a = (fila.get("detalle") or {}).get("aritmetica_32b")
    return a if isinstance(a, dict) else None


def _t_cert(fila):
    a = _registro_32b(fila)
    return a.get("t_cert") if a is not None else None


def certificada_en(fila, t):
    """La lectura de la fila en t está certificada: la corrida no tiene evento de 32 bits (t_cert nulo, también sin
    registro) o t <= t_cert. Una lectura posterior a t_cert está afectada y las decisiones de G2 no la usan."""
    t_cert = _t_cert(fila)
    return t_cert is None or t <= t_cert + TOLERANCIA_T


def factible_certificada_en(fila, t):
    """Regla del aborto hgs_def_infactible_a_20s (falla cerrada): la corrida tiene en la traza una solución factible
    con segundos <= min(t, t_cert). Sin evento, t_cert es nulo y vale hasta t."""
    t_cert = _t_cert(fila)
    limite = t if t_cert is None else min(t, t_cert)
    return any(e["segundos"] <= limite + TOLERANCIA_T for e in (fila.get("detalle") or {}).get("mejor_factible") or [])


def tasa_factible_certificada(filas, brazo, est="sp-500", t=PUNTO_COSTO_S):
    """{"n", "factibles", "tasa"} del brazo en la validación del estrato con `factible_certificada_en`: la cuenta del
    aborto del paso 6 y del cambio de nivel del paso 2, sobre todas las corridas del brazo."""
    seleccion = [f for f in filas if f["metodo"] == brazo and _es_validacion(f["instancia"], est)]
    factibles = sum(factible_certificada_en(f, t) for f in seleccion)
    return {"n": len(seleccion), "factibles": factibles, "tasa": factibles / len(seleccion) if seleccion else None}


# ---------------------------------------------------------------------------
# Nivel de penalización de Olist
# ---------------------------------------------------------------------------

def decidir_penalizacion(filas, estrato_decision="sp-500", umbral_20s=UMBRAL_FACTIBILIDAD_20S):
    """HGS-def con penalización 20 (`hgs`) frente a la calibrada (`hgs+cal`) en la validación del estrato.

    - Regla de 6 s: gana la mayor tasa de factibilidad a 6 s; con 5 puntos o menos de diferencia, el menor costo medio a
      20 s en el subconjunto común factible (un empate exacto conserva el nivel 20). Con n instancias, cada una vale
      100/n puntos: con n = 16 (6,25 puntos), la tolerancia de 5 puntos solo deja el empate exacto (I10, punto 6).
    - Revisión 3.5: una instancia cuya lectura de 6 s no está certificada en alguno de los dos niveles sale de la regla
      de 6 s, y una cuya lectura de 20 s no lo está sale del costo medio a 20 s; las dos se cuentan en
      `n_excluidas_32b` (instancias distintas), con sus lecturas en `excluidas_32b`.
    - Regla de 20 s (I10, punto 1): la factibilidad a 20 s de los dos niveles, con la regla del aborto (falla cerrada,
      `tasa_factible_certificada`). Si el elegido queda bajo `umbral_20s` y el otro no, gana el otro, con la regla
      'cambio por factibilidad a 20 s'. Si ninguno llega, la decisión no cambia y `ninguno_factible_20s` es verdadero:
      el orquestador aborta en el paso 2 con hgs_def_infactible_a_20s. El control del paso 6 se conserva."""
    por = defaultdict(dict)
    for f in filas:
        if f["metodo"] in NIVELES and estrato(f["instancia"]) == estrato_decision and es_valida(f):
            por[(f["instancia"], _replica(f))][f["metodo"]] = f
    pares = {k: v for k, v in sorted(por.items(), key=lambda kv: _orden(kv[0])) if len(v) == 2}
    if not pares:
        return {"estado": "sin_datos", "estrato": estrato_decision}
    certificados = {t: {k: v for k, v in pares.items() if all(certificada_en(v[m], t) for m in NIVELES)}
                    for t in (PUNTO_FACTIBILIDAD_S, PUNTO_COSTO_S)}
    excluidas = []
    for clave in pares:
        lecturas = [t for t in (PUNTO_FACTIBILIDAD_S, PUNTO_COSTO_S) if clave not in certificados[t]]
        if lecturas:
            excluidas.append({"instancia": clave[0], "replica": clave[1], "lecturas_s": lecturas})
    a6 = certificados[PUNTO_FACTIBILIDAD_S]
    n = len(a6)
    if not n:
        return {"estado": "sin_datos", "estrato": estrato_decision, "n_pares_totales": len(pares),
                "n_excluidas_32b": len(excluidas), "excluidas_32b": excluidas}
    tasa = {m: sum(costo_en(v[m], PUNTO_FACTIBILIDAD_S) is not None for v in a6.values()) / n for m in NIVELES}
    comunes = [(costo_en(v["hgs"], PUNTO_COSTO_S), costo_en(v["hgs+cal"], PUNTO_COSTO_S))
               for v in certificados[PUNTO_COSTO_S].values()]
    comunes = [(a, b) for a, b in comunes if a is not None and b is not None]
    medias = {"hgs": _media([a for a, _ in comunes]), "hgs+cal": _media([b for _, b in comunes])}
    diferencia_puntos = round(100.0 * (tasa["hgs+cal"] - tasa["hgs"]), 9)
    if abs(diferencia_puntos) > EMPATE_FACTIBILIDAD_PUNTOS:
        brazo = "hgs+cal" if diferencia_puntos > 0 else "hgs"
        regla = "factibilidad_a_6s"
    else:
        regla = "costo_medio_a_20s_en_subconjunto_comun"
        if medias["hgs"] is None or medias["hgs+cal"] is None or abs(medias["hgs+cal"] - medias["hgs"]) <= 1e-9:
            brazo = "hgs"                                  # sin base para distinguirlos: se conserva el nivel 20
            regla += " (empate: se conserva el nivel 20)"
        else:
            brazo = "hgs+cal" if medias["hgs+cal"] < medias["hgs"] else "hgs"
    brazo_6s, regla_6s = brazo, regla
    a20 = {m: tasa_factible_certificada(filas, m, estrato_decision, PUNTO_COSTO_S) for m in NIVELES}
    bajo = {m: a20[m]["tasa"] is None or a20[m]["tasa"] < umbral_20s for m in NIVELES}
    otro = "hgs" if brazo == "hgs+cal" else "hgs+cal"
    if bajo[brazo] and not bajo[otro]:
        brazo, regla = otro, REGLA_CAMBIO_20S
    resolucion = 100.0 / n
    return {"estado": "decidido", "estrato": estrato_decision, "n_pares": n, "n_pares_totales": len(pares),
            "tasa_factible_6s": tasa, "diferencia_puntos": diferencia_puntos, "resolucion_puntos": resolucion,
            "empate_solo_exacto": resolucion > EMPATE_FACTIBILIDAD_PUNTOS,
            "regla_6s": regla_6s, "brazo_regla_6s": brazo_6s, "regla_aplicada": regla,
            "n_comun_factible_20s": len(comunes), "costo_medio_20s": medias,
            "tasa_factible_20s": {m: a20[m]["tasa"] for m in NIVELES},
            "factibles_20s": {m: {"n": a20[m]["n"], "factibles": a20[m]["factibles"]} for m in NIVELES},
            "umbral_factible_20s": umbral_20s, "ninguno_factible_20s": bajo["hgs"] and bajo["hgs+cal"],
            "n_excluidas_32b": len(excluidas), "excluidas_32b": excluidas,
            "nivel_elegido": NOMBRE_NIVEL[brazo], "brazo_elegido": brazo}


# ---------------------------------------------------------------------------
# Factor de DBSCAN
# ---------------------------------------------------------------------------

def elegir_factor(excesos):
    """{factor: exceso medio (pp)} -> factor. Dentro de 0,05 pp del mejor, el más cercano a 1 (a igual distancia, el menor)."""
    minimo = min(excesos.values())
    empatados = [f for f, e in excesos.items() if e - minimo < EMPATE_EXCESO_PP - 1e-12]
    return min(empatados, key=lambda f: (abs(f - 1.0), f))


def _ips(fila):
    """Iteraciones por segundo de la corrida, como en bloque.json (iteraciones / segundos)."""
    iteraciones, segundos = fila.get("iteraciones"), fila.get("segundos")
    return iteraciones / segundos if iteraciones and segundos else None


def _ips_ga(fila):
    """Iteraciones por segundo del GA: iteraciones / (segundos - inicio_hgs_s)."""
    iteraciones, segundos = fila.get("iteraciones"), fila.get("segundos")
    inicio = (fila.get("detalle") or {}).get("inicio_hgs_s")
    if not iteraciones or segundos is None or inicio is None or segundos <= inicio:
        return None
    return iteraciones / (segundos - inicio)


def _marcas_por_bloque(marcas):
    """{bloque: {"repetir", "marcar"}} de un marcas_condiciones.json, o None si no hay marcas legibles."""
    if not isinstance(marcas, dict):
        return None
    bloques = marcas.get("bloques")
    return bloques if isinstance(bloques, dict) else None


def _rendimiento_y_marcas(filas, lista_marcas):
    """R8: mediana de ips y de ips del GA de las corridas, y bloques y bloques marcados de sus campañas (None sin
    marcas_condiciones.json)."""
    resultado = {"mediana_ips": _mediana([v for v in map(_ips, filas) if v is not None]),
                 "mediana_ips_ga": _mediana([v for v in map(_ips_ga, filas) if v is not None]),
                 "bloques": None, "bloques_marcados": None, "marcados": None}
    por_bloque = [m for m in map(_marcas_por_bloque, lista_marcas) if m is not None]
    if por_bloque:
        marcados = sorted(b for m in por_bloque for b, v in m.items() if (v or {}).get("marcar"))
        resultado.update(bloques=sum(len(m) for m in por_bloque), bloques_marcados=len(marcados), marcados=marcados)
    return resultado


def decidir_factor_dbscan(campanas, estrato_decision="sp-100", brazo="db8-hgs+cal"):
    """Cada campaña de `campanas` corre el brazo con un `eps_factor` distinto sobre la validación.

    Revisión 3.5: una instancia cuya lectura de 6 s no está certificada en algún factor sale de todos los factores
    (`n_excluidas_32b`). R8: cada fila de la tabla trae la mediana de ips de HGS-DB8 y los bloques marcados de su
    campaña. I10: a igual distancia de 1 gana el menor, y un extremo de la rejilla se acepta sin ampliarla
    (`extremo_de_la_rejilla`)."""
    costos = defaultdict(dict)          # factor -> {instancia: costo a 6 s | None}
    filas_factor, marcas_factor = defaultdict(list), defaultdict(list)
    sin_certificar = defaultdict(set)   # instancia -> factores con su lectura de 6 s sin certificar
    for c in campanas:
        factor = c["plan"].get("eps_factor")
        if factor is None:
            continue
        factor = float(factor)
        propias = [f for f in c["filas"] if f["metodo"] == brazo and estrato(f["instancia"]) == estrato_decision
                   and es_valida(f)]
        if not propias:
            continue
        if c.get("marcas") is not None:
            marcas_factor[factor].append(c["marcas"])
        for f in propias:
            costos[factor][f["instancia"]] = costo_en(f, PUNTO_FACTIBILIDAD_S)
            filas_factor[factor].append(f)
            if not certificada_en(f, PUNTO_FACTIBILIDAD_S):
                sin_certificar[f["instancia"]].add(factor)
    if not costos:
        return {"estado": "sin_datos", "estrato": estrato_decision, "brazo": brazo}
    comunes = sorted(set.intersection(*[set(d) for d in costos.values()]))
    excluidas = [{"instancia": i, "factores": sorted(sin_certificar[i])} for i in comunes if i in sin_certificar]
    instancias = [i for i in comunes if i not in sin_certificar]
    mejores = {i: min((d[i] for d in costos.values() if d[i] is not None), default=None) for i in instancias}
    instancias = [i for i in instancias if mejores[i] is not None]
    if not instancias:
        return {"estado": "sin_datos", "estrato": estrato_decision, "brazo": brazo, "n_excluidas_32b": len(excluidas),
                "excluidas_32b": excluidas,
                "motivo": "ninguna instancia común con una lectura de 6 s factible y certificada"}
    tabla, excesos = [], {}
    for factor in sorted(costos):
        valores, infactibles = [], 0
        for i in instancias:
            costo = costos[factor][i]
            if costo is None:
                infactibles += 1
                valores.append(EXCESO_INFACTIBLE_PP)
            else:
                valores.append(100.0 * (costo / mejores[i] - 1.0))
        excesos[factor] = float(np.mean(valores))
        tabla.append({"factor": factor, "n": len(instancias), "infactibles_a_6s": infactibles,
                      "exceso_medio_pp": excesos[factor],
                      **_rendimiento_y_marcas(filas_factor[factor], marcas_factor[factor])})
    elegido = elegir_factor(excesos)
    return {"estado": "decidido", "estrato": estrato_decision, "brazo": brazo, "n_instancias": len(instancias),
            "candidatos_faltantes": [f for f in FACTORES_DBSCAN if f not in costos], "tabla": tabla,
            "factor_elegido": elegido, "extremo_de_la_rejilla": elegido in (min(FACTORES_DBSCAN), max(FACTORES_DBSCAN)),
            "n_excluidas_32b": len(excluidas), "excluidas_32b": excluidas, "regla": REGLA_FACTOR}


# ---------------------------------------------------------------------------
# Fidelidad, iteraciones de ACS y calibración
# ---------------------------------------------------------------------------

def _seed_factible(f):
    d = f.get("detalle") or {}
    if d.get("hay_semilla_factible") is not None:
        return bool(d["hay_semilla_factible"])
    return any(s.get("factible") for s in d.get("semillas") or [])


def _semillas(fila):
    return [s for s in (fila.get("detalle") or {}).get("semillas") or [] if isinstance(s, dict)]


def referencias(filas, t=PUNTO_COSTO_S):
    """{instancia: menor costo factible a t s, con la matriz de evaluación (`costo_en`), entre todas las corridas de
    `filas`}. Las instancias sin ninguna corrida factible no aparecen. Toda solución de la traza la revalida el
    evaluador externo, así que vale como referencia aunque su lectura no esté certificada (revisión 3.5)."""
    resultado = {}
    for f in filas:
        costo = costo_en(f, t)
        if costo is not None:
            resultado[f["instancia"]] = min(costo, resultado.get(f["instancia"], costo))
    return resultado


def _brecha_semilla(fila, refs):
    """Brecha (%) de la mejor semilla factible de la corrida frente a la referencia de su instancia, o None."""
    costos = [float(s["costo_eval"]) for s in _semillas(fila) if s.get("factible") and s.get("costo_eval") is not None]
    referencia = refs.get(fila["instancia"])
    if not costos or not referencia:
        return None
    return 100.0 * (min(costos) / referencia - 1.0)


def _resumen_fidelidad(fs, refs, brazo):
    """Medidas de fidelidad de un grupo de corridas de un brazo sembrado (sección 6.8; R17)."""
    detalles = [f.get("detalle") or {} for f in fs]
    tiempos = [d["segundos_semillas"] for d in detalles if d.get("segundos_semillas") is not None]
    semillas = [s for f in fs for s in _semillas(f)]
    caminos = Counter(s.get("camino") for s in semillas if s.get("camino"))
    rondas = Counter(s["rondas_reparacion"] for s in semillas if s.get("rondas_reparacion") is not None)
    con = sum(_seed_factible(f) for f in fs)
    iny = sum(bool(d.get("semilla_inyectada")) for d in detalles)
    brechas = [b for b in (_brecha_semilla(f, refs) for f in fs) if b is not None]
    factibles = []
    for f, d in zip(fs, detalles):
        propias = _semillas(f)
        factibles.append(sum(bool(s.get("factible")) for s in propias) if propias else d.get("n_semillas_factibles"))
    factibles = [v for v in factibles if v is not None]
    antes = [s["exceso_carga_antes"] for s in semillas if s.get("exceso_carga_antes") is not None]
    despues = [s["exceso_carga_despues"] for s in semillas if s.get("exceso_carga_despues") is not None]
    grupos = [s["n_grupos"] for s in semillas if s.get("n_grupos") is not None]
    ruido = [s["n_ruido"] for s in semillas if s.get("n_ruido") is not None]
    meta = parsear_brazo(brazo)["meta"]
    return {
        "n": len(fs), "inyectadas": iny, "tasa_inyeccion": iny / len(fs),
        "con_semilla_factible": con, "tasa_semilla_factible": con / len(fs),
        "entrega_parcial": con / len(fs) < UMBRAL_ENTREGA,
        "mediana_segundos_semillas": _mediana(tiempos), "p90_segundos_semillas": _p90(tiempos),
        "mediana_supera_1s": bool(tiempos) and float(np.median(tiempos)) > UMBRAL_SEMILLA_S,
        "inyeccion_incompleta_hgs": meta == "hgs" and iny < len(fs),
        "caminos": dict(caminos), "rondas_reparacion": {str(k): v for k, v in sorted(rondas.items())},
        "n_brecha_semilla": len(brechas), "brecha_semilla_mediana": _mediana(brechas),
        "brecha_semilla_p10": _p10(brechas), "brecha_semilla_p90": _p90(brechas),
        "semillas_media": _media([len(_semillas(f)) for f in fs]) if semillas else None,
        "semillas_factibles_media": _media(factibles),
        "exceso_antes_mediana": _mediana(antes), "exceso_antes_max": _maximo(antes),
        "exceso_despues_mediana": _mediana(despues), "exceso_despues_max": _maximo(despues),
        "n_grupos_mediana": _mediana(grupos), "n_grupos_min": _minimo(grupos), "n_grupos_max": _maximo(grupos),
        "n_ruido_mediana": _mediana(ruido), "n_ruido_max": _maximo(ruido),
    }


def fidelidad(filas):
    """Por (estrato, brazo sembrado): inyección, semilla factible, tiempo de semillas, rondas de reparación y, desde
    R17, brecha de la mejor semilla, semillas factibles, exceso de carga antes y después y diagnósticos de DBSCAN.

    Revisión 3.5: usa todas las corridas, también las que tuvieron un evento de 32 bits, porque las semillas se
    construyen antes del GA. La referencia de la brecha es la de `referencias` sobre las mismas filas."""
    refs = referencias(filas)
    grupos = defaultdict(list)
    for f in filas:
        if _dosis(f["metodo"]) > 0:
            grupos[(estrato(f["instancia"]), f["metodo"])].append(f)
    return [{"estrato": est, "brazo": brazo, **_resumen_fidelidad(fs, refs, brazo)}
            for (est, brazo), fs in sorted(grupos.items())]


def fidelidad_cvrplib_por_instancia(filas):
    """R17: la fidelidad de CVRPLIB por instancia y brazo (el estrato X junta todas sus instancias)."""
    refs = referencias(filas)
    grupos = defaultdict(list)
    for f in filas:
        if _dosis(f["metodo"]) > 0 and not _es_olist(f["instancia"]):
            grupos[(f["instancia"], f["metodo"])].append(f)
    return [{"estrato": estrato(instancia), "instancia": instancia, "brazo": brazo,
             **_resumen_fidelidad(fs, refs, brazo)} for (instancia, brazo), fs in sorted(grupos.items())]


def eventos_32b(filas):
    """Revisión 3.5: por estrato y brazo, las corridas con registro de 32 bits (HGS de la v3 y ACS sembrado) y sus
    eventos, activaciones y márgenes. No decide nada: los eventos de SREX y las activaciones de R1 y R2 se publican sin
    abortar, y un evento de población ya habría abortado G2 en el orquestador.

    Columnas: ``n``; ``con_srex``, ``con_poblacion``, ``con_r1`` y ``con_r2`` (corridas con al menos uno); ``t_cert_min``;
    ``penalizacion_max`` (la del GA en HGS y la mayor de las rondas de reparación en ACS sembrado); ``q_max_poblacion`` y
    ``q_max_srex``; y ``certificadas_por_cotas``: corridas con P_abs nulo o con penalización máxima <= P_abs, en las que
    ningún costo penalizado puede envolver (las de ACS sin reparación también cuentan)."""
    grupos = defaultdict(list)
    for f in filas:
        a = _registro_32b(f)
        if a is not None:
            grupos[(estrato(f["instancia"]), f["metodo"])].append(a)
    salida = []
    for (est, brazo), registros in sorted(grupos.items()):
        def con(tipo):
            return sum(int((a.get(tipo) or {}).get("n") or 0) > 0 for a in registros)

        certificadas = 0
        for a in registros:
            p_abs, pmax = (a.get("constantes") or {}).get("P_abs"), _penalizacion_maxima_32b(a)
            certificadas += p_abs is None or pmax is None or pmax <= p_abs
        salida.append({
            "estrato": est, "brazo": brazo, "n": len(registros), "con_srex": con("srex"),
            "con_poblacion": sum((a.get("poblacion") or {}).get("evento") is not None for a in registros),
            "con_r1": con("r1"), "con_r2": con("r2"),
            "t_cert_min": min((a["t_cert"] for a in registros if a.get("t_cert") is not None), default=None),
            "penalizacion_max": _maximo(_penalizacion_maxima_32b(a) for a in registros),
            "q_max_poblacion": _maximo((a.get("q_max") or {}).get("poblacion") for a in registros),
            "q_max_srex": _maximo((a.get("q_max") or {}).get("srex") for a in registros),
            "certificadas_por_cotas": certificadas,
        })
    return salida


def _penalizacion_maxima_32b(a):
    """Penalización máxima aplicada de un registro de 32 bits: la del GA en HGS; en ACS sembrado, que no tiene GA, la
    mayor de las rondas de reparación de su semilla (None si no hubo ninguna)."""
    if isinstance(a.get("penalizacion"), dict):
        return a["penalizacion"].get("max_aplicada")
    rondas = [r.get("aplicada") for r in a.get("reparacion_rondas") or []
              if isinstance(r, dict) and r.get("aplicada") is not None]
    return max(rondas) if rondas else None


def desbordes(filas):
    """Revisión 3.5: corridas de cualquier brazo con ``desborde_detectado`` (evento de población), como
    `instancia__s<réplica>/brazo`, ordenadas y sin repetir. Sustituye a la lista del control RS8 de la revisión 3.4: ya
    no hay exención para RS8, y en G2 cualquiera de estas corridas aborta."""
    return sorted({f"{f['instancia']}__s{_replica(f)}/{f['metodo']}" for f in filas
                   if (f.get("detalle") or {}).get("desborde_detectado")})


def _colonias_estimadas(fila, referencia_s):
    """Estimación con ritmo constante: colonias totales x referencia_s / segundos (None sin datos)."""
    if fila.get("iteraciones") is None or not (fila.get("segundos") or 0) > 0:
        return None
    return fila["iteraciones"] * referencia_s / fila["segundos"]


def _colonias_medidas(fila, referencia_s):
    """(colonias, hormigas) completas según la última muestra de `detalle.progreso` con segundos <= referencia_s;
    (0, 0) si ninguna muestra llega a ese instante, y None si la fila no trae progreso."""
    progreso = (fila.get("detalle") or {}).get("progreso")
    if not isinstance(progreso, list):
        return None
    previas = [m for m in progreso if isinstance(m, (list, tuple)) and len(m) >= 3
               and m[0] <= referencia_s + TOLERANCIA_T]
    if not previas:
        return 0.0, 0.0
    return float(previas[-1][1]), float(previas[-1][2])


def iteraciones_acs(filas, referencia_s=ITERACIONES_REFERENCIA_S):
    """Mediana de colonias completadas por ACS-def a los 6 s, por estrato, para la regla de inclusión de ACS (11.1).

    I3 (auditoría previa a G2): rigen las colonias medidas, la última muestra de progreso con segundos <= 6 (0 si no
    hay ninguna). Una fila sin progreso usa la estimación con ritmo constante (colonias totales x 6 / segundos); la
    estimación de todas las filas se publica como dato descriptivo (`mediana_estimada_6s`) y `fuente` dice qué rigió
    ("medida", "estimada" o "mixta"). Falla cerrada (F2): una fila válida con 0 colonias cuenta como 0; las que no
    traen ni progreso ni una estimación (sin colonias o sin tiempo transcurrido) no cuentan."""
    por = defaultdict(list)
    for f in filas:
        if f["metodo"] != "acs" or not es_valida(f):
            continue
        medida = _colonias_medidas(f, referencia_s)
        estimada = _colonias_estimadas(f, referencia_s)
        valor = medida[0] if medida is not None else estimada
        if valor is not None:
            por[estrato(f["instancia"])].append((valor, medida, estimada))
    salida = []
    for est, datos in sorted(por.items()):
        valores = [v for v, _, _ in datos]
        medidas = [m for _, m, _ in datos if m is not None]
        n_estimadas = len(datos) - len(medidas)
        mediana = float(np.median(valores))
        salida.append({
            "estrato": est, "n": len(datos), "n_cero_iteraciones": sum(v == 0 for v in valores),
            "mediana_iteraciones_6s": mediana, "acs_en_familia_primaria": mediana >= UMBRAL_ITERACIONES_ACS,
            "fuente": "medida" if not n_estimadas else "estimada" if not medidas else "mixta",
            "n_medidas": len(medidas), "n_estimadas": n_estimadas,
            "mediana_medida_6s": _mediana([c for c, _ in medidas]),
            "mediana_hormigas_6s": _mediana([h for _, h in medidas]),
            "mediana_estimada_6s": _mediana([e for _, _, e in datos if e is not None]),
        })
    return salida


def resumen_calibracion(campanas):
    salida = []
    for c in campanas:
        cal = c.get("calibracion")
        if not cal:
            continue
        salida.append({"raiz": c["raiz"], "banco": c["plan"]["banco"], "P_elegido": cal["P_elegido"],
                       "regla": cal.get("regla"), "segundos": cal.get("segundos"), "instancias": cal.get("instancias"),
                       "perdida_media_por_P": {str(n["P"]): n["perdida_media"] for n in cal["niveles"]}})
    return salida


def motivo_exclusion_acs(iteraciones, est):
    """Por qué ACS queda fuera de la familia primaria en el estrato (None si entra).

    Falla cerrada (F2): un estrato sin estimación de iteraciones de ACS-def deja ACS fuera, igual que una mediana
    menor que 5."""
    dentro = {f["estrato"]: f.get("acs_en_familia_primaria") for f in iteraciones}.get(est)
    if dentro is None:
        return MOTIVO_SIN_DATOS_ACS
    return None if dentro else MOTIVO_POCAS_ITERACIONES


def familia_primaria_sugerida(penalizacion, iteraciones, estratos=ESTRATOS_PRIMARIOS):
    """(`familia_primaria` para el plan, contrastes de ACS que pasan a secundarios).

    La familia usa los nombres del nivel elegido y conserva solo {estrato, tratamiento, control}, como exige el plan.
    En un estrato con motivo de exclusión (`motivo_exclusion_acs`), sus 4 contrastes de ACS pasan a la segunda lista
    con el campo `motivo`."""
    sufijo = "+cal" if penalizacion.get("brazo_elegido") == "hgs+cal" else ""
    nombre = (lambda b: b + sufijo if "hgs" in b else b)
    familia, excluidos = [], []
    for est in estratos:
        motivo = motivo_exclusion_acs(iteraciones, est)
        for trat, ctrl in ESQUEMA_PRIMARIO:
            if "acs" in trat and motivo is not None:
                excluidos.append({"estrato": est, "tratamiento": trat, "control": ctrl, "motivo": motivo})
                continue
            familia.append({"estrato": est, "tratamiento": nombre(trat), "control": nombre(ctrl)})
    return familia, excluidos


# ---------------------------------------------------------------------------
# Tablas de lectura (R8)
# ---------------------------------------------------------------------------

def factibilidad(filas, puntos, campana=None):
    """R8: por estrato, brazo y punto de control t, la tasa de factibilidad con lecturas certificadas (revisión 3.5:
    una lectura posterior a t_cert no entra y se cuenta en `n_afectadas_32b`) y, sobre todas las corridas, con la regla
    del aborto (`factible_certificada_en`, falla cerrada)."""
    grupos = defaultdict(list)
    for f in filas:
        grupos[(estrato(f["instancia"]), f["metodo"])].append(f)
    salida = []
    for (est, brazo), fs in sorted(grupos.items()):
        for t in puntos:
            certificadas = [f for f in fs if certificada_en(f, t)]
            factibles = sum(costo_en(f, t) is not None for f in certificadas)
            cerrada = sum(factible_certificada_en(f, t) for f in fs)
            salida.append({"campana": campana, "estrato": est, "brazo": brazo, "t": t, "n_corridas": len(fs),
                           "n": len(certificadas), "factibles": factibles,
                           "tasa": factibles / len(certificadas) if certificadas else None,
                           "n_afectadas_32b": len(fs) - len(certificadas),
                           "factibles_falla_cerrada": cerrada, "tasa_falla_cerrada": cerrada / len(fs)})
    return salida


def _puntos(campana):
    plan = campana.get("plan") or {}
    return list(plan.get("puntos_control") or PUNTOS_POR_BANCO.get(plan.get("banco"), PUNTOS_POR_BANCO["olist"]))


def factibilidad_campanas(campanas):
    """`factibilidad` de cada campaña con sus propios puntos de control (los del plan o, si faltan, los del banco)."""
    return [r for c in campanas for r in factibilidad(c["filas"], _puntos(c), campana=_nombre_campana(c))]


def corridas_penalizacion(campanas, punto=PUNTO_FACTIBILIDAD_S):
    """R8: una fila por corrida de HGS-def (los dos niveles) del piloto de penalización, con la primera solución
    factible, la factibilidad a 6 y a 20 s, `cerca_del_limite` (|primera factible - 6| < 1 s: su factibilidad a 6 s
    podría cambiar con el ruido de reloj), t_cert y la marca de condiciones de su bloque (`marcado`: None si la campaña
    no trae marcas o el bloque no figura en ellas). Es una tabla de lectura: no decide nada."""
    salida = []
    for c in campanas:
        marcas = _marcas_por_bloque(c.get("marcas"))
        for f in c["filas"]:
            if f["metodo"] not in NIVELES:
                continue
            eventos = (f.get("detalle") or {}).get("mejor_factible") or []
            primera = float(eventos[0]["segundos"]) if eventos else None
            bloque = _bloque(f)
            marca = marcas.get(bloque) if marcas is not None else None
            motivos = list((marca or {}).get("marcar") or [])
            salida.append({
                "campana": _nombre_campana(c), "estrato": estrato(f["instancia"]), "instancia": f["instancia"],
                "replica": _replica(f), "brazo": f["metodo"], "nivel": NOMBRE_NIVEL[f["metodo"]],
                "primera_factible_s": primera, "factible_6s": costo_en(f, punto) is not None,
                "certificada_6s": certificada_en(f, punto), "factible_20s": costo_en(f, PUNTO_COSTO_S) is not None,
                "t_cert": _t_cert(f),
                "cerca_del_limite": primera is not None and abs(primera - punto) < CERCA_DEL_LIMITE_S,
                "bloque": bloque, "marcado": None if marca is None else bool(motivos), "motivos_marca": motivos})
    return sorted(salida, key=lambda r: (r["estrato"], r["instancia"], r["brazo"], r["replica"] or 0))


# ---------------------------------------------------------------------------
# Salidas
# ---------------------------------------------------------------------------

def decisiones_por_piloto(*, campanas_calibracion, campanas_penalizacion, campanas_dbscan, campanas_fidelidad,
                          nivel_penalizacion=None):
    """Decisiones y tablas de G2 con cada piloto por separado (lo que usa el orquestador, `componer_decisiones`).

    El piloto de DBSCAN se lee con el HGS-DB8 del nivel (`nivel_penalizacion` o el que elige el piloto de
    penalización; registro c3). `eventos_32b` y `desbordes` cubren las corridas de todos los pilotos, cada campaña una
    sola vez."""
    filas_penal, filas_fid = _filas(campanas_penalizacion), _filas(campanas_fidelidad)
    penal = decidir_penalizacion(filas_penal)
    nivel = nivel_penalizacion or ("calibrada" if penal.get("brazo_elegido") == "hgs+cal" else "20")
    iteraciones = iteraciones_acs(filas_fid)
    distintas = list({id(c): c for c in [*campanas_penalizacion, *campanas_dbscan, *campanas_fidelidad]}.values())
    filas_32b = _filas(distintas)
    resultado = {
        "penalizacion_olist": penal,
        "penalizacion_olist_sp100_descriptivo": decidir_penalizacion(filas_penal, "sp-100"),
        "factibilidad_penalizacion": factibilidad_campanas(campanas_penalizacion),
        "corridas_penalizacion": corridas_penalizacion(campanas_penalizacion),
        "factor_dbscan": decidir_factor_dbscan(campanas_dbscan, brazo=brazo_dbscan(nivel)),
        "fidelidad": fidelidad(filas_fid),
        "fidelidad_cvrplib_por_instancia": fidelidad_cvrplib_por_instancia(filas_fid),
        "factibilidad_fidelidad": factibilidad_campanas(campanas_fidelidad),
        "eventos_32b": eventos_32b(filas_32b),
        "desbordes": desbordes(filas_32b),
        "iteraciones_acs": iteraciones,
        "calibracion": resumen_calibracion(campanas_calibracion),
    }
    if penal.get("estado") == "decidido":
        familia, excluidos = familia_primaria_sugerida(penal, iteraciones)
        resultado["familia_primaria"] = familia
        resultado["contrastes_acs_a_secundarios"] = excluidos
    return resultado


def decisiones(campanas):
    """Camino de la línea de comandos: cada parte usa todas las campañas dadas."""
    return decisiones_por_piloto(campanas_calibracion=campanas, campanas_penalizacion=campanas,
                                 campanas_dbscan=campanas, campanas_fidelidad=campanas)


def _fmt(x, d=3):
    if x is None:
        return ""
    if isinstance(x, float):
        return f"{x:.{d}f}"
    return str(x)


def _tabla(filas, columnas):
    lineas = ["| " + " | ".join(columnas) + " |", "|" + "|".join("---" for _ in columnas) + "|"]
    lineas += ["| " + " | ".join(_fmt(f.get(c)) for c in columnas) + " |" for f in filas]
    return "\n".join(lineas)


def _lista_puntos(puntos):
    textos = [f"{float(p):g}" for p in puntos]
    return textos[0] if len(textos) == 1 else ", ".join(textos[:-1]) + " y " + textos[-1]


def _informe_penalizacion(res):
    p = res["penalizacion_olist"]
    L = ["## 1. Nivel de penalización de Olist", ""]
    if p["estado"] != "decidido":
        return L + ["Sin datos para decidir.", ""]
    t6, t20, f20 = p["tasa_factible_6s"], p["tasa_factible_20s"], p["factibles_20s"]
    L += [f"- Estrato de decisión: {p['estrato']} (validación), {p['n_pares']} instancias con ambos niveles y lecturas "
          f"de 6 s certificadas ({p['n_pares_totales']} con ambos niveles).",
          f"- Factibilidad a 6 s: nivel 20 = {t6['hgs']:.3f}; calibrado = {t6['hgs+cal']:.3f} "
          f"(diferencia {p['diferencia_puntos']:.1f} puntos)."]
    if p["empate_solo_exacto"]:
        L.append(f"- Nota (I10): con {p['n_pares']} instancias, una instancia vale {p['resolucion_puntos']:.2f} puntos, "
                 f"así que la tolerancia de {EMPATE_FACTIBILIDAD_PUNTOS:g} puntos equivale al empate exacto (la misma "
                 "cantidad de instancias factibles a 6 s con los dos niveles).")
    L += [f"- Regla de 6 s: {p['regla_6s']} (elige `{p['brazo_regla_6s']}`).",
          f"- Costo medio a 20 s en el subconjunto común factible y certificado ({p['n_comun_factible_20s']} "
          f"instancias): nivel 20 = {_fmt(p['costo_medio_20s']['hgs'])}; calibrado = "
          f"{_fmt(p['costo_medio_20s']['hgs+cal'])}.",
          f"- Factibilidad a 20 s con la regla del aborto `hgs_def_infactible_a_20s` (falla cerrada: una corrida cuenta "
          "como factible solo con una solución de la traza a más tardar en min(20 s, t_cert)): nivel 20 = "
          f"{_fmt(t20['hgs'])} ({f20['hgs']['factibles']} de {f20['hgs']['n']}); calibrado = {_fmt(t20['hgs+cal'])} "
          f"({f20['hgs+cal']['factibles']} de {f20['hgs+cal']['n']}). Mínimo: {p['umbral_factible_20s']:.2f}.",
          "- Regla de 20 s (I10): si el nivel elegido a 6 s queda bajo el mínimo y el otro no, gana el otro; si ninguno "
          "llega, es `hgs_def_infactible_a_20s`: un aborto hasta la enmienda c10.23, que lo pasa a advertencia."]
    if p["regla_aplicada"] == REGLA_CAMBIO_20S:
        L.append(f"- **Cambio por factibilidad a 20 s**: `{p['brazo_regla_6s']}` no llega al mínimo y "
                 f"`{p['brazo_elegido']}` sí.")
    if p["ninguno_factible_20s"]:
        L.append("- **Ninguno de los dos niveles llega al mínimo a 20 s** (`hgs_def_infactible_a_20s`): desde la "
                 "enmienda c10.23 es una advertencia y sigue el nivel de la regla de 6 s.")
    if p["n_excluidas_32b"]:
        L.append(f"- Instancias fuera de alguna lectura por un evento de 32 bits (lecturas posteriores a t_cert, "
                 f"revisión 3.5): {p['n_excluidas_32b']}: "
                 + ", ".join(f"{e['instancia']} ({_lista_puntos(e['lecturas_s'])} s)" for e in p["excluidas_32b"])
                 + ".")
    L += [f"- Regla aplicada: {p['regla_aplicada']}.",
          f"- **Nivel elegido: {p['nivel_elegido']}** (brazo de HGS-def: `{p['brazo_elegido']}`).", ""]
    filas = res.get("factibilidad_penalizacion") or []
    if filas:
        puntos = sorted({r["t"] for r in filas})
        L += [f"### 1.1 Factibilidad a {_lista_puntos(puntos)} s por nivel y estrato", "",
              "tasa: con lecturas certificadas (una lectura posterior a t_cert no entra y se cuenta en n_afectadas_32b). "
              "tasa_falla_cerrada: con la regla del aborto, sobre todas las corridas; la de SP-500 a 20 s es la del "
              "cambio de nivel del paso 2 y la del aborto del paso 6.", "",
              _tabla([{**r, "nivel": NOMBRE_NIVEL.get(r["brazo"], "")} for r in filas],
                     ["estrato", "nivel", "brazo", "t", "n_corridas", "n", "factibles", "tasa", "n_afectadas_32b",
                      "factibles_falla_cerrada", "tasa_falla_cerrada"]), ""]
    corridas = res.get("corridas_penalizacion") or []
    if corridas:
        cerca = Counter((r["estrato"], r["nivel"]) for r in corridas if r["cerca_del_limite"])
        marcadas = sum(bool(r["marcado"]) for r in corridas)
        L += ["### 1.2 Corridas del piloto de penalización", "",
              f"Primera solución factible de cada corrida. cerca_del_limite: a menos de {CERCA_DEL_LIMITE_S:g} s de los "
              f"{PUNTO_FACTIBILIDAD_S:g} s de la regla, así que su factibilidad a 6 s podría cambiar con el ruido de "
              "reloj. marcado: el bloque tiene una marca de condiciones de la máquina (I5; vacío si la campaña no trae "
              "marcas_condiciones.json o el bloque no figura). Es una tabla de lectura: no decide nada.", "",
              "Corridas cerca del límite: " + (", ".join(f"{e} nivel {n}: {k}" for (e, n), k in sorted(cerca.items()))
                                               or "ninguna") + f". Corridas en bloques marcados: {marcadas}.", "",
              _tabla(corridas, ["estrato", "instancia", "nivel", "primera_factible_s", "factible_6s", "factible_20s",
                                "cerca_del_limite", "t_cert", "marcado"]), ""]
    return L


def _informe_dbscan(res):
    d = res["factor_dbscan"]
    L = ["## 2. Factor de DBSCAN", ""]
    if d["estado"] != "decidido":
        return L + ["Sin datos para decidir.", ""]
    L += [f"Brazo `{d['brazo']}` en {d['estrato']} (validación) a 6 s, {d['n_instancias']} instancias. Exceso relativo "
          "sobre el mejor costo observado por instancia entre los factores; una corrida sin solución factible a 6 s "
          f"cuenta {EXCESO_INFACTIBLE_PP:g} pp.", "",
          _tabla(d["tabla"], ["factor", "n", "infactibles_a_6s", "exceso_medio_pp", "mediana_ips", "mediana_ips_ga",
                              "bloques", "bloques_marcados"]), "",
          f"**Factor elegido: {d['factor_elegido']:g}**. Regla: {d['regla']}.", "",
          "mediana_ips: iteraciones por segundo de las corridas de HGS-DB8 (iteraciones / segundos, como en bloque.json); "
          "mediana_ips_ga: solo las del GA (desde inicio_hgs_s). Con los bloques marcados, sirven para leer si los "
          "pilotos de cada factor corrieron en condiciones parecidas (R8); no deciden nada.", ""]
    if d.get("extremo_de_la_rejilla"):
        L += [f"Nota (I10): el factor elegido ({d['factor_elegido']:g}) es un extremo de la rejilla; se acepta sin "
              "ampliarla.", ""]
    if d.get("n_excluidas_32b"):
        L += [f"Instancias fuera por una lectura de 6 s sin certificar (revisión 3.5): {d['n_excluidas_32b']}: "
              + ", ".join(f"{e['instancia']} (factores {', '.join(f'{x:g}' for x in e['factores'])})"
                          for e in d["excluidas_32b"]) + ".", ""]
    if d["candidatos_faltantes"]:
        L += [f"Aviso: faltan los factores {d['candidatos_faltantes']}.", ""]
    return L


def _informe_fidelidad(res):
    L = ["## 3. Fidelidad de las semillas", "",
         "Umbral de entrega: al menos 90 % de corridas con una semilla factible. Por debajo, el contraste sigue en la "
         "familia primaria (intención de tratar), se etiqueta \"entrega parcial\" y se publica el análisis por "
         "protocolo. Cuenta todas las corridas, también las que tuvieron un evento de 32 bits, porque las semillas se "
         "construyen antes del GA (revisión 3.5).", "",
         f"t_sem es descriptivo (I10): una mediana del tiempo propio de las semillas mayor que {UMBRAL_SEMILLA_S:g} s "
         "(mediana_supera_1s) se informa y no cambia brazos ni reglas.", ""]
    L += [_tabla(res["fidelidad"], ["estrato", "brazo", "n", "tasa_inyeccion", "tasa_semilla_factible",
                                    "entrega_parcial", "mediana_segundos_semillas", "p90_segundos_semillas",
                                    "mediana_supera_1s"]), ""]
    for f in res["fidelidad"]:
        if f["rondas_reparacion"]:
            L.append(f"- Rondas de reparación en {f['estrato']} {f['brazo']}: {f['rondas_reparacion']}")
        if f["inyeccion_incompleta_hgs"]:
            L.append(f"- ERROR: {f['estrato']} {f['brazo']} es HGS y no inyectó en el 100 % de las corridas.")
    L += ["", "### 3.1 Semillas: brecha, semillas factibles, exceso de carga y DBSCAN", "",
          "Brecha de la mejor semilla factible frente a la referencia de su instancia (el menor costo factible a 20 s "
          "de todas las corridas del piloto, con la matriz de evaluación), semillas construidas y factibles por "
          "corrida, exceso de carga de las semillas antes y después de reparar y, en DBSCAN, n_grupos y n_ruido "
          "(sección 6.8 del protocolo, R17).", "",
          _tabla(res["fidelidad"], ["estrato", "brazo", "n", "n_brecha_semilla", "brecha_semilla_mediana",
                                    "brecha_semilla_p10", "brecha_semilla_p90", "semillas_media",
                                    "semillas_factibles_media", "exceso_antes_mediana", "exceso_antes_max",
                                    "exceso_despues_mediana", "exceso_despues_max", "n_grupos_mediana",
                                    "n_grupos_min", "n_grupos_max", "n_ruido_mediana", "n_ruido_max"]), ""]
    por_instancia = res.get("fidelidad_cvrplib_por_instancia") or []
    if por_instancia:
        L += ["### 3.2 CVRPLIB por instancia", "",
              "El estrato X junta las instancias de CVRPLIB; esta tabla las separa (R17).", "",
              _tabla(por_instancia, ["instancia", "brazo", "n", "tasa_inyeccion", "tasa_semilla_factible",
                                     "entrega_parcial", "mediana_segundos_semillas", "brecha_semilla_mediana",
                                     "semillas_factibles_media", "exceso_antes_max", "exceso_despues_max"]), ""]
    factibilidad_fid = res.get("factibilidad_fidelidad") or []
    if factibilidad_fid:
        L += ["### 3.3 Factibilidad por brazo en el piloto de fidelidad", "",
              "Con lecturas certificadas y con la regla del aborto (tasa_falla_cerrada), en los puntos de control de "
              "cada campaña.", "",
              _tabla(factibilidad_fid, ["campana", "estrato", "brazo", "t", "n_corridas", "n", "factibles", "tasa",
                                        "n_afectadas_32b", "tasa_falla_cerrada"]), ""]
    eventos = res.get("eventos_32b") or []
    lista = res.get("desbordes") or []
    L += ["### 3.4 Aritmética de 32 bits", "",
          "Revisión 3.5 (sección 12 del protocolo): por estrato y brazo, las corridas con registro de 32 bits (HGS de la "
          "v3 y ACS sembrado), las que tuvieron un evento de SREX o de población o una activación de R1 o R2, el menor "
          "t_cert, la penalización máxima aplicada (en ACS sembrado, la de la reparación de su semilla), los márgenes "
          "máximos q y las corridas certificadas por cotas (penalización máxima <= P_abs: ningún costo puede envolver). "
          "Los eventos de SREX y las activaciones no abortan G2 ni deciden nada; un evento de población aborta G2 en "
          "cualquier brazo.", ""]
    if not lista and not any(e["con_srex"] or e["con_poblacion"] or e["con_r1"] or e["con_r2"] for e in eventos):
        L += [FRASE_SIN_EVENTOS_32B, ""]
    L += [_tabla(eventos, ["estrato", "brazo", "n", "con_srex", "con_poblacion", "con_r1", "con_r2", "t_cert_min",
                           "penalizacion_max", "q_max_poblacion", "q_max_srex", "certificadas_por_cotas"]), ""]
    if lista:
        L += [f"Corridas con evento de población ({len(lista)}): {', '.join(lista)}.", ""]
    return L


def _informe_acs(res):
    L = ["## 4. Colonias de ACS-def a los 6 s", "",
         "Rigen las colonias medidas: las colonias completas a los 6 s según la última muestra de progreso de cada "
         "corrida con segundos <= 6 (I3). Una corrida sin progreso usa la estimación con ritmo constante (colonias "
         "totales por 6 y dividido entre los segundos transcurridos); la estimación de todas las corridas se publica "
         "como dato descriptivo (mediana_estimada_6s) y fuente dice qué rigió. Las corridas válidas con 0 colonias "
         "cuentan como 0. Regla: si la mediana es menor que 5, los 4 contrastes de ACS pasan a secundarios en ese "
         "estrato; si un estrato primario no tiene filas válidas de ACS-def, también pasan (falla cerrada).", ""]
    L += [_tabla(res["iteraciones_acs"], ["estrato", "n", "fuente", "n_medidas", "n_estimadas", "n_cero_iteraciones",
                                          "mediana_iteraciones_6s", "mediana_medida_6s", "mediana_hormigas_6s",
                                          "mediana_estimada_6s", "acs_en_familia_primaria"]), ""]
    sin_datos = [e for e in ESTRATOS_PRIMARIOS
                 if motivo_exclusion_acs(res["iteraciones_acs"], e) == MOTIVO_SIN_DATOS_ACS]
    L += [f"- {e}: sin filas válidas de ACS-def; por la regla de falla cerrada, sus 4 contrastes de ACS pasan a "
          "secundarios." for e in sin_datos]
    if sin_datos:
        L += [""]
    return L


def informe(res):
    L = ["# Informe G2: decisiones de los pilotos de validación", "",
         "Generado por `analizar_piloto_g2.py` solo con datos de validación: las reglas son las del protocolo v3.5.", ""]
    L += _informe_penalizacion(res)
    L += _informe_dbscan(res)
    L += _informe_fidelidad(res)
    L += _informe_acs(res)
    L += ["## 5. Calibración de procesos paralelos", ""]
    for c in res["calibracion"]:
        L.append(f"- {c['banco']}: P = {c['P_elegido']} (regla {c['regla']}, {len(c['instancias'] or [])} instancias, "
                 f"{c['segundos']} s). Pérdida media por P: {c['perdida_media_por_P']}")
    L += [""]
    if "familia_primaria" in res:
        excluidos = res["contrastes_acs_a_secundarios"]
        L += ["## 6. Familia primaria que se escribe en el plan", "",
              f"Contrastes: {len(res['familia_primaria'])}. Pasan a secundarios por la regla de ACS: "
              f"{len(excluidos)}.", ""]
        if excluidos:
            L += [f"Motivos: `{MOTIVO_POCAS_ITERACIONES}` (mediana menor que 5) y `{MOTIVO_SIN_DATOS_ACS}` (estrato "
                  "primario sin filas válidas de ACS-def).", "",
                  _tabla(excluidos, ["estrato", "tratamiento", "control", "motivo"]), ""]
    return "\n".join(L).replace("\u2014", ",").replace("\u2013", "-")


def analizar(raices, salida):
    campanas = [cargar_campana(r) for r in raices]
    res = decisiones(campanas)
    salida = Path(salida)
    salida.mkdir(parents=True, exist_ok=True)
    (salida / "decisiones_g2.json").write_text(json.dumps(res, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (salida / "INFORME_G2.md").write_text(informe(res), encoding="utf-8")
    return res


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--campanas", nargs="+", required=True, type=Path, help="carpetas de campaña de los pilotos")
    p.add_argument("--salida", required=True, type=Path)
    a = p.parse_args(argv)
    analizar(a.campanas, a.salida)
    print(f"Decisiones de G2 escritas en {a.salida}")


if __name__ == "__main__":
    main()

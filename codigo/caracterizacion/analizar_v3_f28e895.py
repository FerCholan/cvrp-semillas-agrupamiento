"""Análisis v3: puntos de control, HGS-tiempo, integral primal, contrastes, factibilidad y reproducibilidad.

La unidad estadística es la instancia (CVRPLIB: media de las réplicas; Olist: una corrida).
Todas las salidas son deterministas: remuestreos y permutaciones usan semillas derivadas de claves.
"""
from __future__ import annotations

import argparse
import csv
import functools
import itertools
import json
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path

import numpy as np
from scipy import stats

ROOT = Path(__file__).resolve().parent

DELTA = {"olist": 0.5, "cvrplib": 0.1}          # márgenes de relevancia práctica (pp), protocolo sección 3
BANDA_RELOJ = {"hgs": 0.2, "acs": 0.8, "cw": 0.0}  # sensibilidad al ruido de reloj (s), protocolo sección 8
TECHO_BRECHA = 100.0                            # g(t) truncada en 100 %
PENALIZACION_INFACTIBLE = 100.0                 # pp sobre el máximo observado del estrato
PRESUPUESTO_S = 20.0
OBJETIVOS_TTT = (1.0, 0.5)
INTEGRALES = {"olist": (6.0, 20.0), "cvrplib": (8.0, 20.0)}
PUNTO_FOCAL = {"olist": 6.0, "cvrplib": 8.0}
ESTRATOS_PRIMARIOS = ("sp-100", "sp-500")
ALFA = 0.05
REMUESTREOS = 10000
REMUESTREOS_SENSIBILIDAD = 2000
PERMUTACIONES_MC = 100000
EXACTO_HASTA = 20
TOLERANCIA = 1e-9
UMBRAL_FALTANTES = 0.05                         # protocolo 11.2.8: más de 5 % de pares faltantes detiene el análisis
UMBRAL_ENTREGA = 0.90                           # protocolo 6.8: corridas con al menos una semilla factible
PAREJAS_H2 = ("H1",)                            # en CVRPLIB, a 8 s o más, H1 se lee como H2 (no superioridad)
T_MINIMO_H2 = 8.0
ESQUEMA_PRIMARIO = [("km8-hgs", "hgs"), ("db8-hgs", "hgs"), ("km8-hgs", "rc8-hgs"), ("db8-hgs", "rc8-hgs"),
                    ("km1-acs", "acs"), ("db1-acs", "acs"), ("km1-acs", "rc1-acs"), ("db1-acs", "rc1-acs")]


class ParesIncompletos(ValueError):
    """Faltan más pares (instancia, réplica) de los que tolera el protocolo."""


class FamiliaPrimariaIncompleta(ValueError):
    """La familia primaria calculada no coincide con la declarada."""

# El prefijo rs solo existe como control RS8 de HGS (`rs8-hgs` y `rs8-hgs+cal`), como en piloto.METODOS_V3 y en
# semillas: la anticipación negativa rechaza rs1-hgs, rs8-acs y parecidos (L1). Los demás prefijos conservan su lectura
# laxa de siempre (el patrón acepta, por ejemplo, km8-acs o nn8-hgs, que piloto no define).
_PATRON_BRAZO = re.compile(r"^(?!rs(?!8-hgs))(?:(km|db|rc|nn|cw|rs)(1|8)-)?(hgs|acs)(\+cal)?$")
# Control RS8 (revisión 3.4): las 8 últimas soluciones aleatorias de PyVRP de la misma corrida, mejoradas y reparadas
# como KM8, DB8 y RC8. Es un control secundario: no entra en la familia primaria ni en las vistas de EARLI.
INIT_CONTROL_RS = "rs"


# ---------------------------------------------------------------------------
# Brazos, estratos y utilidades
# ---------------------------------------------------------------------------

def parsear_brazo(metodo):
    """Devuelve dict(meta, init, dosis, cal, base) de un nombre de brazo v3."""
    if metodo in ("clarke-wright", "clarke-wright-dirigido"):
        return {"meta": "cw", "init": None, "dosis": 0, "cal": False, "base": metodo}
    encontrado = _PATRON_BRAZO.match(metodo)
    if encontrado is None:
        raise ValueError(f"Brazo no reconocido: {metodo}")
    init, dosis, meta, cal = encontrado.groups()
    return {"meta": meta, "init": init, "dosis": int(dosis) if dosis else 0,
            "cal": cal is not None, "base": metodo.removesuffix("+cal")}


def es_control_rs(metodo):
    """True solo con el control RS8 real de cualquier nivel (`rs8-hgs` o `rs8-hgs+cal`); False con otro nombre.

    Exige HGS y dosis 8 por sí misma, sin depender del patrón (L1), porque de ella dependen las exenciones del control:
    su desborde no aborta G2 (solo se avisa) y no entra en las vistas de EARLI."""
    try:
        p = parsear_brazo(metodo)
    except ValueError:
        return False
    return (p["init"], p["meta"], p["dosis"]) == (INIT_CONTROL_RS, "hgs", 8)


def brazo_defecto(metodo):
    """HGS-def del brazo: `hgs` o `hgs+cal`; `acs` para ACS."""
    p = parsear_brazo(metodo)
    if p["meta"] == "hgs":
        return "hgs+cal" if p["cal"] else "hgs"
    return "acs" if p["meta"] == "acs" else None


def estrato_de(nombre):
    """`olist-sp-100-test-003` -> `sp-100`; `X-n120-k6` -> `X`; validación -> None."""
    m = re.match(r"^olist-(sp|rio)-(\d+)-(test|validation)-\d+$", nombre)
    if m:
        return f"{m.group(1)}-{m.group(2)}" if m.group(3) == "test" else None
    if re.match(r"^[A-Za-z]+-n\d+", nombre):
        return nombre.split("-")[0]
    return nombre


def _replica(fila):
    """Réplica de una fila: `replica`, si no `semilla_replica`, si no `semilla` (None si no hay ninguna)."""
    for clave in ("replica", "semilla_replica", "semilla"):
        valor = fila.get(clave)
        if valor is not None:
            return int(valor)
    return None


def sanear_texto(texto):
    """Reemplaza los caracteres U+2014 y U+2013 (no los dígitos que se parecen a sus códigos)."""
    return texto.replace("\u2014", ",").replace("\u2013", "-")


def banderas(p_decision, p_tost):
    """(significativo, equivalente), publicados por separado de la etiqueta de decisión."""
    return (p_decision is not None and p_decision < ALFA, p_tost is not None and p_tost < ALFA)


def etiqueta_h2(p_tost_inf, decision):
    """H2: no superioridad con la cola inferior del TOST (H0: mediana <= -delta)."""
    if decision == "mejora":
        return "superioridad"
    return "no superioridad" if p_tost_inf is not None and p_tost_inf < ALFA else "inconcluso"


def _rng(clave):
    return np.random.default_rng(int(sha256(clave.encode()).hexdigest()[:16], 16))


def _sha256_archivo(ruta):
    h = sha256()
    with open(ruta, "rb") as f:
        for bloque in iter(lambda: f.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


def _redondear(x, columna=""):
    if isinstance(x, float):
        if x != x:
            return None
        return repr(x) if columna.startswith("p_") else round(x, 6)
    return x


# ---------------------------------------------------------------------------
# Evaluación de rutas (rápida, con la matriz de evaluación)
# ---------------------------------------------------------------------------

def evaluar_rutas(inst, rutas):
    """(costo entero, costo con matriz de evaluación, lista de errores) sin recorrer en Python por arco."""
    errores = []
    n = len(inst.coords)
    if any(len(r) == 0 for r in rutas):
        errores.append("cobertura")
    visitas = np.fromiter((c for r in rutas for c in r), dtype=np.int64)
    if visitas.size and (visitas.min() < 1 or visitas.max() >= n):
        return None, None, ["fuera_de_rango"]
    if not np.array_equal(np.sort(visitas), np.arange(1, n)):
        if "cobertura" not in errores:
            errores.append("cobertura")
    demandas = np.asarray(inst.amounts)
    if any(int(demandas[np.asarray(r, dtype=np.int64)].sum()) > inst.capacity for r in rutas if r):
        errores.append("capacidad")
    if len(rutas) > inst.fleet:
        errores.append("flota")
    izq = np.fromiter((a for r in rutas for a in [0, *r]), dtype=np.int64)
    der = np.fromiter((b for r in rutas for b in [*r, 0]), dtype=np.int64)
    entera = int(np.asarray(inst.distances)[izq, der].sum())
    matriz = inst.distances if inst.eval_distances is None else inst.eval_distances
    return entera, float(np.asarray(matriz)[izq, der].sum()), errores


def brecha_de_costo(inst, costo_eval):
    return 100.0 * (costo_eval / inst.reference - 1.0)


# ---------------------------------------------------------------------------
# Corridas
# ---------------------------------------------------------------------------

@dataclass
class Corrida:
    banco: str
    estrato: str | None
    instancia: str
    replica: int
    metodo: str
    bloque: str | None = None
    worker: str | None = None
    valida: bool = True
    motivo: str = ""
    tiempos: np.ndarray = field(default_factory=lambda: np.zeros(0))
    brechas: np.ndarray = field(default_factory=lambda: np.zeros(0))
    vehiculos: np.ndarray = field(default_factory=lambda: np.zeros(0, dtype=int))
    t_prep: float = 0.0
    iteraciones: int | None = None
    segundos: float | None = None
    factible_final: bool = False
    brecha_final: float | None = None
    brecha_semillas: float | None = None
    semilla_inyectada: bool | None = None
    t_sem: float | None = None
    hay_semilla_factible: bool | None = None
    camino: str | None = None
    segundos_semillas: float | None = None
    segundos_inicializacion: float | None = None
    penalizacion_max: float | None = None
    n_semillas_factibles: int | None = None
    rondas_reparacion: list = field(default_factory=list)


def incumbente_en(corrida, t):
    """Índice del último evento con segundos <= t (incluye el evento de semilla) o -1."""
    return int(np.searchsorted(corrida.tiempos, t + 1e-12, side="right")) - 1


def brecha_en(corrida, t):
    i = incumbente_en(corrida, t)
    return None if i < 0 else float(corrida.brechas[i])


def vehiculos_en(corrida, t):
    i = incumbente_en(corrida, t)
    return None if i < 0 else int(corrida.vehiculos[i])


def brecha_hgs_tiempo(def_corrida, t_sem, t):
    """Incumbente de HGS-def en t - t_sem (None si no hay factible o t - t_sem < 0).

    `t_sem` es el tiempo propio de las semillas (`segundos_semillas`), no la preparación común (M1)."""
    if t - t_sem < 0:
        return None
    return brecha_en(def_corrida, t - t_sem)


def integral_primal(tiempos, brechas, T):
    """PI(T) = (1/T) * integral de g(t) en [0, T]; g truncada en 100 y 100 antes de la primera factible."""
    tiempos = np.asarray(tiempos, dtype=float)
    g = np.minimum(np.asarray(brechas, dtype=float), TECHO_BRECHA)
    area, previo, valor = 0.0, 0.0, TECHO_BRECHA
    for t, b in zip(tiempos, g):
        if t >= T:
            break
        area += valor * (t - previo)
        previo, valor = t, b
    area += valor * (T - previo)
    return area / T


def tiempo_hasta_objetivo(tiempos, brechas, objetivo, tope=PRESUPUESTO_S):
    """Primer instante con brecha <= objetivo; censurado a `tope`."""
    for t, b in zip(tiempos, brechas):
        if t > tope:
            break
        if b <= objetivo + 1e-12:
            return float(t), False
    return float(tope), True


def construir_corrida(fila, inst, banco, tolerancia_rel=1e-9):
    """Revalida una fila de soluciones.jsonl con la matriz de evaluación y arma la `Corrida`."""
    detalle = fila.get("detalle") or {}
    nombre = fila["instancia"]
    replica = _replica(fila)
    semillas_det = detalle.get("semillas") or []
    t_sem = detalle.get("segundos_semillas")
    if t_sem is None and semillas_det:
        t_sem = sum(float(s.get("segundos") or 0.0) for s in semillas_det)
    t_prep = float(detalle.get("segundos_preparacion") or 0.0)
    hay = detalle.get("hay_semilla_factible")
    if hay is None and semillas_det:
        hay = any(s.get("factible") for s in semillas_det)
    c = Corrida(
        banco=banco, estrato=estrato_de(nombre), instancia=nombre,
        replica=-1 if replica is None else replica,
        metodo=fila["metodo"], bloque=fila.get("bloque"), worker=fila.get("worker"),
        t_prep=t_prep, t_sem=None if t_sem is None else float(t_sem),
        iteraciones=fila.get("iteraciones"), segundos=fila.get("segundos"),
        semilla_inyectada=detalle.get("semilla_inyectada"), hay_semilla_factible=hay,
        camino=(semillas_det[0].get("camino") if semillas_det else None),
        segundos_semillas=None if detalle.get("segundos_semillas") is None else float(detalle["segundos_semillas"]),
        segundos_inicializacion=detalle.get("segundos_inicializacion"),
        penalizacion_max=detalle.get("penalizacion_max"),
        n_semillas_factibles=detalle.get("n_semillas_factibles"),
        rondas_reparacion=[s.get("rondas_reparacion") for s in semillas_det if s.get("rondas_reparacion") is not None],
    )
    if detalle.get("desborde_detectado"):
        c.valida, c.motivo = False, "desborde_detectado"
        return c
    if inst is None:
        c.valida, c.motivo = False, "instancia_no_disponible"
        return c
    if inst.reference is None:
        c.valida, c.motivo = False, "sin_referencia"
        return c
    problemas = []
    tiempos, brechas, vehiculos, costos = [], [], [], []
    anterior_t, anterior_c = -1.0, None
    for i, ev in enumerate(detalle.get("mejor_factible") or []):
        t = float(ev["segundos"])
        if t < anterior_t - 1e-12:
            problemas.append(f"evento_{i}_tiempo_no_monotono")
        anterior_t = t
        if ev.get("rutas") is not None:
            entero, evaluado, errores = evaluar_rutas(inst, ev["rutas"])
            if errores:
                problemas.append(f"evento_{i}_{'+'.join(errores)}")
                continue
            if entero != ev["costo"]:
                problemas.append(f"evento_{i}_costo_{entero}_vs_{ev['costo']}")
            brecha, veh = brecha_de_costo(inst, evaluado), len(ev["rutas"])
        else:
            brecha, veh = 100.0 * (ev["costo"] / (inst.scale * inst.reference) - 1.0), None
        if anterior_c is not None and ev["costo"] > anterior_c:
            problemas.append(f"evento_{i}_costo_no_decreciente")
        anterior_c = ev["costo"]
        tiempos.append(t)
        brechas.append(brecha)
        vehiculos.append(-1 if veh is None else veh)
        costos.append(ev["costo"])
    rutas = fila.get("rutas")
    if fila.get("factible") and rutas is not None:
        entero, evaluado, errores = evaluar_rutas(inst, rutas)
        if errores:
            problemas.append("final_" + "+".join(errores))
        else:
            if entero != fila.get("costo"):
                problemas.append(f"final_costo_{entero}_vs_{fila.get('costo')}")
            ce = fila.get("costo_eval")
            if ce is not None and abs(ce - evaluado) > tolerancia_rel * max(1.0, abs(evaluado)):
                problemas.append("final_costo_eval")
            c.factible_final = True
            c.brecha_final = brecha_de_costo(inst, evaluado)
            be = fila.get("brecha_eval_pct")
            if be is not None and abs(be - c.brecha_final) > 1e-4:
                problemas.append("final_brecha_eval")
            if costos and costos[-1] != fila.get("costo"):
                problemas.append("final_distinto_del_ultimo_evento")
    elif fila.get("factible"):
        problemas.append("final_sin_rutas")
    semillas = [s for s in semillas_det if s.get("factible")]
    if semillas and all("costo_eval" in s for s in semillas):
        c.brecha_semillas = 100.0 * (min(s["costo_eval"] for s in semillas) / inst.reference - 1.0)
    elif detalle.get("brecha_mejor_semilla_eval_pct") is not None:
        c.brecha_semillas = float(detalle["brecha_mejor_semilla_eval_pct"])
    elif semillas and all("costo_int" in s for s in semillas):
        c.brecha_semillas = 100.0 * (min(s["costo_int"] for s in semillas) / (inst.scale * inst.reference) - 1.0)
    if problemas:
        c.valida, c.motivo = False, ";".join(problemas[:5])
    c.tiempos = np.asarray(tiempos, dtype=float)
    c.brechas = np.asarray(brechas, dtype=float)
    c.vehiculos = np.asarray(vehiculos, dtype=int)
    return c


# ---------------------------------------------------------------------------
# Carga de campañas
# ---------------------------------------------------------------------------

def cargar_plan(raiz):
    return json.loads((Path(raiz) / "PLAN_V3.json").read_text(encoding="utf-8"))


def leer_jsonl(ruta):
    with open(ruta, encoding="utf-8") as f:
        return [json.loads(linea) for linea in f if linea.strip()]


def listar_soluciones_campana(raiz):
    return sorted((Path(raiz) / "bloques").glob("*/final/soluciones.jsonl"))


def crear_resolver(plan, raiz, datos_dir=None):
    """Devuelve `nombre -> Instance` según el banco del plan (con caché acotada)."""
    raiz = Path(raiz)
    if plan["banco"] == "cvrplib":
        sys.path.insert(0, str(ROOT))
        import piloto
        datos = Path(datos_dir) if datos_dir else piloto.DATA
        if datos.resolve() != Path(piloto.DATA).resolve():
            raise ValueError(f"--datos {datos} difiere de piloto.DATA: los .vrp se leen siempre de {piloto.DATA}")
        manifiesto = json.loads((datos / "procedencia.json").read_text(encoding="utf-8"))
        hashes = {r["file"]: r["sha256"] for r in manifiesto["archivos"]}

        @functools.lru_cache(maxsize=32)
        def cargar(nombre):
            return piloto.load_instance(nombre, hashes)
        return cargar
    sys.path.insert(0, str(ROOT))
    import olist_datos
    entradas = {}
    for e in plan["instancias"]:
        npz = Path(e["npz"])
        if not npz.is_absolute() and not npz.exists():
            npz = raiz / npz
        m = re.fullmatch(r"olist-(sp|rio)-(\d+)-(test|validation)", npz.stem)
        if m is None:
            raise ValueError(f"npz inesperado en el plan: {npz.name}")
        entradas[f"olist-{m.group(1)}-{m.group(2)}-{m.group(3)}-{int(e['problem_id']):03d}"] = (npz, int(e["problem_id"]))

    @functools.lru_cache(maxsize=16)
    def cargar_olist(nombre):
        npz, pid = entradas[nombre]
        return olist_datos.cargar_instancia_olist(npz, pid)
    return cargar_olist


def cargar_campanas(raices, resolver=None, datos_dir=None):
    """Lee los bloques `final/` de cada campaña. Devuelve (corridas, planes, archivos_leidos)."""
    corridas, planes, archivos, vistas = [], {}, [], set()
    for raiz in raices:
        raiz = Path(raiz)
        plan = cargar_plan(raiz)
        planes[str(raiz)] = plan
        archivos.append(raiz / "PLAN_V3.json")
        res = resolver or crear_resolver(plan, raiz, datos_dir)
        filas = []
        for ruta in listar_soluciones_campana(raiz):
            archivos.append(ruta)
            for fila in leer_jsonl(ruta):
                fila.setdefault("bloque", ruta.parent.parent.name)
                filas.append(fila)
        # Clarke-Wright no lleva semilla: pertenece a la primera réplica de su instancia.
        primera = {}
        if isinstance(plan.get("replicas"), dict):
            primera = {n: int(r[0]) for n, r in plan["replicas"].items() if r}
        for fila in filas:
            if fila["instancia"] in primera:
                continue
            r = _replica(fila)
            if r is not None:
                primera[fila["instancia"]] = min(r, primera.get(fila["instancia"], r))
        for fila in filas:
            if _replica(fila) is None:
                if fila["instancia"] not in primera:
                    raise ValueError(f"{fila['instancia']}/{fila['metodo']}: no hay réplica a la que asignar la fila")
                fila["semilla_replica"] = primera[fila["instancia"]]
        filas.sort(key=lambda f: (f["instancia"], f["metodo"], _replica(f)))
        for fila in filas:
            try:
                inst = res(fila["instancia"])
            except (KeyError, FileNotFoundError):  # instancia ausente: la corrida queda marcada; otro error se propaga
                inst = None
            c = construir_corrida(fila, inst, plan["banco"])
            clave = (plan["banco"], c.instancia, c.replica, c.metodo)
            if clave in vistas:
                c.valida, c.motivo = False, "duplicada"
            vistas.add(clave)
            corridas.append(c)
    return corridas, planes, archivos


# ---------------------------------------------------------------------------
# Estadística
# ---------------------------------------------------------------------------

def hodges_lehmann(d):
    d = np.asarray(d, dtype=float)
    i, j = np.triu_indices(len(d))
    return float(np.median((d[i] + d[j]) / 2.0))


def ic_bootstrap(d, estimador, repeticiones, clave, nivel=0.95):
    """IC percentil por remuestreo de instancias. `estimador` en {"media", "hl"}. Determinista por `clave`."""
    d = np.asarray(d, dtype=float)
    if len(d) == 0:
        return None
    rng = _rng(clave)
    idx = rng.integers(0, len(d), size=(repeticiones, len(d)))
    if estimador == "media":
        est = d[idx].mean(axis=1)
    else:
        i, j = np.triu_indices(len(d))
        est = np.empty(repeticiones)
        paso = max(1, 3_000_000 // max(1, len(i)))
        for s in range(0, repeticiones, paso):
            m = d[idx[s:s + paso]]
            est[s:s + paso] = np.median((m[:, i] + m[:, j]) / 2.0, axis=1)
    a = (1 - nivel) / 2
    return float(np.quantile(est, a)), float(np.quantile(est, 1 - a))


def _wilcoxon_permutacion_exacta(x, alternativa):
    """Wilcoxon con empates y n <= 13 por enumeración de los 2^n signos con rangos medios.

    Da el mismo p que `scipy.stats.wilcoxon(..., method=PermutationMethod())` (comprobado en las pruebas),
    pero vectorizado: la versión de scipy tarda cerca de 1 s por llamada con empates."""
    m = len(x)
    rangos = stats.rankdata(np.abs(x))
    signos = (np.arange(2 ** m)[:, None] >> np.arange(m)) & 1
    observado = rangos[x > 0].sum()
    nulo = signos @ rangos
    eps = 1e-12 * max(1.0, abs(observado))
    mayor, menor = float(np.mean(nulo >= observado - eps)), float(np.mean(nulo <= observado + eps))
    if alternativa == "greater":
        return mayor
    if alternativa == "less":
        return menor
    return min(1.0, 2 * min(mayor, menor))


def _wilcoxon_p(x, alternativa="two-sided"):
    x = np.asarray(x, dtype=float)
    # Los ceros se descartan antes de llamar a scipy (zero_method="wilcox" hace lo mismo). Con ceros presentes,
    # scipy 1.15 pasa de la prueba exacta a una de permutación lenta (n <= 13) o a la normal (n > 13).
    x = x[x != 0]
    if len(x) == 0:
        return 1.0
    if len(x) <= 13 and len(np.unique(np.abs(x))) < len(x):
        return _wilcoxon_permutacion_exacta(x, alternativa)
    return float(stats.wilcoxon(x, zero_method="wilcox", alternative=alternativa).pvalue)


def wilcoxon_bilateral(d):
    """(p, n no nulo) de Wilcoxon bilateral con zero_method="wilcox"."""
    d = np.asarray(d, dtype=float)
    return _wilcoxon_p(d), int(np.count_nonzero(d))


def p_cambio_signo(d, clave="signflip", exacto_hasta=EXACTO_HASTA, permutaciones=PERMUTACIONES_MC):
    """Permutación de signos sobre |suma|. Exacta si n no nulo <= 20, si no Monte Carlo con semilla fija.

    Devuelve (p, metodo)."""
    d = np.asarray(d, dtype=float)
    d = d[d != 0]
    if len(d) == 0:
        return 1.0, "exacta"
    observado = abs(float(d.sum()))
    umbral = observado - TOLERANCIA * max(1.0, observado)
    if len(d) <= exacto_hasta:
        sumas = np.zeros(1)
        for x in d:
            sumas = np.concatenate((sumas + x, sumas - x))
        return float(np.mean(np.abs(sumas) >= umbral)), "exacta"
    rng = _rng(clave)
    extremos, hecho, paso = 0, 0, 5000
    while hecho < permutaciones:
        k = min(paso, permutaciones - hecho)
        signos = rng.integers(0, 2, size=(k, len(d))) * 2 - 1
        extremos += int(np.sum(np.abs(signos @ d) >= umbral))
        hecho += k
    return (extremos + 1) / (permutaciones + 1), "monte_carlo"


def tost(d, delta):
    """TOST con +-delta mediante Wilcoxon desplazado. Devuelve (p_inferior, p_superior, p_tost).

    p_inferior contrasta H0: mediana <= -delta; p_superior, H0: mediana >= delta."""
    d = np.asarray(d, dtype=float)
    p_inf = _wilcoxon_p(d + delta, "greater")
    p_sup = _wilcoxon_p(d - delta, "less")
    return p_inf, p_sup, max(p_inf, p_sup)


def holm(valores):
    orden = sorted(range(len(valores)), key=lambda i: valores[i])
    ajustados, corriente = [None] * len(valores), 0.0
    for pos, i in enumerate(orden):
        corriente = max(corriente, min(1.0, (len(valores) - pos) * valores[i]))
        ajustados[i] = corriente
    return ajustados


def mcnemar_exacto(b, c):
    """p bilateral exacto sobre los pares discordantes (b: solo tratamiento factible; c: solo control)."""
    if b + c == 0:
        return 1.0
    return float(stats.binomtest(b, b + c, 0.5).pvalue)


def decidir(p_ajustado, ic, delta, p_tost):
    """Sección 11.2: mejora, empeora, sin efecto práctico o inconcluso (en ese orden de prioridad)."""
    if delta is None:
        return "descriptivo"
    if p_ajustado is not None and ic is not None and p_ajustado < ALFA and ic[1] < -delta:
        return "mejora"
    if p_ajustado is not None and ic is not None and p_ajustado < ALFA and ic[0] > delta:
        return "empeora"
    if p_tost is not None and p_tost < ALFA:
        return "sin efecto práctico"
    return "inconcluso"


def imputar_infactibles(valores, tope_estrato):
    """Reemplaza None por `tope_estrato + 100`. Devuelve (lista, n imputados)."""
    imputado = tope_estrato + PENALIZACION_INFACTIBLE
    salida = [imputado if v is None else v for v in valores]
    return salida, sum(v is None for v in valores)


def comparar_prefijo(nuevos, congelados):
    """Igualdad del prefijo común de costos de mejora."""
    k = min(len(nuevos), len(congelados))
    desacuerdo = next((i for i in range(k) if nuevos[i] != congelados[i]), None)
    return {"k_comun": k, "prefijo_igual": desacuerdo is None, "primer_desacuerdo": desacuerdo,
            "n_nuevo": len(nuevos), "n_congelado": len(congelados),
            "final_igual": list(nuevos) == list(congelados)}


# ---------------------------------------------------------------------------
# Tabla de puntos de control
# ---------------------------------------------------------------------------

def _banda(metodo, variante):
    base = metodo.split("[", 1)[1][:-1] if metodo.startswith("tiempo[") else metodo
    return variante * BANDA_RELOJ[parsear_brazo(base)["meta"]]


def construir_puntos(corridas, puntos_control, variantes=(0, -1, 1), presupuestos=None):
    """`puntos[(banco, estrato, brazo, t, variante)][(instancia, replica)] = (brecha|None, vehiculos|None)`.

    Incluye los brazos derivados `tiempo[<brazo>]` (HGS-tiempo) para los HGS sembrados. La banda de reloj
    nunca lleva la lectura más allá del presupuesto de la campaña (B5)."""
    presupuestos = presupuestos or {}
    validas = [c for c in corridas if c.valida and c.estrato is not None]
    por_clave = {(c.banco, c.instancia, c.replica, c.metodo): c for c in validas}
    puntos = defaultdict(dict)
    for c in validas:
        tope_t = presupuestos.get(c.banco, PRESUPUESTO_S)
        for t in puntos_control[c.banco]:
            for v in variantes:
                tv = min(t + _banda(c.metodo, v), tope_t)
                puntos[(c.banco, c.estrato, c.metodo, t, v)][(c.instancia, c.replica)] = (
                    brecha_en(c, tv), vehiculos_en(c, tv))
                p = parsear_brazo(c.metodo)
                if p["meta"] == "hgs" and p["dosis"] > 0:
                    ctrl = por_clave.get((c.banco, c.instancia, c.replica, brazo_defecto(c.metodo)))
                    if ctrl is not None:
                        tv2 = min(t + _banda("tiempo[" + c.metodo + "]", v), tope_t)
                        t_sem = c.t_sem if c.t_sem is not None else c.t_prep
                        puntos[(c.banco, c.estrato, f"tiempo[{c.metodo}]", t, v)][(c.instancia, c.replica)] = (
                            brecha_hgs_tiempo(ctrl, t_sem, tv2), None)
    return puntos


def topes_estrato(puntos):
    """Máxima brecha observada por (banco, estrato, t, variante), entre todos los brazos (solo descriptivo)."""
    topes = {}
    for (banco, estrato, _, t, v), datos in puntos.items():
        for brecha, _ in datos.values():
            if brecha is not None:
                clave = (banco, estrato, t, v)
                topes[clave] = max(topes.get(clave, -np.inf), brecha)
    return topes


def unidades_por_instancia(datos, tope):
    """{instancia: (media de brechas imputadas, n réplicas, n imputadas)}."""
    por_inst = defaultdict(list)
    for (inst, _), (brecha, _) in datos.items():
        por_inst[inst].append(brecha)
    salida = {}
    for inst, lista in por_inst.items():
        valores, n_imp = imputar_infactibles(lista, tope)
        salida[inst] = (float(np.mean(valores)), len(lista), n_imp)
    return salida


def tope_del_par(datos_c, datos_t):
    """Brecha máxima de los dos brazos del contraste sobre las corridas pareadas (M5)."""
    comunes = set(datos_c) & set(datos_t)
    valores = [d[k][0] for d in (datos_c, datos_t) for k in comunes if d[k][0] is not None]
    return max(valores) if valores else 0.0


def unidades_pareadas(datos_c, datos_t):
    """Unidades por instancia con las réplicas presentes en AMBOS brazos, imputadas con el máximo del par + 100."""
    comunes = set(datos_c) & set(datos_t)
    tope = tope_del_par({k: datos_c[k] for k in comunes}, {k: datos_t[k] for k in comunes})
    sub_c = {k: datos_c[k] for k in comunes}
    sub_t = {k: datos_t[k] for k in comunes}
    return unidades_por_instancia(sub_c, tope), unidades_por_instancia(sub_t, tope)


def imputadas_en_ambos(datos_c, datos_t):
    """Pares (instancia, réplica) comunes a los dos brazos sin solución factible en ninguno (S4, revisión 3.4).

    Es la misma unidad que `imputadas_trat` e `imputadas_ctrl`: en esos pares se imputan las dos brechas. Es solo
    descriptivo; no entra en ninguna prueba ni en ninguna etiqueta."""
    return sum(1 for k in set(datos_c) & set(datos_t) if datos_c[k][0] is None and datos_t[k][0] is None)


# ---------------------------------------------------------------------------
# Pares de contraste
# ---------------------------------------------------------------------------

def _niveles_hgs(brazos, sembrados=True):
    """Conjunto de niveles (`"20"`, `"calibrada"`) de los brazos HGS de la lista (solo los sembrados por defecto)."""
    niveles = set()
    for b in brazos:
        p = parsear_brazo(b)
        if p["meta"] == "hgs" and (p["dosis"] > 0 or not sembrados):
            niveles.add("calibrada" if p["cal"] else "20")
    return niveles


def nivel_de_brazos(brazos):
    """Nivel de penalización de HGS que indican los brazos de un plan: `"20"` o `"calibrada"`.

    Mandan los HGS sembrados: sin `+cal` es el 20 y con `+cal` el calibrado. Si hay sembrados de los dos niveles,
    o si no hay sembrados y el plan trae `hgs+cal`, se conserva la preferencia histórica por el calibrado."""
    niveles = _niveles_hgs(brazos)
    if niveles == {"20"}:
        return "20"
    if niveles:
        return "calibrada"
    return "calibrada" if "hgs+cal" in brazos else "20"


def nivel_penalizacion(plan):
    """Nivel principal de HGS de un plan de Olist (F1, revisión 3.4).

    Sale de los brazos HGS de la `familia_primaria` declarada, que G2 escribe con el nivel elegido y que queda
    congelada en el plan. Falla si la familia mezcla niveles o contradice el nivel único de los HGS sembrados. Sin
    familia, o si la familia no tiene HGS, se usa `nivel_de_brazos` sobre los brazos del plan."""
    brazos = list(plan.get("brazos") or [])
    de_familia = _niveles_hgs([b for f in plan.get("familia_primaria") or [] for b in (f["tratamiento"], f["control"])],
                              sembrados=False)
    if not de_familia:
        return nivel_de_brazos(brazos)
    if len(de_familia) > 1:
        raise FamiliaPrimariaIncompleta("la familia primaria mezcla brazos HGS de los dos niveles de penalización")
    nivel, sembrados = next(iter(de_familia)), _niveles_hgs(brazos)
    if len(sembrados) == 1 and sembrados != de_familia:
        raise FamiliaPrimariaIncompleta(f"la familia primaria usa el nivel {nivel} y los HGS sembrados del plan "
                                        f"son del nivel {next(iter(sembrados))}")
    return nivel


def nivel_olist(planes):
    """Nivel principal común de los planes de Olist; None si no hay planes de Olist. Falla si difieren."""
    niveles = {nivel_penalizacion(p) for p in planes.values() if p["banco"] == "olist"}
    if len(niveles) > 1:
        raise ValueError(f"los planes de Olist no comparten el nivel de penalización: {sorted(niveles)}")
    return next(iter(niveles), None)


def resolver_brazo(base, brazos, banco, nivel=None):
    """Nombre del brazo `base` en el plan. En Olist, los HGS llevan el nivel principal (`nivel`, o el que indiquen
    los brazos): `base+cal` con el calibrado y `base` con el 20. Si ese nombre no está en el plan devuelve None,
    sin caer al otro nivel (el HGS-def del otro nivel es solo un brazo de verificación)."""
    if banco == "olist" and parsear_brazo(base)["meta"] == "hgs":
        nombre = base + "+cal" if (nivel or nivel_de_brazos(brazos)) == "calibrada" else base
        return nombre if nombre in brazos else None
    return base if base in brazos else None


def pares_primarios(brazos, banco="olist", nivel=None):
    """Contrastes del protocolo 11.1 (8 por estrato; los estratos se aplican en el llamador).

    Los que no se pueden formar porque falta un brazo se omiten aquí; `familia_declarada` los exige."""
    pares = []
    for trat, ctrl in ESQUEMA_PRIMARIO:
        t, c = resolver_brazo(trat, brazos, banco, nivel), resolver_brazo(ctrl, brazos, banco, nivel)
        if t and c:
            pares.append({"trat": t, "ctrl": c, "familia": "primaria", "hipotesis": "H1"})
    return pares


def _nombre_instancia(spec):
    return spec if isinstance(spec, str) else spec["nombre"]


def familia_declarada(plan, brazos):
    """Conjunto {(estrato, tratamiento, control)} que el plan declara como familia primaria.

    Si el plan trae `familia_primaria` (lista de dicts), manda. Si no, es la de 11.1 para los estratos
    primarios que el plan contiene (16 con sp-100 y sp-500), con los HGS del nivel que indican los brazos del plan;
    falla si falta algún brazo de ese nivel."""
    if plan.get("familia_primaria") is not None:
        return {(f["estrato"], f["tratamiento"], f["control"]) for f in plan["familia_primaria"]}
    if plan["banco"] != "olist":
        return set()
    estratos = {estrato_de(_nombre_instancia(spec)) for spec in plan["instancias"]} & set(ESTRATOS_PRIMARIOS)
    declarada, faltan = set(), []
    nivel = nivel_de_brazos(brazos)
    for trat, ctrl in ESQUEMA_PRIMARIO:
        t, c = resolver_brazo(trat, brazos, plan["banco"], nivel), resolver_brazo(ctrl, brazos, plan["banco"], nivel)
        if not (t and c):
            faltan.append(f"{trat} vs {ctrl}")
            continue
        declarada.update((e, t, c) for e in estratos)
    if faltan and estratos:
        raise FamiliaPrimariaIncompleta("el plan no contiene los brazos de estos contrastes primarios: " + ", ".join(faltan))
    return declarada


def pares_secundarios(brazos):
    """Contrastes secundarios (sin ajuste) que se pueden formar con los brazos del plan.

    Control RS8 (revisión 3.4): KM8, DB8 y RC8 frente al RS8 de su mismo nivel (H1); RS8 frente a HGS-def (H1) y frente
    a HGS-tiempo[RS8] salen por las reglas generales. RS8 no tiene contraste de dosis (H3)."""
    brazos = list(brazos)
    candidatos = []
    for b in brazos:
        p = parsear_brazo(b)
        if p["meta"] == "cw":
            continue
        if p["meta"] == "hgs":
            if p["dosis"]:
                cal = "+cal" if p["cal"] else ""
                candidatos.append((b, brazo_defecto(b), "H1"))
                candidatos.append((b, f"tiempo[{b}]", "HGS-tiempo"))
                if p["init"] in ("km", "db", "nn", "cw"):
                    candidatos.append((b, f"rc{p['dosis']}-hgs" + cal, "H1"))
                if p["dosis"] == 8 and p["init"] in ("km", "db", "rc"):
                    candidatos.append((b, f"{INIT_CONTROL_RS}8-hgs" + cal, "H1"))
                if p["dosis"] == 8 and p["init"] != INIT_CONTROL_RS:
                    candidatos.append((b, f"{p['init']}1-hgs" + cal, "H3"))
            if p["cal"]:
                candidatos.append((b, b.removesuffix("+cal"), "H4"))
        else:
            if p["dosis"]:
                candidatos.append((b, "acs", "H5"))
                if p["init"] in ("km", "db"):
                    candidatos.append((b, "rc1-acs", "H5"))
    vistos, pares = set(), []
    for t, c, h in candidatos:
        base_c = c[7:-1] if c.startswith("tiempo[") else c
        if t in brazos and base_c in brazos and (t, c) not in vistos and t != c:
            vistos.add((t, c))
            pares.append({"trat": t, "ctrl": c, "familia": "secundaria", "hipotesis": h})
    return pares


# ---------------------------------------------------------------------------
# Contraste de un par
# ---------------------------------------------------------------------------

def contrastar(ctrl, trat, delta, clave, repeticiones=REMUESTREOS, con_ic_hl=True):
    """Contraste pareado por instancia. `ctrl` y `trat`: {instancia: valor}. Diferencia = trat - ctrl."""
    comunes = sorted(set(ctrl) & set(trat))
    d = np.array([trat[i] - ctrl[i] for i in comunes], dtype=float)
    n = len(d)
    r = {"n": n, "victorias": int(np.sum(d < -TOLERANCIA)), "empates": int(np.sum(np.abs(d) <= TOLERANCIA)),
         "derrotas": int(np.sum(d > TOLERANCIA))}
    if n == 0:
        return {**r, "dif_media": None, "ic_media_lo": None, "ic_media_hi": None, "hl": None,
                "ic_hl_lo": None, "ic_hl_hi": None, "n_no_nulos": 0, "p_wilcoxon": None, "p_signflip": None,
                "metodo_signflip": None, "p_tost_inf": None, "p_tost_sup": None, "p_tost": None}
    ic_m = ic_bootstrap(d, "media", repeticiones, clave + "|media")
    ic_h = ic_bootstrap(d, "hl", repeticiones, clave + "|hl") if con_ic_hl else None
    p_w, nn = wilcoxon_bilateral(d)
    p_s, met = p_cambio_signo(d, clave + "|signflip")
    if delta is not None:
        p_i, p_su, p_t = tost(d, delta)
    else:
        p_i = p_su = p_t = None
    return {**r, "dif_media": float(d.mean()), "ic_media_lo": ic_m[0], "ic_media_hi": ic_m[1],
            "hl": hodges_lehmann(d), "ic_hl_lo": ic_h[0] if ic_h else None, "ic_hl_hi": ic_h[1] if ic_h else None,
            "n_no_nulos": nn, "p_wilcoxon": p_w, "p_signflip": p_s, "metodo_signflip": met,
            "p_tost_inf": p_i, "p_tost_sup": p_su, "p_tost": p_t}


def _ic(fila):
    return None if fila.get("ic_hl_lo") is None else (fila["ic_hl_lo"], fila["ic_hl_hi"])


def _base_de(brazo):
    return brazo[7:-1] if brazo.startswith("tiempo[") else brazo


def planificados_desde_corridas(corridas):
    """{(banco, estrato): {(instancia, replica): {brazos}}} con TODAS las corridas leídas, válidas o no."""
    plan = defaultdict(lambda: defaultdict(set))
    for c in corridas:
        if c.estrato is not None:
            plan[(c.banco, c.estrato)][(c.instancia, c.replica)].add(c.metodo)
    return plan


def planificados_desde_planes(planes, corridas):
    """Une lo leído con los `bloques` de cada plan (un bloque es una instancia, una réplica y sus brazos)."""
    plan = planificados_desde_corridas(corridas)
    for p in planes.values():
        for b in p.get("bloques") or []:
            estrato = estrato_de(b["instancia"])
            if estrato is not None:
                plan[(p["banco"], estrato)][(b["instancia"], int(b["semilla"]))].update(b["brazos"])
    return plan


def _requeridos(par):
    req = {par["trat"], _base_de(par["ctrl"])}
    if par["ctrl"].startswith("tiempo["):
        req.add(brazo_defecto(_base_de(par["ctrl"])))
    return req


def _fila_de_contraste(banco, estrato, t, v, par, hipotesis, delta, res, uc, ut, ambos):
    """Fila de un contraste de brecha; `ambos` es `imputadas_en_ambos` sobre los mismos datos pareados."""
    comunes = set(uc) & set(ut)
    return {"banco": banco, "estrato": estrato, "metrica": f"gap@{t:g}", "t": t, "variante": v,
            "tratamiento": par["trat"], "control": par["ctrl"], "familia": par["familia"],
            "hipotesis": hipotesis, "delta": delta,
            "n_reps_trat": sum(ut[i][1] for i in comunes), "n_reps_ctrl": sum(uc[i][1] for i in comunes),
            "imputadas_trat": sum(ut[i][2] for i in comunes),
            "imputadas_ctrl": sum(uc[i][2] for i in comunes), "imputadas_ambos": ambos, **res}


def calcular_contrastes(puntos, corridas, plan_brazos, puntos_control, remuestreos=REMUESTREOS,
                        remuestreos_sens=REMUESTREOS_SENSIBILIDAD, familia=None, planificados=None,
                        umbral_faltantes=UMBRAL_FALTANTES, entrega=None, presupuestos=None, niveles=None):
    """Contrastes de brecha en cada punto de control (y variantes de reloj) y de PI/TTT. Devuelve lista de filas.

    Los pares son (instancia, réplica) completos; la imputación se hace por par de brazos (M5).
    `familia`: {(estrato, trat, ctrl)} declarada; sin ella, la de 11.1 para los estratos primarios presentes, con
    los HGS del nivel de `niveles` ({banco: "20" | "calibrada"}; si falta, el que indiquen los brazos del estrato).
    `entrega`: {(banco, estrato, brazo): proporción con semilla factible}, para el rótulo de entrega parcial."""
    planificados = planificados if planificados is not None else planificados_desde_corridas(corridas)
    entrega = entrega or {}
    niveles = niveles or {}
    filas = []
    claves_estrato = sorted({(b, e) for (b, e, *_r) in puntos})
    for banco, estrato in claves_estrato:
        brazos_presentes = {a for (b, e, a, *_r) in puntos if (b, e) == (banco, estrato)}
        for brazos_rep in planificados.get((banco, estrato), {}).values():
            brazos_presentes |= brazos_rep
        brazos_plan = [a for a in plan_brazos.get(banco, []) if a in brazos_presentes]
        secundarios = list(pares_secundarios(brazos_plan))
        delta = DELTA[banco]
        for t in puntos_control[banco]:
            pares = secundarios
            if banco == "olist" and t == PUNTO_FOCAL["olist"]:
                if familia is None:
                    primarios = (pares_primarios(brazos_plan, banco, niveles.get(banco))
                                 if estrato in ESTRATOS_PRIMARIOS else [])
                else:
                    primarios = [{"trat": tr, "ctrl": ct, "familia": "primaria", "hipotesis": "H1"}
                                 for (e, tr, ct) in sorted(familia) if e == estrato]
                marca = {(p["trat"], p["ctrl"]) for p in primarios}
                pares = primarios + [p for p in secundarios if (p["trat"], p["ctrl"]) not in marca]
            for par in pares:
                hip = par["hipotesis"]
                if banco == "cvrplib" and hip == "H1" and t >= T_MINIMO_H2:
                    hip = "H2"
                req = _requeridos(par)
                esperados = {k for k, brazos in planificados.get((banco, estrato), {}).items() if req <= brazos}
                for v in (0, -1, 1):
                    kc = (banco, estrato, par["ctrl"], t, v)
                    kt = (banco, estrato, par["trat"], t, v)
                    if (kc not in puntos or kt not in puntos) and not (v == 0 and esperados):
                        continue
                    dc, dt = puntos.get(kc, {}), puntos.get(kt, {})
                    completos = set(dc) & set(dt)
                    faltantes = esperados - completos
                    if v == 0 and esperados and len(faltantes) / len(esperados) > umbral_faltantes:
                        raise ParesIncompletos(
                            f"{banco} {estrato} {par['trat']} vs {par['ctrl']} a {t:g} s: faltan {len(faltantes)} de "
                            f"{len(esperados)} pares ({100 * len(faltantes) / len(esperados):.1f} %, "
                            f"umbral {100 * umbral_faltantes:g} %)")
                    uc, ut = unidades_pareadas(dc, dt)
                    clave = f"{banco}|{estrato}|gap@{t}|{par['trat']}|{par['ctrl']}|{v}"
                    res = contrastar({i: x[0] for i, x in uc.items()}, {i: x[0] for i, x in ut.items()}, delta,
                                     clave, remuestreos if v == 0 else remuestreos_sens, True)
                    fila = _fila_de_contraste(banco, estrato, t, v, par, hip, delta, res, uc, ut,
                                              imputadas_en_ambos(dc, dt))
                    fila.update(pares_planificados=len(esperados), pares_faltantes=len(faltantes))
                    if par["familia"] == "primaria":
                        tasa = entrega.get((banco, estrato, par["trat"]))
                        fila["entrega_tasa"] = tasa
                        fila["entrega_parcial"] = tasa is not None and tasa < UMBRAL_ENTREGA
                    filas.append(fila)
    filas.extend(_contrastes_integral_ttt(corridas, plan_brazos, remuestreos_sens, presupuestos))
    _aplicar_holm_y_decisiones(filas)
    return filas


def calcular_por_protocolo(puntos, corridas, filas, remuestreos=REMUESTREOS):
    """Versión por protocolo de los contrastes primarios de entrega parcial: solo corridas con semilla factible
    en el brazo sembrado, emparejadas con la misma (instancia, réplica) del control. Es secundaria y sin ajuste."""
    con_semilla = {(c.banco, c.instancia, c.replica, c.metodo) for c in corridas if c.hay_semilla_factible}
    salida = []
    for f in filas:
        if f["familia"] != "primaria" or f["variante"] != 0 or not f.get("entrega_parcial"):
            continue
        banco, estrato, t = f["banco"], f["estrato"], f["t"]
        dc = puntos.get((banco, estrato, f["control"], t, 0), {})
        dt = {k: x for k, x in puntos.get((banco, estrato, f["tratamiento"], t, 0), {}).items()
              if (banco, k[0], k[1], f["tratamiento"]) in con_semilla}
        uc, ut = unidades_pareadas(dc, dt)
        par = {"trat": f["tratamiento"], "ctrl": f["control"], "familia": "secundaria"}
        res = contrastar({i: x[0] for i, x in uc.items()}, {i: x[0] for i, x in ut.items()}, f["delta"],
                         f"{banco}|{estrato}|protocolo|gap@{t}|{f['tratamiento']}|{f['control']}", remuestreos, True)
        fila = _fila_de_contraste(banco, estrato, t, 0, par, "H1-protocolo", f["delta"], res, uc, ut,
                                  imputadas_en_ambos(dc, dt))
        fila["p_holm"], fila["m_familia"] = None, None
        fila["ajuste"] = "ninguno (por protocolo)"
        fila["decision"] = (decidir(fila["p_wilcoxon"], _ic(fila), f["delta"], fila["p_tost"])
                            if fila["p_wilcoxon"] is not None else "sin datos")
        fila["significativo"], fila["equivalente"] = banderas(fila["p_wilcoxon"], fila["p_tost"])
        fila["etiqueta"] = fila["decision"]
        fila["entrega_tasa"] = f.get("entrega_tasa")
        salida.append(fila)
    return salida


def _contrastes_integral_ttt(corridas, plan_brazos, repeticiones, presupuestos=None):
    """Contrastes secundarios de PI(T) y tiempo hasta objetivo (sin ajuste; sin margen declarado)."""
    validas = [c for c in corridas if c.valida and c.estrato is not None]
    metricas = {}
    for c in validas:
        for T in INTEGRALES[c.banco]:
            metricas.setdefault((c.banco, c.estrato, c.metodo, f"PI@{T:g}"), {})[(c.instancia, c.replica)] = \
                integral_primal(c.tiempos, c.brechas, T)
        for obj in OBJETIVOS_TTT:
            metricas.setdefault((c.banco, c.estrato, c.metodo, f"TTT@{obj:g}"), {})[(c.instancia, c.replica)] = \
                tiempo_hasta_objetivo(c.tiempos, c.brechas, obj, (presupuestos or {}).get(c.banco, PRESUPUESTO_S))[0]
    filas = []
    claves = sorted({(b, e, m) for (b, e, _, m) in metricas})
    for banco, estrato, metrica in claves:
        presentes = {a for (b, e, a, m) in metricas if (b, e, m) == (banco, estrato, metrica)}
        brazos = [a for a in plan_brazos.get(banco, []) if a in presentes]
        for par in pares_secundarios(brazos):
            if par["ctrl"].startswith("tiempo["):
                continue
            comunes = set(metricas[(banco, estrato, par["ctrl"], metrica)]) & set(
                metricas[(banco, estrato, par["trat"], metrica)])

            def por_inst(brazo):
                acum = defaultdict(list)
                for (inst, rep), x in metricas[(banco, estrato, brazo, metrica)].items():
                    if (inst, rep) in comunes:
                        acum[inst].append(x)
                return {i: float(np.mean(v)) for i, v in acum.items()}
            ct, tr = por_inst(par["ctrl"]), por_inst(par["trat"])
            clave = f"{banco}|{estrato}|{metrica}|{par['trat']}|{par['ctrl']}"
            res = contrastar(ct, tr, None, clave, repeticiones, True)
            filas.append({"banco": banco, "estrato": estrato, "metrica": metrica, "t": None, "variante": 0,
                          "tratamiento": par["trat"], "control": par["ctrl"], "familia": "secundaria",
                          "hipotesis": par["hipotesis"], "delta": None, "n_reps_trat": None, "n_reps_ctrl": None,
                          "imputadas_trat": None, "imputadas_ctrl": None, "imputadas_ambos": None, **res})
    return filas


def _aplicar_holm_y_decisiones(filas):
    """Holm GLOBAL sobre toda la familia primaria (por variante de reloj) y decisión según 11.2."""
    for v in (0, -1, 1):
        prim = [f for f in filas if f["familia"] == "primaria" and f["variante"] == v and f["p_wilcoxon"] is not None]
        ajustados = holm([f["p_wilcoxon"] for f in prim]) if prim else []
        for f, p in zip(prim, ajustados):
            f["p_holm"] = p
            f["m_familia"] = len(prim)
    for f in filas:
        f.setdefault("p_holm", None)
        f.setdefault("m_familia", None)
        p_dec = f["p_holm"] if f["familia"] == "primaria" else f["p_wilcoxon"]
        f["decision"] = decidir(p_dec, _ic(f), f["delta"], f["p_tost"]) if f["p_wilcoxon"] is not None else "sin datos"
        if f["p_wilcoxon"] is not None and f.get("hipotesis") == "H2":
            f["decision"] = etiqueta_h2(f["p_tost_inf"], f["decision"])
        f["significativo"], f["equivalente"] = banderas(p_dec, f["p_tost"]) if f["p_wilcoxon"] is not None else (None, None)
        f["ajuste"] = "Holm (global)" if f["familia"] == "primaria" else "ninguno (descriptivo)"
        f["etiqueta"] = f["decision"] + (" (entrega parcial)" if f.get("entrega_parcial") else "")
    base = {(f["banco"], f["estrato"], f["metrica"], f["tratamiento"], f["control"]): f
            for f in filas if f["variante"] == 0}
    for f in filas:
        if f["variante"] == 0:
            continue
        b = base.get((f["banco"], f["estrato"], f["metrica"], f["tratamiento"], f["control"]))
        if b is not None:
            b["decision_menos" if f["variante"] == -1 else "decision_mas"] = f["decision"]
    for b in base.values():
        if b["metrica"].startswith("gap@"):
            b.setdefault("decision_menos", "sin datos")
            b.setdefault("decision_mas", "sin datos")
            b["robusta"] = b["decision"] == b["decision_menos"] == b["decision_mas"]
        else:
            b["robusta"] = None


# ---------------------------------------------------------------------------
# Factibilidad (D6)
# ---------------------------------------------------------------------------

def tasas_factibilidad(puntos):
    filas = []
    for (banco, estrato, brazo, t, v), datos in sorted(puntos.items(), key=lambda kv: (kv[0][0], kv[0][1], kv[0][2], kv[0][3], kv[0][4])):
        if v != 0:
            continue
        n = len(datos)
        fact = sum(b is not None for b, _ in datos.values())
        filas.append({"banco": banco, "estrato": estrato, "brazo": brazo, "t": t, "n_corridas": n,
                      "n_factibles": fact, "tasa": fact / n if n else None})
    return filas


def contrastes_factibilidad(puntos, pares_por_estrato):
    """Factibilidad pareada por par de brazos (protocolo 11.2.5).

    Olist (una corrida por instancia): McNemar exacto. CVRPLIB: Wilcoxon sobre la diferencia de tasas de
    factibilidad POR INSTANCIA (la réplica no es la unidad)."""
    filas = []
    for (banco, estrato, t), pares in sorted(pares_por_estrato.items()):
        for par in pares:
            kc, kt = (banco, estrato, par["ctrl"], t, 0), (banco, estrato, par["trat"], t, 0)
            if kc not in puntos or kt not in puntos:
                continue
            comunes = sorted(set(puntos[kc]) & set(puntos[kt]))
            b = sum(puntos[kt][k][0] is not None and puntos[kc][k][0] is None for k in comunes)
            c = sum(puntos[kt][k][0] is None and puntos[kc][k][0] is not None for k in comunes)
            fila = {"banco": banco, "estrato": estrato, "brazo": f"{par['trat']} vs {par['ctrl']}", "t": t,
                    "n_corridas": len(comunes), "solo_tratamiento": b, "solo_control": c}
            if banco == "olist":
                fila.update(prueba="mcnemar_exacto", n_instancias=len({k[0] for k in comunes}),
                            p_factibilidad=mcnemar_exacto(b, c))
            else:
                tasas = defaultdict(lambda: [[], []])
                for k in comunes:
                    tasas[k[0]][0].append(puntos[kt][k][0] is not None)
                    tasas[k[0]][1].append(puntos[kc][k][0] is not None)
                dif = np.array([np.mean(a) - np.mean(b_) for a, b_ in tasas.values()], dtype=float)
                fila.update(prueba="wilcoxon_tasas_por_instancia", n_instancias=len(tasas),
                            p_factibilidad=_wilcoxon_p(dif), dif_tasa_media=float(dif.mean()) if len(dif) else None)
            fila["p_mcnemar"] = fila["p_factibilidad"] if banco == "olist" else None
            filas.append(fila)
    return filas


def medias_condicionales(puntos):
    """Media de brecha condicionada a la factibilidad, con su denominador (protocolo 11.2.7)."""
    filas = []
    for (banco, estrato, brazo, t, v), datos in sorted(puntos.items(), key=lambda kv: tuple(map(str, kv[0]))):
        if v != 0:
            continue
        valores = [b for b, _ in datos.values() if b is not None]
        filas.append({"banco": banco, "estrato": estrato, "brazo": brazo, "t": t, "n_corridas": len(datos),
                      "n_factibles": len(valores), "media_condicional_pct": float(np.mean(valores)) if valores else None})
    return filas


def vistas_earli(puntos, brazos_por_banco):
    """Las dos vistas de EARLI: brecha media en el subconjunto común factible y comparación jerárquica."""
    filas = []
    claves = sorted({(b, e, t) for (b, e, _, t, v) in puntos if v == 0})
    for banco, estrato, t in claves:
        brazos = [a for a in brazos_por_banco.get(banco, []) if (banco, estrato, a, t, 0) in puntos]
        if len(brazos) < 2:
            continue
        comunes = set.intersection(*[{k for k, (g, _) in puntos[(banco, estrato, a, t, 0)].items() if g is not None}
                                     for a in brazos])
        for a in brazos:
            datos = puntos[(banco, estrato, a, t, 0)]
            valores = [datos[k][0] for k in comunes]
            filas.append({"vista": "subconjunto_comun_factible", "banco": banco, "estrato": estrato, "t": t,
                          "brazo": a, "n_comun": len(comunes), "media_brecha_pct": float(np.mean(valores)) if valores else None})
        control = next((a for a in brazos if parsear_brazo(a)["dosis"] == 0 and parsear_brazo(a)["meta"] == "hgs"), None)
        if control is None:
            continue
        for a in brazos:
            if a == control:
                continue
            gan = emp = per = 0
            for k, (g_t, _) in puntos[(banco, estrato, a, t, 0)].items():
                g_c = puntos[(banco, estrato, control, t, 0)].get(k, (None, None))[0]
                if k not in puntos[(banco, estrato, control, t, 0)]:
                    continue
                if g_t is None and g_c is None:
                    emp += 1
                elif g_c is None:
                    gan += 1
                elif g_t is None:
                    per += 1
                elif g_t < g_c - TOLERANCIA:
                    gan += 1
                elif g_t > g_c + TOLERANCIA:
                    per += 1
                else:
                    emp += 1
            filas.append({"vista": "jerarquica_factibilidad_luego_costo", "banco": banco, "estrato": estrato, "t": t,
                          "brazo": f"{a} vs {control}", "victorias": gan, "empates": emp, "derrotas": per})
    return filas


def tasas_inyeccion(corridas):
    """Por (banco, estrato, brazo sembrado): inyección, semilla factible, camino y tiempo de las semillas (A2)."""
    grupos = defaultdict(list)
    for c in corridas:
        if c.estrato is None or c.hay_semilla_factible is None and c.semilla_inyectada is None:
            continue
        if parsear_brazo(c.metodo)["dosis"] == 0:
            continue
        grupos[(c.banco, c.estrato, c.metodo)].append(c)
    filas = []
    for (banco, estrato, brazo), cs in sorted(grupos.items()):
        tiempos = [c.segundos_semillas for c in cs if c.segundos_semillas is not None]
        caminos = Counter(c.camino for c in cs if c.camino)
        con = sum(bool(c.hay_semilla_factible) for c in cs)
        iny = sum(bool(c.semilla_inyectada) for c in cs)
        filas.append({
            "banco": banco, "estrato": estrato, "brazo": brazo, "n": len(cs), "inyectadas": iny,
            "tasa_inyeccion": iny / len(cs), "con_semilla_factible": con, "tasa_semilla_factible": con / len(cs),
            "camino_principal": caminos.most_common(1)[0][0] if caminos else None,
            "mediana_segundos_semillas": float(np.median(tiempos)) if tiempos else None,
            "p90_segundos_semillas": float(np.quantile(tiempos, 0.9)) if tiempos else None,
            "invalidas": sum(not c.valida for c in cs)})
    return filas


def tasas_de_entrega(filas_inyeccion):
    """{(banco, estrato, brazo): proporción con al menos una semilla factible} para el rótulo de entrega parcial."""
    return {(f["banco"], f["estrato"], f["brazo"]): f["tasa_semilla_factible"] for f in filas_inyeccion}


# ---------------------------------------------------------------------------
# Reproducibilidad (D7)
# ---------------------------------------------------------------------------

def leer_congelada(raiz):
    """Filas de `bloques/*/datos-*/20s/soluciones.jsonl` de la campaña congelada, solo HGS-def y ACS-def."""
    filas = []
    for ruta in sorted(Path(raiz).glob("bloques/*/datos-*/20s/soluciones.jsonl")):
        for f in leer_jsonl(ruta):
            if f["metodo"] in ("hgs", "acs"):
                filas.append(f)
    return filas


def reproducibilidad(filas_nuevas, filas_congeladas):
    """Compara, por (instancia, semilla, método), costos de mejora y razón de iteraciones por segundo."""
    congeladas = {(f["instancia"], int(f["semilla"]), f["metodo"]): f for f in filas_congeladas}
    pares = []
    for f in filas_nuevas:
        if f["metodo"] not in ("hgs", "acs"):
            continue
        clave = (f["instancia"], _replica(f), f["metodo"])
        antiguo = congeladas.get(clave)
        if antiguo is None:
            continue
        cn = [e["costo"] for e in f["detalle"].get("mejor_factible", [])]
        ca = [e["costo"] for e in antiguo["detalle"].get("mejor_factible", [])]
        comp = comparar_prefijo(cn, ca)
        ips_n = f["iteraciones"] / f["segundos"] if f.get("iteraciones") and f.get("segundos") else None
        ips_a = antiguo["iteraciones"] / antiguo["segundos"] if antiguo.get("iteraciones") and antiguo.get("segundos") else None
        pares.append({"tipo": "par", "instancia": clave[0], "replica": clave[1], "metodo": clave[2], **comp,
                      "iter_nuevo": f.get("iteraciones"), "iter_congelado": antiguo.get("iteraciones"),
                      "ips_nuevo": ips_n, "ips_congelado": ips_a,
                      "razon_ips": ips_n / ips_a if ips_n and ips_a else None})
    resumen = []
    for metodo in ("hgs", "acs"):
        sub = [p for p in pares if p["metodo"] == metodo]
        razones = [p["razon_ips"] for p in sub if p["razon_ips"] is not None]
        resumen.append({
            "tipo": "resumen", "instancia": "", "replica": "", "metodo": metodo, "n_pares": len(sub),
            "prefijo_igual": sum(p["prefijo_igual"] for p in sub), "final_igual": sum(p["final_igual"] for p in sub),
            "razon_ips": float(np.median(razones)) if razones else None,
            "razon_ips_p05": float(np.quantile(razones, 0.05)) if razones else None,
            "razon_ips_p95": float(np.quantile(razones, 0.95)) if razones else None})
    return pares + resumen


# ---------------------------------------------------------------------------
# Salidas
# ---------------------------------------------------------------------------

def escribir_csv(ruta, filas, columnas=None):
    filas = list(filas)
    if columnas is None:
        columnas = list(dict.fromkeys(k for f in filas for k in f))
    with open(ruta, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=columnas, extrasaction="ignore")
        w.writeheader()
        for fila in filas:
            w.writerow({k: _redondear(fila.get(k), k) for k in columnas})


def filas_corridas(corridas, puntos_control, presupuestos=None):
    filas = []
    for c in corridas:
        fila = {"banco": c.banco, "estrato": c.estrato, "instancia": c.instancia, "replica": c.replica,
                "brazo": c.metodo, "bloque": c.bloque, "worker": c.worker, "valida": c.valida, "motivo": c.motivo,
                "factible_final": c.factible_final, "brecha_final_pct": c.brecha_final,
                "brecha_semillas_pct": c.brecha_semillas, "t_prep_s": c.t_prep, "iteraciones": c.iteraciones,
                "segundos": c.segundos, "semilla_inyectada": c.semilla_inyectada,
                "hay_semilla_factible": c.hay_semilla_factible, "t_semillas_s": c.t_sem,
                "n_eventos": len(c.tiempos)}
        if c.valida and c.estrato is not None:
            for T in INTEGRALES[c.banco]:
                fila[f"PI@{T:g}"] = integral_primal(c.tiempos, c.brechas, T)
            for obj in OBJETIVOS_TTT:
                fila[f"TTT@{obj:g}"] = tiempo_hasta_objetivo(
                    c.tiempos, c.brechas, obj, (presupuestos or {}).get(c.banco, PRESUPUESTO_S))[0]
        filas.append(fila)
    return filas


def filas_puntos(puntos, topes=None):
    """Una fila por corrida y punto de control. La imputación es por par de brazos y se hace en el contraste."""
    filas = []
    for (banco, estrato, brazo, t, v), datos in sorted(puntos.items(), key=lambda kv: kv[0][:4] + (kv[0][4],)):
        if v != 0:
            continue
        for (inst, rep), (brecha, veh) in sorted(datos.items()):
            filas.append({"banco": banco, "estrato": estrato, "brazo": brazo, "t": t, "instancia": inst,
                          "replica": rep, "brecha_pct": brecha, "factible": brecha is not None, "vehiculos": veh})
    return filas


def filas_por_instancia(puntos, topes=None):
    """Media condicional a la factibilidad por instancia, con el número de réplicas factibles."""
    filas = []
    for (banco, estrato, brazo, t, v), datos in sorted(puntos.items(), key=lambda kv: kv[0][:4] + (kv[0][4],)):
        if v != 0:
            continue
        por_inst = defaultdict(list)
        for (inst, _), (brecha, _veh) in datos.items():
            por_inst[inst].append(brecha)
        for inst, lista in sorted(por_inst.items()):
            fact = [b for b in lista if b is not None]
            filas.append({"banco": banco, "estrato": estrato, "brazo": brazo, "t": t, "instancia": inst,
                          "brecha_media_condicional_pct": float(np.mean(fact)) if fact else None,
                          "n_replicas": len(lista), "n_factibles": len(fact)})
    return filas


COLUMNAS_CONTRASTE = ["banco", "estrato", "metrica", "t", "tratamiento", "control", "familia", "hipotesis", "delta",
                      "n", "n_reps_trat", "n_reps_ctrl", "imputadas_trat", "imputadas_ctrl", "imputadas_ambos",
                      "victorias", "empates", "derrotas", "dif_media", "ic_media_lo", "ic_media_hi", "hl", "ic_hl_lo",
                      "ic_hl_hi", "n_no_nulos", "p_wilcoxon", "p_signflip", "metodo_signflip", "p_tost_inf",
                      "p_tost_sup", "p_tost", "p_holm", "m_familia", "ajuste", "decision", "significativo",
                      "equivalente", "entrega_tasa", "entrega_parcial", "etiqueta", "pares_planificados",
                      "pares_faltantes", "decision_menos", "decision_mas", "robusta"]


def brazos_para_curvas(brazos, banco, nivel=None):
    """Brazos de las curvas: HGS-def y los HGS de dosis 8 (control RS8 incluido), y ACS-def y los ACS de dosis 1 (B1).

    En Olist solo entran los HGS del nivel principal (`nivel`, o el que indiquen los brazos): con el nivel 20 el
    HGS-def es `hgs` y `hgs+cal` queda fuera como brazo de verificación, y al revés con el calibrado (F1). Las vistas
    de EARLI usan `brazos_para_earli`."""
    principal = (nivel or nivel_de_brazos(brazos)) if banco == "olist" else None
    sel = []
    for a in brazos:
        p = parsear_brazo(a)
        if p["meta"] == "cw" or p["init"] not in (None, "km", "db", "rc", INIT_CONTROL_RS):
            continue
        if p["dosis"] not in (0, 1 if p["meta"] == "acs" else 8):
            continue
        if principal is not None and p["meta"] == "hgs" and p["cal"] != (principal == "calibrada"):
            continue
        sel.append(a)
    return sel


def brazos_para_earli(brazos, banco, nivel=None):
    """Brazos de las vistas de EARLI (protocolo 11.3): los de las curvas salvo el control RS8 (revisión 3.4).

    EARLI no tiene ese brazo, y sumarlo cambiaría el subconjunto común factible de todos los demás."""
    return [a for a in brazos_para_curvas(brazos, banco, nivel) if not es_control_rs(a)]


# S1 (revisión 3.4): el color identifica la inicialización y el estilo de línea, la metaheurística y el nivel. Como las
# curvas tienen HGS solo con dosis 0 u 8 y ACS solo con 0 o 1, el par (color, estilo) no se repite dentro de una figura,
# y cada brazo se ve igual en todas las figuras de un mismo banco.
COLOR_INICIALIZACION = {None: "#1b6ca8", "km": "#d95f02", "db": "#1b9e77", "rc": "#7570b3",
                        INIT_CONTROL_RS: "#e7298a", "nn": "#a6761d", "cw": "#666666"}
ESTILO_NIVEL_PRINCIPAL, ESTILO_OTRO_NIVEL, ESTILO_ACS, ESTILO_CW = "-", "--", "-.", ":"


def estilo_curva(brazo, nivel_principal="20"):
    """(color, estilo de línea) de un brazo: HGS del nivel principal en línea sólida, HGS del otro nivel a trazos y
    ACS en raya y punto (Clarke-Wright, que no entra en las curvas, punteado)."""
    p = parsear_brazo(brazo)
    if p["meta"] == "acs":
        estilo = ESTILO_ACS
    elif p["meta"] == "cw":
        estilo = ESTILO_CW
    else:
        estilo = ESTILO_NIVEL_PRINCIPAL if p["cal"] == (nivel_principal == "calibrada") else ESTILO_OTRO_NIVEL
    return COLOR_INICIALIZACION[p["init"]], estilo


def estilos_curvas(brazos, nivel_principal="20"):
    """{brazo: (color, estilo)} de una figura; falla si dos brazos repiten color y estilo."""
    estilos, vistos = {}, {}
    for brazo in brazos:
        par = estilo_curva(brazo, nivel_principal)
        if par in vistos:
            raise ValueError(f"las curvas de {vistos[par]} y {brazo} comparten color y estilo {par}")
        vistos[par] = brazo
        estilos[brazo] = par
    return estilos


# S2 (revisión 3.4): en el bosque cada decisión tiene su color y su marcador, y la leyenda los nombra en el orden de
# 11.2. El marcador repite la información del color para la impresión en gris y la visión atípica del color (los
# triángulos apuntan hacia el lado del efecto: a la izquierda, menor brecha). El bosque solo dibuja la decisión que ya
# trae cada contraste; las reglas de decisión no cambian.
ESTILOS_DECISION = {"mejora": ("#1b9e77", "<"), "empeora": ("#b2182b", ">"),
                    "sin efecto práctico": ("#1b6ca8", "D"), "inconcluso": ("#262626", "o")}
COLOR_MARGEN = "#d95f02"


def curvas_y_bosque(corridas, filas_contrastes, plan_brazos, salida, presupuestos=None, niveles=None):
    """Figuras: curvas de brecha con IC 95 % por estrato y bosque de la familia primaria.

    `niveles`: {banco: nivel principal de HGS}; en Olist decide qué HGS entran en las curvas y cuáles van en línea
    sólida (en CVRPLIB el nivel principal es el 20)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    presupuestos = presupuestos or {}
    niveles = niveles or {}
    archivos = []
    validas = [c for c in corridas if c.valida and c.estrato is not None]
    for banco, estrato in sorted({(c.banco, c.estrato) for c in validas}):
        sub = [c for c in validas if (c.banco, c.estrato) == (banco, estrato)]
        brazos = brazos_para_curvas(plan_brazos.get(banco, []), banco, niveles.get(banco))
        principal = (niveles.get(banco) or nivel_de_brazos(plan_brazos.get(banco, []))) if banco == "olist" else "20"
        estilos = estilos_curvas(brazos, principal)
        rejilla = np.linspace(0.0, presupuestos.get(banco, PRESUPUESTO_S), 81)
        fig, ax = plt.subplots(figsize=(7, 4.2))
        for brazo in brazos:
            por_inst = defaultdict(list)
            for c in (x for x in sub if x.metodo == brazo):
                idx = np.searchsorted(c.tiempos, rejilla + 1e-12, side="right") - 1
                g = np.where(idx >= 0, np.minimum(c.brechas[np.maximum(idx, 0)] if len(c.brechas) else TECHO_BRECHA, TECHO_BRECHA), TECHO_BRECHA)
                por_inst[c.instancia].append(g)
            if not por_inst:
                continue
            matriz = np.array([np.mean(v, axis=0) for _, v in sorted(por_inst.items())])
            media = matriz.mean(axis=0)
            rng = _rng(f"curva|{banco}|{estrato}|{brazo}")
            idx = rng.integers(0, len(matriz), size=(1000, len(matriz)))
            medias = matriz[idx].mean(axis=1)
            lo, hi = np.quantile(medias, 0.025, axis=0), np.quantile(medias, 0.975, axis=0)
            color, estilo = estilos[brazo]
            ax.plot(rejilla, media, color=color, linestyle=estilo, label=f"{brazo} (n={len(matriz)})")
            ax.fill_between(rejilla, lo, hi, color=color, alpha=0.15, linewidth=0)
        ax.set_xlabel("tiempo (s)")
        ax.set_ylabel("brecha media (%), truncada en 100")
        ax.set_yscale("symlog", linthresh=1.0)
        ax.set_title(f"{banco} {estrato}: brecha del incumbente")
        ax.legend(fontsize=7)
        ax.grid(alpha=0.3)
        ruta = Path(salida) / f"curvas_{banco}_{estrato}.png"
        fig.tight_layout()
        fig.savefig(ruta, dpi=130)
        plt.close(fig)
        archivos.append(ruta.name)
    prim = [f for f in filas_contrastes if f["familia"] == "primaria" and f["variante"] == 0 and f["hl"] is not None]
    if prim:
        from matplotlib.lines import Line2D
        fig, ax = plt.subplots(figsize=(7.5, 0.4 * len(prim) + 1.5))
        for i, f in enumerate(prim):
            y = len(prim) - i
            color, marcador = ESTILOS_DECISION[f["decision"]]
            ax.plot([f["ic_hl_lo"], f["ic_hl_hi"]], [y, y], color=color)
            ax.plot(f["hl"], y, marcador, color=color)
        d = prim[0]["delta"]
        ax.axvline(0, color="black", linewidth=0.8)
        for x in (-d, d):
            ax.axvline(x, color=COLOR_MARGEN, linestyle="--", linewidth=0.8)
        ax.set_yticks([len(prim) - i for i in range(len(prim))])
        ax.set_yticklabels([f"{f['estrato']} {f['tratamiento']} vs {f['control']}" for f in prim], fontsize=7)
        ax.set_xlabel("Hodges-Lehmann de la diferencia de brecha (pp) con IC 95 %\n"
                      "tratamiento menos control: a la izquierda, menor brecha del tratamiento")
        # La leyenda nombra siempre las cuatro decisiones, aunque falte alguna, para que la clave sea la misma en
        # todas las corridas; se arma con trazos sueltos para no pasar etiquetas por Axes.plot.
        manijas = [Line2D([], [], color=c, marker=m, label=dec) for dec, (c, m) in ESTILOS_DECISION.items()]
        manijas.append(Line2D([], [], color=COLOR_MARGEN, linestyle="--", linewidth=0.8, label="±δ"))
        ax.legend(handles=manijas, fontsize=7, ncol=len(manijas), loc="lower left", bbox_to_anchor=(0.0, 1.0),
                  frameon=False, borderaxespad=0.3)
        fig.tight_layout()
        fig.savefig(Path(salida) / "bosque_primarios.png", dpi=130)
        plt.close(fig)
        archivos.append("bosque_primarios.png")
    return archivos


def _md(filas, columnas, formato=None):
    formato = formato or {}
    def celda(f, c):
        v = f.get(c)
        if v is None:
            return ""
        if c in formato:
            return formato[c](v)
        if isinstance(v, float):
            return f"{v:.3f}"
        return str(v)
    lineas = ["| " + " | ".join(columnas) + " |", "|" + "|".join("---" for _ in columnas) + "|"]
    lineas += ["| " + " | ".join(celda(f, c) for c in columnas) + " |" for f in filas]
    return "\n".join(lineas)


def generar_informe(corridas, planes, contrastes, factibilidad, mcnemar, repro, figuras, extra=None):
    extra = extra or {}
    L = ["# Informe v3: análisis de semillas espaciales", ""]
    L += ["Informe generado de forma determinista por `analizar_v3.py`. La unidad estadística es la instancia "
          "(CVRPLIB: media de las réplicas pareadas; Olist: una corrida). Los márgenes son δ_Olist = 0,5 pp y δ_CVRPLIB = 0,1 pp. "
          "Las corridas sin solución factible en un punto de control reciben, en cada contraste, la brecha máxima de "
          "los dos brazos del par más 100 pp. El análisis primario es por intención de tratar.", ""]
    L += ["## 1. Datos y denominadores", ""]
    conteo = Counter((c.banco, c.estrato, c.metodo, c.valida) for c in corridas)
    filas = []
    for (banco, estrato, metodo) in sorted({(b, e, m) for (b, e, m, _) in conteo}, key=lambda x: tuple(str(i) for i in x)):
        v, i = conteo.get((banco, estrato, metodo, True), 0), conteo.get((banco, estrato, metodo, False), 0)
        filas.append({"banco": banco, "estrato": estrato or "(sin estrato)", "brazo": metodo, "corridas": v + i,
                      "validas": v, "invalidas": i})
    L += [f"Corridas leídas: {len(corridas)}; válidas: {sum(c.valida for c in corridas)}; "
          f"inválidas o excluidas: {sum(not c.valida for c in corridas)}.", ""]
    L += [_md(filas, ["banco", "estrato", "brazo", "corridas", "validas", "invalidas"]), ""]
    invalidas = [c for c in corridas if not c.valida]
    if invalidas:
        L += ["Motivos de exclusión (incluye `desborde_detectado`):", ""]
        for motivo, n in Counter(c.motivo.split(";")[0] for c in invalidas).most_common():
            L.append(f"- {motivo}: {n}")
        L.append("")
    fmt = {c: (lambda x: f"{x:.4f}") for c in ("p_wilcoxon", "p_signflip", "p_tost", "p_holm", "p_tost_inf", "p_tost_sup",
                                              "p_factibilidad", "p_mcnemar")}
    primarios = [f for f in contrastes if f["familia"] == "primaria" and f["variante"] == 0]
    L += ["## 2. Familia primaria (H1, Olist a 6 s)", ""]
    if primarios:
        m = primarios[0].get("m_familia")
        L += [f"Contrastes: {len(primarios)}; m = {m} (el protocolo prevé 16, o los que declare el plan). Holm se aplica "
              "una sola vez sobre toda la familia, sin separar estratos. Diferencia = tratamiento menos control "
              "(negativa significa menor brecha). El intervalo de decisión es el bootstrap del estimador de Hodges-Lehmann. "
              "Etiquetas: mejora, empeora, sin efecto práctico, inconcluso; la significación (p de Holm < 0,05) y la "
              "equivalencia (TOST) se publican aparte.", ""]
        L += [_md(primarios, ["estrato", "tratamiento", "control", "n", "victorias", "empates", "derrotas", "dif_media",
                              "hl", "ic_hl_lo", "ic_hl_hi", "p_wilcoxon", "p_signflip", "p_holm", "p_tost",
                              "significativo", "equivalente", "etiqueta", "pares_faltantes", "decision_menos",
                              "decision_mas", "robusta"], fmt), ""]
        parciales = [f for f in primarios if f.get("entrega_parcial")]
        L += [f"Contrastes con entrega parcial (menos de 90 % de corridas con semilla factible en el brazo sembrado): "
              f"{len(parciales)} de {len(primarios)}. Siguen en la familia primaria y se publica su versión por protocolo.", ""]
        no_rob = [f for f in primarios if f.get("robusta") is False]
        L += [f"Contrastes primarios cuya decisión cambia dentro de la banda de reloj: {len(no_rob)} de {len(primarios)} "
              "(se reportan como no robustos).", ""]
    else:
        L += ["No hay contrastes primarios calculables con los datos entregados.", ""]
    pp = extra.get("por_protocolo") or []
    L += ["### Versión por protocolo de los contrastes con entrega parcial (secundaria, sin ajuste)", ""]
    if pp:
        L += [_md(pp, ["estrato", "tratamiento", "control", "n", "victorias", "empates", "derrotas", "hl", "ic_hl_lo",
                       "ic_hl_hi", "p_wilcoxon", "decision"], fmt), ""]
    else:
        L += ["Ningún contraste primario tuvo entrega parcial.", ""]
    L += ["## 3. Fidelidad del tratamiento", ""]
    inyec = extra.get("inyeccion") or []
    if inyec:
        L += [_md(inyec, ["banco", "estrato", "brazo", "n", "inyectadas", "tasa_inyeccion", "con_semilla_factible",
                          "tasa_semilla_factible", "camino_principal", "mediana_segundos_semillas",
                          "p90_segundos_semillas", "invalidas"]), ""]
    else:
        L += ["No hay brazos sembrados.", ""]
    L += ["## 4. Contrastes secundarios (descriptivos, sin ajuste de familia)", ""]
    sec = [f for f in contrastes if f["familia"] == "secundaria" and f["variante"] == 0]
    cuentas = Counter((f["banco"], f["metrica"].split("@")[0], f["decision"]) for f in sec)
    L += [_md([{"banco": b, "metrica": mt, "decision": d, "contrastes": n} for (b, mt, d), n in sorted(cuentas.items())],
              ["banco", "metrica", "decision", "contrastes"]), ""]
    for hip, titulo in (("H2", "H2 (frontera de tiempo, CVRPLIB: no superioridad con la cola inferior del TOST)"),
                        ("H3", "H3 (dosis)"), ("H4", "H4 (penalización calibrada)"),
                        ("H5", "H5 (metaheurística: ACS)"), ("HGS-tiempo", "Semilla frente a HGS-tiempo")):
        sub = [f for f in sec if f["hipotesis"] == hip and f["metrica"].startswith("gap@") and f["n"]]
        if not sub:
            continue
        L += [f"### {titulo}", ""]
        L += [_md(sub, ["banco", "estrato", "t", "tratamiento", "control", "n", "hl", "ic_hl_lo", "ic_hl_hi", "p_wilcoxon",
                        "p_tost_inf", "p_tost", "decision", "robusta"], fmt), ""]
    rs8 = [f for f in sec if f["metrica"].startswith("gap@") and f["n"]
           and (es_control_rs(f["tratamiento"]) or es_control_rs(_base_de(f["control"])))]
    if rs8:
        L += ["### Control RS8 (8 soluciones aleatorias mejoradas; descriptivo, sin ajuste)", "",
              "RS8 toma las 8 últimas de las 25 soluciones aleatorias que PyVRP genera en la misma corrida y les aplica la "
              "misma mejora y la misma reparación que a KM8, DB8 y RC8, en sus mismas posiciones (revisión 3.4). Sus "
              "contrastes son secundarios: no entran en la familia primaria y no cambian m. Llevan el rótulo H1 (H2 en "
              "CVRPLIB a 8 s o más), con el mismo margen y las mismas etiquetas. Lectura: una mejora de KM8, DB8 o RC8 "
              "frente al RS8 de su nivel indica una ventaja de la semilla que no se explica solo por partir de 8 "
              "soluciones mejoradas; RS8 frente a HGS-def mide el efecto de esas 8 soluciones sin estructura espacial. El "
              "presupuesto total es el mismo en todos los brazos, así que estos contrastes incluyen la diferencia de "
              "tiempo de preparación; RS8 frente a HGS-tiempo[RS8] separa ese costo.", ""]
        L += [_md(rs8, ["banco", "estrato", "t", "tratamiento", "control", "hipotesis", "n", "hl", "ic_hl_lo",
                        "ic_hl_hi", "p_wilcoxon", "p_tost", "decision", "robusta"], fmt), ""]
    L += ["## 5. Factibilidad", ""]
    focal = [f for f in factibilidad if f["t"] == PUNTO_FOCAL.get(f["banco"])]
    L += ["Tasas en el punto de control focal, con denominador (corridas pareadas por instancia y réplica).", ""]
    L += [_md(focal, ["banco", "estrato", "brazo", "t", "n_factibles", "n_corridas", "tasa"]), ""]
    discord = [f for f in mcnemar if f["solo_tratamiento"] + f["solo_control"] > 0]
    L += [f"Contrastes de factibilidad: {len(mcnemar)} pares evaluados, {len(discord)} con diferencias. "
          "Olist: McNemar exacto. CVRPLIB: Wilcoxon sobre la diferencia de tasas por instancia.", ""]
    if discord:
        L += [_md(discord, ["banco", "estrato", "brazo", "t", "prueba", "n_instancias", "solo_tratamiento", "solo_control",
                            "p_factibilidad"], fmt), ""]
    L += ["## 6. Medias condicionales a la factibilidad y vistas de EARLI", ""]
    cond = extra.get("medias_condicionales") or []
    L += [f"Medias condicionales publicadas: {len(cond)} (con denominador, en `medias_condicionales.csv`).", ""]
    hay_rs8 = any(es_control_rs(b) for p in planes.values() for b in p.get("brazos") or [])
    if hay_rs8:
        L += ["Las vistas de EARLI no incluyen el control RS8 (revisión 3.4): usan los brazos de las curvas salvo ese "
              "control, que EARLI no tiene, así que el subconjunto común factible es el de la revisión 3.3.", ""]
    earli = extra.get("earli") or []
    if earli:
        L += ["Vista 1, subconjunto común factible, y vista 2, comparación jerárquica (factibilidad y después costo):", ""]
        L += [_md([f for f in earli if f["vista"] == "subconjunto_comun_factible"],
                  ["banco", "estrato", "t", "brazo", "n_comun", "media_brecha_pct"]), ""]
        L += [_md([f for f in earli if f["vista"] != "subconjunto_comun_factible"],
                  ["banco", "estrato", "t", "brazo", "victorias", "empates", "derrotas"]), ""]
    L += ["## 7. Reproducibilidad frente a la campaña congelada", ""]
    res = [r for r in repro if r["tipo"] == "resumen"]
    if res and any(r["n_pares"] for r in res):
        L += [_md(res, ["metodo", "n_pares", "prefijo_igual", "final_igual", "razon_ips", "razon_ips_p05", "razon_ips_p95"]), ""]
        L += ["`prefijo_igual` cuenta pares donde la secuencia común de costos de mejora coincide exactamente. "
              "`razon_ips` es la razón de iteraciones por segundo (nuevo sobre congelado), con mediana y percentiles 5 y 95.", ""]
    else:
        L += ["No se entregó campaña congelada o no hay pares comparables.", ""]
    L += ["## 8. Figuras", ""] + [f"- `{a}`" for a in figuras] + [""]
    L += ["## 9. Notas metodológicas", "",
          "- Las trayectorias se leen de `mejor_factible` con el último evento con `segundos <= t`, semillas incluidas.",
          "- HGS-tiempo usa el incumbente de HGS-def (o `hgs+cal`) de la misma instancia y réplica en t menos el tiempo propio de las semillas.",
          "- La sensibilidad evalúa cada brazo en t ± 0,2 s (HGS) o t ± 0,8 s (ACS), sin pasar del presupuesto; los contrastes "
          f"secundarios en las bandas usan {REMUESTREOS_SENSIBILIDAD} remuestreos en lugar de {REMUESTREOS}.",
          "- La integral primal y el tiempo hasta objetivo no tienen margen declarado: sus decisiones son descriptivas.",
          "- En las curvas, el color identifica la inicialización y el estilo de línea la metaheurística y el nivel: HGS "
          "del nivel principal en línea sólida, HGS del otro nivel a trazos y ACS en raya y punto."]
    if hay_rs8:
        L.append("- Las curvas incluyen el control RS8; las vistas de EARLI y la familia primaria no.")
    nota_nivel = {
        "calibrada": "- En Olist el nivel principal de HGS es el calibrado: los contrastes primarios, las curvas y las vistas "
                     "de EARLI usan los brazos `+cal`; `hgs` (nivel 20), si está en el plan, es solo el brazo de verificación.",
        "20": "- En Olist el nivel principal de HGS es el 20: los contrastes primarios, las curvas y las vistas de EARLI "
              "usan los brazos sin `+cal`; `hgs+cal`, si está en el plan, es solo el brazo de verificación.",
    }.get(extra.get("nivel_olist"))
    if nota_nivel:
        L.append(nota_nivel)
    L += ["- Los pares se forman por instancia y réplica; las corridas inválidas se excluyen y el análisis se detiene si "
          "faltan más del 5 % de los pares de un contraste.", ""]
    return sanear_texto("\n".join(L))


def procedencia(archivos_entrada, directorio_salida, codigo):
    return {
        "entradas": {str(p): _sha256_archivo(p) for p in sorted(set(map(str, archivos_entrada))) if Path(p).exists()},
        "salidas": {p.name: _sha256_archivo(p) for p in sorted(Path(directorio_salida).glob("*"))
                    if p.is_file() and p.name != "procedencia_analisis.json"},
        "codigo": {p.name: _sha256_archivo(p) for p in codigo if Path(p).exists()},
    }


def analizar(campanas, congelada, salida, resolver=None, datos_dir=None, remuestreos=REMUESTREOS,
             remuestreos_sens=REMUESTREOS_SENSIBILIDAD, con_figuras=True, permitir_iteraciones=False,
             umbral_faltantes=UMBRAL_FALTANTES):
    salida = Path(salida)
    salida.mkdir(parents=True, exist_ok=True)
    corridas, planes, archivos = cargar_campanas(campanas, resolver, datos_dir)
    puntos_control, plan_brazos, presupuestos = {}, {}, {}
    for plan in planes.values():
        if plan.get("iteraciones") is not None and not permitir_iteraciones:
            raise ValueError("el plan limita por iteraciones: el tiempo de las trazas no es el presupuesto "
                             "(use permitir_iteraciones solo para diagnóstico)")
        puntos_control[plan["banco"]] = [float(x) for x in plan["puntos_control"]]
        presupuestos[plan["banco"]] = float(plan.get("presupuesto_s") or PRESUPUESTO_S)
        plan_brazos.setdefault(plan["banco"], [])
        plan_brazos[plan["banco"]] += [b for b in plan["brazos"] if b not in plan_brazos[plan["banco"]]]
    # F1: el nivel principal de HGS en Olist es el de la familia declarada (o el de los sembrados) y manda en los
    # contrastes, las curvas, las vistas de EARLI y la nota del informe.
    nivel = nivel_olist(planes)
    niveles = {"olist": nivel} if nivel is not None else {}
    familia = None
    for plan in planes.values():
        if plan["banco"] == "olist":
            familia = (familia or set()) | familia_declarada(plan, plan["brazos"])
    puntos = construir_puntos(corridas, puntos_control, presupuestos=presupuestos)
    topes = topes_estrato(puntos)
    inyeccion = tasas_inyeccion(corridas)
    contrastes = calcular_contrastes(
        puntos, corridas, plan_brazos, puntos_control, remuestreos, remuestreos_sens, familia=familia,
        planificados=planificados_desde_planes(planes, corridas), umbral_faltantes=umbral_faltantes,
        entrega=tasas_de_entrega(inyeccion), presupuestos=presupuestos, niveles=niveles)
    if familia is not None:
        obtenida = {(f["estrato"], f["tratamiento"], f["control"]) for f in contrastes
                    if f["familia"] == "primaria" and f["variante"] == 0}
        if obtenida != familia:
            raise FamiliaPrimariaIncompleta(
                f"la familia primaria declarada tiene {len(familia)} contrastes y se calcularon {len(obtenida)}; "
                f"faltan: {sorted(familia - obtenida)}; sobran: {sorted(obtenida - familia)}")
    por_protocolo = calcular_por_protocolo(puntos, corridas, contrastes, remuestreos)
    pares_est = defaultdict(list)
    for f in contrastes:
        if f["variante"] == 0 and f["metrica"].startswith("gap@"):
            pares_est[(f["banco"], f["estrato"], f["t"])].append({"trat": f["tratamiento"], "ctrl": f["control"]})
    factibilidad = tasas_factibilidad(puntos)
    fact_contrastes = contrastes_factibilidad(puntos, pares_est)
    condicionales = medias_condicionales(puntos)
    earli = vistas_earli(puntos, {b: brazos_para_earli(a, b, niveles.get(b)) for b, a in plan_brazos.items()})
    repro = []
    if congelada:
        nuevas = []
        for raiz in campanas:
            for ruta in listar_soluciones_campana(raiz):
                nuevas += leer_jsonl(ruta)
        congeladas = leer_congelada(congelada)
        archivos += sorted(Path(congelada).glob("bloques/*/datos-*/20s/soluciones.jsonl"))
        repro = reproducibilidad(nuevas, congeladas)
    escribir_csv(salida / "corridas_v3.csv", filas_corridas(corridas, puntos_control, presupuestos))
    escribir_csv(salida / "puntos_control.csv", filas_puntos(puntos))
    escribir_csv(salida / "por_instancia.csv", filas_por_instancia(puntos))
    nominales = [f for f in contrastes if f["variante"] == 0]
    escribir_csv(salida / "contrastes_primarios.csv", [f for f in nominales if f["familia"] == "primaria"], COLUMNAS_CONTRASTE)
    escribir_csv(salida / "contrastes_secundarios.csv", [f for f in nominales if f["familia"] == "secundaria"], COLUMNAS_CONTRASTE)
    escribir_csv(salida / "contrastes_por_protocolo.csv", por_protocolo, COLUMNAS_CONTRASTE)
    escribir_csv(salida / "factibilidad.csv", factibilidad + [{**m, "tipo": "contraste"} for m in fact_contrastes],
                 ["tipo", "banco", "estrato", "brazo", "t", "n_corridas", "n_factibles", "tasa", "prueba", "n_instancias",
                  "solo_tratamiento", "solo_control", "dif_tasa_media", "p_factibilidad"])
    escribir_csv(salida / "inyeccion.csv", inyeccion)
    escribir_csv(salida / "medias_condicionales.csv", condicionales)
    escribir_csv(salida / "vistas_earli.csv", earli, ["vista", "banco", "estrato", "t", "brazo", "n_comun",
                                                    "media_brecha_pct", "victorias", "empates", "derrotas"])
    escribir_csv(salida / "reproducibilidad.csv", repro,
                 ["tipo", "instancia", "replica", "metodo", "n_pares", "k_comun", "prefijo_igual", "primer_desacuerdo",
                  "n_nuevo", "n_congelado", "final_igual", "iter_nuevo", "iter_congelado", "ips_nuevo",
                  "ips_congelado", "razon_ips", "razon_ips_p05", "razon_ips_p95"])
    figuras = curvas_y_bosque(corridas, contrastes, plan_brazos, salida, presupuestos, niveles) if con_figuras else []
    (salida / "INFORME_V3.md").write_text(
        generar_informe(corridas, planes, contrastes, factibilidad, fact_contrastes, repro, figuras,
                        {"por_protocolo": por_protocolo, "inyeccion": inyeccion, "medias_condicionales": condicionales,
                         "earli": earli, "nivel_olist": nivel}), encoding="utf-8")
    prov = procedencia(archivos, salida, [Path(__file__)])
    prov["campanas"] = {k: {"banco": p["banco"], "hashes": p.get("hashes")} for k, p in planes.items()}
    (salida / "procedencia_analisis.json").write_text(json.dumps(prov, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return {"corridas": corridas, "contrastes": contrastes, "factibilidad": factibilidad, "mcnemar": fact_contrastes,
            "factibilidad_contrastes": fact_contrastes, "reproducibilidad": repro, "inyeccion": inyeccion,
            "por_protocolo": por_protocolo, "medias_condicionales": condicionales, "earli": earli}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--campanas", nargs="+", required=True, type=Path)
    p.add_argument("--congelada", type=Path)
    p.add_argument("--salida", required=True, type=Path)
    p.add_argument("--datos", type=Path, help="directorio con procedencia.json y los .vrp (por defecto codigo/datos)")
    p.add_argument("--remuestreos", type=int, default=REMUESTREOS)
    p.add_argument("--remuestreos-sensibilidad", type=int, default=REMUESTREOS_SENSIBILIDAD)
    p.add_argument("--permitir-iteraciones", action="store_true", help="Solo diagnóstico: planes limitados por iteraciones.")
    a = p.parse_args(argv)
    analizar(a.campanas, a.congelada, a.salida, datos_dir=a.datos, remuestreos=a.remuestreos,
             remuestreos_sens=a.remuestreos_sensibilidad,
             permitir_iteraciones=a.permitir_iteraciones)
    print(f"Análisis escrito en {a.salida}")


if __name__ == "__main__":
    main()

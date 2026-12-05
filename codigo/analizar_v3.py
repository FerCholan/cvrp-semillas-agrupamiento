"""Análisis v3: puntos de control, HGS-tiempo, integral primal, contrastes, factibilidad y reproducibilidad.

La unidad estadística es la instancia (CVRPLIB: media de las réplicas; Olist: una corrida).
Todas las salidas son deterministas: remuestreos y permutaciones usan semillas derivadas de claves (salvo la hora y los
argumentos que guarda procedencia_analisis.json).

Revisión 3.5 (secciones 11.2.8 a 11.2.10 del protocolo): un evento de 32 bits no invalida la corrida; los contrastes
usan las lecturas certificadas (t <= t_cert), las afectadas no cuentan como faltantes y, si existen, se publican las
cotas S1 y S2 y las sensibilidades S3 a S5 (sensibilidad_32b.csv), con la regla de decisión de 11.2.9 y Holm con el m
declarado y p = 1 en los primarios sin decisión o sin datos; eventos_32b.csv y margenes_32b.csv se escriben siempre.
Auditoría previa a G2: columnas y rótulos de infactibilidad (I12), vistas de EARLI por subconjunto, HGS-NN1 y G4 con
verificacion/earli_referencia.json (I13), marca de condiciones de cada corrida y familia primaria exploratoria sin los
bloques marcados (I5), --datos-olist con el SHA-256 del plan (R6), procedencia completa (R7), campaña congelada
obligatoria (R10), lectura archivo por archivo (R12), reproducibilidad con pares con eventos y Clarke-Wright (R15),
bandas con la clave de la lectura central y decision_4 (R16), fidelidad completa (R17), columnas nuevas de
corridas_v3.csv (R18 e I3), estabilidad de la máquina por bloque (R20) y la regla de lectura del control RS8 (b1).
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
from datetime import datetime, timezone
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
# Revisión 3.5 (protocolo, sección 11.2.9): aritmética de 32 bits. Un evento de SREX o de población no invalida la
# corrida: sus lecturas posteriores a t_cert están afectadas, no cuentan como faltantes y se tratan con las cotas y las
# sensibilidades S1 a S5. Con más de UMBRAL_AFECTADOS_32B de pares planificados afectados y una etiqueta no robusta, el
# contraste queda SIN_DECISION_32B y, si es primario, entra en Holm con p = 1 y el m declarado.
REGLA_32B = "3.5"
UMBRAL_AFECTADOS_32B = 0.05
SIN_DECISION_32B = "sin decisión (desborde)"
COTA_INFERIOR_BRECHA = -100.0                   # S1 y S2: la brecha no baja de -100 % (el costo no es negativo)
CLAVES_32B_HGS = ("regla", "constantes", "penalizacion", "r1", "r2", "srex", "poblacion", "q_max", "reparacion_rondas",
                  "reinicios", "t_cert", "t_activacion")
CLAVES_32B_ACS = ("regla", "constantes", "r2", "q_max", "reparacion_rondas", "t_cert", "t_activacion")
ESCENARIOS_32B = ("S1", "S2", "S3", "S4", "S5")
# I12 (auditoría previa a G2): los rótulos de infactibilidad se activan cuando la fracción de pares que los motiva
# supera este valor. Es el valor por defecto de la lista D-3 y queda PROVISIONAL hasta que el autor lo confirme antes de
# G2 (no depende de la máquina, así que no necesita la medición del subcomando `condiciones`). Se define solo aquí y
# procedencia_analisis.json guarda el valor con que se calculó (`umbrales`). No cambia ninguna etiqueta.
UMBRAL_IMPUTADAS = 0.10
UMBRALES_PROVISIONALES = ("umbral_imputadas",)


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
    # Revisión 3.5 (11.2.9): resumen del registro de 32 bits (None o 0 sin registro). `registro_32b` guarda solo los
    # primeros eventos y activaciones y los márgenes de búsqueda e inyección, no el registro entero (R12).
    t_cert: float | None = None
    t_activacion: float | None = None
    eventos_srex: int = 0
    evento_poblacion: bool = False
    activaciones_r1: int = 0
    activaciones_r2: int = 0
    penalizacion_max_32b: float | None = None
    penalizacion_pedida_max: float | None = None
    P_abs: int | None = None
    q_max_poblacion: float | None = None
    q_max_srex: float | None = None
    certificada_por_cotas: bool | None = None
    registro_32b: dict | None = None
    # R17: (factible, rondas, exceso antes, exceso después, n_grupos, n_ruido) de cada semilla.
    semillas_resumen: list = field(default_factory=list)
    # R18 e I3: condiciones de la corrida y, por punto de control, (iteraciones o colonias, hormigas) de su progreso.
    posicion: int | None = None
    inicio_utc: str | None = None
    cpu_python_s: float | None = None
    cpu_jvm_s: float | None = None
    ocupacion_sistema: float | None = None
    vehiculos_final: int | None = None
    limite_vehiculos: int | None = None
    progreso_en: dict = field(default_factory=dict)
    # I5 y R18: marca de condiciones de su bloque (None si no se entregaron marcas).
    marcado: bool | None = None
    motivos_marca: str | None = None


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


def necesita_registro_32b(metodo):
    """True en los brazos que deben traer el registro de 32 bits (revisión 3.5): todo HGS y el ACS sembrado."""
    try:
        p = parsear_brazo(metodo)
    except ValueError:
        return False
    return p["meta"] == "hgs" or (p["meta"] == "acs" and p["dosis"] > 0)


def problemas_registro_32b(fila, acs):
    """Problemas del registro de 32 bits de una fila ([] si es completo y coherente; nunca lanza).

    Revisión 3.5 (sección 12 del protocolo y sección 3 de su especificación): las claves del esquema (HGS o ACS
    sembrado); regla 3.5; en r1, r2 y srex, ``n`` entero no negativo y nulo si y solo si ``primera`` es nula;
    ``desborde_detectado`` si y solo si hay evento de población, y ``segundos_desborde`` no nulo si y solo si hay
    desborde; ``t_cert`` igual al menor t_cert del primer evento de SREX y del evento de población, entre 0 y los
    segundos de la fila; ``t_activacion`` igual al menor t_cert de las primeras activaciones de R1 y R2. En ACS
    sembrado, ``t_cert`` nulo y sin desborde. Es la comprobación que campana_v3 hace antes de publicar un bloque, hecha
    de nuevo y por separado en el alcance de análisis."""
    detalle = fila.get("detalle") or {}
    a = detalle.get("aritmetica_32b")
    if not isinstance(a, dict):
        return [f"registro de tipo {type(a).__name__}"]
    faltan = [clave for clave in (CLAVES_32B_ACS if acs else CLAVES_32B_HGS) if clave not in a]
    if faltan:
        return ["faltan " + ", ".join(faltan)]
    problemas = []
    try:
        if a["regla"] != REGLA_32B:
            problemas.append(f"regla {a['regla']!r}")
        for tipo in ("r2",) if acs else ("r1", "r2", "srex"):
            n, primera = a[tipo]["n"], a[tipo]["primera"]
            if type(n) is not int or n < 0 or (n == 0) != (primera is None):
                problemas.append(f"{tipo}.n no concuerda con {tipo}.primera")
        if acs:
            if a["t_cert"] is not None:
                problemas.append("t_cert no nulo en ACS sembrado")
            if detalle.get("desborde_detectado"):
                problemas.append("desborde_detectado en ACS sembrado")
            primeras = (a["r2"]["primera"],)
        else:
            evento = a["poblacion"]["evento"]
            desborde = bool(detalle.get("desborde_detectado"))
            if desborde != (evento is not None):
                problemas.append("desborde_detectado no concuerda con poblacion.evento")
            if (detalle.get("segundos_desborde") is not None) != desborde:
                problemas.append("segundos_desborde no concuerda con el desborde")
            certificados = [x["t_cert"] for x in (a["srex"]["primera"], evento) if x is not None]
            esperado = min(certificados) if certificados else None
            if a["t_cert"] != esperado:
                problemas.append(f"t_cert {a['t_cert']!r} distinto del menor de los eventos ({esperado!r})")
            elif a["t_cert"] is not None and not 0 <= a["t_cert"] <= float(fila.get("segundos")):
                problemas.append(f"t_cert {a['t_cert']!r} fuera de la corrida")
            primeras = (a["r1"]["primera"], a["r2"]["primera"])
        activaciones = [x["t_cert"] for x in primeras if x is not None]
        if a["t_activacion"] != (min(activaciones) if activaciones else None):
            problemas.append("t_activacion distinto del menor de las activaciones")
    except (KeyError, TypeError, AttributeError, IndexError, ValueError) as error:
        problemas.append(f"registro malformado ({type(error).__name__})")
    return problemas


def _q_canal(q_max, canal):
    """Margen máximo q de un canal del registro ([q, iteración, segundos] o un número), o None."""
    valor = (q_max or {}).get(canal)
    if isinstance(valor, (list, tuple)):
        return float(valor[0]) if valor and valor[0] is not None else None
    return None if valor is None else float(valor)


def _resumen_registro_32b(a, acs):
    """Campos de `Corrida` que salen de un registro de 32 bits coherente (revisión 3.5).

    La penalización máxima es la aplicada en el GA en HGS y, en ACS sembrado, que no tiene GA, la mayor de las rondas
    de reparación de su semilla (None si no hubo ninguna), como en analizar_piloto_g2. Una corrida está certificada por
    cotas si P_abs es nulo o la penalización máxima no pasa de P_abs: ningún costo penalizado pudo envolver."""
    q_max = a.get("q_max") or {}
    rondas = [r for r in a.get("reparacion_rondas") or [] if isinstance(r, dict)]
    if acs:
        aplicadas = [r["aplicada"] for r in rondas if r.get("aplicada") is not None]
        pedidas = [r["pedida"] for r in rondas if r.get("pedida") is not None]
        p_max, p_pedida = max(aplicadas, default=None), max(pedidas, default=None)
    else:
        penalizacion = a.get("penalizacion") or {}
        p_max, p_pedida = penalizacion.get("max_aplicada"), penalizacion.get("max_pedida")
    p_abs = (a.get("constantes") or {}).get("P_abs")
    busqueda = [float(v) for v in (q_max.get("busqueda") or {}).values() if v is not None]
    primera = (lambda tipo: None if acs and tipo != "r2" else (a.get(tipo) or {}).get("primera"))
    return {
        "t_cert": a.get("t_cert"), "t_activacion": a.get("t_activacion"),
        "eventos_srex": 0 if acs else int(a["srex"]["n"]),
        "evento_poblacion": False if acs else a["poblacion"]["evento"] is not None,
        "activaciones_r1": 0 if acs else int(a["r1"]["n"]), "activaciones_r2": int(a["r2"]["n"]),
        "penalizacion_max_32b": p_max, "penalizacion_pedida_max": p_pedida, "P_abs": p_abs,
        "q_max_poblacion": _q_canal(q_max, "poblacion"), "q_max_srex": _q_canal(q_max, "srex"),
        "certificada_por_cotas": p_abs is None or p_max is None or p_max <= p_abs,
        "registro_32b": {
            "srex": primera("srex"), "poblacion": None if acs else a["poblacion"]["evento"],
            "r1": primera("r1"), "r2": primera("r2"),
            "n": {"srex": 0 if acs else int(a["srex"]["n"]), "r1": 0 if acs else int(a["r1"]["n"]),
                  "r2": int(a["r2"]["n"])},
            "q_max_busqueda": max(busqueda, default=None),
            "q_max_inyeccion_normal": _q_canal(q_max, "inyeccion_normal"),
            "q_max_inyeccion_reforzada": _q_canal(q_max, "inyeccion_reforzada"),
        },
    }


def progreso_en(progreso, t, acs):
    """I3: (iteraciones, None) de HGS o (colonias, hormigas) de ACS completadas hasta t según `detalle.progreso`: la
    última muestra con segundos <= t (HGS registra una muestra cada 0,25 s; ACS, una por hormiga y otra por colonia).
    (0, 0) o (0, None) si ninguna muestra llega a t, y (None, None) si la fila no trae progreso."""
    if not isinstance(progreso, list):
        return None, None
    previas = [m for m in progreso if isinstance(m, (list, tuple)) and len(m) >= (3 if acs else 2)
               and m[0] is not None and m[0] <= t + 1e-12]
    if not previas:
        return 0, (0 if acs else None)
    ultima = max(previas, key=lambda m: m[0])
    return int(ultima[1]), (int(ultima[2]) if acs else None)


def construir_corrida(fila, inst, banco, tolerancia_rel=1e-9, puntos=None):
    """Revalida una fila de soluciones.jsonl con la matriz de evaluación y arma la `Corrida`.

    R18 e I3: guarda las condiciones de la fila y, para cada t de `puntos`, las iteraciones (HGS) o las colonias y
    hormigas (ACS) completadas hasta t (`progreso_en`).

    Revisión 3.5: un evento de 32 bits (``desborde_detectado`` incluido) ya no invalida la corrida; se guarda su
    instante certificado y la traza entera (sección 11.2.9). Una fila HGS o de ACS sembrado sin registro de 32 bits es
    inválida por integridad con motivo ``sin_registro_32b``, y con un registro incompleto o incoherente, con
    ``registro_32b_incoherente`` (sección 11.2.8)."""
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
        segundos_inicializacion=(detalle["segundos_inicializacion"] if detalle.get("segundos_inicializacion") is not None
                                 else fila.get("segundos_inicializacion")),
        penalizacion_max=detalle.get("penalizacion_max"),
        n_semillas_factibles=detalle.get("n_semillas_factibles"),
        rondas_reparacion=[s.get("rondas_reparacion") for s in semillas_det if s.get("rondas_reparacion") is not None],
        semillas_resumen=[(bool(s.get("factible")), s.get("rondas_reparacion"), s.get("exceso_carga_antes"),
                           s.get("exceso_carga_despues"), s.get("n_grupos"), s.get("n_ruido"))
                          for s in semillas_det if isinstance(s, dict)],
        posicion=fila.get("posicion"), inicio_utc=fila.get("inicio_utc"), cpu_python_s=fila.get("cpu_python_s"),
        cpu_jvm_s=detalle.get("cpu_jvm_s"), ocupacion_sistema=fila.get("ocupacion_sistema"),
        vehiculos_final=fila.get("vehiculos"), limite_vehiculos=fila.get("limite_vehiculos"),
    )
    try:
        acs = parsear_brazo(fila["metodo"])["meta"] == "acs"
    except ValueError:
        acs = False
    c.progreso_en = {float(t): progreso_en(detalle.get("progreso"), float(t), acs) for t in puntos or ()}
    if necesita_registro_32b(fila["metodo"]):
        if "aritmetica_32b" not in detalle:
            c.valida, c.motivo = False, "sin_registro_32b"
            return c
        if problemas_registro_32b(fila, acs):
            c.valida, c.motivo = False, "registro_32b_incoherente"
            return c
        for clave, valor in _resumen_registro_32b(detalle["aritmetica_32b"], acs).items():
            setattr(c, clave, valor)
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


class DatosDistintos(ValueError):
    """Un archivo de datos leído no tiene el SHA-256 que registra el plan (R6)."""


def crear_resolver(plan, raiz, datos_dir=None, datos_olist=None, leidos=None):
    """Devuelve `nombre -> Instance` según el banco del plan (con caché acotada).

    R6 (auditoría previa a G2): con `datos_olist`, cada .npz de Olist (ruta absoluta en el plan) se busca por su nombre
    en esa carpeta, para reanalizar en otra máquina; con o sin la opción, antes de leer un .npz se exige el SHA-256 que
    registra el plan en `hashes.datos` (DatosDistintos si difiere; un archivo que no está deja la corrida como instancia
    no disponible, como antes). R7: `leidos` ({ruta: SHA-256}), si se da, recibe cada archivo de datos leído; en
    CVRPLIB, el .vrp y el .sol, que `piloto.load_instance` comprueba contra su manifiesto."""
    raiz = Path(raiz)
    leidos = {} if leidos is None else leidos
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
            instancia = piloto.load_instance(nombre, hashes)
            for sufijo in (".vrp", ".sol"):
                leidos[str(datos / (nombre + sufijo))] = hashes[nombre + sufijo]
            return instancia
        return cargar
    sys.path.insert(0, str(ROOT))
    import olist_datos
    hashes_plan = (plan.get("hashes") or {}).get("datos") or {}
    entradas = {}
    for e in plan["instancias"]:
        npz = Path(e["npz"])
        if datos_olist is not None:
            npz = Path(datos_olist) / npz.name
        elif not npz.is_absolute() and not npz.exists():
            npz = raiz / npz
        m = re.fullmatch(r"olist-(sp|rio)-(\d+)-(test|validation)", npz.stem)
        if m is None:
            raise ValueError(f"npz inesperado en el plan: {npz.name}")
        entradas[f"olist-{m.group(1)}-{m.group(2)}-{m.group(3)}-{int(e['problem_id']):03d}"] = (
            npz, int(e["problem_id"]), hashes_plan.get(e["npz"]))
    verificados = {}

    @functools.lru_cache(maxsize=16)
    def cargar_olist(nombre):
        npz, pid, esperado = entradas[nombre]
        if str(npz) not in verificados:
            if not npz.is_file():
                raise FileNotFoundError(f"no se encuentra {npz}")
            suma = _sha256_archivo(npz)
            if esperado is not None and suma != esperado:
                raise DatosDistintos(f"{npz}: el SHA-256 {suma} no es el del plan ({esperado}); R6: los datos de Olist "
                                     "deben ser los de la campaña")
            verificados[str(npz)] = leidos[str(npz)] = suma
        return olist_datos.cargar_instancia_olist(npz, pid)
    return cargar_olist


def cargar_campanas(raices, resolver=None, datos_dir=None, datos_olist=None, leidos=None):
    """Lee los bloques `final/` de cada campaña. Devuelve (corridas, planes, archivos_leidos).

    `datos_olist` y `leidos` pasan a `crear_resolver` (R6 y R7).

    R12 (auditoría previa a G2): arma las corridas archivo por archivo, línea a línea, sin guardar las filas con sus
    rutas; ordena al final con la clave de siempre (instancia, método, réplica y, en un empate, el orden de lectura) y
    marca las duplicadas después de ordenar, así que el resultado es el de antes."""
    corridas, planes, archivos, vistas = [], {}, [], set()
    for raiz in raices:
        raiz = Path(raiz)
        plan = cargar_plan(raiz)
        planes[str(raiz)] = plan
        archivos.append(raiz / "PLAN_V3.json")
        res = resolver or crear_resolver(plan, raiz, datos_dir, datos_olist=datos_olist, leidos=leidos)
        puntos_plan = [float(x) for x in plan.get("puntos_control") or []]

        def armar(fila):
            try:
                inst = res(fila["instancia"])
            except (KeyError, FileNotFoundError):  # instancia ausente: la corrida queda marcada; otro error se propaga
                inst = None
            return construir_corrida(fila, inst, plan["banco"], puntos=puntos_plan)

        armadas, pendientes, minimo, orden = [], [], {}, 0
        for ruta in listar_soluciones_campana(raiz):
            archivos.append(ruta)
            with open(ruta, encoding="utf-8") as archivo:
                for linea in archivo:
                    if not linea.strip():
                        continue
                    fila = json.loads(linea)
                    fila.setdefault("bloque", ruta.parent.parent.name)
                    r = _replica(fila)
                    if r is None:
                        pendientes.append((orden, fila))
                    else:
                        minimo[fila["instancia"]] = min(r, minimo.get(fila["instancia"], r))
                        armadas.append((orden, armar(fila)))
                    orden += 1
        # Clarke-Wright no lleva semilla: pertenece a la primera réplica de su instancia (la del plan, si la declara).
        primera = dict(minimo)
        if isinstance(plan.get("replicas"), dict):
            primera.update({n: int(r[0]) for n, r in plan["replicas"].items() if r})
        for orden_fila, fila in pendientes:
            if fila["instancia"] not in primera:
                raise ValueError(f"{fila['instancia']}/{fila['metodo']}: no hay réplica a la que asignar la fila")
            fila["semilla_replica"] = primera[fila["instancia"]]
            armadas.append((orden_fila, armar(fila)))
        armadas.sort(key=lambda x: (x[1].instancia, x[1].metodo, x[1].replica, x[0]))
        for _, c in armadas:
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


def holm(valores, m=None):
    """Holm paso a paso. `m` es el tamaño de la familia (por defecto, len(valores)); si es mayor, los contrastes que
    faltan cuentan como p = 1 al final del orden (revisión 3.5: m es siempre el declarado)."""
    m = len(valores) if m is None else int(m)
    if m < len(valores):
        raise ValueError(f"m = {m} es menor que el número de p ({len(valores)})")
    orden = sorted(range(len(valores)), key=lambda i: valores[i])
    ajustados, corriente = [None] * len(valores), 0.0
    for pos, i in enumerate(orden):
        corriente = max(corriente, min(1.0, (m - pos) * valores[i]))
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


def _limite_t_cert(corrida):
    return corrida.t_cert


def limite_sin_activaciones(corrida):
    """S5 (revisión 3.5): además de t_cert, cuenta como afectada toda lectura posterior a la primera activación."""
    return min((x for x in (corrida.t_cert, corrida.t_activacion) if x is not None), default=None)


def construir_puntos(corridas, puntos_control, variantes=(0, -1, 1), presupuestos=None, afectadas=None,
                     limite=_limite_t_cert):
    """`puntos[(banco, estrato, brazo, t, variante)][(instancia, replica)] = (brecha|None, vehiculos|None)`.

    Incluye los brazos derivados `tiempo[<brazo>]` (HGS-tiempo) para los HGS sembrados. La banda de reloj
    nunca lleva la lectura más allá del presupuesto de la campaña (B5).

    Revisión 3.5 (11.2.9): solo entran las lecturas certificadas, las de un instante tv (con la banda de reloj) que
    cumple ``t_cert is None or tv <= t_cert``. Las demás están afectadas: si se pasa `afectadas`, van a
    ``afectadas[clave][(instancia, replica)] = {"observada": brecha en tv, "cota_superior": brecha en t_cert}`` (None
    es infactible). En HGS-tiempo la lectura es la de HGS-def en tv - t_sem, y se certifica con el t_cert de HGS-def.
    `limite` da el instante hasta el que se certifica cada corrida (S5 usa `limite_sin_activaciones`). Sin eventos,
    `puntos` es el de siempre."""
    presupuestos = presupuestos or {}
    validas = [c for c in corridas if c.valida and c.estrato is not None]
    por_clave = {(c.banco, c.instancia, c.replica, c.metodo): c for c in validas}
    puntos = defaultdict(dict)

    def anotar(clave, par, lim, t_lectura, observada, corrida):
        if lim is None or t_lectura <= lim + 1e-12:
            puntos[clave][par] = observada
        elif afectadas is not None:
            afectadas.setdefault(clave, {})[par] = {"observada": observada[0], "cota_superior": brecha_en(corrida, lim)}

    for c in validas:
        tope_t = presupuestos.get(c.banco, PRESUPUESTO_S)
        lim = limite(c)
        for t in puntos_control[c.banco]:
            for v in variantes:
                tv = min(t + _banda(c.metodo, v), tope_t)
                anotar((c.banco, c.estrato, c.metodo, t, v), (c.instancia, c.replica), lim, tv,
                       (brecha_en(c, tv), vehiculos_en(c, tv)), c)
                p = parsear_brazo(c.metodo)
                if p["meta"] == "hgs" and p["dosis"] > 0:
                    ctrl = por_clave.get((c.banco, c.instancia, c.replica, brazo_defecto(c.metodo)))
                    if ctrl is not None:
                        tv2 = min(t + _banda("tiempo[" + c.metodo + "]", v), tope_t)
                        t_sem = c.t_sem if c.t_sem is not None else c.t_prep
                        anotar((c.banco, c.estrato, f"tiempo[{c.metodo}]", t, v), (c.instancia, c.replica),
                               limite(ctrl), tv2 - t_sem, (brecha_hgs_tiempo(ctrl, t_sem, tv2), None), ctrl)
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


def _indice_corridas(corridas):
    """{(banco, instancia, réplica, brazo): [corridas]} y {(banco, instancia, réplica)} con alguna fila leída."""
    indice, con_filas = defaultdict(list), set()
    for c in corridas:
        indice[(c.banco, c.instancia, c.replica, c.metodo)].append(c)
        con_filas.add((c.banco, c.instancia, c.replica))
    return indice, con_filas


def _causa_faltante(banco, par_clave, requeridos, indice, con_filas):
    """Por qué falta un par planificado (revisión 3.5, 11.2.10): bloque sin publicar, fila ausente o motivo."""
    instancia, replica = par_clave
    if (banco, instancia, replica) not in con_filas:
        return "bloque sin publicar"
    causas = []
    for brazo in sorted(requeridos):
        filas = indice.get((banco, instancia, replica, brazo))
        if not filas:
            causas.append(f"fila ausente de {brazo}")
        elif not any(c.valida for c in filas):
            causas.append(f"{brazo}: {filas[0].motivo.split(';')[0] or 'inválida'}")
    return "; ".join(causas) or "sin lectura"


def _columnas_infactibilidad(dc, dt, delta, clave, repeticiones):
    """I12 (auditoría previa a G2), solo en la variante central: fracciones de los pares (instancia, réplica) del
    contraste imputados en los dos brazos, solo en el control y solo en el tratamiento; la TOST sin los pares
    infactibles en ambos (`p_tost_sin_ambos`); y el contraste condicional a los pares factibles en los dos brazos, con
    `repeticiones` remuestreos y p sin ajustar (columnas `*_ambos_factibles`). Es descriptivo: no cambia ningún p,
    intervalo ni etiqueta; solo alimenta los rótulos de `_rotulo_infactibilidad`."""
    comunes = set(dc) & set(dt)
    pares = len(comunes)
    ambos = imputadas_en_ambos(dc, dt)
    solo_ctrl = sum(dc[k][0] is None for k in comunes) - ambos
    solo_trat = sum(dt[k][0] is None for k in comunes) - ambos
    sin_ambos = {k for k in comunes if dc[k][0] is not None or dt[k][0] is not None}
    uc, ut = unidades_pareadas({k: dc[k] for k in sin_ambos}, {k: dt[k] for k in sin_ambos})
    d = np.array([ut[i][0] - uc[i][0] for i in sorted(set(uc) & set(ut))], dtype=float)
    factibles = {k for k in comunes if dc[k][0] is not None and dt[k][0] is not None}
    ucf = unidades_por_instancia({k: dc[k] for k in factibles}, 0.0)
    utf = unidades_por_instancia({k: dt[k] for k in factibles}, 0.0)
    res = contrastar(_valores(ucf), _valores(utf), delta, clave + "|ambos_factibles", repeticiones, True)
    decision = (decidir(res["p_wilcoxon"], _ic(res), delta, res["p_tost"]) if res["p_wilcoxon"] is not None
                else "sin datos")
    return {"fraccion_imputadas_ambos": ambos / pares if pares else None,
            "fraccion_solo_ctrl": solo_ctrl / pares if pares else None,
            "fraccion_solo_trat": solo_trat / pares if pares else None,
            "p_tost_sin_ambos": tost(d, delta)[2] if len(d) and delta is not None else None,
            "n_ambos_factibles": res["n"], "hl_ambos_factibles": res["hl"],
            "ic_hl_lo_ambos_factibles": res["ic_hl_lo"], "ic_hl_hi_ambos_factibles": res["ic_hl_hi"],
            "p_wilcoxon_ambos_factibles": res["p_wilcoxon"], "p_tost_ambos_factibles": res["p_tost"],
            "decision_ambos_factibles": decision}


def _rotulo_infactibilidad(f):
    """I12: rótulo de redacción de la etiqueta de cuatro niveles (`decision_4`), o None (registro c10.10).

    - "por infactibilidad común": "sin efecto práctico" con más de UMBRAL_IMPUTADAS de los pares infactibles en los dos
      brazos, y la TOST sin esos pares no rechaza (o no queda ninguno);
    - "mejora de factibilidad" ("empeora por factibilidad"): "mejora" ("empeora") cuando la diferencia entre la
      fracción de pares con solo el control infactible y la de pares con solo el tratamiento infactible, en la
      dirección de la etiqueta, supera UMBRAL_IMPUTADAS, y el contraste condicional a los pares factibles en ambos no
      da la misma etiqueta. El HL por intención de tratar es entonces el valor que decide la etiqueta, no un tamaño
      del efecto en costo.
    Ningún rótulo cambia la etiqueta ni la confirmación de H1 (registro c4)."""
    if f.get("fraccion_imputadas_ambos") is None:
        return None
    decision = f.get("decision_4")
    solo_ctrl, solo_trat = f["fraccion_solo_ctrl"], f["fraccion_solo_trat"]
    if (decision == "sin efecto práctico" and f["fraccion_imputadas_ambos"] > UMBRAL_IMPUTADAS + 1e-12
            and (f["p_tost_sin_ambos"] is None or f["p_tost_sin_ambos"] >= ALFA)):
        return "por infactibilidad común"
    if (decision == "mejora" and solo_ctrl - solo_trat > UMBRAL_IMPUTADAS + 1e-12
            and f["decision_ambos_factibles"] != "mejora"):
        return "mejora de factibilidad"
    if (decision == "empeora" and solo_trat - solo_ctrl > UMBRAL_IMPUTADAS + 1e-12
            and f["decision_ambos_factibles"] != "empeora"):
        return "empeora por factibilidad"
    return None


def _columnas_afectados(dc, dt, ac, at, esperados):
    """Pares afectados por eventos de 32 bits (revisión 3.5): presentes = (dc ∪ ac) ∩ (dt ∪ at), completos = dc ∩ dt y
    afectados = presentes - completos, repartidos según qué brazo tiene la lectura afectada."""
    completos = set(dc) & set(dt)
    afectados = ((set(dc) | set(ac)) & (set(dt) | set(at))) - completos
    return {"pares_afectados_32b": len(afectados),
            "afectados_trat_32b": sum(k in at and k not in ac for k in afectados),
            "afectados_ctrl_32b": sum(k in ac and k not in at for k in afectados),
            "afectados_ambos_32b": sum(k in ac and k in at for k in afectados),
            "prop_afectados_32b": len(afectados) / len(esperados) if esperados else 0.0}


def calcular_contrastes(puntos, corridas, plan_brazos, puntos_control, remuestreos=REMUESTREOS,
                        remuestreos_sens=REMUESTREOS_SENSIBILIDAD, familia=None, planificados=None,
                        umbral_faltantes=UMBRAL_FALTANTES, entrega=None, presupuestos=None, niveles=None,
                        afectadas=None, m_declarado=None, sensibilidades=None, solo_primarios=False):
    """Contrastes de brecha en cada punto de control (y variantes de reloj) y de PI/TTT. Devuelve lista de filas.

    Los pares son (instancia, réplica) completos; la imputación se hace por par de brazos (M5).
    `familia`: {(estrato, trat, ctrl)} declarada; sin ella, la de 11.1 para los estratos primarios presentes, con
    los HGS del nivel de `niveles` ({banco: "20" | "calibrada"}; si falta, el que indiquen los brazos del estrato).
    `entrega`: {(banco, estrato, brazo): proporción con semilla factible}, para el rótulo de entrega parcial.

    Revisión 3.5 (11.2.8 a 11.2.10): `afectadas` son las lecturas afectadas de `construir_puntos`. En cada par,
    presentes = (dc ∪ ac) ∩ (dt ∪ at), completos = dc ∩ dt, afectados = presentes - completos y faltantes =
    esperados - presentes: solo los faltantes por integridad detienen el análisis (con el umbral, la variante central y
    el texto de siempre, más hasta 20 pares faltantes con su causa); el contraste principal usa los completos. `m_declarado`
    es el tamaño de la familia declarada (sin familia, el número de primarios formados). Si algún contraste de brecha
    tiene pares afectados, `sensibilidad_32b` decide su robustez y, después, Holm se calcula una sola vez con p = 1 en los
    primarios sin decisión o sin datos; `sensibilidades` (una lista), si se pasa, recibe las filas de S1 a S5.
    `solo_primarios` calcula solo la familia primaria (lo usa la sensibilidad sin bloques marcados)."""
    planificados = planificados if planificados is not None else planificados_desde_corridas(corridas)
    entrega = entrega or {}
    niveles = niveles or {}
    afectadas = afectadas or {}
    indice, con_filas = _indice_corridas(corridas)
    filas = []
    claves_estrato = sorted({(b, e) for (b, e, *_r) in itertools.chain(puntos, afectadas)})
    for banco, estrato in claves_estrato:
        brazos_presentes = {a for (b, e, a, *_r) in itertools.chain(puntos, afectadas) if (b, e) == (banco, estrato)}
        for brazos_rep in planificados.get((banco, estrato), {}).values():
            brazos_presentes |= brazos_rep
        brazos_plan = [a for a in plan_brazos.get(banco, []) if a in brazos_presentes]
        secundarios = [] if solo_primarios else list(pares_secundarios(brazos_plan))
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
                    hay_c, hay_t = kc in puntos or kc in afectadas, kt in puntos or kt in afectadas
                    if (not hay_c or not hay_t) and not (v == 0 and esperados):
                        continue
                    dc, dt = puntos.get(kc, {}), puntos.get(kt, {})
                    ac, at = afectadas.get(kc, {}), afectadas.get(kt, {})
                    presentes = (set(dc) | set(ac)) & (set(dt) | set(at))
                    faltantes = esperados - presentes
                    if v == 0 and esperados and len(faltantes) / len(esperados) > umbral_faltantes:
                        listado = ", ".join(f"{i}/{r} ({_causa_faltante(banco, (i, r), req, indice, con_filas)})"
                                            for i, r in sorted(faltantes)[:20])
                        raise ParesIncompletos(
                            f"{banco} {estrato} {par['trat']} vs {par['ctrl']} a {t:g} s: faltan {len(faltantes)} de "
                            f"{len(esperados)} pares ({100 * len(faltantes) / len(esperados):.1f} %, "
                            f"umbral {100 * umbral_faltantes:g} %); pares faltantes"
                            f"{' (los 20 primeros)' if len(faltantes) > 20 else ''}: {listado}")
                    uc, ut = unidades_pareadas(dc, dt)
                    # R16 (auditoría previa a G2): las bandas de la familia primaria usan los remuestreos y la clave
                    # de la variante central, así que con los mismos pares sacan los mismos índices bootstrap y
                    # "robusta" no cambia por ruido de Monte Carlo. Las de los secundarios siguen como antes.
                    primario = par["familia"] == "primaria"
                    clave = f"{banco}|{estrato}|gap@{t}|{par['trat']}|{par['ctrl']}|{0 if primario else v}"
                    res = contrastar({i: x[0] for i, x in uc.items()}, {i: x[0] for i, x in ut.items()}, delta,
                                     clave, remuestreos if v == 0 or primario else remuestreos_sens, True)
                    fila = _fila_de_contraste(banco, estrato, t, v, par, hip, delta, res, uc, ut,
                                              imputadas_en_ambos(dc, dt))
                    fila.update(pares_planificados=len(esperados), pares_faltantes=len(faltantes))
                    fila.update(_columnas_afectados(dc, dt, ac, at, esperados))
                    if v == 0:
                        fila.update(_columnas_infactibilidad(dc, dt, delta, clave, remuestreos_sens))
                    if primario:
                        tasa = entrega.get((banco, estrato, par["trat"]))
                        fila["entrega_tasa"] = tasa
                        fila["entrega_parcial"] = tasa is not None and tasa < UMBRAL_ENTREGA
                        # I12: el control sembrado (HGS-RC8 o ACS-RC1) también puede entregar menos de 0,90.
                        tasa_c = entrega.get((banco, estrato, par["ctrl"]))
                        fila["entrega_tasa_control"] = tasa_c
                        fila["entrega_parcial_control"] = tasa_c is not None and tasa_c < UMBRAL_ENTREGA
                    filas.append(fila)
    if not solo_primarios:
        filas.extend(_contrastes_integral_ttt(corridas, plan_brazos, remuestreos_sens, presupuestos))
    if m_declarado is None:
        m_declarado = len(familia) if familia is not None else None
    _aplicar_holm_y_decisiones(filas, m_declarado)
    sens, retenidos = sensibilidad_32b(filas, puntos, afectadas, corridas, puntos_control, presupuestos, remuestreos,
                                       m_declarado)
    if sens:
        _aplicar_holm_y_decisiones(filas, m_declarado, retenidos)
        finales = {_clave_contraste(f): f["decision"] for f in filas if f["variante"] == 0}
        for r in sens:
            r["decision_final"] = finales.get(_clave_contraste(r))
    _aplicar_rotulos(filas)
    if sensibilidades is not None:
        sensibilidades.extend(sens)
    return filas


# ---------------------------------------------------------------------------
# Revisión 3.5: cotas y sensibilidades de los contrastes con pares afectados (11.2.9)
# ---------------------------------------------------------------------------

def _clave_contraste(f):
    return (f["banco"], f["estrato"], f["metrica"], f["tratamiento"], f["control"])


def datos_cotas_32b(dc, dt, ac, at, escenario):
    """S1 o S2 (Horowitz y Manski, 2000) sobre los pares completos y afectados: ({par: (brecha|None, None)} del control
    y del tratamiento, tope fijo).

    Una lectura afectada vale -100 (el costo no es negativo) en el brazo favorecido y su cota superior (la brecha del
    incumbente en t_cert, que solo mejora) en el otro: en S1 el tratamiento va a -100 y el control a su cota, en S2 al
    revés. El tope fijo es el máximo de las lecturas certificadas no nulas de los dos brazos sobre esos pares y de las
    cotas superiores no nulas; toda lectura None (también una cota superior infactible) vale tope + 100 con
    `unidades_por_instancia(datos, tope)`. Así cada diferencia pareada es monótona en cada lectura afectada."""
    if escenario not in ("S1", "S2"):
        raise ValueError(f"escenario de cotas desconocido: {escenario}")
    pares = (set(dc) | set(ac)) & (set(dt) | set(at))

    def valor(certificadas, afectadas_, par, abajo):
        if par in certificadas:
            return certificadas[par][0]
        return COTA_INFERIOR_BRECHA if abajo else afectadas_[par]["cota_superior"]

    vc = {k: (valor(dc, ac, k, escenario == "S2"), None) for k in pares}
    vt = {k: (valor(dt, at, k, escenario == "S1"), None) for k in pares}
    candidatos = [d[k][0] for d in (dc, dt) for k in pares if k in d and d[k][0] is not None]
    candidatos += [a[k]["cota_superior"] for a in (ac, at) for k in pares
                   if k in a and a[k]["cota_superior"] is not None]
    return vc, vt, max(candidatos, default=0.0)


def regla_32b(principal, s1, s2, prop):
    """Regla de decisión de 11.2.9: robusta si la etiqueta principal coincide con las de S1 y S2; con más de
    UMBRAL_AFECTADOS_32B de pares planificados afectados y no robusta, el contraste queda sin decisión (desborde)."""
    robusta = principal == s1 == s2
    return {"robusta_32b": robusta, "retenido": prop > UMBRAL_AFECTADOS_32B + 1e-12 and not robusta}


def _decision_de(fila, res, p_decision):
    """Etiqueta de un escenario con la misma `decidir` (y la de H2 en sus contrastes)."""
    if res["p_wilcoxon"] is None:
        return "sin datos"
    decision = decidir(p_decision, _ic(res), fila["delta"], res["p_tost"])
    return etiqueta_h2(res["p_tost_inf"], decision) if fila.get("hipotesis") == "H2" else decision


def _brazos_de_lectura(fila):
    """Brazos cuyas corridas dan las lecturas del contraste (en HGS-tiempo, el control lee HGS-def)."""
    ctrl = fila["control"]
    return {fila["tratamiento"], brazo_defecto(_base_de(ctrl)) if ctrl.startswith("tiempo[") else ctrl}


def _valores(unidades):
    return {i: x[0] for i, x in unidades.items()}


def sensibilidad_32b(filas, puntos, afectadas, corridas, puntos_control, presupuestos=None, remuestreos=REMUESTREOS,
                     m_declarado=None):
    """Sensibilidades S1 a S5 y regla de decisión de la revisión 3.5 (11.2.9). Devuelve (filas de
    sensibilidad_32b.csv, contrastes retenidos sin decisión).

    Se aplica a los contrastes de brecha de la variante 0 con pares afectados y, en la familia primaria, a todos sus
    primarios si alguno los tiene (acoplamiento de Holm). S1 y S2: cotas con tope fijo (`datos_cotas_32b`) sobre
    completos ∪ afectados, con una sola clave de remuestreo (la del principal más "|32b-cotas"). S3: las lecturas
    afectadas valen lo observado, con la imputación habitual. S4: la regla de la revisión 3.4 sin detención (sin las
    corridas con t_cert, en todos los puntos). S5: solo si alguna corrida de los brazos del contraste tiene
    t_activacion; cuenta además como afectada toda lectura posterior a ella. En la familia primaria, cada escenario
    recalcula Holm sobre todos sus primarios con el m declarado. Escribe en cada fila robusta_32b y decision_s1_32b a
    decision_s5_32b; la etiqueta y el Holm final los fija `calcular_contrastes`. Sin pares afectados no hace nada."""
    for f in filas:
        f.setdefault("robusta_32b", None)
        for escenario in ESCENARIOS_32B:
            f.setdefault(f"decision_{escenario.lower()}_32b", None)
    gap0 = [f for f in filas if f["variante"] == 0 and f["metrica"].startswith("gap@")]
    objetivo = [f for f in gap0 if f.get("pares_afectados_32b")]
    if not objetivo:
        return [], set()
    primarios = [f for f in gap0 if f["familia"] == "primaria"]
    if any(f["familia"] == "primaria" for f in objetivo):
        objetivo += [f for f in primarios if not f.get("pares_afectados_32b")]
    con_activacion = {(c.banco, c.estrato, c.metodo) for c in corridas if c.valida and c.t_activacion is not None}

    def aplica_s5(f):
        return any((f["banco"], f["estrato"], b) in con_activacion for b in _brazos_de_lectura(f))

    s5_primarios = any(aplica_s5(f) for f in primarios)
    puntos4 = construir_puntos([c for c in corridas if c.t_cert is None], puntos_control, variantes=(0,),
                               presupuestos=presupuestos)
    puntos5 = (construir_puntos(corridas, puntos_control, variantes=(0,), presupuestos=presupuestos,
                                limite=limite_sin_activaciones) if con_activacion else {})
    escenarios = {}
    for f in objetivo:
        kc = (f["banco"], f["estrato"], f["control"], f["t"], 0)
        kt = (f["banco"], f["estrato"], f["tratamiento"], f["t"], 0)
        dc, dt, ac, at = puntos.get(kc, {}), puntos.get(kt, {}), afectadas.get(kc, {}), afectadas.get(kt, {})
        base = f"{f['banco']}|{f['estrato']}|gap@{f['t']}|{f['tratamiento']}|{f['control']}|0"
        r = {}
        for escenario in ("S1", "S2"):
            vc, vt, tope = datos_cotas_32b(dc, dt, ac, at, escenario)
            uc, ut = unidades_por_instancia(vc, tope), unidades_por_instancia(vt, tope)
            r[escenario] = (contrastar(_valores(uc), _valores(ut), f["delta"], base + "|32b-cotas", remuestreos, True),
                            len(set(vc) & set(vt)))
        datos = {"S3": ({**dc, **{k: (x["observada"], None) for k, x in ac.items()}},
                        {**dt, **{k: (x["observada"], None) for k, x in at.items()}}),
                 "S4": (puntos4.get(kc, {}), puntos4.get(kt, {}))}
        if aplica_s5(f) or (f["familia"] == "primaria" and s5_primarios):
            datos["S5"] = (puntos5.get(kc, {}), puntos5.get(kt, {}))
        for escenario, (xc, xt) in datos.items():
            uc, ut = unidades_pareadas(xc, xt)
            r[escenario] = (contrastar(_valores(uc), _valores(ut), f["delta"], f"{base}|32b-{escenario.lower()}",
                                       remuestreos, True), len(set(xc) & set(xt)))
        escenarios[id(f)] = r
    p_holm = {}
    m = m_declarado if m_declarado is not None else len(primarios)
    prim_objetivo = [f for f in objetivo if f["familia"] == "primaria"]
    for escenario in ESCENARIOS_32B:
        con = [f for f in prim_objetivo if escenario in escenarios[id(f)]]
        if not con:
            continue
        ps = [escenarios[id(f)][escenario][0]["p_wilcoxon"] for f in con]
        for f, p in zip(con, holm([1.0 if x is None else x for x in ps], max(m, len(con)))):
            p_holm[(id(f), escenario)] = p
    salida, retenidos = [], set()
    for f in objetivo:
        r = escenarios[id(f)]
        decisiones = {}
        for escenario, (res, _) in r.items():
            p_dec = p_holm.get((id(f), escenario)) if f["familia"] == "primaria" else res["p_wilcoxon"]
            decisiones[escenario] = _decision_de(f, res, p_dec)
        regla = regla_32b(f["decision"], decisiones["S1"], decisiones["S2"], f.get("prop_afectados_32b") or 0.0)
        f["robusta_32b"] = regla["robusta_32b"]
        for escenario in ESCENARIOS_32B:
            f[f"decision_{escenario.lower()}_32b"] = decisiones.get(escenario)
        if regla["retenido"]:
            retenidos.add(_clave_contraste(f))
        comunes = {k: f[k] for k in ("banco", "estrato", "metrica", "t", "tratamiento", "control", "familia",
                                     "hipotesis", "pares_afectados_32b", "prop_afectados_32b")}
        kc = (f["banco"], f["estrato"], f["control"], f["t"], 0)
        kt = (f["banco"], f["estrato"], f["tratamiento"], f["t"], 0)
        salida.append({**comunes, "escenario": "principal",
                       "n_pares": len(set(puntos.get(kc, {})) & set(puntos.get(kt, {}))),
                       **{k: f.get(k) for k in ("n", "dif_media", "hl", "ic_hl_lo", "ic_hl_hi", "p_wilcoxon",
                                                "p_holm", "p_tost")},
                       "decision": f["decision"], "robusta_32b": regla["robusta_32b"], "decision_final": None})
        for escenario in ESCENARIOS_32B:
            if escenario not in r:
                continue
            res, n_pares = r[escenario]
            salida.append({**comunes, "escenario": escenario, "n_pares": n_pares,
                           **{k: res.get(k) for k in ("n", "dif_media", "hl", "ic_hl_lo", "ic_hl_hi", "p_wilcoxon",
                                                      "p_tost")},
                           "p_holm": p_holm.get((id(f), escenario)), "decision": decisiones[escenario],
                           "robusta_32b": regla["robusta_32b"], "decision_final": None})
    return salida, retenidos


def calcular_por_protocolo(puntos, corridas, filas, remuestreos=REMUESTREOS):
    """Versión por protocolo de los contrastes primarios de entrega parcial: solo corridas con semilla factible
    en el brazo sembrado, emparejadas con la misma (instancia, réplica) del control. Es secundaria y sin ajuste.

    I12 (auditoría previa a G2): también se calcula si el control sembrado (HGS-RC8 o ACS-RC1) tiene entrega parcial, y
    un control sembrado se filtra igual que el tratamiento: quedan los pares en que los dos brazos sembrados recibieron
    una semilla factible."""
    con_semilla = {(c.banco, c.instancia, c.replica, c.metodo) for c in corridas if c.hay_semilla_factible}
    salida = []
    for f in filas:
        if f["familia"] != "primaria" or f["variante"] != 0 or not (f.get("entrega_parcial")
                                                                     or f.get("entrega_parcial_control")):
            continue
        banco, estrato, t = f["banco"], f["estrato"], f["t"]
        control_sembrado = parsear_brazo(_base_de(f["control"]))["dosis"] > 0
        dc = {k: x for k, x in puntos.get((banco, estrato, f["control"], t, 0), {}).items()
              if not control_sembrado or (banco, k[0], k[1], f["control"]) in con_semilla}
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
        fila["entrega_tasa_control"] = f.get("entrega_tasa_control")
        salida.append(fila)
    return salida


def certificada_integral(corrida, T):
    """Revisión 3.5 (11.2.9): PI(T) usa la corrida si no tiene evento o si t_cert >= T."""
    return corrida.t_cert is None or corrida.t_cert >= T - 1e-12


def certificada_ttt(corrida, t_objetivo, censurado):
    """Revisión 3.5 (11.2.9): el tiempo hasta objetivo se usa si la corrida no tiene evento o si alcanzó el objetivo a
    más tardar en t_cert (un tiempo censurado de una corrida con evento no se conoce)."""
    return corrida.t_cert is None or (not censurado and t_objetivo <= corrida.t_cert + 1e-12)


def _contrastes_integral_ttt(corridas, plan_brazos, repeticiones, presupuestos=None):
    """Contrastes secundarios de PI(T) y tiempo hasta objetivo (sin ajuste; sin margen declarado).

    Revisión 3.5: con `certificada_integral` y `certificada_ttt`; un par con la medida de algún brazo no certificada se
    excluye y se cuenta en `pares_afectados_32b`."""
    validas = [c for c in corridas if c.valida and c.estrato is not None]
    metricas, afectadas = {}, {}
    for c in validas:
        for T in INTEGRALES[c.banco]:
            clave = (c.banco, c.estrato, c.metodo, f"PI@{T:g}")
            if certificada_integral(c, T):
                metricas.setdefault(clave, {})[(c.instancia, c.replica)] = integral_primal(c.tiempos, c.brechas, T)
            else:
                afectadas.setdefault(clave, set()).add((c.instancia, c.replica))
        for obj in OBJETIVOS_TTT:
            clave = (c.banco, c.estrato, c.metodo, f"TTT@{obj:g}")
            t_obj, censurado = tiempo_hasta_objetivo(c.tiempos, c.brechas, obj,
                                                     (presupuestos or {}).get(c.banco, PRESUPUESTO_S))
            if certificada_ttt(c, t_obj, censurado):
                metricas.setdefault(clave, {})[(c.instancia, c.replica)] = t_obj
            else:
                afectadas.setdefault(clave, set()).add((c.instancia, c.replica))
    filas = []
    claves = sorted({(b, e, m) for (b, e, _, m) in itertools.chain(metricas, afectadas)})
    for banco, estrato, metrica in claves:
        presentes = {a for (b, e, a, m) in itertools.chain(metricas, afectadas) if (b, e, m) == (banco, estrato, metrica)}
        brazos = [a for a in plan_brazos.get(banco, []) if a in presentes]
        for par in pares_secundarios(brazos):
            if par["ctrl"].startswith("tiempo["):
                continue
            mc = metricas.get((banco, estrato, par["ctrl"], metrica), {})
            mt = metricas.get((banco, estrato, par["trat"], metrica), {})
            xc = afectadas.get((banco, estrato, par["ctrl"], metrica), set())
            xt = afectadas.get((banco, estrato, par["trat"], metrica), set())
            comunes = set(mc) & set(mt)
            excluidos = ((set(mc) | xc) & (set(mt) | xt)) - comunes

            def por_inst(valores):
                acum = defaultdict(list)
                for (inst, rep), x in valores.items():
                    if (inst, rep) in comunes:
                        acum[inst].append(x)
                return {i: float(np.mean(v)) for i, v in acum.items()}
            ct, tr = por_inst(mc), por_inst(mt)
            clave = f"{banco}|{estrato}|{metrica}|{par['trat']}|{par['ctrl']}"
            res = contrastar(ct, tr, None, clave, repeticiones, True)
            filas.append({"banco": banco, "estrato": estrato, "metrica": metrica, "t": None, "variante": 0,
                          "tratamiento": par["trat"], "control": par["ctrl"], "familia": "secundaria",
                          "hipotesis": par["hipotesis"], "delta": None, "n_reps_trat": None, "n_reps_ctrl": None,
                          "imputadas_trat": None, "imputadas_ctrl": None, "imputadas_ambos": None, **res,
                          "pares_afectados_32b": len(excluidos),
                          "afectados_trat_32b": sum(k in xt and k not in xc for k in excluidos),
                          "afectados_ctrl_32b": sum(k in xc and k not in xt for k in excluidos),
                          "afectados_ambos_32b": sum(k in xc and k in xt for k in excluidos)})
    return filas


def _aplicar_holm_y_decisiones(filas, m_declarado=None, retenidos=()):
    """Holm GLOBAL sobre toda la familia primaria (por variante de reloj) y decisión según 11.2.

    Revisión 3.5 (11.1 y 11.2.9): m es `m_declarado` (sin él, el número de primarios formados) y los primarios sin datos
    o `retenidos` ({(banco, estrato, metrica, tratamiento, control)} de la variante 0) entran en Holm con p = 1. Un
    retenido queda "sin decisión (desborde)", sin p de Holm ni banderas; uno sin datos, "sin datos". Sin retenidos y con
    la familia completa, el resultado es el de siempre. R16: `decision_4` guarda la etiqueta de cuatro niveles antes de
    la de H2. I12: la etiqueta agrega " (entrega parcial del control)" después de " (entrega parcial)"."""
    retenidos = set(retenidos)
    formados = sum(f["familia"] == "primaria" and f["variante"] == 0 for f in filas)

    def retenido(f):
        return f["variante"] == 0 and _clave_contraste(f) in retenidos

    for v in (0, -1, 1):
        prim = [f for f in filas if f["familia"] == "primaria" and f["variante"] == v]
        if not prim:
            continue
        m = m_declarado if m_declarado is not None else max(formados, len(prim))
        sin_p = [f["p_wilcoxon"] is None or retenido(f) for f in prim]
        ajustados = holm([1.0 if s else f["p_wilcoxon"] for f, s in zip(prim, sin_p)], max(m, len(prim)))
        for f, p, s in zip(prim, ajustados, sin_p):
            f["p_holm"] = None if s else p
            f["m_familia"] = m
    for f in filas:
        f.setdefault("p_holm", None)
        f.setdefault("m_familia", None)
        p_dec = f["p_holm"] if f["familia"] == "primaria" else f["p_wilcoxon"]
        if retenido(f):
            f["decision"] = SIN_DECISION_32B
        else:
            f["decision"] = (decidir(p_dec, _ic(f), f["delta"], f["p_tost"]) if f["p_wilcoxon"] is not None
                             else "sin datos")
        f["decision_4"] = f["decision"]
        if f["p_wilcoxon"] is not None and f.get("hipotesis") == "H2" and not retenido(f):
            f["decision"] = etiqueta_h2(f["p_tost_inf"], f["decision"])
        f["significativo"], f["equivalente"] = (banderas(p_dec, f["p_tost"])
                                                if f["p_wilcoxon"] is not None and not retenido(f) else (None, None))
        f["ajuste"] = "Holm (global)" if f["familia"] == "primaria" else "ninguno (descriptivo)"
        f["etiqueta"] = (f["decision"] + (" (entrega parcial)" if f.get("entrega_parcial") else "")
                         + (" (entrega parcial del control)" if f.get("entrega_parcial_control") else ""))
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


def _aplicar_rotulos(filas):
    """Rótulos que acompañan a la etiqueta sin cambiarla, después de los de entrega parcial.

    I12: el de infactibilidad de `_rotulo_infactibilidad`. Revisión 3.5 (11.2.9): un contraste de brecha con pares
    afectados lleva además " (robusta a 32 bits)" o " (no robusta a 32 bits)"."""
    for f in filas:
        f.setdefault("robusta_32b", None)
        for escenario in ESCENARIOS_32B:
            f.setdefault(f"decision_{escenario.lower()}_32b", None)
        if f["variante"] != 0 or not f["metrica"].startswith("gap@"):
            continue
        rotulo = _rotulo_infactibilidad(f)
        if rotulo:
            f["etiqueta"] += f" ({rotulo})"
        if f.get("pares_afectados_32b"):
            f["etiqueta"] += " (robusta a 32 bits)" if f.get("robusta_32b") else " (no robusta a 32 bits)"


# ---------------------------------------------------------------------------
# Factibilidad (D6)
# ---------------------------------------------------------------------------

def tasas_factibilidad(puntos, afectadas=None):
    """Tasas de factibilidad con lecturas certificadas y su denominador. Revisión 3.5: `n_afectadas_32b` cuenta las
    lecturas afectadas por eventos de 32 bits, que no entran en la tasa."""
    afectadas = afectadas or {}
    filas = []
    claves = sorted({k for k in itertools.chain(puntos, afectadas) if k[4] == 0},
                    key=lambda k: (k[0], k[1], k[2], k[3], k[4]))
    for clave in claves:
        banco, estrato, brazo, t, _ = clave
        datos = puntos.get(clave, {})
        n = len(datos)
        fact = sum(b is not None for b, _ in datos.values())
        filas.append({"banco": banco, "estrato": estrato, "brazo": brazo, "t": t, "n_corridas": n,
                      "n_factibles": fact, "tasa": fact / n if n else None,
                      "n_afectadas_32b": len(afectadas.get(clave, {}))})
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


# I13 (auditoría previa a G2): subconjuntos de brazos de las vistas de EARLI. `curvas_sin_rs8` es el de la revisión 3.4
# (los brazos de las curvas salvo RS8), que exige factibilidad en los cuatro ACS y queda casi vacío en 500 nodos;
# `hgs_def_y_nn1` es el único brazo en común con EARLI (el vecino más cercano) frente a HGS-def, y `hgs_dosis_8`, los HGS
# de dosis 8 sin RS8, todos del nivel principal.
SUBCONJUNTOS_EARLI = ("curvas_sin_rs8", "hgs_def_y_nn1", "hgs_dosis_8")


def brazos_subconjunto_earli(brazos, banco, subconjunto, nivel=None):
    """Brazos del plan de un subconjunto de SUBCONJUNTOS_EARLI, en su orden (HGS-def primero en los nuevos)."""
    if subconjunto == "curvas_sin_rs8":
        return brazos_para_earli(brazos, banco, nivel)
    principal = (nivel or nivel_de_brazos(brazos)) if banco == "olist" else "20"
    sufijo = "+cal" if principal == "calibrada" else ""
    bases = {"hgs_def_y_nn1": ("hgs", "nn1-hgs"), "hgs_dosis_8": ("hgs", "km8-hgs", "db8-hgs", "rc8-hgs")}[subconjunto]
    return [b + sufijo for b in bases if b + sufijo in brazos]


def vistas_earli(puntos, brazos_por_banco, subconjunto="curvas_sin_rs8"):
    """Las dos vistas de EARLI: brecha media en el subconjunto común factible y comparación jerárquica, con los
    brazos `brazos_por_banco` del `subconjunto` (columna de cada fila; I13)."""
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
            filas.append({"vista": "subconjunto_comun_factible", "subconjunto": subconjunto, "banco": banco,
                          "estrato": estrato, "t": t, "brazo": a, "n_comun": len(comunes),
                          "media_brecha_pct": float(np.mean(valores)) if valores else None})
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
            filas.append({"vista": "jerarquica_factibilidad_luego_costo", "subconjunto": subconjunto, "banco": banco,
                          "estrato": estrato, "t": t, "brazo": f"{a} vs {control}", "victorias": gan, "empates": emp,
                          "derrotas": per})
    return filas


# ---------------------------------------------------------------------------
# G4 (I13 de la auditoría previa a G2; registro c10.11 propuesto): comparación descriptiva con EARLI
# ---------------------------------------------------------------------------

class ReferenciaEarliAusente(ValueError):
    """Falta verificacion/earli_referencia.json o no es un JSON válido (D-4)."""


# Las mismas claves que exige orquestar_v3.CIFRAS_EARLI antes de congelar G3. Las cifras por estrato y presupuesto van
# como {"sp-100": {"1": 2.5, "6": 1.2}, ...}: estrato y segundos del presupuesto de EARLI.
CIFRAS_EARLI = (("fuente", "tabla_o_figura"), ("fuente", "pagina"), ("presupuestos_s",), ("estratos",),
                ("brecha_hgs_def",), ("efecto_vecino_mas_cercano",))
PUNTOS_DIRECCION_G4 = (1.0, 6.0)
COLUMNAS_G4 = ["banco", "estrato", "t", "en_criterio_g4", "control", "brazo_nn1", "n", "hl_nn1", "ic_hl_lo", "ic_hl_hi",
               "decision", "direccion", "brecha_media_def", "n_brecha_media_def", "brecha_media_def_comun", "n_comun",
               "efecto_relativo", "earli_brecha_hgs_def", "earli_efecto_vecino", "direccion_earli",
               "coincide_direccion"]


def leer_earli(ruta):
    """{"datos", "sha256", "pendientes", "ruta"} de verificacion/earli_referencia.json; ReferenciaEarliAusente si falta o
    no es un JSON válido. Las cifras pendientes no detienen el análisis: G3 no congela sin ellas (orquestar_v3)."""
    ruta = Path(ruta)
    if not ruta.is_file():
        raise ReferenciaEarliAusente(
            f"falta {ruta} (verificacion/earli_referencia.json): el autor transcribe las cifras de EARLI antes de G3 "
            "(D-4); sin el archivo, la comparación de G4 no se puede publicar")
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ReferenciaEarliAusente(f"{ruta} no es un JSON válido ({error}); D-4") from error
    pendientes = []
    for camino in CIFRAS_EARLI:
        valor = datos
        for clave in camino:
            valor = valor.get(clave) if isinstance(valor, dict) else None
        if valor in (None, "", [], {}):
            pendientes.append(".".join(camino))
    return {"ruta": str(ruta), "datos": datos, "sha256": _sha256_archivo(ruta), "pendientes": pendientes}


def _cifra_earli(datos, clave, estrato, t):
    """Cifra de EARLI por estrato y presupuesto, o None si no está transcrita o no es un número."""
    por_estrato = (datos or {}).get(clave)
    valores = por_estrato.get(estrato) if isinstance(por_estrato, dict) else None
    if not isinstance(valores, dict):
        return None
    for llave in (f"{t:g}", str(t), str(int(t)) if float(t).is_integer() else None):
        if llave is not None and isinstance(valores.get(llave), (int, float)) and not isinstance(valores.get(llave), bool):
            return float(valores[llave])
    return None


def _direccion(valor):
    if valor is None:
        return None
    return "negativa" if valor < 0 else "positiva" if valor > 0 else "nula"


def comparacion_g4(contrastes, puntos, earli_filas, plan_brazos, niveles, puntos_control, earli=None):
    """G4, descriptiva (registro c10.11 propuesto por la auditoría): en SP-100 y SP-500, en cada punto de control, el HL
    de HGS-NN1 frente a HGS-def del nivel principal, su dirección (coincide con EARLI, que reporta una aceleración
    moderada, si tiene el mismo signo que su efecto del vecino más cercano), la brecha media de HGS-def en todas las
    instancias (truncada en 100 y con 100 si no hay factible, como las curvas) y en el subconjunto común factible de
    {HGS-def, HGS-NN1}, el efecto relativo (HL / brecha media de HGS-def) y las cifras de EARLI. La dirección del criterio
    se lee a 1 y 6 s (`en_criterio_g4`). Un desacuerdo se informa como limitación: no cambia ninguna etiqueta."""
    brazos = plan_brazos.get("olist", [])
    par = brazos_subconjunto_earli(brazos, "olist", "hgs_def_y_nn1", (niveles or {}).get("olist"))
    if len(par) != 2:
        return []
    control, nn1 = par
    datos = (earli or {}).get("datos")
    por_contraste = {(f["estrato"], f["t"]): f for f in contrastes if f["variante"] == 0
                     and f["metrica"].startswith("gap@") and (f["tratamiento"], f["control"]) == (nn1, control)}
    comun = {(f["estrato"], f["t"]): f for f in earli_filas if f.get("subconjunto") == "hgs_def_y_nn1"
             and f["vista"] == "subconjunto_comun_factible" and f["brazo"] == control}
    filas = []
    for estrato in ESTRATOS_PRIMARIOS:
        for t in puntos_control.get("olist", []):
            lecturas = puntos.get(("olist", estrato, control, t, 0), {})
            if not lecturas and (estrato, t) not in por_contraste:
                continue
            g = [100.0 if b is None else min(b, TECHO_BRECHA) for b, _ in lecturas.values()]
            media = float(np.mean(g)) if g else None
            f = por_contraste.get((estrato, t), {})
            hl = f.get("hl")
            efecto_earli = _cifra_earli(datos, "efecto_vecino_mas_cercano", estrato, t)
            filas.append({
                "banco": "olist", "estrato": estrato, "t": t, "en_criterio_g4": t in PUNTOS_DIRECCION_G4,
                "control": control, "brazo_nn1": nn1, "n": f.get("n"), "hl_nn1": hl, "ic_hl_lo": f.get("ic_hl_lo"),
                "ic_hl_hi": f.get("ic_hl_hi"), "decision": f.get("decision"), "direccion": _direccion(hl),
                "brecha_media_def": media, "n_brecha_media_def": len(g),
                "brecha_media_def_comun": (comun.get((estrato, t)) or {}).get("media_brecha_pct"),
                "n_comun": (comun.get((estrato, t)) or {}).get("n_comun"),
                "efecto_relativo": hl / media if hl is not None and media else None,
                "earli_brecha_hgs_def": _cifra_earli(datos, "brecha_hgs_def", estrato, t),
                "earli_efecto_vecino": efecto_earli, "direccion_earli": _direccion(efecto_earli),
                "coincide_direccion": (None if hl is None or efecto_earli is None
                                       else _direccion(hl) == _direccion(efecto_earli))})
    return filas


def _resumen_de(valores, *estadisticos):
    """{estadístico: valor} de una lista (sin los None): mediana, p10, p90, media, min o max; None si está vacía."""
    valores = [v for v in valores if v is not None]
    funciones = {"mediana": np.median, "media": np.mean, "min": min, "max": max,
                 "p10": lambda v: np.quantile(v, 0.1), "p90": lambda v: np.quantile(v, 0.9)}
    salida = {}
    for e in estadisticos:
        if not valores:
            salida[e] = None
        else:
            x = funciones[e](valores)
            salida[e] = x if e in ("min", "max") else float(x)
    return salida


def _fila_fidelidad(banco, estrato, instancia, brazo, cs):
    tiempos = [c.segundos_semillas for c in cs if c.segundos_semillas is not None]
    caminos = Counter(c.camino for c in cs if c.camino)
    con = sum(bool(c.hay_semilla_factible) for c in cs)
    iny = sum(bool(c.semilla_inyectada) for c in cs)
    fila = {"banco": banco, "estrato": estrato, "brazo": brazo, "n": len(cs), "inyectadas": iny,
            "tasa_inyeccion": iny / len(cs), "con_semilla_factible": con, "tasa_semilla_factible": con / len(cs),
            "camino_principal": caminos.most_common(1)[0][0] if caminos else None,
            "mediana_segundos_semillas": float(np.median(tiempos)) if tiempos else None,
            "p90_segundos_semillas": float(np.quantile(tiempos, 0.9)) if tiempos else None,
            "invalidas": sum(not c.valida for c in cs)}
    # R17 (auditoría previa a G2; sección 6.8 del protocolo): brecha de la mejor semilla factible frente a la
    # referencia de la instancia, semillas y semillas factibles por corrida, rondas de reparación por semilla, exceso de
    # carga antes y después de reparar y diagnósticos de DBSCAN. Los mismos campos que analizar_piloto_g2.fidelidad.
    semillas = [s for c in cs for s in c.semillas_resumen]
    brechas = _resumen_de([c.brecha_semillas for c in cs], "mediana", "p10", "p90")
    factibles = [sum(s[0] for s in c.semillas_resumen) if c.semillas_resumen else c.n_semillas_factibles for c in cs]
    rondas = [s[1] for s in semillas if s[1] is not None]
    distribucion = Counter(rondas)
    fila.update({
        "instancia": instancia, "n_brecha_semilla": sum(c.brecha_semillas is not None for c in cs),
        "brecha_semilla_mediana": brechas["mediana"], "brecha_semilla_p10": brechas["p10"],
        "brecha_semilla_p90": brechas["p90"],
        "semillas_media": float(np.mean([len(c.semillas_resumen) for c in cs])) if semillas else None,
        "semillas_factibles_media": _resumen_de(factibles, "media")["media"],
        "rondas_media": _resumen_de(rondas, "media")["media"], "rondas_max": _resumen_de(rondas, "max")["max"],
        "rondas_distribucion": " ".join(f"{k}:{v}" for k, v in sorted(distribucion.items())) or None,
        **{f"exceso_antes_{k}": v for k, v in _resumen_de([s[2] for s in semillas], "mediana", "max").items()},
        **{f"exceso_despues_{k}": v for k, v in _resumen_de([s[3] for s in semillas], "mediana", "max").items()},
        **{f"n_grupos_{k}": v for k, v in _resumen_de([s[4] for s in semillas], "mediana", "min", "max").items()},
        **{f"n_ruido_{k}": v for k, v in _resumen_de([s[5] for s in semillas], "mediana", "max").items()}})
    return fila


def tasas_inyeccion(corridas):
    """Por (banco, estrato, brazo sembrado): inyección, semilla factible, camino y tiempo de las semillas (A2).

    R17: además, la fidelidad completa de la sección 6.8 (`_fila_fidelidad`) y, en CVRPLIB, una fila por instancia y
    brazo (con `instancia`; la de estrato la deja vacía), después de las filas de estrato de siempre."""
    grupos = defaultdict(list)
    for c in corridas:
        if c.estrato is None or c.hay_semilla_factible is None and c.semilla_inyectada is None:
            continue
        if parsear_brazo(c.metodo)["dosis"] == 0:
            continue
        grupos[(c.banco, c.estrato, c.metodo)].append(c)
    filas = [_fila_fidelidad(banco, estrato, None, brazo, cs) for (banco, estrato, brazo), cs in sorted(grupos.items())]
    por_instancia = defaultdict(list)
    for (banco, estrato, brazo), cs in grupos.items():
        if banco == "cvrplib":
            for c in cs:
                por_instancia[(banco, estrato, c.instancia, brazo)].append(c)
    filas += [_fila_fidelidad(banco, estrato, instancia, brazo, cs)
              for (banco, estrato, instancia, brazo), cs in sorted(por_instancia.items())]
    return filas


def tasas_de_entrega(filas_inyeccion):
    """{(banco, estrato, brazo): proporción con al menos una semilla factible} para el rótulo de entrega parcial (solo
    las filas por estrato, no las de instancia de CVRPLIB)."""
    return {(f["banco"], f["estrato"], f["brazo"]): f["tasa_semilla_factible"] for f in filas_inyeccion
            if f.get("instancia") is None}


# ---------------------------------------------------------------------------
# Reproducibilidad (D7)
# ---------------------------------------------------------------------------

class CampanaCongeladaAusente(ValueError):
    """No se encuentra la campaña congelada o no tiene filas que comparar (R10)."""


# R15: además de HGS-def y ACS-def, se compara Clarke-Wright (determinista: se empareja por instancia).
METODOS_REPRODUCIBILIDAD = ("hgs", "acs")
METODO_DETERMINISTA = "clarke-wright"


def _fila_compacta(fila):
    """Lo que usa la reproducibilidad de una fila, sin rutas ni cargas (R12)."""
    detalle = fila.get("detalle") or {}
    compacta = {clave: fila.get(clave) for clave in ("instancia", "metodo", "semilla", "replica", "semilla_replica",
                                                      "iteraciones", "segundos", "costo")}
    compacta["detalle"] = {"mejor_factible": [{"segundos": e.get("segundos"), "costo": e["costo"]}
                                              for e in detalle.get("mejor_factible") or []]}
    return compacta


def _filas_compactas(ruta, metodos):
    """Filas compactas de un soluciones.jsonl, leídas línea a línea, de los `metodos`."""
    filas = []
    with open(ruta, encoding="utf-8") as f:
        for linea in f:
            if linea.strip():
                fila = json.loads(linea)
                if fila["metodo"] in metodos:
                    filas.append(_fila_compacta(fila))
    return filas


def leer_congelada(raiz):
    """Filas compactas de `bloques/*/datos-*/20s/soluciones.jsonl` de la campaña congelada: HGS-def, ACS-def y
    Clarke-Wright, sin rutas (R12 y R15). R10: falla si no encuentra la carpeta o si no hay ninguna fila."""
    raiz = Path(raiz)
    if not raiz.is_dir():
        raise CampanaCongeladaAusente(f"no se encuentra la campaña congelada {raiz} (R10): la reproducibilidad no se "
                                      "puede calcular sin ella")
    filas = []
    for ruta in sorted(raiz.glob("bloques/*/datos-*/20s/soluciones.jsonl")):
        filas += _filas_compactas(ruta, (*METODOS_REPRODUCIBILIDAD, METODO_DETERMINISTA))
    if not filas:
        raise CampanaCongeladaAusente(f"la campaña congelada {raiz} no tiene filas de hgs, acs ni clarke-wright en "
                                      "bloques/*/datos-*/20s/soluciones.jsonl (R10)")
    return filas


def filas_reproducibilidad(raices, planes):
    """R12: las filas compactas de HGS-def, ACS-def y Clarke-Wright de las campañas de CVRPLIB (la congelada solo tiene
    CVRPLIB), leídas archivo por archivo y sin rutas."""
    filas = []
    for raiz in raices:
        plan = planes.get(str(Path(raiz))) or cargar_plan(raiz)
        if plan["banco"] != "cvrplib":
            continue
        for ruta in listar_soluciones_campana(raiz):
            filas += _filas_compactas(ruta, (*METODOS_REPRODUCIBILIDAD, METODO_DETERMINISTA))
    return filas


def reproducibilidad(filas_nuevas, filas_congeladas):
    """Compara, por (instancia, semilla, método), costos de mejora y razón de iteraciones por segundo.

    R15: Clarke-Wright, que es determinista y no tiene semilla, se empareja solo por instancia. El resumen agrega
    `n_pares_con_eventos` (pares con al menos un evento común) y `prefijo_igual_con_eventos`, porque `prefijo_igual`
    vale verdadero cuando las dos trazas están vacías. Es descriptiva: no cambia ninguna regla."""
    congeladas = {(f["instancia"], int(f["semilla"]), f["metodo"]): f for f in filas_congeladas
                  if f["metodo"] in METODOS_REPRODUCIBILIDAD}
    deterministas = {}
    for f in filas_congeladas:
        if f["metodo"] == METODO_DETERMINISTA:
            deterministas.setdefault(f["instancia"], f)
    pares = []
    for f in filas_nuevas:
        if f["metodo"] in METODOS_REPRODUCIBILIDAD:
            clave = (f["instancia"], _replica(f), f["metodo"])
            antiguo = congeladas.get(clave)
        elif f["metodo"] == METODO_DETERMINISTA:
            clave = (f["instancia"], _replica(f), f["metodo"])
            antiguo = deterministas.get(f["instancia"])
        else:
            continue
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
    for metodo in (*METODOS_REPRODUCIBILIDAD, METODO_DETERMINISTA):
        sub = [p for p in pares if p["metodo"] == metodo]
        razones = [p["razon_ips"] for p in sub if p["razon_ips"] is not None]
        con_eventos = [p for p in sub if p["k_comun"] > 0]
        resumen.append({
            "tipo": "resumen", "instancia": "", "replica": "", "metodo": metodo, "n_pares": len(sub),
            "prefijo_igual": sum(p["prefijo_igual"] for p in sub), "final_igual": sum(p["final_igual"] for p in sub),
            "razon_ips": float(np.median(razones)) if razones else None,
            "razon_ips_p05": float(np.quantile(razones, 0.05)) if razones else None,
            "razon_ips_p95": float(np.quantile(razones, 0.95)) if razones else None,
            "n_pares_con_eventos": len(con_eventos),
            "prefijo_igual_con_eventos": sum(p["prefijo_igual"] for p in con_eventos)})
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
    """Una fila por corrida. Revisión 3.5: PI(T) y el tiempo hasta objetivo quedan en blanco si no están certificados
    (`certificada_integral`, `certificada_ttt`), y se agregan las columnas del registro de 32 bits."""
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
                fila[f"PI@{T:g}"] = integral_primal(c.tiempos, c.brechas, T) if certificada_integral(c, T) else None
            for obj in OBJETIVOS_TTT:
                t_obj, censurado = tiempo_hasta_objetivo(
                    c.tiempos, c.brechas, obj, (presupuestos or {}).get(c.banco, PRESUPUESTO_S))
                fila[f"TTT@{obj:g}"] = t_obj if certificada_ttt(c, t_obj, censurado) else None
        fila.update({"t_cert_32b": c.t_cert, "t_activacion_32b": c.t_activacion, "eventos_srex_32b": c.eventos_srex,
                     "evento_poblacion_32b": c.evento_poblacion, "activaciones_r1_32b": c.activaciones_r1,
                     "activaciones_r2_32b": c.activaciones_r2, "penalizacion_max": c.penalizacion_max_32b,
                     "penalizacion_pedida_max": c.penalizacion_pedida_max, "P_abs": c.P_abs,
                     "q_max_poblacion": c.q_max_poblacion, "q_max_srex": c.q_max_srex,
                     "certificada_por_cotas": c.certificada_por_cotas})
        # R18 e I3 (auditoría previa a G2): condiciones de la corrida, vehículos, brecha al presupuesto (en blanco si
        # no está certificada) y, por punto de control, iteraciones de HGS o colonias y hormigas de ACS.
        presupuesto = (presupuestos or {}).get(c.banco, PRESUPUESTO_S)
        fila.update({"posicion": c.posicion, "inicio_utc": c.inicio_utc, "cpu_python_s": c.cpu_python_s,
                     "cpu_jvm_s": c.cpu_jvm_s, "segundos_inicializacion": c.segundos_inicializacion,
                     "ocupacion_sistema": c.ocupacion_sistema, "vehiculos": c.vehiculos_final,
                     "limite_vehiculos": c.limite_vehiculos,
                     f"brecha@{presupuesto:g}": (brecha_en(c, presupuesto) if c.valida and (
                         c.t_cert is None or presupuesto <= c.t_cert + 1e-12) else None)})
        for t in puntos_control.get(c.banco, []):
            iteraciones, hormigas = c.progreso_en.get(float(t), (None, None))
            fila[f"iter@{t:g}"], fila[f"hormigas@{t:g}"] = iteraciones, hormigas
        fila.update({"marcado": c.marcado, "motivos_marca": c.motivos_marca})
        filas.append(fila)
    return filas


# ---------------------------------------------------------------------------
# I5 (parte de análisis) y R20: marcas de condiciones y estabilidad de la máquina (descriptivas)
# ---------------------------------------------------------------------------

class MarcasInvalidas(ValueError):
    """Un marcas_condiciones.json que no existe, no se puede leer o no es de ninguna campaña analizada."""


def leer_marcas(rutas, planes):
    """{(banco, bloque): {"repetir": [...], "marcar": [...]}} de los marcas_condiciones.json que escribe el orquestador
    en cada campaña de la evaluación (I5). Cada archivo debe ser de una campaña analizada: su `plan_sha256` tiene que
    ser el SHA-256 de su PLAN_V3.json (MarcasInvalidas si no)."""
    por_sha = {}
    for raiz, plan in planes.items():
        ruta_plan = Path(raiz) / "PLAN_V3.json"
        if ruta_plan.is_file():
            por_sha[_sha256_archivo(ruta_plan)] = plan["banco"]
    marcas = {}
    for ruta in rutas or ():
        ruta = Path(ruta)
        try:
            datos = json.loads(ruta.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise MarcasInvalidas(f"no se puede leer el archivo de marcas {ruta} ({error})") from error
        banco = por_sha.get(datos.get("plan_sha256"))
        if banco is None:
            raise MarcasInvalidas(f"las marcas {ruta} no son de ninguna campaña analizada (plan_sha256 "
                                  f"{datos.get('plan_sha256')!r})")
        bloques = datos.get("bloques")
        if not isinstance(bloques, dict):
            raise MarcasInvalidas(f"las marcas {ruta} no traen la marca de cada bloque")
        for bloque, m in bloques.items():
            marcas[(banco, bloque)] = {"repetir": list((m or {}).get("repetir") or []),
                                       "marcar": list((m or {}).get("marcar") or [])}
    return marcas


def _motivos_marca(marca):
    return "; ".join([f"repetir: {x}" for x in marca["repetir"]] + list(marca["marcar"])) or None


def aplicar_marcas(corridas, marcas):
    """R18: cada corrida lleva la marca de su bloque. Un bloque está marcado si tiene algún motivo para marcar (carga
    ajena, sonda lenta, CPU sobre pared baja, lecturas ausentes) o para repetir que siguió pendiente tras las rondas
    de repetición del orquestador. Sin marcas, `marcado` queda en None."""
    con_marcas = {banco for banco, _ in marcas}
    for c in corridas:
        marca = marcas.get((c.banco, c.bloque))
        if marca is not None:
            c.marcado = bool(marca["repetir"] or marca["marcar"])
            c.motivos_marca = _motivos_marca(marca)
        else:
            c.marcado = False if c.banco in con_marcas else None


COLUMNAS_BLOQUES = ["banco", "bloque", "instancia", "replica", "intento", "inicio_utc", "fin_utc", "hora",
                    "segundos_totales", "sonda_inicio_s", "sonda_fin_s", "sonda_inicio_cpu_s", "sonda_fin_cpu_s",
                    "brazo_ips", "ips_hgs_def", "razon_ips_grupo", "marcado", "repetir", "motivos_marca"]


def _instante_utc(texto):
    try:
        valor = datetime.fromisoformat(str(texto))
    except (TypeError, ValueError):
        return None
    return valor if valor.tzinfo is not None else None


def filas_bloques(raices, planes, marcas=None):
    """R20 (parte de análisis), descriptiva: una fila por bloque publicado con su hora, la sonda de trabajo fijo del
    principio y del final, las iteraciones por segundo de HGS-def (`hgs`, el de la calibración, o el del nivel principal
    si el plan no lo tiene) y su razón frente a la mediana de su grupo (la misma instancia en CVRPLIB, el mismo estrato
    en Olist), y la marca de condiciones. La razón frente a P = 1 de la calibración de G2 la escribe el orquestador en
    resultados/evaluacion/operacion/estabilidad.json."""
    marcas = marcas or {}
    filas = []
    for raiz in raices:
        plan = planes.get(str(Path(raiz))) or cargar_plan(raiz)
        for ruta in listar_soluciones_campana(raiz):
            carpeta = ruta.parent
            bloque = carpeta.parent.name
            try:
                datos = json.loads((carpeta / "bloque.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                datos = {}
            spec = datos.get("bloque") or {}
            instancia = spec.get("instancia") or bloque.split("__s")[0]
            ips = datos.get("iteraciones_por_segundo") or {}
            brazo = "hgs" if "hgs" in ips else ("hgs+cal" if "hgs+cal" in ips else None)
            sondas = {k: datos.get(k) if isinstance(datos.get(k), dict) else {} for k in ("sonda_inicio", "sonda_fin")}
            marca = marcas.get((plan["banco"], bloque))
            filas.append({
                "banco": plan["banco"], "bloque": bloque, "instancia": instancia, "replica": spec.get("semilla"),
                "intento": datos.get("intento"), "inicio_utc": datos.get("inicio_utc"), "fin_utc": datos.get("fin_utc"),
                "segundos_totales": datos.get("segundos_totales"),
                "sonda_inicio_s": sondas["sonda_inicio"].get("segundos"), "sonda_fin_s": sondas["sonda_fin"].get("segundos"),
                "sonda_inicio_cpu_s": sondas["sonda_inicio"].get("cpu_s"), "sonda_fin_cpu_s": sondas["sonda_fin"].get("cpu_s"),
                "brazo_ips": brazo, "ips_hgs_def": ips.get(brazo) if brazo else None,
                "marcado": None if marca is None else bool(marca["repetir"] or marca["marcar"]),
                "repetir": None if marca is None else bool(marca["repetir"]),
                "motivos_marca": None if marca is None else _motivos_marca(marca),
                "_grupo": (plan["banco"], instancia if plan["banco"] == "cvrplib" else estrato_de(instancia)),
                "_instante": _instante_utc(datos.get("inicio_utc"))})
    medianas = defaultdict(list)
    for f in filas:
        if isinstance(f["ips_hgs_def"], (int, float)):
            medianas[f["_grupo"]].append(f["ips_hgs_def"])
    medianas = {g: float(np.median(v)) for g, v in medianas.items() if v}
    instantes = [f["_instante"] for f in filas if f["_instante"] is not None]
    origen = min(instantes) if instantes else None
    for f in filas:
        referencia = medianas.get(f["_grupo"])
        f["razon_ips_grupo"] = (f["ips_hgs_def"] / referencia
                                if isinstance(f["ips_hgs_def"], (int, float)) and referencia else None)
        f["hora"] = int((f["_instante"] - origen).total_seconds() // 3600) if f["_instante"] is not None else None
    for f in filas:
        f.pop("_grupo")
        f.pop("_instante")
    return sorted(filas, key=lambda f: (f["banco"], f["hora"] if f["hora"] is not None else -1, f["bloque"]))


def estabilidad_maquina(filas):
    """Resumen descriptivo de `filas_bloques` (R20): por hora, bloques, mediana de la sonda y de la razón de ips; y la
    deriva de la sonda y de la razón entre la primera y la última hora. No cambia ninguna regla ni ningún bloque."""
    horas = defaultdict(list)
    for f in filas:
        if f["hora"] is not None:
            horas[f["hora"]].append(f)

    def mediana(valores):
        valores = [v for v in valores if isinstance(v, (int, float))]
        return float(np.median(valores)) if valores else None

    por_hora = [{"hora": h, "bloques": len(fs),
                 "mediana_sonda_s": mediana([x for f in fs for x in (f["sonda_inicio_s"], f["sonda_fin_s"])]),
                 "mediana_razon_ips": mediana([f["razon_ips_grupo"] for f in fs]),
                 "marcados": sum(bool(f["marcado"]) for f in fs)} for h, fs in sorted(horas.items())]
    sondas = [h["mediana_sonda_s"] for h in por_hora if h["mediana_sonda_s"] is not None]
    razones = [h["mediana_razon_ips"] for h in por_hora if h["mediana_razon_ips"] is not None]
    return {"bloques": len(filas), "por_hora": por_hora,
            "sonda": {"mediana_s": mediana([x for f in filas for x in (f["sonda_inicio_s"], f["sonda_fin_s"])]),
                      "primera_hora_s": sondas[0] if sondas else None, "ultima_hora_s": sondas[-1] if sondas else None,
                      "deriva": sondas[-1] / sondas[0] if sondas and sondas[0] else None},
            "razon_ips": {"primera_hora": razones[0] if razones else None,
                          "ultima_hora": razones[-1] if razones else None}}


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
                      "pares_faltantes", "decision_menos", "decision_mas", "robusta",
                      # Revisión 3.5 (11.2.8 y 11.2.9): pares afectados por eventos de 32 bits y sensibilidades.
                      "pares_afectados_32b", "afectados_trat_32b", "afectados_ctrl_32b", "afectados_ambos_32b",
                      "prop_afectados_32b", "robusta_32b", "decision_s1_32b", "decision_s2_32b", "decision_s3_32b",
                      "decision_s4_32b", "decision_s5_32b",
                      # I12 (auditoría previa a G2): infactibilidad, contraste condicional y entrega del control.
                      "fraccion_imputadas_ambos", "fraccion_solo_ctrl", "fraccion_solo_trat", "p_tost_sin_ambos",
                      "n_ambos_factibles", "hl_ambos_factibles", "ic_hl_lo_ambos_factibles", "ic_hl_hi_ambos_factibles",
                      "p_wilcoxon_ambos_factibles", "p_tost_ambos_factibles", "decision_ambos_factibles",
                      "entrega_tasa_control", "entrega_parcial_control",
                      # R16: la etiqueta de cuatro niveles antes de la de H2.
                      "decision_4"]
# Revisión 3.5 (11.2.9, punto 8): salidas de la aritmética de 32 bits; se escriben siempre, con encabezado.
COLUMNAS_EVENTOS_32B = ["banco", "estrato", "instancia", "replica", "brazo", "tipo", "n", "iteracion", "segundos",
                        "t_cert", "origen_o_fase", "penalizacion_pedida", "penalizacion_aplicada", "distancia", "exceso",
                        "q"]
COLUMNAS_MARGENES_32B = ["banco", "estrato", "brazo", "n_corridas", "con_srex", "con_poblacion", "con_r1", "con_r2",
                         "penalizacion_max", "penalizacion_max_p95", "penalizacion_pedida_max", "q_max_poblacion",
                         "q_max_srex", "q_max_busqueda", "q_max_inyeccion_reforzada", "P_abs_min",
                         "certificadas_por_cotas"]
COLUMNAS_SENSIBILIDAD_32B = ["banco", "estrato", "metrica", "t", "tratamiento", "control", "familia", "hipotesis",
                             "pares_afectados_32b", "prop_afectados_32b", "escenario", "n_pares", "n", "dif_media", "hl",
                             "ic_hl_lo", "ic_hl_hi", "p_wilcoxon", "p_holm", "p_tost", "decision", "robusta_32b",
                             "decision_final"]
FRASE_SIN_EVENTOS_32B = "No hubo eventos de 32 bits ni activaciones de las reglas R1 y R2 en ninguna corrida."


def filas_eventos_32b(corridas):
    """eventos_32b.csv: una fila por corrida y tipo de evento (srex, poblacion) o de activación (r1, r2), con el primero
    de cada tipo y su número (revisión 3.5, 11.2.9, punto 8)."""
    filas = []
    for c in sorted((c for c in corridas if c.registro_32b), key=lambda c: (c.banco, str(c.estrato), c.instancia,
                                                                             c.replica, c.metodo)):
        r = c.registro_32b
        for tipo in ("srex", "poblacion", "r1", "r2"):
            primera = r.get(tipo)
            if primera is None:
                continue
            aplicada = primera.get("aplicada", primera.get("penalizacion"))
            filas.append({"banco": c.banco, "estrato": c.estrato, "instancia": c.instancia, "replica": c.replica,
                          "brazo": c.metodo, "tipo": tipo, "n": 1 if tipo == "poblacion" else (r.get("n") or {}).get(tipo),
                          "iteracion": primera.get("iteracion"), "segundos": primera.get("segundos"),
                          "t_cert": primera.get("t_cert"), "origen_o_fase": primera.get("origen", primera.get("fase")),
                          "penalizacion_pedida": primera.get("pedida"), "penalizacion_aplicada": aplicada,
                          "distancia": primera.get("distancia"), "exceso": primera.get("exceso"), "q": primera.get("q")})
    return filas


def filas_margenes_32b(corridas):
    """margenes_32b.csv: por banco, estrato y brazo, las corridas con registro de 32 bits (HGS y ACS sembrado), las que
    tuvieron cada evento o activación, la penalización máxima aplicada (máximo y percentil 95) y pedida, los márgenes
    máximos, el menor P_abs y las corridas certificadas por cotas (revisión 3.5)."""
    grupos = defaultdict(list)
    for c in corridas:
        if c.registro_32b is not None and c.estrato is not None:
            grupos[(c.banco, c.estrato, c.metodo)].append(c)

    def maximo(valores):
        valores = [v for v in valores if v is not None]
        return max(valores) if valores else None

    filas = []
    for (banco, estrato, brazo), cs in sorted(grupos.items()):
        penalizaciones = [c.penalizacion_max_32b for c in cs if c.penalizacion_max_32b is not None]
        p_abs = [c.P_abs for c in cs if c.P_abs is not None]
        filas.append({"banco": banco, "estrato": estrato, "brazo": brazo, "n_corridas": len(cs),
                      "con_srex": sum(c.eventos_srex > 0 for c in cs), "con_poblacion": sum(c.evento_poblacion for c in cs),
                      "con_r1": sum(c.activaciones_r1 > 0 for c in cs), "con_r2": sum(c.activaciones_r2 > 0 for c in cs),
                      "penalizacion_max": maximo(penalizaciones),
                      "penalizacion_max_p95": float(np.quantile(penalizaciones, 0.95)) if penalizaciones else None,
                      "penalizacion_pedida_max": maximo(c.penalizacion_pedida_max for c in cs),
                      "q_max_poblacion": maximo(c.q_max_poblacion for c in cs),
                      "q_max_srex": maximo(c.q_max_srex for c in cs),
                      "q_max_busqueda": maximo(c.registro_32b.get("q_max_busqueda") for c in cs),
                      "q_max_inyeccion_reforzada": maximo(c.registro_32b.get("q_max_inyeccion_reforzada") for c in cs),
                      "P_abs_min": min(p_abs) if p_abs else None,
                      "certificadas_por_cotas": sum(bool(c.certificada_por_cotas) for c in cs)})
    return filas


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
                    "sin efecto práctico": ("#1b6ca8", "D"), "inconcluso": ("#262626", "o"),
                    # Revisión 3.5 (11.2.9): la quinta etiqueta, de un contraste no robusto a 32 bits.
                    SIN_DECISION_32B: ("#7f7f7f", "x")}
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
    # Revisión 3.5 (11.2.9): las curvas no dibujan las corridas con un evento de 32 bits (t_cert); el informe las lista.
    validas = [c for c in corridas if c.valida and c.estrato is not None and c.t_cert is None]

    def figura(sub, brazos, banco, estrato, principal, titulo, nombre):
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
        ax.set_title(titulo)
        ax.legend(fontsize=7)
        ax.grid(alpha=0.3)
        ruta = Path(salida) / nombre
        fig.tight_layout()
        fig.savefig(ruta, dpi=130)
        plt.close(fig)
        archivos.append(ruta.name)

    for banco, estrato in sorted({(c.banco, c.estrato) for c in validas}):
        sub = [c for c in validas if (c.banco, c.estrato) == (banco, estrato)]
        brazos = brazos_para_curvas(plan_brazos.get(banco, []), banco, niveles.get(banco))
        principal = (niveles.get(banco) or nivel_de_brazos(plan_brazos.get(banco, []))) if banco == "olist" else "20"
        figura(sub, brazos, banco, estrato, principal, f"{banco} {estrato}: brecha del incumbente",
               f"curvas_{banco}_{estrato}.png")
    # I13: HGS-NN1, el único brazo en común con EARLI, frente a HGS-def del nivel principal, en una figura propia.
    for banco, estrato in sorted({(c.banco, c.estrato) for c in validas}):
        par = brazos_subconjunto_earli(plan_brazos.get(banco, []), banco, "hgs_def_y_nn1", niveles.get(banco))
        if len(par) == 2:
            principal = (niveles.get(banco) or nivel_de_brazos(plan_brazos.get(banco, []))) if banco == "olist" else "20"
            figura([c for c in validas if (c.banco, c.estrato) == (banco, estrato)], par, banco, estrato, principal,
                   f"{banco} {estrato}: HGS-NN1 frente a HGS-def (G4)", f"curvas_nn1_{estrato}.png")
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
        # La leyenda nombra siempre las cinco decisiones (la quinta, de la revisión 3.5), aunque falte alguna, para que
        # la clave sea la misma en todas las corridas; se arma con trazos sueltos para no pasar etiquetas por Axes.plot.
        manijas = [Line2D([], [], color=c, marker=m, label=dec) for dec, (c, m) in ESTILOS_DECISION.items()]
        manijas.append(Line2D([], [], color=COLOR_MARGEN, linestyle="--", linewidth=0.8, label="±δ"))
        ax.legend(handles=manijas, fontsize=7, ncol=3, loc="lower left", bbox_to_anchor=(0.0, 1.0),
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
        L += ["Motivos de exclusión por integridad (sección 11.2.8; desde la revisión 3.5 incluyen `sin_registro_32b` y "
              "`registro_32b_incoherente`, y un evento de 32 bits ya no excluye la corrida, ver la sección 10):", ""]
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
    L += _informe_rotulos(primarios)
    pp = extra.get("por_protocolo") or []
    L += ["### Versión por protocolo de los contrastes con entrega parcial (secundaria, sin ajuste)", ""]
    if pp:
        L += [_md(pp, ["estrato", "tratamiento", "control", "n", "victorias", "empates", "derrotas", "hl", "ic_hl_lo",
                       "ic_hl_hi", "p_wilcoxon", "decision"], fmt), ""]
    else:
        L += ["Ningún contraste primario tuvo entrega parcial.", ""]
    L += ["## 3. Fidelidad del tratamiento", ""]
    todas_inyec = extra.get("inyeccion") or []
    inyec = [f for f in todas_inyec if f.get("instancia") is None]
    if inyec:
        L += [_md(inyec, ["banco", "estrato", "brazo", "n", "inyectadas", "tasa_inyeccion", "con_semilla_factible",
                          "tasa_semilla_factible", "camino_principal", "mediana_segundos_semillas",
                          "p90_segundos_semillas", "invalidas"]), ""]
        columnas_r17 = ["n_brecha_semilla", "brecha_semilla_mediana", "brecha_semilla_p10", "brecha_semilla_p90",
                        "semillas_media", "semillas_factibles_media", "rondas_media", "rondas_max",
                        "exceso_antes_mediana", "exceso_antes_max", "exceso_despues_mediana", "exceso_despues_max",
                        "n_grupos_mediana", "n_grupos_min", "n_grupos_max", "n_ruido_mediana", "n_ruido_max"]
        L += ["Fidelidad completa de la sección 6.8 (R17): brecha de la mejor semilla factible frente a la referencia "
              "de su instancia (mediana, p10 y p90), semillas y semillas factibles por corrida, rondas de reparación por "
              "semilla (la distribución está en `inyeccion.csv`), exceso de carga antes y después de reparar y, en "
              "DBSCAN, grupos y puntos de ruido.", "",
              _md(inyec, ["banco", "estrato", "brazo", *columnas_r17]), ""]
        por_instancia = [f for f in todas_inyec if f.get("instancia") is not None]
        if por_instancia:
            L += ["CVRPLIB por instancia (el estrato X junta las 12; así no se esconde X-n120-k6):", "",
                  _md(por_instancia, ["banco", "instancia", "brazo", "n", "tasa_semilla_factible",
                                      "mediana_segundos_semillas", "brecha_semilla_mediana", "semillas_factibles_media",
                                      "rondas_media", "exceso_antes_max", "exceso_despues_max"]), ""]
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
              "CVRPLIB a 8 s o más), con el mismo margen y las mismas etiquetas. Lectura: la regla del registro a de la "
              "revisión 3.4 (sección 13 del protocolo, con lo agregado en el registro c9). Frente al RS8 de su nivel, con "
              "\"mejora\", la semilla espacial de KM8 o DB8 aporta al menos δ sobre partir de 8 soluciones aleatorias "
              "mejoradas; con \"empeora\", rinde al menos δ peor que ellas; con \"sin efecto práctico\", la diferencia "
              "queda dentro de ±δ; con \"inconcluso\", no se puede afirmar ni descartar una diferencia de δ. HGS-RC8 "
              "frente a HGS-RS8 mide una partición por centros al azar, con el mismo constructor, frente a esas 8 "
              "soluciones, y se lee junto con KM8 o DB8 frente a HGS-RC8. RS8 frente a HGS-def mide el efecto de empezar "
              "con 8 soluciones mejoradas sin estructura espacial. Son descriptivos: no confirman ni refutan H1, que se "
              "decide solo en la familia primaria (registro c4); cómo se redacta una H1 confirmada según el mismo método "
              "frente a HGS-RS8 también está en el registro a. El presupuesto total es el mismo en todos los brazos, así "
              "que estos contrastes incluyen la diferencia de tiempo de preparación; RS8 frente a HGS-tiempo[RS8] separa "
              "ese costo.", ""]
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
    todas = extra.get("earli") or []
    earli = [f for f in todas if f.get("subconjunto", "curvas_sin_rs8") == "curvas_sin_rs8"]
    if earli:
        L += ["Vista 1, subconjunto común factible, y vista 2, comparación jerárquica (factibilidad y después costo):", ""]
        L += [_md([f for f in earli if f["vista"] == "subconjunto_comun_factible"],
                  ["banco", "estrato", "t", "brazo", "n_comun", "media_brecha_pct"]), ""]
        L += [_md([f for f in earli if f["vista"] != "subconjunto_comun_factible"],
                  ["banco", "estrato", "t", "brazo", "victorias", "empates", "derrotas"]), ""]
    nuevas = [f for f in todas if f.get("subconjunto", "curvas_sin_rs8") != "curvas_sin_rs8"]
    if nuevas:
        L += ["Subconjuntos agregados antes de G2 (I13): `hgs_def_y_nn1` (HGS-def y HGS-NN1, el único brazo en común con "
              "EARLI) y `hgs_dosis_8` (HGS-def y los HGS de dosis 8 sin RS8), los dos del nivel principal; el de arriba "
              "(`curvas_sin_rs8`) exige factibilidad en los cuatro ACS y puede quedar casi vacío en 500 nodos. La columna "
              "`subconjunto` de `vistas_earli.csv` los distingue.", ""]
        L += [_md([f for f in nuevas if f["vista"] == "subconjunto_comun_factible"],
                  ["subconjunto", "banco", "estrato", "t", "brazo", "n_comun", "media_brecha_pct"]), ""]
        L += [_md([f for f in nuevas if f["vista"] != "subconjunto_comun_factible"],
                  ["subconjunto", "banco", "estrato", "t", "brazo", "victorias", "empates", "derrotas"]), ""]
    L += ["## 7. Reproducibilidad frente a la campaña congelada", ""]
    res = [r for r in repro if r["tipo"] == "resumen"]
    if res and any(r["n_pares"] for r in res):
        L += [_md(res, ["metodo", "n_pares", "prefijo_igual", "final_igual", "razon_ips", "razon_ips_p05", "razon_ips_p95"]), ""]
        L += ["`prefijo_igual` cuenta pares donde la secuencia común de costos de mejora coincide exactamente. "
              "`razon_ips` es la razón de iteraciones por segundo (nuevo sobre congelado), con mediana y percentiles 5 y 95.", ""]
        L += ["La reproducibilidad es descriptiva: no cambia ninguna regla ni ningún contraste (R15). `prefijo_igual` "
              "también cuenta los pares con las dos trazas vacías; `n_pares_con_eventos` y `prefijo_igual_con_eventos` "
              "cuentan solo los pares con al menos un evento común. Clarke-Wright, determinista, se compara por "
              "instancia.", "",
              _md(res, ["metodo", "n_pares", "n_pares_con_eventos", "prefijo_igual_con_eventos", "final_igual"]), ""]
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
    L += ["- R16 (auditoría previa a G2): en la familia primaria, las bandas de reloj usan los "
          f"{REMUESTREOS} remuestreos y la clave de la lectura central, así que \"robusta\" no cambia por ruido de "
          "Monte Carlo. `decision_4` es la etiqueta de cuatro niveles antes de la de H2: deja ver un \"empeora\" que la "
          "etiqueta de H2 de CVRPLIB lee como \"no superioridad\" o \"inconcluso\".",
          "- Revisión 3.5: un par cuya lectura está afectada por un evento de 32 bits no es un par faltante (sección 10).",
          ""]
    L += _informe_32b(corridas, contrastes, extra)
    L += _informe_g4(extra)
    L += _informe_marcas(extra)
    L += _informe_estabilidad(extra)
    return sanear_texto("\n".join(L))


def _informe_marcas(extra):
    """Sección exploratoria de la familia primaria sin los bloques marcados por condiciones (I5)."""
    L = ["## 12. Sensibilidad sin bloques marcados (exploratoria)", ""]
    sin = extra.get("sin_marcados")
    if sin is None:
        return L + ["No se entregaron marcas de condiciones (`--marcas`): no se calcula esta sensibilidad.", ""]
    marcados = extra.get("marcados") or []
    L += [f"Es exploratoria (registro c10.4 propuesto por la auditoría previa a G2): repite la familia primaria sin las "
          f"corridas de los {len(marcados)} bloques marcados (carga ajena, sonda lenta, CPU sobre pared baja o lecturas "
          "ausentes, o una repetición por batería o suspensión que siguió pendiente), sin detenerse por los pares que "
          "faltan, que se cuentan en `pares_faltantes`, y con el m declarado. El análisis primario no cambia. Tabla "
          "completa en `contrastes_primarios_sin_marcados.csv`.", ""]
    if marcados:
        L += ["Bloques marcados: " + ", ".join(marcados) + ".", ""]
    if sin:
        L += [_md(sin, ["estrato", "tratamiento", "control", "n", "pares_faltantes", "hl", "ic_hl_lo", "ic_hl_hi",
                        "p_holm", "decision"], {"p_holm": lambda x: f"{x:.4f}"}), ""]
    return L


def _informe_estabilidad(extra):
    """Lectura descriptiva de la estabilidad de la máquina durante las campañas (R20, parte de análisis)."""
    L = ["## 13. Estabilidad de la máquina (descriptiva)", ""]
    e = extra.get("estabilidad") or {}
    L += ["Lectura descriptiva (R20): no cambia ninguna regla, ningún bloque ni ninguna etiqueta. La sonda es el mismo "
          "trabajo fijo en cada bloque (HGS-def en A-n32-k5, con las mismas iteraciones), al principio y al final; la "
          "razón de iteraciones por segundo de HGS-def es la de cada bloque frente a la mediana de su grupo (la misma "
          "instancia en CVRPLIB, el mismo estrato en Olist). La razón frente a P = 1 de la calibración de G2, con la "
          "pérdida media estimada, está en `resultados/evaluacion/operacion/estabilidad.json`, que escribe el "
          "orquestador. Tabla por bloque en `bloques_v3.csv`.", ""]
    por_hora = e.get("por_hora") or []
    if por_hora:
        sonda = e.get("sonda") or {}
        L += [_md(por_hora, ["hora", "bloques", "marcados", "mediana_sonda_s", "mediana_razon_ips"]), ""]
        if sonda.get("deriva") is not None:
            L += [f"Deriva de la sonda (mediana de la última hora sobre la de la primera): {sonda['deriva']:.3f}.", ""]
    else:
        L += ["Los bloques no traen bloque.json con hora y sondas.", ""]
    return L


def _informe_g4(extra):
    """Sección de G4 (I13; registro c10.11 propuesto por la auditoría): descriptiva, con las cifras de EARLI."""
    L = ["## 11. Comparación con EARLI (G4, descriptiva)", "",
         "G4 es descriptiva (sección 11.3 y registro c10.11 propuesto por la auditoría previa a G2). La dirección es el "
         "signo del HL de HGS-NN1 frente a HGS-def del nivel principal a 1 y 6 s en SP-100 y SP-500, y coincide con "
         "EARLI si tiene el signo de su efecto del vecino más cercano (EARLI reporta una aceleración moderada, es decir, "
         "un HL negativo). Las curvas comparan la brecha media de HGS-def a 1, 6 y 20 s en todas las instancias "
         "(truncada en 100, con 100 sin solución factible, como las curvas) y en el subconjunto común factible de "
         "{HGS-def, HGS-NN1}, por su forma y sin tolerancia numérica (figuras `curvas_nn1_<estrato>.png`). El efecto "
         "relativo es el HL dividido entre la brecha media de HGS-def. Un desacuerdo se informa como limitación: no "
         "repite corridas ni cambia etiquetas ni reglas. Tabla completa en `g4_earli.csv`.", ""]
    referencia = extra.get("referencia_earli")
    if referencia is None:
        L += ["No se entregó `verificacion/earli_referencia.json` (opción `--earli`): las columnas de EARLI quedan "
              "vacías.", ""]
    else:
        L += [f"Cifras de EARLI: `{Path(referencia['ruta']).name}`, SHA-256 `{referencia['sha256']}`.", ""]
        if referencia["pendientes"]:
            L += ["Hay cifras de EARLI pendientes de transcripción (D-4): " + ", ".join(referencia["pendientes"])
                  + ". G3 no congela sin ellas; en una prueba de humo, se publican vacías.", ""]
    g4 = extra.get("g4") or []
    if g4:
        L += [_md(g4, ["estrato", "t", "en_criterio_g4", "brazo_nn1", "control", "n", "hl_nn1", "ic_hl_lo", "ic_hl_hi",
                       "decision", "direccion", "brecha_media_def", "brecha_media_def_comun", "efecto_relativo",
                       "earli_brecha_hgs_def", "earli_efecto_vecino", "coincide_direccion"]), ""]
    else:
        L += ["El plan de Olist no tiene HGS-NN1 y HGS-def del nivel principal: no hay comparación con EARLI.", ""]
    return L


def _informe_rotulos(primarios):
    """Explicación de los rótulos de la etiqueta (I12 de la auditoría previa a G2, registro c10.10) y los contrastes
    primarios que llevan uno de infactibilidad."""
    umbral = f"{100 * UMBRAL_IMPUTADAS:g} %"
    L = ["Rótulos de la etiqueta. Acompañan a la etiqueta y no cambian la etiqueta ni la confirmación de H1 (registro "
         "c4): \"(entrega parcial)\" y \"(entrega parcial del control)\", cuando el brazo sembrado del tratamiento o el "
         "control sembrado (HGS-RC8 o ACS-RC1) tuvo semilla factible en menos del 90 % de sus corridas (la versión por "
         "protocolo filtra entonces los dos brazos sembrados); \"(por infactibilidad común)\", en un \"sin efecto "
         f"práctico\" con más del {umbral} de los pares infactibles en los dos brazos y cuya TOST sin esos pares "
         "(`p_tost_sin_ambos`) no rechaza; \"(mejora de factibilidad)\" o \"(empeora por factibilidad)\", cuando la "
         "fracción de pares con solo el control infactible menos la de pares con solo el tratamiento infactible (o al "
         f"revés, con \"empeora\") supera el {umbral} de los pares y el contraste condicional a los pares factibles en "
         "los dos brazos (columnas `*_ambos_factibles`) no da la misma etiqueta. Con ese rótulo, la mejora o el "
         "empeoramiento se redacta como de factibilidad y el HL por intención de tratar es el valor que decide la "
         "etiqueta, no un tamaño del efecto en costo. El contraste condicional es descriptivo, tiene sesgo de selección y "
         "no confirma nada por sí solo. Con pares afectados por eventos de 32 bits, \"(robusta a 32 bits)\" o \"(no "
         "robusta a 32 bits)\" (sección 10). Los rótulos aparecen en ese orden.", ""]
    con_rotulo = [f for f in primarios if _rotulo_infactibilidad(f)]
    if con_rotulo:
        L += [f"Contrastes primarios con un rótulo de infactibilidad: {len(con_rotulo)} de {len(primarios)}.", "",
              _md(con_rotulo, ["estrato", "tratamiento", "control", "etiqueta", "fraccion_imputadas_ambos",
                               "fraccion_solo_ctrl", "fraccion_solo_trat", "p_tost_sin_ambos", "n_ambos_factibles",
                               "hl_ambos_factibles", "decision_ambos_factibles"]), ""]
    return L


def _informe_32b(corridas, contrastes, extra):
    """Sección "Aritmética de 32 bits" de INFORME_V3.md (revisión 3.5, 11.2.9, punto 8)."""
    L = ["## 10. Aritmética de 32 bits (revisión 3.5)", "",
         "Estimando (sección 11.2.9 del protocolo): el de las secciones 11.1 y 11.2 para el instrumento sin errores "
         "aritméticos (estrategia hipotética, ICH E9(R1)); la infactibilidad conserva su estrategia compuesta (+100 pp) "
         "y la semilla infactible, la intención de tratar. Un evento de SREX o de población no invalida la corrida: sus "
         "lecturas hasta el instante certificado t_cert están certificadas y las posteriores, afectadas. Los contrastes "
         "se forman con los pares de lecturas certificadas; un par afectado no cuenta como faltante. Cada contraste con "
         "pares afectados publica las cotas S1 (favorable al tratamiento) y S2 (desfavorable), con un tope fijo, y las "
         "sensibilidades S3 (lo observado), S4 (la regla de la revisión 3.4 sin detención) y S5 (sin las lecturas "
         "posteriores a una activación). Es robusto a 32 bits si su etiqueta coincide con las de S1 y S2; con más del "
         f"{100 * UMBRAL_AFECTADOS_32B:g} % de sus pares planificados afectados y una etiqueta no robusta queda "
         f"\"{SIN_DECISION_32B}\" y, si es primario, entra en Holm con p = 1 y el m declarado. Las activaciones de R1 y "
         "R2 no son eventos: forman parte del instrumento declarado.", "",
         "Márgenes por banco, estrato y brazo (`margenes_32b.csv`; certificadas por cotas: corridas con P_abs nulo o con "
         "penalización máxima menor o igual que P_abs, en las que ningún costo penalizado pudo envolver):", ""]
    margenes = extra.get("margenes_32b") or []
    if margenes:
        L += [_md(margenes, ["banco", "estrato", "brazo", "n_corridas", "con_srex", "con_poblacion", "con_r1", "con_r2",
                             "penalizacion_max", "penalizacion_pedida_max", "q_max_poblacion", "q_max_srex",
                             "q_max_busqueda", "q_max_inyeccion_reforzada", "P_abs_min", "certificadas_por_cotas"]), ""]
    else:
        L += ["Ninguna corrida trae registro de 32 bits.", ""]
    eventos = extra.get("eventos_32b") or []
    if not eventos:
        L += [FRASE_SIN_EVENTOS_32B, ""]
        return L
    L += ["Eventos y activaciones (`eventos_32b.csv`; una fila por corrida y tipo, con el primero de cada tipo):", "",
          _md(eventos, ["banco", "estrato", "instancia", "replica", "brazo", "tipo", "n", "iteracion", "segundos",
                        "t_cert", "origen_o_fase", "penalizacion_pedida", "penalizacion_aplicada", "q"]), ""]
    afectados = [dict(f, contraste=f"{f['tratamiento']} vs {f['control']}") for f in contrastes
                 if f["variante"] == 0 and f["metrica"].startswith("gap@") and f.get("pares_afectados_32b")]
    if afectados:
        L += ["Contrastes de brecha con pares afectados y sus sensibilidades (`sensibilidad_32b.csv`, que trae además "
              "las estimaciones de cada escenario):", "",
              _md(afectados, ["banco", "estrato", "metrica", "contraste", "familia", "pares_afectados_32b",
                              "prop_afectados_32b", "decision", "decision_s1_32b", "decision_s2_32b", "decision_s3_32b",
                              "decision_s4_32b", "decision_s5_32b", "robusta_32b"]), ""]
        acoplados = [f for f in contrastes if f["variante"] == 0 and f["familia"] == "primaria"
                     and not f.get("pares_afectados_32b") and f.get("robusta_32b") is not None]
        if acoplados:
            L += [f"Además, {len(acoplados)} contrastes primarios sin pares afectados tienen sus sensibilidades en "
                  "`sensibilidad_32b.csv`, porque Holm acopla toda la familia.", ""]
    else:
        L += ["Ningún contraste de brecha tiene pares afectados: las activaciones no cambian las lecturas.", ""]
    excluidas = sorted((c for c in corridas if c.valida and c.estrato is not None and c.t_cert is not None),
                       key=lambda c: (c.banco, c.estrato, c.instancia, c.replica, c.metodo))
    if excluidas:
        L += ["Las curvas no dibujan estas corridas con evento: " + ", ".join(
            f"{c.instancia} ({c.metodo})" if c.banco == "olist" else f"{c.instancia}/{c.replica} ({c.metodo})"
            for c in excluidas) + ".", ""]
    return L


def entorno_analisis():
    """Versiones con que corrió el análisis (R7): Python, NumPy, SciPy y Matplotlib (None si no se puede leer)."""
    import scipy
    try:
        from importlib.metadata import version
        matplotlib = version("matplotlib")
    except Exception:  # noqa: BLE001 (descriptivo: nunca detiene el análisis)
        matplotlib = None
    return {"python": sys.version, "numpy": np.__version__, "scipy": scipy.__version__, "matplotlib": matplotlib}


def procedencia(archivos_entrada, directorio_salida, codigo):
    return {
        "entradas": {str(p): _sha256_archivo(p) for p in sorted(set(map(str, archivos_entrada))) if Path(p).exists()},
        "salidas": {p.name: _sha256_archivo(p) for p in sorted(Path(directorio_salida).glob("*"))
                    if p.is_file() and p.name != "procedencia_analisis.json"},
        "codigo": {p.name: _sha256_archivo(p) for p in codigo if Path(p).exists()},
    }


def analizar(campanas, congelada, salida, resolver=None, datos_dir=None, remuestreos=REMUESTREOS,
             remuestreos_sens=REMUESTREOS_SENSIBILIDAD, con_figuras=True, permitir_iteraciones=False,
             umbral_faltantes=UMBRAL_FALTANTES, earli=None, datos_olist=None, argv=None, marcas=None):
    """Análisis completo de una o más campañas v3. `earli` es verificacion/earli_referencia.json (I13): si se da y
    falta, el análisis se detiene con ReferenciaEarliAusente antes de escribir nada; sin él, G4 se publica sin las
    cifras de EARLI. `datos_olist` es la carpeta donde buscar los .npz de Olist por nombre (R6), y `argv`, los
    argumentos de la línea de comandos que guarda la procedencia (R7; por defecto, sys.argv). `marcas` son los
    marcas_condiciones.json de las campañas (I5): con ellas, corridas_v3.csv lleva la marca de cada bloque y se publica,
    como exploratoria, la familia primaria sin los bloques marcados (contrastes_primarios_sin_marcados.csv)."""
    referencia_earli = None if earli is None else leer_earli(earli)
    # R10: si se pide la campaña congelada y no está (o no tiene filas), el análisis falla antes de escribir nada.
    congeladas = leer_congelada(congelada) if congelada else None
    salida = Path(salida)
    salida.mkdir(parents=True, exist_ok=True)
    datos_leidos = {}
    corridas, planes, archivos = cargar_campanas(campanas, resolver, datos_dir, datos_olist=datos_olist,
                                                 leidos=datos_leidos)
    marcas_bloques = leer_marcas(marcas, planes) if marcas else {}
    archivos += [Path(m) for m in marcas or ()]
    aplicar_marcas(corridas, marcas_bloques)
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
    # Revisión 3.5 (11.2.9): `puntos` tiene solo lecturas certificadas; las afectadas por eventos de 32 bits van aparte.
    afectadas = {}
    puntos = construir_puntos(corridas, puntos_control, presupuestos=presupuestos, afectadas=afectadas)
    topes = topes_estrato(puntos)
    inyeccion = tasas_inyeccion(corridas)
    sensibilidades = []
    contrastes = calcular_contrastes(
        puntos, corridas, plan_brazos, puntos_control, remuestreos, remuestreos_sens, familia=familia,
        planificados=planificados_desde_planes(planes, corridas), umbral_faltantes=umbral_faltantes,
        entrega=tasas_de_entrega(inyeccion), presupuestos=presupuestos, niveles=niveles, afectadas=afectadas,
        sensibilidades=sensibilidades)
    if familia is not None:
        obtenida = {(f["estrato"], f["tratamiento"], f["control"]) for f in contrastes
                    if f["familia"] == "primaria" and f["variante"] == 0}
        if obtenida != familia:
            raise FamiliaPrimariaIncompleta(
                f"la familia primaria declarada tiene {len(familia)} contrastes y se calcularon {len(obtenida)}; "
                f"faltan: {sorted(familia - obtenida)}; sobran: {sorted(obtenida - familia)}")
    por_protocolo = calcular_por_protocolo(puntos, corridas, contrastes, remuestreos)
    sin_marcados = None
    if marcas:
        # I5 (registro c10.4 propuesto): exploratoria; la familia primaria sin los bloques marcados, sin detenerse por
        # los pares que faltan (quedan en pares_faltantes) y con el m declarado. El análisis primario no cambia.
        limpias = [c for c in corridas if not c.marcado]
        afectadas_sin = {}
        puntos_sin = construir_puntos(limpias, puntos_control, presupuestos=presupuestos, afectadas=afectadas_sin)
        sin_marcados = [f for f in calcular_contrastes(
            puntos_sin, limpias, plan_brazos, puntos_control, remuestreos, remuestreos_sens, familia=familia,
            planificados=planificados_desde_planes(planes, corridas), umbral_faltantes=1.0,
            entrega=tasas_de_entrega(inyeccion), presupuestos=presupuestos, niveles=niveles, afectadas=afectadas_sin,
            solo_primarios=True) if f["familia"] == "primaria" and f["variante"] == 0]
    pares_est = defaultdict(list)
    for f in contrastes:
        if f["variante"] == 0 and f["metrica"].startswith("gap@"):
            pares_est[(f["banco"], f["estrato"], f["t"])].append({"trat": f["tratamiento"], "ctrl": f["control"]})
    factibilidad = tasas_factibilidad(puntos, afectadas)
    fact_contrastes = contrastes_factibilidad(puntos, pares_est)
    eventos_32b, margenes_32b = filas_eventos_32b(corridas), filas_margenes_32b(corridas)
    condicionales = medias_condicionales(puntos)
    earli = [fila for subconjunto in SUBCONJUNTOS_EARLI
             for fila in vistas_earli(puntos, {b: brazos_subconjunto_earli(a, b, subconjunto, niveles.get(b))
                                               for b, a in plan_brazos.items()}, subconjunto)]
    g4 = comparacion_g4(contrastes, puntos, earli, plan_brazos, niveles, puntos_control, referencia_earli)
    repro = []
    if congeladas is not None:
        # R12: solo las filas de HGS-def, ACS-def y Clarke-Wright de CVRPLIB, sin rutas.
        archivos += sorted(Path(congelada).glob("bloques/*/datos-*/20s/soluciones.jsonl"))
        repro = reproducibilidad(filas_reproducibilidad(campanas, planes), congeladas)
    escribir_csv(salida / "corridas_v3.csv", filas_corridas(corridas, puntos_control, presupuestos))
    escribir_csv(salida / "puntos_control.csv", filas_puntos(puntos))
    escribir_csv(salida / "por_instancia.csv", filas_por_instancia(puntos))
    nominales = [f for f in contrastes if f["variante"] == 0]
    escribir_csv(salida / "contrastes_primarios.csv", [f for f in nominales if f["familia"] == "primaria"], COLUMNAS_CONTRASTE)
    escribir_csv(salida / "contrastes_secundarios.csv", [f for f in nominales if f["familia"] == "secundaria"], COLUMNAS_CONTRASTE)
    escribir_csv(salida / "contrastes_por_protocolo.csv", por_protocolo, COLUMNAS_CONTRASTE)
    if sin_marcados is not None:
        escribir_csv(salida / "contrastes_primarios_sin_marcados.csv", sin_marcados, COLUMNAS_CONTRASTE)
    bloques = filas_bloques(campanas, planes, marcas_bloques)
    estabilidad = estabilidad_maquina(bloques)
    escribir_csv(salida / "bloques_v3.csv", bloques, COLUMNAS_BLOQUES)
    escribir_csv(salida / "factibilidad.csv", factibilidad + [{**m, "tipo": "contraste"} for m in fact_contrastes],
                 ["tipo", "banco", "estrato", "brazo", "t", "n_corridas", "n_factibles", "tasa", "prueba", "n_instancias",
                  "solo_tratamiento", "solo_control", "dif_tasa_media", "p_factibilidad", "n_afectadas_32b"])
    escribir_csv(salida / "eventos_32b.csv", eventos_32b, COLUMNAS_EVENTOS_32B)
    escribir_csv(salida / "margenes_32b.csv", margenes_32b, COLUMNAS_MARGENES_32B)
    escribir_csv(salida / "sensibilidad_32b.csv", sensibilidades, COLUMNAS_SENSIBILIDAD_32B)
    escribir_csv(salida / "inyeccion.csv", inyeccion)
    escribir_csv(salida / "medias_condicionales.csv", condicionales)
    escribir_csv(salida / "vistas_earli.csv", earli, ["vista", "subconjunto", "banco", "estrato", "t", "brazo", "n_comun",
                                                    "media_brecha_pct", "victorias", "empates", "derrotas"])
    escribir_csv(salida / "g4_earli.csv", g4, COLUMNAS_G4)
    escribir_csv(salida / "reproducibilidad.csv", repro,
                 ["tipo", "instancia", "replica", "metodo", "n_pares", "k_comun", "prefijo_igual", "primer_desacuerdo",
                  "n_nuevo", "n_congelado", "final_igual", "iter_nuevo", "iter_congelado", "ips_nuevo",
                  "ips_congelado", "razon_ips", "razon_ips_p05", "razon_ips_p95", "n_pares_con_eventos",
                  "prefijo_igual_con_eventos"])
    figuras = curvas_y_bosque(corridas, contrastes, plan_brazos, salida, presupuestos, niveles) if con_figuras else []
    (salida / "INFORME_V3.md").write_text(
        generar_informe(corridas, planes, contrastes, factibilidad, fact_contrastes, repro, figuras,
                        {"por_protocolo": por_protocolo, "inyeccion": inyeccion, "medias_condicionales": condicionales,
                         "earli": earli, "nivel_olist": nivel, "eventos_32b": eventos_32b,
                         "margenes_32b": margenes_32b, "g4": g4, "referencia_earli": referencia_earli,
                         "sin_marcados": sin_marcados, "marcados": sorted({c.bloque for c in corridas if c.marcado}),
                         "estabilidad": estabilidad}),
        encoding="utf-8")
    prov = procedencia(archivos, salida, [Path(__file__), ROOT / "piloto.py", ROOT / "olist_datos.py"])
    prov["campanas"] = {k: {"banco": p["banco"], "hashes": p.get("hashes")} for k, p in planes.items()}
    # R7 (auditoría previa a G2): entorno, argumentos, hora y datos leídos con su SHA-256.
    prov["entorno"] = entorno_analisis()
    prov["argv"] = list(sys.argv if argv is None else argv)
    prov["tiempo_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    prov["datos_olist"] = None if datos_olist is None else str(datos_olist)
    prov["datos_leidos"] = dict(sorted(datos_leidos.items()))
    # D-3: los umbrales del análisis con que se calcularon las salidas (los provisionales, nombrados).
    prov["umbrales"] = {"umbral_faltantes": umbral_faltantes, "umbral_entrega": UMBRAL_ENTREGA,
                        "umbral_afectados_32b": UMBRAL_AFECTADOS_32B, "umbral_imputadas": UMBRAL_IMPUTADAS,
                        "provisionales": list(UMBRALES_PROVISIONALES)}
    # I13: el SHA-256 de las cifras de EARLI con que se calculó G4 (CONGELADO_G3.json guarda el mismo).
    prov["earli_referencia"] = (None if referencia_earli is None else
                                {k: referencia_earli[k] for k in ("ruta", "sha256", "pendientes")})
    (salida / "procedencia_analisis.json").write_text(json.dumps(prov, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return {"corridas": corridas, "contrastes": contrastes, "factibilidad": factibilidad, "mcnemar": fact_contrastes,
            "factibilidad_contrastes": fact_contrastes, "reproducibilidad": repro, "inyeccion": inyeccion,
            "por_protocolo": por_protocolo, "medias_condicionales": condicionales, "earli": earli,
            "afectadas": afectadas, "sensibilidad_32b": sensibilidades, "eventos_32b": eventos_32b,
            "margenes_32b": margenes_32b, "g4": g4, "sin_marcados": sin_marcados, "bloques": bloques,
            "estabilidad": estabilidad}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--campanas", nargs="+", required=True, type=Path)
    p.add_argument("--congelada", type=Path)
    p.add_argument("--salida", required=True, type=Path)
    p.add_argument("--datos", type=Path, help="directorio con procedencia.json y los .vrp (por defecto codigo/datos)")
    p.add_argument("--remuestreos", type=int, default=REMUESTREOS)
    p.add_argument("--remuestreos-sensibilidad", type=int, default=REMUESTREOS_SENSIBILIDAD)
    p.add_argument("--permitir-iteraciones", action="store_true", help="Solo diagnóstico: planes limitados por iteraciones.")
    p.add_argument("--umbral-faltantes", type=float, default=UMBRAL_FALTANTES,
                   help="Fracción de pares faltantes por integridad que detiene el análisis (11.2.8). Solo el análisis "
                        "suplementario del punto 11.2.10 usa otro valor (1: no se detiene).")
    p.add_argument("--earli", type=Path, metavar="JSON",
                   help="verificacion/earli_referencia.json con las cifras de EARLI para G4 (I13); si falta, se detiene")
    p.add_argument("--datos-olist", type=Path, metavar="DIR",
                   help="carpeta donde buscar por nombre los .npz de Olist, con el SHA-256 del plan (R6)")
    p.add_argument("--marcas", nargs="+", type=Path, metavar="JSON",
                   help="marcas_condiciones.json de las campañas (I5): marca de cada corrida y sensibilidad "
                        "exploratoria sin los bloques marcados")
    a = p.parse_args(argv)
    analizar(a.campanas, a.congelada, a.salida, datos_dir=a.datos, remuestreos=a.remuestreos,
             remuestreos_sens=a.remuestreos_sensibilidad,
             permitir_iteraciones=a.permitir_iteraciones, umbral_faltantes=a.umbral_faltantes, earli=a.earli,
             datos_olist=a.datos_olist, argv=list(sys.argv[1:] if argv is None else argv), marcas=a.marcas)
    print(f"Análisis escrito en {a.salida}")


if __name__ == "__main__":
    main()

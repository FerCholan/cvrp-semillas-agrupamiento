"""Comparación CVRP reproducible sobre los archivos fijados de CVRPLIB."""

import argparse
import copy
import csv
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
from importlib.metadata import version
import json
import math
from pathlib import Path
import platform
import sys
import warnings
from time import perf_counter, process_time

import numpy as np
import pyvrp.search
import tomli
from vrplib.parse import parse_solution, parse_vrplib
from pyvrp import (
    Client, CostEvaluator, GeneticAlgorithm, GeneticAlgorithmParams, PenaltyManager,
    PenaltyParams, Population, PopulationParams, ProblemData,
    RandomNumberGenerator, Solution, VehicleType,
)
from pyvrp.crossover import selective_route_exchange
from pyvrp.diversity import broken_pairs_distance
from pyvrp.search import LocalSearch, NeighbourhoodParams, compute_neighbours
from pyvrp.stop import MaxIterations
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import csr_matrix, eye, kron, vstack
from scipy.spatial.distance import cdist
from sklearn.cluster import DBSCAN, KMeans
from sklearn.neighbors import NearestNeighbors
from threadpoolctl import threadpool_limits

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "datos"
CONFIG = ROOT / "fuentes" / "PyVRP" / "configs" / "cvrp.toml"
METHODS = ("hgs", "kmeans-hgs", "dbscan-hgs", "acs", "kmeans-acs", "dbscan-acs", "clarke-wright")
RANDOM_CENTRES = "centros-aleatorios-hgs"
HGS_SEED_METHODS = (RANDOM_CENTRES, "kmeans-hgs", "dbscan-hgs")
HGS_SEED_MODES = ("historico", "respaldo", "acotado", "anytime")
DEFAULT_PREPARATION_FRACTION = 0.20
DETERMINISTIC_METHODS = ("clarke-wright", "clarke-wright-dirigido")
MULTIPLICADORES_REPARACION = (1, 4, 16)  # protocolo 3.3, por ronda
TOPE_PENALIZADO = 2 ** 31 - 1
INTERVALO_GUARDIA = 50  # iteraciones entre revisiones de la guardia de desbordamiento (M3)
REGLA_32B = "3.5"  # aritmética de 32 bits (revisión 3.5 del protocolo, sección 12)
# Muestreo del progreso de HGS (auditoría previa a G2, I3): una muestra en la primera llamada del criterio de parada de
# cada intervalo [m·PASO, (m + 1)·PASO) del reloj de la traza. Valor por defecto de la lista D-3 de la auditoría.
PASO_PROGRESO_S = 0.25
ACS_V3_METHODS = ("km1-acs", "db1-acs", "rc1-acs")
ACS_METHODS = ("acs", "kmeans-acs", "dbscan-acs", "centros-aleatorios-acs", *ACS_V3_METHODS)
_HGS_V3_BASE = (
    "hgs", "km1-hgs", "db1-hgs", "rc1-hgs", "km8-hgs", "db8-hgs", "rc8-hgs", "nn1-hgs", "cw1-hgs",
    "rs8-hgs",  # control RS8 (revisión 3.4): las 8 últimas aleatorias de la corrida, mejoradas; solo dosis 8
)
METODOS_V3 = (
    *_HGS_V3_BASE, *(nombre + "+cal" for nombre in _HGS_V3_BASE),
    "acs", *ACS_V3_METHODS,
    "clarke-wright", "clarke-wright-dirigido",
)
_PREFIJOS_V3 = {
    "km": "kmeans", "db": "dbscan", "rc": "aleatorios", "nn": "vecino", "cw": "ahorros",
    "rs": "soluciones_aleatorias",  # igual a semillas.METODO_ALEATORIAS (una prueba los ata)
}

import semillas  # noqa: E402  (módulo puro del mismo directorio)

sys.path.insert(0, str(ROOT / "fuentes" / "VeRyPy"))
from verypy.classic_heuristics.parallel_savings import parallel_savings_init
from verypy.util import sol2routes


@dataclass
class Instance:
    name: str
    coords: np.ndarray
    amounts: np.ndarray
    capacity: int
    fleet: int
    distances: np.ndarray
    reference: float | None
    eval_distances: np.ndarray | None = None
    scale: int = 1
    testbed: str = "cvrplib"

    def eval_cost(self, routes):
        matrix = self.distances if self.eval_distances is None else self.eval_distances
        return float(sum(
            matrix[left, right]
            for route in routes
            for left, right in zip([0, *route], [*route, 0])
        ))

    def gap_pct(self, routes):
        if self.reference is None:
            return None
        return 100 * (self.eval_cost(routes) / self.reference - 1)

    def check(self, routes):
        customers = [customer for route in routes for customer in route]
        coverage = sorted(customers) == list(range(1, len(self.coords)))
        if any(customer < 1 or customer >= len(self.coords) for customer in customers):
            raise ValueError(f"{self.name}: índice de cliente fuera de rango")
        loads = [sum(int(self.amounts[customer]) for customer in route) for route in routes]
        distance = sum(
            int(self.distances[left, right])
            for route in routes
            for left, right in zip([0, *route], [*route, 0])
        )
        errors = []
        if not coverage or any(not route for route in routes):
            errors.append("cobertura")
        if any(load > self.capacity for load in loads):
            errors.append("capacidad")
        if len(routes) > self.fleet:
            errors.append("flota")
        return distance, loads, errors


def parsear_metodo(nombre):
    """Devuelve (metaheuristica, inicializacion, dosis, penalizacion) de un nombre de METODOS_V3."""
    if nombre not in METODOS_V3:
        raise ValueError(f"Método v3 no admitido: {nombre}")
    base, calibrada = (nombre[:-4], True) if nombre.endswith("+cal") else (nombre, False)
    penalizacion = "calibrada" if calibrada else "fija"
    if base in ("hgs", "acs", "clarke-wright", "clarke-wright-dirigido"):
        return base, None, 0, penalizacion
    prefijo, metaheuristica = base.split("-")
    return metaheuristica, _PREFIJOS_V3[prefijo[:2]], int(prefijo[2:]), penalizacion


def penalizacion_calibrada(instance):
    """max(1, round(media de arcos fuera de la diagonal / media de demandas de clientes))."""
    distancias = np.asarray(instance.distances, dtype=np.float64)
    n = len(distancias)
    fuera = (distancias.sum() - np.trace(distancias)) / (n * (n - 1))
    return max(1, int(round(float(fuera / np.mean(instance.amounts[1:])))))


def load_instance(name, hashes):
    texts = {}
    for suffix in (".vrp", ".sol"):
        path = DATA / (name + suffix)
        content = path.read_bytes()
        if sha256(content).hexdigest() != hashes[path.name]:
            raise ValueError(f"{path.name}: SHA-256 distinto del manifiesto")
        texts[suffix] = content.decode("utf-8-sig")
    raw = parse_vrplib(texts[".vrp"])
    ref = parse_solution(texts[".sol"])
    if (raw["type"], raw["edge_weight_type"], raw["depot"].tolist()) != ("CVRP", "EUC_2D", [0]):
        raise ValueError(f"{name}: se espera CVRP EUC_2D con depósito 1")
    coords, amounts = raw["node_coord"], raw["demand"]
    fleet = int(name.rsplit("-k", 1)[1])
    capacity = int(raw["capacity"])
    if (coords.shape != (raw["dimension"], 2) or amounts.shape != (len(coords),)
        or not np.isfinite(coords).all() or not np.equal(coords, np.rint(coords)).all()
        or not np.isfinite(amounts).all() or not np.equal(amounts, np.rint(amounts)).all()
        or not 1 <= fleet < len(coords) or capacity <= 0 or amounts[0] != 0
        or np.any(amounts < 0) or np.any(amounts > capacity) or int(ref["cost"]) <= 0):
        raise ValueError(f"{name}: coordenadas, demandas, flota o referencia incompatibles")
    # vrplib preserves physical row order after removing IDs. Refuse a file
    # whose IDs would give the two independent readers different semantics.
    source = texts[".vrp"].splitlines()
    for section in ("NODE_COORD_SECTION", "DEMAND_SECTION"):
        first = next(i for i, line in enumerate(source) if line.strip() == section) + 1
        records = [line.split() for line in source[first:] if line.strip()][:len(coords)]
        if [int(row[0]) for row in records] != list(range(1, len(coords) + 1)):
            raise ValueError(f"{name}: IDs fuera de orden en {section}")
    distances = np.floor(cdist(coords, coords) + 0.5).astype(np.int64)
    instance = Instance(name, coords, amounts, capacity, fleet, distances, int(ref["cost"]))
    distance, _, errors = instance.check(ref["routes"])
    if errors or distance != instance.reference:
        raise ValueError(f"{name}: referencia incompatible ({errors}, {distance})")
    return instance


def initial_centres(instance, method, seed, eps_factor):
    method = method.removesuffix("-acs") + "-hgs" if method.endswith("-acs") else method
    people = instance.coords[1:]
    if method == RANDOM_CENTRES:
        indices = np.random.default_rng(seed).choice(
            len(people), size=instance.fleet, replace=False
        )
        return people[indices], {"clientes_centro": (indices + 1).tolist()}
    if method == "kmeans-hgs":
        model = KMeans(n_clusters=instance.fleet, n_init=10, random_state=seed).fit(people)
        return model.cluster_centers_, {"grupos_crudos": len(set(model.labels_))}

    if method != "dbscan-hgs":
        raise ValueError(f"Método de centros no admitido: {method}")
    min_samples = 4
    neighbours = NearestNeighbors(n_neighbors=min(min_samples, len(people))).fit(people)
    distances = neighbours.kneighbors(people, return_distance=True)[0]
    eps = max(float(np.median(distances[:, -1])) * eps_factor, 1e-9)
    labels = DBSCAN(eps=eps, min_samples=min_samples).fit_predict(people)
    groups = [people[labels == label] for label in np.unique(labels) if label >= 0]
    groups.sort(key=len, reverse=True)
    centres = [group.mean(axis=0) for group in groups[:instance.fleet]]
    available = np.ones(len(people), dtype=bool)
    while len(centres) < instance.fleet:
        anchors = np.asarray(centres or [instance.coords[0]])
        distance = cdist(people, anchors).min(axis=1)
        distance[~available] = -1
        index = int(distance.argmax())
        centres.append(people[index])
        available[index] = False
    return np.asarray(centres), {
        "grupos_crudos": len(groups),
        "ruido_dbscan": int(np.count_nonzero(labels < 0)),
        "eps_dbscan": eps,
    }


def seeded_routes(instance, method, seed, eps_factor, deadline):
    if perf_counter() >= deadline:
        return None, {"reparacion": "sin_tiempo"}
    centres, details = initial_centres(instance, method, seed, eps_factor)
    costs = cdist(instance.coords[1:], centres)
    customers, slots = costs.shape
    amounts = instance.amounts[1:]
    assignments = costs.argmin(axis=1)
    details["reparacion"] = "innecesaria"
    if np.any(np.bincount(assignments, weights=amounts, minlength=slots) > instance.capacity):
        if perf_counter() >= deadline:
            return None, {**details, "reparacion": "sin_tiempo"}
        once = kron(eye(customers), np.ones((1, slots)), format="csr")
        capacity = kron(csr_matrix(amounts.reshape(1, -1)), eye(slots), format="csr")
        constraint = LinearConstraint(
            vstack([once, capacity], format="csr"),
            np.r_[np.ones(customers), np.zeros(slots)],
            np.r_[np.ones(customers), np.full(slots, instance.capacity)],
        )
        integrality = np.ones(customers * slots)
        bounds = Bounds(0, 1)
        available = min(5.0, deadline - perf_counter())
        if available <= 0:
            return None, {**details, "reparacion": "sin_tiempo"}
        repair_started = perf_counter()
        with warnings.catch_warnings():
            # SciPy 1.15.3 forwards this option to its bundled HiGHS.
            warnings.filterwarnings("ignore", message=r"Unrecognized options detected: .*threads", category=RuntimeWarning)
            result = milp(costs.ravel(), integrality=integrality, bounds=bounds, constraints=constraint,
                          options={"time_limit": available, "mip_rel_gap": 0.02, "threads": 1})
        details["segundos_reparacion"] = perf_counter() - repair_started
        details["reparacion"] = f"highs_{result.status}"
        if result.x is None:
            return None, details
        values = result.x.reshape(customers, slots)
        rounded = np.rint(values)
        if (not np.isfinite(values).all() or np.any(np.abs(values - rounded) > 1e-5)
            or not np.isin(rounded, [0, 1]).all() or not np.all(rounded.sum(axis=1) == 1)):
            return None, {**details, "reparacion": "asignacion_no_binaria"}
        assignments = rounded.argmax(axis=1)

    routes = []
    for slot in range(slots):
        pending = (np.flatnonzero(assignments == slot) + 1).tolist()
        if not pending:
            continue
        route = []
        last = 0
        while pending:
            last = min(pending, key=lambda customer: instance.distances[last, customer])
            route.append(last)
            pending.remove(last)
        routes.append(route)
    details["costo_inicial"], _, errors = instance.check(routes)
    if errors:
        return None, {**details, "reparacion": "asignacion_invalida"}
    return routes, details


def hashes_codigo():
    """SHA-256 del ejecutor, del constructor de semillas y del lector de Olist (B5)."""
    carpeta = Path(__file__).resolve().parent
    return {
        "sha256_ejecutor": sha256(Path(__file__).read_bytes()).hexdigest(),
        "sha256_semillas": sha256((carpeta / "semillas.py").read_bytes()).hexdigest(),
        "sha256_olist_datos": sha256((carpeta / "olist_datos.py").read_bytes()).hexdigest(),
    }


def _problem_data(instance):
    # Mismas matrices y vehículos que en el validador y en Clarke–Wright.
    return ProblemData(
        [Client(int(x), int(y), int(d)) for (x, y), d in zip(instance.coords, instance.amounts)],
        [VehicleType(instance.capacity, instance.fleet)],
        instance.distances,
        np.zeros_like(instance.distances),
    )


def _busqueda_local(data, rng, config):
    neighbours = compute_neighbours(data, NeighbourhoodParams(**config["neighbourhood"]))
    search = LocalSearch(data, rng, neighbours)
    for name in config["node_ops"]:
        search.add_node_operator(getattr(pyvrp.search, name)(data))
    for name in config["route_ops"]:
        search.add_route_operator(getattr(pyvrp.search, name)(data))
    return search


# ---------------------------------------------------------------------------
# Aritmética de 32 bits (revisión 3.5 del protocolo, sección 12; demostración del lema en IMPLEMENTACION_V3.md, A10)
#
# PyVRP 0.5.0 suma distancia + penalización × exceso de carga en enteros de 32 bits. Todas las cuentas de la regla se
# hacen con enteros de Python, no consumen el generador de la corrida y no modifican soluciones: mientras R1 y R2 no
# actúan, la corrida es idéntica, iteración por iteración, a la de PyVRP 0.5.0 sin la regla. Solo vale con el detalle
# v3 de HGS (los modos v2 no cambian).
# ---------------------------------------------------------------------------

def _constantes_32b(instance, booster):
    """Constantes de la aritmética de 32 bits de una instancia, con enteros de Python (sin ``ProblemData``).

    - ``Q`` (capacidad), ``suma_demandas``, ``s3`` (suma de las 3 mayores demandas de clientes, o de todas si hay
      menos), ``d_max``, ``a_max`` (arco más largo de la matriz entera), ``n_clientes``, ``k`` (flota) y ``booster``.
    - ``D_abs``: la suma, por cliente, de su arco saliente más largo, más k veces el arco más largo que sale del
      depósito. Acota la distancia de cualquier solución: cada cliente tiene un arco de salida y cada ruta, uno desde el
      depósito. Es la única definición de D_abs y P_abs del protocolo.
    - ``P_abs = (TOPE − D_abs) // (suma_demandas − Q)``: con P <= P_abs ningún costo penalizado puede envolver, porque
      E <= suma_demandas − Q. Es ``None`` si suma_demandas <= Q (no hay exceso posible).
    - ``completos_hasta = (TOPE − 8·a_max) // Q`` y ``parciales_hasta = (TOPE − 5·a_max) // s3``: con una penalización
      hasta esos valores, los deltas completos y los parciales de la búsqueda local son exactos.
    - ``cargas_ok`` (suma_demandas <= TOPE) e ``intra_ruta_ok`` (D_abs + 4·a_max <= TOPE): las precondiciones.
    - ``certificado``: ``ga_normal`` (1000 <= min(completos_hasta, parciales_hasta): la búsqueda normal del GA queda
      certificada con cualquier penalización de PyVRP, que la topa en 1000) y ``reforzado_hasta_P`` (mayor penalización
      del GA con la que la búsqueda reforzada queda certificada sin mirar la solución).
    """
    distancias = np.asarray(instance.distances)
    demandas = [int(x) for x in instance.amounts[1:]]
    capacidad, flota, booster = int(instance.capacity), int(instance.fleet), int(booster)
    suma = sum(demandas)
    s3 = sum(sorted(demandas, reverse=True)[:3])
    a_max = int(distancias.max())
    d_abs = sum(int(x) for x in distancias[1:].max(axis=1)) + flota * int(distancias[0].max())
    completos = (TOPE_PENALIZADO - 8 * a_max) // capacidad
    parciales = (TOPE_PENALIZADO - 5 * a_max) // s3 if s3 > 0 else TOPE_PENALIZADO
    return {
        "Q": capacidad, "suma_demandas": suma, "s3": s3, "d_max": max(demandas, default=0), "a_max": a_max,
        "n_clientes": len(demandas), "k": flota, "booster": booster, "D_abs": d_abs,
        "P_abs": (TOPE_PENALIZADO - d_abs) // (suma - capacidad) if suma > capacidad else None,
        "completos_hasta": completos, "parciales_hasta": parciales,
        "cargas_ok": suma <= TOPE_PENALIZADO, "intra_ruta_ok": d_abs + 4 * a_max <= TOPE_PENALIZADO,
        "certificado": {"ga_normal": 1000 <= min(completos, parciales),
                        "reforzado_hasta_P": min(completos, parciales) // booster},
    }


def _exigir_precondiciones_32b(nombre, c):
    """Falla cerrada: la corrida termina con error (y su bloque se reintenta como cualquier fallo)."""
    if not (c["cargas_ok"] and c["intra_ruta_ok"]):
        raise ValueError(
            f"{nombre}: aritmética de 32 bits no certificable (suma de demandas {c['suma_demandas']} y "
            f"D_abs + 4·a_max = {c['D_abs'] + 4 * c['a_max']}; las dos deben ser <= {TOPE_PENALIZADO})")


def _penalizacion_certificada(pe, distancia, exceso, c):
    """Penalización con la que el lema certifica los deltas de una búsqueda local que empieza en (distancia, exceso).

    Devuelve ``pe`` si pe <= completos_hasta y (pe <= parciales_hasta o distancia + pe·exceso <= 2**31 − 1), el camino
    de siempre. Si no, el mayor valor que los certifica: max(1, min(pe, completos_hasta, (TOPE − distancia) // exceso)),
    sin el último término si no hay exceso (regla R2).
    """
    pe = int(pe)
    if pe <= c["completos_hasta"] and (pe <= c["parciales_hasta"] or distancia + pe * exceso <= TOPE_PENALIZADO):
        return pe
    tope = min(pe, c["completos_hasta"])
    if exceso > 0:
        tope = min(tope, (TOPE_PENALIZADO - int(distancia)) // int(exceso))
    return max(1, tope)


def _q(distancia, penalizacion, exceso):
    """Margen q = (distancia + penalización × exceso) / (2**31 − 1), con las cuentas en enteros de Python."""
    return (int(distancia) + int(penalizacion) * int(exceso)) / TOPE_PENALIZADO


def _penalizacion_critica(soluciones):
    """Mayor penalización con la que ninguna solución envuelve: min de (TOPE − D) // E con E > 0, o None."""
    critica = None
    for solucion in soluciones:
        exceso = solucion.excess_load()
        if exceso > 0:
            tope = (TOPE_PENALIZADO - solucion.distance()) // exceso
            if critica is None or tope < critica:
                critica = tope
    return critica


def _peor_miembro(soluciones, penalizacion):
    """``(q, D, E)`` de la solución con mayor D + P·E, o None si no hay soluciones."""
    penalizacion = int(penalizacion)
    peor = None
    for solucion in soluciones:
        distancia, exceso = solucion.distance(), solucion.excess_load()
        valor = distancia + penalizacion * exceso
        if peor is None or valor > peor[0]:
            peor = (valor, distancia, exceso)
    return None if peor is None else (peor[0] / TOPE_PENALIZADO, int(peor[1]), int(peor[2]))


def _q_max(soluciones, penalizacion):
    """Mayor margen q de las soluciones con la penalización dada, o None si no hay soluciones."""
    peor = _peor_miembro(soluciones, penalizacion)
    return None if peor is None else peor[0]


def _nativo_en_sitio(valor):
    """Convierte, sin cambiar la identidad de diccionarios y listas, los escalares de NumPy y las tuplas a JSON."""
    if isinstance(valor, dict):
        for clave, dato in valor.items():
            valor[clave] = _nativo_en_sitio(dato)
    elif isinstance(valor, list):
        for indice, dato in enumerate(valor):
            valor[indice] = _nativo_en_sitio(dato)
    elif isinstance(valor, tuple):
        return [_nativo_en_sitio(dato) for dato in valor]
    elif isinstance(valor, np.generic):
        return valor.item()
    return valor


class _Registro32b:
    """Registro de la aritmética de 32 bits de una corrida (revisión 3.5, sección 12 del protocolo).

    ``datos`` es el diccionario que la corrida guarda en ``detalle["aritmetica_32b"]`` desde que se crea, así que lo
    traen todas sus salidas, también ``presupuesto_en_inicializacion``. Claves fijas:

    - ``regla`` ("3.5") y ``constantes`` (las de ``_constantes_32b``, con el certificado).
    - ``penalizacion``: ``inicial``, ``max_aplicada``, ``max_pedida`` y ``cambios`` = [[iteracion, segundos, pedida,
      aplicada], ...], una entrada por cada cambio de la penalización de capacidad: ``pedida`` es la de PyVRP y
      ``aplicada``, la que queda vigente.
    - ``r1``, ``r2`` y ``srex``: ``n`` (activaciones o eventos) y ``primera``: null o {iteracion, segundos, t_cert,
      origen (R1) o fase (R2), pedida, aplicada, q} en R1 y R2, donde q es el margen con la penalización pedida (el que
      dispara la regla), y {iteracion, segundos, t_cert, penalizacion, distancia, exceso, q} en SREX.
    - ``poblacion``: ``revisiones_exactas``, ``revisiones_nativas``, ``ultima_limpia`` ([iteracion, segundos] de la
      última revisión limpia) y ``evento`` (null o {iteracion, segundos, t_cert, origen, penalizacion, distancia,
      exceso, q}, el primero).
    - ``q_max``: ``poblacion`` y ``srex`` ([q, iteracion, segundos] del mayor margen), ``busqueda`` ({fase: q}) e
      ``inyeccion_normal`` e ``inyeccion_reforzada`` (q de las 25 soluciones iniciales con P0 y con P0 × booster).
    - ``reparacion_rondas``: {ronda, exceso, distancia, pedida, aplicada, recorte, q} por ronda de reparación de las
      semillas, en orden de llamada, alineadas con ``semillas[j].rondas_reparacion``; q con la penalización aplicada.
    - ``reinicios``: [[iteracion, segundos], ...] de los reinicios del GA.
    - ``t_cert``: el menor t_cert del primer evento de SREX y del evento de población; ``t_activacion``: el menor t_cert
      de la primera activación de R1 y de R2 (null si no hubo).

    ``segundos`` se mide desde ``inicio``, el ``start`` de la corrida (el reloj de la traza). ``iteracion`` es null en
    la construcción, 0 en las altas iniciales del GA y, después, el número de la iteración en curso: la llamada k del
    criterio de parada (k iteraciones completas) abre la iteración k + 1. Las revisiones de la población ocurren en la
    llamada k y llevan k. El t_cert de una activación o de un evento de SREX vale 0.0 en la construcción y, en el GA, el
    instante de la llamada que precede a su iteración (``inicio_hgs_s`` en las altas iniciales, que ocurren antes de la
    primera llamada). El de un evento de población es el instante de la última revisión limpia, exacta o nativa, o
    ``inicio_hgs_s`` si no hubo ninguna. Como ``record_best`` escribe al principio de cada llamada, ninguna lectura de
    la traza con segundos <= t_cert depende de lo que ocurra después.
    """

    def __init__(self, inicio, constantes, penalizacion_inicial, booster, detalle=None):
        self.inicio = inicio
        self.constantes = constantes
        self.booster = int(booster)
        self.detalle = detalle  # si se da, el primer evento de población marca ahí desborde_detectado
        self.iteracion = self.t_iter = self.llamada = self.t_llamada = self.inicio_ga = None
        self.fase = "construccion"
        self.revision_pendiente = True  # revisión exacta en la primera llamada y tras cada cambio o reinicio
        self.hijo, self.hijo_distancia, self.hijo_exceso = None, 0, 0  # último hijo de SREX (lo deja el cruce)
        inicial = int(penalizacion_inicial)
        self.datos = {
            "regla": REGLA_32B,
            "constantes": copy.deepcopy(constantes),
            "penalizacion": {"inicial": inicial, "max_aplicada": inicial, "max_pedida": inicial, "cambios": []},
            "r1": {"n": 0, "primera": None},
            "r2": {"n": 0, "primera": None},
            "srex": {"n": 0, "primera": None},
            "poblacion": {"revisiones_exactas": 0, "revisiones_nativas": 0, "ultima_limpia": None, "evento": None},
            "q_max": {"poblacion": None, "srex": None, "busqueda": {}, "inyeccion_normal": None,
                      "inyeccion_reforzada": None},
            "reparacion_rondas": [],
            "reinicios": [],
            "t_cert": None,
            "t_activacion": None,
        }

    def _ahora(self):
        return perf_counter() - self.inicio

    def _t_cert(self):
        return 0.0 if self.iteracion is None else self.t_iter

    def iniciar_ga(self, t):
        """Justo antes de ``GeneticAlgorithm.run``: las altas iniciales son la iteración 0, con t_cert = t."""
        self.iteracion, self.t_iter, self.inicio_ga, self.fase = 0, t, t, "ga"

    def inicio_iteracion(self, iteracion, t):
        """Llamada ``iteracion`` del criterio de parada (iteraciones completas) en el instante t: abre la siguiente."""
        self.llamada, self.t_llamada = iteracion, t
        self.iteracion, self.t_iter = iteracion + 1, t

    @contextmanager
    def en_fase(self, nombre):
        """Fija la fase de las búsquedas locales (mejora, reparacion_rN) y restaura la anterior al salir."""
        previa, self.fase = self.fase, nombre
        try:
            yield self
        finally:
            self.fase = previa

    def activacion(self, tipo, etiqueta, pedida, aplicada, q):
        """Activación de R1 (``tipo`` "r1", ``etiqueta`` = origen) o de R2 (``tipo`` "r2", ``etiqueta`` = fase)."""
        bloque = self.datos[tipo]
        bloque["n"] += 1
        if bloque["primera"] is None:
            bloque["primera"] = {"iteracion": self.iteracion, "segundos": self._ahora(), "t_cert": self._t_cert(),
                                 ("origen" if tipo == "r1" else "fase"): etiqueta,
                                 "pedida": int(pedida), "aplicada": int(aplicada), "q": float(q)}

    def evento_srex(self, penalizacion, distancia, exceso):
        """Hijo de SREX con D + P·E > 2**31 − 1 (R3): se cuenta y se guarda el primero con su t_cert."""
        bloque = self.datos["srex"]
        bloque["n"] += 1
        if bloque["primera"] is None:
            bloque["primera"] = {"iteracion": self.iteracion, "segundos": self._ahora(), "t_cert": self._t_cert(),
                                 "penalizacion": int(penalizacion), "distancia": int(distancia),
                                 "exceso": int(exceso), "q": _q(distancia, penalizacion, exceso)}

    def evento_poblacion(self, origen, penalizacion, distancia, exceso, iteracion=None, segundos=None):
        """Miembro de la población con D + P·E > 2**31 − 1: guarda el primero y marca el desborde de la corrida.

        Las revisiones de la llamada k del criterio de parada pasan ``iteracion`` = k y su instante; si no, valen la
        iteración en curso y el instante actual.
        """
        poblacion = self.datos["poblacion"]
        if poblacion["evento"] is not None:
            return
        iteracion = self.iteracion if iteracion is None else iteracion
        segundos = self._ahora() if segundos is None else segundos
        limpia = poblacion["ultima_limpia"]
        t_cert = limpia[1] if limpia is not None else (self.inicio_ga if self.inicio_ga is not None else 0.0)
        poblacion["evento"] = {"iteracion": iteracion, "segundos": segundos, "t_cert": t_cert, "origen": origen,
                               "penalizacion": int(penalizacion), "distancia": int(distancia),
                               "exceso": int(exceso), "q": _q(distancia, penalizacion, exceso)}
        if self.detalle is not None:
            self.detalle.update(desborde_detectado=True, iteracion_desborde=iteracion, segundos_desborde=segundos)

    def revision(self, tipo, limpia):
        """Revisión ("exacta" o "nativa") de la población en la llamada en curso del criterio de parada."""
        poblacion = self.datos["poblacion"]
        poblacion["revisiones_exactas" if tipo == "exacta" else "revisiones_nativas"] += 1
        if limpia:
            poblacion["ultima_limpia"] = [self.llamada, self.t_llamada]

    def cambio_penalizacion(self, pedida, aplicada):
        self.datos["penalizacion"]["cambios"].append([self.iteracion, self._ahora(), int(pedida), int(aplicada)])
        self.revision_pendiente = True

    def margen(self, canal, q, fase=None, iteracion=None, segundos=None):
        """Mayor margen de un canal: "poblacion" y "srex" guardan [q, iteracion, segundos]; "busqueda", {fase: q}."""
        if q is None:
            return
        q_max = self.datos["q_max"]
        if canal == "busqueda":
            if q > q_max["busqueda"].get(fase, -1.0):
                q_max["busqueda"][fase] = q
            return
        previo = q_max[canal]
        if previo is None or q > previo[0]:
            q_max[canal] = [q, self.iteracion if iteracion is None else iteracion,
                            self._ahora() if segundos is None else segundos]

    def ronda(self, ronda, exceso, distancia, pedida, aplicada):
        """Una ronda de reparación de una semilla, con el exceso y la distancia de la solución al empezarla."""
        self.datos["reparacion_rondas"].append({
            "ronda": int(ronda), "exceso": int(exceso), "distancia": int(distancia), "pedida": int(pedida),
            "aplicada": int(aplicada), "recorte": int(aplicada) != int(pedida),
            "q": _q(distancia, aplicada, exceso)})

    def reinicio(self):
        self.datos["reinicios"].append([self.iteracion, self._ahora()])
        self.revision_pendiente = True

    def diagnostico_inyeccion(self, soluciones, penalizacion_inicial, booster):
        """Márgenes de las soluciones iniciales con P0 y con P0 × booster; no es un evento (revisión 3.5)."""
        q_max = self.datos["q_max"]
        q_max["inyeccion_normal"] = _q_max(soluciones, penalizacion_inicial)
        q_max["inyeccion_reforzada"] = _q_max(soluciones, int(penalizacion_inicial) * int(booster))

    def cerrar(self):
        """Fija t_cert, t_activacion, max_aplicada y max_pedida, y deja ``datos`` con tipos JSON nativos."""
        datos = self.datos
        penalizacion = datos["penalizacion"]
        penalizacion["max_aplicada"] = max([penalizacion["inicial"], *(c[3] for c in penalizacion["cambios"])])
        penalizacion["max_pedida"] = max([penalizacion["inicial"], *(c[2] for c in penalizacion["cambios"])])
        eventos = [x["t_cert"] for x in (datos["srex"]["primera"], datos["poblacion"]["evento"]) if x is not None]
        datos["t_cert"] = min(eventos) if eventos else None
        activaciones = [x["t_cert"] for x in (datos["r1"]["primera"], datos["r2"]["primera"]) if x is not None]
        datos["t_activacion"] = min(activaciones) if activaciones else None
        return _nativo_en_sitio(datos)


class _BusquedaCertificada:
    """R2: la búsqueda local usa su penalización si el lema certifica sus deltas y, si no, el mayor valor que los
    certifica (``_penalizacion_certificada``).

    ``pe = evaluador.load_penalty(1, 0)`` es exactamente la penalización de carga del evaluador. En el camino de siempre
    llama a la búsqueda con el mismo objeto evaluador; si recorta, con ``CostEvaluator(aplicada, 0)``: la penalización
    de tiempo no interviene (``init_time_warp_penalty`` es 0 y la matriz de duraciones, nula). No consume el generador:
    la búsqueda interna baraja una sola vez por llamada (``LocalSearch.__call__``). La fase es la del registro; en el GA,
    ``ga_normal`` si pe es la penalización vigente del gestor (``penalizacion_normal()``) y ``ga_reforzada`` si no.

    Camino rápido del GA (una o dos llamadas por iteración), con los mismos valores que el camino general:
    - la comprobación del lema va en línea (equivale a ``_penalizacion_certificada(...) == pe``);
    - el margen de cada fase solo se toca si D + pe·E supera el menor de los máximos de las dos fases, porque si no, no
      supera el de la suya;
    - la penalización de cada evaluador se guarda por identidad para los dos últimos evaluadores vistos (un
      ``CostEvaluator`` no cambia, y PyVRP crea otros solo al actualizar la penalización; la referencia guardada impide
      que otro objeto ocupe su lugar);
    - si la solución es el hijo de SREX de la iteración (``registro.hijo``, que deja ``_cruce_vigilado``), su distancia y
      su exceso son los que ya calculó el cruce.
    """

    def __init__(self, busqueda, registro, constantes, penalizacion_normal):
        self.busqueda = busqueda
        self.registro = registro
        self.constantes = constantes
        self.penalizacion_normal = penalizacion_normal
        self._completos = constantes["completos_hasta"]
        self._techo = min(constantes["completos_hasta"], constantes["parciales_hasta"])
        self._maximos_ga = {}  # fase del GA: mayor D + pe·E visto, en enteros
        self._piso_ga = -1  # menor de los máximos de las dos fases del GA; -1 mientras falte alguna
        self._ev_a = self._ev_b = None  # los dos últimos evaluadores vistos en el GA, con su penalización
        self._pe_a = self._pe_b = 0

    def __call__(self, solucion, evaluador):
        registro = self.registro
        if registro.fase != "ga":
            return self._fuera_del_ga(solucion, evaluador)
        if evaluador is self._ev_a:
            pe = self._pe_a
        elif evaluador is self._ev_b:
            pe = self._pe_b
        else:
            pe = evaluador.load_penalty(1, 0)
            self._ev_b, self._pe_b = self._ev_a, self._pe_a
            self._ev_a, self._pe_a = evaluador, pe
        if solucion is registro.hijo:
            distancia, exceso = registro.hijo_distancia, registro.hijo_exceso
        else:
            distancia = solucion.distance()
            exceso = solucion.excess_load()
        valor = distancia + pe * exceso
        if valor > self._piso_ga:
            self._margen_ga(pe, valor)
        if pe <= self._techo or (pe <= self._completos and valor <= TOPE_PENALIZADO):
            return self.busqueda(solucion, evaluador)
        return self._recortar(solucion, evaluador, pe, distancia, exceso, valor,
                              "ga_normal" if pe == self.penalizacion_normal() else "ga_reforzada")

    def _fuera_del_ga(self, solucion, evaluador):
        """Construcción (mejora y reparación de las semillas): pocas llamadas, sin atajos."""
        pe = evaluador.load_penalty(1, 0)
        distancia = solucion.distance()
        exceso = solucion.excess_load()
        valor = distancia + pe * exceso
        fase = self.registro.fase
        self.registro.margen("busqueda", valor / TOPE_PENALIZADO, fase)
        if pe <= self._techo or (pe <= self._completos and valor <= TOPE_PENALIZADO):
            return self.busqueda(solucion, evaluador)
        return self._recortar(solucion, evaluador, pe, distancia, exceso, valor, fase)

    def _recortar(self, solucion, evaluador, pe, distancia, exceso, valor, fase):
        aplicada = _penalizacion_certificada(pe, distancia, exceso, self.constantes)
        if aplicada == pe:  # solo con constantes absurdas (completos_hasta < 1): sigue el camino de siempre
            return self.busqueda(solucion, evaluador)
        self.registro.activacion("r2", fase, pe, aplicada, valor / TOPE_PENALIZADO)
        return self.busqueda(solucion, CostEvaluator(aplicada, 0))

    def _margen_ga(self, pe, valor):
        fase = "ga_normal" if pe == self.penalizacion_normal() else "ga_reforzada"
        if valor > self._maximos_ga.get(fase, -1):
            self._maximos_ga[fase] = valor
            self.registro.margen("busqueda", valor / TOPE_PENALIZADO, fase)
            if len(self._maximos_ga) == 2:
                self._piso_ga = min(self._maximos_ga.values())


class _GestorPenalizacionSegura(PenaltyManager):
    """R1 en las actualizaciones: la penalización vigente nunca deja a un miembro de la población con D + P·E > TOPE.

    Hereda de ``PenaltyManager`` y no toca ``_compute``, así que conserva el tope [1, 1000] de PyVRP. En cada
    actualización de la penalización de carga, si la pedida pasa de P_abs y de la penalización crítica de la población,
    la baja a esta antes de construir los evaluadores. Registra cada cambio de valor (pedida y aplicada) y el margen de
    la población con la aplicada; un margen mayor que 1 solo puede deberse a un defecto y es un evento de población
    (origen ``exacta``).

    La actualización se detecta en ``_update_cost_evaluators``, que PyVRP llama solo al actualizar una penalización
    (``PenaltyManager.py:171-179`` para la de carga y ``192-200`` para la de tiempo): en la de carga, ``_load_feas``
    todavía tiene sus ``num_registrations_between_penalty_updates`` registros, porque se vacía justo después. Así cada
    registro de factibilidad es el de PyVRP, sin una llamada más por solución (revisión 3.5, optimización del camino
    rápido; el efecto es el de vigilar ``register_load_feasible``, como describe la especificación).
    """

    def __init__(self, params, registro):
        super().__init__(params)
        self.registro = registro
        self._p_abs = registro.constantes["P_abs"]
        self._poblacion = ()
        self._n_registros = params.num_registrations_between_penalty_updates
        self._vigente = self._capacity_penalty  # penalización aplicada desde la última actualización o limitación

    def vigilar(self, poblacion):
        self._poblacion = poblacion

    def _update_cost_evaluators(self):
        if len(self._load_feas) == self._n_registros:  # actualización de la penalización de carga
            self._tras_actualizar(self._vigente)
        PenaltyManager._update_cost_evaluators(self)
        self._vigente = self._capacity_penalty

    def _tras_actualizar(self, antes):
        """R1 en una actualización: ``self._capacity_penalty`` es la pedida por PyVRP; los evaluadores se construyen
        después, con la aplicada."""
        registro = self.registro
        pedida = aplicada = self._capacity_penalty
        miembros = list(self._poblacion)
        activada = False
        if self._p_abs is not None and pedida > self._p_abs:
            tope = _penalizacion_critica(miembros)
            if tope is not None and pedida > tope:
                aplicada = max(1, tope)
                self._capacity_penalty = aplicada
                registro.activacion("r1", "actualizacion", pedida, aplicada, _q_max(miembros, pedida))
                activada = True
        if aplicada != antes or activada:
            registro.cambio_penalizacion(pedida, aplicada)
        peor = _peor_miembro(miembros, aplicada)
        if peor is not None:
            registro.margen("poblacion", peor[0])
            if peor[0] > 1:
                registro.evento_poblacion("exacta", aplicada, peor[1], peor[2])

    def limitar(self, tope, origen, q):
        """Baja la penalización vigente a ``tope`` si la supera (R1 en un alta) y actualiza los evaluadores."""
        if self._capacity_penalty > tope:
            pedida = self._capacity_penalty
            self._capacity_penalty = tope
            PenaltyManager._update_cost_evaluators(self)  # sin pasar por la revisión de las actualizaciones
            self._vigente = tope
            self.registro.activacion("r1", origen, pedida, tope, q)
            self.registro.cambio_penalizacion(pedida, tope)


class _PoblacionSegura(Population):
    """R1 en las altas: cubre las 25 altas iniciales del GA, las crías y los reinicios.

    Si la penalización vigente pasa de P_abs y la solución nueva tendría D + P·E > TOPE, baja la penalización a
    (TOPE − D) // E antes de agregarla y le pasa a ``Population.add`` el evaluador nuevo. Basta con revisar la solución
    nueva: los demás miembros ya cumplían con una penalización igual o mayor. Con P <= P_abs no calcula nada más.
    """

    def __init__(self, diversity_op, params, gestor):
        super().__init__(diversity_op, params=params)
        self._gestor = gestor
        self._p_abs = gestor.registro.constantes["P_abs"]

    def add(self, solution, cost_evaluator):
        if self._p_abs is not None and self._gestor._capacity_penalty > self._p_abs:
            cost_evaluator = self._alta_vigilada(solution, cost_evaluator)
        return Population.add(self, solution, cost_evaluator)  # el de PyVRP (como super(), más barato)

    def _alta_vigilada(self, solution, cost_evaluator):
        gestor = self._gestor
        exceso = solution.excess_load()
        if exceso > 0:
            distancia = solution.distance()
            valor = distancia + gestor._capacity_penalty * exceso
            if valor > TOPE_PENALIZADO:
                gestor.limitar(max(1, (TOPE_PENALIZADO - distancia) // exceso), "alta", valor / TOPE_PENALIZADO)
                return gestor.get_cost_evaluator()
        return cost_evaluator

    def clear(self):
        Population.clear(self)
        self._gestor.registro.reinicio()


def _cruce_vigilado(registro):
    """R3: SREX con registro exacto del hijo que devuelve.

    ``cruce(parents, data, cost_evaluator, rng)`` llama a ``selective_route_exchange`` con los mismos argumentos y el
    mismo generador y devuelve el mismo hijo. SREX elige el hijo de menor costo penalizado
    (``selective_route_exchange.cpp:237-239``): si el hijo devuelto cabe en 32 bits, la elección fue correcta; si no
    cabe y el otro sí, pudo ser errónea. No se puede prevenir sin reimplementar el operador, así que se registran el
    margen y, si D + P·E > 2**31 − 1, un evento de SREX con su t_cert. El mayor D + P·E visto se guarda aquí en
    enteros: el registro solo se toca cuando lo supera o cuando hay un evento. La penalización del último evaluador se
    guarda por identidad, y el hijo, con su distancia y su exceso, queda en ``registro.hijo`` para la búsqueda local que
    lo recibe a continuación (``_BusquedaCertificada``).
    """
    maximo = -1
    evaluador_visto, penalizacion_vista = None, 0

    def cruce(parents, data, cost_evaluator, rng):
        nonlocal maximo, evaluador_visto, penalizacion_vista
        hijo = selective_route_exchange(parents, data, cost_evaluator, rng)
        if cost_evaluator is not evaluador_visto:
            evaluador_visto, penalizacion_vista = cost_evaluator, cost_evaluator.load_penalty(1, 0)
        penalizacion = penalizacion_vista
        distancia = hijo.distance()
        exceso = hijo.excess_load()
        registro.hijo = hijo
        registro.hijo_distancia = distancia
        registro.hijo_exceso = exceso
        valor = distancia + penalizacion * exceso
        if valor > maximo:
            maximo = valor
            registro.margen("srex", valor / TOPE_PENALIZADO)
        if valor > TOPE_PENALIZADO:
            registro.evento_srex(penalizacion, distancia, exceso)
        return hijo
    return cruce


def _penalizacion_acotada(penalizacion, exceso, distancia):
    """Recorta la penalización para que distancia + penalización × exceso no supere 2**31 − 1 (revisión 3.5; la 3.3
    omitía la distancia). La distancia es obligatoria: ningún llamador puede omitirla."""
    if exceso <= 0:
        return int(penalizacion)
    return max(1, min(int(penalizacion), (TOPE_PENALIZADO - int(distancia)) // int(exceso)))


def _reparador(data, search, obtener_evaluador, obtener_penalizacion, registro=None):
    """Una ronda de reparación escalonada (protocolo 3.3): ``reparar(rutas, ronda)``.

    ``obtener_penalizacion()`` es la penalización reforzada base (penalización x repair_booster).
    La ronda 1 usa el evaluador reforzado de la corrida (``obtener_evaluador()``); las rondas 2 y 3
    usan la base x4 y x16. Cada penalización se recorta contra la distancia y el exceso de carga vigentes
    (``_penalizacion_acotada``). Con ``registro`` (un ``_Registro32b``), cada ronda agrega su entrada a
    ``reparacion_rondas`` y su búsqueda corre en la fase ``reparacion_r1``, ``reparacion_r2`` o ``reparacion_r3``.
    El número y el orden de las búsquedas no cambian: el generador se consume igual.
    """
    def reparar(rutas, ronda):
        solucion = Solution(data, rutas)
        distancia, exceso = solucion.distance(), solucion.excess_load()
        deseada = int(obtener_penalizacion()) * MULTIPLICADORES_REPARACION[ronda - 1]
        acotada = _penalizacion_acotada(deseada, exceso, distancia)
        if ronda == 1 and acotada == deseada:
            evaluador = obtener_evaluador()
        else:
            evaluador = CostEvaluator(acotada, 0)
        if registro is None:
            reparada = search(solucion, evaluador)
        else:
            registro.ronda(ronda, exceso, distancia, deseada, acotada)
            with registro.en_fase(f"reparacion_r{ronda}"):
                reparada = search(solucion, evaluador)
        return [[int(c) for c in route.visits()] for route in reparada.get_routes()]
    return reparar


def _violacion_desborde(evaluador, soluciones):
    """PyVRP 0.5.0 usa 32 bits en la penalización de carga: si envuelve, costo penalizado < distancia."""
    return any(evaluador.penalised_cost(solucion) < solucion.distance() for solucion in soluciones)


def _revisar_poblacion(registro, tipo, miembros, penalizacion, iteracion, t, envuelve=None):
    """Revisión de la población en la llamada ``iteracion`` del criterio de parada, en el instante t (revisión 3.5).

    ``tipo`` "exacta": D + P·E con enteros de Python sobre todos los miembros, con su margen. ``tipo`` "nativa":
    ``envuelve`` es el resultado de ``_violacion_desborde`` (costo penalizado de PyVRP menor que la distancia), que no
    ve un costo verdadero mayor que 2**32. La que encuentra un miembro que envuelve fija el evento de población (con el
    miembro de mayor margen) y el desborde de la corrida; una revisión limpia actualiza ``ultima_limpia``.
    """
    peor = None
    if tipo == "exacta":
        peor = _peor_miembro(miembros, penalizacion)
        if peor is not None:
            registro.margen("poblacion", peor[0], iteracion=iteracion, segundos=t)
        envuelve = peor is not None and peor[0] > 1
    registro.revision(tipo, not envuelve)
    if envuelve:
        peor = peor or _peor_miembro(miembros, penalizacion)
        registro.evento_poblacion(tipo, penalizacion, peor[1], peor[2], iteracion, t)


def _resumen_semillas(instance, registros):
    factibles = [r for r in registros if r["factible"]]
    mejor = min(factibles, key=lambda r: r["costo_int"], default=None)
    brecha = instance.gap_pct(mejor["rutas"]) if mejor is not None else None
    return {
        "n_semillas_factibles": len(factibles), "hay_semilla_factible": bool(factibles),
        "costo_mejor_semilla_factible": mejor["costo_int"] if mejor is not None else None,
        "brecha_mejor_semilla_eval_pct": round(brecha, 6) if brecha is not None else None,
    }


def _sin_rutas(registros):
    return [{k: v for k, v in registro.items() if k != "rutas"} for registro in registros]


def _distancia_y_exceso(instance, rutas):
    """(D, E) de unas rutas con enteros de Python: la distancia con la matriz entera y el exceso de carga total,
    suma de max(0, carga − Q) por ruta. Son los valores de ``Solution.distance()`` y ``Solution.excess_load()`` de
    PyVRP (``Solution.cpp``: exceso de ruta = max(carga − capacidad, 0), sumado), sin construir ``ProblemData``."""
    distancia, cargas, _ = instance.check(rutas)
    capacidad = int(instance.capacity)
    return int(distancia), sum(max(0, int(carga) - capacidad) for carga in cargas)


# Claves de detalle["aritmetica_32b"] en ACS sembrado (revisión 3.5): solo la reparación de su semilla usa PyVRP, así
# que no hay penalización del GA, ni R1, ni SREX, ni población, ni reinicios.
CLAVES_32B_ACS = ("regla", "constantes", "r2", "q_max", "reparacion_rondas", "t_cert", "t_activacion")


class _ReparadorAcs:
    """Reparación de las semillas de ACS, con recursos propios y creados solo si hacen falta.

    ProblemData y LocalSearch con un RandomNumberGenerator(seed=semilla de la réplica) separado;
    evaluador = penalización calibrada por ``repair_booster`` de cvrp.toml.

    Aritmética de 32 bits (revisión 3.5, sección 12 del protocolo): al crearse calcula las constantes de la instancia,
    exige las precondiciones (falla cerrada, aunque la reparación no llegue a hacer falta) y crea su ``_Registro32b``,
    sin GA, con el reloj de la corrida (``inicio``). La búsqueda local va envuelta en ``_BusquedaCertificada`` (R2) y
    ``_reparador`` registra cada ronda. ACS corre en Java y no usa la aritmética de PyVRP: solo la reparación la usa.
    """

    def __init__(self, instance, seed, config, inicio):
        self.instance, self.seed, self.config = instance, seed, config
        self.data = self.search = self.evaluador = None
        booster = config["penalty"]["repair_booster"]
        calibrada = penalizacion_calibrada(instance)
        self.penalizacion = calibrada * booster
        self.constantes = _constantes_32b(instance, booster)
        _exigir_precondiciones_32b(instance.name, self.constantes)
        self.registro = _Registro32b(inicio, self.constantes, calibrada, booster)

    def _preparar(self):
        if self.search is None:
            self.data = _problem_data(self.instance)
            self.search = _BusquedaCertificada(
                _busqueda_local(self.data, RandomNumberGenerator(seed=self.seed), self.config),
                self.registro, self.constantes, lambda: self.penalizacion)
            self.evaluador = CostEvaluator(self.penalizacion, 0)

    def __call__(self, rutas, ronda):
        self._preparar()
        return _reparador(self.data, self.search, lambda: self.evaluador,
                          lambda: self.penalizacion, registro=self.registro)(rutas, ronda)

    def margen_inyeccion(self, registros):
        """Diagnóstico (revisión 3.5): ``q_max.inyeccion_reforzada`` es el mayor q de las semillas con la penalización
        calibrada × repair_booster, la del evaluador reforzado de la reparación. Sustituye a la revisión de la 3.1, que
        deja de ser un evento: ni PyVRP ni Java calculan ese costo después de la reparación."""
        margenes = [_q(distancia, self.penalizacion, exceso)
                    for distancia, exceso in (_distancia_y_exceso(self.instance, r["rutas"]) for r in registros)]
        self.registro.datos["q_max"]["inyeccion_reforzada"] = max(margenes) if margenes else None

    def aritmetica_32b(self):
        """Cierra el registro y devuelve las claves de ``CLAVES_32B_ACS``: ``t_cert`` es siempre nulo (sin GA no hay
        eventos de SREX ni de población) y ``t_activacion``, el t_cert de la primera activación de R2 (0.0)."""
        datos = self.registro.cerrar()
        return {clave: datos[clave] for clave in CLAVES_32B_ACS}


def solve_hgs(instance, method, seed, args, config, start, deadline):
    initial = None
    history = []
    details = {"mejor_factible": history} if args.traza else {}
    mode = getattr(args, "modo_inicializacion_hgs", "historico")
    _, init_v3, dosis_v3, penalizacion_v3 = (
        parsear_metodo(method) if method in METODOS_V3 else (None, None, 0, "fija")
    )
    if init_v3 is not None and mode != "anytime":
        raise ValueError(f"{method} exige --modo-inicializacion-hgs anytime")
    if method in HGS_SEED_METHODS and mode == "anytime":
        raise ValueError(f"{method} es un método v2 y no admite el modo anytime")
    detalle_v3 = method in METODOS_V3 and (method != "hgs" or mode == "anytime")
    if method in HGS_SEED_METHODS:
        fraction = getattr(args, "fraccion_preparacion_hgs", DEFAULT_PREPARATION_FRACTION)
        preparation_deadline = deadline
        if mode == "acotado" and math.isfinite(deadline):
            preparation_deadline = start + min(5.0, fraction * (deadline - start))
        initial, preparation = seeded_routes(instance, method, seed, args.eps_factor, preparation_deadline)
        prepared = perf_counter()
        details.update(preparation)
        if initial is not None and mode == "acotado" and prepared > preparation_deadline:
            initial = None
            details["semilla_espacial"] = "fuera_del_plazo_de_preparacion"
        else:
            details["semilla_espacial"] = "disponible" if initial is not None else "ausente"
        details.update(segundos_preparacion=prepared - start, modo_inicializacion_hgs=mode,
                       limite_preparacion_s=preparation_deadline - start if math.isfinite(preparation_deadline) else None,
                       respaldo_hgs=False, semilla_inyectada=False, inicio_hgs_s=None)
        if args.traza and initial is not None:
            # seeded_routes has returned and validated this complete set of routes.
            history.append({"segundos": prepared - start, "costo": details["costo_inicial"], "rutas": initial})
        if initial is None and mode == "historico":
            return None, 0, prepared - start, details, "sin_inicializacion"
        if prepared >= deadline:
            return initial, 0, prepared - start, details, "presupuesto_en_inicializacion"

    data = _problem_data(instance)
    rng = RandomNumberGenerator(seed=seed)
    params = PopulationParams(**config["population"])
    penalty_params = dict(config["penalty"])
    if penalizacion_v3 == "calibrada":
        penalty_params["init_capacity_penalty"] = penalizacion_calibrada(instance)
    registro = None
    if detalle_v3:
        # Aritmética de 32 bits (revisión 3.5). El registro se crea con la corrida y se guarda enseguida en el detalle,
        # así que lo traen todas sus salidas. La población se crea después del gestor: ni la población ni el gestor
        # consumen el generador, así que el orden de rng, de la búsqueda y de las 25 aleatorias no cambia.
        inicial_32b, booster = penalty_params["init_capacity_penalty"], config["penalty"]["repair_booster"]
        constantes = _constantes_32b(instance, booster)
        _exigir_precondiciones_32b(instance.name, constantes)
        registro = _Registro32b(start, constantes, inicial_32b, booster, details)
        penalty = _GestorPenalizacionSegura(PenaltyParams(**penalty_params), registro)
        population = _PoblacionSegura(broken_pairs_distance, params, penalty)
        penalty.vigilar(population)
        search = _BusquedaCertificada(_busqueda_local(data, rng, config), registro, constantes,
                                      lambda: penalty._capacity_penalty)
    else:
        population = Population(broken_pairs_distance, params=params)
        penalty = PenaltyManager(PenaltyParams(**penalty_params))
        search = _busqueda_local(data, rng, config)
    solutions = [Solution.make_random(data, rng) for _ in range(params.min_pop_size)]
    if initial is not None:
        candidate = Solution(data, initial)
        if not candidate.is_feasible() or candidate.distance() != details["costo_inicial"]:
            raise RuntimeError("PyVRP y el validador discrepan sobre la solución inicial")
        solutions[-1] = candidate
        details["semilla_inyectada"] = True
    if detalle_v3:
        details.update(
            modo_inicializacion_hgs=mode, modo_penalizacion=penalizacion_v3,
            penalizacion_inicial=penalty_params["init_capacity_penalty"],
            semillas=[], semilla_inyectada=False, n_semillas_inyectadas=0, segundos_preparacion=0.0,
            segundos_semillas=0.0, penalizacion_max=penalty._capacity_penalty,
            desborde_detectado=False, iteracion_desborde=None, segundos_desborde=None,
            aritmetica_32b=registro.datos,
            progreso=[],  # I3: [segundos, iteración, penalización vigente, factibles, infactibles]
        )
    if init_v3 is not None:
        # Las 25 aleatorias ya se generaron: así las primeras 25 - S coinciden con las de hgs.
        # La construcción no depende del presupuesto (protocolo 3.1, C1/M1).
        inicio_semillas = perf_counter()

        def mejorar(rutas):
            # Dosis 8: búsqueda local con el evaluador normal; construir_semillas repara si sigue infactible.
            with registro.en_fase("mejora"):
                improved = search(Solution(data, rutas), penalty.get_cost_evaluator())
            return [[int(c) for c in route.visits()] for route in improved.get_routes()]

        extra_semillas = {}
        if init_v3 == semillas.METODO_ALEATORIAS:
            # Control RS8 (revisión 3.4): las mismas aleatorias que se reemplazan abajo, en el mismo orden. Leer sus
            # rutas no consume el generador; la mejora y la reparación son las de los demás brazos de dosis 8.
            extra_semillas["rutas_base"] = [[[int(c) for c in route.visits()] for route in solution.get_routes()]
                                            for solution in solutions[-dosis_v3:]]
        built = semillas.construir_semillas(
            instance, init_v3, seed, dosis_v3, args.eps_factor,
            mejorar=mejorar if dosis_v3 == 8 else None,
            reparar=_reparador(data, search, penalty.get_booster_cost_evaluator,
                               lambda: penalty._capacity_penalty * config["penalty"]["repair_booster"],
                               registro=registro),
            **extra_semillas,
        )
        candidates = [Solution(data, record["rutas"]) for record in built]
        if any(c.distance() != record["costo_int"] for c, record in zip(candidates, built)):
            raise RuntimeError("PyVRP y el validador discrepan sobre una semilla")
        solutions[-len(built):] = candidates
        # Revisión 3.5: la revisión de las semillas con el evaluador reforzado deja de ser un evento (el GA nunca
        # calcula ese costo); queda como diagnóstico de las 25 iniciales de todo brazo, más abajo.
        prepared = perf_counter()
        details.update(
            semillas=_sin_rutas(built), **_resumen_semillas(instance, built),
            semilla_inyectada=True, n_semillas_inyectadas=len(built),
            segundos_inicializacion=inicio_semillas - start,
            segundos_semillas=prepared - inicio_semillas,
            segundos_preparacion=prepared - start,
        )
        feasible_seeds = [record for record in built if record["factible"]]
        if args.traza and feasible_seeds:
            best_seed = min(feasible_seeds, key=lambda record: record["costo_int"])
            history.append({"segundos": prepared - start, "iteracion": 0, "costo": best_seed["costo_int"],
                            "rutas": [list(route) for route in best_seed["rutas"]]})
    if registro is not None:
        # Diagnóstico de inyección para todo brazo HGS v3, HGS-def incluido: no toca desborde_detectado.
        registro.diagnostico_inyeccion(solutions, inicial_32b, booster)
    algorithm = GeneticAlgorithm(
        data, penalty, rng, population, search,
        _cruce_vigilado(registro) if registro is not None else selective_route_exchange,
        solutions, GeneticAlgorithmParams(**config["genetic"]),
    )
    llamadas = [0]  # llamadas del criterio de parada: iteraciones completas (I3, "iteracion" de cada evento)

    def record_best(solution):
        if solution.is_feasible():
            cost = solution.distance()
            if not history or cost < history[-1]["costo"]:
                routes = [list(route.visits()) for route in solution.get_routes()]
                segundos = perf_counter() - start
                history.append({"segundos": segundos, "iteracion": llamadas[0], "costo": cost, "rutas": routes}
                               if detalle_v3 else {"segundos": segundos, "costo": cost, "rutas": routes})

    if args.traza:
        # PyVRP knows the best initial solution before adding the population.
        record_best(algorithm._best)
    stop = MaxIterations(args.iterations) if args.iterations else lambda _: perf_counter() >= deadline
    if args.traza or detalle_v3:
        stopping_criterion = stop
        if detalle_v3:
            p_abs, progreso, siguiente_muestra = constantes["P_abs"], details["progreso"], [0.0]

        def stop(best_cost):
            # The historical HGS callback uses the integer maximum for infeasible incumbents.
            # Inspect feasibility only on a potential improvement over the recorded objective.
            if args.traza and (not history or best_cost < history[-1]["costo"]):
                record_best(algorithm._best)
            if detalle_v3:
                # Una llamada por iteración: `iteracion` es el número de iteraciones completas.
                t = perf_counter() - start
                iteracion = llamadas[0]
                llamadas[0] += 1
                # registro.inicio_iteracion(iteracion, t), en línea por costo (camino rápido):
                registro.llamada = iteracion
                registro.t_llamada = t
                registro.iteracion = iteracion + 1
                registro.t_iter = t
                penalizacion = penalty._capacity_penalty
                details["penalizacion_max"] = max(details["penalizacion_max"], penalizacion)
                if registro.revision_pendiente or iteracion % INTERVALO_GUARDIA == 0:
                    # Revisión exacta (revisión 3.5): en la llamada 0, en la primera llamada tras cada cambio de la
                    # penalización o cada reinicio y cada INTERVALO_GUARDIA iteraciones, mientras P > P_abs. Con
                    # P <= P_abs se omite: ningún costo puede envolver.
                    registro.revision_pendiente = False
                    if p_abs is not None and penalizacion > p_abs:
                        _revisar_poblacion(registro, "exacta", list(population), penalizacion, iteracion, t)
                if iteracion and iteracion % INTERVALO_GUARDIA == 0:
                    # Revisión nativa de la revisión 3.1, sin cambios: la exacta no llama a _violacion_desborde.
                    miembros = list(population)
                    _revisar_poblacion(registro, "nativa", miembros, penalizacion, iteracion, t,
                                       _violacion_desborde(penalty.get_cost_evaluator(), miembros))
                if t >= siguiente_muestra[0]:
                    # I3: una muestra en la primera llamada de cada intervalo de PASO_PROGRESO_S.
                    progreso.append([round(t, 6), iteracion, penalizacion, population.num_feasible(),
                                     population.num_infeasible()])
                    siguiente_muestra[0] = (math.floor(t / PASO_PROGRESO_S) + 1) * PASO_PROGRESO_S
            return stopping_criterion(best_cost)

    search_started = perf_counter()
    initialization = search_started - start
    if detalle_v3 and init_v3 is None:
        details["segundos_inicializacion"] = initialization
    if search_started >= deadline:
        best = algorithm._best
        routes = [list(route.visits()) for route in best.get_routes()]
        details.update(factible_pyvrp=best.is_feasible(), costo_pyvrp=best.distance())
        if registro is not None:
            registro.cerrar()
        return routes, 0, initialization, details, "presupuesto_en_inicializacion"

    details["inicio_hgs_s"] = initialization
    if method in HGS_SEED_METHODS:
        details["respaldo_hgs"] = initial is None
    if registro is not None:
        registro.iniciar_ga(initialization)  # las altas iniciales del GA ocurren antes de la primera llamada
    result = algorithm.run(stop)
    if registro is not None:
        registro.cerrar()
    routes = [route.visits() for route in result.best.get_routes()]
    details["factible_pyvrp"] = result.is_feasible()
    details["costo_pyvrp"] = result.best.distance()
    return routes, result.num_iterations, initialization, details, "terminada"


def solve_acs(instance, method, seed, args, start, deadline, bridge, config=None):
    initial, details = None, {}
    if method in ACS_V3_METHODS:
        _, init_v3, _, _ = parsear_metodo(method)
        if config is None:
            config = tomli.loads(CONFIG.read_text(encoding="utf-8"))
        inicio_semillas = perf_counter()
        reparador = _ReparadorAcs(instance, seed, config, start)
        built = semillas.construir_semillas(instance, init_v3, seed, 1, args.eps_factor, reparar=reparador)
        record = built[0]
        prepared = perf_counter()
        reparador.margen_inyeccion(built)
        details = {
            "semillas": _sin_rutas(built), **_resumen_semillas(instance, built),
            "segundos_inicializacion": inicio_semillas - start,
            "segundos_semillas": prepared - inicio_semillas,
            "segundos_preparacion": prepared - start,
            "semilla_inyectada": False, "n_semillas_inyectadas": 0,
            # Revisión 3.5: la búsqueda de ACS corre en Java y no usa la aritmética de PyVRP, así que nunca hay desborde;
            # el registro de 32 bits es el de la reparación de la semilla (sección 12 del protocolo).
            "desborde_detectado": False, "iteracion_desborde": None, "segundos_desborde": None,
            "aritmetica_32b": reparador.aritmetica_32b(),
        }
        if record["factible"]:
            initial = record["rutas"]
            details.update(semilla_inyectada=True, n_semillas_inyectadas=1,
                           costo_inicial=record["costo_int"])
        else:
            details["motivo"] = "semilla_infactible"
    elif method == "acs":
        details = {"segundos_inicializacion": perf_counter() - start, "segundos_semillas": 0.0,
                   "segundos_preparacion": 0.0}
    else:
        initial, details = seeded_routes(instance, method, seed, args.eps_factor, deadline)
        if initial is None:
            return None, 0, perf_counter() - start, details, "sin_inicializacion"
    initial_history = []
    if initial is not None and args.traza:
        initial_history = [{"segundos": perf_counter() - start, "costo": details["costo_inicial"],
                            "rutas": [list(route) for route in initial]}]
    if perf_counter() >= deadline:
        if args.traza:
            details["mejor_factible"] = initial_history
        details.update(progreso=[], cpu_jvm_s=None)  # I3: como en las salidas del puente, que no llegó a correr
        return initial, 0, perf_counter() - start, details, "presupuesto_en_inicializacion"
    routes, iterations, initialization, native_details, status = bridge.solve(
        instance, seed, start, deadline, args.iterations, initial_routes=initial, trace=args.traza
    )
    if args.traza:
        history = initial_history
        for event in native_details.get("mejor_factible", []):
            if not history or event["costo"] < history[-1]["costo"]:
                history.append(event)
        native_details["mejor_factible"] = history
    return routes, iterations, initialization, {**details, **native_details}, status


def run_case(instance, method, seed, args, config, acs_bridge=None):
    start = perf_counter()
    cpu_start = process_time()
    iterations, initialization, details, status = None, None, {}, "terminada"
    if method == "clarke-wright":
        # VeRyPy modifica el corte d[1:]. Su API espera una lista, no una vista NumPy.
        sequence = parallel_savings_init(
            instance.distances, instance.amounts.tolist(), instance.capacity
        )
        routes = [[int(customer) for customer in route[1:-1]] for route in sol2routes(sequence)]
    elif method == "clarke-wright-dirigido":
        routes = semillas.semilla_ahorros(instance, ajustar_flota=False)
    elif method in ACS_METHODS:
        if acs_bridge is None:
            raise RuntimeError("El ejecutor ACS no está preparado")
        deadline = start + args.seconds if args.seconds else math.inf
        routes, iterations, initialization, details, status = solve_acs(
            instance, method, seed, args, start, deadline, acs_bridge, config
        )
    elif method in HGS_SEED_METHODS or (
        method in METODOS_V3 and parsear_metodo(method)[0] == "hgs"
    ):
        deadline = start + args.seconds if args.seconds else math.inf
        routes, iterations, initialization, details, status = solve_hgs(
            instance, method, seed, args, config, start, deadline
        )
    else:
        raise ValueError(f"Método no admitido: {method}")
    elapsed = perf_counter() - start
    distance, loads, errors = instance.check(routes) if routes is not None else (None, [], [])
    feasible = routes is not None and not errors
    if "factible_pyvrp" in details and (feasible, distance) != (
        details["factible_pyvrp"], details["costo_pyvrp"]
    ):
        raise RuntimeError("PyVRP y el validador discrepan sobre la solución final")
    history = details.get("mejor_factible", [])
    if args.traza and method in ("clarke-wright", "clarke-wright-dirigido") and feasible:
        history = details["mejor_factible"] = [{"segundos": elapsed, "costo": distance, "rutas": routes}]
    if args.traza and feasible and (not history or distance != history[-1]["costo"]):
        raise RuntimeError("El costo final difiere del último costo factible registrado")
    fila = {
        "instancia": instance.name, "metodo": method, "semilla": seed,
        "estado": status, "factible": feasible, "faltas": errors,
        "costo": distance, "referencia": instance.reference,
        "brecha_pct": round(100 * (distance / (instance.scale * instance.reference) - 1), 6)
        if feasible and instance.reference is not None else None,
        "testbed": instance.testbed,
        "costo_eval": instance.eval_cost(routes) if routes is not None else None,
        "brecha_eval_pct": round(instance.gap_pct(routes), 6)
        if feasible and instance.reference is not None else None,
        "vehiculos": len(routes) if routes is not None else None,
        "limite_vehiculos": instance.fleet, "capacidad": instance.capacity,
        "iteraciones": iterations, "segundos": elapsed,
        "cpu_python_s": round(process_time() - cpu_start, 6),
        "segundos_inicializacion": round(initialization, 6) if initialization is not None else None,
        "primera_factible_s": round(history[0]["segundos"], 6) if history else None,
        "exceso_presupuesto_s": round(max(0, elapsed - args.seconds), 6)
        if args.seconds and method not in ("clarke-wright", "clarke-wright-dirigido") else None,
        "detalle": details, "rutas": routes, "cargas": loads,
    }
    # R1 (auditoría previa a G2): el costo con la matriz de evaluación de cada evento de la traza con rutas, para rehacer
    # las brechas por punto de control sin la instancia ni PyVRP. Va después de medir el tiempo y la CPU de la corrida.
    for evento in details.get("mejor_factible") or ():
        if evento.get("rutas") is not None:
            evento["costo_eval"] = instance.eval_cost(evento["rutas"])
    return fila


def parse_olist_ids(tokens):
    """Acepta enteros, listas separadas por comas y rangos a-b (inclusivos)."""
    ids = []
    for token in tokens:
        for part in token.split(","):
            if not part:
                continue
            low, _, high = part.partition("-")
            ids.extend(range(int(low), int(high) + 1) if high else [int(low)])
    return list(dict.fromkeys(ids))


def main():
    manifest = json.loads((DATA / "procedencia.json").read_text(encoding="utf-8"))
    parser = argparse.ArgumentParser(description=__doc__)
    cases = parser.add_mutually_exclusive_group()
    profiles = ("piloto", "ampliado", "evaluacion")
    cases.add_argument("--perfil", choices=profiles, default="piloto")
    known_instances = sorted({name for profile in profiles for name in manifest[profile]})
    cases.add_argument("--instancias", nargs="+", choices=known_instances)
    budget = parser.add_mutually_exclusive_group()
    budget.add_argument("--iterations", type=int)
    budget.add_argument("--seconds", type=float)
    parser.add_argument("--semillas", nargs="+", type=int, default=[1, 2])
    parser.add_argument("--metodos", nargs="+", choices=tuple(dict.fromkeys((*METHODS, RANDOM_CENTRES, "centros-aleatorios-acs", *METODOS_V3))),
                        default=list(METHODS))
    parser.add_argument("--eps-factor", type=float, default=1.0)
    parser.add_argument("--testbed", choices=("cvrplib", "olist"), default="cvrplib")
    parser.add_argument("--olist-npz", type=Path, help="Archivo .npz convertido por olist_datos.py.")
    parser.add_argument("--olist-ids", nargs="+", help="problem_id a correr (enteros, comas o rangos a-b).")
    parser.add_argument("--modo-inicializacion-hgs", choices=HGS_SEED_MODES, default="acotado",
                        help="Controla la preparación y el respaldo en variantes de HGS con centros.")
    parser.add_argument("--fraccion-preparacion-hgs", type=float, default=DEFAULT_PREPARATION_FRACTION,
                        help="Fracción máxima del tiempo total para el modo acotado, con tope de 5 s.")
    parser.add_argument("--traza", action="store_true", help="Registra mejoras factibles con su tiempo.")
    parser.add_argument("--rotar-metodos", action="store_true", help="Rota el orden por instancia y semilla.")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--condiciones", default="No registradas", help="Condiciones del equipo durante la ejecución.")
    parser.add_argument("--calentar", action="store_true", help="Prepara las rutas de ejecución con A-n32-k5 fuera de la evaluación.")
    args = parser.parse_args()
    if args.iterations is None and args.seconds is None:
        args.iterations = 500
    if args.iterations is not None and args.iterations < 1:
        parser.error("--iterations debe ser positivo")
    if args.seconds is not None and (not math.isfinite(args.seconds) or args.seconds <= 0):
        parser.error("--seconds debe ser positivo y finito")
    if not math.isfinite(args.eps_factor) or args.eps_factor <= 0:
        parser.error("--eps-factor debe ser positivo y finito")
    if not 0 < args.fraccion_preparacion_hgs < 1:
        parser.error("--fraccion-preparacion-hgs debe estar entre 0 y 1, sin incluir extremos")
    if any(not 0 <= seed <= 2**32 - 1 for seed in args.semillas):
        parser.error("Cada semilla debe estar entre 0 y 4294967295")

    if args.testbed == "olist" and args.olist_npz is None:
        parser.error("--testbed olist exige --olist-npz")
    if args.testbed == "cvrplib" and (args.olist_npz is not None or args.olist_ids):
        parser.error("--olist-npz y --olist-ids solo valen con --testbed olist")
    if args.modo_inicializacion_hgs != "anytime" and any(
        method in METODOS_V3 and parsear_metodo(method)[0] == "hgs" and parsear_metodo(method)[1] is not None
        for method in args.metodos
    ):
        parser.error("los brazos HGS v3 sembrados exigen --modo-inicializacion-hgs anytime")

    config = tomli.loads(CONFIG.read_text(encoding="utf-8"))
    hashes = {record["file"]: record["sha256"] for record in manifest["archivos"]}
    names = args.instancias or manifest[args.perfil]
    with ExitStack() as stack:
        stack.enter_context(threadpool_limits(limits=1))
        bridge = None
        if any(method in ACS_METHODS for method in args.metodos):
            from acs_bridge import AcsBridge
            bridge = stack.enter_context(AcsBridge())
        olist_hash = None
        if args.testbed == "olist":
            from olist_datos import cargar_instancia_olist
            with np.load(args.olist_npz, allow_pickle=False) as archive:
                available = [int(i) for i in archive["ids"]]
            wanted = parse_olist_ids(args.olist_ids) if args.olist_ids else available
            missing = [i for i in wanted if i not in available]
            if missing:
                parser.error(f"problem_id ausentes en el .npz: {missing[:5]}")
            instances = [cargar_instancia_olist(args.olist_npz, i) for i in wanted]
            names = [instance.name for instance in instances]
            olist_hash = sha256(args.olist_npz.read_bytes()).hexdigest()
        else:
            instances = [load_instance(name, hashes) for name in dict.fromkeys(names)]
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        output = args.output or ROOT / "resultados" / timestamp
        output.mkdir(parents=True, exist_ok=False)
        metadata = {
            "version_protocolo": "v3", "testbed": args.testbed,
            "olist_npz": str(args.olist_npz) if args.testbed == "olist" else None,
            "olist_npz_sha256": olist_hash,
            "fecha_utc": timestamp, "python": sys.version, "plataforma": platform.platform(),
            "versiones": {
                package: version(package)
                for package in ("pyvrp", "vrplib", "numpy", "scipy", "scikit-learn", "threadpoolctl")
            },
            "instancias": list(dict.fromkeys(names)),
            "semillas": list(dict.fromkeys(args.semillas)),
            "metodos": list(dict.fromkeys(args.metodos)),
            "presupuesto_s": args.seconds, "presupuesto_iteraciones": args.iterations,
            "eps_factor_dbscan": args.eps_factor,
            "modo_inicializacion_hgs": args.modo_inicializacion_hgs,
            "fraccion_preparacion_hgs": args.fraccion_preparacion_hgs,
            "traza": args.traza, "rotar_metodos": args.rotar_metodos,
            "trazas_verificables": args.traza,
            "condiciones": args.condiciones,
            "calentamiento": {"instancia": "A-n32-k5", "semilla": 0, "iteraciones": 3}
            if args.calentar else None,
            "aco": bridge.metadata if bridge is not None else None,
            "sha256_config_hgs": sha256(CONFIG.read_bytes()).hexdigest(),
            **hashes_codigo(),
        }
        (output / "corrida.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
        print(f"Resultados: {output}", flush=True)
        if args.calentar:
            warm_args = copy.copy(args)
            warm_args.seconds, warm_args.iterations = None, 3
            warm_instance = load_instance("A-n32-k5", hashes)
            with (output / "calentamiento.jsonl").open("w", encoding="utf-8") as warm_file:
                for method in metadata["metodos"]:
                    row = run_case(warm_instance, method, 0 if method not in DETERMINISTIC_METHODS else None,
                                   warm_args, config, bridge)
                    warm_file.write(json.dumps(row, ensure_ascii=False) + "\n")
            print("Calentamiento terminado; comienza la evaluación.", flush=True)
        with (output / "resumen.csv").open("w", newline="", encoding="utf-8") as summary, (
            output / "soluciones.jsonl"
        ).open("w", encoding="utf-8") as solutions:
            writer = None
            for instance_idx, instance in enumerate(instances):
                for seed_idx, seed in enumerate(metadata["semillas"]):
                    methods = metadata["metodos"]
                    if args.rotar_metodos:
                        position = instance_idx * len(metadata["semillas"]) + seed_idx
                        offset = position % len(methods)
                        methods = methods[offset:] + methods[:offset]
                    for method in methods:
                        if method in DETERMINISTIC_METHODS and seed != metadata["semillas"][0]:
                            continue
                        row = run_case(instance, method, None if method in DETERMINISTIC_METHODS else seed,
                                       args, config, bridge)
                        solutions.write(json.dumps(row, ensure_ascii=False) + "\n")
                        solutions.flush()
                        flat = {key: value for key, value in row.items() if key not in {"rutas", "cargas", "detalle"}}
                        flat["faltas"] = ",".join(row["faltas"])
                        flat.update({key: row["detalle"].get(key) for key in (
                            "grupos_crudos", "ruido_dbscan", "eps_dbscan", "reparacion", "costo_inicial",
                            "segundos_preparacion", "segundos_reparacion", "limite_preparacion_s",
                            "semilla_espacial", "semilla_inyectada", "respaldo_hgs", "inicio_hgs_s",
                            "n_semillas_inyectadas", "penalizacion_inicial", "modo_penalizacion", "motivo"
                        )})
                        if writer is None:
                            writer = csv.DictWriter(summary, fieldnames=list(flat))
                            writer.writeheader()
                        writer.writerow(flat)
                        summary.flush()
                        print(
                            f"{instance.name:13} {method:15} seed={row['semilla']} "
                            f"factible={row['factible']} costo={row['costo']} "
                            f"t={row['segundos']:.3f}s {row['estado']}",
                            flush=True,
                        )


if __name__ == "__main__":
    main()

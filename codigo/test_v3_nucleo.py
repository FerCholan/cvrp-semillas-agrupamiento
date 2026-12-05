"""Pruebas de aceptación del núcleo Python v3 (sección A de IMPLEMENTACION_V3.md)."""
import copy
import csv
import inspect
import io
import json
import math
import os
import pickle
import time
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import numpy as np
from scipy.spatial.distance import cdist
import tomli
from threadpoolctl import threadpool_limits

import olist_datos
import piloto
import semillas


def instancia_euclidea(coords, amounts, capacity, fleet, name="sintetica"):
    coords = np.asarray(coords, dtype=float)
    distances = np.floor(cdist(coords, coords) + 0.5).astype(np.int64)
    return piloto.Instance(name, coords, np.asarray(amounts, dtype=np.int64), capacity, fleet,
                           distances, 1)


def instancia_aleatoria(n=30, semilla=3, capacidad=40, holgura=1.2):
    rng = np.random.default_rng(semilla)
    coords = np.vstack([[50, 50], rng.integers(0, 100, (n, 2))])
    montos = np.r_[0, rng.integers(1, 10, n)]
    flota = math.ceil(montos.sum() * holgura / capacidad)
    return instancia_euclidea(coords, montos, capacidad, flota)


def opciones(**extra):
    return SimpleNamespace(**{"eps_factor": 1.0, "traza": True, "iterations": 5,
                              "seconds": None, "modo_inicializacion_hgs": "anytime", **extra})


CONFIG = tomli.loads(piloto.CONFIG.read_text(encoding="utf-8"))
TOPE = 2 ** 31 - 1


def envolver_32(valor):
    """Valor de un entero de 32 bits en complemento a dos: lo que calcula el binario de PyVRP 0.5.0."""
    return ((valor + 2 ** 31) % 2 ** 32) - 2 ** 31


def costo_exacto(solucion, penalizacion):
    """D + P·E con enteros de Python (revisión 3.5)."""
    return solucion.distance() + penalizacion * solucion.excess_load()


def instancia_ml(semilla=11):
    """120 clientes en escala de mL: 12 de 900.000 y 108 de 1.000, capacidad 1.000.000 y 13 vehículos (factible).

    Con la penalización 1000, la mayoría de sus 25 soluciones aleatorias tiene D + 1000·E > 2**31 − 1. Es el ajuste de
    la instancia de la prueba 20 de la especificación de la revisión 3.5: con 40 clientes de 150.000 y 80 de 2.000 solo
    envuelve una flota que la hace infactible, porque PyVRP reparte los clientes en partes iguales entre las rutas.
    """
    rng = np.random.default_rng(semilla)
    coords = np.vstack([[500, 500], rng.integers(0, 1000, (120, 2))])
    montos = np.r_[0, [900_000] * 12, [1_000] * 108]
    rng.shuffle(montos[1:])
    return instancia_euclidea(coords, montos, 1_000_000, 13, name="sintetica-ml")


def instancia_q160(semilla=5):
    """40 clientes con demandas de 20.000 a 100.000 y capacidad 160.000, la escala de los estratos de Olist."""
    rng = np.random.default_rng(semilla)
    coords = np.vstack([[500, 500], rng.integers(0, 1000, (40, 2))])
    montos = np.r_[0, rng.integers(20_000, 100_001, 40)]
    return instancia_euclidea(coords, montos, 160_000, math.ceil(montos.sum() * 1.3 / 160_000),
                              name="sintetica-q160")


def rutas_de(solucion):
    return [[int(c) for c in ruta.visits()] for ruta in solucion.get_routes()]


CLAVES_32B = {
    "": {"regla", "constantes", "penalizacion", "r1", "r2", "srex", "poblacion", "q_max", "reparacion_rondas",
         "reinicios", "t_cert", "t_activacion"},
    "constantes": {"Q", "suma_demandas", "s3", "d_max", "a_max", "n_clientes", "k", "booster", "D_abs", "P_abs",
                   "completos_hasta", "parciales_hasta", "cargas_ok", "intra_ruta_ok", "certificado"},
    "penalizacion": {"inicial", "max_aplicada", "max_pedida", "cambios"},
    "r1": {"iteracion", "segundos", "t_cert", "origen", "pedida", "aplicada", "q"},
    "r2": {"iteracion", "segundos", "t_cert", "fase", "pedida", "aplicada", "q"},
    "srex": {"iteracion", "segundos", "t_cert", "penalizacion", "distancia", "exceso", "q"},
    "poblacion": {"revisiones_exactas", "revisiones_nativas", "ultima_limpia", "evento"},
    "evento": {"iteracion", "segundos", "t_cert", "origen", "penalizacion", "distancia", "exceso", "q"},
    "q_max": {"poblacion", "srex", "busqueda", "inyeccion_normal", "inyeccion_reforzada"},
    "ronda": {"ronda", "exceso", "distancia", "pedida", "aplicada", "recorte", "q"},
}
# ACS sembrado (sección 2.11 de la especificación de la revisión 3.5): solo la reparación de la semilla usa PyVRP.
CLAVES_32B_ACS = {"regla", "constantes", "r2", "q_max", "reparacion_rondas", "t_cert", "t_activacion"}


def comprobar_registro_32b(prueba, fila):
    """Esquema de la sección 2.4 de la especificación de la revisión 3.5, tipos JSON y coherencia de su sección 3."""
    d = fila["detalle"]
    a = d["aritmetica_32b"]

    def nativos(valor):
        if isinstance(valor, dict):
            return all(type(k) is str and nativos(v) for k, v in valor.items())
        if isinstance(valor, list):
            return all(nativos(v) for v in valor)
        return type(valor) in (str, int, float, bool, type(None))

    prueba.assertTrue(nativos(a))
    prueba.assertEqual(json.loads(json.dumps(a)), a)
    prueba.assertEqual(set(a), CLAVES_32B[""])
    prueba.assertEqual(a["regla"], "3.5")
    prueba.assertEqual(set(a["constantes"]), CLAVES_32B["constantes"])
    prueba.assertEqual(set(a["constantes"]["certificado"]), {"ga_normal", "reforzado_hasta_P"})
    prueba.assertEqual(set(a["penalizacion"]), CLAVES_32B["penalizacion"])
    prueba.assertEqual(a["penalizacion"]["inicial"], d["penalizacion_inicial"])
    cambios = a["penalizacion"]["cambios"]
    prueba.assertTrue(all(len(c) == 4 for c in cambios))
    prueba.assertEqual([c[1] for c in cambios], sorted(c[1] for c in cambios))  # instantes crecientes
    prueba.assertEqual(a["penalizacion"]["max_aplicada"], max([a["penalizacion"]["inicial"], *(c[3] for c in cambios)]))
    prueba.assertEqual(a["penalizacion"]["max_pedida"], max([a["penalizacion"]["inicial"], *(c[2] for c in cambios)]))
    for tipo in ("r1", "r2", "srex"):
        prueba.assertEqual(set(a[tipo]), {"n", "primera"})
        prueba.assertEqual(a[tipo]["n"] == 0, a[tipo]["primera"] is None, tipo)
        if a[tipo]["primera"] is not None:
            prueba.assertEqual(set(a[tipo]["primera"]), CLAVES_32B[tipo])
    poblacion = a["poblacion"]
    prueba.assertEqual(set(poblacion), CLAVES_32B["poblacion"])
    if poblacion["evento"] is not None:
        prueba.assertEqual(set(poblacion["evento"]), CLAVES_32B["evento"])
    prueba.assertEqual(set(a["q_max"]), CLAVES_32B["q_max"])
    for ronda in a["reparacion_rondas"]:
        prueba.assertEqual(set(ronda), CLAVES_32B["ronda"])
    prueba.assertEqual(sum(s.get("rondas_reparacion", 0) for s in d["semillas"]), len(a["reparacion_rondas"]))
    prueba.assertTrue(all(len(r) == 2 for r in a["reinicios"]))
    # Coherencia (sección 3 de la especificación).
    prueba.assertIn("segundos_desborde", d)
    prueba.assertEqual(d["desborde_detectado"], poblacion["evento"] is not None)
    prueba.assertEqual(d["segundos_desborde"] is not None, bool(d["desborde_detectado"]))
    certificados = [x["t_cert"] for x in (a["srex"]["primera"], poblacion["evento"]) if x is not None]
    prueba.assertEqual(a["t_cert"], min(certificados) if certificados else None)
    activaciones = [x["t_cert"] for x in (a["r1"]["primera"], a["r2"]["primera"]) if x is not None]
    prueba.assertEqual(a["t_activacion"], min(activaciones) if activaciones else None)
    if a["t_cert"] is not None:
        prueba.assertTrue(0 <= a["t_cert"] <= fila["segundos"])
    prueba.assertEqual(d["progreso"] == [], fila["estado"] == "presupuesto_en_inicializacion")


def registro_32b_sin_eventos(instancia=None, acs=False, inicial=20, booster=None):
    """Función común de prueba (sección 7 de la especificación de la revisión 3.5) para fabricar filas: el registro de 32
    bits sin eventos ni activaciones que escribe ``piloto``, el de HGS de la v3 (las 12 claves de la sección 2.4) o, con
    ``acs``, el de ACS sembrado (las 7 de ``piloto.CLAVES_32B_ACS``). Una fila HGS lleva además ``segundos_desborde``
    nulo y ``desborde_detectado`` falso en su detalle."""
    instancia = instancia if instancia is not None else instancia_aleatoria(n=10, semilla=4, capacidad=12, holgura=1.3)
    booster = CONFIG["penalty"]["repair_booster"] if booster is None else booster
    datos = piloto._Registro32b(0.0, piloto._constantes_32b(instancia, booster), inicial, booster).cerrar()
    datos = json.loads(json.dumps(datos))
    return {clave: datos[clave] for clave in piloto.CLAVES_32B_ACS} if acs else datos


class PickleRestringido(unittest.TestCase):
    def test_rechaza_global_peligroso_sin_ejecutarlo(self):
        with TemporaryDirectory() as tmp:
            ruta = Path(tmp) / "malo.pkl"
            ruta.write_bytes(b"cos\nsystem\n(S'echo pwned'\ntR.")
            with self.assertRaises(pickle.UnpicklingError):
                olist_datos.cargar_pickle_restringido(ruta)

    def test_acepta_dict_de_arreglos(self):
        original = {"a": np.arange(6, dtype=np.float32).reshape(2, 3), "b": np.arange(4)}
        with TemporaryDirectory() as tmp:
            ruta = Path(tmp) / "bueno.pkl"
            ruta.write_bytes(pickle.dumps(original))
            cargado = olist_datos.cargar_pickle_restringido(ruta)
        for clave in original:
            np.testing.assert_array_equal(cargado[clave], original[clave])
            self.assertEqual(cargado[clave].dtype, original[clave].dtype)


class ConversionOlist(unittest.TestCase):
    N = 6
    RUTAS = [[1, 2, 3], [4, 5]]

    def crear_raiz(self, tmp, desajuste=0.0, demandas_fila=None, diagonal=0.0, tour=None, vehiculos=2):
        raiz = Path(tmp) / "raiz"
        (raiz / "test_problems").mkdir(parents=True)
        (raiz / "best_known_solutions").mkdir()
        rng = np.random.default_rng(0)
        m, n = 3, self.N
        matriz = np.round(rng.uniform(1, 100, (m, n, n)), 1).astype(np.float32)
        for i in range(m):
            np.fill_diagonal(matriz[i], diagonal)
        demandas = np.tile(np.array(demandas_fila or [0, 3, 3, 3, 3, 3], dtype=np.float64), (m, 1))
        datos = {"positions": rng.uniform(-100, 100, (m, n, 2)),
                 "distance_matrix": matriz, "demands": demandas,
                 "capacities": np.full(m, 10.0)}
        (raiz / "test_problems" / f"vrp-test-size-{n}-sp-n_problems-256.pkl").write_bytes(pickle.dumps(datos))
        tour = tour or [0, 1, 2, 3, 0, 4, 5, 0]
        rutas = olist_datos._tours_a_rutas(tour)
        filas, tours = [], []
        for i in range(m):
            d = matriz[i].astype(np.float64)
            costo = sum(d[a, b] for r in rutas for a, b in zip([0, *r], [*r, 0]))
            filas.append(["", "SP", n, i, vehiculos, repr(float(costo) + (desajuste if i == 2 else 0.0))])
            tours.append(list(tour))
        with open(raiz / "best_known_solutions" / "best_known_costs_2024.csv", "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["", "dataset", "n_nodes", "problem_id", "vehicles", "cost"])
            w.writerows(filas)
        (raiz / "best_known_solutions" / "best_known_solutions_2024.pkl").write_bytes(
            pickle.dumps({"SP": {n: tours}, "Rio": {}}))
        return raiz, matriz

    def test_conversion_y_carga(self):
        with TemporaryDirectory() as tmp:
            raiz, matriz = self.crear_raiz(tmp)
            salida = olist_datos.convertir_estrato(raiz, "sp", self.N, "test", [0, 2], Path(tmp) / "out")
            self.assertEqual(salida.name, "olist-sp-6-test.npz")
            manifiesto = json.loads((salida.parent / "olist-sp-6-test.manifest.json").read_text())
            self.assertEqual(manifiesto["ids"], [0, 2])
            self.assertEqual(len(manifiesto["sha256_npz"]), 64)
            with np.load(salida, allow_pickle=False) as z:
                self.assertEqual(z["distance_matrix"].dtype, np.float32)
                self.assertEqual(z["demands"].dtype, np.int64)
                self.assertEqual(z["ids"].dtype, np.int64)
            inst = olist_datos.cargar_instancia_olist(salida, 2)
        self.assertEqual(inst.name, "olist-sp-6-test-002")
        self.assertEqual(inst.fleet, 2)  # ceil(15 / 10)
        self.assertEqual((inst.scale, inst.testbed), (100, "olist"))
        esperada = matriz[2].astype(np.float64)
        np.testing.assert_array_equal(inst.eval_distances, esperada)
        np.testing.assert_array_equal(inst.distances, np.rint(100 * esperada).astype(np.int64))
        self.assertEqual(inst.distances.dtype, np.int64)
        self.assertEqual(inst.amounts.tolist(), [0, 3, 3, 3, 3, 3])
        self.assertAlmostEqual(inst.eval_cost(self.RUTAS), inst.reference, places=6)
        self.assertAlmostEqual(inst.gap_pct(self.RUTAS), 0.0, places=6)

    def test_falla_si_el_costo_mejor_conocido_no_coincide(self):
        with TemporaryDirectory() as tmp:
            raiz, _ = self.crear_raiz(tmp, desajuste=5.0)
            salida = olist_datos.convertir_estrato(raiz, "sp", self.N, "test", [0, 2], Path(tmp) / "out")
            olist_datos.cargar_instancia_olist(salida, 0)  # el 0 sí coincide
            with self.assertRaises(ValueError):
                olist_datos.cargar_instancia_olist(salida, 2)

    def convertir(self, tmp, **extra):
        raiz, _ = self.crear_raiz(tmp, **extra)
        return olist_datos.convertir_estrato(raiz, "sp", self.N, "test", [0, 2], Path(tmp) / "out")

    def test_recorrido_mejor_conocido_que_viola_capacidad(self):
        with TemporaryDirectory() as tmp:
            salida = self.convertir(tmp, tour=[0, 1, 2, 3, 4, 0, 5, 0])  # 12 > 10
            with self.assertRaisesRegex(ValueError, "capacidad"):
                olist_datos.cargar_instancia_olist(salida, 0)

    def test_recorrido_mejor_conocido_que_viola_la_flota(self):
        with TemporaryDirectory() as tmp:
            salida = self.convertir(tmp, tour=[0, 1, 2, 0, 3, 4, 0, 5, 0])  # 3 rutas > fleet 2 (el CSV declara 2)
            with self.assertRaisesRegex(ValueError, "flota"):
                olist_datos.cargar_instancia_olist(salida, 0)

    def test_flota_de_prueba_es_la_de_la_mejor_conocida_si_pasa_de_k_min(self):
        # Corrección del 01/12/2026 (olist-rio-500-test-005: k_min = 49 y la mejor conocida usa 50): en la partición de
        # prueba la flota es max(k_min, vehículos de la mejor conocida), la regla de EARLI (sección 11.3). Si la mejor
        # conocida usa k_min, nada cambia.
        with TemporaryDirectory() as tmp:
            salida = self.convertir(tmp, tour=[0, 1, 2, 0, 3, 4, 0, 5, 0], vehiculos=3)   # Σd = 15, Q = 10: k_min 2
            inst = olist_datos.cargar_instancia_olist(salida, 0)
        self.assertEqual(inst.fleet, 3)
        self.assertAlmostEqual(inst.gap_pct([[1, 2], [3, 4], [5]]), 0.0, places=6)
        with TemporaryDirectory() as tmp:
            self.assertEqual(olist_datos.cargar_instancia_olist(self.convertir(tmp), 0).fleet, 2)

    def test_flota_de_validacion_sigue_en_k_min(self):
        with TemporaryDirectory() as tmp:
            raiz, _ = self.crear_raiz(tmp)
            origen = raiz / "test_problems" / f"vrp-test-size-{self.N}-sp-n_problems-256.pkl"
            origen.rename(origen.with_name(f"vrp-validation-size-{self.N}-sp-n_problems-64.pkl"))
            salida = olist_datos.convertir_estrato(raiz, "sp", self.N, "validation", [0], Path(tmp) / "out")
            self.assertEqual(olist_datos.cargar_instancia_olist(salida, 0).fleet, 2)

    def test_estratos_de_prueba_de_la_conversion_siguen_a_d1(self):
        # D-1: SP-100 y SP-500 con 256 instancias; convertir_protocolo ya no las deja en 128.
        self.assertEqual(olist_datos.ESTRATOS_PRUEBA,
                         (("sp", 100, 256), ("sp", 500, 256), ("sp", 200, 64), ("rio", 100, 64), ("rio", 500, 64)))

    def test_recorrido_que_no_cubre_a_todos(self):
        with TemporaryDirectory() as tmp:
            salida = self.convertir(tmp, tour=[0, 1, 2, 3, 0, 4, 0])
            with self.assertRaisesRegex(ValueError, "cobertura"):
                olist_datos.cargar_instancia_olist(salida, 0)

    def test_demandas_no_enteras(self):
        with TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError, "enteras"):
                self.convertir(tmp, demandas_fila=[0, 2.5, 3, 3, 3, 3])

    def test_n_distinto_del_nombre_del_archivo(self):
        with TemporaryDirectory() as tmp:
            salida = self.convertir(tmp)
            copia = salida.with_name("olist-sp-7-test.npz")
            copia.write_bytes(salida.read_bytes())
            with self.assertRaisesRegex(ValueError, "formas"):
                olist_datos.cargar_instancia_olist(copia, 0)

    def test_diagonal_no_nula(self):
        with TemporaryDirectory() as tmp:
            salida = self.convertir(tmp, diagonal=1.0)
            with self.assertRaisesRegex(ValueError, "diagonal"):
                olist_datos.cargar_instancia_olist(salida, 0)

    def test_id_ausente(self):
        with TemporaryDirectory() as tmp:
            salida = self.convertir(tmp)
            with self.assertRaisesRegex(ValueError, "ausente"):
                olist_datos.cargar_instancia_olist(salida, 1)

    def test_parse_olist_ids(self):
        self.assertEqual(piloto.parse_olist_ids(["0-2", "5,7", "2"]), [0, 1, 2, 5, 7])

    def test_validacion_no_trae_referencia(self):
        with TemporaryDirectory() as tmp:
            raiz, _ = self.crear_raiz(tmp)
            (raiz / "test_problems" / "vrp-test-size-6-sp-n_problems-256.pkl").rename(
                raiz / "test_problems" / "vrp-validation-size-6-sp-n_problems-64.pkl")
            salida = olist_datos.convertir_estrato(raiz, "sp", 6, "validation", [1], Path(tmp) / "out")
            inst = olist_datos.cargar_instancia_olist(salida, 1)
        self.assertIsNone(inst.reference)
        self.assertIsNone(inst.gap_pct([[1, 2, 3], [4, 5]]))


class CostoDirigido(unittest.TestCase):
    def test_eval_cost_asimetrico(self):
        d = np.array([[0, 1, 5], [4, 0, 2], [3, 7, 0]], dtype=float)
        inst = piloto.Instance("asim", np.zeros((3, 2)), np.array([0, 1, 1]), 2, 1,
                               np.rint(d * 100).astype(np.int64), 10.0, eval_distances=d, scale=100)
        self.assertEqual(inst.eval_cost([[1, 2]]), 1 + 2 + 3)
        self.assertEqual(inst.eval_cost([[2, 1]]), 5 + 7 + 4)
        self.assertAlmostEqual(inst.gap_pct([[1, 2]]), 100 * (6 / 10 - 1))
        self.assertEqual(inst.check([[1, 2]])[0], 600)

    def test_sin_eval_distances_usa_distances(self):
        inst = instancia_euclidea([(0, 0), (3, 4)], [0, 1], 1, 1)
        self.assertEqual(inst.eval_cost([[1]]), 10.0)
        self.assertEqual((inst.scale, inst.testbed), (1, "cvrplib"))


class Asignacion(unittest.TestCase):
    def instancia(self, capacidad, montos=(1, 1, 1, 1), fleet=2):
        coords = [(0, 0), (1, 0), (2, 0), (3, 0), (4, 0)][:len(montos) + 1]
        return instancia_euclidea(coords, [0, *montos], capacidad, fleet)

    def verificar(self, inst, asignacion, k):
        self.assertEqual(len(asignacion), len(inst.coords) - 1)
        rutas = semillas.secuenciar(inst, asignacion)
        self.assertEqual(sorted(c for r in rutas for c in r), list(range(1, len(inst.coords))))
        self.assertLessEqual(len(rutas), k)

    def test_cercano(self):
        inst = self.instancia(capacidad=2)
        asignacion, detalle = semillas.asignar(inst, np.array([[1.5, 0], [3.5, 0]]))
        self.assertEqual(detalle["camino"], "cercano")
        self.verificar(inst, asignacion, 2)

    def test_arrepentimiento(self):
        inst = self.instancia(capacidad=2)
        asignacion, detalle = semillas.asignar(inst, np.array([[2.5, 0], [100, 0]]))
        self.assertEqual(detalle["camino"], "arrepentimiento")
        self.assertEqual(detalle["exceso_carga"], 0)
        self.assertTrue((np.bincount(asignacion, minlength=2) <= 2).all())
        self.verificar(inst, asignacion, 2)

    def test_sin_highs_en_el_constructor_v3(self):
        # Protocolo 3.1 (C1/M1): la cascada es cercano -> arrepentimiento -> desborde.
        self.assertFalse(hasattr(semillas, "milp"))
        self.assertFalse(hasattr(semillas, "_highs"))
        self.assertEqual(list(inspect.signature(semillas.asignar).parameters), ["instance", "centros_"])

    def test_desborde(self):
        inst = self.instancia(capacidad=1)  # 4 clientes, 2 grupos de capacidad 1: imposible
        asignacion, detalle = semillas.asignar(inst, np.array([[2.5, 0], [100, 0]]))
        self.assertEqual(detalle["camino"], "desborde")
        self.assertGreater(detalle["exceso_carga"], 0)
        self.verificar(inst, asignacion, 2)


class ConstruirSemillas(unittest.TestCase):
    def test_todos_los_metodos_y_dosis(self):
        inst = instancia_aleatoria()
        casos = [(m, 1) for m in semillas.METODOS_SEMILLA] + [(m, 8) for m in semillas.METODOS_CENTROS]
        for metodo, dosis in casos:
            with self.subTest(metodo=metodo, dosis=dosis):
                primera = semillas.construir_semillas(inst, metodo, 11, dosis)
                segunda = semillas.construir_semillas(inst, metodo, 11, dosis)
                self.assertEqual(len(primera), dosis)
                self.assertEqual([s["rutas"] for s in primera], [s["rutas"] for s in segunda])
                for s in primera:
                    self.assertEqual(sorted(c for r in s["rutas"] for c in r), list(range(1, 31)))
                    self.assertLessEqual(len(s["rutas"]), inst.fleet)
                    for clave in ("metodo", "j", "camino", "costo_int", "costo_eval", "factible",
                                  "exceso_carga", "segundos", "mejorada", "costo_pre_mejora"):
                        self.assertIn(clave, s)
                    self.assertEqual(s["factible"], s["exceso_carga"] == 0)
                self.assertEqual([s["j"] for s in primera], [None] if dosis == 1 else list(range(8)))

    def test_vecino_y_ahorros_rechazan_dosis_8(self):
        inst = instancia_aleatoria()
        for metodo in ("vecino", "ahorros"):
            with self.assertRaises(ValueError):
                semillas.construir_semillas(inst, metodo, 1, 8)

    def test_mejorar_registra_costos(self):
        inst = instancia_aleatoria()
        invertir = lambda rutas: [list(reversed(r)) for r in rutas]
        mejoradas = semillas.construir_semillas(inst, "kmeans", 3, 8, mejorar=invertir)
        base = semillas.construir_semillas(inst, "kmeans", 3, 8)
        self.assertTrue(all(x["mejorada"] for x in mejoradas))
        self.assertFalse(any(x["mejorada"] for x in base))
        self.assertEqual([x["costo_pre_mejora"] for x in mejoradas], [x["costo_int"] for x in base])

    def test_semilla_vecino_con_desborde_respeta_flota(self):
        inst = instancia_euclidea([(0, 0), (1, 0), (2, 0), (3, 0), (4, 0)], [0, 1, 1, 1, 1], 1, 2)
        rutas = semillas.semilla_vecino(inst)
        self.assertEqual(sorted(c for r in rutas for c in r), [1, 2, 3, 4])
        self.assertLessEqual(len(rutas), 2)

    def test_centros_deterministas(self):
        inst = instancia_aleatoria()
        for metodo in semillas.METODOS_CENTROS:
            a = semillas.centros(inst, metodo, 5, j=3)
            b = semillas.centros(inst, metodo, 5, j=3)
            np.testing.assert_array_equal(a, b)
            self.assertEqual(len(a), inst.fleet)


class SemillasAleatoriasPyvrp(unittest.TestCase):
    """C1 (revisión 3.4): `soluciones_aleatorias` recibe como datos las 8 aleatorias que PyVRP genera en la corrida.

    No construye ni sortea nada: hace de salida del constructor y sigue el flujo común de mejora, reparación y
    registro de KM8, DB8 y RC8."""

    @staticmethod
    def particiones(inst, n=8):
        """`n` particiones distintas de los clientes en a lo sumo `fleet` rutas no vacías."""
        clientes = len(inst.coords) - 1
        tamano = math.ceil(clientes / inst.fleet)
        salida = []
        for k in range(n):
            orden = (np.random.default_rng(100 + k).permutation(clientes) + 1).tolist()
            salida.append([orden[i:i + tamano] for i in range(0, clientes, tamano)])
        return salida

    def test_usa_las_rutas_recibidas_en_orden_sin_modificarlas(self):
        inst = instancia_aleatoria()
        rutas_base = self.particiones(inst)
        self.assertEqual(len({json.dumps(r) for r in rutas_base}), 8)
        copia = copy.deepcopy(rutas_base)
        registros = semillas.construir_semillas(inst, "soluciones_aleatorias", 11, 8, rutas_base=rutas_base)
        self.assertEqual(rutas_base, copia)                         # no modifica la entrada
        self.assertEqual([r["j"] for r in registros], list(range(8)))
        # Los campos de siempre: los de K-Means salvo el exceso de la asignación a centros, que aquí no existe.
        claves = set(semillas.construir_semillas(inst, "kmeans", 11, 8)[0]) - {"exceso_carga_asignacion"}
        for j, r in enumerate(registros):
            with self.subTest(j=j):
                self.assertEqual(r["rutas"], rutas_base[j])
                self.assertEqual((r["metodo"], r["camino"]), ("soluciones_aleatorias", "aleatoria_pyvrp"))
                self.assertEqual(r["costo_pre_mejora"], inst.check(rutas_base[j])[0])
                self.assertEqual(r["costo_int"], inst.check(rutas_base[j])[0])
                self.assertFalse(r["mejorada"] or r["reparada"])
                self.assertEqual(r["factible"], r["exceso_carga"] == 0)
                self.assertEqual(set(r), claves)
        # No usa la semilla de la réplica ni eps_factor: con otros valores el resultado es el mismo.
        sin_tiempo = lambda rs: [{k: v for k, v in r.items() if k != "segundos"} for r in rs]  # noqa: E731
        otra = semillas.construir_semillas(inst, "soluciones_aleatorias", 99, 8, eps_factor=2.0, rutas_base=copia)
        self.assertEqual(sin_tiempo(registros), sin_tiempo(otra))

    def test_solo_dosis_8_y_exige_8_rutas_base(self):
        inst = instancia_aleatoria()
        rutas_base = self.particiones(inst)
        with self.assertRaisesRegex(ValueError, "dosis 8"):
            semillas.construir_semillas(inst, "soluciones_aleatorias", 11, 1, rutas_base=rutas_base[:1])
        for malas in (None, rutas_base[:7]):
            with self.subTest(rutas_base=None if malas is None else len(malas)):
                with self.assertRaisesRegex(ValueError, "rutas_base"):
                    semillas.construir_semillas(inst, "soluciones_aleatorias", 11, 8, rutas_base=malas)
        with self.assertRaisesRegex(ValueError, "rutas_base"):
            semillas.construir_semillas(inst, "kmeans", 11, 8, rutas_base=rutas_base)
        self.assertEqual(semillas.METODO_ALEATORIAS, "soluciones_aleatorias")
        self.assertEqual(semillas.CAMINO_ALEATORIA, "aleatoria_pyvrp")
        self.assertNotIn(semillas.METODO_ALEATORIAS, semillas.METODOS_SEMILLA)   # solo dosis 8: no entra en la dosis 1
        self.assertEqual(semillas.METODOS_ADMITIDOS, (*semillas.METODOS_SEMILLA, semillas.METODO_ALEATORIAS))
        self.assertEqual(piloto._PREFIJOS_V3["rs"], semillas.METODO_ALEATORIAS)

    def test_mejora_y_repara_igual_que_los_sembrados_espaciales(self):
        inst = instancia_aleatoria(n=10, semilla=4, capacidad=12, holgura=1.3)
        factibles = semillas.semilla_ahorros(inst)
        self.assertFalse(inst.check(factibles)[2])
        # Ocho soluciones infactibles: todos los clientes en una ruta, en órdenes distintos.
        rutas_base = [[(np.random.default_rng(k).permutation(10) + 1).tolist()] for k in range(8)]
        self.assertTrue(all(inst.check(r)[2] == ["capacidad"] for r in rutas_base))
        orden = []

        def mejorar(rutas):
            orden.append("mejorar")
            return rutas

        def reparar(rutas, ronda):
            orden.append("reparar")
            return rutas

        registros = semillas.construir_semillas(inst, "soluciones_aleatorias", 3, 8, mejorar=mejorar, reparar=reparar,
                                                rutas_base=rutas_base)
        # Mismo orden que en Reparacion.test_dosis_8_mejora_con_evaluador_normal_y_repara_si_sigue_infactible.
        self.assertEqual(orden, ["mejorar", "reparar", "reparar", "reparar"] * 8)
        self.assertTrue(all(r["mejorada"] and r["reparada"] and r["rondas_reparacion"] == 3 for r in registros))
        self.assertFalse(any(r["factible"] for r in registros))
        rondas = []

        def arregla_en_2(rutas, ronda):
            rondas.append(ronda)
            return factibles if ronda == 2 else rutas

        registros = semillas.construir_semillas(inst, "soluciones_aleatorias", 3, 8, mejorar=lambda r: r,
                                                reparar=arregla_en_2, rutas_base=rutas_base)
        self.assertEqual(rondas, [1, 2] * 8)                       # se detiene en cuanto queda factible
        for r in registros:
            self.assertTrue(r["factible"] and r["reparada"] and not r["factible_antes_reparacion"])
            self.assertEqual(r["rondas_reparacion"], 2)
            self.assertEqual(len(r["exceso_carga_por_ronda"]), 2)
            self.assertEqual(r["exceso_carga_por_ronda"][-1], 0)
            self.assertEqual(r["rutas"], factibles)


class AhorrosDirigidos(unittest.TestCase):
    D = [[0, 7, 5, 6], [1, 0, 5, 1], [1, 4, 0, 7], [2, 2, 3, 0]]

    def instancia(self, capacidad, fleet):
        d = np.array(self.D, dtype=np.int64)
        return piloto.Instance("asim4", np.zeros((4, 2)), np.array([0, 1, 1, 1]), capacidad, fleet, d, 1)

    def test_no_invierte_rutas(self):
        inst = self.instancia(3, 1)
        rutas = semillas.semilla_ahorros(inst, ajustar_flota=False)
        self.assertEqual(rutas, [[3, 1, 2]])
        invertida = [list(reversed(rutas[0]))]
        self.assertLess(inst.check(invertida)[0], inst.check(rutas)[0])  # el caso premia invertir

    def test_respeta_capacidad_y_ajusta_flota(self):
        inst = self.instancia(2, 2)
        for ajustar in (False, True):
            rutas = semillas.semilla_ahorros(inst, ajustar_flota=ajustar)
            self.assertEqual(sorted(c for r in rutas for c in r), [1, 2, 3])
            if not ajustar:
                self.assertTrue(all(len(r) <= 2 for r in rutas))
            else:
                self.assertLessEqual(len(rutas), 2)


class Penalizacion(unittest.TestCase):
    def test_formula_calibrada(self):
        d = np.array([[0, 10, 20], [10, 0, 30], [20, 30, 0]])
        inst = piloto.Instance("toy", np.zeros((3, 2)), np.array([0, 2, 3]), 5, 1, d, 1)
        self.assertEqual(piloto.penalizacion_calibrada(inst), 8)  # 20 / 2.5
        chico = piloto.Instance("toy", np.zeros((3, 2)), np.array([0, 50, 50]), 100, 1, d, 1)
        self.assertEqual(piloto.penalizacion_calibrada(chico), 1)


class ParsearMetodo(unittest.TestCase):
    ESPERADO = {
        "hgs": ("hgs", None, 0, "fija"), "hgs+cal": ("hgs", None, 0, "calibrada"),
        "km1-hgs": ("hgs", "kmeans", 1, "fija"), "db1-hgs": ("hgs", "dbscan", 1, "fija"),
        "rc1-hgs": ("hgs", "aleatorios", 1, "fija"),
        "km8-hgs": ("hgs", "kmeans", 8, "fija"), "db8-hgs": ("hgs", "dbscan", 8, "fija"),
        "rc8-hgs": ("hgs", "aleatorios", 8, "fija"),
        "nn1-hgs": ("hgs", "vecino", 1, "fija"), "cw1-hgs": ("hgs", "ahorros", 1, "fija"),
        "km1-hgs+cal": ("hgs", "kmeans", 1, "calibrada"), "km8-hgs+cal": ("hgs", "kmeans", 8, "calibrada"),
        "rs8-hgs": ("hgs", "soluciones_aleatorias", 8, "fija"),
        "rs8-hgs+cal": ("hgs", "soluciones_aleatorias", 8, "calibrada"),
        "acs": ("acs", None, 0, "fija"), "km1-acs": ("acs", "kmeans", 1, "fija"),
        "db1-acs": ("acs", "dbscan", 1, "fija"), "rc1-acs": ("acs", "aleatorios", 1, "fija"),
        "clarke-wright": ("clarke-wright", None, 0, "fija"),
        "clarke-wright-dirigido": ("clarke-wright-dirigido", None, 0, "fija"),
    }

    def test_cubre_todos_los_nombres(self):
        self.assertLessEqual(set(self.ESPERADO), set(piloto.METODOS_V3))
        for nombre, esperado in self.ESPERADO.items():
            with self.subTest(nombre=nombre):
                self.assertEqual(piloto.parsear_metodo(nombre), esperado)

    def test_nombre_desconocido(self):
        with self.assertRaises(ValueError):
            piloto.parsear_metodo("kmeans-hgs")


class HgsAnytime(unittest.TestCase):
    def setUp(self):
        hilos = threadpool_limits(limits=1)
        hilos.__enter__()
        self.addCleanup(hilos.__exit__, None, None, None)
        self.inst = instancia_aleatoria(n=10, semilla=4, capacidad=12, holgura=1.3)

    def correr(self, metodo, semilla=7, **extra):
        capturado = {}
        real = piloto.GeneticAlgorithm

        def espia(*args):
            capturado["inicial"] = args[6]
            return real(*args)

        args = opciones(**extra)
        with patch.object(piloto, "GeneticAlgorithm", side_effect=espia):
            resultado = piloto.solve_hgs(self.inst, metodo, semilla, args, CONFIG, perf_counter(), math.inf)
        return resultado, capturado["inicial"]

    @staticmethod
    def rutas(sol):
        return [list(r.visits()) for r in sol.get_routes()]

    def test_inyecta_semillas_y_conserva_aleatorias(self):
        (_, _, _, base, _), pop_base = self.correr("hgs")
        self.assertEqual(len(pop_base), 25)
        for metodo, s in (("km8-hgs", 8), ("km1-hgs", 1), ("nn1-hgs", 1), ("rs8-hgs", 8)):
            with self.subTest(metodo=metodo):
                (_, _, _, detalle, estado), pop = self.correr(metodo)
                self.assertEqual(estado, "terminada")
                self.assertEqual(len(pop), 25)
                self.assertEqual([self.rutas(x) for x in pop[:25 - s]],
                                 [self.rutas(x) for x in pop_base[:25 - s]])
                self.assertTrue(detalle["semilla_inyectada"])
                self.assertEqual(detalle["n_semillas_inyectadas"], s)
                self.assertEqual(len(detalle["semillas"]), s)
                self.assertEqual(sorted(x.distance() for x in pop[25 - s:]),
                                 sorted(x["costo_int"] for x in detalle["semillas"]))
                for clave in ("segundos_preparacion", "modo_inicializacion_hgs", "penalizacion_inicial",
                              "modo_penalizacion"):
                    self.assertIn(clave, detalle)
                self.assertEqual(detalle["modo_inicializacion_hgs"], "anytime")
                self.assertEqual(detalle["modo_penalizacion"], "fija")
                self.assertEqual(detalle["penalizacion_inicial"], CONFIG["penalty"]["init_capacity_penalty"])
                factibles = [x for x in detalle["semillas"] if x["factible"]]
                if factibles:
                    self.assertEqual(detalle["mejor_factible"][0]["costo"],
                                     min(x["costo_int"] for x in factibles))
        self.assertFalse(base.get("semilla_inyectada", False))

    def test_sembrado_exige_modo_anytime(self):
        with self.assertRaises(ValueError):
            self.correr("km1-hgs", modo_inicializacion_hgs="acotado")

    def test_penalizacion_calibrada_en_detalle(self):
        (_, _, _, detalle, _), _ = self.correr("km1-hgs+cal")
        self.assertEqual(detalle["modo_penalizacion"], "calibrada")
        self.assertEqual(detalle["penalizacion_inicial"], piloto.penalizacion_calibrada(self.inst))
        self.assertTrue(detalle["semilla_inyectada"])

    def test_run_case_agrega_columnas_v3(self):
        fila = piloto.run_case(self.inst, "km8-hgs", 7, opciones(), CONFIG)
        self.assertEqual(fila["testbed"], "cvrplib")
        self.assertIsInstance(fila["costo_eval"], float)
        self.assertEqual(fila["costo_eval"], float(fila["costo"]))
        self.assertIn("brecha_eval_pct", fila)


class ControlRS8Hgs(unittest.TestCase):
    """C1 (revisión 3.4) con HGS real: RS8 tiene la población de HGS-def salvo sus 8 últimas aleatorias, que entran
    mejoradas (y reparadas si hacía falta) en sus mismas posiciones, con la mejora y el reparador de KM8."""

    def setUp(self):
        hilos = threadpool_limits(limits=1)
        hilos.__enter__()
        self.addCleanup(hilos.__exit__, None, None, None)
        # Flota justa: con la semilla 7, la mitad de las 8 aleatorias sigue infactible tras la mejora y se repara.
        self.inst = instancia_aleatoria(n=15, semilla=2, capacidad=20, holgura=1.0)

    @staticmethod
    def rutas(sol):
        return [[int(c) for c in r.visits()] for r in sol.get_routes()]

    def correr(self, metodo, semilla=7):
        """Corre solve_hgs con espías y devuelve lo que vieron.

        `inicial`: las 25 soluciones que recibe GeneticAlgorithm. `llamada`: (args, kwargs) de construir_semillas.
        `cadena`: [(fase, entrada, salida)] de cada llamada a mejorar y a reparar. `busquedas`: [(fase, evaluador)] de
        cada búsqueda local hecha dentro de mejorar o de reparar. `normales`: evaluadores que devolvió
        PenaltyManager.get_cost_evaluator. `reparadores`: argumentos posicionales de cada construcción de
        piloto._reparador, y `registros`, su argumento `registro` (revisión 3.5)."""
        vista = SimpleNamespace(inicial=None, llamada=None, cadena=[], busquedas=[], normales=[], reparadores=[],
                                registros=[])
        fase = [None]
        real_ga, real_construir = piloto.GeneticAlgorithm, semillas.construir_semillas
        real_local, real_reparador = piloto._busqueda_local, piloto._reparador
        real_normal = piloto.PenaltyManager.get_cost_evaluator

        def espia_ga(*args):
            vista.inicial = list(args[6])
            return real_ga(*args)

        def normal(self_):
            evaluador = real_normal(self_)
            vista.normales.append(evaluador)
            return evaluador

        class Busqueda:
            def __init__(self, busqueda):
                self._busqueda = busqueda

            def __call__(self, solucion, evaluador):
                if fase[0] is not None:
                    vista.busquedas.append((fase[0], evaluador))
                return self._busqueda(solucion, evaluador)

        def reparador(*args, **kwargs):
            vista.reparadores.append(args)
            vista.registros.append(kwargs.get("registro"))
            return real_reparador(*args, **kwargs)

        def en_fase(nombre, funcion):
            def envuelta(rutas, *extra):
                fase[0] = nombre
                try:
                    salida = funcion(rutas, *extra)
                finally:
                    fase[0] = None
                vista.cadena.append((nombre, copy.deepcopy(rutas), copy.deepcopy(salida)))
                return salida
            return envuelta

        def espia_construir(*args, mejorar=None, reparar=None, **kwargs):
            vista.llamada = (args, dict(kwargs, mejorar=mejorar, reparar=reparar))
            return real_construir(*args, mejorar=mejorar and en_fase("mejorar", mejorar),
                                  reparar=reparar and en_fase("reparar", reparar), **kwargs)

        with patch.object(piloto, "GeneticAlgorithm", side_effect=espia_ga), \
                patch.object(semillas, "construir_semillas", side_effect=espia_construir), \
                patch.object(piloto, "_busqueda_local", side_effect=lambda *a: Busqueda(real_local(*a))), \
                patch.object(piloto, "_reparador", side_effect=reparador), \
                patch.object(piloto.PenaltyManager, "get_cost_evaluator", normal):
            _, _, _, detalle, estado = piloto.solve_hgs(self.inst, metodo, semilla, opciones(), CONFIG,
                                                       perf_counter(), math.inf)
        self.assertEqual(estado, "terminada")
        vista.detalle = detalle
        return vista

    def test_rs8_mejora_las_ultimas_8_aleatorias_de_la_misma_corrida(self):
        hgs, rs8 = self.correr("hgs"), self.correr("rs8-hgs")
        self.assertEqual((len(hgs.inicial), len(rs8.inicial)), (25, 25))
        # Las 17 primeras son exactamente las aleatorias de HGS-def de la misma réplica.
        self.assertEqual([self.rutas(s) for s in rs8.inicial[:17]], [self.rutas(s) for s in hgs.inicial[:17]])
        # La semilla j parte de la aleatoria 17 + j de HGS-def: es lo que recibe la mejora, en ese orden.
        mejoras = [i for i, (nombre, _, _) in enumerate(rs8.cadena) if nombre == "mejorar"]
        self.assertEqual([rs8.cadena[i][1] for i in mejoras], [self.rutas(s) for s in hgs.inicial[17:]])
        registros = rs8.detalle["semillas"]
        self.assertEqual([r["j"] for r in registros], list(range(8)))
        reparadas = 0
        for j, inicio in enumerate(mejoras):
            with self.subTest(j=j):
                fin = mejoras[j + 1] if j + 1 < len(mejoras) else len(rs8.cadena)
                cadena = rs8.cadena[inicio:fin]          # la mejora y, si hizo falta, las rondas de reparación
                for previa, siguiente in zip(cadena, cadena[1:]):
                    self.assertEqual(siguiente[0], "reparar")
                    self.assertEqual(siguiente[1], previa[2])           # cada ronda repara la salida anterior
                r, final = registros[j], rs8.inicial[17 + j]
                self.assertEqual(self.rutas(final), cadena[-1][2])      # vuelve a su misma posición
                self.assertEqual(r["costo_pre_mejora"], hgs.inicial[17 + j].distance())
                self.assertEqual(r["costo_int"], final.distance())
                self.assertEqual(r["factible"], final.is_feasible())
                self.assertEqual((r["camino"], r["mejorada"]), ("aleatoria_pyvrp", True))
                self.assertEqual(r["rondas_reparacion"], len(cadena) - 1)
                self.assertEqual(r["reparada"], len(cadena) > 1)
                self.assertEqual(r["factible_antes_reparacion"], len(cadena) == 1)
                reparadas += r["reparada"]
        self.assertTrue(0 < reparadas < 8, reparadas)       # la instancia ejercita los dos caminos
        # Comparación por posición (sin ordenar): las 8 de la población son las semillas registradas, en orden j.
        self.assertEqual([s.distance() for s in rs8.inicial[17:]], [r["costo_int"] for r in registros])
        d = rs8.detalle
        self.assertTrue(d["semilla_inyectada"])
        self.assertEqual(d["n_semillas_inyectadas"], 8)
        self.assertEqual((d["modo_inicializacion_hgs"], d["modo_penalizacion"]), ("anytime", "fija"))
        self.assertEqual(d["penalizacion_inicial"], CONFIG["penalty"]["init_capacity_penalty"])
        factibles = [r["costo_int"] for r in registros if r["factible"]]
        self.assertTrue(factibles)
        self.assertEqual(d["mejor_factible"][0]["costo"], min(factibles))
        self.assertEqual(d["mejor_factible"][0]["segundos"], d["segundos_preparacion"])

    def test_rs8_recibe_las_aleatorias_y_las_mismas_funciones_de_mejora_y_reparacion(self):
        hgs, rs8, km8 = self.correr("hgs"), self.correr("rs8-hgs"), self.correr("km8-hgs")
        args, kwargs = rs8.llamada
        self.assertEqual(args[1:4], ("soluciones_aleatorias", 7, 8))
        self.assertIsNotNone(kwargs["mejorar"])
        self.assertIsNotNone(kwargs["reparar"])
        self.assertEqual(kwargs["rutas_base"], [self.rutas(s) for s in hgs.inicial[17:]])
        self.assertEqual(km8.llamada[0][1:4], ("kmeans", 7, 8))
        self.assertNotIn("rutas_base", km8.llamada[1])           # los demás brazos llaman igual que antes
        self.assertIsNone(hgs.llamada)                            # HGS-def no construye semillas

    def test_rs8_usa_la_misma_mejora_y_el_mismo_reparador_que_km8(self):
        """Revisión externa: RS8 no tiene un camino propio de mejora ni de reparación."""
        vistas = {m: self.correr(m) for m in ("rs8-hgs", "km8-hgs")}
        tipos = {}
        for metodo, v in vistas.items():
            with self.subTest(metodo=metodo):
                # (1) Un solo reparador, el de la corrida: evaluador reforzado y penalización reforzada base.
                self.assertEqual(len(v.reparadores), 1)
                _, _, evaluador, penalizacion = v.reparadores[0]
                self.assertIs(evaluador.__func__, piloto.PenaltyManager.get_booster_cost_evaluator)
                self.assertEqual(penalizacion(),
                                 evaluador.__self__._capacity_penalty * CONFIG["penalty"]["repair_booster"])
                # Revisión 3.5: el reparador registra sus rondas en el registro de 32 bits de la misma corrida.
                self.assertIs(v.registros[0], evaluador.__self__.registro)
                self.assertIs(v.detalle["aritmetica_32b"], v.registros[0].datos)
                tipos[metodo] = [type(a).__name__ for a in (*v.reparadores[0], v.registros[0])]
                # (2) Cada semilla tiene exactamente una búsqueda de mejora, con el evaluador normal de la corrida, y
                # después una búsqueda por cada ronda de reparación que registra.
                registros = v.detalle["semillas"]
                esperadas = [f for r in registros for f in ["mejorar"] + ["reparar"] * r["rondas_reparacion"]]
                self.assertEqual([f for f, _ in v.busquedas], esperadas)
                for f, ev in v.busquedas:
                    if f == "mejorar":
                        self.assertTrue(any(ev is n for n in v.normales))
                # (3) Rondas dentro del tope del protocolo 3.3 y un exceso registrado por ronda.
                for r in registros:
                    self.assertIn(r["rondas_reparacion"], range(0, semillas.RONDAS_REPARACION + 1))
                    self.assertEqual(len(r["exceso_carga_por_ronda"]), r["rondas_reparacion"])
        self.assertEqual(tipos["rs8-hgs"], tipos["km8-hgs"])
        self.assertTrue(any(r["reparada"] for r in vistas["rs8-hgs"].detalle["semillas"]))


class AcsSembrado(unittest.TestCase):
    def setUp(self):
        self.inst = instancia_aleatoria(n=10, semilla=4, capacidad=12, holgura=1.3)

    @staticmethod
    def puente():
        puente = Mock()
        puente.solve.return_value = ([[1]], 3, 0.1, {}, "terminada")
        return puente

    def resolver(self, metodo, semillas_falsas):
        puente = self.puente()
        with patch.object(semillas, "construir_semillas", return_value=semillas_falsas) as constructor:
            _, _, _, detalle, _ = piloto.solve_acs(self.inst, metodo, 5, opciones(traza=False),
                                                   perf_counter(), math.inf, puente)
        return puente, detalle, constructor

    def test_semilla_factible_se_pasa_al_puente(self):
        rutas = semillas.semilla_ahorros(self.inst)
        costo, _, errores = self.inst.check(rutas)
        self.assertFalse(errores, "la instancia de prueba debe admitir la semilla de ahorros")
        falsa = [{"rutas": rutas, "factible": True, "costo_int": costo, "camino": "x"}]
        puente, detalle, constructor = self.resolver("rc1-acs", falsa)
        self.assertEqual(puente.solve.call_args.kwargs["initial_routes"], rutas)
        self.assertTrue(detalle["semilla_inyectada"])
        self.assertEqual(constructor.call_args.args[1], "aleatorios")

    def test_semilla_infactible_corre_sin_semilla(self):
        falsa = [{"rutas": [[1, 2, 3]], "factible": False, "costo_int": 1, "camino": "desborde"}]
        puente, detalle, _ = self.resolver("db1-acs", falsa)
        self.assertIsNone(puente.solve.call_args.kwargs["initial_routes"])
        self.assertFalse(detalle["semilla_inyectada"])
        self.assertEqual(detalle["motivo"], "semilla_infactible")

    def test_acs_sin_semilla_no_construye(self):
        puente = self.puente()
        with patch.object(semillas, "construir_semillas") as constructor:
            piloto.solve_acs(self.inst, "acs", 5, opciones(traza=False), perf_counter(), math.inf, puente)
        constructor.assert_not_called()


class ClarkeWrightDirigido(unittest.TestCase):
    def test_reporta_vehiculos_usados_sin_ajustar(self):
        inst = instancia_aleatoria(n=20, semilla=9, capacidad=15, holgura=1.0)
        fila = piloto.run_case(inst, "clarke-wright-dirigido", None, opciones(), CONFIG)
        esperado = semillas.semilla_ahorros(inst, ajustar_flota=False)
        self.assertEqual(fila["vehiculos"], len(esperado))
        self.assertEqual(fila["costo"], inst.check(esperado)[0])


# Capturado con el código v2 congelado (X-n120-k6, hgs, semilla 204, 60 iteraciones).
RUTAS_BASE_X120 = [
    [14, 32, 66, 6, 113, 28, 35, 37, 38, 55, 95, 64, 92, 26, 72, 71, 13, 97, 80, 24],
    [106, 41, 9, 51, 70, 86, 56, 74, 111, 19, 43, 89, 107, 99, 61, 85, 59, 17, 108, 68],
    [48, 44, 33, 49, 12, 21, 53, 3, 8, 58, 90, 45, 88, 62, 63, 75, 10, 73, 25, 30],
    [40, 101, 47, 22, 11, 18, 112, 116, 27, 115, 119, 15, 2, 16, 76, 82, 60, 4, 57, 23],
    [20, 77, 81, 79, 100, 104, 105, 103, 5, 39, 109, 83, 118, 67, 87, 34, 69, 91, 84, 117],
    [78, 7, 50, 36, 65, 52, 96, 93, 54, 94, 110, 98, 31, 29, 114, 1, 102, 46, 42],
]


class Regresion(unittest.TestCase):
    def test_hgs_v2_x_n120_k6_semilla_204(self):
        manifiesto = json.loads((piloto.DATA / "procedencia.json").read_text(encoding="utf-8"))
        hashes = {r["file"]: r["sha256"] for r in manifiesto["archivos"]}
        inst = piloto.load_instance("X-n120-k6", hashes)
        args = SimpleNamespace(eps_factor=1.0, traza=False, iterations=60, seconds=None)
        with threadpool_limits(limits=1):
            fila = piloto.run_case(inst, "hgs", 204, args, CONFIG)
        self.assertEqual(fila["costo"], 62062)
        self.assertEqual(fila["iteraciones"], 60)
        self.assertEqual([[int(c) for c in r] for r in fila["rutas"]], RUTAS_BASE_X120)


# Huellas capturadas en b725ce2 (antes de la revisión 3.4) con Python 3.10.11, PyVRP 0.5.0, numpy 1.26.4,
# scikit-learn 1.7.2 y un hilo. Cada una es el SHA-256 de la población inicial que recibe GeneticAlgorithm, los costos
# de la traza, las rutas finales y las iteraciones (instancia_aleatoria(n=30, semilla=3, capacidad=40, holgura=1.2),
# semilla 7, 40 iteraciones). Con otro entorno las huellas dejan de valer.
HUELLAS_B725CE2 = {
    "hgs": "ce2540eca784e659a5f16a257242fcfe621da07a46e8a401c4b895ae6f2c718b",
    "hgs+cal": "c633274908ededf930578ebaae48efc8ed93a8d7c82f307d6fc063f6627785b9",
    "km1-hgs": "23df2e57c98f58d3ea3334439f381709b688a134fc67408a16e5c7e0f33a05c0",
    "db1-hgs": "bf57bfb1b3d6e489e952e5321f8711780b9f2bc36c8bd8d31c1a5fb205b5799c",
    "rc1-hgs": "18999bd13320eef8c1812cd75869a6de7e0b878c1214a18023ac202c66334cc7",
    "km8-hgs": "c5db119cb393e9ae17be2002fbd696c1e2079794bf4602f5e954c9ac9f512fb7",
    "db8-hgs": "5187df680694b5af4a4c55ba355a6dd6844ac44de32e854827af5fe9c2dc3f83",
    "rc8-hgs": "9e4333dd4a7b868bb4e3f01e33312b148dbcdf1cbdf8ee6bcdc57f870a8a1b46",
    "nn1-hgs": "85d6d53ed490e2ed15feedc5ca2f82bb259fe729c17a909e2a2aad31e63b1afd",
    "cw1-hgs": "01888dedbce5237e5ada52ad40bf6f9bfeb438964b0f148ac9611d25ee5c7264",
    "km8-hgs+cal": "06673caa874990730562849345e71dcfaa948395d3ae3cef88919091cf24489c",
}

# Huellas capturadas en f28e895 (revisión 3.4, antes de la aritmética de 32 bits de la revisión 3.5) con el mismo
# entorno y la misma receta, pero con 120 iteraciones y con detalle["penalizacion_max"] entre los datos hasheados: así
# corren las guardias de las iteraciones 50 y 100 y al menos una actualización de la penalización, que las de 40 no
# alcanzan. Procedencia, comandos y comprobación cruzada: verificacion/aritmetica_32b/referencia_f28e895/.
HUELLAS_F28E895_120 = {
    "hgs": "feae27aa5003b701f826aaea7fe1ddf184bd1d19ebe44360a818974004c20132",
    "hgs+cal": "8bdceb291cdc6b9eabd32410a768579ea0513d733876c789a42647ad9e5832d5",
    "km1-hgs": "95f3d6aa5e7a8a67313e2827c596c6c4f5f27139881e043af884b71f633ff5c8",
    "db1-hgs": "1e6ad3b123152eb16da3d0a987625c4c98e7761d85eef51f6b1fb12de9ccd90a",
    "rc1-hgs": "c884ca56574c285ee9b847dfc63705179198668b651e2fe8942608710de5bbfd",
    "km8-hgs": "a9cc7074bccbe8a2901ee1f315e914261438d5fec7c717205827f03f1f32d554",
    "db8-hgs": "26160e285161908de135408a453d1f9195049f13a69704146b284bd2a509ee56",
    "rc8-hgs": "f355bd3c1b332fa17412f59139485831a7a72bcab6740f0694ae59c95e897c07",
    "nn1-hgs": "30a1570fc7c7979537f35fa3d36a0c77f379e2f55abd6bd1e76c10d2d09d2920",
    "cw1-hgs": "9e8cce545c8ee56303ae628e844a6b4644fc1aad72c7f949d836a46fff0685ff",
    "km8-hgs+cal": "1462a6d7b59a60f9712f4267788308b25384b883f76dcf08bd7f1cb91677fdcf",
    "rs8-hgs": "df90c2391ceeac688ea98cdc8dc7ede8e10e9ca3a090b4001e030e2c81dcf37e",
    "rs8-hgs+cal": "050207ade43753ed74a1e5436e394fef3c09365706b7885a4e40a56108315a6e",
}
# Control RS8 con la receta exacta de 40 iteraciones de HUELLAS_B725CE2, tomada en f28e895. Coinciden con las que midió
# un diseñador de la revisión 3.5 con el mismo código (especificacion_desbordes.md, sección 1, punto 2).
HUELLAS_F28E895_RS8 = {
    "rs8-hgs": "820a5e665312ca8166daa0f9376a6aaf7a13bf63fa3dbc3dc1a31d1335c5daa9",
    "rs8-hgs+cal": "e0f8ccdf411f6efda4661fa002d328c2affc01b03b386af54f69071a30b2be9c",
}


class TrayectoriasExistentes(unittest.TestCase):
    """Guardia de caracterización (revisión 3.4): agregar RS8 no cambia el azar, la población inicial ni la trayectoria
    de los brazos HGS que ya existían. Desde la revisión 3.5 guarda también las huellas de f28e895 con 120
    iteraciones."""

    @staticmethod
    def huella(metodo, iteraciones=40, con_penalizacion=False):
        inst = instancia_aleatoria(n=30, semilla=3, capacidad=40, holgura=1.2)
        capturado = {}
        real = piloto.GeneticAlgorithm

        def espia(*args):
            capturado["inicial"] = [[[int(c) for c in r.visits()] for r in s.get_routes()] for s in args[6]]
            return real(*args)

        with threadpool_limits(limits=1), patch.object(piloto, "GeneticAlgorithm", side_effect=espia):
            fila = piloto.run_case(inst, metodo, 7, opciones(iterations=iteraciones), CONFIG)
        datos = {"inicial": capturado["inicial"],
                 "costos": [e["costo"] for e in fila["detalle"]["mejor_factible"]],
                 "rutas": [[int(c) for c in r] for r in fila["rutas"]],
                 "iteraciones": fila["iteraciones"]}
        if con_penalizacion:
            datos["penalizacion_max"] = fila["detalle"]["penalizacion_max"]
        return sha256(json.dumps(datos, sort_keys=True).encode("utf-8")).hexdigest()

    def test_poblacion_y_trayectoria_de_los_brazos_existentes_no_cambian(self):
        for metodo, esperada in HUELLAS_B725CE2.items():
            with self.subTest(metodo=metodo):
                self.assertEqual(self.huella(metodo), esperada, f"{metodo}: la huella difiere de la de b725ce2")

    def test_huellas_de_120_iteraciones_no_cambian(self):
        self.assertEqual(sorted(HUELLAS_F28E895_120), sorted([*HUELLAS_B725CE2, "rs8-hgs", "rs8-hgs+cal"]))
        for metodo, esperada in HUELLAS_F28E895_120.items():
            with self.subTest(metodo=metodo):
                self.assertEqual(self.huella(metodo, iteraciones=120, con_penalizacion=True), esperada,
                                 f"{metodo}: la huella de 120 iteraciones difiere de la de f28e895")

    def test_trayectoria_de_rs8_no_cambia(self):
        self.assertEqual(sorted(HUELLAS_F28E895_RS8), ["rs8-hgs", "rs8-hgs+cal"])
        for metodo, esperada in HUELLAS_F28E895_RS8.items():
            with self.subTest(metodo=metodo):
                self.assertEqual(self.huella(metodo), esperada,
                                 f"{metodo}: la huella de 40 iteraciones difiere de la de f28e895")


# SHA-256 de la referencia de inercia versionada (codigo/caracterizacion/inercia_f28e895.jsonl), tomada en f28e895 con
# `inercia_32b.py capturar` sobre `git archive f28e895 codigo`. No se regenera: una diferencia es un cambio de
# trayectoria.
SHA256_INERCIA_F28E895 = "2c9e85682592fad2e6fcac5138ee9198469417877eaf1a441be6cddbf3298158"


class ReferenciaDeInercia(unittest.TestCase):
    """Paso 0 de la revisión 3.5: referencia de inercia de 36 corridas por iteraciones (validación de Olist y X-n120-k6
    y X-n351-k40 con la réplica 101), tomada en f28e895 con inercia_32b.py y un espía de solo lectura."""

    @classmethod
    def setUpClass(cls):
        import importlib
        cls.h = importlib.import_module("inercia_32b")

    def test_casos_son_los_36_de_la_especificacion(self):
        esperados = set()
        for estrato, ident in (("sp-500", 27), ("rio-500", 47)):
            esperados |= {f"olist/{estrato}/{ident}/{b}/400" for b in ("hgs", "hgs+cal", "km8-hgs", "rs8-hgs",
                                                                        "rs8-hgs+cal")}
        for brazo in ("hgs", "km8-hgs", "rs8-hgs"):
            esperados |= {f"olist/sp-100/0/{brazo}/3000", f"olist/sp-200/0/{brazo}/1500"}
            esperados |= {f"cvrplib/{nombre}/101/{brazo}/400" for nombre in ("X-n120-k6", "X-n351-k40")}
        esperados |= {"olist/rio-100/0/rs8-hgs/3000", "olist/rio-200/0/rs8-hgs/1500"}
        self.assertEqual(len(esperados), 24)
        inercia = {f"olist/sp-500/27/{b}/1100" for b in ("hgs", "rs8-hgs", "km8-hgs", "km8-hgs+cal")}
        inercia |= {"olist/rio-500/47/hgs/1100", "olist/rio-500/47/rs8-hgs/1100", "olist/rio-500/25/hgs/1100",
                    "olist/sp-200/0/hgs/4000", "olist/sp-100/0/hgs/8000", "olist/sp-100/0/rs8-hgs/8000",
                    "cvrplib/X-n351-k40/101/hgs/3000", "cvrplib/X-n351-k40/101/rs8-hgs/3000"}
        self.assertEqual(len(inercia), 12)
        claves = [self.h.clave(caso) for caso in self.h.CASOS]
        self.assertEqual(len(claves), 36)
        self.assertEqual(len(set(claves)), 36)
        self.assertEqual({self.h.clave(c) for c in self.h.CASOS if c["origen"] == "validacion"}, esperados)
        self.assertEqual({self.h.clave(c) for c in self.h.CASOS if c["origen"] == "inercia"}, inercia)
        for caso in self.h.CASOS:
            with self.subTest(caso=self.h.clave(caso)):
                if caso["banco"] == "olist":
                    self.assertEqual(caso["semilla"], 100000 + caso["id"])
                    self.assertEqual(caso["instancia"], f"olist-{caso['estrato']}-validation-{caso['id']:03d}")
                else:
                    self.assertEqual(caso["semilla"], caso["replica"])
                    self.assertIn(caso["replica"], (101, 102))

    def test_solo_admite_validacion_y_las_dos_instancias_de_cvrplib(self):
        modulos = self.h.cargar_modulos(Path(piloto.__file__).parent)
        instancia, datos = self.h.cargar({"banco": "cvrplib", "instancia": "X-n120-k6", "replica": 101,
                                          "semilla": 101}, modulos)
        self.assertEqual(instancia.name, "X-n120-k6")
        self.assertEqual(sorted(datos), ["X-n120-k6.sol", "X-n120-k6.vrp"])
        prohibidos = [
            ({"banco": "cvrplib", "instancia": "X-n120-k6", "replica": 201, "semilla": 201}, "réplica"),
            ({"banco": "cvrplib", "instancia": "X-n181-k23", "replica": 101, "semilla": 101}, "instancia"),
            ({"banco": "olist", "estrato": "sp-300", "id": 0, "semilla": 100000}, "estrato"),
            ({"banco": "olist", "estrato": "sp-100", "id": 0, "semilla": 7}, "semilla"),
            ({"banco": "olist", "estrato": "sp-100", "id": 0, "semilla": 100000, "particion": "otra"}, "clave"),
            ({"banco": "uchoa", "instancia": "X-n120-k6", "replica": 101, "semilla": 101}, "banco"),
        ]
        for caso, motivo in prohibidos:
            with self.subTest(caso=caso), self.assertRaisesRegex(ValueError, motivo):
                self.h.cargar(caso, modulos)

    def test_comprimir_y_expandir_la_secuencia_de_penalizaciones(self):
        secuencia = [20, 20, 20, 26, 26, 33, 26, 26]
        self.assertEqual(self.h.comprimir(secuencia), [[0, 20], [3, 26], [5, 33], [6, 26]])
        self.assertEqual(self.h.expandir(self.h.comprimir(secuencia), len(secuencia)), secuencia)
        self.assertEqual(self.h.comprimir([]), [])
        self.assertEqual(self.h.actualizaciones([0, 1, 3, 99, 1, 2, 98, 0]), [4, 7])

    def test_comparar_detecta_cada_diferencia(self):
        base = {"clave": "cvrplib/X-n120-k6/101/hgs/400", "origen": "validacion", "banco": "cvrplib",
                "instancia": "X-n120-k6", "estrato": None, "id": None, "replica": 101, "semilla": 101, "brazo": "hgs",
                "iteraciones_plan": 400, "datos": {"X-n120-k6.vrp": "a"}, "estado": "terminada", "iteraciones": 400,
                "factible": True, "costo": 10, "costos_traza": [12, 10], "rutas_sha256": "r",
                "poblacion_inicial_sha256": "p", "penalizacion_max": 26, "llamadas_parada": 401,
                "penalizaciones": [[0, 20], [98, 26]], "actualizaciones_penalizacion": [98, 197],
                "guardias": [[50, False]], "desborde_detectado": False, "iteracion_desborde": None}
        otro = dict(base, clave="cvrplib/X-n120-k6/101/km8-hgs/400", brazo="km8-hgs")
        self.assertEqual(self.h.comparar([base, otro], [copy.deepcopy(otro), copy.deepcopy(base)]), [])
        for campo in self.h.CAMPOS_COMPARADOS:
            with self.subTest(campo=campo):
                cambiado = copy.deepcopy(base)
                cambiado[campo] = "otro valor"
                diferencias = self.h.comparar([base], [cambiado])
                self.assertEqual(len(diferencias), 1)
                self.assertIn(base["clave"], diferencias[0])
                self.assertIn(campo, diferencias[0])
        faltan = self.h.comparar([base, otro], [base])
        self.assertEqual(len(faltan), 1)
        self.assertIn(otro["clave"], faltan[0])
        sobran = self.h.comparar([base], [base, otro])
        self.assertEqual(len(sobran), 1)
        self.assertIn(otro["clave"], sobran[0])
        with self.assertRaises(ValueError):
            self.h.comparar([base, base], [base])

    def test_el_espia_es_de_solo_lectura_y_ve_guardias_y_actualizaciones(self):
        inst = instancia_aleatoria(n=30, semilla=3, capacidad=40, holgura=1.2)
        for metodo in ("hgs", "km8-hgs", "rs8-hgs"):
            with self.subTest(metodo=metodo):
                with threadpool_limits(limits=1):
                    libre = piloto.run_case(inst, metodo, 7, opciones(iterations=120), CONFIG)
                with threadpool_limits(limits=1), self.h.espiar(piloto) as capturado:
                    espiada = piloto.run_case(inst, metodo, 7, opciones(iterations=120), CONFIG)
                for clave in ("iteraciones", "costo", "rutas", "factible"):
                    self.assertEqual(espiada[clave], libre[clave])
                for clave in ("penalizacion_max", "desborde_detectado", "iteracion_desborde"):
                    self.assertEqual(espiada["detalle"][clave], libre["detalle"][clave])
                self.assertEqual([e["costo"] for e in espiada["detalle"]["mejor_factible"]],
                                 [e["costo"] for e in libre["detalle"]["mejor_factible"]])
                self.assertEqual(len(capturado["inicial"]), CONFIG["population"]["min_pop_size"])
                self.assertEqual(len(capturado["penalizaciones"]), 121)  # una llamada por iteración más la final
                self.assertEqual(max(capturado["penalizaciones"]), espiada["detalle"]["penalizacion_max"])
                self.assertEqual([k for k, _ in capturado["guardias"]], [50, 100])
                self.assertGreaterEqual(len(self.h.actualizaciones(capturado["longitudes"])), 1)

    def test_referencia_versionada_intacta(self):
        self.assertEqual(sha256(self.h.REFERENCIA.read_bytes()).hexdigest(), SHA256_INERCIA_F28E895)
        registros = self.h.leer_jsonl(self.h.REFERENCIA)
        self.assertEqual([r["clave"] for r in registros], [self.h.clave(c) for c in self.h.CASOS])
        for registro in registros:
            with self.subTest(caso=registro["clave"]):
                self.assertFalse(registro["desborde_detectado"])
                self.assertEqual(registro["iteraciones"], registro["iteraciones_plan"])
                self.assertEqual(registro["llamadas_parada"], registro["iteraciones_plan"] + 1)

    def test_x_n120_k6_igual_a_la_referencia_de_f28e895(self):
        referencia = {r["clave"]: r for r in self.h.leer_jsonl(self.h.REFERENCIA)}
        modulos = self.h.cargar_modulos(Path(piloto.__file__).parent)
        casos = [c for c in self.h.CASOS if c["banco"] == "cvrplib" and c["instancia"] == "X-n120-k6"]
        self.assertEqual(len(casos), 3)
        obtenidos = [self.h.correr_caso(caso, modulos)[0] for caso in casos]
        self.assertEqual(self.h.comparar([referencia[self.h.clave(c)] for c in casos], obtenidos), [])

    def principal(self, *argv):
        """Corre inercia_32b.main sin tocar el entorno ni la salida de este proceso."""
        with patch.dict(os.environ), patch("sys.stdout", new_callable=io.StringIO) as salida:
            codigo = self.h.main(list(argv))
        return codigo, salida.getvalue()

    def test_comparar_archivos_devuelve_0_si_son_iguales_y_1_si_difieren(self):
        registros = self.h.leer_jsonl(self.h.REFERENCIA)[:2]
        with TemporaryDirectory() as tmp:
            ref, igual, distinto = (str(Path(tmp) / nombre) for nombre in ("r.jsonl", "i.jsonl", "d.jsonl"))
            self.h.escribir_jsonl(ref, registros)
            self.h.escribir_jsonl(igual, registros)
            self.h.escribir_jsonl(distinto, [dict(registros[0], costo=-1), registros[1]])
            codigo, texto = self.principal("comparar", "--referencia", ref, "--obtenidos", igual)
            self.assertEqual(codigo, 0)
            self.assertIn("2 de 2 casos idénticos", texto)
            codigo, texto = self.principal("comparar", "--referencia", ref, "--obtenidos", distinto)
            self.assertEqual(codigo, 1)
            self.assertIn(f"{registros[0]['clave']}: costo difiere", texto)
            self.assertIn("1 de 2 casos idénticos", texto)

    def test_salida_existente_o_casos_inexistentes_devuelven_2_sin_correr(self):
        with TemporaryDirectory() as tmp, patch.object(self.h, "ejecutar") as ejecutar:
            existente = Path(tmp) / "x.jsonl"
            existente.write_text("previo\n", encoding="utf-8")
            self.assertEqual(self.principal("capturar", "--salida", str(existente))[0], 2)
            self.assertEqual(self.principal("huellas", "--salida", str(existente))[0], 2)
            self.assertEqual(self.principal("comparar", "--salida", str(existente))[0], 2)
            nueva = str(Path(tmp) / "y.jsonl")
            self.assertEqual(self.principal("capturar", "--salida", nueva, "--casos", "nada/*")[0], 2)
            self.assertEqual(self.principal("comparar", "--casos", "nada/*")[0], 2)
            self.assertEqual(existente.read_text(encoding="utf-8"), "previo\n")
            self.assertFalse(Path(nueva).exists())
        ejecutar.assert_not_called()

    def test_una_corrida_que_falla_no_detiene_las_demas_y_cuenta_como_diferencia(self):
        clave_fallida = "cvrplib/X-n120-k6/101/hgs/400"
        real = self.h.correr_caso

        def fallar(caso, *args, **kwargs):
            if self.h.clave(caso) == clave_fallida:
                raise RuntimeError("falla simulada")
            return real(caso, *args, **kwargs)

        with patch.object(self.h, "correr_caso", side_effect=fallar):
            codigo, texto = self.principal("comparar", "--casos", "cvrplib/X-n120-k6/*", "--codigo",
                                           str(Path(piloto.__file__).parent))
        self.assertEqual(codigo, 1)
        self.assertIn(f"{clave_fallida}: la corrida falló (RuntimeError: falla simulada)", texto)
        self.assertIn("2 de 3 casos idénticos", texto)
        with TemporaryDirectory() as tmp, patch.object(self.h, "correr_caso", side_effect=fallar):
            salida = Path(tmp) / "c.jsonl"
            codigo, texto = self.principal("capturar", "--casos", clave_fallida, "--salida", str(salida),
                                           "--codigo", str(Path(piloto.__file__).parent))
            self.assertEqual(codigo, 2)
            self.assertIn("falla simulada", texto)
            self.assertFalse(salida.exists())
            self.assertFalse(salida.with_suffix(".meta.json").exists())


class NombresGeneralizados(unittest.TestCase):
    """C0: todas las combinaciones {km,db,rc}{1,8}, {nn,cw}1, rs8 (revisión 3.4), +cal y {km,db,rc}1-acs."""

    @staticmethod
    def esperados():
        prefijos = {"km": "kmeans", "db": "dbscan", "rc": "aleatorios", "nn": "vecino", "cw": "ahorros",
                    "rs": "soluciones_aleatorias"}
        tabla = {}
        for cal, pen in (("", "fija"), ("+cal", "calibrada")):
            tabla["hgs" + cal] = ("hgs", None, 0, pen)
            for pre, dosis in [(p, d) for p in ("km", "db", "rc") for d in (1, 8)] + [("nn", 1), ("cw", 1), ("rs", 8)]:
                tabla[f"{pre}{dosis}-hgs{cal}"] = ("hgs", prefijos[pre], dosis, pen)
        tabla["acs"] = ("acs", None, 0, "fija")
        for pre in ("km", "db", "rc"):
            tabla[f"{pre}1-acs"] = ("acs", prefijos[pre], 1, "fija")
        tabla["clarke-wright"] = ("clarke-wright", None, 0, "fija")
        tabla["clarke-wright-dirigido"] = ("clarke-wright-dirigido", None, 0, "fija")
        return tabla

    def test_metodos_v3_es_exactamente_el_conjunto_generalizado(self):
        esperados = self.esperados()
        self.assertEqual(set(piloto.METODOS_V3), set(esperados))
        self.assertEqual(len(piloto.METODOS_V3), len(set(piloto.METODOS_V3)))

    def test_parsear_todas_las_combinaciones(self):
        for nombre, esperado in self.esperados().items():
            with self.subTest(nombre=nombre):
                self.assertEqual(piloto.parsear_metodo(nombre), esperado)

    def test_rechaza_combinaciones_no_definidas(self):
        for nombre in ("nn8-hgs", "cw8-hgs", "km8-acs", "km1-acs+cal", "acs+cal", "xx1-hgs", "km2-hgs",
                       "rs1-hgs", "rs8-acs", "rs1-acs", "rs1-hgs+cal"):
            with self.subTest(nombre=nombre):
                with self.assertRaises(ValueError):
                    piloto.parsear_metodo(nombre)

    def test_hgs_calibrado_sembrado_corre(self):
        inst = instancia_aleatoria(n=10, semilla=4, capacidad=12, holgura=1.3)
        for nombre in ("db8-hgs+cal", "cw1-hgs+cal"):
            with self.subTest(nombre=nombre):
                fila = piloto.run_case(inst, nombre, 7, opciones(), CONFIG)
                self.assertTrue(fila["detalle"]["semilla_inyectada"])
                self.assertEqual(fila["detalle"]["modo_penalizacion"], "calibrada")


class FlujosIndependientes(unittest.TestCase):
    """B1 y A3: SeedSequence([semilla, j]) por réplica e índice de semilla."""

    def test_k_means_usa_la_derivacion_documentada_y_n_init_1_en_dosis_8(self):
        inst = instancia_aleatoria()
        capturado = []
        real = semillas.KMeans

        def espia(**kw):
            capturado.append(kw)
            return real(**kw)

        with patch.object(semillas, "KMeans", side_effect=espia):
            semillas.centros(inst, "kmeans", 201, j=3)
            semillas.centros(inst, "kmeans", 201)
        esperado = int(np.random.SeedSequence([201, 3]).generate_state(1, dtype=np.uint32)[0])
        self.assertEqual((capturado[0]["n_init"], capturado[0]["random_state"]), (1, esperado))
        self.assertEqual(capturado[1]["n_init"], 10)

    def test_replicas_vecinas_no_comparten_flujos(self):
        # Con semilla + j, (201, j=1) y (202, j=0) usaban el mismo estado.
        inst = instancia_aleatoria()
        estados = []
        real = semillas.KMeans

        def espia(**kw):
            estados.append(kw["random_state"])
            return real(**kw)

        with patch.object(semillas, "KMeans", side_effect=espia):
            for s in (201, 202):
                for j in range(8):
                    semillas.centros(inst, "kmeans", s, j=j)
        self.assertEqual(len(set(estados)), 16)
        a = semillas.centros(inst, "aleatorios", 201, j=1)
        b = semillas.centros(inst, "aleatorios", 202, j=0)
        self.assertFalse(np.array_equal(a, b))

    def test_el_indice_j_cambia_los_centros_aleatorios(self):
        inst = instancia_aleatoria()
        todos = [semillas.centros(inst, "aleatorios", 5, j=j).tobytes() for j in range(8)]
        self.assertEqual(len(set(todos)), 8)

    def test_multiplicadores_de_dbscan(self):
        inst = instancia_aleatoria(n=60, semilla=2, capacidad=40)
        _, base = semillas.centros_detalle(inst, "dbscan", 5)
        self.assertEqual(set(base), {"eps", "n_grupos", "n_ruido"})
        eps = []
        for j in range(8):
            _, diag = semillas.centros_detalle(inst, "dbscan", 5, j=j)
            eps.append(diag["eps"])
        for j in range(8):
            self.assertAlmostEqual(eps[j] / base["eps"], 0.7 + 0.1 * j, places=9)
        _, doble = semillas.centros_detalle(inst, "dbscan", 5, j=None, eps_factor=2.0)
        self.assertAlmostEqual(doble["eps"], 2 * base["eps"], places=9)
        salidas = {semillas.centros(inst, "dbscan", 5, j=j).tobytes() for j in range(8)}
        self.assertGreater(len(salidas), 1)


class AhorrosClasicosYDirigidos(unittest.TestCase):
    """M4: clásico (cualquier orientación) con matriz simétrica, dirigido con asimétrica."""

    def instancia(self, asimetrica):
        d = np.full((5, 5), 50, dtype=np.int64)
        d[0, :] = d[:, 0] = 20
        for a, b, v in ((1, 2, 2), (3, 4, 2), (1, 3, 3)):
            d[a, b] = d[b, a] = v
        np.fill_diagonal(d, 0)
        if asimetrica:
            d[4, 3] = 3
        return piloto.Instance("ahorros", np.zeros((5, 2)), np.array([0, 1, 1, 1, 1]), 4, 4, d, 1)

    def test_simetrica_fusiona_cabeza_con_cabeza(self):
        inst = self.instancia(False)
        rutas = semillas.semilla_ahorros(inst, ajustar_flota=False)
        self.assertEqual(len(rutas), 1)
        self.assertIn(rutas[0], ([2, 1, 3, 4], [4, 3, 1, 2]))
        self.assertEqual(inst.check(rutas)[0], 47)

    def test_asimetrica_no_invierte(self):
        inst = self.instancia(True)
        rutas = semillas.semilla_ahorros(inst, ajustar_flota=False)
        self.assertEqual(sorted(rutas), [[1, 2], [3, 4]])

    def test_simetrica_cubre_respeta_capacidad_y_es_determinista(self):
        inst = instancia_aleatoria(n=30, semilla=8, capacidad=25, holgura=1.0)
        rutas = semillas.semilla_ahorros(inst, ajustar_flota=False)
        self.assertEqual(sorted(c for r in rutas for c in r), list(range(1, 31)))
        self.assertTrue(all(sum(int(inst.amounts[c]) for c in r) <= 25 for r in rutas))
        self.assertEqual(rutas, semillas.semilla_ahorros(inst, ajustar_flota=False))
        ajustadas = semillas.semilla_ahorros(inst)
        self.assertLessEqual(len(ajustadas), inst.fleet)


class Reparacion(unittest.TestCase):
    """A1: reparación con búsqueda local y evaluador reforzado."""

    def setUp(self):
        hilos = threadpool_limits(limits=1)
        hilos.__enter__()
        self.addCleanup(hilos.__exit__, None, None, None)
        self.inst = instancia_aleatoria(n=10, semilla=4, capacidad=12, holgura=1.3)

    @staticmethod
    def todo_junto(inst, centros_):
        return (np.zeros(len(inst.coords) - 1, dtype=np.int64),
                {"camino": "desborde", "exceso_carga": 99})

    def reparador(self):
        data = piloto._problem_data(self.inst)
        rng = piloto.RandomNumberGenerator(seed=3)
        busqueda = piloto._busqueda_local(data, rng, CONFIG)
        evaluador = piloto.CostEvaluator(20 * 12, 0)
        return piloto._reparador(data, busqueda, lambda: evaluador, lambda: 20 * 12)

    def test_repara_una_semilla_con_desborde(self):
        reparar = self.reparador()
        with patch.object(semillas, "asignar", side_effect=self.todo_junto):
            sin = semillas.construir_semillas(self.inst, "kmeans", 3, 1)[0]
            con = semillas.construir_semillas(self.inst, "kmeans", 3, 1, reparar=reparar)[0]
        self.assertFalse(sin["factible"])
        self.assertFalse(sin["reparada"])
        self.assertEqual(con["camino"], "desborde")
        self.assertFalse(con["factible_antes_reparacion"])
        self.assertGreater(con["exceso_carga_antes"], 0)
        self.assertTrue(con["reparada"])
        self.assertTrue(con["factible"])
        self.assertEqual(con["exceso_carga_despues"], 0)
        self.assertFalse(self.inst.check(con["rutas"])[2])

    def test_no_repara_lo_que_ya_es_factible(self):
        llamadas = []
        registro = semillas.construir_semillas(
            self.inst, "ahorros", 3, 1, reparar=lambda r, ronda: llamadas.append(r) or r)[0]
        self.assertTrue(registro["factible_antes_reparacion"])
        self.assertFalse(registro["reparada"])
        self.assertEqual(registro["rondas_reparacion"], 0)
        self.assertEqual(registro["exceso_carga_por_ronda"], [])
        self.assertEqual(llamadas, [])

    def test_dosis_8_mejora_con_evaluador_normal_y_repara_si_sigue_infactible(self):
        orden = []

        def mejorar(rutas):
            orden.append("mejorar")
            return rutas

        def reparar(rutas, ronda):
            orden.append("reparar")
            return rutas

        with patch.object(semillas, "asignar", side_effect=self.todo_junto):
            registros = semillas.construir_semillas(self.inst, "kmeans", 3, 8, mejorar=mejorar,
                                                    reparar=reparar)
        self.assertEqual(orden, ["mejorar", "reparar", "reparar", "reparar"] * 8)  # 3 rondas, sigue infactible
        self.assertTrue(all(r["mejorada"] and r["reparada"] for r in registros))

    def test_hgs_repara_con_el_evaluador_reforzado_de_la_corrida(self):
        reforzados = []
        real = piloto.PenaltyManager.get_booster_cost_evaluator

        def espia(self_):
            evaluador = real(self_)
            reforzados.append(evaluador)
            return evaluador

        with patch.object(semillas, "asignar", side_effect=self.todo_junto), \
                patch.object(piloto.PenaltyManager, "get_booster_cost_evaluator", espia):
            _, _, _, detalle, _ = piloto.solve_hgs(self.inst, "km1-hgs", 7, opciones(), CONFIG,
                                                   perf_counter(), math.inf)
        self.assertTrue(reforzados)
        self.assertTrue(detalle["semillas"][0]["reparada"])
        self.assertTrue(detalle["semillas"][0]["factible"])
        self.assertTrue(detalle["hay_semilla_factible"])

    def test_hgs_inyecta_la_semilla_infactible_marcada(self):
        imposible = instancia_euclidea([(0, 0), (1, 0), (2, 0), (3, 0), (4, 0)], [0, 1, 1, 1, 1], 1, 2)
        _, _, _, detalle, _ = piloto.solve_hgs(imposible, "km1-hgs", 7, opciones(), CONFIG,
                                               perf_counter(), math.inf)
        self.assertTrue(detalle["semilla_inyectada"])
        self.assertEqual(detalle["n_semillas_inyectadas"], 1)
        self.assertFalse(detalle["semillas"][0]["factible"])
        self.assertFalse(detalle["hay_semilla_factible"])
        self.assertEqual(detalle["n_semillas_factibles"], 0)
        self.assertIsNone(detalle["costo_mejor_semilla_factible"])


class ReparacionEscalonada(unittest.TestCase):
    """Protocolo 3.3: hasta 3 rondas (x1, x4, x16 sobre el evaluador reforzado) y tope anti desborde."""

    def setUp(self):
        hilos = threadpool_limits(limits=1)
        hilos.__enter__()
        self.addCleanup(hilos.__exit__, None, None, None)
        self.inst = instancia_aleatoria(n=10, semilla=4, capacidad=12, holgura=1.3)
        self.factibles = semillas.semilla_ahorros(self.inst)
        self.assertFalse(self.inst.check(self.factibles)[2])

    def construir(self, reparar):
        with patch.object(semillas, "asignar", side_effect=Reparacion.todo_junto):
            return semillas.construir_semillas(self.inst, "kmeans", 3, 1, reparar=reparar)[0]

    def test_escala_y_se_detiene_al_quedar_factible(self):
        for arregla_en in (1, 2, 3):
            with self.subTest(ronda=arregla_en):
                rondas = []

                def reparar(rutas, ronda):
                    rondas.append(ronda)
                    return self.factibles if ronda == arregla_en else rutas

                registro = self.construir(reparar)
                self.assertEqual(rondas, list(range(1, arregla_en + 1)))
                self.assertEqual(registro["rondas_reparacion"], arregla_en)
                self.assertTrue(registro["factible"] and registro["reparada"])
                self.assertEqual(len(registro["exceso_carga_por_ronda"]), arregla_en)
                self.assertGreater(registro["exceso_carga_por_ronda"][0] if arregla_en > 1 else 1, 0)
                self.assertEqual(registro["exceso_carga_por_ronda"][-1], 0)

    def test_nunca_pasa_de_3_rondas_y_conserva_la_infactible(self):
        rondas = []
        registro = self.construir(lambda rutas, ronda: rondas.append(ronda) or rutas)
        self.assertEqual(rondas, [1, 2, 3])
        self.assertEqual(registro["rondas_reparacion"], 3)
        self.assertFalse(registro["factible"])
        self.assertEqual(len(registro["exceso_carga_por_ronda"]), 3)
        self.assertTrue(all(e > 0 for e in registro["exceso_carga_por_ronda"]))

    def test_semilla_factible_usa_0_rondas(self):
        llamadas = []
        registro = semillas.construir_semillas(
            self.inst, "ahorros", 3, 1, reparar=lambda r, ronda: llamadas.append(ronda) or r)[0]
        self.assertTrue(registro["factible"])
        self.assertEqual(registro["rondas_reparacion"], 0)
        self.assertEqual(registro["exceso_carga_por_ronda"], [])
        self.assertEqual(llamadas, [])

    def reparador_con_busqueda_falsa(self, base, arregla_en):
        """Reparador real con una búsqueda falsa que arregla en la ronda `arregla_en`."""
        data = piloto._problem_data(self.inst)
        evaluadores = []

        def busqueda(solucion, evaluador):
            evaluadores.append(evaluador)
            if len(evaluadores) == arregla_en:
                return piloto.Solution(data, self.factibles)
            return solucion

        base_ev = piloto.CostEvaluator(base, 0)
        return piloto._reparador(data, busqueda, lambda: base_ev, lambda: base), evaluadores, base_ev

    def test_penalizacion_x1_x4_x16_con_el_evaluador_reforzado_en_la_primera(self):
        reparar, evaluadores, base_ev = self.reparador_con_busqueda_falsa(240, 3)
        with patch.object(piloto, "CostEvaluator", wraps=piloto.CostEvaluator) as creados:
            registro = self.construir(reparar)
        self.assertEqual(registro["rondas_reparacion"], 3)
        self.assertIs(evaluadores[0], base_ev)  # ronda 1: el evaluador reforzado de la corrida
        self.assertEqual([tuple(c.args) for c in creados.call_args_list], [(240 * 4, 0), (240 * 16, 0)])

    def test_tope_descuenta_la_distancia(self):
        # Revisión 3.5: sustituye a test_tope_de_penalizacion_contra_desborde_de_32_bits (la 3.3 omitía la distancia).
        self.assertEqual(piloto._penalizacion_acotada(10 ** 9, 3, 7), (2 ** 31 - 8) // 3)
        for exceso in (1, 7, 1_700_000):
            for distancia in (0, 7, 10 ** 6, 2 ** 30):
                with self.subTest(exceso=exceso, distancia=distancia):
                    penalizacion = piloto._penalizacion_acotada(10 ** 9, exceso, distancia)
                    self.assertGreaterEqual(penalizacion, 1)
                    self.assertLessEqual(distancia + penalizacion * exceso, TOPE)
                    if penalizacion < 10 ** 9:  # recortada: es el mayor valor que cabe
                        self.assertGreater(distancia + (penalizacion + 1) * exceso, TOPE)
        self.assertEqual(piloto._penalizacion_acotada(240, 0, 10 ** 6), 240)
        self.assertEqual(piloto._penalizacion_acotada(240, 1000, 10 ** 6), 240)
        self.assertEqual(piloto._penalizacion_acotada(1, 10 ** 12, 0), 1)
        self.assertIs(type(piloto._penalizacion_acotada(np.int64(240), 0, 5)), int)
        with self.assertRaises(TypeError):
            piloto._penalizacion_acotada(240, 3)  # la distancia es obligatoria: ningún llamador puede omitirla

    def test_cada_ronda_respeta_el_tope_con_exceso_y_distancia_vigentes(self):
        # Sustituye a test_cada_ronda_respeta_el_tope_con_el_exceso_vigente: ahora D + P·E <= 2**31 - 1.
        reparar, evaluadores, _ = self.reparador_con_busqueda_falsa(10 ** 9, 3)
        with patch.object(piloto, "CostEvaluator", wraps=piloto.CostEvaluator) as creados:
            registro = self.construir(reparar)
        exceso, distancia = registro["exceso_carga_antes"], registro["costo_pre_mejora"]
        self.assertGreater(exceso, 0)
        self.assertEqual(registro["rondas_reparacion"], 3)
        penalizaciones = [c.args[0] for c in creados.call_args_list]
        self.assertEqual(len(penalizaciones), 3)  # la ronda 1 también se acota (10**9 x exceso > 2**31)
        for penalizacion in penalizaciones:
            self.assertLessEqual(distancia + penalizacion * exceso, TOPE)
        self.assertEqual(penalizaciones, [(TOPE - distancia) // exceso] * 3)

    def test_registra_cada_ronda_en_orden(self):
        data = piloto._problem_data(self.inst)
        booster = CONFIG["penalty"]["repair_booster"]
        registro32 = piloto._Registro32b(perf_counter(), piloto._constantes_32b(self.inst, booster), 20, booster)
        todo = [list(range(1, len(self.inst.coords)))]  # una sola ruta: infactible
        base = [todo, self.factibles, todo, todo, self.factibles, todo, self.factibles, self.factibles]
        arreglar_en = {2, 3, 6, 7}  # llamadas (desde 1) en que la búsqueda falsa devuelve una solución factible
        llamadas, fases = [], []

        def busqueda(solucion, evaluador):
            llamadas.append(evaluador)
            fases.append(registro32.fase)
            return piloto.Solution(data, self.factibles) if len(llamadas) in arreglar_en else solucion

        reparar = piloto._reparador(data, busqueda, lambda: piloto.CostEvaluator(240, 0), lambda: 240, registro32)
        construidas = semillas.construir_semillas(self.inst, semillas.METODO_ALEATORIAS, 3, 8, reparar=reparar,
                                                  rutas_base=base)
        # Con semillas sin rondas en medio: las entradas siguen el orden de llamada y se alinean con rondas_reparacion.
        self.assertEqual([s["rondas_reparacion"] for s in construidas], [2, 0, 1, 3, 0, 1, 0, 0])
        rondas = registro32.datos["reparacion_rondas"]
        self.assertEqual(len(rondas), len(llamadas))
        self.assertEqual(fases, [f"reparacion_r{r['ronda']}" for r in rondas])
        self.assertEqual(registro32.fase, "construccion")  # cada ronda restaura la fase anterior
        inicio = 0
        for semilla in construidas:
            propias = rondas[inicio:inicio + semilla["rondas_reparacion"]]
            inicio += semilla["rondas_reparacion"]
            self.assertEqual([r["ronda"] for r in propias], list(range(1, semilla["rondas_reparacion"] + 1)))
            excesos = [semilla["exceso_carga_antes"], *semilla["exceso_carga_por_ronda"]][:len(propias)]
            self.assertEqual([r["exceso"] for r in propias], excesos)
            for r in propias:
                self.assertEqual(sorted(r), ["aplicada", "distancia", "exceso", "pedida", "q", "recorte", "ronda"])
                self.assertEqual(r["pedida"], 240 * piloto.MULTIPLICADORES_REPARACION[r["ronda"] - 1])
                self.assertEqual(r["aplicada"], piloto._penalizacion_acotada(r["pedida"], r["exceso"], r["distancia"]))
                self.assertEqual(r["recorte"], r["aplicada"] != r["pedida"])
                self.assertEqual(r["q"], (r["distancia"] + r["aplicada"] * r["exceso"]) / TOPE)
        self.assertEqual(inicio, len(rondas))
        self.assertEqual(json.loads(json.dumps(rondas)), rondas)

    def test_hgs_real_registra_rondas(self):
        with patch.object(semillas, "asignar", side_effect=Reparacion.todo_junto):
            _, _, _, d, _ = piloto.solve_hgs(self.inst, "km1-hgs", 7, opciones(), CONFIG,
                                             perf_counter(), math.inf)
        s = d["semillas"][0]
        self.assertGreaterEqual(s["rondas_reparacion"], 1)
        self.assertLessEqual(s["rondas_reparacion"], 3)
        self.assertEqual(len(s["exceso_carga_por_ronda"]), s["rondas_reparacion"])


class CamposDeFidelidad(unittest.TestCase):
    def setUp(self):
        hilos = threadpool_limits(limits=1)
        hilos.__enter__()
        self.addCleanup(hilos.__exit__, None, None, None)
        self.inst = instancia_aleatoria(n=10, semilla=4, capacidad=12, holgura=1.3)

    def test_campos_por_semilla_y_por_corrida(self):
        for metodo, dosis in (("km8-hgs", 8), ("db1-hgs", 1), ("rc1-hgs", 1), ("nn1-hgs", 1)):
            with self.subTest(metodo=metodo):
                _, _, _, d, _ = piloto.solve_hgs(self.inst, metodo, 7, opciones(), CONFIG,
                                                 perf_counter(), math.inf)
                self.assertEqual(len(d["semillas"]), dosis)
                for s in d["semillas"]:
                    for clave in ("factible_antes_reparacion", "factible", "exceso_carga_antes",
                                  "exceso_carga_despues", "reparada", "camino"):
                        self.assertIn(clave, s)
                    if metodo.startswith("db"):
                        for clave in ("eps", "n_grupos", "n_ruido"):
                            self.assertIn(clave, s)
                n_fact = sum(s["factible"] for s in d["semillas"])
                self.assertEqual(d["n_semillas_factibles"], n_fact)
                self.assertEqual(d["hay_semilla_factible"], n_fact > 0)
                if n_fact:
                    mejor = min(s["costo_int"] for s in d["semillas"] if s["factible"])
                    self.assertEqual(d["costo_mejor_semilla_factible"], mejor)
                    self.assertIsNotNone(d["brecha_mejor_semilla_eval_pct"])

    def test_sin_referencia_no_hay_brecha_de_semilla(self):
        self.inst.reference = None
        _, _, _, d, _ = piloto.solve_hgs(self.inst, "nn1-hgs", 7, opciones(), CONFIG,
                                         perf_counter(), math.inf)
        self.assertIsNone(d["brecha_mejor_semilla_eval_pct"])

    def test_semillas_deterministas_entre_dos_corridas(self):
        def semillas_de():
            _, _, _, d, _ = piloto.solve_hgs(self.inst, "km8-hgs", 7, opciones(), CONFIG,
                                             perf_counter(), math.inf)
            return [{k: v for k, v in s.items() if k != "segundos"} for s in d["semillas"]]
        self.assertEqual(semillas_de(), semillas_de())

    def test_registro_valida_con_raise_y_no_con_assert(self):
        import ast
        arbol = ast.parse(Path(semillas.__file__).read_text(encoding="utf-8"))
        self.assertFalse([n for n in ast.walk(arbol) if isinstance(n, ast.Assert)])
        with self.assertRaises(ValueError):
            semillas._registro(self.inst, "x", None, [[1, 2]], "x", 0.0, False, None, None)
        rutas_de_mas = [[c] for c in range(1, 11)]  # más rutas que la flota
        self.assertGreater(len(rutas_de_mas), self.inst.fleet)
        with self.assertRaises(ValueError):
            semillas._registro(self.inst, "x", None, rutas_de_mas, "x", 0.0, False, None, None)

    def test_hashes_de_codigo_incluyen_semillas_y_olist(self):
        h = piloto.hashes_codigo()
        self.assertEqual(h["sha256_semillas"], sha256(Path(semillas.__file__).read_bytes()).hexdigest())
        self.assertEqual(h["sha256_olist_datos"], sha256(Path(olist_datos.__file__).read_bytes()).hexdigest())
        self.assertEqual(h["sha256_ejecutor"], sha256(Path(piloto.__file__).read_bytes()).hexdigest())


class PresupuestoFinito(unittest.TestCase):
    """C1/M1/M2: la preparación no depende de T; las lecturas de puntos de control son coherentes."""

    def setUp(self):
        hilos = threadpool_limits(limits=1)
        hilos.__enter__()
        self.addCleanup(hilos.__exit__, None, None, None)
        self.inst = instancia_aleatoria(n=40, semilla=6, capacidad=30, holgura=1.1)

    def correr(self, metodo, segundos):
        return piloto.run_case(self.inst, metodo, 7, opciones(iterations=None, seconds=segundos), CONFIG)

    def test_semillas_identicas_con_presupuestos_distintos(self):
        def clave(s):
            return (s["camino"], s["costo_int"], s["factible"], s["exceso_carga_antes"])

        for metodo in ("km1-hgs", "db8-hgs", "rc1-hgs", "cw1-hgs"):
            with self.subTest(metodo=metodo):
                cortas = self.correr(metodo, 0.4)["detalle"]["semillas"]
                largas = self.correr(metodo, 1.2)["detalle"]["semillas"]
                self.assertEqual([clave(s) for s in cortas], [clave(s) for s in largas])

    def test_ningun_evento_de_traza_precede_a_la_preparacion(self):
        for metodo in ("km1-hgs", "km8-hgs", "nn1-hgs"):
            with self.subTest(metodo=metodo):
                fila = self.correr(metodo, 0.6)
                d = fila["detalle"]
                preparacion = d["segundos_inicializacion"] + d["segundos_semillas"]
                self.assertAlmostEqual(d["segundos_preparacion"], preparacion, places=6)
                tiempos = [e["segundos"] for e in d["mejor_factible"]]
                self.assertTrue(tiempos)
                self.assertGreaterEqual(min(tiempos), preparacion - 1e-9)

    def test_punto_de_control_antes_de_la_preparacion_queda_vacio(self):
        d = self.correr("km8-hgs", 0.8)["detalle"]
        antes = [e for e in d["mejor_factible"] if e["segundos"] < d["segundos_preparacion"] - 1e-9]
        self.assertEqual(antes, [])

    def test_hgs_sin_milp(self):
        with patch.object(piloto, "milp", side_effect=AssertionError("HiGHS no debe usarse")):
            for metodo in ("km1-hgs", "km8-hgs", "db1-hgs", "rc8-hgs"):
                self.correr(metodo, 0.3)

    def test_rs8_no_depende_del_presupuesto_y_la_traza_empieza_tras_la_preparacion(self):
        def clave(s):
            return (s["camino"], s["costo_pre_mejora"], s["costo_int"], s["factible"], s["exceso_carga_antes"],
                    s["rondas_reparacion"])

        # RS8 no construye centros ni usa HiGHS: sus semillas son las aleatorias de la corrida, mejoradas.
        with patch.object(semillas, "centros_detalle", side_effect=AssertionError("RS8 no construye centros")), \
                patch.object(piloto, "milp", side_effect=AssertionError("HiGHS no debe usarse")):
            cortas, largas = self.correr("rs8-hgs", 0.4), self.correr("rs8-hgs", 1.2)
        self.assertEqual([clave(s) for s in cortas["detalle"]["semillas"]],
                         [clave(s) for s in largas["detalle"]["semillas"]])
        for fila in (cortas, largas):
            d = fila["detalle"]
            self.assertEqual(d["n_semillas_inyectadas"], 8)
            preparacion = d["segundos_inicializacion"] + d["segundos_semillas"]
            self.assertAlmostEqual(d["segundos_preparacion"], preparacion, places=6)
            tiempos = [e["segundos"] for e in d["mejor_factible"]]
            self.assertTrue(tiempos)
            self.assertGreaterEqual(min(tiempos), preparacion - 1e-9)


class TiemposDeSemillas(unittest.TestCase):
    """M2: segundos_inicializacion (común) y segundos_semillas (propios de la semilla)."""

    def setUp(self):
        hilos = threadpool_limits(limits=1)
        hilos.__enter__()
        self.addCleanup(hilos.__exit__, None, None, None)
        self.inst = instancia_aleatoria(n=10, semilla=4, capacidad=12, holgura=1.3)

    def correr(self, metodo, demora_vecinos=0.0, demora_semillas=0.0):
        real_vecinos, real_semillas = piloto.compute_neighbours, semillas.construir_semillas

        def lento_vecinos(*a, **k):
            time.sleep(demora_vecinos)
            return real_vecinos(*a, **k)

        def lento_semillas(*a, **k):
            time.sleep(demora_semillas)
            return real_semillas(*a, **k)

        with patch.object(piloto, "compute_neighbours", side_effect=lento_vecinos), \
                patch.object(semillas, "construir_semillas", side_effect=lento_semillas):
            return piloto.run_case(self.inst, metodo, 7, opciones(), CONFIG)["detalle"]

    def test_hgs_sin_semilla_registra_inicializacion_y_cero_semillas(self):
        d = self.correr("hgs", demora_vecinos=0.25)
        self.assertGreaterEqual(d["segundos_inicializacion"], 0.25)
        self.assertEqual(d["segundos_semillas"], 0.0)
        self.assertEqual(d["segundos_preparacion"], 0.0)

    def test_segundos_semillas_excluye_la_preparacion_comun(self):
        d = self.correr("km1-hgs", demora_vecinos=0.25)
        self.assertGreaterEqual(d["segundos_inicializacion"], 0.25)
        self.assertLess(d["segundos_semillas"], 0.25)
        self.assertGreaterEqual(d["segundos_preparacion"], 0.25)

    def test_segundos_semillas_incluye_construccion_y_reparacion(self):
        d = self.correr("km1-hgs", demora_semillas=0.25)
        self.assertGreaterEqual(d["segundos_semillas"], 0.25)
        self.assertLess(d["segundos_inicializacion"], 0.25)


class PenalizacionEfectiva(unittest.TestCase):
    """El valor calibrado llega realmente a PenaltyParams (no solo al detalle)."""

    def setUp(self):
        hilos = threadpool_limits(limits=1)
        hilos.__enter__()
        self.addCleanup(hilos.__exit__, None, None, None)
        self.inst = instancia_aleatoria(n=10, semilla=4, capacidad=12, holgura=1.3)

    def iniciales(self, metodo):
        with patch.object(piloto, "PenaltyParams", wraps=piloto.PenaltyParams) as espia:
            piloto.solve_hgs(self.inst, metodo, 7, opciones(), CONFIG, perf_counter(), math.inf)
        return [llamada.kwargs["init_capacity_penalty"] for llamada in espia.call_args_list]

    def test_los_brazos_cal_reciben_el_valor_calibrado(self):
        calibrada = piloto.penalizacion_calibrada(self.inst)
        fija = CONFIG["penalty"]["init_capacity_penalty"]
        self.assertNotEqual(calibrada, fija)
        for metodo in ("hgs+cal", "km1-hgs+cal", "km8-hgs+cal", "db8-hgs+cal", "cw1-hgs+cal"):
            with self.subTest(metodo=metodo):
                self.assertEqual(self.iniciales(metodo), [calibrada])
        for metodo in ("hgs", "km1-hgs", "nn1-hgs"):
            with self.subTest(metodo=metodo):
                self.assertEqual(self.iniciales(metodo), [fija])

    def test_rs8_con_cal_recibe_el_valor_calibrado(self):
        self.assertEqual(self.iniciales("rs8-hgs+cal"), [piloto.penalizacion_calibrada(self.inst)])
        self.assertEqual(self.iniciales("rs8-hgs"), [CONFIG["penalty"]["init_capacity_penalty"]])


class AcsSembradoV31(unittest.TestCase):
    def setUp(self):
        hilos = threadpool_limits(limits=1)
        hilos.__enter__()
        self.addCleanup(hilos.__exit__, None, None, None)
        self.inst = instancia_aleatoria(n=10, semilla=4, capacidad=12, holgura=1.3)

    @staticmethod
    def puente():
        puente = Mock()
        puente.solve.return_value = ([[1]], 3, 0.1, {}, "terminada")
        return puente

    def test_dosis_1_sin_limite_ni_highs(self):
        rutas = semillas.semilla_ahorros(self.inst)
        costo = self.inst.check(rutas)[0]
        falsa = [{"rutas": rutas, "factible": True, "costo_int": costo, "camino": "x"}]
        with patch.object(semillas, "construir_semillas", return_value=falsa) as constructor, \
                patch.object(piloto, "milp", side_effect=AssertionError("HiGHS no debe usarse")):
            piloto.solve_acs(self.inst, "km1-acs", 5, opciones(traza=False), perf_counter(), 3.0,
                             self.puente())
        self.assertEqual(constructor.call_args.args[3], 1)
        self.assertNotIn("limite_highs_s", constructor.call_args.kwargs)
        self.assertEqual(len(constructor.call_args.args), 5)  # (instancia, metodo, semilla, dosis, eps)

    def test_repara_con_penalizacion_calibrada_por_booster_y_rng_propio(self):
        puente = self.puente()
        calibrada = piloto.penalizacion_calibrada(self.inst)
        booster = CONFIG["penalty"]["repair_booster"]
        semillas_rng = []
        real_rng = piloto.RandomNumberGenerator

        def espia_rng(*a, **k):
            semillas_rng.append(k.get("seed"))
            return real_rng(*a, **k)

        with patch.object(semillas, "asignar", side_effect=Reparacion.todo_junto), \
                patch.object(piloto, "CostEvaluator", wraps=piloto.CostEvaluator) as evaluador, \
                patch.object(piloto, "RandomNumberGenerator", side_effect=espia_rng):
            _, _, _, detalle, _ = piloto.solve_acs(self.inst, "km1-acs", 5, opciones(traza=False),
                                                   perf_counter(), math.inf, puente, CONFIG)
        self.assertIn((calibrada * booster, 0), [tuple(c.args) for c in evaluador.call_args_list])
        self.assertEqual(semillas_rng, [5])
        registro = detalle["semillas"][0]
        self.assertTrue(registro["reparada"] and registro["factible"])
        self.assertTrue(detalle["semilla_inyectada"])
        self.assertIsNotNone(puente.solve.call_args.kwargs["initial_routes"])
        for clave in ("n_semillas_factibles", "hay_semilla_factible", "segundos_semillas",
                      "segundos_inicializacion", "segundos_preparacion", "desborde_detectado"):
            self.assertIn(clave, detalle)

    def test_semilla_que_sigue_infactible_no_entra_al_acs(self):
        imposible = instancia_euclidea([(0, 0), (1, 0), (2, 0), (3, 0), (4, 0)], [0, 1, 1, 1, 1], 1, 2)
        puente = self.puente()
        _, _, _, detalle, _ = piloto.solve_acs(imposible, "rc1-acs", 5, opciones(traza=False),
                                               perf_counter(), math.inf, puente, CONFIG)
        self.assertIsNone(puente.solve.call_args.kwargs["initial_routes"])
        self.assertFalse(detalle["semilla_inyectada"])
        self.assertEqual(detalle["motivo"], "semilla_infactible")
        self.assertFalse(detalle["hay_semilla_factible"])

    # Revisión 3.5 (sección 2.11 de la especificación): la reparación de la semilla de ACS usa R2 y registra su
    # aritmética de 32 bits; ACS corre en Java, así que nunca marca desborde.

    def resolver_con_semillas(self, inst, metodo, **parches):
        """solve_acs con el puente falso; devuelve el detalle y las semillas construidas (con sus rutas)."""
        construidas, real = [], semillas.construir_semillas

        def espia(*args, **kwargs):
            construidas.extend(real(*args, **kwargs))
            return construidas

        with patch.object(semillas, "construir_semillas", side_effect=espia):
            _, _, _, detalle, _ = piloto.solve_acs(inst, metodo, 5, opciones(traza=False), perf_counter(), math.inf,
                                                   self.puente(), CONFIG)
        return detalle, construidas

    def comprobar_registro_acs(self, inst, detalle, construidas):
        a = detalle["aritmetica_32b"]
        booster = CONFIG["penalty"]["repair_booster"]
        reforzada = piloto.penalizacion_calibrada(inst) * booster
        self.assertEqual(set(a), CLAVES_32B_ACS)
        self.assertEqual(a["regla"], "3.5")
        self.assertEqual(a["constantes"], piloto._constantes_32b(inst, booster))
        self.assertEqual(set(a["r2"]), {"n", "primera"})
        self.assertEqual(a["r2"]["n"] == 0, a["r2"]["primera"] is None)
        self.assertEqual(set(a["q_max"]), CLAVES_32B["q_max"])
        self.assertEqual((a["q_max"]["poblacion"], a["q_max"]["srex"], a["q_max"]["inyeccion_normal"]),
                         (None, None, None))  # ACS no tiene GA
        self.assertIsNone(a["t_cert"])
        self.assertEqual(a["t_activacion"], 0.0 if a["r2"]["n"] else None)  # la reparación es construcción
        semilla = detalle["semillas"][0]
        self.assertEqual(len(a["reparacion_rondas"]), semilla["rondas_reparacion"])
        excesos = [semilla["exceso_carga_antes"], *semilla["exceso_carga_por_ronda"]]
        for indice, ronda in enumerate(a["reparacion_rondas"]):
            self.assertEqual(set(ronda), CLAVES_32B["ronda"])
            self.assertEqual(ronda["ronda"], indice + 1)
            self.assertEqual(ronda["exceso"], excesos[indice])
            self.assertEqual(ronda["pedida"], reforzada * piloto.MULTIPLICADORES_REPARACION[indice])
            self.assertEqual(ronda["aplicada"],
                             piloto._penalizacion_acotada(ronda["pedida"], ronda["exceso"], ronda["distancia"]))
        self.assertEqual(sorted(a["q_max"]["busqueda"]),
                         sorted(f"reparacion_r{r['ronda']}" for r in a["reparacion_rondas"]))
        # Diagnóstico de inyección: q de la semilla con la penalización calibrada × repair_booster (D y E de PyVRP).
        solucion = piloto.Solution(piloto._problem_data(inst), construidas[0]["rutas"])
        self.assertEqual(a["q_max"]["inyeccion_reforzada"], costo_exacto(solucion, reforzada) / TOPE)
        self.assertEqual((detalle["desborde_detectado"], detalle["iteracion_desborde"], detalle["segundos_desborde"]),
                         (False, None, None))
        self.assertEqual(json.loads(json.dumps(a)), a)
        return a

    def test_registra_la_aritmetica_de_su_reparacion_y_no_marca_desborde(self):
        # Prueba 24 de la especificación de la revisión 3.5.
        with patch.object(semillas, "asignar", side_effect=Reparacion.todo_junto):
            detalle, construidas = self.resolver_con_semillas(self.inst, "km1-acs")
        self.assertTrue(detalle["semillas"][0]["reparada"])
        a = self.comprobar_registro_acs(self.inst, detalle, construidas)
        self.assertGreaterEqual(len(a["reparacion_rondas"]), 1)
        self.assertEqual(a["r2"], {"n": 0, "primera": None})
        # La semilla que sigue infactible también trae su diagnóstico, con exceso.
        imposible = instancia_euclidea([(0, 0), (1, 0), (2, 0), (3, 0), (4, 0)], [0, 1, 1, 1, 1], 1, 2)
        detalle, construidas = self.resolver_con_semillas(imposible, "rc1-acs")
        a = self.comprobar_registro_acs(imposible, detalle, construidas)
        self.assertEqual(len(a["reparacion_rondas"]), 3)
        self.assertGreater(a["reparacion_rondas"][-1]["exceso"], 0)
        self.assertFalse(detalle["desborde_detectado"])

    def test_registro_completo_aunque_la_reparacion_no_haga_falta(self):
        holgada = instancia_aleatoria(n=10, semilla=4, capacidad=1000, holgura=1.3)  # una ruta: nunca hay exceso
        for metodo in piloto.ACS_V3_METHODS:
            with self.subTest(metodo=metodo), \
                    patch.object(piloto, "_busqueda_local", side_effect=AssertionError("no debe crear la búsqueda")):
                detalle, construidas = self.resolver_con_semillas(holgada, metodo)
                a = self.comprobar_registro_acs(holgada, detalle, construidas)
                self.assertEqual((a["reparacion_rondas"], a["q_max"]["busqueda"]), ([], {}))
                self.assertEqual(a["r2"], {"n": 0, "primera": None})

    def test_r2_recorta_la_busqueda_de_la_reparacion(self):
        real = piloto._constantes_32b

        def estrechas(instance, booster):
            c = real(instance, booster)
            c.update(completos_hasta=5, parciales_hasta=5)  # el lema no certifica la penalización reforzada
            return c

        recibidas = []
        real_busqueda = piloto._busqueda_local

        def busqueda(data, rng, config):
            interna = real_busqueda(data, rng, config)

            def espia(solucion, evaluador):
                recibidas.append(evaluador.load_penalty(1, 0))
                return interna(solucion, evaluador)
            return espia

        with patch.object(semillas, "asignar", side_effect=Reparacion.todo_junto), \
                patch.object(piloto, "_constantes_32b", side_effect=estrechas), \
                patch.object(piloto, "_busqueda_local", side_effect=busqueda):
            detalle, _ = self.resolver_con_semillas(self.inst, "km1-acs")
        a = detalle["aritmetica_32b"]
        reforzada = piloto.penalizacion_calibrada(self.inst) * CONFIG["penalty"]["repair_booster"]
        self.assertGreater(reforzada, 5)
        self.assertTrue(recibidas and all(p <= 5 for p in recibidas))  # la búsqueda recibió la penalización recortada
        self.assertEqual(a["r2"]["n"], len(recibidas))
        primera = a["r2"]["primera"]
        self.assertEqual({k: primera[k] for k in ("iteracion", "t_cert", "fase", "pedida")},
                         {"iteracion": None, "t_cert": 0.0, "fase": "reparacion_r1", "pedida": reforzada})
        self.assertEqual(primera["aplicada"], recibidas[0])
        self.assertEqual(a["t_activacion"], 0.0)
        self.assertIsNone(a["t_cert"])
        self.assertFalse(detalle["desborde_detectado"])

    def test_sin_llegar_al_puente_la_fila_trae_progreso_vacio_y_registro(self):
        # I3: toda fila ACS trae `progreso` y `cpu_jvm_s`, también si el presupuesto se agotó antes de llamar a Java.
        for metodo in ("acs", "km1-acs"):
            with self.subTest(metodo=metodo):
                puente = self.puente()
                inicio = perf_counter()
                _, _, _, detalle, estado = piloto.solve_acs(self.inst, metodo, 5, opciones(traza=True), inicio,
                                                            inicio - 1.0, puente, CONFIG)
                puente.solve.assert_not_called()
                self.assertEqual(estado, "presupuesto_en_inicializacion")
                self.assertEqual((detalle["progreso"], detalle["cpu_jvm_s"]), ([], None))
                self.assertEqual("aritmetica_32b" in detalle, metodo != "acs")

    def test_precondiciones_fallan_cerrado_en_acs_sembrado(self):
        lejana = np.full((4, 4), 2 ** 29, dtype=np.int64)
        np.fill_diagonal(lejana, 0)
        inst = piloto.Instance("lejana", np.zeros((4, 2)), np.array([0, 1, 1, 1], dtype=np.int64), 2, 2, lejana, None)
        for metodo in piloto.ACS_V3_METHODS:
            with self.subTest(metodo=metodo), patch.object(
                    semillas, "construir_semillas", side_effect=AssertionError("no debe construir semillas")), \
                    self.assertRaisesRegex(ValueError, "lejana: aritmética de 32 bits no certificable"):
                piloto.solve_acs(inst, metodo, 5, opciones(traza=False), perf_counter(), math.inf, self.puente(),
                                 CONFIG)
        # ACS-def no usa PyVRP: no calcula la regla.
        with patch.object(piloto, "_constantes_32b", side_effect=AssertionError("ACS-def no usa la regla")):
            _, _, _, detalle, estado = piloto.solve_acs(inst, "acs", 5, opciones(traza=False), perf_counter(),
                                                        math.inf, self.puente(), CONFIG)
        self.assertEqual(estado, "terminada")
        self.assertNotIn("aritmetica_32b", detalle)


class BinarioPyVRP(unittest.TestCase):
    """Revisión 3.5: propiedades del binario instalado de PyVRP 0.5.0 en que se apoya el lema de la sección 12."""

    def setUp(self):
        hilos = threadpool_limits(limits=1)
        hilos.__enter__()
        self.addCleanup(hilos.__exit__, None, None, None)

    def test_penalised_cost_envuelve_en_complemento_a_dos(self):
        con_envolvimiento = sin_envolvimiento = 0
        for inst, semilla in ((instancia_ml(), 7), (instancia_aleatoria(n=10, semilla=4, capacidad=12, holgura=1.3), 3)):
            data = piloto._problem_data(inst)
            rng = piloto.RandomNumberGenerator(seed=semilla)
            soluciones = [piloto.Solution.make_random(data, rng) for _ in range(25)]
            for penalizacion in (1000, 3000, 12000):
                evaluador = piloto.CostEvaluator(penalizacion, 0)
                for solucion in soluciones:
                    exacto = costo_exacto(solucion, penalizacion)
                    self.assertEqual(evaluador.penalised_cost(solucion), envolver_32(exacto))
                    con_envolvimiento += exacto > TOPE
                    sin_envolvimiento += exacto <= TOPE
        self.assertGreater(con_envolvimiento, 0)
        self.assertGreater(sin_envolvimiento, 0)

    def test_busqueda_con_terminos_envueltos_baja_el_costo_exacto(self):
        inst = instancia_q160()
        penalizacion = 3000
        c = piloto._constantes_32b(inst, CONFIG["penalty"]["repair_booster"])
        # El lema certifica los deltas: P·Q + 8a y P·s3 + 5a caben en 32 bits.
        self.assertLessEqual(penalizacion * c["Q"] + 8 * c["a_max"], TOPE)
        self.assertLessEqual(penalizacion * c["s3"] + 5 * c["a_max"], TOPE)
        self.assertLessEqual(penalizacion, min(c["completos_hasta"], c["parciales_hasta"]))
        data = piloto._problem_data(inst)
        clientes = list(range(1, len(inst.coords)))
        resto, k = clientes[18:], inst.fleet
        rutas = [clientes[:18], *[r for r in (resto[i::k - 1] for i in range(k - 1)) if r]]
        inicial = piloto.Solution(data, rutas)
        exceso_ruta = max(sum(int(inst.amounts[c]) for c in ruta) - inst.capacity for ruta in rutas)
        self.assertGreater(penalizacion * exceso_ruta, TOPE)  # el término de penalización de la ruta envuelve
        exacto = costo_exacto(inicial, penalizacion)
        self.assertGreater(exacto, TOPE)
        evaluador = piloto.CostEvaluator(penalizacion, 0)
        self.assertEqual(evaluador.penalised_cost(inicial), envolver_32(exacto))
        busqueda = piloto._busqueda_local(data, piloto.RandomNumberGenerator(seed=7), CONFIG)
        una = busqueda(inicial, evaluador)
        dos = busqueda(una, evaluador)
        self.assertLess(costo_exacto(una, penalizacion), exacto)  # con deltas exactos, la búsqueda solo mejora
        self.assertLessEqual(costo_exacto(una, penalizacion), TOPE)
        self.assertEqual(rutas_de(dos), rutas_de(una))  # óptimo local


class Aritmetica32b(unittest.TestCase):
    """Constantes, precondiciones y funciones puras de la aritmética de 32 bits (revisión 3.5, sección 12)."""

    MATRIZ = np.array([[0, 5, 9, 4], [7, 0, 3, 8], [2, 6, 0, 1], [10, 2, 5, 0]], dtype=np.int64)

    @classmethod
    def asimetrica(cls, montos=(0, 4, 7, 5), capacidad=10, flota=2, matriz=None):
        matriz = cls.MATRIZ if matriz is None else matriz
        return piloto.Instance("asimetrica", np.zeros((len(matriz), 2)), np.asarray(montos, dtype=np.int64),
                               capacidad, flota, matriz, None)

    def test_constantes_de_la_instancia(self):
        self.assertEqual(piloto.REGLA_32B, "3.5")
        c = piloto._constantes_32b(self.asimetrica(), 12)
        d_abs = 8 + 6 + 10 + 2 * 9  # arco saliente más largo de cada cliente y k veces el del depósito
        completos, parciales = (TOPE - 8 * 10) // 10, (TOPE - 5 * 10) // 16
        esperado = {"Q": 10, "suma_demandas": 16, "s3": 16, "d_max": 7, "a_max": 10, "n_clientes": 3, "k": 2,
                    "booster": 12, "D_abs": d_abs, "P_abs": (TOPE - d_abs) // (16 - 10),
                    "completos_hasta": completos, "parciales_hasta": parciales, "cargas_ok": True,
                    "intra_ruta_ok": True,
                    "certificado": {"ga_normal": True, "reforzado_hasta_P": min(completos, parciales) // 12}}
        self.assertEqual(c, esperado)
        for clave, valor in c.items():
            if clave != "certificado":
                self.assertIn(type(valor), (int, bool), clave)
        self.assertEqual(json.loads(json.dumps(c)), c)
        # Con la suma de demandas <= Q ningún exceso es posible: P_abs no existe.
        self.assertIsNone(piloto._constantes_32b(self.asimetrica(capacidad=16), 12)["P_abs"])
        # Con menos de 3 clientes, s3 es la suma de todos.
        dos = self.asimetrica(montos=(0, 4, 7), matriz=self.MATRIZ[:3, :3])
        self.assertEqual(piloto._constantes_32b(dos, 12)["s3"], 11)
        # El certificado del GA normal exige 1000 <= min(completos, parciales).
        lejos = self.asimetrica(capacidad=3_000_000, montos=(0, 2_000_000, 2_500_000, 1_000_000))
        self.assertFalse(piloto._constantes_32b(lejos, 12)["certificado"]["ga_normal"])

    def test_precondiciones_fallan_cerrado(self):
        lejana = np.full((4, 4), 2 ** 29, dtype=np.int64)
        np.fill_diagonal(lejana, 0)
        inst = piloto.Instance("lejana", np.zeros((4, 2)), np.array([0, 1, 1, 1], dtype=np.int64), 2, 2, lejana,
                               None)
        c = piloto._constantes_32b(inst, 12)
        self.assertGreater(c["D_abs"] + 4 * c["a_max"], TOPE)
        self.assertFalse(c["intra_ruta_ok"])
        self.assertTrue(c["cargas_ok"])
        with self.assertRaisesRegex(ValueError, "lejana: aritmética de 32 bits no certificable"):
            piloto._exigir_precondiciones_32b(inst.name, c)
        for metodo in ("hgs", "km1-hgs", "rs8-hgs"):
            with self.subTest(metodo=metodo), patch.object(
                    semillas, "construir_semillas", side_effect=AssertionError("no debe construir semillas")), \
                    self.assertRaisesRegex(ValueError, "no certificable"):
                piloto.solve_hgs(inst, metodo, 7, opciones(), CONFIG, perf_counter(), math.inf)
        pesada = piloto.Instance("pesada", np.zeros((4, 2)),
                                 np.array([0, 800_000_000, 800_000_000, 800_000_000], dtype=np.int64),
                                 900_000_000, 3, self.MATRIZ, None)
        c = piloto._constantes_32b(pesada, 12)
        self.assertFalse(c["cargas_ok"])
        self.assertTrue(c["intra_ruta_ok"])
        with self.assertRaisesRegex(ValueError, "pesada: aritmética de 32 bits no certificable"):
            piloto.solve_hgs(pesada, "hgs", 7, opciones(), CONFIG, perf_counter(), math.inf)
        # Los modos v2 no cambian: sin detalle v3 no se calculan constantes ni precondiciones. (No se corre la
        # instancia lejana en v2: con D_abs + 4a > 2**31 − 1, la búsqueda local de PyVRP aborta el proceso con
        # "Assertion failed: startDist <= endDist" en Route.h, que es lo que la precondición evita.)
        with patch.object(piloto, "_constantes_32b", side_effect=AssertionError("v2 no usa la regla")):
            estado = piloto.solve_hgs(instancia_aleatoria(n=10, semilla=4, capacidad=12, holgura=1.3), "hgs", 7,
                                      opciones(modo_inicializacion_hgs="historico"), CONFIG, perf_counter(),
                                      math.inf)[4]
        self.assertEqual(estado, "terminada")

    def test_penalizacion_certificada(self):
        c = {"completos_hasta": 1000, "parciales_hasta": 500}
        casos = [
            (400, 10, 3_000_000, 400),                          # primera cláusula: P <= parciales y <= completos
            (800, 10, 1_000, 800),                              # segunda: D + P·E cabe en 32 bits
            (800, 10, 3_000_000, (TOPE - 10) // 3_000_000),     # fallan las dos: el mayor valor que cabe
            (1500, 10, 0, 1000),                                # deltas completos, sin exceso
            (1500, 10, 3_000_000, (TOPE - 10) // 3_000_000),    # deltas completos y D + P·E
            (800, TOPE, 1, 1),                                  # nunca baja de 1
        ]
        for pe, distancia, exceso, esperada in casos:
            with self.subTest(pe=pe, distancia=distancia, exceso=exceso):
                obtenida = piloto._penalizacion_certificada(pe, distancia, exceso, c)
                self.assertEqual(obtenida, esperada)
                self.assertIs(type(obtenida), int)
                # Con el valor devuelto, el lema se cumple.
                self.assertLessEqual(obtenida, c["completos_hasta"])
                self.assertTrue(obtenida <= c["parciales_hasta"] or distancia + obtenida * exceso <= TOPE)

    def test_margenes_y_penalizacion_critica(self):
        a, b, f = (SimpleNamespace(distance=lambda d=d: d, excess_load=lambda e=e: e)
                   for d, e in ((100, 3_000_000), (10 ** 9, 2), (500, 0)))
        self.assertEqual(piloto._q(100, 1000, 3_000_000), (100 + 3 * 10 ** 9) / TOPE)
        self.assertEqual(piloto._q(np.int64(5), np.int64(2), np.int64(3)), 11 / TOPE)
        self.assertEqual(piloto._penalizacion_critica([a, b, f]), min((TOPE - 100) // 3_000_000, (TOPE - 10 ** 9) // 2))
        self.assertIsNone(piloto._penalizacion_critica([f]))
        self.assertIsNone(piloto._penalizacion_critica([]))
        self.assertEqual(piloto._q_max([a, b, f], 700), max(piloto._q(100, 700, 3_000_000), piloto._q(10 ** 9, 700, 2),
                                                             piloto._q(500, 700, 0)))
        self.assertIsNone(piloto._q_max([], 700))


class _ConInstanciaMl(unittest.TestCase):
    """Base: la instancia en escala de mL, sus constantes, un registro nuevo y las 25 aleatorias de la semilla 7."""

    def setUp(self):
        hilos = threadpool_limits(limits=1)
        hilos.__enter__()
        self.addCleanup(hilos.__exit__, None, None, None)
        self.booster = CONFIG["penalty"]["repair_booster"]
        self.inst = instancia_ml()
        self.data = piloto._problem_data(self.inst)
        self.c = piloto._constantes_32b(self.inst, self.booster)
        self.registro = piloto._Registro32b(perf_counter(), self.c, 20, self.booster)
        rng = piloto.RandomNumberGenerator(seed=7)
        self.aleatorias = [piloto.Solution.make_random(self.data, rng) for _ in range(25)]
        self.factible = piloto.Solution(self.data, semillas.semilla_ahorros(self.inst))
        self.assertTrue(self.factible.is_feasible())


class BusquedaCertificada(_ConInstanciaMl):
    """R2 (revisión 3.5): cada búsqueda local usa su penalización si el lema certifica sus deltas y, si no, el mayor
    valor que los certifica."""

    def test_camino_rapido_pasa_el_mismo_evaluador(self):
        vistos = []

        def interna(solucion, evaluador):
            vistos.append(evaluador)
            return solucion

        busqueda = piloto._BusquedaCertificada(interna, self.registro, self.c, lambda: 20)
        solucion = self.aleatorias[0]
        normal, reforzado = piloto.CostEvaluator(20, 0), piloto.CostEvaluator(20 * self.booster, 0)
        self.assertLessEqual(20 * self.booster, min(self.c["completos_hasta"], self.c["parciales_hasta"]))
        self.assertIs(busqueda(solucion, normal), solucion)
        self.registro.iniciar_ga(0.5)
        busqueda(solucion, normal)
        busqueda(solucion, reforzado)
        self.assertEqual(len(vistos), 3)
        self.assertIs(vistos[0], normal)
        self.assertIs(vistos[1], normal)
        self.assertIs(vistos[2], reforzado)
        self.assertEqual(self.registro.datos["r2"], {"n": 0, "primera": None})
        margenes = self.registro.datos["q_max"]["busqueda"]
        self.assertEqual(sorted(margenes), ["construccion", "ga_normal", "ga_reforzada"])
        self.assertEqual(margenes["ga_normal"], costo_exacto(solucion, 20) / TOPE)
        self.assertEqual(margenes["ga_reforzada"], costo_exacto(solucion, 20 * self.booster) / TOPE)

    def test_recorta_y_registra_si_el_lema_no_certifica(self):
        recibidos = []

        def interna(solucion, evaluador):
            recibidos.append(evaluador)
            return solucion

        busqueda = piloto._BusquedaCertificada(interna, self.registro, self.c, lambda: 412)
        solucion = max(self.aleatorias, key=lambda s: s.excess_load())
        distancia, exceso = solucion.distance(), solucion.excess_load()
        pedida = 412 * self.booster
        self.assertGreater(pedida, self.c["completos_hasta"])  # 4944: los deltas completos no caben
        self.registro.iniciar_ga(0.25)
        self.registro.inicio_iteracion(3, 0.75)
        self.assertIs(busqueda(solucion, piloto.CostEvaluator(pedida, 0)), solucion)
        esperada = max(1, min(pedida, self.c["completos_hasta"], (TOPE - distancia) // exceso))
        self.assertEqual(recibidos[0].load_penalty(1, 0), esperada)
        self.assertLessEqual(esperada, self.c["completos_hasta"])
        self.assertLessEqual(distancia + esperada * exceso, TOPE)
        r2 = self.registro.datos["r2"]
        self.assertEqual(r2["n"], 1)
        self.assertEqual(r2["primera"], {"iteracion": 4, "segundos": r2["primera"]["segundos"], "t_cert": 0.75,
                                         "fase": "ga_reforzada", "pedida": pedida, "aplicada": esperada,
                                         "q": costo_exacto(solucion, pedida) / TOPE})
        # Sin exceso solo cuentan los deltas completos: el recorte es completos_hasta.
        busqueda(self.factible, piloto.CostEvaluator(3000, 0))
        self.assertEqual(recibidos[1].load_penalty(1, 0), self.c["completos_hasta"])
        self.assertEqual(r2["n"], 2)
        self.assertEqual(r2["primera"]["pedida"], pedida)  # se guarda la primera
        # En la construcción, el t_cert es 0.0.
        registro = piloto._Registro32b(perf_counter(), self.c, 20, self.booster)
        with registro.en_fase("reparacion_r3"):
            piloto._BusquedaCertificada(interna, registro, self.c, lambda: 20)(solucion, piloto.CostEvaluator(pedida, 0))
        self.assertEqual(registro.datos["r2"]["primera"]["t_cert"], 0.0)
        self.assertIsNone(registro.datos["r2"]["primera"]["iteracion"])
        self.assertEqual(registro.datos["r2"]["primera"]["fase"], "reparacion_r3")

    def test_no_consume_el_generador(self):
        solucion = self.aleatorias[3]

        def correr(envuelta, penalizacion):
            rng = piloto.RandomNumberGenerator(seed=11)
            interna = piloto._busqueda_local(self.data, rng, CONFIG)
            if envuelta:
                busqueda = piloto._BusquedaCertificada(interna, self.registro, self.c, lambda: 20)
                salida = busqueda(solucion, piloto.CostEvaluator(penalizacion, 0))
            else:
                certificada = piloto._penalizacion_certificada(penalizacion, solucion.distance(),
                                                                solucion.excess_load(), self.c)
                salida = interna(solucion, piloto.CostEvaluator(certificada, 0))
            return rutas_de(salida), [rng.randint(10 ** 6) for _ in range(5)]

        for penalizacion in (20, 412 * self.booster):  # camino rápido y recorte
            with self.subTest(penalizacion=penalizacion):
                self.assertEqual(correr(True, penalizacion), correr(False, penalizacion))

    def test_atajos_del_ga_dan_los_mismos_valores(self):
        # Caché de la penalización por evaluador, hijo de SREX compartido y margen por fase: los mismos valores que
        # la cuenta directa, también cuando PyVRP crea evaluadores nuevos al actualizar la penalización.
        recibidos = []

        def interna(solucion, evaluador):
            recibidos.append(evaluador.load_penalty(1, 0))
            return solucion

        normal = [20]
        busqueda = piloto._BusquedaCertificada(interna, self.registro, self.c, lambda: normal[0])
        self.registro.iniciar_ga(0.0)
        evaluadores = {}
        llamadas, esperadas, maximos, r2 = [], [], {}, 0
        for k, solucion in enumerate(self.aleatorias * 2):
            p = (20, 26, 33, 412, 700)[k // 10]
            normal[0] = p
            reforzada = k % 3 == 0
            pe = p * self.booster if reforzada else p
            evaluador = evaluadores.setdefault(pe, piloto.CostEvaluator(pe, 0))
            if k % 4 == 0:
                self.registro.hijo = solucion
                self.registro.hijo_distancia, self.registro.hijo_exceso = solucion.distance(), solucion.excess_load()
            busqueda(solucion, evaluador)
            llamadas.append(pe)
            esperadas.append(piloto._penalizacion_certificada(pe, solucion.distance(), solucion.excess_load(), self.c))
            r2 += esperadas[-1] != pe
            fase = "ga_reforzada" if reforzada else "ga_normal"
            maximos[fase] = max(maximos.get(fase, 0.0), costo_exacto(solucion, pe) / TOPE)
        self.assertEqual(recibidos, esperadas)
        self.assertGreater(r2, 0)
        self.assertEqual(self.registro.datos["r2"]["n"], r2)
        self.assertEqual(self.registro.datos["q_max"]["busqueda"], maximos)


class GestorSeguro(unittest.TestCase):
    """R1 en las actualizaciones de la penalización (revisión 3.5)."""

    @staticmethod
    def miembro(distancia, exceso):
        return SimpleNamespace(distance=lambda: distancia, excess_load=lambda: exceso)

    @staticmethod
    def params(inicial):
        return piloto.PenaltyParams(**{**CONFIG["penalty"], "init_capacity_penalty": inicial})

    def gestor(self, p_abs, inicial, miembros):
        registro = piloto._Registro32b(perf_counter(), {"P_abs": p_abs}, inicial, CONFIG["penalty"]["repair_booster"])
        gestor = piloto._GestorPenalizacionSegura(self.params(inicial), registro)
        self.assertIsInstance(gestor, piloto.PenaltyManager)
        gestor.vigilar(miembros)
        registro.iniciar_ga(0.0)
        return gestor, registro

    def test_sin_riesgo_la_secuencia_es_la_de_pyvrp(self):
        pyvrp = piloto.PenaltyManager(self.params(20))
        seguro, registro = self.gestor(5, 20, [self.miembro(1000, 3), self.miembro(500, 0)])
        patron = ([False] * 100 + [True] * 100) * 3 + [False] * 2500 + [True, False] * 150
        vistas_pyvrp, vistas_segura = [], []
        for registro_carga in patron:
            pyvrp.register_load_feasible(registro_carga)
            seguro.register_load_feasible(registro_carga)
            vistas_pyvrp.append((pyvrp._capacity_penalty, len(pyvrp._load_feas),
                                 pyvrp.get_cost_evaluator().load_penalty(1, 0),
                                 pyvrp.get_booster_cost_evaluator().load_penalty(1, 0)))
            vistas_segura.append((seguro._capacity_penalty, len(seguro._load_feas),
                                  seguro.get_cost_evaluator().load_penalty(1, 0),
                                  seguro.get_booster_cost_evaluator().load_penalty(1, 0)))
        self.assertEqual(vistas_segura, vistas_pyvrp)
        self.assertEqual(max(v[0] for v in vistas_pyvrp), 1000)  # llegó al tope de PyVRP, por encima de P_abs
        self.assertEqual(registro.datos["r1"], {"n": 0, "primera": None})
        cambios = registro.datos["penalizacion"]["cambios"]
        valores = [v[0] for v in vistas_pyvrp]
        esperados = [valores[i] for i in range(len(valores)) if valores[i] != (valores[i - 1] if i else 20)]
        self.assertEqual([c[3] for c in cambios], esperados)
        self.assertTrue(all(c[2] == c[3] for c in cambios))
        self.assertEqual(registro.datos["q_max"]["poblacion"][0], (1000 + 1000 * 3) / TOPE)
        self.assertIsNone(registro.datos["poblacion"]["evento"])

    def test_recorta_en_la_actualizacion_si_un_miembro_envolveria(self):
        miembros = [self.miembro(1000, 3_000_000), self.miembro(10, 2)]
        seguro, registro = self.gestor(500, 600, miembros)
        critica = (TOPE - 1000) // 3_000_000
        pedida = int(min(1.25 * 600 + 1, 1000))
        self.assertGreater(pedida, critica)
        for _ in range(100):
            seguro.register_load_feasible(False)
        self.assertEqual(seguro._capacity_penalty, critica)
        self.assertEqual(seguro.get_cost_evaluator().load_penalty(1, 0), critica)
        self.assertEqual(seguro.get_booster_cost_evaluator().load_penalty(1, 0),
                         critica * CONFIG["penalty"]["repair_booster"])
        r1 = registro.datos["r1"]
        self.assertEqual(r1["n"], 1)
        self.assertEqual(r1["primera"], {"iteracion": 0, "segundos": r1["primera"]["segundos"], "t_cert": 0.0,
                                         "origen": "actualizacion", "pedida": pedida, "aplicada": critica,
                                         "q": piloto._q(1000, pedida, 3_000_000)})
        self.assertGreater(r1["primera"]["q"], 1)
        cambios = registro.datos["penalizacion"]["cambios"]
        self.assertEqual([c[2:] for c in cambios], [[pedida, critica]])
        self.assertLessEqual(registro.datos["q_max"]["poblacion"][0], 1)
        self.assertIsNone(registro.datos["poblacion"]["evento"])
        # La actualización siguiente parte del valor aplicado, como en PyVRP.
        for _ in range(100):
            seguro.register_load_feasible(True)
        self.assertEqual(seguro._capacity_penalty, int(max(0.85 * critica - 1, 1.0)))
        self.assertEqual(r1["n"], 1)
        self.assertEqual(len(cambios), 2)
        registro.cerrar()
        self.assertEqual(registro.datos["penalizacion"]["max_pedida"], pedida)
        self.assertEqual(registro.datos["penalizacion"]["max_aplicada"], critica)
        self.assertEqual(registro.datos["t_activacion"], 0.0)
        self.assertIsNone(registro.datos["t_cert"])

    def test_registros_intercalados_como_en_el_ga(self):
        # Como en GeneticAlgorithm._improve_offspring: un registro de carga y uno de tiempo por solución. Las
        # actualizaciones de tiempo no cuentan como de carga y nunca deshacen el recorte de R1.
        patron = ([False] * 100 + [True] * 100) * 2 + [False] * 300 + [True, False] * 100
        pyvrp = piloto.PenaltyManager(self.params(20))
        seguro, registro = self.gestor(5, 20, [self.miembro(1000, 3)])
        with patch.object(seguro, "_tras_actualizar", wraps=seguro._tras_actualizar) as revision:
            for x in patron:
                for gestor in (pyvrp, seguro):
                    gestor.register_load_feasible(x)
                    gestor.register_time_feasible(True)
                self.assertEqual((seguro._capacity_penalty, len(seguro._load_feas), len(seguro._time_feas),
                                  seguro._tw_penalty, seguro.get_cost_evaluator().load_penalty(1, 0),
                                  seguro.get_booster_cost_evaluator().load_penalty(1, 0)),
                                 (pyvrp._capacity_penalty, len(pyvrp._load_feas), len(pyvrp._time_feas),
                                  pyvrp._tw_penalty, pyvrp.get_cost_evaluator().load_penalty(1, 0),
                                  pyvrp.get_booster_cost_evaluator().load_penalty(1, 0)))
        self.assertEqual(revision.call_count, len(patron) // 100)  # una revisión por actualización de carga, ninguna más
        self.assertEqual(registro.datos["r1"]["n"], 0)
        self.assertGreater(len(registro.datos["penalizacion"]["cambios"]), 3)
        # Con un miembro en riesgo: R1 recorta en la actualización de carga misma, antes del registro de tiempo, y la
        # actualización de tiempo conserva el recorte.
        critica = (TOPE - 1000) // 3_000_000
        seguro, registro = self.gestor(500, 600, [self.miembro(1000, 3_000_000)])
        for _ in range(100):
            seguro.register_load_feasible(False)
            self.assertLessEqual(seguro._capacity_penalty, critica)  # nunca la pedida (751)
            self.assertLessEqual(seguro.get_cost_evaluator().load_penalty(1, 0), critica)
            seguro.register_time_feasible(True)
            self.assertLessEqual(seguro._capacity_penalty, critica)
        self.assertEqual(seguro._tw_penalty, 1)  # hubo actualización de tiempo
        self.assertEqual(seguro._capacity_penalty, critica)
        self.assertEqual(seguro.get_cost_evaluator().load_penalty(1, 0), critica)
        self.assertEqual(registro.datos["r1"]["n"], 1)
        self.assertEqual([c[2:] for c in registro.datos["penalizacion"]["cambios"]], [[751, critica]])
        # limitar no pasa por la revisión de las actualizaciones.
        seguro.limitar(critica - 10, "alta", 1.5)
        self.assertEqual(seguro._capacity_penalty, critica - 10)
        self.assertEqual(seguro.get_cost_evaluator().load_penalty(1, 0), critica - 10)
        self.assertEqual(registro.datos["r1"]["n"], 2)


class PoblacionSegura(_ConInstanciaMl):
    """R1 en las altas de la población (revisión 3.5)."""

    def poblacion(self, inicial):
        registro = piloto._Registro32b(perf_counter(), self.c, inicial, self.booster)
        params = piloto.PenaltyParams(**{**CONFIG["penalty"], "init_capacity_penalty": inicial})
        gestor = piloto._GestorPenalizacionSegura(params, registro)
        poblacion = piloto._PoblacionSegura(piloto.broken_pairs_distance,
                                            piloto.PopulationParams(**CONFIG["population"]), gestor)
        self.assertIsInstance(poblacion, piloto.Population)
        gestor.vigilar(poblacion)
        registro.iniciar_ga(0.0)
        return poblacion, gestor, registro

    def test_baja_la_penalizacion_en_el_alta_y_camino_rapido(self):
        real = piloto.Population.add
        recibidos = []

        def espia(self_, solucion, evaluador):
            recibidos.append(evaluador)
            return real(self_, solucion, evaluador)

        envuelve = next(s for s in self.aleatorias if costo_exacto(s, 1000) > TOPE)
        distancia, exceso = envuelve.distance(), envuelve.excess_load()
        self.assertGreater(1000, self.c["P_abs"])
        poblacion, gestor, registro = self.poblacion(1000)
        evaluador = gestor.get_cost_evaluator()
        with patch.object(piloto.Population, "add", espia):
            poblacion.add(envuelve, evaluador)
        tope = (TOPE - distancia) // exceso
        self.assertEqual(gestor._capacity_penalty, tope)
        self.assertIsNot(recibidos[0], evaluador)
        self.assertIs(recibidos[0], gestor.get_cost_evaluator())
        self.assertEqual(recibidos[0].load_penalty(1, 0), tope)
        self.assertEqual(len(poblacion), 1)
        r1 = registro.datos["r1"]
        self.assertEqual(r1["n"], 1)
        self.assertEqual(r1["primera"], {"iteracion": 0, "segundos": r1["primera"]["segundos"], "t_cert": 0.0,
                                         "origen": "alta", "pedida": 1000, "aplicada": tope,
                                         "q": costo_exacto(envuelve, 1000) / TOPE})
        self.assertEqual([c[2:] for c in registro.datos["penalizacion"]["cambios"]], [[1000, tope]])
        self.assertEqual(registro.datos["penalizacion"]["cambios"][0][0], 0)
        # Una solución que cabe con la penalización vigente sigue el camino de siempre.
        recibidos.clear()
        with patch.object(piloto.Population, "add", espia):
            poblacion.add(self.factible, gestor.get_cost_evaluator())
        self.assertIs(recibidos[0], gestor.get_cost_evaluator())
        self.assertEqual(r1["n"], 1)
        # Camino rápido: con P <= P_abs no se calcula nada y la población recibe el mismo evaluador.
        rapida, gestor2, registro2 = self.poblacion(self.c["P_abs"])
        recibidos.clear()
        with patch.object(piloto.Population, "add", espia), \
                patch.object(gestor2, "limitar", wraps=gestor2.limitar) as limitar:
            evaluador2 = gestor2.get_cost_evaluator()
            rapida.add(envuelve, evaluador2)
        limitar.assert_not_called()
        self.assertIs(recibidos[0], evaluador2)
        self.assertEqual(gestor2._capacity_penalty, self.c["P_abs"])
        self.assertEqual(registro2.datos["r1"]["n"], 0)

    def test_reinicio_se_registra(self):
        poblacion, gestor, registro = self.poblacion(20)
        poblacion.add(self.aleatorias[0], gestor.get_cost_evaluator())
        registro.inicio_iteracion(6, 1.5)
        registro.revision_pendiente = False
        poblacion.clear()
        self.assertEqual(len(poblacion), 0)
        self.assertEqual(len(registro.datos["reinicios"]), 1)
        self.assertEqual(registro.datos["reinicios"][0][0], 7)
        self.assertTrue(registro.revision_pendiente)

    def test_reinicio_se_registra_y_sus_altas_se_vigilan(self):
        config = copy.deepcopy(CONFIG)
        config["genetic"]["nb_iter_no_improvement"] = 3
        inst = instancia_aleatoria(n=10, semilla=4, capacidad=12, holgura=1.3)
        capturado, altas = {}, []
        real_ga, real_add = piloto.GeneticAlgorithm, piloto._PoblacionSegura.add

        def espia_ga(*args):
            capturado["iniciales"] = list(args[6])
            self.assertIsInstance(args[1], piloto._GestorPenalizacionSegura)
            self.assertIsInstance(args[3], piloto._PoblacionSegura)
            return real_ga(*args)

        def espia_add(self_, solucion, evaluador):
            altas.append((len(self_._gestor.registro.datos["reinicios"]), id(solucion)))
            return real_add(self_, solucion, evaluador)

        with threadpool_limits(limits=1), patch.object(piloto, "GeneticAlgorithm", side_effect=espia_ga), \
                patch.object(piloto._PoblacionSegura, "add", espia_add):
            _, iteraciones, _, d, _ = piloto.solve_hgs(inst, "hgs", 7, opciones(iterations=40), config,
                                                       perf_counter(), math.inf)
        reinicios = d["aritmetica_32b"]["reinicios"]
        self.assertGreaterEqual(len(reinicios), 1)
        self.assertEqual(reinicios, sorted(reinicios))
        self.assertTrue(all(1 <= it <= iteraciones for it, _ in reinicios))
        self.assertTrue(all(s >= d["inicio_hgs_s"] for _, s in reinicios))
        iniciales = {id(s) for s in capturado["iniciales"]}
        self.assertEqual(len(iniciales), 25)
        for k in range(len(reinicios) + 1):  # las 25 iniciales entran por el alta vigilada al empezar y tras cada reinicio
            self.assertLessEqual(iniciales, {ident for n, ident in altas if n == k}, k)


class CruceVigilado(_ConInstanciaMl):
    """R3 (revisión 3.5): registro exacto de los hijos de SREX que no caben en 32 bits."""

    def test_mismo_hijo_y_mismo_generador(self):
        rng = piloto.RandomNumberGenerator(seed=5)
        padres = (piloto.Solution.make_random(self.data, rng), piloto.Solution.make_random(self.data, rng))
        evaluador = piloto.CostEvaluator(20, 0)
        rng_a, rng_b = piloto.RandomNumberGenerator(seed=3), piloto.RandomNumberGenerator(seed=3)
        hijo_a = piloto.selective_route_exchange(padres, self.data, evaluador, rng_a)
        self.registro.iniciar_ga(0.1)
        self.registro.inicio_iteracion(4, 0.2)
        hijo_b = piloto._cruce_vigilado(self.registro)(padres, self.data, evaluador, rng_b)
        self.assertEqual(rutas_de(hijo_b), rutas_de(hijo_a))
        self.assertEqual([rng_b.randint(10 ** 6) for _ in range(5)], [rng_a.randint(10 ** 6) for _ in range(5)])
        q = self.registro.datos["q_max"]["srex"]
        self.assertEqual(q[:2], [costo_exacto(hijo_b, 20) / TOPE, 5])
        self.assertEqual(self.registro.datos["srex"], {"n": 0, "primera": None})

    def test_cuenta_el_hijo_que_no_cabe(self):
        todo = piloto.Solution(self.data, [list(range(1, len(self.inst.coords)))])

        def srex_falso(parents, data, cost_evaluator, rng):
            return todo

        self.registro.iniciar_ga(0.1)
        self.registro.inicio_iteracion(2, 0.3)
        with patch.object(piloto, "selective_route_exchange", side_effect=srex_falso):
            cruce = piloto._cruce_vigilado(self.registro)
            self.assertIs(cruce((todo, todo), self.data, piloto.CostEvaluator(300, 0), None), todo)
            self.registro.inicio_iteracion(3, 0.4)
            cruce((todo, todo), self.data, piloto.CostEvaluator(300, 0), None)
        self.assertGreater(costo_exacto(todo, 300), TOPE)
        srex = self.registro.datos["srex"]
        self.assertEqual(srex["n"], 2)
        self.assertEqual(srex["primera"], {"iteracion": 3, "segundos": srex["primera"]["segundos"], "t_cert": 0.3,
                                           "penalizacion": 300, "distancia": todo.distance(),
                                           "exceso": todo.excess_load(), "q": costo_exacto(todo, 300) / TOPE})
        self.registro.cerrar()
        self.assertEqual(self.registro.datos["t_cert"], 0.3)

    def test_registra_hijo_que_no_cabe_con_su_t_cert(self):
        todo = [list(range(1, len(self.inst.coords)))]

        def srex_falso(parents, data, cost_evaluator, rng):
            return piloto.Solution(data, todo)  # todo en una ruta: con P = 300, D + P·E pasa de 2**31 − 1

        with patch.object(piloto, "penalizacion_calibrada", return_value=300), \
                patch.object(piloto, "selective_route_exchange", side_effect=srex_falso):
            _, iteraciones, _, d, _ = piloto.solve_hgs(self.inst, "hgs+cal", 7, opciones(iterations=20), CONFIG,
                                                       perf_counter(), math.inf)
        hijo = piloto.Solution(self.data, todo)
        self.assertGreater(costo_exacto(hijo, 300), TOPE)
        a = d["aritmetica_32b"]
        srex = a["srex"]
        self.assertGreaterEqual(srex["n"], 1)
        self.assertLessEqual(srex["n"], iteraciones)
        primera = srex["primera"]
        self.assertEqual(primera["iteracion"], 1)
        self.assertEqual((primera["penalizacion"], primera["distancia"], primera["exceso"]),
                         (300, hijo.distance(), hijo.excess_load()))
        self.assertEqual(primera["q"], costo_exacto(hijo, 300) / TOPE)
        # t_cert: el inicio de su iteración, es decir, la llamada 0 del criterio de parada (la primera muestra).
        self.assertEqual(d["progreso"][0][1], 0)
        self.assertAlmostEqual(primera["t_cert"], d["progreso"][0][0], places=6)
        self.assertGreaterEqual(primera["t_cert"], d["inicio_hgs_s"])
        self.assertLessEqual(primera["t_cert"], primera["segundos"])
        self.assertEqual(a["t_cert"], primera["t_cert"])
        self.assertGreater(a["q_max"]["srex"][0], 1)
        # La población sigue limpia.
        self.assertIsNone(a["poblacion"]["evento"])
        self.assertFalse(d["desborde_detectado"])
        self.assertLessEqual(a["q_max"]["poblacion"][0] if a["q_max"]["poblacion"] else 0, 1)


class GuardiaDeDesborde(unittest.TestCase):
    """M3: aritmética de 32 bits de PyVRP 0.5.0."""

    def setUp(self):
        hilos = threadpool_limits(limits=1)
        hilos.__enter__()
        self.addCleanup(hilos.__exit__, None, None, None)
        self.inst = instancia_aleatoria(n=10, semilla=4, capacidad=12, holgura=1.3)

    @staticmethod
    def solucion(distancia):
        return Mock(distance=Mock(return_value=distancia))

    def test_detecta_un_valor_envuelto(self):
        evaluador = Mock(penalised_cost=Mock(return_value=-1_454_967_296))
        self.assertTrue(piloto._violacion_desborde(evaluador, [self.solucion(100)]))

    def test_no_dispara_con_costos_penalizados_normales(self):
        evaluador = Mock(penalised_cost=Mock(side_effect=[100, 5000]))
        self.assertFalse(piloto._violacion_desborde(evaluador, [self.solucion(100), self.solucion(90)]))

    def test_dispara_con_la_aritmetica_real_de_pyvrp(self):
        data = piloto._problem_data(self.inst)
        todo = piloto.Solution(data, [list(range(1, 11))])
        self.assertFalse(piloto._violacion_desborde(piloto.CostEvaluator(20, 0), [todo]))
        # Penalización por exceso que envuelve los 32 bits: es el defecto que la guardia debe ver.
        evaluador = piloto.CostEvaluator((2 ** 31) // todo.excess_load() + 1, 0)
        self.assertLess(evaluador.penalised_cost(todo), todo.distance())
        self.assertTrue(piloto._violacion_desborde(evaluador, [todo]))

    def test_la_corrida_registra_penalizacion_maxima_y_no_marca_desborde(self):
        _, _, _, d, _ = piloto.solve_hgs(self.inst, "hgs", 7, opciones(iterations=120), CONFIG,
                                         perf_counter(), math.inf)
        self.assertFalse(d["desborde_detectado"])
        self.assertIsNone(d["iteracion_desborde"])
        self.assertGreaterEqual(d["penalizacion_max"], 1)
        self.assertGreaterEqual(d["penalizacion_max"], CONFIG["penalty"]["init_capacity_penalty"] // 4)

    def test_la_corrida_marca_el_desborde_cada_50_iteraciones_y_sigue(self):
        llamadas = []

        def falso(evaluador, soluciones):
            llamadas.append(len(soluciones))
            return True

        with patch.object(piloto, "_violacion_desborde", side_effect=falso):
            _, iteraciones, _, d, estado = piloto.solve_hgs(
                self.inst, "hgs", 7, opciones(iterations=120), CONFIG, perf_counter(), math.inf)
        self.assertTrue(d["desborde_detectado"])
        self.assertEqual(d["iteracion_desborde"], 50)
        self.assertEqual(len(llamadas), 2)  # iteraciones 50 y 100
        self.assertEqual(iteraciones, 120)  # sigue corriendo
        self.assertEqual(estado, "terminada")
        # Revisión 3.5: evento de población con origen nativa, su instante y su t_cert.
        evento = d["aritmetica_32b"]["poblacion"]["evento"]
        self.assertIsNotNone(d["segundos_desborde"])
        self.assertEqual(evento["origen"], "nativa")
        self.assertEqual(evento["iteracion"], 50)
        self.assertEqual(evento["segundos"], d["segundos_desborde"])
        self.assertEqual(evento["t_cert"], d["inicio_hgs_s"])  # ninguna revisión limpia antes (P <= P_abs)
        self.assertEqual(d["aritmetica_32b"]["t_cert"], d["inicio_hgs_s"])
        self.assertEqual(d["aritmetica_32b"]["poblacion"]["revisiones_nativas"], 2)

    def test_vigia_exacta_ve_el_doble_envolvimiento(self):
        inst = instancia_euclidea([(0, 0), (3, 4), (6, 8)], [0, 3, 3], 2, 1)
        data = piloto._problem_data(inst)
        solucion = piloto.Solution(data, [[1, 2]])
        self.assertEqual(solucion.excess_load(), 4)
        evaluador = piloto.CostEvaluator(2 ** 30, 0)
        self.assertEqual(evaluador.penalised_cost(solucion), solucion.distance())  # 2**30 × 4 = 2**32 envuelve a 0
        self.assertFalse(piloto._violacion_desborde(evaluador, [solucion]))  # la revisión nativa no lo ve
        self.assertGreater(piloto._q_max([solucion], 2 ** 30), 1)  # la exacta sí
        self.assertEqual(piloto._penalizacion_critica([solucion]), (TOPE - solucion.distance()) // 4)

    def test_con_la_regla_la_aritmetica_real_no_envuelve(self):
        inst = instancia_ml()
        capturado = {}
        real = piloto.GeneticAlgorithm

        def espia(*args):
            capturado["iniciales"] = list(args[6])
            return real(*args)

        with patch.object(piloto, "penalizacion_calibrada", return_value=1000), \
                patch.object(piloto, "GeneticAlgorithm", side_effect=espia):
            _, iteraciones, _, d, estado = piloto.solve_hgs(inst, "hgs+cal", 7, opciones(iterations=120), CONFIG,
                                                            perf_counter(), math.inf)
        iniciales = capturado["iniciales"]
        self.assertTrue(any(costo_exacto(s, 1000) > TOPE for s in iniciales))
        # Sin la regla: las clases de PyVRP, sobre las mismas soluciones, envuelven.
        gestor = piloto.PenaltyManager(piloto.PenaltyParams(**{**CONFIG["penalty"], "init_capacity_penalty": 1000}))
        poblacion = piloto.Population(piloto.broken_pairs_distance,
                                      params=piloto.PopulationParams(**CONFIG["population"]))
        for solucion in iniciales:
            poblacion.add(solucion, gestor.get_cost_evaluator())
        self.assertTrue(piloto._violacion_desborde(gestor.get_cost_evaluator(), list(poblacion)))
        # Con la regla: R1 actúa en el alta y la población nunca envuelve.
        self.assertEqual((estado, iteraciones), ("terminada", 120))
        a = d["aritmetica_32b"]
        primera = a["r1"]["primera"]
        self.assertEqual((primera["origen"], primera["iteracion"], primera["pedida"]), ("alta", 0, 1000))
        self.assertLess(primera["aplicada"], 1000)
        self.assertEqual(primera["t_cert"], d["inicio_hgs_s"])
        self.assertEqual(a["t_activacion"], d["inicio_hgs_s"])
        self.assertFalse(d["desborde_detectado"])
        self.assertIsNone(a["poblacion"]["evento"])
        self.assertIsNone(d["segundos_desborde"])
        self.assertLessEqual(a["q_max"]["poblacion"][0], 1)
        self.assertGreater(a["poblacion"]["revisiones_exactas"], 0)
        self.assertEqual(a["penalizacion"]["cambios"][0][0], 0)
        self.assertEqual(a["penalizacion"]["cambios"][0][2], 1000)
        self.assertEqual(a["penalizacion"]["max_pedida"], 1000)
        self.assertGreater(a["q_max"]["inyeccion_normal"], 1)  # diagnóstico: con P0 = 1000 las iniciales envolverían

    def test_revision_reforzada_de_semillas_es_diagnostico(self):
        # Sustituye a test_revisa_las_semillas_reparadas_con_el_evaluador_reforzado: el GA nunca calcula el costo de
        # las semillas con el evaluador reforzado, así que esa revisión deja de ser un evento (revisión 3.5).
        booster, inicial = CONFIG["penalty"]["repair_booster"], CONFIG["penalty"]["init_capacity_penalty"]
        real = piloto.GeneticAlgorithm
        for metodo in ("hgs", "km1-hgs"):
            with self.subTest(metodo=metodo):
                capturado, vistos = {}, []

                def espia(*args):
                    capturado["iniciales"] = list(args[6])
                    return real(*args)

                def falso(evaluador, soluciones):
                    vistos.append(evaluador)
                    return True

                with patch.object(semillas, "asignar", side_effect=Reparacion.todo_junto), \
                        patch.object(piloto, "GeneticAlgorithm", side_effect=espia), \
                        patch.object(piloto, "_violacion_desborde", side_effect=falso):
                    _, _, _, d, _ = piloto.solve_hgs(self.inst, metodo, 7, opciones(iterations=10), CONFIG,
                                                     perf_counter(), math.inf)
                iniciales = capturado["iniciales"]
                self.assertEqual(len(iniciales), 25)
                q = d["aritmetica_32b"]["q_max"]
                self.assertEqual(q["inyeccion_reforzada"], max(costo_exacto(s, inicial * booster) for s in iniciales)
                                 / TOPE)
                self.assertEqual(q["inyeccion_normal"], max(costo_exacto(s, inicial) for s in iniciales) / TOPE)
                self.assertEqual(vistos, [])  # nada llama a la guardia nativa antes del GA
                self.assertFalse(d["desborde_detectado"])
                self.assertIsNone(d["iteracion_desborde"])

    def test_registro_32b_en_todas_las_salidas(self):
        for metodo in ("hgs", "km1-hgs", "km8-hgs", "rs8-hgs", "nn1-hgs", "cw1-hgs", "km8-hgs+cal"):
            for nombre, args in (("terminada", opciones(iterations=120)),
                                 ("presupuesto_en_inicializacion", opciones(iterations=None, seconds=1e-9))):
                with self.subTest(metodo=metodo, salida=nombre):
                    fila = piloto.run_case(self.inst, metodo, 7, args, CONFIG)
                    self.assertEqual(fila["estado"], nombre)
                    comprobar_registro_32b(self, fila)


class ProgresoHgs(unittest.TestCase):
    """I3 (auditoría previa a G2): la iteración en cada evento de la traza y una muestra de progreso por intervalo de
    PASO_PROGRESO_S, con segundo, iteración, penalización vigente y soluciones factibles e infactibles."""

    def setUp(self):
        hilos = threadpool_limits(limits=1)
        hilos.__enter__()
        self.addCleanup(hilos.__exit__, None, None, None)
        self.inst = instancia_aleatoria(n=30, semilla=3, capacidad=40, holgura=1.2)

    def correr(self, metodo, segundos=1.3):
        return piloto.run_case(self.inst, metodo, 7, opciones(iterations=None, seconds=segundos), CONFIG)

    def test_iteracion_en_cada_evento_de_la_traza(self):
        for metodo in ("hgs", "km8-hgs", "rs8-hgs", "nn1-hgs"):
            with self.subTest(metodo=metodo):
                fila = self.correr(metodo)
                d = fila["detalle"]
                eventos = d["mejor_factible"]
                self.assertTrue(eventos)
                iteraciones = [e["iteracion"] for e in eventos]
                self.assertTrue(all(type(i) is int for i in iteraciones))
                self.assertEqual(iteraciones, sorted(iteraciones))  # no decreciente
                for evento in eventos:  # semillas y mejor inicial (antes del GA): 0; durante el GA: la iteración
                    if evento["segundos"] < d["inicio_hgs_s"]:
                        self.assertEqual(evento["iteracion"], 0)
                    else:
                        self.assertGreaterEqual(evento["iteracion"], 1)
                self.assertLessEqual(iteraciones[-1], fila["iteraciones"])
                if any(s["factible"] for s in d["semillas"]):
                    self.assertEqual(iteraciones[0], 0)
                    self.assertAlmostEqual(eventos[0]["segundos"], d["segundos_preparacion"], places=9)

    def test_muestras_de_progreso(self):
        paso = piloto.PASO_PROGRESO_S
        self.assertEqual(paso, 0.25)
        for metodo in ("hgs", "km8-hgs"):
            with self.subTest(metodo=metodo):
                fila = self.correr(metodo)
                d = fila["detalle"]
                progreso = d["progreso"]
                self.assertGreaterEqual(len(progreso), 4)
                for muestra in progreso:
                    self.assertEqual(len(muestra), 5)
                    self.assertIs(type(muestra[0]), float)
                    self.assertTrue(all(type(x) is int for x in muestra[1:]))
                    self.assertTrue(1 <= muestra[2] <= 1000)
                    self.assertGreaterEqual(min(muestra[3], muestra[4]), 0)
                    self.assertGreaterEqual(muestra[3] + muestra[4], 1)
                segundos = [m[0] for m in progreso]
                self.assertTrue(all(a < b for a, b in zip(segundos, segundos[1:])))  # crecientes
                # Una muestra por intervalo [m·paso, (m + 1)·paso): la primera llamada del criterio de parada de cada
                # intervalo del reloj de la traza, así que hay una justo en cada punto de control (múltiplos de paso).
                celdas = [math.floor(s / paso) for s in segundos]
                self.assertTrue(all(a < b for a, b in zip(celdas, celdas[1:])))
                self.assertGreaterEqual(segundos[0] + 1e-6, d["inicio_hgs_s"])
                self.assertEqual(progreso[0][1], 0)  # la primera muestra es la llamada 0
                iteraciones = [m[1] for m in progreso]
                self.assertEqual(iteraciones, sorted(iteraciones))
                self.assertLessEqual(iteraciones[-1], fila["iteraciones"])
                self.assertGreaterEqual(celdas[-1], math.floor((fila["segundos"] - 2 * paso) / paso))
                self.assertEqual(json.loads(json.dumps(progreso)), progreso)

    def test_no_cambia_la_trayectoria(self):
        # La traza, las rutas y las iteraciones de una corrida por iteraciones no dependen del muestreo.
        con = piloto.run_case(self.inst, "km8-hgs", 7, opciones(iterations=60), CONFIG)
        with patch.object(piloto, "PASO_PROGRESO_S", 1e9):
            sin = piloto.run_case(self.inst, "km8-hgs", 7, opciones(iterations=60), CONFIG)
        self.assertEqual([(e["costo"], e["iteracion"]) for e in con["detalle"]["mejor_factible"]],
                         [(e["costo"], e["iteracion"]) for e in sin["detalle"]["mejor_factible"]])
        self.assertEqual((con["rutas"], con["iteraciones"]), (sin["rutas"], sin["iteraciones"]))
        self.assertEqual(len(sin["detalle"]["progreso"]), 1)  # solo la llamada 0


class CostoEvalPorEvento(unittest.TestCase):
    """R1 (auditoría previa a G2): ``costo_eval`` en cada evento de la traza con rutas, fuera del tiempo medido."""

    def setUp(self):
        hilos = threadpool_limits(limits=1)
        hilos.__enter__()
        self.addCleanup(hilos.__exit__, None, None, None)

    def comprobar(self, inst, fila, distinta_de_la_entera):
        eventos = fila["detalle"]["mejor_factible"]
        self.assertTrue(eventos)
        for evento in eventos:
            esperado = inst.eval_cost(evento["rutas"])
            self.assertIs(type(evento["costo_eval"]), float)
            self.assertLessEqual(abs(evento["costo_eval"] - esperado), 1e-9 * max(1.0, abs(esperado)))
            if distinta_de_la_entera:
                self.assertNotEqual(evento["costo_eval"], float(evento["costo"]))
            else:
                self.assertEqual(evento["costo_eval"], float(evento["costo"]))
        if fila["factible"]:
            self.assertEqual(eventos[-1]["costo_eval"], fila["costo_eval"])

    def test_olist_sintetica_con_matriz_float(self):
        rng = np.random.default_rng(5)
        coords = np.vstack([[50, 50], rng.integers(0, 100, (12, 2))]).astype(float)
        d = cdist(coords, coords) * 0.037
        d[0, 1:] *= 1.1  # asimetría
        np.fill_diagonal(d, 0)
        inst = piloto.Instance("esc", coords, np.r_[0, np.ones(12, dtype=np.int64)], 4, 12,
                               np.rint(100 * d).astype(np.int64), None, eval_distances=d, scale=100, testbed="olist")
        for metodo, semilla in (("hgs", 7), ("km1-hgs", 7), ("rs8-hgs", 7), ("clarke-wright-dirigido", None)):
            with self.subTest(metodo=metodo):
                self.comprobar(inst, piloto.run_case(inst, metodo, semilla, opciones(iterations=30), CONFIG), True)

    def test_cvrplib(self):
        manifiesto = json.loads((piloto.DATA / "procedencia.json").read_text(encoding="utf-8"))
        inst = piloto.load_instance("X-n120-k6", {r["file"]: r["sha256"] for r in manifiesto["archivos"]})
        for metodo, semilla in (("hgs", 101), ("clarke-wright", None)):
            with self.subTest(metodo=metodo):
                self.comprobar(inst, piloto.run_case(inst, metodo, semilla, opciones(iterations=30), CONFIG), False)

    def test_cualquier_metodo_y_eventos_sin_rutas(self):
        inst = instancia_aleatoria(n=10, semilla=4, capacidad=12, holgura=1.3)
        rutas = semillas.semilla_ahorros(inst)
        costo = inst.check(rutas)[0]
        detalle = {"mejor_factible": [{"segundos": 0.1, "costo": costo + 5},
                                      {"segundos": 0.2, "costo": costo, "rutas": rutas}]}
        with patch.object(piloto, "solve_acs", return_value=(rutas, 1, 0.0, detalle, "terminada")):
            fila = piloto.run_case(inst, "acs", 11, opciones(), CONFIG, acs_bridge=Mock())
        eventos = fila["detalle"]["mejor_factible"]
        self.assertNotIn("costo_eval", eventos[0])
        self.assertEqual(eventos[1]["costo_eval"], inst.eval_cost(rutas))
        self.assertEqual(fila["costo_eval"], eventos[1]["costo_eval"])


class BrechasConEscala(unittest.TestCase):
    """brecha_pct (matriz entera, scale 100) y brecha_eval_pct (matriz float) en filas Olist."""

    def test_escala_100(self):
        rng = np.random.default_rng(5)
        coords = np.vstack([[50, 50], rng.integers(0, 100, (8, 2))]).astype(float)
        d = cdist(coords, coords) * 0.037
        d[0, 1:] *= 1.1  # asimetría
        np.fill_diagonal(d, 0)
        escalada = np.rint(100 * d).astype(np.int64)
        base = piloto.Instance("esc", coords, np.r_[0, np.ones(8, dtype=np.int64)], 4, 8, escalada, None,
                               eval_distances=d, scale=100, testbed="olist")
        rutas = semillas.semilla_ahorros(base, ajustar_flota=False)
        base.reference = 0.9 * base.eval_cost(rutas)
        fila = piloto.run_case(base, "clarke-wright-dirigido", None, opciones(), CONFIG)
        self.assertTrue(fila["factible"])
        self.assertEqual(fila["brecha_pct"], round(100 * (fila["costo"] / (100 * base.reference) - 1), 6))
        self.assertEqual(fila["brecha_eval_pct"], round(base.gap_pct(rutas), 6))
        self.assertAlmostEqual(fila["brecha_pct"], fila["brecha_eval_pct"], delta=0.5)
        self.assertGreater(fila["brecha_pct"], 5.0)
        self.assertEqual(fila["testbed"], "olist")


if __name__ == "__main__":
    unittest.main()

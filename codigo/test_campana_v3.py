"""Pruebas del ejecutor de campañas v3 (C2). Instancias sintéticas diminutas y límites por iteraciones."""
from contextlib import redirect_stderr, redirect_stdout
import copy
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import inspect
import io
import itertools
import json
import math
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import numpy as np

import campana_v3
import piloto
from test_v3_nucleo import CONFIG, instancia_aleatoria, opciones, registro_32b_sin_eventos

ARMAS_TEST = ["hgs", "km8-hgs", "km1-hgs+cal", "nn1-hgs", "clarke-wright-dirigido"]


def crear_npz(carpeta, n_instancias=3, nodos=9, semilla=11, escala=1.0):
    """Estrato Olist sintético (partición de prueba) con matrices asimétricas y mejor conocido válido."""
    rng = np.random.default_rng(semilla)
    ids = np.arange(n_instancias, dtype=np.int64)
    matrices = (rng.integers(50, 500, (n_instancias, nodos, nodos)) * escala).astype(np.float32)
    for m in matrices:
        np.fill_diagonal(m, 0)
    posiciones = rng.uniform(0, 100, (n_instancias, nodos, 2))
    demandas = np.tile(np.r_[0, np.full(nodos - 1, 2)].astype(np.int64), (n_instancias, 1))
    capacidades = np.full(n_instancias, 8, dtype=np.int64)
    rutas = [[1, 2, 3, 4], [5, 6, 7, 8]]
    plano = [0, 1, 2, 3, 4, 0, 5, 6, 7, 8, 0]
    costos = []
    for m in matrices:
        d = m.astype(np.float64)
        costos.append(sum(d[a, b] for r in rutas for a, b in zip([0, *r], [*r, 0])))
    ruta = Path(carpeta) / f"olist-sp-{nodos}-test.npz"
    np.savez(ruta, ids=ids, positions=posiciones, distance_matrix=matrices, demands=demandas,
             capacities=capacidades, bk_costs=np.asarray(costos), bk_vehicles=np.full(n_instancias, 2),
             bk_tours_flat=np.tile(np.asarray(plano, dtype=np.int64), n_instancias),
             bk_tours_offsets=np.arange(n_instancias + 1, dtype=np.int64) * len(plano))
    return ruta


def config_olist(npz, ids="0-2", **extra):
    return {"banco": "olist", "estratos": [{"npz": str(npz), "ids": ids}], "brazos": ARMAS_TEST,
            "workers": 2, "iteraciones": 5, "calentamiento": False, "semilla_orden": 7,
            "puntos_control": [1, 6, 20], **extra}


class FalsoProceso:
    def __init__(self, codigo):
        self.codigo = codigo

    def poll(self):
        return self.codigo


class PrecondicionesAlPreparar(unittest.TestCase):
    """Corrección del 01/12/2026: `preparar` comprueba las precondiciones de 32 bits (cargas_ok e intra_ruta_ok) de cada
    instancia del plan, para que una instancia que no las cumple falle antes de lanzar y no a mitad de una campaña."""

    def preparar(self, tmp, npz):
        ruta = Path(tmp) / "config.json"
        ruta.write_text(json.dumps(config_olist(npz)), encoding="utf-8")
        return campana_v3.preparar("olist", Path(tmp) / "camp", ruta)

    def test_una_instancia_que_no_las_cumple_detiene_la_preparacion(self):
        with TemporaryDirectory() as tmp:
            npz = crear_npz(tmp, escala=1e7)          # arcos de 5e8 a 5e9: 100 × arco no cabe en 32 bits
            with self.assertRaisesRegex(ValueError, "32 bits no certificable"):
                self.preparar(tmp, npz)
            self.assertFalse((Path(tmp) / "camp" / "PLAN_V3.json").exists())

    def test_se_comprueban_todas_con_el_booster_de_la_configuracion(self):
        with TemporaryDirectory() as tmp:
            with patch.object(piloto, "_constantes_32b", wraps=piloto._constantes_32b) as espia:
                self.preparar(tmp, crear_npz(tmp))
        self.assertEqual(sorted(c.args[0].name for c in espia.call_args_list),
                         [f"olist-sp-9-test-{i:03d}" for i in range(3)])
        self.assertEqual({c.args[1] for c in espia.call_args_list}, {CONFIG["penalty"]["repair_booster"]})


class PlanDeterminista(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.npz = crear_npz(cls.tmp.name)
        cls.config = config_olist(cls.npz)

    def preparar(self, nombre, config=None):
        ruta_config = Path(self.tmp.name) / f"{nombre}.json"
        ruta_config.write_text(json.dumps(config or self.config), encoding="utf-8")
        return campana_v3.preparar("olist", Path(self.tmp.name) / nombre, ruta_config)

    def test_misma_configuracion_mismo_hash_y_mismos_ordenes(self):
        plan_a, hash_a = self.preparar("a")
        plan_b, hash_b = self.preparar("b")
        self.assertEqual(hash_a, hash_b)
        self.assertEqual(plan_a, plan_b)
        self.assertEqual(plan_a["schema_version"], 3)
        self.assertEqual(plan_a["version_protocolo"], "v3")
        ids = [b["id"] for b in plan_a["bloques"]]
        self.assertEqual(sorted(ids), sorted(f"olist-sp-9-test-{i:03d}__s{100000 + i}" for i in range(3)))
        self.assertEqual([b["indice"] for b in plan_a["bloques"]], [0, 1, 2])
        for bloque in plan_a["bloques"]:
            self.assertEqual(sorted(bloque["brazos"]), sorted(ARMAS_TEST))
        for clave in ("codigo", "datos", "configuracion"):
            self.assertTrue(plan_a["hashes"][clave])
        self.assertIn("entorno", plan_a)

    def test_orden_depende_de_semilla_orden(self):
        plan_a, hash_a = self.preparar("o1")
        plan_c, hash_c = self.preparar("o2", {**self.config, "semilla_orden": 8})
        self.assertNotEqual(hash_a, hash_c)
        firma = lambda plan: [(b["id"], b["brazos"]) for b in plan["bloques"]]
        self.assertNotEqual(firma(plan_a), firma(plan_c))
        self.assertEqual(sorted(b["id"] for b in plan_a["bloques"]), sorted(b["id"] for b in plan_c["bloques"]))

    def test_olist_una_replica_con_semilla_100000_mas_id(self):
        plan, _ = self.preparar("r")
        self.assertEqual({k: v for k, v in plan["replicas"].items()},
                         {f"olist-sp-9-test-{i:03d}": [100000 + i] for i in range(3)})
        for bloque in plan["bloques"]:
            self.assertIn("clarke-wright-dirigido", bloque["brazos"])

    def test_cvrplib_deterministas_solo_en_primera_replica(self):
        ruta = Path(self.tmp.name) / "cvrplib.json"
        ruta.write_text(json.dumps({"instancias": ["A-n32-k5"], "replicas": [201, 202, 203],
                                    "brazos": ["hgs", "clarke-wright"], "semilla_orden": 3}), encoding="utf-8")
        plan, _ = campana_v3.preparar("cvrplib", Path(self.tmp.name) / "cv", ruta)
        con_cw = [b["semilla"] for b in plan["bloques"] if "clarke-wright" in b["brazos"]]
        self.assertEqual(con_cw, [201])
        self.assertEqual(sorted(b["semilla"] for b in plan["bloques"]), [201, 202, 203])
        self.assertEqual(plan["puntos_control"], [2, 8, 20])

    def test_rechaza_brazo_desconocido_y_banco_distinto(self):
        with self.assertRaises(ValueError):
            campana_v3.construir_plan("olist", {**self.config, "brazos": ["hgs", "kmeans-hgs"]})
        with self.assertRaises(ValueError):
            campana_v3.construir_plan("cvrplib", self.config)
        with self.assertRaises(ValueError):
            campana_v3.construir_plan("olist", {**self.config, "brazos": ["clarke-wright"]})

    def test_los_hashes_de_codigo_cubren_las_fuentes_y_excluyen_el_build(self):
        codigo = campana_v3.hashes_codigo()
        self.assertIn("piloto.py", codigo)
        self.assertIn("campana_v3.py", codigo)
        self.assertIn("fuentes/PyVRP/configs/cvrp.toml", codigo)
        self.assertFalse([k for k in codigo if "/build/" in k or k.endswith(".pyc")])


class EjecucionReal(unittest.TestCase):
    """2 bloques diminutos, 2 workers, HGS real con límite de iteraciones."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        npz = crear_npz(cls.tmp.name)
        config = Path(cls.tmp.name) / "config.json"
        config.write_text(json.dumps(config_olist(npz, ids="0-1")), encoding="utf-8")
        cls.root = Path(cls.tmp.name) / "campana"
        cls.plan, cls.sha = campana_v3.preparar("olist", cls.root, config)
        cls.resumen = campana_v3.ejecutar(cls.root, verificar_codigo=False, sondeo_s=0.1)

    def test_ambos_bloques_terminan_con_recibo(self):
        self.assertEqual(self.resumen["publicados"], 2)
        self.assertEqual(self.resumen["fallidos"], [])
        for bloque in self.plan["bloques"]:
            final = self.root / "bloques" / bloque["id"] / "final"
            recibo = json.loads((final / "READY.json").read_text(encoding="utf-8"))
            self.assertEqual(recibo["plan_sha256"], self.sha)
            self.assertEqual(set(recibo["archivos_sha256"]), {"soluciones.jsonl", "bloque.json"})
            filas = campana_v3.leer_filas(final / "soluciones.jsonl")
            self.assertEqual([f["metodo"] for f in filas], bloque["brazos"])
            for fila in filas:
                self.assertEqual(fila["bloque"], bloque["id"])
                self.assertEqual(fila["semilla_replica"], bloque["semilla"])
                self.assertIn(fila["worker"], (0, 1))
                self.assertEqual(fila["testbed"], "olist")
                self.assertIn("rutas", fila)
            datos = json.loads((final / "bloque.json").read_text(encoding="utf-8"))
            self.assertEqual(datos["plan_sha256"], self.sha)
            self.assertIn("hostname", datos)
            self.assertEqual(set(datos["iteraciones_por_segundo"]), set(bloque["brazos"]))
            self.assertFalse((self.root / "bloques" / bloque["id"] / "intento-1").exists())

    def test_workers_distintos(self):
        workers = {campana_v3.leer_filas(self.root / "bloques" / b["id"] / "final" / "soluciones.jsonl")[0]["worker"]
                   for b in self.plan["bloques"]}
        self.assertEqual(workers, {0, 1})

    def test_verificar_estado_y_exportar(self):
        informe = campana_v3.verificar(self.root, codigo=False)
        self.assertTrue(informe["ok"], informe["errores"])
        self.assertTrue(informe["completa"])
        situacion = campana_v3.estado(self.root)
        self.assertEqual((situacion["bloques_publicados"], situacion["bloques_pendientes"]), (2, 0))
        resultado = campana_v3.exportar(self.root)
        with ZipFile(resultado["zip"]) as paquete:
            nombres = set(paquete.namelist())
        self.assertIn("PLAN_V3.json", nombres)
        self.assertIn("verificacion.json", nombres)
        for bloque in self.plan["bloques"]:
            self.assertIn(f"bloques/{bloque['id']}/final/soluciones.jsonl", nombres)
        lateral = Path(resultado["zip"] + ".sha256").read_text(encoding="utf-8")
        self.assertTrue(lateral.startswith(resultado["sha256"]))

    def test_reanudacion_salta_bloques_con_recibo(self):
        lanzamientos = []

        def lanzador(*args):
            lanzamientos.append(args)
            return FalsoProceso(1)

        resumen = campana_v3.ejecutar(self.root, lanzador=lanzador, verificar_codigo=False, sondeo_s=0.01)
        self.assertEqual(lanzamientos, [])
        self.assertEqual(resumen["lanzados"], 0)
        self.assertEqual(resumen["publicados"], 2)

    def test_alterar_soluciones_publicadas_hace_fallar_verificar(self):
        with TemporaryDirectory() as tmp:
            copia = Path(tmp) / "copia"
            shutil.copytree(self.root, copia)
            ruta = copia / "bloques" / self.plan["bloques"][0]["id"] / "final" / "soluciones.jsonl"
            ruta.write_text(ruta.read_text(encoding="utf-8") + " ", encoding="utf-8")
            informe = campana_v3.verificar(copia, codigo=False)
            self.assertFalse(informe["ok"])
            self.assertTrue(any("alterado" in e for e in informe["errores"]), informe["errores"])
            with self.assertRaises(ValueError):
                campana_v3.exportar(copia)

    def test_alterar_costo_y_recalcular_el_hash_lo_detecta_la_revalidacion(self):
        with TemporaryDirectory() as tmp:
            copia = Path(tmp) / "copia"
            shutil.copytree(self.root, copia)
            final = copia / "bloques" / self.plan["bloques"][0]["id"] / "final"
            filas = campana_v3.leer_filas(final / "soluciones.jsonl")
            filas[0]["costo"] += 1
            (final / "soluciones.jsonl").write_text("".join(json.dumps(f) + "\n" for f in filas), encoding="utf-8")
            recibo = json.loads((final / "READY.json").read_text(encoding="utf-8"))
            recibo["archivos_sha256"]["soluciones.jsonl"] = campana_v3.sha_archivo(final / "soluciones.jsonl")
            (final / "READY.json").write_text(json.dumps(recibo), encoding="utf-8")
            self.assertFalse(campana_v3.verificar(copia, codigo=False)["ok"])
            self.assertTrue(campana_v3.verificar(copia, codigo=False, profundo=False)["ok"])

    def test_datos_modificados_invalidan_el_plan(self):
        with TemporaryDirectory() as tmp:
            copia = Path(tmp) / "copia"
            shutil.copytree(self.root, copia)
            plan = json.loads((copia / "PLAN_V3.json").read_text(encoding="utf-8"))
            clave = next(iter(plan["hashes"]["datos"]))
            plan["hashes"]["datos"][clave] = "0" * 64
            (copia / "PLAN_V3.json").write_text(json.dumps(plan), encoding="utf-8")
            informe = campana_v3.verificar(copia, codigo=False, profundo=False)
            self.assertFalse(informe["ok"])


class ReintentosYValidacion(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.npz = crear_npz(cls.tmp.name)

    def preparar(self, nombre, ids="0"):
        config = Path(self.tmp.name) / f"{nombre}.json"
        config.write_text(json.dumps(config_olist(self.npz, ids=ids, brazos=["hgs", "km1-hgs"], workers=1)),
                          encoding="utf-8")
        return campana_v3.preparar("olist", Path(self.tmp.name) / nombre, config)

    def test_bloque_fallido_se_reintenta_dos_veces_y_registra_errores(self):
        plan, _ = self.preparar("fallo")
        root = Path(self.tmp.name) / "fallo"
        llamadas = []

        def lanzador(root_, sha, bloque, intento, worker):
            llamadas.append(intento)
            (root_ / "bloques" / bloque["id"] / f"intento-{intento}").mkdir(parents=True)
            return FalsoProceso(1)

        resumen = campana_v3.ejecutar(root, lanzador=lanzador, verificar_codigo=False, sondeo_s=0.01)
        self.assertEqual(llamadas, [1, 2, 3])
        self.assertEqual(resumen["fallidos"], [plan["bloques"][0]["id"]])
        errores = campana_v3.leer_filas(root / "errores.jsonl")
        self.assertEqual([e["intento"] for e in errores], [1, 2, 3])
        self.assertEqual(campana_v3.estado(root)["errores_registrados"], {plan["bloques"][0]["id"]: 3})

    def test_reintento_exitoso_publica_el_bloque(self):
        plan, sha = self.preparar("reintento")
        root = Path(self.tmp.name) / "reintento"
        llamadas = []

        def lanzador(root_, sha_, bloque, intento, worker):
            llamadas.append(intento)
            (root_ / "bloques" / bloque["id"]).mkdir(parents=True, exist_ok=True)
            if len(llamadas) < 2:
                (root_ / "bloques" / bloque["id"] / f"intento-{intento}").mkdir()
                return FalsoProceso(1)
            with patch.dict(os.environ):
                campana_v3.ejecutar_bloque(root_, bloque["id"], intento, worker, sha_)
            return FalsoProceso(0)

        resumen = campana_v3.ejecutar(root, lanzador=lanzador, verificar_codigo=False, sondeo_s=0.01)
        self.assertEqual(llamadas, [1, 2])
        self.assertEqual(resumen["publicados"], 1)
        self.assertEqual(len(campana_v3.leer_filas(root / "errores.jsonl")), 1)
        self.assertTrue(campana_v3.verificar(root, codigo=False)["ok"])

    def filas_validas(self):
        instancia = instancia_aleatoria(n=10, semilla=4, capacidad=12, holgura=1.3)
        bloque = {"id": "sint__s7", "instancia": instancia.name, "semilla": 7,
                  "brazos": ["hgs", "km8-hgs", "nn1-hgs", "clarke-wright-dirigido"]}
        filas = []
        for brazo in bloque["brazos"]:
            fila = piloto.run_case(instancia, brazo, None if brazo.startswith("clarke") else 7, opciones(), CONFIG)
            fila.update(bloque=bloque["id"], semilla_replica=7, worker=0)
            filas.append(json.loads(json.dumps(fila)))
        return instancia, bloque, filas

    def test_validacion_acepta_un_bloque_correcto(self):
        instancia, bloque, filas = self.filas_validas()
        self.assertEqual(campana_v3.validar_filas(instancia, bloque, filas), [])

    def test_brazo_hgs_sembrado_sin_semilla_inyectada_falla(self):
        instancia, bloque, filas = self.filas_validas()
        fila = next(f for f in filas if f["metodo"] == "km8-hgs")
        fila["detalle"]["semilla_inyectada"] = False
        problemas = campana_v3.validar_filas(instancia, bloque, filas)
        self.assertTrue(any("fidelidad" in p for p in problemas), problemas)

    def test_validacion_detecta_brazo_faltante_costo_y_traza_alterados(self):
        instancia, bloque, filas = self.filas_validas()
        self.assertTrue(any("falta el brazo" in p for p in campana_v3.validar_filas(instancia, bloque, filas[1:])))
        malas = copy.deepcopy(filas)
        malas[0]["costo"] += 1
        self.assertTrue(any("costo" in p for p in campana_v3.validar_filas(instancia, bloque, malas)))
        malas = copy.deepcopy(filas)
        evento = next(e for f in malas for e in f["detalle"].get("mejor_factible", []) if e.get("rutas"))
        evento["costo"] += 1
        self.assertTrue(any("traza" in p for p in campana_v3.validar_filas(instancia, bloque, malas)))
        malas = copy.deepcopy(filas)
        malas[0]["rutas"] = [[1]]
        self.assertTrue(campana_v3.validar_filas(instancia, bloque, malas))


class EjecutorDeCalibracionFalso:
    """Ejecutor falso de `calibrar`: cada llamada es una ronda de P = len(indices) procesos simultáneos y devuelve el
    diccionario de `_ejecutor_subprocesos`. Las primeras ``n`` rondas de P = 1 son la línea base inicial y las siguientes,
    la final (a la que se aplica ``deriva``)."""

    def __init__(self, n, perdidas=None, base=None, deriva=None, ac=None, ocupacion=None):
        self.n, self.llamadas, self.pasadas_p1 = n, [], 0
        self.perdidas = perdidas or {}
        self.base = base or (lambda i: 100.0)
        self.deriva = deriva or (lambda i: 0.0)
        self.ac = ac or (lambda ronda, p: 1)
        self.ocupacion = ocupacion or (lambda ronda, p: p / campana_v3._procesadores_logicos())

    def __call__(self, indices, segundos):
        ronda, p = len(self.llamadas), len(indices)
        self.llamadas.append((list(indices), segundos))
        final = p == 1 and self.pasadas_p1 >= self.n
        self.pasadas_p1 += p == 1
        procesos = []
        for i in indices:
            ips = self.base(i) * (1 - self.perdidas.get(p, 0.0)) * (1 + (self.deriva(i) if final else 0.0))
            procesos.append({"instancia": f"inst-{i}", "iteraciones": round(ips * segundos), "segundos": float(segundos),
                             "ips": ips, "cpu_s": 0.99 * segundos, "inicio_utc": "2026-11-24T00:00:00+00:00",
                             "fin_utc": "2026-11-24T00:00:10+00:00"})
        return {"procesos": procesos, "ocupacion_sistema": self.ocupacion(ronda, p), "ac_inicio": self.ac(ronda, p),
                "ac_fin": self.ac(ronda, p), "inicio_utc": "2026-11-24T00:00:00+00:00",
                "fin_utc": "2026-11-24T00:00:10+00:00"}


class Calibracion(unittest.TestCase):
    @staticmethod
    def preparar(tmp, n_instancias=3):
        npz = crear_npz(tmp, n_instancias=n_instancias)
        config = Path(tmp) / "c.json"
        config.write_text(json.dumps(config_olist(npz, ids=f"0-{n_instancias - 1}")), encoding="utf-8")
        campana_v3.preparar("olist", Path(tmp) / "camp", config)
        return Path(tmp) / "camp"

    def test_elige_el_p_maximo_con_perdida_de_10_por_ciento_o_menos(self):
        perdidas = {2: 0.02, 3: 0.05, 4: 0.09, 5: 0.12, 6: 0.20}
        with TemporaryDirectory() as tmp:
            root = self.preparar(tmp)
            ejecutor = EjecutorDeCalibracionFalso(3, perdidas)
            resultado = campana_v3.calibrar(root, max_workers=6, segundos=10, ejecutor=ejecutor)
            self.assertEqual(resultado["P_elegido"], 4)
            # R14: el tope P <= 5 recorta la rejilla pedida y queda registrado.
            self.assertEqual([n["P"] for n in resultado["niveles"]], [1, 2, 3, 4, 5])
            self.assertEqual((resultado["max_workers_solicitado"], resultado["tope_P"], resultado["max_workers"]),
                             (6, 5, 5))
            self.assertAlmostEqual(resultado["niveles"][4]["perdida_media"], 0.12)
            self.assertTrue(all(s == 10 for _, s in ejecutor.llamadas))
            guardado = json.loads((root / "calibracion.json").read_text(encoding="utf-8"))
            self.assertEqual(guardado["P_elegido"], 4)
            self.assertEqual(len(guardado["instancias"]), 3)
            self.assertTrue(guardado["coherente"], guardado["motivos_incoherencia"])
            self.assertEqual(guardado["umbrales_d3"], campana_v3.umbrales_d3())

    def test_regla_monotona_se_detiene_en_el_primer_fallo(self):
        perdidas = {2: 0.02, 3: 0.12, 4: 0.08, 5: 0.09}  # el maximo literal daria P = 5
        with TemporaryDirectory() as tmp:
            root = self.preparar(tmp)
            resultado = campana_v3.calibrar(root, max_workers=5, segundos=1,
                                            ejecutor=EjecutorDeCalibracionFalso(3, perdidas))
            self.assertEqual(resultado["P_elegido"], 2)
            self.assertEqual(resultado["regla"], "monotona_media_10pct")
            for nivel in resultado["niveles"]:
                self.assertIn("perdida_media", nivel)
                self.assertIn("perdida_max", nivel)
            guardado = json.loads((Path(tmp) / "camp" / "calibracion.json").read_text(encoding="utf-8"))
            self.assertEqual(guardado["regla"], "monotona_media_10pct")
            self.assertEqual(guardado["P_elegido"], 2)

    def test_regla_pura(self):
        niveles = [{"P": 1, "perdida_media": 0.0}, {"P": 2, "perdida_media": 0.10},
                   {"P": 3, "perdida_media": 0.1001}]
        self.assertEqual(campana_v3.elegir_p(niveles), 2)
        self.assertEqual(campana_v3.elegir_p([{"P": 1, "perdida_media": 0.5}]), 1)
        no_monotona = [{"P": 1, "perdida_media": 0.0}, {"P": 2, "perdida_media": 0.02},
                       {"P": 3, "perdida_media": 0.12}, {"P": 4, "perdida_media": 0.08}]
        self.assertEqual(campana_v3.elegir_p(no_monotona), 2)

    # I6 (auditoría previa a G2): calibración robusta y registrada.

    def test_cada_p_cubre_las_instancias_en_rondas_y_usa_la_base_de_cada_una(self):
        with TemporaryDirectory() as tmp:
            root = self.preparar(tmp, n_instancias=12)
            ejecutor = EjecutorDeCalibracionFalso(6, {p: 0.03 * p for p in range(2, 6)}, base=lambda i: 100.0 + 10 * i)
            resultado = campana_v3.calibrar(root, max_workers=5, segundos=1, ejecutor=ejecutor)
        llamadas = [indices for indices, _ in ejecutor.llamadas]
        base = [[0], [2], [4], [6], [8], [10]]
        self.assertEqual(llamadas[:6], base)
        self.assertEqual(llamadas[6:9], [[0, 2], [4, 6], [8, 10]])
        self.assertEqual(llamadas[9:11], [[0, 2, 4], [6, 8, 10]])
        self.assertEqual(llamadas[11:13], [[0, 2, 4, 6], [8, 10, 0, 2]])
        self.assertEqual(llamadas[13:15], [[0, 2, 4, 6, 8], [10, 0, 2, 4, 6]])
        self.assertEqual(llamadas[15:], base)   # la línea base se repite al final
        for nivel in resultado["niveles"][1:]:
            with self.subTest(P=nivel["P"]):
                self.assertEqual(len(nivel["rondas"]), math.ceil(6 / nivel["P"]))
                self.assertEqual(set(nivel["indices"]), {0, 2, 4, 6, 8, 10})   # cubre las 6 instancias
                self.assertAlmostEqual(nivel["perdida_media"], 0.03 * nivel["P"])
                self.assertAlmostEqual(nivel["perdida_max"], 0.03 * nivel["P"])
        self.assertEqual(resultado["indices_plan"], [0, 2, 4, 6, 8, 10])

    def test_registra_cada_proceso_y_cada_ronda(self):
        with TemporaryDirectory() as tmp:
            root = self.preparar(tmp)
            resultado = campana_v3.calibrar(root, max_workers=3, segundos=2, ejecutor=EjecutorDeCalibracionFalso(3))
        rondas = [r for nivel in resultado["niveles"] for r in nivel["rondas"]] + resultado["base_final"]["rondas"]
        self.assertEqual([r["P"] for r in rondas], [1, 1, 1, 2, 2, 3, 1, 1, 1])
        for ronda in rondas:
            self.assertLessEqual({"P", "indices", "procesos", "ocupacion_sistema", "ac_inicio", "ac_fin", "inicio_utc",
                                  "fin_utc", "umbral_ocupacion"}, set(ronda))
            self.assertEqual(len(ronda["procesos"]), ronda["P"])
            for proceso in ronda["procesos"]:
                self.assertLessEqual({"instancia", "iteraciones", "segundos", "cpu_s", "inicio_utc", "fin_utc", "ips"},
                                     set(proceso))
            self.assertAlmostEqual(ronda["umbral_ocupacion"], (ronda["P"] + 1.5) / campana_v3._procesadores_logicos())

    def test_linea_base_final_y_coherencia(self):
        derivas = [0.01, -0.02, 0.03, -0.08, 0.10, 0.0]   # mediana de |deriva| = 0,025
        with TemporaryDirectory() as tmp:
            root = self.preparar(tmp, n_instancias=6)
            ejecutor = EjecutorDeCalibracionFalso(6, base=lambda i: 50.0 + i, deriva=lambda i: derivas[i])
            resultado = campana_v3.calibrar(root, max_workers=2, segundos=1, ejecutor=ejecutor)
            self.assertEqual(resultado["ips_base_P1"], [50.0 + i for i in range(6)])
            for valor, i in zip(resultado["ips_base_final"], range(6)):
                self.assertAlmostEqual(valor, (50.0 + i) * (1 + derivas[i]))
            self.assertAlmostEqual(resultado["coherencia"], 0.025)
            self.assertEqual((resultado["coherente"], resultado["motivos_incoherencia"]), (True, []))
            ejecutor = EjecutorDeCalibracionFalso(6, deriva=lambda i: 0.06 if i % 2 else -0.06)
            resultado = campana_v3.calibrar(root, max_workers=2, segundos=1, ejecutor=ejecutor)
            self.assertAlmostEqual(resultado["coherencia"], 0.06)
            self.assertFalse(resultado["coherente"])
            self.assertTrue(any("línea base" in m for m in resultado["motivos_incoherencia"]))
            self.assertEqual(resultado["P_elegido"], 2)   # P se calcula igual; repetir o abortar lo decide el orquestador

    def test_coherente_exige_corriente_y_ocupacion(self):
        n = campana_v3._procesadores_logicos()
        casos = {   # rondas: 0 a 2, base inicial; 3 y 4, P = 2; 5, P = 3; 6 a 8, base final
            "batería en una ronda": {"ac": lambda ronda, p: 0 if ronda == 7 else 1},
            "corriente desconocida": {"ac": lambda ronda, p: None if ronda == 2 else 1},
            "carga ajena": {"ocupacion": lambda ronda, p: (p + 2.0) / n if ronda == 4 else p / n},
            "ocupación desconocida": {"ocupacion": lambda ronda, p: None if ronda == 0 else p / n},
        }
        with TemporaryDirectory() as tmp:
            root = self.preparar(tmp)
            en_el_umbral = campana_v3.calibrar(root, max_workers=3, segundos=1, ejecutor=EjecutorDeCalibracionFalso(
                3, ocupacion=lambda ronda, p: (p + 1.5) / n))
            self.assertTrue(en_el_umbral["coherente"], en_el_umbral["motivos_incoherencia"])
            for nombre, extra in casos.items():
                with self.subTest(nombre):
                    resultado = campana_v3.calibrar(root, max_workers=3, segundos=1,
                                                    ejecutor=EjecutorDeCalibracionFalso(3, **extra))
                    self.assertFalse(resultado["coherente"])
                    self.assertEqual(len(resultado["motivos_incoherencia"]), 1, resultado["motivos_incoherencia"])

    def test_archiva_las_calibraciones_previas_sin_borrarlas(self):
        with TemporaryDirectory() as tmp:
            root = self.preparar(tmp)
            primera, segunda, tercera = (campana_v3.calibrar(root, max_workers=2, segundos=1,
                                                             ejecutor=EjecutorDeCalibracionFalso(3)) for _ in range(3))
            archivadas = sorted(p.name for p in root.glob("calibracion-*.json"))
            self.assertEqual(len(archivadas), 2)
            self.assertEqual(json.loads((root / archivadas[0]).read_text(encoding="utf-8")), primera)
            self.assertEqual(json.loads((root / archivadas[1]).read_text(encoding="utf-8")), segunda)
            self.assertEqual(json.loads((root / "calibracion.json").read_text(encoding="utf-8")), tercera)
        self.assertEqual((primera["intento"], primera["archivadas"]), (1, []))
        self.assertEqual((segunda["intento"], segunda["archivadas"]), (2, archivadas[:1]))
        self.assertEqual((tercera["intento"], tercera["archivadas"]), (3, archivadas))

    def test_tope_de_p_y_valores_por_defecto(self):
        self.assertEqual(campana_v3.TOPE_P, 5)
        self.assertEqual(inspect.signature(campana_v3.calibrar).parameters["max_workers"].default, 5)
        with patch.object(campana_v3, "calibrar", return_value={"P_elegido": 3, "coherente": True,
                                                                "motivos_incoherencia": []}) as calibrar, \
                redirect_stdout(io.StringIO()):
            campana_v3.main(["calibrar", "--root", "x"])
        self.assertEqual(calibrar.call_args.args[1:], (5, 10))

    def test_el_ejecutor_de_subprocesos_mide_cada_ronda(self):
        class Proceso:
            def __init__(self, comando, **kwargs):
                self.indice = int(comando[comando.index("--indice") + 1])
                Path(comando[comando.index("--listo") + 1]).write_text("listo", encoding="utf-8")
                self.returncode = None

            def poll(self):
                return self.returncode

            def communicate(self):
                self.returncode = 0
                return json.dumps({"instancia": f"inst-{self.indice}", "iteraciones": 50, "segundos": 1.0, "ips": 50.0,
                                   "cpu_s": 0.98, "inicio_utc": "a", "fin_utc": "b"}) + "\n", ""

            def kill(self):
                self.returncode = -9

        tiempos = iter([(0.0, 0.0, 0.0), (6.0, 10.0, 2.0)])   # 6 s inactivos de 12 s de procesador
        energias = iter([{"ac": 1, "bateria_pct": 90, "ahorro": 0}, {"ac": 0, "bateria_pct": 89, "ahorro": 0}])
        with TemporaryDirectory() as tmp:
            root, _, _, _ = _plan_un_bloque(tmp, "ejecutor")
            ejecutor = campana_v3._ejecutor_subprocesos(root, energia=lambda: next(energias), tiempos=lambda: next(tiempos))
            with patch.object(campana_v3.subprocess, "Popen", side_effect=Proceso):
                ronda = ejecutor([0, 0], 1)
            temporales = list((root / "calibracion_tmp").glob("*")) if (root / "calibracion_tmp").is_dir() else []
        self.assertEqual([p["instancia"] for p in ronda["procesos"]], ["inst-0", "inst-0"])
        self.assertEqual((ronda["ac_inicio"], ronda["ac_fin"]), (1, 0))
        self.assertAlmostEqual(ronda["ocupacion_sistema"], 0.5)
        self.assertTrue(ronda["inicio_utc"] <= ronda["fin_utc"])
        self.assertEqual(temporales, [])

    def test_el_proceso_de_calibracion_imprime_cpu_y_horas(self):
        with TemporaryDirectory() as tmp:
            root, _, _, _ = _plan_un_bloque(tmp, "proceso")
            listo, ir = Path(tmp) / "listo", Path(tmp) / "ir"
            ir.write_text("go", encoding="utf-8")
            salida = io.StringIO()
            with patch.dict(os.environ), redirect_stdout(salida), \
                    patch("piloto.run_case", return_value={"iteraciones": 120, "segundos": 2.0}):
                campana_v3.proceso_calibracion(root, 0, 2.0, str(listo), str(ir))
            dato = json.loads(salida.getvalue().strip().splitlines()[-1])
            self.assertTrue(listo.is_file())
        self.assertEqual(set(dato), {"instancia", "iteraciones", "segundos", "ips", "cpu_s", "inicio_utc", "fin_utc"})
        self.assertEqual((dato["iteraciones"], dato["segundos"], dato["ips"]), (120, 2.0, 60.0))
        self.assertGreaterEqual(dato["cpu_s"], 0)
        self.assertLessEqual(datetime.fromisoformat(dato["inicio_utc"]), datetime.fromisoformat(dato["fin_utc"]))


# ---------------------------------------------------------------------------
# Revisión fase C/D: pruebas que fallan si se quita cada defensa del ejecutor
# ---------------------------------------------------------------------------

import subprocess
import sys


class ProcesoVivo:
    """Proceso falso que nunca termina hasta que lo terminan."""

    def __init__(self):
        self.codigo = None
        self.terminado = False

    def poll(self):
        return self.codigo

    def terminar(self):
        self.terminado = True
        self.codigo = -9


def _plan_un_bloque(carpeta, nombre, brazos=("hgs", "km1-hgs"), ids="0", **extra):
    npz = crear_npz(carpeta)
    config = Path(carpeta) / f"{nombre}.json"
    config.write_text(json.dumps(config_olist(npz, ids=ids, brazos=list(brazos), workers=1, **extra)), encoding="utf-8")
    plan, sha = campana_v3.preparar("olist", Path(carpeta) / nombre, config)
    return Path(carpeta) / nombre, plan, sha, npz


class FidelidadYValidacionCompleta(ReintentosYValidacion):
    def test_dosis_equivocada_invalida_el_bloque(self):
        instancia, bloque, filas = self.filas_validas()
        fila = next(f for f in filas if f["metodo"] == "km8-hgs")
        fila["detalle"]["n_semillas_inyectadas"] = 7
        problemas = campana_v3.validar_filas(instancia, bloque, filas)
        self.assertTrue(any("fidelidad" in p for p in problemas), problemas)

    def test_hgs_v3_exige_segundos_semillas_y_desborde_detectado(self):
        for clave in ("segundos_semillas", "desborde_detectado"):
            for brazo in ("hgs", "km8-hgs"):
                instancia, bloque, filas = self.filas_validas()
                fila = next(f for f in filas if f["metodo"] == brazo)
                del fila["detalle"][clave]
                problemas = campana_v3.validar_filas(instancia, bloque, filas)
                self.assertTrue(any(clave in p and brazo in p for p in problemas), (clave, brazo, problemas))

    def test_hgs_sembrado_debe_correr_en_modo_anytime(self):
        instancia, bloque, filas = self.filas_validas()
        fila = next(f for f in filas if f["metodo"] == "km8-hgs")
        fila["detalle"]["modo_inicializacion_hgs"] = "acotado"
        self.assertTrue(any("modo_inicializacion_hgs" in p for p in campana_v3.validar_filas(instancia, bloque, filas)))

    def test_modo_de_penalizacion_debe_corresponder_al_sufijo_cal(self):
        instancia, bloque, filas = self.filas_validas()
        fila = next(f for f in filas if f["metodo"] == "km8-hgs")
        fila["detalle"]["modo_penalizacion"] = "calibrada"
        self.assertTrue(any("modo_penalizacion" in p for p in campana_v3.validar_filas(instancia, bloque, filas)))

    def test_primer_evento_de_hgs_sembrado_es_la_mejor_semilla_factible(self):
        instancia, bloque, filas = self.filas_validas()
        fila = next(f for f in filas if f["metodo"] == "km8-hgs")
        self.assertTrue(any(s.get("factible") for s in fila["detalle"]["semillas"]), "fixture sin semilla factible")
        fila["detalle"]["segundos_preparacion"] += 1.0
        self.assertTrue(any("primer evento" in p for p in campana_v3.validar_filas(instancia, bloque, filas)))

    def test_rs8_se_valida_como_hgs_sembrado_de_dosis_8(self):
        # C1 (revisión 3.4): el control RS8 pasa por las mismas comprobaciones de fidelidad que KM8, DB8 y RC8.
        instancia = instancia_aleatoria(n=10, semilla=4, capacidad=12, holgura=1.3)
        bloque = {"id": "sint__s7", "instancia": instancia.name, "semilla": 7, "brazos": ["hgs", "rs8-hgs"]}
        filas = []
        for brazo in bloque["brazos"]:
            fila = piloto.run_case(instancia, brazo, 7, opciones(), CONFIG)
            fila.update(bloque=bloque["id"], semilla_replica=7, worker=0)
            filas.append(json.loads(json.dumps(fila)))
        self.assertEqual(campana_v3.validar_filas(instancia, bloque, filas), [])
        rs8 = next(f for f in filas if f["metodo"] == "rs8-hgs")
        self.assertEqual(rs8["detalle"]["n_semillas_inyectadas"], 8)
        self.assertTrue(any(s["factible"] for s in rs8["detalle"]["semillas"]), "fixture sin semilla factible")
        for campo, cambio, problema in (("n_semillas_inyectadas", lambda v: 7, "fidelidad"),
                                        ("segundos_preparacion", lambda v: v + 1.0, "primer evento")):
            with self.subTest(campo=campo):
                malas = copy.deepcopy(filas)
                detalle = next(f for f in malas if f["metodo"] == "rs8-hgs")["detalle"]
                detalle[campo] = cambio(detalle[campo])
                problemas = campana_v3.validar_filas(instancia, bloque, malas)
                self.assertTrue(any(problema in p and "rs8-hgs" in p for p in problemas), problemas)

    def acs(self):
        instancia, bloque, filas = self.filas_validas()
        base = next(f for f in filas if f["metodo"] == "hgs")
        acs = copy.deepcopy(base)
        acs["metodo"] = "km1-acs"
        primer = acs["detalle"]["mejor_factible"][0]
        acs["detalle"].update(semillas=[{"factible": True, "costo_int": primer["costo"], "camino": "cercano",
                                         "segundos": 0.01}],
                              semilla_inyectada=True, n_semillas_inyectadas=1, segundos_semillas=0.01,
                              segundos_preparacion=primer["segundos"],
                              # Revisión 3.5: el registro de 32 bits de ACS sembrado, con la función común de prueba.
                              aritmetica_32b=registro_32b_sin_eventos(instancia, acs=True))
        bloque = {**bloque, "brazos": ["hgs", "km1-acs"]}
        return instancia, bloque, [base, acs]

    def test_acs_con_semilla_factible_debe_inyectarla(self):
        instancia, bloque, filas = self.acs()
        self.assertEqual(campana_v3.validar_filas(instancia, bloque, filas), [])
        filas[1]["detalle"]["semilla_inyectada"] = False
        self.assertTrue(any("ACS" in p and "inyect" in p for p in campana_v3.validar_filas(instancia, bloque, filas)))

    def test_acs_inyectado_debe_empezar_con_el_costo_de_la_semilla(self):
        instancia, bloque, filas = self.acs()
        filas[1]["detalle"]["semillas"][0]["costo_int"] += 5
        self.assertTrue(any("ACS" in p for p in campana_v3.validar_filas(instancia, bloque, filas)))

    def test_acs_sin_semilla_factible_no_es_error_y_se_registra(self):
        instancia, bloque, filas = self.acs()
        filas[1]["detalle"].update(semillas=[{"factible": False, "costo_int": 99, "camino": "desborde", "segundos": 0.01}],
                                   semilla_inyectada=False, n_semillas_inyectadas=0, motivo="semilla_infactible")
        self.assertEqual(campana_v3.validar_filas(instancia, bloque, filas), [])
        resumen = campana_v3.resumen_inyeccion(filas)
        self.assertEqual(resumen, {"km1-acs": {"inyectada": False, "semilla_factible": False, "camino": "desborde"}})
        agregado = campana_v3.agregar_inyeccion([("sp-500", resumen), ("sp-500", {"km1-acs": {
            "inyectada": True, "semilla_factible": True, "camino": "cercano"}})])
        self.assertEqual(agregado["sp-500"]["km1-acs"], {"n": 2, "inyectadas": 1, "tasa": 0.5})


class DefensasDelTrabajador(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)

    def test_datos_alterados_detienen_el_bloque_antes_de_correr(self):
        with TemporaryDirectory() as tmp:
            root, plan, sha, npz = _plan_un_bloque(tmp, "datos")
            contenido = Path(npz).read_bytes()
            Path(npz).write_bytes(contenido + b"x")
            with patch("piloto.run_case") as corrida:
                with self.assertRaises(ValueError):
                    campana_v3.ejecutar_bloque(root, plan["bloques"][0]["id"], 1, 0, sha)
                corrida.assert_not_called()

    def test_codigo_de_ejecucion_alterado_detiene_el_bloque(self):
        with TemporaryDirectory() as tmp:
            root, plan, sha, _ = _plan_un_bloque(tmp, "codigo")
            plan["hashes"]["codigo"]["piloto.py"] = "0" * 64
            (root / "PLAN_V3.json").write_text(json.dumps(plan), encoding="utf-8")
            with patch("piloto.run_case") as corrida:
                with self.assertRaises(ValueError) as contexto:
                    campana_v3.ejecutar_bloque(root, plan["bloques"][0]["id"], 1, 0)
                self.assertIn("piloto.py", str(contexto.exception))
                corrida.assert_not_called()

    def test_entorno_distinto_del_registrado_detiene_el_bloque(self):
        with TemporaryDirectory() as tmp:
            root, plan, sha, _ = _plan_un_bloque(tmp, "entorno")
            plan["entorno"]["paquetes"]["numpy"] = "0.0.1"
            (root / "PLAN_V3.json").write_text(json.dumps(plan), encoding="utf-8")
            with patch("piloto.run_case") as corrida:
                with self.assertRaises(ValueError) as contexto:
                    campana_v3.ejecutar_bloque(root, plan["bloques"][0]["id"], 1, 0)
                self.assertIn("numpy", str(contexto.exception))
                corrida.assert_not_called()

    def test_el_trabajador_fija_un_hilo_numerico(self):
        class Parada(Exception):
            pass

        capturado = {}

        def interceptar(*args, **kwargs):
            capturado.update({k: os.environ.get(k) for k in campana_v3.HILOS_ENV})
            raise Parada()

        with TemporaryDirectory() as tmp:
            root, plan, sha, _ = _plan_un_bloque(tmp, "hilos")
            with patch.dict(os.environ):
                for clave in campana_v3.HILOS_ENV:
                    os.environ[clave] = "8"
                with patch("piloto.run_case", side_effect=interceptar):
                    with self.assertRaises(Parada):
                        campana_v3.ejecutar_bloque(root, plan["bloques"][0]["id"], 1, 0, sha)
        self.assertEqual(capturado, {k: "1" for k in campana_v3.HILOS_ENV})

    def test_los_dos_alcances_de_hash_estan_separados(self):
        ejecucion = campana_v3.hashes_codigo()
        for requerido in ("piloto.py", "semillas.py", "olist_datos.py", "acs_bridge.py", "campana_v3.py",
                          "campana_ampliada.py", "fuentes/PyVRP/configs/cvrp.toml"):
            self.assertIn(requerido, ejecucion)
        self.assertNotIn("analizar_v3.py", ejecucion)
        self.assertFalse([k for k in ejecucion if k.startswith("test_") or "/test_" in k])
        self.assertTrue([k for k in ejecucion if k.startswith("fuentes/VeRyPy/")])
        self.assertTrue([k for k in ejecucion if k.startswith("fuentes/ACS-original/")])
        self.assertEqual(set(campana_v3.hashes_analisis()), {"analizar_v3.py"})
        with TemporaryDirectory() as tmp:
            root, plan, sha, _ = _plan_un_bloque(tmp, "alcances")
            self.assertEqual(set(plan["hashes"]["analisis"]), {"analizar_v3.py"})

    def test_cambiar_el_analisis_no_bloquea_la_verificacion(self):
        with TemporaryDirectory() as tmp:
            root, plan, sha, _ = _plan_un_bloque(tmp, "analisis")
            plan["hashes"]["analisis"]["analizar_v3.py"] = "0" * 64
            (root / "PLAN_V3.json").write_text(json.dumps(plan), encoding="utf-8")
            informe = campana_v3.verificar(root, codigo=True, profundo=False)
            self.assertTrue(informe["ok"], informe["errores"])
            self.assertTrue(informe["avisos"])

    def test_la_familia_primaria_declarada_pasa_al_plan(self):
        with TemporaryDirectory() as tmp:
            familia = [{"estrato": "sp-9", "tratamiento": "km1-hgs", "control": "hgs"}]
            root, plan, _, _ = _plan_un_bloque(tmp, "familia", familia_primaria=familia)
            self.assertEqual(plan["familia_primaria"], familia)
            with self.assertRaises(ValueError):
                _plan_un_bloque(tmp, "familia_mala", familia_primaria=[{"estrato": "sp-9"}])


class ControlDeHuerfanos(unittest.TestCase):
    def test_proceso_vivo(self):
        self.assertTrue(campana_v3.proceso_vivo(os.getpid()))
        hijo = subprocess.Popen([sys.executable, "-c", "pass"])
        hijo.wait()
        self.assertFalse(campana_v3.proceso_vivo(hijo.pid))

    def test_trabajador_sale_si_el_controlador_murio(self):
        hijo = subprocess.Popen([sys.executable, "-c", "pass"])
        hijo.wait()
        with TemporaryDirectory() as tmp:
            root, plan, sha, _ = _plan_un_bloque(tmp, "padre")
            bloque = plan["bloques"][0]
            with patch("piloto.run_case") as corrida:
                with self.assertRaises(campana_v3.ControladorAusente):
                    campana_v3.ejecutar_bloque(root, bloque["id"], 1, 0, sha, padre_pid=hijo.pid)
                corrida.assert_not_called()
            self.assertFalse((root / "bloques" / bloque["id"] / "final").exists())

    def test_trabajador_comprueba_al_controlador_entre_brazos(self):
        with TemporaryDirectory() as tmp:
            root, plan, sha, _ = _plan_un_bloque(tmp, "entre_brazos")
            bloque = plan["bloques"][0]
            real = piloto.run_case
            with patch.object(campana_v3, "proceso_vivo", side_effect=[True, True, False, False]),                     patch("piloto.run_case", side_effect=real) as corrida:
                with self.assertRaises(campana_v3.ControladorAusente):
                    campana_v3.ejecutar_bloque(root, bloque["id"], 1, 0, sha, padre_pid=12345)
                # Solo el primer brazo alcanzó a correr. I4: la sonda de trabajo fijo (A-n32-k5) no es un brazo.
                brazos = [c for c in corrida.call_args_list if c.args[0].name != campana_v3.INSTANCIA_SONDA]
                self.assertEqual(len(brazos), 1)
            self.assertFalse((root / "bloques" / bloque["id"] / "final").exists())

    def preparar_huerfano(self, tmp):
        root, plan, sha, _ = _plan_un_bloque(tmp, "huerfano")
        vivo = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
        self.addCleanup(lambda: (vivo.kill(), vivo.wait()))
        (root / "pids").mkdir()
        (root / "pids" / "worker-0.json").write_text(
            json.dumps({"pid": vivo.pid, "bloque": plan["bloques"][0]["id"], "controlador": 1}), encoding="utf-8")
        return root, vivo

    def test_se_niega_a_arrancar_con_trabajadores_vivos_de_otro_controlador(self):
        with TemporaryDirectory() as tmp:
            root, vivo = self.preparar_huerfano(tmp)
            llamadas = []
            with self.assertRaises(RuntimeError) as contexto:
                campana_v3.ejecutar(root, lanzador=lambda *a: llamadas.append(a), verificar_codigo=False, sondeo_s=0.01)
            self.assertIn(str(vivo.pid), str(contexto.exception))
            self.assertEqual(llamadas, [])
            self.assertIsNone(vivo.poll())

    def test_puede_terminar_a_los_huerfanos_de_forma_explicita(self):
        with TemporaryDirectory() as tmp:
            root, vivo = self.preparar_huerfano(tmp)
            campana_v3.ejecutar(root, lanzador=lambda *a: FalsoProceso(1), verificar_codigo=False, sondeo_s=0.01,
                                terminar_huerfanos=True)
            vivo.wait(timeout=10)
            self.assertIsNotNone(vivo.poll())

    def test_bloque_que_excede_su_plazo_se_mata_y_se_reintenta(self):
        with TemporaryDirectory() as tmp:
            root, plan, _, _ = _plan_un_bloque(tmp, "plazo")
            procesos = []

            def lanzador(*args):
                procesos.append(ProcesoVivo())
                return procesos[-1]

            with patch.object(campana_v3, "plazo_bloque", return_value=0.05):
                resumen = campana_v3.ejecutar(root, lanzador=lanzador, verificar_codigo=False, sondeo_s=0.01)
            self.assertEqual(len(procesos), 3)
            self.assertTrue(all(p.terminado for p in procesos))
            self.assertEqual(resumen["fallidos"], [plan["bloques"][0]["id"]])
            errores = campana_v3.leer_filas(root / "errores.jsonl")
            self.assertTrue(all("plazo" in e["mensaje"] for e in errores))

    def test_el_plazo_es_brazos_por_presupuesto_por_1_5_mas_60(self):
        with TemporaryDirectory() as tmp:
            root, plan, _, _ = _plan_un_bloque(tmp, "plazo2", presupuesto_s=20)
            self.assertAlmostEqual(campana_v3.plazo_bloque(plan, plan["bloques"][0]), 2 * 20 * 1.5 + 60)

    def test_una_excepcion_del_controlador_termina_a_los_trabajadores(self):
        with TemporaryDirectory() as tmp:
            root, plan, _, _ = _plan_un_bloque(tmp, "excepcion")
            procesos = []

            def lanzador(*args):
                procesos.append(ProcesoVivo())
                return procesos[-1]

            with patch.object(campana_v3.time, "sleep", side_effect=KeyboardInterrupt):
                with self.assertRaises(KeyboardInterrupt):
                    campana_v3.ejecutar(root, lanzador=lanzador, verificar_codigo=False, sondeo_s=0.01)
            self.assertTrue(procesos and all(p.terminado for p in procesos))
            self.assertFalse(list((root / "pids").glob("*.json")))

    def test_bloque_final_con_recibo_valido_cuenta_como_exito_aunque_el_proceso_falle(self):
        with TemporaryDirectory() as tmp:
            root, plan, sha, _ = _plan_un_bloque(tmp, "duplicado")

            def lanzador(root_, sha_, bloque, intento, worker):
                (root_ / "bloques" / bloque["id"]).mkdir(parents=True, exist_ok=True)
                with patch.dict(os.environ):
                    campana_v3.ejecutar_bloque(root_, bloque["id"], intento, worker, sha_)
                return FalsoProceso(1)

            resumen = campana_v3.ejecutar(root, lanzador=lanzador, verificar_codigo=False, sondeo_s=0.01)
            self.assertEqual((resumen["publicados"], resumen["fallidos"]), (1, []))


class CalibracionConPlanGrande(unittest.TestCase):
    def test_se_miden_las_mismas_instancias_que_se_registran(self):
        with TemporaryDirectory() as tmp:
            npz = crear_npz(tmp, n_instancias=12)
            config = Path(tmp) / "c.json"
            config.write_text(json.dumps(config_olist(npz, ids="0-11")), encoding="utf-8")
            campana_v3.preparar("olist", Path(tmp) / "camp", config)
            ejecutor = EjecutorDeCalibracionFalso(6)
            resultado = campana_v3.calibrar(Path(tmp) / "camp", max_workers=3, segundos=1, ejecutor=ejecutor)
            llamadas = [indices for indices, _ in ejecutor.llamadas]
            plan = json.loads((Path(tmp) / "camp" / "PLAN_V3.json").read_text(encoding="utf-8"))
            nombres = [campana_v3._nombre(s) for s in plan["instancias"]]
            self.assertEqual(llamadas[:6], [[0], [2], [4], [6], [8], [10]])
            # I6: cada P cubre las 6 instancias medidas, en rondas de P procesos, y la línea base se repite al final.
            self.assertEqual(llamadas[6:9], [[0, 2], [4, 6], [8, 10]])
            self.assertEqual(llamadas[9:11], [[0, 2, 4], [6, 8, 10]])
            self.assertEqual(llamadas[11:], [[0], [2], [4], [6], [8], [10]])
            self.assertEqual(resultado["instancias"], [nombres[i] for i in (0, 2, 4, 6, 8, 10)])
            self.assertEqual(resultado["indices_plan"], [0, 2, 4, 6, 8, 10])

    def test_la_barrera_vencida_es_un_error(self):
        class Colgado:
            returncode = None

            def poll(self):
                return None

            def kill(self):
                self.returncode = -9

            def communicate(self):
                return "", ""

        with TemporaryDirectory() as tmp:
            root, plan, _, _ = _plan_un_bloque(tmp, "barrera")
            ejecutor = campana_v3._ejecutor_subprocesos(root, limite_barrera_s=0.2)
            with patch.object(campana_v3.subprocess, "Popen", return_value=Colgado()):
                with self.assertRaises(RuntimeError):
                    ejecutor([0], 1)


class BloqueDeEjecucionRegistraEntorno(unittest.TestCase):
    def test_bloque_json_registra_codigo_y_entorno(self):
        with TemporaryDirectory() as tmp:
            root, plan, sha, _ = _plan_un_bloque(tmp, "registro")
            with patch.dict(os.environ):
                campana_v3.ejecutar_bloque(root, plan["bloques"][0]["id"], 1, 0, sha)
            datos = json.loads((root / "bloques" / plan["bloques"][0]["id"] / "final" / "bloque.json").read_text(encoding="utf-8"))
            self.assertEqual(datos["codigo_sha256"], plan["hashes"]["codigo"])
            self.assertEqual(datos["entorno"]["paquetes"], plan["entorno"]["paquetes"])
            self.assertIn("inyeccion_acs", datos)


class EntornoAmpliado(unittest.TestCase):
    """R11 (auditoría previa a G2): el entorno registra además las distribuciones instaladas, la base de Python, la CPU,
    la RAM y el plan de energía. _verificar_entorno no los compara y un dato que no se puede leer queda en None."""

    NUEVOS = {"distribuciones", "distribuciones_sha256", "python_base", "cpu_nombre", "ram_total_gb", "plan_energia"}

    def test_agrega_los_campos_de_r11(self):
        datos = campana_v3.entorno()
        self.assertLessEqual(self.NUEVOS, set(datos))
        self.assertEqual(campana_v3.CAMPOS_ENTORNO, ("python", "paquetes", "java"))
        self.assertEqual(datos["python_base"], sys.base_prefix)
        lista = datos["distribuciones"]
        self.assertEqual(lista, sorted(lista))
        self.assertTrue(any(nombre.lower().startswith("pyvrp==0.5.0") for nombre in lista), lista)
        self.assertEqual(datos["distribuciones_sha256"], sha256("\n".join(lista).encode("utf-8")).hexdigest())
        if os.name == "nt":
            self.assertIs(type(datos["cpu_nombre"]), str)
            self.assertEqual(datos["cpu_nombre"], datos["cpu_nombre"].strip())
            self.assertTrue(datos["cpu_nombre"])
            self.assertIs(type(datos["ram_total_gb"]), float)
            self.assertGreater(datos["ram_total_gb"], 0.5)
            self.assertRegex(datos["plan_energia"], r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
        self.assertEqual(json.loads(json.dumps(datos)), datos)
        self.assertEqual(campana_v3.entorno(), datos)  # estable: el plan sigue siendo determinista

    def test_distribuciones_sha256_de_la_lista_ordenada_nombre_version(self):
        falsas = [SimpleNamespace(metadata={"Name": "zeta"}, version="2.0"),
                  SimpleNamespace(metadata={"Name": "alfa"}, version="1.5")]
        campana_v3._distribuciones.cache_clear()
        self.addCleanup(campana_v3._distribuciones.cache_clear)
        with patch("importlib.metadata.distributions", return_value=falsas):
            datos = campana_v3.entorno()
        self.assertEqual(datos["distribuciones"], ["alfa==1.5", "zeta==2.0"])
        self.assertEqual(datos["distribuciones_sha256"], sha256(b"alfa==1.5\nzeta==2.0").hexdigest())

    def test_un_dato_que_no_se_puede_leer_queda_en_none(self):
        base = campana_v3.entorno()
        campos = {"_distribuciones": ("distribuciones", "distribuciones_sha256"), "_cpu_nombre": ("cpu_nombre",),
                  "_ram_total_gb": ("ram_total_gb",), "_plan_energia": ("plan_energia",)}
        for funcion, claves in campos.items():
            with self.subTest(funcion), patch.object(campana_v3, funcion, side_effect=OSError("sin acceso")):
                datos = campana_v3.entorno()
                for clave in claves:
                    self.assertIsNone(datos[clave])
                for clave in ("python", "paquetes", "java", "python_base"):
                    self.assertEqual(datos[clave], base[clave])

    def test_verificar_entorno_no_compara_los_campos_nuevos(self):
        distinto = {"distribuciones": [], "distribuciones_sha256": "0" * 64, "python_base": "otra", "cpu_nombre": "otra",
                    "ram_total_gb": 1.0, "plan_energia": "otro"}
        plan = {"entorno": {**campana_v3.entorno(), **distinto}}
        campana_v3._verificar_entorno(plan)  # no lanza
        plan["entorno"]["paquetes"] = {**plan["entorno"]["paquetes"], "numpy": "0.0.1"}
        with self.assertRaisesRegex(ValueError, "numpy"):
            campana_v3._verificar_entorno(plan)


class CalentamientoAcs(unittest.TestCase):
    """I7 (auditoría previa a G2): después del calentamiento con A-n32-k5, cada brazo ACS del bloque corre
    CALENTAMIENTO_ACS_S segundos sobre la instancia del bloque con semilla 0; su fila se descarta y solo se guardan sus
    tiempos."""

    PLAN = {"iteraciones": 5, "presupuesto_s": 20, "eps_factor": 1.0, "brazos": ["hgs", "km1-acs"]}

    @staticmethod
    def corrida_falsa(llamadas):
        def corrida(instancia, brazo, semilla, argumentos, config, puente):
            llamadas.append((instancia, brazo, semilla, argumentos.seconds, argumentos.iterations, argumentos.traza,
                             config, puente))
            return {"metodo": brazo, "semilla": semilla, "segundos": 1.5 + len(llamadas) / 100,
                    "segundos_inicializacion": 0.25, "costo": 123, "rutas": [[1]], "iteraciones": 4,
                    "detalle": {"hormigas_completadas": 40 + len(llamadas), "segundos_semillas": 0.01,
                                "cpu_jvm_s": 1.2, "mejor_factible": [{"costo": 123, "rutas": [[1]]}]}}
        return corrida

    def test_valores_por_defecto(self):
        self.assertEqual(campana_v3.CALENTAMIENTO_ACS_S, 1.5)
        self.assertEqual(campana_v3.SEMILLA_CALENTAMIENTO_ACS, 0)

    def test_cada_brazo_acs_del_bloque_con_semilla_0_y_solo_sus_tiempos(self):
        llamadas = []
        instancia, puente, config = object(), object(), {"config": True}
        brazos = ["hgs", "km1-acs", "clarke-wright-dirigido", "acs", "rc1-acs", "km8-hgs+cal", "db1-acs"]
        with patch("piloto.run_case", side_effect=self.corrida_falsa(llamadas)):
            tiempos = campana_v3._calentar_acs(instancia, brazos, self.PLAN, config, puente, None)
        self.assertEqual([t["brazo"] for t in tiempos], ["km1-acs", "acs", "rc1-acs", "db1-acs"])  # orden del bloque
        self.assertEqual([llamada[1] for llamada in llamadas], ["km1-acs", "acs", "rc1-acs", "db1-acs"])
        for llamada in llamadas:
            self.assertEqual(llamada[:1] + llamada[2:], (instancia, 0, campana_v3.CALENTAMIENTO_ACS_S, None, True,
                                                         config, puente))
        for k, t in enumerate(tiempos, start=1):
            self.assertEqual(t, {"brazo": t["brazo"], "segundos": 1.5 + k / 100, "segundos_inicializacion": 0.25,
                                 "segundos_semillas": 0.01, "hormigas": 40 + k, "cpu_jvm_s": 1.2})

    def test_comprueba_al_controlador_entre_brazos(self):
        llamadas = []
        with patch("piloto.run_case", side_effect=self.corrida_falsa(llamadas)), \
                patch.object(campana_v3, "proceso_vivo", side_effect=[True, False]):
            with self.assertRaises(campana_v3.ControladorAusente):
                campana_v3._calentar_acs(object(), ["acs", "km1-acs"], self.PLAN, {}, object(), 12345)
        self.assertEqual(len(llamadas), 1)

    def test_calentamiento_completo_del_bloque_con_su_reloj(self):
        llamadas = []
        instancia = SimpleNamespace(name="inst")
        bloque = {"brazos": ["km1-acs", "hgs", "acs"]}
        with patch("piloto.run_case", side_effect=self.corrida_falsa(llamadas)), \
                patch.object(campana_v3.time, "perf_counter", side_effect=[10.0, 12.5]):
            calentamiento = campana_v3._calentar(self.PLAN, bloque, instancia, {}, object(), None)
        tibias = campana_v3._brazos_calentamiento(self.PLAN)
        self.assertEqual([(llamada[0].name, llamada[1], llamada[2], llamada[4]) for llamada in llamadas[:len(tibias)]],
                         [("A-n32-k5", brazo, 0, 3) for brazo in tibias])
        self.assertEqual([(llamada[0], llamada[1]) for llamada in llamadas[len(tibias):]],
                         [(instancia, "km1-acs"), (instancia, "acs")])
        self.assertEqual({k: v for k, v in calentamiento.items() if k != "acs"},
                         {"brazos": tibias, "instancia": "A-n32-k5", "iteraciones": 3, "segundos": 2.5,
                          "acs_presupuesto_s": campana_v3.CALENTAMIENTO_ACS_S,
                          "acs_semilla": campana_v3.SEMILLA_CALENTAMIENTO_ACS})
        self.assertEqual([t["brazo"] for t in calentamiento["acs"]], ["km1-acs", "acs"])
        # Sin puente (bloque sin ACS) no hay calentamiento de ACS.
        with patch("piloto.run_case", side_effect=self.corrida_falsa([])):
            sin_acs = campana_v3._calentar(self.PLAN, {"brazos": ["hgs"]}, instancia, {}, None, None)
        self.assertEqual(sin_acs["acs"], [])


try:
    import acs_bridge
    JDK = acs_bridge.jdk_tools()
except RuntimeError:
    JDK = None


@unittest.skipUnless(JDK, "requiere javac y java")
class CalentamientoAcsEnElBloque(unittest.TestCase):
    def test_bloque_con_acs_calienta_cada_brazo_y_guarda_la_metadata_completa(self):
        real = piloto.run_case
        with TemporaryDirectory() as tmp:
            root, plan, sha, _ = _plan_un_bloque(tmp, "acs", brazos=("hgs", "acs", "km1-acs"), calentamiento=True)
            bloque = plan["bloques"][0]
            with patch.dict(os.environ), patch.object(campana_v3, "CALENTAMIENTO_ACS_S", 0.3), \
                    patch("piloto.run_case", side_effect=real) as corrida:
                campana_v3.ejecutar_bloque(root, bloque["id"], 1, 0, sha)
            final = root / "bloques" / bloque["id"] / "final"
            datos = json.loads((final / "bloque.json").read_text(encoding="utf-8"))
            filas = campana_v3.leer_filas(final / "soluciones.jsonl")
        acs = [brazo for brazo in bloque["brazos"] if brazo in piloto.ACS_METHODS]
        calentamiento = datos["calentamiento"]
        self.assertEqual([t["brazo"] for t in calentamiento["acs"]], acs)
        self.assertEqual(calentamiento["acs_presupuesto_s"], 0.3)
        for t in calentamiento["acs"]:
            self.assertEqual(set(t), {"brazo", "segundos", "segundos_inicializacion", "segundos_semillas", "hormigas",
                                      "cpu_jvm_s"})
            self.assertGreater(t["segundos"], 0)
            self.assertIs(type(t["hormigas"]), int)
        self.assertGreaterEqual(calentamiento["segundos"], sum(t["segundos"] for t in calentamiento["acs"]))
        # Las corridas de calentamiento no se escriben: solo los brazos del bloque, con su semilla.
        self.assertEqual([f["metodo"] for f in filas], bloque["brazos"])
        self.assertTrue(all(f["semilla"] == bloque["semilla"] for f in filas))
        tibias = campana_v3._brazos_calentamiento(plan)
        vistas = [(c.args[0].name, c.args[1], c.args[2]) for c in corrida.call_args_list]
        nombre = filas[0]["instancia"]
        sonda = [("A-n32-k5", "hgs", 0)]   # I4: sonda de trabajo fijo después del calentamiento y al final
        self.assertEqual(vistas, [("A-n32-k5", b, 0) for b in tibias] + [(nombre, b, 0) for b in acs] + sonda
                         + [(nombre, b, bloque["semilla"]) for b in bloque["brazos"]] + sonda)
        # R11: la metadata completa del puente.
        for clave in ("implementation", "repository", "commit", "license", "java", "javac", "compilation",
                      "sources_digest", "build_dir", "java_flags", "source_sha256", "preparation_seconds_excluded",
                      "timing", "parameters"):
            self.assertIn(clave, datos["acs"])
        self.assertIn("acs_bridge.py", datos["acs"]["source_sha256"])


# ---------------------------------------------------------------------------
# Ronda final previa a G2 (24/11/2026), lote del corredor de campañas
# ---------------------------------------------------------------------------

def filas_de_prueba(brazos=("hgs", "km8-hgs", "nn1-hgs", "clarke-wright-dirigido")):
    """Bloque sintético corrido con ``piloto.run_case`` (5 iteraciones), como ``ReintentosYValidacion.filas_validas``."""
    instancia = instancia_aleatoria(n=10, semilla=4, capacidad=12, holgura=1.3)
    bloque = {"id": "sint__s7", "instancia": instancia.name, "semilla": 7, "brazos": list(brazos)}
    filas = []
    for brazo in bloque["brazos"]:
        fila = piloto.run_case(instancia, brazo, None if brazo in campana_v3.DETERMINISTAS else 7, opciones(), CONFIG)
        fila.update(bloque=bloque["id"], semilla_replica=7, worker=0)
        filas.append(json.loads(json.dumps(fila)))
    return instancia, bloque, filas


def con_acs_sembrado(instancia, bloque, filas, brazo="km1-acs"):
    """Agrega al bloque una fila de ACS sembrado fabricada desde la de HGS-def, con su registro de 32 bits."""
    acs = copy.deepcopy(next(f for f in filas if f["metodo"] == "hgs"))
    acs["metodo"] = brazo
    primer = acs["detalle"]["mejor_factible"][0]
    acs["detalle"].update(semillas=[{"factible": True, "costo_int": primer["costo"], "camino": "cercano",
                                     "segundos": 0.01}],
                          semilla_inyectada=True, n_semillas_inyectadas=1, segundos_semillas=0.01,
                          segundos_preparacion=primer["segundos"], desborde_detectado=False,
                          iteracion_desborde=None, segundos_desborde=None,
                          aritmetica_32b=registro_32b_sin_eventos(instancia, acs=True))
    return {**bloque, "brazos": [*bloque["brazos"], brazo]}, [*filas, acs]


def _detalle(filas, brazo):
    return next(f for f in filas if f["metodo"] == brazo)["detalle"]


def _primera(tipo, t_cert):
    """Una ``primera`` del registro de 32 bits con las claves de la sección 2.4 (para fabricar eventos coherentes)."""
    comun = {"iteracion": 2, "segundos": 0.001, "t_cert": t_cert}
    if tipo == "srex":
        return {**comun, "penalizacion": 20, "distancia": 100, "exceso": 1, "q": 0.5}
    if tipo == "evento":
        return {**comun, "origen": "exacta", "penalizacion": 20, "distancia": 100, "exceso": 1, "q": 1.5}
    return {**comun, ("origen" if tipo == "r1" else "fase"): "alta" if tipo == "r1" else "ga_normal",
            "pedida": 1000, "aplicada": 900, "q": 1.2}


class RegistroAritmetica32b(unittest.TestCase):
    """Sección 3 de la especificación de la revisión 3.5 (pruebas 26): cada fila HGS de la v3 y de ACS sembrado trae el
    registro de 32 bits completo y coherente; si no, el bloque no se publica (falla cerrada)."""

    @classmethod
    def setUpClass(cls):
        cls.instancia, cls.bloque, cls.filas = filas_de_prueba()

    def problemas(self, filas, bloque=None):
        return campana_v3.validar_filas(self.instancia, bloque or self.bloque, filas)

    def copia(self):
        return copy.deepcopy(self.filas)

    def test_las_claves_exigidas_son_las_del_productor(self):
        self.assertEqual(set(campana_v3.CLAVES_32B_HGS), set(piloto._Registro32b(0.0, {}, 20, 12).datos))
        self.assertEqual(tuple(campana_v3.CLAVES_32B_ACS), tuple(piloto.CLAVES_32B_ACS))
        self.assertEqual(self.problemas(self.copia()), [])

    def test_hgs_v3_exige_registro_32b(self):
        # Amplía test_hgs_v3_exige_segundos_semillas_y_desborde_detectado con el registro y segundos_desborde.
        for clave in ("segundos_semillas", "desborde_detectado", "aritmetica_32b", "segundos_desborde"):
            for brazo in ("hgs", "km8-hgs", "nn1-hgs"):
                with self.subTest(clave=clave, brazo=brazo):
                    filas = self.copia()
                    del _detalle(filas, brazo)[clave]
                    problemas = self.problemas(filas)
                    self.assertTrue(any(clave in p and brazo in p for p in problemas), problemas)
        for clave in campana_v3.CLAVES_32B_HGS:
            with self.subTest(interna=clave):
                filas = self.copia()
                del _detalle(filas, "km8-hgs")["aritmetica_32b"][clave]
                problemas = self.problemas(filas)
                self.assertTrue(any("registro de 32 bits" in p and clave in p and "km8-hgs" in p for p in problemas),
                                problemas)

    def test_acs_sembrado_exige_registro_32b(self):
        bloque, filas = con_acs_sembrado(self.instancia, self.bloque, self.copia())
        self.assertEqual(self.problemas(filas, bloque), [])
        sin = copy.deepcopy(filas)
        del _detalle(sin, "km1-acs")["aritmetica_32b"]
        problemas = self.problemas(sin, bloque)
        self.assertTrue(any("aritmetica_32b" in p and "km1-acs" in p for p in problemas), problemas)
        for clave in campana_v3.CLAVES_32B_ACS:
            with self.subTest(clave=clave):
                malas = copy.deepcopy(filas)
                del _detalle(malas, "km1-acs")["aritmetica_32b"][clave]
                problemas = self.problemas(malas, bloque)
                self.assertTrue(any("registro de 32 bits" in p and clave in p for p in problemas), problemas)
        # ACS-def no usa la aritmética de PyVRP: no lleva registro.
        acs_def = copy.deepcopy(next(f for f in self.filas if f["metodo"] == "hgs"))
        acs_def["metodo"] = "acs"
        del acs_def["detalle"]["aritmetica_32b"]
        self.assertEqual(self.problemas([*self.copia(), acs_def], {**self.bloque, "brazos": [*self.bloque["brazos"],
                                                                                         "acs"]}), [])

    def test_registro_con_eventos_coherentes_es_valido_y_se_resume(self):
        filas = self.copia()
        d = _detalle(filas, "km8-hgs")
        a = d["aritmetica_32b"]
        a["srex"].update(n=3, primera=_primera("srex", 0.0))
        a["r1"].update(n=1, primera=_primera("r1", 0.0))
        a["poblacion"]["evento"] = _primera("evento", 0.0)
        a.update(t_cert=0.0, t_activacion=0.0)
        d.update(desborde_detectado=True, iteracion_desborde=2, segundos_desborde=0.001)
        self.assertEqual(self.problemas(filas), [])   # el desborde no invalida el bloque: se registra
        bloque, con_acs = con_acs_sembrado(self.instancia, self.bloque, filas)
        a_acs = _detalle(con_acs, "km1-acs")["aritmetica_32b"]
        a_acs["r2"].update(n=2, primera=_primera("r2", 0.0))
        a_acs["t_activacion"] = 0.0
        self.assertEqual(self.problemas(con_acs, bloque), [])
        self.assertEqual(campana_v3.resumen_eventos_32b(con_acs), {
            "km8-hgs": {"srex": 3, "poblacion": True, "r1": 1, "r2": 0},
            "km1-acs": {"srex": 0, "poblacion": False, "r1": 0, "r2": 2}})
        self.assertEqual(campana_v3.resumen_eventos_32b(self.copia()), {})

    def test_registro_32b_incoherente_invalida_el_bloque(self):
        casos = {
            "desborde sin evento": lambda d, a: d.update(desborde_detectado=True, iteracion_desborde=2,
                                                         segundos_desborde=0.001),
            "evento sin desborde": lambda d, a: (a["poblacion"].update(evento=_primera("evento", 0.0)),
                                                 a.update(t_cert=0.0)),
            "desborde sin segundos": lambda d, a: (d.update(desborde_detectado=True, iteracion_desborde=2),
                                                   a["poblacion"].update(evento=_primera("evento", 0.0)),
                                                   a.update(t_cert=0.0)),
            "segundos sin desborde": lambda d, a: d.update(segundos_desborde=0.5),
            "r1 sin primera": lambda d, a: a["r1"].update(n=1),
            "r2 con primera y n nulo": lambda d, a: (a["r2"].update(primera=_primera("r2", 0.0)),
                                                     a.update(t_activacion=0.0)),
            "srex sin primera": lambda d, a: a["srex"].update(n=2),
            "n no entero": lambda d, a: a["r1"].update(n="0"),
            "t_cert sin eventos": lambda d, a: a.update(t_cert=0.0),
            "t_cert distinto del menor": lambda d, a: (a["srex"].update(n=1, primera=_primera("srex", 0.0)),
                                                       a.update(t_cert=0.0001)),
            "t_cert fuera de la corrida": lambda d, a: (a["srex"].update(n=1, primera=_primera("srex", 1e6)),
                                                        a.update(t_cert=1e6)),
            "t_cert negativo": lambda d, a: (a["srex"].update(n=1, primera=_primera("srex", -1.0)),
                                             a.update(t_cert=-1.0)),
            "t_activacion sin activaciones": lambda d, a: a.update(t_activacion=0.0),
            "regla distinta": lambda d, a: a.update(regla="3.4"),
            "malformado": lambda d, a: a.update(r1=[]),
        }
        for nombre, mutar in casos.items():
            with self.subTest(nombre):
                filas = self.copia()
                d = _detalle(filas, "km8-hgs")
                mutar(d, d["aritmetica_32b"])
                problemas = self.problemas(filas)
                self.assertTrue(problemas and all("km8-hgs" in p for p in problemas), problemas)
        casos_acs = {
            "r2 sin primera": lambda d, a: a["r2"].update(n=1),
            "t_cert no nulo": lambda d, a: a.update(t_cert=0.0),
            "t_activacion sin activaciones": lambda d, a: a.update(t_activacion=0.0),
            "desborde en ACS": lambda d, a: d.update(desborde_detectado=True),
            "regla distinta": lambda d, a: a.update(regla="3.4"),
        }
        bloque, filas = con_acs_sembrado(self.instancia, self.bloque, self.copia())
        for nombre, mutar in casos_acs.items():
            with self.subTest(acs=nombre):
                malas = copy.deepcopy(filas)
                d = _detalle(malas, "km1-acs")
                mutar(d, d["aritmetica_32b"])
                problemas = self.problemas(malas, bloque)
                self.assertTrue(problemas and all("km1-acs" in p for p in problemas), problemas)

    def test_un_registro_incoherente_no_publica_el_bloque(self):
        real = piloto.run_case

        def corrida(instancia, brazo, *args, **kwargs):
            fila = real(instancia, brazo, *args, **kwargs)
            if brazo == "km1-hgs" and instancia.name != "A-n32-k5":
                fila["detalle"]["aritmetica_32b"]["r1"]["n"] = 1
            return fila

        with TemporaryDirectory() as tmp:
            root, plan, sha, _ = _plan_un_bloque(tmp, "incoherente")
            bloque = plan["bloques"][0]
            with patch.dict(os.environ), patch.object(campana_v3, "SONDA_ITERACIONES", 5), \
                    patch("piloto.run_case", side_effect=corrida):
                with self.assertRaises(campana_v3.BloqueInvalido):
                    campana_v3.ejecutar_bloque(root, bloque["id"], 1, 0, sha)
            carpeta = root / "bloques" / bloque["id"]
            invalido = json.loads((carpeta / "intento-1" / "INVALIDO.json").read_text(encoding="utf-8"))
            self.assertTrue(any("registro de 32 bits" in p and "km1-hgs" in p for p in invalido["problemas"]))
            self.assertFalse((carpeta / "final").exists())

    def test_bloque_json_resume_eventos_32b(self):
        real = piloto.run_case

        def corrida(instancia, brazo, *args, **kwargs):
            fila = real(instancia, brazo, *args, **kwargs)
            if brazo == "km1-hgs" and instancia.name != "A-n32-k5":
                a = fila["detalle"]["aritmetica_32b"]
                a["srex"].update(n=2, primera=_primera("srex", 0.0))
                a["r1"].update(n=1, primera=_primera("r1", 0.0))
                a.update(t_cert=0.0, t_activacion=0.0)
            return fila

        with TemporaryDirectory() as tmp:
            root, plan, sha, _ = _plan_un_bloque(tmp, "eventos")
            bloque = plan["bloques"][0]
            with patch.dict(os.environ), patch.object(campana_v3, "SONDA_ITERACIONES", 5), \
                    patch("piloto.run_case", side_effect=corrida):
                campana_v3.ejecutar_bloque(root, bloque["id"], 1, 0, sha)
            datos = json.loads((root / "bloques" / bloque["id"] / "final" / "bloque.json").read_text(encoding="utf-8"))
        self.assertEqual(datos["eventos_32b"], {"km1-hgs": {"srex": 2, "poblacion": False, "r1": 1, "r2": 0}})
        self.assertEqual(datos["desbordes"], [])


class CostoEvalYExcesoEnLaValidacion(unittest.TestCase):
    """R1 (validar_filas comprueba el costo_eval de cada evento de la traza que lo trae) e I5 (un brazo que se pasa de su
    presupuesto en más de TOLERANCIA_EXCESO_S, salvo por preparación, invalida el bloque, que se reintenta)."""

    @classmethod
    def setUpClass(cls):
        cls.instancia, cls.bloque, cls.filas = filas_de_prueba()

    def problemas(self, filas):
        return campana_v3.validar_filas(self.instancia, self.bloque, filas)

    def test_costo_eval_de_cada_evento_se_comprueba_si_existe(self):
        filas = copy.deepcopy(self.filas)
        eventos = [e for f in filas for e in f["detalle"].get("mejor_factible", []) if e.get("rutas")]
        self.assertTrue(eventos and all("costo_eval" in e for e in eventos))
        eventos[-1]["costo_eval"] += 0.5
        problemas = self.problemas(filas)
        self.assertTrue(any("costo_eval" in p and "evento" in p for p in problemas), problemas)
        filas = copy.deepcopy(self.filas)
        for fila in filas:
            for evento in fila["detalle"].get("mejor_factible", []):
                evento.pop("costo_eval", None)
        self.assertEqual(self.problemas(filas), [])   # si el evento no lo trae, no se exige
        filas = copy.deepcopy(self.filas)
        for fila in filas:
            for evento in fila["detalle"].get("mejor_factible", []):
                if "costo_eval" in evento:
                    evento["costo_eval"] *= 1 + 1e-12   # tolerancia relativa de 1e-9
        self.assertEqual(self.problemas(filas), [])

    def test_exceso_sobre_el_presupuesto(self):
        self.assertEqual(campana_v3.TOLERANCIA_EXCESO_S, 0.5)
        casos = [(0.6, "terminada", True), (0.6, "presupuesto_en_inicializacion", False), (0.4, "terminada", False),
                 (0.5, "terminada", False), (None, "terminada", False)]
        for exceso, estado, hay in casos:
            with self.subTest(exceso=exceso, estado=estado):
                filas = copy.deepcopy(self.filas)
                next(f for f in filas if f["metodo"] == "km8-hgs").update(exceso_presupuesto_s=exceso, estado=estado)
                problemas = self.problemas(filas)
                self.assertEqual(any("exceso sobre el presupuesto" in p and "km8-hgs" in p for p in problemas), hay,
                                 problemas)
                if not hay:
                    self.assertEqual(problemas, [])
        # Clarke-Wright no tiene presupuesto: su exceso es None.
        self.assertIsNone(next(f for f in self.filas if f["metodo"] == "clarke-wright-dirigido")["exceso_presupuesto_s"])


class AyudasDeSistema(unittest.TestCase):
    """I4 (auditoría previa a G2): lecturas del sistema con ctypes, sin dependencias, con las funciones de bajo nivel
    inyectadas. Nunca lanzan: devuelven None fuera de Windows o ante un error."""

    def test_estado_energia(self):
        self.assertEqual(campana_v3.estado_energia(lambda: (1, 87, 0)), {"ac": 1, "bateria_pct": 87, "ahorro": 0})
        self.assertEqual(campana_v3.estado_energia(lambda: (0, 255, 1)), {"ac": 0, "bateria_pct": 255, "ahorro": 1})

    def test_tiempos_del_sistema_y_ocupacion(self):
        # GetSystemTimes da unidades de 100 ns; el tiempo de núcleo incluye el inactivo.
        t0 = campana_v3.tiempos_sistema(lambda: (100 * 10 ** 7, 150 * 10 ** 7, 50 * 10 ** 7))
        self.assertEqual(t0, (100.0, 150.0, 50.0))
        t1 = (106.0, 160.0, 58.0)  # 6 s inactivos de 18 s de procesador
        self.assertAlmostEqual(campana_v3.ocupacion_entre(t0, t1), 1 - 6 / 18)
        self.assertIsNone(campana_v3.ocupacion_entre(None, t1))
        self.assertIsNone(campana_v3.ocupacion_entre(t0, None))
        self.assertIsNone(campana_v3.ocupacion_entre(t0, t0))   # intervalo nulo

    def test_arranque_y_reloj_de_suspension(self):
        reloj = lambda: datetime(2026, 11, 24, 12, 0, tzinfo=timezone.utc)
        self.assertEqual(campana_v3.arranque_sistema_utc(lambda: 3_600_000, reloj), "2026-11-24T11:00:00+00:00")
        self.assertEqual(campana_v3.reloj_suspension(lambda: 1234, lambda: 5678), (1234, 5678))
        self.assertEqual(campana_v3.creacion_proceso_utc(7, lambda pid: 116444736000000000 + 10 ** 7),
                         "1970-01-01T00:00:01+00:00")

    def test_nunca_lanzan(self):
        def falla(*args):
            raise OSError("sin acceso")

        for nombre, llamada in {
                "energia": lambda: campana_v3.estado_energia(falla),
                "energia malformada": lambda: campana_v3.estado_energia(lambda: None),
                "tiempos": lambda: campana_v3.tiempos_sistema(falla),
                "tiempos malformados": lambda: campana_v3.tiempos_sistema(lambda: (1,)),
                "ocupacion malformada": lambda: campana_v3.ocupacion_entre((0, 0), (1, "x", 2)),
                "arranque": lambda: campana_v3.arranque_sistema_utc(falla),
                "reloj": lambda: campana_v3.reloj_suspension(falla, lambda: 1),
                "reloj interrupcion": lambda: campana_v3.reloj_suspension(lambda: 1, falla),
                "creacion": lambda: campana_v3.creacion_proceso_utc(7, falla),
                "creacion pid malo": lambda: campana_v3.creacion_proceso_utc(None)}.items():
            with self.subTest(nombre):
                self.assertIsNone(llamada())
        # Fuera de Windows las lecturas reales devuelven None.
        with patch.object(campana_v3.os, "name", "posix"):
            lecturas = (campana_v3.estado_energia(), campana_v3.tiempos_sistema(), campana_v3.arranque_sistema_utc(),
                        campana_v3.reloj_suspension(), campana_v3.creacion_proceso_utc(os.getpid()))
        self.assertEqual(lecturas, (None,) * 5)

    @unittest.skipUnless(os.name == "nt", "lecturas reales de Windows")
    def test_lecturas_reales_en_windows(self):
        energia = campana_v3.estado_energia()
        self.assertEqual(set(energia), {"ac", "bateria_pct", "ahorro"})
        self.assertTrue(all(type(v) is int for v in energia.values()))
        self.assertIn(energia["ac"], (0, 1, 255))
        t0 = campana_v3.tiempos_sistema()
        limite = time.perf_counter() + 0.3
        while time.perf_counter() < limite:
            pass
        t1 = campana_v3.tiempos_sistema()
        self.assertTrue(all(type(v) is float for v in t0) and t0[1] >= t0[0])
        ocupacion = campana_v3.ocupacion_entre(t0, t1)
        self.assertTrue(0 < ocupacion <= 1, ocupacion)
        ahora = datetime.now(timezone.utc)
        arranque = datetime.fromisoformat(campana_v3.arranque_sistema_utc())
        self.assertTrue(ahora - timedelta(days=366) < arranque < ahora)
        tick_ms, interrupcion = campana_v3.reloj_suspension()
        self.assertTrue(tick_ms > 0 and interrupcion > 0)
        self.assertGreaterEqual(tick_ms * 10_000 + 10 ** 7, interrupcion)   # la suspensión no cuenta en el sesgado
        creacion = datetime.fromisoformat(campana_v3.creacion_proceso_utc(os.getpid()))
        self.assertTrue(arranque - timedelta(seconds=5) <= creacion <= ahora + timedelta(seconds=1))


def _correr_bloque(root, plan, sha, **parches):
    """Corre en este proceso el primer bloque del plan, con una sonda corta, y devuelve sus filas y su bloque.json."""
    bloque = plan["bloques"][0]
    with patch.dict(os.environ), patch.object(campana_v3, "SONDA_ITERACIONES", parches.pop("sonda", 5)):
        campana_v3.ejecutar_bloque(root, bloque["id"], 1, 0, sha)
    final = Path(root) / "bloques" / bloque["id"] / "final"
    return campana_v3.leer_filas(final / "soluciones.jsonl"), json.loads((final / "bloque.json").read_text(encoding="utf-8"))


class CondicionesDelBloque(unittest.TestCase):
    """I4 y R13 en el trabajador: lecturas por fila fuera del tramo cronometrado, sonda de trabajo fijo al principio y al
    final del bloque, y fsync de soluciones.jsonl antes de cerrarlo."""

    def test_cada_fila_trae_sus_lecturas_tomadas_fuera_de_run_case(self):
        llamadas = []
        real = piloto.run_case

        def corrida(instancia, brazo, *args, **kwargs):
            llamadas.append(("run_case", instancia.name, brazo))
            fila = real(instancia, brazo, *args, **kwargs)
            llamadas.append(("fin_run_case", instancia.name, brazo))
            return fila

        def energia():
            llamadas.append(("energia",))
            return {"ac": 1, "bateria_pct": 100, "ahorro": 0}

        contador, relojes = itertools.count(), itertools.count()

        def tiempos():
            k = next(contador)
            llamadas.append(("tiempos",))
            return 10.0 * k, 20.0 * k, 5.0 * k   # en cada corrida, 10 s inactivos de 25 s de procesador

        def reloj():
            k = next(relojes)
            llamadas.append(("ahora",))
            return f"2026-11-24T00:00:{k:02d}+00:00"

        with TemporaryDirectory() as tmp:
            root, plan, sha, _ = _plan_un_bloque(tmp, "lecturas", brazos=("hgs", "km1-hgs", "clarke-wright-dirigido"))
            with patch("piloto.run_case", side_effect=corrida), \
                    patch.object(campana_v3, "estado_energia", side_effect=energia), \
                    patch.object(campana_v3, "tiempos_sistema", side_effect=tiempos), \
                    patch.object(campana_v3, "ahora", side_effect=reloj):
                filas, _ = _correr_bloque(root, plan, sha)
        bloque = plan["bloques"][0]
        nombre = filas[0]["instancia"]
        for posicion, brazo in enumerate(bloque["brazos"]):
            with self.subTest(brazo=brazo):
                i = llamadas.index(("run_case", nombre, brazo))
                j = llamadas.index(("fin_run_case", nombre, brazo))
                self.assertEqual([c[0] for c in llamadas[i - 3:i]], ["energia", "ahora", "tiempos"])
                self.assertEqual([c[0] for c in llamadas[j + 1:j + 4]], ["tiempos", "ahora", "energia"])
                self.assertEqual(llamadas[i + 1:j], [])   # nada dentro del tramo cronometrado
                fila = filas[posicion]
                self.assertEqual((fila["metodo"], fila["posicion"]), (brazo, posicion))
                self.assertEqual((fila["ac_inicio"], fila["ac_fin"]), (1, 1))
                self.assertAlmostEqual(fila["ocupacion_sistema"], 1 - 10 / 25)
                self.assertLess(fila["inicio_utc"], fila["fin_utc"])

    def test_lecturas_que_no_se_pueden_tomar_quedan_en_none(self):
        with TemporaryDirectory() as tmp:
            root, plan, sha, _ = _plan_un_bloque(tmp, "sin_lecturas")
            with patch.object(campana_v3, "estado_energia", return_value=None), \
                    patch.object(campana_v3, "tiempos_sistema", return_value=None):
                filas, _ = _correr_bloque(root, plan, sha)
            self.assertTrue(campana_v3.verificar(root, codigo=False)["ok"])
        for fila in filas:
            self.assertEqual((fila["ac_inicio"], fila["ac_fin"], fila["ocupacion_sistema"]), (None, None, None))
            self.assertTrue(datetime.fromisoformat(fila["inicio_utc"]) <= datetime.fromisoformat(fila["fin_utc"]))

    def test_sonda_de_trabajo_fijo_al_principio_y_al_final(self):
        self.assertEqual((campana_v3.SONDA_ITERACIONES, campana_v3.INSTANCIA_SONDA, campana_v3.SEMILLA_SONDA),
                         (400, "A-n32-k5", 0))
        llamadas = []
        real = piloto.run_case

        def corrida(instancia, brazo, semilla, argumentos, *resto):
            llamadas.append((instancia.name, brazo, semilla, argumentos.iterations, argumentos.seconds,
                             argumentos.traza))
            return real(instancia, brazo, semilla, argumentos, *resto)

        with TemporaryDirectory() as tmp:
            root, plan, sha, _ = _plan_un_bloque(tmp, "sonda")
            with patch("piloto.run_case", side_effect=corrida):
                _, datos = _correr_bloque(root, plan, sha, sonda=7)
        sonda = ("A-n32-k5", "hgs", 0, 7, None, False)
        self.assertEqual((llamadas[0], llamadas[-1]), (sonda, sonda))
        self.assertEqual([llamada[1] for llamada in llamadas[1:-1]], plan["bloques"][0]["brazos"])
        for clave in ("sonda_inicio", "sonda_fin"):
            self.assertEqual(set(datos[clave]), {"iteraciones", "segundos", "cpu_s"})
            self.assertEqual(datos[clave]["iteraciones"], 7)
            self.assertGreater(datos[clave]["segundos"], 0)
            self.assertGreaterEqual(datos[clave]["cpu_s"], 0)
        self.assertEqual(datos["umbrales_d3"], {**campana_v3.umbrales_d3(), "sonda_iteraciones": 7})

    def test_la_sonda_mide_con_perf_counter_y_process_time(self):
        tibia, llamadas = object(), []

        def corrida(instancia, brazo, semilla, argumentos, config):
            llamadas.append((instancia, brazo, semilla, argumentos.iterations, argumentos.seconds, argumentos.traza,
                             config))
            return {"iteraciones": campana_v3.SONDA_ITERACIONES}

        plan = {"iteraciones": 5, "presupuesto_s": 20, "eps_factor": 1.0}
        with patch("piloto.run_case", side_effect=corrida), \
                patch.object(campana_v3.time, "perf_counter", side_effect=[10.0, 10.3]), \
                patch.object(campana_v3.time, "process_time", side_effect=[2.0, 2.25]):
            sonda = campana_v3._sonda(plan, {"c": 1}, tibia)
        self.assertEqual(llamadas, [(tibia, "hgs", 0, campana_v3.SONDA_ITERACIONES, None, False, {"c": 1})])
        self.assertEqual(sonda["iteraciones"], campana_v3.SONDA_ITERACIONES)
        self.assertAlmostEqual(sonda["segundos"], 0.3)
        self.assertAlmostEqual(sonda["cpu_s"], 0.25)

    def test_soluciones_se_sincroniza_antes_de_cerrarlo(self):
        vistos, real = [], os.fsync

        def fsync(descriptor):
            vistos.append(os.fstat(descriptor))
            return real(descriptor)

        with TemporaryDirectory() as tmp:
            root, plan, sha, _ = _plan_un_bloque(tmp, "fsync")
            with patch.object(campana_v3.os, "fsync", side_effect=fsync):
                _correr_bloque(root, plan, sha)
            estado = os.stat(root / "bloques" / plan["bloques"][0]["id"] / "final" / "soluciones.jsonl")
        self.assertTrue(any(os.path.samestat(v, estado) and v.st_size == estado.st_size for v in vistos))


def _lanzador_en_proceso(lanzados=None, despues=None):
    """Lanzador que corre el bloque en este proceso, con una sonda corta, y anota (bloque, intento)."""
    def lanzador(root_, sha_, bloque, intento, worker):
        if lanzados is not None:
            lanzados.append((bloque["id"], intento))
        (root_ / "bloques" / bloque["id"]).mkdir(parents=True, exist_ok=True)
        with patch.dict(os.environ), patch.object(campana_v3, "SONDA_ITERACIONES", 5):
            campana_v3.ejecutar_bloque(root_, bloque["id"], intento, worker, sha_)
        if despues is not None:
            despues(root_, bloque, intento)
        return FalsoProceso(0)
    return lanzador


def _ejecutar(root, lanzador=None, **extra):
    return campana_v3.ejecutar(root, lanzador=lanzador or _lanzador_en_proceso(), verificar_codigo=False, sondeo_s=0.01,
                               **extra)


class InvalidarBloques(unittest.TestCase):
    """I5: `invalidar` aparta un bloque publicado con su motivo; `ejecutar` lo repite completo con un intento nuevo, y ni
    `verificar` ni los análisis lo leen."""

    def test_invalidar_aparta_el_bloque_y_ejecutar_lo_repite(self):
        import analizar_piloto_g2
        import analizar_v3
        with TemporaryDirectory() as tmp:
            root, plan, sha, _ = _plan_un_bloque(tmp, "invalidar")
            bloque = plan["bloques"][0]
            carpeta = root / "bloques" / bloque["id"]
            _ejecutar(root)
            recibo = json.loads((carpeta / "final" / "READY.json").read_text(encoding="utf-8"))
            self.assertEqual(recibo["intento"], "intento-1")
            resultado = campana_v3.invalidar(root, bloque["id"], "suspensión dentro del bloque")
            apartado = carpeta / "invalidado-intento-1"
            self.assertEqual(Path(resultado["carpeta"]), apartado)
            self.assertFalse((carpeta / "final").exists())
            self.assertEqual({p.name for p in apartado.iterdir()},
                             {"soluciones.jsonl", "bloque.json", "READY.json", "INVALIDADO.json"})
            invalidado = json.loads((apartado / "INVALIDADO.json").read_text(encoding="utf-8"))
            self.assertEqual(set(invalidado), {"motivo", "tiempo_utc", "recibo"})
            self.assertEqual((invalidado["motivo"], invalidado["recibo"]), ("suspensión dentro del bloque", recibo))
            linea = campana_v3.leer_filas(root / "errores.jsonl")[-1]
            self.assertEqual({k: linea[k] for k in ("bloque", "tipo", "motivo", "tiempo_utc")},
                             {"bloque": bloque["id"], "tipo": "invalidado", "motivo": "suspensión dentro del bloque",
                              "tiempo_utc": invalidado["tiempo_utc"]})
            situacion = campana_v3.estado(root)
            self.assertEqual((situacion["bloques_publicados"], situacion["bloques_pendientes"]), (0, 1))
            self.assertEqual(situacion["bloques_invalidados"], {bloque["id"]: 1})
            self.assertEqual(situacion["errores_registrados"], {})
            informe = campana_v3.verificar(root, codigo=False)
            self.assertEqual((informe["ok"], informe["completa"], informe["bloques_publicados"]), (True, False, 0))
            self.assertEqual(analizar_v3.listar_soluciones_campana(root), [])
            self.assertEqual(analizar_piloto_g2.cargar_campana(root)["filas"], [])
            lanzados = []
            resumen = _ejecutar(root, _lanzador_en_proceso(lanzados))
            self.assertEqual(lanzados, [(bloque["id"], 2)])
            self.assertEqual((resumen["publicados"], resumen["fallidos"]), (1, []))
            self.assertEqual(json.loads((carpeta / "final" / "READY.json").read_text(encoding="utf-8"))["intento"],
                             "intento-2")
            self.assertTrue(campana_v3.verificar(root, codigo=False)["completa"])
            self.assertTrue((apartado / "INVALIDADO.json").is_file())   # el intento apartado se conserva
            self.assertEqual(campana_v3.estado(root)["publicados_tras_reintento"], {bloque["id"]: 2})

    def test_invalidar_exige_bloque_publicado_motivo_y_escritor_unico(self):
        with TemporaryDirectory() as tmp:
            root, plan, sha, _ = _plan_un_bloque(tmp, "condiciones")
            bloque = plan["bloques"][0]
            with self.assertRaisesRegex(ValueError, "no está publicado"):
                campana_v3.invalidar(root, bloque["id"], "motivo")
            with self.assertRaises(ValueError):
                campana_v3.invalidar(root, "no-existe", "motivo")
            _ejecutar(root)
            with self.assertRaisesRegex(ValueError, "motivo"):
                campana_v3.invalidar(root, bloque["id"], "  ")
            with campana_v3.single_writer(root):
                with self.assertRaises(RuntimeError):
                    campana_v3.invalidar(root, bloque["id"], "motivo")
            self.assertTrue((root / "bloques" / bloque["id"] / "final" / "READY.json").is_file())

    def test_siguiente_intento_cuenta_los_intentos_apartados(self):
        with TemporaryDirectory() as tmp:
            carpeta = Path(tmp) / "bloques" / "b"
            for nombre in ("intento-1", "invalidado-intento-3", "danado-intento-2", "otro-intento-9", "intento-x"):
                (carpeta / nombre).mkdir(parents=True)
            self.assertEqual(campana_v3._siguiente_intento(tmp, {"id": "b"}), 4)

    def test_linea_de_comandos(self):
        with TemporaryDirectory() as tmp:
            root, plan, sha, _ = _plan_un_bloque(tmp, "cli")
            bloque = plan["bloques"][0]
            _ejecutar(root)
            salida = io.StringIO()
            with redirect_stdout(salida):
                codigo = campana_v3.main(["invalidar", "--root", str(root), "--id", bloque["id"],
                                          "--motivo", "batería en el intervalo"])
            self.assertEqual(codigo, 0)
            self.assertEqual(json.loads(salida.getvalue())["motivo"], "batería en el intervalo")
            self.assertTrue((root / "bloques" / bloque["id"] / "invalidado-intento-1" / "INVALIDADO.json").is_file())


class BloquesDanados(unittest.TestCase):
    """R13: un final/ dañado o sin recibo se aparta en danado-intento-N/, se anota y su bloque se repite, al reanudar y
    también si queda dañado al publicarse."""

    def publicar(self, tmp, nombre):
        root, plan, _, _ = _plan_un_bloque(tmp, nombre)
        _ejecutar(root)
        return root, plan["bloques"][0]

    def test_al_reanudar_un_final_danado_se_aparta_y_se_repite(self):
        with TemporaryDirectory() as tmp:
            root, bloque = self.publicar(tmp, "danado")
            carpeta = root / "bloques" / bloque["id"]
            ruta = carpeta / "final" / "soluciones.jsonl"
            ruta.write_text(ruta.read_text(encoding="utf-8") + " ", encoding="utf-8")
            lanzados = []
            resumen = _ejecutar(root, _lanzador_en_proceso(lanzados))
            self.assertEqual(lanzados, [(bloque["id"], 2)])
            self.assertEqual((resumen["publicados"], resumen["fallidos"]), (1, []))
            danado = json.loads((carpeta / "danado-intento-1" / "DANADO.json").read_text(encoding="utf-8"))
            self.assertTrue(any("alterado" in p for p in danado["problemas"]), danado)
            linea = next(e for e in campana_v3.leer_filas(root / "errores.jsonl") if e.get("tipo") == "danado")
            self.assertEqual((linea["bloque"], linea["intento"], linea["carpeta"]), (bloque["id"], 1, "danado-intento-1"))
            self.assertTrue(campana_v3.verificar(root, codigo=False)["completa"])
            situacion = campana_v3.estado(root)
            self.assertEqual((situacion["bloques_danados"], situacion["errores_registrados"]), ({bloque["id"]: 1}, {}))
            self.assertEqual(campana_v3.leer_filas(root / "sesiones.jsonl")[-2]["danados_apartados"], ["danado-intento-1"])

    def test_un_recibo_de_otro_plan_detiene_la_reanudacion_sin_apartar_nada(self):
        # Un plan cambiado no es un daño del disco: no se aparta ni se repite nada, se detiene como antes.
        with TemporaryDirectory() as tmp:
            root, bloque = self.publicar(tmp, "otro_plan")
            final = root / "bloques" / bloque["id"] / "final"
            recibo = json.loads((final / "READY.json").read_text(encoding="utf-8"))
            recibo["plan_sha256"] = "0" * 64
            (final / "READY.json").write_text(json.dumps(recibo), encoding="utf-8")
            lanzados = []
            with self.assertRaisesRegex(ValueError, "otro plan"):
                _ejecutar(root, _lanzador_en_proceso(lanzados))
            self.assertEqual(lanzados, [])
            self.assertTrue((final / "READY.json").is_file())
            self.assertFalse(list((root / "bloques" / bloque["id"]).glob("danado-*")))

    def test_un_final_sin_recibo_tambien_se_aparta(self):
        with TemporaryDirectory() as tmp:
            root, bloque = self.publicar(tmp, "sin_recibo")
            carpeta = root / "bloques" / bloque["id"]
            (carpeta / "final" / "READY.json").unlink()
            lanzados = []
            _ejecutar(root, _lanzador_en_proceso(lanzados))
            self.assertEqual(lanzados, [(bloque["id"], 2)])
            self.assertTrue((carpeta / "danado-intento-1" / "soluciones.jsonl").is_file())
            self.assertTrue(campana_v3.verificar(root, codigo=False)["completa"])

    def test_un_bloque_danado_al_publicarse_se_aparta_y_se_reintenta(self):
        def danar(root_, bloque, intento):
            if intento == 1:
                ruta = root_ / "bloques" / bloque["id"] / "final" / "bloque.json"
                ruta.write_text(ruta.read_text(encoding="utf-8") + " ", encoding="utf-8")

        with TemporaryDirectory() as tmp:
            root, plan, _, _ = _plan_un_bloque(tmp, "danado_al_publicar")
            bloque = plan["bloques"][0]
            lanzados = []
            resumen = _ejecutar(root, _lanzador_en_proceso(lanzados, danar))
            self.assertEqual(lanzados, [(bloque["id"], 1), (bloque["id"], 2)])
            self.assertEqual((resumen["publicados"], resumen["fallidos"]), (1, []))
            self.assertTrue((root / "bloques" / bloque["id"] / "danado-intento-1" / "DANADO.json").is_file())
            self.assertEqual([e.get("tipo") for e in campana_v3.leer_filas(root / "errores.jsonl")], ["danado", "fallo"])
            self.assertEqual(campana_v3.estado(root)["errores_registrados"], {bloque["id"]: 1})


class EsperaDeCorriente(unittest.TestCase):
    """I5: sin corriente (ac = 0) el controlador no lanza bloques nuevos, lo muestra en ESTADO.json, anota una línea por
    episodio en errores.jsonl y retoma cuando vuelve la corriente, sin contarlo como fallo."""

    def test_espera_la_corriente_y_retoma_sin_contar_fallos(self):
        with TemporaryDirectory() as tmp:
            root, plan, _, _ = _plan_un_bloque(tmp, "corriente", ids="0-1")
            lecturas, estados, lanzados = [], [], []
            secuencia = [0, 0, 1, 0, 0, 0, 1]   # dos episodios sin corriente

            def energia():
                k = len(lecturas)
                lecturas.append(k)
                if (root / "ESTADO.json").is_file():
                    estados.append(json.loads((root / "ESTADO.json").read_text(encoding="utf-8"))["estado"])
                return {"ac": secuencia[k] if k < len(secuencia) else 1, "bateria_pct": 80, "ahorro": 0}

            en_proceso = _lanzador_en_proceso()

            def lanzador(*args):
                lanzados.append(len(lecturas))
                return en_proceso(*args)

            resumen = _ejecutar(root, lanzador, energia=energia)
            self.assertEqual((resumen["publicados"], resumen["fallidos"]), (2, []))
            self.assertEqual(lanzados, [3, 7])   # cada bloque, en la primera lectura con corriente
            self.assertIn("esperando_corriente", estados)
            episodios = [e for e in campana_v3.leer_filas(root / "errores.jsonl") if e.get("tipo") == "esperando_corriente"]
            self.assertEqual(len(episodios), 2)
            self.assertTrue(all(e["bateria_pct"] == 80 and e["tiempo_utc"] for e in episodios))
            final = json.loads((root / "ESTADO.json").read_text(encoding="utf-8"))
            self.assertEqual(final["estado"], "completa")
            self.assertEqual(len(final["episodios_sin_corriente"]), 2)
            self.assertTrue(all(e["inicio_utc"] <= e["fin_utc"] for e in final["episodios_sin_corriente"]))
            situacion = campana_v3.estado(root)
            self.assertEqual((situacion["errores_registrados"], situacion["episodios_sin_corriente"]), ({}, 2))
            self.assertEqual(len(campana_v3.leer_filas(root / "sesiones.jsonl")[-1]["episodios_sin_corriente"]), 2)

    def test_sin_lectura_de_la_corriente_no_espera(self):
        with TemporaryDirectory() as tmp:
            root, _, _, _ = _plan_un_bloque(tmp, "sin_lectura")
            resumen = _ejecutar(root, energia=lambda: None)
            self.assertEqual(resumen["publicados"], 1)


class SesionesDelControlador(unittest.TestCase):
    """R4: cada `ejecutar` deja en sesiones.jsonl una línea al empezar y otra al terminar o al interrumpirse, y un
    registro bloqueado no detiene la campaña."""

    def test_una_linea_al_empezar_y_otra_al_terminar(self):
        with TemporaryDirectory() as tmp:
            root, _, _, _ = _plan_un_bloque(tmp, "sesiones")
            _ejecutar(root)
            _ejecutar(root)
            sesiones = campana_v3.leer_filas(root / "sesiones.jsonl")
        self.assertEqual([s["evento"] for s in sesiones], ["inicio", "fin", "inicio", "fin"])
        for s in sesiones:
            self.assertEqual(s["pid"], os.getpid())
            self.assertTrue(s["inicio_utc"])
        primera, segunda = sesiones[1], sesiones[3]
        self.assertEqual((primera["bloques_publicados_inicio"], primera["bloques_publicados_fin"], primera["estado"],
                          primera["lanzados"]), (0, 1, "completa", 1))
        self.assertEqual((segunda["bloques_publicados_inicio"], segunda["bloques_publicados_fin"], segunda["estado"],
                          segunda["lanzados"]), (1, 1, "completa", 0))
        self.assertLessEqual(datetime.fromisoformat(primera["inicio_utc"]), datetime.fromisoformat(primera["fin_utc"]))
        self.assertIsNone(primera["error"])

    def test_una_interrupcion_tambien_cierra_la_sesion(self):
        with TemporaryDirectory() as tmp:
            root, _, _, _ = _plan_un_bloque(tmp, "interrumpida")
            with patch.object(campana_v3.time, "sleep", side_effect=KeyboardInterrupt):
                with self.assertRaises(KeyboardInterrupt):
                    _ejecutar(root, lambda *a: ProcesoVivo())
            sesiones = campana_v3.leer_filas(root / "sesiones.jsonl")
            estado = json.loads((root / "ESTADO.json").read_text(encoding="utf-8"))
        self.assertEqual([s["evento"] for s in sesiones], ["inicio", "fin"])
        self.assertEqual(sesiones[1]["estado"], "interrumpida")
        self.assertIn("KeyboardInterrupt", sesiones[1]["error"])
        self.assertEqual(estado["estado"], "interrumpida")

    def test_un_registro_bloqueado_no_detiene_la_campana(self):
        with TemporaryDirectory() as tmp:
            root, plan, _, _ = _plan_un_bloque(tmp, "bloqueado")
            (root / "errores.jsonl").mkdir()   # no se puede abrir para agregar líneas
            errores = io.StringIO()
            with patch.object(campana_v3, "ESPERA_REGISTRO_S", 0.05), redirect_stderr(errores):
                resumen = _ejecutar(root, lambda *a: FalsoProceso(1))
            self.assertEqual(resumen["fallidos"], [plan["bloques"][0]["id"]])
            self.assertIn("no se pudo escribir errores.jsonl", errores.getvalue())
            self.assertEqual(campana_v3.leer_filas(root / "sesiones.jsonl")[-1]["estado"], "con_errores")

    def test_estado_tolera_una_linea_cortada(self):
        with TemporaryDirectory() as tmp:
            root, _, _, _ = _plan_un_bloque(tmp, "cortada")
            (root / "errores.jsonl").write_text('{"bloque": "b", "intento": 1, "codigo": 1}\n{"bloque": "b", "int',
                                                encoding="utf-8")
            situacion = campana_v3.estado(root)
        self.assertEqual(situacion["errores_registrados"], {"b": 1})
        self.assertEqual(situacion["lineas_ilegibles"], {"errores.jsonl": 1})


class PidsObsoletos(unittest.TestCase):
    """R2: un archivo de PID escrito antes del arranque del sistema, o cuyo PID es ahora de un proceso creado después
    que el archivo, se borra sin terminar ese proceso, aunque esté vivo. Uno posterior se trata como hoy."""

    def vivo(self):
        proceso = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
        self.addCleanup(lambda: (proceso.kill(), proceso.wait()))
        return proceso

    @staticmethod
    def escribir_pid(root, pid, tiempo_utc):
        (root / "pids").mkdir(exist_ok=True)
        (root / "pids" / "worker-0.json").write_text(json.dumps({"pid": pid, "bloque": "b", "intento": 1, "controlador": 1,
                                                                 "tiempo_utc": tiempo_utc}), encoding="utf-8")

    def test_un_pid_anterior_al_arranque_se_borra_sin_terminar_el_proceso(self):
        with TemporaryDirectory() as tmp:
            root, _, _, _ = _plan_un_bloque(tmp, "reinicio")
            vivo = self.vivo()
            self.escribir_pid(root, vivo.pid, "2026-11-20T08:00:00+00:00")
            with patch.object(campana_v3, "arranque_sistema_utc", return_value="2026-11-21T08:00:00+00:00"), \
                    patch.object(campana_v3, "matar_arbol") as matar:
                _ejecutar(root, lambda *a: FalsoProceso(1), terminar_huerfanos=True)
            matar.assert_not_called()
            self.assertIsNone(vivo.poll())
            self.assertFalse((root / "pids" / "worker-0.json").exists())
            obsoleto = campana_v3.leer_filas(root / "sesiones.jsonl")[0]["pids_obsoletos"]
            self.assertEqual([(o["pid"], o["tiempo_utc"]) for o in obsoleto], [(vivo.pid, "2026-11-20T08:00:00+00:00")])
            self.assertIn("arranque", obsoleto[0]["motivo"])

    def test_un_pid_posterior_al_arranque_se_trata_como_hoy(self):
        with TemporaryDirectory() as tmp:
            root, _, _, _ = _plan_un_bloque(tmp, "mismo_arranque")
            vivo = self.vivo()
            self.escribir_pid(root, vivo.pid, campana_v3.ahora())
            with patch.object(campana_v3, "arranque_sistema_utc", return_value="2026-01-01T00:00:00+00:00"):
                with self.assertRaises(RuntimeError) as contexto:
                    _ejecutar(root, lambda *a: FalsoProceso(1))
            self.assertIn(str(vivo.pid), str(contexto.exception))
            self.assertTrue((root / "pids" / "worker-0.json").exists())
            self.assertIsNone(vivo.poll())

    @unittest.skipUnless(os.name == "nt", "hora de creación de procesos de Windows")
    def test_un_pid_reutilizado_por_un_proceso_posterior_se_borra_sin_terminarlo(self):
        with TemporaryDirectory() as tmp:
            root, _, _, _ = _plan_un_bloque(tmp, "reutilizado")
            vivo = self.vivo()
            antes = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
            self.escribir_pid(root, vivo.pid, antes)   # el archivo es anterior a la creación del proceso
            with patch.object(campana_v3, "arranque_sistema_utc", return_value=None), \
                    patch.object(campana_v3, "matar_arbol") as matar:
                _ejecutar(root, lambda *a: FalsoProceso(1), terminar_huerfanos=True)
            matar.assert_not_called()
            self.assertIsNone(vivo.poll())
            obsoleto = campana_v3.leer_filas(root / "sesiones.jsonl")[0]["pids_obsoletos"]
            self.assertIn("reutilizado", obsoleto[0]["motivo"])

    def test_motivo_de_un_pid_obsoleto(self):
        motivo = campana_v3._motivo_pid_obsoleto
        sin_creacion = lambda pid: None
        self.assertIsNone(motivo({"pid": 5}, "2026-11-21T08:00:00+00:00", sin_creacion))   # sin hora: como hoy
        self.assertIsNone(motivo({"pid": 5, "tiempo_utc": "ilegible"}, "2026-11-21T08:00:00+00:00", sin_creacion))
        self.assertIsNone(motivo({"pid": 5, "tiempo_utc": "2026-11-22T00:00:00+00:00"}, None, sin_creacion))
        self.assertIn("arranque", motivo({"pid": 5, "tiempo_utc": "2026-11-20T00:00:00+00:00"},
                                         "2026-11-21T08:00:00+00:00", sin_creacion))
        creado = lambda pid: "2026-11-22T00:00:03+00:00"
        self.assertIsNone(motivo({"pid": 5, "tiempo_utc": "2026-11-22T00:00:02+00:00"}, None, creado))   # margen
        self.assertIn("reutilizado", motivo({"pid": 5, "tiempo_utc": "2026-11-22T00:00:00+00:00"}, None, creado))


class VerificarYExportar(unittest.TestCase):
    """R5: `exportar` escribe su propia verificación (verificacion_exportacion.json) sin pisar la del paso 5. R4: el ZIP
    custodia la historia operativa, con AUDITORIA.json y su comprobación. R6: `verificar --datos-olist DIR` busca cada
    .npz y su manifiesto por nombre en DIR y exige el SHA-256 del plan."""

    def test_verificar_escribe_en_el_destino_pedido(self):
        with TemporaryDirectory() as tmp:
            root, _, _, _ = _plan_un_bloque(tmp, "destino")
            _ejecutar(root)
            campana_v3.verificar(root, codigo=False, destino="otra.json")
            self.assertTrue((root / "otra.json").is_file())
            self.assertFalse((root / "verificacion.json").exists())
            campana_v3.verificar(root, codigo=False)
            self.assertTrue((root / "verificacion.json").is_file())
            with self.assertRaises(ValueError):
                campana_v3.verificar(root, codigo=False, destino="../fuera.json")

    def test_exportar_no_pisa_la_verificacion_y_custodia_la_historia(self):
        with TemporaryDirectory() as tmp:
            root, plan, plan_sha, _ = _plan_un_bloque(tmp, "custodia")
            bloque = plan["bloques"][0]
            prefijo = f"bloques/{bloque['id']}/"
            fallidos = []

            def falla_una_vez(root_, sha_, bloque_, intento, worker):
                if not fallidos:
                    fallidos.append(intento)
                    carpeta = root_ / "bloques" / bloque_["id"] / f"intento-{intento}"
                    carpeta.mkdir(parents=True)
                    (carpeta / "soluciones.jsonl").write_text("{}\n", encoding="utf-8")
                    return FalsoProceso(1)
                return _lanzador_en_proceso()(root_, sha_, bloque_, intento, worker)

            _ejecutar(root, falla_una_vez)                      # intento-1 sin publicar, intento-2 publicado
            campana_v3.invalidar(root, bloque["id"], "prueba")  # invalidado-intento-2
            _ejecutar(root)                                     # intento-3 publicado
            ruta = root / prefijo / "final" / "bloque.json"
            ruta.write_text(ruta.read_text(encoding="utf-8") + " ", encoding="utf-8")
            _ejecutar(root)                                     # danado-intento-3 apartado, intento-4 publicado
            for _ in range(2):
                campana_v3.calibrar(root, max_workers=2, segundos=1, ejecutor=EjecutorDeCalibracionFalso(1))
            (root / "logs" / "nota.log").write_text("registro\n", encoding="utf-8")
            campana_v3.verificar(root, codigo=True)            # la del paso 5, con código
            antes = (root / "verificacion.json").read_bytes()
            self.assertTrue(json.loads(antes)["codigo_verificado"])
            resultado = campana_v3.exportar(root)
            self.assertEqual((root / "verificacion.json").read_bytes(), antes)
            exportacion = json.loads((root / "verificacion_exportacion.json").read_text(encoding="utf-8"))
            self.assertEqual((exportacion["ok"], exportacion["codigo_verificado"]), (True, False))
            with ZipFile(resultado["zip"]) as paquete:
                nombres = set(paquete.namelist())
                auditoria = json.loads(paquete.read("AUDITORIA.json"))
                for nombre, suma in auditoria["archivos"].items():
                    self.assertEqual(sha256(paquete.read(nombre)).hexdigest(), suma, nombre)
        self.assertEqual(set(auditoria["archivos"]) | {"AUDITORIA.json"}, nombres)
        self.assertEqual(auditoria["plan_sha256"], plan_sha)
        for esperado in ("PLAN_V3.json", "CONFIG_V3.json", "verificacion.json", "verificacion_exportacion.json",
                         "calibracion.json", "errores.jsonl", "sesiones.jsonl", "ESTADO.json", "logs/nota.log",
                         prefijo + "final/soluciones.jsonl", prefijo + "intento-1/soluciones.jsonl",
                         prefijo + "invalidado-intento-2/INVALIDADO.json", prefijo + "danado-intento-3/DANADO.json"):
            self.assertIn(esperado, nombres)
        self.assertEqual(len([n for n in nombres if n.startswith("calibracion-")]), 1)
        self.assertEqual(resultado["archivos"], len(nombres))

    def test_la_comprobacion_del_zip_cubre_los_archivos_nuevos(self):
        with TemporaryDirectory() as tmp:
            root, _, _, _ = _plan_un_bloque(tmp, "comprobacion")
            _ejecutar(root)
            original = ZipFile.write

            def escribir(paquete, ruta, arcname=None, *args, **kwargs):
                if str(arcname).endswith("sesiones.jsonl"):
                    return paquete.writestr(arcname, b"alterado\n")
                return original(paquete, ruta, arcname, *args, **kwargs)

            with patch.object(ZipFile, "write", escribir):
                with self.assertRaisesRegex(ValueError, "sesiones.jsonl"):
                    campana_v3.exportar(root)
            self.assertEqual(list((root / "exports").glob("*.zip*")), [])

    def test_un_final_sin_recibo_hace_fallar_verificar(self):
        with TemporaryDirectory() as tmp:
            root, plan, _, _ = _plan_un_bloque(tmp, "sin_recibo")
            _ejecutar(root)
            (root / "bloques" / plan["bloques"][0]["id"] / "final" / "READY.json").unlink()
            informe = campana_v3.verificar(root, codigo=False)
        self.assertFalse(informe["ok"])
        self.assertTrue(any("sin READY.json" in e for e in informe["errores"]), informe["errores"])

    def test_verificar_con_los_datos_en_otra_carpeta(self):
        with TemporaryDirectory() as tmp:
            npz = Path(crear_npz(tmp))
            manifiesto = npz.with_suffix(".manifest.json")
            manifiesto.write_text('{"origen": "prueba"}\n', encoding="utf-8")
            config = Path(tmp) / "datos.json"
            config.write_text(json.dumps(config_olist(npz, ids="0", brazos=["hgs", "km1-hgs"], workers=1)),
                              encoding="utf-8")
            plan, _ = campana_v3.preparar("olist", Path(tmp) / "datos", config)
            root = Path(tmp) / "datos"
            _ejecutar(root)
            self.assertEqual(len(plan["hashes"]["datos"]), 2)
            otra = Path(tmp) / "otra_maquina"
            otra.mkdir()
            for ruta in (npz, manifiesto):   # en otra máquina, las rutas absolutas del plan no existen
                shutil.copy2(ruta, otra / ruta.name)
                ruta.rename(ruta.with_name(ruta.name + ".lejos"))
            sin = campana_v3.verificar(root, codigo=False)
            self.assertFalse(sin["ok"])
            con = campana_v3.verificar(root, codigo=False, datos_olist=otra)
            self.assertTrue(con["ok"], con["errores"])
            self.assertEqual((con["completa"], con["datos_olist"]), (True, str(otra.resolve())))
            copia = otra / npz.name
            copia.write_bytes(copia.read_bytes() + b"x")
            alterado = campana_v3.verificar(root, codigo=False, datos_olist=otra)
            self.assertFalse(alterado["ok"])
            self.assertTrue(any("hash distinto" in e and npz.name in e for e in alterado["errores"]), alterado["errores"])
            copia.unlink()
            falta = campana_v3.verificar(root, codigo=False, datos_olist=otra)
            self.assertTrue(any(e.startswith("falta") and npz.name in e for e in falta["errores"]), falta["errores"])
            shutil.copy2(npz.with_name(npz.name + ".lejos"), copia)
            with redirect_stdout(io.StringIO()):
                codigo = campana_v3.main(["verificar", "--root", str(root), "--omitir-codigo", "--datos-olist", str(otra)])
            self.assertEqual(codigo, 0)


if __name__ == "__main__":
    unittest.main()

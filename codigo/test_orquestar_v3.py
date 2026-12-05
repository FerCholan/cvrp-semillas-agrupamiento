"""Pruebas del orquestador v3: configuraciones, decisiones, abortos, idempotencia y flujo completo con un simulador.

El simulador reemplaza a los subprocesos: escribe planes, calibraciones y soluciones sintéticas con la misma forma que
las reales, así que no se corre ninguna campaña ni se usa el procesador. La verificación previa de la máquina, el
muestreador de condiciones y la lectura de la corriente también se inyectan: ninguna prueba mide la máquina real.
"""
import contextlib
import copy
import hashlib
import inspect
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest import mock

import campana_v3
import condiciones_v3
import orquestar_v3 as oq
from analizar_v3 import parsear_brazo
from test_v3_nucleo import registro_32b_sin_eventos

# Enmienda c10.21 (02/12/2026): en producción P_FIJO = 1 en los dos bancos. Las pruebas existentes ejercitan el
# mecanismo de P medido, que sigue en el código y vuelve a regir con P_FIJO = None; las de la enmienda fijan P_FIJO
# explícitamente.
P_FIJO_PRODUCCION = getattr(oq, "P_FIJO", None)
# Enmienda c10.23 (02/12/2026): en producción, hgs_def_infactible_a_20s es una advertencia (False). Las pruebas
# existentes ejercitan el aborto, que sigue en el código y vuelve a regir con True; las de la enmienda fijan False.
ABORTA_20S_PRODUCCION = getattr(oq, "FACTIBILIDAD_20S_ABORTA", None)


def setUpModule():
    oq.P_FIJO = None
    oq.FACTIBILIDAD_20S_ABORTA = True


def tearDownModule():
    oq.P_FIJO = P_FIJO_PRODUCCION
    oq.FACTIBILIDAD_20S_ABORTA = ABORTA_20S_PRODUCCION

RAIZ_REAL = Path(__file__).resolve().parent.parent
# Iteraciones de ACS-def explícitas con ACS dentro de la familia en los dos estratos primarios (m = 16). Desde F2,
# una lista vacía significa "sin datos" y deja ACS fuera (falla cerrada).
ACS_DENTRO = [{"estrato": e, "n": 8, "acs_en_familia_primaria": True} for e in ("sp-100", "sp-500")]
# Estado de git falso: las pruebas de flujo no consultan el git real (solo lo hace Entorno.test_estado_git_...).
GIT_FALSO = {"commit": "f" * 40, "arbol_limpio": True, "sin_rastrear": []}
# Verificación previa de una máquina limpia (I4): las pruebas no miden la máquina real.
VERIFICACION_OK = {"ok": True, "motivos": [], "medidas": {"ocupacion_media": 0.01}}
# Cifras de EARLI completas (D-4): sin ellas G3 no congela.
EARLI_COMPLETO = {"fuente": {"referencia": "arXiv 2504.06126", "tabla_o_figura": "Tabla 2", "pagina": 7},
                  "presupuestos_s": [1, 6, 20], "estratos": ["sp-100", "sp-500"],
                  "brecha_hgs_def": {"sp-100": {"1": 2.5}}, "efecto_vecino_mas_cercano": {"sp-100": {"1": -0.4}}}
# Registros de 32 bits sin eventos (función común de la sección 7 de la especificación de la revisión 3.5), una sola vez.
REGISTRO_HGS = registro_32b_sin_eventos()
REGISTRO_ACS = registro_32b_sin_eventos(acs=True)
# Intervalo de todos los bloques del simulador.
INICIO_BLOQUE, FIN_BLOQUE = "2026-11-25T01:00:00+00:00", "2026-11-25T01:00:30+00:00"
# Perfil real reducido para las pruebas de flujo: con la enmienda c10.25, una evaluación del perfil real tiene 356
# bloques (824 con D-1), y en este equipo cada archivo que el simulador escribe o las marcas leen cuesta más de 1 ms.
# Los tamaños reales los prueban Configuraciones y PerfilHumo con las funciones puras; las pruebas de flujo no dependen
# de ellos (por eso este perfil conserva una instancia de SP-200, que la evaluación de c10.25 ya no corre).
PERFIL_RAPIDO = {"db_ids": "0-3", "ev_cvrplib_replicas": [201, 202, 203],
                 "ev_olist": [("sp", 100, "test", "0-3"), ("sp", 500, "test", "0-3"), ("sp", 200, "test", "0"),
                              ("rio", 100, "test", "0"), ("rio", 500, "test", "0")]}


def perfil_rapido(caso):
    """Aplica PERFIL_RAPIDO a oq.PERFIL_REAL mientras dura la prueba."""
    parche = mock.patch.dict(oq.PERFIL_REAL, PERFIL_RAPIDO)
    parche.start()
    caso.addCleanup(parche.stop)


def git_falso(raiz):
    return dict(GIT_FALSO)


def sha(ruta):
    return hashlib.sha256(Path(ruta).read_bytes()).hexdigest()


def armar_raiz(base):
    raiz = Path(base) / "proyecto"
    (raiz / "piloto_g2").mkdir(parents=True)
    for plantilla in ("calibracion_olist.json", "calibracion_cvrplib.json"):
        shutil.copy2(RAIZ_REAL / "piloto_g2" / plantilla, raiz / "piloto_g2" / plantilla)
    (raiz / "verificacion").mkdir()
    (raiz / "verificacion" / "earli_referencia.json").write_text(json.dumps(EARLI_COMPLETO), encoding="utf-8")
    return raiz


def armar_congelada(base):
    """Campaña congelada falsa (R10): una carpeta con su ZIP en exports/ y el .sha256 al lado."""
    carpeta = Path(base) / "congelada"
    exportes = carpeta / "exports"
    if not exportes.is_dir():
        exportes.mkdir(parents=True)
        zip_ = exportes / "CVRP-AMPLIACION-x.zip"
        zip_.write_bytes(b"zip congelado")
        (exportes / "CVRP-AMPLIACION-x.zip.sha256").write_text(f"{sha(zip_)}  {zip_.name}\n", encoding="utf-8")
    return carpeta


def opcion(comando, nombre):
    return comando[comando.index(nombre) + 1]


def registro_32b(acs=False, *, srex=0, r1=0, r2=0, desborde=False, t_cert=None):
    """El registro de 32 bits de una fila sintética, con los eventos y las activaciones pedidos (coherente con la
    sección 3 de la especificación: n y primera, t_cert y t_activacion)."""
    a = copy.deepcopy(REGISTRO_ACS if acs else REGISTRO_HGS)
    certificados, activaciones = [], []
    for tipo, n, t in (("r1", r1, 1.0), ("r2", r2, 1.5), ("srex", srex, 2.0)):
        if n and tipo in a:
            a[tipo] = {"n": n, "primera": {"iteracion": 5, "segundos": t + 0.1, "t_cert": t}}
            (certificados if tipo == "srex" else activaciones).append(t)
    if desborde and not acs:
        a["poblacion"]["evento"] = {"iteracion": 50, "segundos": 9.0, "t_cert": 8.0, "origen": "nativa"}
        certificados.append(8.0)
    a["t_cert"] = t_cert if t_cert is not None else (min(certificados) if certificados and not acs else None)
    a["t_activacion"] = min(activaciones) if activaciones else None
    return a


def fila_sintetica(instancia, metodo, costo, *, semilla_factible=True, desborde=False, factible=True, eventos=None,
                   t_cert=None, segundos=0.5):
    p = parsear_brazo(metodo)
    detalle = {"mejor_factible": [{"segundos": segundos, "costo": costo}] if factible else [],
               "desborde_detectado": desborde, "segundos_semillas": 0.1 if p["dosis"] else 0.0}
    if p["dosis"]:
        detalle.update(semilla_inyectada=True, hay_semilla_factible=semilla_factible,
                       semillas=[{"factible": semilla_factible, "camino": "cercano", "rondas_reparacion": 0}])
    if p["meta"] == "hgs" or (p["meta"] == "acs" and p["dosis"]):
        detalle["aritmetica_32b"] = registro_32b(p["meta"] == "acs", desborde=desborde, t_cert=t_cert,
                                                 **(eventos or {}))
        if p["meta"] == "hgs":
            detalle["segundos_desborde"] = 9.0 if desborde else None
            detalle["inicio_hgs_s"] = 0.2
    if p["meta"] == "acs":
        # I3: como las filas reales del puente, [segundos, colonias, hormigas]; 30 colonias a los 6 s.
        detalle.update(cpu_jvm_s=19.6, segundos_worker=19.8, progreso=[[1.0, 5, 50], [6.0, 30, 300], [19.9, 100, 1000]])
    fila = {"instancia": instancia, "metodo": metodo, "semilla": 1, "semilla_replica": 1,
            "factible": factible, "costo": costo if factible else None,
            "costo_eval": float(costo) if factible else None,
            "iteraciones": 100 if p["meta"] == "acs" else 50, "segundos": 20.0,
            "cpu_python_s": 19.9 if p["meta"] == "hgs" else 0.2, "ac_inicio": 1, "ac_fin": 1,
            "ocupacion_sistema": 0.05, "detalle": detalle}
    if metodo in campana_v3.DETERMINISTAS:
        # Como en una máquina limpia real (corrección del 01/12/2026): Clarke-Wright dura milisegundos, menos que el paso
        # de GetSystemTimes (15,6 ms), así que su ocupación sale None o es ruido entre 0 y 1.
        fila.update(segundos=0.012, cpu_python_s=0.01, ocupacion_sistema=None if ord(instancia[-1]) % 2 else 1.0)
    return fila


class Simulador:
    """Hace el papel de campana_v3.py y analizar_v3.py. Registra cada llamada.

    Además de los ganchos de siempre: ``eventos`` (eventos de 32 bits por fila), ``coherente`` (si la calibración k de
    un banco es coherente), ``condiciones`` (campos de condiciones de una fila en la vez k que corre su bloque),
    ``fallar_bloque`` (un bloque que no se publica en la vez k), ``codigo`` y ``analisis`` (hashes del plan) y
    ``t_cert`` (instante certificado de una fila)."""

    def __init__(self, p=5, costo=None, desborde=None, semilla_factible=None, infactible=None, fallar=None, salidas=None,
                 eventos=None, coherente=None, condiciones=None, fallar_bloque=None, codigo=None, analisis=None,
                 t_cert=None, segundos=None):
        self.salidas = salidas
        self.p = p
        self.costo = costo or (lambda instancia, metodo, eps: 100)
        self.desborde = desborde or (lambda instancia, metodo: False)
        self.semilla_factible = semilla_factible or (lambda instancia, metodo: True)
        self.infactible = infactible or (lambda instancia, metodo: False)
        self.fallar = fallar or (lambda accion, carpeta: False)
        self.eventos = eventos or (lambda instancia, metodo: None)
        self.coherente = coherente or (lambda banco, vez: True)
        self.condiciones = condiciones or (lambda instancia, metodo, vez: {})
        self.fallar_bloque = fallar_bloque or (lambda carpeta, id_bloque, vez: False)
        self.codigo = codigo or (lambda carpeta: {"piloto.py": "abc"})
        self.analisis = analisis or (lambda carpeta: campana_v3.hashes_analisis())
        self.t_cert = t_cert or (lambda instancia, metodo: None)
        self.segundos = segundos or (lambda instancia, metodo: 0.5)
        self.llamadas = []
        self.configs = {}
        self.veces = Counter()
        self.calibraciones = Counter()
        self.invalidados = []

    def acciones(self):
        return [(Path(c[1]).name, c[2]) for c in self.llamadas]

    def __call__(self, comando, cwd, log):
        self.llamadas.append(list(comando))
        script = Path(comando[1]).name
        if script == "analizar_v3.py":
            if self.fallar("analizar", Path(opcion(comando, "--salida"))):
                return 1
            return self.analizar(comando)
        accion = comando[2]
        carpeta = Path(opcion(comando, "--root")) if "--root" in comando else Path(opcion(comando, "--salida"))
        if self.fallar(accion, carpeta):
            return 1
        return getattr(self, accion)(comando)

    def preparar(self, comando):
        banco, salida = opcion(comando, "--banco"), Path(opcion(comando, "--salida"))
        config = json.loads(Path(opcion(comando, "--config")).read_text(encoding="utf-8"))
        norma = campana_v3.normalizar_config(banco, config)
        bloques = [{"id": f"{campana_v3._nombre(spec)}__s{semilla}", "instancia": campana_v3._nombre(spec),
                    "estrato": "x", "brazos": norma["brazos"]}
                   for spec in norma["instancias"] for semilla in norma["replicas"][campana_v3._nombre(spec)]]
        config_sha = hashlib.sha256(json.dumps(config, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
        plan = {"banco": banco, "instancias": [campana_v3._nombre(s) for s in norma["instancias"]],
                "brazos": norma["brazos"], "eps_factor": norma["eps_factor"], "workers": norma["workers"],
                "puntos_control": norma["puntos_control"],
                "bloques": bloques, "hashes": {"codigo": self.codigo(salida), "analisis": self.analisis(salida),
                                               "configuracion": {"config_sha256": config_sha}},
                "entorno": {"distribuciones_sha256": "d" * 64, "python_base": "C:/Python310"}}
        salida.mkdir(parents=True)
        (salida / "PLAN_V3.json").write_text(json.dumps(plan), encoding="utf-8")
        self.configs[str(salida)] = norma
        return 0

    def calibrar(self, comando):
        # Como campana_v3.calibrar: archiva el calibracion.json anterior y escribe el nuevo con su coherencia.
        carpeta = Path(opcion(comando, "--root"))
        banco = json.loads((carpeta / "PLAN_V3.json").read_text(encoding="utf-8"))["banco"]
        self.calibraciones[banco] += 1
        actual = carpeta / "calibracion.json"
        if actual.exists():
            actual.rename(carpeta / f"calibracion-{len(list(carpeta.glob('calibracion-*.json'))) + 1:03d}.json")
        archivadas = sorted(p.name for p in carpeta.glob("calibracion-*.json"))
        coherente = self.coherente(banco, self.calibraciones[banco])
        actual.write_text(json.dumps({
            "P_elegido": self.p, "regla": "monotona", "segundos": 10, "instancias": ["a"], "ips_base_P1": [100.0],
            "niveles": [{"P": 1, "perdida_media": 0.0}, {"P": 2, "perdida_media": 0.05}],
            "coherente": coherente, "coherencia": 0.01 if coherente else 0.2,
            "motivos_incoherencia": [] if coherente else ["la línea base final difiere de la inicial"],
            "intento": len(archivadas) + 1, "archivadas": archivadas,
            "tiempo_utc": "2026-11-25T00:00:00+00:00"}), encoding="utf-8")
        return 0

    def ejecutar(self, comando):
        carpeta = Path(opcion(comando, "--root"))
        plan = json.loads((carpeta / "PLAN_V3.json").read_text(encoding="utf-8"))
        eps = plan["eps_factor"]
        fallo = False
        for bloque in plan["bloques"]:
            final = carpeta / "bloques" / bloque["id"] / "final"
            if final.exists():
                continue
            self.veces[(str(carpeta), bloque["id"])] += 1
            vez = self.veces[(str(carpeta), bloque["id"])]
            if self.fallar_bloque(carpeta, bloque["id"], vez):
                fallo = True
                continue
            filas = []
            for posicion, brazo in enumerate(bloque["brazos"]):
                instancia = bloque["instancia"]
                fila = fila_sintetica(
                    instancia, brazo, self.costo(instancia, brazo, eps),
                    semilla_factible=self.semilla_factible(instancia, brazo),
                    desborde=self.desborde(instancia, brazo), factible=not self.infactible(instancia, brazo),
                    eventos=self.eventos(instancia, brazo), t_cert=self.t_cert(instancia, brazo),
                    segundos=self.segundos(instancia, brazo))
                fila.update(bloque=bloque["id"], posicion=posicion, inicio_utc=INICIO_BLOQUE, fin_utc=FIN_BLOQUE,
                            **self.condiciones(instancia, brazo, vez))
                filas.append(fila)
            final.mkdir(parents=True)
            (final / "READY.json").write_text(json.dumps({"intento": f"intento-{vez}"}), encoding="utf-8")
            (final / "soluciones.jsonl").write_text("\n".join(json.dumps(f) for f in filas) + "\n", encoding="utf-8")
            (final / "bloque.json").write_text(json.dumps({
                "bloque": bloque, "intento": vez, "inicio_utc": INICIO_BLOQUE, "fin_utc": FIN_BLOQUE,
                "segundos_totales": 30.0, "sonda_inicio": {"iteraciones": 400, "segundos": 0.29, "cpu_s": 0.29},
                "sonda_fin": {"iteraciones": 400, "segundos": 0.30, "cpu_s": 0.30},
                "iteraciones_por_segundo": {b: 50.0 for b in bloque["brazos"]}}), encoding="utf-8")
        return 1 if fallo else 0

    def invalidar(self, comando):
        carpeta, id_bloque = Path(opcion(comando, "--root")), opcion(comando, "--id")
        final = carpeta / "bloques" / id_bloque / "final"
        intento = json.loads((final / "READY.json").read_text(encoding="utf-8"))["intento"]
        final.rename(final.parent / f"invalidado-{intento}")
        self.invalidados.append((carpeta.name, id_bloque, opcion(comando, "--motivo")))
        return 0

    def verificar(self, comando):
        return 0

    def exportar(self, comando):
        carpeta = Path(opcion(comando, "--root"))
        exportes = carpeta / "exports"
        exportes.mkdir(exist_ok=True)
        zip_ = exportes / f"CVRP-V3-{carpeta.name}-abc.zip"
        zip_.write_bytes(b"zip " + carpeta.name.encode())
        suma = hashlib.sha256(zip_.read_bytes()).hexdigest()
        zip_.with_suffix(".zip.sha256").write_text(f"{suma}  {zip_.name}\n", encoding="utf-8")
        return 0

    def analizar(self, comando):
        salida = Path(opcion(comando, "--salida"))
        salida.mkdir(parents=True, exist_ok=True)
        nombres = self.salidas if self.salidas is not None else [*oq.ANALISIS_ESPERADO, "curvas.png", "basura.txt"]
        for nombre in nombres:
            (salida / nombre).write_text(nombre, encoding="utf-8")
        return 0


class MuestreadorFalso:
    """Muestreador inyectado: registra en qué archivo anotaría y si se inició y detuvo; no lee la máquina."""

    def __init__(self, ruta):
        self.ruta = Path(ruta)
        self.iniciado = self.detenido = False
        MuestreadorFalso.creados.append(self)

    def iniciar(self):
        self.iniciado = True
        return self

    def detener(self):
        self.detenido = True


MuestreadorFalso.creados = []


def falsos(raiz):
    """Lecturas inyectadas de una máquina limpia, con corriente, y la campaña congelada falsa."""
    return {"verificacion": lambda r: copy.deepcopy(VERIFICACION_OK), "muestreador": MuestreadorFalso,
            "energia": lambda: {"ac": 1, "bateria_pct": 100, "ahorro": 0},
            "congelada": armar_congelada(Path(raiz).parent), "espera_corriente_s": 0}


def orquestador(raiz, simulador, **kwargs):
    kwargs.setdefault("git", git_falso)
    kwargs.setdefault("salida", lambda texto: None)
    for clave, valor in falsos(raiz).items():
        kwargs.setdefault(clave, valor)
    return oq.Orquestador(raiz, runner=simulador, python="PY", **kwargs)


def costo_cal_mejor_y_eps(eps_mejor):
    def costo(instancia, metodo, eps):
        base = 100 - (10 if metodo.endswith("+cal") else 0)
        return base + (0 if eps == eps_mejor else 3)
    return costo


class Configuraciones(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.rutas = oq.Rutas(armar_raiz(self.tmp.name))

    def norma(self, banco, config):
        return campana_v3.normalizar_config(banco, config)

    def test_brazos_olist_por_nivel_y_verificacion(self):
        cal = oq.brazos_olist("calibrada")
        veinte = oq.brazos_olist("20")
        self.assertEqual(len(cal), 15)                     # 14 de la v3.3 más el control RS8 (revisión 3.4)
        self.assertEqual(len(veinte), 15)
        self.assertIn("hgs+cal", cal)
        self.assertNotIn("hgs", cal)
        self.assertIn("hgs", veinte)
        self.assertIn("rs8-hgs+cal", cal)
        self.assertIn("rs8-hgs", veinte)
        self.assertFalse([b for b in veinte if b.endswith("+cal")])
        self.assertTrue({"acs", "km1-acs", "db1-acs", "rc1-acs", "clarke-wright-dirigido"} <= set(cal) & set(veinte))
        self.assertEqual(oq.brazos_olist("calibrada", True)[-1], "hgs")
        self.assertEqual(oq.brazos_olist("20", True)[-1], "hgs+cal")
        self.assertEqual(len(oq.brazos_olist("20", True)), 16)
        self.assertEqual(oq.brazos_olist("20", True),
                         ["hgs", "km1-hgs", "db1-hgs", "rc1-hgs", "km8-hgs", "db8-hgs", "rc8-hgs", "nn1-hgs", "cw1-hgs",
                          "rs8-hgs", "acs", "km1-acs", "db1-acs", "rc1-acs", "clarke-wright-dirigido", "hgs+cal"])

    def test_rs8_entra_en_la_fidelidad_y_la_evaluacion_y_no_en_los_otros_pilotos(self):
        # C1 (revisión 3.4): un solo punto de verdad, campana_v3.BRAZOS_BASE_HGS, con RS8 al final.
        self.assertEqual(campana_v3.BRAZOS_BASE_HGS[-1], "rs8-hgs")
        cvrplib = oq.brazos_cvrplib()
        self.assertEqual(len(cvrplib), 18)
        self.assertIn("rs8-hgs", cvrplib)
        self.assertNotIn("rs8-hgs+cal", cvrplib)          # en CVRPLIB, RS8 solo con el nivel 20
        self.assertIn("rs8-hgs+cal", campana_v3.BRAZOS_OLIST)
        for nivel, rs8 in (("20", "rs8-hgs"), ("calibrada", "rs8-hgs+cal")):
            with self.subTest(nivel=nivel):
                fid = self.norma("olist", oq.config_fidelidad_olist(self.rutas, nivel, 5, 1.0))
                self.assertEqual([b for b in fid["brazos"] if b.startswith("rs8")], [rs8])
                self.assertEqual([b for b in oq.brazos_olist(nivel, True) if b.startswith("rs8")], [rs8])
        for config in (oq.config_fidelidad_cvrplib(5), oq.config_eval_cvrplib(5)):
            self.assertIn("rs8-hgs", self.norma("cvrplib", config)["brazos"])
        for config in (oq.config_penalizacion(self.rutas, 4), oq.config_dbscan(self.rutas, 1.0, "20", 5),
                       oq.config_dbscan(self.rutas, 1.0, "calibrada", 5), oq.config_calibracion(self.rutas, "olist"),
                       oq.config_calibracion(self.rutas, "cvrplib")):
            self.assertFalse([b for b in config["brazos"] if "rs8" in b])
        # El calentamiento sigue siendo con KM1: RS8 va al final de la lista de HGS.
        for brazos in (cvrplib, oq.brazos_olist("20", True)):
            self.assertEqual(campana_v3._brazos_calentamiento({"brazos": brazos}), ["km1-hgs", "km1-acs"])

    def test_configuraciones_del_piloto_son_validas_y_con_los_tamanos_pedidos(self):
        pen = self.norma("olist", oq.config_penalizacion(self.rutas, 4))
        self.assertEqual(len(pen["instancias"]), 32)
        self.assertEqual(pen["brazos"], ["hgs", "hgs+cal"])
        self.assertEqual((pen["presupuesto_s"], pen["puntos_control"], pen["workers"]), (20, [1, 6, 20], 4))
        self.assertEqual({s["estrato"] for s in pen["instancias"]}, {"sp-500-validation", "sp-100-validation"})
        for nivel, brazo in (("20", "db8-hgs"), ("calibrada", "db8-hgs+cal")):
            for factor in oq.FACTORES_DBSCAN:
                db = self.norma("olist", oq.config_dbscan(self.rutas, factor, nivel, 5))
                self.assertEqual(db["brazos"], [brazo])
                self.assertEqual((len(db["instancias"]), db["presupuesto_s"], db["puntos_control"], db["eps_factor"]),
                                 (64, 6, [1, 6], factor))
        fid = self.norma("olist", oq.config_fidelidad_olist(self.rutas, "calibrada", 5, 1.5))
        self.assertEqual((len(fid["instancias"]), len(fid["brazos"]), fid["eps_factor"]), (16, 15, 1.5))
        fc = self.norma("cvrplib", oq.config_fidelidad_cvrplib(5))
        self.assertEqual((fc["instancias"], fc["replicas"]["X-n120-k6"], len(fc["brazos"])),
                         (["X-n120-k6", "X-n351-k40"], [101, 102], len(campana_v3.BRAZOS_CVRPLIB)))

    def test_configuraciones_de_evaluacion(self):
        familia, _ = __import__("analizar_piloto_g2").familia_primaria_sugerida({"brazo_elegido": "hgs"}, ACS_DENTRO)
        self.assertEqual(len(familia), 16)
        decisiones = {"P_olist": 5, "P_cvrplib": 4, "nivel_penalizacion": "20", "eps_factor": 0.75,
                      "familia_primaria": familia}
        olist = self.norma("olist", oq.config_eval_olist(self.rutas, decisiones))
        # Enmienda c10.25 (02/12/2026, evaluación de una noche): SP-100 y SP-500 con 128 instancias de prueba cada uno
        # (ids 0 a 127), Río-100 y Río-500 con 32 (ids 0 a 31) y sin SP-200; 7 s y puntos [1, 6]. Con D-1 (24/11/2026)
        # eran 256 + 256 + 64 + 64 + 64 = 704 instancias, 20 s y puntos [1, 6, 20].
        self.assertEqual(len(olist["instancias"]), 320)
        conteo = {}
        for spec in olist["instancias"]:
            conteo[spec["estrato"]] = conteo.get(spec["estrato"], 0) + 1
        self.assertEqual(conteo, {"sp-100-test": 128, "sp-500-test": 128, "rio-100-test": 32, "rio-500-test": 32})
        for estrato, n in conteo.items():
            self.assertEqual(sorted(s["problem_id"] for s in olist["instancias"] if s["estrato"] == estrato),
                             list(range(n)))
        self.assertEqual((olist["presupuesto_s"], olist["puntos_control"]), (7, [1, 6]))
        self.assertEqual((olist["eps_factor"], olist["workers"], olist["semilla_orden"]), (0.75, 5, 202))
        self.assertEqual(olist["brazos"], oq.brazos_olist("20", True))
        self.assertEqual(olist["familia_primaria"], familia)
        self.assertIn("km8-hgs", {f["tratamiento"] for f in olist["familia_primaria"]})
        # c10.25: las 12 instancias de CVRPLIB con las réplicas 201, 202 y 203 (36 bloques), 9 s y puntos [2, 8]. Antes
        # eran las réplicas 201 a 210 (120 bloques), 20 s y puntos [2, 8, 20].
        cvrplib = self.norma("cvrplib", oq.config_eval_cvrplib(4))
        self.assertEqual(len(cvrplib["instancias"]), 12)
        self.assertTrue(all(r == [201, 202, 203] for r in cvrplib["replicas"].values()))
        self.assertEqual(sum(len(r) for r in cvrplib["replicas"].values()), 36)
        self.assertEqual((cvrplib["presupuesto_s"], cvrplib["puntos_control"]), (9, [2, 8]))
        self.assertEqual((cvrplib["eps_factor"], cvrplib["workers"], cvrplib["semilla_orden"]), (1.0, 4, 201))
        # El texto de condiciones del plan sale del perfil: ya no dice «réplicas 201 a 210».
        self.assertIn("12 instancias, réplicas 201 a 203,", cvrplib["condiciones"])

    def test_enmienda_c10_25_los_puntos_de_la_evaluacion_caben_en_su_presupuesto(self):
        # Con PERFIL_REAL, ninguna configuración de evaluación trae un punto de control mayor que su presupuesto, y las
        # dos conservan el punto focal del análisis: el contraste principal sigue a 6 s (8 s en CVRPLIB).
        focal = __import__("analizar_v3").PUNTO_FOCAL
        decisiones = {"P_olist": 1, "P_cvrplib": 1, "nivel_penalizacion": "20", "eps_factor": 1.0,
                      "familia_primaria": []}
        configs = {"olist": oq.config_eval_olist(self.rutas, decisiones, oq.PERFIL_REAL),
                   "cvrplib": oq.config_eval_cvrplib(1, oq.PERFIL_REAL)}
        for banco, config in configs.items():
            with self.subTest(banco=banco):
                norma = self.norma(banco, config)
                self.assertLessEqual(max(norma["puntos_control"]), norma["presupuesto_s"])
                self.assertIn(focal[banco], norma["puntos_control"])
        self.assertEqual((configs["olist"]["presupuesto_s"], configs["olist"]["puntos_control"]), (7, [1, 6]))
        self.assertEqual((configs["cvrplib"]["presupuesto_s"], configs["cvrplib"]["puntos_control"]), (9, [2, 8]))

    def test_enmienda_c10_25_un_punto_de_control_mayor_que_el_presupuesto_es_un_error(self):
        # campana_v3.normalizar_config no compara los puntos de control con el presupuesto: sin esta guarda, una
        # evaluación de 7 s con el punto 20 publicaría como lectura «a 20 s» la del final de la corrida.
        decisiones = {"P_olist": 1, "P_cvrplib": 1, "nivel_penalizacion": "20", "eps_factor": 1.0,
                      "familia_primaria": []}
        sin_guarda = self.norma("cvrplib", {"presupuesto_s": 9, "puntos_control": [2, 8, 20]})
        self.assertEqual((sin_guarda["presupuesto_s"], sin_guarda["puntos_control"]), (9, [2, 8, 20]))
        with mock.patch.dict(oq.PERFIL_REAL, {"ev_puntos_olist": [1, 6, 20]}):
            with self.assertRaisesRegex(oq.ErrorOrquestacion, r"olist.*\[20\].*presupuesto de 7 s"):
                oq.config_eval_olist(self.rutas, decisiones)
        with mock.patch.dict(oq.PERFIL_REAL, {"ev_puntos_cvrplib": [2, 8, 20]}):
            with self.assertRaisesRegex(oq.ErrorOrquestacion, r"cvrplib.*\[20\].*presupuesto de 9 s"):
                oq.config_eval_cvrplib(1)
        with mock.patch.dict(oq.PERFIL_REAL, {"ev_presupuesto": 5, "ev_presupuesto_cvrplib": 1}):
            with self.assertRaisesRegex(oq.ErrorOrquestacion, r"olist.*\[6\].*presupuesto de 5 s"):
                oq.config_eval_olist(self.rutas, decisiones)
            with self.assertRaisesRegex(oq.ErrorOrquestacion, r"cvrplib.*\[2, 8\].*presupuesto de 1 s"):
                oq.config_eval_cvrplib(1)
        # Un punto igual al presupuesto es válido (es el caso del humo: 6 s con [1, 6] y 8 s con [2, 8]).
        with mock.patch.dict(oq.PERFIL_REAL, {"ev_presupuesto": 6, "ev_presupuesto_cvrplib": 8}):
            self.assertEqual(oq.config_eval_olist(self.rutas, decisiones)["presupuesto_s"], 6)
            self.assertEqual(oq.config_eval_cvrplib(1)["presupuesto_s"], 8)

    def test_enmienda_c10_25_no_cambia_los_puntos_ni_las_claves_de_g2(self):
        # La enmienda solo cambia las claves ev_ de PERFIL_REAL. PUNTOS_OLIST y PUNTOS_CVRPLIB (los que usa G2) y las
        # claves de G2 (cal_, pen_, db_ y fid_) son las de los pasos de G2 que ya corrieron y se reutilizan.
        self.assertEqual((oq.PUNTOS_OLIST, oq.PUNTOS_CVRPLIB), ([1, 6, 20], [2, 8, 20]))
        self.assertEqual({k: v for k, v in oq.PERFIL_REAL.items() if not k.startswith("ev_")}, {
            "nombre": "real", "cal_max_workers": 5, "cal_segundos": 10, "cal_recortar": False,
            "pen_ids": "0-15", "pen_presupuesto": 20, "pen_puntos": [1, 6, 20],
            "factores": (0.5, 0.75, 1.0, 1.5, 2.0), "db_ids": "0-63", "db_presupuesto": 6, "db_puntos": [1, 6],
            "fid_ids": "0-7", "fid_presupuesto": 20, "fid_puntos_olist": [1, 6, 20],
            "fid_cvrplib_instancias": ["X-n120-k6", "X-n351-k40"], "fid_cvrplib_replicas": [101, 102],
            "fid_cvrplib_presupuesto": 20, "fid_cvrplib_puntos": [2, 8, 20], "p_supuesto": 5})
        self.assertEqual({k: v for k, v in oq.PERFIL_REAL.items() if k.startswith("ev_")}, {
            "ev_olist": [("sp", 100, "test", "0-127"), ("sp", 500, "test", "0-127"),
                         ("rio", 100, "test", "0-31"), ("rio", 500, "test", "0-31")],
            "ev_cvrplib_instancias": None, "ev_cvrplib_replicas": [201, 202, 203],
            "ev_presupuesto": 7, "ev_presupuesto_cvrplib": 9, "ev_puntos_olist": [1, 6], "ev_puntos_cvrplib": [2, 8]})
        # Las configuraciones de G2 siguen con sus 20 s y sus tres puntos, también con el P de producción (c10.21).
        pen = self.norma("olist", oq.config_penalizacion(self.rutas, 1))
        self.assertEqual((len(pen["instancias"]), pen["presupuesto_s"], pen["puntos_control"]), (32, 20, [1, 6, 20]))
        fid = self.norma("olist", oq.config_fidelidad_olist(self.rutas, "calibrada", 1, 1.0))
        self.assertEqual((len(fid["instancias"]), fid["presupuesto_s"], fid["puntos_control"]), (16, 20, [1, 6, 20]))
        fc = self.norma("cvrplib", oq.config_fidelidad_cvrplib(1))
        self.assertEqual((fc["presupuesto_s"], fc["puntos_control"]), (20, [2, 8, 20]))

    def test_la_plantilla_de_calibracion_se_reenraiza(self):
        config = oq.config_calibracion(self.rutas, "olist")
        self.assertTrue(config["estratos"][0]["npz"].startswith(self.rutas.raiz.as_posix()))
        self.assertEqual(oq.reenraizar(["C:/Users/iamja/CVRP-v3/x", 3], Path("D:/otro")), ["D:/otro/x", 3])

    def test_analisis_esperado_incluye_salidas_32b(self):
        # Revisión 3.5 (sección 6 de su especificación): las tres salidas de la aritmética de 32 bits.
        for nombre in ("eventos_32b.csv", "margenes_32b.csv", "sensibilidad_32b.csv"):
            self.assertIn(nombre, oq.ANALISIS_ESPERADO)
        with tempfile.TemporaryDirectory() as tmp:
            for nombre in oq.ANALISIS_ESPERADO:
                if nombre != "margenes_32b.csv":
                    (Path(tmp) / nombre).write_text("x", encoding="utf-8")
            (Path(tmp) / "curvas.png").write_bytes(b"png")
            self.assertEqual(oq.faltantes_analisis(tmp), ["margenes_32b.csv"])

    def test_analisis_esperado_incluye_las_salidas_de_la_ronda_final(self):
        # I13 (G4), I5 (sensibilidad sin bloques marcados, que el paso 6 siempre pide con --marcas) y R20.
        for nombre in ("g4_earli.csv", "contrastes_primarios_sin_marcados.csv", "bloques_v3.csv"):
            self.assertIn(nombre, oq.ANALISIS_ESPERADO)


class Abortos(unittest.TestCase):
    def fid(self, brazo, tasa, estrato="sp-500", n=8):
        return {"estrato": estrato, "brazo": brazo, "n": n, "tasa_semilla_factible": tasa}

    def base(self, **kw):
        defecto = dict(filas=[], filas_penalizacion=[
            fila_sintetica(f"olist-sp-500-validation-{i:03d}", "hgs", 100) for i in range(10)],
            p_olist=5, p_cvrplib=5, brazo_hgs_def="hgs")
        defecto.update(kw)
        return oq.motivos_aborto(**defecto)

    def avisos(self, fidelidad, familia=None):
        familia = familia or [{"estrato": "sp-500", "tratamiento": "km8-hgs", "control": "hgs"}]
        return oq.avisos_semilla(fidelidad, familia)

    def codigos(self, motivos):
        return sorted(m["codigo"] for m in motivos)

    def test_sin_motivos_cuando_todo_cumple(self):
        self.assertEqual(self.base(), [])

    def test_desborde_en_cualquier_corrida(self):
        filas = [fila_sintetica("olist-sp-100-validation-000", "hgs", 100, desborde=True)]
        self.assertEqual(self.codigos(self.base(filas=filas)), ["desborde_detectado"])

    def test_factibilidad_de_hgs_def_a_20s_en_sp500(self):
        malas = [fila_sintetica(f"olist-sp-500-validation-{i:03d}", "hgs", 100, factible=i >= 2) for i in range(10)]
        self.assertEqual(self.codigos(self.base(filas_penalizacion=malas)), ["hgs_def_infactible_a_20s"])
        justo = [fila_sintetica(f"olist-sp-500-validation-{i:03d}", "hgs", 100, factible=i >= 1) for i in range(10)]
        self.assertEqual(self.base(filas_penalizacion=justo), [])
        otros = [fila_sintetica("olist-sp-100-validation-000", "hgs", 100, factible=False)]
        self.assertEqual(self.codigos(self.base(filas_penalizacion=otros)), ["sin_datos_factibilidad_hgs_def"])

    def test_hgs_def_infactible_con_lecturas_certificadas(self):
        # Revisión 3.5 (prueba 42): una corrida cuenta como factible a 20 s solo si tiene un evento de la traza con
        # segundos <= min(20, t_cert). Falla cerrada: una factible a los 15 s con t_cert = 10 s no cuenta.
        def filas(t_cert):
            return [fila_sintetica(f"olist-sp-500-validation-{i:03d}", "hgs", 100, segundos=15.0,
                                   t_cert=t_cert if i < 2 else None) for i in range(10)]
        self.assertEqual(self.codigos(self.base(filas_penalizacion=filas(10.0))), ["hgs_def_infactible_a_20s"])
        self.assertEqual(self.base(filas_penalizacion=filas(15.0)), [])            # t_cert = segundos del evento
        self.assertEqual(self.base(filas_penalizacion=filas(None)), [])            # sin evento: hasta 20 s
        tarde = [fila_sintetica(f"olist-sp-500-validation-{i:03d}", "hgs", 100, segundos=20.5) for i in range(10)]
        self.assertEqual(self.codigos(self.base(filas_penalizacion=tarde)), ["hgs_def_infactible_a_20s"])

    def test_p_menor_que_2_en_cualquier_banco(self):
        self.assertEqual(self.codigos(self.base(p_olist=1)), ["p_menor_que_2"])
        self.assertEqual(len(self.base(p_olist=1, p_cvrplib=1)), 2)

    def test_enmienda_c10_23_la_factibilidad_a_20s_avisa_y_no_aborta(self):
        malas = [fila_sintetica(f"olist-sp-500-validation-{i:03d}", "hgs", 100, factible=i >= 2) for i in range(16)]
        otros = [fila_sintetica("olist-sp-100-validation-000", "hgs", 100, factible=False)]
        buenas = [fila_sintetica(f"olist-sp-500-validation-{i:03d}", "hgs", 100) for i in range(16)]
        with mock.patch.object(oq, "FACTIBILIDAD_20S_ABORTA", False, create=True):
            self.assertEqual(self.base(filas_penalizacion=malas), [])
            # Sin datos sigue abortando: la enmienda no cubre un piloto incompleto.
            self.assertEqual(self.codigos(self.base(filas_penalizacion=otros)), ["sin_datos_factibilidad_hgs_def"])
            # Los demás abortos no cambian.
            desborde = [fila_sintetica("olist-sp-100-validation-000", "hgs", 100, desborde=True)]
            self.assertEqual(self.codigos(self.base(filas=desborde, filas_penalizacion=malas)), ["desborde_detectado"])
            avisos = oq.avisos_factibilidad_20s(malas, "hgs")
            self.assertEqual(self.codigos(avisos), ["hgs_def_infactible_a_20s"])
            self.assertIn("14 de 16", avisos[0]["detalle"])
            self.assertIn("c10.23", avisos[0]["detalle"])
            self.assertEqual(oq.avisos_factibilidad_20s(buenas, "hgs"), [])
        with mock.patch.object(oq, "FACTIBILIDAD_20S_ABORTA", True, create=True):
            self.assertEqual(oq.avisos_factibilidad_20s(malas, "hgs"), [])        # entonces es un aborto, no un aviso

    def test_enmienda_c10_21_p_fijo_no_aborta_por_p(self):
        with mock.patch.object(oq, "P_FIJO", 1, create=True):
            self.assertEqual(self.base(p_olist=1, p_cvrplib=1), [])

    def test_semilla_factible_insuficiente_es_advertencia_y_no_aborto(self):
        # D-2 (decisión del autor del 24/11/2026): menos de 50 % de semillas factibles en un brazo primario de su
        # estrato ya no aborta G2; queda como advertencia registrada en decisiones_g2.json.
        self.assertNotIn("fidelidad", inspect.signature(oq.motivos_aborto).parameters)
        avisos = self.avisos([self.fid("km8-hgs", 0.49)])
        self.assertEqual(self.codigos(avisos), ["semilla_factible_insuficiente"])
        self.assertIn("km8-hgs en sp-500", avisos[0]["detalle"])
        self.assertNotIn("semilla_factible_insuficiente", oq.CODIGOS_CIENTIFICOS)

    def test_entre_50_y_90_no_avisa_es_entrega_parcial(self):
        self.assertEqual(self.avisos([self.fid("km8-hgs", 0.5), self.fid("km8-hgs", 0.75, "sp-100")]), [])

    def test_solo_cuentan_brazos_primarios_y_estratos_primarios(self):
        fidelidad = [self.fid("nn1-hgs", 0.0), self.fid("km8-hgs", 0.0, "rio-500"), self.fid("km8-hgs", 0.0, "X")]
        self.assertEqual(self.avisos(fidelidad), [])

    def test_el_aviso_por_semilla_se_evalua_por_estrato(self):
        # F3: un brazo primario solo en SP-100 no se avisa por su tasa en SP-500 (antes se unían los estratos).
        familia = [{"estrato": "sp-100", "tratamiento": "km1-acs", "control": "acs"},
                   {"estrato": "sp-500", "tratamiento": "km8-hgs", "control": "hgs"}]
        self.assertEqual(self.avisos([self.fid("km1-acs", 0.2, "sp-500")], familia), [])
        self.assertEqual(self.codigos(self.avisos([self.fid("km1-acs", 0.2, "sp-100")], familia)),
                         ["semilla_factible_insuficiente"])
        familia = [{"estrato": "sp-500", "tratamiento": "km8-hgs", "control": "rc8-hgs"}]
        self.assertEqual(self.codigos(self.avisos([self.fid("rc8-hgs", 0.1, "sp-500")], familia)),
                         ["semilla_factible_insuficiente"])
        self.assertEqual(self.avisos([self.fid("rc8-hgs", 0.1, "sp-100")], familia), [])

    def test_rs8_no_entra_en_el_aviso_por_semilla(self):
        # C1 (revisión 3.4): RS8 nunca está en la familia primaria, así que su tasa de semilla no se avisa.
        fidelidad = [self.fid("rs8-hgs", 0.0), self.fid("rs8-hgs+cal", 0.0, "sp-100")]
        self.assertEqual(self.avisos(fidelidad), [])
        familia = [{"estrato": "sp-500", "tratamiento": "km8-hgs", "control": "rs8-hgs"}]
        self.assertEqual(self.codigos(self.avisos(fidelidad, familia)), ["semilla_factible_insuficiente"])

    def test_desborde_de_rs8_aborta_g2_como_cualquier_brazo(self):
        # Revisión 3.5 (prueba 40): sin exención para RS8. Un evento de población aborta en cualquier brazo.
        rs8 = [fila_sintetica("olist-sp-500-validation-000", "rs8-hgs", 100, desborde=True),
               fila_sintetica("X-n120-k6", "rs8-hgs", 100, desborde=True)]
        motivos = self.base(filas=rs8)
        self.assertEqual(self.codigos(motivos), ["desborde_detectado"])
        self.assertEqual(motivos[0]["corridas"], ["X-n120-k6__s1/rs8-hgs", "olist-sp-500-validation-000__s1/rs8-hgs"])
        km8 = fila_sintetica("olist-sp-500-validation-001", "km8-hgs", 100, desborde=True)
        motivos = self.base(filas=[*rs8, km8])
        self.assertEqual(len(motivos), 1)
        self.assertEqual(motivos[0]["detalle"], "3 corridas")
        self.assertFalse(hasattr(oq, "_es_control_rs"))

    def test_eventos_srex_y_activaciones_no_son_motivos(self):
        filas = [fila_sintetica("olist-sp-500-validation-000", "km8-hgs", 100, eventos={"srex": 2, "r1": 1, "r2": 1})]
        self.assertEqual(self.base(filas=filas), [])
        eventos = oq.corridas_con_eventos_32b(filas)
        self.assertEqual(eventos, {"poblacion": [], "srex": ["olist-sp-500-validation-000__s1/km8-hgs"],
                                   "r1": ["olist-sp-500-validation-000__s1/km8-hgs"],
                                   "r2": ["olist-sp-500-validation-000__s1/km8-hgs"]})

    def test_el_paso_2_y_el_paso_6_usan_el_mismo_umbral_y_la_misma_tasa_a_20s(self):
        # I10: la regla del paso 2 (cambio de nivel o aborto) y el control del paso 6 cuentan igual la factibilidad
        # a 20 s (falla cerrada con t_cert) y con el mismo umbral, así que nunca se contradicen.
        import analizar_piloto_g2 as ag
        self.assertEqual(ag.UMBRAL_FACTIBILIDAD_20S, oq.UMBRAL_FACTIBILIDAD_ABORTO)
        filas = [fila_sintetica(f"olist-sp-500-validation-{i:03d}", "hgs", 100, segundos=15.0,
                                t_cert=10.0 if i < 2 else None) for i in range(10)]
        tasa = ag.tasa_factible_certificada(filas, "hgs", "sp-500", 20.0)
        self.assertEqual((tasa["n"], tasa["factibles"]), (10, 8))
        self.assertIn(f"{tasa['tasa']:.3f} de 10", self.base(filas_penalizacion=filas)[0]["detalle"])


class Decisiones(unittest.TestCase):
    def test_con_nivel_20_el_factor_se_decide_con_db8_hgs(self):
        import analizar_piloto_g2 as ag
        filas = [fila_sintetica(f"olist-sp-100-validation-{i:03d}", "db8-hgs", 100 + (2 if f == 0.5 else 0))
                 for f in (0.5, 1.0) for i in range(3)]
        campanas = [{"raiz": "x", "plan": {"eps_factor": f, "banco": "olist"}, "calibracion": None,
                     "filas": [r for r in filas if (r["costo"] == 102) == (f == 0.5)]} for f in (0.5, 1.0)]
        antes = ag.decidir_factor_dbscan(campanas)
        self.assertEqual(antes["estado"], "sin_datos")              # el valor por defecto busca db8-hgs+cal
        penal = [{"raiz": "p", "plan": {"banco": "olist"}, "calibracion": None, "filas": [
            fila_sintetica(f"olist-sp-500-validation-{i:03d}", m, 100) for i in range(4) for m in ("hgs", "hgs+cal")]}]
        res = oq.componer_decisiones(ag, calibraciones=[], penalizacion=penal, dbscan=campanas, fidelidad=[])
        self.assertEqual(res["penalizacion_olist"]["nivel_elegido"], "20")
        self.assertEqual(res["factor_dbscan"]["estado"], "decidido")
        self.assertEqual(res["factor_dbscan"]["factor_elegido"], 1.0)
        self.assertEqual(res["factor_dbscan"]["brazo"], "db8-hgs")

    def test_decisiones_finales_falla_sin_datos(self):
        res = {"penalizacion_olist": {"estado": "sin_datos"}, "factor_dbscan": {"estado": "sin_datos"}}
        with self.assertRaises(oq.ErrorOrquestacion):
            oq.decisiones_finales(res, 5, 5)

    def test_decisiones_publican_eventos_32b_y_desbordes_de_todos_los_brazos(self):
        # Revisión 3.5 (sección 6): `eventos_32b` y `desbordes` sustituyen a `desbordes_control_rs`.
        import analizar_piloto_g2 as ag
        penal = [{"raiz": "p", "plan": {"banco": "olist"}, "calibracion": None, "filas": [
            fila_sintetica(f"olist-sp-500-validation-{i:03d}", m, 100) for i in range(4) for m in ("hgs", "hgs+cal")]}]
        fid = [{"raiz": "f", "plan": {"banco": "olist"}, "calibracion": None, "filas": [
            fila_sintetica("olist-sp-100-validation-000", "rs8-hgs+cal", 100, desborde=True),
            fila_sintetica("olist-sp-100-validation-001", "km8-hgs+cal", 100, eventos={"srex": 1})]}]
        res = oq.componer_decisiones(ag, calibraciones=[], penalizacion=penal, dbscan=[], fidelidad=fid)
        self.assertNotIn("desbordes_control_rs", res)
        self.assertEqual(res["desbordes"], ["olist-sp-100-validation-000__s1/rs8-hgs+cal"])
        tabla = {(e["estrato"], e["brazo"]): e for e in res["eventos_32b"]}
        self.assertEqual(tabla[("sp-100", "km8-hgs+cal")]["con_srex"], 1)
        self.assertEqual(tabla[("sp-100", "rs8-hgs+cal")]["con_poblacion"], 1)
        self.assertEqual(tabla[("sp-500", "hgs")]["n"], 4)


class FlujoCompleto(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.raiz = armar_raiz(self.tmp.name)
        self.rutas = oq.Rutas(self.raiz)
        perfil_rapido(self)

    def correr(self, simulador, metodo="piloto"):
        orq = orquestador(self.raiz, simulador)
        return orq, getattr(orq, metodo)()

    def marcadores(self, fase, pasos):
        return [self.rutas.marcador(fase, n, nombre).is_file() for n, nombre in pasos]

    def test_piloto_con_nivel_calibrado_y_factor_elegido(self):
        sim = Simulador(p=4, costo=costo_cal_mejor_y_eps(1.5))
        orq, codigo = self.correr(sim)
        self.assertEqual(codigo, 0)
        self.assertTrue(all(self.marcadores("g2", oq.PASOS_G2)))
        finales = json.loads(self.rutas.decisiones.read_text(encoding="utf-8"))["decisiones_finales"]
        self.assertEqual((finales["P_olist"], finales["P_cvrplib"], finales["nivel_penalizacion"],
                          finales["eps_factor"], finales["brazo_hgs_def"]), (4, 4, "calibrada", 1.5, "hgs+cal"))
        self.assertEqual(len(finales["familia_primaria"]), 16)
        self.assertTrue(all("+cal" in f["tratamiento"] for f in finales["familia_primaria"] if "hgs" in f["tratamiento"]))
        for nombre in ("decisiones_g2.json", "INFORME_G2.md"):
            self.assertEqual(sha(self.rutas.g2 / nombre), sha(self.rutas.res_g2 / nombre))
        self.assertIn("## 7.", (self.rutas.res_g2 / "INFORME_G2.md").read_text(encoding="utf-8"))
        configs = {Path(opcion(c, "--config")).stem: json.loads(Path(opcion(c, "--config")).read_text(encoding="utf-8"))
                   for c in sim.llamadas if c[2] == "preparar"}
        self.assertEqual(configs["dbscan_eps_0.5"]["brazos"], ["db8-hgs+cal"])
        self.assertEqual(configs["fidelidad_olist"]["eps_factor"], 1.5)
        self.assertEqual(configs["fidelidad_olist"]["workers"], 4)
        self.assertEqual(configs["fidelidad_cvrplib"]["workers"], 4)
        self.assertFalse(self.rutas.aborto.exists())

    def test_piloto_con_nivel_20_usa_brazos_sin_cal(self):
        sim = Simulador()
        orq, codigo = self.correr(sim)
        self.assertEqual(codigo, 0)
        finales = json.loads(self.rutas.decisiones.read_text(encoding="utf-8"))["decisiones_finales"]
        self.assertEqual((finales["nivel_penalizacion"], finales["eps_factor"]), ("20", 1.0))
        dbscan = json.loads((self.rutas.g2 / "configs" / "dbscan_eps_0.5.json").read_text(encoding="utf-8"))
        self.assertEqual(dbscan["brazos"], ["db8-hgs"])
        self.assertFalse([b for b in json.loads((self.rutas.g2 / "configs" / "fidelidad_olist.json").read_text(
            encoding="utf-8"))["brazos"] if b.endswith("+cal")])

    def test_piloto_es_idempotente(self):
        sim = Simulador()
        self.correr(sim)
        llamadas = len(sim.llamadas)
        self.assertGreater(llamadas, 10)
        orq, codigo = self.correr(sim)
        self.assertEqual(codigo, 0)
        self.assertEqual(len(sim.llamadas), llamadas)

    def test_reanuda_desde_el_paso_interrumpido(self):
        sim = Simulador(fallar=lambda accion, carpeta: accion == "ejecutar" and carpeta.name == "dbscan_eps_1.0")
        _, codigo = self.correr(sim)
        self.assertEqual(codigo, 2)
        self.assertEqual(self.marcadores("g2", oq.PASOS_G2), [True, True, False, False, False, False])
        sim2 = Simulador()
        _, codigo = self.correr(sim2)
        self.assertEqual(codigo, 0)
        self.assertNotIn(("campana_v3.py", "calibrar"), sim2.acciones())
        self.assertFalse(any(c[2] == "preparar" and Path(opcion(c, "--salida")).name == "penalizacion"
                             for c in sim2.llamadas))
        self.assertFalse(self.rutas.aborto.exists())

    def abortado(self, sim):
        _, codigo = self.correr(sim)
        self.assertEqual(codigo, 2)
        aborto = json.loads(self.rutas.aborto.read_text(encoding="utf-8"))
        self.assertFalse(self.rutas.marcador("g2", "6", "verificacion").is_file())
        return {m["codigo"] for m in aborto["motivos"]}

    def test_aborta_por_bloque_fallido(self):
        sim = Simulador(fallar=lambda accion, carpeta: accion == "ejecutar" and carpeta.name == "penalizacion")
        self.assertEqual(self.abortado(sim), {"bloque_fallido"})

    def test_aborta_por_desborde(self):
        sim = Simulador(desborde=lambda i, m: m in ("hgs", "hgs+cal"))
        self.assertEqual(self.abortado(sim), {"desborde_detectado"})
        self.assertEqual(sim.acciones().count(("campana_v3.py", "ejecutar")), 1)   # se detiene al primer bloque

    def test_desborde_de_rs8_aborta_g2_como_cualquier_brazo(self):
        # Revisión 3.5 (prueba 40): sin exención para RS8 ni punto de decisión c8; aborta en la fidelidad (paso 4),
        # el primer piloto que corre RS8.
        sim = Simulador(desborde=lambda i, m: m.startswith("rs8"))
        self.assertEqual(self.abortado(sim), {"desborde_detectado"})
        self.assertEqual(self.marcadores("g2", oq.PASOS_G2), [True, True, True, False, False, False])
        aborto = json.loads(self.rutas.aborto.read_text(encoding="utf-8"))
        self.assertTrue(all("/rs8-hgs" in c for c in aborto["motivos"][0]["corridas"]))

    def test_eventos_srex_y_activaciones_no_abortan_y_se_avisan(self):
        # Revisión 3.5 (prueba 41): los eventos de SREX y las activaciones de R1 y R2 se publican sin abortar.
        def eventos(instancia, metodo):
            if metodo == "km8-hgs" and instancia.endswith("000"):
                return {"srex": 3, "r1": 1}
            if metodo == "km1-acs" and instancia.endswith("001"):
                return {"r2": 2}
            return None

        orq, codigo = self.correr(Simulador(eventos=eventos))
        self.assertEqual(codigo, 0)
        self.assertFalse(self.rutas.aborto.exists())
        avisos = " ".join(orq.advertencias)
        for texto in ("eventos de SREX", "activaciones de R1", "activaciones de R2"):
            self.assertIn(texto, avisos)
        log = self.rutas.log.read_text(encoding="utf-8")
        self.assertIn("ADVERTENCIA fidelidad_olist: eventos de SREX", log)
        resultado = json.loads(self.rutas.decisiones.read_text(encoding="utf-8"))
        tabla = {(e["estrato"], e["brazo"]): e for e in resultado["eventos_32b"]}
        self.assertEqual((tabla[("sp-100", "km8-hgs")]["con_srex"], tabla[("sp-100", "km8-hgs")]["con_r1"]), (1, 1))
        self.assertEqual(tabla[("sp-100", "km1-acs")]["con_r2"], 1)
        self.assertEqual(resultado["desbordes"], [])
        self.assertNotIn("desbordes_control_rs", resultado)

    def test_aborta_por_p_menor_que_2_sin_gastar_mas_tiempo(self):
        sim = Simulador(p=1)
        self.assertEqual(self.abortado(sim), {"p_menor_que_2"})
        self.assertNotIn(("campana_v3.py", "ejecutar"), sim.acciones())

    def test_enmienda_c10_21_p_medido_1_no_aborta_y_usa_p_1(self):
        # Registro c10.21: con P_FIJO = 1, una calibración coherente que mide P = 1 ya no aborta G2.
        with mock.patch.object(oq, "P_FIJO", 1, create=True):
            _, codigo = self.correr(Simulador(p=1))
        self.assertEqual(codigo, 0)
        self.assertFalse(self.rutas.aborto.exists())
        finales = json.loads(self.rutas.decisiones.read_text(encoding="utf-8"))["decisiones_finales"]
        self.assertEqual((finales["P_olist"], finales["P_cvrplib"]), (1, 1))

    def test_enmienda_c10_21_p_medido_4_se_fija_en_1_y_se_registra(self):
        sim = Simulador(p=4, costo=costo_cal_mejor_y_eps(1.5))
        with mock.patch.object(oq, "P_FIJO", 1, create=True):
            _, codigo = self.correr(sim)
        self.assertEqual(codigo, 0)
        finales = json.loads(self.rutas.decisiones.read_text(encoding="utf-8"))["decisiones_finales"]
        self.assertEqual((finales["P_olist"], finales["P_cvrplib"]), (1, 1))
        configs = {Path(opcion(c, "--config")).stem: json.loads(Path(opcion(c, "--config")).read_text(encoding="utf-8"))
                   for c in sim.llamadas if c[2] == "preparar"}
        self.assertEqual(configs["fidelidad_olist"]["workers"], 1)
        self.assertEqual(configs["fidelidad_cvrplib"]["workers"], 1)
        log = self.rutas.log.read_text(encoding="utf-8")
        self.assertIn("fijado en 1 por la enmienda c10.21 (la calibración midió P = 4)", log)
        informe = (self.rutas.res_g2 / "INFORME_G2.md").read_text(encoding="utf-8")
        self.assertIn("fijado por la enmienda c10.21", informe)

    def test_enmienda_c10_21_valor_de_produccion(self):
        self.assertEqual(P_FIJO_PRODUCCION, 1)

    def test_aborta_por_hgs_def_infactible_en_sp500(self):
        sim = Simulador(infactible=lambda i, m: i.startswith("olist-sp-500-validation") and m in ("hgs", "hgs+cal"))
        self.assertEqual(self.abortado(sim), {"hgs_def_infactible_a_20s"})

    def test_cambio_de_nivel_por_factibilidad_a_20s_en_el_paso_2(self):
        # I10, punto 1: el calibrado gana a 6 s (el nivel 20 encuentra su factible a los 7 s), pero a 20 s solo es
        # factible en 14 de las 16 instancias de SP-500 y el nivel 20 en todas: el paso 2 elige el nivel 20 y G2 sigue
        # con sus brazos hasta el final.
        def infactible(instancia, metodo):
            return (metodo == "hgs+cal" and instancia.startswith("olist-sp-500-validation")
                    and int(instancia[-3:]) >= 14)

        orq, codigo = self.correr(Simulador(infactible=infactible, segundos=lambda i, m: 7.0 if m == "hgs" else 0.5))
        self.assertEqual(codigo, 0)
        paso2 = json.loads(self.rutas.marcador("g2", "2", "penalizacion").read_text(encoding="utf-8"))
        self.assertEqual((paso2["nivel"], paso2["decision"]["regla_aplicada"], paso2["decision"]["brazo_regla_6s"]),
                         ("20", "cambio por factibilidad a 20 s", "hgs+cal"))
        resultado = json.loads(self.rutas.decisiones.read_text(encoding="utf-8"))
        self.assertEqual(resultado["decisiones_finales"]["nivel_penalizacion"], "20")
        self.assertEqual(resultado["penalizacion_olist"]["regla_aplicada"], "cambio por factibilidad a 20 s")
        self.assertIn("cambio por factibilidad a 20 s", self.rutas.log.read_text(encoding="utf-8"))
        dbscan = json.loads((self.rutas.g2 / "configs" / "dbscan_eps_0.5.json").read_text(encoding="utf-8"))
        self.assertEqual(dbscan["brazos"], ["db8-hgs"])
        self.assertFalse(self.rutas.aborto.exists())

    def test_si_ningun_nivel_llega_al_90_a_20s_aborta_en_el_paso_2(self):
        # I10, punto 1: G2 aborta en el paso 2 con hgs_def_infactible_a_20s, sin correr DBSCAN ni la fidelidad (el
        # control del paso 6 se conserva). Relanzar no repite el paso por su resultado: con los mismos bloques vuelve
        # a abortar, y el aborto anterior queda archivado.
        def simulador():
            return Simulador(infactible=lambda i, m: i.startswith("olist-sp-500-validation") and m in ("hgs", "hgs+cal")
                             and int(i[-3:]) >= 14)

        sim = simulador()
        self.assertEqual(self.abortado(sim), {"hgs_def_infactible_a_20s"})
        self.assertEqual(self.marcadores("g2", oq.PASOS_G2), [True, False, False, False, False, False])
        self.assertEqual([Path(opcion(c, "--root")).name for c in sim.llamadas if c[2] == "ejecutar"], ["penalizacion"])
        detalle = json.loads(self.rutas.aborto.read_text(encoding="utf-8"))["motivos"][0]["detalle"]
        self.assertIn("paso 2", detalle)
        self.assertIn("0.875", detalle)
        sim = simulador()
        self.assertEqual(self.abortado(sim), {"hgs_def_infactible_a_20s"})
        self.assertNotIn("preparar", [c[2] for c in sim.llamadas if "penalizacion" in str(c)])
        self.assertEqual(len(list(self.rutas.g2.glob("ABORTO_G2-*.json"))), 1)

    def test_enmienda_c10_23_catorce_de_dieciseis_llega_al_final_y_queda_registrado(self):
        # El caso real del 02/12/2026: 14 de 16 en los dos niveles. G2 sigue con el nivel de la regla de 6 s y la
        # advertencia queda en el registro, en decisiones_g2.json y en INFORME_G2.md.
        sim = Simulador(infactible=lambda i, m: i.startswith("olist-sp-500-validation") and m in ("hgs", "hgs+cal")
                        and int(i[-3:]) >= 14)
        with mock.patch.object(oq, "FACTIBILIDAD_20S_ABORTA", False, create=True):
            orq, codigo = self.correr(sim)
        self.assertEqual(codigo, 0)
        self.assertFalse(self.rutas.aborto.exists())
        self.assertTrue(all(self.marcadores("g2", oq.PASOS_G2)))
        resultado = json.loads(self.rutas.decisiones.read_text(encoding="utf-8"))
        self.assertTrue(resultado["penalizacion_olist"]["ninguno_factible_20s"])
        self.assertEqual([a["codigo"] for a in resultado["advertencias_g2"]], ["hgs_def_infactible_a_20s"])
        self.assertIn("14 de 16", resultado["advertencias_g2"][0]["detalle"])
        self.assertEqual(resultado["penalizacion_olist"]["brazo_elegido"],
                         resultado["penalizacion_olist"]["brazo_regla_6s"])
        log = self.rutas.log.read_text(encoding="utf-8")
        self.assertIn("ADVERTENCIA hgs_def_infactible_a_20s", log)
        self.assertTrue(any("hgs_def_infactible_a_20s" in a for a in orq.advertencias))
        informe = (self.rutas.res_g2 / "INFORME_G2.md").read_text(encoding="utf-8")
        self.assertIn("c10.23", informe)

    def test_enmienda_c10_23_relanzar_despues_del_aborto_archiva_y_sigue(self):
        def simulador():
            return Simulador(infactible=lambda i, m: i.startswith("olist-sp-500-validation") and m in ("hgs", "hgs+cal")
                             and int(i[-3:]) >= 14)

        self.assertEqual(self.abortado(simulador()), {"hgs_def_infactible_a_20s"})
        sim = simulador()
        with mock.patch.object(oq, "FACTIBILIDAD_20S_ABORTA", False, create=True):
            _, codigo = self.correr(sim)
        self.assertEqual(codigo, 0)
        self.assertNotIn("preparar", [c[2] for c in sim.llamadas if "penalizacion" in str(c)])     # reutiliza la campaña
        self.assertEqual(len(list(self.rutas.g2.glob("ABORTO_G2-*.json"))), 1)
        self.assertFalse(self.rutas.aborto.exists())

    def test_enmienda_c10_23_valor_de_produccion(self):
        self.assertIs(ABORTA_20S_PRODUCCION, False)

    def test_g2_con_los_dos_valores_de_produccion_a_la_vez(self):
        # Las enmiendas c10.21 y c10.23 juntas, como corre G2 en producción (setUpModule fija los valores anteriores):
        # la calibración mide P = 4 y hay 14 de 16 factibles a 20 s en los dos niveles. G2 llega al final con P = 1 y
        # deja la advertencia.
        self.assertEqual((P_FIJO_PRODUCCION, ABORTA_20S_PRODUCCION), (1, False))
        sim = Simulador(p=4, infactible=lambda i, m: i.startswith("olist-sp-500-validation") and m in ("hgs", "hgs+cal")
                        and int(i[-3:]) >= 14)
        with mock.patch.object(oq, "P_FIJO", P_FIJO_PRODUCCION):
            with mock.patch.object(oq, "FACTIBILIDAD_20S_ABORTA", ABORTA_20S_PRODUCCION):
                orq, codigo = self.correr(sim)
        self.assertEqual(codigo, 0)
        self.assertFalse(self.rutas.aborto.exists())
        self.assertTrue(all(self.marcadores("g2", oq.PASOS_G2)))
        resultado = json.loads(self.rutas.decisiones.read_text(encoding="utf-8"))
        finales = resultado["decisiones_finales"]
        self.assertEqual((finales["P_olist"], finales["P_cvrplib"]), (1, 1))
        self.assertEqual([a["codigo"] for a in resultado["advertencias_g2"]], ["hgs_def_infactible_a_20s"])
        self.assertIn("14 de 16", resultado["advertencias_g2"][0]["detalle"])
        self.assertTrue(any("hgs_def_infactible_a_20s" in a for a in orq.advertencias))
        configs = {Path(opcion(c, "--config")).stem: json.loads(Path(opcion(c, "--config")).read_text(encoding="utf-8"))
                   for c in sim.llamadas if c[2] == "preparar"}
        self.assertEqual({c["workers"] for nombre, c in configs.items() if not nombre.startswith("calibracion")}, {1})

    def test_semilla_factible_insuficiente_no_aborta_y_queda_registrada(self):
        # D-2: pasa a advertencia, en el registro y en decisiones_g2.json (el rótulo se decide con la evaluación).
        sim = Simulador(semilla_factible=lambda i, m: m != "km8-hgs")
        orq, codigo = self.correr(sim)
        self.assertEqual(codigo, 0)
        self.assertFalse(self.rutas.aborto.exists())
        resultado = json.loads(self.rutas.decisiones.read_text(encoding="utf-8"))
        avisos = resultado["advertencias_g2"]
        self.assertEqual({a["codigo"] for a in avisos}, {"semilla_factible_insuficiente"})
        self.assertEqual(sorted(a["detalle"].split(":")[0] for a in avisos), ["km8-hgs en sp-100", "km8-hgs en sp-500"])
        self.assertIn("ADVERTENCIA semilla_factible_insuficiente", self.rutas.log.read_text(encoding="utf-8"))
        self.assertTrue(any("semilla_factible_insuficiente" in a for a in orq.advertencias))
        self.assertIn("semilla_factible_insuficiente", (self.rutas.res_g2 / "INFORME_G2.md").read_text(encoding="utf-8"))

    def test_entrega_parcial_no_aborta(self):
        sim = Simulador(semilla_factible=lambda i, m: not (m == "km8-hgs" and i.startswith("olist") and int(i[-3:]) < 3))
        _, codigo = self.correr(sim)
        self.assertEqual(codigo, 0)
        self.assertTrue(self.marcadores("g2", oq.PASOS_G2)[-1])

    def test_reintento_tras_aborto_borra_el_archivo_si_ahora_pasa(self):
        self.abortado(Simulador(p=1))
        shutil.rmtree(self.rutas.g2)
        _, codigo = self.correr(Simulador())
        self.assertEqual(codigo, 0)
        self.assertFalse(self.rutas.aborto.exists())

    # -- evaluación ----------------------------------------------------
    def piloto_listo(self, **kw):
        sim = Simulador(**kw)
        self.assertEqual(self.correr(sim)[1], 0)
        return sim

    def test_evaluacion_exige_el_piloto(self):
        sim = Simulador()
        _, codigo = self.correr(sim, "evaluacion")
        self.assertEqual(codigo, 1)
        self.assertEqual(sim.llamadas, [])

    def test_evaluacion_completa_congela_ejecuta_analiza_y_exporta(self):
        self.piloto_listo(p=4, costo=costo_cal_mejor_y_eps(1.5))
        sim = Simulador()
        _, codigo = self.correr(sim, "evaluacion")
        self.assertEqual(codigo, 0)
        acciones = [(Path(c[1]).name, c[2] if Path(c[1]).name == "campana_v3.py" else "", Path(opcion(c, "--root")).name
                     if "--root" in c else "") for c in sim.llamadas]
        self.assertEqual(acciones, [
            ("campana_v3.py", "preparar", ""), ("campana_v3.py", "preparar", ""),
            ("campana_v3.py", "ejecutar", "cvrplib"), ("campana_v3.py", "ejecutar", "olist"),
            ("campana_v3.py", "verificar", "cvrplib"), ("campana_v3.py", "verificar", "olist"),
            ("analizar_v3.py", "", ""),
            ("campana_v3.py", "exportar", "cvrplib"), ("campana_v3.py", "exportar", "olist")])
        res = self.rutas.res_eval
        olist = json.loads((res / "configs" / "olist.json").read_text(encoding="utf-8"))
        self.assertEqual((olist["eps_factor"], olist["workers"], "hgs+cal" in olist["brazos"], "hgs" in olist["brazos"]),
                         (1.5, 4, True, True))
        self.assertEqual(len(olist["familia_primaria"]), 16)
        congelado = json.loads((res / "CONGELADO_G3.json").read_text(encoding="utf-8"))
        for banco in ("cvrplib", "olist"):
            self.assertEqual(congelado["planes_sha256"][banco], sha(self.rutas.evaluacion / banco / "PLAN_V3.json"))
            self.assertEqual(congelado["hashes_codigo"][banco], {"piloto.py": "abc"})
        self.assertIn("tiempo_utc", congelado)
        analisis = sorted(p.name for p in (res / "analisis").iterdir())
        self.assertEqual(analisis, sorted([*oq.ANALISIS_ESPERADO, "curvas.png"]))
        sim_analisis = next(c for c in sim.llamadas if Path(c[1]).name == "analizar_v3.py")
        # La fábrica de las pruebas pasa una campaña congelada falsa (R10); el valor por defecto sigue siendo el real.
        self.assertEqual(Path(opcion(sim_analisis, "--congelada")), armar_congelada(self.raiz.parent))
        self.assertEqual(oq.Orquestador(self.raiz).congelada, oq.CONGELADA_DEFECTO)
        self.assertEqual(sim_analisis[sim_analisis.index("--campanas") + 1:sim_analisis.index("--campanas") + 3],
                         [self.rutas.evaluacion / "cvrplib", self.rutas.evaluacion / "olist"])
        fin = json.loads((res / "FIN.json").read_text(encoding="utf-8"))
        for banco in ("cvrplib", "olist"):
            zip_ = self.raiz / fin["exportaciones"][banco]["zip"]
            self.assertEqual(fin["exportaciones"][banco]["sha256"], sha(zip_))
        self.assertTrue(all(self.marcadores("evaluacion", oq.PASOS_EVALUACION)))

    def test_congelado_registra_protocolo_y_git(self):
        # F4: G3 congela también los documentos del protocolo y el estado de git de la raíz.
        self.assertEqual(oq.DOCUMENTOS_PROTOCOLO, ("PROTOCOLO_V3.md", "IMPLEMENTACION_V3.md"))
        for nombre in oq.DOCUMENTOS_PROTOCOLO:
            (self.raiz / nombre).write_text(f"# {nombre}\n", encoding="utf-8")
        self.piloto_listo()
        consultas = []
        orq = orquestador(self.raiz, Simulador(), git=lambda raiz: consultas.append(Path(raiz)) or git_falso(raiz))
        self.assertEqual(orq.evaluacion(), 0)
        congelado = json.loads((self.rutas.res_eval / "CONGELADO_G3.json").read_text(encoding="utf-8"))
        self.assertEqual(congelado["protocolo_sha256"], {n: sha(self.raiz / n) for n in oq.DOCUMENTOS_PROTOCOLO})
        self.assertEqual(congelado["git"], GIT_FALSO)
        self.assertEqual(consultas, [self.raiz])

    def test_congelado_sin_documentos_ni_git_no_falla(self):
        self.piloto_listo()
        sin_git = {"commit": None, "arbol_limpio": None, "sin_rastrear": None}
        orq = orquestador(self.raiz, Simulador(), git=lambda raiz: dict(sin_git))
        self.assertEqual(orq.evaluacion(), 0)
        congelado = json.loads((self.rutas.res_eval / "CONGELADO_G3.json").read_text(encoding="utf-8"))
        self.assertEqual(congelado["protocolo_sha256"], {"PROTOCOLO_V3.md": None, "IMPLEMENTACION_V3.md": None})
        self.assertEqual(congelado["git"], sin_git)
        self.assertTrue((self.rutas.res_eval / "FIN.json").is_file())

    def test_fin_registra_los_sha256_del_analisis(self):
        # S3: los ZIP de exportación no contienen el análisis; su custodia queda en FIN.json.
        self.piloto_listo()
        _, codigo = self.correr(Simulador(), "evaluacion")
        self.assertEqual(codigo, 0)
        res = self.rutas.res_eval
        fin = json.loads((res / "FIN.json").read_text(encoding="utf-8"))
        self.assertEqual(fin["analisis"], "resultados/evaluacion/analisis")
        self.assertEqual(sorted(fin["analisis_sha256"]), sorted([*oq.ANALISIS_ESPERADO, "curvas.png"]))
        for nombre, suma in fin["analisis_sha256"].items():
            self.assertEqual(suma, sha(self.raiz / fin["analisis"] / nombre))
        self.assertEqual(fin["congelado"], "resultados/evaluacion/CONGELADO_G3.json")

    def evaluacion_terminada(self):
        self.piloto_listo()
        self.assertEqual(self.correr(Simulador(), "evaluacion")[1], 0)
        fin = json.loads((self.rutas.res_eval / "FIN.json").read_text(encoding="utf-8"))
        self.assertIn("curvas.png", fin["analisis_sha256"])
        return fin

    def test_repetir_el_analisis_no_hereda_archivos_de_la_pasada_anterior(self):
        # L3 (leves de la revisión 3.4): se repiten los pasos 6 y 7 con un análisis que deja menos archivos. Ni la
        # salida del análisis, ni su copia en resultados, ni FIN.json conservan los de la pasada anterior. El simulador,
        # como analizar_v3, escribe sobre su carpeta sin vaciarla: no basta con vaciar la copia.
        self.evaluacion_terminada()
        for numero, nombre in (("6", "analizar"), ("7", "exportar")):
            self.rutas.marcador("evaluacion", numero, nombre).unlink()
        nuevas = [*oq.ANALISIS_ESPERADO, "bosque.png"]
        self.assertEqual(self.correr(Simulador(salidas=nuevas), "evaluacion")[1], 0)
        res = self.rutas.res_eval
        self.assertEqual(sorted(p.name for p in (self.rutas.evaluacion / "analisis").iterdir()), sorted(nuevas))
        self.assertEqual(sorted(p.name for p in (res / "analisis").iterdir()), sorted(nuevas))
        fin = json.loads((res / "FIN.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(fin["analisis_sha256"]), sorted(nuevas))
        for nombre, suma in fin["analisis_sha256"].items():
            self.assertEqual(suma, sha(res / "analisis" / nombre))

    def test_repetir_solo_el_paso_6_vuelve_a_escribir_fin(self):
        # L3: con solo el marcador del paso 6 borrado, FIN.json y el marcador del paso 7 eran de la pasada anterior. El
        # paso 6 los borra y el 7 reescribe FIN.json sin volver a exportar (los ZIP no contienen el análisis).
        antes = self.evaluacion_terminada()
        self.rutas.marcador("evaluacion", "6", "analizar").unlink()
        nuevas = [*oq.ANALISIS_ESPERADO, "bosque.png"]
        sim = Simulador(salidas=nuevas)
        self.assertEqual(self.correr(sim, "evaluacion")[1], 0)
        self.assertEqual(sim.acciones(), [("analizar_v3.py", "--campanas")])
        fin = json.loads((self.rutas.res_eval / "FIN.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(fin["analisis_sha256"]), sorted(nuevas))
        self.assertEqual(fin["exportaciones"], antes["exportaciones"])
        self.assertTrue(all(self.marcadores("evaluacion", oq.PASOS_EVALUACION)))

    def test_si_no_se_puede_vaciar_el_analisis_el_paso_falla_y_se_reanuda(self):
        # L3: un archivo abierto (por ejemplo, un CSV en Excel) impide vaciar la carpeta en Windows. El paso falla con
        # un error reanudable, sin FIN.json, y la reanudación termina bien.
        self.evaluacion_terminada()
        self.rutas.marcador("evaluacion", "6", "analizar").unlink()

        def bloqueado(ruta, *a, **k):
            raise PermissionError(13, "archivo en uso", str(ruta))

        with mock.patch.object(oq.shutil, "rmtree", bloqueado):
            orq, codigo = self.correr(Simulador(), "evaluacion")
        self.assertEqual(codigo, 1)
        self.assertTrue(any("no se pudo vaciar" in f for f in orq.fallos), orq.fallos)
        self.assertFalse(self.rutas.marcador("evaluacion", "6", "analizar").exists())
        self.assertFalse((self.rutas.res_eval / "FIN.json").exists())
        self.assertEqual(self.correr(Simulador(), "evaluacion")[1], 0)
        self.assertTrue((self.rutas.res_eval / "FIN.json").is_file())

    def test_vaciar_solo_acepta_carpetas_de_analisis(self):
        # L3: la limpieza usa rmtree; con una ruta que no es de análisis no borra nada.
        otra = self.raiz / "campanas"
        (otra / "evaluacion").mkdir(parents=True)
        with self.assertRaises(oq.ErrorOrquestacion):
            oq.vaciar_carpeta_analisis(otra)
        self.assertTrue((otra / "evaluacion").is_dir())
        analisis = otra / "evaluacion" / "analisis"
        (analisis / "sub").mkdir(parents=True)
        (analisis / "sub" / "viejo.png").write_bytes(b"x")
        oq.vaciar_carpeta_analisis(analisis)
        self.assertFalse(analisis.exists())
        oq.vaciar_carpeta_analisis(analisis)              # si no existe, no falla

    def test_evaluacion_interrumpida_se_reanuda_donde_quedo(self):
        self.piloto_listo()
        malo = Simulador(fallar=lambda accion, carpeta: accion == "ejecutar" and carpeta.name == "olist")
        _, codigo = self.correr(malo, "evaluacion")
        self.assertEqual(codigo, 1)
        self.assertEqual(self.marcadores("evaluacion", oq.PASOS_EVALUACION), [True, True, True, False, False, False, False])
        bueno = Simulador()
        _, codigo = self.correr(bueno, "evaluacion")
        self.assertEqual(codigo, 0)
        self.assertNotIn(("campana_v3.py", "preparar"), bueno.acciones())
        self.assertEqual(bueno.acciones().count(("campana_v3.py", "ejecutar")), 1)
        _, codigo = self.correr(bueno, "evaluacion")
        self.assertEqual(codigo, 0)
        self.assertEqual(bueno.acciones().count(("campana_v3.py", "ejecutar")), 1)

    def test_verificacion_fallida_detiene_la_evaluacion(self):
        self.piloto_listo()
        sim = Simulador(fallar=lambda accion, carpeta: accion == "verificar" and carpeta.name == "olist")
        _, codigo = self.correr(sim, "evaluacion")
        self.assertEqual(codigo, 1)
        self.assertNotIn(("analizar_v3.py", "--campanas"), sim.acciones())
        self.assertFalse((self.rutas.res_eval / "FIN.json").exists())

    def test_todo_no_evalua_si_el_piloto_aborta(self):
        sim = Simulador(p=1)
        codigo = oq._despachar(orquestador(self.raiz, sim), "todo", sin_humo=True)
        self.assertEqual(codigo, 2)
        self.assertNotIn("analizar_v3.py", [a for a, _ in sim.acciones()])
        self.assertFalse(self.rutas.evaluacion.exists())

    def test_todo_corre_piloto_y_evaluacion(self):
        sim = Simulador()
        self.assertEqual(oq._despachar(orquestador(self.raiz, sim), "todo", sin_humo=True), 0)
        self.assertTrue((self.rutas.res_eval / "FIN.json").is_file())

    def test_estado_lista_pasos_y_avance(self):
        sim = Simulador()
        self.correr(sim)
        lineas = []
        orq = oq.Orquestador(self.raiz, runner=sim, salida=lineas.append)
        self.assertEqual(orq.estado(), 0)
        texto = "\n".join(lineas)
        self.assertIn("[x] 1-calibracion", texto)
        self.assertIn("[x] 6-verificacion", texto)
        self.assertIn("[ ] 1-configs", texto)
        self.assertIn("siguiente paso: 1-configs", texto)
        self.assertIn("campaña penalizacion: bloques 32/32", texto)
        self.assertIn("no está corriendo", texto)

    def test_estado_muestra_el_aborto(self):
        self.abortado(Simulador(p=1))
        lineas = []
        oq.Orquestador(self.raiz, salida=lineas.append).estado()
        self.assertIn("G2 ABORTADA", "\n".join(lineas))
        self.assertIn("p_menor_que_2", "\n".join(lineas))


class DryRun(unittest.TestCase):
    def test_todo_dry_run_imprime_el_plan_y_no_escribe_ni_ejecuta(self):
        with tempfile.TemporaryDirectory() as tmp:
            raiz = armar_raiz(tmp)

            def prohibido(*a, **k):
                raise AssertionError("el dry-run no debe ejecutar nada")

            salida = io.StringIO()
            with contextlib.redirect_stdout(salida):
                codigo = oq.main(["todo", "--dry-run", "--raiz", str(raiz)], runner=prohibido,
                                 establecer_despierto=prohibido, popen=prohibido)
            texto = salida.getvalue()
            self.assertEqual(codigo, 0)
            self.assertFalse((raiz / "campanas").exists())
            self.assertFalse((raiz / "resultados").exists())
            for esperado in ("campana_v3.py preparar", "campana_v3.py calibrar", "campana_v3.py ejecutar",
                             "dbscan_eps_2.0", "campana_v3.py verificar", "analizar_v3.py", "campana_v3.py exportar",
                             '"familia_primaria"', "CONGELADO_G3.json", "FIN.json", "supuesto para el plan",
                             # F2: sin datos de ACS-def el plan impreso usa un supuesto explícito y conserva m = 16.
                             "supuesto para el plan: ACS en la familia primaria", '"tratamiento": "km1-acs"'):
                self.assertIn(esperado, texto)
            self.assertEqual(texto.count("[dry-run]") > 50, True)

    def test_evaluacion_dry_run_sin_g2_usa_el_supuesto_de_acs(self):
        def prohibido(*a, **k):
            raise AssertionError("el dry-run no debe ejecutar nada")

        with tempfile.TemporaryDirectory() as tmp:
            raiz = armar_raiz(tmp)
            salida = io.StringIO()
            with contextlib.redirect_stdout(salida):
                codigo = oq.main(["evaluacion", "--dry-run", "--raiz", str(raiz)], runner=prohibido,
                                 establecer_despierto=prohibido, popen=prohibido)
            texto = salida.getvalue()
            self.assertEqual(codigo, 0)
            self.assertIn("no hay decisiones de G2 todavía", texto)
            self.assertIn("supuesto para el plan: ACS en la familia primaria", texto)
            self.assertIn('"tratamiento": "km1-acs"', texto)
            self.assertFalse((raiz / "campanas").exists())
            self.assertFalse((raiz / "resultados").exists())

    def test_dry_run_anuncia_la_limpieza_del_analisis_y_no_borra_nada(self):
        # L3: el paso 6 vacía las dos carpetas de análisis y borra FIN.json; el dry-run solo lo anuncia.
        def prohibido(*a, **k):
            raise AssertionError("el dry-run no debe ejecutar nada")

        with tempfile.TemporaryDirectory() as tmp:
            raiz = armar_raiz(tmp)
            rutas = oq.Rutas(raiz)
            viejos = [rutas.evaluacion / "analisis" / "viejo.png", rutas.res_eval / "analisis" / "viejo.png",
                      rutas.res_eval / "FIN.json", rutas.marcador("evaluacion", "7", "exportar")]
            for ruta in viejos:
                ruta.parent.mkdir(parents=True, exist_ok=True)
                ruta.write_text("{}", encoding="utf-8")
            salida = io.StringIO()
            with contextlib.redirect_stdout(salida):
                codigo = oq.main(["evaluacion", "--dry-run", "--raiz", str(raiz)], runner=prohibido,
                                 establecer_despierto=prohibido, popen=prohibido)
            texto = salida.getvalue()
            self.assertEqual(codigo, 0)
            self.assertIn(f"se vaciaría {rutas.evaluacion / 'analisis'}", texto)
            self.assertIn(f"se vaciaría {rutas.res_eval / 'analisis'}", texto)
            self.assertTrue(all(r.is_file() for r in viejos))

    def test_dry_run_no_consulta_git(self):
        def prohibido(*a, **k):
            raise AssertionError("el dry-run no debe ejecutar nada ni consultar git")

        with tempfile.TemporaryDirectory() as tmp:
            raiz = armar_raiz(tmp)
            salida = io.StringIO()
            with mock.patch.object(oq, "estado_git", prohibido), contextlib.redirect_stdout(salida):
                codigo = oq.main(["todo", "--dry-run", "--raiz", str(raiz)], runner=prohibido,
                                 establecer_despierto=prohibido, popen=prohibido)
            self.assertEqual(codigo, 0)
            self.assertIn("estado de git", salida.getvalue())
            self.assertFalse((raiz / "campanas").exists())
            self.assertFalse((raiz / "resultados").exists())

    def test_las_opciones_globales_valen_antes_y_despues_del_subcomando(self):
        parser = oq.construir_parser()
        a = parser.parse_args(["--dry-run", "--raiz", "X", "estado"])
        b = parser.parse_args(["estado", "--dry-run", "--raiz", "X"])
        self.assertEqual((a.dry_run, a.raiz, a.accion), (b.dry_run, b.raiz, b.accion))
        self.assertTrue(b.dry_run)
        self.assertFalse(parser.parse_args(["todo"]).dry_run)
        self.assertEqual(parser.parse_args(["todo"]).raiz, oq.RAIZ_DEFECTO)


class Entorno(unittest.TestCase):
    def test_desacoplar_relanza_separado_y_sale(self):
        llamadas = []

        class Falso:
            pid = 4321

        def popen(comando, **kwargs):
            llamadas.append((comando, kwargs))
            return Falso()

        with tempfile.TemporaryDirectory() as tmp:
            raiz = armar_raiz(tmp)
            salida = io.StringIO()
            with contextlib.redirect_stdout(salida):
                codigo = oq.main(["--desacoplar", "--raiz", str(raiz), "todo"], popen=popen,
                                 runner=lambda *a: self.fail("no debe correr en el proceso original"))
            self.assertEqual(codigo, 0)
            (comando, kwargs), = llamadas
            self.assertNotIn("--desacoplar", comando)
            self.assertIn("--raiz", comando)
            self.assertEqual(comando[-1], "todo")
            self.assertEqual(kwargs["stdin"], subprocess.DEVNULL)
            self.assertEqual(kwargs["stderr"], subprocess.STDOUT)
            self.assertTrue(kwargs["close_fds"])
            if os.name == "nt":
                self.assertEqual(kwargs["creationflags"], oq.DETACHED_PROCESS | oq.CREATE_NEW_PROCESS_GROUP)
            self.assertTrue((raiz / "campanas" / "orquestacion_stdout.log").exists())
            self.assertIn("4321", salida.getvalue())
            self.assertFalse((raiz / "campanas" / "orquestacion.lock").exists())

    def test_mantener_despierto_pide_y_restaura_aunque_falle(self):
        llamadas = []
        with self.assertRaises(RuntimeError):
            with oq.mantener_despierto(llamadas.append):
                self.assertEqual(llamadas, [oq.ES_CONTINUOUS | oq.ES_SYSTEM_REQUIRED])
                raise RuntimeError("falla")
        self.assertEqual(llamadas, [0x80000001, 0x80000000])

    @unittest.skipUnless(os.name == "nt", "SetThreadExecutionState es de Windows")
    def test_mantener_despierto_funciona_con_la_api_real(self):
        with oq.mantener_despierto():
            pass

    def test_candado_de_instancia_unica(self):
        with tempfile.TemporaryDirectory() as tmp:
            rutas = oq.Rutas(Path(tmp))
            rutas.campanas.mkdir()
            rutas.lock.write_text("999999", encoding="utf-8")             # formato anterior: solo el PID
            with self.assertRaises(oq.ErrorOrquestacion):
                with oq.candado(rutas, vivo=lambda pid: True):
                    pass
            with oq.candado(rutas, vivo=lambda pid: False):         # candado huérfano: se toma
                dato = json.loads(rutas.lock.read_text(encoding="utf-8"))
                self.assertEqual(dato["pid"], os.getpid())
                self.assertIsNotNone(campana_v3._instante(dato["tiempo_utc"]))
            self.assertFalse(rutas.lock.exists())

    def test_candado_tras_un_reinicio_ignora_el_pid_viejo(self):
        # R2: un candado escrito antes del arranque del sistema es de otra sesión de Windows, aunque su PID esté vivo
        # (otro programa pudo recibirlo); uno posterior se trata como siempre.
        with tempfile.TemporaryDirectory() as tmp:
            rutas = oq.Rutas(Path(tmp))
            rutas.campanas.mkdir()
            viejo = {"pid": 999999, "tiempo_utc": "2026-11-20T10:00:00+00:00"}
            rutas.lock.write_text(json.dumps(viejo), encoding="utf-8")
            vistos = []

            def obsoleto(dato):
                vistos.append(dato)
                return "escrito antes del arranque del sistema" if dato["tiempo_utc"] < "2026-11-22" else None

            with oq.candado(rutas, vivo=lambda pid: True, obsoleto=obsoleto):
                self.assertEqual(json.loads(rutas.lock.read_text(encoding="utf-8"))["pid"], os.getpid())
            self.assertEqual(vistos, [viejo])
            rutas.lock.write_text(json.dumps({"pid": 999999, "tiempo_utc": "2026-11-23T10:00:00+00:00"}),
                                  encoding="utf-8")
            with self.assertRaises(oq.ErrorOrquestacion):
                with oq.candado(rutas, vivo=lambda pid: True, obsoleto=obsoleto):
                    pass
        # El obsoleto por defecto es el de campana_v3 (R2 del controlador), con la hora de arranque real.
        self.assertIsNotNone(campana_v3._motivo_pid_obsoleto(viejo, "2026-11-21T00:00:00+00:00"))

    def test_estado_git_sin_git_o_sin_repositorio_no_falla(self):
        # F4: única prueba que consulta el git real (último caso); las demás usan un ejecutor falso.
        nada = {"commit": None, "arbol_limpio": None, "sin_rastrear": None}

        def sin_git(args, **kwargs):
            raise FileNotFoundError("git")

        def fuera_de_repositorio(args, **kwargs):
            return subprocess.CompletedProcess(args, 128, "", "fatal: not a git repository")

        def lento(args, **kwargs):
            raise subprocess.TimeoutExpired(args, 30)

        for ejecutar in (sin_git, fuera_de_repositorio, lento):
            self.assertEqual(oq.estado_git(Path("X"), ejecutar=ejecutar), nada)
        llamadas = []

        def falso(rastreado, completo):
            def ejecutar(args, **kwargs):
                llamadas.append((args, kwargs))
                salida = "abc123\n" if "rev-parse" in args else rastreado if "--untracked-files=no" in args else completo
                return subprocess.CompletedProcess(args, 0, salida, "")
            return ejecutar

        sucio = oq.estado_git(Path("X"), ejecutar=falso(" M codigo/x.py\n", " M codigo/x.py\n?? resultados/\n"))
        self.assertEqual(sucio, {"commit": "abc123", "arbol_limpio": False, "sin_rastrear": ["resultados/"]})
        # `resultados/` no está ignorada y se escribe antes de G3: los no rastreados no ensucian el árbol.
        limpio = oq.estado_git(Path("X"), ejecutar=falso("", "?? resultados/\n"))
        self.assertEqual(limpio, {"commit": "abc123", "arbol_limpio": True, "sin_rastrear": ["resultados/"]})
        for args, kwargs in llamadas:
            self.assertEqual(args[:4], ["git", "--no-optional-locks", "-C", str(Path("X").resolve())])
            self.assertEqual((kwargs["timeout"], kwargs["capture_output"]), (30, True))
            self.assertEqual(kwargs["env"]["GIT_CEILING_DIRECTORIES"], str(Path("X").resolve().parent))
        with tempfile.TemporaryDirectory() as tmp:          # git real: un directorio que no es repositorio
            self.assertEqual(oq.estado_git(Path(tmp)), nada)

    def test_el_registro_lleva_hora_y_va_al_archivo(self):
        # R4: hora UTC con su desfase.
        with tempfile.TemporaryDirectory() as tmp:
            orq = oq.Orquestador(tmp, salida=lambda t: None)
            orq.log("hola")
            linea = (Path(tmp) / "campanas" / "orquestacion.log").read_text(encoding="utf-8").strip()
            self.assertRegex(linea, r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\+00:00 hola$")

    def test_un_registro_bloqueado_no_detiene_nada(self):
        # R4: un OSError al escribir orquestacion.log se avisa una vez por la salida y no se propaga.
        with tempfile.TemporaryDirectory() as tmp:
            lineas = []
            orq = oq.Orquestador(tmp, salida=lineas.append)
            with mock.patch("builtins.open", side_effect=PermissionError(13, "bloqueado")):
                orq.log("uno")
                orq.log("dos")
            self.assertEqual(len([l for l in lineas if "no se pudo escribir" in l]), 1)
            self.assertTrue(any(l.endswith(" uno") for l in lineas) and any(l.endswith(" dos") for l in lineas))


class PerfilHumo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.raiz = armar_raiz(self.tmp.name)
        self.rutas = oq.Rutas(self.raiz, humo=True)
        self.H = oq.PERFIL_HUMO

    def norma(self, banco, config):
        return campana_v3.normalizar_config(banco, config)

    def test_rutas_de_humo_estan_aparte_y_el_candado_es_el_de_siempre(self):
        real = oq.Rutas(self.raiz)
        self.assertEqual(self.rutas.campanas, self.raiz / "campanas_humo")
        self.assertEqual(self.rutas.g2, self.raiz / "campanas_humo" / "g2")
        self.assertEqual(self.rutas.res_g2.parent.parent, self.raiz / "campanas_humo")
        self.assertEqual(self.rutas.res_eval.parent.parent, self.raiz / "campanas_humo")
        self.assertEqual(self.rutas.lock, real.lock)
        self.assertEqual(real.campanas, self.raiz / "campanas")

    def test_perfil_real_no_cambia_los_valores_por_defecto(self):
        self.assertEqual(oq.PERFIL_REAL["factores"], oq.FACTORES_DBSCAN)
        # R14: P <= 5 (núcleos menos uno), igual que el tope de campana_v3.calibrar.
        self.assertEqual((oq.PERFIL_REAL["cal_max_workers"], oq.PERFIL_REAL["cal_segundos"]), (5, 10))
        self.assertEqual(oq.PERFIL_REAL["cal_max_workers"], campana_v3.TOPE_P)

    def test_integracion_solo_en_el_humo(self):
        # I8: 1 instancia de validación de SP-200, Río-100 y Río-500 con todos los brazos, y las 10 instancias de
        # CVRPLIB que G2 no corre, con la réplica 101. PERFIL_REAL no las tiene.
        self.assertFalse([k for k in oq.PERFIL_REAL if k.startswith("integracion")])
        olist = self.norma("olist", oq.config_integracion_olist(self.rutas, "calibrada", 1.5, 2, self.H))
        self.assertEqual(sorted(s["nombre"] for s in olist["instancias"]),
                         ["olist-rio-100-validation-000", "olist-rio-500-validation-000", "olist-sp-200-validation-000"])
        self.assertEqual(olist["brazos"], oq.brazos_olist("calibrada", con_verificacion=True))
        self.assertEqual((olist["presupuesto_s"], olist["puntos_control"], olist["eps_factor"], olist["workers"]),
                         (6, [1, 6], 1.5, 2))
        self.assertIsNone(olist["familia_primaria"])
        cvrplib = self.norma("cvrplib", oq.config_integracion_cvrplib(2, self.H))
        self.assertEqual(len(cvrplib["instancias"]), 10)
        self.assertEqual(set(cvrplib["instancias"]) | {"X-n120-k6", "X-n351-k40"}, set(campana_v3.INSTANCIAS_CVRPLIB))
        self.assertTrue(all(r == [101] for r in cvrplib["replicas"].values()))
        self.assertEqual((cvrplib["presupuesto_s"], cvrplib["puntos_control"], cvrplib["brazos"]),
                         (8, [2, 8], oq.brazos_cvrplib()))
        self.assertIn("HUMO", olist["condiciones"])
        self.assertEqual(self.rutas.integracion, self.raiz / "campanas_humo" / "integracion")

    def test_calibracion_de_humo_usa_2_instancias_por_banco(self):
        self.assertEqual((self.H["cal_max_workers"], self.H["cal_segundos"]), (2, 2))
        olist = self.norma("olist", oq.config_calibracion(self.rutas, "olist", self.H))
        cvrplib = self.norma("cvrplib", oq.config_calibracion(self.rutas, "cvrplib", self.H))
        self.assertEqual((len(olist["instancias"]), len(cvrplib["instancias"])), (2, 2))

    def test_pilotos_de_humo(self):
        pen = self.norma("olist", oq.config_penalizacion(self.rutas, 2, self.H))
        self.assertEqual((len(pen["instancias"]), pen["presupuesto_s"], pen["puntos_control"], pen["workers"]),
                         (4, 6, [1, 6], 2))
        self.assertEqual(self.H["factores"], (1.0, 1.5))
        db = self.norma("olist", oq.config_dbscan(self.rutas, 1.5, "20", 2, self.H))
        self.assertEqual((len(db["instancias"]), db["presupuesto_s"], db["brazos"], db["eps_factor"]),
                         (2, 6, ["db8-hgs"], 1.5))
        fo = self.norma("olist", oq.config_fidelidad_olist(self.rutas, "calibrada", 2, 1.0, self.H))
        self.assertEqual(sorted(s["estrato"] for s in fo["instancias"]), ["sp-100-validation", "sp-500-validation"])
        self.assertEqual((len(fo["instancias"]), len(fo["brazos"]), fo["presupuesto_s"]), (2, 15, 6))
        self.assertIn("rs8-hgs+cal", fo["brazos"])
        fc = self.norma("cvrplib", oq.config_fidelidad_cvrplib(2, self.H))
        self.assertEqual((fc["instancias"], fc["replicas"]["X-n120-k6"], fc["puntos_control"], fc["presupuesto_s"],
                          len(fc["brazos"])), (["X-n120-k6"], [101], [2, 8], 8, len(campana_v3.BRAZOS_CVRPLIB)))

    def test_evaluacion_de_humo_con_familia_explicita(self):
        familia, _ = __import__("analizar_piloto_g2").familia_primaria_sugerida({"brazo_elegido": "hgs"}, ACS_DENTRO)
        decisiones = {"P_olist": 2, "P_cvrplib": 2, "nivel_penalizacion": "20", "eps_factor": 1.5,
                      "familia_primaria": familia}
        olist = self.norma("olist", oq.config_eval_olist(self.rutas, decisiones, self.H))
        self.assertEqual(sorted(s["nombre"] for s in olist["instancias"]),
                         [f"olist-sp-{t}-test-{i:03d}" for t in (100, 500) for i in (0, 1)])
        self.assertEqual((olist["presupuesto_s"], olist["puntos_control"], olist["workers"], olist["eps_factor"]),
                         (6, [1, 6], 2, 1.5))
        self.assertEqual(olist["brazos"], oq.brazos_olist("20", True))
        self.assertEqual(len(olist["familia_primaria"]), 16)
        cvrplib = self.norma("cvrplib", oq.config_eval_cvrplib(2, self.H))
        self.assertEqual((cvrplib["instancias"], cvrplib["replicas"]["X-n120-k6"], cvrplib["puntos_control"],
                          cvrplib["presupuesto_s"], cvrplib["workers"]),
                         (["X-n120-k6"], [201, 202], [2, 8], 8, 2))
        self.assertEqual(len(cvrplib["brazos"]), len(campana_v3.BRAZOS_CVRPLIB))

    def test_puntos_de_humo_incluyen_el_punto_focal_del_analisis(self):
        # El humo debe ejercitar el mismo camino focal que la campaña real en ambos bancos.
        focal = __import__("analizar_v3").PUNTO_FOCAL
        decisiones = {"P_olist": 2, "P_cvrplib": 2, "nivel_penalizacion": "20", "eps_factor": 1.0,
                      "familia_primaria": []}
        olist = self.norma("olist", oq.config_eval_olist(self.rutas, decisiones, self.H))
        cvrplib = self.norma("cvrplib", oq.config_eval_cvrplib(2, self.H))
        self.assertIn(focal["olist"], olist["puntos_control"])
        self.assertIn(focal["cvrplib"], cvrplib["puntos_control"])
        self.assertLessEqual(max(cvrplib["puntos_control"]), cvrplib["presupuesto_s"])
        # Enmienda c10.25: la evaluación real de CVRPLIB pasa de 20 s a 9 s.
        self.assertEqual(oq.config_eval_cvrplib(5, oq.PERFIL_REAL)["presupuesto_s"], 9)

    def test_enmienda_c10_25_no_cambia_el_perfil_de_humo(self):
        # El humo ya corría su evaluación con presupuestos cortos (6 s y 8 s, puntos [1, 6] y [2, 8]): la enmienda no lo
        # toca.
        self.assertEqual(oq.PERFIL_HUMO, {
            "nombre": "humo", "cal_max_workers": 2, "cal_segundos": 2, "cal_recortar": True,
            "pen_ids": "0-1", "pen_presupuesto": 6, "pen_puntos": [1, 6],
            "factores": (1.0, 1.5), "db_ids": "0-1", "db_presupuesto": 6, "db_puntos": [1, 6],
            "fid_ids": "0", "fid_presupuesto": 6, "fid_puntos_olist": [1, 6],
            "fid_cvrplib_instancias": ["X-n120-k6"], "fid_cvrplib_replicas": [101],
            "fid_cvrplib_presupuesto": 8, "fid_cvrplib_puntos": [2, 8],
            "ev_olist": [("sp", 100, "test", "0-1"), ("sp", 500, "test", "0-1")],
            "ev_cvrplib_instancias": ["X-n120-k6"], "ev_cvrplib_replicas": [201, 202],
            "ev_presupuesto": 6, "ev_presupuesto_cvrplib": 8, "ev_puntos_olist": [1, 6], "ev_puntos_cvrplib": [2, 8],
            "p_supuesto": 2,
            "integracion_olist": [("sp", 200, "validation", "0"), ("rio", 100, "validation", "0"),
                                  ("rio", 500, "validation", "0")],
            "integracion_cvrplib_excluidas": ["X-n120-k6", "X-n351-k40"], "integracion_replicas": [101],
            "integracion_presupuesto_olist": 6, "integracion_puntos_olist": [1, 6],
            "integracion_presupuesto_cvrplib": 8, "integracion_puntos_cvrplib": [2, 8], "integracion_workers": 2})

    def test_campanas_humo_esta_en_gitignore(self):
        lineas = (RAIZ_REAL / ".gitignore").read_text(encoding="utf-8").splitlines()
        self.assertIn("campanas_humo/", [l.strip() for l in lineas])


class Humo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.nueva_raiz()
        perfil_rapido(self)                       # para la parte real de `todo`

    def nueva_raiz(self):
        self.raiz = armar_raiz(tempfile.mkdtemp(dir=self.tmp.name))
        self.h = oq.Rutas(self.raiz, humo=True)
        self.real = oq.Rutas(self.raiz)

    def correr(self, sim, **kw):
        orq = orquestador(self.raiz, sim, humo=True, huella=lambda: "h", **kw)
        return orq.humo()

    def informe(self):
        return (self.h.campanas / "INFORME_HUMO.md").read_text(encoding="utf-8")

    def test_humo_completo_y_aislado(self):
        sim = Simulador(p=2)
        self.assertEqual(self.correr(sim), 0)
        texto = self.informe()
        self.assertIn("VEREDICTO: HUMO OK", texto)
        self.assertNotIn("—", texto)
        self.assertTrue((self.h.campanas / "HUMO_OK.json").is_file())
        self.assertFalse(self.real.campanas.exists())
        self.assertFalse((self.raiz / "resultados").exists())
        for nombre in ("campana_v3.py calibrar", "analizar_v3.py", "campana_v3.py exportar", "dbscan_eps_1.5",
                       "Advertencias", "contrastes_primarios.csv", "Bloques validados"):
            self.assertIn(nombre, texto)
        self.assertNotIn("dbscan_eps_0.5", texto)
        calibrar = [c for c in sim.llamadas if c[2] == "calibrar"]
        self.assertEqual(len(calibrar), 2)
        for c in calibrar:
            self.assertEqual((opcion(c, "--max-workers"), opcion(c, "--segundos")), ("2", "2"))
        self.assertEqual(sorted(p.name for p in self.h.g2.glob("dbscan_*") if p.is_dir()),
                         ["dbscan_eps_1.0", "dbscan_eps_1.5"])
        norma = sim.configs[str(self.h.evaluacion / "cvrplib")]
        self.assertEqual(norma["replicas"], {"X-n120-k6": [201, 202]})
        fin = json.loads((self.h.res_eval / "FIN.json").read_text(encoding="utf-8"))
        self.assertEqual((fin["analisis"], fin["congelado"]), ("campanas_humo/resultados/evaluacion/analisis",
                                                               "campanas_humo/resultados/evaluacion/CONGELADO_G3.json"))
        self.assertTrue(fin["analisis_sha256"])

    def test_el_informe_lista_las_marcas_de_cada_campana(self):
        # Corrección del 01/12/2026: por campaña, bloques marcados, fracción, si habría contaminado G2 y el recuento por
        # motivo. La lista previa a G2 de LEEME_EJECUCION.md exige revisarlo.
        def ocupado(instancia, metodo, vez):
            return {"ocupacion_sistema": 0.95} if instancia == "olist-sp-500-validation-000" else {}

        self.assertEqual(self.correr(Simulador(p=2, condiciones=ocupado)), 0)
        texto = self.informe()
        self.assertIn("## Marcas de condiciones por campaña", texto)
        texto = texto.split("## Marcas de condiciones por campaña", 1)[1].split("\n## ", 1)[0]
        fila = next(l for l in texto.splitlines() if l.startswith("| g2/penalizacion |"))
        self.assertIn("| sí |", fila)
        self.assertIn("ocupación del sistema (1)", fila)
        limpia = next(l for l in texto.splitlines() if l.startswith("| g2/fidelidad_cvrplib |"))
        self.assertIn("| no |", limpia)
        self.assertIn("D-3", texto)

    def test_el_gemelo_de_humo_conserva_el_git(self):
        orq = orquestador(self.raiz, Simulador())
        self.assertIs(orq.como_humo().git, git_falso)

    def test_humo_empieza_siempre_limpio(self):
        marcador = self.h.marcador("g2", "1", "calibracion")
        marcador.parent.mkdir(parents=True)
        marcador.write_text("{}", encoding="utf-8")
        sim = Simulador(p=2)
        self.assertEqual(self.correr(sim), 0)
        self.assertIn(("campana_v3.py", "calibrar"), sim.acciones())

    def test_fallo_de_integracion_da_codigo_3_y_queda_en_el_informe(self):
        sim = Simulador(fallar=lambda accion, carpeta: accion == "ejecutar" and carpeta.name == "olist")
        self.assertEqual(self.correr(sim), 3)
        texto = self.informe()
        self.assertIn("VEREDICTO: HUMO FALLO", texto)
        self.assertRegex(texto, r"ejecutar.*olist.*\| 1 \|")
        self.assertFalse((self.h.campanas / "HUMO_OK.json").exists())

    def test_fallo_del_piloto_tambien_es_3(self):
        sim = Simulador(fallar=lambda accion, carpeta: accion == "ejecutar" and carpeta.name == "penalizacion")
        self.assertEqual(self.correr(sim), 3)
        self.assertIn("bloque_fallido", self.informe())

    def test_desborde_en_piloto_o_evaluacion_es_3(self):
        self.assertEqual(self.correr(Simulador(desborde=lambda i, m: m == "hgs")), 3)
        self.nueva_raiz()
        self.assertEqual(self.correr(Simulador(desborde=lambda i, m: "-test-" in i and m == "acs")), 3)
        self.assertIn("desborde_detectado", self.informe())

    def test_desborde_de_rs8_en_g2_o_en_la_evaluacion_es_3(self):
        # Revisión 3.5 (prueba 40): en el G2 del humo, como en el real, un evento de población de RS8 aborta (código 3
        # en el humo); en la evaluación del humo también es un fallo de integración.
        self.assertEqual(self.correr(Simulador(p=2, desborde=lambda i, m: m.startswith("rs8") and "-validation-" in i
                                               and "-sp-" in i)), 3)
        texto = self.informe()
        self.assertIn("VEREDICTO: HUMO FALLO", texto)
        self.assertIn("desborde_detectado", texto)
        self.nueva_raiz()
        self.assertEqual(self.correr(Simulador(p=2, desborde=lambda i, m: m.startswith("rs8") and "-test-" in i)), 3)
        self.assertIn("desborde_detectado", self.informe())

    def test_humo_falla_con_cualquier_evento_en_evaluacion_y_avisa_activaciones(self):
        # Revisión 3.5 (prueba 43): en la evaluación del humo, un evento de SREX es fallo de integración; una
        # activación de R1 o R2, una advertencia. En su G2, los dos son advertencias.
        self.assertEqual(self.correr(Simulador(p=2, eventos=lambda i, m: {"srex": 1} if m == "km8-hgs" else None)), 3)
        texto = self.informe()
        self.assertRegex(texto, r"evaluacion/olist: eventos de SREX de 32 bits en \d+ corridas")
        self.assertRegex(texto, r"fidelidad_olist: eventos de SREX en \d+ corridas")      # en G2, advertencia
        self.nueva_raiz()
        self.assertEqual(self.correr(Simulador(p=2, eventos=lambda i, m: {"r1": 1, "r2": 1}
                                               if m in ("km8-hgs", "km1-acs") else None)), 0)
        texto = self.informe()
        self.assertIn("VEREDICTO: HUMO OK", texto)
        self.assertRegex(texto, r"evaluacion/olist: activaciones de R1 en \d+ corridas")
        self.assertRegex(texto, r"evaluacion/olist: activaciones de R2 en \d+ corridas")

    def test_los_abortos_cientificos_son_advertencias(self):
        sim = Simulador(p=1, semilla_factible=lambda i, m: m != "km8-hgs",
                        infactible=lambda i, m: i.startswith("olist-sp-500-validation") and m in ("hgs", "hgs+cal"))
        self.assertEqual(self.correr(sim), 0)
        texto = self.informe()
        for codigo in ("p_menor_que_2", "hgs_def_infactible_a_20s", "semilla_factible_insuficiente"):
            self.assertIn(codigo, texto)
        self.assertIn("VEREDICTO: HUMO OK", texto)
        self.assertFalse(self.h.aborto.exists())

    def test_salidas_de_analisis_faltantes_son_3(self):
        sim = Simulador(salidas=["INFORME_V3.md", "curvas.png"])
        self.assertEqual(self.correr(sim), 3)
        self.assertIn("contrastes_primarios.csv", self.informe())

    def test_sin_figuras_es_3(self):
        sim = Simulador(salidas=list(oq.ANALISIS_ESPERADO))
        self.assertEqual(self.correr(sim), 3)
        self.assertIn("png", self.informe())

    def test_analisis_o_verificacion_fallidos_son_3(self):
        self.assertEqual(self.correr(Simulador(fallar=lambda a, c: a == "verificar")), 3)
        self.nueva_raiz()
        self.assertEqual(self.correr(Simulador(fallar=lambda a, c: a == "analizar")), 3)

    def test_una_excepcion_inesperada_es_3_y_deja_informe(self):
        def runner(*a):
            raise RuntimeError("boom")

        orq = oq.Orquestador(self.raiz, runner=runner, python="PY", salida=lambda t: None, humo=True,
                             huella=lambda: "h", git=git_falso, **falsos(self.raiz))
        self.assertEqual(orq.humo(), 3)
        self.assertIn("boom", self.informe())

    # -- todo ---------------------------------------------------------
    def es_humo(self, comando):
        return any("campanas_humo" in str(c) for c in comando)

    def todo(self, sim, huella="h", **kw):
        orq = orquestador(self.raiz, sim, huella=lambda: huella)
        return oq._despachar(orq, "todo", **kw)

    def test_todo_corre_humo_primero_y_luego_lo_real(self):
        sim = Simulador(p=2)
        self.assertEqual(self.todo(sim), 0)
        marcas = [self.es_humo(c) for c in sim.llamadas]
        self.assertTrue(marcas[0])
        self.assertEqual(marcas, sorted(marcas, reverse=True))      # primero todo el humo, luego lo real
        self.assertFalse(marcas[-1])
        self.assertTrue((self.real.res_eval / "FIN.json").is_file())

    def test_todo_se_detiene_con_3_si_humo_falla(self):
        sim = Simulador(fallar=lambda accion, carpeta: accion == "verificar")
        self.assertEqual(self.todo(sim), 3)
        self.assertTrue(all(self.es_humo(c) for c in sim.llamadas))
        self.assertFalse(self.real.g2.exists())

    def test_sin_humo_no_corre_humo(self):
        sim = Simulador()
        self.assertEqual(self.todo(sim, sin_humo=True), 0)
        self.assertFalse(any(self.es_humo(c) for c in sim.llamadas))
        self.assertFalse(self.h.campanas.exists())

    def test_todo_omite_el_humo_si_ya_paso_con_el_mismo_codigo(self):
        sim = Simulador(p=2)
        self.assertEqual(self.todo(sim), 0)
        llamadas = len(sim.llamadas)
        self.assertEqual(self.todo(sim), 0)
        self.assertEqual(len(sim.llamadas), llamadas)
        sim2 = Simulador(p=2, fallar=lambda accion, carpeta: accion == "verificar")
        self.assertEqual(self.todo(sim2, huella="otro codigo"), 3)    # el código cambió: se repite el humo
        self.assertTrue(sim2.llamadas)
        self.assertTrue(all(self.es_humo(c) for c in sim2.llamadas))


class HumoCLI(unittest.TestCase):
    def prohibido(self, *a, **k):
        raise AssertionError("el dry-run no debe ejecutar nada")

    def dry(self, argv, raiz):
        salida = io.StringIO()
        with contextlib.redirect_stdout(salida):
            codigo = oq.main([*argv, "--raiz", str(raiz)], runner=self.prohibido,
                             establecer_despierto=self.prohibido, popen=self.prohibido)
        return codigo, salida.getvalue()

    def test_humo_dry_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            raiz = armar_raiz(tmp)
            codigo, texto = self.dry(["humo", "--dry-run"], raiz)
            self.assertEqual(codigo, 0)
            self.assertFalse((raiz / "campanas").exists())
            self.assertFalse((raiz / "campanas_humo").exists())
            for esperado in ("campanas_humo", "--max-workers 2", "--segundos 2", "dbscan_eps_1.5", "X-n120-k6",
                             "INFORME_HUMO.md", "analizar_v3.py", "campana_v3.py exportar"):
                self.assertIn(esperado, texto)
            self.assertNotIn("dbscan_eps_0.5", texto)

    def test_todo_dry_run_incluye_el_humo_antes_y_sin_humo_lo_omite(self):
        with tempfile.TemporaryDirectory() as tmp:
            raiz = armar_raiz(tmp)
            codigo, texto = self.dry(["todo", "--dry-run"], raiz)
            self.assertEqual(codigo, 0)
            self.assertLess(texto.index("campanas_humo"), texto.index(str(oq.Rutas(raiz).g2)))
            codigo, texto = self.dry(["todo", "--dry-run", "--sin-humo"], raiz)
            self.assertEqual(codigo, 0)
            self.assertNotIn("campanas_humo", texto)

    def test_parser_acepta_humo_y_sin_humo_en_cualquier_posicion(self):
        parser = oq.construir_parser()
        self.assertEqual(parser.parse_args(["humo"]).accion, "humo")
        self.assertTrue(parser.parse_args(["--sin-humo", "todo"]).sin_humo)
        self.assertTrue(parser.parse_args(["todo", "--sin-humo"]).sin_humo)
        self.assertFalse(parser.parse_args(["todo"]).sin_humo)

    def test_desacoplar_reenvia_sin_humo(self):
        llamadas = []

        class Falso:
            pid = 7

        with tempfile.TemporaryDirectory() as tmp:
            raiz = armar_raiz(tmp)
            with contextlib.redirect_stdout(io.StringIO()):
                oq.main(["--desacoplar", "--sin-humo", "--raiz", str(raiz), "todo"],
                        popen=lambda c, **k: llamadas.append(c) or Falso())
        self.assertIn("--sin-humo", llamadas[0])
        self.assertEqual(llamadas[0][-1], "todo")

    def test_desacoplar_reenvia_todas_las_opciones_registradas(self):
        llamadas = []

        class Falso:
            pid = 7

        with tempfile.TemporaryDirectory() as tmp:
            raiz = armar_raiz(tmp)
            with contextlib.redirect_stdout(io.StringIO()):
                codigo = oq.main(["--desacoplar", "--forzar-condiciones", "--aceptar-bloques-fallidos",
                                  "--permitir-arbol-sucio", "--codigo-distinto-registrado", "registro c11",
                                  "--datos-olist", "D:/datos", "--raiz", str(raiz), "evaluacion", "--sin-humo"],
                                 popen=lambda c, **k: llamadas.append(c) or Falso())
        self.assertEqual(codigo, 0)
        comando = llamadas[0]
        for opcion_cli in ("--sin-humo", "--forzar-condiciones", "--aceptar-bloques-fallidos", "--permitir-arbol-sucio"):
            self.assertIn(opcion_cli, comando)
        self.assertEqual(opcion(comando, "--codigo-distinto-registrado"), "registro c11")
        self.assertEqual(Path(opcion(comando, "--datos-olist")), Path("D:/datos"))
        self.assertEqual(comando[-1], "evaluacion")


def lanzar(argv, raiz, sim, huella="h", **kwargs):
    """oq.main con el simulador y las lecturas falsas; devuelve (código, salida estándar y de error)."""
    salida = io.StringIO()
    kwargs.setdefault("salida", lambda texto: print(texto, flush=True))
    with contextlib.redirect_stdout(salida), contextlib.redirect_stderr(salida):
        codigo = oq.main([*argv, "--raiz", str(raiz)], establecer_despierto=lambda valor: None,
                         construir=lambda r, **kw: orquestador(r, sim, huella=lambda: huella, **{**kwargs, **kw}))
    return codigo, salida.getvalue()


def humo_ok(raiz, huella="h"):
    ruta = Path(raiz) / oq.CARPETA_HUMO / "HUMO_OK.json"
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps({"huella": huella}), encoding="utf-8")
    return ruta


class ConPiloto(unittest.TestCase):
    """Base: una raíz temporal con la compuerta G2 ya cumplida (salvo que la prueba la corra)."""
    piloto_hecho = True

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.raiz = armar_raiz(self.tmp.name)
        self.rutas = oq.Rutas(self.raiz)
        MuestreadorFalso.creados.clear()
        # El umbral de ocupación de las marcas usa los procesadores lógicos: se fijan en 12, los del equipo del protocolo.
        procesadores = mock.patch.object(campana_v3, "_procesadores_logicos", lambda: 12)
        procesadores.start()
        self.addCleanup(procesadores.stop)
        perfil_rapido(self)
        if self.piloto_hecho:
            self.assertEqual(orquestador(self.raiz, Simulador()).piloto(), 0)

    def marcadores(self, fase, pasos):
        return [self.rutas.marcador(fase, n, nombre).is_file() for n, nombre in pasos]

    def leer(self, ruta):
        return json.loads(Path(ruta).read_text(encoding="utf-8"))

    def congelado(self):
        return self.leer(self.rutas.res_eval / "CONGELADO_G3.json")

    def fin(self):
        return self.leer(self.rutas.res_eval / "FIN.json")

    def ejecutados(self, sim):
        return [Path(opcion(c, "--root")).name for c in sim.llamadas if c[2] == "ejecutar"]


class HumoVigente(ConPiloto):
    """I1, 2.3: piloto y evaluacion lanzados desde la línea de comandos exigen el humo vigente."""
    piloto_hecho = False

    def test_piloto_y_evaluacion_salen_con_3_sin_humo_vigente(self):
        for accion in ("piloto", "evaluacion"):
            sim = Simulador()
            codigo, texto = lanzar([accion], self.raiz, sim)
            self.assertEqual(codigo, 3, texto)
            self.assertEqual(sim.llamadas, [])
            self.assertIn("--sin-humo", texto)
        humo_ok(self.raiz, "otra huella")                        # humo de otro código: obsoleto
        codigo, _ = lanzar(["piloto"], self.raiz, Simulador())
        self.assertEqual(codigo, 3)
        self.assertFalse(self.rutas.g2.exists())

    def test_con_humo_vigente_o_con_sin_humo_siguen_y_lo_registran(self):
        humo_ok(self.raiz)
        codigo, texto = lanzar(["piloto"], self.raiz, Simulador())
        self.assertEqual(codigo, 0, texto)
        inicio = self.leer(self.rutas.inicio_g2)
        self.assertTrue(inicio["humo_vigente"])
        self.assertFalse(inicio["lanzamientos"][0]["opciones"]["sin_humo"])
        (self.raiz / oq.CARPETA_HUMO / "HUMO_OK.json").unlink()
        codigo, texto = lanzar(["piloto", "--sin-humo"], self.raiz, Simulador())
        self.assertEqual(codigo, 0, texto)
        ultimo = self.leer(self.rutas.inicio_g2)["lanzamientos"][-1]
        self.assertEqual((ultimo["humo_vigente"], ultimo["opciones"]["sin_humo"]), (False, True))
        self.assertIn("ADVERTENCIA el humo no está vigente", self.rutas.log.read_text(encoding="utf-8"))
        codigo, texto = lanzar(["evaluacion", "--sin-humo"], self.raiz, Simulador())
        self.assertEqual(codigo, 0, texto)
        congelado = self.congelado()
        self.assertEqual((congelado["humo_vigente"], congelado["sin_humo"]), (False, True))

    def test_el_humo_interno_y_todo_no_lo_exigen_y_el_dry_run_solo_avisa(self):
        self.assertEqual(oq._despachar(orquestador(self.raiz, Simulador(p=2), huella=lambda: "h"), "todo"), 0)
        codigo, texto = lanzar(["evaluacion", "--dry-run"], self.raiz, Simulador(), huella="otra")
        self.assertEqual(codigo, 0)
        self.assertIn("el humo no está vigente", texto)

    def test_la_huella_incluye_condiciones_y_sigma(self):
        self.assertEqual(set(oq.hashes_orquestacion()), set(oq.ARCHIVOS_ORQUESTACION))
        self.assertEqual(oq.ARCHIVOS_ORQUESTACION, ("orquestar_v3.py", "analizar_piloto_g2.py", "condiciones_v3.py",
                                                    "calcular_sigma_g2.py"))
        for nombre, suma in oq.hashes_orquestacion().items():
            ruta = Path(oq.__file__).parent / nombre
            self.assertEqual(suma, sha(ruta) if ruta.is_file() else None)
        base = oq.huella_codigo()
        for nombre in ("condiciones_v3.py", "calcular_sigma_g2.py"):
            otros = {**oq.hashes_orquestacion(), nombre: "0" * 64}
            with mock.patch.object(oq, "hashes_orquestacion", lambda: otros):
                self.assertNotEqual(oq.huella_codigo(), base)


class SellosG2(ConPiloto):
    """I1 e I9: INICIO_G2.json, procedencia de decisiones_g2.json, custodia en resultados/g2 y abortos archivados."""
    piloto_hecho = False

    def test_inicio_g2_se_escribe_y_acumula_lanzamientos(self):
        for nombre in oq.DOCUMENTOS_INICIO:
            (self.raiz / nombre).write_text(f"# {nombre}\n", encoding="utf-8")
        self.assertEqual(set(oq.DOCUMENTOS_INICIO), {"PROTOCOLO_V3.md", "IMPLEMENTACION_V3.md", "LEEME_EJECUCION.md"})
        self.assertEqual(orquestador(self.raiz, Simulador()).piloto(), 0)
        inicio = self.leer(self.rutas.inicio_g2)
        for clave in ("tiempo_utc", "git", "documentos_sha256", "huella_codigo", "humo_vigente", "verificacion_previa",
                      "lanzamientos"):
            self.assertIn(clave, inicio)
        self.assertEqual(inicio["documentos_sha256"], {n: sha(self.raiz / n) for n in oq.DOCUMENTOS_INICIO})
        self.assertEqual(inicio["git"], GIT_FALSO)
        self.assertEqual(inicio["huella_codigo"], oq.huella_codigo())
        self.assertTrue(inicio["verificacion_previa"]["ok"])
        self.assertEqual(len(inicio["lanzamientos"]), 1)
        primero = inicio["tiempo_utc"]
        self.assertEqual(orquestador(self.raiz, Simulador()).piloto(), 0)
        inicio = self.leer(self.rutas.inicio_g2)
        self.assertEqual(len(inicio["lanzamientos"]), 2)
        self.assertEqual(inicio["tiempo_utc"], primero)                  # el sello es el del primer lanzamiento

    def test_arbol_sucio_no_arranca_salvo_permitir_arbol_sucio(self):
        def sucio(raiz):
            return {"commit": "a" * 40, "arbol_limpio": False, "sin_rastrear": []}

        sim = Simulador()
        orq = orquestador(self.raiz, sim, git=sucio)
        self.assertEqual(orq.piloto(), 1)
        self.assertEqual(sim.llamadas, [])
        self.assertFalse(self.rutas.inicio_g2.exists())
        self.assertTrue(any("--permitir-arbol-sucio" in f for f in orq.fallos), orq.fallos)
        # Sin git no se puede probar que el árbol esté limpio: falla cerrada.
        sin_git = {"commit": None, "arbol_limpio": None, "sin_rastrear": None}
        self.assertEqual(orquestador(self.raiz, Simulador(), git=lambda r: dict(sin_git)).piloto(), 1)
        orq = orquestador(self.raiz, Simulador(), git=sucio, opciones={"permitir_arbol_sucio": True})
        self.assertEqual(orq.piloto(), 0)
        inicio = self.leer(self.rutas.inicio_g2)
        self.assertTrue(inicio["lanzamientos"][0]["opciones"]["permitir_arbol_sucio"])
        self.assertFalse(inicio["git"]["arbol_limpio"])
        self.assertIn("--permitir-arbol-sucio", self.rutas.log.read_text(encoding="utf-8"))

    def test_en_humo_el_arbol_sucio_solo_se_registra(self):
        def sucio(raiz):
            return {"commit": "a" * 40, "arbol_limpio": False, "sin_rastrear": []}

        self.assertEqual(orquestador(self.raiz, Simulador(p=2), humo=True, huella=lambda: "h", git=sucio).humo(), 0)
        inicio = self.leer(oq.Rutas(self.raiz, humo=True).inicio_g2)
        self.assertFalse(inicio["git"]["arbol_limpio"])

    def test_decisiones_g2_trae_la_procedencia(self):
        self.assertEqual(orquestador(self.raiz, Simulador()).piloto(), 0)
        proc = self.leer(self.rutas.decisiones)["procedencia"]
        self.assertEqual(proc["git"], GIT_FALSO)
        self.assertIn("tiempo_utc", proc)
        self.assertEqual(proc["codigo_sha256"], oq.hashes_orquestacion())
        self.assertEqual(proc["codigo_sha256"]["orquestar_v3.py"], sha(oq.__file__))
        self.assertEqual(proc["huella_codigo"], oq.huella_codigo())
        nombres = {"calibracion_olist", "calibracion_cvrplib", "penalizacion", "fidelidad_olist", "fidelidad_cvrplib",
                   *(f"dbscan_eps_{f}" for f in oq.FACTORES_DBSCAN)}
        self.assertEqual(set(proc["campanas"]), nombres)
        for nombre, campana in proc["campanas"].items():
            self.assertEqual(campana["plan_sha256"], sha(self.rutas.g2 / nombre / "PLAN_V3.json"))
            self.assertFalse(campana["archivada"])
        self.assertTrue(proc["codigo_igual_en_g2"])
        self.assertEqual(proc["inicio_g2_sha256"], sha(self.rutas.inicio_g2))
        self.assertEqual(len(proc["calibraciones_sha256"]), 2)
        for ruta, suma in proc["calibraciones_sha256"].items():
            self.assertEqual(suma, sha(self.raiz / ruta))
        self.assertEqual(set(proc["exportaciones_g2"]), nombres)
        for exportacion in proc["exportaciones_g2"].values():
            self.assertEqual(exportacion["sha256"], sha(self.raiz / exportacion["zip"]))
        self.assertEqual(set(proc["marcas_condiciones_sha256"]), nombres - {"calibracion_olist", "calibracion_cvrplib"})
        self.assertEqual(len(proc["verificaciones_previas_sha256"]), 1)

    def test_cada_campana_de_g2_se_exporta_una_sola_vez_y_las_de_calibracion_con_parcial(self):
        sim = Simulador()
        self.assertEqual(orquestador(self.raiz, sim).piloto(), 0)
        exportar = [c for c in sim.llamadas if c[2] == "exportar"]
        self.assertEqual(len(exportar), 10)
        for comando in exportar:
            self.assertEqual("--parcial" in comando, Path(opcion(comando, "--root")).name.startswith("calibracion_"))
        for numero, nombre in (("5", "decisiones"), ("6", "verificacion")):
            self.rutas.marcador("g2", numero, nombre).unlink()
        sim = Simulador()
        self.assertEqual(orquestador(self.raiz, sim).piloto(), 0)
        self.assertNotIn(("campana_v3.py", "exportar"), sim.acciones())

    def test_resultados_g2_recibe_toda_la_custodia(self):
        self.assertEqual(orquestador(self.raiz, Simulador()).piloto(), 0)
        res = self.rutas.res_g2
        for nombre in ("decisiones_g2.json", "INFORME_G2.md", "INICIO_G2.json"):
            self.assertEqual(sha(res / nombre), sha(self.rutas.g2 / nombre))
        self.assertEqual(sorted(p.name for p in (res / "pasos").iterdir()),
                         [f"{n}-{nombre}.ok" for n, nombre in oq.PASOS_G2[:4]])
        for banco in ("olist", "cvrplib"):
            self.assertEqual(sha(res / "calibraciones" / banco / "calibracion.json"),
                             sha(self.rutas.g2 / f"calibracion_{banco}" / "calibracion.json"))
        self.assertEqual(len(list((res / "verificaciones_previas").glob("*.json"))), 1)
        self.assertEqual(sha(res / "marcas" / "penalizacion.json"),
                         sha(self.rutas.g2 / "penalizacion" / "marcas_condiciones.json"))
        # I11: el paso 5 calcula σ (calcular_sigma_g2.py) y la custodia copia sigma_g2.json; si se repite el paso 5,
        # se vuelve a calcular con los mismos datos y se copia de nuevo.
        self.assertEqual(sha(res / "sigma_g2.json"), sha(self.rutas.g2 / "sigma_g2.json"))
        primero = (self.rutas.g2 / "sigma_g2.json").read_text(encoding="utf-8")
        (self.rutas.g2 / "sigma_g2.json").write_text('{"sigma": "descriptiva"}', encoding="utf-8")
        for numero, nombre in (("5", "decisiones"), ("6", "verificacion")):
            self.rutas.marcador("g2", numero, nombre).unlink()
        self.assertEqual(orquestador(self.raiz, Simulador()).piloto(), 0)
        self.assertEqual(sha(res / "sigma_g2.json"), sha(self.rutas.g2 / "sigma_g2.json"))
        self.assertEqual(json.loads((self.rutas.g2 / "sigma_g2.json").read_text(encoding="utf-8"))["contrastes"],
                         json.loads(primero)["contrastes"])

    def test_el_aborto_se_archiva_con_sello_y_nunca_se_borra(self):
        self.assertEqual(orquestador(self.raiz, Simulador(p=1)).piloto(), 2)
        primero = self.rutas.aborto.read_text(encoding="utf-8")
        self.assertEqual(orquestador(self.raiz, Simulador(p=1)).piloto(), 2)
        archivados = sorted(self.rutas.g2.glob("ABORTO_G2-*.json"))
        self.assertEqual(len(archivados), 1)
        self.assertEqual(archivados[0].read_text(encoding="utf-8"), primero)
        self.assertTrue(self.rutas.aborto.is_file())


class AnalisisG2(ConPiloto):
    """Lote de análisis de G2: σ en el paso 5 (I11), tablas de R8, fidelidad completa (R17) y colonias medidas (I3)."""

    def test_el_paso_5_escribe_sigma_g2_descriptivo_con_su_seccion(self):
        ruta = self.rutas.g2 / "sigma_g2.json"
        sigma = self.leer(ruta)
        self.assertTrue(sigma["descriptivo"])
        self.assertIn("D-1", sigma["motivo"])
        self.assertEqual(sigma["nivel"], "20")                       # costos iguales: empate, se conserva el nivel 20
        self.assertEqual(sigma["campana"], "campanas/g2/fidelidad_olist")
        self.assertEqual(sigma["plan_sha256"], sha(self.rutas.g2 / "fidelidad_olist" / "PLAN_V3.json"))
        receta = [c for c in sigma["contrastes"] if c["papel"] == "receta_c6"]
        self.assertEqual({(c["estrato"], c["tratamiento"], c["control"]) for c in receta},
                         {(e, "km8-hgs", c) for e in ("sp-100", "sp-500") for c in ("hgs", "rc8-hgs")})
        self.assertTrue(all(c["n"] == 8 and c["sigma_pp"] == 0.0 for c in receta))
        resultado = self.leer(self.rutas.decisiones)
        self.assertEqual(resultado["sigma_g2"], {"archivo": "campanas/g2/sigma_g2.json", "sha256": sha(ruta),
                                                 "estado": "calculado", "descriptivo": True})
        self.assertNotIn("sigma", json.dumps(resultado["decisiones_finales"]))
        informe = (self.rutas.g2 / "INFORME_G2.md").read_text(encoding="utf-8")
        seccion = informe.split("## 9.", 1)[1]
        for fragmento in ("registro c6", "D-1", "sigma_pp", "km8-hgs", "rc8-hgs"):
            self.assertIn(fragmento, seccion)
        self.assertEqual(sha(self.rutas.res_g2 / "sigma_g2.json"), sha(ruta))
        self.assertEqual(sha(self.rutas.res_g2 / "INFORME_G2.md"), sha(self.rutas.g2 / "INFORME_G2.md"))

    def test_decisiones_g2_traen_las_tablas_de_r8_la_fidelidad_completa_y_las_colonias_medidas(self):
        d = self.leer(self.rutas.decisiones)
        fact = d["factibilidad_penalizacion"]
        self.assertEqual({(r["campana"], r["brazo"]) for r in fact}, {("penalizacion", "hgs"), ("penalizacion", "hgs+cal")})
        self.assertEqual({r["t"] for r in fact}, {1, 6, 20})
        self.assertTrue(all(r["tasa"] == 1.0 and r["tasa_falla_cerrada"] == 1.0 for r in fact))
        corridas = d["corridas_penalizacion"]
        self.assertEqual(len(corridas), 64)                          # (16 + 16) instancias por 2 niveles
        self.assertTrue(all(r["marcado"] is False and r["primera_factible_s"] == 0.5 for r in corridas))
        tabla = d["factor_dbscan"]["tabla"]
        self.assertEqual([t["factor"] for t in tabla], list(oq.FACTORES_DBSCAN))
        self.assertTrue(all((t["bloques"], t["bloques_marcados"], t["mediana_ips"]) == (4, 0, 2.5) for t in tabla))
        self.assertEqual({r["campana"] for r in d["factibilidad_fidelidad"]}, {"fidelidad_olist", "fidelidad_cvrplib"})
        self.assertEqual({r["t"] for r in d["factibilidad_fidelidad"] if r["campana"] == "fidelidad_cvrplib"}, {2, 8, 20})
        self.assertEqual({f["instancia"] for f in d["fidelidad_cvrplib_por_instancia"]}, {"X-n120-k6", "X-n351-k40"})
        acs = {r["estrato"]: r for r in d["iteraciones_acs"]}
        self.assertEqual((acs["sp-100"]["fuente"], acs["sp-100"]["mediana_iteraciones_6s"]), ("medida", 30.0))
        self.assertEqual(d["penalizacion_olist"]["tasa_factible_20s"], {"hgs": 1.0, "hgs+cal": 1.0})
        informe = (self.rutas.g2 / "INFORME_G2.md").read_text(encoding="utf-8")
        for fragmento in ("primera_factible_s", "mediana_ips", "tasa_falla_cerrada", "brecha_semilla_mediana",
                          "mediana_medida_6s", "Aritmética de 32 bits"):
            self.assertIn(fragmento, informe)


class AnalisisG2SinPiloto(ConPiloto):
    piloto_hecho = False

    def test_un_error_al_calcular_sigma_no_detiene_g2_y_queda_registrado(self):
        # σ es descriptivo (D-1): un fallo al calcularlo no detiene G2, se avisa y queda en sigma_g2.json.
        with mock.patch("calcular_sigma_g2.calcular", side_effect=RuntimeError("roto")):
            orq = orquestador(self.raiz, Simulador())
            self.assertEqual(orq.piloto(), 0)
        sigma = self.leer(self.rutas.g2 / "sigma_g2.json")
        self.assertEqual((sigma["estado"], sigma["descriptivo"]), ("error", True))
        self.assertIn("roto", sigma["error"])
        self.assertTrue(any("calcular_sigma_g2" in a and "roto" in a for a in orq.advertencias), orq.advertencias)
        self.assertEqual(self.leer(self.rutas.decisiones)["sigma_g2"]["estado"], "error")
        self.assertIn("no se pudo calcular", (self.rutas.g2 / "INFORME_G2.md").read_text(encoding="utf-8"))
        self.assertTrue(self.rutas.marcador("g2", "6", "verificacion").is_file())


class CongeladoG3(ConPiloto):
    """I1, I9, R10 y R11 en CONGELADO_G3.json, y FIN.json frente al congelado."""

    def test_congelado_sella_codigo_humo_entorno_congelada_g2_y_earli(self):
        ok = humo_ok(self.raiz)
        (self.rutas.g2 / "sigma_g2.json").write_text('{"sigma": 1.0}', encoding="utf-8")
        self.assertEqual(orquestador(self.raiz, Simulador(), huella=lambda: "h").evaluacion(), 0)
        c = self.congelado()
        self.assertTrue(c["codigo_igual_a_g2"])
        self.assertEqual(c["diferencias_codigo_g2"], [])
        self.assertTrue(c["analisis_igual_a_g2"])
        self.assertEqual((c["huella_codigo"], c["humo_vigente"], c["humo_ok_sha256"]), ("h", True, sha(ok)))
        self.assertEqual(c["codigo_orquestacion_sha256"], oq.hashes_orquestacion())
        self.assertEqual(c["distribuciones_sha256"], {"cvrplib": "d" * 64, "olist": "d" * 64})
        self.assertEqual(c["python_base"], {"cvrplib": "C:/Python310", "olist": "C:/Python310"})
        congelada = armar_congelada(self.raiz.parent)
        self.assertEqual(c["congelada"]["ruta"], str(congelada))
        self.assertEqual(c["congelada"]["zip"], "CVRP-AMPLIACION-x.zip")
        self.assertEqual(c["congelada"]["zip_sha256"], sha(congelada / "exports" / "CVRP-AMPLIACION-x.zip"))
        self.assertEqual(c["sigma_g2_sha256"], sha(self.rutas.g2 / "sigma_g2.json"))
        self.assertEqual(c["earli_referencia_sha256"], sha(self.raiz / "verificacion" / "earli_referencia.json"))
        self.assertEqual(c["inicio_g2_sha256"], sha(self.rutas.inicio_g2))
        self.assertEqual(c["exportaciones_g2"], self.leer(self.rutas.decisiones)["procedencia"]["exportaciones_g2"])
        self.assertTrue(c["verificacion_previa"]["ok"])

    def test_codigo_distinto_del_de_g2_detiene_g3_salvo_con_texto_registrado(self):
        distinto = Simulador(codigo=lambda carpeta: {"piloto.py": "otro"})
        orq = orquestador(self.raiz, distinto)
        self.assertEqual(orq.evaluacion(), 1)
        self.assertFalse((self.rutas.res_eval / "CONGELADO_G3.json").exists())
        self.assertTrue(any("piloto.py" in f and "--codigo-distinto-registrado" in f for f in orq.fallos), orq.fallos)
        orq = orquestador(self.raiz, distinto, opciones={"codigo_distinto_registrado": "registro c11 de la sección 13"})
        self.assertEqual(orq.evaluacion(), 0)
        c = self.congelado()
        self.assertFalse(c["codigo_igual_a_g2"])
        self.assertTrue(c["diferencias_codigo_g2"])
        self.assertEqual(c["codigo_distinto_registrado"], "registro c11 de la sección 13")

    def test_analisis_distinto_del_de_g2_solo_avisa(self):
        orq = orquestador(self.raiz, Simulador(analisis=lambda carpeta: {"analizar_v3.py": "otro"}))
        self.assertEqual(orq.evaluacion(), 0)
        self.assertFalse(self.congelado()["analisis_igual_a_g2"])
        self.assertTrue(any("análisis" in a for a in orq.advertencias), orq.advertencias)

    def test_sin_campana_congelada_o_sin_su_zip_g3_no_congela(self):
        casos = {"falta": self.raiz.parent / "no_existe"}
        vacia = self.raiz.parent / "vacia"
        (vacia / "exports").mkdir(parents=True)
        casos["sin ZIP"] = vacia
        mala = armar_congelada(self.raiz.parent / "mala")
        (mala / "exports" / "CVRP-AMPLIACION-x.zip.sha256").write_text("0" * 64 + "  CVRP-AMPLIACION-x.zip\n",
                                                                       encoding="utf-8")
        casos["SHA-256 distinto"] = mala
        for caso, carpeta in casos.items():
            with self.subTest(caso=caso):
                orq = orquestador(self.raiz, Simulador(), congelada=carpeta)
                self.assertEqual(orq.evaluacion(), 1)
                self.assertTrue(any("congelada" in f for f in orq.fallos), orq.fallos)
                self.assertFalse((self.rutas.res_eval / "CONGELADO_G3.json").exists())

    def test_sin_cifras_de_earli_g3_no_congela_y_en_humo_solo_avisa(self):
        earli = self.raiz / "verificacion" / "earli_referencia.json"
        earli.unlink()
        orq = orquestador(self.raiz, Simulador())
        self.assertEqual(orq.evaluacion(), 1)
        self.assertTrue(any("earli_referencia.json" in f for f in orq.fallos), orq.fallos)
        pendiente = copy.deepcopy(EARLI_COMPLETO)
        pendiente["brecha_hgs_def"] = None
        earli.write_text(json.dumps(pendiente), encoding="utf-8")
        orq = orquestador(self.raiz, Simulador())
        self.assertEqual(orq.evaluacion(), 1)
        self.assertTrue(any("brecha_hgs_def" in f for f in orq.fallos), orq.fallos)
        earli.write_text(json.dumps(EARLI_COMPLETO), encoding="utf-8")
        self.assertEqual(orquestador(self.raiz, Simulador()).evaluacion(), 0)
        otra = armar_raiz(tempfile.mkdtemp(dir=self.tmp.name))
        (otra / "verificacion" / "earli_referencia.json").unlink()
        self.assertEqual(orquestador(otra, Simulador(p=2), humo=True, huella=lambda: "h").humo(), 0)
        self.assertIn("earli_referencia.json", (otra / oq.CARPETA_HUMO / "INFORME_HUMO.md").read_text(encoding="utf-8"))

    def test_la_plantilla_de_earli_del_repositorio_tiene_la_estructura(self):
        # D-4: la plantilla existe con todas las claves; las cifras las transcribe el autor antes de G3.
        datos = self.leer(RAIZ_REAL / "verificacion" / "earli_referencia.json")
        for ruta in oq.CIFRAS_EARLI:
            valor = datos
            for clave in ruta:
                self.assertIn(clave, valor, ruta)
                valor = valor[clave]
        self.assertEqual(oq.cifras_earli_pendientes(EARLI_COMPLETO), [])
        self.assertEqual(oq.cifras_earli_pendientes({}), [".".join(r) for r in oq.CIFRAS_EARLI])

    def test_fin_dice_si_el_analisis_coincide_con_el_congelado(self):
        self.assertEqual(orquestador(self.raiz, Simulador()).evaluacion(), 0)
        self.assertTrue(self.fin()["analisis_igual_al_congelado"])
        self.rutas.marcador("evaluacion", "6", "analizar").unlink()
        with mock.patch.object(campana_v3, "hashes_analisis", lambda: {"analizar_v3.py": "corregido"}):
            self.assertEqual(orquestador(self.raiz, Simulador()).evaluacion(), 0)
        fin = self.fin()
        self.assertFalse(fin["analisis_igual_al_congelado"])
        self.assertEqual(fin["hashes_analisis_usados"], {"analizar_v3.py": "corregido"})


class PlanesVigentes(ConPiloto):
    """I2: en cada lanzamiento de evaluacion, las configuraciones y los planes se regeneran y se comparan."""

    def setUp(self):
        super().setUp()
        self.assertEqual(orquestador(self.raiz, Simulador()).evaluacion(), 0)

    def test_si_nada_cambio_sigue(self):
        sim = Simulador()
        self.assertEqual(orquestador(self.raiz, sim).evaluacion(), 0)
        self.assertEqual(sim.llamadas, [])

    def test_si_cambia_el_perfil_la_evaluacion_falla_e_indica_que_borrar(self):
        sim = Simulador()
        estratos = [("sp", 100, "test", "0-127"), *oq.PERFIL_REAL["ev_olist"][1:]]
        with mock.patch.dict(oq.PERFIL_REAL, {"ev_olist": estratos}):
            orq = orquestador(self.raiz, sim)
            self.assertEqual(orq.evaluacion(), 1)
        self.assertEqual(sim.llamadas, [])
        texto = " ".join(orq.fallos)
        self.assertIn("olist", texto)
        self.assertIn("campanas/evaluacion", texto)

    def test_enmienda_c10_25_un_perfil_con_un_punto_mayor_que_el_presupuesto_detiene_la_evaluacion(self):
        sim = Simulador()
        with mock.patch.dict(oq.PERFIL_REAL, {"ev_puntos_olist": [1, 6, 20]}):
            orq = orquestador(self.raiz, sim)
            self.assertEqual(orq.evaluacion(), 1)
        self.assertEqual(sim.llamadas, [])
        self.assertTrue(any("[20]" in f and "presupuesto de 7 s" in f for f in orq.fallos), orq.fallos)

    def test_si_cambian_las_decisiones_de_g2_la_evaluacion_falla(self):
        decisiones = self.leer(self.rutas.decisiones)
        decisiones["nota"] = "editado despues de G3"
        self.rutas.decisiones.write_text(json.dumps(decisiones), encoding="utf-8")
        orq = orquestador(self.raiz, Simulador())
        self.assertEqual(orq.evaluacion(), 1)
        self.assertTrue(any("decisiones_g2.json" in f for f in orq.fallos), orq.fallos)

    def test_un_plan_preparado_con_otra_configuracion_falla(self):
        ruta = self.rutas.evaluacion / "cvrplib" / "PLAN_V3.json"
        plan = self.leer(ruta)
        plan["hashes"]["configuracion"]["config_sha256"] = "0" * 64
        ruta.write_text(json.dumps(plan), encoding="utf-8")
        orq = orquestador(self.raiz, Simulador())
        self.assertEqual(orq.evaluacion(), 1)
        self.assertTrue(any("config_sha256" in f and "cvrplib" in f for f in orq.fallos), orq.fallos)


class CondicionesOrquestador(ConPiloto):
    """I4: verificación previa, muestreo de condiciones.jsonl y subcomando condiciones."""
    piloto_hecho = False

    def test_piloto_y_evaluacion_corren_la_verificacion_antes_de_todo(self):
        orden = []
        sim = Simulador()

        def runner(comando, cwd, log):
            orden.append("comando")
            return sim(comando, cwd, log)

        def verificacion(raiz):
            orden.append("verificacion")
            return copy.deepcopy(VERIFICACION_OK)

        self.assertEqual(orquestador(self.raiz, runner, verificacion=verificacion).piloto(), 0)
        self.assertEqual((orden[0], orden.count("verificacion")), ("verificacion", 1))
        orden.clear()
        self.assertEqual(orquestador(self.raiz, runner, verificacion=verificacion).evaluacion(), 0)
        self.assertEqual((orden[0], orden.count("verificacion")), ("verificacion", 1))
        self.assertEqual(len(list(self.rutas.verificaciones("g2").glob("*.json"))), 1)
        self.assertEqual(len(list(self.rutas.verificaciones("evaluacion").glob("*.json"))), 1)
        self.assertTrue(self.congelado()["verificacion_previa"]["ok"])

    def test_si_la_verificacion_falla_salen_con_1_sin_correr_nada(self):
        def mala(raiz):
            return {"ok": False, "motivos": ["ocupación media del sistema 0.200 > 0.06 en 60 s"], "medidas": {}}

        sim = Simulador()
        orq = orquestador(self.raiz, sim, verificacion=mala)
        self.assertEqual(orq.piloto(), 1)
        self.assertEqual(sim.llamadas, [])
        self.assertTrue(any("--forzar-condiciones" in f and "ocupación" in f for f in orq.fallos), orq.fallos)
        instantaneas = list(self.rutas.verificaciones("g2").glob("*.json"))
        self.assertEqual(len(instantaneas), 1)                      # la instantánea se guarda aunque falle
        self.assertFalse(self.leer(instantaneas[0])["ok"])
        self.assertFalse(self.rutas.inicio_g2.exists())
        self.assertEqual(orquestador(self.raiz, Simulador()).piloto(), 0)
        sim = Simulador()
        self.assertEqual(orquestador(self.raiz, sim, verificacion=mala).evaluacion(), 1)
        self.assertEqual(sim.llamadas, [])

    def test_forzar_condiciones_la_salta_y_queda_registrado(self):
        llamadas = []

        def verificacion(raiz):
            llamadas.append(raiz)
            return copy.deepcopy(VERIFICACION_OK)

        forzar = {"forzar_condiciones": True}
        self.assertEqual(orquestador(self.raiz, Simulador(), verificacion=verificacion, opciones=forzar).piloto(), 0)
        self.assertEqual(llamadas, [])
        inicio = self.leer(self.rutas.inicio_g2)
        self.assertTrue(inicio["verificacion_previa"]["forzada"])
        self.assertTrue(inicio["lanzamientos"][0]["opciones"]["forzar_condiciones"])
        self.assertIn("--forzar-condiciones", self.rutas.log.read_text(encoding="utf-8"))
        self.assertEqual(orquestador(self.raiz, Simulador(), verificacion=verificacion, opciones=forzar).evaluacion(), 0)
        self.assertEqual(llamadas, [])
        self.assertTrue(self.congelado()["verificacion_previa"]["forzada"])

    def test_en_humo_solo_se_registra_y_en_dry_run_no_se_mide(self):
        def mala(raiz):
            return {"ok": False, "motivos": ["OneDrive.exe está corriendo"], "medidas": {}}

        self.assertEqual(orquestador(self.raiz, Simulador(p=2), humo=True, huella=lambda: "h",
                                     verificacion=mala).humo(), 0)
        texto = (self.raiz / oq.CARPETA_HUMO / "INFORME_HUMO.md").read_text(encoding="utf-8")
        self.assertIn("verificación previa", texto)
        self.assertIn("OneDrive.exe está corriendo", texto)
        self.assertIn("VEREDICTO: HUMO OK", texto)

        def prohibida(raiz):
            raise AssertionError("el dry-run no mide la máquina")

        otra = armar_raiz(tempfile.mkdtemp(dir=self.tmp.name))
        codigo, texto = lanzar(["todo", "--dry-run"], otra, Simulador(), verificacion=prohibida)
        self.assertEqual(codigo, 0, texto)
        self.assertIn("se correría la verificación previa", texto)
        self.assertFalse((otra / "campanas").exists())

    def test_el_muestreador_corre_durante_piloto_evaluacion_y_humo(self):
        orq = orquestador(self.raiz, Simulador())
        self.assertEqual(orq.piloto(), 0)
        self.assertEqual(orq.evaluacion(), 0)
        creados = MuestreadorFalso.creados
        self.assertEqual([m.ruta for m in creados], [self.rutas.condiciones] * 2)
        self.assertTrue(all(m.iniciado and m.detenido for m in creados))
        self.assertEqual(self.rutas.condiciones, self.raiz / "campanas" / "condiciones.jsonl")
        creados.clear()
        self.assertEqual(orquestador(self.raiz, Simulador(p=2), humo=True, huella=lambda: "h").humo(), 0)
        self.assertEqual([m.ruta for m in creados], [self.raiz / oq.CARPETA_HUMO / "condiciones.jsonl"])

    def test_subcomando_condiciones_mide_e_imprime_sin_escribir(self):
        llamadas = []

        def medir(segundos, raiz, **kwargs):
            llamadas.append((segundos, Path(raiz)))
            return {"ok": False, "motivos": ["OneDrive.exe está corriendo"],
                    "medidas": {"ocupacion_media": 0.031, "ocupacion_max": 0.05, "energia_inicio": {"ac": 1},
                                "disco_libre_gb": 40.0, "ram_libre_gb": 9.5, "onedrive_activo": True,
                                "procesos_cpu": [{"pid": 1, "nombre": "OneDrive.exe", "cpu_s": 0.8}]}}

        def prohibido(*a, **k):
            raise AssertionError("condiciones no ejecuta comandos ni toma el candado")

        salida = io.StringIO()
        with mock.patch.object(condiciones_v3, "verificacion_previa", medir), contextlib.redirect_stdout(salida):
            codigo = oq.main(["condiciones", "--segundos", "3", "--raiz", str(self.raiz)], runner=prohibido,
                             establecer_despierto=prohibido, popen=prohibido)
        self.assertEqual(codigo, 1)
        self.assertEqual(llamadas, [(3.0, self.raiz)])
        texto = salida.getvalue()
        for esperado in ("CONDICIONES: NO CUMPLE", "OneDrive.exe está corriendo", "0.031", "OneDrive.exe"):
            self.assertIn(esperado, texto)
        self.assertFalse((self.raiz / "campanas").exists())


class Contaminacion(ConPiloto):
    """I5: campañas de G2 contaminadas (archivadas, aborto condiciones_contaminadas) y bloques de la evaluación con
    batería o suspensión (invalidados y repetidos, hasta 2 rondas)."""
    piloto_hecho = False

    def bateria(self, instancia, metodo="hgs", solo_vez=None):
        return lambda i, m, vez: {"ac_fin": 0} if (i == instancia and m == metodo
                                                     and solo_vez in (None, vez)) else {}

    def test_campana_de_g2_con_bateria_se_archiva_y_g2_aborta(self):
        sim = Simulador(condiciones=self.bateria("olist-sp-500-validation-003"))
        self.assertEqual(orquestador(self.raiz, sim).piloto(), 2)
        aborto = self.leer(self.rutas.aborto)
        self.assertEqual({m["codigo"] for m in aborto["motivos"]}, {"condiciones_contaminadas"})
        archivadas = sorted(p.name for p in self.rutas.g2.glob("penalizacion-contaminada-*"))
        self.assertEqual(len(archivadas), 1)
        self.assertFalse((self.rutas.g2 / "penalizacion").exists())
        self.assertFalse(self.rutas.marcador("g2", "2", "penalizacion").exists())
        marcas = self.leer(self.rutas.g2 / archivadas[0] / "marcas_condiciones.json")
        self.assertEqual(marcas["repetir"], ["olist-sp-500-validation-003__s100003"])
        self.assertTrue(marcas["contaminada"])
        # Relanzar repite el paso con una campaña nueva; la archivada y el aborto se conservan y se custodian.
        sim = Simulador()
        self.assertEqual(orquestador(self.raiz, sim).piloto(), 0)
        self.assertTrue((self.rutas.g2 / "penalizacion" / "PLAN_V3.json").is_file())
        self.assertEqual(len(list(self.rutas.g2.glob("ABORTO_G2-*.json"))), 1)
        self.assertEqual(len(list(self.rutas.g2.glob("penalizacion-contaminada-*"))), 1)
        exportar = [c for c in sim.llamadas if c[2] == "exportar" and "-contaminada-" in opcion(c, "--root")]
        self.assertEqual(len(exportar), 1)
        self.assertIn("--parcial", exportar[0])
        proc = self.leer(self.rutas.decisiones)["procedencia"]
        self.assertTrue(proc["campanas"][archivadas[0]]["archivada"])
        self.assertIn(archivadas[0], proc["exportaciones_g2"])

    def test_el_informe_lista_los_intentos_conservados(self):
        # I10, punto 3: se conservan todos los intentos y cuenta el último completo. INFORME_G2.md y la procedencia
        # nombran la campaña archivada y el aborto archivado, con su SHA-256.
        sim = Simulador(condiciones=self.bateria("olist-sp-500-validation-003"))
        self.assertEqual(orquestador(self.raiz, sim).piloto(), 2)
        self.assertEqual(orquestador(self.raiz, Simulador()).piloto(), 0)
        archivada = next(self.rutas.g2.glob("penalizacion-contaminada-*")).name
        aborto = next(self.rutas.g2.glob("ABORTO_G2-*.json"))
        proc = self.leer(self.rutas.decisiones)["procedencia"]
        self.assertEqual(proc["abortos_archivados"], {f"campanas/g2/{aborto.name}": sha(aborto)})
        texto = (self.rutas.g2 / "INFORME_G2.md").read_text(encoding="utf-8")
        for fragmento in (archivada, aborto.name, "cuenta el último completo", "nunca por sus resultados"):
            self.assertIn(fragmento, texto)

    def test_mas_del_10_por_ciento_de_bloques_marcados_contamina(self):
        def ocupado(n):
            # Solo en el piloto de penalización: con el nivel 20, ningún otro piloto corre hgs+cal.
            ids = {f"olist-sp-500-validation-{i:03d}" for i in range(n)}
            return lambda i, m, vez: {"ocupacion_sistema": 0.95} if i in ids and m == "hgs+cal" else {}

        self.assertEqual(orquestador(self.raiz, Simulador(condiciones=ocupado(4))).piloto(), 2)   # 4 de 32
        self.assertEqual(len(list(self.rutas.g2.glob("penalizacion-contaminada-*"))), 1)
        otra = armar_raiz(tempfile.mkdtemp(dir=self.tmp.name))
        self.assertEqual(orquestador(otra, Simulador(condiciones=ocupado(3))).piloto(), 0)        # 3 de 32
        marcas = self.leer(otra / "campanas" / "g2" / "penalizacion" / "marcas_condiciones.json")
        self.assertEqual(len(marcas["marcados"]), 3)
        self.assertFalse(marcas["contaminada"])

    def test_las_filas_deterministas_reales_no_contaminan_g2(self):
        # Corrección del 01/12/2026: con las filas de Clarke-Wright como salen en una máquina limpia (milisegundos y
        # ocupación None o 1,0), G2 no aborta y marcas_condiciones.json las cuenta aparte.
        self.assertEqual(orquestador(self.raiz, Simulador()).piloto(), 0)
        self.assertFalse(self.rutas.aborto.exists())
        for campana in ("fidelidad_olist", "fidelidad_cvrplib"):
            marcas = self.leer(self.rutas.g2 / campana / "marcas_condiciones.json")
            self.assertEqual((marcas["marcados"], marcas["contaminada"]), ([], False), campana)
            self.assertGreater(marcas["filas_ocupacion_no_medible"], 0, campana)
            self.assertEqual(marcas["umbrales"]["segundos_min_ocupacion"], condiciones_v3.SEGUNDOS_MIN_OCUPACION)

    def test_en_humo_la_contaminacion_es_advertencia_y_no_se_archiva(self):
        sim = Simulador(p=2, condiciones=self.bateria("olist-sp-500-validation-000"))
        self.assertEqual(orquestador(self.raiz, sim, humo=True, huella=lambda: "h").humo(), 0)
        h = oq.Rutas(self.raiz, humo=True)
        self.assertFalse(list(h.g2.glob("*-contaminada-*")))
        self.assertIn("condiciones_contaminadas", (h.campanas / "INFORME_HUMO.md").read_text(encoding="utf-8"))

    def evaluar(self, condiciones):
        self.assertEqual(orquestador(self.raiz, Simulador()).piloto(), 0)
        sim = Simulador(condiciones=condiciones)
        orq = orquestador(self.raiz, sim)
        return orq, orq.evaluacion(), sim

    def test_bloques_de_la_evaluacion_con_bateria_se_invalidan_y_se_repiten(self):
        orq, codigo, sim = self.evaluar(self.bateria("X-n120-k6", solo_vez=1))
        self.assertEqual(codigo, 0)
        replicas = len(oq.PERFIL_REAL["ev_cvrplib_replicas"])
        self.assertEqual(len(sim.invalidados), replicas)            # todas las réplicas de X-n120-k6
        self.assertTrue(all(b.startswith("X-n120-k6__s") and "ac_fin = 0" in m and "ronda 1" in m
                            for _, b, m in sim.invalidados))
        acciones = [c[2] for c in sim.llamadas if c[2] in ("ejecutar", "invalidar")
                    and Path(opcion(c, "--root")).name == "cvrplib"]
        self.assertEqual(acciones, ["ejecutar"] + ["invalidar"] * replicas + ["ejecutar"])
        marcas = self.leer(self.rutas.evaluacion / "cvrplib" / "marcas_condiciones.json")
        self.assertEqual((len(marcas["rondas"]), marcas["repetir"], len(marcas["invalidados"])), (2, [], replicas))
        bloque = self.rutas.evaluacion / "cvrplib" / "bloques" / "X-n120-k6__s201"
        self.assertTrue((bloque / "invalidado-intento-1").is_dir())
        self.assertTrue((bloque / "final" / "READY.json").is_file())
        self.assertTrue((self.rutas.evaluacion / "olist" / "marcas_condiciones.json").is_file())

    def test_como_mucho_dos_rondas_y_lo_pendiente_se_avisa(self):
        orq, codigo, sim = self.evaluar(self.bateria("X-n120-k6"))
        self.assertEqual(codigo, 0)
        replicas = len(oq.PERFIL_REAL["ev_cvrplib_replicas"])
        self.assertEqual(self.ejecutados(sim).count("cvrplib"), 3)
        self.assertEqual(len(sim.invalidados), 2 * replicas)
        marcas = self.leer(self.rutas.evaluacion / "cvrplib" / "marcas_condiciones.json")
        self.assertEqual(len(marcas["rondas"]), 3)
        self.assertEqual(len(marcas["repetir"]), replicas)
        self.assertTrue(any("cvrplib" in a and "siguen" in a for a in orq.advertencias), orq.advertencias)

    def test_espera_la_corriente_antes_de_cada_ronda(self):
        self.assertEqual(orquestador(self.raiz, Simulador()).piloto(), 0)
        lecturas = iter([{"ac": 0, "bateria_pct": 90}, {"ac": 0, "bateria_pct": 89}] + [{"ac": 1}] * 50)
        self.assertEqual(orquestador(self.raiz, Simulador(), energia=lambda: next(lecturas)).evaluacion(), 0)
        log = self.rutas.log.read_text(encoding="utf-8")
        self.assertIn("ADVERTENCIA sin corriente", log)
        self.assertIn("volvió la corriente", log)


class CalibracionOrquestador(ConPiloto):
    """I6 (2.7): una calibración no coherente se archiva y se repite una sola vez por lanzamiento."""
    piloto_hecho = False

    def calibrados(self, sim):
        return [Path(opcion(c, "--root")).name for c in sim.llamadas if c[2] == "calibrar"]

    def test_incoherente_se_archiva_y_se_repite_una_vez(self):
        sim = Simulador(coherente=lambda banco, vez: not (banco == "olist" and vez == 1))
        self.assertEqual(orquestador(self.raiz, sim).piloto(), 0)
        self.assertEqual(self.calibrados(sim), ["calibracion_olist", "calibracion_olist", "calibracion_cvrplib"])
        intentos = self.leer(self.rutas.decisiones)["calibracion_intentos"]
        self.assertEqual([i["coherente"] for i in intentos["olist"]], [False, True])
        self.assertEqual(len(intentos["cvrplib"]), 1)
        for intento in intentos["olist"]:
            self.assertEqual(intento["sha256"], sha(self.raiz / intento["archivo"]))
        self.assertIn("se repite una sola vez", self.rutas.log.read_text(encoding="utf-8"))

    def test_dos_incoherentes_abortan_con_calibracion_incoherente(self):
        sim = Simulador(coherente=lambda banco, vez: banco != "cvrplib")
        self.assertEqual(orquestador(self.raiz, sim).piloto(), 2)
        self.assertEqual({m["codigo"] for m in self.leer(self.rutas.aborto)["motivos"]}, {"calibracion_incoherente"})
        self.assertEqual(self.calibrados(sim).count("calibracion_cvrplib"), 2)
        self.assertNotIn(("campana_v3.py", "ejecutar"), sim.acciones())
        # Relanzar con la máquina limpia: otra medición (sin borrar ningún intento) y, coherente, sigue.
        sim = Simulador()
        self.assertEqual(orquestador(self.raiz, sim).piloto(), 0)
        self.assertEqual(self.calibrados(sim), ["calibracion_cvrplib"])
        intentos = self.leer(self.rutas.decisiones)["calibracion_intentos"]["cvrplib"]
        self.assertEqual([i["coherente"] for i in intentos], [False, False, True])

    def test_en_humo_la_incoherencia_es_advertencia(self):
        sim = Simulador(p=2, coherente=lambda banco, vez: False)
        self.assertEqual(orquestador(self.raiz, sim, humo=True, huella=lambda: "h").humo(), 0)
        self.assertEqual(len(self.calibrados(sim)), 4)
        self.assertIn("calibracion_incoherente", (self.raiz / oq.CARPETA_HUMO / "INFORME_HUMO.md").read_text(
            encoding="utf-8"))

    def test_el_tope_de_p_es_5(self):
        codigo, texto = lanzar(["piloto", "--dry-run"], self.raiz, Simulador())
        self.assertEqual(codigo, 0)
        self.assertIn("--max-workers 5", texto)


class IntegracionHumo(unittest.TestCase):
    """I8: campaña de integración del humo, y --aceptar-bloques-fallidos en la evaluación."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.raiz = armar_raiz(self.tmp.name)
        self.h = oq.Rutas(self.raiz, humo=True)

    def humo(self, sim):
        return orquestador(self.raiz, sim, humo=True, huella=lambda: "h").humo()

    def informe(self):
        return (self.h.campanas / "INFORME_HUMO.md").read_text(encoding="utf-8")

    def test_corre_despues_del_g2_del_humo_y_antes_de_su_evaluacion_y_no_entra_en_nada(self):
        sim = Simulador(p=2)
        self.assertEqual(self.humo(sim), 0)
        ejecutados = [f"{Path(opcion(c, '--root')).parent.name}/{Path(opcion(c, '--root')).name}"
                      for c in sim.llamadas if c[2] == "ejecutar"]
        orden = [ejecutados.index(n) for n in ("g2/fidelidad_cvrplib", "integracion/olist", "integracion/cvrplib",
                                               "evaluacion/cvrplib")]
        self.assertEqual(orden, sorted(orden))
        self.assertEqual(len(sim.configs[str(self.h.integracion / "olist")]["instancias"]), 3)
        self.assertEqual(len(sim.configs[str(self.h.integracion / "cvrplib")]["instancias"]), 10)
        texto = self.informe()
        self.assertIn("| integracion/olist | 3 | 3 |", texto)
        self.assertIn("| integracion/cvrplib | 10 | 10 |", texto)
        analizar = next(c for c in sim.llamadas if Path(c[1]).name == "analizar_v3.py")
        self.assertEqual(analizar[analizar.index("--campanas") + 1:analizar.index("--campanas") + 3],
                         [self.h.evaluacion / "cvrplib", self.h.evaluacion / "olist"])
        campanas_g2 = json.loads(self.h.decisiones.read_text(encoding="utf-8"))["procedencia"]["campanas"]
        self.assertFalse([n for n in campanas_g2 if "integracion" in n])

    def test_un_bloque_fallido_o_un_desborde_en_la_integracion_es_3(self):
        sim = Simulador(p=2, fallar=lambda a, c: a == "ejecutar" and c.parent.name == "integracion" and c.name == "cvrplib")
        self.assertEqual(self.humo(sim), 3)
        self.assertIn("integracion/cvrplib", self.informe())
        self.raiz = armar_raiz(tempfile.mkdtemp(dir=self.tmp.name))
        self.h = oq.Rutas(self.raiz, humo=True)
        self.assertEqual(self.humo(Simulador(p=2, desborde=lambda i, m: i.startswith("olist-rio-500") and m == "hgs")), 3)
        self.assertIn("integracion/olist: desborde_detectado", self.informe())

    def test_prepara_los_planes_reales_de_la_evaluacion_sin_correrlos(self):
        # Corrección del 01/12/2026: el humo prepara en planes_reales/ los dos planes de la evaluación con el perfil
        # real, así que toda instancia de prueba se carga y se valida (precondiciones de 32 bits incluidas) antes de G2.
        sim = Simulador(p=2)
        self.assertEqual(self.humo(sim), 0)
        carpeta = self.h.campanas / "planes_reales"
        # Enmienda c10.25: 320 instancias de Olist (704 con D-1) y 12 de CVRPLIB con 3 réplicas (36 bloques; antes 120).
        self.assertEqual(len(sim.configs[str(carpeta / "olist")]["instancias"]), 320)
        self.assertEqual(len(sim.configs[str(carpeta / "cvrplib")]["instancias"]), 12)
        self.assertEqual((sim.configs[str(carpeta / "olist")]["presupuesto_s"],
                          sim.configs[str(carpeta / "cvrplib")]["presupuesto_s"]), (7, 9))
        self.assertFalse([c for c in sim.llamadas if c[2] != "preparar" and "planes_reales" in str(c)])
        texto = self.informe()
        self.assertIn("| planes_reales/olist | 320 | 320 |", texto)
        self.assertIn("| planes_reales/cvrplib | 12 | 36 |", texto)
        # Las dos expresiones regulares con que el lanzador de la noche (cadena_g2.ps1, RevisarHumo) exige estas filas.
        self.assertRegex(texto, r"\| planes_reales/olist \| 320 \| 320 \|")
        self.assertRegex(texto, r"\| planes_reales/cvrplib \| 12 \| 36 \|")
        self.assertNotIn("planes_reales", json.dumps(json.loads(self.h.decisiones.read_text(encoding="utf-8"))))
        # Si una instancia no carga, `preparar` falla y el humo también.
        self.raiz = armar_raiz(tempfile.mkdtemp(dir=self.tmp.name))
        self.h = oq.Rutas(self.raiz, humo=True)
        sim = Simulador(p=2, fallar=lambda a, c: a == "preparar" and c.parent.name == "planes_reales" and c.name == "olist")
        self.assertEqual(self.humo(sim), 3)
        self.assertIn("planes_reales/olist", self.informe())

    def test_el_dry_run_la_muestra(self):
        codigo, texto = lanzar(["humo", "--dry-run"], self.raiz, Simulador())
        self.assertEqual(codigo, 0)
        for esperado in ("integracion", "olist-rio-500-validation.npz", "X-n125-k30", "planes_reales"):
            self.assertIn(esperado, texto)
        self.assertFalse((self.raiz / oq.CARPETA_HUMO).exists())


class BloquesFallidosEvaluacion(ConPiloto):
    """I8 (regla del bloque con error determinista) y R3 (Olist aunque CVRPLIB falle)."""

    FALLA = "olist-sp-100-test-003__s100003"

    def test_sin_la_opcion_un_bloque_fallido_detiene_con_1(self):
        sim = Simulador(fallar_bloque=lambda carpeta, b, vez: b == self.FALLA)
        orq = orquestador(self.raiz, sim)
        self.assertEqual(orq.evaluacion(), 1)
        self.assertEqual(self.ejecutados(sim), ["cvrplib", "olist"])
        self.assertFalse(self.rutas.marcador("evaluacion", "4", "ejecutar-olist").exists())
        self.assertFalse((self.rutas.res_eval / "FIN.json").exists())

    def test_con_aceptar_bloques_fallidos_sigue_verifica_analiza_y_lo_registra(self):
        sim = Simulador(fallar_bloque=lambda carpeta, b, vez: b == self.FALLA)
        orq = orquestador(self.raiz, sim, opciones={"aceptar_bloques_fallidos": True})
        self.assertEqual(orq.evaluacion(), 0)
        self.assertEqual(self.ejecutados(sim), ["cvrplib", "olist", "olist"])   # una ronda más antes de aceptar
        marcador = self.leer(self.rutas.marcador("evaluacion", "4", "ejecutar-olist"))
        self.assertEqual(marcador["bloques_fallidos_aceptados"], [self.FALLA])
        exportar = {Path(opcion(c, "--root")).name: "--parcial" in c for c in sim.llamadas if c[2] == "exportar"}
        self.assertEqual(exportar, {"cvrplib": False, "olist": True})
        self.assertEqual(self.fin()["bloques_fallidos_aceptados"], {"cvrplib": [], "olist": [self.FALLA]})
        self.assertIn("--aceptar-bloques-fallidos", self.rutas.log.read_text(encoding="utf-8"))

    def test_olist_corre_aunque_cvrplib_falle_y_cvrplib_se_reintenta_una_vez(self):
        sim = Simulador(fallar=lambda a, c: a == "ejecutar" and c.name == "cvrplib")
        self.assertEqual(orquestador(self.raiz, sim).evaluacion(), 1)
        self.assertEqual(self.ejecutados(sim), ["cvrplib", "olist", "cvrplib"])
        self.assertEqual(self.marcadores("evaluacion", oq.PASOS_EVALUACION), [True, True, False, True, False, False, False])

    def test_si_el_reintento_de_cvrplib_pasa_la_evaluacion_termina(self):
        veces = Counter()

        def fallar(accion, carpeta):
            if accion == "ejecutar" and carpeta.name == "cvrplib":
                veces[carpeta] += 1
                return veces[carpeta] == 1
            return False

        sim = Simulador(fallar=fallar)
        self.assertEqual(orquestador(self.raiz, sim).evaluacion(), 0)
        self.assertEqual(self.ejecutados(sim), ["cvrplib", "olist", "cvrplib"])
        self.assertTrue(all(self.marcadores("evaluacion", oq.PASOS_EVALUACION)))


class SimuladorConRegistros(Simulador):
    """Como el simulador, pero cada ejecutar deja los registros de campana_v3 (sesiones, errores y ESTADO.json) y el
    bloque elegido se publica en su segundo intento, tras un fallo."""

    def __init__(self, reintentado, **kwargs):
        super().__init__(**kwargs)
        self.reintentado = reintentado

    def ejecutar(self, comando):
        carpeta = Path(opcion(comando, "--root"))
        codigo = super().ejecutar(comando)
        with (carpeta / "sesiones.jsonl").open("a", encoding="utf-8") as archivo:
            archivo.write(json.dumps({"evento": "inicio", "pid": 1}) + "\n" + json.dumps({"evento": "fin"}) + "\n")
        final = carpeta / "bloques" / self.reintentado / "final"
        if final.is_dir():
            datos = json.loads((final / "bloque.json").read_text(encoding="utf-8"))
            datos["intento"] = 2
            (final / "bloque.json").write_text(json.dumps(datos), encoding="utf-8")
            (carpeta / "errores.jsonl").write_text(json.dumps({"bloque": self.reintentado, "tipo": "fallo", "intento": 1,
                                                               "mensaje": "terminó sin publicar"}) + "\n",
                                                   encoding="utf-8")
        (carpeta / "ESTADO.json").write_text(json.dumps({"estado": "completa"}), encoding="utf-8")
        return codigo


class Operacion(ConPiloto):
    """R4 (historia operativa en resultados/evaluacion/operacion y su resumen en FIN.json), R20 (estabilidad) y R6
    (--datos-olist)."""

    def test_el_paso_7_copia_la_operacion_y_fin_la_resume(self):
        self.rutas.condiciones.write_text(json.dumps({"utc": INICIO_BLOQUE, "ac": 1, "suspension_s": 0.0}) + "\n",
                                          encoding="utf-8")
        reintentado = "olist-sp-100-test-002__s100002"
        self.assertEqual(orquestador(self.raiz, SimuladorConRegistros(reintentado)).evaluacion(), 0)
        operacion = self.fin()["operacion"]
        carpeta = self.raiz / operacion["carpeta"]
        self.assertEqual(carpeta, self.rutas.operacion)
        archivos = operacion["archivos_sha256"]
        for relativo in ("orquestacion.log", "condiciones.jsonl", "estabilidad.json", "olist/errores.jsonl",
                         "olist/sesiones.jsonl", "olist/ESTADO.json", "olist/marcas_condiciones.json",
                         "cvrplib/marcas_condiciones.json"):
            self.assertIn(relativo, archivos)
        self.assertTrue(any(r.startswith("verificaciones_previas/") for r in archivos))
        for relativo, suma in archivos.items():
            self.assertEqual(suma, sha(carpeta / relativo))
        resumen = operacion["resumen"]["olist"]
        self.assertEqual(resumen["sesiones"], 1)
        self.assertEqual(resumen["publicados_en_intento_mayor_que_1"],
                         {reintentado: {"intento": 2, "motivos": ["terminó sin publicar"]}})
        self.assertEqual((resumen["invalidados"], resumen["marcados"]), ({}, []))
        estabilidad = self.leer(carpeta / "estabilidad.json")
        self.assertEqual(estabilidad["cvrplib"]["brazo"], "hgs")
        self.assertEqual(estabilidad["cvrplib"]["bloques"], 12 * len(oq.PERFIL_REAL["ev_cvrplib_replicas"]))
        self.assertEqual(estabilidad["olist"]["bloques"], 4 + 4 + 1 + 1 + 1)              # PERFIL_RAPIDO

    def test_datos_olist_se_pasa_a_verificar_y_a_analizar(self):
        sim = Simulador()
        datos = self.raiz.parent / "datos_movidos"
        self.assertEqual(orquestador(self.raiz, sim, opciones={"datos_olist": datos}).evaluacion(), 0)
        verificar = [c for c in sim.llamadas if c[2] == "verificar"]
        self.assertEqual(len(verificar), 2)
        self.assertTrue(all(Path(opcion(c, "--datos-olist")) == datos for c in verificar))
        analizar = next(c for c in sim.llamadas if Path(c[1]).name == "analizar_v3.py")
        self.assertEqual(Path(opcion(analizar, "--datos-olist")), datos)

    def test_analizar_recibe_las_marcas_de_condiciones_y_las_cifras_de_earli(self):
        # I5 (3.4 de la ronda final): el paso 6 pasa a analizar_v3 las marcas de condiciones de las dos campañas de la
        # evaluación (para la marca de cada corrida y la sensibilidad sin bloques marcados), e I13, las cifras de EARLI.
        sim = Simulador()
        self.assertEqual(orquestador(self.raiz, sim).evaluacion(), 0)
        analizar = next(c for c in sim.llamadas if Path(c[1]).name == "analizar_v3.py")
        i = analizar.index("--marcas")
        self.assertEqual([Path(x) for x in analizar[i + 1:i + 3]],
                         [self.rutas.evaluacion / "cvrplib" / "marcas_condiciones.json",
                          self.rutas.evaluacion / "olist" / "marcas_condiciones.json"])
        for ruta in analizar[i + 1:i + 3]:
            self.assertTrue(Path(ruta).is_file(), ruta)          # el paso de ejecución ya las escribió
        self.assertEqual(Path(opcion(analizar, "--earli")), self.rutas.earli)
        # El parser real de analizar_v3 acepta el comando (como el validador del dry-run).
        import analizar_v3
        with mock.patch.object(analizar_v3, "analizar") as analizar_real:
            analizar_v3.main([str(x) for x in analizar[2:]])
        argumentos = analizar_real.call_args.kwargs
        self.assertEqual([Path(m) for m in argumentos["marcas"]], [Path(x) for x in analizar[i + 1:i + 3]])
        self.assertEqual(Path(argumentos["earli"]), self.rutas.earli)


class DryRunRevision35(unittest.TestCase):
    def test_todo_dry_run_anuncia_las_reglas_nuevas_y_no_escribe(self):
        def prohibido(*a, **k):
            raise AssertionError("el dry-run no debe ejecutar nada")

        with tempfile.TemporaryDirectory() as tmp:
            raiz = armar_raiz(tmp)
            salida = io.StringIO()
            with contextlib.redirect_stdout(salida):
                codigo = oq.main(["todo", "--dry-run", "--raiz", str(raiz)], runner=prohibido,
                                 establecer_despierto=prohibido, popen=prohibido)
            texto = salida.getvalue()
            self.assertEqual(codigo, 0)
            for esperado in ("desbordes de población en cualquier brazo", "se correría la verificación previa",
                             "INICIO_G2.json", "campana_v3.py exportar", "--parcial", "integracion",
                             "marcas de condiciones", "earli_referencia.json", "--max-workers 5"):
                self.assertIn(esperado, texto)
            self.assertFalse((raiz / "campanas").exists())
            self.assertFalse((raiz / oq.CARPETA_HUMO).exists())
            self.assertFalse((raiz / "resultados").exists())

    def test_dry_run_anuncia_sigma_y_la_regla_de_20s_sin_comandos_nuevos(self):
        # I10 e I11: el plan impreso anuncia la regla de 20 s del paso 2 y el cálculo de σ del paso 5, que corre dentro
        # del orquestador (como analizar_piloto_g2), así que no agrega comandos al plan.
        def prohibido(*a, **k):
            raise AssertionError("el dry-run no debe ejecutar nada")

        with tempfile.TemporaryDirectory() as tmp:
            raiz = armar_raiz(tmp)
            salida = io.StringIO()
            with contextlib.redirect_stdout(salida):
                codigo = oq.main(["piloto", "--dry-run", "--raiz", str(raiz)], runner=prohibido,
                                 establecer_despierto=prohibido, popen=prohibido)
            texto = salida.getvalue()
            self.assertEqual(codigo, 0)
            self.assertIn("factibilidad a 20 s de los dos niveles", texto)
            self.assertIn("calcular_sigma_g2.py", texto)
            self.assertIn("sigma_g2.json", texto)
            comandos = [linea for linea in texto.splitlines() if " $ " in linea]
            self.assertTrue(comandos)
            self.assertFalse([c for c in comandos if "calcular_sigma_g2" in c or "analizar_piloto_g2" in c])
            self.assertFalse((raiz / "campanas").exists())


if __name__ == "__main__":
    unittest.main()

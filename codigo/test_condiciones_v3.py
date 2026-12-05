"""Pruebas de condiciones_v3 (I4, I5 y R20 de la auditoría previa a G2).

Verificación previa, muestreador de condiciones.jsonl, marcas de los bloques, contaminación de una campaña y lectura de
estabilidad. Todas con lecturas del sistema inyectadas y con campañas sintéticas: ninguna mide la máquina real salvo
LecturasReales, que solo comprueba que las lecturas de Windows no lanzan.
"""
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

import campana_v3
import condiciones_v3 as cv


def reloj_cpu(ocupacion=0.02, procesadores=12, paso=1.0):
    """tiempos_sistema falso: cada llamada avanza un paso con la ocupación dada (el núcleo incluye el inactivo)."""
    estado = {"inactivo": 0.0, "nucleo": 0.0, "usuario": 0.0}
    valores = ocupacion if callable(ocupacion) else (lambda k: ocupacion)
    llamadas = [0]

    def tiempos():
        k = llamadas[0]
        llamadas[0] += 1
        if k:
            total = procesadores * paso
            ocupado = total * valores(k)
            estado["inactivo"] += total - ocupado
            estado["nucleo"] += (total - ocupado) + ocupado / 2
            estado["usuario"] += ocupado / 2
        return estado["inactivo"], estado["nucleo"], estado["usuario"]
    return tiempos


def lecturas(registro=None, **cambios):
    """Lecturas de una máquina limpia: 2 % de ocupación, con corriente, 100 GB de disco, 12 GB de RAM y sin OneDrive."""
    registro = registro if registro is not None else []

    def anotar(nombre, valor):
        def funcion(*args):
            registro.append(nombre)
            return valor(*args) if callable(valor) else valor
        return funcion

    tiempos = reloj_cpu()
    base = {
        "energia": anotar("energia", {"ac": 1, "bateria_pct": 100, "ahorro": 0}),
        "tiempos": anotar("tiempos", lambda: tiempos()),
        "suspension": anotar("suspension", (1000, 10_000_000)),
        "disco_libre_gb": anotar("disco", lambda raiz: 100.0),
        "memoria_gb": anotar("memoria", {"total": 15.4, "libre": 12.0}),
        "onedrive": anotar("onedrive", False),
        "procesos": anotar("procesos", {1: ("python.exe", 1.0), 2: ("chrome.exe", 5.0)}),
        "plan_energia": anotar("plan_energia", "GUID: x (Alto rendimiento)"),
        "arranque_utc": anotar("arranque", "2026-11-24T08:00:00+00:00"),
        "windows": anotar("windows", "Windows-10-10.0.26200-SP0"),
        "dormir": anotar("dormir", lambda segundos: None),
        "ahora": lambda: "2026-11-24T10:00:00+00:00",
    }
    for clave, valor in cambios.items():
        base[clave] = valor if callable(valor) and clave in ("tiempos", "dormir", "ahora") else anotar(clave, valor)
    return SimpleNamespace(**base)


class Umbrales(unittest.TestCase):
    def test_valores_por_defecto_de_d3_en_un_solo_lugar(self):
        self.assertEqual((cv.UMBRAL_OCUPACION_PREVIA, cv.SEGUNDOS_VERIFICACION_PREVIA, cv.DISCO_MIN_GB, cv.RAM_MIN_GB,
                          cv.PERIODO_MUESTREO_S, cv.SUSPENSION_MIN_S, cv.FACTOR_SONDA_LENTA, cv.CPU_PARED_MIN,
                          cv.FRACCION_MARCADOS_MAX_G2), (0.06, 60, 15, 8, 10, 2, 1.25, 0.85, 0.10))
        # El margen de procesadores es el de la calibración: se importa de campana_v3, no se repite.
        self.assertIs(cv.MARGEN_OCUPACION_PROCESADORES, campana_v3.MARGEN_OCUPACION_PROCESADORES)
        umbrales = cv.umbrales_condiciones()
        self.assertTrue(umbrales["provisionales"])
        self.assertEqual(umbrales["umbral_ocupacion_previa"], 0.06)
        self.assertEqual(umbrales["margen_ocupacion_procesadores"], campana_v3.MARGEN_OCUPACION_PROCESADORES)


class VerificacionPrevia(unittest.TestCase):
    def test_maquina_limpia_pasa_y_guarda_la_instantanea(self):
        resultado = cv.verificacion_previa(3, "C:/raiz", lecturas=lecturas(), paso=1.0)
        self.assertTrue(resultado["ok"], resultado["motivos"])
        self.assertEqual(resultado["motivos"], [])
        m = resultado["medidas"]
        self.assertAlmostEqual(m["ocupacion_media"], 0.02)
        self.assertEqual(len(m["ocupacion_serie"]), 3)
        self.assertEqual((m["energia_inicio"]["ac"], m["energia_fin"]["ac"]), (1, 1))
        self.assertEqual((m["disco_libre_gb"], m["ram_libre_gb"], m["onedrive_activo"]), (100.0, 12.0, False))
        self.assertEqual(m["plan_energia"], "GUID: x (Alto rendimiento)")
        self.assertEqual(m["arranque_utc"], "2026-11-24T08:00:00+00:00")
        self.assertEqual(m["windows"], "Windows-10-10.0.26200-SP0")
        self.assertEqual(m["segundos"], 3)
        self.assertEqual(m["umbrales"], cv.umbrales_condiciones())
        json.dumps(resultado)                                    # se guarda tal cual en INICIO_G2.json

    def test_cada_condicion_que_falla_da_su_motivo(self):
        casos = {
            "ocupación media": dict(tiempos=reloj_cpu(0.10)),
            "sin corriente": dict(energia={"ac": 0, "bateria_pct": 80, "ahorro": 0}),
            "disco libre": dict(disco_libre_gb=lambda raiz: 14.9),
            "RAM libre": dict(memoria_gb={"total": 15.4, "libre": 7.5}),
            "OneDrive.exe": dict(onedrive=True),
        }
        for texto, cambio in casos.items():
            with self.subTest(texto=texto):
                resultado = cv.verificacion_previa(2, "C:/raiz", lecturas=lecturas(**cambio))
                self.assertFalse(resultado["ok"])
                self.assertEqual(len(resultado["motivos"]), 1, resultado["motivos"])
                self.assertIn(texto, resultado["motivos"][0])

    def test_en_el_umbral_exacto_pasa(self):
        resultado = cv.verificacion_previa(2, "C:/raiz", lecturas=lecturas(
            tiempos=reloj_cpu(cv.UMBRAL_OCUPACION_PREVIA), disco_libre_gb=lambda raiz: float(cv.DISCO_MIN_GB),
            memoria_gb={"total": 15.4, "libre": float(cv.RAM_MIN_GB)}))
        self.assertTrue(resultado["ok"], resultado["motivos"])

    def test_una_lectura_que_falta_o_lanza_falla_cerrada_y_no_lanza(self):
        def lanza(*args):
            raise OSError("sin acceso")

        for clave in ("energia", "tiempos", "disco_libre_gb", "memoria_gb", "onedrive"):
            with self.subTest(clave=clave):
                resultado = cv.verificacion_previa(2, "C:/raiz", lecturas=lecturas(**{clave: lanza}))
                self.assertFalse(resultado["ok"])
                self.assertTrue(any("sin lectura" in m or "no se pudo" in m for m in resultado["motivos"]),
                                resultado["motivos"])
        # Las opcionales (procesos, plan de energía, arranque, Windows) no bloquean: quedan en None.
        resultado = cv.verificacion_previa(2, "C:/raiz", lecturas=lecturas(
            procesos=lanza, plan_energia=lanza, arranque_utc=lanza, windows=lanza))
        self.assertTrue(resultado["ok"], resultado["motivos"])
        self.assertIsNone(resultado["medidas"]["plan_energia"])
        self.assertIsNone(resultado["medidas"]["procesos_cpu"])

    def test_las_lecturas_que_lanzan_procesos_van_fuera_de_la_ventana_medida(self):
        # tasklist, powercfg y la lista de procesos usan CPU: no pueden caer entre la primera y la última lectura de
        # tiempos_sistema, porque inflarían la ocupación que se mide.
        registro = []
        cv.verificacion_previa(3, "C:/raiz", lecturas=lecturas(registro))
        primera = registro.index("tiempos")
        ultima = len(registro) - 1 - registro[::-1].index("tiempos")
        for nombre in ("onedrive", "plan_energia", "disco", "memoria", "arranque", "windows"):
            self.assertLess(registro.index(nombre), primera, (nombre, registro))
        procesos = [i for i, n in enumerate(registro) if n == "procesos"]
        self.assertEqual(len(procesos), 2)
        self.assertLess(procesos[0], primera)
        self.assertGreater(procesos[1], ultima)
        self.assertEqual(registro.count("dormir"), 3)

    def test_procesos_con_mas_cpu_durante_la_ventana(self):
        vistas = iter([{1: ("python.exe", 1.0), 2: ("chrome.exe", 5.0), 3: ("x.exe", 2.0)},
                       {1: ("python.exe", 1.5), 2: ("chrome.exe", 9.0), 4: ("nuevo.exe", 0.3)}])
        resultado = cv.verificacion_previa(1, "C:/raiz", lecturas=lecturas(procesos=lambda: next(vistas)))
        procesos = resultado["medidas"]["procesos_cpu"]
        # Un proceso que nace durante la ventana cuenta toda su CPU; uno que termina no aparece.
        self.assertEqual([p["nombre"] for p in procesos], ["chrome.exe", "python.exe", "nuevo.exe"])
        self.assertAlmostEqual(procesos[0]["cpu_s"], 4.0)
        self.assertAlmostEqual(procesos[2]["cpu_s"], 0.3)


class Muestreo(unittest.TestCase):
    def test_cada_muestra_trae_corriente_ocupacion_y_suspension(self):
        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / "condiciones.jsonl"
            ticks = iter([(1_000, 10_000_000), (11_000, 110_000_000), (24_500, 210_000_000)])
            horas = iter(["2026-11-24T10:00:00+00:00", "2026-11-24T10:00:10+00:00", "2026-11-24T10:00:23+00:00"])
            m = cv.Muestreador(ruta, periodo=10, lecturas=lecturas(suspension=lambda: next(ticks),
                                                                   tiempos=reloj_cpu(0.25), ahora=lambda: next(horas)))
            m.base()
            primera = m.tomar()
            segunda = m.tomar()
            filas = cv.leer_muestras(ruta)
        self.assertEqual(len(filas), 2)
        # desde_utc: el principio del período de la muestra (la lectura anterior de este mismo muestreador), para no
        # atribuirla al período entre dos lanzamientos del orquestador.
        self.assertEqual(set(filas[0]), {"utc", "desde_utc", "ac", "bateria_pct", "ocupacion", "suspension_s"})
        self.assertEqual((primera["desde_utc"], primera["utc"]), ("2026-11-24T10:00:00+00:00", "2026-11-24T10:00:10+00:00"))
        self.assertEqual(segunda["desde_utc"], "2026-11-24T10:00:10+00:00")
        self.assertEqual((primera["ac"], primera["bateria_pct"]), (1, 100))
        self.assertAlmostEqual(primera["ocupacion"], 0.25)
        self.assertAlmostEqual(primera["suspension_s"], 0.0)
        # 13,5 s de reloj de pared y 10 s sin suspensión: 3,5 s suspendido.
        self.assertAlmostEqual(segunda["suspension_s"], 3.5)

    def test_nunca_lanza_ni_con_lecturas_rotas_ni_con_el_archivo_bloqueado(self):
        def lanza(*args):
            raise OSError("rota")

        with tempfile.TemporaryDirectory() as tmp:
            carpeta = Path(tmp) / "es_una_carpeta.jsonl"
            carpeta.mkdir()                                     # abrirla para escribir falla
            m = cv.Muestreador(carpeta, periodo=10, lecturas=lecturas(energia=lanza, tiempos=lanza, suspension=lanza))
            m.base()
            muestra = m.tomar()
            self.assertEqual((muestra["ac"], muestra["ocupacion"], muestra["suspension_s"]), (None, None, None))
            self.assertEqual(m.errores, 1)

    def test_el_hilo_escribe_cada_periodo_y_se_detiene(self):
        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / "condiciones.jsonl"
            m = cv.Muestreador(ruta, periodo=0.02, lecturas=lecturas())
            with m:
                self.assertTrue(m.hilo.daemon)
                limite = time.monotonic() + 5
                while time.monotonic() < limite and len(cv.leer_muestras(ruta)) < 3:
                    time.sleep(0.01)
            n = len(cv.leer_muestras(ruta))
            self.assertGreaterEqual(n, 3)
            self.assertFalse(m.hilo.is_alive())
            time.sleep(0.06)
            self.assertEqual(len(cv.leer_muestras(ruta)), n)     # detenido: no escribe más

    def test_leer_muestras_tolera_una_linea_cortada(self):
        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / "condiciones.jsonl"
            ruta.write_text('{"utc": "2026-11-24T10:00:00+00:00", "ac": 1}\n{"utc": "2026-11-2', encoding="utf-8")
            self.assertEqual(len(cv.leer_muestras(ruta)), 1)
            self.assertEqual(cv.leer_muestras(Path(tmp) / "no_existe.jsonl"), [])


def fila(metodo="km8-hgs+cal", **cambios):
    detalle = {}
    if "acs" in metodo:
        detalle = {"cpu_jvm_s": 19.5, "segundos_worker": 19.8}
    base = {"metodo": metodo, "segundos": 20.0, "cpu_python_s": 19.9 if "hgs" in metodo else 0.4, "ac_inicio": 1,
            "ac_fin": 1, "ocupacion_sistema": 0.30, "detalle": detalle}
    base.update(cambios)
    return base


def bloque(id_, filas=None, inicio="2026-11-25T01:00:00+00:00", fin="2026-11-25T01:06:00+00:00", sondas=(0.29, 0.30),
           publicado=True):
    return {"id": id_, "filas": filas if filas is not None else [fila(), fila("acs"), fila("clarke-wright-dirigido")],
            "inicio": inicio, "fin": fin, "sondas": sondas, "publicado": publicado}


def armar_campana(tmp, bloques, workers=5, iteraciones=None):
    raiz = Path(tmp) / "campana"
    plan = {"workers": workers, "banco": "olist",
            "bloques": [{"id": b["id"], "instancia": b["id"].split("__")[0], "brazos": [f["metodo"] for f in b["filas"]]}
                        for b in bloques]}
    raiz.mkdir(parents=True)
    (raiz / "PLAN_V3.json").write_text(json.dumps(plan), encoding="utf-8")
    for b in bloques:
        carpeta = raiz / "bloques" / b["id"] / ("final" if b["publicado"] else "intento-1")
        carpeta.mkdir(parents=True)
        if b["publicado"]:
            (carpeta / "READY.json").write_text("{}", encoding="utf-8")
        datos = {"inicio_utc": b["inicio"], "fin_utc": b["fin"], "bloque": {"id": b["id"], "instancia": b["id"].split("__")[0]},
                 "sonda_inicio": {"iteraciones": 400, "segundos": b["sondas"][0], "cpu_s": b["sondas"][0]},
                 "sonda_fin": {"iteraciones": 400, "segundos": b["sondas"][1], "cpu_s": b["sondas"][1]},
                 "iteraciones_por_segundo": (iteraciones or {}).get(b["id"], {})}
        (carpeta / "bloque.json").write_text(json.dumps(datos), encoding="utf-8")
        (carpeta / "soluciones.jsonl").write_text("".join(json.dumps(f) + "\n" for f in b["filas"]), encoding="utf-8")
    return raiz


def muestra(utc, ac=1, suspension=0.0):
    return {"utc": utc, "ac": ac, "bateria_pct": 100, "ocupacion": 0.3, "suspension_s": suspension}


class Marcas(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def marcas(self, bloques, muestras=(), workers=5):
        return cv.marcas_campana(armar_campana(self.tmp.name, bloques, workers), list(muestras), procesadores=12)

    def test_bloque_limpio_no_se_marca_y_los_no_publicados_no_cuentan(self):
        marcas = self.marcas([bloque("a__s1"), bloque("b__s1", publicado=False)])
        # La fila de Clarke-Wright dirigido del bloque no mide la ocupación (corrección del 01/12/2026).
        self.assertEqual(marcas, {"a__s1": {"repetir": [], "marcar": [], "ocupacion_no_medible": 1}})

    def test_bateria_en_una_fila_o_en_una_muestra_del_intervalo_repite(self):
        marcas = self.marcas([bloque("a__s1", [fila(ac_fin=0)]), bloque("b__s1"), bloque("c__s1"), bloque("d__s1")],
                             [muestra("2026-11-25T01:03:00+00:00", ac=0, suspension=0.0)])
        self.assertTrue(marcas["a__s1"]["repetir"])
        self.assertIn("ac_fin", marcas["a__s1"]["repetir"][0])
        for otro in ("b__s1", "c__s1", "d__s1"):                  # misma ventana: la muestra los alcanza a todos
            self.assertTrue(any("corriente" in m for m in marcas[otro]["repetir"]), marcas[otro])
            self.assertEqual(marcas[otro]["marcar"], [])
        # Un estado de corriente desconocido (255) que Windows informa tampoco es corriente: también repite.
        desconocido = self.marcas_otra([bloque("a__s1", [fila(ac_inicio=255)])])
        self.assertEqual(len(desconocido["a__s1"]["repetir"]), 1)

    def test_muestra_fuera_del_intervalo_no_cuenta(self):
        marcas = self.marcas([bloque("a__s1", inicio="2026-11-25T02:00:00+00:00", fin="2026-11-25T02:05:00+00:00")],
                             [muestra("2026-11-25T01:59:00+00:00", ac=0), muestra("2026-11-25T02:05:30+00:00", ac=0)])
        self.assertEqual((marcas["a__s1"]["repetir"], marcas["a__s1"]["marcar"]), ([], []))

    def test_una_suspension_que_toca_el_intervalo_repite(self):
        # La muestra informa la suspensión del período que termina en ella: la de 02:05:05 cubre (02:04:55, 02:05:05],
        # que toca un bloque terminado a las 02:05:00.
        b = bloque("a__s1", inicio="2026-11-25T02:00:00+00:00", fin="2026-11-25T02:05:00+00:00")
        marcas = self.marcas([b], [muestra("2026-11-25T02:04:55+00:00"),
                                   muestra("2026-11-25T02:05:05+00:00", suspension=cv.SUSPENSION_MIN_S + 0.5)])
        self.assertTrue(any("suspensión" in m for m in marcas["a__s1"]["repetir"]), marcas)
        # Igual al umbral no es "más que" el umbral.
        corta = cv.marcas_campana(self._otra([b]), [muestra("2026-11-25T02:02:55+00:00"),
                                                    muestra("2026-11-25T02:03:05+00:00", suspension=cv.SUSPENSION_MIN_S)],
                                  procesadores=12)
        self.assertEqual(corta["a__s1"]["repetir"], [])
        # Su período (02:06:00, 02:06:10] no toca el bloque.
        lejos = cv.marcas_campana(self._otra([b]), [muestra("2026-11-25T02:06:00+00:00"),
                                                    muestra("2026-11-25T02:06:10+00:00", suspension=30.0)],
                                  procesadores=12)
        self.assertEqual(lejos["a__s1"]["repetir"], [])
        # La primera muestra del archivo no tiene período anterior: cuenta solo su instante.
        primera = cv.marcas_campana(self._otra([b]), [muestra("2026-11-25T02:05:30+00:00", suspension=30.0)],
                                    procesadores=12)
        self.assertEqual(primera["a__s1"]["repetir"], [])
        # Con desde_utc, el período es el que midió el muestreador, aunque la línea anterior del archivo sea de otro
        # lanzamiento: la primera muestra del lanzamiento de las 03:00 no alcanza al bloque de las 02:00.
        relanzado = {**muestra("2026-11-25T03:00:10+00:00", suspension=30.0), "desde_utc": "2026-11-25T03:00:00+00:00"}
        otra = cv.marcas_campana(self._otra([b]), [muestra("2026-11-25T02:04:00+00:00"), relanzado], procesadores=12)
        self.assertEqual(otra["a__s1"]["repetir"], [])
        dentro = {**muestra("2026-11-25T02:05:10+00:00", suspension=30.0), "desde_utc": "2026-11-25T02:04:58+00:00"}
        self.assertEqual(len(cv.marcas_campana(self._otra([b]), [dentro], procesadores=12)["a__s1"]["repetir"]), 1)

    def _otra(self, bloques):
        tmp = tempfile.mkdtemp(dir=self.tmp.name)
        return armar_campana(tmp, bloques)

    def test_carga_ajena_cpu_baja_y_sonda_lenta_solo_marcan(self):
        umbral = (5 + cv.MARGEN_OCUPACION_PROCESADORES) / 12
        bloques = [bloque("ocupado__s1", [fila(ocupacion_sistema=umbral + 0.01)]),
                   bloque("justo__s1", [fila(ocupacion_sistema=umbral)]),
                   bloque("hgs_lento__s1", [fila(cpu_python_s=16.9)]),
                   bloque("acs_lento__s1", [fila("km1-acs", detalle={"cpu_jvm_s": 15.0, "segundos_worker": 19.8})]),
                   bloque("cw__s1", [fila("clarke-wright-dirigido", cpu_python_s=0.0)]),
                   bloque("sonda__s1", sondas=(0.29, 0.40)), bloque("x__s1"), bloque("y__s1")]
        marcas = self.marcas(bloques)
        for id_ in ("ocupado__s1", "hgs_lento__s1", "acs_lento__s1", "sonda__s1"):
            self.assertEqual(marcas[id_]["repetir"], [], id_)
            self.assertEqual(len(marcas[id_]["marcar"]), 1, (id_, marcas[id_]))
        for id_ in ("justo__s1", "cw__s1", "x__s1", "y__s1"):
            self.assertEqual((marcas[id_]["repetir"], marcas[id_]["marcar"]), ([], []), id_)
        self.assertIn("ocupación", marcas["ocupado__s1"]["marcar"][0])
        self.assertIn("sonda", marcas["sonda__s1"]["marcar"][0])

    def test_acs_usa_los_segundos_del_trabajador_si_estan(self):
        # cpu_jvm_s mide el mismo intervalo que segundos_worker; la fila mide además la semilla y la transferencia.
        marcas = self.marcas([bloque("a__s1", [fila("acs", segundos=24.0,
                                                    detalle={"cpu_jvm_s": 19.0, "segundos_worker": 19.5})])])
        self.assertEqual(marcas["a__s1"]["marcar"], [])
        sin_worker = self.marcas_otra([bloque("a__s1", [fila("acs", segundos=24.0, detalle={"cpu_jvm_s": 19.0})])])
        self.assertEqual(len(sin_worker["a__s1"]["marcar"]), 1)

    def marcas_otra(self, bloques):
        return cv.marcas_campana(self._otra(bloques), [], procesadores=12)

    def test_lecturas_ausentes_marcan_sin_repetir(self):
        marcas = self.marcas([bloque("a__s1", [fila(ac_inicio=None, ocupacion_sistema=None)])])
        self.assertEqual(marcas["a__s1"]["repetir"], [])
        self.assertEqual(len(marcas["a__s1"]["marcar"]), 2, marcas)

    def test_el_umbral_de_ocupacion_usa_los_workers_del_plan(self):
        b = [bloque("a__s1", [fila(ocupacion_sistema=0.30)])]
        self.assertEqual(cv.marcas_campana(self._otra(b), [], procesadores=12)["a__s1"]["marcar"], [])   # 5 workers
        uno = armar_campana(tempfile.mkdtemp(dir=self.tmp.name), b, workers=1)
        self.assertEqual(len(cv.marcas_campana(uno, [], procesadores=12)["a__s1"]["marcar"]), 1)          # (1+1,5)/12

    def test_la_ocupacion_no_se_mide_en_filas_deterministas_ni_cortas(self):
        # Corrección del 01/12/2026: GetSystemTimes avanza cada 15,6 ms, así que en una fila de Clarke-Wright (5 a 300 ms)
        # la lectura sale None o es ruido entre 0 y 1. Esas filas no marcan por ocupación ni por su falta: se cuentan
        # aparte. La corriente sí se exige en todas.
        cw = [fila("clarke-wright-dirigido", segundos=0.012, cpu_python_s=0.01, ocupacion_sistema=None),
              fila("clarke-wright", segundos=0.30, cpu_python_s=0.29, ocupacion_sistema=1.0)]
        corta = fila("km8-hgs+cal", segundos=cv.SEGUNDOS_MIN_OCUPACION - 0.1, cpu_python_s=1.8, ocupacion_sistema=1.0)
        marcas = self.marcas([bloque("cw__s1", [fila(), *cw]), bloque("corta__s1", [corta])])
        self.assertEqual(marcas["cw__s1"], {"repetir": [], "marcar": [], "ocupacion_no_medible": 2})
        self.assertEqual(marcas["corta__s1"], {"repetir": [], "marcar": [], "ocupacion_no_medible": 1})
        # Una fila de 20 s sin lectura, o con la ocupación alta, sigue marcando; y una determinista sin corriente leída
        # también marca.
        otras = self.marcas_otra([bloque("larga__s1", [fila(ocupacion_sistema=None)]),
                                  bloque("alta__s1", [fila(ocupacion_sistema=0.95)]),
                                  bloque("cw_ac__s1", [fila("clarke-wright-dirigido", segundos=0.01, ac_fin=None,
                                                            ocupacion_sistema=None)])])
        self.assertIn("sin lectura de la ocupación", otras["larga__s1"]["marcar"][0])
        self.assertIn("ocupación del sistema", otras["alta__s1"]["marcar"][0])
        self.assertEqual(otras["cw_ac__s1"]["marcar"], ["sin lectura de la corriente en alguna corrida"])
        self.assertEqual(otras["larga__s1"]["ocupacion_no_medible"], 0)
        # El resumen las cuenta aparte y no cambian la fracción de marcados.
        resumen = cv.resumen_marcas(marcas)
        self.assertEqual((resumen["marcados"], resumen["filas_ocupacion_no_medible"]), ([], 3))
        self.assertEqual(cv.umbrales_condiciones()["segundos_min_ocupacion"], cv.SEGUNDOS_MIN_OCUPACION)

    def test_el_resumen_cuenta_los_bloques_por_motivo(self):
        marcas = self.marcas([bloque("ocupado__s1", [fila(ocupacion_sistema=0.95), fila(cpu_python_s=10.0)]),
                              bloque("lento__s1", [fila(cpu_python_s=10.0)]),
                              bloque("sin__s1", [fila(ac_inicio=None)]),
                              bloque("bateria__s1", [fila(ac_fin=0)]),
                              bloque("sonda__s1", sondas=(0.29, 0.60)), bloque("x__s1"), bloque("y__s1")])
        por_motivo = cv.resumen_marcas(marcas)["por_motivo"]
        self.assertEqual(por_motivo["marcar"], {"ocupación del sistema": 1, "CPU sobre pared": 2,
                                                "sin lectura de la corriente": 1, "sonda lenta": 1})
        self.assertEqual(por_motivo["repetir"], {"batería en una fila": 1})
        self.assertEqual(cv.categoria_motivo("muestra de x: corriente ac = 0"), "batería en una muestra")
        self.assertEqual(cv.categoria_motivo("suspensión de 30.0 s (muestra de x)"), "suspensión")
        self.assertEqual(cv.categoria_motivo("sin lectura de la ocupación del sistema en alguna corrida"),
                         "sin lectura de la ocupación")
        self.assertEqual(cv.categoria_motivo("bloque.json sin inicio_utc o fin_utc: ..."), "bloque sin intervalo")
        self.assertEqual(cv.categoria_motivo("algo nuevo"), "otro")


class Contaminacion(unittest.TestCase):
    def test_repetir_o_mas_del_10_por_ciento_marcados_contamina(self):
        limpio = {"repetir": [], "marcar": []}
        marcado = {"repetir": [], "marcar": ["sonda lenta"]}
        diez = {f"b{i}": dict(limpio) for i in range(9)}
        diez["m"] = marcado                                         # 1 de 10: 10 %, no más de 10 %
        self.assertFalse(cv.campana_contaminada(diez))
        diez["m2"] = marcado                                        # 2 de 11: más de 10 %
        self.assertTrue(cv.campana_contaminada(diez))
        uno = {f"b{i}": dict(limpio) for i in range(20)}
        uno["r"] = {"repetir": ["batería"], "marcar": []}
        self.assertTrue(cv.campana_contaminada(uno))
        self.assertFalse(cv.campana_contaminada({}))
        resumen = cv.resumen_marcas(diez)
        self.assertEqual((resumen["bloques"], resumen["marcados"], resumen["repetir"]), (11, ["m", "m2"], []))
        self.assertAlmostEqual(resumen["fraccion_marcados"], 2 / 11)
        self.assertTrue(resumen["contaminada"])
        self.assertEqual(resumen["umbral_fraccion_marcados"], cv.FRACCION_MARCADOS_MAX_G2)

    def test_motivo_de_invalidacion_en_una_linea_sin_comillas(self):
        texto = cv.motivo_invalidacion(['acs: ac_fin = 0', 'muestra de "x": corriente\nac = 0'], ronda=1)
        self.assertNotIn('"', texto)
        self.assertNotIn("\n", texto)
        self.assertIn("ronda 1", texto)
        self.assertIn("ac_fin = 0", texto)


class Estabilidad(unittest.TestCase):
    def test_razon_de_ips_frente_a_p1_y_deriva_de_la_sonda_por_hora(self):
        with tempfile.TemporaryDirectory() as tmp:
            bloques = [bloque("X-n120-k6__s201", inicio="2026-11-25T01:00:00+00:00", sondas=(0.30, 0.30)),
                       bloque("X-n120-k6__s202", inicio="2026-11-25T01:40:00+00:00", sondas=(0.30, 0.31)),
                       bloque("X-n125-k30__s201", inicio="2026-11-25T02:10:00+00:00", sondas=(0.33, 0.33))]
            ips = {"X-n120-k6__s201": {"hgs": 950.0}, "X-n120-k6__s202": {"hgs": 900.0},
                   "X-n125-k30__s201": {"hgs": 400.0}}
            raiz = armar_campana(tmp, bloques, iteraciones=ips)
            calibracion = {"instancias": ["X-n120-k6", "X-n181-k23"], "ips_base_P1": [1000.0, 500.0]}
            resultado = cv.estabilidad(raiz, calibracion, brazo="hgs")
        self.assertEqual(resultado["bloques"], 3)
        self.assertEqual(resultado["bloques_con_base"], 2)                   # X-n125-k30 no se calibró
        self.assertAlmostEqual(resultado["mediana_razon_ips"], 0.925)
        horas = {h["hora"]: h for h in resultado["por_hora"]}
        self.assertEqual(sorted(horas), [0, 1])
        self.assertAlmostEqual(horas[0]["mediana_razon_ips"], 0.925)
        self.assertIsNone(horas[1]["mediana_razon_ips"])
        self.assertAlmostEqual(horas[0]["mediana_sonda_s"], 0.30)
        self.assertAlmostEqual(horas[1]["mediana_sonda_s"], 0.33)
        self.assertAlmostEqual(resultado["sonda"]["deriva"], 0.33 / 0.30)
        json.dumps(resultado)

    def test_olist_compara_con_la_base_del_mismo_tamano(self):
        with tempfile.TemporaryDirectory() as tmp:
            bloques = [bloque("olist-sp-500-test-000__s100000"), bloque("olist-sp-100-test-000__s100000")]
            ips = {"olist-sp-500-test-000__s100000": {"hgs": 45.0}, "olist-sp-100-test-000__s100000": {"hgs": 300.0}}
            raiz = armar_campana(tmp, bloques, iteraciones=ips)
            calibracion = {"instancias": [f"olist-sp-500-validation-00{i}" for i in range(3)],
                           "ips_base_P1": [40.0, 50.0, 60.0]}
            resultado = cv.estabilidad(raiz, calibracion)
        self.assertEqual(resultado["bloques_con_base"], 1)
        self.assertAlmostEqual(resultado["mediana_razon_ips"], 45.0 / 50.0)

    def test_sin_calibracion_ni_bloques_no_falla(self):
        with tempfile.TemporaryDirectory() as tmp:
            raiz = armar_campana(tmp, [bloque("a__s1", publicado=False)])
            resultado = cv.estabilidad(raiz, None)
        self.assertEqual((resultado["bloques"], resultado["mediana_razon_ips"]), (0, None))


@unittest.skipUnless(os.name == "nt", "lecturas de Windows")
class LecturasReales(unittest.TestCase):
    def test_las_lecturas_reales_no_lanzan(self):
        lect = cv.lecturas_reales()
        self.assertIsInstance(lect.memoria_gb()["libre"], float)
        self.assertGreater(lect.disco_libre_gb(Path(__file__).parent), 0)
        self.assertIn(lect.onedrive(), (True, False, None))
        procesos = lect.procesos()
        self.assertTrue(procesos is None or len(procesos) > 1)
        self.assertIsNotNone(lect.tiempos())


if __name__ == "__main__":
    unittest.main()

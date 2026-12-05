"""Pruebas de analizar_piloto_g2 con datos sintéticos de resultado conocido."""
import copy
import json
import tempfile
import unittest
from pathlib import Path

import analizar_piloto_g2 as g2
from analizar_v3 import parsear_brazo
from test_v3_nucleo import registro_32b_sin_eventos

# Registros de 32 bits sin eventos ni activaciones (función común de la sección 7 de la especificación de la revisión
# 3.5), calculados una sola vez.
REGISTRO_HGS = registro_32b_sin_eventos()
REGISTRO_ACS = registro_32b_sin_eventos(acs=True)


def fila(nombre, metodo, eventos, replica=1, detalle=None, iteraciones=None, segundos=20.0):
    """eventos: [(segundos, costo)]; el último es la solución final (costo_eval = costo).

    Como las filas reales, las HGS traen el registro de 32 bits sin eventos, ``desborde_detectado`` falso y
    ``segundos_desborde`` nulo, y las de ACS sembrado, su registro (revisión 3.5); ``detalle`` los sustituye."""
    mf = [{"segundos": t, "costo": c} for t, c in eventos]
    d = {"mejor_factible": mf}
    p = parsear_brazo(metodo)
    if p["meta"] == "hgs":
        d.update(aritmetica_32b=copy.deepcopy(REGISTRO_HGS), desborde_detectado=False, segundos_desborde=None)
    elif p["meta"] == "acs" and p["dosis"]:
        d["aritmetica_32b"] = copy.deepcopy(REGISTRO_ACS)
    d.update(detalle or {})
    ultimo = eventos[-1][1] if eventos else None
    return {"instancia": nombre, "metodo": metodo, "semilla": replica, "semilla_replica": replica,
            "factible": bool(eventos), "costo": ultimo, "costo_eval": float(ultimo) if eventos else None,
            "iteraciones": iteraciones, "segundos": segundos, "detalle": d}


def nombre(est, i, particion="validation"):
    return f"olist-{est}-{particion}-{i:03d}"


def con_evento_srex(f, t_cert):
    """La fila con un evento de SREX de 32 bits de instante certificado t_cert (registro coherente: n, primera y
    t_cert). Su lectura en t está certificada solo si t <= t_cert (sección 11.2.9)."""
    a = f["detalle"]["aritmetica_32b"]
    a["srex"] = {"n": 1, "primera": {"iteracion": 7, "segundos": t_cert + 0.05, "t_cert": t_cert,
                                     "penalizacion": 900, "distancia": 10, "exceso": 3, "q": 1.01}}
    a["t_cert"] = t_cert
    return f


def con_evento_poblacion(f, t_cert):
    """La fila con un evento de población (``desborde_detectado``) de instante certificado t_cert."""
    a = f["detalle"]["aritmetica_32b"]
    a["poblacion"]["evento"] = {"iteracion": 50, "segundos": t_cert + 1.0, "t_cert": t_cert, "origen": "nativa",
                                "penalizacion": 900, "distancia": 10, "exceso": 3, "q": 1.2}
    a["t_cert"] = t_cert
    f["detalle"].update(desborde_detectado=True, iteracion_desborde=50, segundos_desborde=t_cert + 1.0)
    return f


def bloque_de(f):
    """Identificador del bloque de una fila, como en campana_v3: `instancia__s<réplica>`."""
    return f"{f['instancia']}__s{f['semilla_replica']}"


class Penalizacion(unittest.TestCase):
    def datos(self, fact_fija, fact_cal, costos_fija=None, costos_cal=None, n=20):
        filas = []
        for i in range(n):
            a_fija = [(2.0, 120.0), (15.0, (costos_fija or {}).get(i, 100.0))] if i < fact_fija else [(7.0, (costos_fija or {}).get(i, 100.0))]
            a_cal = [(2.0, 120.0), (15.0, (costos_cal or {}).get(i, 100.0))] if i < fact_cal else [(7.0, (costos_cal or {}).get(i, 100.0))]
            filas.append(fila(nombre("sp-500", i), "hgs", a_fija))
            filas.append(fila(nombre("sp-500", i), "hgs+cal", a_cal))
        return filas

    def test_mayor_factibilidad_a_6s_gana_si_la_diferencia_pasa_de_5_puntos(self):
        r = g2.decidir_penalizacion(self.datos(10, 16))
        self.assertEqual((r["brazo_elegido"], r["nivel_elegido"]), ("hgs+cal", "calibrada"))
        self.assertIn("factibilidad", r["regla_aplicada"])
        self.assertAlmostEqual(r["tasa_factible_6s"]["hgs"], 0.5)
        r = g2.decidir_penalizacion(self.datos(18, 12))
        self.assertEqual(r["brazo_elegido"], "hgs")

    def test_cinco_puntos_exactos_es_empate_y_decide_el_costo(self):
        # 16/20 frente a 17/20: 5 puntos de diferencia. La calibrada tiene mejor factibilidad pero peor costo.
        costos_cal = {i: 110.0 for i in range(20)}
        r = g2.decidir_penalizacion(self.datos(16, 17, costos_cal=costos_cal))
        self.assertEqual(r["diferencia_puntos"], 5.0)
        self.assertIn("costo", r["regla_aplicada"])
        self.assertEqual(r["brazo_elegido"], "hgs")
        r = g2.decidir_penalizacion(self.datos(16, 17, costos_fija={i: 110.0 for i in range(20)}))
        self.assertEqual(r["brazo_elegido"], "hgs+cal")

    def test_el_costo_se_compara_solo_en_el_subconjunto_comun_factible(self):
        # En la instancia 19 la calibrada no llega a factible a 20 s con la traza vacía; no debe contar como costo 0.
        filas = self.datos(16, 16, costos_fija={i: 100.0 for i in range(20)}, costos_cal={i: 99.0 for i in range(20)})
        filas = [f for f in filas if not (f["instancia"].endswith("019") and f["metodo"] == "hgs+cal")]
        filas.append(fila(nombre("sp-500", 19), "hgs+cal", []))
        r = g2.decidir_penalizacion(filas)
        self.assertEqual(r["n_comun_factible_20s"], 19)
        self.assertEqual(r["brazo_elegido"], "hgs+cal")
        self.assertAlmostEqual(r["costo_medio_20s"]["hgs+cal"], 99.0)

    def test_empate_exacto_de_costo_conserva_el_nivel_20(self):
        r = g2.decidir_penalizacion(self.datos(16, 16))
        self.assertEqual(r["brazo_elegido"], "hgs")
        self.assertIn("empate", r["regla_aplicada"])

    def test_solo_cuenta_sp500_de_validacion(self):
        filas = self.datos(10, 16)
        filas += [fila(nombre("sp-100", 0, "test"), "hgs", [(1.0, 1.0)])]
        self.assertEqual(g2.decidir_penalizacion(filas)["n_pares"], 20)
        self.assertEqual(g2.decidir_penalizacion([])["estado"], "sin_datos")

    def test_con_16_instancias_la_tolerancia_de_5_puntos_es_empate_exacto(self):
        # I10, punto 6: con n = 16 una instancia vale 6,25 puntos, así que "5 puntos o menos" solo deja el empate
        # exacto; con n = 20 una instancia vale 5 puntos y todavía es empate.
        r = g2.decidir_penalizacion(self.datos(8, 8, n=16))
        self.assertEqual((r["n_pares"], r["resolucion_puntos"], r["empate_solo_exacto"]), (16, 6.25, True))
        r = g2.decidir_penalizacion(self.datos(16, 17))
        self.assertEqual((r["resolucion_puntos"], r["empate_solo_exacto"]), (5.0, False))

    def test_cambio_por_factibilidad_a_20s(self):
        # I10, punto 1: el calibrado gana a 6 s (14 de 16 frente a 0 de 16), pero a 20 s se queda en 14 de 16 (0,875,
        # menos de 0,90) y el nivel 20 llega a 16 de 16: gana el nivel 20, con la regla 'cambio por factibilidad a 20 s'.
        filas = []
        for i in range(16):
            filas.append(fila(nombre("sp-500", i), "hgs", [(7.0, 100.0)]))
            filas.append(fila(nombre("sp-500", i), "hgs+cal", [(2.0, 100.0)] if i < 14 else []))
        r = g2.decidir_penalizacion(filas)
        self.assertEqual((r["brazo_elegido"], r["nivel_elegido"]), ("hgs", "20"))
        self.assertEqual(r["regla_aplicada"], "cambio por factibilidad a 20 s")
        self.assertEqual((r["brazo_regla_6s"], r["regla_6s"]), ("hgs+cal", "factibilidad_a_6s"))
        self.assertEqual(r["tasa_factible_20s"], {"hgs": 1.0, "hgs+cal": 0.875})
        self.assertEqual(r["factibles_20s"], {"hgs": {"n": 16, "factibles": 16}, "hgs+cal": {"n": 16, "factibles": 14}})
        self.assertEqual(r["umbral_factible_20s"], 0.90)
        self.assertFalse(r["ninguno_factible_20s"])
        json.dumps(r)

    def test_si_ninguno_llega_al_90_a_20s_se_marca_y_conserva_la_regla_de_6s(self):
        # I10, punto 1: si ninguno de los dos niveles llega a 0,90 a 20 s, la decisión no cambia y queda marcada para
        # que el orquestador aborte en el paso 2 con hgs_def_infactible_a_20s.
        filas = []
        for i in range(16):
            filas.append(fila(nombre("sp-500", i), "hgs", [(7.0, 100.0)] if i < 14 else []))
            filas.append(fila(nombre("sp-500", i), "hgs+cal", [(2.0, 100.0)] if i < 14 else []))
        r = g2.decidir_penalizacion(filas)
        self.assertTrue(r["ninguno_factible_20s"])
        self.assertEqual((r["brazo_elegido"], r["regla_aplicada"]), ("hgs+cal", "factibilidad_a_6s"))
        self.assertEqual(r["tasa_factible_20s"], {"hgs": 0.875, "hgs+cal": 0.875})

    def test_el_90_exacto_alcanza_y_la_factibilidad_a_20s_es_de_falla_cerrada(self):
        # 18 de 20 (0,90) alcanza: el aborto exige menos de 0,90. Como en el aborto del paso 6, una corrida cuenta como
        # factible a 20 s solo con una solución de la traza a más tardar en min(20, t_cert): con t_cert = 10 s, las
        # factibles a los 15 s no cuentan.
        def filas(con_evento):
            salida = []
            for i in range(20):
                salida.append(fila(nombre("sp-500", i), "hgs", [(7.0, 100.0)]))
                cal = fila(nombre("sp-500", i), "hgs+cal", [(2.0, 100.0)] if i < 17 else [(15.0, 100.0)] if i > 17
                           else [])
                salida.append(con_evento_srex(cal, 10.0) if i in con_evento else cal)
            return salida

        r = g2.decidir_penalizacion(filas(()))
        self.assertEqual((r["tasa_factible_20s"]["hgs+cal"], r["brazo_elegido"]), (0.95, "hgs+cal"))
        r = g2.decidir_penalizacion(filas((18,)))
        self.assertEqual((r["tasa_factible_20s"]["hgs+cal"], r["brazo_elegido"]), (0.90, "hgs+cal"))
        self.assertEqual(r["regla_aplicada"], "factibilidad_a_6s")
        r = g2.decidir_penalizacion(filas((18, 19)))
        self.assertEqual((r["tasa_factible_20s"]["hgs+cal"], r["brazo_elegido"]), (0.85, "hgs"))
        self.assertEqual(r["regla_aplicada"], "cambio por factibilidad a 20 s")


class FactorDbscan(unittest.TestCase):
    def campana(self, factor, costos, infactibles=(), marcas=None):
        filas = []
        for i, c in enumerate(costos):
            ev = [] if i in infactibles else [(1.0, c), (7.0, 1.0)]
            filas.append(fila(nombre("sp-100", i), "db8-hgs+cal", ev, segundos=6.0))
        return {"raiz": f"f{factor}", "plan": {"banco": "olist", "eps_factor": factor}, "filas": filas,
                "calibracion": None, "marcas": marcas}

    def test_ips_de_hgs_db8_y_bloques_marcados_por_factor(self):
        # R8: por factor, la mediana de iteraciones por segundo de HGS-DB8 (como en bloque.json, iteraciones /
        # segundos, y solo la del GA, iteraciones / (segundos - inicio_hgs_s)) y los bloques marcados por condiciones.
        marcas = {"bloques": {f"{nombre('sp-100', 0)}__s1": {"repetir": [], "marcar": ["sonda lenta"]},
                              f"{nombre('sp-100', 1)}__s1": {"repetir": [], "marcar": []},
                              f"{nombre('sp-100', 2)}__s1": {"repetir": [], "marcar": []}}}
        a = self.campana(0.5, [100.0] * 3, marcas=marcas)
        for k, f in enumerate(a["filas"]):
            f.update(iteraciones=600 * (k + 1), segundos=6.0)
            f["detalle"]["inicio_hgs_s"] = 1.0
        r = g2.decidir_factor_dbscan([a, self.campana(1.0, [101.0] * 3)])
        tabla = {t["factor"]: t for t in r["tabla"]}
        self.assertEqual((tabla[0.5]["mediana_ips"], tabla[0.5]["mediana_ips_ga"]), (200.0, 240.0))
        self.assertEqual((tabla[0.5]["bloques"], tabla[0.5]["bloques_marcados"]), (3, 1))
        self.assertEqual(tabla[0.5]["marcados"], [f"{nombre('sp-100', 0)}__s1"])
        self.assertIsNone(tabla[1.0]["mediana_ips"])                   # filas sin iteraciones registradas
        self.assertEqual((tabla[1.0]["bloques"], tabla[1.0]["bloques_marcados"], tabla[1.0]["marcados"]),
                         (None, None, None))                           # sin marcas_condiciones.json
        json.dumps(r)

    def test_un_extremo_de_la_rejilla_se_acepta_y_la_regla_escribe_el_desempate(self):
        # I10, punto 5: a igual distancia de 1 gana el menor, y un extremo de la rejilla (0,5 o 2) se acepta sin
        # ampliarla; las dos cosas quedan escritas en la regla.
        campanas = [self.campana(f, [100.0 + (0 if f == 2.0 else 3)] * 10) for f in g2.FACTORES_DBSCAN]
        r = g2.decidir_factor_dbscan(campanas)
        self.assertEqual(r["factor_elegido"], 2.0)
        self.assertTrue(r["extremo_de_la_rejilla"])
        self.assertIn("a igual distancia de 1, el menor", r["regla"])
        self.assertIn("un extremo de la rejilla se acepta sin ampliarla", r["regla"])
        campanas = [self.campana(f, [100.0 + (0 if f == 1.5 else 3)] * 10) for f in g2.FACTORES_DBSCAN]
        self.assertFalse(g2.decidir_factor_dbscan(campanas)["extremo_de_la_rejilla"])

    def test_gana_el_menor_exceso_relativo_medio(self):
        base = [100.0] * 10
        campanas = [self.campana(0.5, [103.0] * 10), self.campana(0.75, [101.0] * 10), self.campana(1.0, [102.0] * 10),
                    self.campana(1.5, [100.0] * 10), self.campana(2.0, [104.0] * 10)]
        r = g2.decidir_factor_dbscan(campanas)
        self.assertEqual(r["factor_elegido"], 1.5)
        self.assertAlmostEqual({t["factor"]: t["exceso_medio_pp"] for t in r["tabla"]}[0.5], 3.0)

    def test_empate_menor_que_005_pp_elige_el_mas_cercano_a_1(self):
        # 2,0 es el mejor por 0,04 pp frente a 1,0: empate, gana 1,0.
        campanas = [self.campana(0.5, [110.0] * 10), self.campana(0.75, [110.0] * 10),
                    self.campana(1.0, [100.04] * 10), self.campana(1.5, [110.0] * 10), self.campana(2.0, [100.0] * 10)]
        self.assertEqual(g2.decidir_factor_dbscan(campanas)["factor_elegido"], 1.0)
        # con 0,06 pp ya no es empate
        campanas[2] = self.campana(1.0, [100.06] * 10)
        self.assertEqual(g2.decidir_factor_dbscan(campanas)["factor_elegido"], 2.0)

    def test_a_igual_distancia_de_1_gana_el_menor(self):
        self.assertEqual(g2.elegir_factor({0.5: 1.0, 1.5: 1.0, 2.0: 5.0}), 0.5)

    def test_corrida_infactible_a_6s_cuenta_100_pp(self):
        campanas = [self.campana(0.5, [100.0] * 10, infactibles=(0,)), self.campana(1.0, [100.0] * 10)]
        r = g2.decidir_factor_dbscan(campanas)
        tabla = {t["factor"]: t for t in r["tabla"]}
        self.assertEqual(tabla[0.5]["infactibles_a_6s"], 1)
        self.assertAlmostEqual(tabla[0.5]["exceso_medio_pp"], 10.0)
        self.assertEqual(r["factor_elegido"], 1.0)

    def test_no_usa_otro_estrato_ni_otro_brazo(self):
        c = self.campana(1.0, [100.0] * 4)
        c["filas"].append(fila(nombre("sp-500", 0), "db8-hgs+cal", [(1.0, 1.0)]))
        c["filas"].append(fila(nombre("sp-100", 0), "km8-hgs+cal", [(1.0, 1.0)]))
        self.assertEqual(g2.decidir_factor_dbscan([c])["n_instancias"], 4)


class Fidelidad(unittest.TestCase):
    def fila_sembrada(self, i, brazo, inyectada, hay, seg=0.2, rondas=(1,)):
        d = {"semilla_inyectada": inyectada, "hay_semilla_factible": hay, "segundos_semillas": seg,
             "semillas": [{"factible": hay, "camino": "cercano", "rondas_reparacion": r} for r in rondas]}
        return fila(nombre("sp-500", i), brazo, [(1.0, 1.0)], detalle=d)

    def test_tasas_umbral_de_entrega_y_rondas(self):
        filas = [self.fila_sembrada(i, "km8-hgs+cal", True, i < 8, seg=0.2, rondas=(1, 3)) for i in range(10)]
        filas += [self.fila_sembrada(i, "km1-acs", i < 9, i < 9, seg=1.5) for i in range(10)]
        res = {(f["estrato"], f["brazo"]): f for f in g2.fidelidad(filas)}
        hgs = res[("sp-500", "km8-hgs+cal")]
        self.assertAlmostEqual(hgs["tasa_semilla_factible"], 0.8)
        self.assertTrue(hgs["entrega_parcial"])
        self.assertAlmostEqual(hgs["tasa_inyeccion"], 1.0)
        self.assertFalse(hgs["inyeccion_incompleta_hgs"])
        self.assertEqual(hgs["rondas_reparacion"], {"1": 10, "3": 10})
        self.assertFalse(hgs["mediana_supera_1s"])
        acs = res[("sp-500", "km1-acs")]
        self.assertAlmostEqual(acs["tasa_inyeccion"], 0.9)
        self.assertFalse(acs["entrega_parcial"])
        self.assertTrue(acs["mediana_supera_1s"])

    def test_hgs_sin_inyeccion_completa_se_marca(self):
        filas = [self.fila_sembrada(i, "db8-hgs", i != 0, True) for i in range(5)]
        self.assertTrue(g2.fidelidad(filas)[0]["inyeccion_incompleta_hgs"])

    def test_fidelidad_usa_todas_las_corridas(self):
        # Revisión 3.5 (sustituye a la prueba que excluía las corridas con desborde): las semillas se construyen antes
        # del GA, así que la fidelidad cuenta también las corridas con un evento de 32 bits. Los brazos sin semilla
        # siguen sin aparecer.
        malo = con_evento_poblacion(self.fila_sembrada(0, "km8-hgs", True, True), 3.0)
        filas = [malo, self.fila_sembrada(1, "km8-hgs", True, False), fila(nombre("sp-500", 1), "hgs", [(1.0, 1.0)])]
        res = g2.fidelidad(filas)
        self.assertEqual([(f["estrato"], f["brazo"], f["n"], f["con_semilla_factible"], f["inyectadas"]) for f in res],
                         [("sp-500", "km8-hgs", 2, 1, 2)])

    def semilla(self, factible, costo, rondas=0, antes=0, despues=0, grupos=None, ruido=None):
        s = {"factible": factible, "costo_eval": costo, "camino": "cercano", "rondas_reparacion": rondas,
             "exceso_carga_antes": antes, "exceso_carga_despues": despues}
        if grupos is not None:
            s.update(eps=0.1, n_grupos=grupos, n_ruido=ruido)
        return s

    def test_brecha_de_la_semilla_semillas_factibles_excesos_y_dbscan(self):
        # R17 (parte G2): brecha de la mejor semilla factible frente a la referencia de la instancia (el menor costo
        # factible a 20 s de todas las corridas del piloto), semillas construidas y factibles por corrida, exceso de
        # carga antes y después de reparar y los diagnósticos de DBSCAN (n_grupos y n_ruido).
        filas = []
        for i in range(4):
            semillas = [self.semilla(True, 110.0 + i, grupos=3, ruido=1),
                        self.semilla(True, 120.0, rondas=1, antes=5, grupos=4, ruido=2),
                        self.semilla(False, 90.0, rondas=3, antes=40, despues=30, grupos=5, ruido=9)]
            d = {"semilla_inyectada": True, "hay_semilla_factible": True, "segundos_semillas": 0.2,
                 "n_semillas_factibles": 2, "semillas": semillas}
            filas.append(fila(nombre("sp-100", i), "db8-hgs", [(1.0, 130.0), (19.0, 105.0)], detalle=d))
            filas.append(fila(nombre("sp-100", i), "hgs", [(2.0, 120.0), (15.0, 100.0)]))
        db8 = {(f["estrato"], f["brazo"]): f for f in g2.fidelidad(filas)}[("sp-100", "db8-hgs")]
        self.assertEqual(db8["n_brecha_semilla"], 4)
        self.assertAlmostEqual(db8["brecha_semilla_mediana"], 11.5)
        self.assertAlmostEqual(db8["brecha_semilla_p10"], 10.3)
        self.assertAlmostEqual(db8["brecha_semilla_p90"], 12.7)
        self.assertEqual((db8["semillas_media"], db8["semillas_factibles_media"]), (3.0, 2.0))
        self.assertEqual((db8["exceso_antes_mediana"], db8["exceso_antes_max"]), (5.0, 40))
        self.assertEqual((db8["exceso_despues_mediana"], db8["exceso_despues_max"]), (0.0, 30))
        self.assertEqual((db8["n_grupos_mediana"], db8["n_grupos_min"], db8["n_grupos_max"]), (4.0, 3, 5))
        self.assertEqual((db8["n_ruido_mediana"], db8["n_ruido_max"]), (2.0, 9))
        self.assertEqual(db8["rondas_reparacion"], {"0": 4, "1": 4, "3": 4})
        sin_dbscan = self.fila_sembrada(0, "km8-hgs", True, True)
        km8 = g2.fidelidad([sin_dbscan])[0]
        self.assertIsNone(km8["n_grupos_mediana"])
        self.assertIsNone(km8["brecha_semilla_mediana"])               # la semilla sintética no trae costo_eval
        json.dumps(g2.fidelidad(filas))

    def test_cvrplib_tiene_filas_por_instancia(self):
        # R17: CVRPLIB junta sus instancias en el estrato X; la tabla por instancia no esconde X-n120-k6.
        filas = []
        for instancia in ("X-n120-k6", "X-n351-k40"):
            for r in (101, 102):
                d = {"semilla_inyectada": True, "hay_semilla_factible": instancia == "X-n351-k40",
                     "segundos_semillas": 0.1, "semillas": [self.semilla(instancia == "X-n351-k40", 1000.0)]}
                filas.append(fila(instancia, "km8-hgs", [(1.0, 1000.0)], replica=r, detalle=d))
        self.assertEqual([(f["estrato"], f["n"]) for f in g2.fidelidad(filas)], [("X", 4)])
        por_instancia = g2.fidelidad_cvrplib_por_instancia(filas)
        self.assertEqual([(f["instancia"], f["brazo"], f["n"], f["tasa_semilla_factible"]) for f in por_instancia],
                         [("X-n120-k6", "km8-hgs", 2, 0.0), ("X-n351-k40", "km8-hgs", 2, 1.0)])
        self.assertEqual(g2.fidelidad_cvrplib_por_instancia([self.fila_sembrada(0, "km8-hgs", True, True)]), [])

    def test_rs8_aparece_en_la_fidelidad_de_g2(self):
        # C1 (revisión 3.4): el control RS8 es un HGS sembrado de dosis 8 y entra en la fidelidad del piloto.
        filas = [self.fila_sembrada(i, "rs8-hgs+cal", True, i < 7, rondas=(0, 1)) for i in range(8)]
        res = {(f["estrato"], f["brazo"]): f for f in g2.fidelidad(filas)}
        rs8 = res[("sp-500", "rs8-hgs+cal")]
        self.assertEqual((rs8["n"], rs8["inyectadas"]), (8, 8))
        self.assertAlmostEqual(rs8["tasa_semilla_factible"], 7 / 8)
        self.assertTrue(rs8["entrega_parcial"])
        self.assertFalse(rs8["inyeccion_incompleta_hgs"])
        self.assertEqual(rs8["rondas_reparacion"], {"0": 8, "1": 8})
        filas[0]["detalle"]["semilla_inyectada"] = False
        self.assertTrue(g2.fidelidad(filas)[0]["inyeccion_incompleta_hgs"])


class IteracionesAcs(unittest.TestCase):
    def test_estimacion_y_regla_de_5(self):
        filas = [fila(nombre("sp-500", i), "acs", [(1.0, 1.0)], iteraciones=10, segundos=20.0) for i in range(5)]
        filas += [fila(nombre("sp-100", i), "acs", [(1.0, 1.0)], iteraciones=100, segundos=20.0) for i in range(5)]
        res = {f["estrato"]: f for f in g2.iteraciones_acs(filas)}
        self.assertAlmostEqual(res["sp-500"]["mediana_iteraciones_6s"], 3.0)
        self.assertFalse(res["sp-500"]["acs_en_familia_primaria"])
        self.assertAlmostEqual(res["sp-100"]["mediana_iteraciones_6s"], 30.0)
        self.assertTrue(res["sp-100"]["acs_en_familia_primaria"])

    def test_cinco_exacto_se_mantiene(self):
        filas = [fila(nombre("sp-500", i), "acs", [(1.0, 1.0)], iteraciones=50 / 3, segundos=20.0) for i in range(3)]
        self.assertTrue(g2.iteraciones_acs(filas)[0]["acs_en_familia_primaria"])

    def test_familia_sugerida_saca_acs_del_estrato_que_no_itera(self):
        iteraciones = [{"estrato": "sp-100", "acs_en_familia_primaria": True},
                       {"estrato": "sp-500", "acs_en_familia_primaria": False}]
        familia, excluidos = g2.familia_primaria_sugerida({"brazo_elegido": "hgs+cal"}, iteraciones)
        self.assertEqual(len(familia), 12)
        self.assertEqual(len(excluidos), 4)
        self.assertTrue(all(e["estrato"] == "sp-500" and "acs" in e["tratamiento"] for e in excluidos))
        self.assertIn({"estrato": "sp-100", "tratamiento": "km8-hgs+cal", "control": "hgs+cal"}, familia)
        self.assertIn({"estrato": "sp-100", "tratamiento": "km1-acs", "control": "acs"}, familia)
        familia, _ = g2.familia_primaria_sugerida({"brazo_elegido": "hgs"}, iteraciones)
        self.assertIn({"estrato": "sp-500", "tratamiento": "db8-hgs", "control": "rc8-hgs"}, familia)

    def test_filas_con_0_iteraciones_cuentan_como_0(self):
        # F2: antes se descartaban (0 es falso), lo que subía la mediana a 30 y dejaba ACS dentro.
        filas = [fila(nombre("sp-500", i), "acs", [], iteraciones=0, segundos=20.0) for i in range(3)]
        filas += [fila(nombre("sp-500", i), "acs", [(1.0, 1.0)], iteraciones=100, segundos=20.0) for i in (3, 4)]
        # Sin tiempo transcurrido no hay estimación: no cuentan.
        filas += [fila(nombre("sp-500", 5), "acs", [], iteraciones=0, segundos=0.0),
                  fila(nombre("sp-500", 6), "acs", [], iteraciones=0, segundos=None),
                  fila(nombre("sp-500", 7), "acs", [], iteraciones=None, segundos=20.0)]
        res = {f["estrato"]: f for f in g2.iteraciones_acs(filas)}["sp-500"]
        self.assertEqual(res["n"], 5)
        self.assertEqual(res["n_cero_iteraciones"], 3)
        self.assertEqual(res["mediana_iteraciones_6s"], 0.0)
        self.assertFalse(res["acs_en_familia_primaria"])

    def test_estrato_primario_sin_datos_excluye_acs_con_motivo(self):
        # F2: falla cerrada; antes un estrato sin filas de ACS-def dejaba ACS dentro de la familia.
        solo_100 = [{"estrato": "sp-100", "n": 5, "acs_en_familia_primaria": True}]
        familia, excluidos = g2.familia_primaria_sugerida({"brazo_elegido": "hgs+cal"}, solo_100)
        self.assertEqual(len(familia), 12)
        self.assertEqual(len(excluidos), 4)
        self.assertTrue(all(e["estrato"] == "sp-500" and "acs" in e["tratamiento"] for e in excluidos))
        self.assertEqual({e["motivo"] for e in excluidos}, {g2.MOTIVO_SIN_DATOS_ACS})
        self.assertEqual(g2.MOTIVO_SIN_DATOS_ACS, "sin_datos_acs_def")
        self.assertTrue(all(set(f) == {"estrato", "tratamiento", "control"} for f in familia))
        familia, excluidos = g2.familia_primaria_sugerida({"brazo_elegido": "hgs"}, [])
        self.assertEqual((len(familia), len(excluidos)), (8, 8))
        self.assertFalse([f for f in familia if "acs" in f["tratamiento"]])
        self.assertEqual({e["motivo"] for e in excluidos}, {"sin_datos_acs_def"})

    def test_usa_las_colonias_medidas_a_6s_y_publica_la_estimacion(self):
        # I3 (parte G2): rige la última muestra de progreso con segundos <= 6. Con ritmo constante (10 colonias en
        # 20 s) la estimación daría 3 y dejaría ACS fuera; las colonias medidas a los 6 s son 6 y lo dejan dentro.
        progreso = [[0.5, 0, 1], [2.0, 1, 10], [5.9, 5, 60], [6.0, 6, 61], [6.5, 7, 70], [19.0, 10, 100]]
        filas = [fila(nombre("sp-500", i), "acs", [(1.0, 1.0)], iteraciones=10, segundos=20.0,
                      detalle={"progreso": progreso}) for i in range(5)]
        res = g2.iteraciones_acs(filas)[0]
        self.assertEqual((res["fuente"], res["n"], res["n_medidas"], res["n_estimadas"]), ("medida", 5, 5, 0))
        self.assertEqual((res["mediana_iteraciones_6s"], res["mediana_medida_6s"]), (6.0, 6.0))
        self.assertAlmostEqual(res["mediana_estimada_6s"], 3.0)
        self.assertEqual(res["mediana_hormigas_6s"], 61.0)
        self.assertTrue(res["acs_en_familia_primaria"])

    def test_las_colonias_medidas_tambien_sacan_a_acs(self):
        # Al revés: la estimación (100 colonias en 20 s: 30 a los 6 s) lo dejaría dentro, pero a los 6 s solo había 2
        # colonias completas. Sin ninguna muestra hasta los 6 s, la corrida cuenta 0 colonias.
        lento = [[3.0, 1, 10], [6.0, 2, 20], [7.0, 3, 30], [19.9, 100, 1000]]
        filas = [fila(nombre("sp-500", i), "acs", [(1.0, 1.0)], iteraciones=100, segundos=20.0,
                      detalle={"progreso": lento}) for i in range(3)]
        filas.append(fila(nombre("sp-500", 3), "acs", [], iteraciones=0, segundos=20.0, detalle={"progreso": []}))
        filas.append(fila(nombre("sp-500", 4), "acs", [], iteraciones=1, segundos=20.0,
                          detalle={"progreso": [[8.0, 1, 7]]}))
        res = g2.iteraciones_acs(filas)[0]
        self.assertEqual((res["n"], res["n_cero_iteraciones"], res["mediana_iteraciones_6s"]), (5, 2, 2.0))
        self.assertAlmostEqual(res["mediana_estimada_6s"], 30.0)
        self.assertFalse(res["acs_en_familia_primaria"])
        self.assertEqual(g2.motivo_exclusion_acs([res], "sp-500"), g2.MOTIVO_POCAS_ITERACIONES)

    def test_sin_progreso_rige_la_estimacion_y_si_se_mezclan_la_fuente_es_mixta(self):
        filas = [fila(nombre("sp-100", i), "acs", [(1.0, 1.0)], iteraciones=100, segundos=20.0) for i in range(3)]
        res = g2.iteraciones_acs(filas)[0]
        self.assertEqual((res["fuente"], res["n_estimadas"], res["mediana_medida_6s"]), ("estimada", 3, None))
        self.assertAlmostEqual(res["mediana_iteraciones_6s"], 30.0)
        filas.append(fila(nombre("sp-100", 3), "acs", [(1.0, 1.0)], iteraciones=100, segundos=20.0,
                          detalle={"progreso": [[5.0, 8, 80]]}))
        res = g2.iteraciones_acs(filas)[0]
        self.assertEqual((res["fuente"], res["n_medidas"], res["n_estimadas"], res["mediana_medida_6s"]),
                         ("mixta", 1, 3, 8.0))
        self.assertAlmostEqual(res["mediana_iteraciones_6s"], 30.0)    # 30, 30, 30 y 8

    def test_motivo_por_mediana_menor_que_5(self):
        iteraciones = [{"estrato": "sp-100", "acs_en_familia_primaria": True},
                       {"estrato": "sp-500", "acs_en_familia_primaria": False}]
        _, excluidos = g2.familia_primaria_sugerida({"brazo_elegido": "hgs+cal"}, iteraciones)
        self.assertEqual(len(excluidos), 4)
        self.assertEqual({e["motivo"] for e in excluidos}, {"mediana_iteraciones_menor_que_5"})
        self.assertEqual(g2.MOTIVO_POCAS_ITERACIONES, "mediana_iteraciones_menor_que_5")


def escribir_campana_g2(raiz, filas, marcas=None, plan_extra=None):
    """Campaña de piloto mínima: un bloque con `filas`, una calibración de P y, si se da, `marcas_condiciones.json`."""
    raiz = Path(raiz)
    plan = {"banco": "olist", "brazos": sorted({f["metodo"] for f in filas}), "eps_factor": 1.0, **(plan_extra or {})}
    carpeta = raiz / "bloques" / "b0" / "final"
    carpeta.mkdir(parents=True)
    (raiz / "PLAN_V3.json").write_text(json.dumps(plan), encoding="utf-8")
    (carpeta / "soluciones.jsonl").write_text("\n".join(json.dumps(f) for f in filas) + "\n", encoding="utf-8")
    (raiz / "calibracion.json").write_text(json.dumps({
        "P_elegido": 4, "regla": "monotona_media_10pct", "segundos": 10, "instancias": ["a", "b"],
        "niveles": [{"P": 1, "perdida_media": 0.0}, {"P": 2, "perdida_media": 0.04}]}), encoding="utf-8")
    if marcas is not None:
        (raiz / "marcas_condiciones.json").write_text(json.dumps(marcas), encoding="utf-8")
    return raiz


class PublicacionDe32Bits(unittest.TestCase):
    """Revisión 3.5 (sección 5 de su especificación): `eventos_32b` y `desbordes` sustituyen a `desbordes_control_rs`
    en decisiones_g2.json y en INFORME_G2.md, para todos los brazos."""

    def test_eventos_32b_y_desbordes_de_todos_los_brazos(self):
        # Sustituye a test_desbordes_del_control_rs8_se_listan_y_se_publican: RS8 ya no tiene exención.
        self.assertFalse(hasattr(g2, "desbordes_control_rs"))
        filas = [fila(nombre("sp-500", i), "rs8-hgs+cal", [(1.0, 1.0)]) for i in range(4)]
        filas = [con_evento_poblacion(f, 8.0) if i < 2 else f for i, f in enumerate(filas)]
        filas.append(con_evento_poblacion(fila(nombre("sp-500", 0), "km8-hgs+cal", [(1.0, 1.0)]), 9.0))
        filas.append(con_evento_srex(fila(nombre("sp-500", 1), "km8-hgs+cal", [(1.0, 1.0)]), 4.0))
        esperados = sorted([f"{nombre('sp-500', i)}__s1/rs8-hgs+cal" for i in range(2)]
                           + [f"{nombre('sp-500', 0)}__s1/km8-hgs+cal"])
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            penal = [fila(nombre("sp-500", i), m, [(2.0, 100.0)]) for i in range(4) for m in ("hgs", "hgs+cal")]
            res = g2.analizar([escribir_campana_g2(tmp / "c1", filas + penal)], tmp / "salida")
            guardado = json.loads((tmp / "salida" / "decisiones_g2.json").read_text(encoding="utf-8"))
            for r in (res, guardado):
                self.assertNotIn("desbordes_control_rs", r)
                self.assertEqual(r["desbordes"], esperados)
                tabla = {(e["estrato"], e["brazo"]): e for e in r["eventos_32b"]}
                self.assertEqual((tabla[("sp-500", "rs8-hgs+cal")]["n"], tabla[("sp-500", "rs8-hgs+cal")]["con_poblacion"],
                                  tabla[("sp-500", "rs8-hgs+cal")]["t_cert_min"]), (4, 2, 8.0))
                self.assertEqual((tabla[("sp-500", "km8-hgs+cal")]["con_poblacion"],
                                  tabla[("sp-500", "km8-hgs+cal")]["con_srex"]), (1, 1))
                self.assertEqual(tabla[("sp-500", "hgs")]["n"], 4)
            texto = (tmp / "salida" / "INFORME_G2.md").read_text(encoding="utf-8")
            for corrida in esperados:
                self.assertIn(corrida, texto)
            self.assertNotIn("revisión 3.4", texto)
            self.assertNotIn("No hubo eventos de 32 bits", texto)
            self.assertNotIn("\u2014", texto)

    def test_informe_g2_seccion_32b(self):
        # La sección 3 trae la tabla "Aritmética de 32 bits" (eventos, activaciones, penalización máxima, márgenes y
        # corridas certificadas por cotas), sin el texto de RS8, y el encabezado cita el protocolo v3.5. Sin eventos ni
        # activaciones lo dice con la frase exacta del análisis y publica la tabla igual.
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            filas = [fila(nombre("sp-500", i), m, [(2.0, 100.0)]) for i in range(4) for m in ("hgs", "hgs+cal")]
            filas += [fila(nombre("sp-500", i), "rs8-hgs+cal", [(1.0, 1.0)]) for i in range(2)]
            g2.analizar([escribir_campana_g2(tmp / "c1", filas)], tmp / "salida")
            texto = (tmp / "salida" / "INFORME_G2.md").read_text(encoding="utf-8")
            self.assertIn("las reglas son las del protocolo v3.5", texto)
            seccion = texto.split("## 3.", 1)[1].split("## 4.", 1)[0]
            self.assertIn("Aritmética de 32 bits", seccion)
            self.assertIn("No hubo eventos de 32 bits ni activaciones de las reglas R1 y R2 en ninguna corrida.", seccion)
            for columna in ("con_srex", "con_poblacion", "con_r1", "con_r2", "t_cert_min", "penalizacion_max",
                            "q_max_poblacion", "q_max_srex", "certificadas_por_cotas"):
                self.assertIn(columna, seccion)
            self.assertIn("| sp-500 | rs8-hgs+cal | 2 |", seccion)
            self.assertNotIn("control RS8", texto)
            self.assertNotIn("\u2014", texto)
            self.assertNotIn("\u2013", texto)


class LecturasCertificadas(unittest.TestCase):
    """Revisión 3.5 (sección 5 de su especificación): las decisiones de G2 usan lecturas certificadas (t <= t_cert) y
    cuentan las instancias que excluyen en `n_excluidas_32b`."""

    def test_certificada_en(self):
        f = fila(nombre("sp-500", 0), "hgs", [(1.0, 100.0)])
        self.assertTrue(g2.certificada_en(f, 20.0))
        con_evento_srex(f, 10.0)
        self.assertTrue(g2.certificada_en(f, 6.0))
        self.assertTrue(g2.certificada_en(f, 10.0))
        self.assertFalse(g2.certificada_en(f, 10.5))
        self.assertTrue(g2.certificada_en(fila(nombre("sp-100", 0), "acs", [(1.0, 1.0)]), 20.0))    # sin registro
        # Falla cerrada a 20 s: solo cuentan las soluciones a más tardar en min(t, t_cert).
        self.assertTrue(g2.factible_certificada_en(f, 20.0))
        tarde = con_evento_srex(fila(nombre("sp-500", 1), "hgs", [(12.0, 100.0)]), 10.0)
        self.assertFalse(g2.factible_certificada_en(tarde, 20.0))
        self.assertTrue(g2.factible_certificada_en(fila(nombre("sp-500", 2), "hgs", [(12.0, 100.0)]), 20.0))

    def test_decisiones_usan_lecturas_certificadas(self):
        # Sin eventos, el calibrado gana a 6 s (9 de 16 frente a 8 de 16). Con un evento de SREX en t_cert = 1,5 s en el
        # calibrado de la instancia 8, su lectura de 6 s no está certificada: la instancia sale de la regla de 6 s (8 de
        # 15 en los dos, empate) y del costo a 20 s, donde gana el nivel 20 (100 frente a 110). Un evento en t_cert = 10 s
        # en el nivel 20 de la instancia 3 no quita su lectura de 6 s, pero sí la de 20 s.
        def filas(con_eventos):
            salida = []
            for i in range(16):
                fija = fila(nombre("sp-500", i), "hgs", [(2.0, 120.0), (15.0, 100.0)] if i < 8 else [(7.0, 100.0)])
                cal = fila(nombre("sp-500", i), "hgs+cal", [(2.0, 120.0), (15.0, 110.0)] if i < 9 else [(7.0, 110.0)])
                if con_eventos and i == 3:
                    con_evento_srex(fija, 10.0)
                if con_eventos and i == 8:
                    con_evento_srex(cal, 1.5)
                salida += [fija, cal]
            return salida

        r = g2.decidir_penalizacion(filas(False))
        self.assertEqual((r["brazo_elegido"], r["regla_aplicada"], r["n_pares"], r["n_excluidas_32b"]),
                         ("hgs+cal", "factibilidad_a_6s", 16, 0))
        r = g2.decidir_penalizacion(filas(True))
        self.assertEqual((r["brazo_elegido"], r["regla_aplicada"]), ("hgs", "costo_medio_a_20s_en_subconjunto_comun"))
        self.assertEqual((r["n_pares"], r["n_pares_totales"], r["n_comun_factible_20s"], r["n_excluidas_32b"]),
                         (15, 16, 14, 2))
        self.assertEqual(r["excluidas_32b"], [{"instancia": nombre("sp-500", 3), "replica": 1, "lecturas_s": [20.0]},
                                              {"instancia": nombre("sp-500", 8), "replica": 1, "lecturas_s": [6.0, 20.0]}])
        self.assertEqual(r["tasa_factible_6s"], {"hgs": 8 / 15, "hgs+cal": 8 / 15})
        # La factibilidad a 20 s es la del aborto (falla cerrada): la instancia 8 no tiene factible antes de 1,5 s.
        self.assertEqual(r["factibles_20s"]["hgs+cal"], {"n": 16, "factibles": 15})

        # DBSCAN: sin el evento, el factor 0,5 gana por la instancia 0; con su lectura de 6 s sin certificar, la
        # instancia 0 sale de todos los factores y gana el 1,0.
        def campanas(con_evento):
            resultado = []
            for factor, costos in ((0.5, [50.0] + [102.0] * 9), (1.0, [100.0] * 10)):
                fs = [fila(nombre("sp-100", i), "db8-hgs+cal", [(1.0, c), (7.0, 1.0)], segundos=6.0)
                      for i, c in enumerate(costos)]
                if con_evento and factor == 0.5:
                    con_evento_srex(fs[0], 3.0)
                resultado.append({"raiz": f"f{factor}", "plan": {"banco": "olist", "eps_factor": factor}, "filas": fs,
                                  "calibracion": None, "marcas": None})
            return resultado

        r = g2.decidir_factor_dbscan(campanas(False))
        self.assertEqual((r["factor_elegido"], r["n_instancias"], r["n_excluidas_32b"]), (0.5, 10, 0))
        r = g2.decidir_factor_dbscan(campanas(True))
        self.assertEqual((r["factor_elegido"], r["n_instancias"], r["n_excluidas_32b"]), (1.0, 9, 1))
        self.assertEqual(r["excluidas_32b"], [{"instancia": nombre("sp-100", 0), "factores": [0.5]}])

    def test_tasa_factible_certificada_es_la_del_aborto_del_paso_6(self):
        filas = [fila(nombre("sp-500", i), "hgs", [(12.0, 100.0)] if i else []) for i in range(4)]
        filas[1] = con_evento_srex(filas[1], 10.0)
        filas.append(fila(nombre("sp-500", 0, "test"), "hgs", [(1.0, 1.0)]))      # no es validación
        filas.append(fila(nombre("sp-100", 0), "hgs", [(1.0, 1.0)]))              # otro estrato
        self.assertEqual(g2.tasa_factible_certificada(filas, "hgs", "sp-500", 20.0),
                         {"n": 4, "factibles": 2, "tasa": 0.5})
        self.assertEqual(g2.tasa_factible_certificada(filas, "hgs+cal", "sp-500", 20.0),
                         {"n": 0, "factibles": 0, "tasa": None})


class Factibilidad(unittest.TestCase):
    """R8: factibilidad por estrato, brazo y punto de control, con lecturas certificadas y con la regla del aborto."""

    def test_por_estrato_brazo_y_punto_con_lecturas_certificadas(self):
        filas = [fila(nombre("sp-500", 0), "hgs", [(0.5, 120.0), (15.0, 100.0)]),
                 fila(nombre("sp-500", 1), "hgs", [(7.0, 100.0)]),
                 fila(nombre("sp-500", 2), "hgs", []),
                 con_evento_srex(fila(nombre("sp-500", 3), "hgs", [(2.0, 110.0), (12.0, 100.0)]), 8.0)]
        tabla = {r["t"]: r for r in g2.factibilidad(filas, (1, 6, 20), campana="penalizacion")}
        self.assertEqual([(tabla[t]["n"], tabla[t]["factibles"], tabla[t]["n_afectadas_32b"]) for t in (1, 6, 20)],
                         [(4, 1, 0), (4, 2, 0), (3, 2, 1)])
        self.assertEqual([tabla[t]["tasa"] for t in (1, 6, 20)], [0.25, 0.5, 2 / 3])
        # Regla del aborto (falla cerrada, todas las corridas): a 20 s la instancia 3 cuenta porque su factible de
        # los 2 s es anterior a t_cert.
        self.assertEqual([(tabla[t]["factibles_falla_cerrada"], tabla[t]["tasa_falla_cerrada"]) for t in (1, 6, 20)],
                         [(1, 0.25), (2, 0.5), (3, 0.75)])
        self.assertEqual({(r["campana"], r["estrato"], r["brazo"], r["n_corridas"]) for r in tabla.values()},
                         {("penalizacion", "sp-500", "hgs", 4)})

    def test_por_campana_con_sus_puntos_de_control(self):
        olist = {"raiz": "x/fidelidad_olist", "plan": {"banco": "olist"}, "calibracion": None, "marcas": None,
                 "filas": [fila(nombre("sp-100", 0), "km8-hgs", [(1.0, 100.0)])]}
        cvrplib = {"raiz": "x/fidelidad_cvrplib", "plan": {"banco": "cvrplib", "puntos_control": [2, 8, 20]},
                   "calibracion": None, "marcas": None, "filas": [fila("X-n120-k6", "km8-hgs", [(3.0, 100.0)])]}
        tabla = g2.factibilidad_campanas([olist, cvrplib])
        self.assertEqual([(r["campana"], r["estrato"], r["t"], r["factibles"]) for r in tabla],
                         [("fidelidad_olist", "sp-100", 1, 1), ("fidelidad_olist", "sp-100", 6, 1),
                          ("fidelidad_olist", "sp-100", 20, 1), ("fidelidad_cvrplib", "X", 2, 0),
                          ("fidelidad_cvrplib", "X", 8, 1), ("fidelidad_cvrplib", "X", 20, 1)])


class CorridasPenalizacion(unittest.TestCase):
    """R8: tabla por corrida del piloto de penalización con la primera factible, su cercanía a los 6 s y la marca de
    condiciones de su bloque."""

    def test_tabla_por_corrida(self):
        filas = [fila(nombre("sp-500", 0), "hgs", [(5.5, 100.0)]),           # |5,5 - 6| = 0,5: cerca
                 fila(nombre("sp-500", 0), "hgs+cal", [(7.0, 100.0)]),       # 1,0: no (menos de 1, estricto)
                 fila(nombre("sp-500", 1), "hgs", [(4.9, 100.0)]),           # 1,1: no
                 fila(nombre("sp-500", 1), "hgs+cal", []),                   # sin factible
                 fila(nombre("sp-100", 0), "hgs", [(6.9, 100.0)]),           # 0,9: cerca
                 fila(nombre("sp-100", 0), "km8-hgs", [(1.0, 100.0)])]       # no es del piloto
        marcas = {"bloques": {f"{nombre('sp-500', 0)}__s1": {"repetir": [], "marcar": ["sonda lenta"]},
                              f"{nombre('sp-500', 1)}__s1": {"repetir": [], "marcar": []}}}
        campana = {"raiz": "g2/penalizacion", "plan": {"banco": "olist"}, "filas": filas, "calibracion": None,
                   "marcas": marcas}
        tabla = g2.corridas_penalizacion([campana])
        self.assertEqual([(r["estrato"], r["instancia"][-3:], r["brazo"], r["nivel"]) for r in tabla],
                         [("sp-100", "000", "hgs", "20"), ("sp-500", "000", "hgs", "20"),
                          ("sp-500", "000", "hgs+cal", "calibrada"), ("sp-500", "001", "hgs", "20"),
                          ("sp-500", "001", "hgs+cal", "calibrada")])
        self.assertEqual([r["primera_factible_s"] for r in tabla], [6.9, 5.5, 7.0, 4.9, None])
        self.assertEqual([r["factible_6s"] for r in tabla], [False, True, False, True, False])
        self.assertEqual([r["cerca_del_limite"] for r in tabla], [True, True, False, False, False])
        self.assertEqual([r["marcado"] for r in tabla], [None, True, True, False, False])
        self.assertEqual(tabla[1]["motivos_marca"], ["sonda lenta"])
        self.assertEqual(tabla[1]["bloque"], f"{nombre('sp-500', 0)}__s1")
        self.assertTrue(all(r["certificada_6s"] and r["t_cert"] is None for r in tabla))
        sin_marcas = g2.corridas_penalizacion([{**campana, "marcas": None}])
        self.assertTrue(all(r["marcado"] is None for r in sin_marcas))
        json.dumps(tabla)

    def test_cargar_campana_lee_las_marcas(self):
        with tempfile.TemporaryDirectory() as tmp:
            filas = [fila(nombre("sp-500", 0), "hgs", [(1.0, 1.0)])]
            marcas = {"bloques": {"b": {"repetir": [], "marcar": ["x"]}}, "marcados": ["b"]}
            self.assertEqual(g2.cargar_campana(escribir_campana_g2(Path(tmp) / "c", filas, marcas))["marcas"], marcas)
            self.assertIsNone(g2.cargar_campana(escribir_campana_g2(Path(tmp) / "d", filas))["marcas"])


def registro_32b(srex=0, r1=0, r2=0, poblacion=None, t_cert=None, max_aplicada=20, P_abs=1053, q_poblacion=None,
                 q_srex=None, acs=False, rondas=()):
    """Registro de 32 bits sintético con lo que leen las funciones de G2 (esquema 2.4 de la revisión 3.5)."""
    def bloque(n, t):
        return {"n": n, "primera": {"iteracion": 3, "segundos": t, "t_cert": t} if n else None}
    a = {"regla": "3.5", "constantes": {"P_abs": P_abs}, "r2": bloque(r2, 4.0),
         "q_max": {"poblacion": q_poblacion, "srex": q_srex, "busqueda": {}, "inyeccion_normal": None,
                   "inyeccion_reforzada": None},
         "reparacion_rondas": [{"ronda": k + 1, "aplicada": v} for k, v in enumerate(rondas)],
         "t_cert": t_cert, "t_activacion": None}
    if not acs:
        a.update(penalizacion={"inicial": 20, "max_aplicada": max_aplicada, "max_pedida": max_aplicada, "cambios": []},
                 r1=bloque(r1, 3.0), srex=bloque(srex, 5.0),
                 poblacion={"revisiones_exactas": 0, "revisiones_nativas": 0, "ultima_limpia": None,
                            "evento": poblacion},
                 reinicios=[])
    return a


class EventosDe32Bits(unittest.TestCase):
    """Revisión 3.5 (sección 6 de su especificación, la que usa el orquestador): `eventos_32b` y `desbordes` sustituyen
    a `desbordes_control_rs` en decisiones_g2.json, para todos los brazos."""

    def test_eventos_32b_por_estrato_y_brazo(self):
        evento = {"iteracion": 50, "segundos": 9.0, "t_cert": 8.0, "origen": "nativa"}
        filas = [
            fila(nombre("sp-500", 0), "hgs", [(1.0, 100.0)],
                 detalle={"aritmetica_32b": registro_32b(srex=2, t_cert=5.0, max_aplicada=150, q_srex=1.2)}),
            fila(nombre("sp-500", 1), "hgs", [(1.0, 100.0)],
                 detalle={"aritmetica_32b": registro_32b(r1=1, max_aplicada=900, P_abs=192, q_poblacion=0.9)}),
            fila(nombre("sp-500", 2), "hgs", [(1.0, 100.0)], detalle={"aritmetica_32b": registro_32b()}),
            fila(nombre("sp-500", 0), "rs8-hgs", [(1.0, 100.0)],
                 detalle={"desborde_detectado": True, "aritmetica_32b": registro_32b(poblacion=evento, t_cert=8.0)}),
            fila(nombre("sp-100", 0), "km1-acs", [(1.0, 100.0)],
                 detalle={"aritmetica_32b": registro_32b(acs=True, r2=1, rondas=(300, 400), P_abs=350)}),
            fila(nombre("sp-100", 0), "acs", [(1.0, 100.0)]),                      # ACS-def no tiene registro
            fila("X-n120-k6", "hgs", [(1.0, 100.0)], detalle={"aritmetica_32b": registro_32b(P_abs=None)}),
        ]
        tabla = {(t["estrato"], t["brazo"]): t for t in g2.eventos_32b(filas)}
        self.assertEqual(sorted(tabla), [("X", "hgs"), ("sp-100", "km1-acs"), ("sp-500", "hgs"), ("sp-500", "rs8-hgs")])
        hgs = tabla[("sp-500", "hgs")]
        self.assertEqual((hgs["n"], hgs["con_srex"], hgs["con_poblacion"], hgs["con_r1"], hgs["con_r2"]), (3, 1, 0, 1, 0))
        self.assertEqual((hgs["t_cert_min"], hgs["penalizacion_max"], hgs["q_max_srex"], hgs["q_max_poblacion"]),
                         (5.0, 900, 1.2, 0.9))
        self.assertEqual(hgs["certificadas_por_cotas"], 2)                   # 900 > P_abs = 192 en la segunda
        rs8 = tabla[("sp-500", "rs8-hgs")]
        self.assertEqual((rs8["con_poblacion"], rs8["t_cert_min"]), (1, 8.0))
        acs = tabla[("sp-100", "km1-acs")]
        self.assertEqual((acs["n"], acs["con_r2"], acs["penalizacion_max"], acs["certificadas_por_cotas"]), (1, 1, 400, 0))
        self.assertEqual(tabla[("X", "hgs")]["certificadas_por_cotas"], 1)  # P_abs nulo: ningún costo puede envolver
        json.dumps(g2.eventos_32b(filas))

    def test_desbordes_de_cualquier_brazo(self):
        filas = [fila(nombre("sp-500", i), m, [(1.0, 1.0)], detalle={"desborde_detectado": i < 2})
                 for i in range(3) for m in ("rs8-hgs+cal", "km8-hgs+cal")]
        self.assertEqual(g2.desbordes(filas), sorted(f"{nombre('sp-500', i)}__s1/{m}" for i in range(2)
                                                     for m in ("rs8-hgs+cal", "km8-hgs+cal")))
        replicas = [fila("X-n120-k6", "hgs", [(1.0, 1.0)], replica=r, detalle={"desborde_detectado": True})
                    for r in (101, 102)]
        self.assertEqual(g2.desbordes(replicas), ["X-n120-k6__s101/hgs", "X-n120-k6__s102/hgs"])
        self.assertEqual(g2.desbordes(filas[4:]), [])


class Resumen(unittest.TestCase):
    def test_extremo_a_extremo_escribe_json_e_informe_sin_guiones_largos(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            raiz = tmp / "c1"
            plan = {"banco": "olist", "brazos": ["hgs", "hgs+cal"], "eps_factor": 1.0}
            (raiz / "bloques").mkdir(parents=True)
            (raiz / "PLAN_V3.json").write_text(json.dumps(plan), encoding="utf-8")
            filas = []
            for i in range(8):
                filas.append(fila(nombre("sp-500", i), "hgs", [(12.0, 100.0)]))
                filas.append(fila(nombre("sp-500", i), "hgs+cal", [(2.0, 120.0), (15.0, 99.0)]))
            carpeta = raiz / "bloques" / "b0" / "final"
            carpeta.mkdir(parents=True)
            (carpeta / "soluciones.jsonl").write_text("\n".join(json.dumps(f) for f in filas) + "\n", encoding="utf-8")
            (raiz / "calibracion.json").write_text(json.dumps({
                "P_elegido": 4, "regla": "monotona_media_10pct", "segundos": 10, "instancias": ["a", "b"],
                "niveles": [{"P": 1, "perdida_media": 0.0}, {"P": 2, "perdida_media": 0.04}]}), encoding="utf-8")
            res = g2.analizar([raiz], tmp / "salida")
            self.assertEqual(res["penalizacion_olist"]["brazo_elegido"], "hgs+cal")
            self.assertEqual(res["calibracion"][0]["P_elegido"], 4)
            # Sin filas de ACS-def en los dos estratos primarios, la falla cerrada deja la familia en 8 (F2).
            self.assertEqual(len(res["familia_primaria"]), 8)
            self.assertEqual(len(res["contrastes_acs_a_secundarios"]), 8)
            self.assertEqual({e["motivo"] for e in res["contrastes_acs_a_secundarios"]}, {"sin_datos_acs_def"})
            guardado = json.loads((tmp / "salida" / "decisiones_g2.json").read_text(encoding="utf-8"))
            self.assertEqual(guardado["penalizacion_olist"]["nivel_elegido"], "calibrada")
            texto = (tmp / "salida" / "INFORME_G2.md").read_text(encoding="utf-8")
            self.assertNotIn("\u2014", texto)
            self.assertNotIn("\u2013", texto)
            self.assertIn("Nivel elegido: calibrada", texto)

    def test_informe_muestra_la_exclusion_por_falta_de_datos(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            filas = []
            for i in range(8):
                filas.append(fila(nombre("sp-500", i), "hgs", [(12.0, 100.0)]))
                filas.append(fila(nombre("sp-500", i), "hgs+cal", [(2.0, 120.0), (15.0, 99.0)]))
                filas.append(fila(nombre("sp-100", i), "acs", [(3.0, 150.0)], iteraciones=100 if i else 0))
            res = g2.analizar([escribir_campana_g2(tmp / "c1", filas)], tmp / "salida")
            self.assertEqual(len(res["familia_primaria"]), 12)
            guardado = json.loads((tmp / "salida" / "decisiones_g2.json").read_text(encoding="utf-8"))
            self.assertEqual({(e["estrato"], e["motivo"]) for e in guardado["contrastes_acs_a_secundarios"]},
                             {("sp-500", "sin_datos_acs_def")})
            self.assertEqual(guardado["iteraciones_acs"][0]["n_cero_iteraciones"], 1)
            texto = (tmp / "salida" / "INFORME_G2.md").read_text(encoding="utf-8")
            self.assertIn("sp-500: sin filas válidas de ACS-def", texto)
            self.assertIn("sin_datos_acs_def", texto)
            self.assertIn("n_cero_iteraciones", texto)
            self.assertIn("protocolo v3.5", texto)
            self.assertNotIn("\u2014", texto)

    def test_informe_trae_las_tablas_de_g2_y_las_reglas_escritas(self):
        # R8, I3, I10 y R17 en INFORME_G2.md: factibilidad a 1, 6 y 20 s por nivel y estrato (con la tasa del aborto),
        # tabla por corrida del piloto de penalizaci\u00f3n, ips y bloques marcados por factor de DBSCAN, colonias medidas
        # y estimadas de ACS-def, fidelidad completa con CVRPLIB por instancia, la nota de empate exacto con 16
        # instancias, t_sem descriptivo y el desempate de los factores.
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            filas = []
            for est in ("sp-500", "sp-100"):
                for i in range(16):
                    filas.append(fila(nombre(est, i), "hgs", [(2.0, 120.0), (15.0, 100.0)]))
                    filas.append(fila(nombre(est, i), "hgs+cal", [(5.5, 110.0), (12.0, 99.0)]))
            for i in range(4):
                db8 = fila(nombre("sp-100", i), "db8-hgs+cal", [(1.0, 101.0)], iteraciones=900, segundos=6.0)
                db8["detalle"]["inicio_hgs_s"] = 1.5
                filas.append(db8)
                d = {"semilla_inyectada": True, "hay_semilla_factible": True, "segundos_semillas": 0.3,
                     "semillas": [{"factible": True, "costo_eval": 115.0, "camino": "cercano", "rondas_reparacion": 1,
                                   "exceso_carga_antes": 7, "exceso_carga_despues": 0}]}
                filas.append(fila(nombre("sp-500", i), "km8-hgs+cal", [(1.0, 115.0), (14.0, 101.0)], detalle=d))
                filas.append(fila(nombre("sp-100", i), "acs", [(1.0, 130.0)], iteraciones=40, segundos=20.0,
                                  detalle={"progreso": [[1.0, 2, 20], [6.0, 9, 90], [19.0, 40, 400]]}))
            for instancia in ("X-n120-k6", "X-n351-k40"):
                d = {"semilla_inyectada": True, "hay_semilla_factible": True, "segundos_semillas": 0.1,
                     "semillas": [{"factible": True, "costo_eval": 1050.0, "camino": "cercano", "rondas_reparacion": 0,
                                   "exceso_carga_antes": 0, "exceso_carga_despues": 0}]}
                filas.append(fila(instancia, "km8-hgs", [(1.0, 1000.0)], replica=101, detalle=d))
            marcas = {"bloques": {f"{nombre('sp-500', 0)}__s1": {"repetir": [], "marcar": ["ocupaci\u00f3n alta"]}},
                      "marcados": [f"{nombre('sp-500', 0)}__s1"]}
            res = g2.analizar([escribir_campana_g2(tmp / "c1", filas, marcas)], tmp / "salida")
            texto = (tmp / "salida" / "INFORME_G2.md").read_text(encoding="utf-8")
        p = res["penalizacion_olist"]
        self.assertEqual((p["brazo_elegido"], p["n_pares"], p["empate_solo_exacto"]), ("hgs+cal", 16, True))
        tabla = {(r["estrato"], r["brazo"], r["t"]): r for r in res["factibilidad_penalizacion"]}
        self.assertEqual([tabla[("sp-500", "hgs+cal", t)]["tasa"] for t in (1, 6, 20)], [0.0, 1.0, 1.0])
        self.assertEqual(tabla[("sp-500", "hgs", 20)]["tasa_falla_cerrada"], 1.0)
        corridas = [r for r in res["corridas_penalizacion"] if r["estrato"] == "sp-500" and r["brazo"] == "hgs+cal"]
        self.assertEqual(len(corridas), 16)
        self.assertTrue(all(r["cerca_del_limite"] for r in corridas))
        self.assertEqual([r["marcado"] for r in corridas][:2], [True, None])
        self.assertEqual((res["factor_dbscan"]["tabla"][0]["mediana_ips"],
                          res["factor_dbscan"]["tabla"][0]["mediana_ips_ga"]), (150.0, 200.0))
        acs = {r["estrato"]: r for r in res["iteraciones_acs"]}["sp-100"]
        self.assertEqual((acs["fuente"], acs["mediana_iteraciones_6s"], acs["mediana_estimada_6s"]), ("medida", 9.0, 12.0))
        self.assertEqual([(f["instancia"], f["n"]) for f in res["fidelidad_cvrplib_por_instancia"]],
                         [("X-n120-k6", 1), ("X-n351-k40", 1)])
        for fragmento in ("Factibilidad a 1, 6 y 20 s", "tasa_falla_cerrada", "primera_factible_s",
                          "cerca_del_limite", "marcado", "mediana_ips", "bloques_marcados", "mediana_medida_6s",
                          "mediana_estimada_6s", "mediana_hormigas_6s", "brecha_semilla_mediana",
                          "exceso_antes_mediana", "n_grupos_mediana", "X-n120-k6", "empate exacto",
                          "t_sem es descriptivo", "a igual distancia de 1, el menor",
                          "un extremo de la rejilla se acepta sin ampliarla", "colonias medidas"):
            self.assertIn(fragmento, texto)
        self.assertNotIn("\u2014", texto)
        self.assertNotIn("\u2013", texto)


if __name__ == "__main__":
    unittest.main()

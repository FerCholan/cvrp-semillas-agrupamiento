"""Pruebas de analizar_v3 con datos sintéticos de resultado conocido."""
import copy
import csv
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

import analizar_v3 as av
import piloto
from test_v3_nucleo import registro_32b_sin_eventos

# Registros de 32 bits sin eventos ni activaciones (función común de la sección 7 de la especificación de la revisión
# 3.5), calculados una sola vez.
REGISTRO_HGS = registro_32b_sin_eventos()
REGISTRO_ACS = registro_32b_sin_eventos(acs=True)

# Instancia: depósito en 0 y 4 clientes en una recta; capacidad 2, flota 2.
COORDS = np.array([[0, 0], [1, 0], [2, 0], [3, 0], [4, 0]], dtype=float)
DIST = np.abs(COORDS[:, 0][:, None] - COORDS[:, 0][None, :]).astype(np.int64)
BUENAS = [[1, 2], [3, 4]]          # costo 4 + 8 = 12
MALAS = [[1, 3], [2, 4]]           # costo 6 + 8 = 14
REF = 12

# Listas literales de orquestar_v3.brazos_olist(nivel, True) en b725ce2: el último es el HGS-def del otro nivel,
# que entra solo como brazo de verificación.
OLIST_VEINTE = ["hgs", "km1-hgs", "db1-hgs", "rc1-hgs", "km8-hgs", "db8-hgs", "rc8-hgs", "nn1-hgs", "cw1-hgs",
                "acs", "km1-acs", "db1-acs", "rc1-acs", "clarke-wright-dirigido", "hgs+cal"]
OLIST_CALIBRADA = ["hgs+cal", "km1-hgs+cal", "db1-hgs+cal", "rc1-hgs+cal", "km8-hgs+cal", "db8-hgs+cal",
                   "rc8-hgs+cal", "nn1-hgs+cal", "cw1-hgs+cal", "acs", "km1-acs", "db1-acs", "rc1-acs",
                   "clarke-wright-dirigido", "hgs"]


def instancia(nombre="X-n5-k2", eval_distances=None, scale=1, reference=REF):
    return piloto.Instance(nombre, COORDS, np.array([0, 1, 1, 1, 1]), 2, 2,
                           DIST * scale, reference, eval_distances=eval_distances, scale=scale)


def con_registro_32b(metodo, detalle):
    """Como las filas reales (revisión 3.5): las HGS traen el registro de 32 bits sin eventos, ``desborde_detectado``
    falso y ``segundos_desborde`` nulo, y las de ACS sembrado, su registro. ACS-def y Clarke-Wright no lo llevan."""
    p = av.parsear_brazo(metodo)
    if p["meta"] == "hgs":
        detalle.update(aritmetica_32b=copy.deepcopy(REGISTRO_HGS), desborde_detectado=False, segundos_desborde=None)
    elif p["meta"] == "acs" and p["dosis"]:
        detalle["aritmetica_32b"] = copy.deepcopy(REGISTRO_ACS)
    return detalle


def fila(inst, metodo, semilla, eventos, prep=0.0, inyectada=None, iteraciones=1000, segundos=20.0, final=None):
    """eventos: lista de (segundos, rutas). Trae el registro de 32 bits sin eventos de `con_registro_32b`."""
    mf = [{"segundos": t, "costo": inst.check(r)[0], "rutas": r} for t, r in eventos]
    ruta_final = final if final is not None else (eventos[-1][1] if eventos else None)
    detalle = con_registro_32b(metodo, {"mejor_factible": mf, "segundos_preparacion": prep})
    if inyectada is not None:
        detalle["semilla_inyectada"] = inyectada
    costo = inst.check(ruta_final)[0] if ruta_final else None
    return {"instancia": inst.name, "metodo": metodo, "semilla": semilla, "factible": ruta_final is not None,
            "costo": costo, "costo_eval": inst.eval_cost(ruta_final) if ruta_final else None,
            "brecha_eval_pct": round(inst.gap_pct(ruta_final), 6) if ruta_final and inst.reference else None,
            "rutas": ruta_final, "iteraciones": iteraciones, "segundos": segundos, "detalle": detalle}


def con_evento_srex(f, t_cert, iteracion=7, n=2):
    """La fila con un evento de SREX de 32 bits de instante certificado t_cert (registro coherente: n, primera, margen
    y t_cert). Su lectura en t está certificada solo si t <= t_cert (sección 11.2.9)."""
    a = f["detalle"]["aritmetica_32b"]
    a["srex"] = {"n": n, "primera": {"iteracion": iteracion, "segundos": t_cert + 0.05, "t_cert": t_cert,
                                     "penalizacion": 900, "distancia": 10, "exceso": 3, "q": 1.01}}
    a["q_max"]["srex"] = [1.01, iteracion, t_cert + 0.05]
    a["t_cert"] = min(x for x in (t_cert, (a["poblacion"]["evento"] or {}).get("t_cert")) if x is not None)
    return f


def con_evento_poblacion(f, t_cert):
    """La fila con un evento de población (``desborde_detectado``) de instante certificado t_cert."""
    a = f["detalle"]["aritmetica_32b"]
    a["poblacion"]["evento"] = {"iteracion": 50, "segundos": t_cert + 1.0, "t_cert": t_cert, "origen": "nativa",
                                "penalizacion": 900, "distancia": 10, "exceso": 3, "q": 1.2}
    a["q_max"]["poblacion"] = [1.2, 50, t_cert + 1.0]
    a["t_cert"] = min(x for x in (t_cert, (a["srex"]["primera"] or {}).get("t_cert")) if x is not None)
    f["detalle"].update(desborde_detectado=True, iteracion_desborde=50, segundos_desborde=t_cert + 1.0)
    return f


def con_activacion(f, tipo, t_cert, pedida=990, aplicada=942):
    """La fila con una activación de R1 (``tipo`` "r1", HGS) o de R2 ("r2") cuyo primer t_cert es t_cert."""
    a = f["detalle"]["aritmetica_32b"]
    etiqueta = ("origen", "alta") if tipo == "r1" else ("fase", "ga_normal")
    a[tipo] = {"n": 1, "primera": {"iteracion": 0, "segundos": t_cert, "t_cert": t_cert, etiqueta[0]: etiqueta[1],
                                   "pedida": pedida, "aplicada": aplicada, "q": 1.02}}
    a["t_activacion"] = min(a[k]["primera"]["t_cert"] for k in ("r1", "r2") if k in a and a[k]["primera"] is not None)
    return f


def corrida(eventos, prep=0.0, metodo="hgs"):
    """Corrida mínima a partir de (segundos, brecha)."""
    c = av.Corrida("cvrplib", "X", "i", 1, metodo, t_prep=prep)
    c.tiempos = np.array([e[0] for e in eventos], dtype=float)
    c.brechas = np.array([e[1] for e in eventos], dtype=float)
    c.vehiculos = np.full(len(eventos), 2)
    return c


class PuntoControl(unittest.TestCase):
    def test_ultimo_evento_hasta_t_inclusive(self):
        c = corrida([(0.5, 9.0), (3.0, 4.0), (7.0, 1.0)])
        self.assertIsNone(av.brecha_en(c, 0.4))
        self.assertEqual(av.brecha_en(c, 0.5), 9.0)
        self.assertEqual(av.brecha_en(c, 2.0), 9.0)
        self.assertEqual(av.brecha_en(c, 3.0), 4.0)
        self.assertEqual(av.brecha_en(c, 6.0), 4.0)
        self.assertEqual(av.brecha_en(c, 20.0), 1.0)
        self.assertEqual(av.vehiculos_en(c, 6.0), 2)

    def test_evento_de_semilla_cuenta(self):
        inst = instancia()
        f = fila(inst, "km1-hgs", 201, [(1.2, MALAS), (5.0, BUENAS)], prep=1.2, inyectada=True)
        c = av.construir_corrida(f, inst, "cvrplib")
        self.assertTrue(c.valida, c.motivo)
        self.assertAlmostEqual(av.brecha_en(c, 2.0), 100 * (14 / 12 - 1))
        self.assertAlmostEqual(av.brecha_en(c, 5.0), 0.0)

    def test_sin_evento_es_infactible(self):
        inst = instancia()
        c = av.construir_corrida(fila(inst, "hgs", 1, []), inst, "cvrplib")
        self.assertTrue(c.valida)
        self.assertIsNone(av.brecha_en(c, 20.0))

    def test_evaluacion_rapida_coincide_con_instancia_asimetrica(self):
        rng = np.random.default_rng(1)
        d = rng.random((5, 5)) * 10
        np.fill_diagonal(d, 0)
        inst = instancia("olist-sp-100-test-001", eval_distances=d, scale=100, reference=10.0)
        inst.distances = np.rint(100 * d).astype(np.int64)
        entero, evaluado, errores = av.evaluar_rutas(inst, BUENAS)
        self.assertEqual(errores, [])
        self.assertAlmostEqual(evaluado, inst.eval_cost(BUENAS))
        self.assertEqual(entero, inst.check(BUENAS)[0])


class Validacion(unittest.TestCase):
    def test_costo_adulterado_marca_invalida(self):
        inst = instancia()
        f = fila(inst, "hgs", 1, [(1.0, MALAS), (2.0, BUENAS)])
        f["detalle"]["mejor_factible"][1]["costo"] = 5
        c = av.construir_corrida(f, inst, "cvrplib")
        self.assertFalse(c.valida)
        self.assertIn("costo", c.motivo)

    def test_ruta_que_no_cubre_marca_invalida(self):
        inst = instancia()
        f = fila(inst, "hgs", 1, [(1.0, MALAS)])
        f["detalle"]["mejor_factible"][0]["rutas"] = [[1, 2], [3]]
        f["rutas"] = [[1, 2], [3]]
        c = av.construir_corrida(f, inst, "cvrplib")
        self.assertFalse(c.valida)

    def test_costo_final_adulterado(self):
        inst = instancia()
        f = fila(inst, "hgs", 1, [(1.0, BUENAS)])
        f["costo_eval"] = 99.0
        self.assertFalse(av.construir_corrida(f, inst, "cvrplib").valida)

    def test_sin_referencia_se_excluye(self):
        inst = instancia(reference=None)
        c = av.construir_corrida(fila(inst, "hgs", 1, [(1.0, BUENAS)]), inst, "cvrplib")
        self.assertFalse(c.valida)
        self.assertEqual(c.motivo, "sin_referencia")

    def test_estratos(self):
        self.assertEqual(av.estrato_de("olist-sp-100-test-003"), "sp-100")
        self.assertEqual(av.estrato_de("olist-rio-500-test-010"), "rio-500")
        self.assertIsNone(av.estrato_de("olist-sp-100-validation-003"))
        self.assertEqual(av.estrato_de("X-n120-k6"), "X")


class HgsTiempo(unittest.TestCase):
    def test_control_usa_incumbente_en_t_menos_preparacion(self):
        defecto = corrida([(0.1, 50.0), (3.0, 20.0), (4.5, 10.0), (5.5, 5.0)])
        self.assertEqual(av.brecha_hgs_tiempo(defecto, 1.5, 6.0), 10.0)   # t - t_p = 4.5
        self.assertEqual(av.brecha_hgs_tiempo(defecto, 1.5, 5.0), 20.0)   # 3.5
        self.assertIsNone(av.brecha_hgs_tiempo(defecto, 7.0, 6.0))        # preparación mayor que t

    def test_def_correspondiente(self):
        self.assertEqual(av.brazo_defecto("km8-hgs"), "hgs")
        self.assertEqual(av.brazo_defecto("km8-hgs+cal"), "hgs+cal")
        self.assertEqual(av.brazo_defecto("km1-acs"), "acs")

    def test_puntos_incluyen_brazo_derivado(self):
        d = corrida([(0.1, 50.0), (3.0, 20.0), (4.5, 10.0)], metodo="hgs")
        s = corrida([(1.5, 30.0), (5.0, 2.0)], prep=1.5, metodo="km8-hgs")
        for c in (d, s):
            c.estrato, c.valida = "X", True
        puntos = av.construir_puntos([d, s], {"cvrplib": [6.0]}, variantes=(0,))
        derivado = puntos[("cvrplib", "X", "tiempo[km8-hgs]", 6.0, 0)]
        self.assertEqual(derivado[("i", 1)][0], 10.0)
        self.assertEqual(puntos[("cvrplib", "X", "km8-hgs", 6.0, 0)][("i", 1)][0], 2.0)


class IntegralPrimal(unittest.TestCase):
    def test_funcion_escalon(self):
        # 100 hasta 2 s; 10 en [2, 4); 2 desde 4 s. T = 6 -> (200 + 20 + 4) / 6
        self.assertAlmostEqual(av.integral_primal([2.0, 4.0], [10.0, 2.0], 6.0), 224 / 6)

    def test_truncada_en_100_y_evento_posterior_a_T(self):
        self.assertAlmostEqual(av.integral_primal([1.0, 9.0], [150.0, 0.0], 5.0), 100.0)
        self.assertAlmostEqual(av.integral_primal([], [], 5.0), 100.0)

    def test_tiempo_hasta_objetivo_y_censura(self):
        self.assertEqual(av.tiempo_hasta_objetivo([1.0, 4.0, 9.0], [5.0, 0.9, 0.4], 1.0), (4.0, False))
        self.assertEqual(av.tiempo_hasta_objetivo([1.0, 4.0, 9.0], [5.0, 0.9, 0.4], 0.5), (9.0, False))
        self.assertEqual(av.tiempo_hasta_objetivo([1.0], [5.0], 1.0), (20.0, True))


class Estadistica(unittest.TestCase):
    def test_hodges_lehmann(self):
        self.assertEqual(av.hodges_lehmann([1, 2, 3]), 2.0)
        # Promedios de Walsh de [1, 2, 3, 10]: 1,1.5,2,5.5,2,2.5,6,3,6.5,10 -> mediana 2.75
        self.assertEqual(av.hodges_lehmann([1, 2, 3, 10]), 2.75)

    def test_bootstrap_determinista(self):
        d = np.array([-1.0, -0.5, -2.0, 0.3, -1.2, -0.8, -0.1, -1.5])
        a = av.ic_bootstrap(d, "hl", 500, "k")
        b = av.ic_bootstrap(d, "hl", 500, "k")
        c = av.ic_bootstrap(d, "hl", 500, "otra")
        self.assertEqual(a, b)
        self.assertNotEqual(a, c)
        self.assertLessEqual(a[0], av.hodges_lehmann(d))
        self.assertGreaterEqual(a[1], av.hodges_lehmann(d))
        self.assertEqual(av.ic_bootstrap(d, "media", 500, "k"), av.ic_bootstrap(d, "media", 500, "k"))

    def test_wilcoxon_valor_conocido(self):
        p, n = av.wilcoxon_bilateral(np.arange(1, 11))
        self.assertAlmostEqual(p, 2 / 1024)
        self.assertEqual(n, 10)

    def test_wilcoxon_ceros(self):
        p, n = av.wilcoxon_bilateral([0.0, 0.0, 0.0])
        self.assertEqual((p, n), (1.0, 0))
        p, n = av.wilcoxon_bilateral([0.0, 1.0, 2.0, 3.0, 4.0, 5.0])
        self.assertEqual(n, 5)
        self.assertAlmostEqual(p, 2 / 32)

    def test_cambio_de_signo_exacto(self):
        p, met = av.p_cambio_signo([1, 2, 3])
        self.assertEqual((p, met), (0.25, "exacta"))
        p, _ = av.p_cambio_signo([1, -1])
        self.assertEqual(p, 1.0)

    def test_cambio_de_signo_monte_carlo_determinista(self):
        d = np.linspace(-0.5, 2.0, 30)
        a = av.p_cambio_signo(d, "k", permutaciones=5000)
        self.assertEqual(a, av.p_cambio_signo(d, "k", permutaciones=5000))
        self.assertEqual(a[1], "monte_carlo")
        self.assertTrue(0 < a[0] <= 1)

    def test_tost_rechaza_equivalencia(self):
        d = np.array([-0.02, 0.03, -0.01, 0.02, 0.01, -0.03, 0.0, 0.02, -0.02, 0.01, -0.01, 0.03])
        _, _, p = av.tost(d, 0.1)
        self.assertLess(p, 0.05)

    def test_tost_no_rechaza_con_efecto_grande(self):
        d = np.arange(1.0, 11.0)
        p_inf, p_sup, p = av.tost(d, 0.5)
        self.assertLess(p_inf, 0.05)       # claramente mayor que -delta
        self.assertGreater(p_sup, 0.9)     # no menor que delta
        self.assertEqual(p, p_sup)

    def test_holm(self):
        self.assertEqual(av.holm([0.01, 0.04, 0.03]), [0.03, 0.06, 0.06])
        self.assertEqual(av.holm([0.5]), [0.5])
        self.assertEqual(av.holm([0.4, 0.4]), [0.8, 0.8])

    def test_mcnemar_exacto(self):
        self.assertAlmostEqual(av.mcnemar_exacto(8, 2), 0.109375)
        self.assertEqual(av.mcnemar_exacto(0, 0), 1.0)
        self.assertEqual(av.mcnemar_exacto(5, 5), 1.0)


class Decisiones(unittest.TestCase):
    def test_mejora(self):
        self.assertEqual(av.decidir(0.01, (-2.0, -0.8), 0.5, 0.9), "mejora")

    def test_ic_cruza_menos_delta_no_es_mejora(self):
        self.assertEqual(av.decidir(0.01, (-2.0, -0.3), 0.5, 0.9), "inconcluso")

    def test_p_holm_alto_no_es_mejora(self):
        self.assertEqual(av.decidir(0.2, (-2.0, -0.8), 0.5, 0.9), "inconcluso")

    def test_ausencia_de_efecto_practico(self):
        self.assertEqual(av.decidir(0.7, (-0.05, 0.04), 0.1, 0.01), "sin efecto práctico")

    def test_sin_margen_es_descriptivo(self):
        self.assertEqual(av.decidir(0.001, (-2.0, -1.0), None, None), "descriptivo")


class Infactibles(unittest.TestCase):
    def test_regla_maximo_mas_100(self):
        valores, n = av.imputar_infactibles([3.0, None, 7.5, None], 12.0)
        self.assertEqual(valores, [3.0, 112.0, 7.5, 112.0])
        self.assertEqual(n, 2)

    def test_tope_por_estrato_y_punto(self):
        puntos = {("olist", "sp-100", "hgs", 6.0, 0): {("a", 1): (4.0, 2), ("b", 1): (None, None)},
                  ("olist", "sp-100", "km8-hgs", 6.0, 0): {("a", 1): (9.0, 2), ("b", 1): (1.0, 2)},
                  ("olist", "sp-500", "hgs", 6.0, 0): {("a", 1): (2.0, 2)}}
        topes = av.topes_estrato(puntos)
        self.assertEqual(topes[("olist", "sp-100", 6.0, 0)], 9.0)
        self.assertEqual(topes[("olist", "sp-500", 6.0, 0)], 2.0)
        u = av.unidades_por_instancia(puntos[("olist", "sp-100", "hgs", 6.0, 0)], 9.0)
        self.assertEqual(u["b"], (109.0, 1, 1))

    def test_media_por_instancia_con_replicas(self):
        u = av.unidades_por_instancia({("a", 1): (2.0, 2), ("a", 2): (4.0, 2), ("b", 1): (1.0, 2)}, 5.0)
        self.assertEqual(u["a"], (3.0, 2, 0))


class Reproducibilidad(unittest.TestCase):
    def test_prefijo_igual(self):
        r = av.comparar_prefijo([10, 8, 7, 6], [10, 8, 7])
        self.assertTrue(r["prefijo_igual"])
        self.assertEqual(r["k_comun"], 3)
        self.assertFalse(r["final_igual"])

    def test_prefijo_distinto(self):
        r = av.comparar_prefijo([10, 8, 7], [10, 9, 7])
        self.assertFalse(r["prefijo_igual"])
        self.assertEqual(r["primer_desacuerdo"], 1)

    def test_razon_ips(self):
        nueva = {"instancia": "X", "metodo": "hgs", "semilla": 201, "iteraciones": 2200, "segundos": 20.0,
                 "detalle": {"mejor_factible": [{"costo": 10}, {"costo": 9}]}}
        vieja = {"instancia": "X", "metodo": "hgs", "semilla": 201, "iteraciones": 2000, "segundos": 20.0,
                 "detalle": {"mejor_factible": [{"costo": 10}, {"costo": 9}, {"costo": 8}]}}
        filas = av.reproducibilidad([nueva], [vieja])
        par = [f for f in filas if f["tipo"] == "par"][0]
        self.assertAlmostEqual(par["razon_ips"], 1.1)
        self.assertTrue(par["prefijo_igual"])
        resumen = [f for f in filas if f["tipo"] == "resumen" and f["metodo"] == "hgs"][0]
        self.assertEqual((resumen["n_pares"], resumen["prefijo_igual"]), (1, 1))


class Pares(unittest.TestCase):
    BRAZOS = ["hgs", "hgs+cal", "km8-hgs", "km8-hgs+cal", "db8-hgs", "db8-hgs+cal", "rc8-hgs", "rc8-hgs+cal",
              "acs", "km1-acs", "db1-acs", "rc1-acs"]

    def test_primarios_son_ocho_con_calibrado_en_olist(self):
        p = av.pares_primarios(self.BRAZOS, "olist")
        self.assertEqual(len(p), 8)
        self.assertEqual(p[0], {"trat": "km8-hgs+cal", "ctrl": "hgs+cal", "familia": "primaria", "hipotesis": "H1"})
        self.assertEqual(p[4]["trat"], "km1-acs")

    def test_primarios_sin_calibrado_en_cvrplib(self):
        self.assertEqual(av.pares_primarios(self.BRAZOS, "cvrplib")[0]["trat"], "km8-hgs")

    def test_secundarios_incluyen_tiempo_dosis_y_calibracion(self):
        pares = {(p["trat"], p["ctrl"]) for p in av.pares_secundarios(self.BRAZOS + ["km1-hgs"])}
        self.assertIn(("km8-hgs", "tiempo[km8-hgs]"), pares)
        self.assertIn(("km8-hgs", "km1-hgs"), pares)
        self.assertIn(("km8-hgs+cal", "km8-hgs"), pares)
        self.assertIn(("km1-acs", "acs"), pares)

    def test_sin_familia_los_primarios_no_mezclan_niveles(self):
        # F1: con el nivel 20, `hgs+cal` es solo de verificación; antes salía km8-hgs frente a hgs+cal.
        p = av.pares_primarios(OLIST_VEINTE, "olist")
        self.assertEqual(p[0], {"trat": "km8-hgs", "ctrl": "hgs", "familia": "primaria", "hipotesis": "H1"})
        self.assertEqual(len(p), 8)
        self.assertFalse([x for x in p if "+cal" in x["trat"] + x["ctrl"]])
        plan = {"banco": "olist", "brazos": OLIST_VEINTE,
                "instancias": ["olist-sp-100-test-000", "olist-sp-500-test-000"]}
        familia = av.familia_declarada(plan, plan["brazos"])
        self.assertEqual(len(familia), 16)
        self.assertFalse([f for f in familia if "+cal" in f[1] + f[2]])

    def test_sin_respaldo_al_otro_nivel(self):
        # Plan mixto hecho a mano: RC8 solo existe con nivel 20. Antes salía km8-hgs+cal frente a rc8-hgs.
        brazos = ["hgs+cal", "km8-hgs+cal", "db8-hgs+cal", "rc8-hgs", "acs", "km1-acs", "db1-acs", "rc1-acs"]
        pares = {(p["trat"], p["ctrl"]) for p in av.pares_primarios(brazos, "olist")}
        self.assertNotIn(("km8-hgs+cal", "rc8-hgs"), pares)
        self.assertIn(("km8-hgs+cal", "hgs+cal"), pares)
        self.assertEqual(len(pares), 6)
        plan = {"banco": "olist", "brazos": brazos, "instancias": ["olist-sp-100-test-000"]}
        with self.assertRaises(av.FamiliaPrimariaIncompleta):
            av.familia_declarada(plan, brazos)
        self.assertIsNone(av.resolver_brazo("rc8-hgs", brazos, "olist"))
        self.assertEqual(av.resolver_brazo("rc8-hgs", brazos, "olist", "20"), "rc8-hgs")
        self.assertIsNone(av.resolver_brazo("hgs", brazos, "olist", "20"))
        self.assertEqual(av.resolver_brazo("acs", brazos, "olist", "20"), "acs")

    def test_rs8_aporta_contrastes_secundarios_h1_y_hgs_tiempo_sin_cambiar_la_familia(self):
        # C1 (revisión 3.4): RS8 es un control secundario; KM8, DB8 y RC8 se comparan con el RS8 de su mismo nivel.
        brazos = ["hgs", "km8-hgs", "db8-hgs", "rc8-hgs", "rs8-hgs", "km8-hgs+cal",
                  "acs", "km1-acs", "db1-acs", "rc1-acs"]
        p = av.parsear_brazo("rs8-hgs+cal")
        self.assertEqual((p["meta"], p["init"], p["dosis"], p["cal"], p["base"]), ("hgs", "rs", 8, True, "rs8-hgs"))
        self.assertEqual((av.brazo_defecto("rs8-hgs"), av.brazo_defecto("rs8-hgs+cal")), ("hgs", "hgs+cal"))
        self.assertTrue(av.es_control_rs("rs8-hgs") and av.es_control_rs("rs8-hgs+cal"))
        self.assertFalse([b for b in ("rc8-hgs", "hgs", "acs", "clarke-wright", "kmeans-hgs") if av.es_control_rs(b)])
        sec = {(x["trat"], x["ctrl"]): x["hipotesis"] for x in av.pares_secundarios(brazos)}
        for trat in ("km8-hgs", "db8-hgs", "rc8-hgs"):
            self.assertEqual(sec[(trat, "rs8-hgs")], "H1")
        self.assertEqual({k: h for k, h in sec.items() if k[0] == "rs8-hgs"},
                         {("rs8-hgs", "hgs"): "H1", ("rs8-hgs", "tiempo[rs8-hgs]"): "HGS-tiempo"})
        self.assertNotIn(("km8-hgs+cal", "rs8-hgs"), sec)                  # nunca entre niveles
        self.assertFalse([k for k in sec if k[1] == "rs8-hgs" and k[0] not in ("km8-hgs", "db8-hgs", "rc8-hgs")])
        con_cal = {(x["trat"], x["ctrl"]) for x in av.pares_secundarios(brazos + ["hgs+cal", "rs8-hgs+cal"])}
        self.assertIn(("km8-hgs+cal", "rs8-hgs+cal"), con_cal)
        self.assertNotIn(("km8-hgs", "rs8-hgs+cal"), con_cal)
        # La familia primaria no cambia: 8 pares por estrato y ninguno con RS8.
        for banco, nivel in (("cvrplib", None), ("olist", "20")):
            prim = av.pares_primarios(brazos, banco, nivel)
            self.assertEqual(len(prim), 8)
            self.assertFalse([x for x in prim if "rs8" in x["trat"] + x["ctrl"]])
        # Sin RS8 en el plan, los secundarios son exactamente los de antes.
        sin = [b for b in brazos if not b.startswith("rs8")]
        self.assertFalse([x for x in av.pares_secundarios(sin) if "rs8" in x["trat"] + x["ctrl"]])

    def test_en_cvrplib_los_contrastes_de_rs8_pasan_a_h2_desde_8_s(self):
        corridas = []
        for i in range(12):
            for r in (201, 202):
                for b, g in (("hgs", 1.0), ("km8-hgs", 1.01), ("rs8-hgs", 1.02)):
                    corridas.append(corrida_g("cvrplib", "X", f"X-n{i}", r, b, [(0.1, g + 0.01 * i)], t_sem=0.05))
        filas = _contrastes(corridas, "cvrplib", ["hgs", "km8-hgs", "rs8-hgs"], [2.0, 8.0])
        hip = {(f["tratamiento"], f["control"], f["t"]): f["hipotesis"] for f in filas
               if f["variante"] == 0 and f["metrica"].startswith("gap@")}
        for par in (("km8-hgs", "rs8-hgs"), ("rs8-hgs", "hgs")):
            self.assertEqual((hip[(*par, 2.0)], hip[(*par, 8.0)]), ("H1", "H2"))
        self.assertEqual(hip[("rs8-hgs", "tiempo[rs8-hgs]", 8.0)], "HGS-tiempo")

    def test_solo_rs8_hgs_es_el_control_rs(self):
        # L1 (leves de la revisión 3.4): como en piloto.METODOS_V3 y en semillas, el prefijo rs solo existe como el
        # control RS8 de HGS (dosis 8, nivel 20 o calibrado). Otro nombre con rs no es el control ni se interpreta.
        self.assertTrue(av.es_control_rs("rs8-hgs") and av.es_control_rs("rs8-hgs+cal"))
        for nombre in ("rs1-hgs", "rs1-hgs+cal", "rs8-acs", "rs8-acs+cal", "rs1-acs"):
            with self.subTest(nombre=nombre):
                self.assertFalse(av.es_control_rs(nombre))
                with self.assertRaises(ValueError):
                    av.parsear_brazo(nombre)
        # Los demás prefijos conservan su lectura, laxa incluso con combinaciones que piloto no define.
        for nombre, esperado in (("km8-acs", ("acs", "km", 8, False)), ("nn8-hgs", ("hgs", "nn", 8, False)),
                                 ("km1-acs+cal", ("acs", "km", 1, True)), ("acs+cal", ("acs", None, 0, True)),
                                 ("rc8-hgs+cal", ("hgs", "rc", 8, True)), ("hgs", ("hgs", None, 0, False))):
            with self.subTest(nombre=nombre):
                p = av.parsear_brazo(nombre)
                self.assertEqual((p["meta"], p["init"], p["dosis"], p["cal"]), esperado)
                self.assertFalse(av.es_control_rs(nombre))


def escribir_campana(raiz, banco, instancias, brazos, replicas, puntos_control, generador):
    raiz = Path(raiz)
    plan = {"banco": banco, "brazos": brazos, "puntos_control": puntos_control, "replicas": replicas,
            "instancias": [i.name for i in instancias], "hashes": {}}
    (raiz / "PLAN_V3.json").parent.mkdir(parents=True, exist_ok=True)
    (raiz / "PLAN_V3.json").write_text(json.dumps(plan), encoding="utf-8")
    for k, inst in enumerate(instancias):
        for r in replicas:
            carpeta = raiz / "bloques" / f"{k:03d}-{inst.name}-s{r}" / "final"
            carpeta.mkdir(parents=True)
            filas = [generador(inst, brazo, r, k) for brazo in brazos]
            carpeta.joinpath("soluciones.jsonl").write_text(
                "\n".join(json.dumps(f) for f in filas) + "\n", encoding="utf-8")


class Integral(unittest.TestCase):
    """Campaña sintética de extremo a extremo."""

    def test_extremo_a_extremo(self):
        olist = [instancia(f"olist-sp-100-test-{i:03d}", reference=REF) for i in range(1, 9)]
        brazos = ["hgs", "km8-hgs", "db8-hgs", "rc8-hgs", "acs", "km1-acs", "db1-acs", "rc1-acs"]

        def gen_olist(inst, brazo, r, k):
            # Los brazos km8/db8 llegan al óptimo antes; el resto después. El brazo acs de la instancia 1 es infactible.
            rapido = brazo in ("km8-hgs", "db8-hgs", "km1-acs", "db1-acs")
            eventos = [(0.8 if rapido else 3.0, MALAS), (2.0 if rapido else 5.0, BUENAS)]
            if brazo == "acs" and k == 0:
                eventos = []
            prep = 0.5 if brazo.startswith(("km8", "db8")) else 0.0
            return fila(inst, brazo, r, eventos, prep=prep, inyectada=True if prep else None)

        cvrp = [instancia("X-n5-k2", reference=REF), instancia("X-n6-k2", reference=REF)]

        def gen_cvrp(inst, brazo, r, k):
            return fila(inst, brazo, r, [(0.5, MALAS), (4.0 + (r % 2), BUENAS)], iteraciones=2000)

        def gen_frozen(inst, brazo, r, k):
            f = fila(inst, brazo, r, [(0.5, MALAS), (4.0, BUENAS)], iteraciones=1800)
            return f

        todas = {i.name: i for i in olist + cvrp}
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            escribir_campana(tmp / "olist", "olist", olist, brazos, [100001], [1, 6, 20], gen_olist)
            escribir_campana(tmp / "cvrp", "cvrplib", cvrp, ["hgs", "acs"], [201, 202], [2, 8, 20], gen_cvrp)
            escribir_campana(tmp / "frozen", "cvrplib", cvrp, ["hgs", "acs"], [201, 202], [2, 8, 20], gen_frozen)
            # reorganiza la congelada a su diseño real
            for carpeta in list((tmp / "frozen" / "bloques").glob("*/final")):
                destino = carpeta.parent / "datos-abc" / "20s"
                destino.parent.mkdir()
                carpeta.rename(destino)
            salida = tmp / "salida"
            resultado = av.analizar([tmp / "olist", tmp / "cvrp"], tmp / "frozen", salida,
                                    resolver=lambda nombre: todas[nombre], remuestreos=300, remuestreos_sens=100)
            for nombre in ("corridas_v3.csv", "puntos_control.csv", "por_instancia.csv", "contrastes_primarios.csv",
                           "contrastes_secundarios.csv", "factibilidad.csv", "reproducibilidad.csv", "INFORME_V3.md",
                           "procedencia_analisis.json", "bosque_primarios.png"):
                self.assertTrue((salida / nombre).exists(), nombre)
            self.assertTrue(list(salida.glob("curvas_*.png")))
            primarios = [f for f in resultado["contrastes"] if f["familia"] == "primaria" and f["variante"] == 0]
            self.assertEqual(len(primarios), 8)
            km8 = [f for f in primarios if (f["tratamiento"], f["control"]) == ("km8-hgs", "hgs")][0]
            self.assertEqual(km8["n"], 8)
            self.assertEqual((km8["victorias"], km8["empates"], km8["derrotas"]), (0, 8, 0))  # ambos en 0 a 6 s
            self.assertEqual(km8["hl"], 0.0)
            # A 1 s, km8 ya tiene factible (brecha 16,67) y hgs no (imputada): 8 victorias.
            a1 = [f for f in resultado["contrastes"] if f["metrica"] == "gap@1" and f["variante"] == 0
                  and (f["tratamiento"], f["control"]) == ("km8-hgs", "hgs")][0]
            self.assertEqual((a1["n"], a1["victorias"]), (8, 8))
            self.assertLess(a1["hl"], 0)
            self.assertEqual(a1["familia"], "secundaria")
            # El acs infactible de la instancia 1 se imputa y se cuenta.
            acs = [f for f in resultado["contrastes"] if f["metrica"] == "gap@6" and f["variante"] == 0
                   and (f["tratamiento"], f["control"]) == ("km1-acs", "acs")][0]
            self.assertEqual(acs["imputadas_ctrl"], 1)
            fact = [f for f in resultado["factibilidad"] if f["brazo"] == "acs" and f["t"] == 1.0][0]
            self.assertEqual((fact["n_factibles"], fact["n_corridas"]), (0, 8))
            repro = [r for r in resultado["reproducibilidad"] if r["tipo"] == "resumen" and r["metodo"] == "hgs"][0]
            self.assertEqual(repro["n_pares"], 4)
            self.assertEqual(repro["prefijo_igual"], 4)
            # Determinismo: dos ejecuciones dan los mismos archivos.
            salida2 = tmp / "salida2"
            av.analizar([tmp / "olist", tmp / "cvrp"], tmp / "frozen", salida2,
                        resolver=lambda nombre: todas[nombre], remuestreos=300, remuestreos_sens=100, con_figuras=False)
            for nombre in ("contrastes_primarios.csv", "contrastes_secundarios.csv", "por_instancia.csv", "factibilidad.csv", "reproducibilidad.csv"):
                self.assertEqual((salida / nombre).read_text(encoding="utf-8"), (salida2 / nombre).read_text(encoding="utf-8"))
            informe = (salida / "INFORME_V3.md").read_text(encoding="utf-8")
            self.assertNotIn("\u2014", informe)      # M6: se prohiben los caracteres, no los dígitos 2014 y 2013
            self.assertNotIn("\u2013", informe)
            self.assertIn("Familia primaria", informe)


class TextoDelInforme(unittest.TestCase):
    def test_sin_entrega_parcial_el_informe_habla_de_contrastes(self):
        # L12 (leves de la revisión 3.4): la frase decía "contrato" en lugar de "contraste".
        texto = av.generar_informe([], {}, [], [], [], [], [], {"por_protocolo": []})
        self.assertIn("Ningún contraste primario tuvo entrega parcial.", texto)
        self.assertNotIn("contrato", texto)


# ---------------------------------------------------------------------------
# Revisión fase C/D: pruebas que discriminan la estadística correcta de variantes plausibles
# ---------------------------------------------------------------------------

import itertools
import math
from scipy import stats as sps


def _walsh_hl(v):
    v = list(v)
    return float(np.median([(v[i] + v[j]) / 2 for i in range(len(v)) for j in range(i, len(v))]))


def _holm_independiente(ps):
    """Holm paso a paso escrito aparte: ordena, multiplica por (m - k), acumula el máximo y topa en 1."""
    m = len(ps)
    orden = sorted(range(m), key=lambda i: ps[i])
    salida, previo = [0.0] * m, 0.0
    for k, i in enumerate(orden):
        previo = max(previo, min(1.0, (m - k) * ps[i]))
        salida[i] = previo
    return salida


class EstadisticaDiscriminante(unittest.TestCase):
    D = [-6, 1, 2, 3, 4]

    def test_wilcoxon_no_es_prueba_de_signo_ni_cambio_de_signo(self):
        # Verificado con scipy: Wilcoxon exacto 0.625; prueba de signo 0.375; cambio de signo exacto 0.75.
        self.assertAlmostEqual(sps.wilcoxon(self.D, method="exact").pvalue, 0.625)
        self.assertAlmostEqual(sps.binomtest(4, 5, 0.5).pvalue, 0.375)
        p_w, n = av.wilcoxon_bilateral(self.D)
        self.assertAlmostEqual(p_w, 0.625)
        self.assertEqual(n, 5)
        p_s, metodo = av.p_cambio_signo(self.D)
        self.assertAlmostEqual(p_s, 0.75)
        self.assertEqual(metodo, "exacta")

    def test_wilcoxon_con_empates_coincide_con_la_permutacion_de_scipy(self):
        rng = np.random.default_rng(7)
        for _ in range(60):
            x = rng.integers(-4, 5, size=int(rng.integers(3, 13))) * 0.5
            if not np.any(x != 0):
                continue
            for alt in ("two-sided", "greater", "less"):
                esperado = sps.wilcoxon(x, zero_method="wilcox", alternative=alt,
                                        method=sps.PermutationMethod()).pvalue
                self.assertAlmostEqual(av._wilcoxon_p(x, alt), float(esperado), places=9)

    def test_holm_topa_en_uno(self):
        self.assertEqual(av.holm([0.6, 0.7]), [1.0, 1.0])
        ps = [0.001, 0.2, 0.011, 0.04, 0.5, 0.012, 0.012, 0.9]
        self.assertEqual(av.holm(ps), _holm_independiente(ps))

    def test_bootstrap_es_percentil_95_de_hl_y_de_la_media(self):
        d = np.array([-1.0, -0.5, -2.0, 0.3, -1.2, -0.8, -0.1, -1.5, 0.9])
        R, clave = 200, "clave-fija"
        rng = av._rng(clave)
        idx = rng.integers(0, len(d), size=(R, len(d)))
        hl = np.array([_walsh_hl(d[f]) for f in idx])
        media = d[idx].mean(axis=1)
        lo, hi = av.ic_bootstrap(d, "hl", R, clave)
        self.assertAlmostEqual(lo, float(np.quantile(hl, 0.025)))
        self.assertAlmostEqual(hi, float(np.quantile(hl, 0.975)))
        lo, hi = av.ic_bootstrap(d, "media", R, clave)
        self.assertAlmostEqual(lo, float(np.quantile(media, 0.025)))
        self.assertAlmostEqual(hi, float(np.quantile(media, 0.975)))

    def test_intervalo_de_decision_es_el_de_hl(self):
        fila_ic = {"ic_hl_lo": 1.0, "ic_hl_hi": 2.0, "ic_media_lo": 5.0, "ic_media_hi": 6.0}
        self.assertEqual(av._ic(fila_ic), (1.0, 2.0))

    def test_cuatro_etiquetas_y_banderas(self):
        self.assertEqual(av.decidir(0.01, (0.8, 2.0), 0.5, 0.9), "empeora")
        self.assertEqual(av.decidir(0.2, (0.8, 2.0), 0.5, 0.9), "inconcluso")
        self.assertEqual(av.decidir(0.01, (-2.0, -0.8), 0.5, 0.9), "mejora")
        self.assertEqual(av.decidir(0.3, (-0.05, 0.05), 0.5, 0.01), "sin efecto práctico")
        fila_ = {"p_holm": 0.01, "p_tost": 0.2}
        self.assertEqual(av.banderas(fila_["p_holm"], fila_["p_tost"]), (True, False))

    def test_tost_inferior_es_la_no_superioridad(self):
        # Efecto pequeño positivo: la semilla no supera a -delta, la cola inferior rechaza.
        d = np.array([0.02, 0.03, 0.01, 0.04, 0.02, 0.05, 0.03, 0.01, 0.02, 0.03, 0.04, 0.02])
        p_inf, p_sup, _ = av.tost(d, 0.1)
        self.assertLess(p_inf, 0.05)
        self.assertEqual(av.etiqueta_h2(p_inf, "inconcluso"), "no superioridad")
        self.assertEqual(av.etiqueta_h2(0.4, "mejora"), "superioridad")
        self.assertEqual(av.etiqueta_h2(0.4, "inconcluso"), "inconcluso")


class CorridaDeFilas(unittest.TestCase):
    def test_replica_con_alternativas(self):
        self.assertEqual(av._replica({"replica": 5, "semilla_replica": 6, "semilla": 7}), 5)
        self.assertEqual(av._replica({"semilla_replica": 6, "semilla": None}), 6)
        self.assertEqual(av._replica({"semilla": 7}), 7)

    def test_fila_de_clarke_wright_del_ejecutor(self):
        inst = instancia()
        f = fila(inst, "clarke-wright", None, [(0.1, BUENAS)])
        f["semilla_replica"] = 201
        c = av.construir_corrida(f, inst, "cvrplib")
        self.assertEqual(c.replica, 201)
        self.assertTrue(c.valida, c.motivo)

    def test_corrida_con_evento_es_valida_y_guarda_t_cert(self):
        # Prueba 27 (revisión 3.5; sustituye a test_desborde_invalida_la_corrida): un evento de 32 bits ya no invalida
        # la corrida; se guarda su instante certificado y la traza entera.
        inst = instancia()
        f = con_evento_poblacion(fila(inst, "km8-hgs", 1, [(1.0, MALAS), (5.0, BUENAS)]), 3.5)
        c = av.construir_corrida(f, inst, "cvrplib")
        self.assertTrue(c.valida, c.motivo)
        self.assertEqual((c.t_cert, c.evento_poblacion, c.eventos_srex, c.t_activacion), (3.5, True, 0, None))
        self.assertAlmostEqual(av.brecha_en(c, 20.0), 0.0)
        g = con_activacion(con_evento_srex(fila(inst, "rs8-hgs", 1, [(1.0, BUENAS)]), 2.0), "r1", 0.4)
        c = av.construir_corrida(g, inst, "cvrplib")
        self.assertTrue(c.valida, c.motivo)
        self.assertEqual((c.t_cert, c.t_activacion, c.eventos_srex, c.activaciones_r1, c.activaciones_r2),
                         (2.0, 0.4, 2, 1, 0))
        self.assertEqual((c.q_max_srex, c.evento_poblacion), (1.01, False))
        self.assertEqual(c.registro_32b["srex"]["iteracion"], 7)
        sin = av.construir_corrida(fila(inst, "km8-hgs", 1, [(1.0, BUENAS)]), inst, "cvrplib")
        self.assertTrue(sin.valida)
        self.assertEqual((sin.t_cert, sin.t_activacion, sin.eventos_srex, sin.evento_poblacion, sin.activaciones_r1,
                          sin.activaciones_r2), (None, None, 0, False, 0, 0))
        constantes = REGISTRO_HGS["constantes"]
        self.assertEqual((sin.P_abs, sin.penalizacion_pedida_max, sin.certificada_por_cotas),
                         (constantes["P_abs"], REGISTRO_HGS["penalizacion"]["max_pedida"], True))
        # P_abs menor que la penalización máxima aplicada: la corrida no queda certificada por cotas.
        h = fila(inst, "hgs", 1, [(1.0, BUENAS)])
        h["detalle"]["aritmetica_32b"]["constantes"]["P_abs"] = 10
        self.assertFalse(av.construir_corrida(h, inst, "cvrplib").certificada_por_cotas)
        # ACS sembrado: la penalización máxima es la mayor de sus rondas de reparación.
        a = fila(inst, "km1-acs", 1, [(1.0, BUENAS)])
        a["detalle"]["aritmetica_32b"]["reparacion_rondas"] = [{"ronda": 1, "pedida": 300, "aplicada": 300},
                                                               {"ronda": 2, "pedida": 3600, "aplicada": 400}]
        a["detalle"]["aritmetica_32b"]["constantes"]["P_abs"] = 350
        c = av.construir_corrida(a, inst, "cvrplib")
        self.assertTrue(c.valida, c.motivo)
        self.assertEqual((c.penalizacion_max_32b, c.penalizacion_pedida_max, c.certificada_por_cotas), (400, 3600, False))
        # ACS-def y Clarke-Wright no tienen registro.
        for metodo in ("acs", "clarke-wright"):
            c = av.construir_corrida(fila(inst, metodo, 1, [(1.0, BUENAS)]), inst, "cvrplib")
            self.assertTrue(c.valida, (metodo, c.motivo))
            self.assertIsNone(c.registro_32b)
            self.assertIsNone(c.certificada_por_cotas)

    def test_sin_registro_o_incoherente_es_integridad(self):
        # Prueba 27 (revisión 3.5, 11.2.8): una fila HGS o de ACS sembrado sin registro de 32 bits, o con uno
        # incoherente, es una corrida inválida por integridad.
        inst = instancia()
        for metodo in ("hgs", "km8-hgs+cal", "rs8-hgs", "nn1-hgs", "km1-acs", "rc1-acs"):
            with self.subTest(metodo=metodo):
                f = fila(inst, metodo, 1, [(1.0, BUENAS)])
                del f["detalle"]["aritmetica_32b"]
                c = av.construir_corrida(f, inst, "cvrplib")
                self.assertEqual((c.valida, c.motivo), (False, "sin_registro_32b"))

        def evento_sin_desborde(d, a):
            con_evento_poblacion({"detalle": d}, 3.0)
            d["desborde_detectado"] = False

        def activacion_sin_t_activacion(d, a):
            con_activacion({"detalle": d}, "r2", 1.0)
            a["t_activacion"] = None

        incoherentes = {
            "n de SREX sin primera": ("km8-hgs", lambda d, a: a["srex"].update(n=1)),
            "primera de R1 con n = 0": ("hgs", lambda d, a: a["r1"].update(primera={"t_cert": 0.0})),
            "n negativo": ("hgs", lambda d, a: a["r2"].update(n=-1)),
            "desborde sin evento": ("hgs", lambda d, a: d.update(desborde_detectado=True, segundos_desborde=3.0)),
            "evento sin desborde": ("rs8-hgs", evento_sin_desborde),
            "segundos_desborde sin desborde": ("hgs", lambda d, a: d.update(segundos_desborde=4.0)),
            "t_cert distinto del menor de los eventos": ("km8-hgs", lambda d, a: con_evento_srex({"detalle": d}, 2.0)
                                                         and a.update(t_cert=9.0)),
            "t_cert sin evento": ("hgs", lambda d, a: a.update(t_cert=1.0)),
            "t_cert fuera de la corrida": ("hgs", lambda d, a: con_evento_srex({"detalle": d}, 25.0)),
            "t_activacion distinto": ("hgs", activacion_sin_t_activacion),
            "regla de otra revisión": ("hgs", lambda d, a: a.update(regla="3.4")),
            "clave faltante": ("hgs", lambda d, a: a.pop("reinicios")),
            "registro que no es un diccionario": ("hgs", lambda d, a: d.update(aritmetica_32b=[])),
            "ACS sembrado con t_cert": ("km1-acs", lambda d, a: a.update(t_cert=1.0)),
            "ACS sembrado con desborde": ("db1-acs", lambda d, a: d.update(desborde_detectado=True)),
            "ACS sembrado sin r2": ("rc1-acs", lambda d, a: a.pop("r2")),
        }
        for caso, (metodo, mutar) in incoherentes.items():
            with self.subTest(caso=caso):
                f = fila(inst, metodo, 1, [(1.0, BUENAS)])
                mutar(f["detalle"], f["detalle"]["aritmetica_32b"])
                c = av.construir_corrida(f, inst, "cvrplib")
                self.assertEqual((c.valida, c.motivo), (False, "registro_32b_incoherente"))

    def test_hgs_tiempo_usa_solo_el_tiempo_de_semillas(self):
        inst = instancia()
        f = fila(inst, "km8-hgs", 1, [(1.5, MALAS), (5.0, BUENAS)], prep=1.5, inyectada=True)
        f["detalle"]["segundos_semillas"] = 0.25
        c = av.construir_corrida(f, inst, "cvrplib")
        self.assertAlmostEqual(c.t_sem, 0.25)
        d = corrida([(0.1, 50.0), (3.0, 20.0), (4.5, 10.0)], metodo="hgs")
        s = corrida([(1.5, 30.0), (5.0, 2.0)], prep=1.5, metodo="km8-hgs")
        s.t_sem = 0.25
        for x in (d, s):
            x.estrato, x.valida = "X", True
        puntos = av.construir_puntos([d, s], {"cvrplib": [5.0]}, variantes=(0,))
        derivado = puntos[("cvrplib", "X", "tiempo[km8-hgs]", 5.0, 0)][("i", 1)][0]
        # t - t_sem = 4.75 -> evento de 4.5 s (10); con segundos_preparacion (1.5) daria 3.5 s -> 20.
        self.assertEqual(derivado, 10.0)

    def test_brecha_de_semillas_con_la_matriz_de_evaluacion(self):
        inst = instancia()
        f = fila(inst, "km8-hgs", 1, [(1.0, BUENAS)], prep=1.0, inyectada=True)
        f["detalle"]["semillas"] = [{"factible": True, "costo_int": 13, "costo_eval": 15.0, "segundos": 0.1},
                                    {"factible": True, "costo_int": 14, "costo_eval": 18.0, "segundos": 0.1}]
        c = av.construir_corrida(f, inst, "cvrplib")
        self.assertAlmostEqual(c.brecha_semillas, 100 * (15.0 / 12 - 1))


class PuntosYBandas(unittest.TestCase):
    def test_banda_positiva_no_lee_mas_alla_del_presupuesto(self):
        c = corrida([(0.5, 9.0), (20.5, 1.0)], metodo="acs")
        c.estrato, c.valida = "X", True
        puntos = av.construir_puntos([c], {"cvrplib": [20.0]}, variantes=(0, 1), presupuestos={"cvrplib": 20.0})
        self.assertEqual(puntos[("cvrplib", "X", "acs", 20.0, 1)][("i", 1)][0], 9.0)

    def test_brazos_de_las_curvas_incluyen_acs_en_olist(self):
        brazos = ["hgs", "hgs+cal", "km8-hgs", "km8-hgs+cal", "acs", "km1-acs", "db1-acs", "rc1-acs", "nn1-hgs+cal"]
        sel = av.brazos_para_curvas(brazos, "olist")
        self.assertIn("km1-acs", sel)
        self.assertIn("acs", sel)
        self.assertIn("km8-hgs+cal", sel)
        self.assertNotIn("km8-hgs", sel)
        self.assertNotIn("nn1-hgs+cal", sel)

    def test_curvas_de_olist_con_nivel_20_usan_hgs_y_no_la_verificacion(self):
        acs = ["acs", "km1-acs", "db1-acs", "rc1-acs"]
        self.assertEqual(av.brazos_para_curvas(OLIST_VEINTE, "olist"), ["hgs", "km8-hgs", "db8-hgs", "rc8-hgs", *acs])
        self.assertEqual(av.brazos_para_curvas(OLIST_CALIBRADA, "olist"),
                         ["hgs+cal", "km8-hgs+cal", "db8-hgs+cal", "rc8-hgs+cal", *acs])
        # El nivel explícito manda sobre el que se infiere de la lista (se conserva el orden del plan).
        self.assertEqual(av.brazos_para_curvas(OLIST_VEINTE, "olist", "calibrada"), [*acs, "hgs+cal"])

    def test_curvas_incluyen_rs8_y_las_vistas_de_earli_no(self):
        # C1 (revisión 3.4): las curvas dibujan el control RS8; las vistas de EARLI conservan los brazos de la v3.3.
        cvrplib_33 = ["hgs", "km1-hgs", "db1-hgs", "rc1-hgs", "km8-hgs", "db8-hgs", "rc8-hgs", "nn1-hgs", "cw1-hgs",
                      "hgs+cal", "km1-hgs+cal", "km8-hgs+cal", "acs", "km1-acs", "db1-acs", "rc1-acs", "clarke-wright"]
        cvrplib_34 = [*cvrplib_33[:9], "rs8-hgs", *cvrplib_33[9:]]
        antes = av.brazos_para_curvas(cvrplib_33, "cvrplib")
        self.assertEqual(len(antes), 10)
        curvas = av.brazos_para_curvas(cvrplib_34, "cvrplib")
        self.assertEqual(curvas, [*antes[:4], "rs8-hgs", *antes[4:]])
        self.assertEqual(av.brazos_para_earli(cvrplib_34, "cvrplib"), antes)
        for nivel, lista in (("20", OLIST_VEINTE), ("calibrada", OLIST_CALIBRADA)):
            with self.subTest(nivel=nivel):
                propio, otro = ("rs8-hgs", "rs8-hgs+cal") if nivel == "20" else ("rs8-hgs+cal", "rs8-hgs")
                brazos = [*lista[:9], propio, *lista[9:], otro]        # el RS8 del otro nivel solo a mano
                curvas = av.brazos_para_curvas(brazos, "olist", nivel)
                self.assertIn(propio, curvas)
                self.assertNotIn(otro, curvas)
                self.assertEqual(av.brazos_para_earli(brazos, "olist", nivel),
                                 av.brazos_para_curvas(lista, "olist", nivel))

    def test_csv_conserva_los_p_con_precision_completa(self):
        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / "x.csv"
            av.escribir_csv(ruta, [{"p_wilcoxon": 3.2e-9, "hl": 1.23456789}], ["p_wilcoxon", "hl"])
            lineas = ruta.read_text(encoding="utf-8").splitlines()[1].split(",")
            self.assertEqual(float(lineas[0]), 3.2e-9)
            self.assertEqual(float(lineas[1]), 1.234568)

    def test_informe_conserva_los_digitos_y_no_tiene_guiones_largos(self):
        texto = "p = 0.2014 y 0.2013 y 20140 \u2014 rango 3\u20135"
        limpio = av.sanear_texto(texto)
        self.assertIn("0.2014", limpio)
        self.assertIn("0.2013", limpio)
        self.assertIn("20140", limpio)
        self.assertNotIn("\u2014", limpio)
        self.assertNotIn("\u2013", limpio)


def corrida_g(banco, estrato, inst, rep, metodo, eventos, valida=True, **extra):
    c = av.Corrida(banco, estrato, inst, rep, metodo, valida=valida)
    c.tiempos = np.array([e[0] for e in eventos], dtype=float)
    c.brechas = np.array([e[1] for e in eventos], dtype=float)
    c.vehiculos = np.full(len(eventos), 2)
    for k, v in extra.items():
        setattr(c, k, v)
    return c


def _contrastes(corridas, banco, brazos, t, **kw):
    """Contrastes con las lecturas certificadas y las afectadas por eventos de 32 bits (revisión 3.5)."""
    afectadas = {}
    puntos = av.construir_puntos(corridas, {banco: t}, afectadas=afectadas)
    return av.calcular_contrastes(puntos, corridas, {banco: brazos}, {banco: t}, remuestreos=50,
                                  remuestreos_sens=20, afectadas=afectadas, **kw)


def fila_de(filas, trat, ctrl, t, metrica=None, variante=0):
    """La fila del contraste trat frente a ctrl en t (brecha) o en `metrica`."""
    metrica = metrica or f"gap@{t:g}"
    return next(f for f in filas if f["metrica"] == metrica and f["variante"] == variante
                and (f["tratamiento"], f["control"]) == (trat, ctrl))


class IntegridadDePares(unittest.TestCase):
    def escenario(self):
        corridas = []
        for i in range(12):
            for r in range(201, 211):
                g = 0.5 if r <= 205 else 2.5
                corridas.append(corrida_g("cvrplib", "X", f"X-n{i}", r, "hgs", [(0.1, g)]))
                corridas.append(corrida_g("cvrplib", "X", f"X-n{i}", r, "km8-hgs", [(0.1, g)], valida=r <= 205))
        return corridas

    def test_faltantes_sobre_5_por_ciento_detienen_el_analisis(self):
        with self.assertRaises(av.ParesIncompletos):
            _contrastes(self.escenario(), "cvrplib", ["hgs", "km8-hgs"], [2.0])

    def test_con_umbral_laxo_el_emparejamiento_por_replica_da_efecto_nulo(self):
        filas = _contrastes(self.escenario(), "cvrplib", ["hgs", "km8-hgs"], [2.0], umbral_faltantes=1.0)
        f = [x for x in filas if x["metrica"] == "gap@2" and x["variante"] == 0
             and (x["tratamiento"], x["control"]) == ("km8-hgs", "hgs")][0]
        self.assertEqual(f["n"], 12)
        self.assertAlmostEqual(f["dif_media"], 0.0)
        self.assertAlmostEqual(f["hl"], 0.0)
        self.assertEqual(f["decision"], "sin efecto práctico")   # con 12 diferencias nulas el TOST rechaza ambas colas
        self.assertEqual(f["n_reps_trat"], 60)
        self.assertEqual(f["n_reps_ctrl"], 60)
        self.assertEqual(f["pares_faltantes"], 60)


class ImputacionPorPar(unittest.TestCase):
    def test_un_tercer_brazo_no_cambia_el_contraste(self):
        def armar(g_ajeno):
            cs = []
            for i in range(10):
                for r in (1, 2):
                    cs.append(corrida_g("olist", "sp-100", f"i{i}", r, "hgs+cal",
                                        [] if (i + r) % 3 == 0 else [(0.1, 2.0 + i)]))
                    cs.append(corrida_g("olist", "sp-100", f"i{i}", r, "km1-hgs+cal", [(0.1, 1.0 + i / 2)]))
                    cs.append(corrida_g("olist", "sp-100", f"i{i}", r, "rc1-hgs+cal", [(0.1, g_ajeno)]))
            return cs
        res = []
        for g in (5.0, 150.0):
            filas = _contrastes(armar(g), "olist", ["hgs+cal", "km1-hgs+cal", "rc1-hgs+cal"], [1.0])
            res.append([x for x in filas if x["metrica"] == "gap@1" and x["variante"] == 0
                        and (x["tratamiento"], x["control"]) == ("km1-hgs+cal", "hgs+cal")][0])
        for k in ("dif_media", "hl", "p_wilcoxon", "imputadas_ctrl"):
            self.assertEqual(res[0][k], res[1][k], k)
        self.assertGreater(res[0]["imputadas_ctrl"], 0)

    def test_cuenta_los_pares_imputados_en_ambos_brazos(self):
        # S4 (revisión 3.4): hgs+cal no tiene factible a 6 s en 5 instancias y km8-hgs+cal en 3 de esas 5.
        corridas = []
        for i in range(10):
            corridas.append(corrida_g("olist", "sp-100", f"i{i}", 1, "hgs+cal", [] if i < 5 else [(0.1, 2.0 + i)]))
            corridas.append(corrida_g("olist", "sp-100", f"i{i}", 1, "km8-hgs+cal", [] if i < 3 else [(0.1, 1.0 + i)]))
        filas = _contrastes(corridas, "olist", ["hgs+cal", "km8-hgs+cal"], [6.0])
        gap = [x for x in filas if x["metrica"] == "gap@6"
               and (x["tratamiento"], x["control"]) == ("km8-hgs+cal", "hgs+cal")]
        self.assertEqual({x["variante"] for x in gap}, {0, -1, 1})
        for x in gap:
            with self.subTest(variante=x["variante"]):
                self.assertEqual((x["imputadas_ctrl"], x["imputadas_trat"], x["imputadas_ambos"]), (5, 3, 3))
        integrales = [x for x in filas if not x["metrica"].startswith("gap@")]
        self.assertTrue(integrales)
        self.assertEqual({x["imputadas_ambos"] for x in integrales}, {None})    # PI y TTT no imputan

    def test_en_cvrplib_la_unidad_es_el_par_de_instancia_y_replica(self):
        # Como imputadas_trat e imputadas_ctrl, cuenta corridas pareadas, no instancias: 3 pares en 2 instancias.
        ambos = {("X-n0", 201), ("X-n0", 202), ("X-n1", 201)}
        solo_ctrl, solo_trat = {("X-n1", 202)}, {("X-n0", 203)}
        corridas = []
        for i in range(2):
            for r in (201, 202, 203):
                k = (f"X-n{i}", r)
                corridas.append(corrida_g("cvrplib", "X", k[0], r, "hgs", [] if k in ambos | solo_ctrl else [(0.1, 1.0)]))
                corridas.append(corrida_g("cvrplib", "X", k[0], r, "km8-hgs",
                                          [] if k in ambos | solo_trat else [(0.1, 0.5)]))
        filas = _contrastes(corridas, "cvrplib", ["hgs", "km8-hgs"], [2.0])
        f = [x for x in filas if x["metrica"] == "gap@2" and x["variante"] == 0
             and (x["tratamiento"], x["control"]) == ("km8-hgs", "hgs")][0]
        self.assertEqual((f["n"], f["n_reps_ctrl"], f["n_reps_trat"]), (2, 6, 6))
        self.assertEqual((f["imputadas_ctrl"], f["imputadas_trat"], f["imputadas_ambos"]), (4, 4, 3))

    def test_por_protocolo_cuenta_solo_los_pares_con_semilla_factible(self):
        # hgs+cal sin factible a 6 s en i0 a i5 y km8-hgs+cal en i0 a i3; km8 tiene semilla factible desde i2.
        corridas = []
        for i in range(10):
            corridas.append(corrida_g("olist", "sp-100", f"i{i}", 1, "hgs+cal", [] if i < 6 else [(0.1, 2.0 + i)]))
            corridas.append(corrida_g("olist", "sp-100", f"i{i}", 1, "km8-hgs+cal", [] if i < 4 else [(0.1, 1.0 + i)],
                                      hay_semilla_factible=i >= 2))
        puntos = av.construir_puntos(corridas, {"olist": [6.0]})
        filas = av.calcular_contrastes(puntos, corridas, {"olist": ["hgs+cal", "km8-hgs+cal"]}, {"olist": [6.0]},
                                       remuestreos=50, remuestreos_sens=20,
                                       entrega={("olist", "sp-100", "km8-hgs+cal"): 0.8})
        itt = [x for x in filas if x["familia"] == "primaria" and x["variante"] == 0][0]
        self.assertTrue(itt["entrega_parcial"])
        self.assertEqual((itt["n"], itt["imputadas_ctrl"], itt["imputadas_trat"], itt["imputadas_ambos"]),
                         (10, 6, 4, 4))
        (pp,) = av.calcular_por_protocolo(puntos, corridas, filas, remuestreos=50)
        self.assertEqual((pp["n"], pp["imputadas_ctrl"], pp["imputadas_trat"], pp["imputadas_ambos"]), (8, 4, 2, 2))


class FactibilidadPorInstancia(unittest.TestCase):
    def test_cvrplib_usa_la_instancia_no_la_replica(self):
        corridas = []
        for i in range(12):
            for r in range(201, 211):
                corridas.append(corrida_g("cvrplib", "X", f"X-n{i}", r, "hgs", [(0.1, 1.0)]))
                corridas.append(corrida_g("cvrplib", "X", f"X-n{i}", r, "km8-hgs", [] if i < 2 else [(0.1, 1.0)]))
        puntos = av.construir_puntos(corridas, {"cvrplib": [8.0]})
        filas = av.contrastes_factibilidad(puntos, {("cvrplib", "X", 8.0): [{"trat": "km8-hgs", "ctrl": "hgs"}]})
        f = filas[0]
        self.assertEqual(f["prueba"], "wilcoxon_tasas_por_instancia")
        self.assertEqual(f["n_instancias"], 12)
        self.assertAlmostEqual(f["p_factibilidad"], 0.5)
        self.assertGreater(f["p_factibilidad"], 0.4)

    def test_olist_usa_mcnemar_exacto(self):
        corridas = []
        for i in range(10):
            corridas.append(corrida_g("olist", "sp-100", f"i{i}", 1, "hgs+cal", [] if i < 8 else [(0.1, 1.0)]))
            corridas.append(corrida_g("olist", "sp-100", f"i{i}", 1, "km8-hgs+cal", [(0.1, 1.0)]))
        puntos = av.construir_puntos(corridas, {"olist": [6.0]})
        f = av.contrastes_factibilidad(puntos, {("olist", "sp-100", 6.0): [{"trat": "km8-hgs+cal", "ctrl": "hgs+cal"}]})[0]
        self.assertEqual(f["prueba"], "mcnemar_exacto")
        self.assertAlmostEqual(f["p_factibilidad"], sps.binomtest(8, 8, 0.5).pvalue)


class H2(unittest.TestCase):
    def test_h2_en_cvrplib_a_8_y_20_segundos(self):
        corridas = []
        for i in range(12):
            for r in (201, 202):
                corridas.append(corrida_g("cvrplib", "X", f"X-n{i}", r, "hgs", [(0.1, 1.0 + 0.01 * i)]))
                corridas.append(corrida_g("cvrplib", "X", f"X-n{i}", r, "km8-hgs", [(0.1, 1.01 + 0.01 * i)]))
        filas = _contrastes(corridas, "cvrplib", ["hgs", "km8-hgs"], [2.0, 8.0])
        base = {(f["t"], f["hipotesis"]) for f in filas if f["variante"] == 0 and f["tratamiento"] == "km8-hgs"
                and f["control"] == "hgs" and f["metrica"].startswith("gap@")}
        self.assertIn((8.0, "H2"), base)
        self.assertIn((2.0, "H1"), base)
        h2 = [f for f in filas if f["hipotesis"] == "H2" and f["variante"] == 0][0]
        self.assertEqual(h2["decision"], "no superioridad")


# --- Familia primaria completa (dos estratos Olist), intención de tratar y entrega parcial -----------------

N_INST = 12
H_ARMS = ["hgs+cal", "km8-hgs+cal", "db8-hgs+cal", "rc8-hgs+cal"]
A_ARMS = ["acs", "km1-acs", "db1-acs", "rc1-acs"]
# q = 1: el brazo solo tiene la solución mala (14) a los 6 s; q = 0: ya tiene la buena (12).
Q = {
    "sp-100": {"hgs+cal": [1] * 12, "km8-hgs+cal": [0] * 12, "db8-hgs+cal": [0] * 11 + [1],
               "rc8-hgs+cal": [0] * 6 + [1] * 6, "acs": [1] * 12, "km1-acs": [0] * 12,
               "db1-acs": [0] * 12, "rc1-acs": [0, 1] * 6},
    "sp-500": {"hgs+cal": [1] * 12, "km8-hgs+cal": [1, 1] + [0] * 10, "db8-hgs+cal": [0] * 12,
               "rc8-hgs+cal": [1] * 4 + [0] * 8, "acs": [1] * 12, "km1-acs": [0] * 12,
               "db1-acs": [0] * 5 + [1] + [0] * 6, "rc1-acs": [0] * 12},
}
# Control RS8 (revisión 3.4): solo lo usan las campañas escritas con `con_rs8=True`.
Q["sp-100"]["rs8-hgs+cal"] = [0] * 3 + [1] * 9
Q["sp-500"]["rs8-hgs+cal"] = [1] * 8 + [0] * 4
# HGS-NN1 (I13): solo lo usan las campañas escritas con `extra_brazos`.
Q["sp-100"]["nn1-hgs+cal"] = [0] * 7 + [1] * 5
Q["sp-500"]["nn1-hgs+cal"] = [0] * 4 + [1] * 8
PARES_16 = [("km8-hgs+cal", "hgs+cal"), ("db8-hgs+cal", "hgs+cal"), ("km8-hgs+cal", "rc8-hgs+cal"),
            ("db8-hgs+cal", "rc8-hgs+cal"), ("km1-acs", "acs"), ("db1-acs", "acs"),
            ("km1-acs", "rc1-acs"), ("db1-acs", "rc1-acs")]


def _ref(i):
    return 10.0 + 0.25 * i


def _escribir_olist_dos_estratos(raiz, hay_semilla_db1_500=None, incluir_db8=True, nivel="calibrada",
                                 con_familia=False, con_rs8=False, mutar=None, con_nn1=False):
    """Campaña Olist sintética de SP-100 y SP-500. Con `nivel="20"` los brazos HGS van sin `+cal` y se agrega
    `hgs+cal` como brazo de verificación, como hace G2; `con_familia` escribe la familia de 16 en el plan y
    `con_rs8` agrega el control RS8 del nivel (revisión 3.4). `mutar(fila, estrato, i, brazo)`, si se da, cambia cada
    fila antes de escribirla (por ejemplo, para agregarle eventos de 32 bits); `con_nn1` agrega HGS-NN1 del nivel."""
    raiz = Path(raiz)
    sufijo = "+cal" if nivel == "calibrada" else ""
    hgs = [b.removesuffix("+cal") + sufijo
           for b in H_ARMS + (["rs8-hgs+cal"] if con_rs8 else []) + (["nn1-hgs+cal"] if con_nn1 else [])]
    verificacion = ["hgs+cal"] if nivel == "20" else []
    brazos = [b for b in hgs + A_ARMS + verificacion if incluir_db8 or not b.startswith("db8-hgs")]
    instancias, bloques = {}, []
    for est in ("sp-100", "sp-500"):
        for i in range(N_INST):
            inst = instancia(f"olist-{est}-test-{i:03d}", reference=_ref(i))
            instancias[inst.name] = inst
            bloques.append({"id": f"{inst.name}__s{100000 + i}", "instancia": inst.name, "semilla": 100000 + i,
                            "brazos": brazos})
    plan = {"banco": "olist", "brazos": brazos, "puntos_control": [1, 6, 20], "presupuesto_s": 20, "iteraciones": None,
            "instancias": [{"nombre": n, "estrato": n.split("-test")[0].replace("olist-", "") + "-test"}
                           for n in instancias], "bloques": bloques, "hashes": {}}
    if con_familia:
        nombre = (lambda b: b.removesuffix("+cal") + sufijo if "hgs" in b else b)
        plan["familia_primaria"] = [{"estrato": e, "tratamiento": nombre(t), "control": nombre(c)}
                                    for e in ("sp-100", "sp-500") for t, c in PARES_16]
    raiz.mkdir(parents=True, exist_ok=True)
    (raiz / "PLAN_V3.json").write_text(json.dumps(plan), encoding="utf-8")
    for b in bloques:
        inst = instancias[b["instancia"]]
        est = "sp-100" if "sp-100" in inst.name else "sp-500"
        i = int(inst.name[-3:])
        filas = []
        for brazo in brazos:
            malo = Q[est][brazo if brazo in Q[est] else brazo + "+cal"][i]
            eventos = [(0.5, MALAS), (10.0 if malo else 2.0, BUENAS)]
            sembrado = brazo.startswith(("km", "db", "rc", "rs"))
            f = fila(inst, brazo, b["semilla"], eventos, prep=0.3 if sembrado else 0.0,
                     inyectada=True if sembrado else None)
            f["semilla_replica"], f["bloque"] = b["semilla"], b["id"]
            if sembrado:
                ok = True
                if brazo == "db1-acs" and est == "sp-500" and hay_semilla_db1_500 is not None:
                    ok = hay_semilla_db1_500[i]
                f["detalle"].update(segundos_semillas=0.2, hay_semilla_factible=ok, n_semillas_inyectadas=1,
                                    semillas=[{"factible": ok, "camino": "cercano", "segundos": 0.2}])
                if "acs" in brazo:
                    f["detalle"]["semilla_inyectada"] = ok
            if mutar is not None:
                mutar(f, est, i, brazo)
            filas.append(f)
        carpeta = raiz / "bloques" / b["id"] / "final"
        carpeta.mkdir(parents=True)
        (carpeta / "soluciones.jsonl").write_text("\n".join(json.dumps(x) for x in filas) + "\n", encoding="utf-8")
    return instancias, plan


def _p_esperado(est, trat, ctrl):
    d = np.array([(Q[est][trat][i] - Q[est][ctrl][i]) * 200 / _ref(i) for i in range(N_INST)])
    if not np.any(d != 0):
        return 1.0
    return float(sps.wilcoxon(d[d != 0], zero_method="wilcox", method="exact").pvalue)


class FamiliaPrimaria16(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        tmp = Path(cls.tmp.name)
        cls.hay = [i % 2 == 0 for i in range(N_INST)]
        cls.instancias, cls.plan = _escribir_olist_dos_estratos(tmp / "c", cls.hay)
        cls.res = av.analizar([tmp / "c"], None, tmp / "s", resolver=lambda n: cls.instancias[n],
                              remuestreos=200, remuestreos_sens=50, con_figuras=False)
        cls.salida = tmp / "s"
        cls.prim = [f for f in cls.res["contrastes"] if f["familia"] == "primaria" and f["variante"] == 0]

    def test_exactamente_16_contrastes_a_6_segundos(self):
        self.assertEqual(len(self.prim), 16)
        self.assertEqual({f["t"] for f in self.prim}, {6.0})
        self.assertEqual({f["m_familia"] for f in self.prim}, {16})
        claves = {(f["estrato"], f["tratamiento"], f["control"]) for f in self.prim}
        self.assertEqual(claves, {(e, t, c) for e in ("sp-100", "sp-500") for t, c in PARES_16})

    def test_p_wilcoxon_y_holm_global(self):
        esperados = {(e, t, c): _p_esperado(e, t, c) for e in ("sp-100", "sp-500") for t, c in PARES_16}
        for f in self.prim:
            self.assertAlmostEqual(f["p_wilcoxon"], esperados[(f["estrato"], f["tratamiento"], f["control"])], places=12)
        orden = [(f["estrato"], f["tratamiento"], f["control"]) for f in self.prim]
        holm_esp = _holm_independiente([esperados[k] for k in orden])
        for f, h in zip(self.prim, holm_esp):
            self.assertAlmostEqual(f["p_holm"], h, places=12)

    def test_la_decision_usa_p_holm_no_p_crudo(self):
        crudo_sig_ajustado_no = [f for f in self.prim if f["p_wilcoxon"] < 0.05 <= f["p_holm"]]
        self.assertTrue(crudo_sig_ajustado_no)
        for f in crudo_sig_ajustado_no:
            self.assertNotEqual(f["decision"], "mejora")
            self.assertFalse(f["significativo"])
        mejoras = [f for f in self.prim if f["decision"] == "mejora"]
        self.assertTrue(mejoras)
        for f in mejoras:
            self.assertLess(f["p_holm"], 0.05)
            self.assertLess(f["ic_hl_hi"], -0.5)
        # km8 frente a hgs en sp-100: todas las diferencias negativas, p = 2/4096, ajustado por 16 contrastes o menos
        f = [x for x in self.prim if (x["estrato"], x["tratamiento"], x["control"]) == ("sp-100", "km8-hgs+cal", "hgs+cal")][0]
        self.assertAlmostEqual(f["p_wilcoxon"], 2 / 4096)
        self.assertEqual(f["decision"], "mejora")
        self.assertEqual(f["victorias"], 12)

    def test_ic_de_hl_coincide_con_el_bootstrap_independiente(self):
        f = [x for x in self.prim if (x["estrato"], x["tratamiento"], x["control"]) == ("sp-100", "km8-hgs+cal", "hgs+cal")][0]
        d = np.array([(Q["sp-100"]["km8-hgs+cal"][i] - Q["sp-100"]["hgs+cal"][i]) * 200 / _ref(i) for i in range(N_INST)])
        clave = "olist|sp-100|gap@6.0|km8-hgs+cal|hgs+cal|0|hl"
        idx = av._rng(clave).integers(0, N_INST, size=(200, N_INST))
        hl = np.array([_walsh_hl(d[r]) for r in idx])
        self.assertAlmostEqual(f["ic_hl_lo"], float(np.quantile(hl, 0.025)))
        self.assertAlmostEqual(f["ic_hl_hi"], float(np.quantile(hl, 0.975)))

    def test_entrega_parcial_se_etiqueta_y_sigue_en_la_familia(self):
        parciales = {(f["estrato"], f["tratamiento"], f["control"]) for f in self.prim if f["entrega_parcial"]}
        self.assertEqual(parciales, {("sp-500", "db1-acs", "acs"), ("sp-500", "db1-acs", "rc1-acs")})
        for f in self.prim:
            if f["entrega_parcial"]:
                self.assertTrue(f["etiqueta"].endswith("(entrega parcial)"), f["etiqueta"])
                self.assertEqual(f["familia"], "primaria")
                self.assertEqual(f["n"], 12)           # intención de tratar: todas las corridas
            else:
                self.assertEqual(f["etiqueta"], f["decision"])

    def test_se_publica_el_analisis_por_protocolo(self):
        pp = self.res["por_protocolo"]
        self.assertEqual({(f["estrato"], f["tratamiento"], f["control"]) for f in pp},
                         {("sp-500", "db1-acs", "acs"), ("sp-500", "db1-acs", "rc1-acs")})
        for f in pp:
            self.assertEqual(f["familia"], "secundaria")
            self.assertEqual(f["hipotesis"], "H1-protocolo")
            self.assertEqual(f["n"], 6)               # solo las 6 instancias con semilla factible
            self.assertEqual(f["ajuste"], "ninguno (por protocolo)")
        self.assertTrue((self.salida / "contrastes_por_protocolo.csv").exists())

    def test_tasa_de_inyeccion_por_brazo_y_estrato(self):
        filas = {(f["estrato"], f["brazo"]): f for f in self.res["inyeccion"]}
        f = filas[("sp-500", "db1-acs")]
        self.assertEqual((f["n"], f["inyectadas"], f["con_semilla_factible"]), (12, 6, 6))
        self.assertAlmostEqual(f["tasa_inyeccion"], 0.5)
        self.assertAlmostEqual(f["mediana_segundos_semillas"], 0.2)
        self.assertEqual(filas[("sp-100", "km1-acs")]["inyectadas"], 12)
        self.assertTrue((self.salida / "inyeccion.csv").exists())

    def test_informe_declara_m_y_entrega_parcial(self):
        informe = (self.salida / "INFORME_V3.md").read_text(encoding="utf-8")
        self.assertIn("16", informe)
        self.assertIn("entrega parcial", informe)
        self.assertNotIn("\u2014", informe)
        self.assertTrue((self.salida / "medias_condicionales.csv").exists())

    def test_p_se_escriben_con_precision_completa(self):
        texto = (self.salida / "contrastes_primarios.csv").read_text(encoding="utf-8")
        self.assertIn(repr(2 / 4096), texto)

    def test_la_nota_del_informe_declara_el_nivel_calibrado(self):
        informe = (self.salida / "INFORME_V3.md").read_text(encoding="utf-8")
        self.assertIn("nivel principal de HGS es el calibrado", informe)

    def test_los_csv_de_contrastes_tienen_imputadas_ambos(self):
        # S4 (revisión 3.4): la columna va junto a imputadas_trat e imputadas_ctrl en los tres CSV de contrastes.
        i = av.COLUMNAS_CONTRASTE.index("imputadas_ctrl")
        self.assertEqual(av.COLUMNAS_CONTRASTE[i - 1:i + 2], ["imputadas_trat", "imputadas_ctrl", "imputadas_ambos"])
        for nombre in ("contrastes_primarios.csv", "contrastes_secundarios.csv", "contrastes_por_protocolo.csv"):
            with self.subTest(csv=nombre), open(self.salida / nombre, encoding="utf-8", newline="") as f:
                lector = csv.DictReader(f)
                self.assertEqual(lector.fieldnames, av.COLUMNAS_CONTRASTE)
                filas = list(lector)
                self.assertTrue(filas)
                for x in filas:      # todas las corridas son factibles en los puntos de control; PI y TTT, vacío
                    self.assertEqual(x["imputadas_ambos"], "0" if x["metrica"].startswith("gap@") else "", x)


class NivelVeinte(unittest.TestCase):
    """F1: si G2 elige el nivel 20, el plan de Olist trae `hgs+cal` solo como brazo de verificación."""

    @classmethod
    def setUpClass(cls):
        import matplotlib
        matplotlib.use("Agg")
        from matplotlib.axes import Axes
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        tmp = Path(cls.tmp.name)
        cls.instancias, cls.plan = _escribir_olist_dos_estratos(tmp / "c", nivel="20", con_familia=True)
        etiquetas, original = [], Axes.plot

        def espia(ax, *args, **kwargs):
            if kwargs.get("label"):
                etiquetas.append(kwargs["label"])
            return original(ax, *args, **kwargs)

        with mock.patch.object(Axes, "plot", espia):
            cls.res = av.analizar([tmp / "c"], None, tmp / "s", resolver=lambda n: cls.instancias[n],
                                  remuestreos=200, remuestreos_sens=50, con_figuras=True)
        cls.curvas = {e.split(" (n=")[0] for e in etiquetas}
        cls.informe = (tmp / "s" / "INFORME_V3.md").read_text(encoding="utf-8")

    def test_el_plan_es_el_que_escribe_g2(self):
        self.assertEqual(self.plan["brazos"][-1], "hgs+cal")
        self.assertIn("hgs", self.plan["brazos"])
        prim = [f for f in self.res["contrastes"] if f["familia"] == "primaria" and f["variante"] == 0]
        self.assertEqual(len(prim), 16)
        self.assertFalse([f for f in prim if "+cal" in f["tratamiento"] + f["control"]])

    def test_vistas_de_earli_comparan_contra_hgs(self):
        earli = self.res["earli"]
        self.assertTrue(earli)
        self.assertFalse([f for f in earli if "hgs+cal" in f["brazo"]])
        self.assertIn("hgs", {f["brazo"] for f in earli if f["vista"] == "subconjunto_comun_factible"})
        jerarquicas = [f["brazo"] for f in earli if f["vista"] == "jerarquica_factibilidad_luego_costo"]
        self.assertTrue(jerarquicas)
        self.assertTrue(all(b.endswith(" vs hgs") for b in jerarquicas), jerarquicas)

    def test_curvas_dibujan_hgs_y_no_la_verificacion(self):
        self.assertEqual(self.curvas, {"hgs", "km8-hgs", "db8-hgs", "rc8-hgs", "acs", "km1-acs", "db1-acs", "rc1-acs"})

    def test_la_nota_del_informe_declara_el_nivel_20(self):
        self.assertIn("nivel principal de HGS es el 20", self.informe)
        self.assertNotIn("nivel principal es el calibrado", self.informe)
        self.assertNotIn("nivel principal de HGS es el calibrado", self.informe)


class ControlRS8Analisis(unittest.TestCase):
    """C1 (revisión 3.4): campaña Olist de nivel 20 con el control RS8, con el plan que escribe G2."""

    @classmethod
    def setUpClass(cls):
        import matplotlib
        matplotlib.use("Agg")
        from matplotlib.axes import Axes
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        tmp = Path(cls.tmp.name)
        cls.instancias, cls.plan = _escribir_olist_dos_estratos(tmp / "c", nivel="20", con_familia=True, con_rs8=True)
        etiquetas, original = [], Axes.plot

        def espia(ax, *args, **kwargs):
            if kwargs.get("label"):
                etiquetas.append(kwargs["label"])
            return original(ax, *args, **kwargs)

        with mock.patch.object(Axes, "plot", espia):
            cls.res = av.analizar([tmp / "c"], None, tmp / "s", resolver=lambda n: cls.instancias[n],
                                  remuestreos=200, remuestreos_sens=50, con_figuras=True)
        cls.curvas = {e.split(" (n=")[0] for e in etiquetas}
        cls.informe = (tmp / "s" / "INFORME_V3.md").read_text(encoding="utf-8")
        with open(tmp / "s" / "contrastes_secundarios.csv", encoding="utf-8", newline="") as f:
            cls.secundarios = list(csv.DictReader(f))

    def test_el_plan_trae_rs8_del_nivel_20(self):
        self.assertIn("rs8-hgs", self.plan["brazos"])
        self.assertNotIn("rs8-hgs+cal", self.plan["brazos"])

    def test_la_familia_primaria_sigue_en_16_sin_rs8(self):
        prim = [f for f in self.res["contrastes"] if f["familia"] == "primaria" and f["variante"] == 0]
        self.assertEqual(len(prim), 16)
        self.assertEqual({f["m_familia"] for f in prim}, {16})
        self.assertFalse([f for f in prim if "rs8" in f["tratamiento"] + f["control"]])

    def test_contrastes_secundarios_de_rs8_con_rotulo_h1(self):
        filas = {(f["estrato"], f["metrica"], f["tratamiento"], f["control"]): f for f in self.secundarios}
        for est in ("sp-100", "sp-500"):
            for t in ("gap@1", "gap@6", "gap@20"):
                with self.subTest(estrato=est, metrica=t):
                    for trat in ("km8-hgs", "db8-hgs", "rc8-hgs"):
                        self.assertEqual(filas[(est, t, trat, "rs8-hgs")]["hipotesis"], "H1")
                        self.assertEqual(filas[(est, t, trat, "rs8-hgs")]["familia"], "secundaria")
                    self.assertEqual(filas[(est, t, "rs8-hgs", "hgs")]["hipotesis"], "H1")
                    self.assertEqual(filas[(est, t, "rs8-hgs", "tiempo[rs8-hgs]")]["hipotesis"], "HGS-tiempo")
        self.assertFalse([k for k in filas if "rs8-hgs+cal" in k[2:]])
        self.assertFalse([k for k in filas if k[2:] == ("rs8-hgs", "rc8-hgs")])

    def test_informe_lista_los_contrastes_de_rs8(self):
        self.assertIn("### Control RS8", self.informe)
        seccion = self.informe.split("### Control RS8", 1)[1].split("\n## ", 1)[0]
        self.assertIn("| km8-hgs | rs8-hgs |", seccion)
        self.assertIn("| rs8-hgs | hgs |", seccion)
        self.assertIn("no cambian m", seccion)
        self.assertNotIn("—", self.informe)
        self.assertNotIn("–", self.informe)

    def test_curvas_incluyen_rs8_y_las_vistas_de_earli_no(self):
        self.assertEqual(self.curvas, {"hgs", "km8-hgs", "db8-hgs", "rc8-hgs", "rs8-hgs",
                                       "acs", "km1-acs", "db1-acs", "rc1-acs"})
        earli = self.res["earli"]
        self.assertTrue(earli)
        self.assertFalse([f for f in earli if "rs8" in f["brazo"] or "hgs+cal" in f["brazo"]])
        jerarquicas = [f["brazo"] for f in earli if f["vista"] == "jerarquica_factibilidad_luego_costo"]
        self.assertTrue(jerarquicas)
        self.assertTrue(all(b.endswith(" vs hgs") for b in jerarquicas), jerarquicas)
        self.assertIn("vistas de EARLI no incluyen el control RS8", self.informe)
        self.assertIn("curvas incluyen el control RS8", self.informe)


class Figuras(unittest.TestCase):
    """S1 (revisión 3.4): en una figura ningún par de brazos comparte color y estilo de línea. S2: en el bosque, cada
    decisión tiene su color y su marcador, y la leyenda los nombra."""

    CVRPLIB_33 = ["hgs", "km8-hgs", "db8-hgs", "rc8-hgs", "hgs+cal", "km8-hgs+cal",
                  "acs", "km1-acs", "db1-acs", "rc1-acs"]

    def trazos(self, brazos, banco="cvrplib", niveles=None):
        """[(brazo, color, estilo)] de cada curva que dibuja curvas_y_bosque con una corrida por brazo."""
        import matplotlib
        matplotlib.use("Agg")
        from matplotlib.axes import Axes
        estrato = "X" if banco == "cvrplib" else "sp-100"
        corridas = [corrida_g(banco, estrato, "i1", 1, b, [(0.1, 1.0 + k)]) for k, b in enumerate(brazos)]
        vistos, original = [], Axes.plot

        def espia(ax, *args, **kwargs):
            if kwargs.get("label"):
                vistos.append((kwargs["label"].split(" (n=")[0], kwargs.get("color"), kwargs.get("linestyle", "-")))
            return original(ax, *args, **kwargs)

        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(Axes, "plot", espia):
            av.curvas_y_bosque(corridas, [], {banco: brazos}, tmp, niveles=niveles)
        return vistos

    def test_curvas_no_repiten_color_y_estilo(self):
        con_rs8 = [*self.CVRPLIB_33[:4], "rs8-hgs", *self.CVRPLIB_33[4:]]
        for brazos in (self.CVRPLIB_33, con_rs8):
            with self.subTest(n=len(brazos)):
                trazos = self.trazos(brazos)
                self.assertEqual([t[0] for t in trazos], brazos)
                self.assertEqual(len({t[1:] for t in trazos}), len(brazos), trazos)

    def test_en_olist_el_nivel_principal_va_en_linea_solida(self):
        olist = ["hgs+cal", "km8-hgs+cal", "db8-hgs+cal", "rc8-hgs+cal", "rs8-hgs+cal", "acs", "km1-acs"]
        trazos = self.trazos(olist, "olist", {"olist": "calibrada"})
        self.assertEqual(len({t[1:] for t in trazos}), len(olist))
        estilos = {b: (c, e) for b, c, e in trazos}
        self.assertEqual({estilos[b][1] for b in olist if "hgs" in b}, {"-"})
        self.assertEqual(estilos["acs"], av.estilo_curva("acs", "20"))   # ACS no depende del nivel de HGS

    def test_estilos_por_inicializacion_metaheuristica_y_nivel(self):
        e = av.estilos_curvas(["hgs", "km8-hgs", "rs8-hgs", "hgs+cal", "km8-hgs+cal", "acs", "km1-acs"], "20")
        self.assertEqual((e["hgs"][1], e["hgs+cal"][1], e["acs"][1]), ("-", "--", "-."))
        self.assertEqual(e["km8-hgs"][0], e["km8-hgs+cal"][0])
        self.assertEqual(e["km8-hgs"][0], e["km1-acs"][0])          # el color es el de la inicialización
        self.assertEqual(len({c for c, _ in e.values()}), 3)        # defecto, K-Means y RS8
        cal = av.estilos_curvas(["hgs", "hgs+cal"], "calibrada")
        self.assertEqual((cal["hgs+cal"][1], cal["hgs"][1]), ("-", "--"))
        with self.assertRaises(ValueError):                         # dosis 1 y 8 de HGS no van en la misma figura
            av.estilos_curvas(["km1-hgs", "km8-hgs"], "20")

    # S2 (revisión 3.4): en el bosque, empeora e inconcluso compartían el gris y no había leyenda. Revisión 3.5 (prueba
    # 37): la quinta etiqueta, "sin decisión (desborde)", tiene su color y su marcador.
    DECISIONES = ("mejora", "empeora", "sin efecto práctico", "inconcluso", "sin decisión (desborde)")

    @staticmethod
    def fila_primaria(decision, hl, trat):
        return {"familia": "primaria", "variante": 0, "estrato": "sp-100", "tratamiento": trat, "control": "hgs+cal",
                "delta": 0.5, "hl": hl, "ic_hl_lo": hl - 0.3, "ic_hl_hi": hl + 0.3, "decision": decision}

    def bosque(self, filas):
        """(puntos, intervalos, leyenda) del bosque que dibuja curvas_y_bosque sin corridas.

        puntos: {decisión: (color, marcador)}; intervalos: {decisión: color}; leyenda: {texto: (color, marcador)},
        o None si la figura no tiene leyenda."""
        import matplotlib
        matplotlib.use("Agg")
        from matplotlib.colors import to_hex
        from matplotlib.figure import Figure
        figuras, original = [], Figure.savefig

        def espia(fig, *args, **kwargs):
            figuras.append(fig)
            return original(fig, *args, **kwargs)

        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(Figure, "savefig", espia):
            self.assertEqual(av.curvas_y_bosque([], filas, {}, tmp), ["bosque_primarios.png"])
        self.assertEqual(len(figuras), 1)
        ax = figuras[0].axes[0]
        por_y = {len(filas) - i: f["decision"] for i, f in enumerate(filas)}
        puntos, intervalos = {}, {}
        for linea in ax.lines:
            x, y = linea.get_xdata(), linea.get_ydata()
            if linea.get_marker() not in ("None", None, "", " "):
                puntos[por_y[float(y[0])]] = (to_hex(linea.get_color()), linea.get_marker())
            elif len(x) == 2 and y[0] == y[1]:                      # las verticales de 0 y ±δ no son horizontales
                intervalos[por_y[float(y[0])]] = to_hex(linea.get_color())
        leyenda = ax.get_legend()
        if leyenda is None:
            return puntos, intervalos, None
        entradas = {t.get_text(): (to_hex(h.get_color()), h.get_marker())
                    for t, h in zip(leyenda.get_texts(), leyenda.legend_handles)}
        return puntos, intervalos, entradas

    def test_bosque_distingue_las_cinco_etiquetas_y_tiene_leyenda(self):
        filas = [self.fila_primaria("mejora", -2.0, "km8-hgs+cal"), self.fila_primaria("empeora", 2.0, "db8-hgs+cal"),
                 self.fila_primaria("sin efecto práctico", 0.0, "km1-acs"), self.fila_primaria("inconcluso", 0.4, "db1-acs"),
                 self.fila_primaria("sin decisión (desborde)", -0.7, "rc8-hgs+cal")]
        copia = copy.deepcopy(filas)
        puntos, intervalos, leyenda = self.bosque(filas)
        self.assertEqual(filas, copia)                              # el bosque no toca las decisiones
        self.assertEqual(set(puntos), set(self.DECISIONES))
        self.assertNotEqual(puntos["empeora"][0], puntos["inconcluso"][0])
        self.assertEqual(len({c for c, _ in puntos.values()}), 5, puntos)
        self.assertEqual(len({m for _, m in puntos.values()}), 5, puntos)   # el marcador repite la información del color
        self.assertEqual(puntos["sin decisión (desborde)"], ("#7f7f7f", "x"))
        self.assertEqual(intervalos, {d: c for d, (c, _) in puntos.items()})
        self.assertIsNotNone(leyenda, "el bosque no tiene leyenda")
        for d in self.DECISIONES:
            self.assertEqual(leyenda[d], puntos[d], d)
        self.assertIn("±δ", leyenda)

    def test_la_leyenda_del_bosque_nombra_las_cinco_etiquetas_aunque_falten(self):
        filas = [self.fila_primaria("inconcluso", 0.4, "km8-hgs+cal"), self.fila_primaria("mejora", -2.0, "db8-hgs+cal")]
        puntos, _, leyenda = self.bosque(filas)
        self.assertEqual(set(puntos), {"inconcluso", "mejora"})
        self.assertIsNotNone(leyenda, "el bosque no tiene leyenda")
        self.assertEqual([t for t in leyenda if t != "±δ"], list(self.DECISIONES))
        self.assertEqual(len(set(leyenda.values())), len(leyenda))


class FamiliaIncompleta(unittest.TestCase):
    def test_plan_sin_un_brazo_primario_falla(self):
        with tempfile.TemporaryDirectory() as tmp:
            instancias, plan = _escribir_olist_dos_estratos(Path(tmp) / "c", incluir_db8=False)
            with self.assertRaises(av.FamiliaPrimariaIncompleta):
                av.analizar([Path(tmp) / "c"], None, Path(tmp) / "s", resolver=lambda n: instancias[n],
                            remuestreos=50, remuestreos_sens=20, con_figuras=False)

    def test_contraste_declarado_que_no_se_puede_calcular_detiene_el_analisis(self):
        with tempfile.TemporaryDirectory() as tmp:
            instancias, plan = _escribir_olist_dos_estratos(Path(tmp) / "c")
            plan["familia_primaria"] = [{"estrato": "sp-100", "tratamiento": "km8-hgs+cal", "control": "hgs+cal"},
                                        {"estrato": "sp-200", "tratamiento": "km8-hgs+cal", "control": "hgs+cal"}]
            (Path(tmp) / "c" / "PLAN_V3.json").write_text(json.dumps(plan), encoding="utf-8")
            with self.assertRaises(av.FamiliaPrimariaIncompleta):
                av.analizar([Path(tmp) / "c"], None, Path(tmp) / "s", resolver=lambda n: instancias[n],
                            remuestreos=50, remuestreos_sens=20, con_figuras=False)

    def test_la_familia_declarada_en_el_plan_manda(self):
        plan = {"banco": "olist", "brazos": H_ARMS + A_ARMS, "instancias": ["olist-sp-100-test-000"],
                "familia_primaria": [{"estrato": "sp-100", "tratamiento": "km8-hgs+cal", "control": "hgs+cal"}]}
        self.assertEqual(av.familia_declarada(plan, plan["brazos"]), {("sp-100", "km8-hgs+cal", "hgs+cal")})
        plan.pop("familia_primaria")
        self.assertEqual(len(av.familia_declarada(plan, plan["brazos"])), 8)
        plan["instancias"].append("olist-sp-500-test-000")
        self.assertEqual(len(av.familia_declarada(plan, plan["brazos"])), 16)


class NivelPrincipal(unittest.TestCase):
    """F1: el nivel principal de HGS en Olist sale de la familia declarada y, sin ella, de los sembrados."""

    FAM_20 = [{"estrato": "sp-100", "tratamiento": "km8-hgs", "control": "hgs"},
              {"estrato": "sp-100", "tratamiento": "km1-acs", "control": "acs"}]
    FAM_CAL = [{"estrato": "sp-100", "tratamiento": "km8-hgs+cal", "control": "hgs+cal"}]

    def plan(self, brazos, familia=None):
        plan = {"banco": "olist", "brazos": list(brazos), "instancias": ["olist-sp-100-test-000"]}
        if familia is not None:
            plan["familia_primaria"] = familia
        return plan

    def test_el_nivel_sale_de_la_familia_declarada_y_de_los_sembrados(self):
        self.assertEqual(av.nivel_penalizacion(self.plan(OLIST_VEINTE, self.FAM_20)), "20")
        self.assertEqual(av.nivel_penalizacion(self.plan(OLIST_CALIBRADA, self.FAM_CAL)), "calibrada")
        mezcla = [{"estrato": "sp-100", "tratamiento": "km8-hgs+cal", "control": "hgs"}]
        with self.assertRaises(av.FamiliaPrimariaIncompleta):
            av.nivel_penalizacion(self.plan(OLIST_VEINTE + ["km8-hgs+cal"], mezcla))
        with self.assertRaises(av.FamiliaPrimariaIncompleta):       # la familia contradice a los sembrados
            av.nivel_penalizacion(self.plan(OLIST_VEINTE, self.FAM_CAL))
        # Sin familia, o con una familia sin HGS: el nivel de los sembrados; con los dos niveles, el calibrado.
        self.assertEqual(av.nivel_penalizacion(self.plan(OLIST_VEINTE)), "20")
        self.assertEqual(av.nivel_penalizacion(self.plan(OLIST_CALIBRADA)), "calibrada")
        self.assertEqual(av.nivel_penalizacion(self.plan(OLIST_VEINTE + ["km8-hgs+cal"])), "calibrada")
        self.assertEqual(av.nivel_penalizacion(self.plan(OLIST_VEINTE, self.FAM_20[1:])), "20")
        self.assertEqual(av.nivel_de_brazos(["hgs", "acs"]), "20")
        self.assertEqual(av.nivel_de_brazos(["hgs", "hgs+cal", "acs"]), "calibrada")

    def test_nivel_olist_es_comun_a_los_planes(self):
        cvrplib = {"banco": "cvrplib", "brazos": ["hgs", "km8-hgs", "hgs+cal", "km8-hgs+cal"]}
        self.assertEqual(av.nivel_olist({"a": self.plan(OLIST_VEINTE), "b": cvrplib}), "20")
        self.assertIsNone(av.nivel_olist({"b": cvrplib}))
        with self.assertRaises(ValueError):
            av.nivel_olist({"a": self.plan(OLIST_VEINTE), "c": self.plan(OLIST_CALIBRADA)})

    def test_calcular_contrastes_usa_el_nivel_explicito(self):
        brazos = ["hgs", "km8-hgs", "db8-hgs", "rc8-hgs", "hgs+cal", "km8-hgs+cal"]
        corridas = [corrida_g("olist", "sp-100", f"i{i}", 1, b, [(0.1, 1.0 + i)]) for i in range(6) for b in brazos]

        def primarios(**kw):
            filas = _contrastes(corridas, "olist", brazos, [6.0], **kw)
            return {(f["tratamiento"], f["control"]) for f in filas if f["familia"] == "primaria" and f["variante"] == 0}

        self.assertEqual(primarios(niveles={"olist": "20"}),
                         {("km8-hgs", "hgs"), ("db8-hgs", "hgs"), ("km8-hgs", "rc8-hgs"), ("db8-hgs", "rc8-hgs")})
        self.assertEqual(primarios(), {("km8-hgs+cal", "hgs+cal")})      # sin nivel: el calibrado, sin mezclar


class Compuertas(unittest.TestCase):
    def test_plan_con_iteraciones_se_rechaza(self):
        with tempfile.TemporaryDirectory() as tmp:
            inst = instancia("X-n5-k2")
            escribir_campana(Path(tmp) / "c", "cvrplib", [inst], ["hgs"], [201], [2, 8, 20],
                             lambda i, b, r, k: fila(i, b, r, [(1.0, BUENAS)]))
            plan = json.loads((Path(tmp) / "c" / "PLAN_V3.json").read_text(encoding="utf-8"))
            plan["iteraciones"] = 5
            (Path(tmp) / "c" / "PLAN_V3.json").write_text(json.dumps(plan), encoding="utf-8")
            with self.assertRaises(ValueError):
                av.analizar([Path(tmp) / "c"], None, Path(tmp) / "s", resolver=lambda n: inst, con_figuras=False)

    def test_error_inesperado_del_resolvedor_no_se_traga(self):
        with tempfile.TemporaryDirectory() as tmp:
            inst = instancia("X-n5-k2")
            escribir_campana(Path(tmp) / "c", "cvrplib", [inst], ["hgs"], [201], [2, 8, 20],
                             lambda i, b, r, k: fila(i, b, r, [(1.0, BUENAS)]))

            def malo(nombre):
                raise RuntimeError("disco roto")

            with self.assertRaises(RuntimeError):
                av.cargar_campanas([Path(tmp) / "c"], resolver=malo)

            def ausente(nombre):
                raise KeyError(nombre)

            corridas, _, _ = av.cargar_campanas([Path(tmp) / "c"], resolver=ausente)
            self.assertEqual(corridas[0].motivo, "instancia_no_disponible")


class FormatoRealDelEjecutor(unittest.TestCase):
    """C1: el análisis corre sobre la salida que publica campana_v3.ejecutar."""

    @classmethod
    def setUpClass(cls):
        import campana_v3
        from test_campana_v3 import crear_npz, config_olist
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        npz = crear_npz(cls.tmp.name)
        config = Path(cls.tmp.name) / "c.json"
        config.write_text(json.dumps(config_olist(npz, ids="0-1")), encoding="utf-8")
        cls.root = Path(cls.tmp.name) / "camp"
        campana_v3.preparar("olist", cls.root, config)
        campana_v3.ejecutar(cls.root, verificar_codigo=False, sondeo_s=0.1)

    def test_las_diez_corridas_son_validas_incluida_clarke_wright(self):
        res = av.analizar([self.root], None, Path(self.tmp.name) / "salida", remuestreos=50, remuestreos_sens=20,
                          con_figuras=False, permitir_iteraciones=True)
        corridas = res["corridas"]
        self.assertEqual(len(corridas), 10)
        self.assertTrue(all(c.valida for c in corridas), [c.motivo for c in corridas if not c.valida])
        cw = [c for c in corridas if c.metodo.startswith("clarke")]
        self.assertEqual(len(cw), 2)
        self.assertTrue(all(c.replica >= 100000 for c in cw))


# ---------------------------------------------------------------------------
# Revisión 3.5: aritmética de 32 bits en el análisis (protocolo 11.2.8 a 11.2.10; sección 4 de su especificación)
# ---------------------------------------------------------------------------

class LecturasCertificadas(unittest.TestCase):
    def test_lecturas_certificadas_y_afectadas(self):
        # Prueba 28: un evento a 12 s no afecta 1 ni 6 s y sí 20 s; HGS-tiempo usa el t_cert de HGS-def; cada banda
        # se certifica con su propio instante.
        d = corrida_g("olist", "sp-100", "i0", 1, "hgs", [(0.5, 9.0), (3.0, 4.0), (15.0, 1.0)], t_cert=12.0)
        s = corrida_g("olist", "sp-100", "i0", 1, "km8-hgs", [(0.5, 8.0), (14.0, 0.5)], t_sem=0.3, t_cert=6.1)
        d1 = corrida_g("olist", "sp-100", "i1", 1, "hgs", [(0.5, 9.0), (3.0, 4.0), (15.0, 1.0)])
        s1 = corrida_g("olist", "sp-100", "i1", 1, "km8-hgs", [(0.5, 8.0), (14.0, 0.5)], t_sem=0.3, t_cert=2.0)
        afectadas = {}
        puntos = av.construir_puntos([d, s, d1, s1], {"olist": [1.0, 6.0, 20.0]}, presupuestos={"olist": 20.0},
                                     afectadas=afectadas)
        k, k1 = ("i0", 1), ("i1", 1)

        def clave(brazo, t, v=0):
            return ("olist", "sp-100", brazo, t, v)

        for t, esperado in ((1.0, 9.0), (6.0, 4.0)):
            for v in (0, -1, 1):
                self.assertEqual(puntos[clave("hgs", t, v)][k][0], esperado)
        for v in (0, -1, 1):
            self.assertNotIn(k, puntos.get(clave("hgs", 20.0, v), {}))
            self.assertEqual(afectadas[clave("hgs", 20.0, v)][k], {"observada": 1.0, "cota_superior": 4.0})
        # KM8 con t_cert 6,1: 6 s y su banda de -0,2 s certificadas; la de +0,2 s (6,2 s), afectada.
        self.assertEqual((puntos[clave("km8-hgs", 6.0)][k][0], puntos[clave("km8-hgs", 6.0, -1)][k][0]), (8.0, 8.0))
        self.assertNotIn(clave("km8-hgs", 6.0, 1), puntos)               # ninguna lectura certificada en esa banda
        self.assertEqual(afectadas[clave("km8-hgs", 6.0, 1)][k], {"observada": 8.0, "cota_superior": 8.0})
        self.assertEqual(afectadas[clave("km8-hgs", 20.0)][k], {"observada": 0.5, "cota_superior": 8.0})
        # HGS-tiempo[KM8]: HGS-def en t - t_sem, con el t_cert de HGS-def (12 s), no con el de KM8.
        self.assertEqual(puntos[clave("tiempo[km8-hgs]", 6.0, 1)][k][0], 4.0)      # 6,2 - 0,3 = 5,9 <= 12
        self.assertNotIn(k, puntos[clave("tiempo[km8-hgs]", 20.0)])
        self.assertEqual(afectadas[clave("tiempo[km8-hgs]", 20.0)][k], {"observada": 1.0, "cota_superior": 4.0})
        for t in (1.0, 6.0, 20.0):                       # i1: HGS-def sin evento, KM8 con t_cert 2 s
            self.assertIn(k1, puntos[clave("tiempo[km8-hgs]", t)])
        self.assertNotIn(k1, puntos[clave("km8-hgs", 6.0)])
        # Sin `afectadas`, las lecturas afectadas simplemente no están, y sin eventos todo queda como antes.
        sin = av.construir_puntos([d, s, d1, s1], {"olist": [1.0, 6.0, 20.0]}, presupuestos={"olist": 20.0})
        self.assertEqual(dict(sin), dict(puntos))
        for c in (d, s, s1):
            c.t_cert = None
        limpio, vacias = av.construir_puntos([d, s, d1, s1], {"olist": [6.0, 20.0]}, afectadas={}), {}
        self.assertEqual(limpio[clave("hgs", 20.0)][k][0], 1.0)
        self.assertEqual(av.construir_puntos([d, s, d1, s1], {"olist": [6.0, 20.0]}, afectadas=vacias), limpio)
        self.assertEqual(vacias, {})


class ParesAfectados32b(unittest.TestCase):
    @staticmethod
    def campana(t_cert, n=20, brazos=(("hgs", 3.0), ("km8-hgs", 1.0), ("rs8-hgs", 2.0))):
        """n instancias de SP-100 con HGS-def, KM8 y RS8; ``t_cert(i, brazo)`` da el instante certificado."""
        corridas = []
        for i in range(n):
            for b, g in brazos:
                corridas.append(corrida_g("olist", "sp-100", f"i{i:03d}", 1, b, [(0.1, g + 0.01 * i)], t_sem=0.2,
                                          t_cert=t_cert(i, b)))
        return corridas

    def test_afectados_no_detienen_y_se_cuentan(self):
        # Prueba 29: 10 % de pares afectados en un contraste de RS8 y en uno de HGS-def no lanzan ParesIncompletos.
        def t_cert(i, b):
            return 4.0 if (b == "rs8-hgs" and i < 2) or (b == "hgs" and i in (5, 6)) else None
        filas = _contrastes(self.campana(t_cert), "olist", ["hgs", "km8-hgs", "rs8-hgs"], [6.0])
        columnas = ("n", "pares_afectados_32b", "afectados_trat_32b", "afectados_ctrl_32b", "afectados_ambos_32b",
                    "pares_faltantes")
        esperado = {("km8-hgs", "rs8-hgs"): (18, 2, 0, 2, 0, 0), ("km8-hgs", "hgs"): (18, 2, 0, 2, 0, 0),
                    ("rs8-hgs", "hgs"): (16, 4, 2, 2, 0, 0), ("rs8-hgs", "tiempo[rs8-hgs]"): (16, 4, 2, 2, 0, 0),
                    ("km8-hgs", "tiempo[km8-hgs]"): (18, 2, 0, 2, 0, 0)}
        for (trat, ctrl), valores in esperado.items():
            with self.subTest(par=(trat, ctrl)):
                f = fila_de(filas, trat, ctrl, 6.0)
                self.assertEqual(tuple(f[c] for c in columnas), valores)
                self.assertAlmostEqual(f["prop_afectados_32b"], valores[1] / 20)
        self.assertEqual(fila_de(filas, "km8-hgs", "hgs", 6.0)["familia"], "primaria")
        # Sin eventos las columnas nuevas valen 0.
        limpias = _contrastes(self.campana(lambda i, b: None), "olist", ["hgs", "km8-hgs", "rs8-hgs"], [6.0])
        for f in limpias:
            if f["metrica"].startswith("gap@"):
                self.assertEqual((f["pares_afectados_32b"], f["prop_afectados_32b"]), (0, 0.0))
                self.assertIsNone(f["robusta_32b"])

    def test_integridad_sigue_deteniendo(self):
        # Prueba 30: en 128 pares, 3 afectados y 7 faltantes por integridad detienen el análisis, y 3 y 6 no; el
        # mensaje lista los pares faltantes con su causa. (test_faltantes_sobre_5_por_ciento_detienen_el_analisis
        # sigue pasando sin cambios.)
        def corridas(faltan):
            cs = []
            for i in range(128):
                cs.append(corrida_g("olist", "sp-100", f"i{i:03d}", 1, "hgs", [(0.1, 3.0)]))
                invalida = 3 <= i < 3 + faltan
                cs.append(corrida_g("olist", "sp-100", f"i{i:03d}", 1, "km8-hgs", [(0.1, 1.0)], valida=not invalida,
                                    motivo="evento_0_capacidad" if invalida else "", t_cert=4.0 if i < 3 else None))
            return cs

        with self.assertRaises(av.ParesIncompletos) as error:
            _contrastes(corridas(7), "olist", ["hgs", "km8-hgs"], [6.0])
        texto = str(error.exception)
        self.assertTrue(texto.startswith("olist sp-100 km8-hgs vs hgs a 6 s: faltan 7 de 128 pares (5.5 %, umbral 5 %)"),
                        texto)
        self.assertIn("i003/1 (km8-hgs: evento_0_capacidad)", texto)
        f = fila_de(_contrastes(corridas(6), "olist", ["hgs", "km8-hgs"], [6.0]), "km8-hgs", "hgs", 6.0)
        self.assertEqual((f["pares_faltantes"], f["pares_afectados_32b"], f["n"]), (6, 3, 119))
        # Causas: bloque sin publicar (ninguna fila de esa instancia y réplica) y fila ausente de un brazo.
        cs = [c for c in corridas(0) if not (c.instancia == "i010" or (c.instancia == "i011" and c.metodo == "hgs"))]
        planificados = {("olist", "sp-100"): {(f"i{i:03d}", 1): {"hgs", "km8-hgs"} for i in range(128)}}
        with self.assertRaises(av.ParesIncompletos) as error:
            _contrastes(cs, "olist", ["hgs", "km8-hgs"], [6.0], planificados=planificados, umbral_faltantes=0.0)
        self.assertIn("i010/1 (bloque sin publicar)", str(error.exception))
        self.assertIn("i011/1 (fila ausente de hgs)", str(error.exception))


class Cotas32b(unittest.TestCase):
    DC = {("a", 1): (2.0, 2), ("b", 1): (None, None), ("c", 1): (4.0, 2), ("d", 1): (6.0, 2)}
    DT = {("a", 1): (1.0, 2), ("b", 1): (3.0, 2), ("c", 1): (5.0, 2), ("e", 1): (1.5, 2)}
    AC = {("e", 1): {"observada": 2.5, "cota_superior": None}}
    AT = {("d", 1): {"observada": 0.5, "cota_superior": 7.0}}

    @staticmethod
    def diferencias(vc, vt, tope):
        uc, ut = av.unidades_por_instancia(vc, tope), av.unidades_por_instancia(vt, tope)
        return {i: ut[i][0] - uc[i][0] for i in ut}

    def test_cotas_s1_s2_con_tope_fijo_y_monotonia(self):
        # Prueba 31. Tope fijo: el máximo de las lecturas certificadas (6) y de las cotas superiores factibles (7).
        esperado = {"S1": {"a": -1.0, "b": -104.0, "c": 1.0, "d": -106.0, "e": -105.5},
                    "S2": {"a": -1.0, "b": -104.0, "c": 1.0, "d": 1.0, "e": 101.5}}
        for escenario in ("S1", "S2"):
            with self.subTest(escenario=escenario):
                vc, vt, tope = av.datos_cotas_32b(self.DC, self.DT, self.AC, self.AT, escenario)
                self.assertEqual(tope, 7.0)
                self.assertEqual(set(vc), {("a", 1), ("b", 1), ("c", 1), ("d", 1), ("e", 1)})
                self.assertEqual(self.diferencias(vc, vt, tope), esperado[escenario])
        # Monotonía: con el tope fijo, mover una lectura afectada dentro de sus cotas solo cambia la diferencia de su
        # par, en el sentido del cambio.
        vc, vt, tope = av.datos_cotas_32b(self.DC, self.DT, self.AC, self.AT, "S1")
        base = self.diferencias(vc, vt, tope)
        previo = base["d"]
        for valor in (-50.0, 0.0, 0.5, 7.0):
            d2 = self.diferencias(vc, {**vt, ("d", 1): (valor, None)}, tope)
            self.assertEqual({i: x for i, x in d2.items() if i != "d"}, {i: x for i, x in base.items() if i != "d"})
            self.assertGreater(d2["d"], previo)
            previo = d2["d"]
        previo = base["e"]
        for valor in (7.0, 2.5, 0.0, -100.0):           # bajar el control afectado sube la diferencia
            d2 = self.diferencias({**vc, ("e", 1): (valor, None)}, vt, tope)
            self.assertEqual({i: x for i, x in d2.items() if i != "e"}, {i: x for i, x in base.items() if i != "e"})
            self.assertGreater(d2["e"], previo)
            previo = d2["e"]

    def test_regla_de_decision_con_afectados(self):
        # Prueba 32: hasta 5 %, robusta (rótulo) y no robusta (rótulo); más de 5 %, robusta (se mantiene) y no robusta
        # (sin decisión (desborde)).
        for prop, principal, s1, s2, robusta, retenido in (
                (0.05, "mejora", "mejora", "mejora", True, False), (0.05, "mejora", "mejora", "inconcluso", False, False),
                (0.10, "mejora", "mejora", "mejora", True, False), (0.10, "mejora", "inconcluso", "mejora", False, True),
                (0.30, "inconcluso", "inconcluso", "inconcluso", True, False)):
            with self.subTest(prop=prop, s1=s1, s2=s2):
                self.assertEqual(av.regla_32b(principal, s1, s2, prop), {"robusta_32b": robusta, "retenido": retenido})

        def contraste(afectados, ctrl_g, trat_g, trat_cota):
            # 40 instancias de SP-100, km1-hgs frente a HGS-def (secundario H1); en las `afectados` primeras, la lectura
            # de 6 s de km1-hgs está afectada (t_cert 3 s) y su incumbente en t_cert tiene brecha `trat_cota`.
            corridas = []
            for i in range(40):
                corridas.append(corrida_g("olist", "sp-100", f"i{i:03d}", 1, "hgs", [(0.1, ctrl_g)]))
                eventos = [(0.1, trat_cota), (4.0, trat_g)] if i < afectados else [(0.1, trat_g)]
                corridas.append(corrida_g("olist", "sp-100", f"i{i:03d}", 1, "km1-hgs", eventos,
                                          t_cert=3.0 if i < afectados else None))
            sens = []
            filas = _contrastes(corridas, "olist", ["hgs", "km1-hgs"], [6.0], sensibilidades=sens)
            return fila_de(filas, "km1-hgs", "hgs", 6.0), sens

        f, _ = contraste(2, 5.0, 2.0, 5.0)              # 5 %: robusta
        self.assertEqual((f["decision"], f["robusta_32b"], f["etiqueta"]), ("mejora", True, "mejora (robusta a 32 bits)"))
        f, _ = contraste(4, 5.0, 2.0, 5.0)              # 10 %: robusta, la etiqueta se mantiene
        self.assertEqual((f["decision"], f["robusta_32b"], f["etiqueta"]), ("mejora", True, "mejora (robusta a 32 bits)"))
        f, sens = contraste(12, 3.0, 3.0, 50.0)         # 30 %: no robusta, sin decisión
        self.assertEqual((f["decision_s1_32b"], f["decision_s2_32b"]), ("inconcluso", "inconcluso"))
        self.assertEqual((f["decision"], f["robusta_32b"], f["etiqueta"]),
                         ("sin decisión (desborde)", False, "sin decisión (desborde) (no robusta a 32 bits)"))
        self.assertIsNotNone(f["hl"])                    # se publican la estimación, el intervalo y el p sin ajuste
        self.assertIsNotNone(f["p_wilcoxon"])
        principal = [r for r in sens if r["escenario"] == "principal"][0]
        self.assertEqual((principal["decision"], principal["decision_final"]),
                         ("sin efecto práctico", "sin decisión (desborde)"))
        self.assertEqual({r["escenario"] for r in sens}, {"principal", "S1", "S2", "S3", "S4"})   # sin activaciones

    def test_primario_sin_decision_p1_y_m_declarado(self):
        # Prueba 33: Holm hecho a mano con m = 16 y p = 1 en el retenido; ningún otro primario recibe un p ajustado
        # menor que si el retenido no existiera; para H1 no cuenta como mejora.
        ps = [0.0001, 0.0004, 0.002, 0.003, 0.004, 0.006, 0.01, 0.02, 0.03, 0.2, 0.3, 0.5, 0.6, 0.7, 0.8, 0.0002]
        filas = [fila_primaria_sintetica(k, p) for k, p in enumerate(ps)]
        retenido = ("olist", "sp-500", "gap@6", "t15", "c")
        av._aplicar_holm_y_decisiones(filas, m_declarado=16, retenidos={retenido})
        mano = _holm_independiente([*ps[:15], 1.0])
        sin_el = _holm_independiente(ps[:15])
        for k, f in enumerate(filas):
            self.assertEqual(f["m_familia"], 16)
            if k == 15:
                self.assertEqual((f["decision"], f["etiqueta"], f["p_holm"]),
                                 ("sin decisión (desborde)", "sin decisión (desborde)", None))
                self.assertNotEqual(f["decision"], "mejora")
                self.assertEqual((f["significativo"], f["equivalente"]), (None, None))
            else:
                self.assertAlmostEqual(f["p_holm"], mano[k], places=12)
                self.assertGreaterEqual(f["p_holm"], sin_el[k])
        # Sin retenidos y con la familia completa, el resultado es el de siempre (Holm sobre los 16).
        filas = [fila_primaria_sintetica(k, p) for k, p in enumerate(ps)]
        av._aplicar_holm_y_decisiones(filas, m_declarado=16)
        for f, h in zip(filas, _holm_independiente(ps)):
            self.assertAlmostEqual(f["p_holm"], h, places=12)

    def test_m_declarado_con_primario_sin_datos(self):
        # Prueba 34: un primario sin datos sigue en la familia con p = 1 y m es el declarado.
        ps = [0.001, 0.002, None, 0.04]
        filas = [fila_primaria_sintetica(k, p) for k, p in enumerate(ps)]
        av._aplicar_holm_y_decisiones(filas, m_declarado=4)
        mano = _holm_independiente([0.001, 0.002, 1.0, 0.04])
        self.assertEqual([f["m_familia"] for f in filas], [4, 4, 4, 4])
        self.assertEqual((filas[2]["decision"], filas[2]["p_holm"]), ("sin datos", None))
        for k in (0, 1, 3):
            self.assertAlmostEqual(filas[k]["p_holm"], mano[k], places=12)
        # Antes, m era el número de primarios con datos (3); ahora el declarado aunque falten datos.
        corridas = [corrida_g("olist", "sp-100", f"i{i}", 1, b, [(0.1, 1.0 + i)] if b == "hgs" else [(0.1, 0.5 + i)],
                              valida=b != "db8-hgs") for i in range(10) for b in ("hgs", "km8-hgs", "db8-hgs")]
        familia = {("sp-100", "km8-hgs", "hgs"), ("sp-100", "db8-hgs", "hgs")}
        filas = _contrastes(corridas, "olist", ["hgs", "km8-hgs", "db8-hgs"], [6.0], familia=familia,
                            umbral_faltantes=1.0, niveles={"olist": "20"})
        prim = {f["tratamiento"]: f for f in filas if f["familia"] == "primaria" and f["variante"] == 0}
        self.assertEqual((prim["db8-hgs"]["decision"], prim["db8-hgs"]["m_familia"]), ("sin datos", 2))
        self.assertEqual(prim["km8-hgs"]["m_familia"], 2)
        self.assertAlmostEqual(prim["km8-hgs"]["p_holm"], min(1.0, 2 * prim["km8-hgs"]["p_wilcoxon"]))


def fila_primaria_sintetica(k, p, estrato=None):
    """Fila de un contraste primario hecho a mano, con p de Wilcoxon `p` y un intervalo que daría "mejora"."""
    return {"banco": "olist", "estrato": estrato or ("sp-100" if k < 8 else "sp-500"), "metrica": "gap@6", "t": 6.0,
            "variante": 0, "tratamiento": f"t{k}", "control": "c", "familia": "primaria", "hipotesis": "H1",
            "delta": 0.5, "p_wilcoxon": p, "ic_hl_lo": -3.0, "ic_hl_hi": -1.0, "p_tost": 0.9, "p_tost_inf": 0.001}


class Escenarios32b(unittest.TestCase):
    @staticmethod
    def escenarios(sens, trat="km8-hgs", ctrl="hgs", t=None):
        return {r["escenario"]: r for r in sens if (r["tratamiento"], r["control"]) == (trat, ctrl)
                and (t is None or r["t"] == t)}

    def test_escenarios_s3_s4_s5(self):
        # Prueba 35. CVRPLIB con réplicas: KM8 de X-n0 con t_cert 1 s (afectado a 2 y 8 s); HGS-def de X-n1 réplica
        # 201 con t_cert 15 s (certificado a 2 y 8 s, pero S4 lo quita); KM8 de X-n2 réplica 202 con una activación a
        # 1,5 s (S5 cuenta sus lecturas posteriores como afectadas).
        corridas = []
        for i in range(12):
            for r in (201, 202):
                corridas.append(corrida_g("cvrplib", "X", f"X-n{i}", r, "hgs", [(0.1, 3.0)],
                                          t_cert=15.0 if (i, r) == (1, 201) else None))
                corridas.append(corrida_g("cvrplib", "X", f"X-n{i}", r, "km8-hgs",
                                          [(0.1, 5.0), (1.2, 0.5)] if i == 0 else [(0.1, 1.0)],
                                          t_cert=1.0 if i == 0 else None,
                                          t_activacion=1.5 if (i, r) == (2, 202) else None))
        sens = []
        filas = _contrastes(corridas, "cvrplib", ["hgs", "km8-hgs"], [2.0, 8.0], sensibilidades=sens)
        for t in (2.0, 8.0):
            with self.subTest(t=t):
                e = self.escenarios(sens, t=t)
                self.assertEqual(set(e), {"principal", "S1", "S2", "S3", "S4", "S5"})
                self.assertEqual({k: (x["n_pares"], x["n"]) for k, x in e.items()},
                                 {"principal": (22, 11), "S1": (24, 12), "S2": (24, 12), "S3": (24, 12),
                                  "S4": (21, 11), "S5": (21, 11)})
                f = fila_de(filas, "km8-hgs", "hgs", t)
                for k in ("S1", "S2", "S3", "S4", "S5"):
                    self.assertEqual(f[f"decision_{k.lower()}_32b"], e[k]["decision"])
        # Olist: S3 toma la lectura observada; S1 y S2, las cotas (-100 y la brecha en t_cert).
        corridas = []
        for i in range(10):
            corridas.append(corrida_g("olist", "sp-100", f"i{i}", 1, "hgs", [(0.1, 3.0)],
                                      t_cert=10.0 if i == 1 else None))
            corridas.append(corrida_g("olist", "sp-100", f"i{i}", 1, "km8-hgs",
                                      [(0.1, 5.0), (4.0, 0.5)] if i == 0 else [(0.1, 1.0)],
                                      t_cert=2.0 if i == 0 else None, t_activacion=3.0 if i == 2 else None))
        sens = []
        _contrastes(corridas, "olist", ["hgs", "km8-hgs"], [6.0], sensibilidades=sens)
        e = self.escenarios(sens)
        self.assertEqual({k: x["n_pares"] for k, x in e.items()},
                         {"principal": 9, "S1": 10, "S2": 10, "S3": 10, "S4": 8, "S5": 8})
        for k, media in (("principal", -2.0), ("S1", -12.1), ("S2", -1.6), ("S3", -2.05)):
            self.assertAlmostEqual(e[k]["dif_media"], media, msg=k)
        self.assertEqual(e["principal"]["familia"], "primaria")
        # Sin activaciones en ninguna corrida, S5 no se calcula.
        for c in corridas:
            c.t_activacion = None
        sens = []
        _contrastes(corridas, "olist", ["hgs", "km8-hgs"], [6.0], sensibilidades=sens)
        self.assertNotIn("S5", self.escenarios(sens))


class OtrasMedidas32b(unittest.TestCase):
    def test_integral_tiempo_y_factibilidad_con_t_cert(self):
        # Prueba 36. PI(T) usa la corrida si t_cert >= T; el tiempo hasta objetivo, si lo alcanzó a más tardar en t_cert;
        # si no, el par se excluye y se cuenta. La factibilidad usa lecturas certificadas y cuenta las afectadas.
        corridas = []
        for i in range(10):
            corridas.append(corrida_g("olist", "sp-100", f"i{i}", 1, "hgs", [(0.5, 3.0), (4.0, 0.8), (9.0, 0.4)],
                                      t_cert={1: 10.0, 2: 3.0}.get(i)))
            corridas.append(corrida_g("olist", "sp-100", f"i{i}", 1, "km8-hgs", [(0.3, 2.0), (2.0, 0.9), (7.0, 0.3)],
                                      t_cert=5.0 if i == 0 else None))
        filas = av._contrastes_integral_ttt(corridas, {"olist": ["hgs", "km8-hgs"]}, 20, {"olist": 20.0})
        for metrica, n, afectados in (("PI@6", 8, 2), ("PI@20", 7, 3), ("TTT@1", 9, 1), ("TTT@0.5", 8, 2)):
            with self.subTest(metrica=metrica):
                f = fila_de(filas, "km8-hgs", "hgs", None, metrica=metrica)
                self.assertEqual((f["n"], f["pares_afectados_32b"]), (n, afectados))
        afectadas = {}
        puntos = av.construir_puntos(corridas, {"olist": [6.0, 20.0]}, afectadas=afectadas)
        tasas = {(f["brazo"], f["t"]): f for f in av.tasas_factibilidad(puntos, afectadas)}
        self.assertEqual({k: (f["n_corridas"], f["n_afectadas_32b"]) for k, f in tasas.items()
                          if not k[0].startswith("tiempo")},
                         {("hgs", 6.0): (9, 1), ("hgs", 20.0): (8, 2), ("km8-hgs", 6.0): (9, 1),
                          ("km8-hgs", 20.0): (9, 1)})
        por = {(f["instancia"], f["brazo"]): f for f in av.filas_corridas(corridas, {"olist": [6.0, 20.0]})}
        km8 = por[("i0", "km8-hgs")]
        self.assertEqual((km8["PI@6"], km8["PI@20"], km8["TTT@1"], km8["TTT@0.5"]), (None, None, 2.0, None))
        self.assertEqual((km8["t_cert_32b"], km8["certificada_por_cotas"]), (5.0, None))
        hgs = por[("i1", "hgs")]
        self.assertIsNotNone(hgs["PI@6"])
        self.assertIsNone(hgs["PI@20"])
        self.assertEqual((hgs["TTT@1"], hgs["TTT@0.5"]), (4.0, 9.0))
        self.assertAlmostEqual(por[("i3", "hgs")]["PI@20"], av.integral_primal([0.5, 4.0, 9.0], [3.0, 0.8, 0.4], 20.0))


def leer_csv(ruta):
    with open(ruta, encoding="utf-8", newline="") as f:
        lector = csv.DictReader(f)
        return lector.fieldnames, list(lector)


def eventos_de_prueba(f, est, i, brazo):
    """Eventos y activaciones de la campaña de Salidas32b (nivel 20 con RS8): SREX en RS8 de SP-500 id 0 (t_cert 15 s,
    solo afecta 20 s), población en KM8 de SP-100 id 1 (t_cert 4 s: afecta la familia primaria a 6 s), R1 en DB8 de
    SP-100 id 2 y R2 en ACS-KM1 de SP-100 id 3 (sin evento)."""
    if (est, i, brazo) == ("sp-500", 0, "rs8-hgs"):
        con_evento_srex(f, 15.0)
    elif (est, i, brazo) == ("sp-100", 1, "km8-hgs"):
        con_evento_poblacion(f, 4.0)
    elif (est, i, brazo) == ("sp-100", 2, "db8-hgs"):
        con_activacion(f, "r1", 0.5)
    elif (est, i, brazo) == ("sp-100", 3, "km1-acs"):
        con_activacion(f, "r2", 0.2)


class Salidas32b(unittest.TestCase):
    """Prueba 37: eventos_32b.csv, margenes_32b.csv y sensibilidad_32b.csv con sus encabezados, la sección del informe
    (con la frase exacta sin eventos), las columnas nuevas de los contrastes y las curvas sin las corridas con evento."""

    @classmethod
    def setUpClass(cls):
        import matplotlib
        matplotlib.use("Agg")
        from matplotlib.axes import Axes
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        tmp = Path(cls.tmp.name)
        cls.instancias, cls.plan = _escribir_olist_dos_estratos(tmp / "c", nivel="20", con_familia=True, con_rs8=True,
                                                                mutar=eventos_de_prueba)
        etiquetas, original = [], Axes.plot

        def espia(ax, *args, **kwargs):
            if kwargs.get("label"):
                etiquetas.append(kwargs["label"])
            return original(ax, *args, **kwargs)

        with mock.patch.object(Axes, "plot", espia):
            cls.res = av.analizar([tmp / "c"], None, tmp / "s", resolver=lambda n: cls.instancias[n],
                                  remuestreos=200, remuestreos_sens=50, con_figuras=True)
        cls.etiquetas = etiquetas
        cls.salida = tmp / "s"
        cls.informe = (tmp / "s" / "INFORME_V3.md").read_text(encoding="utf-8")
        cls.sin_tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.sin_tmp.cleanup)
        sin = Path(cls.sin_tmp.name)
        instancias, _ = _escribir_olist_dos_estratos(sin / "c")
        av.analizar([sin / "c"], None, sin / "s", resolver=lambda n: instancias[n], remuestreos=50, remuestreos_sens=20,
                    con_figuras=False)
        cls.salida_sin = sin / "s"

    def test_eventos_32b_csv(self):
        columnas, filas = leer_csv(self.salida / "eventos_32b.csv")
        self.assertEqual(columnas, av.COLUMNAS_EVENTOS_32B)
        self.assertEqual(columnas, ["banco", "estrato", "instancia", "replica", "brazo", "tipo", "n", "iteracion",
                                    "segundos", "t_cert", "origen_o_fase", "penalizacion_pedida",
                                    "penalizacion_aplicada", "distancia", "exceso", "q"])
        por = {(f["estrato"], f["brazo"], f["tipo"]): f for f in filas}
        self.assertEqual(set(por), {("sp-500", "rs8-hgs", "srex"), ("sp-100", "km8-hgs", "poblacion"),
                                    ("sp-100", "db8-hgs", "r1"), ("sp-100", "km1-acs", "r2")})
        srex = por[("sp-500", "rs8-hgs", "srex")]
        self.assertEqual((srex["instancia"], srex["n"], srex["iteracion"], srex["t_cert"], srex["penalizacion_aplicada"],
                          srex["distancia"], srex["exceso"], srex["q"]),
                         ("olist-sp-500-test-000", "2", "7", "15.0", "900", "10", "3", "1.01"))
        self.assertEqual((por[("sp-100", "km8-hgs", "poblacion")]["origen_o_fase"],
                          por[("sp-100", "db8-hgs", "r1")]["origen_o_fase"],
                          por[("sp-100", "km1-acs", "r2")]["origen_o_fase"]), ("nativa", "alta", "ga_normal"))
        r1 = por[("sp-100", "db8-hgs", "r1")]
        self.assertEqual((r1["penalizacion_pedida"], r1["penalizacion_aplicada"], r1["t_cert"]), ("990", "942", "0.5"))
        columnas, filas = leer_csv(self.salida_sin / "eventos_32b.csv")     # sin eventos: solo el encabezado
        self.assertEqual((columnas, filas), (av.COLUMNAS_EVENTOS_32B, []))

    def test_margenes_32b_csv(self):
        columnas, filas = leer_csv(self.salida / "margenes_32b.csv")
        self.assertEqual(columnas, ["banco", "estrato", "brazo", "n_corridas", "con_srex", "con_poblacion", "con_r1",
                                    "con_r2", "penalizacion_max", "penalizacion_max_p95", "penalizacion_pedida_max",
                                    "q_max_poblacion", "q_max_srex", "q_max_busqueda", "q_max_inyeccion_reforzada",
                                    "P_abs_min", "certificadas_por_cotas"])
        por = {(f["estrato"], f["brazo"]): f for f in filas}
        con_registro = {b for b in self.plan["brazos"] if av.necesita_registro_32b(b)}
        self.assertEqual(set(por), {(e, b) for e in ("sp-100", "sp-500") for b in con_registro})
        self.assertNotIn(("sp-100", "acs"), por)
        self.assertEqual((por[("sp-500", "rs8-hgs")]["n_corridas"], por[("sp-500", "rs8-hgs")]["con_srex"],
                          por[("sp-100", "km8-hgs")]["con_poblacion"], por[("sp-100", "db8-hgs")]["con_r1"],
                          por[("sp-100", "km1-acs")]["con_r2"]), ("12", "1", "1", "1", "1"))
        self.assertEqual(por[("sp-100", "hgs")]["certificadas_por_cotas"], "12")
        self.assertEqual(por[("sp-100", "hgs")]["P_abs_min"], str(REGISTRO_HGS["constantes"]["P_abs"]))
        self.assertEqual(por[("sp-500", "rs8-hgs")]["q_max_srex"], "1.01")
        _, filas = leer_csv(self.salida_sin / "margenes_32b.csv")
        self.assertTrue(filas)                                                  # la tabla se publica igual

    def test_sensibilidad_32b_csv_y_columnas_de_los_contrastes(self):
        columnas, filas = leer_csv(self.salida / "sensibilidad_32b.csv")
        for c in ("escenario", "n", "hl", "ic_hl_lo", "ic_hl_hi", "p_wilcoxon", "p_holm", "p_tost", "decision",
                  "robusta_32b", "decision_final"):
            self.assertIn(c, columnas)
        # La familia primaria tiene un par afectado (KM8 de SP-100 id 1 a 6 s): S1 a S5 en sus 16 contrastes (hay una
        # activación en DB8 de SP-100, así que S5 también).
        primarios = {(f["estrato"], f["tratamiento"], f["control"]) for f in filas if f["familia"] == "primaria"}
        self.assertEqual(len(primarios), 16)
        escenarios = {f["escenario"] for f in filas if f["familia"] == "primaria"}
        self.assertEqual(escenarios, {"principal", "S1", "S2", "S3", "S4", "S5"})
        prim = {(f["estrato"], f["tratamiento"], f["control"]): f for f in self.res["contrastes"]
                if f["familia"] == "primaria" and f["variante"] == 0}
        km8 = prim[("sp-100", "km8-hgs", "hgs")]
        self.assertEqual((km8["pares_afectados_32b"], km8["afectados_trat_32b"], km8["n"]), (1, 1, 11))
        self.assertEqual((km8["decision"], km8["robusta_32b"]), ("mejora", True))
        self.assertTrue(km8["etiqueta"].endswith(" (robusta a 32 bits)"), km8["etiqueta"])
        sin_afectar = prim[("sp-500", "km8-hgs", "hgs")]
        self.assertEqual(sin_afectar["pares_afectados_32b"], 0)
        self.assertFalse(sin_afectar["etiqueta"].endswith("32 bits)"))
        self.assertIsNotNone(sin_afectar["decision_s1_32b"])                   # acoplamiento de Holm
        # Un contraste secundario de RS8 a 20 s con un par afectado (1 de 12, más del 5 %).
        rs8 = [f for f in filas if f["familia"] == "secundaria" and f["estrato"] == "sp-500"
               and f["tratamiento"] == "km8-hgs" and f["control"] == "rs8-hgs" and f["metrica"] == "gap@20"]
        self.assertEqual({f["escenario"] for f in rs8}, {"principal", "S1", "S2", "S3", "S4"})
        i = av.COLUMNAS_CONTRASTE.index("robusta")
        self.assertEqual(av.COLUMNAS_CONTRASTE[i + 1:i + 12],
                         ["pares_afectados_32b", "afectados_trat_32b", "afectados_ctrl_32b", "afectados_ambos_32b",
                          "prop_afectados_32b", "robusta_32b", "decision_s1_32b", "decision_s2_32b", "decision_s3_32b",
                          "decision_s4_32b", "decision_s5_32b"])
        for nombre in ("contrastes_primarios.csv", "contrastes_secundarios.csv"):
            columnas, _ = leer_csv(self.salida / nombre)
            self.assertEqual(columnas, av.COLUMNAS_CONTRASTE)
        columnas, filas = leer_csv(self.salida_sin / "sensibilidad_32b.csv")   # sin eventos: solo el encabezado
        self.assertEqual((columnas, filas), (av.COLUMNAS_SENSIBILIDAD_32B, []))

    def test_informe_seccion_32b(self):
        self.assertIn("## 10. Aritmética de 32 bits (revisión 3.5)", self.informe)
        seccion = self.informe.split("## 10. Aritmética de 32 bits", 1)[1].split("\n## ", 1)[0]
        self.assertIn("estrategia hipotética", seccion)                 # el estimando de 11.2.9
        self.assertIn("| sp-500 | rs8-hgs |", seccion)                   # la tabla de márgenes
        self.assertIn("olist-sp-100-test-001", seccion)                  # la lista de eventos
        self.assertIn("km8-hgs vs hgs", seccion)                         # los contrastes afectados
        self.assertIn("decision_s5_32b", seccion)
        self.assertNotIn(av.FRASE_SIN_EVENTOS_32B, self.informe)
        sin = (self.salida_sin / "INFORME_V3.md").read_text(encoding="utf-8")
        self.assertEqual(av.FRASE_SIN_EVENTOS_32B,
                         "No hubo eventos de 32 bits ni activaciones de las reglas R1 y R2 en ninguna corrida.")
        seccion = sin.split("## 10. Aritmética de 32 bits", 1)[1].split("\n## ", 1)[0]
        self.assertIn(av.FRASE_SIN_EVENTOS_32B, seccion)
        self.assertIn("| sp-100 | hgs+cal |", seccion)                   # los márgenes se publican igual
        for texto in (self.informe, sin):
            self.assertNotIn("\u2014", texto)
            self.assertNotIn("\u2013", texto)

    def test_curvas_sin_las_corridas_con_evento(self):
        # Las curvas excluyen las corridas con t_cert (las de SREX y población) y el informe las lista.
        km8_100 = [e for e in self.etiquetas if e.startswith("km8-hgs (n=")]
        rs8 = [e for e in self.etiquetas if e.startswith("rs8-hgs (n=")]
        self.assertIn("km8-hgs (n=11)", km8_100)
        self.assertIn("rs8-hgs (n=11)", rs8)
        self.assertIn("olist-sp-500-test-000 (rs8-hgs)", self.informe)
        self.assertIn("olist-sp-100-test-001 (km8-hgs)", self.informe)

    def test_umbral_faltantes_por_linea_de_comandos(self):
        with mock.patch.object(av, "analizar") as analizar:
            av.main(["--campanas", "c", "--salida", "s", "--umbral-faltantes", "1"])
        self.assertEqual(analizar.call_args.kwargs["umbral_faltantes"], 1.0)
        with mock.patch.object(av, "analizar") as analizar:
            av.main(["--campanas", "c", "--salida", "s"])
        self.assertEqual(analizar.call_args.kwargs["umbral_faltantes"], 0.05)


# ---------------------------------------------------------------------------
# I12 (auditoría previa a G2): contrastes que deciden por infactibilidad
# ---------------------------------------------------------------------------

class Infactibilidad(unittest.TestCase):
    """Casos de casos_limite.py de la auditoría, con km1-hgs frente a HGS-def en SP-100 a 6 s (secundario H1, sin
    ajuste): 128 pares, ruido normal como en la auditoría (semilla 1)."""

    @staticmethod
    def contraste(valores, remuestreos=2000, **kw):
        """valores: [(brecha del control | None, brecha del tratamiento | None)] por instancia."""
        corridas = []
        for i, (g_c, g_t) in enumerate(valores):
            corridas.append(corrida_g("olist", "sp-100", f"i{i:03d}", 1, "hgs", [] if g_c is None else [(0.1, g_c)]))
            corridas.append(corrida_g("olist", "sp-100", f"i{i:03d}", 1, "km1-hgs", [] if g_t is None else [(0.1, g_t)]))
        puntos = av.construir_puntos(corridas, {"olist": [6.0]})
        filas = av.calcular_contrastes(puntos, corridas, {"olist": ["hgs", "km1-hgs"]}, {"olist": [6.0]},
                                       remuestreos=remuestreos, remuestreos_sens=remuestreos, **kw)
        return fila_de(filas, "km1-hgs", "hgs", 6.0)

    @staticmethod
    def nulo_con_infactibles(k, brazo):
        """k de 128 pares con el `brazo` ("control" o "tratamiento") infactible y efecto nulo entre los factibles."""
        rng = np.random.default_rng(1)
        valores = []
        for i in range(128):
            b = 3 + rng.normal(0, 1.5)
            t, c = b + rng.normal(0, 1.0), b + rng.normal(0, 1.0)
            if i < k:
                c, t = (None, t) if brazo == "control" else (c, None)
            valores.append((c, t))
        return valores

    def test_todo_infactible_en_ambos_es_sin_efecto_por_infactibilidad_comun(self):
        f = self.contraste([(None, None)] * 128)
        self.assertEqual(f["decision"], "sin efecto práctico")
        # La cifra que cita el registro c10.10 del protocolo (nota del 01/12/2026): p de la TOST de 5,6e-30.
        self.assertLess(abs(f["p_tost"] / 5.612e-30 - 1), 1e-3)
        self.assertEqual((f["fraccion_imputadas_ambos"], f["fraccion_solo_ctrl"], f["fraccion_solo_trat"]), (1.0, 0.0, 0.0))
        self.assertTrue(f["p_tost_sin_ambos"] is None or f["p_tost_sin_ambos"] >= 0.05)
        self.assertEqual(f["etiqueta"], "sin efecto práctico (por infactibilidad común)")
        self.assertEqual((f["n_ambos_factibles"], f["decision_ambos_factibles"]), (0, "sin datos"))

    def test_casi_todo_infactible_y_un_efecto_real_es_por_infactibilidad_comun(self):
        rng = np.random.default_rng(1)
        valores = [(None, None)] * 110
        for _ in range(18):
            b = 5 + rng.normal(0, 1)
            valores.append((b, b + 2.0 + rng.normal(0, 0.3)))
        f = self.contraste(valores)
        self.assertEqual(f["decision"], "sin efecto práctico")
        self.assertAlmostEqual(f["fraccion_imputadas_ambos"], 110 / 128)
        self.assertGreaterEqual(f["p_tost_sin_ambos"], 0.05)
        self.assertEqual(f["etiqueta"], "sin efecto práctico (por infactibilidad común)")
        self.assertEqual(f["n_ambos_factibles"], 18)

    def test_mejora_de_factibilidad(self):
        f = self.contraste(self.nulo_con_infactibles(38, "control"))
        self.assertEqual(f["decision"], "mejora")
        # La cifra que cita el registro c10.10 (nota del 01/12/2026): HL de −49,96 pp con 38 de 128 controles
        # infactibles (29,7 %), una magnitud que fija el +100 de la imputación.
        self.assertAlmostEqual(f["hl"], -49.96, places=2)
        self.assertAlmostEqual(f["fraccion_solo_ctrl"], 38 / 128)
        self.assertEqual(f["fraccion_solo_trat"], 0.0)
        self.assertNotEqual(f["decision_ambos_factibles"], "mejora")
        self.assertEqual(f["n_ambos_factibles"], 90)
        self.assertEqual(f["etiqueta"], "mejora (mejora de factibilidad)")
        self.assertIsNotNone(f["hl_ambos_factibles"])
        self.assertIsNotNone(f["p_wilcoxon_ambos_factibles"])

    def test_empeora_por_factibilidad(self):
        f = self.contraste(self.nulo_con_infactibles(38, "tratamiento"))
        self.assertEqual(f["decision"], "empeora")
        self.assertNotEqual(f["decision_ambos_factibles"], "empeora")
        self.assertEqual(f["etiqueta"], "empeora (empeora por factibilidad)")

    def test_mejora_de_costo_no_lleva_rotulo(self):
        # La misma imputación, pero el contraste condicional también da mejora: es una mejora de costo.
        valores = [(c if c is None else c + 3.0, t) for c, t in self.nulo_con_infactibles(38, "control")]
        f = self.contraste(valores)
        self.assertEqual((f["decision"], f["decision_ambos_factibles"], f["etiqueta"]), ("mejora", "mejora", "mejora"))
        # Por debajo del umbral (5 de 128 pares, 3,9 %) tampoco: la mejora la deciden los pares factibles.
        f = self.contraste([(c if c is None else c + 3.0, t) for c, t in self.nulo_con_infactibles(5, "control")])
        self.assertEqual(f["etiqueta"], "mejora")

    def test_entrega_parcial_del_control_y_por_protocolo_con_los_dos_brazos(self):
        # KM8 frente a RC8 (primario): RC8 entrega semilla factible en 8 de 10 corridas (menos de 0,90).
        corridas = []
        for i in range(10):
            corridas.append(corrida_g("olist", "sp-100", f"i{i}", 1, "rc8-hgs", [(0.1, 3.0 + 0.1 * i)],
                                      hay_semilla_factible=i >= 2))
            corridas.append(corrida_g("olist", "sp-100", f"i{i}", 1, "km8-hgs", [(0.1, 1.0 + 0.05 * i)],
                                      hay_semilla_factible=i != 9))
        puntos = av.construir_puntos(corridas, {"olist": [6.0]})
        filas = av.calcular_contrastes(puntos, corridas, {"olist": ["rc8-hgs", "km8-hgs"]}, {"olist": [6.0]},
                                       remuestreos=50, remuestreos_sens=20,
                                       entrega={("olist", "sp-100", "rc8-hgs"): 0.8, ("olist", "sp-100", "km8-hgs"): 0.9},
                                       familia={("sp-100", "km8-hgs", "rc8-hgs")})
        f = fila_de(filas, "km8-hgs", "rc8-hgs", 6.0)
        self.assertEqual((f["entrega_parcial"], f["entrega_parcial_control"], f["entrega_tasa_control"]),
                         (False, True, 0.8))
        self.assertTrue(f["etiqueta"].endswith(" (entrega parcial del control)"), f["etiqueta"])
        (pp,) = av.calcular_por_protocolo(puntos, corridas, filas, remuestreos=50)
        self.assertEqual(pp["n"], 7)                                # sin i0, i1 (control) ni i9 (tratamiento)
        self.assertEqual(pp["entrega_tasa_control"], 0.8)

    def test_sin_infactibles_las_columnas_nuevas_son_nulas_y_no_hay_rotulos(self):
        f = self.contraste([(3.0 + 0.01 * i, 1.0 + 0.01 * i) for i in range(20)], remuestreos=100)
        self.assertEqual((f["fraccion_imputadas_ambos"], f["fraccion_solo_ctrl"], f["fraccion_solo_trat"]),
                         (0.0, 0.0, 0.0))
        self.assertEqual((f["n_ambos_factibles"], f["etiqueta"]), (20, "mejora"))
        self.assertEqual(f["p_tost_sin_ambos"], f["p_tost"])
        columnas = av.COLUMNAS_CONTRASTE
        i = columnas.index("decision_s5_32b")
        self.assertEqual(columnas[i + 1:i + 14],
                         ["fraccion_imputadas_ambos", "fraccion_solo_ctrl", "fraccion_solo_trat", "p_tost_sin_ambos",
                          "n_ambos_factibles", "hl_ambos_factibles", "ic_hl_lo_ambos_factibles",
                          "ic_hl_hi_ambos_factibles", "p_wilcoxon_ambos_factibles", "p_tost_ambos_factibles",
                          "decision_ambos_factibles", "entrega_tasa_control", "entrega_parcial_control"])

    def test_el_informe_explica_los_rotulos(self):
        texto = av.generar_informe([], {}, [], [], [], [], [], {"por_protocolo": []})
        for rotulo in ("(por infactibilidad común)", "(mejora de factibilidad)", "(empeora por factibilidad)",
                       "(entrega parcial del control)"):
            self.assertIn(rotulo, texto)
        self.assertIn("no cambian la etiqueta", texto)

    def test_en_h2_los_rotulos_siguen_la_etiqueta_de_cuatro_niveles(self):
        # CVRPLIB a 8 s (H2): la etiqueta de cuatro niveles (decision_4) decide el rótulo; la de H2 lo lleva.
        # HGS-def infactible en 10 de las 12 instancias; en las otras 2, los dos brazos iguales.
        corridas = []
        for i in range(12):
            for r in (201, 202):
                corridas.append(corrida_g("cvrplib", "X", f"X-n{i}", r, "hgs", [] if i < 10 else [(0.1, 1.0 + 0.01 * i)]))
                corridas.append(corrida_g("cvrplib", "X", f"X-n{i}", r, "km8-hgs", [(0.1, 1.0 + 0.01 * i)]))
        f = fila_de(_contrastes(corridas, "cvrplib", ["hgs", "km8-hgs"], [8.0]), "km8-hgs", "hgs", 8.0)
        self.assertNotEqual(f["decision_ambos_factibles"], "mejora")
        self.assertEqual((f["hipotesis"], f["decision_4"], f["decision"]), ("H2", "mejora", "superioridad"))
        self.assertEqual(f["etiqueta"], "superioridad (mejora de factibilidad)")


class BandasYDecision4(unittest.TestCase):
    """R16 (auditoría previa a G2): las bandas de reloj de la familia primaria usan REMUESTREOS y la clave de la variante
    0, así que "robusta" no cambia por ruido de Monte Carlo; decision_4 guarda la etiqueta de cuatro niveles."""

    def test_bandas_de_la_familia_primaria_con_la_clave_de_la_variante_0(self):
        corridas = []
        for i in range(12):
            corridas.append(corrida_g("olist", "sp-100", f"i{i}", 1, "hgs", [(0.1, 3.0 + 0.1 * i)]))
            corridas.append(corrida_g("olist", "sp-100", f"i{i}", 1, "km8-hgs", [(0.1, 2.4 + 0.13 * i)], t_sem=0.3))
        filas = _contrastes(corridas, "olist", ["hgs", "km8-hgs"], [6.0])
        prim = {f["variante"]: f for f in filas if f["familia"] == "primaria"}
        for v in (-1, 1):                    # los datos de las bandas son los de la lectura central
            self.assertEqual((prim[v]["ic_hl_lo"], prim[v]["ic_hl_hi"], prim[v]["ic_media_lo"]),
                             (prim[0]["ic_hl_lo"], prim[0]["ic_hl_hi"], prim[0]["ic_media_lo"]))
        self.assertTrue(prim[0]["robusta"])
        # Los secundarios conservan los remuestreos de sensibilidad y su propia clave en las bandas.
        llamadas = []
        original = av.contrastar

        def espia(ctrl, trat, delta, clave, repeticiones=av.REMUESTREOS, con_ic_hl=True):
            llamadas.append((clave, repeticiones))
            return original(ctrl, trat, delta, clave, repeticiones, con_ic_hl)

        with mock.patch.object(av, "contrastar", espia):
            _contrastes(corridas, "olist", ["hgs", "km8-hgs"], [6.0])
        bandas = {c: r for c, r in llamadas if c.endswith(("|-1", "|1")) and "gap@" in c}
        self.assertTrue(bandas)
        self.assertTrue(all("tiempo[" in c for c in bandas), bandas)          # solo el secundario KM8 vs HGS-tiempo
        self.assertEqual(set(bandas.values()), {20})
        prefijo = "olist|sp-100|gap@6.0|km8-hgs|hgs|"
        self.assertEqual([(c, r) for c, r in llamadas if c == prefijo + "0"], [(prefijo + "0", 50)] * 3)
        self.assertFalse([c for c, _ in llamadas if c in (prefijo + "-1", prefijo + "1")])

    def test_decision_4_guarda_la_etiqueta_de_cuatro_niveles_antes_de_h2(self):
        corridas = []
        for i in range(12):
            for r in (201, 202):
                corridas.append(corrida_g("cvrplib", "X", f"X-n{i}", r, "hgs", [(0.1, 1.0 + 0.01 * i)]))
                corridas.append(corrida_g("cvrplib", "X", f"X-n{i}", r, "km8-hgs", [(0.1, 1.5 + 0.01 * i)]))
        filas = _contrastes(corridas, "cvrplib", ["hgs", "km8-hgs"], [2.0, 8.0])
        h2, h1 = fila_de(filas, "km8-hgs", "hgs", 8.0), fila_de(filas, "km8-hgs", "hgs", 2.0)
        self.assertEqual((h2["decision"], h2["decision_4"]), ("no superioridad", "empeora"))
        self.assertEqual((h1["decision"], h1["decision_4"]), ("empeora", "empeora"))
        self.assertEqual(av.COLUMNAS_CONTRASTE[-1], "decision_4")


# ---------------------------------------------------------------------------
# I13 (auditoría previa a G2): vistas de EARLI, HGS-NN1 y G4
# ---------------------------------------------------------------------------

def acs_tarde(f, est, i, brazo):
    """ACS-def sin solución factible a 1 s en ninguna instancia: su traza empieza a los 2 s."""
    if brazo == "acs":
        for evento in f["detalle"]["mejor_factible"]:
            evento["segundos"] += 1.5


EARLI_PRUEBA = {"fuente": {"referencia": "arXiv 2504.06126", "tabla_o_figura": "Tabla 2", "pagina": 7},
                "presupuestos_s": [1, 6, 20], "estratos": ["sp-100", "sp-500"],
                "brecha_hgs_def": {"sp-100": {"1": 2.5, "6": 1.2}, "sp-500": {"6": 3.0}},
                "efecto_vecino_mas_cercano": {"sp-100": {"1": -0.4, "6": -0.1}, "sp-500": {"6": 0.3}}}


class VistasEarliYG4(unittest.TestCase):
    """I13: subconjuntos nuevos de vistas_earli.csv (sin quitar el actual), NN1 en la comparación jerárquica y en una
    figura propia, y la comparación descriptiva de G4 con las cifras de verificacion/earli_referencia.json."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        tmp = Path(cls.tmp.name)
        cls.instancias, cls.plan = _escribir_olist_dos_estratos(tmp / "c", nivel="20", con_familia=True, con_nn1=True,
                                                                mutar=acs_tarde)
        cls.earli = tmp / "earli_referencia.json"
        cls.earli.write_text(json.dumps(EARLI_PRUEBA), encoding="utf-8")
        cls.res = av.analizar([tmp / "c"], None, tmp / "s", resolver=lambda n: cls.instancias[n], remuestreos=100,
                              remuestreos_sens=30, con_figuras=True, earli=cls.earli)
        cls.salida = tmp / "s"
        cls.informe = (tmp / "s" / "INFORME_V3.md").read_text(encoding="utf-8")

    def vista(self, subconjunto, vista, t=1.0, estrato="sp-100"):
        return [f for f in self.res["earli"] if f["subconjunto"] == subconjunto and f["vista"] == vista
                and f["t"] == t and f["estrato"] == estrato]

    def test_subconjuntos_de_las_vistas(self):
        self.assertEqual(av.SUBCONJUNTOS_EARLI, ("curvas_sin_rs8", "hgs_def_y_nn1", "hgs_dosis_8"))
        actual = self.vista("curvas_sin_rs8", "subconjunto_comun_factible")
        self.assertEqual({f["brazo"] for f in actual},
                         {"hgs", "km8-hgs", "db8-hgs", "rc8-hgs", "acs", "km1-acs", "db1-acs", "rc1-acs"})
        self.assertEqual({f["n_comun"] for f in actual}, {0})                # ACS-def infactible a 1 s en todas
        nn1 = self.vista("hgs_def_y_nn1", "subconjunto_comun_factible")
        self.assertEqual({f["brazo"] for f in nn1}, {"hgs", "nn1-hgs"})
        self.assertEqual({f["n_comun"] for f in nn1}, {12})
        dosis8 = self.vista("hgs_dosis_8", "subconjunto_comun_factible")
        self.assertEqual({f["brazo"] for f in dosis8}, {"hgs", "km8-hgs", "db8-hgs", "rc8-hgs"})
        self.assertFalse([f for f in self.res["earli"] if "rs8" in f["brazo"] or "hgs+cal" in f["brazo"]])
        columnas, filas = leer_csv(self.salida / "vistas_earli.csv")
        self.assertEqual(columnas[:2], ["vista", "subconjunto"])
        self.assertEqual({f["subconjunto"] for f in filas}, set(av.SUBCONJUNTOS_EARLI))

    def test_nn1_en_la_comparacion_jerarquica_y_en_su_figura(self):
        jerarquica = self.vista("hgs_def_y_nn1", "jerarquica_factibilidad_luego_costo", t=6.0)
        self.assertEqual([f["brazo"] for f in jerarquica], ["nn1-hgs vs hgs"])
        f = jerarquica[0]
        self.assertEqual(f["victorias"] + f["empates"] + f["derrotas"], 12)
        for estrato in ("sp-100", "sp-500"):
            self.assertTrue((self.salida / f"curvas_nn1_{estrato}.png").is_file(), estrato)

    def test_g4_con_las_cifras_de_earli(self):
        columnas, filas = leer_csv(self.salida / "g4_earli.csv")
        self.assertEqual(columnas, av.COLUMNAS_G4)
        por = {(f["estrato"], float(f["t"])): f for f in filas}
        self.assertEqual(set(por), {(e, t) for e in ("sp-100", "sp-500") for t in (1.0, 6.0, 20.0)})
        contraste = fila_de(self.res["contrastes"], "nn1-hgs", "hgs", 1.0)
        f = por[("sp-100", 1.0)]
        self.assertEqual((f["brazo_nn1"], f["control"]), ("nn1-hgs", "hgs"))
        self.assertAlmostEqual(float(f["hl_nn1"]), contraste["hl"])
        self.assertEqual(f["direccion"], "negativa" if contraste["hl"] < 0 else "positiva" if contraste["hl"] > 0
                         else "nula")
        self.assertEqual((f["earli_brecha_hgs_def"], f["earli_efecto_vecino"], f["direccion_earli"]),
                         ("2.5", "-0.4", "negativa"))
        self.assertEqual(f["en_criterio_g4"], "True")
        self.assertEqual(por[("sp-100", 20.0)]["en_criterio_g4"], "False")
        self.assertEqual(por[("sp-500", 1.0)]["earli_efecto_vecino"], "")          # cifra no transcrita
        brechas = [min(x[0], 100.0) if x[0] is not None else 100.0
                   for x in self.res_puntos(("olist", "sp-100", "hgs", 1.0, 0)).values()]
        exacta = {(g["estrato"], g["t"]): g for g in self.res["g4"]}[("sp-100", 1.0)]   # el CSV redondea a 6 decimales
        self.assertAlmostEqual(exacta["brecha_media_def"], float(np.mean(brechas)), places=12)
        self.assertAlmostEqual(exacta["efecto_relativo"], contraste["hl"] / float(np.mean(brechas)), places=12)
        self.assertEqual((exacta["n_brecha_media_def"], exacta["n_comun"]), (12, 12))
        self.assertEqual(exacta["coincide_direccion"], exacta["direccion"] == "negativa")
        seccion = self.informe.split("## 11. Comparación con EARLI", 1)[1].split("\n## ", 1)[0]
        self.assertIn("descriptiva", seccion)
        self.assertIn("nn1-hgs", seccion)
        procedencia = json.loads((self.salida / "procedencia_analisis.json").read_text(encoding="utf-8"))
        import hashlib
        self.assertEqual(procedencia["earli_referencia"]["sha256"], hashlib.sha256(self.earli.read_bytes()).hexdigest())
        self.assertEqual(procedencia["earli_referencia"]["pendientes"], [])

    def res_puntos(self, clave):
        instancias = self.instancias
        corridas = av.cargar_campanas([Path(self.tmp.name) / "c"], resolver=lambda n: instancias[n])[0]
        puntos = av.construir_puntos(corridas, {"olist": [1.0, 6.0, 20.0]}, presupuestos={"olist": 20.0})
        return puntos[clave]

    def test_referencia_de_earli_ausente_o_incompleta(self):
        tmp = Path(self.tmp.name)
        with self.assertRaises(av.ReferenciaEarliAusente) as error:
            av.analizar([tmp / "c"], None, tmp / "s2", resolver=lambda n: self.instancias[n], remuestreos=20,
                        remuestreos_sens=10, con_figuras=False, earli=tmp / "no_existe.json")
        self.assertIn("earli_referencia.json", str(error.exception))
        self.assertIn("D-4", str(error.exception))
        # Una plantilla sin cifras no detiene el análisis: G3 ya no congela sin ellas. Se escribe aquí con la
        # estructura de la plantilla original, porque la del repositorio ya tiene las cifras (D-4, registro c10.19).
        plantilla = tmp / "plantilla_sin_cifras.json"
        plantilla.write_text(json.dumps({"fuente": {"referencia": "arXiv 2504.06126", "version": None,
                                                    "tabla_o_figura": None, "pagina": None},
                                         "presupuestos_s": None, "estratos": None, "brecha_hgs_def": None,
                                         "efecto_vecino_mas_cercano": None}), encoding="utf-8")
        av.analizar([tmp / "c"], None, tmp / "s3", resolver=lambda n: self.instancias[n], remuestreos=20,
                    remuestreos_sens=10, con_figuras=False, earli=plantilla)
        procedencia = json.loads((tmp / "s3" / "procedencia_analisis.json").read_text(encoding="utf-8"))
        self.assertIn("brecha_hgs_def", procedencia["earli_referencia"]["pendientes"])
        self.assertIn("cifras de EARLI pendientes", (tmp / "s3" / "INFORME_V3.md").read_text(encoding="utf-8"))
        # Sin --earli, G4 se calcula sin las cifras de EARLI.
        av.analizar([tmp / "c"], None, tmp / "s4", resolver=lambda n: self.instancias[n], remuestreos=20,
                    remuestreos_sens=10, con_figuras=False)
        _, filas = leer_csv(tmp / "s4" / "g4_earli.csv")
        self.assertTrue(filas)
        self.assertEqual({f["earli_efecto_vecino"] for f in filas}, {""})
        malo = tmp / "malo.json"
        malo.write_text("{no es json", encoding="utf-8")
        with self.assertRaises(av.ReferenciaEarliAusente):
            av.analizar([tmp / "c"], None, tmp / "s5", resolver=lambda n: self.instancias[n], remuestreos=20,
                        remuestreos_sens=10, con_figuras=False, earli=malo)


# ---------------------------------------------------------------------------
# R10, R12 y R15 (auditoría previa a G2): campaña congelada, memoria del análisis y reproducibilidad
# ---------------------------------------------------------------------------

class CongeladaYReproducibilidad(unittest.TestCase):
    def test_falla_si_no_encuentra_la_campana_congelada_o_no_tiene_filas(self):
        # R10: antes, una carpeta faltante dejaba la reproducibilidad vacía sin aviso.
        with tempfile.TemporaryDirectory() as tmp:
            todas, campanas, congelada = _escribir_integral(Path(tmp) / "i")
            salida = Path(tmp) / "s"
            with self.assertRaises(av.CampanaCongeladaAusente) as error:
                av.analizar(campanas, Path(tmp) / "no_existe", salida, resolver=lambda n: todas[n], remuestreos=20,
                            remuestreos_sens=10, con_figuras=False)
            self.assertIn("no_existe", str(error.exception))
            self.assertFalse(list(salida.glob("*.csv")) if salida.exists() else [])     # no escribió nada
            vacia = Path(tmp) / "vacia"
            (vacia / "bloques").mkdir(parents=True)
            with self.assertRaises(av.CampanaCongeladaAusente):
                av.leer_congelada(vacia)
            filas = av.leer_congelada(congelada)
            self.assertEqual({f["metodo"] for f in filas}, {"hgs", "acs"})

    def test_lee_solo_las_filas_de_reproducibilidad_de_cvrplib_sin_rutas(self):
        # R12: la reproducibilidad lee solo hgs, acs y clarke-wright de CVRPLIB y descarta las rutas.
        with tempfile.TemporaryDirectory() as tmp:
            todas, campanas, congelada = _escribir_integral(Path(tmp) / "i")
            planes = {str(r): av.cargar_plan(r) for r in campanas}
            filas = av.filas_reproducibilidad(campanas, planes)
            self.assertEqual({f["instancia"] for f in filas}, {"X-n5-k2", "X-n6-k2"})
            self.assertEqual(len(filas), 2 * 2 * 2)
            for f in filas + av.leer_congelada(congelada):
                self.assertNotIn("rutas", json.dumps(f))
                self.assertNotIn("cargas", f)
            # Con las filas compactas la reproducibilidad es la misma que con las completas.
            completas = [x for r in campanas for ruta in av.listar_soluciones_campana(r) for x in av.leer_jsonl(ruta)]
            congeladas = [x for ruta in sorted(congelada.glob("bloques/*/datos-*/20s/soluciones.jsonl"))
                          for x in av.leer_jsonl(ruta) if x["metodo"] in ("hgs", "acs")]
            self.assertEqual(av.reproducibilidad(filas, av.leer_congelada(congelada)),
                             av.reproducibilidad(completas, congeladas))

    def test_corridas_archivo_por_archivo_con_el_mismo_orden_y_las_mismas_duplicadas(self):
        # R12: cargar_campanas arma las corridas archivo por archivo, ordena al final con la misma clave y marca las
        # duplicadas después de ordenar: el resultado es el de f28e895, también con duplicadas y Clarke-Wright sin
        # réplica.
        with tempfile.TemporaryDirectory() as tmp:
            todas, campanas, _ = _escribir_integral(Path(tmp) / "i")
            cvrp = campanas[1]
            otro = cvrp / "bloques" / "999-duplicado-s201" / "final"
            otro.mkdir(parents=True)
            inst = todas["X-n5-k2"]
            filas = [fila(inst, "hgs", 201, [(0.5, MALAS)]), fila(inst, "clarke-wright", None, [(0.1, BUENAS)]),
                     fila(inst, "clarke-wright", None, [(0.1, MALAS)])]
            otro.joinpath("soluciones.jsonl").write_text("\n".join(json.dumps(f) for f in filas) + "\n",
                                                         encoding="utf-8")
            viejo = modulo_f28e895()
            antes = viejo.cargar_campanas(campanas, resolver=lambda n: todas[n])[0]
            ahora = av.cargar_campanas(campanas, resolver=lambda n: todas[n])[0]
            clave = (lambda c: (c.banco, c.instancia, c.replica, c.metodo, c.valida, c.motivo, c.bloque,
                                tuple(c.tiempos), tuple(c.brechas)))
            self.assertEqual([clave(c) for c in ahora], [clave(c) for c in antes])
            self.assertEqual(sum(c.motivo == "duplicada" for c in ahora), 2)       # HGS-def y el segundo Clarke-Wright

    def test_reproducibilidad_cuenta_los_pares_con_eventos_y_compara_clarke_wright(self):
        # R15: prefijo_igual valía verdadero con trazas vacías, y Clarke-Wright no se comparaba.
        def fila_r(metodo, semilla, costos, iteraciones=None, replica=None):
            f = {"instancia": "X", "metodo": metodo, "semilla": semilla, "iteraciones": iteraciones, "segundos": 20.0,
                 "costo": costos[-1] if costos else None,
                 "detalle": {"mejor_factible": [{"segundos": 1.0, "costo": c} for c in costos]}}
            if replica is not None:
                f["semilla_replica"] = replica
            return f
        nuevas = [fila_r("hgs", 201, [10, 9], 2200), fila_r("hgs", 202, [], 2000), fila_r("acs", 201, [], 100),
                  fila_r("clarke-wright", None, [15], replica=201)]
        viejas = [fila_r("hgs", 201, [10, 9, 8], 2000), fila_r("hgs", 202, [], 2000), fila_r("acs", 201, [7], 100),
                  fila_r("clarke-wright", None, [15])]
        filas = av.reproducibilidad(nuevas, viejas)
        resumen = {f["metodo"]: f for f in filas if f["tipo"] == "resumen"}
        self.assertEqual((resumen["hgs"]["n_pares"], resumen["hgs"]["prefijo_igual"],
                          resumen["hgs"]["n_pares_con_eventos"], resumen["hgs"]["prefijo_igual_con_eventos"]),
                         (2, 2, 1, 1))
        self.assertEqual((resumen["acs"]["n_pares_con_eventos"], resumen["acs"]["prefijo_igual_con_eventos"]), (0, 0))
        cw = [f for f in filas if f["tipo"] == "par" and f["metodo"] == "clarke-wright"]
        self.assertEqual(len(cw), 1)
        self.assertTrue(cw[0]["final_igual"])
        self.assertEqual((resumen["clarke-wright"]["n_pares"], resumen["clarke-wright"]["final_igual"]), (1, 1))
        texto = av.generar_informe([], {}, [], [], [], filas, [], {"por_protocolo": []})
        seccion = texto.split("## 7. Reproducibilidad", 1)[1].split("\n## ", 1)[0]
        self.assertIn("descriptiva", seccion)
        self.assertIn("n_pares_con_eventos", seccion)
        self.assertIn("clarke-wright", seccion)


# ---------------------------------------------------------------------------
# R17, R18 e I3 (auditoría previa a G2): fidelidad completa y columnas nuevas de corridas_v3.csv
# ---------------------------------------------------------------------------

def semilla(factible, costo_eval=None, rondas=0, antes=0, despues=0, grupos=None, ruido=None, camino="cercano"):
    s = {"factible": factible, "segundos": 0.1, "camino": camino, "rondas_reparacion": rondas,
         "exceso_carga_antes": antes, "exceso_carga_despues": despues}
    if costo_eval is not None:
        s["costo_eval"] = costo_eval
    if grupos is not None:
        s.update(n_grupos=grupos, n_ruido=ruido)
    return s


class FidelidadYCorridas(unittest.TestCase):
    def test_fidelidad_completa_por_brazo_y_estrato_y_por_instancia_en_cvrplib(self):
        # R17: brecha de la mejor semilla (mediana, p10 y p90), semillas y semillas factibles, rondas, exceso antes y
        # después, n_grupos y n_ruido; CVRPLIB agrega una fila por instancia (no esconde X-n120-k6).
        inst = {n: instancia(n, reference=REF) for n in ("X-n5-k2", "X-n6-k2")}
        corridas = []
        for nombre, desplazamiento in (("X-n5-k2", 0.0), ("X-n6-k2", 1.0)):
            for r in (201, 202):
                f = fila(inst[nombre], "db8-hgs", r, [(0.5, MALAS), (2.0, BUENAS)], prep=0.5, inyectada=True)
                f["detalle"].update(segundos_semillas=0.2, hay_semilla_factible=True, n_semillas_inyectadas=8,
                                    semillas=[semilla(True, 13.0 + desplazamiento, 0, 0, 0, 4, 2),
                                              semilla(False, None, 3, 9, 2, 5, 0),
                                              semilla(True, 12.6 + desplazamiento, 1, 4, 0, 3, 1)])
                corridas.append(av.construir_corrida(f, inst[nombre], "cvrplib"))
        filas = av.tasas_inyeccion(corridas)
        agregada = [f for f in filas if f["instancia"] is None]
        self.assertEqual(len(agregada), 1)
        g = agregada[0]
        brechas = sorted(100 * (x / REF - 1) for x in (12.6, 12.6, 13.6, 13.6))
        self.assertEqual(g["n_brecha_semilla"], 4)
        self.assertAlmostEqual(g["brecha_semilla_mediana"], float(np.median(brechas)))
        self.assertAlmostEqual(g["brecha_semilla_p10"], float(np.quantile(brechas, 0.1)))
        self.assertAlmostEqual(g["brecha_semilla_p90"], float(np.quantile(brechas, 0.9)))
        self.assertEqual((g["semillas_media"], g["semillas_factibles_media"]), (3.0, 2.0))
        self.assertEqual((g["rondas_media"], g["rondas_max"], g["rondas_distribucion"]), (4 / 3, 3, "0:4 1:4 3:4"))
        self.assertEqual((g["exceso_antes_mediana"], g["exceso_antes_max"], g["exceso_despues_mediana"],
                          g["exceso_despues_max"]), (4.0, 9, 0.0, 2))
        self.assertEqual((g["n_grupos_mediana"], g["n_grupos_min"], g["n_grupos_max"], g["n_ruido_mediana"],
                          g["n_ruido_max"]), (4.0, 3, 5, 1.0, 2))
        por_instancia = {f["instancia"]: f for f in filas if f["instancia"] is not None}
        self.assertEqual(set(por_instancia), {"X-n5-k2", "X-n6-k2"})
        self.assertEqual(por_instancia["X-n5-k2"]["n"], 2)
        self.assertAlmostEqual(por_instancia["X-n6-k2"]["brecha_semilla_mediana"], 100 * (13.6 / REF - 1))
        self.assertEqual(filas[0], g)                     # la fila por estrato va primero, como antes
        texto = av.generar_informe([], {}, [], [], [], [], [], {"por_protocolo": [], "inyeccion": filas})
        seccion = texto.split("## 3. Fidelidad del tratamiento", 1)[1].split("\n## ", 1)[0]
        self.assertIn("brecha_semilla_mediana", seccion)
        self.assertIn("| X-n6-k2 |", seccion)

    def test_columnas_nuevas_de_corridas(self):
        # R18 e I3: iteraciones (HGS) o colonias y hormigas (ACS) por punto de control, tomadas de detalle.progreso;
        # posición, hora, CPU, inicialización, ocupación, vehículos, límite y brecha al presupuesto.
        inst = instancia("olist-sp-100-test-001", reference=REF)
        h = fila(inst, "hgs", 100001, [(0.5, MALAS), (5.0, BUENAS)])
        h.update(posicion=3, inicio_utc="2026-11-25T01:00:00+00:00", cpu_python_s=19.9, segundos_inicializacion=0.2,
                 ocupacion_sistema=0.05, vehiculos=2, limite_vehiculos=2)
        h["detalle"]["progreso"] = [[0.3, 0, 20, 1, 24], [1.0, 40, 20, 3, 22], [5.9, 300, 21, 10, 15],
                                    [19.8, 1200, 25, 15, 10]]
        a = fila(inst, "acs", 100001, [(0.5, MALAS)])
        a.update(posicion=0, cpu_python_s=0.2)
        a["detalle"].update(progreso=[[0.5, 0, 1], [1.2, 0, 7], [2.0, 1, 10], [6.5, 3, 31]], cpu_jvm_s=19.5)
        sin = fila(inst, "km8-hgs", 100001, [(0.5, MALAS)])                   # sin progreso: vacío
        puntos = [1.0, 6.0, 20.0]
        corridas = [av.construir_corrida(f, inst, "olist", puntos=puntos) for f in (h, a, sin)]
        for c in corridas:
            c.estrato = "sp-100"
        por = {f["brazo"]: f for f in av.filas_corridas(corridas, {"olist": puntos}, {"olist": 20.0})}
        self.assertEqual((por["hgs"]["iter@1"], por["hgs"]["iter@6"], por["hgs"]["iter@20"]), (40, 300, 1200))
        self.assertEqual((por["hgs"]["hormigas@1"], por["hgs"]["hormigas@6"]), (None, None))
        self.assertEqual((por["acs"]["iter@1"], por["acs"]["hormigas@1"], por["acs"]["iter@6"],
                          por["acs"]["hormigas@6"], por["acs"]["iter@20"], por["acs"]["hormigas@20"]),
                         (0, 1, 1, 10, 3, 31))
        self.assertEqual((por["km8-hgs"]["iter@6"], por["km8-hgs"]["hormigas@6"]), (None, None))
        self.assertEqual((por["hgs"]["posicion"], por["hgs"]["inicio_utc"], por["hgs"]["cpu_python_s"],
                          por["hgs"]["segundos_inicializacion"], por["hgs"]["ocupacion_sistema"], por["hgs"]["vehiculos"],
                          por["hgs"]["limite_vehiculos"]), (3, "2026-11-25T01:00:00+00:00", 19.9, 0.2, 0.05, 2, 2))
        self.assertEqual((por["acs"]["cpu_jvm_s"], por["hgs"]["cpu_jvm_s"]), (19.5, None))
        self.assertAlmostEqual(por["hgs"]["brecha@20"], 0.0)
        self.assertAlmostEqual(por["acs"]["brecha@20"], 100 * (14 / 12 - 1))
        # Una muestra antes del primer punto da 0 iteraciones, no None: la corrida sí registró su progreso.
        h["detalle"]["progreso"] = [[2.5, 10, 20, 1, 24]]
        c = av.construir_corrida(h, inst, "olist", puntos=puntos)
        c.estrato = "sp-100"
        f = av.filas_corridas([c], {"olist": puntos}, {"olist": 20.0})[0]
        self.assertEqual((f["iter@1"], f["iter@6"]), (0, 10))
        # Con un evento a 12 s, la brecha al presupuesto no está certificada y queda en blanco.
        c.t_cert = 12.0
        self.assertIsNone(av.filas_corridas([c], {"olist": puntos}, {"olist": 20.0})[0]["brecha@20"])


# ---------------------------------------------------------------------------
# R6 y R7 (auditoría previa a G2): datos de Olist en otra carpeta y procedencia completa
# ---------------------------------------------------------------------------

def _sha256(ruta):
    import hashlib
    return hashlib.sha256(Path(ruta).read_bytes()).hexdigest()


def campana_olist_real(tmp):
    """Campaña de Olist con instancias reales de un .npz sintético (como las de campana_v3) y el SHA-256 del .npz en
    los hashes de datos del plan: (raíz, ruta del .npz)."""
    import olist_datos
    from test_campana_v3 import crear_npz
    tmp = Path(tmp)
    (tmp / "datos").mkdir(parents=True)
    npz = crear_npz(tmp / "datos")
    instancias = [olist_datos.cargar_instancia_olist(npz, k) for k in range(2)]
    raiz = tmp / "camp"
    plan = {"banco": "olist", "brazos": ["hgs", "acs"], "puntos_control": [1, 6, 20], "presupuesto_s": 20,
            "instancias": [{"nombre": inst.name, "npz": Path(npz).as_posix(), "problem_id": k, "estrato": "sp-9-test"}
                           for k, inst in enumerate(instancias)],
            "hashes": {"datos": {Path(npz).as_posix(): _sha256(npz)}}}
    raiz.mkdir()
    (raiz / "PLAN_V3.json").write_text(json.dumps(plan), encoding="utf-8")
    rutas = [[1, 2, 3, 4], [5, 6, 7, 8]]
    for k, inst in enumerate(instancias):
        carpeta = raiz / "bloques" / f"{inst.name}__s{100000 + k}" / "final"
        carpeta.mkdir(parents=True)
        filas = [fila(inst, brazo, 100000 + k, [(1.0, rutas)]) for brazo in ("hgs", "acs")]
        (carpeta / "soluciones.jsonl").write_text("\n".join(json.dumps(f) for f in filas) + "\n", encoding="utf-8")
    return raiz, Path(npz)


class DatosYProcedencia(unittest.TestCase):
    def test_datos_olist_en_otra_carpeta_con_el_sha256_del_plan(self):
        # R6: con --datos-olist cada .npz se busca por nombre en esa carpeta y se exige el SHA-256 del plan; sin la
        # opción también se comprueba.
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            raiz, npz = campana_olist_real(tmp)
            res = av.analizar([raiz], None, tmp / "s1", con_figuras=False, remuestreos=20, remuestreos_sens=10)
            self.assertTrue(all(c.valida for c in res["corridas"]), [c.motivo for c in res["corridas"]])
            otra = tmp / "otra"
            otra.mkdir()
            (otra / npz.name).write_bytes(npz.read_bytes())
            npz.rename(npz.with_name("movido.npz"))
            res = av.analizar([raiz], None, tmp / "s2", con_figuras=False, remuestreos=20, remuestreos_sens=10,
                              datos_olist=otra)
            self.assertTrue(all(c.valida for c in res["corridas"]), [c.motivo for c in res["corridas"]])
            procedencia = json.loads((tmp / "s2" / "procedencia_analisis.json").read_text(encoding="utf-8"))
            self.assertEqual(procedencia["datos_leidos"], {str(otra / npz.name): _sha256(otra / npz.name)})
            self.assertEqual(procedencia["datos_olist"], str(otra))
            sin = av.analizar([raiz], None, tmp / "s3", con_figuras=False, remuestreos=20, remuestreos_sens=10)
            self.assertEqual({c.motivo for c in sin["corridas"]}, {"instancia_no_disponible"})
            datos = bytearray((otra / npz.name).read_bytes())
            datos[-1] ^= 1
            (otra / npz.name).write_bytes(bytes(datos))
            with self.assertRaises(av.DatosDistintos) as error:
                av.analizar([raiz], None, tmp / "s4", con_figuras=False, remuestreos=20, remuestreos_sens=10,
                            datos_olist=otra)
            self.assertIn("SHA-256", str(error.exception))
            self.assertIn(npz.name, str(error.exception))

    def test_procedencia_completa(self):
        # R7: versiones, argumentos, hora, datos leídos y el código de análisis, de piloto.py y de olist_datos.py.
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            raiz, npz = campana_olist_real(tmp)
            av.analizar([raiz], None, tmp / "s", con_figuras=False, remuestreos=20, remuestreos_sens=10,
                        argv=["--campanas", str(raiz), "--salida", str(tmp / "s")])
            p = json.loads((tmp / "s" / "procedencia_analisis.json").read_text(encoding="utf-8"))
            suma_npz = _sha256(npz)
        import sys
        import scipy
        from datetime import datetime
        self.assertEqual(p["entorno"]["python"], sys.version)
        self.assertEqual((p["entorno"]["numpy"], p["entorno"]["scipy"]), (np.__version__, scipy.__version__))
        self.assertTrue(p["entorno"]["matplotlib"])
        self.assertEqual(p["argv"], ["--campanas", str(raiz), "--salida", str(tmp / "s")])
        self.assertIsNotNone(datetime.fromisoformat(p["tiempo_utc"]).tzinfo)
        self.assertEqual(p["datos_leidos"], {str(npz): suma_npz})
        codigo = Path(av.__file__).resolve().parent
        self.assertEqual(p["codigo"], {n: _sha256(codigo / n) for n in ("analizar_v3.py", "piloto.py", "olist_datos.py")})
        # D-3: los umbrales del análisis con que se calcularon las salidas; el de los rótulos de I12 es provisional.
        self.assertEqual(p["umbrales"], {"umbral_faltantes": 0.05, "umbral_entrega": 0.90, "umbral_afectados_32b": 0.05,
                                         "umbral_imputadas": 0.10, "provisionales": ["umbral_imputadas"]})

    def test_datos_leidos_de_cvrplib(self):
        # R7: el resolvedor de CVRPLIB anota el .vrp y el .sol que lee, con el SHA-256 de su manifiesto.
        leidos = {}
        with tempfile.TemporaryDirectory() as tmp:
            resolver = av.crear_resolver({"banco": "cvrplib"}, tmp, leidos=leidos)
            inst = resolver("X-n120-k6")
        self.assertEqual(inst.name, "X-n120-k6")
        esperado = {str(piloto.DATA / f"X-n120-k6{s}"): _sha256(piloto.DATA / f"X-n120-k6{s}") for s in (".vrp", ".sol")}
        self.assertEqual(leidos, esperado)

    def test_datos_olist_por_linea_de_comandos(self):
        with mock.patch.object(av, "analizar") as analizar:
            av.main(["--campanas", "c", "--salida", "s", "--datos-olist", "D:/datos"])
        self.assertEqual(analizar.call_args.kwargs["datos_olist"], Path("D:/datos"))
        self.assertEqual(analizar.call_args.kwargs["argv"], ["--campanas", "c", "--salida", "s", "--datos-olist",
                                                            "D:/datos"])


# ---------------------------------------------------------------------------
# I5 (parte de análisis), R18 (marcado), R20 (parte de análisis) y b1
# ---------------------------------------------------------------------------

def escribir_marcas(raiz, bloques):
    """marcas_condiciones.json como lo escribe orquestar_v3 en una campaña: {bloque: {"repetir", "marcar"}}."""
    raiz = Path(raiz)
    marcas = {"campana": raiz.name, "tiempo_utc": "2026-11-25T08:00:00+00:00",
              "plan_sha256": _sha256(raiz / "PLAN_V3.json"),
              "repetir": sorted(b for b, m in bloques.items() if m.get("repetir")),
              "marcados": sorted(b for b, m in bloques.items() if m.get("marcar")), "bloques": bloques}
    ruta = raiz / "marcas_condiciones.json"
    ruta.write_text(json.dumps(marcas), encoding="utf-8")
    return ruta


def escribir_bloques_json(raiz, plan, inicio="2026-11-25T01:00:00+00:00", paso_s=600.0, sonda=lambda k: 0.29,
                          ips=lambda k: 50.0):
    """bloque.json de cada bloque publicado, como el de campana_v3: hora, sondas e iteraciones por segundo."""
    from datetime import datetime, timedelta
    t0 = datetime.fromisoformat(inicio)
    for k, b in enumerate(plan["bloques"]):
        empieza = t0 + timedelta(seconds=paso_s * k)
        datos = {"bloque": b, "intento": 1, "inicio_utc": empieza.isoformat(),
                 "fin_utc": (empieza + timedelta(seconds=300)).isoformat(), "segundos_totales": 300.0,
                 "iteraciones_por_segundo": {brazo: ips(k) for brazo in b["brazos"]},
                 "sonda_inicio": {"iteraciones": 400, "segundos": sonda(k), "cpu_s": sonda(k)},
                 "sonda_fin": {"iteraciones": 400, "segundos": sonda(k) * 1.01, "cpu_s": sonda(k)}}
        (Path(raiz) / "bloques" / b["id"] / "final" / "bloque.json").write_text(json.dumps(datos), encoding="utf-8")


class MarcasYEstabilidad(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        tmp = Path(cls.tmp.name)
        cls.raiz = tmp / "c"
        cls.instancias, cls.plan = _escribir_olist_dos_estratos(cls.raiz, [i % 2 == 0 for i in range(N_INST)])
        # Sondas más lentas en la segunda hora y razón de ips que baja (deriva).
        escribir_bloques_json(cls.raiz, cls.plan, sonda=lambda k: 0.29 if k < 6 else 0.33,
                              ips=lambda k: 50.0 if k < 6 else 45.0)
        cls.marcados = {"olist-sp-100-test-000__s100000": {"repetir": [], "marcar": ["hgs: CPU sobre pared 0.700 < 0.85"]},
                        "olist-sp-100-test-001__s100001": {"repetir": [], "marcar": ["sonda lenta"]},
                        "olist-sp-500-test-005__s100005": {"repetir": ["suspensión de 30.0 s"], "marcar": []}}
        bloques = {b["id"]: cls.marcados.get(b["id"], {"repetir": [], "marcar": []}) for b in cls.plan["bloques"]}
        cls.marcas = escribir_marcas(cls.raiz, bloques)
        cls.res = av.analizar([cls.raiz], None, tmp / "s", resolver=lambda n: cls.instancias[n], remuestreos=100,
                              remuestreos_sens=30, con_figuras=False, marcas=[cls.marcas])
        cls.salida = tmp / "s"
        cls.informe = (tmp / "s" / "INFORME_V3.md").read_text(encoding="utf-8")

    def test_corridas_llevan_la_marca_de_su_bloque(self):
        _, filas = leer_csv(self.salida / "corridas_v3.csv")
        for f in filas:
            esperado = f["bloque"] in self.marcados
            self.assertEqual(f["marcado"], str(esperado), f["bloque"])
        motivos = {f["motivos_marca"] for f in filas if f["bloque"] == "olist-sp-500-test-005__s100005"}
        self.assertEqual(motivos, {"repetir: suspensión de 30.0 s"})

    def test_familia_primaria_sin_bloques_marcados_es_exploratoria(self):
        columnas, filas = leer_csv(self.salida / "contrastes_primarios_sin_marcados.csv")
        self.assertEqual(columnas, av.COLUMNAS_CONTRASTE)
        self.assertEqual(len(filas), 16)
        por = {(f["estrato"], f["tratamiento"], f["control"]): f for f in filas}
        for (estrato, trat, ctrl), f in por.items():
            n, faltan = (10, 2) if estrato == "sp-100" else (11, 1)
            self.assertEqual((int(f["n"]), int(f["pares_faltantes"]), f["m_familia"]), (n, faltan, "16"), (trat, ctrl))
        prim = [f for f in self.res["contrastes"] if f["familia"] == "primaria" and f["variante"] == 0]
        self.assertEqual({f["n"] for f in prim}, {12})                      # el análisis primario no cambia
        seccion = self.informe.split("## 12. Sensibilidad sin bloques marcados", 1)[1].split("\n## ", 1)[0]
        self.assertIn("exploratoria", seccion)
        self.assertIn("3 bloques", seccion)
        procedencia = json.loads((self.salida / "procedencia_analisis.json").read_text(encoding="utf-8"))
        self.assertIn(str(self.marcas), procedencia["entradas"])

    def test_sin_marcas_no_se_escribe(self):
        with tempfile.TemporaryDirectory() as tmp:
            av.analizar([self.raiz], None, Path(tmp) / "s", resolver=lambda n: self.instancias[n], remuestreos=20,
                        remuestreos_sens=10, con_figuras=False)
            self.assertFalse((Path(tmp) / "s" / "contrastes_primarios_sin_marcados.csv").exists())
            _, filas = leer_csv(Path(tmp) / "s" / "corridas_v3.csv")
            self.assertEqual({f["marcado"] for f in filas}, {""})
            informe = (Path(tmp) / "s" / "INFORME_V3.md").read_text(encoding="utf-8")
            self.assertIn("No se entregaron marcas de condiciones", informe)

    def test_marcas_de_otra_campana_o_ausentes_fallan(self):
        with tempfile.TemporaryDirectory() as tmp:
            ajena = Path(tmp) / "marcas.json"
            datos = json.loads(self.marcas.read_text(encoding="utf-8"))
            datos["plan_sha256"] = "0" * 64
            ajena.write_text(json.dumps(datos), encoding="utf-8")
            for ruta in (ajena, Path(tmp) / "no_existe.json"):
                with self.assertRaises(av.MarcasInvalidas):
                    av.analizar([self.raiz], None, Path(tmp) / "s", resolver=lambda n: self.instancias[n],
                                remuestreos=20, remuestreos_sens=10, con_figuras=False, marcas=[ruta])

    def test_estabilidad_de_la_maquina_por_bloque_y_por_hora(self):
        # R20 (parte de análisis): sonda de cada bloque y razón de las ips de HGS-def frente a su grupo (estrato en
        # Olist, instancia en CVRPLIB), por hora desde el primer bloque. Descriptiva.
        columnas, filas = leer_csv(self.salida / "bloques_v3.csv")
        self.assertEqual(columnas, av.COLUMNAS_BLOQUES)
        self.assertEqual(len(filas), 2 * N_INST)
        primero = next(f for f in filas if f["bloque"] == "olist-sp-100-test-000__s100000")
        self.assertEqual((primero["hora"], primero["sonda_inicio_s"], primero["marcado"]), ("0", "0.29", "True"))
        horas = {f["hora"] for f in filas}
        self.assertEqual(horas, {"0", "1", "2", "3"})                        # 24 bloques cada 10 minutos
        seccion = self.informe.split("## 13. Estabilidad de la máquina", 1)[1].split("\n## ", 1)[0]
        self.assertIn("descriptiva", seccion)
        self.assertIn("estabilidad.json", seccion)
        estabilidad = self.res["estabilidad"]
        self.assertAlmostEqual(estabilidad["sonda"]["primera_hora_s"], 0.29 * 1.005)
        self.assertGreater(estabilidad["sonda"]["deriva"], 1.0)
        self.assertLess(estabilidad["razon_ips"]["ultima_hora"], estabilidad["razon_ips"]["primera_hora"])

    def test_sin_bloque_json_la_tabla_queda_vacia(self):
        with tempfile.TemporaryDirectory() as tmp:
            instancias, _ = _escribir_olist_dos_estratos(Path(tmp) / "c")
            av.analizar([Path(tmp) / "c"], None, Path(tmp) / "s", resolver=lambda n: instancias[n], remuestreos=20,
                        remuestreos_sens=10, con_figuras=False)
            columnas, filas = leer_csv(Path(tmp) / "s" / "bloques_v3.csv")
            self.assertEqual((columnas, len(filas)), (av.COLUMNAS_BLOQUES, 2 * N_INST))
            self.assertEqual({f["sonda_inicio_s"] for f in filas}, {""})


class LecturaRS8(unittest.TestCase):
    def test_el_parrafo_de_lectura_de_rs8_remite_al_registro_a(self):
        # b1: el párrafo "Lectura" del control RS8 solo describía "mejora"; ahora remite a la regla del registro a de
        # la revisión 3.4 y cubre las cuatro etiquetas, HGS-RC8 frente a HGS-RS8 y la redacción de H1.
        fila = {"familia": "secundaria", "variante": 0, "metrica": "gap@6", "n": 12, "banco": "olist",
                "estrato": "sp-100", "t": 6.0, "tratamiento": "km8-hgs", "control": "rs8-hgs", "hipotesis": "H1",
                "decision": "inconcluso"}
        texto = av.generar_informe([], {}, [fila], [], [], [], [], {"por_protocolo": []})
        seccion = texto.split("### Control RS8", 1)[1].split("\n## ", 1)[0]
        for esperado in ("registro a de la revisión 3.4", "\"mejora\"", "\"empeora\"", "\"sin efecto práctico\"",
                         "\"inconcluso\"", "HGS-RC8 frente a HGS-RS8", "H1", "registro c4", "no cambian m"):
            self.assertIn(esperado, seccion)
        self.assertNotIn("Lectura: una mejora de KM8, DB8 o RC8 frente al RS8 de su nivel indica", seccion)


# --- Prueba 38: sin eventos de 32 bits, las salidas son las de f28e895 salvo lo nuevo documentado ------------------

RUTA_F28E895 = Path(__file__).resolve().parent / "caracterizacion" / "analizar_v3_f28e895.py"
SHA256_F28E895 = "200dd6764313f9778b124550a3f60caa2efa11f91dbc7119889531fdbc12079b"   # blob de codigo/analizar_v3.py


def modulo_f28e895():
    """analizar_v3.py tal como estaba en f28e895 (copia byte a byte del blob, con su SHA-256 fijado)."""
    import hashlib
    import importlib.util
    if hashlib.sha256(RUTA_F28E895.read_bytes()).hexdigest() != SHA256_F28E895:
        raise AssertionError(f"{RUTA_F28E895} no es el blob de f28e895")
    import sys
    if "analizar_v3_f28e895" in sys.modules:
        return sys.modules["analizar_v3_f28e895"]
    spec = importlib.util.spec_from_file_location("analizar_v3_f28e895", RUTA_F28E895)
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = modulo          # las dataclasses con anotaciones diferidas lo necesitan
    spec.loader.exec_module(modulo)
    return modulo


def _escribir_integral(tmp):
    """Las campañas de Integral.test_extremo_a_extremo (Olist con un ACS infactible, CVRPLIB con réplicas y la
    congelada): {nombre: instancia}, [olist, cvrp] y la congelada."""
    tmp = Path(tmp)
    olist = [instancia(f"olist-sp-100-test-{i:03d}", reference=REF) for i in range(1, 9)]
    brazos = ["hgs", "km8-hgs", "db8-hgs", "rc8-hgs", "acs", "km1-acs", "db1-acs", "rc1-acs"]

    def gen_olist(inst, brazo, r, k):
        rapido = brazo in ("km8-hgs", "db8-hgs", "km1-acs", "db1-acs")
        eventos = [(0.8 if rapido else 3.0, MALAS), (2.0 if rapido else 5.0, BUENAS)]
        if brazo == "acs" and k == 0:
            eventos = []
        prep = 0.5 if brazo.startswith(("km8", "db8")) else 0.0
        return fila(inst, brazo, r, eventos, prep=prep, inyectada=True if prep else None)

    cvrp = [instancia("X-n5-k2", reference=REF), instancia("X-n6-k2", reference=REF)]
    escribir_campana(tmp / "olist", "olist", olist, brazos, [100001], [1, 6, 20], gen_olist)
    escribir_campana(tmp / "cvrp", "cvrplib", cvrp, ["hgs", "acs"], [201, 202], [2, 8, 20],
                     lambda inst, brazo, r, k: fila(inst, brazo, r, [(0.5, MALAS), (4.0 + (r % 2), BUENAS)],
                                                    iteraciones=2000))
    escribir_campana(tmp / "frozen", "cvrplib", cvrp, ["hgs", "acs"], [201, 202], [2, 8, 20],
                     lambda inst, brazo, r, k: fila(inst, brazo, r, [(0.5, MALAS), (4.0, BUENAS)], iteraciones=1800))
    for carpeta in list((tmp / "frozen" / "bloques").glob("*/final")):
        destino = carpeta.parent / "datos-abc" / "20s"
        destino.parent.mkdir()
        carpeta.rename(destino)
    return {i.name: i for i in olist + cvrp}, [tmp / "olist", tmp / "cvrp"], tmp / "frozen"


# Líneas del informe de f28e895 que la ronda final reemplaza a propósito (b1: el párrafo de lectura del control RS8).
LINEAS_REEMPLAZADAS = ("RS8 toma las 8 últimas de las 25 soluciones aleatorias",)


class RegresionF28e895(unittest.TestCase):
    """Con campañas sintéticas sin eventos de 32 bits, cada tabla y el informe coinciden con los de f28e895, salvo las
    columnas, las filas y las secciones nuevas documentadas: las columnas de f28e895 aparecen en el mismo orden y con
    los mismos valores; la etiqueta solo puede agregar rótulos; las filas nuevas son las de los subconjuntos nuevos de
    EARLI, las de CVRPLIB por instancia de la fidelidad y las de Clarke-Wright de la reproducibilidad; y las líneas del
    informe de f28e895 están todas, en orden, salvo LINEAS_REEMPLAZADAS."""

    @classmethod
    def setUpClass(cls):
        cls.viejo = modulo_f28e895()
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.tmp_path = Path(cls.tmp.name)

    def correr(self, nombre, campanas, congelada, resolver, remuestreos, remuestreos_sens):
        salidas = {}
        for etiqueta, modulo in (("vieja", self.viejo), ("nueva", av)):
            salida = self.tmp_path / nombre / etiqueta
            modulo.analizar(campanas, congelada, salida, resolver=resolver, remuestreos=remuestreos,
                            remuestreos_sens=remuestreos_sens, con_figuras=False)
            salidas[etiqueta] = salida
        return salidas["vieja"], salidas["nueva"]

    @staticmethod
    def filtrar(nombre, filas_nuevas, filas_viejas):
        if nombre == "vistas_earli.csv":
            return [f for f in filas_nuevas if f.get("subconjunto") in (None, "", "curvas_sin_rs8")]
        if nombre == "inyeccion.csv":
            return [f for f in filas_nuevas if not f.get("instancia")]
        if nombre == "reproducibilidad.csv":
            claves = {(f["tipo"], f["metodo"]) for f in filas_viejas}
            return [f for f in filas_nuevas if (f["tipo"], f["metodo"]) in claves]
        return filas_nuevas

    def comparar(self, vieja, nueva):
        nombres = sorted(p.name for p in vieja.glob("*.csv"))
        self.assertTrue(nombres)
        for nombre in nombres:
            with self.subTest(csv=nombre):
                cv, fv = leer_csv(vieja / nombre)
                cn, fn = leer_csv(nueva / nombre)
                self.assertEqual([c for c in cn if c in cv], cv)              # mismas columnas, en el mismo orden
                fn = self.filtrar(nombre, fn, fv)
                self.assertEqual(len(fn), len(fv))
                for a, b in zip(fv, fn):
                    for c in cv:
                        if c == "etiqueta":
                            self.assertTrue(b[c].startswith(a[c]), (a[c], b[c]))
                        else:
                            self.assertEqual(b[c], a[c], (nombre, c, a))
        lineas_v = (vieja / "INFORME_V3.md").read_text(encoding="utf-8").splitlines()
        lineas_n = (nueva / "INFORME_V3.md").read_text(encoding="utf-8").splitlines()
        posicion = 0
        for linea in lineas_v:
            try:
                posicion = lineas_n.index(linea, posicion) + 1
            except ValueError:
                self.assertTrue(linea.startswith(LINEAS_REEMPLAZADAS), f"falta en el informe nuevo: {linea[:160]}")

    def test_sin_eventos_salidas_identicas_a_f28e895(self):
        instancias, _ = _escribir_olist_dos_estratos(self.tmp_path / "a", [i % 2 == 0 for i in range(N_INST)])
        self.comparar(*self.correr("a", [self.tmp_path / "a"], None, lambda n: instancias[n], 200, 50))
        instancias, _ = _escribir_olist_dos_estratos(self.tmp_path / "b", nivel="20", con_familia=True, con_rs8=True)
        self.comparar(*self.correr("b", [self.tmp_path / "b"], None, lambda n: instancias[n], 200, 50))

    def test_sin_eventos_extremo_a_extremo_con_cvrplib_y_congelada_identico_a_f28e895(self):
        todas, campanas, congelada = _escribir_integral(self.tmp_path / "integral")
        self.comparar(*self.correr("integral", campanas, congelada, lambda n: todas[n], 300, 100))


if __name__ == "__main__":
    unittest.main()

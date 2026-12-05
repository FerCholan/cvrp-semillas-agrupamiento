"""Pruebas de calcular_sigma_g2 (registro c6 del protocolo, descriptivo por D-1) con datos sintéticos de σ conocida."""
import hashlib
import json
import math
import tempfile
import unittest
from pathlib import Path

import numpy as np

import calcular_sigma_g2 as cs
from test_analizar_piloto_g2 import con_evento_srex, escribir_campana_g2, fila, nombre

BASES = ("hgs", "rc8-hgs", "km8-hgs", "db8-hgs")


def filas_fidelidad(brechas, sufijo="+cal"):
    """brechas: {estrato: {base: [brecha a 6 s por instancia, o None si la corrida no es factible a los 6 s]}}.

    La referencia de cada instancia es 100: una corrida de Clarke-Wright dirigido con costo 100 a los 0,1 s, y todas
    las demás cuestan 100 o más. Una corrida infactible a 6 s encuentra su primera factible a los 7 s (costo 150)."""
    filas = []
    for est, por_brazo in brechas.items():
        n = len(next(iter(por_brazo.values())))
        for i in range(n):
            filas.append(fila(nombre(est, i), "clarke-wright-dirigido", [(0.1, 100.0)]))
            for base, valores in por_brazo.items():
                brecha = valores[i]
                eventos = [(1.0, 100.0 + brecha)] if brecha is not None else [(7.0, 150.0)]
                filas.append(fila(nombre(est, i), base + sufijo, eventos))
    return filas


def campana(filas, raiz="campanas/g2/fidelidad_olist"):
    return {"raiz": raiz, "plan": {"banco": "olist"}, "filas": filas, "calibracion": None, "marcas": None}


def contraste(res, estrato, tratamiento, control):
    return next(c for c in res["contrastes"] if (c["estrato"], c["tratamiento"], c["control"])
                == (estrato, tratamiento, control))


class Receta(unittest.TestCase):
    def test_sigma_conocida_con_ddof_1(self):
        # d = KM8 - control en las instancias factibles a 6 s: σ es la desviación estándar muestral (n - 1).
        brechas = {"sp-100": {"hgs": [0.0] * 8, "rc8-hgs": [1.0, 1.0, 1.0, 1.0, 5.0, 5.0, 5.0, 5.0],
                              "km8-hgs": [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0], "db8-hgs": [3.0] * 8},
                   "sp-500": {"hgs": [2.0] * 7 + [10.0], "rc8-hgs": [2.0] * 8, "km8-hgs": [2.0] * 8,
                              "db8-hgs": [2.0] * 8}}
        res = cs.calcular(campana(filas_fidelidad(brechas)), "calibrada")
        esperados = {("sp-100", "hgs+cal"): [1, 2, 3, 4, 5, 6, 7, 8], ("sp-100", "rc8-hgs+cal"): [0, 1, 2, 3, 0, 1, 2, 3],
                     ("sp-500", "hgs+cal"): [0] * 7 + [-8], ("sp-500", "rc8-hgs+cal"): [0] * 8}
        for (est, control), d in esperados.items():
            c = contraste(res, est, "km8-hgs+cal", control)
            self.assertEqual((c["estado"], c["n"], c["papel"]), ("estimado", 8, "receta_c6"))
            self.assertAlmostEqual(c["sigma_pp"], float(np.std(d, ddof=1)))
            self.assertAlmostEqual(c["media_pp"], float(np.mean(d)))
            self.assertEqual([round(x["d_pp"], 9) for x in c["d"]], [float(v) for v in d])
            self.assertEqual((c["pares_excluidos_infactibles"], c["pares_excluidos_32b"]), (0, 0))
        self.assertAlmostEqual(contraste(res, "sp-100", "km8-hgs+cal", "hgs+cal")["sigma_pp"], math.sqrt(6))
        self.assertAlmostEqual(contraste(res, "sp-100", "km8-hgs+cal", "rc8-hgs+cal")["sigma_pp"], math.sqrt(10 / 7))
        self.assertAlmostEqual(contraste(res, "sp-500", "km8-hgs+cal", "hgs+cal")["sigma_pp"], math.sqrt(8))
        self.assertEqual(contraste(res, "sp-500", "km8-hgs+cal", "rc8-hgs+cal")["sigma_pp"], 0.0)
        self.assertAlmostEqual(res["mayor_sigma_pp"], math.sqrt(8))
        self.assertFalse(res["algun_no_estimable"])
        self.assertEqual([c["papel"] for c in res["contrastes"]].count("receta_c6"), 4)
        json.dumps(res)

    def test_excluye_infactibles_a_6s_y_lecturas_sin_certificar_y_los_cuenta(self):
        # Pares con alguno infactible a 6 s: se excluyen y se cuentan. Revisión 3.5: una lectura de 6 s sin certificar
        # (t_cert < 6) también se excluye, con su propia cuenta.
        brechas = {"sp-100": {"hgs": [0.0] * 8, "rc8-hgs": [0.0] * 8, "km8-hgs": [None] + [1.0] * 7,
                              "db8-hgs": [0.0] * 8}}
        filas = filas_fidelidad(brechas)
        for f in filas:
            if f["metodo"] == "hgs+cal" and f["instancia"] == nombre("sp-100", 1):
                con_evento_srex(f, 5.0)
        res = cs.calcular(campana(filas), "calibrada")
        c = contraste(res, "sp-100", "km8-hgs+cal", "hgs+cal")
        self.assertEqual((c["n"], c["pares_excluidos_infactibles"], c["pares_excluidos_32b"]), (6, 1, 1))
        c = contraste(res, "sp-100", "km8-hgs+cal", "rc8-hgs+cal")
        self.assertEqual((c["n"], c["pares_excluidos_infactibles"], c["pares_excluidos_32b"]), (7, 1, 0))
        self.assertEqual(c["sigma_pp"], 0.0)
        # Un evento después de los 6 s no quita el par.
        filas = filas_fidelidad(brechas)
        for f in filas:
            if f["metodo"] == "km8-hgs+cal" and f["instancia"] == nombre("sp-100", 2):
                con_evento_srex(f, 12.0)
        self.assertEqual(contraste(cs.calcular(campana(filas), "calibrada"), "sp-100", "km8-hgs+cal", "hgs+cal")["n"], 7)

    def test_con_menos_de_2_pares_no_es_estimable(self):
        brechas = {"sp-100": {"hgs": [0.0, 0.0], "rc8-hgs": [0.0, None], "km8-hgs": [1.0, 2.0], "db8-hgs": [0.0, 0.0]},
                   "sp-500": {"hgs": [0.0], "rc8-hgs": [0.0], "km8-hgs": [1.0], "db8-hgs": [0.0]}}
        res = cs.calcular(campana(filas_fidelidad(brechas)), "calibrada")
        self.assertEqual(contraste(res, "sp-100", "km8-hgs+cal", "hgs+cal")["estado"], "estimado")
        for est, control in (("sp-100", "rc8-hgs+cal"), ("sp-500", "hgs+cal"), ("sp-500", "rc8-hgs+cal")):
            c = contraste(res, est, "km8-hgs+cal", control)
            self.assertEqual((c["estado"], c["sigma_pp"]), ("no_estimable", None))
        self.assertTrue(res["algun_no_estimable"])
        self.assertAlmostEqual(res["mayor_sigma_pp"], float(np.std([1.0, 2.0], ddof=1)))
        # Sin ninguna fila de un estrato primario, sus contrastes tampoco son estimables (n = 0).
        res = cs.calcular(campana(filas_fidelidad({"sp-100": brechas["sp-100"]})), "calibrada")
        self.assertEqual((contraste(res, "sp-500", "km8-hgs+cal", "hgs+cal")["estado"],
                          contraste(res, "sp-500", "km8-hgs+cal", "hgs+cal")["n"]), ("no_estimable", 0))

    def test_referencia_es_el_menor_costo_a_20s_de_todas_las_corridas_con_la_matriz_de_evaluacion(self):
        brechas = {"sp-100": {"hgs": [0.0, 0.0], "rc8-hgs": [0.0, 0.0], "km8-hgs": [1.0, 1.0], "db8-hgs": [0.0, 0.0]}}
        filas = filas_fidelidad(brechas)
        acs = fila(nombre("sp-100", 0), "acs", [(15.0, 2000.0)])
        acs["costo_eval"] = 99.0                      # escala de la matriz de evaluación: 99 / 2000
        filas.append(acs)
        filas.append(fila(nombre("sp-100", 1), "acs", [(21.0, 50.0)]))     # después de los 20 s: no cuenta
        res = cs.calcular(campana(filas), "calibrada")
        self.assertEqual(res["referencias"], {nombre("sp-100", 0): 99.0, nombre("sp-100", 1): 100.0})
        d = contraste(res, "sp-100", "km8-hgs+cal", "hgs+cal")["d"]
        self.assertAlmostEqual(d[0]["d_pp"], 100.0 * (101.0 / 99.0 - 1.0) - 100.0 * (100.0 / 99.0 - 1.0))
        self.assertAlmostEqual(d[1]["d_pp"], 1.0)

    def test_db8_es_descriptivo_el_resultado_no_dispara_nada_y_el_nivel_20_usa_los_brazos_sin_cal(self):
        brechas = {"sp-100": {"hgs": [0.0] * 3, "rc8-hgs": [0.0] * 3, "km8-hgs": [1.0, 2.0, 3.0],
                              "db8-hgs": [2.0, 4.0, 6.0]}}
        res = cs.calcular(campana(filas_fidelidad(brechas, sufijo="")), "20")
        self.assertTrue(res["descriptivo"])
        self.assertIn("D-1", res["motivo"])
        # Enmienda c10.25 (02/12/2026): la evaluación corre 128 instancias de prueba de SP-100 y de SP-500, no las 256
        # de D-1. σ sigue siendo descriptivo.
        self.assertIn("c10.25", res["motivo"])
        self.assertIn("128 instancias de prueba", res["motivo"])
        self.assertNotIn("ya tienen 256", res["motivo"])
        self.assertEqual(res["nivel"], "20")
        self.assertFalse({"disparo", "dispara", "ampliar", "decision", "decisiones_finales"} & set(res))
        db8 = contraste(res, "sp-100", "db8-hgs", "hgs")
        self.assertEqual((db8["papel"], db8["n"]), ("descriptivo_db8", 3))
        self.assertAlmostEqual(db8["sigma_pp"], 2.0)
        self.assertAlmostEqual(contraste(res, "sp-100", "km8-hgs", "rc8-hgs")["sigma_pp"], 1.0)
        self.assertEqual({(c["tratamiento"], c["control"]) for c in res["contrastes"]},
                         {(t, c) for t in ("km8-hgs", "db8-hgs") for c in ("hgs", "rc8-hgs")})
        # El mayor σ es solo el de la receta (KM8), no el de DB8.
        self.assertAlmostEqual(res["mayor_sigma_pp"], 1.0)
        with self.assertRaises(ValueError):
            cs.calcular(campana([]), "otro")

    def test_otros_estratos_y_cvrplib_no_entran(self):
        brechas = {"sp-100": {"hgs": [0.0] * 3, "rc8-hgs": [0.0] * 3, "km8-hgs": [1.0, 2.0, 3.0],
                              "db8-hgs": [0.0] * 3},
                   "rio-100": {"hgs": [0.0] * 3, "rc8-hgs": [0.0] * 3, "km8-hgs": [9.0, 0.0, 9.0],
                               "db8-hgs": [0.0] * 3}}
        filas = filas_fidelidad(brechas) + [fila("X-n120-k6", "km8-hgs+cal", [(1.0, 5.0)])]
        res = cs.calcular(campana(filas), "calibrada")
        self.assertEqual({c["estrato"] for c in res["contrastes"]}, {"sp-100", "sp-500"})
        self.assertNotIn(nombre("rio-100", 0), res["referencias"])
        self.assertAlmostEqual(contraste(res, "sp-100", "km8-hgs+cal", "hgs+cal")["sigma_pp"], 1.0)


class LineaDeComandos(unittest.TestCase):
    def test_campana_falsa_por_linea_de_comandos_y_seccion_del_informe(self):
        brechas = {"sp-100": {"hgs": [0.0] * 4, "rc8-hgs": [0.0] * 4, "km8-hgs": [1.0, 2.0, 3.0, 4.0],
                              "db8-hgs": [0.0] * 4},
                   "sp-500": {"hgs": [0.0] * 4, "rc8-hgs": [1.0] * 4, "km8-hgs": [1.0] * 4, "db8-hgs": [1.0] * 4}}
        with tempfile.TemporaryDirectory() as tmp:
            raiz = escribir_campana_g2(Path(tmp) / "fidelidad_olist", filas_fidelidad(brechas))
            salida = Path(tmp) / "sigma_g2.json"
            cs.main(["--campana", str(raiz), "--nivel", "calibrada", "--salida", str(salida)])
            res = json.loads(salida.read_text(encoding="utf-8"))
            plan_sha = hashlib.sha256((raiz / "PLAN_V3.json").read_bytes()).hexdigest()
        self.assertEqual(res["plan_sha256"], plan_sha)
        self.assertTrue(res["campana"].endswith("fidelidad_olist"))
        self.assertEqual((res["punto_s"], res["referencia_s"]), (6.0, 20.0))
        self.assertAlmostEqual(contraste(res, "sp-100", "km8-hgs+cal", "hgs+cal")["sigma_pp"],
                               float(np.std([1, 2, 3, 4], ddof=1)))
        texto = "\n".join(cs.informe(res))
        for fragmento in ("registro c6", "D-1", "descriptivo", "sigma_pp", "km8-hgs+cal", "rc8-hgs+cal",
                          "pares_excluidos_infactibles", "pares_excluidos_32b"):
            self.assertIn(fragmento, texto)
        self.assertNotIn("\u2014", texto)
        self.assertNotIn("\u2013", texto)

    def test_informe_de_un_calculo_con_error(self):
        texto = "\n".join(cs.informe({"estado": "error", "error": "RuntimeError('x')", "descriptivo": True}))
        self.assertIn("RuntimeError('x')", texto)
        self.assertIn("no se pudo calcular", texto)


if __name__ == "__main__":
    unittest.main()

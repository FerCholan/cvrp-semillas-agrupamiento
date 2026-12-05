import json
import tempfile
import unittest
from pathlib import Path

import verificar_reutilizacion as v


def fila(metodo, costo, eventos, inst="I", sem=1):
    return {"instancia": inst, "metodo": metodo, "semilla": sem, "costo": costo,
            "detalle": {"mejor_factible": [{"segundos": t, "costo": c, "rutas": []}
                                           for t, c in eventos]}}


def escribir(raiz, bloque, presupuesto, filas):
    d = Path(raiz, "bloques", bloque, "datos-abc", f"{presupuesto}s")
    d.mkdir(parents=True, exist_ok=True)
    with open(d / "soluciones.jsonl", "w", encoding="utf-8") as f:
        for r in filas:
            f.write(json.dumps(r) + "\n")


LARGA = [(0.1, 100), (1.0, 90), (5.0, 80), (15.0, 70)]


class TestPares(unittest.TestCase):
    def test_prefijo_y_anytime_coinciden(self):
        corta = fila("hgs", 90, [(0.12, 100), (1.1, 90)])
        larga = fila("hgs", 70, LARGA)
        a = v.analizar_par(corta, larga, 2)
        self.assertTrue(a["prefijo"])
        self.assertTrue(a["coincide"])
        self.assertEqual(a["costo_larga_en_limite"], 90)
        self.assertAlmostEqual(a["desfases_s"][1], 0.1)

    def test_discrepancia_explicada_por_prefijo(self):
        corta = fila("hgs", 100, [(0.12, 100)])
        larga = fila("hgs", 70, LARGA)
        a = v.analizar_par(corta, larga, 2)
        self.assertTrue(a["prefijo"])
        self.assertFalse(a["coincide"])
        self.assertEqual(a["diferencia"], 10)
        self.assertTrue(a["explicada_por_prefijo"])

    def test_violacion_de_prefijo(self):
        corta = fila("hgs", 95, [(0.1, 100), (1.0, 95)])
        a = v.analizar_par(corta, fila("hgs", 70, LARGA), 2)
        self.assertFalse(a["prefijo"])
        self.assertFalse(a["explicada_por_prefijo"])

    def test_traza_corta_mas_larga_que_larga_viola(self):
        corta = fila("hgs", 1, [(0.1, 100)] + [(1.0, 90)] * 5)
        a = v.analizar_par(corta, fila("hgs", 70, LARGA), 2)
        self.assertFalse(a["prefijo"])

    def test_incumbente_en(self):
        self.assertIsNone(v.incumbente_en([(3.0, 5)], 2))
        self.assertEqual(v.incumbente_en([(1.0, 7), (3.0, 5)], 2), 7)

    def test_resumen_desfases(self):
        r = v.resumir_desfases([0.0, 0.1, -0.1])
        self.assertEqual(r["n"], 3)
        self.assertAlmostEqual(r["mediana"], 0.0)
        self.assertEqual(v.resumir_desfases([])["n"], 0)


class TestCampana(unittest.TestCase):
    def armar(self, raiz, rompe_acs=False, cw_distinto=False):
        escribir(raiz, "000", 20, [fila("hgs", 70, LARGA), fila("acs", 70, LARGA),
                                   fila("clarke-wright", 500, [])])
        escribir(raiz, "000", 2, [
            fila("hgs", 90, [(0.1, 100), (1.0, 90)]),
            fila("acs", 95 if rompe_acs else 90,
                 [(0.1, 100), (1.0, 95 if rompe_acs else 90)]),
            fila("clarke-wright", 500, [])])
        escribir(raiz, "000", 8, [
            fila("hgs", 80, [(0.1, 100), (1.0, 90), (5.1, 80)]),
            fila("acs", 80, [(0.1, 100), (1.0, 90), (5.1, 80)]),
            fila("clarke-wright", 501 if cw_distinto else 500, [])])

    def test_todo_reutilizable(self):
        with tempfile.TemporaryDirectory() as t:
            self.armar(t)
            res = v.verificar(t)
            for m in ("hgs", "acs", "clarke-wright"):
                self.assertEqual(res[m]["veredicto"], "reutilizable", m)
            self.assertEqual(res["hgs"]["por_presupuesto"]["8"]["anytime_fraccion"], 1.0)

    def test_acs_no_reutilizable_con_razon(self):
        with tempfile.TemporaryDirectory() as t:
            self.armar(t, rompe_acs=True)
            res = v.verificar(t)
            self.assertEqual(res["acs"]["veredicto"], "no reutilizable")
            self.assertTrue(res["acs"]["razones"])
            self.assertEqual(res["hgs"]["veredicto"], "reutilizable")
            self.assertEqual(len(res["acs"]["por_presupuesto"]["2"]["violaciones_prefijo"]), 1)

    def test_clarke_wright_costo_cambia(self):
        with tempfile.TemporaryDirectory() as t:
            self.armar(t, cw_distinto=True)
            self.assertEqual(v.verificar(t)["clarke-wright"]["veredicto"], "no reutilizable")

    def test_main_escribe_salidas_sin_rayas(self):
        with tempfile.TemporaryDirectory() as t, tempfile.TemporaryDirectory() as s:
            self.armar(t)
            v.main(["--campana", t, "--salida", s])
            self.assertTrue(Path(s, "reutilizacion.json").exists())
            md = Path(s, "reutilizacion.md").read_text(encoding="utf-8")
            self.assertNotIn("—", md)
            self.assertIn("reutilizable", md)

    def test_sin_datos_no_reutilizable(self):
        with tempfile.TemporaryDirectory() as t:
            res = v.verificar(t)
            self.assertEqual(res["hgs"]["veredicto"], "no reutilizable")


if __name__ == "__main__":
    unittest.main()

"""Pruebas de los límites temporales y del validador independiente del análisis."""

import copy
import json
from pathlib import Path
import tempfile
import unittest

from analizar_comparacion import (
    Problem, analyse_batches, analyse_row, compare_pair, paired_comparisons,
    read_problem, report, summarize,
)


def problem():
    return Problem("T-n4-k2", [(0, 0), (1, 0), (2, 0), (0, 2)], [0, 1, 1, 1], 2, 2, 8)


def metadata():
    return {"instancias": ["T-n4-k2"], "metodos": ["hgs"], "semillas": [11],
            "presupuesto_s": 2.0, "presupuesto_iteraciones": None}


def row():
    return {"instancia": "T-n4-k2", "metodo": "hgs", "semilla": 11,
            "estado": "terminada", "factible": True, "faltas": [], "costo": 8,
            "referencia": 8, "vehiculos": 2, "limite_vehiculos": 2, "capacidad": 2,
            "segundos": 2.02, "rutas": [[1, 2], [3]], "cargas": [2, 1],
            "detalle": {"mejor_factible": [
                {"segundos": 0.5, "costo": 9, "rutas": [[1, 3], [2]]},
                {"segundos": 2.01, "costo": 8, "rutas": [[1, 2], [3]]},
            ]}}


def write_fixture(root):
    (root / "T-n4-k2.vrp").write_text(
        "NAME : T-n4-k2\nTYPE : CVRP\nDIMENSION : 4\nEDGE_WEIGHT_TYPE : EUC_2D\n"
        "CAPACITY : 2\nNODE_COORD_SECTION\n1 0 0\n2 1 0\n3 2 0\n4 0 2\n"
        "DEMAND_SECTION\n1 0\n2 1\n3 1\n4 1\nDEPOT_SECTION\n1\n-1\nEOF\n",
        encoding="utf-8")
    (root / "T-n4-k2.sol").write_text("Route #1: 1 2\nRoute #2: 3\nCost 8\n", encoding="utf-8")


class DeadlineTest(unittest.TestCase):
    def test_late_improvement_does_not_replace_on_time_cost(self):
        result = analyse_row(row(), metadata(), problem(), "lote")
        self.assertTrue(result["factible_al_limite"])
        self.assertEqual(result["costo_al_limite"], 9)
        self.assertEqual(result["costo_final"], 8)
        self.assertEqual(result["brecha_al_limite_pct"], 12.5)

    def test_exact_boundary_accepted(self):
        raw = row()
        raw["detalle"]["mejor_factible"][-1]["segundos"] = 2.0
        self.assertEqual(analyse_row(raw, metadata(), problem(), "lote")["costo_al_limite"], 8)

    def test_only_late_solution_is_missing_at_deadline(self):
        raw = row()
        raw["detalle"]["mejor_factible"] = raw["detalle"]["mejor_factible"][-1:]
        result = analyse_row(raw, metadata(), problem(), "lote")
        self.assertFalse(result["factible_al_limite"])
        self.assertTrue(result["factible_final"])
        self.assertIsNone(result["brecha_al_limite_pct"])

    def test_absent_final_and_trace_remain_absent(self):
        raw = row()
        raw.update(factible=False, costo=None, rutas=None, cargas=[], vehiculos=None, detalle={})
        result = analyse_row(raw, metadata(), problem(), "lote")
        self.assertFalse(result["factible_al_limite"])
        self.assertIsNone(result["costo_al_limite"])

    def test_untraced_final_requires_on_time_completion(self):
        raw = row()
        raw["detalle"] = {}
        self.assertFalse(analyse_row(raw, metadata(), problem(), "lote")["factible_al_limite"])
        raw["segundos"] = 1.0
        self.assertTrue(analyse_row(raw, metadata(), problem(), "lote")["factible_al_limite"])

    def test_history_without_routes_is_labelled(self):
        raw = row()
        for point in raw["detalle"]["mejor_factible"]:
            del point["rutas"]
        result = analyse_row(raw, metadata(), problem(), "lote")
        self.assertEqual(result["evidencia_al_limite"], "traza_sin_rutas_intermedias")

    def test_strict_trace_checks_even_an_unselected_event(self):
        raw = row()
        del raw["detalle"]["mejor_factible"][-1]["rutas"]
        with self.assertRaisesRegex(ValueError, "evento sin rutas"):
            analyse_row(raw, {**metadata(), "trazas_verificables": True}, problem(), "lote")

    def test_strict_trace_preserves_submicrosecond_deadline(self):
        raw = row()
        raw["detalle"]["mejor_factible"][-1]["segundos"] = 2.0000001
        result = analyse_row(raw, {**metadata(), "trazas_verificables": True}, problem(), "lote")
        self.assertEqual(result["costo_al_limite"], 9)
        self.assertEqual(result["costo_final"], 8)


class IndependentValidatorTest(unittest.TestCase):
    def test_fleet_capacity_and_coverage(self):
        self.assertEqual(problem().validate([[1], [2], [3]])[2], ["flota"])
        self.assertEqual(problem().validate([[1, 2, 3]])[2], ["capacidad"])
        self.assertEqual(problem().validate([[1, 1], [3]])[2], ["cobertura"])

    def test_wrong_cost_rejected(self):
        raw = row()
        raw["costo"] = 7
        with self.assertRaisesRegex(ValueError, "costo, cargas"):
            analyse_row(raw, metadata(), problem(), "lote")

    def test_invalid_trace_route_rejected(self):
        raw = row()
        raw["detalle"]["mejor_factible"][0] = {"segundos": 0.5, "costo": 10, "rutas": [[1], [2], [3]]}
        with self.assertRaisesRegex(ValueError, "evento factible inválido"):
            analyse_row(raw, metadata(), problem(), "lote")

    def test_infeasible_final_not_promoted(self):
        raw = row()
        raw.update(rutas=[[1], [2], [3]], cargas=[1, 1, 1], costo=10,
                   factible=False, faltas=["flota"], vehiculos=3, detalle={}, segundos=1)
        result = analyse_row(raw, metadata(), problem(), "lote")
        self.assertFalse(result["factible_al_limite"])
        self.assertEqual(result["faltas_finales"], "flota")

    def test_reader_and_complete_batch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_fixture(root)
            self.assertEqual(read_problem(root, "T-n4-k2").reference, 8)
            (root / "corrida.json").write_text(json.dumps(metadata()), encoding="utf-8")
            (root / "soluciones.jsonl").write_text(json.dumps(row()) + "\n", encoding="utf-8")
            results, inputs = analyse_batches([root], root)
            self.assertEqual(len(results), 1)
            self.assertEqual(len(inputs), 4)
            (root / "soluciones.jsonl").write_text("", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "incompleto"):
                analyse_batches([root], root)


class InitializationEvidenceTest(unittest.TestCase):
    def setUp(self):
        self.meta = dict(metadata(), modo_inicializacion_hgs="acotado", fraccion_preparacion_hgs=0.2,
                         trazas_verificables=True)
        self.raw = row()
        self.raw.update(metodo="kmeans-hgs", iteraciones=3)
        self.raw["detalle"].update(modo_inicializacion_hgs="acotado", segundos_preparacion=0.2,
                                  limite_preparacion_s=0.4, reparacion="highs_1", segundos_reparacion=0.12,
                                  semilla_espacial="ausente", semilla_inyectada=False, respaldo_hgs=True,
                                  inicio_hgs_s=0.3)

    def result(self):
        return analyse_row(self.raw, self.meta, problem(), "lote")

    def test_missing_hgs_evidence_is_rejected_for_each_spatial_method(self):
        for method in ("kmeans-hgs", "dbscan-hgs", "centros-aleatorios-hgs"):
            with self.subTest(method=method):
                self.raw["metodo"] = method
                detail = self.raw["detalle"].copy()
                del detail["respaldo_hgs"]
                with self.assertRaisesRegex(ValueError, "Faltan campos"):
                    analyse_row(dict(self.raw, detalle=detail), self.meta, problem(), "lote")

    def test_historical_batch_without_mode_remains_readable(self):
        raw = dict(self.raw, detalle=row()["detalle"])
        result = analyse_row(raw, metadata(), problem(), "lote")
        self.assertIsNone(summarize([result])[0]["n_respaldo_hgs"])

    def test_fallback_may_enter_search_without_completing_an_iteration(self):
        self.raw["iteraciones"] = 0
        summary = summarize([self.result()])[0]
        self.assertEqual(summary["n_respaldo_hgs"], 1)
        self.assertEqual(summary["n_semillas_inyectadas"], 0)

    def test_available_proposal_with_expired_budget_may_or_may_not_be_injected(self):
        self.raw.update(estado="presupuesto_en_inicializacion", iteraciones=0)
        self.raw["detalle"].update(semilla_espacial="disponible", respaldo_hgs=False,
                                   inicio_hgs_s=None, costo_inicial=9)
        self.raw["detalle"]["mejor_factible"][0]["segundos"] = self.raw["detalle"]["segundos_preparacion"]
        for injected in (True, False):
            with self.subTest(injected=injected):
                self.raw["detalle"]["semilla_inyectada"] = injected
                result = self.result()
                self.assertEqual(result["semilla_inyectada"], injected)
                self.assertIsNone(result["inicio_hgs_s"])

    def test_first_route_must_match_the_recorded_seed_cost_and_time(self):
        detail = self.raw["detalle"]
        detail.update(semilla_espacial="disponible", semilla_inyectada=True, respaldo_hgs=False, costo_inicial=9)
        with self.assertRaisesRegex(ValueError, "evidencia de la propuesta"):
            self.result()
        detail["mejor_factible"][0]["segundos"] = detail["segundos_preparacion"]
        detail["costo_inicial"] = 8
        with self.assertRaisesRegex(ValueError, "evidencia de la propuesta"):
            self.result()

    def test_invalid_evidence_cannot_enter_summary(self):
        wrong = [
            {"limite_preparacion_s": 5},
            {"segundos_reparacion": 0.8},
            {"segundos_preparacion": float("nan")},
            {"semilla_espacial": "fuera_del_plazo_de_preparacion"},
            {"segundos_preparacion": 0.6, "semilla_espacial": "disponible"},
            {"semilla_inyectada": True},
            {"respaldo_hgs": 1},
            {"respaldo_hgs": False},
            {"inicio_hgs_s": None},
            {"inicio_hgs_s": 0.1},
            {"inicio_hgs_s": 2.01},
        ]
        for change in wrong:
            with self.subTest(change=change), self.assertRaises(ValueError):
                analyse_row(dict(self.raw, detalle={**self.raw["detalle"], **change}),
                            self.meta, problem(), "lote")
        del self.raw["detalle"]["segundos_reparacion"]
        with self.assertRaisesRegex(ValueError, "segundos_reparacion"):
            self.result()

    def test_report_of_development_mentions_only_participating_baselines(self):
        rows = [self.result(), analyse_row(row(), metadata(), problem(), "lote")]
        _, paired = paired_comparisons(rows)
        explanation = report(rows, summarize(rows), paired)
        self.assertNotIn("Clarke–Wright", explanation)
        self.assertNotIn("ACS", explanation)


class AggregationTest(unittest.TestCase):
    def test_missing_not_averaged_as_zero(self):
        good = analyse_row(row(), metadata(), problem(), "lote")
        missing = copy.deepcopy(good)
        missing.update(semilla=23, factible_al_limite=False, costo_al_limite=None, brecha_al_limite_pct=None)
        result = summarize([good, missing])[0]
        self.assertEqual(result["n_corridas"], 2)
        self.assertEqual(result["factibles_al_limite"], 1)
        self.assertEqual(result["brecha_media_solo_factibles_pct"], 12.5)

    def test_pair_feasibility_precedes_cost(self):
        good = {"factible_al_limite": True, "costo_al_limite": 100}
        bad = {"factible_al_limite": False, "costo_al_limite": None}
        self.assertEqual(compare_pair(good, bad), "victoria")
        self.assertEqual(compare_pair(bad, good), "derrota")
        self.assertEqual(compare_pair(bad, bad), "ambos_sin_factible")

    def test_deterministic_baseline_counted_once(self):
        hgs = analyse_row(row(), metadata(), problem(), "lote")
        other_seed = dict(hgs, semilla=23)
        cw = dict(hgs, metodo="clarke-wright", semilla=None)
        rows = [hgs, other_seed, cw]
        pairs, summary = paired_comparisons(rows)
        self.assertEqual(len(pairs), 2)
        self.assertEqual(summary[0]["n_pares"], 2)
        totals = {r["metodo"]: r["n_corridas"] for r in summarize(rows)}
        self.assertEqual(totals, {"clarke-wright": 1, "hgs": 2})


if __name__ == "__main__":
    unittest.main()

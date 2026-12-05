"""Regresiones para el presupuesto y el respaldo de HGS."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from threadpoolctl import threadpool_limits
import tomli

import piloto
from test_piloto_aco import options, tiny_instance


class FrozenDataTests(unittest.TestCase):
    def test_solver_parses_the_same_bytes_it_verified(self):
        name = "sintetica-n3-k1"
        contents = {
            name + ".vrp": (
                "NAME : sintetica-n3-k1\nTYPE : CVRP\nDIMENSION : 3\nEDGE_WEIGHT_TYPE : EUC_2D\n"
                "CAPACITY : 2\nNODE_COORD_SECTION\n1 0 0\n2 1 0\n3 2 0\n"
                "DEMAND_SECTION\n1 0\n2 1\n3 1\nDEPOT_SECTION\n1\n-1\nEOF\n"
            ).encode(),
            name + ".sol": b"Route #1: 1 2\nCost 4\n",
        }
        hashes = {filename: sha256(data).hexdigest() for filename, data in contents.items()}
        with TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            for filename, data in contents.items():
                (data_dir / filename).write_bytes(data)
            original_read = Path.read_bytes

            def read_then_replace(path):
                snapshot = original_read(path)
                path.write_bytes(b"contenido reemplazado")
                return snapshot

            with patch.object(piloto, "DATA", data_dir), patch.object(Path, "read_bytes", read_then_replace):
                instance = piloto.load_instance(name, hashes)
        self.assertEqual(instance.check([[1, 2]]), (4, [2], []))
        self.assertEqual(instance.reference, 4)


class HgsFallbackTests(unittest.TestCase):
    def check_condition(self, method, mode, preparation_seconds, returns_seed, engine_setup_seconds=0):
        instance = tiny_instance()
        seed_routes = [[1, 2, 3, 4], [5, 6, 7, 8]]
        seed_cost, _, errors = instance.check(seed_routes)
        self.assertFalse(errors)
        data_config = tomli.loads(piloto.CONFIG.read_text(encoding="utf-8"))
        clock = SimpleNamespace(value=100.0)

        def prepare(*_):
            clock.value = 100.0 + preparation_seconds
            if returns_seed:
                return seed_routes, {"costo_inicial": seed_cost}
            return None, {"reparacion": "highs_1"}

        def fake_algorithm(data, penalty, rng, population, search, crossover, initial, params):
            clock.value += engine_setup_seconds
            best = piloto.Solution(data, seed_routes)

            def run(stop):
                clock.value = 119.999
                self.assertFalse(stop(best.distance()))
                clock.value = 120.0
                self.assertTrue(stop(best.distance()))
                return SimpleNamespace(best=best, num_iterations=1, is_feasible=lambda: True)

            return SimpleNamespace(run=run, _best=best)

        with threadpool_limits(limits=1), patch.object(piloto, "seeded_routes", side_effect=prepare) as prep, \
                patch.object(piloto, "perf_counter", side_effect=lambda: clock.value), \
                patch.object(piloto, "GeneticAlgorithm", side_effect=fake_algorithm) as engine:
            result = piloto.solve_hgs(instance, method, 101,
                                      options(seconds=20, modo_inicializacion_hgs=mode, fraccion_preparacion_hgs=0.20),
                                      data_config, 100.0, 120.0)
        return result, prep, engine

    def test_missing_seed_falls_back_with_the_original_deadline_for_each_center_method(self):
        for method in piloto.HGS_SEED_METHODS:
            with self.subTest(method=method):
                result, prep, engine = self.check_condition(method, "respaldo", 5.0, False)
                self.assertEqual(prep.call_args.args[-1], 120.0)
                engine.assert_called_once()
                self.assertEqual(result[1], 1)
                self.assertTrue(result[3]["respaldo_hgs"])
                self.assertFalse(result[3]["semilla_inyectada"])
                self.assertEqual(result[3]["inicio_hgs_s"], 5.0)

    def test_capped_mode_rejects_a_seed_after_preparation_deadline(self):
        result, prep, _ = self.check_condition("dbscan-hgs", "acotado", 4.1, True)
        self.assertEqual(prep.call_args.args[-1], 104.0)
        self.assertTrue(result[3]["respaldo_hgs"])
        self.assertFalse(result[3]["semilla_inyectada"])
        self.assertEqual(result[3]["semilla_espacial"], "fuera_del_plazo_de_preparacion")

    def test_capped_mode_uses_a_valid_seed_within_preparation_deadline(self):
        result, _, engine = self.check_condition("kmeans-hgs", "acotado", 3.0, True)
        self.assertTrue(result[3]["semilla_inyectada"])
        self.assertFalse(result[3]["respaldo_hgs"])
        self.assertEqual(engine.call_args.args[6][-1].distance(), result[3]["costo_inicial"])

    def test_preparation_that_consumes_the_total_budget_cannot_start_hgs(self):
        result, _, engine = self.check_condition("kmeans-hgs", "respaldo", 20.1, False)
        engine.assert_not_called()
        self.assertEqual(result[4], "presupuesto_en_inicializacion")
        self.assertFalse(result[3]["respaldo_hgs"])

    def test_valid_seed_returned_after_total_deadline_is_kept_as_late_evidence(self):
        result, _, engine = self.check_condition("kmeans-hgs", "respaldo", 20.5, True)
        routes, iterations, _, details, status = result
        engine.assert_not_called()
        self.assertEqual(status, "presupuesto_en_inicializacion")
        self.assertEqual(iterations, 0)
        self.assertEqual(details["mejor_factible"], [
            {"segundos": 20.5, "costo": details["costo_inicial"], "rutas": routes}
        ])
        self.assertEqual(details["semilla_espacial"], "disponible")
        self.assertFalse(details["semilla_inyectada"])
        self.assertFalse(details["respaldo_hgs"])
        self.assertIsNone(details["inicio_hgs_s"])

    def test_population_received_seed_even_if_search_cannot_start(self):
        result, _, engine = self.check_condition("dbscan-hgs", "acotado", 3, True, engine_setup_seconds=18)
        _, iterations, _, details, status = result
        engine.assert_called_once()
        self.assertEqual(engine.call_args.args[6][-1].distance(), details["costo_inicial"])
        self.assertEqual(status, "presupuesto_en_inicializacion")
        self.assertEqual(iterations, 0)
        self.assertTrue(details["semilla_inyectada"])
        self.assertFalse(details["respaldo_hgs"])
        self.assertIsNone(details["inicio_hgs_s"])
        self.assertEqual(details["mejor_factible"][0]["segundos"], 3)

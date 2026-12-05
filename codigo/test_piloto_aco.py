"""Controles de integración de ACS sin ejecutar una campaña de rendimiento.

Las pruebas ordinarias sustituyen la búsqueda ACS por respuestas controladas.
Las pruebas Java, si se añaden, deben activarse expresamente para coordinar su
ejecución con las campañas que estén usando el equipo.
"""

from copy import deepcopy
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import numpy as np
from scipy.spatial.distance import cdist
from threadpoolctl import threadpool_limits

import piloto


def tiny_instance():
    coords = np.asarray([
        (0, 0), (1, 1), (2, 1), (1, 2), (2, 2),
        (20, 20), (21, 20), (20, 21), (21, 21),
    ], dtype=np.int64)
    distances = np.floor(cdist(coords, coords) + 0.5).astype(np.int64)
    return piloto.Instance(
        "sintetica-n9-k2", coords, np.asarray([0] + [1] * 8),
        capacity=4, fleet=2, distances=distances, reference=1,
    )


def options(**overrides):
    return SimpleNamespace(**{
        "eps_factor": 1.0, "traza": True, "iterations": None,
        "seconds": 2.0, **overrides,
    })


class CentreControls(unittest.TestCase):
    def setUp(self):
        self.instance = tiny_instance()
        self.threads = threadpool_limits(limits=1)
        self.threads.__enter__()
        self.addCleanup(self.threads.__exit__, None, None, None)

    def test_same_centres_for_hgs_and_acs(self):
        for prefix in ("kmeans", "dbscan", "centros-aleatorios"):
            with self.subTest(prefix=prefix):
                hgs, hgs_details = piloto.initial_centres(
                    self.instance, prefix + "-hgs", 23, 1.0
                )
                acs, acs_details = piloto.initial_centres(
                    self.instance, prefix + "-acs", 23, 1.0
                )
                np.testing.assert_array_equal(hgs, acs)
                self.assertEqual(hgs_details, acs_details)

    def test_centre_generation_preserves_global_numpy_random_state(self):
        for method in ("kmeans-acs", "dbscan-acs", "centros-aleatorios-acs"):
            with self.subTest(method=method):
                before = np.random.get_state()
                piloto.initial_centres(self.instance, method, 11, 1.0)
                after = np.random.get_state()
                self.assertEqual(before[0], after[0])
                np.testing.assert_array_equal(before[1], after[1])
                self.assertEqual(before[2:], after[2:])

    def test_case_order_does_not_contaminate_seeded_centres(self):
        for method in ("kmeans-acs", "dbscan-acs", "centros-aleatorios-acs"):
            with self.subTest(method=method):
                first, details = piloto.initial_centres(self.instance, method, 11, 1.0)
                piloto.initial_centres(self.instance, method, 37, 1.0)
                again, again_details = piloto.initial_centres(self.instance, method, 11, 1.0)
                np.testing.assert_array_equal(first, again)
                self.assertEqual(details, again_details)


class AcsIntegrationControls(unittest.TestCase):
    def setUp(self):
        self.instance = tiny_instance()
        self.good_routes = [[1, 2, 3, 4], [5, 6, 7, 8]]
        self.good_cost, _, errors = self.instance.check(self.good_routes)
        self.assertEqual(errors, [])
        self.initial_routes = [[1, 5, 2, 6], [3, 7, 4, 8]]
        self.initial_cost, _, errors = self.instance.check(self.initial_routes)
        self.assertEqual(errors, [])
        self.assertGreater(self.initial_cost, self.good_cost)

    def event(self, seconds, routes=None):
        routes = self.good_routes if routes is None else routes
        return {
            "segundos": seconds,
            "costo": self.instance.check(routes)[0],
            "rutas": deepcopy(routes),
        }

    def test_unseeded_acs_does_not_construct_cluster_seed(self):
        bridge = Mock()
        bridge.solve.return_value = (
            self.good_routes, 7, 0.03,
            {"mejor_factible": [self.event(0.5)]}, "terminada",
        )
        with patch.object(piloto, "seeded_routes") as constructor, patch.object(
            piloto, "perf_counter", return_value=100.1
        ):
            result = piloto.solve_acs(
                self.instance, "acs", 23, options(), 100.0, 102.0, bridge
            )
        constructor.assert_not_called()
        bridge.solve.assert_called_once_with(
            self.instance, 23, 100.0, 102.0, None, initial_routes=None, trace=True
        )
        self.assertEqual(result[0], self.good_routes)

    def test_missing_initial_solution_never_starts_acs(self):
        bridge = Mock()
        with patch.object(
            piloto, "seeded_routes", return_value=(None, {"reparacion": "sin_tiempo"})
        ), patch.object(piloto, "perf_counter", return_value=102.01):
            routes, iterations, _, details, status = piloto.solve_acs(
                self.instance, "kmeans-acs", 11, options(), 100.0, 102.0, bridge
            )
        bridge.solve.assert_not_called()
        self.assertIsNone(routes)
        self.assertEqual(iterations, 0)
        self.assertEqual(status, "sin_inicializacion")
        self.assertEqual(details["reparacion"], "sin_tiempo")

    def test_expired_constructor_retains_late_trace_without_starting_acs(self):
        bridge = Mock()
        with patch.object(
            piloto, "seeded_routes",
            return_value=(self.initial_routes, {"costo_inicial": self.initial_cost}),
        ), patch.object(piloto, "perf_counter", return_value=102.3):
            routes, iterations, _, details, status = piloto.solve_acs(
                self.instance, "dbscan-acs", 37, options(), 100.0, 102.0, bridge
            )
        bridge.solve.assert_not_called()
        self.assertEqual(routes, self.initial_routes)
        self.assertEqual(iterations, 0)
        self.assertEqual(status, "presupuesto_en_inicializacion")
        event = details["mejor_factible"][0]
        self.assertAlmostEqual(event["segundos"], 2.3)
        self.assertGreater(event["segundos"], 2.0)
        self.assertEqual(event["costo"], self.initial_cost)
        self.assertEqual(event["rutas"], self.initial_routes)
        self.assertIsNot(event["rutas"][0], self.initial_routes[0])

    def test_cluster_seed_does_not_replace_optimizer_seed_or_budget(self):
        initial_before = deepcopy(self.initial_routes)
        bridge = Mock()
        bridge.solve.return_value = (
            self.good_routes, 3, 0.2,
            {"mejor_factible": [
                self.event(0.2, self.initial_routes),
                self.event(0.5),
                self.event(0.8),
            ]}, "terminada",
        )
        with patch.object(
            piloto, "seeded_routes",
            return_value=(self.initial_routes, {"costo_inicial": self.initial_cost}),
        ) as constructor, patch.object(piloto, "perf_counter", return_value=100.1):
            result = piloto.solve_acs(
                self.instance, "centros-aleatorios-acs", 23,
                options(), 100.0, 102.0, bridge,
            )
        constructor.assert_called_once_with(
            self.instance, "centros-aleatorios-acs", 23, 1.0, 102.0
        )
        bridge.solve.assert_called_once_with(
            self.instance, 23, 100.0, 102.0, None,
            initial_routes=self.initial_routes, trace=True,
        )
        self.assertEqual(self.initial_routes, initial_before)
        history = result[3]["mejor_factible"]
        self.assertEqual([event["costo"] for event in history],
                         [self.initial_cost, self.good_cost])
        self.assertAlmostEqual(history[0]["segundos"], 0.1)
        self.assertEqual(history[1]["segundos"], 0.5)

    def run_mock_result(self, routes, trace=None, status="terminada"):
        details = {"mejor_factible": trace or []}
        with patch.object(
            piloto, "solve_acs", return_value=(routes, 1, 0.0, details, status)
        ), patch.object(piloto, "perf_counter", side_effect=[100.0, 100.6]):
            return piloto.run_case(
                self.instance, "acs", 11, options(), {}, acs_bridge=Mock()
            )

    def test_excess_fleet_never_counts_as_feasible(self):
        routes = [[1, 2, 3], [4, 5, 6], [7, 8]]
        row = self.run_mock_result(routes)
        self.assertFalse(row["factible"])
        self.assertEqual(row["faltas"], ["flota"])
        self.assertIsNone(row["brecha_pct"])
        self.assertEqual(row["vehiculos"], 3)

    def test_absent_solution_is_not_zero_cost_success(self):
        row = self.run_mock_result(None, status="sin_factible")
        self.assertFalse(row["factible"])
        self.assertIsNone(row["costo"])
        self.assertIsNone(row["brecha_pct"])
        self.assertIsNone(row["vehiculos"])
        self.assertIsNone(row["primera_factible_s"])
        self.assertEqual(row["estado"], "sin_factible")

    def test_capacity_and_coverage_are_checked_for_acs(self):
        for routes, expected in (
            ([[1, 2, 3, 4, 5], [6, 7, 8]], "capacidad"),
            ([[1, 2, 3, 4], [5, 6, 7, 7]], "cobertura"),
        ):
            with self.subTest(expected=expected):
                row = self.run_mock_result(routes)
                self.assertFalse(row["factible"])
                self.assertIn(expected, row["faltas"])
                self.assertIsNone(row["brecha_pct"])

    def test_final_cost_must_agree_with_trace(self):
        with self.assertRaisesRegex(RuntimeError, "costo final"):
            self.run_mock_result(
                self.good_routes, trace=[self.event(0.1, self.initial_routes)]
            )

    def test_acs_dispatch_requires_prepared_bridge(self):
        with self.assertRaisesRegex(RuntimeError, "ACS no está preparado"):
            piloto.run_case(self.instance, "acs", 11, options(), {}, acs_bridge=None)


if __name__ == "__main__":
    unittest.main()

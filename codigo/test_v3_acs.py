"""Pruebas v3 del ACS Java con matrices asimétricas y del puente.

Se omiten si no hay JDK. El JDK es el mismo que usa el puente (JAVA_HOME, si está
definido; si no, PATH), no el primer `javac` de PATH. La regresión simétrica usa un
valor capturado ANTES de modificar el código Java o el puente (X-n120-k6, semilla 204,
15 iteraciones).
"""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from time import perf_counter
import unittest
import unittest.mock

import numpy as np

import acs_bridge
import piloto

ROOT = Path(__file__).resolve().parent
try:
    JAVA, JAVAC = acs_bridge.jdk_tools()  # misma resolución que AcsBridge
except RuntimeError:
    JAVA = JAVAC = None
HIDDEN = {}
if __import__("os").name == "nt":
    HIDDEN = {"creationflags": subprocess.CREATE_NO_WINDOW}

# Capturado con el puente original (antes de cualquier cambio): seed 204, 15 iteraciones.
BASELINE_COST = 13525
BASELINE_ITERATIONS = 15
BASELINE_ROUTES = [
    [87, 72, 102, 111, 34, 27, 11, 56, 1, 24, 37, 59, 100, 77, 57, 35, 92, 6, 40, 62, 112],
    [50, 88, 52, 38, 10, 94, 119, 61, 96, 71, 54, 107, 116, 20],
    [73, 67, 33, 36, 115, 48, 86, 65, 74, 110, 106, 7, 97, 46, 66, 108, 75, 17, 103, 13, 98],
    [29, 91, 21, 12, 2, 99, 9, 15, 44, 18, 19, 28, 83, 58, 14, 23, 79, 118, 30, 25, 31],
    [80, 32, 49, 43, 76, 113, 64, 82, 109, 42, 39, 78, 8, 114, 3, 45, 70, 55, 93, 16, 84],
    [41, 117, 26, 5, 47, 101, 105, 104, 63, 51, 89, 85, 95, 4, 22, 60, 68, 69, 81, 53, 90],
]


def asymmetric_instance(seed=7, customers=8, fleet=3, capacity=6):
    rng = np.random.default_rng(seed)
    n = customers + 1
    distances = rng.integers(5, 60, size=(n, n)).astype(np.int64)
    np.fill_diagonal(distances, 0)
    amounts = np.asarray([0] + [2] * customers)
    return piloto.Instance("asim-n9-k3", np.zeros((n, 2), dtype=np.int64), amounts,
                           capacity=capacity, fleet=fleet, distances=distances, reference=1)


def directed_cost(instance, routes):
    return sum(int(instance.distances[a, b]) for route in routes
               for a, b in zip([0, *route], [*route, 0]))


class _ProcesoFalso:
    def poll(self):
        return None


def puente_con_eventos(eventos):
    """Puente sin JVM: ``solve`` lee los eventos dados, con su instante de recepción, como si los enviara Java."""
    puente = acs_bridge.AcsBridge()
    puente.process = _ProcesoFalso()
    puente._send_request = lambda request, watchdog: None
    for evento in eventos:
        puente._events.put(evento)
    return puente


class ProtocoloDeProgreso(unittest.TestCase):
    """I3 (auditoría previa a G2), parte ACS, sin JDK: el puente acepta el evento ``progress``, guarda colonias y
    hormigas en cada mejora y la CPU del hilo de Java al terminar, y comprueba la coherencia de los contadores."""

    def setUp(self):
        self.instance = asymmetric_instance()
        candidatas = [[[1, 2, 3], [4, 5, 6], [7, 8]], [[2, 1, 3], [4, 6, 5], [8, 7]], [[3, 2, 1], [6, 5, 4], [7, 8]]]
        ordenadas = sorted(candidatas, key=lambda r: directed_cost(self.instance, r))
        self.barata, self.cara = ordenadas[0], ordenadas[-1]
        self.assertGreater(directed_cost(self.instance, self.cara), directed_cost(self.instance, self.barata))

    def mejora(self, rutas, colonias, hormigas):
        return {"event": "improvement", "cost": directed_cost(self.instance, rutas), "routes": rutas,
                "iterations": colonias, "ants": hormigas}

    def fin(self, colonias, hormigas, rutas=None, cpu=0.0625):
        rutas = self.barata if rutas is None else rutas
        return {"event": "done", "routes": rutas, "cost": directed_cost(self.instance, rutas), "iterations": colonias,
                "ants": hormigas, "rejected_fleet_observations": 0, "feasible_observations": 7,
                "elapsed_worker_s": 0.08, "cpu_thread_s": cpu}

    def resolver(self, eventos):
        start = 100.0
        puente = puente_con_eventos([(start + t, evento) for t, evento in eventos])
        with unittest.mock.patch.object(acs_bridge, "perf_counter", return_value=start):
            return puente.solve(self.instance, 3, start, start + 5.0, None)

    def test_progreso_mejoras_con_contadores_y_cpu_del_hilo(self):
        routes, iterations, _, details, status = self.resolver([
            (0.01, {"event": "initialized"}),
            (0.02, self.mejora(self.cara, 0, 0)),
            (0.03, {"event": "progress", "iterations": 0, "ants": 1}),
            (0.04, {"event": "progress", "iterations": 0, "ants": 2}),
            (0.05, {"event": "progress", "iterations": 1, "ants": 2}),
            (0.0612345678, self.mejora(self.barata, 1, 2)),
            (0.07, {"event": "progress", "iterations": 1, "ants": 3}),
            (0.08, self.fin(1, 3)),
        ])
        self.assertEqual(status, "terminada")
        self.assertEqual(routes, self.barata)
        self.assertEqual(iterations, 1)
        self.assertEqual(details["progreso"], [[0.03, 0, 1], [0.04, 0, 2], [0.05, 1, 2], [0.07, 1, 3]])
        self.assertEqual(details["progreso"][-1][1:], [iterations, details["hormigas_completadas"]])
        eventos = details["mejor_factible"]
        self.assertEqual([(e["iteracion"], e["hormigas"], e["origen"]) for e in eventos],
                         [(0, 0, "acs_java"), (1, 2, "acs_java")])
        self.assertEqual(details["cpu_jvm_s"], 0.0625)
        self.assertEqual(json.loads(json.dumps(details)), details)

    def test_sin_hormigas_completas_el_progreso_queda_vacio(self):
        _, iterations, _, details, status = self.resolver([
            (0.01, {"event": "initialized"}), (0.02, self.mejora(self.barata, 0, 0)), (0.03, self.fin(0, 0))])
        self.assertEqual((status, iterations, details["progreso"], details["hormigas_completadas"]),
                         ("terminada", 0, [], 0))

    def test_el_progreso_y_la_cpu_estan_en_todas_las_salidas(self):
        puente = puente_con_eventos([])
        start = perf_counter()
        *_, details, status = puente.solve(self.instance, 3, start, start - 1.0, None)  # plazo vencido
        self.assertEqual(status, "presupuesto_en_inicializacion")
        self.assertEqual((details["progreso"], details["cpu_jvm_s"]), ([], None))

    def test_contadores_que_retroceden_o_no_cierran_fallan(self):
        casos = {
            "retrocede": [(0.01, {"event": "initialized"}), (0.02, {"event": "progress", "iterations": 0, "ants": 2}),
                          (0.03, {"event": "progress", "iterations": 0, "ants": 1}), (0.04, self.fin(0, 2))],
            "no_cierra": [(0.01, {"event": "initialized"}), (0.02, {"event": "progress", "iterations": 0, "ants": 1}),
                          (0.03, self.mejora(self.barata, 0, 1)), (0.04, self.fin(0, 2))],
        }
        for nombre, eventos in casos.items():
            with self.subTest(nombre):
                with self.assertRaisesRegex(RuntimeError, "ACS progress"):
                    self.resolver(eventos)

    def test_un_evento_desconocido_sigue_fallando(self):
        with self.assertRaisesRegex(RuntimeError, "Unexpected ACS event: otro"):
            self.resolver([(0.01, {"event": "initialized"}), (0.02, {"event": "otro"})])


@unittest.skipUnless(JAVAC and JAVA, "requiere javac y java")
class AsymmetricDeltaHarness(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        classes = Path(cls._tmp.name) / "classes"
        classes.mkdir()
        sources = [*acs_bridge.java_sources(), acs_bridge.ADAPTED / "AsymmetricDeltaCheck.java"]
        compiled = subprocess.run(
            [JAVAC, "--release", "21", "-encoding", "UTF-8", "-d", str(classes), *map(str, sources)],
            text=True, capture_output=True, timeout=180, **HIDDEN)
        if compiled.returncode:
            cls._tmp.cleanup()
            raise AssertionError(compiled.stderr)
        cls.result = subprocess.run(
            [JAVA, "-cp", str(classes), "pilot.acs.AsymmetricDeltaCheck", "40", "12345"],
            text=True, capture_output=True, timeout=300, **HIDDEN)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def _fields(self):
        self.assertEqual(self.result.returncode, 0, self.result.stdout + self.result.stderr)
        self.assertIn("OK checks=", self.result.stdout)
        return dict(item.split("=") for item in self.result.stdout.split() if "=" in item)

    def test_harness_java_deltas_coinciden_con_recalculo_completo(self):
        self.assertGreater(int(self._fields()["checks"]), 0)

    def test_prefiltros_de_relocate_y_two_opt_contra_fuerza_bruta(self):
        # best() restringido a una sola familia de movimientos debe igualar el minimo de la
        # fuerza bruta: un prefiltro que descarte de mas se detecta aqui.
        self.assertGreater(int(self._fields()["family_checks"]), 100)

    def test_feromona_dirigida_con_matriz_asimetrica_y_espejada_con_simetrica(self):
        # Comportamiento real de AdaptedAcs: symmetric == false y tau[i][j] != tau[j][i] tras la
        # actualizacion global con matriz asimetrica; con matriz simetrica el espejo es exacto.
        fields = self._fields()
        self.assertGreater(int(fields["directed_pheromone"]), 0)
        self.assertGreater(int(fields["mirrored_pheromone"]), 0)


@unittest.skipUnless(JAVAC and JAVA, "requiere javac y java")
class SourceSelection(unittest.TestCase):
    def test_originales_parcheados_se_sustituyen_y_el_snapshot_no_cambia(self):
        names = {p.relative_to(acs_bridge.ROOT).as_posix() for p in acs_bridge.java_sources()}
        for patched in acs_bridge.PATCHED_CLASSES:
            self.assertIn("adaptaciones/acs/" + patched, names)
            self.assertNotIn("fuentes/ACS-original/src/main/java/" + patched, names)
        # El snapshot original conserva el rechazo de asimetria: no se edito.
        original = (acs_bridge.UPSTREAM / "src/main/java/ro/uaic/info/VrpInstance.java").read_text(encoding="utf-8")
        self.assertIn("is not symmetric", original)
        patched = (acs_bridge.ADAPTED / "ro/uaic/info/VrpInstance.java").read_text(encoding="utf-8")
        self.assertNotIn("is not symmetric", patched)


class GeneratedSourcesAreCurrent(unittest.TestCase):
    def test_los_java_confirmados_son_la_salida_exacta_del_generador(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "gen"
            run = subprocess.run([sys.executable, str(acs_bridge.ADAPTED / "preparar_adaptacion.py"), str(out)],
                                 text=True, capture_output=True, timeout=120, **HIDDEN)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            generated = sorted(p.relative_to(out).as_posix() for p in out.rglob("*.java"))
            self.assertEqual(generated, sorted(["AdaptedAcs.java", *acs_bridge.PATCHED_CLASSES]))
            for name in generated:
                self.assertEqual((out / name).read_bytes(), (acs_bridge.ADAPTED / name).read_bytes(),
                                 f"{name} difiere de la salida del generador; regenerar con preparar_adaptacion.py")


@unittest.skipUnless(JAVAC and JAVA, "requiere javac y java")
class BridgeAsymmetric(unittest.TestCase):
    def assert_trace_consistent(self, instance, events, final_routes):
        """Cada evento reevaluado con la matriz dirigida iguala su costo y los costos bajan."""
        self.assertTrue(events)
        previous = None
        for event in events:
            self.assertEqual(instance.check(event["rutas"])[2], [])
            self.assertEqual(directed_cost(instance, event["rutas"]), event["costo"])
            if previous is not None:
                self.assertLess(event["costo"], previous)
            previous = event["costo"]
        self.assertEqual(final_routes, events[-1]["rutas"])
        # la direccion importa: con la matriz traspuesta el mismo recorrido cuesta otra cosa
        transposed = piloto.Instance("t", instance.coords, instance.amounts, capacity=instance.capacity,
                                     fleet=instance.fleet, distances=instance.distances.T.copy(), reference=1)
        self.assertNotEqual(directed_cost(transposed, final_routes), events[-1]["costo"])

    def test_instancia_asimetrica_de_8_clientes(self):
        instance = asymmetric_instance()
        self.assertFalse(np.array_equal(instance.distances, instance.distances.T))
        seed_routes = [[1, 2, 3], [4, 5, 6], [7, 8]]
        with acs_bridge.AcsBridge() as bridge:
            start = perf_counter()
            routes, iterations, init_s, details, status = bridge.solve(
                instance, 3, start, start + 0.5, None, initial_routes=seed_routes)
        self.assertEqual(status, "terminada")
        self.assertIsNotNone(routes)
        self.assertEqual(instance.check(routes)[2], [])
        # la semilla factible fue aceptada y el incumbente no es peor que ella
        self.assertTrue(details["semilla_inicial"])
        events = details["mejor_factible"]
        self.assertEqual(events[0]["origen"], "inicial_python")
        self.assertLessEqual(directed_cost(instance, routes), directed_cost(instance, seed_routes))
        self.assert_trace_consistent(instance, events, routes)

    def test_sin_semilla_termina_sin_error(self):
        instance = asymmetric_instance(seed=11)
        with acs_bridge.AcsBridge() as bridge:
            start = perf_counter()
            routes, _, _, details, status = bridge.solve(instance, 5, start, start + 0.5, None)
        self.assertEqual(status, "terminada")
        self.assertEqual(instance.check(routes)[2], [])
        self.assertFalse(details["semilla_inicial"])
        self.assert_trace_consistent(instance, details["mejor_factible"], routes)


@unittest.skipUnless(JAVAC and JAVA, "requiere javac y java")
class BridgeBuildAndLogs(unittest.TestCase):
    def test_directorio_de_compilacion_y_registro_propios_con_reutilizacion(self):
        with tempfile.TemporaryDirectory() as tmp:
            build = Path(tmp) / "build"
            log = Path(tmp) / "logs" / "w1.stderr.log"
            with acs_bridge.AcsBridge(build_dir=build, stderr_log=log) as first:
                self.assertEqual(first.metadata["compilation"], "compiled")
                digest = first.metadata["sources_digest"]
            self.assertTrue(log.exists())
            with acs_bridge.AcsBridge(build_dir=build, stderr_log=log) as second:
                self.assertEqual(second.metadata["compilation"], "reused")
                self.assertEqual(second.metadata["sources_digest"], digest)

    def test_cambio_de_fuente_produce_otro_directorio_de_clases(self):
        sources = acs_bridge.java_sources()
        digest = acs_bridge.sources_digest(sources, "javac 21.0.1")
        self.assertEqual(digest, acs_bridge.sources_digest(sources, "javac 21.0.1"))
        self.assertNotEqual(digest, acs_bridge.sources_digest(sources, "javac 23.0.2"))
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "codigo"
            shutil.copytree(acs_bridge.UPSTREAM / "src", copy / "fuentes/ACS-original/src")
            shutil.copytree(acs_bridge.ADAPTED, copy / "adaptaciones/acs",
                            ignore=shutil.ignore_patterns("build*", "__pycache__"))
            shutil.copy2(acs_bridge.__file__, copy / "acs_bridge.py")
            build = Path(tmp) / "build"
            digests = []
            with unittest.mock.patch.multiple(
                    acs_bridge, ROOT=copy, UPSTREAM=copy / "fuentes/ACS-original",
                    ADAPTED=copy / "adaptaciones/acs", __file__=str(copy / "acs_bridge.py")):
                with acs_bridge.AcsBridge(build_dir=build) as first:
                    digests.append(first.metadata["sources_digest"])
                    self.assertEqual(first.metadata["compilation"], "compiled")
                target = copy / "adaptaciones/acs/AdaptedAcs.java"
                target.write_text(target.read_text(encoding="utf-8") + "\n// cambio de fuente\n", encoding="utf-8")
                with acs_bridge.AcsBridge(build_dir=build) as second:
                    digests.append(second.metadata["sources_digest"])
                    self.assertEqual(second.metadata["compilation"], "compiled")
            self.assertNotEqual(digests[0], digests[1])
            for item in digests:
                self.assertTrue((build / ("classes-" + item[:16]) / ".complete").exists())

    def test_dos_compilaciones_concurrentes_en_el_mismo_build_dir(self):
        script = (
            "import json, sys\n"
            "from time import perf_counter\n"
            "import acs_bridge, test_v3_acs\n"
            "inst = test_v3_acs.asymmetric_instance()\n"
            "with acs_bridge.AcsBridge(build_dir=sys.argv[1], stderr_log=sys.argv[2]) as b:\n"
            "    s = perf_counter()\n"
            "    routes, it, _, _, st = b.solve(inst, 3, s, s + 60, 3)\n"
            "    print(json.dumps([b.metadata['sources_digest'], b.metadata['compilation'], routes, it, st]))\n")
        with tempfile.TemporaryDirectory() as tmp:
            build = Path(tmp) / "build"
            procs = [subprocess.Popen([sys.executable, "-c", script, str(build), str(Path(tmp) / f"w{i}.log")],
                                      cwd=ROOT, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **HIDDEN)
                     for i in range(2)]
            outputs = [proc.communicate(timeout=300) for proc in procs]
            for proc, (out, err) in zip(procs, outputs):
                self.assertEqual(proc.returncode, 0, err)
            first, second = (json.loads(out.strip().splitlines()[-1]) for out, _ in outputs)
            self.assertEqual(first[0], second[0])  # mismo resumen de fuentes
            self.assertEqual(first[2:], second[2:])  # mismo resultado: rutas, iteraciones, estado
            self.assertEqual(first[4], "terminada")
            classes = [p for p in build.iterdir() if p.name.startswith("classes-")]
            self.assertEqual([p.name for p in classes], ["classes-" + first[0][:16]])  # sin restos .tmp
            self.assertTrue((classes[0] / ".complete").exists())

    def test_variables_de_entorno(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = {"ACS_BUILD_DIR": str(Path(tmp) / "b"), "ACS_STDERR_LOG": str(Path(tmp) / "e.log")}
            with unittest.mock.patch.dict("os.environ", env):
                with acs_bridge.AcsBridge() as bridge:
                    self.assertEqual(bridge.build_dir, Path(tmp) / "b")
            self.assertTrue((Path(tmp) / "e.log").exists())


@unittest.skipUnless(JAVAC and JAVA, "requiere javac y java")
class ProgresoAcs(unittest.TestCase):
    """I3 (auditoría previa a G2), parte ACS, con el trabajador Java real: un evento por hormiga completada y otro por
    colonia completa, colonias y hormigas en cada mejora y la CPU del hilo de Java al terminar."""

    def comprobar(self, details, iterations):
        progreso = details["progreso"]
        self.assertTrue(progreso)
        for muestra in progreso:
            self.assertEqual(len(muestra), 3)
            self.assertIs(type(muestra[0]), float)
            self.assertTrue(all(type(x) is int for x in muestra[1:]))
        for columna in range(3):  # segundos, colonias y hormigas no decrecientes
            valores = [m[columna] for m in progreso]
            self.assertEqual(valores, sorted(valores))
        self.assertEqual(progreso[-1][1:], [iterations, details["hormigas_completadas"]])
        java = [e for e in details["mejor_factible"] if e["origen"] == "acs_java"]
        self.assertTrue(java)
        for evento in java:
            self.assertIs(type(evento["iteracion"]), int)
            self.assertIs(type(evento["hormigas"]), int)
            self.assertLessEqual(evento["iteracion"], iterations)
            self.assertLessEqual(evento["hormigas"], details["hormigas_completadas"])
        self.assertIn(type(details["cpu_jvm_s"]), (int, float))
        self.assertGreaterEqual(details["cpu_jvm_s"], 0)

    def test_por_tiempo(self):
        instance = asymmetric_instance(seed=11)
        with acs_bridge.AcsBridge() as bridge:
            start = perf_counter()
            routes, iterations, _, details, status = bridge.solve(instance, 5, start, start + 0.5, None)
        self.assertEqual(status, "terminada")
        self.comprobar(details, iterations)
        self.assertLessEqual(details["cpu_jvm_s"], details["segundos_worker"] + 0.05)

    def test_por_iteraciones_un_evento_por_hormiga_y_por_colonia(self):
        instance = asymmetric_instance(seed=13)
        with acs_bridge.AcsBridge() as bridge:
            start = perf_counter()
            _, iterations, _, details, status = bridge.solve(instance, 7, start, start + 120, 6,
                                                            initial_routes=[[1, 2, 3], [4, 5, 6], [7, 8]])
        self.assertEqual((status, iterations, details["hormigas_completadas"]), ("terminada", 6, 60))
        self.comprobar(details, iterations)
        esperado = []
        for hormiga in range(1, 61):
            esperado.append([(hormiga - 1) // 10, hormiga])
            if hormiga % 10 == 0:
                esperado.append([hormiga // 10, hormiga])
        self.assertEqual([m[1:] for m in details["progreso"]], esperado)


@unittest.skipUnless(JAVAC and JAVA, "requiere javac y java")
class SymmetricRegression(unittest.TestCase):
    def test_x_n120_k6_semilla_204_15_iteraciones(self):
        manifest = json.loads((piloto.DATA / "procedencia.json").read_text(encoding="utf-8"))
        hashes = {record["file"]: record["sha256"] for record in manifest["archivos"]}
        instance = piloto.load_instance("X-n120-k6", hashes)
        with acs_bridge.AcsBridge() as bridge:
            start = perf_counter()
            routes, iterations, _, _, status = bridge.solve(
                instance, 204, start, start + 600, BASELINE_ITERATIONS)
        self.assertEqual(status, "terminada")
        self.assertEqual(iterations, BASELINE_ITERATIONS)
        self.assertEqual(instance.check(routes)[0], BASELINE_COST)
        self.assertEqual(routes, BASELINE_ROUTES)


if __name__ == "__main__":
    unittest.main()

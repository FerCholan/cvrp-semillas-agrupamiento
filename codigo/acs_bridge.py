"""Persistent, auditable bridge to the explicitly adapted GPL-3.0 Java ACS.

Only process startup/build is excluded from solve budgets. Per-case serialization,
data transfer, instance preparation, pheromones and search are included. Events are
timestamped on receipt by Python, hence a delayed event never gains extra budget.
"""
from __future__ import annotations

from hashlib import sha256
import json
import math
import os
from pathlib import Path
import queue
import re
import shutil
import subprocess
import threading
from time import perf_counter


ROOT = Path(__file__).resolve().parent
UPSTREAM = ROOT / "fuentes" / "ACS-original"
ADAPTED = ROOT / "adaptaciones" / "acs"
# Classes patched for asymmetric matrices. Their originals stay untouched in UPSTREAM
# (provenance hash); the patched copies are produced by adaptaciones/acs/preparar_adaptacion.py.
PATCHED_CLASSES = (
    "ro/uaic/info/VrpInstance.java",
    "ro/uaic/info/local/TwoOpt.java",
    "ro/uaic/info/local/Neighbourhood.java",
)


def java_sources():
    """Sources compiled for the worker: upstream (minus VRPRunner and patched classes) + adapted."""
    root = UPSTREAM / "src/main/java"
    patched = {root / name for name in PATCHED_CLASSES}
    sources = [p for p in sorted(root.rglob("*.java")) if p.name != "VRPRunner.java" and p not in patched]
    sources.extend(ADAPTED / name for name in PATCHED_CLASSES)
    sources.extend([ADAPTED / "AdaptedAcs.java", ADAPTED / "AcsWorker.java"])
    return sources


def sources_digest(sources, javac_version):
    """Digest of every compiled source plus compiler identity; names the reusable class directory."""
    digest = sha256(("javac:" + javac_version + "\nrelease:21\n").encode("utf-8"))
    for path in sources:
        digest.update(path.relative_to(ROOT).as_posix().encode("utf-8") + b"\0")
        digest.update(sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def jdk_tools():
    """(java, javac) executables: JAVA_HOME when defined, else PATH. Single source of truth for
    the bridge and for any test that compiles Java with the same toolchain as the campaign."""
    java_home = os.environ.get("JAVA_HOME")
    suffix = ".exe" if os.name == "nt" else ""
    java = str(Path(java_home) / "bin" / ("java" + suffix)) if java_home else shutil.which("java")
    javac = str(Path(java_home) / "bin" / ("javac" + suffix)) if java_home else shutil.which("javac")
    if not java or not javac:
        raise RuntimeError("ACS requiere JDK 21 o posterior (java y javac).")
    return java, javac


def _validate(instance, routes):
    n = len(instance.amounts)
    if not routes or any(not route for route in routes):
        raise ValueError("ACS: empty solution or route")
    visits = [int(customer) for route in routes for customer in route]
    if sorted(visits) != list(range(1, n)):
        raise ValueError("ACS: missing, duplicated or invalid customer")
    if len(routes) > instance.fleet:
        raise ValueError("ACS: fleet violation")
    for route in routes:
        if sum(int(instance.amounts[customer]) for customer in route) > instance.capacity:
            raise ValueError("ACS: capacity violation")
    return sum(int(instance.distances[left, right]) for route in routes
               for left, right in zip([0, *route], [*route, 0]))


class AcsBridge:
    """Context manager exposing solve(instance, seed, start, deadline, iterations).

    Returns routes | None, completed_colony_iterations, initialization_seconds,
    details, status. No BKS or reference solution is consumed by this bridge.
    """

    def __init__(self, build_dir=None, stderr_log=None):
        """build_dir / stderr_log: per-process locations for parallel workers.

        Defaults come from ACS_BUILD_DIR / ACS_STDERR_LOG, then from adaptaciones/acs/build.
        Compiled classes are keyed by a digest of the sources, so concurrent workers can share
        one build_dir and reuse the classes whenever the digest matches.
        """
        build_dir = build_dir or os.environ.get("ACS_BUILD_DIR") or ADAPTED / "build"
        self.build_dir = Path(build_dir)
        stderr_log = stderr_log or os.environ.get("ACS_STDERR_LOG") or self.build_dir / "worker.stderr.log"
        self.stderr_log = Path(stderr_log)
        self.process = None
        self.metadata = {}
        self._events = queue.Queue()
        self._stderr = None
        self._thread = None

    def __enter__(self):
        started = perf_counter()
        java, javac = jdk_tools()
        hidden = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
        version_result = subprocess.run([java, "-version"], text=True, capture_output=True, check=True, timeout=30, **hidden)
        java_version = (version_result.stdout + version_result.stderr).strip()
        match = re.search(r'version "(\d+)', java_version)
        if match and int(match.group(1)) < 21:
            raise RuntimeError("ACS requiere Java 21 o posterior: " + java_version)
        compiler = subprocess.run([javac, "-version"], text=True, capture_output=True, check=True, timeout=30, **hidden)
        sources = java_sources()
        javac_version = (compiler.stdout + compiler.stderr).strip()
        digest = sources_digest(sources, javac_version)
        build = self.build_dir
        build.mkdir(parents=True, exist_ok=True)
        classes = build / ("classes-" + digest[:16])
        if (classes / ".complete").exists():
            compilation = "reused"
        else:
            compilation = "compiled"
            scratch = build / f"{classes.name}.tmp-{os.getpid()}-{threading.get_ident()}"
            shutil.rmtree(scratch, ignore_errors=True)
            scratch.mkdir(parents=True)
            compile_result = subprocess.run(
                [javac, "--release", "21", "-encoding", "UTF-8", "-d", str(scratch), *map(str, sources)],
                text=True, capture_output=True, timeout=120, **hidden,
            )
            (build / "compilation.log").write_text(compile_result.stdout + compile_result.stderr, encoding="utf-8")
            if compile_result.returncode:
                shutil.rmtree(scratch, ignore_errors=True)
                raise RuntimeError("No se pudo compilar ACS: " + compile_result.stderr)
            (scratch / ".complete").write_text(digest, encoding="utf-8")
            try:
                os.replace(scratch, classes)  # atomic publish; loses harmlessly to a concurrent worker
            except OSError:
                if not (classes / ".complete").exists():
                    raise
            shutil.rmtree(scratch, ignore_errors=True)
        source_hashes = {p.relative_to(ROOT).as_posix(): sha256(p.read_bytes()).hexdigest()
                         for p in [*sources, Path(__file__)]}
        flags = ["-XX:ActiveProcessorCount=1", "-XX:+UseSerialGC", "-Xbatch"]
        self.stderr_log.parent.mkdir(parents=True, exist_ok=True)
        self._stderr = self.stderr_log.open("a", encoding="utf-8")
        self._events = queue.Queue()
        try:
            self.process = subprocess.Popen(
                [java, *flags, "-cp", str(classes), "pilot.acs.AcsWorker"],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self._stderr,
                text=True, encoding="utf-8", bufsize=1, **hidden,
            )
            self._thread = threading.Thread(target=self._read_events, args=(self.process.stdout,), daemon=True)
            self._thread.start()
            _, ready = self._next_event(30)
            if ready.get("event") != "ready":
                raise RuntimeError("ACS no confirmó el inicio del proceso")
        except BaseException:
            self.close(force=True)
            raise
        self.metadata = {
            "implementation": "ACS Java adapted for deadline, fixed-fleet incumbent and optional seed",
            "repository": "https://github.com/afurculita/VehicleRoutingProblem",
            "commit": "9b491d55ee8ea9e428b3405cbed43c95d3ef45fd",
            "license": "GPL-3.0",
            "java": java_version,
            "javac": javac_version,
            "compilation": compilation,
            "sources_digest": digest,
            "build_dir": str(build),
            "java_flags": flags,
            "source_sha256": source_hashes,
            "preparation_seconds_excluded": perf_counter() - started,
            "timing": "Python receipt timestamps; per-call preparation included; persistent JVM startup excluded",
            "parameters": {"alpha": 1, "beta": 2, "rho": 0.1, "omega": 0.1,
                           "q0": 0.9, "ants": 10, "local_search": "FULL", "candidate_list": 30},
        }
        return self

    def _read_events(self, output):
        try:
            for line in output:
                event = json.loads(line)
                self._events.put((perf_counter(), event))
        except Exception as error:
            self._events.put((perf_counter(), {"event": "reader_error", "message": str(error)}))
        finally:
            self._events.put((perf_counter(), {"event": "eof"}))

    def _next_event(self, timeout):
        try:
            result = self._events.get(timeout=timeout)
        except queue.Empty as error:
            raise RuntimeError("ACS dejó de responder; consultar el registro de errores del trabajador (" + str(self.stderr_log) + ")") from error
        if result[1].get("event") in {"error", "reader_error", "eof"}:
            raise RuntimeError("Fallo ACS: " + json.dumps(result[1], ensure_ascii=False))
        return result

    def _send_request(self, request, watchdog):
        status = queue.Queue(maxsize=1)
        stream = self.process.stdin

        def send():
            try:
                stream.write(request)
                stream.flush()
            except Exception as error:
                status.put(error)
            else:
                status.put(None)

        writer = threading.Thread(target=send, daemon=True)
        writer.start()
        try:
            error = status.get(timeout=max(0, watchdog - perf_counter()))
        except queue.Empty as error:
            self.close(force=True)
            writer.join(timeout=5)
            raise RuntimeError("ACS dejó de leer su entrada") from error
        if error is not None:
            self.close(force=True)
            raise RuntimeError("No se pudo enviar la instancia a ACS") from error

    def solve(self, instance, seed, start, deadline, iterations, initial_routes=None, trace=True):
        if self.process is None or self.process.poll() is not None:
            raise RuntimeError("AcsBridge debe abrirse con 'with AcsBridge()'")
        if iterations is not None and iterations < 1:
            raise ValueError("iterations must be positive or None")
        limit = int(iterations) if iterations is not None else 2_147_483_647
        if not math.isfinite(deadline) and iterations is None:
            raise ValueError("ACS needs a finite deadline or iteration limit")
        if initial_routes is not None:
            initial_routes = [[int(c) for c in route] for route in initial_routes]
            _validate(instance, initial_routes)
        history = []
        progress = []
        # I3 (auditoría previa a G2): `progreso` guarda [segundos, colonias completas, hormigas completas] de cada
        # evento "progress" de Java (uno por hormiga completada y otro por colonia completa), con el instante de
        # recepción; `cpu_jvm_s` es la CPU del hilo de Java que resolvió, desde que recibió la solicitud.
        details = {"mejor_factible": history, "motor": "acs-java-adaptado",
                   "semilla_inicial": initial_routes is not None,
                   "flota": "incumbente factible; candidatos internos pueden exceder k",
                   "traza_solicitada": bool(trace), "progreso": progress, "cpu_jvm_s": None}
        # An external constructed seed already exists before transmission. Retain
        # its independently checked observation even if setup exhausts the budget.
        if initial_routes is not None:
            history.append({"segundos": perf_counter() - start,
                            "costo": _validate(instance, initial_routes), "rutas": initial_routes,
                            "origen": "inicial_python"})
        if perf_counter() >= deadline:
            return initial_routes, 0, perf_counter() - start, details, "presupuesto_en_inicializacion"
        n = len(instance.amounts)
        fields = [str(n), str(int(instance.capacity)), str(int(instance.fleet)), str(int(seed)),
                  str(limit), str(-1 if initial_routes is None else len(initial_routes))]
        fields.extend(str(int(d)) for d in instance.amounts)
        fields.extend(str(int(d)) for d in instance.distances.ravel())
        if initial_routes is not None:
            for route in initial_routes:
                fields.extend([str(len(route)), *map(str, route)])
        body = " ".join(fields)
        remaining = deadline - perf_counter()
        if remaining <= 0:
            return initial_routes, 0, perf_counter() - start, details, "presupuesto_en_inicializacion"
        nanos = -1 if math.isinf(remaining) else max(0, int(remaining * 1e9))
        watchdog = perf_counter() + (max(60, remaining + 30) if math.isfinite(remaining) else 300)
        self._send_request(str(nanos) + " " + body + "\n", watchdog)
        initialization = None
        best_routes = initial_routes
        while True:
            time_left = watchdog - perf_counter()
            if time_left <= 0:
                self.close(force=True)
                raise RuntimeError("ACS superó el plazo de vigilancia del proceso")
            try:
                received, event = self._next_event(time_left)
            except RuntimeError:
                self.close(force=True)
                raise
            kind = event["event"]
            if kind == "initialized":
                initialization = received - start
            elif kind == "progress":
                # Java emite un aviso justo después de cada cambio de los contadores, así que nunca retroceden.
                sample = [round(received - start, 6), int(event["iterations"]), int(event["ants"])]
                if progress and (sample[1] < progress[-1][1] or sample[2] < progress[-1][2]):
                    raise RuntimeError("ACS progress went backwards: " + json.dumps(event))
                progress.append(sample)
            elif kind == "improvement":
                routes = event["routes"]
                cost = _validate(instance, routes)
                if cost != event["cost"]:
                    raise RuntimeError("ACS and Python disagree on route cost")
                if history and cost > history[-1]["costo"]:
                    raise RuntimeError("ACS incumbent cost increased")
                counters = [int(event["iterations"]), int(event["ants"])]
                if counters != (progress[-1][1:] if progress else [0, 0]):
                    raise RuntimeError("ACS progress does not match an improvement: " + json.dumps(counters))
                if not history or cost < history[-1]["costo"]:
                    # iteracion y hormigas: colonias y hormigas completas cuando Java observó la mejora (la
                    # encontró la hormiga en curso, o la semilla inicial con 0 y 0).
                    history.append({"segundos": received - start, "iteracion": counters[0],
                                    "hormigas": counters[1], "costo": cost,
                                    "rutas": routes, "origen": "acs_java"})
                    best_routes = routes
            elif kind == "done":
                if event["routes"] is not None:
                    cost = _validate(instance, event["routes"])
                    if cost != event["cost"]:
                        raise RuntimeError("ACS final cost mismatch")
                    if history and cost != history[-1]["costo"]:
                        raise RuntimeError("ACS final result differs from recorded improvement")
                    best_routes = event["routes"]
                if (progress[-1][1:] if progress else [0, 0]) != [event["iterations"], event["ants"]]:
                    raise RuntimeError("ACS progress does not match the final counters")
                details.update({"hormigas_completadas": event["ants"],
                                "observaciones_exceso_flota": event["rejected_fleet_observations"],
                                "observaciones_factibles": event["feasible_observations"],
                                "segundos_worker": event["elapsed_worker_s"],
                                "cpu_jvm_s": event["cpu_thread_s"]})
                status = "terminada" if best_routes is not None else "sin_solucion_factible"
                return best_routes, event["iterations"], initialization or (received - start), details, status
            else:
                raise RuntimeError("Unexpected ACS event: " + kind)

    def close(self, *, force=False):
        from contextlib import suppress

        process = self.process
        try:
            if process is None:
                return
            if process.poll() is None and not force:
                # Closing input ends the Java main loop after the current request.
                with suppress(OSError, subprocess.TimeoutExpired):
                    process.stdin.close()
                    process.wait(timeout=5)
            if process.poll() is None:
                process.kill()
                process.wait(timeout=5)
            if self._thread is not None and self._thread.ident is not None:
                self._thread.join(timeout=5)
            for pipe in (process.stdin, process.stdout):
                if pipe:
                    with suppress(OSError):
                        pipe.close()
        finally:
            self.process = None
            self._thread = None
            if self._stderr is not None:
                self._stderr.close()
                self._stderr = None

    def __exit__(self, exc_type, exc_value, traceback):
        self.close(force=exc_type is not None)

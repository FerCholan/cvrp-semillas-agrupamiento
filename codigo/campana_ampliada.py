"""Campaña CVRP secuencial con bloques verificados y reanudación explícita."""
from __future__ import annotations

import argparse
from contextlib import contextmanager, nullcontext
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import time
from uuid import uuid4
from zipfile import ZipFile, ZIP_DEFLATED


def now():
    return datetime.now(timezone.utc).isoformat()


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write(path, value):
    # Windows readers may briefly open a file without FILE_SHARE_DELETE.
    # Preserve the old complete JSON and retry the atomic replacement outside
    # any solver budget. A persistent error still stops the campaign explicitly.
    temporary = path.with_name(path.name + "." + uuid4().hex + ".tmp")
    with temporary.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(value, indent=2, ensure_ascii=False) + "\n")
        stream.flush()
        os.fsync(stream.fileno())
    deadline = time.monotonic() + 10
    delay = 0.02
    while True:
        try:
            os.replace(temporary, path)
            return
        except PermissionError:
            if time.monotonic() >= deadline:
                raise
            time.sleep(delay)
            delay = min(delay * 2, 0.25)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read_plan(root):
    content = (root / "PLAN_CONGELADO.json").read_bytes()
    return json.loads(content), sha256(content).hexdigest()


def verify_frozen(root, plan):
    for relative, expected in plan["frozen_files_sha256"].items():
        path = root / "codigo" / relative
        if not path.is_file() or digest(path) != expected:
            raise ValueError(f"Código/datos congelados modificados: {relative}")
    if digest(root / "seleccion.json") != plan["selection_sha256"]:
        raise ValueError("La selección congelada cambió")
    if "frozen_environment" in plan:
        expected = plan["frozen_environment"]
        lock = root / "codigo/requirements.txt" if "locked_versions" in expected else None
        actual = environment(lock)
        if actual["versions"] != expected["versions"] or actual["python"] != expected["python"]:
            raise ValueError("Cambió Python o una dependencia de la campaña congelada")
        if lock is not None and actual["locked_versions"] != expected["locked_versions"]:
            raise ValueError("Las versiones instaladas difieren del inventario congelado")


@contextmanager
def single_writer(root, filename="controller.lock"):
    stream = (root / filename).open("a+b")
    if os.fstat(stream.fileno()).st_size == 0:
        stream.write(b"0")
        stream.flush()
    stream.seek(0)
    try:
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        stream.close()
        raise RuntimeError("Ya hay un controlador activo en esta campaña")
    try:
        yield
    finally:
        stream.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(stream, fcntl.LOCK_UN)
        stream.close()


def compatible_plan_hashes(root, plan):
    accepted = {digest(root / "PLAN_CONGELADO.json")}
    ignored = {"frozen_files_sha256", "technical_amendments"}
    technical_files = {"campana_ampliada.py", "analizar_ampliacion.py", "test_campana_ampliada.py"}
    for amendment in plan.get("technical_amendments", []):
        previous_path = (root / amendment["previous_plan_file"]).resolve()
        if not previous_path.is_relative_to(root.resolve()) or digest(previous_path) != amendment["previous_plan_sha256"]:
            raise ValueError("Historial de revisión técnica inválido")
        previous = read(previous_path)
        if {key: value for key, value in previous.items() if key not in ignored} != {
            key: value for key, value in plan.items() if key not in ignored
        }:
            raise ValueError("La revisión técnica cambió el diseño científico")
        old_files, new_files = previous["frozen_files_sha256"], plan["frozen_files_sha256"]
        changed = {name for name in old_files.keys() | new_files.keys() if old_files.get(name) != new_files.get(name)}
        if not changed <= technical_files or sorted(changed) != sorted(amendment["changed_files"]):
            raise ValueError("La revisión modificó fuentes fuera del arreglo técnico declarado")
        accepted.add(amendment["previous_plan_sha256"])
    return accepted


def block_methods(plan, block):
    methods = list(plan["methods"])
    if block["seed"] == plan["cw_seed"]:
        methods.append(plan["deterministic"])
    return methods


def verify_batch_identity(data_directory, plan, block, plan_hash):
    sessions = set()
    for seconds in plan["seconds"]:
        metadata = read(data_directory / f"{seconds}s/corrida.json")
        if (metadata.get("block") != block or metadata.get("plan_sha256") != plan_hash
            or metadata.get("instancias") != [block["instance"]] or metadata.get("semillas") != [block["seed"]]
            or metadata.get("presupuesto_s") != seconds or metadata.get("presupuesto_iteraciones") is not None
            or sorted(metadata.get("metodos", [])) != sorted(block_methods(plan, block))
            or metadata.get("trazas_verificables") is not True
            or metadata.get("modo_inicializacion_hgs") != plan["modo_inicializacion_hgs"]
            or metadata.get("fraccion_preparacion_hgs") != plan["fraccion_preparacion_hgs"]
            or metadata.get("eps_factor_dbscan") != 1.0
            or metadata.get("sha256_ejecutor") != plan["frozen_files_sha256"]["piloto.py"]
            or metadata.get("sha256_config_hgs") != plan["frozen_files_sha256"]["fuentes/PyVRP/configs/cvrp.toml"]):
            raise ValueError(f"{block['id']}: metadatos de {seconds}s incompatibles con el plan")
        sessions.add(metadata.get("session"))
    if len(sessions) != 1 or None in sessions or "" in sessions:
        raise ValueError(f"{block['id']}: los plazos no pertenecen a una única sesión")


def verified_block(root, block, plan_hash, accepted_plan_hashes=None, *, plan=None):
    directory = root / "bloques" / block["id"]
    marker = directory / "READY.json"
    if not marker.exists():
        return None
    receipt = read(marker)
    accepted = {plan_hash} if accepted_plan_hashes is None else set(accepted_plan_hashes) | {plan_hash}
    if receipt["plan_sha256"] not in accepted or receipt["block"] != block:
        raise ValueError(f"Bloque de otra identidad: {block['id']}")
    files = receipt["files_sha256"]
    resolved_directory = directory.resolve()
    for relative, expected in files.items():
        path = (directory / relative).resolve()
        if not path.is_relative_to(resolved_directory) or not path.is_file() or digest(path) != expected:
            raise ValueError(f"Bloque confirmado dañado: {path}")
    if plan is not None and plan.get("schema_version") == 2:
        data = block_data_directory(root, block, receipt)
        required = required_validation_files(data, plan)
        required.add((data / "VALIDADO.json").resolve())
        listed = {(directory / relative).resolve() for relative in files}
        if not required <= listed or receipt["runs"] != len(block_methods(plan, block)) * len(plan["seconds"]):
            raise ValueError(f"{block['id']}: confirmación sin inventario completo")
        verify_batch_identity(data, plan, block, receipt["plan_sha256"])
    return receipt


def block_data_directory(root, block, receipt):
    directory = (root / "bloques" / block["id"]).resolve()
    data_directory = (directory / receipt.get("data_directory", ".")).resolve()
    if not data_directory.is_relative_to(directory):
        raise ValueError("Los datos del bloque salen de su carpeta")
    return data_directory


def _retry_access(operation):
    deadline = time.monotonic() + 10
    delay = 0.02
    while True:
        try:
            return operation()
        except PermissionError:
            if time.monotonic() >= deadline:
                raise
            time.sleep(delay)
            delay = min(delay * 2, 0.25)


def required_validation_files(directory, plan):
    return {(directory / f"{seconds}s/{name}").resolve()
            for seconds in plan["seconds"] for name in ("corrida.json", "soluciones.jsonl")}


def write_progress(path, value):
    try:
        write(path, value)
    except OSError as error:
        print(f"Aviso de seguimiento: {path.name}: {error}", file=sys.stderr, flush=True)


def validated_attempt(root, block, attempt, plan_hash, plan):
    validation = read(attempt / "VALIDADO.json")
    if validation["trace_without_routes"]:
        raise ValueError("El bloque contiene mejoras sin rutas verificables")
    hashes = {Path(path).resolve(): expected for path, expected in validation["inputs_sha256"].items()}
    if plan is not None and plan.get("schema_version") == 2:
        required = required_validation_files(attempt, plan)
        required.update((root / "codigo/datos" / f"{block['instance']}{suffix}").resolve() for suffix in (".vrp", ".sol"))
        if (validation.get("block") != block or validation.get("plan_sha256") != plan_hash
            or validation["runs"] != len(block_methods(plan, block)) * len(plan["seconds"])
            or set(hashes) != required):
            raise ValueError(f"{block['id']}: identidad o inventario del intento inválido")
        if not required_validation_files(attempt, plan) <= {
            path for path in required if path.is_relative_to(attempt.resolve())
        }:
            raise ValueError(f"{block['id']}: archivos de corrida fuera del intento")
    for source, expected in hashes.items():
        if not source.is_relative_to(root) or _retry_access(lambda: digest(source)) != expected:
            raise ValueError(f"El insumo cambió después de validarse o está fuera de la campaña: {source}")
    if plan is not None and plan.get("schema_version") == 2:
        verify_batch_identity(attempt, plan, block, plan_hash)
    return validation, hashes


def commit_block(root, block, attempt, plan_hash, *, plan=None):
    """Publish a verified copy and READY last; never rename or delete directories.

    A unique data subdirectory preserves any earlier interrupted copy. The source
    attempt stays available even when Windows readers hold its files open.
    """
    root, attempt = root.resolve(), attempt.resolve()
    directory = (root / "bloques" / block["id"]).resolve()
    if not attempt.is_relative_to(root / "intentos") or not directory.is_relative_to(root / "bloques"):
        raise ValueError("Ruta de publicación fuera de la campaña")
    if (directory / "READY.json").exists():
        raise ValueError("El bloque ya está confirmado; no se sobrescribe")
    validation, validated_hashes = validated_attempt(root, block, attempt, plan_hash, plan)
    directory.mkdir(parents=True, exist_ok=True)
    data_directory = directory / ("datos-" + uuid4().hex[:12])
    data_directory.mkdir(exist_ok=False)
    copied_hashes = {}
    for source in sorted(attempt.rglob("*")):
        if not source.is_file() or source.name.endswith(".tmp"):
            continue
        relative = source.relative_to(attempt)
        destination = data_directory / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        expected = validated_hashes.get(source.resolve())
        if expected is None:
            expected = _retry_access(lambda: digest(source))
        _retry_access(lambda: shutil.copy2(source, destination))
        if _retry_access(lambda: digest(destination)) != expected:
            raise ValueError(f"Copia de bloque incompatible: {destination}")
        copied_hashes[relative.as_posix()] = expected
    validation["inputs_sha256"] = {
        str(data_directory / Path(path).relative_to(attempt)) if Path(path).is_relative_to(attempt) else path: expected
        for path, expected in validation["inputs_sha256"].items()
    }
    write(data_directory / "VALIDADO.json", validation)
    copied_hashes["VALIDADO.json"] = digest(data_directory / "VALIDADO.json")
    receipt = {"block": block, "plan_sha256": plan_hash, "time_utc": now(), "runs": validation["runs"],
               "data_directory": data_directory.name, "source_attempt": attempt.relative_to(root).as_posix(),
               "publication": "verified-copy; source retained; READY written last; no directory renames",
               "files_sha256": {(Path(data_directory.name) / relative).as_posix(): expected
                                 for relative, expected in copied_hashes.items()}}
    if plan is not None and plan.get("schema_version") == 2:
        required = required_validation_files(attempt, plan)
        if not all(path.relative_to(attempt).as_posix() in copied_hashes for path in required):
            raise ValueError(f"{block['id']}: faltan archivos validados en la copia")
        verify_batch_identity(data_directory, plan, block, plan_hash)
    write(directory / "READY.json", receipt)
    verified_block(root, block, plan_hash, plan=plan)
    return receipt


def environment(requirements_path=None):
    from importlib.metadata import version
    info = {"python": sys.version, "executable": sys.executable, "platform": platform.platform(),
            "processor": os.environ.get("PROCESSOR_IDENTIFIER", platform.processor()),
            "cpu_logical": os.cpu_count(),
            "versions": {package: version(package) for package in (
                "pyvrp", "vrplib", "numpy", "scipy", "scikit-learn", "threadpoolctl")},
            "thread_environment": {key: os.environ.get(key) for key in (
                "OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS")}}
    if requirements_path is not None:
        from packaging.requirements import Requirement
        locked = {}
        for line in requirements_path.read_text(encoding="utf-8").splitlines():
            line = line.partition("#")[0].strip()
            if not line:
                continue
            requirement = Requirement(line)
            if requirement.marker is not None and not requirement.marker.evaluate():
                continue
            installed = version(requirement.name)
            if installed not in requirement.specifier:
                raise ValueError(f"Dependencia incompatible: {requirement.name} {installed}, se requiere {requirement.specifier}")
            locked[requirement.name] = installed
        info["locked_versions"] = locked
    return info


REPORT_FILES = {
    "corridas_al_limite.csv", "por_instancia.csv", "resumen_metodos.csv", "pares.csv",
    "comparacion_pareada.csv", "contrastes.csv", "contrastes_por_instancia.csv", "INFORME.md",
    "DETALLE_VALIDACION.md", "contrastes_y_factibilidad.png", "contrastes_y_factibilidad.pdf",
}


def export_inventory(root, analysis, expected_plan_hash):
    if analysis.parent != root / "analisis":
        raise ValueError("La carpeta del informe no pertenece al análisis de la campaña")
    plan, plan_hash = read_plan(root)
    provenance_path = analysis / "procedencia_analisis.json"
    provenance_bytes = provenance_path.read_bytes()
    provenance = json.loads(provenance_bytes)
    if (expected_plan_hash is not None and plan_hash != expected_plan_hash
        or provenance["plan_sha256"] != plan_hash
        or provenance["analizador_sha256"] != plan["frozen_files_sha256"]["analizar_ampliacion.py"]):
        raise ValueError("El plan o el analizador al exportar difiere del usado en el análisis")
    inventory = {}

    def add(directory, filename, checksum):
        path = (directory / filename).resolve()
        if not path.is_relative_to(directory) or not directory.is_relative_to(root):
            raise ValueError(f"Archivo de exportación fuera de su carpeta: {filename}")
        if inventory.setdefault(path, checksum) != checksum:
            raise ValueError(f"Referencias de exportación incompatibles: {path}")

    add(root, "PLAN_CONGELADO.json", plan_hash)
    add(root, "seleccion.json", plan["selection_sha256"])
    for filename, checksum in plan["frozen_files_sha256"].items():
        add(root / "codigo", filename, checksum)
    for amendment in plan.get("technical_amendments", []):
        add(root, amendment["previous_plan_file"], amendment["previous_plan_sha256"])
    if "inventory_sha256" in plan:
        add(root, "inventario_remoto.json", plan["inventory_sha256"])
    elif plan.get("schema_version") != 2 and (root / "inventario_remoto.json").is_file():
        add(root, "inventario_remoto.json", digest(root / "inventario_remoto.json"))
    blocks = provenance["blocks_sha256"]
    if set(blocks) != {block["id"] for block in plan["blocks"]}:
        raise ValueError("El inventario del análisis difiere de los bloques previstos")
    inputs = {}
    for block in plan["blocks"]:
        directory = (root / "bloques" / block["id"]).resolve()
        if directory.parent != root / "bloques":
            raise ValueError(f"Carpeta de bloque inválida: {directory}")
        ready = (directory / "READY.json").read_bytes()
        if sha256(ready).hexdigest() != blocks[block["id"]]:
            raise ValueError(f"Confirmación de bloque modificada después del análisis: {block['id']}")
        receipt = json.loads(ready)
        add(directory, "READY.json", blocks[block["id"]])
        for filename, checksum in receipt["files_sha256"].items():
            add(directory, filename, checksum)
        data = block_data_directory(root, block, receipt)
        for path in required_validation_files(data, plan):
            inputs[str(path)] = inventory[path]
    for name in plan["instances"]:
        for suffix in (".sol", ".vrp"):
            path = (root / "codigo/datos" / (name + suffix)).resolve()
            inputs[str(path)] = inventory[path]
    if inputs != provenance["inputs_sha256"]:
        raise ValueError("Los archivos confirmados para exportación difieren de los analizados")
    output_hashes = provenance.get("outputs_sha256")
    if output_hashes is None and plan.get("schema_version") != 2:
        output_hashes = {name: digest(analysis / name) for name in REPORT_FILES}
    if not isinstance(output_hashes, dict) or set(output_hashes) != REPORT_FILES:
        raise ValueError("Faltan productos del informe en el inventario del análisis")
    for name, checksum in output_hashes.items():
        add(analysis, name, checksum)
    add(analysis, provenance_path.name, sha256(provenance_bytes).hexdigest())
    return inventory


def export_campaign(root, analysis, expected_plan_hash=None):
    root, analysis = root.resolve(), analysis.resolve()
    inventory = export_inventory(root, analysis, expected_plan_hash)
    exports = root / "exports"
    exports.mkdir(exist_ok=True)
    target = exports / ("CVRP-AMPLIACION-" + analysis.name + ".zip")
    sidecar = target.with_suffix(".zip.sha256")
    if target.exists() or sidecar.exists():
        raise FileExistsError(f"La exportación ya existe: {target}")
    temporary = exports / (target.name + "." + uuid4().hex + ".tmp")
    try:
        with ZipFile(temporary, "x", ZIP_DEFLATED) as archive:
            for path in sorted(inventory):
                archive.write(path, path.relative_to(root).as_posix())
        with ZipFile(temporary) as archive:
            if len(archive.infolist()) != len(inventory):
                raise ValueError("El paquete no contiene el número previsto de archivos")
            for path, expected in inventory.items():
                name = path.relative_to(root).as_posix()
                if sha256(archive.read(name)).hexdigest() != expected:
                    raise ValueError(f"El archivo empaquetado difiere de la evidencia: {name}")
        checksum = digest(temporary)
        _retry_access(lambda: temporary.rename(target))
    finally:
        temporary.unlink(missing_ok=True)
    with sidecar.open("x", encoding="utf-8") as stream:
        stream.write(checksum + "  " + target.name + "\n")
    return {"path": str(target), "sha256": checksum, "bytes": target.stat().st_size}


def run_block(root, index, attempt, expected_plan_hash=None):
    root, attempt = root.resolve(), attempt.resolve()
    with single_writer(root, "worker.lock"):
        _run_block(root, index, attempt, expected_plan_hash)


def _run_block(root, index, attempt, expected_plan_hash=None):
    # Scientific modules are imported only in this isolated block worker.
    import copy
    import csv
    from types import SimpleNamespace
    import tomli
    from threadpoolctl import threadpool_limits
    import piloto
    from acs_bridge import AcsBridge
    from analizar_comparacion import analyse_batches

    plan, plan_hash = read_plan(root)
    if expected_plan_hash is not None and plan_hash != expected_plan_hash:
        raise ValueError("El plan cambió desde que el controlador lanzó el bloque")
    block = plan["blocks"][index]
    if not attempt.is_relative_to(root / "intentos"):
        raise ValueError("El intento debe quedar en la carpeta de la campaña")
    verify_frozen(root, plan)
    attempt.mkdir(parents=True, exist_ok=False)
    manifest = read(piloto.DATA / "procedencia.json")
    hashes = {entry["file"]: entry["sha256"] for entry in manifest["archivos"]}
    config = tomli.loads(piloto.CONFIG.read_text(encoding="utf-8"))
    use_acs = any(method in piloto.ACS_METHODS for method in plan["methods"])
    with threadpool_limits(limits=1), (AcsBridge() if use_acs else nullcontext()) as bridge:
        instance = piloto.load_instance(block["instance"], hashes)
        warm = piloto.load_instance("A-n32-k5", hashes)
        args = SimpleNamespace(eps_factor=1.0, traza=True, iterations=3, seconds=None,
                               modo_inicializacion_hgs=plan.get("modo_inicializacion_hgs", "historico"),
                               fraccion_preparacion_hgs=plan.get("fraccion_preparacion_hgs", 0.20))
        with (attempt / "calentamiento.jsonl").open("w", encoding="utf-8") as output:
            for method in plan["methods"]:
                row = piloto.run_case(warm, method, 0, args, config, bridge)
                output.write(json.dumps(row, ensure_ascii=False) + "\n")
        budgets = plan["seconds"]
        offset = index % len(budgets)
        budgets = budgets[offset:] + budgets[:offset]
        directories = []
        env = environment()
        session = uuid4().hex
        completed = 0
        total = len(plan["seconds"]) * len(block_methods(plan, block))
        for budget_index, seconds in enumerate(budgets):
            args = copy.copy(args)
            args.seconds, args.iterations = seconds, None
            methods = list(plan["methods"])
            method_offset = (index + budget_index) % len(methods)
            methods = methods[method_offset:] + methods[:method_offset]
            if block["seed"] == plan["cw_seed"]:
                methods.append(plan["deterministic"])
            directory = attempt / f"{seconds}s"
            directory.mkdir()
            directories.append(directory)
            metadata = {"fecha_utc": now(), "session": session, "block": block, **env,
                        "instancias": [instance.name], "semillas": [block["seed"]], "metodos": methods,
                        "presupuesto_s": seconds, "presupuesto_iteraciones": None,
                        "eps_factor_dbscan": 1.0, "traza": True, "rotar_metodos": True, "trazas_verificables": True,
                        "modo_inicializacion_hgs": args.modo_inicializacion_hgs,
                        "fraccion_preparacion_hgs": args.fraccion_preparacion_hgs,
                        "condiciones": plan["conditions"], "calentamiento": {"instance": "A-n32-k5", "seed": 0, "iterations": 3},
                        "aco": bridge.metadata if bridge is not None else None, "sha256_config_hgs": digest(piloto.CONFIG),
                        "sha256_ejecutor": digest(Path(piloto.__file__)),
                        "plan_sha256": plan_hash}
            write(directory / "corrida.json", metadata)
            with (directory / "resumen.csv").open("w", newline="", encoding="utf-8") as csv_file, (
                directory / "soluciones.jsonl"
            ).open("w", encoding="utf-8") as json_file:
                writer = None
                for method in methods:
                    row = piloto.run_case(instance, method, None if method == "clarke-wright" else block["seed"], args, config, bridge)
                    json_file.write(json.dumps(row, ensure_ascii=False) + "\n")
                    json_file.flush()
                    flat = {key: value for key, value in row.items() if key not in {"rutas", "cargas", "detalle"}}
                    flat["faltas"] = ",".join(flat["faltas"])
                    if writer is None:
                        writer = csv.DictWriter(csv_file, fieldnames=list(flat))
                        writer.writeheader()
                    writer.writerow(flat)
                    csv_file.flush()
                    completed += 1
                    write_progress(attempt / "progreso.json", {"time_utc": now(), "block": block,
                          "completed": completed, "total": total, "seconds": seconds,
                          "method": method, "status": row["estado"]})
                    print(f"{block['id']} {seconds}s {method}: factible_final={row['factible']} costo={row['costo']}", flush=True)
        rows, inputs = analyse_batches(directories, piloto.DATA)
        write(attempt / "VALIDADO.json", {"time_utc": now(), "runs": len(rows),
              "plan_sha256": plan_hash, "block": block,
              "feasible_on_time": sum(row["factible_al_limite"] for row in rows),
              "trace_without_routes": sum(row["evidencia_al_limite"] == "traza_sin_rutas_intermedias" for row in rows),
              "inputs_sha256": inputs})


def run_campaign(root, resume=False):
    root = root.resolve()
    with single_writer(root):
        # A worker can outlive an unexpectedly closed controller. Never overlap it.
        with single_writer(root, "worker.lock"):
            pass
        plan, plan_hash = read_plan(root)
        plan_path = root / "PLAN_CONGELADO.json"
        verify_frozen(root, plan)
        accepted_hashes = compatible_plan_hashes(root, plan)
        if resume:
            (root / "STOP_REQUESTED").unlink(missing_ok=True)
        for name in ("bloques", "intentos", "logs"):
            (root / name).mkdir(exist_ok=True)
        state = {"status": "running", "started_utc": now(), "pid": os.getpid(), "plan_sha256": plan_hash,
                 "completed_blocks": 0, "total_blocks": len(plan["blocks"]), "completed_runs": 0,
                 "planned_runs": plan["expected_stochastic"] + plan["expected_deterministic"]}
        env = dict(os.environ)
        for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
            env[key] = "1"
        env.update(PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
        if not env.get("JAVA_HOME") and Path("C:/Program Files/Java/jdk-21/bin/java.exe").exists():
            env["JAVA_HOME"] = "C:/Program Files/Java/jdk-21"
        hidden = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
        try:
            # Validate all confirmed blocks before starting any new computation.
            receipts = {}
            for block in plan["blocks"]:
                receipt = verified_block(root, block, plan_hash, accepted_hashes, plan=plan)
                if receipt is not None:
                    receipts[block["id"]] = receipt
            state.update(completed_blocks=len(receipts), completed_runs=sum(r["runs"] for r in receipts.values()))
            write(root / "ESTADO.json", state)
            for block in plan["blocks"]:
                if block["id"] in receipts:
                    continue
                if (root / "STOP_REQUESTED").exists():
                    state.update(status="paused", updated_utc=now())
                    write(root / "ESTADO.json", state)
                    return
                verify_frozen(root, plan)
                if digest(plan_path) != plan_hash:
                    raise ValueError("El plan cambió durante la campaña")
                recoverable = []
                if plan.get("schema_version") == 2:
                    recoverable = sorted(p for p in (root / "intentos").glob(block["id"] + "-*")
                                         if p.is_dir() and (p / "VALIDADO.json").is_file())
                    if len(recoverable) > 1:
                        raise ValueError(f"{block['id']}: múltiples intentos validados, revisar su procedencia")
                if recoverable:
                    attempt = recoverable[0]
                    print(f"Recuperando intento validado: {attempt.name}", flush=True)
                else:
                    attempt = root / "intentos" / (block["id"] + "-" + uuid4().hex[:8])
                state.update(current_block=block, current_attempt=str(attempt), updated_utc=now())
                write_progress(root / "ESTADO.json", state)
                if not recoverable:
                    launch_block(root, block, attempt, plan_hash, state, env, hidden)
                if digest(plan_path) != plan_hash:
                    raise ValueError("El plan cambió antes de publicar el bloque")
                verify_frozen(root, plan)
                receipt = commit_block(root, block, attempt, plan_hash, plan=plan)
                state.update(completed_blocks=state["completed_blocks"] + 1,
                             completed_runs=state["completed_runs"] + receipt["runs"], updated_utc=now())
                state.pop("current_progress", None)
                write_progress(root / "ESTADO.json", state)
                print(f"BLOQUE GUARDADO {state['completed_blocks']}/{state['total_blocks']}; corridas {state['completed_runs']}/{state['planned_runs']}", flush=True)
            state.update(status="analyzing", updated_utc=now())
            write(root / "ESTADO.json", state)
            analysis = root / "analisis" / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
            subprocess.run([sys.executable, str(root / "codigo/analizar_ampliacion.py"), "--root", str(root),
                            "--output", str(analysis)], cwd=root / "codigo", env=env, check=True, **hidden)
            state.update(status="exporting", analysis=str(analysis), updated_utc=now())
            write(root / "ESTADO.json", state)
            export = export_campaign(root, analysis, plan_hash)
            state.update(status="complete", finished_utc=now(), analysis=str(analysis), export=export)
            state.pop("current_block", None)
            state.pop("current_attempt", None)
            write(root / "ESTADO.json", state)
            print("CAMPAÑA COMPLETA. Informe:", analysis, flush=True)
        except BaseException as error:
            state.update(status="error", error=f"{type(error).__name__}: {error}", updated_utc=now())
            write_progress(root / "ESTADO.json", state)
            raise


def launch_block(root, block, attempt, plan_hash, state, env, hidden):
    log = root / "logs" / (attempt.name + ".log")
    command = [sys.executable, str(root / "codigo/campana_ampliada.py"), "bloque", "--root", str(root),
               "--index", str(block["index"]), "--attempt", str(attempt), "--plan-sha256", plan_hash]
    with log.open("w", encoding="utf-8") as stream:
        process = subprocess.Popen(command, cwd=root / "codigo", env=env, stdout=stream,
                                   stderr=subprocess.STDOUT, **hidden)
        heartbeat = 0
        while process.poll() is None:
            time.sleep(1)
            if time.monotonic() - heartbeat < 15:
                continue
            heartbeat = time.monotonic()
            try:
                progress = read(attempt / "progreso.json")
            except (OSError, ValueError):
                progress = None
            state.update(worker_pid=process.pid, updated_utc=now(), current_progress=progress)
            write_progress(root / "ESTADO.json", state)
        if process.returncode:
            raise RuntimeError(f"Falló el bloque {block['id']}; se conserva {attempt} y {log}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["ejecutar", "reanudar", "estado", "parar", "bloque"])
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--index", type=int)
    parser.add_argument("--attempt", type=Path)
    parser.add_argument("--plan-sha256")
    args = parser.parse_args()
    if args.action == "estado":
        print(json.dumps(read(args.root / "ESTADO.json"), indent=2, ensure_ascii=False))
    elif args.action == "parar":
        write(args.root / "STOP_REQUESTED", {"requested_utc": now()})
        print("Parada solicitada: terminará el bloque actual y conservará todo lo confirmado.")
    elif args.action == "bloque":
        if args.index is None or args.index < 0 or args.attempt is None:
            parser.error("bloque requiere --index no negativo y --attempt")
        run_block(args.root, args.index, args.attempt, args.plan_sha256)
    else:
        run_campaign(args.root, args.action == "reanudar")


if __name__ == "__main__":
    main()

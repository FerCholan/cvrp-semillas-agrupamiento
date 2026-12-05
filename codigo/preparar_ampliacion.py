"""Reserva casos X por metadatos y prepara una campaña CVRP independiente."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
import shutil
import tempfile
from urllib.request import Request, urlopen

from analizar_comparacion import read_problem
from campana_ampliada import _retry_access, environment

ROOT = Path(__file__).resolve().parent
COMMIT = "34985dd200238b69b8eb18abb8e4b0f6fd8b9257"
RAW = f"https://raw.githubusercontent.com/vidalt/CVRPLIB/{COMMIT}"
SELECTION_KEY = "CVRP-inicializacion-opcional-v2"
HGS_METHODS = ["hgs", "centros-aleatorios-hgs", "kmeans-hgs", "dbscan-hgs"]
DEVELOPMENT = ("X-n200-k36", "X-n214-k11", "X-n284-k15")
HISTORICAL_PLAN_SHA256 = "32944667c9e5d586d5471eac85effcb91e08b330a2590c05bf66b0eba5360c62"


def download(url):
    request = Request(url, headers={"User-Agent": "CVRP-reproducible-evaluation"})
    with urlopen(request, timeout=60) as response:
        return response.read()


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read_development_data(directory):
    directory = directory.resolve()
    if directory.name != "datos" or directory.parent.name != "codigo":
        raise ValueError("--datos-locales requiere la carpeta codigo/datos de la evaluación archivada")
    plan_bytes = (directory.parent.parent / "PLAN_CONGELADO.json").read_bytes()
    if sha256(plan_bytes).hexdigest() != HISTORICAL_PLAN_SHA256:
        raise ValueError("El plan de los datos locales difiere del plan histórico auditado")
    plan = json.loads(plan_bytes)
    frozen = plan["frozen_files_sha256"]
    manifest_bytes = (directory / "procedencia.json").read_bytes()
    if sha256(manifest_bytes).hexdigest() != frozen["datos/procedencia.json"]:
        raise ValueError("El manifiesto de datos locales difiere del plan histórico")
    records = {entry["file"]: entry for entry in json.loads(manifest_bytes)["archivos"]}
    contents = {}
    for name in DEVELOPMENT:
        if name not in plan["instances"]:
            raise ValueError(f"{name}: caso ausente del plan histórico")
        for suffix, category in ((".vrp", "Instances"), (".sol", "Solutions")):
            filename = name + suffix
            record = records[filename]
            content = (directory / filename).read_bytes()
            if (record["source"] != f"{RAW}/X/{category}/{filename}"
                or sha256(content).hexdigest() != record["sha256"]
                or record["sha256"] != frozen[f"datos/{filename}"]):
                raise ValueError(f"{filename}: procedencia o hash incompatible con el plan histórico")
            contents[filename] = content
    return contents


def prepare(destination, phase, mode, fraction, conditions, previous_plans=(), local_data=None):
    if phase not in ("desarrollo", "evaluacion") or mode not in ("respaldo", "acotado"):
        raise ValueError("Fase o modo de inicialización desconocido")
    if not math.isfinite(fraction) or not 0 < fraction < 1:
        raise ValueError("La fracción de preparación debe estar entre 0 y 1")
    if local_data is not None and phase != "desarrollo":
        raise ValueError("--datos-locales solo corresponde a la fase de desarrollo")
    destination = destination.resolve()
    if destination.exists():
        raise FileExistsError(f"La carpeta de destino ya existe: {destination}")
    if any(destination.is_relative_to(ROOT / folder) for folder in ("fuentes", "adaptaciones")):
        raise ValueError("La salida debe quedar fuera de las carpetas de fuentes que se copian")
    local_contents = read_development_data(local_data) if local_data is not None else None
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".preparacion-cvrp-", dir=destination.parent) as temporary:
        staged = Path(temporary) / "campana"
        staged.mkdir()
        result = prepare_contents(staged, phase, mode, fraction, conditions, previous_plans, local_contents)
        # On Windows rename refuses an existing destination. On POSIX acquire
        # an exclusive empty directory before replacing it with our staged one.
        if os.name == "nt":
            _retry_access(lambda: staged.rename(destination))
        else:
            destination.mkdir()
            try:
                staged.rename(destination)
            except OSError:
                destination.rmdir()
                raise
    print(json.dumps({"root": str(destination), **result}, indent=2))


def prepare_contents(destination, phase, mode, fraction, conditions, previous_plans, local_contents):
    code = destination / "codigo"
    code.mkdir()
    manifest = json.loads((ROOT / "datos/procedencia.json").read_text(encoding="utf-8"))
    exposed = {Path(record["file"]).stem for record in manifest["archivos"]}
    registry = ROOT / "instancias_observadas.json"
    observed = json.loads(registry.read_text(encoding="utf-8"))
    exposed.update(observed["instancias"])
    for previous in previous_plans:
        exposed.update(json.loads(previous.read_text(encoding="utf-8-sig"))["instances"])
    for path in (ROOT / "resultados").rglob("corrida.json"):
        exposed.update(json.loads(path.read_text(encoding="utf-8-sig")).get("instancias", []))
    selection = {"key": SELECTION_KEY, "commit": COMMIT, "fase": phase,
                 "previously_exposed": sorted(exposed), "strata": [], "technical_exclusions": []}
    if local_contents is not None:
        selection["datos_locales_plan_sha256"] = HISTORICAL_PLAN_SHA256
    if phase == "evaluacion":
        api = f"https://api.github.com/repos/vidalt/CVRPLIB/git/trees/{COMMIT}?recursive=1"
        tree_bytes = download(api)
        tree = json.loads(tree_bytes)
        if tree.get("truncated"):
            raise ValueError("GitHub devolvió un inventario truncado")
        (destination / "inventario_remoto.json").write_bytes(tree_bytes)
        names = [Path(row["path"]).stem for row in tree["tree"]
                 if re.fullmatch(r"X/Instances/X-n\d+-k\d+\.vrp", row["path"])]
        strata = [(lower, upper, sorted(
            (name for name in names if name not in exposed
             and lower <= int(re.search(r"-n(\d+)", name).group(1)) - 1 <= upper),
            key=lambda name: sha256(f"{SELECTION_KEY}|{name}".encode()).hexdigest()), 4)
            for lower, upper in ((100, 199), (200, 299), (300, 399))]
        selection["rule"] = "4 eligible unseen names per customer-size stratum, ascending SHA256(key|name)"
    else:
        strata = [(None, None, list(DEVELOPMENT), len(DEVELOPMENT))]
        selection["rule"] = "Previously observed diagnostic cases, fixed by protocol"
    for source in ROOT.glob("*.py"):
        shutil.copy2(source, code / source.name)
    for filename in ("requirements.in", "requirements.txt", "PROTOCOLO_INICIALIZACION_OPCIONAL.md",
                     "instancias_observadas.json"):
        shutil.copy2(ROOT / filename, code / filename)
    for name in ("PyVRP", "VeRyPy", "ACS-original"):
        shutil.copytree(ROOT / "fuentes" / name, code / "fuentes" / name,
                        ignore=shutil.ignore_patterns(".git", "__pycache__", "*.pyc", "build"))
    shutil.copytree(ROOT / "adaptaciones", code / "adaptaciones",
                    ignore=shutil.ignore_patterns("build", "__pycache__", "*.pyc"))
    data = code / "datos"
    data.mkdir()
    records = []
    # A-n32-k5 is solely for warm-up; no other exposed instance enters evaluation.
    for record in manifest["archivos"]:
        if record["file"].startswith("A-n32-k5."):
            content = (ROOT / "datos" / record["file"]).read_bytes()
            if sha256(content).hexdigest() != record["sha256"]:
                raise ValueError(f"{record['file']}: archivo de calentamiento distinto del manifiesto")
            (data / record["file"]).write_bytes(content)
            records.append(record)
    chosen = []
    for lower, upper, candidates, count in strata:
        selected = []
        for name in candidates:
            downloaded = []
            for suffix, category in ((".vrp", "Instances"), (".sol", "Solutions")):
                url = f"{RAW}/X/{category}/{name}{suffix}"
                path = data / (name + suffix)
                path.write_bytes(local_contents[path.name] if local_contents is not None else download(url))
                downloaded.append({"file": path.name, "source": url, "sha256": digest(path)})
            try:
                problem = read_problem(data, name, canonical=True)
                if lower is not None and not lower <= len(problem.coords) - 1 <= upper:
                    raise ValueError(f"{name}: dimensión incompatible con el estrato")
            except ValueError as error:
                selection["technical_exclusions"].append({"name": name, "reason": str(error)})
                for suffix in (".vrp", ".sol"):
                    (data / (name + suffix)).unlink()
                continue
            selected.append({"name": name, "customers": len(problem.coords) - 1,
                             "capacity": problem.capacity, "fleet": problem.fleet,
                             "demand_capacity_ratio": sum(problem.demand) / (problem.fleet * problem.capacity)})
            chosen.append(name)
            records.extend(downloaded)
            if len(selected) == count:
                break
        if len(selected) != count:
            raise ValueError(f"Faltan casos compatibles en el grupo {lower}-{upper}: {len(selected)}/{count}")
        selection["strata"].append({"customers": [lower, upper], "candidate_order": candidates, "selected": selected})
    (destination / "seleccion.json").write_text(json.dumps(selection, indent=2) + "\n", encoding="utf-8")
    (data / "procedencia.json").write_text(json.dumps({
        "piloto": ["A-n32-k5"], "ampliado": chosen, "evaluacion": chosen, "archivos": records,
    }, indent=2) + "\n", encoding="utf-8")
    seeds = [101, 106, 109] if phase == "desarrollo" else list(range(201, 211))
    budgets = [20] if phase == "desarrollo" else [2, 8, 20]
    methods = HGS_METHODS if phase == "desarrollo" else [*HGS_METHODS, "acs"]
    cw_seed = None if phase == "desarrollo" else seeds[0]
    blocks = [{"instance": name, "seed": seed} for name in chosen for seed in seeds]
    blocks.sort(key=lambda row: sha256(f"{SELECTION_KEY}|block|{row['instance']}|{row['seed']}".encode()).hexdigest())
    for index, block in enumerate(blocks):
        block.update(index=index, id=f"{index:03d}-{block['instance']}-s{block['seed']}")
    files = {path.relative_to(code).as_posix(): digest(path) for path in sorted(code.rglob("*")) if path.is_file()}
    plan = {"created_utc": datetime.now(timezone.utc).isoformat(), "campaign": f"{SELECTION_KEY}-{phase}-{mode}",
            "schema_version": 2, "fase": phase, "selection_key": SELECTION_KEY,
            "instances": chosen, "seeds": seeds, "seconds": budgets, "methods": methods,
            "modo_inicializacion_hgs": mode, "fraccion_preparacion_hgs": fraction,
            "deterministic": "clarke-wright", "cw_seed": cw_seed, "blocks": blocks,
            "expected_stochastic": len(blocks) * len(methods) * len(budgets),
            "expected_deterministic": len(chosen) * len(budgets) if cw_seed is not None else 0,
            "planned_search_seconds": len(blocks) * len(methods) * sum(budgets),
            "frozen_files_sha256": files, "selection_sha256": digest(destination / "seleccion.json"),
            "frozen_environment": environment(code / "requirements.txt"),
            "conditions": conditions,
            "primary_budget_seconds": 20,
            "primary_pairs": [[method, baseline] for method in ("kmeans-hgs", "dbscan-hgs")
                              for baseline in ("hgs", "centros-aleatorios-hgs")]}
    if phase == "evaluacion":
        plan["inventory_sha256"] = digest(destination / "inventario_remoto.json")
    (destination / "PLAN_CONGELADO.json").write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
    return {"instances": chosen, "blocks": len(blocks),
            "runs": plan["expected_stochastic"] + plan["expected_deterministic"],
            "nominal_search_hours": plan["planned_search_seconds"] / 3600}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--fase", choices=("desarrollo", "evaluacion"), required=True)
    parser.add_argument("--modo", choices=("respaldo", "acotado"), required=True)
    parser.add_argument("--fraccion", type=float, default=0.20)
    parser.add_argument("--condiciones", required=True, help="Condiciones de ejecución declaradas por quien prepara el plan.")
    parser.add_argument("--excluir-plan", action="append", type=Path, default=[],
                        help="Plan previo con instancias ya observadas; se puede repetir.")
    parser.add_argument("--datos-locales", type=Path,
                        help="Solo desarrollo. Carpeta codigo/datos de la evaluación CVRP archivada del 18 de noviembre.")
    args = parser.parse_args()
    prepare(args.output, args.fase, args.modo, args.fraccion, args.condiciones, args.excluir_plan, args.datos_locales)

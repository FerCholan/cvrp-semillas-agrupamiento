"""Ejecuta dos filas del apéndice de PyVRP con su CLI histórica."""

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import csv
from hashlib import sha256
from importlib.metadata import version
import json
from pathlib import Path
import platform
from time import process_time

from pyvrp.cli import solve
from pyvrp.read import read
from threadpoolctl import threadpool_limits

from piloto import CONFIG, DATA, load_instance

PUBLISHED = {"X-n106-k14": 26376.0, "X-n110-k13": 14971.0}


def replica_case(instance, seed):
    path = DATA / f"{instance.name}.vrp"
    budget = (len(instance.coords) - 1) * 240 / 100 * (2183 / 2014)
    with threadpool_limits(limits=1):
        data = read(path, instance_format="vrplib", round_func="round")
        start_cpu = process_time()
        result = solve(
            str(path), "vrplib", "round", seed, budget, None, None, None,
            config_loc=str(CONFIG),
        )
        cpu_seconds = process_time() - start_cpu
    routes = [route.visits() for route in result.best.get_routes()]
    cost, loads, errors = instance.check(routes)
    case_errors = [error for error in errors if error != "flota"]
    if case_errors or not result.is_feasible() or cost != result.cost():
        raise ValueError(f"{instance.name}, semilla {seed}: solución inválida ({errors})")
    return {
        "instancia": instance.name, "semilla": seed,
        "costo": cost, "referencia": instance.reference,
        "media_publicada": PUBLISHED[instance.name],
        "brecha_pct": (cost / instance.reference - 1) * 100,
        "presupuesto_s": budget, "segundos": result.runtime,
        "segundos_cpu": cpu_seconds, "iteraciones": result.num_iterations,
        "vehiculos": len(routes), "flota_permitida_cli": data.num_vehicles,
        "limite_piloto": instance.fleet, "cumple_flota_piloto": "flota" not in errors,
        "rutas": routes, "cargas": loads,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--procesos", type=int, default=1, choices=range(1, 11))
    args = parser.parse_args()

    manifest = json.loads((DATA / "procedencia.json").read_text(encoding="utf-8"))
    hashes = {record["file"]: record["sha256"] for record in manifest["archivos"]}
    instances = [load_instance(name, hashes) for name in manifest["replica_pyvrp"]]
    seeds = list(range(1, 11))
    args.output.mkdir(parents=True, exist_ok=False)
    metadata = {
        "plataforma": platform.platform(), "pyvrp": version("pyvrp"),
        "procesos": args.procesos, "semillas": seeds,
        "instancias": [instance.name for instance in instances],
        "redondeo": "round", "formula_segundos": "(nodos - 1) * 240 / 100 * 2183 / 2014",
        "sha256_config_hgs": sha256(CONFIG.read_bytes()).hexdigest(),
    }
    (args.output / "corrida.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    with (args.output / "soluciones.jsonl").open("w", encoding="utf-8") as trace, (
        args.output / "resumen.csv"
    ).open("w", encoding="utf-8", newline="") as summary, ProcessPoolExecutor(args.procesos) as pool:
        tasks = [pool.submit(replica_case, instance, seed) for instance in instances for seed in seeds]
        writer = None
        for task in as_completed(tasks):
            row = task.result()
            trace.write(json.dumps(row) + "\n")
            trace.flush()
            columns = {key: value for key, value in row.items() if key not in {"rutas", "cargas"}}
            if writer is None:
                writer = csv.DictWriter(summary, fieldnames=list(columns))
                writer.writeheader()
            writer.writerow(columns)
            summary.flush()
            print(f"{row['instancia']} semilla {row['semilla']}: {row['costo']} ({row['segundos']:.1f} s)", flush=True)


if __name__ == "__main__":
    main()

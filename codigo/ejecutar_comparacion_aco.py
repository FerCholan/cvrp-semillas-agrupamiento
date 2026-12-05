"""Ejecuta en serie el protocolo ACO fijado el 17 de noviembre de 2026."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
METHODS = ["hgs", "centros-aleatorios-hgs", "kmeans-hgs", "dbscan-hgs", "acs",
           "centros-aleatorios-acs", "kmeans-acs", "dbscan-acs", "clarke-wright"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--condiciones", required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    env = dict(os.environ)
    for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        env[key] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    commands = []
    for seconds in (2, 8):
        commands.append([
            sys.executable, str(ROOT / "piloto.py"), "--perfil", "evaluacion",
            "--semillas", "11", "23", "37", "--seconds", str(seconds), "--traza",
            "--modo-inicializacion-hgs", "historico",
            "--rotar-metodos", "--calentar", "--metodos", *METHODS, "--condiciones", args.condiciones,
            "--output", str(output / f"{seconds}s"),
        ])
    (output / "comandos.json").write_text(json.dumps(commands, indent=2) + "\n", encoding="utf-8")
    for seconds, command in zip((2, 8), commands):
        with (output / f"ejecucion-{seconds}s.log").open("w", encoding="utf-8", buffering=1) as log:
            subprocess.run(command, cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT, check=True)
        print(f"Terminado: {seconds} segundos", flush=True)
    subprocess.run([
        sys.executable, str(ROOT / "analizar_comparacion.py"), "--corridas",
        str(output / "2s"), str(output / "8s"), "--output", str(output / "analisis"),
    ], cwd=ROOT, env=env, check=True)


if __name__ == "__main__":
    main()

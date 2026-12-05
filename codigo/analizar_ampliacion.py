"""Analiza únicamente una campaña ampliada completa y sus bloques verificados."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
from hashlib import sha256
import itertools
import json
import math
from pathlib import Path
import random
import statistics

from analizar_comparacion import analyse_batches, compare_pair, report, summarize, paired_comparisons, write_csv
from campana_ampliada import (
    block_data_directory, compatible_plan_hashes, digest, read_plan, required_validation_files,
    verify_frozen, verified_block,
)


def percentile(values, q):
    values = sorted(values)
    index = (len(values) - 1) * q
    lower = int(index)
    upper = min(lower + 1, len(values) - 1)
    return values[lower] + (index - lower) * (values[upper] - values[lower])


def bootstrap(values, key, repetitions=10000):
    if not values:
        return None
    rng = random.Random(int(sha256(key.encode()).hexdigest()[:16], 16))
    estimates = [statistics.mean(rng.choices(values, k=len(values))) for _ in range(repetitions)]
    return [percentile(estimates, 0.025), percentile(estimates, 0.975)]


def signflip(values):
    if not values:
        return None
    observed = abs(sum(values))
    extreme = sum(abs(sum(a * b for a, b in zip(signs, values))) >= observed - 1e-12
                  for signs in itertools.product((-1, 1), repeat=len(values)))
    return extreme / (2 ** len(values))


def holm(values):
    order = sorted(range(len(values)), key=lambda index: values[index])
    adjusted = [None] * len(values)
    running = 0
    for position, index in enumerate(order):
        running = max(running, min(1, (len(values) - position) * values[index]))
        adjusted[index] = running
    return adjusted


def contrasts(rows, plan):
    lookup = {(r["presupuesto"], r["instancia"], r["metodo"], r["semilla"]): r for r in rows}
    output, instances = [], []
    pairs = list(plan["primary_pairs"])
    if any(r["metodo"] == "acs" for r in rows):
        pairs.append(["acs", "hgs"])
    for seconds in plan["seconds"]:
        for method, baseline in pairs:
            scores, differences = [], []
            counts = Counter()
            all_valid_instances = 0
            complete_pair_count = 0
            for name in plan["instances"]:
                values, gaps = [], []
                for seed in plan["seeds"]:
                    a, b = lookup[seconds, name, method, seed], lookup[seconds, name, baseline, seed]
                    result = compare_pair(a, b)
                    counts[result] += 1
                    values.append({"victoria": 1, "derrota": -1, "empate": 0, "ambos_sin_factible": 0}[result])
                    if a["factible_al_limite"] and b["factible_al_limite"]:
                        gaps.append(a["brecha_al_limite_pct"] - b["brecha_al_limite_pct"])
                scores.append(statistics.mean(values))
                complete_pair_count += len(gaps)
                if len(gaps) == len(plan["seeds"]):
                    all_valid_instances += 1
                if gaps:
                    differences.append(statistics.mean(gaps))
                instances.append({"segundos": seconds, "metodo": method, "referente": baseline,
                                  "instancia": name, "n_semillas": len(values), "score_medio": scores[-1],
                                  "n_pares_ambos_factibles": len(gaps),
                                  "diferencia_brecha_media_condicional_pp": statistics.mean(gaps) if gaps else None})
            key = f"CVRP-20261118|{seconds}|{method}|{baseline}"
            primary = (plan.get("fase") != "desarrollo" and seconds == plan["primary_budget_seconds"]
                       and [method, baseline] in plan["primary_pairs"])
            interval = bootstrap(scores, key) if primary else (None, None)
            output.append({"segundos": seconds, "metodo": method, "referente": baseline, "primario": primary,
                           "n_instancias": len(scores), "n_pares": len(scores) * len(plan["seeds"]),
                           "victorias": counts["victoria"], "empates": counts["empate"], "derrotas": counts["derrota"],
                           "ambos_sin_factible": counts["ambos_sin_factible"],
                           "score_medio_por_instancia": statistics.mean(scores),
                           "score_ic95_inferior": interval[0], "score_ic95_superior": interval[1],
                           "p_bilateral_signflip": signflip(scores) if primary else None,
                           "p_holm_4": None, "pares_ambos_factibles": complete_pair_count,
                           "instancias_todas_semillas_factibles_en_ambos": all_valid_instances,
                           "diferencia_brecha_media_condicional_pp": statistics.mean(differences) if differences else None})
    primary = [record for record in output if record["primario"]]
    for row, adjusted in zip(primary, holm([row["p_bilateral_signflip"] for row in primary])):
        row["p_holm_4"] = adjusted
    return output, instances


def main_report(rows, aggregate, contrasts, plan):
    fmt = lambda x: f"{x:.4f}" if x is not None else "—"
    development = plan.get("fase") == "desarrollo"
    budgets = ", ".join(f"{seconds:g}" for seconds in plan["seconds"])
    principal = plan["primary_budget_seconds"]
    title = "Prueba de desarrollo CVRP" if development else "Evaluación CVRP"
    scope = ("Las instancias ya se habían observado. Los resultados de este lote son descriptivos."
             if development else "El lote usa la reserva documentada en la selección congelada.")
    lines = [f"# {title}", "",
             f"Se completaron **{len(rows)} corridas** sobre **{len(plan['instances'])} instancias** con "
             f"**{len(plan['seeds'])} semillas** y presupuestos de {budgets} segundos.", "",
             f"{scope} Se verificaron los bloques y las rutas. La política de inicialización fue "
             f"`{plan.get('modo_inicializacion_hgs', 'historico')}`.", "",
             f"## Comparaciones {'de desarrollo' if development else 'principales'} a {principal:g} segundos", "",
             "La puntuación es +1 por victoria, −1 por derrota y 0 por empate o ausencia de ambas soluciones, esta última contada aparte. "
             "Primero se promedian las semillas y luego las instancias. Una puntuación positiva favorece a la candidata.", "",
             "| Candidata | Referente | Score medio | IC 95 % por instancia | p Holm | V/E/D | Ambas ausentes |",
             "| --- | --- | ---: | --- | ---: | --- | ---: |"]
    for row in contrasts:
        if row["primario"] or (development and row["segundos"] == principal):
            interval = (f"[{fmt(row['score_ic95_inferior'])}, {fmt(row['score_ic95_superior'])}]"
                        if row["primario"] else "—")
            lines.append(f"| {row['metodo']} | {row['referente']} | {fmt(row['score_medio_por_instancia'])} | "
                         f"{interval} | {fmt(row['p_holm_4'])} | "
                         f"{row['victorias']}/{row['empates']}/{row['derrotas']} | {row['ambos_sin_factible']} |")
    lines += ["", "## Calidad y factibilidad por presupuesto", "",
              "| Segundos | Método | Factibles a tiempo | Brecha media condicional (%) | Primera factible mediana (s) | Preparación mediana (s) | Semillas inyectadas | Respaldos iniciados |",
              "| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for row in aggregate:
        lines.append(f"| {row['presupuesto']:g} | {row['metodo']} | {row['factibles_al_limite']}/{row['n_corridas']} | "
                     f"{fmt(row['brecha_media_solo_factibles_pct'])} | {fmt(row['primera_factible_mediana_s'])} | "
                     f"{fmt(row['mediana_preparacion_espacial_s'])} | "
                     f"{row['n_semillas_inyectadas'] if row['n_semillas_inyectadas'] is not None else '—'} | "
                     f"{row['n_respaldo_hgs'] if row['n_respaldo_hgs'] is not None else '—'} |")
    lines += ["", "Las medias de esta tabla son condicionales al éxito. Si difiere la factibilidad, no comparan la misma muestra. "
              "La tabla por instancia y los contrastes condicionales identifican los denominadores.", "",
              "## Interpretación y límites", "",
              ("Los casos se eligieron para diagnosticar la inicialización. La evaluación independiente usa otras instancias."
               if development else "La inferencia usa las instancias como unidades. Los intervalos son marginales. "
               "Holm ajusta los contrastes principales. Las pruebas de cambio de signo suponen simetría bajo la hipótesis nula."), "",
              "El constructor capacitado y el tiempo de inicialización forman parte del método. Los puntos de ruido de DBSCAN se sirven. "
              "HGS usa PyVRP 0.5.0 y la referencia CVRPLIB se emplea para evaluar el costo. El análisis corresponde al benchmark y sus restricciones.", "",
              "Una mejora sobre HGS debe examinarse también frente al control de centros aleatorios y con la cobertura de factibilidad. "
              "El registro no exige obtener un ganador. Cualquier ajuste posterior requiere otra evaluación independiente.", "",
              "## Archivos", "",
              "`contrastes_por_instancia.csv` conserva las unidades estadísticas; `contrastes.csv` contiene las estimaciones; "
              "`corridas_al_limite.csv`, `por_instancia.csv` y `resumen_metodos.csv` detallan las mediciones. "
              "`procedencia_analisis.json` contiene hashes y bloques. Las rutas permanecen en los archivos originales de cada bloque.", ""]
    return "\n".join(lines)


def plot(output, aggregate, contrasts, plan):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    seconds = plan["primary_budget_seconds"]
    primary = [row for row in contrasts if row["primario"] or
               (plan.get("fase") == "desarrollo" and row["segundos"] == seconds)]
    figure, axes = plt.subplots(1, 2, figsize=(12, 5), layout="constrained")
    for i, row in enumerate(primary):
        score = row["score_medio_por_instancia"]
        errors = ([[max(0, score - row["score_ic95_inferior"])],
                   [max(0, row["score_ic95_superior"] - score)]] if row["primario"] else None)
        axes[0].errorbar(score, i, xerr=errors, fmt="o", capsize=4)
    axes[0].set_yticks(range(len(primary)), [r["metodo"] + " vs " + r["referente"] for r in primary])
    axes[0].axvline(0, color="gray", linewidth=1)
    suffix = " (piloto descriptivo)" if plan.get("fase") == "desarrollo" else " (IC marginal del 95 %)"
    axes[0].set(xlim=(-1.05, 1.05), xlabel="Media por instancia de victorias menos derrotas",
                title=f"Comparaciones a {seconds:g} s{suffix}")
    selected = [r for r in aggregate if r["presupuesto"] == seconds]
    axes[1].barh([r["metodo"] for r in selected], [r["proporcion_factibles"] * 100 for r in selected])
    axes[1].set(xlim=(0, 100), xlabel=f"Corridas factibles dentro de {seconds:g} s (%)", title="Factibilidad observada")
    figure.savefig(output / "contrastes_y_factibilidad.png", dpi=180)
    figure.savefig(output / "contrastes_y_factibilidad.pdf")
    plt.close(figure)


def analyse(root, output):
    root = root.resolve()
    plan, plan_hash = read_plan(root)
    verify_frozen(root, plan)
    accepted_hashes = compatible_plan_hashes(root, plan)
    directories, receipts, expected_inputs = [], {}, {}
    for block in plan["blocks"]:
        receipt = verified_block(root, block, plan_hash, accepted_hashes, plan=plan)
        if receipt is None:
            raise ValueError(f"Campaña incompleta: falta {block['id']}")
        receipts[block["id"]] = digest(root / "bloques" / block["id"] / "READY.json")
        data_directory = block_data_directory(root, block, receipt)
        if plan.get("schema_version") == 2:
            block_directory = root / "bloques" / block["id"]
            for path in required_validation_files(data_directory, plan):
                expected_inputs[str(path)] = receipt["files_sha256"][path.relative_to(block_directory).as_posix()]
        directories.extend(data_directory / f"{seconds}s" for seconds in plan["seconds"])
    rows, inputs = analyse_batches(directories, root / "codigo/datos")
    if plan.get("schema_version") == 2:
        for name in plan["instances"]:
            for extension in (".vrp", ".sol"):
                relative = f"datos/{name}{extension}"
                path = (root / "codigo" / relative).resolve()
                expected_inputs[str(path)] = plan["frozen_files_sha256"][relative]
        if inputs != expected_inputs:
            raise ValueError("Los archivos analizados no coinciden con los hashes confirmados")
    expected = plan["expected_stochastic"] + plan["expected_deterministic"]
    if len(rows) != expected:
        raise ValueError(f"Se esperaban {expected} corridas y se encontraron {len(rows)}")
    aggregate = summarize(rows)
    pairs, pair_aggregate = paired_comparisons(rows)
    statistical, instance_effects = contrasts(rows, plan)
    output.mkdir(parents=True, exist_ok=False)
    for filename, content in (("corridas_al_limite.csv", rows), ("por_instancia.csv", summarize(rows, True)),
                              ("resumen_metodos.csv", aggregate), ("pares.csv", pairs),
                              ("comparacion_pareada.csv", pair_aggregate), ("contrastes.csv", statistical),
                              ("contrastes_por_instancia.csv", instance_effects)):
        write_csv(output / filename, content)
    (output / "INFORME.md").write_text(main_report(rows, aggregate, statistical, plan), encoding="utf-8")
    (output / "DETALLE_VALIDACION.md").write_text(report(rows, aggregate, pair_aggregate), encoding="utf-8")
    plot(output, aggregate, statistical, plan)
    provenance = {"fecha_utc": datetime.now(timezone.utc).isoformat(), "plan_sha256": plan_hash,
                  "analizador_sha256": digest(Path(__file__)), "n_corridas": len(rows),
                  "factibles_al_limite": sum(r["factible_al_limite"] for r in rows),
                  "bootstrap_repetitions": 10000 if plan.get("fase") != "desarrollo" else None,
                  "signflip": "exact bilateral instance-level" if plan.get("fase") != "desarrollo" else None,
                  "blocks_sha256": receipts, "inputs_sha256": inputs,
                  "outputs_sha256": {path.name: digest(path) for path in sorted(output.iterdir()) if path.is_file()}}
    (output / "procedencia_analisis.json").write_text(json.dumps(provenance, indent=2) + "\n", encoding="utf-8")
    print("ANÁLISIS COMPLETO:", output, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    arguments = parser.parse_args()
    analyse(arguments.root.resolve(), arguments.output.resolve())

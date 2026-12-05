"""Valida rutas y reconstruye la comparación CVRP desde los archivos de cada corrida.

No importa el ejecutor ni sus validadores. Usa exclusivamente la biblioteca estándar.
Los tiempos son observaciones del ejecutor: no se atribuye a una ruta tardía un costo
obtenido dentro del plazo, y las soluciones ausentes no se convierten en brechas cero.
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import statistics

ROOT = Path(__file__).resolve().parent
DETERMINISTIC = {"clarke-wright"}
HGS_WITH_CENTRES = {"centros-aleatorios-hgs", "kmeans-hgs", "dbscan-hgs"}


def number(value, label, *, minimum=0):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label}: número inválido: {value!r}")
    if not math.isfinite(value) or value < minimum:
        raise ValueError(f"{label}: número no finito o fuera de rango: {value!r}")
    return value


@dataclass
class Problem:
    name: str
    coords: list[tuple[float, float]]
    demand: list[int]
    capacity: int
    fleet: int
    reference: int

    def validate(self, routes):
        if not isinstance(routes, list) or any(not isinstance(r, list) for r in routes):
            raise ValueError(f"{self.name}: las rutas deben ser listas")
        clients = [c for r in routes for c in r]
        if any(type(c) is not int or not 1 <= c < len(self.coords) for c in clients):
            raise ValueError(f"{self.name}: índice de cliente fuera de rango")
        errors = []
        if Counter(clients) != Counter(range(1, len(self.coords))) or any(not r for r in routes):
            errors.append("cobertura")
        loads = [sum(self.demand[c] for c in r) for r in routes]
        if any(load > self.capacity for load in loads):
            errors.append("capacidad")
        if len(routes) > self.fleet:
            errors.append("flota")
        cost = sum(
            math.floor(math.dist(self.coords[a], self.coords[b]) + 0.5)
            for route in routes
            for a, b in zip([0, *route], [*route, 0])
        )
        return cost, loads, errors


def read_problem(data_dir, name, *, canonical=False):
    """Lector independiente del subconjunto CVRPLIB EUC_2D usado por el piloto."""
    if not re.fullmatch(r"[A-Za-z0-9_-]+-k[1-9][0-9]*", name):
        raise ValueError(f"Nombre de instancia inválido: {name!r}")
    instance = (data_dir / f"{name}.vrp").read_bytes()
    reference = (data_dir / f"{name}.sol").read_bytes()
    return parse_problem(name, instance, reference, canonical=canonical)


def parse_problem(name, instance_bytes, reference_bytes, *, canonical=False):
    header, coordinates, demands, depots = {}, {}, {}, []
    section = None
    source = instance_bytes.decode("utf-8-sig")
    for raw in source.splitlines():
        line = raw.strip()
        if not line or line == "EOF":
            continue
        if line.endswith("_SECTION"):
            if line not in {"NODE_COORD_SECTION", "DEMAND_SECTION", "DEPOT_SECTION"}:
                raise ValueError(f"{name}: sección no admitida {line}")
            section = line
        elif section is None:
            key, value = line.split(":", 1)
            header[key.strip()] = value.strip()
        elif section == "NODE_COORD_SECTION":
            i, x, y = line.split()
            index = int(i) - 1
            if index in coordinates:
                raise ValueError(f"{name}: coordenada duplicada")
            coordinates[index] = (float(x), float(y))
        elif section == "DEMAND_SECTION":
            i, q = map(int, line.split())
            if i - 1 in demands:
                raise ValueError(f"{name}: demanda duplicada")
            demands[i - 1] = q
        elif section == "DEPOT_SECTION":
            depots.extend(map(int, line.split()))
    n = int(header["DIMENSION"])
    if header.get("TYPE") != "CVRP" or header.get("EDGE_WEIGHT_TYPE") != "EUC_2D":
        raise ValueError(f"{name}: se requiere CVRP EUC_2D")
    if set(coordinates) != set(range(n)) or set(demands) != set(range(n)) or depots != [1, -1]:
        raise ValueError(f"{name}: dimensión, índices o depósito inconsistentes")
    if demands[0] != 0 or any(d < 0 for d in demands.values()):
        raise ValueError(f"{name}: demandas inválidas")
    if any(not math.isfinite(x) for xy in coordinates.values() for x in xy):
        raise ValueError(f"{name}: coordenadas no finitas")
    if canonical and (list(coordinates) != list(range(n)) or list(demands) != list(range(n))
                      or any(not x.is_integer() for xy in coordinates.values() for x in xy)):
        raise ValueError(f"{name}: se requieren IDs ordenados y coordenadas enteras")
    ref_source = reference_bytes.decode("utf-8-sig")
    routes = [list(map(int, route.split())) for route in re.findall(r"(?m)^Route #\d+:\s*(.*)$", ref_source)]
    found_cost = re.search(r"(?im)^Cost\s*:?\s*(\d+)\s*$", ref_source)
    if found_cost is None:
        raise ValueError(f"{name}: falta el costo de referencia")
    reference = int(found_cost.group(1))
    problem = Problem(name, [coordinates[i] for i in range(n)], [demands[i] for i in range(n)],
                      int(header["CAPACITY"]), int(name.rsplit("-k", 1)[1]), reference)
    cost, _, errors = problem.validate(routes)
    if errors or cost != reference or reference <= 0 or problem.capacity <= 0:
        raise ValueError(f"{name}: referencia incompatible: {errors}, costo {cost}")
    if canonical and not 1 <= problem.fleet < n:
        raise ValueError(f"{name}: máximo de flota incompatible con el número de clientes")
    return problem


def validate_initialization(row, metadata, detail, elapsed):
    mode = metadata["modo_inicializacion_hgs"]
    required = {"modo_inicializacion_hgs", "segundos_preparacion", "limite_preparacion_s", "reparacion",
                "semilla_espacial", "semilla_inyectada", "respaldo_hgs", "inicio_hgs_s"}
    missing = required.difference(detail)
    if missing:
        raise ValueError(f"Faltan campos de inicialización: {sorted(missing)}")
    if mode not in ("historico", "respaldo", "acotado") or detail["modo_inicializacion_hgs"] != mode:
        raise ValueError("Modalidad de inicialización incoherente")
    preparation = number(detail["segundos_preparacion"], "segundos_preparacion")
    repair = detail["reparacion"]
    if preparation > elapsed or not isinstance(repair, str) or not repair:
        raise ValueError("Tiempo de preparación o estado de reparación inválido")
    if repair.startswith("highs_") or repair == "asignacion_no_binaria" or "segundos_reparacion" in detail:
        duration = number(detail.get("segundos_reparacion"), "segundos_reparacion")
        if duration > preparation:
            raise ValueError("La reparación excede la duración de la preparación")
    budget = metadata.get("presupuesto_s")
    limit = detail["limite_preparacion_s"]
    if budget is None:
        if limit is not None:
            raise ValueError("Una corrida por iteraciones lleva un plazo de preparación en segundos")
    else:
        limit = number(limit, "limite_preparacion_s")
        expected = budget
        if mode == "acotado":
            fraction = number(metadata.get("fraccion_preparacion_hgs"), "fraccion_preparacion_hgs")
            if not 0 < fraction < 1:
                raise ValueError("Fracción de preparación fuera de rango")
            expected = min(5.0, fraction * budget)
        # The executor subtracts two absolute clock readings to record the limit.
        if not math.isclose(limit, expected, rel_tol=0, abs_tol=1e-6):
            raise ValueError("El plazo de preparación difiere del fijado para el método")
    proposal = detail["semilla_espacial"]
    available = proposal == "disponible"
    late = proposal == "fuera_del_plazo_de_preparacion"
    if proposal not in ("disponible", "ausente", "fuera_del_plazo_de_preparacion"):
        raise ValueError("Estado de la propuesta espacial desconocido")
    if late and (mode != "acotado" or limit is None or preparation <= limit):
        raise ValueError("Propuesta marcada como tardía sin haber vencido el plazo de preparación")
    if available and mode == "acotado" and limit is not None and preparation > limit:
        raise ValueError("Propuesta aceptada después del plazo de preparación")
    injected, fallback = detail["semilla_inyectada"], detail["respaldo_hgs"]
    if type(injected) is not bool or type(fallback) is not bool or (injected and not available):
        raise ValueError("Indicadores de inyección o respaldo incompatibles con la propuesta")
    iterations = row.get("iteraciones")
    if type(iterations) is not int or iterations < 0:
        raise ValueError("Número de iteraciones de HGS inválido")
    started = detail["inicio_hgs_s"]
    if started is None:
        if fallback or iterations or row["estado"] not in ("presupuesto_en_inicializacion", "sin_inicializacion"):
            raise ValueError("Actividad de búsqueda registrada sin inicio de HGS")
        if row["estado"] == "sin_inicializacion" and (mode != "historico" or available):
            raise ValueError("Salida sin inicialización incompatible con la política de respaldo")
        if row["estado"] == "presupuesto_en_inicializacion" and (budget is None or elapsed + 1e-6 < budget):
            raise ValueError("Presupuesto declarado agotado antes de su vencimiento")
    else:
        started = number(started, "inicio_hgs_s")
        if started < preparation or started > elapsed or (budget is not None and started > budget + 1e-6):
            raise ValueError("Inicio de HGS fuera del intervalo de búsqueda")
        if row["estado"] != "terminada" or fallback != (not available) or injected != available or (fallback and mode == "historico"):
            raise ValueError("Inicio de HGS incoherente con la inyección o el respaldo")


def analyse_row(row, metadata, problem, batch):
    """Valida la salida final y selecciona la evidencia observada antes del plazo."""
    budget = metadata.get("presupuesto_s")
    if budget is not None:
        number(budget, "presupuesto_s", minimum=1e-12)
    elapsed = number(row["segundos"], "segundos")
    if row["referencia"] != problem.reference or row["capacidad"] != problem.capacity or row["limite_vehiculos"] != problem.fleet:
        raise ValueError(f"{problem.name}: referencia o restricciones distintas de los datos")
    routes = row.get("rutas")
    final_feasible = False
    if routes is not None:
        final_cost, loads, errors = problem.validate(routes)
        final_feasible = not errors
        if final_cost != row["costo"] or row["cargas"] != loads or row["vehiculos"] != len(routes):
            raise ValueError(f"{problem.name}: costo, cargas o número de rutas incorrectos")
        if sorted(errors) != sorted(row.get("faltas", [])):
            raise ValueError(f"{problem.name}: restricciones incumplidas mal registradas")
    elif row.get("costo") is not None:
        raise ValueError(f"{problem.name}: costo final sin rutas")
    if row["factible"] is not final_feasible:
        raise ValueError(f"{problem.name}: indicador de factibilidad incorrecto")

    strict_trace = metadata.get("trazas_verificables", False)
    details = row.get("detalle", {})
    if not isinstance(details, dict):
        raise ValueError(f"{problem.name}: detalle de la corrida inválido")
    if "modo_inicializacion_hgs" in metadata and row["metodo"] in HGS_WITH_CENTRES:
        validate_initialization(row, metadata, details, elapsed)
    history = details.get("mejor_factible", [])
    if strict_trace and (not isinstance(history, list) or bool(history) != final_feasible):
        raise ValueError(f"{problem.name}: discordancia entre traza verificable e incumbente final")
    if strict_trace and "modo_inicializacion_hgs" in metadata and row["metodo"] in HGS_WITH_CENTRES:
        if history and number(history[0]["segundos"], "primer hito") < details["segundos_preparacion"]:
            raise ValueError(f"{problem.name}: ruta observada antes de terminar la preparación")
        if details["semilla_espacial"] == "disponible" and (
            not history or history[0]["segundos"] != details["segundos_preparacion"]
            or history[0]["costo"] != details.get("costo_inicial")
        ):
            raise ValueError(f"{problem.name}: falta la evidencia de la propuesta inicial disponible")
    previous_time, previous_cost = -1.0, math.inf
    chosen, evidence = None, "ausente"
    for point in history:
        t = number(point["segundos"], "tiempo de mejora")
        cost = number(point["costo"], "costo de mejora")
        if t < previous_time or cost > previous_cost:
            raise ValueError(f"{problem.name}: traza no monótona")
        # Los archivos anteriores redondeaban el tiempo final a microsegundos.
        if t > elapsed + (0 if strict_trace else 1e-5):
            raise ValueError(f"{problem.name}: mejora posterior al final registrado")
        if point.get("rutas") is not None:
            checked_cost, _, errors = problem.validate(point["rutas"])
            if errors or checked_cost != cost:
                raise ValueError(f"{problem.name}: evento factible inválido")
            point_evidence = "rutas_del_evento_verificadas"
        else:
            if strict_trace or not final_feasible:
                raise ValueError(f"{problem.name}: evento sin rutas verificables")
            point_evidence = "traza_sin_rutas_intermedias"
        if budget is None or t <= budget:
            chosen, evidence = point, point_evidence
        previous_time, previous_cost = t, cost
    if history and final_feasible and history[-1]["costo"] != row["costo"]:
        raise ValueError(f"{problem.name}: costo final distinto del último evento")
    if not history and final_feasible and (budget is None or elapsed <= budget):
        chosen = {"segundos": elapsed, "costo": row["costo"]}
        evidence = "rutas_finales_verificadas"
    on_time = chosen is not None
    return {
        "lote": batch,
        "presupuesto_tipo": "segundos" if budget is not None else "iteraciones",
        "presupuesto": budget if budget is not None else metadata["presupuesto_iteraciones"],
        "instancia": problem.name, "metodo": row["metodo"], "semilla": row["semilla"],
        "estado": row["estado"], "factible_final": final_feasible,
        "faltas_finales": ",".join(row.get("faltas", [])),
        "factible_al_limite": on_time,
        "costo_al_limite": chosen["costo"] if on_time else None,
        "brecha_al_limite_pct": 100 * (chosen["costo"] / problem.reference - 1) if on_time else None,
        "referencia": problem.reference, "costo_final": row.get("costo"),
        "segundos_finales": elapsed,
        "exceso_presupuesto_s": max(0, elapsed - budget) if budget is not None else None,
        "tiempo_ultima_mejora_al_limite_s": chosen["segundos"] if on_time else None,
        "primera_factible_s": history[0]["segundos"] if history else elapsed if final_feasible else None,
        "segundos_preparacion_espacial": details.get("segundos_preparacion"),
        "segundos_reparacion": details.get("segundos_reparacion"),
        "limite_preparacion_s": details.get("limite_preparacion_s"),
        "semilla_espacial": details.get("semilla_espacial"),
        "semilla_inyectada": details.get("semilla_inyectada"),
        "respaldo_hgs": details.get("respaldo_hgs"),
        "inicio_hgs_s": details.get("inicio_hgs_s"),
        "reparacion": details.get("reparacion"),
        "iteraciones": row.get("iteraciones"),
        "evidencia_al_limite": evidence,
        "vehiculos_finales": row.get("vehiculos"),
        "limite_vehiculos": problem.fleet,
    }


def stats(values):
    return {"media": statistics.mean(values) if values else None,
            "desviacion_muestral": statistics.stdev(values) if len(values) > 1 else None,
            "mediana": statistics.median(values) if values else None,
            "minimo": min(values) if values else None,
            "maximo": max(values) if values else None}


def summarize(rows, by_instance=False):
    groups = defaultdict(list)
    keys = ["presupuesto_tipo", "presupuesto", "metodo"]
    if by_instance:
        keys.append("instancia")
    for row in rows:
        groups[tuple(row[k] for k in keys)].append(row)
    result = []
    for key, group in sorted(groups.items()):
        valid = [r for r in group if r["factible_al_limite"]]
        gaps = stats([r["brecha_al_limite_pct"] for r in valid])
        costs = stats([r["costo_al_limite"] for r in valid])
        first = stats([r["primera_factible_s"] for r in valid if r["primera_factible_s"] is not None])
        preparations = [r["segundos_preparacion_espacial"] for r in group
                        if r.get("segundos_preparacion_espacial") is not None]
        injections = [r["semilla_inyectada"] for r in group if type(r.get("semilla_inyectada")) is bool]
        fallbacks = [r["respaldo_hgs"] for r in group if type(r.get("respaldo_hgs")) is bool]
        record = dict(zip(keys, key))
        record.update(n_corridas=len(group), n_instancias=len({r["instancia"] for r in group}),
                      factibles_al_limite=len(valid), sin_factible_al_limite=len(group) - len(valid),
                      factibles_finales=sum(r["factible_final"] for r in group),
                      proporcion_factibles=len(valid) / len(group),
                      brecha_media_solo_factibles_pct=gaps["media"],
                      brecha_desviacion_muestral_pct=gaps["desviacion_muestral"],
                      brecha_mediana_pct=gaps["mediana"],
                      costo_medio_solo_factibles=costs["media"] if by_instance else None,
                      mejor_costo_factible=costs["minimo"] if by_instance else None,
                      primera_factible_mediana_s=first["mediana"],
                      mediana_preparacion_espacial_s=statistics.median(preparations) if preparations else None,
                      n_preparaciones_espaciales=len(preparations),
                      n_semillas_inyectadas=sum(injections) if len(injections) == len(group) else None,
                      n_respaldo_hgs=sum(fallbacks) if len(fallbacks) == len(group) else None,
                      maximo_exceso_presupuesto_s=max((r["exceso_presupuesto_s"] or 0) for r in group))
        result.append(record)
    return result


def compare_pair(method, baseline):
    a, b = method["factible_al_limite"], baseline["factible_al_limite"]
    if not a and not b:
        return "ambos_sin_factible"
    if a and not b:
        return "victoria"
    if b and not a:
        return "derrota"
    if method["costo_al_limite"] == baseline["costo_al_limite"]:
        return "empate"
    return "victoria" if method["costo_al_limite"] < baseline["costo_al_limite"] else "derrota"


def paired_comparisons(rows):
    by_condition = defaultdict(dict)
    for row in rows:
        key = (row["presupuesto_tipo"], row["presupuesto"], row["instancia"])
        by_condition[key][(row["metodo"], row["semilla"])] = row
    pairs = []
    for condition, group in sorted(by_condition.items()):
        methods = sorted({method for method, seed in group})
        for base in ("hgs", "acs"):
            for (method, seed), baseline in sorted(group.items(), key=lambda x: str(x[0])):
                if method != base:
                    continue
                for candidate in methods:
                    if candidate == base:
                        continue
                    lookup_seed = None if candidate in DETERMINISTIC else seed
                    tested = group.get((candidate, lookup_seed))
                    if tested is None:
                        continue
                    both_valid = tested["factible_al_limite"] and baseline["factible_al_limite"]
                    pairs.append({
                        "presupuesto_tipo": condition[0], "presupuesto": condition[1],
                        "instancia": condition[2], "semilla": seed, "metodo": candidate,
                        "referente": base, "resultado": compare_pair(tested, baseline),
                        "costo_metodo": tested["costo_al_limite"],
                        "costo_referente": baseline["costo_al_limite"],
                        "diferencia_brecha_puntos_pct": tested["brecha_al_limite_pct"] - baseline["brecha_al_limite_pct"] if both_valid else None,
                    })
    grouped = defaultdict(list)
    for pair in pairs:
        grouped[(pair["presupuesto_tipo"], pair["presupuesto"], pair["metodo"], pair["referente"])].append(pair)
    aggregate = []
    for key, group in sorted(grouped.items()):
        counts = Counter(p["resultado"] for p in group)
        differences = [p["diferencia_brecha_puntos_pct"] for p in group if p["diferencia_brecha_puntos_pct"] is not None]
        aggregate.append(dict(zip(["presupuesto_tipo", "presupuesto", "metodo", "referente"], key)) | {
            "n_pares": len(group), "n_instancias": len({p["instancia"] for p in group}),
            "victorias": counts["victoria"], "empates": counts["empate"],
            "derrotas": counts["derrota"], "ambos_sin_factible": counts["ambos_sin_factible"],
            "pares_ambos_factibles": len(differences),
            "diferencia_brecha_media_solo_pares_factibles_pp": statistics.mean(differences) if differences else None,
        })
    return pairs, aggregate


def write_csv(path, rows):
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def fmt(value, digits=3):
    return "—" if value is None else f"{value:.{digits}f}"


def report(rows, aggregate, pairs):
    lines = ["# Comparación reproducible de CVRP", "",
             f"Se verificaron **{len(rows)} salidas finales** contra los archivos de las instancias. "
             "El costo suma distancias euclidianas redondeadas por arco; se exige cobertura exacta, capacidad y flota máxima.", "",
             "La evaluación temporal usa la última mejora factible observada dentro del presupuesto. "
             "Una solución que llega después se conserva como salida final, pero no cuenta como éxito a tiempo.", "",
             "| Presupuesto | Método | Factibles a tiempo | Brecha media de factibles (%) | DE muestral (%) | Primera factible, mediana (s) |",
             "| --- | --- | ---: | ---: | ---: | ---: |"]
    for r in aggregate:
        lines.append(f"| {r['presupuesto']:g} {r['presupuesto_tipo']} | {r['metodo']} | {r['factibles_al_limite']}/{r['n_corridas']} | "
                     f"{fmt(r['brecha_media_solo_factibles_pct'])} | {fmt(r['brecha_desviacion_muestral_pct'])} | "
                     f"{fmt(r['primera_factible_mediana_s'])} |")
    lines += ["", "Las medias y desviaciones excluyen las corridas sin solución factible dentro del plazo. "
              "Por ello, una media menor con menos éxitos no demuestra superioridad. La desviación agregada mezcla "
              "variación entre problemas y entre semillas; el archivo por instancia permite separarlas.", "",
              "| Presupuesto | Método | Referente | Victorias | Empates | Derrotas | Ambos sin factible |",
              "| --- | --- | --- | ---: | ---: | ---: | ---: |"]
    for r in pairs:
        lines.append(f"| {r['presupuesto']:g} {r['presupuesto_tipo']} | {r['metodo']} | {r['referente']} | "
                     f"{r['victorias']} | {r['empates']} | {r['derrotas']} | {r['ambos_sin_factible']} |")
    pairing_note = ("Una solución a tiempo vence a una ausente. Si ambas llegan a tiempo, se comparan sus costos. "
                    "Dos ausencias se cuentan por separado.")
    if any(row["metodo"] == "clarke-wright" for row in rows):
        pairing_note += (" Clarke–Wright se ejecutó una vez por instancia y presupuesto. "
                         "Esa salida se empareja con cada semilla del referente.")
    lines += ["", pairing_note, "",
              "## Alcance de la validación", "",
              "Las rutas finales se comprueban independientemente del ejecutor. Cada evento que incluye rutas se verifica "
              "también por separado. En las trazas que solo contienen costo y tiempo, la factibilidad intermedia depende "
              "del registro del solver; el CSV identifica esta limitación como `traza_sin_rutas_intermedias`.", "",
              "Las semillas de una misma instancia no son problemas independientes. Estas tablas describen la muestra y no "
              "constituyen una prueba de ventaja general ni una réplica completa de los artículos. Los tiempos comparan "
              "las implementaciones y condiciones registradas en cada lote.", "",
              "## Archivos", "",
              "- `corridas_al_limite.csv`: evidencia, factibilidad y costos de cada ejecución.",
              "- `por_instancia.csv`: dispersión y éxitos por problema, método y presupuesto.",
              "- `resumen_metodos.csv`: resultados agregados sin imputar costos a las ausencias.",
              "- `pares.csv` y `comparacion_pareada.csv` identifican el método y el referente de cada cruce.",
              "- `procedencia_analisis.json`: archivos de entrada y sus SHA-256.", ""]
    return "\n".join(lines)


def analyse_batches(directories, data_dir):
    rows, inputs, cache, all_keys = [], {}, {}, set()
    for directory in directories:
        meta_path, solutions_path = directory / "corrida.json", directory / "soluciones.jsonl"
        metadata_bytes, solutions_bytes = meta_path.read_bytes(), solutions_path.read_bytes()
        metadata = json.loads(metadata_bytes)
        inputs[str(meta_path.resolve())] = sha256(metadata_bytes).hexdigest()
        inputs[str(solutions_path.resolve())] = sha256(solutions_bytes).hexdigest()
        seen = set()
        for lineno, line in enumerate(solutions_bytes.decode("utf-8-sig").splitlines(), 1):
            if not line.strip():
                continue
            row = json.loads(line)
            name = row["instancia"]
            if name not in metadata["instancias"] or not re.fullmatch(r"[A-Za-z0-9_-]+-k[1-9][0-9]*", name):
                raise ValueError(f"{solutions_path}:{lineno}: instancia fuera del lote: {name!r}")
            cache_key = (name, metadata.get("trazas_verificables", False))
            if cache_key not in cache:
                vrp, sol = (data_dir / f"{name}.vrp").resolve(), (data_dir / f"{name}.sol").resolve()
                vrp_bytes, sol_bytes = vrp.read_bytes(), sol.read_bytes()
                cache[cache_key] = parse_problem(name, vrp_bytes, sol_bytes, canonical=cache_key[1])
                for path, content in ((vrp, vrp_bytes), (sol, sol_bytes)):
                    current_hash = sha256(content).hexdigest()
                    if inputs.setdefault(str(path), current_hash) != current_hash:
                        raise ValueError(f"{path}: el dato cambió mientras se analizaban los lotes")
            try:
                result = analyse_row(row, metadata, cache[cache_key], directory.name)
            except (ValueError, KeyError) as exc:
                raise ValueError(f"{solutions_path}:{lineno}: {exc}") from exc
            local_key = (name, row["metodo"], row["semilla"])
            global_key = (result["presupuesto_tipo"], result["presupuesto"], *local_key)
            if local_key in seen or global_key in all_keys:
                raise ValueError(f"Corrida duplicada: {global_key}")
            seen.add(local_key)
            all_keys.add(global_key)
            rows.append(result)
        expected = {(name, method, seed)
                    for name in metadata["instancias"]
                    for method in metadata["metodos"]
                    for seed in ([None] if method in DETERMINISTIC else metadata["semillas"])}
        if seen != expected:
            raise ValueError(f"{directory}: lote incompleto o inesperado; faltan {expected - seen}, sobran {seen - expected}")
    if not rows:
        raise ValueError("No hay corridas para analizar")
    return rows, inputs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corridas", nargs="+", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--datos", type=Path, default=ROOT / "datos")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("La carpeta de salida ya existe; el análisis no sobrescribe evidencia")
    rows, inputs = analyse_batches(args.corridas, args.datos)
    aggregate = summarize(rows)
    pairs, pair_summary = paired_comparisons(rows)
    args.output.mkdir(parents=True, exist_ok=False)
    for filename, content in (
        ("corridas_al_limite.csv", rows), ("por_instancia.csv", summarize(rows, True)),
        ("resumen_metodos.csv", aggregate), ("pares.csv", pairs),
        ("comparacion_pareada.csv", pair_summary),
    ):
        write_csv(args.output / filename, content)
    provenance = {
        "fecha_utc": datetime.now(timezone.utc).isoformat(),
        "sha256_analizador": sha256(Path(__file__).read_bytes()).hexdigest(),
        "entradas_sha256": inputs, "n_corridas": len(rows),
        "n_finales_factibles": sum(r["factible_final"] for r in rows),
        "n_factibles_al_limite": sum(r["factible_al_limite"] for r in rows),
        "n_trazas_sin_rutas_intermedias": sum(r["evidencia_al_limite"] == "traza_sin_rutas_intermedias" for r in rows),
    }
    (args.output / "procedencia_analisis.json").write_text(json.dumps(provenance, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (args.output / "INFORME.md").write_text(report(rows, aggregate, pair_summary), encoding="utf-8")
    print(f"Verificadas {len(rows)} corridas; {provenance['n_factibles_al_limite']} factibles al límite. {args.output}")


if __name__ == "__main__":
    main()

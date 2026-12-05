"""Benchmark Olist (EARLI): lectura segura, conversión a .npz y carga como Instance.

Seguridad: los .pkl descargados solo se leen con un Unpickler restringido.
"""

import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
import pickle
import re

import numpy as np

PERMITIDOS = {
    ("numpy.core.multiarray", "_reconstruct"),
    ("numpy._core.multiarray", "_reconstruct"),
    ("numpy", "ndarray"),
    ("numpy", "dtype"),
}
CIUDADES = {"sp": "SP", "rio": "Rio"}
PARTICIONES = ("test", "validation")
CSV_COSTOS = Path("best_known_solutions") / "best_known_costs_2024.csv"
PKL_TOURS = Path("best_known_solutions") / "best_known_solutions_2024.pkl"
# Estratos del protocolo (sección 4.2): (ciudad, n, particion, cantidad de ids). SP-100 y SP-500 con 256 desde la
# decisión D-1 (revisión 3.5).
ESTRATOS_PRUEBA = (("sp", 100, 256), ("sp", 500, 256), ("sp", 200, 64), ("rio", 100, 64), ("rio", 500, 64))
ESTRATOS_VALIDACION = tuple((c, n, 64) for c in ("sp", "rio") for n in (100, 200, 500))


class _Unpickler(pickle.Unpickler):
    def find_class(self, module, name):
        if (module, name) not in PERMITIDOS:
            raise pickle.UnpicklingError(f"global no permitido: {module}.{name}")
        if module == "numpy._core.multiarray":
            module = "numpy.core.multiarray"  # numpy 1.x no expone _core
        return super().find_class(module, name)


def cargar_pickle_restringido(path):
    with open(path, "rb") as archivo:
        return _Unpickler(archivo).load()


def _sha256(path):
    resumen = sha256()
    with open(path, "rb") as archivo:
        for bloque in iter(lambda: archivo.read(1 << 20), b""):
            resumen.update(bloque)
    return resumen.hexdigest()


def _nombre_base(ciudad, n, particion):
    return f"olist-{ciudad}-{n}-{particion}"


def convertir_estrato(raiz_extraida, ciudad, n, particion, ids, destino):
    if ciudad not in CIUDADES:
        raise ValueError(f"ciudad no admitida: {ciudad}")
    if particion not in PARTICIONES:
        raise ValueError(f"partición no admitida: {particion}")
    raiz, destino = Path(raiz_extraida), Path(destino)
    cantidad = 256 if particion == "test" else 64
    origen = raiz / "test_problems" / f"vrp-{particion}-size-{n}-{ciudad}-n_problems-{cantidad}.pkl"
    datos = cargar_pickle_restringido(origen)
    ids = np.asarray(list(ids), dtype=np.int64)
    if len(ids) == 0 or len(set(ids.tolist())) != len(ids) or ids.min() < 0 or ids.max() >= len(datos["demands"]):
        raise ValueError("ids inválidos para el estrato")
    demandas = np.asarray(datos["demands"])[ids]
    capacidades = np.asarray(datos["capacities"])[ids]
    if not (np.equal(demandas, np.rint(demandas)).all() and np.equal(capacidades, np.rint(capacidades)).all()):
        raise ValueError("las demandas y capacidades deben ser enteras")
    contenido = {
        "ids": ids,
        "positions": np.asarray(datos["positions"], dtype=np.float64)[ids],
        "distance_matrix": np.asarray(datos["distance_matrix"])[ids],
        "demands": np.rint(demandas).astype(np.int64),
        "capacities": np.rint(capacidades).astype(np.int64),
    }
    hashes = {"sha256_pkl": _sha256(origen)}
    if particion == "test":
        ruta_csv = raiz / CSV_COSTOS
        dataset = CIUDADES[ciudad]
        filas = {}
        with open(ruta_csv, newline="", encoding="utf-8") as archivo:
            for fila in csv.DictReader(archivo):
                if fila["dataset"] == dataset and int(fila["n_nodes"]) == n:
                    filas[int(fila["problem_id"])] = fila
        faltan = [int(i) for i in ids if int(i) not in filas]
        if faltan:
            raise ValueError(f"sin costo mejor conocido para los ids {faltan[:5]}")
        tours = cargar_pickle_restringido(raiz / PKL_TOURS)[dataset][n]
        planos, desplazamientos = [], [0]
        for i in ids:
            tour = [int(x) for x in tours[int(i)]]
            planos.extend(tour)
            desplazamientos.append(len(planos))
        contenido.update(
            bk_costs=np.asarray([float(filas[int(i)]["cost"]) for i in ids], dtype=np.float64),
            bk_vehicles=np.asarray([int(filas[int(i)]["vehicles"]) for i in ids], dtype=np.int64),
            bk_tours_flat=np.asarray(planos, dtype=np.int64),
            bk_tours_offsets=np.asarray(desplazamientos, dtype=np.int64),
        )
        hashes["sha256_csv"] = _sha256(ruta_csv)
        hashes["sha256_pkl_tours"] = _sha256(raiz / PKL_TOURS)
    destino.mkdir(parents=True, exist_ok=True)
    base = _nombre_base(ciudad, n, particion)
    salida = destino / f"{base}.npz"
    np.savez(salida, **contenido)
    manifiesto = {
        "origen_pkl": origen.name, **hashes, "sha256_npz": _sha256(salida),
        "ids": ids.tolist(), "n_instancias": int(len(ids)),
        "n_nodos": int(contenido["positions"].shape[1]),
    }
    (destino / f"{base}.manifest.json").write_text(json.dumps(manifiesto, indent=2) + "\n", encoding="utf-8")
    return salida


def _tours_a_rutas(plano):
    rutas, actual = [], []
    for nodo in plano:
        if nodo == 0:
            if actual:
                rutas.append(actual)
            actual = []
        else:
            actual.append(int(nodo))
    if actual:
        rutas.append(actual)
    return rutas


def cargar_instancia_olist(npz_path, problem_id):
    # Import tardío: piloto importa pesado y no debe ser dependencia de la conversión.
    from piloto import Instance

    npz_path = Path(npz_path)
    coincidencia = re.fullmatch(r"olist-(sp|rio)-(\d+)-(test|validation)", npz_path.stem)
    if coincidencia is None:
        raise ValueError(f"nombre de archivo inesperado: {npz_path.name}")
    ciudad, n, particion = coincidencia.group(1), int(coincidencia.group(2)), coincidencia.group(3)
    with np.load(npz_path, allow_pickle=False) as datos:
        ids = datos["ids"]
        posicion = np.flatnonzero(ids == problem_id)
        if len(posicion) != 1:
            raise ValueError(f"problem_id {problem_id} ausente en {npz_path.name}")
        p = int(posicion[0])
        coords = datos["positions"][p]
        matriz = datos["distance_matrix"][p].astype(np.float64)
        demandas = datos["demands"][p]
        capacidad = int(datos["capacities"][p])
        if particion == "test":
            costo_bk = float(datos["bk_costs"][p])
            vehiculos_bk = int(datos["bk_vehicles"][p])
            tour = datos["bk_tours_flat"][datos["bk_tours_offsets"][p]:datos["bk_tours_offsets"][p + 1]]
        else:
            costo_bk, vehiculos_bk, tour = None, None, None
    nodos = len(coords)
    if (coords.shape != (nodos, 2) or matriz.shape != (nodos, nodos) or demandas.shape != (nodos,)
            or n != nodos):
        raise ValueError("formas incoherentes")
    if (np.diag(matriz) != 0).any() or (matriz < 0).any() or not np.isfinite(matriz).all():
        raise ValueError("matriz con diagonal no nula o valores negativos")
    if demandas[0] != 0 or (demandas < 0).any() or (demandas > capacidad).any() or capacidad <= 0:
        raise ValueError("demandas o capacidad inválidas")
    flota = max(1, -(-int(demandas.sum()) // capacidad))
    if vehiculos_bk is not None:
        # Corrección del 01/12/2026 (protocolo 4.2): la flota es la de la solución mejor conocida, la regla de EARLI
        # (sección 11.3), y nunca menos que k_min. Coincide con k_min en 703 de las 704 instancias de la muestra; en
        # olist-rio-500-test-005, k_min = 49 y la mejor conocida usa 50. La validación no trae mejor conocida: k_min.
        flota = max(flota, vehiculos_bk)
    escalada = np.rint(100.0 * matriz).astype(np.int64)
    np.fill_diagonal(escalada, 0)
    instancia = Instance(
        f"olist-{ciudad}-{n}-{particion}-{int(problem_id):03d}", coords, demandas, capacidad, flota,
        escalada, costo_bk, eval_distances=matriz, scale=100, testbed="olist",
    )
    if tour is not None:
        rutas = _tours_a_rutas(tour.tolist())
        _, cargas, errores = instancia.check(rutas)
        if errores:
            raise ValueError(f"{instancia.name}: recorrido mejor conocido inválido ({errores})")
        costo = instancia.eval_cost(rutas)
        if abs(costo - costo_bk) > 1e-6 * abs(costo_bk):
            raise ValueError(f"{instancia.name}: costo del recorrido {costo} distinto de {costo_bk}")
    return instancia


def convertir_protocolo(raiz, destino):
    salidas = []
    for ciudad, n, m in ESTRATOS_PRUEBA:
        salidas.append(convertir_estrato(raiz, ciudad, n, "test", range(m), destino))
    for ciudad, n, m in ESTRATOS_VALIDACION:
        salidas.append(convertir_estrato(raiz, ciudad, n, "validation", range(m), destino))
    return salidas


def main(argv=None):
    parser = argparse.ArgumentParser(description="Convierte los estratos Olist del protocolo v3 a .npz.")
    parser.add_argument("--raiz", type=Path, required=True)
    parser.add_argument("--destino", type=Path, required=True)
    args = parser.parse_args(argv)
    for salida in convertir_protocolo(args.raiz, args.destino):
        print(salida, flush=True)


if __name__ == "__main__":
    main()

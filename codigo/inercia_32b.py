"""Referencia de inercia de la revisión 3.5 (paso 0 de la especificación de la aritmética de 32 bits).

Comprueba que un cambio del núcleo no altera la trayectoria de los brazos HGS de la v3. Cada caso es una corrida
determinista, limitada por iteraciones, con los argumentos de ``campana_v3._argumentos_corrida``, un hilo y la semilla
de la réplica (100000 + id en Olist; la réplica en CVRPLIB). De cada corrida guarda los costos de la traza, el SHA-256
de las rutas finales y de la población inicial que recibe GeneticAlgorithm, las iteraciones, ``penalizacion_max``, la
penalización de capacidad vigente en cada llamada del criterio de parada, las actualizaciones de la penalización y las
revisiones de la guardia nativa durante el GA. Todo eso se lee con un espía de solo lectura: no consume el generador,
no cambia ningún objeto y no agrega nada a la fila.

Subcomandos (con el intérprete de la venv):

    capturar --salida X.jsonl [--codigo DIR] [--datos-olist DIR] [--procesos N] [--casos PATRON ...]
    comparar [--referencia R.jsonl] [--salida X.jsonl] [--codigo DIR] [--datos-olist DIR] [--procesos N]
             [--casos PATRON ...]
    comparar [--referencia R.jsonl] --obtenidos X.jsonl
    huellas  --salida H.json [--codigo DIR]

``--codigo`` es la carpeta de la que se importan piloto, campana_v3 y olist_datos (por defecto, la de este archivo):
así la misma herramienta mide la copia de f28e895 (``git archive f28e895 codigo``) y el código nuevo. ``--casos``
filtra por la clave del caso con patrones fnmatch (por ejemplo ``"cvrplib/*"``). ``comparar`` corre los casos de la
referencia y la compara campo a campo. ``huellas`` toma las huellas de 40 y 120 iteraciones de los 13 brazos HGS de la
v3 con la receta de ``test_v3_nucleo.TrayectoriasExistentes.huella``.

Códigos de salida: 0 si todo es idéntico (o se capturó todo); 1 si algún caso difiere o su corrida falló, que cuenta
como diferencia y no detiene los demás casos; 2 si no se puede empezar o terminar: argumentos, una salida que ya
existe, ningún caso elegido, datos distintos de los de la referencia o, al capturar, alguna corrida fallida (entonces
no se escribe nada).

Cada salida es determinista: dos corridas del mismo código dan archivos idénticos byte a byte. Los tiempos, el entorno
y los SHA-256 del código medido van aparte, en ``<salida sin extensión>.meta.json``. Ninguna salida existente se
sobrescribe. La consola se escribe en UTF-8.

Datos: solo los archivos de validación de Olist (cargados con olist_datos.cargar_instancia_olist, sin pickle) y
X-n120-k6 y X-n351-k40 con las réplicas 101 y 102. Cualquier otro caso se rechaza.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
from contextlib import contextmanager
from datetime import datetime, timezone
from fnmatch import fnmatchcase
from hashlib import sha256
from importlib.metadata import PackageNotFoundError, version
import json
import math
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch

AQUI = Path(__file__).resolve().parent
REFERENCIA = AQUI / "caracterizacion" / "inercia_f28e895.jsonl"
DATOS_OLIST = AQUI.parent / "datos_v3" / "olist"
HILOS_ENV = ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS")
PAQUETES = ("pyvrp", "numpy", "scipy", "scikit-learn", "threadpoolctl", "tomli", "vrplib")
ARCHIVOS_MEDIDOS = ("piloto.py", "semillas.py", "olist_datos.py", "campana_v3.py", "campana_ampliada.py",
                    "fuentes/PyVRP/configs/cvrp.toml", "datos/procedencia.json")
CVRPLIB_ADMITIDAS = ("X-n120-k6", "X-n351-k40")
REPLICAS_ADMITIDAS = (101, 102)
ESTRATO = re.compile(r"(sp|rio)-(100|200|500)")
CLAVES_OLIST = frozenset({"origen", "banco", "estrato", "id", "instancia", "semilla", "brazo", "iteraciones_plan"})
CLAVES_CVRPLIB = frozenset({"origen", "banco", "instancia", "replica", "semilla", "brazo", "iteraciones_plan"})
BRAZOS_HUELLA = ("hgs", "hgs+cal", "km1-hgs", "db1-hgs", "rc1-hgs", "km8-hgs", "db8-hgs", "rc8-hgs", "nn1-hgs",
                 "cw1-hgs", "km8-hgs+cal", "rs8-hgs", "rs8-hgs+cal")
ITERACIONES_HUELLA = (40, 120)
RECETA_HUELLA = (
    "test_v3_nucleo.instancia_aleatoria(n=30, semilla=3, capacidad=40, holgura=1.2), semilla 7, un hilo, "
    "opciones(iterations=N) con modo anytime; SHA-256 de json.dumps({inicial, costos, rutas, iteraciones}, "
    "sort_keys=True), con penalizacion_max entre los datos a 120 iteraciones")

# Campos que deben coincidir. Los de identidad fijan el caso y sus datos; los comparados son la trayectoria.
CAMPOS_IDENTIDAD = ("origen", "banco", "instancia", "estrato", "id", "replica", "semilla", "brazo",
                    "iteraciones_plan", "datos")
CAMPOS_COMPARADOS = ("estado", "iteraciones", "factible", "costo", "costos_traza", "rutas_sha256",
                     "poblacion_inicial_sha256", "penalizacion_max", "llamadas_parada", "penalizaciones",
                     "actualizaciones_penalizacion", "guardias", "desborde_detectado", "iteracion_desborde")


def _olist(origen, estrato, ident, brazos, iteraciones):
    return [{"origen": origen, "banco": "olist", "estrato": estrato, "id": ident,
             "instancia": f"olist-{estrato}-validation-{ident:03d}", "semilla": 100000 + ident, "brazo": brazo,
             "iteraciones_plan": iteraciones} for brazo in brazos]


def _cvrplib(origen, instancia, replica, brazos, iteraciones):
    return [{"origen": origen, "banco": "cvrplib", "instancia": instancia, "replica": replica, "semilla": replica,
             "brazo": brazo, "iteraciones_plan": iteraciones} for brazo in brazos]


_CINCO = ("hgs", "rs8-hgs", "km8-hgs", "hgs+cal", "rs8-hgs+cal")
CASOS = tuple([
    # 24 de prevencion_exacta/validacion.jsonl, en su orden y con sus iteraciones_plan.
    *_olist("validacion", "sp-500", 27, _CINCO, 400),
    *_olist("validacion", "rio-500", 47, _CINCO, 400),
    *[caso for brazo in ("hgs", "rs8-hgs", "km8-hgs")
      for caso in (*_olist("validacion", "sp-200", 0, (brazo,), 1500),
                   *_olist("validacion", "sp-100", 0, (brazo,), 3000))],
    *_olist("validacion", "rio-100", 0, ("rs8-hgs",), 3000),
    *_olist("validacion", "rio-200", 0, ("rs8-hgs",), 1500),
    *_cvrplib("validacion", "X-n120-k6", 101, ("hgs", "rs8-hgs", "km8-hgs"), 400),
    *_cvrplib("validacion", "X-n351-k40", 101, ("hgs", "rs8-hgs", "km8-hgs"), 400),
    # 12 de disenador_benchmarking/inercia.jsonl, en el orden de sus tareas (a y b), hasta 8.000 iteraciones.
    *_olist("inercia", "sp-500", 27, ("hgs", "rs8-hgs", "km8-hgs"), 1100),
    *_olist("inercia", "rio-500", 47, ("hgs", "rs8-hgs"), 1100),
    *_olist("inercia", "rio-500", 25, ("hgs",), 1100),
    *_olist("inercia", "sp-200", 0, ("hgs",), 4000),
    *_olist("inercia", "sp-100", 0, ("hgs", "rs8-hgs"), 8000),
    *_cvrplib("inercia", "X-n351-k40", 101, ("hgs", "rs8-hgs"), 3000),
    *_olist("inercia", "sp-500", 27, ("km8-hgs+cal",), 1100),
])


def clave(caso):
    """``banco/estrato/id/brazo/iteraciones`` en Olist y ``banco/instancia/réplica/brazo/iteraciones`` en CVRPLIB."""
    lugar = (caso["estrato"], caso["id"]) if caso["banco"] == "olist" else (caso["instancia"], caso["replica"])
    return f"{caso['banco']}/{lugar[0]}/{lugar[1]}/{caso['brazo']}/{caso['iteraciones_plan']}"


CASO_POR_CLAVE = {clave(caso): caso for caso in CASOS}


# ---------------------------------------------------------------------------
# Funciones puras
# ---------------------------------------------------------------------------

def comprimir(secuencia):
    """Codificación por tramos sin pérdida: ``[[índice, valor], ...]`` en cada cambio de valor."""
    tramos = []
    for indice, valor in enumerate(secuencia):
        if not tramos or tramos[-1][1] != valor:
            tramos.append([indice, valor])
    return tramos


def expandir(tramos, longitud):
    """Inversa de ``comprimir``."""
    secuencia = []
    finales = [*(tramo[0] for tramo in tramos[1:]), longitud]
    for (inicio, valor), final in zip(tramos, finales):
        secuencia.extend([valor] * (final - inicio))
    return secuencia


def actualizaciones(longitudes):
    """Llamadas del criterio de parada que siguen a una actualización de la penalización de capacidad.

    ``longitudes[k]`` es ``len(PenaltyManager._load_feas)`` en la llamada k. Cada iteración registra la factibilidad
    de una o dos soluciones y la lista solo se vacía al actualizar la penalización (cada 100 registros), así que hubo
    una actualización durante la iteración k si y solo si la longitud bajó.
    """
    return [k for k in range(1, len(longitudes)) if longitudes[k] < longitudes[k - 1]]


def sha_archivo(ruta):
    resumen = sha256()
    with open(ruta, "rb") as archivo:
        for bloque in iter(lambda: archivo.read(1 << 20), b""):
            resumen.update(bloque)
    return resumen.hexdigest()


def sha_json(objeto):
    return sha256(json.dumps(objeto).encode("utf-8")).hexdigest()


def _indexar(registros, nombre):
    indice = {}
    for registro in registros:
        if registro["clave"] in indice:
            raise ValueError(f"clave repetida en {nombre}: {registro['clave']}")
        indice[registro["clave"]] = registro
    return indice


def _describir(a, b):
    if isinstance(a, list) and isinstance(b, list):
        primera = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
        en_a = a[primera] if primera < len(a) else "<fin>"
        en_b = b[primera] if primera < len(b) else "<fin>"
        return f"longitudes {len(a)} y {len(b)}; primera diferencia en {primera}: {en_a!r} frente a {en_b!r}"
    texto_a, texto_b = repr(a), repr(b)
    return f"referencia {texto_a[:120]} frente a {texto_b[:120]}"


def comparar(referencia, obtenidos):
    """Lista de diferencias entre dos listas de registros; vacía si son idénticas campo a campo."""
    ref, obt = _indexar(referencia, "la referencia"), _indexar(obtenidos, "la corrida")
    diferencias = []
    for nombre, registro in ref.items():
        if nombre not in obt:
            diferencias.append(f"{nombre}: falta en la corrida")
            continue
        for campo in (*CAMPOS_IDENTIDAD, *CAMPOS_COMPARADOS):
            esperado, obtenido = registro.get(campo, "<ausente>"), obt[nombre].get(campo, "<ausente>")
            if esperado != obtenido:
                diferencias.append(f"{nombre}: {campo} difiere ({_describir(esperado, obtenido)})")
    diferencias.extend(f"{nombre}: no está en la referencia" for nombre in obt if nombre not in ref)
    return diferencias


def leer_jsonl(ruta):
    with open(ruta, encoding="utf-8") as archivo:
        return [json.loads(linea) for linea in archivo if linea.strip()]


def _linea(registro):
    return json.dumps(registro, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def escribir_jsonl(ruta, registros):
    ruta = Path(ruta)
    with open(ruta, "x", encoding="utf-8", newline="\n") as archivo:
        for registro in registros:
            archivo.write(_linea(registro) + "\n")


def escribir_json(ruta, datos):
    with open(ruta, "x", encoding="utf-8", newline="\n") as archivo:
        archivo.write(json.dumps(datos, ensure_ascii=False, sort_keys=True, indent=1) + "\n")


# ---------------------------------------------------------------------------
# Código medido, datos y espía
# ---------------------------------------------------------------------------

def cargar_modulos(codigo=AQUI):
    """Importa piloto, campana_v3 y olist_datos de ``codigo`` y comprueba que vengan de ahí."""
    codigo = Path(codigo).resolve()
    if not sys.path or Path(sys.path[0] or ".").resolve() != codigo:
        sys.path.insert(0, str(codigo))
    import campana_v3
    import olist_datos
    import piloto
    import tomli

    for modulo in (piloto, campana_v3, olist_datos):
        if Path(modulo.__file__).resolve().parent != codigo:
            raise RuntimeError(f"{modulo.__name__} se importó de {modulo.__file__}, no de {codigo}")
    config = tomli.loads(piloto.CONFIG.read_text(encoding="utf-8"))
    return SimpleNamespace(codigo=codigo, piloto=piloto, campana_v3=campana_v3, olist_datos=olist_datos,
                           config=config)


def _exigir_claves(caso, admitidas, obligatorias):
    desconocidas = sorted(set(caso) - admitidas)
    if desconocidas:
        raise ValueError(f"clave desconocida en el caso: {', '.join(desconocidas)}")
    faltan = [nombre for nombre in obligatorias if nombre not in caso]
    if faltan:
        raise ValueError(f"faltan claves en el caso: {', '.join(faltan)}")


def cargar(caso, modulos, datos_olist=None):
    """Instancia del caso y SHA-256 de sus archivos de datos. Solo validación de Olist y dos instancias de CVRPLIB."""
    banco = caso.get("banco")
    if banco == "olist":
        _exigir_claves(caso, CLAVES_OLIST, ("estrato", "id", "semilla"))
        if not isinstance(caso["estrato"], str) or not ESTRATO.fullmatch(caso["estrato"]):
            raise ValueError(f"estrato no admitido: {caso['estrato']!r}")
        if not isinstance(caso["id"], int) or caso["semilla"] != 100000 + caso["id"]:
            raise ValueError(f"semilla {caso['semilla']!r} distinta de 100000 + id ({caso['id']!r})")
        ruta = Path(datos_olist or DATOS_OLIST) / f"olist-{caso['estrato']}-validation.npz"
        instancia = modulos.olist_datos.cargar_instancia_olist(ruta, caso["id"])
        if "instancia" in caso and instancia.name != caso["instancia"]:
            raise ValueError(f"instancia {instancia.name} distinta de {caso['instancia']}")
        return instancia, {ruta.name: sha_archivo(ruta)}
    if banco == "cvrplib":
        _exigir_claves(caso, CLAVES_CVRPLIB, ("instancia", "replica", "semilla"))
        if caso["instancia"] not in CVRPLIB_ADMITIDAS:
            raise ValueError(f"instancia no admitida: {caso['instancia']!r} (solo {', '.join(CVRPLIB_ADMITIDAS)})")
        if caso["replica"] not in REPLICAS_ADMITIDAS:
            raise ValueError(f"réplica no admitida: {caso['replica']!r} (solo 101 y 102)")
        if caso["semilla"] != caso["replica"]:
            raise ValueError(f"semilla {caso['semilla']!r} distinta de la réplica {caso['replica']!r}")
        piloto = modulos.piloto
        manifiesto = json.loads((piloto.DATA / "procedencia.json").read_text(encoding="utf-8"))
        hashes = {registro["file"]: registro["sha256"] for registro in manifiesto["archivos"]}
        instancia = piloto.load_instance(caso["instancia"], hashes)
        nombres = (f"{caso['instancia']}.vrp", f"{caso['instancia']}.sol")
        return instancia, {nombre: sha_archivo(piloto.DATA / nombre) for nombre in nombres}
    raise ValueError(f"banco no admitido: {banco!r}")


@contextmanager
def espiar(piloto):
    """Espía de solo lectura de una corrida HGS.

    Envuelve ``piloto.GeneticAlgorithm`` para copiar las rutas de la población inicial y para leer, en cada llamada
    del criterio de parada y antes de delegar en él, ``_capacity_penalty`` y ``len(_load_feas)`` del gestor de
    penalización que recibe el GA. Envuelve ``piloto._violacion_desborde`` para anotar, durante el GA, la llamada del
    criterio de parada en la que corre la guardia nativa y su resultado. Las dos envolturas llaman a lo real con los
    mismos argumentos y devuelven lo mismo.
    """
    capturado = {"inicial": None, "penalizaciones": [], "longitudes": [], "guardias": [], "en_ga": False}
    ga_real = piloto.GeneticAlgorithm
    guardia_real = piloto._violacion_desborde

    def crear_ga(*args, **kwargs):
        algoritmo = ga_real(*args, **kwargs)
        gestor = kwargs["penalty_manager"] if "penalty_manager" in kwargs else args[1]
        iniciales = kwargs["initial_solutions"] if "initial_solutions" in kwargs else args[6]
        capturado["inicial"] = [[[int(c) for c in ruta.visits()] for ruta in solucion.get_routes()]
                                for solucion in iniciales]
        correr_real = algoritmo.run

        def run(stop, *resto, **opciones):
            def parada(*argumentos, **claves):
                capturado["penalizaciones"].append(int(gestor._capacity_penalty))
                capturado["longitudes"].append(len(gestor._load_feas))
                return stop(*argumentos, **claves)

            capturado["en_ga"] = True
            try:
                return correr_real(parada, *resto, **opciones)
            finally:
                capturado["en_ga"] = False

        algoritmo.run = run
        return algoritmo

    def guardia(*args, **kwargs):
        resultado = guardia_real(*args, **kwargs)
        if capturado["en_ga"]:
            capturado["guardias"].append([len(capturado["penalizaciones"]) - 1, bool(resultado)])
        return resultado

    with patch.object(piloto, "GeneticAlgorithm", crear_ga), patch.object(piloto, "_violacion_desborde", guardia):
        yield capturado


def registro(caso, fila, capturado, datos):
    detalle = fila["detalle"]
    rutas = [[int(c) for c in ruta] for ruta in fila["rutas"]]
    salida = {
        "clave": clave(caso), "origen": caso.get("origen"), "banco": caso["banco"], "instancia": fila["instancia"],
        "estrato": caso.get("estrato"), "id": caso.get("id"), "replica": caso.get("replica"),
        "semilla": caso["semilla"], "brazo": caso["brazo"], "iteraciones_plan": caso["iteraciones_plan"],
        "datos": datos, "estado": fila["estado"], "iteraciones": fila["iteraciones"], "factible": fila["factible"],
        "costo": fila["costo"], "costos_traza": [int(e["costo"]) for e in detalle.get("mejor_factible", [])],
        "rutas_sha256": sha_json(rutas), "poblacion_inicial_sha256": sha_json(capturado["inicial"]),
        "penalizacion_max": detalle.get("penalizacion_max"), "llamadas_parada": len(capturado["penalizaciones"]),
        "penalizaciones": comprimir(capturado["penalizaciones"]),
        "actualizaciones_penalizacion": actualizaciones(capturado["longitudes"]),
        "guardias": capturado["guardias"], "desborde_detectado": detalle.get("desborde_detectado"),
        "iteracion_desborde": detalle.get("iteracion_desborde"),
    }
    return json.loads(json.dumps(salida))  # tipos JSON nativos, como los de un registro leído del archivo


def correr_caso(caso, modulos, datos_olist=None):
    """Corre un caso de la referencia y devuelve ``(registro, segundos)``."""
    from threadpoolctl import threadpool_limits

    instancia, datos = cargar(caso, modulos, datos_olist)
    argumentos = modulos.campana_v3._argumentos_corrida(
        {"iteraciones": caso["iteraciones_plan"], "eps_factor": 1.0, "presupuesto_s": None})
    inicio = time.perf_counter()
    with threadpool_limits(limits=1), espiar(modulos.piloto) as capturado:
        fila = modulos.piloto.run_case(instancia, caso["brazo"], caso["semilla"], argumentos, modulos.config)
    return registro(caso, fila, capturado, datos), time.perf_counter() - inicio


def instancia_sintetica(piloto):
    """La de ``test_v3_nucleo.instancia_aleatoria(n=30, semilla=3, capacidad=40, holgura=1.2)``."""
    import numpy as np
    from scipy.spatial.distance import cdist

    rng = np.random.default_rng(3)
    coords = np.vstack([[50, 50], rng.integers(0, 100, (30, 2))])
    montos = np.r_[0, rng.integers(1, 10, 30)]
    flota = math.ceil(montos.sum() * 1.2 / 40)
    coords = np.asarray(coords, dtype=float)
    distancias = np.floor(cdist(coords, coords) + 0.5).astype(np.int64)
    return piloto.Instance("sintetica", coords, np.asarray(montos, dtype=np.int64), 40, flota, distancias, 1)


def huella(modulos, metodo, iteraciones):
    """Huella de ``TrayectoriasExistentes`` (con ``penalizacion_max`` a 120 iteraciones) y lo que vio el espía."""
    from threadpoolctl import threadpool_limits

    piloto = modulos.piloto
    argumentos = SimpleNamespace(eps_factor=1.0, traza=True, iterations=iteraciones, seconds=None,
                                 modo_inicializacion_hgs="anytime")
    with threadpool_limits(limits=1), espiar(piloto) as capturado:
        fila = piloto.run_case(instancia_sintetica(piloto), metodo, 7, argumentos, modulos.config)
    datos = {"inicial": capturado["inicial"],
             "costos": [e["costo"] for e in fila["detalle"]["mejor_factible"]],
             "rutas": [[int(c) for c in r] for r in fila["rutas"]],
             "iteraciones": fila["iteraciones"]}
    if iteraciones == 120:
        datos["penalizacion_max"] = fila["detalle"]["penalizacion_max"]
    vista = {"iteraciones": fila["iteraciones"], "penalizacion_max": fila["detalle"]["penalizacion_max"],
             "llamadas_parada": len(capturado["penalizaciones"]),
             "penalizaciones": comprimir(capturado["penalizaciones"]),
             "actualizaciones_penalizacion": actualizaciones(capturado["longitudes"]),
             "guardias": capturado["guardias"]}
    return sha256(json.dumps(datos, sort_keys=True).encode("utf-8")).hexdigest(), json.loads(json.dumps(vista))


# ---------------------------------------------------------------------------
# Ejecución
# ---------------------------------------------------------------------------

_MODULOS = None


def _iniciar_trabajador(codigo):
    global _MODULOS
    for nombre in HILOS_ENV:
        os.environ[nombre] = "1"
    _MODULOS = cargar_modulos(codigo)


def _correr_protegido(caso, modulos, datos_olist):
    """``(registro, segundos, None)``, o ``(None, segundos, error)`` si la corrida lanzó una excepción."""
    inicio = time.perf_counter()
    try:
        registro_caso, segundos = correr_caso(caso, modulos, datos_olist)
    except Exception as error:  # se informa como fallo de ese caso; los demás siguen
        return None, time.perf_counter() - inicio, f"{type(error).__name__}: {error}"
    return registro_caso, segundos, None


def _trabajar(caso, datos_olist):
    return _correr_protegido(caso, _MODULOS, datos_olist)


def _avisar(caso, resultado):
    registro_caso, segundos, error = resultado
    if error is not None:
        print(f"{clave(caso)}: la corrida falló tras {segundos:.1f} s ({error})", flush=True)
        return
    print(f"{registro_caso['clave']}: {segundos:.1f} s, iteraciones={registro_caso['iteraciones']}, "
          f"costo={registro_caso['costo']}, penalizacion_max={registro_caso['penalizacion_max']}", flush=True)


def ejecutar(casos, codigo, datos_olist, procesos):
    """Corre los casos (en paralelo si ``procesos`` > 1) y devuelve ``[(registro, segundos, error)]`` en su orden.

    Una corrida que lanza una excepción no detiene las demás: su registro es ``None`` y ``error`` la describe.
    """
    if procesos <= 1:
        modulos = cargar_modulos(codigo)
        resultados = []
        for caso in casos:
            resultados.append(_correr_protegido(caso, modulos, datos_olist))
            _avisar(caso, resultados[-1])
        return resultados
    resultados = [None] * len(casos)
    with ProcessPoolExecutor(max_workers=procesos, initializer=_iniciar_trabajador,
                             initargs=(str(Path(codigo).resolve()),)) as grupo:
        futuros = {grupo.submit(_trabajar, caso, str(datos_olist)): i for i, caso in enumerate(casos)}
        for futuro in as_completed(futuros):
            indice = futuros[futuro]
            resultados[indice] = futuro.result()
            _avisar(casos[indice], resultados[indice])
    return resultados


def entorno():
    paquetes = {}
    for nombre in PAQUETES:
        try:
            paquetes[nombre] = version(nombre)
        except PackageNotFoundError:
            paquetes[nombre] = None
    return {"python": platform.python_version(), "plataforma": platform.platform(), "ejecutable": sys.executable,
            "paquetes": paquetes, "hilos_env": {nombre: os.environ.get(nombre) for nombre in HILOS_ENV}}


def codigo_medido(codigo):
    codigo = Path(codigo).resolve()
    git = None
    try:
        raiz = subprocess.run(["git", "-C", str(codigo), "rev-parse", "--show-toplevel", "HEAD"],
                              capture_output=True, text=True, timeout=60)
        if raiz.returncode == 0:
            toplevel, head = raiz.stdout.splitlines()
            cambios = subprocess.run(["git", "-C", str(codigo), "status", "--porcelain", "--untracked-files=all",
                                      "--", "."], capture_output=True, text=True, timeout=60)
            git = {"repositorio": toplevel, "head": head, "cambios": cambios.stdout.splitlines()}
    except (OSError, ValueError, subprocess.SubprocessError):
        git = None
    return {"directorio": str(codigo), "git": git,
            "archivos_sha256": {nombre: sha_archivo(codigo / nombre) for nombre in ARCHIVOS_MEDIDOS
                                if (codigo / nombre).is_file()}}


def _meta(ruta_salida, orden, argv, inicio_utc, inicio, codigo, extra):
    ruta_salida = Path(ruta_salida)
    datos = {"herramienta": {"ruta": str(Path(__file__).resolve()), "sha256": sha_archivo(__file__)},
             "orden": orden, "argv": list(argv), "inicio_utc": inicio_utc,
             "fin_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
             "segundos_totales": round(time.perf_counter() - inicio, 3), "codigo": codigo_medido(codigo),
             "entorno": entorno(), "salida": {"ruta": str(ruta_salida.resolve()),
                                              "sha256": sha_archivo(ruta_salida)}, **extra}
    escribir_json(ruta_salida.with_suffix(".meta.json"), datos)


def _elegir(registros, patrones, nombre=lambda registro: registro["clave"]):
    if not patrones:
        return list(registros)
    return [registro for registro in registros if any(fnmatchcase(nombre(registro), patron) for patron in patrones)]


def _ocupada(ruta):
    """Mensaje si la salida o su ``.meta.json`` ya existen; la herramienta no sobrescribe nada."""
    ruta = Path(ruta)
    for destino in (ruta, ruta.with_suffix(".meta.json")):
        if destino.exists():
            return f"{destino} ya existe: la herramienta no sobrescribe salidas"
    return None


def _ejecutar_o_avisar(casos, args):
    try:
        return ejecutar(casos, args.codigo, args.datos_olist, args.procesos)
    except Exception as error:  # fallo de la infraestructura (importación, procesos), no de un caso
        print(f"no se pudieron correr los casos: {type(error).__name__}: {error}", flush=True)
        return None


def _datos_actuales(registro_ref, modulos, datos_olist):
    carpeta = Path(datos_olist) if registro_ref["banco"] == "olist" else modulos.piloto.DATA
    return {nombre: (sha_archivo(carpeta / nombre) if (carpeta / nombre).is_file() else None)
            for nombre in registro_ref["datos"]}


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    analizador = argparse.ArgumentParser(description="Referencia de inercia y huellas de la revisión 3.5.")
    ordenes = analizador.add_subparsers(dest="orden", required=True)
    comunes = argparse.ArgumentParser(add_help=False)
    comunes.add_argument("--codigo", type=Path, default=AQUI, help="carpeta de piloto.py que se mide")
    comunes.add_argument("--datos-olist", type=Path, default=DATOS_OLIST)
    comunes.add_argument("--procesos", type=int, default=1)
    comunes.add_argument("--casos", nargs="+", help="patrones fnmatch sobre la clave del caso")
    capturar = ordenes.add_parser("capturar", parents=[comunes])
    capturar.add_argument("--salida", type=Path, required=True)
    comparar_ = ordenes.add_parser("comparar", parents=[comunes])
    comparar_.add_argument("--referencia", type=Path, default=REFERENCIA)
    comparar_.add_argument("--obtenidos", type=Path, help="compara este archivo sin correr nada")
    comparar_.add_argument("--salida", type=Path, help="guarda también lo obtenido")
    huellas = ordenes.add_parser("huellas")
    huellas.add_argument("--salida", type=Path, required=True)
    huellas.add_argument("--codigo", type=Path, default=AQUI)
    args = analizador.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    for nombre in HILOS_ENV:
        os.environ[nombre] = "1"
    inicio_utc, inicio = datetime.now(timezone.utc).isoformat(timespec="seconds"), time.perf_counter()
    ocupada = _ocupada(args.salida) if args.salida is not None else None
    if ocupada:
        print(ocupada, flush=True)
        return 2

    if args.orden == "huellas":
        modulos = cargar_modulos(args.codigo)
        salida = {"receta": RECETA_HUELLA, "brazos": list(BRAZOS_HUELLA)}
        for iteraciones in ITERACIONES_HUELLA:
            salida[f"huellas_{iteraciones}"], salida[f"detalle_{iteraciones}"] = {}, {}
            for metodo in BRAZOS_HUELLA:
                valor, vista = huella(modulos, metodo, iteraciones)
                salida[f"huellas_{iteraciones}"][metodo], salida[f"detalle_{iteraciones}"][metodo] = valor, vista
                print(f"{iteraciones} {metodo} {valor} guardias={[k for k, _ in vista['guardias']]} "
                      f"actualizaciones={vista['actualizaciones_penalizacion']}", flush=True)
        escribir_json(args.salida, salida)
        _meta(args.salida, "huellas", argv, inicio_utc, inicio, args.codigo, {})
        return 0

    if args.procesos < 1:
        analizador.error("--procesos debe ser positivo")
    if args.orden == "capturar":
        casos = _elegir(CASOS, args.casos, clave)
        if not casos:
            print(f"ningún caso coincide con {args.casos}", flush=True)
            return 2
        resultados = _ejecutar_o_avisar(casos, args)
        if resultados is None:
            return 2
        fallidos = [(caso, error) for caso, (_, _, error) in zip(casos, resultados) if error is not None]
        if fallidos:
            for caso, error in fallidos:
                print(f"{clave(caso)}: la corrida falló ({error})", flush=True)
            print(f"no se escribió ninguna salida: fallaron {len(fallidos)} de {len(casos)} corridas", flush=True)
            return 2
        escribir_jsonl(args.salida, [r for r, _, _ in resultados])
        _meta(args.salida, "capturar", argv, inicio_utc, inicio, args.codigo,
              {"procesos": args.procesos, "datos_olist": str(Path(args.datos_olist).resolve()),
               "segundos_por_caso": {r["clave"]: round(s, 3) for r, s, _ in resultados}})
        print(f"capturados {len(resultados)} casos en {args.salida}", flush=True)
        return 0

    referencia = _elegir(leer_jsonl(args.referencia), args.casos)
    if not referencia:
        print(f"ningún caso de la referencia coincide con {args.casos}", flush=True)
        return 2
    fallidos = {}
    if args.obtenidos is not None:
        obtenidos = _elegir(leer_jsonl(args.obtenidos), args.casos)
    else:
        desconocidas = [r["clave"] for r in referencia if r["clave"] not in CASO_POR_CLAVE]
        if desconocidas:
            print(f"casos de la referencia que esta herramienta no conoce: {desconocidas[:5]}", flush=True)
            return 2
        modulos = cargar_modulos(args.codigo)
        distintos = [(r["clave"], r["datos"], actuales) for r in referencia
                     if (actuales := _datos_actuales(r, modulos, args.datos_olist)) != r["datos"]]
        if distintos:
            for nombre, esperados, actuales in distintos[:10]:
                print(f"{nombre}: datos distintos de los de la referencia ({esperados} frente a {actuales})",
                      flush=True)
            return 2
        casos = [CASO_POR_CLAVE[r["clave"]] for r in referencia]
        resultados = _ejecutar_o_avisar(casos, args)
        if resultados is None:
            return 2
        obtenidos = [r for r, _, error in resultados if error is None]
        fallidos = {clave(caso): error for caso, (_, _, error) in zip(casos, resultados) if error is not None}
        if args.salida is not None:
            escribir_jsonl(args.salida, obtenidos)
            _meta(args.salida, "comparar", argv, inicio_utc, inicio, args.codigo,
                  {"procesos": args.procesos, "referencia": {"ruta": str(Path(args.referencia).resolve()),
                                                             "sha256": sha_archivo(args.referencia)},
                   "datos_olist": str(Path(args.datos_olist).resolve()), "fallidos": fallidos,
                   "segundos_por_caso": {clave(caso): round(s, 3) for caso, (_, s, _) in zip(casos, resultados)}})
    diferencias = [f"{nombre}: la corrida falló ({error})" for nombre, error in fallidos.items()]
    diferencias += comparar([r for r in referencia if r["clave"] not in fallidos], obtenidos)
    for linea in diferencias:
        print(linea, flush=True)
    con_diferencias = {linea.split(":", 1)[0] for linea in diferencias}
    iguales = sum(1 for r in referencia if r["clave"] not in con_diferencias)
    print(f"inercia: {iguales} de {len(referencia)} casos idénticos a la referencia "
          f"({args.referencia}; SHA-256 {sha_archivo(args.referencia)})", flush=True)
    return 0 if not diferencias else 1


if __name__ == "__main__":
    sys.exit(main())

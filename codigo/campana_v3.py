"""Ejecutor de campañas v3: plan congelado, bloques en paralelo (un proceso por bloque) y verificación.

Subcomandos (ver IMPLEMENTACION_V3.md, sección C1):

    preparar  --banco {cvrplib,olist} --salida DIR --config CONFIG.json
    ejecutar  --root DIR [--sin-verificar-codigo] [--terminar-huerfanos]
    calibrar  --root DIR [--max-workers 5] [--segundos 10]
    verificar --root DIR [--omitir-codigo] [--superficial] [--datos-olist DIR]
    estado    --root DIR
    exportar  --root DIR [--parcial]
    invalidar --root DIR --id BLOQUE --motivo TEXTO
    bloque / calibrar-proceso: internos, los lanza el controlador.

Auditoría previa a G2 (24/11/2026): lecturas del sistema y sonda por bloque (I4), `invalidar`, tolerancia de exceso y
espera de la corriente (I5), calibración por rondas con coherencia (I6), archivos de PID obsoletos (R2), sesiones y
custodia de la historia operativa (R4), verificación de la exportación aparte (R5), `--datos-olist` (R6), bloques
dañados apartados y repetidos (R13), P <= 5 (R14) y el registro de 32 bits obligatorio (revisión 3.5). Los umbrales
provisionales de la lista D-3 se definen en un solo lugar (ver `umbrales_d3`).

Configuración (CONFIG.json), todos los campos son opcionales salvo ``semilla_orden`` recomendado:

    banco             "cvrplib" | "olist" (si está, debe coincidir con --banco)
    instancias        cvrplib: nombres; olist: {"npz": RUTA, "problem_id": N}
    estratos          olist: [{"npz": RUTA, "ids": "0-127" | [0, 1, ...]}]
    replicas          cvrplib: lista de semillas (por defecto 201..210)
    brazos            lista de nombres de piloto.METODOS_V3
    presupuesto_s     20
    iteraciones       null (diagnóstico: si se fija, reemplaza al presupuesto por tiempo)
    puntos_control    [2, 8, 20] (cvrplib) o [1, 6, 20] (olist)
    eps_factor        1.0
    workers           5
    semilla_orden     entero que baraja el orden de bloques y de brazos
    condiciones       texto libre
    calentamiento     true

La preparación importa los módulos científicos solo para validar los datos; el controlador y
los verificadores solo usan la biblioteca estándar y cargan piloto cuando recalculan costos.
"""
from __future__ import annotations

import argparse
from collections import Counter, deque
import copy
from datetime import datetime, timedelta, timezone
from functools import lru_cache, partial
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import platform
import random
import re
import shutil
import socket
import statistics
import subprocess
import sys
import time
from types import SimpleNamespace
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile

from campana_ampliada import digest as sha_archivo
from campana_ampliada import now as ahora
from campana_ampliada import read as leer_json
from campana_ampliada import single_writer
from campana_ampliada import write as escribir_json

CODIGO = Path(__file__).resolve().parent
VERSION_PROTOCOLO = "v3"
ESQUEMA = 3
HILOS_ENV = ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS")
DETERMINISTAS = ("clarke-wright", "clarke-wright-dirigido")
REINTENTOS = 2
UMBRAL_PERDIDA = 0.10
# rs8-hgs: control RS8 de la revisión 3.4 (las 8 últimas aleatorias de la corrida, mejoradas). Va al final para que el
# calentamiento siga siendo con km1-hgs; en CVRPLIB solo entra con el nivel 20.
BRAZOS_BASE_HGS = ("km1-hgs", "db1-hgs", "rc1-hgs", "km8-hgs", "db8-hgs", "rc8-hgs", "nn1-hgs", "cw1-hgs", "rs8-hgs")
BRAZOS_CVRPLIB = (
    "hgs", *BRAZOS_BASE_HGS, "hgs+cal", "km1-hgs+cal", "km8-hgs+cal",
    "acs", "km1-acs", "db1-acs", "rc1-acs", "clarke-wright",
)
BRAZOS_OLIST = (
    "hgs+cal", *(nombre + "+cal" for nombre in BRAZOS_BASE_HGS), "hgs",
    "acs", "km1-acs", "db1-acs", "rc1-acs", "clarke-wright-dirigido",
)
PUNTOS_CONTROL = {"cvrplib": [2, 8, 20], "olist": [1, 6, 20]}
INSTANCIAS_CVRPLIB = (
    "X-n181-k23", "X-n120-k6", "X-n125-k30", "X-n134-k13", "X-n242-k48", "X-n219-k73",
    "X-n261-k13", "X-n280-k17", "X-n303-k21", "X-n344-k43", "X-n351-k40", "X-n322-k28",
)
ARCHIVOS_RUTA = ("PLAN_V3.json", "CONFIG_V3.json")
# Alcances de hash (protocolo 12). Las pruebas no entran en ninguno.
ARCHIVOS_EJECUCION = ("piloto.py", "semillas.py", "olist_datos.py", "acs_bridge.py", "campana_v3.py",
                      "campana_ampliada.py")
DIRECTORIOS_EJECUCION = ("adaptaciones/acs", "fuentes/ACS-original", "fuentes/VeRyPy")
ARCHIVOS_ANALISIS = ("analizar_v3.py",)
SUFIJOS_FUENTE = {".py", ".java", ".toml", ".json", ".xml"}
CAMPOS_ENTORNO = ("python", "paquetes", "java")
HOLGURA_BLOQUE_S = 60.0
FACTOR_PLAZO = 1.5
SEMILLA_CALENTAMIENTO_ACS = 0  # ninguna réplica real usa la semilla 0 (CVRPLIB 201 a 210, Olist 100000 + id)
# I4 (auditoría previa a G2): la sonda de trabajo fijo de cada bloque es HGS-def en la instancia del calentamiento, con
# semilla 0, SONDA_ITERACIONES iteraciones y sin traza.
INSTANCIA_SONDA = "A-n32-k5"
SEMILLA_SONDA = 0
# R14 (auditoría previa a G2): P <= 5, los núcleos físicos menos uno. `calibrar` no mide niveles mayores.
TOPE_P = 5
# R4: segundos que se reintenta escribir una línea de errores.jsonl o de sesiones.jsonl si el archivo está bloqueado.
ESPERA_REGISTRO_S = 10.0

# ---------------------------------------------------------------------------
# Umbrales de la lista D-3 de la auditoría previa a G2. Son sus valores por defecto y quedan PROVISIONALES hasta que se
# mida la máquina limpia con el subcomando `condiciones` del orquestador y se confirmen o se corrijan antes de G2. Cada
# uno se define solo aquí (los demás módulos los importan de este), y cada bloque.json y cada calibracion.json guardan los
# valores con que corrieron (`umbrales_d3`).
# ---------------------------------------------------------------------------
# I5: un brazo que se pasa de su presupuesto en más de esto, salvo por preparación, invalida su bloque.
TOLERANCIA_EXCESO_S = 0.5
# I7: en cada bloque con ACS, después del calentamiento con A-n32-k5, cada brazo ACS del bloque corre CALENTAMIENTO_ACS_S
# segundos sobre la instancia del bloque con SEMILLA_CALENTAMIENTO_ACS, y su fila se descarta.
CALENTAMIENTO_ACS_S = 1.5
# I4: iteraciones de la sonda; tarda entre 0,2 y 0,5 s en A-n32-k5 (medición en verificacion/corredor/).
SONDA_ITERACIONES = 400
# I6: la calibración es coherente si la mediana de |base_final / base_inicial − 1| no supera este valor...
UMBRAL_COHERENCIA_CAL = 0.05
# ... y ninguna ronda de P procesos ocupa el sistema más que (P + MARGEN_OCUPACION_PROCESADORES) / procesadores lógicos.
MARGEN_OCUPACION_PROCESADORES = 1.5


def umbrales_d3():
    """Valores de la lista D-3 vigentes, provisionales mientras ``provisionales`` sea True."""
    return {"tolerancia_exceso_s": TOLERANCIA_EXCESO_S, "calentamiento_acs_s": CALENTAMIENTO_ACS_S,
            "sonda_iteraciones": SONDA_ITERACIONES, "umbral_coherencia_cal": UMBRAL_COHERENCIA_CAL,
            "margen_ocupacion_procesadores": MARGEN_OCUPACION_PROCESADORES, "provisionales": True}


# Revisión 3.5 (sección 12 del protocolo): claves obligatorias del registro de 32 bits, detalle["aritmetica_32b"], en las
# filas HGS de la v3 (esquema de la sección 2.4 de su especificación) y en las de ACS sembrado (sección 2.11).
CLAVES_32B_HGS = ("regla", "constantes", "penalizacion", "r1", "r2", "srex", "poblacion", "q_max", "reparacion_rondas",
                  "reinicios", "t_cert", "t_activacion")
CLAVES_32B_ACS = ("regla", "constantes", "r2", "q_max", "reparacion_rondas", "t_cert", "t_activacion")


class BloqueInvalido(Exception):
    """El bloque no supera la validación previa a su publicación."""


class ControladorAusente(Exception):
    """El proceso controlador murió: el trabajador no debe seguir corriendo brazos."""


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------

def _json_default(valor):
    if hasattr(valor, "tolist"):
        return valor.tolist()
    if hasattr(valor, "item"):
        return valor.item()
    raise TypeError(f"no serializable: {type(valor).__name__}")


def _volcar(valor):
    return json.dumps(valor, ensure_ascii=False, default=_json_default)


def _rng(*partes):
    """Generador determinista a partir de textos (independiente de PYTHONHASHSEED)."""
    resumen = sha256(":".join(map(str, partes)).encode("utf-8")).digest()
    return random.Random(int.from_bytes(resumen[:8], "big"))


def _con_reintento(operacion, segundos=10.0):
    limite = time.monotonic() + segundos
    espera = 0.02
    while True:
        try:
            return operacion()
        except PermissionError:
            if time.monotonic() >= limite:
                raise
            time.sleep(espera)
            espera = min(espera * 2, 0.25)


def _ocultar():
    return {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}


def _preparar_env_java(env):
    if not env.get("JAVA_HOME") and Path("C:/Program Files/Java/jdk-21/bin/java.exe").exists():
        env["JAVA_HOME"] = "C:/Program Files/Java/jdk-21"
    return env


def _env_un_hilo(env):
    for clave in HILOS_ENV:
        env[clave] = "1"
    return env


def proceso_vivo(pid):
    """True si el proceso `pid` existe y no terminó (Windows: OpenProcess y GetExitCodeProcess)."""
    if pid is None or int(pid) <= 0:
        return False
    pid = int(pid)
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.restype = wintypes.HANDLE
        manejador = kernel.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not manejador:
            return False
        try:
            codigo = wintypes.DWORD()
            if not kernel.GetExitCodeProcess(manejador, ctypes.byref(codigo)):
                return False
            return codigo.value == 259  # STILL_ACTIVE
        finally:
            kernel.CloseHandle(manejador)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def matar_arbol(pid):
    """Termina el proceso y sus hijos (el trabajador lanza una JVM para ACS)."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(int(pid)), "/T", "/F"], capture_output=True, **_ocultar())
    else:
        import signal
        try:
            os.killpg(int(pid), signal.SIGKILL)
        except (ProcessLookupError, PermissionError, OSError):
            try:
                os.kill(int(pid), signal.SIGKILL)
            except ProcessLookupError:
                pass


def _exigir_controlador(padre_pid):
    if padre_pid is not None and not proceso_vivo(padre_pid):
        raise ControladorAusente(f"el controlador {padre_pid} ya no existe; el trabajador se detiene")


# ---------------------------------------------------------------------------
# Lecturas del sistema (I4, auditoría previa a G2)
# ---------------------------------------------------------------------------
# Con ctypes, sin dependencias. Las públicas nunca lanzan: devuelven None fuera de Windows o ante un error. Las de bajo
# nivel (_leer_*) se pueden inyectar. condiciones_v3.py (orquestador) usa las mismas.

_EPOCA_FILETIME = datetime(1601, 1, 1, tzinfo=timezone.utc)


def _win32():
    if os.name != "nt":
        raise OSError("lecturas del sistema solo disponibles en Windows")
    return _win32_cargado()


@lru_cache(maxsize=1)
def _win32_cargado():
    """kernel32 con los prototipos de las lecturas (una instancia propia: no toca la de ``proceso_vivo``)."""
    import ctypes
    from ctypes import wintypes

    class FILETIME(ctypes.Structure):
        _fields_ = [("bajo", wintypes.DWORD), ("alto", wintypes.DWORD)]

    class SYSTEM_POWER_STATUS(ctypes.Structure):
        _fields_ = [("ACLineStatus", ctypes.c_ubyte), ("BatteryFlag", ctypes.c_ubyte),
                    ("BatteryLifePercent", ctypes.c_ubyte), ("SystemStatusFlag", ctypes.c_ubyte),
                    ("BatteryLifeTime", wintypes.DWORD), ("BatteryFullLifeTime", wintypes.DWORD)]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    prototipos = {
        "GetSystemPowerStatus": (wintypes.BOOL, [ctypes.POINTER(SYSTEM_POWER_STATUS)]),
        "GetSystemTimes": (wintypes.BOOL, [ctypes.POINTER(FILETIME)] * 3),
        "GetTickCount64": (ctypes.c_ulonglong, []),
        "QueryUnbiasedInterruptTime": (wintypes.BOOL, [ctypes.POINTER(ctypes.c_ulonglong)]),
        "OpenProcess": (wintypes.HANDLE, [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]),
        "GetProcessTimes": (wintypes.BOOL, [wintypes.HANDLE] + [ctypes.POINTER(FILETIME)] * 4),
        "CloseHandle": (wintypes.BOOL, [wintypes.HANDLE]),
    }
    for nombre, (resultado, argumentos) in prototipos.items():
        funcion = getattr(kernel, nombre)
        funcion.restype, funcion.argtypes = resultado, argumentos
    return SimpleNamespace(ctypes=ctypes, kernel=kernel, FILETIME=FILETIME, SYSTEM_POWER_STATUS=SYSTEM_POWER_STATUS)


def _exigir_win32(w, resultado):
    if not resultado:
        raise w.ctypes.WinError(w.ctypes.get_last_error())
    return resultado


def _entero_filetime(valor):
    return (int(valor.alto) << 32) | int(valor.bajo)


def _leer_energia():
    w = _win32()
    estado = w.SYSTEM_POWER_STATUS()
    _exigir_win32(w, w.kernel.GetSystemPowerStatus(w.ctypes.byref(estado)))
    return estado.ACLineStatus, estado.BatteryLifePercent, estado.SystemStatusFlag


def _leer_tiempos():
    w = _win32()
    inactivo, nucleo, usuario = w.FILETIME(), w.FILETIME(), w.FILETIME()
    _exigir_win32(w, w.kernel.GetSystemTimes(w.ctypes.byref(inactivo), w.ctypes.byref(nucleo),
                                             w.ctypes.byref(usuario)))
    return _entero_filetime(inactivo), _entero_filetime(nucleo), _entero_filetime(usuario)


def _leer_tick_ms():
    return int(_win32().kernel.GetTickCount64())


def _leer_interrupcion():
    w = _win32()
    valor = w.ctypes.c_ulonglong()
    _exigir_win32(w, w.kernel.QueryUnbiasedInterruptTime(w.ctypes.byref(valor)))
    return int(valor.value)


def _leer_creacion_proceso(pid):
    w = _win32()
    manejador = _exigir_win32(w, w.kernel.OpenProcess(0x1000, False, int(pid)))  # PROCESS_QUERY_LIMITED_INFORMATION
    try:
        tiempos = [w.FILETIME() for _ in range(4)]   # creación, salida, núcleo y usuario
        _exigir_win32(w, w.kernel.GetProcessTimes(manejador, *(w.ctypes.byref(t) for t in tiempos)))
        return _entero_filetime(tiempos[0])
    finally:
        w.kernel.CloseHandle(manejador)


def estado_energia(leer=None):
    """{"ac", "bateria_pct", "ahorro"} de GetSystemPowerStatus: ``ac`` vale 1 con corriente, 0 con batería y 255 si se
    desconoce; ``bateria_pct``, 255 si se desconoce; ``ahorro``, 1 con el ahorro de batería activo. None fuera de Windows
    o ante un error."""
    try:
        ac, bateria, ahorro = (leer or _leer_energia)()
        return {"ac": int(ac), "bateria_pct": int(bateria), "ahorro": int(ahorro)}
    except Exception:
        return None


def tiempos_sistema(leer=None):
    """(inactivo, núcleo, usuario): segundos de procesador desde el arranque, sumados sobre todos los procesadores
    lógicos (GetSystemTimes; el de núcleo incluye el inactivo). None fuera de Windows o ante un error."""
    try:
        inactivo, nucleo, usuario = (leer or _leer_tiempos)()
        return int(inactivo) / 1e7, int(nucleo) / 1e7, int(usuario) / 1e7
    except Exception:
        return None


def ocupacion_entre(t0, t1):
    """Fracción ocupada del sistema entre dos lecturas de ``tiempos_sistema``: 1 − Δinactivo / (Δnúcleo + Δusuario).
    None si falta una lectura o si el intervalo es nulo."""
    try:
        total = (t1[1] - t0[1]) + (t1[2] - t0[2])
        return None if total <= 0 else 1 - (t1[0] - t0[0]) / total
    except Exception:
        return None


def arranque_sistema_utc(tick=None, reloj=None):
    """Hora UTC del arranque del sistema en ISO 8601: la hora actual menos GetTickCount64, que también cuenta el tiempo
    suspendido. None fuera de Windows o ante un error."""
    try:
        milisegundos = int((tick or _leer_tick_ms)())
        actual = reloj() if reloj is not None else datetime.now(timezone.utc)
        return (actual - timedelta(milliseconds=milisegundos)).isoformat()
    except Exception:
        return None


def reloj_suspension(tick=None, interrupcion=None):
    """(GetTickCount64 en ms, QueryUnbiasedInterruptTime en unidades de 100 ns). El primero cuenta el tiempo suspendido
    y el segundo no: la diferencia de sus incrementos entre dos lecturas es el tiempo que el equipo estuvo suspendido.
    None fuera de Windows o ante un error."""
    try:
        return int((tick or _leer_tick_ms)()), int((interrupcion or _leer_interrupcion)())
    except Exception:
        return None


def creacion_proceso_utc(pid, leer=None):
    """Hora UTC de creación del proceso ``pid`` (GetProcessTimes) en ISO 8601, o None si no existe o no se puede leer.
    R2: un PID cuyo proceso se creó después que su archivo de PID es de otro programa."""
    try:
        unidades = int((leer or _leer_creacion_proceso)(int(pid)))
        return (_EPOCA_FILETIME + timedelta(microseconds=unidades // 10)).isoformat()
    except Exception:
        return None


def _ruta_plan(root):
    return Path(root) / "PLAN_V3.json"


def leer_plan(root):
    contenido = _ruta_plan(root).read_bytes()
    return json.loads(contenido), sha256(contenido).hexdigest()


def _bloque_por_id(plan, id_bloque):
    for bloque in plan["bloques"]:
        if bloque["id"] == id_bloque:
            return bloque
    raise ValueError(f"bloque desconocido: {id_bloque}")


def _final(root, bloque):
    return Path(root) / "bloques" / bloque["id"] / "final"


# ---------------------------------------------------------------------------
# Plan
# ---------------------------------------------------------------------------

def _parsear_ids(valor):
    if isinstance(valor, int):
        return [valor]
    partes = valor.split(",") if isinstance(valor, str) else list(valor)
    ids = []
    for parte in partes:
        if isinstance(parte, int):
            ids.append(parte)
            continue
        bajo, _, alto = str(parte).strip().partition("-")
        ids.extend(range(int(bajo), int(alto) + 1) if alto else [int(bajo)])
    return list(dict.fromkeys(ids))


def _especificacion_olist(npz, problem_id):
    ruta = Path(npz).resolve()
    if re.fullmatch(r"olist-(sp|rio)-\d+-(test|validation)", ruta.stem) is None:
        raise ValueError(f"nombre de archivo Olist inesperado: {ruta.name}")
    return {"estrato": ruta.stem[len("olist-"):], "problem_id": int(problem_id),
            "npz": ruta.as_posix(), "nombre": f"{ruta.stem}-{int(problem_id):03d}"}


def _nombre(spec):
    return spec if isinstance(spec, str) else spec["nombre"]


def normalizar_config(banco, config):
    if banco not in ("cvrplib", "olist"):
        raise ValueError(f"banco no admitido: {banco}")
    if config.get("banco", banco) != banco:
        raise ValueError(f"la configuración es del banco {config['banco']}, no de {banco}")
    from piloto import METODOS_V3  # import tardío: solo se necesitan los nombres
    brazos = list(config.get("brazos") or (BRAZOS_CVRPLIB if banco == "cvrplib" else BRAZOS_OLIST))
    desconocidos = [b for b in brazos if b not in METODOS_V3]
    if desconocidos or len(set(brazos)) != len(brazos):
        raise ValueError(f"brazos desconocidos o repetidos: {desconocidos or brazos}")
    if banco == "olist" and "clarke-wright" in brazos:
        raise ValueError("en Olist se usa clarke-wright-dirigido (VeRyPy es simétrico)")
    if banco == "cvrplib":
        instancias = list(config.get("instancias") or INSTANCIAS_CVRPLIB)
        if any(not isinstance(nombre, str) for nombre in instancias):
            raise ValueError("en cvrplib las instancias son nombres")
        semillas = [int(s) for s in (config.get("replicas") or range(201, 211))]
        replicas = {nombre: list(semillas) for nombre in instancias}
    else:
        instancias = [_especificacion_olist(item["npz"], item["problem_id"])
                      for item in config.get("instancias", [])]
        for estrato in config.get("estratos", []):
            instancias.extend(_especificacion_olist(estrato["npz"], i) for i in _parsear_ids(estrato["ids"]))
        replicas = {spec["nombre"]: [100000 + spec["problem_id"]] for spec in instancias}
    nombres = [_nombre(spec) for spec in instancias]
    if not nombres or len(set(nombres)) != len(nombres):
        raise ValueError("lista de instancias vacía o con repetidas")
    if any(not semillas for semillas in replicas.values()) or any(
            not 0 <= s <= 2**32 - 1 for semillas in replicas.values() for s in semillas):
        raise ValueError("semillas de réplica inválidas")
    familia = config.get("familia_primaria")
    if familia is not None:
        if banco != "olist" or not isinstance(familia, list) or any(
                not isinstance(f, dict) or set(f) != {"estrato", "tratamiento", "control"}
                or not all(isinstance(v, str) for v in f.values()) for f in familia):
            raise ValueError("familia_primaria: lista de {estrato, tratamiento, control} (solo Olist)")
        desconocidos = sorted({f[k] for f in familia for k in ("tratamiento", "control")} - set(brazos))
        if desconocidos:
            raise ValueError(f"familia_primaria usa brazos que no están en el plan: {desconocidos}")
    iteraciones = config.get("iteraciones")
    workers = int(config.get("workers", 5))
    if workers < 1 or (iteraciones is not None and int(iteraciones) < 1):
        raise ValueError("workers e iteraciones deben ser positivos")
    return {
        "banco": banco, "instancias": instancias, "replicas": replicas, "brazos": brazos,
        "presupuesto_s": config.get("presupuesto_s", 20),
        "iteraciones": None if iteraciones is None else int(iteraciones),
        "puntos_control": list(config.get("puntos_control") or PUNTOS_CONTROL[banco]),
        "eps_factor": float(config.get("eps_factor", 1.0)), "workers": workers,
        "semilla_orden": int(config.get("semilla_orden", 20261123)),
        "calentamiento": bool(config.get("calentamiento", True)),
        "condiciones": config.get("condiciones", "No registradas"),
        "familia_primaria": familia,
    }


def construir_bloques(instancias, replicas, brazos, semilla_orden):
    """Un bloque por (instancia, réplica) con todos los brazos; órdenes derivados de semilla_orden."""
    bloques = []
    for spec in instancias:
        nombre = _nombre(spec)
        for k, semilla in enumerate(replicas[nombre]):
            id_bloque = f"{nombre}__s{semilla}"
            orden = [b for b in brazos if b not in DETERMINISTAS or k == 0]
            _rng(semilla_orden, "brazos", id_bloque).shuffle(orden)
            bloques.append({
                "id": id_bloque, "instancia": nombre,
                "estrato": "cvrplib" if isinstance(spec, str) else spec["estrato"],
                "problem_id": None if isinstance(spec, str) else spec["problem_id"],
                "npz": None if isinstance(spec, str) else spec["npz"],
                "semilla": semilla, "replica": k, "brazos": orden,
            })
    _rng(semilla_orden, "bloques").shuffle(bloques)
    for indice, bloque in enumerate(bloques):
        bloque["indice"] = indice
    return bloques


def _archivos_fuente(directorio):
    base = CODIGO / directorio
    if not base.is_dir():
        return []
    return sorted(
        p for p in base.rglob("*")
        if p.is_file() and p.suffix in SUFIJOS_FUENTE and not p.name.startswith("test_")
        and not {"build", "__pycache__", ".git"} & set(p.relative_to(base).parts)
    )


def hashes_codigo():
    """Alcance de ejecución: lo que corre dentro de un trabajador. Las pruebas y el análisis quedan fuera."""
    archivos = [CODIGO / nombre for nombre in ARCHIVOS_EJECUCION if (CODIGO / nombre).is_file()]
    for directorio in DIRECTORIOS_EJECUCION:
        archivos += _archivos_fuente(directorio)
    archivos.append(CODIGO / "fuentes" / "PyVRP" / "configs" / "cvrp.toml")
    return {p.relative_to(CODIGO).as_posix(): sha_archivo(p) for p in archivos}


def hashes_analisis():
    """Alcance de análisis: se registra, pero no bloquea la ejecución ni la reanudación."""
    return {nombre: sha_archivo(CODIGO / nombre) for nombre in ARCHIVOS_ANALISIS if (CODIGO / nombre).is_file()}


def hashes_datos(banco, instancias):
    resultado = {}
    if banco == "cvrplib":
        for nombre in instancias:
            for sufijo in (".vrp", ".sol"):
                ruta = CODIGO / "datos" / (nombre + sufijo)
                resultado[ruta.relative_to(CODIGO).as_posix()] = sha_archivo(ruta)
    else:
        for npz in sorted({spec["npz"] for spec in instancias}):
            ruta = Path(npz)
            resultado[npz] = sha_archivo(ruta)
            manifiesto = ruta.with_suffix(".manifest.json")
            if manifiesto.is_file():
                resultado[manifiesto.as_posix()] = sha_archivo(manifiesto)
    return resultado


@lru_cache(maxsize=1)
def _version_java():
    java_home = _preparar_env_java(dict(os.environ)).get("JAVA_HOME")
    sufijo = ".exe" if os.name == "nt" else ""
    java = str(Path(java_home) / "bin" / ("java" + sufijo)) if java_home else shutil.which("java")
    if not java:
        return None
    try:
        salida = subprocess.run([java, "-version"], text=True, capture_output=True, timeout=30, **_ocultar())
        return (salida.stdout + salida.stderr).strip()
    except (OSError, subprocess.SubprocessError):
        return None


@lru_cache(maxsize=1)
def _distribuciones():
    """(lista ordenada "nombre==versión" de todas las distribuciones que ve el intérprete, su SHA-256). Una vez por
    proceso: no cambia mientras corre y leerla cuesta unas décimas de segundo."""
    from importlib.metadata import distributions
    lista = sorted(f"{d.metadata['Name']}=={d.version}" for d in distributions())
    return lista, sha256("\n".join(lista).encode("utf-8")).hexdigest()


def _cpu_nombre():
    import winreg
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as clave:
        return str(winreg.QueryValueEx(clave, "ProcessorNameString")[0]).strip() or None


def _ram_total_gb():
    import ctypes

    class _Memoria(ctypes.Structure):  # MEMORYSTATUSEX
        _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]

    memoria = _Memoria()
    memoria.dwLength = ctypes.sizeof(_Memoria)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memoria)):
        return None
    return round(memoria.ullTotalPhys / 2 ** 30, 2)


def _plan_energia():
    salida = subprocess.run(["powercfg", "/getactivescheme"], capture_output=True, timeout=30, **_ocultar())
    if salida.returncode:
        return None
    # powercfg escribe en la página de códigos OEM de la consola ("energía" en español).
    return salida.stdout.decode("oem" if os.name == "nt" else "utf-8", errors="replace").strip() or None


def _o_nada(funcion):
    """R11: un dato del entorno que no se puede leer queda en None; nunca detiene la campaña."""
    try:
        return funcion()
    except Exception:
        return None


def entorno():
    """Entorno de ejecución. ``_verificar_entorno`` compara solo ``CAMPOS_ENTORNO`` (Python, paquetes y Java).

    R11 (auditoría previa a G2) agrega, solo como registro: ``distribuciones`` (todas, "nombre==versión", ordenadas) y su
    SHA-256 ``distribuciones_sha256``, ``python_base`` (``sys.base_prefix``), ``cpu_nombre`` (registro de Windows),
    ``ram_total_gb`` (``GlobalMemoryStatusEx``) y ``plan_energia`` (``powercfg /getactivescheme``). Son estables durante
    una campaña, así que el plan sigue siendo determinista; un dato que no se puede leer vale None.
    """
    from importlib.metadata import PackageNotFoundError, version
    paquetes = {}
    for paquete in ("pyvrp", "vrplib", "numpy", "scipy", "scikit-learn", "threadpoolctl", "tomli"):
        try:
            paquetes[paquete] = version(paquete)
        except PackageNotFoundError:
            paquetes[paquete] = None
    lista, resumen = _o_nada(_distribuciones) or (None, None)
    return {"python": sys.version, "plataforma": platform.platform(),
            "procesador": os.environ.get("PROCESSOR_IDENTIFIER", platform.processor()),
            "cpu_logicos": os.cpu_count(), "paquetes": paquetes, "java": _version_java(),
            "python_base": sys.base_prefix, "distribuciones": None if lista is None else list(lista),
            "distribuciones_sha256": resumen,
            "cpu_nombre": _o_nada(_cpu_nombre), "ram_total_gb": _o_nada(_ram_total_gb),
            "plan_energia": _o_nada(_plan_energia)}


def construir_plan(banco, config):
    norma = normalizar_config(banco, config)
    nombres = [_nombre(spec) for spec in norma["instancias"]]
    plan = {
        "schema_version": ESQUEMA, "version_protocolo": VERSION_PROTOCOLO,
        **{clave: norma[clave] for clave in (
            "banco", "instancias", "replicas", "brazos", "presupuesto_s", "iteraciones",
            "puntos_control", "eps_factor", "workers", "semilla_orden", "calentamiento")},
        "brazos_deterministas": [b for b in norma["brazos"] if b in DETERMINISTAS],
        "bloques": construir_bloques(norma["instancias"], norma["replicas"], norma["brazos"],
                                     norma["semilla_orden"]),
        "hashes": {
            "codigo": hashes_codigo(),
            "analisis": hashes_analisis(),
            "datos": hashes_datos(banco, nombres if banco == "cvrplib" else norma["instancias"]),
            "configuracion": {"config_sha256": sha256(json.dumps(
                config, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()},
        },
        "entorno": entorno(),
        "condiciones": norma["condiciones"],
    }
    if norma["familia_primaria"] is not None:
        plan["familia_primaria"] = norma["familia_primaria"]
    return plan


def _ref_instancia(banco, spec):
    if banco == "cvrplib":
        return {"instancia": spec, "npz": None, "problem_id": None}
    return {"instancia": spec["nombre"], "npz": spec["npz"], "problem_id": spec["problem_id"]}


def cargar_instancia(banco, ref):
    """Carga una instancia validada (CVRPLIB con hashes del manifiesto, u Olist con su .npz)."""
    import piloto
    if banco == "cvrplib":
        manifiesto = leer_json(piloto.DATA / "procedencia.json")
        hashes = {r["file"]: r["sha256"] for r in manifiesto["archivos"]}
        return piloto.load_instance(ref["instancia"], hashes)
    from olist_datos import cargar_instancia_olist
    instancia = cargar_instancia_olist(ref["npz"], ref["problem_id"])
    if instancia.name != ref["instancia"]:
        raise ValueError(f"{ref['npz']}: la instancia es {instancia.name}, se esperaba {ref['instancia']}")
    return instancia


def preparar(banco, salida, config_path, validar=True):
    """Construye y escribe el plan. Con ``validar``, carga cada instancia y comprueba sus precondiciones de 32 bits
    (corrección del 01/12/2026: ``piloto._exigir_precondiciones_32b`` con el ``repair_booster`` de cvrp.toml, lo mismo
    que cada corrida HGS o ACS sembrada comprueba al empezar), así que una instancia que no carga o que no las cumple
    falla aquí, sin escribir el plan, y no a mitad de la campaña."""
    salida = Path(salida)
    if _ruta_plan(salida).exists():
        raise FileExistsError(f"ya existe una campaña en {salida}")
    config = json.loads(Path(config_path).read_text(encoding="utf-8-sig"))
    plan = construir_plan(banco, config)
    if validar:
        import piloto
        import tomli
        booster = tomli.loads(piloto.CONFIG.read_text(encoding="utf-8"))["penalty"]["repair_booster"]
        for spec in plan["instancias"]:
            instancia = cargar_instancia(banco, _ref_instancia(banco, spec))
            piloto._exigir_precondiciones_32b(instancia.name, piloto._constantes_32b(instancia, booster))
    for nombre in ("bloques", "logs"):
        (salida / nombre).mkdir(parents=True, exist_ok=True)
    escribir_json(salida / "CONFIG_V3.json", config)
    escribir_json(_ruta_plan(salida), plan)
    return plan, sha_archivo(_ruta_plan(salida))


# ---------------------------------------------------------------------------
# Validación de bloques
# ---------------------------------------------------------------------------

def validar_filas(instancia, bloque, filas):
    """Devuelve la lista de problemas de un bloque (vacía si es válido).

    Además de identidad, costos, factibilidad y traza: el ``costo_eval`` de cada evento de la traza que lo trae (R1), el
    exceso sobre el presupuesto (I5: más de TOLERANCIA_EXCESO_S invalida el bloque, salvo que la preparación haya
    agotado el presupuesto) y, en los brazos de la v3, fidelidad, modos y el registro de 32 bits (revisión 3.5)."""
    from piloto import METODOS_V3
    problemas = []
    esperados, obtenidos = Counter(bloque["brazos"]), Counter(f.get("metodo") for f in filas)
    for brazo in sorted(esperados - obtenidos):
        problemas.append(f"falta el brazo {brazo}")
    for brazo in sorted(obtenidos - esperados, key=str):
        problemas.append(f"brazo inesperado o repetido: {brazo}")
    for fila in filas:
        metodo = fila.get("metodo")
        marca = f"{bloque['id']}/{metodo}"
        semilla = None if metodo in DETERMINISTAS else bloque["semilla"]
        if fila.get("instancia") != instancia.name:
            problemas.append(f"{marca}: instancia {fila.get('instancia')}")
        if fila.get("semilla") != semilla:
            problemas.append(f"{marca}: semilla {fila.get('semilla')} en lugar de {semilla}")
        if fila.get("bloque") != bloque["id"] or fila.get("semilla_replica") != bloque["semilla"]:
            problemas.append(f"{marca}: falta la identidad del bloque en la fila")
        rutas = fila.get("rutas")
        if rutas is None:
            if fila.get("costo") is not None or fila.get("factible"):
                problemas.append(f"{marca}: sin rutas pero con costo o factible")
        else:
            costo, _, errores = instancia.check(rutas)
            if fila.get("costo") != costo:
                problemas.append(f"{marca}: costo {fila.get('costo')} difiere del recalculado {costo}")
            if bool(fila.get("factible")) != (not errores) or sorted(fila.get("faltas", [])) != sorted(errores):
                problemas.append(f"{marca}: factibilidad o faltas no coinciden ({errores})")
            costo_eval = instancia.eval_cost(rutas)
            if fila.get("costo_eval") is None or abs(fila["costo_eval"] - costo_eval) > 1e-9 * max(1.0, abs(costo_eval)):
                problemas.append(f"{marca}: costo_eval {fila.get('costo_eval')} difiere de {costo_eval}")
        exceso = fila.get("exceso_presupuesto_s")
        if (exceso is not None and fila.get("estado") != "presupuesto_en_inicializacion"
                and exceso > TOLERANCIA_EXCESO_S):
            problemas.append(f"{marca}: exceso sobre el presupuesto de {exceso:.3f} s "
                             f"(tolerancia {TOLERANCIA_EXCESO_S} s, estado {fila.get('estado')})")
        eventos = (fila.get("detalle") or {}).get("mejor_factible", [])
        previo = None
        for evento in eventos:
            if previo is not None and (evento["costo"] >= previo["costo"] or evento["segundos"] < previo["segundos"]):
                problemas.append(f"{marca}: la traza no es monótona")
            previo = evento
            if evento.get("rutas") is not None:
                costo, _, errores = instancia.check(evento["rutas"])
                if errores or costo != evento["costo"]:
                    problemas.append(f"{marca}: evento de traza inválido (costo {evento['costo']} vs {costo}, {errores})")
                elif evento.get("costo_eval") is not None:
                    esperado = instancia.eval_cost(evento["rutas"])
                    if abs(evento["costo_eval"] - esperado) > 1e-9 * max(1.0, abs(esperado)):
                        problemas.append(f"{marca}: costo_eval {evento['costo_eval']} de un evento de la traza "
                                         f"(segundo {evento['segundos']}) difiere de {esperado}")
        if metodo in METODOS_V3:
            problemas.extend(_problemas_de_brazo(marca, metodo, fila, eventos))
    return problemas


def _problemas_32b(marca, fila, detalle, acs):
    """Sección 3 de la especificación de la revisión 3.5: el registro de 32 bits está completo y es coherente.

    HGS de la v3: las claves de CLAVES_32B_HGS; ``desborde_detectado`` si y solo si hay ``poblacion.evento``;
    ``segundos_desborde`` no nulo si y solo si hay desborde; en r1, r2 y srex, ``n`` entero no negativo y nulo si y solo si
    ``primera`` es nula; ``t_cert`` igual al menor t_cert del primer evento de SREX y del evento de población, entre 0 y
    los segundos de la fila; ``t_activacion`` igual al menor t_cert de las primeras activaciones de R1 y R2. ACS sembrado:
    las claves de CLAVES_32B_ACS, la misma coherencia de r2 y de ``t_activacion``, ``t_cert`` nulo y sin desborde (ACS
    corre en Java: solo la reparación de su semilla usa la aritmética de PyVRP). Un registro malformado es un problema,
    nunca una excepción."""
    from piloto import REGLA_32B
    a = detalle.get("aritmetica_32b")
    if not isinstance(a, dict):
        return [f"{marca}: registro de 32 bits malformado ({type(a).__name__})"]
    faltan = [clave for clave in (CLAVES_32B_ACS if acs else CLAVES_32B_HGS) if clave not in a]
    if faltan:
        return [f"{marca}: registro de 32 bits incompleto (faltan {', '.join(faltan)})"]
    problemas = []

    def problema(texto):
        problemas.append(f"{marca}: registro de 32 bits: {texto}")

    try:
        if a["regla"] != REGLA_32B:
            problema(f"regla {a['regla']!r}, se esperaba {REGLA_32B!r}")
        for tipo in ("r2",) if acs else ("r1", "r2", "srex"):
            n, primera = a[tipo]["n"], a[tipo]["primera"]
            if type(n) is not int or n < 0 or (n == 0) != (primera is None):
                problema(f"{tipo}.n = {n!r} no concuerda con {tipo}.primera")
        if acs:
            if a["t_cert"] is not None:
                problema(f"t_cert = {a['t_cert']!r} en ACS sembrado (debe ser nulo)")
            if detalle.get("desborde_detectado"):
                problema("ACS sembrado con desborde_detectado")
            primeras = (a["r2"]["primera"],)
        else:
            evento = a["poblacion"]["evento"]
            desborde = bool(detalle.get("desborde_detectado"))
            if desborde != (evento is not None):
                problema(f"desborde_detectado = {detalle.get('desborde_detectado')!r} no concuerda con poblacion.evento")
            if (detalle.get("segundos_desborde") is not None) != desborde:
                problema(f"segundos_desborde = {detalle.get('segundos_desborde')!r} no concuerda con el desborde")
            certificados = [x["t_cert"] for x in (a["srex"]["primera"], evento) if x is not None]
            esperado = min(certificados) if certificados else None
            if a["t_cert"] != esperado:
                problema(f"t_cert = {a['t_cert']!r}, el menor de los eventos es {esperado!r}")
            elif a["t_cert"] is not None and not 0 <= a["t_cert"] <= fila.get("segundos"):
                problema(f"t_cert = {a['t_cert']!r} fuera de la corrida (0 a {fila.get('segundos')} s)")
            primeras = (a["r1"]["primera"], a["r2"]["primera"])
        activaciones = [x["t_cert"] for x in primeras if x is not None]
        esperado = min(activaciones) if activaciones else None
        if a["t_activacion"] != esperado:
            problema(f"t_activacion = {a['t_activacion']!r}, el menor de las activaciones es {esperado!r}")
    except (KeyError, TypeError, AttributeError, IndexError, ValueError) as error:
        problemas.append(f"{marca}: registro de 32 bits malformado ({type(error).__name__}: {error})")
    return problemas


def resumen_eventos_32b(filas):
    """bloque.json (revisión 3.5): ``{metodo: {"srex": n, "poblacion": bool, "r1": n, "r2": n}}``, solo de las filas con
    algún evento de SREX o de población o alguna activación de R1 o R2."""
    resumen = {}
    for fila in filas:
        a = (fila.get("detalle") or {}).get("aritmetica_32b")
        if not isinstance(a, dict):
            continue
        cuenta = {"srex": int((a.get("srex") or {}).get("n") or 0),
                  "poblacion": (a.get("poblacion") or {}).get("evento") is not None,
                  "r1": int((a.get("r1") or {}).get("n") or 0), "r2": int((a.get("r2") or {}).get("n") or 0)}
        if any(cuenta.values()):
            resumen[fila.get("metodo")] = cuenta
    return resumen


def _problemas_de_brazo(marca, metodo, fila, eventos):
    """Fidelidad, modo y penalización de un brazo HGS o ACS (B9 y A2), y su registro de 32 bits (revisión 3.5).

    El desborde no invalida el bloque si el registro es coherente: se registra en bloque.json."""
    from piloto import parsear_metodo
    metaheuristica, inicializacion, dosis, penalizacion = parsear_metodo(metodo)
    detalle = fila.get("detalle") or {}
    semillas = detalle.get("semillas") or []
    problemas = []
    if semillas:
        n_factibles = sum(bool(s.get("factible")) for s in semillas)
        if "n_semillas_factibles" in detalle and detalle["n_semillas_factibles"] != n_factibles:
            problemas.append(f"{marca}: n_semillas_factibles {detalle['n_semillas_factibles']} difiere de {n_factibles}")
        if "hay_semilla_factible" in detalle and bool(detalle["hay_semilla_factible"]) != bool(n_factibles):
            problemas.append(f"{marca}: hay_semilla_factible no coincide con las semillas")
    if metaheuristica == "hgs":
        for clave in ("segundos_semillas", "desborde_detectado", "aritmetica_32b", "segundos_desborde"):
            if clave not in detalle:
                problemas.append(f"{marca}: falta detalle.{clave} (obligatorio en HGS v3)")
        if "aritmetica_32b" in detalle:
            problemas.extend(_problemas_32b(marca, fila, detalle, acs=False))
        if detalle.get("modo_inicializacion_hgs") != "anytime":
            problemas.append(f"{marca}: modo_inicializacion_hgs={detalle.get('modo_inicializacion_hgs')}, se esperaba anytime")
        if detalle.get("modo_penalizacion") != penalizacion:
            problemas.append(f"{marca}: modo_penalizacion={detalle.get('modo_penalizacion')}, "
                             f"el nombre del brazo exige {penalizacion}")
        if inicializacion is not None:
            if detalle.get("semilla_inyectada") is not True or detalle.get("n_semillas_inyectadas") != dosis:
                problemas.append(f"{marca}: fidelidad rota (semilla_inyectada={detalle.get('semilla_inyectada')}, "
                                 f"n={detalle.get('n_semillas_inyectadas')}, se esperaban {dosis})")
            factibles = [s for s in semillas if s.get("factible")]
            if factibles and "segundos_preparacion" in detalle:
                mejor = min(s["costo_int"] for s in factibles)
                primero = eventos[0] if eventos else None
                if primero is None or primero["costo"] != mejor or abs(
                        primero["segundos"] - detalle["segundos_preparacion"]) > 1e-6:
                    problemas.append(f"{marca}: el primer evento de la traza no es la mejor semilla factible "
                                     f"({mejor}) en segundos_preparacion")
    elif metaheuristica == "acs" and inicializacion is not None:
        if "aritmetica_32b" not in detalle:
            problemas.append(f"{marca}: falta detalle.aritmetica_32b (obligatorio en ACS sembrado)")
        else:
            problemas.extend(_problemas_32b(marca, fila, detalle, acs=True))
        if semillas:
            factible = bool(semillas[0].get("factible"))
            inyectada = bool(detalle.get("semilla_inyectada"))
            if factible and not inyectada:
                problemas.append(f"{marca}: ACS con semilla factible pero sin inyectarla")
            elif inyectada and not factible:
                problemas.append(f"{marca}: ACS inyectó una semilla infactible")
            elif inyectada and (not eventos or eventos[0]["costo"] != semillas[0].get("costo_int")):
                problemas.append(f"{marca}: ACS el primer evento de la traza no tiene el costo de la semilla inyectada")
            elif not inyectada and detalle.get("motivo") != "semilla_infactible":
                problemas.append(f"{marca}: ACS sin inyección debe registrar motivo=semilla_infactible")
    return problemas


def resumen_inyeccion(filas):
    """Por brazo ACS sembrado: si se inyectó, si había semilla factible y por qué camino se asignó (A2)."""
    from piloto import METODOS_V3, parsear_metodo
    resumen = {}
    for fila in filas:
        metodo = fila.get("metodo")
        if metodo not in METODOS_V3:
            continue
        meta, init, _, _ = parsear_metodo(metodo)
        if meta != "acs" or init is None:
            continue
        detalle = fila.get("detalle") or {}
        semillas = detalle.get("semillas") or []
        factible = bool(detalle.get("hay_semilla_factible")) or any(s.get("factible") for s in semillas)
        resumen[metodo] = {"inyectada": bool(detalle.get("semilla_inyectada")), "semilla_factible": factible,
                           "camino": semillas[0].get("camino") if semillas else None}
    return resumen


def agregar_inyeccion(resumenes):
    """[(estrato, resumen_de_bloque)] -> {estrato: {brazo: {n, inyectadas, tasa}}}."""
    cuenta = {}
    for estrato, resumen in resumenes:
        for brazo, dato in resumen.items():
            c = cuenta.setdefault(estrato, {}).setdefault(brazo, {"n": 0, "inyectadas": 0})
            c["n"] += 1
            c["inyectadas"] += int(dato["inyectada"])
    for brazos in cuenta.values():
        for c in brazos.values():
            c["tasa"] = c["inyectadas"] / c["n"]
    return cuenta


def leer_filas(ruta):
    with Path(ruta).open(encoding="utf-8") as archivo:
        return [json.loads(linea) for linea in archivo if linea.strip()]


# ---------------------------------------------------------------------------
# Trabajador de un bloque
# ---------------------------------------------------------------------------

def _argumentos_corrida(plan, traza=True):
    from types import SimpleNamespace
    por_iteraciones = plan["iteraciones"] is not None
    return SimpleNamespace(
        eps_factor=plan["eps_factor"], traza=traza, modo_inicializacion_hgs="anytime",
        iterations=plan["iteraciones"] if por_iteraciones else None,
        seconds=None if por_iteraciones else plan["presupuesto_s"],
        fraccion_preparacion_hgs=0.20,
    )


def _brazos_calentamiento(plan):
    from piloto import parsear_metodo
    elegidos = {}
    for brazo in plan["brazos"]:
        if brazo in DETERMINISTAS:
            continue
        metaheuristica, inicializacion, _, _ = parsear_metodo(brazo)
        previo = elegidos.get(metaheuristica)
        if previo is None or (inicializacion is not None and parsear_metodo(previo)[1] is None):
            elegidos[metaheuristica] = brazo
    return list(elegidos.values())


def _calentar_acs(instancia, brazos, plan, config, puente, padre_pid):
    """I7 (auditoría previa a G2): cada brazo ACS de ``brazos``, en ese orden, corre CALENTAMIENTO_ACS_S segundos sobre
    la instancia del bloque con SEMILLA_CALENTAMIENTO_ACS y los argumentos de las corridas reales.

    Con ``-Xbatch`` y una JVM nueva por bloque, el primer ACS del bloque pagaba la compilación JIT de su camino de
    código, que depende del brazo (ACS-def no tiene incumbente mientras espera; los sembrados, sí). La fila se descarta:
    no va a ``soluciones.jsonl`` y de ella solo se guardan sus tiempos y sus hormigas, nunca costos ni rutas."""
    import piloto
    argumentos = _argumentos_corrida(plan)
    argumentos.seconds, argumentos.iterations = CALENTAMIENTO_ACS_S, None
    tiempos = []
    for brazo in brazos:
        if brazo not in piloto.ACS_METHODS:
            continue
        _exigir_controlador(padre_pid)
        fila = piloto.run_case(instancia, brazo, SEMILLA_CALENTAMIENTO_ACS, argumentos, config, puente)
        detalle = fila.get("detalle") or {}
        tiempos.append({"brazo": brazo, "segundos": fila["segundos"],
                        "segundos_inicializacion": fila["segundos_inicializacion"],
                        "segundos_semillas": detalle.get("segundos_semillas"),
                        "hormigas": detalle.get("hormigas_completadas"), "cpu_jvm_s": detalle.get("cpu_jvm_s")})
    return tiempos


def _instancia_tibia():
    """A-n32-k5, la instancia del calentamiento y de la sonda, cargada con los hashes de su manifiesto."""
    import piloto
    manifiesto = leer_json(piloto.DATA / "procedencia.json")
    hashes = {r["file"]: r["sha256"] for r in manifiesto["archivos"]}
    return piloto.load_instance(INSTANCIA_SONDA, hashes)


def _sonda(plan, config, tibia):
    """I4: sonda de trabajo fijo del bloque. HGS-def en A-n32-k5 (``tibia``) con SEMILLA_SONDA, SONDA_ITERACIONES
    iteraciones y sin traza: siempre el mismo trabajo, así que sus segundos miden la velocidad de la máquina en ese
    momento. Se mide con ``perf_counter`` y ``process_time``, fuera de toda corrida del bloque."""
    import piloto
    argumentos = _argumentos_corrida(plan, traza=False)
    argumentos.seconds, argumentos.iterations = None, SONDA_ITERACIONES
    inicio, cpu = time.perf_counter(), time.process_time()
    fila = piloto.run_case(tibia, "hgs", SEMILLA_SONDA, argumentos, config)
    segundos, cpu_s = time.perf_counter() - inicio, time.process_time() - cpu
    return {"iteraciones": fila["iteraciones"], "segundos": segundos, "cpu_s": cpu_s}


def _lecturas_antes():
    """I4: corriente, hora UTC y tiempos del sistema justo antes de una corrida, fuera de su tramo cronometrado."""
    energia = estado_energia()
    return {"ac_inicio": None if energia is None else energia.get("ac"), "inicio_utc": ahora(),
            "tiempos": tiempos_sistema()}


def _lecturas_despues(antes):
    """I4: los campos de la fila, con las lecturas justo después de la corrida (en orden inverso al de antes)."""
    tiempos = tiempos_sistema()
    fin_utc = ahora()
    energia = estado_energia()
    return {"inicio_utc": antes["inicio_utc"], "fin_utc": fin_utc, "ac_inicio": antes["ac_inicio"],
            "ac_fin": None if energia is None else energia.get("ac"),
            "ocupacion_sistema": ocupacion_entre(antes["tiempos"], tiempos)}


def _calentar(plan, bloque, instancia, config, puente, padre_pid):
    """Calentamiento del trabajador antes de las corridas del bloque; nada de esto va a ``soluciones.jsonl``.

    Primero, un brazo por metaheurística (``_brazos_calentamiento``) en A-n32-k5, con semilla 0 y 3 iteraciones. Después,
    si el bloque tiene ACS (hay puente), el de cada brazo ACS del bloque (I7, ``_calentar_acs``). ``segundos`` es el
    total, medido con ``perf_counter``."""
    import piloto
    tibia = _instancia_tibia()
    argumentos = _argumentos_corrida(plan)
    argumentos.seconds, argumentos.iterations = None, 3
    inicio = time.perf_counter()
    brazos_tibios = _brazos_calentamiento(plan)
    for brazo in brazos_tibios:
        _exigir_controlador(padre_pid)
        piloto.run_case(tibia, brazo, 0, argumentos, config, puente)
    acs = [] if puente is None else _calentar_acs(instancia, bloque["brazos"], plan, config, puente, padre_pid)
    return {"brazos": brazos_tibios, "instancia": "A-n32-k5", "iteraciones": 3, "acs": acs,
            "acs_presupuesto_s": CALENTAMIENTO_ACS_S, "acs_semilla": SEMILLA_CALENTAMIENTO_ACS,
            "segundos": time.perf_counter() - inicio}


def _verificar_entorno(plan):
    """El entorno del trabajador debe ser el registrado en el plan (Python, paquetes y Java)."""
    esperado, actual = plan.get("entorno") or {}, entorno()
    diferencias = []
    for campo in CAMPOS_ENTORNO:
        if campo == "paquetes":
            for nombre, version in (esperado.get("paquetes") or {}).items():
                if actual["paquetes"].get(nombre) != version:
                    diferencias.append(f"paquete {nombre}: plan {version}, entorno {actual['paquetes'].get(nombre)}")
        elif esperado.get(campo) != actual.get(campo):
            diferencias.append(f"{campo} distinto del plan")
    if diferencias:
        raise ValueError("el entorno no coincide con el del plan: " + "; ".join(diferencias[:5]))


def _verificar_datos(plan, bloque):
    if bloque["npz"] is None:
        claves = [f"datos/{bloque['instancia']}{sufijo}" for sufijo in (".vrp", ".sol")]
    else:
        npz = Path(bloque["npz"])
        claves = [bloque["npz"], npz.with_suffix(".manifest.json").as_posix()]
    for clave in claves:
        esperado = plan["hashes"]["datos"].get(clave)
        if esperado is None and clave.endswith(".manifest.json"):
            continue  # el manifiesto es opcional
        absoluta = Path(clave) if Path(clave).is_absolute() else CODIGO / clave
        if esperado is None or not absoluta.is_file() or sha_archivo(absoluta) != esperado:
            raise ValueError(f"datos modificados respecto del plan: {clave}")


def publicar_intento(intento, bloque, plan_sha, corridas):
    archivos = {p.name: sha_archivo(p) for p in sorted(intento.iterdir())
                if p.is_file() and p.name != "READY.json"}
    recibo = {"bloque": bloque, "plan_sha256": plan_sha, "tiempo_utc": ahora(), "corridas": corridas,
              "intento": intento.name, "archivos_sha256": archivos}
    escribir_json(intento / "READY.json", recibo)
    final = intento.parent / "final"
    if final.exists():
        raise FileExistsError(f"el bloque ya está publicado: {final}")
    _con_reintento(lambda: os.rename(intento, final))
    return recibo


def ejecutar_bloque(root, id_bloque, intento, worker, plan_sha_esperado=None, verificar_codigo=True, padre_pid=None):
    """Corre todos los brazos de un bloque, lo valida y lo publica en bloques/<id>/final.

    Antes de correr verifica datos, código de ejecución y entorno contra el plan; entre brazos comprueba que el
    controlador siga vivo. Auditoría previa a G2: cada fila agrega ``posicion`` (desde 0, en el orden del bloque),
    ``inicio_utc``, ``fin_utc``, ``ac_inicio``, ``ac_fin`` y ``ocupacion_sistema``, leídos antes y después de
    ``run_case``, nunca dentro (I4); ``bloque.json`` agrega la sonda de trabajo fijo al principio y al final (I4), el
    resumen de eventos de 32 bits (revisión 3.5) y los umbrales D-3 vigentes; ``soluciones.jsonl`` se cierra después de
    ``os.fsync`` (R13)."""
    root = Path(root).resolve()
    plan, plan_sha = leer_plan(root)
    if plan_sha_esperado is not None and plan_sha != plan_sha_esperado:
        raise ValueError("el plan cambió desde que el controlador lanzó el bloque")
    bloque = _bloque_por_id(plan, id_bloque)
    if _final(root, bloque).exists():
        raise FileExistsError(f"el bloque {id_bloque} ya está publicado")
    _verificar_datos(plan, bloque)
    if verificar_codigo:
        problemas_codigo = _comparar_hashes(plan["hashes"]["codigo"])
        if problemas_codigo:
            raise ValueError("el código de ejecución difiere del plan: " + "; ".join(problemas_codigo[:5]))
    _verificar_entorno(plan)
    _exigir_controlador(padre_pid)
    destino = root / "bloques" / id_bloque / f"intento-{intento}"
    destino.mkdir(parents=True, exist_ok=False)

    for clave in HILOS_ENV:
        os.environ[clave] = "1"
    os.environ.setdefault("ACS_STDERR_LOG", str(root / "logs" / f"acs-worker-{worker}.stderr.log"))
    _preparar_env_java(os.environ)
    from contextlib import nullcontext
    import tomli
    from threadpoolctl import threadpool_limits
    import piloto

    config = tomli.loads(piloto.CONFIG.read_text(encoding="utf-8"))
    usa_acs = any(brazo in piloto.ACS_METHODS for brazo in bloque["brazos"])
    inicio = time.monotonic()
    inicio_utc = ahora()
    with threadpool_limits(limits=1):
        if usa_acs:
            from acs_bridge import AcsBridge
            contexto = AcsBridge()
        else:
            contexto = nullcontext()
        with contexto as puente:
            instancia = cargar_instancia(plan["banco"], bloque)
            calentamiento = None
            if plan["calentamiento"]:
                calentamiento = _calentar(plan, bloque, instancia, config, puente, padre_pid)
            tibia = _instancia_tibia()
            sonda_inicio = _sonda(plan, config, tibia)
            argumentos = _argumentos_corrida(plan)
            with (destino / "soluciones.jsonl").open("w", encoding="utf-8") as salida:
                for posicion, brazo in enumerate(bloque["brazos"]):
                    _exigir_controlador(padre_pid)
                    antes = _lecturas_antes()
                    fila = piloto.run_case(instancia, brazo, None if brazo in DETERMINISTAS else bloque["semilla"],
                                           argumentos, config, puente)
                    condiciones = _lecturas_despues(antes)
                    fila.update(bloque=id_bloque, semilla_replica=bloque["semilla"], worker=worker, posicion=posicion,
                                **condiciones)
                    salida.write(_volcar(fila) + "\n")
                    salida.flush()
                    print(f"{id_bloque} {brazo}: factible={fila['factible']} costo={fila['costo']}", flush=True)
                os.fsync(salida.fileno())  # R13: en disco antes de cerrar, validar y publicar
            sonda_fin = _sonda(plan, config, tibia)
            metadatos_acs = None
            if puente is not None:
                # R11 (auditoría previa a G2): la metadata completa del puente (JVM, javac, banderas, parámetros,
                # SHA-256 de cada fuente compilada y del puente, tiempo de preparación excluido), sin recortes.
                metadatos_acs = copy.deepcopy(puente.metadata)
    filas = leer_filas(destino / "soluciones.jsonl")
    problemas = validar_filas(instancia, bloque, filas)
    if problemas:
        escribir_json(destino / "INVALIDO.json", {"problemas": problemas})
        raise BloqueInvalido("; ".join(problemas[:10]))
    escribir_json(destino / "bloque.json", {
        "bloque": bloque, "plan_sha256": plan_sha, "worker": worker, "intento": intento,
        "inicio_utc": inicio_utc, "fin_utc": ahora(), "segundos_totales": time.monotonic() - inicio,
        "iteraciones_por_segundo": {
            f["metodo"]: (f["iteraciones"] / f["segundos"] if f.get("iteraciones") and f["segundos"] else None)
            for f in filas},
        "hostname": socket.gethostname(), "pid": os.getpid(), "acs": metadatos_acs,
        "calentamiento": calentamiento, "codigo_sha256": plan["hashes"]["codigo"],
        "codigo_verificado": bool(verificar_codigo), "entorno": entorno(),
        "inyeccion_acs": resumen_inyeccion(filas),
        "desbordes": sorted(f["metodo"] for f in filas if (f.get("detalle") or {}).get("desborde_detectado")),
        "eventos_32b": resumen_eventos_32b(filas),
        "sonda_inicio": sonda_inicio, "sonda_fin": sonda_fin, "umbrales_d3": umbrales_d3(),
    })
    return publicar_intento(destino, bloque, plan_sha, len(filas))


# ---------------------------------------------------------------------------
# Verificación
# ---------------------------------------------------------------------------

def _comparar_hashes(hashes, ubicar=None):
    """Problemas de un mapa {ruta del plan: SHA-256}. ``ubicar`` traduce la ruta del plan a la que se lee (R6)."""
    problemas = []
    for ruta, esperado in hashes.items():
        absoluta = Path(ruta) if Path(ruta).is_absolute() else CODIGO / ruta
        if ubicar is not None:
            absoluta = ubicar(ruta)
        etiqueta = ruta if absoluta == (Path(ruta) if Path(ruta).is_absolute() else CODIGO / ruta) else (
            f"{ruta} (buscado en {absoluta})")
        if not absoluta.is_file():
            problemas.append(f"falta {etiqueta}")
        elif sha_archivo(absoluta) != esperado:
            problemas.append(f"hash distinto: {etiqueta}")
    return problemas


def _ubicador_datos(datos_olist):
    """R6: con ``datos_olist``, los .npz de Olist y sus manifiestos (rutas absolutas en el plan) se buscan por su nombre
    en esa carpeta, para verificar en otra máquina; los datos de CVRPLIB siguen en codigo/datos. None si no se pide."""
    if datos_olist is None:
        return None
    carpeta = Path(datos_olist).resolve()
    return lambda ruta: carpeta / Path(ruta).name if Path(ruta).is_absolute() else CODIGO / ruta


def verificar_bloque(root, plan, plan_sha, bloque, profundo=True, instancia=None):
    """Problemas del bloque publicado; [] si es válido. Un bloque sin publicar no es un error."""
    final = _final(root, bloque)
    marca = final / "READY.json"
    if not marca.is_file():
        return []
    try:
        recibo = leer_json(marca)
    except ValueError as error:
        return [f"{bloque['id']}: READY.json ilegible ({error})"]
    problemas = []
    if recibo.get("plan_sha256") != plan_sha:
        problemas.append(f"{bloque['id']}: el recibo es de otro plan")
    if recibo.get("bloque") != bloque:
        problemas.append(f"{bloque['id']}: el recibo es de otro bloque")
    archivos = recibo.get("archivos_sha256", {})
    for nombre, esperado in archivos.items():
        ruta = final / nombre
        if not ruta.is_file() or sha_archivo(ruta) != esperado:
            problemas.append(f"{bloque['id']}: archivo alterado o ausente: {nombre}")
    presentes = {p.name for p in final.iterdir() if p.is_file()} - {"READY.json"}
    if presentes != set(archivos):
        problemas.append(f"{bloque['id']}: archivos distintos de los del recibo")
    if "soluciones.jsonl" not in archivos or "bloque.json" not in archivos:
        problemas.append(f"{bloque['id']}: faltan soluciones.jsonl o bloque.json en el recibo")
    if problemas:
        return problemas
    try:
        filas = leer_filas(final / "soluciones.jsonl")
    except ValueError as error:
        return [f"{bloque['id']}: soluciones.jsonl ilegible ({error})"]
    if len(filas) != len(bloque["brazos"]) or recibo.get("corridas") != len(filas):
        problemas.append(f"{bloque['id']}: número de corridas incorrecto")
    if profundo and not problemas:
        instancia = instancia or cargar_instancia(plan["banco"], bloque)
        problemas.extend(validar_filas(instancia, bloque, filas))
    return problemas


VERIFICACION = "verificacion.json"
VERIFICACION_EXPORTACION = "verificacion_exportacion.json"   # R5: la de `exportar`, que no pisa la del paso 5


def verificar(root, codigo=True, profundo=True, destino=VERIFICACION, datos_olist=None):
    """Revalida plan, hashes, recibos y (con ``profundo``) las filas de cada bloque publicado, y escribe el informe en
    ``destino`` dentro de la campaña (R5: ``exportar`` usa VERIFICACION_EXPORTACION).

    R6: con ``datos_olist``, cada .npz de Olist y su manifiesto se buscan por nombre en esa carpeta (verificar en otra
    máquina) y se exige el SHA-256 del plan; la revalidación de las filas carga las instancias de ahí. Un final/ sin
    recibo es un error (ejecutar lo aparta como dañado). Una instancia que no se puede cargar es un error, no una
    excepción."""
    root = Path(root).resolve()
    if Path(destino).name != str(destino) or str(destino) in ("", ".", ".."):
        raise ValueError(f"destino debe ser un nombre de archivo dentro de la campaña: {destino!r}")
    plan, plan_sha = leer_plan(root)
    ubicar = _ubicador_datos(datos_olist)
    problemas = []
    if plan.get("schema_version") != ESQUEMA or plan.get("version_protocolo") != VERSION_PROTOCOLO:
        problemas.append("el plan no es de esquema 3 / versión v3")
    nombres = [_nombre(spec) for spec in plan["instancias"]]
    esperados = construir_bloques(plan["instancias"], plan["replicas"], plan["brazos"], plan["semilla_orden"])
    if plan["bloques"] != esperados:
        problemas.append("los bloques del plan no se derivan de sus instancias, réplicas, brazos y semilla_orden")
    if len({b["id"] for b in plan["bloques"]}) != len(plan["bloques"]):
        problemas.append("ids de bloque repetidos")
    problemas.extend(_comparar_hashes(plan["hashes"]["datos"], ubicar))
    if codigo:
        problemas.extend(_comparar_hashes(plan["hashes"]["codigo"]))
        actuales = set(hashes_codigo())
        problemas.extend(f"archivo de código nuevo no incluido en el plan: {n}"
                         for n in sorted(actuales - set(plan["hashes"]["codigo"])))
    avisos = [f"análisis modificado desde el plan ({p})" for p in _comparar_hashes(plan["hashes"].get("analisis", {}))]
    finales = 0
    cache = {}
    for bloque in plan["bloques"]:
        final = _final(root, bloque)
        if not (final / "READY.json").is_file():
            if final.exists():
                problemas.append(f"{bloque['id']}: final/ sin READY.json (ejecutar lo aparta como dañado)")
            continue
        finales += 1
        instancia, profundo_bloque = None, profundo
        if profundo:
            instancia = cache.get(bloque["instancia"])
            if instancia is None:
                ref = bloque if ubicar is None or bloque.get("npz") is None else {**bloque,
                                                                                  "npz": str(ubicar(bloque["npz"]))}
                try:
                    instancia = cache[bloque["instancia"]] = cargar_instancia(plan["banco"], ref)
                except (OSError, ValueError) as error:
                    problemas.append(f"{bloque['id']}: no se pudo cargar la instancia para revalidar sus filas "
                                     f"({type(error).__name__}: {error})")
                    profundo_bloque = False
        problemas.extend(verificar_bloque(root, plan, plan_sha, bloque, profundo_bloque, instancia))
    informe = {"ok": not problemas, "completa": finales == len(plan["bloques"]), "plan_sha256": plan_sha,
               "bloques_total": len(plan["bloques"]), "bloques_publicados": finales,
               "instancias": len(nombres), "codigo_verificado": codigo, "profundo": profundo,
               "datos_olist": None if datos_olist is None else str(Path(datos_olist).resolve()),
               "tiempo_utc": ahora(), "errores": problemas, "avisos": avisos}
    escribir_json(root / destino, informe)
    return informe


# ---------------------------------------------------------------------------
# Controlador
# ---------------------------------------------------------------------------

class _Proceso:
    def __init__(self, popen, log):
        self.popen, self.log = popen, log

    @property
    def pid(self):
        return self.popen.pid

    def poll(self):
        codigo = self.popen.poll()
        if codigo is not None and not self.log.closed:
            self.log.close()
        return codigo

    def terminar(self):
        matar_arbol(self.popen.pid)
        try:
            self.popen.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.popen.kill()
        self.poll()


def lanzar_subproceso(root, plan_sha, bloque, intento, worker, verificar_codigo=True, padre=None):
    entorno_hijo = _preparar_env_java(_env_un_hilo(dict(os.environ)))
    entorno_hijo.update(PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1",
                        ACS_STDERR_LOG=str(Path(root) / "logs" / f"acs-worker-{worker}.stderr.log"))
    log = (Path(root) / "logs" / f"{bloque['id']}-intento-{intento}.log").open("w", encoding="utf-8")
    comando = [sys.executable, str(CODIGO / "campana_v3.py"), "bloque", "--root", str(root),
               "--id", bloque["id"], "--intento", str(intento), "--worker", str(worker),
               "--plan-sha256", plan_sha, "--padre", str(os.getpid() if padre is None else padre)]
    if not verificar_codigo:
        comando.append("--sin-verificar-codigo")
    popen = subprocess.Popen(comando, cwd=CODIGO, env=entorno_hijo, stdout=log, stderr=subprocess.STDOUT,
                             **_ocultar())
    return _Proceso(popen, log)


# Carpetas de intento de un bloque: las no publicadas (intento-N) y las apartadas por `invalidar` (I5) o por estar
# dañadas al publicarse o al reanudar (R13). El intento publicado se renombra a final/ y su número queda en READY.json.
_PATRON_INTENTO = re.compile(r"(?:invalidado-|danado-)?intento-(\d+)")


def _numero_intento(nombre):
    coincidencia = _PATRON_INTENTO.fullmatch(str(nombre or ""))
    return int(coincidencia.group(1)) if coincidencia else None


def _siguiente_intento(root, bloque):
    """Número del próximo intento: uno más que el mayor de intento-N, invalidado-intento-N y danado-intento-N."""
    carpeta = Path(root) / "bloques" / bloque["id"]
    numeros = [_numero_intento(p.name) for p in carpeta.iterdir()] if carpeta.is_dir() else []
    return max((n for n in numeros if n is not None), default=0) + 1


def _anotar(ruta, registro, segundos=None):
    """R4: agrega una línea JSON a un registro (errores.jsonl o sesiones.jsonl) y la lleva a disco. Si el archivo está
    bloqueado reintenta durante ESPERA_REGISTRO_S y, si no puede, escribe la línea completa en stderr (el orquestador la
    guarda en su registro) sin detener la campaña. Devuelve True si la escribió."""
    linea = _volcar(registro)

    def agregar():
        with Path(ruta).open("a", encoding="utf-8") as archivo:
            archivo.write(linea + "\n")
            archivo.flush()
            os.fsync(archivo.fileno())

    try:
        _con_reintento(agregar, ESPERA_REGISTRO_S if segundos is None else segundos)
        return True
    except OSError as error:
        print(f"AVISO: no se pudo escribir {Path(ruta).name} ({error}); la línea era: {linea}", file=sys.stderr,
              flush=True)
        return False


def _leer_jsonl_tolerante(ruta):
    """(filas, líneas ilegibles) de un registro JSONL: una línea cortada por una interrupción no impide leer el resto."""
    try:
        texto = Path(ruta).read_text(encoding="utf-8", errors="replace") if Path(ruta).is_file() else ""
    except OSError:
        return [], 0
    filas, ilegibles = [], 0
    for linea in texto.splitlines():
        if not linea.strip():
            continue
        try:
            valor = json.loads(linea)
        except ValueError:
            ilegibles += 1
            continue
        if isinstance(valor, dict):
            filas.append(valor)
        else:
            ilegibles += 1
    return filas, ilegibles


def _intento_del_recibo(final):
    try:
        return _numero_intento(leer_json(final / "READY.json").get("intento"))
    except (OSError, ValueError, AttributeError):
        return None


def _recibo_ajeno(final, plan_sha, bloque):
    """Si el recibo legible de un final/ es de otro plan o de otro bloque, el motivo; si no, None. Eso no es un daño del
    disco sino un plan que cambió después de publicar el bloque: ``ejecutar`` se detiene sin apartar nada."""
    try:
        recibo = leer_json(final / "READY.json")
    except (OSError, ValueError):
        return None
    if not isinstance(recibo, dict):
        return None
    if recibo.get("plan_sha256") != plan_sha:
        return "el recibo es de otro plan"
    if recibo.get("bloque") != bloque:
        return "el recibo es de otro bloque"
    return None


def _apartar_danado(root, bloque, problemas):
    """R13: mueve un final/ dañado o sin recibo a danado-intento-N/ (N, el intento publicado según su recibo), con
    DANADO.json, y lo anota en errores.jsonl. El bloque queda pendiente: se repite completo, con su semilla y su orden,
    en un intento nuevo. Nada se borra."""
    final = _final(root, bloque)
    numero = _intento_del_recibo(final)
    if numero is None or (final.parent / f"danado-intento-{numero}").exists():
        numero = _siguiente_intento(root, bloque)
    destino = final.parent / f"danado-intento-{numero}"
    _con_reintento(lambda: os.rename(final, destino))
    registro = {"bloque": bloque["id"], "tipo": "danado", "intento": numero, "carpeta": destino.name,
                "tiempo_utc": ahora(), "motivo": "; ".join(problemas)[:4000]}
    try:
        escribir_json(destino / "DANADO.json", {"motivo": registro["motivo"], "problemas": list(problemas),
                                                "tiempo_utc": registro["tiempo_utc"]})
    except OSError as error:
        print(f"AVISO: no se pudo escribir {destino / 'DANADO.json'}: {error}", file=sys.stderr, flush=True)
    _anotar(Path(root) / "errores.jsonl", registro)
    print(f"AVISO: bloque publicado dañado, apartado en {destino.name} y pendiente de repetir: {bloque['id']} "
          f"({registro['motivo'][:300]})", file=sys.stderr, flush=True)
    return registro


def invalidar(root, id_bloque, motivo):
    """I5: aparta un bloque publicado, con su motivo, para que ``ejecutar`` lo repita completo con la misma semilla y el
    mismo orden de brazos, en un intento nuevo.

    Exige el candado de escritor único (no corre con un controlador activo) y un bloque publicado. Mueve final/ a
    invalidado-intento-N/ (N, el intento publicado), escribe ahí INVALIDADO.json {motivo, tiempo_utc, recibo} y agrega a
    errores.jsonl {"bloque", "tipo": "invalidado", "motivo", "tiempo_utc"}. Después, ``estado`` lo cuenta como
    pendiente, y ni ``verificar`` ni los análisis lo leen: solo leen final/. Nada se borra."""
    root = Path(root).resolve()
    motivo = str(motivo or "").strip()
    if not motivo:
        raise ValueError("invalidar exige un motivo")
    with single_writer(root):
        plan, _ = leer_plan(root)
        bloque = _bloque_por_id(plan, id_bloque)
        final = _final(root, bloque)
        if not (final / "READY.json").is_file():
            raise ValueError(f"el bloque {id_bloque} no está publicado")
        recibo = leer_json(final / "READY.json")
        numero = _numero_intento(recibo.get("intento"))
        if numero is None:
            raise ValueError(f"el recibo del bloque {id_bloque} no nombra su intento: {recibo.get('intento')!r}")
        destino = final.parent / f"invalidado-intento-{numero}"
        if destino.exists():
            raise FileExistsError(f"ya existe {destino}")
        tiempo = ahora()
        _con_reintento(lambda: os.rename(final, destino))
        escribir_json(destino / "INVALIDADO.json", {"motivo": motivo, "tiempo_utc": tiempo, "recibo": recibo})
        _anotar(root / "errores.jsonl", {"bloque": id_bloque, "tipo": "invalidado", "motivo": motivo,
                                         "tiempo_utc": tiempo, "intento": numero, "carpeta": destino.name})
    return {"bloque": id_bloque, "carpeta": str(destino), "intento": numero, "motivo": motivo, "tiempo_utc": tiempo}


def _cola_log(root, bloque, intento, maximo=2000):
    log = Path(root) / "logs" / f"{bloque['id']}-intento-{intento}.log"
    try:
        return log.read_text(encoding="utf-8", errors="replace")[-maximo:]
    except OSError:
        return ""


def plazo_bloque(plan, bloque):
    """Segundos que puede tardar un bloque: brazos x presupuesto x 1,5 + 60."""
    return len(bloque["brazos"]) * float(plan.get("presupuesto_s") or 20) * FACTOR_PLAZO + HOLGURA_BLOQUE_S


def _escribir_pid(root, worker, proceso, bloque, intento):
    pid = getattr(proceso, "pid", None)
    if pid is None:
        return
    carpeta = Path(root) / "pids"
    carpeta.mkdir(exist_ok=True)
    escribir_json(carpeta / f"worker-{worker}.json", {
        "pid": pid, "bloque": bloque["id"], "intento": intento, "controlador": os.getpid(), "tiempo_utc": ahora()})


def _borrar_pid(root, worker):
    (Path(root) / "pids" / f"worker-{worker}.json").unlink(missing_ok=True)


# R2: un proceso creado más de esto después de escribirse su archivo de PID no es el trabajador que lo escribió (el
# controlador escribe el archivo después de crear el proceso).
MARGEN_REUSO_PID_S = 2.0


def _instante(texto):
    """datetime con zona de un texto ISO 8601, o None si falta, no se entiende o no trae zona."""
    try:
        valor = datetime.fromisoformat(str(texto))
    except (TypeError, ValueError):
        return None
    return valor if valor.tzinfo is not None else None


def _motivo_pid_obsoleto(dato, arranque, creacion=None):
    """R2: por qué un archivo de PID no es de un trabajador de este arranque del sistema, o None si puede serlo.

    Es obsoleto si se escribió antes del arranque (``arranque``, ISO 8601 o None si se desconoce) o si su PID es ahora
    de un proceso creado después que el archivo (PID reutilizado; también cubre un apagado con inicio rápido de Windows,
    que no reinicia el contador de arranque). Sin hora legible se trata como hoy."""
    escrito = _instante(dato.get("tiempo_utc"))
    if escrito is None:
        return None
    inicio = _instante(arranque)
    if inicio is not None and escrito < inicio:
        return f"escrito antes del arranque del sistema ({arranque})"
    creado = _instante((creacion or creacion_proceso_utc)(dato.get("pid")))
    if creado is not None and creado > escrito + timedelta(seconds=MARGEN_REUSO_PID_S):
        return f"PID reutilizado: su proceso actual se creó después ({creado.isoformat()})"
    return None


def _huerfanos_vivos(root, obsoletos=None):
    """Trabajadores vivos de un controlador anterior. Borra los archivos de PID ilegibles, los de procesos que ya no
    existen y los obsoletos (R2), que se agregan a ``obsoletos`` sin tocar sus procesos."""
    vivos = []
    arranque = arranque_sistema_utc()
    for ruta in sorted((Path(root) / "pids").glob("worker-*.json")) if (Path(root) / "pids").is_dir() else []:
        try:
            dato = leer_json(ruta)
        except (OSError, ValueError):
            ruta.unlink(missing_ok=True)
            continue
        motivo = _motivo_pid_obsoleto(dato, arranque)
        if motivo is not None:
            ruta.unlink(missing_ok=True)
            if obsoletos is not None:
                obsoletos.append({"archivo": ruta.name, "pid": dato.get("pid"), "bloque": dato.get("bloque"),
                                  "tiempo_utc": dato.get("tiempo_utc"), "motivo": motivo})
            continue
        if dato.get("pid") != os.getpid() and proceso_vivo(dato.get("pid")):
            vivos.append((ruta, dato))
        else:
            ruta.unlink(missing_ok=True)
    return vivos


def _resolver_huerfanos(root, terminar):
    """Se niega a seguir con trabajadores vivos de un controlador anterior o, con ``terminar``, los termina. Devuelve
    los archivos de PID obsoletos que borró sin terminar ningún proceso (R2)."""
    obsoletos = []
    vivos = _huerfanos_vivos(root, obsoletos)
    if obsoletos:
        print("AVISO: se borran archivos de PID obsoletos sin terminar sus procesos: "
              + "; ".join(f"{o['archivo']} (pid {o['pid']}, {o['motivo']})" for o in obsoletos),
              file=sys.stderr, flush=True)
    if not vivos:
        return obsoletos
    lista = ", ".join(f"pid {d['pid']} (bloque {d.get('bloque')})" for _, d in vivos)
    if not terminar:
        raise RuntimeError(
            f"hay trabajadores vivos de un controlador anterior: {lista}. Contaminarían los tiempos. "
            "Termínelos o vuelva a ejecutar con --terminar-huerfanos")
    print(f"AVISO: se terminan los trabajadores huérfanos de un controlador anterior: {lista}", file=sys.stderr, flush=True)
    for ruta, dato in vivos:
        matar_arbol(dato["pid"])
    limite = time.monotonic() + 15
    while time.monotonic() < limite and any(proceso_vivo(d["pid"]) for _, d in vivos):
        time.sleep(0.1)
    sigue = [d["pid"] for _, d in vivos if proceso_vivo(d["pid"])]
    if sigue:
        raise RuntimeError(f"no se pudo terminar a los trabajadores huérfanos: {sigue}")
    for ruta, _ in vivos:
        ruta.unlink(missing_ok=True)
    return obsoletos


def ejecutar(root, *, lanzador=lanzar_subproceso, verificar_codigo=True, sondeo_s=0.5, terminar_huerfanos=False,
             energia=None):
    """Corre los bloques pendientes con hasta ``workers`` subprocesos; retoma lo ya publicado.

    Auditoría previa a G2:

    - R13: al reanudar, un final/ dañado o sin recibo se aparta en danado-intento-N/ y su bloque se repite; si un bloque
      queda dañado al publicarse, se aparta igual y se reintenta como cualquier fallo.
    - I5: antes de lanzar bloques nuevos lee la corriente (``energia``, por defecto ``estado_energia``). Con ``ac`` = 0 no
      lanza ninguno y espera, sin contarlo como fallo: ESTADO.json dice ``esperando_corriente`` y errores.jsonl recibe una
      línea por episodio. Los bloques que ya corren siguen; las condiciones de cada fila dicen si los afectó.
    - R4: sesiones.jsonl recibe una línea al empezar y otra al terminar o al interrumpirse (pid, horas, bloques
      publicados al empezar y al terminar, estado), y un registro bloqueado no detiene la campaña (``_anotar``)."""
    root = Path(root).resolve()
    energia = energia or estado_energia
    if lanzador is lanzar_subproceso and not verificar_codigo:
        lanzador = partial(lanzar_subproceso, verificar_codigo=False)
    with single_writer(root):
        plan, plan_sha = leer_plan(root)
        problemas = _comparar_hashes(plan["hashes"]["datos"])
        if verificar_codigo:
            problemas += _comparar_hashes(plan["hashes"]["codigo"])
        if problemas:
            raise ValueError("el plan congelado no coincide con los archivos: " + "; ".join(problemas[:5]))
        for nombre in ("bloques", "logs"):
            (root / nombre).mkdir(exist_ok=True)
        obsoletos = _resolver_huerfanos(root, terminar_huerfanos) or []
        pendientes, publicados, corridas, apartados = deque(), 0, 0, []
        for bloque in plan["bloques"]:
            final = _final(root, bloque)
            if final.exists():
                if (final / "READY.json").is_file():
                    ajeno = _recibo_ajeno(final, plan_sha, bloque)
                    if ajeno is not None:
                        raise ValueError(f"bloque publicado con un plan distinto: {bloque['id']}: {ajeno}. El plan "
                                         "cambió después de publicarlo; no se aparta ni se repite nada")
                    dano = verificar_bloque(root, plan, plan_sha, bloque, profundo=False)
                else:
                    dano = ["final/ sin READY.json"]
                if not dano:
                    publicados += 1
                    corridas += len(bloque["brazos"])
                    continue
                apartados.append(_apartar_danado(root, bloque, dano)["carpeta"])
            pendientes.append(bloque)
        sesion = {"pid": os.getpid(), "inicio_utc": ahora(), "plan_sha256": plan_sha, "hostname": socket.gethostname(),
                  "bloques_total": len(plan["bloques"]), "bloques_publicados_inicio": publicados,
                  "pids_obsoletos": obsoletos, "danados_apartados": list(apartados)}
        _anotar(root / "sesiones.jsonl", {"evento": "inicio", **sesion})
        estado = {"estado": "ejecutando", "inicio_utc": sesion["inicio_utc"], "pid": os.getpid(),
                  "plan_sha256": plan_sha, "bloques_total": len(plan["bloques"]), "bloques_publicados": publicados,
                  "bloques_fallidos": [], "episodios_sin_corriente": []}

        def guardar():
            estado.update(actualizado_utc=ahora(), activos=[
                {"bloque": b["id"], "intento": i, "worker": w} for w, (b, i, _, _) in sorted(activos.items())])
            try:
                escribir_json(root / "ESTADO.json", estado)
            except OSError as error:
                print(f"aviso: no se pudo escribir ESTADO.json: {error}", file=sys.stderr, flush=True)

        activos, libres = {}, list(range(plan["workers"]))
        fallos, fallidos, lanzados = Counter(), [], 0
        episodio, error = None, None
        try:
            guardar()
            while pendientes or activos:
                sin_corriente = False
                if pendientes and libres:
                    lectura = energia()
                    sin_corriente = lectura is not None and lectura.get("ac") == 0
                    if sin_corriente and episodio is None:
                        episodio = {"inicio_utc": ahora(), "fin_utc": None, "bateria_pct": lectura.get("bateria_pct")}
                        estado["episodios_sin_corriente"].append(episodio)
                        estado.update(estado="esperando_corriente")
                        _anotar(root / "errores.jsonl", {
                            "tipo": "esperando_corriente", "tiempo_utc": episodio["inicio_utc"],
                            "bateria_pct": episodio["bateria_pct"], "pendientes": len(pendientes),
                            "activos": [b["id"] for b, _, _, _ in activos.values()]})
                        print(f"AVISO: sin corriente desde {episodio['inicio_utc']}; no se lanzan bloques nuevos "
                              "hasta que vuelva", file=sys.stderr, flush=True)
                        guardar()
                    elif not sin_corriente and episodio is not None:
                        episodio["fin_utc"] = ahora()
                        episodio = None
                        estado.update(estado="ejecutando")
                        print("AVISO: volvió la corriente; se retoma el lanzamiento de bloques", file=sys.stderr,
                              flush=True)
                        guardar()
                while not sin_corriente and pendientes and libres:
                    if sha_archivo(_ruta_plan(root)) != plan_sha:
                        raise ValueError("el plan cambió durante la campaña")
                    bloque, worker = pendientes.popleft(), libres.pop(0)
                    intento = _siguiente_intento(root, bloque)
                    (root / "bloques" / bloque["id"]).mkdir(parents=True, exist_ok=True)
                    proceso = lanzador(root, plan_sha, bloque, intento, worker)
                    activos[worker] = (bloque, intento, proceso, time.monotonic())
                    _escribir_pid(root, worker, proceso, bloque, intento)
                    lanzados += 1
                    guardar()
                time.sleep(sondeo_s)
                for worker in sorted(activos):
                    bloque, intento, proceso, inicio = activos[worker]
                    codigo = proceso.poll()
                    vencido = False
                    if codigo is None:
                        plazo = plazo_bloque(plan, bloque)
                        if time.monotonic() - inicio <= plazo:
                            continue
                        vencido = True
                        proceso.terminar()
                        codigo = proceso.poll()
                        codigo = -9 if codigo is None else codigo
                    del activos[worker]
                    libres = sorted([*libres, worker])
                    _borrar_pid(root, worker)
                    final = _final(root, bloque)
                    publicado = (final / "READY.json").is_file()
                    dano = verificar_bloque(root, plan, plan_sha, bloque, profundo=False) if publicado else []
                    if publicado and not dano:
                        publicados += 1
                        corridas += len(bloque["brazos"])
                        estado.update(bloques_publicados=publicados)
                        print(f"BLOQUE PUBLICADO {publicados}/{len(plan['bloques'])}: {bloque['id']}", flush=True)
                    else:
                        if dano or final.exists():
                            # R13: publicado pero dañado, o final/ sin recibo; se aparta para poder repetirlo.
                            apartados.append(_apartar_danado(root, bloque, dano or ["final/ sin READY.json"])["carpeta"])
                        if vencido:
                            mensaje = f"plazo excedido ({plazo:.0f} s): se terminó el proceso"
                        else:
                            mensaje = "; ".join(dano) if dano else (
                                "terminó sin publicar" if codigo == 0 else _cola_log(root, bloque, intento))
                        _anotar(root / "errores.jsonl", {"bloque": bloque["id"], "tipo": "fallo", "intento": intento,
                                                         "codigo": codigo, "tiempo_utc": ahora(), "mensaje": mensaje})
                        fallos[bloque["id"]] += 1
                        if fallos[bloque["id"]] <= REINTENTOS:
                            pendientes.append(bloque)
                        else:
                            fallidos.append(bloque["id"])
                            estado.update(bloques_fallidos=list(fallidos))
                    guardar()
        except BaseException as excepcion:
            error = f"{type(excepcion).__name__}: {excepcion}"
            raise
        finally:
            for worker, (bloque, intento, proceso, _) in list(activos.items()):
                if hasattr(proceso, "terminar"):
                    try:
                        proceso.terminar()
                    except OSError as fallo:
                        print(f"aviso: no se pudo terminar el proceso del bloque {bloque['id']}: {fallo}",
                              file=sys.stderr, flush=True)
                _borrar_pid(root, worker)
            interrumpida = error is not None or bool(activos)
            activos.clear()
            if episodio is not None:
                episodio["fin_utc"] = ahora()
            if interrumpida:
                final_estado = "interrumpida"
            else:
                final_estado = "completa" if not fallidos and publicados == len(plan["bloques"]) else "con_errores"
            estado.update(estado=final_estado, fin_utc=ahora(), bloques_publicados=publicados)
            guardar()
            _anotar(root / "sesiones.jsonl", {
                "evento": "fin", **sesion, "fin_utc": estado["fin_utc"], "bloques_publicados_fin": publicados,
                "estado": final_estado, "lanzados": lanzados, "fallidos": list(fallidos),
                "danados_apartados": list(apartados), "episodios_sin_corriente": estado["episodios_sin_corriente"],
                "error": error})
        return {"lanzados": lanzados, "publicados": publicados, "total": len(plan["bloques"]),
                "fallidos": fallidos, "corridas": corridas, "danados_apartados": apartados,
                "episodios_sin_corriente": len(estado["episodios_sin_corriente"])}


# ---------------------------------------------------------------------------
# Calibración del paralelismo
# ---------------------------------------------------------------------------

REGLA_P = "monotona_media_10pct"


def elegir_p(niveles, umbral=UMBRAL_PERDIDA):
    """Mayor P tal que todo P' <= P tiene pérdida media de iteraciones por segundo <= umbral."""
    elegido = 1
    for nivel in sorted(niveles, key=lambda n: n["P"]):
        if nivel["perdida_media"] > umbral + 1e-12:
            break
        elegido = nivel["P"]
    return elegido


def _procesadores_logicos():
    return os.cpu_count() or 1


def _ejecutor_subprocesos(root, limite_barrera_s=300, energia=None, tiempos=None):
    """Ejecutor real de ``calibrar``: una ronda de procesos ``calibrar-proceso`` que miden a la vez, sincronizados por
    una barrera. Devuelve {"procesos": [lo que imprime cada uno], "ocupacion_sistema", "ac_inicio", "ac_fin",
    "inicio_utc", "fin_utc"}: la corriente y la ocupación del sistema se leen al soltar la barrera y cuando terminó el
    último proceso (I6)."""
    energia = energia or estado_energia
    tiempos = tiempos or tiempos_sistema

    def ejecutor(indices, segundos):
        trabajo = Path(root) / "calibracion_tmp" / uuid4().hex[:8]
        trabajo.mkdir(parents=True)
        entorno_hijo = _preparar_env_java(_env_un_hilo(dict(os.environ)))
        entorno_hijo.update(PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
        ir = trabajo / "ir"
        procesos = []
        for orden, indice in enumerate(indices):
            comando = [sys.executable, str(CODIGO / "campana_v3.py"), "calibrar-proceso", "--root", str(root),
                       "--indice", str(indice), "--segundos", str(segundos),
                       "--listo", str(trabajo / f"listo-{orden}"), "--ir", str(ir)]
            procesos.append(subprocess.Popen(comando, cwd=CODIGO, env=entorno_hijo, stdout=subprocess.PIPE,
                                             stderr=subprocess.PIPE, text=True, encoding="utf-8", **_ocultar()))
        limite = time.monotonic() + limite_barrera_s
        while time.monotonic() < limite and not all(
                (trabajo / f"listo-{o}").exists() or p.poll() is not None for o, p in enumerate(procesos)):
            time.sleep(0.05)
        if not all((trabajo / f"listo-{o}").exists() for o in range(len(procesos))):
            for proceso in procesos:
                proceso.kill()
                proceso.communicate()
            shutil.rmtree(trabajo, ignore_errors=True)
            raise RuntimeError(f"la barrera de calibración venció o un proceso murió antes de sincronizar "
                               f"({limite_barrera_s} s)")
        lectura_inicio, t0, inicio_utc = energia(), tiempos(), ahora()
        ir.write_text("go", encoding="utf-8")
        salidas = [proceso.communicate() for proceso in procesos]   # espera a todos antes de mirar errores
        t1, fin_utc, lectura_fin = tiempos(), ahora(), energia()
        for proceso, (_, error) in zip(procesos, salidas):
            if proceso.returncode:
                raise RuntimeError("falló un proceso de calibración: " + error[-1000:])
        medidos = [json.loads(salida.strip().splitlines()[-1]) for salida, _ in salidas]
        shutil.rmtree(trabajo, ignore_errors=True)
        return {"procesos": medidos, "ocupacion_sistema": ocupacion_entre(t0, t1),
                "ac_inicio": None if lectura_inicio is None else lectura_inicio.get("ac"),
                "ac_fin": None if lectura_fin is None else lectura_fin.get("ac"),
                "inicio_utc": inicio_utc, "fin_utc": fin_utc}
    return ejecutor


def _archivar_calibracion(root):
    """I6: si ya hay un calibracion.json, lo renombra a calibracion-<utc>.json. Nunca se borra un intento."""
    actual = Path(root) / "calibracion.json"
    if not actual.exists():
        return None
    sello = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    destino, k = Path(root) / f"calibracion-{sello}.json", 1
    while destino.exists():
        k += 1
        destino = Path(root) / f"calibracion-{sello}-{k}.json"
    _con_reintento(lambda: os.rename(actual, destino))
    return destino.name


def calibrar(root, max_workers=TOPE_P, segundos=10, ejecutor=None, n_instancias=6):
    """Calibración del paralelismo con HGS-def en hasta 6 instancias del plan (I6 y R14 de la auditoría previa a G2).

    - Línea base: cada instancia sola (P = 1).
    - Cada P de 2 a ``max_workers`` (como mucho TOPE_P = 5, R14) cubre las instancias en ceil(n / P) rondas de P
      procesos simultáneos: las ranuras recorren las instancias en orden y vuelven a empezar. La razón de cada proceso
      usa la base de su instancia; la pérdida de P es 1 − la razón media de todos sus procesos.
    - Al final se repite la línea base, y ``coherencia`` = mediana de |base_final / base_inicial − 1|.
    - ``coherente`` exige coherencia <= UMBRAL_COHERENCIA_CAL, ac = 1 al principio y al final de cada ronda y ninguna
      ronda con ocupación del sistema mayor que (P + MARGEN_OCUPACION_PROCESADORES) / procesadores lógicos; una
      lectura que falta tampoco es coherente. ``motivos_incoherencia`` dice por qué.
    - Se registran, por proceso, instancia, iteraciones, segundos, CPU y horas; por ronda, ocupación y corriente.
    - P se elige con la misma regla monótona (``elegir_p``), sea o no coherente: archivar y repetir una calibración
      incoherente, o abortar con calibracion_incoherente, lo decide el orquestador.
    - Si ya existe calibracion.json se archiva como calibracion-<utc>.json antes de escribir el nuevo."""
    root = Path(root).resolve()
    plan, plan_sha = leer_plan(root)
    ejecutor = ejecutor or _ejecutor_subprocesos(root)
    solicitado = int(max_workers)
    tope = min(solicitado, TOPE_P)
    if tope < solicitado:
        print(f"AVISO: calibrar mide hasta P = {tope} (tope R14); se pidió hasta {solicitado}", file=sys.stderr,
              flush=True)
    inicio_utc = ahora()
    total = len(plan["instancias"])
    cuantas = min(n_instancias, total)
    elegidas = sorted({i * total // cuantas for i in range(cuantas)})
    nombres = [_nombre(plan["instancias"][i]) for i in elegidas]
    procesadores = _procesadores_logicos()
    rondas = []

    def ronda(indices, p):
        medida = ejecutor(list(indices), segundos)
        procesos = [dict(proceso) for proceso in medida["procesos"]]
        if len(procesos) != len(indices):
            raise RuntimeError(f"la ronda de P = {p} devolvió {len(procesos)} procesos en lugar de {len(indices)}")
        registro = {"numero": len(rondas), "P": p, "indices": list(indices), "procesos": procesos,
                    "ocupacion_sistema": medida.get("ocupacion_sistema"), "ac_inicio": medida.get("ac_inicio"),
                    "ac_fin": medida.get("ac_fin"), "inicio_utc": medida.get("inicio_utc"),
                    "fin_utc": medida.get("fin_utc"),
                    "umbral_ocupacion": (p + MARGEN_OCUPACION_PROCESADORES) / procesadores}
        rondas.append(registro)
        return registro

    def pasada_base():
        registros = [ronda([i], 1) for i in elegidas]
        return registros, {i: float(r["procesos"][0]["ips"]) for i, r in zip(elegidas, registros)}

    rondas_base, base = pasada_base()
    niveles = [{"P": 1, "indices": list(elegidas), "ips": [base[i] for i in elegidas], "rondas": rondas_base,
                "razon_media": 1.0, "perdida_media": 0.0, "perdida_max": 0.0}]
    for p in range(2, tope + 1):
        n_rondas = math.ceil(len(elegidas) / p)
        ranuras = [elegidas[k % len(elegidas)] for k in range(p * n_rondas)]
        rondas_p = [ronda(ranuras[r * p:(r + 1) * p], p) for r in range(n_rondas)]
        ips = [float(proceso["ips"]) for r in rondas_p for proceso in r["procesos"]]
        razones = [valor / base[i] for valor, i in zip(ips, ranuras)]
        media = sum(razones) / len(razones)
        niveles.append({"P": p, "indices": ranuras, "ips": ips, "razones": razones, "rondas": rondas_p,
                        "razon_media": media, "perdida_media": 1 - media, "perdida_max": 1 - min(razones)})
    rondas_final, base_final = pasada_base()
    diferencias = [abs(base_final[i] / base[i] - 1) for i in elegidas]
    coherencia = statistics.median(diferencias)
    motivos = []
    if not coherencia <= UMBRAL_COHERENCIA_CAL + 1e-12:
        motivos.append(f"la línea base final difiere de la inicial: mediana {coherencia:.4f} > {UMBRAL_COHERENCIA_CAL}")
    for r in rondas:
        if r["ac_inicio"] != 1 or r["ac_fin"] != 1:
            motivos.append(f"ronda {r['numero']} (P = {r['P']}): corriente ac_inicio = {r['ac_inicio']}, "
                           f"ac_fin = {r['ac_fin']}")
        if r["ocupacion_sistema"] is None or r["ocupacion_sistema"] > r["umbral_ocupacion"] + 1e-12:
            motivos.append(f"ronda {r['numero']} (P = {r['P']}): ocupación del sistema {r['ocupacion_sistema']} "
                           f"(máximo {r['umbral_ocupacion']:.4f})")
    _archivar_calibracion(root)
    archivadas = sorted(p.name for p in root.glob("calibracion-*.json"))
    resultado = {"plan_sha256": plan_sha, "inicio_utc": inicio_utc, "tiempo_utc": ahora(), "segundos": segundos,
                 "instancias": nombres, "indices_plan": elegidas, "brazo": "hgs",
                 "ips_base_P1": [base[i] for i in elegidas], "ips_base_final": [base_final[i] for i in elegidas],
                 "diferencias_base": diferencias, "niveles": niveles,
                 "base_final": {"P": 1, "indices": list(elegidas), "ips": [base_final[i] for i in elegidas],
                                "rondas": rondas_final},
                 "coherencia": coherencia, "coherente": not motivos, "motivos_incoherencia": motivos,
                 "umbral_coherencia": UMBRAL_COHERENCIA_CAL,
                 "margen_ocupacion_procesadores": MARGEN_OCUPACION_PROCESADORES,
                 "procesadores_logicos": procesadores,
                 "umbral_perdida": UMBRAL_PERDIDA,
                 "regla": REGLA_P,
                 "descripcion_regla": "mayor P tal que todo P' <= P pierde <= 10 % de iteraciones por segundo (media) frente a P = 1",
                 "P_elegido": elegir_p(niveles),
                 "max_workers_solicitado": solicitado, "tope_P": TOPE_P, "max_workers": tope,
                 "umbrales_d3": umbrales_d3(), "intento": len(archivadas) + 1, "archivadas": archivadas}
    escribir_json(root / "calibracion.json", resultado)
    return resultado


def proceso_calibracion(root, indice, segundos, listo, ir):
    """Un proceso de calibración: calienta, avisa, espera la señal común y mide HGS-def."""
    for clave in HILOS_ENV:
        os.environ[clave] = "1"
    import tomli
    from threadpoolctl import threadpool_limits
    import piloto
    root = Path(root)
    plan, _ = leer_plan(root)
    spec = plan["instancias"][indice]
    nombre = _nombre(spec)
    config = tomli.loads(piloto.CONFIG.read_text(encoding="utf-8"))
    with threadpool_limits(limits=1):
        instancia = cargar_instancia(plan["banco"], _ref_instancia(plan["banco"], spec))
        manifiesto = leer_json(piloto.DATA / "procedencia.json")
        hashes = {r["file"]: r["sha256"] for r in manifiesto["archivos"]}
        tibia = piloto.load_instance("A-n32-k5", hashes)
        calentar = _argumentos_corrida(plan, traza=False)
        calentar.seconds, calentar.iterations = None, 3
        piloto.run_case(tibia, "hgs", 0, calentar, config)
        Path(listo).write_text("listo", encoding="utf-8")
        limite = time.monotonic() + 600
        while not Path(ir).exists() and time.monotonic() < limite:
            time.sleep(0.02)
        medida = _argumentos_corrida(plan, traza=False)
        medida.seconds, medida.iterations = segundos, None
        inicio_utc, cpu = ahora(), time.process_time()
        fila = piloto.run_case(instancia, "hgs", plan["replicas"][nombre][0], medida, config)
        cpu_s, fin_utc = time.process_time() - cpu, ahora()
    print(json.dumps({"instancia": nombre, "iteraciones": fila["iteraciones"], "segundos": fila["segundos"],
                      "ips": fila["iteraciones"] / fila["segundos"], "cpu_s": cpu_s, "inicio_utc": inicio_utc,
                      "fin_utc": fin_utc}), flush=True)


# ---------------------------------------------------------------------------
# Estado y exportación
# ---------------------------------------------------------------------------

def estado(root):
    """Avance de la campaña. Un bloque invalidado o apartado por dañado cuenta como pendiente. ``errores_registrados``
    cuenta los intentos fallidos por bloque; las invalidaciones, los bloques dañados y los episodios sin corriente se
    cuentan aparte. Los registros se leen tolerando una línea cortada por una interrupción."""
    root = Path(root).resolve()
    plan, plan_sha = leer_plan(root)
    publicados, duraciones, corridas, en_curso, inyecciones = 0, [], 0, [], []
    invalidados, danados, reintentados = Counter(), Counter(), {}
    for bloque in plan["bloques"]:
        carpeta = root / "bloques" / bloque["id"]
        marca = _final(root, bloque) / "READY.json"
        if marca.is_file():
            publicados += 1
            corridas += len(bloque["brazos"])
            try:
                datos = leer_json(_final(root, bloque) / "bloque.json")
                duraciones.append(datos["segundos_totales"])
                if datos.get("inyeccion_acs"):
                    inyecciones.append((bloque["estrato"], datos["inyeccion_acs"]))
                if int(datos.get("intento") or 1) > 1:
                    reintentados[bloque["id"]] = int(datos["intento"])
            except (OSError, ValueError, KeyError, TypeError):
                pass
        elif any(carpeta.glob("intento-*")):
            en_curso.append(bloque["id"])
        for sub in (carpeta.iterdir() if carpeta.is_dir() else ()):
            if sub.name.startswith("invalidado-intento-"):
                invalidados[bloque["id"]] += 1
            elif sub.name.startswith("danado-intento-"):
                danados[bloque["id"]] += 1
    errores, episodios = Counter(), 0
    filas_errores, ilegibles_errores = _leer_jsonl_tolerante(root / "errores.jsonl")
    for fila in filas_errores:
        tipo = fila.get("tipo", "fallo")   # las líneas anteriores a la auditoría no tienen tipo: son fallos
        if tipo == "fallo" and fila.get("bloque") is not None:
            errores[fila["bloque"]] += 1
        elif tipo == "esperando_corriente":
            episodios += 1
    sesiones, ilegibles_sesiones = _leer_jsonl_tolerante(root / "sesiones.jsonl")
    medio = sum(duraciones) / len(duraciones) if duraciones else None
    restantes = len(plan["bloques"]) - publicados
    resultado = {
        "banco": plan["banco"], "plan_sha256": plan_sha, "bloques_total": len(plan["bloques"]),
        "bloques_publicados": publicados, "bloques_pendientes": restantes,
        "corridas_publicadas": corridas,
        "corridas_previstas": sum(len(b["brazos"]) for b in plan["bloques"]),
        "con_intentos_sin_publicar": en_curso, "errores_registrados": dict(errores),
        "bloques_invalidados": dict(invalidados), "bloques_danados": dict(danados),
        "publicados_tras_reintento": reintentados, "episodios_sin_corriente": episodios,
        "sesiones": sum(1 for s in sesiones if s.get("evento") == "inicio"),
        "lineas_ilegibles": {nombre: n for nombre, n in (("errores.jsonl", ilegibles_errores),
                                                         ("sesiones.jsonl", ilegibles_sesiones)) if n},
        "inyeccion_acs": agregar_inyeccion(inyecciones),
        "segundos_medios_por_bloque": medio,
        "segundos_restantes_estimados": medio * restantes / plan["workers"] if medio else None,
    }
    if (root / "ESTADO.json").is_file():
        try:
            resultado["controlador"] = leer_json(root / "ESTADO.json")
        except (OSError, ValueError):
            resultado["controlador"] = None
    return resultado


# R4: registros de la campaña que el ZIP custodia si existen, además del plan y de la verificación de la exportación.
REGISTROS_EXPORTADOS = (VERIFICACION, "CONFIG_V3.json", "calibracion.json", "errores.jsonl", "sesiones.jsonl",
                        "ESTADO.json")


def _archivos_exportacion(root, plan):
    """Plan, verificaciones, registros, calibraciones (también las archivadas), logs/, bloques publicados, intentos no
    publicados, invalidados y dañados de cada bloque del plan, y analisis/ si existe."""
    archivos = [root / "PLAN_V3.json", root / VERIFICACION_EXPORTACION]
    archivos += [root / nombre for nombre in REGISTROS_EXPORTADOS if (root / nombre).is_file()]
    archivos += sorted(p for p in root.glob("calibracion-*.json") if p.is_file())
    if (root / "logs").is_dir():
        archivos += sorted(p for p in (root / "logs").rglob("*") if p.is_file())
    for bloque in plan["bloques"]:
        carpeta = root / "bloques" / bloque["id"]
        final = carpeta / "final"
        if (final / "READY.json").is_file():
            archivos += sorted(p for p in final.iterdir() if p.is_file())
        for intento in sorted(p for p in carpeta.iterdir() if p.is_dir() and _numero_intento(p.name) is not None) \
                if carpeta.is_dir() else ():
            archivos += sorted(p for p in intento.rglob("*") if p.is_file())
    analisis = root / "analisis"
    if analisis.is_dir():
        archivos += sorted(p for p in analisis.rglob("*") if p.is_file())
    return list(dict.fromkeys(archivos))


def exportar(root, parcial=False):
    """ZIP de la campaña en exports/, con su .sha256 al lado. Con el candado de escritor único (ningún controlador
    escribe mientras se empaqueta).

    Antes verifica sin código y con revalidación profunda y guarda esa verificación en VERIFICACION_EXPORTACION, sin
    pisar verificacion.json (R5): el ZIP trae las dos. Custodia también la historia operativa (R4): logs/, ESTADO.json,
    errores.jsonl, sesiones.jsonl, calibracion-*.json y los intentos no publicados, invalidados y dañados, más
    AUDITORIA.json con el SHA-256 de cada archivo. La comprobación del ZIP los cubre a todos: cada archivo empaquetado
    debe coincidir con AUDITORIA.json y con el original."""
    root = Path(root).resolve()
    with single_writer(root):
        informe = verificar(root, codigo=False, profundo=True, destino=VERIFICACION_EXPORTACION)
        if not informe["ok"]:
            raise ValueError("la verificación falló: " + "; ".join(informe["errores"][:3]))
        if not informe["completa"] and not parcial:
            raise ValueError("la campaña está incompleta; use --parcial para exportar lo publicado")
        plan, plan_sha = leer_plan(root)
        archivos = _archivos_exportacion(root, plan)
        sumas = {ruta.relative_to(root).as_posix(): sha_archivo(ruta) for ruta in archivos}
        auditoria = (json.dumps({"plan_sha256": plan_sha, "tiempo_utc": ahora(), "verificacion": VERIFICACION_EXPORTACION,
                                 "parcial": bool(parcial), "completa": informe["completa"], "n_archivos": len(sumas),
                                 "archivos": sumas}, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
        exportes = root / "exports"
        exportes.mkdir(exist_ok=True)
        destino = exportes / f"CVRP-V3-{plan['banco']}-{plan_sha[:12]}.zip"
        lateral = destino.with_suffix(".zip.sha256")
        if destino.exists() or lateral.exists():
            raise FileExistsError(f"la exportación ya existe: {destino}")
        temporal = exportes / (destino.name + "." + uuid4().hex + ".tmp")
        try:
            with ZipFile(temporal, "x", ZIP_DEFLATED) as paquete:
                for ruta in archivos:
                    paquete.write(ruta, ruta.relative_to(root).as_posix())
                paquete.writestr("AUDITORIA.json", auditoria)
            with ZipFile(temporal) as paquete:
                if set(paquete.namelist()) != set(sumas) | {"AUDITORIA.json"} or len(paquete.namelist()) != len(sumas) + 1:
                    raise ValueError("el ZIP no contiene exactamente los archivos de AUDITORIA.json")
                for nombre, suma in sumas.items():
                    if sha256(paquete.read(nombre)).hexdigest() != suma or sha_archivo(root / nombre) != suma:
                        raise ValueError(f"el archivo empaquetado difiere del original: {nombre}")
                if paquete.read("AUDITORIA.json") != auditoria:
                    raise ValueError("AUDITORIA.json empaquetado difiere del calculado")
            suma = sha_archivo(temporal)
            _con_reintento(lambda: temporal.rename(destino))
        finally:
            temporal.unlink(missing_ok=True)
        lateral.write_text(f"{suma}  {destino.name}\n", encoding="utf-8")
    return {"zip": str(destino), "sha256": suma, "archivos": len(sumas) + 1, "bytes": destino.stat().st_size,
            "auditoria_sha256": sha256(auditoria).hexdigest()}


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="accion", required=True)
    p = sub.add_parser("preparar")
    p.add_argument("--banco", choices=("cvrplib", "olist"), required=True)
    p.add_argument("--salida", type=Path, required=True)
    p.add_argument("--config", type=Path, required=True)
    p.add_argument("--sin-validar", action="store_true", help="No carga las instancias al preparar.")
    p = sub.add_parser("ejecutar")
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--sin-verificar-codigo", action="store_true")
    p.add_argument("--terminar-huerfanos", action="store_true",
                   help="Termina a los trabajadores vivos de un controlador anterior en vez de negarse a arrancar.")
    p = sub.add_parser("calibrar")
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--max-workers", type=int, default=TOPE_P, help=f"Mayor P medido; nunca más de {TOPE_P} (R14).")
    p.add_argument("--segundos", type=float, default=10)
    p = sub.add_parser("verificar")
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--omitir-codigo", action="store_true")
    p.add_argument("--superficial", action="store_true", help="Solo recibos y hashes; no recalcula costos.")
    p.add_argument("--datos-olist", type=Path, default=None,
                   help="Carpeta donde buscar por nombre cada .npz de Olist y su manifiesto (R6); exige el SHA-256 "
                        "del plan.")
    p = sub.add_parser("estado")
    p.add_argument("--root", type=Path, required=True)
    p = sub.add_parser("exportar")
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--parcial", action="store_true")
    p = sub.add_parser("invalidar", help="Aparta un bloque publicado para que ejecutar lo repita (I5).")
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--id", required=True, help="Id del bloque publicado.")
    p.add_argument("--motivo", required=True, help="Motivo operativo, que queda en INVALIDADO.json y errores.jsonl.")
    p = sub.add_parser("bloque")
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--id", required=True)
    p.add_argument("--intento", type=int, required=True)
    p.add_argument("--worker", type=int, default=0)
    p.add_argument("--plan-sha256")
    p.add_argument("--padre", type=int, help="PID del controlador; el trabajador sale si deja de existir.")
    p.add_argument("--sin-verificar-codigo", action="store_true")
    p = sub.add_parser("calibrar-proceso")
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--indice", type=int, required=True)
    p.add_argument("--segundos", type=float, required=True)
    p.add_argument("--listo", required=True)
    p.add_argument("--ir", required=True)
    args = parser.parse_args(argv)

    if args.accion in ("bloque", "calibrar-proceso"):
        _env_un_hilo(os.environ)  # antes de que numpy cargue sus bibliotecas numéricas
    if args.accion == "preparar":
        plan, suma = preparar(args.banco, args.salida, args.config, validar=not args.sin_validar)
        print(f"Plan {suma}: {len(plan['bloques'])} bloques, {sum(len(b['brazos']) for b in plan['bloques'])} corridas")
    elif args.accion == "ejecutar":
        resumen = ejecutar(args.root, verificar_codigo=not args.sin_verificar_codigo,
                           terminar_huerfanos=args.terminar_huerfanos)
        print(json.dumps(resumen, ensure_ascii=False))
        return 1 if resumen["fallidos"] else 0
    elif args.accion == "calibrar":
        resultado = calibrar(args.root, args.max_workers, args.segundos)
        coherente = "sí" if resultado.get("coherente") else "NO"
        print(f"P elegido: {resultado['P_elegido']}; calibración coherente: {coherente} (ver calibracion.json)")
        for motivo in resultado.get("motivos_incoherencia") or []:
            print("INCOHERENCIA:", motivo)
    elif args.accion == "verificar":
        informe = verificar(args.root, codigo=not args.omitir_codigo, profundo=not args.superficial,
                            datos_olist=args.datos_olist)
        print(json.dumps({k: informe[k] for k in ("ok", "completa", "bloques_publicados", "bloques_total")}))
        for error in informe["errores"][:20]:
            print("ERROR:", error)
        return 0 if informe["ok"] else 1
    elif args.accion == "estado":
        print(json.dumps(estado(args.root), indent=2, ensure_ascii=False))
    elif args.accion == "exportar":
        print(json.dumps(exportar(args.root, args.parcial), indent=2, ensure_ascii=False))
    elif args.accion == "invalidar":
        print(json.dumps(invalidar(args.root, args.id, args.motivo), ensure_ascii=False))
    elif args.accion == "bloque":
        try:
            ejecutar_bloque(args.root, args.id, args.intento, args.worker, args.plan_sha256,
                            verificar_codigo=not args.sin_verificar_codigo, padre_pid=args.padre)
        except ControladorAusente as error:
            print(f"ABORTADO: {error}", file=sys.stderr, flush=True)
            return 3
    else:
        proceso_calibracion(args.root, args.indice, args.segundos, args.listo, args.ir)
    return 0


if __name__ == "__main__":
    sys.exit(main())

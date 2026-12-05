"""Condiciones de la máquina para el orquestador (auditoría previa a G2: I4, I5 y R20).

Solo lo usa `orquestar_v3.py`. No entra en ningún alcance de hash de las campañas (sección 12 del protocolo), pero sí en
la huella con la que el humo se da por vigente.

- `verificacion_previa`: antes de lanzar `piloto` y `evaluacion`, mide durante SEGUNDOS_VERIFICACION_PREVIA la ocupación
  del sistema y comprueba la corriente, el disco libre, la RAM libre y que OneDrive no corra. Guarda además los procesos
  con más CPU durante la ventana, el plan de energía, la hora de arranque y la versión de Windows. Devuelve
  {"ok", "motivos", "medidas"} y nunca lanza: una lectura que falla es un motivo (falla cerrada), salvo las opcionales.
- `Muestreador`: hilo daemon que cada PERIODO_MUESTREO_S agrega a condiciones.jsonl {"utc", "desde_utc", "ac",
  "bateria_pct", "ocupacion", "suspension_s"}. suspension_s es el incremento de GetTickCount64 menos el de
  QueryUnbiasedInterruptTime en el período (desde_utc, utc]: el tiempo que el equipo estuvo suspendido. Nunca lanza.
- `marcas_campana`: para cada bloque publicado de una campaña, qué obliga a repetirlo (batería o suspensión en su
  intervalo) y qué solo lo marca (carga ajena, CPU sobre pared baja, sonda lenta, lecturas ausentes). Un reinicio en el
  intervalo de un bloque mata a su trabajador, así que ese bloque nunca queda publicado: `ejecutar` lo repite solo.
  Las filas deterministas o más cortas que SEGUNDOS_MIN_OCUPACION no miden la ocupación y se cuentan aparte
  (corrección del 01/12/2026).
- `resumen_marcas` y `campana_contaminada`: la regla de G2 (I5): una campaña con algún bloque que repetir, o con más de
  FRACCION_MARCADOS_MAX_G2 de sus bloques marcados, está contaminada.
- `estabilidad` (R20): lectura descriptiva de la razón entre las iteraciones por segundo de HGS-def en una campaña y las
  de P = 1 en la calibración de G2, por hora, y de la deriva de la sonda de trabajo fijo de cada bloque.

Los umbrales son los valores por defecto de la lista D-3 de la auditoría y quedan PROVISIONALES hasta medir la máquina
limpia con `orquestar_v3.py condiciones`. Se definen solo aquí; el margen de procesadores es el de la calibración y se
importa de `campana_v3`. Cada instantánea y cada archivo de marcas guarda los valores con que se calculó
(`umbrales_condiciones`).
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timezone
from functools import lru_cache
import json
import math
import os
from pathlib import Path
import platform
import re
import shutil
import statistics
import subprocess
import sys
import threading
import time
from types import SimpleNamespace

import campana_v3
from campana_v3 import MARGEN_OCUPACION_PROCESADORES, ocupacion_entre

# ---------------------------------------------------------------------------
# Umbrales de la lista D-3 (provisionales hasta medir la máquina limpia con el subcomando `condiciones`)
# ---------------------------------------------------------------------------
# Verificación previa: ocupación media máxima del sistema, duración de la medición, disco y RAM libres mínimos (GiB).
UMBRAL_OCUPACION_PREVIA = 0.06
SEGUNDOS_VERIFICACION_PREVIA = 60
DISCO_MIN_GB = 15
RAM_MIN_GB = 8
# Muestreo continuo y regla de repetición: cada cuántos segundos se anota una muestra, y desde cuántos segundos de
# suspensión en el intervalo de un bloque hay que repetirlo.
PERIODO_MUESTREO_S = 10
SUSPENSION_MIN_S = 2
# Marcas (no repiten el bloque): sonda más lenta que este factor por la mediana de la campaña, y CPU sobre pared menor
# que este valor en una corrida HGS (cpu_python_s / segundos) o ACS (cpu_jvm_s / segundos_worker).
FACTOR_SONDA_LENTA = 1.25
CPU_PARED_MIN = 0.85
# Regla de G2 (I5): una campaña con más de esta fracción de bloques marcados se archiva y su paso se repite.
FRACCION_MARCADOS_MAX_G2 = 0.10
# Corrección del 01/12/2026 (registro c10.4 del protocolo). No es un umbral de D-3 sino la resolución de la medida:
# GetSystemTimes avanza cada 15,6 ms, así que en una fila más corta que esto, o de un brazo determinista (Clarke-Wright
# dura de 5 a 300 ms), la ocupación sale None o es ruido entre 0 y 1. Esas filas no marcan por ocupación ni por su
# falta y se cuentan aparte (``ocupacion_no_medible``); la carga ajena tampoco cambia el resultado de un determinista.
# Ningún brazo de 6 o 20 s queda por debajo.
SEGUNDOS_MIN_OCUPACION = 2.0
# Procesos con más CPU que guarda la instantánea de la verificación previa.
PROCESOS_INFORMADOS = 10
TOLERANCIA = 1e-12


def umbrales_condiciones():
    """Umbrales vigentes, provisionales mientras ``provisionales`` sea True."""
    return {"umbral_ocupacion_previa": UMBRAL_OCUPACION_PREVIA,
            "segundos_verificacion_previa": SEGUNDOS_VERIFICACION_PREVIA, "disco_min_gb": DISCO_MIN_GB,
            "ram_min_gb": RAM_MIN_GB, "periodo_muestreo_s": PERIODO_MUESTREO_S, "suspension_min_s": SUSPENSION_MIN_S,
            "factor_sonda_lenta": FACTOR_SONDA_LENTA, "cpu_pared_min": CPU_PARED_MIN,
            "fraccion_marcados_max_g2": FRACCION_MARCADOS_MAX_G2,
            "margen_ocupacion_procesadores": MARGEN_OCUPACION_PROCESADORES,
            "segundos_min_ocupacion": SEGUNDOS_MIN_OCUPACION, "provisionales": True}


# ---------------------------------------------------------------------------
# Lecturas del sistema
# ---------------------------------------------------------------------------

def _ahora():
    return datetime.now(timezone.utc).isoformat()


def _leer(funcion, *argumentos):
    """Una lectura que lanza vale None: las lecturas nunca detienen al orquestador."""
    try:
        return funcion(*argumentos)
    except Exception:
        return None


def _disco_libre_gb(raiz):
    ruta = Path(raiz) if raiz is not None else Path.cwd()
    while not ruta.exists() and ruta != ruta.parent:
        ruta = ruta.parent
    return shutil.disk_usage(ruta).free / 2 ** 30


def _memoria_gb():
    """{"total", "libre"} en GiB (GlobalMemoryStatusEx)."""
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
    return {"total": memoria.ullTotalPhys / 2 ** 30, "libre": memoria.ullAvailPhys / 2 ** 30}


def _onedrive_activo():
    """True si corre OneDrive.exe (tasklist), False si no, None si no se pudo comprobar."""
    salida = subprocess.run(["tasklist", "/FI", "IMAGENAME eq OneDrive.exe", "/FO", "CSV", "/NH"],
                            capture_output=True, timeout=30, **campana_v3._ocultar())
    if salida.returncode:
        return None
    texto = salida.stdout.decode("oem" if os.name == "nt" else "utf-8", errors="replace")
    return any(linea.strip().lower().startswith('"onedrive.exe"') for linea in texto.splitlines())


@lru_cache(maxsize=1)
def _kernel_procesos():
    """kernel32 propio con los prototipos de la enumeración de procesos (no toca las instancias de campana_v3)."""
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    filetime = campana_v3._win32_cargado().FILETIME
    prototipos = {
        "K32EnumProcesses": (wintypes.BOOL, [ctypes.POINTER(wintypes.DWORD), wintypes.DWORD,
                                             ctypes.POINTER(wintypes.DWORD)]),
        "OpenProcess": (wintypes.HANDLE, [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]),
        "GetProcessTimes": (wintypes.BOOL, [wintypes.HANDLE] + [ctypes.POINTER(filetime)] * 4),
        "QueryFullProcessImageNameW": (wintypes.BOOL, [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                       ctypes.POINTER(wintypes.DWORD)]),
        "CloseHandle": (wintypes.BOOL, [wintypes.HANDLE]),
    }
    for nombre, (resultado, argumentos) in prototipos.items():
        funcion = getattr(kernel, nombre)
        funcion.restype, funcion.argtypes = resultado, argumentos
    return SimpleNamespace(ctypes=ctypes, wintypes=wintypes, kernel=kernel, FILETIME=filetime)


def _procesos_cpu():
    """{pid: (nombre del ejecutable, segundos de CPU de núcleo y de usuario)} de los procesos que se pueden abrir."""
    w = _kernel_procesos()
    ctypes, wintypes, kernel = w.ctypes, w.wintypes, w.kernel
    pids = (wintypes.DWORD * 8192)()
    usados = wintypes.DWORD()
    if not kernel.K32EnumProcesses(pids, ctypes.sizeof(pids), ctypes.byref(usados)):
        return None
    resultado = {}
    for pid in pids[:usados.value // ctypes.sizeof(wintypes.DWORD)]:
        if not pid:
            continue
        manejador = kernel.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not manejador:
            continue
        try:
            tiempos = [w.FILETIME() for _ in range(4)]
            if not kernel.GetProcessTimes(manejador, *(ctypes.byref(t) for t in tiempos)):
                continue
            cpu = (campana_v3._entero_filetime(tiempos[2]) + campana_v3._entero_filetime(tiempos[3])) / 1e7
            texto = ctypes.create_unicode_buffer(1024)
            largo = wintypes.DWORD(1024)
            nombre = (Path(texto.value).name if kernel.QueryFullProcessImageNameW(manejador, 0, texto,
                                                                                  ctypes.byref(largo))
                      else f"pid {pid}")
            resultado[int(pid)] = (nombre, cpu)
        finally:
            kernel.CloseHandle(manejador)
    return resultado


def _version_windows():
    version = platform.platform()
    if hasattr(sys, "getwindowsversion"):
        version += f" (build {sys.getwindowsversion().build})"
    return version


def lecturas_reales():
    """Las lecturas de Windows. Las de campana_v3 ya devuelven None ante un error; las demás se envuelven al usarse."""
    return SimpleNamespace(
        energia=campana_v3.estado_energia, tiempos=campana_v3.tiempos_sistema, suspension=campana_v3.reloj_suspension,
        disco_libre_gb=_disco_libre_gb, memoria_gb=_memoria_gb, onedrive=_onedrive_activo, procesos=_procesos_cpu,
        plan_energia=campana_v3._plan_energia, arranque_utc=campana_v3.arranque_sistema_utc,
        windows=_version_windows, dormir=time.sleep, ahora=_ahora)


# ---------------------------------------------------------------------------
# Verificación previa (I4)
# ---------------------------------------------------------------------------

def _procesos_con_mas_cpu(antes, despues, n=PROCESOS_INFORMADOS):
    """Los n procesos con más CPU entre dos lecturas; un proceso que nace en medio cuenta toda la suya."""
    if not isinstance(antes, dict) or not isinstance(despues, dict):
        return None
    deltas = []
    for pid, (nombre, cpu) in despues.items():
        previo = antes.get(pid)
        delta = cpu - previo[1] if previo is not None and previo[0] == nombre else cpu
        if delta > 0:
            deltas.append({"pid": int(pid), "nombre": nombre, "cpu_s": round(delta, 3)})
    return sorted(deltas, key=lambda p: (-p["cpu_s"], p["nombre"], p["pid"]))[:n]


def verificacion_previa(segundos=SEGUNDOS_VERIFICACION_PREVIA, raiz=None, lecturas=None, paso=1.0):
    """Verificación de la máquina antes de lanzar (I4). Devuelve {"ok", "motivos", "medidas"} y nunca lanza.

    Comprueba: ocupación media del sistema durante ``segundos`` de UMBRAL_OCUPACION_PREVIA o menos; corriente (ac = 1) al
    empezar y al terminar; disco libre de DISCO_MIN_GB o más en la unidad de ``raiz``; RAM libre de RAM_MIN_GB o más; y
    OneDrive.exe sin correr. Una lectura obligatoria que falta es un motivo. Las lecturas que lanzan procesos o recorren el
    sistema (tasklist, powercfg, la lista de procesos) van antes de la primera y después de la última lectura de la
    ocupación, para no inflar lo que se mide. La lista de procesos con más CPU, el plan de energía, la hora de arranque y
    la versión de Windows son opcionales: si fallan quedan en None."""
    lect = lecturas or lecturas_reales()

    def leer(nombre, *argumentos):
        return _leer(getattr(lect, nombre), *argumentos)

    inicio_utc = leer("ahora")
    procesos_antes = leer("procesos")
    onedrive = leer("onedrive")
    plan_energia = leer("plan_energia")
    disco = leer("disco_libre_gb", raiz)
    memoria = leer("memoria_gb")
    arranque = leer("arranque_utc")
    windows = leer("windows")
    energia_inicio = leer("energia")
    # Ventana medida: solo lecturas de GetSystemTimes y esperas.
    pasos = max(1, int(math.ceil(float(segundos) / paso - 1e-9)))
    primera = ultima = leer("tiempos")
    serie = []
    for _ in range(pasos):
        _leer(lect.dormir, paso)
        actual = leer("tiempos")
        serie.append(ocupacion_entre(ultima, actual) if ultima is not None and actual is not None else None)
        if actual is not None:
            ultima = actual
            primera = primera if primera is not None else actual
    energia_fin = leer("energia")
    procesos_despues = leer("procesos")
    fin_utc = leer("ahora")
    ocupacion = ocupacion_entre(primera, ultima) if primera is not None and ultima is not None else None
    validas = [x for x in serie if x is not None]
    motivos = []
    if ocupacion is None:
        motivos.append("sin lectura de la ocupación del sistema")
    elif ocupacion > UMBRAL_OCUPACION_PREVIA + TOLERANCIA:
        motivos.append(f"ocupación media del sistema {ocupacion:.3f} > {UMBRAL_OCUPACION_PREVIA} en {segundos} s")
    corrientes = [e.get("ac") if isinstance(e, dict) else None for e in (energia_inicio, energia_fin)]
    if any(c is None for c in corrientes):
        motivos.append("sin lectura de la corriente")
    elif any(c != 1 for c in corrientes):
        motivos.append(f"sin corriente (ac al empezar = {corrientes[0]}, al terminar = {corrientes[1]})")
    if not isinstance(disco, (int, float)):
        motivos.append("sin lectura del disco libre")
    elif disco < DISCO_MIN_GB - TOLERANCIA:
        motivos.append(f"disco libre {disco:.1f} GB < {DISCO_MIN_GB} GB")
    libre = memoria.get("libre") if isinstance(memoria, dict) else None
    if not isinstance(libre, (int, float)):
        motivos.append("sin lectura de la RAM libre")
    elif libre < RAM_MIN_GB - TOLERANCIA:
        motivos.append(f"RAM libre {libre:.1f} GB < {RAM_MIN_GB} GB")
    if onedrive is None:
        motivos.append("no se pudo comprobar si corre OneDrive.exe (tasklist)")
    elif onedrive:
        motivos.append("OneDrive.exe está corriendo")
    medidas = {
        "inicio_utc": inicio_utc, "fin_utc": fin_utc, "segundos": segundos, "paso_s": paso,
        "ocupacion_media": ocupacion, "ocupacion_max": max(validas) if validas else None, "ocupacion_serie": serie,
        "energia_inicio": energia_inicio, "energia_fin": energia_fin,
        "disco_libre_gb": disco, "ram_libre_gb": libre,
        "ram_total_gb": memoria.get("total") if isinstance(memoria, dict) else None,
        "onedrive_activo": onedrive, "procesos_cpu": _procesos_con_mas_cpu(procesos_antes, procesos_despues),
        "plan_energia": plan_energia, "arranque_utc": arranque, "windows": windows,
        "procesadores_logicos": os.cpu_count(), "umbrales": umbrales_condiciones(),
    }
    return {"ok": not motivos, "motivos": motivos, "medidas": medidas}


# ---------------------------------------------------------------------------
# Muestreo continuo (I4)
# ---------------------------------------------------------------------------

def _suspension(antes, despues):
    """Segundos suspendidos entre dos lecturas de reloj_suspension: Δ GetTickCount64 − Δ QueryUnbiasedInterruptTime."""
    if antes is None or despues is None:
        return None
    return round((despues[0] - antes[0]) / 1000.0 - (despues[1] - antes[1]) / 1e7, 3)


class Muestreador:
    """Hilo daemon que anota las condiciones cada ``periodo`` segundos en ``ruta`` (una línea JSON por muestra).

    Cada muestra: {"utc", "desde_utc", "ac", "bateria_pct", "ocupacion", "suspension_s"}; la ocupación y la suspensión
    son las del período (desde_utc, utc], desde la lectura anterior de este muestreador (la de partida en la primera).
    Nunca lanza: una lectura que falla deja None y un archivo que no se puede escribir se cuenta en ``errores``. Se usa
    como contexto (`with Muestreador(ruta): ...`) o con iniciar() y detener()."""

    def __init__(self, ruta, periodo=PERIODO_MUESTREO_S, lecturas=None):
        self.ruta = Path(ruta)
        self.periodo = float(periodo)
        self.lecturas = lecturas or lecturas_reales()
        self.hilo = None
        self.lineas = 0
        self.errores = 0
        self._parar = threading.Event()
        self._tiempos = self._reloj = self._desde = None

    def base(self):
        """Lecturas de partida del primer período."""
        self._tiempos = _leer(self.lecturas.tiempos)
        self._reloj = _leer(self.lecturas.suspension)
        self._desde = _leer(self.lecturas.ahora) or _ahora()

    def tomar(self):
        """Toma y anota una muestra; la devuelve."""
        try:
            tiempos = _leer(self.lecturas.tiempos)
            reloj = _leer(self.lecturas.suspension)
            energia = _leer(self.lecturas.energia)
            energia = energia if isinstance(energia, dict) else {}
            ahora = _leer(self.lecturas.ahora) or _ahora()
            muestra = {"utc": ahora, "desde_utc": self._desde, "ac": energia.get("ac"),
                       "bateria_pct": energia.get("bateria_pct"),
                       "ocupacion": (ocupacion_entre(self._tiempos, tiempos)
                                     if self._tiempos is not None and tiempos is not None else None),
                       "suspension_s": _suspension(self._reloj, reloj)}
            self._tiempos = tiempos if tiempos is not None else self._tiempos
            self._reloj = reloj if reloj is not None else self._reloj
            self._desde = ahora
        except Exception:
            self.errores += 1
            return None
        try:
            self.ruta.parent.mkdir(parents=True, exist_ok=True)
            with self.ruta.open("a", encoding="utf-8") as archivo:
                archivo.write(json.dumps(muestra, ensure_ascii=False) + "\n")
                archivo.flush()
            self.lineas += 1
        except OSError:
            self.errores += 1
        return muestra

    def _bucle(self):
        while not self._parar.wait(self.periodo):
            self.tomar()

    def iniciar(self):
        if self.hilo is not None and self.hilo.is_alive():
            return self
        self.base()
        self._parar.clear()
        self.hilo = threading.Thread(target=self._bucle, name="muestreador-condiciones", daemon=True)
        self.hilo.start()
        return self

    def detener(self, espera=5.0):
        self._parar.set()
        if self.hilo is not None:
            self.hilo.join(espera)

    def __enter__(self):
        return self.iniciar()

    def __exit__(self, *excepcion):
        self.detener()
        return False


def leer_muestras(ruta):
    """Muestras de condiciones.jsonl; una línea cortada por una interrupción se ignora."""
    filas = []
    try:
        texto = Path(ruta).read_text(encoding="utf-8", errors="replace") if Path(ruta).is_file() else ""
    except OSError:
        return filas
    for linea in texto.splitlines():
        try:
            valor = json.loads(linea)
        except ValueError:
            continue
        if isinstance(valor, dict) and valor.get("utc"):
            filas.append(valor)
    return filas


# ---------------------------------------------------------------------------
# Marcas de los bloques y contaminación (I5)
# ---------------------------------------------------------------------------

def _instante(texto):
    try:
        valor = datetime.fromisoformat(str(texto))
    except (TypeError, ValueError):
        return None
    return valor if valor.tzinfo is not None else None


def _leer_json(ruta):
    try:
        valor = json.loads(Path(ruta).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None
    return valor if isinstance(valor, dict) else None


def _leer_filas(ruta):
    filas = []
    try:
        texto = Path(ruta).read_text(encoding="utf-8")
    except OSError:
        return filas
    for linea in texto.splitlines():
        try:
            valor = json.loads(linea)
        except ValueError:
            continue
        if isinstance(valor, dict):
            filas.append(valor)
    return filas


def _unicos(textos):
    return list(dict.fromkeys(textos))


def _periodos(muestras):
    """[(inicio del período o None, instante de la muestra, muestra)], en orden: cada muestra informa la ocupación y la
    suspensión del período que termina en ella. Ese período empieza en ``desde_utc`` (la lectura anterior del mismo
    muestreador) o, en una muestra que no lo trae, en la muestra anterior del archivo."""
    ordenadas = sorted(((t, m) for m in muestras if (t := _instante(m.get("utc"))) is not None), key=lambda x: x[0])
    resultado, anterior = [], None
    for instante, m in ordenadas:
        desde = _instante(m.get("desde_utc")) if m.get("desde_utc") else None
        resultado.append((desde if desde is not None else anterior, instante, m))
        anterior = instante
    return resultado


def _partes_metodo(metodo):
    return str(metodo).split("+")[0].split("-")


def ocupacion_medible(fila):
    """False en una fila de un brazo determinista o más corta que SEGUNDOS_MIN_OCUPACION (corrección del 01/12/2026):
    ahí la resolución de GetSystemTimes no permite medir la ocupación."""
    segundos = fila.get("segundos")
    if str(fila.get("metodo")) in campana_v3.DETERMINISTAS:
        return False
    return not (isinstance(segundos, (int, float)) and segundos < SEGUNDOS_MIN_OCUPACION)


def _revisar_fila(fila, umbral_ocupacion, repetir, marcar):
    """Devuelve True si la fila mide la ocupación (``ocupacion_medible``) y False si se cuenta aparte."""
    metodo = str(fila.get("metodo"))
    for clave in ("ac_inicio", "ac_fin"):
        valor = fila.get(clave)
        if valor is None:
            marcar.append("sin lectura de la corriente en alguna corrida")
        elif valor != 1:
            repetir.append(f"{metodo}: {clave} = {valor}")
    medible = ocupacion_medible(fila)
    ocupacion = fila.get("ocupacion_sistema")
    if not medible:
        pass
    elif ocupacion is None:
        marcar.append("sin lectura de la ocupación del sistema en alguna corrida")
    elif ocupacion > umbral_ocupacion + TOLERANCIA:
        marcar.append(f"{metodo}: ocupación del sistema {ocupacion:.3f} > {umbral_ocupacion:.3f}")
    partes = _partes_metodo(metodo)
    segundos = fila.get("segundos")
    if "hgs" in partes:
        cpu, pared = fila.get("cpu_python_s"), segundos
    elif "acs" in partes:
        detalle = fila.get("detalle") or {}
        cpu, pared = detalle.get("cpu_jvm_s"), detalle.get("segundos_worker") or segundos
    else:
        return medible
    if cpu is not None and pared:
        razon = cpu / pared
        if razon < CPU_PARED_MIN - TOLERANCIA:
            marcar.append(f"{metodo}: CPU sobre pared {razon:.3f} < {CPU_PARED_MIN}")
    return medible


def marcas_campana(raiz, muestras=(), procesadores=None):
    """{bloque: {"repetir": [motivos], "marcar": [motivos]}} de cada bloque publicado de la campaña (I5).

    - repetir: una fila con ``ac_inicio`` o ``ac_fin`` distinto de 1 (batería o estado desconocido que informa Windows),
      una muestra de condiciones.jsonl en [inicio_utc, fin_utc] del bloque con ``ac`` distinto de 1, o una suspensión
      de más de SUSPENSION_MIN_S en un período de muestreo que toca ese intervalo.
    - marcar: una fila con ``ocupacion_sistema`` mayor que (workers + MARGEN_OCUPACION_PROCESADORES) / procesadores
      lógicos; una corrida HGS con cpu_python_s / segundos menor que CPU_PARED_MIN, o una ACS con cpu_jvm_s /
      segundos_worker (o, si falta, / segundos) menor que CPU_PARED_MIN; una sonda del bloque más lenta que
      FACTOR_SONDA_LENTA por la mediana de todas las sondas de la campaña; y las lecturas de corriente u ocupación que
      faltan en alguna fila (falla cerrada, sin repetir: repetir no traería la lectura).
    - ocupacion_no_medible: cuántas filas del bloque no miden la ocupación (``ocupacion_medible``: deterministas o
      más cortas que SEGUNDOS_MIN_OCUPACION). Esas filas no marcan por ocupación ni por su falta (corrección del
      01/12/2026); la corriente sí se les exige.
    Solo datos operativos: ningún costo ni resultado entra en la regla."""
    raiz = Path(raiz)
    plan = json.loads((raiz / "PLAN_V3.json").read_text(encoding="utf-8"))
    workers = int(plan.get("workers") or 1)
    procesadores = int(procesadores or campana_v3._procesadores_logicos())
    umbral_ocupacion = (workers + MARGEN_OCUPACION_PROCESADORES) / procesadores
    periodos = _periodos(muestras)
    marcas, sondas = {}, {}
    for bloque in plan["bloques"]:
        final = raiz / "bloques" / bloque["id"] / "final"
        if not (final / "READY.json").is_file():
            continue
        datos = _leer_json(final / "bloque.json") or {}
        repetir, marcar, no_medibles = [], [], 0
        for fila in _leer_filas(final / "soluciones.jsonl"):
            no_medibles += not _revisar_fila(fila, umbral_ocupacion, repetir, marcar)
        inicio, fin = _instante(datos.get("inicio_utc")), _instante(datos.get("fin_utc"))
        if inicio is None or fin is None:
            if periodos:
                marcar.append("bloque.json sin inicio_utc o fin_utc: no se pudieron cruzar las muestras")
        else:
            for desde, hasta, muestra in periodos:
                ac = muestra.get("ac")
                if inicio <= hasta <= fin and ac is not None and ac != 1:
                    repetir.append(f"muestra de {muestra['utc']}: corriente ac = {ac}")
                suspension = muestra.get("suspension_s")
                toca = (desde if desde is not None else hasta) <= fin and hasta >= inicio
                if suspension is not None and suspension > SUSPENSION_MIN_S + TOLERANCIA and toca:
                    repetir.append(f"suspensión de {suspension:.1f} s (muestra de {muestra['utc']})")
        sondas[bloque["id"]] = [s["segundos"] for s in (datos.get("sonda_inicio"), datos.get("sonda_fin"))
                                if isinstance(s, dict) and isinstance(s.get("segundos"), (int, float))]
        marcas[bloque["id"]] = {"repetir": _unicos(repetir), "marcar": _unicos(marcar),
                                "ocupacion_no_medible": no_medibles}
    todas = [valor for valores in sondas.values() for valor in valores]
    if todas:
        mediana = statistics.median(todas)
        for id_bloque, valores in sondas.items():
            lenta = max(valores, default=None)
            if lenta is not None and lenta > FACTOR_SONDA_LENTA * mediana + TOLERANCIA:
                marcas[id_bloque]["marcar"].append(
                    f"sonda de {lenta:.3f} s > {FACTOR_SONDA_LENTA} veces la mediana de la campaña ({mediana:.3f} s)")
    return marcas


# Categorías de los motivos de `marcas_campana`, en orden de prueba (el primer fragmento que aparece en el texto decide):
# el recuento por motivo de marcas_condiciones.json y del informe del humo (corrección del 01/12/2026).
CATEGORIAS_MOTIVO = (("sin lectura de la corriente", "sin lectura de la corriente"),
                     ("sin lectura de la ocupación", "sin lectura de la ocupación"),
                     ("batería en una fila", ": ac_inicio = "), ("batería en una fila", ": ac_fin = "),
                     ("batería en una muestra", "corriente ac = "), ("suspensión", "suspensión de "),
                     ("ocupación del sistema", "ocupación del sistema"), ("CPU sobre pared", "CPU sobre pared"),
                     ("sonda lenta", "veces la mediana de la campaña"), ("bloque sin intervalo", "sin inicio_utc"))


def categoria_motivo(texto):
    """Categoría de un motivo de `marcas_campana` (CATEGORIAS_MOTIVO), u "otro"."""
    texto = str(texto)
    return next((categoria for categoria, fragmento in CATEGORIAS_MOTIVO if fragmento in texto), "otro")


def resumen_marcas(marcas):
    """{"bloques", "repetir", "marcados", "fraccion_marcados", "umbral_fraccion_marcados", "contaminada",
    "por_motivo", "filas_ocupacion_no_medible"}.

    Regla de G2 (I5): contaminada si algún bloque hay que repetirlo o si más de FRACCION_MARCADOS_MAX_G2 de los bloques
    publicados están marcados. ``por_motivo`` cuenta, en "repetir" y en "marcar", cuántos bloques tienen al menos un
    motivo de cada categoría (`categoria_motivo`); ``filas_ocupacion_no_medible`` suma las filas que no miden la
    ocupación. Los dos son descriptivos y no cambian la regla."""
    repetir = sorted(b for b, m in marcas.items() if m.get("repetir"))
    marcados = sorted(b for b, m in marcas.items() if m.get("marcar"))
    fraccion = len(marcados) / len(marcas) if marcas else 0.0
    por_motivo = {tipo: dict(sorted(Counter(c for m in marcas.values()
                                            for c in {categoria_motivo(x) for x in m.get(tipo) or []}).items()))
                  for tipo in ("repetir", "marcar")}
    return {"bloques": len(marcas), "repetir": repetir, "marcados": marcados, "fraccion_marcados": fraccion,
            "umbral_fraccion_marcados": FRACCION_MARCADOS_MAX_G2,
            "contaminada": bool(repetir) or fraccion > FRACCION_MARCADOS_MAX_G2 + TOLERANCIA,
            "por_motivo": por_motivo,
            "filas_ocupacion_no_medible": sum(int(m.get("ocupacion_no_medible") or 0) for m in marcas.values())}


def campana_contaminada(marcas):
    return resumen_marcas(marcas)["contaminada"]


def motivo_invalidacion(motivos, ronda):
    """Motivo de `campana_v3 invalidar` en una línea, sin comillas dobles, con la ronda de repetición."""
    texto = "; ".join(" ".join(str(m).replace('"', "'").split()) for m in motivos)
    return f"condiciones de la maquina, ronda {ronda}: {texto}"[:600]


# ---------------------------------------------------------------------------
# Estabilidad (R20, descriptiva)
# ---------------------------------------------------------------------------

def _clave_olist(nombre):
    """(ciudad, nodos) de una instancia de Olist, para comparar prueba con validación del mismo tamaño."""
    m = re.fullmatch(r"olist-(sp|rio)-(\d+)-(?:test|validation)-\d+", str(nombre))
    return (m.group(1), m.group(2)) if m else None


def _mediana(valores):
    valores = [v for v in valores if v is not None]
    return statistics.median(valores) if valores else None


def estabilidad(raiz, calibracion=None, brazo="hgs"):
    """Lectura descriptiva de la estabilidad de la máquina durante una campaña (R20). No decide nada.

    - Razón de iteraciones por segundo del ``brazo`` (HGS-def del nivel 20, el de la calibración) en cada bloque frente
      a las de P = 1 de la calibración de G2 (`ips_base_P1`): con la misma instancia en CVRPLIB, y con la mediana de las
      instancias calibradas del mismo tamaño en Olist (la calibración usa validación). 1 − la razón estima la pérdida de
      paralelismo que la regla de P limita al 10 %.
    - Por hora desde el primer bloque: bloques, mediana de la razón y mediana de la sonda de trabajo fijo.
    - Deriva de la sonda: mediana de la última hora sobre la de la primera."""
    raiz = Path(raiz)
    plan = json.loads((raiz / "PLAN_V3.json").read_text(encoding="utf-8"))
    base = {}
    if isinstance(calibracion, dict):
        base = {n: float(v) for n, v in zip(calibracion.get("instancias") or [], calibracion.get("ips_base_P1") or [])
                if isinstance(v, (int, float)) and v > 0}
    por_tamano = defaultdict(list)
    for nombre, valor in base.items():
        if _clave_olist(nombre) is not None:
            por_tamano[_clave_olist(nombre)].append(valor)
    medianas = {clave: statistics.median(valores) for clave, valores in por_tamano.items()}
    registros = []
    for bloque in plan["bloques"]:
        final = raiz / "bloques" / bloque["id"] / "final"
        if not (final / "READY.json").is_file():
            continue
        datos = _leer_json(final / "bloque.json") or {}
        instancia = (datos.get("bloque") or {}).get("instancia") or bloque.get("instancia")
        ips = (datos.get("iteraciones_por_segundo") or {}).get(brazo)
        referencia = base.get(instancia)
        if referencia is None and _clave_olist(instancia) is not None:
            referencia = medianas.get(_clave_olist(instancia))
        registros.append({
            "instante": _instante(datos.get("inicio_utc")),
            "razon": ips / referencia if isinstance(ips, (int, float)) and referencia else None,
            "sondas": [s["segundos"] for s in (datos.get("sonda_inicio"), datos.get("sonda_fin"))
                       if isinstance(s, dict) and isinstance(s.get("segundos"), (int, float))]})
    instantes = [r["instante"] for r in registros if r["instante"] is not None]
    origen = min(instantes) if instantes else None
    horas = defaultdict(list)
    for r in registros:
        if r["instante"] is not None:
            horas[int((r["instante"] - origen).total_seconds() // 3600)].append(r)
    por_hora = [{"hora": h, "bloques": len(rs), "mediana_razon_ips": _mediana([r["razon"] for r in rs]),
                 "mediana_sonda_s": _mediana([s for r in rs for s in r["sondas"]])} for h, rs in sorted(horas.items())]
    razones = [r["razon"] for r in registros if r["razon"] is not None]
    sondas_hora = [h["mediana_sonda_s"] for h in por_hora if h["mediana_sonda_s"] is not None]
    return {
        "brazo": brazo, "bloques": len(registros), "bloques_con_base": len(razones),
        "base": {"fuente": "calibracion.json de G2, P = 1 (ips_base_P1)", "instancias": len(base)},
        "mediana_razon_ips": _mediana(razones),
        "perdida_media_estimada": 1 - sum(razones) / len(razones) if razones else None,
        "por_hora": por_hora,
        "sonda": {"mediana_s": _mediana([s for r in registros for s in r["sondas"]]),
                  "primera_hora_s": sondas_hora[0] if sondas_hora else None,
                  "ultima_hora_s": sondas_hora[-1] if sondas_hora else None,
                  "deriva": sondas_hora[-1] / sondas_hora[0] if sondas_hora and sondas_hora[0] else None},
        "nota": "Descriptiva (R20): no cambia ninguna regla ni ningún bloque.",
    }

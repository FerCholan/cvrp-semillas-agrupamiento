"""Orquestador de la compuerta G2 y de la evaluación v3 (protocolo, secciones 5, 6.8, 10, 11.1, 12 y 13).

Encadena los subcomandos de `campana_v3.py`, `analizar_piloto_g2.py` y `analizar_v3.py` sin intervención manual:

    piloto       G2: calibración de P, nivel de penalización, factor de DBSCAN, fidelidad, decisiones y abortos.
    evaluacion   G3 y corridas: configuraciones, congelado, ejecución, verificación, análisis y exportación.
    humo         pipeline completo en miniatura en campanas_humo/, con una campaña de integración: valida el código.
    todo         humo (se omite con --sin-humo), piloto y, solo si el piloto pasó, evaluación.
    estado       pasos hechos, avance del bloque en curso y tiempo restante estimado.
    condiciones  mide la máquina como la verificación previa (60 s, o --segundos N) e imprime el resultado; no escribe.

Opciones globales (antes o después del subcomando):

    --raiz DIR                       raíz del proyecto (por defecto C:/Users/iamja/CVRP-v3)
    --dry-run                        imprime cada comando y cada configuración y no ejecuta ni escribe nada
    --desacoplar                     se relanza separado de la consola y de la sesión (Windows) y sale
    --sin-humo                       piloto y evaluacion se lanzan sin humo vigente y todo no corre el humo (se registra)
    --forzar-condiciones             salta la verificación previa de la máquina (se registra)
    --permitir-arbol-sucio           piloto arranca con cambios sin confirmar en git (se registra)
    --codigo-distinto-registrado T   G3 congela aunque el código difiera del de G2; el texto T queda en CONGELADO_G3.json
    --aceptar-bloques-fallidos       la evaluación sigue con bloques que fallaron tras los reintentos (se registra)
    --datos-olist DIR                verificar y analizar buscan los .npz de Olist por nombre en DIR (R6)

Cada paso es idempotente: deja un marcador `pasos/<n>-<nombre>.ok` y, si se relanza, salta lo ya hecho. Las campañas
interrumpidas se reanudan solas porque `campana_v3 ejecutar` salta los bloques con recibo.

Auditoría previa a G2 (24/11/2026): humo vigente exigido, INICIO_G2.json, procedencia y sellos (I1); planes vigentes en
cada lanzamiento de evaluacion (I2); verificación previa, muestreo de condiciones.jsonl y subcomando condiciones (I4);
bloques con batería o suspensión invalidados y repetidos, y campañas de G2 contaminadas archivadas (I5); calibración no
coherente repetida una vez (I6); campaña de integración en el humo y --aceptar-bloques-fallidos (I8); custodia de G2 e
historial de intentos (I9); regla de 20 s del nivel de penalización al final del paso 2, con aborto ahí si ningún
nivel llega a 0,90, e intentos conservados en INFORME_G2.md (I10); σ del registro c6 con calcular_sigma_g2.py en el
paso 5, descriptivo por D-1 (I11); semilla factible insuficiente como advertencia (D-2); Olist aunque CVRPLIB falle
(R3); registro en UTC e historia operativa (R4); --datos-olist (R6); tablas de lectura de G2 (R8); campaña congelada
sellada (R10); P <= 5 (R14); lectura descriptiva de la estabilidad (R20). Revisión 3.5: un evento de población aborta
G2 en cualquier brazo, los eventos de SREX y las activaciones de R1 y R2 se avisan sin abortar y las decisiones de G2
usan lecturas certificadas.

Códigos de salida: 0 todo bien, 1 error o interrupción (se puede reanudar), 2 aborto de G2 (ver ABORTO_G2.json),
3 humo: falla de integración (ver campanas_humo/INFORME_HUMO.md) o, en piloto y evaluacion, humo no vigente.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path

CODIGO = Path(__file__).resolve().parent
RAIZ_DEFECTO = Path("C:/Users/iamja/CVRP-v3")
CONGELADA_DEFECTO = Path("C:/Users/iamja/CVRP-acotado-20261119")

FACTORES_DBSCAN = (0.5, 0.75, 1.0, 1.5, 2.0)
SEMILLA_ORDEN = {"penalizacion": 131, "fidelidad_olist": 121, "fidelidad_cvrplib": 122,
                 "evaluacion_cvrplib": 201, "evaluacion_olist": 202,
                 "integracion_olist": 301, "integracion_cvrplib": 302}
SEMILLA_ORDEN_DBSCAN = {0.5: 111, 0.75: 112, 1.0: 113, 1.5: 114, 2.0: 115}
PUNTOS_OLIST = [1, 6, 20]
PUNTOS_CVRPLIB = [2, 8, 20]
UMBRAL_FACTIBILIDAD_ABORTO = 0.90      # HGS-def, SP-500 validación, 20 s; I10: también el mínimo del cambio de nivel
                                       # del paso 2 (analizar_piloto_g2.UMBRAL_FACTIBILIDAD_20S; una prueba los iguala)
UMBRAL_SEMILLA_ABORTO = 0.50           # D-2: por debajo, advertencia (ya no aborto) en el estrato donde el brazo es primario
P_MINIMO = 2
# Enmienda c10.21 (02/12/2026): P se fija en 1 en los dos bancos. La calibración de G2 se sigue midiendo y conservando
# (intentos, R20), pero no decide P ni aborta con p_menor_que_2. Con None vuelve a regir el P medido.
P_FIJO = 1
# Enmienda c10.23 (02/12/2026): la factibilidad de HGS-def a 20 s por debajo de UMBRAL_FACTIBILIDAD_ABORTO es una
# advertencia (pasos 2 y 6), no un aborto. El umbral, la cuenta y el cambio de nivel del paso 2 no cambian, y sin datos
# se sigue abortando. Con True vuelve a regir el aborto.
FACTIBILIDAD_20S_ABORTA = False
P_SUPUESTO_DRY_RUN = 5
# Sin pilotos no hay iteraciones de ACS-def: el plan impreso en --dry-run supone ACS dentro en ambos estratos (m = 16).
# Con datos reales, un estrato sin filas de ACS-def deja ACS fuera (falla cerrada, F2).
ITERACIONES_SUPUESTAS = [{"estrato": e, "n": 0, "acs_en_familia_primaria": True} for e in ("sp-100", "sp-500")]

PASOS_G2 = (("1", "calibracion"), ("2", "penalizacion"), ("3", "dbscan"), ("4", "fidelidad"),
            ("5", "decisiones"), ("6", "verificacion"))
PASOS_EVALUACION = (("1", "configs"), ("2", "congelar"), ("3", "ejecutar-cvrplib"), ("4", "ejecutar-olist"),
                    ("5", "verificar"), ("6", "analizar"), ("7", "exportar"))

ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001
DETACHED_PROCESS = 0x00000008
CREATE_NEW_PROCESS_GROUP = 0x00000200
CREATE_NO_WINDOW = 0x08000000

EXTENSIONES_ANALISIS = {".csv", ".md", ".png", ".json"}
ANALISIS_ESPERADO = (
    "corridas_v3.csv", "puntos_control.csv", "por_instancia.csv", "contrastes_primarios.csv",
    "contrastes_secundarios.csv", "contrastes_por_protocolo.csv", "factibilidad.csv", "inyeccion.csv",
    "medias_condicionales.csv", "vistas_earli.csv", "reproducibilidad.csv", "INFORME_V3.md",
    "procedencia_analisis.json",
    # Revisión 3.5: salidas de la aritmética de 32 bits (sección 11.2.9 del protocolo).
    "eventos_32b.csv", "margenes_32b.csv", "sensibilidad_32b.csv",
    # Ronda final previa a G2: G4 con las cifras de EARLI (I13), la familia primaria sin bloques marcados (I5; el paso
    # 6 siempre pasa --marcas) y la tabla por bloque de la estabilidad de la máquina (R20).
    "g4_earli.csv", "contrastes_primarios_sin_marcados.csv", "bloques_v3.csv",
)
CARPETA_HUMO = "campanas_humo"
# Documentos del protocolo que G3 congela por SHA-256 en CONGELADO_G3.json (F4); no entran en ningún alcance de hash.
DOCUMENTOS_PROTOCOLO = ("PROTOCOLO_V3.md", "IMPLEMENTACION_V3.md")
# I1: INICIO_G2.json sella además la guía de ejecución.
DOCUMENTOS_INICIO = (*DOCUMENTOS_PROTOCOLO, "LEEME_EJECUCION.md")
# I1: código de la orquestación, fuera de los alcances de hash de las campañas (sección 12) pero dentro de la huella del
# humo; un archivo que todavía no existe vale None.
ARCHIVOS_ORQUESTACION = ("orquestar_v3.py", "analizar_piloto_g2.py", "condiciones_v3.py", "calcular_sigma_g2.py")
# En humo, estos abortos son advertencias: miden ciencia o la máquina, no la integración.
CODIGOS_CIENTIFICOS = {"hgs_def_infactible_a_20s", "p_menor_que_2"}
CODIGOS_SOLO_AVISO_EN_HUMO = CODIGOS_CIENTIFICOS | {"calibracion_incoherente", "condiciones_contaminadas"}
# I5: rondas de invalidación y repetición de los bloques con batería o suspensión, en cada campaña de la evaluación.
RONDAS_INVALIDACION = 2
# I5: cada cuántos segundos se vuelve a leer la corriente mientras se espera que vuelva.
ESPERA_CORRIENTE_S = 30.0
# D-4: cifras de EARLI para G4, transcritas por el autor antes de G3 (registro c10.11); sin ellas G3 no congela.
EARLI_REFERENCIA = Path("verificacion") / "earli_referencia.json"
CIFRAS_EARLI = (("fuente", "tabla_o_figura"), ("fuente", "pagina"), ("presupuestos_s",), ("estratos",),
                ("brecha_hgs_def",), ("efecto_vecino_mas_cercano",))
# Opciones de la línea de comandos que cambian una regla y por eso quedan registradas donde actúan.
OPCIONES_DEFECTO = {"sin_humo": False, "forzar_condiciones": False, "permitir_arbol_sucio": False,
                    "codigo_distinto_registrado": None, "aceptar_bloques_fallidos": False, "datos_olist": None}

PERFIL_REAL = {
    "nombre": "real", "cal_max_workers": 5, "cal_segundos": 10, "cal_recortar": False,
    "pen_ids": "0-15", "pen_presupuesto": 20, "pen_puntos": PUNTOS_OLIST,
    "factores": FACTORES_DBSCAN, "db_ids": "0-63", "db_presupuesto": 6, "db_puntos": [1, 6],
    "fid_ids": "0-7", "fid_presupuesto": 20, "fid_puntos_olist": PUNTOS_OLIST,
    "fid_cvrplib_instancias": ["X-n120-k6", "X-n351-k40"], "fid_cvrplib_replicas": [101, 102],
    "fid_cvrplib_presupuesto": 20, "fid_cvrplib_puntos": PUNTOS_CVRPLIB,
    # Enmienda c10.25 (02/12/2026): evaluación de una noche, decidida por calendario y no por datos. Olist con SP-100 y
    # SP-500 ids 0 a 127 (128 instancias de prueba cada uno) y Río-100 y Río-500 ids 0 a 31 (32 cada uno), sin SP-200,
    # 7 s y puntos [1, 6]; CVRPLIB con las 12 instancias, las réplicas 201, 202 y 203, 9 s y puntos [2, 8]. Todos los
    # brazos; el contraste principal sigue a 6 s. Son 320 bloques de Olist y 36 de CVRPLIB. Valores originales (D-1,
    # decisión del autor del 24/11/2026): SP-100 y SP-500 "0-255", ("sp", 200, "test", "0-63"), Río-100 y Río-500
    # "0-63" (704 instancias); réplicas list(range(201, 211)) (120 bloques); 20 s en los dos bancos; puntos PUNTOS_OLIST
    # y PUNTOS_CVRPLIB. Las claves de G2 (cal_, pen_, db_ y fid_) y esos dos puntos no cambian.
    "ev_olist": [("sp", 100, "test", "0-127"), ("sp", 500, "test", "0-127"),
                 ("rio", 100, "test", "0-31"), ("rio", 500, "test", "0-31")],
    "ev_cvrplib_instancias": None, "ev_cvrplib_replicas": [201, 202, 203],
    "ev_presupuesto": 7, "ev_presupuesto_cvrplib": 9, "ev_puntos_olist": [1, 6],
    "ev_puntos_cvrplib": [2, 8],
    "p_supuesto": P_SUPUESTO_DRY_RUN,
}
PERFIL_HUMO = {
    "nombre": "humo", "cal_max_workers": 2, "cal_segundos": 2, "cal_recortar": True,
    "pen_ids": "0-1", "pen_presupuesto": 6, "pen_puntos": [1, 6],
    "factores": (1.0, 1.5), "db_ids": "0-1", "db_presupuesto": 6, "db_puntos": [1, 6],
    "fid_ids": "0", "fid_presupuesto": 6, "fid_puntos_olist": [1, 6],
    "fid_cvrplib_instancias": ["X-n120-k6"], "fid_cvrplib_replicas": [101],
    # CVRPLIB usa 8 s para que el humo ejercite el punto focal del análisis (PUNTO_FOCAL["cvrplib"] = 8).
    "fid_cvrplib_presupuesto": 8, "fid_cvrplib_puntos": [2, 8],
    "ev_olist": [("sp", 100, "test", "0-1"), ("sp", 500, "test", "0-1")],
    "ev_cvrplib_instancias": ["X-n120-k6"], "ev_cvrplib_replicas": [201, 202],
    "ev_presupuesto": 6, "ev_presupuesto_cvrplib": 8, "ev_puntos_olist": [1, 6], "ev_puntos_cvrplib": [2, 8],
    "p_supuesto": 2,
    # I8: campaña de integración, solo en el humo y en campanas_humo/integracion/: los estratos y las instancias que G2
    # no corre con los brazos v3. No entra en ninguna decisión ni en el análisis.
    "integracion_olist": [("sp", 200, "validation", "0"), ("rio", 100, "validation", "0"),
                          ("rio", 500, "validation", "0")],
    "integracion_cvrplib_excluidas": ["X-n120-k6", "X-n351-k40"], "integracion_replicas": [101],
    "integracion_presupuesto_olist": 6, "integracion_puntos_olist": [1, 6],
    "integracion_presupuesto_cvrplib": 8, "integracion_puntos_cvrplib": [2, 8], "integracion_workers": 2,
}


class AbortoG2(Exception):
    """El piloto no cumple una condición de aborto (exit 2)."""

    def __init__(self, motivos):
        super().__init__("; ".join(m["codigo"] for m in motivos))
        self.motivos = motivos


class ErrorOrquestacion(Exception):
    """Falla de un comando o de una precondición; la corrida se puede reanudar (exit 1)."""


class BloquesFallidos(ErrorOrquestacion):
    """Una campaña de la evaluación terminó con bloques sin publicar tras sus reintentos."""

    def __init__(self, texto, bloques):
        super().__init__(texto)
        self.bloques = list(bloques)


# ---------------------------------------------------------------------------
# Rutas y utilidades
# ---------------------------------------------------------------------------

class Rutas:
    def __init__(self, raiz, humo=False):
        self.raiz = Path(raiz)
        self.humo = humo
        self.campanas = self.raiz / (CARPETA_HUMO if humo else "campanas")
        self.g2 = self.campanas / "g2"
        self.evaluacion = self.campanas / "evaluacion"
        self.integracion = self.campanas / "integracion"
        self.log = self.campanas / "orquestacion.log"
        self.condiciones = self.campanas / "condiciones.jsonl"
        self.lock = self.raiz / "campanas" / "orquestacion.lock"      # el mismo candado para humo y real
        base = self.campanas / "resultados" if humo else self.raiz / "resultados"
        self.res_g2 = base / "g2"
        self.res_eval = base / "evaluacion"
        self.operacion = self.res_eval / "operacion"
        self.aborto = self.g2 / "ABORTO_G2.json"
        self.decisiones = self.g2 / "decisiones_g2.json"
        self.inicio_g2 = self.g2 / "INICIO_G2.json"
        self.earli = self.raiz / EARLI_REFERENCIA

    def fase(self, fase):
        return self.g2 if fase == "g2" else self.evaluacion

    def marcador(self, fase, numero, nombre):
        return self.fase(fase) / "pasos" / f"{numero}-{nombre}.ok"

    def verificaciones(self, fase):
        return self.fase(fase) / "verificaciones_previas"

    def npz(self, ciudad, tamano, particion):
        return (self.raiz / "datos_v3" / "olist" / f"olist-{ciudad}-{tamano}-{particion}.npz").as_posix()


def ahora_utc():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sello_utc():
    """Sello de hora UTC para nombres de archivo (con microsegundos, para no repetirse)."""
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")


def sha_archivo(ruta):
    return sha256(Path(ruta).read_bytes()).hexdigest()


def sha_o_nada(ruta):
    return sha_archivo(ruta) if Path(ruta).is_file() else None


def escribir_json(ruta, datos):
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(datos, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def leer_json(ruta):
    return json.loads(Path(ruta).read_text(encoding="utf-8"))


def hashes_documentos(raiz, nombres=DOCUMENTOS_PROTOCOLO):
    """{documento: SHA-256, o None si falta en la raíz}."""
    raiz = Path(raiz)
    return {nombre: sha_o_nada(raiz / nombre) for nombre in nombres}


def hashes_orquestacion():
    """{archivo de ARCHIVOS_ORQUESTACION: SHA-256, o None si todavía no existe}."""
    return {nombre: sha_o_nada(CODIGO / nombre) for nombre in ARCHIVOS_ORQUESTACION}


def estado_git(raiz, ejecutar=subprocess.run):
    """{"commit", "arbol_limpio", "sin_rastrear"} de la raíz; los tres valen None si git no está, falla o tarda,
    o si la raíz no es un repositorio. Nunca lanza.

    `arbol_limpio` mira solo lo rastreado (`--untracked-files=no`): `resultados/` no está ignorada y se escribe antes
    de G3, así que los archivos sin rastrear se listan aparte en `sin_rastrear`. `--no-optional-locks` evita tocar el
    índice mientras corre la orquestación, y GIT_CEILING_DIRECTORIES impide que git suba a un repositorio que contenga
    a la raíz."""
    raiz = Path(raiz).resolve()
    entorno = dict(os.environ, GIT_CEILING_DIRECTORIES=str(raiz.parent))
    ocultar = {"creationflags": CREATE_NO_WINDOW} if os.name == "nt" else {}

    def git(*argumentos):
        r = ejecutar(["git", "--no-optional-locks", "-C", str(raiz), *argumentos], capture_output=True,
                     encoding="utf-8", errors="replace", timeout=30, env=entorno, **ocultar)
        if r.returncode != 0:
            raise subprocess.SubprocessError(f"git {argumentos[0]} terminó con código {r.returncode}")
        return r.stdout or ""

    try:
        commit = git("rev-parse", "HEAD").strip()
        rastreado = git("status", "--porcelain", "--untracked-files=no")
        completo = git("status", "--porcelain")
    except (OSError, subprocess.SubprocessError):
        return {"commit": None, "arbol_limpio": None, "sin_rastrear": None}
    return {"commit": commit or None, "arbol_limpio": not rastreado.strip(),
            "sin_rastrear": [linea[3:] for linea in completo.splitlines() if linea.startswith("?? ")]}


def reenraizar(valor, raiz, origen=RAIZ_DEFECTO):
    """Reemplaza el prefijo del proyecto en todos los textos de una plantilla de configuración."""
    if isinstance(valor, str):
        base = origen.as_posix()
        return raiz.as_posix() + valor[len(base):] if valor.startswith(base) else valor
    if isinstance(valor, list):
        return [reenraizar(v, raiz, origen) for v in valor]
    if isinstance(valor, dict):
        return {k: reenraizar(v, raiz, origen) for k, v in valor.items()}
    return valor


def cifras_earli_pendientes(datos):
    """D-4: las claves de CIFRAS_EARLI que faltan o están vacías en verificacion/earli_referencia.json."""
    pendientes = []
    for ruta in CIFRAS_EARLI:
        valor = datos
        for clave in ruta:
            valor = valor.get(clave) if isinstance(valor, dict) else None
        if valor is None or valor == "" or valor == [] or valor == {}:
            pendientes.append(".".join(ruta))
    return pendientes


def renombrar_con_sello(ruta, plantilla):
    """Mueve ``ruta`` a un nombre libre hecho con ``plantilla`` (que recibe el sello); nunca borra nada."""
    from campana_v3 import _con_reintento
    ruta = Path(ruta)
    sello = sello_utc()
    destino, k = ruta.with_name(plantilla.format(sello=sello)), 1
    while destino.exists():
        k += 1
        destino = ruta.with_name(plantilla.format(sello=f"{sello}-{k}"))
    _con_reintento(lambda: os.rename(ruta, destino))
    return destino


@contextlib.contextmanager
def mantener_despierto(establecer=None):
    """Impide que Windows suspenda el sistema mientras dura el bloque; restaura el estado al salir."""
    if establecer is None:
        if os.name != "nt":
            yield
            return
        import ctypes
        funcion = ctypes.windll.kernel32.SetThreadExecutionState
        funcion.argtypes = [ctypes.c_uint]
        funcion.restype = ctypes.c_uint
        establecer = funcion
    establecer(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)
    try:
        yield
    finally:
        establecer(ES_CONTINUOUS)


def opciones_cli(opciones):
    """Las opciones registradas como argumentos de la línea de comandos (para relanzar desacoplado)."""
    extra = []
    for clave in ("sin_humo", "forzar_condiciones", "permitir_arbol_sucio", "aceptar_bloques_fallidos"):
        if opciones.get(clave):
            extra.append("--" + clave.replace("_", "-"))
    for clave in ("codigo_distinto_registrado", "datos_olist"):
        if opciones.get(clave) is not None:
            extra += ["--" + clave.replace("_", "-"), str(opciones[clave])]
    return extra


def comando_desacoplado(raiz, accion, python=None, extra=()):
    return [python or sys.executable, str(Path(__file__).resolve()), "--raiz", str(raiz), *extra, accion]


def desacoplar(raiz, accion, popen=subprocess.Popen, python=None, extra=()):
    """Relanza el orquestador separado de la consola y de la sesión actuales. Devuelve (pid, ruta del registro)."""
    rutas = Rutas(raiz)
    rutas.campanas.mkdir(parents=True, exist_ok=True)
    registro = rutas.campanas / "orquestacion_stdout.log"
    comando = comando_desacoplado(raiz, accion, python, extra)
    entorno = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
    opciones = {"creationflags": DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP} if os.name == "nt" \
        else {"start_new_session": True}
    with open(registro, "ab") as salida:
        proceso = popen(comando, stdin=subprocess.DEVNULL, stdout=salida, stderr=subprocess.STDOUT,
                        close_fds=True, cwd=str(CODIGO), env=entorno, **opciones)
    return proceso.pid, registro


def ejecutar_comando(comando, cwd, registrar):
    """Corre un comando, reenvía su salida línea a línea y devuelve el código de salida."""
    from campana_v3 import matar_arbol
    entorno = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
    ocultar = {"creationflags": CREATE_NO_WINDOW} if os.name == "nt" else {}
    proceso = subprocess.Popen([str(c) for c in comando], cwd=str(cwd), env=entorno, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", **ocultar)
    try:
        for linea in proceso.stdout:
            registrar(linea.rstrip())
        return proceso.wait()
    finally:
        if proceso.poll() is None:
            matar_arbol(proceso.pid)


def _verificacion_real(raiz):
    import condiciones_v3
    return condiciones_v3.verificacion_previa(condiciones_v3.SEGUNDOS_VERIFICACION_PREVIA, raiz)


def _muestreador_real(ruta):
    import condiciones_v3
    return condiciones_v3.Muestreador(ruta)


def _energia_real():
    from campana_v3 import estado_energia
    return estado_energia()


# ---------------------------------------------------------------------------
# Brazos y configuraciones (funciones puras)
# ---------------------------------------------------------------------------

def sufijo_nivel(nivel):
    return "+cal" if nivel == "calibrada" else ""


def brazo_def(nivel):
    return "hgs" + sufijo_nivel(nivel)


def brazos_olist(nivel, con_verificacion=False):
    """Brazos por defecto de Olist con los nombres del nivel de penalización L.

    Con `con_verificacion` se agrega el HGS-def del otro nivel como brazo de verificación (protocolo 5)."""
    from campana_v3 import BRAZOS_BASE_HGS
    sufijo = sufijo_nivel(nivel)
    brazos = [brazo_def(nivel), *(b + sufijo for b in BRAZOS_BASE_HGS),
              "acs", "km1-acs", "db1-acs", "rc1-acs", "clarke-wright-dirigido"]
    if con_verificacion:
        brazos.append(brazo_def("20" if nivel == "calibrada" else "calibrada"))
    return brazos


def brazos_cvrplib():
    from campana_v3 import BRAZOS_CVRPLIB
    return list(BRAZOS_CVRPLIB)


def brazo_dbscan(nivel):
    return "db8-hgs" + sufijo_nivel(nivel)


def _config_olist(rutas, estratos, brazos, *, presupuesto, puntos, eps, workers, semilla, condiciones, familia=None):
    config = {
        "banco": "olist",
        "estratos": [{"npz": rutas.npz(ciudad, tamano, particion), "ids": ids}
                     for ciudad, tamano, particion, ids in estratos],
        "brazos": list(brazos), "presupuesto_s": presupuesto, "puntos_control": list(puntos),
        "eps_factor": eps, "workers": workers, "semilla_orden": semilla, "condiciones": condiciones,
        "calentamiento": True,
    }
    if familia is not None:
        config["familia_primaria"] = familia
    return config


def config_calibracion(rutas, banco, perfil=PERFIL_REAL):
    plantilla = rutas.raiz / "piloto_g2" / f"calibracion_{banco}.json"
    if not plantilla.is_file():
        raise ErrorOrquestacion(f"falta la plantilla {plantilla}")
    config = reenraizar(json.loads(plantilla.read_text(encoding="utf-8-sig")), rutas.raiz)
    if perfil["cal_recortar"]:                      # humo: 2 instancias por banco
        if banco == "olist":
            config["estratos"] = [{**config["estratos"][0], "ids": "0-1"}]
        else:
            config["instancias"] = config["instancias"][:2]
    return config


def config_penalizacion(rutas, p_olist, perfil=PERFIL_REAL):
    ids = perfil["pen_ids"]
    return _config_olist(
        rutas, [("sp", 500, "validation", ids), ("sp", 100, "validation", ids)], ["hgs", "hgs+cal"],
        presupuesto=perfil["pen_presupuesto"], puntos=perfil["pen_puntos"], eps=1.0, workers=p_olist,
        semilla=SEMILLA_ORDEN["penalizacion"],
        condiciones="Piloto G2: nivel de penalización de Olist (protocolo, sección 5). HGS-def con nivel 20 y calibrado, "
                    f"validación SP-500 y SP-100, ids {ids}, {perfil['pen_presupuesto']} s.")


def config_dbscan(rutas, factor, nivel, p_olist, perfil=PERFIL_REAL):
    return _config_olist(
        rutas, [("sp", 100, "validation", perfil["db_ids"])], [brazo_dbscan(nivel)],
        presupuesto=perfil["db_presupuesto"], puntos=perfil["db_puntos"], eps=factor, workers=p_olist,
        semilla=SEMILLA_ORDEN_DBSCAN[factor],
        condiciones=f"Piloto G2: elección del factor de DBSCAN (protocolo, sección 10). Factor {factor}.")


def config_fidelidad_olist(rutas, nivel, p_olist, factor, perfil=PERFIL_REAL):
    ids = perfil["fid_ids"]
    return _config_olist(
        rutas, [("sp", 100, "validation", ids), ("sp", 500, "validation", ids)], brazos_olist(nivel),
        presupuesto=perfil["fid_presupuesto"], puntos=perfil["fid_puntos_olist"], eps=factor, workers=p_olist,
        semilla=SEMILLA_ORDEN["fidelidad_olist"],
        condiciones="Piloto G2: fidelidad del tratamiento, tiempos de preparación y errores con todos los brazos de Olist.")


def config_fidelidad_cvrplib(p_cvrplib, perfil=PERFIL_REAL):
    return {
        "banco": "cvrplib", "instancias": list(perfil["fid_cvrplib_instancias"]),
        "replicas": list(perfil["fid_cvrplib_replicas"]),
        "brazos": brazos_cvrplib(), "presupuesto_s": perfil["fid_cvrplib_presupuesto"],
        "puntos_control": list(perfil["fid_cvrplib_puntos"]), "eps_factor": 1.0,
        "workers": p_cvrplib, "semilla_orden": SEMILLA_ORDEN["fidelidad_cvrplib"],
        "condiciones": "Piloto G2: fidelidad del tratamiento con todos los brazos de CVRPLIB; semillas 101 y 102, "
                       "fuera de la evaluación.",
        "calentamiento": True,
    }


def exigir_puntos_en_presupuesto(config):
    """Enmienda c10.25: una configuración de evaluación no puede traer un punto de control mayor que su presupuesto.

    `campana_v3.normalizar_config` no lo comprueba y `analizar_v3.construir_puntos` recorta la lectura al presupuesto
    (B5): con 7 s y el punto 20, la lectura del final de la corrida se publicaría como «a 20 s». Devuelve la
    configuración."""
    fuera = [t for t in config["puntos_control"] if t > config["presupuesto_s"]]
    if fuera:
        raise ErrorOrquestacion(
            f"la configuración de evaluación de {config['banco']} trae puntos de control {fuera} mayores que su "
            f"presupuesto de {config['presupuesto_s']} s (enmienda c10.25): esas lecturas se harían al final de la "
            "corrida y se publicarían con el nombre de un punto que la corrida no alcanza")
    return config


def config_eval_cvrplib(p_cvrplib, perfil=PERFIL_REAL):
    from campana_v3 import INSTANCIAS_CVRPLIB
    instancias = perfil["ev_cvrplib_instancias"] or list(INSTANCIAS_CVRPLIB)
    replicas = list(perfil["ev_cvrplib_replicas"])
    return exigir_puntos_en_presupuesto({
        "banco": "cvrplib", "instancias": list(instancias), "replicas": replicas,
        "brazos": brazos_cvrplib(), "presupuesto_s": perfil["ev_presupuesto_cvrplib"],
        "puntos_control": list(perfil["ev_puntos_cvrplib"]), "eps_factor": 1.0,
        "workers": p_cvrplib, "semilla_orden": SEMILLA_ORDEN["evaluacion_cvrplib"],
        "condiciones": f"Evaluación v3 CVRPLIB X: {len(instancias)} instancias, réplicas {min(replicas)} a "
                       f"{max(replicas)}, flota ajustada, factor de DBSCAN 1,0."
                       if perfil["nombre"] == "real" else "HUMO: evaluación reducida de integración, sin valor científico.",
        "calentamiento": True,
    })


def config_eval_olist(rutas, decisiones, perfil=PERFIL_REAL):
    nivel, familia = decisiones["nivel_penalizacion"], decisiones["familia_primaria"]
    return exigir_puntos_en_presupuesto(_config_olist(
        rutas, perfil["ev_olist"],
        brazos_olist(nivel, con_verificacion=True), presupuesto=perfil["ev_presupuesto"],
        puntos=perfil["ev_puntos_olist"],
        eps=decisiones["eps_factor"], workers=decisiones["P_olist"], semilla=SEMILLA_ORDEN["evaluacion_olist"],
        condiciones=(f"Evaluación v3 Olist (protocolo 4.2): nivel de penalización {nivel}, factor de DBSCAN "
                     f"{decisiones['eps_factor']}, decisiones de G2." if perfil["nombre"] == "real"
                     else "HUMO: evaluación reducida de integración, sin valor científico."), familia=familia))


def config_integracion_olist(rutas, nivel, eps, workers, perfil=PERFIL_HUMO):
    """I8: una instancia de validación de SP-200, Río-100 y Río-500 con todos los brazos del nivel del G2 del humo."""
    return _config_olist(
        rutas, perfil["integracion_olist"], brazos_olist(nivel, con_verificacion=True),
        presupuesto=perfil["integracion_presupuesto_olist"], puntos=perfil["integracion_puntos_olist"], eps=eps,
        workers=workers, semilla=SEMILLA_ORDEN["integracion_olist"],
        condiciones="HUMO: integración de los estratos de Olist que G2 no corre (I8); sin valor científico.")


def config_integracion_cvrplib(workers, perfil=PERFIL_HUMO):
    """I8: las instancias de CVRPLIB que G2 no corre, con la réplica 101 y todos los brazos."""
    from campana_v3 import INSTANCIAS_CVRPLIB
    return {
        "banco": "cvrplib",
        "instancias": [i for i in INSTANCIAS_CVRPLIB if i not in perfil["integracion_cvrplib_excluidas"]],
        "replicas": list(perfil["integracion_replicas"]), "brazos": brazos_cvrplib(),
        "presupuesto_s": perfil["integracion_presupuesto_cvrplib"],
        "puntos_control": list(perfil["integracion_puntos_cvrplib"]), "eps_factor": 1.0, "workers": workers,
        "semilla_orden": SEMILLA_ORDEN["integracion_cvrplib"],
        "condiciones": "HUMO: integración de las instancias de CVRPLIB que G2 no corre (I8); sin valor científico.",
        "calentamiento": True,
    }


# ---------------------------------------------------------------------------
# Decisiones y abortos de G2
# ---------------------------------------------------------------------------

def _ag():
    import analizar_piloto_g2
    return analizar_piloto_g2


def _cs():
    import calcular_sigma_g2
    return calcular_sigma_g2


def _tasa_texto(decision, brazo):
    """`0.875 (14 de 16)` para la factibilidad a 20 s de un nivel en la decisión del paso 2."""
    tasa, cuenta = decision["tasa_factible_20s"][brazo], decision["factibles_20s"][brazo]
    return f"{'sin datos' if tasa is None else f'{tasa:.3f}'} ({cuenta['factibles']} de {cuenta['n']})"


def componer_decisiones(ag, *, calibraciones, penalizacion, dbscan, fidelidad, nivel_penalizacion=None):
    """Decisiones de G2 con cada piloto por separado (`analizar_piloto_g2.decisiones_por_piloto`) y el brazo de DBSCAN
    del nivel elegido en el paso 2 (registro c3). Cada argumento es una lista de campañas cargadas con `cargar_campana`.

    Revisión 3.5: `eventos_32b` y `desbordes` de todos los brazos de los pilotos, y decisiones con lecturas
    certificadas. Auditoría previa a G2: la regla de 20 s del nivel (I10), las colonias medidas de ACS-def (I3), la
    fidelidad completa (R17) y las tablas de lectura de R8."""
    return ag.decisiones_por_piloto(campanas_calibracion=calibraciones, campanas_penalizacion=penalizacion,
                                    campanas_dbscan=dbscan, campanas_fidelidad=fidelidad,
                                    nivel_penalizacion=nivel_penalizacion)


def decisiones_finales(resultado, p_olist, p_cvrplib):
    """Valores que consume la evaluación. Falla si faltan datos para decidir."""
    penal, factor = resultado["penalizacion_olist"], resultado["factor_dbscan"]
    faltan = [n for n, d in (("penalización", penal), ("factor de DBSCAN", factor)) if d.get("estado") != "decidido"]
    if faltan:
        raise ErrorOrquestacion(f"no hay datos para decidir: {', '.join(faltan)}")
    nivel = "calibrada" if penal["brazo_elegido"] == "hgs+cal" else "20"
    return {
        "P_olist": p_olist, "P_cvrplib": p_cvrplib, "nivel_penalizacion": nivel,
        "brazo_hgs_def": penal["brazo_elegido"], "eps_factor": factor["factor_elegido"],
        "familia_primaria": resultado["familia_primaria"],
        "contrastes_acs_a_secundarios": resultado["contrastes_acs_a_secundarios"],
    }


def _replica(fila):
    for clave in ("semilla_replica", "semilla"):
        if fila.get(clave) is not None:
            return fila[clave]
    return None


def _corrida(fila):
    """`instancia__s<réplica>/brazo`, como el bloque y el brazo de campana_v3 (no colapsa réplicas)."""
    return f"{fila['instancia']}__s{_replica(fila)}/{fila['metodo']}"


def _registro_32b(fila):
    a = (fila.get("detalle") or {}).get("aritmetica_32b")
    return a if isinstance(a, dict) else None


def corridas_con_eventos_32b(filas):
    """{"poblacion", "srex", "r1", "r2"}: corridas (`instancia__s<réplica>/brazo`) con un evento de población, con algún
    evento de SREX o con alguna activación de R1 o de R2, según su registro de 32 bits."""
    resultado = {"poblacion": set(), "srex": set(), "r1": set(), "r2": set()}
    for fila in filas:
        a = _registro_32b(fila)
        if a is None:
            continue
        if (a.get("poblacion") or {}).get("evento") is not None:
            resultado["poblacion"].add(_corrida(fila))
        for tipo in ("srex", "r1", "r2"):
            if int((a.get(tipo) or {}).get("n") or 0) > 0:
                resultado[tipo].add(_corrida(fila))
    return {tipo: sorted(corridas) for tipo, corridas in resultado.items()}


def _motivos_desborde(filas):
    """Motivo `desborde_detectado` si alguna fila, de cualquier brazo, tiene un evento de población (revisión 3.5: sin
    la exención de RS8 de la revisión 3.4)."""
    desbordes = sorted({_corrida(f) for f in filas if (f.get("detalle") or {}).get("desborde_detectado")})
    if not desbordes:
        return []
    return [{"codigo": "desborde_detectado", "detalle": f"{len(desbordes)} corridas", "corridas": desbordes[:30]}]


def _motivos_p(p_olist, p_cvrplib):
    return [{"codigo": "p_menor_que_2", "detalle": f"P de {banco} = {valor}"}
            for banco, valor in (("olist", p_olist), ("cvrplib", p_cvrplib)) if P_FIJO is None and valor < P_MINIMO]


def motivos_aborto(*, filas, filas_penalizacion, p_olist, p_cvrplib, brazo_hgs_def):
    """Condiciones de aborto del paso 6 (las de bloques fallidos y condiciones se detectan al ejecutar cada campaña).

    Revisión 3.5: un evento de población aborta en cualquier brazo, y la factibilidad de HGS-def a 20 s solo cuenta
    lecturas certificadas (una corrida es factible solo con una solución de la traza a más tardar en min(20, t_cert):
    `analizar_piloto_g2.tasa_factible_certificada`, la misma cuenta de la regla de 20 s del paso 2, I10). D-2: la
    semilla factible insuficiente ya no aborta (ver `avisos_semilla`). Enmienda c10.23: con FACTIBILIDAD_20S_ABORTA =
    False, la factibilidad a 20 s tampoco (ver `avisos_factibilidad_20s`); sin datos se sigue abortando."""
    motivos = _motivos_desborde(filas)
    tasa = _ag().tasa_factible_certificada(filas_penalizacion, brazo_hgs_def, "sp-500", 20.0)
    if not tasa["n"]:
        motivos.append({"codigo": "sin_datos_factibilidad_hgs_def",
                        "detalle": f"no hay corridas de {brazo_hgs_def} en SP-500 validación"})
    elif tasa["tasa"] < UMBRAL_FACTIBILIDAD_ABORTO and FACTIBILIDAD_20S_ABORTA:
        motivos.append({"codigo": "hgs_def_infactible_a_20s",
                        "detalle": f"{brazo_hgs_def} factible en {tasa['tasa']:.3f} de {tasa['n']} instancias de SP-500 "
                                   f"validación a 20 s (mínimo {UMBRAL_FACTIBILIDAD_ABORTO})"})
    motivos += _motivos_p(p_olist, p_cvrplib)
    return motivos


def avisos_factibilidad_20s(filas_penalizacion, brazo_hgs_def):
    """Enmienda c10.23: si HGS-def del nivel elegido queda por debajo de UMBRAL_FACTIBILIDAD_ABORTO a 20 s, con la misma
    cuenta del aborto del paso 6, es una advertencia que se registra en decisiones_g2.json y en INFORME_G2.md."""
    if FACTIBILIDAD_20S_ABORTA:
        return []
    tasa = _ag().tasa_factible_certificada(filas_penalizacion, brazo_hgs_def, "sp-500", 20.0)
    if not tasa["n"] or tasa["tasa"] >= UMBRAL_FACTIBILIDAD_ABORTO:
        return []
    return [{"codigo": "hgs_def_infactible_a_20s",
             "detalle": f"{brazo_hgs_def} factible a 20 s en {tasa['factibles']} de {tasa['n']} instancias de SP-500 "
                        f"validación (mínimo {UMBRAL_FACTIBILIDAD_ABORTO}; no aborta, enmienda c10.23)"}]


def avisos_semilla(fidelidad, familia):
    """D-2 (decisión del autor del 24/11/2026): un brazo sembrado de la familia primaria con semilla factible en menos de
    UMBRAL_SEMILLA_ABORTO de sus corridas del piloto de fidelidad, en el estrato donde es primario (F3), es una
    advertencia que se registra en decisiones_g2.json, no un aborto. El análisis primario ya es por intención de tratar
    y el rótulo de entrega parcial se decide con la evaluación."""
    pares = {(f["estrato"], b) for f in familia for b in (f["tratamiento"], f["control"])
             if b not in ("hgs", "hgs+cal", "acs")}
    return [{"codigo": "semilla_factible_insuficiente",
             "detalle": f"{f['brazo']} en {f['estrato']}: {f['tasa_semilla_factible']:.3f} de {f['n']} corridas con "
                        f"semilla factible (menos de {UMBRAL_SEMILLA_ABORTO}; no aborta, D-2)"}
            for f in fidelidad if (f["estrato"], f["brazo"]) in pares and f["tasa_semilla_factible"] < UMBRAL_SEMILLA_ABORTO]


def informe_g2(ag, resultado, finales, sigma=None):
    """INFORME_G2.md: las secciones 1 a 6 de `analizar_piloto_g2.informe`, la 7 (decisiones que se escriben en la
    evaluación), la 8 (procedencia, custodia e intentos conservados, I10) y la 9 (σ del registro c6, I11)."""
    texto = ag.informe(resultado)
    extra = ["", "## 7. Decisiones que se escriben en la evaluación", "",
             f"- P en Olist: {finales['P_olist']}; P en CVRPLIB: {finales['P_cvrplib']}"
             + (" (fijado por la enmienda c10.21; las calibraciones medidas están en la sección 8)."
                if P_FIJO is not None else "."),
             f"- Nivel de penalización de Olist: {finales['nivel_penalizacion']} (HGS-def: `{finales['brazo_hgs_def']}`).",
             f"- Factor de DBSCAN: {finales['eps_factor']:g}.",
             f"- Contrastes de la familia primaria: {len(finales['familia_primaria'])}; "
             f"pasan a secundarios por la regla de ACS: {len(finales['contrastes_acs_a_secundarios'])}.", ""]
    avisos = resultado.get("advertencias_g2") or []
    if avisos:
        extra += ["Advertencias que no abortan G2 (D-2 para la semilla factible, c10.23 para HGS-def a 20 s):", ""]
        extra += [f"- `{a['codigo']}`: {a['detalle']}" for a in avisos] + [""]
    intentos = resultado.get("calibracion_intentos") or {}
    procedencia = resultado.get("procedencia") or {}
    if intentos or procedencia:
        extra += ["## 8. Procedencia y custodia", ""]
        for banco, lista in intentos.items():
            extra.append(f"- Calibración de {banco}: {len(lista)} intentos, "
                         + ", ".join(f"{i['archivo'].rsplit('/', 1)[-1]} (coherente: "
                                     f"{'sí' if i.get('coherente') else 'no'})" for i in lista) + ".")
        if procedencia:
            git = procedencia.get("git") or {}
            extra += [f"- Commit: `{git.get('commit')}`; árbol limpio: {git.get('arbol_limpio')}.",
                      f"- Huella del código: `{procedencia.get('huella_codigo')}`.",
                      f"- Campañas de G2 exportadas: {len(procedencia.get('exportaciones_g2') or {})}, con su ZIP y su "
                      "SHA-256 en `decisiones_g2.json` (`procedencia.exportaciones_g2`)."]
            archivadas = sorted(n for n, c in (procedencia.get("campanas") or {}).items() if c.get("archivada"))
            abortos = sorted(Path(r).name for r in procedencia.get("abortos_archivados") or {})
            extra += ["- Intentos (I10): se conservan todos y cuenta el último completo; un paso solo se repite por un "
                      "motivo operativo o un error de ejecución, nunca por sus resultados.",
                      "- Campañas archivadas, que no cuentan para las decisiones: "
                      + (", ".join(archivadas) if archivadas else "ninguna") + ".",
                      "- Abortos anteriores archivados: " + (", ".join(abortos) if abortos else "ninguno") + "."]
        extra.append("")
    if sigma is not None:
        extra += _cs().informe(sigma)
    return texto.rstrip("\n") + "\n" + "\n".join(extra)


def faltantes_analisis(carpeta):
    """Salidas esperadas de analizar_v3 que no están en `carpeta` (incluye al menos una figura PNG)."""
    carpeta = Path(carpeta)
    faltan = [n for n in ANALISIS_ESPERADO if not (carpeta / n).is_file()]
    if not any(carpeta.glob("*.png")):
        faltan.append("*.png (figuras)")
    return faltan


def vaciar_carpeta_analisis(carpeta):
    """Borra `carpeta` con todo su contenido para que una pasada del análisis no herede archivos de otra (L3).

    Solo acepta las carpetas `analisis` del orquestador (la salida de analizar_v3 y su copia en resultados). Si un
    archivo está abierto en otro programa (en Windows, por ejemplo, un CSV en Excel), falla con un error reanudable."""
    carpeta = Path(carpeta)
    if carpeta.name != "analisis":
        raise ErrorOrquestacion(f"no se vacía {carpeta}: no es una carpeta de análisis")
    try:
        if carpeta.exists():
            shutil.rmtree(carpeta)
    except OSError as error:
        raise ErrorOrquestacion(f"no se pudo vaciar {carpeta} ({error}); "
                                "cierre los archivos abiertos y reanude") from error


def resumen_comando(comando):
    """`campana_v3.py ejecutar evaluacion/olist` en lugar de la línea completa."""
    comando = [str(c) for c in comando]
    script = Path(comando[1]).name
    texto = [script]
    if script == "campana_v3.py":
        texto.append(comando[2])
    for clave in ("--root", "--salida"):
        if clave in comando:
            destino = Path(comando[comando.index(clave) + 1])
            texto.append(f"{destino.parent.name}/{destino.name}"
                         if destino.parent.name in ("g2", "evaluacion", "integracion") else destino.name)
            break
    return " ".join(texto)


def huella_codigo():
    """Hash del código que el humo valida: alcances de ejecución y análisis, y el de la orquestación (el orquestador,
    analizar_piloto_g2.py, condiciones_v3.py y calcular_sigma_g2.py)."""
    import campana_v3
    datos = {"ejecucion": campana_v3.hashes_codigo(), "analisis": campana_v3.hashes_analisis(),
             "orquestacion": hashes_orquestacion()}
    return sha256(json.dumps(datos, sort_keys=True).encode("utf-8")).hexdigest()


def _bloques_sin_publicar(carpeta):
    """Ids de los bloques del plan de una campaña sin final/READY.json."""
    plan = leer_json(Path(carpeta) / "PLAN_V3.json")
    return [b["id"] for b in plan["bloques"]
            if not (Path(carpeta) / "bloques" / b["id"] / "final" / "READY.json").is_file()]


def _diferencias_hashes(etiqueta, de_g2, de_evaluacion):
    diferencias = []
    for nombre in sorted(set(de_g2) | set(de_evaluacion)):
        a, b = de_g2.get(nombre), de_evaluacion.get(nombre)
        if a != b:
            diferencias.append(f"{etiqueta}: {nombre}: G2 {str(a)[:12] if a else 'ausente'}, "
                               f"evaluación {str(b)[:12] if b else 'ausente'}")
    return diferencias


# ---------------------------------------------------------------------------
# Orquestador
# ---------------------------------------------------------------------------

class Orquestador:
    def __init__(self, raiz, dry_run=False, runner=ejecutar_comando, python=None, congelada=CONGELADA_DEFECTO,
                 salida=None, humo=False, huella=None, git=None, verificacion=None, muestreador=None, energia=None,
                 opciones=None, espera_corriente_s=ESPERA_CORRIENTE_S):
        self.raiz = Path(raiz)
        self.es_humo = humo
        self.perfil = PERFIL_HUMO if humo else PERFIL_REAL
        self.rutas = Rutas(raiz, humo=humo)
        self.dry = dry_run
        self.runner = runner
        self.python = python or sys.executable
        self.congelada = Path(congelada)
        self.salida = salida or (lambda texto: print(texto, flush=True))
        self.huella = huella or huella_codigo
        self.git = git or estado_git          # raíz -> {"commit", "arbol_limpio", "sin_rastrear"} (F4)
        # I4: verificación previa (raíz -> {"ok", "motivos", "medidas"}), muestreador (ruta -> objeto con iniciar() y
        # detener()) y lectura de la corriente (-> {"ac", ...} o None). Las pruebas los inyectan.
        self.verificacion = verificacion or _verificacion_real
        self.muestreador = muestreador or _muestreador_real
        self.energia = energia or _energia_real
        self.opciones = {**OPCIONES_DEFECTO, **(opciones or {})}
        self.espera_corriente_s = espera_corriente_s
        self.datos = {}
        self.registro = []          # comandos ejecutados: {"comando", "rc", "segundos"}
        self.advertencias = []
        self.fallos = []
        self.verificacion_actual = None
        self._muestreo_activo = False
        self._aviso_registro = False

    def como_humo(self):
        """Orquestador gemelo con el perfil de humo (mismo runner, intérprete, salida, lecturas y opciones)."""
        return Orquestador(self.raiz, dry_run=self.dry, runner=self.runner, python=self.python,
                           congelada=self.congelada, salida=self.salida, humo=True, huella=self.huella, git=self.git,
                           verificacion=self.verificacion, muestreador=self.muestreador, energia=self.energia,
                           opciones=self.opciones, espera_corriente_s=self.espera_corriente_s)

    def _rel(self, ruta):
        ruta = Path(ruta)
        try:
            return ruta.relative_to(self.raiz).as_posix()
        except ValueError:
            return ruta.as_posix()

    # -- registro ------------------------------------------------------
    def log(self, texto):
        """R4: una línea con la hora UTC y su desfase; un archivo bloqueado no detiene nada (se avisa una vez)."""
        linea = f"{ahora_utc()} {texto}"
        self.salida(("[dry-run] " + linea) if self.dry else linea)
        if self.dry:
            return
        try:
            self.rutas.campanas.mkdir(parents=True, exist_ok=True)
            with open(self.rutas.log, "a", encoding="utf-8") as archivo:
                archivo.write(linea + "\n")
        except OSError as error:
            if not self._aviso_registro:
                self._aviso_registro = True
                self.salida(f"AVISO: no se pudo escribir {self.rutas.log} ({error}); el registro sigue solo en la salida")

    def _advertir(self, texto):
        self.advertencias.append(texto)
        self.log("ADVERTENCIA " + texto)

    # -- comandos ------------------------------------------------------
    def cmd_campana(self, *args):
        return [self.python, str(CODIGO / "campana_v3.py"), *map(str, args)]

    def correr(self, comando):
        """Ejecuta un comando (o solo lo imprime en --dry-run) y devuelve su código de salida."""
        self.log("$ " + " ".join(f'"{c}"' if " " in str(c) else str(c) for c in comando))
        if self.dry:
            return 0
        inicio = time.monotonic()
        codigo = self.runner(comando, CODIGO, self.log)
        self.registro.append({"comando": resumen_comando(comando), "rc": codigo,
                              "segundos": round(time.monotonic() - inicio, 1)})
        return codigo

    def exigir(self, comando, que):
        codigo = self.correr(comando)
        if codigo != 0:
            raise ErrorOrquestacion(f"{que} terminó con código {codigo}")

    def escribir_config(self, ruta, config):
        self.log(f"configuración {ruta}:")
        for linea in json.dumps(config, indent=2, ensure_ascii=False).splitlines():
            self.salida("    " + linea)
        if not self.dry:
            escribir_json(ruta, config)

    # -- pasos ---------------------------------------------------------
    def paso(self, fase, numero, nombre, funcion):
        marcador = self.rutas.marcador(fase, numero, nombre)
        clave = f"{fase}:{numero}-{nombre}"
        if marcador.is_file():
            self.datos[clave] = json.loads(marcador.read_text(encoding="utf-8"))
            self.log(f"paso {clave}: ya hecho, se omite")
            return self.datos[clave]
        self.log(f"paso {clave}: inicio")
        inicio = time.monotonic()
        payload = funcion() or {}
        self.datos[clave] = payload
        if not self.dry:
            escribir_json(marcador, {"terminado_utc": ahora_utc(), "segundos": round(time.monotonic() - inicio, 1),
                                     **payload})
        self.log(f"paso {clave}: listo en {time.monotonic() - inicio:.0f} s")
        return payload

    def preparar(self, banco, carpeta, config, carpeta_configs):
        """Escribe la configuración y prepara la campaña (si ya existe su plan, la reutiliza)."""
        ruta_config = Path(carpeta_configs) / f"{carpeta.name}.json"
        self.escribir_config(ruta_config, config)
        if (carpeta / "PLAN_V3.json").is_file():
            self.log(f"la campaña {carpeta.name} ya está preparada, se reutiliza")
            return
        self.exigir(self.cmd_campana("preparar", "--banco", banco, "--salida", carpeta, "--config", ruta_config),
                    f"preparar {carpeta.name}")

    def ejecutar(self, carpeta):
        """`campana_v3 ejecutar`, después de esperar a que haya corriente (I5)."""
        self._esperar_corriente()
        return self.correr(self.cmd_campana("ejecutar", "--root", carpeta, "--terminar-huerfanos"))

    # -- condiciones de la máquina (I4 e I5) ------------------------------
    def _esperar_corriente(self):
        """I5: antes de lanzar una ronda de bloques, espera a que vuelva la corriente; no cuenta como fallo. Sin lectura
        (None) o con un estado desconocido no espera: ahí rige la marca de cada bloque."""
        if self.dry:
            return
        desde = None
        while True:
            lectura = self.energia()
            if not (isinstance(lectura, dict) and lectura.get("ac") == 0):
                if desde is not None:
                    self.log(f"volvió la corriente (sin corriente desde {desde}); se retoma")
                return
            if desde is None:
                desde = ahora_utc()
                self._advertir(f"sin corriente (batería {lectura.get('bateria_pct')} %): no se lanza ninguna ronda de "
                               "bloques hasta que vuelva")
            time.sleep(self.espera_corriente_s)

    @contextlib.contextmanager
    def _muestreo(self):
        """I4: el muestreador de condiciones.jsonl corre mientras dura el bloque (una vez, aunque se aniden)."""
        if self.dry or self._muestreo_activo:
            yield
            return
        muestreador = None
        try:
            self.rutas.campanas.mkdir(parents=True, exist_ok=True)
            muestreador = self.muestreador(self.rutas.condiciones)
            muestreador.iniciar()
        except Exception as error:  # noqa: BLE001  (sin muestreo se sigue: las filas traen sus propias lecturas)
            self._advertir(f"no se pudo iniciar el muestreo de condiciones ({error!r})")
            muestreador = None
        self._muestreo_activo = True
        try:
            yield
        finally:
            self._muestreo_activo = False
            if muestreador is not None:
                with contextlib.suppress(Exception):
                    muestreador.detener()

    def _segundos_verificacion(self):
        try:
            import condiciones_v3
            return condiciones_v3.SEGUNDOS_VERIFICACION_PREVIA
        except ImportError:
            return 60

    def _verificacion_previa(self, fase):
        """I4: verificación previa de la máquina, con su instantánea en <fase>/verificaciones_previas/. Si falla, la
        fase no arranca (salvo en humo, donde solo se registra); --forzar-condiciones la salta y queda registrado."""
        carpeta = self.rutas.verificaciones(fase)
        if self.dry:
            self.log(f"se correría la verificación previa de la máquina ({self._segundos_verificacion()} s: ocupación, "
                     f"corriente, disco, RAM y OneDrive) y se guardaría su instantánea en {carpeta}; si falla, "
                     "no se arranca (salvo --forzar-condiciones, que queda registrado)")
            return None
        if self.opciones["forzar_condiciones"] and not self.es_humo:
            resultado = {"ok": None, "forzada": True, "motivos": [], "medidas": None}
            self._advertir("verificación previa omitida por --forzar-condiciones (queda registrado)")
        else:
            self.log("verificación previa de la máquina: midiendo (no use el equipo)...")
            resultado = {**self.verificacion(self.raiz), "forzada": False}
        resultado.update(tiempo_utc=ahora_utc(), fase=fase)
        ruta = carpeta / f"verificacion-{sello_utc()}.json"
        escribir_json(ruta, resultado)
        self.verificacion_actual = {**resultado, "archivo": self._rel(ruta), "sha256": sha_archivo(ruta)}
        if resultado.get("ok") is False:
            texto = "; ".join(resultado.get("motivos") or []) or "sin motivo"
            if self.es_humo:
                self._advertir(f"verificación previa de la máquina no superada (en humo solo se registra): {texto}")
            else:
                raise ErrorOrquestacion(f"la verificación previa de la máquina falló: {texto}. Deje la máquina limpia "
                                        "(LEEME_EJECUCION.md, sección 1) o relance con --forzar-condiciones, que "
                                        "queda registrado")
        elif resultado.get("ok"):
            self.log("verificación previa de la máquina: OK")
        return self.verificacion_actual

    def _marcas(self, carpeta):
        """I5: marcas de condiciones de los bloques publicados de una campaña y su resumen."""
        import condiciones_v3
        bloques = condiciones_v3.marcas_campana(carpeta, condiciones_v3.leer_muestras(self.rutas.condiciones))
        return {"bloques": bloques, "resumen": condiciones_v3.resumen_marcas(bloques)}

    def _escribir_marcas(self, carpeta, marcas, **extra):
        import condiciones_v3
        escribir_json(Path(carpeta) / "marcas_condiciones.json", {
            "campana": self._rel(carpeta), "tiempo_utc": ahora_utc(),
            "plan_sha256": sha_archivo(Path(carpeta) / "PLAN_V3.json"), **marcas["resumen"],
            "umbrales": condiciones_v3.umbrales_condiciones(), **extra, "bloques": marcas["bloques"]})

    # -- G2 ------------------------------------------------------------
    def ejecutar_piloto(self, carpeta):
        """Ejecuta un piloto: un bloque fallido aborta G2, un evento de población en cualquier brazo también y una
        campaña contaminada también (I5).

        Revisión 3.5: los eventos de SREX y las activaciones de R1 y R2 se escriben como ADVERTENCIA y no abortan.
        I5: antes de calcular ninguna decisión, una campaña con batería o suspensión en algún bloque, o con más de 10 %
        de sus bloques marcados, se archiva como <nombre>-contaminada-<utc> y G2 aborta con condiciones_contaminadas;
        al relanzar, su paso se repite con una campaña nueva. En humo es una advertencia y no se archiva nada."""
        if self.ejecutar(carpeta) != 0:
            raise AbortoG2([{"codigo": "bloque_fallido", "detalle": f"la campaña {carpeta.name} tiene bloques fallidos"}])
        if self.dry:
            self.log(f"se calcularían las marcas de condiciones de {carpeta.name}; con batería o suspensión en un bloque, "
                     "o con más del 10 % de bloques marcados, la campaña se archivaría y G2 abortaría con "
                     "condiciones_contaminadas")
            return
        marcas = self._marcas(carpeta)
        self._escribir_marcas(carpeta, marcas)
        filas = _ag().cargar_campana(carpeta)["filas"]
        self._avisar_eventos_32b(carpeta.name, filas)
        motivos = _motivos_desborde(filas)
        resumen = marcas["resumen"]
        if resumen["contaminada"]:
            detalle = (f"{carpeta.name}: {len(resumen['repetir'])} bloques con batería o suspensión y "
                       f"{len(resumen['marcados'])} de {resumen['bloques']} marcados "
                       f"({resumen['fraccion_marcados']:.1%}; máximo {resumen['umbral_fraccion_marcados']:.0%})")
            if not self.es_humo:
                destino = self._archivar_campana(carpeta)
                detalle += f"; archivada en {destino.name}"
            motivos = [{"codigo": "condiciones_contaminadas", "detalle": detalle,
                        "bloques": sorted(set(resumen["repetir"]) | set(resumen["marcados"]))[:30]}] + motivos
        self._abortar(motivos)

    def _archivar_campana(self, carpeta):
        try:
            return renombrar_con_sello(carpeta, f"{carpeta.name}-contaminada-{{sello}}")
        except OSError as error:
            raise ErrorOrquestacion(f"no se pudo archivar la campaña contaminada {carpeta} ({error}); cierre los "
                                    "archivos abiertos y reanude") from error

    def _avisar_eventos_32b(self, nombre, filas):
        """Revisión 3.5: los eventos de SREX y las activaciones de R1 y R2 se avisan sin abortar."""
        eventos = corridas_con_eventos_32b(filas)
        for tipo, texto in (("srex", "eventos de SREX"), ("r1", "activaciones de R1"), ("r2", "activaciones de R2")):
            if eventos[tipo]:
                corridas = eventos[tipo]
                self._advertir(f"{nombre}: {texto} en {len(corridas)} corridas (no abortan, revisión 3.5): "
                               f"{', '.join(corridas[:10])}{' ...' if len(corridas) > 10 else ''}")

    def _abortar(self, motivos):
        """Aborta G2. En humo los motivos científicos y los de la máquina pasan a advertencias y solo aborta por
        integración."""
        if self.es_humo:
            for m in motivos:
                if m["codigo"] in CODIGOS_SOLO_AVISO_EN_HUMO:
                    self.advertencias.append(f"{m['codigo']}: {m['detalle']}")
                    self.log(f"ADVERTENCIA (no aborta en humo) {m['codigo']}: {m['detalle']}")
            motivos = [m for m in motivos if m["codigo"] not in CODIGOS_SOLO_AVISO_EN_HUMO]
        if motivos:
            raise AbortoG2(motivos)

    def cargar(self, carpetas):
        return [_ag().cargar_campana(c) for c in carpetas]

    def _archivar_aborto(self):
        """I9: un ABORTO_G2.json anterior se renombra a ABORTO_G2-<utc>.json; nunca se borra."""
        if self.rutas.aborto.is_file():
            try:
                destino = renombrar_con_sello(self.rutas.aborto, "ABORTO_G2-{sello}.json")
            except OSError as error:
                raise ErrorOrquestacion(f"no se pudo archivar {self.rutas.aborto} ({error}); cierre el archivo y "
                                        "reanude") from error
            self.log(f"el aborto anterior se archiva en {destino.name}")

    def _exigir_arbol_limpio(self):
        """I1: G2 no arranca con cambios sin confirmar en git (ni sin poder comprobarlo), salvo con
        --permitir-arbol-sucio, que queda registrado. En humo solo se registra."""
        if self.dry:
            return None
        git = self.git(self.raiz)
        if git.get("arbol_limpio") is not True and not self.es_humo:
            if not self.opciones["permitir_arbol_sucio"]:
                raise ErrorOrquestacion("el árbol de git tiene cambios sin confirmar o git no responde "
                                        f"(arbol_limpio = {git.get('arbol_limpio')}): confirme el código y los "
                                        "documentos antes de G2, o relance con --permitir-arbol-sucio, que queda "
                                        "registrado")
            self._advertir("se lanza G2 con el árbol de git sucio por --permitir-arbol-sucio (queda registrado)")
        return git

    def _registrar_inicio_g2(self, git):
        """I1: INICIO_G2.json sella cada lanzamiento de G2 (el primero también en la raíz del archivo)."""
        if self.dry:
            self.log(f"se registraría el lanzamiento en {self.rutas.inicio_g2} (commit, árbol limpio, SHA-256 de "
                     f"{', '.join(DOCUMENTOS_INICIO)}, huella del código, humo vigente y verificación previa)")
            return
        lanzamiento = {"tiempo_utc": ahora_utc(), "git": git, "documentos_sha256": hashes_documentos(
            self.raiz, DOCUMENTOS_INICIO), "huella_codigo": self.huella(),
            "humo_vigente": None if self.es_humo else self.humo_vigente(), "humo": self.es_humo,
            "opciones": {k: (str(v) if isinstance(v, Path) else v) for k, v in self.opciones.items()},
            "verificacion_previa": self.verificacion_actual, "pid": os.getpid(), "argv": list(sys.argv)}
        if self.rutas.inicio_g2.is_file():
            datos = leer_json(self.rutas.inicio_g2)
            datos.setdefault("lanzamientos", []).append(lanzamiento)
        else:
            datos = {"compuerta": "G2",
                     **{k: lanzamiento[k] for k in ("tiempo_utc", "git", "documentos_sha256", "huella_codigo",
                                                    "humo_vigente", "verificacion_previa")},
                     "lanzamientos": [lanzamiento]}
        escribir_json(self.rutas.inicio_g2, datos)

    def piloto(self):
        g2 = self.rutas.g2
        if not self.dry:
            g2.mkdir(parents=True, exist_ok=True)
        self.log("=== G2: piloto de validación ===")
        try:
            if not self.dry:
                self._archivar_aborto()
            with self._muestreo():
                git = self._exigir_arbol_limpio()
                if not self.es_humo:
                    self._verificacion_previa("g2")
                self._registrar_inicio_g2(git)
                self.paso("g2", "1", "calibracion", self._g2_calibracion)
                self.paso("g2", "2", "penalizacion", self._g2_penalizacion)
                self.paso("g2", "3", "dbscan", self._g2_dbscan)
                self.paso("g2", "4", "fidelidad", self._g2_fidelidad)
                self.paso("g2", "5", "decisiones", self._g2_decisiones)
                self.paso("g2", "6", "verificacion", self._g2_verificacion)
        except AbortoG2 as aborto:
            self.log("ABORTO DE G2: " + "; ".join(f"{m['codigo']}: {m['detalle']}" for m in aborto.motivos))
            self.fallos.extend(f"{m['codigo']}: {m['detalle']}" for m in aborto.motivos)
            if not self.dry:
                escribir_json(self.rutas.aborto, {"tiempo_utc": ahora_utc(), "motivos": aborto.motivos})
            return 2
        except ErrorOrquestacion as error:
            self.log(f"ERROR: {error}. Se puede reanudar con el mismo comando.")
            self.fallos.append(str(error))
            return 1
        self.log("=== G2 cumplida ===")
        return 0

    def _p(self, clave):
        return self.datos["g2:1-calibracion"][clave]

    def _nivel(self):
        return self.datos["g2:2-penalizacion"]["nivel"]

    def _intentos_calibracion(self, carpeta):
        """I6: todos los intentos de calibración de una campaña (los archivados y el vigente), con su SHA-256."""
        intentos = []
        for ruta in [*sorted(Path(carpeta).glob("calibracion-*.json")), Path(carpeta) / "calibracion.json"]:
            if not ruta.is_file():
                continue
            try:
                datos = leer_json(ruta)
            except ValueError:
                datos = {}
            intentos.append({"archivo": self._rel(ruta), "sha256": sha_archivo(ruta), "intento": datos.get("intento"),
                             "coherente": datos.get("coherente"), "coherencia": datos.get("coherencia"),
                             "motivos_incoherencia": datos.get("motivos_incoherencia"),
                             "P_elegido": datos.get("P_elegido"), "tiempo_utc": datos.get("tiempo_utc")})
        return intentos

    def _g2_calibracion(self):
        """I6 y R14: calibración por banco con P <= 5. Una calibración no coherente (`coherente` falso o ausente, falla
        cerrada) se repite: `campana_v3 calibrar` archiva la anterior como calibracion-<utc>.json. En cada lanzamiento
        se miden como mucho dos; si la última sigue sin ser coherente, G2 aborta con calibracion_incoherente (en humo,
        advertencia). Con una calibración coherente, P < 2 aborta con p_menor_que_2, como antes."""
        configs = self.rutas.g2 / "configs"
        resultado, intentos, motivos = {}, {}, []
        for banco in ("olist", "cvrplib"):
            carpeta = self.rutas.g2 / f"calibracion_{banco}"
            self.preparar(banco, carpeta, config_calibracion(self.rutas, banco, self.perfil), configs)
            comando = self.cmd_campana("calibrar", "--root", carpeta, "--max-workers", self.perfil["cal_max_workers"],
                                       "--segundos", self.perfil["cal_segundos"])
            ruta = carpeta / "calibracion.json"
            if self.dry:
                if not ruta.is_file():
                    self.exigir(comando, f"calibrar {banco}")
                p = self.perfil["p_supuesto"] if P_FIJO is None else P_FIJO
                self.log(f"supuesto para el plan: P_{banco} = {p} (calibración coherente; si no lo fuera, se archivaría "
                         "y se repetiría una sola vez, y otra incoherente abortaría con calibracion_incoherente)")
                resultado[f"P_{banco}"] = p
                continue
            medidas = 0
            if not ruta.is_file():
                self.exigir(comando, f"calibrar {banco}")
                medidas += 1
            calibracion = leer_json(ruta)
            while calibracion.get("coherente") is not True and medidas < 2:
                motivo = "; ".join(calibracion.get("motivos_incoherencia") or ["sin el campo coherente"])
                self.log(f"calibración de {banco} no coherente ({motivo}): se archiva y se repite una sola vez (I6)")
                self.exigir(comando, f"calibrar {banco} (repetición)")
                medidas += 1
                calibracion = leer_json(ruta)
            p_medido = int(calibracion["P_elegido"])
            p = p_medido if P_FIJO is None else P_FIJO
            if P_FIJO is not None:
                self.log(f"P de {banco} fijado en {P_FIJO} por la enmienda c10.21 (la calibración midió P = {p_medido})")
            resultado[f"P_{banco}"] = p
            intentos[banco] = self._intentos_calibracion(carpeta)
            if calibracion.get("coherente") is not True:
                motivo = "; ".join(calibracion.get("motivos_incoherencia") or ["sin el campo coherente"])
                motivos.append({"codigo": "calibracion_incoherente",
                                "detalle": f"{banco}: {len(intentos[banco])} intentos sin coherencia; el último: {motivo}"})
            elif P_FIJO is None and p < P_MINIMO:
                motivos.append({"codigo": "p_menor_que_2", "detalle": f"P de {banco} = {p}"})
        resultado["intentos"] = intentos
        self._abortar(motivos)
        return resultado

    def _g2_penalizacion(self):
        """Paso 2: nivel de penalización de Olist (protocolo 5) y, al final, la regla de 20 s (I10): con la factibilidad
        a 20 s de los dos niveles en SP-500, contada como en el aborto del paso 6, si el elegido no llega a
        UMBRAL_FACTIBILIDAD_ABORTO y el otro sí, gana el otro; si ninguno llega, G2 aborta aquí con
        hgs_def_infactible_a_20s (en humo, advertencia). El control del paso 6 se conserva. Enmienda c10.23: con
        FACTIBILIDAD_20S_ABORTA = False, si ninguno llega se advierte y sigue el nivel de la regla de 6 s."""
        carpeta = self.rutas.g2 / "penalizacion"
        self.preparar("olist", carpeta, config_penalizacion(self.rutas, self._p("P_olist"), self.perfil),
                      self.rutas.g2 / "configs")
        self.ejecutar_piloto(carpeta)
        if self.dry:
            self.log("al final del paso se calcularía la factibilidad a 20 s de los dos niveles en SP-500 validación, "
                     f"como en el aborto del paso 6 (I10): si el elegido a 6 s no llega a {UMBRAL_FACTIBILIDAD_ABORTO} y "
                     "el otro sí, se cambiaría de nivel; si ninguno llega, "
                     + ("G2 abortaría aquí con hgs_def_infactible_a_20s" if FACTIBILIDAD_20S_ABORTA else
                        "se avisaría y seguiría el nivel de la regla de 6 s (enmienda c10.23)"))
            self.log("supuesto para el plan: nivel de penalización = calibrada")
            return {"nivel": "calibrada", "brazo_def": "hgs+cal"}
        ag = _ag()
        decision = ag.decidir_penalizacion(self.cargar([carpeta])[0]["filas"])
        if decision.get("estado") != "decidido":
            raise ErrorOrquestacion("el piloto de penalización no produjo pares para decidir")
        if decision["ninguno_factible_20s"]:
            detalle = (f"ninguno de los dos niveles llega a {UMBRAL_FACTIBILIDAD_ABORTO} de factibilidad a 20 s en SP-500 "
                       f"validación (paso 2, I10): nivel 20 = {_tasa_texto(decision, 'hgs')}, calibrado = "
                       f"{_tasa_texto(decision, 'hgs+cal')}")
            if FACTIBILIDAD_20S_ABORTA:
                self._abortar([{"codigo": "hgs_def_infactible_a_20s", "detalle": detalle}])
            else:
                self._advertir(f"hgs_def_infactible_a_20s: {detalle}; no aborta (enmienda c10.23), sigue el nivel de la "
                               "regla de 6 s")
        if decision["regla_aplicada"] == ag.REGLA_CAMBIO_20S:
            self.log(f"cambio por factibilidad a 20 s (I10): {decision['brazo_regla_6s']} ganaba a 6 s y llega a "
                     f"{_tasa_texto(decision, decision['brazo_regla_6s'])} a 20 s, menos de "
                     f"{UMBRAL_FACTIBILIDAD_ABORTO}; {decision['brazo_elegido']} llega a "
                     f"{_tasa_texto(decision, decision['brazo_elegido'])}")
        nivel = "calibrada" if decision["brazo_elegido"] == "hgs+cal" else "20"
        self.log(f"nivel de penalización elegido: {nivel} ({decision['regla_aplicada']})")
        return {"nivel": nivel, "brazo_def": decision["brazo_elegido"], "decision": decision}

    def _g2_dbscan(self):
        nivel = self._nivel()
        carpetas = []
        for factor in self.perfil["factores"]:
            carpeta = self.rutas.g2 / f"dbscan_eps_{factor}"
            self.preparar("olist", carpeta, config_dbscan(self.rutas, factor, nivel, self._p("P_olist"), self.perfil),
                          self.rutas.g2 / "configs")
            self.ejecutar_piloto(carpeta)
            carpetas.append(carpeta)
        if self.dry:
            self.log("supuesto para el plan: factor de DBSCAN = 1.0")
            return {"eps_factor": 1.0}
        decision = _ag().decidir_factor_dbscan(self.cargar(carpetas), brazo=brazo_dbscan(nivel))
        if decision.get("estado") != "decidido":
            raise ErrorOrquestacion("los pilotos de DBSCAN no produjeron datos para decidir")
        self.log(f"factor de DBSCAN elegido: {decision['factor_elegido']:g}")
        return {"eps_factor": decision["factor_elegido"], "decision": decision}

    def _factor(self):
        return self.datos["g2:3-dbscan"]["eps_factor"]

    def _g2_fidelidad(self):
        configs = self.rutas.g2 / "configs"
        olist, cvrplib = self.rutas.g2 / "fidelidad_olist", self.rutas.g2 / "fidelidad_cvrplib"
        self.preparar("olist", olist, config_fidelidad_olist(self.rutas, self._nivel(), self._p("P_olist"),
                                                              self._factor(), self.perfil), configs)
        self.preparar("cvrplib", cvrplib, config_fidelidad_cvrplib(self._p("P_cvrplib"), self.perfil), configs)
        self.ejecutar_piloto(olist)
        self.ejecutar_piloto(cvrplib)
        return {}

    def _carpetas_g2(self):
        g2 = self.rutas.g2
        return {
            "calibraciones": [g2 / "calibracion_olist", g2 / "calibracion_cvrplib"],
            "penalizacion": [g2 / "penalizacion"],
            "dbscan": [g2 / f"dbscan_eps_{f}" for f in self.perfil["factores"]],
            "fidelidad": [g2 / "fidelidad_olist", g2 / "fidelidad_cvrplib"],
        }

    def _campanas_g2_todas(self):
        """Todas las campañas de G2 con plan, las archivadas por contaminación incluidas (I5 e I9)."""
        if not self.rutas.g2.is_dir():
            return []
        return sorted(p for p in self.rutas.g2.iterdir() if (p / "PLAN_V3.json").is_file())

    def _exportar_g2(self):
        """I9: cada campaña de G2 se exporta una sola vez (se salta si ya tiene exports/*.zip.sha256); las de calibración
        y las archivadas, con --parcial. La de una campaña archivada que no se puede exportar se avisa y no detiene."""
        exportaciones = {}
        carpetas = (self._campanas_g2_todas() if not self.dry
                    else [c for lista in self._carpetas_g2().values() for c in lista])
        for carpeta in carpetas:
            archivada = "-contaminada-" in carpeta.name
            parcial = archivada or carpeta.name.startswith("calibracion_")
            exportes = carpeta / "exports"
            if not list(exportes.glob("*.zip.sha256")):
                comando = self.cmd_campana("exportar", "--root", carpeta, *(["--parcial"] if parcial else []))
                if archivada:
                    codigo = self.correr(comando)
                    if codigo != 0:
                        self._advertir(f"no se pudo exportar la campaña archivada {carpeta.name} (código {codigo})")
                        exportaciones[carpeta.name] = {"error": f"exportar terminó con código {codigo}",
                                                       "archivada": True}
                        continue
                else:
                    self.exigir(comando, f"exportar {carpeta.name}")
            if self.dry:
                continue
            laterales = sorted(exportes.glob("*.zip.sha256"))
            if not laterales:
                raise ErrorOrquestacion(f"exportar {carpeta.name} no dejó el archivo .sha256")
            suma, _, nombre = laterales[-1].read_text(encoding="utf-8").strip().partition("  ")
            exportaciones[carpeta.name] = {"zip": self._rel(exportes / nombre), "sha256": suma, "parcial": parcial,
                                           "archivada": archivada}
        return exportaciones

    def _procedencia_g2(self, exportaciones):
        """I1 e I9: con qué código, git y datos se decidió G2."""
        campanas = {}
        for carpeta in self._campanas_g2_todas():
            plan = leer_json(carpeta / "PLAN_V3.json")
            campanas[carpeta.name] = {
                "ruta": self._rel(carpeta), "plan_sha256": sha_archivo(carpeta / "PLAN_V3.json"),
                "codigo_sha256": sha256(json.dumps(plan.get("hashes", {}).get("codigo"),
                                                   sort_keys=True).encode("utf-8")).hexdigest(),
                "archivada": "-contaminada-" in carpeta.name}
        vigentes = {c["codigo_sha256"] for c in campanas.values() if not c["archivada"]}
        calibraciones = {self._rel(p): sha_archivo(p) for nombre in ("calibracion_olist", "calibracion_cvrplib")
                         for p in sorted((self.rutas.g2 / nombre).glob("calibracion*.json"))}
        marcas = {c.name: sha_archivo(c / "marcas_condiciones.json") for c in self._campanas_g2_todas()
                  if (c / "marcas_condiciones.json").is_file()}
        verificaciones = {self._rel(p): sha_archivo(p) for p in sorted(self.rutas.verificaciones("g2").glob("*.json"))}
        # I10: los abortos anteriores, archivados al relanzar (se conservan todos los intentos).
        abortos = {self._rel(p): sha_archivo(p) for p in sorted(self.rutas.g2.glob("ABORTO_G2-*.json"))}
        return {"tiempo_utc": ahora_utc(), "git": self.git(self.raiz), "codigo_sha256": hashes_orquestacion(),
                "huella_codigo": self.huella(), "campanas": campanas, "codigo_igual_en_g2": len(vigentes) <= 1,
                "calibraciones_sha256": calibraciones, "inicio_g2_sha256": sha_o_nada(self.rutas.inicio_g2),
                "verificaciones_previas_sha256": verificaciones, "marcas_condiciones_sha256": marcas,
                "abortos_archivados": abortos, "exportaciones_g2": exportaciones}

    def _custodia_g2(self):
        """I9: copia a resultados/g2 todo lo que prueba qué produjo las decisiones (decisiones, informe, INICIO_G2.json,
        marcadores 1 a 4, calibraciones, verificaciones previas, marcas de condiciones, abortos archivados y
        sigma_g2.json si existe)."""
        destino = self.rutas.res_g2

        def copiar(origen, relativo):
            if Path(origen).is_file():
                objetivo = destino / relativo
                objetivo.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(origen, objetivo)

        g2 = self.rutas.g2
        for nombre in ("decisiones_g2.json", "INFORME_G2.md", "INICIO_G2.json", "sigma_g2.json"):
            copiar(g2 / nombre, nombre)
        for numero, nombre in PASOS_G2[:4]:
            copiar(self.rutas.marcador("g2", numero, nombre), Path("pasos") / f"{numero}-{nombre}.ok")
        for banco in ("olist", "cvrplib"):
            for ruta in sorted((g2 / f"calibracion_{banco}").glob("calibracion*.json")):
                copiar(ruta, Path("calibraciones") / banco / ruta.name)
        for ruta in sorted(self.rutas.verificaciones("g2").glob("*.json")):
            copiar(ruta, Path("verificaciones_previas") / ruta.name)
        for carpeta in self._campanas_g2_todas():
            copiar(carpeta / "marcas_condiciones.json", Path("marcas") / f"{carpeta.name}.json")
        for ruta in sorted(g2.glob("ABORTO_G2-*.json")):
            copiar(ruta, Path("abortos") / ruta.name)

    def _sigma_g2(self, campanas_fidelidad, nivel):
        """I11: σ del registro c6 con calcular_sigma_g2.py sobre el piloto de fidelidad de Olist y el nivel elegido,
        descriptivo por D-1. Se escribe en campanas/g2/sigma_g2.json antes de la custodia. Un error al calcularlo no
        detiene G2, porque σ no decide nada: queda en ese archivo y en una ADVERTENCIA, y se puede recalcular."""
        ruta = self.rutas.g2 / "sigma_g2.json"
        try:
            olist = [c for c in campanas_fidelidad if (c.get("plan") or {}).get("banco") == "olist"]
            if not olist:
                raise ValueError("no hay piloto de fidelidad de Olist")
            sigma = _cs().calcular(olist[0], nivel, etiqueta=self._rel(olist[0]["raiz"]))
        except Exception as error:  # noqa: BLE001  (σ es descriptivo, D-1: un fallo no detiene G2)
            sigma = {"estado": "error", "error": repr(error), "descriptivo": True, "nivel": nivel,
                     "receta": "registro c6 del protocolo"}
            self._advertir(f"calcular_sigma_g2.py no pudo calcular σ ({error!r}); es descriptivo (D-1) y G2 sigue")
        sigma["tiempo_utc"] = ahora_utc()
        escribir_json(ruta, sigma)
        return ruta, sigma

    def _g2_decisiones(self):
        if self.dry:
            self._exportar_g2()
            self.log("supuesto para el plan: ACS en la familia primaria de SP-100 y SP-500 (m = 16)")
            familia, excluidos = _ag().familia_primaria_sugerida({"brazo_elegido": brazo_def(self._nivel())},
                                                                 ITERACIONES_SUPUESTAS)
            finales = {"P_olist": self._p("P_olist"), "P_cvrplib": self._p("P_cvrplib"),
                       "nivel_penalizacion": self._nivel(), "brazo_hgs_def": brazo_def(self._nivel()),
                       "eps_factor": self._factor(), "familia_primaria": familia,
                       "contrastes_acs_a_secundarios": excluidos}
            self.log(f"se calcularía σ con calcular_sigma_g2.py dentro del orquestador (registro c6 sobre "
                     f"fidelidad_olist y el nivel elegido; descriptivo por D-1, sin disparo) y se escribiría "
                     f"{self.rutas.g2 / 'sigma_g2.json'}, con su sección 9 en INFORME_G2.md")
            self.log(f"se escribirían {self.rutas.decisiones} (con advertencias, intentos de calibración, σ y "
                     f"procedencia) e INFORME_G2.md, y se copiarían a {self.rutas.res_g2} con INICIO_G2.json, los "
                     "marcadores 1 a 4, las calibraciones, las verificaciones previas, las marcas de condiciones, los "
                     "abortos archivados y sigma_g2.json")
            return finales
        exportaciones = self._exportar_g2()
        ag = _ag()
        carpetas = self._carpetas_g2()
        campanas = {clave: self.cargar(lista) for clave, lista in carpetas.items()}
        resultado = componer_decisiones(ag, calibraciones=campanas["calibraciones"],
                                        penalizacion=campanas["penalizacion"], dbscan=campanas["dbscan"],
                                        fidelidad=campanas["fidelidad"], nivel_penalizacion=self._nivel())
        finales = decisiones_finales(resultado, self._p("P_olist"), self._p("P_cvrplib"))
        resultado["decisiones_finales"] = finales
        resultado["advertencias_g2"] = (
            avisos_factibilidad_20s([f for c in campanas["penalizacion"] for f in c["filas"]], finales["brazo_hgs_def"])
            + avisos_semilla(resultado["fidelidad"], finales["familia_primaria"]))
        resultado["calibracion_intentos"] = {banco: self._intentos_calibracion(self.rutas.g2 / f"calibracion_{banco}")
                                             for banco in ("olist", "cvrplib")}
        ruta_sigma, sigma = self._sigma_g2(campanas["fidelidad"], finales["nivel_penalizacion"])
        resultado["sigma_g2"] = {"archivo": self._rel(ruta_sigma), "sha256": sha_archivo(ruta_sigma),
                                 "estado": sigma.get("estado"), "descriptivo": True}
        resultado["procedencia"] = self._procedencia_g2(exportaciones)
        escribir_json(self.rutas.decisiones, resultado)
        informe = self.rutas.g2 / "INFORME_G2.md"
        informe.write_text(informe_g2(ag, resultado, finales, sigma=sigma), encoding="utf-8")
        for aviso in resultado["advertencias_g2"]:
            self._advertir(f"{aviso['codigo']}: {aviso['detalle']}")
        self._custodia_g2()
        self.log(f"decisiones escritas en {self.rutas.decisiones} y copiadas a {self.rutas.res_g2} con la custodia de G2")
        return finales

    def _g2_verificacion(self):
        finales = self.datos["g2:5-decisiones"]
        if self.dry:
            self.log("se evaluarían las condiciones de aborto (bloques fallidos, desbordes de población en cualquier "
                     "brazo, HGS-def a 20 s en SP-500 validación < 90 % con lecturas certificadas"
                     + ("" if FACTIBILIDAD_20S_ABORTA else ", solo advertencia por la enmienda c10.23,")
                     + " y P < 2); la semilla "
                     "factible < 50 % en un brazo primario de su estrato solo se avisa (D-2)")
            return {}
        resultado = leer_json(self.rutas.decisiones)
        carpetas = self._carpetas_g2()
        todas = [c for lista in carpetas.values() for c in lista]
        filas = [f for c in self.cargar(todas) for f in c["filas"]]
        filas_penal = [f for c in self.cargar(carpetas["penalizacion"]) for f in c["filas"]]
        motivos = motivos_aborto(filas=filas, filas_penalizacion=filas_penal, p_olist=finales["P_olist"],
                                 p_cvrplib=finales["P_cvrplib"], brazo_hgs_def=finales["brazo_hgs_def"])
        self._abortar(motivos)
        entrega = [f for f in resultado["fidelidad"] if f["entrega_parcial"]]
        if entrega:
            texto = ", ".join(f"{f['estrato']}/{f['brazo']}={f['tasa_semilla_factible']:.2f}" for f in entrega)
            self.log("aviso: entrega parcial (intención de tratar, no aborta): " + texto)
            self.advertencias.append("entrega parcial: " + texto)
        return {"entrega_parcial": [f"{f['estrato']}/{f['brazo']}" for f in entrega],
                "advertencias_g2": [a["codigo"] for a in resultado.get("advertencias_g2") or []]}

    # -- evaluación ----------------------------------------------------
    def _decisiones(self):
        clave = "g2:5-decisiones"
        if clave in self.datos:
            return self.datos[clave]
        if self.rutas.decisiones.is_file():
            return leer_json(self.rutas.decisiones)["decisiones_finales"]
        if self.dry:
            self.log("aviso: no hay decisiones de G2 todavía; el plan usa valores supuestos")
            self.log("supuesto para el plan: ACS en la familia primaria de SP-100 y SP-500 (m = 16)")
            familia, excluidos = _ag().familia_primaria_sugerida({"brazo_elegido": "hgs+cal"}, ITERACIONES_SUPUESTAS)
            p = self.perfil["p_supuesto"] if P_FIJO is None else P_FIJO
            return {"P_olist": p, "P_cvrplib": p,
                    "nivel_penalizacion": "calibrada",
                    "brazo_hgs_def": "hgs+cal", "eps_factor": 1.0, "familia_primaria": familia,
                    "contrastes_acs_a_secundarios": excluidos}
        raise ErrorOrquestacion("faltan las decisiones de G2: corra primero `piloto`")

    def piloto_cumplido(self):
        if self.dry:
            return True
        return self.rutas.marcador("g2", "6", "verificacion").is_file() and not self.rutas.aborto.is_file()

    def _configs_esperadas(self):
        d = self._decisiones()
        return {"cvrplib": config_eval_cvrplib(d["P_cvrplib"], self.perfil),
                "olist": config_eval_olist(self.rutas, d, self.perfil)}

    def _exigir_planes_vigentes(self):
        """I2: en cada lanzamiento, las configuraciones regeneradas desde decisiones_g2.json y el perfil deben coincidir
        con las guardadas y con el config_sha256 de cada plan, y decisiones_g2.json con su SHA-256 en
        CONGELADO_G3.json. Si algo difiere, la evaluación no sigue y se dice qué borrar."""
        if self.dry:
            return
        problemas = []
        for banco, config in self._configs_esperadas().items():
            normal = json.loads(json.dumps(config, ensure_ascii=False))
            guardada = self._config_eval(banco)
            if guardada.is_file() and leer_json(guardada) != normal:
                problemas.append(f"{self._rel(guardada)} difiere de la configuración de {banco} regenerada desde "
                                 "decisiones_g2.json y el perfil")
            plan = self._campana_eval(banco) / "PLAN_V3.json"
            if plan.is_file():
                esperado = sha256(json.dumps(normal, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
                actual = ((leer_json(plan).get("hashes") or {}).get("configuracion") or {}).get("config_sha256")
                if actual != esperado:
                    problemas.append(f"el config_sha256 del plan de {banco} ({self._rel(plan)}) no es el de la "
                                     "configuración regenerada")
        congelado = self.rutas.res_eval / "CONGELADO_G3.json"
        if congelado.is_file() and self.rutas.decisiones.is_file():
            if leer_json(congelado).get("decisiones_g2_sha256") != sha_archivo(self.rutas.decisiones):
                problemas.append(f"{self._rel(self.rutas.decisiones)} cambió después del congelado G3 "
                                 f"({self._rel(congelado)})")
        if problemas:
            raise ErrorOrquestacion(
                "los planes de la evaluación no corresponden a las decisiones y al perfil actuales: "
                + "; ".join(problemas) + f". Borre {self._rel(self.rutas.evaluacion)} (con sus marcadores pasos/), "
                f"{self._rel(self.rutas.res_eval / 'configs')} y {self._rel(congelado)}, y relance (I2)")

    def evaluacion(self):
        self.log("=== Evaluación v3 ===")
        try:
            if not self.piloto_cumplido():
                raise ErrorOrquestacion("el piloto de G2 no está cumplido (falta el paso 6 o hay ABORTO_G2.json)")
            with self._muestreo():
                self._exigir_planes_vigentes()
                if not self.es_humo:
                    self._verificacion_previa("evaluacion")
                self.paso("evaluacion", "1", "configs", self._ev_configs)
                self.paso("evaluacion", "2", "congelar", self._ev_congelar)
                self._ejecutar_bancos()
                self.paso("evaluacion", "5", "verificar", self._ev_verificar)
                self.paso("evaluacion", "6", "analizar", self._ev_analizar)
                self.paso("evaluacion", "7", "exportar", self._ev_exportar)
        except ErrorOrquestacion as error:
            self.log(f"ERROR: {error}. Se puede reanudar con el mismo comando.")
            self.fallos.append(str(error))
            return 1
        self.log("=== Evaluación terminada ===")
        return 0

    def _ejecutar_bancos(self):
        """R3: si CVRPLIB (paso 3) no termina, Olist (paso 4) corre igual y después se reintenta CVRPLIB una vez; si
        sigue sin terminar, la evaluación sale con 1. Con --aceptar-bloques-fallidos (I8, registrado), cada banco tiene
        dos rondas de ejecución antes de aceptar sus bloques fallidos; el análisis aplica la sección 11.2.8."""
        aceptar = bool(self.opciones["aceptar_bloques_fallidos"])
        fallo_cvrplib = None
        try:
            self.paso("evaluacion", "3", "ejecutar-cvrplib", lambda: self._ev_ejecutar("cvrplib"))
        except ErrorOrquestacion as error:
            fallo_cvrplib = error
            self._advertir(f"CVRPLIB no terminó ({error}): Olist corre igual y CVRPLIB se reintenta una vez al final (R3)")
        try:
            self.paso("evaluacion", "4", "ejecutar-olist", lambda: self._ev_ejecutar("olist"))
        except BloquesFallidos as error:
            if not aceptar:
                raise
            self._advertir(f"Olist dejó bloques sin publicar ({error}): una ronda más antes de aceptarlos "
                           "(--aceptar-bloques-fallidos)")
            self.paso("evaluacion", "4", "ejecutar-olist", lambda: self._ev_ejecutar("olist", aceptar=True))
        if fallo_cvrplib is not None:
            self.paso("evaluacion", "3", "ejecutar-cvrplib", lambda: self._ev_ejecutar("cvrplib", aceptar=aceptar))

    def _campana_eval(self, banco):
        return self.rutas.evaluacion / banco

    def _config_eval(self, banco):
        return self.rutas.res_eval / "configs" / f"{banco}.json"

    def _ev_configs(self):
        for banco, config in self._configs_esperadas().items():
            self.escribir_config(self._config_eval(banco), config)
        return {}

    def _comparar_con_g2(self, codigo, analisis):
        """I1: hashes de código y de análisis de los planes de evaluación frente a los de fidelidad de G2."""
        planes_g2 = {"cvrplib": self.rutas.g2 / "fidelidad_cvrplib" / "PLAN_V3.json",
                     "olist": self.rutas.g2 / "fidelidad_olist" / "PLAN_V3.json"}
        diferencias_codigo, diferencias_analisis = [], []
        for banco, ruta in planes_g2.items():
            if not ruta.is_file():
                diferencias_codigo.append(f"{banco}: falta el plan de G2 {self._rel(ruta)}")
                continue
            hashes = leer_json(ruta).get("hashes") or {}
            diferencias_codigo += _diferencias_hashes(banco, hashes.get("codigo") or {}, codigo[banco] or {})
            diferencias_analisis += _diferencias_hashes(banco, hashes.get("analisis") or {}, analisis[banco] or {})
        return {"codigo_igual_a_g2": not diferencias_codigo, "diferencias_codigo_g2": diferencias_codigo,
                "analisis_igual_a_g2": not diferencias_analisis, "diferencias_analisis_g2": diferencias_analisis}

    def _sello_congelada(self):
        """R10: la campaña congelada y el SHA-256 de su ZIP de exports/; G3 no congela sin ellos."""
        carpeta = self.congelada
        if not carpeta.is_dir():
            raise ErrorOrquestacion(f"falta la campaña congelada {carpeta} (R10): G3 no congela sin ella")
        zips = sorted((carpeta / "exports").glob("*.zip"))
        if not zips:
            raise ErrorOrquestacion(f"la campaña congelada {carpeta} no tiene un ZIP en exports/ (R10)")
        zip_ = zips[-1]
        suma = sha_archivo(zip_)
        lateral = zip_.with_name(zip_.name + ".sha256")
        declarado = lateral.read_text(encoding="utf-8").split()[0] if lateral.is_file() else None
        if declarado is not None and declarado != suma:
            raise ErrorOrquestacion(f"el SHA-256 del ZIP de la campaña congelada {zip_} no coincide con su .sha256 (R10)")
        return {"ruta": str(carpeta), "zip": zip_.name, "zip_sha256": suma, "sha256_declarado": declarado,
                "zips": [z.name for z in zips]}

    def _earli(self):
        """D-4: las cifras de EARLI deben estar transcritas antes de G3 (en humo, solo se avisa)."""
        ruta = self.rutas.earli
        pendientes, problema = None, None
        if not ruta.is_file():
            problema = f"falta {EARLI_REFERENCIA.as_posix()} con las cifras de EARLI"
        else:
            try:
                pendientes = cifras_earli_pendientes(leer_json(ruta))
            except ValueError as error:
                problema = f"{EARLI_REFERENCIA.as_posix()} no es un JSON válido ({error})"
            else:
                if pendientes:
                    problema = (f"faltan cifras de EARLI en {EARLI_REFERENCIA.as_posix()}: "
                                + ", ".join(pendientes))
        if problema:
            if not self.es_humo:
                raise ErrorOrquestacion(f"G3 no congela: {problema}. El autor las transcribe antes de G3 (D-4)")
            self._advertir(f"{problema} (D-4; en humo solo se avisa)")
        return {"sha256": sha_o_nada(ruta), "pendientes": pendientes}

    def _ev_congelar(self):
        planes, codigo, analisis, entorno = {}, {}, {}, {}
        for banco in ("cvrplib", "olist"):
            carpeta = self._campana_eval(banco)
            if not (carpeta / "PLAN_V3.json").is_file():
                self.exigir(self.cmd_campana("preparar", "--banco", banco, "--salida", carpeta,
                                             "--config", self._config_eval(banco)), f"preparar {banco}")
            if self.dry:
                continue
            plan = leer_json(carpeta / "PLAN_V3.json")
            planes[banco] = sha_archivo(carpeta / "PLAN_V3.json")
            codigo[banco] = plan["hashes"]["codigo"]
            analisis[banco] = plan["hashes"].get("analisis")
            entorno[banco] = plan.get("entorno") or {}
        if self.dry:
            self.log(f"se escribiría {self.rutas.res_eval / 'CONGELADO_G3.json'} con los SHA-256 de los planes, "
                     f"los hashes de código, los SHA-256 de {' y '.join(DOCUMENTOS_PROTOCOLO)}, el estado de git "
                     "y la hora; además, la comparación del código con el de G2, la huella y el humo, la campaña "
                     f"congelada y su ZIP, sigma_g2.json, {EARLI_REFERENCIA.as_posix()}, INICIO_G2.json y las "
                     "exportaciones de G2. G3 no congela si el código difiere del de G2 (salvo "
                     "--codigo-distinto-registrado), si falta la campaña congelada o su ZIP, o si faltan las cifras "
                     "de EARLI (D-4)")
            return {}
        comparacion = self._comparar_con_g2(codigo, analisis)
        registrado = self.opciones["codigo_distinto_registrado"]
        if not comparacion["codigo_igual_a_g2"]:
            texto = "; ".join(comparacion["diferencias_codigo_g2"][:10])
            if not registrado:
                raise ErrorOrquestacion(f"el código de los planes de evaluación difiere del de G2 ({texto}); las "
                                        "decisiones de G2 serían de otro código. Registre la desviación y relance con "
                                        "--codigo-distinto-registrado TEXTO (queda en CONGELADO_G3.json), o borre "
                                        f"{self._rel(self.rutas.evaluacion)} si el cambio no correspondía")
            self._advertir(f"G3 congela con código distinto del de G2 por --codigo-distinto-registrado: {texto}")
        if not comparacion["analisis_igual_a_g2"]:
            self._advertir("el código de análisis difiere del de G2 (solo aviso): "
                           + "; ".join(comparacion["diferencias_analisis_g2"][:10]))
        congelada = self._sello_congelada()
        earli = self._earli()
        decisiones = leer_json(self.rutas.decisiones) if self.rutas.decisiones.is_file() else {}
        congelado = {
            "compuerta": "G3", "tiempo_utc": ahora_utc(), "planes_sha256": planes, "hashes_codigo": codigo,
            "hashes_analisis": analisis,
            "configuraciones_sha256": {b: sha_archivo(self._config_eval(b)) for b in planes},
            "decisiones_g2_sha256": sha_o_nada(self.rutas.decisiones),
            # F4: el protocolo vigente y el estado del repositorio en el momento de congelar (sin fallar nunca).
            "protocolo_sha256": hashes_documentos(self.raiz),
            "git": self.git(self.raiz),
            # I1: el código de G3 frente al de G2, la huella y el humo con que se lanzó.
            **comparacion, "codigo_distinto_registrado": registrado,
            "huella_codigo": self.huella(), "humo_ok_sha256": sha_o_nada(self.raiz / CARPETA_HUMO / "HUMO_OK.json"),
            "humo_vigente": self.humo_vigente(), "sin_humo": bool(self.opciones["sin_humo"]),
            "codigo_orquestacion_sha256": hashes_orquestacion(),
            # R11: el entorno completo de cada plan.
            "distribuciones_sha256": {b: e.get("distribuciones_sha256") for b, e in entorno.items()},
            "python_base": {b: e.get("python_base") for b, e in entorno.items()},
            # R10, D-4, I9 e I11.
            "congelada": congelada, "earli_referencia_sha256": earli["sha256"],
            "earli_referencia_pendientes": earli["pendientes"],
            "sigma_g2_sha256": sha_o_nada(self.rutas.g2 / "sigma_g2.json"),
            "inicio_g2_sha256": sha_o_nada(self.rutas.inicio_g2),
            "exportaciones_g2": (decisiones.get("procedencia") or {}).get("exportaciones_g2"),
            # I4.
            "verificacion_previa": self.verificacion_actual,
            "opciones": {k: (str(v) if isinstance(v, Path) else v) for k, v in self.opciones.items()},
        }
        escribir_json(self.rutas.res_eval / "CONGELADO_G3.json", congelado)
        return {"planes_sha256": planes}

    def _ev_ejecutar(self, banco, aceptar=False):
        """Corre una campaña de la evaluación y, después de cada ronda, invalida con `campana_v3 invalidar` los bloques
        con batería o suspensión en su intervalo y los vuelve a correr, hasta RONDAS_INVALIDACION rondas (I5). Escribe
        <campaña>/marcas_condiciones.json. Sin ``aceptar``, una campaña con bloques sin publicar lanza BloquesFallidos."""
        import condiciones_v3
        carpeta = self._campana_eval(banco)
        rondas, invalidados, aceptados, marcas = [], [], [], None
        for ronda in range(RONDAS_INVALIDACION + 1):
            codigo = self.ejecutar(carpeta)
            if self.dry:
                self.log(f"se calcularían las marcas de condiciones de {banco}; los bloques con batería o suspensión se "
                         f"invalidarían con `campana_v3 invalidar` y se volverían a correr (hasta {RONDAS_INVALIDACION} "
                         f"rondas), y se escribiría {carpeta / 'marcas_condiciones.json'}")
                return {}
            if codigo != 0:
                pendientes = _bloques_sin_publicar(carpeta)
                if not aceptar:
                    raise BloquesFallidos(f"ejecutar {banco} terminó con código {codigo} ({len(pendientes)} bloques "
                                          "sin publicar)", pendientes)
                aceptados = pendientes
                self._advertir(f"{banco}: {len(pendientes)} bloques sin publicar tras los reintentos se aceptan por "
                               "--aceptar-bloques-fallidos (queda registrado; el análisis aplica la sección 11.2.8): "
                               + ", ".join(pendientes[:10]))
            marcas = self._marcas(carpeta)
            repetir = marcas["resumen"]["repetir"]
            rondas.append({"ronda": ronda, "tiempo_utc": ahora_utc(), "codigo": codigo, "repetir": list(repetir)})
            if not repetir or ronda == RONDAS_INVALIDACION:
                break
            for id_bloque in repetir:
                motivo = condiciones_v3.motivo_invalidacion(marcas["bloques"][id_bloque]["repetir"], ronda + 1)
                self.exigir(self.cmd_campana("invalidar", "--root", carpeta, "--id", id_bloque, "--motivo", motivo),
                            f"invalidar {id_bloque}")
                invalidados.append({"bloque": id_bloque, "ronda": ronda + 1, "motivo": motivo})
            self.log(f"{banco}: {len(repetir)} bloques invalidados por condiciones (ronda {ronda + 1}); se vuelven a "
                     "correr completos con su semilla y su orden")
        pendientes = rondas[-1]["repetir"]
        if pendientes:
            self._advertir(f"{banco}: {len(pendientes)} bloques siguen con batería o suspensión tras "
                           f"{RONDAS_INVALIDACION} rondas de repetición; quedan publicados y anotados en "
                           f"marcas_condiciones.json: {', '.join(pendientes[:10])}")
        self._escribir_marcas(carpeta, marcas, rondas=rondas, invalidados=invalidados,
                              bloques_fallidos_aceptados=aceptados)
        return {"rondas": len(rondas), "invalidados": [i["bloque"] for i in invalidados],
                "bloques_fallidos_aceptados": aceptados, "repetir_pendientes": pendientes,
                "marcados": marcas["resumen"]["marcados"]}

    def _con_datos_olist(self):
        datos = self.opciones["datos_olist"]
        return ["--datos-olist", datos] if datos is not None else []

    def _ev_verificar(self):
        for banco in ("cvrplib", "olist"):
            self.exigir(self.cmd_campana("verificar", "--root", self._campana_eval(banco), *self._con_datos_olist()),
                        f"verificar {banco}")
        return {}

    def _ev_analizar(self):
        import campana_v3
        analisis = self.rutas.evaluacion / "analisis"
        destino = self.rutas.res_eval / "analisis"
        fin = self.rutas.res_eval / "FIN.json"
        exportar = self.rutas.marcador("evaluacion", "7", "exportar")
        # L3: FIN.json registra solo el análisis de esta pasada. analizar_v3 escribe sobre su carpeta sin borrar lo que
        # había, así que su salida se vacía antes de analizar, y la copia de resultados, antes de copiar. Si el paso se
        # repite, FIN.json y el marcador del paso 7 son de la pasada anterior: se borran para que el paso 7 los rehaga.
        if self.dry:
            self.log(f"se borrarían {fin} y {exportar} si existen, y se vaciaría {analisis}")
        else:
            fin.unlink(missing_ok=True)
            exportar.unlink(missing_ok=True)
            vaciar_carpeta_analisis(analisis)
        # I5 (3.4 de la ronda final): las marcas de condiciones de las dos campañas, para la marca de cada corrida y la
        # sensibilidad exploratoria sin los bloques marcados; I13: las cifras de EARLI para G4 (G3 ya exigió que estén).
        self.exigir([self.python, str(CODIGO / "analizar_v3.py"), "--campanas", self._campana_eval("cvrplib"),
                     self._campana_eval("olist"), "--congelada", self.congelada, "--salida", analisis,
                     "--marcas", self._campana_eval("cvrplib") / "marcas_condiciones.json",
                     self._campana_eval("olist") / "marcas_condiciones.json", "--earli", self.rutas.earli,
                     *self._con_datos_olist()], "analizar_v3")
        if self.dry:
            self.log(f"se vaciaría {destino} y se copiarían a ella los archivos {sorted(EXTENSIONES_ANALISIS)} de "
                     f"{analisis}")
            return {}
        faltan = faltantes_analisis(analisis)
        if faltan:
            raise ErrorOrquestacion("faltan salidas del análisis: " + ", ".join(faltan))
        vaciar_carpeta_analisis(destino)
        destino.mkdir(parents=True, exist_ok=True)
        copiados = 0
        for ruta in sorted(analisis.rglob("*")):
            if ruta.is_file() and ruta.suffix.lower() in EXTENSIONES_ANALISIS:
                objetivo = destino / ruta.relative_to(analisis)
                objetivo.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(ruta, objetivo)
                copiados += 1
        if not copiados:
            raise ErrorOrquestacion("el análisis no produjo archivos")
        self.log(f"{copiados} archivos de análisis copiados a {destino}")
        # I1: el código de análisis con que corrió esta pasada, para compararlo con el congelado en FIN.json.
        return {"archivos_copiados": copiados, "hashes_analisis": campana_v3.hashes_analisis()}

    def _estabilidad(self, banco):
        """R20: lectura descriptiva de la estabilidad de la campaña frente a la calibración de G2 de su banco."""
        import condiciones_v3
        try:
            ruta = self.rutas.g2 / f"calibracion_{banco}" / "calibracion.json"
            calibracion = leer_json(ruta) if ruta.is_file() else None
            return condiciones_v3.estabilidad(self._campana_eval(banco), calibracion, brazo="hgs")
        except Exception as error:  # noqa: BLE001  (descriptiva: nunca detiene la evaluación)
            return {"error": repr(error)}

    def _resumen_operacion(self):
        """R4: por banco, sesiones del controlador, bloques publicados en un intento mayor que 1 con sus motivos,
        bloques invalidados, dañados y marcados, y episodios sin corriente."""
        import campana_v3
        resumen = {}
        for banco in ("cvrplib", "olist"):
            carpeta = self._campana_eval(banco)
            e = campana_v3.estado(carpeta)
            errores, _ = campana_v3._leer_jsonl_tolerante(carpeta / "errores.jsonl")
            reintentados = {}
            for bloque, intento in sorted(e["publicados_tras_reintento"].items()):
                motivos = [str(l.get("motivo") or l.get("mensaje") or l.get("tipo"))[:300] for l in errores
                           if l.get("bloque") == bloque]
                reintentados[bloque] = {"intento": intento, "motivos": motivos}
            marcas = carpeta / "marcas_condiciones.json"
            marcas = leer_json(marcas) if marcas.is_file() else {}
            resumen[banco] = {"sesiones": e["sesiones"], "publicados_en_intento_mayor_que_1": reintentados,
                              "invalidados": e["bloques_invalidados"], "danados": e["bloques_danados"],
                              "marcados": marcas.get("marcados", []), "repetir_pendientes": marcas.get("repetir", []),
                              "episodios_sin_corriente": e["episodios_sin_corriente"]}
        return resumen

    def _operacion(self):
        """R4 y R20: copia a resultados/evaluacion/operacion los registros del orquestador y de cada campaña, las
        verificaciones previas y la lectura de estabilidad, y devuelve sus SHA-256 y el resumen para FIN.json."""
        destino = self.rutas.operacion
        copias = {}

        def copiar(origen, relativo):
            if Path(origen).is_file():
                objetivo = destino / relativo
                objetivo.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(origen, objetivo)
                copias[Path(relativo).as_posix()] = sha_archivo(objetivo)

        for nombre in ("orquestacion.log", "orquestacion_stdout.log", "condiciones.jsonl"):
            copiar(self.rutas.campanas / nombre, nombre)
        for banco in ("cvrplib", "olist"):
            for nombre in ("errores.jsonl", "ESTADO.json", "sesiones.jsonl", "marcas_condiciones.json"):
                copiar(self._campana_eval(banco) / nombre, Path(banco) / nombre)
        for ruta in sorted(self.rutas.verificaciones("evaluacion").glob("*.json")):
            copiar(ruta, Path("verificaciones_previas") / ruta.name)
        escribir_json(destino / "estabilidad.json", {banco: self._estabilidad(banco) for banco in ("cvrplib", "olist")})
        copias["estabilidad.json"] = sha_archivo(destino / "estabilidad.json")
        return {"carpeta": self._rel(destino), "archivos_sha256": dict(sorted(copias.items())),
                "resumen": self._resumen_operacion()}

    def _ev_exportar(self):
        exportaciones, fallidos = {}, {}
        for banco in ("cvrplib", "olist"):
            carpeta = self._campana_eval(banco)
            exportes = carpeta / "exports"
            fallidos[banco] = [] if self.dry else _bloques_sin_publicar(carpeta)
            if not list(exportes.glob("*.zip.sha256")):
                # Con bloques fallidos aceptados (--aceptar-bloques-fallidos), la campaña se exporta incompleta.
                self.exigir(self.cmd_campana("exportar", "--root", carpeta, *(["--parcial"] if fallidos[banco] else [])),
                            f"exportar {banco}")
            if self.dry:
                continue
            laterales = sorted(exportes.glob("*.zip.sha256"))
            if not laterales:
                raise ErrorOrquestacion(f"exportar {banco} no dejó el archivo .sha256")
            suma, _, nombre = laterales[-1].read_text(encoding="utf-8").strip().partition("  ")
            exportaciones[banco] = {"zip": (exportes / nombre).relative_to(self.rutas.raiz).as_posix(), "sha256": suma}
        destino = self.rutas.res_eval / "analisis"
        if self.dry:
            self.log(f"se escribiría {self.rutas.res_eval / 'FIN.json'} con los SHA-256 de las exportaciones y de "
                     f"cada archivo de {destino} (los ZIP no contienen el análisis), si el análisis coincide con el "
                     f"congelado, y la historia operativa copiada a {self.rutas.operacion} con su resumen")
            return {}
        # S3: los ZIP de cada banco no contienen el análisis; FIN.json guarda el SHA-256 de cada archivo copiado.
        analisis = {p.relative_to(destino).as_posix(): sha_archivo(p) for p in sorted(destino.rglob("*")) if p.is_file()}
        if not analisis:
            raise ErrorOrquestacion(f"no hay archivos de análisis en {destino}")
        congelado_ruta = self.rutas.res_eval / "CONGELADO_G3.json"
        congelado = leer_json(congelado_ruta)
        usados = (self.datos.get("evaluacion:6-analizar") or {}).get("hashes_analisis")
        igual = usados is not None and all(h == usados for h in (congelado.get("hashes_analisis") or {}).values())
        escribir_json(self.rutas.res_eval / "FIN.json", {
            "terminado_utc": ahora_utc(), "exportaciones": exportaciones, "planes_sha256": congelado["planes_sha256"],
            "congelado": congelado_ruta.relative_to(self.rutas.raiz).as_posix(),
            "analisis": destino.relative_to(self.rutas.raiz).as_posix(), "analisis_sha256": analisis,
            # I1: el análisis publicado se hizo con el código de análisis congelado en G3.
            "analisis_igual_al_congelado": igual, "hashes_analisis_usados": usados,
            "bloques_fallidos_aceptados": fallidos, "operacion": self._operacion()})
        return {"exportaciones": exportaciones}

    # -- humo ----------------------------------------------------------
    def humo_vigente(self):
        """True si el humo ya pasó con exactamente este código (campanas_humo/HUMO_OK.json)."""
        ruta = self.raiz / CARPETA_HUMO / "HUMO_OK.json"
        if not ruta.is_file():
            return False
        try:
            return json.loads(ruta.read_text(encoding="utf-8")).get("huella") == self.huella()
        except (ValueError, OSError):
            return False

    def _limpiar_humo(self):
        carpeta = self.rutas.campanas
        if carpeta.name != CARPETA_HUMO:
            raise ErrorOrquestacion(f"no se borra {carpeta}: no es {CARPETA_HUMO}")
        shutil.rmtree(carpeta, ignore_errors=True)
        carpeta.mkdir(parents=True)

    def humo(self):
        """Pipeline completo en miniatura (G2, integración, G3, evaluación, verificación, análisis y exportación).

        Devuelve 0 si pasa y 3 si hay un fallo de integración. Los abortos científicos y los de la máquina son
        advertencias, y la verificación previa solo se registra."""
        if not self.es_humo:
            return self.como_humo().humo()
        if not self.dry:
            self._limpiar_humo()
        self.log("=== HUMO: prueba de integración con el pipeline real en miniatura ===")
        inicio = time.monotonic()
        codigo = 1
        try:
            with self._muestreo():
                self._verificacion_previa("g2")
                codigo = self.piloto()
                if codigo == 0:
                    self.integracion()
                    self.planes_reales()
                    codigo = self.evaluacion()
            if not self.dry:
                self._comprobar_integracion(codigo)
        except Exception as error:  # noqa: BLE001  (el humo debe informar cualquier fallo, no propagarlo)
            import traceback
            self.log("EXCEPCION INESPERADA:\n" + traceback.format_exc())
            self.fallos.append(f"excepción inesperada: {error!r}")
        if self.dry:
            self.log(f"se escribiría {self.rutas.campanas / 'INFORME_HUMO.md'} con comandos, bloques, salidas, "
                     "advertencias y veredicto")
            return 0
        problemas = self.problemas_humo()
        if codigo != 0 and not problemas:
            problemas.append(f"el flujo terminó con código {codigo}")
        ok = not problemas
        segundos = time.monotonic() - inicio
        (self.rutas.campanas / "INFORME_HUMO.md").write_text(self.informe_humo(problemas, segundos), encoding="utf-8")
        if ok:
            escribir_json(self.rutas.campanas / "HUMO_OK.json", {"terminado_utc": ahora_utc(), "huella": self.huella(),
                                                                "segundos": round(segundos, 1)})
        self.log(f"=== HUMO {'OK' if ok else 'FALLO'} en {segundos:.0f} s (ver INFORME_HUMO.md) ===")
        return 0 if ok else 3

    def integracion(self):
        """I8: campaña de integración del humo, después de su G2 y antes de su evaluación, en campanas_humo/integracion/:
        una instancia de validación de SP-200, Río-100 y Río-500 con todos los brazos del nivel elegido, y las 10
        instancias de CVRPLIB que G2 no corre con la réplica 101. Un bloque fallido o un evento de 32 bits ahí es un
        fallo de integración (`_comprobar_integracion`). No entra en ninguna decisión ni en el análisis."""
        if not self.es_humo or "integracion_olist" not in self.perfil:
            return
        self.log("=== HUMO: campaña de integración (estratos e instancias que G2 no corre; sin valor científico) ===")
        workers = self.perfil["integracion_workers"]
        campanas = [("olist", self.rutas.integracion / "olist",
                     config_integracion_olist(self.rutas, self._nivel(), self._factor(), workers, self.perfil)),
                    ("cvrplib", self.rutas.integracion / "cvrplib", config_integracion_cvrplib(workers, self.perfil))]
        for banco, carpeta, config in campanas:
            try:
                self.preparar(banco, carpeta, config, self.rutas.integracion / "configs")
            except ErrorOrquestacion as error:
                self.fallos.append(f"integracion/{carpeta.name}: {error}")
                continue
            if self.ejecutar(carpeta) != 0:
                self.fallos.append(f"integracion/{carpeta.name}: bloques fallidos (fallo de integración)")
            if not self.dry and (carpeta / "PLAN_V3.json").is_file():
                marcas = self._marcas(carpeta)
                self._escribir_marcas(carpeta, marcas)
                if marcas["resumen"]["contaminada"]:
                    self._advertir(f"integracion/{carpeta.name}: condiciones de la máquina con bloques que repetir o "
                                   "marcados (en humo solo se avisa)")

    def planes_reales(self):
        """Corrección del 01/12/2026: en el humo, prepara en campanas_humo/planes_reales/ los dos planes de la
        evaluación con el perfil real (las 320 instancias de Olist y las 12 de CVRPLIB de la enmienda c10.25; con D-1
        eran 704 de Olist) y las decisiones del G2 del humo.
        `campana_v3 preparar` carga cada instancia y comprueba sus precondiciones de 32 bits, así que una instancia de
        prueba que no carga es un fallo de integración antes de G2 y no en el paso 2 de la evaluación. No corre ningún
        bloque y no entra en ninguna decisión ni en el análisis."""
        if not self.es_humo:
            return
        self.log("=== HUMO: preparación de los planes reales de la evaluación (carga y validación de instancias; no se "
                 "corre ningún bloque) ===")
        d = self._decisiones()
        carpeta = self.rutas.campanas / "planes_reales"
        for banco, config in (("cvrplib", config_eval_cvrplib(d["P_cvrplib"], PERFIL_REAL)),
                              ("olist", config_eval_olist(self.rutas, d, PERFIL_REAL))):
            try:
                self.preparar(banco, carpeta / banco, config, carpeta / "configs")
            except ErrorOrquestacion as error:
                self.fallos.append(f"planes_reales/{banco}: {error}")

    def _resumen_planes_reales(self):
        """[(nombre, instancias, bloques)] de los planes de campanas_humo/planes_reales/."""
        carpeta = self.rutas.campanas / "planes_reales"
        resultado = []
        for banco in ("cvrplib", "olist"):
            plan = carpeta / banco / "PLAN_V3.json"
            if plan.is_file():
                datos = leer_json(plan)
                resultado.append((f"planes_reales/{banco}", len(datos.get("instancias") or []),
                                  len(datos.get("bloques") or [])))
            else:
                resultado.append((f"planes_reales/{banco}", None, None))
        return resultado

    def _lineas_marcas_humo(self):
        """Corrección del 01/12/2026: tabla de las marcas de condiciones de cada campaña del humo."""
        L = ["| Campaña | Bloques | Con batería o suspensión | Marcados | Fracción marcada | Contaminaría G2 | "
             "Filas sin ocupación medible | Motivos (bloques) |", "|---|---|---|---|---|---|---|---|"]
        for nombre, carpeta, _ in self._campanas_humo():
            ruta = carpeta / "marcas_condiciones.json"
            if not ruta.is_file():
                L.append(f"| {nombre} | sin marcas_condiciones.json |  |  |  |  |  |  |")
                continue
            m = leer_json(ruta)
            por_motivo = m.get("por_motivo") or {}
            motivos = [f"repetir: {c} ({n})" for c, n in (por_motivo.get("repetir") or {}).items()]
            motivos += [f"{c} ({n})" for c, n in (por_motivo.get("marcar") or {}).items()]
            L.append(f"| {nombre} | {m.get('bloques')} | {len(m.get('repetir') or [])} | "
                     f"{len(m.get('marcados') or [])} | {float(m.get('fraccion_marcados') or 0):.1%} | "
                     f"{'sí' if m.get('contaminada') else 'no'} | {m.get('filas_ocupacion_no_medible')} | "
                     f"{'; '.join(motivos) or 'ninguno'} |")
        return L

    def problemas_humo(self):
        problemas = [f"el comando {r['comando']} devolvió el código {r['rc']}" for r in self.registro if r["rc"] != 0]
        problemas += [f for f in self.fallos if f not in problemas]
        return problemas

    def _campanas_humo(self):
        """[(nombre, carpeta, estado de campana_v3)] de las campañas con bloques (las de calibración no corren bloques)."""
        from campana_v3 import estado as estado_campana
        resultado = []
        for base in (self.rutas.g2, self.rutas.integracion, self.rutas.evaluacion):
            if base.is_dir():
                for carpeta in sorted(p for p in base.iterdir() if (p / "PLAN_V3.json").is_file()):
                    if carpeta.name.startswith("calibracion_"):
                        continue
                    resultado.append((f"{base.name}/{carpeta.name}", carpeta, estado_campana(carpeta)))
        return resultado

    def _comprobar_integracion(self, codigo):
        """Revisión 3.5: en la evaluación y en la integración del humo, un evento de población o de SREX es un fallo y
        una activación de R1 o R2, una advertencia. En su G2 los avisa `ejecutar_piloto`."""
        for nombre, carpeta, e in self._campanas_humo():
            if e["bloques_publicados"] != e["bloques_total"]:
                self.fallos.append(f"{nombre}: {e['bloques_publicados']} de {e['bloques_total']} bloques publicados")
            if e["errores_registrados"]:
                self.advertencias.append(f"{nombre}: hubo errores reintentados en {len(e['errores_registrados'])} bloques")
            if nombre.startswith(("evaluacion/", "integracion/")):
                filas = _ag().cargar_campana(carpeta)["filas"]
                for motivo in _motivos_desborde(filas):
                    self.fallos.append(f"{nombre}: {motivo['codigo']} ({motivo['detalle']})")
                eventos = corridas_con_eventos_32b(filas)
                if eventos["srex"]:
                    self.fallos.append(f"{nombre}: eventos de SREX de 32 bits en {len(eventos['srex'])} corridas "
                                       f"({', '.join(eventos['srex'][:5])})")
                for tipo in ("r1", "r2"):
                    if eventos[tipo]:
                        self.advertencias.append(f"{nombre}: activaciones de {tipo.upper()} en {len(eventos[tipo])} "
                                                 f"corridas ({', '.join(eventos[tipo][:5])})")
        if codigo == 0 and not (self.rutas.res_eval / "FIN.json").is_file():
            self.fallos.append("falta FIN.json: la exportación no terminó")

    def informe_humo(self, problemas, segundos):
        L = ["# Informe de humo (prueba de integración)", "",
             f"Generado el {ahora_utc()}. Perfil `humo`: pipeline completo en miniatura (G2, integración, G3, "
             f"evaluación, verificación, análisis y exportación) en `{CARPETA_HUMO}/`. Sin valor científico. "
             f"Duración total: {segundos:.0f} s.", "", "## Verificación previa de la máquina", ""]
        v = self.verificacion_actual or {}
        if v:
            L.append(f"- Resultado: {'OK' if v.get('ok') else 'no superada (en humo solo se registra)'}"
                     + (f"; motivos: {'; '.join(v.get('motivos') or [])}" if v.get("motivos") else "") + ".")
        else:
            L.append("- No se corrió.")
        L += ["", "## Comandos", "", "| # | Comando | Código | Segundos |", "|---|---|---|---|"]
        for i, r in enumerate(self.registro, 1):
            L.append(f"| {i} | {r['comando']} | {r['rc']} | {r['segundos']} |")
        L += ["", "## Bloques validados por campaña", "",
              "| Campaña | Bloques publicados | Bloques totales | Bloques con errores registrados |", "|---|---|---|---|"]
        for nombre, _, e in self._campanas_humo():
            L.append(f"| {nombre} | {e['bloques_publicados']} | {e['bloques_total']} | {len(e['errores_registrados'])} |")
        L += ["", "## Marcas de condiciones por campaña", "",
              "En el humo, una campaña contaminada es solo una advertencia. Antes de G2 hay que revisar esta tabla "
              "(LEEME_EJECUCION.md, lista previa a G2): una campaña que habría contaminado G2 por motivos distintos de "
              "una carga real del equipo bloquea G2 hasta ajustar el umbral (D-3) con una nota fechada en el protocolo.",
              "", *self._lineas_marcas_humo(),
              "", "## Planes reales de la evaluación (solo preparados)", "",
              "| Plan | Instancias | Bloques |", "|---|---|---|"]
        for nombre, instancias, bloques in self._resumen_planes_reales():
            L.append(f"| {nombre} | {instancias} | {bloques} |" if instancias is not None
                     else f"| {nombre} | no preparado |  |")
        L += ["", "## Salidas del análisis", ""]
        analisis = self.rutas.evaluacion / "analisis"
        producidas = sorted(p.name for p in analisis.iterdir() if p.is_file()) if analisis.is_dir() else []
        L += [f"- {n}" for n in producidas] or ["- Ninguna."]
        faltan = faltantes_analisis(analisis) if analisis.is_dir() else ["(el análisis no se ejecutó)"]
        L += ["", "Faltantes: " + (", ".join(faltan) if faltan else "ninguna."), "", "## Advertencias", ""]
        L += [f"- {a}" for a in self.advertencias] or ["- Ninguna."]
        L += ["", "## Problemas de integración", ""]
        L += [f"- {p}" for p in problemas] or ["- Ninguno."]
        L += ["", "VEREDICTO: HUMO OK, la integración funciona; se puede lanzar la corrida real." if not problemas
              else f"VEREDICTO: HUMO FALLO ({len(problemas)} problemas de integración); no lanzar la corrida real.", ""]
        return "\n".join(L)

    # -- estado --------------------------------------------------------
    def estado(self):
        from campana_v3 import estado as estado_campana
        from campana_v3 import proceso_vivo
        dato = leer_candado(self.rutas.lock)
        pid = dato["pid"] if dato else None
        corriendo = pid is not None and proceso_vivo(pid)
        self.salida(f"Orquestador: {'EN EJECUCIÓN (pid ' + str(pid) + ')' if corriendo else 'no está corriendo'}")
        for fase, titulo, pasos in (("g2", "G2 (piloto)", PASOS_G2), ("evaluacion", "Evaluación", PASOS_EVALUACION)):
            self.salida(f"\n{titulo}")
            siguiente = None
            for numero, nombre in pasos:
                marcador = self.rutas.marcador(fase, numero, nombre)
                if marcador.is_file():
                    try:
                        cuando = json.loads(marcador.read_text(encoding="utf-8")).get("terminado_utc", "")
                    except ValueError:
                        cuando = ""
                    self.salida(f"  [x] {numero}-{nombre} {cuando}")
                else:
                    siguiente = siguiente or f"{numero}-{nombre}"
                    self.salida(f"  [ ] {numero}-{nombre}")
            if siguiente:
                self.salida(f"  siguiente paso: {siguiente}")
            base = self.rutas.fase(fase)
            if base.is_dir():
                for carpeta in sorted(p for p in base.iterdir() if (p / "PLAN_V3.json").is_file()):
                    try:
                        e = estado_campana(carpeta)
                    except Exception as error:  # noqa: BLE001  (el estado no debe romper el informe)
                        self.salida(f"  campaña {carpeta.name}: no se pudo leer el estado ({error})")
                        continue
                    eta = e.get("segundos_restantes_estimados")
                    texto = (f"  campaña {carpeta.name}: bloques {e['bloques_publicados']}/{e['bloques_total']}, "
                             f"corridas {e['corridas_publicadas']}/{e['corridas_previstas']}")
                    if e["bloques_pendientes"] and eta:
                        texto += f", restante estimado {int(eta // 3600)} h {int(eta % 3600 // 60):02d} min"
                    if e["con_intentos_sin_publicar"]:
                        texto += f", en curso: {len(e['con_intentos_sin_publicar'])}"
                    if e["errores_registrados"]:
                        texto += f", bloques con errores registrados: {len(e['errores_registrados'])}"
                    if "-contaminada-" in carpeta.name:
                        texto += ", ARCHIVADA por condiciones"
                    self.salida(texto)
        if self.rutas.inicio_g2.is_file():
            with contextlib.suppress(ValueError, OSError):
                inicio = leer_json(self.rutas.inicio_g2)
                self.salida(f"\nINICIO_G2.json: {len(inicio.get('lanzamientos') or [])} lanzamientos, el primero el "
                            f"{inicio.get('tiempo_utc')}")
        if self.rutas.aborto.is_file():
            aborto = json.loads(self.rutas.aborto.read_text(encoding="utf-8"))
            self.salida("\nG2 ABORTADA:")
            for m in aborto["motivos"]:
                self.salida(f"  - {m['codigo']}: {m['detalle']}")
        fin = self.rutas.res_eval / "FIN.json"
        if fin.is_file():
            self.salida(f"\nEvaluación completa: {fin}")
        ok_humo = self.raiz / CARPETA_HUMO / "HUMO_OK.json"
        if ok_humo.is_file():
            vigente = "vigente" if self.humo_vigente() else "obsoleto (el código cambió)"
            self.salida(f"\nHumo: pasó, {vigente} ({ok_humo})")
        else:
            self.salida(f"\nHumo: sin resultado OK en {self.raiz / CARPETA_HUMO}")
        return 0


# ---------------------------------------------------------------------------
# Candado de instancia única
# ---------------------------------------------------------------------------

def leer_candado(ruta):
    """{"pid", "tiempo_utc"} del candado, o None si no hay uno legible. Acepta el formato anterior (solo el PID)."""
    try:
        texto = Path(ruta).read_text(encoding="utf-8").strip()
    except OSError:
        return None
    try:
        dato = json.loads(texto)
    except ValueError:
        return None
    if isinstance(dato, int):
        return {"pid": dato, "tiempo_utc": None}
    if isinstance(dato, dict) and isinstance(dato.get("pid"), int):
        return dato
    return None


def _candado_obsoleto(dato):
    """R2: el candado se escribió antes del arranque del sistema, o su PID es hoy de un proceso posterior."""
    from campana_v3 import _motivo_pid_obsoleto, arranque_sistema_utc
    return _motivo_pid_obsoleto(dato, arranque_sistema_utc())


@contextlib.contextmanager
def candado(rutas, vivo=None, obsoleto=None):
    """Impide dos orquestadores simultáneos sobre la misma raíz. El candado guarda el PID y la hora UTC; uno escrito
    antes del arranque del sistema, o cuyo PID es hoy de otro proceso, es obsoleto aunque el PID esté vivo (R2)."""
    if vivo is None:
        from campana_v3 import proceso_vivo as vivo
    obsoleto = obsoleto or _candado_obsoleto
    rutas.lock.parent.mkdir(parents=True, exist_ok=True)
    dato = leer_candado(rutas.lock)
    if dato is not None and dato["pid"] != os.getpid():
        motivo = obsoleto(dato) if dato.get("tiempo_utc") else None
        if motivo is None and vivo(dato["pid"]):
            raise ErrorOrquestacion(f"ya hay un orquestador corriendo (pid {dato['pid']}); use `estado` para ver el "
                                    "avance")
    rutas.lock.write_text(json.dumps({"pid": os.getpid(), "tiempo_utc": ahora_utc()}), encoding="utf-8")
    try:
        yield
    finally:
        try:
            if (leer_candado(rutas.lock) or {}).get("pid") == os.getpid():
                rutas.lock.unlink()
        except OSError:
            pass


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def construir_parser():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    # Las opciones globales valen antes y después del subcomando: en el subparser no tienen valor por defecto.
    comunes = argparse.ArgumentParser(add_help=False)
    for objetivo, suprimir in ((parser, False), (comunes, True)):
        defecto = {"default": argparse.SUPPRESS} if suprimir else {}
        objetivo.add_argument("--raiz", type=Path, help="raíz del proyecto",
                              **({"default": argparse.SUPPRESS} if suprimir else {"default": RAIZ_DEFECTO}))
        objetivo.add_argument("--dry-run", action="store_true", **defecto,
                              help="imprime comandos y configuraciones sin ejecutar ni escribir nada")
        objetivo.add_argument("--desacoplar", action="store_true", **defecto,
                              help="se relanza separado de la consola y sale")
        objetivo.add_argument("--sin-humo", action="store_true", **defecto,
                              help="piloto y evaluacion se lanzan sin humo vigente y todo no corre el humo (se registra)")
        objetivo.add_argument("--forzar-condiciones", action="store_true", **defecto,
                              help="salta la verificación previa de la máquina (se registra)")
        objetivo.add_argument("--permitir-arbol-sucio", action="store_true", **defecto,
                              help="piloto arranca con cambios sin confirmar en git (se registra)")
        objetivo.add_argument("--aceptar-bloques-fallidos", action="store_true", **defecto,
                              help="la evaluación sigue con bloques que fallaron tras los reintentos (se registra)")
        objetivo.add_argument("--codigo-distinto-registrado", metavar="TEXTO",
                              **({"default": argparse.SUPPRESS} if suprimir else {"default": None}),
                              help="G3 congela aunque el código difiera del de G2; el texto queda en CONGELADO_G3.json")
        objetivo.add_argument("--datos-olist", type=Path, metavar="DIR",
                              **({"default": argparse.SUPPRESS} if suprimir else {"default": None}),
                              help="verificar y analizar buscan los .npz de Olist por nombre en DIR (R6)")
    sub = parser.add_subparsers(dest="accion", required=True)
    for nombre, ayuda in (("piloto", "G2: piloto de validación"), ("evaluacion", "G3 y corridas de evaluación"),
                          ("todo", "humo, piloto y, si pasan, evaluación"), ("humo", "prueba de integración en miniatura"),
                          ("estado", "avance y pasos hechos"),
                          ("condiciones", "mide la máquina (verificación previa) sin escribir nada")):
        subparser = sub.add_parser(nombre, parents=[comunes], help=ayuda)
        if nombre == "condiciones":
            subparser.add_argument("--segundos", type=float, default=None,
                                   help="duración de la medición (por defecto, la de la verificación previa)")
    return parser


def medir_condiciones(raiz, segundos=None, dry=False, salida=None):
    """Subcomando `condiciones` (I4): mide la máquina como la verificación previa e imprime el resultado. No escribe
    nada ni toma el candado. Devuelve 0 si cumple y 1 si no."""
    import condiciones_v3
    salida = salida or (lambda texto: print(texto, flush=True))
    segundos = segundos or condiciones_v3.SEGUNDOS_VERIFICACION_PREVIA
    if dry:
        salida(f"[dry-run] se mediría la máquina durante {segundos:g} s, como la verificación previa, sin escribir nada")
        return 0
    salida(f"Midiendo la máquina durante {segundos:g} s (no escribe nada; no use el equipo mientras mide)...")
    resultado = condiciones_v3.verificacion_previa(segundos, Path(raiz))
    m = resultado.get("medidas") or {}

    def fmt(valor, decimales=3):
        return "sin lectura" if valor is None else (f"{valor:.{decimales}f}" if isinstance(valor, float) else str(valor))

    energia = m.get("energia_inicio") or {}
    salida(f"Ocupación media del sistema: {fmt(m.get('ocupacion_media'))} (máxima de un paso: "
           f"{fmt(m.get('ocupacion_max'))}; umbral {condiciones_v3.UMBRAL_OCUPACION_PREVIA})")
    salida(f"Corriente: ac = {energia.get('ac')}; batería {energia.get('bateria_pct')} %")
    salida(f"Disco libre: {fmt(m.get('disco_libre_gb'), 1)} GB (mínimo {condiciones_v3.DISCO_MIN_GB}); "
           f"RAM libre: {fmt(m.get('ram_libre_gb'), 1)} GB (mínimo {condiciones_v3.RAM_MIN_GB})")
    salida(f"OneDrive.exe corriendo: {m.get('onedrive_activo')}; plan de energía: {m.get('plan_energia')}")
    salida(f"Arranque del sistema: {m.get('arranque_utc')}; Windows: {m.get('windows')}")
    for proceso in m.get("procesos_cpu") or []:
        salida(f"  CPU en la ventana: {proceso.get('nombre')} (pid {proceso.get('pid')}): {proceso.get('cpu_s')} s")
    salida("CONDICIONES: OK" if resultado.get("ok") else
           "CONDICIONES: NO CUMPLE: " + "; ".join(resultado.get("motivos") or []))
    salida(json.dumps(resultado, indent=2, ensure_ascii=False, default=str))
    return 0 if resultado.get("ok") else 1


def main(argv=None, runner=ejecutar_comando, establecer_despierto=None, popen=subprocess.Popen, construir=None):
    for flujo in (sys.stdout, sys.stderr):
        with contextlib.suppress(Exception):
            flujo.reconfigure(encoding="utf-8", errors="replace")
    args = construir_parser().parse_args(argv)
    raiz = Path(args.raiz)
    opciones = {clave: getattr(args, clave) for clave in OPCIONES_DEFECTO}
    construir = construir or (lambda r, **kw: Orquestador(r, runner=runner, **kw))
    orq = construir(raiz, dry_run=args.dry_run, opciones=opciones)
    if args.accion == "estado":
        return orq.estado()
    if args.accion == "condiciones":
        return medir_condiciones(raiz, args.segundos, args.dry_run)
    if args.accion in ("piloto", "evaluacion") and not orq.como_humo().humo_vigente():
        # I1: piloto y evaluacion exigen el humo vigente para este código; --sin-humo lo salta y queda registrado.
        if args.dry_run:
            print(f"[dry-run] aviso: el humo no está vigente para este código; sin --sin-humo, el lanzamiento real "
                  f"de {args.accion} saldría con el código 3", flush=True)
        elif not opciones["sin_humo"]:
            print(f"ERROR: el humo no está vigente para este código ({raiz / CARPETA_HUMO / 'HUMO_OK.json'}): corra "
                  f"primero `humo` o relance {args.accion} con --sin-humo, que queda registrado", file=sys.stderr,
                  flush=True)
            return 3
        elif not args.desacoplar:
            orq.log(f"ADVERTENCIA el humo no está vigente para este código; {args.accion} se lanza igual por "
                    "--sin-humo (queda registrado)")
    if args.desacoplar:
        extra = opciones_cli(opciones)
        if args.dry_run:
            print("[dry-run] se relanzaría desacoplado: "
                  + " ".join(comando_desacoplado(raiz, args.accion, extra=extra)), flush=True)
        else:
            pid, registro = desacoplar(raiz, args.accion, popen=popen, extra=extra)
            print(f"Orquestador lanzado en segundo plano (pid {pid}). Registro: {registro}\n"
                  f"Avance: python \"{Path(__file__).resolve()}\" --raiz \"{raiz}\" estado", flush=True)
            return 0
    if args.dry_run:
        return _despachar(orq, args.accion, opciones["sin_humo"])
    try:
        with candado(orq.rutas), mantener_despierto(establecer_despierto):
            return _despachar(orq, args.accion, opciones["sin_humo"])
    except ErrorOrquestacion as error:
        print(f"ERROR: {error}", file=sys.stderr, flush=True)
        return 1
    except KeyboardInterrupt:
        orq.log("interrumpido por el usuario; se puede reanudar con el mismo comando")
        return 1


def _despachar(orq, accion, sin_humo=False):
    if sin_humo:
        orq.opciones["sin_humo"] = True
    if accion == "piloto":
        return orq.piloto()
    if accion == "evaluacion":
        return orq.evaluacion()
    if accion == "humo":
        return orq.humo()
    if not sin_humo:
        humo = orq.como_humo()
        if humo.humo_vigente():
            orq.log("el humo ya pasó con este código (campanas_humo/HUMO_OK.json): se omite")
        elif humo.humo() != 0:
            orq.log("el humo falló: no se lanza la corrida real (ver campanas_humo/INFORME_HUMO.md)")
            return 3
    codigo = orq.piloto()
    if codigo != 0:
        orq.log("la evaluación no se corre porque el piloto no cumplió G2" if codigo == 2
                else "el piloto no terminó; la evaluación queda pendiente")
        return codigo
    return orq.evaluacion()


if __name__ == "__main__":
    sys.exit(main())

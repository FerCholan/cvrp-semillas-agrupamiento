"""Sensibilidad por ocupación de la flota (protocolo v3, sección 13, registro c10.23, punto 7).

Repite los contrastes de la familia primaria (Olist, 6 s, estratos sp-100 y sp-500) sin las instancias con ocupación de
0,998 o más. Es descriptivo: no cambia ninguna etiqueta ni confirma H1. El valor 0,998 se eligió con el 14 de 16 a la
vista. Este programa se confirma en git antes de leer los resultados de la evaluación.

Lecturas que quedan fijadas aquí, antes de ver los datos:

- Ocupación: suma de las demandas entre (flota × capacidad), con la flota de la sección 4.2, que es la que carga
  `olist_datos.cargar_instancia_olist` (k_min y, en la partición de prueba, nunca menos que los vehículos de la solución
  mejor conocida del benchmark) y la que usaron las corridas. Solo usa datos de la instancia, no resultados. Se excluye
  con `ocupacion >= UMBRAL_OCUPACION`, sin redondear antes. Si no se puede leer una instancia de un estrato primario, el
  programa se detiene: nunca la cuenta como ocupación 0 ni la deja dentro.
- Mismo estimador, intervalo, Wilcoxon y TOST: no se reimplementa nada. Las filas salen de `construir_puntos` y
  `calcular_contrastes` de analizar_v3 con `solo_primarios=True`, el patrón de su sensibilidad sin bloques marcados
  (I5): la misma imputación de infactibles por par de brazos, las mismas lecturas certificadas (11.2.9) y la misma
  clave de remuestreo. Los pares de las instancias excluidas salen también de los planificados, así que no cuentan
  como faltantes; los que faltan por integridad no detienen la sensibilidad y se publican.
- "Sin Holm": la etiqueta de la sensibilidad es la regla de decisión de la sección 11.2 (`analizar_v3.decidir`) con el
  p de Wilcoxon sin ajustar por multiplicidad, el intervalo bootstrap del estimador de Hodges-Lehmann y la TOST; sin
  pares es "sin datos". La regla de "sin decisión (desborde)" de 11.2.9 no se le aplica, porque compara etiquetas con
  Holm; los pares afectados por eventos de 32 bits se publican en `pares_afectados_32b_sensibilidad`.
- `etiqueta_principal` es la `decision` del análisis principal (todas las instancias, Holm con el m declarado),
  recalculada aquí con las mismas funciones y los mismos argumentos que analizar_v3. `etiqueta_cambia` compara
  `etiqueta_sensibilidad` con `etiqueta_principal`. Como la primera va sin Holm y la segunda con Holm, se publica
  además `etiqueta_todas_sin_holm` (la regla sin Holm sobre todas las instancias), que deja ver si un cambio viene de
  quitar Holm o de quitar instancias. No se comparan los rótulos que acompañan a la etiqueta.

Entradas: las campañas de la evaluación, como en analizar_v3. Solo se leen las de Olist, porque la familia primaria es
de Olist; por eso no hacen falta `--congelada`, `--datos`, `--marcas` ni `--earli`, que no cambian los contrastes
primarios. Salidas, en `--salida` (nunca dentro de una campaña ni en la carpeta de salida de analizar_v3):
contrastes_primarios_sin_ocupacion_alta.csv, ocupacion_instancias.csv y SENSIBILIDAD_OCUPACION.md.

Uso:
    python -B -X utf8 sensibilidad_ocupacion_v3.py --campanas CAMPANA_OLIST [CAMPANA_CVRPLIB] --salida CARPETA
        [--datos-olist DIR] [--remuestreos N] [--remuestreos-sensibilidad N] [--umbral-faltantes X]
"""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path

import numpy as np

import analizar_v3 as av

ROOT = Path(__file__).resolve().parent

# Registro c10.23, punto 7: se excluyen las instancias con ocupación de 0,998 o más. El valor se eligió con el 14 de 16
# de HGS-def en la validación de SP-500 a la vista; no es un umbral preespecificado a ciegas y no decide nada.
UMBRAL_OCUPACION = 0.998
CSV_CONTRASTES = "contrastes_primarios_sin_ocupacion_alta.csv"
CSV_OCUPACION = "ocupacion_instancias.csv"
MD_INFORME = "SENSIBILIDAD_OCUPACION.md"
SALIDAS_ANALIZAR_V3 = ("INFORME_V3.md", "procedencia_analisis.json")   # delatan la carpeta de salida de analizar_v3
SIN_DATOS = "sin datos"
CAMPOS_PRINCIPAL = ("pares_planificados", "pares_faltantes", "pares_afectados_32b", "hl", "ic_hl_lo", "ic_hl_hi",
                    "p_wilcoxon", "p_holm", "p_tost")
CAMPOS_SENSIBILIDAD = ("pares_planificados", "pares_faltantes", "pares_afectados_32b", "imputadas_trat",
                       "imputadas_ctrl", "imputadas_ambos", "victorias", "empates", "derrotas", "dif_media",
                       "ic_media_lo", "ic_media_hi", "hl", "ic_hl_lo", "ic_hl_hi", "p_wilcoxon", "p_tost_inf",
                       "p_tost_sup", "p_tost")
COLUMNAS = (["banco", "estrato", "metrica", "t", "tratamiento", "control", "hipotesis", "delta", "umbral_ocupacion",
             "instancias_estrato", "instancias_excluidas", "n_principal", "n_sensibilidad"]
            + [f"{c}_principal" for c in CAMPOS_PRINCIPAL] + ["m_familia"]
            + [f"{c}_sensibilidad" for c in CAMPOS_SENSIBILIDAD]
            + ["etiqueta_principal", "etiqueta_todas_sin_holm", "etiqueta_sensibilidad", "etiqueta_cambia"])
COLUMNAS_OCUPACION = ["estrato", "instancia", "suma_demandas", "capacidad", "k_min", "flota", "ocupacion",
                      "umbral_ocupacion", "excluida"]


class OcupacionNoDisponible(ValueError):
    """No se puede calcular la ocupación de una instancia de un estrato primario."""


# ---------------------------------------------------------------------------
# Ocupación
# ---------------------------------------------------------------------------

def ocupacion_de_instancia(inst):
    """Ocupación de la flota de una `piloto.Instance`: suma de las demandas / (flota × capacidad).

    `inst.fleet` es la flota de la sección 4.2 cuando la instancia viene de `olist_datos.cargar_instancia_olist`.
    Devuelve dict(suma_demandas, capacidad, flota, k_min, ocupacion); la ocupación es el cociente de dos enteros, sin
    redondear. Falla si los datos no dan una ocupación válida (nunca devuelve 0)."""
    demandas = np.asarray(inst.amounts)
    if demandas.size == 0 or not np.equal(demandas, np.rint(demandas)).all():
        raise OcupacionNoDisponible(f"{inst.name}: las demandas deben ser enteras para calcular la ocupación")
    suma, capacidad, flota = int(demandas.sum()), int(inst.capacity), int(inst.fleet)
    if suma <= 0 or capacidad <= 0 or flota <= 0:
        raise OcupacionNoDisponible(f"{inst.name}: no se puede calcular la ocupación con suma de demandas {suma}, "
                                    f"capacidad {capacidad} y flota {flota}")
    k_min = -(-suma // capacidad)
    if flota < k_min:
        raise OcupacionNoDisponible(f"{inst.name}: la flota ({flota}) es menor que k_min ({k_min}); no es la flota de "
                                    "la sección 4.2 y la ocupación pasaría de 1")
    return {"suma_demandas": suma, "capacidad": capacidad, "flota": flota, "k_min": k_min,
            "ocupacion": suma / (flota * capacidad)}


def excluida(ocupacion, umbral=UMBRAL_OCUPACION):
    """True si la instancia sale de la sensibilidad: ocupación mayor o igual que el umbral, sin redondear antes."""
    return ocupacion >= umbral


def ocupaciones_de(nombres, resolvedores, umbral=UMBRAL_OCUPACION):
    """{nombre: fila de ocupacion_instancias.csv} de las instancias dadas. `resolvedores` son funciones
    `nombre -> Instance` (una por plan de Olist): se usa la primera que la encuentra. Si ninguna puede leer una
    instancia, se detiene con `OcupacionNoDisponible`."""
    salida = {}
    for nombre in sorted(nombres):
        inst, causa = None, "ningún plan de Olist la contiene"
        for resolver in resolvedores:
            try:
                inst = resolver(nombre)
                break
            except (KeyError, FileNotFoundError) as error:
                causa = f"{type(error).__name__}: {error}"
        if inst is None:
            raise OcupacionNoDisponible(
                f"{nombre}: no se pudo leer la instancia ({causa}) y sin ella no hay ocupación. La sensibilidad no se "
                "calcula: una instancia sin dato no se cuenta como ocupación 0 ni se deja dentro (use --datos-olist "
                "si los .npz están en otra carpeta)")
        datos = ocupacion_de_instancia(inst)
        salida[nombre] = {"estrato": av.estrato_de(nombre), "instancia": nombre, **datos,
                          "umbral_ocupacion": umbral, "excluida": excluida(datos["ocupacion"], umbral)}
    return salida


# ---------------------------------------------------------------------------
# Contrastes
# ---------------------------------------------------------------------------

def etiqueta_sin_holm(fila):
    """Etiqueta de la sección 11.2 con el p de Wilcoxon sin ajustar (lectura de "sin Holm"); "sin datos" sin pares."""
    if fila is None or fila.get("p_wilcoxon") is None:
        return SIN_DATOS
    ic = None if fila.get("ic_hl_lo") is None else (fila["ic_hl_lo"], fila["ic_hl_hi"])
    return av.decidir(fila["p_wilcoxon"], ic, fila["delta"], fila["p_tost"])


def _clave(fila):
    return (fila["estrato"], fila["tratamiento"], fila["control"])


def _primarios(corridas, planificados, contexto, umbral_faltantes, entrega=None):
    """Familia primaria en la variante central, con las funciones de analizar_v3 y `solo_primarios=True`."""
    afectadas = {}
    puntos = av.construir_puntos(corridas, contexto["puntos_control"], presupuestos=contexto["presupuestos"],
                                 afectadas=afectadas)
    filas = av.calcular_contrastes(
        puntos, corridas, contexto["plan_brazos"], contexto["puntos_control"], contexto["remuestreos"],
        contexto["remuestreos_sens"], familia=contexto["familia"], planificados=planificados,
        umbral_faltantes=umbral_faltantes, entrega=entrega, presupuestos=contexto["presupuestos"],
        niveles=contexto["niveles"], afectadas=afectadas, solo_primarios=True)
    return [f for f in filas if f["familia"] == "primaria" and f["variante"] == 0]


def filas_de_salida(principal, sensibilidad, ocupaciones, umbral=UMBRAL_OCUPACION):
    """Una fila por contraste primario: el principal, la sensibilidad, las tres etiquetas y `etiqueta_cambia`."""
    sens = {_clave(f): f for f in sensibilidad}
    en_estrato = Counter(o["estrato"] for o in ocupaciones.values())
    fuera = Counter(o["estrato"] for o in ocupaciones.values() if o["excluida"])
    filas = []
    for f in principal:
        s = sens.get(_clave(f))
        fila = {k: f.get(k) for k in ("banco", "estrato", "metrica", "t", "tratamiento", "control", "hipotesis",
                                      "delta")}
        fila.update(umbral_ocupacion=umbral, instancias_estrato=en_estrato[f["estrato"]],
                    instancias_excluidas=fuera[f["estrato"]], n_principal=f["n"],
                    n_sensibilidad=0 if s is None else s["n"], m_familia=f.get("m_familia"))
        fila.update({f"{c}_principal": f.get(c) for c in CAMPOS_PRINCIPAL})
        fila.update({f"{c}_sensibilidad": None if s is None else s.get(c) for c in CAMPOS_SENSIBILIDAD})
        fila["etiqueta_principal"] = f["decision"]
        fila["etiqueta_todas_sin_holm"] = etiqueta_sin_holm(f)
        fila["etiqueta_sensibilidad"] = etiqueta_sin_holm(s)
        fila["etiqueta_cambia"] = fila["etiqueta_sensibilidad"] != fila["etiqueta_principal"]
        filas.append(fila)
    return filas


def calcular(campanas, resolver=None, datos_olist=None, remuestreos=av.REMUESTREOS,
             remuestreos_sens=av.REMUESTREOS_SENSIBILIDAD, permitir_iteraciones=False,
             umbral_faltantes=av.UMBRAL_FALTANTES, umbral=UMBRAL_OCUPACION):
    """Calcula el principal y la sensibilidad sin escribir nada. `resolver` (`nombre -> Instance`) es para las pruebas,
    como en `analizar_v3.analizar`; sin él, cada plan de Olist usa `analizar_v3.crear_resolver`, que exige el SHA-256
    que el plan registra para cada .npz (R6)."""
    de_olist, ignoradas = [], []
    for raiz in campanas:
        (de_olist if av.cargar_plan(raiz)["banco"] == "olist" else ignoradas).append(Path(raiz))
    if not de_olist:
        raise ValueError("ninguna campaña es de Olist: la familia primaria es de Olist a 6 s (protocolo, sección 11.1)")
    datos_leidos = {}
    corridas, planes, _ = av.cargar_campanas(de_olist, resolver, datos_olist=datos_olist, leidos=datos_leidos)
    # Lo que sigue arma el análisis principal igual que analizar_v3.analizar.
    puntos_control, plan_brazos, presupuestos = {}, {}, {}
    for plan in planes.values():
        if plan.get("iteraciones") is not None and not permitir_iteraciones:
            raise ValueError("el plan limita por iteraciones: el tiempo de las trazas no es el presupuesto "
                             "(use permitir_iteraciones solo para diagnóstico)")
        puntos_control[plan["banco"]] = [float(x) for x in plan["puntos_control"]]
        presupuestos[plan["banco"]] = float(plan.get("presupuesto_s") or av.PRESUPUESTO_S)
        plan_brazos.setdefault(plan["banco"], [])
        plan_brazos[plan["banco"]] += [b for b in plan["brazos"] if b not in plan_brazos[plan["banco"]]]
    if av.PUNTO_FOCAL["olist"] not in puntos_control["olist"]:
        raise ValueError(f"el plan de Olist no tiene el punto de control de {av.PUNTO_FOCAL['olist']:g} s de la "
                         f"familia primaria: {puntos_control['olist']}")
    nivel = av.nivel_olist(planes)
    familia = None
    for plan in planes.values():
        familia = (familia or set()) | av.familia_declarada(plan, plan["brazos"])
    contexto = {"puntos_control": puntos_control, "plan_brazos": plan_brazos, "presupuestos": presupuestos,
                "niveles": {"olist": nivel} if nivel is not None else {}, "familia": familia,
                "remuestreos": remuestreos, "remuestreos_sens": remuestreos_sens}
    planificados = av.planificados_desde_planes(planes, corridas)
    # Ocupación de todas las instancias de los estratos primarios, leídas o solo planificadas, antes de contrastar.
    nombres = {instancia for (banco, estrato), pares in planificados.items()
               if banco == "olist" and estrato in av.ESTRATOS_PRIMARIOS for instancia, _ in pares}
    resolvedores = [resolver] if resolver is not None else [
        av.crear_resolver(plan, raiz, datos_olist=datos_olist, leidos=datos_leidos) for raiz, plan in planes.items()]
    ocupaciones = ocupaciones_de(nombres, resolvedores, umbral)
    excluidas = {nombre for nombre, o in ocupaciones.items() if o["excluida"]}
    principal = _primarios(corridas, planificados, contexto, umbral_faltantes,
                           av.tasas_de_entrega(av.tasas_inyeccion(corridas)))
    if familia is not None:
        obtenida = {_clave(f) for f in principal}
        if obtenida != familia:
            raise av.FamiliaPrimariaIncompleta(
                f"la familia primaria declarada tiene {len(familia)} contrastes y se calcularon {len(obtenida)}; "
                f"faltan: {sorted(familia - obtenida)}; sobran: {sorted(obtenida - familia)}")
    # Sensibilidad: las instancias excluidas salen de las corridas y de los pares planificados; los pares que faltan
    # por integridad no la detienen (quedan en pares_faltantes), como en la sensibilidad sin bloques marcados.
    restantes = [c for c in corridas if c.instancia not in excluidas]
    planificados_sin = {clave: {par: brazos for par, brazos in pares.items() if par[0] not in excluidas}
                        for clave, pares in planificados.items()}
    sensibilidad = _primarios(restantes, planificados_sin, contexto, 1.0)
    return {"filas": filas_de_salida(principal, sensibilidad, ocupaciones, umbral), "ocupaciones": ocupaciones,
            "excluidas": sorted(excluidas), "principal": principal, "sensibilidad": sensibilidad, "umbral": umbral,
            "campanas": de_olist, "ignoradas": ignoradas, "datos_leidos": dict(sorted(datos_leidos.items())),
            "remuestreos": remuestreos, "umbral_faltantes": umbral_faltantes}


# ---------------------------------------------------------------------------
# Salidas
# ---------------------------------------------------------------------------

def _tabla(filas, columnas, formato=None):
    formato = formato or {}
    lineas = ["| " + " | ".join(columnas) + " |", "|" + "|".join("---" for _ in columnas) + "|"]
    for f in filas:
        celdas = []
        for c in columnas:
            v = f.get(c)
            celdas.append("" if v is None else formato[c](v) if c in formato
                          else f"{v:.3f}" if isinstance(v, float) else str(v))
        lineas.append("| " + " | ".join(celdas) + " |")
    return "\n".join(lineas)


def _sha256(ruta):
    resumen = sha256()
    with open(ruta, "rb") as archivo:
        for bloque in iter(lambda: archivo.read(1 << 20), b""):
            resumen.update(bloque)
    return resumen.hexdigest()


def generar_informe(res):
    filas, umbral = res["filas"], res["umbral"]
    ocupaciones = sorted(res["ocupaciones"].values(), key=lambda o: (o["estrato"], o["instancia"]))
    fuera = [o for o in ocupaciones if o["excluida"]]
    m = filas[0]["m_familia"] if filas else None
    texto_umbral = f"{umbral:g}".replace(".", ",")
    L = ["# Sensibilidad por ocupación de la flota (protocolo v3, registro c10.23, punto 7)", ""]
    L += ["Informe generado de forma determinista por `sensibilidad_ocupacion_v3.py`, con las funciones de "
          "`analizar_v3.py`.", ""]
    L += [f"**Es descriptivo: no cambia ninguna etiqueta ni confirma H1.** El valor {texto_umbral} se eligió con el "
          "14 de 16 a la vista (registro c10.23, punto 7), es decir, después de conocer la factibilidad de HGS-def a "
          "20 s en la validación de SP-500.", ""]
    L += ["## 1. Qué se calcula", ""]
    L += [f"- Los contrastes de la familia primaria (Olist, 6 s, estratos sp-100 y sp-500) se repiten sin las "
          f"instancias con ocupación de {texto_umbral} o más.",
          "- La ocupación es la suma de las demandas entre (flota × capacidad), con la flota de la sección 4.2 del "
          "protocolo, que es la que carga `olist_datos.cargar_instancia_olist` y la que usaron las corridas. Solo usa "
          f"datos de la instancia. Una instancia sale si su ocupación es mayor o igual que {texto_umbral}, sin "
          "redondear antes de comparar.",
          "- Mismo estimador (Hodges-Lehmann), mismo intervalo (bootstrap del 95 %), misma prueba de Wilcoxon y misma "
          "TOST que el análisis principal, calculados con las mismas funciones, la misma imputación de las corridas "
          "sin solución factible y las mismas lecturas certificadas.",
          "- Va sin Holm: `etiqueta_sensibilidad` aplica la regla de decisión de la sección 11.2 con el p de Wilcoxon "
          "sin ajustar. La regla de \"sin decisión (desborde)\" de la sección 11.2.9 no se le aplica; los pares "
          "afectados por eventos de 32 bits quedan fuera, como en el principal, y se cuentan en "
          "`pares_afectados_32b_sensibilidad`.",
          f"- `etiqueta_principal` es la del análisis principal, con todas las instancias y Holm con m = {m}, "
          "recalculada aquí con las mismas funciones. `etiqueta_todas_sin_holm` aplica la regla sin Holm a todas las "
          "instancias: deja ver si un cambio viene de quitar Holm o de quitar instancias. `etiqueta_cambia` compara "
          "`etiqueta_sensibilidad` con `etiqueta_principal`. No se comparan los rótulos que acompañan a la etiqueta.",
          "- Los pares que faltan por integridad no detienen la sensibilidad: se cuentan en "
          "`pares_faltantes_sensibilidad`.",
          f"- Tabla completa en `{CSV_CONTRASTES}`; ocupación de cada instancia de los estratos primarios en "
          f"`{CSV_OCUPACION}`.", ""]
    L += ["## 2. Instancias excluidas", ""]
    resumen = []
    for estrato in sorted({o["estrato"] for o in ocupaciones}):
        del_estrato = [o for o in ocupaciones if o["estrato"] == estrato]
        quedan = [o["ocupacion"] for o in del_estrato if not o["excluida"]]
        resumen.append({"estrato": estrato, "instancias": len(del_estrato),
                        "excluidas": sum(o["excluida"] for o in del_estrato),
                        "ocupacion_maxima_de_las_que_quedan": max(quedan) if quedan else None})
    seis = {"ocupacion": lambda x: f"{x:.6f}", "ocupacion_maxima_de_las_que_quedan": lambda x: f"{x:.6f}"}
    L += [_tabla(resumen, ["estrato", "instancias", "excluidas", "ocupacion_maxima_de_las_que_quedan"], seis), ""]
    if fuera:
        L += [f"Instancias con ocupación de {texto_umbral} o más ({len(fuera)}). La ocupación se muestra con 6 "
              "decimales; la comparación usa el cociente sin redondear.", ""]
        L += [_tabla(fuera, ["estrato", "instancia", "suma_demandas", "flota", "capacidad", "ocupacion"], seis), ""]
    else:
        L += ["Ninguna instancia de los estratos primarios llega al umbral: la sensibilidad repite el análisis "
              "principal sin Holm.", ""]
    L += ["## 3. Contrastes de la familia primaria sin esas instancias", ""]
    L += ["Diferencia = tratamiento menos control (negativa significa menor brecha); δ = 0,5 pp. Las columnas `hl`, "
          "`ic_hl_lo`, `ic_hl_hi`, `p_wilcoxon` y `p_tost` son las de la sensibilidad; `n_principal` y "
          "`n_sensibilidad` son los pares antes y después de excluir.", ""]
    tabla = [{**f, **{c: f[f"{c}_sensibilidad"] for c in ("hl", "ic_hl_lo", "ic_hl_hi", "p_wilcoxon", "p_tost")}}
             for f in filas]
    L += [_tabla(tabla, ["estrato", "tratamiento", "control", "n_principal", "n_sensibilidad", "hl", "ic_hl_lo",
                         "ic_hl_hi", "p_wilcoxon", "p_tost", "etiqueta_principal", "etiqueta_todas_sin_holm",
                         "etiqueta_sensibilidad", "etiqueta_cambia"],
                 {"p_wilcoxon": lambda x: f"{x:.4f}", "p_tost": lambda x: f"{x:.4f}",
                  "etiqueta_cambia": lambda x: "sí" if x else "no"}), ""]
    L += ["## 4. Etiquetas que cambian", ""]
    cambian = [f for f in filas if f["etiqueta_cambia"]]
    if cambian:
        L += [f"Cambia la etiqueta de {len(cambian)} de {len(filas)} contrastes:", ""]
        for f in cambian:
            linea = (f"- {f['estrato']}, {f['tratamiento']} frente a {f['control']}: \"{f['etiqueta_principal']}\" en "
                     f"el análisis principal y \"{f['etiqueta_sensibilidad']}\" sin las instancias de ocupación alta "
                     f"(n de {f['n_principal']} a {f['n_sensibilidad']}).")
            if f["etiqueta_todas_sin_holm"] != f["etiqueta_principal"]:
                linea += (f" Con todas las instancias y sin Holm ya era \"{f['etiqueta_todas_sin_holm']}\": el cambio "
                          "no se puede atribuir solo a las instancias excluidas.")
            L.append(linea)
        por_holm = sum(f["etiqueta_todas_sin_holm"] != f["etiqueta_principal"] for f in cambian)
        L += ["", f"En {por_holm} de esos {len(cambian)} contrastes la etiqueta ya era distinta de la principal con "
                  "todas las instancias y sin Holm. Cada cambio se dice junto al resultado principal de su contraste. "
                  "Ninguno cambia una etiqueta del análisis principal ni confirma H1.", ""]
    else:
        L += [f"Ninguna etiqueta cambia sin las instancias de ocupación alta (0 de {len(filas)} contrastes).", ""]
    L += ["## 5. Procedencia", ""]
    L += ["- Campañas de Olist analizadas: " + ", ".join(f"`{c}`" for c in res["campanas"]) + "."]
    if res["ignoradas"]:
        L += ["- Campañas que no son de Olist, que no entran en la familia primaria y no se leen: "
              + ", ".join(f"`{c}`" for c in res["ignoradas"]) + "."]
    L += [f"- Remuestreos del bootstrap: {res['remuestreos']}. Umbral de pares faltantes del análisis principal: "
          f"{res['umbral_faltantes']:g}."]
    L += ["- SHA-256 del código: " + "; ".join(
        f"`{p.name}` {_sha256(p)}" for p in (Path(__file__), Path(av.__file__), ROOT / "olist_datos.py",
                                             ROOT / "piloto.py") if p.exists()) + "."]
    if res["datos_leidos"]:
        L += ["- Datos de Olist leídos, con el SHA-256 que registra el plan: "
              + "; ".join(f"`{ruta}` {suma}" for ruta, suma in res["datos_leidos"].items()) + "."]
    L.append("")
    return av.sanear_texto("\n".join(L))


def escribir(res, salida):
    salida = Path(salida)
    salida.mkdir(parents=True, exist_ok=True)
    av.escribir_csv(salida / CSV_CONTRASTES, res["filas"], COLUMNAS)
    # La ocupación se escribe con toda su precisión (escribir_csv redondea los demás reales a 6 decimales).
    av.escribir_csv(salida / CSV_OCUPACION,
                    [{**o, "ocupacion": repr(o["ocupacion"])}
                     for o in sorted(res["ocupaciones"].values(), key=lambda o: (o["estrato"], o["instancia"]))],
                    COLUMNAS_OCUPACION)
    (salida / MD_INFORME).write_text(generar_informe(res), encoding="utf-8")


def sensibilidad_ocupacion(campanas, salida, **opciones):
    """Calcula la sensibilidad y escribe sus tres archivos en `salida`, que no puede estar dentro de una campaña ni ser
    la carpeta de salida de analizar_v3 (orquestar_v3 la vacía, la copia y guarda sus SHA-256 en FIN.json). Las
    opciones son las de `calcular`. No escribe nada si el cálculo falla."""
    destino = Path(salida).resolve()
    for raiz in campanas:
        if Path(raiz).resolve() in (destino, *destino.parents):
            raise ValueError(f"--salida {salida} está dentro de la campaña {raiz}: este programa no escribe en las "
                             "carpetas de campaña")
    for nombre in SALIDAS_ANALIZAR_V3:
        if (destino / nombre).exists():
            raise ValueError(f"--salida {salida} es una carpeta de salida de analizar_v3 (contiene {nombre}): esta "
                             "sensibilidad va en otra carpeta")
    res = calcular(campanas, **opciones)
    escribir(res, salida)
    return res


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--campanas", nargs="+", required=True, type=Path,
                   help="campañas de la evaluación; solo se leen las de Olist")
    p.add_argument("--salida", required=True, type=Path, help="carpeta de las salidas, fuera de las campañas")
    p.add_argument("--datos-olist", type=Path, metavar="DIR",
                   help="carpeta donde buscar por nombre los .npz de Olist, con el SHA-256 del plan (R6)")
    p.add_argument("--remuestreos", type=int, default=av.REMUESTREOS)
    p.add_argument("--remuestreos-sensibilidad", type=int, default=av.REMUESTREOS_SENSIBILIDAD)
    p.add_argument("--permitir-iteraciones", action="store_true", help="Solo diagnóstico: planes limitados por iteraciones.")
    p.add_argument("--umbral-faltantes", type=float, default=av.UMBRAL_FALTANTES,
                   help="El de analizar_v3 para el análisis principal (11.2.8); la sensibilidad nunca se detiene por "
                        "pares faltantes.")
    a = p.parse_args(argv)
    res = sensibilidad_ocupacion(a.campanas, a.salida, datos_olist=a.datos_olist, remuestreos=a.remuestreos,
                                 remuestreos_sens=a.remuestreos_sensibilidad,
                                 permitir_iteraciones=a.permitir_iteraciones, umbral_faltantes=a.umbral_faltantes)
    cambian = sum(f["etiqueta_cambia"] for f in res["filas"])
    print(f"Sensibilidad por ocupación escrita en {a.salida}: {len(res['excluidas'])} instancias excluidas y "
          f"{cambian} de {len(res['filas'])} etiquetas distintas de la principal (descriptivo).")


if __name__ == "__main__":
    main()

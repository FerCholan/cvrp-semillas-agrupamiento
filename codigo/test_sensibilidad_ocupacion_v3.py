"""Pruebas de sensibilidad_ocupacion_v3 (registro c10.23, punto 7) con datos sintéticos de resultado conocido."""
import csv
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

import analizar_v3 as av
import piloto
import sensibilidad_ocupacion_v3 as so
import test_analizar_v3 as tav

N = 16
TODAS, NINGUNA = set(range(N)), set()
ALTAS = set(range(10))                 # instancias de sp-100 con ocupación 1,0 (capacidad 2)
BAJAS = TODAS - ALTAS                  # instancias de sp-100 con ocupación 0,5 (capacidad 4)
BRAZOS = ["hgs", "km8-hgs", "db8-hgs", "rc8-hgs", "acs", "km1-acs", "db1-acs", "rc1-acs"]
# Instancias en que cada brazo solo tiene la solución mala (brecha 16,67 %) a los 6 s; en las demás ya tiene la buena.
MALO = {
    # km8 gana a hgs y a rc8 solo en las ALTAS; db8 gana en todas; km1 empata con acs y con rc1; db1 gana a acs y a rc1
    # en las ALTAS y pierde en las BAJAS.
    "sp-100": {"hgs": TODAS, "km8-hgs": BAJAS, "db8-hgs": NINGUNA, "rc8-hgs": TODAS,
               "acs": ALTAS, "km1-acs": ALTAS, "db1-acs": BAJAS, "rc1-acs": ALTAS},
    "sp-500": {"hgs": TODAS, "km8-hgs": TODAS, "db8-hgs": NINGUNA, "rc8-hgs": TODAS,
               "acs": TODAS, "km1-acs": TODAS, "db1-acs": TODAS, "rc1-acs": TODAS},
}
MALO["rio-100"] = MALO["sp-500"]
CAPACIDADES = {"sp-100": [2 if i in ALTAS else 4 for i in range(N)], "sp-500": [4] * N, "rio-100": [2] * N}
PARES = [("km8-hgs", "hgs"), ("db8-hgs", "hgs"), ("km8-hgs", "rc8-hgs"), ("db8-hgs", "rc8-hgs"),
         ("km1-acs", "acs"), ("db1-acs", "acs"), ("km1-acs", "rc1-acs"), ("db1-acs", "rc1-acs")]
ARCHIVOS = {"contrastes_primarios_sin_ocupacion_alta.csv", "SENSIBILIDAD_OCUPACION.md", "ocupacion_instancias.csv"}


def instancia(nombre, capacidad):
    """La instancia de test_analizar_v3 (4 clientes de demanda 1 y flota 2) con otra capacidad: la ocupación es
    4 / (2 × capacidad), 1,0 con capacidad 2 y 0,5 con capacidad 4. Las rutas buenas y malas caben en las dos."""
    return piloto.Instance(nombre, tav.COORDS, np.array([0, 1, 1, 1, 1]), capacidad, 2, tav.DIST, tav.REF)


def de_demandas(demandas, capacidad, flota):
    """Instancia mínima para probar solo la ocupación."""
    n = len(demandas)
    return piloto.Instance("olist-sp-100-test-000", np.zeros((n, 2)), np.asarray(demandas), capacidad, flota,
                           np.zeros((n, n), dtype=np.int64), 1.0)


def escribir_campana(raiz, capacidades=CAPACIDADES, estratos=("sp-100", "sp-500"), puntos_control=(1, 6),
                     presupuesto=7, mutar=None, brazos=BRAZOS, familia=None):
    """Campaña de Olist sintética. Por defecto, con el diseño de una noche (c10.25): presupuesto de 7 s y puntos de
    control [1, 6]. `mutar(fila, estrato, i, brazo)`, si se da, cambia cada fila antes de escribirla. `brazos` y
    `familia` dan al plan la forma del de la evaluación: los brazos de `orquestar_v3.brazos_olist` y la clave
    `familia_primaria`. Un brazo `+cal` se comporta como su base en `MALO`, y uno que no está ahí solo tiene la
    solución mala a los 6 s. Devuelve ({nombre: Instance}, plan)."""
    raiz = Path(raiz)
    instancias, bloques = {}, []
    for est in estratos:
        for i in range(N):
            inst = instancia(f"olist-{est}-test-{i:03d}", capacidades[est][i])
            instancias[inst.name] = inst
            bloques.append({"id": f"{inst.name}__s{100000 + i}", "instancia": inst.name, "semilla": 100000 + i,
                            "brazos": list(brazos)})
    plan = {"banco": "olist", "brazos": list(brazos), "puntos_control": list(puntos_control),
            "presupuesto_s": presupuesto, "iteraciones": None,
            "instancias": [{"nombre": n, "estrato": n[len("olist-"):-4]} for n in instancias],
            "bloques": bloques, "hashes": {}}
    if familia is not None:
        plan["familia_primaria"] = familia
    raiz.mkdir(parents=True, exist_ok=True)
    (raiz / "PLAN_V3.json").write_text(json.dumps(plan), encoding="utf-8")
    for b in bloques:
        inst = instancias[b["instancia"]]
        est, i = inst.name[len("olist-"):-len("-test-000")], int(inst.name[-3:])
        filas = []
        for brazo in brazos:
            # La mejora tardía llega después de 6 s más la banda de reloj de ACS (0,8 s) y antes del presupuesto.
            malo = MALO[est].get(brazo.replace("+cal", ""), TODAS)
            eventos = [(0.5, tav.MALAS), (presupuesto - 0.1 if i in malo else 2.0, tav.BUENAS)]
            sembrado = brazo.startswith(("km", "db", "rc", "nn", "cw", "rs"))
            f = tav.fila(inst, brazo, b["semilla"], eventos, prep=0.3 if sembrado else 0.0,
                         inyectada=True if sembrado else None, segundos=float(presupuesto))
            f["semilla_replica"], f["bloque"] = b["semilla"], b["id"]
            if sembrado:
                f["detalle"].update(segundos_semillas=0.2, hay_semilla_factible=True, n_semillas_inyectadas=1,
                                    semillas=[{"factible": True, "camino": "cercano", "segundos": 0.2}])
            if mutar is not None:
                mutar(f, est, i, brazo)
            filas.append(f)
        carpeta = raiz / "bloques" / b["id"] / "final"
        carpeta.mkdir(parents=True)
        (carpeta / "soluciones.jsonl").write_text("\n".join(json.dumps(x) for x in filas) + "\n", encoding="utf-8")
    return instancias, plan


def leer_csv(ruta):
    with open(ruta, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def archivos_de(carpeta):
    return {p.relative_to(carpeta).as_posix(): p.read_bytes() for p in sorted(Path(carpeta).rglob("*")) if p.is_file()}


class Ocupacion(unittest.TestCase):
    def test_el_umbral_es_0_998(self):
        self.assertEqual(so.UMBRAL_OCUPACION, 0.998)

    def test_es_la_suma_de_las_demandas_entre_flota_por_capacidad(self):
        o = so.ocupacion_de_instancia(de_demandas([0, 5000, 4979], 5000, 2))
        self.assertEqual(o, {"suma_demandas": 9979, "capacidad": 5000, "flota": 2, "k_min": 2, "ocupacion": 0.9979})
        # Con la flota de la sección 4.2 mayor que k_min (la mejor conocida usa un vehículo más), baja la ocupación.
        o = so.ocupacion_de_instancia(de_demandas([0, 5000, 4980], 5000, 3))
        self.assertEqual((o["k_min"], o["flota"]), (2, 3))
        self.assertEqual(o["ocupacion"], 9980 / 15000)

    def test_bordes_del_umbral_sin_redondear(self):
        casos = [([0, 9979], 10000, 1, False),                 # 0,9979 no se excluye
                 ([0, 9980], 10000, 1, True),                  # 0,998 sí
                 ([0, 10000], 10000, 1, True),                 # 1,0 sí
                 ([0, 1000, 996], 1000, 2, True),              # 0,998 con dos vehículos
                 ([0] + [159680] * 3, 160000, 3, True),        # 0,998 con la capacidad de Olist
                 # 2.075.839 / 2.080.000 = 0,99799952: con 6 decimales se lee 0,998000, pero es menor que 0,998.
                 ([0] + [159680] * 12 + [159679], 160000, 13, False)]
        for demandas, capacidad, flota, esperado in casos:
            with self.subTest(demandas=sum(demandas), capacidad=capacidad, flota=flota):
                o = so.ocupacion_de_instancia(de_demandas(demandas, capacidad, flota))["ocupacion"]
                self.assertEqual(so.excluida(o), esperado)
        self.assertEqual(f"{2075839 / 2080000:.6f}", "0.998000")
        self.assertFalse(so.excluida(0.9979))
        self.assertTrue(so.excluida(0.998))
        self.assertTrue(so.excluida(1.0))

    def test_sin_datos_validos_falla_y_nunca_vale_cero(self):
        casos = {"capacidad": de_demandas([0, 5], 0, 1), "flota": de_demandas([0, 5], 10, 0),
                 "demanda": de_demandas([0, 0], 10, 1), "k_min": de_demandas([0, 9, 9], 10, 1),
                 "enteras": de_demandas([0, 2.5], 10, 1)}
        for texto, inst in casos.items():
            with self.subTest(caso=texto), self.assertRaises(so.OcupacionNoDisponible) as error:
                so.ocupacion_de_instancia(inst)
            self.assertIn(inst.name, str(error.exception))


class EtiquetaSinHolm(unittest.TestCase):
    """Lectura de "sin Holm": la regla de 11.2.4 con el p de Wilcoxon sin ajustar."""

    def fila(self, **cambios):
        return {"p_wilcoxon": 0.03, "p_holm": 0.48, "ic_hl_lo": -5.0, "ic_hl_hi": -1.0, "delta": 0.5, "p_tost": 0.9,
                **cambios}

    def test_decide_con_el_p_sin_ajustar(self):
        self.assertEqual(so.etiqueta_sin_holm(self.fila()), "mejora")              # con p de Holm sería inconcluso
        self.assertEqual(av.decidir(0.48, (-5.0, -1.0), 0.5, 0.9), "inconcluso")
        self.assertEqual(so.etiqueta_sin_holm(self.fila(ic_hl_lo=1.0, ic_hl_hi=5.0)), "empeora")
        self.assertEqual(so.etiqueta_sin_holm(self.fila(p_wilcoxon=0.2, p_tost=0.01)), "sin efecto práctico")
        self.assertEqual(so.etiqueta_sin_holm(self.fila(p_wilcoxon=0.2)), "inconcluso")
        self.assertEqual(so.etiqueta_sin_holm(self.fila(ic_hl_hi=-0.4)), "inconcluso")   # el intervalo toca -δ

    def test_sin_pares_no_hay_etiqueta(self):
        self.assertEqual(so.etiqueta_sin_holm(None), "sin datos")
        self.assertEqual(so.etiqueta_sin_holm(self.fila(p_wilcoxon=None)), "sin datos")

    def test_un_cambio_que_viene_de_quitar_holm_se_marca_y_se_distingue(self):
        # Sin ninguna instancia excluida, la etiqueta puede cambiar solo por quitar Holm: etiqueta_cambia compara con la
        # principal (con Holm) y etiqueta_todas_sin_holm deja ver de dónde viene el cambio.
        principal = self.fila(banco="olist", estrato="sp-500", metrica="gap@6", t=6.0, tratamiento="km8-hgs",
                              control="hgs", hipotesis="H1", n=3, m_familia=16, decision="inconcluso")
        ocupaciones = {f"olist-sp-500-test-{i:03d}": {
            "estrato": "sp-500", "instancia": f"olist-sp-500-test-{i:03d}", "suma_demandas": 1, "capacidad": 2,
            "k_min": 1, "flota": 1, "ocupacion": 0.5, "umbral_ocupacion": 0.998, "excluida": False} for i in range(3)}
        filas = so.filas_de_salida([principal], [dict(principal)], ocupaciones)
        self.assertEqual(len(filas), 1)
        f = filas[0]
        self.assertEqual((f["etiqueta_principal"], f["etiqueta_todas_sin_holm"], f["etiqueta_sensibilidad"],
                          f["etiqueta_cambia"], f["instancias_excluidas"], f["n_principal"], f["n_sensibilidad"]),
                         ("inconcluso", "mejora", "mejora", True, 0, 3, 3))
        informe = so.generar_informe({"filas": filas, "ocupaciones": ocupaciones, "umbral": 0.998,
                                      "campanas": [Path("c")], "ignoradas": [], "datos_leidos": {},
                                      "remuestreos": 10000, "umbral_faltantes": 0.05})
        seccion = informe.split("## 4. Etiquetas que cambian", 1)[1].split("\n## ", 1)[0]
        self.assertIn("Cambia la etiqueta de 1 de 1 contrastes", seccion)
        self.assertIn('Con todas las instancias y sin Holm ya era "mejora": el cambio no se puede atribuir solo a las '
                      'instancias excluidas.', seccion)
        self.assertIn("En 1 de esos 1 contrastes la etiqueta ya era distinta de la principal con todas las instancias "
                      "y sin Holm", seccion)
        self.assertIn("| inconcluso | mejora | mejora | sí |", informe)


class Escenario(unittest.TestCase):
    """Diseño de una noche. En sp-100 se excluyen 10 de 16 instancias; en sp-500, ninguna. Además hay un estrato
    secundario (rio-100) con todas las instancias llenas y una campaña de CVRPLIB, que no entran."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        tmp = Path(cls.tmp.name)
        cls.raiz, cls.cvrp, cls.salida = tmp / "olist", tmp / "cvrp", tmp / "salida"
        cls.instancias, cls.plan = escribir_campana(cls.raiz, estratos=("sp-100", "sp-500", "rio-100"))
        x = tav.instancia("X-n5-k2")
        tav.escribir_campana(cls.cvrp, "cvrplib", [x], ["hgs", "acs"], [201], [2, 8],
                             lambda inst, brazo, r, k: tav.fila(inst, brazo, r, [(0.5, tav.BUENAS)]))
        cls.antes = archivos_de(cls.raiz)
        cls.pedidas = []

        def resolver(nombre):
            cls.pedidas.append(nombre)
            return cls.instancias[nombre]

        cls.resolver = staticmethod(resolver)
        cls.res = so.sensibilidad_ocupacion([cls.raiz, cls.cvrp], cls.salida, resolver=resolver, remuestreos=200,
                                            remuestreos_sens=50)
        cls.filas = leer_csv(cls.salida / so.CSV_CONTRASTES)
        cls.por = {(f["estrato"], f["tratamiento"], f["control"]): f for f in cls.filas}
        cls.informe = (cls.salida / so.MD_INFORME).read_text(encoding="utf-8")

    def test_escribe_sus_tres_archivos_y_no_toca_la_campana(self):
        self.assertEqual((so.CSV_CONTRASTES, so.MD_INFORME, so.CSV_OCUPACION),
                         ("contrastes_primarios_sin_ocupacion_alta.csv", "SENSIBILIDAD_OCUPACION.md",
                          "ocupacion_instancias.csv"))
        self.assertEqual({p.name for p in self.salida.iterdir()}, ARCHIVOS)
        self.assertEqual(archivos_de(self.raiz), self.antes)

    def test_instancias_excluidas_con_su_ocupacion(self):
        esperadas = [f"olist-sp-100-test-{i:03d}" for i in sorted(ALTAS)]
        self.assertEqual(self.res["excluidas"], esperadas)
        filas = leer_csv(self.salida / so.CSV_OCUPACION)
        self.assertEqual(len(filas), 2 * N)                                  # solo los estratos primarios
        self.assertEqual({f["estrato"] for f in filas}, {"sp-100", "sp-500"})
        for f in filas:
            alta = f["instancia"] in esperadas
            self.assertEqual((f["suma_demandas"], f["flota"], f["capacidad"], f["k_min"], f["ocupacion"],
                              f["umbral_ocupacion"], f["excluida"]),
                             ("4", "2", "2" if alta else "4", "2" if alta else "1", "1.0" if alta else "0.5", "0.998",
                              str(alta)), f["instancia"])
        for nombre in esperadas:
            self.assertIn(f"| sp-100 | {nombre} | 4 | 2 | 2 | 1.000000 |", self.informe)
        self.assertNotIn("olist-sp-500-test-000 |", self.informe)

    def test_es_la_familia_primaria_a_6_s(self):
        self.assertEqual(len(self.filas), 16)
        self.assertEqual(set(self.por), {(e, t, c) for e in ("sp-100", "sp-500") for t, c in PARES})
        self.assertEqual({(f["banco"], f["metrica"], f["t"], f["m_familia"], f["umbral_ocupacion"]) for f in self.filas},
                         {("olist", "gap@6", "6.0", "16", "0.998")})

    def test_el_n_baja_y_los_pares_excluidos_no_entran(self):
        for (estrato, _, _), f in self.por.items():
            esperado = ("16", "6", "10") if estrato == "sp-100" else ("16", "16", "0")
            self.assertEqual((f["n_principal"], f["n_sensibilidad"], f["instancias_excluidas"]), esperado)
            self.assertEqual((f["pares_planificados_principal"], f["pares_planificados_sensibilidad"],
                              f["pares_faltantes_sensibilidad"]), (esperado[0], esperado[1], "0"))
        # km8 solo gana a hgs en las 10 instancias excluidas: sin ellas quedan 6 empates.
        f = self.por[("sp-100", "km8-hgs", "hgs")]
        self.assertEqual((f["victorias_sensibilidad"], f["empates_sensibilidad"], f["derrotas_sensibilidad"]),
                         ("0", "6", "0"))
        self.assertEqual((float(f["hl_sensibilidad"]), float(f["ic_hl_lo_sensibilidad"]),
                          float(f["ic_hl_hi_sensibilidad"]), float(f["p_wilcoxon_sensibilidad"])), (0.0, 0.0, 0.0, 1.0))
        self.assertLess(float(f["hl_principal"]), -0.5)
        sens = {(f["estrato"], f["tratamiento"], f["control"]): f for f in self.res["sensibilidad"]}
        self.assertEqual(sens[("sp-100", "km8-hgs", "hgs")]["victorias"], 0)
        # db1 gana a acs en las 10 excluidas y pierde en las 6 que quedan.
        f = self.por[("sp-100", "db1-acs", "acs")]
        self.assertEqual((f["victorias_sensibilidad"], f["empates_sensibilidad"], f["derrotas_sensibilidad"]),
                         ("0", "0", "6"))
        self.assertAlmostEqual(float(f["hl_sensibilidad"]), 100 * (14 / 12 - 1), places=5)

    def test_el_principal_es_el_de_analizar_v3(self):
        with tempfile.TemporaryDirectory() as tmp:
            ref = av.analizar([self.raiz], None, Path(tmp) / "s", resolver=lambda n: self.instancias[n],
                              remuestreos=200, remuestreos_sens=50, con_figuras=False)
        esperados = [f for f in ref["contrastes"] if f["familia"] == "primaria" and f["variante"] == 0]
        self.assertEqual(len(esperados), 16)
        self.assertEqual(self.res["principal"], esperados)
        for f in esperados:
            fila = self.por[(f["estrato"], f["tratamiento"], f["control"])]
            self.assertEqual(fila["etiqueta_principal"], f["decision"])
            self.assertEqual((fila["p_wilcoxon_principal"], fila["p_holm_principal"], fila["p_tost_principal"]),
                             (repr(f["p_wilcoxon"]), repr(f["p_holm"]), repr(f["p_tost"])))
            self.assertEqual(float(fila["hl_principal"]), round(f["hl"], 6))

    def test_sin_excluidas_en_el_estrato_la_sensibilidad_repite_el_principal(self):
        for (estrato, _, _), f in self.por.items():
            if estrato != "sp-500":
                continue
            for campo in ("hl", "ic_hl_lo", "ic_hl_hi", "p_wilcoxon", "p_tost"):
                self.assertEqual(f[f"{campo}_sensibilidad"], f[f"{campo}_principal"], campo)
            self.assertEqual(f["etiqueta_sensibilidad"], f["etiqueta_todas_sin_holm"])
            self.assertEqual(f["etiqueta_cambia"], "False")

    def test_etiquetas_y_cambios(self):
        principal = {"km8-hgs": "mejora", "db8-hgs": "mejora", "km1-acs": "sin efecto práctico", "db1-acs": "inconcluso"}
        sensibilidad = {"km8-hgs": "sin efecto práctico", "db8-hgs": "mejora", "km1-acs": "sin efecto práctico",
                        "db1-acs": "empeora"}
        for (estrato, trat, ctrl), f in self.por.items():
            with self.subTest(estrato=estrato, tratamiento=trat, control=ctrl):
                if estrato == "sp-100":
                    esperado = (principal[trat], sensibilidad[trat], str(principal[trat] != sensibilidad[trat]))
                else:
                    etiqueta = "mejora" if trat == "db8-hgs" else "sin efecto práctico"
                    esperado = (etiqueta, etiqueta, "False")
                self.assertEqual((f["etiqueta_principal"], f["etiqueta_sensibilidad"], f["etiqueta_cambia"]), esperado)
        cambian = {k for k, f in self.por.items() if f["etiqueta_cambia"] == "True"}
        self.assertEqual(cambian, {("sp-100", t, c) for t, c in PARES if t in ("km8-hgs", "db1-acs")})

    def test_la_sensibilidad_no_usa_holm(self):
        # db8 gana a hgs en las 6 instancias que quedan: p = 2/64 sin ajustar, que con Holm no sería significativo.
        f = self.por[("sp-100", "db8-hgs", "hgs")]
        self.assertEqual(float(f["p_wilcoxon_sensibilidad"]), 2 / 64)
        self.assertEqual(f["etiqueta_sensibilidad"], "mejora")
        sens = {(x["estrato"], x["tratamiento"], x["control"]): x for x in self.res["sensibilidad"]}
        self.assertGreaterEqual(sens[("sp-100", "db8-hgs", "hgs")]["p_holm"], 0.05)
        for x in self.res["principal"]:
            fila = self.por[(x["estrato"], x["tratamiento"], x["control"])]
            self.assertEqual(fila["etiqueta_todas_sin_holm"],
                             av.decidir(x["p_wilcoxon"], (x["ic_hl_lo"], x["ic_hl_hi"]), x["delta"], x["p_tost"]))

    def test_los_estratos_secundarios_y_cvrplib_no_entran(self):
        self.assertEqual({f["estrato"] for f in self.filas}, {"sp-100", "sp-500"})
        self.assertFalse([n for n in self.res["ocupaciones"] if "rio" in n])
        self.assertFalse([n for n in self.res["excluidas"] if "rio" in n])
        self.assertNotIn("olist-rio-100", self.informe)
        self.assertFalse([n for n in self.pedidas if n.startswith("X-")])    # la campaña de CVRPLIB ni se lee
        self.assertEqual(self.res["ignoradas"], [self.cvrp])
        self.assertIn(str(self.cvrp), self.informe)

    def test_el_informe_dice_que_es_descriptivo(self):
        for texto in ("Es descriptivo: no cambia ninguna etiqueta ni confirma H1", "0,998", "14 de 16",
                      "sin Holm", "p de Wilcoxon sin ajustar", "c10.23", "flota de la sección 4.2",
                      "`contrastes_primarios_sin_ocupacion_alta.csv`", "`ocupacion_instancias.csv`"):
            self.assertIn(texto, self.informe)
        seccion = self.informe.split("## 4. Etiquetas que cambian", 1)[1].split("\n## ", 1)[0]
        self.assertIn("Cambia la etiqueta de 4 de 16 contrastes", seccion)
        self.assertIn("En 0 de esos 4 contrastes la etiqueta ya era distinta de la principal", seccion)
        self.assertNotIn("no se puede atribuir", seccion)
        self.assertIn("| sp-100 | km8-hgs | hgs | 16 | 6 | 0.000 | 0.000 | 0.000 | 1.0000 | 0.0156 | mejora | mejora | "
                      "sin efecto práctico | sí |", self.informe)
        self.assertIn("| mejora | mejora | mejora | no |", self.informe)
        self.assertIn('sp-100, km8-hgs frente a hgs: "mejora" en el análisis principal y "sin efecto práctico" sin',
                      seccion)
        self.assertIn('sp-100, db1-acs frente a rc1-acs: "inconcluso" en el análisis principal y "empeora" sin', seccion)
        self.assertNotIn("db8-hgs", seccion)
        self.assertNotIn("—", self.informe)
        self.assertNotIn("–", self.informe)

    def test_es_determinista(self):
        with tempfile.TemporaryDirectory() as tmp:
            so.sensibilidad_ocupacion([self.raiz, self.cvrp], Path(tmp) / "s", resolver=self.resolver, remuestreos=200,
                                      remuestreos_sens=50)
            for nombre in (so.CSV_CONTRASTES, so.CSV_OCUPACION):
                self.assertEqual((Path(tmp) / "s" / nombre).read_bytes(), (self.salida / nombre).read_bytes(), nombre)


class SinExcluidas(unittest.TestCase):
    """Diseño completo (presupuesto de 20 s y puntos [1, 6, 20]) sin ninguna instancia con ocupación de 0,998 o más."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        tmp = Path(cls.tmp.name)
        cls.instancias, _ = escribir_campana(tmp / "c", {"sp-100": [4] * N, "sp-500": [4] * N},
                                             puntos_control=(1, 6, 20), presupuesto=20)
        cls.res = so.sensibilidad_ocupacion([tmp / "c"], tmp / "s", resolver=lambda n: cls.instancias[n],
                                            remuestreos=200, remuestreos_sens=50)
        cls.filas = leer_csv(tmp / "s" / so.CSV_CONTRASTES)
        cls.informe = (tmp / "s" / so.MD_INFORME).read_text(encoding="utf-8")

    def test_el_resultado_coincide_con_el_primario(self):
        self.assertEqual(self.res["excluidas"], [])
        self.assertEqual(len(self.filas), 16)
        for f in self.filas:
            self.assertEqual((f["n_principal"], f["n_sensibilidad"], f["instancias_excluidas"]), ("16", "16", "0"))
            for campo in ("hl", "ic_hl_lo", "ic_hl_hi", "p_wilcoxon", "p_tost"):
                self.assertEqual(f[f"{campo}_sensibilidad"], f[f"{campo}_principal"], campo)
            self.assertEqual(f["etiqueta_sensibilidad"], f["etiqueta_todas_sin_holm"])
        campos = ("n", "hl", "ic_hl_lo", "ic_hl_hi", "dif_media", "p_wilcoxon", "p_tost_inf", "p_tost_sup", "p_tost",
                  "victorias", "empates", "derrotas")
        self.assertEqual([[f[c] for c in campos] for f in self.res["sensibilidad"]],
                         [[f[c] for c in campos] for f in self.res["principal"]])
        self.assertIn("Ninguna instancia de los estratos primarios llega al umbral", self.informe)


class PlanComoElDeLaEvaluacion(unittest.TestCase):
    """Forma del plan que prepara la evaluación (`orquestar_v3.config_eval_olist`): los 16 brazos del nivel calibrado,
    con el HGS-def del otro nivel como brazo de verificación, y la clave `familia_primaria` que deja G2. Las demás
    pruebas usan el nivel 20 y un plan sin esa clave."""

    PARES_CAL = [(t.replace("-hgs", "-hgs+cal"), "hgs+cal" if c == "hgs" else c.replace("-hgs", "-hgs+cal"))
                 for t, c in PARES]

    @classmethod
    def setUpClass(cls):
        import analizar_piloto_g2
        import orquestar_v3
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.dir = Path(cls.tmp.name)
        cls.brazos = orquestar_v3.brazos_olist("calibrada", con_verificacion=True)
        cls.familia, _ = analizar_piloto_g2.familia_primaria_sugerida({"brazo_elegido": "hgs+cal"},
                                                                      orquestar_v3.ITERACIONES_SUPUESTAS)
        cls.raiz = cls.dir / "c"
        cls.instancias, cls.plan = escribir_campana(cls.raiz, brazos=cls.brazos, familia=cls.familia)
        cls.res = so.sensibilidad_ocupacion([cls.raiz], cls.dir / "s", resolver=lambda n: cls.instancias[n],
                                            remuestreos=200, remuestreos_sens=50)
        cls.filas = leer_csv(cls.dir / "s" / so.CSV_CONTRASTES)
        cls.por = {(f["estrato"], f["tratamiento"], f["control"]): f for f in cls.filas}

    def test_el_plan_tiene_la_forma_del_de_la_evaluacion(self):
        self.assertEqual(len(self.brazos), 16)
        self.assertEqual((self.brazos[0], self.brazos[-1]), ("hgs+cal", "hgs"))    # el último es el de verificación
        self.assertIn("clarke-wright-dirigido", self.brazos)
        self.assertEqual(self.plan["familia_primaria"], self.familia)
        self.assertEqual(len(self.familia), 16)
        self.assertEqual((self.plan["presupuesto_s"], self.plan["puntos_control"]), (7, [1, 6]))

    def test_la_familia_es_la_declarada_con_los_brazos_del_nivel_calibrado(self):
        esperada = {(e, t, c) for e in ("sp-100", "sp-500") for t, c in self.PARES_CAL}
        self.assertEqual({(f["estrato"], f["tratamiento"], f["control"]) for f in self.familia}, esperada)
        self.assertEqual(set(self.por), esperada)
        self.assertEqual(len(self.filas), 16)
        self.assertEqual({(f["metrica"], f["t"], f["m_familia"]) for f in self.filas}, {("gap@6", "6.0", "16")})
        # El HGS-def del otro nivel es solo un brazo de verificación: no entra en ningún contraste.
        self.assertFalse([f for f in self.filas if "hgs" in (f["tratamiento"], f["control"])])

    def test_el_principal_es_el_de_analizar_v3(self):
        ref = av.analizar([self.raiz], None, self.dir / "a", resolver=lambda n: self.instancias[n], remuestreos=200,
                          remuestreos_sens=50, con_figuras=False)
        esperados = [f for f in ref["contrastes"] if f["familia"] == "primaria" and f["variante"] == 0]
        self.assertEqual(len(esperados), 16)
        self.assertEqual(self.res["principal"], esperados)

    def test_excluye_y_contrasta_como_con_el_nivel_20(self):
        self.assertEqual(self.res["excluidas"], [f"olist-sp-100-test-{i:03d}" for i in sorted(ALTAS)])
        for (estrato, _, _), f in self.por.items():
            esperado = ("16", "6", "10") if estrato == "sp-100" else ("16", "16", "0")
            self.assertEqual((f["n_principal"], f["n_sensibilidad"], f["instancias_excluidas"]), esperado)
        # km8 solo gana a hgs en las 10 instancias excluidas: sin ellas quedan 6 empates.
        f = self.por[("sp-100", "km8-hgs+cal", "hgs+cal")]
        self.assertEqual((f["victorias_sensibilidad"], f["empates_sensibilidad"], f["derrotas_sensibilidad"],
                          f["etiqueta_principal"], f["etiqueta_sensibilidad"], f["etiqueta_cambia"]),
                         ("0", "6", "0", "mejora", "sin efecto práctico", "True"))

    def test_una_familia_de_12_contrastes(self):
        # G2 puede sacar de la familia los 4 contrastes de ACS de un estrato (m = 12): pasan a secundarios y aquí no
        # salen.
        familia = [f for f in self.familia if not (f["estrato"] == "sp-500" and "acs" in f["tratamiento"])]
        self.assertEqual(len(familia), 12)
        instancias, _ = escribir_campana(self.dir / "c12", brazos=self.brazos, familia=familia)
        so.sensibilidad_ocupacion([self.dir / "c12"], self.dir / "s12", resolver=lambda n: instancias[n],
                                  remuestreos=200, remuestreos_sens=50)
        filas = leer_csv(self.dir / "s12" / so.CSV_CONTRASTES)
        self.assertEqual({(f["estrato"], f["tratamiento"], f["control"]) for f in filas},
                         {(f["estrato"], f["tratamiento"], f["control"]) for f in familia})
        self.assertEqual({f["m_familia"] for f in filas}, {"12"})


class ConEventosDe32Bits(unittest.TestCase):
    """Los pares con lecturas afectadas (11.2.9) quedan fuera en el principal y en la sensibilidad, y se cuentan."""

    def test_pares_afectados_y_principal_sin_decision(self):
        def mutar(f, est, i, brazo):
            # HGS-def tiene un evento con t_cert = 3 s en una instancia que se excluye (sp-100, 0) y en una que no
            # (sp-500, 3): su lectura a 6 s está afectada.
            if brazo == "hgs" and (est, i) in (("sp-100", 0), ("sp-500", 3)):
                tav.con_evento_srex(f, 3.0)

        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            instancias, _ = escribir_campana(tmp / "c", mutar=mutar)
            res = so.sensibilidad_ocupacion([tmp / "c"], tmp / "s", resolver=lambda n: instancias[n], remuestreos=200,
                                            remuestreos_sens=50)
            ref = av.analizar([tmp / "c"], None, tmp / "a", resolver=lambda n: instancias[n], remuestreos=200,
                              remuestreos_sens=50, con_figuras=False)
            por = {(f["estrato"], f["tratamiento"], f["control"]): f for f in leer_csv(tmp / "s" / so.CSV_CONTRASTES)}
        esperados = [f for f in ref["contrastes"] if f["familia"] == "primaria" and f["variante"] == 0]
        self.assertEqual(res["principal"], esperados)                        # también con eventos de 32 bits
        f = por[("sp-500", "db8-hgs", "hgs")]
        self.assertEqual((f["n_principal"], f["n_sensibilidad"], f["pares_afectados_32b_principal"],
                          f["pares_afectados_32b_sensibilidad"]), ("15", "15", "1", "1"))
        f = por[("sp-100", "db8-hgs", "hgs")]
        self.assertEqual((f["n_principal"], f["n_sensibilidad"], f["pares_afectados_32b_principal"],
                          f["pares_afectados_32b_sensibilidad"]), ("15", "6", "1", "0"))
        # Un principal "sin decisión (desborde)" no tiene etiqueta de las cuatro: la sensibilidad sí la da, y el cambio
        # queda marcado junto con la etiqueta sin Holm de todas las instancias. Aquí es km8 frente a hgs en sp-100: con
        # 1 de 16 pares afectado (más del 5 %), la cota S2 deja de dar "mejora".
        retenidos = {k: f for k, f in por.items() if f["etiqueta_principal"] == av.SIN_DECISION_32B}
        self.assertEqual(set(retenidos), {("sp-100", "km8-hgs", "hgs")})
        f = retenidos[("sp-100", "km8-hgs", "hgs")]
        self.assertEqual((f["p_holm_principal"], f["etiqueta_todas_sin_holm"], f["etiqueta_sensibilidad"],
                          f["etiqueta_cambia"]), ("", "mejora", "sin efecto práctico", "True"))


class Fallos(unittest.TestCase):
    def test_falta_el_dato_de_una_instancia(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            instancias, _ = escribir_campana(tmp / "c")

            def resolver(nombre):
                if nombre == "olist-sp-500-test-003":
                    raise KeyError(nombre)
                return instancias[nombre]

            with self.assertRaises(so.OcupacionNoDisponible) as error:
                so.sensibilidad_ocupacion([tmp / "c"], tmp / "s", resolver=resolver, remuestreos=50, remuestreos_sens=20)
            self.assertIn("olist-sp-500-test-003", str(error.exception))
            self.assertIn("ocupación", str(error.exception))
            self.assertFalse((tmp / "s").exists())                           # no se escribe nada

    def test_un_estrato_sin_instancias_restantes_queda_sin_datos(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            instancias, _ = escribir_campana(tmp / "c", {"sp-100": [2] * N, "sp-500": [4] * N})
            so.sensibilidad_ocupacion([tmp / "c"], tmp / "s", resolver=lambda n: instancias[n], remuestreos=50,
                                      remuestreos_sens=20)
            filas = [f for f in leer_csv(tmp / "s" / so.CSV_CONTRASTES) if f["estrato"] == "sp-100"]
        self.assertEqual(len(filas), 8)
        for f in filas:
            self.assertEqual((f["n_principal"], f["n_sensibilidad"], f["instancias_excluidas"], f["hl_sensibilidad"],
                              f["p_wilcoxon_sensibilidad"], f["etiqueta_sensibilidad"], f["etiqueta_cambia"]),
                             ("16", "0", "16", "", "", "sin datos", "True"))

    def test_no_escribe_dentro_de_una_campana(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            instancias, _ = escribir_campana(tmp / "c")
            antes = archivos_de(tmp / "c")
            for salida in (tmp / "c", tmp / "c" / "analisis" / "sensibilidad"):
                with self.assertRaises(ValueError) as error:
                    so.sensibilidad_ocupacion([tmp / "c"], salida, resolver=lambda n: instancias[n], remuestreos=50,
                                              remuestreos_sens=20)
                self.assertIn("campaña", str(error.exception))
            self.assertEqual(archivos_de(tmp / "c"), antes)

    def test_no_escribe_en_la_carpeta_de_analizar_v3(self):
        # orquestar_v3 vacía, copia y resume con SHA-256 la carpeta del análisis: esta sensibilidad va en otra.
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            instancias, _ = escribir_campana(tmp / "c")
            for nombre in ("INFORME_V3.md", "procedencia_analisis.json"):
                salida = tmp / nombre.split(".")[0]
                salida.mkdir()
                (salida / nombre).write_text("x", encoding="utf-8")
                with self.assertRaises(ValueError) as error:
                    so.sensibilidad_ocupacion([tmp / "c"], salida, resolver=lambda n: instancias[n], remuestreos=50,
                                              remuestreos_sens=20)
                self.assertIn("analizar_v3", str(error.exception))
                self.assertEqual({p.name for p in salida.iterdir()}, {nombre})

    def test_sin_campana_de_olist_falla(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            tav.escribir_campana(tmp / "cvrp", "cvrplib", [tav.instancia("X-n5-k2")], ["hgs", "acs"], [201], [2, 8],
                                 lambda inst, brazo, r, k: tav.fila(inst, brazo, r, [(0.5, tav.BUENAS)]))
            with self.assertRaises(ValueError) as error:
                so.sensibilidad_ocupacion([tmp / "cvrp"], tmp / "s", resolver=lambda n: None)
            self.assertIn("Olist", str(error.exception))

    def test_sin_el_punto_de_6_s_falla(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            instancias, _ = escribir_campana(tmp / "c", puntos_control=(1, 5))
            with self.assertRaises(ValueError) as error:
                so.sensibilidad_ocupacion([tmp / "c"], tmp / "s", resolver=lambda n: instancias[n], remuestreos=50,
                                          remuestreos_sens=20)
            self.assertIn("6", str(error.exception))


# ---------------------------------------------------------------------------
# Con un .npz como los de la evaluación, leído por olist_datos (la flota de la sección 4.2)
# ---------------------------------------------------------------------------

TOTALES = [9979, 9980, 10000, 9980, 9900, 9950]       # suma de demandas de cada instancia; capacidad 5000
VEHICULOS_BK = [2, 2, 2, 3, 2, 2]                     # la mejor conocida de la instancia 3 usa un vehículo más que k_min


def rutas_bk(k):
    cortes = [1, 51, 100] if VEHICULOS_BK[k] == 2 else [1, 34, 67, 100]
    return [list(range(a, b)) for a, b in zip(cortes, cortes[1:])]


def crear_npz_sp100(carpeta):
    """olist-sp-100-test.npz sintético: 98 clientes con demanda 100 y el último con lo que falta para TOTALES[k].
    Ocupaciones: 0,9979; 0,998; 1,0; 9980 / 15000 (flota 3); 0,99 y 0,995."""
    rng = np.random.default_rng(7)
    n, nodos = len(TOTALES), 100
    matrices = rng.integers(50, 500, (n, nodos, nodos)).astype(np.float32)
    for m in matrices:
        np.fill_diagonal(m, 0)
    demandas = np.zeros((n, nodos), dtype=np.int64)
    demandas[:, 1:99] = 100
    demandas[:, 99] = np.asarray(TOTALES) - 9800
    planos, desplazamientos, costos = [], [0], []
    for k in range(n):
        d = matrices[k].astype(np.float64)
        costos.append(sum(d[a, b] for r in rutas_bk(k) for a, b in zip([0, *r], [*r, 0])))
        planos += [0] + [x for r in rutas_bk(k) for x in [*r, 0]]
        desplazamientos.append(len(planos))
    ruta = Path(carpeta) / "olist-sp-100-test.npz"
    np.savez(ruta, ids=np.arange(n, dtype=np.int64), positions=rng.uniform(0, 100, (n, nodos, 2)),
             distance_matrix=matrices, demands=demandas, capacities=np.full(n, 5000, dtype=np.int64),
             bk_costs=np.asarray(costos), bk_vehicles=np.asarray(VEHICULOS_BK, dtype=np.int64),
             bk_tours_flat=np.asarray(planos, dtype=np.int64),
             bk_tours_offsets=np.asarray(desplazamientos, dtype=np.int64))
    return ruta


def campana_con_npz(tmp):
    """Campaña de sp-100 con el plan como lo escribe campana_v3 (npz, problem_id y SHA-256 de los datos)."""
    import olist_datos
    tmp = Path(tmp)
    (tmp / "datos").mkdir(parents=True)
    npz = crear_npz_sp100(tmp / "datos")
    raiz = tmp / "camp"
    instancias = [olist_datos.cargar_instancia_olist(npz, k) for k in range(len(TOTALES))]
    bloques = [{"id": f"{inst.name}__s{100000 + k}", "instancia": inst.name, "semilla": 100000 + k, "brazos": BRAZOS}
               for k, inst in enumerate(instancias)]
    plan = {"banco": "olist", "brazos": BRAZOS, "puntos_control": [1, 6], "presupuesto_s": 7, "iteraciones": None,
            "instancias": [{"nombre": inst.name, "npz": npz.as_posix(), "problem_id": k, "estrato": "sp-100-test"}
                           for k, inst in enumerate(instancias)],
            "bloques": bloques, "hashes": {"datos": {npz.as_posix(): hashlib.sha256(npz.read_bytes()).hexdigest()}}}
    raiz.mkdir()
    (raiz / "PLAN_V3.json").write_text(json.dumps(plan), encoding="utf-8")
    for k, (b, inst) in enumerate(zip(bloques, instancias)):
        filas = []
        for brazo in BRAZOS:
            f = tav.fila(inst, brazo, b["semilla"], [(1.0, rutas_bk(k))], segundos=7.0)
            f["semilla_replica"], f["bloque"] = b["semilla"], b["id"]
            filas.append(f)
        carpeta = raiz / "bloques" / b["id"] / "final"
        carpeta.mkdir(parents=True)
        (carpeta / "soluciones.jsonl").write_text("\n".join(json.dumps(x) for x in filas) + "\n", encoding="utf-8")
    return raiz, npz


class ConDatosDeOlist(unittest.TestCase):
    def test_linea_de_comandos_con_la_flota_de_olist_datos(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            raiz, npz = campana_con_npz(tmp)
            so.main(["--campanas", str(raiz), "--salida", str(tmp / "s"), "--remuestreos", "100",
                     "--remuestreos-sensibilidad", "20"])
            self.assertEqual({p.name for p in (tmp / "s").iterdir()}, ARCHIVOS)
            ocupacion = {f["instancia"][-3:]: f for f in leer_csv(tmp / "s" / so.CSV_OCUPACION)}
            contrastes = leer_csv(tmp / "s" / so.CSV_CONTRASTES)
            informe = (tmp / "s" / so.MD_INFORME).read_text(encoding="utf-8")
            suma = hashlib.sha256(npz.read_bytes()).hexdigest()
            # Con --datos-olist el .npz se busca por nombre en otra carpeta (R6), como en analizar_v3.
            otra = tmp / "otra"
            otra.mkdir()
            npz.rename(otra / npz.name)
            so.main(["--campanas", str(raiz), "--salida", str(tmp / "s2"), "--remuestreos", "100",
                     "--remuestreos-sensibilidad", "20", "--datos-olist", str(otra)])
            self.assertEqual((tmp / "s2" / so.CSV_CONTRASTES).read_bytes(), (tmp / "s" / so.CSV_CONTRASTES).read_bytes())
            # Sin el .npz no hay ocupación: el programa se detiene.
            with self.assertRaises(so.OcupacionNoDisponible) as error:
                so.main(["--campanas", str(raiz), "--salida", str(tmp / "s3")])
            self.assertIn("olist-sp-100-test-000", str(error.exception))
            self.assertFalse((tmp / "s3").exists())
        self.assertEqual({k: (f["ocupacion"], f["k_min"], f["flota"], f["excluida"]) for k, f in ocupacion.items()},
                         {"000": ("0.9979", "2", "2", "False"), "001": ("0.998", "2", "2", "True"),
                          "002": ("1.0", "2", "2", "True"), "003": (repr(9980 / 15000), "2", "3", "False"),
                          "004": ("0.99", "2", "2", "False"), "005": ("0.995", "2", "2", "False")})
        self.assertEqual(len(contrastes), 8)
        for f in contrastes:
            # Todos los brazos empatan: con 6 instancias la TOST rechaza (p = 1/64) y con 4 ya no puede (p = 1/16).
            self.assertEqual((f["n_principal"], f["n_sensibilidad"], f["instancias_excluidas"], f["m_familia"]),
                             ("6", "4", "2", "8"))
            self.assertEqual((f["etiqueta_principal"], f["etiqueta_sensibilidad"], f["etiqueta_cambia"]),
                             ("sin efecto práctico", "inconcluso", "True"))
            self.assertEqual((float(f["p_tost_principal"]), float(f["p_tost_sensibilidad"])), (1 / 64, 1 / 16))
        self.assertIn("| sp-100 | olist-sp-100-test-001 | 9980 | 2 | 5000 | 0.998000 |", informe)
        self.assertIn("| sp-100 | olist-sp-100-test-002 | 10000 | 2 | 5000 | 1.000000 |", informe)
        self.assertNotIn("olist-sp-100-test-003 |", informe)
        self.assertIn(suma, informe)                                         # SHA-256 del .npz leído


if __name__ == "__main__":
    unittest.main()

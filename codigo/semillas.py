"""Constructores de semillas espaciales y constructivas para CVRP (v3).

Módulo puro: todas las funciones son deterministas dados sus argumentos y no
dependen del presupuesto de tiempo (protocolo 3.1: sin HiGHS). Solo usan de la
instancia los atributos ``coords``, ``amounts``, ``capacity``, ``fleet``,
``distances`` y los métodos ``check`` y ``eval_cost``.

Derivación de los flujos aleatorios (B1): la semilla ``j`` de la réplica ``s`` usa
``ss = SeedSequence([s, j])`` (con ``j = 0`` en dosis 1). K-Means recibe
``random_state = ss.generate_state(1, uint32)[0]`` y los centros aleatorios
``default_rng(ss)``. Réplicas distintas o índices distintos no comparten flujo.

Control RS8 (revisión 3.4): el método ``soluciones_aleatorias`` no construye ni
sortea nada. Recibe como datos (``rutas_base``) las 8 últimas soluciones
aleatorias que PyVRP generó en la misma corrida, que hacen de salida del
constructor y siguen el mismo flujo de mejora, reparación y registro que los
demás métodos de dosis 8. No usa ``semilla`` ni ``eps_factor``.
"""

from time import perf_counter

import numpy as np
from scipy.spatial.distance import cdist
from sklearn.cluster import DBSCAN, KMeans
from sklearn.neighbors import NearestNeighbors

METODOS_CENTROS = ("kmeans", "dbscan", "aleatorios")
METODOS_SEMILLA = (*METODOS_CENTROS, "vecino", "ahorros")
# Control RS8 (revisión 3.4): solo dosis 8 y con las rutas recibidas en `rutas_base`. No entra en METODOS_SEMILLA,
# que recorren las pruebas de dosis 1.
METODO_ALEATORIAS = "soluciones_aleatorias"
CAMINO_ALEATORIA = "aleatoria_pyvrp"
METODOS_ADMITIDOS = (*METODOS_SEMILLA, METODO_ALEATORIAS)
MIN_SAMPLES = 4
RONDAS_REPARACION = 3  # protocolo 3.3: reparación escalonada


def _k(instance):
    return min(int(instance.fleet), len(instance.coords) - 1)


def flujo(semilla, j=None):
    """SeedSequence([semilla, j]) de la semilla ``j`` de la réplica ``semilla`` (j=None cuenta como 0)."""
    return np.random.SeedSequence([int(semilla), int(j or 0)])


def centros_detalle(instance, metodo, semilla, j=None, eps_factor=1.0):
    """Devuelve ``(centros (k, 2), diagnosticos)``; los de DBSCAN son eps, n_grupos y n_ruido."""
    personas = instance.coords[1:]
    k = _k(instance)
    ss = flujo(semilla, j)
    if metodo == "kmeans":
        estado = int(ss.generate_state(1, dtype=np.uint32)[0])
        modelo = KMeans(n_clusters=k, n_init=10 if j is None else 1, random_state=estado)
        return modelo.fit(personas).cluster_centers_, {}
    if metodo == "aleatorios":
        indices = np.random.default_rng(ss).choice(len(personas), size=k, replace=False)
        return personas[indices].astype(float), {}
    if metodo != "dbscan":
        raise ValueError(f"Método de centros no admitido: {metodo}")
    vecinos = NearestNeighbors(n_neighbors=min(MIN_SAMPLES, len(personas))).fit(personas)
    distancias = vecinos.kneighbors(personas, return_distance=True)[0]
    multiplicador = 1.0 if j is None else 0.7 + 0.1 * j
    eps = max(float(np.median(distancias[:, -1])) * eps_factor * multiplicador, 1e-9)
    etiquetas = DBSCAN(eps=eps, min_samples=MIN_SAMPLES).fit_predict(personas)
    grupos = [personas[etiquetas == e] for e in np.unique(etiquetas) if e >= 0]
    grupos.sort(key=len, reverse=True)
    elegidos = [grupo.mean(axis=0) for grupo in grupos[:k]]
    libres = np.ones(len(personas), dtype=bool)
    while len(elegidos) < k:
        anclas = np.asarray(elegidos or [instance.coords[0]], dtype=float)
        distancia = cdist(personas, anclas).min(axis=1)
        distancia[~libres] = -1
        indice = int(distancia.argmax())
        elegidos.append(personas[indice])
        libres[indice] = False
    diagnosticos = {"eps": eps, "n_grupos": len(grupos), "n_ruido": int(np.count_nonzero(etiquetas < 0))}
    return np.asarray(elegidos, dtype=float), diagnosticos


def centros(instance, metodo, semilla, j=None, eps_factor=1.0):
    """Devuelve un arreglo (k, 2) con los centros del método indicado."""
    return centros_detalle(instance, metodo, semilla, j, eps_factor)[0]


def _cargas(demandas, asignacion, k):
    return np.bincount(asignacion, weights=demandas, minlength=k)


def asignar(instance, centros_):
    """Asigna clientes a centros con capacidad. Devuelve (asignacion, detalle).

    Cascada determinista e independiente del presupuesto: cercano, arrepentimiento
    de orden 2 y desborde (el exceso va al grupo menos cargado).
    """
    costos = cdist(instance.coords[1:], np.asarray(centros_, dtype=float))
    n, k = costos.shape
    demandas = np.asarray(instance.amounts[1:], dtype=np.int64)
    capacidad = int(instance.capacity)
    detalle = {"camino": None, "exceso_carga": 0}

    asignacion = costos.argmin(axis=1)
    if np.all(_cargas(demandas, asignacion, k) <= capacidad):
        detalle["camino"] = "cercano"
        return asignacion, detalle

    # Voraz por arrepentimiento de orden 2.
    ordenados = np.sort(costos, axis=1)
    arrepentimiento = (ordenados[:, 1] - ordenados[:, 0]) if k > 1 else np.zeros(n)
    orden = np.argsort(-arrepentimiento, kind="stable")
    restante = np.full(k, capacidad, dtype=np.int64)
    asignacion = np.full(n, -1, dtype=np.int64)
    pendientes = []
    for cliente in orden:
        for centro in np.argsort(costos[cliente], kind="stable"):
            if demandas[cliente] <= restante[centro]:
                asignacion[cliente] = centro
                restante[centro] -= demandas[cliente]
                break
        else:
            pendientes.append(cliente)
    if not pendientes:
        detalle["camino"] = "arrepentimiento"
        return asignacion, detalle

    carga = capacidad - restante
    for cliente in pendientes:
        centro = int(carga.argmin())
        asignacion[cliente] = centro
        carga[centro] += demandas[cliente]
    detalle["camino"] = "desborde"
    detalle["exceso_carga"] = int(np.maximum(carga - capacidad, 0).sum())
    return asignacion, detalle


def secuenciar(instance, asignacion):
    """Vecino más cercano dirigido desde el depósito dentro de cada grupo."""
    asignacion = np.asarray(asignacion)
    rutas = []
    for grupo in range(int(asignacion.max()) + 1 if len(asignacion) else 0):
        pendientes = (np.flatnonzero(asignacion == grupo) + 1).tolist()
        if not pendientes:
            continue
        ruta, ultimo = [], 0
        while pendientes:
            ultimo = min(pendientes, key=lambda c: instance.distances[ultimo, c])
            ruta.append(int(ultimo))
            pendientes.remove(ultimo)
        rutas.append(ruta)
    return rutas


def semilla_vecino(instance):
    """Llena rutas por vecino más cercano dirigido; el resto va a las menos cargadas."""
    k = _k(instance)
    capacidad = int(instance.capacity)
    d = instance.distances
    montos = instance.amounts
    sin_visitar = list(range(1, len(instance.coords)))
    rutas, cargas = [], []
    while sin_visitar and len(rutas) < k:
        ruta, carga, ultimo = [], 0, 0
        while True:
            caben = [c for c in sin_visitar if carga + int(montos[c]) <= capacidad]
            if not caben:
                if ruta:
                    break
                caben = sin_visitar  # cliente que no cabe solo: se fuerza
            elegido = min(caben, key=lambda c: d[ultimo, c])
            ruta.append(int(elegido))
            sin_visitar.remove(elegido)
            carga += int(montos[elegido])
            ultimo = elegido
            if not sin_visitar:
                break
        rutas.append(ruta)
        cargas.append(carga)
    for cliente in sorted(sin_visitar, key=lambda c: (-int(montos[c]), c)):
        i = int(np.argmin(cargas))
        rutas[i].append(int(cliente))
        cargas[i] += int(montos[cliente])
    return rutas


def _fusionar_flota(instance, lista, d, montos):
    """Fusiona las dos rutas de menor carga hasta quedar k (exceso permitido)."""
    k = _k(instance)
    while len(lista) > k:
        carga = [sum(montos[c] for c in ruta) for ruta in lista]
        a, b = sorted(range(len(lista)), key=lambda r: (carga[r], r))[:2]
        ra, rb = lista[a], lista[b]

        def junta(x, y):
            return d[x[-1], y[0]] - d[x[-1], 0] - d[0, y[0]]
        fusion = ra + rb if junta(ra, rb) <= junta(rb, ra) else rb + ra
        lista = [r for idx, r in enumerate(lista) if idx not in (a, b)] + [fusion]
    return lista


def semilla_ahorros(instance, ajustar_flota=True):
    """Ahorros paralelos (protocolo 3.1, M4).

    Con matriz entera simétrica es el Clarke-Wright clásico: fusiona extremos de
    rutas en cualquier orientación (invertir una ruta no cuesta). Con matriz
    asimétrica es dirigido: solo une la cola de una ruta con la cabeza de otra,
    sin invertir. Si ``ajustar_flota`` y quedan más de k rutas, fusiona las de
    menor carga hasta k.
    """
    n = len(instance.coords)
    capacidad = int(instance.capacity)
    d = np.asarray(instance.distances, dtype=np.int64)
    simetrica = bool(np.array_equal(d, d.T))
    montos = [int(a) for a in instance.amounts]
    ahorro = d[1:, 0][:, None] + d[0, 1:][None, :] - d[1:, 1:]
    indice_i, indice_j = np.nonzero(ahorro > 0)
    mascara = (indice_i < indice_j) if simetrica else (indice_i != indice_j)
    indice_i, indice_j = indice_i[mascara], indice_j[mascara]
    valores = ahorro[indice_i, indice_j]
    orden = np.lexsort((indice_j, indice_i, -valores))
    rutas = {c: [c] for c in range(1, n)}
    ruta_de = {c: c for c in range(1, n)}
    cargas = {c: montos[c] for c in range(1, n)}
    for pos in orden:
        i, j = int(indice_i[pos]) + 1, int(indice_j[pos]) + 1
        a, b = ruta_de[i], ruta_de[j]
        if a == b or cargas[a] + cargas[b] > capacidad:
            continue
        ra, rb = rutas[a], rutas[b]
        if simetrica:
            if i not in (ra[0], ra[-1]) or j not in (rb[0], rb[-1]):
                continue
            if ra[-1] != i:
                ra = ra[::-1]
            if rb[0] != j:
                rb = rb[::-1]
        elif ra[-1] != i or rb[0] != j:
            continue
        for c in rutas[b]:
            ruta_de[c] = a
        rutas[a] = ra + rb
        cargas[a] += cargas[b]
        del rutas[b], cargas[b]
    lista = [rutas[r] for r in sorted(rutas, key=lambda r: rutas[r][0])]
    if ajustar_flota:
        lista = _fusionar_flota(instance, lista, d, montos)
    return [[int(c) for c in ruta] for ruta in lista]


def _exceso(instance, rutas):
    return int(sum(max(0, sum(int(instance.amounts[c]) for c in r) - int(instance.capacity))
                   for r in rutas))


def _limpiar(rutas):
    return [[int(c) for c in r] for r in rutas]


def _estado(instance, rutas):
    """(costo_int, factible, exceso_carga) con la matriz entera de la instancia."""
    costo_int, _, errores = instance.check(rutas)
    return costo_int, not errores, _exceso(instance, rutas)


def _registro(instance, metodo, j, rutas, camino, segundos, mejorada, costo_pre, extra, previo=None):
    if sorted(c for r in rutas for c in r) != list(range(1, len(instance.coords))):
        raise ValueError(f"{instance.name}: la semilla {metodo} no cubre exactamente a los clientes")
    if not all(rutas) or len(rutas) > instance.fleet:
        raise ValueError(f"{instance.name}: la semilla {metodo} usa rutas vacías o más de la flota")
    costo_int, factible, exceso = _estado(instance, rutas)
    registro = {
        "metodo": metodo, "j": j, "rutas": rutas, "camino": camino,
        "costo_int": costo_int, "costo_eval": float(instance.eval_cost(rutas)),
        "factible": factible, "exceso_carga": exceso,
        "segundos": segundos, "mejorada": mejorada,
        "costo_pre_mejora": costo_int if costo_pre is None else costo_pre,
        "reparada": False, "factible_antes_reparacion": factible,
        "rondas_reparacion": 0, "exceso_carga_por_ronda": [],
        "exceso_carga_antes": exceso, "exceso_carga_despues": exceso,
    }
    if extra:
        registro.update(extra)
    if previo:
        registro.update(previo)
    return registro


def construir_semillas(instance, metodo, semilla, dosis, eps_factor=1.0, mejorar=None, reparar=None,
                       rutas_base=None):
    """Construye ``dosis`` semillas del método indicado (dosis 1 u 8).

    ``mejorar(rutas)`` (solo dosis 8) aplica la búsqueda local con el evaluador
    normal. ``reparar(rutas, ronda)`` hace una ronda de reparación (ronda = 1, 2
    o 3, protocolo 3.3) y se repite mientras la semilla siga infactible, hasta
    ``RONDAS_REPARACION``. ``rondas_reparacion`` y ``exceso_carga_por_ronda``
    registran las rondas usadas y el exceso tras cada una. ``costo_pre_mejora`` es el costo del constructor,
    antes de mejorar o reparar; ``factible_antes_reparacion`` y
    ``exceso_carga_antes`` describen el estado justo antes de reparar.

    ``rutas_base`` (solo con ``METODO_ALEATORIAS``, que exige dosis 8): las 8
    soluciones (listas de rutas) que hacen de salida del constructor, en ese
    orden; la semilla ``j`` es una copia entera de ``rutas_base[j]``, que no se
    modifica. ``semilla`` y ``eps_factor`` no se usan con ese método.
    """
    if metodo not in METODOS_ADMITIDOS:
        raise ValueError(f"Método de semilla no admitido: {metodo}")
    if dosis not in (1, 8):
        raise ValueError("dosis debe ser 1 u 8")
    if metodo in ("vecino", "ahorros") and dosis != 1:
        raise ValueError(f"{metodo} solo admite dosis 1")
    if metodo == METODO_ALEATORIAS:
        if dosis != 8:
            raise ValueError(f"{METODO_ALEATORIAS} solo admite dosis 8")
        if rutas_base is None or len(rutas_base) != 8:
            raise ValueError(f"{METODO_ALEATORIAS} exige rutas_base con 8 soluciones")
    elif rutas_base is not None:
        raise ValueError(f"rutas_base solo vale con {METODO_ALEATORIAS}")
    indices = [None] if dosis == 1 else list(range(8))
    semillas = []
    for j in indices:
        inicio = perf_counter()
        extra = {}
        if metodo == "vecino":
            rutas, camino = semilla_vecino(instance), "vecino"
        elif metodo == "ahorros":
            rutas, camino = semilla_ahorros(instance), "ahorros"
        elif metodo == METODO_ALEATORIAS:
            rutas, camino = _limpiar(rutas_base[j]), CAMINO_ALEATORIA
        else:
            cs, extra = centros_detalle(instance, metodo, semilla, j, eps_factor)
            asignacion, detalle = asignar(instance, cs)
            rutas, camino = secuenciar(instance, asignacion), detalle["camino"]
            extra = {**extra, "exceso_carga_asignacion": int(detalle["exceso_carga"])}
        costo_construccion, factible0, exceso0 = _estado(instance, rutas)
        mejorada = False
        if mejorar is not None:
            rutas = _limpiar(mejorar(rutas))
            mejorada = True
        _, factible_antes, exceso_antes = _estado(instance, rutas)
        factible_actual, rondas, excesos = factible_antes, 0, []
        while reparar is not None and not factible_actual and rondas < RONDAS_REPARACION:
            rondas += 1
            rutas = _limpiar(reparar(rutas, rondas))
            _, factible_actual, exceso_ronda = _estado(instance, rutas)
            excesos.append(exceso_ronda)
        registro = _registro(instance, metodo, j, rutas, camino, perf_counter() - inicio, mejorada,
                             costo_construccion, extra)
        registro.update(
            reparada=rondas > 0, rondas_reparacion=rondas, exceso_carga_por_ronda=excesos,
            factible_antes_reparacion=factible_antes, exceso_carga_antes=exceso_antes,
            exceso_carga_despues=registro["exceso_carga"], factible_construccion=factible0,
            exceso_carga_construccion=exceso0,
        )
        semillas.append(registro)
    return semillas

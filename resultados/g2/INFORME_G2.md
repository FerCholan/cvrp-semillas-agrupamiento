# Informe G2: decisiones de los pilotos de validación

Generado por `analizar_piloto_g2.py` solo con datos de validación: las reglas son las del protocolo v3.5.

## 1. Nivel de penalización de Olist

- Estrato de decisión: sp-500 (validación), 16 instancias con ambos niveles y lecturas de 6 s certificadas (16 con ambos niveles).
- Factibilidad a 6 s: nivel 20 = 0.875; calibrado = 0.875 (diferencia 0.0 puntos).
- Nota (I10): con 16 instancias, una instancia vale 6.25 puntos, así que la tolerancia de 5 puntos equivale al empate exacto (la misma cantidad de instancias factibles a 6 s con los dos niveles).
- Regla de 6 s: costo_medio_a_20s_en_subconjunto_comun (elige `hgs+cal`).
- Costo medio a 20 s en el subconjunto común factible y certificado (14 instancias): nivel 20 = 338753.508; calibrado = 338373.150.
- Factibilidad a 20 s con la regla del aborto `hgs_def_infactible_a_20s` (falla cerrada: una corrida cuenta como factible solo con una solución de la traza a más tardar en min(20 s, t_cert)): nivel 20 = 0.875 (14 de 16); calibrado = 0.875 (14 de 16). Mínimo: 0.90.
- Regla de 20 s (I10): si el nivel elegido a 6 s queda bajo el mínimo y el otro no, gana el otro; si ninguno llega, es `hgs_def_infactible_a_20s`: un aborto hasta la enmienda c10.23, que lo pasa a advertencia.
- **Ninguno de los dos niveles llega al mínimo a 20 s** (`hgs_def_infactible_a_20s`): desde la enmienda c10.23 es una advertencia y sigue el nivel de la regla de 6 s.
- Regla aplicada: costo_medio_a_20s_en_subconjunto_comun.
- **Nivel elegido: calibrada** (brazo de HGS-def: `hgs+cal`).

### 1.1 Factibilidad a 1, 6 y 20 s por nivel y estrato

tasa: con lecturas certificadas (una lectura posterior a t_cert no entra y se cuenta en n_afectadas_32b). tasa_falla_cerrada: con la regla del aborto, sobre todas las corridas; la de SP-500 a 20 s es la del cambio de nivel del paso 2 y la del aborto del paso 6.

| estrato | nivel | brazo | t | n_corridas | n | factibles | tasa | n_afectadas_32b | factibles_falla_cerrada | tasa_falla_cerrada |
|---|---|---|---|---|---|---|---|---|---|---|
| sp-100 | 20 | hgs | 1 | 16 | 16 | 16 | 1.000 | 0 | 16 | 1.000 |
| sp-100 | 20 | hgs | 6 | 16 | 16 | 16 | 1.000 | 0 | 16 | 1.000 |
| sp-100 | 20 | hgs | 20 | 16 | 16 | 16 | 1.000 | 0 | 16 | 1.000 |
| sp-100 | calibrada | hgs+cal | 1 | 16 | 16 | 16 | 1.000 | 0 | 16 | 1.000 |
| sp-100 | calibrada | hgs+cal | 6 | 16 | 16 | 16 | 1.000 | 0 | 16 | 1.000 |
| sp-100 | calibrada | hgs+cal | 20 | 16 | 16 | 16 | 1.000 | 0 | 16 | 1.000 |
| sp-500 | 20 | hgs | 1 | 16 | 16 | 12 | 0.750 | 0 | 12 | 0.750 |
| sp-500 | 20 | hgs | 6 | 16 | 16 | 14 | 0.875 | 0 | 14 | 0.875 |
| sp-500 | 20 | hgs | 20 | 16 | 16 | 14 | 0.875 | 0 | 14 | 0.875 |
| sp-500 | calibrada | hgs+cal | 1 | 16 | 16 | 12 | 0.750 | 0 | 12 | 0.750 |
| sp-500 | calibrada | hgs+cal | 6 | 16 | 16 | 14 | 0.875 | 0 | 14 | 0.875 |
| sp-500 | calibrada | hgs+cal | 20 | 16 | 16 | 14 | 0.875 | 0 | 14 | 0.875 |

### 1.2 Corridas del piloto de penalización

Primera solución factible de cada corrida. cerca_del_limite: a menos de 1 s de los 6 s de la regla, así que su factibilidad a 6 s podría cambiar con el ruido de reloj. marcado: el bloque tiene una marca de condiciones de la máquina (I5; vacío si la campaña no trae marcas_condiciones.json o el bloque no figura). Es una tabla de lectura: no decide nada.

Corridas cerca del límite: sp-500 nivel 20: 1. Corridas en bloques marcados: 0.

| estrato | instancia | nivel | primera_factible_s | factible_6s | factible_20s | cerca_del_limite | t_cert | marcado |
|---|---|---|---|---|---|---|---|---|
| sp-100 | olist-sp-100-validation-000 | 20 | 0.012 | True | True | False |  | False |
| sp-100 | olist-sp-100-validation-000 | calibrada | 0.012 | True | True | False |  | False |
| sp-100 | olist-sp-100-validation-001 | 20 | 0.036 | True | True | False |  | False |
| sp-100 | olist-sp-100-validation-001 | calibrada | 0.023 | True | True | False |  | False |
| sp-100 | olist-sp-100-validation-002 | 20 | 0.013 | True | True | False |  | False |
| sp-100 | olist-sp-100-validation-002 | calibrada | 0.011 | True | True | False |  | False |
| sp-100 | olist-sp-100-validation-003 | 20 | 0.019 | True | True | False |  | False |
| sp-100 | olist-sp-100-validation-003 | calibrada | 0.015 | True | True | False |  | False |
| sp-100 | olist-sp-100-validation-004 | 20 | 0.011 | True | True | False |  | False |
| sp-100 | olist-sp-100-validation-004 | calibrada | 0.013 | True | True | False |  | False |
| sp-100 | olist-sp-100-validation-005 | 20 | 0.019 | True | True | False |  | False |
| sp-100 | olist-sp-100-validation-005 | calibrada | 0.012 | True | True | False |  | False |
| sp-100 | olist-sp-100-validation-006 | 20 | 0.012 | True | True | False |  | False |
| sp-100 | olist-sp-100-validation-006 | calibrada | 0.011 | True | True | False |  | False |
| sp-100 | olist-sp-100-validation-007 | 20 | 0.011 | True | True | False |  | False |
| sp-100 | olist-sp-100-validation-007 | calibrada | 0.011 | True | True | False |  | False |
| sp-100 | olist-sp-100-validation-008 | 20 | 0.011 | True | True | False |  | False |
| sp-100 | olist-sp-100-validation-008 | calibrada | 0.011 | True | True | False |  | False |
| sp-100 | olist-sp-100-validation-009 | 20 | 0.011 | True | True | False |  | False |
| sp-100 | olist-sp-100-validation-009 | calibrada | 0.016 | True | True | False |  | False |
| sp-100 | olist-sp-100-validation-010 | 20 | 0.034 | True | True | False |  | False |
| sp-100 | olist-sp-100-validation-010 | calibrada | 0.019 | True | True | False |  | False |
| sp-100 | olist-sp-100-validation-011 | 20 | 0.012 | True | True | False |  | False |
| sp-100 | olist-sp-100-validation-011 | calibrada | 0.014 | True | True | False |  | False |
| sp-100 | olist-sp-100-validation-012 | 20 | 0.013 | True | True | False |  | False |
| sp-100 | olist-sp-100-validation-012 | calibrada | 0.014 | True | True | False |  | False |
| sp-100 | olist-sp-100-validation-013 | 20 | 0.011 | True | True | False |  | False |
| sp-100 | olist-sp-100-validation-013 | calibrada | 0.013 | True | True | False |  | False |
| sp-100 | olist-sp-100-validation-014 | 20 | 0.017 | True | True | False |  | False |
| sp-100 | olist-sp-100-validation-014 | calibrada | 0.019 | True | True | False |  | False |
| sp-100 | olist-sp-100-validation-015 | 20 | 0.021 | True | True | False |  | False |
| sp-100 | olist-sp-100-validation-015 | calibrada | 0.014 | True | True | False |  | False |
| sp-500 | olist-sp-500-validation-000 | 20 | 1.102 | True | True | False |  | False |
| sp-500 | olist-sp-500-validation-000 | calibrada | 3.762 | True | True | False |  | False |
| sp-500 | olist-sp-500-validation-001 | 20 | 0.271 | True | True | False |  | False |
| sp-500 | olist-sp-500-validation-001 | calibrada | 0.289 | True | True | False |  | False |
| sp-500 | olist-sp-500-validation-002 | 20 | 0.377 | True | True | False |  | False |
| sp-500 | olist-sp-500-validation-002 | calibrada | 0.267 | True | True | False |  | False |
| sp-500 | olist-sp-500-validation-003 | 20 | 0.302 | True | True | False |  | False |
| sp-500 | olist-sp-500-validation-003 | calibrada | 0.225 | True | True | False |  | False |
| sp-500 | olist-sp-500-validation-004 | 20 | 0.356 | True | True | False |  | False |
| sp-500 | olist-sp-500-validation-004 | calibrada | 0.976 | True | True | False |  | False |
| sp-500 | olist-sp-500-validation-005 | 20 | 0.520 | True | True | False |  | False |
| sp-500 | olist-sp-500-validation-005 | calibrada | 0.440 | True | True | False |  | False |
| sp-500 | olist-sp-500-validation-006 | 20 | 0.331 | True | True | False |  | False |
| sp-500 | olist-sp-500-validation-006 | calibrada | 0.555 | True | True | False |  | False |
| sp-500 | olist-sp-500-validation-007 | 20 | 0.574 | True | True | False |  | False |
| sp-500 | olist-sp-500-validation-007 | calibrada | 0.489 | True | True | False |  | False |
| sp-500 | olist-sp-500-validation-008 | 20 |  | False | False | False |  | False |
| sp-500 | olist-sp-500-validation-008 | calibrada |  | False | False | False |  | False |
| sp-500 | olist-sp-500-validation-009 | 20 | 0.254 | True | True | False |  | False |
| sp-500 | olist-sp-500-validation-009 | calibrada | 0.246 | True | True | False |  | False |
| sp-500 | olist-sp-500-validation-010 | 20 |  | False | False | False |  | False |
| sp-500 | olist-sp-500-validation-010 | calibrada |  | False | False | False |  | False |
| sp-500 | olist-sp-500-validation-011 | 20 | 5.543 | True | True | True |  | False |
| sp-500 | olist-sp-500-validation-011 | calibrada | 2.915 | True | True | False |  | False |
| sp-500 | olist-sp-500-validation-012 | 20 | 0.256 | True | True | False |  | False |
| sp-500 | olist-sp-500-validation-012 | calibrada | 0.268 | True | True | False |  | False |
| sp-500 | olist-sp-500-validation-013 | 20 | 0.231 | True | True | False |  | False |
| sp-500 | olist-sp-500-validation-013 | calibrada | 0.233 | True | True | False |  | False |
| sp-500 | olist-sp-500-validation-014 | 20 | 0.293 | True | True | False |  | False |
| sp-500 | olist-sp-500-validation-014 | calibrada | 0.288 | True | True | False |  | False |
| sp-500 | olist-sp-500-validation-015 | 20 | 0.297 | True | True | False |  | False |
| sp-500 | olist-sp-500-validation-015 | calibrada | 0.523 | True | True | False |  | False |

## 2. Factor de DBSCAN

Brazo `db8-hgs+cal` en sp-100 (validación) a 6 s, 64 instancias. Exceso relativo sobre el mejor costo observado por instancia entre los factores; una corrida sin solución factible a 6 s cuenta 100 pp.

| factor | n | infactibles_a_6s | exceso_medio_pp | mediana_ips | mediana_ips_ga | bloques | bloques_marcados |
|---|---|---|---|---|---|---|---|
| 0.500 | 64 | 0 | 0.202 | 646.705 | 651.935 | 64 | 0 |
| 0.750 | 64 | 0 | 0.165 | 626.711 | 632.733 | 64 | 0 |
| 1.000 | 64 | 0 | 0.069 | 646.849 | 652.233 | 64 | 0 |
| 1.500 | 64 | 0 | 0.236 | 658.514 | 664.327 | 64 | 0 |
| 2.000 | 64 | 0 | 0.189 | 638.994 | 646.027 | 64 | 0 |

**Factor elegido: 1**. Regla: menor exceso relativo medio a 6 s; empate (diferencia menor que 0,05 pp): el más cercano a 1 y, a igual distancia de 1, el menor; un extremo de la rejilla se acepta sin ampliarla.

mediana_ips: iteraciones por segundo de las corridas de HGS-DB8 (iteraciones / segundos, como en bloque.json); mediana_ips_ga: solo las del GA (desde inicio_hgs_s). Con los bloques marcados, sirven para leer si los pilotos de cada factor corrieron en condiciones parecidas (R8); no deciden nada.

## 3. Fidelidad de las semillas

Umbral de entrega: al menos 90 % de corridas con una semilla factible. Por debajo, el contraste sigue en la familia primaria (intención de tratar), se etiqueta "entrega parcial" y se publica el análisis por protocolo. Cuenta todas las corridas, también las que tuvieron un evento de 32 bits, porque las semillas se construyen antes del GA (revisión 3.5).

t_sem es descriptivo (I10): una mediana del tiempo propio de las semillas mayor que 1 s (mediana_supera_1s) se informa y no cambia brazos ni reglas.

| estrato | brazo | n | tasa_inyeccion | tasa_semilla_factible | entrega_parcial | mediana_segundos_semillas | p90_segundos_semillas | mediana_supera_1s |
|---|---|---|---|---|---|---|---|---|
| X | cw1-hgs | 4 | 1.000 | 1.000 | False | 0.022 | 0.045 | False |
| X | db1-acs | 4 | 1.000 | 1.000 | False | 0.062 | 0.124 | False |
| X | db1-hgs | 4 | 1.000 | 1.000 | False | 0.013 | 0.028 | False |
| X | db8-hgs | 4 | 1.000 | 0.750 | True | 0.122 | 0.201 | False |
| X | km1-acs | 4 | 1.000 | 1.000 | False | 0.087 | 0.164 | False |
| X | km1-hgs | 4 | 1.000 | 1.000 | False | 0.037 | 0.067 | False |
| X | km1-hgs+cal | 4 | 1.000 | 1.000 | False | 0.037 | 0.067 | False |
| X | km8-hgs | 4 | 1.000 | 0.750 | True | 0.126 | 0.205 | False |
| X | km8-hgs+cal | 4 | 1.000 | 1.000 | False | 0.140 | 0.263 | False |
| X | nn1-hgs | 4 | 1.000 | 1.000 | False | 0.009 | 0.015 | False |
| X | rc1-acs | 4 | 1.000 | 1.000 | False | 0.057 | 0.120 | False |
| X | rc1-hgs | 4 | 1.000 | 1.000 | False | 0.009 | 0.025 | False |
| X | rc8-hgs | 4 | 1.000 | 1.000 | False | 0.112 | 0.186 | False |
| X | rs8-hgs | 4 | 1.000 | 0.750 | True | 0.136 | 0.236 | False |
| sp-100 | cw1-hgs+cal | 8 | 1.000 | 1.000 | False | 0.007 | 0.007 | False |
| sp-100 | db1-acs | 8 | 1.000 | 1.000 | False | 0.003 | 0.014 | False |
| sp-100 | db1-hgs+cal | 8 | 1.000 | 1.000 | False | 0.003 | 0.006 | False |
| sp-100 | db8-hgs+cal | 8 | 1.000 | 1.000 | False | 0.042 | 0.055 | False |
| sp-100 | km1-acs | 8 | 1.000 | 1.000 | False | 0.015 | 0.026 | False |
| sp-100 | km1-hgs+cal | 8 | 1.000 | 1.000 | False | 0.015 | 0.017 | False |
| sp-100 | km8-hgs+cal | 8 | 1.000 | 1.000 | False | 0.042 | 0.060 | False |
| sp-100 | nn1-hgs+cal | 8 | 1.000 | 1.000 | False | 0.002 | 0.005 | False |
| sp-100 | rc1-acs | 8 | 0.875 | 0.875 | True | 0.011 | 0.013 | False |
| sp-100 | rc1-hgs+cal | 8 | 1.000 | 1.000 | False | 0.003 | 0.003 | False |
| sp-100 | rc8-hgs+cal | 8 | 1.000 | 1.000 | False | 0.026 | 0.040 | False |
| sp-100 | rs8-hgs+cal | 8 | 1.000 | 1.000 | False | 0.027 | 0.041 | False |
| sp-500 | cw1-hgs+cal | 8 | 1.000 | 0.875 | True | 0.157 | 0.169 | False |
| sp-500 | db1-acs | 8 | 1.000 | 1.000 | False | 0.011 | 0.238 | False |
| sp-500 | db1-hgs+cal | 8 | 1.000 | 1.000 | False | 0.011 | 0.033 | False |
| sp-500 | db8-hgs+cal | 8 | 1.000 | 1.000 | False | 0.355 | 0.382 | False |
| sp-500 | km1-acs | 8 | 0.875 | 0.875 | True | 0.175 | 0.289 | False |
| sp-500 | km1-hgs+cal | 8 | 1.000 | 0.875 | True | 0.074 | 0.091 | False |
| sp-500 | km8-hgs+cal | 8 | 1.000 | 1.000 | False | 0.374 | 0.404 | False |
| sp-500 | nn1-hgs+cal | 8 | 1.000 | 0.875 | True | 0.031 | 0.037 | False |
| sp-500 | rc1-acs | 8 | 0.750 | 0.750 | True | 0.223 | 0.230 | False |
| sp-500 | rc1-hgs+cal | 8 | 1.000 | 0.875 | True | 0.020 | 0.032 | False |
| sp-500 | rc8-hgs+cal | 8 | 1.000 | 1.000 | False | 0.301 | 0.348 | False |
| sp-500 | rs8-hgs+cal | 8 | 1.000 | 1.000 | False | 0.377 | 0.471 | False |

- Rondas de reparación en X cw1-hgs: {'0': 2, '1': 2}
- Rondas de reparación en X db1-acs: {'0': 2, '1': 2}
- Rondas de reparación en X db1-hgs: {'0': 2, '1': 2}
- Rondas de reparación en X db8-hgs: {'0': 5, '1': 12, '3': 15}
- Rondas de reparación en X km1-acs: {'0': 2, '1': 2}
- Rondas de reparación en X km1-hgs: {'0': 2, '1': 2}
- Rondas de reparación en X km1-hgs+cal: {'0': 2, '1': 2}
- Rondas de reparación en X km8-hgs: {'0': 9, '1': 8, '3': 15}
- Rondas de reparación en X km8-hgs+cal: {'0': 16, '1': 9, '2': 5, '3': 2}
- Rondas de reparación en X nn1-hgs: {'0': 4}
- Rondas de reparación en X rc1-acs: {'0': 2, '1': 2}
- Rondas de reparación en X rc1-hgs: {'0': 2, '1': 2}
- Rondas de reparación en X rc8-hgs: {'0': 5, '1': 14, '3': 13}
- Rondas de reparación en X rs8-hgs: {'0': 10, '1': 7, '2': 1, '3': 14}
- Rondas de reparación en sp-100 cw1-hgs+cal: {'0': 1, '1': 6, '2': 1}
- Rondas de reparación en sp-100 db1-acs: {'0': 5, '1': 2, '2': 1}
- Rondas de reparación en sp-100 db1-hgs+cal: {'0': 5, '1': 1, '2': 1, '3': 1}
- Rondas de reparación en sp-100 db8-hgs+cal: {'0': 18, '1': 30, '2': 6, '3': 10}
- Rondas de reparación en sp-100 km1-acs: {'0': 6, '2': 2}
- Rondas de reparación en sp-100 km1-hgs+cal: {'0': 6, '2': 1, '3': 1}
- Rondas de reparación en sp-100 km8-hgs+cal: {'0': 16, '1': 24, '2': 13, '3': 11}
- Rondas de reparación en sp-100 nn1-hgs+cal: {'0': 6, '1': 1, '3': 1}
- Rondas de reparación en sp-100 rc1-acs: {'0': 3, '1': 3, '2': 1, '3': 1}
- Rondas de reparación en sp-100 rc1-hgs+cal: {'0': 3, '1': 4, '2': 1}
- Rondas de reparación en sp-100 rc8-hgs+cal: {'0': 21, '1': 24, '2': 12, '3': 7}
- Rondas de reparación en sp-100 rs8-hgs+cal: {'0': 23, '1': 19, '2': 11, '3': 11}
- Rondas de reparación en sp-500 cw1-hgs+cal: {'1': 2, '2': 2, '3': 4}
- Rondas de reparación en sp-500 db1-acs: {'0': 5, '2': 1, '3': 2}
- Rondas de reparación en sp-500 db1-hgs+cal: {'0': 5, '1': 2, '3': 1}
- Rondas de reparación en sp-500 db8-hgs+cal: {'0': 2, '1': 13, '2': 20, '3': 29}
- Rondas de reparación en sp-500 km1-acs: {'0': 4, '1': 1, '2': 2, '3': 1}
- Rondas de reparación en sp-500 km1-hgs+cal: {'0': 4, '1': 2, '3': 2}
- Rondas de reparación en sp-500 km8-hgs+cal: {'1': 13, '2': 27, '3': 24}
- Rondas de reparación en sp-500 nn1-hgs+cal: {'0': 7, '3': 1}
- Rondas de reparación en sp-500 rc1-acs: {'0': 2, '1': 1, '2': 3, '3': 2}
- Rondas de reparación en sp-500 rc1-hgs+cal: {'0': 2, '1': 3, '2': 1, '3': 2}
- Rondas de reparación en sp-500 rc8-hgs+cal: {'1': 14, '2': 17, '3': 33}
- Rondas de reparación en sp-500 rs8-hgs+cal: {'0': 2, '1': 11, '2': 17, '3': 34}

### 3.1 Semillas: brecha, semillas factibles, exceso de carga y DBSCAN

Brecha de la mejor semilla factible frente a la referencia de su instancia (el menor costo factible a 20 s de todas las corridas del piloto, con la matriz de evaluación), semillas construidas y factibles por corrida, exceso de carga de las semillas antes y después de reparar y, en DBSCAN, n_grupos y n_ruido (sección 6.8 del protocolo, R17).

| estrato | brazo | n | n_brecha_semilla | brecha_semilla_mediana | brecha_semilla_p10 | brecha_semilla_p90 | semillas_media | semillas_factibles_media | exceso_antes_mediana | exceso_antes_max | exceso_despues_mediana | exceso_despues_max | n_grupos_mediana | n_grupos_min | n_grupos_max | n_ruido_mediana | n_ruido_max |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| X | cw1-hgs | 4 | 4 | 7.955 | 5.861 | 9.068 | 1.000 | 1.000 | 99.000 | 198 | 0.000 | 0 |  |  |  |  |  |
| X | db1-acs | 4 | 4 | 20.578 | 11.485 | 27.303 | 1.000 | 1.000 | 24.500 | 49 | 0.000 | 0 | 9.500 | 9 | 10 | 83.500 | 128 |
| X | db1-hgs | 4 | 4 | 19.794 | 12.278 | 27.303 | 1.000 | 1.000 | 24.500 | 49 | 0.000 | 0 | 9.500 | 9 | 10 | 83.500 | 128 |
| X | db8-hgs | 4 | 3 | 9.287 | 8.109 | 10.342 | 8.000 | 4.250 | 19.000 | 77 | 0.000 | 77 | 7.500 | 6 | 20 | 79.000 | 235 |
| X | km1-acs | 4 | 4 | 18.393 | 12.925 | 24.587 | 1.000 | 1.000 | 62.500 | 137 | 0.000 | 0 |  |  |  |  |  |
| X | km1-hgs | 4 | 4 | 20.045 | 14.697 | 24.587 | 1.000 | 1.000 | 62.500 | 137 | 0.000 | 0 |  |  |  |  |  |
| X | km1-hgs+cal | 4 | 4 | 19.302 | 13.793 | 24.587 | 1.000 | 1.000 | 62.500 | 137 | 0.000 | 0 |  |  |  |  |  |
| X | km8-hgs | 4 | 3 | 7.893 | 5.929 | 9.192 | 8.000 | 4.250 | 21.000 | 77 | 0.000 | 77 |  |  |  |  |  |
| X | km8-hgs+cal | 4 | 4 | 4.536 | 3.150 | 6.388 | 8.000 | 7.500 | 2.000 | 34 | 0.000 | 2 |  |  |  |  |  |
| X | nn1-hgs | 4 | 4 | 30.327 | 19.179 | 41.474 | 1.000 | 1.000 | 0.000 | 0 | 0.000 | 0 |  |  |  |  |  |
| X | rc1-acs | 4 | 4 | 24.480 | 11.572 | 42.084 | 1.000 | 1.000 | 77.500 | 187 | 0.000 | 0 |  |  |  |  |  |
| X | rc1-hgs | 4 | 4 | 25.567 | 13.374 | 42.084 | 1.000 | 1.000 | 77.500 | 187 | 0.000 | 0 |  |  |  |  |  |
| X | rc8-hgs | 4 | 4 | 5.867 | 3.382 | 8.318 | 8.000 | 4.750 | 20.000 | 77 | 0.000 | 77 |  |  |  |  |  |
| X | rs8-hgs | 4 | 3 | 7.045 | 6.504 | 8.010 | 8.000 | 4.500 | 18.500 | 77 | 0.000 | 77 |  |  |  |  |  |
| sp-100 | cw1-hgs+cal | 8 | 8 | 4.652 | 2.903 | 7.337 | 1.000 | 1.000 | 48978.000 | 92294 | 0.000 | 0 |  |  |  |  |  |
| sp-100 | db1-acs | 8 | 8 | 28.694 | 11.191 | 38.859 | 1.000 | 1.000 | 0.000 | 47617 | 0.000 | 0 | 6.000 | 4 | 9 | 33.000 | 42 |
| sp-100 | db1-hgs+cal | 8 | 8 | 28.694 | 9.889 | 38.859 | 1.000 | 1.000 | 0.000 | 47617 | 0.000 | 0 | 6.000 | 4 | 9 | 33.000 | 42 |
| sp-100 | db8-hgs+cal | 8 | 8 | 4.062 | 2.923 | 6.188 | 8.000 | 7.625 | 786.500 | 20382 | 0.000 | 342 | 5.000 | 1 | 9 | 30.500 | 72 |
| sp-100 | km1-acs | 8 | 8 | 30.528 | 10.737 | 43.511 | 1.000 | 1.000 | 0.000 | 89005 | 0.000 | 0 |  |  |  |  |  |
| sp-100 | km1-hgs+cal | 8 | 8 | 30.528 | 12.377 | 43.511 | 1.000 | 1.000 | 0.000 | 89005 | 0.000 | 0 |  |  |  |  |  |
| sp-100 | km8-hgs+cal | 8 | 8 | 3.783 | 2.126 | 6.291 | 8.000 | 7.375 | 960.000 | 47943 | 0.000 | 317 |  |  |  |  |  |
| sp-100 | nn1-hgs+cal | 8 | 8 | 37.699 | 19.059 | 60.134 | 1.000 | 1.000 | 0.000 | 19625 | 0.000 | 0 |  |  |  |  |  |
| sp-100 | rc1-acs | 8 | 7 | 15.306 | 9.694 | 37.322 | 1.000 | 0.875 | 4525.000 | 103810 | 0.000 | 3 |  |  |  |  |  |
| sp-100 | rc1-hgs+cal | 8 | 8 | 16.735 | 8.545 | 36.029 | 1.000 | 1.000 | 4525.000 | 103810 | 0.000 | 0 |  |  |  |  |  |
| sp-100 | rc8-hgs+cal | 8 | 8 | 4.105 | 2.033 | 5.853 | 8.000 | 7.750 | 934.500 | 41487 | 0.000 | 5 |  |  |  |  |  |
| sp-100 | rs8-hgs+cal | 8 | 8 | 4.792 | 2.729 | 7.419 | 8.000 | 7.375 | 363.000 | 21044 | 0.000 | 178 |  |  |  |  |  |
| sp-500 | cw1-hgs+cal | 8 | 7 | 4.804 | 3.141 | 6.794 | 1.000 | 0.875 | 199419.500 | 339151 | 0.000 | 33 |  |  |  |  |  |
| sp-500 | db1-acs | 8 | 8 | 28.238 | 12.120 | 51.249 | 1.000 | 1.000 | 0.000 | 143930 | 0.000 | 0 | 29.000 | 24 | 36 | 187.000 | 193 |
| sp-500 | db1-hgs+cal | 8 | 8 | 28.238 | 12.196 | 51.249 | 1.000 | 1.000 | 0.000 | 143930 | 0.000 | 0 | 29.000 | 24 | 36 | 187.000 | 193 |
| sp-500 | db8-hgs+cal | 8 | 8 | 8.247 | 5.980 | 9.979 | 8.000 | 6.500 | 3385.000 | 31371 | 0.000 | 4925 | 26.000 | 11 | 36 | 169.000 | 326 |
| sp-500 | km1-acs | 8 | 7 | 25.168 | 12.667 | 37.554 | 1.000 | 0.875 | 10022.500 | 86114 | 0.000 | 42 |  |  |  |  |  |
| sp-500 | km1-hgs+cal | 8 | 7 | 25.168 | 12.810 | 37.554 | 1.000 | 0.875 | 10022.500 | 86114 | 0.000 | 7 |  |  |  |  |  |
| sp-500 | km8-hgs+cal | 8 | 8 | 7.699 | 5.226 | 9.267 | 8.000 | 6.250 | 6267.000 | 63979 | 0.000 | 165 |  |  |  |  |  |
| sp-500 | nn1-hgs+cal | 8 | 7 | 44.261 | 33.928 | 52.044 | 1.000 | 0.875 | 0.000 | 12612 | 0.000 | 2620 |  |  |  |  |  |
| sp-500 | rc1-acs | 8 | 6 | 14.887 | 11.588 | 34.196 | 1.000 | 0.750 | 62546.000 | 175729 | 0.000 | 2 |  |  |  |  |  |
| sp-500 | rc1-hgs+cal | 8 | 7 | 13.474 | 10.846 | 32.604 | 1.000 | 0.875 | 62546.000 | 175729 | 0.000 | 1 |  |  |  |  |  |
| sp-500 | rc8-hgs+cal | 8 | 8 | 7.152 | 5.199 | 8.278 | 8.000 | 5.750 | 6734.500 | 85046 | 0.000 | 6164 |  |  |  |  |  |
| sp-500 | rs8-hgs+cal | 8 | 8 | 11.382 | 6.399 | 14.180 | 8.000 | 6.250 | 4377.500 | 207565 | 0.000 | 2208 |  |  |  |  |  |

### 3.2 CVRPLIB por instancia

El estrato X junta las instancias de CVRPLIB; esta tabla las separa (R17).

| instancia | brazo | n | tasa_inyeccion | tasa_semilla_factible | entrega_parcial | mediana_segundos_semillas | brecha_semilla_mediana | semillas_factibles_media | exceso_antes_max | exceso_despues_max |
|---|---|---|---|---|---|---|---|---|---|---|
| X-n120-k6 | cw1-hgs | 2 | 1.000 | 1.000 | False | 0.004 | 9.068 | 1.000 | 0 | 0 |
| X-n120-k6 | db1-acs | 2 | 1.000 | 1.000 | False | 0.003 | 27.303 | 1.000 | 0 | 0 |
| X-n120-k6 | db1-hgs | 2 | 1.000 | 1.000 | False | 0.003 | 27.303 | 1.000 | 0 | 0 |
| X-n120-k6 | db8-hgs | 2 | 1.000 | 0.500 | True | 0.059 | 10.606 | 0.500 | 77 | 77 |
| X-n120-k6 | km1-acs | 2 | 1.000 | 1.000 | False | 0.011 | 24.242 | 1.000 | 0 | 0 |
| X-n120-k6 | km1-hgs | 2 | 1.000 | 1.000 | False | 0.011 | 24.242 | 1.000 | 0 | 0 |
| X-n120-k6 | km1-hgs+cal | 2 | 1.000 | 1.000 | False | 0.011 | 24.242 | 1.000 | 0 | 0 |
| X-n120-k6 | km8-hgs | 2 | 1.000 | 0.500 | True | 0.059 | 5.438 | 1.000 | 77 | 77 |
| X-n120-k6 | km8-hgs+cal | 2 | 1.000 | 1.000 | False | 0.029 | 3.244 | 8.000 | 0 | 0 |
| X-n120-k6 | nn1-hgs | 2 | 1.000 | 1.000 | False | 0.002 | 19.179 | 1.000 | 0 | 0 |
| X-n120-k6 | rc1-acs | 2 | 1.000 | 1.000 | False | 0.001 | 40.407 | 1.000 | 0 | 0 |
| X-n120-k6 | rc1-hgs | 2 | 1.000 | 1.000 | False | 0.001 | 40.407 | 1.000 | 0 | 0 |
| X-n120-k6 | rc8-hgs | 2 | 1.000 | 1.000 | False | 0.047 | 3.717 | 1.500 | 77 | 77 |
| X-n120-k6 | rs8-hgs | 2 | 1.000 | 0.500 | True | 0.043 | 6.368 | 1.000 | 77 | 77 |
| X-n351-k40 | cw1-hgs | 2 | 1.000 | 1.000 | False | 0.044 | 6.141 | 1.000 | 198 | 0 |
| X-n351-k40 | db1-acs | 2 | 1.000 | 1.000 | False | 0.123 | 12.162 | 1.000 | 49 | 0 |
| X-n351-k40 | db1-hgs | 2 | 1.000 | 1.000 | False | 0.027 | 12.281 | 1.000 | 49 | 0 |
| X-n351-k40 | db8-hgs | 2 | 1.000 | 1.000 | False | 0.196 | 8.551 | 8.000 | 3 | 0 |
| X-n351-k40 | km1-acs | 2 | 1.000 | 1.000 | False | 0.164 | 13.062 | 1.000 | 137 | 0 |
| X-n351-k40 | km1-hgs | 2 | 1.000 | 1.000 | False | 0.066 | 15.272 | 1.000 | 137 | 0 |
| X-n351-k40 | km1-hgs+cal | 2 | 1.000 | 1.000 | False | 0.066 | 14.202 | 1.000 | 137 | 0 |
| X-n351-k40 | km8-hgs | 2 | 1.000 | 1.000 | False | 0.201 | 8.705 | 7.500 | 5 | 1 |
| X-n351-k40 | km8-hgs+cal | 2 | 1.000 | 1.000 | False | 0.259 | 6.160 | 7.000 | 34 | 2 |
| X-n351-k40 | nn1-hgs | 2 | 1.000 | 1.000 | False | 0.015 | 41.474 | 1.000 | 0 | 0 |
| X-n351-k40 | rc1-acs | 2 | 1.000 | 1.000 | False | 0.118 | 11.908 | 1.000 | 187 | 0 |
| X-n351-k40 | rc1-hgs | 2 | 1.000 | 1.000 | False | 0.023 | 13.816 | 1.000 | 187 | 0 |
| X-n351-k40 | rc8-hgs | 2 | 1.000 | 1.000 | False | 0.183 | 7.993 | 8.000 | 5 | 0 |
| X-n351-k40 | rs8-hgs | 2 | 1.000 | 1.000 | False | 0.233 | 7.648 | 8.000 | 2 | 0 |

### 3.3 Factibilidad por brazo en el piloto de fidelidad

Con lecturas certificadas y con la regla del aborto (tasa_falla_cerrada), en los puntos de control de cada campaña.

| campana | estrato | brazo | t | n_corridas | n | factibles | tasa | n_afectadas_32b | tasa_falla_cerrada |
|---|---|---|---|---|---|---|---|---|---|
| fidelidad_olist | sp-100 | acs | 1 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-100 | acs | 6 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-100 | acs | 20 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-100 | clarke-wright-dirigido | 1 | 8 | 8 | 1 | 0.125 | 0 | 0.125 |
| fidelidad_olist | sp-100 | clarke-wright-dirigido | 6 | 8 | 8 | 1 | 0.125 | 0 | 0.125 |
| fidelidad_olist | sp-100 | clarke-wright-dirigido | 20 | 8 | 8 | 1 | 0.125 | 0 | 0.125 |
| fidelidad_olist | sp-100 | cw1-hgs+cal | 1 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-100 | cw1-hgs+cal | 6 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-100 | cw1-hgs+cal | 20 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-100 | db1-acs | 1 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-100 | db1-acs | 6 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-100 | db1-acs | 20 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-100 | db1-hgs+cal | 1 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-100 | db1-hgs+cal | 6 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-100 | db1-hgs+cal | 20 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-100 | db8-hgs+cal | 1 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-100 | db8-hgs+cal | 6 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-100 | db8-hgs+cal | 20 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-100 | hgs+cal | 1 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-100 | hgs+cal | 6 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-100 | hgs+cal | 20 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-100 | km1-acs | 1 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-100 | km1-acs | 6 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-100 | km1-acs | 20 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-100 | km1-hgs+cal | 1 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-100 | km1-hgs+cal | 6 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-100 | km1-hgs+cal | 20 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-100 | km8-hgs+cal | 1 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-100 | km8-hgs+cal | 6 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-100 | km8-hgs+cal | 20 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-100 | nn1-hgs+cal | 1 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-100 | nn1-hgs+cal | 6 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-100 | nn1-hgs+cal | 20 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-100 | rc1-acs | 1 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-100 | rc1-acs | 6 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-100 | rc1-acs | 20 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-100 | rc1-hgs+cal | 1 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-100 | rc1-hgs+cal | 6 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-100 | rc1-hgs+cal | 20 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-100 | rc8-hgs+cal | 1 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-100 | rc8-hgs+cal | 6 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-100 | rc8-hgs+cal | 20 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-100 | rs8-hgs+cal | 1 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-100 | rs8-hgs+cal | 6 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-100 | rs8-hgs+cal | 20 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-500 | acs | 1 | 8 | 8 | 7 | 0.875 | 0 | 0.875 |
| fidelidad_olist | sp-500 | acs | 6 | 8 | 8 | 7 | 0.875 | 0 | 0.875 |
| fidelidad_olist | sp-500 | acs | 20 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-500 | clarke-wright-dirigido | 1 | 8 | 8 | 0 | 0.000 | 0 | 0.000 |
| fidelidad_olist | sp-500 | clarke-wright-dirigido | 6 | 8 | 8 | 0 | 0.000 | 0 | 0.000 |
| fidelidad_olist | sp-500 | clarke-wright-dirigido | 20 | 8 | 8 | 0 | 0.000 | 0 | 0.000 |
| fidelidad_olist | sp-500 | cw1-hgs+cal | 1 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-500 | cw1-hgs+cal | 6 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-500 | cw1-hgs+cal | 20 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-500 | db1-acs | 1 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-500 | db1-acs | 6 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-500 | db1-acs | 20 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-500 | db1-hgs+cal | 1 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-500 | db1-hgs+cal | 6 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-500 | db1-hgs+cal | 20 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-500 | db8-hgs+cal | 1 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-500 | db8-hgs+cal | 6 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-500 | db8-hgs+cal | 20 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-500 | hgs+cal | 1 | 8 | 8 | 7 | 0.875 | 0 | 0.875 |
| fidelidad_olist | sp-500 | hgs+cal | 6 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-500 | hgs+cal | 20 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-500 | km1-acs | 1 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-500 | km1-acs | 6 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-500 | km1-acs | 20 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-500 | km1-hgs+cal | 1 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-500 | km1-hgs+cal | 6 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-500 | km1-hgs+cal | 20 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-500 | km8-hgs+cal | 1 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-500 | km8-hgs+cal | 6 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-500 | km8-hgs+cal | 20 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-500 | nn1-hgs+cal | 1 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-500 | nn1-hgs+cal | 6 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-500 | nn1-hgs+cal | 20 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-500 | rc1-acs | 1 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-500 | rc1-acs | 6 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-500 | rc1-acs | 20 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-500 | rc1-hgs+cal | 1 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-500 | rc1-hgs+cal | 6 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-500 | rc1-hgs+cal | 20 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-500 | rc8-hgs+cal | 1 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-500 | rc8-hgs+cal | 6 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-500 | rc8-hgs+cal | 20 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-500 | rs8-hgs+cal | 1 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-500 | rs8-hgs+cal | 6 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_olist | sp-500 | rs8-hgs+cal | 20 | 8 | 8 | 8 | 1.000 | 0 | 1.000 |
| fidelidad_cvrplib | X | acs | 2 | 4 | 4 | 4 | 1.000 | 0 | 1.000 |
| fidelidad_cvrplib | X | acs | 8 | 4 | 4 | 4 | 1.000 | 0 | 1.000 |
| fidelidad_cvrplib | X | acs | 20 | 4 | 4 | 4 | 1.000 | 0 | 1.000 |
| fidelidad_cvrplib | X | clarke-wright | 2 | 2 | 2 | 1 | 0.500 | 0 | 0.500 |
| fidelidad_cvrplib | X | clarke-wright | 8 | 2 | 2 | 1 | 0.500 | 0 | 0.500 |
| fidelidad_cvrplib | X | clarke-wright | 20 | 2 | 2 | 1 | 0.500 | 0 | 0.500 |
| fidelidad_cvrplib | X | cw1-hgs | 2 | 4 | 4 | 4 | 1.000 | 0 | 1.000 |
| fidelidad_cvrplib | X | cw1-hgs | 8 | 4 | 4 | 4 | 1.000 | 0 | 1.000 |
| fidelidad_cvrplib | X | cw1-hgs | 20 | 4 | 4 | 4 | 1.000 | 0 | 1.000 |
| fidelidad_cvrplib | X | db1-acs | 2 | 4 | 4 | 4 | 1.000 | 0 | 1.000 |
| fidelidad_cvrplib | X | db1-acs | 8 | 4 | 4 | 4 | 1.000 | 0 | 1.000 |
| fidelidad_cvrplib | X | db1-acs | 20 | 4 | 4 | 4 | 1.000 | 0 | 1.000 |
| fidelidad_cvrplib | X | db1-hgs | 2 | 4 | 4 | 4 | 1.000 | 0 | 1.000 |
| fidelidad_cvrplib | X | db1-hgs | 8 | 4 | 4 | 4 | 1.000 | 0 | 1.000 |
| fidelidad_cvrplib | X | db1-hgs | 20 | 4 | 4 | 4 | 1.000 | 0 | 1.000 |
| fidelidad_cvrplib | X | db8-hgs | 2 | 4 | 4 | 4 | 1.000 | 0 | 1.000 |
| fidelidad_cvrplib | X | db8-hgs | 8 | 4 | 4 | 4 | 1.000 | 0 | 1.000 |
| fidelidad_cvrplib | X | db8-hgs | 20 | 4 | 4 | 4 | 1.000 | 0 | 1.000 |
| fidelidad_cvrplib | X | hgs | 2 | 4 | 4 | 4 | 1.000 | 0 | 1.000 |
| fidelidad_cvrplib | X | hgs | 8 | 4 | 4 | 4 | 1.000 | 0 | 1.000 |
| fidelidad_cvrplib | X | hgs | 20 | 4 | 4 | 4 | 1.000 | 0 | 1.000 |
| fidelidad_cvrplib | X | hgs+cal | 2 | 4 | 4 | 4 | 1.000 | 0 | 1.000 |
| fidelidad_cvrplib | X | hgs+cal | 8 | 4 | 4 | 4 | 1.000 | 0 | 1.000 |
| fidelidad_cvrplib | X | hgs+cal | 20 | 4 | 4 | 4 | 1.000 | 0 | 1.000 |
| fidelidad_cvrplib | X | km1-acs | 2 | 4 | 4 | 4 | 1.000 | 0 | 1.000 |
| fidelidad_cvrplib | X | km1-acs | 8 | 4 | 4 | 4 | 1.000 | 0 | 1.000 |
| fidelidad_cvrplib | X | km1-acs | 20 | 4 | 4 | 4 | 1.000 | 0 | 1.000 |
| fidelidad_cvrplib | X | km1-hgs | 2 | 4 | 4 | 4 | 1.000 | 0 | 1.000 |
| fidelidad_cvrplib | X | km1-hgs | 8 | 4 | 4 | 4 | 1.000 | 0 | 1.000 |
| fidelidad_cvrplib | X | km1-hgs | 20 | 4 | 4 | 4 | 1.000 | 0 | 1.000 |
| fidelidad_cvrplib | X | km1-hgs+cal | 2 | 4 | 4 | 4 | 1.000 | 0 | 1.000 |
| fidelidad_cvrplib | X | km1-hgs+cal | 8 | 4 | 4 | 4 | 1.000 | 0 | 1.000 |
| fidelidad_cvrplib | X | km1-hgs+cal | 20 | 4 | 4 | 4 | 1.000 | 0 | 1.000 |
| fidelidad_cvrplib | X | km8-hgs | 2 | 4 | 4 | 4 | 1.000 | 0 | 1.000 |
| fidelidad_cvrplib | X | km8-hgs | 8 | 4 | 4 | 4 | 1.000 | 0 | 1.000 |
| fidelidad_cvrplib | X | km8-hgs | 20 | 4 | 4 | 4 | 1.000 | 0 | 1.000 |
| fidelidad_cvrplib | X | km8-hgs+cal | 2 | 4 | 4 | 4 | 1.000 | 0 | 1.000 |
| fidelidad_cvrplib | X | km8-hgs+cal | 8 | 4 | 4 | 4 | 1.000 | 0 | 1.000 |
| fidelidad_cvrplib | X | km8-hgs+cal | 20 | 4 | 4 | 4 | 1.000 | 0 | 1.000 |
| fidelidad_cvrplib | X | nn1-hgs | 2 | 4 | 4 | 4 | 1.000 | 0 | 1.000 |
| fidelidad_cvrplib | X | nn1-hgs | 8 | 4 | 4 | 4 | 1.000 | 0 | 1.000 |
| fidelidad_cvrplib | X | nn1-hgs | 20 | 4 | 4 | 4 | 1.000 | 0 | 1.000 |
| fidelidad_cvrplib | X | rc1-acs | 2 | 4 | 4 | 4 | 1.000 | 0 | 1.000 |
| fidelidad_cvrplib | X | rc1-acs | 8 | 4 | 4 | 4 | 1.000 | 0 | 1.000 |
| fidelidad_cvrplib | X | rc1-acs | 20 | 4 | 4 | 4 | 1.000 | 0 | 1.000 |
| fidelidad_cvrplib | X | rc1-hgs | 2 | 4 | 4 | 4 | 1.000 | 0 | 1.000 |
| fidelidad_cvrplib | X | rc1-hgs | 8 | 4 | 4 | 4 | 1.000 | 0 | 1.000 |
| fidelidad_cvrplib | X | rc1-hgs | 20 | 4 | 4 | 4 | 1.000 | 0 | 1.000 |
| fidelidad_cvrplib | X | rc8-hgs | 2 | 4 | 4 | 4 | 1.000 | 0 | 1.000 |
| fidelidad_cvrplib | X | rc8-hgs | 8 | 4 | 4 | 4 | 1.000 | 0 | 1.000 |
| fidelidad_cvrplib | X | rc8-hgs | 20 | 4 | 4 | 4 | 1.000 | 0 | 1.000 |
| fidelidad_cvrplib | X | rs8-hgs | 2 | 4 | 4 | 4 | 1.000 | 0 | 1.000 |
| fidelidad_cvrplib | X | rs8-hgs | 8 | 4 | 4 | 4 | 1.000 | 0 | 1.000 |
| fidelidad_cvrplib | X | rs8-hgs | 20 | 4 | 4 | 4 | 1.000 | 0 | 1.000 |

### 3.4 Aritmética de 32 bits

Revisión 3.5 (sección 12 del protocolo): por estrato y brazo, las corridas con registro de 32 bits (HGS de la v3 y ACS sembrado), las que tuvieron un evento de SREX o de población o una activación de R1 o R2, el menor t_cert, la penalización máxima aplicada (en ACS sembrado, la de la reparación de su semilla), los márgenes máximos q y las corridas certificadas por cotas (penalización máxima <= P_abs: ningún costo puede envolver). Los eventos de SREX y las activaciones no abortan G2 ni deciden nada; un evento de población aborta G2 en cualquier brazo.

No hubo eventos de 32 bits ni activaciones de las reglas R1 y R2 en ninguna corrida.

| estrato | brazo | n | con_srex | con_poblacion | con_r1 | con_r2 | t_cert_min | penalizacion_max | q_max_poblacion | q_max_srex | certificadas_por_cotas |
|---|---|---|---|---|---|---|---|---|---|---|---|
| X | cw1-hgs | 4 | 0 | 0 | 0 | 0 |  | 121 | [7.084570828398955e-05, 156, 2.6764517999836244] | [7.850630212505641e-05, 814, 10.875382199999876] | 4 |
| X | db1-acs | 4 | 0 | 0 | 0 | 0 |  | 72 |  |  | 4 |
| X | db1-hgs | 4 | 0 | 0 | 0 | 0 |  | 131 | [7.081916559060065e-05, 452, 6.558466999995289] | [7.413746792550081e-05, 11, 0.36936640000203624] | 4 |
| X | db8-hgs | 4 | 0 | 0 | 0 | 0 |  | 124 | [7.236143577488206e-05, 991, 12.705011799989734] | [7.546832788524606e-05, 28, 0.7969671999744605] | 4 |
| X | hgs | 4 | 0 | 0 | 0 | 0 |  | 137 | [7.297517735183946e-05, 74, 1.4935122999886516] | [7.352000105824322e-05, 4, 0.18081819999497384] | 4 |
| X | hgs+cal | 4 | 0 | 0 | 0 | 0 |  | 514 | [6.672181192167188e-05, 1438, 16.097536499990383] | [6.25695102208152e-05, 1355, 15.24150269999518] | 4 |
| X | km1-acs | 4 | 0 | 0 | 0 | 0 |  | 72 |  |  | 4 |
| X | km1-hgs | 4 | 0 | 0 | 0 | 0 |  | 141 | [7.130438465220127e-05, 306, 4.774231500021415] | [7.413746792550081e-05, 11, 0.40754099999321625] | 4 |
| X | km1-hgs+cal | 4 | 0 | 0 | 0 | 0 |  | 514 | [6.892019886007542e-05, 462, 6.25844049997977] | [6.355997177937998e-05, 1391, 15.144672199996421] | 4 |
| X | km8-hgs | 4 | 0 | 0 | 0 | 0 |  | 141 | [7.41146505224121e-05, 149, 2.5887049000011757] | [7.498357448493297e-05, 2, 0.3128760000108741] | 4 |
| X | km8-hgs+cal | 4 | 0 | 0 | 0 | 0 |  | 514 | [7.04978593022087e-05, 380, 5.4818547000177205] | [6.515765565687681e-05, 378, 5.4202060000097845] | 4 |
| X | nn1-hgs | 4 | 0 | 0 | 0 | 0 |  | 138 | [7.34194182201379e-05, 76, 1.4611277999938466] | [7.530115548302473e-05, 10, 0.31711999999242835] | 4 |
| X | rc1-acs | 4 | 0 | 0 | 0 | 0 |  | 72 |  |  | 4 |
| X | rc1-hgs | 4 | 0 | 0 | 0 | 0 |  | 137 | [6.9158617439288e-05, 78, 1.5739404000050854] | [7.413746792550081e-05, 11, 0.3564325000043027] | 4 |
| X | rc8-hgs | 4 | 0 | 0 | 0 | 0 |  | 133 | [7.088389250956657e-05, 603, 8.200726699986262] | [7.41239637481626e-05, 7, 0.40157319998252206] | 4 |
| X | rs8-hgs | 4 | 0 | 0 | 0 | 0 |  | 137 | [7.078284401017374e-05, 85, 1.7729649000102654] | [7.477262992168433e-05, 25, 0.810451400000602] | 4 |
| sp-100 | cw1-hgs+cal | 8 | 0 | 0 | 0 | 0 |  | 156 | [0.02355539427304426, 740, 1.6627803000155836] | [0.024097261961594812, 886, 1.9425226000021212] | 8 |
| sp-100 | db1-acs | 8 | 0 | 0 | 0 | 0 |  | 672 |  |  | 8 |
| sp-100 | db1-hgs+cal | 8 | 0 | 0 | 0 | 0 |  | 242 | [0.018427142881987216, 362, 0.811146899999585] | [0.024615447979707016, 1918, 3.404464999999618] | 8 |
| sp-100 | db8-hgs+cal | 328 | 0 | 0 | 0 | 0 |  | 1000 | [0.03740151787055727, 853, 2.0624841999961063] | [0.12399766599945615, 2430, 4.643389499979094] | 328 |
| sp-100 | hgs | 16 | 0 | 0 | 0 | 0 |  | 156 | [0.022105165767532384, 566, 1.3202122000075178] | [0.022751622843906107, 793, 1.7377113999973517] | 16 |
| sp-100 | hgs+cal | 24 | 0 | 0 | 0 | 0 |  | 138 | [0.02355539427304426, 590, 1.4366759000113234] | [0.02159022354594908, 7659, 12.265562599990517] | 24 |
| sp-100 | km1-acs | 8 | 0 | 0 | 0 | 0 |  | 720 |  |  | 8 |
| sp-100 | km1-hgs+cal | 8 | 0 | 0 | 0 | 0 |  | 156 | [0.02652170230938201, 843, 1.8678737999871373] | [0.023993541497734163, 712, 1.6202240999846254] | 8 |
| sp-100 | km8-hgs+cal | 8 | 0 | 0 | 0 | 0 |  | 193 | [0.02623992600768801, 663, 1.4976824000186753] | [0.02130319551625438, 2299, 4.141163400025107] | 8 |
| sp-100 | nn1-hgs+cal | 8 | 0 | 0 | 0 | 0 |  | 179 | [0.021687654788460423, 523, 1.2228813999972772] | [0.02309325850712753, 1457, 3.0045056999952067] | 8 |
| sp-100 | rc1-acs | 8 | 0 | 0 | 0 | 0 |  | 2688 |  |  | 7 |
| sp-100 | rc1-hgs+cal | 8 | 0 | 0 | 0 | 0 |  | 229 | [0.020193463200793352, 439, 0.9747931000019889] | [0.02082040813789722, 4600, 7.694170300004771] | 8 |
| sp-100 | rc8-hgs+cal | 8 | 0 | 0 | 0 | 0 |  | 171 | [0.022732133987700628, 593, 1.4787433999881614] | [0.022463572222024004, 681, 1.6414526000153273] | 8 |
| sp-100 | rs8-hgs+cal | 8 | 0 | 0 | 0 | 0 |  | 89 | [0.020193463200793352, 428, 0.9867862000246532] | [0.0179910753006074, 517, 1.1317657000035979] | 8 |
| sp-500 | cw1-hgs+cal | 8 | 0 | 0 | 0 | 0 |  | 231 | [0.08201283080597074, 93, 3.0610814999963623] | [0.07912960559089184, 21, 1.163533799990546] | 8 |
| sp-500 | db1-acs | 8 | 0 | 0 | 0 | 0 |  | 3072 |  |  | 5 |
| sp-500 | db1-hgs+cal | 8 | 0 | 0 | 0 | 0 |  | 231 | [0.15339345957776226, 833, 15.491155399999116] | [0.14920243814084794, 962, 17.037267400010023] | 8 |
| sp-500 | db8-hgs+cal | 8 | 0 | 0 | 0 | 0 |  | 214 | [0.16245997518415561, 860, 14.737075400014874] | [0.13534779573574093, 1026, 18.844195000012405] | 8 |
| sp-500 | hgs | 16 | 0 | 0 | 0 | 0 |  | 262 | [0.2426222638425521, 1014, 19.419992000010097] | [0.1606827402304312, 819, 16.018183400010457] | 14 |
| sp-500 | hgs+cal | 24 | 0 | 0 | 0 | 0 |  | 214 | [0.20931220064373324, 972, 18.818070500012254] | [0.21179027678994009, 1012, 19.47887710001669] | 24 |
| sp-500 | km1-acs | 8 | 0 | 0 | 0 | 0 |  | 3072 |  |  | 5 |
| sp-500 | km1-hgs+cal | 8 | 0 | 0 | 0 | 0 |  | 214 | [0.1551833479456526, 784, 14.545151099999202] | [0.11358170309736473, 883, 15.745447599998442] | 8 |
| sp-500 | km8-hgs+cal | 8 | 0 | 0 | 0 | 0 |  | 268 | [0.12147316994214112, 595, 11.128933100000722] | [0.10208528400495895, 1040, 16.029070200020215] | 7 |
| sp-500 | nn1-hgs+cal | 8 | 0 | 0 | 0 | 0 |  | 231 | [0.18284542587718247, 868, 17.627341000013985] | [0.1536524352401739, 988, 19.584086299990304] | 8 |
| sp-500 | rc1-acs | 8 | 0 | 0 | 0 | 0 |  | 3456 |  |  | 3 |
| sp-500 | rc1-hgs+cal | 8 | 0 | 0 | 0 | 0 |  | 231 | [0.13551809738181442, 682, 12.403778200008674] | [0.10622039349108021, 720, 12.881400500016753] | 8 |
| sp-500 | rc8-hgs+cal | 8 | 0 | 0 | 0 | 0 |  | 231 | [0.19978621331964908, 1324, 18.79708109999774] | [0.18402668050677826, 1035, 15.53572419998818] | 8 |
| sp-500 | rs8-hgs+cal | 8 | 0 | 0 | 0 | 0 |  | 231 | [0.1551833479456526, 819, 16.870189900015248] | [0.1141829342181715, 579, 9.532787500007544] | 8 |

## 4. Colonias de ACS-def a los 6 s

Rigen las colonias medidas: las colonias completas a los 6 s según la última muestra de progreso de cada corrida con segundos <= 6 (I3). Una corrida sin progreso usa la estimación con ritmo constante (colonias totales por 6 y dividido entre los segundos transcurridos); la estimación de todas las corridas se publica como dato descriptivo (mediana_estimada_6s) y fuente dice qué rigió. Las corridas válidas con 0 colonias cuentan como 0. Regla: si la mediana es menor que 5, los 4 contrastes de ACS pasan a secundarios en ese estrato; si un estrato primario no tiene filas válidas de ACS-def, también pasan (falla cerrada).

| estrato | n | fuente | n_medidas | n_estimadas | n_cero_iteraciones | mediana_iteraciones_6s | mediana_medida_6s | mediana_hormigas_6s | mediana_estimada_6s | acs_en_familia_primaria |
|---|---|---|---|---|---|---|---|---|---|---|
| X | 4 | medida | 4 | 0 | 0 | 12.500 | 12.500 | 129.500 | 14.398 | True |
| sp-100 | 8 | medida | 8 | 0 | 0 | 22.500 | 22.500 | 228.500 | 23.848 | True |
| sp-500 | 8 | medida | 8 | 0 | 8 | 0.000 | 0.000 | 7.000 | 0.600 | False |

## 5. Calibración de procesos paralelos

- olist: P = 2 (regla monotona_media_10pct, 6 instancias, 10.0 s). Pérdida media por P: {'1': 0.0, '2': 0.06789515679304536, '3': 0.2754376890145802, '4': 0.3064608998035271, '5': 0.37148479385488464}
- cvrplib: P = 1 (regla monotona_media_10pct, 6 instancias, 10.0 s). Pérdida media por P: {'1': 0.0, '2': 0.34356592159213384, '3': 0.29683703319774635, '4': 0.31415890770520916, '5': 0.38073183590195914}

## 6. Familia primaria que se escribe en el plan

Contrastes: 12. Pasan a secundarios por la regla de ACS: 4.

Motivos: `mediana_iteraciones_menor_que_5` (mediana menor que 5) y `sin_datos_acs_def` (estrato primario sin filas válidas de ACS-def).

| estrato | tratamiento | control | motivo |
|---|---|---|---|
| sp-500 | km1-acs | acs | mediana_iteraciones_menor_que_5 |
| sp-500 | db1-acs | acs | mediana_iteraciones_menor_que_5 |
| sp-500 | km1-acs | rc1-acs | mediana_iteraciones_menor_que_5 |
| sp-500 | db1-acs | rc1-acs | mediana_iteraciones_menor_que_5 |

## 7. Decisiones que se escriben en la evaluación

- P en Olist: 1; P en CVRPLIB: 1 (fijado por la enmienda c10.21; las calibraciones medidas están en la sección 8).
- Nivel de penalización de Olist: calibrada (HGS-def: `hgs+cal`).
- Factor de DBSCAN: 1.
- Contrastes de la familia primaria: 12; pasan a secundarios por la regla de ACS: 4.

Advertencias que no abortan G2 (D-2 para la semilla factible, c10.23 para HGS-def a 20 s):

- `hgs_def_infactible_a_20s`: hgs+cal factible a 20 s en 14 de 16 instancias de SP-500 validación (mínimo 0.9; no aborta, enmienda c10.23)

## 8. Procedencia y custodia

- Calibración de olist: 2 intentos, calibracion-20261202T121327092705Z.json (coherente: sí), calibracion.json (coherente: sí).
- Calibración de cvrplib: 2 intentos, calibracion-20261202T121327093705Z.json (coherente: sí), calibracion.json (coherente: sí).
- Commit: `10fb0e19ef1ac3f8eea8107288db2e368cddc6af`; árbol limpio: True.
- Huella del código: `dca93d407d8ae3adcd222749df386e192defa7184d74eb581aa28280bb38507f`.
- Campañas de G2 exportadas: 10, con su ZIP y su SHA-256 en `decisiones_g2.json` (`procedencia.exportaciones_g2`).
- Intentos (I10): se conservan todos y cuenta el último completo; un paso solo se repite por un motivo operativo o un error de ejecución, nunca por sus resultados.
- Campañas archivadas, que no cuentan para las decisiones: ninguna.
- Abortos anteriores archivados: ABORTO_G2-20261202T122824427320Z.json, ABORTO_G2-20261202T144823775660Z.json, ABORTO_G2-20261203T052243707736Z.json.

## 9. σ de las diferencias a 6 s (registro c6, descriptivo por D-1)

Receta: registro c6 del protocolo (nota de la revisión 3.5: con las lecturas de 6 s certificadas, sección 11.2.9). Nivel de penalización: calibrada. Referencia por instancia: el menor costo factible a 20 s de todas las corridas del piloto; brecha a 6 s; d es la brecha del tratamiento menos la del control en los pares factibles a 6 s con lecturas certificadas; σ es la desviación estándar muestral de d (con n − 1) y con menos de 2 pares no es estimable.
Es descriptivo: D-1 (decisión del autor del 24/11/2026) y enmienda c10.25 (02/12/2026): SP-100 y SP-500 tienen 128 instancias de prueba cada uno (256 con D-1), fijadas por calendario y no por σ, así que σ es solo un dato descriptivo y no dispara ninguna ampliación ni decisión. HGS-DB8 (papel descriptivo_db8) se agrega como dato descriptivo.

| estrato | tratamiento | control | papel | estado | n | sigma_pp | media_pp | pares_excluidos_infactibles | pares_excluidos_32b | pares_sin_fila |
|---|---|---|---|---|---|---|---|---|---|---|
| sp-100 | km8-hgs+cal | hgs+cal | receta_c6 | estimado | 8 | 0.152 | -0.052 | 0 | 0 | 0 |
| sp-100 | km8-hgs+cal | rc8-hgs+cal | receta_c6 | estimado | 8 | 0.235 | -0.020 | 0 | 0 | 0 |
| sp-100 | db8-hgs+cal | hgs+cal | descriptivo_db8 | estimado | 8 | 0.083 | -0.021 | 0 | 0 | 0 |
| sp-100 | db8-hgs+cal | rc8-hgs+cal | descriptivo_db8 | estimado | 8 | 0.114 | 0.011 | 0 | 0 | 0 |
| sp-500 | km8-hgs+cal | hgs+cal | receta_c6 | estimado | 8 | 0.865 | 0.433 | 0 | 0 | 0 |
| sp-500 | km8-hgs+cal | rc8-hgs+cal | receta_c6 | estimado | 8 | 1.282 | 0.471 | 0 | 0 | 0 |
| sp-500 | db8-hgs+cal | hgs+cal | descriptivo_db8 | estimado | 8 | 0.750 | 0.706 | 0 | 0 | 0 |
| sp-500 | db8-hgs+cal | rc8-hgs+cal | descriptivo_db8 | estimado | 8 | 1.507 | 0.744 | 0 | 0 | 0 |

Mayor σ de la receta (HGS-KM8): 1.282 pp.

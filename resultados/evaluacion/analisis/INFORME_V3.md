# Informe v3: análisis de semillas espaciales

Informe generado de forma determinista por `analizar_v3.py`. La unidad estadística es la instancia (CVRPLIB: media de las réplicas pareadas; Olist: una corrida). Los márgenes son δ_Olist = 0,5 pp y δ_CVRPLIB = 0,1 pp. Las corridas sin solución factible en un punto de control reciben, en cada contraste, la brecha máxima de los dos brazos del par más 100 pp. El análisis primario es por intención de tratar.

## 1. Datos y denominadores

Corridas leídas: 5744; válidas: 5744; inválidas o excluidas: 0.

| banco | estrato | brazo | corridas | validas | invalidas |
|---|---|---|---|---|---|
| cvrplib | X | acs | 36 | 36 | 0 |
| cvrplib | X | clarke-wright | 12 | 12 | 0 |
| cvrplib | X | cw1-hgs | 36 | 36 | 0 |
| cvrplib | X | db1-acs | 36 | 36 | 0 |
| cvrplib | X | db1-hgs | 36 | 36 | 0 |
| cvrplib | X | db8-hgs | 36 | 36 | 0 |
| cvrplib | X | hgs | 36 | 36 | 0 |
| cvrplib | X | hgs+cal | 36 | 36 | 0 |
| cvrplib | X | km1-acs | 36 | 36 | 0 |
| cvrplib | X | km1-hgs | 36 | 36 | 0 |
| cvrplib | X | km1-hgs+cal | 36 | 36 | 0 |
| cvrplib | X | km8-hgs | 36 | 36 | 0 |
| cvrplib | X | km8-hgs+cal | 36 | 36 | 0 |
| cvrplib | X | nn1-hgs | 36 | 36 | 0 |
| cvrplib | X | rc1-acs | 36 | 36 | 0 |
| cvrplib | X | rc1-hgs | 36 | 36 | 0 |
| cvrplib | X | rc8-hgs | 36 | 36 | 0 |
| cvrplib | X | rs8-hgs | 36 | 36 | 0 |
| olist | rio-100 | acs | 32 | 32 | 0 |
| olist | rio-100 | clarke-wright-dirigido | 32 | 32 | 0 |
| olist | rio-100 | cw1-hgs+cal | 32 | 32 | 0 |
| olist | rio-100 | db1-acs | 32 | 32 | 0 |
| olist | rio-100 | db1-hgs+cal | 32 | 32 | 0 |
| olist | rio-100 | db8-hgs+cal | 32 | 32 | 0 |
| olist | rio-100 | hgs | 32 | 32 | 0 |
| olist | rio-100 | hgs+cal | 32 | 32 | 0 |
| olist | rio-100 | km1-acs | 32 | 32 | 0 |
| olist | rio-100 | km1-hgs+cal | 32 | 32 | 0 |
| olist | rio-100 | km8-hgs+cal | 32 | 32 | 0 |
| olist | rio-100 | nn1-hgs+cal | 32 | 32 | 0 |
| olist | rio-100 | rc1-acs | 32 | 32 | 0 |
| olist | rio-100 | rc1-hgs+cal | 32 | 32 | 0 |
| olist | rio-100 | rc8-hgs+cal | 32 | 32 | 0 |
| olist | rio-100 | rs8-hgs+cal | 32 | 32 | 0 |
| olist | rio-500 | acs | 32 | 32 | 0 |
| olist | rio-500 | clarke-wright-dirigido | 32 | 32 | 0 |
| olist | rio-500 | cw1-hgs+cal | 32 | 32 | 0 |
| olist | rio-500 | db1-acs | 32 | 32 | 0 |
| olist | rio-500 | db1-hgs+cal | 32 | 32 | 0 |
| olist | rio-500 | db8-hgs+cal | 32 | 32 | 0 |
| olist | rio-500 | hgs | 32 | 32 | 0 |
| olist | rio-500 | hgs+cal | 32 | 32 | 0 |
| olist | rio-500 | km1-acs | 32 | 32 | 0 |
| olist | rio-500 | km1-hgs+cal | 32 | 32 | 0 |
| olist | rio-500 | km8-hgs+cal | 32 | 32 | 0 |
| olist | rio-500 | nn1-hgs+cal | 32 | 32 | 0 |
| olist | rio-500 | rc1-acs | 32 | 32 | 0 |
| olist | rio-500 | rc1-hgs+cal | 32 | 32 | 0 |
| olist | rio-500 | rc8-hgs+cal | 32 | 32 | 0 |
| olist | rio-500 | rs8-hgs+cal | 32 | 32 | 0 |
| olist | sp-100 | acs | 128 | 128 | 0 |
| olist | sp-100 | clarke-wright-dirigido | 128 | 128 | 0 |
| olist | sp-100 | cw1-hgs+cal | 128 | 128 | 0 |
| olist | sp-100 | db1-acs | 128 | 128 | 0 |
| olist | sp-100 | db1-hgs+cal | 128 | 128 | 0 |
| olist | sp-100 | db8-hgs+cal | 128 | 128 | 0 |
| olist | sp-100 | hgs | 128 | 128 | 0 |
| olist | sp-100 | hgs+cal | 128 | 128 | 0 |
| olist | sp-100 | km1-acs | 128 | 128 | 0 |
| olist | sp-100 | km1-hgs+cal | 128 | 128 | 0 |
| olist | sp-100 | km8-hgs+cal | 128 | 128 | 0 |
| olist | sp-100 | nn1-hgs+cal | 128 | 128 | 0 |
| olist | sp-100 | rc1-acs | 128 | 128 | 0 |
| olist | sp-100 | rc1-hgs+cal | 128 | 128 | 0 |
| olist | sp-100 | rc8-hgs+cal | 128 | 128 | 0 |
| olist | sp-100 | rs8-hgs+cal | 128 | 128 | 0 |
| olist | sp-500 | acs | 128 | 128 | 0 |
| olist | sp-500 | clarke-wright-dirigido | 128 | 128 | 0 |
| olist | sp-500 | cw1-hgs+cal | 128 | 128 | 0 |
| olist | sp-500 | db1-acs | 128 | 128 | 0 |
| olist | sp-500 | db1-hgs+cal | 128 | 128 | 0 |
| olist | sp-500 | db8-hgs+cal | 128 | 128 | 0 |
| olist | sp-500 | hgs | 128 | 128 | 0 |
| olist | sp-500 | hgs+cal | 128 | 128 | 0 |
| olist | sp-500 | km1-acs | 128 | 128 | 0 |
| olist | sp-500 | km1-hgs+cal | 128 | 128 | 0 |
| olist | sp-500 | km8-hgs+cal | 128 | 128 | 0 |
| olist | sp-500 | nn1-hgs+cal | 128 | 128 | 0 |
| olist | sp-500 | rc1-acs | 128 | 128 | 0 |
| olist | sp-500 | rc1-hgs+cal | 128 | 128 | 0 |
| olist | sp-500 | rc8-hgs+cal | 128 | 128 | 0 |
| olist | sp-500 | rs8-hgs+cal | 128 | 128 | 0 |

## 2. Familia primaria (H1, Olist a 6 s)

Contrastes: 12; m = 12 (el protocolo prevé 16, o los que declare el plan). Holm se aplica una sola vez sobre toda la familia, sin separar estratos. Diferencia = tratamiento menos control (negativa significa menor brecha). El intervalo de decisión es el bootstrap del estimador de Hodges-Lehmann. Etiquetas: mejora, empeora, sin efecto práctico, inconcluso; la significación (p de Holm < 0,05) y la equivalencia (TOST) se publican aparte.

| estrato | tratamiento | control | n | victorias | empates | derrotas | dif_media | hl | ic_hl_lo | ic_hl_hi | p_wilcoxon | p_signflip | p_holm | p_tost | significativo | equivalente | etiqueta | pares_faltantes | decision_menos | decision_mas | robusta |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| sp-100 | db1-acs | acs | 128 | 61 | 1 | 66 | -0.030 | -0.000 | -0.155 | 0.139 | 0.9942 | 0.7792 | 1.0000 | 0.0000 | False | True | sin efecto práctico | 0 | sin efecto práctico | sin efecto práctico | True |
| sp-100 | db1-acs | rc1-acs | 128 | 61 | 1 | 66 | 0.057 | 0.032 | -0.108 | 0.173 | 0.6424 | 0.6131 | 1.0000 | 0.0000 | False | True | sin efecto práctico | 0 | sin efecto práctico | sin efecto práctico | True |
| sp-100 | db8-hgs+cal | hgs+cal | 128 | 38 | 47 | 43 | 0.006 | 0.000 | -0.000 | 0.004 | 0.6260 | 0.6883 | 1.0000 | 0.0000 | False | True | sin efecto práctico | 0 | sin efecto práctico | sin efecto práctico | True |
| sp-100 | db8-hgs+cal | rc8-hgs+cal | 128 | 52 | 44 | 32 | -0.028 | -0.000 | -0.023 | 0.000 | 0.0611 | 0.1150 | 0.7326 | 0.0000 | False | True | sin efecto práctico | 0 | sin efecto práctico | sin efecto práctico | True |
| sp-100 | km1-acs | acs | 128 | 66 | 1 | 61 | -0.050 | -0.041 | -0.157 | 0.071 | 0.4485 | 0.5014 | 1.0000 | 0.0000 | False | True | sin efecto práctico | 0 | sin efecto práctico | sin efecto práctico | True |
| sp-100 | km1-acs | rc1-acs | 128 | 59 | 0 | 69 | 0.037 | 0.040 | -0.094 | 0.175 | 0.5411 | 0.7225 | 1.0000 | 0.0000 | False | True | sin efecto práctico | 0 | sin efecto práctico | sin efecto práctico | True |
| sp-100 | km8-hgs+cal | hgs+cal | 128 | 31 | 60 | 37 | 0.004 | 0.000 | 0.000 | 0.000 | 0.4976 | 0.7577 | 1.0000 | 0.0000 | False | True | sin efecto práctico | 0 | sin efecto práctico | sin efecto práctico | True |
| sp-100 | km8-hgs+cal | rc8-hgs+cal | 128 | 45 | 44 | 39 | -0.029 | 0.000 | -0.012 | 0.000 | 0.3114 | 0.2436 | 1.0000 | 0.0000 | False | True | sin efecto práctico | 0 | sin efecto práctico | sin efecto práctico | True |
| sp-500 | db8-hgs+cal | hgs+cal | 128 | 54 | 5 | 69 | -14.479 | 0.048 | -0.337 | 0.378 | 0.8400 | 0.0000 | 1.0000 | 0.0048 | False | True | sin efecto práctico | 0 | sin efecto práctico | sin efecto práctico | True |
| sp-500 | db8-hgs+cal | rc8-hgs+cal | 128 | 53 | 5 | 70 | -2.285 | 0.145 | -0.124 | 0.423 | 0.2960 | 0.2309 | 1.0000 | 0.0068 | False | True | sin efecto práctico | 0 | sin efecto práctico | sin efecto práctico | True |
| sp-500 | km8-hgs+cal | hgs+cal | 128 | 58 | 8 | 62 | -11.928 | -0.062 | -0.455 | 0.241 | 0.5932 | 0.0001 | 1.0000 | 0.0142 | False | True | sin efecto práctico | 0 | sin efecto práctico | sin efecto práctico | True |
| sp-500 | km8-hgs+cal | rc8-hgs+cal | 128 | 58 | 7 | 63 | 0.141 | 0.091 | -0.198 | 0.387 | 0.5054 | 0.7302 | 1.0000 | 0.0037 | False | True | sin efecto práctico | 0 | sin efecto práctico | sin efecto práctico | True |

Contrastes con entrega parcial (menos de 90 % de corridas con semilla factible en el brazo sembrado): 0 de 12. Siguen en la familia primaria y se publica su versión por protocolo.

Contrastes primarios cuya decisión cambia dentro de la banda de reloj: 0 de 12 (se reportan como no robustos).

Rótulos de la etiqueta. Acompañan a la etiqueta y no cambian la etiqueta ni la confirmación de H1 (registro c4): "(entrega parcial)" y "(entrega parcial del control)", cuando el brazo sembrado del tratamiento o el control sembrado (HGS-RC8 o ACS-RC1) tuvo semilla factible en menos del 90 % de sus corridas (la versión por protocolo filtra entonces los dos brazos sembrados); "(por infactibilidad común)", en un "sin efecto práctico" con más del 10 % de los pares infactibles en los dos brazos y cuya TOST sin esos pares (`p_tost_sin_ambos`) no rechaza; "(mejora de factibilidad)" o "(empeora por factibilidad)", cuando la fracción de pares con solo el control infactible menos la de pares con solo el tratamiento infactible (o al revés, con "empeora") supera el 10 % de los pares y el contraste condicional a los pares factibles en los dos brazos (columnas `*_ambos_factibles`) no da la misma etiqueta. Con ese rótulo, la mejora o el empeoramiento se redacta como de factibilidad y el HL por intención de tratar es el valor que decide la etiqueta, no un tamaño del efecto en costo. El contraste condicional es descriptivo, tiene sesgo de selección y no confirma nada por sí solo. Con pares afectados por eventos de 32 bits, "(robusta a 32 bits)" o "(no robusta a 32 bits)" (sección 10). Los rótulos aparecen en ese orden.

### Versión por protocolo de los contrastes con entrega parcial (secundaria, sin ajuste)

Ningún contraste primario tuvo entrega parcial.

## 3. Fidelidad del tratamiento

| banco | estrato | brazo | n | inyectadas | tasa_inyeccion | con_semilla_factible | tasa_semilla_factible | camino_principal | mediana_segundos_semillas | p90_segundos_semillas | invalidas |
|---|---|---|---|---|---|---|---|---|---|---|---|
| cvrplib | X | cw1-hgs | 36 | 36 | 1.000 | 31 | 0.861 | ahorros | 0.018 | 0.041 | 0 |
| cvrplib | X | db1-acs | 36 | 36 | 1.000 | 36 | 1.000 | desborde | 0.021 | 0.113 | 0 |
| cvrplib | X | db1-hgs | 36 | 36 | 1.000 | 36 | 1.000 | desborde | 0.008 | 0.020 | 0 |
| cvrplib | X | db8-hgs | 36 | 36 | 1.000 | 29 | 0.806 | desborde | 0.117 | 0.214 | 0 |
| cvrplib | X | km1-acs | 36 | 36 | 1.000 | 36 | 1.000 | desborde | 0.068 | 0.158 | 0 |
| cvrplib | X | km1-hgs | 36 | 36 | 1.000 | 34 | 0.944 | desborde | 0.036 | 0.069 | 0 |
| cvrplib | X | km1-hgs+cal | 36 | 36 | 1.000 | 35 | 0.972 | desborde | 0.037 | 0.068 | 0 |
| cvrplib | X | km8-hgs | 36 | 36 | 1.000 | 29 | 0.806 | desborde | 0.118 | 0.223 | 0 |
| cvrplib | X | km8-hgs+cal | 36 | 36 | 1.000 | 32 | 0.889 | desborde | 0.118 | 0.209 | 0 |
| cvrplib | X | nn1-hgs | 36 | 36 | 1.000 | 35 | 0.972 | vecino | 0.008 | 0.022 | 0 |
| cvrplib | X | rc1-acs | 36 | 35 | 0.972 | 35 | 0.972 | desborde | 0.019 | 0.110 | 0 |
| cvrplib | X | rc1-hgs | 36 | 36 | 1.000 | 35 | 0.972 | desborde | 0.004 | 0.017 | 0 |
| cvrplib | X | rc8-hgs | 36 | 36 | 1.000 | 27 | 0.750 | desborde | 0.083 | 0.183 | 0 |
| cvrplib | X | rs8-hgs | 36 | 36 | 1.000 | 29 | 0.806 | aleatoria_pyvrp | 0.090 | 0.242 | 0 |
| olist | rio-100 | cw1-hgs+cal | 32 | 32 | 1.000 | 30 | 0.938 | ahorros | 0.006 | 0.008 | 0 |
| olist | rio-100 | db1-acs | 32 | 31 | 0.969 | 31 | 0.969 | arrepentimiento | 0.003 | 0.015 | 0 |
| olist | rio-100 | db1-hgs+cal | 32 | 32 | 1.000 | 31 | 0.969 | arrepentimiento | 0.003 | 0.005 | 0 |
| olist | rio-100 | db8-hgs+cal | 32 | 32 | 1.000 | 31 | 0.969 | arrepentimiento | 0.038 | 0.064 | 0 |
| olist | rio-100 | km1-acs | 32 | 31 | 0.969 | 31 | 0.969 | arrepentimiento | 0.015 | 0.026 | 0 |
| olist | rio-100 | km1-hgs+cal | 32 | 32 | 1.000 | 29 | 0.906 | arrepentimiento | 0.015 | 0.017 | 0 |
| olist | rio-100 | km8-hgs+cal | 32 | 32 | 1.000 | 31 | 0.969 | arrepentimiento | 0.039 | 0.056 | 0 |
| olist | rio-100 | nn1-hgs+cal | 32 | 32 | 1.000 | 31 | 0.969 | vecino | 0.002 | 0.002 | 0 |
| olist | rio-100 | rc1-acs | 32 | 31 | 0.969 | 31 | 0.969 | arrepentimiento | 0.001 | 0.012 | 0 |
| olist | rio-100 | rc1-hgs+cal | 32 | 32 | 1.000 | 31 | 0.969 | arrepentimiento | 0.001 | 0.004 | 0 |
| olist | rio-100 | rc8-hgs+cal | 32 | 32 | 1.000 | 31 | 0.969 | arrepentimiento | 0.026 | 0.043 | 0 |
| olist | rio-100 | rs8-hgs+cal | 32 | 32 | 1.000 | 31 | 0.969 | aleatoria_pyvrp | 0.024 | 0.045 | 0 |
| olist | rio-500 | cw1-hgs+cal | 32 | 32 | 1.000 | 20 | 0.625 | ahorros | 0.162 | 0.188 | 0 |
| olist | rio-500 | db1-acs | 32 | 27 | 0.844 | 27 | 0.844 | arrepentimiento | 0.013 | 0.260 | 0 |
| olist | rio-500 | db1-hgs+cal | 32 | 32 | 1.000 | 27 | 0.844 | arrepentimiento | 0.012 | 0.054 | 0 |
| olist | rio-500 | db8-hgs+cal | 32 | 32 | 1.000 | 28 | 0.875 | arrepentimiento | 0.384 | 0.587 | 0 |
| olist | rio-500 | km1-acs | 32 | 24 | 0.750 | 24 | 0.750 | desborde | 0.173 | 0.321 | 0 |
| olist | rio-500 | km1-hgs+cal | 32 | 32 | 1.000 | 26 | 0.812 | desborde | 0.077 | 0.110 | 0 |
| olist | rio-500 | km8-hgs+cal | 32 | 32 | 1.000 | 28 | 0.875 | desborde | 0.394 | 0.603 | 0 |
| olist | rio-500 | nn1-hgs+cal | 32 | 32 | 1.000 | 25 | 0.781 | vecino | 0.032 | 0.067 | 0 |
| olist | rio-500 | rc1-acs | 32 | 24 | 0.750 | 24 | 0.750 | desborde | 0.225 | 0.273 | 0 |
| olist | rio-500 | rc1-hgs+cal | 32 | 32 | 1.000 | 23 | 0.719 | desborde | 0.023 | 0.045 | 0 |
| olist | rio-500 | rc8-hgs+cal | 32 | 32 | 1.000 | 28 | 0.875 | desborde | 0.331 | 0.528 | 0 |
| olist | rio-500 | rs8-hgs+cal | 32 | 32 | 1.000 | 29 | 0.906 | aleatoria_pyvrp | 0.406 | 0.565 | 0 |
| olist | sp-100 | cw1-hgs+cal | 128 | 128 | 1.000 | 126 | 0.984 | ahorros | 0.006 | 0.007 | 0 |
| olist | sp-100 | db1-acs | 128 | 126 | 0.984 | 126 | 0.984 | arrepentimiento | 0.003 | 0.014 | 0 |
| olist | sp-100 | db1-hgs+cal | 128 | 128 | 1.000 | 127 | 0.992 | arrepentimiento | 0.003 | 0.005 | 0 |
| olist | sp-100 | db8-hgs+cal | 128 | 128 | 1.000 | 128 | 1.000 | arrepentimiento | 0.039 | 0.051 | 0 |
| olist | sp-100 | km1-acs | 128 | 126 | 0.984 | 126 | 0.984 | arrepentimiento | 0.015 | 0.025 | 0 |
| olist | sp-100 | km1-hgs+cal | 128 | 128 | 1.000 | 126 | 0.984 | arrepentimiento | 0.015 | 0.017 | 0 |
| olist | sp-100 | km8-hgs+cal | 128 | 128 | 1.000 | 127 | 0.992 | arrepentimiento | 0.040 | 0.051 | 0 |
| olist | sp-100 | nn1-hgs+cal | 128 | 128 | 1.000 | 126 | 0.984 | vecino | 0.002 | 0.002 | 0 |
| olist | sp-100 | rc1-acs | 128 | 127 | 0.992 | 127 | 0.992 | arrepentimiento | 0.001 | 0.012 | 0 |
| olist | sp-100 | rc1-hgs+cal | 128 | 128 | 1.000 | 125 | 0.977 | arrepentimiento | 0.001 | 0.003 | 0 |
| olist | sp-100 | rc8-hgs+cal | 128 | 128 | 1.000 | 128 | 1.000 | arrepentimiento | 0.026 | 0.034 | 0 |
| olist | sp-100 | rs8-hgs+cal | 128 | 128 | 1.000 | 127 | 0.992 | aleatoria_pyvrp | 0.023 | 0.035 | 0 |
| olist | sp-500 | cw1-hgs+cal | 128 | 128 | 1.000 | 97 | 0.758 | ahorros | 0.165 | 0.184 | 0 |
| olist | sp-500 | db1-acs | 128 | 106 | 0.828 | 106 | 0.828 | arrepentimiento | 0.012 | 0.247 | 0 |
| olist | sp-500 | db1-hgs+cal | 128 | 128 | 1.000 | 112 | 0.875 | arrepentimiento | 0.011 | 0.047 | 0 |
| olist | sp-500 | db8-hgs+cal | 128 | 128 | 1.000 | 123 | 0.961 | desborde | 0.374 | 0.495 | 0 |
| olist | sp-500 | km1-acs | 128 | 107 | 0.836 | 107 | 0.836 | desborde | 0.280 | 0.302 | 0 |
| olist | sp-500 | km1-hgs+cal | 128 | 128 | 1.000 | 103 | 0.805 | desborde | 0.082 | 0.104 | 0 |
| olist | sp-500 | km8-hgs+cal | 128 | 128 | 1.000 | 120 | 0.938 | desborde | 0.383 | 0.496 | 0 |
| olist | sp-500 | nn1-hgs+cal | 128 | 128 | 1.000 | 112 | 0.875 | vecino | 0.031 | 0.056 | 0 |
| olist | sp-500 | rc1-acs | 128 | 102 | 0.797 | 102 | 0.797 | desborde | 0.224 | 0.244 | 0 |
| olist | sp-500 | rc1-hgs+cal | 128 | 128 | 1.000 | 100 | 0.781 | desborde | 0.026 | 0.039 | 0 |
| olist | sp-500 | rc8-hgs+cal | 128 | 128 | 1.000 | 120 | 0.938 | desborde | 0.319 | 0.453 | 0 |
| olist | sp-500 | rs8-hgs+cal | 128 | 128 | 1.000 | 122 | 0.953 | aleatoria_pyvrp | 0.372 | 0.495 | 0 |

Fidelidad completa de la sección 6.8 (R17): brecha de la mejor semilla factible frente a la referencia de su instancia (mediana, p10 y p90), semillas y semillas factibles por corrida, rondas de reparación por semilla (la distribución está en `inyeccion.csv`), exceso de carga antes y después de reparar y, en DBSCAN, grupos y puntos de ruido.

| banco | estrato | brazo | n_brecha_semilla | brecha_semilla_mediana | brecha_semilla_p10 | brecha_semilla_p90 | semillas_media | semillas_factibles_media | rondas_media | rondas_max | exceso_antes_mediana | exceso_antes_max | exceso_despues_mediana | exceso_despues_max | n_grupos_mediana | n_grupos_min | n_grupos_max | n_ruido_mediana | n_ruido_max |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| cvrplib | X | cw1-hgs | 31 | 7.499 | 2.346 | 9.100 | 1.000 | 0.861 | 0.778 | 3 | 7.500 | 217 | 0.000 | 11 |  |  |  |  |  |
| cvrplib | X | db1-acs | 36 | 14.216 | 4.564 | 37.085 | 1.000 | 1.000 | 0.639 | 2 | 25.000 | 121 | 0.000 | 0 | 17.000 | 5 | 28 | 70.000 | 128 |
| cvrplib | X | db1-hgs | 36 | 13.160 | 5.155 | 37.085 | 1.000 | 1.000 | 0.583 | 1 | 25.000 | 121 | 0.000 | 0 | 17.000 | 5 | 28 | 70.000 | 128 |
| cvrplib | X | db8-hgs | 29 | 5.930 | 3.195 | 8.930 | 8.000 | 4.583 | 1.552 | 3 | 12.000 | 1172 | 0.000 | 215 | 10.000 | 2 | 28 | 64.000 | 235 |
| cvrplib | X | km1-acs | 36 | 12.061 | 4.473 | 34.524 | 1.000 | 1.000 | 0.583 | 1 | 18.500 | 131 | 0.000 | 0 |  |  |  |  |  |
| cvrplib | X | km1-hgs | 34 | 10.894 | 5.470 | 34.606 | 1.000 | 0.944 | 0.694 | 3 | 18.500 | 131 | 0.000 | 2 |  |  |  |  |  |
| cvrplib | X | km1-hgs+cal | 35 | 11.242 | 5.287 | 34.565 | 1.000 | 0.972 | 0.667 | 3 | 18.500 | 131 | 0.000 | 1 |  |  |  |  |  |
| cvrplib | X | km8-hgs | 29 | 5.444 | 3.068 | 8.191 | 8.000 | 4.556 | 1.583 | 3 | 17.000 | 1192 | 0.000 | 1128 |  |  |  |  |  |
| cvrplib | X | km8-hgs+cal | 32 | 5.423 | 1.600 | 7.571 | 8.000 | 6.000 | 1.215 | 3 | 3.000 | 2621 | 0.000 | 2528 |  |  |  |  |  |
| cvrplib | X | nn1-hgs | 35 | 19.179 | 4.460 | 45.003 | 1.000 | 0.972 | 0.306 | 3 | 0.000 | 135 | 0.000 | 1 |  |  |  |  |  |
| cvrplib | X | rc1-acs | 35 | 11.332 | 4.697 | 52.445 | 1.000 | 0.972 | 0.611 | 3 | 14.500 | 202 | 0.000 | 3 |  |  |  |  |  |
| cvrplib | X | rc1-hgs | 35 | 13.029 | 4.773 | 52.445 | 1.000 | 0.972 | 0.611 | 3 | 14.500 | 202 | 0.000 | 2 |  |  |  |  |  |
| cvrplib | X | rc8-hgs | 27 | 6.194 | 3.644 | 8.961 | 8.000 | 4.417 | 1.594 | 3 | 11.000 | 1192 | 0.000 | 215 |  |  |  |  |  |
| cvrplib | X | rs8-hgs | 29 | 6.468 | 3.674 | 11.931 | 8.000 | 4.833 | 1.403 | 3 | 10.000 | 1186 | 0.000 | 1156 |  |  |  |  |  |
| olist | rio-100 | cw1-hgs+cal | 30 | 4.617 | 2.970 | 7.319 | 1.000 | 0.938 | 1.000 | 3 | 43141.500 | 128768 | 0.000 | 127 |  |  |  |  |  |
| olist | rio-100 | db1-acs | 31 | 26.833 | 7.736 | 48.321 | 1.000 | 0.969 | 0.594 | 3 | 0.000 | 42640 | 0.000 | 110 | 6.000 | 3 | 9 | 40.000 | 47 |
| olist | rio-100 | db1-hgs+cal | 31 | 26.833 | 8.682 | 48.321 | 1.000 | 0.969 | 0.562 | 3 | 0.000 | 42640 | 0.000 | 169 | 6.000 | 3 | 9 | 40.000 | 47 |
| olist | rio-100 | db8-hgs+cal | 31 | 3.747 | 2.251 | 7.158 | 8.000 | 7.406 | 0.938 | 3 | 143.000 | 14939 | 0.000 | 646 | 6.000 | 2 | 10 | 38.500 | 72 |
| olist | rio-100 | km1-acs | 31 | 32.733 | 9.337 | 43.196 | 1.000 | 0.969 | 0.469 | 3 | 0.000 | 62760 | 0.000 | 722 |  |  |  |  |  |
| olist | rio-100 | km1-hgs+cal | 29 | 33.934 | 7.837 | 43.254 | 1.000 | 0.906 | 0.531 | 3 | 0.000 | 62760 | 0.000 | 186 |  |  |  |  |  |
| olist | rio-100 | km8-hgs+cal | 31 | 3.691 | 1.975 | 5.930 | 8.000 | 7.438 | 0.949 | 3 | 232.500 | 29420 | 0.000 | 459 |  |  |  |  |  |
| olist | rio-100 | nn1-hgs+cal | 31 | 44.647 | 31.185 | 59.237 | 1.000 | 0.969 | 0.219 | 3 | 0.000 | 21068 | 0.000 | 318 |  |  |  |  |  |
| olist | rio-100 | rc1-acs | 31 | 25.378 | 7.774 | 46.250 | 1.000 | 0.969 | 0.656 | 3 | 0.000 | 62268 | 0.000 | 658 |  |  |  |  |  |
| olist | rio-100 | rc1-hgs+cal | 31 | 25.378 | 7.679 | 46.250 | 1.000 | 0.969 | 0.750 | 3 | 0.000 | 62268 | 0.000 | 215 |  |  |  |  |  |
| olist | rio-100 | rc8-hgs+cal | 31 | 3.068 | 1.868 | 6.253 | 8.000 | 7.406 | 0.906 | 3 | 249.500 | 28101 | 0.000 | 2222 |  |  |  |  |  |
| olist | rio-100 | rs8-hgs+cal | 31 | 3.937 | 2.291 | 7.269 | 8.000 | 7.375 | 0.879 | 3 | 51.000 | 50553 | 0.000 | 50553 |  |  |  |  |  |
| olist | rio-500 | cw1-hgs+cal | 20 | 7.715 | 4.199 | 9.111 | 1.000 | 0.625 | 2.281 | 3 | 277326.500 | 366782 | 0.000 | 1490 |  |  |  |  |  |
| olist | rio-500 | db1-acs | 27 | 41.741 | 17.606 | 62.524 | 1.000 | 0.844 | 1.094 | 3 | 0.000 | 49880 | 0.000 | 501 | 23.500 | 17 | 28 | 212.000 | 226 |
| olist | rio-500 | db1-hgs+cal | 27 | 41.741 | 16.842 | 62.524 | 1.000 | 0.844 | 1.000 | 3 | 0.000 | 49880 | 0.000 | 221 | 23.500 | 17 | 28 | 212.000 | 226 |
| olist | rio-500 | db8-hgs+cal | 28 | 9.630 | 7.039 | 13.942 | 8.000 | 5.719 | 2.168 | 3 | 3050.000 | 39317 | 0.000 | 4832 | 23.000 | 16 | 34 | 199.000 | 318 |
| olist | rio-500 | km1-acs | 24 | 34.493 | 18.920 | 57.621 | 1.000 | 0.750 | 1.125 | 3 | 735.000 | 116526 | 0.000 | 2389 |  |  |  |  |  |
| olist | rio-500 | km1-hgs+cal | 26 | 32.418 | 15.719 | 56.778 | 1.000 | 0.812 | 1.062 | 3 | 735.000 | 116526 | 0.000 | 1757 |  |  |  |  |  |
| olist | rio-500 | km8-hgs+cal | 28 | 9.051 | 6.229 | 15.498 | 8.000 | 5.438 | 2.191 | 3 | 3391.000 | 44682 | 0.000 | 6636 |  |  |  |  |  |
| olist | rio-500 | nn1-hgs+cal | 25 | 43.123 | 21.769 | 64.267 | 1.000 | 0.781 | 0.812 | 3 | 0.000 | 41348 | 0.000 | 608 |  |  |  |  |  |
| olist | rio-500 | rc1-acs | 24 | 19.203 | 10.505 | 54.132 | 1.000 | 0.750 | 1.344 | 3 | 20389.500 | 130682 | 0.000 | 1073 |  |  |  |  |  |
| olist | rio-500 | rc1-hgs+cal | 23 | 20.879 | 9.567 | 54.499 | 1.000 | 0.719 | 1.281 | 3 | 20389.500 | 130682 | 0.000 | 2567 |  |  |  |  |  |
| olist | rio-500 | rc8-hgs+cal | 28 | 7.357 | 5.368 | 11.109 | 8.000 | 5.125 | 2.406 | 3 | 5373.500 | 88681 | 0.000 | 13124 |  |  |  |  |  |
| olist | rio-500 | rs8-hgs+cal | 29 | 13.709 | 9.114 | 17.268 | 8.000 | 5.562 | 2.203 | 3 | 5210.000 | 229797 | 0.000 | 229797 |  |  |  |  |  |
| olist | sp-100 | cw1-hgs+cal | 126 | 4.592 | 2.744 | 6.761 | 1.000 | 0.984 | 0.750 | 3 | 13548.500 | 115490 | 0.000 | 758 |  |  |  |  |  |
| olist | sp-100 | db1-acs | 126 | 36.922 | 11.864 | 47.805 | 1.000 | 0.984 | 0.305 | 3 | 0.000 | 55988 | 0.000 | 9 | 5.000 | 1 | 8 | 36.000 | 46 |
| olist | sp-100 | db1-hgs+cal | 127 | 36.888 | 10.723 | 47.800 | 1.000 | 0.992 | 0.234 | 3 | 0.000 | 55988 | 0.000 | 3 | 5.000 | 1 | 8 | 36.000 | 46 |
| olist | sp-100 | db8-hgs+cal | 128 | 3.434 | 1.943 | 5.890 | 8.000 | 7.766 | 0.815 | 3 | 147.000 | 30678 | 0.000 | 767 | 4.000 | 1 | 11 | 34.000 | 78 |
| olist | sp-100 | km1-acs | 126 | 30.669 | 8.466 | 43.420 | 1.000 | 0.984 | 0.258 | 3 | 0.000 | 64184 | 0.000 | 21 |  |  |  |  |  |
| olist | sp-100 | km1-hgs+cal | 126 | 30.669 | 9.882 | 43.420 | 1.000 | 0.984 | 0.273 | 3 | 0.000 | 64184 | 0.000 | 72 |  |  |  |  |  |
| olist | sp-100 | km8-hgs+cal | 127 | 3.161 | 1.856 | 5.566 | 8.000 | 7.672 | 0.825 | 3 | 125.000 | 34881 | 0.000 | 3000 |  |  |  |  |  |
| olist | sp-100 | nn1-hgs+cal | 126 | 45.321 | 27.446 | 61.621 | 1.000 | 0.984 | 0.109 | 3 | 0.000 | 40000 | 0.000 | 85 |  |  |  |  |  |
| olist | sp-100 | rc1-acs | 127 | 30.555 | 6.677 | 45.161 | 1.000 | 0.992 | 0.391 | 3 | 0.000 | 75279 | 0.000 | 16 |  |  |  |  |  |
| olist | sp-100 | rc1-hgs+cal | 125 | 30.719 | 6.047 | 45.196 | 1.000 | 0.977 | 0.414 | 3 | 0.000 | 75279 | 0.000 | 25 |  |  |  |  |  |
| olist | sp-100 | rc8-hgs+cal | 128 | 3.211 | 1.730 | 5.112 | 8.000 | 7.727 | 0.820 | 3 | 171.000 | 31452 | 0.000 | 28692 |  |  |  |  |  |
| olist | sp-100 | rs8-hgs+cal | 127 | 3.778 | 2.117 | 6.784 | 8.000 | 7.734 | 0.718 | 3 | 22.500 | 20401 | 0.000 | 755 |  |  |  |  |  |
| olist | sp-500 | cw1-hgs+cal | 97 | 6.113 | 4.058 | 8.752 | 1.000 | 0.758 | 2.094 | 3 | 196931.500 | 425608 | 0.000 | 4753 |  |  |  |  |  |
| olist | sp-500 | db1-acs | 106 | 43.205 | 14.892 | 54.434 | 1.000 | 0.828 | 1.031 | 3 | 0.000 | 110889 | 0.000 | 3492 | 27.000 | 17 | 36 | 182.500 | 210 |
| olist | sp-500 | db1-hgs+cal | 112 | 42.468 | 14.428 | 54.320 | 1.000 | 0.875 | 1.016 | 3 | 0.000 | 110889 | 0.000 | 1073 | 27.000 | 17 | 36 | 182.500 | 210 |
| olist | sp-500 | db8-hgs+cal | 123 | 9.425 | 7.257 | 11.809 | 8.000 | 5.773 | 2.292 | 3 | 3661.000 | 61852 | 0.000 | 16424 | 23.000 | 8 | 40 | 169.500 | 355 |
| olist | sp-500 | km1-acs | 107 | 19.906 | 12.534 | 46.269 | 1.000 | 0.836 | 1.219 | 3 | 11414.500 | 153478 | 0.000 | 534 |  |  |  |  |  |
| olist | sp-500 | km1-hgs+cal | 103 | 22.916 | 13.012 | 46.469 | 1.000 | 0.805 | 1.258 | 3 | 11414.500 | 153478 | 0.000 | 769 |  |  |  |  |  |
| olist | sp-500 | km8-hgs+cal | 120 | 8.940 | 7.018 | 11.189 | 8.000 | 5.656 | 2.334 | 3 | 3995.000 | 57552 | 0.000 | 6525 |  |  |  |  |  |
| olist | sp-500 | nn1-hgs+cal | 112 | 48.189 | 21.119 | 60.162 | 1.000 | 0.875 | 0.547 | 3 | 0.000 | 35790 | 0.000 | 4290 |  |  |  |  |  |
| olist | sp-500 | rc1-acs | 102 | 17.718 | 10.585 | 45.759 | 1.000 | 0.797 | 1.555 | 3 | 42108.500 | 165039 | 0.000 | 834 |  |  |  |  |  |
| olist | sp-500 | rc1-hgs+cal | 100 | 17.535 | 11.808 | 45.797 | 1.000 | 0.781 | 1.594 | 3 | 42108.500 | 165039 | 0.000 | 2079 |  |  |  |  |  |
| olist | sp-500 | rc8-hgs+cal | 120 | 7.941 | 6.113 | 10.550 | 8.000 | 5.414 | 2.380 | 3 | 6191.000 | 66122 | 0.000 | 20057 |  |  |  |  |  |
| olist | sp-500 | rs8-hgs+cal | 122 | 13.008 | 9.575 | 16.261 | 8.000 | 6.047 | 2.188 | 3 | 2842.000 | 234942 | 0.000 | 7280 |  |  |  |  |  |

CVRPLIB por instancia (el estrato X junta las 12; así no se esconde X-n120-k6):

| banco | instancia | brazo | n | tasa_semilla_factible | mediana_segundos_semillas | brecha_semilla_mediana | semillas_factibles_media | rondas_media | exceso_antes_max | exceso_despues_max |
|---|---|---|---|---|---|---|---|---|---|---|
| cvrplib | X-n120-k6 | cw1-hgs | 3 | 1.000 | 0.004 | 9.068 | 1.000 | 0.000 | 0 | 0 |
| cvrplib | X-n120-k6 | db1-acs | 3 | 1.000 | 0.003 | 27.303 | 1.000 | 0.000 | 0 | 0 |
| cvrplib | X-n120-k6 | db1-hgs | 3 | 1.000 | 0.003 | 27.303 | 1.000 | 0.000 | 0 | 0 |
| cvrplib | X-n120-k6 | db8-hgs | 3 | 1.000 | 0.058 | 4.373 | 1.000 | 2.750 | 77 | 77 |
| cvrplib | X-n120-k6 | km1-acs | 3 | 1.000 | 0.012 | 25.105 | 1.000 | 0.000 | 0 | 0 |
| cvrplib | X-n120-k6 | km1-hgs | 3 | 1.000 | 0.011 | 25.105 | 1.000 | 0.000 | 0 | 0 |
| cvrplib | X-n120-k6 | km1-hgs+cal | 3 | 1.000 | 0.011 | 25.105 | 1.000 | 0.000 | 0 | 0 |
| cvrplib | X-n120-k6 | km8-hgs | 3 | 0.667 | 0.058 | 7.107 | 1.667 | 2.583 | 77 | 77 |
| cvrplib | X-n120-k6 | km8-hgs+cal | 3 | 1.000 | 0.029 | 2.760 | 8.000 | 0.000 | 0 | 0 |
| cvrplib | X-n120-k6 | nn1-hgs | 3 | 1.000 | 0.002 | 19.179 | 1.000 | 0.000 | 0 | 0 |
| cvrplib | X-n120-k6 | rc1-acs | 3 | 1.000 | 0.001 | 29.463 | 1.000 | 0.000 | 0 | 0 |
| cvrplib | X-n120-k6 | rc1-hgs | 3 | 1.000 | 0.001 | 29.463 | 1.000 | 0.000 | 0 | 0 |
| cvrplib | X-n120-k6 | rc8-hgs | 3 | 0.667 | 0.051 | 5.753 | 0.667 | 2.833 | 77 | 77 |
| cvrplib | X-n120-k6 | rs8-hgs | 3 | 1.000 | 0.045 | 5.018 | 1.667 | 2.583 | 77 | 77 |
| cvrplib | X-n125-k30 | cw1-hgs | 3 | 0.667 | 0.007 | 2.683 | 0.667 | 1.667 | 195 | 1 |
| cvrplib | X-n125-k30 | db1-acs | 3 | 1.000 | 0.020 | 3.830 | 1.000 | 1.667 | 121 | 0 |
| cvrplib | X-n125-k30 | db1-hgs | 3 | 1.000 | 0.007 | 4.307 | 1.000 | 1.000 | 121 | 0 |
| cvrplib | X-n125-k30 | db8-hgs | 3 | 1.000 | 0.086 | 2.535 | 6.000 | 1.750 | 63 | 26 |
| cvrplib | X-n125-k30 | km1-acs | 3 | 1.000 | 0.052 | 4.879 | 1.000 | 1.000 | 106 | 0 |
| cvrplib | X-n125-k30 | km1-hgs | 3 | 1.000 | 0.037 | 6.149 | 1.000 | 1.000 | 106 | 0 |
| cvrplib | X-n125-k30 | km1-hgs+cal | 3 | 1.000 | 0.038 | 4.282 | 1.000 | 1.333 | 106 | 0 |
| cvrplib | X-n125-k30 | km8-hgs | 3 | 1.000 | 0.093 | 2.566 | 5.000 | 1.917 | 78 | 29 |
| cvrplib | X-n125-k30 | km8-hgs+cal | 3 | 1.000 | 0.124 | 2.532 | 3.667 | 2.458 | 2621 | 2528 |
| cvrplib | X-n125-k30 | nn1-hgs | 3 | 1.000 | 0.006 | 5.684 | 1.000 | 1.000 | 135 | 0 |
| cvrplib | X-n125-k30 | rc1-acs | 3 | 0.667 | 0.019 | 4.004 | 0.667 | 1.667 | 202 | 3 |
| cvrplib | X-n125-k30 | rc1-hgs | 3 | 0.667 | 0.005 | 4.850 | 0.667 | 1.667 | 202 | 2 |
| cvrplib | X-n125-k30 | rc8-hgs | 3 | 1.000 | 0.064 | 3.038 | 5.333 | 1.958 | 69 | 5 |
| cvrplib | X-n125-k30 | rs8-hgs | 3 | 1.000 | 0.084 | 3.327 | 4.000 | 2.083 | 651 | 11 |
| cvrplib | X-n134-k13 | cw1-hgs | 3 | 1.000 | 0.008 | 3.866 | 1.000 | 1.000 | 217 | 0 |
| cvrplib | X-n134-k13 | db1-acs | 3 | 1.000 | 0.021 | 6.926 | 1.000 | 1.000 | 53 | 0 |
| cvrplib | X-n134-k13 | db1-hgs | 3 | 1.000 | 0.006 | 7.924 | 1.000 | 1.000 | 53 | 0 |
| cvrplib | X-n134-k13 | db8-hgs | 3 | 1.000 | 0.050 | 5.112 | 8.000 | 0.000 | 0 | 0 |
| cvrplib | X-n134-k13 | km1-acs | 3 | 1.000 | 0.036 | 12.056 | 1.000 | 1.000 | 102 | 0 |
| cvrplib | X-n134-k13 | km1-hgs | 3 | 1.000 | 0.022 | 9.463 | 1.000 | 1.000 | 102 | 0 |
| cvrplib | X-n134-k13 | km1-hgs+cal | 3 | 1.000 | 0.022 | 9.143 | 1.000 | 1.000 | 102 | 0 |
| cvrplib | X-n134-k13 | km8-hgs | 3 | 1.000 | 0.052 | 5.405 | 8.000 | 0.000 | 0 | 0 |
| cvrplib | X-n134-k13 | km8-hgs+cal | 3 | 1.000 | 0.062 | 5.460 | 7.667 | 1.083 | 14 | 10 |
| cvrplib | X-n134-k13 | nn1-hgs | 3 | 1.000 | 0.003 | 51.392 | 1.000 | 0.000 | 0 | 0 |
| cvrplib | X-n134-k13 | rc1-acs | 3 | 1.000 | 0.019 | 10.004 | 1.000 | 1.000 | 35 | 0 |
| cvrplib | X-n134-k13 | rc1-hgs | 3 | 1.000 | 0.004 | 11.048 | 1.000 | 1.000 | 35 | 0 |
| cvrplib | X-n134-k13 | rc8-hgs | 3 | 1.000 | 0.035 | 5.359 | 8.000 | 0.125 | 10 | 0 |
| cvrplib | X-n134-k13 | rs8-hgs | 3 | 1.000 | 0.036 | 6.468 | 8.000 | 0.042 | 1 | 0 |
| cvrplib | X-n181-k23 | cw1-hgs | 3 | 1.000 | 0.008 | 3.434 | 1.000 | 0.000 | 0 | 0 |
| cvrplib | X-n181-k23 | db1-acs | 3 | 1.000 | 0.004 | 24.667 | 1.000 | 0.000 | 0 | 0 |
| cvrplib | X-n181-k23 | db1-hgs | 3 | 1.000 | 0.004 | 24.667 | 1.000 | 0.000 | 0 | 0 |
| cvrplib | X-n181-k23 | db8-hgs | 3 | 0.000 | 0.078 |  | 0.000 | 3.000 | 172 | 172 |
| cvrplib | X-n181-k23 | km1-acs | 3 | 1.000 | 0.029 | 18.300 | 1.000 | 0.000 | 0 | 0 |
| cvrplib | X-n181-k23 | km1-hgs | 3 | 1.000 | 0.029 | 18.300 | 1.000 | 0.000 | 0 | 0 |
| cvrplib | X-n181-k23 | km1-hgs+cal | 3 | 1.000 | 0.028 | 18.300 | 1.000 | 0.000 | 0 | 0 |
| cvrplib | X-n181-k23 | km8-hgs | 3 | 0.000 | 0.093 |  | 0.000 | 3.000 | 172 | 172 |
| cvrplib | X-n181-k23 | km8-hgs+cal | 3 | 1.000 | 0.061 | 1.474 | 7.667 | 0.125 | 1 | 1 |
| cvrplib | X-n181-k23 | nn1-hgs | 3 | 1.000 | 0.005 | 8.405 | 1.000 | 0.000 | 0 | 0 |
| cvrplib | X-n181-k23 | rc1-acs | 3 | 1.000 | 0.002 | 27.666 | 1.000 | 0.000 | 0 | 0 |
| cvrplib | X-n181-k23 | rc1-hgs | 3 | 1.000 | 0.001 | 27.666 | 1.000 | 0.000 | 0 | 0 |
| cvrplib | X-n181-k23 | rc8-hgs | 3 | 0.000 | 0.063 |  | 0.000 | 3.000 | 172 | 172 |
| cvrplib | X-n181-k23 | rs8-hgs | 3 | 0.000 | 0.062 |  | 0.000 | 3.000 | 172 | 172 |
| cvrplib | X-n219-k73 | cw1-hgs | 3 | 1.000 | 0.012 | 0.654 | 1.000 | 0.000 | 0 | 0 |
| cvrplib | X-n219-k73 | db1-acs | 3 | 1.000 | 0.008 | 5.669 | 1.000 | 0.000 | 0 | 0 |
| cvrplib | X-n219-k73 | db1-hgs | 3 | 1.000 | 0.008 | 5.669 | 1.000 | 0.000 | 0 | 0 |
| cvrplib | X-n219-k73 | db8-hgs | 3 | 0.000 | 0.120 |  | 0.000 | 3.000 | 215 | 215 |
| cvrplib | X-n219-k73 | km1-acs | 3 | 1.000 | 0.081 | 5.444 | 1.000 | 0.000 | 0 | 0 |
| cvrplib | X-n219-k73 | km1-hgs | 3 | 1.000 | 0.080 | 5.444 | 1.000 | 0.000 | 0 | 0 |
| cvrplib | X-n219-k73 | km1-hgs+cal | 3 | 1.000 | 0.080 | 5.444 | 1.000 | 0.000 | 0 | 0 |
| cvrplib | X-n219-k73 | km8-hgs | 3 | 0.000 | 0.150 |  | 0.000 | 3.000 | 215 | 215 |
| cvrplib | X-n219-k73 | km8-hgs+cal | 3 | 0.000 | 0.161 |  | 0.000 | 3.000 | 98 | 98 |
| cvrplib | X-n219-k73 | nn1-hgs | 3 | 1.000 | 0.008 | 2.161 | 1.000 | 0.000 | 0 | 0 |
| cvrplib | X-n219-k73 | rc1-acs | 3 | 1.000 | 0.003 | 8.751 | 1.000 | 0.000 | 0 | 0 |
| cvrplib | X-n219-k73 | rc1-hgs | 3 | 1.000 | 0.003 | 8.751 | 1.000 | 0.000 | 0 | 0 |
| cvrplib | X-n219-k73 | rc8-hgs | 3 | 0.000 | 0.081 |  | 0.000 | 3.000 | 215 | 215 |
| cvrplib | X-n219-k73 | rs8-hgs | 3 | 0.000 | 0.069 |  | 0.000 | 3.000 | 215 | 215 |
| cvrplib | X-n242-k48 | cw1-hgs | 3 | 0.667 | 0.019 | 2.982 | 0.667 | 1.667 | 15 | 1 |
| cvrplib | X-n242-k48 | db1-acs | 3 | 1.000 | 0.059 | 4.544 | 1.000 | 1.000 | 21 | 0 |
| cvrplib | X-n242-k48 | db1-hgs | 3 | 1.000 | 0.012 | 4.766 | 1.000 | 1.000 | 21 | 0 |
| cvrplib | X-n242-k48 | db8-hgs | 3 | 0.667 | 0.210 | 4.675 | 0.667 | 2.833 | 1172 | 25 |
| cvrplib | X-n242-k48 | km1-acs | 3 | 1.000 | 0.107 | 3.403 | 1.000 | 1.000 | 29 | 0 |
| cvrplib | X-n242-k48 | km1-hgs | 3 | 0.667 | 0.064 | 3.201 | 0.667 | 1.667 | 29 | 2 |
| cvrplib | X-n242-k48 | km1-hgs+cal | 3 | 0.667 | 0.062 | 4.320 | 0.667 | 1.667 | 29 | 1 |
| cvrplib | X-n242-k48 | km8-hgs | 3 | 1.000 | 0.220 | 3.686 | 1.667 | 2.625 | 1192 | 1128 |
| cvrplib | X-n242-k48 | km8-hgs+cal | 3 | 0.667 | 0.151 | 3.117 | 3.333 | 2.083 | 25 | 13 |
| cvrplib | X-n242-k48 | nn1-hgs | 3 | 1.000 | 0.008 | 15.408 | 1.000 | 0.000 | 0 | 0 |
| cvrplib | X-n242-k48 | rc1-acs | 3 | 1.000 | 0.055 | 4.416 | 1.000 | 1.000 | 16 | 0 |
| cvrplib | X-n242-k48 | rc1-hgs | 3 | 1.000 | 0.008 | 4.070 | 1.000 | 1.000 | 16 | 0 |
| cvrplib | X-n242-k48 | rc8-hgs | 3 | 0.333 | 0.182 | 3.106 | 0.333 | 2.917 | 1192 | 28 |
| cvrplib | X-n242-k48 | rs8-hgs | 3 | 0.667 | 0.166 | 3.933 | 1.000 | 2.875 | 1186 | 1156 |
| cvrplib | X-n261-k13 | cw1-hgs | 3 | 1.000 | 0.018 | 7.806 | 1.000 | 0.000 | 0 | 0 |
| cvrplib | X-n261-k13 | db1-acs | 3 | 1.000 | 0.005 | 37.085 | 1.000 | 0.000 | 0 | 0 |
| cvrplib | X-n261-k13 | db1-hgs | 3 | 1.000 | 0.004 | 37.085 | 1.000 | 0.000 | 0 | 0 |
| cvrplib | X-n261-k13 | db8-hgs | 3 | 1.000 | 0.076 | 6.872 | 8.000 | 0.083 | 4 | 0 |
| cvrplib | X-n261-k13 | km1-acs | 3 | 1.000 | 0.021 | 34.728 | 1.000 | 0.000 | 0 | 0 |
| cvrplib | X-n261-k13 | km1-hgs | 3 | 1.000 | 0.021 | 34.728 | 1.000 | 0.000 | 0 | 0 |
| cvrplib | X-n261-k13 | km1-hgs+cal | 3 | 1.000 | 0.021 | 34.728 | 1.000 | 0.000 | 0 | 0 |
| cvrplib | X-n261-k13 | km8-hgs | 3 | 1.000 | 0.075 | 6.269 | 8.000 | 0.167 | 4 | 0 |
| cvrplib | X-n261-k13 | km8-hgs+cal | 3 | 1.000 | 0.077 | 6.168 | 8.000 | 0.250 | 6 | 0 |
| cvrplib | X-n261-k13 | nn1-hgs | 3 | 1.000 | 0.009 | 43.377 | 1.000 | 0.000 | 0 | 0 |
| cvrplib | X-n261-k13 | rc1-acs | 3 | 1.000 | 0.002 | 52.587 | 1.000 | 0.000 | 0 | 0 |
| cvrplib | X-n261-k13 | rc1-hgs | 3 | 1.000 | 0.002 | 52.587 | 1.000 | 0.000 | 0 | 0 |
| cvrplib | X-n261-k13 | rc8-hgs | 3 | 1.000 | 0.060 | 6.650 | 8.000 | 0.042 | 1 | 0 |
| cvrplib | X-n261-k13 | rs8-hgs | 3 | 1.000 | 0.070 | 8.604 | 8.000 | 0.000 | 0 | 0 |
| cvrplib | X-n280-k17 | cw1-hgs | 3 | 1.000 | 0.021 | 8.387 | 1.000 | 0.000 | 0 | 0 |
| cvrplib | X-n280-k17 | db1-acs | 3 | 1.000 | 0.071 | 14.670 | 1.000 | 1.000 | 100 | 0 |
| cvrplib | X-n280-k17 | db1-hgs | 3 | 1.000 | 0.012 | 13.470 | 1.000 | 1.000 | 100 | 0 |
| cvrplib | X-n280-k17 | db8-hgs | 3 | 1.000 | 0.132 | 8.629 | 3.667 | 2.083 | 30 | 27 |
| cvrplib | X-n280-k17 | km1-acs | 3 | 1.000 | 0.094 | 11.548 | 1.000 | 1.000 | 100 | 0 |
| cvrplib | X-n280-k17 | km1-hgs | 3 | 1.000 | 0.034 | 9.975 | 1.000 | 1.000 | 100 | 0 |
| cvrplib | X-n280-k17 | km1-hgs+cal | 3 | 1.000 | 0.034 | 10.190 | 1.000 | 1.000 | 100 | 0 |
| cvrplib | X-n280-k17 | km8-hgs | 3 | 1.000 | 0.153 | 7.190 | 5.000 | 1.833 | 58 | 26 |
| cvrplib | X-n280-k17 | km8-hgs+cal | 3 | 1.000 | 0.108 | 7.483 | 5.667 | 0.958 | 18 | 18 |
| cvrplib | X-n280-k17 | nn1-hgs | 3 | 1.000 | 0.010 | 32.782 | 1.000 | 0.000 | 0 | 0 |
| cvrplib | X-n280-k17 | rc1-acs | 3 | 1.000 | 0.069 | 11.026 | 1.000 | 0.667 | 18 | 0 |
| cvrplib | X-n280-k17 | rc1-hgs | 3 | 1.000 | 0.009 | 12.533 | 1.000 | 0.667 | 18 | 0 |
| cvrplib | X-n280-k17 | rc8-hgs | 3 | 1.000 | 0.110 | 7.062 | 4.333 | 1.917 | 35 | 27 |
| cvrplib | X-n280-k17 | rs8-hgs | 3 | 1.000 | 0.104 | 8.098 | 8.000 | 0.000 | 0 | 0 |
| cvrplib | X-n303-k21 | cw1-hgs | 3 | 1.000 | 0.024 | 9.100 | 1.000 | 0.000 | 0 | 0 |
| cvrplib | X-n303-k21 | db1-acs | 3 | 1.000 | 0.005 | 41.286 | 1.000 | 0.000 | 0 | 0 |
| cvrplib | X-n303-k21 | db1-hgs | 3 | 1.000 | 0.005 | 41.286 | 1.000 | 0.000 | 0 | 0 |
| cvrplib | X-n303-k21 | db8-hgs | 3 | 1.000 | 0.111 | 5.493 | 8.000 | 0.000 | 0 | 0 |
| cvrplib | X-n303-k21 | km1-acs | 3 | 1.000 | 0.030 | 37.187 | 1.000 | 0.000 | 0 | 0 |
| cvrplib | X-n303-k21 | km1-hgs | 3 | 1.000 | 0.031 | 37.187 | 1.000 | 0.000 | 0 | 0 |
| cvrplib | X-n303-k21 | km1-hgs+cal | 3 | 1.000 | 0.030 | 37.187 | 1.000 | 0.000 | 0 | 0 |
| cvrplib | X-n303-k21 | km8-hgs | 3 | 1.000 | 0.104 | 5.075 | 8.000 | 0.042 | 1 | 0 |
| cvrplib | X-n303-k21 | km8-hgs+cal | 3 | 1.000 | 0.115 | 5.475 | 8.000 | 0.333 | 4 | 0 |
| cvrplib | X-n303-k21 | nn1-hgs | 3 | 1.000 | 0.011 | 43.996 | 1.000 | 0.000 | 0 | 0 |
| cvrplib | X-n303-k21 | rc1-acs | 3 | 1.000 | 0.003 | 52.231 | 1.000 | 0.000 | 0 | 0 |
| cvrplib | X-n303-k21 | rc1-hgs | 3 | 1.000 | 0.002 | 52.231 | 1.000 | 0.000 | 0 | 0 |
| cvrplib | X-n303-k21 | rc8-hgs | 3 | 1.000 | 0.086 | 5.631 | 8.000 | 0.000 | 0 | 0 |
| cvrplib | X-n303-k21 | rs8-hgs | 3 | 1.000 | 0.105 | 5.530 | 8.000 | 0.000 | 0 | 0 |
| cvrplib | X-n322-k28 | cw1-hgs | 3 | 1.000 | 0.031 | 7.257 | 1.000 | 1.000 | 162 | 0 |
| cvrplib | X-n322-k28 | db1-acs | 3 | 1.000 | 0.097 | 12.177 | 1.000 | 1.000 | 115 | 0 |
| cvrplib | X-n322-k28 | db1-hgs | 3 | 1.000 | 0.015 | 10.920 | 1.000 | 1.000 | 115 | 0 |
| cvrplib | X-n322-k28 | db8-hgs | 3 | 1.000 | 0.123 | 6.757 | 8.000 | 0.375 | 3 | 0 |
| cvrplib | X-n322-k28 | km1-acs | 3 | 1.000 | 0.132 | 7.897 | 1.000 | 1.000 | 116 | 0 |
| cvrplib | X-n322-k28 | km1-hgs | 3 | 1.000 | 0.046 | 9.063 | 1.000 | 1.000 | 116 | 0 |
| cvrplib | X-n322-k28 | km1-hgs+cal | 3 | 1.000 | 0.047 | 10.002 | 1.000 | 1.000 | 116 | 0 |
| cvrplib | X-n322-k28 | km8-hgs | 3 | 1.000 | 0.131 | 6.151 | 8.000 | 0.542 | 10 | 0 |
| cvrplib | X-n322-k28 | km8-hgs+cal | 3 | 1.000 | 0.156 | 5.554 | 8.000 | 1.083 | 32 | 0 |
| cvrplib | X-n322-k28 | nn1-hgs | 3 | 1.000 | 0.022 | 13.414 | 1.000 | 1.000 | 90 | 0 |
| cvrplib | X-n322-k28 | rc1-acs | 3 | 1.000 | 0.096 | 10.093 | 1.000 | 1.000 | 130 | 0 |
| cvrplib | X-n322-k28 | rc1-hgs | 3 | 1.000 | 0.014 | 12.027 | 1.000 | 1.000 | 130 | 0 |
| cvrplib | X-n322-k28 | rc8-hgs | 3 | 1.000 | 0.112 | 7.793 | 8.000 | 0.333 | 1 | 0 |
| cvrplib | X-n322-k28 | rs8-hgs | 3 | 1.000 | 0.148 | 11.735 | 8.000 | 0.333 | 1 | 0 |
| cvrplib | X-n344-k43 | cw1-hgs | 3 | 0.000 | 0.049 |  | 0.000 | 3.000 | 51 | 11 |
| cvrplib | X-n344-k43 | db1-acs | 3 | 1.000 | 0.113 | 10.240 | 1.000 | 1.000 | 29 | 0 |
| cvrplib | X-n344-k43 | db1-hgs | 3 | 1.000 | 0.019 | 8.970 | 1.000 | 1.000 | 29 | 0 |
| cvrplib | X-n344-k43 | db8-hgs | 3 | 1.000 | 0.282 | 3.926 | 3.667 | 2.375 | 71 | 20 |
| cvrplib | X-n344-k43 | km1-acs | 3 | 1.000 | 0.157 | 9.084 | 1.000 | 1.000 | 23 | 0 |
| cvrplib | X-n344-k43 | km1-hgs | 3 | 0.667 | 0.065 | 9.319 | 0.667 | 1.667 | 23 | 1 |
| cvrplib | X-n344-k43 | km1-hgs+cal | 3 | 1.000 | 0.068 | 9.529 | 1.000 | 1.000 | 23 | 0 |
| cvrplib | X-n344-k43 | km8-hgs | 3 | 1.000 | 0.281 | 5.444 | 1.333 | 2.750 | 94 | 34 |
| cvrplib | X-n344-k43 | km8-hgs+cal | 3 | 1.000 | 0.204 | 6.093 | 4.667 | 1.667 | 14 | 6 |
| cvrplib | X-n344-k43 | nn1-hgs | 3 | 0.667 | 0.031 | 9.168 | 0.667 | 1.667 | 29 | 1 |
| cvrplib | X-n344-k43 | rc1-acs | 3 | 1.000 | 0.110 | 9.648 | 1.000 | 1.000 | 23 | 0 |
| cvrplib | X-n344-k43 | rc1-hgs | 3 | 1.000 | 0.017 | 9.444 | 1.000 | 1.000 | 23 | 0 |
| cvrplib | X-n344-k43 | rc8-hgs | 3 | 1.000 | 0.241 | 4.523 | 2.333 | 2.542 | 107 | 28 |
| cvrplib | X-n344-k43 | rs8-hgs | 3 | 1.000 | 0.255 | 4.818 | 3.333 | 2.375 | 136 | 20 |
| cvrplib | X-n351-k40 | cw1-hgs | 3 | 1.000 | 0.040 | 9.669 | 1.000 | 1.000 | 198 | 0 |
| cvrplib | X-n351-k40 | db1-acs | 3 | 1.000 | 0.119 | 15.377 | 1.000 | 1.000 | 49 | 0 |
| cvrplib | X-n351-k40 | db1-hgs | 3 | 1.000 | 0.023 | 17.416 | 1.000 | 1.000 | 49 | 0 |
| cvrplib | X-n351-k40 | db8-hgs | 3 | 1.000 | 0.194 | 11.226 | 8.000 | 0.375 | 3 | 0 |
| cvrplib | X-n351-k40 | km1-acs | 3 | 1.000 | 0.166 | 13.994 | 1.000 | 1.000 | 131 | 0 |
| cvrplib | X-n351-k40 | km1-hgs | 3 | 1.000 | 0.064 | 15.307 | 1.000 | 1.000 | 131 | 0 |
| cvrplib | X-n351-k40 | km1-hgs+cal | 3 | 1.000 | 0.066 | 15.520 | 1.000 | 1.000 | 131 | 0 |
| cvrplib | X-n351-k40 | km8-hgs | 3 | 1.000 | 0.200 | 11.241 | 8.000 | 0.542 | 3 | 0 |
| cvrplib | X-n351-k40 | km8-hgs+cal | 3 | 1.000 | 0.268 | 7.688 | 7.333 | 1.542 | 35 | 3 |
| cvrplib | X-n351-k40 | nn1-hgs | 3 | 1.000 | 0.015 | 45.003 | 1.000 | 0.000 | 0 | 0 |
| cvrplib | X-n351-k40 | rc1-acs | 3 | 1.000 | 0.120 | 19.760 | 1.000 | 1.000 | 150 | 0 |
| cvrplib | X-n351-k40 | rc1-hgs | 3 | 1.000 | 0.026 | 17.385 | 1.000 | 1.000 | 150 | 0 |
| cvrplib | X-n351-k40 | rc8-hgs | 3 | 1.000 | 0.176 | 11.705 | 8.000 | 0.458 | 7 | 0 |
| cvrplib | X-n351-k40 | rs8-hgs | 3 | 1.000 | 0.235 | 12.875 | 8.000 | 0.542 | 6 | 0 |

## 4. Contrastes secundarios (descriptivos, sin ajuste de familia)

| banco | metrica | decision | contrastes |
|---|---|---|---|
| cvrplib | PI | descriptivo | 64 |
| cvrplib | TTT | descriptivo | 64 |
| cvrplib | gap | inconcluso | 77 |
| cvrplib | gap | mejora | 2 |
| cvrplib | gap | no superioridad | 6 |
| cvrplib | gap | sin efecto práctico | 1 |
| olist | PI | descriptivo | 216 |
| olist | TTT | descriptivo | 216 |
| olist | gap | empeora | 2 |
| olist | gap | inconcluso | 88 |
| olist | gap | mejora | 34 |
| olist | gap | sin efecto práctico | 152 |

### H2 (frontera de tiempo, CVRPLIB: no superioridad con la cola inferior del TOST)

| banco | estrato | t | tratamiento | control | n | hl | ic_hl_lo | ic_hl_hi | p_wilcoxon | p_tost_inf | p_tost | decision | robusta |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| cvrplib | X | 8.000 | km1-hgs | hgs | 12 | -0.045 | -0.122 | 0.070 | 0.5195 | 0.0647 | 0.0647 | inconcluso | False |
| cvrplib | X | 8.000 | km1-hgs | rc1-hgs | 12 | 0.080 | 0.013 | 0.165 | 0.0244 | 0.0002 | 0.3667 | no superioridad | True |
| cvrplib | X | 8.000 | db1-hgs | hgs | 12 | -0.098 | -0.306 | -0.006 | 0.0425 | 0.4849 | 0.4849 | inconcluso | True |
| cvrplib | X | 8.000 | db1-hgs | rc1-hgs | 12 | 0.009 | -0.168 | 0.086 | 0.9097 | 0.1167 | 0.1167 | inconcluso | True |
| cvrplib | X | 8.000 | rc1-hgs | hgs | 12 | -0.110 | -0.217 | -0.018 | 0.0420 | 0.6333 | 0.6333 | inconcluso | True |
| cvrplib | X | 8.000 | km8-hgs | hgs | 12 | -0.122 | -0.264 | -0.018 | 0.0322 | 0.6890 | 0.6890 | inconcluso | True |
| cvrplib | X | 8.000 | km8-hgs | rc8-hgs | 12 | -0.048 | -0.217 | -0.005 | 0.0640 | 0.2119 | 0.2119 | inconcluso | True |
| cvrplib | X | 8.000 | km8-hgs | rs8-hgs | 12 | -0.044 | -0.105 | 0.085 | 0.4238 | 0.0461 | 0.0461 | no superioridad | False |
| cvrplib | X | 8.000 | db8-hgs | hgs | 12 | -0.066 | -0.193 | 0.046 | 0.2334 | 0.2847 | 0.2847 | inconcluso | True |
| cvrplib | X | 8.000 | db8-hgs | rc8-hgs | 12 | -0.026 | -0.118 | 0.101 | 0.6221 | 0.0549 | 0.0549 | inconcluso | False |
| cvrplib | X | 8.000 | db8-hgs | rs8-hgs | 12 | 0.018 | -0.062 | 0.205 | 0.7334 | 0.0061 | 0.2119 | no superioridad | True |
| cvrplib | X | 8.000 | rc8-hgs | hgs | 12 | -0.092 | -0.187 | 0.065 | 0.1763 | 0.4548 | 0.4548 | inconcluso | True |
| cvrplib | X | 8.000 | rc8-hgs | rs8-hgs | 12 | -0.011 | -0.065 | 0.294 | 0.7910 | 0.0105 | 0.3110 | no superioridad | True |
| cvrplib | X | 8.000 | nn1-hgs | hgs | 12 | -0.083 | -0.199 | 0.019 | 0.2334 | 0.4250 | 0.4250 | inconcluso | True |
| cvrplib | X | 8.000 | nn1-hgs | rc1-hgs | 12 | 0.034 | -0.048 | 0.115 | 0.5186 | 0.0134 | 0.0757 | no superioridad | True |
| cvrplib | X | 8.000 | cw1-hgs | hgs | 12 | -0.088 | -0.298 | 0.032 | 0.2061 | 0.4849 | 0.4849 | inconcluso | True |
| cvrplib | X | 8.000 | cw1-hgs | rc1-hgs | 12 | -0.007 | -0.167 | 0.115 | 0.9658 | 0.1506 | 0.1506 | inconcluso | True |
| cvrplib | X | 8.000 | rs8-hgs | hgs | 12 | -0.104 | -0.234 | -0.033 | 0.0049 | 0.5452 | 0.5452 | inconcluso | True |
| cvrplib | X | 8.000 | km1-hgs+cal | hgs+cal | 12 | 0.006 | -0.109 | 0.105 | 0.9697 | 0.0647 | 0.0647 | inconcluso | False |
| cvrplib | X | 8.000 | km8-hgs+cal | hgs+cal | 12 | 0.017 | -0.089 | 0.120 | 0.7910 | 0.0386 | 0.0881 | no superioridad | True |

### H3 (dosis)

| banco | estrato | t | tratamiento | control | n | hl | ic_hl_lo | ic_hl_hi | p_wilcoxon | p_tost_inf | p_tost | decision | robusta |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| cvrplib | X | 2.000 | km8-hgs | km1-hgs | 12 | -0.111 | -0.280 | 26.769 | 0.3804 | 0.5750 | 0.5750 | inconcluso | True |
| cvrplib | X | 2.000 | db8-hgs | db1-hgs | 12 | 0.228 | -0.070 | 26.022 | 0.1763 | 0.0320 | 0.7881 | inconcluso | False |
| cvrplib | X | 2.000 | rc8-hgs | rc1-hgs | 12 | 0.094 | -0.078 | 16.665 | 0.5693 | 0.0261 | 0.5151 | inconcluso | True |
| cvrplib | X | 2.000 | km8-hgs+cal | km1-hgs+cal | 12 | -0.019 | -0.252 | 0.360 | 0.9097 | 0.1902 | 0.2349 | inconcluso | True |
| cvrplib | X | 8.000 | km8-hgs | km1-hgs | 12 | -0.127 | -0.240 | -0.006 | 0.0830 | 0.6614 | 0.6614 | inconcluso | True |
| cvrplib | X | 8.000 | db8-hgs | db1-hgs | 12 | 0.063 | -0.075 | 0.279 | 0.5693 | 0.0320 | 0.3955 | inconcluso | True |
| cvrplib | X | 8.000 | rc8-hgs | rc1-hgs | 12 | 0.016 | -0.076 | 0.245 | 0.7910 | 0.0320 | 0.2119 | inconcluso | True |
| cvrplib | X | 8.000 | km8-hgs+cal | km1-hgs+cal | 12 | 0.008 | -0.035 | 0.081 | 0.7646 | 0.0081 | 0.0171 | sin efecto práctico | True |
| olist | rio-100 | 1.000 | km8-hgs+cal | km1-hgs+cal | 32 | 0.060 | -0.050 | 0.184 | 0.3082 | 0.0000 | 0.0000 | sin efecto práctico | True |
| olist | rio-100 | 1.000 | db8-hgs+cal | db1-hgs+cal | 32 | 0.000 | -0.110 | 0.116 | 1.0000 | 0.0000 | 0.0000 | sin efecto práctico | True |
| olist | rio-100 | 1.000 | rc8-hgs+cal | rc1-hgs+cal | 32 | 0.034 | -0.059 | 0.147 | 0.5028 | 0.0000 | 0.0000 | sin efecto práctico | True |
| olist | rio-100 | 6.000 | km8-hgs+cal | km1-hgs+cal | 32 | 0.001 | -0.012 | 0.060 | 0.3146 | 0.0000 | 0.0000 | sin efecto práctico | True |
| olist | rio-100 | 6.000 | db8-hgs+cal | db1-hgs+cal | 32 | -0.000 | -0.040 | 0.036 | 0.7086 | 0.0000 | 0.0000 | sin efecto práctico | True |
| olist | rio-100 | 6.000 | rc8-hgs+cal | rc1-hgs+cal | 32 | 0.033 | 0.000 | 0.110 | 0.0142 | 0.0000 | 0.0000 | sin efecto práctico | True |
| olist | rio-500 | 1.000 | km8-hgs+cal | km1-hgs+cal | 32 | -5.442 | -14.571 | -2.107 | 0.0000 | 0.9996 | 0.9996 | mejora | True |
| olist | rio-500 | 1.000 | db8-hgs+cal | db1-hgs+cal | 32 | -2.430 | -7.105 | -1.159 | 0.0003 | 0.9979 | 0.9979 | mejora | True |
| olist | rio-500 | 1.000 | rc8-hgs+cal | rc1-hgs+cal | 32 | -3.740 | -25.294 | -2.325 | 0.0000 | 1.0000 | 1.0000 | mejora | True |
| olist | rio-500 | 6.000 | km8-hgs+cal | km1-hgs+cal | 32 | -0.186 | -1.213 | 0.282 | 0.3502 | 0.2106 | 0.2106 | inconcluso | True |
| olist | rio-500 | 6.000 | db8-hgs+cal | db1-hgs+cal | 32 | -0.150 | -2.021 | 0.346 | 0.4932 | 0.2161 | 0.2161 | inconcluso | True |
| olist | rio-500 | 6.000 | rc8-hgs+cal | rc1-hgs+cal | 32 | -0.595 | -1.713 | -0.183 | 0.0092 | 0.6033 | 0.6033 | inconcluso | True |
| olist | sp-100 | 1.000 | km8-hgs+cal | km1-hgs+cal | 128 | 0.025 | -0.018 | 0.073 | 0.2476 | 0.0000 | 0.0000 | sin efecto práctico | True |
| olist | sp-100 | 1.000 | db8-hgs+cal | db1-hgs+cal | 128 | 0.029 | -0.023 | 0.089 | 0.2725 | 0.0000 | 0.0000 | sin efecto práctico | True |
| olist | sp-100 | 1.000 | rc8-hgs+cal | rc1-hgs+cal | 128 | 0.003 | -0.041 | 0.057 | 0.8271 | 0.0000 | 0.0000 | sin efecto práctico | True |
| olist | sp-100 | 6.000 | km8-hgs+cal | km1-hgs+cal | 128 | 0.000 | 0.000 | 0.014 | 0.2962 | 0.0000 | 0.0000 | sin efecto práctico | True |
| olist | sp-100 | 6.000 | db8-hgs+cal | db1-hgs+cal | 128 | 0.000 | -0.010 | 0.000 | 0.3710 | 0.0000 | 0.0000 | sin efecto práctico | True |
| olist | sp-100 | 6.000 | rc8-hgs+cal | rc1-hgs+cal | 128 | 0.000 | 0.000 | 0.027 | 0.0512 | 0.0000 | 0.0000 | sin efecto práctico | True |
| olist | sp-500 | 1.000 | km8-hgs+cal | km1-hgs+cal | 128 | -4.982 | -6.491 | -4.030 | 0.0000 | 1.0000 | 1.0000 | mejora | True |
| olist | sp-500 | 1.000 | db8-hgs+cal | db1-hgs+cal | 128 | -3.810 | -4.880 | -2.870 | 0.0000 | 1.0000 | 1.0000 | mejora | True |
| olist | sp-500 | 1.000 | rc8-hgs+cal | rc1-hgs+cal | 128 | -4.126 | -5.070 | -3.325 | 0.0000 | 1.0000 | 1.0000 | mejora | True |
| olist | sp-500 | 6.000 | km8-hgs+cal | km1-hgs+cal | 128 | -0.330 | -0.696 | -0.008 | 0.0352 | 0.1824 | 0.1824 | inconcluso | True |
| olist | sp-500 | 6.000 | db8-hgs+cal | db1-hgs+cal | 128 | -0.244 | -0.594 | 0.032 | 0.0803 | 0.0563 | 0.0563 | inconcluso | False |
| olist | sp-500 | 6.000 | rc8-hgs+cal | rc1-hgs+cal | 128 | -0.371 | -0.762 | -0.091 | 0.0074 | 0.2191 | 0.2191 | inconcluso | False |

### H4 (penalización calibrada)

| banco | estrato | t | tratamiento | control | n | hl | ic_hl_lo | ic_hl_hi | p_wilcoxon | p_tost_inf | p_tost | decision | robusta |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| cvrplib | X | 2.000 | hgs+cal | hgs | 12 | -0.493 | -1.341 | -0.024 | 0.0640 | 0.9243 | 0.9243 | inconcluso | False |
| cvrplib | X | 2.000 | km1-hgs+cal | km1-hgs | 12 | -0.785 | -2.163 | -0.321 | 0.0122 | 0.9919 | 0.9919 | mejora | True |
| cvrplib | X | 2.000 | km8-hgs+cal | km8-hgs | 12 | -0.621 | -19.118 | -0.030 | 0.0522 | 0.9353 | 0.9353 | inconcluso | True |
| cvrplib | X | 8.000 | hgs+cal | hgs | 12 | -0.130 | -0.517 | -0.022 | 0.0210 | 0.6614 | 0.6614 | inconcluso | True |
| cvrplib | X | 8.000 | km1-hgs+cal | km1-hgs | 12 | -0.110 | -0.381 | -0.029 | 0.0098 | 0.5750 | 0.5750 | inconcluso | True |
| cvrplib | X | 8.000 | km8-hgs+cal | km8-hgs | 12 | 0.003 | -0.343 | 0.128 | 1.0000 | 0.2119 | 0.2119 | inconcluso | True |
| olist | rio-100 | 1.000 | hgs+cal | hgs | 32 | -0.065 | -0.176 | 0.032 | 0.2214 | 0.0000 | 0.0000 | sin efecto práctico | True |
| olist | rio-100 | 6.000 | hgs+cal | hgs | 32 | -0.002 | -0.055 | 0.000 | 0.0714 | 0.0000 | 0.0000 | sin efecto práctico | True |
| olist | rio-500 | 1.000 | hgs+cal | hgs | 32 | 0.000 | -1.274 | 1.166 | 0.9218 | 0.1428 | 0.1697 | inconcluso | True |
| olist | rio-500 | 6.000 | hgs+cal | hgs | 32 | 0.000 | -0.534 | 1.313 | 0.9529 | 0.0426 | 0.1050 | inconcluso | True |
| olist | sp-100 | 1.000 | hgs+cal | hgs | 128 | 0.004 | -0.027 | 0.051 | 0.6632 | 0.0000 | 0.0000 | sin efecto práctico | True |
| olist | sp-100 | 6.000 | hgs+cal | hgs | 128 | 0.000 | 0.000 | 0.000 | 0.8590 | 0.0000 | 0.0000 | sin efecto práctico | True |
| olist | sp-500 | 1.000 | hgs+cal | hgs | 128 | 0.031 | -0.402 | 0.717 | 0.6658 | 0.0182 | 0.1009 | inconcluso | True |
| olist | sp-500 | 6.000 | hgs+cal | hgs | 128 | -0.259 | -0.469 | -0.044 | 0.0078 | 0.0131 | 0.0131 | sin efecto práctico | True |

### H5 (metaheurística: ACS)

| banco | estrato | t | tratamiento | control | n | hl | ic_hl_lo | ic_hl_hi | p_wilcoxon | p_tost_inf | p_tost | decision | robusta |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| cvrplib | X | 2.000 | km1-acs | acs | 12 | -0.473 | -44.638 | 0.455 | 0.4697 | 0.7651 | 0.7651 | inconcluso | True |
| cvrplib | X | 2.000 | km1-acs | rc1-acs | 12 | -0.220 | -1.189 | 0.357 | 0.5186 | 0.6614 | 0.6614 | inconcluso | True |
| cvrplib | X | 2.000 | db1-acs | acs | 12 | -0.057 | -43.298 | 0.273 | 0.8501 | 0.4849 | 0.4849 | inconcluso | True |
| cvrplib | X | 2.000 | db1-acs | rc1-acs | 12 | -0.104 | -0.394 | 0.237 | 0.5186 | 0.5151 | 0.5151 | inconcluso | True |
| cvrplib | X | 2.000 | rc1-acs | acs | 12 | 0.098 | -45.496 | 0.601 | 0.9097 | 0.3667 | 0.5151 | inconcluso | True |
| cvrplib | X | 8.000 | km1-acs | acs | 12 | -0.364 | -44.744 | 0.131 | 0.1294 | 0.9119 | 0.9119 | inconcluso | True |
| cvrplib | X | 8.000 | km1-acs | rc1-acs | 12 | -0.128 | -0.640 | 0.214 | 0.5186 | 0.5750 | 0.5750 | inconcluso | True |
| cvrplib | X | 8.000 | db1-acs | acs | 12 | -0.289 | -44.750 | 0.241 | 0.3394 | 0.6890 | 0.6890 | inconcluso | True |
| cvrplib | X | 8.000 | db1-acs | rc1-acs | 12 | -0.007 | -0.196 | 0.222 | 1.0000 | 0.1331 | 0.1902 | inconcluso | True |
| cvrplib | X | 8.000 | rc1-acs | acs | 12 | -0.174 | -44.682 | 0.261 | 0.5186 | 0.6890 | 0.6890 | inconcluso | True |
| olist | rio-100 | 1.000 | km1-acs | acs | 32 | -0.306 | -0.800 | 0.038 | 0.1023 | 0.1655 | 0.1655 | inconcluso | False |
| olist | rio-100 | 1.000 | km1-acs | rc1-acs | 32 | -0.204 | -0.728 | 0.162 | 0.3777 | 0.1193 | 0.1193 | inconcluso | False |
| olist | rio-100 | 1.000 | db1-acs | acs | 32 | -0.198 | -0.608 | 0.211 | 0.3082 | 0.0858 | 0.0858 | inconcluso | True |
| olist | rio-100 | 1.000 | db1-acs | rc1-acs | 32 | 0.048 | -0.390 | 0.446 | 0.8092 | 0.0078 | 0.0197 | sin efecto práctico | False |
| olist | rio-100 | 1.000 | rc1-acs | acs | 32 | -0.063 | -0.383 | 0.372 | 0.7063 | 0.0059 | 0.0092 | sin efecto práctico | False |
| olist | rio-100 | 6.000 | km1-acs | acs | 32 | -0.163 | -0.545 | 0.090 | 0.1757 | 0.0402 | 0.0402 | sin efecto práctico | False |
| olist | rio-100 | 6.000 | km1-acs | rc1-acs | 32 | 0.011 | -0.270 | 0.394 | 0.9001 | 0.0004 | 0.0092 | sin efecto práctico | True |
| olist | rio-100 | 6.000 | db1-acs | acs | 32 | -0.311 | -0.695 | 0.022 | 0.0727 | 0.1475 | 0.1475 | inconcluso | True |
| olist | rio-100 | 6.000 | db1-acs | rc1-acs | 32 | -0.081 | -0.302 | 0.194 | 0.5168 | 0.0005 | 0.0017 | sin efecto práctico | True |
| olist | rio-100 | 6.000 | rc1-acs | acs | 32 | -0.225 | -0.575 | 0.093 | 0.1821 | 0.0532 | 0.0532 | inconcluso | False |
| olist | rio-500 | 1.000 | km1-acs | acs | 32 | 0.623 | -0.510 | 1.897 | 0.2799 | 0.0281 | 0.6389 | inconcluso | False |
| olist | rio-500 | 1.000 | km1-acs | rc1-acs | 32 | 0.518 | -1.044 | 2.096 | 0.4996 | 0.0831 | 0.5075 | inconcluso | True |
| olist | rio-500 | 1.000 | db1-acs | acs | 32 | 0.517 | -0.913 | 2.120 | 0.4133 | 0.0480 | 0.5075 | inconcluso | False |
| olist | rio-500 | 1.000 | db1-acs | rc1-acs | 32 | 0.791 | -0.272 | 1.982 | 0.1775 | 0.0165 | 0.7315 | inconcluso | True |
| olist | rio-500 | 1.000 | rc1-acs | acs | 32 | 0.102 | -0.940 | 1.164 | 0.7712 | 0.0859 | 0.3066 | inconcluso | False |
| olist | rio-500 | 6.000 | km1-acs | acs | 32 | 0.113 | -0.374 | 0.636 | 0.6840 | 0.0129 | 0.0720 | inconcluso | True |
| olist | rio-500 | 6.000 | km1-acs | rc1-acs | 32 | 0.394 | -0.337 | 1.164 | 0.2792 | 0.0143 | 0.4039 | inconcluso | True |
| olist | rio-500 | 6.000 | db1-acs | acs | 32 | -0.106 | -1.139 | 0.631 | 0.6964 | 0.1896 | 0.1896 | inconcluso | True |
| olist | rio-500 | 6.000 | db1-acs | rc1-acs | 32 | 0.286 | -0.664 | 0.989 | 0.5460 | 0.0426 | 0.2503 | inconcluso | True |
| olist | rio-500 | 6.000 | rc1-acs | acs | 32 | -0.255 | -0.725 | 0.033 | 0.2292 | 0.1843 | 0.1843 | inconcluso | True |
| olist | sp-100 | 1.000 | km1-acs | acs | 128 | -0.063 | -0.272 | 0.143 | 0.5747 | 0.0000 | 0.0000 | sin efecto práctico | False |
| olist | sp-100 | 1.000 | km1-acs | rc1-acs | 128 | 0.050 | -0.186 | 0.272 | 0.6617 | 0.0000 | 0.0001 | sin efecto práctico | False |
| olist | sp-100 | 1.000 | db1-acs | acs | 128 | -0.107 | -0.328 | 0.112 | 0.3298 | 0.0003 | 0.0003 | sin efecto práctico | False |
| olist | sp-100 | 1.000 | db1-acs | rc1-acs | 128 | 0.008 | -0.184 | 0.242 | 0.9271 | 0.0000 | 0.0001 | sin efecto práctico | False |
| olist | sp-100 | 1.000 | rc1-acs | acs | 128 | -0.150 | -0.393 | 0.080 | 0.1822 | 0.0026 | 0.0026 | sin efecto práctico | False |
| olist | sp-100 | 6.000 | rc1-acs | acs | 128 | -0.095 | -0.232 | 0.030 | 0.1383 | 0.0000 | 0.0000 | sin efecto práctico | True |
| olist | sp-500 | 1.000 | km1-acs | acs | 128 | -0.534 | -1.262 | 0.041 | 0.0852 | 0.5190 | 0.5190 | inconcluso | False |
| olist | sp-500 | 1.000 | km1-acs | rc1-acs | 128 | -0.006 | -0.792 | 0.562 | 0.8043 | 0.0891 | 0.0891 | inconcluso | False |
| olist | sp-500 | 1.000 | db1-acs | acs | 128 | 0.075 | -0.645 | 0.823 | 0.8242 | 0.0501 | 0.1277 | inconcluso | False |
| olist | sp-500 | 1.000 | db1-acs | rc1-acs | 128 | 0.683 | 0.000 | 1.477 | 0.0710 | 0.0013 | 0.7013 | inconcluso | True |
| olist | sp-500 | 1.000 | rc1-acs | acs | 128 | -0.117 | -0.803 | 0.257 | 0.3632 | 0.0894 | 0.0894 | inconcluso | False |
| olist | sp-500 | 6.000 | km1-acs | acs | 128 | -0.095 | -0.490 | 0.197 | 0.3897 | 0.0227 | 0.0227 | sin efecto práctico | True |
| olist | sp-500 | 6.000 | km1-acs | rc1-acs | 128 | 0.034 | -0.404 | 0.387 | 0.9933 | 0.0064 | 0.0064 | sin efecto práctico | True |
| olist | sp-500 | 6.000 | db1-acs | acs | 128 | 0.475 | 0.146 | 0.848 | 0.0042 | 0.0000 | 0.4583 | inconcluso | True |
| olist | sp-500 | 6.000 | db1-acs | rc1-acs | 128 | 0.483 | 0.091 | 0.913 | 0.0127 | 0.0000 | 0.4697 | inconcluso | True |
| olist | sp-500 | 6.000 | rc1-acs | acs | 128 | -0.011 | -0.304 | 0.257 | 0.7754 | 0.0014 | 0.0014 | sin efecto práctico | True |

### Semilla frente a HGS-tiempo

| banco | estrato | t | tratamiento | control | n | hl | ic_hl_lo | ic_hl_hi | p_wilcoxon | p_tost_inf | p_tost | decision | robusta |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| cvrplib | X | 2.000 | km1-hgs | tiempo[km1-hgs] | 12 | -0.081 | -17.285 | 0.042 | 0.3013 | 0.4250 | 0.4250 | inconcluso | True |
| cvrplib | X | 2.000 | db1-hgs | tiempo[db1-hgs] | 12 | -0.294 | -6.821 | 0.111 | 0.1099 | 0.8303 | 0.8303 | inconcluso | True |
| cvrplib | X | 2.000 | rc1-hgs | tiempo[rc1-hgs] | 12 | -0.234 | -6.723 | 0.037 | 0.1294 | 0.8098 | 0.8098 | inconcluso | True |
| cvrplib | X | 2.000 | km8-hgs | tiempo[km8-hgs] | 12 | -0.340 | -0.889 | 0.071 | 0.1099 | 0.8669 | 0.8669 | inconcluso | True |
| cvrplib | X | 2.000 | db8-hgs | tiempo[db8-hgs] | 12 | -0.052 | -0.320 | 0.194 | 0.7646 | 0.3667 | 0.3667 | inconcluso | True |
| cvrplib | X | 2.000 | rc8-hgs | tiempo[rc8-hgs] | 12 | -0.211 | -0.433 | 0.132 | 0.2783 | 0.6045 | 0.6045 | inconcluso | True |
| cvrplib | X | 2.000 | nn1-hgs | tiempo[nn1-hgs] | 12 | -0.177 | -8.791 | 0.190 | 0.5693 | 0.6333 | 0.6333 | inconcluso | True |
| cvrplib | X | 2.000 | cw1-hgs | tiempo[cw1-hgs] | 12 | -0.314 | -9.418 | -0.074 | 0.0522 | 0.9243 | 0.9243 | inconcluso | True |
| cvrplib | X | 2.000 | rs8-hgs | tiempo[rs8-hgs] | 12 | -0.412 | -0.632 | -0.164 | 0.0068 | 0.9829 | 0.9829 | mejora | False |
| cvrplib | X | 2.000 | km1-hgs+cal | tiempo[km1-hgs+cal] | 12 | -0.052 | -0.462 | 0.089 | 0.5186 | 0.3955 | 0.3955 | inconcluso | True |
| cvrplib | X | 2.000 | km8-hgs+cal | tiempo[km8-hgs+cal] | 12 | -0.161 | -0.400 | 0.164 | 0.3804 | 0.6890 | 0.6890 | inconcluso | True |
| cvrplib | X | 8.000 | km1-hgs | tiempo[km1-hgs] | 12 | -0.052 | -0.138 | 0.063 | 0.3652 | 0.1331 | 0.1331 | inconcluso | True |
| cvrplib | X | 8.000 | db1-hgs | tiempo[db1-hgs] | 12 | -0.098 | -0.278 | -0.006 | 0.0425 | 0.4849 | 0.4849 | inconcluso | True |
| cvrplib | X | 8.000 | rc1-hgs | tiempo[rc1-hgs] | 12 | -0.110 | -0.220 | -0.016 | 0.0420 | 0.6333 | 0.6333 | inconcluso | True |
| cvrplib | X | 8.000 | km8-hgs | tiempo[km8-hgs] | 12 | -0.150 | -0.304 | -0.031 | 0.0244 | 0.7651 | 0.7651 | inconcluso | True |
| cvrplib | X | 8.000 | db8-hgs | tiempo[db8-hgs] | 12 | -0.081 | -0.218 | 0.016 | 0.1514 | 0.3667 | 0.3667 | inconcluso | True |
| cvrplib | X | 8.000 | rc8-hgs | tiempo[rc8-hgs] | 12 | -0.117 | -0.217 | 0.065 | 0.1514 | 0.6045 | 0.6045 | inconcluso | True |
| cvrplib | X | 8.000 | nn1-hgs | tiempo[nn1-hgs] | 12 | -0.084 | -0.202 | 0.017 | 0.2036 | 0.4250 | 0.4250 | inconcluso | True |
| cvrplib | X | 8.000 | cw1-hgs | tiempo[cw1-hgs] | 12 | -0.089 | -0.298 | 0.030 | 0.2061 | 0.4849 | 0.4849 | inconcluso | True |
| cvrplib | X | 8.000 | rs8-hgs | tiempo[rs8-hgs] | 12 | -0.114 | -0.268 | -0.050 | 0.0024 | 0.6333 | 0.6333 | inconcluso | True |
| cvrplib | X | 8.000 | km1-hgs+cal | tiempo[km1-hgs+cal] | 12 | 0.004 | -0.112 | 0.101 | 0.9697 | 0.0647 | 0.0647 | inconcluso | True |
| cvrplib | X | 8.000 | km8-hgs+cal | tiempo[km8-hgs+cal] | 12 | -0.014 | -0.110 | 0.093 | 0.7910 | 0.0549 | 0.0549 | inconcluso | False |
| olist | rio-100 | 1.000 | km1-hgs+cal | tiempo[km1-hgs+cal] | 32 | -0.072 | -0.218 | 0.041 | 0.3357 | 0.0000 | 0.0000 | sin efecto práctico | True |
| olist | rio-100 | 1.000 | db1-hgs+cal | tiempo[db1-hgs+cal] | 32 | 0.050 | -0.060 | 0.159 | 0.4047 | 0.0000 | 0.0000 | sin efecto práctico | True |
| olist | rio-100 | 1.000 | rc1-hgs+cal | tiempo[rc1-hgs+cal] | 32 | 0.005 | -0.115 | 0.119 | 0.8779 | 0.0000 | 0.0000 | sin efecto práctico | True |
| olist | rio-100 | 1.000 | km8-hgs+cal | tiempo[km8-hgs+cal] | 32 | 0.030 | -0.136 | 0.164 | 0.5425 | 0.0001 | 0.0001 | sin efecto práctico | True |
| olist | rio-100 | 1.000 | db8-hgs+cal | tiempo[db8-hgs+cal] | 32 | 0.025 | -0.094 | 0.146 | 0.5425 | 0.0000 | 0.0000 | sin efecto práctico | True |
| olist | rio-100 | 1.000 | rc8-hgs+cal | tiempo[rc8-hgs+cal] | 32 | 0.032 | -0.095 | 0.181 | 0.6391 | 0.0000 | 0.0000 | sin efecto práctico | True |
| olist | rio-100 | 1.000 | nn1-hgs+cal | tiempo[nn1-hgs+cal] | 32 | 0.006 | -0.098 | 0.083 | 0.8815 | 0.0000 | 0.0000 | sin efecto práctico | True |
| olist | rio-100 | 1.000 | cw1-hgs+cal | tiempo[cw1-hgs+cal] | 32 | -0.014 | -0.174 | 0.107 | 0.7655 | 0.0000 | 0.0000 | sin efecto práctico | True |
| olist | rio-100 | 1.000 | rs8-hgs+cal | tiempo[rs8-hgs+cal] | 32 | 0.000 | -0.082 | 0.106 | 0.9491 | 0.0000 | 0.0000 | sin efecto práctico | True |
| olist | rio-100 | 6.000 | km1-hgs+cal | tiempo[km1-hgs+cal] | 32 | 0.000 | -0.000 | 0.047 | 0.3225 | 0.0000 | 0.0000 | sin efecto práctico | True |
| olist | rio-100 | 6.000 | db1-hgs+cal | tiempo[db1-hgs+cal] | 32 | 0.004 | 0.000 | 0.051 | 0.0361 | 0.0000 | 0.0000 | sin efecto práctico | True |
| olist | rio-100 | 6.000 | rc1-hgs+cal | tiempo[rc1-hgs+cal] | 32 | 0.000 | -0.000 | 0.030 | 0.6685 | 0.0000 | 0.0000 | sin efecto práctico | True |
| olist | rio-100 | 6.000 | km8-hgs+cal | tiempo[km8-hgs+cal] | 32 | 0.009 | 0.000 | 0.072 | 0.0425 | 0.0000 | 0.0000 | sin efecto práctico | True |
| olist | rio-100 | 6.000 | db8-hgs+cal | tiempo[db8-hgs+cal] | 32 | 0.000 | -0.000 | 0.030 | 0.5477 | 0.0000 | 0.0000 | sin efecto práctico | True |
| olist | rio-100 | 6.000 | rc8-hgs+cal | tiempo[rc8-hgs+cal] | 32 | 0.047 | 0.000 | 0.137 | 0.0046 | 0.0000 | 0.0000 | sin efecto práctico | True |
| olist | rio-100 | 6.000 | nn1-hgs+cal | tiempo[nn1-hgs+cal] | 32 | 0.015 | 0.000 | 0.126 | 0.0093 | 0.0000 | 0.0000 | sin efecto práctico | True |
| olist | rio-100 | 6.000 | cw1-hgs+cal | tiempo[cw1-hgs+cal] | 32 | 0.004 | 0.000 | 0.082 | 0.0569 | 0.0000 | 0.0000 | sin efecto práctico | True |
| olist | rio-100 | 6.000 | rs8-hgs+cal | tiempo[rs8-hgs+cal] | 32 | 0.000 | -0.000 | 0.032 | 0.9399 | 0.0000 | 0.0000 | sin efecto práctico | True |
| olist | rio-500 | 1.000 | km1-hgs+cal | tiempo[km1-hgs+cal] | 32 | -1.011 | -4.843 | 0.347 | 0.2370 | 0.7438 | 0.7438 | inconcluso | True |
| olist | rio-500 | 1.000 | db1-hgs+cal | tiempo[db1-hgs+cal] | 32 | -1.558 | -5.686 | 0.402 | 0.1551 | 0.8651 | 0.8651 | inconcluso | True |
| olist | rio-500 | 1.000 | rc1-hgs+cal | tiempo[rc1-hgs+cal] | 32 | -0.858 | -2.503 | 0.008 | 0.1600 | 0.6935 | 0.6935 | inconcluso | True |
| olist | rio-500 | 1.000 | km8-hgs+cal | tiempo[km8-hgs+cal] | 32 | -10.020 | -57.890 | -5.186 | 0.0000 | 1.0000 | 1.0000 | mejora | True |
| olist | rio-500 | 1.000 | db8-hgs+cal | tiempo[db8-hgs+cal] | 32 | -8.226 | -56.739 | -4.400 | 0.0000 | 1.0000 | 1.0000 | mejora | True |
| olist | rio-500 | 1.000 | rc8-hgs+cal | tiempo[rc8-hgs+cal] | 32 | -7.880 | -57.392 | -5.052 | 0.0000 | 1.0000 | 1.0000 | mejora | True |
| olist | rio-500 | 1.000 | nn1-hgs+cal | tiempo[nn1-hgs+cal] | 32 | -0.581 | -2.794 | 1.324 | 0.4742 | 0.5075 | 0.5075 | inconcluso | True |
| olist | rio-500 | 1.000 | cw1-hgs+cal | tiempo[cw1-hgs+cal] | 32 | -4.025 | -7.097 | -1.194 | 0.0015 | 0.9959 | 0.9959 | mejora | False |
| olist | rio-500 | 1.000 | rs8-hgs+cal | tiempo[rs8-hgs+cal] | 32 | -50.767 | -55.704 | -4.158 | 0.0000 | 1.0000 | 1.0000 | mejora | True |
| olist | rio-500 | 6.000 | km1-hgs+cal | tiempo[km1-hgs+cal] | 32 | -0.213 | -1.300 | 0.358 | 0.3865 | 0.2747 | 0.2747 | inconcluso | True |
| olist | rio-500 | 6.000 | db1-hgs+cal | tiempo[db1-hgs+cal] | 32 | -0.195 | -1.090 | 0.637 | 0.5619 | 0.1700 | 0.1700 | inconcluso | True |
| olist | rio-500 | 6.000 | rc1-hgs+cal | tiempo[rc1-hgs+cal] | 32 | 0.043 | -0.439 | 0.426 | 0.9158 | 0.0157 | 0.0157 | sin efecto práctico | False |
| olist | rio-500 | 6.000 | km8-hgs+cal | tiempo[km8-hgs+cal] | 32 | -1.067 | -5.066 | -0.088 | 0.0089 | 0.8651 | 0.8651 | inconcluso | True |
| olist | rio-500 | 6.000 | db8-hgs+cal | tiempo[db8-hgs+cal] | 32 | -0.743 | -4.739 | 0.000 | 0.0337 | 0.7252 | 0.7252 | inconcluso | True |
| olist | rio-500 | 6.000 | rc8-hgs+cal | tiempo[rc8-hgs+cal] | 32 | -1.882 | -50.605 | -0.571 | 0.0003 | 0.9827 | 0.9827 | mejora | False |
| olist | rio-500 | 6.000 | nn1-hgs+cal | tiempo[nn1-hgs+cal] | 32 | 0.072 | -0.416 | 0.797 | 0.6528 | 0.0150 | 0.1653 | inconcluso | True |
| olist | rio-500 | 6.000 | cw1-hgs+cal | tiempo[cw1-hgs+cal] | 32 | -0.307 | -0.981 | 0.134 | 0.1817 | 0.1946 | 0.1946 | inconcluso | True |
| olist | rio-500 | 6.000 | rs8-hgs+cal | tiempo[rs8-hgs+cal] | 32 | -0.638 | -50.101 | 0.235 | 0.1976 | 0.6105 | 0.6105 | inconcluso | True |
| olist | sp-100 | 1.000 | km1-hgs+cal | tiempo[km1-hgs+cal] | 128 | -0.027 | -0.074 | 0.013 | 0.1818 | 0.0000 | 0.0000 | sin efecto práctico | True |
| olist | sp-100 | 1.000 | db1-hgs+cal | tiempo[db1-hgs+cal] | 128 | -0.041 | -0.095 | 0.007 | 0.1099 | 0.0000 | 0.0000 | sin efecto práctico | True |
| olist | sp-100 | 1.000 | rc1-hgs+cal | tiempo[rc1-hgs+cal] | 128 | -0.029 | -0.082 | 0.018 | 0.2316 | 0.0000 | 0.0000 | sin efecto práctico | True |
| olist | sp-100 | 1.000 | km8-hgs+cal | tiempo[km8-hgs+cal] | 128 | -0.024 | -0.085 | 0.028 | 0.3784 | 0.0000 | 0.0000 | sin efecto práctico | True |
| olist | sp-100 | 1.000 | db8-hgs+cal | tiempo[db8-hgs+cal] | 128 | -0.006 | -0.070 | 0.055 | 0.8351 | 0.0000 | 0.0000 | sin efecto práctico | True |
| olist | sp-100 | 1.000 | rc8-hgs+cal | tiempo[rc8-hgs+cal] | 128 | -0.001 | -0.050 | 0.047 | 0.9523 | 0.0000 | 0.0000 | sin efecto práctico | True |
| olist | sp-100 | 1.000 | nn1-hgs+cal | tiempo[nn1-hgs+cal] | 128 | -0.012 | -0.067 | 0.040 | 0.5978 | 0.0000 | 0.0000 | sin efecto práctico | True |
| olist | sp-100 | 1.000 | cw1-hgs+cal | tiempo[cw1-hgs+cal] | 128 | -0.010 | -0.070 | 0.034 | 0.5914 | 0.0000 | 0.0000 | sin efecto práctico | True |
| olist | sp-100 | 1.000 | rs8-hgs+cal | tiempo[rs8-hgs+cal] | 128 | -0.018 | -0.079 | 0.039 | 0.5190 | 0.0000 | 0.0000 | sin efecto práctico | True |
| olist | sp-100 | 6.000 | km1-hgs+cal | tiempo[km1-hgs+cal] | 128 | 0.000 | 0.000 | 0.000 | 0.5585 | 0.0000 | 0.0000 | sin efecto práctico | True |
| olist | sp-100 | 6.000 | db1-hgs+cal | tiempo[db1-hgs+cal] | 128 | 0.000 | 0.000 | 0.013 | 0.0955 | 0.0000 | 0.0000 | sin efecto práctico | True |
| olist | sp-100 | 6.000 | rc1-hgs+cal | tiempo[rc1-hgs+cal] | 128 | 0.000 | -0.000 | 0.000 | 0.6450 | 0.0000 | 0.0000 | sin efecto práctico | True |
| olist | sp-100 | 6.000 | km8-hgs+cal | tiempo[km8-hgs+cal] | 128 | 0.000 | 0.000 | 0.000 | 0.4976 | 0.0000 | 0.0000 | sin efecto práctico | True |
| olist | sp-100 | 6.000 | db8-hgs+cal | tiempo[db8-hgs+cal] | 128 | 0.000 | -0.000 | 0.004 | 0.6260 | 0.0000 | 0.0000 | sin efecto práctico | True |
| olist | sp-100 | 6.000 | rc8-hgs+cal | tiempo[rc8-hgs+cal] | 128 | 0.002 | 0.000 | 0.026 | 0.0189 | 0.0000 | 0.0000 | sin efecto práctico | True |
| olist | sp-100 | 6.000 | nn1-hgs+cal | tiempo[nn1-hgs+cal] | 128 | 0.000 | -0.003 | 0.000 | 0.6495 | 0.0000 | 0.0000 | sin efecto práctico | True |
| olist | sp-100 | 6.000 | cw1-hgs+cal | tiempo[cw1-hgs+cal] | 128 | 0.000 | -0.003 | 0.000 | 0.7919 | 0.0000 | 0.0000 | sin efecto práctico | True |
| olist | sp-100 | 6.000 | rs8-hgs+cal | tiempo[rs8-hgs+cal] | 128 | 0.000 | -0.000 | 0.000 | 0.8952 | 0.0000 | 0.0000 | sin efecto práctico | True |
| olist | sp-500 | 1.000 | km1-hgs+cal | tiempo[km1-hgs+cal] | 128 | -0.358 | -1.361 | 0.410 | 0.3042 | 0.3562 | 0.3562 | inconcluso | False |
| olist | sp-500 | 1.000 | db1-hgs+cal | tiempo[db1-hgs+cal] | 128 | -1.286 | -2.456 | -0.386 | 0.0020 | 0.9458 | 0.9458 | inconcluso | False |
| olist | sp-500 | 1.000 | rc1-hgs+cal | tiempo[rc1-hgs+cal] | 128 | -0.823 | -1.701 | -0.147 | 0.0061 | 0.8508 | 0.8508 | inconcluso | False |
| olist | sp-500 | 1.000 | km8-hgs+cal | tiempo[km8-hgs+cal] | 128 | -56.637 | -58.621 | -6.723 | 0.0000 | 1.0000 | 1.0000 | mejora | True |
| olist | sp-500 | 1.000 | db8-hgs+cal | tiempo[db8-hgs+cal] | 128 | -57.283 | -58.921 | -7.139 | 0.0000 | 1.0000 | 1.0000 | mejora | True |
| olist | sp-500 | 1.000 | rc8-hgs+cal | tiempo[rc8-hgs+cal] | 128 | -11.431 | -58.851 | -6.516 | 0.0000 | 1.0000 | 1.0000 | mejora | True |
| olist | sp-500 | 1.000 | nn1-hgs+cal | tiempo[nn1-hgs+cal] | 128 | -1.381 | -2.900 | -0.425 | 0.0021 | 0.9649 | 0.9649 | inconcluso | False |
| olist | sp-500 | 1.000 | cw1-hgs+cal | tiempo[cw1-hgs+cal] | 128 | -5.703 | -7.152 | -4.494 | 0.0000 | 1.0000 | 1.0000 | mejora | True |
| olist | sp-500 | 1.000 | rs8-hgs+cal | tiempo[rs8-hgs+cal] | 128 | -54.942 | -56.577 | -4.834 | 0.0000 | 1.0000 | 1.0000 | mejora | True |
| olist | sp-500 | 6.000 | km1-hgs+cal | tiempo[km1-hgs+cal] | 128 | 0.148 | -0.104 | 0.420 | 0.2908 | 0.0000 | 0.0045 | sin efecto práctico | True |
| olist | sp-500 | 6.000 | db1-hgs+cal | tiempo[db1-hgs+cal] | 128 | 0.155 | -0.060 | 0.392 | 0.1988 | 0.0000 | 0.0018 | sin efecto práctico | True |
| olist | sp-500 | 6.000 | rc1-hgs+cal | tiempo[rc1-hgs+cal] | 128 | 0.093 | -0.169 | 0.398 | 0.4626 | 0.0000 | 0.0053 | sin efecto práctico | True |
| olist | sp-500 | 6.000 | km8-hgs+cal | tiempo[km8-hgs+cal] | 128 | -0.282 | -0.708 | 0.035 | 0.0737 | 0.1298 | 0.1298 | inconcluso | True |
| olist | sp-500 | 6.000 | db8-hgs+cal | tiempo[db8-hgs+cal] | 128 | -0.169 | -0.640 | 0.177 | 0.3188 | 0.0614 | 0.0614 | inconcluso | True |
| olist | sp-500 | 6.000 | rc8-hgs+cal | tiempo[rc8-hgs+cal] | 128 | -0.333 | -0.731 | -0.018 | 0.0371 | 0.1713 | 0.1713 | inconcluso | True |
| olist | sp-500 | 6.000 | nn1-hgs+cal | tiempo[nn1-hgs+cal] | 128 | 0.037 | -0.236 | 0.318 | 0.8002 | 0.0003 | 0.0013 | sin efecto práctico | True |
| olist | sp-500 | 6.000 | cw1-hgs+cal | tiempo[cw1-hgs+cal] | 128 | -0.699 | -0.984 | -0.464 | 0.0000 | 0.9497 | 0.9497 | inconcluso | True |
| olist | sp-500 | 6.000 | rs8-hgs+cal | tiempo[rs8-hgs+cal] | 128 | 0.013 | -0.362 | 0.324 | 0.9318 | 0.0038 | 0.0038 | sin efecto práctico | True |

### Control RS8 (8 soluciones aleatorias mejoradas; descriptivo, sin ajuste)

RS8 toma las 8 últimas de las 25 soluciones aleatorias que PyVRP genera en la misma corrida y les aplica la misma mejora y la misma reparación que a KM8, DB8 y RC8, en sus mismas posiciones (revisión 3.4). Sus contrastes son secundarios: no entran en la familia primaria y no cambian m. Llevan el rótulo H1 (H2 en CVRPLIB a 8 s o más), con el mismo margen y las mismas etiquetas. Lectura: la regla del registro a de la revisión 3.4 (sección 13 del protocolo, con lo agregado en el registro c9). Frente al RS8 de su nivel, con "mejora", la semilla espacial de KM8 o DB8 aporta al menos δ sobre partir de 8 soluciones aleatorias mejoradas; con "empeora", rinde al menos δ peor que ellas; con "sin efecto práctico", la diferencia queda dentro de ±δ; con "inconcluso", no se puede afirmar ni descartar una diferencia de δ. HGS-RC8 frente a HGS-RS8 mide una partición por centros al azar, con el mismo constructor, frente a esas 8 soluciones, y se lee junto con KM8 o DB8 frente a HGS-RC8. RS8 frente a HGS-def mide el efecto de empezar con 8 soluciones mejoradas sin estructura espacial. Son descriptivos: no confirman ni refutan H1, que se decide solo en la familia primaria (registro c4); cómo se redacta una H1 confirmada según el mismo método frente a HGS-RS8 también está en el registro a. El presupuesto total es el mismo en todos los brazos, así que estos contrastes incluyen la diferencia de tiempo de preparación; RS8 frente a HGS-tiempo[RS8] separa ese costo.

| banco | estrato | t | tratamiento | control | hipotesis | n | hl | ic_hl_lo | ic_hl_hi | p_wilcoxon | p_tost | decision | robusta |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| cvrplib | X | 2.000 | km8-hgs | rs8-hgs | H1 | 12 | -0.030 | -0.393 | 0.369 | 0.9097 | 0.3386 | inconcluso | True |
| cvrplib | X | 2.000 | db8-hgs | rs8-hgs | H1 | 12 | 0.246 | -0.046 | 0.599 | 0.1230 | 0.8982 | inconcluso | True |
| cvrplib | X | 2.000 | rc8-hgs | rs8-hgs | H1 | 12 | 0.074 | -0.084 | 0.455 | 0.5195 | 0.4548 | inconcluso | True |
| cvrplib | X | 2.000 | rs8-hgs | hgs | H1 | 12 | -0.229 | -0.528 | 0.009 | 0.1016 | 0.8303 | inconcluso | False |
| cvrplib | X | 2.000 | rs8-hgs | tiempo[rs8-hgs] | HGS-tiempo | 12 | -0.412 | -0.632 | -0.164 | 0.0068 | 0.9829 | mejora | False |
| cvrplib | X | 8.000 | km8-hgs | rs8-hgs | H2 | 12 | -0.044 | -0.105 | 0.085 | 0.4238 | 0.0461 | no superioridad | False |
| cvrplib | X | 8.000 | db8-hgs | rs8-hgs | H2 | 12 | 0.018 | -0.062 | 0.205 | 0.7334 | 0.2119 | no superioridad | True |
| cvrplib | X | 8.000 | rc8-hgs | rs8-hgs | H2 | 12 | -0.011 | -0.065 | 0.294 | 0.7910 | 0.3110 | no superioridad | True |
| cvrplib | X | 8.000 | rs8-hgs | hgs | H2 | 12 | -0.104 | -0.234 | -0.033 | 0.0049 | 0.5452 | inconcluso | True |
| cvrplib | X | 8.000 | rs8-hgs | tiempo[rs8-hgs] | HGS-tiempo | 12 | -0.114 | -0.268 | -0.050 | 0.0024 | 0.6333 | inconcluso | True |
| olist | rio-100 | 1.000 | km8-hgs+cal | rs8-hgs+cal | H1 | 32 | 0.057 | -0.051 | 0.127 | 0.3085 | 0.0000 | sin efecto práctico | True |
| olist | rio-100 | 1.000 | db8-hgs+cal | rs8-hgs+cal | H1 | 32 | 0.015 | -0.073 | 0.131 | 0.6947 | 0.0000 | sin efecto práctico | True |
| olist | rio-100 | 1.000 | rc8-hgs+cal | rs8-hgs+cal | H1 | 32 | 0.046 | -0.052 | 0.126 | 0.3052 | 0.0000 | sin efecto práctico | True |
| olist | rio-100 | 1.000 | rs8-hgs+cal | hgs+cal | H1 | 32 | 0.002 | -0.079 | 0.109 | 0.8647 | 0.0000 | sin efecto práctico | True |
| olist | rio-100 | 1.000 | rs8-hgs+cal | tiempo[rs8-hgs+cal] | HGS-tiempo | 32 | 0.000 | -0.082 | 0.106 | 0.9491 | 0.0000 | sin efecto práctico | True |
| olist | rio-100 | 6.000 | km8-hgs+cal | rs8-hgs+cal | H1 | 32 | 0.043 | 0.000 | 0.105 | 0.0249 | 0.0000 | sin efecto práctico | True |
| olist | rio-100 | 6.000 | db8-hgs+cal | rs8-hgs+cal | H1 | 32 | 0.000 | 0.000 | 0.147 | 0.2979 | 0.0001 | sin efecto práctico | True |
| olist | rio-100 | 6.000 | rc8-hgs+cal | rs8-hgs+cal | H1 | 32 | 0.003 | 0.000 | 0.137 | 0.0351 | 0.0000 | sin efecto práctico | True |
| olist | rio-100 | 6.000 | rs8-hgs+cal | hgs+cal | H1 | 32 | 0.000 | -0.000 | 0.032 | 0.9399 | 0.0000 | sin efecto práctico | True |
| olist | rio-100 | 6.000 | rs8-hgs+cal | tiempo[rs8-hgs+cal] | HGS-tiempo | 32 | 0.000 | -0.000 | 0.032 | 0.9399 | 0.0000 | sin efecto práctico | True |
| olist | rio-500 | 1.000 | km8-hgs+cal | rs8-hgs+cal | H1 | 32 | -2.275 | -3.141 | -0.954 | 0.0086 | 0.9882 | mejora | False |
| olist | rio-500 | 1.000 | db8-hgs+cal | rs8-hgs+cal | H1 | 32 | -1.683 | -2.813 | -0.368 | 0.0148 | 0.9652 | inconcluso | False |
| olist | rio-500 | 1.000 | rc8-hgs+cal | rs8-hgs+cal | H1 | 32 | -3.143 | -4.609 | -1.779 | 0.0005 | 0.9988 | mejora | True |
| olist | rio-500 | 1.000 | rs8-hgs+cal | hgs+cal | H1 | 32 | -3.235 | -52.904 | -0.616 | 0.0099 | 0.9792 | mejora | False |
| olist | rio-500 | 1.000 | rs8-hgs+cal | tiempo[rs8-hgs+cal] | HGS-tiempo | 32 | -50.767 | -55.704 | -4.158 | 0.0000 | 1.0000 | mejora | True |
| olist | rio-500 | 6.000 | km8-hgs+cal | rs8-hgs+cal | H1 | 32 | -0.425 | -1.060 | 0.000 | 0.0592 | 0.4258 | inconcluso | True |
| olist | rio-500 | 6.000 | db8-hgs+cal | rs8-hgs+cal | H1 | 32 | -0.336 | -0.860 | 0.097 | 0.1557 | 0.2811 | inconcluso | True |
| olist | rio-500 | 6.000 | rc8-hgs+cal | rs8-hgs+cal | H1 | 32 | -0.959 | -1.733 | -0.292 | 0.0099 | 0.9302 | inconcluso | True |
| olist | rio-500 | 6.000 | rs8-hgs+cal | hgs+cal | H1 | 32 | -0.020 | -50.101 | 0.692 | 0.8480 | 0.2216 | inconcluso | True |
| olist | rio-500 | 6.000 | rs8-hgs+cal | tiempo[rs8-hgs+cal] | HGS-tiempo | 32 | -0.638 | -50.101 | 0.235 | 0.1976 | 0.6105 | inconcluso | True |
| olist | sp-100 | 1.000 | km8-hgs+cal | rs8-hgs+cal | H1 | 128 | 0.002 | -0.045 | 0.059 | 0.8677 | 0.0000 | sin efecto práctico | True |
| olist | sp-100 | 1.000 | db8-hgs+cal | rs8-hgs+cal | H1 | 128 | 0.004 | -0.052 | 0.062 | 0.8556 | 0.0000 | sin efecto práctico | True |
| olist | sp-100 | 1.000 | rc8-hgs+cal | rs8-hgs+cal | H1 | 128 | 0.027 | -0.021 | 0.083 | 0.2771 | 0.0000 | sin efecto práctico | True |
| olist | sp-100 | 1.000 | rs8-hgs+cal | hgs+cal | H1 | 128 | -0.010 | -0.069 | 0.046 | 0.7146 | 0.0000 | sin efecto práctico | True |
| olist | sp-100 | 1.000 | rs8-hgs+cal | tiempo[rs8-hgs+cal] | HGS-tiempo | 128 | -0.018 | -0.079 | 0.039 | 0.5190 | 0.0000 | sin efecto práctico | True |
| olist | sp-100 | 6.000 | km8-hgs+cal | rs8-hgs+cal | H1 | 128 | 0.000 | 0.000 | 0.011 | 0.3529 | 0.0000 | sin efecto práctico | True |
| olist | sp-100 | 6.000 | db8-hgs+cal | rs8-hgs+cal | H1 | 128 | 0.000 | 0.000 | 0.005 | 0.6145 | 0.0000 | sin efecto práctico | True |
| olist | sp-100 | 6.000 | rc8-hgs+cal | rs8-hgs+cal | H1 | 128 | 0.000 | 0.000 | 0.021 | 0.1225 | 0.0000 | sin efecto práctico | True |
| olist | sp-100 | 6.000 | rs8-hgs+cal | hgs+cal | H1 | 128 | 0.000 | -0.000 | 0.000 | 0.8952 | 0.0000 | sin efecto práctico | True |
| olist | sp-100 | 6.000 | rs8-hgs+cal | tiempo[rs8-hgs+cal] | HGS-tiempo | 128 | 0.000 | -0.000 | 0.000 | 0.8952 | 0.0000 | sin efecto práctico | True |
| olist | sp-500 | 1.000 | km8-hgs+cal | rs8-hgs+cal | H1 | 128 | -2.666 | -3.210 | -2.163 | 0.0000 | 1.0000 | mejora | True |
| olist | sp-500 | 1.000 | db8-hgs+cal | rs8-hgs+cal | H1 | 128 | -2.399 | -2.917 | -1.908 | 0.0000 | 1.0000 | mejora | True |
| olist | sp-500 | 1.000 | rc8-hgs+cal | rs8-hgs+cal | H1 | 128 | -3.202 | -3.705 | -2.661 | 0.0000 | 1.0000 | mejora | True |
| olist | sp-500 | 1.000 | rs8-hgs+cal | hgs+cal | H1 | 128 | -2.648 | -48.996 | -1.280 | 0.0000 | 0.9996 | mejora | True |
| olist | sp-500 | 1.000 | rs8-hgs+cal | tiempo[rs8-hgs+cal] | HGS-tiempo | 128 | -54.942 | -56.577 | -4.834 | 0.0000 | 1.0000 | mejora | True |
| olist | sp-500 | 6.000 | km8-hgs+cal | rs8-hgs+cal | H1 | 128 | -0.532 | -0.886 | -0.197 | 0.0020 | 0.5670 | inconcluso | True |
| olist | sp-500 | 6.000 | db8-hgs+cal | rs8-hgs+cal | H1 | 128 | -0.387 | -0.747 | -0.077 | 0.0115 | 0.2370 | inconcluso | True |
| olist | sp-500 | 6.000 | rc8-hgs+cal | rs8-hgs+cal | H1 | 128 | -0.666 | -1.014 | -0.343 | 0.0001 | 0.8445 | inconcluso | True |
| olist | sp-500 | 6.000 | rs8-hgs+cal | hgs+cal | H1 | 128 | 0.170 | -0.138 | 0.497 | 0.2636 | 0.0267 | sin efecto práctico | True |
| olist | sp-500 | 6.000 | rs8-hgs+cal | tiempo[rs8-hgs+cal] | HGS-tiempo | 128 | 0.013 | -0.362 | 0.324 | 0.9318 | 0.0038 | sin efecto práctico | True |

## 5. Factibilidad

Tasas en el punto de control focal, con denominador (corridas pareadas por instancia y réplica).

| banco | estrato | brazo | t | n_factibles | n_corridas | tasa |
|---|---|---|---|---|---|---|
| cvrplib | X | acs | 8.000 | 29 | 36 | 0.806 |
| cvrplib | X | clarke-wright | 8.000 | 6 | 12 | 0.500 |
| cvrplib | X | cw1-hgs | 8.000 | 36 | 36 | 1.000 |
| cvrplib | X | db1-acs | 8.000 | 36 | 36 | 1.000 |
| cvrplib | X | db1-hgs | 8.000 | 36 | 36 | 1.000 |
| cvrplib | X | db8-hgs | 8.000 | 36 | 36 | 1.000 |
| cvrplib | X | hgs | 8.000 | 36 | 36 | 1.000 |
| cvrplib | X | hgs+cal | 8.000 | 36 | 36 | 1.000 |
| cvrplib | X | km1-acs | 8.000 | 36 | 36 | 1.000 |
| cvrplib | X | km1-hgs | 8.000 | 36 | 36 | 1.000 |
| cvrplib | X | km1-hgs+cal | 8.000 | 36 | 36 | 1.000 |
| cvrplib | X | km8-hgs | 8.000 | 36 | 36 | 1.000 |
| cvrplib | X | km8-hgs+cal | 8.000 | 36 | 36 | 1.000 |
| cvrplib | X | nn1-hgs | 8.000 | 36 | 36 | 1.000 |
| cvrplib | X | rc1-acs | 8.000 | 36 | 36 | 1.000 |
| cvrplib | X | rc1-hgs | 8.000 | 36 | 36 | 1.000 |
| cvrplib | X | rc8-hgs | 8.000 | 36 | 36 | 1.000 |
| cvrplib | X | rs8-hgs | 8.000 | 36 | 36 | 1.000 |
| cvrplib | X | tiempo[cw1-hgs] | 8.000 | 36 | 36 | 1.000 |
| cvrplib | X | tiempo[db1-hgs] | 8.000 | 36 | 36 | 1.000 |
| cvrplib | X | tiempo[db8-hgs] | 8.000 | 36 | 36 | 1.000 |
| cvrplib | X | tiempo[km1-hgs+cal] | 8.000 | 36 | 36 | 1.000 |
| cvrplib | X | tiempo[km1-hgs] | 8.000 | 36 | 36 | 1.000 |
| cvrplib | X | tiempo[km8-hgs+cal] | 8.000 | 36 | 36 | 1.000 |
| cvrplib | X | tiempo[km8-hgs] | 8.000 | 36 | 36 | 1.000 |
| cvrplib | X | tiempo[nn1-hgs] | 8.000 | 36 | 36 | 1.000 |
| cvrplib | X | tiempo[rc1-hgs] | 8.000 | 36 | 36 | 1.000 |
| cvrplib | X | tiempo[rc8-hgs] | 8.000 | 36 | 36 | 1.000 |
| cvrplib | X | tiempo[rs8-hgs] | 8.000 | 36 | 36 | 1.000 |
| olist | rio-100 | acs | 6.000 | 31 | 32 | 0.969 |
| olist | rio-100 | clarke-wright-dirigido | 6.000 | 8 | 32 | 0.250 |
| olist | rio-100 | cw1-hgs+cal | 6.000 | 32 | 32 | 1.000 |
| olist | rio-100 | db1-acs | 6.000 | 31 | 32 | 0.969 |
| olist | rio-100 | db1-hgs+cal | 6.000 | 32 | 32 | 1.000 |
| olist | rio-100 | db8-hgs+cal | 6.000 | 32 | 32 | 1.000 |
| olist | rio-100 | hgs | 6.000 | 32 | 32 | 1.000 |
| olist | rio-100 | hgs+cal | 6.000 | 32 | 32 | 1.000 |
| olist | rio-100 | km1-acs | 6.000 | 31 | 32 | 0.969 |
| olist | rio-100 | km1-hgs+cal | 6.000 | 32 | 32 | 1.000 |
| olist | rio-100 | km8-hgs+cal | 6.000 | 32 | 32 | 1.000 |
| olist | rio-100 | nn1-hgs+cal | 6.000 | 32 | 32 | 1.000 |
| olist | rio-100 | rc1-acs | 6.000 | 31 | 32 | 0.969 |
| olist | rio-100 | rc1-hgs+cal | 6.000 | 32 | 32 | 1.000 |
| olist | rio-100 | rc8-hgs+cal | 6.000 | 32 | 32 | 1.000 |
| olist | rio-100 | rs8-hgs+cal | 6.000 | 32 | 32 | 1.000 |
| olist | rio-100 | tiempo[cw1-hgs+cal] | 6.000 | 32 | 32 | 1.000 |
| olist | rio-100 | tiempo[db1-hgs+cal] | 6.000 | 32 | 32 | 1.000 |
| olist | rio-100 | tiempo[db8-hgs+cal] | 6.000 | 32 | 32 | 1.000 |
| olist | rio-100 | tiempo[km1-hgs+cal] | 6.000 | 32 | 32 | 1.000 |
| olist | rio-100 | tiempo[km8-hgs+cal] | 6.000 | 32 | 32 | 1.000 |
| olist | rio-100 | tiempo[nn1-hgs+cal] | 6.000 | 32 | 32 | 1.000 |
| olist | rio-100 | tiempo[rc1-hgs+cal] | 6.000 | 32 | 32 | 1.000 |
| olist | rio-100 | tiempo[rc8-hgs+cal] | 6.000 | 32 | 32 | 1.000 |
| olist | rio-100 | tiempo[rs8-hgs+cal] | 6.000 | 32 | 32 | 1.000 |
| olist | rio-500 | acs | 6.000 | 25 | 32 | 0.781 |
| olist | rio-500 | clarke-wright-dirigido | 6.000 | 0 | 32 | 0.000 |
| olist | rio-500 | cw1-hgs+cal | 6.000 | 25 | 32 | 0.781 |
| olist | rio-500 | db1-acs | 6.000 | 27 | 32 | 0.844 |
| olist | rio-500 | db1-hgs+cal | 6.000 | 27 | 32 | 0.844 |
| olist | rio-500 | db8-hgs+cal | 6.000 | 28 | 32 | 0.875 |
| olist | rio-500 | hgs | 6.000 | 27 | 32 | 0.844 |
| olist | rio-500 | hgs+cal | 6.000 | 23 | 32 | 0.719 |
| olist | rio-500 | km1-acs | 6.000 | 27 | 32 | 0.844 |
| olist | rio-500 | km1-hgs+cal | 6.000 | 27 | 32 | 0.844 |
| olist | rio-500 | km8-hgs+cal | 6.000 | 28 | 32 | 0.875 |
| olist | rio-500 | nn1-hgs+cal | 6.000 | 26 | 32 | 0.812 |
| olist | rio-500 | rc1-acs | 6.000 | 25 | 32 | 0.781 |
| olist | rio-500 | rc1-hgs+cal | 6.000 | 25 | 32 | 0.781 |
| olist | rio-500 | rc8-hgs+cal | 6.000 | 29 | 32 | 0.906 |
| olist | rio-500 | rs8-hgs+cal | 6.000 | 29 | 32 | 0.906 |
| olist | rio-500 | tiempo[cw1-hgs+cal] | 6.000 | 23 | 32 | 0.719 |
| olist | rio-500 | tiempo[db1-hgs+cal] | 6.000 | 23 | 32 | 0.719 |
| olist | rio-500 | tiempo[db8-hgs+cal] | 6.000 | 23 | 32 | 0.719 |
| olist | rio-500 | tiempo[km1-hgs+cal] | 6.000 | 23 | 32 | 0.719 |
| olist | rio-500 | tiempo[km8-hgs+cal] | 6.000 | 23 | 32 | 0.719 |
| olist | rio-500 | tiempo[nn1-hgs+cal] | 6.000 | 23 | 32 | 0.719 |
| olist | rio-500 | tiempo[rc1-hgs+cal] | 6.000 | 23 | 32 | 0.719 |
| olist | rio-500 | tiempo[rc8-hgs+cal] | 6.000 | 23 | 32 | 0.719 |
| olist | rio-500 | tiempo[rs8-hgs+cal] | 6.000 | 23 | 32 | 0.719 |
| olist | sp-100 | acs | 6.000 | 128 | 128 | 1.000 |
| olist | sp-100 | clarke-wright-dirigido | 6.000 | 53 | 128 | 0.414 |
| olist | sp-100 | cw1-hgs+cal | 6.000 | 128 | 128 | 1.000 |
| olist | sp-100 | db1-acs | 6.000 | 128 | 128 | 1.000 |
| olist | sp-100 | db1-hgs+cal | 6.000 | 128 | 128 | 1.000 |
| olist | sp-100 | db8-hgs+cal | 6.000 | 128 | 128 | 1.000 |
| olist | sp-100 | hgs | 6.000 | 128 | 128 | 1.000 |
| olist | sp-100 | hgs+cal | 6.000 | 128 | 128 | 1.000 |
| olist | sp-100 | km1-acs | 6.000 | 128 | 128 | 1.000 |
| olist | sp-100 | km1-hgs+cal | 6.000 | 128 | 128 | 1.000 |
| olist | sp-100 | km8-hgs+cal | 6.000 | 128 | 128 | 1.000 |
| olist | sp-100 | nn1-hgs+cal | 6.000 | 128 | 128 | 1.000 |
| olist | sp-100 | rc1-acs | 6.000 | 128 | 128 | 1.000 |
| olist | sp-100 | rc1-hgs+cal | 6.000 | 128 | 128 | 1.000 |
| olist | sp-100 | rc8-hgs+cal | 6.000 | 128 | 128 | 1.000 |
| olist | sp-100 | rs8-hgs+cal | 6.000 | 128 | 128 | 1.000 |
| olist | sp-100 | tiempo[cw1-hgs+cal] | 6.000 | 128 | 128 | 1.000 |
| olist | sp-100 | tiempo[db1-hgs+cal] | 6.000 | 128 | 128 | 1.000 |
| olist | sp-100 | tiempo[db8-hgs+cal] | 6.000 | 128 | 128 | 1.000 |
| olist | sp-100 | tiempo[km1-hgs+cal] | 6.000 | 128 | 128 | 1.000 |
| olist | sp-100 | tiempo[km8-hgs+cal] | 6.000 | 128 | 128 | 1.000 |
| olist | sp-100 | tiempo[nn1-hgs+cal] | 6.000 | 128 | 128 | 1.000 |
| olist | sp-100 | tiempo[rc1-hgs+cal] | 6.000 | 128 | 128 | 1.000 |
| olist | sp-100 | tiempo[rc8-hgs+cal] | 6.000 | 128 | 128 | 1.000 |
| olist | sp-100 | tiempo[rs8-hgs+cal] | 6.000 | 128 | 128 | 1.000 |
| olist | sp-500 | acs | 6.000 | 113 | 128 | 0.883 |
| olist | sp-500 | clarke-wright-dirigido | 6.000 | 0 | 128 | 0.000 |
| olist | sp-500 | cw1-hgs+cal | 6.000 | 110 | 128 | 0.859 |
| olist | sp-500 | db1-acs | 6.000 | 115 | 128 | 0.898 |
| olist | sp-500 | db1-hgs+cal | 6.000 | 114 | 128 | 0.891 |
| olist | sp-500 | db8-hgs+cal | 6.000 | 123 | 128 | 0.961 |
| olist | sp-500 | hgs | 6.000 | 107 | 128 | 0.836 |
| olist | sp-500 | hgs+cal | 6.000 | 106 | 128 | 0.828 |
| olist | sp-500 | km1-acs | 6.000 | 118 | 128 | 0.922 |
| olist | sp-500 | km1-hgs+cal | 6.000 | 111 | 128 | 0.867 |
| olist | sp-500 | km8-hgs+cal | 6.000 | 120 | 128 | 0.938 |
| olist | sp-500 | nn1-hgs+cal | 6.000 | 114 | 128 | 0.891 |
| olist | sp-500 | rc1-acs | 6.000 | 116 | 128 | 0.906 |
| olist | sp-500 | rc1-hgs+cal | 6.000 | 110 | 128 | 0.859 |
| olist | sp-500 | rc8-hgs+cal | 6.000 | 120 | 128 | 0.938 |
| olist | sp-500 | rs8-hgs+cal | 6.000 | 122 | 128 | 0.953 |
| olist | sp-500 | tiempo[cw1-hgs+cal] | 6.000 | 106 | 128 | 0.828 |
| olist | sp-500 | tiempo[db1-hgs+cal] | 6.000 | 106 | 128 | 0.828 |
| olist | sp-500 | tiempo[db8-hgs+cal] | 6.000 | 104 | 128 | 0.812 |
| olist | sp-500 | tiempo[km1-hgs+cal] | 6.000 | 106 | 128 | 0.828 |
| olist | sp-500 | tiempo[km8-hgs+cal] | 6.000 | 104 | 128 | 0.812 |
| olist | sp-500 | tiempo[nn1-hgs+cal] | 6.000 | 106 | 128 | 0.828 |
| olist | sp-500 | tiempo[rc1-hgs+cal] | 6.000 | 106 | 128 | 0.828 |
| olist | sp-500 | tiempo[rc8-hgs+cal] | 6.000 | 104 | 128 | 0.812 |
| olist | sp-500 | tiempo[rs8-hgs+cal] | 6.000 | 104 | 128 | 0.812 |

Contrastes de factibilidad: 374 pares evaluados, 165 con diferencias. Olist: McNemar exacto. CVRPLIB: Wilcoxon sobre la diferencia de tasas por instancia.

| banco | estrato | brazo | t | prueba | n_instancias | solo_tratamiento | solo_control | p_factibilidad |
|---|---|---|---|---|---|---|---|---|
| cvrplib | X | km1-acs vs acs | 2.000 | wilcoxon_tasas_por_instancia | 12 | 7 | 0 | 0.2500 |
| cvrplib | X | db1-acs vs acs | 2.000 | wilcoxon_tasas_por_instancia | 12 | 7 | 0 | 0.2500 |
| cvrplib | X | rc1-acs vs acs | 2.000 | wilcoxon_tasas_por_instancia | 12 | 7 | 0 | 0.2500 |
| cvrplib | X | km1-acs vs acs | 8.000 | wilcoxon_tasas_por_instancia | 12 | 7 | 0 | 0.2500 |
| cvrplib | X | db1-acs vs acs | 8.000 | wilcoxon_tasas_por_instancia | 12 | 7 | 0 | 0.2500 |
| cvrplib | X | rc1-acs vs acs | 8.000 | wilcoxon_tasas_por_instancia | 12 | 7 | 0 | 0.2500 |
| olist | rio-500 | hgs+cal vs hgs | 1.000 | mcnemar_exacto | 32 | 2 | 2 | 1.0000 |
| olist | rio-500 | km1-hgs+cal vs hgs+cal | 1.000 | mcnemar_exacto | 32 | 4 | 0 | 0.1250 |
| olist | rio-500 | km1-hgs+cal vs tiempo[km1-hgs+cal] | 1.000 | mcnemar_exacto | 32 | 5 | 0 | 0.0625 |
| olist | rio-500 | km1-hgs+cal vs rc1-hgs+cal | 1.000 | mcnemar_exacto | 32 | 4 | 1 | 0.3750 |
| olist | rio-500 | db1-hgs+cal vs hgs+cal | 1.000 | mcnemar_exacto | 32 | 5 | 0 | 0.0625 |
| olist | rio-500 | db1-hgs+cal vs tiempo[db1-hgs+cal] | 1.000 | mcnemar_exacto | 32 | 5 | 0 | 0.0625 |
| olist | rio-500 | db1-hgs+cal vs rc1-hgs+cal | 1.000 | mcnemar_exacto | 32 | 4 | 0 | 0.1250 |
| olist | rio-500 | rc1-hgs+cal vs hgs+cal | 1.000 | mcnemar_exacto | 32 | 2 | 1 | 1.0000 |
| olist | rio-500 | rc1-hgs+cal vs tiempo[rc1-hgs+cal] | 1.000 | mcnemar_exacto | 32 | 2 | 1 | 1.0000 |
| olist | rio-500 | km8-hgs+cal vs hgs+cal | 1.000 | mcnemar_exacto | 32 | 6 | 0 | 0.0312 |
| olist | rio-500 | km8-hgs+cal vs tiempo[km8-hgs+cal] | 1.000 | mcnemar_exacto | 32 | 9 | 0 | 0.0039 |
| olist | rio-500 | km8-hgs+cal vs rc8-hgs+cal | 1.000 | mcnemar_exacto | 32 | 2 | 2 | 1.0000 |
| olist | rio-500 | km8-hgs+cal vs rs8-hgs+cal | 1.000 | mcnemar_exacto | 32 | 0 | 1 | 1.0000 |
| olist | rio-500 | km8-hgs+cal vs km1-hgs+cal | 1.000 | mcnemar_exacto | 32 | 2 | 0 | 0.5000 |
| olist | rio-500 | db8-hgs+cal vs hgs+cal | 1.000 | mcnemar_exacto | 32 | 6 | 0 | 0.0312 |
| olist | rio-500 | db8-hgs+cal vs tiempo[db8-hgs+cal] | 1.000 | mcnemar_exacto | 32 | 8 | 0 | 0.0078 |
| olist | rio-500 | db8-hgs+cal vs rc8-hgs+cal | 1.000 | mcnemar_exacto | 32 | 1 | 1 | 1.0000 |
| olist | rio-500 | db8-hgs+cal vs rs8-hgs+cal | 1.000 | mcnemar_exacto | 32 | 0 | 1 | 1.0000 |
| olist | rio-500 | db8-hgs+cal vs db1-hgs+cal | 1.000 | mcnemar_exacto | 32 | 1 | 0 | 1.0000 |
| olist | rio-500 | rc8-hgs+cal vs hgs+cal | 1.000 | mcnemar_exacto | 32 | 6 | 0 | 0.0312 |
| olist | rio-500 | rc8-hgs+cal vs tiempo[rc8-hgs+cal] | 1.000 | mcnemar_exacto | 32 | 7 | 0 | 0.0156 |
| olist | rio-500 | rc8-hgs+cal vs rs8-hgs+cal | 1.000 | mcnemar_exacto | 32 | 1 | 2 | 1.0000 |
| olist | rio-500 | rc8-hgs+cal vs rc1-hgs+cal | 1.000 | mcnemar_exacto | 32 | 5 | 0 | 0.0625 |
| olist | rio-500 | nn1-hgs+cal vs hgs+cal | 1.000 | mcnemar_exacto | 32 | 3 | 0 | 0.2500 |
| olist | rio-500 | nn1-hgs+cal vs tiempo[nn1-hgs+cal] | 1.000 | mcnemar_exacto | 32 | 3 | 0 | 0.2500 |
| olist | rio-500 | nn1-hgs+cal vs rc1-hgs+cal | 1.000 | mcnemar_exacto | 32 | 2 | 0 | 0.5000 |
| olist | rio-500 | cw1-hgs+cal vs hgs+cal | 1.000 | mcnemar_exacto | 32 | 3 | 1 | 0.6250 |
| olist | rio-500 | cw1-hgs+cal vs tiempo[cw1-hgs+cal] | 1.000 | mcnemar_exacto | 32 | 4 | 1 | 0.3750 |
| olist | rio-500 | cw1-hgs+cal vs rc1-hgs+cal | 1.000 | mcnemar_exacto | 32 | 2 | 1 | 1.0000 |
| olist | rio-500 | rs8-hgs+cal vs hgs+cal | 1.000 | mcnemar_exacto | 32 | 7 | 0 | 0.0156 |
| olist | rio-500 | rs8-hgs+cal vs tiempo[rs8-hgs+cal] | 1.000 | mcnemar_exacto | 32 | 10 | 0 | 0.0020 |
| olist | rio-500 | km1-acs vs acs | 1.000 | mcnemar_exacto | 32 | 2 | 0 | 0.5000 |
| olist | rio-500 | km1-acs vs rc1-acs | 1.000 | mcnemar_exacto | 32 | 3 | 1 | 0.6250 |
| olist | rio-500 | db1-acs vs acs | 1.000 | mcnemar_exacto | 32 | 3 | 0 | 0.2500 |
| olist | rio-500 | db1-acs vs rc1-acs | 1.000 | mcnemar_exacto | 32 | 3 | 0 | 0.2500 |
| olist | rio-500 | rc1-acs vs acs | 1.000 | mcnemar_exacto | 32 | 1 | 1 | 1.0000 |
| olist | rio-500 | hgs+cal vs hgs | 6.000 | mcnemar_exacto | 32 | 0 | 4 | 0.1250 |
| olist | rio-500 | km1-hgs+cal vs hgs+cal | 6.000 | mcnemar_exacto | 32 | 4 | 0 | 0.1250 |
| olist | rio-500 | km1-hgs+cal vs tiempo[km1-hgs+cal] | 6.000 | mcnemar_exacto | 32 | 4 | 0 | 0.1250 |
| olist | rio-500 | km1-hgs+cal vs rc1-hgs+cal | 6.000 | mcnemar_exacto | 32 | 2 | 0 | 0.5000 |
| olist | rio-500 | db1-hgs+cal vs hgs+cal | 6.000 | mcnemar_exacto | 32 | 4 | 0 | 0.1250 |
| olist | rio-500 | db1-hgs+cal vs tiempo[db1-hgs+cal] | 6.000 | mcnemar_exacto | 32 | 4 | 0 | 0.1250 |
| olist | rio-500 | db1-hgs+cal vs rc1-hgs+cal | 6.000 | mcnemar_exacto | 32 | 2 | 0 | 0.5000 |
| olist | rio-500 | rc1-hgs+cal vs hgs+cal | 6.000 | mcnemar_exacto | 32 | 2 | 0 | 0.5000 |
| olist | rio-500 | rc1-hgs+cal vs tiempo[rc1-hgs+cal] | 6.000 | mcnemar_exacto | 32 | 2 | 0 | 0.5000 |
| olist | rio-500 | km8-hgs+cal vs hgs+cal | 6.000 | mcnemar_exacto | 32 | 5 | 0 | 0.0625 |
| olist | rio-500 | km8-hgs+cal vs tiempo[km8-hgs+cal] | 6.000 | mcnemar_exacto | 32 | 5 | 0 | 0.0625 |
| olist | rio-500 | km8-hgs+cal vs rc8-hgs+cal | 6.000 | mcnemar_exacto | 32 | 1 | 2 | 1.0000 |
| olist | rio-500 | km8-hgs+cal vs rs8-hgs+cal | 6.000 | mcnemar_exacto | 32 | 0 | 1 | 1.0000 |
| olist | rio-500 | km8-hgs+cal vs km1-hgs+cal | 6.000 | mcnemar_exacto | 32 | 1 | 0 | 1.0000 |
| olist | rio-500 | db8-hgs+cal vs hgs+cal | 6.000 | mcnemar_exacto | 32 | 5 | 0 | 0.0625 |
| olist | rio-500 | db8-hgs+cal vs tiempo[db8-hgs+cal] | 6.000 | mcnemar_exacto | 32 | 5 | 0 | 0.0625 |
| olist | rio-500 | db8-hgs+cal vs rc8-hgs+cal | 6.000 | mcnemar_exacto | 32 | 0 | 1 | 1.0000 |
| olist | rio-500 | db8-hgs+cal vs rs8-hgs+cal | 6.000 | mcnemar_exacto | 32 | 0 | 1 | 1.0000 |
| olist | rio-500 | db8-hgs+cal vs db1-hgs+cal | 6.000 | mcnemar_exacto | 32 | 1 | 0 | 1.0000 |
| olist | rio-500 | rc8-hgs+cal vs hgs+cal | 6.000 | mcnemar_exacto | 32 | 6 | 0 | 0.0312 |
| olist | rio-500 | rc8-hgs+cal vs tiempo[rc8-hgs+cal] | 6.000 | mcnemar_exacto | 32 | 6 | 0 | 0.0312 |
| olist | rio-500 | rc8-hgs+cal vs rs8-hgs+cal | 6.000 | mcnemar_exacto | 32 | 1 | 1 | 1.0000 |
| olist | rio-500 | rc8-hgs+cal vs rc1-hgs+cal | 6.000 | mcnemar_exacto | 32 | 4 | 0 | 0.1250 |
| olist | rio-500 | nn1-hgs+cal vs hgs+cal | 6.000 | mcnemar_exacto | 32 | 3 | 0 | 0.2500 |
| olist | rio-500 | nn1-hgs+cal vs tiempo[nn1-hgs+cal] | 6.000 | mcnemar_exacto | 32 | 3 | 0 | 0.2500 |
| olist | rio-500 | nn1-hgs+cal vs rc1-hgs+cal | 6.000 | mcnemar_exacto | 32 | 1 | 0 | 1.0000 |
| olist | rio-500 | cw1-hgs+cal vs hgs+cal | 6.000 | mcnemar_exacto | 32 | 2 | 0 | 0.5000 |
| olist | rio-500 | cw1-hgs+cal vs tiempo[cw1-hgs+cal] | 6.000 | mcnemar_exacto | 32 | 2 | 0 | 0.5000 |
| olist | rio-500 | rs8-hgs+cal vs hgs+cal | 6.000 | mcnemar_exacto | 32 | 6 | 0 | 0.0312 |
| olist | rio-500 | rs8-hgs+cal vs tiempo[rs8-hgs+cal] | 6.000 | mcnemar_exacto | 32 | 6 | 0 | 0.0312 |
| olist | rio-500 | km1-acs vs acs | 6.000 | mcnemar_exacto | 32 | 2 | 0 | 0.5000 |
| olist | rio-500 | km1-acs vs rc1-acs | 6.000 | mcnemar_exacto | 32 | 2 | 0 | 0.5000 |
| olist | rio-500 | db1-acs vs acs | 6.000 | mcnemar_exacto | 32 | 2 | 0 | 0.5000 |
| olist | rio-500 | db1-acs vs rc1-acs | 6.000 | mcnemar_exacto | 32 | 2 | 0 | 0.5000 |
| olist | sp-100 | hgs+cal vs hgs | 1.000 | mcnemar_exacto | 128 | 0 | 1 | 1.0000 |
| olist | sp-100 | km1-hgs+cal vs rc1-hgs+cal | 1.000 | mcnemar_exacto | 128 | 0 | 1 | 1.0000 |
| olist | sp-100 | db1-hgs+cal vs hgs+cal | 1.000 | mcnemar_exacto | 128 | 1 | 0 | 1.0000 |
| olist | sp-100 | db1-hgs+cal vs tiempo[db1-hgs+cal] | 1.000 | mcnemar_exacto | 128 | 1 | 0 | 1.0000 |
| olist | sp-100 | rc1-hgs+cal vs hgs+cal | 1.000 | mcnemar_exacto | 128 | 1 | 0 | 1.0000 |
| olist | sp-100 | rc1-hgs+cal vs tiempo[rc1-hgs+cal] | 1.000 | mcnemar_exacto | 128 | 1 | 0 | 1.0000 |
| olist | sp-100 | km8-hgs+cal vs hgs+cal | 1.000 | mcnemar_exacto | 128 | 1 | 0 | 1.0000 |
| olist | sp-100 | km8-hgs+cal vs tiempo[km8-hgs+cal] | 1.000 | mcnemar_exacto | 128 | 1 | 0 | 1.0000 |
| olist | sp-100 | km8-hgs+cal vs km1-hgs+cal | 1.000 | mcnemar_exacto | 128 | 1 | 0 | 1.0000 |
| olist | sp-100 | db8-hgs+cal vs hgs+cal | 1.000 | mcnemar_exacto | 128 | 1 | 0 | 1.0000 |
| olist | sp-100 | db8-hgs+cal vs tiempo[db8-hgs+cal] | 1.000 | mcnemar_exacto | 128 | 1 | 0 | 1.0000 |
| olist | sp-100 | rc8-hgs+cal vs hgs+cal | 1.000 | mcnemar_exacto | 128 | 1 | 0 | 1.0000 |
| olist | sp-100 | rc8-hgs+cal vs tiempo[rc8-hgs+cal] | 1.000 | mcnemar_exacto | 128 | 1 | 0 | 1.0000 |
| olist | sp-100 | nn1-hgs+cal vs rc1-hgs+cal | 1.000 | mcnemar_exacto | 128 | 0 | 1 | 1.0000 |
| olist | sp-100 | cw1-hgs+cal vs rc1-hgs+cal | 1.000 | mcnemar_exacto | 128 | 0 | 1 | 1.0000 |
| olist | sp-100 | rs8-hgs+cal vs hgs+cal | 1.000 | mcnemar_exacto | 128 | 1 | 0 | 1.0000 |
| olist | sp-100 | rs8-hgs+cal vs tiempo[rs8-hgs+cal] | 1.000 | mcnemar_exacto | 128 | 1 | 0 | 1.0000 |
| olist | sp-500 | hgs+cal vs hgs | 1.000 | mcnemar_exacto | 128 | 5 | 9 | 0.4240 |
| olist | sp-500 | km1-hgs+cal vs hgs+cal | 1.000 | mcnemar_exacto | 128 | 17 | 4 | 0.0072 |
| olist | sp-500 | km1-hgs+cal vs tiempo[km1-hgs+cal] | 1.000 | mcnemar_exacto | 128 | 19 | 4 | 0.0026 |
| olist | sp-500 | km1-hgs+cal vs rc1-hgs+cal | 1.000 | mcnemar_exacto | 128 | 6 | 6 | 1.0000 |
| olist | sp-500 | db1-hgs+cal vs hgs+cal | 1.000 | mcnemar_exacto | 128 | 21 | 2 | 0.0001 |
| olist | sp-500 | db1-hgs+cal vs tiempo[db1-hgs+cal] | 1.000 | mcnemar_exacto | 128 | 21 | 2 | 0.0001 |
| olist | sp-500 | db1-hgs+cal vs rc1-hgs+cal | 1.000 | mcnemar_exacto | 128 | 8 | 2 | 0.1094 |
| olist | sp-500 | rc1-hgs+cal vs hgs+cal | 1.000 | mcnemar_exacto | 128 | 16 | 3 | 0.0044 |
| olist | sp-500 | rc1-hgs+cal vs tiempo[rc1-hgs+cal] | 1.000 | mcnemar_exacto | 128 | 17 | 3 | 0.0026 |
| olist | sp-500 | km8-hgs+cal vs hgs+cal | 1.000 | mcnemar_exacto | 128 | 27 | 0 | 0.0000 |
| olist | sp-500 | km8-hgs+cal vs tiempo[km8-hgs+cal] | 1.000 | mcnemar_exacto | 128 | 39 | 0 | 0.0000 |
| olist | sp-500 | km8-hgs+cal vs rc8-hgs+cal | 1.000 | mcnemar_exacto | 128 | 1 | 1 | 1.0000 |
| olist | sp-500 | km8-hgs+cal vs rs8-hgs+cal | 1.000 | mcnemar_exacto | 128 | 1 | 3 | 0.6250 |
| olist | sp-500 | km8-hgs+cal vs km1-hgs+cal | 1.000 | mcnemar_exacto | 128 | 14 | 0 | 0.0001 |
| olist | sp-500 | db8-hgs+cal vs hgs+cal | 1.000 | mcnemar_exacto | 128 | 30 | 0 | 0.0000 |
| olist | sp-500 | db8-hgs+cal vs tiempo[db8-hgs+cal] | 1.000 | mcnemar_exacto | 128 | 42 | 0 | 0.0000 |
| olist | sp-500 | db8-hgs+cal vs rc8-hgs+cal | 1.000 | mcnemar_exacto | 128 | 3 | 0 | 0.2500 |
| olist | sp-500 | db8-hgs+cal vs rs8-hgs+cal | 1.000 | mcnemar_exacto | 128 | 2 | 1 | 1.0000 |
| olist | sp-500 | db8-hgs+cal vs db1-hgs+cal | 1.000 | mcnemar_exacto | 128 | 11 | 0 | 0.0010 |
| olist | sp-500 | rc8-hgs+cal vs hgs+cal | 1.000 | mcnemar_exacto | 128 | 27 | 0 | 0.0000 |
| olist | sp-500 | rc8-hgs+cal vs tiempo[rc8-hgs+cal] | 1.000 | mcnemar_exacto | 128 | 37 | 0 | 0.0000 |
| olist | sp-500 | rc8-hgs+cal vs rs8-hgs+cal | 1.000 | mcnemar_exacto | 128 | 1 | 3 | 0.6250 |
| olist | sp-500 | rc8-hgs+cal vs rc1-hgs+cal | 1.000 | mcnemar_exacto | 128 | 14 | 0 | 0.0001 |
| olist | sp-500 | nn1-hgs+cal vs hgs+cal | 1.000 | mcnemar_exacto | 128 | 21 | 0 | 0.0000 |
| olist | sp-500 | nn1-hgs+cal vs tiempo[nn1-hgs+cal] | 1.000 | mcnemar_exacto | 128 | 22 | 0 | 0.0000 |
| olist | sp-500 | nn1-hgs+cal vs rc1-hgs+cal | 1.000 | mcnemar_exacto | 128 | 9 | 1 | 0.0215 |
| olist | sp-500 | cw1-hgs+cal vs hgs+cal | 1.000 | mcnemar_exacto | 128 | 13 | 4 | 0.0490 |
| olist | sp-500 | cw1-hgs+cal vs tiempo[cw1-hgs+cal] | 1.000 | mcnemar_exacto | 128 | 18 | 2 | 0.0004 |
| olist | sp-500 | cw1-hgs+cal vs rc1-hgs+cal | 1.000 | mcnemar_exacto | 128 | 4 | 8 | 0.3877 |
| olist | sp-500 | rs8-hgs+cal vs hgs+cal | 1.000 | mcnemar_exacto | 128 | 29 | 0 | 0.0000 |
| olist | sp-500 | rs8-hgs+cal vs tiempo[rs8-hgs+cal] | 1.000 | mcnemar_exacto | 128 | 43 | 0 | 0.0000 |
| olist | sp-500 | km1-acs vs acs | 1.000 | mcnemar_exacto | 128 | 16 | 1 | 0.0003 |
| olist | sp-500 | km1-acs vs rc1-acs | 1.000 | mcnemar_exacto | 128 | 8 | 1 | 0.0391 |
| olist | sp-500 | db1-acs vs acs | 1.000 | mcnemar_exacto | 128 | 13 | 0 | 0.0002 |
| olist | sp-500 | db1-acs vs rc1-acs | 1.000 | mcnemar_exacto | 128 | 8 | 3 | 0.2266 |
| olist | sp-500 | rc1-acs vs acs | 1.000 | mcnemar_exacto | 128 | 9 | 1 | 0.0215 |
| olist | sp-500 | db8-hgs+cal vs hgs+cal | 6.000 | mcnemar_exacto | 128 | 17 | 0 | 0.0000 |
| olist | sp-500 | db8-hgs+cal vs rc8-hgs+cal | 6.000 | mcnemar_exacto | 128 | 3 | 0 | 0.2500 |
| olist | sp-500 | km8-hgs+cal vs hgs+cal | 6.000 | mcnemar_exacto | 128 | 14 | 0 | 0.0001 |
| olist | sp-500 | km8-hgs+cal vs rc8-hgs+cal | 6.000 | mcnemar_exacto | 128 | 1 | 1 | 1.0000 |
| olist | sp-500 | hgs+cal vs hgs | 6.000 | mcnemar_exacto | 128 | 3 | 4 | 1.0000 |
| olist | sp-500 | km1-hgs+cal vs hgs+cal | 6.000 | mcnemar_exacto | 128 | 5 | 0 | 0.0625 |
| olist | sp-500 | km1-hgs+cal vs tiempo[km1-hgs+cal] | 6.000 | mcnemar_exacto | 128 | 5 | 0 | 0.0625 |
| olist | sp-500 | km1-hgs+cal vs rc1-hgs+cal | 6.000 | mcnemar_exacto | 128 | 3 | 2 | 1.0000 |
| olist | sp-500 | db1-hgs+cal vs hgs+cal | 6.000 | mcnemar_exacto | 128 | 8 | 0 | 0.0078 |
| olist | sp-500 | db1-hgs+cal vs tiempo[db1-hgs+cal] | 6.000 | mcnemar_exacto | 128 | 8 | 0 | 0.0078 |
| olist | sp-500 | db1-hgs+cal vs rc1-hgs+cal | 6.000 | mcnemar_exacto | 128 | 5 | 1 | 0.2188 |
| olist | sp-500 | rc1-hgs+cal vs hgs+cal | 6.000 | mcnemar_exacto | 128 | 6 | 2 | 0.2891 |
| olist | sp-500 | rc1-hgs+cal vs tiempo[rc1-hgs+cal] | 6.000 | mcnemar_exacto | 128 | 6 | 2 | 0.2891 |
| olist | sp-500 | km8-hgs+cal vs tiempo[km8-hgs+cal] | 6.000 | mcnemar_exacto | 128 | 16 | 0 | 0.0000 |
| olist | sp-500 | km8-hgs+cal vs rs8-hgs+cal | 6.000 | mcnemar_exacto | 128 | 1 | 3 | 0.6250 |
| olist | sp-500 | km8-hgs+cal vs km1-hgs+cal | 6.000 | mcnemar_exacto | 128 | 9 | 0 | 0.0039 |
| olist | sp-500 | db8-hgs+cal vs tiempo[db8-hgs+cal] | 6.000 | mcnemar_exacto | 128 | 19 | 0 | 0.0000 |
| olist | sp-500 | db8-hgs+cal vs rs8-hgs+cal | 6.000 | mcnemar_exacto | 128 | 2 | 1 | 1.0000 |
| olist | sp-500 | db8-hgs+cal vs db1-hgs+cal | 6.000 | mcnemar_exacto | 128 | 9 | 0 | 0.0039 |
| olist | sp-500 | rc8-hgs+cal vs hgs+cal | 6.000 | mcnemar_exacto | 128 | 14 | 0 | 0.0001 |
| olist | sp-500 | rc8-hgs+cal vs tiempo[rc8-hgs+cal] | 6.000 | mcnemar_exacto | 128 | 16 | 0 | 0.0000 |
| olist | sp-500 | rc8-hgs+cal vs rs8-hgs+cal | 6.000 | mcnemar_exacto | 128 | 1 | 3 | 0.6250 |
| olist | sp-500 | rc8-hgs+cal vs rc1-hgs+cal | 6.000 | mcnemar_exacto | 128 | 10 | 0 | 0.0020 |
| olist | sp-500 | nn1-hgs+cal vs hgs+cal | 6.000 | mcnemar_exacto | 128 | 8 | 0 | 0.0078 |
| olist | sp-500 | nn1-hgs+cal vs tiempo[nn1-hgs+cal] | 6.000 | mcnemar_exacto | 128 | 8 | 0 | 0.0078 |
| olist | sp-500 | nn1-hgs+cal vs rc1-hgs+cal | 6.000 | mcnemar_exacto | 128 | 5 | 1 | 0.2188 |
| olist | sp-500 | cw1-hgs+cal vs hgs+cal | 6.000 | mcnemar_exacto | 128 | 4 | 0 | 0.1250 |
| olist | sp-500 | cw1-hgs+cal vs tiempo[cw1-hgs+cal] | 6.000 | mcnemar_exacto | 128 | 4 | 0 | 0.1250 |
| olist | sp-500 | cw1-hgs+cal vs rc1-hgs+cal | 6.000 | mcnemar_exacto | 128 | 3 | 3 | 1.0000 |
| olist | sp-500 | rs8-hgs+cal vs hgs+cal | 6.000 | mcnemar_exacto | 128 | 16 | 0 | 0.0000 |
| olist | sp-500 | rs8-hgs+cal vs tiempo[rs8-hgs+cal] | 6.000 | mcnemar_exacto | 128 | 18 | 0 | 0.0000 |
| olist | sp-500 | km1-acs vs acs | 6.000 | mcnemar_exacto | 128 | 5 | 0 | 0.0625 |
| olist | sp-500 | km1-acs vs rc1-acs | 6.000 | mcnemar_exacto | 128 | 3 | 1 | 0.6250 |
| olist | sp-500 | db1-acs vs acs | 6.000 | mcnemar_exacto | 128 | 2 | 0 | 0.5000 |
| olist | sp-500 | db1-acs vs rc1-acs | 6.000 | mcnemar_exacto | 128 | 2 | 3 | 1.0000 |
| olist | sp-500 | rc1-acs vs acs | 6.000 | mcnemar_exacto | 128 | 3 | 0 | 0.2500 |

## 6. Medias condicionales a la factibilidad y vistas de EARLI

Medias condicionales publicadas: 258 (con denominador, en `medias_condicionales.csv`).

Las vistas de EARLI no incluyen el control RS8 (revisión 3.4): usan los brazos de las curvas salvo ese control, que EARLI no tiene, así que el subconjunto común factible es el de la revisión 3.3.

Vista 1, subconjunto común factible, y vista 2, comparación jerárquica (factibilidad y después costo):

| banco | estrato | t | brazo | n_comun | media_brecha_pct |
|---|---|---|---|---|---|
| cvrplib | X | 2.000 | hgs | 29 | 23.626 |
| cvrplib | X | 2.000 | km8-hgs | 29 | 21.218 |
| cvrplib | X | 2.000 | db8-hgs | 29 | 27.720 |
| cvrplib | X | 2.000 | rc8-hgs | 29 | 25.744 |
| cvrplib | X | 2.000 | hgs+cal | 29 | 4.186 |
| cvrplib | X | 2.000 | km8-hgs+cal | 29 | 4.021 |
| cvrplib | X | 2.000 | acs | 29 | 5.269 |
| cvrplib | X | 2.000 | km1-acs | 29 | 5.527 |
| cvrplib | X | 2.000 | db1-acs | 29 | 5.617 |
| cvrplib | X | 2.000 | rc1-acs | 29 | 5.974 |
| cvrplib | X | 8.000 | hgs | 29 | 1.294 |
| cvrplib | X | 8.000 | km8-hgs | 29 | 1.138 |
| cvrplib | X | 8.000 | db8-hgs | 29 | 1.184 |
| cvrplib | X | 8.000 | rc8-hgs | 29 | 1.230 |
| cvrplib | X | 8.000 | hgs+cal | 29 | 1.011 |
| cvrplib | X | 8.000 | km8-hgs+cal | 29 | 0.987 |
| cvrplib | X | 8.000 | acs | 29 | 4.433 |
| cvrplib | X | 8.000 | km1-acs | 29 | 4.489 |
| cvrplib | X | 8.000 | db1-acs | 29 | 4.704 |
| cvrplib | X | 8.000 | rc1-acs | 29 | 4.791 |
| olist | rio-100 | 1.000 | hgs+cal | 31 | 0.308 |
| olist | rio-100 | 1.000 | km8-hgs+cal | 31 | 0.240 |
| olist | rio-100 | 1.000 | db8-hgs+cal | 31 | 0.360 |
| olist | rio-100 | 1.000 | rc8-hgs+cal | 31 | 0.358 |
| olist | rio-100 | 1.000 | acs | 31 | 4.516 |
| olist | rio-100 | 1.000 | km1-acs | 31 | 3.934 |
| olist | rio-100 | 1.000 | db1-acs | 31 | 4.242 |
| olist | rio-100 | 1.000 | rc1-acs | 31 | 4.240 |
| olist | rio-100 | 6.000 | hgs+cal | 31 | -0.186 |
| olist | rio-100 | 6.000 | km8-hgs+cal | 31 | -0.131 |
| olist | rio-100 | 6.000 | db8-hgs+cal | 31 | -0.089 |
| olist | rio-100 | 6.000 | rc8-hgs+cal | 31 | -0.106 |
| olist | rio-100 | 6.000 | acs | 31 | 3.142 |
| olist | rio-100 | 6.000 | km1-acs | 31 | 2.836 |
| olist | rio-100 | 6.000 | db1-acs | 31 | 2.658 |
| olist | rio-100 | 6.000 | rc1-acs | 31 | 2.566 |
| olist | rio-500 | 1.000 | hgs+cal | 22 | 11.992 |
| olist | rio-500 | 1.000 | km8-hgs+cal | 22 | 9.179 |
| olist | rio-500 | 1.000 | db8-hgs+cal | 22 | 9.581 |
| olist | rio-500 | 1.000 | rc8-hgs+cal | 22 | 7.946 |
| olist | rio-500 | 1.000 | acs | 22 | 12.600 |
| olist | rio-500 | 1.000 | km1-acs | 22 | 15.846 |
| olist | rio-500 | 1.000 | db1-acs | 22 | 16.668 |
| olist | rio-500 | 1.000 | rc1-acs | 22 | 12.979 |
| olist | rio-500 | 6.000 | hgs+cal | 23 | 3.627 |
| olist | rio-500 | 6.000 | km8-hgs+cal | 23 | 3.849 |
| olist | rio-500 | 6.000 | db8-hgs+cal | 23 | 4.326 |
| olist | rio-500 | 6.000 | rc8-hgs+cal | 23 | 3.412 |
| olist | rio-500 | 6.000 | acs | 23 | 10.325 |
| olist | rio-500 | 6.000 | km1-acs | 23 | 10.770 |
| olist | rio-500 | 6.000 | db1-acs | 23 | 10.689 |
| olist | rio-500 | 6.000 | rc1-acs | 23 | 9.944 |
| olist | sp-100 | 1.000 | hgs+cal | 127 | 0.402 |
| olist | sp-100 | 1.000 | km8-hgs+cal | 127 | 0.375 |
| olist | sp-100 | 1.000 | db8-hgs+cal | 127 | 0.402 |
| olist | sp-100 | 1.000 | rc8-hgs+cal | 127 | 0.414 |
| olist | sp-100 | 1.000 | acs | 127 | 3.691 |
| olist | sp-100 | 1.000 | km1-acs | 127 | 3.568 |
| olist | sp-100 | 1.000 | db1-acs | 127 | 3.646 |
| olist | sp-100 | 1.000 | rc1-acs | 127 | 3.496 |
| olist | sp-100 | 6.000 | hgs+cal | 128 | -0.066 |
| olist | sp-100 | 6.000 | km8-hgs+cal | 128 | -0.062 |
| olist | sp-100 | 6.000 | db8-hgs+cal | 128 | -0.060 |
| olist | sp-100 | 6.000 | rc8-hgs+cal | 128 | -0.032 |
| olist | sp-100 | 6.000 | acs | 128 | 2.268 |
| olist | sp-100 | 6.000 | km1-acs | 128 | 2.218 |
| olist | sp-100 | 6.000 | db1-acs | 128 | 2.238 |
| olist | sp-100 | 6.000 | rc1-acs | 128 | 2.180 |
| olist | sp-500 | 1.000 | hgs+cal | 86 | 11.142 |
| olist | sp-500 | 1.000 | km8-hgs+cal | 86 | 8.210 |
| olist | sp-500 | 1.000 | db8-hgs+cal | 86 | 8.796 |
| olist | sp-500 | 1.000 | rc8-hgs+cal | 86 | 7.872 |
| olist | sp-500 | 1.000 | acs | 86 | 14.001 |
| olist | sp-500 | 1.000 | km1-acs | 86 | 14.727 |
| olist | sp-500 | 1.000 | db1-acs | 86 | 16.499 |
| olist | sp-500 | 1.000 | rc1-acs | 86 | 14.503 |
| olist | sp-500 | 6.000 | hgs+cal | 104 | 4.009 |
| olist | sp-500 | 6.000 | km8-hgs+cal | 104 | 4.326 |
| olist | sp-500 | 6.000 | db8-hgs+cal | 104 | 4.475 |
| olist | sp-500 | 6.000 | rc8-hgs+cal | 104 | 4.181 |
| olist | sp-500 | 6.000 | acs | 104 | 12.065 |
| olist | sp-500 | 6.000 | km1-acs | 104 | 12.003 |
| olist | sp-500 | 6.000 | db1-acs | 104 | 13.273 |
| olist | sp-500 | 6.000 | rc1-acs | 104 | 12.346 |

| banco | estrato | t | brazo | victorias | empates | derrotas |
|---|---|---|---|---|---|---|
| cvrplib | X | 2.000 | km8-hgs vs hgs | 19 | 3 | 14 |
| cvrplib | X | 2.000 | db8-hgs vs hgs | 14 | 4 | 18 |
| cvrplib | X | 2.000 | rc8-hgs vs hgs | 18 | 3 | 15 |
| cvrplib | X | 2.000 | hgs+cal vs hgs | 27 | 1 | 8 |
| cvrplib | X | 2.000 | km8-hgs+cal vs hgs | 25 | 0 | 11 |
| cvrplib | X | 2.000 | acs vs hgs | 6 | 0 | 30 |
| cvrplib | X | 2.000 | km1-acs vs hgs | 8 | 0 | 28 |
| cvrplib | X | 2.000 | db1-acs vs hgs | 6 | 0 | 30 |
| cvrplib | X | 2.000 | rc1-acs vs hgs | 6 | 0 | 30 |
| cvrplib | X | 8.000 | km8-hgs vs hgs | 24 | 3 | 9 |
| cvrplib | X | 8.000 | db8-hgs vs hgs | 23 | 2 | 11 |
| cvrplib | X | 8.000 | rc8-hgs vs hgs | 20 | 1 | 15 |
| cvrplib | X | 8.000 | hgs+cal vs hgs | 24 | 1 | 11 |
| cvrplib | X | 8.000 | km8-hgs+cal vs hgs | 22 | 3 | 11 |
| cvrplib | X | 8.000 | acs vs hgs | 3 | 0 | 33 |
| cvrplib | X | 8.000 | km1-acs vs hgs | 3 | 1 | 32 |
| cvrplib | X | 8.000 | db1-acs vs hgs | 3 | 0 | 33 |
| cvrplib | X | 8.000 | rc1-acs vs hgs | 3 | 0 | 33 |
| olist | rio-100 | 1.000 | km8-hgs+cal vs hgs+cal | 10 | 2 | 20 |
| olist | rio-100 | 1.000 | db8-hgs+cal vs hgs+cal | 12 | 2 | 18 |
| olist | rio-100 | 1.000 | rc8-hgs+cal vs hgs+cal | 15 | 3 | 14 |
| olist | rio-100 | 1.000 | acs vs hgs+cal | 0 | 1 | 31 |
| olist | rio-100 | 1.000 | km1-acs vs hgs+cal | 0 | 1 | 31 |
| olist | rio-100 | 1.000 | db1-acs vs hgs+cal | 0 | 1 | 31 |
| olist | rio-100 | 1.000 | rc1-acs vs hgs+cal | 0 | 1 | 31 |
| olist | rio-100 | 6.000 | km8-hgs+cal vs hgs+cal | 6 | 10 | 16 |
| olist | rio-100 | 6.000 | db8-hgs+cal vs hgs+cal | 9 | 15 | 8 |
| olist | rio-100 | 6.000 | rc8-hgs+cal vs hgs+cal | 3 | 13 | 16 |
| olist | rio-100 | 6.000 | acs vs hgs+cal | 0 | 0 | 32 |
| olist | rio-100 | 6.000 | km1-acs vs hgs+cal | 1 | 0 | 31 |
| olist | rio-100 | 6.000 | db1-acs vs hgs+cal | 0 | 0 | 32 |
| olist | rio-100 | 6.000 | rc1-acs vs hgs+cal | 0 | 0 | 32 |
| olist | rio-500 | 1.000 | km8-hgs+cal vs hgs+cal | 23 | 4 | 5 |
| olist | rio-500 | 1.000 | db8-hgs+cal vs hgs+cal | 21 | 4 | 7 |
| olist | rio-500 | 1.000 | rc8-hgs+cal vs hgs+cal | 24 | 4 | 4 |
| olist | rio-500 | 1.000 | acs vs hgs+cal | 11 | 8 | 13 |
| olist | rio-500 | 1.000 | km1-acs vs hgs+cal | 7 | 6 | 19 |
| olist | rio-500 | 1.000 | db1-acs vs hgs+cal | 11 | 5 | 16 |
| olist | rio-500 | 1.000 | rc1-acs vs hgs+cal | 12 | 8 | 12 |
| olist | rio-500 | 6.000 | km8-hgs+cal vs hgs+cal | 15 | 4 | 13 |
| olist | rio-500 | 6.000 | db8-hgs+cal vs hgs+cal | 13 | 4 | 15 |
| olist | rio-500 | 6.000 | rc8-hgs+cal vs hgs+cal | 19 | 3 | 10 |
| olist | rio-500 | 6.000 | acs vs hgs+cal | 3 | 7 | 22 |
| olist | rio-500 | 6.000 | km1-acs vs hgs+cal | 4 | 5 | 23 |
| olist | rio-500 | 6.000 | db1-acs vs hgs+cal | 5 | 5 | 22 |
| olist | rio-500 | 6.000 | rc1-acs vs hgs+cal | 3 | 7 | 22 |
| olist | sp-100 | 1.000 | km8-hgs+cal vs hgs+cal | 63 | 3 | 62 |
| olist | sp-100 | 1.000 | db8-hgs+cal vs hgs+cal | 61 | 4 | 63 |
| olist | sp-100 | 1.000 | rc8-hgs+cal vs hgs+cal | 60 | 5 | 63 |
| olist | sp-100 | 1.000 | acs vs hgs+cal | 1 | 0 | 127 |
| olist | sp-100 | 1.000 | km1-acs vs hgs+cal | 1 | 0 | 127 |
| olist | sp-100 | 1.000 | db1-acs vs hgs+cal | 1 | 0 | 127 |
| olist | sp-100 | 1.000 | rc1-acs vs hgs+cal | 2 | 0 | 126 |
| olist | sp-100 | 6.000 | km8-hgs+cal vs hgs+cal | 31 | 60 | 37 |
| olist | sp-100 | 6.000 | db8-hgs+cal vs hgs+cal | 38 | 47 | 43 |
| olist | sp-100 | 6.000 | rc8-hgs+cal vs hgs+cal | 30 | 47 | 51 |
| olist | sp-100 | 6.000 | acs vs hgs+cal | 0 | 0 | 128 |
| olist | sp-100 | 6.000 | km1-acs vs hgs+cal | 0 | 0 | 128 |
| olist | sp-100 | 6.000 | db1-acs vs hgs+cal | 0 | 0 | 128 |
| olist | sp-100 | 6.000 | rc1-acs vs hgs+cal | 0 | 0 | 128 |
| olist | sp-500 | 1.000 | km8-hgs+cal vs hgs+cal | 100 | 8 | 20 |
| olist | sp-500 | 1.000 | db8-hgs+cal vs hgs+cal | 101 | 5 | 22 |
| olist | sp-500 | 1.000 | rc8-hgs+cal vs hgs+cal | 104 | 8 | 16 |
| olist | sp-500 | 1.000 | acs vs hgs+cal | 32 | 23 | 73 |
| olist | sp-500 | 1.000 | km1-acs vs hgs+cal | 42 | 15 | 71 |
| olist | sp-500 | 1.000 | db1-acs vs hgs+cal | 34 | 17 | 77 |
| olist | sp-500 | 1.000 | rc1-acs vs hgs+cal | 30 | 20 | 78 |
| olist | sp-500 | 6.000 | km8-hgs+cal vs hgs+cal | 58 | 8 | 62 |
| olist | sp-500 | 6.000 | db8-hgs+cal vs hgs+cal | 54 | 5 | 69 |
| olist | sp-500 | 6.000 | rc8-hgs+cal vs hgs+cal | 63 | 8 | 57 |
| olist | sp-500 | 6.000 | acs vs hgs+cal | 10 | 13 | 105 |
| olist | sp-500 | 6.000 | km1-acs vs hgs+cal | 13 | 10 | 105 |
| olist | sp-500 | 6.000 | db1-acs vs hgs+cal | 11 | 12 | 105 |
| olist | sp-500 | 6.000 | rc1-acs vs hgs+cal | 12 | 11 | 105 |

Subconjuntos agregados antes de G2 (I13): `hgs_def_y_nn1` (HGS-def y HGS-NN1, el único brazo en común con EARLI) y `hgs_dosis_8` (HGS-def y los HGS de dosis 8 sin RS8), los dos del nivel principal; el de arriba (`curvas_sin_rs8`) exige factibilidad en los cuatro ACS y puede quedar casi vacío en 500 nodos. La columna `subconjunto` de `vistas_earli.csv` los distingue.

| subconjunto | banco | estrato | t | brazo | n_comun | media_brecha_pct |
|---|---|---|---|---|---|---|
| hgs_def_y_nn1 | cvrplib | X | 2.000 | hgs | 36 | 19.688 |
| hgs_def_y_nn1 | cvrplib | X | 2.000 | nn1-hgs | 36 | 3.458 |
| hgs_def_y_nn1 | cvrplib | X | 8.000 | hgs | 36 | 1.251 |
| hgs_def_y_nn1 | cvrplib | X | 8.000 | nn1-hgs | 36 | 1.157 |
| hgs_def_y_nn1 | olist | rio-100 | 1.000 | hgs+cal | 31 | 0.308 |
| hgs_def_y_nn1 | olist | rio-100 | 1.000 | nn1-hgs+cal | 31 | 0.296 |
| hgs_def_y_nn1 | olist | rio-100 | 6.000 | hgs+cal | 32 | -0.316 |
| hgs_def_y_nn1 | olist | rio-100 | 6.000 | nn1-hgs+cal | 32 | -0.160 |
| hgs_def_y_nn1 | olist | rio-500 | 1.000 | hgs+cal | 22 | 11.992 |
| hgs_def_y_nn1 | olist | rio-500 | 1.000 | nn1-hgs+cal | 22 | 15.546 |
| hgs_def_y_nn1 | olist | rio-500 | 6.000 | hgs+cal | 23 | 3.627 |
| hgs_def_y_nn1 | olist | rio-500 | 6.000 | nn1-hgs+cal | 23 | 5.256 |
| hgs_def_y_nn1 | olist | sp-100 | 1.000 | hgs+cal | 127 | 0.402 |
| hgs_def_y_nn1 | olist | sp-100 | 1.000 | nn1-hgs+cal | 127 | 0.355 |
| hgs_def_y_nn1 | olist | sp-100 | 6.000 | hgs+cal | 128 | -0.066 |
| hgs_def_y_nn1 | olist | sp-100 | 6.000 | nn1-hgs+cal | 128 | -0.067 |
| hgs_def_y_nn1 | olist | sp-500 | 1.000 | hgs+cal | 93 | 11.369 |
| hgs_def_y_nn1 | olist | sp-500 | 1.000 | nn1-hgs+cal | 93 | 12.934 |
| hgs_def_y_nn1 | olist | sp-500 | 6.000 | hgs+cal | 106 | 4.024 |
| hgs_def_y_nn1 | olist | sp-500 | 6.000 | nn1-hgs+cal | 106 | 4.649 |
| hgs_dosis_8 | cvrplib | X | 2.000 | hgs | 36 | 19.688 |
| hgs_dosis_8 | cvrplib | X | 2.000 | km8-hgs | 36 | 17.652 |
| hgs_dosis_8 | cvrplib | X | 2.000 | db8-hgs | 36 | 22.908 |
| hgs_dosis_8 | cvrplib | X | 2.000 | rc8-hgs | 36 | 21.291 |
| hgs_dosis_8 | cvrplib | X | 8.000 | hgs | 36 | 1.251 |
| hgs_dosis_8 | cvrplib | X | 8.000 | km8-hgs | 36 | 1.106 |
| hgs_dosis_8 | cvrplib | X | 8.000 | db8-hgs | 36 | 1.181 |
| hgs_dosis_8 | cvrplib | X | 8.000 | rc8-hgs | 36 | 1.207 |
| hgs_dosis_8 | olist | rio-100 | 1.000 | hgs+cal | 31 | 0.308 |
| hgs_dosis_8 | olist | rio-100 | 1.000 | km8-hgs+cal | 31 | 0.240 |
| hgs_dosis_8 | olist | rio-100 | 1.000 | db8-hgs+cal | 31 | 0.360 |
| hgs_dosis_8 | olist | rio-100 | 1.000 | rc8-hgs+cal | 31 | 0.358 |
| hgs_dosis_8 | olist | rio-100 | 6.000 | hgs+cal | 32 | -0.316 |
| hgs_dosis_8 | olist | rio-100 | 6.000 | km8-hgs+cal | 32 | -0.263 |
| hgs_dosis_8 | olist | rio-100 | 6.000 | db8-hgs+cal | 32 | -0.222 |
| hgs_dosis_8 | olist | rio-100 | 6.000 | rc8-hgs+cal | 32 | -0.026 |
| hgs_dosis_8 | olist | rio-500 | 1.000 | hgs+cal | 22 | 11.992 |
| hgs_dosis_8 | olist | rio-500 | 1.000 | km8-hgs+cal | 22 | 9.179 |
| hgs_dosis_8 | olist | rio-500 | 1.000 | db8-hgs+cal | 22 | 9.581 |
| hgs_dosis_8 | olist | rio-500 | 1.000 | rc8-hgs+cal | 22 | 7.946 |
| hgs_dosis_8 | olist | rio-500 | 6.000 | hgs+cal | 23 | 3.627 |
| hgs_dosis_8 | olist | rio-500 | 6.000 | km8-hgs+cal | 23 | 3.849 |
| hgs_dosis_8 | olist | rio-500 | 6.000 | db8-hgs+cal | 23 | 4.326 |
| hgs_dosis_8 | olist | rio-500 | 6.000 | rc8-hgs+cal | 23 | 3.412 |
| hgs_dosis_8 | olist | sp-100 | 1.000 | hgs+cal | 127 | 0.402 |
| hgs_dosis_8 | olist | sp-100 | 1.000 | km8-hgs+cal | 127 | 0.375 |
| hgs_dosis_8 | olist | sp-100 | 1.000 | db8-hgs+cal | 127 | 0.402 |
| hgs_dosis_8 | olist | sp-100 | 1.000 | rc8-hgs+cal | 127 | 0.414 |
| hgs_dosis_8 | olist | sp-100 | 6.000 | hgs+cal | 128 | -0.066 |
| hgs_dosis_8 | olist | sp-100 | 6.000 | km8-hgs+cal | 128 | -0.062 |
| hgs_dosis_8 | olist | sp-100 | 6.000 | db8-hgs+cal | 128 | -0.060 |
| hgs_dosis_8 | olist | sp-100 | 6.000 | rc8-hgs+cal | 128 | -0.032 |
| hgs_dosis_8 | olist | sp-500 | 1.000 | hgs+cal | 93 | 11.369 |
| hgs_dosis_8 | olist | sp-500 | 1.000 | km8-hgs+cal | 93 | 8.286 |
| hgs_dosis_8 | olist | sp-500 | 1.000 | db8-hgs+cal | 93 | 8.922 |
| hgs_dosis_8 | olist | sp-500 | 1.000 | rc8-hgs+cal | 93 | 7.901 |
| hgs_dosis_8 | olist | sp-500 | 6.000 | hgs+cal | 106 | 4.024 |
| hgs_dosis_8 | olist | sp-500 | 6.000 | km8-hgs+cal | 106 | 4.350 |
| hgs_dosis_8 | olist | sp-500 | 6.000 | db8-hgs+cal | 106 | 4.491 |
| hgs_dosis_8 | olist | sp-500 | 6.000 | rc8-hgs+cal | 106 | 4.206 |

| subconjunto | banco | estrato | t | brazo | victorias | empates | derrotas |
|---|---|---|---|---|---|---|---|
| hgs_def_y_nn1 | cvrplib | X | 2.000 | nn1-hgs vs hgs | 20 | 0 | 16 |
| hgs_def_y_nn1 | cvrplib | X | 8.000 | nn1-hgs vs hgs | 21 | 1 | 14 |
| hgs_def_y_nn1 | olist | rio-100 | 1.000 | nn1-hgs+cal vs hgs+cal | 13 | 3 | 16 |
| hgs_def_y_nn1 | olist | rio-100 | 6.000 | nn1-hgs+cal vs hgs+cal | 4 | 15 | 13 |
| hgs_def_y_nn1 | olist | rio-500 | 1.000 | nn1-hgs+cal vs hgs+cal | 14 | 7 | 11 |
| hgs_def_y_nn1 | olist | rio-500 | 6.000 | nn1-hgs+cal vs hgs+cal | 13 | 6 | 13 |
| hgs_def_y_nn1 | olist | sp-100 | 1.000 | nn1-hgs+cal vs hgs+cal | 63 | 5 | 60 |
| hgs_def_y_nn1 | olist | sp-100 | 6.000 | nn1-hgs+cal vs hgs+cal | 42 | 51 | 35 |
| hgs_def_y_nn1 | olist | sp-500 | 1.000 | nn1-hgs+cal vs hgs+cal | 66 | 14 | 48 |
| hgs_def_y_nn1 | olist | sp-500 | 6.000 | nn1-hgs+cal vs hgs+cal | 54 | 14 | 60 |
| hgs_dosis_8 | cvrplib | X | 2.000 | km8-hgs vs hgs | 19 | 3 | 14 |
| hgs_dosis_8 | cvrplib | X | 2.000 | db8-hgs vs hgs | 14 | 4 | 18 |
| hgs_dosis_8 | cvrplib | X | 2.000 | rc8-hgs vs hgs | 18 | 3 | 15 |
| hgs_dosis_8 | cvrplib | X | 8.000 | km8-hgs vs hgs | 24 | 3 | 9 |
| hgs_dosis_8 | cvrplib | X | 8.000 | db8-hgs vs hgs | 23 | 2 | 11 |
| hgs_dosis_8 | cvrplib | X | 8.000 | rc8-hgs vs hgs | 20 | 1 | 15 |
| hgs_dosis_8 | olist | rio-100 | 1.000 | km8-hgs+cal vs hgs+cal | 10 | 2 | 20 |
| hgs_dosis_8 | olist | rio-100 | 1.000 | db8-hgs+cal vs hgs+cal | 12 | 2 | 18 |
| hgs_dosis_8 | olist | rio-100 | 1.000 | rc8-hgs+cal vs hgs+cal | 15 | 3 | 14 |
| hgs_dosis_8 | olist | rio-100 | 6.000 | km8-hgs+cal vs hgs+cal | 6 | 10 | 16 |
| hgs_dosis_8 | olist | rio-100 | 6.000 | db8-hgs+cal vs hgs+cal | 9 | 15 | 8 |
| hgs_dosis_8 | olist | rio-100 | 6.000 | rc8-hgs+cal vs hgs+cal | 3 | 13 | 16 |
| hgs_dosis_8 | olist | rio-500 | 1.000 | km8-hgs+cal vs hgs+cal | 23 | 4 | 5 |
| hgs_dosis_8 | olist | rio-500 | 1.000 | db8-hgs+cal vs hgs+cal | 21 | 4 | 7 |
| hgs_dosis_8 | olist | rio-500 | 1.000 | rc8-hgs+cal vs hgs+cal | 24 | 4 | 4 |
| hgs_dosis_8 | olist | rio-500 | 6.000 | km8-hgs+cal vs hgs+cal | 15 | 4 | 13 |
| hgs_dosis_8 | olist | rio-500 | 6.000 | db8-hgs+cal vs hgs+cal | 13 | 4 | 15 |
| hgs_dosis_8 | olist | rio-500 | 6.000 | rc8-hgs+cal vs hgs+cal | 19 | 3 | 10 |
| hgs_dosis_8 | olist | sp-100 | 1.000 | km8-hgs+cal vs hgs+cal | 63 | 3 | 62 |
| hgs_dosis_8 | olist | sp-100 | 1.000 | db8-hgs+cal vs hgs+cal | 61 | 4 | 63 |
| hgs_dosis_8 | olist | sp-100 | 1.000 | rc8-hgs+cal vs hgs+cal | 60 | 5 | 63 |
| hgs_dosis_8 | olist | sp-100 | 6.000 | km8-hgs+cal vs hgs+cal | 31 | 60 | 37 |
| hgs_dosis_8 | olist | sp-100 | 6.000 | db8-hgs+cal vs hgs+cal | 38 | 47 | 43 |
| hgs_dosis_8 | olist | sp-100 | 6.000 | rc8-hgs+cal vs hgs+cal | 30 | 47 | 51 |
| hgs_dosis_8 | olist | sp-500 | 1.000 | km8-hgs+cal vs hgs+cal | 100 | 8 | 20 |
| hgs_dosis_8 | olist | sp-500 | 1.000 | db8-hgs+cal vs hgs+cal | 101 | 5 | 22 |
| hgs_dosis_8 | olist | sp-500 | 1.000 | rc8-hgs+cal vs hgs+cal | 104 | 8 | 16 |
| hgs_dosis_8 | olist | sp-500 | 6.000 | km8-hgs+cal vs hgs+cal | 58 | 8 | 62 |
| hgs_dosis_8 | olist | sp-500 | 6.000 | db8-hgs+cal vs hgs+cal | 54 | 5 | 69 |
| hgs_dosis_8 | olist | sp-500 | 6.000 | rc8-hgs+cal vs hgs+cal | 63 | 8 | 57 |

## 7. Reproducibilidad frente a la campaña congelada

| metodo | n_pares | prefijo_igual | final_igual | razon_ips | razon_ips_p05 | razon_ips_p95 |
|---|---|---|---|---|---|---|
| hgs | 36 | 36 | 5 | 0.943 | 0.768 | 1.151 |
| acs | 36 | 36 | 18 | 1.111 | 0.952 | 1.288 |
| clarke-wright | 12 | 12 | 12 |  |  |  |

`prefijo_igual` cuenta pares donde la secuencia común de costos de mejora coincide exactamente. `razon_ips` es la razón de iteraciones por segundo (nuevo sobre congelado), con mediana y percentiles 5 y 95.

La reproducibilidad es descriptiva: no cambia ninguna regla ni ningún contraste (R15). `prefijo_igual` también cuenta los pares con las dos trazas vacías; `n_pares_con_eventos` y `prefijo_igual_con_eventos` cuentan solo los pares con al menos un evento común. Clarke-Wright, determinista, se compara por instancia.

| metodo | n_pares | n_pares_con_eventos | prefijo_igual_con_eventos | final_igual |
|---|---|---|---|---|
| hgs | 36 | 36 | 36 | 5 |
| acs | 36 | 29 | 29 | 18 |
| clarke-wright | 12 | 6 | 6 | 12 |

## 8. Figuras

- `curvas_cvrplib_X.png`
- `curvas_olist_rio-100.png`
- `curvas_olist_rio-500.png`
- `curvas_olist_sp-100.png`
- `curvas_olist_sp-500.png`
- `curvas_nn1_X.png`
- `curvas_nn1_rio-100.png`
- `curvas_nn1_rio-500.png`
- `curvas_nn1_sp-100.png`
- `curvas_nn1_sp-500.png`
- `bosque_primarios.png`

## 9. Notas metodológicas

- Las trayectorias se leen de `mejor_factible` con el último evento con `segundos <= t`, semillas incluidas.
- HGS-tiempo usa el incumbente de HGS-def (o `hgs+cal`) de la misma instancia y réplica en t menos el tiempo propio de las semillas.
- La sensibilidad evalúa cada brazo en t ± 0,2 s (HGS) o t ± 0,8 s (ACS), sin pasar del presupuesto; los contrastes secundarios en las bandas usan 2000 remuestreos en lugar de 10000.
- La integral primal y el tiempo hasta objetivo no tienen margen declarado: sus decisiones son descriptivas.
- En las curvas, el color identifica la inicialización y el estilo de línea la metaheurística y el nivel: HGS del nivel principal en línea sólida, HGS del otro nivel a trazos y ACS en raya y punto.
- Las curvas incluyen el control RS8; las vistas de EARLI y la familia primaria no.
- En Olist el nivel principal de HGS es el calibrado: los contrastes primarios, las curvas y las vistas de EARLI usan los brazos `+cal`; `hgs` (nivel 20), si está en el plan, es solo el brazo de verificación.
- Los pares se forman por instancia y réplica; las corridas inválidas se excluyen y el análisis se detiene si faltan más del 5 % de los pares de un contraste.

- R16 (auditoría previa a G2): en la familia primaria, las bandas de reloj usan los 10000 remuestreos y la clave de la lectura central, así que "robusta" no cambia por ruido de Monte Carlo. `decision_4` es la etiqueta de cuatro niveles antes de la de H2: deja ver un "empeora" que la etiqueta de H2 de CVRPLIB lee como "no superioridad" o "inconcluso".
- Revisión 3.5: un par cuya lectura está afectada por un evento de 32 bits no es un par faltante (sección 10).

## 10. Aritmética de 32 bits (revisión 3.5)

Estimando (sección 11.2.9 del protocolo): el de las secciones 11.1 y 11.2 para el instrumento sin errores aritméticos (estrategia hipotética, ICH E9(R1)); la infactibilidad conserva su estrategia compuesta (+100 pp) y la semilla infactible, la intención de tratar. Un evento de SREX o de población no invalida la corrida: sus lecturas hasta el instante certificado t_cert están certificadas y las posteriores, afectadas. Los contrastes se forman con los pares de lecturas certificadas; un par afectado no cuenta como faltante. Cada contraste con pares afectados publica las cotas S1 (favorable al tratamiento) y S2 (desfavorable), con un tope fijo, y las sensibilidades S3 (lo observado), S4 (la regla de la revisión 3.4 sin detención) y S5 (sin las lecturas posteriores a una activación). Es robusto a 32 bits si su etiqueta coincide con las de S1 y S2; con más del 5 % de sus pares planificados afectados y una etiqueta no robusta queda "sin decisión (desborde)" y, si es primario, entra en Holm con p = 1 y el m declarado. Las activaciones de R1 y R2 no son eventos: forman parte del instrumento declarado.

Márgenes por banco, estrato y brazo (`margenes_32b.csv`; certificadas por cotas: corridas con P_abs nulo o con penalización máxima menor o igual que P_abs, en las que ningún costo penalizado pudo envolver):

| banco | estrato | brazo | n_corridas | con_srex | con_poblacion | con_r1 | con_r2 | penalizacion_max | penalizacion_pedida_max | q_max_poblacion | q_max_srex | q_max_busqueda | q_max_inyeccion_reforzada | P_abs_min | certificadas_por_cotas |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| cvrplib | X | cw1-hgs | 36 | 0 | 0 | 0 | 0 | 1000 | 1000 | 0.000 | 0.000 | 0.000 | 0.000 | 92809 | 36 |
| cvrplib | X | db1-acs | 36 | 0 | 0 | 0 | 0 | 1164 | 1164 |  |  | 0.000 | 0.000 | 92809 | 36 |
| cvrplib | X | db1-hgs | 36 | 0 | 0 | 0 | 0 | 1000 | 1000 | 0.000 | 0.000 | 0.000 | 0.000 | 92809 | 36 |
| cvrplib | X | db8-hgs | 36 | 0 | 0 | 0 | 0 | 1000 | 1000 | 0.000 | 0.000 | 0.001 | 0.000 | 92809 | 36 |
| cvrplib | X | hgs | 36 | 0 | 0 | 0 | 0 | 1000 | 1000 | 0.000 | 0.000 | 0.001 | 0.000 | 92809 | 36 |
| cvrplib | X | hgs+cal | 36 | 0 | 0 | 0 | 0 | 1000 | 1000 | 0.000 | 0.000 | 0.001 | 0.000 | 92809 | 36 |
| cvrplib | X | km1-acs | 36 | 0 | 0 | 0 | 0 | 1164 | 1164 |  |  | 0.000 | 0.000 | 92809 | 36 |
| cvrplib | X | km1-hgs | 36 | 0 | 0 | 0 | 0 | 1000 | 1000 | 0.000 | 0.000 | 0.000 | 0.000 | 92809 | 36 |
| cvrplib | X | km1-hgs+cal | 36 | 0 | 0 | 0 | 0 | 1000 | 1000 | 0.000 | 0.000 | 0.000 | 0.000 | 92809 | 36 |
| cvrplib | X | km8-hgs | 36 | 0 | 0 | 0 | 0 | 1000 | 1000 | 0.000 | 0.000 | 0.002 | 0.000 | 92809 | 36 |
| cvrplib | X | km8-hgs+cal | 36 | 0 | 0 | 0 | 0 | 1000 | 1000 | 0.000 | 0.000 | 0.005 | 0.000 | 92809 | 36 |
| cvrplib | X | nn1-hgs | 36 | 0 | 0 | 0 | 0 | 1000 | 1000 | 0.000 | 0.000 | 0.000 | 0.000 | 92809 | 36 |
| cvrplib | X | rc1-acs | 36 | 0 | 0 | 0 | 0 | 1920 | 1920 |  |  | 0.000 | 0.000 | 92809 | 36 |
| cvrplib | X | rc1-hgs | 36 | 0 | 0 | 0 | 0 | 1000 | 1000 | 0.000 | 0.000 | 0.000 | 0.000 | 92809 | 36 |
| cvrplib | X | rc8-hgs | 36 | 0 | 0 | 0 | 0 | 1000 | 1000 | 0.000 | 0.000 | 0.000 | 0.000 | 92809 | 36 |
| cvrplib | X | rs8-hgs | 36 | 0 | 0 | 0 | 0 | 1000 | 1000 | 0.000 | 0.000 | 0.002 | 0.000 | 92809 | 36 |
| olist | rio-100 | cw1-hgs+cal | 32 | 0 | 0 | 0 | 0 | 1000 | 1000 | 0.016 | 0.117 | 0.117 | 0.046 | 1258 | 32 |
| olist | rio-100 | db1-acs | 32 | 0 | 0 | 0 | 0 | 2496 | 2496 |  |  | 0.008 | 0.006 | 1258 | 30 |
| olist | rio-100 | db1-hgs+cal | 32 | 0 | 0 | 0 | 0 | 1000 | 1000 | 0.016 | 0.136 | 0.136 | 0.046 | 1258 | 32 |
| olist | rio-100 | db8-hgs+cal | 32 | 0 | 0 | 0 | 0 | 1000 | 1000 | 0.017 | 0.133 | 0.133 | 0.044 | 1258 | 32 |
| olist | rio-100 | hgs | 32 | 0 | 0 | 0 | 0 | 1000 | 1000 | 0.016 | 0.129 | 0.129 | 0.061 | 1258 | 32 |
| olist | rio-100 | hgs+cal | 32 | 0 | 0 | 0 | 0 | 1000 | 1000 | 0.015 | 0.161 | 0.161 | 0.046 | 1258 | 32 |
| olist | rio-100 | km1-acs | 32 | 0 | 0 | 0 | 0 | 2496 | 2496 |  |  | 0.009 | 0.006 | 1258 | 30 |
| olist | rio-100 | km1-hgs+cal | 32 | 0 | 0 | 0 | 0 | 1000 | 1000 | 0.028 | 0.135 | 0.135 | 0.046 | 1258 | 32 |
| olist | rio-100 | km8-hgs+cal | 32 | 0 | 0 | 0 | 0 | 1000 | 1000 | 0.018 | 0.135 | 0.135 | 0.044 | 1258 | 32 |
| olist | rio-100 | nn1-hgs+cal | 32 | 0 | 0 | 0 | 0 | 1000 | 1000 | 0.016 | 0.153 | 0.153 | 0.046 | 1258 | 32 |
| olist | rio-100 | rc1-acs | 32 | 0 | 0 | 0 | 0 | 2496 | 2496 |  |  | 0.010 | 0.006 | 1258 | 31 |
| olist | rio-100 | rc1-hgs+cal | 32 | 0 | 0 | 0 | 0 | 1000 | 1000 | 0.023 | 0.141 | 0.141 | 0.046 | 1258 | 32 |
| olist | rio-100 | rc8-hgs+cal | 32 | 0 | 0 | 0 | 0 | 1000 | 1000 | 0.022 | 0.148 | 0.148 | 0.044 | 1258 | 32 |
| olist | rio-100 | rs8-hgs+cal | 32 | 0 | 0 | 0 | 0 | 1000 | 1000 | 0.025 | 0.141 | 0.141 | 0.044 | 1258 | 32 |
| olist | rio-500 | cw1-hgs+cal | 32 | 0 | 0 | 0 | 0 | 43 | 43 | 0.077 | 0.070 | 0.070 | 0.194 | 220 | 32 |
| olist | rio-500 | db1-acs | 32 | 0 | 0 | 0 | 0 | 2688 | 2688 |  |  | 0.031 | 0.026 | 220 | 21 |
| olist | rio-500 | db1-hgs+cal | 32 | 0 | 0 | 0 | 0 | 54 | 54 | 0.078 | 0.069 | 0.069 | 0.194 | 220 | 32 |
| olist | rio-500 | db8-hgs+cal | 32 | 0 | 0 | 0 | 0 | 43 | 43 | 0.079 | 0.072 | 0.072 | 0.194 | 220 | 32 |
| olist | rio-500 | hgs | 32 | 0 | 0 | 0 | 0 | 53 | 53 | 0.088 | 0.081 | 0.081 | 0.256 | 220 | 32 |
| olist | rio-500 | hgs+cal | 32 | 0 | 0 | 0 | 0 | 43 | 43 | 0.074 | 0.068 | 0.068 | 0.194 | 220 | 32 |
| olist | rio-500 | km1-acs | 32 | 0 | 0 | 0 | 0 | 2880 | 2880 |  |  | 0.031 | 0.025 | 220 | 21 |
| olist | rio-500 | km1-hgs+cal | 32 | 0 | 0 | 0 | 0 | 43 | 43 | 0.077 | 0.074 | 0.074 | 0.194 | 220 | 32 |
| olist | rio-500 | km8-hgs+cal | 32 | 0 | 0 | 0 | 0 | 43 | 43 | 0.081 | 0.070 | 0.070 | 0.194 | 220 | 32 |
| olist | rio-500 | nn1-hgs+cal | 32 | 0 | 0 | 0 | 0 | 49 | 49 | 0.083 | 0.071 | 0.071 | 0.194 | 220 | 32 |
| olist | rio-500 | rc1-acs | 32 | 0 | 0 | 0 | 0 | 2688 | 2688 |  |  | 0.029 | 0.027 | 220 | 19 |
| olist | rio-500 | rc1-hgs+cal | 32 | 0 | 0 | 0 | 0 | 47 | 47 | 0.081 | 0.070 | 0.070 | 0.194 | 220 | 32 |
| olist | rio-500 | rc8-hgs+cal | 32 | 0 | 0 | 0 | 0 | 49 | 49 | 0.087 | 0.068 | 0.068 | 0.194 | 220 | 32 |
| olist | rio-500 | rs8-hgs+cal | 32 | 0 | 0 | 0 | 0 | 43 | 43 | 0.081 | 0.070 | 0.287 | 0.194 | 220 | 32 |
| olist | sp-100 | cw1-hgs+cal | 128 | 0 | 0 | 0 | 0 | 1000 | 1000 | 0.025 | 0.089 | 0.089 | 0.051 | 1257 | 128 |
| olist | sp-100 | db1-acs | 128 | 0 | 0 | 0 | 0 | 3264 | 3264 |  |  | 0.011 | 0.008 | 1257 | 124 |
| olist | sp-100 | db1-hgs+cal | 128 | 0 | 0 | 0 | 0 | 742 | 742 | 0.025 | 0.100 | 0.100 | 0.051 | 1257 | 128 |
| olist | sp-100 | db8-hgs+cal | 128 | 0 | 0 | 0 | 0 | 379 | 379 | 0.021 | 0.049 | 0.049 | 0.051 | 1257 | 128 |
| olist | sp-100 | hgs | 128 | 0 | 0 | 0 | 0 | 928 | 928 | 0.026 | 0.070 | 0.070 | 0.068 | 1257 | 128 |
| olist | sp-100 | hgs+cal | 128 | 0 | 0 | 0 | 0 | 593 | 593 | 0.020 | 0.084 | 0.084 | 0.051 | 1257 | 128 |
| olist | sp-100 | km1-acs | 128 | 0 | 0 | 0 | 0 | 3264 | 3264 |  |  | 0.012 | 0.008 | 1257 | 125 |
| olist | sp-100 | km1-hgs+cal | 128 | 0 | 0 | 0 | 0 | 661 | 661 | 0.020 | 0.056 | 0.056 | 0.051 | 1257 | 128 |
| olist | sp-100 | km8-hgs+cal | 128 | 0 | 0 | 0 | 0 | 633 | 633 | 0.026 | 0.075 | 0.075 | 0.051 | 1257 | 128 |
| olist | sp-100 | nn1-hgs+cal | 128 | 0 | 0 | 0 | 0 | 474 | 474 | 0.022 | 0.045 | 0.045 | 0.051 | 1257 | 128 |
| olist | sp-100 | rc1-acs | 128 | 0 | 0 | 0 | 0 | 2880 | 2880 |  |  | 0.013 | 0.009 | 1257 | 124 |
| olist | sp-100 | rc1-hgs+cal | 128 | 0 | 0 | 0 | 0 | 1000 | 1000 | 0.023 | 0.080 | 0.080 | 0.051 | 1257 | 128 |
| olist | sp-100 | rc8-hgs+cal | 128 | 0 | 0 | 0 | 0 | 593 | 593 | 0.027 | 0.076 | 0.076 | 0.051 | 1257 | 128 |
| olist | sp-100 | rs8-hgs+cal | 128 | 0 | 0 | 0 | 0 | 1000 | 1000 | 0.028 | 0.135 | 0.135 | 0.051 | 1257 | 128 |
| olist | sp-500 | cw1-hgs+cal | 128 | 0 | 0 | 0 | 0 | 74 | 74 | 0.097 | 0.085 | 0.085 | 0.231 | 210 | 128 |
| olist | sp-500 | db1-acs | 128 | 0 | 0 | 0 | 0 | 3456 | 3456 |  |  | 0.035 | 0.033 | 210 | 87 |
| olist | sp-500 | db1-hgs+cal | 128 | 0 | 0 | 0 | 0 | 62 | 62 | 0.096 | 0.083 | 0.083 | 0.231 | 210 | 128 |
| olist | sp-500 | db8-hgs+cal | 128 | 0 | 0 | 0 | 0 | 78 | 78 | 0.094 | 0.086 | 0.086 | 0.228 | 210 | 128 |
| olist | sp-500 | hgs | 128 | 0 | 0 | 0 | 0 | 67 | 67 | 0.105 | 0.089 | 0.089 | 0.300 | 210 | 128 |
| olist | sp-500 | hgs+cal | 128 | 0 | 0 | 0 | 0 | 78 | 78 | 0.095 | 0.081 | 0.083 | 0.231 | 210 | 128 |
| olist | sp-500 | km1-acs | 128 | 0 | 0 | 0 | 0 | 3456 | 3456 |  |  | 0.035 | 0.034 | 210 | 81 |
| olist | sp-500 | km1-hgs+cal | 128 | 0 | 0 | 0 | 0 | 59 | 59 | 0.103 | 0.086 | 0.086 | 0.231 | 210 | 128 |
| olist | sp-500 | km8-hgs+cal | 128 | 0 | 0 | 0 | 0 | 59 | 59 | 0.095 | 0.086 | 0.086 | 0.228 | 210 | 128 |
| olist | sp-500 | nn1-hgs+cal | 128 | 0 | 0 | 0 | 0 | 59 | 59 | 0.096 | 0.089 | 0.089 | 0.231 | 210 | 128 |
| olist | sp-500 | rc1-acs | 128 | 0 | 0 | 0 | 0 | 3648 | 3648 |  |  | 0.038 | 0.032 | 210 | 69 |
| olist | sp-500 | rc1-hgs+cal | 128 | 0 | 0 | 0 | 0 | 74 | 74 | 0.096 | 0.092 | 0.092 | 0.231 | 210 | 128 |
| olist | sp-500 | rc8-hgs+cal | 128 | 0 | 0 | 0 | 0 | 59 | 59 | 0.095 | 0.086 | 0.086 | 0.228 | 210 | 128 |
| olist | sp-500 | rs8-hgs+cal | 128 | 0 | 0 | 0 | 0 | 62 | 62 | 0.096 | 0.085 | 0.087 | 0.228 | 210 | 128 |

No hubo eventos de 32 bits ni activaciones de las reglas R1 y R2 en ninguna corrida.

## 11. Comparación con EARLI (G4, descriptiva)

G4 es descriptiva (sección 11.3 y registro c10.11 propuesto por la auditoría previa a G2). La dirección es el signo del HL de HGS-NN1 frente a HGS-def del nivel principal a 1 y 6 s en SP-100 y SP-500, y coincide con EARLI si tiene el signo de su efecto del vecino más cercano (EARLI reporta una aceleración moderada, es decir, un HL negativo). Las curvas comparan la brecha media de HGS-def a 1, 6 y 20 s en todas las instancias (truncada en 100, con 100 sin solución factible, como las curvas) y en el subconjunto común factible de {HGS-def, HGS-NN1}, por su forma y sin tolerancia numérica (figuras `curvas_nn1_<estrato>.png`). El efecto relativo es el HL dividido entre la brecha media de HGS-def. Un desacuerdo se informa como limitación: no repite corridas ni cambia etiquetas ni reglas. Tabla completa en `g4_earli.csv`.

Cifras de EARLI: `earli_referencia.json`, SHA-256 `ca93788e37f6b985bb0e896cd16835a75ba12f395f4eb62574e45f94bff8be52`.

| estrato | t | en_criterio_g4 | brazo_nn1 | control | n | hl_nn1 | ic_hl_lo | ic_hl_hi | decision | direccion | brecha_media_def | brecha_media_def_comun | efecto_relativo | earli_brecha_hgs_def | earli_efecto_vecino | coincide_direccion |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| sp-100 | 1.000 | True | nn1-hgs+cal | hgs+cal | 128 | -0.012 | -0.068 | 0.039 | sin efecto práctico | negativa | 1.180 | 0.402 | -0.010 | 0.710 |  |  |
| sp-100 | 6.000 | True | nn1-hgs+cal | hgs+cal | 128 | 0.000 | -0.004 | 0.000 | sin efecto práctico | nula | -0.066 | -0.066 | -0.000 | 0.150 |  |  |
| sp-500 | 1.000 | True | nn1-hgs+cal | hgs+cal | 128 | -1.133 | -2.550 | -0.201 | inconcluso | negativa | 35.604 | 11.369 | -0.032 | 18.400 | -3.620 | True |
| sp-500 | 6.000 | True | nn1-hgs+cal | hgs+cal | 128 | 0.077 | -0.217 | 0.346 | sin efecto práctico | positiva | 20.520 | 4.024 | 0.004 | 14.280 | -0.690 | False |

## 12. Sensibilidad sin bloques marcados (exploratoria)

Es exploratoria (registro c10.4 propuesto por la auditoría previa a G2): repite la familia primaria sin las corridas de los 18 bloques marcados (carga ajena, sonda lenta, CPU sobre pared baja o lecturas ausentes, o una repetición por batería o suspensión que siguió pendiente), sin detenerse por los pares que faltan, que se cuentan en `pares_faltantes`, y con el m declarado. El análisis primario no cambia. Tabla completa en `contrastes_primarios_sin_marcados.csv`.

Bloques marcados: X-n261-k13__s203, X-n344-k43__s203, olist-rio-100-test-014__s100014, olist-rio-100-test-015__s100015, olist-rio-500-test-010__s100010, olist-rio-500-test-012__s100012, olist-rio-500-test-017__s100017, olist-sp-100-test-018__s100018, olist-sp-100-test-024__s100024, olist-sp-100-test-044__s100044, olist-sp-100-test-047__s100047, olist-sp-100-test-057__s100057, olist-sp-500-test-000__s100000, olist-sp-500-test-008__s100008, olist-sp-500-test-011__s100011, olist-sp-500-test-015__s100015, olist-sp-500-test-039__s100039, olist-sp-500-test-111__s100111.

| estrato | tratamiento | control | n | pares_faltantes | hl | ic_hl_lo | ic_hl_hi | p_holm | decision |
|---|---|---|---|---|---|---|---|---|---|
| sp-100 | db1-acs | acs | 123 | 5 | 0.006 | -0.143 | 0.147 | 1.0000 | sin efecto práctico |
| sp-100 | db1-acs | rc1-acs | 123 | 5 | 0.027 | -0.116 | 0.175 | 1.0000 | sin efecto práctico |
| sp-100 | db8-hgs+cal | hgs+cal | 123 | 5 | 0.000 | -0.000 | 0.005 | 1.0000 | sin efecto práctico |
| sp-100 | db8-hgs+cal | rc8-hgs+cal | 123 | 5 | -0.000 | -0.023 | 0.000 | 1.0000 | sin efecto práctico |
| sp-100 | km1-acs | acs | 123 | 5 | -0.033 | -0.149 | 0.080 | 1.0000 | sin efecto práctico |
| sp-100 | km1-acs | rc1-acs | 123 | 5 | 0.034 | -0.104 | 0.177 | 1.0000 | sin efecto práctico |
| sp-100 | km8-hgs+cal | hgs+cal | 123 | 5 | 0.000 | 0.000 | 0.004 | 1.0000 | sin efecto práctico |
| sp-100 | km8-hgs+cal | rc8-hgs+cal | 123 | 5 | 0.000 | -0.012 | 0.000 | 1.0000 | sin efecto práctico |
| sp-500 | db8-hgs+cal | hgs+cal | 122 | 6 | 0.017 | -0.379 | 0.353 | 1.0000 | sin efecto práctico |
| sp-500 | db8-hgs+cal | rc8-hgs+cal | 122 | 6 | 0.143 | -0.120 | 0.419 | 1.0000 | sin efecto práctico |
| sp-500 | km8-hgs+cal | hgs+cal | 122 | 6 | -0.062 | -0.448 | 0.213 | 1.0000 | sin efecto práctico |
| sp-500 | km8-hgs+cal | rc8-hgs+cal | 122 | 6 | 0.074 | -0.207 | 0.367 | 1.0000 | sin efecto práctico |

## 13. Estabilidad de la máquina (descriptiva)

Lectura descriptiva (R20): no cambia ninguna regla, ningún bloque ni ninguna etiqueta. La sonda es el mismo trabajo fijo en cada bloque (HGS-def en A-n32-k5, con las mismas iteraciones), al principio y al final; la razón de iteraciones por segundo de HGS-def es la de cada bloque frente a la mediana de su grupo (la misma instancia en CVRPLIB, el mismo estrato en Olist). La razón frente a P = 1 de la calibración de G2, con la pérdida media estimada, está en `resultados/evaluacion/operacion/estabilidad.json`, que escribe el orquestador. Tabla por bloque en `bloques_v3.csv`.

| hora | bloques | marcados | mediana_sonda_s | mediana_razon_ips |
|---|---|---|---|---|
| 0 | 23 | 0 | 0.284 | 1.000 |
| 1 | 25 | 4 | 0.283 | 1.000 |
| 2 | 31 | 0 | 0.283 | 1.065 |
| 3 | 31 | 0 | 0.284 | 1.000 |
| 4 | 31 | 0 | 0.284 | 1.096 |
| 5 | 31 | 3 | 0.296 | 0.960 |
| 6 | 31 | 1 | 0.298 | 0.931 |
| 7 | 32 | 4 | 0.285 | 0.992 |
| 8 | 31 | 0 | 0.285 | 1.054 |
| 9 | 31 | 0 | 0.285 | 0.991 |
| 10 | 31 | 0 | 0.284 | 1.079 |
| 11 | 28 | 6 | 0.296 | 0.913 |

Deriva de la sonda (mediana de la última hora sobre la de la primera): 1.041.

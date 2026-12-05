# Sensibilidad por ocupación de la flota (protocolo v3, registro c10.23, punto 7)

Informe generado de forma determinista por `sensibilidad_ocupacion_v3.py`, con las funciones de `analizar_v3.py`.

**Es descriptivo: no cambia ninguna etiqueta ni confirma H1.** El valor 0,998 se eligió con el 14 de 16 a la vista (registro c10.23, punto 7), es decir, después de conocer la factibilidad de HGS-def a 20 s en la validación de SP-500.

## 1. Qué se calcula

- Los contrastes de la familia primaria (Olist, 6 s, estratos sp-100 y sp-500) se repiten sin las instancias con ocupación de 0,998 o más.
- La ocupación es la suma de las demandas entre (flota × capacidad), con la flota de la sección 4.2 del protocolo, que es la que carga `olist_datos.cargar_instancia_olist` y la que usaron las corridas. Solo usa datos de la instancia. Una instancia sale si su ocupación es mayor o igual que 0,998, sin redondear antes de comparar.
- Mismo estimador (Hodges-Lehmann), mismo intervalo (bootstrap del 95 %), misma prueba de Wilcoxon y misma TOST que el análisis principal, calculados con las mismas funciones, la misma imputación de las corridas sin solución factible y las mismas lecturas certificadas.
- Va sin Holm: `etiqueta_sensibilidad` aplica la regla de decisión de la sección 11.2 con el p de Wilcoxon sin ajustar. La regla de "sin decisión (desborde)" de la sección 11.2.9 no se le aplica; los pares afectados por eventos de 32 bits quedan fuera, como en el principal, y se cuentan en `pares_afectados_32b_sensibilidad`.
- `etiqueta_principal` es la del análisis principal, con todas las instancias y Holm con m = 12, recalculada aquí con las mismas funciones. `etiqueta_todas_sin_holm` aplica la regla sin Holm a todas las instancias: deja ver si un cambio viene de quitar Holm o de quitar instancias. `etiqueta_cambia` compara `etiqueta_sensibilidad` con `etiqueta_principal`. No se comparan los rótulos que acompañan a la etiqueta.
- Los pares que faltan por integridad no detienen la sensibilidad: se cuentan en `pares_faltantes_sensibilidad`.
- Tabla completa en `contrastes_primarios_sin_ocupacion_alta.csv`; ocupación de cada instancia de los estratos primarios en `ocupacion_instancias.csv`.

## 2. Instancias excluidas

| estrato | instancias | excluidas | ocupacion_maxima_de_las_que_quedan |
|---|---|---|---|
| sp-100 | 128 | 0 | 0.997984 |
| sp-500 | 128 | 9 | 0.997968 |

Instancias con ocupación de 0,998 o más (9). La ocupación se muestra con 6 decimales; la comparación usa el cociente sin redondear.

| estrato | instancia | suma_demandas | flota | capacidad | ocupacion |
|---|---|---|---|---|---|
| sp-500 | olist-sp-500-test-014 | 7505749 | 47 | 160000 | 0.998105 |
| sp-500 | olist-sp-500-test-020 | 7029291 | 44 | 160000 | 0.998479 |
| sp-500 | olist-sp-500-test-024 | 7027713 | 44 | 160000 | 0.998255 |
| sp-500 | olist-sp-500-test-032 | 7031895 | 44 | 160000 | 0.998849 |
| sp-500 | olist-sp-500-test-038 | 7030762 | 44 | 160000 | 0.998688 |
| sp-500 | olist-sp-500-test-046 | 7031094 | 44 | 160000 | 0.998735 |
| sp-500 | olist-sp-500-test-051 | 7196301 | 45 | 160000 | 0.999486 |
| sp-500 | olist-sp-500-test-080 | 7351121 | 46 | 160000 | 0.998794 |
| sp-500 | olist-sp-500-test-121 | 7197501 | 45 | 160000 | 0.999653 |

## 3. Contrastes de la familia primaria sin esas instancias

Diferencia = tratamiento menos control (negativa significa menor brecha); δ = 0,5 pp. Las columnas `hl`, `ic_hl_lo`, `ic_hl_hi`, `p_wilcoxon` y `p_tost` son las de la sensibilidad; `n_principal` y `n_sensibilidad` son los pares antes y después de excluir.

| estrato | tratamiento | control | n_principal | n_sensibilidad | hl | ic_hl_lo | ic_hl_hi | p_wilcoxon | p_tost | etiqueta_principal | etiqueta_todas_sin_holm | etiqueta_sensibilidad | etiqueta_cambia |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| sp-100 | db1-acs | acs | 128 | 128 | -0.000 | -0.155 | 0.139 | 0.9942 | 0.0000 | sin efecto práctico | sin efecto práctico | sin efecto práctico | no |
| sp-100 | db1-acs | rc1-acs | 128 | 128 | 0.032 | -0.108 | 0.173 | 0.6424 | 0.0000 | sin efecto práctico | sin efecto práctico | sin efecto práctico | no |
| sp-100 | db8-hgs+cal | hgs+cal | 128 | 128 | 0.000 | -0.000 | 0.004 | 0.6260 | 0.0000 | sin efecto práctico | sin efecto práctico | sin efecto práctico | no |
| sp-100 | db8-hgs+cal | rc8-hgs+cal | 128 | 128 | -0.000 | -0.023 | 0.000 | 0.0611 | 0.0000 | sin efecto práctico | sin efecto práctico | sin efecto práctico | no |
| sp-100 | km1-acs | acs | 128 | 128 | -0.041 | -0.157 | 0.071 | 0.4485 | 0.0000 | sin efecto práctico | sin efecto práctico | sin efecto práctico | no |
| sp-100 | km1-acs | rc1-acs | 128 | 128 | 0.040 | -0.094 | 0.175 | 0.5411 | 0.0000 | sin efecto práctico | sin efecto práctico | sin efecto práctico | no |
| sp-100 | km8-hgs+cal | hgs+cal | 128 | 128 | 0.000 | 0.000 | 0.000 | 0.4976 | 0.0000 | sin efecto práctico | sin efecto práctico | sin efecto práctico | no |
| sp-100 | km8-hgs+cal | rc8-hgs+cal | 128 | 128 | 0.000 | -0.012 | 0.000 | 0.3114 | 0.0000 | sin efecto práctico | sin efecto práctico | sin efecto práctico | no |
| sp-500 | db8-hgs+cal | hgs+cal | 128 | 119 | 0.152 | -0.211 | 0.453 | 0.3917 | 0.0144 | sin efecto práctico | sin efecto práctico | sin efecto práctico | no |
| sp-500 | db8-hgs+cal | rc8-hgs+cal | 128 | 119 | 0.206 | -0.073 | 0.481 | 0.1537 | 0.0215 | sin efecto práctico | sin efecto práctico | sin efecto práctico | no |
| sp-500 | km8-hgs+cal | hgs+cal | 128 | 119 | -0.038 | -0.443 | 0.296 | 0.8205 | 0.0128 | sin efecto práctico | sin efecto práctico | sin efecto práctico | no |
| sp-500 | km8-hgs+cal | rc8-hgs+cal | 128 | 119 | 0.122 | -0.168 | 0.421 | 0.4105 | 0.0084 | sin efecto práctico | sin efecto práctico | sin efecto práctico | no |

## 4. Etiquetas que cambian

Ninguna etiqueta cambia sin las instancias de ocupación alta (0 de 12 contrastes).

## 5. Procedencia

- Campañas de Olist analizadas: `..\campanas\evaluacion\olist`.
- Remuestreos del bootstrap: 10000. Umbral de pares faltantes del análisis principal: 0.05.
- SHA-256 del código: `sensibilidad_ocupacion_v3.py` c469ab9ae724806cd65a6e91e5770f9b80ed2cddde224d07549d3d45211e1c9a; `analizar_v3.py` 0a2bca8b6b3a34e2fa566d2f172e69db4890dafcc79bdba5403d02c5df9440ac; `olist_datos.py` e10d9b728ea9c65ae7b67c9bcfad2532d12bf252fc71e56621ff94f84d0236ea; `piloto.py` 2a1819985fd6ea652899885838b8e58e2a17ce662e6a59f937f176810a31cea6.
- Datos de Olist leídos, con el SHA-256 que registra el plan: `%USERPROFILE%\CVRP-v3\datos_v3\olist\olist-rio-100-test.npz` aaa8bfeb21c855089b05686ff013dbcb7ad406a4fbc5e05279f4dafb61167e3d; `%USERPROFILE%\CVRP-v3\datos_v3\olist\olist-rio-500-test.npz` f98a3ecb72c88b497d9b7dd22312add89ca03314f4b0b8574952611c52750756; `%USERPROFILE%\CVRP-v3\datos_v3\olist\olist-sp-100-test.npz` aa9966541de16399508f72140c5257775f88ba99eebed265ae55799a6fc7021b; `%USERPROFILE%\CVRP-v3\datos_v3\olist\olist-sp-500-test.npz` cdcc80ae84d80942c66acdd4dbb045ebc2591821b89744c35c49b0c957a32a90.

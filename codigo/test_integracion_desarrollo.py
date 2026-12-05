"""Ensayo técnico temporal de recuperación, análisis y exportación del formato nuevo."""
import csv
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import campana_ampliada as campana
import preparar_ampliacion as preparador


class IntegracionDesarrollo(unittest.TestCase):
    @unittest.skipUnless(os.environ.get("CVRP_INTEGRACION") == "1", "lenta: requiere CVRP_INTEGRACION=1")
    def test_recupera_un_bloque_real_y_exporta_los_resultados_analizados(self):
        # Se reutiliza un caso ya observado. El plan reducido solo sirve para esta prueba.
        name = "X-n106-k14"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "prueba"
            data = preparador.ROOT / "datos"
            manifest = campana.read(data / "procedencia.json")
            local = {r["source"]: data / r["file"] for r in manifest["archivos"]}
            with patch.object(preparador, "DEVELOPMENT", (name,)), \
                    patch.object(preparador, "download", side_effect=lambda url: local[url].read_bytes()):
                preparador.prepare(root, "desarrollo", "acotado", 0.2, "Prueba técnica temporal")
            plan_path = root / "PLAN_CONGELADO.json"
            plan = campana.read(plan_path)
            self.assertTrue({"tomli", "matplotlib"} <= plan["frozen_environment"]["locked_versions"].keys())
            block = plan["blocks"][0]
            count = len(plan["methods"])
            plan.update(campaign="prueba-integracion-temporal", blocks=[block], seeds=[block["seed"]],
                        seconds=[1], primary_budget_seconds=1, expected_stochastic=count,
                        planned_search_seconds=count)
            campana.write(plan_path, plan)

            with patch.object(campana, "commit_block", side_effect=OSError("interrupción de prueba")):
                with self.assertRaisesRegex(OSError, "interrupción de prueba"):
                    campana.run_campaign(root)
            self.assertEqual(len(list((root / "intentos").glob("*/VALIDADO.json"))), 1)
            self.assertFalse((root / "bloques" / block["id"] / "READY.json").exists())
            with patch.object(campana, "launch_block", side_effect=AssertionError("se repitió el bloque")):
                campana.run_campaign(root, resume=True)

            state = campana.read(root / "ESTADO.json")
            self.assertEqual((state["status"], state["completed_blocks"], state["completed_runs"]),
                             ("complete", 1, count))
            analysis = Path(state["analysis"])
            with (analysis / "corridas_al_limite.csv").open(encoding="utf-8", newline="") as stream:
                rows = list(csv.DictReader(stream))
            self.assertCountEqual((row["metodo"] for row in rows), plan["methods"])
            with (analysis / "contrastes.csv").open(encoding="utf-8", newline="") as stream:
                contrasts = list(csv.DictReader(stream))
            self.assertEqual(len(contrasts), len(plan["primary_pairs"]))
            self.assertTrue(all(row["p_holm_4"] == "" for row in contrasts))
            archive_path = Path(state["export"]["path"])
            self.assertEqual(campana.digest(archive_path), state["export"]["sha256"])
            with ZipFile(archive_path) as archive:
                for filename in ("INFORME.md", "corridas_al_limite.csv", "contrastes.csv"):
                    path = analysis / filename
                    self.assertEqual(archive.read(path.relative_to(root).as_posix()), path.read_bytes())
                stored = json.loads(archive.read("PLAN_CONGELADO.json"))
                self.assertEqual(stored["blocks"], [block])


if __name__ == "__main__":
    unittest.main()

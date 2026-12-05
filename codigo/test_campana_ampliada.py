"""Controles de integridad de bloques y unidad de inferencia de la ampliación."""
import json
import errno
import os
from pathlib import Path
from hashlib import sha256
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from analizar_ampliacion import bootstrap, contrasts, holm, signflip
from campana_ampliada import block_data_directory, commit_block, compatible_plan_hashes, digest, single_writer, verified_block, verify_frozen, write
from campana_ampliada import REPORT_FILES, export_campaign
from preparar_ampliacion import DEVELOPMENT, RAW, prepare, read_development_data


class PreparationAndExportControls(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()

    def test_development_data_binds_both_sources_to_the_archived_plan(self):
        directory = self.root / "codigo/datos"
        directory.mkdir(parents=True)
        records, frozen, contents = [], {}, {}
        for name in DEVELOPMENT:
            for suffix, category in ((".vrp", "Instances"), (".sol", "Solutions")):
                filename = name + suffix
                content = filename.encode()
                contents[filename] = content
                (directory / filename).write_bytes(content)
                checksum = sha256(content).hexdigest()
                records.append({"file": filename, "sha256": checksum, "source": f"{RAW}/X/{category}/{filename}"})
                frozen[f"datos/{filename}"] = checksum
        write(directory / "procedencia.json", {"archivos": records})
        frozen["datos/procedencia.json"] = digest(directory / "procedencia.json")
        plan = self.root / "PLAN_CONGELADO.json"
        write(plan, {"instances": list(DEVELOPMENT), "frozen_files_sha256": frozen})
        with patch("preparar_ampliacion.HISTORICAL_PLAN_SHA256", digest(plan)):
            self.assertEqual(read_development_data(directory), contents)
            (directory / (DEVELOPMENT[-1] + ".sol")).write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "hash incompatible"):
                read_development_data(directory)
            write(directory / "procedencia.json", {"archivos": []})
            with self.assertRaisesRegex(ValueError, "manifiesto"):
                read_development_data(directory)
            write(plan, {})
            with self.assertRaisesRegex(ValueError, "plan de los datos"):
                read_development_data(directory)

    def test_incomplete_preparation_does_not_occupy_requested_destination(self):
        destination = self.root / "campaign"

        def interrupted(staged, *args):
            (staged / "partial.txt").write_text("partial", encoding="utf-8")
            raise OSError("interrupted")

        with patch("preparar_ampliacion.prepare_contents", side_effect=interrupted):
            with self.assertRaisesRegex(OSError, "interrupted"):
                prepare(destination, "desarrollo", "respaldo", 0.20, "fixture")
        self.assertFalse(destination.exists())
        destination.mkdir()
        marker = destination / "existing.txt"
        marker.write_text("retain", encoding="utf-8")
        with self.assertRaises(FileExistsError):
            prepare(destination, "desarrollo", "respaldo", 0.20, "fixture")
        self.assertEqual(marker.read_text(encoding="utf-8"), "retain")
        with self.assertRaisesRegex(ValueError, "solo"):
            prepare(self.root / "other", "evaluacion", "respaldo", 0.20, "fixture", local_data=self.root)

    def export_fixture(self):
        code = self.root / "codigo"
        code.mkdir()
        analyzer = code / "analizar_ampliacion.py"
        analyzer.write_text("fixture", encoding="utf-8")
        selection = self.root / "seleccion.json"
        write(selection, {})
        block = {"id": "one", "index": 0}
        directory = self.root / "bloques/one"
        (directory / "20s").mkdir(parents=True)
        files = {}
        for name in ("20s/corrida.json", "20s/soluciones.jsonl"):
            (directory / name).write_text("evidence", encoding="utf-8")
            files[name] = digest(directory / name)
        plan = {"schema_version": 2, "blocks": [block], "instances": [], "seconds": [20],
                "frozen_files_sha256": {analyzer.name: digest(analyzer)}, "selection_sha256": digest(selection)}
        write(self.root / "PLAN_CONGELADO.json", plan)
        plan_hash = digest(self.root / "PLAN_CONGELADO.json")
        write(directory / "READY.json", {"block": block, "plan_sha256": plan_hash, "files_sha256": files})
        analysis = self.root / "analisis/result"
        analysis.mkdir(parents=True)
        for name in REPORT_FILES:
            (analysis / name).write_bytes(name.encode())
        write(analysis / "procedencia_analisis.json", {"plan_sha256": plan_hash,
              "analizador_sha256": digest(analyzer), "blocks_sha256": {"one": digest(directory / "READY.json")},
              "inputs_sha256": {str(directory / name): checksum for name, checksum in files.items()},
              "outputs_sha256": {name: digest(analysis / name) for name in REPORT_FILES}})
        return analysis, plan_hash, directory

    def test_zip_contains_only_confirmed_results_and_current_report(self):
        analysis, plan_hash, directory = self.export_fixture()
        (directory / "partial.txt").write_text("partial", encoding="utf-8")
        result = export_campaign(self.root, analysis, plan_hash)
        with ZipFile(result["path"]) as archive:
            self.assertIn("analisis/result/INFORME.md", archive.namelist())
            self.assertNotIn("bloques/one/partial.txt", archive.namelist())

    def test_zip_rejects_changed_reports_data_or_plan_without_publishing(self):
        analysis, plan_hash, directory = self.export_fixture()
        for path in (analysis / "INFORME.md", directory / "20s/soluciones.jsonl", self.root / "PLAN_CONGELADO.json"):
            with self.subTest(path=path):
                original = path.read_bytes()
                path.write_bytes(original + b" ")
                with self.assertRaises(ValueError):
                    export_campaign(self.root, analysis, plan_hash)
                self.assertFalse(list((self.root / "exports").glob("*.zip")))
                path.write_bytes(original)


class IntegrityControls(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

    def test_only_one_controller_can_write(self):
        with single_writer(self.root):
            with self.assertRaises(RuntimeError):
                with single_writer(self.root):
                    pass
        with single_writer(self.root):
            pass

    def test_active_worker_prevents_second_worker(self):
        with single_writer(self.root, "worker.lock"):
            with self.assertRaises(RuntimeError):
                with single_writer(self.root, "worker.lock"):
                    pass

    def test_partial_block_never_counts_as_complete(self):
        block = {"id": "block-0", "index": 0}
        directory = self.root / "bloques/block-0"
        directory.mkdir(parents=True)
        (directory / "soluciones.jsonl").write_text("partial", encoding="utf-8")
        self.assertIsNone(verified_block(self.root, block, "plan"))

    def test_modified_confirmed_routes_are_rejected(self):
        block = {"id": "block-0", "index": 0}
        directory = self.root / "bloques/block-0"
        directory.mkdir(parents=True)
        routes = directory / "soluciones.jsonl"
        routes.write_text("verified routes", encoding="utf-8")
        write(directory / "READY.json", {"plan_sha256": "plan", "block": block,
              "files_sha256": {"soluciones.jsonl": digest(routes)}, "runs": 15})
        self.assertEqual(verified_block(self.root, block, "plan")["runs"], 15)
        routes.write_text("modified routes", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "dañado"):
            verified_block(self.root, block, "plan")

    def test_block_from_other_plan_is_rejected(self):
        block = {"id": "block-0"}
        directory = self.root / "bloques/block-0"
        directory.mkdir(parents=True)
        write(directory / "READY.json", {"plan_sha256": "old", "block": block, "files_sha256": {}})
        with self.assertRaisesRegex(ValueError, "identidad"):
            verified_block(self.root, block, "new")

    def test_frozen_code_change_is_rejected(self):
        (self.root / "codigo").mkdir()
        code = self.root / "codigo/solver.py"
        code.write_text("frozen", encoding="utf-8")
        selection = self.root / "seleccion.json"
        selection.write_text("{}", encoding="utf-8")
        plan = {"frozen_files_sha256": {"solver.py": digest(code)}, "selection_sha256": digest(selection)}
        verify_frozen(self.root, plan)
        code.write_text("tuned after evaluation", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "congelados"):
            verify_frozen(self.root, plan)

    def test_temporarily_locked_progress_retries_without_losing_old_json(self):
        path = self.root / "progreso.json"
        write(path, {"completed": 14})
        real_replace = os.replace
        observations = []

        def replace(source, destination):
            observations.append(json.loads(path.read_text(encoding="utf-8")))
            if len(observations) < 3:
                raise PermissionError(errno.EACCES, "Windows sharing violation")
            return real_replace(source, destination)

        with patch("campana_ampliada.os.replace", side_effect=replace), patch("campana_ampliada.time.sleep"):
            write(path, {"completed": 15})
        self.assertEqual(observations, [{"completed": 14}] * 3)
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), {"completed": 15})

    def test_persistent_lock_is_reported_and_preserves_previous_value(self):
        path = self.root / "progreso.json"
        write(path, {"completed": 14})
        with patch("campana_ampliada.os.replace", side_effect=PermissionError("locked")), patch(
            "campana_ampliada.time.monotonic", side_effect=[0, 11]
        ):
            with self.assertRaises(PermissionError):
                write(path, {"completed": 15})
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), {"completed": 14})

    def test_non_permission_io_error_is_not_hidden(self):
        with patch("campana_ampliada.os.replace", side_effect=OSError(errno.ENOSPC, "disk full")):
            with self.assertRaises(OSError):
                write(self.root / "progreso.json", {})

    @unittest.skipUnless(os.name == "nt", "Windows sharing regression")
    def test_real_windows_reader_allows_writer_to_recover_after_close(self):
        import ctypes
        from ctypes import wintypes
        path = self.root / "progreso.json"
        write(path, {"completed": 14})
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                                      wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
        kernel.CreateFileW.restype = wintypes.HANDLE
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        handle = kernel.CreateFileW(str(path), 0x80000000, 1, None, 3, 0x80, None)
        if handle == ctypes.c_void_p(-1).value:
            raise ctypes.WinError(ctypes.get_last_error())
        errors = []

        def writer():
            try:
                write(path, {"completed": 15})
            except BaseException as error:
                errors.append(error)

        thread = threading.Thread(target=writer)
        thread.start()
        try:
            time.sleep(0.12)
            self.assertTrue(thread.is_alive())
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), {"completed": 14})
        finally:
            kernel.CloseHandle(handle)
        thread.join(timeout=3)
        self.assertFalse(thread.is_alive())
        self.assertEqual(errors, [])
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), {"completed": 15})

    def amendment(self, alter_design=False):
        previous = {"instances": ["one"], "seeds": [101], "frozen_files_sha256": {"campana_ampliada.py": "old"}}
        write(self.root / "previous.json", previous)
        current = {**previous, "frozen_files_sha256": {"campana_ampliada.py": "new"},
                   "technical_amendments": [{"previous_plan_file": "previous.json",
                    "previous_plan_sha256": digest(self.root / "previous.json"), "changed_files": ["campana_ampliada.py"]}]}
        if alter_design:
            current["seeds"] = [101, 102]
        write(self.root / "PLAN_CONGELADO.json", current)
        return previous, current

    def test_documented_technical_revision_accepts_historical_plan(self):
        previous, current = self.amendment()
        self.assertIn(digest(self.root / "previous.json"), compatible_plan_hashes(self.root, current))

    def test_technical_revision_cannot_change_seeds(self):
        previous, current = self.amendment(alter_design=True)
        with self.assertRaisesRegex(ValueError, "diseño científico"):
            compatible_plan_hashes(self.root, current)

    def test_technical_revision_cannot_change_optimizer_sources(self):
        previous, current = self.amendment()
        current["frozen_files_sha256"]["piloto.py"] = "changed optimizer"
        current["technical_amendments"][0]["changed_files"].append("piloto.py")
        with self.assertRaisesRegex(ValueError, "fuentes"):
            compatible_plan_hashes(self.root, current)

    def publication_fixture(self):
        block = {"id": "block-0", "index": 0}
        attempt = self.root / "intentos/block-0-attempt"
        attempt.mkdir(parents=True)
        raw = attempt / "2s/soluciones.jsonl"
        raw.parent.mkdir()
        raw.write_text("preserved validated rows\n", encoding="utf-8")
        write(attempt / "VALIDADO.json", {"runs": 6, "trace_without_routes": 0,
              "inputs_sha256": {str(raw): digest(raw)}})
        return block, attempt, raw

    def test_publication_never_renames_directories_and_retains_source(self):
        block, attempt, raw = self.publication_fixture()
        with patch.object(Path, "rename", side_effect=PermissionError("Windows directory locked")):
            receipt = commit_block(self.root, block, attempt, "plan")
        data = block_data_directory(self.root, block, receipt)
        self.assertEqual((data / "2s/soluciones.jsonl").read_bytes(), raw.read_bytes())
        self.assertTrue(attempt.exists())
        self.assertEqual(verified_block(self.root, block, "plan")["runs"], 6)

    def test_failed_copy_never_publishes_ready_and_retry_preserves_partial(self):
        block, attempt, raw = self.publication_fixture()
        with patch("campana_ampliada.shutil.copy2", side_effect=OSError("copy interrupted")):
            with self.assertRaises(OSError):
                commit_block(self.root, block, attempt, "plan")
        self.assertIsNone(verified_block(self.root, block, "plan"))
        directory = self.root / "bloques/block-0"
        incomplete = set(directory.iterdir())
        receipt = commit_block(self.root, block, attempt, "plan")
        self.assertTrue(incomplete.issubset(set(directory.iterdir())))
        self.assertNotIn(block_data_directory(self.root, block, receipt), incomplete)

    def test_publication_rejects_inputs_modified_after_validation(self):
        block, attempt, raw = self.publication_fixture()
        raw.write_text("modified result", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "cambió"):
            commit_block(self.root, block, attempt, "plan")
        self.assertIsNone(verified_block(self.root, block, "plan"))

    def test_copied_raw_input_tampering_is_detected(self):
        block, attempt, raw = self.publication_fixture()
        receipt = commit_block(self.root, block, attempt, "plan")
        data = block_data_directory(self.root, block, receipt)
        (data / "2s/soluciones.jsonl").write_text("tampered", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "dañado"):
            verified_block(self.root, block, "plan")

    def test_copy_rejects_changes_made_after_the_attempt_hash_was_checked(self):
        import shutil
        block, attempt, raw = self.publication_fixture()
        real_copy = shutil.copy2

        def copy_after_change(source, destination):
            if source == raw.resolve():
                raw.write_text("changed just before copy", encoding="utf-8")
            return real_copy(source, destination)

        with patch("campana_ampliada.shutil.copy2", side_effect=copy_after_change):
            with self.assertRaisesRegex(ValueError, "Copia de bloque incompatible"):
                commit_block(self.root, block, attempt, "plan")
        self.assertIsNone(verified_block(self.root, block, "plan"))

    def test_legacy_layout_remains_readable_and_path_escape_rejected(self):
        block = {"id": "block-0"}
        expected = (self.root / "bloques/block-0").resolve()
        self.assertEqual(block_data_directory(self.root, block, {}), expected)
        with self.assertRaisesRegex(ValueError, "salen"):
            block_data_directory(self.root, block, {"data_directory": "../../elsewhere"})

    @unittest.skipUnless(os.name == "nt", "Windows directory sharing regression")
    def test_publication_succeeds_with_a_real_windows_reader_blocking_directory_move(self):
        import ctypes
        from ctypes import wintypes
        block, attempt, raw = self.publication_fixture()
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                                      wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
        kernel.CreateFileW.restype = wintypes.HANDLE
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        handle = kernel.CreateFileW(str(raw), 0x80000000, 1, None, 3, 0x80, None)
        if handle == ctypes.c_void_p(-1).value:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            with self.assertRaises(PermissionError):
                attempt.rename(self.root / "must-not-move")
            receipt = commit_block(self.root, block, attempt, "plan")
            self.assertEqual(verified_block(self.root, block, "plan")["runs"], 6)
            self.assertTrue(attempt.exists())
        finally:
            kernel.CloseHandle(handle)


class StatisticalControls(unittest.TestCase):
    def test_exact_signflip_and_all_ties(self):
        self.assertEqual(signflip([1, 1, 1]), 0.25)
        self.assertEqual(signflip([0, 0, 0]), 1)
        self.assertEqual(signflip([1, -1]), 1)

    def test_holm_preserves_input_order(self):
        self.assertEqual(holm([0.04, 0.01, 0.03, 0.2]), [0.09, 0.04, 0.09, 0.2])

    def test_bootstrap_reproducible_and_constant(self):
        self.assertEqual(bootstrap([0.5] * 12, "key", repetitions=100), [0.5, 0.5])
        self.assertEqual(bootstrap([1, 0, -1], "same", repetitions=100),
                         bootstrap([1, 0, -1], "same", repetitions=100))

    def test_seeds_are_averaged_before_instance_inference(self):
        plan = {"instances": ["one", "two"], "seeds": list(range(10)), "seconds": [20],
                "primary_budget_seconds": 20, "primary_pairs": [["kmeans-hgs", "hgs"]]}
        rows = []
        for name, candidate_cost in (("one", 90), ("two", 110)):
            for seed in plan["seeds"]:
                for method, cost in (("hgs", 100), ("kmeans-hgs", candidate_cost), ("acs", 120)):
                    rows.append({"presupuesto": 20, "instancia": name, "metodo": method, "semilla": seed,
                                 "factible_al_limite": True, "costo_al_limite": cost, "brecha_al_limite_pct": cost - 90})
        with patch("analizar_ampliacion.bootstrap", return_value=[-1, 1]):
            result, units = contrasts(rows, plan)
        primary = [row for row in result if row["primario"]][0]
        self.assertEqual(primary["n_instancias"], 2)
        self.assertEqual(primary["n_pares"], 20)
        self.assertEqual(primary["score_medio_por_instancia"], 0)
        self.assertEqual(primary["p_bilateral_signflip"], 1)
        self.assertEqual([r["score_medio"] for r in units if r["metodo"] == "kmeans-hgs"], [1, -1])


if __name__ == "__main__":
    unittest.main()

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CHECKER = ROOT / "translate-native" / "scripts" / "check_diacritics.py"


def run_checker(text: str, language: str) -> subprocess.CompletedProcess[str]:
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "sample.md"
        path.write_text(text, encoding="utf-8")
        return subprocess.run(
            [sys.executable, str(CHECKER), "--language", language, str(path)],
            capture_output=True,
            check=False,
            text=True, encoding="utf-8",
        )


class DiacriticsCheckerTests(unittest.TestCase):
    def test_correct_multilingual_text_passes(self) -> None:
        result = run_checker(
            "Schöne Grüße. Göteborg. Español. Čeština. São Paulo.", "all"
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_german_transliterations_fail(self) -> None:
        result = run_checker("Schoene Gruesse und vollstaendig geprueft.", "de")
        self.assertEqual(result.returncode, 1)
        self.assertIn("schoen", result.stdout.casefold())
        self.assertIn("vollstaendig", result.stdout.casefold())

    def test_short_german_response_folding_fails(self) -> None:
        result = run_checker("Das waere richtig und zuverlaessig.", "de-DE")
        self.assertEqual(result.returncode, 1)
        self.assertIn("waere", result.stdout.casefold())

    def test_short_swedish_response_folding_fails(self) -> None:
        result = run_checker("Det ar bra for dig pa en vanlig dag.", "sv-SE")
        self.assertEqual(result.returncode, 1)
        self.assertIn("det ar", result.stdout.casefold())
        self.assertIn("for dig", result.stdout.casefold())

    def test_legitimate_swedish_flod_is_not_mistaken_for_flode(self) -> None:
        result = run_checker("Nilen är en flod.", "sv-SE")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_spanish_transliterations_fail(self) -> None:
        result = run_checker("Informacion para el senor en esta pagina.", "es")
        self.assertEqual(result.returncode, 1)
        self.assertIn("informacion", result.stdout.casefold())
        self.assertIn("pagina", result.stdout.casefold())

    def test_czech_transliterations_fail(self) -> None:
        result = run_checker("Cestina a Dvorak.", "cs")
        self.assertEqual(result.returncode, 1)
        self.assertIn("cestina", result.stdout.casefold())
        self.assertIn("dvorak", result.stdout.casefold())

    def test_technical_spans_are_ignored(self) -> None:
        result = run_checker(
            "Der Bezeichner `schoen_fuer_api` und "
            "https://example.com/fuer-dich bleiben exakt.",
            "de",
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_language_without_diacritics_rules_is_explained_and_passes(self) -> None:
        result = run_checker("Plain English text without special marks.", "en")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("no deterministic diacritics rules", result.stdout)
        self.assertIn("native-orthography review is still required", result.stdout)

    def test_unknown_bcp47_tag_still_runs_unicode_check(self) -> None:
        result = run_checker("Clean text.", "x-test")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("x-test", result.stdout)

    def test_cli_outputs_utf8_under_forced_cp1252_environment(self) -> None:
        forced_env = {
            key: value
            for key, value in os.environ.items()
            if key.upper() != "PYTHONUTF8"
        }
        forced_env["PYTHONIOENCODING"] = "cp1252"
        with tempfile.TemporaryDirectory() as directory:
            czech_path = Path(directory) / "czech.md"
            czech_path.write_text("Cestina a Dvorak.\n", encoding="utf-8")
            czech = subprocess.run(
                [sys.executable, str(CHECKER), "--language", "cs", str(czech_path)],
                env=forced_env,
                capture_output=True,
                check=False,
            )
            self.assertEqual(czech.returncode, 1)
            self.assertEqual(czech.stderr, b"")
            czech_stdout = czech.stdout.decode("utf-8", errors="strict")
            self.assertIn("cestina", czech_stdout.casefold())
            self.assertIn("čeština", czech_stdout.casefold())

            spanish_path = Path(directory) / "spanish.md"
            spanish_path.write_text("Informacion para el senor en esta pagina.\n", encoding="utf-8")
            spanish = subprocess.run(
                [sys.executable, str(CHECKER), "--language", "es", str(spanish_path)],
                env=forced_env,
                capture_output=True,
                check=False,
            )
            self.assertEqual(spanish.returncode, 1)
            self.assertEqual(spanish.stderr, b"")
            spanish_stdout = spanish.stdout.decode("utf-8", errors="strict")
            self.assertIn("informacion", spanish_stdout.casefold())
            self.assertIn("información", spanish_stdout.casefold())


if __name__ == "__main__":
    unittest.main()

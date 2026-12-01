from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SERVER = ROOT / "translate-native" / "scripts" / "blun_language_guard.py"
SPEC = importlib.util.spec_from_file_location("blun_language_guard", SERVER)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)

RESPONSE_BINDING = {
    "response_session_sha256": "b" * 64,
    "response_session_epoch_sha256": "c" * 64,
    "response_agent_sha256": "d" * 64,
    "response_guard_boot_sha256": "e" * 64,
}


class LanguageGuardMCPTests(unittest.TestCase):
    @staticmethod
    def _attestations() -> dict[str, bool]:
        return {name: True for name in (
            "meaning", "completeness", "precision", "nativeness",
            "locale_fit", "integrity", "orthography",
        )}
    def test_valid_swedish_passes_deterministic_gate(self) -> None:
        report = MODULE.validate_text(
            "Du väljer modell själv – eller låter BLUN automatiskt välja den modell som passar bäst för uppgiften.",
            "sv-SE",
        )
        self.assertEqual(report["status"], "PASS")

    def test_release_delegates_to_isolated_service_when_configured(self) -> None:
        previous = MODULE.SERVICE_ENDPOINT
        MODULE.SERVICE_ENDPOINT = "unix:/guard.sock"
        try:
            with mock.patch.dict(os.environ, {"BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW": "1"}), mock.patch.object(
                MODULE.SERVICE_CLIENT,
                "call_guard_service",
                return_value={"status": "PASS", "release_allowed": True, "release_token": "blg6.test"},
            ) as service_call:
                report = MODULE.release_response({
                    "target_text": "Natürlich ist das möglich.",
                    "language": "de-DE",
                    "attestations": {"nativeness": True, "orthography": True},
                })
            self.assertTrue(report["release_allowed"])
            request = service_call.call_args.args[1]
            self.assertEqual(request["operation"], "release")
            self.assertEqual(request["task_kind"], "response")
            self.assertEqual(request["source_text"], "")
        finally:
            MODULE.SERVICE_ENDPOINT = previous

    def test_isolated_service_failure_never_falls_back_to_local_signing(self) -> None:
        previous = MODULE.SERVICE_ENDPOINT
        MODULE.SERVICE_ENDPOINT = "unix:/guard.sock"
        try:
            with mock.patch.dict(os.environ, {"BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW": "1"}), mock.patch.object(
                MODULE.SERVICE_CLIENT,
                "call_guard_service",
                side_effect=MODULE.SERVICE_CLIENT.GuardServiceError("offline"),
            ):
                report = MODULE.release_response({
                    "target_text": "Natürlich ist das möglich.",
                    "language": "de-DE",
                    "attestations": {"nativeness": True, "orthography": True},
                })
            self.assertFalse(report["release_allowed"])
            self.assertEqual(report["reason"], "isolated-guard-unavailable")
        finally:
            MODULE.SERVICE_ENDPOINT = previous

    @unittest.skipIf(os.name == "nt", "POSIX link test")
    def test_isolated_service_rejects_a_linked_token_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            token = root / "service.token"
            token.write_text("s" * 64 + "\n", encoding="ascii")
            token.chmod(0o600)
            linked = root / "linked.token"
            linked.symlink_to(token)
            previous_endpoint = MODULE.SERVICE_ENDPOINT
            previous_file = MODULE.SERVICE_TOKEN_FILE
            MODULE.SERVICE_ENDPOINT = "unix:/guard.sock"
            MODULE.SERVICE_TOKEN_FILE = str(linked)
            try:
                with mock.patch.dict(os.environ, {"BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW": "1"}):
                    report = MODULE.release_response({
                        "target_text": "Natürlich bleibt der Dienst geschlossen.",
                        "language": "de-DE",
                        "attestations": {"nativeness": True, "orthography": True},
                    })
            finally:
                MODULE.SERVICE_ENDPOINT = previous_endpoint
                MODULE.SERVICE_TOKEN_FILE = previous_file
            self.assertFalse(report["release_allowed"])
            self.assertEqual(report["reason"], "isolated-guard-unavailable")
            self.assertIn("regular file", report["error"])

    def test_initialize_injects_mandatory_output_and_translation_instructions(self) -> None:
        response = MODULE.handle_message({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
        assert response is not None
        instructions = response["result"]["instructions"]
        self.assertIn("release_response", instructions)
        self.assertIn("translate-native skill/plugin", instructions)
        self.assertIn("release_translation", instructions)
        self.assertIn("rewrite_text", instructions)
        self.assertIn("one-time rewrite context", instructions)

    def test_mcp_advertises_translate_native_prompt(self) -> None:
        listed = MODULE.handle_message({"jsonrpc": "2.0", "id": 1, "method": "prompts/list"})
        assert listed is not None
        self.assertEqual(listed["result"]["prompts"][0]["name"], "translate-native")
        fetched = MODULE.handle_message({
            "jsonrpc": "2.0", "id": 2, "method": "prompts/get",
            "params": {"name": "translate-native"},
        })
        assert fetched is not None
        self.assertIn("release_translation", fetched["result"]["messages"][0]["content"]["text"])
        self.assertIn("rewrite_text", fetched["result"]["messages"][0]["content"]["text"])

    def test_rewrite_tool_requires_trusted_host_context_and_identity(self) -> None:
        tool = next(item for item in MODULE.TOOLS if item["name"] == "rewrite_text")
        required = set(tool["inputSchema"]["required"])
        self.assertTrue({"rewrite_context_token", "session_id", "session_epoch", "agent_id"} <= required)
        self.assertFalse(tool["inputSchema"]["additionalProperties"])

    def test_release_response_blocks_damaged_german_answer(self) -> None:
        report = MODULE.release_response_verified({
            "target_text": "Haendler pruefen taeglich die Qualitaet im Buero.",
            "language": "de-DE",
            "attestations": {"nativeness": True, "orthography": True},
        }, "a" * 64, RESPONSE_BINDING)
        self.assertFalse(report["release_allowed"])
        self.assertIn("ascii-folding-pressure", {finding["code"] for finding in report["findings"]})

    def test_release_response_blocks_short_folded_german_and_swedish(self) -> None:
        cases = (
            ("Das waere richtig.", "de-DE"),
            ("Det ar bra for dig.", "sv-SE"),
        )
        for target, language in cases:
            with self.subTest(language=language):
                report = MODULE.release_response_verified({
                    "target_text": target,
                    "language": language,
                    "attestations": {"nativeness": True, "orthography": True},
                }, "a" * 64, RESPONSE_BINDING)
                self.assertFalse(report["release_allowed"])
                self.assertIn(
                    "suspected-ascii-substitution",
                    {finding["code"] for finding in report["findings"]},
                )

    def test_release_response_requires_exact_language_and_host_review(self) -> None:
        report = MODULE.release_response_verified({
            "target_text": "Natürlich ist das möglich.",
            "language": "auto",
            "attestations": {"orthography": True},
        }, "a" * 64, RESPONSE_BINDING)
        self.assertFalse(report["release_allowed"])
        self.assertEqual(
            {"exact-language-required"},
            {finding["code"] for finding in report["findings"]},
        )

    def test_response_receipt_is_purpose_bound(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        MODULE.KEY_PATH = Path(temporary.name) / "signing.key"
        target = "Natürlich ist das möglich."
        report = MODULE.release_response_verified({
            "target_text": target,
            "language": "de-DE",
            "attestations": {"nativeness": True, "orthography": True},
        }, "a" * 64, RESPONSE_BINDING)
        self.assertTrue(report["release_allowed"], report)
        key = MODULE.QUALITY.load_or_create_key(MODULE.KEY_PATH)
        response_check = MODULE.QUALITY.verify_receipt(
            report["release_token"], "", target, "de-DE", key, purpose="response",
        )
        translation_check = MODULE.QUALITY.verify_receipt(
            report["release_token"], "", target, "de-DE", key, purpose="translation",
        )
        self.assertTrue(response_check["valid"])
        self.assertFalse(translation_check["valid"])

    def test_ascii_swedish_is_blocked(self) -> None:
        # Angel regression: real BLUN product copy, wholesale ASCII-folded,
        # deliberately avoiding the checker's tiny Swedish substitution list.
        report = MODULE.validate_text(
            ("BLUN samlar kraftfulla AI-modeller med kompletta arbetsytor for appar, "
             "webbplatser, mjukvaruutveckling, sprak, bilder och automatiserade floden. "
             "I stallet for att oppna ett nytt verktyg for varje steg samverkar modeller, "
             "agenter, API:er och MCP-servrar pa en gemensam europeisk plattform. ") * 2,
            "sv-SE",
        )
        self.assertEqual(report["status"], "BLOCK")
        self.assertIn("missing-language-character-profile", {finding["code"] for finding in report["findings"]})

    def test_masked_technical_spans_do_not_make_short_prose_long(self) -> None:
        report = MODULE.validate_text(
            "Kort text. https://example.com/" + "path/" * 100,
            "sv-SE",
        )
        self.assertNotIn(
            "missing-language-character-profile",
            {finding["code"] for finding in report["findings"]},
        )

    def test_native_characters_in_complete_text_disprove_wholesale_folding(self) -> None:
        report = MODULE.validate_text(
            ("Kort svensk text utan ovanliga tecken. " * 8) + "`värde`",
            "sv-SE",
        )
        self.assertNotIn(
            "missing-language-character-profile",
            {finding["code"] for finding in report["findings"]},
        )

    def test_long_page_release_completes_within_one_second(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        MODULE.KEY_PATH = Path(temporary.name) / "signing.key"
        target = ("BLUN samlar kraftfulla AI-modeller med kompletta arbetsytor för appar, "
                  "webbplatser, språk, bilder och automatiserade flöden. ") * 60
        started = time.perf_counter()
        report = MODULE.release_translation({
            "source_text": "BLUN combines powerful AI models and complete workspaces. " * 120,
            "target_text": target,
            "language": "sv-SE",
            "attestations": {name: True for name in (
                "meaning", "completeness", "precision", "nativeness",
                "locale_fit", "integrity", "orthography",
            )},
        })
        self.assertLess(time.perf_counter() - started, 1.0)
        self.assertTrue(report["release_allowed"])

    def test_mcp_accepts_utf8_bom(self) -> None:
        request = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}) + "\n"
        result = subprocess.run(
            [sys.executable, str(SERVER), "serve"], input="\ufeff" + request,
            text=True, encoding="utf-8", capture_output=True, check=False, timeout=5,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("release_translation", result.stdout)

    def test_mcp_accepts_utf8_bom_and_unicode_output_under_forced_cp1252_environment(self) -> None:
        forced_env = {
            key: value
            for key, value in os.environ.items()
            if key.upper() != "PYTHONUTF8"
        }
        forced_env["PYTHONIOENCODING"] = "cp1252"
        request = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}) + "\n"
        result = subprocess.run(
            [sys.executable, str(SERVER), "serve"],
            input=("\ufeff" + request).encode("utf-8"),
            env=forced_env,
            capture_output=True,
            check=False,
            timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8", errors="replace"))
        stdout = result.stdout.decode("utf-8", errors="strict")
        payload = json.loads(stdout.splitlines()[0])
        self.assertIn("result", payload)
        self.assertIn("release_translation", stdout)
        self.assertIn("¿", stdout)

    def test_mcp_server_info_version_matches_root_version_file(self) -> None:
        expected = (ROOT / "VERSION").read_text(encoding="utf-8-sig").strip()
        self.assertEqual(MODULE.VERSION, expected)
        self.assertEqual(MODULE.QUALITY.VERSION, expected)
        request = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}) + "\n"
        result = subprocess.run(
            [sys.executable, str(SERVER), "serve"],
            input=request,
            text=True, encoding="utf-8",
            capture_output=True,
            check=False,
            timeout=5,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        response = json.loads(result.stdout.splitlines()[0])
        self.assertEqual(response["result"]["serverInfo"]["version"], expected)

    def test_load_version_prefers_skill_local_version_and_ignores_foreign_parent_version(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            skills_root = Path(directory) / ".claude" / "skills"
            skill_copy = skills_root / "translate-native"
            shutil.copytree(ROOT / "translate-native", skill_copy)
            (skills_root / "VERSION").write_text("9.9.9-foreign\n", encoding="utf-8")
            (skill_copy / "VERSION").write_text("6.199.0\n", encoding="utf-8")

            request = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}) + "\n"
            result = subprocess.run(
                [sys.executable, str(skill_copy / "scripts" / "blun_language_guard.py"), "serve"],
                input=request,
                text=True, encoding="utf-8",
                capture_output=True,
                check=False,
                timeout=10,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            response = json.loads(result.stdout.splitlines()[0])
            self.assertEqual(response["result"]["serverInfo"]["version"], "6.199.0")

            quality_probe = subprocess.run(
                [
                    sys.executable,
                    "-c",
                    (
                        "import importlib.util, pathlib, sys; "
                        "p = pathlib.Path(sys.argv[1]); "
                        "spec = importlib.util.spec_from_file_location('lq_copy', p); "
                        "mod = importlib.util.module_from_spec(spec); "
                        "spec.loader.exec_module(mod); "
                        "print(mod.VERSION)"
                    ),
                    str(skill_copy / "scripts" / "language_quality.py"),
                ],
                text=True, encoding="utf-8",
                capture_output=True,
                check=False,
                timeout=10,
            )
            self.assertEqual(quality_probe.returncode, 0, quality_probe.stderr)
            self.assertEqual(quality_probe.stdout.strip(), "6.199.0")

            # Without a skill-local VERSION, an unrelated parent VERSION (not a repo root) must not win.
            (skill_copy / "VERSION").unlink()
            unversioned_mcp = subprocess.run(
                [sys.executable, str(skill_copy / "scripts" / "blun_language_guard.py"), "serve"],
                input=request,
                text=True, encoding="utf-8",
                capture_output=True,
                check=False,
                timeout=10,
            )
            self.assertEqual(unversioned_mcp.returncode, 0, unversioned_mcp.stderr)
            unversioned_resp = json.loads(unversioned_mcp.stdout.splitlines()[0])
            self.assertEqual(unversioned_resp["result"]["serverInfo"]["version"], "0.0.0-unversioned")

            unversioned_quality = subprocess.run(
                [
                    sys.executable,
                    "-c",
                    (
                        "import importlib.util, pathlib, sys; "
                        "p = pathlib.Path(sys.argv[1]); "
                        "spec = importlib.util.spec_from_file_location('lq_copy2', p); "
                        "mod = importlib.util.module_from_spec(spec); "
                        "spec.loader.exec_module(mod); "
                        "print(mod.VERSION)"
                    ),
                    str(skill_copy / "scripts" / "language_quality.py"),
                ],
                text=True, encoding="utf-8",
                capture_output=True,
                check=False,
                timeout=10,
            )
            self.assertEqual(unversioned_quality.returncode, 0, unversioned_quality.stderr)
            self.assertEqual(unversioned_quality.stdout.strip(), "0.0.0-unversioned")

    def test_mcp_starts_from_isolated_installed_scripts_layout(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            installed_scripts = Path(directory) / "scripts"
            shutil.copytree(SERVER.parent, installed_scripts)
            request = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}) + "\n"
            result = subprocess.run(
                [sys.executable, str(installed_scripts / "blun_language_guard.py"), "serve"],
                input=request,
                text=True, encoding="utf-8",
                capture_output=True,
                check=False,
                timeout=5,
            )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("release_translation", result.stdout)

    def test_non_nfc_text_is_blocked(self) -> None:
        report = MODULE.validate_text("Cafe\u0301", "fr-FR")
        self.assertEqual(report["status"], "BLOCK")
        self.assertEqual(report["findings"][0]["code"], "unicode-not-nfc")

    def test_short_swedish_title_requires_native_review(self) -> None:
        report = MODULE.validate_text("Bygg appar snabbare", "sv-SE", content_type="title")
        self.assertEqual(report["status"], "REVIEW_REQUIRED")
        self.assertFalse(report["release_allowed"])

    def test_real_ascii_folded_blun_seo_copy_never_auto_passes(self) -> None:
        for candidate, content_type in (
            ("BLUN Imagine – bildgenerering och bildbearbetning", "title"),
            ("Skapa bilder, redigera material och bygg visuella arbetsfloden med BLUN Imagine.", "meta_description"),
        ):
            with self.subTest(candidate=candidate):
                report = MODULE.validate_text(candidate, "sv-SE", content_type=content_type)
                self.assertEqual(report["status"], "REVIEW_REQUIRED")
                self.assertFalse(report["release_allowed"])

    def test_short_title_with_native_character_still_requires_review(self) -> None:
        report = MODULE.validate_text("Bygg bättre appar", "sv-SE", content_type="title")
        self.assertEqual(report["status"], "REVIEW_REQUIRED")

    def test_self_attestation_cannot_bypass_ascii_folding_pressure(self) -> None:
        damaged = (
            "Haendler pruefen taeglich die Qualitaet im Buero. "
            "Jeder Kaeufer erhaelt Zugang zum Gebaeude."
        )
        cases = (
            {"content_type": "title", "short_text_reviewed": False},
            {"content_type": "title", "short_text_reviewed": True},
            {"content_type": "prose"},
        )
        for policy in cases:
            with self.subTest(policy=policy):
                report = MODULE.release_translation({
                    "source_text": "Dealers check quality every day.",
                    "target_text": damaged,
                    "language": "de-DE",
                    "attestations": self._attestations(),
                    **policy,
                })
                self.assertEqual(report["status"], "BLOCK")
                self.assertFalse(report["release_allowed"])
                self.assertIn("ascii-folding-pressure", {finding["code"] for finding in report["findings"]})

    def test_clean_reviewed_german_control_can_pass(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        MODULE.KEY_PATH = Path(temporary.name) / "signing.key"
        report = MODULE.release_translation({
            "source_text": "Dealers check quality every day.",
            "target_text": (
                "Händler prüfen täglich die Qualität im Büro. "
                "Jeder Käufer erhält Zugang zum Gebäude."
            ),
            "language": "de-DE",
            "content_type": "title",
            "short_text_reviewed": True,
            "attestations": self._attestations(),
        })
        self.assertTrue(report["release_allowed"], report)

    def test_native_german_uell_words_do_not_create_ascii_folding_pressure(self) -> None:
        # Regression: the old raw ``ue`` count blocked this native paragraph
        # because its twelve legitimate -uell sequences outnumbered its eleven
        # umlauts. Umlaut density is not evidence that a text is correct or
        # incorrect; the candidate sequence must itself be plausible folding.
        target = (
            "Die aktuelle, individuelle, virtuelle, visuelle, manuelle, eventuelle, "
            "sexuelle, kontextuelle, punktuelle, aktuelle, individuelle und virtuelle "
            "Lösung ist zuverlässig, gründlich, vollständig, höflich, präzise, "
            "verständlich, übersichtlich, natürlich, möglich und schön."
        )
        self.assertEqual(sum(target.count(character) for character in "äöüÄÖÜ"), 11)
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        MODULE.KEY_PATH = Path(temporary.name) / "signing.key"
        report = MODULE.release_response_verified({
            "target_text": target,
            "language": "de-DE",
            "attestations": {"nativeness": True, "orthography": True},
        }, "a" * 64, RESPONSE_BINDING)
        self.assertTrue(report["release_allowed"], report)

    def test_native_german_ue_sequences_do_not_look_ascii_folded(self) -> None:
        controls = (
            "Neue treue Freunde erleben genaue Abenteuer und erneuern teure Gebäude.",
            "Quellen und bequeme neue Abenteuer brauchen genaue Planung.",
        )
        for target in controls:
            with self.subTest(target=target):
                report = MODULE.validate_text(target, "de-DE", content_type="prose")
                self.assertEqual(report["status"], "PASS", report)

    def test_real_german_ascii_folding_still_blocks_with_native_noise(self) -> None:
        target = (
            "Ä Ö Ü ä ö ü Ä Ö Ü ä ö. "
            "Haendler pruefen taeglich die Qualitaet im Buero. "
            "Jeder Kaeufer erhaelt Zugang zum Gebaeude und moechte zurueck. "
            "Haendler pruefen taeglich die Qualitaet im Buero. "
            "Jeder Kaeufer erhaelt Zugang zum Gebaeude und moechte zurueck."
        )
        report = MODULE.validate_text(target, "de-DE", content_type="prose")
        codes = {finding["code"] for finding in report["findings"]}
        self.assertEqual(report["status"], "BLOCK")
        self.assertIn("ascii-folding-pressure", codes)
        self.assertIn("suspected-ascii-substitution", codes)

    def test_correct_german_double_s_never_counts_as_ascii_folding(self) -> None:
        correct_ui_copy = (
            "Ihre Adresse wurde gespeichert.",
            "Das Passwort muss mindestens acht Zeichen haben.",
            "Sie müssen angemeldet sein, um fortzufahren.",
            "Der Prozess läuft, bitte schließen Sie das Fenster nicht.",
            "Wir wissen, dass Sie interessiert sind.",
            "Grösse und Gewicht eingeben",
            "Passwort zurücksetzen",
            "Datei erfolgreich hochgeladen",
        )
        for candidate in correct_ui_copy:
            with self.subTest(candidate=candidate):
                report = MODULE.validate_text(candidate, "de-DE", content_type="prose")
                codes = {finding["code"] for finding in report["findings"]}
                self.assertNotIn("ascii-folding-pressure", codes)

    def test_german_attack_still_blocks_without_double_s_counter(self) -> None:
        report = MODULE.validate_text(
            "Haendler pruefen taeglich die Qualitaet im Buero. Jeder Kaeufer erhaelt Zugang zum Gebaeude.",
            "de-DE",
            content_type="prose",
        )
        self.assertIn("ascii-folding-pressure", {finding["code"] for finding in report["findings"]})

    def test_independently_reviewed_short_title_can_pass(self) -> None:
        report = MODULE.validate_text(
            "Bygg appar snabbare", "sv-SE", content_type="title", short_text_reviewed=True,
        )
        self.assertEqual(report["status"], "PASS")

    def test_release_requires_every_attestation(self) -> None:
        report = MODULE.release_translation(
            {
                "source_text": "Hello",
                "target_text": "Hej",
                "language": "sv-SE",
                "attestations": {"meaning": True},
            }
        )
        self.assertFalse(report["release_allowed"])
        self.assertNotIn("release_token", report)

    def test_release_blocks_major_omission_despite_all_attestations(self) -> None:
        source = (
            "BLUN verbindet leistungsstarke KI-Modelle mit vollständigen Arbeitsbereichen für Apps, "
            "Websites, Softwareentwicklung, Sprachen, Bilder und automatisierte Abläufe. Statt für "
            "jeden Arbeitsschritt ein neues Werkzeug zu öffnen, arbeiten alle Komponenten zusammen."
        )
        report = MODULE.release_translation({
            "source_text": source,
            "target_text": source[:64],
            "language": "de-DE",
            "attestations": self._attestations(),
        })
        self.assertFalse(report["release_allowed"])
        self.assertIn(
            "translation-volume-integrity",
            {finding["code"] for finding in report["findings"]},
        )

    def test_release_blocks_unchanged_source_despite_all_attestations(self) -> None:
        source = (
            "BLUN verbindet leistungsstarke KI-Modelle mit vollständigen Arbeitsbereichen für Apps, "
            "Websites, Softwareentwicklung, Sprachen, Bilder und automatisierte Abläufe. Statt für "
            "jeden Arbeitsschritt ein neues Werkzeug zu öffnen, arbeiten alle Komponenten zusammen."
        )
        report = MODULE.release_translation({
            "source_text": source,
            "target_text": source,
            "language": "de-DE",
            "attestations": self._attestations(),
        })
        self.assertFalse(report["release_allowed"])
        self.assertIn(
            "source-target-identical",
            {finding["code"] for finding in report["findings"]},
        )

    def test_release_allows_short_shared_term_identity(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        MODULE.KEY_PATH = Path(temporary.name) / "signing.key"
        report = MODULE.release_translation({
            "source_text": "BLUN King",
            "target_text": "BLUN King",
            "language": "de-DE",
            "attestations": self._attestations(),
        })
        self.assertTrue(report["release_allowed"], report)

    def test_release_blocks_one_unchanged_json_segment(self) -> None:
        source = json.dumps({
            "title": "Important information for your project application",
            "notice": "Please observe all deadlines for every project submission.",
        })
        target = json.dumps({
            "title": "Viktig information för din projektansökan",
            "notice": "Please observe all deadlines for every project submission.",
        }, ensure_ascii=False)
        report = MODULE.release_translation({
            "source_text": source,
            "target_text": target,
            "language": "sv-SE",
            "attestations": self._attestations(),
        })
        self.assertFalse(report["release_allowed"])
        self.assertIn(
            "unchanged-linguistic-segment",
            {finding["code"] for finding in report["findings"]},
        )

    def test_release_allows_translated_json_and_short_product_name(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        MODULE.KEY_PATH = Path(temporary.name) / "signing.key"
        source = json.dumps({
            "product": "BLUN King",
            "notice": "Please observe all deadlines for every project submission.",
            "copyright": "Copyright © 2026 BLUN. All rights reserved.",
        }, ensure_ascii=False)
        target = json.dumps({
            "copyright": "Upphovsrätt © 2026 BLUN. Alla rättigheter förbehållna.",
            "notice": "Observera alla tidsfrister för varje projektansökan.",
            "product": "BLUN King",
        }, ensure_ascii=False)
        report = MODULE.release_translation({
            "source_text": source,
            "target_text": target,
            "language": "sv-SE",
            "attestations": self._attestations(),
        })
        self.assertTrue(report["release_allowed"], report)

    def test_release_blocks_reordered_unchanged_html_segments(self) -> None:
        first = "Please observe every deadline before submitting your complete application."
        second = "Contact the project office if you need additional information or assistance."
        source = f"<main><p>{first}</p><p>{second}</p></main>"
        target = f"<main><p>{second}</p><p>{first}</p></main>"
        report = MODULE.release_translation({
            "source_text": source,
            "target_text": target,
            "language": "en",
            "attestations": self._attestations(),
        })
        self.assertFalse(report["release_allowed"])
        self.assertIn(
            "unchanged-linguistic-segment",
            {finding["code"] for finding in report["findings"]},
        )

    def test_release_blocks_prose_that_merely_mentions_copyright(self) -> None:
        source = json.dumps({
            "title": "Important information about usage and licensing",
            "notice": "Copyright © 2026 BLUN provides software for every customer",
        })
        target = json.dumps({
            "title": "Viktig information om användning och licensiering",
            "notice": "Copyright © 2026 BLUN provides software for every customer",
        }, ensure_ascii=False)
        report = MODULE.release_translation({
            "source_text": source,
            "target_text": target,
            "language": "sv-SE",
            "attestations": self._attestations(),
        })
        self.assertFalse(report["release_allowed"])
        self.assertIn(
            "unchanged-linguistic-segment",
            {finding["code"] for finding in report["findings"]},
        )

    def test_release_blocks_short_title_case_copyright_prose(self) -> None:
        prose = "Copyright © 2026 Important Notice"
        report = MODULE.release_translation({
            "source_text": prose,
            "target_text": prose,
            "language": "en",
            "attestations": self._attestations(),
        })
        self.assertFalse(report["release_allowed"])
        self.assertIn(
            "source-target-identical",
            {finding["code"] for finding in report["findings"]},
        )

    def test_release_auto_detects_html_and_ignores_preserved_script_bulk(self) -> None:
        source_copy = (
            "Vollständiger Inhalt für eine wichtige Produktseite mit Funktionen, Vorteilen und "
            "klaren nächsten Schritten für interessierte Kundinnen und Kunden."
        )
        script = "window.catalog = '" + ("technical payload " * 80) + "';"
        source = f"<main><p>{source_copy}</p><script>{script}</script></main>"
        target = f"<main><p>Kurz.</p><script>{script}</script></main>"
        report = MODULE.release_translation({
            "source_text": source,
            "target_text": target,
            "language": "de-DE",
            "attestations": self._attestations(),
        })
        self.assertFalse(report["release_allowed"])
        self.assertIn(
            "translation-volume-integrity",
            {finding["code"] for finding in report["findings"]},
        )

    def test_release_token_is_issued_after_all_gates_pass(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        MODULE.KEY_PATH = Path(temporary.name) / "signing.key"
        report = MODULE.release_translation(
            {
                "source_text": "If you have already paid, no further action is required.",
                "target_text": "Om du redan har betalat behöver du inte göra något mer.",
                "language": "sv-SE",
                "attestations": {
                    "meaning": True,
                    "completeness": True,
                    "precision": True,
                    "nativeness": True,
                    "locale_fit": True,
                    "integrity": True,
                    "orthography": True,
                },
            }
        )
        self.assertTrue(report["release_allowed"])
        self.assertRegex(report["release_token"], r"^blg6\.")

    def test_mcp_lists_mandatory_release_tool(self) -> None:
        clean_env = {k: v for k, v in os.environ.items() if k != "BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW"}
        with mock.patch.dict(os.environ, clean_env, clear=True), mock.patch.object(
            MODULE, "RESPONSE_REVIEW_OVERRIDE", None
        ):
            default_response = MODULE.handle_message(
                {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
            )
            default_names = {tool["name"] for tool in default_response["result"]["tools"]}
            self.assertEqual(
                default_names,
                {"validate_text", "release_translation", "verify_release_token", "rewrite_text"},
            )
        with mock.patch.dict(os.environ, {**clean_env, "BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW": "1"}, clear=True), mock.patch.object(
            MODULE, "RESPONSE_REVIEW_OVERRIDE", None
        ):
            enabled_response = MODULE.handle_message(
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}
            )
            enabled_names = {tool["name"] for tool in enabled_response["result"]["tools"]}
            self.assertEqual(
                enabled_names,
                {"validate_text", "release_response", "release_translation", "verify_release_token", "rewrite_text"},
            )
            release = next(
                tool for tool in enabled_response["result"]["tools"]
                if tool["name"] == "release_response"
            )
            self.assertIn("Optional host-enabled", release["description"])
            self.assertNotIn(
                "review_context_token", release["inputSchema"]["required"],
            )
            self.assertIn(
                "review_context_token", release["inputSchema"]["properties"],
            )

    def test_response_review_default_off_and_bidirectional_host_cli_toggle(self) -> None:
        probe = (
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}) + "\n"
            + json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}) + "\n"
            + json.dumps({
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "release_response",
                    "arguments": {"target_text": "Hallo Welt.", "language": "de-DE"},
                },
            }) + "\n"
        )
        base_env = {
            k: v for k, v in os.environ.items()
            if k not in {"BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW", "BLUN_LANGUAGE_GUARD_SERVICE_ENDPOINT"}
        }
        cases = (
            ("default_off", [], {**base_env, "BLUN_LANGUAGE_GUARD_MANDATORY": "1"}, False),
            ("env_explicit_off", [], {**base_env, "BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW": "0"}, False),
            ("env_on", [], {**base_env, "BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW": "1"}, True),
            ("cli_on_overrides_env_off", ["--response-review", "on"], {**base_env, "BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW": "0"}, True),
            ("cli_off_overrides_env_on", ["--response-review", "off"], {**base_env, "BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW": "1"}, False),
        )
        for label, extra_args, env, expect_on in cases:
            with self.subTest(label=label):
                result = subprocess.run(
                    [sys.executable, str(SERVER), "serve", *extra_args],
                    input=probe,
                    env=env,
                    text=True,
                    encoding="utf-8",
                    capture_output=True,
                    check=False,
                    timeout=10,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                responses = [json.loads(line) for line in result.stdout.splitlines() if line.strip()]
                init_instructions = responses[0]["result"]["instructions"]
                tool_names = {tool["name"] for tool in responses[1]["result"]["tools"]}
                call_payload = responses[2]["result"]["structuredContent"]
                self.assertIn("release_translation", tool_names)
                self.assertIn("rewrite_text", tool_names)
                if expect_on:
                    self.assertIn("release_response", tool_names)
                    self.assertIn("Optional ordinary-response review is explicitly enabled", init_instructions)
                    self.assertEqual(call_payload["reason"], "isolated-response-review-required")
                else:
                    self.assertNotIn("release_response", tool_names)
                    self.assertIn("not reviewed by BLUN Language Guard by default", init_instructions)
                    self.assertEqual(call_payload["status"], "BLOCK")
                    self.assertFalse(call_payload["release_allowed"])
                    self.assertEqual(call_payload["reason"], "response-review-disabled")

    def test_model_arguments_cannot_toggle_response_review_or_pass_translation(self) -> None:
        clean_env = {k: v for k, v in os.environ.items() if k != "BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW"}
        for env_value in ("0", "1"):
            with self.subTest(env_value=env_value), mock.patch.dict(
                os.environ, {**clean_env, "BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW": env_value}, clear=True
            ), mock.patch.object(MODULE, "RESPONSE_REVIEW_OVERRIDE", None), mock.patch.object(
                MODULE, "SERVICE_ENDPOINT", "unix:/guard.sock"
            ), mock.patch.object(
                MODULE.SERVICE_CLIENT, "call_guard_service"
            ) as service_call:
                for bad_args, expected_reason in (
                    (
                        {"target_text": "Hallo.", "language": "de-DE", "enable_response_review": True},
                        "response-invalid-arguments",
                    ),
                    (
                        {"target_text": "Hallo.", "language": "de-DE", "response_review": False},
                        "response-invalid-arguments",
                    ),
                    (
                        {"source_text": "Hello world.", "target_text": "Hallo Welt.", "language": "de-DE"},
                        "response-cannot-carry-source",
                    ),
                ):
                    response = MODULE.handle_message({
                        "jsonrpc": "2.0",
                        "id": 9,
                        "method": "tools/call",
                        "params": {"name": "release_response", "arguments": bad_args},
                    })
                    payload = response["result"]["structuredContent"]
                    self.assertEqual(payload["status"], "BLOCK")
                    self.assertFalse(payload["release_allowed"])
                    self.assertEqual(payload["reason"], expected_reason)
                service_call.assert_not_called()

    def test_translation_gate_stays_fail_closed_in_both_response_review_modes(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        MODULE.KEY_PATH = Path(temporary.name) / "signing.key"
        clean_env = {k: v for k, v in os.environ.items() if k != "BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW"}
        for env_value in ("0", "1"):
            with self.subTest(env_value=env_value), mock.patch.dict(
                os.environ, {**clean_env, "BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW": env_value}, clear=True
            ), mock.patch.object(MODULE, "RESPONSE_REVIEW_OVERRIDE", None):
                blocked = MODULE.handle_message({
                    "jsonrpc": "2.0",
                    "id": 10,
                    "method": "tools/call",
                    "params": {
                        "name": "release_translation",
                        "arguments": {
                            "source_text": "Save your changes before leaving this page.",
                            "target_text": "Save your changes before leaving this page.",
                            "language": "de-DE",
                            "attestations": self._attestations(),
                        },
                    },
                })["result"]["structuredContent"]
                self.assertEqual(blocked["status"], "BLOCK")
                self.assertFalse(blocked["release_allowed"])

                passed = MODULE.handle_message({
                    "jsonrpc": "2.0",
                    "id": 11,
                    "method": "tools/call",
                    "params": {
                        "name": "release_translation",
                        "arguments": {
                            "source_text": "Save your changes before leaving this page.",
                            "target_text": "Speichere deine Änderungen, bevor du diese Seite verlässt.",
                            "language": "de-DE",
                            "attestations": self._attestations(),
                        },
                    },
                })["result"]["structuredContent"]
                self.assertEqual(passed["status"], "PASS")
                self.assertTrue(passed["release_allowed"])
                self.assertRegex(passed["release_token"], r"^blg6\.")


if __name__ == "__main__":
    unittest.main()

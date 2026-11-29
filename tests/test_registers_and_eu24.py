from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
import unicodedata
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "translate-native" / "scripts"
CHECKER = SCRIPTS / "check_diacritics.py"
REGISTER_DOC = ROOT / "translate-native" / "references" / "registers-and-politeness.md"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


REGISTER = _load("test_register_guard_mod", SCRIPTS / "register_guard.py")
GUARD = _load("test_blun_language_guard_mod", SCRIPTS / "blun_language_guard.py")


def run_checker(
    text: str,
    language: str,
    *,
    suffix: str = ".md",
    extra_args: tuple[str, ...] = (),
) -> subprocess.CompletedProcess[str]:
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / f"sample{suffix}"
        path.write_text(text, encoding="utf-8")
        return subprocess.run(
            [sys.executable, str(CHECKER), "--language", language, *extra_args, str(path)],
            capture_output=True,
            check=False,
            text=True, encoding="utf-8",
        )


class EU24AndCatalogTests(unittest.TestCase):
    def test_expanded_eu24_diacritics_catch_ui_ascii_folding(self) -> None:
        cases = (
            ("es-ES", "Abrir configuracion de la sesion actual.", "configuracion"),
            ("fr-FR", "Verifier les parametres de securite et confidentialite.", "parametres"),
            ("pt-PT", "Abrir configuracao da sessao e seguranca.", "configuracao"),
            ("it-IT", "Modalita di qualita disponibile cosi.", "modalita"),
            ("cs-CZ", "Nastaveni prihlaseni a opravneni uzivatele.", "nastaveni"),
            ("sk-SK", "Prihlasenie a zabezpecenie uctu.", "prihlasenie"),
            ("pl-PL", "Polaczenie zapisane, sprawdz ustawienia i bezpieczenstwo.", "polaczenie"),
            ("hu-HU", "Beallitasok mentese es adatvedelem.", "beallitas"),
            ("ro-RO", "Setari salvate pentru confidentialitate.", "setari"),
            ("da-DK", "Vaerktoj og aendringer er tilgaengelige.", "vaerktoj"),
            ("fi-FI", "Nayta kayttajan tehtavat ja paivita jarjestelma.", "kayttaja"),
            ("nl-NL", "De financiele gegevens zijn geinstalleerd.", "financiele"),
            ("hr-HR", "Ucitavanje zavrseno bez greske.", "ucitavanje"),
            ("sl-SI", "Sporocilo za zacetek in zakljuceno delo.", "sporocilo"),
            ("et-EE", "Sonum ja kusimus on lopetatud.", "sonum"),
            ("lv-LV", "Iestatijumi un drosiba ir saglabat.", "iestatijumi"),
            ("lt-LT", "Pranesimas apie uzduotis ir issaugoti irasai.", "pranesimas"),
            ("ga-IE", "Earraid sa seisiun, sabhail anois.", "seisiun"),
            ("mt-MT", "Zball fis-sigurta, iftah il-ghazla.", "sigurta"),
        )
        for lang, sample, expected_token in cases:
            with self.subTest(lang=lang):
                res = run_checker(sample, lang)
                self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
                self.assertIn(expected_token, res.stdout.casefold())

    def test_romanian_cedilla_is_flagged_and_comma_below_passes(self) -> None:
        bad = run_checker("Mulţumesc pentru salvarea setărilor din Bucureşti.", "ro-RO")
        self.assertEqual(bad.returncode, 1)
        self.assertIn("comma-below", bad.stdout)

        bad_guard = GUARD.validate_text(
            "Mulţumesc pentru salvarea setărilor din Bucureşti.", "ro-RO"
        )
        self.assertEqual(bad_guard["status"], "BLOCK", bad_guard)
        self.assertFalse(bad_guard["release_allowed"])

        good = run_checker("Mulțumesc pentru salvarea setărilor din București.", "ro-RO")
        self.assertEqual(good.returncode, 0, good.stdout + good.stderr)

    def test_spanish_and_japanese_punctuation_advisory_by_default_and_multiline_safe(self) -> None:
        # Two-line Spanish question must never block
        multiline_es = "¿Quieres abrir\nla configuración?"
        ml_cli = run_checker(multiline_es, "es-ES")
        self.assertEqual(ml_cli.returncode, 0, ml_cli.stdout + ml_cli.stderr)
        ml_guard = GUARD.validate_text(multiline_es, "es-ES")
        self.assertEqual(ml_guard["status"], "PASS", ml_guard)
        self.assertTrue(ml_guard["release_allowed"])
        self.assertEqual(ml_guard["orthography_review"]["status"], "NO_SIGNALS")

        # Missing Spanish opening ¿ is advisory by default, blocking only on opt-in
        adv_cli = run_checker("Iniciar una sesión nueva?", "es-ES")
        self.assertEqual(adv_cli.returncode, 0, adv_cli.stdout + adv_cli.stderr)
        self.assertIn("advisory:es", adv_cli.stdout)
        self.assertIn("opening Spanish question mark", adv_cli.stdout)

        strict_cli = run_checker(
            "Iniciar una sesión nueva?", "es-ES", extra_args=("--strict-orthography",)
        )
        self.assertEqual(strict_cli.returncode, 1, strict_cli.stdout + strict_cli.stderr)

        adv_guard = GUARD.validate_text("Iniciar una sesión nueva?", "es-ES")
        self.assertEqual(adv_guard["status"], "PASS", adv_guard)
        self.assertTrue(adv_guard["release_allowed"])
        self.assertEqual(adv_guard["orthography_review"]["mode"], "advisory")
        self.assertEqual(adv_guard["orthography_review"]["status"], "SIGNALS")

        strict_guard = GUARD.validate_text(
            "Iniciar una sesión nueva?", "es-ES", strict_orthography=True
        )
        self.assertEqual(strict_guard["status"], "BLOCK", strict_guard)
        self.assertFalse(strict_guard["release_allowed"])
        self.assertEqual(strict_guard["orthography_review"]["mode"], "blocking")

        # Japanese ASCII punctuation is advisory by default, blocking only on opt-in
        ja_adv = GUARD.validate_text("お客様の設定を確認いたしました.", "ja-JP")
        self.assertEqual(ja_adv["status"], "PASS", ja_adv)
        self.assertTrue(ja_adv["release_allowed"])
        self.assertEqual(ja_adv["orthography_review"]["status"], "SIGNALS")

        ja_strict = GUARD.validate_text(
            "お客様の設定を確認いたしました.", "ja-JP", strict_orthography=True
        )
        self.assertEqual(ja_strict["status"], "BLOCK", ja_strict)
        self.assertFalse(ja_strict["release_allowed"])

        good = run_checker("¿Empezar una sesión nueva?\n¡Configuración guardada!", "es-ES")
        self.assertEqual(good.returncode, 0, good.stdout + good.stderr)

    def test_greek_and_bulgarian_native_scripts_enforced_directly(self) -> None:
        self.assertEqual(run_checker("Anoixe tis rythmiseis.", "el-GR").returncode, 1)
        self.assertEqual(run_checker("Άνοιξε τις ρυθμίσεις.", "el-GR").returncode, 0)
        self.assertEqual(run_checker("Vashite nastroiki sa zapazeni.", "bg-BG").returncode, 1)
        self.assertEqual(run_checker("Вашите настройки са запазени.", "bg-BG").returncode, 0)

    def test_json_catalog_and_review_bundle_batch_mode(self) -> None:
        bundle = {
            "session.start": {
                "source": "Start a new session?",
                "target": "¿Empezar una sesión nueva?",
            },
            "session.bad": {
                "source": "Open settings",
                "target": "Abrir configuracion de la sesion",
            },
        }
        res = run_checker(json.dumps(bundle, ensure_ascii=False), "es-ES", suffix=".json")
        self.assertEqual(res.returncode, 1)
        self.assertIn("$.session.bad.target", res.stdout)
        self.assertNotIn("$.session.start.target", res.stdout)

        clean_flat = {"title": "Neue Sitzung starten?", "stay": "Diese Sitzung offen lassen."}
        res_clean = run_checker(json.dumps(clean_flat, ensure_ascii=False), "de-DE", suffix=".json")
        self.assertEqual(res_clean.returncode, 0, res_clean.stdout + res_clean.stderr)

    def test_stdin_and_lang_alias_work(self) -> None:
        res = subprocess.run(
            [sys.executable, str(CHECKER), "--lang", "de", "-"],
            input="Fuer dich geprueft.",
            capture_output=True,
            check=False,
            text=True, encoding="utf-8",
        )
        self.assertEqual(res.returncode, 1)
        self.assertIn("<stdin>:1", res.stdout)


class RegisterAndJapaneseEdoTests(unittest.TestCase):
    def test_german_du_and_sie_consistency(self) -> None:
        self.assertEqual(
            REGISTER.check_register("Öffne deine Einstellungen und speichere Änderungen.", "de-du"),
            [],
        )
        mixed_du = REGISTER.check_register(
            "Öffne deine Einstellungen und prüfen Sie Ihre Angaben.", "de-du"
        )
        self.assertTrue(any(f["code"] == "register-mismatch-de-du" for f in mixed_du))

        self.assertEqual(
            REGISTER.check_register("Öffnen Sie Ihre Einstellungen und speichern Sie Änderungen.", "de-sie"),
            [],
        )
        mixed_sie = REGISTER.check_register(
            "Öffnen Sie die Einstellungen und speichere deine Änderungen.", "de-sie"
        )
        self.assertTrue(any(f["code"] == "register-mismatch-de-sie" for f in mixed_sie))

    def test_french_and_spanish_register_consistency(self) -> None:
        self.assertTrue(REGISTER.check_register("Ouvre vos paramètres.", "fr-tu"))
        self.assertEqual(REGISTER.check_register("Ouvrez vos paramètres.", "fr-vous"), [])
        self.assertTrue(REGISTER.check_register("Abre usted la configuración.", "es-tu"))
        self.assertEqual(REGISTER.check_register("Abra usted la configuración.", "es-usted"), [])

    def test_japanese_keigo_and_edo_politeness(self) -> None:
        edo_clean = (
            "恐れ入ります、直近の変更をお納めすることが叶いませんでした。"
            "すでに控えてございます履歴はそのまま残っておりますので、何卒ご安心くださいませ。"
        )
        self.assertEqual(REGISTER.check_register(edo_clean, "ja-edo"), [])

        edo_slang = "最新の変更を保存できなかったよ。履歴は残ってるからOK。"
        slang_findings = REGISTER.check_register(edo_slang, "ja-edo")
        codes = {f["code"] for f in slang_findings}
        self.assertIn("register-mismatch-ja-edo", codes)
        self.assertIn("missing-ja-edo-markers", codes)

        keigo_defect = "お客様がご覧になられました. すいません。"
        keigo_findings = REGISTER.check_register(keigo_defect, "ja-keigo")
        keigo_codes = {f["code"] for f in keigo_findings}
        self.assertIn("japanese-keigo-defect", keigo_codes)
        self.assertIn("japanese-ascii-punctuation", keigo_codes)

        keigo_clean = "お客様の設定を確認いたしました。引き続きご利用いただけます。"
        self.assertEqual(REGISTER.check_register(keigo_clean, "ja-keigo"), [])

    def test_korean_formal_and_polite_levels(self) -> None:
        self.assertEqual(REGISTER.check_register("설정을 저장했습니다. 확인하십시오.", "ko-formal"), [])
        self.assertTrue(REGISTER.check_register("설정을 저장했어요.", "ko-formal"))
        self.assertEqual(REGISTER.check_register("설정을 저장했어요.", "ko-polite"), [])
        self.assertTrue(REGISTER.check_register("설정을 저장했어.", "ko-polite"))

    def test_swiss_german_and_dutch_evalueren_exemptions(self) -> None:
        # Swiss German (de-CH) natively writes 'ss' instead of 'ß'
        ch_cli = run_checker("Bitte schliessen Sie das Fenster.", "de-CH")
        self.assertEqual(ch_cli.returncode, 0, ch_cli.stdout + ch_cli.stderr)
        ch_guard = GUARD.validate_text("Bitte schliessen Sie das Fenster.", "de-CH")
        self.assertEqual(ch_guard["status"], "PASS", ch_guard)

        # Standard German (de-DE) still flags ASCII 'schliessen'
        de_cli = run_checker("Bitte schliessen Sie das Fenster.", "de-DE")
        self.assertEqual(de_cli.returncode, 1, de_cli.stdout + de_cli.stderr)
        de_guard = GUARD.validate_text("Bitte schliessen Sie das Fenster.", "de-DE")
        self.assertEqual(de_guard["status"], "BLOCK", de_guard)

        # Dutch 'evalueren' is already standard native spelling (no diaeresis)
        nl_cli = run_checker("We evalueren de resultaten.", "nl-NL")
        self.assertEqual(nl_cli.returncode, 0, nl_cli.stdout + nl_cli.stderr)
        nl_guard = GUARD.validate_text("We evalueren de resultaten.", "nl-NL")
        self.assertEqual(nl_guard["status"], "PASS", nl_guard)

    def test_language_guard_integrates_optional_register_and_edo_cli(self) -> None:
        edo_clean = (
            "恐れ入ります、直近の変更をお納めすることが叶いませんでした。"
            "すでに控えてございます履歴はそのまま残っておりますので、何卒ご安心くださいませ。"
        )
        pass_report = GUARD.validate_text(edo_clean, "ja-JP", register="ja-edo")
        self.assertEqual(pass_report["status"], "PASS", pass_report)
        self.assertIn("register-consistency", pass_report["checks"])
        self.assertEqual(pass_report["register_review"]["mode"], "advisory")
        self.assertEqual(pass_report["register_review"]["status"], "NO_SIGNALS")

        # Advisory by default: register mismatches emit register_review signals without hard-blocking
        advisory_report = GUARD.validate_text(
            "最新の変更を保存できなかったよ。OK。", "ja-JP", register="ja-edo"
        )
        self.assertEqual(advisory_report["status"], "PASS", advisory_report)
        self.assertEqual(advisory_report["register_review"]["mode"], "advisory")
        self.assertEqual(advisory_report["register_review"]["status"], "SIGNALS")
        self.assertTrue(advisory_report["register_review"]["findings"])

        # Opt-in strict_register=True turns register findings into blocking errors
        strict_report = GUARD.validate_text(
            "最新の変更を保存できなかったよ。OK。",
            "ja-JP",
            register="ja-edo",
            strict_register=True,
        )
        self.assertEqual(strict_report["status"], "BLOCK", strict_report)
        self.assertEqual(strict_report["register_review"]["mode"], "blocking")

        cli_clean = run_checker(edo_clean, "ja-JP", extra_args=("--register", "ja-edo"))
        self.assertEqual(cli_clean.returncode, 0, cli_clean.stdout + cli_clean.stderr)

        cli_advisory = run_checker(
            "最新の変更を保存できなかったよ。OK。", "ja-JP", extra_args=("--register", "ja-edo")
        )
        self.assertEqual(cli_advisory.returncode, 0, cli_advisory.stdout + cli_advisory.stderr)
        self.assertIn("advisory:register-mismatch-ja-edo", cli_advisory.stdout)

        cli_strict = run_checker(
            "最新の変更を保存できなかったよ。OK。",
            "ja-JP",
            extra_args=("--register", "ja-edo", "--strict-register"),
        )
        self.assertEqual(cli_strict.returncode, 1, cli_strict.stdout + cli_strict.stderr)

    def test_unknown_register_profile_does_not_block_by_default(self) -> None:
        advisory = GUARD.validate_text("Hallo Welt.", "de-DE", register="typo-profile")
        self.assertEqual(advisory["status"], "PASS", advisory)
        self.assertTrue(advisory["release_allowed"])
        self.assertEqual(advisory["register_review"]["mode"], "advisory")
        self.assertEqual(advisory["register_review"]["status"], "UNSUPPORTED_PROFILE")
        self.assertEqual(advisory["findings"], [])

        strict = GUARD.validate_text(
            "Hallo Welt.", "de-DE", register="typo-profile", strict_register=True
        )
        self.assertEqual(strict["status"], "BLOCK", strict)
        self.assertFalse(strict["release_allowed"])
        self.assertEqual(strict["register_review"]["mode"], "blocking")
        self.assertEqual(strict["register_review"]["status"], "UNSUPPORTED_PROFILE")

        cli_adv = run_checker("Hallo Welt.", "de-DE", extra_args=("--register", "typo-profile"))
        self.assertEqual(cli_adv.returncode, 0, cli_adv.stdout + cli_adv.stderr)
        self.assertIn("advisory:unsupported-register-profile", cli_adv.stdout)

        cli_strict = run_checker(
            "Hallo Welt.",
            "de-DE",
            extra_args=("--register", "typo-profile", "--strict-register"),
        )
        self.assertEqual(cli_strict.returncode, 1, cli_strict.stdout + cli_strict.stderr)

    def test_register_reference_document_is_nfc_and_complete(self) -> None:
        content = REGISTER_DOC.read_text(encoding="utf-8")
        self.assertTrue(unicodedata.is_normalized("NFC", content))
        for marker in ("ja-edo", "ja-keigo", "江戸言葉", "敬語の指針", "ko-formal", "de-du", "de-sie"):
            self.assertIn(marker, content)


if __name__ == "__main__":
    unittest.main()

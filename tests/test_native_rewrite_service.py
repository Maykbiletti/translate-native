"""Synthetic end-to-end fixtures, not proof of native quality or AI authorship."""
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


FIX = load("rewrite_service_fixtures", "tests/test_native_rewrite_worker.py")
SERVICE = load("rewrite_test_service", "integrations/guard_service.py")
ADAPTER = load("rewrite_test_client", "integrations/adapters/native_rewrite.py")
DELIVERY = load("rewrite_test_delivery", "integrations/enforced_delivery.py")
PRE_OUTPUT_HOOKS = (
    ROOT / "integrations" / "pre_output_guard.py",
    ROOT / "translate-native" / "scripts" / "pre_output_guard.py",
)


class RewriteServiceTests(unittest.TestCase):
    SESSION_ID = "rewrite-session"
    SESSION_EPOCH = "a" * 64
    AGENT_ID = "writer"

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def setup_pipeline(self, target="Teksti on selkeä.", locale="fi-FI", **options):
        host = options.pop("host", FIX.Host())
        creator = options.pop("creator", FIX.Creator(target))
        worker = FIX.RW.NativeRewriteWorker(
            creator, host, ledger_path=self.root / "rewrite.sqlite",
            creator_id="writer", creator_session_id="writer-session",
            model_id="fixture-model", model_version=options.pop("model_version", "fixture-v1"),
            host_policy_version="fixture-v1", profile=FIX.profile(locale), **options)
        service = SERVICE.GuardService(self.root / "key", self.root / "audit.jsonl",
                                       rewrite_workers={"standard": worker})
        client = ADAPTER.NativeRewriteClient(service.handle)
        client.register_session(session_id=self.SESSION_ID, session_epoch=self.SESSION_EPOCH)
        return service, client, host, creator

    def test_29705_character_document_crosses_adapter_reviews_and_guard(self):
        # Synthetic protocol fixture only; this is not the user's unavailable
        # original and provides no Finnish native-quality evidence.
        seed = "Tämä on synteettinen pitkä kappale, jossa säilyvät ääkköset ja numerot 42.\n\n"
        source = (seed * ((29_705 // len(seed)) + 2))[:29_705]
        creator = FIX.Creator(lambda request: request.input["owned_source"]["text"])
        service, client, host, creator = self.setup_pipeline(creator=creator)
        result = self.rewrite(client, source_text=source, request_id="synthetic-long-29705")
        self.assertTrue(result["release_allowed"], result)
        self.assertEqual(result["target_text"], source)
        self.assertGreater(len(creator.calls), 1)
        self.assertLessEqual(len(creator.calls), FIX.RW.LONG_MAX_CHUNKS)
        self.assertEqual([task["phase"] for task, _control in host.calls],
                         ["target_native", "source_fidelity"])
        native, fidelity = (task for task, _control in host.calls)
        self.assertNotIn("source", native["input"])
        self.assertNotIn("review_scope", native["input"])
        self.assertEqual(fidelity["input"]["source"]["text"], source)
        self.assertTrue(self.verify(service, result, source_text=source,
                                    request_id="synthetic-long-29705")["valid"])

    def test_long_json_finnish_maltese_and_arabic_cross_adapter_reviews_and_guard(self):
        cases = (
            ("fi-FI", "Selkeä arvo säilyttää ääkköset ja numeron 42. "),
            ("mt-MT", "Valur ċar iżomm ċ, ġ, għ, ħ, ż u n-numru 42. "),
            ("ar", "نص واضح يحافظ على الرقم 42 وعلامات الترقيم. "),
        )
        for index, (locale, seed) in enumerate(cases):
            source = ("{\n  \"copy\": " + json.dumps(seed * 100, ensure_ascii=False)
                      + ",\n  \"count\": 42,\n  \"enabled\": true,\n"
                      + "  \"placeholder\": \"{{name}}\"\n}\n")
            creator = FIX.Creator("fixture-keeps-json-values")
            service, client, host, creator = self.setup_pipeline(
                creator=creator, locale=locale)
            request_id = "long-json-" + str(index)
            result = self.rewrite(client, source_text=source, language=locale,
                                  request_id=request_id)
            self.assertTrue(result["release_allowed"], result)
            self.assertEqual(result["target_text"], source)
            self.assertGreaterEqual(len(creator.calls), 1)
            self.assertEqual([task["phase"] for task, _control in host.calls],
                             ["target_native", "source_fidelity"])
            self.assertNotIn("source", host.calls[0][0]["input"])
            native_candidate = host.calls[0][0]["input"]["candidate"]
            self.assertEqual(native_candidate,
                             FIX.RW.JSONRW.native_review_text(source))
            for forbidden in ('"copy"', '"count"', '"enabled"', "true"):
                self.assertNotIn(forbidden, native_candidate)
            self.assertEqual(host.calls[1][0]["input"]["source"]["text"], source)
            self.assertEqual(host.calls[1][0]["input"]["candidate"], source)
            self.assertTrue(self.verify(
                service, result, source_text=source, language=locale,
                request_id=request_id)["valid"])

    def test_long_yaml_finnish_maltese_and_arabic_cross_adapter_and_guard(self):
        cases = (
            ("fi-FI", "Selkeä arvo säilyttää ääkköset ja numeron 42. ", "Kokeile nyt {name}."),
            ("mt-MT", "Valur ċar iżomm ċ, ġ, għ, ħ, ż u n-numru 42. ", "Ipprova issa {name}."),
            ("ar", "نص واضح يحافظ على الرقم 42 وعلامات الترقيم. ", "جرّب الآن {name}."),
        )
        for index, (locale, seed, cta) in enumerate(cases):
            source = ('# SECRET host metadata\nhero:\n'
                      '  copy: "' + seed * 180 + '"\n'
                      "cta: '" + cta + "' # fixed.test\n")
            creator = FIX.Creator("fixture-keeps-yaml-values")
            service, client, host, creator = self.setup_pipeline(
                creator=creator, locale=locale, max_output_tokens=8192)
            request_id = "long-yaml-" + str(index)
            result = self.rewrite(client, source_text=source, language=locale,
                                  request_id=request_id)
            self.assertTrue(result["release_allowed"], result)
            self.assertEqual(result["target_text"], source)
            self.assertGreaterEqual(len(creator.calls), 1)
            native_candidate = host.calls[0][0]["input"]["candidate"]
            self.assertEqual(native_candidate,
                             FIX.RW.YAMLRW.native_review_text(source))
            for hidden in ("SECRET", "hero", "copy", "cta", "fixed.test"):
                self.assertNotIn(hidden, native_candidate)
            self.assertEqual(host.calls[1][0]["input"]["source"]["text"], source)
            self.assertTrue(self.verify(
                service, result, source_text=source, language=locale,
                request_id=request_id)["valid"])

    def test_long_html_finnish_maltese_and_arabic_cross_adapter_and_guard(self):
        cases = (
            ("fi-FI", "Selkeä teksti säilyttää ääkköset ja numeron 42. "),
            ("mt-MT", "Test ċar iżomm ċ, ġ, għ, ħ, ż u n-numru 42. "),
            ("ar", "نص واضح يحافظ على الرقم 42 وعلامات الترقيم. "),
        )
        for index, (locale, seed) in enumerate(cases):
            source = ('<!doctype html><html><head><meta name="description" '
                      'content="Kuvaus 42."><script>const fixed = 42;</script>'
                      '</head><body><main><p>' + (seed * 300) +
                      '</p><a href="https://example.test/x">Avaa</a>'
                      '<pre><code>const fixed = 42;</code></pre>'
                      '</main></body></html>')
            creator = FIX.Creator("fixture-keeps-html-spans")
            service, client, host, creator = self.setup_pipeline(
                creator=creator, locale=locale, max_output_tokens=8192)
            request_id = "long-html-" + str(index)
            result = self.rewrite(client, source_text=source, language=locale,
                                  request_id=request_id,
                                  content_type="documentation")
            self.assertTrue(result["release_allowed"], result)
            self.assertEqual(result["target_text"], source)
            self.assertGreaterEqual(len(creator.calls), 1)
            self.assertEqual([task["phase"] for task, _control in host.calls],
                             ["target_native", "source_fidelity"])
            self.assertNotIn("source", host.calls[0][0]["input"])
            native_candidate = host.calls[0][0]["input"]["candidate"]
            self.assertEqual(native_candidate,
                             FIX.RW.HTMLRW.native_review_text(source))
            for forbidden in ("<script>", "https://example.test/x",
                              "const fixed", "<main>"):
                self.assertNotIn(forbidden, native_candidate)
            self.assertEqual(host.calls[1][0]["input"]["source"]["text"], source)
            self.assertEqual(host.calls[1][0]["input"]["candidate"], source)
            self.assertTrue(self.verify(
                service, result, source_text=source, language=locale,
                request_id=request_id, content_type="documentation")["valid"])

    def test_long_xml_finnish_maltese_and_arabic_cross_adapter_and_guard(self):
        cases = (
            ("fi-FI", "Selkeä teksti säilyttää ääkköset ja numeron 42. "),
            ("mt-MT", "Test ċar iżomm ċ, ġ, għ, ħ, ż u n-numru 42. "),
            ("ar", "نص واضح يحافظ على الرقم 42 وعلامات الترقيم. "),
        )
        for index, (locale, seed) in enumerate(cases):
            source = ('<?xml version="1.0" encoding="UTF-8"?>\n<resources>'
                      '<string name="copy">' + (seed * 300)
                      + '</string><string name="placeholder">{{name}}</string>'
                      '<string name="fixed" translatable="false">'
                      'SECRET</string></resources>')
            creator = FIX.Creator("fixture-keeps-xml-spans")
            service, client, host, creator = self.setup_pipeline(
                creator=creator, locale=locale, max_output_tokens=8192)
            request_id = "long-xml-" + str(index)
            result = self.rewrite(client, source_text=source, language=locale,
                                  request_id=request_id,
                                  content_type="documentation")
            self.assertTrue(result["release_allowed"], result)
            self.assertEqual(result["target_text"], source)
            self.assertGreaterEqual(len(creator.calls), 1)
            self.assertEqual([task["phase"] for task, _control in host.calls],
                             ["target_native", "source_fidelity"])
            self.assertNotIn("source", host.calls[0][0]["input"])
            native_candidate = host.calls[0][0]["input"]["candidate"]
            self.assertEqual(native_candidate,
                             FIX.RW.XMLRW.native_review_text(source))
            for forbidden in ("name=", "SECRET", "<?xml", "<resources"):
                self.assertNotIn(forbidden, native_candidate)
            self.assertEqual(host.calls[1][0]["input"]["source"]["text"], source)
            self.assertEqual(host.calls[1][0]["input"]["candidate"], source)
            self.assertTrue(self.verify(
                service, result, source_text=source, language=locale,
                request_id=request_id, content_type="documentation")["valid"])

    def test_long_xliff_finnish_maltese_and_arabic_cross_adapter_and_guard(self):
        cases = (
            ("fi-FI", "Selkeä kohdeteksti säilyttää ääkköset ja numeron 42. "),
            ("mt-MT", "Test naturali jżomm ċ, ġ, għ, ħ, ż u n-numru 42. "),
            ("ar", "نص طبيعي يحافظ على الرقم 42 وعلامات الترقيم. "),
        )
        for index, (locale, seed) in enumerate(cases):
            source = (
                '<xliff xmlns="urn:oasis:names:tc:xliff:document:2.0" '
                'version="2.0" srcLang="en" trgLang="' + locale + '">'
                '<file id="SECRET-file"><unit id="SECRET-unit"><segment>'
                '<source>Source text must remain hidden from native review.</source>'
                '<target>' + (seed * 300) + '</target></segment>'
                '<notes><note>SECRET-note</note></notes>'
                '</unit></file></xliff>'
            )
            creator = FIX.Creator("fixture-keeps-xml-spans")
            service, client, host, creator = self.setup_pipeline(
                creator=creator, locale=locale, max_output_tokens=8192)
            request_id = "long-xliff-" + str(index)
            result = self.rewrite(client, source_text=source, language=locale,
                                  request_id=request_id,
                                  content_type="documentation")
            self.assertTrue(result["release_allowed"], result)
            self.assertEqual(result["target_text"], source)
            self.assertGreaterEqual(len(creator.calls), 1)
            self.assertTrue(all(call.input["selector_profile"]
                                == FIX.RW.XMLRW.XLIFF_20_PROFILE
                                for call in creator.calls))
            self.assertEqual([task["phase"] for task, _control in host.calls],
                             ["target_native", "source_fidelity"])
            native_candidate = host.calls[0][0]["input"]["candidate"]
            self.assertEqual(native_candidate,
                             FIX.RW.XMLRW.native_review_text(source))
            for forbidden in ("Source text", "SECRET", "<xliff", "srcLang"):
                self.assertNotIn(forbidden, native_candidate)
            self.assertNotIn("source", host.calls[0][0]["input"])
            self.assertEqual(host.calls[1][0]["input"]["source"]["text"], source)
            self.assertEqual(host.calls[1][0]["input"]["candidate"], source)
            self.assertTrue(self.verify(
                service, result, source_text=source, language=locale,
                request_id=request_id, content_type="documentation")["valid"])

    def test_long_markdown_finnish_maltese_and_arabic_cross_adapter_and_guard(self):
        cases = (
            ("fi-FI", "Selkeä teksti säilyttää ääkköset ja numeron 42. "),
            ("mt-MT", "Test ċar iżomm ċ, ġ, għ, ħ, ż u n-numru 42. "),
            ("ar", "نص واضح يحافظ على الرقم 42 وعلامات الترقيم. "),
        )
        for index, (locale, seed) in enumerate(cases):
            source = (
                "---\ntitle: fixed metadata\n---\n# Ohje\n\n"
                + (seed * 300)
                + "Nimi {{name}} säilyy.\n\n"
                "Lue `fixed_code()` ja [ohje](https://example.test/fixed).\n\n"
                "> Kiinteä lainaus.\n\n```sh\necho SECRET\n```\n"
            )
            creator = FIX.Creator("fixture-keeps-markdown-spans")
            service, client, host, creator = self.setup_pipeline(
                creator=creator, locale=locale, max_output_tokens=8192)
            request_id = "long-markdown-" + str(index)
            result = self.rewrite(
                client, source_text=source, language=locale,
                request_id=request_id, content_type="documentation")
            self.assertTrue(result["release_allowed"], result)
            self.assertEqual(result["target_text"], source)
            self.assertGreaterEqual(len(creator.calls), 1)
            self.assertTrue(all(call.input["container_format"] == "markdown"
                                for call in creator.calls))
            owned = json.dumps(
                [call.input["owned_values"] for call in creator.calls],
                ensure_ascii=False)
            for protected in ("{{name}}", "fixed_code", "https://", "SECRET"):
                self.assertNotIn(protected, owned)
            self.assertEqual([task["phase"] for task, _control in host.calls],
                             ["target_native", "source_fidelity"])
            self.assertNotIn("source", host.calls[0][0]["input"])
            native_candidate = host.calls[0][0]["input"]["candidate"]
            self.assertEqual(native_candidate,
                             FIX.RW.MDRW.native_review_text(source))
            for forbidden in (
                    "title:", "fixed metadata", "{{name}}", "fixed_code",
                    "https://", "Kiinteä lainaus", "SECRET", "```", "# "):
                self.assertNotIn(forbidden, native_candidate)
            self.assertEqual(host.calls[1][0]["input"]["source"]["text"], source)
            self.assertTrue(self.verify(
                service, result, source_text=source, language=locale,
                request_id=request_id, content_type="documentation")["valid"])

    def test_short_markdown_native_review_is_target_only_and_guard_bound(self):
        source = (
            "# Selkeä ohje\n\n"
            "Avaa palvelu nyt 42.\n\n"
            "> SECRET lainaus\n\n"
            "```sh\necho SECRET\n```\n"
        )
        creator = FIX.Creator(source)
        service, client, host, _creator = self.setup_pipeline(creator=creator)
        result = self.rewrite(
            client, source_text=source, language="fi-FI",
            request_id="short-markdown", content_type="documentation")
        self.assertTrue(result["release_allowed"], result)
        native, fidelity = (task for task, _control in host.calls)
        projection = FIX.RW.MDRW.native_review_text(source)
        self.assertEqual(native["input"]["candidate"], projection)
        self.assertNotIn("source", native["input"])
        for forbidden in ("SECRET", "```", "> ", "# ", "echo"):
            self.assertNotIn(forbidden, projection)
        self.assertEqual(fidelity["input"]["candidate"], source)
        self.assertEqual(fidelity["input"]["source"]["text"], source)
        self.assertTrue(self.verify(
            service, result, source_text=source, language="fi-FI",
            request_id="short-markdown", content_type="documentation")["valid"])

    def test_long_po_finnish_maltese_and_arabic_cross_adapter_and_guard(self):
        cases = (
            ("fi-FI", "Selkeä teksti säilyttää ääkköset ja numeron 42. "),
            ("mt-MT", "Test ċar iżomm ċ, ġ, għ, ħ, ż u n-numru 42. "),
            ("ar", "نص واضح يحافظ على الرقم 42 وعلامات الترقيم. "),
        )
        for index, (locale, seed) in enumerate(cases):
            source = (
                '# fixed comment: SECRET\n'
                'msgid ""\nmsgstr ""\n'
                '"Project-Id-Version: fixture\\n"\n\n'
                '#, python-format\n'
                'msgid "Copy %s"\n'
                'msgstr "' + (seed * 220) + '%s"\n'
            )
            creator = FIX.Creator("fixture-keeps-po-values")
            service, client, host, creator = self.setup_pipeline(
                creator=creator, locale=locale, max_output_tokens=8192)
            request_id = "long-po-" + str(index)
            result = self.rewrite(
                client, source_text=source, language=locale,
                request_id=request_id, content_type="documentation")
            self.assertTrue(result["release_allowed"], result)
            self.assertEqual(result["target_text"], source)
            self.assertGreaterEqual(len(creator.calls), 1)
            self.assertTrue(all(call.input["container_format"] == "po"
                                for call in creator.calls))
            owned = json.dumps(
                [call.input["owned_values"] for call in creator.calls],
                ensure_ascii=False)
            self.assertNotIn("SECRET", owned)
            self.assertNotIn("Project-Id-Version", owned)
            self.assertNotIn('msgid', owned)
            self.assertEqual([task["phase"] for task, _control in host.calls],
                             ["target_native", "source_fidelity"])
            self.assertNotIn("source", host.calls[0][0]["input"])
            native_candidate = host.calls[0][0]["input"]["candidate"]
            self.assertEqual(native_candidate, seed * 220 + "%s")
            for forbidden in ("msgid", "msgstr", "SECRET",
                              "Project-Id-Version", "Copy %s"):
                self.assertNotIn(forbidden, native_candidate)
            self.assertEqual(host.calls[1][0]["input"]["source"]["text"], source)
            self.assertTrue(self.verify(
                service, result, source_text=source, language=locale,
                request_id=request_id, content_type="documentation")["valid"])

    def test_long_apple_strings_finnish_maltese_and_arabic_cross_adapter_and_guard(self):
        cases = (
            ("fi-FI", "Selkeä teksti säilyttää ääkköset ja numeron 42. "),
            ("mt-MT", "Test ċar iżomm ċ, ġ, għ, ħ, ż u n-numru 42. "),
            ("ar", "نص واضح يحافظ على الرقم 42 وعلامات الترقيم. "),
        )
        for index, (locale, seed) in enumerate(cases):
            source = ('/* fixed SECRET */\n"welcome.key" = "'
                      + (seed * 180) + '{name} %1$@";\n'
                      '// https://example.test\n"empty.key" = "";\n')
            creator = FIX.Creator("fixture-keeps-apple-strings-values")
            service, client, host, creator = self.setup_pipeline(
                creator=creator, locale=locale, max_output_tokens=8192)
            request_id = "long-apple-strings-" + str(index)
            result = self.rewrite(
                client, source_text=source, language=locale,
                request_id=request_id, content_type="ui")
            self.assertTrue(result["release_allowed"], result)
            self.assertEqual(result["target_text"], source)
            self.assertGreaterEqual(len(creator.calls), 1)
            self.assertTrue(all(call.input["container_format"] == "apple_strings"
                                for call in creator.calls))
            owned = json.dumps(
                [call.input["owned_values"] for call in creator.calls],
                ensure_ascii=False)
            for protected in ("SECRET", "welcome.key", "https://example.test",
                              "empty.key"):
                self.assertNotIn(protected, owned)
            self.assertEqual([task["phase"] for task, _control in host.calls],
                             ["target_native", "source_fidelity"])
            self.assertNotIn("source", host.calls[0][0]["input"])
            native_candidate = host.calls[0][0]["input"]["candidate"]
            self.assertEqual(native_candidate, seed * 180 + "{name} %1$@")
            for forbidden in ("SECRET", "welcome.key", "example.test",
                              "empty.key", "=", ";"):
                self.assertNotIn(forbidden, native_candidate)
            self.assertEqual(host.calls[1][0]["input"]["source"]["text"], source)
            self.assertTrue(self.verify(
                service, result, source_text=source, language=locale,
                request_id=request_id, content_type="ui")["valid"])

    def test_long_subtitle_finnish_maltese_and_arabic_cross_adapter_and_guard(self):
        cases = (
            ("fi-FI", "Selkeä tekstitys säilyttää ääkköset ja numeron 42."),
            ("mt-MT", "Sottotitlu ċar iżomm ċ, ġ, għ, ħ, ż u n-numru 42."),
            ("ar", "ترجمة واضحة تحافظ على الرقم 42 وعلامات الترقيم."),
        )
        for index, (locale, seed) in enumerate(cases):
            source = "\n".join(
                f"{cue}\n00:00:{cue % 60:02d},000 --> "
                f"00:00:{(cue + 2) % 60:02d},000\n"
                f"{seed} <i>{{name}}</i> https://example.test/fixed\n"
                for cue in range(1, 80))
            creator = FIX.Creator("fixture-keeps-subtitle-cues")
            service, client, host, creator = self.setup_pipeline(
                creator=creator, locale=locale, max_output_tokens=8192)
            request_id = "long-subtitle-" + str(index)
            result = self.rewrite(
                client, source_text=source, language=locale,
                request_id=request_id, content_type="documentation")
            self.assertTrue(result["release_allowed"], result)
            self.assertEqual(result["target_text"], source)
            self.assertGreaterEqual(len(creator.calls), 1)
            self.assertTrue(all(call.input["container_format"] == "subtitle"
                                for call in creator.calls))
            owned = json.dumps(
                [call.input["owned_values"] for call in creator.calls],
                ensure_ascii=False)
            for protected in ("<i>", "{name}", "https://"):
                self.assertNotIn(protected, owned)
            self.assertEqual([task["phase"] for task, _control in host.calls],
                             ["target_native", "source_fidelity"])
            self.assertNotIn("source", host.calls[0][0]["input"])
            native_candidate = host.calls[0][0]["input"]["candidate"]
            self.assertEqual(native_candidate,
                             FIX.RW.SUBRW.native_review_text(source))
            for forbidden in ("00:00:", "-->", "\n1\n"):
                self.assertNotIn(forbidden, native_candidate)
            self.assertEqual(host.calls[1][0]["input"]["source"]["text"], source)
            self.assertEqual(host.calls[1][0]["input"]["candidate"], source)
            self.assertTrue(self.verify(
                service, result, source_text=source, language=locale,
                request_id=request_id, content_type="documentation")["valid"])

    def test_malformed_or_semantically_unsafe_long_xml_never_releases(self):
        cases = (
            '<resources><!--x---><string name="x">Text. {pad}</string></resources>',
            '<resources><string name="x"other="y">Text. {pad}</string></resources>',
            '<resources><string name="x">Text. {pad}</string></resources>\u00a0',
            '<resources xmlns:xi="http://www.w3.org/2001/XIncl&#117;de">'
            '<string name="x">Text. {pad}</string>'
            '<xi:include href="file:///etc/passwd"/></resources>',
            '<resources><string>Text. {pad}</string></resources>',
            '<resources><plurals name="count"><item quantity="singular">'
            'Text. {pad}</item></plurals></resources>',
        )
        for index, template in enumerate(cases):
            source = template.format(pad="More text. " * 1000)
            creator = FIX.Creator("unused")
            _service, client, _host, creator = self.setup_pipeline(
                creator=creator, max_output_tokens=8192)
            with self.assertRaises(ADAPTER.RewriteDeliveryBlocked):
                self.rewrite(
                    client, source_text=source, language="fi-FI",
                    request_id="blocked-xml-" + str(index),
                    content_type="documentation")
            self.assertFalse(creator.calls)

    def test_guard_recomputes_long_json_manifest_and_rejects_tampering(self):
        source = json.dumps({"copy": "Täsmällinen arvo 42 säilyy. " * 180,
                             "count": 42, "enabled": True}, ensure_ascii=False,
                            indent=2)
        creator = FIX.Creator("fixture-keeps-json-values")
        service, _client, _host, _creator = self.setup_pipeline(creator=creator)
        worker = service.rewrite_workers["standard"]
        reviewed = json.loads(json.dumps(worker.run(source, "prose", "tampered-json")))
        reviewed["evidence"]["document"]["groups"][0][
            "creation_response_sha256"] = "0" * 64
        reviewed["evidence_sha256"] = FIX.RW._hash(reviewed["evidence"])
        worker.run = mock.Mock(return_value=reviewed)
        request = self.prepared_request(
            service, source_text=source, request_id="tampered-json")
        result = service.handle(request)
        self.assertEqual(result, {"status": "BLOCK", "release_allowed": False,
                                  "reason": "rewrite.worker_failed"})

    def test_guard_recomputes_json_native_projection_and_rejects_tampering(self):
        source = json.dumps({
            "SOURCE_SENTINEL.key": "Täsmällinen kohdeteksti säilyy 42. " * 220,
            "SECRET.enabled": True,
        }, ensure_ascii=False)
        mutations = (
            lambda review: review.__setitem__("review_input_sha256", "0" * 64),
            lambda review: review.__setitem__("review_input_kind", "identity-v1"),
            lambda review: review.__setitem__("scope", "assembled_document"),
            lambda review: review.__setitem__("reviewed_target_sha256", "0" * 64),
        )
        for index, mutate in enumerate(mutations):
            creator = FIX.Creator("fixture-keeps-json-values")
            service, _client, _host, _creator = self.setup_pipeline(creator=creator)
            worker = service.rewrite_workers["standard"]
            request_id = "tampered-json-projection-" + str(index)
            reviewed = json.loads(json.dumps(
                worker.run(source, "documentation", request_id)))
            mutate(reviewed["evidence"]["reviews"][0])
            reviewed["evidence_sha256"] = FIX.RW._hash(reviewed["evidence"])
            worker.run = mock.Mock(return_value=reviewed)
            request = self.prepared_request(
                service, source_text=source, request_id=request_id,
                content_type="documentation")
            result = service.handle(request)
            self.assertEqual(
                result, {"status": "BLOCK", "release_allowed": False,
                         "reason": "rewrite.worker_failed"})

    def test_guard_recomputes_long_html_manifest_and_rejects_tampering(self):
        source = "<main><p>" + ("Täsmällinen arvo 42 säilyy. " * 240) + "</p></main>"
        creator = FIX.Creator("fixture-keeps-html-spans")
        service, _client, _host, _creator = self.setup_pipeline(
            creator=creator, max_output_tokens=8192)
        worker = service.rewrite_workers["standard"]
        reviewed = json.loads(json.dumps(
            worker.run(source, "prose", "tampered-html")))
        reviewed["evidence"]["document"]["groups"][0][
            "creation_response_sha256"] = "0" * 64
        reviewed["evidence_sha256"] = FIX.RW._hash(reviewed["evidence"])
        worker.run = mock.Mock(return_value=reviewed)
        request = self.prepared_request(
            service, source_text=source, request_id="tampered-html")
        result = service.handle(request)
        self.assertEqual(result, {"status": "BLOCK", "release_allowed": False,
                                  "reason": "rewrite.worker_failed"})

    def test_guard_recomputes_html_native_projection_and_rejects_tampering(self):
        source = ('<main id="SOURCE_SENTINEL"><p>'
                  + ("Täsmällinen kohdeteksti säilyy 42. " * 240)
                  + '</p><script>SECRET</script></main>')
        mutations = (
            lambda review: review.__setitem__("review_input_sha256", "0" * 64),
            lambda review: review.__setitem__("review_input_kind", "identity-v1"),
            lambda review: review.__setitem__("scope", "assembled_document"),
            lambda review: review.__setitem__("reviewed_target_sha256", "0" * 64),
        )
        for index, mutate in enumerate(mutations):
            creator = FIX.Creator("fixture-keeps-html-spans")
            service, _client, _host, _creator = self.setup_pipeline(
                creator=creator, max_output_tokens=8192)
            worker = service.rewrite_workers["standard"]
            request_id = "tampered-html-projection-" + str(index)
            reviewed = json.loads(json.dumps(
                worker.run(source, "documentation", request_id)))
            mutate(reviewed["evidence"]["reviews"][0])
            reviewed["evidence_sha256"] = FIX.RW._hash(reviewed["evidence"])
            worker.run = mock.Mock(return_value=reviewed)
            request = self.prepared_request(
                service, source_text=source, request_id=request_id,
                content_type="documentation")
            result = service.handle(request)
            self.assertEqual(
                result, {"status": "BLOCK", "release_allowed": False,
                         "reason": "rewrite.worker_failed"})

    def test_guard_recomputes_subtitle_projection_and_rejects_tampering(self):
        source = "\n".join(
            f"{cue}\n00:{cue // 50:02d}:{cue % 50:02d},000 --> "
            f"00:{cue // 50:02d}:{cue % 50 + 2:02d},000\n"
            f"Täsmällinen tekstitys säilyy 42. "
            f"Täsmällinen kokonaisuus jatkuu cue {cue}.\n"
            for cue in range(1, 80))
        mutations = (
            lambda review: review.__setitem__("review_input_sha256", "0" * 64),
            lambda review: review.__setitem__("review_input_kind", "identity-v1"),
            lambda review: review.__setitem__("scope", "assembled_document"),
            lambda review: review.__setitem__("reviewed_target_sha256", "0" * 64),
        )
        for index, mutate in enumerate(mutations):
            creator = FIX.Creator("fixture-keeps-subtitle-cues")
            service, _client, _host, _creator = self.setup_pipeline(
                creator=creator, max_output_tokens=8192)
            worker = service.rewrite_workers["standard"]
            request_id = "tampered-subtitle-projection-" + str(index)
            reviewed = json.loads(json.dumps(
                worker.run(source, "documentation", request_id)))
            mutate(reviewed["evidence"]["reviews"][0])
            reviewed["evidence_sha256"] = FIX.RW._hash(reviewed["evidence"])
            worker.run = mock.Mock(return_value=reviewed)
            request = self.prepared_request(
                service, source_text=source, request_id=request_id,
                content_type="documentation")
            result = service.handle(request)
            self.assertEqual(
                result, {"status": "BLOCK", "release_allowed": False,
                         "reason": "rewrite.worker_failed"})

    def test_guard_recomputes_long_xml_manifest_and_rejects_tampering(self):
        source = ('<resources><string name="copy">'
                  + ("Täsmällinen arvo 42 säilyy. " * 240)
                  + "</string></resources>")
        creator = FIX.Creator("fixture-keeps-xml-spans")
        service, _client, _host, _creator = self.setup_pipeline(
            creator=creator, max_output_tokens=8192)
        worker = service.rewrite_workers["standard"]
        reviewed = json.loads(json.dumps(
            worker.run(source, "prose", "tampered-xml")))
        reviewed["evidence"]["document"]["groups"][0][
            "creation_response_sha256"] = "0" * 64
        reviewed["evidence_sha256"] = FIX.RW._hash(reviewed["evidence"])
        worker.run = mock.Mock(return_value=reviewed)
        request = self.prepared_request(
            service, source_text=source, request_id="tampered-xml")
        result = service.handle(request)
        self.assertEqual(result, {"status": "BLOCK", "release_allowed": False,
                                  "reason": "rewrite.worker_failed"})

    def test_guard_recomputes_xml_native_projection_and_rejects_tampering(self):
        source = ('<resources><!-- SECRET source comment -->'
                  '<string name="SOURCE_SENTINEL.key">'
                  + ("Täsmällinen kohdeteksti säilyy 42. " * 220)
                  + '</string></resources>')
        mutations = (
            lambda review: review.__setitem__("review_input_sha256", "0" * 64),
            lambda review: review.__setitem__("review_input_kind", "identity-v1"),
            lambda review: review.__setitem__("scope", "assembled_document"),
            lambda review: review.__setitem__("reviewed_target_sha256", "0" * 64),
        )
        for index, mutate in enumerate(mutations):
            creator = FIX.Creator("fixture-keeps-xml-spans")
            service, _client, _host, _creator = self.setup_pipeline(
                creator=creator, max_output_tokens=8192)
            worker = service.rewrite_workers["standard"]
            request_id = "tampered-xml-projection-" + str(index)
            reviewed = json.loads(json.dumps(
                worker.run(source, "documentation", request_id)))
            mutate(reviewed["evidence"]["reviews"][0])
            reviewed["evidence_sha256"] = FIX.RW._hash(reviewed["evidence"])
            worker.run = mock.Mock(return_value=reviewed)
            request = self.prepared_request(
                service, source_text=source, request_id=request_id,
                content_type="documentation")
            result = service.handle(request)
            self.assertEqual(
                result, {"status": "BLOCK", "release_allowed": False,
                         "reason": "rewrite.worker_failed"})

    def test_guard_recomputes_long_markdown_manifest_and_rejects_tampering(self):
        source = ("# Ohje\n\n"
                  + ("Täsmällinen arvo 42 säilyy. " * 300)
                  + "\n\n```sh\necho SECRET\n```\n")
        creator = FIX.Creator("fixture-keeps-markdown-spans")
        service, _client, _host, _creator = self.setup_pipeline(
            creator=creator, max_output_tokens=8192)
        worker = service.rewrite_workers["standard"]
        reviewed = json.loads(json.dumps(
            worker.run(source, "documentation", "tampered-markdown")))
        reviewed["evidence"]["document"]["groups"][0][
            "creation_response_sha256"] = "0" * 64
        reviewed["evidence_sha256"] = FIX.RW._hash(reviewed["evidence"])
        worker.run = mock.Mock(return_value=reviewed)
        request = self.prepared_request(
            service, source_text=source, request_id="tampered-markdown",
            content_type="documentation")
        result = service.handle(request)
        self.assertEqual(result, {"status": "BLOCK", "release_allowed": False,
                                  "reason": "rewrite.worker_failed"})

    def test_guard_recomputes_yaml_manifest_and_projection(self):
        source = ('# SECRET source comment\nhero:\n  copy: "'
                  + ("Täsmällinen kohdeteksti säilyy 42. " * 240)
                  + '"\ncta: "Aloita nyt {name}."\n')
        mutations = (
            lambda value: value["evidence"]["document"]["groups"][0].__setitem__(
                "creation_response_sha256", "0" * 64),
            lambda value: value["evidence"]["reviews"][0].__setitem__(
                "review_input_sha256", "0" * 64),
            lambda value: value["evidence"]["reviews"][0].__setitem__(
                "review_input_kind", "identity-v1"),
        )
        for index, mutate in enumerate(mutations):
            creator = FIX.Creator("fixture-keeps-yaml-values")
            service, _client, _host, _creator = self.setup_pipeline(
                creator=creator, max_output_tokens=8192)
            worker = service.rewrite_workers["standard"]
            request_id = "tampered-yaml-" + str(index)
            reviewed = json.loads(json.dumps(
                worker.run(source, "documentation", request_id)))
            mutate(reviewed)
            reviewed["evidence_sha256"] = FIX.RW._hash(reviewed["evidence"])
            worker.run = mock.Mock(return_value=reviewed)
            request = self.prepared_request(
                service, source_text=source, request_id=request_id,
                content_type="documentation")
            result = service.handle(request)
            self.assertEqual(
                result, {"status": "BLOCK", "release_allowed": False,
                         "reason": "rewrite.worker_failed"})

    def test_guard_recomputes_markdown_native_projection_and_rejects_tampering(self):
        source = ("# Ohje\n\n"
                  + ("Täsmällinen kohdeteksti säilyy 42. " * 300)
                  + "\n\n```sh\necho SECRET\n```\n")
        mutations = (
            lambda review: review.__setitem__("review_input_sha256", "0" * 64),
            lambda review: review.__setitem__("review_input_kind", "identity-v1"),
            lambda review: review.__setitem__("scope", "assembled_document"),
            lambda review: review.__setitem__("reviewed_target_sha256", "0" * 64),
        )
        for index, mutate in enumerate(mutations):
            creator = FIX.Creator("fixture-keeps-markdown-spans")
            service, _client, _host, _creator = self.setup_pipeline(
                creator=creator, max_output_tokens=8192)
            worker = service.rewrite_workers["standard"]
            request_id = "tampered-markdown-projection-" + str(index)
            reviewed = json.loads(json.dumps(
                worker.run(source, "documentation", request_id)))
            mutate(reviewed["evidence"]["reviews"][0])
            reviewed["evidence_sha256"] = FIX.RW._hash(reviewed["evidence"])
            worker.run = mock.Mock(return_value=reviewed)
            request = self.prepared_request(
                service, source_text=source, request_id=request_id,
                content_type="documentation")
            result = service.handle(request)
            self.assertEqual(
                result, {"status": "BLOCK", "release_allowed": False,
                         "reason": "rewrite.worker_failed"})

    def test_guard_recomputes_po_native_projection_and_rejects_tampering(self):
        source = ('# SECRET source comment\n'
                  'msgid "SOURCE_SENTINEL must stay isolated"\n'
                  'msgstr "' + ("Täsmällinen kohdeteksti säilyy 42. " * 220)
                  + '"\n')
        mutations = (
            lambda review: review.__setitem__("review_input_sha256", "0" * 64),
            lambda review: review.__setitem__("review_input_kind", "identity-v1"),
            lambda review: review.__setitem__("scope", "assembled_document"),
            lambda review: review.__setitem__("reviewed_target_sha256", "0" * 64),
        )
        for index, mutate in enumerate(mutations):
            creator = FIX.Creator("fixture-keeps-po-values")
            service, _client, _host, _creator = self.setup_pipeline(
                creator=creator, max_output_tokens=8192)
            worker = service.rewrite_workers["standard"]
            request_id = "tampered-po-projection-" + str(index)
            reviewed = json.loads(json.dumps(
                worker.run(source, "documentation", request_id)))
            mutate(reviewed["evidence"]["reviews"][0])
            reviewed["evidence_sha256"] = FIX.RW._hash(reviewed["evidence"])
            worker.run = mock.Mock(return_value=reviewed)
            request = self.prepared_request(
                service, source_text=source, request_id=request_id,
                content_type="documentation")
            result = service.handle(request)
            self.assertEqual(
                result, {"status": "BLOCK", "release_allowed": False,
                         "reason": "rewrite.worker_failed"})

    def test_guard_recomputes_apple_strings_projection_and_rejects_tampering(self):
        source = ('/* SECRET source comment */\n"SOURCE_SENTINEL.key" = "'
                  + ("Täsmällinen kohdeteksti säilyy 42. " * 220) + '";\n')
        mutations = (
            lambda review: review.__setitem__("review_input_sha256", "0" * 64),
            lambda review: review.__setitem__("review_input_kind", "identity-v1"),
            lambda review: review.__setitem__("scope", "assembled_document"),
            lambda review: review.__setitem__("reviewed_target_sha256", "0" * 64),
        )
        for index, mutate in enumerate(mutations):
            creator = FIX.Creator("fixture-keeps-apple-strings-values")
            service, _client, _host, _creator = self.setup_pipeline(
                creator=creator, max_output_tokens=8192)
            worker = service.rewrite_workers["standard"]
            request_id = "tampered-strings-projection-" + str(index)
            reviewed = json.loads(json.dumps(
                worker.run(source, "ui", request_id)))
            mutate(reviewed["evidence"]["reviews"][0])
            reviewed["evidence_sha256"] = FIX.RW._hash(reviewed["evidence"])
            worker.run = mock.Mock(return_value=reviewed)
            request = self.prepared_request(
                service, source_text=source, request_id=request_id,
                content_type="ui")
            result = service.handle(request)
            self.assertEqual(
                result, {"status": "BLOCK", "release_allowed": False,
                         "reason": "rewrite.worker_failed"})

    def test_guard_recomputes_long_manifest_and_rejects_tampered_worker_evidence(self):
        source = ("Täsmällinen pitkä alku 42 säilyy.\n\n" * 180).strip()
        creator = FIX.Creator(lambda request: request.input["owned_source"]["text"])
        service, _client, _host, _creator = self.setup_pipeline(creator=creator)
        worker = service.rewrite_workers["standard"]
        reviewed = worker.run(source, "prose", "tampered-long")
        reviewed = json.loads(json.dumps(reviewed))
        reviewed["evidence"]["document"]["chunks"][0][
            "creation_response_sha256"] = "0" * 64
        reviewed["evidence_sha256"] = FIX.RW._hash(reviewed["evidence"])
        worker.run = mock.Mock(return_value=reviewed)
        request = self.prepared_request(
            service, source_text=source, request_id="tampered-long")
        result = service.handle(request)
        self.assertEqual(result, {"status": "BLOCK", "release_allowed": False,
                                  "reason": "rewrite.worker_failed"})
        worker.run.assert_called_once_with(source, "prose", "tampered-long")

    def request(self, **extra):
        return {"source_text": "On tärkeää huomata, että teksti on selkeä.",
                "language": "fi-FI", "profile_id": "standard", "request_id": "one",
                "content_type": "prose", **extra}

    def rewrite(self, client, **extra):
        return client.rewrite(**self.request(**extra), session_id=self.SESSION_ID,
                              session_epoch=self.SESSION_EPOCH, agent_id=self.AGENT_ID)

    def prepared_request(self, service, **extra):
        request = self.request(**extra)
        prepared = service.handle({"operation": "prepare_rewrite_context",
                                   "task_kind": "rewrite", **request,
                                   "session_id": self.SESSION_ID,
                                   "session_epoch": self.SESSION_EPOCH,
                                   "agent_id": self.AGENT_ID})
        return {"operation": "rewrite_text", **request,
                "rewrite_context_token": prepared["rewrite_context_token"],
                "session_id": self.SESSION_ID, "session_epoch": self.SESSION_EPOCH,
                "agent_id": self.AGENT_ID}

    def verify(self, service, result, **changes):
        data = self.request()
        return service.handle({**data, "operation": "verify", "task_kind": "rewrite",
                               "session_id": self.SESSION_ID,
                               "session_epoch": self.SESSION_EPOCH,
                               "agent_id": self.AGENT_ID,
                               "target_text": result["target_text"],
                               "release_token": result["release_token"], **changes})

    def test_full_api_receipt_delivery_and_content_free_audit(self):
        service, client, host, creator = self.setup_pipeline()
        result = self.rewrite(client)
        self.assertTrue(result["release_allowed"], result)
        self.assertTrue(self.verify(service, result)["valid"])
        sent = []
        client.deliver(result, source_text=self.request()["source_text"], language="fi-FI",
                       profile_id="standard", request_id="one", content_type="prose",
                       session_id=self.SESSION_ID, session_epoch=self.SESSION_EPOCH,
                       agent_id=self.AGENT_ID, channel="test", send=sent.append)
        self.assertEqual(sent, [result["target_text"]])
        audit = (self.root / "audit.jsonl").read_text()
        for secret in (self.request()["source_text"], result["target_text"], result["release_token"]):
            self.assertNotIn(secret, audit)
        self.assertEqual(len(creator.calls), 1)
        self.assertEqual(len(host.ledger), 2)

    def test_portable_delivery_uses_actual_rewrite_authorize_consume_protocol(self):
        service, client, _host, _creator = self.setup_pipeline()
        result = self.rewrite(client)
        policy = DELIVERY.HostPolicy(
            task_kind="rewrite",
            language="fi-FI",
            source_text=self.request()["source_text"],
            content_type="prose",
            profile_id="standard",
            request_id="one",
            session_id=self.SESSION_ID,
            session_epoch=self.SESSION_EPOCH,
            agent_id=self.AGENT_ID,
            channel="portable-stdout",
        )
        envelope = {
            "target_text": result["target_text"],
            "release_token": result["release_token"],
        }
        raw_envelope = json.dumps(envelope, ensure_ascii=False)
        sent = []
        with mock.patch.object(
            DELIVERY.SERVICE_CLIENT,
            "call_guard_service",
            side_effect=lambda _endpoint, request, **_kwargs: service.handle(request),
        ):
            DELIVERY.guarded_send_with_service(
                raw_envelope, policy, "test", sent.append,
            )
            with self.assertRaisesRegex(DELIVERY.DeliveryBlocked, "consumption"):
                DELIVERY.guarded_send_with_service(
                    raw_envelope, policy, "test", sent.append,
                )
        self.assertEqual(sent, [result["target_text"]])

    def test_both_pre_output_hooks_use_actual_one_time_rewrite_delivery(self):
        for hook in PRE_OUTPUT_HOOKS:
            with self.subTest(hook=hook):
                service, client, _host, _creator = self.setup_pipeline()
                result = self.rewrite(client)
                server = SERVICE._ThreadingTCPServer(("127.0.0.1", 0), SERVICE._RequestHandler)
                server.guard_service = service
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                endpoint = "tcp:127.0.0.1:" + str(server.server_address[1])
                environment = dict(os.environ)
                environment["BLUN_LANGUAGE_GUARD_SERVICE_ENDPOINT"] = endpoint
                request = {
                    "task_kind": "rewrite",
                    "source_text": self.request()["source_text"],
                    "target_text": result["target_text"],
                    "language": "fi-FI",
                    "release_token": result["release_token"],
                    "profile_id": "standard",
                    "request_id": "one",
                    "content_type": "prose",
                    "session_id": self.SESSION_ID,
                    "session_epoch": self.SESSION_EPOCH,
                    "agent_id": self.AGENT_ID,
                    "channel": "portable-hook",
                }
                tampered_request = dict(request, profile_id="wrong-profile")
                try:
                    tampered = subprocess.run(
                        [sys.executable, str(hook)],
                        input=json.dumps(tampered_request, ensure_ascii=False),
                        text=True, encoding="utf-8", capture_output=True, check=False, env=environment,
                    )
                    accepted = subprocess.run(
                        [sys.executable, str(hook)],
                        input=json.dumps(request, ensure_ascii=False),
                        text=True, encoding="utf-8", capture_output=True, check=False, env=environment,
                    )
                    replay = subprocess.run(
                        [sys.executable, str(hook)],
                        input=json.dumps(request, ensure_ascii=False),
                        text=True, encoding="utf-8", capture_output=True, check=False, env=environment,
                    )
                finally:
                    server.shutdown()
                    server.server_close()
                    thread.join(timeout=2)
                self.assertEqual(tampered.returncode, 1, tampered.stdout + tampered.stderr)
                self.assertFalse(json.loads(tampered.stdout)["allow"])
                self.assertEqual(accepted.returncode, 0, accepted.stdout + accepted.stderr)
                self.assertTrue(json.loads(accepted.stdout)["allow"])
                self.assertEqual(replay.returncode, 1, replay.stdout + replay.stderr)
                self.assertFalse(json.loads(replay.stdout)["allow"])
                combined = tampered.stdout + accepted.stdout + replay.stdout
                for secret in (
                    request["source_text"], request["target_text"], request["release_token"],
                ):
                    self.assertNotIn(secret, combined)

    def test_mutation_locale_source_purpose_and_profile_invalidate(self):
        service, client, _, _ = self.setup_pipeline()
        result = self.rewrite(client)
        for changes in ({"target_text": result["target_text"] + "\r\n"},
                        {"source_text": self.request()["source_text"] + "\r\n"},
                        {"language": "mt-MT"}, {"profile_id": "missing"},
                        {"task_kind": "translation"}, {"content_type": "marketing"}):
            with self.subTest(changes=changes):
                self.assertFalse(self.verify(service, result, **changes)["valid"])
        newer, _, _, _ = self.setup_pipeline(model_version="fixture-v2")
        self.assertFalse(self.verify(newer, result)["valid"])

    def test_rewrite_context_blocks_missing_forged_mutated_replayed_and_stale_calls(self):
        service, _, host, creator = self.setup_pipeline()
        with self.assertRaises(SERVICE.GuardProtocolError):
            service.handle({"operation": "rewrite_text", **self.request()})
        bound = self.prepared_request(service)
        for changes in ({"source_text": bound["source_text"] + " "},
                        {"language": "fi"}, {"profile_id": "missing"},
                        {"content_type": "marketing"}, {"request_id": "other"},
                        {"agent_id": "other-writer"}, {"session_id": "other-session"},
                        {"rewrite_context_token": "forged"}):
            with self.subTest(changes=changes), self.assertRaises(SERVICE.GuardProtocolError):
                service.handle({**bound, **changes})
        self.assertEqual(creator.calls, [])
        self.assertEqual(host.calls, [])
        accepted = service.handle(bound)
        self.assertTrue(accepted["release_allowed"])
        with self.assertRaises(SERVICE.GuardProtocolError):
            service.handle(bound)

        fresh = self.prepared_request(service, request_id="stale")
        service.handle({"operation": "retire_session_epoch", "session_id": self.SESSION_ID,
                        "session_epoch": self.SESSION_EPOCH})
        with self.assertRaises(SERVICE.GuardProtocolError):
            service.handle(fresh)

    def test_mcp_calls_actual_service_and_missing_host_blocks(self):
        service, _, host, _ = self.setup_pipeline()
        guard = SERVICE.GATEWAY.GUARD
        args = self.request()
        with mock.patch.object(guard, "SERVICE_ENDPOINT", "test"), \
                mock.patch.object(guard, "_service_token", return_value=""), \
                mock.patch.object(guard.SERVICE_CLIENT, "call_guard_service",
                                  side_effect=lambda endpoint, request, **kw: service.handle(request)):
            prepared = service.handle({"operation": "prepare_rewrite_context", "task_kind": "rewrite",
                                       **args, "session_id": self.SESSION_ID,
                                       "session_epoch": self.SESSION_EPOCH, "agent_id": self.AGENT_ID})
            tool_args = {**args, "rewrite_context_token": prepared["rewrite_context_token"],
                         "session_id": self.SESSION_ID, "session_epoch": self.SESSION_EPOCH,
                         "agent_id": self.AGENT_ID}
            response = guard.handle_message({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                            "params": {"name": "rewrite_text", "arguments": tool_args}})
            result = json.loads(response["result"]["content"][0]["text"])
            self.assertTrue(result["release_allowed"], result)
            self.assertEqual(len(host.calls), 2)
        with mock.patch.object(guard, "SERVICE_ENDPOINT", ""):
            self.assertEqual(guard.rewrite_text(args)["reason"], "rewrite.host_unavailable")
        absent = SERVICE.GuardService(self.root / "key", self.root / "audit2.jsonl")
        with self.assertRaises(SERVICE.GuardProtocolError):
            absent.handle({"operation": "rewrite_text", **args})

    def test_untrusted_attestations_candidate_and_failures_never_release(self):
        service, client, _, _ = self.setup_pipeline(host=FIX.Host(confidence="low"))
        for extra in ({"target_text": "Injected"}, {"attestations": {"nativeness": True}},
                      {"profile_sha256": "0" * 64}):
            with self.assertRaises(SERVICE.GuardProtocolError):
                service.handle({"operation": "rewrite_text", **self.request(), **extra})
        with self.assertRaises(ADAPTER.RewriteDeliveryBlocked):
            self.rewrite(client)
        with self.assertRaises(SERVICE.GuardProtocolError):
            service.handle({"operation": "rewrite_text", **self.request()})

    def test_one_time_grants_raw_bytes_and_delivery_outage(self):
        service, client, _, _ = self.setup_pipeline()
        result = self.rewrite(client)
        base = {"task_kind": "rewrite", "language": "fi-FI", "profile_id": "standard",
                "request_id": "one",
                "content_type": "prose", "target_text": result["target_text"],
                "session_id": self.SESSION_ID, "session_epoch": self.SESSION_EPOCH,
                "agent_id": "writer", "channel": "test"}
        grant = service.handle({**base, "operation": "authorize_delivery",
                                "source_text": self.request()["source_text"],
                                "release_token": result["release_token"]})
        replayed_authorization = service.handle({**base, "operation": "authorize_delivery",
                                                 "source_text": self.request()["source_text"],
                                                 "release_token": result["release_token"]})
        self.assertTrue(replayed_authorization["valid"])
        self.assertEqual(replayed_authorization["delivery_grant"], grant["delivery_grant"])
        for changes in ({"agent_id": "other-writer"}, {"request_id": "other-request"},
                        {"session_id": "other-session"}):
            rejected = service.handle({**base, **changes, "operation": "authorize_delivery",
                                       "source_text": self.request()["source_text"],
                                       "release_token": result["release_token"]})
            self.assertFalse(rejected["valid"])
        consume = {**base, "operation": "consume_delivery", "delivery_grant": grant["delivery_grant"],
                   "source_sha256": hashlib.sha256(self.request()["source_text"].encode()).hexdigest()}
        self.assertTrue(service.handle(consume)["valid"])
        self.assertFalse(service.handle(consume)["valid"])
        sent = []
        broken = ADAPTER.NativeRewriteClient(lambda _: {"valid": False})
        with self.assertRaises(ADAPTER.RewriteDeliveryBlocked):
            broken.deliver(result, source_text=self.request()["source_text"], language="fi-FI",
                           profile_id="standard", request_id="one", content_type="prose", session_id="session",
                           session_epoch="b" * 64, agent_id="writer", channel="test", send=sent.append)
        self.assertEqual(sent, [])

    def test_maltese_and_non_latin_reach_actual_guard(self):
        service, client, _, _ = self.setup_pipeline("It-test huwa ċar u jinftiehem.", "mt-MT")
        self.assertTrue(self.rewrite(client, language="mt-MT", source_text=
            "Huwa importanti li ngħidu li t-test huwa ċar u jinftiehem.")["release_allowed"])
        service, client, _, _ = self.setup_pipeline("這段文字很清楚。", "zh-Hant-TW")
        self.assertTrue(self.rewrite(client, language="zh-Hant-TW", request_id="chinese",
            source_text="需要指出的是，這段文字很清楚。")["release_allowed"])

    def test_short_ui_and_marketing_over_socket_and_mcp_verifier(self):
        service, _, _, _ = self.setup_pipeline("Avaa asetukset.")
        server = SERVICE._ThreadingTCPServer(("127.0.0.1", 0), SERVICE._RequestHandler)
        server.guard_service = service
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        endpoint = "tcp:127.0.0.1:" + str(server.server_address[1])
        client = ADAPTER.NativeRewriteClient(lambda req: SERVICE.CLIENT.call_guard_service(endpoint, req))
        guard = SERVICE.GATEWAY.GUARD
        verifier = next(t for t in guard.TOOLS if t["name"] == "verify_release_token")
        for content_type in ("ui", "marketing"):
            self.assertIn(content_type, verifier["inputSchema"]["properties"]["content_type"]["enum"])
            request = self.request(content_type=content_type, request_id=content_type,
                                   source_text="Voit avata asetukset tästä.")
            result = client.rewrite(**request, session_id=self.SESSION_ID,
                                    session_epoch=self.SESSION_EPOCH, agent_id=self.AGENT_ID)
            with mock.patch.object(guard, "SERVICE_ENDPOINT", endpoint), \
                    mock.patch.object(guard, "_service_token", return_value=""):
                verified = guard.handle_message({"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                    "params": {"name": "verify_release_token", "arguments": {
                        "purpose": "rewrite", "source_text": request["source_text"],
                        "language": "fi-FI", "content_type": content_type, "profile_id": "standard",
                        "target_text": result["target_text"], "release_token": result["release_token"]}}})
                self.assertTrue(json.loads(verified["result"]["content"][0]["text"])["valid"])

    def test_installed_gateway_parity_and_han_variant_measurement(self):
        installed = load("rewrite_installed_gateway", "translate-native/scripts/language_gateway.py")
        for gateway in (installed, SERVICE.GATEWAY):
            with mock.patch.object(gateway.GUARD, "rewrite_text", return_value={"status": "BLOCK"}) as rewrite:
                self.assertEqual(gateway.gate({"task_kind": "rewrite", **self.request()}), {"status": "BLOCK"})
                rewrite.assert_called_once_with(self.request())
        for locale in ("zh-Hant-TW", "zh-Hans-CN"):
            self.assertEqual(SERVICE.QUALITY.script_report("中文文字", locale)["status"], "pass")
            self.assertEqual(SERVICE.QUALITY.script_report("English words", locale)["status"], "fail")
        self.assertEqual(SERVICE.QUALITY.script_report("ꆈꌠ", "ii-Yiii")["status"], "not-evaluated")


if __name__ == "__main__":
    unittest.main()

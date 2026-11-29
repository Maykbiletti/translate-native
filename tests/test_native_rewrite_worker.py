"""Synthetic adapter fixtures, not native quality or authorship evidence."""
import importlib.util
import json
import contextlib
import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "test_native_rewrite_module", ROOT / "integrations/native_rewrite_worker.py")
RW = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(RW)


class Creator:
    def __init__(self, target, error=None):
        self.target, self.error, self.calls = target, error, []

    def invoke(self, request):
        self.calls.append(request)
        if self.error:
            raise self.error
        candidate = self.target(request) if callable(self.target) else self.target
        if request.input["response_schema"]["schema"] == RW.LONG_SCHEMA:
            return {"schema": RW.LONG_SCHEMA, "phase": "transcreation",
                    "locale": request.input["target"]["locale"],
                    "chunk_id": request.input["chunk_id"],
                    "completion_status": "complete", "candidate": candidate}
        if request.input["response_schema"]["schema"] == RW.LONG_JSON_SCHEMA:
            values = (candidate if isinstance(candidate, list)
                      and len(candidate) == len(request.input["owned_values"])
                      else [item["text"] for item in request.input["owned_values"]])
            return {"schema": RW.LONG_JSON_SCHEMA, "phase": "transcreation",
                    "locale": request.input["target"]["locale"],
                    "chunk_id": request.input["chunk_id"],
                    "completion_status": "complete",
                    "values": [{"value_id": item["value_id"], "candidate": value}
                               for item, value in zip(request.input["owned_values"], values)]}
        if request.input["response_schema"]["schema"] == RW.LONG_YAML_SCHEMA:
            values = (candidate if isinstance(candidate, list)
                      and len(candidate) == len(request.input["owned_values"])
                      else [item["text"] for item in request.input["owned_values"]])
            return {"schema": RW.LONG_YAML_SCHEMA, "phase": "transcreation",
                    "locale": request.input["target"]["locale"],
                    "chunk_id": request.input["chunk_id"],
                    "completion_status": "complete",
                    "values": [{"value_id": item["value_id"], "candidate": value}
                               for item, value in zip(request.input["owned_values"], values)]}
        if request.input["response_schema"]["schema"] == RW.LONG_HTML_SCHEMA:
            values = (candidate if isinstance(candidate, list)
                      and len(candidate) == len(request.input["owned_values"])
                      else [item["text"] for item in request.input["owned_values"]])
            return {"schema": RW.LONG_HTML_SCHEMA, "phase": "transcreation",
                    "locale": request.input["target"]["locale"],
                    "chunk_id": request.input["chunk_id"],
                    "completion_status": "complete",
                    "values": [{"value_id": item["value_id"], "candidate": value}
                               for item, value in zip(request.input["owned_values"], values)]}
        if request.input["response_schema"]["schema"] == RW.LONG_XML_SCHEMA:
            values = (candidate if isinstance(candidate, list)
                      and len(candidate) == len(request.input["owned_values"])
                      else [item["text"] for item in request.input["owned_values"]])
            return {"schema": RW.LONG_XML_SCHEMA, "phase": "transcreation",
                    "locale": request.input["target"]["locale"],
                    "chunk_id": request.input["chunk_id"],
                    "completion_status": "complete",
                    "values": [{"value_id": item["value_id"], "candidate": value}
                               for item, value in zip(request.input["owned_values"], values)]}
        if request.input["response_schema"]["schema"] == RW.LONG_MARKDOWN_SCHEMA:
            values = (candidate if isinstance(candidate, list)
                      and len(candidate) == len(request.input["owned_values"])
                      else [item["text"] for item in request.input["owned_values"]])
            return {"schema": RW.LONG_MARKDOWN_SCHEMA, "phase": "transcreation",
                    "locale": request.input["target"]["locale"],
                    "chunk_id": request.input["chunk_id"],
                    "completion_status": "complete",
                    "values": [{"value_id": item["value_id"], "candidate": value}
                               for item, value in zip(request.input["owned_values"], values)]}
        if request.input["response_schema"]["schema"] == RW.LONG_PO_SCHEMA:
            values = (candidate if isinstance(candidate, list)
                      and len(candidate) == len(request.input["owned_values"])
                      else [item["text"] for item in request.input["owned_values"]])
            return {"schema": RW.LONG_PO_SCHEMA, "phase": "transcreation",
                    "locale": request.input["target"]["locale"],
                    "chunk_id": request.input["chunk_id"],
                    "completion_status": "complete",
                    "values": [{"value_id": item["value_id"], "candidate": value}
                               for item, value in zip(request.input["owned_values"], values)]}
        if request.input["response_schema"]["schema"] == RW.LONG_APPLE_STRINGS_SCHEMA:
            values = (candidate if isinstance(candidate, list)
                      and len(candidate) == len(request.input["owned_values"])
                      else [item["text"] for item in request.input["owned_values"]])
            return {"schema": RW.LONG_APPLE_STRINGS_SCHEMA,
                    "phase": "transcreation",
                    "locale": request.input["target"]["locale"],
                    "chunk_id": request.input["chunk_id"],
                    "completion_status": "complete",
                    "values": [{"value_id": item["value_id"], "candidate": value}
                               for item, value in zip(request.input["owned_values"], values)]}
        if request.input["response_schema"]["schema"] == RW.LONG_SUBTITLE_SCHEMA:
            values = (candidate if isinstance(candidate, list)
                      and len(candidate) == len(request.input["owned_values"])
                      else [item["text"] for item in request.input["owned_values"]])
            return {"schema": RW.LONG_SUBTITLE_SCHEMA, "phase": "transcreation",
                    "locale": request.input["target"]["locale"],
                    "chunk_id": request.input["chunk_id"],
                    "completion_status": "complete",
                    "values": [{"value_id": item["value_id"], "candidate": value}
                               for item, value in zip(request.input["owned_values"], values)]}
        return {"schema": RW.WORKER.CANDIDATE_SCHEMA, "phase": "transcreation",
                "locale": request.input["target"]["locale"], "candidate": candidate}

    def verified_completion(self, request, response):
        return {
            "schema": RW.SUBAGENTS.CREATOR_COMPLETION_SCHEMA,
            "request_sha256": RW.SUBAGENTS._hash(request.as_payload()),
            "response_sha256": RW.SUBAGENTS._hash(response),
            "finish_reason": "complete",
            "output_tokens": max(1, len(json.dumps(response, ensure_ascii=False)) // 4),
            "provider_execution_id": "fixture-" + request.request_id[-48:],
        }

    def verify_completion(self, evidence, request, response):
        return evidence == self.verified_completion(request, response)


class Host:
    """Trusted in-memory fixture ledger; no actual model is called."""
    def __init__(self, confidence="high", mutation=None, error=None, review_factory=None):
        self.confidence, self.mutation, self.error = confidence, mutation, error
        self.review_factory = review_factory
        self.calls, self.ledger = [], {}

    def run_isolated(self, task, *, control):
        self.calls.append((task, control))
        if self.error:
            raise self.error
        key = control["execution_key"]
        if key not in self.ledger:
            response = {"schema": RW.REVIEW_SCHEMA, "phase": task["phase"],
                        "locale": task["input"]["target"]["locale"], "status": "PASS",
                        "confidence": self.confidence, "blocking_defects": [], "major_defects": [],
                        "uncertainties": ([] if self.confidence == "high" else [{
                            "class": "fixture_uncertainty", "reason": "Synthetic low confidence.",
                            "evidence_needed": "Independent native fixture evidence."}])}
            if task["phase"] == "target_native":
                response["holistic_assessment"] = {
                    "reads_as_native_original": True,
                    "reason": "Synthetic fixture marks the complete candidate as native.",
                    "repair_scope": "none",
                    "dimensions": {name: "PASS" for name in RW.NATIVE_DIMENSIONS},
                }
            if self.confidence == "low":
                response["status"] = "FAIL"
                if task["phase"] == "target_native":
                    response["holistic_assessment"][
                        "reads_as_native_original"] = False
                    response["holistic_assessment"]["dimensions"][
                        "idiom_and_word_choice"] = "NOT_ASSESSED"
            if self.review_factory is not None:
                response = self.review_factory(task, response)
            fields = {"schema", "execution_key", "request_sha256", "task_sha256",
                      "phase", "previous_receipt_sha256", "model_id", "model_version",
                      "inherit_context", "tools", "max_delegation_depth"}
            receipt = {k: control[k] for k in fields}
            receipt.update(response_sha256=RW.SUBAGENTS._hash(response),
                           agent_id="reviewer:" + task["phase"], session_id="isolated:" + key,
                           usage={"fixture": "test-only"})
            self.ledger[key] = {"response": response, "receipt": receipt}
        reply = json.loads(json.dumps(self.ledger[key]))
        if self.mutation:
            self.mutation(reply)
        return reply

    def verify_execution(self, receipt, *, control):
        return receipt == self.ledger[control["execution_key"]]["receipt"]


def profile(locale="fi-FI", **updates):
    return {"locale": locale, "audience": "General readers", "tone_profile": "Clear and personal",
            "target_terms": [], "profile_version": "fixture-profile-v1",
            "prompt_version": "fixture-prompt-v1", "software_version": "fixture-software-v1",
            "native_evidence": {
                "version": "fixture-not-real-quality-evidence-v1", "sha256": "f" * 64,
                "locale": locale, "dialect": updates.get("dialect"),
                "content_types": sorted(RW.TYPES), "reviewer_kind": "qualified_native_reference",
                "reviewer_id": "synthetic-fixture-native-reference"},
            **updates}


class RewriteTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "rewrite.sqlite"

    def worker(self, target="Tämä on selkeä teksti.", host=None, locale="fi-FI", **options):
        creator = options.pop("creator", Creator(target))
        worker = RW.NativeRewriteWorker(
            creator, host or Host(), ledger_path=self.path,
            creator_id="writer", creator_session_id="writer-session",
            model_id="fixture-model", model_version="fixture-model-1",
            host_policy_version="fixture-host-v1", profile=options.pop("profile", profile(locale)),
            **options)
        return worker, creator

    def test_locales_original_native_then_fidelity_and_exact_evidence(self):
        for index, (locale, original, revised) in enumerate((
            ("fi-FI", "On tärkeää huomata, että teksti on selkeä.", "Teksti on selkeä."),
            ("mt-MT", "Huwa importanti li ngħidu li t-test huwa ċar.", "It-test huwa ċar."),
            ("zh-Hant-TW", "需要指出的是，這段文字很清楚。", "這段文字很清楚。"),
            ("ar", "من المهم أن نذكر أن النص واضح.", "النص واضح."),
        )):
            host = Host()
            worker, creator = self.worker(revised, host, locale)
            result = worker.run(original, "prose", "case-" + str(index))
            self.assertEqual(result["target_text"], revised)
            self.assertNotIn("release_token", result)
            self.assertEqual(result["evidence_sha256"], RW._hash(result["evidence"]))
            self.assertEqual(result["evidence"]["source_sha256"], RW._text_hash(original))
            self.assertEqual([task["phase"] for task, _ in host.calls],
                             ["target_native", "source_fidelity"])
            native, control = host.calls[0]
            self.assertNotIn(original, json.dumps(native, ensure_ascii=False))
            for forbidden in ("source", "job_id", "provider_id", "creator_session_id"):
                self.assertNotIn('"' + forbidden + '"', json.dumps(native))
            self.assertEqual(control["tools"], [])
            self.assertFalse(control["inherit_context"])
            self.assertEqual(host.calls[1][0]["input"]["source"]["text"], original)
            self.assertEqual(len(creator.calls), 1)

    def test_idempotency_restart_reverifies_host_but_never_recreates(self):
        host = Host()
        first, creator = self.worker(host=host)
        result = first.run("Original text.", "prose", "same")
        other, new_creator = self.worker(host=host)
        self.assertEqual(other.run("Original text.", "prose", "same"), result)
        self.assertEqual(len(creator.calls), 1)
        self.assertEqual(new_creator.calls, [])
        self.assertEqual(len(host.ledger), 2)

    def test_changed_text_profile_and_type_cannot_reuse_request(self):
        worker, creator = self.worker()
        worker.run("Original.", "prose", "bound")
        for source, kind in (("Changed.", "prose"), ("Original.", "marketing")):
            with self.assertRaisesRegex(RW.NativeRewriteBlocked, "idempotency_conflict"):
                worker.run(source, kind, "bound")
        revised, _ = self.worker(profile=profile(prompt_version="v2"))
        with self.assertRaisesRegex(RW.NativeRewriteBlocked, "idempotency_conflict"):
            revised.run("Original.", "prose", "bound")
        self.assertEqual(len(creator.calls), 1)

    def test_unchanged_and_condensed_text_not_translation_identity_or_volume_errors(self):
        text = "Tämä on jo hyvä teksti."
        worker, _ = self.worker(text)
        self.assertEqual(worker.run(text, "prose", "unchanged-short")["target_text"], text)

        refrain = ("la la la " * 4000).strip()
        worker, creator = self.worker(
            lambda request: request.input["owned_source"]["text"],
            max_output_tokens=8192)
        result = worker.run(refrain, "prose", "unchanged-long")
        self.assertEqual(result["target_text"], refrain)
        self.assertGreater(len(creator.calls), 1)
        self.assertTrue(worker.validate_document_evidence(
            refrain, result["target_text"], result["evidence"]["document"],
            content_type="prose", request_id="unchanged-long",
            correction_history=[]))

    def test_corrupt_receipts_locales_self_review_and_confidence_block(self):
        cases = [lambda r: r["receipt"].update(agent_id="writer"),
                 lambda r: r["receipt"].update(phase="source_fidelity"),
                 lambda r: r["response"].update(locale="mt-MT"),
                 lambda r: r["receipt"].update(request_sha256="0" * 64)]
        for index, mutate in enumerate(cases):
            worker, _ = self.worker(host=Host(mutation=mutate))
            with self.assertRaises(RW.NativeRewriteBlocked):
                worker.run("Original.", "prose", "invalid-" + str(index))
        host = Host(confidence="low")
        worker, _ = self.worker(host=host)
        with self.assertRaisesRegex(RW.NativeRewriteBlocked, "uncertainty_requires_review"):
            worker.run("Original.", "prose", "low")
        self.assertEqual(len(host.calls), 1)

    def test_failures_are_terminal_and_crash_ambiguity_does_not_create(self):
        creator = Creator("unused", TimeoutError())
        worker, _ = self.worker(creator=creator)
        for _ in range(2):
            with self.assertRaises(RW.NativeRewriteBlocked):
                worker.run("Original.", "prose", "failure")
        self.assertEqual(len(creator.calls), 1)
        clean, creator = self.worker()
        binding = RW._hash({"source_sha256": RW._text_hash("Original."),
                            "profile_policy": clean._policy_hash,
                            "content_type": "prose", "request_id": "crashed"})
        with contextlib.closing(sqlite3.connect(self.path)) as connection, connection:
            connection.execute("INSERT INTO native_rewrites VALUES (?,?,?,NULL,NULL)",
                               ("crashed", binding, "creating"))
        with self.assertRaisesRegex(RW.NativeRewriteBlocked, "creation_outcome_unknown"):
            clean.run("Original.", "prose", "crashed")
        self.assertFalse(creator.calls)

    def test_crash_after_creation_resumes_persisted_candidate(self):
        class SimulatedCrash(BaseException):
            pass
        host = Host(error=SimulatedCrash())
        worker, creator = self.worker(host=host)
        with self.assertRaises(SimulatedCrash):
            worker.run("Original.", "prose", "resume")
        host.error = None
        restored, never_called = self.worker(host=host)
        result = restored.run("Original.", "prose", "resume")
        self.assertEqual(result["target_text"], creator.target)
        self.assertEqual(len(creator.calls), 1)
        self.assertFalse(never_called.calls)

    def test_concurrent_same_request_reserves_creator_before_external_work(self):
        entered, release = threading.Event(), threading.Event()
        class WaitingCreator(Creator):
            def invoke(self, request):
                entered.set()
                if not release.wait(5):
                    raise TimeoutError
                return super().invoke(request)
        creator = WaitingCreator("Selkeä teksti.")
        worker, _ = self.worker(creator=creator)
        other, second_creator = self.worker()
        outcomes = []
        def execute():
            try:
                outcomes.append(worker.run("Original.", "prose", "concurrent"))
            except Exception as error:
                outcomes.append(error)
        thread = threading.Thread(target=execute)
        thread.start()
        try:
            self.assertTrue(entered.wait(5))
            with self.assertRaisesRegex(RW.NativeRewriteBlocked, "creation_outcome_unknown"):
                other.run("Original.", "prose", "concurrent")
            self.assertFalse(second_creator.calls)
        finally:
            release.set()
            thread.join(5)
        self.assertEqual(len(outcomes), 1)
        self.assertIsInstance(outcomes[0], dict)
        self.assertEqual(len(creator.calls), 1)

    def test_concurrent_long_request_cannot_poison_segment_owner_or_restart_it(self):
        entered, release = threading.Event(), threading.Event()

        class WaitingCreator(Creator):
            def invoke(self, request):
                if not self.calls:
                    entered.set()
                    if not release.wait(5):
                        raise TimeoutError
                return super().invoke(request)

        source = ("Pitkä omistettu osa säilyy kokonaisena 42. " * 180).strip()
        creator = WaitingCreator(lambda request: request.input["owned_source"]["text"])
        worker, _ = self.worker(creator=creator)
        other, second_creator = self.worker(
            creator=Creator(lambda request: request.input["owned_source"]["text"]))
        outcomes = []

        def execute():
            try:
                outcomes.append(worker.run(source, "prose", "long-concurrent"))
            except Exception as error:
                outcomes.append(error)

        thread = threading.Thread(target=execute)
        thread.start()
        try:
            self.assertTrue(entered.wait(5))
            with self.assertRaisesRegex(
                    RW.NativeRewriteBlocked, "long_document_segment_outcome_unknown"):
                other.run(source, "prose", "long-concurrent")
            self.assertFalse(second_creator.calls)
        finally:
            release.set()
            thread.join(5)
        self.assertEqual(len(outcomes), 1)
        self.assertIsInstance(outcomes[0], dict)
        self.assertEqual(outcomes[0]["target_text"], source)
        expected = len(outcomes[0]["evidence"]["document"]["chunks"])
        self.assertEqual(len(creator.calls), expected)

    def test_protected_structure_code_and_distinct_numbers(self):
        safe = 'Pay 12, not 21. {{name}} `x=1` https://example.test/'
        self.assertEqual(RW.integrity_errors(safe, safe), [])
        self.assertTrue(RW.integrity_errors(safe, safe.replace("x=1", "x=2")))
        self.assertTrue(RW.integrity_errors('{"a":"Hei"}', '{"b":"Hei"}'))
        worker, _ = self.worker("Hei {{other}}")
        with self.assertRaisesRegex(RW.NativeRewriteBlocked, "integrity_failed"):
            worker.run("Hei {{name}}", "prose", "syntax")

    def test_dialect_is_explicit_source_free_profile_and_unavailable_host_blocks(self):
        host = Host()
        worker, _ = self.worker(host=host, profile=profile("de-AT", dialect="Viennese, restrained"))
        worker.run("Original.", "prose", "dialect")
        self.assertEqual(host.calls[0][0]["input"]["target"]["dialect"], "Viennese, restrained")
        with self.assertRaises(RW.NativeRewriteBlocked):
            self.worker(host=object())
        for invalid in ({"source": "SECRET"}, {"locale": "auto"}, {"dialect": ""}):
            with self.assertRaises(RW.NativeRewriteBlocked):
                self.worker(profile=profile(**invalid))

    def test_missing_or_inapplicable_native_evidence_never_starts_model(self):
        for index, change in enumerate((None, {"locale": "wrong"}, {"dialect": "other"},
                                        {"content_types": ["ui"]},
                                        {"reviewer_kind": "independent_model_evaluation",
                                         "reviewer_id": "fixture-model"})):
            configured = profile()
            if change is None:
                configured.pop("native_evidence")
            else:
                configured["native_evidence"].update(change)
            worker, creator = self.worker(profile=configured)
            with self.assertRaisesRegex(RW.NativeRewriteBlocked, "native_evidence_required"):
                worker.run("Original.", "prose", "evidence-" + str(index))
            self.assertFalse(creator.calls)

    def test_effective_profile_binding_includes_budget_and_host_policy(self):
        first, _ = self.worker()
        second, _ = self.worker(max_output_tokens=2048)
        self.assertNotEqual(first.profile_sha256, second.profile_sha256)

        legacy, _ = self.worker("Lyhyt teksti.", max_output_tokens=128)
        self.assertEqual(legacy.run("Lyhyt teksti.", "prose", "legacy-128")[
            "target_text"], "Lyhyt teksti.")
        legacy_long, creator = self.worker(
            creator=Creator("unused"), max_output_tokens=512)
        with self.assertRaisesRegex(
                RW.NativeRewriteBlocked, "long_document_budget_insufficient"):
            legacy_long.run("Pitkä teksti. " * 500, "prose", "legacy-long")
        self.assertFalse(creator.calls)

    def test_html_effective_policy_changes_release_binding(self):
        first, _ = self.worker()
        original = set(RW.HTMLRW.TRANSLATABLE_ATTRIBUTES)
        original_end_tag = RW.HTMLRW._END_TAG
        try:
            RW.HTMLRW.TRANSLATABLE_ATTRIBUTES.add("data-rewrite-copy")
            second, _ = self.worker()
            self.assertNotEqual(first.profile_sha256, second.profile_sha256)
            RW.HTMLRW._END_TAG = RW.re.compile(
                RW.HTMLRW.END_TAG_PATTERN + "(?:)")
            third, _ = self.worker()
            self.assertNotEqual(second.profile_sha256, third.profile_sha256)
        finally:
            RW.HTMLRW._END_TAG = original_end_tag
            RW.HTMLRW.TRANSLATABLE_ATTRIBUTES.clear()
            RW.HTMLRW.TRANSLATABLE_ATTRIBUTES.update(original)

    def test_markdown_effective_policy_changes_release_binding(self):
        first, _ = self.worker()
        original = RW.MDRW.MARKDOWN_INTENT_PATTERN
        original_protected = RW.MDRW.PROTECTED
        try:
            RW.MDRW.MARKDOWN_INTENT_PATTERN = RW.re.compile(
                original.pattern + "(?:)", original.flags)
            second, _ = self.worker()
            self.assertNotEqual(first.profile_sha256, second.profile_sha256)
            RW.MDRW.PROTECTED = RW.re.compile(
                original_protected.pattern, RW.re.ASCII)
            third, _ = self.worker()
            self.assertNotEqual(second.profile_sha256, third.profile_sha256)
        finally:
            RW.MDRW.MARKDOWN_INTENT_PATTERN = original
            RW.MDRW.PROTECTED = original_protected

    def test_po_effective_policy_changes_release_binding(self):
        first, _ = self.worker()
        original = RW.PORW._DIRECTIVE
        try:
            RW.PORW._DIRECTIVE = RW.re.compile(original.pattern + "(?:)",
                                                original.flags)
            second, _ = self.worker()
            self.assertNotEqual(first.profile_sha256, second.profile_sha256)
        finally:
            RW.PORW._DIRECTIVE = original

    def test_long_document_completion_capacity_structure_and_manifest_fail_closed(self):
        class LengthLimitedCreator(Creator):
            def verified_completion(self, request, response):
                evidence = super().verified_completion(request, response)
                evidence["finish_reason"] = "length"
                return evidence

        class MissingCompletionCreator(Creator):
            verified_completion = None

        source = ("Kappale säilyttää kaikki tiedot ja numeron 42. " * 180).strip()
        worker, creator = self.worker(creator=LengthLimitedCreator(
            lambda request: request.input["owned_source"]["text"]))
        with self.assertRaises(RW.NativeRewriteBlocked):
            worker.run(source, "prose", "length-limited")
        self.assertEqual(len(creator.calls), 1)
        worker, creator = self.worker(creator=MissingCompletionCreator(
            lambda request: request.input["owned_source"]["text"]))
        with self.assertRaisesRegex(
                RW.NativeRewriteBlocked, "creator_completion_unavailable"):
            worker.run(source, "prose", "completion-missing")
        self.assertEqual(len(creator.calls), 1)

        too_large = ("Liian pitkä asiakirja. " * 1000).strip()
        worker, creator = self.worker(creator=Creator("unused"), max_output_tokens=2048)
        with self.assertRaisesRegex(RW.NativeRewriteBlocked, "long_document_too_large"):
            worker.run(too_large, "prose", "too-large")
        self.assertFalse(creator.calls)

        structured = json.dumps({"content": "pitkä " * 1000}, ensure_ascii=False)
        worker, creator = self.worker(creator=Creator("unchanged-json-values"))
        structured_result = worker.run(structured, "prose", "structured-long")
        self.assertEqual(structured_result["target_text"], structured)
        self.assertEqual(structured_result["evidence"]["document"]["schema"],
                         RW.LONG_JSON_EVIDENCE_SCHEMA)
        self.assertGreater(len(creator.calls), 1)
        self.assertTrue(worker.validate_document_evidence(
            structured, structured_result["target_text"],
            structured_result["evidence"]["document"], content_type="prose",
            request_id="structured-long", correction_history=[]))

        clean_worker, _ = self.worker(
            creator=Creator(lambda request: request.input["owned_source"]["text"]),
            max_output_tokens=8192)
        accepted = clean_worker.run(source, "prose", "manifest-valid")
        mutations = (
            lambda document: document["chunks"][0].__setitem__(
                "target_end", document["chunks"][0]["target_end"] + 1),
            lambda document: document["chunks"].reverse(),
            lambda document: document["chunks"][0].__setitem__(
                "creation_request_sha256", "0" * 64),
            lambda document: document["chunks"][0].__setitem__(
                "creation_response_sha256", "0" * 64),
            lambda document: document["chunks"][0].__setitem__(
                "creation_status", "reused"),
            lambda document: document["chunks"][0].__setitem__(
                "completion_status", "length"),
            lambda document: document["chunks"][0]["creator_completion"].__setitem__(
                "finish_reason", "length"),
            lambda document: document["chunks"][0]["creator_completion"].__setitem__(
                "provider_execution_id", "forged-execution"),
        )
        for mutate in mutations:
            document = json.loads(json.dumps(accepted["evidence"]["document"]))
            mutate(document)
            self.assertFalse(clean_worker.validate_document_evidence(
                source, accepted["target_text"], document, content_type="prose",
                request_id="manifest-valid", correction_history=[]))

    def test_no_whitespace_segmentation_uses_explicit_sentence_boundaries(self):
        japanese = ("自然な文章です。家族👨‍👩‍👧‍👦と番号42を保ちます。" * 120)
        manifest, chunks, separators, prefix, suffix = RW._document_plan(
            japanese, 512, RW.LONG_MAX_CHUNKS)
        self.assertEqual(manifest["segmentation_policy"],
                         RW.LONG_SEGMENTATION_POLICY)
        self.assertEqual(prefix + "".join(
            body + separators[index] for index, (_item, body) in enumerate(chunks)
        ) + suffix, japanese)
        for _item, body in chunks[:-1]:
            self.assertIn(body[-1], ".!?。！？｡؟।॥")

    def test_long_json_preserves_container_bytes_and_uses_whole_document_reviews(self):
        source = ("\ufeff{\n"
                  '  "a/b~c": "' + ("Selkeä arvo 42 ja ääkköset. " * 80) + '",\n'
                  '  "a": {"b": "Toinen arvo säilyy."},\n'
                  '  "array": [true, null, -0, 1e+02, "اقتباس واضح"],\n'
                  '  "placeholder": "{{name}} https://example.test/"\n'
                  "}\n")
        host = Host()
        worker, creator = self.worker(
            creator=Creator("fixture-keeps-owned-values"), host=host,
            max_output_tokens=2048)
        result = worker.run(source, "documentation", "long-json-lossless")
        self.assertEqual(result["target_text"], source)
        document = result["evidence"]["document"]
        self.assertEqual(document["schema"], RW.LONG_JSON_EVIDENCE_SCHEMA)
        paths = [item["path"] for item in document["manifest"]["values"]]
        self.assertIn("#/k:a~1b~0c", paths)
        self.assertIn("#/k:a/k:b", paths)
        self.assertEqual([task["phase"] for task, _control in host.calls],
                         ["target_native", "source_fidelity"])
        native, fidelity = (task for task, _control in host.calls)
        self.assertNotIn("source", native["input"])
        self.assertNotIn("manifest", json.dumps(native))
        self.assertEqual(native["input"]["candidate"],
                         RW.JSONRW.native_review_text(source))
        for forbidden in ('"a/b~c"', '"a"', '"array"', '"placeholder"',
                          '"enabled"', '1e+02'):
            self.assertNotIn(forbidden, native["input"]["candidate"])
        self.assertEqual(fidelity["input"]["source"]["text"], source)
        self.assertEqual(fidelity["input"]["candidate"], source)
        native_evidence, fidelity_evidence = result["evidence"]["reviews"]
        self.assertEqual(native_evidence["scope"], "target_projection")
        self.assertEqual(native_evidence["review_input_kind"],
                         RW.JSONRW.NATIVE_REVIEW_PROJECTION)
        self.assertEqual(native_evidence["review_input_sha256"],
                         RW._text_hash(RW.JSONRW.native_review_text(source)))
        self.assertEqual(native_evidence["reviewed_target_sha256"],
                         RW._text_hash(source))
        self.assertEqual(fidelity_evidence["scope"], "assembled_document")
        self.assertEqual(fidelity_evidence["review_input_kind"],
                         RW.ASSEMBLED_REVIEW_INPUT)
        self.assertTrue(worker.validate_document_evidence(
            source, result["target_text"], document, content_type="documentation",
            request_id="long-json-lossless", correction_history=[]))
        self.assertGreaterEqual(len(creator.calls), 1)

    def test_json_native_review_projection_is_key_and_structure_blind(self):
        source = ('{"SOURCE_SENTINEL.title":"Selkeä otsikko 42.",'
                  '"nested":{"SECRET.key":"Toinen arvo {name}."},'
                  '"empty":"","count":42,"enabled":true}')
        self.assertEqual(
            RW.JSONRW.native_review_text(source),
            "Selkeä otsikko 42.\n\nToinen arvo {name}.")
        projection = RW.JSONRW.native_review_text(source)
        for forbidden in ("SOURCE_SENTINEL", "SECRET", "nested", "count",
                          "enabled", "true", "42,"):
            self.assertNotIn(forbidden, projection)
        self.assertEqual(RW.JSONRW.language_validation_text(source), projection)

    def test_short_json_native_review_is_metadata_blind(self):
        source = ('{"SOURCE_SENTINEL.key":"Luonteva teksti säilyttää luvun 42.",'
                  '"SECRET.enabled":true}')
        host = Host()
        worker, _creator = self.worker(creator=Creator(source), host=host)
        result = worker.run(source, "ui", "short-json-source-blind")
        native, fidelity = (task for task, _control in host.calls)
        self.assertEqual(native["input"]["candidate"],
                         "Luonteva teksti säilyttää luvun 42.")
        self.assertNotIn("SOURCE_SENTINEL", json.dumps(native, ensure_ascii=False))
        self.assertNotIn("SECRET", json.dumps(native, ensure_ascii=False))
        self.assertEqual(fidelity["input"]["source"]["text"], source)
        self.assertEqual(fidelity["input"]["candidate"], source)
        self.assertNotIn("scope", result["evidence"]["reviews"][0])
        self.assertEqual(result["evidence"]["reviews"][0]["review_input_kind"],
                         RW.JSONRW.NATIVE_REVIEW_PROJECTION)

    def test_adapter_rejects_caller_selected_json_identity_projection(self):
        source = '{"SOURCE_SENTINEL.key":"Luonteva kohdeteksti."}'
        host, creator = Host(), Creator(source)
        worker, _ = self.worker(creator=creator, host=host)
        provider = worker._adapter(creator)
        job = {
            "job_id": "native-rewrite-json-projection-attack",
            "provider": {"id": provider.provider_id,
                         "model_id": worker._options["model_id"],
                         "model_version": worker._options["model_version"]},
        }
        data = {
            **worker._request_base("ui", job["job_id"]),
            "source": {"text": source, "locale": worker.locale,
                       "sha256": RW._text_hash(source)},
            "glossary": [], **worker._options["native_brief"],
            "native_review_projection": RW.IDENTITY_REVIEW_PROJECTION,
            "budgets": {"timeout_seconds": worker._options["timeout_seconds"],
                        "max_output_tokens": worker._options["max_output_tokens"]},
            "response_schema": {"schema": RW.WORKER.CANDIDATE_SCHEMA,
                                "phase": "transcreation", "locale": worker.locale,
                                "candidate": "complete revised original"},
        }
        request = RW.WORKER._request(job, "transcreation", RW.CREATION, data)
        with self.assertRaisesRegex(
                RW.SUBAGENTS.SubagentReviewBlocked, "invalid_projection"):
            provider.invoke(request)
        self.assertFalse(creator.calls)
        self.assertFalse(host.calls)

    def test_json_duplicate_keys_nonfinite_and_surrogates_block_before_model(self):
        cases = (
            '{"a":"eins","a":"zwei"}',
            '{"a":"eins","\\u0061":"zwei"}',
            '{"a":"eins","a":"zwei"} trailing',
            '{"a":NaN}',
            '{"a":"\\ud800"}',
        )
        for index, source in enumerate(cases):
            worker, creator = self.worker(creator=Creator("unused"))
            with self.subTest(source=source), self.assertRaisesRegex(
                    RW.NativeRewriteBlocked, "long_json_invalid"):
                worker.run(source, "prose", "invalid-json-" + str(index))
            self.assertFalse(creator.calls)

    def test_bracketed_refrain_and_placeholder_prose_remain_plain_text(self):
        sources = (
            "[Refrain]\n" + ("Sing this intentional refrain again. " * 220),
            "{name} starts this line. " + ("Keep the simple wording and number 42. " * 220),
        )
        for index, source in enumerate(sources):
            worker, creator = self.worker(
                creator=Creator(lambda request: request.input["owned_source"]["text"]))
            result = worker.run(source, "prose", "bracketed-prose-" + str(index))
            self.assertEqual(source, result["target_text"])
            self.assertTrue(creator.calls)
            self.assertEqual(result["evidence"]["document"]["schema"],
                             RW.LONG_EVIDENCE_SCHEMA)

    def test_top_level_json_string_uses_json_plan_and_retains_quotes(self):
        source = json.dumps(("Selkeä pitkä arvo 42. " * 400).strip(), ensure_ascii=False)
        worker, creator = self.worker(creator=Creator("unchanged"))
        result = worker.run(source, "prose", "top-level-json-string")
        self.assertEqual(source, result["target_text"])
        self.assertEqual(result["evidence"]["document"]["schema"],
                         RW.LONG_JSON_EVIDENCE_SCHEMA)
        self.assertEqual(json.loads(result["target_text"]), json.loads(source))
        for call in creator.calls:
            for item in call.input["owned_values"]:
                self.assertNotIn("path", item)
                self.assertEqual(
                    set(item),
                    {"value_id", "text", "sha256", "previous_context", "next_context"},
                )

    def test_long_json_noop_retains_original_escape_tokens_byte_exactly(self):
        source = ('{"copy":"\\u00E4\\/x\\u0061", "padding":"'
                  + ("Selkeä arvo. " * 350) + '"}')
        worker, _creator = self.worker(creator=Creator("unchanged"))
        result = worker.run(source, "prose", "json-escaped-noop")
        self.assertEqual(source, result["target_text"])
        self.assertIn('"\\u00E4\\/x\\u0061"', result["target_text"])

    def test_extreme_json_number_change_is_blocked_and_planner_bounds_errors(self):
        source = '{"n":1e1000000,"copy":"Selkeä arvo 42."}'
        target = '{"n":1e9999999,"copy":"Selkeä arvo 42."}'
        worker, _creator = self.worker(creator=Creator(target))
        with self.assertRaises(RW.NativeRewriteBlocked):
            worker.run(source, "prose", "extreme-number")
        huge, changed = "9" * 5000, "8" * 5000
        short_worker, _creator = self.worker(
            creator=Creator(changed), max_output_tokens=8192)
        with self.assertRaises(RW.NativeRewriteBlocked):
            short_worker.run(huge, "prose", "huge-top-level-integer")
        self.assertEqual([], RW.JSONRW.parse_leaves(huge))

        long_huge = "9" * 8000
        long_worker, long_creator = self.worker(
            creator=Creator("unused"), max_output_tokens=8192)
        result = long_worker.run(long_huge, "prose", "long-top-level-integer")
        self.assertEqual(long_huge, result["target_text"])
        self.assertEqual(result["evidence"]["document"]["schema"],
                         RW.LONG_JSON_EVIDENCE_SCHEMA)
        self.assertFalse(long_creator.calls)

    def test_long_json_review_input_budget_blocks_before_creator(self):
        source = '{"padding":[' + ("0," * 150000) + '0],"copy":"Selkeä arvo."}'
        worker, creator = self.worker(creator=Creator("unused"), max_output_tokens=8192)
        with self.assertRaisesRegex(
                RW.NativeRewriteBlocked, "long_json_review_budget_exceeded"):
            worker.run(source, "prose", "json-review-budget")
        self.assertFalse(creator.calls)

    def test_multibyte_json_cannot_bypass_long_document_capacity(self):
        source = json.dumps("😀" * 7000, ensure_ascii=False)
        worker, creator = self.worker(creator=Creator("😀" * 4000),
                                      max_output_tokens=8192)
        self.assertTrue(worker.is_long_document(source))
        with self.assertRaises(RW.NativeRewriteBlocked):
            worker.run(source, "prose", "multibyte-capacity")
        self.assertFalse(creator.calls)

    def test_long_json_rejects_partial_reordered_and_extra_value_responses(self):
        class MutatingJsonCreator(Creator):
            def __init__(self, mutation):
                super().__init__("unchanged")
                self.mutation = mutation

            def invoke(self, request):
                response = super().invoke(request)
                if response.get("schema") == RW.LONG_JSON_SCHEMA:
                    self.mutation(response["values"])
                return response

        source = json.dumps({
            "first": "Ensimmäinen selkeä arvo. " * 20,
            "second": "Toinen selkeä arvo. " * 20,
            "padding": [0] * 1200,
        }, ensure_ascii=False)
        mutations = (
            lambda values: values.pop(),
            lambda values: values.reverse(),
            lambda values: values.append(dict(values[-1])),
        )
        for index, mutation in enumerate(mutations):
            worker, creator = self.worker(creator=MutatingJsonCreator(mutation))
            with self.subTest(index=index), self.assertRaises(RW.NativeRewriteBlocked):
                worker.run(source, "prose", "json-response-" + str(index))
            self.assertEqual(len(creator.calls), 1)

    def test_long_json_evidence_tampering_and_container_changes_fail(self):
        source = json.dumps({"copy": "Pitkä selkeä arvo 42. " * 180,
                             "number": 17, "enabled": True}, ensure_ascii=False,
                            indent=2)
        worker, _creator = self.worker(creator=Creator("unchanged"))
        result = worker.run(source, "prose", "json-evidence")
        document = result["evidence"]["document"]
        mutations = (
            lambda value: value["manifest"].__setitem__("skeleton_sha256", "0" * 64),
            lambda value: value["groups"][0].__setitem__(
                "creation_response_sha256", "0" * 64),
            lambda value: value["groups"][0]["values"][0].__setitem__(
                "target_chars", value["groups"][0]["values"][0]["target_chars"] + 1),
        )
        for mutation in mutations:
            changed = json.loads(json.dumps(document))
            mutation(changed)
            self.assertFalse(worker.validate_document_evidence(
                source, result["target_text"], changed, content_type="prose",
                request_id="json-evidence", correction_history=[]))
        changed_target = result["target_text"].replace('"number": 17', '"number": 18')
        self.assertFalse(worker.validate_document_evidence(
            source, changed_target, document, content_type="prose",
            request_id="json-evidence", correction_history=[]))

    def test_long_json_synthetic_before_after_changes_only_value_tokens(self):
        opening = "On tärkeää huomata, että teksti on selkeä. "
        source = ("{\n  \"copy\": "
                  + json.dumps(opening + ("Lisätieto säilyy 42. " * 180),
                               ensure_ascii=False)
                  + ",\n  \"count\": 42,\n  \"enabled\": true\n}\n")

        def revise(request):
            return [item["text"].replace(opening, "Teksti on selkeä. ", 1)
                    for item in request.input["owned_values"]]

        worker, _creator = self.worker(creator=Creator(revise))
        result = worker.run(source, "prose", "json-before-after")
        self.assertNotEqual(result["target_text"], source)
        self.assertIn('"copy": "Teksti on selkeä.', result["target_text"])
        self.assertIn('"count": 42', result["target_text"])
        self.assertIn('"enabled": true', result["target_text"])
        self.assertEqual(RW.integrity_errors(source, result["target_text"]), [])

    def test_long_json_restart_reuses_completed_batches(self):
        class SimulatedCrash(BaseException):
            pass

        class CrashAfterFirstBatch(RW.NativeRewriteWorker):
            def _create_long_segment(self, *args, **kwargs):
                result = super()._create_long_segment(*args, **kwargs)
                if not getattr(self, "_crashed", False):
                    self._crashed = True
                    raise SimulatedCrash()
                return result

        source = json.dumps({"copy": "Pitkä arvo säilyy 42. " * 500},
                            ensure_ascii=False)
        first_creator = Creator("unchanged")
        first = CrashAfterFirstBatch(
            first_creator, Host(), ledger_path=self.path,
            creator_id="writer", creator_session_id="writer-session",
            model_id="fixture-model", model_version="fixture-model-1",
            host_policy_version="fixture-host-v1", profile=profile())
        with self.assertRaises(SimulatedCrash):
            first.run(source, "prose", "json-resume")
        self.assertEqual(len(first_creator.calls), 1)

        resumed, second_creator = self.worker(creator=Creator("unchanged"))
        result = resumed.run(source, "prose", "json-resume")
        groups = len(result["evidence"]["document"]["groups"])
        self.assertGreater(groups, 1)
        self.assertEqual(len(second_creator.calls), groups - 1)
        self.assertEqual(result["target_text"], source)

    def test_json_precedes_markdown_intent_characters(self):
        source = json.dumps({
            "copy_value": "Use `fixed_code()` and keep \\* literal. " * 300,
            "count": 42,
        }, ensure_ascii=False)
        worker, creator = self.worker(
            creator=Creator("fixture-keeps-json-values"),
            max_output_tokens=8192)
        result = worker.run(source, "documentation", "json-markdown-markers")
        self.assertEqual(result["target_text"], source)
        self.assertTrue(creator.calls)
        self.assertTrue(all(call.input["container_format"] == "json"
                            for call in creator.calls))

    def test_established_structured_guards_precede_markdown_detection(self):
        cases = (
            ('msgid "Use `code`."\nmsgstr "Use `code`."\n',
             'msgid "Changed `code`."\nmsgstr "Use `code`."\n'),
            ('"welcome_key" = "Use `code`.";\n',
             '"changed_key" = "Use `code`.";\n'),
            ("00:00:01,000 --> 00:00:03,000\nUse `code`.\n",
             "00:00:01,000 --> 00:00:04,000\nUse `code`.\n"),
        )
        for source, candidate in cases:
            with self.subTest(source=source):
                self.assertTrue(RW.integrity_errors(source, candidate))

    def test_long_yaml_preserves_container_and_reviews_only_values(self):
        source = (
            '# SECRET comment stays host-owned\r\n'
            'hero:\r\n'
            '  title: "On tärkeää huomata, että otsikko on selkeä."\r\n'
            '  body: "' + ("Pitkä luonteva teksti säilyttää luvun 42 ja termin Tuote. " * 180)
            + '" # https://fixed.test\r\n'
            "cta: 'Aloita nyt {name}.'\r\n")

        def revise(request):
            return [item["text"].replace(
                "On tärkeää huomata, että otsikko on selkeä.",
                "Otsikko on selkeä.") for item in request.input["owned_values"]]

        host = Host()
        worker, creator = self.worker(
            creator=Creator(revise), host=host, max_output_tokens=8192)
        result = worker.run(source, "marketing", "long-yaml-lossless")
        target = result["target_text"]
        self.assertIn('title: "Otsikko on selkeä."', target)
        self.assertIn("# SECRET comment stays host-owned", target)
        self.assertIn("# https://fixed.test", target)
        self.assertIn("cta: 'Aloita nyt {name}.'", target)
        self.assertEqual(result["evidence"]["document"]["schema"],
                         RW.LONG_YAML_EVIDENCE_SCHEMA)
        self.assertTrue(all(call.input["container_format"] == "yaml"
                            for call in creator.calls))
        owned = json.dumps([call.input["owned_values"] for call in creator.calls],
                           ensure_ascii=False)
        for hidden in ("SECRET", "hero", "title", "body", "fixed.test", "cta"):
            self.assertNotIn(hidden, owned)
        native, fidelity = (task for task, _control in host.calls)
        self.assertEqual(native["input"]["candidate"],
                         RW.YAMLRW.native_review_text(target))
        for hidden in ("SECRET", "hero", "title", "fixed.test", "cta"):
            self.assertNotIn(hidden, json.dumps(native, ensure_ascii=False))
        self.assertEqual(fidelity["input"]["source"]["text"], source)
        self.assertEqual(fidelity["input"]["candidate"], target)
        self.assertTrue(worker.validate_document_evidence(
            source, target, result["evidence"]["document"],
            content_type="marketing", request_id="long-yaml-lossless",
            correction_history=[]))

    def test_short_yaml_native_review_is_metadata_blind(self):
        source = ('# SECRET\ninternal.key: "Luonteva teksti 42."\n'
                  "cta: 'Aloita nyt {name}.' # fixed.test\n")
        host = Host()
        worker, _creator = self.worker(creator=Creator(source), host=host)
        result = worker.run(source, "ui", "short-yaml-source-blind")
        native, fidelity = (task for task, _control in host.calls)
        self.assertEqual(native["input"]["candidate"],
                         "Luonteva teksti 42.\n\nAloita nyt {name}.")
        for hidden in ("SECRET", "internal.key", "cta", "fixed.test"):
            self.assertNotIn(hidden, json.dumps(native, ensure_ascii=False))
        self.assertEqual(fidelity["input"]["source"]["text"], source)
        self.assertEqual(result["evidence"]["reviews"][0]["review_input_kind"],
                         RW.YAMLRW.NATIVE_REVIEW_PROJECTION)

    def test_yaml_unsupported_features_block_before_creator(self):
        for index, source in enumerate((
                "base: &base text\ncopy: *base\n",
                "items:\n  - one\nother: text\n",
                "body: |\n  multiline\ntitle: Text\n")):
            worker, creator = self.worker()
            with self.subTest(index=index), self.assertRaisesRegex(
                    RW.NativeRewriteBlocked, "long_yaml_"):
                worker.run(source, "documentation", "yaml-block-" + str(index))
            self.assertFalse(creator.calls)

    def test_long_po_preserves_host_owned_container_and_reviews_whole_catalog(self):
        source = (
            '# Translator comment: SECRET stays host-owned\r\n'
            'msgid ""\r\n'
            'msgstr ""\r\n'
            '"Project-Id-Version: fixture\\n"\r\n'
            '"Language: fi\\n"\r\n\r\n'
            '#, python-format\r\n'
            'msgctxt "button"\r\n'
            'msgid "Open %s"\r\n'
            'msgstr "Avaa %s"\r\n\r\n'
            'msgid "Long copy"\r\n'
            'msgstr ""\r\n'
            '"' + ("Selkeä teksti säilyttää numeron 42. " * 170) + '"\r\n'
        )
        host = Host()
        worker, creator = self.worker(
            creator=Creator("fixture-keeps-po-values"), host=host,
            max_output_tokens=4096)
        result = worker.run(source, "documentation", "long-po-lossless")
        self.assertEqual(result["target_text"], source)
        document = result["evidence"]["document"]
        self.assertEqual(document["schema"], RW.LONG_PO_EVIDENCE_SCHEMA)
        self.assertEqual(document["manifest"]["selector_profile"],
                         RW.PORW.SELECTOR_PROFILE)
        self.assertTrue(creator.calls)
        self.assertTrue(all(call.input["container_format"] == "po"
                            for call in creator.calls))
        owned = json.dumps(
            [call.input["owned_values"] for call in creator.calls],
            ensure_ascii=False)
        self.assertNotIn("SECRET", owned)
        self.assertNotIn("Project-Id-Version", owned)
        self.assertNotIn("Open %s", owned)
        native, fidelity = (task for task, _control in host.calls)
        self.assertNotIn("source", native["input"])
        self.assertNotIn("manifest", json.dumps(native))
        self.assertEqual(native["input"]["candidate"],
                         RW.PORW.native_review_text(source))
        for forbidden in ("msgid", "msgstr", "SECRET", "Project-Id-Version",
                          "Open %s"):
            self.assertNotIn(forbidden, native["input"]["candidate"])
        self.assertEqual(fidelity["input"]["source"]["text"], source)
        self.assertEqual(fidelity["input"]["candidate"], source)
        native_evidence, fidelity_evidence = result["evidence"]["reviews"]
        self.assertEqual(native_evidence["scope"], "target_projection")
        self.assertEqual(native_evidence["review_input_kind"],
                         RW.PORW.NATIVE_REVIEW_PROJECTION)
        self.assertEqual(native_evidence["review_input_sha256"],
                         RW._text_hash(RW.PORW.native_review_text(source)))
        self.assertEqual(native_evidence["reviewed_target_sha256"],
                         RW._text_hash(source))
        self.assertEqual(fidelity_evidence["scope"], "assembled_document")
        self.assertEqual(fidelity_evidence["review_input_kind"],
                         RW.ASSEMBLED_REVIEW_INPUT)
        self.assertTrue(worker.validate_document_evidence(
            source, result["target_text"], document,
            content_type="documentation", request_id="long-po-lossless",
            correction_history=[]))

    def test_short_po_native_review_is_also_source_blind(self):
        source = ('# SECRET source comment\n'
                  'msgid "SOURCE_SENTINEL must never reach native review"\n'
                  'msgstr "Luonteva kohdeteksti säilyttää numeron 42."\n')
        host = Host()
        worker, _creator = self.worker(creator=Creator(source), host=host)
        result = worker.run(source, "ui", "short-po-source-blind")
        native, fidelity = (task for task, _control in host.calls)
        self.assertEqual(native["input"]["candidate"],
                         "Luonteva kohdeteksti säilyttää numeron 42.")
        self.assertNotIn("SOURCE_SENTINEL", json.dumps(native, ensure_ascii=False))
        self.assertNotIn("SECRET", json.dumps(native, ensure_ascii=False))
        self.assertEqual(fidelity["input"]["source"]["text"], source)
        self.assertEqual(fidelity["input"]["candidate"], source)
        self.assertNotIn("scope", result["evidence"]["reviews"][0])
        self.assertEqual(result["evidence"]["reviews"][0]["review_input_kind"],
                         RW.PORW.NATIVE_REVIEW_PROJECTION)

    def test_adapter_rejects_caller_selected_po_identity_projection_before_model(self):
        source = ('msgid "SOURCE_SENTINEL"\n'
                  'msgstr "Luonteva kohdeteksti."\n')
        host, creator = Host(), Creator(source)
        worker, _ = self.worker(creator=creator, host=host)
        provider = worker._adapter(creator)
        job = {
            "job_id": "native-rewrite-projection-attack",
            "provider": {"id": provider.provider_id,
                         "model_id": worker._options["model_id"],
                         "model_version": worker._options["model_version"]},
        }
        data = {
            **worker._request_base("ui", job["job_id"]),
            "source": {"text": source, "locale": worker.locale,
                       "sha256": RW._text_hash(source)},
            "glossary": [], **worker._options["native_brief"],
            "native_review_projection": RW.IDENTITY_REVIEW_PROJECTION,
            "budgets": {"timeout_seconds": worker._options["timeout_seconds"],
                        "max_output_tokens": worker._options["max_output_tokens"]},
            "response_schema": {"schema": RW.WORKER.CANDIDATE_SCHEMA,
                                "phase": "transcreation", "locale": worker.locale,
                                "candidate": "complete revised original"},
        }
        request = RW.WORKER._request(
            job, "transcreation", RW.CREATION, data)
        with self.assertRaisesRegex(
                RW.SUBAGENTS.SubagentReviewBlocked, "invalid_projection"):
            provider.invoke(request)
        self.assertFalse(creator.calls)
        self.assertFalse(host.calls)

    def test_long_po_before_after_preserves_comments_msgids_plural_and_placeholders(self):
        opening = "On tärkeää huomata, että teksti on selkeä. "
        source = (
            '# fixed comment\n'
            'msgid "One file {name}"\n'
            'msgid_plural "Many files {name}"\n'
            'msgstr[0] "' + opening + ("Yksi tiedosto {name}. " * 90) + '"\n'
            'msgstr[1] "' + opening + ("Useita tiedostoja {name}. " * 90) + '"\n'
        )

        def revise(request):
            return [item["text"].replace(opening, "Teksti on selkeä. ", 1)
                    for item in request.input["owned_values"]]

        worker, _creator = self.worker(creator=Creator(revise))
        result = worker.run(source, "ui", "long-po-before-after")
        target = result["target_text"]
        self.assertNotEqual(target, source)
        self.assertTrue(target.startswith(
            '# fixed comment\nmsgid "One file {name}"\n'
            'msgid_plural "Many files {name}"\n'))
        self.assertEqual(target.count("Teksti on selkeä."), 2)
        self.assertEqual(target.count("{name}"), source.count("{name}"))
        self.assertEqual(RW.integrity_errors(source, target), [])

    def test_long_po_unsafe_or_non_rewritable_input_blocks_before_creator(self):
        cases = (
            ('msgid "Copy"\nmsgstr "bad\\x20escape"\n' + '# pad\n' * 800,
             "long_po_unsupported_escape"),
            ('msgid "Copy"\nmsgstr ""\n' + '# pad\n' * 800,
             "long_po_no_rewritable_values"),
            ('msgid "Copy"\nmsgstr "Valid"\nunknown "value"\n' + '# pad\n' * 800,
             "long_po_unsupported_syntax"),
            ('msgid "Copy"\nmsgstr[01] "Valid"\n' + '# pad\n' * 800,
             "long_po_unsupported_syntax"),
        )
        for index, (source, code) in enumerate(cases):
            worker, creator = self.worker(creator=Creator("unused"))
            with self.subTest(index=index), self.assertRaisesRegex(
                    RW.NativeRewriteBlocked, code):
                worker.run(source, "prose", "invalid-po-" + str(index))
            self.assertFalse(creator.calls)

    def test_long_po_response_evidence_and_container_tampering_block(self):
        class ReorderingPoCreator(Creator):
            def invoke(self, request):
                response = super().invoke(request)
                if response.get("schema") == RW.LONG_PO_SCHEMA:
                    response["values"].reverse()
                return response

        source = "\n\n".join(
            'msgid "Key {0}"\nmsgstr "Arvo {0} säilyy 42. {1}"'.format(
                index, "Lisätieto jatkuu. " * 12)
            for index in range(30)) + "\n"
        worker, creator = self.worker(creator=ReorderingPoCreator("unchanged"))
        with self.assertRaises(RW.NativeRewriteBlocked):
            worker.run(source, "ui", "po-response-reordered")
        self.assertEqual(len(creator.calls), 1)

        worker, _creator = self.worker(creator=Creator("unchanged"))
        result = worker.run(source, "ui", "po-evidence")
        document = json.loads(json.dumps(result["evidence"]["document"]))
        document["groups"][0]["creation_response_sha256"] = "0" * 64
        self.assertFalse(worker.validate_document_evidence(
            source, result["target_text"], document, content_type="ui",
            request_id="po-evidence", correction_history=[]))
        changed = result["target_text"].replace('msgid "Key 0"', 'msgid "Changed"', 1)
        self.assertFalse(worker.validate_document_evidence(
            source, changed, result["evidence"]["document"], content_type="ui",
            request_id="po-evidence", correction_history=[]))

    def test_long_po_cannot_drop_continuation_placeholders_hidden_by_msgid(self):
        source = (
            'msgid "Hello %s {name}"\nmsgstr ""\n'
            '"Pitkä arvo säilyttää %s ja {name}. "\n'
            '"' + ("Lisätieto jatkuu numerolla 42. " * 140) + '"\n'
        )

        def remove_tokens(request):
            return [item["text"].replace("%s", "arvon").replace("{name}", "nimen")
                    for item in request.input["owned_values"]]

        worker, creator = self.worker(creator=Creator(remove_tokens))
        with self.assertRaisesRegex(
                RW.NativeRewriteBlocked, "long_po_protected_syntax_changed"):
            worker.run(source, "ui", "po-protected-value")
        self.assertTrue(creator.calls)

    def test_long_apple_strings_preserves_container_and_reviews_whole_catalog(self):
        source = ('\ufeff/* Translator note: SECRET stays host-owned */\r\n'
                  '"welcome.key"\t=\t"'
                  + ("Selkeä teksti säilyttää luvun 42 ja nimen {name}. " * 150)
                  + '";\r\n// fixed URL https://example.test\r\n'
                  '"empty.key" = "";\r\n')
        host = Host()
        worker, creator = self.worker(
            creator=Creator("fixture-keeps-apple-strings-values"), host=host,
            max_output_tokens=4096)
        result = worker.run(source, "ui", "long-apple-strings-lossless")
        self.assertEqual(result["target_text"], source)
        document = result["evidence"]["document"]
        self.assertEqual(document["schema"], RW.LONG_APPLE_STRINGS_EVIDENCE_SCHEMA)
        self.assertEqual(document["manifest"]["selector_profile"],
                         RW.STRINGSRW.SELECTOR_PROFILE)
        self.assertTrue(creator.calls)
        self.assertTrue(all(call.input["container_format"] == "apple_strings"
                            for call in creator.calls))
        owned = json.dumps(
            [call.input["owned_values"] for call in creator.calls],
            ensure_ascii=False)
        for protected in ("SECRET", "welcome.key", "https://example.test", "empty.key"):
            self.assertNotIn(protected, owned)
        native, fidelity = (task for task, _control in host.calls)
        self.assertNotIn("source", native["input"])
        self.assertEqual(native["input"]["candidate"],
                         RW.STRINGSRW.native_review_text(source))
        for forbidden in ("SECRET", "welcome.key", "https://example.test",
                          "empty.key", "msgstr"):
            self.assertNotIn(forbidden, native["input"]["candidate"])
        self.assertEqual(fidelity["input"]["source"]["text"], source)
        self.assertEqual(fidelity["input"]["candidate"], source)
        native_evidence, fidelity_evidence = result["evidence"]["reviews"]
        self.assertEqual(native_evidence["scope"], "target_projection")
        self.assertEqual(native_evidence["review_input_kind"],
                         RW.STRINGSRW.NATIVE_REVIEW_PROJECTION)
        self.assertEqual(native_evidence["review_input_sha256"],
                         RW._text_hash(RW.STRINGSRW.native_review_text(source)))
        self.assertEqual(native_evidence["reviewed_target_sha256"],
                         RW._text_hash(source))
        self.assertEqual(fidelity_evidence["scope"], "assembled_document")
        self.assertEqual(fidelity_evidence["review_input_kind"],
                         RW.ASSEMBLED_REVIEW_INPUT)
        self.assertTrue(worker.validate_document_evidence(
            source, result["target_text"], document, content_type="ui",
            request_id="long-apple-strings-lossless", correction_history=[]))

    def test_short_apple_strings_native_review_is_metadata_blind(self):
        source = ('/* SECRET source comment */\n'
                  '"SOURCE_SENTINEL.key" = "Luonteva teksti säilyttää luvun 42.";\n')
        host = Host()
        worker, _creator = self.worker(creator=Creator(source), host=host)
        result = worker.run(source, "ui", "short-strings-source-blind")
        native, fidelity = (task for task, _control in host.calls)
        self.assertEqual(native["input"]["candidate"],
                         "Luonteva teksti säilyttää luvun 42.")
        self.assertNotIn("SOURCE_SENTINEL", json.dumps(native, ensure_ascii=False))
        self.assertNotIn("SECRET", json.dumps(native, ensure_ascii=False))
        self.assertEqual(fidelity["input"]["source"]["text"], source)
        self.assertEqual(fidelity["input"]["candidate"], source)
        self.assertNotIn("scope", result["evidence"]["reviews"][0])
        self.assertEqual(result["evidence"]["reviews"][0]["review_input_kind"],
                         RW.STRINGSRW.NATIVE_REVIEW_PROJECTION)

    def test_adapter_rejects_caller_selected_apple_strings_identity_projection(self):
        source = '"SOURCE_SENTINEL.key" = "Luonteva kohdeteksti.";\n'
        host, creator = Host(), Creator(source)
        worker, _ = self.worker(creator=creator, host=host)
        provider = worker._adapter(creator)
        job = {
            "job_id": "native-rewrite-strings-projection-attack",
            "provider": {"id": provider.provider_id,
                         "model_id": worker._options["model_id"],
                         "model_version": worker._options["model_version"]},
        }
        data = {
            **worker._request_base("ui", job["job_id"]),
            "source": {"text": source, "locale": worker.locale,
                       "sha256": RW._text_hash(source)},
            "glossary": [], **worker._options["native_brief"],
            "native_review_projection": RW.IDENTITY_REVIEW_PROJECTION,
            "budgets": {"timeout_seconds": worker._options["timeout_seconds"],
                        "max_output_tokens": worker._options["max_output_tokens"]},
            "response_schema": {"schema": RW.WORKER.CANDIDATE_SCHEMA,
                                "phase": "transcreation", "locale": worker.locale,
                                "candidate": "complete revised original"},
        }
        request = RW.WORKER._request(job, "transcreation", RW.CREATION, data)
        with self.assertRaisesRegex(
                RW.SUBAGENTS.SubagentReviewBlocked, "invalid_projection"):
            provider.invoke(request)
        self.assertFalse(creator.calls)
        self.assertFalse(host.calls)

    def test_long_apple_strings_before_after_and_protected_syntax(self):
        opening = "On tärkeää huomata, että teksti on selkeä. "
        source = ('/* fixed */\n"copy.key" = "' + opening
                  + ("Arvo {name} säilyy numerolla 42 ja muodolla %1$@. " * 120)
                  + '";\n')

        def revise(request):
            return [item["text"].replace(opening, "Teksti on selkeä. ", 1)
                    for item in request.input["owned_values"]]

        worker, _creator = self.worker(creator=Creator(revise))
        result = worker.run(source, "ui", "long-apple-strings-before-after")
        target = result["target_text"]
        self.assertNotEqual(target, source)
        self.assertTrue(target.startswith('/* fixed */\n"copy.key" = "'))
        self.assertEqual(target.count("Teksti on selkeä."), 1)
        self.assertEqual(target.count("{name}"), source.count("{name}"))
        self.assertEqual(target.count("%1$@"), source.count("%1$@"))
        self.assertEqual(RW.integrity_errors(source, target), [])

    def test_long_apple_strings_fail_closed_on_syntax_tokens_and_evidence(self):
        invalid_cases = (
            ('"a" = "bad\\q";\n' + "// pad\n" * 800,
             "long_apple_strings_unsupported_escape"),
            ('"a" = "";\n' + "// pad\n" * 800,
             "long_apple_strings_no_rewritable_values"),
            ('"a" /* hidden */ = "Value";\n' + "// pad\n" * 800,
             "long_apple_strings_equals_expected"),
        )
        for index, (source, code) in enumerate(invalid_cases):
            worker, creator = self.worker(creator=Creator("unused"))
            with self.subTest(index=index), self.assertRaisesRegex(
                    RW.NativeRewriteBlocked, code):
                worker.run(source, "ui", "invalid-strings-" + str(index))
            self.assertFalse(creator.calls)

        source = ('"copy.key" = "'
                  + ("Selkeä arvo {name} säilyy numerolla 42. " * 150) + '";\n')

        def remove_token(request):
            return [item["text"].replace("{name}", "nimen")
                    for item in request.input["owned_values"]]

        worker, creator = self.worker(creator=Creator(remove_token))
        with self.assertRaisesRegex(
                RW.NativeRewriteBlocked,
                "long_apple_strings_protected_syntax_changed"):
            worker.run(source, "ui", "strings-protected-token")
        self.assertTrue(creator.calls)

        worker, _creator = self.worker(creator=Creator("unchanged"))
        result = worker.run(source, "ui", "strings-evidence")
        document = json.loads(json.dumps(result["evidence"]["document"]))
        document["groups"][0]["creation_response_sha256"] = "0" * 64
        self.assertFalse(worker.validate_document_evidence(
            source, result["target_text"], document, content_type="ui",
            request_id="strings-evidence", correction_history=[]))
        changed = result["target_text"].replace('"copy.key"', '"changed.key"', 1)
        self.assertFalse(worker.validate_document_evidence(
            source, changed, result["evidence"]["document"], content_type="ui",
            request_id="strings-evidence", correction_history=[]))

    def test_long_subtitle_preserves_container_and_reviews_complete_file(self):
        cues = []
        for index in range(1, 90):
            cues.append(
                f"{index}\r\n00:00:{index % 60:02d},000 --> "
                f"00:00:{(index + 2) % 60:02d},000\r\n"
                f"Selkeä tekstitys säilyttää luvun 42 cue {index}.\r\n")
        source = "\r\n".join(cues)
        host = Host()
        worker, creator = self.worker(
            creator=Creator("fixture-keeps-subtitle-cues"), host=host,
            max_output_tokens=8192)
        result = worker.run(source, "prose", "long-subtitle-lossless")
        self.assertEqual(result["target_text"], source)
        document = result["evidence"]["document"]
        self.assertEqual(document["schema"], RW.LONG_SUBTITLE_EVIDENCE_SCHEMA)
        self.assertEqual(document["manifest"]["selector_profile"],
                         RW.SUBRW.SELECTOR_PROFILE)
        self.assertTrue(creator.calls)
        self.assertTrue(all(call.input["container_format"] == "subtitle"
                            for call in creator.calls))
        native, fidelity = (task for task, _control in host.calls)
        self.assertNotIn("source", native["input"])
        self.assertEqual(native["input"]["candidate"],
                         RW.SUBRW.native_review_text(source))
        for forbidden in ("00:00:", "-->", "\r\n1\r\n"):
            self.assertNotIn(forbidden, native["input"]["candidate"])
        self.assertEqual(fidelity["input"]["source"]["text"], source)
        self.assertEqual(fidelity["input"]["candidate"], source)
        native_evidence, fidelity_evidence = result["evidence"]["reviews"]
        self.assertEqual(native_evidence["scope"], "target_projection")
        self.assertEqual(native_evidence["review_input_kind"],
                         RW.SUBRW.NATIVE_REVIEW_PROJECTION)
        self.assertEqual(native_evidence["review_input_sha256"],
                         RW._text_hash(RW.SUBRW.native_review_text(source)))
        self.assertEqual(native_evidence["reviewed_target_sha256"],
                         RW._text_hash(source))
        self.assertEqual(fidelity_evidence["scope"], "assembled_document")
        self.assertTrue(worker.validate_document_evidence(
            source, result["target_text"], document, content_type="prose",
            request_id="long-subtitle-lossless", correction_history=[]))

    def test_subtitle_native_review_projection_is_container_blind(self):
        source = (
            "WEBVTT SECRET_HEADER\n\n"
            "NOTE SECRET_NOTE\nsource-only note\n\n"
            "STYLE\n::cue { color: red; }\n\n"
            "SOURCE_SENTINEL\n00:00:01.000 --> 00:00:03.000 line:90%\n"
            "Selkeä tekstitys <i>{name}</i>.\n\n"
            "00:00:04.000 --> 00:00:06.000\n"
            "Avaa https://example.test/fixed\n")
        projection = RW.SUBRW.native_review_text(source)
        self.assertEqual(
            projection,
            "Selkeä tekstitys <i>{name}</i>.\n\n"
            "Avaa https://example.test/fixed")
        for forbidden in ("SECRET_HEADER", "SECRET_NOTE", "source-only",
                          "SOURCE_SENTINEL", "00:00:", "-->", "line:90%",
                          "::cue"):
            self.assertNotIn(forbidden, projection)

    def test_short_subtitle_native_review_is_container_blind(self):
        source = ("1\n00:00:01,000 --> 00:00:03,000 SECRET_SETTING\n"
                  "Luonteva tekstitys säilyttää luvun 42.\n")
        host = Host()
        worker, _creator = self.worker(creator=Creator(source), host=host)
        result = worker.run(source, "documentation", "short-subtitle-source-blind")
        native, fidelity = (task for task, _control in host.calls)
        self.assertEqual(native["input"]["candidate"],
                         "Luonteva tekstitys säilyttää luvun 42.")
        self.assertNotIn("SECRET_SETTING", json.dumps(native, ensure_ascii=False))
        self.assertNotIn("00:00:", json.dumps(native, ensure_ascii=False))
        self.assertEqual(fidelity["input"]["source"]["text"], source)
        self.assertEqual(fidelity["input"]["candidate"], source)
        self.assertNotIn("scope", result["evidence"]["reviews"][0])
        self.assertEqual(result["evidence"]["reviews"][0]["review_input_kind"],
                         RW.SUBRW.NATIVE_REVIEW_PROJECTION)

    def test_adapter_rejects_caller_selected_subtitle_identity_projection(self):
        source = ("1\n00:00:01,000 --> 00:00:03,000 SECRET_SETTING\n"
                  "Luonteva kohdeteksti.\n")
        host, creator = Host(), Creator(source)
        worker, _ = self.worker(creator=creator, host=host)
        provider = worker._adapter(creator)
        job = {
            "job_id": "native-rewrite-subtitle-projection-attack",
            "provider": {"id": provider.provider_id,
                         "model_id": worker._options["model_id"],
                         "model_version": worker._options["model_version"]},
        }
        data = {
            **worker._request_base("documentation", job["job_id"]),
            "source": {"text": source, "locale": worker.locale,
                       "sha256": RW._text_hash(source)},
            "glossary": [], **worker._options["native_brief"],
            "native_review_projection": RW.IDENTITY_REVIEW_PROJECTION,
            "budgets": {"timeout_seconds": worker._options["timeout_seconds"],
                        "max_output_tokens": worker._options["max_output_tokens"]},
            "response_schema": {"schema": RW.WORKER.CANDIDATE_SCHEMA,
                                "phase": "transcreation", "locale": worker.locale,
                                "candidate": "complete revised original"},
        }
        request = RW.WORKER._request(job, "transcreation", RW.CREATION, data)
        with self.assertRaisesRegex(
                RW.SUBAGENTS.SubagentReviewBlocked, "invalid_projection"):
            provider.invoke(request)
        self.assertFalse(creator.calls)
        self.assertFalse(host.calls)

    def test_long_subtitle_rewrites_all_scripts_and_restores_protected_tokens(self):
        cases = (
            ("fi-FI", "On tärkeää huomata, että teksti on selkeä.",
             "Teksti on selkeä."),
            ("mt-MT", "Huwa importanti li ngħidu li t-test huwa ċar.",
             "It-test huwa ċar."),
            ("ar", "من المهم أن نذكر أن النص واضح.", "النص واضح."),
        )
        for index, (locale, opening, revised) in enumerate(cases):
            cues = []
            for cue in range(1, 75):
                cues.append(
                    f"{cue}\n00:00:{cue % 60:02d},000 --> "
                    f"00:00:{(cue + 2) % 60:02d},000\n"
                    f"{opening} <i>{{name}}</i> 42.\n")
            source = "\n".join(cues)

            def revise(request, opening=opening, revised=revised):
                return [item["text"].replace(opening, revised)
                        for item in request.input["owned_values"]]

            worker, _creator = self.worker(
                creator=Creator(revise), locale=locale, max_output_tokens=8192)
            result = worker.run(source, "prose", "subtitle-locale-" + str(index))
            target = result["target_text"]
            self.assertIn(revised, target)
            self.assertNotIn(opening, target)
            self.assertEqual(target.count("<i>{name}</i>"), 74)
            self.assertEqual(RW.integrity_errors(source, target), [])

    def test_long_subtitle_fail_closed_on_unsafe_response_and_evidence(self):
        source = "\n".join(
            f"{cue}\n00:00:{cue % 60:02d},000 --> "
            f"00:00:{(cue + 2) % 60:02d},000\n"
            f"Cue {cue} keeps <i>{{name}}</i> and 42 while the complete "
            f"subtitle remains natural and coherent for every viewer.\n"
            for cue in range(1, 80))

        def drop_marker(request):
            values = [item["text"] for item in request.input["owned_values"]]
            values[0] = RW.SUBRW.MARKER_PATTERN.sub("", values[0], 1)
            return values

        worker, creator = self.worker(
            creator=Creator(drop_marker), max_output_tokens=8192)
        with self.assertRaisesRegex(
                RW.NativeRewriteBlocked, "long_subtitle_protected_syntax_changed"):
            worker.run(source, "prose", "subtitle-marker-drop")
        self.assertTrue(creator.calls)

        worker, _creator = self.worker(
            creator=Creator("fixture-keeps-subtitle-cues"), max_output_tokens=8192)
        result = worker.run(source, "prose", "subtitle-evidence")
        document = json.loads(json.dumps(result["evidence"]["document"]))
        document["groups"][0]["creation_response_sha256"] = "0" * 64
        self.assertFalse(worker.validate_document_evidence(
            source, result["target_text"], document, content_type="prose",
            request_id="subtitle-evidence", correction_history=[]))
        changed = result["target_text"].replace(
            "00:00:01,000 --> 00:00:03,000",
            "00:00:01,000 --> 00:00:04,000", 1)
        self.assertFalse(worker.validate_document_evidence(
            source, changed, result["evidence"]["document"], content_type="prose",
            request_id="subtitle-evidence", correction_history=[]))

    def test_subtitle_ambiguous_formats_block_before_creator(self):
        source = ("Dialogue: 0,0:00:01.00,0:00:03.00,Default,,0,0,0,,Text\n"
                  * 200)
        worker, creator = self.worker(creator=Creator("unused"))
        with self.assertRaisesRegex(
                RW.NativeRewriteBlocked, "long_subtitle_ass_unsupported"):
            worker.run(source, "prose", "subtitle-ass-blocked")
        self.assertFalse(creator.calls)

    def test_long_html_preserves_container_and_uses_whole_document_reviews(self):
        source = ('<!doctype html><html><head><meta name="description" '
                  'content="Selkeä kuvaus 42."><script>const fixed = 42;</script>'
                  '</head><body><main><p>' + ("Selkeä teksti {{name}} 42. " * 280) +
                  '</p><a href="https://example.test/x">Avaa</a>'
                  '<code><span title="fixed">rm -rf /</span></code>'
                  '</main></body></html>')
        host = Host()
        worker, creator = self.worker(
            creator=Creator("fixture-keeps-html-spans"), host=host,
            max_output_tokens=8192)
        result = worker.run(source, "documentation", "long-html-lossless")
        self.assertEqual(result["target_text"], source)
        self.assertEqual(result["evidence"]["document"]["schema"],
                         RW.LONG_HTML_EVIDENCE_SCHEMA)
        self.assertTrue(creator.calls)
        self.assertTrue(all(call.input["container_format"] == "html"
                            for call in creator.calls))
        self.assertTrue(all("<" not in json.dumps(call.input["owned_values"])
                            and "https://" not in json.dumps(call.input["owned_values"])
                            and "rm -rf" not in json.dumps(call.input["owned_values"])
                            for call in creator.calls))
        native, fidelity = (task for task, _control in host.calls)
        self.assertNotIn("source", native["input"])
        self.assertNotIn("manifest", json.dumps(native))
        self.assertEqual(native["input"]["candidate"],
                         RW.HTMLRW.native_review_text(source))
        for forbidden in ("<script>", "https://example.test/x", "rm -rf",
                          "href=", "<main>"):
            self.assertNotIn(forbidden, native["input"]["candidate"])
        self.assertEqual(fidelity["input"]["source"]["text"], source)
        self.assertEqual(fidelity["input"]["candidate"], source)
        native_evidence, fidelity_evidence = result["evidence"]["reviews"]
        self.assertEqual(native_evidence["scope"], "target_projection")
        self.assertEqual(native_evidence["review_input_kind"],
                         RW.HTMLRW.NATIVE_REVIEW_PROJECTION)
        self.assertEqual(native_evidence["review_input_sha256"],
                         RW._text_hash(RW.HTMLRW.native_review_text(source)))
        self.assertEqual(native_evidence["reviewed_target_sha256"],
                         RW._text_hash(source))
        self.assertEqual(fidelity_evidence["scope"], "assembled_document")
        self.assertTrue(worker.validate_document_evidence(
            source, result["target_text"], result["evidence"]["document"],
            content_type="documentation", request_id="long-html-lossless",
            correction_history=[]))

    def test_html_native_review_projection_is_markup_and_metadata_blind(self):
        source = ('<!doctype html><!-- SECRET_COMMENT --><html data-id="SECRET_ID">'
                  '<head><meta name="description" '
                  'content="Selkeä &amp; luonteva kuvaus 42.">'
                  '<script>SECRET_SCRIPT</script></head><body><main>'
                  '<p title="Hyödyllinen vihje">Näkyvä teksti säilyy.</p>'
                  '<a href="https://example.test/SECRET_LINK">Avaa palvelu</a>'
                  '<pre>SECRET_CODE</pre></main></body></html>')
        projection = RW.HTMLRW.native_review_text(source)
        self.assertEqual(
            projection,
            "Selkeä & luonteva kuvaus 42.\n\nHyödyllinen vihje\n\n"
            "Näkyvä teksti säilyy.\n\nAvaa palvelu")
        for forbidden in ("SECRET_COMMENT", "SECRET_ID", "SECRET_SCRIPT",
                          "SECRET_LINK", "SECRET_CODE", "<html", "href="):
            self.assertNotIn(forbidden, projection)
        self.assertEqual(RW.HTMLRW.language_validation_text(source), projection)

    def test_short_html_native_review_is_metadata_blind(self):
        source = ('<main id="SOURCE_SENTINEL"><!-- SECRET comment -->'
                  '<p>Luonteva teksti säilyttää luvun 42.</p>'
                  '<a href="https://example.test/SECRET">Avaa</a></main>')
        host = Host()
        worker, _creator = self.worker(creator=Creator(source), host=host)
        result = worker.run(source, "ui", "short-html-source-blind")
        native, fidelity = (task for task, _control in host.calls)
        self.assertEqual(native["input"]["candidate"],
                         "Luonteva teksti säilyttää luvun 42.\n\nAvaa")
        self.assertNotIn("SOURCE_SENTINEL", json.dumps(native, ensure_ascii=False))
        self.assertNotIn("SECRET", json.dumps(native, ensure_ascii=False))
        self.assertEqual(fidelity["input"]["source"]["text"], source)
        self.assertEqual(fidelity["input"]["candidate"], source)
        self.assertNotIn("scope", result["evidence"]["reviews"][0])
        self.assertEqual(result["evidence"]["reviews"][0]["review_input_kind"],
                         RW.HTMLRW.NATIVE_REVIEW_PROJECTION)

    def test_adapter_rejects_caller_selected_html_identity_projection(self):
        source = ('<main id="SOURCE_SENTINEL"><p>Luonteva kohdeteksti.'
                  '</p></main>')
        host, creator = Host(), Creator(source)
        worker, _ = self.worker(creator=creator, host=host)
        provider = worker._adapter(creator)
        job = {
            "job_id": "native-rewrite-html-projection-attack",
            "provider": {"id": provider.provider_id,
                         "model_id": worker._options["model_id"],
                         "model_version": worker._options["model_version"]},
        }
        data = {
            **worker._request_base("ui", job["job_id"]),
            "source": {"text": source, "locale": worker.locale,
                       "sha256": RW._text_hash(source)},
            "glossary": [], **worker._options["native_brief"],
            "native_review_projection": RW.IDENTITY_REVIEW_PROJECTION,
            "budgets": {"timeout_seconds": worker._options["timeout_seconds"],
                        "max_output_tokens": worker._options["max_output_tokens"]},
            "response_schema": {"schema": RW.WORKER.CANDIDATE_SCHEMA,
                                "phase": "transcreation", "locale": worker.locale,
                                "candidate": "complete revised original"},
        }
        request = RW.WORKER._request(job, "transcreation", RW.CREATION, data)
        with self.assertRaisesRegex(
                RW.SUBAGENTS.SubagentReviewBlocked, "invalid_projection"):
            provider.invoke(request)
        self.assertFalse(creator.calls)
        self.assertFalse(host.calls)

    def test_long_html_before_after_changes_only_owned_text(self):
        source = ('<main data-id="fixed"><p>On tärkeää huomata, että tämä on selkeä. '
                  + ("Lisätieto säilyy 42. " * 400) +
                  '</p><img alt="Vanha kuvaus" src="fixed.png"></main>')

        def revise(request):
            return [item["text"].replace(
                "On tärkeää huomata, että tämä on selkeä.", "Tämä on selkeä.")
                    .replace("Vanha kuvaus", "Selkeä kuvaus")
                    for item in request.input["owned_values"]]

        worker, _creator = self.worker(
            creator=Creator(revise), max_output_tokens=8192)
        result = worker.run(source, "marketing", "long-html-before-after")
        self.assertIn("<p>Tämä on selkeä. ", result["target_text"])
        self.assertIn('alt="Selkeä kuvaus" src="fixed.png"', result["target_text"])
        self.assertIn('data-id="fixed"', result["target_text"])
        self.assertEqual(RW.integrity_errors(source, result["target_text"]), [])

    def test_long_html_rejects_partial_reordered_and_extra_value_responses(self):
        class MutatingHtmlCreator(Creator):
            def __init__(self, mutation):
                super().__init__("unchanged")
                self.mutation = mutation

            def invoke(self, request):
                response = super().invoke(request)
                if response.get("schema") == RW.LONG_HTML_SCHEMA:
                    self.mutation(response["values"])
                return response

        source = "<main>" + "".join(
            f"<p>Selkeä kappale {index} säilyttää numeron 42. "
            + ("Lisätieto jatkuu. " * 5) + "</p>"
            for index in range(40)) + "</main>"
        mutations = (
            lambda values: values.pop(),
            lambda values: values.reverse(),
            lambda values: values.append(dict(values[-1])),
        )
        for index, mutation in enumerate(mutations):
            worker, creator = self.worker(creator=MutatingHtmlCreator(mutation))
            with self.subTest(index=index), self.assertRaises(RW.NativeRewriteBlocked):
                worker.run(source, "prose", "html-response-" + str(index))
            self.assertEqual(len(creator.calls), 1)

    def test_embedded_custom_html_never_exposes_markup_to_plain_creator(self):
        source = ("Introductory copy 42. " * 180
                  + "<product-card><p>First product value 84. "
                  + ("Additional detail. " * 180)
                  + "</p></product-card><product-card><p>Second product value 126. "
                  + ("More detail. " * 180) + "</p></product-card>")
        worker, creator = self.worker(
            creator=Creator("fixture-keeps-html-spans"), max_output_tokens=8192)
        result = worker.run(source, "marketing", "embedded-custom-html")
        self.assertEqual(result["target_text"], source)
        self.assertTrue(creator.calls)
        self.assertTrue(all(call.input["container_format"] == "html"
                            for call in creator.calls))
        self.assertTrue(all("<" not in json.dumps(call.input["owned_values"])
                            for call in creator.calls))

    def test_embedded_html_comment_remains_host_owned(self):
        source = (("Visible introductory copy 42. " * 300)
                  + "<!-- fixed host comment SECRET -->")
        worker, creator = self.worker(
            creator=Creator("fixture-keeps-html-spans"), max_output_tokens=8192)
        result = worker.run(source, "marketing", "embedded-html-comment")
        self.assertEqual(result["target_text"], source)
        self.assertTrue(creator.calls)
        self.assertTrue(all(call.input["container_format"] == "html"
                            for call in creator.calls))
        self.assertTrue(all("fixed host comment" not in json.dumps(
            call.input["owned_values"]) for call in creator.calls))

    def test_html_protected_markdown_is_opaque_but_owned_markdown_blocks(self):
        source = ("<main><script>import Widget from './Widget';\n# fixed</script>"
                  "<style>* { color: red; }</style>"
                  "<pre><code># SECRET\n- fixed_item</code></pre>"
                  "<p>Configuration key foo_bar remains unchanged. "
                  "All plans include support.* Terms apply. "
                  "Install from C:\\Program Files\\Tool. "
                  "Use `code` in this HTML documentation.</p><p>"
                  + ("Visible text remains clear. " * 400) + "</p></main>")
        worker, creator = self.worker(
            creator=Creator("fixture-keeps-html-spans"), max_output_tokens=8192)
        result = worker.run(source, "documentation", "html-protected-markdown")
        self.assertEqual(result["target_text"], source)
        self.assertTrue(all(call.input["container_format"] == "html"
                            for call in creator.calls))

        for index, clear_html in enumerate((
            "<main>\n\n<p>Configuration key foo_bar remains literal HTML.</p>"
            "\n\n<p>" + ("Long visible prose. " * 150) + "</p>\n</main>",
            "<div><div>Configuration key foo_bar remains literal HTML.</div>"
            "<p>" + ("Long visible prose. " * 150) + "</p></div>",
        )):
            with self.subTest(clear_html=index):
                self.assertFalse(RW._html_model_owned_markdown_intent(clear_html))
                self.assertEqual(RW._long_container_kind(clear_html), "html")
                self.assertEqual(RW.integrity_errors(clear_html, clear_html), [])

        for index, expression in enumerate((
            "{42}", '{"hello"}', "{\n  user.name()\n}",
            "{{foo:{bar:42}}}",
        )):
            mdx_html = ("<main><p>Hello " + expression + ".</p><p>"
                        + ("Long visible prose. " * 500) + "</p></main>")
            blocked, unused = self.worker(
                creator=Creator("unused"), max_output_tokens=8192)
            with self.subTest(mdx=index), self.assertRaisesRegex(
                    RW.NativeRewriteBlocked, "long_html_markdown_ambiguous"):
                blocked.run(mdx_html, "documentation",
                            "html-mdx-expression-" + str(index))
            self.assertFalse(unused.calls)

        for index, (attribute, expression) in enumerate((
            ("title", "Hello {{foo:{bar:42}}}"),
            ("aria-label", "Hello {\n foo()\n}"),
        )):
            mdx_attribute = (
                '<div ' + attribute + '="' + expression + '"><p>'
                + ("Long visible prose. " * 3000) + "</p></div>")
            blocked, unused = self.worker(
                creator=Creator("unused"), max_output_tokens=8192)
            with self.subTest(mdx_attribute=index), self.assertRaisesRegex(
                    RW.NativeRewriteBlocked, "long_html_markdown_ambiguous"):
                blocked.run(mdx_attribute, "documentation",
                            "html-mdx-attribute-" + str(index))
            self.assertFalse(unused.calls)

        block_html = (
            "<main><p>Use *emphasis* and [label](https://example.test).</p><p>"
            + ("Long visible prose. " * 500) + "</p></main>")
        html_worker, html_creator = self.worker(
            creator=Creator("fixture-keeps-html-spans"), max_output_tokens=8192)
        html_result = html_worker.run(
            block_html, "documentation", "html-block-inline-punctuation")
        self.assertEqual(html_result["target_text"], block_html)
        self.assertTrue(html_creator.calls)
        self.assertEqual(RW.integrity_errors(block_html, block_html), [])

        top_level = (
            "<span>Intro text is sufficiently long for rewriting safely.</span> "
            "Use *emphasis* and [label](https://example.test). "
            + ("More natural prose. " * 500))
        blocked, unused = self.worker(
            creator=Creator("unused"), max_output_tokens=8192)
        with self.assertRaisesRegex(RW.NativeRewriteBlocked,
                                    "long_html_markdown_ambiguous"):
            blocked.run(top_level, "documentation", "html-markdown-top-level")
        self.assertFalse(unused.calls)

        for index, split_link in enumerate((
            "[hello <span>world long enough text here</span> label]"
            "(https://example.test). ",
            "![alt <em>world long enough text here</em> label]"
            "(https://example.test/image.png). ",
            "Hello {items.map(item => <span>{item}</span>)}. ",
        )):
            source = split_link + ("Long prose remains visible. " * 500)
            blocked, unused = self.worker(
                creator=Creator("unused"), max_output_tokens=8192)
            with self.subTest(index=index), self.assertRaisesRegex(
                    RW.NativeRewriteBlocked, "long_html_markdown_ambiguous"):
                blocked.run(source, "documentation",
                            "html-markdown-split-link-" + str(index))
            self.assertFalse(unused.calls)

        blank_ended_raw_block = (
            "<div>\n\n[hello](https://example.test)\n\n"
            + ("Long prose remains here. " * 500) + "\n</div>")
        blocked, unused = self.worker(
            creator=Creator("unused"), max_output_tokens=8192)
        with self.assertRaisesRegex(RW.NativeRewriteBlocked,
                                    "long_html_markdown_ambiguous"):
            blocked.run(blank_ended_raw_block, "documentation",
                        "html-commonmark-blank-line")
        self.assertFalse(unused.calls)

        for index, eol in enumerate(("\n", "\r\n", "\r")):
            inline_block = (
                "Prefix <div>[hello](https://example.test)</div> suffix. "
                + ("Long prose. " * 3000) + eol)
            blocked, unused = self.worker(
                creator=Creator("unused"), max_output_tokens=8192)
            with self.subTest(inline_block=index), self.assertRaisesRegex(
                    RW.NativeRewriteBlocked, "long_html_markdown_ambiguous"):
                blocked.run(inline_block, "documentation",
                            "html-inline-block-" + str(index))
            self.assertFalse(unused.calls)

    def test_long_html_restart_reuses_completed_batches(self):
        class SimulatedCrash(BaseException):
            pass

        class CrashAfterFirstBatch(RW.NativeRewriteWorker):
            def _create_long_segment(self, *args, **kwargs):
                result = super()._create_long_segment(*args, **kwargs)
                if not getattr(self, "_crashed", False):
                    self._crashed = True
                    raise SimulatedCrash()
                return result

        source = "<main>" + "".join(
            f"<p>Selkeä kappale {index} säilyttää numeron 42. "
            + ("Lisätieto jatkuu. " * 8) + "</p>"
            for index in range(60)) + "</main>"
        first_creator = Creator("unchanged")
        first = CrashAfterFirstBatch(
            first_creator, Host(), ledger_path=self.path,
            creator_id="writer", creator_session_id="writer-session",
            model_id="fixture-model", model_version="fixture-model-1",
            host_policy_version="fixture-host-v1", profile=profile())
        with self.assertRaises(SimulatedCrash):
            first.run(source, "prose", "html-resume")
        self.assertEqual(len(first_creator.calls), 1)

        resumed, second_creator = self.worker(creator=Creator("unchanged"))
        result = resumed.run(source, "prose", "html-resume")
        groups = len(result["evidence"]["document"]["groups"])
        self.assertGreater(groups, 1)
        self.assertEqual(len(second_creator.calls), groups - 1)
        self.assertEqual(result["target_text"], source)

    def test_long_html_review_budget_blocks_before_creator(self):
        source = "<main><p>" + ("Selkeä arvo 42. " * 9000) + "</p></main>"
        worker, creator = self.worker(creator=Creator("unused"))
        with self.assertRaisesRegex(RW.NativeRewriteBlocked,
                                    "long_html_review_budget_exceeded"):
            worker.run(source, "prose", "html-review-budget")
        self.assertFalse(creator.calls)

    def test_long_html_invalid_or_ambiguous_blocks_before_creator(self):
        cases = (
            "<main><p>Teksti</main>" + (" x" * 5000),
            "<main><p>Teksti <strong>vahva</strong></p></main>" + (" " * 9000),
            "<main><p title=Teksti>Teksti</p></main>" + (" " * 9000),
            "<main><svg><text>Teksti</text></svg></main>" + (" " * 9000),
            "<main><p\u00a0title=\"Teksti\">Sisältö</p></main>" + (" " * 9000),
            "<main><p\vtitle=\"Teksti\">Sisältö</p></main>" + (" " * 9000),
            "<main><script>fixed</ script><p>SECRET</p></main>" + (" " * 9000),
            ("<main><script><!--<script></script><p>" + ("SECRET 42. " * 700)
             + "</p></main>"),
            "<main><plaintext>fixed</plaintext><p>SECRET</p></main>" + (" " * 9000),
            ("Visible copy 42. " * 600) + "<product-card",
        )
        for index, source in enumerate(cases):
            worker, creator = self.worker(creator=Creator("unused"))
            with self.subTest(index=index):
                with self.assertRaisesRegex(RW.NativeRewriteBlocked, "long_html_"):
                    worker.run(source, "prose", "invalid-html-" + str(index))
                self.assertFalse(creator.calls)

    def test_long_html_finding_never_triggers_unsafe_automatic_correction(self):
        failed = False

        def review_factory(task, response):
            nonlocal failed
            if task["phase"] == "target_native" and not failed:
                failed = True
                response.update(status="FAIL", major_defects=[{
                    "severity": "major", "class": "formulaic_opening",
                    "excerpt": "Selkeä teksti", "reason": "Synthetic fixture finding.",
                    "impact": "The opening is repetitive.",
                    "revision_direction": "Make the opening direct.",
                }])
            return response

        source = "<main><p>" + ("Selkeä teksti säilyy 42. " * 400) + "</p></main>"
        host = Host(review_factory=review_factory)
        worker, creator = self.worker(
            creator=Creator("fixture-keeps-html-spans"), host=host,
            max_output_tokens=8192)
        with self.assertRaisesRegex(RW.NativeRewriteBlocked,
                                    "independent_review_required"):
            worker.run(source, "prose", "html-no-correction")
        self.assertEqual(len(creator.calls), len({call.input["chunk_id"]
                                                  for call in creator.calls}))
        self.assertEqual([task["phase"] for task, _ in host.calls], ["target_native"])

    def test_long_html_evidence_and_target_mutation_fail(self):
        source = "<main><p>" + ("Selkeä arvo 42. " * 500) + "</p></main>"
        worker, _creator = self.worker(
            creator=Creator("fixture-keeps-html-spans"), max_output_tokens=8192)
        result = worker.run(source, "prose", "html-evidence")
        document = result["evidence"]["document"]
        changed = json.loads(json.dumps(document))
        changed["groups"][0]["creation_request_sha256"] = "0" * 64
        self.assertFalse(worker.validate_document_evidence(
            source, result["target_text"], changed, content_type="prose",
            request_id="html-evidence", correction_history=[]))
        changed_target = result["target_text"].replace("<main>", '<main id="added">', 1)
        self.assertFalse(worker.validate_document_evidence(
            source, changed_target, document, content_type="prose",
            request_id="html-evidence", correction_history=[]))

    def test_long_xml_preserves_container_and_uses_whole_document_reviews(self):
        source = ('<?xml version="1.0" encoding="UTF-8"?>\n<resources>'
                  '<!-- fixed --><string name="copy">'
                  + ("Selkeä teksti {{name}} &amp; numero 42. " * 280)
                  + '</string><string name="secret" translatable="false">'
                  'fixed-api-key</string></resources>')
        host = Host()
        worker, creator = self.worker(
            creator=Creator("fixture-keeps-xml-spans"), host=host,
            max_output_tokens=8192)
        result = worker.run(source, "documentation", "long-xml-lossless")
        self.assertEqual(result["target_text"], source)
        self.assertEqual(result["evidence"]["document"]["schema"],
                         RW.LONG_XML_EVIDENCE_SCHEMA)
        self.assertTrue(creator.calls)
        self.assertTrue(all(call.input["container_format"] == "xml"
                            and call.input["selector_profile"]
                            == RW.XMLRW.SELECTOR_PROFILE
                            for call in creator.calls))
        owned = json.dumps(
            [call.input["owned_values"] for call in creator.calls],
            ensure_ascii=False)
        self.assertNotIn("{{name}}", owned)
        self.assertNotIn("&amp;", owned)
        self.assertNotIn("fixed-api-key", owned)
        native, fidelity = (task for task, _control in host.calls)
        self.assertNotIn("source", native["input"])
        self.assertNotIn("manifest", json.dumps(native))
        self.assertEqual(native["input"]["candidate"],
                         RW.XMLRW.native_review_text(source))
        for forbidden in ("name=", "fixed-api-key", "<!-- fixed -->",
                          "<?xml", "<resources"):
            self.assertNotIn(forbidden, native["input"]["candidate"])
        self.assertEqual(fidelity["input"]["source"]["text"], source)
        self.assertEqual(fidelity["input"]["candidate"], source)
        native_evidence, fidelity_evidence = result["evidence"]["reviews"]
        self.assertEqual(native_evidence["scope"], "target_projection")
        self.assertEqual(native_evidence["review_input_kind"],
                         RW.XMLRW.NATIVE_REVIEW_PROJECTION)
        self.assertEqual(native_evidence["review_input_sha256"],
                         RW._text_hash(RW.XMLRW.native_review_text(source)))
        self.assertEqual(native_evidence["reviewed_target_sha256"],
                         RW._text_hash(source))
        self.assertEqual(fidelity_evidence["scope"], "assembled_document")
        self.assertEqual(fidelity_evidence["review_input_kind"],
                         RW.ASSEMBLED_REVIEW_INPUT)
        self.assertTrue(worker.validate_document_evidence(
            source, result["target_text"], result["evidence"]["document"],
            content_type="documentation", request_id="long-xml-lossless",
            correction_history=[]))

    def test_short_xml_native_review_is_metadata_blind(self):
        source = ('<resources><!-- SECRET source comment -->'
                  '<string name="SOURCE_SENTINEL.key">'
                  'Luonteva teksti säilyttää luvun 42 ja {name}.'
                  '</string></resources>')
        host = Host()
        worker, _creator = self.worker(creator=Creator(source), host=host)
        result = worker.run(source, "ui", "short-xml-source-blind")
        native, fidelity = (task for task, _control in host.calls)
        self.assertEqual(native["input"]["candidate"],
                         "Luonteva teksti säilyttää luvun 42 ja {name}.")
        self.assertNotIn("SOURCE_SENTINEL", json.dumps(native, ensure_ascii=False))
        self.assertNotIn("SECRET", json.dumps(native, ensure_ascii=False))
        self.assertEqual(fidelity["input"]["source"]["text"], source)
        self.assertEqual(fidelity["input"]["candidate"], source)
        self.assertNotIn("scope", result["evidence"]["reviews"][0])
        self.assertEqual(result["evidence"]["reviews"][0]["review_input_kind"],
                         RW.XMLRW.NATIVE_REVIEW_PROJECTION)

    def test_long_xliff_review_sees_only_targets_and_guard_rebuilds_profile(self):
        target = "Selkeä kohdeteksti säilyttää luvun 42. " * 300
        source = (
            '<?xml version="1.0"?><xliff '
            'xmlns="urn:oasis:names:tc:xliff:document:1.2" version="1.2" '
            'source-language="en" target-language="fi">'
            '<file original="SECRET-file"><body><trans-unit id="SECRET-unit">'
            '<source>Source text must never reach native review.</source>'
            '<target state="translated">' + target + '</target>'
            '<note>SECRET-note</note></trans-unit></body></file></xliff>'
        )
        host = Host()
        worker, creator = self.worker(
            creator=Creator("fixture-keeps-xml-spans"), host=host,
            max_output_tokens=8192)
        result = worker.run(source, "documentation", "long-xliff-source-blind")
        self.assertEqual(result["target_text"], source)
        self.assertTrue(all(call.input["selector_profile"]
                            == RW.XMLRW.XLIFF_12_PROFILE
                            for call in creator.calls))
        owned = json.dumps([call.input["owned_values"] for call in creator.calls],
                           ensure_ascii=False)
        for forbidden in ("Source text", "SECRET-file", "SECRET-unit", "SECRET-note"):
            self.assertNotIn(forbidden, owned)
        native, fidelity = (task for task, _control in host.calls)
        self.assertEqual(native["input"]["candidate"], target)
        self.assertNotIn("source", native["input"])
        for forbidden in ("Source text", "SECRET", "trans-unit", "translated"):
            self.assertNotIn(forbidden, native["input"]["candidate"])
        self.assertEqual(fidelity["input"]["source"]["text"], source)
        self.assertEqual(fidelity["input"]["candidate"], source)
        self.assertTrue(worker.validate_document_evidence(
            source, result["target_text"], result["evidence"]["document"],
            content_type="documentation", request_id="long-xliff-source-blind",
            correction_history=[]))
        changed = result["target_text"].replace('id="SECRET-unit"', 'id="changed"')
        self.assertFalse(worker.validate_document_evidence(
            source, changed, result["evidence"]["document"],
            content_type="documentation", request_id="long-xliff-source-blind",
            correction_history=[]))

    def test_short_xliff_native_review_is_source_and_metadata_blind(self):
        source = (
            '<xliff xmlns="urn:oasis:names:tc:xliff:document:2.0" version="2.0" '
            'srcLang="en" trgLang="mt-MT"><file id="SECRET-file"><unit '
            'id="SECRET-unit"><segment><source>Hidden source 42.</source>'
            '<target>Test naturali jżomm in-numru 42.</target>'
            '</segment></unit></file></xliff>'
        )
        host = Host()
        worker, _creator = self.worker(creator=Creator(source), host=host)
        result = worker.run(source, "ui", "short-xliff-source-blind")
        native, fidelity = (task for task, _control in host.calls)
        self.assertEqual(native["input"]["candidate"],
                         "Test naturali jżomm in-numru 42.")
        self.assertNotIn("Hidden source", json.dumps(native, ensure_ascii=False))
        self.assertNotIn("SECRET", json.dumps(native, ensure_ascii=False))
        self.assertEqual(fidelity["input"]["source"]["text"], source)
        self.assertEqual(result["target_text"], source)

    def test_short_unsupported_xliff_blocks_before_creator(self):
        cases = (
            '<xliff xmlns="urn:oasis:names:tc:xliff:document:1.2" version="2.0">'
            '<file><body><trans-unit id="x"><target>Wrong version.</target>'
            '</trans-unit></body></file></xliff>',
            '<xliff xmlns="urn:oasis:names:tc:xliff:document:2.0" version="2.0">'
            '<file id="f"><unit id="u"><segment><target><ph id="1"/></target>'
            '</segment><segment><target>Other.</target></segment></unit></file></xliff>',
        )
        for index, source in enumerate(cases):
            worker, creator = self.worker(creator=Creator("unused"))
            with self.subTest(index=index):
                with self.assertRaisesRegex(RW.NativeRewriteBlocked, "long_xml_"):
                    worker.run(source, "ui", "short-xliff-invalid-" + str(index))
                self.assertFalse(creator.calls)

    def test_adapter_rejects_caller_selected_xml_identity_projection(self):
        source = ('<resources><string name="SOURCE_SENTINEL.key">'
                  'Luonteva kohdeteksti.</string></resources>')
        host, creator = Host(), Creator(source)
        worker, _ = self.worker(creator=creator, host=host)
        provider = worker._adapter(creator)
        job = {
            "job_id": "native-rewrite-xml-projection-attack",
            "provider": {"id": provider.provider_id,
                         "model_id": worker._options["model_id"],
                         "model_version": worker._options["model_version"]},
        }
        data = {
            **worker._request_base("ui", job["job_id"]),
            "source": {"text": source, "locale": worker.locale,
                       "sha256": RW._text_hash(source)},
            "glossary": [], **worker._options["native_brief"],
            "native_review_projection": RW.IDENTITY_REVIEW_PROJECTION,
            "budgets": {"timeout_seconds": worker._options["timeout_seconds"],
                        "max_output_tokens": worker._options["max_output_tokens"]},
            "response_schema": {"schema": RW.WORKER.CANDIDATE_SCHEMA,
                                "phase": "transcreation", "locale": worker.locale,
                                "candidate": "complete revised original"},
        }
        request = RW.WORKER._request(job, "transcreation", RW.CREATION, data)
        with self.assertRaisesRegex(
                RW.SUBAGENTS.SubagentReviewBlocked, "invalid_projection"):
            provider.invoke(request)
        self.assertFalse(creator.calls)
        self.assertFalse(host.calls)

    def test_long_xml_before_after_changes_only_selected_text(self):
        source = ('<resources><string name="copy">'
                  'On tärkeää huomata, että tämä on selkeä. '
                  '@string/app_name @+id/button @*android:color/accent '
                  '?attr/colorPrimary \\@string/literal \\?attr/literal '
                  'Line\\nnext \\u00E4. '
                  + ("Lisätieto säilyy 42. " * 400)
                  + '</string><string name="fixed" translatable="false">'
                  'Do not change</string></resources>')

        def revise(request):
            return [item["text"].replace(
                "On tärkeää huomata, että tämä on selkeä.", "Tämä on selkeä.")
                    for item in request.input["owned_values"]]

        worker, _creator = self.worker(
            creator=Creator(revise), max_output_tokens=8192)
        result = worker.run(source, "marketing", "long-xml-before-after")
        self.assertIn('name="copy">Tämä on selkeä. ', result["target_text"])
        self.assertIn('name="fixed" translatable="false">Do not change',
                      result["target_text"])
        self.assertIn('@string/app_name @+id/button @*android:color/accent '
                      '?attr/colorPrimary \\@string/literal \\?attr/literal '
                      'Line\\nnext \\u00E4.',
                      result["target_text"])
        self.assertEqual(RW.integrity_errors(source, result["target_text"]), [])

    def test_long_xml_rejects_response_and_evidence_tampering(self):
        class ReorderingXmlCreator(Creator):
            def invoke(self, request):
                response = super().invoke(request)
                if response.get("schema") == RW.LONG_XML_SCHEMA:
                    response["values"].reverse()
                return response

        source = "<resources>" + "".join(
            f'<string name="x{index}">Selkeä arvo {index} säilyy 42. '
            + ("Lisätieto jatkuu. " * 6) + "</string>"
            for index in range(40)) + "</resources>"
        worker, creator = self.worker(creator=ReorderingXmlCreator("unchanged"))
        with self.assertRaises(RW.NativeRewriteBlocked):
            worker.run(source, "prose", "xml-response-reordered")
        self.assertEqual(len(creator.calls), 1)

        worker, _creator = self.worker(
            creator=Creator("fixture-keeps-xml-spans"))
        result = worker.run(source, "prose", "xml-evidence")
        document = json.loads(json.dumps(result["evidence"]["document"]))
        document["groups"][0]["creation_request_sha256"] = "0" * 64
        self.assertFalse(worker.validate_document_evidence(
            source, result["target_text"], document, content_type="prose",
            request_id="xml-evidence", correction_history=[]))
        changed_target = result["target_text"].replace(
            "<resources>", '<resources xmlns:x="urn:changed">', 1)
        self.assertFalse(worker.validate_document_evidence(
            source, changed_target, result["evidence"]["document"],
            content_type="prose", request_id="xml-evidence",
            correction_history=[]))

    def test_long_xml_unsafe_or_unclassified_blocks_before_creator(self):
        cases = (
            '<!DOCTYPE resources [<!ENTITY x "SECRET">]><resources>'
            '<string name="x">&x;</string></resources>',
            '<resources><string name="x"><![CDATA[Text]]></string></resources>',
            '<resources><string name="x">Text <b>bold</b></string></resources>',
            '<resources><apiKey>SECRET</apiKey></resources>',
            '<resources xmlns:x="urn:secret">'
            '<x:string name="api">SECRET</x:string></resources>',
            '<resources><string xmlns="urn:secret" name="api">'
            'SECRET</string></resources>',
            '<resources><string name="x" xml:space="preserve"> Text </string></resources>',
            '<?xml version="1.0"?><catalog><title>'
            'Generic XML is unsupported.</title></catalog>',
            '<xliff xmlns="urn:oasis:names:tc:xliff:document:1.2" version="2.0">'
            '<file><body><trans-unit id="x"><target>Wrong version</target>'
            '</trans-unit></body></file></xliff>',
            '<xliff xmlns="urn:oasis:names:tc:xliff:document:2.0" version="2.0">'
            '<file id="f"><unit id="u"><segment><source>Source</source>'
            '<target>Text <ph id="1"/>continued</target></segment>'
            '</unit></file></xliff>',
            '<resources><!--x---><string name="x">Text</string></resources>',
            '<resources><string name="x"other="y">Text</string></resources>',
            '<resources><string name="x">Text</string></resources>\u00a0',
            '\u202f<resources><string name="x">Text</string></resources>',
            '<resources xmlns:xi="http://www.w3.org/2001/XIncl&#117;de">'
            '<xi:include href="file:///etc/passwd"/></resources>',
            '<resources><string name="x" xml:space="pres&#101;rve">'
            'Secret</string></resources>',
        )
        for index, source in enumerate(cases):
            source += " " * 9000
            worker, creator = self.worker(creator=Creator("unused"))
            with self.subTest(index=index):
                with self.assertRaisesRegex(RW.NativeRewriteBlocked, "long_xml_"):
                    worker.run(source, "prose", "invalid-xml-" + str(index))
                self.assertFalse(creator.calls)

    def test_xml_declaration_scanner_ignores_inert_content(self):
        xml_source = ('<resources><!-- literal <!ENTITY x> documentation -->'
                      '<string name="x">' + ("Selkeä teksti. " * 700)
                      + '</string></resources>')
        worker, creator = self.worker(creator=Creator("fixture-keeps-xml-spans"))
        self.assertEqual(worker.run(
            xml_source, "documentation", "xml-inert-declaration")["target_text"],
            xml_source)
        self.assertTrue(creator.calls)

        legacy = ('<!DOCTYPE html PUBLIC "-//W3C//DTD HTML 4.01//EN">'
                  '<html><body>Legacy</body></html>')
        self.assertFalse(RW._has_unsafe_xml_declaration(legacy))
        html_source = ('<!doctype html>'
                       '<html><body><script>const x="<!ENTITY harmless>";</script><p>'
                       + ("Clear text. " * 800) + '</p></body></html>')
        worker, creator = self.worker(creator=Creator("fixture-keeps-html-spans"))
        self.assertEqual(worker.run(
            html_source, "documentation", "html-inert-declaration")["target_text"],
            html_source)
        self.assertTrue(creator.calls)

    def test_xml_protected_non_nfc_blocks_early_and_email_remains_exact(self):
        non_nfc = ('<resources data-note="cafe\u0301"><!-- cafe\u0301 -->'
                   '<string name="fixed" translatable="false">cafe\u0301</string>'
                   '<string name="x">' + ("Selkeä teksti. " * 700)
                   + '</string></resources>')
        worker, creator = self.worker(creator=Creator("fixture-keeps-xml-spans"))
        with self.assertRaisesRegex(RW.NativeRewriteBlocked,
                                    "long_xml_source_not_nfc"):
            worker.run(non_nfc, "documentation", "xml-protected-nfd")
        self.assertFalse(creator.calls)

        source = ('<resources><string name="x">Email support@example.com. '
                  + ("Selkeä teksti. " * 700) + '</string></resources>')
        worker, creator = self.worker(creator=Creator("fixture-keeps-xml-spans"))
        result = worker.run(source, "documentation", "xml-protected-email")
        self.assertEqual(result["target_text"], source)
        owned = json.dumps([call.input["owned_values"] for call in creator.calls])
        self.assertNotIn("support@example.com", owned)
        self.assertEqual(RW.integrity_errors(source, source), [])

    def test_xml_android_quote_wrapper_survives_guarded_rewrite(self):
        source = ('<resources><string name="x">"  This is clear. '
                  + ("More clear text. " * 700) + '  "</string></resources>')

        def revise(request):
            return [item["text"].replace("This is clear.", "It's clearer.")
                    for item in request.input["owned_values"]]

        worker, _creator = self.worker(creator=Creator(revise))
        result = worker.run(source, "documentation", "xml-android-quotes")
        self.assertIn('>"  It\'s clearer. ', result["target_text"])
        self.assertTrue(result["target_text"].endswith('  "</string></resources>'))
        self.assertEqual(RW.integrity_errors(source, result["target_text"]), [])

    def test_long_xml_review_budget_blocks_before_creator(self):
        source = ('<resources><string name="x">'
                  + ("Selkeä arvo 42. " * 9000)
                  + "</string></resources>")
        worker, creator = self.worker(creator=Creator("unused"))
        with self.assertRaisesRegex(RW.NativeRewriteBlocked,
                                    "long_xml_review_budget_exceeded"):
            worker.run(source, "prose", "xml-review-budget")
        self.assertFalse(creator.calls)

    def test_long_xml_finding_never_triggers_automatic_correction(self):
        failed = False

        def review_factory(task, response):
            nonlocal failed
            if task["phase"] == "target_native" and not failed:
                failed = True
                response.update(status="FAIL", major_defects=[{
                    "severity": "major", "class": "formulaic_opening",
                    "excerpt": "Selkeä teksti", "reason": "Synthetic fixture finding.",
                    "impact": "The opening is repetitive.",
                    "revision_direction": "Make the opening direct.",
                }])
            return response

        source = ('<resources><string name="x">'
                  + ("Selkeä teksti säilyy 42. " * 400)
                  + "</string></resources>")
        host = Host(review_factory=review_factory)
        worker, creator = self.worker(
            creator=Creator("fixture-keeps-xml-spans"), host=host,
            max_output_tokens=8192)
        with self.assertRaisesRegex(RW.NativeRewriteBlocked,
                                    "independent_review_required"):
            worker.run(source, "prose", "xml-no-correction")
        self.assertEqual(len(creator.calls), len({
            call.input["chunk_id"] for call in creator.calls}))
        self.assertEqual([task["phase"] for task, _ in host.calls],
                         ["target_native"])

    def test_long_xml_restart_reuses_completed_batches(self):
        class SimulatedCrash(BaseException):
            pass

        class CrashAfterFirstBatch(RW.NativeRewriteWorker):
            def _create_long_segment(self, *args, **kwargs):
                result = super()._create_long_segment(*args, **kwargs)
                if not getattr(self, "_crashed", False):
                    self._crashed = True
                    raise SimulatedCrash()
                return result

        source = "<resources>" + "".join(
            f'<string name="x{index}">Selkeä kappale {index} säilyttää numeron 42. '
            + ("Lisätieto jatkuu. " * 8) + "</string>"
            for index in range(60)) + "</resources>"
        first_creator = Creator("unchanged")
        first = CrashAfterFirstBatch(
            first_creator, Host(), ledger_path=self.path,
            creator_id="writer", creator_session_id="writer-session",
            model_id="fixture-model", model_version="fixture-model-1",
            host_policy_version="fixture-host-v1", profile=profile())
        with self.assertRaises(SimulatedCrash):
            first.run(source, "prose", "xml-resume")
        self.assertEqual(len(first_creator.calls), 1)

        resumed, second_creator = self.worker(creator=Creator("unchanged"))
        result = resumed.run(source, "prose", "xml-resume")
        groups = len(result["evidence"]["document"]["groups"])
        self.assertGreater(groups, 1)
        self.assertEqual(len(second_creator.calls), groups - 1)
        self.assertEqual(result["target_text"], source)

    def test_long_markdown_preserves_syntax_and_uses_whole_document_reviews(self):
        source = (
            "---\ntitle: fixed deployment metadata\n---\n"
            "# Selkeä ohje\n\n"
            + ("Selkeä teksti säilyttää numeron 42. " * 280)
            + "Nimi {{name}} säilyy. "
            + "\n\nLue `rm -rf /` vain esimerkkinä ja avaa "
            "[ohje](https://example.test/fixed).\n\n"
            "> Tämä lainaus säilyy täsmälleen.\n"
            "> Myös toinen lainausrivi.\n\n"
            "```python\nSECRET = 'do-not-send'\n```\n"
        )
        host = Host()
        worker, creator = self.worker(
            creator=Creator("fixture-keeps-markdown-spans"), host=host,
            max_output_tokens=8192)
        result = worker.run(source, "documentation", "long-markdown-lossless")
        self.assertEqual(result["target_text"], source)
        self.assertEqual(result["evidence"]["document"]["schema"],
                         RW.LONG_MARKDOWN_EVIDENCE_SCHEMA)
        self.assertTrue(creator.calls)
        self.assertTrue(all(call.input["container_format"] == "markdown"
                            and call.input["selector_profile"] == RW.MDRW.PROFILE
                            for call in creator.calls))
        owned = json.dumps(
            [call.input["owned_values"] for call in creator.calls],
            ensure_ascii=False)
        self.assertNotIn("{{name}}", owned)
        self.assertNotIn("rm -rf", owned)
        self.assertNotIn("https://", owned)
        self.assertNotIn("lainaus", owned)
        self.assertNotIn("SECRET", owned)
        self.assertNotIn("fixed deployment", owned)
        native, fidelity = (task for task, _control in host.calls)
        self.assertNotIn("source", native["input"])
        self.assertNotIn("manifest", json.dumps(native))
        self.assertEqual(native["input"]["candidate"],
                         RW.MDRW.native_review_text(source))
        for protected in (
                "fixed deployment", "{{name}}", "rm -rf", "https://",
                "lainaus", "SECRET", "```", "# "):
            self.assertNotIn(protected, native["input"]["candidate"])
        self.assertEqual(fidelity["input"]["source"]["text"], source)
        self.assertTrue(worker.validate_document_evidence(
            source, result["target_text"], result["evidence"]["document"],
            content_type="documentation", request_id="long-markdown-lossless",
            correction_history=[]))

    def test_long_markdown_before_after_changes_only_owned_prose(self):
        source = (
            "# On tärkeää huomata, että tämä on selkeä\n\n"
            "- Avaa nyt. " + ("Lisätieto säilyy 42. " * 400)
            + "\n\n> Älä muuta tätä lainausta.\n\n"
            "Lue `fixed_code()` ja [ohje](https://example.test/fixed).\n\n"
            "```sh\necho SECRET\n```\n"
        )

        def revise(request):
            return [item["text"].replace(
                "On tärkeää huomata, että tämä on selkeä", "Tämä on selkeä")
                    .replace("Avaa nyt.", "Avaa.")
                    for item in request.input["owned_values"]]

        worker, _creator = self.worker(
            creator=Creator(revise), max_output_tokens=8192)
        result = worker.run(
            source, "marketing", "long-markdown-before-after")
        self.assertTrue(result["target_text"].startswith(
            "# Tämä on selkeä\n\n- Avaa. "))
        self.assertIn("> Älä muuta tätä lainausta.", result["target_text"])
        self.assertIn("`fixed_code()`", result["target_text"])
        self.assertIn("[ohje](https://example.test/fixed)", result["target_text"])
        self.assertIn("```sh\necho SECRET\n```", result["target_text"])
        self.assertEqual(RW.integrity_errors(source, result["target_text"]), [])

    def test_long_markdown_rejects_response_evidence_and_target_tampering(self):
        class ReorderingMarkdownCreator(Creator):
            def invoke(self, request):
                response = super().invoke(request)
                if response.get("schema") == RW.LONG_MARKDOWN_SCHEMA:
                    response["values"].reverse()
                return response

        source = "# Ohje\n\n" + "\n\n".join(
            f"Kappale {index} säilyttää numeron 42. "
            + ("Lisätieto jatkuu. " * 8) for index in range(40))
        worker, creator = self.worker(
            creator=ReorderingMarkdownCreator("unchanged"))
        with self.assertRaises(RW.NativeRewriteBlocked):
            worker.run(source, "documentation", "markdown-response-reordered")
        self.assertEqual(len(creator.calls), 1)

        worker, _creator = self.worker(
            creator=Creator("fixture-keeps-markdown-spans"))
        result = worker.run(source, "documentation", "markdown-evidence")
        document = json.loads(json.dumps(result["evidence"]["document"]))
        document["groups"][0]["creation_request_sha256"] = "0" * 64
        self.assertFalse(worker.validate_document_evidence(
            source, result["target_text"], document,
            content_type="documentation", request_id="markdown-evidence",
            correction_history=[]))
        changed_target = result["target_text"].replace("# Ohje", "## Ohje", 1)
        self.assertFalse(worker.validate_document_evidence(
            source, changed_target, result["evidence"]["document"],
            content_type="documentation", request_id="markdown-evidence",
            correction_history=[]))

    def test_long_markdown_unsafe_or_ambiguous_blocks_before_creator(self):
        cases = (
            "# Otsikko\n\n```python\nunclosed\n",
            "# Otsikko\n\n<div>raw html</div>\n",
            "| a | b |\n|---|---|\n",
            ":::note\ntext\n:::\n",
            "# Otsikko\n\nUse [broken](https://example.test/a(b)).\n",
            "# Otsikko\n\nUse `unclosed code.\n",
            "# Otsikko\n\nText with &unknown; entity.\n",
            "# Cafe\u0301\n\nTeksti.\n",
            "\ufeff--- # frontmatter\ntitle: SECRET\n---\n# Otsikko\n",
            "<div>fixed</div>\n\n# Heading\n\n```sh\nSECRET=42\n```\n",
            "# Otsikko\n\nUse [la\\]bel](secret).\n",
            "--- # frontmatter\ntitle: SECRET\n---\n# Otsikko\n",
            "Hello {% if user %}SECRET{% endif %}.\n",
            "{# SECRET COMMENT #}\n",
            "<% SECRET TEMPLATE %>\n",
            "Hello {user.name()}.\n",
            "Total: {count + 1}.\n",
            "Hello {42}.\n",
            'Hello {"world"}.\n',
            "Hello {\n  user.name()\n}.\n",
            "Hello {{foo:{bar:42}}}.\n",
            "import Widget from './Widget'\n",
            "export default Widget\n",
            "Text with &unknown; entity.\n",
            "Read [multi\nline](secret) now.\n",
            "See ![multi\nline](image.png) now.\n",
        )
        for index, prefix in enumerate(cases):
            source = prefix + ("Turvallinen lisäteksti jatkuu 42. " * 400)
            worker, creator = self.worker(
                creator=Creator("unused"), max_output_tokens=8192)
            with self.subTest(index=index):
                with self.assertRaisesRegex(
                        RW.NativeRewriteBlocked,
                        "long_(?:markdown_|html_markdown_)"):
                    worker.run(source, "documentation",
                               "invalid-markdown-" + str(index))
                self.assertFalse(creator.calls)

    def test_markdown_autolinks_and_frontmatter_cannot_fall_back_to_text(self):
        for autolink in ("<foo@example.test>",
                         "<mailto:foo@example.test>"):
            source = "Email " + autolink + " now. " + ("Long prose. " * 500)
            target = source.replace("<", "", 1).replace(">", "", 1)
            self.assertEqual(RW._long_container_kind(source), "markdown")
            self.assertTrue(RW.integrity_errors(source, target))

        for eol in ("\r\n", "\r"):
            source = eol.join(("---", "title: SECRET FIXED", "---", ""))
            source += "Ordinary prose remains long. " * 500
            target = source.replace("SECRET FIXED", "changed", 1)
            self.assertEqual(RW._long_container_kind(source), "markdown")
            self.assertTrue(RW.integrity_errors(source, target))

    def test_long_markdown_restart_reuses_completed_batches(self):
        class SimulatedCrash(BaseException):
            pass

        class CrashAfterFirstBatch(RW.NativeRewriteWorker):
            def _create_long_segment(self, *args, **kwargs):
                result = super()._create_long_segment(*args, **kwargs)
                if not getattr(self, "_crashed", False):
                    self._crashed = True
                    raise SimulatedCrash()
                return result

        source = "# Ohje\n\n" + "\n\n".join(
            f"Kappale {index} säilyttää numeron 42. "
            + ("Lisätieto jatkuu. " * 8) for index in range(60))
        first_creator = Creator("unchanged")
        first = CrashAfterFirstBatch(
            first_creator, Host(), ledger_path=self.path,
            creator_id="writer", creator_session_id="writer-session",
            model_id="fixture-model", model_version="fixture-model-1",
            host_policy_version="fixture-host-v1", profile=profile())
        with self.assertRaises(SimulatedCrash):
            first.run(source, "documentation", "markdown-resume")
        self.assertEqual(len(first_creator.calls), 1)

        resumed, second_creator = self.worker(creator=Creator("unchanged"))
        result = resumed.run(source, "documentation", "markdown-resume")
        groups = len(result["evidence"]["document"]["groups"])
        self.assertGreater(groups, 1)
        self.assertEqual(len(second_creator.calls), groups - 1)
        self.assertEqual(result["target_text"], source)

    def test_long_markdown_review_budget_blocks_before_creator(self):
        source = "# Ohje\n\n" + ("Selkeä arvo 42. " * 9000)
        worker, creator = self.worker(creator=Creator("unused"))
        with self.assertRaisesRegex(RW.NativeRewriteBlocked,
                                    "long_markdown_review_budget_exceeded"):
            worker.run(source, "documentation", "markdown-review-budget")
        self.assertFalse(creator.calls)

    def test_long_markdown_finding_never_triggers_automatic_correction(self):
        failed = False

        def review_factory(task, response):
            nonlocal failed
            if task["phase"] == "target_native" and not failed:
                failed = True
                response.update(status="FAIL", major_defects=[{
                    "severity": "major", "class": "formulaic_opening",
                    "excerpt": "Selkeä teksti",
                    "reason": "Synthetic fixture finding.",
                    "impact": "The opening is repetitive.",
                    "revision_direction": "Make the opening direct.",
                }])
            return response

        source = "# Ohje\n\n" + ("Selkeä teksti säilyy 42. " * 400)
        host = Host(review_factory=review_factory)
        worker, creator = self.worker(
            creator=Creator("fixture-keeps-markdown-spans"), host=host,
            max_output_tokens=8192)
        with self.assertRaisesRegex(RW.NativeRewriteBlocked,
                                    "independent_review_required"):
            worker.run(source, "documentation", "markdown-no-correction")
        self.assertEqual(len(creator.calls), len({
            call.input["chunk_id"] for call in creator.calls}))
        self.assertEqual([task["phase"] for task, _ in host.calls],
                         ["target_native"])

    def test_unsegmented_unicode_blocks_instead_of_splitting_grapheme_clusters(self):
        self.assertEqual(sum(last - first + 1 for first, last in
                             RW._GCB_CONTINUATION_RANGES_V17), 2619)
        self.assertEqual(sum(last - first + 1 for first, last in
                             RW._GCB_PREPEND_RANGES_V17), 27)
        self.assertTrue(all(first <= last and (index == 0 or
                            RW._GCB_CONTINUATION_RANGES_V17[index - 1][1] < first)
                            for index, (first, last) in enumerate(
                                RW._GCB_CONTINUATION_RANGES_V17)))
        emoji_tag = "\U0001f3f4\U000e0067\U000e0062\U000e0065\U000e006e\U000e0067\U000e007f"
        for cluster in ("क्ष", "각", emoji_tag):
            source = "字" * 254 + cluster + "字" * 300
            with self.subTest(cluster=cluster):
                with self.assertRaisesRegex(
                        RW.NativeRewriteBlocked,
                        "rewrite.long_document_safe_boundary_unavailable"):
                    RW._document_plan(source, 256, RW.LONG_MAX_CHUNKS)

        extending_punctuation = "字" * 254 + ".\u0301" + "字" * 300
        with self.assertRaisesRegex(
                RW.NativeRewriteBlocked,
                "rewrite.long_document_safe_boundary_unavailable"):
            RW._document_plan(extending_punctuation, 256, RW.LONG_MAX_CHUNKS)

        for extender in (
                "\u0301", "\u200c", "\u200d", "\u0e33", "\uff9e",
                "\ufe0f", "\U0001f3fb", "\U000e0067"):
            extending_whitespace = "字" * 200 + " " + extender + "字" * 99
            with self.subTest(extender=extender):
                with self.assertRaisesRegex(
                        RW.NativeRewriteBlocked,
                        "rewrite.long_document_safe_boundary_unavailable"):
                    RW._document_plan(
                        extending_whitespace, 256, RW.LONG_MAX_CHUNKS)
                leading = " " + extender + ("字。" * 200)
                with self.assertRaisesRegex(
                        RW.NativeRewriteBlocked,
                        "rewrite.long_document_safe_boundary_unavailable"):
                    RW._document_plan(leading, 256, RW.LONG_MAX_CHUNKS)

        trailing_prepend = ("字。" * 200) + "\u0600 "
        with self.assertRaisesRegex(
                RW.NativeRewriteBlocked,
                "rewrite.long_document_safe_boundary_unavailable"):
            RW._document_plan(trailing_prepend, 256, RW.LONG_MAX_CHUNKS)

        internal_prepend = "字" * 200 + "\u0600 " + "字" * 99
        with self.assertRaisesRegex(
                RW.NativeRewriteBlocked,
                "rewrite.long_document_safe_boundary_unavailable"):
            RW._document_plan(internal_prepend, 256, RW.LONG_MAX_CHUNKS)

    def test_long_document_restart_reuses_persisted_chunks_without_second_start(self):
        class SimulatedCrash(BaseException):
            pass

        class CrashAfterFirstSegment(RW.NativeRewriteWorker):
            def _create_long_segment(self, *args, **kwargs):
                result = super()._create_long_segment(*args, **kwargs)
                if not getattr(self, "_crashed", False):
                    self._crashed = True
                    raise SimulatedCrash()
                return result

        source = ("Pitkä synteettinen kappale säilyy kokonaisena. " * 180).strip()
        first_creator = Creator(lambda request: request.input["owned_source"]["text"])
        first = CrashAfterFirstSegment(
            first_creator, Host(), ledger_path=self.path,
            creator_id="writer", creator_session_id="writer-session",
            model_id="fixture-model", model_version="fixture-model-1",
            host_policy_version="fixture-host-v1", profile=profile())
        with self.assertRaises(SimulatedCrash):
            first.run(source, "prose", "long-resume")
        self.assertEqual(len(first_creator.calls), 1)

        second_creator = Creator(lambda request: request.input["owned_source"]["text"])
        resumed, _ = self.worker(creator=second_creator)
        result = resumed.run(source, "prose", "long-resume")
        count = len(result["evidence"]["document"]["chunks"])
        self.assertEqual(len(second_creator.calls), count - 1)
        self.assertEqual(result["target_text"], source)

    def test_long_document_correction_is_global_and_only_recreates_affected_chunk(self):
        failed = False

        def review_factory(task, response):
            nonlocal failed
            if task["phase"] == "target_native" and not failed:
                failed = True
                response.update(status="FAIL", major_defects=[{
                    "severity": "major", "class": "formulaic_opening",
                    "excerpt": "OSA-000", "reason": "Synthetic fixture finding.",
                    "impact": "The opening is repetitive.",
                    "revision_direction": "Make the opening direct.",
                }])
            return response

        paragraphs = [
            f"OSA-{index:03d} Tämä synteettinen kappale sisältää tiedon {index} ja ääkköset."
            for index in range(140)
        ]
        source = "\n\n".join(paragraphs)

        def revise(request):
            if "editorial_feedback" in request.input:
                return request.input["editorial_feedback"]["candidate"].replace(
                    "OSA-000", "OSA-000 korjattu", 1)
            return request.input["owned_source"]["text"]

        host = Host(review_factory=review_factory)
        worker, creator = self.worker(creator=Creator(revise), host=host)
        result = worker.run(source, "prose", "long-correction")
        count = len(result["evidence"]["document"]["chunks"])
        self.assertEqual(len(creator.calls), count + 1)
        self.assertEqual(result["evidence"]["corrections_used"], 1)
        self.assertIn("OSA-000 korjattu", result["target_text"])
        self.assertEqual([task["phase"] for task, _control in host.calls],
                         ["target_native", "target_native", "source_fidelity"])
        self.assertEqual(sum(
            item["creation_status"] == "created"
            for item in result["evidence"]["document"]["chunks"]), 1)
        tampered = json.loads(json.dumps(result["evidence"]["document"]))
        reused = next(item for item in tampered["chunks"]
                      if item["creation_status"] == "reused")
        reused["creation_attempt"] = 1
        self.assertFalse(worker.validate_document_evidence(
            source, result["target_text"], tampered, content_type="prose",
            request_id="long-correction",
            correction_history=result["evidence"]["correction_history"]))

    def test_long_maltese_and_non_latin_fixtures_use_document_reviews(self):
        cases = (
            ("mt-MT", "Dan huwa test sintetiku twil b'ċ, ġ, għ, ħ u ż. "),
            ("ar", "هذا نص اصطناعي طويل يحافظ على الأرقام 42 وعلامات الترقيم. "),
        )
        for index, (locale, seed) in enumerate(cases):
            source = (seed * 100).strip()
            host = Host()
            worker, creator = self.worker(
                creator=Creator(lambda request: request.input["owned_source"]["text"]),
                host=host, locale=locale)
            result = worker.run(source, "prose", "long-script-" + str(index))
            self.assertEqual(result["target_text"], source)
            self.assertGreater(len(creator.calls), 1)
            native, fidelity = (task for task, _control in host.calls)
            self.assertNotIn("source", native["input"])
            self.assertNotIn("review_scope", native["input"])
            self.assertEqual(fidelity["input"]["source"]["text"], source)

    def test_finnish_maltese_rewrite_through_http_adapter_and_durable_host(self):
        # Real adapter, WSGI endpoint, pinned policy and SQLite host ledger;
        # only the model launcher and quality records are synthetic fixtures.
        import test_website_localization_subagent_host as ENDPOINT
        cases = (
            ("fi-FI", "On tärkeää huomata, että teksti on selkeä.", "Teksti on selkeä."),
            ("mt-MT", "Huwa importanti li ngħidu li t-test huwa ċar.", "It-test huwa ċar."),
        )
        routes = []
        for locale, original, revised in cases:
            capture = Host()
            worker, _ = self.worker(revised, capture, locale)
            worker.run(original, "prose", "capture-" + locale)
            for task, _control in capture.calls:
                routes.append(ENDPOINT.HOST.PinnedReviewRoute(
                    route_id="rewrite-" + locale + "-" + task["phase"],
                    schema=task["schema"], phase=task["phase"],
                    target_locale=locale, content_type="prose",
                    task_policy_sha256=ENDPOINT.HOST.task_policy_sha256(task),
                    model_id="fixture-model", model_version="fixture-model-1",
                    host_policy_version="fixture-host-v1",
                    reviewer_agent_id="reviewer:" + task["phase"],
                    reviewer_role=("target-native-reviewer" if task["phase"] == "target_native"
                                   else "source-fidelity-reviewer")))
        launcher = ENDPOINT.FixtureLauncher()
        ledger = ENDPOINT.HOST.SQLiteReviewLedger(
            Path(self.temp.name) / "durable-host.sqlite", lease_seconds=65)
        app = ENDPOINT.HOST.ReviewHostApplication(
            host_id=ENDPOINT.HOST_ID, bearer_token=ENDPOINT.TOKEN,
            signer=ENDPOINT.HOST.HMACAttestationSigner(ENDPOINT.SECRET, ENDPOINT.KEY_ID),
            policy=ENDPOINT.HOST.PinnedReviewPolicy(routes), ledger=ledger,
            launcher=launcher, allow_loopback_http=True)
        for locale, original, revised in cases:
            client = ENDPOINT.HostEndpointTests.client(app)
            worker, creator = self.worker(revised, client, locale)
            result = worker.run(original, "prose", "http-" + locale)
            self.assertEqual(result["target_text"], revised)
            self.assertEqual(len(creator.calls), 1)
            for review in result["evidence"]["reviews"]:
                self.assertEqual(review["host_evidence"]["schema"], ENDPOINT.HTTP.EVIDENCE_SCHEMA)
            restarted, never_called = self.worker(revised, ENDPOINT.HostEndpointTests.client(app), locale)
            replayed = restarted.run(original, "prose", "http-" + locale)
            self.assertEqual(replayed, result)
            self.assertFalse(never_called.calls)
        self.assertEqual(ledger.count(), 4)
        self.assertEqual(len(launcher.calls), 4)
        self.assertEqual([call[0].phase for call in launcher.calls],
                         ["target_native", "source_fidelity"] * 2)
        for index, (_locale, original, _revised) in enumerate(cases):
            native, fidelity = launcher.calls[index * 2:index * 2 + 2]
            self.assertNotIn(original, json.dumps(native[1], ensure_ascii=False))
            self.assertNotIn("source", native[1]["input"])
            self.assertEqual(fidelity[1]["input"]["source"]["text"], original)
            self.assertNotEqual(native[0].reviewer_agent_id, fidelity[0].reviewer_agent_id)
            self.assertNotEqual(native[0].reviewer_session_id, fidelity[0].reviewer_session_id)


if __name__ == "__main__":
    unittest.main()

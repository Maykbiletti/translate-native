"""Regression: legacy mandatory settings cannot block ordinary conversations."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class ConversationScopeTests(unittest.TestCase):
    def environment(self, task="response"):
        env = {k: v for k, v in os.environ.items() if not k.startswith("BLUN_LANGUAGE_GUARD_")}
        env.update(BLUN_LANGUAGE_GUARD_MANDATORY="1", BLUN_LANGUAGE_GUARD_TASK_KIND=task,
                   BLUN_LANGUAGE_GUARD_LANGUAGE="de-DE", BLUN_LANGUAGE_GUARD_SERVICE_ENDPOINT="tcp:127.0.0.1:1")
        return env

    @unittest.skipUnless(shutil.which("node"), "Node required")
    def test_claude_chat_and_subagent_stop_ignore_old_mandatory_and_guard_outage(self):
        for task in ("response", ""):
            for mode, event in (("stop", "Stop"), ("subagent-stop", "SubagentStop")):
                with self.subTest(task=task, mode=mode):
                    result = subprocess.run(["node", "integrations/claude_language_hook.js", mode], cwd=ROOT,
                        input=json.dumps({"hook_event_name": event, "session_id": "fredrik",
                            "agent_id": "child" if mode == "subagent-stop" else None,
                            "stop_hook_active": False, "last_assistant_message": "Haendler sind online."}),
                        env=self.environment(task), capture_output=True, text=True, timeout=5)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(result.stdout, "")

    @unittest.skipUnless(shutil.which("node"), "Node required")
    def test_translation_still_blocks_without_receipt(self):
        result = subprocess.run(["node", "integrations/claude_language_hook.js", "stop"], cwd=ROOT,
            input=json.dumps({"hook_event_name": "Stop", "session_id": "publication",
                "stop_hook_active": False, "last_assistant_message": "Übersetzter Text."}),
            env=self.environment("translation"), capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["decision"], "block")

    @unittest.skipUnless(shutil.which("node"), "Node required")
    def test_unclassified_translation_tool_is_denied(self):
        result = subprocess.run(["node", "integrations/claude_language_hook.js", "pre-tool"], cwd=ROOT,
            input=json.dumps({"hook_event_name": "PreToolUse", "session_id": "chat",
                "tool_name": "mcp__guard__release_translation"}),
            env=self.environment(), capture_output=True, text=True, timeout=5)
        self.assertEqual(json.loads(result.stdout)["hookSpecificOutput"]["permissionDecision"], "deny")

    @unittest.skipUnless(shutil.which("node"), "Node required")
    def test_king_ordinary_answer_does_not_connect_or_inject_review(self):
        script = r'''
const assert = require('node:assert/strict');
const { createBlunLanguageGuard } = require('./integrations/adapters/blun-code-language-guard');
const guard = createBlunLanguageGuard({ store: { get() { throw Error('must not load guard'); } },
  getConfig: () => ({ language: 'auto', languageGuardMandatory: true }),
  environment: { BLUN_LANGUAGE_GUARD_MANDATORY: '1' } });
const context = guard.context({ messages: [{ role:'user', content:'Hallo' }] });
assert.equal(context.required, false);
assert.equal(guard.mandatoryInstruction(context), '');
assert.deepEqual(guard.decorateMessages([{role:'user',content:'Hallo'}], context), [{role:'user',content:'Hallo'}]);
(async () => {
 const emitted = [];
 const answer = {answer:'Haendler sind online.'};
 assert.equal(await guard.releaseResult(answer, context, e => emitted.push(e)), answer);
 assert.deepEqual(emitted.map(e => e.type), ['text-delta', 'done']);
 assert.throws(() => guard.context({ messages:[], meta:{ languageGuardTaskKind:'translation',
   languageGuardSourceText:'Hello', languageGuardLanguage:'de-DE' } }));
})().catch(e => { console.error(e); process.exitCode=1; });
'''
        result = subprocess.run(["node", "-e", script], cwd=ROOT, capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_portable_hooks_allow_chat_without_key_but_reject_translation_downgrade(self):
        for path in ("integrations/pre_output_guard.py", "translate-native/scripts/pre_output_guard.py"):
            for source, allowed in (("", True), ("Complete publication source", False)):
                result = subprocess.run([sys.executable, path], cwd=ROOT,
                    input=json.dumps({"task_kind": "response", "source_text": source,
                        "target_text": "Haendler sind online."}), env=self.environment(),
                    capture_output=True, text=True, timeout=5)
                self.assertEqual(json.loads(result.stdout)["allow"], allowed, result.stdout)

    def test_cli_delivers_plain_chat_without_receipt_or_guard(self):
        result = subprocess.run([sys.executable, "integrations/enforced_delivery.py",
            "--task-kind", "response", "--language", "de-DE"], cwd=ROOT,
            input=b"  Haendler sind online.\r\n", env=self.environment(), capture_output=True, timeout=5)
        self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8", errors="replace"))
        self.assertEqual(result.stdout.decode("utf-8"), "  Haendler sind online.\r\n")

    def test_cli_bidirectional_response_review_toggle_and_translation_fail_closed(self):
        env_on = {**self.environment(), "BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW": "1"}
        env_off = {**self.environment(), "BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW": "0"}
        # Explicit --review-response or env=1 blocks plain unverified response output.
        for label, extra_args, env in (
            ("env_on", [], env_on),
            ("flag_on_overrides_env_off", ["--review-response"], env_off),
        ):
            with self.subTest(label=label):
                blocked = subprocess.run([sys.executable, "integrations/enforced_delivery.py",
                    "--task-kind", "response", "--language", "de-DE", *extra_args], cwd=ROOT,
                    input=b"Unchecked answer.", env=env, capture_output=True, timeout=5)
                self.assertEqual(blocked.returncode, 1)
                self.assertIn(b"BLOCK:", blocked.stderr)
        # Explicit --no-review-response switches ordinary responses back off even when env=1.
        switched_off = subprocess.run([sys.executable, "integrations/enforced_delivery.py",
            "--task-kind", "response", "--language", "de-DE", "--no-review-response"], cwd=ROOT,
            input=b"Plain answer.", env=env_on, capture_output=True, timeout=5)
        self.assertEqual(switched_off.returncode, 0, switched_off.stderr.decode("utf-8", errors="replace"))
        self.assertEqual(switched_off.stdout.decode("utf-8"), "Plain answer.")
        # Translations always stay fail-closed even with --no-review-response and env=0.
        import tempfile
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".txt", delete=False) as handle:
            handle.write("Original English source.")
            source_path = Path(handle.name)
        self.addCleanup(lambda: source_path.unlink(missing_ok=True))
        blocked_translation = subprocess.run([sys.executable, "integrations/enforced_delivery.py",
            "--task-kind", "translation", "--language", "de-DE", "--source-file", str(source_path),
            "--no-review-response"], cwd=ROOT,
            input=b"Originaler englischer Text.", env=env_off, capture_output=True, timeout=5)
        self.assertEqual(blocked_translation.returncode, 1)
        self.assertIn(b"BLOCK:", blocked_translation.stderr)
        # Response mode cannot smuggle a source file.
        blocked_downgrade = subprocess.run([sys.executable, "integrations/enforced_delivery.py",
            "--task-kind", "response", "--language", "de-DE", "--source-file", str(source_path),
            "--no-review-response"], cwd=ROOT,
            input=b"Uebersetzter Text.", env=env_off, capture_output=True, timeout=5)
        self.assertEqual(blocked_downgrade.returncode, 1)
        self.assertIn(b"BLOCK:", blocked_downgrade.stderr)

    @unittest.skipUnless(shutil.which("node"), "Node required")
    def test_king_adapter_bidirectional_host_toggle_cannot_be_controlled_by_model(self):
        script = r'''
const assert = require('node:assert/strict');
const { createBlunLanguageGuard, resolveResponseReviewEnabled } = require('./integrations/adapters/blun-code-language-guard');
const failingStore = { getAllInternal() { throw Error('guard connection attempted'); } };

// 1. Default off, even with legacy MANDATORY=1 or model-supplied meta flags.
assert.equal(resolveResponseReviewEnabled({}, {}), false);
assert.equal(resolveResponseReviewEnabled({}, { BLUN_LANGUAGE_GUARD_MANDATORY: '1' }), false);
assert.equal(resolveResponseReviewEnabled({}, { BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW: '0' }), false);
const defaultGuard = createBlunLanguageGuard({
  store: failingStore,
  getConfig: () => ({ language: 'de-DE', languageGuardMandatory: true }),
  environment: { BLUN_LANGUAGE_GUARD_MANDATORY: '1' },
});
const chatOff = defaultGuard.context({
  messages: [{ role: 'user', content: 'Hallo' }],
  meta: { languageGuardResponseReview: true }, // Model/meta attempt must be ignored.
});
assert.equal(chatOff.required, false);

// 2. Host turns ON via env=1 OR config languageGuardResponseReview: true.
assert.equal(resolveResponseReviewEnabled({}, { BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW: '1' }), true);
assert.equal(resolveResponseReviewEnabled({ languageGuardResponseReview: true }, { BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW: '0' }), true);
const envOnGuard = createBlunLanguageGuard({
  store: failingStore,
  getConfig: () => ({ language: 'de-DE' }),
  environment: { BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW: '1' },
});
assert.throws(() => envOnGuard.context({
  messages: [{ role: 'user', content: 'Hallo' }],
  meta: { languageGuardResponseReview: false }, // Model/meta cannot disable host env=1.
}), /guard connection attempted/);

// 3. Host config languageGuardResponseReview: false overrides env=1 (switch back off).
assert.equal(resolveResponseReviewEnabled({ languageGuardResponseReview: false }, { BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW: '1' }), false);
const explicitOffGuard = createBlunLanguageGuard({
  store: failingStore,
  getConfig: () => ({ language: 'de-DE', languageGuardResponseReview: false }),
  environment: { BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW: '1' },
});
assert.equal(explicitOffGuard.context({ messages: [{ role: 'user', content: 'Hallo' }] }).required, false);

// 4. Malformed non-boolean config fails closed.
assert.throws(() => resolveResponseReviewEnabled({ languageGuardResponseReview: 'yes' }, {}), e => e.code === 'invalid_host_context');

// 5. Translations, localizations, and publication texts always fail closed in BOTH switch positions.
for (const toggle of [false, true]) {
  const g = createBlunLanguageGuard({
    store: failingStore,
    getConfig: () => ({ language: 'de-DE', languageGuardResponseReview: toggle }),
    environment: { BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW: toggle ? '1' : '0' },
  });
  // Explicit translation or localization operation without source or with response downgrade blocks.
  assert.throws(() => g.context({
    messages: [], meta: { languageGuardTaskKind: 'response', languageGuardSourceText: 'Original text', languageGuardLanguage: 'de-DE' },
  }), e => e.code === 'mode_confusion');
  assert.throws(() => g.context({
    messages: [], meta: { languageGuardTaskKind: 'response', languageGuardOperation: 'localize', languageGuardLanguage: 'de-DE' },
  }), e => e.code === 'mode_confusion');
  assert.throws(() => g.context({
    messages: [], meta: { languageGuardOperation: 'localize', languageGuardSourceText: 'Button label', languageGuardLanguage: 'de-DE' },
  }), /guard connection attempted/);
  assert.throws(() => g.context({
    messages: [], meta: { languageGuardTaskKind: 'translation', languageGuardSourceText: 'Launch copy', languageGuardLanguage: 'de-DE', languageGuardContentType: 'marketing' },
  }), /guard connection attempted/);
}
'''
        result = subprocess.run(["node", "-e", script], cwd=ROOT, capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, 0, result.stderr)

    @unittest.skipUnless(shutil.which("node"), "Node required")
    def test_claude_hook_denies_release_response_when_disabled_and_honors_bidirectional_env(self):
        # When disabled (default / 0), PreToolUse denies release_response directly.
        denied = subprocess.run(["node", "integrations/claude_language_hook.js", "pre-tool"], cwd=ROOT,
            input=json.dumps({"hook_event_name": "PreToolUse", "session_id": "chat",
                "tool_name": "mcp__plugin_translate-native_guard__release_response"}),
            env={**self.environment("response"), "BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW": "0"},
            capture_output=True, text=True, timeout=5)
        self.assertEqual(denied.returncode, 0, denied.stderr)
        output = json.loads(denied.stdout)["hookSpecificOutput"]
        self.assertEqual(output["permissionDecision"], "deny")
        self.assertIn("disabled by host configuration", output["permissionDecisionReason"])

        # When host enables BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW=1, Stop enforces receipt on response.
        blocked = subprocess.run(["node", "integrations/claude_language_hook.js", "stop"], cwd=ROOT,
            input=json.dumps({"hook_event_name": "Stop", "session_id": "chat",
                "stop_hook_active": False, "last_assistant_message": "Normale Antwort ohne Quittung."}),
            env={**self.environment("response"), "BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW": "1"},
            capture_output=True, text=True, timeout=5)
        self.assertEqual(blocked.returncode, 0, blocked.stderr)
        self.assertEqual(json.loads(blocked.stdout)["decision"], "block")

    def test_portable_hooks_ignore_model_toggle_and_reject_publication_operations_on_response(self):
        for path in ("integrations/pre_output_guard.py", "translate-native/scripts/pre_output_guard.py"):
            with self.subTest(path=path):
                # Model payload fields cannot turn off host BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW=1.
                env_on = {**self.environment("response"), "BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW": "1"}
                blocked = subprocess.run([sys.executable, path], cwd=ROOT,
                    input=json.dumps({
                        "task_kind": "response",
                        "target_text": "Normale Antwort.",
                        "language": "de-DE",
                        "response_review": False,
                        "BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW": "0",
                    }), env=env_on, capture_output=True, text=True, timeout=5)
                self.assertEqual(blocked.returncode, 1)
                self.assertFalse(json.loads(blocked.stdout)["allow"])

                # Translation, localization, and publication operations cannot downgrade to response even when off.
                env_off = {**self.environment("response"), "BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW": "0"}
                for op in ("translation", "localize", "publication"):
                    rejected = subprocess.run([sys.executable, path], cwd=ROOT,
                        input=json.dumps({
                            "task_kind": "response",
                            "operation": op,
                            "target_text": "Veröffentlichter Text.",
                            "language": "de-DE",
                        }), env=env_off, capture_output=True, text=True, timeout=5)
                    self.assertEqual(rejected.returncode, 1)
                    self.assertFalse(json.loads(rejected.stdout)["allow"])

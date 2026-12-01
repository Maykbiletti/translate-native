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
  // Explicit publication operations (publish & publication) stay protected in BOTH switch positions.
  for (const pubOp of ['publish', 'publication']) {
    assert.throws(() => g.context({
      messages: [], meta: { languageGuardTaskKind: 'response', languageGuardOperation: pubOp, languageGuardLanguage: 'de-DE' },
    }), e => e.code === 'mode_confusion');
    assert.throws(() => g.context({
      messages: [], meta: { languageGuardOperation: pubOp, languageGuardLanguage: 'de-DE' },
    }), e => e.code === 'invalid_host_context');
    assert.throws(() => g.context({
      messages: [], meta: { languageGuardOperation: pubOp, languageGuardSourceText: 'Release announcement.', languageGuardLanguage: 'de-DE', languageGuardContentType: 'marketing' },
    }), /guard connection attempted/);
    assert.throws(() => g.context({
      messages: [], meta: {
        languageGuardTaskKind: 'rewrite',
        languageGuardOperation: pubOp,
        languageGuardSourceText: 'On tärkeää huomata, että teksti on selkeä.',
        languageGuardLanguage: 'fi-FI',
        languageGuardProfileId: 'native-fi-general-v1',
        languageGuardRequestId: `pub-${pubOp}-${toggle}`,
        languageGuardSessionId: 'pub-session',
        languageGuardSessionEpoch: 'a'.repeat(64),
        languageGuardContentType: 'marketing',
      },
    }), /guard connection attempted/);
  }
}
'''
        result = subprocess.run(["node", "-e", script], cwd=ROOT, capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, 0, result.stderr)

    @unittest.skipUnless(shutil.which("node"), "Node required")
    def test_king_adapter_response_review_end_to_end_with_real_guard_service(self):
        import hashlib
        import importlib.util
        import tempfile
        import threading

        service_path = ROOT / "integrations" / "guard_service.py"
        spec = importlib.util.spec_from_file_location("blun_conv_scope_guard_service", service_path)
        assert spec and spec.loader
        service_module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = service_module
        spec.loader.exec_module(service_module)

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            service_token = "king-e2e-service-token-at-least-32-chars"
            token_path = root / "service.token"
            token_path.write_text(service_token + "\n", encoding="ascii")
            token_path.chmod(0o600)

            class FixtureReviewer:
                def __init__(self) -> None:
                    self.calls: list[tuple[str, str, str]] = []

                def review(self, target, locale, content_type, **_identity):
                    self.calls.append((target, locale, content_type))
                    return {"evidence_sha256": hashlib.sha256(
                        f"fixture-review\0{target}\0{locale}\0{content_type}".encode("utf-8")
                    ).hexdigest()}

            reviewer = FixtureReviewer()
            service = service_module.GuardService(
                root / "signing.key",
                root / "audit.jsonl",
                service_token,
                response_reviewer=reviewer,
            )
            server = service_module._ThreadingTCPServer(
                ("127.0.0.1", 0), service_module._RequestHandler
            )
            server.guard_service = service
            server.socket_path = None
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                endpoint = f"tcp:127.0.0.1:{server.server_address[1]}"
                mcp_script = str(ROOT / "translate-native" / "scripts" / "blun_language_guard.py")
                script = r"""
const assert = require("node:assert/strict");
const { spawnSync } = require("node:child_process");
const { callGuardService } = require("./integrations/adapters/node-language-guard");
const { createBlunLanguageGuard } = require("./integrations/adapters/blun-code-language-guard");

const [endpoint, tokenFile, pythonExe, mcpScript] = process.argv.slice(1);
const store = {
  getAllInternal() {
    return [{ id: "guard-id", name: "blun-language-guard", enabled: true }];
  },
  getSecrets() {
    return {
      BLUN_LANGUAGE_GUARD_SERVICE_ENDPOINT: endpoint,
      BLUN_LANGUAGE_GUARD_SERVICE_TOKEN_FILE: tokenFile,
    };
  },
};

function callRealMcp({ cliArgs = [], envOverrides = {}, requests }) {
  const cleanEnv = Object.fromEntries(
    Object.entries(process.env).filter(([k]) => !k.startsWith("BLUN_LANGUAGE_GUARD_")),
  );
  const env = {
    ...cleanEnv,
    PYTHONUTF8: "1",
    PYTHONIOENCODING: "utf-8",
    BLUN_LANGUAGE_GUARD_SERVICE_ENDPOINT: endpoint,
    BLUN_LANGUAGE_GUARD_SERVICE_TOKEN_FILE: tokenFile,
    ...envOverrides,
  };
  const input = requests.map((req, index) => JSON.stringify({ jsonrpc: "2.0", id: index + 1, ...req })).join("\n") + "\n";
  const proc = spawnSync(pythonExe, ["-I", mcpScript, "serve", ...cliArgs], {
    input,
    env,
    encoding: "utf8",
    timeout: 15000,
  });
  assert.equal(proc.status, 0, proc.stderr || proc.stdout);
  return proc.stdout.trim().split(/\r?\n/).map(line => JSON.parse(line));
}

(async () => {
  const targetA = "Natürlich ist das möglich. Die Prüfung lief über MCP und den isolierten Guard.";
  const targetCancel = "Diese abgebrochene Antwort darf später nicht ausgeliefert werden.";
  const targetB = "Ja, der Umgebungsschalter aktiviert die Sitzungsprüfung sauber.";

  // 0. OFF (default): MCP omits release_response and blocks direct calls; adapter does not call Guard.
  const [offToolsResp, offCallResp] = callRealMcp({
    requests: [
      { method: "tools/list", params: {} },
      { method: "tools/call", params: { name: "release_response", arguments: { target_text: targetA, language: "de-DE" } } },
    ],
  });
  const offToolNames = offToolsResp.result.tools.map(t => t.name);
  assert.ok(!offToolNames.includes("release_response"));
  assert.ok(offToolNames.includes("release_translation"));
  assert.equal(offCallResp.result.isError, true);
  assert.equal(offCallResp.result.structuredContent.reason, "response-review-disabled");

  const defaultOffGuard = createBlunLanguageGuard({
    store,
    getConfig: () => ({ language: "de-DE" }),
    environment: {},
  });
  const defaultOffCtx = defaultOffGuard.context({ messages: [{ role: "user", content: "Hallo" }], channel: "desktop" });
  assert.equal(defaultOffCtx.required, false);
  const plainBefore = { answer: "Standardantwort ohne Prüfung." };
  assert.equal(await defaultOffGuard.releaseResult(plainBefore, defaultOffCtx), plainBefore);

  // 1. ON (config switch + real MCP serve --response-review on):
  //    Calling MCP release_response WITHOUT review_context_token must block fail-closed.
  const [onToolsResp, missingCtxResp] = callRealMcp({
    cliArgs: ["--response-review", "on"],
    requests: [
      { method: "tools/list", params: {} },
      { method: "tools/call", params: { name: "release_response", arguments: { target_text: targetA, language: "de-DE" } } },
    ],
  });
  assert.ok(onToolsResp.result.tools.map(t => t.name).includes("release_response"));
  assert.equal(missingCtxResp.result.isError, true);
  assert.equal(missingCtxResp.result.structuredContent.release_allowed, false);

  // Full host-adapter -> real MCP release_response -> real GuardService -> releaseResult (auto-retires epoch!).
  const configOnGuard = createBlunLanguageGuard({
    store,
    getConfig: () => ({ language: "de-DE", languageGuardResponseReview: true }),
    environment: {},
  });
  const baseCtx = configOnGuard.context({
    messages: [{ role: "user", content: "Klappt das?" }],
    meta: { agentName: "king-agent" },
    channel: "desktop",
  });
  assert.equal(baseCtx.required, true);
  assert.equal(baseCtx.route.taskKind, "response");
  const preparedCtx = await configOnGuard.prepareContext(baseCtx);
  const reviewCtx = await configOnGuard.prepareResponseReview(preparedCtx, targetA);
  const [mcpReleasedA] = callRealMcp({
    cliArgs: ["--response-review", "on"],
    envOverrides: {
      BLUN_LANGUAGE_GUARD_AGENT_ID: preparedCtx.agentId,
      BLUN_LANGUAGE_GUARD_CHANNEL: preparedCtx.channel,
    },
    requests: [{
      method: "tools/call",
      params: {
        name: "release_response",
        arguments: {
          target_text: targetA,
          language: "de-DE",
          content_type: "prose",
          review_context_token: reviewCtx.reviewContextToken,
        },
      },
    }],
  });
  assert.equal(mcpReleasedA.result.isError, false, JSON.stringify(mcpReleasedA));
  const releasedA = mcpReleasedA.result.structuredContent;
  assert.equal(releasedA.release_allowed, true);
  const emittedA = [];
  const deliveredA = await configOnGuard.releaseResult(
    { answer: JSON.stringify({ target_text: targetA, release_token: releasedA.release_token }) },
    preparedCtx,
    event => emittedA.push(event),
  );
  assert.equal(deliveredA.answer, targetA);
  assert.equal(deliveredA.languageGuardVerified, true);
  assert.deepEqual(emittedA.map(e => e.type), ["text-delta", "done"]);
  assert.equal(emittedA[1].answer, targetA);

  // Because releaseResult automatically retired the generated turn epoch on GuardService,
  // replaying the exact same release_token directly at GuardService MUST fail closed (no manual retire!).
  const replayDirect = await callGuardService(endpoint, {
    operation: "authorize_delivery",
    task_kind: "response",
    source_text: "",
    target_text: targetA,
    language: "de-DE",
    release_token: releasedA.release_token,
    content_type: "prose",
    short_text_reviewed: false,
    session_id: preparedCtx.sessionId,
    session_epoch: preparedCtx.sessionEpoch,
    agent_id: preparedCtx.agentId,
    channel: preparedCtx.channel,
  }, { serviceToken: preparedCtx.serviceToken });
  assert.equal(replayDirect.valid, false);
  assert.equal(replayDirect.status, "BLOCK");

  // Tampered output on a fresh turn must be rejected without emitting and retire its epoch.
  const tamperedCtx = await configOnGuard.prepareContext(configOnGuard.context({
    messages: [{ role: "user", content: "Manipulationsprobe" }],
    meta: { agentName: "king-agent" },
    channel: "desktop",
  }));
  const reviewTamper = await configOnGuard.prepareResponseReview(tamperedCtx, targetA);
  const [mcpTamperRelease] = callRealMcp({
    cliArgs: ["--response-review", "on"],
    envOverrides: {
      BLUN_LANGUAGE_GUARD_AGENT_ID: tamperedCtx.agentId,
      BLUN_LANGUAGE_GUARD_CHANNEL: tamperedCtx.channel,
    },
    requests: [{
      method: "tools/call",
      params: {
        name: "release_response",
        arguments: {
          target_text: targetA,
          language: "de-DE",
          content_type: "prose",
          review_context_token: reviewTamper.reviewContextToken,
        },
      },
    }],
  });
  const tamperToken = mcpTamperRelease.result.structuredContent.release_token;
  await assert.rejects(
    () => configOnGuard.releaseResult(
      { answer: JSON.stringify({ target_text: targetA + " manipuliert", release_token: tamperToken }) },
      tamperedCtx,
      () => assert.fail("tampered text must not emit"),
    ),
    error => error.code === "receipt_rejected",
  );

  // Cancelled turn: after releaseResult({ cancelled: true }), an already-signed token can NEVER be delivered.
  const cancelCtx = await configOnGuard.prepareContext(configOnGuard.context({
    messages: [{ role: "user", content: "Abbruch" }],
    meta: { agentName: "king-agent" },
    channel: "desktop",
  }));
  const reviewCancel = await configOnGuard.prepareResponseReview(cancelCtx, targetCancel);
  const [mcpCancelRelease] = callRealMcp({
    cliArgs: ["--response-review", "on"],
    envOverrides: {
      BLUN_LANGUAGE_GUARD_AGENT_ID: cancelCtx.agentId,
      BLUN_LANGUAGE_GUARD_CHANNEL: cancelCtx.channel,
    },
    requests: [{
      method: "tools/call",
      params: {
        name: "release_response",
        arguments: {
          target_text: targetCancel,
          language: "de-DE",
          content_type: "prose",
          review_context_token: reviewCancel.reviewContextToken,
        },
      },
    }],
  });
  const cancelToken = mcpCancelRelease.result.structuredContent.release_token;
  const cancelRes = await configOnGuard.releaseResult({ cancelled: true }, cancelCtx);
  assert.equal(cancelRes.cancelled, true);
  await assert.rejects(
    () => configOnGuard.releaseResult(
      { answer: JSON.stringify({ target_text: targetCancel, release_token: cancelToken }) },
      cancelCtx,
      () => assert.fail("cancelled turn must not emit"),
    ),
    error => error.code === "receipt_rejected",
  );
  const cancelDirect = await callGuardService(endpoint, {
    operation: "authorize_delivery",
    task_kind: "response",
    source_text: "",
    target_text: targetCancel,
    language: "de-DE",
    release_token: cancelToken,
    content_type: "prose",
    short_text_reviewed: false,
    session_id: cancelCtx.sessionId,
    session_epoch: cancelCtx.sessionEpoch,
    agent_id: cancelCtx.agentId,
    channel: cancelCtx.channel,
  }, { serviceToken: cancelCtx.serviceToken });
  assert.equal(cancelDirect.valid, false);

  // Concurrent abort while releaseResult is in flight against the real GuardService must suppress emission.
  const raceBaseCtx = configOnGuard.context({
    messages: [{ role: "user", content: "Abbruch im Flug" }],
    meta: { agentName: "king-agent" },
    channel: "desktop",
  });
  const raceCtx = await configOnGuard.prepareContext(raceBaseCtx);
  const raceReview = await configOnGuard.prepareResponseReview(raceCtx, targetCancel);
  const [mcpRaceRelease] = callRealMcp({
    cliArgs: ["--response-review", "on"],
    envOverrides: {
      BLUN_LANGUAGE_GUARD_AGENT_ID: raceCtx.agentId,
      BLUN_LANGUAGE_GUARD_CHANNEL: raceCtx.channel,
    },
    requests: [{
      method: "tools/call",
      params: {
        name: "release_response",
        arguments: {
          target_text: targetCancel,
          language: "de-DE",
          content_type: "prose",
          review_context_token: raceReview.reviewContextToken,
        },
      },
    }],
  });
  const raceToken = mcpRaceRelease.result.structuredContent.release_token;
  const raceEmitted = [];
  const inFlightRelease = configOnGuard.releaseResult(
    { answer: JSON.stringify({ target_text: targetCancel, release_token: raceToken }) },
    raceCtx,
    event => raceEmitted.push(event),
  );
  // Fire abort immediately while authorize_delivery / consume_delivery is still in flight on loopback TCP.
  const midFlightAbort = configOnGuard.retireContext(raceBaseCtx);
  await assert.rejects(
    () => inFlightRelease,
    error => ["receipt_rejected", "delivery_rejected"].includes(error.code),
  );
  const midFlightAbortResult = await midFlightAbort;
  assert.equal(midFlightAbortResult.locallyBlocked, true);
  assert.deepEqual(raceEmitted, []);

  // Additional turns without meta.sessionId must reuse the single instance session ID.
  for (let i = 0; i < 3; i += 1) {
    const loopCtx = await configOnGuard.prepareContext(configOnGuard.context({
      messages: [{ role: "user", content: `Runde ${i}` }],
      meta: { agentName: "king-agent" },
      channel: "desktop",
    }));
    assert.equal(loopCtx.sessionId, preparedCtx.sessionId);
    const loopRetire = await configOnGuard.retireContext(loopCtx);
    assert.equal(loopRetire.retired, true);
  }

  // 2. Host environment switch ON with explicit host sessionId + sessionEpoch + explicit retireContext.
  const envOnGuard = createBlunLanguageGuard({
    store,
    getConfig: () => ({ language: "de-DE" }),
    environment: { BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW: "1" },
  });
  const hostEpoch = "b".repeat(64);
  const envCtx = envOnGuard.context({
    messages: [{ role: "user", content: "Status?" }],
    meta: { sessionId: "king-host-session", languageGuardSessionEpoch: hostEpoch, agentName: "king-agent" },
    channel: "telegram",
  });
  assert.equal(envCtx.required, true);
  const reviewCtxB = await envOnGuard.prepareResponseReview(envCtx, targetB);
  const [mcpReleasedB] = callRealMcp({
    envOverrides: {
      BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW: "1",
      BLUN_LANGUAGE_GUARD_AGENT_ID: envCtx.agentId,
      BLUN_LANGUAGE_GUARD_CHANNEL: envCtx.channel,
    },
    requests: [{
      method: "tools/call",
      params: {
        name: "release_response",
        arguments: {
          target_text: targetB,
          language: "de-DE",
          content_type: "prose",
          review_context_token: reviewCtxB.reviewContextToken,
        },
      },
    }],
  });
  assert.equal(mcpReleasedB.result.isError, false, JSON.stringify(mcpReleasedB));
  const releasedB = mcpReleasedB.result.structuredContent;
  const deliveredB = await envOnGuard.releaseResult(
    { answer: JSON.stringify({ target_text: targetB, release_token: releasedB.release_token }) },
    envCtx,
  );
  assert.equal(deliveredB.answer, targetB);
  assert.equal(deliveredB.languageGuardVerified, true);
  const hostRetired = await envOnGuard.retireContext(envCtx);
  assert.equal(hostRetired.retired, true);
  await assert.rejects(
    () => envOnGuard.releaseResult(
      { answer: JSON.stringify({ target_text: targetB, release_token: releasedB.release_token }) },
      envCtx,
      () => assert.fail("host-retired session must not emit"),
    ),
    error => error.code === "receipt_rejected",
  );

  // 3. BACK TO OFF: CLI --response-review off and host config false override env=1; publish/publication stay fail-closed.
  const [backOffToolsResp] = callRealMcp({
    cliArgs: ["--response-review", "off"],
    envOverrides: { BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW: "1" },
    requests: [{ method: "tools/list", params: {} }],
  });
  assert.ok(!backOffToolsResp.result.tools.map(t => t.name).includes("release_response"));
  const switchedOffGuard = createBlunLanguageGuard({
    store,
    getConfig: () => ({ language: "de-DE", languageGuardResponseReview: false }),
    environment: { BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW: "1" },
  });
  const offCtx = switchedOffGuard.context({
    messages: [{ role: "user", content: "Kurzantwort" }],
    channel: "desktop",
  });
  assert.equal(offCtx.required, false);
  const plainAfter = { answer: "Ungeprüfte Standardantwort nach Rückschaltung." };
  assert.equal(await switchedOffGuard.releaseResult(plainAfter, offCtx), plainAfter);
  assert.throws(() => switchedOffGuard.context({
    messages: [], meta: { languageGuardTaskKind: "response", languageGuardOperation: "publish", languageGuardLanguage: "de-DE" },
  }), error => error.code === "mode_confusion");
  assert.throws(() => switchedOffGuard.context({
    messages: [], meta: { languageGuardTaskKind: "response", languageGuardOperation: "publication", languageGuardLanguage: "de-DE" },
  }), error => error.code === "mode_confusion");

  process.stdout.write(JSON.stringify({
    ok: true,
    tokenA: releasedA.release_token,
    tokenB: releasedB.release_token,
    defaultSessionId: preparedCtx.sessionId,
    retiredEpochs: [preparedCtx.sessionEpoch, tamperedCtx.sessionEpoch, cancelCtx.sessionEpoch, hostEpoch],
  }));
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
"""
                result = subprocess.run(
                    ["node", "-e", script, endpoint, str(token_path), sys.executable, mcp_script],
                    cwd=ROOT,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    timeout=30,
                )
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                payload = json.loads(result.stdout)
                self.assertTrue(payload["ok"])
                # 5 real MCP release_response calls: targetA, tamperProbe, cancelledTurn, inFlightRace, targetB.
                self.assertEqual(len(reviewer.calls), 5)
                # Constant session IDs on adapter side: 1 defaultSessionId + 1 king-host-session.
                # Note: guard_service.py itself retains per-epoch replay hashes inside
                # session_epoch_history for process lifetime (untouched in PR #36).
                self.assertEqual(len(service.session_epochs), 2)
                self.assertEqual(len(service.session_epoch_history), 2)
                # Zero turn epochs remain active (all replaced by retirement tombstones).
                active_epoch_hashes = set(service.session_epochs.values())
                for retired_epoch in payload["retiredEpochs"]:
                    self.assertNotIn(
                        hashlib.sha256(retired_epoch.encode("utf-8")).hexdigest(),
                        active_epoch_hashes,
                    )
                records = [
                    json.loads(line)
                    for line in (root / "audit.jsonl").read_text(encoding="utf-8").splitlines()
                ]
                events = [record["event"] for record in records]
                self.assertIn("authorize-delivery", events)
                self.assertIn("consume-delivery", events)
                self.assertNotIn("verify", events)
                raw_audit = json.dumps(records, ensure_ascii=False)
                self.assertNotIn("Natürlich ist das möglich.", raw_audit)
                self.assertNotIn(payload["tokenA"], raw_audit)
                self.assertNotIn(payload["tokenB"], raw_audit)
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=2)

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

"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const net = require("node:net");
const os = require("node:os");
const path = require("node:path");
const {
  bootstrapLanguageGuardMcp,
  createBlunLanguageGuard,
  loadLegacyGuardConfig,
  readProtectedLegacyConfig,
  readProtectedServiceToken,
  resolveLanguage,
} = require("../integrations/adapters/blun-code-language-guard");

const temporary = fs.mkdtempSync(path.join(os.tmpdir(), "blun-code-guard-"));
const tokenFile = path.join(temporary, "service.token");
fs.writeFileSync(tokenFile, "service-token-with-at-least-32-characters\n", { mode: 0o600 });
assert.equal(readProtectedServiceToken(tokenFile), "service-token-with-at-least-32-characters");
if (process.platform !== "win32") {
  const linkedToken = path.join(temporary, "linked-service.token");
  fs.symlinkSync(tokenFile, linkedToken);
  assert.throws(() => readProtectedServiceToken(linkedToken), /regular file/);
  const hardlinkedToken = path.join(temporary, "hardlinked-service.token");
  fs.linkSync(tokenFile, hardlinkedToken);
  assert.throws(() => readProtectedServiceToken(tokenFile), /hard links/);
  fs.unlinkSync(hardlinkedToken);

  const stableTokenStats = fs.statSync(tokenFile);
  const relinkedTokenStats = new Proxy(stableTokenStats, {
    get(target, property) {
      if (property === "nlink") return target.nlink + 1;
      const value = Reflect.get(target, property);
      return typeof value === "function" ? value.bind(target) : value;
    },
  });
  const originalTokenFstatSync = fs.fstatSync;
  let tokenFstatCalls = 0;
  fs.fstatSync = (...args) => {
    const details = originalTokenFstatSync(...args);
    if (details.isDirectory()) return details;
    return ++tokenFstatCalls === 1 ? stableTokenStats : relinkedTokenStats;
  };
  try {
    assert.throws(() => readProtectedServiceToken(tokenFile), /changed while reading/);
  } finally {
    fs.fstatSync = originalTokenFstatSync;
  }

  const tokenTarget = path.join(temporary, "service-token-target");
  fs.mkdirSync(tokenTarget, { mode: 0o700 });
  fs.copyFileSync(tokenFile, path.join(tokenTarget, "service.token"));
  const linkedTokenDirectory = path.join(temporary, "linked-service-token-directory");
  fs.symlinkSync(tokenTarget, linkedTokenDirectory, "dir");
  assert.throws(
    () => readProtectedServiceToken(path.join(linkedTokenDirectory, "service.token")),
    /directory cannot be opened safely/
  );

  const writableTokenDirectory = path.join(temporary, "writable-service-token-directory");
  fs.mkdirSync(writableTokenDirectory, { mode: 0o700 });
  const writableToken = path.join(writableTokenDirectory, "service.token");
  fs.copyFileSync(tokenFile, writableToken);
  fs.chmodSync(writableTokenDirectory, 0o777);
  try {
    assert.throws(
      () => readProtectedServiceToken(writableToken),
      /directory is writable outside its owner/
    );
  } finally {
    fs.chmodSync(writableTokenDirectory, 0o700);
  }

  const missingToken = path.join(temporary, "missing-service-token", "config", "service.token");
  assert.throws(() => readProtectedServiceToken(missingToken));
  assert(!fs.existsSync(path.dirname(missingToken)), "read-only token checks must not create paths");

  const trustedTokenDirectory = path.join(temporary, "trusted-service-token-directory");
  const replacementTokenDirectory = path.join(temporary, "replacement-service-token-directory");
  fs.mkdirSync(trustedTokenDirectory, { mode: 0o700 });
  fs.mkdirSync(replacementTokenDirectory, { mode: 0o700 });
  const originalToken = "b".repeat(64);
  const replacementToken = "c".repeat(64);
  const exchangedToken = path.join(trustedTokenDirectory, "service.token");
  fs.writeFileSync(exchangedToken, `${originalToken}\n`, { mode: 0o600 });
  fs.writeFileSync(
    path.join(replacementTokenDirectory, "service.token"),
    `${replacementToken}\n`,
    { mode: 0o600 }
  );
  const originalExchangeLstatSync = fs.lstatSync;
  const originalExchangeOpenSync = fs.openSync;
  let exchangedTokenDirectory = false;
  let restoredTokenDirectory = false;
  fs.lstatSync = (candidate, ...options) => {
    const details = originalExchangeLstatSync(candidate, ...options);
    if (path.basename(candidate) === path.basename(exchangedToken) && !exchangedTokenDirectory) {
      fs.renameSync(trustedTokenDirectory, `${trustedTokenDirectory}-old`);
      fs.renameSync(replacementTokenDirectory, trustedTokenDirectory);
      exchangedTokenDirectory = true;
    }
    return details;
  };
  fs.openSync = (candidate, ...options) => {
    const descriptor = originalExchangeOpenSync(candidate, ...options);
    if (path.basename(candidate) === path.basename(exchangedToken)
        && exchangedTokenDirectory && !restoredTokenDirectory) {
      fs.renameSync(trustedTokenDirectory, `${trustedTokenDirectory}-replacement`);
      fs.renameSync(`${trustedTokenDirectory}-old`, trustedTokenDirectory);
      restoredTokenDirectory = true;
    }
    return descriptor;
  };
  try {
    assert.equal(readProtectedServiceToken(exchangedToken), originalToken);
  } finally {
    fs.lstatSync = originalExchangeLstatSync;
    fs.openSync = originalExchangeOpenSync;
  }
  assert.equal(
    fs.readFileSync(path.join(`${trustedTokenDirectory}-replacement`, "service.token"), "utf8"),
    `${replacementToken}\n`
  );
}

const protectedHome = path.join(temporary, "protected-home");
const protectedDir = path.join(protectedHome, ".blun");
const protectedConfig = path.join(protectedDir, "mcp.json");
fs.mkdirSync(protectedDir, { recursive: true });
const protectedPayload = JSON.stringify({
  mcpServers: {
    "blun-language-guard": {
      command: "python3",
      args: ["guard.py", "serve"],
      env: {
        BLUN_LANGUAGE_GUARD_SERVICE_ENDPOINT: "tcp:127.0.0.1:47631",
        BLUN_LANGUAGE_GUARD_SERVICE_TOKEN_FILE: tokenFile,
      },
    },
  },
});
fs.writeFileSync(protectedConfig, protectedPayload, { mode: 0o600 });
assert.equal(loadLegacyGuardConfig(protectedHome).endpoint, "tcp:127.0.0.1:47631");

const stableStats = fs.statSync(protectedConfig);
const changedStats = new Proxy(stableStats, {
  get(target, property) {
    if (property === "mtimeMs") return target.mtimeMs + 1;
    const value = Reflect.get(target, property);
    return typeof value === "function" ? value.bind(target) : value;
  },
});
const originalFstatSync = fs.fstatSync;
let fstatCalls = 0;
fs.fstatSync = (...args) => {
  const details = originalFstatSync(...args);
  if (details.isDirectory()) return details;
  return ++fstatCalls === 1 ? stableStats : changedStats;
};
try {
  assert.throws(() => readProtectedLegacyConfig(protectedConfig), /changed while reading/);
} finally {
  fs.fstatSync = originalFstatSync;
}

const oversizedHome = path.join(temporary, "oversized-home");
fs.mkdirSync(path.join(oversizedHome, ".blun"), { recursive: true });
fs.writeFileSync(path.join(oversizedHome, ".blun", "mcp.json"), "x".repeat(1024 * 1024 + 1), { mode: 0o600 });
assert.throws(() => loadLegacyGuardConfig(oversizedHome), /size limit/);

const malformedHome = path.join(temporary, "malformed-home");
fs.mkdirSync(path.join(malformedHome, ".blun"), { recursive: true });
fs.writeFileSync(
  path.join(malformedHome, ".blun", "mcp.json"),
  JSON.stringify({ mcpServers: [] }),
  { mode: 0o600 },
);
assert.throws(() => loadLegacyGuardConfig(malformedHome), /mcpServers must be an object/);

if (process.platform !== "win32") {
  const linkedHome = path.join(temporary, "linked-home");
  fs.mkdirSync(path.join(linkedHome, ".blun"), { recursive: true });
  fs.symlinkSync(protectedConfig, path.join(linkedHome, ".blun", "mcp.json"));
  assert.throws(() => loadLegacyGuardConfig(linkedHome), /regular file/);

  const hardlinkedHome = path.join(temporary, "hardlinked-home");
  fs.mkdirSync(path.join(hardlinkedHome, ".blun"), { recursive: true });
  const hardlinkSource = path.join(temporary, "hardlink-source.json");
  fs.writeFileSync(hardlinkSource, protectedPayload, { mode: 0o600 });
  fs.linkSync(hardlinkSource, path.join(hardlinkedHome, ".blun", "mcp.json"));
  assert.throws(() => loadLegacyGuardConfig(hardlinkedHome), /hard links/);

  const writableHome = path.join(temporary, "writable-home");
  fs.mkdirSync(path.join(writableHome, ".blun"), { recursive: true });
  const writableConfig = path.join(writableHome, ".blun", "mcp.json");
  fs.writeFileSync(writableConfig, protectedPayload, { mode: 0o622 });
  fs.chmodSync(writableConfig, 0o622);
  assert.throws(() => loadLegacyGuardConfig(writableHome), /writable outside/);

  const configTarget = path.join(temporary, "legacy-config-target");
  fs.mkdirSync(configTarget, { mode: 0o700 });
  fs.copyFileSync(protectedConfig, path.join(configTarget, "mcp.json"));
  const linkedParentHome = path.join(temporary, "linked-config-parent-home");
  fs.mkdirSync(linkedParentHome, { mode: 0o700 });
  fs.symlinkSync(configTarget, path.join(linkedParentHome, ".blun"), "dir");
  assert.throws(
    () => loadLegacyGuardConfig(linkedParentHome),
    /directory cannot be opened safely/
  );

  const writableParentHome = path.join(temporary, "writable-config-parent-home");
  const writableParent = path.join(writableParentHome, ".blun");
  fs.mkdirSync(writableParent, { recursive: true, mode: 0o700 });
  fs.writeFileSync(path.join(writableParent, "mcp.json"), protectedPayload, { mode: 0o600 });
  fs.chmodSync(writableParent, 0o777);
  try {
    assert.throws(
      () => loadLegacyGuardConfig(writableParentHome),
      /directory is writable outside its owner/
    );
  } finally {
    fs.chmodSync(writableParent, 0o700);
  }

  const missingConfigHome = path.join(temporary, "missing-config-home");
  fs.mkdirSync(missingConfigHome, { mode: 0o700 });
  assert.equal(loadLegacyGuardConfig(missingConfigHome), null);
  assert(!fs.existsSync(path.join(missingConfigHome, ".blun")), "read-only config checks must not create paths");

  const trustedConfigHome = path.join(temporary, "trusted-config-home");
  const replacementConfigHome = path.join(temporary, "replacement-config-home");
  const trustedConfigDirectory = path.join(trustedConfigHome, ".blun");
  const replacementConfigDirectory = path.join(replacementConfigHome, ".blun");
  fs.mkdirSync(trustedConfigDirectory, { recursive: true, mode: 0o700 });
  fs.mkdirSync(replacementConfigDirectory, { recursive: true, mode: 0o700 });
  const exchangedConfig = path.join(trustedConfigDirectory, "mcp.json");
  const replacementPayload = JSON.stringify({ mcpServers: { replacement: { command: "false" } } });
  fs.writeFileSync(exchangedConfig, protectedPayload, { mode: 0o600 });
  fs.writeFileSync(
    path.join(replacementConfigDirectory, "mcp.json"),
    replacementPayload,
    { mode: 0o600 }
  );
  const originalExchangeLstatSync = fs.lstatSync;
  const originalExchangeOpenSync = fs.openSync;
  let exchangedConfigDirectory = false;
  let restoredConfigDirectory = false;
  fs.lstatSync = (candidate, ...options) => {
    const details = originalExchangeLstatSync(candidate, ...options);
    if (path.basename(candidate) === path.basename(exchangedConfig) && !exchangedConfigDirectory) {
      fs.renameSync(trustedConfigDirectory, `${trustedConfigDirectory}-old`);
      fs.renameSync(replacementConfigDirectory, trustedConfigDirectory);
      exchangedConfigDirectory = true;
    }
    return details;
  };
  fs.openSync = (candidate, ...options) => {
    const descriptor = originalExchangeOpenSync(candidate, ...options);
    if (path.basename(candidate) === path.basename(exchangedConfig)
        && exchangedConfigDirectory && !restoredConfigDirectory) {
      fs.renameSync(trustedConfigDirectory, `${trustedConfigDirectory}-replacement`);
      fs.renameSync(`${trustedConfigDirectory}-old`, trustedConfigDirectory);
      restoredConfigDirectory = true;
    }
    return descriptor;
  };
  try {
    assert.equal(readProtectedLegacyConfig(exchangedConfig), protectedPayload);
  } finally {
    fs.lstatSync = originalExchangeLstatSync;
    fs.openSync = originalExchangeOpenSync;
  }
  assert.equal(
    fs.readFileSync(path.join(`${trustedConfigDirectory}-replacement`, "mcp.json"), "utf8"),
    replacementPayload
  );
}
const records = [];
const store = {
  servers: [],
  getAllInternal() { return this.servers.map(item => ({ ...item })); },
  getSecrets(id) { return this.servers.find(item => item.id === id)?.secrets || {}; },
  save(payload) {
    const secrets = Object.fromEntries(payload.secretText.split("\n").map(line => line.split(/=(.*)/s).slice(0, 2)));
    const item = { ...payload, id: "guard-id", secrets };
    this.servers.push(item);
    return { ok: true, savedId: item.id };
  },
};

if (process.platform !== "win32") {
  const unsafeHome = path.join(temporary, "unsafe-bootstrap-home");
  fs.mkdirSync(path.join(unsafeHome, ".blun"), { recursive: true });
  fs.symlinkSync(protectedConfig, path.join(unsafeHome, ".blun", "mcp.json"));
  const unsafeStore = { ...store, servers: [] };
  assert.throws(
    () => bootstrapLanguageGuardMcp({ userHome: unsafeHome, store: unsafeStore }),
    error => error instanceof Error && error.code === "guard_unavailable",
  );
  assert.equal(unsafeStore.servers.length, 0, "unsafe legacy state must block before store mutation");
}

const registeredEpochs = new Map();
const rewriteGrants = new Set();
const responseGrants = new Map();
let responseGrantCounter = 0;
let pauseNextResponseConsume = null;
let pauseNextRegister = null;
let pauseNextRetireReply = null;
let failNextRetireMode = null; // "reject" | "disconnect" | null
const server = net.createServer(socket => {
  let raw = "";
  socket.setEncoding("utf8");
  socket.on("data", chunk => {
    raw += chunk;
    if (!raw.includes("\n")) return;
    const request = JSON.parse(raw.split("\n", 1)[0]);
    records.push(request);
    let response;
    if (request.operation === "register_session_epoch") {
      const completeRegister = () => {
        registeredEpochs.set(request.session_id, request.session_epoch);
        socket.end(`${JSON.stringify({ status: "PASS", registered: true })}\n`);
      };
      if (pauseNextRegister) {
        const hook = pauseNextRegister;
        pauseNextRegister = null;
        hook(completeRegister);
        return;
      }
      completeRegister();
      return;
    } else if (request.operation === "retire_session_epoch") {
      if (failNextRetireMode === "disconnect") {
        failNextRetireMode = null;
        socket.destroy();
        return;
      }
      if (failNextRetireMode === "reject") {
        failNextRetireMode = null;
        socket.end(`${JSON.stringify({ status: "BLOCK", retired: false })}\n`);
        return;
      }
      const active = registeredEpochs.get(request.session_id) === request.session_epoch;
      if (active) registeredEpochs.set(request.session_id, `retired-${records.length}`);
      response = { status: active ? "PASS" : "BLOCK", retired: active };
      if (pauseNextRetireReply) {
        const hook = pauseNextRetireReply;
        pauseNextRetireReply = null;
        hook(() => socket.end(`${JSON.stringify(response)}\n`));
        return;
      }
    } else if (request.operation === "prepare_response_review") {
      const valid = registeredEpochs.get(request.session_id) === request.session_epoch
        && request.task_kind === "response" && Boolean(request.target_text);
      response = {
        status: valid ? "PASS" : "BLOCK",
        ...(valid
          ? { review_context_token: "fixture-response-review-context", expires_in: 180 }
          : { error: "session epoch is not current" }),
      };
    } else if (request.operation === "prepare_rewrite_context") {
      const valid = registeredEpochs.get(request.session_id) === request.session_epoch
        && request.profile_id === "native-fi-general-v1";
      response = { status: valid ? "PASS" : "BLOCK",
        ...(valid ? { rewrite_context_token: "fixture-rewrite-context" }
          : { error: registeredEpochs.has(request.session_id)
            ? "rewrite profile unavailable or locale mismatch" : "session epoch is not current" }) };
    } else if (request.operation === "authorize_delivery" && request.task_kind === "rewrite") {
      const valid = request.release_token === "valid" && request.profile_id === "native-fi-general-v1"
        && request.request_id === "document-42-revision-1";
      if (valid) rewriteGrants.add("blun-rewrite-grant");
      response = { valid, ...(valid ? { delivery_grant: "blun-rewrite-grant" } : {}) };
    } else if (request.operation === "consume_delivery" && request.task_kind === "rewrite") {
      const valid = rewriteGrants.delete(request.delivery_grant)
        && request.profile_id === "native-fi-general-v1"
        && request.request_id === "document-42-revision-1";
      response = { valid, version: "6.3.0" };
    } else if (request.operation === "authorize_delivery" && request.task_kind === "response") {
      const valid = request.release_token === "valid"
        && registeredEpochs.get(request.session_id) === request.session_epoch
        && Boolean(request.agent_id) && Boolean(request.channel);
      if (valid) {
        const grant = `blun-response-grant-${++responseGrantCounter}`;
        responseGrants.set(grant, {
          target_text: request.target_text,
          session_id: request.session_id,
          session_epoch: request.session_epoch,
          agent_id: request.agent_id,
          channel: request.channel,
        });
        response = { valid: true, status: "PASS", delivery_grant: grant, expires_in: 600 };
      } else {
        response = { valid: false, status: "BLOCK", checks: { response_context_current: false } };
      }
    } else if (request.operation === "consume_delivery" && request.task_kind === "response") {
      const expected = responseGrants.get(request.delivery_grant);
      const valid = Boolean(expected)
        && expected.target_text === request.target_text
        && expected.session_id === request.session_id
        && expected.session_epoch === request.session_epoch
        && expected.agent_id === request.agent_id
        && expected.channel === request.channel;
      if (expected) responseGrants.delete(request.delivery_grant);
      response = { valid, status: valid ? "PASS" : "BLOCK", version: "6.3.0" };
      if (pauseNextResponseConsume) {
        const hook = pauseNextResponseConsume;
        pauseNextResponseConsume = null;
        hook(() => socket.end(`${JSON.stringify(response)}\n`));
        return;
      }
    } else if (request.operation === "verify" && request.task_kind === "response") {
      response = { valid: false, status: "BLOCK", checks: { response_delivery_authorization_required: false } };
    } else {
      response = { valid: request.release_token === "valid", version: "6.3.0" };
    }
    socket.end(`${JSON.stringify(response)}\n`);
  });
});

server.listen(0, "127.0.0.1", async () => {
  try {
    const endpoint = `tcp:127.0.0.1:${server.address().port}`;
    const legacyDir = path.join(temporary, ".blun");
    fs.mkdirSync(legacyDir);
    fs.writeFileSync(path.join(legacyDir, "mcp.json"), JSON.stringify({
      mcpServers: {
        "blun-language-guard": {
          command: "python3",
          args: ["guard.py", "serve"],
          env: {
            BLUN_LANGUAGE_GUARD_SERVICE_ENDPOINT: endpoint,
            BLUN_LANGUAGE_GUARD_SERVICE_TOKEN_FILE: tokenFile,
          },
        },
      },
    }));
    assert.equal(bootstrapLanguageGuardMcp({ userHome: temporary, store }).installed, true);
    assert.equal(bootstrapLanguageGuardMcp({ userHome: temporary, store }).reason, "already-installed");

    const guard = createBlunLanguageGuard({ store, getConfig: () => ({ language: "de-DE", languageGuardResponseReview: true }), environment: {} });
    assert.equal(guard.mandatory, true);
    assert.equal(guard.mandatoryScope, "publication");
    const context = guard.context({ messages: [{ role: "user", content: "Antworte bitte." }], meta: {}, channel: "desktop" });
    assert.equal(context.route.language, "de-DE");
    assert.equal(context.languageSource, "config.language");
    assert.match(guard.mandatoryInstruction(context), /Pass language exactly as "de-DE"/);
    const responseWithGenericSession = guard.context({
      messages: [{ role: "user", content: "Antworte bitte." }],
      meta: { sessionId: "ordinary-chat-session" }, channel: "desktop",
    });
    assert.equal(responseWithGenericSession.route.taskKind, "response");

    const telegramContext = guard.context({
      messages: [{ role: "user", content: "Antworte bitte." }],
      meta: { telegram: { senderLanguageCode: "en" } },
      channel: "telegram",
    });
    assert.equal(telegramContext.route.language, "de-DE", "Telegram UI language must not override the configured response language");
    assert.equal(telegramContext.languageSource, "config.language");

    const explicitContext = guard.context({
      messages: [{ role: "user", content: "Svara på svenska." }],
      meta: { languageGuardLanguage: "sv-SE", telegram: { senderLanguageCode: "en" } },
      channel: "telegram",
    });
    assert.equal(explicitContext.route.language, "sv-SE");
    assert.equal(explicitContext.languageSource, "meta.languageGuardLanguage");
    assert.deepEqual(
      resolveLanguage({ telegram: { conversationLanguage: "ca-ES", senderLanguageCode: "en" } }, {}),
      { language: "ca-ES", source: "meta.telegram.conversationLanguage" },
    );
    const events = [];
    const buffered = guard.bufferedEmitter(event => events.push(event));
    buffered({ type: "text-delta", delta: "secret draft" });
    buffered({ type: "tool-start", name: "release_response" });
    assert.deepEqual(events, [{ type: "tool-start", name: "release_response" }]);

    const preparedResponseContext = await guard.prepareContext(context);
    const preparedReview = await guard.prepareResponseReview(
      preparedResponseContext,
      "Natürlich ist das möglich.",
    );
    assert.equal(preparedReview.reviewContextToken, "fixture-response-review-context");
    const released = await guard.releaseResult({
      answer: JSON.stringify({ target_text: "Natürlich ist das möglich.", release_token: "valid" }),
    }, preparedResponseContext, event => events.push(event));
    assert.equal(released.answer, "Natürlich ist das möglich.");
    assert.equal(released.languageGuardVerified, true);
    assert.equal(released.languageGuard.languageSource, "config.language");
    assert.deepEqual(
      records.slice(-3).map(request => request.operation),
      ["authorize_delivery", "consume_delivery", "retire_session_epoch"],
    );
    assert.equal(records.at(-2).task_kind, "response");
    assert.equal(records.at(-2).service_token, "service-token-with-at-least-32-characters");
    assert.ok(!JSON.stringify(events).includes("secret draft"));

    // Replay of the retired turn context must fail closed without emitting.
    await assert.rejects(() => guard.releaseResult(
      { answer: JSON.stringify({ target_text: "Natürlich ist das möglich.", release_token: "valid" }) },
      preparedResponseContext,
      () => assert.fail("retired context must not emit"),
    ), error => error.code === "receipt_rejected");

    // Tampered token on a fresh turn must fail closed and retire its epoch.
    const tamperedContext = await guard.prepareContext(guard.context({
      messages: [{ role: "user", content: "Noch eine Frage." }], meta: {}, channel: "desktop",
    }));
    await assert.rejects(() => guard.releaseResult(
      { answer: JSON.stringify({ target_text: "Manipuliert", release_token: "wrong" }) },
      tamperedContext,
      () => assert.fail("blocked text must not emit"),
    ));
    assert.equal(records.at(-1).operation, "retire_session_epoch");

    // Cancelled turn must retire its epoch so an old token cannot be delivered later.
    const cancelledContext = await guard.prepareContext(guard.context({
      messages: [{ role: "user", content: "Abbruch-Test." }], meta: {}, channel: "desktop",
    }));
    const cancelled = await guard.releaseResult({ cancelled: true }, cancelledContext);
    assert.equal(cancelled.cancelled, true);
    assert.equal(records.at(-1).operation, "retire_session_epoch");
    await assert.rejects(() => guard.releaseResult(
      { answer: JSON.stringify({ target_text: "Alte Antwort.", release_token: "valid" }) },
      cancelledContext,
      () => assert.fail("cancelled turn must not emit"),
    ), error => error.code === "receipt_rejected");

    // P1 race test: abort arriving WHILE consume_delivery is in flight must suppress
    // emission even if cancel uses the pre-prepare baseContext reference.
    const raceBase = guard.context({
      messages: [{ role: "user", content: "Abbruch während Freigabe." }], meta: {}, channel: "desktop",
    });
    const racePrepared = await guard.prepareContext(raceBase);
    let resumeConsume = null;
    const consumeReached = new Promise(resolve => {
      pauseNextResponseConsume = resume => {
        resumeConsume = resume;
        resolve();
      };
    });
    const raceEmitted = [];
    const inFlightDelivery = guard.releaseResult(
      { answer: JSON.stringify({ target_text: "Darf nach Abbruch nicht erscheinen.", release_token: "valid" }) },
      racePrepared,
      event => raceEmitted.push(event),
    );
    await consumeReached;
    // Concurrent second releaseResult while the first is in flight must also fail closed.
    await assert.rejects(() => guard.releaseResult(
      { answer: JSON.stringify({ target_text: "Doppelte Ausgabe.", release_token: "valid" }) },
      racePrepared,
      () => assert.fail("concurrent duplicate delivery must not emit"),
    ), error => error.code === "receipt_rejected");
    // Now abort mid-flight via the original baseContext before consume_delivery resolves!
    const midFlightAbort = await guard.retireContext(raceBase);
    assert.equal(midFlightAbort.retired, true);
    assert.equal(midFlightAbort.locallyBlocked, true);
    resumeConsume();
    await assert.rejects(() => inFlightDelivery, error => error.code === "receipt_rejected");
    assert.deepEqual(raceEmitted, [], "no delta or done event may emit after mid-flight abort");

    // P2 failed-retire tests: local lock must stay active while Guard-confirmed retirement
    // must NOT falsely report retired: true after disconnect or rejection.
    const disconnectCtx = await guard.prepareContext(guard.context({
      messages: [{ role: "user", content: "Netzwerkfehler beim Widerruf." }], meta: {}, channel: "desktop",
    }));
    failNextRetireMode = "disconnect";
    await assert.rejects(() => guard.retireContext(disconnectCtx), error => error.code === "guard_unavailable");
    // Even before Guard confirms retirement, local delivery is already blocked fail-closed.
    await assert.rejects(() => guard.releaseResult(
      { answer: JSON.stringify({ target_text: "Gesperrt.", release_token: "valid" }) },
      disconnectCtx,
      () => assert.fail("locally locked context must not emit"),
    ), error => error.code === "receipt_rejected");
    // Retry now reaches GuardService and receives real confirmation (not cached false positive).
    const disconnectRetry = await guard.retireContext(disconnectCtx);
    assert.equal(disconnectRetry.retired, true);
    assert.equal(disconnectRetry.locallyBlocked, true);

    const rejectCtx = await guard.prepareContext(guard.context({
      messages: [{ role: "user", content: "Abgelehnter Widerruf." }], meta: {}, channel: "desktop",
    }));
    failNextRetireMode = "reject";
    const firstReject = await guard.retireContext(rejectCtx);
    assert.equal(firstReject.retired, false);
    assert.equal(firstReject.locallyBlocked, true);
    const retiresBeforeSecond = records.filter(r => r.operation === "retire_session_epoch").length;
    failNextRetireMode = "reject";
    const secondReject = await guard.retireContext(rejectCtx);
    assert.equal(secondReject.retired, false, "unconfirmed retire must not become retired: true on retry");
    assert.equal(
      records.filter(r => r.operation === "retire_session_epoch").length,
      retiresBeforeSecond + 1,
      "retry must re-query GuardService until confirmed",
    );
    const finalConfirm = await guard.retireContext(rejectCtx);
    assert.equal(finalConfirm.retired, true);

    // P2 registration-abort race test: early retire arrives BEFORE register_session_epoch
    // (returns retired: false after register confirms) -> prepareContext MUST issue a fresh
    // retire_session_epoch AFTER registration so the newly registered epoch does not stay active.
    const regRaceCtx = guard.context({
      messages: [{ role: "user", content: "Abbruch während Registrierung." }], meta: {}, channel: "desktop",
    });
    const retiresBeforeRegRace = records.filter(r => r.operation === "retire_session_epoch").length;
    let releaseRegister = null;
    const registerArrived = new Promise(resolve => {
      pauseNextRegister = resume => {
        releaseRegister = resume;
        resolve();
      };
    });
    let releaseEarlyRetireReply = null;
    const earlyRetireProcessed = new Promise(resolve => {
      pauseNextRetireReply = resume => {
        releaseEarlyRetireReply = resume;
        resolve();
      };
    });
    const prepPromise = guard.prepareContext(regRaceCtx);
    await registerArrived;
    // Start abort while register_session_epoch is still paused before updating Guard state.
    const earlyRetirePromise = guard.retireContext(regRaceCtx);
    await earlyRetireProcessed;
    // Now Guard processes register_session_epoch and replies { registered: true } while early retire's
    // { retired: false } reply is still in flight back to the adapter.
    releaseRegister();
    await new Promise(resolve => setImmediate(resolve));
    releaseEarlyRetireReply();
    const earlyRetireResult = await earlyRetirePromise;
    assert.equal(earlyRetireResult.retired, false);
    assert.equal(earlyRetireResult.locallyBlocked, true);
    await assert.rejects(() => prepPromise, error => error.code === "guard_unavailable");
    assert.notEqual(
      registeredEpochs.get(regRaceCtx.sessionId),
      regRaceCtx.sessionEpoch,
      "epoch registered just before abort must be retired on GuardService via a fresh retire call",
    );
    assert.equal(
      records.filter(r => r.operation === "retire_session_epoch").length,
      retiresBeforeRegRace + 2,
      "must issue a fresh post-registration retire after the stale pre-registration retire returned false",
    );
    const confirmedAfterRegRace = await guard.retireContext(regRaceCtx);
    assert.equal(confirmedAfterRegRace.retired, true);
    assert.equal(
      records.filter(r => r.operation === "retire_session_epoch").length,
      retiresBeforeRegRace + 2,
      "already confirmed retirement must not send a third redundant RPC",
    );

    const rewriteBase = guard.context({
      messages: [{ role: "user", content: "Muokkaa teksti luontevammaksi." }],
      meta: {
        languageGuardTaskKind: "rewrite",
        languageGuardSourceText: "On tärkeää huomata, että teksti on selkeä.",
        languageGuardLanguage: "fi-FI",
        languageGuardProfileId: "native-fi-general-v1",
        languageGuardRequestId: "document-42-revision-1",
        languageGuardSessionId: "rewrite-session",
        languageGuardSessionEpoch: "a".repeat(64),
        agentName: "writer",
      },
      channel: "desktop",
    });
    assert.equal(rewriteBase.route.taskKind, "rewrite");
    assert.throws(() => guard.mandatoryInstruction(rewriteBase), /must be prepared/);
    const rewriteContext = await guard.prepareContext(rewriteBase);
    assert.match(guard.mandatoryInstruction(rewriteContext), /rewrite_text/);
    assert.match(guard.mandatoryInstruction(rewriteContext), /fixture-rewrite-context/);
    const rewritten = await guard.releaseResult({
      answer: JSON.stringify({ target_text: "Teksti on selkeä.", release_token: "valid" }),
    }, rewriteContext);
    assert.equal(rewritten.answer, "Teksti on selkeä.");
    assert.equal(rewritten.languageGuard.taskKind, "rewrite");
    assert.equal(records.at(-2).operation, "authorize_delivery");
    assert.equal(records.at(-1).operation, "consume_delivery");
    const registrationsBeforeInvalidProfile = records.filter(
      request => request.operation === "register_session_epoch",
    ).length;
    const invalidProfileContext = guard.context({
      messages: [{ role: "user", content: "Muokkaa teksti luontevammaksi." }],
      meta: {
        languageGuardTaskKind: "rewrite",
        languageGuardSourceText: "On tärkeää huomata, että teksti on selkeä.",
        languageGuardLanguage: "fi-FI",
        languageGuardProfileId: "unknown-profile",
        languageGuardRequestId: "document-42-invalid-profile",
        languageGuardSessionId: "rewrite-session",
        languageGuardSessionEpoch: "a".repeat(64),
      },
      channel: "desktop",
    });
    await assert.rejects(() => guard.prepareContext(invalidProfileContext), /not issued/);
    assert.equal(records.filter(
      request => request.operation === "register_session_epoch",
    ).length, registrationsBeforeInvalidProfile, "profile failures must not mutate session state");

    assert.throws(() => guard.context({
      messages: [{ role: "user", content: "Translate this." }],
      meta: { languageGuardTaskKind: "translation", languageGuardLanguage: "sv-SE" },
    }), /complete source_text/);

    // BLUN's host metadata must reach the router unchanged. These are adapter
    // contract probes, not captured inputs from a running King installation.
    for (const channel of ["desktop", "telegram"]) {
      assert.throws(() => guard.context({
        messages: [], channel,
        meta: {
          languageGuardTaskKind: "response",
          languageGuardSourceText: "Save up to €480 a year.",
          languageGuardLanguage: "fi-FI",
        },
      }), error => error.code === "mode_confusion");
      const inferred = guard.context({
        messages: [], channel,
        meta: { languageGuardSourceText: "Save up to €480 a year.", languageGuardLanguage: "fi-FI" },
      });
      assert.equal(inferred.route.taskKind, "translation");
      assert.equal(inferred.route.sourceText, "Save up to €480 a year.");
      assert.match(guard.mandatoryInstruction(inferred), /release_translation/);
      const translated = await guard.releaseResult({
        answer: JSON.stringify({ target_text: "Test candidate", release_token: "valid" }),
      }, inferred);
      assert.equal(translated.languageGuard.taskKind, "translation");
      assert.equal(records.at(-1).source_text, "Save up to €480 a year.");
      assert.equal(records.at(-1).language, "fi-FI");
      assert.equal(records.at(-1).task_kind, "translation");
    }
    for (const invalid of [42, false, [], {}]) {
      assert.throws(() => guard.context({ messages: [], meta: {
        languageGuardTaskKind: "translation", languageGuardSourceText: invalid,
      } }), error => error.code === "invalid_host_context");
      assert.throws(() => guard.context({ messages: [], meta: {
        languageGuardTaskKind: invalid,
      } }), error => error.code === "invalid_host_context");
    }
  } finally {
    server.close();
    fs.rmSync(temporary, { recursive: true, force: true });
  }
});

"use strict";

const crypto = require("node:crypto");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const {
  LanguageGuardBlocked,
  callGuardService,
  routeHostContext,
  verifyForDelivery,
} = require("./node-language-guard");

const SERVER_NAME = "blun-language-guard";
const MAX_SERVICE_TOKEN_BYTES = 64 * 1024;
const MAX_BLUN_MCP_CONFIG_BYTES = 1024 * 1024;
const SESSION_EPOCH = /^[0-9a-f]{64}$/;
const RESPONSE_OPERATIONS = new Set(["respond", "response", "chat", "answer", "compose"]);
const REWRITE_OPERATIONS = new Set([
  "rewrite", "revise", "revision", "proofread", "proofreading", "naturalize", "same-language-edit",
]);

function protectedFileIdentity(stats) {
  return {
    dev: stats.dev,
    ino: stats.ino,
    size: stats.size,
    ctimeMs: stats.ctimeMs,
    mtimeMs: stats.mtimeMs,
  };
}

function sameProtectedFile(stats, expected) {
  return stats.dev === expected.dev && stats.ino === expected.ino
    && stats.size === expected.size && stats.ctimeMs === expected.ctimeMs
    && stats.mtimeMs === expected.mtimeMs;
}

function validateServiceTokenStats(stats) {
  if (!stats.isFile() || stats.isSymbolicLink()) throw new Error("service token must be a regular file");
  if (stats.nlink !== 1) throw new Error("service token must not have additional hard links");
  if (stats.size < 32 || stats.size > MAX_SERVICE_TOKEN_BYTES) throw new Error("service token has an invalid size");
  if (process.platform !== "win32" && (stats.mode & 0o077) !== 0) throw new Error("service token permissions are too broad");
  if (typeof process.getuid === "function" && stats.uid !== process.getuid()) throw new Error("service token has the wrong owner");
}

function protectedDirectoryIdentity(stats) {
  return {
    dev: stats.dev,
    ino: stats.ino,
    mode: stats.mode,
    uid: stats.uid,
    gid: stats.gid,
  };
}

function sameProtectedDirectory(stats, expected) {
  return stats.dev === expected.dev && stats.ino === expected.ino
    && stats.mode === expected.mode && stats.uid === expected.uid
    && stats.gid === expected.gid;
}

function validateProtectedDirectoryStats(stats, directory, label) {
  if (!stats.isDirectory() || stats.isSymbolicLink()) {
    throw new Error(`${label} directory must be a directory: ${directory}`);
  }
  if (process.platform !== "win32" && (stats.mode & 0o022) !== 0) {
    throw new Error(`${label} directory is writable outside its owner: ${directory}`);
  }
  if (typeof process.getuid === "function" && stats.uid !== process.getuid()) {
    throw new Error(`${label} directory has the wrong owner: ${directory}`);
  }
}

function existingProtectedDirectoryAnchor(directory, label) {
  let candidate = directory;
  while (true) {
    try {
      fs.lstatSync(candidate);
      return candidate;
    } catch (error) {
      if (!error || error.code !== "ENOENT") throw error;
      const parent = path.dirname(candidate);
      if (parent === candidate) {
        throw new Error(`${label} directory has no existing anchor: ${directory}`);
      }
      candidate = parent;
    }
  }
}

function openProtectedDirectory(destination, label, { allowMissing = false } = {}) {
  const absoluteFile = path.resolve(destination);
  const directory = path.dirname(absoluteFile);
  if (process.platform === "win32") {
    let details;
    try {
      details = fs.lstatSync(directory);
    } catch (error) {
      if (allowMissing && error && error.code === "ENOENT") return null;
      throw error;
    }
    validateProtectedDirectoryStats(details, directory, label);
    return {
      accessPath: absoluteFile,
      descriptor: null,
      directory,
      identity: protectedDirectoryIdentity(details),
    };
  }
  const home = path.resolve(os.homedir());
  const underHome = directory === home || directory.startsWith(`${home}${path.sep}`);
  const anchor = underHome ? home : existingProtectedDirectoryAnchor(directory, label);
  const relative = path.relative(anchor, directory);
  const components = relative ? relative.split(path.sep) : [];
  const noFollow = typeof fs.constants.O_NOFOLLOW === "number" ? fs.constants.O_NOFOLLOW : 0;
  const directoryOnly = typeof fs.constants.O_DIRECTORY === "number" ? fs.constants.O_DIRECTORY : 0;
  const flags = fs.constants.O_RDONLY | noFollow | directoryOnly;
  const descriptorRoot = process.platform === "linux" ? "/proc/self/fd" : "/dev/fd";
  let descriptor = null;
  let current = anchor;
  try {
    descriptor = fs.openSync(anchor, flags);
    validateProtectedDirectoryStats(fs.fstatSync(descriptor), anchor, label);
    for (const component of components) {
      current = path.join(current, component);
      let child;
      try {
        child = fs.openSync(path.join(descriptorRoot, String(descriptor), component), flags);
      } catch (error) {
        if (allowMissing && error && error.code === "ENOENT") {
          fs.closeSync(descriptor);
          descriptor = null;
          return null;
        }
        throw error;
      }
      try {
        validateProtectedDirectoryStats(fs.fstatSync(child), current, label);
      } catch (error) {
        fs.closeSync(child);
        throw error;
      }
      fs.closeSync(descriptor);
      descriptor = child;
    }
    const identity = protectedDirectoryIdentity(fs.fstatSync(descriptor));
    const accessPath = path.join(descriptorRoot, String(descriptor), path.basename(absoluteFile));
    return { accessPath, descriptor, directory, identity };
  } catch (error) {
    if (descriptor !== null) fs.closeSync(descriptor);
    if (error && String(error.message || "").startsWith(`${label} directory`)) throw error;
    throw new Error(`${label} directory cannot be opened safely: ${current}`);
  }
}

function closeProtectedDirectory(protectedDirectory, label) {
  if (protectedDirectory.descriptor === null) {
    const current = fs.lstatSync(protectedDirectory.directory);
    validateProtectedDirectoryStats(current, protectedDirectory.directory, label);
    if (!sameProtectedDirectory(current, protectedDirectory.identity)) {
      throw new Error(`${label} directory changed while reading: ${protectedDirectory.directory}`);
    }
    return;
  }
  try {
    const held = fs.fstatSync(protectedDirectory.descriptor);
    const current = fs.lstatSync(protectedDirectory.directory);
    validateProtectedDirectoryStats(current, protectedDirectory.directory, label);
    if (!sameProtectedDirectory(held, protectedDirectory.identity)
        || !sameProtectedDirectory(current, protectedDirectory.identity)) {
      throw new Error(`${label} directory changed while reading: ${protectedDirectory.directory}`);
    }
  } finally {
    fs.closeSync(protectedDirectory.descriptor);
  }
}

function readProtectedServiceToken(destination) {
  const protectedDirectory = openProtectedDirectory(destination, "service token");
  const tokenFile = protectedDirectory.accessPath;
  try {
    const before = fs.lstatSync(tokenFile);
    validateServiceTokenStats(before);
    const noFollow = typeof fs.constants.O_NOFOLLOW === "number" ? fs.constants.O_NOFOLLOW : 0;
    const descriptor = fs.openSync(tokenFile, fs.constants.O_RDONLY | noFollow);
    try {
      const opened = fs.fstatSync(descriptor);
      validateServiceTokenStats(opened);
      if (!sameProtectedFile(opened, protectedFileIdentity(before)) || opened.nlink !== before.nlink) {
        throw new Error("service token changed while opening");
      }
      const buffer = Buffer.alloc(MAX_SERVICE_TOKEN_BYTES + 1);
      let size = 0;
      while (size < buffer.length) {
        const count = fs.readSync(descriptor, buffer, size, buffer.length - size, null);
        if (count === 0) break;
        size += count;
      }
      const after = fs.fstatSync(descriptor);
      const afterPath = fs.lstatSync(tokenFile);
      if (!sameProtectedFile(after, protectedFileIdentity(opened)) || after.nlink !== opened.nlink
          || !sameProtectedFile(afterPath, protectedFileIdentity(opened)) || afterPath.nlink !== opened.nlink) {
        throw new Error("service token changed while reading");
      }
      if (size > MAX_SERVICE_TOKEN_BYTES) throw new Error("service token has an invalid size");
      const token = new TextDecoder("utf-8", { fatal: true }).decode(buffer.subarray(0, size)).replace(/^\uFEFF/, "").trim();
      if (token.length < 32) throw new Error("service token is invalid");
      return token;
    } finally {
      fs.closeSync(descriptor);
    }
  } finally {
    closeProtectedDirectory(protectedDirectory, "service token");
  }
}

function validateLegacyConfigStats(stats) {
  if (!stats.isFile() || stats.isSymbolicLink()) throw new Error("BLUN MCP configuration must be a regular file");
  if (stats.nlink !== 1) throw new Error("BLUN MCP configuration must not have additional hard links");
  if (stats.size > MAX_BLUN_MCP_CONFIG_BYTES) throw new Error("BLUN MCP configuration exceeds the size limit");
  if (process.platform !== "win32" && (stats.mode & 0o022) !== 0) {
    throw new Error("BLUN MCP configuration is writable outside its owner");
  }
  if (typeof process.getuid === "function" && stats.uid !== process.getuid()) {
    throw new Error("BLUN MCP configuration has the wrong owner");
  }
}

function readProtectedLegacyConfig(destination) {
  const protectedDirectory = openProtectedDirectory(
    destination,
    "BLUN MCP configuration",
    { allowMissing: true },
  );
  if (protectedDirectory === null) return null;
  const configFile = protectedDirectory.accessPath;
  try {
    let before;
    try { before = fs.lstatSync(configFile); }
    catch (error) {
      if (error?.code === "ENOENT") return null;
      throw error;
    }
    validateLegacyConfigStats(before);
    const expected = protectedFileIdentity(before);
    const noFollow = typeof fs.constants.O_NOFOLLOW === "number" ? fs.constants.O_NOFOLLOW : 0;
    const descriptor = fs.openSync(configFile, fs.constants.O_RDONLY | noFollow);
    try {
      const opened = fs.fstatSync(descriptor);
      validateLegacyConfigStats(opened);
      if (!sameProtectedFile(opened, expected) || opened.nlink !== before.nlink) {
        throw new Error("BLUN MCP configuration changed while opening");
      }
      const buffer = Buffer.alloc(MAX_BLUN_MCP_CONFIG_BYTES + 1);
      let size = 0;
      while (size < buffer.length) {
        const count = fs.readSync(descriptor, buffer, size, buffer.length - size, null);
        if (count === 0) break;
        size += count;
      }
      const after = fs.fstatSync(descriptor);
      const afterPath = fs.lstatSync(configFile);
      if (
        !sameProtectedFile(after, expected) || after.nlink !== before.nlink
        || !sameProtectedFile(afterPath, expected) || afterPath.nlink !== before.nlink
      ) throw new Error("BLUN MCP configuration changed while reading");
      if (size > MAX_BLUN_MCP_CONFIG_BYTES) throw new Error("BLUN MCP configuration exceeds the size limit");
      return new TextDecoder("utf-8", { fatal: true })
        .decode(buffer.subarray(0, size)).replace(/^\uFEFF/, "");
    } finally {
      fs.closeSync(descriptor);
    }
  } finally {
    closeProtectedDirectory(protectedDirectory, "BLUN MCP configuration");
  }
}

function loadLegacyGuardConfig(userHome) {
  const file = path.join(userHome, ".blun", "mcp.json");
  const raw = readProtectedLegacyConfig(file);
  if (raw === null) return null;
  let parsed;
  try {
    parsed = JSON.parse(raw);
  } catch {
    throw new Error("BLUN MCP configuration is not valid JSON");
  }
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
    throw new Error("BLUN MCP configuration root must be an object");
  }
  if (parsed.mcpServers !== undefined && (
    !parsed.mcpServers || typeof parsed.mcpServers !== "object" || Array.isArray(parsed.mcpServers)
  )) throw new Error("BLUN mcpServers must be an object");
  const server = parsed?.mcpServers?.[SERVER_NAME];
  if (server === undefined) return null;
  if (!server || typeof server !== "object" || Array.isArray(server)) {
    throw new Error("BLUN language-guard MCP entry must be an object");
  }
  if (server.env !== undefined && (
    !server.env || typeof server.env !== "object" || Array.isArray(server.env)
  )) throw new Error("BLUN language-guard MCP environment must be an object");
  if (server.args !== undefined && !Array.isArray(server.args)) {
    throw new Error("BLUN language-guard MCP arguments must be an array");
  }
  const env = server.env || {};
  const values = {
    command: String(server.command || ""),
    args: Array.isArray(server.args) ? server.args.map(String) : [],
    cwd: String(server.cwd || ""),
    endpoint: String(env.BLUN_LANGUAGE_GUARD_SERVICE_ENDPOINT || ""),
    tokenFile: String(env.BLUN_LANGUAGE_GUARD_SERVICE_TOKEN_FILE || ""),
  };
  if (
    !values.command || !values.endpoint || !values.tokenFile
    || values.command.length > 4096 || values.cwd.length > 4096
    || values.endpoint.length > 4096 || values.tokenFile.length > 4096
    || values.args.length > 128 || values.args.some(value => value.length > 4096)
  ) throw new Error("BLUN language-guard MCP entry is invalid");
  return {
    name: SERVER_NAME,
    ...values,
  };
}

function bootstrapLanguageGuardMcp({ userHome, store }) {
  const current = store.getAllInternal().find(item => String(item.name || "").toLowerCase() === SERVER_NAME);
  if (current) return { installed: false, id: current.id, reason: "already-installed" };
  let legacy;
  try { legacy = loadLegacyGuardConfig(userHome); }
  catch {
    throw new LanguageGuardBlocked("legacy BLUN MCP configuration is unsafe", "guard_unavailable");
  }
  if (!legacy?.command || !legacy.endpoint || !legacy.tokenFile) {
    return { installed: false, reason: "legacy-config-missing" };
  }
  const saved = store.save({
    name: SERVER_NAME,
    transport: "stdio",
    command: legacy.command,
    args: legacy.args,
    cwd: legacy.cwd,
    enabled: true,
    secretText: [
      `BLUN_LANGUAGE_GUARD_SERVICE_ENDPOINT=${legacy.endpoint}`,
      `BLUN_LANGUAGE_GUARD_SERVICE_TOKEN_FILE=${legacy.tokenFile}`,
    ].join("\n"),
  });
  if (!saved?.ok || !saved.savedId) throw new LanguageGuardBlocked("language guard MCP bootstrap failed", "guard_unavailable");
  return { installed: true, id: saved.savedId };
}

function resolveGuardConnection({ store, environment = process.env }) {
  const server = store.getAllInternal().find(item => String(item.name || "").toLowerCase() === SERVER_NAME);
  let secrets = {};
  if (server) {
    try { secrets = store.getSecrets(server.id) || {}; }
    catch { secrets = {}; }
  }
  const endpoint = String(
    environment.BLUN_LANGUAGE_GUARD_SERVICE_ENDPOINT
    || secrets.BLUN_LANGUAGE_GUARD_SERVICE_ENDPOINT
    || "",
  ).trim();
  const tokenFile = String(
    environment.BLUN_LANGUAGE_GUARD_SERVICE_TOKEN_FILE
    || secrets.BLUN_LANGUAGE_GUARD_SERVICE_TOKEN_FILE
    || "",
  ).trim();
  if (!server || server.enabled === false || !endpoint || !tokenFile) {
    throw new LanguageGuardBlocked("mandatory language guard is not configured", "guard_unavailable");
  }
  let serviceToken;
  try { serviceToken = readProtectedServiceToken(tokenFile); }
  catch { throw new LanguageGuardBlocked("mandatory language guard token is unavailable", "guard_unavailable"); }
  if (serviceToken.length < 32) {
    throw new LanguageGuardBlocked("mandatory language guard token is invalid", "guard_unavailable");
  }
  return { endpoint, serviceToken };
}

function resolveLanguage(meta, config) {
  const candidates = [
    [meta?.languageGuardLanguage, "meta.languageGuardLanguage"],
    [config?.languageGuardLanguage, "config.languageGuardLanguage"],
    [config?.responseLanguage, "config.responseLanguage"],
    [config?.language, "config.language"],
    [meta?.telegram?.conversationLanguage, "meta.telegram.conversationLanguage"],
    // Telegram's senderLanguageCode describes the sender's client/interface
    // language. It is not reliable evidence for the language of this message,
    // so retain it only as a backwards-compatible last resort.
    [meta?.telegram?.senderLanguageCode, "meta.telegram.senderLanguageCode"],
  ];
  for (const [value, source] of candidates) {
    const language = String(value || "").trim();
    if (language) return { language, source };
  }
  return { language: "", source: "missing" };
}

function languageFromMeta(meta, config) {
  return resolveLanguage(meta, config).language;
}

function resolveResponseReviewEnabled(config = {}, environment = process.env) {
  if (config && Object.prototype.hasOwnProperty.call(config, "languageGuardResponseReview")
      && config.languageGuardResponseReview !== undefined) {
    if (typeof config.languageGuardResponseReview !== "boolean") {
      throw new LanguageGuardBlocked("languageGuardResponseReview must be a boolean", "invalid_host_context");
    }
    return config.languageGuardResponseReview;
  }
  return String(environment?.BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW || "").trim() === "1";
}

function createBlunLanguageGuard({ store, getConfig, environment = process.env }) {
  const defaultSessionId = `blun-code-session-${crypto.randomBytes(16).toString("hex")}`;
  const lifecycles = new WeakMap();

  function attachLifecycle(guardContext, lifecycle) {
    lifecycles.set(guardContext, lifecycle);
    return guardContext;
  }

  function lifecycleOf(guardContext) {
    return guardContext && typeof guardContext === "object" ? lifecycles.get(guardContext) : undefined;
  }

  function context({ messages, meta = {}, channel = "desktop" }) {
    const prompt = String(messages?.[messages.length - 1]?.content || "");
    const config = getConfig?.() || {};
    const languageResolution = resolveLanguage(meta, config);
    const rawSessionId = meta.languageGuardSessionId !== undefined
      ? meta.languageGuardSessionId : meta.sessionId;
    if (rawSessionId !== undefined && rawSessionId !== null && typeof rawSessionId !== "string") {
      throw new LanguageGuardBlocked("session_id must be a string", "invalid_host_context");
    }
    const suppliedSessionId = typeof rawSessionId === "string" ? rawSessionId.trim() : "";
    const rawSessionEpoch = meta.languageGuardSessionEpoch;
    if (rawSessionEpoch !== undefined && rawSessionEpoch !== null && typeof rawSessionEpoch !== "string") {
      throw new LanguageGuardBlocked("session_epoch must be a string", "invalid_host_context");
    }
    const suppliedSessionEpoch = typeof rawSessionEpoch === "string" ? rawSessionEpoch.trim() : "";
    if (suppliedSessionEpoch && !SESSION_EPOCH.test(suppliedSessionEpoch)) {
      throw new LanguageGuardBlocked(
        "session_epoch must be 64 lowercase hexadecimal characters",
        "invalid_host_context",
      );
    }
    const taskKindRaw = typeof meta.languageGuardTaskKind === "string"
      ? meta.languageGuardTaskKind.trim().toLowerCase() : "";
    const operation = typeof meta.languageGuardOperation === "string"
      ? meta.languageGuardOperation.trim().toLowerCase() : "";
    const ordinaryResponseCandidate = (
      meta.languageGuardTaskKind === undefined || meta.languageGuardTaskKind === null
      || (typeof meta.languageGuardTaskKind === "string"
        && (taskKindRaw === "" || taskKindRaw === "response"))
    )
      && (meta.languageGuardSourceText === undefined || meta.languageGuardSourceText === null
        || (typeof meta.languageGuardSourceText === "string" && !meta.languageGuardSourceText.trim()))
      && (meta.languageGuardOperation === undefined || meta.languageGuardOperation === null
        || (typeof meta.languageGuardOperation === "string"
          && (operation === "" || RESPONSE_OPERATIONS.has(operation))));
    const explicitReview = resolveResponseReviewEnabled(config, environment);
    const suppliedLanguage = languageResolution.language;
    const language = ordinaryResponseCandidate && !explicitReview
      && (!/^(?:[A-Za-z]{2,8}|x)(?:-[A-Za-z0-9]{1,8})*$/.test(suppliedLanguage)
        || ["auto", "all"].includes(suppliedLanguage.toLowerCase()))
      ? "und" : suppliedLanguage;
    const rewriteRequested = taskKindRaw === "rewrite" || REWRITE_OPERATIONS.has(operation);
    const route = routeHostContext({
      // Keep host evidence and types intact. The shared router infers a
      // translation from source text and rejects an explicit downgrade.
      task_kind: meta.languageGuardTaskKind,
      ...(meta.languageGuardOperation !== undefined ? { operation: meta.languageGuardOperation } : {}),
      source_text: meta.languageGuardSourceText,
      language,
      target_language: language,
      response_language: language,
      content_type: meta.languageGuardContentType || "prose",
      ...(rewriteRequested ? {
        profile_id: meta.languageGuardProfileId,
        request_id: meta.languageGuardRequestId,
        session_id: meta.languageGuardSessionId || meta.sessionId,
        session_epoch: meta.languageGuardSessionEpoch,
      } : {}),
    });
    const required = route.taskKind !== "response" || explicitReview;
    const connection = required ? resolveGuardConnection({ store, environment })
      : { endpoint: "", serviceToken: "" };
    const sessionId = route.taskKind === "rewrite"
      ? route.sessionId
      : (route.taskKind === "response" && required)
        ? (suppliedSessionId || defaultSessionId)
        : suppliedSessionId;
    const sessionEpoch = route.taskKind === "rewrite"
      ? route.sessionEpoch
      : (route.taskKind === "response" && required)
        ? (suppliedSessionEpoch || crypto.randomBytes(32).toString("hex"))
        : suppliedSessionEpoch;
    const sessionEpochSource = route.taskKind === "rewrite"
      ? "host"
      : (route.taskKind === "response" && required)
        ? (suppliedSessionEpoch ? "host" : "generated")
        : (suppliedSessionEpoch ? "host" : "");
    const guardContext = {
      required,
      hostContext: {
        task_kind: route.taskKind,
        operation: route.taskKind === "translation" ? "translation"
          : route.taskKind === "rewrite" ? "rewrite" : "chat",
        source_text: route.sourceText,
        language: route.taskKind === "rewrite" ? route.language : undefined,
        target_language: route.taskKind === "translation" ? route.language : undefined,
        response_language: route.taskKind === "response" ? route.language : undefined,
        content_type: route.contentType,
        ...(route.taskKind === "rewrite" ? {
          profile_id: route.profileId,
          request_id: route.requestId,
          session_id: route.sessionId,
          session_epoch: route.sessionEpoch,
        } : {}),
      },
      endpoint: connection.endpoint,
      serviceToken: connection.serviceToken,
      agentId: String(meta.agentName || meta.agentId || "blun-code"),
      channel: String(channel || "desktop"),
      sessionId,
      sessionEpoch,
      sessionEpochSource,
      prompt,
      route,
      languageSource: languageResolution.source,
    };
    if (route.taskKind === "response" && required) {
      attachLifecycle(guardContext, {
        state: "active",
        delivering: false,
        retiredOnGuard: false,
        retireInFlight: null,
      });
    }
    return guardContext;
  }

  async function retireEpochOnGuard(guardContext, lifecycle, { bestEffort = false, fresh = false } = {}) {
    if (lifecycle.retiredOnGuard) return true;
    if (!guardContext.endpoint || !guardContext.sessionId || !guardContext.sessionEpoch) {
      return false;
    }
    if (fresh && lifecycle.retireInFlight) {
      try {
        await lifecycle.retireInFlight;
      } catch {}
      if (lifecycle.retiredOnGuard) return true;
    }
    if (!lifecycle.retireInFlight) {
      const request = (async () => {
        try {
          const retired = await callGuardService(
            guardContext.endpoint,
            {
              operation: "retire_session_epoch",
              session_id: guardContext.sessionId,
              session_epoch: guardContext.sessionEpoch,
            },
            { serviceToken: guardContext.serviceToken },
          );
          if (retired?.retired === true) {
            lifecycle.retiredOnGuard = true;
            return true;
          }
          return false;
        } finally {
          if (lifecycle.retireInFlight === request) {
            lifecycle.retireInFlight = null;
          }
        }
      })();
      lifecycle.retireInFlight = request;
    }
    try {
      return await lifecycle.retireInFlight;
    } catch (error) {
      if (bestEffort) return false;
      throw error;
    }
  }

  async function prepareContext(guardContext) {
    if (guardContext?.required === false) return guardContext;
    if (guardContext?.route?.taskKind === "response") {
      const lifecycle = lifecycleOf(guardContext);
      if (lifecycle && lifecycle.state !== "active") {
        throw new LanguageGuardBlocked("response session is already retired", "guard_unavailable");
      }
      if (guardContext.sessionEpochSource === "generated" && !guardContext.sessionEpochRegistered) {
        const registered = await callGuardService(
          guardContext.endpoint,
          {
            operation: "register_session_epoch",
            session_id: guardContext.sessionId,
            session_epoch: guardContext.sessionEpoch,
          },
          { serviceToken: guardContext.serviceToken },
        );
        if (registered?.registered !== true) {
          throw new LanguageGuardBlocked("response session could not be registered", "guard_unavailable");
        }
        if (lifecycle && lifecycle.state !== "active") {
          await retireEpochOnGuard(guardContext, lifecycle, { bestEffort: true, fresh: true });
          throw new LanguageGuardBlocked("response session was aborted during preparation", "guard_unavailable");
        }
        const prepared = { ...guardContext, sessionEpochRegistered: true };
        return lifecycle ? attachLifecycle(prepared, lifecycle) : prepared;
      }
      return guardContext;
    }
    if (guardContext?.route?.taskKind !== "rewrite") return guardContext;
    const request = {
      operation: "prepare_rewrite_context",
      task_kind: "rewrite",
      source_text: guardContext.route.sourceText,
      language: guardContext.route.language,
      profile_id: guardContext.route.profileId,
      request_id: guardContext.route.requestId,
      content_type: guardContext.route.contentType,
      session_id: guardContext.route.sessionId,
      session_epoch: guardContext.route.sessionEpoch,
      agent_id: guardContext.agentId,
      channel: guardContext.channel,
    };
    let prepared = await callGuardService(
      guardContext.endpoint, request, { serviceToken: guardContext.serviceToken },
    );
    if (prepared?.status !== "PASS" && prepared?.error === "session epoch is not current") {
      const registered = await callGuardService(
        guardContext.endpoint,
        { operation: "register_session_epoch", session_id: guardContext.route.sessionId,
          session_epoch: guardContext.route.sessionEpoch },
        { serviceToken: guardContext.serviceToken },
      );
      if (registered?.registered !== true) {
        throw new LanguageGuardBlocked("rewrite session could not be registered", "guard_unavailable");
      }
      prepared = await callGuardService(
        guardContext.endpoint, request, { serviceToken: guardContext.serviceToken },
      );
    }
    if (prepared?.status !== "PASS" || typeof prepared.rewrite_context_token !== "string") {
      throw new LanguageGuardBlocked("trusted rewrite context was not issued", "guard_unavailable");
    }
    return {
      ...guardContext,
      hostContext: { ...guardContext.hostContext,
        rewrite_context_token: prepared.rewrite_context_token },
      rewriteContextToken: prepared.rewrite_context_token,
    };
  }

  async function prepareResponseReview(guardContext, candidate) {
    if (!guardContext || guardContext.required !== true || guardContext?.route?.taskKind !== "response") {
      throw new LanguageGuardBlocked("response review is not enabled for this host context", "invalid_host_context");
    }
    const lifecycle = lifecycleOf(guardContext);
    if (lifecycle && lifecycle.state !== "active") {
      throw new LanguageGuardBlocked("response session is already retired", "guard_unavailable");
    }
    const targetText = typeof candidate === "string" ? candidate : candidate?.targetText;
    if (typeof targetText !== "string" || !targetText.trim()) {
      throw new LanguageGuardBlocked("target_text is required for response review", "invalid_host_context");
    }
    const request = {
      operation: "prepare_response_review",
      task_kind: "response",
      target_text: targetText,
      language: guardContext.route.language,
      content_type: guardContext.route.contentType,
      session_id: guardContext.sessionId,
      session_epoch: guardContext.sessionEpoch,
      agent_id: guardContext.agentId,
      channel: guardContext.channel,
    };
    let prepared = await callGuardService(
      guardContext.endpoint, request, { serviceToken: guardContext.serviceToken },
    );
    if (prepared?.status !== "PASS" && prepared?.error === "session epoch is not current") {
      if (lifecycle && lifecycle.state !== "active") {
        throw new LanguageGuardBlocked("response session is already retired", "guard_unavailable");
      }
      const registered = await callGuardService(
        guardContext.endpoint,
        {
          operation: "register_session_epoch",
          session_id: guardContext.sessionId,
          session_epoch: guardContext.sessionEpoch,
        },
        { serviceToken: guardContext.serviceToken },
      );
      if (registered?.registered !== true) {
        throw new LanguageGuardBlocked("response session could not be registered", "guard_unavailable");
      }
      if (lifecycle && lifecycle.state !== "active") {
        await retireEpochOnGuard(guardContext, lifecycle, { bestEffort: true, fresh: true });
        throw new LanguageGuardBlocked("response session was aborted during review preparation", "guard_unavailable");
      }
      prepared = await callGuardService(
        guardContext.endpoint, request, { serviceToken: guardContext.serviceToken },
      );
    }
    if (lifecycle && lifecycle.state !== "active") {
      await retireEpochOnGuard(guardContext, lifecycle, { bestEffort: true, fresh: true });
      throw new LanguageGuardBlocked("response session was aborted during review preparation", "guard_unavailable");
    }
    if (prepared?.status !== "PASS" || typeof prepared.review_context_token !== "string"
        || !prepared.review_context_token) {
      throw new LanguageGuardBlocked("trusted response review context was not issued", "guard_unavailable");
    }
    return {
      reviewContextToken: prepared.review_context_token,
      expiresIn: prepared.expires_in,
    };
  }

  async function retireContext(guardContext, { bestEffort = false } = {}) {
    if (!guardContext || guardContext.required !== true || guardContext?.route?.taskKind !== "response") {
      return { retired: false, locallyBlocked: false };
    }
    let lifecycle = lifecycleOf(guardContext);
    if (!lifecycle) {
      lifecycle = { state: "active", delivering: false, retiredOnGuard: false, retireInFlight: null };
      attachLifecycle(guardContext, lifecycle);
    }
    if (lifecycle.state === "active") {
      lifecycle.state = "aborted";
    }
    const confirmed = await retireEpochOnGuard(guardContext, lifecycle, { bestEffort });
    return { retired: confirmed, locallyBlocked: true };
  }

  function mandatoryInstruction(guardContext) {
    if (guardContext?.required === false) return "";
    const tool = guardContext.route.taskKind === "translation" ? "release_translation"
      : guardContext.route.taskKind === "rewrite" ? "rewrite_text" : "release_response";
    if (guardContext.route.taskKind === "rewrite" && !guardContext.rewriteContextToken) {
      throw new LanguageGuardBlocked("rewrite context must be prepared before model execution", "guard_unavailable");
    }
    const translationRule = guardContext.route.taskKind === "translation"
      ? "Load and apply the installed translate-native skill/plugin before drafting. Use the complete trusted source supplied by the host."
      : guardContext.route.taskKind === "rewrite"
        ? `Use the complete host original and these exact host bindings: profile_id ${JSON.stringify(guardContext.route.profileId)}, request_id ${JSON.stringify(guardContext.route.requestId)}, rewrite_context_token ${JSON.stringify(guardContext.rewriteContextToken)}, session_id ${JSON.stringify(guardContext.route.sessionId)}, session_epoch ${JSON.stringify(guardContext.route.sessionEpoch)}, agent_id ${JSON.stringify(guardContext.agentId)}, content_type ${JSON.stringify(guardContext.route.contentType)}. Do not change or reuse them.`
      : "If the request is actually a translation but the host did not mark it as translation, do not translate; explain that trusted translation routing is required.";
    return [
      "[BLUN LANGUAGE GUARD — MANDATORY]",
      `The host classified this output as ${guardContext.route.taskKind} in ${guardContext.route.language}.`,
      `Pass language exactly as ${JSON.stringify(guardContext.route.language)} to ${tool}; do not substitute a base language or another locale.`,
      translationRule,
      guardContext.route.taskKind === "translation"
        ? `Before final output, call ${tool} for the complete final candidate with truthful seven-pass attestations.`
        : guardContext.route.taskKind === "rewrite"
          ? `Call ${tool} once with the complete original and all host bindings. Return only the exact Guard target and rewrite-purpose token.`
        : `Before final output, call ${tool} for the complete final candidate; the trusted host performs the separate source-blind review.`,
      "Final output must be exactly one JSON object with only target_text and release_token.",
      "Do not stream, print, or send the candidate through another channel.",
      "[/BLUN LANGUAGE GUARD]",
    ].join("\n");
  }

  function decorateMessages(messages, guardContext) {
    const copy = Array.isArray(messages) ? messages.map(item => ({ ...item })) : [];
    if (!copy.length || guardContext?.required === false) return copy;
    const index = copy.length - 1;
    copy[index].content = `${String(copy[index].content || "")}\n\n${mandatoryInstruction(guardContext)}`;
    return copy;
  }

  function bufferedEmitter(emit, guardContext) {
    if (typeof emit !== "function") return undefined;
    return event => {
      if (event?.type === "text-delta" || event?.type === "done") return;
      emit(event);
    };
  }

  async function releaseResult(result, guardContext, emit) {
    const isGuardedResponse = guardContext?.required === true && guardContext?.route?.taskKind === "response";
    let lifecycle = isGuardedResponse ? lifecycleOf(guardContext) : undefined;
    if (isGuardedResponse && !lifecycle) {
      lifecycle = { state: "active", delivering: false, retiredOnGuard: false, retireInFlight: null };
      attachLifecycle(guardContext, lifecycle);
    }
    if (result?.error || result?.cancelled) {
      if (isGuardedResponse) {
        await retireContext(guardContext, { bestEffort: true });
      }
      return result;
    }
    if (guardContext?.required === false) {
      // Older callers still use the default buffered emitter: deliver their final text once.
      if (typeof emit === "function") {
        const text = result?.answer || result?.reply || "";
        emit({ type: "text-delta", delta: text });
        emit({ type: "done", answer: text });
      }
      return result;
    }
    if (isGuardedResponse) {
      if (result?.signal?.aborted || guardContext?.signal?.aborted) {
        await retireContext(guardContext, { bestEffort: true });
        throw new LanguageGuardBlocked("response session was aborted before delivery", "receipt_rejected");
      }
      if (lifecycle.state !== "active" || lifecycle.delivering) {
        throw new LanguageGuardBlocked("response session is already closed or in delivery", "receipt_rejected");
      }
      lifecycle.delivering = true;
    }
    const rawEnvelope = result?.answer || result?.reply || "";
    let verified;
    try {
      verified = await verifyForDelivery({
        rawEnvelope,
        hostContext: guardContext.hostContext,
        endpoint: guardContext.endpoint,
        serviceToken: guardContext.serviceToken,
        agentId: guardContext.agentId,
        channel: guardContext.channel,
        sessionId: guardContext.sessionId,
        sessionEpoch: guardContext.sessionEpoch,
      });
      if (isGuardedResponse && guardContext.sessionEpochSource === "generated") {
        await retireEpochOnGuard(guardContext, lifecycle, { bestEffort: true });
      }
      if (isGuardedResponse) {
        if (result?.signal?.aborted || guardContext?.signal?.aborted || lifecycle.state !== "active") {
          await retireContext(guardContext, { bestEffort: true });
          throw new LanguageGuardBlocked("response session was aborted before delivery", "receipt_rejected");
        }
        // Final synchronous commit point: zero awaits between state="delivered" and emit().
        lifecycle.state = "delivered";
      }
    } catch (error) {
      if (isGuardedResponse && guardContext.sessionEpochSource === "generated") {
        await retireContext(guardContext, { bestEffort: true });
      }
      throw error;
    } finally {
      if (lifecycle) lifecycle.delivering = false;
    }
    if (typeof emit === "function") {
      emit({ type: "text-delta", delta: verified.text, languageGuardVerified: true });
      emit({ type: "done", answer: verified.text, languageGuardVerified: true });
    }
    return {
      ...result,
      answer: verified.text,
      reply: verified.text,
      languageGuardVerified: true,
      languageGuard: {
        taskKind: verified.route.taskKind,
        language: verified.route.language,
        languageSource: guardContext.languageSource,
        version: verified.verification?.version || "",
      },
    };
  }

  return {
    mandatory: true,
    mandatoryScope: "publication",
    requiresRelease: guardContext => guardContext?.required === true,
    context,
    prepareContext,
    prepareResponseReview,
    retireContext,
    mandatoryInstruction,
    decorateMessages,
    bufferedEmitter,
    releaseResult,
  };
}

module.exports = {
  SERVER_NAME,
  loadLegacyGuardConfig,
  readProtectedLegacyConfig,
  readProtectedServiceToken,
  bootstrapLanguageGuardMcp,
  resolveGuardConnection,
  resolveLanguage,
  resolveResponseReviewEnabled,
  languageFromMeta,
  createBlunLanguageGuard,
};

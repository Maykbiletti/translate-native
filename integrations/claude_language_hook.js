#!/usr/bin/env node
"use strict";

// Claude lifecycle boundary: exchange independently verified MCP releases for
// service-owned one-time delivery grants, then consume one for the exact output.

const crypto = require("crypto");
const fs = require("fs");
const net = require("net");
const os = require("os");
const path = require("path");

const MAX_INPUT_BYTES = 8 * 1024 * 1024;
const MAX_RECORD_BYTES = 64 * 1024;
const MAX_EPOCH_BYTES = 128;
const MAX_SERVICE_TOKEN_BYTES = 64 * 1024;
const MAX_POLICY_BYTES = 64 * 1024;
const MAX_RECORD_AGE_MS = 10 * 60 * 1000;
const DEFAULT_RUNTIME = path.join(os.homedir(), ".config", "blun-language-guard");
const EXACT_LANGUAGE = /^(?:[A-Za-z]{2,8}|x)(?:-[A-Za-z0-9]{1,8})*$/;
const HTML_C1_NUMERIC_REFERENCE_REPLACEMENTS = new Map([
  [0x80, 0x20AC], [0x82, 0x201A], [0x83, 0x0192], [0x84, 0x201E],
  [0x85, 0x2026], [0x86, 0x2020], [0x87, 0x2021], [0x88, 0x02C6],
  [0x89, 0x2030], [0x8A, 0x0160], [0x8B, 0x2039], [0x8C, 0x0152],
  [0x8E, 0x017D], [0x91, 0x2018], [0x92, 0x2019], [0x93, 0x201C],
  [0x94, 0x201D], [0x95, 0x2022], [0x96, 0x2013], [0x97, 0x2014],
  [0x98, 0x02DC], [0x99, 0x2122], [0x9A, 0x0161], [0x9B, 0x203A],
  [0x9C, 0x0153], [0x9E, 0x017E], [0x9F, 0x0178]
]);
const NON_LANGUAGE_NAMED_REFERENCES = new Set(require("./non_language_html_entities"));
const LEGACY_NON_LANGUAGE_NAMED_REFERENCES = [
  "brvbar", "divide", "frac12", "frac14", "frac34", "iquest", "middot", "plusmn",
  "pound", "acute", "curren", "iexcl", "laquo", "nbsp", "para", "raquo", "sect",
  "times", "cedil", "cent", "copy", "macr", "quot", "shy", "sup1", "sup2",
  "sup3", "AMP", "COPY", "QUOT", "REG", "amp", "deg", "GT", "gt", "LT", "lt",
  "not", "reg", "uml", "yen"
].sort((left, right) => right.length - left.length);
const ENCLOSED_LATIN_LETTER_RANGES = [
  [0x249C, 0x24E9],
  [0x1F130, 0x1F149],
  [0x1F150, 0x1F169],
  [0x1F170, 0x1F189]
];
const MORSE_LETTER_CODES = new Set([
  ".-", "-...", "-.-.", "-..", ".", "..-.", "--.", "....", "..", ".---",
  "-.-", ".-..", "--", "-.", "---", ".--.", "--.-", ".-.", "...", "-", "..-",
  "...-", ".--", "-..-", "-.--", "--.."
]);
const ROMAN_NUMERAL_VALUES = new Map([
  ["I", 1], ["V", 5], ["X", 10], ["L", 50], ["C", 100], ["D", 500], ["M", 1000]
]);
const ROMAN_SUBTRACTIVE_PAIRS = new Set(["IV", "IX", "XL", "XC", "CD", "CM"]);
let currentHookInput = null;

function canonicalText(value) {
  return String(value || "")
    .replace(/^\uFEFF/, "")
    .replace(/\r\n?/g, "\n")
    .normalize("NFC");
}

function textHash(value) {
  return crypto.createHash("sha256").update(canonicalText(value), "utf8").digest("hex");
}

function exactTextHash(value) {
  return crypto.createHash("sha256").update(String(value || ""), "utf8").digest("hex");
}

function readBoundedUtf8Descriptor(descriptor, maximumBytes, label) {
  const buffer = Buffer.alloc(maximumBytes + 1);
  let size = 0;
  while (size < buffer.length) {
    const count = fs.readSync(descriptor, buffer, size, buffer.length - size, null);
    if (count === 0) break;
    size += count;
  }
  if (size > maximumBytes) throw new Error(`${label} has an invalid size`);
  return new TextDecoder("utf-8", { fatal: true }).decode(buffer.subarray(0, size));
}

function isRomanNumber(value) {
  let previousToken = Number.POSITIVE_INFINITY;
  for (let index = 0; index < value.length;) {
    const current = ROMAN_NUMERAL_VALUES.get(value[index]);
    const next = ROMAN_NUMERAL_VALUES.get(value[index + 1]);
    let token = current;
    if (next > current) {
      if (!ROMAN_SUBTRACTIVE_PAIRS.has(value.slice(index, index + 2))) return false;
      token = next - current;
      index += 2;
    } else {
      index += 1;
    }
    if (token > previousToken) return false;
    previousToken = token;
  }
  return true;
}

function containsLanguageCharacters(value) {
  const text = String(value || "");
  if (/\p{L}/u.test(text)) return true;
  const normalizedMorse = text
    .replace(/[\u00B7\u2022]/gu, ".")
    .replace(/[\u2010-\u2015\u2212]/gu, "-");
  if (/(?:^|[^.\-])\.\.\.---\.\.\.(?=$|[^.\-])/.test(normalizedMorse)) return true;
  const morseRun = /(?:^|[^.\-])((?:[.\-]{1,4}[\t\n\r /]+){2,}[.\-]{1,4})(?=$|[^.\-])/g;
  for (const match of normalizedMorse.matchAll(morseRun)) {
    const tokens = match[1].trim().split(/[\s/]+/u).filter(Boolean);
    if (tokens.length < 3 || !tokens.every((token) => MORSE_LETTER_CODES.has(token))) continue;
    if (tokens.some((token) => token.includes(".")) && tokens.some((token) => token.includes("-"))) {
      return true;
    }
  }
  for (const match of text.matchAll(/[\u2160-\u217F]+/gu)) {
    const romanText = match[0].normalize("NFKC").toUpperCase();
    if ([...match[0]].length >= 2 && romanText.length >= 3 && !isRomanNumber(romanText)) {
      return true;
    }
  }
  let enclosedEmojiLetters = 0;
  let brailleCells = 0;
  let signWritingSymbols = 0;
  let regionalIndicatorRun = 0;
  let unpairedRegionalIndicators = 0;
  const finishRegionalIndicatorRun = () => {
    unpairedRegionalIndicators += regionalIndicatorRun % 2;
    regionalIndicatorRun = 0;
  };
  for (const character of text) {
    const codePoint = character.codePointAt(0);
    if (codePoint >= 0x2801 && codePoint <= 0x28FF) {
      brailleCells += 1;
      continue;
    }
    if (codePoint >= 0x1D800 && codePoint <= 0x1DA86 && codePoint !== 0x1DA84) {
      signWritingSymbols += 1;
      continue;
    }
    if (codePoint >= 0x1F1E6 && codePoint <= 0x1F1FF) {
      regionalIndicatorRun += 1;
      continue;
    }
    finishRegionalIndicatorRun();
    const enclosedLatinLetter = ENCLOSED_LATIN_LETTER_RANGES.some(
      ([start, end]) => codePoint >= start && codePoint <= end
    );
    if (!enclosedLatinLetter) continue;
    if (!/\p{Emoji}/u.test(character)) return true;
    enclosedEmojiLetters += 1;
  }
  finishRegionalIndicatorRun();
  if (signWritingSymbols >= 2) return true;
  if (brailleCells >= 2) return true;
  if (unpairedRegionalIndicators >= 2) return true;
  if (enclosedEmojiLetters >= 2) return true;
  const withoutEmojiFormatting = text.replace(/[\u20E3\uFE00-\uFE0F\u{E0100}-\u{E01EF}]/gu, "");
  return /\p{M}/u.test(withoutEmojiFormatting);
}

function hasNaturalLanguage(value) {
  const text = String(value || "").replace(
    /&#(?:0*(\d{1,7})(?!\d)|x0*([0-9a-f]{1,6})(?![0-9a-f]));?|&([A-Za-z][A-Za-z0-9]{1,31})(;?)/gi,
    (entity, decimal, hexadecimal, name, semicolon) => {
      if (decimal || hexadecimal) {
        const parsedCodePoint = Number.parseInt(decimal || hexadecimal, decimal ? 10 : 16);
        if (Number.isSafeInteger(parsedCodePoint) && parsedCodePoint >= 0 && parsedCodePoint <= 0x10FFFF) {
          const renderedCodePoint = HTML_C1_NUMERIC_REFERENCE_REPLACEMENTS.get(parsedCodePoint)
            ?? parsedCodePoint;
          return String.fromCodePoint(renderedCodePoint);
        }
        return "";
      }
      if (semicolon && NON_LANGUAGE_NAMED_REFERENCES.has(name)) return "";
      const legacyReference = LEGACY_NON_LANGUAGE_NAMED_REFERENCES.find(
        (reference) => name.startsWith(reference)
      );
      if (!legacyReference) return entity;
      return `${name.slice(legacyReference.length)}${semicolon}`;
    }
  );
  return containsLanguageCharacters(text);
}

function validatePolicyStats(stats) {
  if (!stats.isFile() || stats.isSymbolicLink()) throw new Error("delivery policy must be a regular file");
  if (stats.nlink !== 1) throw new Error("delivery policy must not have additional hard links");
  if (stats.size < 2 || stats.size > MAX_POLICY_BYTES) throw new Error("delivery policy has an invalid size");
  if (process.platform !== "win32" && (stats.mode & 0o077) !== 0) {
    throw new Error("delivery policy permissions are too broad");
  }
  if (typeof process.getuid === "function" && stats.uid !== process.getuid()) {
    throw new Error("delivery policy has the wrong owner");
  }
}

function protectedDirectoryIdentity(stats) {
  return {
    dev: stats.dev,
    ino: stats.ino,
    mode: stats.mode,
    uid: stats.uid,
    gid: stats.gid
  };
}

function sameProtectedDirectoryIdentity(stats, expected) {
  return stats.dev === expected.dev
    && stats.ino === expected.ino
    && stats.mode === expected.mode
    && stats.uid === expected.uid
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

function ensureProtectedDirectory(directory, label) {
  const absoluteDirectory = path.resolve(directory);
  const home = path.resolve(os.homedir());
  const underHome = absoluteDirectory === home || absoluteDirectory.startsWith(`${home}${path.sep}`);
  const anchor = underHome ? home : existingProtectedDirectoryAnchor(absoluteDirectory, label);
  const relative = path.relative(anchor, absoluteDirectory);
  const components = relative ? relative.split(path.sep) : [];
  if (process.platform === "win32") {
    let current = anchor;
    validateProtectedDirectoryStats(fs.lstatSync(current), current, label);
    for (const component of components) {
      current = path.join(current, component);
      try {
        validateProtectedDirectoryStats(fs.lstatSync(current), current, label);
      } catch (error) {
        if (!error || error.code !== "ENOENT") throw error;
        try {
          fs.mkdirSync(current, { mode: 0o700 });
        } catch (mkdirError) {
          if (!mkdirError || mkdirError.code !== "EEXIST") throw mkdirError;
        }
        validateProtectedDirectoryStats(fs.lstatSync(current), current, label);
      }
    }
    return;
  }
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
      const accessPath = path.join(descriptorRoot, String(descriptor), component);
      let child;
      try {
        child = fs.openSync(accessPath, flags);
      } catch (error) {
        if (!error || error.code !== "ENOENT") throw error;
        try {
          fs.mkdirSync(accessPath, { mode: 0o700 });
        } catch (mkdirError) {
          if (!mkdirError || mkdirError.code !== "EEXIST") throw mkdirError;
        }
        child = fs.openSync(accessPath, flags);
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
    const held = fs.fstatSync(descriptor);
    const currentPath = fs.lstatSync(absoluteDirectory);
    validateProtectedDirectoryStats(currentPath, absoluteDirectory, label);
    if (!sameProtectedDirectoryIdentity(held, protectedDirectoryIdentity(currentPath))) {
      throw new Error(`${label} directory changed while creating: ${absoluteDirectory}`);
    }
  } catch (error) {
    if (error && String(error.message || "").startsWith(`${label} directory`)) throw error;
    throw new Error(`${label} directory cannot be created safely: ${current}`);
  } finally {
    if (descriptor !== null) fs.closeSync(descriptor);
  }
}

function openProtectedDirectory(file, label) {
  const absoluteFile = path.resolve(file);
  const directory = path.dirname(absoluteFile);
  if (process.platform === "win32") {
    const details = fs.lstatSync(directory);
    validateProtectedDirectoryStats(details, directory, label);
    return {
      accessPath: absoluteFile,
      absoluteFile,
      descriptor: null,
      directory,
      identity: protectedDirectoryIdentity(details)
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
      const child = fs.openSync(path.join(descriptorRoot, String(descriptor), component), flags);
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
    return { accessPath, absoluteFile, descriptor, directory, identity };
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
    if (!sameProtectedDirectoryIdentity(current, protectedDirectory.identity)) {
      throw new Error(`${label} directory changed while reading: ${protectedDirectory.directory}`);
    }
    return;
  }
  try {
    const held = fs.fstatSync(protectedDirectory.descriptor);
    const current = fs.lstatSync(protectedDirectory.directory);
    validateProtectedDirectoryStats(current, protectedDirectory.directory, label);
    if (!sameProtectedDirectoryIdentity(held, protectedDirectory.identity)
        || !sameProtectedDirectoryIdentity(current, protectedDirectory.identity)) {
      throw new Error(`${label} directory changed while reading: ${protectedDirectory.directory}`);
    }
  } finally {
    fs.closeSync(protectedDirectory.descriptor);
  }
}

function readProtectedDeliveryPolicy(file) {
  const protectedDirectory = openProtectedDirectory(file, "delivery policy");
  const policyFile = protectedDirectory.accessPath;
  try {
    const before = fs.lstatSync(policyFile);
    validatePolicyStats(before);
    const noFollow = typeof fs.constants.O_NOFOLLOW === "number" ? fs.constants.O_NOFOLLOW : 0;
    const descriptor = fs.openSync(policyFile, fs.constants.O_RDONLY | noFollow);
    let raw;
    let opened;
    try {
      opened = fs.fstatSync(descriptor);
      validatePolicyStats(opened);
      if (!sameRecordIdentity(opened, recordIdentity(before)) || opened.nlink !== before.nlink) {
        throw new Error("delivery policy changed while opening");
      }
      const buffer = Buffer.alloc(MAX_POLICY_BYTES + 1);
      let size = 0;
      while (size < buffer.length) {
        const count = fs.readSync(descriptor, buffer, size, buffer.length - size, null);
        if (count === 0) break;
        size += count;
      }
      const afterRead = fs.fstatSync(descriptor);
      if (!sameRecordIdentity(afterRead, recordIdentity(opened)) || afterRead.nlink !== opened.nlink) {
        throw new Error("delivery policy changed while reading");
      }
      if (size > MAX_POLICY_BYTES) throw new Error("delivery policy has an invalid size");
      raw = new TextDecoder("utf-8", { fatal: true }).decode(buffer.subarray(0, size)).replace(/^\uFEFF/, "");
    } finally {
      fs.closeSync(descriptor);
    }
    const afterPath = fs.lstatSync(policyFile);
    if (!sameRecordIdentity(afterPath, recordIdentity(opened)) || afterPath.nlink !== opened.nlink) {
      throw new Error("delivery policy changed while reading");
    }
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
      throw new Error("delivery policy root must be an object");
    }
    const isolated = parsed.isolated_service;
    if (parsed.mandatory !== true || !isolated || typeof isolated !== "object" || Array.isArray(isolated)
        || isolated.required !== true || typeof isolated.endpoint !== "string" || !isolated.endpoint.trim()
        || isolated.endpoint.length > 4096 || typeof isolated.token_file !== "string" || !isolated.token_file.trim()
        || isolated.token_file.length > 4096
        || (Object.hasOwn(parsed, "fail_closed") && parsed.fail_closed !== true)
        || (Object.hasOwn(parsed, "direct_delivery_allowed") && parsed.direct_delivery_allowed !== false)
        || (Object.hasOwn(parsed, "raw_streaming_allowed") && parsed.raw_streaming_allowed !== false)
        || (Object.hasOwn(parsed, "on_guard_error") && parsed.on_guard_error !== "block")) {
      throw new Error("mandatory isolated-service policy is invalid");
    }
    return parsed;
  } finally {
    closeProtectedDirectory(protectedDirectory, "delivery policy");
  }
}

function validateServiceTokenStats(stats) {
  if (!stats.isFile() || stats.isSymbolicLink()) throw new Error("service token must be a regular file");
  if (stats.nlink !== 1) throw new Error("service token must not have additional hard links");
  if (stats.size < 32 || stats.size > MAX_SERVICE_TOKEN_BYTES) throw new Error("service token has an invalid size");
  if (process.platform !== "win32" && (stats.mode & 0o077) !== 0) {
    throw new Error("service token permissions are too broad");
  }
  if (typeof process.getuid === "function" && stats.uid !== process.getuid()) {
    throw new Error("service token has the wrong owner");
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
    let opened;
    try {
      opened = fs.fstatSync(descriptor);
      validateServiceTokenStats(opened);
      if (!sameRecordIdentity(opened, recordIdentity(before)) || opened.nlink !== before.nlink) {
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
      if (!sameRecordIdentity(after, recordIdentity(opened)) || after.nlink !== opened.nlink
          || !sameRecordIdentity(afterPath, recordIdentity(opened)) || afterPath.nlink !== opened.nlink) {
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

function runtimeConfig() {
  const runtime = process.env.BLUN_LANGUAGE_GUARD_RUNTIME || DEFAULT_RUNTIME;
  const policyPath = process.env.BLUN_LANGUAGE_GUARD_POLICY || path.join(runtime, "delivery-policy.json");
  const policy = readProtectedDeliveryPolicy(policyPath);
  const isolated = policy.isolated_service;
  if (policy.mandatory !== true || !isolated || isolated.required !== true) {
    throw new Error("mandatory isolated-service policy is missing");
  }
  const endpoint = process.env.BLUN_LANGUAGE_GUARD_SERVICE_ENDPOINT || isolated.endpoint;
  const tokenFile = process.env.BLUN_LANGUAGE_GUARD_SERVICE_TOKEN_FILE || isolated.token_file;
  const token = process.env.BLUN_LANGUAGE_GUARD_SERVICE_TOKEN || readProtectedServiceToken(tokenFile);
  if (!endpoint || token.length < 32) {
    throw new Error("isolated service endpoint or token is invalid");
  }
  return { endpoint, token, runtime };
}

function parseEndpoint(endpoint) {
  if (endpoint.startsWith("unix:") && endpoint.length > 5) {
    return { path: endpoint.slice(5) };
  }
  if (endpoint.startsWith("tcp:")) {
    const value = endpoint.slice(4);
    const split = value.lastIndexOf(":");
    const host = value.slice(0, split);
    const port = Number(value.slice(split + 1));
    if (!["127.0.0.1", "localhost", "::1"].includes(host) || !Number.isInteger(port) || port < 1 || port > 65535) {
      throw new Error("guard service TCP endpoint must use loopback");
    }
    return { host, port };
  }
  throw new Error("guard service endpoint must be a Unix socket or loopback TCP endpoint");
}

function callGuard(request, timeoutMs = 5000) {
  const config = runtimeConfig();
  const address = parseEndpoint(config.endpoint);
  const payload = Buffer.from(JSON.stringify({ ...request, service_token: config.token }) + "\n", "utf8");
  if (payload.length > MAX_INPUT_BYTES) {
    return Promise.reject(new Error("guard request is too large"));
  }
  return new Promise((resolve, reject) => {
    let settled = false;
    let buffered = Buffer.alloc(0);
    const socket = net.createConnection(address);
    const finish = (error, result) => {
      if (settled) return;
      settled = true;
      socket.destroy();
      if (error) reject(error); else resolve(result);
    };
    socket.setTimeout(timeoutMs, () => finish(new Error("guard service timed out")));
    socket.on("error", (error) => finish(error));
    socket.on("connect", () => socket.write(payload));
    socket.on("data", (chunk) => {
      buffered = Buffer.concat([buffered, chunk]);
      if (buffered.length > MAX_INPUT_BYTES) return finish(new Error("guard response is too large"));
      const newline = buffered.indexOf(10);
      if (newline < 0) return;
      try {
        finish(null, JSON.parse(buffered.subarray(0, newline).toString("utf8").replace(/^\uFEFF/, "")));
      } catch (error) {
        finish(new Error("guard service returned invalid JSON"));
      }
    });
    socket.on("end", () => {
      if (!settled) finish(new Error("guard service closed without a response"));
    });
  });
}

function findRelease(value, seen = new Set()) {
  if (typeof value === "string") {
    const trimmed = value.trim().replace(/^\uFEFF/, "");
    if ((trimmed.startsWith("{") || trimmed.startsWith("[")) && trimmed.length <= MAX_INPUT_BYTES) {
      try { return findRelease(JSON.parse(trimmed), seen); } catch (_) { return null; }
    }
    return null;
  }
  if (!value || typeof value !== "object" || seen.has(value)) return null;
  seen.add(value);
  if (value.release_allowed === true && typeof value.release_token === "string") return value;
  const children = Array.isArray(value) ? value : Object.values(value);
  for (const child of children) {
    const found = findRelease(child, seen);
    if (found) return found;
  }
  return null;
}

function stateDirectory() {
  if (process.env.BLUN_LANGUAGE_GUARD_HOOK_STATE_DIR) return process.env.BLUN_LANGUAGE_GUARD_HOOK_STATE_DIR;
  return path.join(runtimeConfig().runtime, "claude-hooks");
}

function hookIdentity(input, agentPolicy = "optional") {
  if (!input || typeof input !== "object" || Array.isArray(input)) {
    throw new Error("Claude hook input has no valid identity");
  }
  if (!["optional", "required", "forbidden"].includes(agentPolicy)) {
    throw new Error("Claude hook identity has no valid agent policy");
  }
  const session = input.session_id;
  const hasAgent = Object.prototype.hasOwnProperty.call(input, "agent_id");
  if (agentPolicy === "required" && !hasAgent) {
    throw new Error("Claude hook input has no explicit agent_id");
  }
  if (agentPolicy === "forbidden" && hasAgent) {
    throw new Error("Claude hook input has an unexpected agent_id");
  }
  const agent = hasAgent ? input.agent_id : "main";
  if (typeof session !== "string" || session.length === 0) {
    throw new Error("Claude hook input has no valid session_id");
  }
  if (typeof agent !== "string" || agent.length === 0) {
    throw new Error("Claude hook input has no valid agent_id");
  }
  if (session.includes("\0") || agent.includes("\0")) {
    throw new Error("Claude hook identity fields must not contain NUL characters");
  }
  return { session, agent };
}

function identity(input) {
  const { session, agent } = hookIdentity(input);
  return crypto.createHash("sha256").update(`${session}\0${agent}`, "utf8").digest("hex");
}

function sessionHash(input) {
  const { session } = hookIdentity(input);
  return crypto.createHash("sha256").update(session, "utf8").digest("hex");
}

function sessionEpochPath(input) {
  return path.join(stateDirectory(), `session-${sessionHash(input)}.epoch`);
}

function validateSessionEpochStats(stats) {
  if (!stats.isFile() || stats.isSymbolicLink()) throw new Error("session epoch must be a regular file");
  if (stats.nlink !== 1) throw new Error("session epoch must not have additional hard links");
  if (stats.size < 1 || stats.size > MAX_EPOCH_BYTES) throw new Error("session epoch has an invalid size");
  if (process.platform !== "win32" && (stats.mode & 0o077) !== 0) {
    throw new Error("session epoch permissions are too broad");
  }
  if (typeof process.getuid === "function" && stats.uid !== process.getuid()) {
    throw new Error("session epoch has the wrong owner");
  }
}

function readSessionEpochFile(epochFile) {
  const before = fs.lstatSync(epochFile);
  validateSessionEpochStats(before);
  const noFollow = typeof fs.constants.O_NOFOLLOW === "number" ? fs.constants.O_NOFOLLOW : 0;
  const descriptor = fs.openSync(epochFile, fs.constants.O_RDONLY | noFollow);
  try {
    const opened = fs.fstatSync(descriptor);
    validateSessionEpochStats(opened);
    if (!sameRecordIdentity(opened, recordIdentity(before))) {
      throw new Error("session epoch changed while opening");
    }
    const rawEpoch = readBoundedUtf8Descriptor(descriptor, MAX_EPOCH_BYTES, "session epoch");
    const finished = fs.fstatSync(descriptor);
    validateSessionEpochStats(finished);
    if (!sameRecordIdentity(finished, recordIdentity(opened))) {
      throw new Error("session epoch changed while reading");
    }
    const epoch = rawEpoch.replace(/^\uFEFF/, "").trim();
    if (!/^[a-f0-9]{64}$/.test(epoch)) throw new Error("session epoch is invalid");
    return { epoch, fileIdentity: recordIdentity(opened) };
  } finally {
    fs.closeSync(descriptor);
  }
}

function readSessionEpoch(input) {
  const destination = sessionEpochPath(input);
  const protectedDirectory = openProtectedDirectory(destination, "session epoch");
  try {
    return { destination, ...readSessionEpochFile(protectedDirectory.accessPath) };
  } finally {
    closeProtectedDirectory(protectedDirectory, "session epoch");
  }
}

function removeExistingSessionEpochFile(epochFile) {
  let inspected;
  try {
    inspected = readSessionEpochFile(epochFile);
  } catch (error) {
    if (error && error.code === "ENOENT") return;
    throw error;
  }
  quarantineAndRemoveExactFile(
    epochFile,
    inspected.fileIdentity,
    validateSessionEpochStats,
    "session epoch changed before renewal",
    "session epoch changed while quarantining"
  );
}

function assertSessionEpochPublicationTargetAbsent(epochFile) {
  let current;
  try {
    current = fs.lstatSync(epochFile);
  } catch (error) {
    if (error && error.code === "ENOENT") return;
    throw error;
  }
  validateSessionEpochStats(current);
  throw new Error("session epoch changed before publication");
}

async function beginSessionEpoch(input) {
  const { session } = hookIdentity(input);
  const directory = stateDirectory();
  ensureProtectedDirectory(directory, "session epoch");
  const destination = sessionEpochPath(input);
  const protectedDirectory = openProtectedDirectory(destination, "session epoch");
  const epochFile = protectedDirectory.accessPath;
  try {
    removeExistingSessionEpochFile(epochFile);
    invalidateSessionRecords(input);
    const epoch = crypto.randomBytes(32).toString("hex");
    const registration = await callGuard({
      operation: "register_session_epoch",
      session_id: session,
      session_epoch: epoch
    }, 3000);
    if (registration.status !== "PASS" || registration.registered !== true) {
      throw new Error("isolated guard rejected the session epoch");
    }
    const temporary = `${epochFile}.${process.pid}.${crypto.randomBytes(12).toString("hex")}.tmp`;
    let descriptor;
    let createdIdentity;
    try {
      descriptor = fs.openSync(temporary, fs.constants.O_WRONLY | fs.constants.O_CREAT | fs.constants.O_EXCL, 0o600);
      createdIdentity = temporaryFileIdentity(fs.fstatSync(descriptor));
      fs.writeFileSync(descriptor, `${epoch}\n`, "utf8");
      if (process.platform !== "win32") fs.fchmodSync(descriptor, 0o600);
      fs.fsyncSync(descriptor);
      const sealedStats = fs.fstatSync(descriptor);
      validateSessionEpochStats(sealedStats);
      const sealedIdentity = recordIdentity(sealedStats);
      assertSessionEpochPublicationTargetAbsent(epochFile);
      assertProtectedPublicationFile(
        temporary,
        sealedIdentity,
        validateSessionEpochStats,
        "session epoch temporary file changed before publication"
      );
      fs.renameSync(temporary, epochFile);
      const publishedStats = fs.fstatSync(descriptor);
      validateSessionEpochStats(publishedStats);
      assertProtectedPublicationFile(
        epochFile,
        recordIdentity(publishedStats),
        validateSessionEpochStats,
        "session epoch changed during publication"
      );
      fs.closeSync(descriptor);
      descriptor = undefined;
    } finally {
      try {
        removeCreatedTemporaryFile(temporary, createdIdentity, "session epoch", descriptor);
      } finally {
        if (descriptor !== undefined) fs.closeSync(descriptor);
      }
    }
    return epoch;
  } finally {
    closeProtectedDirectory(protectedDirectory, "session epoch");
  }
}

function statePath(input) {
  return path.join(stateDirectory(), `${identity(input)}.json`);
}

function validateRecordStats(stats) {
  if (!stats.isFile() || stats.isSymbolicLink()) {
    throw new Error("delivery grant state must be a regular file");
  }
  if (stats.nlink !== 1) {
    throw new Error("delivery grant state must not have additional hard links");
  }
  if (stats.size < 1 || stats.size > MAX_RECORD_BYTES) {
    throw new Error("delivery grant state has an invalid size");
  }
  if (process.platform !== "win32" && (stats.mode & 0o077) !== 0) {
    throw new Error("delivery grant state permissions are too broad");
  }
  if (typeof process.getuid === "function" && stats.uid !== process.getuid()) {
    throw new Error("delivery grant state has the wrong owner");
  }
}

function recordIdentity(stats) {
  return {
    dev: stats.dev,
    ino: stats.ino,
    nlink: stats.nlink,
    size: stats.size,
    ctimeMs: stats.ctimeMs,
    mtimeMs: stats.mtimeMs
  };
}

function sameRecordIdentity(stats, expected) {
  return expected && stats.dev === expected.dev && stats.ino === expected.ino
    && stats.nlink === expected.nlink && stats.size === expected.size && stats.ctimeMs === expected.ctimeMs
    && stats.mtimeMs === expected.mtimeMs;
}

function sameRenamedRecordIdentity(stats, expected) {
  return expected && stats.dev === expected.dev && stats.ino === expected.ino
    && stats.nlink === expected.nlink && stats.size === expected.size && stats.mtimeMs === expected.mtimeMs;
}

function quarantineAndRemoveExactFile(file, expected, validate, changedBeforeMessage, changedDuringMessage) {
  const current = fs.lstatSync(file);
  validate(current);
  if (!sameRecordIdentity(current, expected)) throw new Error(changedBeforeMessage);
  const noFollow = typeof fs.constants.O_NOFOLLOW === "number" ? fs.constants.O_NOFOLLOW : 0;
  const descriptor = fs.openSync(file, fs.constants.O_RDONLY | noFollow);
  const quarantine = `${file}.${process.pid}.${crypto.randomBytes(12).toString("hex")}.remove`;
  try {
    const opened = fs.fstatSync(descriptor);
    validate(opened);
    if (!sameRecordIdentity(opened, expected)) throw new Error(changedBeforeMessage);
    try {
      fs.lstatSync(quarantine);
      throw new Error(`${changedDuringMessage}: quarantine target already exists`);
    } catch (error) {
      if (!error || error.code !== "ENOENT") throw error;
    }
    fs.renameSync(file, quarantine);
    const held = fs.fstatSync(descriptor);
    const moved = fs.lstatSync(quarantine);
    validate(held);
    validate(moved);
    if (!sameRenamedRecordIdentity(held, expected)
        || !sameRecordIdentity(moved, recordIdentity(held))) {
      throw new Error(changedDuringMessage);
    }
    fs.unlinkSync(quarantine);
    const removed = fs.fstatSync(descriptor);
    if (removed.nlink !== 0) throw new Error(changedDuringMessage);
  } finally {
    fs.closeSync(descriptor);
  }
}

function temporaryFileIdentity(stats) {
  return {
    dev: stats.dev,
    ino: stats.ino,
    nlink: stats.nlink,
    birthtimeMs: stats.birthtimeMs
  };
}

function sameTemporaryFileIdentity(stats, expected) {
  return expected && stats.dev === expected.dev && stats.ino === expected.ino
    && stats.nlink === expected.nlink && stats.birthtimeMs === expected.birthtimeMs;
}

function assertProtectedPublicationFile(file, expected, validate, message) {
  const current = fs.lstatSync(file);
  validate(current);
  if (!sameRecordIdentity(current, expected)) throw new Error(message);
}

function validateCreatedTemporaryFile(stats, expected, label) {
  if (!stats.isFile() || stats.isSymbolicLink() || stats.nlink !== 1
      || (typeof process.getuid === "function" && stats.uid !== process.getuid())
      || !sameTemporaryFileIdentity(stats, expected)) {
    throw new Error(`${label} temporary file changed before cleanup`);
  }
}

function removeCreatedTemporaryFile(file, expected, label, descriptor) {
  if (!expected) return;
  let current;
  try {
    current = fs.lstatSync(file);
  } catch (error) {
    if (error && error.code === "ENOENT") return;
    throw error;
  }
  validateCreatedTemporaryFile(current, expected, label);
  if (descriptor === undefined) {
    throw new Error(`${label} temporary file descriptor unavailable during cleanup`);
  }
  validateCreatedTemporaryFile(fs.fstatSync(descriptor), expected, label);
  const quarantine = `${file}.${process.pid}.${crypto.randomBytes(12).toString("hex")}.cleanup`;
  try {
    fs.lstatSync(quarantine);
    throw new Error(`${label} temporary cleanup quarantine already exists`);
  } catch (error) {
    if (!error || error.code !== "ENOENT") throw error;
  }
  fs.renameSync(file, quarantine);
  const held = fs.fstatSync(descriptor);
  const moved = fs.lstatSync(quarantine);
  if (!sameTemporaryFileIdentity(held, expected)
      || !sameTemporaryFileIdentity(moved, expected)
      || !sameTemporaryFileIdentity(moved, temporaryFileIdentity(held))) {
    throw new Error(`${label} temporary file changed during cleanup`);
  }
  fs.unlinkSync(quarantine);
  if (fs.fstatSync(descriptor).nlink !== 0) {
    throw new Error(`${label} temporary file changed during cleanup`);
  }
}

function readProtectedRecordFile(recordFile) {
  const before = fs.lstatSync(recordFile);
  validateRecordStats(before);
  const noFollow = typeof fs.constants.O_NOFOLLOW === "number" ? fs.constants.O_NOFOLLOW : 0;
  const descriptor = fs.openSync(recordFile, fs.constants.O_RDONLY | noFollow);
  try {
    const opened = fs.fstatSync(descriptor);
    validateRecordStats(opened);
    if (!sameRecordIdentity(opened, recordIdentity(before))) {
      throw new Error("delivery grant state changed while opening");
    }
    const raw = readBoundedUtf8Descriptor(descriptor, MAX_RECORD_BYTES, "delivery grant state")
      .replace(/^\uFEFF/, "");
    const finished = fs.fstatSync(descriptor);
    validateRecordStats(finished);
    if (!sameRecordIdentity(finished, recordIdentity(opened))) {
      throw new Error("delivery grant state changed while reading");
    }
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
      throw new Error("delivery grant state root must be an object");
    }
    return { record: parsed, fileIdentity: recordIdentity(opened) };
  } finally {
    fs.closeSync(descriptor);
  }
}

function readProtectedRecord(destination) {
  const protectedDirectory = openProtectedDirectory(destination, "delivery grant state");
  try {
    return readProtectedRecordFile(protectedDirectory.accessPath);
  } finally {
    closeProtectedDirectory(protectedDirectory, "delivery grant state");
  }
}

function removeExactRecordFile(stateFile, expected) {
  quarantineAndRemoveExactFile(
    stateFile,
    expected,
    validateRecordStats,
    "delivery grant state changed before consumption",
    "delivery grant state changed while quarantining"
  );
}

function removeExactRecord(destination, expected) {
  const protectedDirectory = openProtectedDirectory(destination, "Claude hook state");
  try {
    removeExactRecordFile(protectedDirectory.accessPath, expected);
  } finally {
    closeProtectedDirectory(protectedDirectory, "Claude hook state");
  }
}

function inspectRecordPublicationTarget(stateFile) {
  try {
    return readProtectedRecordFile(stateFile).fileIdentity;
  } catch (error) {
    if (error && error.code === "ENOENT") return null;
    throw error;
  }
}

function assertRecordPublicationTarget(stateFile, expected) {
  let current;
  try {
    current = fs.lstatSync(stateFile);
  } catch (error) {
    if (error && error.code === "ENOENT" && expected === null) return;
    if (error && error.code === "ENOENT") {
      throw new Error("delivery grant state changed before publication");
    }
    throw error;
  }
  validateRecordStats(current);
  if (expected === null || !sameRecordIdentity(current, expected)) {
    throw new Error("delivery grant state changed before publication");
  }
}

function writeRecord(input, record) {
  const destination = statePath(input);
  const protectedDirectory = openProtectedDirectory(destination, "delivery grant state");
  const stateFile = protectedDirectory.accessPath;
  const temporary = `${stateFile}.${process.pid}.${crypto.randomBytes(12).toString("hex")}.tmp`;
  try {
    const existingIdentity = inspectRecordPublicationTarget(stateFile);
    let descriptor;
    let createdIdentity;
    try {
      descriptor = fs.openSync(temporary, fs.constants.O_WRONLY | fs.constants.O_CREAT | fs.constants.O_EXCL, 0o600);
      createdIdentity = temporaryFileIdentity(fs.fstatSync(descriptor));
      fs.writeFileSync(descriptor, `${JSON.stringify(record)}\n`, "utf8");
      if (process.platform !== "win32") fs.fchmodSync(descriptor, 0o600);
      fs.fsyncSync(descriptor);
      const sealedStats = fs.fstatSync(descriptor);
      validateRecordStats(sealedStats);
      const sealedIdentity = recordIdentity(sealedStats);
      assertRecordPublicationTarget(stateFile, existingIdentity);
      assertProtectedPublicationFile(
        temporary,
        sealedIdentity,
        validateRecordStats,
        "delivery grant temporary file changed before publication"
      );
      fs.renameSync(temporary, stateFile);
      const publishedStats = fs.fstatSync(descriptor);
      validateRecordStats(publishedStats);
      assertProtectedPublicationFile(
        stateFile,
        recordIdentity(publishedStats),
        validateRecordStats,
        "delivery grant state changed during publication"
      );
      fs.closeSync(descriptor);
      descriptor = undefined;
    } finally {
      try {
        removeCreatedTemporaryFile(temporary, createdIdentity, "delivery grant", descriptor);
      } finally {
        if (descriptor !== undefined) fs.closeSync(descriptor);
      }
    }
  } finally {
    closeProtectedDirectory(protectedDirectory, "delivery grant state");
  }
}

function readRecord(input) {
  const destination = statePath(input);
  try {
    return { destination, ...readProtectedRecord(destination) };
  } catch (error) {
    if (error && error.code === "ENOENT") return { destination, record: null, fileIdentity: null };
    throw error;
  }
}

function invalidateAgentRecord(input) {
  const destination = statePath(input);
  const protectedDirectory = openProtectedDirectory(destination, "delivery grant state");
  const stateFile = protectedDirectory.accessPath;
  try {
    try {
      const { fileIdentity } = readProtectedRecordFile(stateFile);
      removeExactRecordFile(stateFile, fileIdentity);
    } catch (error) {
      if (!error || error.code !== "ENOENT") throw error;
    }
  } finally {
    closeProtectedDirectory(protectedDirectory, "delivery grant state");
  }
}

function invalidateSessionRecords(input) {
  const directory = stateDirectory();
  const expectedSession = sessionHash(input);
  const legacyMainRecordName = path.basename(statePath(input));
  try {
    fs.lstatSync(directory);
  } catch (error) {
    if (error && error.code === "ENOENT") return;
    throw error;
  }
  const anchor = path.join(directory, ".session-invalidation-anchor");
  const protectedDirectory = openProtectedDirectory(anchor, "Claude hook state");
  const stateAccessDirectory = path.dirname(protectedDirectory.accessPath);
  try {
    const entries = fs.readdirSync(stateAccessDirectory, { withFileTypes: true });
    for (const entry of entries) {
      if ((!entry.isFile() && !entry.isSymbolicLink()) || !entry.name.endsWith(".json")) continue;
      const candidate = path.join(stateAccessDirectory, entry.name);
      const { record, fileIdentity } = readProtectedRecordFile(candidate);
      const legacyGrant = typeof record.session_sha256 !== "string"
        && typeof record.delivery_grant === "string"
        && Number.isFinite(record.authorized_at);
      const belongsToSession = entry.name === legacyMainRecordName
        || record.session_sha256 === expectedSession || legacyGrant;
      if (!belongsToSession) continue;
      removeExactRecordFile(candidate, fileIdentity);
    }
  } finally {
    closeProtectedDirectory(protectedDirectory, "Claude hook state");
  }
}

function emit(payload) {
  if (payload) process.stdout.write(`${JSON.stringify(payload)}\n`);
}

function blocked(reason) {
  return { decision: "block", reason };
}

function hostReleasePolicy(environment = process.env) {
  const hasLanguage = Object.prototype.hasOwnProperty.call(environment, "BLUN_LANGUAGE_GUARD_LANGUAGE");
  const hasTaskKind = Object.prototype.hasOwnProperty.call(environment, "BLUN_LANGUAGE_GUARD_TASK_KIND");
  const hasProfile = Object.prototype.hasOwnProperty.call(environment, "BLUN_LANGUAGE_GUARD_PROFILE_ID");
  const hasRewriteSource = Object.prototype.hasOwnProperty.call(environment, "BLUN_LANGUAGE_GUARD_REWRITE_SOURCE_B64");
  const hasRewriteRequest = Object.prototype.hasOwnProperty.call(environment, "BLUN_LANGUAGE_GUARD_REWRITE_REQUEST_ID");
  const hasRewriteContentType = Object.prototype.hasOwnProperty.call(environment, "BLUN_LANGUAGE_GUARD_REWRITE_CONTENT_TYPE");
  if (!hasLanguage && !hasTaskKind && !hasProfile && !hasRewriteSource
      && !hasRewriteRequest && !hasRewriteContentType) return null;
  const language = hasLanguage ? String(environment.BLUN_LANGUAGE_GUARD_LANGUAGE || "").trim() : "";
  const taskKind = hasTaskKind ? String(environment.BLUN_LANGUAGE_GUARD_TASK_KIND || "").trim().toLowerCase() : "";
  const profileId = hasProfile ? String(environment.BLUN_LANGUAGE_GUARD_PROFILE_ID || "").trim() : "";
  const rewriteRequestId = hasRewriteRequest
    ? String(environment.BLUN_LANGUAGE_GUARD_REWRITE_REQUEST_ID || "").trim() : "";
  const rewriteContentType = hasRewriteContentType
    ? String(environment.BLUN_LANGUAGE_GUARD_REWRITE_CONTENT_TYPE || "").trim() : "";
  if (hasLanguage && (!EXACT_LANGUAGE.test(language) || ["auto", "all"].includes(language.toLowerCase()))) {
    throw new Error("host release language must be an exact language or locale tag");
  }
  if (hasTaskKind && !["response", "translation", "rewrite"].includes(taskKind)) {
    throw new Error("host release task kind must be response, translation, or rewrite");
  }
  if (hasProfile && (!profileId || profileId.length > 256 || profileId.includes("\0"))) {
    throw new Error("host rewrite profile ID must be a non-empty bounded string");
  }
  if ((taskKind === "rewrite") !== hasProfile) {
    throw new Error("host rewrite policy must bind task kind and profile ID together");
  }
  if (taskKind === "rewrite" && !hasLanguage) {
    throw new Error("host rewrite policy must bind an exact language or locale");
  }
  const rewriteBindingsPresent = hasRewriteSource && hasRewriteRequest && hasRewriteContentType;
  if ((taskKind === "rewrite") !== rewriteBindingsPresent) {
    throw new Error("host rewrite policy must bind the exact original, request ID and content type together");
  }
  let rewriteSource = "";
  if (taskKind === "rewrite") {
    const encoded = String(environment.BLUN_LANGUAGE_GUARD_REWRITE_SOURCE_B64 || "");
    if (!encoded || encoded.length > Math.ceil(MAX_INPUT_BYTES * 4 / 3) + 4
        || !/^(?:[A-Za-z0-9+/]{4})*(?:[A-Za-z0-9+/]{2}==|[A-Za-z0-9+/]{3}=)?$/.test(encoded)) {
      throw new Error("host rewrite original must be canonical bounded base64");
    }
    const bytes = Buffer.from(encoded, "base64");
    if (bytes.length === 0 || bytes.length > MAX_INPUT_BYTES || bytes.toString("base64") !== encoded) {
      throw new Error("host rewrite original must be canonical bounded base64");
    }
    rewriteSource = new TextDecoder("utf-8", { fatal: true }).decode(bytes);
    if (!rewriteSource || rewriteSource.includes("\0")) {
      throw new Error("host rewrite original must be non-empty UTF-8 text");
    }
    if (!rewriteRequestId || rewriteRequestId.length > 256 || rewriteRequestId.includes("\0")) {
      throw new Error("host rewrite request ID must be a non-empty bounded string");
    }
    if (!new Set(["prose", "headline", "cta", "marketing", "ui", "documentation", "seo", "legal"])
      .has(rewriteContentType)) {
      throw new Error("host rewrite content type is invalid");
    }
  }
  return { language, taskKind, profileId, rewriteSource, rewriteRequestId, rewriteContentType };
}

function releaseToolForTask(taskKind) {
  if (taskKind === "translation") return "release_translation";
  if (taskKind === "rewrite") return "rewrite_text";
  return "release_response";
}

function hostPolicyInstruction() {
  let policy;
  try {
    policy = hostReleasePolicy();
  } catch (_) {
    return "The trusted host release policy is invalid. Fail closed: do not call a release tool, finish, or deliver natural-language output until the host policy is repaired.";
  }
  if (!policy) return "";
  const parts = [];
  if (policy.taskKind) {
    const tool = releaseToolForTask(policy.taskKind);
    parts.push(`The trusted host requires ${tool}; do not use the other release purpose.`);
  }
  if (policy.language) {
    parts.push(`Pass language exactly as ${JSON.stringify(policy.language)}. Do not substitute a base language or another locale.`);
  }
  if (policy.profileId) {
    parts.push(`Pass profile_id exactly as ${JSON.stringify(policy.profileId)}. The host, not the model, selected this rewrite profile.`);
  }
  if (policy.taskKind === "rewrite") {
    parts.push("The host fixed the exact original, request identity and content type; rewrite_text inputs are replaced with those trusted values.");
  }
  return parts.join(" ");
}

async function preTool(input) {
  const toolName = String(input.tool_name || "");
  const purpose = toolName.endsWith("__release_translation") ? "translation"
    : toolName.endsWith("__release_response") ? "response"
      : toolName.endsWith("__rewrite_text") ? "rewrite" : "";
  if (!purpose) return;
  let policy;
  try {
    policy = hostReleasePolicy();
  } catch (error) {
    emit({
      hookSpecificOutput: {
        hookEventName: "PreToolUse",
        permissionDecision: "deny",
        permissionDecisionReason: `BLUN Language Guard blocked an invalid host release policy: ${error.message}.`,
      }
    });
    return;
  }
  if (!policy && purpose !== "response") {
    if (purpose === "rewrite") {
      emit({
        hookSpecificOutput: {
          hookEventName: "PreToolUse",
          permissionDecision: "deny",
          permissionDecisionReason: "The trusted host must classify this turn as rewrite and select a registered rewrite profile before rewrite_text can run.",
        }
      });
    }
    return;
  }
  if (policy?.taskKind && policy.taskKind !== purpose) {
    const required = releaseToolForTask(policy.taskKind);
    emit({
      hookSpecificOutput: {
        hookEventName: "PreToolUse",
        permissionDecision: "deny",
        permissionDecisionReason: `The trusted host requires ${required} for this turn.`,
      }
    });
    return;
  }
  const toolInput = input.tool_input && typeof input.tool_input === "object" && !Array.isArray(input.tool_input)
    ? input.tool_input : {};
  const language = policy?.language || (typeof toolInput.language === "string" ? toolInput.language : "");
  const updatedInput = {
    ...toolInput,
    ...(policy?.language ? { language: policy.language } : {}),
    ...(policy?.profileId ? { profile_id: policy.profileId } : {}),
    ...(purpose === "rewrite" ? {
      source_text: policy?.rewriteSource,
      request_id: policy?.rewriteRequestId,
      content_type: policy?.rewriteContentType,
    } : {})
  };
  if (purpose === "rewrite") {
    if (!policy || policy.taskKind !== "rewrite" || !policy.profileId) {
      emit({
        hookSpecificOutput: {
          hookEventName: "PreToolUse",
          permissionDecision: "deny",
          permissionDecisionReason: "The trusted host has not supplied a complete rewrite policy.",
        }
      });
      return;
    }
    if (typeof updatedInput.source_text !== "string" || !updatedInput.source_text) {
      emit({
        hookSpecificOutput: {
          hookEventName: "PreToolUse",
          permissionDecision: "deny",
          permissionDecisionReason: "The complete original text is required for meaning-preserving rewrite review.",
        }
      });
      return;
    }
    try {
      const { session, agent } = hookIdentity(input);
      const { epoch } = readSessionEpoch(input);
      const contentType = updatedInput.content_type;
      const prepared = await callGuard({
        operation: "prepare_rewrite_context",
        task_kind: "rewrite",
        source_text: updatedInput.source_text,
        language: policy.language,
        profile_id: policy.profileId,
        request_id: updatedInput.request_id,
        content_type: contentType,
        session_id: session,
        session_epoch: epoch,
        agent_id: agent,
        channel: "claude-pre-tool"
      });
      if (prepared.status !== "PASS" || typeof prepared.rewrite_context_token !== "string") {
        throw new Error("rewrite context was not issued");
      }
      updatedInput.rewrite_context_token = prepared.rewrite_context_token;
      updatedInput.session_id = session;
      updatedInput.session_epoch = epoch;
      updatedInput.agent_id = agent;
    } catch (_) {
      emit({
        hookSpecificOutput: {
          hookEventName: "PreToolUse",
          permissionDecision: "deny",
          permissionDecisionReason: "BLUN Language Guard could not bind this rewrite to the trusted host, exact original, profile, session and writer identity. Repair the host integration and retry."
        }
      });
      return;
    }
  }
  if (purpose === "response") {
    try {
      if (!EXACT_LANGUAGE.test(language) || ["auto", "all"].includes(language.toLowerCase())) {
        throw new Error("response language must be an exact host-approved language tag");
      }
      if (typeof updatedInput.target_text !== "string" || !updatedInput.target_text) {
        throw new Error("response candidate is missing");
      }
      const { session, agent } = hookIdentity(input);
      const { epoch } = readSessionEpoch(input);
      const prepared = await callGuard({
        operation: "prepare_response_review",
        task_kind: "response",
        target_text: updatedInput.target_text,
        language,
        content_type: typeof updatedInput.content_type === "string" ? updatedInput.content_type : "prose",
        session_id: session,
        session_epoch: epoch,
        agent_id: agent,
        channel: "claude-pre-tool"
      });
      if (prepared.status !== "PASS" || typeof prepared.review_context_token !== "string") {
        throw new Error("response review context was not issued");
      }
      updatedInput.review_context_token = prepared.review_context_token;
    } catch (_) {
      emit({
        hookSpecificOutput: {
          hookEventName: "PreToolUse",
          permissionDecision: "deny",
          permissionDecisionReason: "BLUN Language Guard could not prepare the mandatory isolated response review. Repair the trusted host integration and retry."
        }
      });
      return;
    }
  }
  emit({
    hookSpecificOutput: {
      hookEventName: "PreToolUse",
      updatedInput,
      additionalContext: purpose === "rewrite"
        ? `The trusted host fixed this rewrite to language ${JSON.stringify(policy.language)} and profile ${JSON.stringify(policy.profileId)}. Only the Guard-returned target may be delivered.`
        : policy?.language
        ? `The trusted host fixed this release to language ${JSON.stringify(policy.language)} and prepared one source-blind review context.`
        : "The trusted host prepared one source-blind review context for this exact response candidate.",
    }
  });
}

function isDirectTelegramDeliveryTool(toolName) {
  return /^mcp__.*telegram.*__(?:reply|send|send_message|sendMessage)$/i.test(String(toolName || ""));
}

function preDelivery(input) {
  if (!isDirectTelegramDeliveryTool(input.tool_name)) return;
  emit({
    hookSpecificOutput: {
      hookEventName: "PreToolUse",
      permissionDecision: "deny",
      permissionDecisionReason: "Direct Telegram delivery is disabled by mandatory BLUN Translate Native. Return the verified final response normally; the host-owned bridge must deliver it after Stop verification."
    }
  });
}

function blockedStop(input, reason) {
  const repeatedStop = input && input.stop_hook_active === true
    && ["Stop", "SubagentStop"].includes(String(input.hook_event_name || ""));
  if (!repeatedStop) return blocked(reason);
  return {
    continue: false,
    stopReason: "BLUN Language Guard stopped an unverified response after the protected correction attempt failed. Reconnect or repair the guard, then retry the response."
  };
}

function malformedStopState() {
  return {
    continue: false,
    stopReason: "BLUN Language Guard stopped a response after receiving invalid Claude stop state. Repair or reconnect the hook, then retry the response."
  };
}

function startupMessage(eventName, healthy) {
  const subject = eventName === "SubagentStart" ? "This subagent" : "This Claude session";
  const policyInstruction = hostPolicyInstruction();
  if (!healthy) {
    return `${subject} is protected by mandatory BLUN Translate Native, but its isolated guard is unavailable. Fail closed: do not finish or deliver natural-language output until the service is healthy.${policyInstruction ? ` ${policyInstruction}` : ""}`;
  }
  return `${subject} is protected by mandatory BLUN Translate Native. Before every natural-language final answer call release_response with the exact final text. For translations load the translate-native skill and call release_translation with the complete source and target. For a trusted-host-classified same-language revision call rewrite_text with the complete original; only its returned target may become the final response. Never call a Telegram reply or send tool directly; after Stop verifies the exact final response, the host-owned bridge delivers it. Do not rely on another agent's release: the final visible text must use a fresh grant bound to this session and agent identity. Rewrite output must remain byte-for-byte identical; response and translation output may differ only by documented transport normalization.${policyInstruction ? ` ${policyInstruction}` : ""}`;
}

async function startupContext(eventName) {
  try {
    const result = await callGuard({ operation: "health" }, 3000);
    const healthy = result.status === "ok" && result.isolated_key === true;
    emit({
      hookSpecificOutput: {
        hookEventName: eventName,
        additionalContext: startupMessage(eventName, healthy)
      }
    });
  } catch (_) {
    emit({
      hookSpecificOutput: {
        hookEventName: eventName,
        additionalContext: startupMessage(eventName, false)
      }
    });
  }
}

async function sessionStart(input) {
  try {
    await beginSessionEpoch(input);
  } catch (_) {
    emit({
      hookSpecificOutput: {
        hookEventName: "SessionStart",
        additionalContext: "This Claude session is protected by mandatory BLUN Translate Native, but its delivery epoch could not be renewed. Fail closed: do not finish or deliver natural-language output until protected session state is repaired and SessionStart succeeds."
      }
    });
    return;
  }
  return startupContext("SessionStart");
}

async function subagentStart() {
  return startupContext("SubagentStart");
}

function promptBoundary(input) {
  try {
    invalidateSessionRecords(input);
  } catch (_) {
    emit(blocked("BLUN Language Guard could not invalidate release state from the prior turn. The prompt is blocked to prevent cross-turn receipt reuse."));
    return;
  }
  const policyInstruction = hostPolicyInstruction();
  if (policyInstruction) {
    emit({
      hookSpecificOutput: {
        hookEventName: "UserPromptSubmit",
        additionalContext: policyInstruction,
      }
    });
  }
}

async function stopFailure(input) {
  try {
    await beginSessionEpoch(input);
  } catch (_) {
    // beginSessionEpoch removes the old local marker before service registration.
    // Claude ignores StopFailure output and exit status, so any incomplete
    // rotation remains silent and fail-closed until SessionStart repairs it.
  }
}

async function sessionEnd(input) {
  let session;
  try {
    session = hookIdentity(input).session;
  } catch (_) {
    return;
  }
  let previousEpoch = "";
  try {
    const current = readSessionEpoch(input);
    previousEpoch = current.epoch;
    removeExactRecord(current.destination, current.fileIdentity);
  } catch (_) {}
  try { invalidateSessionRecords(input); } catch (_) {}
  if (!previousEpoch) return;
  try {
    await callGuard({
      operation: "retire_session_epoch",
      session_id: session,
      session_epoch: previousEpoch
    }, 700);
  } catch (_) {
    // SessionEnd cannot block termination. Local authority is already gone;
    // a later SessionStart must establish a fresh service-authoritative epoch.
  }
}

function invalidateReleaseState(input, failureReason) {
  try {
    invalidateAgentRecord(input);
    return true;
  } catch (_) {
    emit(blocked(failureReason));
    return false;
  }
}

function rejectRelease(input, reason) {
  if (!invalidateReleaseState(
    input,
    "BLUN Language Guard could not invalidate stale release state after rejecting a release attempt. Do not finish or deliver natural-language output until protected state is repaired."
  )) return;
  emit(blocked(reason));
}

async function postTool(input) {
  const toolName = String(input.tool_name || "");
  const purpose = toolName.endsWith("__release_translation") ? "translation"
    : toolName.endsWith("__release_response") ? "response"
      : toolName.endsWith("__rewrite_text") ? "rewrite" : "";
  if (!purpose) return;
  const { session, agent } = hookIdentity(input);
  if (!invalidateReleaseState(
    input,
    "BLUN Language Guard could not clear the prior release before processing a new attempt. The new receipt is not trusted; repair protected state and release the exact final text again."
  )) return;
  let sessionEpoch;
  try {
    sessionEpoch = readSessionEpoch(input).epoch;
  } catch (_) {
    rejectRelease(input, "BLUN Language Guard has no valid epoch for this Claude session. Start or resume the session again, then release the exact final text with a fresh receipt.");
    return;
  }
  const args = input.tool_input;
  const release = findRelease(input.tool_response);
  if (!args || typeof args !== "object" || !release) {
    rejectRelease(input, "BLUN Language Guard returned no usable release receipt. Correct the finding and call the proper release tool again.");
    return;
  }
  const target = purpose === "rewrite"
    ? (typeof release.target_text === "string" ? release.target_text : "")
    : (typeof args.target_text === "string" ? args.target_text : "");
  const source = ["translation", "rewrite"].includes(purpose) && typeof args.source_text === "string"
    ? args.source_text : "";
  const language = typeof args.language === "string" ? args.language : "";
  let policy;
  try {
    policy = hostReleasePolicy();
  } catch (_) {
    rejectRelease(input, "The trusted host release policy is invalid. Repair it before releasing or delivering natural-language output.");
    return;
  }
  if (policy?.taskKind && policy.taskKind !== purpose) {
    const required = releaseToolForTask(policy.taskKind);
    rejectRelease(input, `The trusted host requires ${required} for this turn. Call that release tool with a fresh candidate.`);
    return;
  }
  if (policy?.language && policy.language !== language) {
    rejectRelease(input, `The release used the wrong language tag. Retry with language exactly ${JSON.stringify(policy.language)}.`);
    return;
  }
  if (purpose === "rewrite") {
    if (!policy || policy.taskKind !== "rewrite" || !policy.profileId
        || args.profile_id !== policy.profileId || release.task_kind !== "rewrite"
        || source !== policy.rewriteSource
        || args.request_id !== policy.rewriteRequestId
        || args.content_type !== policy.rewriteContentType
        || !source || !target) {
      rejectRelease(input, "The rewrite result is not bound to the trusted host task, original, profile, and exact Guard-returned target. Retry through rewrite_text.");
      return;
    }
  }
  const request = {
    operation: "authorize_delivery",
    task_kind: purpose,
    source_text: source,
    target_text: target,
    language,
    release_token: release.release_token,
    content_type: typeof args.content_type === "string" ? args.content_type : "prose",
    short_text_reviewed: args.short_text_reviewed === true,
    ...(purpose === "rewrite" ? {
      profile_id: policy.profileId,
      request_id: policy.rewriteRequestId,
    } : {}),
    agent_id: agent,
    session_id: session,
    session_epoch: sessionEpoch,
    channel: "claude-hook"
  };
  try {
    const verification = await callGuard(request);
    if (verification.valid !== true || typeof verification.delivery_grant !== "string") {
      rejectRelease(input, "The isolated BLUN verifier rejected this receipt. Do not reuse it; correct and release the exact final text again.");
      return;
    }
    writeRecord(input, {
      delivery_grant: verification.delivery_grant,
      session_sha256: sessionHash(input),
      session_epoch_sha256: textHash(sessionEpoch),
      source_sha256: purpose === "rewrite" ? exactTextHash(source) : textHash(source),
      target_sha256: purpose === "rewrite" ? exactTextHash(target) : textHash(target),
      language,
      task_kind: purpose,
      content_type: typeof args.content_type === "string" ? args.content_type : "prose",
      short_text_reviewed: args.short_text_reviewed === true,
      ...(purpose === "rewrite" ? {
        profile_id: policy.profileId,
        request_id: policy.rewriteRequestId,
      } : {}),
      channel: "claude-hook",
      authorized_at: Date.now()
    });
  } catch (_) {
    rejectRelease(input, "The isolated BLUN verifier is unavailable. Fail closed and reconnect the language guard before finishing.");
  }
}

function postToolFailure(input) {
  const toolName = String(input.tool_name || "");
  if (!toolName.endsWith("__release_response") && !toolName.endsWith("__release_translation")
      && !toolName.endsWith("__rewrite_text")) return;
  try {
    invalidateAgentRecord(input);
    emit({
      decision: "block",
      reason: "The BLUN release tool failed, so no response is authorized. Reconnect the language guard and retry the correct release tool with the exact final text.",
      hookSpecificOutput: {
        hookEventName: "PostToolUseFailure",
        additionalContext: "Fail closed after this release-tool failure. Any earlier unconsumed grant for this session and agent has been invalidated. Do not finish, reuse an earlier release, or deliver unchecked natural-language text. Reconnect the BLUN Language Guard, then call rewrite_text for a host-classified same-language revision, release_translation for a translation, or release_response for a new final answer. Stop and SubagentStop remain the authoritative delivery boundary."
      }
    });
  } catch (_) {
    emit(blocked("BLUN Language Guard could not invalidate stale release state after the release tool failed. Do not finish or deliver natural-language output until the guard and its protected state are repaired."));
  }
}

async function stop(input, expectedEvent) {
  if (!input || input.hook_event_name !== expectedEvent) {
    emit(blockedStop(input, `The BLUN hook route expected ${expectedEvent} input and cannot trust this mismatched event. Fail closed and retry through the configured Claude hook.`));
    return;
  }
  if (typeof input.stop_hook_active !== "boolean") {
    emit(malformedStopState());
    return;
  }
  if (!input || typeof input.last_assistant_message !== "string") {
    emit(blockedStop(input, "The BLUN hook received no valid last_assistant_message and cannot verify the actual final response. Fail closed and retry after Claude supplies the documented Stop output field."));
    return;
  }
  let hook;
  try {
    hook = hookIdentity(input, expectedEvent === "SubagentStop" ? "required" : "forbidden");
  } catch (_) {
    emit(blockedStop(input, "The BLUN hook received no valid explicit Claude identity for this stop event. Fail closed and retry after Claude supplies the documented identity fields."));
    return;
  }
  const target = input.last_assistant_message;
  const naturalLanguage = hasNaturalLanguage(target);
  try {
    const { session, agent } = hook;
    const { destination, record, fileIdentity } = readRecord(input);
    const { epoch: sessionEpoch } = readSessionEpoch(input);
    const fresh = record && Number.isFinite(record.authorized_at)
      && Date.now() - record.authorized_at >= 0
      && Date.now() - record.authorized_at <= MAX_RECORD_AGE_MS;
    const usable = fresh && typeof record.delivery_grant === "string"
      && record.session_epoch_sha256 === textHash(sessionEpoch);
    if (record) removeExactRecord(destination, fileIdentity);
    if (usable) {
      try {
        const policy = hostReleasePolicy();
        if (policy?.taskKind && policy.taskKind !== record.task_kind) {
          throw new Error("current host task policy does not match the authorized result");
        }
        if (policy?.language && policy.language !== record.language) {
          throw new Error("current host language policy does not match the authorized result");
        }
        if (record.task_kind === "rewrite" || policy?.taskKind === "rewrite") {
          if (!policy || policy.taskKind !== "rewrite"
              || policy.language !== record.language
              || policy.profileId !== record.profile_id
              || policy.rewriteRequestId !== record.request_id
              || policy.rewriteContentType !== record.content_type
              || exactTextHash(policy.rewriteSource) !== record.source_sha256) {
            throw new Error("current host rewrite policy does not match the authorized result");
          }
        }
        const result = await callGuard({
          operation: "consume_delivery",
          delivery_grant: record.delivery_grant,
          source_sha256: record.source_sha256,
          target_text: target,
          language: record.language,
          task_kind: record.task_kind,
          content_type: record.content_type,
          short_text_reviewed: record.short_text_reviewed === true,
          ...(record.task_kind === "rewrite" ? {
            profile_id: record.profile_id,
            request_id: record.request_id,
          } : {}),
          session_id: session,
          agent_id: agent,
          session_epoch: sessionEpoch,
          channel: record.channel
        });
        const targetMatches = record.task_kind === "rewrite"
          ? record.target_sha256 === exactTextHash(target)
          : record.target_sha256 === textHash(target);
        if (naturalLanguage && targetMatches && result.valid === true) return;
      } catch (error) {
        if (naturalLanguage) throw error;
      }
    }
  } catch (_) {
    if (!naturalLanguage) return;
    emit(blockedStop(input, "The BLUN hook could not verify its protected release state. Fail closed and call the correct release tool again."));
    return;
  }
  if (!naturalLanguage) return;
  emit(blockedStop(input,
    "The exact final response has no fresh verified BLUN receipt. For a host-classified same-language revision call rewrite_text with the complete original and selected profile; for a translation call release_translation; otherwise call release_response. Do not edit the text after release."
  ));
}

async function readInput() {
  const chunks = [];
  let size = 0;
  for await (const chunk of process.stdin) {
    size += chunk.length;
    if (size > MAX_INPUT_BYTES) throw new Error("Claude hook input is too large");
    chunks.push(chunk);
  }
  const parsed = JSON.parse(Buffer.concat(chunks).toString("utf8").replace(/^\uFEFF/, ""));
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) throw new Error("Claude hook input must be an object");
  return parsed;
}

function requiresRelease(environment = process.env) {
  const task = String(environment.BLUN_LANGUAGE_GUARD_TASK_KIND || "").trim().toLowerCase();
  // Ignore stale response locale/mandatory settings, but validate publication policy.
  if (task && !["response", "translation", "rewrite"].includes(task)) {
    throw new Error("invalid trusted task kind");
  }
  if (task === "translation" || task === "rewrite"
      || environment.BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW === "1") {
    return true;
  }
  return false;
}

async function main() {
  const mode = process.argv[2];
  const input = await readInput();
  currentHookInput = input;
  if (!requiresRelease()) {
    const tool = String(input.tool_name || "");
    if (mode === "pre-tool" && /release_response$/.test(tool)) {
      emit({ hookSpecificOutput: { hookEventName: "PreToolUse",
        permissionDecision: "deny",
        permissionDecisionReason: "Ordinary response review is disabled by host configuration (BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW is not 1). Translations, localizations, and publication texts must use trusted translation routing and release_translation.",
      } });
      return;
    }
    // Publication tools still enter their protected path. Rewrite requires host bindings.
    if (!["pre-tool", "post-tool", "post-tool-failure"].includes(mode)
        || !/(?:release_translation|rewrite_text)$/.test(tool)) {
      if (["session-start", "subagent-start", "prompt-boundary"].includes(mode)) {
        emit({ hookSpecificOutput: {
          hookEventName: mode === "session-start" ? "SessionStart"
            : mode === "subagent-start" ? "SubagentStart" : "UserPromptSubmit",
          additionalContext: "Ordinary conversations do not require release_response or a second model review. Keep native spelling and diacritics. Published translations require trusted task_kind: translation and release_translation; requested same-language revisions require trusted task_kind: rewrite and rewrite_text. The legacy MANDATORY setting does not enable response review.",
        } });
      }
      return;
    }
    if (!["translation", "rewrite"].includes(hostReleasePolicy()?.taskKind)) {
      if (mode === "pre-tool") {
        emit({ hookSpecificOutput: { hookEventName: "PreToolUse",
          permissionDecision: "deny",
          permissionDecisionReason: "The trusted host must classify publication as translation or rewrite before release.",
        } });
      } else {
        emit(blocked("The trusted host must classify this publication as translation or rewrite before releasing it."));
      }
      return;
    }
  }
  if (mode === "session-start") return sessionStart(input);
  if (mode === "subagent-start") return subagentStart(input);
  if (mode === "prompt-boundary") {
    const task = String(process.env.BLUN_LANGUAGE_GUARD_TASK_KIND || "").trim().toLowerCase();
    if (["translation", "rewrite"].includes(task)) {
      try { readSessionEpoch(input); }
      catch (error) {
        if (error?.code !== "ENOENT") throw error;
        // A conversation can acquire its first protected publication task later.
        // Registration succeeds before any local marker is published.
        await beginSessionEpoch(input);
      }
    }
    return promptBoundary(input);
  }
  if (mode === "stop-failure") return stopFailure(input);
  if (mode === "session-end") return sessionEnd(input);
  if (mode === "pre-delivery") return preDelivery(input);
  if (mode === "pre-tool") return preTool(input);
  if (mode === "post-tool") return postTool(input);
  if (mode === "post-tool-failure") return postToolFailure(input);
  if (mode === "stop") return stop(input, "Stop");
  if (mode === "subagent-stop") return stop(input, "SubagentStop");
  throw new Error("unknown Claude hook mode");
}

if (require.main === module) {
  main().catch(() => {
    emit(blockedStop(currentHookInput, "BLUN language hook failed closed. Repair or reconnect the guard and retry the exact release."));
    process.exitCode = 0;
  });
}

module.exports = { requiresRelease, beginSessionEpoch, blockedStop, canonicalText, findRelease, hasNaturalLanguage, hookIdentity, hostReleasePolicy, invalidateAgentRecord, invalidateSessionRecords, isDirectTelegramDeliveryTool, postToolFailure, preDelivery, preTool, readProtectedDeliveryPolicy, readProtectedRecord, readProtectedServiceToken, readSessionEpoch, removeExactRecord, sessionEnd, sessionHash, stopFailure, textHash, writeRecord };

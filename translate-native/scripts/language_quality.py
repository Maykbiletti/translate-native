#!/usr/bin/env python3
"""Language identity, bidi, glossary, and signed release-receipt primitives."""

from __future__ import annotations

import base64
import contextlib
import hashlib
import hmac
import json
import os
import re
import stat
import time
import unicodedata
from collections import defaultdict
from statistics import mean, pstdev
from pathlib import Path
from typing import Any


def _load_version() -> str:
    here = Path(__file__).resolve()
    candidates: list[Path] = []
    if len(here.parents) > 1:
        candidates.append(here.parents[1] / "VERSION")
    candidates.append(here.parent / "VERSION")
    if len(here.parents) > 2:
        repo_root = here.parents[2]
        if (
            (repo_root / "installer" / "blun_language_guard.py").is_file()
            and (repo_root / "translate-native" / "SKILL.md").is_file()
        ):
            candidates.append(repo_root / "VERSION")
    for candidate in candidates:
        try:
            value = candidate.read_text(encoding="utf-8-sig").strip()
        except OSError:
            continue
        if value:
            return value
    return "0.0.0-unversioned"


VERSION = _load_version()
MAX_SIGNING_KEY_BYTES = 64 * 1024
DANGEROUS_BIDI = {"\u202a", "\u202b", "\u202c", "\u202d", "\u202e"}
ISOLATE_OPENERS = {"\u2066", "\u2067", "\u2068"}
ISOLATE_CLOSER = "\u2069"
SCRIPT_RANGES = {
    "Cyrl": ((0x0400, 0x052F),),
    "Grek": ((0x0370, 0x03FF),),
    "Arab": ((0x0600, 0x06FF), (0x0750, 0x077F), (0x08A0, 0x08FF)),
    "Hebr": ((0x0590, 0x05FF),),
    "Hang": ((0xAC00, 0xD7AF),),
    "Hani": ((0x3400, 0x4DBF), (0x4E00, 0x9FFF)),
    "Jpan": ((0x3040, 0x30FF), (0x3400, 0x9FFF)),
    "Latn": ((0x0041, 0x007A), (0x00C0, 0x024F)),
}
LANGUAGE_SCRIPTS = {
    "ar": "Arab", "fa": "Arab", "ur": "Arab", "he": "Hebr",
    "el": "Grek", "ru": "Cyrl", "uk": "Cyrl", "bg": "Cyrl",
    "mk": "Cyrl", "ko": "Hang", "ja": "Jpan", "zh": "Hani",
}


def canonical_text(text: str) -> str:
    """Normalize transport-only differences without hiding character corruption."""
    return unicodedata.normalize("NFC", text.removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n"))


def canonical_hash(text: str) -> str:
    return hashlib.sha256(canonical_text(text).encode("utf-8")).hexdigest()


def prose_style_report(text: str, language: str, content_type: str,
                       masked_text: str) -> dict[str, Any]:
    """Advisory surface measurements, never authorship or semantic proof.

    Offsets refer to the exact original text. Callers supply the existing
    length-preserving technical mask; unsupported formats are not assessed.
    """
    report = {
        "profile_version": "prose-style-v1",
        "target_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        "language": language, "content_type": content_type,
        "status": "NOT_ASSESSED", "authorship": "NOT_ASSESSED",
        "semantic_repetition": "REQUIRES_NATIVE_REVIEW",
        "native_quality": "REQUIRES_NATIVE_REVIEW",
        "findings": [], "metrics": {},
    }
    base = language.lower().replace("_", "-").split("-")[0]
    # The lexical measurements need word-delimited prose. Other languages still
    # receive mandatory semantic native review, never an invented clean score.
    word_delimited = {"bg", "hr", "cs", "da", "nl", "en", "et", "fi", "fr",
                      "de", "el", "hu", "ga", "it", "lv", "lt", "mt", "pl",
                      "pt", "ro", "sk", "sl", "es", "sv", "ru", "uk", "tr",
                      "ca", "eu", "nb", "nn", "is", "id", "ms", "vi"}
    if (base not in word_delimited
            or content_type not in {"prose", "marketing", "documentation"}
            or len(masked_text) != len(text)
            or re.search(r"<[/!A-Za-z]|^\s*[\[{]", text)):
        return report
    # Avoid scoring quoted blocks, lists, headings and tables as narrative.
    prose = re.sub(r"(?m)^\s*(?:>|#|[-*+]\s|\d+[.)]\s|\|)[^\n]*",
                   lambda match: " " * len(match[0]), masked_text)
    # Protect common German abbreviations and decimals from sentence splitting.
    prose = re.sub(r"\b(?:z\.\s*B\.|d\.\s*h\.|u\.\s*a\.|bzw\.|Dr\.|Prof\.|ca\.)|(?<=\d)\.(?=\d)",
                   lambda match: match[0].replace(".", "·"), prose)
    sentences = []
    offset = 0
    for boundary in re.finditer(r"[.!?]+[\"”’»]*", prose):
        segment = prose[offset:boundary.end()]
        start = offset + len(segment) - len(segment.lstrip())
        offset = boundary.end()
        words = re.findall(r"[^\W_]+", segment, re.UNICODE)
        if len(words) >= 4:
            sentences.append((start, boundary.end(), tuple(w.casefold() for w in words)))
    lengths = [len(s[2]) for s in sentences]
    report["metrics"] = {"sentence_count": len(sentences),
                         "word_count": sum(lengths)}
    if len(sentences) < 8 or sum(lengths) < 100:
        return report
    report["status"] = "NO_SIGNALS"
    findings = report["findings"]

    def add(code: str, indices: list[int], reason: str) -> None:
        findings.append({"code": code, "severity": "advisory",
                         "reason": reason, "count": len(indices),
                         "spans": [{"start": sentences[i][0], "end": sentences[i][1]}
                                   for i in indices[:10]],
                         "requires_context_review": True})

    repeated = defaultdict(list)
    for i, (_, _, words) in enumerate(sentences):
        if len(words) >= 8:
            repeated[words].append(i)
    for indices in repeated.values():
        if len(indices) >= 3 and len(findings) < 10:
            add("style-repeated-sentence", indices,
                "The same lexical sentence occurs at least three times; check whether repetition serves the genre.")
    transitions = ("darüber hinaus", "des weiteren", "nicht zuletzt",
                   "es ist wichtig zu betonen", "in diesem zusammenhang",
                   "zusammenfassend lässt sich sagen", "an dieser stelle") if base == "de" else ()
    report["metrics"]["stock_transition_profile"] = "de-v1" if base == "de" else "NOT_ASSESSED"
    indices = [i for i, (_, _, words) in enumerate(sentences)
               if any(" ".join(words).startswith(p + " ") for p in transitions)]
    if len(indices) >= 4 and len(indices) / len(sentences) >= .25:
        add("style-formulaic-transitions", indices,
            "At least a quarter of sentences begin with stock transitions; check their actual logical contribution.")
    cv = pstdev(lengths) / mean(lengths)
    report["metrics"]["sentence_length_cv"] = round(cv, 4)
    if len(lengths) >= 12 and mean(lengths) >= 10 and cv <= .12:
        add("style-uniform-sentence-length", list(range(len(sentences))),
            "Sentence lengths vary little; this is a rhythm hint, not proof of poor writing or AI authorship.")
    if findings:
        report["status"] = "REVIEW_RECOMMENDED"
    return report


def _b64encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64decode(data: str) -> bytes:
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))


def _validate_signing_key_stat(details: os.stat_result) -> None:
    if not stat.S_ISREG(details.st_mode) or stat.S_ISLNK(details.st_mode):
        raise ValueError("signing key must be a regular file")
    if details.st_nlink != 1:
        raise ValueError("signing key must have exactly one hard link")
    if details.st_size < 32 or details.st_size > MAX_SIGNING_KEY_BYTES:
        raise ValueError("signing key has an invalid size")
    if os.name != "nt" and stat.S_IMODE(details.st_mode) & 0o077:
        raise ValueError("signing key permissions must be owner-only")
    if hasattr(os, "getuid") and details.st_uid != os.getuid():
        raise ValueError("signing key has the wrong owner")


def _signing_key_identity(details: os.stat_result) -> tuple[int, int, int, int, int, int]:
    return (
        details.st_dev,
        details.st_ino,
        details.st_nlink,
        details.st_size,
        details.st_ctime_ns,
        details.st_mtime_ns,
    )


def _signing_key_directory_identity(
    details: os.stat_result,
) -> tuple[int, int, int, int, int]:
    return (
        details.st_dev,
        details.st_ino,
        details.st_mode,
        details.st_uid,
        details.st_gid,
    )


def _validate_signing_key_directory(path: Path, details: os.stat_result) -> None:
    if not stat.S_ISDIR(details.st_mode) or stat.S_ISLNK(details.st_mode):
        raise ValueError(f"signing-key directory is not a directory: {path}")
    if stat.S_IMODE(details.st_mode) & 0o022:
        raise ValueError(f"signing-key directory is writable outside its owner: {path}")
    if hasattr(os, "getuid") and details.st_uid != os.getuid():
        raise ValueError(f"signing-key directory has the wrong owner: {path}")


def _assert_signing_key_directory_unchanged(
    path: Path, expected: tuple[int, int, int, int, int],
) -> None:
    try:
        current = path.lstat()
    except OSError as error:
        raise ValueError(f"signing-key directory cannot be rechecked: {path}") from error
    _validate_signing_key_directory(path, current)
    if _signing_key_directory_identity(current) != expected:
        raise ValueError(f"signing-key directory changed during operation: {path}")


def _existing_signing_key_directory_anchor(path: Path) -> Path:
    candidate = path
    while True:
        try:
            candidate.lstat()
            return candidate
        except FileNotFoundError:
            parent = candidate.parent
            if parent == candidate:
                raise ValueError(f"signing-key directory has no existing anchor: {path}")
            candidate = parent


@contextlib.contextmanager
def _open_signing_key_directory(path: Path, *, create: bool):
    if os.name == "nt":
        if create:
            path.parent.mkdir(parents=True, exist_ok=True)
        yield None
        return
    anchor = Path.home()
    try:
        relative = path.parent.relative_to(anchor)
    except ValueError:
        anchor = _existing_signing_key_directory_anchor(path.parent)
        relative = path.parent.relative_to(anchor)
    flags = (
        os.O_RDONLY
        | getattr(os, "O_BINARY", 0)
        | getattr(os, "O_DIRECTORY", 0)
        | getattr(os, "O_NOFOLLOW", 0)
    )
    descriptor = None
    current_path = anchor
    try:
        try:
            descriptor = os.open(anchor, flags)
            _validate_signing_key_directory(
                anchor, os.fstat(descriptor),
            )
            for component in relative.parts:
                current_path = current_path / component
                try:
                    child = os.open(component, flags, dir_fd=descriptor)
                except FileNotFoundError:
                    if not create:
                        raise
                    try:
                        os.mkdir(component, mode=0o700, dir_fd=descriptor)
                    except FileExistsError:
                        pass
                    child = os.open(component, flags, dir_fd=descriptor)
                try:
                    _validate_signing_key_directory(
                        current_path, os.fstat(child),
                    )
                except Exception:
                    os.close(child)
                    raise
                os.close(descriptor)
                descriptor = child
            expected = _signing_key_directory_identity(
                os.fstat(descriptor),
            )
        except ValueError:
            raise
        except FileNotFoundError:
            raise
        except OSError as error:
            raise ValueError(
                f"cannot safely open signing-key directory: {current_path}"
            ) from error
        try:
            yield descriptor
        finally:
            _assert_signing_key_directory_unchanged(path.parent, expected)
    finally:
        if descriptor is not None:
            os.close(descriptor)


def _signing_key_lstat(path: Path, directory: int | None) -> os.stat_result:
    if directory is None:
        return os.lstat(path)
    return os.stat(path.name, dir_fd=directory, follow_symlinks=False)


def _open_signing_key_file(
    path: Path, directory: int | None, flags: int, mode: int = 0o600,
) -> int:
    if directory is None:
        return os.open(path, flags, mode)
    return os.open(path.name, flags, mode, dir_fd=directory)


def _signing_key_fstat(descriptor: int) -> os.stat_result:
    return os.fstat(descriptor)


def _load_existing_key_at(path: Path, directory: int | None) -> bytes:
    before = _signing_key_lstat(path, directory)
    _validate_signing_key_stat(before)
    descriptor = _open_signing_key_file(
        path,
        directory,
        os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0),
    )
    try:
        opened = _signing_key_fstat(descriptor)
        _validate_signing_key_stat(opened)
        if _signing_key_identity(opened) != _signing_key_identity(before):
            raise ValueError("signing key changed while opening")
        with os.fdopen(descriptor, "rb", closefd=False) as handle:
            key = handle.read(MAX_SIGNING_KEY_BYTES + 1)
        after = _signing_key_fstat(descriptor)
        if _signing_key_identity(after) != _signing_key_identity(opened):
            raise ValueError("signing key changed while reading")
    finally:
        os.close(descriptor)
    if len(key) < 32 or len(key) > MAX_SIGNING_KEY_BYTES:
        raise ValueError("signing key has an invalid size")
    return key


def load_existing_key(path: Path) -> bytes:
    with _open_signing_key_directory(path, create=False) as directory:
        return _load_existing_key_at(path, directory)


def load_or_create_key(path: Path) -> bytes:
    env_key = os.environ.get("BLUN_LANGUAGE_GUARD_KEY")
    if env_key:
        return hashlib.sha256(env_key.encode("utf-8")).digest()
    with _open_signing_key_directory(path, create=True) as directory:
        try:
            return _load_existing_key_at(path, directory)
        except FileNotFoundError:
            pass
        key = os.urandom(32)
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
        try:
            descriptor = _open_signing_key_file(path, directory, flags)
        except FileExistsError:
            return _load_existing_key_at(path, directory)
        try:
            with os.fdopen(descriptor, "wb", closefd=False) as handle:
                handle.write(key)
                handle.flush()
                os.fsync(descriptor)
            opened = _signing_key_fstat(descriptor)
            _validate_signing_key_stat(opened)
            installed = _signing_key_lstat(path, directory)
            _validate_signing_key_stat(installed)
            if _signing_key_identity(installed) != _signing_key_identity(opened):
                raise ValueError("signing key changed while creating")
        finally:
            os.close(descriptor)
        return key


def issue_receipt(
    source: str, target: str, language: str, key: bytes, ttl: int = 86400,
    content_type: str = "prose", short_text_reviewed: bool = False,
    purpose: str = "translation", response_review_sha256: str = "",
    response_session_sha256: str = "",
    response_session_epoch_sha256: str = "",
    response_agent_sha256: str = "",
    response_guard_boot_sha256: str = "",
) -> str:
    now = int(time.time())
    payload = {
        "v": VERSION,
        "source_sha256": canonical_hash(source),
        "target_sha256": canonical_hash(target),
        "language": language,
        "purpose": purpose,
        "content_type": content_type,
        "short_text_reviewed": short_text_reviewed,
        "response_review_sha256": response_review_sha256 if purpose == "response" else "",
        "response_session_sha256": response_session_sha256 if purpose == "response" else "",
        "response_session_epoch_sha256": (
            response_session_epoch_sha256 if purpose == "response" else ""
        ),
        "response_agent_sha256": response_agent_sha256 if purpose == "response" else "",
        "response_guard_boot_sha256": (
            response_guard_boot_sha256 if purpose == "response" else ""
        ),
        "iat": now,
        "exp": now + max(60, min(ttl, 604800)),
        "nonce": _b64encode(os.urandom(12)),
    }
    encoded = _b64encode(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode())
    signature = _b64encode(hmac.new(key, encoded.encode(), hashlib.sha256).digest())
    return f"blg6.{encoded}.{signature}"


def verify_receipt(
    token: str, source: str, target: str, language: str, key: bytes,
    content_type: str = "prose", short_text_reviewed: bool = False,
    purpose: str = "translation",
) -> dict[str, Any]:
    try:
        prefix, encoded, signature = token.split(".")
        expected = _b64encode(hmac.new(key, encoded.encode(), hashlib.sha256).digest())
        if prefix != "blg6" or not hmac.compare_digest(signature, expected):
            raise ValueError("invalid signature")
        payload = json.loads(_b64decode(encoded))
        checks = {
            "source": payload.get("source_sha256") == canonical_hash(source),
            "target": payload.get("target_sha256") == canonical_hash(target),
            "language": payload.get("language") == language,
            "purpose": payload.get("purpose") == purpose,
            "content_type": payload.get("content_type") == content_type,
            "short_text_reviewed": payload.get("short_text_reviewed") is short_text_reviewed,
            "response_review": all(
                isinstance(payload.get(name), str)
                and re.fullmatch(r"[0-9a-f]{64}", payload[name]) is not None
                for name in (
                    "response_review_sha256", "response_session_sha256",
                    "response_session_epoch_sha256", "response_agent_sha256",
                    "response_guard_boot_sha256",
                )
            ) if purpose == "response" else all(
                payload.get(name, "") == ""
                for name in (
                    "response_review_sha256", "response_session_sha256",
                    "response_session_epoch_sha256", "response_agent_sha256",
                    "response_guard_boot_sha256",
                )
            ),
            "version": payload.get("v") == VERSION,
            "not_expired": int(payload.get("exp", 0)) >= int(time.time()),
        }
        return {"valid": all(checks.values()), "checks": checks, "payload": payload}
    except (ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError) as error:
        return {"valid": False, "error": str(error)}


def bidi_findings(text: str) -> list[dict[str, str]]:
    findings: list[dict[str, str]] = []
    stack = 0
    for character in text:
        if character in DANGEROUS_BIDI:
            findings.append({"code": "dangerous-bidi-control", "character": f"U+{ord(character):04X}"})
        elif character in ISOLATE_OPENERS:
            stack += 1
        elif character == ISOLATE_CLOSER:
            if stack == 0:
                findings.append({"code": "unpaired-bidi-isolate", "character": "U+2069"})
            else:
                stack -= 1
    if stack:
        findings.append({"code": "unclosed-bidi-isolate", "count": str(stack)})
    return findings


def _in_script(character: str, script: str) -> bool:
    point = ord(character)
    return any(start <= point <= end for start, end in SCRIPT_RANGES.get(script, ()))


def script_report(text: str, language: str) -> dict[str, Any]:
    parts = language.replace("_", "-").split("-")
    base = parts[0].casefold()
    explicit = next((part.title() for part in parts[1:] if len(part) == 4), None)
    expected = explicit or LANGUAGE_SCRIPTS.get(base)
    if not expected:
        return {"status": "not-evaluated", "reason": "no deterministic script expectation"}
    # Han variants share Unicode blocks. Block membership cannot decide whether
    # Chinese is Simplified or Traditional; the locale-aware reviewer must.
    measured = "Hani" if expected in {"Hans", "Hant"} else expected
    if measured not in SCRIPT_RANGES:
        return {"status": "not-evaluated", "expected_script": expected,
                "reason": "no deterministic coverage for this script"}
    letters = [c for c in text if unicodedata.category(c).startswith("L")]
    if not letters:
        return {"status": "fail", "expected_script": expected, "ratio": 0.0}
    matching = sum(_in_script(c, measured) for c in letters)
    ratio = matching / len(letters)
    threshold = 0.45 if measured in {"Hani", "Jpan"} else 0.70
    return {"status": "pass" if ratio >= threshold else "fail", "expected_script": expected, "ratio": round(ratio, 3)}


def glossary_findings(target: str, glossary: dict[str, Any]) -> list[dict[str, str]]:
    findings: list[dict[str, str]] = []
    for source_term, rule in glossary.items():
        if isinstance(rule, str):
            pattern, flags = re.escape(rule), re.IGNORECASE
        elif isinstance(rule, dict):
            value = str(rule.get("target", ""))
            pattern = value if rule.get("regex") else re.escape(value)
            flags = 0 if rule.get("case_sensitive") else re.IGNORECASE
        else:
            continue
        if pattern and not re.search(pattern, target, flags):
            findings.append({"code": "missing-glossary-term", "source": source_term, "expected": pattern})
    return findings

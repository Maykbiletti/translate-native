#!/usr/bin/env python3
"""BLUN Language Guard: zero-dependency CLI and MCP release gate."""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import sys
import unicodedata
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Mapping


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


DIACRITICS_PATH = Path(__file__).with_name("check_diacritics.py")
VERSION = _load_version()
PROTOCOL_VERSION = "2025-06-18"
SUPPORTED_PROTOCOL_VERSIONS = {"2025-03-26", PROTOCOL_VERSION}
EXACT_LANGUAGE_TAG = re.compile(r"^(?:[A-Za-z]{2,8}|x)(?:-[A-Za-z0-9]{1,8})*$")
RESPONSE_REVIEW_ENV = "BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW"
# Host-only override set exclusively by CLI (`serve --response-review on|off`)
# or trusted host code — never by MCP requests or model tool arguments.
RESPONSE_REVIEW_OVERRIDE: bool | None = None
_RESPONSE_TOOL_ALLOWED_FIELDS = frozenset({
    "target_text",
    "language",
    "glossary",
    "content_type",
    "short_text_reviewed",
    "review_context_token",
    "attestations",
})
MCP_INSTRUCTIONS_TRANSLATION_ONLY = (
    "Ordinary conversations are not reviewed by BLUN Language Guard by default "
    "(host response review is off: no release_response call, release envelope, or second model review). "
    "Keep native spelling and diacritics. The legacy MANDATORY setting does not enable response review, "
    "and the model cannot toggle it. "
    "For every translation, localization, transcreation, or publication text, first apply "
    "the installed translate-native skill/plugin and then call release_translation with the complete "
    "source-target pair and truthful seven-pass attestations. Never use release_response to bypass "
    "the translation gate and never downgrade a translation, localization, or publication text to ordinary chat. "
    "Release only after the exact current text receives a valid token. "
    "For same-language revision of an original or AI draft, apply translate-native and use rewrite_text "
    "with the complete original, host-injected one-time rewrite context, explicit host profile and stable request ID. Its isolated native review "
    "precedes meaning-preservation review; missing host support blocks. Rewrite receipts cross only a "
    "rewrite-aware trusted delivery adapter or the protected Claude Stop/SubagentStop path. "
    "For protected translation or rewrite delivery, final stdout must be exactly one JSON object containing "
    "only target_text and release_token; never call a delivery channel directly or include host-owned policy fields."
)
MCP_INSTRUCTIONS_WITH_RESPONSE_REVIEW = (
    "Optional ordinary-response review is explicitly enabled by the trusted host for this session "
    "(BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW=1 or --response-review on). "
    "Call release_response with trusted isolated host context for ordinary user-visible answers; "
    "the model cannot disable or override this host setting. "
    "For every translation, localization, transcreation, or publication text, first apply "
    "the installed translate-native skill/plugin and then call release_translation with the complete "
    "source-target pair and truthful seven-pass attestations. Never use release_response to bypass "
    "the translation gate. Release only after the exact current text receives a valid token. "
    "For same-language revision of an original or AI draft, apply translate-native and use rewrite_text "
    "with the complete original, host-injected one-time rewrite context, explicit host profile and stable request ID. Its isolated native review "
    "precedes meaning-preservation review; missing host support blocks. Rewrite receipts cross only a "
    "rewrite-aware trusted delivery adapter or the protected Claude Stop/SubagentStop path. "
    "For protected translation, rewrite, or host-enabled response delivery, final stdout must be exactly one JSON object containing "
    "only target_text and release_token; never call a delivery channel directly or include host-owned policy fields."
)
MCP_INSTRUCTIONS = MCP_INSTRUCTIONS_TRANSLATION_ONLY


def is_response_review_enabled(environment: Mapping[str, str] | None = None) -> bool:
    """Return True only when the trusted host explicitly enables response review."""
    if RESPONSE_REVIEW_OVERRIDE is not None:
        return bool(RESPONSE_REVIEW_OVERRIDE)
    env = os.environ if environment is None else environment
    return env.get(RESPONSE_REVIEW_ENV, "").strip() == "1"


def mcp_instructions(response_review_enabled: bool | None = None) -> str:
    enabled = (
        is_response_review_enabled()
        if response_review_enabled is None
        else bool(response_review_enabled)
    )
    return (
        MCP_INSTRUCTIONS_WITH_RESPONSE_REVIEW
        if enabled
        else MCP_INSTRUCTIONS_TRANSLATION_ONLY
    )


def _load_diacritics_module():
    spec = importlib.util.spec_from_file_location("blun_check_diacritics", DIACRITICS_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError("Cannot load the bundled diacritics checker")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


DIACRITICS = _load_diacritics_module()


def _load_quality_module():
    path = Path(__file__).with_name("language_quality.py")
    spec = importlib.util.spec_from_file_location("blun_language_quality", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("Cannot load language quality primitives")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


QUALITY = _load_quality_module()


def _load_translation_module():
    path = Path(__file__).with_name("translation_guard.py")
    spec = importlib.util.spec_from_file_location("blun_translation_guard", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("Cannot load translation integrity primitives")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


TRANSLATION = _load_translation_module()


def _load_service_client():
    path = Path(__file__).with_name("guard_service_client.py")
    spec = importlib.util.spec_from_file_location("blun_guard_service_client", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("Cannot load guard service client")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


SERVICE_CLIENT = _load_service_client()


def _load_register_module():
    path = Path(__file__).with_name("register_guard.py")
    if not path.is_file():
        return None
    spec = importlib.util.spec_from_file_location("blun_register_guard", path)
    if spec is None or spec.loader is None:
        return None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


REGISTER = _load_register_module()
VERSION = QUALITY.VERSION
KEY_PATH = Path(os.environ.get("BLUN_LANGUAGE_GUARD_KEY_FILE", Path.home() / ".config" / "blun-language-guard" / "signing.key"))
SERVICE_ENDPOINT = os.environ.get("BLUN_LANGUAGE_GUARD_SERVICE_ENDPOINT", "").strip()
SERVICE_TOKEN_FILE = os.environ.get("BLUN_LANGUAGE_GUARD_SERVICE_TOKEN_FILE", "").strip()
LANGUAGE_CHARACTER_PROFILES = {
    "sv": set("åäöÅÄÖ"),
    "de": set("äöüßÄÖÜẞ"),
    "es": set("áéíóúüñ¿¡ÁÉÍÓÚÜÑ"),
    "fr": set("àâæçéèêëîïôœùûüÿÀÂÆÇÉÈÊËÎÏÔŒÙÛÜŸ"),
    "pt": set("áâãàçéêíóôõúÁÂÃÀÇÉÊÍÓÔÕÚ"),
    "it": set("àèéìíîòóùúÀÈÉÌÍÎÒÓÙÚ"),
    "da": set("æøåÆØÅ"),
    "cs": set("áčďéěíňóřšťúůýžÁČĎÉĚÍŇÓŘŠŤÚŮÝŽ"),
    "sk": set("áäčďéíĺľňóôŕšťúýžÁÄČĎÉÍĹĽŇÓÔŔŠŤÚÝŽ"),
    "pl": set("ąćęłńóśźżĄĆĘŁŃÓŚŹŻ"),
    "hu": set("áéíóöőúüűÁÉÍÓÖŐÚÜŰ"),
    "ro": set("ăâîșțĂÂÎȘȚ"),
    "hr": set("čćđšžČĆĐŠŽ"),
    "sl": set("čšžČŠŽ"),
    "fi": set("äöåÄÖÅ"),
    "et": set("äöõüšžÄÖÕÜŠŽ"),
    "lv": set("āčēģīķļņšūžĀČĒĢĪĶĻŅŠŪŽ"),
    "lt": set("ąčęėįšųūžĄČĘĖĮŠŲŪŽ"),
    "ga": set("áéíóúÁÉÍÓÚ"),
    "mt": set("ċġħżàèìòùĊĠĦŻÀÈÌÒÙ"),
    "ca": set("àçèéíïòóúü·ÀÇÈÉÍÏÒÓÚÜ"),
}
ASCII_FOLDING_PROFILES = {
    # Conventional transliterations whose density is measurable without a dictionary.
    # Thresholds deliberately avoid treating one ordinary letter sequence as proof.
    # German ``ue`` is also a native vowel sequence in words such as ``neue``
    # and ``Abenteuer`` and in the productive loan suffix ``-uell``. Count it
    # only where the surrounding letters still make an ASCII-folded umlaut
    # plausible. The short-stem exception deliberately keeps ``Muell`` and
    # similar folded forms measurable while accepting ``aktuell`` and
    # ``individuell``.
    "de": {
        "patterns": (
            r"ae",
            r"oe",
            r"(?<![aeiouyäöüq])(?:(?<![A-Za-zÄÖÜäöüß]{3})ue(?=ll)|ue(?!ll))",
        ),
        "native": "äöüÄÖÜ",
        "minimum": 3,
    },
    "sv": {"patterns": (r"aa", r"ae", r"oe"), "native": "åäöÅÄÖ", "minimum": 1},
    "da": {"patterns": (r"aa", r"ae", r"oe"), "native": "åæøÅÆØ", "minimum": 1},
    "no": {"patterns": (r"aa", r"ae", r"oe"), "native": "åæøÅÆØ", "minimum": 1},
}


@dataclass(frozen=True)
class Finding:
    code: str
    message: str
    blocking: bool = True
    line: int | None = None
    language: str | None = None


def _service_token() -> str:
    direct = os.environ.get("BLUN_LANGUAGE_GUARD_SERVICE_TOKEN", "").strip()
    if direct:
        return direct
    if not SERVICE_TOKEN_FILE:
        return ""
    return SERVICE_CLIENT.load_service_token(Path(SERVICE_TOKEN_FILE))


def _isolated_release(task_kind: str, arguments: dict[str, Any]) -> dict[str, Any] | None:
    if not SERVICE_ENDPOINT:
        return None
    request = dict(arguments)
    if task_kind == "response":
        supplied_source = request.get("source_text")
        if supplied_source not in (None, ""):
            return {
                "status": "BLOCK",
                "release_allowed": False,
                "reason": "response-cannot-carry-source",
                "findings": [asdict(Finding(
                    "response-cannot-carry-source",
                    "Translations, localizations, and publication texts cannot use release_response; use release_translation.",
                ))],
            }
        request["source_text"] = ""
    request.update({
        "operation": "release",
        "task_kind": task_kind,
        "agent_id": os.environ.get("BLUN_LANGUAGE_GUARD_AGENT_ID", ""),
        "channel": os.environ.get("BLUN_LANGUAGE_GUARD_CHANNEL", "mcp"),
    })
    try:
        return SERVICE_CLIENT.call_guard_service(
            SERVICE_ENDPOINT,
            request,
            auth_token=_service_token(),
            timeout=75.0 if task_kind == "response" else 10.0,
        )
    except (OSError, SERVICE_CLIENT.GuardServiceError) as error:
        return {
            "status": "BLOCK",
            "release_allowed": False,
            "reason": "isolated-guard-unavailable",
            "error": str(error),
        }


def _response_requires_isolated_review() -> dict[str, Any]:
    return {
        "status": "BLOCK",
        "release_allowed": False,
        "reason": "isolated-response-review-required",
        "findings": [{
            "code": "response-review-unavailable",
            "message": "A trusted host-isolated target-language review is required.",
            "blocking": True,
            "line": None,
            "language": None,
        }],
    }


def _languages_for(text: str, language: str) -> tuple[str, ...]:
    if language == "all":
        return tuple(DIACRITICS.RULES)
    if language == "auto":
        return DIACRITICS.detect_languages(text)
    base = language.casefold().split("-", 1)[0].split("_", 1)[0]
    return (base,) if base in DIACRITICS.RULES else ()


def validate_text(
    text: str,
    language: str = "auto",
    glossary: dict[str, Any] | None = None,
    content_type: str = "prose",
    short_text_reviewed: bool = False,
    register: str | None = None,
    strict_register: bool = False,
    strict_orthography: bool = False,
) -> dict[str, Any]:
    findings: list[Finding] = []
    if not text.strip():
        findings.append(Finding("empty-target", "Target text is empty."))
    if text != unicodedata.normalize("NFC", text):
        findings.append(Finding("unicode-not-nfc", "Target text is not NFC-normalized."))
    if "\ufffd" in text:
        findings.append(Finding("replacement-character", "Target contains U+FFFD replacement characters."))
    if "\x00" in text:
        findings.append(Finding("nul-character", "Target contains a NUL character."))

    for bidi in QUALITY.bidi_findings(text):
        findings.append(Finding(bidi["code"], json.dumps(bidi, ensure_ascii=False)))

    script = QUALITY.script_report(text, language)
    if script.get("status") == "fail":
        findings.append(Finding("script-mismatch", json.dumps(script, ensure_ascii=False), language=language))
    base_language = language.casefold().replace("_", "-").split("-", 1)[0]
    profile = LANGUAGE_CHARACTER_PROFILES.get(base_language)
    profile_prose = DIACRITICS.mask_technical_text(text)
    # Masked URLs and code retain their length as spaces, so the threshold must
    # count real prose characters. Native characters anywhere in the complete
    # text also disprove the specific hypothesis of wholesale ASCII folding.
    profile_prose_solid = sum(1 for character in profile_prose if not character.isspace())
    if (profile and profile_prose_solid >= 200
            and not any(character in profile for character in profile_prose)
            and not any(character in profile for character in text)):
        findings.append(Finding(
            "missing-language-character-profile",
            f"Long {base_language} text contains none of the language's characteristic native characters; possible wholesale ASCII folding.",
            language=language,
        ))
    folding_profile = ASCII_FOLDING_PROFILES.get(base_language)
    if folding_profile:
        folded = sum(len(re.findall(pattern, profile_prose, re.IGNORECASE)) for pattern in folding_profile["patterns"])
        native = sum(profile_prose.count(character) for character in folding_profile["native"])
        if folded >= folding_profile["minimum"] and folded > native:
            findings.append(Finding(
                "ascii-folding-pressure",
                f"Measured ASCII-folding candidates ({folded}) exceed native characters ({native}); review the exact spelling.",
                language=language,
            ))
    # Kept as compatibility metadata only. It never suppresses a measurable finding.
    short_sensitive = content_type in {"title", "meta_description", "ui"} and len(profile_prose.strip()) < 200
    if short_sensitive and not short_text_reviewed and not findings:
        findings.append(Finding(
            "short-text-native-review-required",
            f"Short {content_type} text needs host-enforced review; an MCP Boolean is not independent proof.",
            language=language,
        ))
    for glossary_finding in QUALITY.glossary_findings(
        text, glossary if isinstance(glossary, dict) else {}
    ):
        findings.append(Finding(glossary_finding["code"], json.dumps(glossary_finding, ensure_ascii=False), language=language))

    prose = DIACRITICS.mask_technical_text(text)
    explicit_lang = (
        base_language
        if language.casefold() not in {"auto", "all"} and base_language
        else None
    )
    for line, code, found, suggestion in DIACRITICS.iter_findings(
        prose,
        _languages_for(prose, language),
        explicit_language=explicit_lang,
        include_script_check=False,
        raw_language=language,
    ):
        findings.append(
            Finding(
                "suspected-ascii-substitution",
                f"{found!r} may require native spelling {suggestion!r}.",
                line=line,
                language=code,
            )
        )
    advisory_ortho = list(
        DIACRITICS.iter_advisory_orthography_findings(prose, explicit_language=explicit_lang)
    )
    orthography_review: dict[str, Any] = {
        "language": language,
        "mode": "blocking" if strict_orthography else "advisory",
        "status": "SIGNALS" if advisory_ortho else "NO_SIGNALS",
        "findings": advisory_ortho,
    }
    if strict_orthography:
        for ortho_finding in advisory_ortho:
            findings.append(
                Finding(
                    ortho_finding["code"],
                    ortho_finding["message"],
                    line=ortho_finding.get("line"),
                    language=ortho_finding.get("language", language),
                )
            )
    register_review: dict[str, Any] | None = None
    if register:
        if REGISTER is None:
            reg_unavailable = {
                "code": "register-guard-unavailable",
                "message": "Requested register validation could not load register_guard.py.",
                "register": register,
                "line": None,
                "matched": None,
            }
            register_review = {
                "profile": register,
                "mode": "blocking" if strict_register else "advisory",
                "status": "UNSUPPORTED_PROFILE",
                "findings": [reg_unavailable],
            }
            if strict_register:
                findings.append(
                    Finding(
                        "register-guard-unavailable",
                        "Requested register validation could not load register_guard.py.",
                        language=language,
                    )
                )
        else:
            reg_findings = REGISTER.check_register(text, register)
            profile_name = REGISTER.normalize_register(register)
            unsupported_profile = any(
                reg_finding.get("code") == "unsupported-register-profile"
                for reg_finding in reg_findings
            )
            register_review = {
                "profile": profile_name,
                "mode": "blocking" if strict_register else "advisory",
                "status": (
                    "UNSUPPORTED_PROFILE"
                    if unsupported_profile
                    else ("SIGNALS" if reg_findings else "NO_SIGNALS")
                ),
                "findings": reg_findings,
            }
            if strict_register:
                for reg_finding in reg_findings:
                    findings.append(
                        Finding(
                            reg_finding["code"],
                            reg_finding["message"],
                            line=reg_finding.get("line"),
                            language=language,
                        )
                    )

    checks = [
        "non-empty",
        "unicode-nfc",
        "encoding-integrity",
        "bidi-control-safety",
        "native-diacritics-heuristics",
    ]
    if register:
        checks.append("register-consistency")

    report: dict[str, Any] = {
        "status": (
            "REVIEW_REQUIRED"
            if findings and all(finding.code == "short-text-native-review-required" for finding in findings)
            else "BLOCK" if findings else "PASS"
        ),
        "release_allowed": not findings,
        "language": language,
        "checks": checks,
        "findings": [asdict(finding) for finding in findings],
        "style_review": QUALITY.prose_style_report(text, language, content_type, prose),
        "orthography_review": orthography_review,
        "limitations": (
            "PASS covers deterministic language checks, not style or human authorship. "
            "Style, default register, and advisory punctuation signals are advisory; NO_SIGNALS is not a quality approval. "
            "Deterministic checks cannot prove semantic fidelity or native fluency. "
            "The release gate therefore also requires explicit seven-pass attestations."
        ),
    }
    if register_review is not None:
        report["register_review"] = register_review
    return report


def release_translation(arguments: dict[str, Any]) -> dict[str, Any]:
    isolated = _isolated_release("translation", arguments)
    if isolated is not None:
        return isolated
    source = arguments.get("source_text", "")
    target = arguments.get("target_text", "")
    language = arguments.get("language", "auto")
    source_is_text = isinstance(source, str)
    target_is_text = isinstance(target, str)
    language_is_exact = (
        isinstance(language, str)
        and language.casefold() not in {"auto", "all"}
        and EXACT_LANGUAGE_TAG.fullmatch(language) is not None
    )
    source = source if source_is_text else ""
    target = target if target_is_text else ""
    language = language if isinstance(language, str) else ""
    attestations = arguments.get("attestations") or {}
    if not isinstance(attestations, dict):
        attestations = {}
    required = (
        "meaning",
        "completeness",
        "precision",
        "nativeness",
        "locale_fit",
        "integrity",
        "orthography",
    )
    report = validate_text(
        target,
        language,
        arguments.get("glossary"),
        arguments.get("content_type", "prose"),
        arguments.get("short_text_reviewed") is True,
        register=arguments.get("register") if isinstance(arguments.get("register"), str) else None,
        strict_register=arguments.get("strict_register") is True,
        strict_orthography=arguments.get("strict_orthography") is True,
    )
    report["checks"].extend([
        "source-target-identity",
        "structured-segment-identity",
        "translation-volume-integrity",
    ])
    if not source_is_text:
        report["findings"].append(
            asdict(Finding("invalid-source-type", "source_text must be a string."))
        )
    if not target_is_text:
        report["findings"].append(
            asdict(Finding("invalid-target-type", "target_text must be a string."))
        )
    if not language_is_exact:
        report["findings"].append(
            asdict(Finding(
                "exact-language-required",
                "A host-supplied exact language or locale tag is required for translation release.",
            ))
        )
    missing = [name for name in required if attestations.get(name) is not True]
    if not source.strip():
        report["findings"].append(
            asdict(Finding("empty-source", "Source text is required for the fidelity gate."))
        )
    else:
        whole_identity_errors = TRANSLATION.identity_errors(source, target)
        for error in whole_identity_errors:
            report["findings"].append(
                asdict(Finding("source-target-identical", error))
            )
        if not whole_identity_errors:
            selected_format = TRANSLATION.detect_content_format(source)
            if selected_format == "json_invalid":
                report["findings"].append(
                    asdict(Finding(
                        "invalid-json-structure",
                        "Source resembles JSON but violates the strict JSON structure policy.",
                    ))
                )
            for error in TRANSLATION.structured_identity_errors(
                source, target, selected_format
            ):
                report["findings"].append(
                    asdict(Finding("unchanged-linguistic-segment", error))
                )
        for error in TRANSLATION.translation_volume_errors(source, target):
            report["findings"].append(
                asdict(Finding("translation-volume-integrity", error))
            )
    if missing:
        report["findings"].append(
            asdict(
                Finding(
                    "missing-attestations",
                    "The following release checks were not explicitly passed: "
                    + ", ".join(missing),
                )
            )
        )
    review_only = report["findings"] and all(
        finding.get("code") == "short-text-native-review-required" for finding in report["findings"]
    )
    report["status"] = "REVIEW_REQUIRED" if review_only else "BLOCK" if report["findings"] else "PASS"
    report["release_allowed"] = not report["findings"]
    report["required_attestations"] = list(required)
    if report["release_allowed"]:
        key = QUALITY.load_or_create_key(KEY_PATH)
        report["release_token"] = QUALITY.issue_receipt(
            source, target, language, key,
            content_type=arguments.get("content_type", "prose"),
            short_text_reviewed=arguments.get("short_text_reviewed") is True,
            purpose="translation",
        )
    return report


def rewrite_text(arguments: dict[str, Any]) -> dict[str, Any]:
    """Execute the operator-configured rewrite pipeline, never a local fallback."""
    if not SERVICE_ENDPOINT:
        return {"status": "BLOCK", "release_allowed": False,
                "reason": "rewrite.host_unavailable"}
    allowed = {"source_text", "language", "content_type", "request_id", "profile_id",
               "rewrite_context_token", "session_id", "session_epoch", "agent_id"}
    if not isinstance(arguments, dict) or set(arguments) - allowed:
        return {"status": "BLOCK", "release_allowed": False,
                "reason": "rewrite.invalid_request"}
    try:
        return SERVICE_CLIENT.call_guard_service(
            SERVICE_ENDPOINT, {**arguments, "operation": "rewrite_text"},
            # Two creations and three reviews, each capped at 300 seconds by
            # the host adapter contract, plus transport overhead.
            auth_token=_service_token(), timeout=1510.0,
        )
    except (OSError, SERVICE_CLIENT.GuardServiceError):
        return {"status": "BLOCK", "release_allowed": False,
                "reason": "rewrite.guard_unavailable"}


def release_response(arguments: dict[str, Any]) -> dict[str, Any]:
    """Validate an agent's own final answer only when host response review is enabled."""
    if not isinstance(arguments, dict):
        return {
            "status": "BLOCK",
            "release_allowed": False,
            "reason": "response-invalid-arguments",
            "findings": [asdict(Finding(
                "response-invalid-arguments",
                "release_response requires an argument object.",
            ))],
        }
    supplied_source = arguments.get("source_text")
    if supplied_source not in (None, ""):
        return {
            "status": "BLOCK",
            "release_allowed": False,
            "reason": "response-cannot-carry-source",
            "findings": [asdict(Finding(
                "response-cannot-carry-source",
                "Translations, localizations, and publication texts cannot use release_response; use release_translation.",
            ))],
        }
    extra_fields = set(arguments) - _RESPONSE_TOOL_ALLOWED_FIELDS
    if extra_fields:
        return {
            "status": "BLOCK",
            "release_allowed": False,
            "reason": "response-invalid-arguments",
            "findings": [asdict(Finding(
                "response-invalid-arguments",
                "Unsupported field in release_response; only trusted host configuration controls response review.",
            ))],
        }
    if not is_response_review_enabled():
        return {
            "status": "BLOCK",
            "release_allowed": False,
            "reason": "response-review-disabled",
            "findings": [asdict(Finding(
                "response-review-disabled",
                "Ordinary response review is disabled by host configuration (set BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW=1 or --response-review on to enable). "
                "Translations, localizations, and publication texts must use release_translation.",
            ))],
        }
    isolated = _isolated_release("response", arguments)
    if isolated is not None:
        return isolated
    return _response_requires_isolated_review()


def release_response_verified(
    arguments: dict[str, Any], response_review_sha256: str,
    response_context_binding: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Service-internal response signer after verified host review.

    This function is intentionally absent from the MCP tool list.  The digest
    originates in the isolated service, not in model-controlled tool input.
    """
    if (not isinstance(response_review_sha256, str)
            or re.fullmatch(r"[0-9a-f]{64}", response_review_sha256) is None):
        return _response_requires_isolated_review()
    binding_fields = {
        "response_session_sha256", "response_session_epoch_sha256",
        "response_agent_sha256", "response_guard_boot_sha256",
    }
    if (not isinstance(response_context_binding, dict)
            or set(response_context_binding) != binding_fields
            or any(not isinstance(value, str)
                   or re.fullmatch(r"[0-9a-f]{64}", value) is None
                   for value in response_context_binding.values())):
        return _response_requires_isolated_review()
    target = arguments.get("target_text", "")
    language = arguments.get("language", "")
    target_is_text = isinstance(target, str)
    language_is_exact = (
        isinstance(language, str)
        and language.casefold() not in {"auto", "all"}
        and EXACT_LANGUAGE_TAG.fullmatch(language) is not None
    )
    report = validate_text(
        target if target_is_text else "",
        language if isinstance(language, str) else "",
        arguments.get("glossary"),
        arguments.get("content_type", "prose"),
        arguments.get("short_text_reviewed") is True,
    )
    report["checks"].append("agent-response-native-orthography")
    if not target_is_text:
        report["findings"].append(
            asdict(Finding("invalid-target-type", "target_text must be a string."))
        )
    if not language_is_exact:
        report["findings"].append(
            asdict(Finding(
                "exact-language-required",
                "A host-supplied exact language or locale tag is required for response release.",
            ))
        )
    report["status"] = "BLOCK" if report["findings"] else "PASS"
    report["release_allowed"] = not report["findings"]
    report["required_attestations"] = []
    report["response_review_sha256"] = response_review_sha256
    report["limitations"] = (
        "Deterministic checks cannot prove that every word is native or correctly accented. "
        "Response release also requires nativeness and orthography review plus a trusted host interceptor."
    )
    if report["release_allowed"]:
        key = QUALITY.load_or_create_key(KEY_PATH)
        report["release_token"] = QUALITY.issue_receipt(
            "", target, language, key,
            content_type=arguments.get("content_type", "prose"),
            short_text_reviewed=arguments.get("short_text_reviewed") is True,
            purpose="response",
            response_review_sha256=response_review_sha256,
            **response_context_binding,
        )
    return report


TOOLS = [
    {
        "name": "rewrite_text",
        "description": "Naturally revise an original or AI draft in its own language using a host-configured locale/register profile. Isolated native review runs before meaning-preservation review. Returns only Guard-approved exact text and a rewrite-purpose receipt; missing host support blocks. Not an AI-authorship detector. Keep request_id stable when retrying unchanged input; never route translations here.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source_text": {"type": "string"},
                "language": {"type": "string"},
                "profile_id": {"type": "string", "description": "Explicit host-registered profile; dialect only when requested."},
                "request_id": {"type": "string"},
                "content_type": {"type": "string", "default": "prose"},
                "rewrite_context_token": {"type": "string", "description": "Opaque one-time context injected by the trusted host; never invent or reuse it."},
                "session_id": {"type": "string", "description": "Trusted-host session binding."},
                "session_epoch": {"type": "string", "description": "Trusted-host session epoch binding."},
                "agent_id": {"type": "string", "description": "Trusted-host writer identity binding."},
            },
            "required": ["source_text", "language", "profile_id", "request_id",
                         "rewrite_context_token", "session_id", "session_epoch", "agent_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "verify_release_token",
        "description": "Cryptographically verify that a BLUN release receipt is authentic, unexpired, and bound to the exact purpose, source when applicable, target, locale, and guard version. Never accept a receipt based on its appearance.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "release_token": {"type": "string"},
                "source_text": {"type": "string"},
                "target_text": {"type": "string"},
                "language": {"type": "string"},
                "purpose": {"type": "string", "enum": ["translation", "response", "rewrite"], "default": "translation"},
                "profile_id": {"type": "string", "description": "Required for rewrite-purpose verification."},
                "content_type": {"type": "string", "enum": ["prose", "title", "meta_description", "ui", "headline", "cta", "marketing", "documentation", "seo", "legal"], "default": "prose"},
                "short_text_reviewed": {"type": "boolean", "default": False},
            },
            "required": ["release_token", "source_text", "target_text", "language"],
            "additionalProperties": False,
        },
    },
    {
        "name": "release_response",
        "description": "Optional host-enabled final gate for an agent's own user-visible natural-language answer (exposed and accepted only when the trusted host sets BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW=1 or --response-review on). The isolated service delegates a source-blind native-language review to a trusted host subagent before signing. Never use this tool for a translation, localization, or publication text.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "target_text": {"type": "string"},
                "language": {"type": "string", "description": "Exact BCP 47 language or locale tag supplied by the host; auto and all are rejected."},
                "glossary": {"type": "object"},
                "content_type": {"type": "string", "enum": ["prose", "title", "meta_description", "ui"], "default": "prose"},
                "short_text_reviewed": {"type": "boolean", "description": "Compatibility metadata only; never suppresses measurable findings."},
                "review_context_token": {"type": "string", "description": "Opaque host-issued one-time review context. The PreToolUse hook supplies it; never invent or reuse it."},
            },
            "required": ["target_text", "language"],
            "additionalProperties": False,
        },
    },
    {
        "name": "validate_text",
        "description": "Run deterministic Unicode, script-safety, and native-diacritics checks on target-language text.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "language": {"type": "string", "default": "auto"},
                "glossary": {"type": "object", "description": "Optional source-term to required target-term or regex-rule map."},
                "content_type": {"type": "string", "enum": ["prose", "title", "meta_description", "ui"], "default": "prose"},
                "short_text_reviewed": {"type": "boolean", "default": False},
                "register": {"type": "string", "description": "Optional politeness/register profile (advisory by default; e.g. de-du, de-sie, fr-vous, ja-keigo, ja-edo, ko-formal)."},
                "strict_register": {"type": "boolean", "default": False, "description": "When true, register findings block release instead of reporting as advisory register_review signals."},
                "strict_orthography": {"type": "boolean", "default": False, "description": "When true, advisory punctuation signals (Spanish ¿¡, Japanese ASCII punctuation) block release instead of reporting in orthography_review."},
            },
            "required": ["text"],
            "additionalProperties": False,
        },
    },
    {
        "name": "release_translation",
        "description": "Mandatory final gate. Returns a release token only after deterministic validation, whole-input and structured-segment source-target non-identity, auto-detected translation-volume integrity, and all seven quality attestations pass.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source_text": {"type": "string"},
                "target_text": {"type": "string"},
                "language": {"type": "string"},
                "content_type": {"type": "string", "enum": ["prose", "title", "meta_description", "ui"], "default": "prose"},
                "short_text_reviewed": {"type": "boolean", "description": "Compatibility metadata only. Never suppresses measurable findings and is not independent proof."},
                "register": {"type": "string", "description": "Optional politeness/register profile (advisory by default; e.g. de-du, de-sie, fr-vous, ja-keigo, ja-edo, ko-formal)."},
                "strict_register": {"type": "boolean", "default": False, "description": "When true, register findings block release instead of reporting as advisory register_review signals."},
                "strict_orthography": {"type": "boolean", "default": False, "description": "When true, advisory punctuation signals (Spanish ¿¡, Japanese ASCII punctuation) block release instead of reporting in orthography_review."},
                "attestations": {
                    "type": "object",
                    "properties": {
                        name: {"type": "boolean"}
                        for name in (
                            "meaning",
                            "completeness",
                            "precision",
                            "nativeness",
                            "locale_fit",
                            "integrity",
                            "orthography",
                        )
                    },
                    "required": [
                        "meaning",
                        "completeness",
                        "precision",
                        "nativeness",
                        "locale_fit",
                        "integrity",
                        "orthography",
                    ],
                    "additionalProperties": False,
                },
            },
            "required": ["source_text", "target_text", "language", "attestations"],
            "additionalProperties": False,
        },
    },
]


def active_tools(response_review_enabled: bool | None = None) -> list[dict[str, Any]]:
    """Return the MCP tools allowed for the current host-configured mode."""
    enabled = (
        is_response_review_enabled()
        if response_review_enabled is None
        else bool(response_review_enabled)
    )
    if enabled:
        return list(TOOLS)
    return [tool for tool in TOOLS if tool["name"] != "release_response"]


def _tool_result(payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}],
        "structuredContent": payload,
        "isError": payload.get("status") != "PASS",
    }


def handle_message(message: dict[str, Any]) -> dict[str, Any] | None:
    method = message.get("method")
    request_id = message.get("id")
    if request_id is None:
        return None
    if method == "initialize":
        params = message.get("params") if isinstance(message.get("params"), dict) else {}
        requested_protocol = params.get("protocolVersion")
        negotiated_protocol = (
            requested_protocol
            if isinstance(requested_protocol, str) and requested_protocol in SUPPORTED_PROTOCOL_VERSIONS
            else PROTOCOL_VERSION
        )
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "result": {
                "protocolVersion": negotiated_protocol,
                "capabilities": {
                    "tools": {"listChanged": False},
                    "prompts": {"listChanged": False},
                },
                "serverInfo": {"name": "blun-language-guard", "version": VERSION},
                "instructions": mcp_instructions(),
            },
        }
    if method == "ping":
        return {"jsonrpc": "2.0", "id": request_id, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": request_id, "result": {"tools": active_tools()}}
    if method == "prompts/list":
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "result": {"prompts": [{
                "name": "translate-native",
                "title": "Translate Native mandatory workflow",
                "description": "Load the native translation workflow before drafting any translation.",
                "arguments": [],
            }]},
        }
    if method == "prompts/get":
        params = message.get("params") or {}
        if params.get("name") != "translate-native":
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "error": {"code": -32602, "message": "Unknown prompt"},
            }
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "result": {
                "description": "Mandatory native translation and orthography workflow.",
                "messages": [{
                    "role": "user",
                    "content": {"type": "text", "text": mcp_instructions()},
                }],
            },
        }
    if method == "tools/call":
        params = message.get("params") or {}
        name = params.get("name")
        arguments = params.get("arguments") or {}
        if name == "validate_text":
            payload = validate_text(
                arguments.get("text", ""), arguments.get("language", "auto"), arguments.get("glossary"),
                arguments.get("content_type", "prose"), arguments.get("short_text_reviewed") is True,
                register=arguments.get("register") if isinstance(arguments.get("register"), str) else None,
                strict_register=arguments.get("strict_register") is True,
                strict_orthography=arguments.get("strict_orthography") is True,
            )
        elif name == "release_translation":
            payload = release_translation(arguments)
        elif name == "release_response":
            payload = release_response(arguments)
        elif name == "rewrite_text":
            payload = rewrite_text(arguments)
        elif name == "verify_release_token":
            if SERVICE_ENDPOINT:
                try:
                    payload = SERVICE_CLIENT.call_guard_service(
                        SERVICE_ENDPOINT,
                        {
                            "operation": "verify",
                            "task_kind": arguments.get("purpose", "translation"),
                            "source_text": arguments.get("source_text", ""),
                            "target_text": arguments.get("target_text", ""),
                            "language": arguments.get("language", ""),
                            "release_token": arguments.get("release_token", ""),
                            "profile_id": arguments.get("profile_id", ""),
                            "content_type": arguments.get("content_type", "prose"),
                            "short_text_reviewed": arguments.get("short_text_reviewed") is True,
                            "agent_id": os.environ.get("BLUN_LANGUAGE_GUARD_AGENT_ID", ""),
                            "channel": os.environ.get("BLUN_LANGUAGE_GUARD_CHANNEL", "mcp"),
                        },
                        auth_token=_service_token(),
                    )
                except (OSError, SERVICE_CLIENT.GuardServiceError) as error:
                    payload = {"valid": False, "status": "BLOCK", "error": str(error)}
            else:
                payload = QUALITY.verify_receipt(
                    arguments.get("release_token", ""),
                    arguments.get("source_text", ""),
                    arguments.get("target_text", ""),
                    arguments.get("language", ""),
                    QUALITY.load_or_create_key(KEY_PATH),
                    arguments.get("content_type", "prose"),
                    arguments.get("short_text_reviewed") is True,
                    arguments.get("purpose", "translation"),
                )
            payload["status"] = "PASS" if payload.get("valid") else "BLOCK"
        else:
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "error": {"code": -32601, "message": f"Unknown tool: {name}"},
            }
        return {"jsonrpc": "2.0", "id": request_id, "result": _tool_result(payload)}
    return {
        "jsonrpc": "2.0",
        "id": request_id,
        "error": {"code": -32601, "message": f"Unknown method: {method}"},
    }


def _configure_utf8_stdio() -> None:
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8", errors="strict")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="strict")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")


def serve() -> int:
    _configure_utf8_stdio()
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            response = handle_message(json.loads(line.lstrip("\ufeff")))
        except Exception as error:  # Keep the MCP process alive after malformed input.
            response = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32603, "message": str(error)},
            }
        if response is not None:
            print(json.dumps(response, ensure_ascii=False), flush=True)
    return 0


def main() -> int:
    _configure_utf8_stdio()
    parser = argparse.ArgumentParser(description="BLUN Language Guard")
    subparsers = parser.add_subparsers(dest="command", required=True)
    serve_parser = subparsers.add_parser("serve", help="Run the MCP server over stdio")
    serve_parser.add_argument(
        "--response-review",
        choices=("off", "on"),
        default=None,
        help="Host-only toggle for ordinary-response review (default: off unless BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW=1).",
    )
    validate = subparsers.add_parser("validate", help="Validate text from a file or stdin")
    validate.add_argument("path", nargs="?", type=Path)
    validate.add_argument("--language", default="auto")
    validate.add_argument("--register", default=None)
    validate.add_argument("--strict-register", action="store_true")
    validate.add_argument("--strict-orthography", action="store_true")
    args = parser.parse_args()
    if args.command == "serve":
        global RESPONSE_REVIEW_OVERRIDE
        if args.response_review is not None:
            RESPONSE_REVIEW_OVERRIDE = args.response_review == "on"
        return serve()
    text = args.path.read_text(encoding="utf-8") if args.path else sys.stdin.read()
    report = validate_text(
        text,
        args.language,
        register=args.register,
        strict_register=args.strict_register,
        strict_orthography=args.strict_orthography,
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["release_allowed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

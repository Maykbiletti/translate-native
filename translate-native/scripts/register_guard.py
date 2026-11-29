#!/usr/bin/env python3
"""Deterministic register, politeness, and typography consistency checks."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class RegisterFinding:
    code: str
    message: str
    register: str
    line: int | None = None
    matched: str | None = None


SUPPORTED_REGISTERS: tuple[str, ...] = (
    "de-du",
    "de-sie",
    "fr-tu",
    "fr-vous",
    "es-tu",
    "es-usted",
    "ja-desu-masu",
    "ja-keigo",
    "ja-edo",
    "ko-formal",
    "ko-polite",
)

_TECHNICAL_SPANS = (
    re.compile(r"```.*?```", re.DOTALL),
    re.compile(r"`[^`\n]+`"),
    re.compile(r"https?://\S+"),
    re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b"),
    re.compile(r"\{\{[^{}]+\}\}|\$\{[^{}]+\}|\{[A-Za-z_][\w.-]*\}"),
    re.compile(r"</?[A-Za-z][^<>]*?>"),
)

_JA_CHAR = r"[\u3040-\u30ff\u3400-\u9fff]"
_JA_ASCII_PUNCT = re.compile(rf"(?<={_JA_CHAR})[,.!?](?=\s|$|{_JA_CHAR})")
_JA_CASUAL_ENDINGS = re.compile(
    r"(?:だよ|だね|だぜ|だぞ|たよ|ないよ|じゃん|してね|してくれ|やってみて|マジで|ヤバい|オッケー)(?=[。！？\s]|$)"
)
_JA_KEIGO_SLIPS = (
    (re.compile(r"(?:おっしゃられ|ご覧になられ|お帰りになられ|ご拝見|お伺いにな)"), "double or inverted Japanese honorific (二重敬語/誤用)"),
    (re.compile(r"(?:すいません)"), "colloquial 'すいません' in formal Japanese; prefer 'すみません' or '申し訳ございません'"),
    (re.compile(r"(?:してる|してく|しちゃう|じゃう|ってる|んでる)(?=[。！？\sから]|$)"), "casual contraction in formal Japanese"),
)
_JA_EDO_FORBIDDEN = re.compile(
    r"(?:だよ|だね|だぜ|だぞ|たよ|ないよ|じゃん|してね|してくれ|やってみて|マジ|ヤバい|オッケー"
    r"|(?<![A-Za-z0-9_])OK(?![A-Za-z0-9_])|してる|しちゃう|じゃう|ってる|んでる|了解(?![いたし|仕]))"
)
_JA_EDO_MARKERS = (
    "でございます",
    "でござります",
    "ござります",
    "ございます",
    "くださいませ",
    "存じます",
    "いたします",
    "恐れ入ります",
    "何卒",
    "ご容赦",
    "かたじけなく",
    "お控え",
    "お納め",
    "申し上げ",
    "くださいます",
    "叶いません",
    "お許し",
    "候",
)

_KO_BANMAL = re.compile(
    r"(?:해라|했어|할게|하자|알겠어|고마워|미안해|해줘|그래야|아니야)(?=[.!?\s]|$)"
)
_KO_INFORMAL_POLITE = re.compile(r"(?:해요|예요|이에요|했어요|할게요|주세요|돼요|네요)(?=[.!?\s]|$)")

_WORD_RULES: dict[str, tuple[tuple[re.Pattern[str], str, str], ...]] = {
    "de-du": (
        (
            re.compile(r"(?<![.!?\n]\s)(?<!^)(?<=\s)(?:Sie|Ihnen|Ihr|Ihre|Ihrem|Ihren|Ihres)\b"),
            "register-mismatch-de-du",
            "Formal German Sie/Ihr address found in a de-du target; keep consistent Du-Form.",
        ),
        (
            re.compile(r"\b(?:Sehr geehrte[rn]?|Mit freundlichen Grüßen)\b"),
            "register-mismatch-de-du",
            "Formal German salutation found in a de-du target.",
        ),
    ),
    "de-sie": (
        (
            re.compile(r"\b(?:du|dich|dir|dein|deine|deinem|deinen|deiner|deines)\b", re.IGNORECASE),
            "register-mismatch-de-sie",
            "Informal German du/dein address found in a de-sie target; keep consistent Sie-Form.",
        ),
    ),
    "fr-tu": (
        (
            re.compile(r"\b(?:vous|votre|vos)\b", re.IGNORECASE),
            "register-mismatch-fr-tu",
            "Formal French vous/votre address found in an fr-tu target.",
        ),
    ),
    "fr-vous": (
        (
            re.compile(r"\b(?:tu|toi|ton|ta|tes)\b", re.IGNORECASE),
            "register-mismatch-fr-vous",
            "Informal French tu/ton address found in an fr-vous target.",
        ),
    ),
    "es-tu": (
        (
            re.compile(r"\b(?:usted|ustedes)\b", re.IGNORECASE),
            "register-mismatch-es-tu",
            "Formal Spanish usted address found in an es-tu target.",
        ),
    ),
    "es-usted": (
        (
            re.compile(r"\b(?:tú|contigo|tuyo|tuya|tuyos|tuyas|vosotros|vosotras)\b", re.IGNORECASE),
            "register-mismatch-es-usted",
            "Informal Spanish tú/vosotros address found in an es-usted target.",
        ),
    ),
}


def mask_technical(text: str) -> str:
    """Replace technical tokens with spaces while keeping line offsets intact."""
    masked = text
    for pattern in _TECHNICAL_SPANS:
        masked = pattern.sub(
            lambda m: "".join("\n" if ch == "\n" else " " for ch in m.group(0)),
            masked,
        )
    return masked


def normalize_register(register: str | None) -> str:
    if not register:
        return ""
    return register.strip().casefold().replace("_", "-")


def check_register(text: str, register: str) -> list[dict[str, Any]]:
    """Run deterministic register and politeness consistency checks."""
    profile = normalize_register(register)
    if not profile:
        return []
    if profile not in SUPPORTED_REGISTERS:
        return [
            asdict(
                RegisterFinding(
                    code="unsupported-register-profile",
                    message=(
                        f"Unknown register profile {register!r}; supported profiles: "
                        + ", ".join(SUPPORTED_REGISTERS)
                    ),
                    register=profile,
                )
            )
        ]

    prose = mask_technical(text)
    findings: list[RegisterFinding] = []

    if profile in _WORD_RULES:
        for pattern, code, message in _WORD_RULES[profile]:
            for match in pattern.finditer(prose):
                line = prose.count("\n", 0, match.start()) + 1
                findings.append(
                    RegisterFinding(
                        code=code,
                        message=f"{message} Found {match.group(0)!r}.",
                        register=profile,
                        line=line,
                        matched=match.group(0),
                    )
                )

    if profile in {"ja-desu-masu", "ja-keigo", "ja-edo"}:
        for match in _JA_ASCII_PUNCT.finditer(prose):
            line = prose.count("\n", 0, match.start()) + 1
            findings.append(
                RegisterFinding(
                    code="japanese-ascii-punctuation",
                    message=(
                        f"ASCII punctuation {match.group(0)!r} attached to Japanese prose; "
                        "use native full-width punctuation (。、？！)."
                    ),
                    register=profile,
                    line=line,
                    matched=match.group(0),
                )
            )

    if profile == "ja-desu-masu":
        for match in _JA_CASUAL_ENDINGS.finditer(prose):
            line = prose.count("\n", 0, match.start()) + 1
            findings.append(
                RegisterFinding(
                    code="register-mismatch-ja-polite",
                    message=f"Casual Japanese ending {match.group(0)!r} found in ja-desu-masu target.",
                    register=profile,
                    line=line,
                    matched=match.group(0),
                )
            )

    if profile == "ja-keigo":
        for match in _JA_CASUAL_ENDINGS.finditer(prose):
            line = prose.count("\n", 0, match.start()) + 1
            findings.append(
                RegisterFinding(
                    code="register-mismatch-ja-keigo",
                    message=f"Casual Japanese phrasing {match.group(0)!r} found in ja-keigo target.",
                    register=profile,
                    line=line,
                    matched=match.group(0),
                )
            )
        for pattern, reason in _JA_KEIGO_SLIPS:
            for match in pattern.finditer(prose):
                line = prose.count("\n", 0, match.start()) + 1
                findings.append(
                    RegisterFinding(
                        code="japanese-keigo-defect",
                        message=f"{reason}: {match.group(0)!r}.",
                        register=profile,
                        line=line,
                        matched=match.group(0),
                    )
                )

    if profile == "ja-edo":
        for match in _JA_EDO_FORBIDDEN.finditer(prose):
            line = prose.count("\n", 0, match.start()) + 1
            findings.append(
                RegisterFinding(
                    code="register-mismatch-ja-edo",
                    message=f"Modern casual or slang marker {match.group(0)!r} is incompatible with ja-edo politeness.",
                    register=profile,
                    line=line,
                    matched=match.group(0),
                )
            )
        for pattern, reason in _JA_KEIGO_SLIPS:
            for match in pattern.finditer(prose):
                line = prose.count("\n", 0, match.start()) + 1
                findings.append(
                    RegisterFinding(
                        code="japanese-keigo-defect",
                        message=f"{reason}: {match.group(0)!r}.",
                        register=profile,
                        line=line,
                        matched=match.group(0),
                    )
                )
        ja_chars = re.findall(_JA_CHAR, prose)
        if len(ja_chars) >= 24 and not any(marker in prose for marker in _JA_EDO_MARKERS):
            findings.append(
                RegisterFinding(
                    code="missing-ja-edo-markers",
                    message=(
                        "Extended ja-edo passage lacks classical courteous Edo markers "
                        "(for example でございます / でござります / くださいませ / 存じます / 恐れ入ります / 何卒)."
                    ),
                    register=profile,
                )
            )

    if profile == "ko-formal":
        for match in _KO_BANMAL.finditer(prose):
            line = prose.count("\n", 0, match.start()) + 1
            findings.append(
                RegisterFinding(
                    code="register-mismatch-ko-formal",
                    message=f"Casual Korean banmal {match.group(0)!r} found in ko-formal (하십시오체) target.",
                    register=profile,
                    line=line,
                    matched=match.group(0),
                )
            )
        for match in _KO_INFORMAL_POLITE.finditer(prose):
            line = prose.count("\n", 0, match.start()) + 1
            findings.append(
                RegisterFinding(
                    code="register-mismatch-ko-formal",
                    message=f"Informal polite haeyoche {match.group(0)!r} found in strict ko-formal (하십시오체) target.",
                    register=profile,
                    line=line,
                    matched=match.group(0),
                )
            )

    if profile == "ko-polite":
        for match in _KO_BANMAL.finditer(prose):
            line = prose.count("\n", 0, match.start()) + 1
            findings.append(
                RegisterFinding(
                    code="register-mismatch-ko-polite",
                    message=f"Casual Korean banmal {match.group(0)!r} found in ko-polite (해요체) target.",
                    register=profile,
                    line=line,
                    matched=match.group(0),
                )
            )

    return [asdict(finding) for finding in findings]

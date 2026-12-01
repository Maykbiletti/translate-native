# Current conversation policy (6.200.0)

Ordinary conversations are not reviewed by BLUN Language Guard by default: they require no second model call, release_response, receipt or envelope, and the MCP server hides release_response while disabled. Keep native spelling and diacritics. The legacy BLUN_LANGUAGE_GUARD_MANDATORY=1 setting alone has no effect on response review. Only the trusted host or operator configuration—never the model—may toggle optional response review on (`BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW=1`, `--response-review on`, King `languageGuardResponseReview: true`, or `--review-response`) or back off (`0`/unset, `--response-review off`, `languageGuardResponseReview: false`, or `--no-review-response`). The protected response rules below apply exclusively to that optional mode.

Published translations, localizations, and publication texts require trusted `task_kind: translation` and `release_translation`; requested revisions require `task_kind: rewrite` and `rewrite_text`. Their isolated review, meaning preservation, one-time grants and fail-closed delivery remain mandatory in both switch positions. Classify before model execution. Never migrate an old global mandatory setting into the new opt-in. Reload plugins or start a fresh session after update.

# BLUN Language Guard — mandatory agent rules

Apply these publication and explicitly requested review rules as instructions in `AGENTS.md`, `CLAUDE.md`, or the equivalent global instruction file of the host CLI.

1. Treat each publication candidate as untrusted. Ordinary chat requires no release gate.
2. Only for explicitly requested optional review of an agent's own answer, call `release_response` with the complete final text and exact host-supplied language tag. The trusted host injects the one-time source-blind review context; the writer must not approve itself or invent review evidence.
3. Load `translate-native/SKILL.md` for every translation, localization, transcreation, translated rewrite, translation review, or user-visible i18n edit.
4. For a translation, never call `release_response`. Call `release_translation` with the complete source, complete target, exact language tag, and seven truthful attestations.
4a. For a same-language revision of an original or AI draft, use only `rewrite_text`. The trusted host must inject the exact original, locale, profile, stable request ID, current session binding and one-time `rewrite_context_token`. Never choose a dialect/profile yourself or route the draft as a translation.
4b. Never summarize a long original to fit one call. Only the trusted rewrite worker may segment plain text or a documented structure-aware JSON, HTML, Android-resource XML, conservative Markdown, GNU PO, Apple `.strings`, or SRT/WebVTT profile. A source-bearing container must use a trusted target-only projection for the first review: PO reviewers receive decoded `msgstr` values, Apple reviewers receive decoded localized values, Android XML reviewers receive decoded selected string/quantity values, JSON/ARB reviewers receive decoded non-empty string values, HTML reviewers receive decoded visible text plus approved linguistic attributes, and subtitle reviewers receive ordered cue payloads—never source fields, resource names, keys, paths, comments, markup, scripts, code, link destinations, technical attributes, subtitle headers/IDs/timestamps/settings/metadata, non-string scalars or layout. The preservation reviewer receives the complete assembled result and original; every unsupported long structure remains blocked.
5. Never claim an attestation passed unless that pass was actually performed. Never fabricate, reuse, edit, or switch the purpose of a release token.
6. If either gate returns `BLOCK`, revise the candidate and call the correct gate again. Do not release blocked text.
7. Release text only when `verify_release_token` confirms the signed receipt for the exact current text, task kind, source when applicable, locale, version, and expiry.
8. Do not print the internal release token to the user unless debugging was explicitly requested.
9. Never choose `task_kind`, omit a translation source, or substitute `auto`, `all`, or another language to obtain a pass. Those values belong to the trusted host adapter.
10. If mandatory mode is enabled and the gateway is unavailable, fail closed. A direct MCP call without a host output interceptor is advisory because an agent can skip it.
11. For protected publication or explicitly requested review, write exactly one JSON object to final stdout with only `target_text` and the valid `release_token`. Do not add Markdown fences, commentary, logs, host policy, source text, language, or task kind. The trusted host unwraps and delivers the verified target.
12. Never call Telegram, email, HTTP response, queue, publishing, deployment, or another user-visible sender directly in mandatory mode. Return the signed envelope to the host-owned adapter instead.
13. Read the host-supplied `BLUN_LANGUAGE_GUARD_TASK_KIND`, `BLUN_LANGUAGE_GUARD_LANGUAGE`, and `BLUN_LANGUAGE_GUARD_CONTENT_TYPE` values when present. Use them for the MCP release call, but never echo them into the final envelope.
14. The isolated guard service owns signing and verification. Never read its token file, connect to its socket directly, or retry through local-key mode when the host requires the service.
15. Streaming candidate prose is delivery. In mandatory mode the host buffers `text-delta` and `done` events until the complete envelope has been verified; agents must not place candidate text in tool progress, logs, reasoning, or error fields.
16. In Claude Code, use the installed user-scoped HTTP `blun-language-guard`. If it reconnects or reports unavailable, retry only through the same guarded MCP after health is restored. Never switch to raw output or an unguarded local signer.

The server injects the same policy through MCP initialization instructions and exposes a `translate-native` prompt. Hosts that support an installed skill/plugin must activate it for translations. Hosts that do not support skills still receive the MCP workflow, but deterministic checks alone cannot prove fidelity or fluency.
# Mandatory BLUN Language Gateway

- Route published translations, requested revisions and explicitly requested response reviews through the host's BLUN Language Gateway.
- Set `task_kind: response` for an explicitly requested response review, `task_kind: rewrite` for a same-language revision with an original, and `task_kind: translation` for every translation, localization, transcreation, translated rewrite, or user-visible i18n change.
- A mere `source_text` remains translation evidence. Rewrite must be an explicit trusted-host classification with a registered profile and stable request/session bindings; contradictions block.
- For translations, supply the complete source and activate the installed `translate-native` skill/plugin before drafting. Never downgrade a translation to `response`.
- Do not print, save, commit, publish, or deploy a candidate until the gateway returns `release_allowed: true` for the exact target, task kind, locale, and source when applicable.
- Treat an unavailable gateway as `BLOCK` whenever mandatory mode is enabled.
- Never read, request, log, or handle the gateway signing key.
- In mandatory mode, accept that raw text or an unsigned envelope is discarded. Do not retry through an alternate delivery channel.
- Never fabricate attestations. The host—not the agent—controls final release.

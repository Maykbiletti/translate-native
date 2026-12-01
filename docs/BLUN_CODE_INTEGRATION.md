# BLUN Code mandatory language release

## Security boundary

BLUN Code must treat model output as untrusted until the isolated Language Guard verifies the exact final envelope. The runtime must buffer model `text-delta` and `done` events, retain Telegram and HTTP credentials outside the agent process, and invoke a sender only with the verified `target_text`.

The only agent-owned final fields are:

```json
{
  "target_text": "Natürlich ist das möglich.",
  "release_token": "blg6.…"
}
```

BLUN Code owns the task kind, exact language, complete translation source, content type, agent identity, and delivery channel. Unknown fields or an attempt to return these host fields blocks before delivery.

## Runtime sequence

1. The installer writes the named MCP entry to `~/.blun/mcp.json`, creates the service token, and starts the isolated guard service.
2. BLUN Code imports that named entry once into its encrypted MCP store without replacing existing MCP servers.
3. The host creates a structured route. Ordinary chat without a source defaults to `response`; a translation, localization, or publication task supplies `languageGuardSourceText` and `languageGuardLanguage` (and/or `languageGuardTaskKind: translation|rewrite` / `languageGuardOperation: translate|localize|publish|publication|...`). A source or `publish`/`publication` operation with no explicit task kind routes to protected `translation` (requiring complete `source_text`); a source or translation/localization/publication operation combined with explicit `response` blocks fail-closed as contradictory metadata (`mode_confusion`).
4. **Ordinary chat default (`off`) vs. explicit host toggle (`on` / `off`):**
   - By default, ordinary `response` turns do **not** require `release_response`, an isolated reviewer call, a receipt, or a delivery envelope, and the MCP server hides `release_response` from `tools/list` and blocks direct calls with `response-review-disabled`. Legacy `BLUN_LANGUAGE_GUARD_MANDATORY=1` does not enable ordinary-response review.
   - Only the trusted host or operator configuration can toggle ordinary-response review in either direction:
     - Enable (`on`): `languageGuardResponseReview: true` in host config, or `BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW=1`, or `blun_language_guard.py serve --response-review on`, or `enforced_delivery.py --review-response`.
     - Disable (`off`): omit / `languageGuardResponseReview: false` (overrides inherited env `=1`), or `BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW=0`, or `blun_language_guard.py serve --response-review off`, or `enforced_delivery.py --no-review-response`.
   - Model output, tool arguments, and request `meta` can **never** enable or disable ordinary-response review.
5. For translations, localizations, publication texts, same-language rewrites, and explicitly host-enabled response reviews, BLUN Code adds the mandatory instruction to the model turn and suppresses unverified candidate text events.
6. The agent applies `translate-native` for translations/localizations/publication texts, calls `release_translation` (or `rewrite_text` for rewrites; `release_response` only when host-enabled for ordinary chat with a host-issued one-time `review_context_token` from `prepareResponseReview`), and returns the strict two-field envelope.
7. BLUN Code asks the isolated service to verify the exact text, purpose, source, language, content policy, and receipt. For translations, the service runs `verify`; for rewrites and host-enabled ordinary responses, the adapter performs session-bound `authorize_delivery` followed by one-time `consume_delivery` (because `guard_service.py` rejects bare `verify` for `response`). For adapter-generated response epochs, `releaseResult` automatically retires the session epoch (`retire_session_epoch`) after delivery, error, or cancellation; hosts managing their own `languageGuardSessionEpoch` should call `retireContext(guardContext)` on session end or abort so stale receipts cannot be replayed. Local cancellation and final emission are mutually exclusive (an abort arriving while delivery verification is in flight suppresses emission synchronously), and `retireContext` separates the local fail-closed lock from Guard-confirmed retirement (`retired: true` is returned only after `GuardService` confirms it). Only a valid result becomes a renderer delta, desktop result, Telegram message, or another external response.

> **Long-running ON-mode note:** The Node adapter keeps only `WeakMap`-backed per-turn state and a single fallback session ID per guard instance, so adapter memory stays constant across turns. Inside `integrations/guard_service.py`, `session_epoch_history` retains every registered epoch hash and retirement tombstone for the lifetime of the guard process to prevent replay; pruning/bounding `session_epoch_history` in `guard_service.py` is a separate server-gated change outside the client-adapter toggle.

> **Compatibility note for bundled BLUN King CLI releases (e.g. `9.1.706`):** Earlier King builds bundled a pre-6.3 snapshot whose built-in MCP response reviewer called `release_response` without a host-issued one-time `review_context_token` and then called `verify_release_token` with `purpose: "response"`. Because current `translate-native` enforces isolated review contexts (`guard_service.py`) and rejects bare `verify` for `response`, updating a King CLI bundle to `translate-native` `6.200.0+` also requires wiring King's host reviewer to `prepareContext` / `prepareResponseReview` → MCP `release_response` (with `review_context_token`) → `releaseResult` (`authorize_delivery` + `consume_delivery`) → `retireContext` before enabling ON-mode response review in King.

## DSGVO & EU AI Act transparency

- **Data minimization (Art. 5(1)(c) DSGVO):** When ordinary-response review is `off` (the default), ordinary chat messages do not enter the Language Guard, any secondary reviewer model, or Guard audit logs.
- **Transparency, legal basis & revocation (Art. 6, 7, 12–14 DSGVO):** When an operator explicitly switches ordinary-response review `on`, ordinary chat replies are transmitted to the operator-configured Guard/reviewer. The operator must disclose that processing to users, verify lawful basis and retention/deletion limits for Guard audit and reviewer metadata, and can stop that processing immediately by switching back to `off`.
- **EU AI Act transparency & operator oversight:** Neither the default bypass for ordinary chat nor optional review is hidden: documentation, MCP instructions, and host configuration state explicitly whether ordinary chat is unreviewed (`off`) or host-reviewed (`on`). The model cannot alter the switch. Translations, localizations, and publication texts always remain fail-closed regardless of the ordinary-response switch, and Guard receipts never replace human editorial or legal sign-off.

Errors, cancellations, approvals, and host-generated status messages are not model prose and may remain visible, but they must never interpolate an unverified candidate.

## Trusted metadata

The adapter accepts these host-owned fields in `meta`:

- `languageGuardTaskKind`: `response` or `translation`;
- `languageGuardLanguage`: exact BCP 47 language or locale;
- `languageGuardSourceText`: complete independently captured source for translations;
- `languageGuardContentType`: `prose`, `title`, `meta_description`, or `ui`.

Telegram may use the sender's `language_code` as the response language when no explicit session language is set. Desktop sessions fall back to the configured BLUN interface language. A product should expose an explicit conversation language when interface language and response language can differ.

Free-form prompt inspection is not an authority boundary. No regex or model classifier can prove that arbitrary text is or is not a translation request. A translation workflow therefore needs a structured UI or API route that supplies the source and target language. Until that route exists, the adapter instructs an agent not to execute a translation through the response path; high-assurance deployments should block ambiguous free-form translation requests at intake.

## Deployment levels

- Per-user autostart protects against accidental secret inheritance and forgotten tools.
- A separate service account or container protects the key from a hostile agent running as the desktop user.
- A remote signer additionally separates the host machine, but must use authenticated transport, replay limits, bounded requests, and the same content-free audit policy.

The automatic repository updater refreshes the skill, MCP server, service, and portable adapters. BLUN Code itself follows its own signed application update channel; updating one repository does not silently rewrite the other.

## BLUN adapter compatibility evidence

Claude `Stop`/`SubagentStop` payloads are not the BLUN adapter contract. BLUN
hosts use the `meta` fields above and return an `answer`/`reply` release envelope;
they must not invent Claude `stop_hook_active` or `agent_id` fields to satisfy
a different client's hook. Agent identity is supplied separately by the host.

Premortem: filtering the source based on an explicit task label could discard
translation evidence before the shared router sees it. Coercing malformed
metadata to strings could also turn invalid input into an apparently valid
request. The adapter now passes task and source unchanged into that router.
The regression first reproduced the downgrade, then verified its rejection,
source-based inference, exact source/locale forwarding and invalid-type rejection
for desktop and Telegram. Existing response and explicit-translation contracts
remain supported.

Run `node tests/blun_code_language_guard_test.js` for these adapter probes.
They use a simulated verification service, not a live King process or real
Fredrik session. Passing them does not establish compatibility with a particular
installed King build. Before deploying that build, capture its actual host
metadata and event/result shapes without credentials, replay them in an isolated
test, and verify normal responses, translation source/locale binding, cancelled
turns, streaming and service outages. Keep model text buffered and confirm that
no desktop/Telegram sender receives rejected text. Record the King and guard
revisions with the result; do not install or restart a live agent as part of
these repository tests.

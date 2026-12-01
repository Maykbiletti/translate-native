<p align="center">
  <img src=".github/social-preview.png" alt="BLUN Translate Native — Meaning in. Native language out." width="100%">
</p>

<div align="center">

# BLUN Translate Native

### Meaning in. Native language out. Release only after proof.

**The single unified language, orthography, register & release-gate engine for AI agents — built to translate any human language like a native writer, from all 24 EU languages to Japanese Business Keigo and Classical Edo Politeness.**

<p>
  <img alt="Version 6.200.0" src="https://img.shields.io/badge/version-6.200.0-111827?style=flat-square">
  <img alt="MIT License" src="https://img.shields.io/badge/license-MIT-7C3AED?style=flat-square">
  <img alt="Python 3.10+" src="https://img.shields.io/badge/python-3.10%2B-3776AB?style=flat-square">
  <img alt="Zero Dependencies" src="https://img.shields.io/badge/dependencies-zero-16A34A?style=flat-square">
  <img alt="Languages: All Human Languages" src="https://img.shields.io/badge/languages-EU--24%20%2B%20global-E11D48?style=flat-square">
</p>

**Built by BLUN · Skill + Orthography & Register Guard + MCP + Cryptographic Release Gate.**

[Quickstart](#quickstart--mandatory-agent-setup) · [Before & After](#before--after-see-the-difference) · [Registers & Japanese Edo Politeness](#registers-politeness--japanese-edo-courtesy) · [CLI & JSON Catalogs](#cli--json-i18n-catalog-validation) · [Architecture](#how-the-release-gate-works) · [Changelog](docs/CHANGELOG.md)

</div>

---

> **Stop translating strings. Start re-authoring meaning inside the target language's own system.**

AI models can write fluently in conversation yet immediately slip into stiff calques, stripped accents, mixed address forms (`Du`/`Sie`), or broken honorifics the moment a task is labeled "translation" or lives inside an i18n file. **Translate Native** eliminates that failure mode with one self-contained, zero-dependency workflow combining **native rewriting**, **deterministic orthography/script/register guards**, **isolated source-blind review**, and **cryptographically signed release receipts**.

`translate-native` is the **sole authoritative language and orthography repository** from BLUN — fully superseding and unifying the legacy separate `native-diacritics` skill.

---

## Before & After: See the Difference

| Language / Register | Typical AI Output (Blocked ❌) | BLUN Translate Native (Released ✅) |
| --- | --- | --- |
| **German (`de-DE`, `de-du`)** | `Oeffne deine Einstellungen und speichern Sie Ihre Aenderungen.` | `Öffne deine Einstellungen und speichere deine Änderungen.` |
| **Swedish (`sv-SE`)** | `BLUN låter dig fördela uppgiften på ett smart sätt till desktop- och mobilprogramvara.` | `BLUN låter dig automatiskt välja den modell som passar bäst för programvara på datorer och mobila enheter.` |
| **Spanish (`es-ES`)** | `Donde esta la pagina de configuracion? Iniciar sesion nueva` | `¿Dónde está la página de configuración? Empezar una sesión nueva` |
| **Czech (`cs-CZ`)** | `Nastaveni ulozeno. Dekuji za vasi otazku.` | `Nastavení uloženo. Děkuji za vaši otázku.` |
| **Romanian (`ro-RO`)** | `Mulţumesc pentru salvarea setărilor din Bucureşti.` *(wrong Turkish cedilla `ş`/`ţ`)* | `Mulțumesc pentru salvarea setărilor din București.` *(true comma-below `ș`/`ț`)* |
| **Greek (`el-GR`)** | `Anoixe tis rythmiseis kai apothikefse tis allages.` *(Greeklish)* | `Άνοιξε τις ρυθμίσεις και αποθήκευσε τις αλλαγές.` |
| **Japanese Keigo (`ja-JP`, `ja-keigo`)** | `お客様が設定を確認いたしました.` *(inverted honorific + ASCII period)* | `お客様の設定を確認いたしました。` |
| **Japanese Edo Politeness (`ja-JP`, `ja-edo`)** | `最新の変更を保存できなかったよ。履歴は残ってるからOK。` | `恐れ入ります、直近の変更をお納めすることが叶いませんでした。すでに控えてございます履歴はそのまま残っておりますので、何卒ご安心くださいませ。` |

---

## Quickstart & Mandatory Agent Setup

### 1. Clone & install once (Claude Code, Codex, BLUN King, CLI)

```bash
git clone https://github.com/Maykbiletti/translate-native.git
cd translate-native
python3 installer/blun_language_guard.py install
python3 installer/blun_language_guard.py doctor
```

Update safely at any time (clones, runs the test suite, fast-forwards, and health-checks before cutover):

```bash
python3 installer/blun_language_guard.py update
```

### 2. Activate as mandatory workflow for your agents

- **Skill invocation:** copy or symlink `translate-native/` into your agent's skill directory (`$translate-native`), or load [`translate-native/SKILL.md`](translate-native/SKILL.md).
- **Persistent agent rules:** copy [`integrations/AGENT_RULES.md`](integrations/AGENT_RULES.md) into `AGENTS.md`, `CLAUDE.md`, or your host CLI's global instructions so every published translation, UI catalog update, and requested same-language rewrite runs through the gate.
- **Claude Code persistent HTTP MCP:** for Claude Code, use the persistent runtime shown in Version 6.3 together with the current Version 6.200.0 plugin (`python3 installer/blun_language_guard.py mcp-service status` / `claude mcp get blun-language-guard`).
- **Other MCP clients (`stdio` fallback):**
  ```bash
  python3 translate-native/scripts/blun_language_guard.py serve
  ```
  Merge [`mcp-config.example.json`](mcp-server/mcp-config.example.json) with your absolute path.

---

## How the Release Gate Works

```text
Source / Original / Candidate
        │
        ▼ trusted host classifies task_kind & binds exact locale / register
        ├── Ordinary chat (response) ──► Native spelling & diacritics (no extra model call)
        ├── Same-language rewrite    ──► Creator → Source-blind native review → Preservation review → Guard
        └── Translation / i18n       ──► 7-Pass Native & Fidelity Workflow → release_translation
                                                  │
                                                  ▼
                         Deterministic Orthography, Script, Volume & Register Guard
                                     ├── BLOCK  ──► Fix findings & re-verify
                                     └── PASS   ──► Cryptographic blg6 receipt → Verify → Deliver
```

Every published translation must pass **seven gates** before a signed receipt is issued:

1. **Meaning** — every claim, relationship, condition, and caveat remains equivalent.
2. **Completeness** — nothing is omitted, truncated, duplicated, or invented.
3. **Precision** — negation, modality, numbers, units, entities, and glossary terms stay exact.
4. **Nativeness** — calques, source syntax, unnatural collocations, and generic AI filler are rewritten from scratch.
5. **Fit & Register** — locale, script, politeness level, audience, and medium stay 100 % consistent.
6. **Integrity** — keys, placeholders (`{name}`, `{{count}}`, `%s`), ICU plurals, URLs, HTML/XML tags, and code stay untouched.
7. **Orthography** — UTF-8, Unicode NFC, native diacritics, scripts, punctuation (`¿¡`, `。、`, U+202F, `ș`/`ț`), and bidi safety pass.

### Ordinary Chat Switch (Host-Only), DSGVO & EU AI Act

By default, **BLUN Language Guard checks translations, localizations, transcreations, publication texts, and explicitly classified same-language rewrites — and is OFF for ordinary chat answers**:

| Surface | Default (`off`) | Explicit host opt-in (`on`) | Explicit host switch-off (`off`) |
| --- | --- | --- | --- |
| **MCP server (`blun_language_guard.py serve`)** | `BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW` unset or `0` (`release_response` omitted from `tools/list`, fails closed if called) | `BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW=1` or `--response-review on` | `BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW=0` or `--response-review off` (overrides inherited env) |
| **Persistent HTTP MCP (`mcp_http_gateway.py`)** | Installed service leaves `BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW` unset (`off`) | Set `BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW=1` in the host service environment (not auto-set by installer) | Unset or set `BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW=0` in the host service environment |
| **BLUN King host adapter (`blun-code-language-guard.js`)** | `languageGuardResponseReview` omitted or `false` | `languageGuardResponseReview: true` (or env `=1`) | `languageGuardResponseReview: false` (overrides env `=1`) |
| **Portable delivery CLI (`enforced_delivery.py`)** | No flag and env unset/`0` | `--review-response` (or env `=1`) | `--no-review-response` (overrides env `=1`) |
| **Claude hooks & portable `pre_output_guard.py`** | `BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW` unset or `0` | `BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW=1` | `BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW=0` |

- **Host-only control, never model-controlled:** Legacy `BLUN_LANGUAGE_GUARD_MANDATORY=1` never enables ordinary-response review, and no MCP tool argument, prompt field, or response envelope can toggle it on or off.
- **Persistent HTTP MCP (`mcp_http_gateway.py`) per-platform switch, restart, update behavior & verification** *(the installer does not persist or auto-toggle this switch; an installer CLI toggle would be a separate server-gated change)*:
  - **Linux (`systemd --user`, `blun-language-guard-mcp.service`):** Prefer a separate drop-in `~/.config/systemd/user/blun-language-guard-mcp.service.d/override.conf` under `[Service]` (instead of editing `blun-language-guard-mcp.service` directly, which `installer/blun_language_guard.py update` regenerates): set `Environment=BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW=1` (`on`) or `Environment=BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW=0` / remove the drop-in (`off`), then restart with `systemctl --user daemon-reload && systemctl --user restart blun-language-guard-mcp.service`.
  - **macOS (`LaunchAgent`, `~/Library/LaunchAgents/ai.blun.language-guard-mcp.plist`):** Under `<key>EnvironmentVariables</key><dict>`, set `<key>BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW</key><string>1</string>` (`on`) or `<string>0</string>` / remove the key (`off`), then reload/restart with `launchctl bootout gui/$(id -u) ~/Library/LaunchAgents/ai.blun.language-guard-mcp.plist && launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/ai.blun.language-guard-mcp.plist`. **Update note:** `installer/blun_language_guard.py update` rewrites the managed `ai.blun.language-guard-mcp.plist` file (`install_mcp_http_autostart`), so re-apply any custom `BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW` setting and reload after updates.
  - **Windows (Task Scheduler / Aufgabenplanung, task `BLUN Language Guard MCP`):** Because Windows Scheduled Task actions have no separate per-task environment block, set `BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW=1` (`on`) or `0` / remove it (`off`) either in an operator-owned wrapper launched by the task or in the dedicated service account's user environment (never store secret tokens there), then restart the task with `schtasks /End /TN "BLUN Language Guard MCP"` and `schtasks /Run /TN "BLUN Language Guard MCP"`. **Update note:** `installer/blun_language_guard.py update` can replace the scheduled task action (overwriting a custom wrapper), so prefer the dedicated service account's non-secret environment or re-apply the wrapper after updates.
  - **Verify active state (all platforms, especially after every `update`):** Query `tools/list` on `/mcp` (and run `python3 installer/blun_language_guard.py mcp-service status`): `release_response` is **absent** when `off` and **present** when `on`, while `release_translation`, `verify_release_token`, `validate_text`, and `rewrite_text` are always listed. For stdio MCP and the active shell environment, run `python3 installer/blun_language_guard.py doctor` (`live MCP tools` checks `tools/list` against the configured `BLUN_LANGUAGE_GUARD_RESPONSE_REVIEW` state).
- **Translations, localizations & publication texts always remain fail-closed:** Regardless of whether ordinary-response review is `off` or `on`, `release_translation` and `rewrite_text` stay mandatory and fail-closed, and any attempt to send source-bearing or translation/localization/publication work through the ordinary `response` / `release_response` path is rejected.
- **DSGVO (Art. 5, 6, 7, 12–14):** In the default `off` mode, ordinary chat answers are not sent to the Language Guard, any secondary reviewer model, or Guard audit logs (data minimization, Art. 5(1)(c) DSGVO). If an operator explicitly enables ordinary-response review (`on`), ordinary replies are forwarded to the operator-configured isolated Guard/reviewer; the operator must inform users transparently (Art. 12–14 DSGVO), ensure a valid legal basis / withdrawal path, and verify retention and deletion schedules for audit and reviewer records. Switching back to `off` stops forwarding immediately on the next run.
- **EU AI Act (Transparency & Human/Operator Oversight):** Ordinary chat behavior is openly documented — there is no silent or hidden Language Guard intervention in default mode, and the model cannot modify its own review policy. Even when enabled, deterministic checks and review receipts are technical safeguards, not legal or editorial sign-off for published content.

---

## Registers, Politeness & Japanese Edo Courtesy

Social distance and cultural register are built directly into both the skill contract ([`registers-and-politeness.md`](translate-native/references/registers-and-politeness.md)) and the advisory-by-default register reviewer (`register_guard.py`, with opt-in `--strict-register` blocking mode).

| Profile | Target | What it enforces |
| --- | --- | --- |
| `ja-desu-masu` | Modern polite Japanese (`丁寧語`) | Consistent `です・ます`, full-width punctuation (`。、？！`), rejects casual slang (`だよ`, `じゃん`) |
| `ja-keigo` | Business & formal Japanese (`敬語`) | Clean 尊敬語/謙譲語 actor direction, rejects double honorifics (`二重敬語` like `ご覧になられる`), casual contractions, ASCII punctuation |
| **`ja-edo`** | **Classical Edo Politeness (`江戸言葉・古典敬語`)** | Authentic courteous forms (`でございます`, `でござります`, `くださいませ`, `存じます`, `恐れ入ります`, `何卒`), rejects modern casual slang (`OK`, `だよ`, `じゃん`, `〜てる`), enforces full-width Japanese punctuation while keeping UI facts & placeholders exact |
| `ko-formal` / `ko-polite` | Korean (`하십시오체` / `해요체`) | NIKL speech-level consistency; rejects casual `반말` leaks |
| `de-du` / `de-sie` | German (`Du` vs `Sie`) | Prevents mixed `Du`/`Sie` pronouns inside the same screen or flow |
| `fr-tu` / `fr-vous` | French (`tu` vs `vous`) | Prevents mixed `tu`/`vous` address forms |
| `es-tu` / `es-usted` | Spanish (`tú` vs `usted`) | Prevents mixed `tú`/`usted` address forms |

---

## CLI & JSON i18n Catalog Validation

Zero external dependencies — runs anywhere Python 3.10+ is installed (hooks, CI, editors, release pipelines):

```bash
# Check prose for missing diacritics, Romanian cedillas, Spanish ¿¡, or non-Latin scripts
python3 translate-native/scripts/check_diacritics.py --language de target.md
python3 translate-native/scripts/check_diacritics.py --language ro target.md
python3 translate-native/scripts/check_diacritics.py --language el target.md

# Batch-check entire JSON / ARB i18n catalogs or {source, target} review bundles
python3 translate-native/scripts/check_diacritics.py --language es-ES --json catalog.json

# Enforce register & politeness consistency (e.g. German Du-Form or Japanese Edo politeness)
python3 translate-native/scripts/check_diacritics.py --language ja-JP --register ja-edo dialog.txt
python3 translate-native/scripts/blun_language_guard.py validate --language de-DE --register de-du ui.txt

# Protect placeholders, keys, HTML, XML/XLIFF, PO, Apple .strings, subtitles, and linguistic volume
python3 translate-native/scripts/translation_guard.py source.json target.json --format json
python3 translate-native/scripts/translation_guard.py source.html target.html --format html
```

### Supported structured formats

- **JSON & ARB** (order-independent key alignment, exact scalar types, untranslated segment blocking, batch catalog linting)
- **HTML** (linguistic text, accessibility attributes, and Schema.org JSON-LD while locking scripts, styles, links, and code)
- **XML, Android Resources & XLIFF 1.2/2.0**
- **GNU PO / POT** (`msgstr` target-only projection)
- **Apple `.strings`**
- **Subtitles (SRT, WebVTT, ASS)**
- **YAML localization mappings & Markdown with fenced/inline code**
- **ICU MessageFormat** (`plural`, `select`, `selectordinal`, `#`, named arguments)

---

## Global Coverage & Authoritative Standards

Translate Native has **no finite language allowlist**. It ships deterministic heuristics for **all 24 official EU languages** plus global scripts (`el`, `bg`, `ru`, `uk`, `ja`, `zh`, `ko`, `ar`, `fa`, `ur`, `he`, `vi`, `tr`, `ca`, `no`, `is`, `bs`, `sr`, `sq`) and grounds every linguistic judgment in authoritative bodies rather than noisy web scrapes:

| Authority / Reference | Role |
| --- | --- |
| **Language Academies & Councils** | Agency for Cultural Affairs Japan (文化庁 *Keigo no Shishin*), NIKL Korea (국립국어원), Rat für deutsche Rechtschreibung, Real Academia Española (RAE), Académie française, Institutet för språk och folkminnen (Isof), Czech Language Institute (ÚJČ), Academia Română (DOOM) |
| **Unicode Standard & CLDR** | NFC normalization (UAX #15), locale conventions, exemplar characters, plural rules, script boundaries |
| **W3C Language Enablement & IANA** | Writing-system layout, typography, BCP 47 language/script/region tags |
| **Leipzig Corpora & FLORES+** | Monolingual usage verification and evaluation reference (never blindly copying parallel-corpus noise) |

For uncertain, minority, historical, or low-resource varieties, the rule is **honesty**: verify against authoritative community sources or request independent review — never fake fluency.

---

## Latest Release

### Version 6.200.0: Windows UTF-8 stdio/unittest hardening & non-admin symlink-skip

- **Windows UTF-8 execution without shell env vars (#34):** `installer/blun_language_guard.py` injects `PYTHONUTF8=1` and `PYTHONIOENCODING=utf-8` for `unittest` runs and MCP probes; `check_diacritics.py` and `blun_language_guard.py` reconfigure `stdin`/`stdout`/`stderr` to UTF-8 on startup so `update-copy` and `serve` work cleanly under Windows `cp1252`.
- **Non-admin Windows symlink test skips:** guarded the remaining symlink-requiring tests in `tests/test_installer.py` behind `@unittest.skipUnless(_CAN_CREATE_SYMLINKS, ...)`.
- **Release bump for updater & Claude plugin cache synchronization:** advances `VERSION` and `.claude-plugin/plugin.json` from `6.199.0` to `6.200.0` so Claude plugin caches and folder-copy updates detect and verify the new release cleanly.

### Version 6.199.0: unified single-repo language guard, EU-24 expansion, JSON catalog linter & global register mastery

- **Single unified repository:** `translate-native` now fully absorbs and supersedes the legacy separate `native-diacritics` repository. One install covers native rewriting, orthography, script safety, registers, and cryptographic release receipts.
- **Expanded EU-24 + non-Latin orthography checks:** strengthened high-signal diacritics coverage across all 21 Latin EU languages, added deterministic Romanian cedilla-vs-comma (`ş`/`ţ` → `ș`/`ț`), Spanish opening punctuation (`¿`/`¡`), Japanese full-width punctuation (`。、？！`), and native script checks for Greek (`el`), Bulgarian/Cyrillic (`bg`/`ru`/`uk`/`mk`), Japanese (`ja`), Chinese (`zh`), Korean (`ko`), Arabic (`ar`/`fa`/`ur`), and Hebrew (`he`) directly in `check_diacritics.py`.
- **JSON i18n catalog batch mode:** `check_diacritics.py` now supports `--json` (and auto-detects `.json` files), `--lang` alias, and `-` stdin for flat, nested, and `{source, target}` review bundles.
- **Register & Politeness Guard (`register_guard.py` + `registers-and-politeness.md`):** deterministic consistency checks and comprehensive reference standards for `de-du`/`de-sie`, `fr-tu`/`fr-vous`, `es-tu`/`es-usted`, `ko-formal`/`ko-polite`, and Japanese 4-tier politeness (`ja-desu-masu`, `ja-keigo`, and classical **`ja-edo` Edo politeness**).
- **Conversation scope preserved:** ordinary conversations still require zero extra model calls, receipts, or envelopes (legacy `BLUN_LANGUAGE_GUARD_MANDATORY=1` stays ignored for ordinary chat); published translations, UI catalogs, and requested rewrites retain strict fail-closed release and isolated review.

For the complete release archive (`5.x` – `6.198.0`), see [`docs/CHANGELOG.md`](docs/CHANGELOG.md). For architecture, threat models, and host adapters, see [`docs/PREMORTEM.md`](docs/PREMORTEM.md), [`docs/native-rewrite.md`](docs/native-rewrite.md), [`docs/WEBSITE_LOCALIZATION.md`](docs/WEBSITE_LOCALIZATION.md), and [`docs/BLUN_CODE_INTEGRATION.md`](docs/BLUN_CODE_INTEGRATION.md).

---

## Repository Structure

```text
translate-native/
├── SKILL.md                             # Main combined language, orthography & register workflow
├── agents/openai.yaml                   # Agent skill metadata
├── references/
│   ├── native-translation-standard.md   # Meaning reconstruction, verification hierarchy, fidelity
│   ├── native-orthography.md            # Scripts, diacritics, punctuation, Unicode NFC
│   ├── registers-and-politeness.md      # EU-24 address forms, Korean NIKL, Japanese Keigo & Edo politeness
│   ├── translationese-review.md         # Rejecting grammatical-but-unnatural AI prose
│   ├── structured-content.md            # JSON, HTML, XML/XLIFF, PO, Apple .strings, ICU, subtitles
│   ├── commercial-localization.md       # Offers, pricing, subscriptions & commercial conditions
│   └── evaluation-protocol.md           # Defect classes, independent review & confidence routing
└── scripts/
    ├── blun_language_guard.py           # CLI + MCP release gate & cryptographic receipts
    ├── check_diacritics.py              # EU-24 diacritics, scripts, punctuation, JSON catalog linter
    ├── register_guard.py                # Deterministic register & politeness consistency guard
    ├── translation_guard.py             # Structural, placeholder, identity & volume integrity guard
    ├── language_quality.py              # Signing primitives, bidi safety, script & style reports
    ├── language_gateway.py              # Portable host gateway adapter
    └── pre_output_guard.py              # Portable fail-closed delivery verifier
```

---

## Test Suite

```bash
python3 -m unittest discover -s tests -v
```

Machine-readable failure regressions live in [`evals/regressions.jsonl`](evals/regressions.jsonl) (covering EU-24 orthography, Romanian cedilla defects, Greek/Bulgarian scripts, German `Du`/`Sie` mixing, Swedish translationese, Japanese Keigo & Edo politeness, Chinese, Vietnamese, Ukrainian, and Arabic).

---

## License

Released under the [MIT License](LICENSE).

<div align="center">

### Built for every language that people call home.

**BLUN** · [translate.blun.ai](https://translate.blun.ai) · [blun.ai](https://blun.ai)

*Get it done with BLUN.*

</div>

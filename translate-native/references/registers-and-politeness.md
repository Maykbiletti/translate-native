# Registers, Politeness & Honorifics Standard

A native translation is never just grammatically right and correctly accented — it must speak at the **exact social distance, formality level, and cultural register** the audience expects. Mixing registers inside one product, menu, or document destroys native trust immediately.

## 1. Core register contract

1. **Bind the register explicitly** before drafting: locale + audience + medium + address level (for example `de-DE` + `de-du`, `ja-JP` + `ja-keigo`, `ja-JP` + `ja-edo`, `ko-KR` + `ko-formal`).
2. **Never mix registers inside the same surface.** A German UI that switches between `Du` and `Sie`, a French flow that mixes `tu` and `vous`, or a Japanese screen that mixes `です・ます` with casual `だよ` or classical `でございます` is a **major defect**.
3. **Preserve meaning, caveats, and protected syntax across every register.** Elevated politeness never excuses softening a safety warning, omitting a fee/deadline, or modifying placeholders (`{name}`, `%s`, CLI flags, URLs).
4. **Match register to medium:** buttons, error messages, legal notices, marketing pages, support replies, and literary/historical texts follow target-language genre conventions, not English sentence structure.

---

## 2. Japanese (`ja-JP`) — Four-Tier Politeness System (including Edo Politeness)

Grounded in the Agency for Cultural Affairs (文化庁, *Keigo no Shishin* / 敬語の指針) and classical Japanese stylistic conventions, distinguish four deliberate Japanese registers:

| Profile | Japanese name | Use case | Core linguistic markers |
| --- | --- | --- | --- |
| `ja-plain` | 常体（だ・である調） | Technical specifications, encyclopedias, news, academic prose | `〜だ`, `〜である`, dictionary-form predicates; consistent throughout |
| `ja-desu-masu` | 丁寧語（です・ます調） | Modern apps, product UI, onboarding, everyday documentation | `〜です`, `〜ます`, `〜してください`, `〜できません`; clear, warm, concise |
| `ja-keigo` | 敬語（尊敬語・謙譲語・丁寧語） | Enterprise software, customer support, banking, formal B2B, legal notices | Strict actor distinction: elevate the user (`ご覧になる`, `ご入力ください`, `お選びいただけます`), humble the system/company (`確認いたします`, `ご案内申し上げます`, `承りました`, `申し訳ございません`) |
| `ja-edo` | 江戸言葉・古典敬語（商家・武家・丁重語） | High-craft classical Japanese hospitality, heritage brands, period/Edo-style courteous UI & prose | Elevated classical courteous forms (`〜でございます`, `〜でござります`, `〜いたします`, `〜くださいませ`, `〜存じます`, `恐れ入ります`, `何卒`, `ご容赦くださいませ`, `かたじけなく存じます`, `お控えくださいませ`) |

### Mandatory Japanese quality rules

- **Never confuse Sonkeigo (尊敬語) and Kenjōgo (謙譲語):**
  - Wrong: `お客様が確認いたしました` (humbling the customer's action).
  - Right (`ja-keigo`): `お客様にご確認いただきました` / `お客様がご確認になりました`.
  - Wrong: `私がご覧になります` (elevating the speaker/system).
  - Right (`ja-keigo`): `私どもで拝見いたします` / `こちらで確認いたします`.
- **Reject double honorifics (二重敬語):** avoid `おっしゃられる`, `ご覧になられる`, `お帰りになられる`, `ご拝見`. Use `おっしゃる`, `ご覧になる`, `お帰りになる`, `拝見する`.
- **Japanese Edo Politeness (`ja-edo`) rules:**
  - Use authentic courteous Edo-period phrasing (`〜でございます` / `〜でござります`, `〜くださいませ`, `何卒`, `恐れ入ります`, `ご容赦くださいませ`, `〜存じます`) consistently across headings, notices, and confirmations.
  - Strictly forbid modern casual endings (`だよ`, `だね`, `じゃん`, `〜してね`, `〜てる`, `〜ちゃう`), casual slang (`マジ`, `OK`, `了解`), and lazy Katakana anglicisms when authentic Japanese phrasing is clearer and more dignified (for example `設定` / `お控え` / `履歴` / `ご選択` instead of clunky untranslated loanwords).
  - Keep factual precision and UI clarity 100 % intact: an Edo-polite error dialog must still state unambiguously what failed, what remains saved, and what each button does.
- **Native Japanese punctuation & typography:**
  - Use full-width Japanese punctuation inside Japanese prose: `。`, `、`, `「…」`, `『…』`, `・`, `？`, `！`.
  - Never leak ASCII `,`, `.`, `?`, `!` onto the end of Japanese clauses (preserve ASCII inside URLs, code, placeholders, decimals, and version numbers such as `9.1.698`).

### Japanese register comparison example

Source (`en`): *"The latest changes could not be saved. Your saved history stays available."*

- `ja-desu-masu`: `最新の変更を保存できませんでした。保存済みの履歴は引き続き利用できます。`
- `ja-keigo`: `最新の変更内容を保存できませんでした。保存済みの履歴は引き続きご利用いただけます。`
- `ja-edo`: `恐れ入ります、直近の変更をお納めすることが叶いませんでした。すでに控えてございます履歴はそのまま残っておりますので、何卒ご安心くださいませ。`

---

## 3. Korean (`ko-KR`) & Chinese (`zh-Hans` / `zh-Hant`)

### Korean (NIKL / 국립국어원 speech levels)

- `ko-formal` (**하십시오체**): formal UI, legal/billing/enterprise systems (`저장했습니다`, `확인하십시오`, `이용할 수 없습니다`). Never mix in `해요체` (`해요`, `예요`) or casual `반말` (`했어`, `해라`).
- `ko-polite` (**해요체**): friendly modern product UI (`저장했어요`, `확인해 주세요`, `사용할 수 없어요`). Never leak casual `반말` (`해라`, `했어`, `할게`, `고마워`).
- Preserve natural Korean word spacing (띄어쓰기) and Hangul-first terminology.

### Chinese (`zh-Hans` / `zh-Hant`)

- Honor script and regional vocabulary explicitly (`zh-CN` Simplified `设置` / `软件` / `默认` vs `zh-TW` Traditional `設定` / `軟體` / `預設`).
- Respect `您` (polite formal) vs `你` (direct modern UI) consistently across the entire flow.
- Use full-width Chinese punctuation (`。`, `，`, `：`, `？`, `！`, `“…”` in `zh-CN`, `「…」` in `zh-TW`).

---

## 4. All 24 Official EU Languages — Address & Typography Matrix

| Language | Informal / Direct UI | Formal / Business | Key Orthography & Punctuation Rules |
| --- | --- | --- | --- |
| German (`de-DE`, `de-AT`, `de-CH`) | `du` / `dein` (`de-du`, lowercase in modern German) | `Sie` / `Ihr` / `Ihnen` (`de-sie`, capitalized) | `ä ö ü Ä Ö Ü ß`; `de-CH` uses `ss` instead of `ß`; never mix `du` and `Sie` |
| French (`fr-FR`, `fr-CA`) | `tu` / `ton` (`fr-tu`) | `vous` / `votre` (`fr-vous`, default in formal UI) | Accents `é è ê ë à â ç ù û î ï ô œ`; narrow NBSP (`U+202F`) before `? ! ; :` in `fr-FR`; `« … »` |
| Spanish (`es-ES`, `es-419`) | `tú` (`es-tu`) / `vos` (`es-AR`) | `usted` (`es-usted`) | Mandatory paired `¿…?` and `¡…!`; `á é í ó ú ü ñ`; avoid `Iniciar sesión` for starting a non-auth workspace session |
| Portuguese (`pt-PT`, `pt-BR`) | `tu` (`pt-PT`) / `você` (`pt-BR`) | `o senhor` / `você` | Distinguish European vs Brazilian vocabulary (`ficheiro` vs `arquivo`, `definições` vs `configurações`); `ã õ ç á â é ê í ó ô ú` |
| Italian (`it-IT`) | `tu` | `Lei` (capitalized) | Grave/acute accents (`perché`, `più`, `città`, `così`, `può`, `già`, `attività`) |
| Dutch (`nl-NL`, `nl-BE`) | `je` / `jij` | `u` / `uw` | Diaeresis in vowel hiatus (`geïnstalleerd`, `beëindigen`, `financiële`, `ideeën`) |
| Swedish (`sv-SE`) | `du` (standard modern UI via *du-reformen*) | Rare formal `ni` only on explicit request | `å ä ö Å Ä Ö` as distinct letters; never ASCII-fold |
| Danish (`da-DK`) | `du` | `De` (only archival/ceremonial) | `æ ø å Æ Ø Å` |
| Finnish (`fi-FI`) | `sinä` | `te` | `ä ö å Ä Ö Å`; natural agglutinative case inflection |
| Polish (`pl-PL`) | `ty` | `Pan` / `Pani` / `Państwo` | `ą ć ę ł ń ó ś ź ż` |
| Czech (`cs-CZ`) | `ty` | `vy` (capitalized `Vy` in direct correspondence) | `á č ď é ě í ň ó ř š ť ú ů ý ž` |
| Slovak (`sk-SK`) | `ty` | `vy` | `á ä č ď é í ĺ ľ ň ó ô ŕ š ť ú ý ž` |
| Hungarian (`hu-HU`) | `te` | `Ön` / `Maga` | `á é í ó ö ő ú ü ű` (double acute `ő ű`, never tilde/umlaut substitutes) |
| Romanian (`ro-RO`) | `tu` | `dumneavoastră` | Strict comma-below `ș ț Ș Ț` (`U+0218–U+021B`), NEVER Turkish cedilla `ş ţ` (`U+015E–U+0163`) |
| Bulgarian (`bg-BG`) | `ти` | `Вие` | Bulgarian Cyrillic alphabet (no Latin romanization) |
| Greek (`el-GR`) | `εσύ` | `εσείς` | Greek script with monotonic tonos & dialytika (`ά έ ή ί ό ύ ώ ϊ ϋ ΐ ΰ`), Greek question mark `;` / `?` conventions, zero Greeklish |
| Croatian (`hr-HR`) | `ti` | `Vi` | `č ć đ š ž` |
| Slovenian (`sl-SI`) | `ti` | `vi` (plus dual number *dvojina* where applicable!) | `č š ž` |
| Estonian (`et-EE`) | `sina` | `Teie` | `ä ö õ ü š ž` |
| Latvian (`lv-LV`) | `tu` | `Jūs` | `ā č ē ģ ī ķ ļ ņ š ū ž` |
| Lithuanian (`lt-LT`) | `tu` | `Jūs` | `ą č ę ė į š ų ū ž` |
| Irish (`ga-IE`) | `tú` | `sibh` | Fada acute accents `á é í ó ú Á É Í Ó Ú` and initial mutations |
| Maltese (`mt-MT`) | `int` | `int` / polite phrasing | `ċ ġ għ ħ ż à è ì ò ù` |
| English (`en-GB`, `en-IE`, `en-US`) | Direct second person `you` | Formal modal/impersonal phrasing | Consistent spelling standard (`colour`/`color`, `realise`/`realize`) |

---

## 5. Authoritative Verification Sources

- **Japan:** Agency for Cultural Affairs (文化庁) — *Keigo no Shishin* (敬語の指針)
- **Korea:** National Institute of Korean Language (국립국어원, NIKL)
- **Germany/Austria/Switzerland:** Rat für deutsche Rechtschreibung
- **Spain:** Real Academia Española (RAE) & Asociación de Academias de la Lengua Española
- **France:** Académie française & Office québécois de la langue française (OQLF)
- **Sweden:** Institutet för språk och folkminnen (Isof)
- **Czechia:** Ústav pro jazyk český AV ČR (ÚJČ)
- **Romania:** Academia Română (DOOM)
- **Global Locale Data:** Unicode CLDR, Unicode Standard (UAX #15), W3C Language Enablement Index, IANA Language Subtag Registry

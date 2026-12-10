# Changelog — Local File Bridge skill

Notable, user-facing changes to the OWUI skill

## 3.8.0 — 2026-12-10 (skill + extension: files bundled in a skill)

- New `/skill_file` endpoint (extension 3.8.0): read a file bundled in
  an Open WebUI skill — `.pptx`/`.docx`/`.xlsx` templates, logos, fonts —
  as exact bytes. `read_skill_file` returns metadata only for binary
  files and the sandbox cannot reach the skills API on its own.
- Helpers `skill_files(id)` (file list) and `skill_file(id, path)`
  (bytes) in both skill variants and in the injected client; new skill
  section "Files bundled in a skill (templates, logos, fonts)".
- This is the extension's first endpoint that performs a network
  request: a read-only GET to the page's own Open WebUI origin on the
  skills API, authenticated by the browser session. Research, the Open
  WebUI source patch and a Tool-only alternative:
  docs/RESEARCH-owui-skill-files.md. Not yet packaged.

## 3.7.4 — 2026-10-27 (extension skills only: tester Run 4)

Both `SKILL-EXT.md` and `SKILL-EXT-TOKEN.md` address the five behaviour
gaps reported in the 40-case tester run:

- Verify possible name corrections against the user's own material;
  ask when the spelling is ambiguous and identify the supporting file.
- Fill PowerPoint/Word templates in place. Fresh text-slide helpers
  fill placeholders and remove unused content areas while preserving
  date/footer/slide-number fields; Word guidance preserves run formatting
  and accounts for tokens split across runs.
- Add a PDF table helper using `fpdf.fonts.FontFace` for headings.
- Separate PDF setup from the output example and require setup before
  any other fpdf import, including after a sandbox reset.
- Put third-party imports on separate lines so host package scanners
  can discover both docx and pptx, including the fallback recipe.

Skill version only: the extension/client versions and compatibility floor
are unchanged. The missing-file and append-to-PDF behaviours already
matched the intended contract and need no changes.

## 3.7.3 — 2026-10-25 (extension 3.7.3: branch-review fixes)

An independent review of `feat/runtime-injection` (commit `cb1cd9d`)
held merge and store submission on five findings. All five are fixed;
each has a regression test that fails on 3.7.2 and passes here.

- **F1 (P1) `bridge_path` re-anchored explicit paths.** The 3.7.2
  rightmost-root scan looked at EVERY segment, so
  `rA/reports/Archive/budget.xlsx` came back as `rB/budget.xlsx` — a
  different shared folder, and `rA/Shared/x` lost a directory level.
  Now: a root-qualified path is returned as typed; an ordinary relative
  path is never re-anchored; only a pasted ABSOLUTE path is searched for
  a folder name (deepest match, so the 3.7.2 Windows-ancestor case still
  works). If an absolute path could belong to more than one shared
  folder it raises and names the candidates instead of guessing. Fixed
  in `extension/ofb-client.py` and BOTH skill bootstraps, with the
  injector regenerated; `tests/unit/bridge_path_test.py` runs all three
  copies over 21 cases.
- **F2 (P1) `/find` and `/list` returned paths that did not name their
  folder.** With several folders shared, a bare relative path resolved
  against the FIRST folder, so following a search result hit a different
  file (or 404). Every match/entry now carries a root-qualified `path`
  plus `rel`/`root_id`/`root_name`, and `/stat`, `/peek`, `/edit`,
  `/image_info`, `/image_b64` echo a round-tripping path. Single-folder
  installs keep the historical bare shape.
- **F3 (P1) concurrent moves could show the approval card in the wrong
  chat tab.** The requesting tab lived in a module-level
  `LAST_MOVE_SENDER_TAB` that a second interleaved move overwrote during
  the async pre-checks. The tab now travels as request-local context
  (sw.js → `fsRoute` → `epMove` → late gate), including batch moves and
  the chunked-write finalize gate.
- **F4 (P2) a denied batch move left destination folders behind.** The
  batch pre-validation created missing parents before the card. It is
  read-only now; parents are created only after approval, inside each
  item's `epMove`.
- **F5 (P2) `/find` silently truncated at its result cap.** Reaching
  `max` now sets `truncated:true` with a narrowing hint; an exact-cap
  search that genuinely finished reports `truncated:false` plus
  "this IS the complete list" (a bounded probe decides, so a huge share
  cannot turn one search into two full walks).
- **Docs (store blockers).** `docs/PRIVACY.md` now states that retained
  versions (`.ofb-snapshots`) and trash (`.ofb-trash`) are ordinary
  files INSIDE the user-selected folder — not browser storage, and NOT
  removed by uninstalling — and describes multi-folder support.
  `docs/CHROME-WEB-STORE.md` names the 3.7.3 package, adds a `scripting`
  permission justification, and separates the STATICALLY declared
  `relay.js`/`confirm.js` matches from the runtime-registered injector.

CI now regenerates the injector and compares it byte-for-byte, checks
the client against both skill copies, and runs the F1–F5 suites
(`tests/unit/`), so a one-copy fix cannot pass again.

Versions: manifest 3.7.3 / FS_VERSION 3.7.3-EXT / client 3.7.3-inj /
skill v3.7.3-EXT (both variants).

## 3.7.2 — 2026-10-25 (extension 3.7.2: upload-candidate build)

Tester retest of 3.7.1: all six claims pass, regression clean, best
suite run so far. Two fixes they asked for in the same build:

- **minimum_chrome_version 111 → 119.** matchOriginAsFallback on
  REGISTERED content scripts is Chrome 119+ per the API docs; on 118
  the Security card said "injection active" while nothing injected.
  119 is the honest floor.
- **bridge_path() rightmost-root match.** It cut at the FIRST segment
  naming a root, so a pasted absolute path whose ANCESTOR shares the
  root's name (N:\Shared\…\shared\…) truncated at the ancestor and
  404'd everything under it. Now matches the RIGHTMOST root-naming
  segment. Fixed in the injected client AND the pasted fallback block
  (unit-checked: 6/6 cases incl. their exact repro, multi-root
  prefixes intact).

Versions: manifest 3.7.2 / FS_VERSION 3.7.2-EXT / client 3.7.2-inj /
skill v3.7.2-EXT (both variants).

## 3.7.1 — 2026-10-24 (extension 3.7.1: tester retest round)

Tester retest of 3.7.0 (in-place update over 3.6.0 AND 3.3.1, Chrome
118 load check, dual-origin site switching) — "go for the Web Store
once the batch-card fix is in". All six requests:

1. Oversized batches (>50) raise NO approval card — the 400 lands
   before the user is asked (confirmRequiredFor returns null; unit-
   checked: 55-path delete and 51-move batch produce no card, normal
   batches still do).
2. The pasted fallback block is now in sync with ofb-client.py:
   read_binary auto-ranges on 413, BridgeError_with_info (.info /
   .status) with e.info["results"] documented in the errors rule,
   and an ofb_init() helper — a model that falls back from the
   one-liner can call it instead of hitting NameError.
3. /move creates destination parent folders only AFTER approval (the
   timed-out card no longer leaves K_moved/ behind; read-walk first,
   create-walk after the gate, dest-free re-checked post-create).
4. The relay-level rate limit answers 429 with retry_after_s (true
   seconds-to-window-end), rate_limited and a /search hint — no more
   HTTP 0 "rate limit". Same for the in-flight cap (retry_after_s 5).
5. The Security card ALWAYS shows injection status now — active, or
   "one-line bootstrap: OFF — click Edit → Save once to enable it"
   (previously silent after updates).
6. Skill cleanups: version header 3.7.1, `import micropip` before
   use in the Office recipe, the outdated "hosts show only the LAST
   stdout line" section rewritten, the image_b64 recipe guards
   against SVG data-URLs, and ONE placeholder name everywhere
   (__ORG_BRIDGE_TOKEN__; setup_owui.py + all four legacy variants
   updated).

Extension versions: manifest/FS_VERSION 3.7.1, client 3.7.1-inj.
Release-notes items (from their compatibility checks): after ANY
update, click "Set site" (or Edit → Save) once to re-grant the
optional host permission; trash older than 30 days from before the
update is swept on the first request afterwards.

## 3.7.0 — 2026-10-23 (extension 3.7.0: tester round — 6 blockers fixed)

External agent review + overnight browser test of 3.6.0 (OWUI 0.10.x
fork + stock 0.12.2, 40-case suite) — "release after fixes". All six
blockers fixed, plus should-fixes:

1. TOKEN-skill one-liner quoted the placeholder wrong (NameError that
   PRINTED the token) — now `ofb_set_token("__ORG_BRIDGE_TOKEN__")`.
   Fast-path section moved FIRST ("First, try the fast path") so
   models stop pasting the full 7.7 K block unasked.
2. "Use this site" (recently-blocked row) now goes through the same
   permission-request + registration sync as "Set site";
   permissions.onRemoved + runtime.onStartup re-sync; injectSync
   never registers beyond granted permissions.
3. Credential filter v3: credential word in ANY stem segment of a
   config/text/binary file refuses (client_secret_*.json,
   msal_token_cache.json, api_token_list.txt); Office/media served
   unless an exact known secret name (Q3_token_usage.xlsx served,
   Mobile-Wallet.xlsx served); added client_secret/token_cache
   patterns; dropped "wallet".
4. /list defaults to depth=1 EVERYWHERE (skill always said
   non-recursive); read_binary auto-loops ranges on 413; /read raw=1
   gained offset/length paging with a correct continuation hint.
5. Batches >50 now 400 up front (was: silent slice → ok:true with 5
   left behind); BridgeError gains .info/.status so 207 bodies are
   never truncated away.
6. Options Security card warns in plain words that without a token,
   any model-rendered HTML on the allowed site (artifact panels) can
   read the shared folder.

Should-fixes: approval cards have per-op titles (Move/Bulk
delete/Mkdir…) and batch cards list up to 15 names + "and N more";
/move cards come AFTER 404/409 pre-checks (batches pre-validate all
sources+destinations before asking); /find wildcards are substring
(not anchored), mtime in seconds; /stat echoes the decoded path;
/mkdir 409s when a file squats the name.

## 3.6.0 — 2026-10-23 (extension 3.6.0: pilot round 2 + injection)

Release line merging `fix/pilot-feedback-3.4` (3.4.0 → 3.5.0) and
`feat/runtime-injection` into one build for external testing.
Versions bumped: manifest 3.6.0, FS_VERSION 3.6.0-EXT, injected
client 3.6.0-inj. Skill fast-path text unchanged from the
feat/runtime-injection entry below.

## feat/runtime-injection — 2026-10-23 (with extension 3.5.0 + injection)

- **One-line bootstrap fast path.** When the extension's 🔒 Security
  card reports "client injection active", the first cell of a chat is
  `import js; exec(js.OFB_CLIENT_PY); await ofb_init()` (token variant
  adds `ofb_set_token(…)` before `ofb_init`). The extension registers
  a MAIN-world content script at runtime for exactly the allowed
  OWUI origin; the injected client is identical to the pasted
  bootstrap helpers. Kills the 107-of-149 bootstrap-trimming failure
  mode AND the stdout wipe (pre-await prints survive bridge calls).
- **Fallback unchanged:** worker-executor hosts (Pyodide persistence
  on) and declined permissions keep the full pasted block — a missing
  `OFB_CLIENT_PY` is a silent fallback, never an error to report.

## 3.5.0-EXT — 2026-10-23 (with extension 3.5.0)

Pilot round 2 (a scripted 38-test run against ext 3.3.1, 2026-10-22,
plus the 4-week trial write-ups): reading and Q&A were correct in every
test; the remaining failures were file mechanics. New rules: find a
file before using it (`/find`, never guess a path, `truncated` never
means "not there"); "change this file" writes the SAME path (edits
saved as `_v2` copies confused users); destructive steps run one at a
time with batch endpoints for multi-file work; never probe packages
with `__import__`; never suggest routing around safety filters.
Documented `/move` + `/mkdir` + batch bodies, the corrected
timed-out-approval wording (the card self-closes; retry raises a new
one), `/list name=` filter, 2 MB raw read pages, `/image_b64
format=png`, and image display via the host's `data:image/png` line.

## 3.4.0-EXT — 2026-10-20 (with extension 3.4.0)

Pilot-feedback release: everything below fixes something that failed in
a 4-week, 7-user, ~100-chat corporate trial on extension 3.3.1 with
skill 3.3.3/3.3.4-EXT (Windows network shares, OneDrive, Swedish folder
names). The trial company maintained a derived skill (3.3.7-EXT) with
bootstrap-level fixes, tested in Pyodide 0.28 against a mock relay;
their findings and tested patterns are folded back in here.

Bootstrap (the biggest win — models dropped parts of the 150-line
block in 107/149 copies, and both error shapes caused 86×
`KeyError: 'body'` + 31× `KeyError: 'bodyB64'`):
- EVERY helper in the one block: `read_binary`, `read_binary_range`,
  `read_text`, `write_text`, `write_binary`, `install_bridge_wheels`,
  `ofb_fetch_b64`, `bridge_path`, `out`.
- Parameters are URL-encoded for the caller (`quote(v, safe='/')`) —
  raw å/ä/ö, spaces and apostrophes stopped working mid-2026.
- One `_check()` handles BOTH failure shapes (relay/SW failures carry
  `error` + a JSON body; adapter failures carry `status` + `body`) and
  raises `BridgeError` with the extension's own message.
- Request timeout 45 s (hosts kill cells at 60 s and reset the sandbox —
  the old 60/120 s timeouts outlived their own cell; 27 cells died).
- `bridge_path(user_path)` maps pasted Windows paths (`N:\…\<shared>\…`)
  to bridge paths, adding the root id when several folders are shared.
- `out(obj, limit=4000)` print cap; first cell prints ROOTS ONLY
  (a recursive root /list returned ~50 000 chars or timed out, 25×).
- Rules block up front (7 rules, each tied to an observed failure),
  including "NameError on a helper = sandbox was reset, run the block
  again".

Docs/recipes:
- Image display via the host's `data:image/png;base64,` upload line
  (never echo base64 data-URLs — cost 15–20 K output tokens per chart
  and corrupted images).
- Office: try `import docx/pptx/openpyxl` FIRST (hosts 0.11.4+/0.12.0+
  install them on import); host-version table; big-workbook read_only
  pattern; csv `;`+`utf-8-sig` for Swedish Excel; olefile for
  Outlook `.msg`.
- PDF: full `/pdf_op` body shapes; `/pdf_text?mode=images`; the fixed
  fpdf2 recipe (ssl first, FPDF not FPdf, DejaVu fonts, `new_x=LMARGIN`
  layout helpers, page-1 preview); "adding to a PDF" = build pages +
  merge.
- Reads you parse go through `read_text` (clean bytes) — `/read`'s
  numbered lines broke CSV/JSON parsing; `raw=1` documented.
- Reply in the language of the user's latest message (Swedish example
  phrases previously dragged sessions into Swedish).
- Skill shrunk and re-ordered: rules first, prose cut (~24 K chars).

Requires extension ≥ 3.4.0.

## 3.3.3-EXT — 2026-09-19 (with extension 3.3.2)

New `/mkdir` endpoint (extension 3.3.2): the model can now CREATE
folders on the user's machine — until now folders only appeared
implicitly when a file was written inside one, and the skill could
only warn that sandbox os.makedirs "creates NOTHING on the user's
computer". `make_folder(path)` helper added next to write_text/
write_binary (nested paths create parents, mkdir -p style;
re-creating an existing folder is a no-op that reports existed:true;
a file sitting on the path is a clean 409); listed in the method
cheat's POST set; the sandbox section now points folder asks at it
(the response's `created` is the proof; empty folders are visible to
/list and /directory_tree; 404 on /mkdir = extension older than
3.3.2, tell the user to update). Creation never triggers the
confirmation popup (non-destructive, same rule as new-file writes).

## 2.11.3 — 2026-09-12

App-line port of the EXT 3.3.2 fix (the live failure where a trivial
"create a file with any text" ask never touched the bridge and the
model answered with a `/mnt/uploads` sandbox path — the file never
reached the user's folder): the DESCRIPTION (tool-selection trigger)
now names trivial-create asks and states the sandbox filesystem is a
throwaway VM files never leave; the standard variants gain a first
section "The sandbox is NOT the user's computer" (open()/os. writes
create nothing for the user; the write response's `written` is the
proof; then show its `links`). The STRICT variants already taught
this (Rules 1–2) and get the description + version bump only. Bridge
app untouched (≥ 2.11 floor unchanged).

## 3.3.2-EXT — 2026-09-12

Root-cause fix for the /mnt/uploads answers (3.3.1's teaching wasn't
enough): DB forensics on Dandan's test2/test3 chats showed the model
NEVER called the bridge — for a trivial "create a file with any text"
ask it wrote plain Python into the Pyodide sandbox, so the file never
reached his folder and its "path" answer quoted the throwaway VM.
Two-level fix: (1) the DESCRIPTION now names trivial-create asks
explicitly and states the sandbox (/mnt/uploads) is a throwaway VM
files never leave — this is the tool-selection layer; (2) a new
first-body section "The sandbox is NOT the user's computer" makes the
same contract unmissable (open()/os. writes create nothing for the
user; the write response's `written` is the proof; "if a file matters
enough to mention, it matters enough to bridge-write"). Extension
untouched (3.3.0, floor ≥ 3.3.0).

## 3.3.1-EXT — 2026-09-12

Path-communication rule (from Dandan's live test: asked "what is the
path to the file" after creating test2.md, the model answered
`/mnt/uploads/test2.md` — a throwaway Pyodide-sandbox location the
user cannot see). The path bullet now teaches: user-facing file names
are ALWAYS `folder/relative/path` in a code span (folder display name
from /health's `root` + the write response's `written`/`path` minus
the leading `/`, e.g. `test-folder/notes/report.md`), and NEVER
sandbox paths — `/mnt/uploads/…`, `os.getcwd()`, any Pyodide
filesystem path; quoting one means you're describing the wrong file,
go back to the bridge response. Extension untouched (stays 3.3.0,
floor ≥ 3.3.0).

## 3.3.0-EXT — 2026-09-12 (with extension 3.3.0)

**Outcome links REMOVED from extension mode** (Dandan's call after
living with 3.2.0/3.2.1): a browser extension cannot open files or the
OS file manager, and the link-page experience (path + copy + save-a-
copy, even with user-declared absolute paths) wasn't worth it. The
replacement rule is simpler and honest: after any successful
write/create/edit/restore, the answer NAMES the file's path as a code
span (the response's `written`, no leading `/`) — an answer without
the path is incomplete. Extension side: /link answers a self-
explaining 501 (kept as a route so strays don't hit "unknown
endpoint"), /click/* 404s with the same message, the ⏳ Link-lifetime
settings card is gone, open.html/fs-links.js deleted, open.html
removed from web_accessible_resources, /state no longer reports
link_ttl. The 3.2.1 folder-Location setting went with it (nothing
consumed os_path anymore). Floor: extension ≥ 3.3.0.

## 3.2.0-EXT — 2026-09-12 (with extension 3.2.0)

Three user-visible upgrades, floor moves to **extension ≥ 3.2.0**:

- **Outcome links are real clickable links now, and every write answer
  shows one.** Live-render check first: the OWUI chat renderer keeps
  `chrome-extension://` hrefs (DOMPurify only guards SVG/footnote/
  preview paths) — so `open.html` became web-accessible and /link now
  returns ABSOLUTE `chrome.runtime.getURL` links. Write/create/edit/
  restore responses embed a `links` object (the app's `_attach_links`
  port — "models echo response fields but skip optional extra calls"),
  and the skill mandates showing `[📄 name](open_url)` beside every
  created/updated file. Root cause of the "Created notes3.md …
  Location: …" answer with no link.
- **/search at desktop parity**: `context` lines per match (default 1,
  max 5), `scanned_files` in the response, comma-separated `exclude`,
  glob matched against the full relative path (`*` crosses `/`), and
  the app's `matches[{path, line, context}]` response shape.
- **xlsx→csv and docx→html** land as tested Pyodide recipes (§Office
  files) — the two /convert pairs a browser CAN do (openpyxl +
  stdlib csv; python-docx semantic HTML extract). /convert's 501 hint
  now names them. csv_head/csv_stats also moved to the GET-side moved
  set: a GET answers the moved 501 directly instead of a misleading
  405 "POST-only" (fixes the TODO §6b item; skill 3.1.1's doc fix
  stands).

Ext 3.1.1 → 3.2.0 (manifest + FS_VERSION); CWS zip rebuilt as
open-file-bridge-extension-3.2.0.zip, 3.1.1 zip deleted. Mac suites
green (sec_test 14/14, worker_transport 9/9); recipes validated with
the exact bundled wheels; /search e2e joins the standing Linux re-run.

## 3.1.1-EXT — 2026-09-12

Doc fix from the desktop-vs-extension parity audit: `/csv_head` and
`/csv_stats` were listed under "same request/response shapes as the
app" — they are NOT. The extension routes both into the moved-endpoints
501 (they parse nothing in the pipe; a GET even answers a misleading
405 "POST-only" first). The skill now names them moved and teaches the
honest path, which needs no wheels at all: CSV is plain text — `/read`
the file and parse with the stdlib `csv` module. Extension untouched
(floor stays ≥ 3.1.0); the adapter's GET-405 polish is filed in
TODO §6b.

## 3.1.0-EXT — 2026-09-11 (release)

First published line: everything unified at **3.1.0** — the extension
(manifest + /health + /version) and both skill variants. The skill's
dependency is now "extension ≥ **3.1.0**" (header note + the one-way
floor on the first /health). All pre-release version archaeology is
removed from the skill bodies ("gate 403s exist only on ≥ 3.0.18",
"older extension builds bundle only 8 languages", the 3.0.1 floor) —
no build older than 3.1.0 was ever published, so no reader can hold
one.

## 3.0.29-EXT — 2026-09-11

App-parity version floor: the EXT variants now carry the same
"Requires bridge ≥ X" contract as the application skills — a header
note (**extension ≥ 3.0.1**, the worker transport; newer is always
fine, the pipe is backward-compatible) plus the one-way-floor rule on
the first `/health`: older than 3.0.1 → tell the user once to update
the extension, then continue with what works; never warn about newer;
much-newer → hint at re-copying the skill. The 3.0.25 paste-ready scrub
had collapsed the old "≥ 3.0.1" prose into a vague "any 3.0.x" — this
restores the contract explicitly. Sender-gate 403s are noted as
≥ 3.0.18 behavior (older builds simply serve without the gate).

## 3.0.28-EXT — 2026-09-11

**Cross-worker request collision fixed** (live incident: with two OWUI
chats open, "list my files" burned executions and failed in one tab
while an identical tab worked). "ofb-pipe" is a broadcast
BroadcastChannel: two pyodide workers (two tabs) both count request ids
from 0, so the OTHER worker's REQUEST — same id, `ofb:true` — resolved
this worker's pending future, and `ofb_fetch` "returned" the request
itself (upstream `KeyError: 'status'`). The bootstrap now stamps every
id with the session's `_wid` prefix (ids globally unique) and its
message listener only lets RESPONSES (messages with `ok`, never
`method`) resolve futures. Regression-proven both ways: the old
bootstrap under a two-worker overlap reproduces the exact steal; the
fixed one passes 9/9 including the new two-worker test.

## 3.0.27-EXT — 2026-09-11

Token-variant hardening after Dandan's "5 executions, no answer" run:
the publish flow (replace `__BRIDGE_TOKEN__`) was verified CORRECT —
his exact staged bootstrap + token passes a real-browser e2e through
the worker transport. The failure class is environmental (token
mismatch in the extension's settings, a stale relay from before an
extension reload that silently DROPS the token field, or a model
hand-writing its own pipe code). All three now self-explain: a
warning line above the bootstrap ("run EXACTLY as written — hand-written
copies fail the sender gate with 403 token_required; refresh the page
after an extension update"), and the 403 `token_required` hint (ext
3.0.22) names the stale-relay/refresh-page remedy.

## 3.0.26-EXT — 2026-09-11

The EXT variants' description now matches the application skills verbatim
(concrete trigger surface — "Read, create, edit, search, convert, and
organize documents and other files … Word, Excel, PowerPoint, PDF,
image, archive, email, text, or code files. MUST-CALL before acting…"),
with "through the Open File Bridge extension" as the only adaptation.
Both variants share the same description, exactly as all four app
variants do — which variant you publish is decided by the picker note
in the body, not the description.

## 3.0.25-EXT — 2026-09-11

Paste-ready rewrite + TWO variants. The extension skill files are now
directly copy-pasteable into OWUI (Workspace → Skills): a short variant
picker at the top replaces the old developer-facing publishing notes,
and all repo archaeology (setup-script notes, version-history asides)
is gone — only model-operational content remains. NEW
`SKILL-EXT-TOKEN.md` mirrors the app's token-variant pattern: publish
it when the extension's 🔒 Security card has a bridge token set — the
bootstrap ships with `_TOKEN` pre-filled (`__BRIDGE_TOKEN__`
placeholder, filled at publish time), zero chat friction; publish the
no-token `SKILL-EXT.md` otherwise (it still self-heals via
`ofb_set_token` if a token appears later). Same release also renames
the security mode to single-site semantics (`site+token` / `site` /
`token` / UNLOCKED) matching extension 3.0.20, which locks the bridge
to exactly ONE site.
## 2.11.2 — 2026-09-06

Endpoint-table audit against the bridge source (every do_GET/do_POST
route) plus live wrong-method probes. Real gaps fixed — the standard
table now teaches `/trash/list` and `/trash/restore` (they existed only
in workflow prose), `/delete` (the ONLY way to delete: a trash-move;
the HTTP `DELETE` verb is not part of this API and answers 501), and
`/write_many` (1–50 batch text writes, snapshot-first, per-item
results). The strict variants gained `/delete` in Rule 6 + Recipe B
(`/write_many` deliberately left out there: weak models + 50-item
batches is the accident class the fixed recipes exist to avoid — loop
`/write` instead). The Method rules note is now two-directional: the
bare 404 `unknown endpoint` also fires when POSTing to a GET endpoint,
so it ALWAYS means wrong method, never a missing endpoint; and the note
states the API speaks GET and POST only. Also removed an invented
`/xlsx_read?header_row=1` param (real params: sheet/range/max_rows;
unknown query keys are silently ignored, so it misled rather than
errored). Internal routes (`/state`, `/guide`, `/version`, `/api/*`)
stay deliberately untaught — `/health` carries everything a model
needs — and trash purge remains a settings-page action (403 by design).
No API changes — minimum bridge stays 2.11.

## 2.11.1 — 2026-09-06

Method-explicitness fix from a real chat: asked how many versions a
file had, the model hand-rolled a GET helper (plain `pyfetch` defaults
to GET) against the POST-only `/versions/list` and `/trash/list`, read
the bare 404 `unknown endpoint`, and told the user the bridge doesn't
support them. The API table already said POST, but the Method column
alone didn't stop a model that wrote its own fetch helper instead of
using `bridge_post`. All four variants now teach the method as part of
the contract: a P0 note under the API table (GET = query params, POST
= JSON body via `bridge_post`; 404 `unknown endpoint` on a POST
endpoint means WRONG METHOD — retry once with `bridge_post`, never
report the bridge as lacking an endpoint from the table), the same
rule in the JSON-errors guidance, POST markers on the recovery
endpoints in the write-safety rules, and (strict pair) a Rule 10
mapping for that 404. No API or compatibility changes — minimum
bridge stays 2.11.

## 2.11 — 2026-09-06

The chat-side approval round trip is REMOVED. Real usage showed models losing
the pending approval between turns ("approval window wasn't preserved") or
regenerating the payload after approval (burning it as `payload_changed`) —
the flow caused more failures than it prevented. Writes now execute
immediately; safety is enforced by the BRIDGE, not chat choreography: every
write to an existing file snapshots the prior version first
(`/versions/list`, `/versions/restore`), deletions are trash-moves
(`/trash/list`, `/trash/restore`), and the write-rate breaker still applies.
The skill no longer defines `PENDING_BRIDGE_WRITE` or `bridge_commit_approved`
and never asks the user to approve a write mid-flow. Also: `/pdf_from_text`
and `/xlsx_append` now work on every install — the bridge auto-loads fpdf2
and openpyxl from its bundled wheels when the host Python lacks them (PDF
creation previously 501'd with "needs the fpdf2 add-on" on stock installs).
Minimum compatible bridge: **2.11** (bridge and skill change together here —
older bridges still 409).

## 2.10.1 — 2026-09-05

Approval retries now preserve and resend the exact original payload through a
persistent Pyodide helper. A 409 hard-stops the current execution, strips the
internal confirmation value from visible errors, and requires a later explicit
user turn before the single pending request can be committed. The skill now
forbids rebuilding binary payloads, token-free retries after approval, and
issuing plus consuming a fresh approval in one execution. The strict Word
recipe also uses sorted OOXML parts and fixed ZIP timestamps so identical
documents produce identical bytes. Bridge errors now distinguish `required`,
`expired`, `invalid`, and `payload_changed` for reliable user-facing wording.
The discovery description now leads with the skill's purpose and supported
local-file requests while retaining the mandatory bridge-only safety invariant
that prevents sandbox-only writes. Standard, strict, token, and no-token
variants share the exact published description.

## 2.10 — 2026-09-05

Creating a new file no longer asks for approval. Approval is limited to overwrites, deletes, restores, and destructive bulk operations; its internal value remains single-use, is bound to the exact request payload, and is valid for about 10 minutes. If approval expires or the action changes, the skill explains the situation in plain language and asks the user to review and approve again without exposing implementation details. Overwrites continue to snapshot the previous version automatically. The strict Word recipe now creates a standards-based OOXML package in browser memory with Python's standard library and writes it through `/write_b64`, avoiding the unavailable Pyodide `lxml` dependency. Standard and strict variant headings advance together to 2.10; the minimum compatible bridge remains 2.5.

## 2.9 — 2026-08-31

Outcome-link lifetime is now configurable per bridge (settings page →
"Link lifetime"; default raised from 1 hour to 7 days). Skill wording
updated everywhere it claimed "~1 h": `/link` API-table row, the
re-minting section, and the outcome-links checklist. No new endpoints —
`SKILL_MIN` stays 2.5. The expired-link page on the app now shows the
bridge's actual configured lifetime and points the user to the settings
page.

**Token clarity — the skill is now FOUR variants** (standard/strict ×
no-token/token): each variant states up front whether it talks to the
bridge with or without a token and carries exactly ONE
`BRIDGE_HEADERS` definition. The no-token variants gained a code-first
**401-recovery block** (on 401: ask the user for their token once in
chat, apply, retry once) — weak models no longer stall on token-mode
bridges. The token variants (`SKILL-TOKEN.md` / `SKILL-STRICT-TOKEN.md`)
embed the org token at publish time (`__ORG_TOKEN__` replaced by
`setup_owui.py --bridge-token`; publishing a token variant without a
token is refused). README/admin-guide/user-guide realigned to the
variant names.

## 2.8.1 — 2026-08-30

Versioning policy change (no functional skill changes): skill and app
versions are now DECOUPLED. The skill states a one-way minimum bridge
version ("Requires bridge ≥ 2.5" at the top; bootstrap warns only when
the bridge is OLDER — newer bridges never warn). `/version` on the app
now reports `skill_min` instead of the old self-comparing
`skill`/`skill_expected` pair. App patches (2.8.1, 2.8.2…) no longer
touch the skill.

## 2.8 — 2026-08-30

Data analysis on local tabular files (pandas / matplotlib).

- New "Data analysis" section: `micropip.install(["pandas", "matplotlib"])`
  resolves against the Pyodide distribution OWUI itself bundles (numpy and
  other deps come automatically). CSV via `/read` + `pd.read_csv`, Excel
  grids via `/xlsx_read`; charts saved with `bridge_write_bytes` and shown
  in chat via `/image_b64`.
- Compiled (wasm32) packages deliberately NOT added to the bridge's
  `/wheels` — they must match the running Pyodide's Python/ABI exactly, so
  the bridge serves pure-Python office packages only. Skill text now says
  this explicitly (a wrong-ABI wheel fails with a confusing
  ModuleNotFoundError, not a clear version error).
- Offline fallback note: stdlib `csv` + `statistics` for simple
  aggregations when micropip cannot reach a package index.

## 2.7 — 2026-08-29 (staged with bridge 2.7)

Outcome links: files the assistant creates or changes become clickable
in the chat answer.

- Every successful write response now carries `links.open_url` +
  `links.reveal_url` — render
  `**name** · [📄 Open](open_url) · [📂 Show in folder](reveal_url)`
  beside the file name (folders: Show in folder only). No extra call:
  real-chat testing showed models echo response fields but skip
  optional extra calls. The user's click opens the file with its
  default app, or reveals it in Finder/Explorer/Files — the bridge
  serves a small confirmation page with the native wording.
  `POST /link` remains for re-minting an expired link (~1 h TTL).
- Scope rule: outcomes only. Passing mentions (listings, citations)
  stay plain code spans — link spam was the explicit design concern.
- Labels are always OS-neutral; the page names the real file manager.
- Links are multi-use, expire after ~1 h; expired click → friendly
  page, just re-mint. Never fetch a /click URL from code — it is for
  the user's browser (cross-site/scripted triggers are refused).
- Bridges older than 2.7: `/link` 404s → keep the plain code span,
  at most one attempt.
- Personal tokens: if no org-token block was injected and the user tells
  you their bridge token in chat, add it to `BRIDGE_HEADERS` for the
  session (never echo it back). Makes per-user private tokens usable
  with the public skill (pair with the bridge's Generate button).

## 2.4 — 2026-08-29 (staged with bridge 2.4)

Cut from a real trace: "list files" cost 4 code executions (version
check, health check, a tokenless GET that failed opaquely, and a blind
retry). Now two calls — `/health` then `/list`.

- `bridge_get` now sends `BRIDGE_HEADERS` (the 2.3 example omitted them
  on GETs — the direct cause of tokenless calls failing with an opaque
  CORS AbortError).
- The separate `/version` preflight step is gone: `/health` already
  returns `version`; the skill says so and tells models to check it
  there once per session.
- Injected org-token block (setup_owui.py --bridge-token) now includes
  Content-Type and says "use verbatim, do not redefine".
- New rule: non-200 responses are JSON with `error` (+`hint`) — read
  and adjust (e.g. 401 → add token header, retry once); never
  blind-retry.
- Bridge side of 2.4: null-origin (sandboxed Pyodide) 401s are now
  CORS-readable so a missing token is a self-explanatory error instead
  of `AbortError: Failed to fetch`.

(`skill/open-file-bridge/SKILL.md`) that admins should announce when
they re-run `scripts/setup_owui.py`. Bridge-side changes without a
skill-visible surface stay in ROADMAP/DEVNOTES.

## 2.3.1 — 2026-08-28

- **Skill description unified across variants (weak-model fix,
  validated both ways)**: models are only guaranteed to see
  name+description — opening the skill body is optional. The new
  shared description front-loads the failure mode ("MUST-CALL before
  ANY file task… files written with open()/os are LOST and
  INVISIBLE; claiming success without a bridge response is a
  failure") instead of listing features. Chat-verified on glm-4.5-air
  (strict skill): old description → ignored the skill, fabricated
  success in /mnt/uploads/, zero bridge requests; new description →
  called the skill, ran the Bootstrap, completed /list → /read →
  /write with the file landing on disk. Re-verified on glm-5.3
  (standard skill): no regression for strong models (clean bridge
  flow, file on disk). Applied to both SKILL.md and SKILL-STRICT.md
  frontmatter + setup_owui.py (single UNIFIED_DESC constant — was
  three diverging inline strings); setup rerun verified idempotent
  (live descriptions survive).

## 2.3 — 2026-08-28 (staged with bridge 2.3)

New endpoints the skill can teach:
- **/convert** — LibreOffice headless format conversion: legacy
  .doc/.xls/.ppt → modern formats, office → PDF, xlsx → csv,
  docx → png/html. Requires LibreOffice on the user machine (bridge
  answers 501 with an install hint when absent).
- **/pdf_from_text** — create PDFs natively on the bridge (fpdf2):
  title/h1/h2/body/pagebreak blocks. No Pyodide shim needed.
- **/docx_write** — create Word documents from structured sections
  (headings, paragraphs, lists, numbered lists, page breaks).
- **/xlsx_append** — create-or-append Excel rows, with header on
  create and per-sheet targeting.
- **/docx_mailmerge** — one document per row from a template +
  xlsx/csv/inline rows; output-name patterns (`merged/{{client}}.docx`)
  or a .zip bundle.
- **/eml_read** — read .eml emails: headers, text body (html stripped),
  attachment metadata only.

Operational:
- **Skill variants**: the repo now ships a second skill body,
  SKILL-STRICT.md — 10 hard rules + fixed recipes + bridge-only
  writes + verify-after-write for weaker models (born from smoke
  tests: weak models wrote into the Pyodide sandbox and reported
  success). `setup_owui.py --variant strict` (strict-only org) or
  `--variant-strict-model <id>` (both skills + a second preset on
  the weak model). Standard SKILL.md unchanged.
- Skill now ships as a folder (`skill/open-file-bridge/`) with
  SKILL.md + CHANGELOG.md; `setup_owui.py` reads SKILL.md from there.
- `setup_owui.py` on update shows a unified diff preview of skill-body
  changes and asks before overwriting (`--yes` to skip).
- Version-sync: bridge `/version` expects skill 2.3.

## 2.2 — 2026-08-28

- **/pdf_op** (split/merge/rotate), **/reveal** (open in Explorer/
  Finder; consent-gated in the bridge), **/image_info** (dimensions,
  format, EXIF orientation awareness) added to the API table.
- Guidance: template fills (docx_merge/pptx_from_template), vision
  routing (image_info → OCR decision), PDF modes text|images.
- Security notes updated: two-tier model (origin lock / org token),
  UNLOCKED 503 gate, sensitive-name floor, snapshots + confirmations.

## 2.1 — 2026-08-28

- **/version** handshake at session start; skill tells the user to
  re-run the installer on version mismatch.
- **/zip, /unzip, /directory_tree** documented; mass-edit rule (list
  plan first when >5 files).
- Write-rate circuit-breaker (429) — skill relays "ask the user".

## 2.0 — 2026-08-27

- v2 security model: per-process state dir, origin lock, optional
  org token, audit log, UNLOCKED refuse-to-serve gate.
- API table rewritten for read-safety endpoints: /read windowing,
  /peek, binary whitelist, 409 confirmation flow.

## 1.x — 2026-08-2x

- Initial skill: file reads/writes via Pyodide pyfetch, office reads
  bridge-side, OCR (tesseract, swe+eng combo), /search, /edit,
  csv/html helpers.

## 2.5 — 2026-08-29 (staged with bridge 2.5)

- `/image_b64?path=&max_bytes=` — image as a data URL, size-capped
  (default 4 MB), auto-downscaled by the bridge when pymupdf is
  installed. New "Images" section: fetch the data URL and echo it as
  markdown in the reply to SHOW the user (OWUI's own matplotlib
  convention). Honest note added: code output reaches the model as text,
  so a vision model literally seeing a local image still requires the
  user attaching it to their message.
- OCR languages: bridge now merges a user drop-in dir
  (state-dir/tessdata) over the bundled set — extra languages without
  rebuilding the app. Picker shows the drop-in path.
- Picker: token field shows •••• when a token is configured.

## 2.6 — 2026-08-29 (staged with bridge 2.6)

Scope control made real for users and respected by the model.

- OS junk floor: `.DS_Store`, `._*`, `Thumbs.db`, `desktop.ini` are always
  hidden at any depth — never listed, zipped, extracted, read or written —
  with zero configuration. Bare ignore names (`.git/`, `secrets/`) now
  match at any depth, true gitignore semantics.
- New "Ignore patterns" editor in the Open File Bridge settings page: global
  gitignore-style patterns (`*.zip`, `.secrets`, …) saved without restart;
  the "What the AI can see" preview refreshes seconds later. Ignored means
  invisible AND unwritable.
- When a read 404s or a write is refused with `excluded by ignore
  settings`, tell the user — patterns are editable in the bridge settings
  page. Never retry or route around it.
- Settings page is branded "Open File Bridge" (title, header, macOS Dock
  display name) with the real app icon as favicon + header logo.

# Research — using a skill's bundled binary files (templates, logos) from the code sandbox

Question (2026-12-10): Open WebUI 0.13.5 skills can carry more than
`SKILL.md` — images, logos, `.pptx`/`.docx`/`.xlsx` templates. Can the
Open File Bridge use them, e.g. a PPT skill whose template and logo are
used whenever a new deck is created? If not today: is it a skill-text
change, a new bridge function, or an Open WebUI change?

Everything below was exercised on a real Open WebUI 0.13.5 container
(stock image `ghcr.io/open-webui/open-webui:v0.13.5`, PostgreSQL as the
main DB) with real chats (glm-5.3-flash) and the real extension loaded
in Chromium. Evidence logs and the two generated decks are archived next
to the study note in the Obsidian vault
(`DNotes/chopper/2026-12-10 OWUI skill files — binary templates in the
code sandbox.md`, folder `owui-skill-files-artifacts/`); the scratch
directory on dpc is ephemeral and the test environment was torn down
after the study.

## 1. How Open WebUI 0.13.5 stores and exposes skill files

Source: tag `v0.13.5`, `backend/open_webui/utils/skill_files.py`,
`routers/skills.py`, `models/skills.py`, `tools/builtin.py`,
`src/routes/+layout.svelte`, `src/lib/pyodide/*`.

- Files are stored **in the main database**, not on disk and not in the
  Storage provider: `skill.data` = `{files: [{path, content, encoding}]}`
  with binaries as base64, plus a **full copy of every version** in
  `skill_history.snapshot`. With PostgreSQL that means every save of a
  skill with a 500 KB template writes another ~670 KB (base64) row.
  S3/MinIO storage providers only apply to chat uploads. Limits: 10 MiB
  per file, 50 MiB per skill, 1000 files.
- REST: `GET /api/v1/skills/id/{id}/files?version_id=` (manifest) and
  `GET /api/v1/skills/id/{id}/files/content?path=&version_id=` (bytes).
  Auth = owner, read access grant, or admin — by Bearer token **or the
  httpOnly `token` cookie** (default `SameSite=Lax`).
- Model tools: `view_skill` (SKILL.md + file list), `read_skill_file`
  (text files, paged; for base64 files it returns metadata only —
  **no bytes**), `grep_skill_files` (text only).
- Code interpreter: the backend emits `execute:python` to the browser;
  the frontend fetches the chat's files with the Bearer token and posts
  them to Pyodide as `/mnt/uploads/<name>`. Skill files are never
  included. Two executors exist:
  - default: `sandbox="allow-scripts"` srcdoc **iframe** — opaque
    origin, no cookies, so any API fetch from Python answers 401;
  - `ENABLE_PYODIDE_FILE_PERSISTENCE=true` (env only): a same-origin
    module **worker** — `pyfetch("/api/...")` carries the session
    cookie.

## 2. Verdicts

| # | Setup | Result |
|---|---|---|
| E0 | stock, iframe executor, neutral skill text | **Not possible for binaries.** Text assets read fine via `read_skill_file`. `template.pptx`/`logo.png` → metadata only; `grep_skill_files` → "File is not a text file"; no skill files anywhere in the sandbox; the model refused to fabricate and asked the user to attach the files. |
| E1a | stock, `pyfetch` from the sandbox iframe | HTTP **401** for relative, absolute and `credentials="include"` requests (cookie is `SameSite=Lax`, origin is opaque). |
| E1b | stock, worker executor, `pyfetch` | **200** — manifest, logo (6,167 B, sha256 identical to the upload) and template (35,516 B, identical) readable; python-pptx opens it. |
| E1c | stock, worker executor, **skill text only** | **Works end to end**: the skill ships a `skill_file()` pyfetch helper; the model fetched every asset (all 200 in the page network log), built a 4-slide deck from the real template, logo verified identical. |
| E3 | stock + custom Tool `stage_skill_files` (no rebuild) | **Works end to end**: the model called the tool unprompted after `view_skill`; files appeared at `/mnt/skills/<id>/…`; deck built from the template. |
| E2 | stock + extension 3.8.0 `/skill_file` (this branch) | Suite `tests/stage3/skill_file_test.py` **PASS (22 checks)** through the real pipe on the real Open WebUI page, including the injected client *inside Open WebUI's own sandbox iframe* (sha256-identical bytes), 404/400/405 negatives, other-origin 403, audit rows, signed-out 401. A full chat that also writes the deck to the user's folder was **not** run. |
| E4 | Open WebUI source patch (this branch, `docs/owui-0.13.5-skill-files.patch`) | **Works end to end** (iframe executor, default config, neutral skill text, no tool): files staged at `/mnt/skills/<id>/…` before the first `execute_code`; deck pulled out of the sandbox and verified locally with python-pptx — 4 slides on the template's layouts, embedded logo byte-identical to the skill asset. |

Not tested: `SameSite=None` cookie deployments (would let the iframe
executor fetch with cookies; not recommended as a fix), Open WebUI's
jupyter code-interpreter engine, machine skills.

## 3. The options

### A. Skill text only — works when the sandbox is a same-origin worker
Requires `ENABLE_PYODIDE_FILE_PERSISTENCE=true` (off by default, env
only). The skill carries a ~15-line helper:

```python
from pyodide.http import pyfetch
async def skill_file(skill_id, path, version_id=None):
    if version_id is None:
        r = await pyfetch(f"/api/v1/skills/id/{skill_id}/files"); r.raise_for_status()
        version_id = (await r.json())["version_id"]
    r = await pyfetch(f"/api/v1/skills/id/{skill_id}/files/content?path={path}&version_id={version_id}")
    r.raise_for_status()
    return await r.bytes()
```

On the default iframe executor this answers 401, so the skill must say
so and fall back to asking for the file. Note the property it relies
on: in worker mode, model code can call any Open WebUI API as the user.

### B. Open File Bridge `/skill_file` (extension ≥ 3.8.0) — no Open WebUI change
`extension/fs-site.js`: a read-only GET to the **sender's own origin**
(the tier-1 gate already pins it to the allowed site), path rebuilt from
validated parts into `/api/v1/skills/id/<slug>/files[/content]`,
authenticated by the browser session cookie, 10 MiB cap, GET only,
audited. Works on both executors because the service worker does the
request. Client helpers: `skill_files(id)`, `skill_file(id, path)`.

**This is the extension's first network request** — until now the
service worker had none. The destination host is never caller-chosen,
but it is a deliberate change to the "zero egress" invariant and needs
the matching store/privacy disclosures before release. Open items before
shipping: full real chat with a granted folder, worker-executor cell,
CHANGELOG/user-guide/privacy text, packaging.

### C. Open WebUI custom Tool — no rebuild
`docs/prototype-owui-tool-stage-skill-files.py`: a workspace Tool that
reads the skill snapshot server-side and pushes the bytes into the
browser through `execute:python` event calls (base64 chunks over the
user's websocket — never through the model context). Works on stock
0.13.5 today; limits: 600 KB chunks, the 60 s per-call sandbox timeout,
needs a live browser session. Install: Workspace → Tools → import, then
attach to the model preset.

### D. Open WebUI source patch — the clean fix
`docs/owui-0.13.5-skill-files.patch` (4 files, +125/−3):
- `tools/builtin.py`: `_skill_files_for_interpreter()` lists the
  supporting files of every skill loaded in the chat (re-checked against
  the user's access); `execute_code` passes them as `skill_files`;
  `read_skill_file` returns a `sandbox_path` hint for binary files;
- `utils/middleware.py`: same payload on the legacy tag path;
- `src/routes/+layout.svelte`: `stageSkillFiles()` uploads each file
  once per Pyodide instance to `/mnt/skills/<skill_id>/<path>`
  (`fs:upload`, both executors) before running the code;
- `config.py`: one prompt line telling the model where the files are.

It rides the same authenticated path as chat uploads and reuses Open
WebUI's own access control. It needs a custom build, so it carries the
same upgrade cost as any fork patch.

## 4. Recommendation

1. Today, on stock Open WebUI: install the Tool (C) and add one line to
   the PPT skill — ten minutes, no rebuild.
2. Product path: finish and ship B, so Open WebUI stays stock on any
   executor. A is a free complement for worker-mode hosts.
3. Offer D upstream as a PR; it is small and has no new API surface.
4. Keep binary skill assets small or host large ones outside the skill —
   every save duplicates them in the main database.

## 5. Upstream state (checked 2026-12-10: tag v0.14.0 and dev #36058)

- **Not implemented.** In v0.14.0 and dev, `read_skill_file` still
  returns metadata plus an editor link for binary files, the
  `execute:python` payload still carries only the chat's `files`, and
  nothing in the frontend or backend stages skill files into `/mnt`.
- **Documented as intended.** The skills page says `read_skill_file`
  "for a binary file … returns the size and a link to the skill editor"
  and that a skill's scripts are stored "for the model to read, not to
  run". The code-execution page lists only chat attachments as input to
  `/mnt/uploads/` and never mentions skills or knowledge.
- **Issues:** no open issue asks for skill (or knowledge) files in the
  Pyodide sandbox (REST issue search; GitHub Discussions and the roadmap
  board were not searchable from here). Related, all closed:
  - #19941 — the original skills request, motivated by ChatGPT's code
    interpreter having a `/home/oai/skills` folder;
  - #21341 — shipped in 0.12.0 as "models read supporting files on
    demand with read_skill_file";
  - #11475 — attached files accessible to the code runner (today's
    `/mnt/uploads/`); #9614 — code interpreter tracker, "persistent file
    directory" unchecked;
  - #34777 (not planned) — maintainer: `/mnt/uploads` "lives in your
    browser tab. The server never sees those files".
- **Where upstream invests for execution plus files/knowledge:** Open
  Terminal, not Pyodide — #22528 syncs chat uploads to the Open Terminal
  filesystem (2026-08); v0.14.0 adds the `owui` command for agents to
  read chat attachments and search project knowledge and a Tool Sandbox
  for workspace tools; native MCP Skills extension support merged
  2026-12-07 (#35439).

Implication: do not wait for upstream to stage skill files into Pyodide.
A small PR is possible, but the maintainers' direction for anything that
touches files is Open Terminal and tools.

## 6. Reproducing

- Fixture: a skill `nordiq-ppt` with `template.pptx` (35,516 B),
  `logo.png` (6,167 B), `brand.svg`, `brand.json`, `sample-data.csv`.
- Extension endpoint: `Xvfb :99 … &` then
  `uv run --with playwright --with python-xlib --with pillow python3 tests/stage3/skill_file_test.py`
  (creates and deletes its own skill through the API; needs
  `~/.config/open-file-bridge/testenv-pass`).
- Build the patched frontend outside the tracked terminal runner — a
  long `npm run build` under it was SIGTERMed twice at chunk rendering;
  `docker run … node:22-alpine3.20 … npm ci --force && npm run build`
  completed.

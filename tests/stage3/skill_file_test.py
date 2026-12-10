#!/usr/bin/env python3
"""Stage 3 /skill_file test — site-locked reads of files bundled in an
Open WebUI skill (extension 3.8.0). No folder grant and no X driver are
needed: every check rides the real pipe (page relay → service worker →
the site's own /api/v1/skills API) on the REAL Open WebUI instance.

Why this endpoint exists: skills can bundle binary files (pptx/docx/xlsx
templates, logos), but a code cell cannot read them — read_skill_file
returns metadata for base64 files and the sandbox iframe has no cookies
(pyfetch → 401).

Fixture: the suite creates its OWN skill through the Open WebUI API
(`ofb-skill-file-test`: SKILL.md + a generated logo.png + 20 KB of
random data.bin), so it needs an admin login:
  OFB_TEST_EMAIL (admin@test.local) and the password file
  ~/.config/open-file-bridge/testenv-pass (OFB_TEST_PASS_FILE).

Checks:
  S0  service worker up; /version reports 3.8.0-EXT
  S1  before any site is allowed: /skill_file → 403 security_locked
  S2  allowed site set: /skill_file?id=<skill> → manifest (version_id + files)
  S3  logo.png bytes: sha256 equals the uploaded file; PNG magic
  S4  data.bin bytes: sha256 equals the uploaded file
  S5  explicit version_id → identical bytes
  S6  negatives: unknown file 404, '..' path 400, bad id 400, POST 405,
      a non-skill API path is NOT reachable through the endpoint
  S7  a page on a different origin (not the allowed site) → 403
  S8  the injected client INSIDE Open WebUI's own Pyodide sandbox iframe:
      exec(js.OFB_CLIENT_PY) → skill_files() + skill_file() → same sha256
  S9  signed out of the site → the site's 401 is passed through
  S10 audit trail: the reads appear in the extension's audit store

Usage (Xvfb :99 must be up — extensions need a headed Chromium):
  Xvfb :99 -screen 0 1600x1000x24 &
  uv run --with playwright python3 tests/stage3/skill_file_test.py
"""
import base64
import hashlib
import json
import os
import secrets
import shutil
import struct
import sys
import threading
import time
import urllib.error
import urllib.request
import zlib
from http.server import HTTPServer, SimpleHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import spike1  # noqa: E402
from spike1 import find_ext, sec_configure, xvfb_env  # noqa: E402

REPO = Path(__file__).resolve().parent.parent.parent
EXT = REPO / "extension"
SCRATCH = Path(os.environ.get("OFB_SF_DIR", "/tmp/ofb-sf"))
OWUI = os.environ.get("OFB_EXT_OWUI", "http://127.0.0.1:8788")
EMAIL = os.environ.get("OFB_TEST_EMAIL", "admin@test.local")
PASS_FILE = Path(os.environ.get("OFB_TEST_PASS_FILE",
                                 str(Path.home() / ".config/open-file-bridge/testenv-pass")))
SKILL_ID = "ofb-skill-file-test"
PRESET = "ofb-ci-plain"

results = []


def check(name, ok, detail=""):
    results.append((name, ok))
    print(("PASS " if ok else "FAIL ") + name + (" — " + str(detail)[:300] if detail else ""))


# ---------------------------------------------------------------- fixtures

def make_png(w=8, h=8):
    """A tiny valid PNG (solid brand colour) — stdlib only."""
    raw = b"".join(b"\x00" + bytes([0xE9, 0x54, 0x20]) * w for _ in range(h))

    def chunk(tag, data):
        c = tag + data
        return struct.pack(">I", len(data)) + c + struct.pack(">I", zlib.crc32(c) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


PNG = make_png()
BIN = bytes((i * 7 + 3) % 256 for i in range(20_000))
SHA_PNG = hashlib.sha256(PNG).hexdigest()
SHA_BIN = hashlib.sha256(BIN).hexdigest()
SKILL_MD = """---
name: OFB skill file test
description: Fixture skill for the /skill_file extension test. Not for general use.
---

# Fixture

Bundled files: `logo.png` (binary) and `data.bin` (binary).
"""

# ---- Open WebUI API (stdlib) -------------------------------------------

TOKEN = [None]


def api(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(OWUI + path, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if TOKEN[0]:
        req.add_header("Authorization", "Bearer " + TOKEN[0])
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"null")
        except Exception:
            return e.code, None


def signin():
    s, b = api("POST", "/api/v1/auths/signin",
               {"email": EMAIL, "password": PASS_FILE.read_text().strip()})
    assert s == 200, (s, b)
    TOKEN[0] = b["token"]
    return b["token"]


def fixture_skill(create=True):
    if create:
        files = [{"path": "SKILL.md", "content": SKILL_MD},
                 {"path": "logo.png", "content": base64.b64encode(PNG).decode(), "encoding": "base64"},
                 {"path": "data.bin", "content": base64.b64encode(BIN).decode(), "encoding": "base64"}]
        s, cur = api("GET", f"/api/v1/skills/id/{SKILL_ID}")
        body = {"id": SKILL_ID, "name": "OFB skill file test",
                "description": "Fixture skill for the /skill_file extension test.",
                "data": {"files": files}, "meta": {}, "is_active": True}
        if s == 200:
            body["expected_version_id"] = cur["version_id"]
            s, b = api("POST", f"/api/v1/skills/id/{SKILL_ID}/update", body)
        else:
            s, b = api("POST", "/api/v1/skills/create", body)
        assert s == 200, (s, b)
        print("fixture skill:", SKILL_ID, "version", b.get("version_id"))
    else:
        s, _ = api("DELETE", f"/api/v1/skills/id/{SKILL_ID}/delete")
        print("fixture skill deleted:", s)


def fixture_preset():
    """Code-interpreter-only preset (no skill) so the spin-up chat is fast."""
    s, ex = api("GET", "/api/v1/models/export")
    meta = {"capabilities": {"code_interpreter": True},
            "defaultFeatureIds": ["code_interpreter"],
            "description": "Code interpreter only (test fixture)."}
    m = next((x for x in ex if isinstance(x, dict) and x.get("id") == PRESET), None)
    if m:
        return
    s, b = api("POST", "/api/v1/models/create",
               {"id": PRESET, "name": "OFB CI plain", "base_model_id": "glm-5.3-flash",
                "meta": meta, "params": {}})
    print("fixture preset:", s)


# ---- browser helpers ----------------------------------------------------

PIPE_JS = """
async (a) => {
  const [method, path, b64, token] = a;
  const id = "sf-" + Math.random().toString(36).slice(2);
  return await new Promise((res) => {
    const t = setTimeout(() => { removeEventListener("message", h); res({ timeout: true }); }, 30000);
    const h = async (ev) => {
      const d = ev.data;
      // responses never carry `method` (the request echo does)
      if (!d || d.ofb !== true || d.id !== id || d.method !== undefined) return;
      clearTimeout(t); removeEventListener("message", h);
      if (typeof d.bodyB64 === "string") {
        const bin = atob(d.bodyB64);
        const arr = new Uint8Array(bin.length);
        for (let i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
        const dig = await crypto.subtle.digest("SHA-256", arr);
        d.sha256 = [...new Uint8Array(dig)].map((b) => b.toString(16).padStart(2, "0")).join("");
        d.bytes = bin.length;
        d.head = [...arr.slice(0, 4)].map((b) => b.toString(16).padStart(2, "0")).join("");
        d.bodyB64 = "<" + bin.length + " bytes>";
      }
      res(d);
    };
    addEventListener("message", h);
    postMessage({ ofb: true, id, method, path, b64: b64 === true, token: token || undefined }, "*");
  });
}
"""

PY_PROBE_JS = """
async (code) => {
  const iframe = document.querySelector('iframe[title="pyodide-sandbox"]');
  if (!iframe) return "NO IFRAME";
  const id = "sfp-" + Math.random().toString(36).slice(2);
  return await new Promise((resolve) => {
    const t = setTimeout(() => { window.removeEventListener("message", h); resolve("TIMEOUT"); }, 100000);
    const h = (ev) => {
      if (ev.source !== iframe.contentWindow) return;
      if (ev.data && ev.data.id === id) { clearTimeout(t); window.removeEventListener("message", h);
        resolve(JSON.stringify(ev.data).slice(0, 6000)); }
    };
    window.addEventListener("message", h);
    iframe.contentWindow.postMessage({ id, code, packages: [] }, "*");
  });
}
"""

CELL_IN_SANDBOX = r'''
import js, hashlib, json
res = {}
res["injected"] = getattr(js, "ofb", None) is not None
res["client"] = getattr(js, "OFB_CLIENT_PY", "")[:60]
exec(js.OFB_CLIENT_PY)
m = await skill_files("__SKILL__")
res["manifest"] = {"version_id": m.get("version_id"),
                   "files": [f["path"] for f in (m.get("files") or [])]}
b = await skill_file("__SKILL__", "logo.png")
res["logo"] = {"size": len(b), "sha256": hashlib.sha256(b).hexdigest()}
v = await skill_file("__SKILL__", "data.bin", version_id=m.get("version_id"))
res["bin"] = {"size": len(v), "sha256": hashlib.sha256(v).hexdigest()}
try:
    await skill_file("__SKILL__", "nope.bin")
    res["missing"] = "no error (BAD)"
except Exception as e:
    res["missing"] = str(e)[:120]
json.dumps(res)
'''


def ui_login(page):
    page.goto(OWUI + "/auth", wait_until="domcontentloaded")
    try:
        page.wait_for_selector("#email", timeout=15000)
    except Exception:  # noqa: BLE001 — already signed in: /auth redirected away
        assert "/auth" not in page.url, page.url
        return
    page.fill("#email", EMAIL)
    page.fill("#password", PASS_FILE.read_text().strip())
    page.press("#password", "Enter")
    page.wait_for_url(lambda u: "/auth" not in u, timeout=30000)
    page.wait_for_timeout(1500)


def chat_state(chat):
    msgs = ((chat or {}).get("chat") or {}).get("history", {}).get("messages") or {}
    assistant = [m for m in msgs.values() if m.get("role") == "assistant"]
    if not assistant:
        return "none"
    return "done" if max(assistant, key=lambda x: x.get("timestamp") or 0).get("done") else "running"


def spin_up_pyodide(page):
    """A trivial code-interpreter chat makes Open WebUI create its Pyodide iframe."""
    since = int(time.time())
    page.goto(OWUI + "/", wait_until="domcontentloaded")
    page.wait_for_timeout(1500)
    btn = page.locator("button#model-selector-model-button").first
    btn.wait_for(state="visible", timeout=30000)
    btn.click()
    page.wait_for_timeout(800)
    page.locator(f"button[role='option'][data-value='{PRESET}']").first.click(timeout=8000)
    box = page.locator("#chat-input").first
    box.click()
    box.fill("Use the code interpreter to run exactly this Python and show me the output: print('ready')")
    page.keyboard.press("Enter")
    t0 = time.time()
    while time.time() - t0 < 240:
        page.wait_for_timeout(3000)
        s, chats = api("GET", "/api/v1/chats/?page=1")
        if s == 200 and isinstance(chats, list) and chats:
            cid = max(chats, key=lambda c: c.get("updated_at", 0) or 0)["id"]
            s, chat = api("GET", f"/api/v1/chats/{cid}")
            if s == 200 and chat_state(chat) == "done":
                break
    page.wait_for_timeout(1500)
    return page.locator("iframe[title='pyodide-sandbox']").count()


def main():
    SCRATCH.mkdir(parents=True, exist_ok=True)
    (SCRATCH / "index.html").write_text("<!doctype html><title>other origin</title><p>other</p>")
    httpd = HTTPServer(("127.0.0.1", 0),
                       lambda *a, **k: SimpleHTTPRequestHandler(*a, directory=str(SCRATCH), **k))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    other = f"http://127.0.0.1:{httpd.server_address[1]}"

    signin()
    fixture_skill()
    fixture_preset()

    from playwright.sync_api import sync_playwright

    drv = spike1.XDriver()
    ctx = None
    try:
        with sync_playwright() as p:
            profile = SCRATCH / "profile"
            shutil.rmtree(profile, ignore_errors=True)   # fresh profile per run
            ctx = p.chromium.launch_persistent_context(
                str(profile), executable_path=spike1.CHROME, headless=False,
                args=[f"--disable-extensions-except={EXT}", f"--load-extension={EXT}",
                      "--no-first-run", "--no-default-browser-check",
                      "--window-size=1000,700", "--window-position=140,60"],
                env=xvfb_env(), no_viewport=True)
            sw, ext_origin = find_ext(ctx)
            check("S0a service worker up", bool(sw and ext_origin), ext_origin)
            if not sw:
                raise SystemExit(1)
            # (a message from the SW itself is not delivered back to it; ask
            # through an extension page instead)
            opt = ctx.new_page()
            opt.goto(ext_origin + "/options.html")
            opt.wait_for_selector("#pick", timeout=10000)
            ver = opt.evaluate("() => chrome.runtime.sendMessage({ofb:true,id:'v',method:'GET',path:'/version'})"
                               ".then((r) => r)")
            vbody = json.loads((ver or {}).get("body") or "{}")
            check("S0b /version reports 3.8.0-EXT", vbody.get("bridge") == "3.8.0-EXT", ver)

            page = ctx.new_page()
            ui_login(page)
            page.goto(OWUI + "/", wait_until="domcontentloaded")
            page.wait_for_timeout(2500)

            # S1 — nothing allowed yet
            r = page.evaluate(PIPE_JS, ["GET", f"/skill_file?id={SKILL_ID}", False, None])
            b = json.loads((r or {}).get("body") or "{}")
            check("S1 locked before a site is allowed: 403",
                  (r or {}).get("status") == 403 and b.get("security_locked") is True, r)

            # allow the site + request the optional host permission through the
            # REAL UI path: the "Set site" click is the user gesture Chrome
            # requires; the native bubble is answered with the X driver (same
            # fan as injection_test.py — vision-measured 2026-10-23).
            opt.bring_to_front()
            opt.fill("#siteadd", OWUI)
            opt.click("#siteaddbtn")
            time.sleep(1.2)
            reglist = lambda: sw.evaluate(  # noqa: E731
                "() => chrome.scripting.getRegisteredContentScripts()"
                ".then((l) => l.map((x) => ({id: x.id, matches: x.matches})))")
            granted_ui = False
            for bx, by in ((810, 331), (790, 331), (830, 331), (810, 310), (810, 350), (734, 331)):
                drv.click(bx, by)
                time.sleep(0.8)
                if any(r["id"] == "ofb-inject" for r in reglist()):
                    granted_ui = True
                    break
                time.sleep(0.4)
            print("ui-path granted:", granted_ui, "| site status:", (opt.text_content("#sitestat") or "")[:120])
            if not granted_ui:
                sec_configure(opt, OWUI, None)   # sender gate still testable
            reg = opt.evaluate("() => chrome.runtime.sendMessage({ofbInjectSync:true, register:true})")
            print("injector registration:", reg)
            page.reload(wait_until="domcontentloaded")
            page.wait_for_timeout(2500)

            # S2 — manifest
            r = page.evaluate(PIPE_JS, ["GET", f"/skill_file?id={SKILL_ID}", False, None])
            b = json.loads((r or {}).get("body") or "{}")
            paths = [f.get("path") for f in (b.get("files") or [])]
            vid = b.get("version_id")
            check("S2 file manifest via the site API", (r or {}).get("status") == 200
                  and "logo.png" in paths and "data.bin" in paths and bool(vid), b)
            s_site, site_manifest = api("GET", f"/api/v1/skills/id/{SKILL_ID}/files")
            check("S2b version_id equals the site's own manifest", vid == site_manifest.get("version_id"),
                  f"{vid} vs {site_manifest.get('version_id')}")

            # S3/S4 — bytes
            r = page.evaluate(PIPE_JS, ["GET", f"/skill_file?id={SKILL_ID}&path=logo.png", True, None])
            check("S3 logo.png bytes identical (sha256)", r.get("status") == 200
                  and r.get("sha256") == SHA_PNG and r.get("head") == "89504e47", r)
            r = page.evaluate(PIPE_JS, ["GET", f"/skill_file?id={SKILL_ID}&path=data.bin", True, None])
            check("S4 data.bin bytes identical (sha256)", r.get("status") == 200
                  and r.get("sha256") == SHA_BIN and r.get("bytes") == len(BIN), r)
            check("S4b b64 envelope ok + size reported by the JS hash step",
                  r.get("ok") is True and r.get("bytes") == len(BIN), r)

            # S5 — explicit version id
            r = page.evaluate(PIPE_JS, ["GET", f"/skill_file?id={SKILL_ID}&path=logo.png&version_id={vid}", True, None])
            check("S5 explicit version_id → identical bytes", r.get("sha256") == SHA_PNG, r)

            # S6 — negatives
            r = page.evaluate(PIPE_JS, ["GET", f"/skill_file?id={SKILL_ID}&path=nope.bin", True, None])
            check("S6a unknown file → 404 with hint", r.get("status") == 404 and "no file" in str(r), r)
            r = page.evaluate(PIPE_JS, ["GET", f"/skill_file?id={SKILL_ID}&path=..%2Fsecret", True, None])
            check("S6b '..' path → 400", r.get("status") in (400, 0), r)
            r = page.evaluate(PIPE_JS, ["GET", "/skill_file?id=Bad%20Id", False, None])
            check("S6c bad skill id → 400", r.get("status") in (400, 0), r)
            r = page.evaluate(PIPE_JS, ["POST", f"/skill_file?id={SKILL_ID}", False, None])
            check("S6d POST → refused", r.get("status") in (405, 0, 400), r)
            r = page.evaluate(PIPE_JS, ["GET", "/skill_file?id=x%2F..%2F..%2Fchats", False, None])
            check("S6e id cannot escape the skills API", r.get("status") in (400, 0, 404), r)

            # S7 — another origin is not the allowed site
            pg2 = ctx.new_page()
            pg2.goto(other + "/index.html")
            pg2.wait_for_timeout(1500)
            r2 = pg2.evaluate(PIPE_JS, ["GET", f"/skill_file?id={SKILL_ID}", False, None])
            b2 = json.loads((r2 or {}).get("body") or "{}")
            check("S7 other origin → 403 origin_blocked", (r2 or {}).get("status") == 403
                  and b2.get("origin_blocked") is True, r2)
            pg2.close()

            # S8 — the injected client inside Open WebUI's own sandbox iframe
            n = spin_up_pyodide(page)
            check("S8a Open WebUI created its Pyodide sandbox iframe", n == 1, n)
            out = page.evaluate(PY_PROBE_JS, CELL_IN_SANDBOX.replace("__SKILL__", SKILL_ID))
            print("sandbox cell:", (out or "")[:900])
            try:
                res = json.loads(json.loads(out).get("result") or "{}")
            except Exception:
                res = {}
            check("S8b client injected in the sandbox (js.ofb present)", res.get("injected") is True, res)
            check("S8c skill_files() manifest from inside the sandbox",
                  "logo.png" in ((res.get("manifest") or {}).get("files") or []), res.get("manifest"))
            check("S8d skill_file() logo.png sha256 from inside the sandbox",
                  (res.get("logo") or {}).get("sha256") == SHA_PNG, res.get("logo"))
            check("S8e skill_file() data.bin sha256 (explicit version)",
                  (res.get("bin") or {}).get("sha256") == SHA_BIN, res.get("bin"))
            check("S8f missing file raises a BridgeError with HTTP 404",
                  "HTTP 404" in str(res.get("missing")), res.get("missing"))

            # S10 — audit trail
            audit = opt.evaluate(
                "async () => { const rows = await OFBIDB.all('audit');"
                " return rows.filter((r) => r.endpoint === '/skill_file').map((r) =>"
                " [r.path, r.status, r.size]); }")
            check("S10 audit rows recorded", isinstance(audit, list) and len(audit) >= 5
                  and any(a[0].endswith("logo.png") and a[1] == 200 for a in audit), audit)

            # S9 — signed out of the site → its 401 passes through
            # a real sign-out: Open WebUI's session endpoint re-issues the
            # cookie whenever localStorage.token is still valid
            page.evaluate("() => localStorage.clear()")
            ctx.clear_cookies()
            page.goto(OWUI + "/auth", wait_until="domcontentloaded")
            page.wait_for_timeout(2500)
            r = page.evaluate(PIPE_JS, ["GET", f"/skill_file?id={SKILL_ID}", False, None])
            b = json.loads((r or {}).get("body") or "{}")
            check("S9 signed out → 401 passed through with a sign-in hint",
                  r.get("status") == 401 and b.get("http_status") == 401 and "sign in" in str(b), r)

            opt.screenshot(path=str(SCRATCH / "options-final.png"))
            ctx.close()
    finally:
        if ctx:
            try:
                ctx.close()
            except Exception:
                pass
        fixture_skill(create=False)

    ok = all(v for _, v in results)
    print()
    for name, v in results:
        print(("PASS " if v else "FAIL ") + name)
    print("SKILL-FILE VERDICT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

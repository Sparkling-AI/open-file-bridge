"""Install the `stage_skill_files` Tool in Open WebUI 0.13.5 and attach it to a model preset.

This is the API path that was verified in the study (the UI click path was not).
Needs an admin account (or a user allowed to create tools).

    python3 install_tool.py --url http://127.0.0.1:8080 --email admin@example.com \
        --password '...' --tool-id skill_file_stager --preset <model-preset-id>

Without --preset the tool is only installed (attach it in the model editor:
Workspace > Models > edit the preset > Tools).
"""
import argparse
import getpass
import json
import sys
import urllib.error
import urllib.request

TOOL_SOURCE = "stage_skill_files.py"   # same folder; the Tool body to install


def api(base, method, path, body=None, token=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(base.rstrip("/") + path, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return e.code, json.loads(raw or b"null")
        except Exception:  # noqa: BLE001
            return e.code, raw.decode("utf-8", "replace")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True, help="Open WebUI base URL")
    ap.add_argument("--email", required=True)
    ap.add_argument("--password", default=None)
    ap.add_argument("--tool-id", default="skill_file_stager",
                    help="letters, digits and underscores only (Open WebUI rule)")
    ap.add_argument("--preset", default=None, help="model preset id to attach the tool to")
    a = ap.parse_args()
    pw = a.password or getpass.getpass("Open WebUI password: ")

    s, b = api(a.url, "POST", "/api/v1/auths/signin", {"email": a.email, "password": pw})
    assert s == 200, (s, b)
    tok = b["token"]

    src = open(TOOL_SOURCE, encoding="utf-8").read()
    name = " ".join(p.title() for p in a.tool_id.split("_"))
    body = {"id": a.tool_id, "name": name, "content": src,
            "meta": {"description": "Stage a skill's files (pptx/docx/xlsx templates, logos) "
                                    "into the code-interpreter sandbox at /mnt/skills/<skill_id>/"}}
    s, cur = api(a.url, "GET", f"/api/v1/tools/id/{a.tool_id}", token=tok)
    if s == 200:
        s, b = api(a.url, "POST", f"/api/v1/tools/id/{a.tool_id}/update", body, token=tok)
    else:
        s, b = api(a.url, "POST", "/api/v1/tools/create", body, token=tok)
    assert s == 200, (s, b)
    print("tool saved:", a.tool_id)
    s, cur = api(a.url, "GET", f"/api/v1/tools/id/{a.tool_id}", token=tok)
    if s == 200 and not cur.get("is_active"):
        api(a.url, "POST", f"/api/v1/tools/id/{a.tool_id}/toggle", token=tok)
        print("tool activated")

    if a.preset:
        s, models = api(a.url, "GET", "/api/v1/models/export", token=tok)   # GET, not POST
        assert s == 200, (s, models)
        m = next((x for x in models if isinstance(x, dict) and x.get("id") == a.preset), None)
        assert m, f"preset {a.preset!r} not found: {[x.get('id') for x in models if isinstance(x, dict)]}"
        meta = dict(m.get("meta") or {})
        ids = list(meta.get("toolIds") or [])
        if a.tool_id not in ids:
            ids.append(a.tool_id)
        meta["toolIds"] = ids
        s, b = api(a.url, "POST", "/api/v1/models/model/update",
                   {"id": a.preset, "name": m["name"], "base_model_id": m["base_model_id"],
                    "meta": meta, "params": m.get("params") or {}}, token=tok)
        assert s == 200, (s, b)
        print("preset updated:", a.preset, "tools:", ids, "skills:", meta.get("skillIds"))
    return 0


if __name__ == "__main__":
    sys.exit(main())

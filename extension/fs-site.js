// Open File Bridge — site-locked skill-file reads (3.8.0).
//
// WHY: Open WebUI skills can bundle binary files (.pptx/.docx/.xlsx
// templates, logos, fonts), but the sandbox cannot read them:
// read_skill_file returns metadata only for base64 files, and the
// sandbox iframe is an opaque origin with no cookies — pyfetch to
// /api/v1/skills/... answers 401. /skill_file lets a cell read a skill
// file of the Open WebUI site the cell is running on.
//
// BOUNDARY — the ONE deliberate exception to "zero network egress":
//  - the destination host is NEVER caller-chosen. It is the BROWSER-SET
//    sender origin (already required to equal the allowed site by the
//    tier-1 gate), and the request path is rebuilt from validated parts
//    into ONE API family: /api/v1/skills/id/<slug>/files[/content].
//  - GET only, read-only, no redirects, 10 MiB response cap (Open
//    WebUI's per-skill-file limit).
//  - authentication = the user's own browser session (the httpOnly
//    `token` cookie). No token is read, stored or forwarded by the
//    extension; Open WebUI's own access control decides (owner, access
//    grant, or admin) — a 403 from the site is passed through.

"use strict";

const SITE_SKILL_MAX_BYTES = 10 * 1024 * 1024;
const SITE_SKILL_API = "/api/v1/skills/id/";

/** A skill-relative POSIX path (same rules as Open WebUI's validate_path). */
function siteSkillPathOk(p) {
  if (typeof p !== "string" || !p || p.length > 512) return false;
  if (p.startsWith("/") || p.includes("\\") || p.includes(":") || p.includes("\0")) return false;
  return p.split("/").every((seg) => seg !== "" && seg !== "." && seg !== "..");
}

async function siteFetch(url) {
  // credentials: the sender origin's own session cookie. No Authorization
  // header is ever added by this extension.
  return fetch(url, {
    method: "GET",
    credentials: "include",
    cache: "no-store",
    redirect: "error",
    headers: { Accept: "application/octet-stream" },
  });
}

async function siteReadCapped(resp) {
  const len = Number(resp.headers.get("content-length") || "0");
  if (len > SITE_SKILL_MAX_BYTES) {
    try { await resp.body.cancel(); } catch (e) {}
    return { tooLarge: true };
  }
  const bytes = new Uint8Array(await resp.arrayBuffer());
  if (bytes.length > SITE_SKILL_MAX_BYTES) return { tooLarge: true };
  return { bytes };
}

/** /skill_file?id=<skill>[&path=<file>[&version_id=<v>]]
 *  - without path: the skill's file manifest JSON {version_id, files:[…]}
 *  - with path:    the file bytes (bodyB64) + a JSON summary (body)
 *  - version_id omitted with a path: resolved through the manifest first
 *    (one extra request; the manifest pins the version actually read). */
async function epSkillFile(method, q, ctx) {
  if (method !== "GET") {
    return fsFail(405, { error: "skill_file is read-only (GET)" });
  }
  const id = String(q.id !== undefined ? unquoteComp(q.id) : "");
  if (!/^[a-z0-9_-]{1,128}$/.test(id)) {
    return fsFail(400, { error: "bad or missing skill id (lowercase slug, e.g. nordiq-ppt)",
      hint: "id= is the skill id shown by view_skill; without path= you get the file list" });
  }
  let origin = null;
  try {
    if (ctx && ctx.sender && typeof ctx.sender.origin === "string") {
      origin = new URL(ctx.sender.origin).origin;
    }
  } catch (e) { origin = null; }
  if (!origin) {
    return fsFail(403, { error: "skill_file needs the browser-set sender origin (none present)" });
  }

  let versionId = q.version_id !== undefined ? String(unquoteComp(q.version_id)) : null;
  if (versionId !== null && !/^[A-Za-z0-9_-]{8,80}$/.test(versionId)) {
    return fsFail(400, { error: "bad version_id" });
  }
  let path = q.path !== undefined ? String(unquoteComp(q.path)) : null;
  if (path !== null && !siteSkillPathOk(path)) {
    return fsFail(400, { error: "bad path: use the skill-relative POSIX path from the file list "
      + "(e.g. logo.png or assets/template.pptx); no leading slash, no '..'" });
  }

  // manifest (also the version resolver when path is given without version_id)
  if (path === null || versionId === null) {
    const url = origin + SITE_SKILL_API + encodeURIComponent(id) + "/files"
      + (versionId ? "?version_id=" + encodeURIComponent(versionId) : "");
    const resp = await siteFetch(url);
    if (resp.status !== 200) {
      const text = (await resp.text()).slice(0, 2000);
      await auditRow({ endpoint: "/skill_file", method: "GET", path: id + "/",
        status: resp.status, size: 0 });
      return { status: resp.status, body: JSON.stringify({
        error: "the site answered HTTP " + resp.status + " for the file list of skill " + id,
        http_status: resp.status, site_body: text,
        hint: resp.status === 401
          ? "not signed in to " + origin + " in this browser profile — sign in to Open WebUI here, then retry"
          : resp.status === 403
            ? "your Open WebUI user cannot read this skill (no access grant)"
            : resp.status === 404
              ? "no skill with id " + id + " — check the id from view_skill"
              : "retry once; if it persists, download the asset and attach it to the chat instead" }) };
    }
    const raw = await siteReadCapped(resp);
    if (raw.tooLarge) return fsFail(413, { error: "file list exceeds the size cap" });
    const manifest = raw.bytes.length ? JSON.parse(new TextDecoder().decode(raw.bytes)) : null;
    if (path === null) {
      await auditRow({ endpoint: "/skill_file", method: "GET", path: id + "/",
        status: 200, size: raw.bytes.length });
      return fsOk({ skill: id, version_id: manifest && manifest.version_id,
        files: (manifest && manifest.files) || [],
        hint: "read a file with path=<path> (bytes) — templates/logos are binary: use "
          + "skill_file()/ofb_fetch(b64=True), never read_skill_file" });
    }
    versionId = manifest && manifest.version_id ? String(manifest.version_id) : null;
    if (!versionId) return fsFail(502, { error: "the site returned no version_id for skill " + id });
  }

  const url = origin + SITE_SKILL_API + encodeURIComponent(id) + "/files/content?version_id="
    + encodeURIComponent(versionId) + "&path=" + encodeURIComponent(path);
  const resp = await siteFetch(url);
  if (resp.status !== 200) {
    const text = (await resp.text()).slice(0, 2000);
    await auditRow({ endpoint: "/skill_file", method: "GET", path: id + "/" + path,
      status: resp.status, size: 0 });
    return { status: resp.status, body: JSON.stringify({
      error: "the site answered HTTP " + resp.status + " for " + id + "/" + path,
      http_status: resp.status, site_body: text,
      hint: resp.status === 404
        ? "no file " + path + " in skill " + id + " — call without path= to list the files"
        : "retry once; if it persists, download the asset and attach it to the chat instead" }) };
  }
  const raw = await siteReadCapped(resp);
  if (raw.tooLarge) {
    return fsFail(413, { error: "skill file exceeds the " + SITE_SKILL_MAX_BYTES + "-byte cap",
      path: path, size_bytes: lenOrNeg(resp) });
  }
  await auditRow({ endpoint: "/skill_file", method: "GET", path: id + "/" + path,
    status: 200, size: raw.bytes.length });
  return { status: 200,
    body: JSON.stringify({ skill: id, version_id: versionId, path: path,
      size: raw.bytes.length, b64: true }),
    bodyB64: b64enc(raw.bytes) };
}

function lenOrNeg(resp) {
  const n = Number(resp.headers.get("content-length") || "-1");
  return Number.isFinite(n) ? n : -1;
}

"""
title: Skill File Stager
author: Dandan Wei (Open File Bridge research spike)
date: 2026-12-10
version: 0.1.0
licence: MIT
description: >-
  Copies a workspace skill's supporting files (binary OR text: pptx/docx/xlsx templates,
  logos, images, fonts) from the skill snapshot into the code-interpreter sandbox
  filesystem (/mnt/skills/<skill_id>/...), so a later execute_code call can open them
  with python-pptx / python-docx / openpyxl / PIL. Call it BEFORE writing code that needs
  a bundled skill file; read_skill_file cannot return binary content.
required_open_webui_version: 0.13.0
"""

import base64
import json
import posixpath
import re
from typing import Optional


class Tools:
    def __init__(self):
        self.toggle = True

    async def stage_skill_files(
        self,
        skill_id: str,
        paths: Optional[list[str]] = None,
        dest_dir: str = "/mnt/skills",
        __metadata__: dict = None,
        __event_call__: callable = None,
        __user__: dict = None,
    ) -> str:
        """Copy a skill's supporting files into the code-interpreter sandbox filesystem.

        Use this first whenever code needs a file bundled in a skill (templates, logos,
        images, fonts, data files). The files appear under
        `<dest_dir>/<skill_id>/<file path>` and can then be opened by execute_code.
        Text files are copied too, so one call stages everything the code needs.

        :param skill_id: Skill ID, e.g. "nordiq-ppt".
        :param paths: Optional list of skill-relative file paths (e.g. ["template.pptx", "logo.png"]).
                      Omit to stage every supporting file (SKILL.md excluded).
        :param dest_dir: Base directory inside the sandbox (default /mnt/skills).
        :return: JSON with the staged absolute sandbox paths and sizes, or an error.
        """
        if not __user__ or __event_call__ is None or not __metadata__:
            return json.dumps({"error": "Needs a live chat session (code interpreter)."})
        try:
            from types import SimpleNamespace
            from uuid import uuid4

            from open_webui.models.skills import get_skill_snapshot
            from open_webui.routers.skills import authorized_skill
            from open_webui.utils.skill_files import file_bytes, validate_path

            skill = await authorized_skill(skill_id.strip().lower(), SimpleNamespace(**__user__))
            if not skill.is_active:
                await authorized_skill(skill.id, SimpleNamespace(**__user__), "write")
            context = __metadata__.get("chat_context") or {}
            version_id = (context.get("skill_versions") or {}).get(skill.id) or skill.version_id
            snapshot = await get_skill_snapshot(skill, version_id)
            files = [f for f in snapshot["data"]["files"] if f["path"] != "SKILL.md"]
            if paths:
                wanted = {validate_path(p) for p in paths}
                missing = sorted(wanted - {f["path"] for f in files})
                if missing:
                    return json.dumps({"error": f"File not found in skill: {', '.join(missing)}"})
                files = [f for f in files if f["path"] in wanted]
            if not dest_dir.startswith("/") or ".." in dest_dir.split("/"):
                return json.dumps({"error": "dest_dir must be an absolute sandbox path without '..'"})
            if not re.fullmatch(r"[a-z0-9_-]+", skill.id):
                return json.dumps({"error": "Invalid skill id"})

            staged = []
            for f in files:
                rel = validate_path(f["path"])
                target = posixpath.normpath(f"{dest_dir}/{skill.id}/{rel}")
                if not target.startswith(dest_dir + "/"):
                    return json.dumps({"error": f"Invalid destination for {rel}"})
                raw = file_bytes(f)
                b64 = base64.b64encode(raw).decode("ascii")
                chunk = 600_000
                for i in range(0, len(b64), chunk):
                    part = b64[i : i + chunk]
                    mode = "wb" if i == 0 else "ab"
                    code = (
                        "import os, base64\n"
                        f"p = {target!r}\n"
                        "os.makedirs(os.path.dirname(p), exist_ok=True)\n"
                        f"with open(p, {mode!r}) as fh:\n"
                        f"    fh.write(base64.b64decode({part!r}))\n"
                        "print(os.path.getsize(p))\n"
                    )
                    out = await __event_call__(
                        {
                            "type": "execute:python",
                            "data": {
                                "id": str(uuid4()),
                                "code": code,
                                "session_id": __metadata__.get("session_id"),
                            },
                        }
                    )
                    if not isinstance(out, dict) or out.get("error") or out.get("stderr"):
                        return json.dumps(
                            {"error": "Sandbox write failed", "detail": str(out)[:400], "path": target}
                        )
                staged.append({"path": target, "size": len(raw)})
            return json.dumps(
                {
                    "skill": skill.id,
                    "version_id": version_id,
                    "staged": staged,
                    "note": "Files are now readable by execute_code at the listed sandbox paths.",
                }
            )
        except Exception as error:  # noqa: BLE001
            return json.dumps({"error": str(getattr(error, "detail", error))})

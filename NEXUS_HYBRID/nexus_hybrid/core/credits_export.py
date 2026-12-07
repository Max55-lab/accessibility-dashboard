from __future__ import annotations
import json
from pathlib import Path
from .credits import CREDITS


def write_credits_md(path: Path) -> None:
    lines = [
        "# Credits / Acknowledgements",
        "",
        "The user stated they contacted the project owners and have permission to use/reference these projects.",
        "NEXUS HYBRID is a Windows/macOS/Linux desktop-focused build and credits the following projects for ideas, integrations, or interoperability references.",
        "",
        "| Project | Release/Tag | Platforms | How it is used/referenced | Link |",
        "|---|---|---|---|---|",
    ]
    for c in CREDITS:
        lines.append(f"| {c['name']} | {c.get('release','')} | {c.get('platforms','')} | {c.get('use','')} | {c['url']} |")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_credits_json(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(CREDITS, indent=2, ensure_ascii=False), encoding="utf-8")

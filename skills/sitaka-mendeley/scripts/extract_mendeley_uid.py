# /// script
# requires-python = ">=3.10"
# dependencies = ["lxml"]
# ///
"""
extract_mendeley_uid.py — Extract Mendeley Unique User Id_1 from a sample .docx
created with Mendeley Cite-O-Matic (Mendeley Desktop) so users never edit XML manually.

Usage:
  uv run <SKILL_DIR>/scripts/extract_mendeley_uid.py sample_mendeley.docx --save
"""

from __future__ import annotations

import argparse
import json
import sys
import zipfile
from pathlib import Path

from lxml import etree

PROFILE_PATH = Path.home() / ".config" / "sitaka-research" / "mendeley_profile.json"


def extract_props(docx_path: Path) -> dict[str, str]:
    with zipfile.ZipFile(docx_path, "r") as zf:
        if "docProps/custom.xml" not in zf.namelist():
            return {}
        root = etree.fromstring(zf.read("docProps/custom.xml"))
    props: dict[str, str] = {}
    for el in root:
        name = el.attrib.get("name", "")
        if name.startswith("Mendeley "):
            props[name] = "".join(el.itertext()).strip()
    return props


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract Mendeley Unique User Id_1 from a sample .docx")
    parser.add_argument("sample_docx", type=Path, help="A .docx file containing at least one Mendeley Cite-O-Matic citation")
    parser.add_argument("--save", action="store_true", help=f"Save extracted UID locally to {PROFILE_PATH}")
    args = parser.parse_args()

    if not args.sample_docx.exists():
        print(f"ERROR: file not found: {args.sample_docx}", file=sys.stderr)
        return 1

    props = extract_props(args.sample_docx)
    uid = props.get("Mendeley Unique User Id_1")
    if not uid:
        print(
            "ERROR: Mendeley Unique User Id_1 not found in docProps/custom.xml.\n"
            "Make sure the .docx contains at least one citation inserted via Mendeley Cite-O-Matic (Desktop).",
            file=sys.stderr,
        )
        return 2

    style_id = props.get("Mendeley Citation Style_1", "")
    print(f"Mendeley Unique User Id_1 : {uid}")
    if style_id:
        print(f"Mendeley Citation Style_1 : {style_id}")

    if args.save:
        PROFILE_PATH.parent.mkdir(parents=True, exist_ok=True)
        PROFILE_PATH.write_text(
            json.dumps({"mendeley_user_id": uid, "mendeley_style_id": style_id}, indent=2) + "\n",
            encoding="utf-8",
        )
        print(f"Saved locally to: {PROFILE_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

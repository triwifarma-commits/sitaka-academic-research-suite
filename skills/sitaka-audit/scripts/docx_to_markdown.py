"""Convert a Word .docx manuscript to Markdown preserving headings, tables,
and native Word footnotes/endnotes (word/footnotes.xml, word/endnotes.xml).

Uses only the Python standard library so it runs without extra dependencies.
"""

from __future__ import annotations

import argparse
from pathlib import Path
import xml.etree.ElementTree as ET
import zipfile

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def _extract_xml_text(elem: ET.Element) -> str:
  parts: list[str] = []
  for node in elem.iter():
    if node.tag == f"{W}t" and node.text:
      parts.append(node.text)
    elif node.tag == f"{W}tab":
      parts.append("\t")
    elif node.tag == f"{W}br":
      parts.append("\n")
    elif node.tag == f"{W}footnoteReference":
      fid = node.attrib.get(f"{W}id")
      if fid and fid not in ("-1", "0"):
        parts.append(f"[^{fid}]")
    elif node.tag == f"{W}endnoteReference":
      eid = node.attrib.get(f"{W}id")
      if eid and eid not in ("-1", "0"):
        parts.append(f"[^e{eid}]")
  return "".join(parts)


def docx_to_markdown(docx_path: Path, output_path: Path) -> None:
  output_path.parent.mkdir(parents=True, exist_ok=True)
  lines: list[str] = []
  footnotes: list[tuple[str, str]] = []
  endnotes: list[tuple[str, str]] = []

  with zipfile.ZipFile(docx_path, "r") as z:
    names = z.namelist()
    root = ET.fromstring(z.read("word/document.xml"))
    body = root.find(f"{W}body")
    if body is None:
      raise ValueError(f"Missing <w:body> in {docx_path}")

    for child in body:
      if child.tag == f"{W}p":
        pstyle = child.find(f"{W}pPr/{W}pStyle")
        style_val = pstyle.attrib.get(f"{W}val", "") if pstyle is not None else ""
        text = _extract_xml_text(child).strip()
        if not text:
          continue
        if "Heading1" in style_val or style_val == "Title":
          lines.append(f"# {text}")
        elif "Heading2" in style_val or style_val == "Subtitle":
          lines.append(f"## {text}")
        elif "Heading3" in style_val:
          lines.append(f"### {text}")
        elif "Heading4" in style_val:
          lines.append(f"#### {text}")
        else:
          lines.append(text)
      elif child.tag == f"{W}tbl":
        for row in child.findall(f"{W}tr"):
          cells = [
              _extract_xml_text(tc).strip().replace("\n", " ")
              for tc in row.findall(f"{W}tc")
          ]
          lines.append("| " + " | ".join(cells) + " |")

    if "word/footnotes.xml" in names:
      fn_root = ET.fromstring(z.read("word/footnotes.xml"))
      for fn in fn_root.findall(f"{W}footnote"):
        fid = fn.attrib.get(f"{W}id", "")
        ftype = fn.attrib.get(f"{W}type", "")
        if ftype in ("separator", "continuationSeparator") or fid in ("-1", "0"):
          continue
        ftxt = " ".join(
            _extract_xml_text(p_el).strip() for p_el in fn.findall(f"{W}p")
        ).strip()
        if ftxt:
          footnotes.append((fid, ftxt))

    if "word/endnotes.xml" in names:
      en_root = ET.fromstring(z.read("word/endnotes.xml"))
      for en in en_root.findall(f"{W}endnote"):
        eid = en.attrib.get(f"{W}id", "")
        etype = en.attrib.get(f"{W}type", "")
        if etype in ("separator", "continuationSeparator") or eid in ("-1", "0"):
          continue
        etxt = " ".join(
            _extract_xml_text(p_el).strip() for p_el in en.findall(f"{W}p")
        ).strip()
        if etxt:
          endnotes.append((eid, etxt))

  md = "\n\n".join(lines)
  if footnotes:
    md += "\n\n---\n\n## Footnotes\n\n"
    for fid, ftxt in footnotes:
      md += f"[^{fid}]: {ftxt}\n\n"
  if endnotes:
    md += "\n\n---\n\n## Endnotes\n\n"
    for eid, etxt in endnotes:
      md += f"[^e{eid}]: {etxt}\n\n"

  output_path.write_text(md, encoding="utf-8")
  print(
      f"OK {docx_path.name}: paragraphs={len(lines)}, footnotes={len(footnotes)}, "
      f"endnotes={len(endnotes)}, chars={len(md)}, output={output_path}"
  )


def main() -> None:
  parser = argparse.ArgumentParser(
      description="Extract Word .docx body, tables, footnotes, and endnotes to Markdown."
  )
  parser.add_argument("--input", required=True, help="Path to input .docx file.")
  parser.add_argument("--output", required=True, help="Path to output .md file.")
  args = parser.parse_args()
  docx_to_markdown(Path(args.input), Path(args.output))


if __name__ == "__main__":
  main()

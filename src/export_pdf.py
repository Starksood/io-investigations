#!/usr/bin/env python3
"""Export report/ASSESSMENT.md to a clean, print-ready report/ASSESSMENT.pdf using headless Chrome."""

from __future__ import annotations

import html
import re
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MD_PATH = ROOT / "report" / "ASSESSMENT.md"
HTML_PATH = ROOT / "report" / "ASSESSMENT.html"
PDF_PATH = ROOT / "report" / "ASSESSMENT.pdf"


def inline_md(text: str) -> str:
    text = html.escape(text)
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", text)
    return text


def md_to_html_body(md: str) -> str:
    lines = md.splitlines()
    out: list[str] = []
    in_table = False
    in_list = False
    table_header_done = False

    def close_blocks() -> None:
        nonlocal in_table, in_list, table_header_done
        if in_table:
            out.append("</tbody></table>")
            in_table = False
            table_header_done = False
        if in_list:
            out.append("</ul>")
            in_list = False

    for raw in lines:
        line = raw.strip()
        if not line:
            close_blocks()
            continue

        if line == "---":
            close_blocks()
            out.append("<hr />")
            continue

        img_match = re.match(r"!\[([^\]]*)\]\(([^)]+)\)", line)
        if img_match:
            close_blocks()
            alt, src = img_match.groups()
            abs_src = (MD_PATH.parent / src).resolve().as_uri()
            out.append(f'<figure><img src="{abs_src}" alt="{html.escape(alt)}" /></figure>')
            continue

        if line.startswith("|") and line.endswith("|"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            if all(re.fullmatch(r":?-{3,}:?", c) for c in cells):
                table_header_done = True
                continue
            if not in_table:
                close_blocks()
                out.append("<table><thead><tr>")
                for c in cells:
                    out.append(f"<th>{inline_md(c)}</th>")
                out.append("</tr></thead><tbody>")
                in_table = True
            else:
                out.append("<tr>")
                for c in cells:
                    out.append(f"<td>{inline_md(c)}</td>")
                out.append("</tr>")
            continue

        if line.startswith(("* ", "- ")) or re.match(r"^\d+\.\s+", line):
            if not in_list:
                close_blocks()
                out.append("<ul>")
                in_list = True
            content = re.sub(r"^(\*|-|\d+\.)\s+", "", line)
            out.append(f"<li>{inline_md(content)}</li>")
            continue

        close_blocks()
        if line.startswith("### "):
            out.append(f"<h3>{inline_md(line[4:])}</h3>")
        elif line.startswith("## "):
            out.append(f"<h2>{inline_md(line[3:])}</h2>")
        elif line.startswith("# "):
            out.append(f"<h1>{inline_md(line[2:])}</h1>")
        else:
            out.append(f"<p>{inline_md(line)}</p>")

    close_blocks()
    return "\n".join(out)


CSS = """
@page { size: letter; margin: 0.55in 0.55in; }
body {
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif;
  color: #1f2328;
  font-size: 9.5pt;
  line-height: 1.42;
  max-width: 100%;
  margin: 0;
}
h1 { font-size: 16pt; margin: 0 0 6px 0; color: #0b2545; border-bottom: 2px solid #0b2545; padding-bottom: 4px; }
h2 { font-size: 11.5pt; margin: 14px 0 5px 0; color: #0b2545; border-bottom: 1px solid #d0d7de; padding-bottom: 2px; page-break-after: avoid; }
h3 { font-size: 10pt; margin: 10px 0 4px 0; color: #1f2328; page-break-after: avoid; }
p { margin: 4px 0 6px 0; }
ul { margin: 4px 0 8px 18px; padding: 0; }
li { margin: 2px 0; }
hr { border: none; border-top: 1px solid #d8dee4; margin: 10px 0; }
code {
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: 8.3pt;
  background: #f3f4f6;
  padding: 1px 3px;
  border-radius: 3px;
}
table {
  width: 100%;
  border-collapse: collapse;
  margin: 6px 0 10px 0;
  font-size: 8.2pt;
  page-break-inside: avoid;
}
th, td {
  border: 1px solid #d0d7de;
  padding: 4px 6px;
  text-align: left;
  vertical-align: top;
}
th { background: #f6f8fa; font-weight: 600; color: #0b2545; }
figure { margin: 8px 0 10px 0; text-align: center; page-break-inside: avoid; }
figure img { width: 100%; max-height: 4.1in; object-fit: contain; border: 1px solid #e1e4e8; border-radius: 4px; }
"""


def find_chrome() -> str | None:
    candidates = [
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
        "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
        shutil.which("google-chrome"),
        shutil.which("chromium"),
    ]
    for c in candidates:
        if c and Path(c).exists():
            return c
    return None


def main() -> None:
    body = md_to_html_body(MD_PATH.read_text(encoding="utf-8"))
    doc = f"<!doctype html><html><head><meta charset='utf-8'><title>IO Assessment</title><style>{CSS}</style></head><body>{body}</body></html>"
    HTML_PATH.write_text(doc, encoding="utf-8")
    print(f"[html] Wrote {HTML_PATH.relative_to(ROOT)}")

    chrome = find_chrome()
    if not chrome:
        print("[warn] No Chrome/Brave binary found. Open report/ASSESSMENT.html and Print -> Save as PDF.")
        return

    cmd = [
        chrome,
        "--headless",
        "--disable-gpu",
        "--no-pdf-header-footer",
        f"--print-to-pdf={PDF_PATH}",
        HTML_PATH.resolve().as_uri(),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode == 0 and PDF_PATH.exists():
        print(f"[pdf]  Wrote {PDF_PATH.relative_to(ROOT)} ({PDF_PATH.stat().st_size:,} bytes)")
    else:
        print(f"[warn] Chrome PDF export failed: {res.stderr.strip()}")


if __name__ == "__main__":
    main()

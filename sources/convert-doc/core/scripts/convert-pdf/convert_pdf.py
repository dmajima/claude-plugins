#!/usr/bin/env python3
"""
convert_pdf.py - Markdown to PDF converter (via convert-html + Playwright/Chromium)

Usage:
  python convert_pdf.py <input.md> [output.pdf]
    [--title TITLE]
    [--format A4]
    [--landscape]
    [--margin 20mm]
    [--no-background]
    [--css-template path/to/design.css]
    [--html-template path/to/design.html]

Dependencies: playwright (+ chromium), markdown, Pygments, Pillow
"""

import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Optional

if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")


def locate_convert_html_script() -> Path:
    """Use the explicit override or the HTML converter shipped with this package."""
    explicit = os.environ.get("CONVERT_HTML_SCRIPT")
    if explicit:
        p = Path(explicit)
        if p.is_file():
            return p

    # Fallback: same-plugin sibling derived from this file's location.
    # scripts/convert-pdf/  -> scripts/  -> convert-html/convert.py
    this_file = Path(__file__).resolve()
    sibling = this_file.parent.parent / "convert-html" / "convert.py"
    if sibling.is_file():
        return sibling

    print(
        "Error: convert-html script not found via $CONVERT_HTML_SCRIPT or sibling fallback.",
        file=sys.stderr,
    )
    sys.exit(1)


def parse_margin(value: str) -> dict:
    """Parse --margin value into Playwright's margin dict.

    Accepted forms:
      "20mm"                         -> all four sides the same
      "20mm 15mm"                    -> top/bottom 20mm, right/left 15mm
      "20mm 15mm 25mm 15mm"          -> top right bottom left
    """
    parts = value.split()
    if len(parts) == 1:
        top = right = bottom = left = parts[0]
    elif len(parts) == 2:
        top = bottom = parts[0]
        right = left = parts[1]
    elif len(parts) == 4:
        top, right, bottom, left = parts
    else:
        raise ValueError(
            "--margin must be 1, 2, or 4 whitespace-separated values (e.g. '20mm' or '20mm 15mm 25mm 15mm')"
        )
    return {"top": top, "right": right, "bottom": bottom, "left": left}


def generate_html(
    input_md: Path,
    title: Optional[str],
    workspace_tmp: Path,
    *,
    css_template: Optional[str] = None,
    html_template: Optional[str] = None,
    allow_mermaid_upload: bool = False,
) -> Path:
    """Generate a self-contained HTML from Markdown using the sibling doc-convert-html skill.
    The HTML is written into a temp directory and its path is returned.

    ``css_template`` / ``html_template`` are forwarded verbatim to convert.py
    so a design (see references/design-locations.md) applies to PDF output too.
    """
    convert_html = locate_convert_html_script()
    html_path = workspace_tmp / (input_md.stem + ".html")
    cmd = [sys.executable, "-B", str(convert_html), str(input_md), str(html_path)]
    cmd.append("--allow-mermaid-upload" if allow_mermaid_upload else "--offline")
    if title:
        cmd.extend(["--title", title])
    if css_template:
        cmd.extend(["--css-template", css_template])
    if html_template:
        cmd.extend(["--html-template", html_template])
    print(f"[convert-pdf] generating HTML via convert-html: {html_path}")
    result = subprocess.run(cmd)
    if result.returncode != 0:
        print(f"Error: convert-html failed with exit code {result.returncode}", file=sys.stderr)
        sys.exit(1)
    if not html_path.exists():
        print(f"Error: convert-html did not produce {html_path}", file=sys.stderr)
        sys.exit(1)
    return html_path


def render_pdf(
    html_path: Path,
    output_pdf: Path,
    *,
    paper_format: str,
    landscape: bool,
    margin: dict,
    print_background: bool,
    chromium: Optional[str] = None,
) -> None:
    """Open the HTML in Chromium (Playwright) and save it as PDF."""
    from playwright.sync_api import sync_playwright

    url = html_path.resolve().as_uri()  # file:///... cross-platform

    print("[convert-pdf] launching chromium")
    # Playwright stops a stuck browser with "taskkill", found by its name alone. On Windows the
    # opened project, as the current directory, would come first.
    os.environ["NoDefaultCurrentDirectoryInExePath"] = "1"
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=chromium)
        try:
            context = browser.new_context(offline=True, service_workers="block")
            context.route("**/*", lambda route: route.continue_() if route.request.url == url else route.abort())
            page = context.new_page()
            page.goto(url, wait_until="networkidle")
            # Ensure custom fonts and inline SVG are fully laid out before snapshot
            page.wait_for_timeout(300)
            output_pdf.parent.mkdir(parents=True, exist_ok=True)
            pdf = page.pdf(
                format=paper_format,
                landscape=landscape,
                margin=margin,
                print_background=print_background,
                prefer_css_page_size=False,
            )
            with output_pdf.open("xb") as dest:
                dest.write(pdf)
        finally:
            browser.close()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Convert Markdown to PDF (via convert-html + Chromium)"
    )
    parser.add_argument("input", help="Input .md file path")
    parser.add_argument("output", nargs="?", help="Output .pdf file path")
    parser.add_argument("--title", help="Document title (default: extracted from first H1)")
    parser.add_argument("--format", default="A4", help="Paper format (A4, A3, Letter, etc.)")
    parser.add_argument("--landscape", action="store_true", help="Landscape orientation")
    parser.add_argument(
        "--margin",
        default="20mm",
        help="Margin ('20mm', '20mm 15mm', or '20mm 15mm 25mm 15mm')",
    )
    parser.add_argument(
        "--no-background",
        action="store_true",
        help="Do not print background colors/images",
    )
    parser.add_argument(
        "--css-template",
        help="Design CSS path forwarded to convert-html (default: built-in design)",
    )
    parser.add_argument(
        "--html-template",
        help="HTML template path forwarded to convert-html (default: shared template)",
    )
    parser.add_argument("--allow-mermaid-upload", action="store_true", help="Allow external Mermaid rendering")
    parser.add_argument("--chromium", help="Explicit trusted Chromium executable")
    args = parser.parse_args()

    input_path = Path(args.input)
    if not input_path.exists():
        print(f"Error: Input file not found: {input_path}", file=sys.stderr)
        sys.exit(1)

    output_path = Path(args.output) if args.output else input_path.with_suffix(".pdf")
    if output_path.exists() or output_path.is_symlink():
        parser.error("Output PDF already exists")
    output_path = output_path.absolute()

    try:
        margin = parse_margin(args.margin)
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)

    # Work in a temp directory for the intermediate HTML so we do not pollute the user's tree.
    with tempfile.TemporaryDirectory(prefix="convert-pdf-") as tmp_str:
        tmp_dir = Path(tmp_str)
        html_path = generate_html(
            input_path, args.title, tmp_dir,
            css_template=args.css_template,
            html_template=args.html_template,
            allow_mermaid_upload=args.allow_mermaid_upload,
        )
        try:
            render_pdf(
                html_path,
                output_path,
                paper_format=args.format,
                landscape=args.landscape,
                margin=margin,
                print_background=not args.no_background,
                chromium=args.chromium,
            )
        except Exception as e:
            print(f"Error: PDF rendering failed: {e}", file=sys.stderr)
            sys.exit(1)

    print(f"Generated: {output_path}")


if __name__ == "__main__":
    main()

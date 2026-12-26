"""Check document paths before resolution, including missing targets and Windows junctions."""
import re
import stat
from pathlib import Path, PureWindowsPath
from urllib.parse import unquote


# Match the escapes produced by convert_from_pptx._escape_md_link_text.
MARKDOWN_IMAGE_RE = re.compile(r"!\[((?:\\.|[^\]\\\r\n])*)\]\(([^)\r\n]+)\)")


def image_alt(text: str) -> str:
    """Undo Markdown escapes in alt text without changing literal backslashes."""
    return re.sub(r"\\([\\\[\]()])", r"\1", text)


def resolve_local_image(base: Path, src: str) -> Path:
    """Decode a local Markdown reference once, then check it before file access."""
    name = unquote(src, errors="strict")
    relative = PureWindowsPath(name)
    if relative.anchor or ":" in name or ".." in relative.parts or "\0" in name:
        raise ValueError("Not a local relative image path")
    path = base / name
    reject_links(path)
    path = path.resolve(strict=True)
    if not path.is_relative_to(base.resolve()) or not path.is_file():
        raise ValueError("Invalid image path")
    return path


def reject_links(path: Path) -> None:
    absolute = path.absolute()
    for item in (*reversed(absolute.parents), absolute):
        if item.is_symlink():
            raise ValueError(f"Refusing to write through symlink: {item}")
        try:
            info = item.lstat()
        except FileNotFoundError:
            continue
        if getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError(f"Refusing to use reparse point: {item}")
        if stat.S_ISREG(info.st_mode) and info.st_nlink > 1:
            raise ValueError(f"Refusing to use hard link: {item}")


def check_output(path: Path, *inputs: Path, replace: bool = False) -> None:
    reject_links(path)
    if path.exists():
        if any(path.samefile(source) for source in inputs):
            raise ValueError(f"Output overlaps an input: {path}")
        if not path.is_file() or not replace:
            raise ValueError(f"Output already exists: {path}")

"""Private UTF-8 archive backend for the staged files in archive-evidence.mjs."""
import sys
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

from pathlib import Path
from shutil import copyfileobj
import tarfile
import zipfile


def main(name, phase):
    if sys.prefix == sys.base_prefix or name not in ("evidence.zip", "evidence.tar.gz"):
        raise ValueError("Expected a virtual environment and a supported format")
    source = Path("input")
    files = {}
    for item in sorted(source.rglob("*")):
        if item.is_symlink() or not (item.is_file() or item.is_dir()):
            raise ValueError("Unexpected staged entry")
        files[item.relative_to(source).as_posix()] = item

    if phase == "create":
        if name.endswith(".zip"):
            with zipfile.ZipFile(name, "x", zipfile.ZIP_DEFLATED) as archive:
                for key, item in files.items():
                    archive.write(item, key)
        else:
            with tarfile.open(name, "x:gz", format=tarfile.PAX_FORMAT, encoding="utf-8") as archive:
                for key, item in files.items():
                    archive.add(item, key, recursive=False)
        return

    if phase != "verify":
        raise ValueError("Unknown archive step")

    # Only write paths derived from the original staging area. Never use a
    # member-supplied path or follow an archive link when reading back bytes.
    def restore(key, directory, size, reader):
        item = files.pop(key)
        if item.is_dir() != directory or not directory and item.stat().st_size != size:
            raise ValueError("Archive entry mismatch")
        dest = Path("verify") / item.relative_to(source)
        if directory:
            dest.mkdir()
        else:
            with reader() as src, dest.open("xb") as dst:
                copyfileobj(src, dst)

    if name.endswith(".zip"):
        with zipfile.ZipFile(name) as archive:
            for member in archive.infolist():
                restore(member.filename.removesuffix("/"), member.is_dir(), member.file_size,
                        lambda m=member: archive.open(m))
    else:
        with tarfile.open(name, "r:gz", encoding="utf-8") as archive:
            for member in archive:
                if not (member.isfile() or member.isdir()):
                    raise ValueError("Unexpected tar entry")
                restore(member.name, member.isdir(), member.size, lambda m=member: archive.extractfile(m))
    if files:
        raise ValueError("Incomplete archive")


if __name__ == "__main__":
    main(*sys.argv[1:])

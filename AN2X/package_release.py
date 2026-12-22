"""Create a clean Windows release ZIP without user data or credentials."""

from __future__ import annotations

import hashlib
import shutil
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

PROJECT = Path(__file__).resolve().parent
OUTPUTS = PROJECT.parent
EXE = PROJECT / "AN2X.exe"
DIRECT_EXE = OUTPUTS / "AN2X.exe"
ARCHIVE = OUTPUTS / "AN2X-v0.6.0-Windows.zip"
EXCLUDED_DIRS = {
    ".venv", "work", "build", "dist", "__pycache__", ".pytest_cache",
    ".mypy_cache", "data",
}
QUICKSTART = """AN2X v0.6.0 — Windows quick start

1. Extract the ZIP.
2. Run AN2X.exe.
3. If AN2X asks for a provider, open Provider Settings, choose a provider,
   enter its API key and model, then select Test connection and Save settings.
4. Settings and chat history are stored in %LOCALAPPDATA%\\AN2X.

The source project and Windows build script are included. Microsoft Edge
WebView2 Runtime is required and is available on most supported Windows PCs.
Voice features depend on WebView2 and installed Windows speech services.
"""


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    if not EXE.is_file():
        raise SystemExit(f"Build the executable first: {EXE}")

    shutil.copy2(EXE, DIRECT_EXE)
    with ZipFile(ARCHIVE, "w", ZIP_DEFLATED, compresslevel=6) as release:
        release.write(EXE, "AN2X/AN2X.exe")
        for path in sorted(PROJECT.rglob("*")):
            if not path.is_file():
                continue
            relative = path.relative_to(PROJECT)
            if any(part in EXCLUDED_DIRS for part in relative.parts):
                continue
            if relative.name == ".env" or relative.as_posix() == "AN2X.exe":
                continue
            if any(part.startswith(".") and part != ".gitignore" for part in relative.parts):
                continue
            release.write(path, "AN2X/" + relative.as_posix())
        release.writestr("AN2X/QUICKSTART.txt", QUICKSTART)

    with ZipFile(ARCHIVE) as release:
        names = release.namelist()
        private_entries = [
            name for name in names
            if name.startswith("AN2X/.env")
            or name.startswith("AN2X/data/")
            or "/.venv/" in name
        ]
    print(f"EXE: {DIRECT_EXE} ({DIRECT_EXE.stat().st_size:,} bytes)")
    print(f"SHA-256: {sha256(DIRECT_EXE)}")
    print(f"ZIP: {ARCHIVE} ({ARCHIVE.stat().st_size:,} bytes; {len(names)} files)")
    print(f"Private/config entries in ZIP: {private_entries}")
    print(f"Copied executable matches build: {sha256(EXE) == sha256(DIRECT_EXE)}")

if __name__ == "__main__":
    main()

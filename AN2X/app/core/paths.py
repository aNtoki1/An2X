"""Stable data paths for source runs and packaged Windows builds."""

from pathlib import Path
import os
import shutil
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[2]
IS_FROZEN = bool(getattr(sys, "frozen", False))

if IS_FROZEN:
    local_app_data = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    APP_DATA_ROOT = local_app_data / "AN2X"
    APP_DATA_ROOT.mkdir(parents=True, exist_ok=True)
    ENV_FILE = APP_DATA_ROOT / ".env"
    DATABASE_FILE = APP_DATA_ROOT / "data" / "an2x.sqlite3"

    # The standalone EXE is built beside the existing source project. On its
    # first run, carry the locally configured provider key and chat database
    # into the normal per-user app-data location without bundling secrets.
    executable_dir = Path(sys.executable).resolve().parent
    source_env = executable_dir / ".env"
    source_database = executable_dir / "data" / "an2x.sqlite3"
    if not ENV_FILE.exists() and source_env.is_file():
        shutil.copy2(source_env, ENV_FILE)
    if not DATABASE_FILE.exists() and source_database.is_file():
        DATABASE_FILE.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_database, DATABASE_FILE)

    DEFAULT_WORKSPACE = Path.home() / "Documents" / "AN2X-Workspace"
    DEFAULT_WORKSPACE.mkdir(parents=True, exist_ok=True)
else:
    APP_DATA_ROOT = PROJECT_ROOT
    ENV_FILE = PROJECT_ROOT / ".env"
    DATABASE_FILE = PROJECT_ROOT / "data" / "an2x.sqlite3"
    DEFAULT_WORKSPACE = PROJECT_ROOT

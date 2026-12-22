"""Workspace browsing and approval-gated source edits."""

from __future__ import annotations

import difflib
import hashlib
import os
from pathlib import Path
from pathlib import PurePosixPath

ALLOWED_EXTENSIONS = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".css", ".html", ".md", ".json",
    ".toml", ".yaml", ".yml", ".txt", ".rs", ".ps1", ".sh", ".svg", ".sql",
}
BLOCKED_PARTS = {".git", ".venv", "venv", "node_modules", "__pycache__", "data"}
MAX_FILE_BYTES = 250_000
MAX_CONTEXT_BYTES = 120_000
MAX_TOTAL_PROPOSAL_BYTES = 500_000
MAX_PROPOSAL_FILES = 5


def resolve_workspace_path(root: Path, relative_path: str) -> Path:
    if not isinstance(relative_path, str) or not relative_path.strip() or "\x00" in relative_path:
        raise ValueError("Choose a valid project-relative file path.")
    normalized = relative_path.replace("\\", "/")
    pure = PurePosixPath(normalized)
    if pure.is_absolute() or any(part in {"", ".", ".."} or ":" in part for part in pure.parts):
        raise ValueError("File path must stay inside the configured workspace.")
    if any(part.casefold() in BLOCKED_PARTS for part in pure.parts):
        raise ValueError("This workspace path is protected.")
    if pure.name.casefold().startswith(".env") and pure.name.casefold() != ".env.example":
        raise ValueError("Environment secret files are not accessible to the coding agent.")
    if pure.suffix.lower() not in ALLOWED_EXTENSIONS and pure.name != ".env.example":
        raise ValueError("This file type is not enabled in the coding workspace.")

    workspace = root.resolve()
    candidate = workspace.joinpath(*pure.parts)
    current = workspace
    for part in pure.parts:
        current = current / part
        if current.exists() and current.is_symlink():
            raise ValueError("Symbolic links are not enabled in the coding workspace.")
    resolved = candidate.resolve(strict=False)
    try:
        resolved.relative_to(workspace)
    except ValueError as exc:
        raise ValueError("File path must stay inside the configured workspace.") from exc
    return candidate


def list_workspace_files(root: Path, limit: int = 500) -> list[dict[str, int | str]]:
    workspace = root.resolve()
    results = []
    for current, dirs, filenames in os.walk(workspace, followlinks=False):
        dirs[:] = [name for name in dirs if name.casefold() not in BLOCKED_PARTS and not name.startswith(".")]
        for filename in filenames:
            path = Path(current) / filename
            relative = path.relative_to(workspace).as_posix()
            if filename.casefold().startswith(".env") and filename.casefold() != ".env.example":
                continue
            if path.suffix.lower() not in ALLOWED_EXTENSIONS and filename != ".env.example":
                continue
            try:
                if path.is_symlink() or path.stat().st_size > MAX_FILE_BYTES:
                    continue
                results.append({"path": relative, "size": path.stat().st_size})
            except OSError:
                continue
            if len(results) >= limit:
                return sorted(results, key=lambda item: str(item["path"]).casefold())
    return sorted(results, key=lambda item: str(item["path"]).casefold())


def read_workspace_files(root: Path, paths: list[str]) -> dict[str, str]:
    if len(paths) > MAX_PROPOSAL_FILES:
        raise ValueError(f"Select at most {MAX_PROPOSAL_FILES} context files.")
    result = {}
    total_bytes = 0
    for relative in paths:
        path = resolve_workspace_path(root, relative)
        if not path.exists() or not path.is_file():
            raise ValueError(f"Selected file does not exist: {relative}")
        if path.stat().st_size > MAX_FILE_BYTES:
            raise ValueError(f"Selected file is too large: {relative}")
        try:
            content_bytes = path.read_bytes()
            total_bytes += len(content_bytes)
            if total_bytes > MAX_CONTEXT_BYTES:
                raise ValueError(f"Selected context files exceed the {MAX_CONTEXT_BYTES}-byte total limit.")
            result[PurePosixPath(relative.replace("\\", "/")).as_posix()] = content_bytes.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError(f"Selected file is not UTF-8 text: {relative}") from exc
    return result


def make_edit(root: Path, relative_path: str, new_content: str, context_paths: set[str]) -> dict[str, str | None]:
    if not isinstance(new_content, str) or "\x00" in new_content:
        raise ValueError("Generated file content must be plain UTF-8 text.")
    encoded = new_content.encode("utf-8")
    if len(encoded) > MAX_FILE_BYTES:
        raise ValueError(f"Generated file exceeds the {MAX_FILE_BYTES}-byte limit.")
    path = resolve_workspace_path(root, relative_path)
    normalized = PurePosixPath(relative_path.replace("\\", "/")).as_posix()
    exists = path.exists()
    if exists and normalized not in context_paths:
        raise ValueError(f"Existing files must be selected as context before editing: {normalized}")
    before = ""
    before_hash: str | None = None
    if exists:
        if not path.is_file() or path.stat().st_size > MAX_FILE_BYTES:
            raise ValueError(f"Existing file cannot be edited: {normalized}")
        before_bytes = path.read_bytes()
        try:
            before = before_bytes.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError(f"Existing file is not UTF-8 text: {normalized}") from exc
        before_hash = hashlib.sha256(before_bytes).hexdigest()
    diff = "".join(difflib.unified_diff(
        before.splitlines(keepends=True), new_content.splitlines(keepends=True),
        fromfile=f"a/{normalized}" if exists else "/dev/null",
        tofile=f"b/{normalized}",
    ))
    return {
        "path": normalized,
        "content": new_content,
        "before_hash": before_hash,
        "diff": diff[:40_000],
    }


def apply_approved_edits(root: Path, edits: list[dict[str, str | None]], context_paths: set[str]) -> list[str]:
    """Recheck every path and snapshot before writing any proposed files."""
    if not edits or len(edits) > MAX_PROPOSAL_FILES:
        raise ValueError("Proposal must contain between one and five file changes.")
    prepared: list[tuple[Path, bytes, Path | None]] = []
    total_bytes = 0
    for edit in edits:
        path = resolve_workspace_path(root, str(edit["path"]))
        normalized = PurePosixPath(str(edit["path"]).replace("\\", "/")).as_posix()
        current_hash = None
        if path.exists():
            if normalized not in context_paths:
                raise ValueError(f"Existing files must be selected before editing: {normalized}")
            current_hash = hashlib.sha256(path.read_bytes()).hexdigest()
        if current_hash != edit.get("before_hash"):
            raise ValueError(f"File changed since the proposal was created: {normalized}")
        content = str(edit["content"]).encode("utf-8")
        if len(content) > MAX_FILE_BYTES:
            raise ValueError(f"Generated file exceeds the size limit: {normalized}")
        total_bytes += len(content)
        if total_bytes > MAX_TOTAL_PROPOSAL_BYTES:
            raise ValueError(f"Generated files exceed the {MAX_TOTAL_PROPOSAL_BYTES}-byte total limit.")
        prepared.append((path, content, None))

    # Recheck all snapshots before beginning writes to avoid partial work after a stale file.
    for (path, _content, _tmp), edit in zip(prepared, edits):
        now_hash = hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None
        if now_hash != edit.get("before_hash"):
            raise ValueError(f"File changed before apply: {edit['path']}")

    temporary_files: list[tuple[Path, Path]] = []
    try:
        for path, content, _ in prepared:
            path.parent.mkdir(parents=True, exist_ok=True)
            temp_path = path.with_name(path.name + ".an2x-tmp")
            if temp_path.exists():
                raise ValueError(f"A temporary file already exists beside {path.name}.")
            with temp_path.open("xb") as stream:
                stream.write(content)
                stream.flush()
                os.fsync(stream.fileno())
            temporary_files.append((temp_path, path))
        for temp_path, path in temporary_files:
            os.replace(temp_path, path)
    except Exception:
        for temp_path, _ in temporary_files:
            try:
                temp_path.unlink(missing_ok=True)
            except OSError:
                pass
        raise
    return [str(edit["path"]) for edit in edits]

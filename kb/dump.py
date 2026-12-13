"""Local notebook capture and read-only development proposals."""

from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

DUMP_DIR = Path(".atlas/dumps")
# Explicit selection prevents OpenCode from substituting a different provider.
# Keep in sync with .opencode/agents/atlas-dump.md.
_DEVELOP_MODEL = "openai/gpt-6-luna#medium"
_STAMP = "%Y%m%dT%H%M%S%fZ"
_FILENAME = re.compile(r"(\d{8}T\d{12}Z)-([a-f0-9]{8})\.ipynb")
_RECENT_LIMIT = 10


class DumpError(Exception):
    """An inbox operation could not finish."""


@dataclass(frozen=True)
class Dump:
    path: Path
    id: str
    created: datetime

    def preview(self) -> str | None:
        """Return the first nonblank source line, not any cell's outputs."""
        try:
            notebook = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise DumpError(f"Could not read notebook {self.path.name}: {exc}") from exc
        if not isinstance(notebook, dict) or not isinstance(notebook.get("cells"), list):
            raise DumpError(f"Invalid notebook: {self.path.name}")
        for cell in notebook["cells"]:
            if not isinstance(cell, dict):
                continue
            source = cell.get("source")
            if isinstance(source, list):
                source = "".join(part for part in source if isinstance(part, str))
            if isinstance(source, str):
                for line in source.splitlines():
                    preview = "".join(char for char in line.strip() if char.isprintable())
                    if preview:
                        return preview if len(preview) <= 80 else preview[:79] + "…"
        return None


def _dumps(root: Path) -> list[Dump]:
    entries = []
    for path in sorted((root / DUMP_DIR).glob("*.ipynb"), reverse=True):
        match = _FILENAME.fullmatch(path.name)
        if match is None or path.is_symlink() or not path.is_file():
            continue
        stamp, dump_id = match.groups()
        try:
            created = datetime.strptime(stamp, _STAMP).replace(tzinfo=UTC)
        except ValueError:
            continue
        entries.append(Dump(path, dump_id, created))
    return entries


def capture_dump(root: Path) -> Dump:
    """Create a notebook with one blank Markdown cell and no Atlas metadata."""
    directory = root / DUMP_DIR
    directory.mkdir(parents=True, exist_ok=True)
    existing_ids = {entry.id for entry in _dumps(root)}
    notebook = {
        "cells": [{"cell_type": "markdown", "id": "dump", "metadata": {}, "source": []}],
        "metadata": {},
        "nbformat": 4,
        "nbformat_minor": 5,
    }
    while True:
        created = datetime.now(UTC)
        dump_id = uuid4().hex[:8]
        if dump_id in existing_ids:
            continue
        path = directory / f"{created.strftime(_STAMP)}-{dump_id}.ipynb"
        try:
            with path.open("x", encoding="utf-8") as file:
                file.write(json.dumps(notebook, indent=1) + "\n")
        except FileExistsError:
            continue
        return Dump(path, dump_id, created)


def list_dumps(root: Path) -> list[tuple[Dump, str]]:
    rows = []
    for entry in _dumps(root)[:_RECENT_LIMIT]:
        try:
            preview = entry.preview() or "(empty)"
        except DumpError:
            preview = "(unreadable notebook)"
        rows.append((entry, preview))
    return rows


def select_dump(root: Path, dump_id: str | None = None) -> Dump:
    for entry in _dumps(root):
        if dump_id is not None and entry.id != dump_id:
            continue
        try:
            preview = entry.preview()
        except DumpError as exc:
            raise DumpError(
                f"Could not open dump {entry.id}. Re-save it or select another ID with `kb dump develop <id>`."
            ) from exc
        if preview is not None:
            return entry
        if dump_id is not None:
            raise DumpError(f"Dump {dump_id} is empty. Save something in it first.")
    if dump_id is not None:
        raise DumpError(f"No dump with ID {dump_id!r}. Run `kb dump ls` to see recent dumps.")
    raise DumpError("No non-empty saved dumps yet. Run `kb dump`, write something, and save it.")


def _final_reply(stdout: str) -> str:
    """Read the text from the final completed OpenCode step, not tool-step chatter."""
    parts: list[str] = []
    final = ""
    for line in stdout.splitlines():
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except ValueError:
            return ""
        if not isinstance(event, dict):
            return ""
        kind = event.get("type")
        part = event.get("part")
        if kind == "error":
            return ""
        if kind == "step_start":
            parts.clear()
            final = ""
        elif isinstance(part, dict):
            if kind == "text" and isinstance(part.get("text"), str):
                parts.append(part["text"])
            elif kind == "step_finish" and part.get("reason") == "stop":
                final = "\n\n".join(parts).strip()
    return final


def develop_dump(root: Path, entry: Dump) -> Path:
    """Ask OpenCode's read-only agent for a proposal and save it beside the dump."""
    notebook = entry.path.relative_to(root).as_posix()
    prompt = (
        f"Develop the attached Atlas dump, `{notebook}`. "
        "Return the reviewable Markdown proposal as your final answer. Do not edit files."
    )
    try:
        version = subprocess.run(
            ["opencode", "--version"],
            cwd=root,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        if version.returncode != 0 or not re.fullmatch(
            r"(?:opencode\s+)?v?2\.\S+", version.stdout.strip()
        ):
            raise DumpError("Dump development requires OpenCode V2 for read-only agent permissions.")
        result = subprocess.run(
            [
                "opencode", "run", "--agent", "atlas-dump", "--model", _DEVELOP_MODEL,
                "--format", "json", "--file", notebook, prompt,
            ],
            cwd=root,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            text=True,
            encoding="utf-8",
        )
    except FileNotFoundError as exc:
        raise DumpError("Install OpenCode V2 and put `opencode` on PATH to develop a dump.") from exc
    proposal = _final_reply(result.stdout)
    heading, _, body = proposal.partition("\n")
    if result.returncode != 0 or heading != "# Dump proposal" or not body.strip():
        raise DumpError("OpenCode did not return a dump proposal. Your original notebook is unchanged.")
    # Repeated runs keep earlier proposals available for comparison or editing.
    while True:
        path = entry.path.with_name(f"{entry.path.stem}-proposal-{uuid4().hex[:8]}.md")
        try:
            with path.open("x", encoding="utf-8") as file:
                file.write(proposal + "\n")
        except FileExistsError:
            continue
        return path


def open_in_vscode(path: Path) -> None:
    """Open a saved file; the caller can report its path if VS Code fails."""
    try:
        subprocess.run(["code", "--reuse-window", str(path)], check=True)
    except FileNotFoundError as exc:
        raise DumpError("VS Code's `code` command is not on PATH.") from exc
    except subprocess.CalledProcessError as exc:
        raise DumpError(f"VS Code exited with status {exc.returncode}.") from exc

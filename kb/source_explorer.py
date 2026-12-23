"""Static, offline-safe source file explorer for non-gitignored project files."""

from __future__ import annotations

import fnmatch
import html
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from kb.guide import GUIDE_CSS, GUIDE_JS, GUIDE_MARKUP
from kb.schemas import Project

MAX_INLINE_FILE_BYTES = 512 * 1024  # 512 KiB safety cap per source file
MAX_INLINE_NOTEBOOK_BYTES = 2 * 1024 * 1024  # 2 MiB cap for .ipynb with saved plots

# Always excluded from public source views regardless of .gitignore contents
_HARD_IGNORED_DIRS = frozenset(
    {
        ".git",
        ".venv",
        "venv",
        "__pycache__",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        ".ipynb_checkpoints",
        ".quarto",
        "_freeze",
        "outputs",
        "node_modules",
    }
)
_HARD_IGNORED_FILES = frozenset({".env", ".envrc", ".DS_Store", "Thumbs.db"})
_HARD_IGNORED_PREFIXES = (".env.",)

_EXT_TO_LANG = {
    ".py": "python",
    ".pyi": "python",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".json": "json",
    ".toml": "toml",
    ".md": "markdown",
    ".qmd": "markdown",
    ".sh": "bash",
    ".bash": "bash",
    ".ps1": "bash",
    ".sql": "sql",
    ".bib": "bibtex",
    ".css": "css",
    ".html": "html",
    ".js": "javascript",
    ".ts": "javascript",
    ".csv": "text",
    ".txt": "text",
    ".ipynb": "notebook",
}


@dataclass(frozen=True)
class _IgnoreRule:
    pattern: str
    negated: bool
    dir_only: bool
    anchored: bool
    has_slash: bool
    base_prefix: str  # POSIX relative dir of the .gitignore file ("" for repo root)


@dataclass(frozen=True)
class PublicFile:
    """One non-gitignored file inside a project directory."""

    rel_path: str  # POSIX path relative to project directory (e.g. "src/svd_exploration/svd.py")
    size: int
    language: str
    content: str | None  # None for binary or oversized files
    notice: str | None = None  # Explanation when content is omitted


def _glob_to_regex(pattern: str) -> re.Pattern[str]:
    """Convert a gitignore glob pattern (supporting **, *, ?, [...]) to a compiled regex."""
    i = 0
    n = len(pattern)
    out: list[str] = ["^"]
    while i < n:
        ch = pattern[i]
        if ch == "*":
            if i + 1 < n and pattern[i + 1] == "*":
                if i + 2 < n and pattern[i + 2] == "/":
                    out.append("(?:.*/)?")
                    i += 3
                else:
                    out.append(".*")
                    i += 2
            else:
                out.append("[^/]*")
                i += 1
        elif ch == "?":
            out.append("[^/]")
            i += 1
        elif ch == "[":
            j = i + 1
            if j < n and pattern[j] in {"!", "^"}:
                j += 1
            if j < n and pattern[j] == "]":
                j += 1
            while j < n and pattern[j] != "]":
                j += 1
            if j >= n:
                out.append(re.escape(ch))
                i += 1
            else:
                inner = pattern[i + 1 : j]
                if inner.startswith("!"):
                    inner = "^" + inner[1:]
                out.append(f"[{inner}]")
                i = j + 1
        else:
            out.append(re.escape(ch))
            i += 1
    out.append("$")
    return re.compile("".join(out))


def _parse_gitignore_file(path: Path, base_prefix: str) -> list[_IgnoreRule]:
    if not path.is_file():
        return []
    rules: list[_IgnoreRule] = []
    for raw_line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.rstrip("\r\n")
        if not line or line.lstrip().startswith("#"):
            continue
        # Strip unescaped trailing spaces
        line = re.sub(r"(?<!\\)[ \t]+$", "", line)
        if not line:
            continue

        negated = False
        if line.startswith("!"):
            negated = True
            line = line[1:]
        elif line.startswith(r"\#") or line.startswith(r"\!"):
            line = line[1:]

        dir_only = line.endswith("/")
        if dir_only:
            line = line.rstrip("/")
        if not line:
            continue

        anchored = line.startswith("/")
        if anchored:
            line = line.lstrip("/")
        has_slash = "/" in line
        rules.append(
            _IgnoreRule(
                pattern=line,
                negated=negated,
                dir_only=dir_only,
                anchored=anchored,
                has_slash=has_slash,
                base_prefix=base_prefix,
            )
        )
    return rules


def _rule_matches(rule: _IgnoreRule, repo_rel_posix: str, *, is_dir: bool) -> bool:
    if rule.dir_only and not is_dir:
        return False

    if rule.base_prefix:
        prefix = rule.base_prefix + "/"
        if not repo_rel_posix.startswith(prefix):
            return False
        rel = repo_rel_posix[len(prefix) :]
    else:
        rel = repo_rel_posix

    if not rule.has_slash and not rule.anchored:
        # Match against the final path segment (basename)
        basename = rel.rsplit("/", 1)[-1]
        return fnmatch.fnmatchcase(basename, rule.pattern)

    regex = _glob_to_regex(rule.pattern)
    if regex.match(rel):
        return True
    if not rule.anchored and not rule.pattern.startswith("**/"):
        # Unanchored pattern with slash still matches relative to rule's base dir (gitignore spec)
        return False
    return False


class GitIgnoreMatcher:
    """Portable .gitignore evaluator supporting root and nested .gitignore files."""

    def __init__(self, root: Path, extra_gitignore_dirs: tuple[Path, ...] = ()) -> None:
        self.root = root.resolve()
        self.rules: list[_IgnoreRule] = []
        self.rules.extend(_parse_gitignore_file(self.root / ".gitignore", ""))
        for extra_dir in extra_gitignore_dirs:
            resolved = extra_dir.resolve()
            if resolved != self.root and (resolved / ".gitignore").is_file():
                rel_base = resolved.relative_to(self.root).as_posix()
                self.rules.extend(_parse_gitignore_file(resolved / ".gitignore", rel_base))

    def is_ignored(self, path: Path, *, is_dir: bool) -> bool:
        resolved = path.resolve()
        name = resolved.name
        if is_dir and name in _HARD_IGNORED_DIRS:
            return True
        if not is_dir and (
            name in _HARD_IGNORED_FILES or any(name.startswith(p) for p in _HARD_IGNORED_PREFIXES)
        ):
            return True

        try:
            repo_rel = resolved.relative_to(self.root).as_posix()
        except ValueError:
            return False

        # Check parent directory prefixes first (if a parent dir is ignored, contents are ignored)
        parts = repo_rel.split("/")
        for depth in range(1, len(parts)):
            parent_rel = "/".join(parts[:depth])
            if parts[depth - 1] in _HARD_IGNORED_DIRS:
                return True
            if self._eval_rules(parent_rel, is_dir=True):
                return True

        return self._eval_rules(repo_rel, is_dir=is_dir)

    def _eval_rules(self, repo_rel: str, *, is_dir: bool) -> bool:
        ignored = False
        for rule in self.rules:
            if _rule_matches(rule, repo_rel, is_dir=is_dir):
                ignored = not rule.negated
        return ignored


def collect_public_project_files(
    root: Path,
    project: Project,
    *,
    max_file_bytes: int = MAX_INLINE_FILE_BYTES,
) -> list[PublicFile]:
    """Collect all non-gitignored files inside *project* sorted by POSIX relative path."""
    root = root.resolve()
    project_dir = root / project.dir_path
    if project_dir.is_symlink():
        return []
    project_dir = project_dir.resolve()
    matchers: dict[Path, GitIgnoreMatcher] = {}

    collected: list[PublicFile] = []
    for dirpath, dirnames, filenames in os.walk(project_dir):
        current_dir = Path(dirpath)
        if current_dir == project_dir or (current_dir / ".gitignore").is_file():
            ignore_dirs = tuple(
                parent for parent in reversed((current_dir, *current_dir.parents))
                if parent.is_relative_to(root)
            )
            matcher = GitIgnoreMatcher(root, extra_gitignore_dirs=ignore_dirs)
        else:
            matcher = matchers[current_dir.parent]
        matchers[current_dir] = matcher
        kept_dirs: list[str] = []
        for dname in sorted(dirnames):
            dpath = current_dir / dname
            if not dpath.is_symlink() and not matcher.is_ignored(dpath, is_dir=True):
                kept_dirs.append(dname)
        dirnames[:] = kept_dirs

        for fname in sorted(filenames):
            fpath = current_dir / fname
            if fpath.is_symlink() or matcher.is_ignored(fpath, is_dir=False):
                continue

            rel_posix = fpath.relative_to(project_dir).as_posix()
            size = fpath.stat().st_size
            lang = _EXT_TO_LANG.get(fpath.suffix.lower(), "text")
            size_cap = (
                max(max_file_bytes, MAX_INLINE_NOTEBOOK_BYTES)
                if lang == "notebook"
                else max_file_bytes
            )

            if size > size_cap:
                collected.append(
                    PublicFile(
                        rel_path=rel_posix,
                        size=size,
                        language=lang,
                        content=None,
                        notice=f"File omitted from inline viewer ({size:,} bytes exceeds {size_cap:,}-byte limit).",
                    )
                )
                continue

            raw_bytes = fpath.read_bytes()
            if b"\x00" in raw_bytes:
                collected.append(
                    PublicFile(
                        rel_path=rel_posix,
                        size=size,
                        language="binary",
                        content=None,
                        notice=f"Binary file ({size:,} bytes) cannot be previewed as text.",
                    )
                )
                continue

            try:
                text = raw_bytes.decode("utf-8")
            except UnicodeDecodeError:
                collected.append(
                    PublicFile(
                        rel_path=rel_posix,
                        size=size,
                        language="binary",
                        content=None,
                        notice=f"Non-UTF-8 file ({size:,} bytes) cannot be previewed as text.",
                    )
                )
                continue

            collected.append(
                PublicFile(
                    rel_path=rel_posix,
                    size=size,
                    language=lang,
                    content=text,
                )
            )

    collected.sort(key=lambda item: item.rel_path)
    return collected


def _safe_json_for_script_tag(payload: Any) -> str:
    """Serialize JSON safely for embedding inside an HTML <script> tag."""
    raw = json.dumps(payload, ensure_ascii=False)
    return (
        raw.replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


_EXPLORER_HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>__TITLE__ - Source Explorer</title>
  <link rel="icon" href="../../assets/favicon.svg" type="image/svg+xml" />
  <script>
  (function () {
    try {
      const kb = window.localStorage.getItem("kb-color-scheme");
      const q = window.localStorage.getItem("quarto-color-scheme");
      if (kb === "dark" || (kb !== "light" && q === "alternate")) {
        document.documentElement.dataset.theme = "dark";
      }
    } catch (e) {}
  })();
  </script>
  <style>
    :root {
      color-scheme: light;
      --bg: #ffffff;
      --bg-subtle: #f7f7f7;
      --bg-hover: #eeeeee;
      --bg-active: rgba(233, 84, 32, 0.12);
      --inset: #f7f7f7;
      --border: #dedede;
      --border-strong: #878787;
      --text: #333333;
      --text-strong: #232323;
      --muted: #626262;
      --dim: #6b6b6b;
      --link: #245fa8;
      --link-hover: #174575;
      --accent-text: #b83b12;
      --code-fg: #435063;
      --err-bg: rgba(207, 34, 46, 0.08);
      --err-fg: #cf222e;
      --tok-kw: #cf222e;
      --tok-str: #0a3069;
      --tok-com: #6e7781;
      --tok-num: #0550ae;
      --tok-key: #116329;
      --mono: ui-monospace, SFMono-Regular, "SF Mono", Menlo, Consolas, "Liberation Mono", monospace;
      --sans: system-ui, -apple-system, "Segoe UI", sans-serif;
    }
    :root[data-theme="dark"] {
      color-scheme: dark;
      --bg: #171a1e;
      --bg-subtle: #20242a;
      --bg-hover: #2b3037;
      --bg-active: rgba(233, 84, 32, 0.16);
      --inset: #20242a;
      --border: #373c43;
      --border-strong: #878a92;
      --text: #dce0e4;
      --text-strong: #f0f1f2;
      --muted: #a9b0b8;
      --dim: #a4a6ac;
      --link: #8bb9ec;
      --link-hover: #b7d6f9;
      --accent-text: #ff9c73;
      --code-fg: #c3cdda;
      --err-bg: rgba(207, 123, 106, 0.12);
      --err-fg: #e29587;
      --tok-kw: #e09bad;
      --tok-str: #c5c985;
      --tok-com: #a4a6ac;
      --tok-num: #e2b476;
      --tok-key: #9bc9c5;
    }
    * { box-sizing: border-box; }
    html, body {
      margin: 0;
      padding: 0;
      height: 100%;
      font-family: var(--sans);
      color: var(--text);
      background: var(--bg);
      -webkit-font-smoothing: antialiased;
    }
    .app {
      display: flex;
      flex-direction: column;
      height: 100vh;
      height: 100dvh;
    }
    header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      padding: 10px 16px;
      border-bottom: 1px solid var(--border);
      background: var(--bg);
      flex-shrink: 0;
    }
    .header-left {
      display: flex;
      align-items: center;
      gap: 10px;
      min-width: 0;
    }
    .brand {
      font-family: var(--sans);
      font-weight: 500;
      font-size: 16px;
      color: var(--text-strong);
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }
    .header-note {
      font-size: 12px;
      color: var(--muted);
      white-space: nowrap;
    }
    .header-links {
      display: flex;
      align-items: center;
      gap: 14px;
      font-family: var(--sans);
      font-size: 12.5px;
      flex-shrink: 0;
    }
    .header-links a {
      color: var(--link);
      text-decoration: none;
    }
    .header-links a:is(:hover, :focus-visible) { color: var(--link-hover); text-decoration: underline; }
    .header-tools {
      display: inline-flex;
      align-items: center;
      gap: 4px;
      --kb-guide-control-size: 28px;
    }
    .theme-toggle {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      width: 28px;
      height: 28px;
      padding: 0;
      border: 1px solid transparent;
      border-radius: 3px;
      background: transparent;
      color: var(--muted);
      cursor: pointer;
      transition: color 0.12s ease, background-color 0.12s ease;
    }
    .theme-toggle:hover,
    .theme-toggle:focus-visible {
      color: var(--text-strong);
      background: var(--bg-hover);
    }
    .theme-toggle:focus-visible {
      outline: 2px solid var(--link);
      outline-offset: 2px;
    }
    .theme-toggle svg {
      width: 16px;
      height: 16px;
      display: block;
    }
    .workspace {
      display: flex;
      flex: 1;
      min-height: 0;
    }
    aside {
      width: 290px;
      min-width: 210px;
      max-width: 45vw;
      border-right: 1px solid var(--border);
      background: var(--bg-subtle);
      display: flex;
      flex-direction: column;
      flex-shrink: 0;
    }
    .tree-controls {
      padding: 10px;
      border-bottom: 1px solid var(--border);
    }
    .tree-controls input {
      width: 100%;
      padding: 6px 10px;
      font-family: var(--sans);
      font-size: 12.5px;
      border: 1px solid var(--border-strong);
      border-radius: 4px;
      background: var(--bg);
      color: var(--text);
    }
    .tree-controls input::placeholder { color: var(--dim); }
    .tree-controls input:focus {
      outline: 2px solid var(--link);
      outline-offset: 1px;
    }
    .tree {
      flex: 1;
      overflow: auto;
      padding: 8px 6px 20px;
      font-size: 13px;
    }
    .tree ul {
      list-style: none;
      margin: 0;
      padding-left: 14px;
    }
    .tree > ul { padding-left: 0; }
    .tree-dir-label {
      display: flex;
      align-items: center;
      gap: 5px;
      padding: 3px 6px;
      border-radius: 2px;
      cursor: pointer;
      user-select: none;
      color: var(--muted);
      font-family: var(--sans);
      font-size: 12.5px;
    }
    .tree-dir-label:hover { background: var(--bg-hover); color: var(--text); }
    .tree-file {
      display: flex;
      align-items: center;
      gap: 6px;
      padding: 4px 8px;
      border-radius: 2px;
      cursor: pointer;
      color: var(--text);
      text-decoration: none;
      font-family: var(--sans);
      font-size: 12.5px;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }
    .tree-file:hover { background: var(--bg-hover); }
    .tree-file.active {
      background: var(--bg-active);
      color: var(--accent-text);
    }
    .caret {
      display: inline-block;
      width: 12px;
      font-size: 10px;
      color: var(--dim);
    }
    main {
      flex: 1;
      display: flex;
      flex-direction: column;
      min-width: 0;
      background: var(--bg);
    }
    .file-bar {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      padding: 8px 16px;
      border-bottom: 1px solid var(--border);
      background: var(--bg);
      flex-shrink: 0;
    }
    .filepath {
      font-family: var(--mono);
      font-size: 13px;
      font-weight: 500;
      color: var(--text-strong);
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }
    .file-actions {
      display: flex;
      align-items: center;
      gap: 10px;
      font-family: var(--mono);
      font-size: 12px;
      color: var(--muted);
      flex-shrink: 0;
    }
    .copy-control {
      position: relative;
    }
    .copy-status {
      position: absolute;
      z-index: 1;
      top: calc(100% + 8px);
      right: 0;
      padding: 3px 7px;
      border: 1px solid var(--border);
      border-radius: 4px;
      background: var(--bg);
      color: var(--text);
      white-space: nowrap;
      pointer-events: none;
    }
    .copy-status:empty { opacity: 0; }
    button.copy-btn {
      padding: 4px 10px;
      font-family: var(--sans);
      font-size: 12px;
      border: 1px solid var(--border-strong);
      border-radius: 4px;
      background: var(--bg);
      color: var(--text);
      cursor: pointer;
    }
    button.copy-btn:is(:hover, :focus-visible) { background: var(--bg-hover); color: var(--link); }
    .mode-toggle {
      position: relative;
      display: inline-flex;
      align-items: center;
      gap: 6px;
      font-family: var(--mono);
      font-size: 12px;
      color: var(--muted);
      cursor: pointer;
      user-select: none;
    }
    .mode-toggle[hidden] { display: none; }
    .mode-toggle:hover { color: var(--text); }
    .mode-toggle-icon {
      display: block;
      width: 16px;
      height: 16px;
    }
    .mode-toggle input {
      position: absolute;
      opacity: 0;
      width: 0;
      height: 0;
      margin: 0;
    }
    .toggle-track {
      position: relative;
      width: 32px;
      height: 18px;
      border-radius: 999px;
      border: 1px solid var(--border-strong);
      background: var(--inset);
      transition: background 140ms ease, border-color 140ms ease;
    }
    .toggle-track::after {
      content: "";
      position: absolute;
      top: 2px;
      left: 2px;
      width: 12px;
      height: 12px;
      border-radius: 50%;
      background: var(--muted);
      transition: transform 140ms ease, background 140ms ease;
    }
    .mode-toggle input:checked + .toggle-track {
      background: var(--link);
      border-color: var(--link);
    }
    .mode-toggle input:checked + .toggle-track::after {
      transform: translateX(14px);
      background: var(--bg);
    }
    .mode-toggle input:focus-visible + .toggle-track {
      outline: 2px solid var(--link);
      outline-offset: 2px;
    }
    .viewer {
      flex: 1;
      overflow: auto;
      padding: 0;
    }
    .code-table {
      width: 100%;
      border-collapse: collapse;
      font-family: var(--mono);
      font-size: 13px;
      line-height: 1.55;
      tab-size: 4;
    }
    .code-table tr.highlighted td { background: var(--bg-active); }
    .code-table td.ln {
      width: 1%;
      min-width: 48px;
      padding: 0 12px 0 10px;
      text-align: right;
      color: var(--dim);
      user-select: none;
      border-right: 1px solid var(--border);
      vertical-align: top;
      cursor: pointer;
    }
    .code-table td.ln:hover { color: var(--link); }
    .code-table td.code {
      padding: 0 16px;
      white-space: pre;
      color: var(--text);
    }
    .empty-state {
      padding: 32px 24px;
      color: var(--muted);
      font-family: var(--mono);
      font-size: 13px;
    }
    .tok-kw { color: var(--tok-kw); font-weight: 500; }
    .tok-str { color: var(--tok-str); }
    .tok-com { color: var(--tok-com); font-style: italic; }
    .tok-num { color: var(--tok-num); }
    .tok-key { color: var(--tok-key); }
    .nb-container {
      max-width: 960px;
      padding: 16px 20px 40px;
      display: flex;
      flex-direction: column;
      gap: 14px;
    }
    .nb-cell {
      border: 1px solid var(--border);
      border-radius: 4px;
      overflow: hidden;
      background: var(--bg-subtle);
    }
    .nb-cell-head {
      padding: 5px 12px;
      font-family: var(--mono);
      font-size: 11.5px;
      color: var(--muted);
      background: var(--inset);
      border-bottom: 1px solid var(--border);
    }
    .nb-md {
      padding: 12px 16px;
      font-size: 14px;
      line-height: 1.6;
      color: var(--text);
    }
    .nb-md h1, .nb-md h2, .nb-md h3, .nb-md h4 {
      margin: 0.4em 0;
      font-weight: 500;
      color: var(--text-strong);
    }
    .nb-md p { margin: 0.4em 0; }
    .nb-md code {
      font-family: var(--mono);
      font-size: 12.5px;
      background: var(--inset);
      color: var(--code-fg);
      border: 1px solid var(--border);
      padding: 1px 4px;
      border-radius: 3px;
    }
    .nb-md pre {
      background: var(--inset);
      border: 1px solid var(--border);
      border-radius: 4px;
      padding: 10px 12px;
      overflow: auto;
      font-family: var(--mono);
      font-size: 12.5px;
    }
    .nb-out {
      border-top: 1px solid var(--border);
      background: var(--inset);
      color: var(--text);
      padding: 10px 14px;
      font-family: var(--mono);
      font-size: 12.5px;
      white-space: pre-wrap;
      overflow-x: auto;
    }
    .nb-out.nb-err {
      background: var(--err-bg);
      color: var(--err-fg);
    }
    .nb-out img {
      max-width: 100%;
      height: auto;
      display: block;
    }
    .md-preview {
      max-width: 880px;
      padding: 24px 32px 48px;
      font-size: 15px;
      line-height: 1.65;
      color: var(--text);
    }
    .md-preview > :first-child { margin-top: 0; }
    .md-preview h1, .md-preview h2, .md-preview h3, .md-preview h4, .md-preview h5, .md-preview h6 {
      margin: 1.35em 0 0.55em;
      font-weight: 500;
      line-height: 1.3;
      color: var(--text-strong);
    }
    .md-preview h1 {
      font-size: 1.75em;
      padding-bottom: 0.3em;
      border-bottom: 1px solid var(--border);
    }
    .md-preview h2 {
      font-size: 1.35em;
      padding-bottom: 0.25em;
      border-bottom: 1px solid var(--border);
    }
    .md-preview h3 { font-size: 1.12em; }
    .md-preview p { margin: 0.7em 0; }
    .md-preview a, .nb-md a {
      color: var(--link);
      text-underline-offset: 0.14em;
    }
    .md-preview a:hover, .nb-md a:hover {
      color: var(--link-hover);
      text-decoration: underline;
    }
    .md-preview code {
      font-family: var(--mono);
      font-size: 12.5px;
      background: var(--inset);
      color: var(--code-fg);
      border: 1px solid var(--border);
      padding: 1px 5px;
      border-radius: 3px;
    }
    .md-preview a code, .nb-md a code {
      color: inherit;
    }
    .md-preview pre {
      margin: 0.9em 0;
      background: var(--inset);
      border: 1px solid var(--border);
      border-radius: 4px;
      padding: 12px 14px;
      overflow-x: auto;
      font-family: var(--mono);
      font-size: 12.5px;
      line-height: 1.55;
    }
    .md-preview pre code, .nb-md pre code {
      background: none;
      border: none;
      padding: 0;
      color: var(--text);
      font-size: inherit;
    }
    .md-preview ul, .md-preview ol, .nb-md ul, .nb-md ol {
      margin: 0.6em 0;
      padding-left: 1.65em;
    }
    .md-preview li, .nb-md li {
      margin: 0.3em 0;
    }
    .md-preview li > ul, .md-preview li > ol, .nb-md li > ul, .nb-md li > ol {
      margin: 0.25em 0 0.45em;
    }
    .md-preview blockquote, .nb-md blockquote {
      margin: 0.9em 0;
      padding: 0.2em 1em;
      border-left: 3px solid var(--border-strong);
      color: var(--muted);
    }
    .md-preview hr, .nb-md hr {
      border: none;
      border-top: 1px solid var(--border);
      margin: 1.4em 0;
    }
    .md-preview table, .nb-md table {
      border-collapse: collapse;
      margin: 0.9em 0;
      width: auto;
      max-width: 100%;
      font-size: 13.5px;
    }
    .md-preview th, .md-preview td, .nb-md th, .nb-md td {
      border: 1px solid var(--border);
      padding: 6px 12px;
      text-align: left;
    }
    .md-preview th, .nb-md th {
      background: var(--bg-subtle);
      color: var(--text-strong);
      font-weight: 600;
    }
    @media (max-width: 760px) {
      header { flex-direction: column; align-items: stretch; gap: 4px; }
      .header-left { flex-wrap: wrap; gap: 2px 10px; }
      .brand { white-space: normal; }
      .header-links { flex-wrap: wrap; gap: 10px; }
      .workspace { flex-direction: column; }
      aside { width: 100%; max-width: 100%; max-height: 30dvh; border-right: none; border-bottom: 1px solid var(--border); }
      .md-preview { padding: 16px 18px 36px; }
    }
    @media (max-width: 480px) {
      .file-bar { display: grid; grid-template-columns: minmax(0, 1fr); gap: 4px; }
      .file-actions { justify-content: flex-end; }
      .file-actions #fileStats { margin-right: auto; }
    }
__GUIDE_CSS__
  </style>
</head>
<body>
  <div class="app">
    <header>
      <div class="header-left">
        <span class="brand" title="project:__PROJECT_ID__">__TITLE__</span>
        <span class="header-note">Public files only</span>
      </div>
      <div class="header-links">
        <a href="index.html">Back to Project</a>
        <a href="../index.html">All Projects</a>
        <a href="../../index.html">Home</a>
        <div class="header-tools">
          <button id="themeToggleBtn" data-kb-guide-anchor class="theme-toggle" type="button" aria-label="Switch to dark mode" title="Switch to dark mode"></button>
        </div>
      </div>
    </header>
    <div class="workspace">
      <aside>
        <div class="tree-controls">
          <input id="filterInput" type="search" aria-label="Filter files" placeholder="Filter files..." autocomplete="off" />
        </div>
        <nav id="fileTree" class="tree" aria-label="Project public files"></nav>
      </aside>
      <main>
        <div class="file-bar">
          <div id="currentPath" class="filepath">Select a file</div>
          <div class="file-actions">
            <span id="fileStats"></span>
            <label id="previewToggle" class="mode-toggle" title="Toggle preview" hidden>
              <svg class="mode-toggle-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true">
                <path d="M2 12s3.5-6 10-6 10 6 10 6-3.5 6-10 6-10-6-10-6Z" />
                <circle cx="12" cy="12" r="2.5" />
              </svg>
              <input id="previewToggleInput" type="checkbox" role="switch" aria-label="Preview" />
              <span class="toggle-track" aria-hidden="true"></span>
            </label>
            <div class="copy-control">
              <button id="copyBtn" class="copy-btn" type="button" hidden>Copy</button>
              <span id="copyStatus" class="copy-status" role="status"></span>
            </div>
          </div>
        </div>
        <div id="viewer" class="viewer">
          <div class="empty-state">Select a file from the left sidebar to inspect its source.</div>
        </div>
      </main>
    </div>
  </div>

  __GUIDE_MARKUP__
  <script>
__GUIDE_JS__
  </script>
  <script type="application/json" id="source-data">__SOURCE_JSON__</script>
  <script>
  (function () {
    const data = JSON.parse(document.getElementById("source-data").textContent);
    const files = data.files || [];
    const byPath = new Map(files.map((f) => [f.path, f]));

    const treeEl = document.getElementById("fileTree");
    const filterEl = document.getElementById("filterInput");
    const pathEl = document.getElementById("currentPath");
    const statsEl = document.getElementById("fileStats");
    const previewToggle = document.getElementById("previewToggle");
    const previewToggleInput = document.getElementById("previewToggleInput");
    const copyBtn = document.getElementById("copyBtn");
    const copyStatus = document.getElementById("copyStatus");
    const viewerEl = document.getElementById("viewer");

    let activePath = null;
    let activeLine = null;
    let showRaw = false;
    const collapsedDirs = new Set();

    function isMarkdownPreviewable(f) {
      return Boolean(f && /\.md$/i.test(f.path));
    }

    function escapeHtml(s) {
      return s
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");
    }

    function highlightTokens(line, regex, jsonMode) {
      let out = "";
      let last = 0;
      line.replace(regex, function (...args) {
        const match = args[0];
        const offset = args[args.length - 2];
        out += escapeHtml(line.slice(last, offset));
        if (jsonMode) {
          const keyStr = args[1], valStr = args[2], kw = args[3], num = args[4];
          if (keyStr) out += '<span class="tok-key">' + escapeHtml(match) + '</span>';
          else if (valStr) out += '<span class="tok-str">' + escapeHtml(match) + '</span>';
          else if (kw) out += '<span class="tok-kw">' + escapeHtml(match) + '</span>';
          else if (num) out += '<span class="tok-num">' + escapeHtml(match) + '</span>';
          else out += escapeHtml(match);
        } else {
          const com = args[1], str = args[2], kw = args[3], num = args[4];
          if (com) out += '<span class="tok-com">' + escapeHtml(match) + '</span>';
          else if (str) out += '<span class="tok-str">' + escapeHtml(match) + '</span>';
          else if (kw) out += '<span class="tok-kw">' + escapeHtml(match) + '</span>';
          else if (num) out += '<span class="tok-num">' + escapeHtml(match) + '</span>';
          else out += escapeHtml(match);
        }
        last = offset + match.length;
        return match;
      });
      out += escapeHtml(line.slice(last));
      return out;
    }

    function highlightLine(line, lang) {
      if (lang === "python") {
        return highlightTokens(
          line,
          /(#.*$)|("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')|\b(def|class|return|import|from|as|if|elif|else|for|while|in|not|and|or|with|try|except|finally|raise|yield|lambda|pass|break|continue|True|False|None|async|await|assert|del|global|nonlocal)\b|\b(\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)\b/g,
          false
        );
      }
      if (lang === "yaml" || lang === "toml") {
        if (/^\s*#/.test(line)) return '<span class="tok-com">' + escapeHtml(line) + '</span>';
        const kv = line.match(/^(\s*[\w.-]+)(\s*[:=]\s*)(.*)$/);
        if (kv) {
          return '<span class="tok-key">' + escapeHtml(kv[1]) + '</span>' + escapeHtml(kv[2]) +
            highlightTokens(kv[3], /(#.*$)|("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')|\b(true|false|null)\b|\b(\d+(?:\.\d+)?)\b/g, false);
        }
      }
      if (lang === "json") {
        return highlightTokens(
          line,
          /("(?:\\.|[^"\\])*"(?=\s*:))|("(?:\\.|[^"\\])*")|\b(true|false|null)\b|\b(-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)\b/g,
          true
        );
      }
      if (lang === "markdown") {
        if (/^\s*#/.test(line)) return '<span class="tok-kw">' + escapeHtml(line) + '</span>';
      }
      return escapeHtml(line);
    }

    function buildTree(list) {
      const root = { name: "", path: "", dirs: new Map(), files: [] };
      for (const f of list) {
        const parts = f.path.split("/");
        let node = root;
        for (let i = 0; i < parts.length - 1; i++) {
          const part = parts[i];
          const dirPath = parts.slice(0, i + 1).join("/");
          if (!node.dirs.has(part)) {
            node.dirs.set(part, { name: part, path: dirPath, dirs: new Map(), files: [] });
          }
          node = node.dirs.get(part);
        }
        node.files.push(f);
      }
      return root;
    }

    function renderTreeNode(node, isFiltering) {
      const ul = document.createElement("ul");
      const sortedDirs = Array.from(node.dirs.values()).sort((a, b) => a.name.localeCompare(b.name));
      for (const dir of sortedDirs) {
        const li = document.createElement("li");
        const isCollapsed = !isFiltering && collapsedDirs.has(dir.path);
        const label = document.createElement("div");
        label.className = "tree-dir-label";
        label.innerHTML = '<span class="caret">' + (isCollapsed ? "&#9654;" : "&#9660;") + '</span><span>' + escapeHtml(dir.name) + '/</span>';
        label.addEventListener("click", () => {
          if (collapsedDirs.has(dir.path)) collapsedDirs.delete(dir.path);
          else collapsedDirs.add(dir.path);
          renderTree();
        });
        li.appendChild(label);
        if (!isCollapsed) {
          li.appendChild(renderTreeNode(dir, isFiltering));
        }
        ul.appendChild(li);
      }
      const sortedFiles = [...node.files].sort((a, b) => a.path.localeCompare(b.path));
      for (const f of sortedFiles) {
        const li = document.createElement("li");
        const a = document.createElement("a");
        a.className = "tree-file" + (f.path === activePath ? " active" : "");
        a.href = "#" + encodeURI(f.path);
        a.textContent = f.path.split("/").pop();
        a.title = f.path;
        a.addEventListener("click", (ev) => {
          ev.preventDefault();
          selectFile(f.path, null, true);
        });
        li.appendChild(a);
        ul.appendChild(li);
      }
      return ul;
    }

    function renderTree() {
      const q = filterEl.value.trim().toLowerCase();
      const filtered = q ? files.filter((f) => f.path.toLowerCase().includes(q)) : files;
      treeEl.innerHTML = "";
      if (!filtered.length) {
        treeEl.innerHTML = '<div class="empty-state">No matching files.</div>';
        return;
      }
      treeEl.appendChild(renderTreeNode(buildTree(filtered), Boolean(q)));
    }

    function formatBytes(n) {
      if (n < 1024) return n + " B";
      return (n / 1024).toFixed(1) + " KB";
    }

    function joinSource(src) {
      return Array.isArray(src) ? src.join("") : String(src || "");
    }

    function resolveRepoPath(baseFilePath, href) {
      const cleaned = href.replace(/\\/g, "/");
      const hashIdx = cleaned.indexOf("#");
      const rawPath = hashIdx >= 0 ? cleaned.slice(0, hashIdx) : cleaned;
      const frag = hashIdx >= 0 ? cleaned.slice(hashIdx + 1) : "";
      if (!rawPath) return null;

      const baseDir = baseFilePath && baseFilePath.includes("/")
        ? baseFilePath.slice(0, baseFilePath.lastIndexOf("/"))
        : "";
      const combined = (baseDir ? baseDir + "/" : "") + rawPath;
      const stack = [];
      for (const seg of combined.split("/")) {
        if (!seg || seg === ".") continue;
        if (seg === "..") {
          if (!stack.length) return null;
          stack.pop();
        } else {
          stack.push(seg);
        }
      }
      const resolved = stack.join("/");
      if (!byPath.has(resolved)) return null;
      const lineMatch = frag.match(/^L(\d+)$/i);
      return { path: resolved, line: lineMatch ? parseInt(lineMatch[1], 10) : null };
    }

    function applyEmphasis(escaped) {
      return escaped
        .replace(/\*\*([^*\n]+)\*\*/g, "<strong>$1</strong>")
        .replace(/(^|[^\w])__([^_\n]+)__(?=[^\w]|$)/g, "$1<strong>$2</strong>")
        .replace(/\*([^*\n]+)\*/g, "<em>$1</em>")
        .replace(/(^|[^\w])_([^_\n]+)_(?=[^\w]|$)/g, "$1<em>$2</em>")
        .replace(/~~([^~\n]+)~~/g, "<del>$1</del>");
    }

    function renderInlineMarkdown(text, baseFilePath) {
      const codeTokens = [];
      let work = text.replace(/`([^`\n]+)`/g, (_, code) => {
        const idx = codeTokens.length;
        codeTokens.push("<code>" + escapeHtml(code) + "</code>");
        return "\u0000C" + idx + "\u0000";
      });

      work = escapeHtml(work);

      const linkTokens = [];
      work = work.replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, (_, rawLabel, rawHref) => {
        const label = applyEmphasis(rawLabel);
        const decodedHref = rawHref.replace(/&amp;/g, "&");
        let rendered;
        if (/^https?:\/\//i.test(decodedHref) || /^mailto:/i.test(decodedHref)) {
          rendered = '<a href="' + escapeHtml(decodedHref) + '" target="_blank" rel="noopener noreferrer">' + label + "</a>";
        } else if (decodedHref.startsWith("#")) {
          rendered = '<a href="' + escapeHtml(decodedHref) + '">' + label + "</a>";
        } else {
          const target = resolveRepoPath(baseFilePath, decodedHref);
          if (target) {
            const hash = "#" + encodeURI(target.path) + (target.line ? ":L" + target.line : "");
            const lineAttr = target.line ? ' data-repo-line="' + target.line + '"' : "";
            rendered = '<a href="' + hash + '" data-repo-path="' + escapeHtml(target.path) + '"' + lineAttr + ">" + label + "</a>";
          } else {
            rendered = label;
          }
        }
        const idx = linkTokens.length;
        linkTokens.push(rendered);
        return "\u0000L" + idx + "\u0000";
      });

      work = applyEmphasis(work);
      work = work.replace(/\u0000L(\d+)\u0000/g, (_, i) => linkTokens[Number(i)]);
      work = work.replace(/\u0000C(\d+)\u0000/g, (_, i) => codeTokens[Number(i)]);
      return work;
    }

    function splitTableRow(line) {
      const trimmed = line.trim().replace(/^\|/, "").replace(/\|$/, "");
      return trimmed.split("|").map((cell) => cell.trim());
    }

    function isTableSeparator(line) {
      const trimmed = line.trim();
      if (!trimmed.includes("-")) return false;
      return /^\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)*\|?$/.test(trimmed);
    }

    function renderFencedCode(codeLines, langHint) {
      const normLang = (langHint || "").trim().toLowerCase();
      const langMap = { py: "python", python: "python", yml: "yaml", yaml: "yaml", toml: "toml", json: "json", md: "markdown", markdown: "markdown" };
      const mapped = langMap[normLang] || "";
      const body = mapped
        ? codeLines.map((ln) => highlightLine(ln, mapped)).join("\n")
        : escapeHtml(codeLines.join("\n"));
      return "<pre><code>" + body + "</code></pre>";
    }

    function renderSimpleMarkdown(md, baseFilePath) {
      const lines = md.replace(/\r\n/g, "\n").split("\n");
      let htmlOut = "";
      let paraBuf = [];
      const listStack = [];

      function flushPara() {
        if (!paraBuf.length) return;
        htmlOut += "<p>" + renderInlineMarkdown(paraBuf.join(" "), baseFilePath) + "</p>";
        paraBuf = [];
      }

      function closeAllLists() {
        while (listStack.length) {
          const top = listStack.pop();
          if (top.liOpen) htmlOut += "</li>";
          htmlOut += "</" + top.tag + ">";
        }
      }

      let i = 0;
      while (i < lines.length) {
        const raw = lines[i];

        const fenceMatch = raw.match(/^\s*```([^\s`]*)/);
        if (fenceMatch) {
          flushPara();
          closeAllLists();
          const langHint = fenceMatch[1] || "";
          const codeBuf = [];
          i += 1;
          while (i < lines.length && !/^\s*```\s*$/.test(lines[i])) {
            codeBuf.push(lines[i]);
            i += 1;
          }
          htmlOut += renderFencedCode(codeBuf, langHint);
          i += 1;
          continue;
        }

        if (raw.trim() === "") {
          flushPara();
          i += 1;
          continue;
        }

        const hrMatch = raw.match(/^\s*([-*_])(?:\s*\1){2,}\s*$/);
        if (hrMatch) {
          flushPara();
          closeAllLists();
          htmlOut += "<hr />";
          i += 1;
          continue;
        }

        const hMatch = raw.match(/^(#{1,6})\s+(.*)$/);
        if (hMatch) {
          flushPara();
          closeAllLists();
          const lvl = hMatch[1].length;
          htmlOut += "<h" + lvl + ">" + renderInlineMarkdown(hMatch[2].trim(), baseFilePath) + "</h" + lvl + ">";
          i += 1;
          continue;
        }

        if (/^\s*>\s?/.test(raw)) {
          flushPara();
          closeAllLists();
          const quoteLines = [];
          while (i < lines.length && /^\s*>\s?/.test(lines[i])) {
            quoteLines.push(lines[i].replace(/^\s*>\s?/, ""));
            i += 1;
          }
          htmlOut += "<blockquote>" + renderSimpleMarkdown(quoteLines.join("\n"), baseFilePath) + "</blockquote>";
          continue;
        }

        if (raw.includes("|") && i + 1 < lines.length && isTableSeparator(lines[i + 1])) {
          flushPara();
          closeAllLists();
          const headers = splitTableRow(raw);
          const aligns = splitTableRow(lines[i + 1]).map((cell) => {
            if (cell.startsWith(":") && cell.endsWith(":")) return "center";
            if (cell.endsWith(":")) return "right";
            return "left";
          });
          i += 2;
          const rows = [];
          while (i < lines.length && lines[i].trim() !== "" && lines[i].includes("|")) {
            rows.push(splitTableRow(lines[i]));
            i += 1;
          }
          let tableHtml = "<table><thead><tr>";
          for (let c = 0; c < headers.length; c++) {
            const alignAttr = aligns[c] && aligns[c] !== "left" ? ' style="text-align:' + aligns[c] + '"' : "";
            tableHtml += "<th" + alignAttr + ">" + renderInlineMarkdown(headers[c], baseFilePath) + "</th>";
          }
          tableHtml += "</tr></thead><tbody>";
          for (const row of rows) {
            tableHtml += "<tr>";
            for (let c = 0; c < headers.length; c++) {
              const alignAttr = aligns[c] && aligns[c] !== "left" ? ' style="text-align:' + aligns[c] + '"' : "";
              tableHtml += "<td" + alignAttr + ">" + renderInlineMarkdown(row[c] || "", baseFilePath) + "</td>";
            }
            tableHtml += "</tr>";
          }
          tableHtml += "</tbody></table>";
          htmlOut += tableHtml;
          continue;
        }

        const ulMatch = raw.match(/^(\s*)[-*+]\s+(.*)$/);
        const olMatch = raw.match(/^(\s*)\d+\.\s+(.*)$/);
        if (ulMatch || olMatch) {
          flushPara();
          const indent = (ulMatch ? ulMatch[1] : olMatch[1]).replace(/\t/g, "  ").length;
          const tag = ulMatch ? "ul" : "ol";
          const content = ulMatch ? ulMatch[2] : olMatch[2];

          if (!listStack.length) {
            htmlOut += "<" + tag + ">";
            listStack.push({ tag, indent, liOpen: false });
          } else if (indent > listStack[listStack.length - 1].indent) {
            htmlOut += "<" + tag + ">";
            listStack.push({ tag, indent, liOpen: false });
          } else {
            while (listStack.length > 1 && indent < listStack[listStack.length - 1].indent) {
              const popped = listStack.pop();
              if (popped.liOpen) htmlOut += "</li>";
              htmlOut += "</" + popped.tag + ">";
            }
            const top = listStack[listStack.length - 1];
            if (top.tag !== tag) {
              if (top.liOpen) htmlOut += "</li>";
              htmlOut += "</" + top.tag + ">";
              listStack.pop();
              htmlOut += "<" + tag + ">";
              listStack.push({ tag, indent, liOpen: false });
            }
          }

          const current = listStack[listStack.length - 1];
          if (current.liOpen) htmlOut += "</li>";
          htmlOut += "<li>" + renderInlineMarkdown(content, baseFilePath);
          current.liOpen = true;
          i += 1;
          continue;
        }

        closeAllLists();
        paraBuf.push(raw.trim());
        i += 1;
      }

      flushPara();
      closeAllLists();
      return htmlOut || "<p></p>";
    }

    function renderMarkdownPreview(f) {
      const lines = f.content.replace(/\r\n/g, "\n").split("\n");
      statsEl.textContent = lines.length + " lines | " + formatBytes(f.size) + " | markdown";

      const wrap = document.createElement("article");
      wrap.className = "md-preview";
      wrap.innerHTML = renderSimpleMarkdown(f.content, f.path);

      viewerEl.innerHTML = "";
      viewerEl.appendChild(wrap);
      viewerEl.scrollTop = 0;
    }

    function renderCodeLines(text, lang, interactiveFilePath) {
      const lines = text.replace(/\r\n/g, "\n").split("\n");
      const table = document.createElement("table");
      table.className = "code-table";
      const tbody = document.createElement("tbody");
      for (let i = 0; i < lines.length; i++) {
        const ln = i + 1;
        const tr = document.createElement("tr");
        if (interactiveFilePath) {
          tr.id = "L" + ln;
          if (activeLine === ln) tr.className = "highlighted";
        }

        const tdLn = document.createElement("td");
        tdLn.className = "ln";
        tdLn.textContent = String(ln);
        if (interactiveFilePath) {
          tdLn.addEventListener("click", () => selectFile(interactiveFilePath, ln, true));
        }

        const tdCode = document.createElement("td");
        tdCode.className = "code";
        tdCode.innerHTML = highlightLine(lines[i], lang) || " ";

        tr.appendChild(tdLn);
        tr.appendChild(tdCode);
        tbody.appendChild(tr);
      }
      table.appendChild(tbody);
      return table;
    }

    function renderNotebook(f) {
      let nb;
      try {
        nb = JSON.parse(f.content);
      } catch (err) {
        return false;
      }
      if (!nb || !Array.isArray(nb.cells)) return false;

      const langMeta = (nb.metadata && nb.metadata.kernelspec && nb.metadata.kernelspec.language) || "python";
      statsEl.textContent = nb.cells.length + " cells | " + formatBytes(f.size) + " | notebook";

      const wrap = document.createElement("div");
      wrap.className = "nb-container";

      if (!nb.cells.length) {
        wrap.innerHTML = '<div class="empty-state">Empty Jupyter notebook (0 cells).</div>';
        viewerEl.innerHTML = "";
        viewerEl.appendChild(wrap);
        return true;
      }

      for (let idx = 0; idx < nb.cells.length; idx++) {
        const cell = nb.cells[idx];
        const card = document.createElement("div");
        card.className = "nb-cell";

        const head = document.createElement("div");
        head.className = "nb-cell-head";
        if (cell.cell_type === "code") {
          const ec = cell.execution_count !== null && cell.execution_count !== undefined ? cell.execution_count : " ";
          head.textContent = "In [" + ec + "] (" + langMeta + ")";
        } else {
          head.textContent = (cell.cell_type || "cell") + " #" + (idx + 1);
        }
        card.appendChild(head);

        const src = joinSource(cell.source);
        if (cell.cell_type === "markdown") {
          const mdDiv = document.createElement("div");
          mdDiv.className = "nb-md";
          mdDiv.innerHTML = renderSimpleMarkdown(src, f.path);
          card.appendChild(mdDiv);
        } else if (cell.cell_type === "code") {
          card.appendChild(renderCodeLines(src, langMeta === "python" ? "python" : "text", null));
          const outputs = Array.isArray(cell.outputs) ? cell.outputs : [];
          for (const out of outputs) {
            if (out.output_type === "stream") {
              const div = document.createElement("div");
              div.className = "nb-out" + (out.name === "stderr" ? " nb-err" : "");
              div.textContent = joinSource(out.text);
              card.appendChild(div);
            } else if (out.output_type === "error") {
              const div = document.createElement("div");
              div.className = "nb-out nb-err";
              const tb = Array.isArray(out.traceback) ? out.traceback.join("\n").replace(/\x1b\[[0-9;]*m/g, "") : (out.ename + ": " + out.evalue);
              div.textContent = tb;
              card.appendChild(div);
            } else if (out.data) {
              const div = document.createElement("div");
              div.className = "nb-out";
              if (out.data["image/png"]) {
                const img = document.createElement("img");
                img.src = "data:image/png;base64," + joinSource(out.data["image/png"]).replace(/\s+/g, "");
                img.alt = "Notebook output image";
                div.appendChild(img);
              } else if (out.data["image/jpeg"]) {
                const img = document.createElement("img");
                img.src = "data:image/jpeg;base64," + joinSource(out.data["image/jpeg"]).replace(/\s+/g, "");
                img.alt = "Notebook output image";
                div.appendChild(img);
              } else if (out.data["text/plain"]) {
                div.textContent = joinSource(out.data["text/plain"]);
              } else {
                div.textContent = "[Output MIME: " + Object.keys(out.data).join(", ") + "]";
              }
              card.appendChild(div);
            }
          }
        } else {
          card.appendChild(renderCodeLines(src, "text", null));
        }

        wrap.appendChild(card);
      }

      viewerEl.innerHTML = "";
      viewerEl.appendChild(wrap);
      viewerEl.scrollTop = 0;
      return true;
    }

    function selectFile(filePath, lineNum, updateHash) {
      const f = byPath.get(filePath);
      if (!f) {
        pathEl.textContent = filePath || "File not found";
        statsEl.textContent = "";
        previewToggle.hidden = true;
        copyBtn.hidden = true;
        viewerEl.innerHTML = '<div class="empty-state">File <code>' + escapeHtml(filePath || "") + '</code> is not a public file in this project.</div>';
        return;
      }
      if (activePath !== f.path) {
        showRaw = Boolean(lineNum);
      } else if (lineNum) {
        showRaw = true;
      }
      activePath = f.path;
      activeLine = lineNum || null;

      const segs = f.path.split("/");
      for (let i = 1; i < segs.length; i++) {
        collapsedDirs.delete(segs.slice(0, i).join("/"));
      }

      if (updateHash) {
        const hash = "#" + encodeURI(f.path) + (activeLine ? ":L" + activeLine : "");
        if (window.location.hash !== hash) window.location.hash = hash;
      }

      pathEl.textContent = f.path;
      renderTree();

      if (f.content === null || f.content === undefined) {
        statsEl.textContent = formatBytes(f.size);
        previewToggle.hidden = true;
        copyBtn.hidden = true;
        viewerEl.innerHTML = '<div class="empty-state">' + escapeHtml(f.notice || "Preview unavailable.") + '</div>';
        return;
      }

      copyBtn.hidden = false;
      if (f.language === "notebook") {
        previewToggle.hidden = false;
        previewToggleInput.setAttribute("aria-label", "Notebook preview");
        previewToggleInput.checked = !showRaw;
        if (!showRaw) {
          if (renderNotebook(f)) return;
          previewToggleInput.checked = false;
        }
      } else if (isMarkdownPreviewable(f)) {
        previewToggle.hidden = false;
        previewToggleInput.setAttribute("aria-label", "Markdown preview");
        previewToggleInput.checked = !showRaw;
        if (!showRaw) {
          renderMarkdownPreview(f);
          return;
        }
      } else {
        previewToggle.hidden = true;
      }

      const displayLang = f.language === "notebook" ? "json" : f.language;
      const lines = f.content.replace(/\r\n/g, "\n").split("\n");
      statsEl.textContent = lines.length + " lines | " + formatBytes(f.size) + " | " + displayLang;

      viewerEl.innerHTML = "";
      viewerEl.appendChild(renderCodeLines(f.content, displayLang, f.path));

      if (activeLine) {
        const row = document.getElementById("L" + activeLine);
        if (row) row.scrollIntoView({ block: "center" });
      } else {
        viewerEl.scrollTop = 0;
      }
    }

    previewToggleInput.addEventListener("change", () => {
      showRaw = !previewToggleInput.checked;
      if (!showRaw) activeLine = null;
      if (activePath) selectFile(activePath, activeLine, false);
    });

    viewerEl.addEventListener("click", (ev) => {
      const link = ev.target && ev.target.closest ? ev.target.closest("a[data-repo-path]") : null;
      if (!link) return;
      ev.preventDefault();
      const targetPath = link.getAttribute("data-repo-path");
      const rawLine = link.getAttribute("data-repo-line");
      const lineNum = rawLine ? parseInt(rawLine, 10) : null;
      if (targetPath) selectFile(targetPath, lineNum, true);
    });

    let copyTimer;
    copyBtn.addEventListener("click", () => {
      const f = byPath.get(activePath);
      if (!f || !f.content) return;
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(f.content).then(() => {
          copyStatus.textContent = "Copied!";
          clearTimeout(copyTimer);
          copyTimer = setTimeout(() => { copyStatus.textContent = ""; }, 1400);
        });
      }
    });

    filterEl.addEventListener("input", renderTree);

    function openFromHash() {
      const raw = decodeURI((window.location.hash || "").replace(/^#/, ""));
      if (!raw) {
        if (files.length) {
          const preferred = byPath.has("README.md")
            ? "README.md"
            : (byPath.has("project.yaml") ? "project.yaml" : files[0].path);
          selectFile(preferred, null, false);
        } else {
          renderTree();
        }
        return;
      }
      const match = raw.match(/^(.*?)(?::L(\d+))?$/);
      const targetPath = match ? match[1] : raw;
      const lineNum = match && match[2] ? parseInt(match[2], 10) : null;
      selectFile(targetPath, lineNum, false);
    }

    const themeToggleBtn = document.getElementById("themeToggleBtn");
    const favicon = document.querySelector('link[rel="icon"]');
    const SUN_SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41"/></svg>';
    const MOON_SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/></svg>';

    function applyTheme(mode, persist) {
      const isLight = mode === "light";
      if (favicon) {
        const href = favicon.href.replace(/favicon(?:-dark)?[.]svg$/, isLight ? "favicon.svg" : "favicon-dark.svg");
        if (href !== favicon.href) favicon.href = href;
      }
      if (isLight) {
        delete document.documentElement.dataset.theme;
      } else {
        document.documentElement.dataset.theme = "dark";
      }
      if (themeToggleBtn) {
        const label = isLight ? "Switch to dark mode" : "Switch to light mode";
        themeToggleBtn.innerHTML = isLight ? MOON_SVG : SUN_SVG;
        themeToggleBtn.setAttribute("title", label);
        themeToggleBtn.setAttribute("aria-label", label);
      }
      if (persist) {
        try {
          window.localStorage.setItem("kb-color-scheme", isLight ? "light" : "dark");
          window.localStorage.setItem("quarto-color-scheme", isLight ? "default" : "alternate");
        } catch (e) {}
      }
    }

    applyTheme(document.documentElement.dataset.theme === "dark" ? "dark" : "light", false);

    if (themeToggleBtn) {
      themeToggleBtn.addEventListener("click", () => {
        const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
        applyTheme(next, true);
      });
    }

    window.addEventListener("storage", (ev) => {
      if (ev.key !== "kb-color-scheme" && ev.key !== "quarto-color-scheme") return;
      try {
        const kb = window.localStorage.getItem("kb-color-scheme");
        const q = window.localStorage.getItem("quarto-color-scheme");
        const mode = (kb === "dark" || (kb !== "light" && q === "alternate")) ? "dark" : "light";
        applyTheme(mode, false);
      } catch (e) {}
    });

    window.addEventListener("hashchange", openFromHash);
    openFromHash();
  })();
  </script>
</body>
</html>
"""


def render_source_explorer_html(
    project: Project,
    public_files: list[PublicFile],
) -> str:
    """Render a self-contained, offline-capable static HTML source explorer."""
    data_payload = {
        "projectId": project.id,
        "projectTitle": project.title,
        "files": [
            {
                "path": f.rel_path,
                "size": f.size,
                "language": f.language,
                "content": f.content,
                "notice": f.notice,
            }
            for f in public_files
        ],
    }
    safe_json = _safe_json_for_script_tag(data_payload)
    escaped_title = html.escape(project.title)
    escaped_id = html.escape(project.id)

    return (
        _EXPLORER_HTML_TEMPLATE.replace("__GUIDE_CSS__", GUIDE_CSS)
        .replace("__GUIDE_MARKUP__", GUIDE_MARKUP)
        .replace("__GUIDE_JS__", GUIDE_JS)
        .replace("__TITLE__", escaped_title)
        .replace("__PROJECT_ID__", escaped_id)
        .replace("__SOURCE_JSON__", safe_json)
    )


def write_project_source_explorer(
    root: Path,
    project: Project,
    output_html_path: Path,
) -> list[PublicFile]:
    """Collect public files for *project* and write a static source explorer HTML page."""
    public_files = collect_public_project_files(root, project)
    output_html_path.parent.mkdir(parents=True, exist_ok=True)
    rendered = render_source_explorer_html(project, public_files)
    if not output_html_path.is_file() or output_html_path.read_text(encoding="utf-8") != rendered:
        output_html_path.write_text(rendered, encoding="utf-8")
    return public_files

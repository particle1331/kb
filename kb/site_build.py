"""Content-based incremental rendering of the generated Quarto website."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from typing import Callable

import yaml


def paint(message: str, color: str) -> str:
    if not sys.stderr.isatty() or "NO_COLOR" in os.environ or os.environ.get("TERM") == "dumb":
        return message
    code = {"cyan": 36, "green": 32, "amber": 33, "red": 31}[color]
    return f"\x1b[{code}m{message}\x1b[0m"


def status(message: str, *, quiet: bool = False) -> None:
    if not quiet:
        color = "red" if "ERROR" in message else "amber" if "WARN" in message else "green" if "✓" in message else "cyan"
        print(paint(message, color), file=sys.stderr, flush=True)


class SiteBuild:
    """Stage afresh, then preserve unchanged inputs, Quarto caches and HTML.

    Fingerprint generated inputs rather than source mtimes: resolved links,
    backlinks, listings and learning state are therefore dependencies too.
    Only publish a cache manifest after rendering succeeds.
    """

    VERSION = 1

    def __init__(self, build_dir: Path, *, full: bool = False, quiet: bool = False):
        self.build_dir = build_dir
        self.stage = build_dir / "quarto-stage"
        self.site = build_dir / "site"
        self.manifest = build_dir / "site-manifest.json"
        self.full = full
        self.quiet = quiet
        self.rebuilt = 0
        self.reused = 0

    def __enter__(self) -> Path:
        self.build_dir.mkdir(parents=True, exist_ok=True)
        self.temp = TemporaryDirectory(prefix="site-inputs-", dir=self.build_dir)
        return Path(self.temp.name)

    def __exit__(self, *exc: object) -> None:
        self.temp.cleanup()

    def render(self, invoke: Callable[..., None]) -> None:
        fresh = Path(self.temp.name)
        files = {
            p.relative_to(fresh).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in fresh.rglob("*") if p.is_file()
        }
        config_path = fresh / "_quarto.yml"
        config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
        pages = sorted({
            p.relative_to(fresh).as_posix()
            for pattern in config["project"]["render"]
            for p in fresh.glob(pattern) if p.is_file()
        })
        page_set = set(pages)
        # Shared configuration, bibliography, theme and assets affect every page.
        shared = {
            name: digest for name, digest in files.items()
            if name not in page_set and (
                "/" not in name or name.startswith(("assets/", "notes/assets/", "thumbnails/"))
            )
        }
        fingerprints = {}
        for page in pages:
            parent = Path(page).parent.as_posix() + "/"
            dependencies = {
                name: digest for name, digest in files.items()
                if name == page or name in shared or (
                    name not in page_set and name.startswith(parent)
                )
            }
            fingerprints[page] = hashlib.sha256(
                json.dumps(dependencies, sort_keys=True).encode()
            ).hexdigest()

        try:
            previous = json.loads(self.manifest.read_text(encoding="utf-8"))
            if previous.get("version") != self.VERSION:
                previous = {}
        except (OSError, ValueError):
            previous = {}
        if self.full or not previous or not self.stage.is_dir() or not self.site.is_dir():
            previous = {}
            for directory in (self.stage, self.site):
                if directory.exists():
                    shutil.rmtree(directory)

        changed = [
            page for page in pages
            if previous.get("pages", {}).get(page) != fingerprints[page]
            or not (self.site / Path(page).with_suffix(".html")).is_file()
        ]
        self.rebuilt = len(changed)
        self.reused = len(pages) - self.rebuilt
        removed = set(previous.get("files", {})) - files.keys()
        removed_pages = set(previous.get("pages", {})) - page_set
        # Invalidate before mutations: interruption/failure must never certify
        # partially rendered output as a successful build on the next run.
        self.manifest.unlink(missing_ok=True)
        for name in removed:
            (self.stage / name).unlink(missing_ok=True)
        for page in removed_pages:
            for directory in (self.stage, self.site):
                (directory / Path(page).with_suffix(".html")).unlink(missing_ok=True)
            # Remove source explorers and page resources for deleted entities.
            if Path(page).stem == "index" and not any(
                Path(other).parent == Path(page).parent for other in pages
            ):
                for directory in (self.stage, self.site):
                    shutil.rmtree(directory / Path(page).parent, ignore_errors=True)
        for name, digest in files.items():
            target = self.stage / name
            if not target.is_file() or hashlib.sha256(target.read_bytes()).hexdigest() != digest:
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(fresh / name, target)

        start = monotonic()
        status(
            f"[SITE ] {self.rebuilt}/{len(pages)} pages to render · {self.reused} reused"
            + (f" · {len(removed_pages)} removed" if removed_pages else ""),
            quiet=self.quiet,
        )
        if changed:
            original = (self.stage / "_quarto.yml").read_bytes()
            # One Quarto invocation for the selected pages, retaining the full
            # website navigation and all previously rendered output.
            config["project"]["render"] = changed
            (self.stage / "_quarto.yml").write_text(
                yaml.safe_dump(config, sort_keys=False), encoding="utf-8",
            )
            try:
                invoke(self.stage, quiet=self.quiet)
            finally:
                (self.stage / "_quarto.yml").write_bytes(original)
        status(
            f"[SITE ] ✓ {self.rebuilt} rendered · {self.reused} reused · {monotonic() - start:.1f}s",
            quiet=self.quiet,
        )
        self.pending_manifest = {"version": self.VERSION, "files": files, "pages": fingerprints}

    def commit(self) -> None:
        temporary = self.manifest.with_suffix(".tmp")
        temporary.write_text(json.dumps(self.pending_manifest, sort_keys=True), encoding="utf-8")
        temporary.replace(self.manifest)

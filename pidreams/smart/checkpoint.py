"""Restore point of a request: how the project's files were before the Smart PI touched them.

Taken lazily: the file list (cheap, no copies) when the request first changes something; a file's
copy right before a tool writes it; a copy of every file before a script runs (a script can change
anything). "Desfazer pedido" deletes what the request created and puts back what it changed.
Folders a project rebuilds (.git, node_modules, .venv...) are never touched."""

import json
import shutil
import time
from pathlib import Path

from pidreams.code import runner
from pidreams.core import paths

KEEP = 5                          # restore points kept; older ones are deleted
MAX_COPY_BYTES = 300 * 1024 ** 2  # a project bigger than this is not fully copied before a script


def _store() -> Path:
    return paths.smart_dir() / "checkpoints"


class Checkpoint:
    def __init__(self, folder: Path):
        self.folder = Path(folder).resolve()
        self.files = runner.snapshot(self.folder)        # relative path -> (mtime, size) before the request
        self.created = time.time()
        self.dir = _store() / time.strftime("%Y%m%d-%H%M%S") / "files"
        self.saved: set[str] = set()
        self.partial = False      # a script ran in a project too big to copy: undo only what tools wrote

    def save(self, relative: str) -> None:
        """Copies a file as it is now, once, if it existed before the request."""
        relative = str(Path(relative))
        if relative in self.saved or relative not in self.files:
            return
        source = self.folder / relative
        if source.is_file():
            target = self.dir / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
        self.saved.add(relative)

    def save_all(self) -> None:
        if sum(size for _, size in self.files.values()) > MAX_COPY_BYTES:
            self.partial = True
            return
        for relative in self.files:
            self.save(relative)

    def keep(self) -> None:
        """Writes the file list next to the copies and drops the oldest restore points."""
        self.dir.parent.mkdir(parents=True, exist_ok=True)
        (self.dir.parent / "manifest.json").write_text(
            json.dumps({"pasta": str(self.folder), "arquivos": sorted(self.files), "parcial": self.partial},
                       ensure_ascii=False), encoding="utf-8")
        for old in sorted(p for p in _store().iterdir() if p.is_dir())[:-KEEP]:
            shutil.rmtree(old, ignore_errors=True)

    def restore(self) -> tuple[list[str], list[str]]:
        """Puts the folder back as it was. Returns (restored, removed) relative paths."""
        restored, removed = [], []
        now = runner.snapshot(self.folder)
        for relative in now:
            if relative not in self.files:
                (self.folder / relative).unlink(missing_ok=True)
                removed.append(relative)
        for relative in self.saved:
            copy = self.dir / relative
            if copy.is_file() and now.get(relative) != self.files[relative]:
                target = self.folder / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(copy, target)
                restored.append(relative)
        for relative in removed:            # folders the request created, emptied by the undo
            parent = (self.folder / relative).parent
            while parent != self.folder and parent.is_dir() and not any(parent.iterdir()):
                parent.rmdir()
                parent = parent.parent
        return sorted(restored), sorted(removed)

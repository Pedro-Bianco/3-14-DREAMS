"""Where the Smart PI may touch files: only inside the folder the person chose, never above it.

The model never decides this: a path is resolved (links and junctions included) and must end up
inside the folder, and the scripts' sandbox enforces the same folder on its own.
"""

import os
from pathlib import Path

from pidreams.code.agent import safe_name
from pidreams.core import paths


def safe_path(folder: Path, name: str) -> Path | None:
    """The file or subfolder `name` inside `folder`, or None when it would land outside."""
    if not name.strip() or name.strip() in (".", "./"):
        return folder.resolve()
    relative = safe_name(name)
    if relative is None:
        return None
    root = folder.resolve()
    target = (root / relative).resolve()
    return target if target == root or root in target.parents else None


def _overlaps(folder: Path, other: Path) -> bool:
    other = other.resolve()
    return folder == other or folder in other.parents or other in folder.parents


def valid_folder(path: str) -> str | None:
    """Why the folder cannot be the Smart PI's, or None when it can. Refused: a drive root, Windows, and
    any folder holding the app or its data (memory, secrets) or inside them."""
    if not path:
        return "nenhuma pasta escolhida"
    folder = Path(path)
    if not folder.is_dir():
        return "a pasta não existe"
    folder = folder.resolve()
    if folder.parent == folder:
        return "a raiz de um disco é grande demais: escolha ou crie uma pasta"
    windows = Path(os.environ.get("WINDIR", r"C:\Windows"))
    if _overlaps(folder, windows):
        return "a pasta do Windows não pode ser usada"
    if _overlaps(folder, paths.user_data_dir()) or _overlaps(folder, paths.install_dir()):
        return "essa pasta contém os arquivos do próprio PI (memória, senhas): escolha outra"
    return None

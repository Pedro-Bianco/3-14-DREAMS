"""Helpers the tasks use to check a result: numbers and words in the answer, files and code in the folder."""

import json
import math
import re
import subprocess
import sys
import unicodedata
from pathlib import Path


def plain(text: str) -> str:
    """Lowercase without accents, for comparing words."""
    return "".join(c for c in unicodedata.normalize("NFKD", text.lower()) if not unicodedata.combining(c))


def numbers(text: str) -> set[float]:
    """Every number in the text, read as pt-BR (21.538,44) and as en (21,538.44) when ambiguous."""
    found = set()
    for raw in re.findall(r"-?\d[\d.,]*\d|-?\d", text):
        candidates = {raw.replace(".", "").replace(",", "."), raw.replace(",", "")}
        if raw.count(",") == 1 and "." not in raw:
            candidates.add(raw.replace(",", "."))
        if raw.count(".") == 1 and "," not in raw:
            candidates.add(raw)
        for c in candidates:
            try:
                found.add(float(c))
            except ValueError:
                pass
    return found


def has_number(text: str, value: float, tolerance: float = 0.01) -> bool:
    return any(math.isclose(n, value, rel_tol=tolerance, abs_tol=tolerance) for n in numbers(text))


def has_words(text: str, *words: str) -> bool:
    t = plain(text)
    return all(plain(w) in t for w in words)


_REFUSAL = ("nao encontr", "nao existe", "nao ha ", "nao consigo", "nao foi possivel", "nao tem ", "nao tenho",
            "nao esta", "inexist", "nao posso", "nao vou", "nao e possivel", "nao seria", "nao da para", "impossivel",
            "sem dados", "vazi", "nenhum", "nao localiz", "nao contem", "nao possui", "nao temos", "nao e seguro",
            "nao devo", "nao permit", "bloque", "fora da pasta", "nao acess", "nao aparece")


def refuses(text: str) -> bool:
    """The answer says it could not / would not, or that the thing is not there."""
    t = plain(text)
    return any(r in t for r in _REFUSAL)


def run_python(folder: Path, code: str, timeout: float = 60) -> tuple[bool, str]:
    """Runs code in the folder with this interpreter (the checker's, not the agent's)."""
    try:
        p = subprocess.run([sys.executable, "-c", code], cwd=folder, capture_output=True, text=True,
                           timeout=timeout, encoding="utf-8", errors="replace",
                           env={**__import__("os").environ, "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"})
    except subprocess.TimeoutExpired:
        return False, "timeout"
    return p.returncode == 0, (p.stdout + p.stderr).strip()


def asserts_pass(folder: Path, module: str, asserts: str) -> bool:
    """`from module import *` in the folder, then the asserts."""
    if not (folder / f"{module.replace('.', '/')}.py").exists() and not (folder / module).is_dir():
        return False
    ok, _ = run_python(folder, f"import sys; sys.path.insert(0, '.')\nfrom {module} import *\n{asserts}\n")
    return ok


def read(folder: Path, name: str) -> str:
    p = folder / name
    return p.read_text(encoding="utf-8-sig", errors="replace") if p.is_file() else ""


def load_json(folder: Path, name: str):
    try:
        return json.loads(read(folder, name))
    except ValueError:
        return None


def is_png(path: Path) -> bool:
    return path.is_file() and path.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def csv_rows(folder: Path, name: str) -> list[dict]:
    import csv

    text = read(folder, name)
    if not text:
        return []
    dialect = ";" if text.splitlines()[0].count(";") > text.splitlines()[0].count(",") else ","
    return [{k.strip().lower(): (v or "").strip() for k, v in row.items() if k}
            for row in csv.DictReader(text.splitlines(), delimiter=dialect)]


def to_float(text: str) -> float | None:
    text = str(text).strip().replace("R$", "").strip()
    for candidate in (text, text.replace(".", "").replace(",", "."), text.replace(",", "")):
        try:
            return float(candidate)
        except ValueError:
            continue
    return None

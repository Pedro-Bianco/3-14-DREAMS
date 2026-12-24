"""Runs one approved script in a child process (sandbox.py) and reports what happened.

Limits, through a Windows job object: 2 GB of memory, no child processes (packaged app), and the
whole tree dies with the job (the Parar button, the time limit or the app closing). The script works in the
workspace folder; the files it creates or changes there are listed in the result.
"""

import codecs
import ctypes
import json
import logging
import os
import subprocess
import sys
import threading
import time
from ctypes import wintypes
from dataclasses import dataclass, field
from pathlib import Path

from pidreams.core import paths

log = logging.getLogger(__name__)

TIMEOUT_S = 60
MEMORY_MB = 2048
OUTPUT_LIMIT = 3000          # characters the model gets back (like a scraped page)
IDLE_WAIT_S = 600            # a script waiting for the person to type ends after 10 minutes


@dataclass
class Result:
    output: str = ""
    ok: bool = False
    stopped: bool = False
    timed_out: bool = False
    seconds: float = 0.0
    files: list[str] = field(default_factory=list)


# ── Windows job object ───────────────────────────────────────────────────────

class _Basic(ctypes.Structure):
    _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD), ("SchedulingClass", wintypes.DWORD)]


class _Extended(ctypes.Structure):
    _fields_ = [("BasicLimitInformation", _Basic), ("IoInfo", ctypes.c_uint64 * 6),
                ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]


_LIMIT_ACTIVE_PROCESS, _LIMIT_PROCESS_MEMORY, _LIMIT_KILL_ON_JOB_CLOSE = 0x8, 0x100, 0x2000


def _job_for(process: subprocess.Popen, memory_mb: int):
    """A job holding the child: memory cap, no further processes, killed when closed. None if
    Windows refuses (then the time limit and Parar still kill the process itself)."""
    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateJobObjectW.restype = wintypes.HANDLE
        job = kernel32.CreateJobObjectW(None, None)
        info = _Extended()
        info.BasicLimitInformation.LimitFlags = _LIMIT_PROCESS_MEMORY | _LIMIT_KILL_ON_JOB_CLOSE
        if getattr(sys, "frozen", False):
            # One process only. Not in development: a venv's python.exe is a launcher that starts the
            # real interpreter as a second process (the audit hook still refuses new programs).
            info.BasicLimitInformation.LimitFlags |= _LIMIT_ACTIVE_PROCESS
            info.BasicLimitInformation.ActiveProcessLimit = 1
        info.ProcessMemoryLimit = memory_mb * 1024 * 1024
        ok = kernel32.SetInformationJobObject(wintypes.HANDLE(job), 9, ctypes.byref(info), ctypes.sizeof(info))
        ok = ok and kernel32.AssignProcessToJobObject(wintypes.HANDLE(job), wintypes.HANDLE(int(process._handle)))
        if not ok:
            log.warning("job object refused (error %d)", ctypes.get_last_error())
            kernel32.CloseHandle(wintypes.HANDLE(job))
            return None
        return job
    except (AttributeError, OSError) as e:
        log.warning("job object unavailable: %r", e)
        return None


def _close_job(job) -> None:
    if job:
        ctypes.windll.kernel32.CloseHandle(wintypes.HANDLE(job))     # kills whatever is left in it


# ── running ──────────────────────────────────────────────────────────────────

def _command(job_file: Path) -> tuple[list[str], dict]:
    # PYTHONUTF8: open() without an encoding writes UTF-8, not the Windows code page (the Codex CLI on a
    # small model wrote a fixed file as UTF-16 through PowerShell, 2026-12-20; a script's plain open() would
    # write cp1252 here).
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
    if getattr(sys, "frozen", False):
        return [sys.executable, "--run-code", str(job_file)], env
    env["PYTHONPATH"] = str(paths.install_dir())
    return [sys.executable, "-m", "pidreams", "--run-code", str(job_file)], env


# Folders a project rebuilds or downloads: never listed, backed up or restored.
IGNORED_DIRS = {"node_modules", "__pycache__", "venv", "env", "dist", "build", "target", "site-packages"}


def skip_dir(name: str) -> bool:
    return name.startswith(".") or name in IGNORED_DIRS


def snapshot(folder: Path) -> dict[str, tuple[float, int]]:
    """Relative path -> (modified time, size) of the files in folder (hidden and rebuilt folders skipped)."""
    seen = {}
    for root, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if not skip_dir(d)]
        for name in files:
            p = Path(root) / name
            try:
                st = p.stat()
            except OSError:
                continue
            seen[str(p.relative_to(folder))] = (st.st_mtime, st.st_size)
            if len(seen) >= 5000:
                return seen
    return seen


def trim_output(text: str) -> str:
    """Long output as the model reads it: the start and the end, with what was cut in between."""
    if len(text) <= OUTPUT_LIMIT:
        return text
    return f"{text[:2000]}\n… (saída cortada: {len(text)} caracteres) …\n{text[-1000:]}"


class _Tail:
    """New text of the output file since the last read (a character split between reads waits)."""

    def __init__(self, file: Path):
        self._file, self._position = file, 0
        self._decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")

    def read(self) -> str:
        try:
            with open(self._file, "rb") as f:
                f.seek(self._position)
                data = f.read()
        except OSError:
            return ""
        self._position += len(data)
        return self._decoder.decode(data)


def run(code: str, stop: threading.Event, readable: list[str] | None = None,
        timeout_s: float = TIMEOUT_S, memory_mb: int = MEMORY_MB, on_output=None, on_start=None,
        workspace: Path | None = None, internet: bool = False) -> Result:
    """on_output(text): what the script prints, as it prints. on_start(send): send(line) types a line
    into the script's input(); time spent waiting for one does not count toward timeout_s (an idle
    wait still ends after IDLE_WAIT_S). workspace: the folder the script works in (default: the
    Desenvolvimento one); internet: the network is allowed (only the Smart PI's "tudo" level)."""
    workspace = workspace or paths.workspace_dir()
    scratch = paths.cache_dir("python")
    workspace.mkdir(parents=True, exist_ok=True)
    scratch.mkdir(parents=True, exist_ok=True)
    stamp = f"{os.getpid()}_{time.time_ns()}"
    script, output, job_file = (scratch / f"{stamp}.py", scratch / f"{stamp}.out", scratch / f"{stamp}.json")
    typed, waiting = scratch / f"{stamp}.in", scratch / f"{stamp}.wait"
    script.write_text(code, encoding="utf-8")
    typed.write_bytes(b"")
    job_file.write_text(json.dumps({"script": str(script), "output": str(output), "workspace": str(workspace),
                                    "scratch": str(scratch), "readable": [str(p) for p in readable or []],
                                    "input": str(typed), "waiting": str(waiting), "internet": internet}),
                        encoding="utf-8")
    lock = threading.Lock()

    def send(line: str) -> None:
        with lock, open(typed, "ab") as f:
            f.write(line.replace("\n", " ").encode("utf-8") + b"\n")

    before = snapshot(workspace)
    command, env = _command(job_file)
    result = Result()
    start = last = time.monotonic()
    busy = idle = 0.0              # seconds running vs. waiting for the person to type
    process = subprocess.Popen(command, env=env, cwd=str(workspace), stdin=subprocess.DEVNULL,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               creationflags=subprocess.CREATE_NO_WINDOW)
    job = _job_for(process, memory_mb)
    tail = _Tail(output)
    if on_start:
        on_start(send)
    try:
        while process.poll() is None:
            now = time.monotonic()
            if waiting.exists():
                idle += now - last
            else:
                busy, idle = busy + now - last, 0.0
            last = now
            if on_output and (text := tail.read()):
                on_output(text)
            if stop.is_set():
                result.stopped = True
                break
            if busy > timeout_s or idle > IDLE_WAIT_S:
                result.timed_out = True
                break
            time.sleep(0.05)
        if process.poll() is None:
            process.kill()
            process.wait(5)
    finally:
        _close_job(job)
        if on_start:
            on_start(None)
    if on_output and (text := tail.read()):
        on_output(text)
    result.seconds = time.monotonic() - start
    result.ok = process.returncode == 0 and not (result.stopped or result.timed_out)
    try:
        result.output = trim_output(output.read_text(encoding="utf-8", errors="replace").strip())
    except OSError:
        result.output = ""
    after = snapshot(workspace)
    result.files = sorted(name for name, stamp_ in after.items() if before.get(name) != stamp_)
    for f in (script, output, job_file, typed, waiting):
        try:
            f.unlink()
        except OSError:
            pass
    log.info("code run: ok=%s stopped=%s timed_out=%s %.1f s, %d file(s)", result.ok, result.stopped,
             result.timed_out, result.seconds, len(result.files))
    return result


def describe(result: Result) -> str:
    """The result as the model reads it (Portuguese, like every tool result)."""
    if result.stopped:
        return "[Parado] O usuário parou o código. Não rode de novo; diga o que foi feito até aqui."
    if result.timed_out:
        head = f"[Erro] O código passou de {TIMEOUT_S} s e foi parado (laço sem fim ou tarefa pesada demais)."
    elif result.ok:
        head = f"Código executado em {result.seconds:.1f} s."
    else:
        head = "[Erro] O código falhou. Corrija e proponha de novo."
    parts = [head]
    parts.append(f"Saída:\n{result.output}" if result.output else "Saída: (nada impresso)")
    # Said either way: told nothing, the model announced files that were never created (2026-11-16).
    parts.append("Arquivos criados ou alterados na pasta de trabalho: " + ", ".join(result.files[:20])
                 if result.files else "Nenhum arquivo foi criado ou alterado.")
    return "\n".join(parts)

"""The child process that runs one approved script (`PIDreams.exe --run-code <job.json>`).

An audit hook, installed before the script runs, refuses: network, other programs, loading
system DLLs, the registry, writing outside the workspace and reading outside the workspace, the
folders the person allowed for the Arquivos connection and Python's own files. It is not a
sandbox against hostile code (Python cannot be one); it stops a small model's mistakes and a web
page that talks it into something, and with no network nothing leaves the PC. The time and
memory limits are the parent's (runner.py), through a Windows job object.
"""

import json
import os
import sys
import time
from pathlib import Path

_BLOCKED = {
    **dict.fromkeys(("socket.connect", "socket.bind", "socket.sendto", "socket.getaddrinfo"), "acessar a internet"),
    **dict.fromkeys(("subprocess.Popen", "os.system", "os.exec", "os.spawn", "os.posix_spawn", "os.startfile",
                     "os.kill"), "abrir outros programas"),
    **dict.fromkeys(("winreg.CreateKey", "winreg.DeleteKey", "winreg.DeleteValue", "winreg.SetValue"),
                    "mexer no registro do Windows"),
}
# Events that change a path (first argument; os.rename also the second).
_WRITES = {"os.remove", "os.rmdir", "os.mkdir", "os.rename", "os.replace", "os.truncate", "os.chmod",
           "os.utime", "shutil.rmtree", "shutil.move", "shutil.copyfile", "os.symlink", "os.link"}
_LISTS = {"os.listdir", "os.scandir"}
_WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_TRUNC


class Blocked(PermissionError):
    pass


def _wide_pandas(original_import):
    """Tables printed whole: by default pandas cut the columns to "..." and the model answered about a
    sheet it had only half seen (2026-11-16). Set on the first import, so a script without pandas
    does not pay for loading it."""
    done = [False]

    def _import(name, *args, **kwargs):
        module = original_import(name, *args, **kwargs)
        # Only once pandas is whole: while it loads, its own modules import "pandas.x" before the display
        # options exist (setting one then raised and broke the script's import).
        if not done[0] and name.startswith("pandas"):
            try:
                pd = sys.modules["pandas"]
                pd.set_option("display.width", 200)
                pd.set_option("display.max_columns", 40)
                pd.set_option("display.max_colwidth", 40)
                done[0] = True
            except Exception:                 # noqa: BLE001 — not loaded yet: tried on the next import
                pass
        return module

    return _import


def _run_like_a_notebook(code: str) -> None:
    """Runs the script; a last line that is a bare expression has its value printed, as in a notebook.
    Small models write `df.head()` at the end, which prints nothing in a script (2026-11-17)."""
    import ast

    tree = ast.parse(code, "codigo.py")
    last = tree.body.pop() if tree.body and isinstance(tree.body[-1], ast.Expr) else None
    namespace = {"__name__": "__main__"}
    exec(compile(tree, "codigo.py", "exec"), namespace)
    if last is not None:
        value = eval(compile(ast.Expression(last.value), "codigo.py", "eval"), namespace)
        if value is not None:
            print(value)


def make_input(input_file: Path, waiting_file: Path, out):
    """input() for the Desenvolvimento screen: the prompt goes to the output, the person types the answer in the
    window and the parent appends it as a line to input_file. waiting_file exists while the script
    waits, so the parent stops counting the time limit (a menu can wait for the person)."""
    position = [0]

    def _input(prompt: object = "") -> str:
        out.write(str(prompt))
        out.flush()
        waiting_file.touch()
        try:
            while True:
                with open(input_file, "rb") as f:
                    f.seek(position[0])
                    line = f.readline()
                if line.endswith(b"\n"):
                    position[0] += len(line)
                    text = line.decode("utf-8", errors="replace").rstrip("\r\n")
                    out.write(text + "\n")              # the answer stays in the log, like a console
                    out.flush()
                    return text
                time.sleep(0.05)
        finally:
            waiting_file.unlink(missing_ok=True)

    return _input


def _inside(path, roots) -> bool:
    try:
        p = Path(os.fsdecode(path)).resolve()
    except (TypeError, ValueError, OSError):
        return False
    return any(p == r or r in p.parents for r in roots)


def make_hook(workspace: Path, readable: list[Path], python_dirs: list[Path], scratch: Path, internet: bool = False):
    """internet: the socket events pass (the Smart PI's "tudo" level); everything else stays blocked."""
    writable = [workspace, scratch]
    blocked = {e: why for e, why in _BLOCKED.items() if not (internet and e.startswith("socket."))}
    readable = [workspace, scratch, *readable, *python_dirs]
    # Loading a DLL: only Python's own (numpy, pandas); kernel32 & co. would reach anything.
    libraries = python_dirs

    def deny(why: str):
        raise Blocked(f"Bloqueado: o código do PI não pode {why}.")

    def hook(event: str, args: tuple) -> None:
        if event in blocked:
            deny(blocked[event])
        if event == "open":
            path, mode, flags = args
            if path is None or isinstance(path, int):
                return
            writing = any(c in str(mode or "") for c in "wax+") or (flags or 0) & _WRITE_FLAGS
            if writing and not _inside(path, writable):
                deny(f"gravar fora da pasta de trabalho ({path})")
            if not writing and not _inside(path, readable):
                deny(f"ler fora das pastas liberadas ({path})")
        elif event in _WRITES:
            for path in args[:2] if event in ("os.rename", "os.replace", "shutil.move", "shutil.copyfile") else args[:1]:
                if isinstance(path, (str, bytes, os.PathLike)) and not _inside(path, writable):
                    deny(f"mudar arquivos fora da pasta de trabalho ({path})")
        elif event in _LISTS:
            path = args[0] if args else "."
            if isinstance(path, (str, bytes, os.PathLike)) and not _inside(path, readable):
                deny(f"listar pastas fora das liberadas ({path})")
        elif event == "ctypes.dlopen":
            name = args[0] if args else None
            if name and not _inside(name, libraries):
                deny("chamar funções do Windows")

    return hook


def python_dirs() -> list[Path]:
    dirs = {Path(sys.prefix), Path(sys.base_prefix), Path(sys.executable).parent}
    if meipass := getattr(sys, "_MEIPASS", None):            # the packaged app's own files
        dirs.add(Path(meipass))
    windir = os.environ.get("WINDIR", r"C:\Windows")
    dirs.add(Path(windir) / "Fonts")                          # charts read the fonts
    return [d.resolve() for d in dirs]


def run(job_file: str) -> int:
    job = json.loads(Path(job_file).read_text(encoding="utf-8"))
    workspace, scratch = Path(job["workspace"]).resolve(), Path(job["scratch"]).resolve()
    code = Path(job["script"]).read_text(encoding="utf-8")
    out = open(job["output"], "w", encoding="utf-8", buffering=1)   # the packaged app has no console
    sys.stdout = sys.stderr = out
    # The packaged app's matplotlib runtime hook made a temp folder at start and removes it at exit, when
    # the guard below is on: every script then ended with "Bloqueado" and the model kept retrying a
    # script that had worked (installed 1.4.0). Removed now, before the guard, and not again at exit.
    import atexit
    import shutil
    import tempfile

    startup_dir = os.environ.get("MPLCONFIGDIR")
    if startup_dir and getattr(sys, "frozen", False):
        shutil.rmtree(startup_dir, ignore_errors=True)
        atexit.unregister(shutil.rmtree)
    os.environ["MPLBACKEND"] = "Agg"                          # charts go to files, never a window
    os.environ["MPLCONFIGDIR"] = str(scratch / "matplotlib")
    os.environ["TEMP"] = os.environ["TMP"] = str(scratch)     # tempfile works inside the allowed folders
    tempfile.tempdir = str(scratch)                           # in case something asked for it before
    os.chdir(workspace)
    sys.path.insert(0, str(workspace))
    import builtins

    builtins.input = make_input(Path(job["input"]), Path(job["waiting"]), out)
    builtins.__import__ = _wide_pandas(builtins.__import__)
    # Imported before the hook: importing ctypes loads kernel32 (pandas and matplotlib import it), and
    # the hook refuses system DLLs. Calling a function raises no audit event (measured), so the DLLs
    # ctypes cached on import are dropped: reaching one again means loading it, which is refused.
    import ctypes

    for loader in (ctypes.windll, ctypes.oledll, ctypes.cdll, ctypes.pydll):
        for name in [k for k in vars(loader) if not k.startswith("_")]:
            delattr(loader, name)
    sys.addaudithook(make_hook(workspace, [Path(p) for p in job["readable"]], python_dirs(), scratch,
                               internet=bool(job.get("internet"))))
    try:
        _run_like_a_notebook(code)
        return 0
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else 0
    except BaseException as e:                                 # noqa: BLE001 — reported to the model
        import traceback

        # From the script's first frame on: this file's frames mean nothing to the model.
        tb = e.__traceback__
        while tb is not None and tb.tb_frame.f_code.co_filename != "codigo.py":
            tb = tb.tb_next
        print("".join(traceback.format_exception(type(e), e, tb)), end="")
        return 1
    finally:
        out.flush()

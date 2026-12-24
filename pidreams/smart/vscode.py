"""Opens the Smart PI's project in VS Code, so the person watches the files change as it works."""

import os
import shutil
import subprocess
from pathlib import Path


def code_command() -> str | None:
    """VS Code's command line (code.cmd), or None when it is not installed."""
    found = shutil.which("code")
    if found:
        return found
    for base in (os.environ.get("LOCALAPPDATA", ""), os.environ.get("ProgramFiles", "")):
        candidate = Path(base) / ("Programs" if "Local" in base else "") / "Microsoft VS Code" / "bin" / "code.cmd"
        if base and candidate.is_file():
            return str(candidate)
    return None


def open_project(folder: Path, file: str | None = None, line: int | None = None) -> bool:
    """The folder in VS Code (its own window, reused when already open; never the window of another
    project), optionally at a file and line.
    False when VS Code is missing: the folder opens in the Explorer instead."""
    command = code_command()
    if command is None:
        os.startfile(folder)
        return False
    args = [command, str(folder)]
    if file:
        target = str(Path(folder) / file) + (f":{line}" if line else "")
        args += ["-g", target]
    subprocess.Popen(args, creationflags=subprocess.CREATE_NO_WINDOW, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL)
    return True


# ── integrations: the VS Code panel and the `pi` command ────────────────────

INTEGRATIONS = Path(__file__).parent / "integrations"
_CONTENT_TYPES = ('<?xml version="1.0" encoding="utf-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/'
                  'content-types"><Default Extension=".json" ContentType="application/json"/><Default Extension=".js"'
                  ' ContentType="application/javascript"/><Default Extension=".html" ContentType="text/html"/>'
                  '<Default Extension=".svg" ContentType="image/svg+xml"/><Default Extension=".vsixmanifest" '
                  'ContentType="text/xml"/><Default Extension=".md" ContentType="text/markdown"/><Default '
                  'Extension=".png" ContentType="image/png"/></Types>')


def build_vsix(target: Path) -> Path:
    """The panel as a .vsix (a zip with a manifest): what `code --install-extension` takes."""
    import json
    import zipfile

    source = INTEGRATIONS / "vscode"
    meta = json.loads((source / "package.json").read_text(encoding="utf-8"))
    manifest = f"""<?xml version="1.0" encoding="utf-8"?>
<PackageManifest Version="2.0.0" xmlns="http://schemas.microsoft.com/developer/vsx-schema/2011">
  <Metadata>
    <Identity Language="en-US" Id="{meta['name']}" Version="{meta['version']}" Publisher="{meta['publisher']}"/>
    <DisplayName>{meta['displayName']}</DisplayName>
    <Description xml:space="preserve">{meta['description']}</Description>
    <Tags>{",".join(meta.get("keywords", []))}</Tags>
    <Categories>{",".join(meta["categories"])}</Categories>
    <GalleryFlags>Public</GalleryFlags>
    <Properties><Property Id="Microsoft.VisualStudio.Code.Engine" Value="{meta['engines']['vscode']}"/></Properties>
    <Icon>extension/{meta['icon']}</Icon>
  </Metadata>
  <Installation><InstallationTarget Id="Microsoft.VisualStudio.Code"/></Installation>
  <Dependencies/>
  <Assets>
    <Asset Type="Microsoft.VisualStudio.Code.Manifest" Path="extension/package.json" Addressable="true"/>
    <Asset Type="Microsoft.VisualStudio.Services.Content.Details" Path="extension/README.md" Addressable="true"/>
    <Asset Type="Microsoft.VisualStudio.Services.Content.Changelog" Path="extension/CHANGELOG.md" Addressable="true"/>
    <Asset Type="Microsoft.VisualStudio.Services.Icons.Default" Path="extension/{meta['icon']}" Addressable="true"/>
  </Assets>
</PackageManifest>"""
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", _CONTENT_TYPES)
        z.writestr("extension.vsixmanifest", manifest)
        for file in source.rglob("*"):
            if file.is_file():
                z.write(file, "extension/" + file.relative_to(source).as_posix())
    return target


def install_panel() -> str:
    """Installs (or updates) the Smart PI panel in VS Code. Returns what happened, for the screen."""
    from pidreams.core import paths

    command = code_command()
    if command is None:
        return "O VS Code não está instalado neste PC."
    vsix = build_vsix(paths.smart_dir() / "smart-pi.vsix")
    done = subprocess.run([command, "--install-extension", str(vsix), "--force"], capture_output=True, text=True,
                          creationflags=subprocess.CREATE_NO_WINDOW, timeout=120)
    if done.returncode != 0:
        return "O VS Code recusou a instalação: " + (done.stderr or done.stdout).strip()[:200]
    return ("Painel instalado: no VS Code, clique no ícone π Smart PI na barra lateral (se o VS Code já estava "
            "aberto, use Ctrl+Shift+P → Developer: Reload Window).")


def install_command() -> str:
    """Puts `pi` in the person's PATH (their user only): new terminals can call it."""
    import ctypes
    import winreg

    from pidreams.core import paths

    folder = paths.smart_dir() / "bin"
    folder.mkdir(parents=True, exist_ok=True)
    for name in ("pi.ps1", "pi.cmd"):
        (folder / name).write_bytes((INTEGRATIONS / name).read_bytes())
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_READ | winreg.KEY_WRITE) as key:
        try:
            current, kind = winreg.QueryValueEx(key, "Path")
        except FileNotFoundError:
            current, kind = "", winreg.REG_EXPAND_SZ
        entries = [e for e in current.split(";") if e]
        if str(folder).lower() not in (e.lower() for e in entries):
            winreg.SetValueEx(key, "Path", 0, kind, ";".join(entries + [str(folder)]))
    # Tells open programs the environment changed (new terminals of Explorer and VS Code after a restart).
    ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x001A, 0, "Environment", 0x0002, 2000, None)
    return ("Comando pi instalado. Abra um terminal novo (no VS Code, feche e abra o VS Code) e use, dentro da "
            "pasta do projeto: pi \"seu pedido\".")

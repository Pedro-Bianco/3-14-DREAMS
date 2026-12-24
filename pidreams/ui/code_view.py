"""The Desenvolvimento mode's screen: the script the assistant proposes, waiting for Executar or Recusar, a
Parar button while anything is pending, and a console with what runs: the output as it is printed,
a box to type into the program's input() and Rodar de novo to use the last program again."""

import os
import shutil
import tkinter as tk
from pathlib import Path
from tkinter import filedialog

from pidreams.core import paths
from pidreams.ui import theme

HINT = ("Peça algo que se resolve com código, por exemplo: \"faz uma planilha com meus gastos de exemplo e um "
        "gráfico por mês\" ou \"quanto rende 500 reais por mês a 1% em 3 anos?\". Cada código só roda depois "
        "que você clicar em Executar; Parar interrompe na hora. Diga \"fechar desenvolvimento\" para voltar.")


class CodeView(tk.Frame):
    def __init__(self, parent, on_close, on_approve, on_refuse, on_stop, on_input, on_rerun,
                 on_file_added=lambda name: None):
        """on_file_added(name): a file the person picked was copied into the work folder."""
        super().__init__(parent, bg=theme.BG)
        self._on_file_added = on_file_added
        self._on_input = on_input
        bar = tk.Frame(self, bg=theme.GLASS)
        bar.pack(fill=tk.X)
        tk.Label(bar, text=f"{theme.ICON['code']}  Desenvolvimento", bg=theme.GLASS, fg=theme.TEXT,
                 font=theme.FONT_SECTION).pack(side=tk.LEFT, padx=theme.px(12), pady=theme.px(8))
        theme.button(bar, "Fechar", on_close, icon="close", font=theme.FONT_SMALL).pack(side=tk.RIGHT, padx=theme.px(8))
        self._stop = theme.button(bar, "Parar", on_stop, kind="danger", icon="stop", font=theme.FONT_SMALL)

        # The proposal while a script waits for the person's decision; also, read-only, the last script
        # (Ver código).
        self._last_code = ""
        self._viewing = False
        self._images = []                     # charts shown in the console (Tk drops an unreferenced image)
        self._steps: list[str] = []           # the plan of a task in steps, while it runs
        self._proposal = tk.Frame(self, bg=theme.GLASS_HI, highlightthickness=1, highlightbackground=theme.BORDER)
        self._explanation = tk.Label(self._proposal, text="", bg=theme.GLASS_HI, fg=theme.TEXT, font=theme.FONT_BOLD,
                                     anchor="w", justify="left")
        self._explanation.pack(fill=tk.X, padx=theme.px(10), pady=(theme.px(8), theme.px(4)))
        self._explanation.bind("<Configure>", lambda e: self._explanation.config(wraplength=max(1, e.width)))
        code_box = tk.Frame(self._proposal, bg=theme.INPUT)
        code_box.pack(fill=tk.BOTH, expand=True, padx=theme.px(10))
        scroll = tk.Scrollbar(code_box)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self._code = tk.Text(code_box, bg=theme.INPUT, fg=theme.TEXT, font=theme.FONT_CODE, wrap="none",
                             relief=tk.FLAT, padx=theme.px(8), pady=theme.px(6), height=10, width=1,
                             yscrollcommand=scroll.set)
        self._code.pack(fill=tk.BOTH, expand=True)
        scroll.config(command=self._code.yview)
        actions = tk.Frame(self._proposal, bg=theme.GLASS_HI)
        actions.pack(fill=tk.X, padx=theme.px(10), pady=theme.px(8))
        self._actions = actions
        # Viewing the last script: copy it instead of deciding.
        self._view_actions = tk.Frame(self._proposal, bg=theme.GLASS_HI)
        self._copied = tk.StringVar(value="")
        theme.button(self._view_actions, "Copiar", self._copy, font=theme.FONT_SMALL).pack(side=tk.LEFT)
        tk.Label(self._view_actions, textvariable=self._copied, bg=theme.GLASS_HI, fg=theme.MUTED,
                 font=theme.FONT_SMALL).pack(side=tk.LEFT, padx=theme.px(8))
        theme.button(actions, "Executar", on_approve, kind="primary", icon="play",
                     font=theme.FONT_SMALL).pack(side=tk.LEFT)
        theme.button(actions, "Recusar", on_refuse, icon="close", font=theme.FONT_SMALL).pack(side=tk.LEFT,
                                                                                            padx=theme.px(6))
        tk.Label(actions, text="Sem internet; só na pasta de trabalho.", bg=theme.GLASS_HI,
                 fg=theme.MUTED, font=theme.FONT_SMALL).pack(side=tk.LEFT, padx=theme.px(8))

        box = tk.Frame(self, bg=theme.INPUT)
        box.pack(fill=tk.BOTH, expand=True, padx=theme.px(14), pady=(theme.px(10), theme.px(8)))
        self._box = box
        log_scroll = tk.Scrollbar(box)
        log_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self._log = tk.Text(box, bg=theme.INPUT, fg=theme.TEXT, font=theme.FONT_CODE, wrap="word", relief=tk.FLAT,
                            padx=theme.px(10), pady=theme.px(8), yscrollcommand=log_scroll.set, width=1, height=1)
        self._log.pack(fill=tk.BOTH, expand=True)
        log_scroll.config(command=self._log.yview)
        self._log.tag_configure("h", foreground=theme.CYAN, font=theme.FONT_BOLD)
        self._log.tag_configure("ok", foreground=theme.OK, font=theme.FONT_BOLD)
        self._log.tag_configure("bad", foreground=theme.DANGER, font=theme.FONT_BOLD)
        self._log.tag_configure("muted", foreground=theme.MUTED, font=theme.FONT)

        # What the person types into the running program (its input()); shown only while it runs.
        self._typing = tk.Frame(self, bg=theme.BG)
        self._typed = tk.StringVar()
        entry = theme.entry(self._typing, textvariable=self._typed)
        entry.config(font=theme.FONT_CODE)
        entry.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=theme.px(4))
        entry.bind("<Return>", lambda _e: self._send())
        self._entry = entry
        theme.button(self._typing, "Enviar", self._send, icon="send", font=theme.FONT_SMALL).pack(
            side=tk.LEFT, padx=(theme.px(6), 0))

        foot = tk.Frame(self, bg=theme.GLASS)
        foot.pack(fill=tk.X)
        self._foot = foot
        theme.button(foot, "Abrir pasta", self._open_folder, icon="folder",
                     font=theme.FONT_SMALL).pack(side=tk.RIGHT, padx=theme.px(8), pady=theme.px(4))
        theme.button(foot, "Adicionar arquivo", self._add_file, icon="add",
                     font=theme.FONT_SMALL).pack(side=tk.RIGHT, pady=theme.px(4))
        self._rerun = theme.button(foot, "Rodar de novo", on_rerun, icon="play", font=theme.FONT_SMALL)
        self._view_button = theme.button(foot, "Ver código", self._toggle_view, icon="code", font=theme.FONT_SMALL)
        self._status = tk.StringVar(value="")
        tk.Label(foot, textvariable=self._status, bg=theme.GLASS, fg=theme.MUTED, font=theme.FONT_SMALL,
                 anchor="w").pack(side=tk.LEFT, padx=theme.px(12), pady=theme.px(6))
        self.reset()

    def reset(self) -> None:
        self._hide_code()
        self._images.clear()
        self._stop.pack_forget()
        self._typing.pack_forget()
        self._write([(HINT, "muted")], clear=True)
        self._status.set("")

    def _write(self, parts, clear: bool = False) -> None:
        self._log.config(state=tk.NORMAL)
        if clear:
            self._log.delete("1.0", tk.END)
        for text, tag in parts:
            self._log.insert(tk.END, text, tag)
        self._log.see(tk.END)
        self._log.config(state=tk.DISABLED)

    def _show_code(self, code: str, explanation: str, deciding: bool) -> None:
        self._explanation.config(text=explanation)
        self._code.config(state=tk.NORMAL)
        self._code.delete("1.0", tk.END)
        self._code.insert("1.0", code)
        self._code.config(state=tk.DISABLED)
        self._actions.pack_forget()
        self._view_actions.pack_forget()
        (self._actions if deciding else self._view_actions).pack(fill=tk.X, padx=theme.px(10), pady=theme.px(8))
        self._proposal.pack(fill=tk.BOTH, padx=theme.px(14), pady=(theme.px(10), 0), before=self._box)

    def _hide_code(self) -> None:
        self._proposal.pack_forget()
        self._viewing = False
        theme.set_kind(self._view_button, "normal")
        self._view_button.config(text=f"{theme.ICON['code']}  Ver código")

    def _toggle_view(self) -> None:
        """Ver código: the last script, read-only, until clicked again."""
        if self._viewing:
            self._hide_code()
            return
        self._copied.set("")
        self._show_code(self._last_code, "Última proposta (só leitura):", deciding=False)
        self._viewing = True
        theme.set_kind(self._view_button, "on")
        self._view_button.config(text=f"{theme.ICON['code']}  Ocultar código")

    def _copy(self) -> None:
        self.clipboard_clear()
        self.clipboard_append(self._last_code)
        self._copied.set("Copiado")

    def propose(self, data: dict) -> None:
        """code_proposal event: the script waits for Executar or Recusar."""
        self._hide_code()
        self._view_button.pack_forget()
        self._rerun.pack_forget()
        self._last_code = data["codigo"]
        self._show_code(data["codigo"], data.get("explicacao") or "O PI quer rodar este código:", deciding=True)
        self._stop.pack(side=tk.RIGHT, padx=theme.px(4))
        self._status.set("Esperando você aprovar" + (" — tarefa em andamento" if self._steps else ""))

    def running(self) -> None:
        self._hide_code()
        self._rerun.pack_forget()
        self._view_button.pack_forget()
        self._stop.pack(side=tk.RIGHT, padx=theme.px(4))
        self._typed.set("")
        self._typing.pack(fill=tk.X, padx=theme.px(14), pady=(0, theme.px(8)), before=self._foot)
        self._entry.focus_set()
        self._write([("\n▶ Executando…\n", "h")])
        self._status.set("Executando — Parar interrompe")

    def output(self, text: str) -> None:
        """code_output event: what the program printed since the last one."""
        self._write([(text, "")])

    def _send(self) -> None:
        line = self._typed.get()
        self._typed.set("")
        self._on_input(line)

    def task_planning(self) -> None:
        self._steps = []
        self._stop.pack(side=tk.RIGHT, padx=theme.px(4))
        self._write([("\n☰ Planejando a tarefa…\n", "h")])
        self._status.set("Planejando a tarefa — Parar interrompe")

    def task_plan(self, steps: list[str]) -> None:
        self._steps = steps
        self._write([("Plano:\n", "h")] + [(f"  {i}. {s}\n", "") for i, s in enumerate(steps, start=1)])

    def task_step(self, data: dict) -> None:
        number, total = data["passo"] + 1, len(self._steps)
        step = self._steps[data["passo"]] if data["passo"] < total else ""
        if data["estado"] == "andamento":
            self._write([(f"\n▶ Passo {number} de {total}: {step}\n", "h")])
            self._status.set(f"Tarefa: passo {number} de {total} — Parar interrompe")
        elif data["estado"] == "ok":
            self._write([(f"✓ Passo {number} feito\n", "ok")])
        else:
            self._write([(f"✗ Passo {number} não deu certo — a tarefa parou aqui\n", "bad")])

    def task_end(self) -> None:
        self._steps = []
        self._stop.pack_forget()
        self._status.set("")

    def file_written(self, data: dict) -> None:
        self._write([(f"📄 Arquivo gravado: {data['nome']} ({data['linhas']} linhas, não executado)\n", "h")])
        self._view_button.pack(side=tk.RIGHT, padx=(theme.px(8), 0), pady=theme.px(4))
        if not self._steps:
            self._stop.pack_forget()
            self._status.set("")

    def result(self, data: dict) -> None:
        """code_result event; the output was already shown as it was printed."""
        if not self._steps:                   # inside a task, Parar stays until the task ends
            self._stop.pack_forget()
        self._typing.pack_forget()
        self._rerun.pack(side=tk.RIGHT, padx=(theme.px(8), 0), pady=theme.px(4))
        self._view_button.pack(side=tk.RIGHT, padx=(theme.px(8), 0), pady=theme.px(4))
        if data["parado"]:
            parts = [("\n■ Parado por você\n", "bad")]
        elif data["tempo_esgotado"]:
            parts = [("\n■ Passou do tempo limite e foi parado\n", "bad")]
        elif data["ok"]:
            parts = [(f"\n✓ Pronto em {data['segundos']:.1f} s\n", "ok")]
        else:
            parts = [("\n✗ O código deu erro\n", "bad")]
        if data["arquivos"]:
            parts.append(("Arquivos: " + ", ".join(data["arquivos"]) + "\n", "h"))
        self._write(parts)
        for name in data["arquivos"]:
            if name.lower().endswith((".png", ".jpg", ".jpeg")):
                self._show_image(Path(data["pasta"]) / name)
        self._status.set("")

    def _show_image(self, file: Path) -> None:
        """A chart the program saved, inside the console, at most as wide as the console."""
        try:
            from PIL import Image, ImageTk

            with Image.open(file) as img:
                img = img.convert("RGB")
                width = max(200, min(self._log.winfo_width() - theme.px(40), theme.px(720)))
                if img.width > width:
                    img = img.resize((width, round(img.height * width / img.width)), Image.LANCZOS)
                photo = ImageTk.PhotoImage(img)
        except Exception as e:                # noqa: BLE001 — a broken image only gets a note
            self._write([(f"(não consegui mostrar {file.name}: {e})\n", "muted")])
            return
        self._images.append(photo)
        self._log.config(state=tk.NORMAL)
        self._log.insert(tk.END, f"\n{file.name}\n", "muted")
        self._log.image_create(tk.END, image=photo)
        self._log.insert(tk.END, "\n")
        self._log.see(tk.END)
        self._log.config(state=tk.DISABLED)

    def refused(self) -> None:
        self._proposal.pack_forget()
        if not self._steps:
            self._stop.pack_forget()
        self._write([("\n✗ Código recusado — nada foi executado\n", "muted")])
        self._status.set("")

    def stopped(self) -> None:
        self._proposal.pack_forget()
        self._stop.pack_forget()
        self._write([("\n■ Parado por você — nada foi executado\n", "bad")])
        self._status.set("")

    def _add_file(self) -> None:
        """Copies a file the person picks into the work folder: the scripts only read inside it (the
        original stays where it was, untouched). A name already there gets " (2)", never replaced."""
        chosen = filedialog.askopenfilename(parent=self, title="Escolha um arquivo para o PI usar")
        if not chosen:
            return
        folder = paths.workspace_dir()
        folder.mkdir(parents=True, exist_ok=True)
        source = Path(chosen)
        target, n = folder / source.name, 2
        while target.exists() and target.resolve() != source.resolve():
            target, n = folder / f"{source.stem} ({n}){source.suffix}", n + 1
        if target.resolve() != source.resolve():
            try:
                shutil.copy2(source, target)
            except OSError as e:
                self._write([(f"\n✗ Não consegui copiar o arquivo: {e}\n", "bad")])
                return
        self._write([(f"\n📄 Arquivo pronto para o PI: {target.name}\n", "h")])
        self._on_file_added(target.name)

    def _open_folder(self) -> None:
        folder = paths.workspace_dir()
        folder.mkdir(parents=True, exist_ok=True)
        os.startfile(folder)

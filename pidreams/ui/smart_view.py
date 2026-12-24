"""The Smart PI's screen, a mission control: the plan on the left, what it does as it happens in the
middle, the project's files on the right (what changed marked). Nothing waits for approval here: the
work goes into the project folder, VS Code shows it live and Desfazer pedido puts the folder back."""

import os
import threading
import time
import tkinter as tk
from pathlib import Path

from pidreams.code import runner
from pidreams.smart import vscode
from pidreams.ui import theme

HINT = ("Fale ou digite um pedido de várias etapas: \"cria um agente professor de matemática com o Ollama\", "
        "\"acha o bug do app.py e corrige\", \"lê a planilha de gastos e me diz onde economizar\". O PI planeja, "
        "pesquisa, escreve e testa sozinho, só dentro do projeto. Abra no VS Code para acompanhar.")
TREE_LIMIT = 400
IMAGE_TYPES = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp"}
IMAGE_HEIGHT = 260          # charts the Smart PI makes are shown in the activity, at most this tall
_PLAN = {"pendente": ("○", "muted"), "andamento": ("◉", "now"), "feito": ("✓", "ok"), "falhou": ("✕", "bad")}
# What each kind of activity looks like: (mark, tag).
_KIND = {"pesquisa": ("⌕", "now"), "leitura": ("≡", "text"), "lista": ("▤", "text"), "script": ("▶", "now"),
         "ferramenta": ("⚙", "text"), "restauracao": ("⛨", "muted"), "desfeito": ("↺", "warn"),
         "aviso": ("!", "warn"), "erro": ("✕", "bad"), "arquivo": ("✎", "ok"), "resultado": ("✓", "ok"),
         "falha": ("✕", "bad")}


class SmartView(tk.Frame):
    def __init__(self, parent, folder, on_close, on_stop, on_undo, on_switch, recent):
        """folder(): the current project. on_undo(): Desfazer pedido. on_switch(path | None): another
        project (None = choose one). recent(): the last projects, for the Trocar menu."""
        super().__init__(parent, bg=theme.BG)
        self._folder, self._on_undo, self._on_switch, self._recent = folder, on_undo, on_switch, recent
        self._changed: set[str] = set()       # files the Smart PI wrote this session, marked in the tree
        self._started = 0.0                   # when the current request began (busy)
        self._busy = False
        self._steps: list[dict] = []
        self._images: list = []               # Tk drops an image nobody references

        # ── header ────────────────────────────────────────────────────────────
        top = tk.Frame(self, bg=theme.GLASS_HI)
        top.pack(fill=tk.X)
        title = tk.Frame(top, bg=theme.GLASS_HI)
        title.pack(side=tk.LEFT, padx=theme.px(14), pady=(theme.px(8), theme.px(2)))
        tk.Label(title, text=f"{theme.ICON['smart']}  SMART PI", bg=theme.GLASS_HI, fg=theme.CYAN,
                 font=theme.FONT_TITLE).pack(anchor="w")
        self._project = tk.StringVar()
        tk.Label(title, textvariable=self._project, bg=theme.GLASS_HI, fg=theme.TEXT2,
                 font=theme.FONT_SMALL).pack(anchor="w")
        theme.button(top, "Fechar", on_close, icon="close", font=theme.FONT_SMALL).pack(
            side=tk.RIGHT, anchor="n", padx=theme.px(10), pady=theme.px(8))
        # The actions in their own row: in a narrow window a row shared with the title squeezed them.
        head = tk.Frame(self, bg=theme.GLASS_HI)
        head.pack(fill=tk.X)
        theme.button(head, "Abrir no VS Code", self._open_vscode, kind="primary", icon="code",
                     font=theme.FONT_SMALL).pack(side=tk.LEFT, padx=(theme.px(12), theme.px(4)), pady=(0, theme.px(8)))
        theme.button(head, "Conectar", self._connect_menu, icon="add",
                     font=theme.FONT_SMALL).pack(side=tk.LEFT, padx=theme.px(4), pady=(0, theme.px(8)))
        theme.button(head, "Trocar projeto", self._switch_menu, icon="folder",
                     font=theme.FONT_SMALL).pack(side=tk.LEFT, padx=theme.px(4), pady=(0, theme.px(8)))
        self._undo = theme.button(head, "Desfazer pedido", self._undo_clicked, icon="refresh", font=theme.FONT_SMALL)
        self._undo.pack(side=tk.LEFT, padx=theme.px(4), pady=(0, theme.px(8)))
        self._stop = theme.button(head, "Parar", on_stop, kind="danger", icon="stop", font=theme.FONT_SMALL)

        # Clicked or scrolled: solid in the "vidro" theme (its see-through pixels pass the mouse to what is behind).
        state = theme.keep_solid(tk.Frame(self, bg=theme.GLASS))
        state.pack(fill=tk.X)
        self._dot = tk.Label(state, text="●", bg=theme.GLASS, fg=theme.MUTED, font=theme.FONT_SMALL)
        self._dot.pack(side=tk.LEFT, padx=(theme.px(14), theme.px(4)), pady=theme.px(4))
        self._state = tk.StringVar(value="Pronto")
        tk.Label(state, textvariable=self._state, bg=theme.GLASS, fg=theme.TEXT2,
                 font=theme.FONT_SMALL).pack(side=tk.LEFT)
        self._path = tk.StringVar()
        path = tk.Label(state, textvariable=self._path, bg=theme.GLASS, fg=theme.MUTED, font=theme.FONT_SMALL,
                        cursor="hand2")
        path.pack(side=tk.RIGHT, padx=theme.px(14))
        path.bind("<Button-1>", lambda _e: os.startfile(self._folder()))

        # ── three columns ─────────────────────────────────────────────────────
        body = tk.Frame(self, bg=theme.BG)
        body.pack(fill=tk.BOTH, expand=True, padx=theme.px(10), pady=theme.px(8))
        for column, weight in enumerate((2, 5, 3)):
            body.grid_columnconfigure(column, weight=weight, uniform="smart")
        body.grid_rowconfigure(0, weight=1)
        self._plan = self._panel(body, 0, "PLANO")
        self._log = self._panel(body, 1, "ATIVIDADE AO VIVO")
        self._tree = self._panel(body, 2, "ARQUIVOS DO PROJETO", wrap="none")
        self._tree.tag_configure("dir", foreground=theme.TEXT2)
        self._tree.tag_configure("changed", foreground=theme.CYAN, font=theme.FONT_BOLD)
        self._tree.tag_bind("file", "<Enter>", lambda _e: self._tree.config(cursor="hand2"))
        self._tree.tag_bind("file", "<Leave>", lambda _e: self._tree.config(cursor=""))
        self._log.tag_bind("file", "<Enter>", lambda _e: self._log.config(cursor="hand2"))
        self._log.tag_bind("file", "<Leave>", lambda _e: self._log.config(cursor=""))
        self.reset()

    def _panel(self, parent, column: int, title: str, wrap: str = "word") -> tk.Text:
        frame = theme.keep_solid(tk.Frame(parent, bg=theme.GLASS, highlightthickness=1,
                                          highlightbackground=theme.BORDER))
        frame.grid(row=0, column=column, sticky="nsew", padx=theme.px(4))
        tk.Label(frame, text=title, bg=theme.GLASS, fg=theme.MUTED, font=theme.FONT_SMALL,
                 anchor="w").pack(fill=tk.X, padx=theme.px(10), pady=(theme.px(6), 0))
        text = tk.Text(frame, bg=theme.GLASS, fg=theme.TEXT, font=theme.FONT, wrap=wrap, relief=tk.FLAT,
                       padx=theme.px(10), pady=theme.px(6), width=1, height=1, highlightthickness=0,
                       state=tk.DISABLED, cursor="")
        text.pack(fill=tk.BOTH, expand=True)
        for tag, color in (("muted", theme.MUTED), ("ok", theme.OK), ("bad", theme.DANGER), ("now", theme.CYAN),
                           ("warn", theme.WARN), ("text", theme.TEXT)):
            text.tag_configure(tag, foreground=color)
        text.tag_configure("time", foreground=theme.MUTED, font=theme.FONT_SMALL)
        text.tag_configure("code", foreground=theme.TEXT2, font=theme.FONT_CODE, lmargin1=theme.px(26),
                           lmargin2=theme.px(26))
        if column == 1:
            text.tag_configure("file", underline=True)
        text.bind("<MouseWheel>", lambda e: text.yview_scroll(int(-e.delta / 120), "units"))
        return text

    # ── called by the window ─────────────────────────────────────────────────

    def reset(self) -> None:
        self._changed.clear()
        self._images.clear()
        self._steps = []
        self._show_project()
        self._write(self._plan, [("O plano aparece aqui quando o pedido tiver várias etapas.", "muted")], clear=True)
        self._write(self._log, [(HINT, "muted"), ("\n\n", "")], clear=True)
        self.refresh_tree()
        self.busy(False)

    def busy(self, working: bool) -> None:
        self._busy = working
        if working:
            self._started = time.monotonic()
            self._stop.pack(side=tk.LEFT, padx=theme.px(4), pady=(0, theme.px(8)))
            self._tick()
        else:
            self._stop.pack_forget()
            self._dot.config(fg=theme.OK)
            self._state.set("Pronto" + (f" · {len(self._changed)} arquivo(s) mudaram nesta sessão"
                                        if self._changed else ""))

    def _tick(self) -> None:
        if not self._busy:
            return
        seconds = int(time.monotonic() - self._started)
        self._dot.config(fg=theme.CYAN if seconds % 2 == 0 else theme.VIOLET)
        done = sum(s["estado"] == "feito" for s in self._steps)
        plan = f" · passo {min(done + 1, len(self._steps))} de {len(self._steps)}" if self._steps else ""
        self._state.set(f"Trabalhando{plan} · {seconds // 60}:{seconds % 60:02d}")
        self.after(1000, self._tick)

    def plan(self, steps: list[dict]) -> None:
        self._steps = steps
        parts = []
        for step in steps:
            mark, tag = _PLAN[step["estado"]]
            parts += [(f"{mark} ", tag), (step["texto"] + "\n", "text" if step["estado"] != "pendente" else "muted")]
        done = sum(s["estado"] == "feito" for s in steps)
        parts.append((f"\n{done} de {len(steps)} passos feitos", "muted"))
        self._write(self._plan, parts, clear=True)

    def activity(self, data: dict) -> None:
        kind, text = data.get("tipo", ""), str(data.get("texto", ""))
        mark, tag = _KIND.get(kind, ("·", "text"))
        if kind == "pesquisa":
            text = f"Pesquisou \"{text}\""
        elif kind == "leitura":
            text = f"Leu {text}"
        elif kind == "lista":
            text = f"Olhou {text}"
        elif kind == "ferramenta":
            text = f"Usou {text}"
        self._line(mark, tag, text, file=data.get("arquivo"))
        if kind == "desfeito":
            self._changed.difference_update(data.get("arquivos", []))
            self.refresh_tree()

    def notice(self, text: str) -> None:
        self._line("!", "warn", text)

    def running(self) -> None:
        self._dot.config(fg=theme.CYAN)

    def output(self, text: str) -> None:
        """A running script's output, as it prints: only the last lines stay readable here."""
        lines = [line for line in str(text).splitlines() if line.strip()][-3:]
        if lines:
            self._write(self._log, [("\n".join(lines) + "\n", "code")])

    def result(self, data: dict) -> None:
        if data.get("parado"):
            self._line("■", "warn", "Script parado")
        elif data.get("tempo_esgotado"):
            self._line("✕", "bad", "O script passou do tempo e foi parado")
        elif data.get("ok"):
            self._line("✓", "ok", f"Script terminou em {data.get('segundos', 0):.1f} s")
        else:
            tail = [line for line in str(data.get("saida", "")).splitlines() if line.strip()][-2:]
            self._line("✕", "bad", "O script deu erro" + (": " + tail[-1][:160] if tail else ""))
        for name in data.get("arquivos", []):
            self._changed.add(str(Path(name)))
            self._line("✎", "ok", f"Mudou {name}", file=name)
            self._picture(name)
        if data.get("arquivos"):
            self.refresh_tree()

    def file_written(self, data: dict) -> None:
        name = str(Path(data["nome"]))
        self._changed.add(name)
        if data.get("editado"):
            self._line("✎", "ok", f"Editou {name}  (−{data.get('menos', 0)} +{data.get('mais', 0)} linhas)", file=name)
        else:
            self._line("✚", "ok", f"Criou {name}  ({data.get('linhas', 0)} linhas)", file=name)
        self._picture(name)
        self.refresh_tree()

    def _picture(self, relative: str) -> None:
        """An image the Smart PI made (a chart), right in the activity; a click opens it full size."""
        path = self._folder() / relative
        if path.suffix.lower() not in IMAGE_TYPES or not path.is_file():
            return
        try:
            from PIL import Image, ImageTk

            with Image.open(path) as image:
                self._log.update_idletasks()          # the panel's real width, not 1 before the first layout
                width = max(theme.px(240), self._log.winfo_width() - theme.px(40))
                image.thumbnail((width, theme.px(IMAGE_HEIGHT)))
                photo = ImageTk.PhotoImage(image.copy())
        except (OSError, ValueError, ImportError):
            return
        self._images.append(photo)
        tag = f"img:{relative}"
        self._log.config(state=tk.NORMAL)
        start = self._log.index("end-1c")
        self._log.image_create(tk.END, image=photo, padx=theme.px(26), pady=theme.px(4))
        self._log.tag_add(tag, start, "end-1c")
        self._log.insert(tk.END, "\n")
        self._log.see(tk.END)
        self._log.config(state=tk.DISABLED)
        self._log.tag_bind(tag, "<Button-1>", lambda _e: os.startfile(path))
        self._log.tag_bind(tag, "<Enter>", lambda _e: self._log.config(cursor="hand2"))
        self._log.tag_bind(tag, "<Leave>", lambda _e: self._log.config(cursor=""))

    def stopped(self) -> None:
        self._line("■", "warn", "Parado")

    def refused(self) -> None:
        self._line("■", "warn", "Recusado")

    # ── project ──────────────────────────────────────────────────────────────

    def _show_project(self) -> None:
        folder = self._folder()
        self._project.set(f"Copiloto local · projeto {folder.name}")
        self._path.set(str(folder))

    def refresh_tree(self) -> None:
        folder = self._folder()
        rows: list[tuple[str, str, str]] = []           # (indent + name, tag, relative path)
        for root, dirs, files in os.walk(folder):
            dirs[:] = sorted(d for d in dirs if not runner.skip_dir(d))
            depth = len(Path(root).relative_to(folder).parts)
            if depth:
                rows.append(("  " * (depth - 1) + "▸ " + Path(root).name + "\n", "dir", ""))
            for name in sorted(files):
                relative = str(Path(root, name).relative_to(folder))
                rows.append(("  " * depth + ("● " if relative in self._changed else "  ") + name + "\n",
                             "changed" if relative in self._changed else "text", relative))
            if len(rows) > TREE_LIMIT:
                rows.append(("… mais arquivos\n", "muted", ""))
                break
        self._tree.config(state=tk.NORMAL)
        self._tree.delete("1.0", tk.END)
        if not rows:
            self._tree.insert(tk.END, "A pasta está vazia.", "muted")
        for text, tag, relative in rows:
            tags = (tag,) if not relative else (tag, "file", f"open:{relative}")
            self._tree.insert(tk.END, text, tags)
            if relative:
                self._tree.tag_bind(f"open:{relative}", "<Button-1>", lambda _e, r=relative: self._open_file(r))
        self._tree.config(state=tk.DISABLED)

    def _open_vscode(self) -> None:
        if not vscode.open_project(self._folder()):
            self.notice("O VS Code não está instalado: abri a pasta no Explorer.")

    def _open_file(self, relative: str) -> None:
        if not vscode.open_project(self._folder(), relative):
            os.startfile(self._folder() / relative)

    def _connect_menu(self) -> None:
        """The other ways to use the Smart PI: a panel inside VS Code and the `pi` command in a terminal."""
        menu = tk.Menu(self, tearoff=False, bg=theme.GLASS_HI, fg=theme.TEXT, activebackground=theme.HOVER,
                       activeforeground=theme.TEXT, font=theme.FONT)
        menu.add_command(label="Instalar o painel do Smart PI no VS Code",
                         command=lambda: self._install("Instalando o painel no VS Code…", vscode.install_panel))
        menu.add_command(label="Instalar o comando pi no terminal",
                         command=lambda: self._install("Instalando o comando pi…", vscode.install_command))
        menu.tk_popup(self.winfo_pointerx(), self.winfo_pointery())

    def _install(self, start: str, install) -> None:
        self._line("⚙", "now", start)

        def work():
            try:
                said = install()
            except Exception as e:                # noqa: BLE001 — shown to the person, the app goes on
                said = f"Não consegui instalar: {e}"
            self.after(0, self._line, "✓", "ok", said)
        threading.Thread(target=work, daemon=True, name="smart-install").start()

    def _undo_clicked(self) -> None:
        if self._busy:
            self.notice("Espere o pedido terminar (ou clique em Parar) para desfazer.")
            return
        if not self._on_undo():
            self.notice("Não há pedido para desfazer: o último não mudou arquivos, ou já foi desfeito.")

    def _switch_menu(self) -> None:
        menu = tk.Menu(self, tearoff=False, bg=theme.GLASS_HI, fg=theme.TEXT, activebackground=theme.HOVER,
                       activeforeground=theme.TEXT, font=theme.FONT)
        current = str(self._folder())
        for path in self._recent():
            if path != current:
                menu.add_command(label=f"{Path(path).name}   —   {path}", command=lambda p=path: self._switch(p))
        if menu.index(tk.END) is not None:
            menu.add_separator()
        menu.add_command(label="Escolher outra pasta…", command=lambda: self._switch(None))
        menu.tk_popup(self.winfo_pointerx(), self.winfo_pointery())

    def _switch(self, path: str | None) -> None:
        if self._busy:
            self.notice("Espere o pedido terminar para trocar de projeto.")
            return
        if self._on_switch(path):
            self.reset()
            self._line("▸", "now", f"Projeto agora: {self._folder()}")

    # ── text helpers ─────────────────────────────────────────────────────────

    def _line(self, mark: str, tag: str, text: str, file: str | None = None) -> None:
        parts = [(time.strftime("%H:%M:%S  "), "time"), (f"{mark}  ", tag)]
        if file:
            prefix, _, rest = text.partition(file)
            parts += [(prefix, "text"), (file, ("text", "file", f"open:{file}")), (rest + "\n", "text")]
        else:
            parts.append((text + "\n", "text" if tag in ("ok", "now", "muted") else tag))
        self._write(self._log, parts)
        if file:
            self._log.tag_bind(f"open:{file}", "<Button-1>", lambda _e, r=file: self._open_file(r))

    @staticmethod
    def _write(widget: tk.Text, parts: list[tuple[str, str | tuple]], clear: bool = False) -> None:
        widget.config(state=tk.NORMAL)
        if clear:
            widget.delete("1.0", tk.END)
        for text, tags in parts:
            widget.insert(tk.END, text, tags if isinstance(tags, tuple) else (tags,) if tags else ())
        widget.see(tk.END)
        widget.config(state=tk.DISABLED)

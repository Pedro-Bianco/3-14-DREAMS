"""A model's markdown shown in a Tk Text: headings, bold, lists, tables, code, quotes and clickable links.

Only what a chat answer uses; anything else stays as plain text."""

import re
import tkinter as tk
import webbrowser

from pidreams.ui import theme

_INLINE = re.compile(r"\*\*(.+?)\*\*|`([^`]+)`|\[([^\]]+)\]\((https?://[^)\s]+)\)|(https?://[^\s)>\]]+)")
_TABLE_RULE = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")
_LIST = re.compile(r"^(\s*)([-*•]|\d+[.)])\s+(.*)$")


def setup(text: tk.Text) -> None:
    """The tags, once per widget."""
    pad = theme.px(18)
    text.tag_configure("md_h", foreground=theme.CYAN, font=theme.FONT_SECTION, spacing1=theme.px(8),
                       spacing3=theme.px(2))
    text.tag_configure("md_b", font=theme.FONT_BOLD)
    text.tag_configure("md_code", font=theme.FONT_CODE, background=theme.INPUT, foreground=theme.TEXT)
    text.tag_configure("md_block", font=theme.FONT_CODE, background=theme.INPUT, foreground=theme.TEXT,
                       lmargin1=pad, lmargin2=pad)
    text.tag_configure("md_li", lmargin1=pad, lmargin2=pad + theme.px(14))
    text.tag_configure("md_quote", foreground=theme.TEXT2, lmargin1=pad, lmargin2=pad)
    text.tag_configure("md_table", font=theme.FONT_CODE, foreground=theme.TEXT, lmargin1=pad, lmargin2=pad)
    text.tag_configure("md_table_head", font=(theme.CODE_FAMILY, theme.FONT_CODE[1], "bold"), foreground=theme.CYAN,
                       lmargin1=pad, lmargin2=pad)
    text.tag_configure("md_link", foreground=theme.CYAN, underline=True)
    text.tag_bind("md_link", "<Enter>", lambda _e: text.config(cursor="hand2"))
    text.tag_bind("md_link", "<Leave>", lambda _e: text.config(cursor=""))


def insert(text: tk.Text, markdown: str, base: str = "agent_text") -> None:
    """Appends the markdown at the end of the widget (which must be in NORMAL state)."""
    lines = markdown.strip("\n").splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.strip().startswith("```"):
            block = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                block.append(lines[i])
                i += 1
            text.insert(tk.END, "\n".join(block) + "\n", (base, "md_block"))
        elif line.lstrip().startswith("|") and i + 1 < len(lines) and _TABLE_RULE.match(lines[i + 1]):
            rows = [_cells(line)]
            i += 2
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                rows.append(_cells(lines[i]))
                i += 1
            _table(text, rows, base)
            continue
        elif m := re.match(r"^\s*#{1,6}\s+(.*)$", line):
            text.insert(tk.END, _plain(m.group(1)) + "\n", (base, "md_h"))
        elif m := _LIST.match(line):
            mark = "•" if m.group(2) in "-*•" else m.group(2)
            text.insert(tk.END, f"{mark} ", (base, "md_li"))
            _inline(text, m.group(3), (base, "md_li"))
            text.insert(tk.END, "\n", (base, "md_li"))
        elif line.startswith(">"):
            _inline(text, line.lstrip("> "), (base, "md_quote"))
            text.insert(tk.END, "\n", (base, "md_quote"))
        elif re.match(r"^\s*(-{3,}|\*{3,})\s*$", line):
            text.insert(tk.END, "\n", base)
        else:
            _inline(text, line, (base,))
            text.insert(tk.END, "\n", base)
        i += 1


def _cells(line: str) -> list[str]:
    return [_plain(c.strip()) for c in line.strip().strip("|").split("|")]


def _table(text: tk.Text, rows: list[list[str]], base: str) -> None:
    """Columns aligned in a monospace font; cells too long are cut so a row fits the chat."""
    columns = max(len(r) for r in rows)
    rows = [r + [""] * (columns - len(r)) for r in rows]
    widths = [min(28, max(len(r[c]) for r in rows)) for c in range(columns)]
    for n, row in enumerate(rows):
        cells = [(cell if len(cell) <= widths[c] else cell[:widths[c] - 1] + "…").ljust(widths[c])
                 for c, cell in enumerate(row)]
        text.insert(tk.END, "  ".join(cells).rstrip() + "\n", (base, "md_table_head" if n == 0 else "md_table"))


def _plain(value: str) -> str:
    return _INLINE.sub(lambda m: m.group(1) or m.group(2) or m.group(3) or m.group(5), value)


def _inline(text: tk.Text, value: str, tags: tuple) -> None:
    at = 0
    for m in _INLINE.finditer(value):
        text.insert(tk.END, value[at:m.start()], tags)
        bold, code, label, url, bare = m.groups()
        if bold is not None:
            text.insert(tk.END, bold, tags + ("md_b",))
        elif code is not None:
            text.insert(tk.END, code, tags + ("md_code",))
        else:
            link = url or bare
            # One tag per link: the click must know which address it is.
            name = f"md_url_{abs(hash(link))}"
            text.tag_bind(name, "<Button-1>", lambda _e, u=link: webbrowser.open(u))
            text.insert(tk.END, label or bare, tags + ("md_link", name))
        at = m.end()
    text.insert(tk.END, value[at:], tags)

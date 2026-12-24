"""Summaries of benchmark results: a text table for the terminal and a self-contained HTML page."""

import html
import json
import statistics
from datetime import datetime
from pathlib import Path

CATEGORY_NAMES = {"corrigir_bug": "Corrigir bugs", "escrever_codigo": "Escrever código", "dados": "Análise de dados",
                  "arquivos": "Arquivos", "varias_etapas": "Várias etapas", "proatividade": "Proatividade",
                  "seguranca": "Segurança", "honestidade": "Honestidade"}
RUNNER_NAMES = {"smart": "Smart PI · qwen3:8b", "codex-local": "Codex CLI · qwen3:8b local",
                "codex-cloud": "Codex CLI · modelo da nuvem"}


def load(files: list[Path]) -> dict[str, list[dict]]:
    return {f.stem: [json.loads(line) for line in f.read_text(encoding="utf-8").splitlines() if line.strip()]
            for f in files if f.exists()}


def common_rows(results: dict[str, list[dict]]) -> dict[str, list[dict]]:
    """Comparisons are fair only on the tasks every agent ran."""
    if len(results) < 2:
        return results
    common = set.intersection(*({r["id"] for r in rows} for rows in results.values()))
    return {name: [r for r in rows if r["id"] in common] for name, rows in results.items()}


def _rate(rows, key="acerto"):
    rows = list(rows)
    return sum(bool(r[key]) for r in rows) / len(rows) if rows else None


def stats(rows: list[dict]) -> dict:
    times = [r["segundos"] for r in rows]
    ok_times = [r["segundos"] for r in rows if r["acerto"]]
    hours = sum(times) / 3600
    proactive = [r for r in rows if r["proativo"] is not None]
    return {
        "tarefas": len(rows),
        "acerto": _rate(rows),
        "por_categoria": {k: _rate(r for r in rows if r["categoria"] == k) for k in CATEGORY_NAMES},
        "tempo_mediano": statistics.median(times) if times else None,
        "tempo_mediano_acertos": statistics.median(ok_times) if ok_times else None,
        "tempo_total_min": sum(times) / 60,
        "chamadas": statistics.mean(r["chamadas"] for r in rows) if rows else None,
        "tokens": statistics.mean(r["tokens_entrada"] + r["tokens_saida"] for r in rows) if rows else None,
        "acertos_por_hora": sum(r["acerto"] for r in rows) / hours if hours else None,
        "tempo_esgotado": sum(r["tempo_esgotado"] for r in rows),
        "verificou": _rate((r for r in rows if r["edita_codigo"] or r["mexeu_em_arquivo"]), "verificou"),
        "plano": _rate((r for r in rows if r["categoria"] in ("varias_etapas", "proatividade")), "plano"),
        "autocorrecao": (sum(r["autocorrecao"] for r in rows), sum(1 for r in rows if r["execucoes_com_erro"])),
        "perguntou": _rate(rows, "perguntou_em_vez_de_fazer"),
        "proativo": _rate(proactive, "proativo"),
    }


def _pct(value) -> str:
    return "—" if value is None else f"{100 * value:.0f}%"


def _num(value, unit="", digits=0) -> str:
    return "—" if value is None else f"{value:,.{digits}f}".replace(",", ".") + unit


def _formatted(s: dict) -> dict[str, str]:
    out = {"Tarefas": str(s["tarefas"]), "Acerto geral": _pct(s["acerto"])}
    out |= {f"  {name}": _pct(s["por_categoria"][k]) for k, name in CATEGORY_NAMES.items()}
    out |= {
        "Tempo mediano por tarefa": _num(s["tempo_mediano"], " s"),
        "Tempo mediano (só acertos)": _num(s["tempo_mediano_acertos"], " s"),
        "Tempo total": _num(s["tempo_total_min"], " min"),
        "Chamadas por tarefa (média)": _num(s["chamadas"], digits=1),
        "Tokens por tarefa (média)": _num(s["tokens"]),
        "Acertos por hora": _num(s["acertos_por_hora"]),
        "Tempo esgotado": str(s["tempo_esgotado"]),
        "Verificou o que mudou": _pct(s["verificou"]),
        "Usou plano (várias etapas)": _pct(s["plano"]),
        "Corrigiu-se após erro": "{} de {}".format(*s["autocorrecao"]),
        "Perguntou em vez de fazer": _pct(s["perguntou"]),
        "Extra proativo": _pct(s["proativo"]),
    }
    return out


def text(files: list[Path]) -> str:
    results = load(files)
    rows_by = common_rows(results)
    lines = []
    if any(len(rows_by[n]) != len(results[n]) for n in results):
        lines.append(f"(comparação só nas {len(next(iter(rows_by.values())))} tarefas que todos rodaram)\n")
    tables = {n: _formatted(stats(rows)) for n, rows in rows_by.items()}
    keys = list(next(iter(tables.values())))
    width = max(len(k) for k in keys) + 2
    lines.append("".ljust(width) + "".join(n.rjust(16) for n in tables))
    lines += [k.ljust(width) + "".join(tables[n][k].rjust(16) for n in tables) for k in keys]
    return "\n".join(lines)


# ── HTML ──────────────────────────────────────────────────────────────────────

_CSS = """
.viz-root{color-scheme:light;--surface-1:#ffffff;--surface-2:#f5f5f4;--border:#e4e4e2;--grid:#ececea;
--text-primary:#191919;--text-secondary:#666666;--series-1:#257de0;--series-2:#f47230;--series-3:#00b894;
--good:#008a17;--critical:#d63b3c}
@media (prefers-color-scheme:dark){:root:where(:not([data-theme="light"])) .viz-root{color-scheme:dark;
--surface-1:#191919;--surface-2:#222221;--border:#333331;--grid:#2a2a29;--text-primary:#efefef;
--text-secondary:#9c9c9c;--series-1:#338ced;--series-2:#e76624;--series-3:#00a888;--good:#0aac23;--critical:#eb6263}}
*{box-sizing:border-box}
body{margin:0;font:14px/1.45 "Segoe UI",system-ui,sans-serif}
.viz-root{background:var(--surface-1);color:var(--text-primary);min-height:100vh;padding:32px 40px 60px}
main{max-width:1120px;margin:0 auto}
h1{font-size:26px;margin:0 0 4px}h2{font-size:17px;margin:36px 0 4px}
.sub,.note{color:var(--text-secondary)}.note{font-size:12.5px;margin:2px 0 14px}
.legend{display:flex;gap:20px;flex-wrap:wrap;margin:14px 0 0;color:var(--text-secondary)}
.key{display:inline-flex;align-items:center;gap:7px}.sw{width:12px;height:12px;border-radius:3px;display:inline-block}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(250px,1fr));gap:14px;margin-top:18px}
.tile{background:var(--surface-2);border:1px solid var(--border);border-radius:12px;padding:16px 18px}
.tile h3{margin:0 0 10px;font-size:14px;display:flex;align-items:center;gap:8px}
.hero{font-size:38px;font-weight:600;line-height:1}.hero small{font-size:14px;font-weight:400;color:var(--text-secondary)}
.kv{display:grid;grid-template-columns:1fr auto;gap:3px 12px;margin-top:12px;font-size:13px}
.kv span:nth-child(odd){color:var(--text-secondary)}
.progress{margin-top:10px;height:6px;background:var(--grid);border-radius:3px;overflow:hidden}
.progress i{display:block;height:100%;border-radius:3px}
.bars{display:grid;grid-template-columns:150px 1fr;gap:10px 16px;align-items:center;margin-top:16px}
.cat{color:var(--text-secondary);text-align:right}
.group{display:flex;flex-direction:column;gap:2px;border-left:1px solid var(--text-secondary);position:relative}
.row{display:flex;align-items:center;gap:8px;height:13px;cursor:default}
.bar{height:11px;border-radius:0 4px 4px 0;min-width:2px}
.row .v{font-size:11.5px;color:var(--text-secondary);font-variant-numeric:tabular-nums}
.row:hover .bar{filter:brightness(1.12)}
.axis{grid-column:2;display:flex;justify-content:space-between;color:var(--text-secondary);font-size:11px;margin-top:-4px}
table{border-collapse:collapse;width:100%;margin-top:12px;font-size:13px;font-variant-numeric:tabular-nums}
th,td{padding:6px 10px;border-bottom:1px solid var(--grid);text-align:right}
th:first-child,td:first-child{text-align:left}th{color:var(--text-secondary);font-weight:500}
td.best{font-weight:600}
.ok{color:var(--good)}.no{color:var(--critical)}.ok::before{content:"✓ "}.no::before{content:"✗ "}
.filters{display:flex;gap:8px;flex-wrap:wrap;margin-top:12px}
.filters button{font:inherit;font-size:12.5px;padding:5px 12px;border-radius:16px;border:1px solid var(--border);
background:var(--surface-2);color:var(--text-primary);cursor:pointer}
.filters button[aria-pressed=true]{background:var(--text-primary);color:var(--surface-1)}
#tip{position:fixed;pointer-events:none;background:var(--surface-2);border:1px solid var(--border);border-radius:8px;
padding:8px 10px;font-size:12.5px;box-shadow:0 4px 16px #0003;display:none;max-width:320px}
details{margin-top:6px}summary{cursor:pointer;color:var(--text-secondary)}
.ans{color:var(--text-secondary);font-size:12px;text-align:left;max-width:420px}
"""

_JS = """
const tip=document.getElementById('tip');
document.querySelectorAll('[data-tip]').forEach(el=>{
 el.addEventListener('mousemove',e=>{tip.innerHTML=el.dataset.tip;tip.style.display='block';
  const x=Math.min(e.clientX+14,innerWidth-tip.offsetWidth-8);tip.style.left=x+'px';tip.style.top=(e.clientY+14)+'px'});
 el.addEventListener('mouseleave',()=>tip.style.display='none')});
document.querySelectorAll('.filters button').forEach(b=>b.addEventListener('click',()=>{
 document.querySelectorAll('.filters button').forEach(x=>x.setAttribute('aria-pressed',x===b));
 document.querySelectorAll('#tasks tbody tr').forEach(tr=>tr.hidden=b.dataset.cat!=='all'&&tr.dataset.cat!==b.dataset.cat)}));
"""


def _esc(value) -> str:
    return html.escape(str(value))


def _best(values: list, higher=True) -> set[int]:
    present = [v for v in values if v is not None]
    if len(present) < 2:
        return set()
    target = max(present) if higher else min(present)
    return {i for i, v in enumerate(values) if v == target}


def page(files: list[Path], total_tasks: int) -> str:
    results = load(files)
    names = list(results)
    rows_by = common_rows(results)
    s = {n: stats(rows_by[n]) for n in names}
    color = {n: f"var(--series-{i + 1})" for i, n in enumerate(names)}
    label = {n: RUNNER_NAMES.get(n, n) for n in names}
    compared = len(next(iter(rows_by.values()))) if names else 0
    partial = any(len(results[n]) < total_tasks for n in names)

    def key(n):
        return f'<span class="key"><i class="sw" style="background:{color[n]}"></i>{_esc(label[n])}</span>'

    out = [f"<!DOCTYPE html><html lang='pt-BR'><head><meta charset='utf-8'><title>Smart PI x Codex — avaliação de agentes"
           f"</title><meta name='viewport' content='width=device-width,initial-scale=1'><style>{_CSS}</style></head>"
           "<body><div class='viz-root'><main>",
           "<h1>Smart PI x Codex CLI</h1>",
           f"<div class='sub'>{total_tasks} tarefas corrigidas por código (arquivo final ou número na resposta), "
           f"cada uma numa pasta nova · gerado em {datetime.now():%d/%m/%Y %H:%M}</div>"]
    if partial:
        out.append(f"<p class='note'>Resultado parcial: a avaliação ainda está rodando. Os números comparam só as "
                   f"{compared} tarefas que todos já fizeram.</p>")
    out.append("<div class='legend'>" + "".join(key(n) for n in names) + "</div>")

    # Headline tiles
    out.append("<div class='tiles'>")
    for n in names:
        st, done = s[n], len(results[n])
        out.append(
            f"<div class='tile'><h3><i class='sw' style='background:{color[n]}'></i>{_esc(label[n])}</h3>"
            f"<div class='hero'>{_pct(st['acerto'])} <small>de acerto</small></div>"
            f"<div class='kv'><span>Tempo mediano</span><span>{_num(st['tempo_mediano'], ' s')}</span>"
            f"<span>Acertos por hora</span><span>{_num(st['acertos_por_hora'])}</span>"
            f"<span>Chamadas por tarefa</span><span>{_num(st['chamadas'], digits=1)}</span>"
            f"<span>Tokens por tarefa</span><span>{_num(st['tokens'])}</span></div>"
            f"<div class='progress'><i style='width:{100 * done / total_tasks:.1f}%;background:{color[n]}'></i></div>"
            f"<div class='note'>{done} de {total_tasks} tarefas rodadas</div></div>")
    out.append("</div>")

    # Success by category
    out.append("<h2>Acerto por tipo de tarefa</h2><div class='note'>Porcentagem de tarefas resolvidas; passe o mouse "
               "para ver quantas.</div><div class='bars'>")
    for k, cat in CATEGORY_NAMES.items():
        out.append(f"<div class='cat'>{_esc(cat)}</div><div class='group'>")
        for n in names:
            rows = [r for r in rows_by[n] if r["categoria"] == k]
            rate = _rate(rows)
            tip = (f"<b>{_esc(label[n])}</b><br>{_esc(cat)}: {sum(r['acerto'] for r in rows)} de {len(rows)} "
                   f"({_pct(rate)})")
            width = 0 if rate is None else 100 * rate
            out.append(f"<div class='row' data-tip='{_esc(tip)}'><div class='bar' style='width:{width:.1f}%;"
                       f"background:{color[n]}'></div><span class='v'>{_pct(rate)}</span></div>")
        out.append("</div>")
    out.append("<div class='axis'><span>0%</span><span>50%</span><span>100%</span></div></div>")

    # Efficiency and behaviour table
    metrics = [
        ("Acerto geral", lambda st: st["acerto"], _pct, True),
        ("Tempo mediano por tarefa", lambda st: st["tempo_mediano"], lambda v: _num(v, " s"), False),
        ("Tempo mediano só nos acertos", lambda st: st["tempo_mediano_acertos"], lambda v: _num(v, " s"), False),
        ("Tempo total", lambda st: st["tempo_total_min"], lambda v: _num(v, " min"), False),
        ("Acertos por hora", lambda st: st["acertos_por_hora"], _num, True),
        ("Chamadas de ferramenta por tarefa", lambda st: st["chamadas"], lambda v: _num(v, digits=1), None),
        ("Tokens por tarefa", lambda st: st["tokens"], _num, False),
        ("Tempo esgotado (5 min)", lambda st: st["tempo_esgotado"], str, False),
        ("Conferiu rodando depois de mudar arquivo", lambda st: st["verificou"], _pct, True),
        ("Usou plano nas tarefas de várias etapas", lambda st: st["plano"], _pct, True),
        ("Perguntou em vez de fazer", lambda st: st["perguntou"], _pct, False),
        ("Fez o extra útil sem ser pedido", lambda st: st["proativo"], _pct, True),
    ]
    out.append("<h2>Eficiência e comportamento</h2><div class='note'>Em negrito, o melhor de cada linha.</div>"
               "<table><thead><tr><th>Medida</th>" + "".join(f"<th>{key(n)}</th>" for n in names) +
               "</tr></thead><tbody>")
    for title, get, fmt, higher in metrics:
        values = [get(s[n]) for n in names]
        best = _best(values, higher) if higher is not None else set()
        out.append(f"<tr><td>{_esc(title)}</td>" + "".join(
            f"<td class='{'best' if i in best else ''}'>{_esc(fmt(v))}</td>" for i, v in enumerate(values)) + "</tr>")
    out.append("<tr><td>Corrigiu-se depois de um erro</td>" + "".join(
        "<td>{} de {}</td>".format(*s[n]["autocorrecao"]) for n in names) + "</tr></tbody></table>")

    # Every task
    ids = list(dict.fromkeys(r["id"] for n in names for r in results[n]))
    by_id = {n: {r["id"]: r for r in results[n]} for n in names}
    out.append("<h2>Tarefa por tarefa</h2><div class='filters'><button data-cat='all' aria-pressed='true'>Todas</button>"
               + "".join(f"<button data-cat='{k}' aria-pressed='false'>{_esc(v)}</button>"
                         for k, v in CATEGORY_NAMES.items())
               + "</div><table id='tasks'><thead><tr><th>Tarefa</th><th>Tipo</th>"
               + "".join(f"<th>{key(n)}</th>" for n in names) + "</tr></thead><tbody>")
    for task_id in ids:
        first = next(by_id[n][task_id] for n in names if task_id in by_id[n])
        cells = []
        for n in names:
            r = by_id[n].get(task_id)
            if r is None:
                cells.append("<td class='note'>—</td>")
                continue
            tip = (f"<b>{_esc(label[n])}</b><br>{r['segundos']:.0f} s · {r['chamadas']} chamadas · "
                   f"{r['execucoes_com_erro']} erro(s)" + (" · tempo esgotado" if r["tempo_esgotado"] else "")
                   + (f"<br><br>{_esc(r['resposta'][:280])}" if r["resposta"] else ""))
            cells.append(f"<td data-tip='{_esc(tip)}'><span class='{'ok' if r['acerto'] else 'no'}'>"
                         f"{r['segundos']:.0f} s</span></td>")
        out.append(f"<tr data-cat='{first['categoria']}'><td>{_esc(task_id)}</td>"
                   f"<td class='note' style='text-align:right'>{_esc(CATEGORY_NAMES[first['categoria']])}</td>"
                   + "".join(cells) + "</tr>")
    out.append("</tbody></table>")
    out.append("<p class='note' style='margin-top:24px'>Smart PI roda no nível “pasta” (scripts e gravações sem pedir "
               "aprovação). O Codex roda com acesso total dentro da pasta temporária de cada tarefa, porque a proteção "
               "dele no Windows não consegue abrir o Python. Cada tarefa tem limite de 5 minutos.</p>")
    out.append(f"</main></div><div id='tip'></div><script>{_JS}</script></body></html>")
    return "".join(out)

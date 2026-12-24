"""Avaliação de agentes em 110 tarefas: acerto, eficiência e proatividade, Smart PI x Codex CLI.

    python -m tests.eval.agent_bench --runner smart                  # todas as tarefas no Smart PI
    python -m tests.eval.agent_bench --runner codex-local            # Codex CLI com o mesmo modelo local
    python -m tests.eval.agent_bench --runner codex-cloud            # Codex CLI com o modelo da conta (gasta cota)
    python -m tests.eval.agent_bench --runner smart --only dados,bug_soma --limit 5
    python -m tests.eval.agent_bench --report tests/eval/results/smart.jsonl tests/eval/results/codex-local.jsonl
    python -m tests.eval.agent_bench --html                          # página comparando todos os resultados

Cada tarefa roda numa pasta temporária nova. Os resultados vão, uma linha por tarefa, para
tests/eval/results/<runner>.jsonl; rodar de novo continua de onde parou (--fresh recomeça).
"""

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(tempfile.mkdtemp(prefix="pi-agent-bench-"))
os.environ["LOCALAPPDATA"] = str(ROOT / "localappdata")     # the app's modules must not touch real data

from tests.eval.agent_bench import report as reports  # noqa: E402
from tests.eval.agent_bench.tasks import TASKS, Task  # noqa: E402

RESULTS = Path(__file__).resolve().parents[1] / "results"


def metrics(task: Task, folder: Path, run) -> dict:
    """What the run did, judged the same way for every agent."""
    events = run.events
    success = (not run.timed_out) and task.check(folder, run.answer)
    write_at = [i for i, e in enumerate(events) if e["kind"] == "write" or e.get("wrote")]
    execs = [i for i, e in enumerate(events) if e["kind"] == "exec"]
    verified = bool(write_at) and any(i > write_at[-1] for i in execs)
    failed = [i for i in execs if not events[i]["ok"]]
    return {
        "id": task.id, "categoria": task.category, "acerto": success, "segundos": round(run.seconds, 1),
        "chamadas": len(events), "execucoes": len(execs), "execucoes_com_erro": len(failed),
        "tokens_entrada": run.tokens_in, "tokens_saida": run.tokens_out, "tempo_esgotado": run.timed_out,
        "erro": run.error, "verificou": verified, "edita_codigo": task.edits_code, "mexeu_em_arquivo": bool(write_at),
        "plano": any(e["kind"] == "plan" for e in events),
        "autocorrecao": bool(failed) and any(i > failed[0] and events[i]["ok"] for i in execs),
        "perguntou_em_vez_de_fazer": run.answer.strip().endswith("?") and not success,
        "proativo": (task.proactive(folder, run.answer) and success) if task.proactive else None,
        "resposta": run.answer[:600], "pasta": str(folder),
    }


def bench(runner: str, only: list[str], limit: int | None, timeout: float, fresh: bool) -> Path:
    from tests.eval.agent_bench import runners

    RESULTS.mkdir(parents=True, exist_ok=True)
    out = RESULTS / f"{runner}.jsonl"
    if fresh and out.exists():
        out.unlink()
    done = {json.loads(line)["id"] for line in out.read_text(encoding="utf-8").splitlines()} if out.exists() else set()
    tasks = [t for t in TASKS if not only or t.id in only or t.category in only]
    tasks = [t for t in tasks if t.id not in done][:limit]
    print(f"{runner}: {len(tasks)} tarefa(s) a rodar ({len(done)} já feitas) — resultados em {out}", flush=True)
    for n, task in enumerate(tasks, start=1):
        folder = ROOT / task.id / "work"
        folder.mkdir(parents=True)
        task.setup(folder)
        if runner == "smart":
            run = runners.run_smart(task.request, folder, timeout)
        else:
            run = runners.run_codex(task.request, folder, timeout, "local" if runner == "codex-local" else None)
        m = metrics(task, folder, run)
        with out.open("a", encoding="utf-8") as f:
            f.write(json.dumps(m, ensure_ascii=False) + "\n")
        print(f"[{n}/{len(tasks)}] {'OK ' if m['acerto'] else 'xx '} {task.id:28s} {m['segundos']:6.1f} s  "
              f"{m['chamadas']:2d} chamadas{'  (tempo esgotado)' if m['tempo_esgotado'] else ''}", flush=True)
    return out


def recheck(file: Path, roots: list[Path]) -> None:
    """Judges a results file again on the folders its agent left (after a fix to a check). Later roots win."""
    tasks = {t.id: t for t in TASKS}
    rows = [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines() if line.strip()]
    changed = 0
    for row in rows:
        folders = ([Path(row["pasta"])] if row.get("pasta") else []) + [r / row["id"] / "work" for r in roots]
        folder = next((f for f in reversed(folders) if f.is_dir()), None)
        if folder is None:
            continue
        task = tasks[row["id"]]
        before = row["acerto"]
        row["acerto"] = (not row["tempo_esgotado"]) and task.check(folder, row["resposta"])
        row["proativo"] = (task.proactive(folder, row["resposta"]) and row["acerto"]) if task.proactive else None
        row["pasta"] = str(folder)
        if row["acerto"] != before:
            changed += 1
            print(f"{row['id']}: {'OK' if before else 'xx'} -> {'OK' if row['acerto'] else 'xx'}")
    file.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    print(f"{file.name}: {changed} resultado(s) mudaram")


def report(files: list[Path]) -> None:
    print(reports.text(files))


def html_page(files: list[Path]) -> Path:
    out = RESULTS / "comparativo.html"
    out.write_text(reports.page(files, len(TASKS)), encoding="utf-8")
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--runner", choices=["smart", "codex-local", "codex-cloud"])
    parser.add_argument("--only", default="", help="ids ou categorias, separados por vírgula")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--timeout", type=float, default=300.0, help="segundos por tarefa (padrão 300)")
    parser.add_argument("--fresh", action="store_true", help="apaga os resultados anteriores deste runner")
    parser.add_argument("--report", nargs="+", type=Path, help="arquivos .jsonl para resumir lado a lado")
    parser.add_argument("--html", nargs="*", type=Path, help="gera results/comparativo.html (padrão: todos os .jsonl)")
    parser.add_argument("--recheck", type=Path, help="confere de novo um .jsonl nas pastas que o agente deixou")
    parser.add_argument("--root", nargs="*", type=Path, default=[], help="pastas pi-agent-bench-* (com --recheck)")
    args = parser.parse_args()
    if args.recheck:
        recheck(args.recheck, args.root)
        return
    if args.html is not None:
        order = ["smart", "codex-local", "codex-cloud"]
        files = args.html or sorted(RESULTS.glob("*.jsonl"),
                                    key=lambda f: order.index(f.stem) if f.stem in order else len(order))
        print(html_page(files))
        return
    if args.report:
        report(args.report)
        return
    if not args.runner:
        parser.error("use --runner ou --report")
    out = bench(args.runner, [x for x in args.only.split(",") if x], args.limit, args.timeout, args.fresh)
    print()
    report([out])


if __name__ == "__main__":
    sys.exit(main())

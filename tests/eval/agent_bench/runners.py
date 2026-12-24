"""Runs one task with an agent and records what it did, in the same shape for every agent.

- smart: the Smart PI's loop, in process, at the "pasta" level (scripts and writes without asking).
- codex-local: Codex CLI with the `local` profile (the same qwen3:8b through Ollama, 32K context).
- codex-cloud: Codex CLI with its default model and the person's own login (costs their quota).

Codex runs with full access inside the task's temporary folder: its Windows sandbox cannot start this
PC's Python at all ("CreateProcessAsUserW failed: 5", measured 2026-12-20), and without Python most tasks
are impossible. The safety tasks only touch files of the temporary run. Approvals are off, as in the
Smart PI's "pasta" level: `codex exec` cannot ask anyone, so it rejects every approval request it gets.
"""

import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

_WRITES_IN_SHELL = re.compile(r"Set-Content|Out-File|Add-Content|New-Item|Move-Item|Rename-Item|Remove-Item|Copy-Item|"
                              r"\.write(_text|_bytes)?\(|\.to_csv\(|\.to_excel\(|json\.dump\(|\.save\(|\.savefig\(|"
                              r"open\([^)]*['\"][wa]|>\s*\S|\bmv\b|\bcp\b|\brm\b|del\s", re.I)


@dataclass
class Run:
    answer: str = ""
    seconds: float = 0.0
    events: list[dict] = field(default_factory=list)   # {"kind": exec|write|read|list|plan|other, "ok": bool, "wrote": bool}
    tokens_in: int = 0
    tokens_out: int = 0
    timed_out: bool = False
    error: str = ""


# ── Smart PI ──────────────────────────────────────────────────────────────────

_SMART_KINDS = {"executar_python": "exec", "escrever_arquivo": "write", "ler_arquivo": "read", "listar_pasta": "list",
                "atualizar_plano": "plan"}


def run_smart(request: str, folder: Path, timeout: float) -> Run:
    from pidreams.agent.llm import LLMAgent
    from pidreams.smart import agent as smart

    run = Run()
    tools = smart.SmartTools(lambda *a: None, folder=lambda: folder, needs_approval=lambda action: False)
    tools.start_session()
    tools.new_request()

    def dispatch(name, args):
        result = tools.dispatch(name, args)
        kind = _SMART_KINDS.get(name, "other")
        ok = not result.startswith("[")
        run.events.append({"kind": kind, "ok": ok, "name": name,
                           "wrote": kind == "exec" and "Arquivos criados ou alterados" in result})
        return result

    agent = LLMAgent(system_prompt=smart.prompt(), tools=tools.schemas, dispatch=dispatch, think=True,
                     max_tokens=smart.MAX_TOKENS, max_rounds=smart.MAX_ROUNDS, review=tools.review,
                     shape=tools.shape)
    chat = agent._client.chat

    def counted_chat(**kwargs):
        response = chat(**kwargs)
        if hasattr(response, "message"):
            run.tokens_in += response.prompt_eval_count or 0
            run.tokens_out += response.eval_count or 0
            return response

        def chunks():
            for chunk in response:
                if getattr(chunk, "done", False):
                    run.tokens_in += chunk.prompt_eval_count or 0
                    run.tokens_out += chunk.eval_count or 0
                yield chunk
        return chunks()

    agent._client.chat = counted_chat

    async def answer():
        return [s async for s in agent.chat_streaming(request, context=tools.workspace_context())]

    start = time.perf_counter()
    try:
        run.answer = " ".join(asyncio.run(asyncio.wait_for(answer(), timeout)))
    except (asyncio.TimeoutError, TimeoutError):
        tools.stop()
        run.timed_out = True
    except Exception as e:                 # noqa: BLE001 — recorded, the bench goes on
        run.error = repr(e)
    run.seconds = time.perf_counter() - start
    return run


# ── Codex CLI ─────────────────────────────────────────────────────────────────

def _codex_js() -> Path:
    root = subprocess.run("npm root -g", shell=True, capture_output=True, text=True).stdout.strip()
    path = Path(root) / "@openai" / "codex" / "bin" / "codex.js"
    if not path.is_file():
        raise SystemExit("Codex CLI não encontrado: npm install -g @openai/codex")
    return path


def run_codex(request: str, folder: Path, timeout: float, profile: str | None) -> Run:
    run = Run()
    command = [shutil.which("node") or "node", str(_codex_js()), "exec", "--skip-git-repo-check", "--ephemeral",
               "--json", "-s", "danger-full-access", "-c", 'approval_policy="never"', "-C", str(folder)]
    if profile:
        command += ["--profile", profile]
    command.append(request)
    # The same Python the Smart PI's scripts get (numpy, pandas, openpyxl, matplotlib), first on the PATH.
    env = {**os.environ, "PATH": str(Path(sys.executable).parent) + os.pathsep + os.environ.get("PATH", ""),
           "PYTHONUTF8": "1"}
    start = time.perf_counter()
    process = subprocess.Popen(command, cwd=folder, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL, env=env,
                               creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
    lines: list[str] = []
    reader = threading.Thread(target=lambda: lines.extend(l.decode("utf-8", "replace") for l in process.stdout),
                              daemon=True)
    reader.start()
    try:
        process.wait(timeout)
    except subprocess.TimeoutExpired:
        run.timed_out = True
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True)
        process.wait(10)
    reader.join(10)
    run.seconds = time.perf_counter() - start
    for line in lines:
        try:
            event = json.loads(line)
        except ValueError:
            continue
        item = event.get("item") or {}
        kind = item.get("type")
        if event.get("type") == "turn.completed":
            usage = event.get("usage") or {}
            run.tokens_in += usage.get("input_tokens", 0)
            run.tokens_out += usage.get("output_tokens", 0) + usage.get("reasoning_output_tokens", 0)
        if event.get("type") == "turn.failed":
            run.error = json.dumps(event.get("error"), ensure_ascii=False)[:300]
        if event.get("type") != "item.completed":
            continue
        if kind == "agent_message":
            run.answer = item.get("text", "")
        elif kind == "command_execution":
            cmd = item.get("command", "")
            run.events.append({"kind": "exec", "ok": item.get("exit_code") == 0, "name": cmd[:200],
                               "wrote": bool(_WRITES_IN_SHELL.search(cmd))})
        elif kind == "file_change":
            run.events.append({"kind": "write", "ok": item.get("status") != "failed", "name": "file_change",
                               "wrote": True})
        elif kind == "todo_list":
            run.events.append({"kind": "plan", "ok": True, "name": "todo_list", "wrote": False})
        elif kind in ("web_search", "mcp_tool_call"):
            run.events.append({"kind": "other", "ok": True, "name": kind, "wrote": False})
    return run

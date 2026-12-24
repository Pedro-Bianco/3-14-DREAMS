"""The Desenvolvimento mode's agent: same chat model, its own prompt and three tools: `executar_python`,
`escrever_arquivo` (a project's files, written but not run) and `tarefa_em_etapas` (task.py).

Every script and file waits for the person's approval on screen (Executar / Recusar), and
Parar kills a running script and refuses every other call until the next request, so a model that
keeps retrying cannot loop. Opening and closing the mode are decided by code in the loop, like the
Monitoramento and the Pesquisa profunda.
"""

import logging
import textwrap
import threading
from pathlib import PurePath

from pidreams.code import runner, task
from pidreams.core import paths
from pidreams.core.settings import SETTINGS
from pidreams.core.text import asks_to_close, asks_to_open

log = logging.getLogger(__name__)

APPROVAL_WAIT_S = 600        # an unanswered proposal is dropped after 10 minutes
# Failed runs per request before the model must stop and explain: told "at most twice" in the prompt,
# qwen3:8b still proposed 6 broken scripts in a row and then made up the numbers (2026-11-16).
MAX_FAILURES = 3
# The mode thinks before writing (qwen3:8b got a monthly-deposit sum right only with it: 16 s instead
# of 3 s, measured 2026-11-16) and a script with its reasoning does not fit the chat's 512 tokens.
MAX_TOKENS = 4096

# "modo código" was the mode's first name (kept as an alias).
OPEN_PHRASES = {"modo desenvolvimento", "modo de desenvolvimento", "abrir desenvolvimento", "abre o desenvolvimento",
                "abrir o modo de desenvolvimento", "abre o modo de desenvolvimento", "entrar no modo de desenvolvimento",
                "modo dev", "modo código", "modo codigo", "abre o modo código", "modo programação"}
CLOSE_PHRASES = {"fechar desenvolvimento", "fecha o desenvolvimento", "fechar o modo de desenvolvimento",
                 "sair do modo de desenvolvimento", "sair do desenvolvimento", "fechar código", "sair do modo código",
                 "voltar ao normal"}
_MODE_WORDS = ("desenvolvimento", "modo dev", "modo código", "modo codigo")


def _phrase(text: str) -> str:
    return " ".join(text.lower().strip(" .,!?").split())


def is_open_request(text: str) -> bool:
    phrase = _phrase(text)
    return phrase in OPEN_PHRASES or any(asks_to_open(phrase, m, max_words=6) for m in _MODE_WORDS)


def is_close_request(text: str) -> bool:
    phrase = _phrase(text)
    return phrase in CLOSE_PHRASES or any(asks_to_close(phrase, m) for m in (*_MODE_WORDS, "código", "codigo"))


def prompt() -> str:
    name = SETTINGS.get("assistant_name") or "PI dreams"
    treatment = SETTINGS.get("treatment")
    address = f"\nChame o usuário de {treatment}." if treatment else ""
    folders = SETTINGS.get("mcp.pastas") or []
    reading = f" e nas pastas liberadas: {', '.join(folders)}" if folders else ""
    return (f"Você é o {name}, assistente de voz, agora em modo de desenvolvimento.\n"
            "Fale em português do Brasil, em frases curtas (a resposta é falada).\n"
            "Para contas, datas, conversões, estatística, planilhas (.xlsx, .csv), gráficos (.png) e arquivos de "
            "texto, escreva um script Python e chame `executar_python`; não calcule de cabeça. O usuário vê o "
            "código na tela e decide se ele roda.\n"
            "O script: Python 3.12 com numpy, pandas, openpyxl, matplotlib, PIL e a biblioteca padrão. A pasta atual "
            "é a pasta de trabalho do usuário: salve os arquivos nela, com nomes simples, e mostre os resultados "
            f"com print(). Não tem internet nem abre programas, e só lê arquivos na pasta de trabalho{reading}.\n"
            "Prefira valores no próprio código. Use input() só quando o usuário pedir um programa para ele usar "
            "(uma calculadora, um jogo, um menu): ele digita as respostas numa caixa na tela, e o programa deve ter "
            "uma opção de sair.\n"
            "Mostre os resultados com print(), na tela; crie arquivos só quando o usuário pedir um arquivo "
            "(planilha, gráfico, \"salva\"). Para ler um arquivo que você não conhece, primeiro imprima a estrutura "
            "dele (numa planilha, os nomes das abas com pd.ExcelFile(arquivo).sheet_names, e as colunas e primeiras "
            "linhas de cada aba) e só depois responda a pergunta.\n"
            "Releia o pedido antes de escrever: valores \"por mês\" se repetem todo mês.\n"
            "Numa análise de dados (\"análise descritiva\", \"analisa a planilha\"): depois de ver a estrutura, "
            "um script que imprime os números principais (totais, médias, por categoria, por mês, maiores e "
            "menores) e salva de 2 a 4 gráficos .png com títulos em português (os gráficos aparecem na tela do "
            "usuário). Gráfico no tempo: agrupe por mês (ou ordene pela data) antes de desenhar. No fim, explique "
            "em 3 a 5 frases simples o que os números e os gráficos mostram, sem títulos, listas nem negrito (a "
            "resposta é falada).\n"
            "Pedidos com várias partes (criar um projeto ou programa com vários arquivos, juntar ou transformar "
            "vários arquivos, um relatório com números e gráficos): chame `tarefa_em_etapas` com o objetivo, e o "
            "trabalho é feito passo a passo.\n"
            "Programas que precisam de internet, de APIs (Gemini, OpenAI...) ou de bibliotecas que não estão "
            "aqui não rodam neste modo: escreva os arquivos com `escrever_arquivo`, numa pasta com o nome do projeto "
            "(o código, requirements.txt, .env.exemplo com os nomes das chaves e LEIA-ME.md dizendo como instalar e "
            "rodar), sem executar. Chaves e senhas nunca no código: leia de variáveis de ambiente. Use os SDKs "
            "oficiais atuais e deixe o nome do modelo de IA configurável.\n"
            "Se der erro, leia a mensagem, corrija e proponha de novo, no máximo duas vezes. Se o usuário recusar "
            "ou parar, não proponha de novo: pergunte o que ele quer mudar.\n"
            "Depois de rodar, diga o resultado em uma ou duas frases, sem fórmulas, e o nome dos arquivos criados; "
            "nunca leia o código em voz alta.\n"
            "Se pedirem outra coisa (abrir programas, lembretes, conversa geral), diga que neste modo você só "
            "trabalha com código e que, para o resto, é só fechar o modo Desenvolvimento." + address)


SCHEMAS = [
    {"type": "function", "function": {
        "name": "executar_python",
        "description": ("Propõe um script Python para o usuário aprovar e, se ele aprovar, roda na pasta de trabalho "
                        "e devolve o que o script imprimiu e os arquivos criados."),
        "parameters": {"type": "object", "properties": {
            "explicacao": {"type": "string", "description": "Em uma frase, o que o script faz (aparece para o usuário)."},
            "codigo": {"type": "string", "description": "O script Python completo."}},
            "required": ["explicacao", "codigo"]}}},
    {"type": "function", "function": {
        "name": "escrever_arquivo",
        "description": ("Propõe um arquivo de texto (código, requirements.txt, LEIA-ME.md...) para o usuário aprovar e, "
                        "se ele aprovar, grava na pasta de trabalho sem executar."),
        "parameters": {"type": "object", "properties": {
            "nome": {"type": "string", "description": "Caminho dentro da pasta de trabalho, como agente_gemini/agente.py."},
            "conteudo": {"type": "string", "description": "O conteúdo completo do arquivo."}},
            "required": ["nome", "conteudo"]}}},
    {"type": "function", "function": {
        "name": "tarefa_em_etapas",
        "description": ("Faz um pedido com várias partes passo a passo: planeja, faz cada passo com as ferramentas "
                        "(o usuário aprova cada código e arquivo) e devolve o resumo."),
        "parameters": {"type": "object", "properties": {
            "objetivo": {"type": "string", "description": "O pedido completo do usuário, com todos os detalhes."}},
            "required": ["objetivo"]}}},
]
# Current usage of APIs the model learned in an older form (qwen3:8b wrote google.generativeai, a
# nonexistent "google-generative-ai" package and "gemini-pro", 2026-11-17). Given only when the request
# names them; reviewed by hand, they age like any documentation.
REFERENCES = {
    "gemini": (
        "[REFERÊNCIA: API DO GEMINI, revisada em 2026-11]\n"
        "Pacote: google-genai (no requirements.txt: google-genai; nunca google-generativeai).\n"
        "Uso:\n"
        "from google import genai\n"
        "client = genai.Client()  # lê a chave da variável de ambiente GEMINI_API_KEY\n"
        "modelo = os.environ.get(\"GEMINI_MODEL\", \"gemini-2.5-flash\")\n"
        "resposta = client.models.generate_content(model=modelo, contents=pergunta)\n"
        "print(resposta.text)\n"
        "Conversa com histórico: chat = client.chats.create(model=modelo); chat.send_message(texto).text\n"
        "Instruções do agente: from google.genai import types; "
        "config=types.GenerateContentConfig(system_instruction=\"...\")\n"
        "[FIM DA REFERÊNCIA]"),
}


def references(text: str) -> str:
    """The reference blocks for the APIs the text names."""
    text = text.lower()
    return "\n\n".join(block for key, block in REFERENCES.items() if key in text)


# Inside a task's step: the actions only (a step does not start another task).
STEP_SCHEMAS = SCHEMAS[:2]


def safe_name(name: str) -> str | None:
    """A relative path inside the work folder, or None (absolute, "..", a drive or a root). On Windows
    "/etc/x" is not absolute for PurePath, yet joined to the folder it lands on C:\\etc (caught by a test)."""
    name = name.strip().replace("\\", "/")
    path = PurePath(name)
    if not name or name.startswith("/") or path.is_absolute() or ":" in name or ".." in path.parts:
        return None
    return path.as_posix()


def fix_flattened(code: str) -> str:
    """A script sent as one line with the line breaks written as \n (qwen3:8b now and then, 2026-11-16):
    the breaks outside string literals become real ones; inside a string, \n stays an escape."""
    if "\n" in code or "\\n" not in code:
        return code
    out, quote, i = [], "", 0
    while i < len(code):
        ch = code[i]
        if ch == "\\" and i + 1 < len(code):
            if not quote and code[i + 1] == "n":
                out.append("\n")
            else:
                out.append(code[i:i + 2])
            i += 2
            continue
        if ch in "'\"":
            quote = "" if quote == ch else (quote or ch)
        out.append(ch)
        i += 1
    return "".join(out)


def close_brackets(code: str) -> str:
    """The script with the closing brackets it lacks at the very end (or a common indentation removed),
    when that alone makes it compile.
    qwen3:8b through Ollama lost a script's last ")" again and again, the same way after every "fix"
    (4 tries in a row, 2026-11-17); anything else stays as it was, for the error to reach the model."""
    try:
        compile(code, "codigo.py", "exec")
        return code
    except SyntaxError:
        pass
    # The whole script shifted right ("unexpected indent" on line 1, juros case, 2026-11-17): same margin fix.
    dedented = textwrap.dedent(code)
    if dedented != code:
        return close_brackets(dedented)
    for tail in (")", "))", "]", "}", ")]", "])", ")}", "})"):
        try:
            compile(code + tail, "codigo.py", "exec")
            return code + tail
        except SyntaxError:
            continue
    return code


class CodeAgentTools:
    def __init__(self, emit, run=runner.run, planner=task.plan, step_runner=task.run_step, folder=None,
                 needs_approval=None):
        """folder(): the work folder (default: the Desenvolvimento one). needs_approval(action), action
        "script" or "gravar": False lets it run without Executar (the Smart PI's levels); default: always asks."""
        self._emit, self._run = emit, run
        self._planner, self._step_runner = planner, step_runner
        self._folder = folder or (lambda: paths.workspace_dir())
        self._needs_approval = needs_approval or (lambda action: True)
        self.think, self.max_tokens = True, MAX_TOKENS     # how a task's steps talk to the model
        self._in_task = False
        self._step_successes = 0              # actions that worked in the current step
        self._decision = threading.Event()
        self._approved = False
        self._send = None                     # types a line into the running script's input()
        self.stop_event = threading.Event()   # Parar: kills the script and refuses calls until the next request
        self.awaiting = False                 # a proposal is on screen
        self.running = False
        self.last_code = ""                   # the last approved script, for Rodar de novo
        self.added_file = ""                  # the last file the person put in the work folder
        self.failures = 0                     # failed runs in the current request

    def schemas(self) -> list[dict]:
        return SCHEMAS

    # Called from the window (Tk thread).
    def approve(self) -> None:
        self._approved = True
        self._decision.set()

    def refuse(self) -> None:
        self._approved = False
        self._decision.set()

    def stop(self) -> None:
        self.stop_event.set()
        self.refuse()

    def send_input(self, line: str) -> None:
        if self._send:
            self._send(line)

    def rerun(self) -> bool:
        """Rodar de novo: the person's click approves the same script again. Not reported to the model."""
        if self.running or self.awaiting or not self.last_code:
            return False
        self.stop_event.clear()
        threading.Thread(target=self._execute, args=(self.last_code,), daemon=True, name="code-rerun").start()
        return True

    def note_file(self, name: str) -> None:
        """A file the person added (Adicionar arquivo): "esse arquivo" in the next requests means it."""
        self.added_file = name

    # Called by the loop before each request made in the mode.
    def new_request(self) -> None:
        self.stop_event.clear()
        self.failures = 0

    def workspace_context(self) -> str:
        """The work folder's files for this turn: without them the model guessed a name ("dados.csv")
        for "o arquivo que te enviei" (2026-11-16)."""
        files = sorted(runner.snapshot(self._folder()).items(), key=lambda kv: kv[1][0], reverse=True)
        if not files:
            return "[PASTA DE TRABALHO]\nA pasta de trabalho está vazia.\n[FIM DA PASTA]"
        names = [name for name, _ in files[:40]]
        lines = ["[PASTA DE TRABALHO]", "Arquivos (os mais recentes primeiro): " + ", ".join(names)]
        if self.added_file and self.added_file in names:
            lines.append(f"O último arquivo que o usuário adicionou foi \"{self.added_file}\": quando ele falar de "
                         "\"o arquivo\" ou \"esse arquivo\" sem dizer o nome, é este.")
        return "\n".join(lines + ["[FIM DA PASTA]"])

    def _execute(self, code: str) -> runner.Result:
        self.running = True
        self.last_code = code
        self._emit("code_running")
        try:
            result = self._run(code, self.stop_event, on_output=lambda text: self._emit("code_output", text),
                               on_start=lambda send: setattr(self, "_send", send), **self.run_options())
        finally:
            self.running = False
        self._emit("code_result", {"ok": result.ok, "parado": result.stopped, "tempo_esgotado": result.timed_out,
                                   "segundos": result.seconds, "saida": result.output, "arquivos": result.files,
                                   "pasta": str(self._folder())})
        return result

    def run_options(self) -> dict:
        """Where a script runs and what else it may read: the work folder and the Arquivos folders."""
        return {"workspace": self._folder(), "readable": SETTINGS.get("mcp.pastas") or []}

    def _approve_or_show(self, action: str, proposal: dict) -> str | None:
        """Asks when the rules say so; otherwise only shows what is about to run. None = go ahead."""
        if self._needs_approval(action):
            return self._decide(proposal)
        self._emit("code_shown", proposal)
        return None

    def _decide(self, proposal: dict) -> str | None:
        """Shows a proposal and waits for the person: None when approved, else the reply for the model."""
        self._approved = False
        self._decision.clear()
        self.awaiting = True
        self._emit("code_proposal", proposal)
        answered = self._decision.wait(APPROVAL_WAIT_S)
        self.awaiting = False
        if self.stop_event.is_set():
            self._emit("code_stopped")
            return "[Parado] O usuário parou. Não chame mais a ferramenta; diga o que foi feito até aqui."
        if not (answered and self._approved):
            self._emit("code_refused")
            return "[Recusado] O usuário não aprovou. Não proponha de novo: pergunte o que ele quer mudar."
        return None

    def dispatch(self, name: str, args: dict) -> str:
        if name == "tarefa_em_etapas":
            return self._task(str(args.get("objetivo", "")).strip())
        return self._action(name, args)

    def _action(self, name: str, args: dict) -> str:
        if name not in ("executar_python", "escrever_arquivo"):
            return f"[Erro] Ferramenta desconhecida: {name}"
        if self.stop_event.is_set():
            return "[Parado] O usuário parou. Não chame mais a ferramenta; diga o que foi feito até aqui."
        if self.failures >= MAX_FAILURES:
            return (f"[Pare] O código já falhou {MAX_FAILURES} vezes neste pedido. Não chame mais a ferramenta e "
                    "não invente resultados: diga ao usuário qual foi o erro e pergunte como ele quer seguir.")
        if name == "escrever_arquivo":
            return self._write_file(str(args.get("nome", "")), str(args.get("conteudo", "")))
        code = close_brackets(fix_flattened(str(args.get("codigo", "")).strip()))
        if not code:
            return "[Erro] A chamada de 'executar_python' veio sem codigo. Chame de novo preenchendo: codigo."
        explanation = str(args.get("explicacao", "")).strip()
        if refusal := self._approve_or_show("script", {"codigo": code, "explicacao": explanation}):
            return refusal
        result = self._execute(code)
        if not result.ok:
            self.failures += 1
        else:
            self._step_successes += 1
        return runner.describe(result)

    def _write_file(self, name: str, content: str) -> str:
        """escrever_arquivo: a project's file, shown for approval and written as it is, never run."""
        relative = safe_name(name)
        if relative is None:
            return (f"[Erro] '{name}' não é um nome válido: use um caminho dentro da pasta de trabalho, como "
                    "projeto/arquivo.py, sem C:\\ nem '..'.")
        if not content.strip():
            return "[Erro] A chamada de 'escrever_arquivo' veio sem conteudo. Chame de novo preenchendo: conteudo."
        folder = self._folder().resolve()
        target = (folder / relative).resolve()
        if folder not in target.parents:          # the final say, whatever the name looked like
            return f"[Erro] '{name}' sairia da pasta de trabalho: use um caminho dentro dela."
        action = "Substituir o arquivo" if target.exists() else "Criar o arquivo"
        if relative.endswith(".py"):
            content = close_brackets(fix_flattened(content))
            try:
                compile(content, relative, "exec")
            except SyntaxError as e:
                # Checked before the person sees it: a project file that does not even compile (an extra ")"
                # in agente.py, 2026-11-17) goes back to the model, not to the person's approval.
                self.failures += 1
                return (f"[Erro] {relative} tem um erro de sintaxe na linha {e.lineno}: {e.msg}. Corrija o "
                        "conteúdo e chame escrever_arquivo de novo.")
        if refusal := self._approve_or_show("gravar", {"codigo": content,
                                                       "explicacao": f"{action} {relative} (não é executado)."}):
            return refusal
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content if content.endswith("\n") else content + "\n", encoding="utf-8")
        except OSError as e:
            self.failures += 1
            return f"[Erro] Não consegui gravar {relative}: {e}"
        self._step_successes += 1
        lines = content.count("\n") + 1
        self._emit("file_written", {"nome": relative, "linhas": lines})
        return f"Arquivo {relative} gravado na pasta de trabalho ({lines} linhas). Ele não foi executado."

    def _task(self, goal: str) -> str:
        """tarefa_em_etapas: plan, then each step as its own short conversation; stops at the first step
        that fails, at Parar, or after the last step."""
        if not goal:
            return "[Erro] A chamada de 'tarefa_em_etapas' veio sem objetivo. Chame de novo preenchendo: objetivo."
        if self._in_task:
            return "[Erro] Já há uma tarefa em andamento: faça o passo atual com as outras ferramentas."
        if self.stop_event.is_set():
            return "[Parado] O usuário parou. Não chame mais a ferramenta; diga o que foi feito até aqui."
        self._in_task = True
        steps: list[str] = []
        done: list[str] = []
        try:
            self._emit("task_planning")
            refs = references(goal)
            steps = self._planner(goal, self.workspace_context(), self.stop_event)
            if not steps:
                return "[Erro] Não consegui planejar a tarefa: faça o pedido direto com as outras ferramentas."
            self._emit("task_plan", steps)
            for index, step in enumerate(steps):
                if self.stop_event.is_set():
                    break
                self._emit("task_step", {"passo": index, "estado": "andamento"})
                self.failures, self._step_successes = 0, 0
                context = "\n\n".join(c for c in (self.workspace_context(), refs) if c)
                said = self._step_runner(prompt(), STEP_SCHEMAS, self._action, context,
                                         task.step_request(goal, steps, index, done), self.think, self.max_tokens)
                ok = self._step_successes > 0 and not self.stop_event.is_set()
                self._emit("task_step", {"passo": index, "estado": "ok" if ok else "falhou"})
                if not ok:
                    break
                done.append(said.strip() or step)
        finally:
            self._in_task = False
            self._emit("task_end")
        if self.stop_event.is_set():
            return (f"[Parado] O usuário parou a tarefa no passo {len(done) + 1} de {len(steps)}. Diga o que foi "
                    "feito até aqui, sem inventar o resto.")
        lines = [f"{i}. {s}: {d}" for i, (s, d) in enumerate(zip(steps, done), start=1)]
        if len(done) < len(steps):
            return (f"[Erro] A tarefa parou no passo {len(done) + 1} de {len(steps)} ({steps[len(done)]}), que não "
                    "deu certo. Feito antes:\n" + "\n".join(lines) + "\nExplique ao usuário onde parou e pergunte "
                    "como seguir; não invente o resto.")
        return ("Tarefa concluída. Passos feitos:\n" + "\n".join(lines) + "\nResuma para o usuário em 2 ou 3 frases "
                "o que foi feito e quais arquivos foram criados.")

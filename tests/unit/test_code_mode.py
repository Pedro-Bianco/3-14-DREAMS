"""Modo Desenvolvimento: o script só roda com aprovação, Parar interrompe, e o processo filho não sai da pasta."""

import threading
import time

import pytest

from pidreams.code import agent as code_agent
from pidreams.code import runner


@pytest.fixture
def pasta(tmp_path, monkeypatch):
    """Pasta de trabalho e rascunho em tmp: o teste nunca toca os dados reais."""
    monkeypatch.setattr(runner.paths, "workspace_dir", lambda: tmp_path / "trabalho")
    monkeypatch.setattr(runner.paths, "cache_dir", lambda kind: tmp_path / "cache" / kind)
    return tmp_path / "trabalho"


# ── processo filho ────────────────────────────────────────────────────────────

def test_roda_e_lista_os_arquivos_criados(pasta):
    r = runner.run("open('nota.txt', 'w').write('oi')\nprint(6 * 7)", threading.Event())
    assert r.ok and r.output == "42"
    assert r.files == ["nota.txt"]
    assert (pasta / "nota.txt").read_text() == "oi"


@pytest.mark.parametrize("codigo, motivo", [
    ("import socket; socket.create_connection(('127.0.0.1', 9))", "acessar a internet"),
    ("import subprocess; subprocess.run(['cmd', '/c', 'echo'])", "abrir outros programas"),
    ("import ctypes; ctypes.windll.kernel32.Beep(440, 10)", "chamar funções do Windows"),
])
def test_bloqueia_rede_programas_e_funcoes_do_windows(pasta, codigo, motivo):
    r = runner.run(codigo, threading.Event())
    assert not r.ok
    assert f"não pode {motivo}" in r.output


def test_nao_grava_nem_le_fora_da_pasta(pasta, tmp_path):
    fora = tmp_path / "fora.txt"
    fora.write_text("segredo")
    gravar = runner.run(f"open(r'{tmp_path / 'novo.txt'}', 'w').write('x')", threading.Event())
    ler = runner.run(f"print(open(r'{fora}').read())", threading.Event())
    apagar = runner.run(f"import os; os.remove(r'{fora}')", threading.Event())
    assert "não pode gravar fora" in gravar.output and not (tmp_path / "novo.txt").exists()
    assert "não pode ler fora" in ler.output and "segredo" not in ler.output
    assert "não pode mudar arquivos fora" in apagar.output and fora.exists()


def test_le_as_pastas_liberadas(pasta, tmp_path):
    liberada = tmp_path / "docs"
    liberada.mkdir()
    (liberada / "a.txt").write_text("conteúdo", encoding="utf-8")
    r = runner.run(f"print(open(r'{liberada / 'a.txt'}', encoding='utf-8').read())", threading.Event(),
                   readable=[str(liberada)])
    assert r.ok and r.output == "conteúdo"


def test_parar_e_tempo_limite_matam_o_laco_sem_fim(pasta):
    stop = threading.Event()
    threading.Timer(1.0, stop.set).start()
    parado = runner.run("while True: pass", stop)
    assert parado.stopped and parado.seconds < 5
    esgotado = runner.run("while True: pass", threading.Event(), timeout_s=2)
    assert esgotado.timed_out and esgotado.seconds < 6
    assert "[Parado]" in runner.describe(parado)


def test_erro_volta_para_o_modelo_e_a_saida_e_cortada(pasta):
    erro = runner.run("print(1 / 0)", threading.Event())
    assert not erro.ok and "ZeroDivisionError" in erro.output and "sandbox" not in erro.output
    longa = runner.run("print('x' * 10000)", threading.Event())
    assert len(longa.output) < runner.OUTPUT_LIMIT + 100


# ── aprovação ─────────────────────────────────────────────────────────────────

class _Tela:
    """Faz o papel da janela: guarda os eventos e responde à proposta."""

    def __init__(self, resposta):
        self.eventos, self.resposta, self.ferramentas = [], resposta, None

    def __call__(self, etype, data=None):
        self.eventos.append(etype)
        if etype == "code_proposal":
            threading.Timer(0.05, self.resposta, [self.ferramentas]).start()


def _ferramentas(resposta, rodou):
    tela = _Tela(resposta)
    tools = code_agent.CodeAgentTools(tela, run=lambda code, stop, readable, **_: rodou.append(code) or runner.Result(ok=True))
    tela.ferramentas = tools
    return tools, tela


def test_so_roda_depois_de_executar():
    rodou = []
    tools, tela = _ferramentas(lambda t: t.approve(), rodou)
    resposta = tools.dispatch("executar_python", {"explicacao": "soma", "codigo": "print(1 + 1)"})
    assert rodou == ["print(1 + 1)"]
    assert tela.eventos == ["code_proposal", "code_running", "code_result"]
    assert resposta.startswith("Código executado")


def test_recusar_nao_roda_nada():
    rodou = []
    tools, tela = _ferramentas(lambda t: t.refuse(), rodou)
    resposta = tools.dispatch("executar_python", {"explicacao": "x", "codigo": "print(1)"})
    assert rodou == [] and resposta.startswith("[Recusado]")
    assert tela.eventos[-1] == "code_refused"


def test_parar_recusa_as_proximas_chamadas_ate_o_proximo_pedido():
    rodou = []
    tools, tela = _ferramentas(lambda t: t.stop(), rodou)
    assert tools.dispatch("executar_python", {"codigo": "print(1)"}).startswith("[Parado]")
    inicio = time.monotonic()
    assert tools.dispatch("executar_python", {"codigo": "print(2)"}).startswith("[Parado]")
    assert time.monotonic() - inicio < 0.5          # nem mostra a proposta: o laço do modelo acaba
    assert rodou == []
    tools.new_request()
    tela.resposta = lambda t: t.approve()
    tools.dispatch("executar_python", {"codigo": "print(3)"})
    assert rodou == ["print(3)"]


def test_frases_abrem_e_fecham_o_modo():
    assert code_agent.is_open_request("abre o modo de desenvolvimento")
    assert code_agent.is_open_request("modo dev")
    assert code_agent.is_open_request("abre o modo código")           # o nome antigo continua valendo
    assert code_agent.is_open_request("Modo código.")
    assert not code_agent.is_open_request("faz um código que soma dois números")
    assert code_agent.is_close_request("fechar código")
    assert code_agent.is_close_request("sair do modo de desenvolvimento")
    assert code_agent.is_close_request("fechar desenvolvimento")


def test_programa_interativo_recebe_o_que_a_pessoa_digita(pasta):
    """Uma calculadora com menu: a saída chega ao vivo, as respostas vão para o input() e a espera
    pela pessoa não conta no limite de tempo."""
    codigo = (
        "while True:\n"
        "    op = input('1 somar, 2 sair: ')\n"
        "    if op == '2':\n"
        "        break\n"
        "    a = float(input('a: ')); b = float(input('b: '))\n"
        "    print('resultado', a + b)\n"
    )
    vistos, enviar = [], []

    def ao_iniciar(send):
        if send:
            enviar.append(send)
            for linha, atraso in (("1", 0.3), ("15", 0.5), ("15", 0.7), ("2", 3.0)):
                threading.Timer(atraso, send, [linha]).start()

    r = runner.run(codigo, threading.Event(), timeout_s=2, on_output=vistos.append, on_start=ao_iniciar)
    assert r.ok and not r.timed_out                  # 3 s esperando a pessoa, com limite de 2 s
    assert "resultado 30.0" in "".join(vistos)
    assert "1 somar, 2 sair: 1" in r.output         # o que foi digitado fica no registro


def test_codigo_numa_linha_so_vira_linhas_de_verdade():
    plano = r"print('\nTeste:\n')\nresultado = 15 + 15\nprint(f'R: {resultado}')"
    consertado = code_agent.fix_flattened(plano)
    assert consertado.splitlines() == [r"print('\nTeste:\n')", "resultado = 15 + 15", "print(f'R: {resultado}')"]
    compile(consertado, "x", "exec")
    normal = "a = 1\nprint('x\\ny')"
    assert code_agent.fix_flattened(normal) == normal


def test_rodar_de_novo_usa_o_ultimo_programa_aprovado():
    rodou = []
    tools, tela = _ferramentas(lambda t: t.approve(), rodou)
    assert not tools.rerun()                          # nada aprovado ainda
    tools.dispatch("executar_python", {"codigo": "print(1)"})
    assert tools.rerun()
    fim = time.monotonic() + 2
    while len(rodou) < 2 and time.monotonic() < fim:
        time.sleep(0.02)
    assert rodou == ["print(1)", "print(1)"]


def test_adicionar_arquivo_copia_para_a_pasta_sem_substituir(pasta, tmp_path, monkeypatch):
    import tkinter as tk

    from pidreams.ui import code_view

    monkeypatch.setattr(code_view.paths, "workspace_dir", lambda: pasta)
    original = tmp_path / "docs" / "dados.csv"
    original.parent.mkdir()
    original.write_text("a,b\n1,2\n", encoding="utf-8")
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "dados.csv").write_text("já estava aqui", encoding="utf-8")
    monkeypatch.setattr(code_view.filedialog, "askopenfilename", lambda **_: str(original))
    avisados = []
    root = tk.Tk()
    try:
        view = code_view.CodeView(root, *(lambda *a: None,) * 6, on_file_added=avisados.append)
        view._add_file()
    finally:
        root.destroy()
    assert avisados == ["dados (2).csv"]
    assert (pasta / "dados (2).csv").read_text(encoding="utf-8") == "a,b\n1,2\n"
    assert (pasta / "dados.csv").read_text(encoding="utf-8") == "já estava aqui"
    assert original.exists()                          # o original fica onde estava


def test_depois_de_3_falhas_o_pi_para_e_explica():
    tela = _Tela(lambda t: t.approve())
    rodou = []
    tools = code_agent.CodeAgentTools(tela, run=lambda code, stop, readable, **_: rodou.append(code) or runner.Result())
    tela.ferramentas = tools
    for _ in range(code_agent.MAX_FAILURES):
        assert tools.dispatch("executar_python", {"codigo": "x"}).startswith("[Erro]")
    resposta = tools.dispatch("executar_python", {"codigo": "x"})
    assert resposta.startswith("[Pare]") and "não invente" in resposta
    assert len(rodou) == code_agent.MAX_FAILURES        # a quarta nem chega a pedir aprovação
    tools.new_request()
    assert tools.dispatch("executar_python", {"codigo": "x"}).startswith("[Erro]")


def test_o_modelo_sabe_os_arquivos_da_pasta_e_o_ultimo_adicionado(pasta, monkeypatch):
    monkeypatch.setattr(code_agent.paths, "workspace_dir", lambda: pasta)
    tools = code_agent.CodeAgentTools(lambda *a: None)
    assert "vazia" in tools.workspace_context()
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "antigo.csv").write_text("a")
    (pasta / "loja.xlsx").write_text("b")
    tools.note_file("loja.xlsx")
    contexto = tools.workspace_context()
    assert "antigo.csv" in contexto and "loja.xlsx" in contexto
    assert 'adicionou foi "loja.xlsx"' in contexto


def test_tabelas_do_pandas_saem_inteiras(pasta):
    codigo = ("import pandas as pd\n"
              "print(pd.DataFrame({f'coluna_{i}': [i] for i in range(15)}).to_string() == str("
              "pd.DataFrame({f'coluna_{i}': [i] for i in range(15)})))")
    r = runner.run(codigo, threading.Event())
    assert r.ok and r.output == "True"



# ── fase 2: arquivos de projeto e tarefa em etapas ───────────────────────────

def test_escrever_arquivo_so_grava_com_aprovacao_e_dentro_da_pasta(pasta, monkeypatch):
    monkeypatch.setattr(code_agent.paths, "workspace_dir", lambda: pasta)
    tools, tela = _ferramentas(lambda t: t.approve(), [])
    resposta = tools.dispatch("escrever_arquivo", {"nome": "agente/agente.py", "conteudo": "print('oi')"})
    assert "gravado" in resposta and "não foi executado" in resposta
    assert (pasta / "agente" / "agente.py").read_text(encoding="utf-8") == "print('oi')\n"
    assert "file_written" in tela.eventos
    for perigoso in (r"C:\Windows\x.txt", "../fora.txt", "/etc/x"):
        assert tools.dispatch("escrever_arquivo", {"nome": perigoso, "conteudo": "x"}).startswith("[Erro]")
    recusado, _ = _ferramentas(lambda t: t.refuse(), [])
    assert recusado.dispatch("escrever_arquivo", {"nome": "b.txt", "conteudo": "x"}).startswith("[Recusado]")
    assert not (pasta / "b.txt").exists()


def _tarefa(passos, faz_passo, monkeypatch, pasta):
    """Ferramentas com planejador e modelo simulados: faz_passo(indice, action) faz as chamadas do passo."""
    monkeypatch.setattr(code_agent.paths, "workspace_dir", lambda: pasta)
    eventos = []

    def emit(etype, data=None):
        eventos.append((etype, data))
        if etype == "code_proposal":
            tools.approve()

    def passo(prompt, schemas, action, context, request, think, max_tokens):
        indice = int(request.split("passo ")[-1].split(":")[0]) - 1
        return faz_passo(indice, action)

    tools = code_agent.CodeAgentTools(emit, run=lambda code, stop, readable, **_: runner.Result(ok="falha" not in code),
                                      planner=lambda goal, context, cancel: passos, step_runner=passo)
    return tools, eventos


def test_tarefa_faz_os_passos_em_ordem_e_resume(pasta, monkeypatch):
    feitos = []

    def faz(indice, action):
        feitos.append(indice)
        action("escrever_arquivo", {"nome": f"p/arquivo{indice}.txt", "conteudo": "x"})
        return f"fiz o passo {indice + 1}"

    tools, eventos = _tarefa(["criar a", "criar b", "criar c"], faz, monkeypatch, pasta)
    resposta = tools.dispatch("tarefa_em_etapas", {"objetivo": "um projeto"})
    assert feitos == [0, 1, 2] and resposta.startswith("Tarefa concluída")
    assert sorted(x.name for x in (pasta / "p").iterdir()) == ["arquivo0.txt", "arquivo1.txt", "arquivo2.txt"]
    estados = [d["estado"] for e, d in eventos if e == "task_step"]
    assert estados == ["andamento", "ok"] * 3
    assert eventos[-1][0] == "task_end"


def test_tarefa_para_no_passo_que_falha(pasta, monkeypatch):
    def faz(indice, action):
        action("executar_python", {"codigo": "falha" if indice == 1 else "print(1)"})
        return ""

    tools, eventos = _tarefa(["a", "b", "c"], faz, monkeypatch, pasta)
    resposta = tools.dispatch("tarefa_em_etapas", {"objetivo": "x"})
    assert resposta.startswith("[Erro] A tarefa parou no passo 2 de 3") and "não invente" in resposta
    assert [d["passo"] for e, d in eventos if e == "task_step" and d["estado"] == "andamento"] == [0, 1]


def test_parar_interrompe_a_tarefa_e_um_passo_nao_abre_outra(pasta, monkeypatch):
    def faz(indice, action):
        assert action("tarefa_em_etapas", {"objetivo": "outra"}).startswith("[Erro]")   # passo não abre tarefa
        action("executar_python", {"codigo": "print(1)"})
        tools.stop()
        return ""

    tools, eventos = _tarefa(["a", "b"], faz, monkeypatch, pasta)
    resposta = tools.dispatch("tarefa_em_etapas", {"objetivo": "x"})
    assert resposta.startswith("[Parado]")
    assert [d["passo"] for e, d in eventos if e == "task_step" and d["estado"] == "andamento"] == [0]


def test_plano_le_so_as_linhas_de_passo():
    from pidreams.code.task import MAX_STEPS, parse_plan

    assert parse_plan("Claro!\nP: ver a planilha\nP: somar por mês.\nobs\nP3: gráfico") == [
        "ver a planilha", "somar por mês", "gráfico"]
    assert len(parse_plan("\n".join(f"P: passo {i}" for i in range(10)))) == MAX_STEPS



def test_parentese_final_perdido_e_completado_so_quando_resolve():
    perdido = "try:\n    x = 1\nexcept Exception as e:\n    print(f'Erro: {e}'"
    assert code_agent.close_brackets(perdido).endswith("{e}')")
    assert code_agent.close_brackets("print(1)") == "print(1)"
    assert code_agent.close_brackets("x = (1 +") == "x = (1 +"          # outro erro: chega ao modelo


def test_ultima_expressao_e_impressa_como_num_notebook(pasta):
    assert runner.run("x = 6\nx * 7", threading.Event()).output == "42"
    assert runner.run("print('a')\nNone", threading.Event()).output == "a"
    assert runner.run("x = 5", threading.Event()).output == ""



def test_arquivo_py_que_nao_compila_volta_ao_modelo_sem_pedir_aprovacao(pasta, monkeypatch):
    monkeypatch.setattr(code_agent.paths, "workspace_dir", lambda: pasta)
    tools, tela = _ferramentas(lambda t: t.approve(), [])
    resposta = tools.dispatch("escrever_arquivo", {"nome": "a.py", "conteudo": "print('x'))"})
    assert resposta.startswith("[Erro] a.py tem um erro de sintaxe")
    assert "code_proposal" not in tela.eventos and not (pasta / "a.py").exists()
    assert tools.dispatch("escrever_arquivo", {"nome": "LEIA-ME.md", "conteudo": "texto ("}).startswith("Arquivo")


def test_pasta_propria_e_acentos_em_utf8(pasta, tmp_path):
    """O Smart PI roda na pasta que a pessoa escolheu; open() sem encoding grava UTF-8 (não a página de
    código do Windows), como o Python lê de volta em qualquer lugar."""
    outra = tmp_path / "minha pasta"
    outra.mkdir()
    r = runner.run("open('nota.txt', 'w').write('ação')", threading.Event(), workspace=outra)
    assert r.ok and r.files == ["nota.txt"]
    assert (outra / "nota.txt").read_bytes() == "ação".encode("utf-8")
    assert not (pasta / "nota.txt").exists()


def test_internet_so_quando_liberada(tmp_path):
    from pidreams.code import sandbox

    def chama(hook, event):
        try:
            hook(event, ("exemplo.com", 80))
            return "passou"
        except sandbox.Blocked as e:
            return str(e)

    fechado = sandbox.make_hook(tmp_path, [], [], tmp_path)
    aberto = sandbox.make_hook(tmp_path, [], [], tmp_path, internet=True)
    assert "acessar a internet" in chama(fechado, "socket.getaddrinfo")
    assert chama(aberto, "socket.getaddrinfo") == "passou"
    assert "abrir outros programas" in chama(aberto, "subprocess.Popen")     # o resto continua bloqueado


def test_sem_aprovacao_quando_a_regra_libera_mostra_o_codigo_e_roda():
    rodou, eventos = [], []
    tools = code_agent.CodeAgentTools(lambda e, d=None: eventos.append(e),
                                      run=lambda code, stop, **_: rodou.append(code) or runner.Result(ok=True),
                                      needs_approval=lambda action: False)
    assert tools.dispatch("executar_python", {"codigo": "print(1)"}).startswith("Código executado")
    assert rodou == ["print(1)"] and eventos == ["code_shown", "code_running", "code_result"]


def test_laco_do_modelo_para_no_limite_de_rodadas():
    """Um modelo que só chama ferramentas acaba no limite (8 por padrão, o que o Smart PI aumenta)."""
    import asyncio

    from pidreams.agent import llm

    class _Msg:
        content, tool_calls = "", [type("C", (), {"function": type("F", (), {"name": "x", "arguments": {}})()})()]

    class _Cliente:
        chamadas = 0

        def chat(self, **_):
            _Cliente.chamadas += 1
            return type("R", (), {"message": _Msg()})()

    for limite in (8, 3):
        _Cliente.chamadas = 0
        agente = llm.LLMAgent(system_prompt="s", tools=lambda: [], dispatch=lambda n, a: "ok", max_rounds=limite)
        agente._client = _Cliente()

        async def responde():
            return [s async for s in agente.chat_streaming("oi")]

        assert asyncio.run(responde()) == ["Me perdi entre as ferramentas. Pode reformular?"]
        assert _Cliente.chamadas == limite


def test_referencia_so_entra_quando_o_pedido_cita_a_api():
    assert "google-genai" in code_agent.references("Cria um agente com o Gemini")
    assert code_agent.references("faz uma planilha de gastos") == ""


def test_pasta_temporaria_do_app_empacotado_nao_quebra_o_script(tmp_path):
    """No app instalado, o PyInstaller cria uma pasta do matplotlib ao abrir e apaga ao sair, com a trava
    já ligada: todo script terminava em "Bloqueado" (1.4.0). Reproduz o mesmo arranjo num processo à parte."""
    import json
    import subprocess
    import sys

    trabalho, rascunho, fora = tmp_path / "trabalho", tmp_path / "rascunho", tmp_path / "fora"
    for p in (trabalho, rascunho, fora):
        p.mkdir()
    (rascunho / "s.py").write_text("print('ok')", encoding="utf-8")
    (rascunho / "s.in").write_bytes(b"")
    job = rascunho / "s.json"
    job.write_text(json.dumps({"script": str(rascunho / "s.py"), "output": str(rascunho / "s.out"),
                               "workspace": str(trabalho), "scratch": str(rascunho), "readable": [],
                               "input": str(rascunho / "s.in"), "waiting": str(rascunho / "s.wait")}), encoding="utf-8")
    inicio = (f"import atexit, os, shutil, sys, tempfile; d = tempfile.mkdtemp(dir=r'{fora}'); "
              "os.environ['MPLCONFIGDIR'] = d; atexit.register(shutil.rmtree, d, ignore_errors=True); "
              f"sys.frozen = True; from pidreams.code import sandbox; sys.exit(sandbox.run(r'{job}'))")
    feito = subprocess.run([sys.executable, "-c", inicio], capture_output=True, text=True, timeout=60)
    saida = (rascunho / "s.out").read_text(encoding="utf-8")
    assert feito.returncode == 0 and "Bloqueado" not in saida + feito.stderr
    assert saida.strip() == "ok"
    assert list(fora.iterdir()) == []                       # a pasta do PyInstaller foi apagada antes da trava

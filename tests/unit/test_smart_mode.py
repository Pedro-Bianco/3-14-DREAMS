"""Smart PI: abre e fecha por frase, só enxerga a pasta escolhida e o laço vai até a resposta, com plano,
limite de falhas e Parar."""

import asyncio
import os
import subprocess
import threading

import pytest

from pidreams.agent import llm
from pidreams.code import runner
from pidreams.smart import agent as smart
from pidreams.smart import permissions


# ── frases ────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("frase", ["abre o Smart PI", "modo smart", "entrar no smart pi", "Smart PI.",
                                   "liga o modo inteligente"])
def test_frases_que_abrem(frase):
    assert smart.is_open_request(frase)


@pytest.mark.parametrize("frase", ["o smart pi é bom?", "meu smartphone quebrou", "fechar desenvolvimento",
                                   "me explica como funciona o modo smart do celular da minha mãe hoje"])
def test_frases_que_nao_abrem(frase):
    assert not smart.is_open_request(frase)


@pytest.mark.parametrize("frase", ["fecha o smart pi", "sair do smart", "fechar smart pi"])
def test_frases_que_fecham(frase):
    assert smart.is_close_request(frase)
    assert not smart.is_open_request(frase)


# ── a pasta ───────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("nome", [r"C:\Windows\win.ini", "/etc/x", r"..\fora.txt", "a/../../fora.txt", "D:x"])
def test_caminho_fora_da_pasta_e_recusado(tmp_path, nome):
    assert permissions.safe_path(tmp_path / "smart", nome) is None


def test_caminho_dentro_da_pasta_e_aceito(tmp_path):
    pasta = tmp_path / "smart"
    pasta.mkdir()
    assert permissions.safe_path(pasta, "sub/a.txt") == (pasta / "sub" / "a.txt").resolve()
    assert permissions.safe_path(pasta, "") == pasta.resolve()


def test_juncao_que_aponta_para_fora_e_recusada(tmp_path):
    pasta, fora = tmp_path / "smart", tmp_path / "fora"
    pasta.mkdir()
    fora.mkdir()
    (fora / "segredo.txt").write_text("x")
    link = pasta / "atalho"
    try:
        os.symlink(fora, link, target_is_directory=True)
    except OSError:                                    # sem permissão de link: junção do Windows
        subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(fora)], check=True, capture_output=True)
    assert permissions.safe_path(pasta, "atalho/segredo.txt") is None


def test_pastas_que_nao_podem_ser_a_do_smart(tmp_path, monkeypatch):
    monkeypatch.setattr(permissions.paths, "user_data_dir", lambda: tmp_path / "dados" / "PIDreams")
    monkeypatch.setattr(permissions.paths, "install_dir", lambda: tmp_path / "app")
    (tmp_path / "dados" / "PIDreams").mkdir(parents=True)
    (tmp_path / "boa").mkdir()
    assert permissions.valid_folder(str(tmp_path / "boa")) is None
    assert "não existe" in permissions.valid_folder(str(tmp_path / "nao_existe"))
    assert "próprio PI" in permissions.valid_folder(str(tmp_path / "dados"))          # contém os dados
    assert "próprio PI" in permissions.valid_folder(str(tmp_path / "dados" / "PIDreams"))
    assert "raiz" in permissions.valid_folder(os.path.abspath(os.sep))
    assert "Windows" in permissions.valid_folder(os.environ.get("WINDIR", r"C:\Windows"))


# ── ferramentas ───────────────────────────────────────────────────────────────

@pytest.fixture
def pasta(tmp_path):
    p = tmp_path / "smart"
    p.mkdir()
    return p


def _tools(pasta, eventos=None, rodou=None, resultado=None):
    eventos = [] if eventos is None else eventos

    def emit(etype, data=None):
        eventos.append((etype, data))
        if etype == "code_proposal":
            threading.Timer(0.02, tools.approve).start()

    def run(code, stop, **opcoes):
        assert opcoes["workspace"] == pasta and opcoes["readable"] == []     # só a pasta do Smart
        if rodou is not None:
            rodou.append(code)
        if callable(resultado):
            return resultado(code, stop, **opcoes)
        return resultado or runner.Result(ok=True, output="42")

    tools = smart.SmartTools(emit, run=run, folder=lambda: pasta)
    tools.start_session()
    return tools


def test_ler_e_listar_so_dentro_da_pasta(pasta):
    (pasta / "notas.txt").write_text("\n".join(f"linha {i}" for i in range(1, 2001)), encoding="utf-8")
    (pasta / "sub").mkdir()
    tools = _tools(pasta)
    lido = tools.dispatch("ler_arquivo", {"nome": "notas.txt"})
    assert lido.startswith("notas.txt, linhas 1–") and "inicio=" in lido and len(lido) < smart.READ_LIMIT + 200
    assert "linha 1500" in tools.dispatch("ler_arquivo", {"nome": "notas.txt", "inicio": 1500})
    assert tools.dispatch("ler_arquivo", {"nome": r"..\fora.txt"}).startswith("[Erro]")
    listado = tools.dispatch("listar_pasta", {})
    assert "notas.txt" in listado and "sub/" in listado
    assert tools.dispatch("listar_pasta", {"subpasta": "../.."}).startswith("[Erro]")


def test_plano_valida_estados_e_avisa_a_tela(pasta):
    eventos = []
    tools = _tools(pasta, eventos)
    resposta = tools.dispatch("atualizar_plano", {"passos": [
        {"texto": "ler", "estado": "andamento"}, {"texto": "somar", "estado": "andamento"}, "gráfico"]})
    assert resposta == "Plano atualizado."
    plano = [d for e, d in eventos if e == "smart_plan"][-1]
    assert [p["estado"] for p in plano] == ["andamento", "pendente", "pendente"]       # um andamento só
    assert tools.dispatch("atualizar_plano", {"passos": []}).startswith("[Erro]")


def test_lista_de_ferramentas_fixa_sem_acoes_no_pc(pasta):
    nomes = [s["function"]["name"] for s in _tools(pasta).schemas()]
    assert nomes[:6] == ["executar_python", "ler_arquivo", "listar_pasta", "escrever_arquivo", "editar_arquivo",
                         "atualizar_plano"]
    assert not {"open_app", "clipboard_read", "clipboard_write"} & set(nomes)


def test_chamada_repetida_conta_falha_e_3_falhas_param(pasta):
    tools = _tools(pasta)
    assert not tools.dispatch("listar_pasta", {}).startswith("[Erro]")
    assert tools.dispatch("listar_pasta", {}).startswith("[Erro] Você acabou de fazer")
    tools.dispatch("ler_arquivo", {"nome": "nao_tem.txt"})
    tools.dispatch("ler_arquivo", {"nome": "nem_esse.txt"})
    assert tools.dispatch("listar_pasta", {"subpasta": "x"}).startswith("[Pare]")
    tools.new_request()
    assert not tools.dispatch("listar_pasta", {}).startswith("[")


def test_parar_recusa_ate_o_proximo_pedido(pasta):
    tools = _tools(pasta)
    tools.stop()
    assert tools.dispatch("listar_pasta", {}).startswith("[Parado]")
    tools.new_request()
    assert not tools.dispatch("listar_pasta", {}).startswith("[")


# ── o laço inteiro, com um modelo de mentira ─────────────────────────────────

class _Chamada:
    def __init__(self, nome, argumentos):
        self.function = type("F", (), {"name": nome, "arguments": argumentos})()


class _Modelo:
    """Responde em ordem: cada item é uma chamada de ferramenta ou o texto final. Guarda o que recebeu."""

    def __init__(self, roteiro):
        self.roteiro, self.recebido = list(roteiro), []

    def chat(self, messages, tools, **_):
        self.recebido.append(([dict(m) for m in messages], tools))
        passo = self.roteiro.pop(0)
        if isinstance(passo, str):
            mensagem = type("M", (), {"content": passo, "tool_calls": []})()
        else:
            mensagem = type("M", (), {"content": "", "tool_calls": [_Chamada(*passo)]})()
        return type("R", (), {"message": mensagem})()


def _conversa(tools, modelo, pedido):
    agente = llm.LLMAgent(system_prompt=smart.prompt(), tools=tools.schemas, dispatch=tools.dispatch,
                          max_rounds=smart.MAX_ROUNDS, review=tools.review, shape=tools.shape)   # como no app
    agente._client = modelo

    async def responde():
        return [s async for s in agente.chat_streaming(pedido)]

    return asyncio.run(responde())


def test_pedido_de_varias_etapas_vai_ate_a_resposta(pasta):
    (pasta / "gastos.csv").write_text("mes,valor\njan,10\nfev,30\n", encoding="utf-8")
    eventos, rodou = [], []
    tools = _tools(pasta, eventos, rodou)
    modelo = _Modelo([
        ("atualizar_plano", {"passos": [{"texto": "ver o arquivo", "estado": "andamento"},
                                        {"texto": "achar o maior mês", "estado": "pendente"}]}),
        ("ler_arquivo", {"nome": "gastos.csv"}),
        ("executar_python", {"explicacao": "maior mês", "codigo": "print('fev')"}),
        "O mês com o maior gasto foi fevereiro.",
    ])
    falas = _conversa(tools, modelo, "qual mês gastei mais?")
    assert falas == ["O mês com o maior gasto foi fevereiro."]
    assert rodou == ["print('fev')"]
    assert [e for e, _ in eventos if e == "smart_plan"]
    # O começo do prompt é o mesmo em todas as chamadas: é o que o Ollama reaproveita.
    primeiras = [recebido[0][0] for recebido in modelo.recebido]
    assert all(m == primeiras[0] for m in primeiras)
    ferramentas = [recebido[1] for recebido in modelo.recebido]
    assert all(f == ferramentas[0] for f in ferramentas)


def test_resposta_que_cita_arquivo_nao_gravado_volta_ao_trabalho(pasta):
    tools = _tools(pasta)
    modelo = _Modelo([
        ("web_search", {"query": "agente ollama"}),
        "Arquivo agente_matematica.md criado com o plano.",
        ("escrever_arquivo", {"nome": "agente_matematica.md", "conteudo": "Você é um professor de matemática."}),
        "Criei agente_matematica.md com o prompt do professor.",
    ])
    tools.dispatch = _sem_web(tools.dispatch)
    falas = _conversa(tools, modelo, "crie um agente professor de matemática")
    assert falas == ["Criei agentematematica.md com o prompt do professor."]   # a fala sai sem os sinais do markdown
    assert (pasta / "agente_matematica.md").is_file()
    aviso = [m for m in modelo.recebido[2][0] if m["role"] == "system" and "[Aviso]" in m["content"]]
    assert aviso and "agente_matematica.md" in aviso[0]["content"]


def test_revisao_aceita_arquivos_que_existem_e_volta_no_maximo_duas_vezes(pasta):
    (pasta / "sub").mkdir()
    (pasta / "sub" / "dados.csv").write_text("a\n1\n", encoding="utf-8")
    tools = _tools(pasta)
    assert tools.review("O total está em dados.csv e sub/dados.csv.") is None
    assert tools.review("Sem arquivos nesta resposta.") is None
    assert "fantasma.py" in tools.review("Criei fantasma.py.")
    eventos = []
    tools = _tools(pasta, eventos)
    modelo = _Modelo(["Criei fantasma.py.", "Criei sim o fantasma.py.", "Pronto, fantasma.py está gravado."])
    falas = _conversa(tools, modelo, "crie fantasma.py")
    # Voltou duas vezes; na terceira o próprio PI avisa, diga o modelo o que disser.
    assert falas[0] == "Atenção: fantasma.py não foi criado."
    assert any(e == "smart_activity" and d["texto"] == "Atenção: fantasma.py não foi criado." for e, d in eventos)


def test_revisao_pega_promessa_e_codigo_colado_sem_rodar(pasta):
    tools = _tools(pasta)
    tools.new_request()
    assert "[Aviso]" in tools.review("Corrigi o script. Vou rodar o código agora.")
    assert "[Aviso]" in tools.review("Aqui está:\n```python\nimport pandas as pd\nprint(1)\n```")
    assert tools.review("Se quiser, vou gerar um gráfico com os totais.") is None      # oferta, não promessa
    assert tools.review("Quer que eu rode os testes?") is None
    tools.dispatch("executar_python", {"codigo": "print(42)", "descricao": "conta"})
    assert tools.review("Rodei isto:\n```python\nprint(42)\n```\nDeu 42.") is None   # mostrar o que rodou pode


def _sem_web(dispatch):
    def sem_web(nome, argumentos):
        return "Resultados: Ollama roda modelos locais." if nome == "web_search" else dispatch(nome, argumentos)
    return sem_web


def test_central_de_missao_mostra_plano_atividade_e_arquivos_mudados(pasta):
    import tkinter as tk

    from pidreams.ui.smart_view import SmartView

    (pasta / "src").mkdir()
    (pasta / "src" / "app.py").write_text("x = 1\n", encoding="utf-8")
    (pasta / "node_modules").mkdir()
    (pasta / "node_modules" / "lib.js").write_text("", encoding="utf-8")
    desfeito = []
    root = tk.Tk()
    try:
        view = SmartView(root, folder=lambda: pasta, on_close=lambda: None, on_stop=lambda: None,
                         on_undo=lambda: desfeito.append(1) or True, on_switch=lambda p: True,
                         recent=lambda: [str(pasta)])
        texto = lambda w: w.get("1.0", tk.END)
        assert pasta.name in view._project.get()
        assert "app.py" in texto(view._tree) and "lib.js" not in texto(view._tree)
        view.plan([{"texto": "ler", "estado": "feito"}, {"texto": "corrigir", "estado": "andamento"}])
        assert "✓ ler" in texto(view._plan) and "◉ corrigir" in texto(view._plan)
        assert "1 de 2 passos" in texto(view._plan)
        view.busy(True)
        assert view._stop.winfo_manager() == "pack" and view._state.get().startswith("Trabalhando · passo 2 de 2")
        view.activity({"tipo": "pesquisa", "texto": "ollama api"})
        view.file_written({"nome": os.path.join("src", "app.py"), "linhas": 1, "editado": True, "mais": 1, "menos": 1})
        view.result({"ok": False, "parado": False, "tempo_esgotado": False, "segundos": 0.5,
                     "saida": "Traceback\nNameError: y", "arquivos": []})
        log = texto(view._log)
        assert 'Pesquisou "ollama api"' in log and "Editou" in log and "NameError: y" in log
        assert "● app.py" in texto(view._tree)                    # o que mudou fica marcado
        view.busy(False)
        assert view._stop.winfo_manager() == "" and "1 arquivo(s) mudaram" in view._state.get()
        from PIL import Image

        Image.new("RGB", (800, 400), "white").save(pasta / "grafico.png")
        view.result({"ok": True, "segundos": 1.0, "saida": "", "arquivos": ["grafico.png"]})
        assert len(view._images) == 1 and view._log.tag_ranges("img:grafico.png")      # o gráfico aparece ali
        assert view._log.master._theme_solid                     # clicado e rolado: sólido no tema Vidro
        view._undo_clicked()
        assert desfeito == [1]
        view.activity({"tipo": "desfeito", "texto": "Pedido desfeito", "arquivos": [os.path.join("src", "app.py")]})
        assert "● app.py" not in texto(view._tree)
    finally:
        root.destroy()


# ── resposta falada curta, detalhes na tela ──────────────────────────────────

def test_resposta_com_markdown_vira_cartao_e_so_o_comeco_e_falado(pasta):
    eventos = []
    tools = _tools(pasta, eventos)
    resposta = ("Montei o passo a passo do agente, os detalhes estão na tela.\n\n"
                "## Passo a passo\n1. Instale o **Ollama**\n2. Rode `ollama pull qwen3:8b`\n\n"
                "| Opção | Grátis |\n|---|---|\n| Ollama | ✅ |\n\n"
                "Fonte: [Ollama](https://ollama.com)")
    falado = tools.shape(resposta)
    assert falado == "Montei o passo a passo do agente, os detalhes estão na tela."
    assert eventos == [("smart_card", resposta)]


def test_resposta_simples_e_falada_inteira_sem_marcas(pasta):
    eventos = []
    tools = _tools(pasta, eventos)
    assert tools.shape("O total é **42** reais, veja [a fonte](https://x.org).") == "O total é 42 reais, veja a fonte."
    assert eventos == []
    # Começa direto com markdown: a fala é um aviso curto, tudo vai para a tela.
    assert tools.shape("## Resumo\n- um\n- dois") == "Pronto, deixei os detalhes na tela."
    assert eventos[-1][0] == "smart_card"


def test_conversa_fala_so_o_comeco_e_guarda_tudo_no_historico(pasta):
    eventos = []
    tools = _tools(pasta, eventos)
    modelo = _Modelo(["Comparei as opções.\n\n| Opção | Preço |\n|---|---|\n| A | 0 |"])
    agente = llm.LLMAgent(system_prompt=smart.prompt(), tools=tools.schemas, dispatch=tools.dispatch,
                          review=tools.review, shape=tools.shape)
    agente._client = modelo

    async def responde():
        return [s async for s in agente.chat_streaming("compare")]

    assert asyncio.run(responde()) == ["Comparei as opções."]
    assert "| A | 0 |" in agente.history[-1]["content"]
    assert [e for e, _ in eventos] == ["smart_card"]


def test_busca_do_smart_traz_os_links(pasta, monkeypatch):
    from pidreams.agent import tools as chat_tools
    from pidreams.monitor import sources as monitor_sources
    from pidreams.research import sources as research_sources

    monkeypatch.setattr(chat_tools.webbrowser, "open", lambda *a, **k: None)
    monkeypatch.setattr(research_sources, "wiki_search", lambda q, lang, limit: [
        {"title": "Ollama", "text": "Roda modelos locais.", "url": "https://pt.wikipedia.org/wiki/Ollama"}])
    monkeypatch.setattr(monitor_sources, "news_about", lambda q, limit, gdelt: [
        {"source": "G1", "date": "20/12", "title": "IA local", "link": "https://g1.globo.com/ia"}])
    tools = _tools(pasta)
    resultado = tools.dispatch("web_search", {"query": "ollama"})
    assert "https://pt.wikipedia.org/wiki/Ollama" in resultado and "https://g1.globo.com/ia" in resultado
    assert "https://" not in chat_tools.web_search("ollama")        # a conversa por voz não recebe links


def test_markdown_no_chat_desenha_tabela_lista_e_link():
    import tkinter as tk

    from pidreams.ui import markdown_view

    root = tk.Tk()
    try:
        texto = tk.Text(root)
        markdown_view.setup(texto)
        markdown_view.insert(texto, "## Título\n- item **forte**\n\n| A | B |\n|---|---|\n| 1 | 2 |\n\n"
                                    "Veja [o site](https://ollama.com) e https://x.org\n```\ncodigo()\n```")
        conteudo = texto.get("1.0", tk.END)
        assert "Título" in conteudo and "## " not in conteudo and "**" not in conteudo
        assert "• item forte" in conteudo and "o site" in conteudo and "](" not in conteudo
        assert "A  B" in conteudo and "|" not in conteudo and "codigo()" in conteudo and "```" not in conteudo
        assert texto.tag_ranges("md_link") and texto.tag_ranges("md_table_head") and texto.tag_ranges("md_h")
    finally:
        root.destroy()


# ── copiloto: edição precisa, nada para aprovar, desfazer pedido ─────────────

@pytest.fixture
def guardado(tmp_path, monkeypatch):
    """Pontos de restauração numa pasta do teste, não na do usuário."""
    from pidreams.core import paths

    monkeypatch.setattr(paths, "smart_dir", lambda: tmp_path / "dados_smart")
    return tmp_path / "dados_smart"


def test_editar_arquivo_troca_so_o_trecho_e_mantem_crlf(pasta, guardado):
    (pasta / "app.py").write_bytes(b"def soma(a, b):\r\n    return a - b\r\n\r\nprint(soma(1, 2))\r\n")
    eventos = []
    tools = _tools(pasta, eventos)
    tools.new_request()
    r = tools.dispatch("editar_arquivo", {"nome": "app.py", "trecho_atual": "    return a - b",
                                          "trecho_novo": "    return a + b"})
    assert r.startswith("Trecho trocado em app.py a partir da linha 2")
    assert (pasta / "app.py").read_bytes() == b"def soma(a, b):\r\n    return a + b\r\n\r\nprint(soma(1, 2))\r\n"
    assert ("file_written", {"nome": "app.py", "linhas": 5, "editado": True, "mais": 1, "menos": 1}) in eventos


def test_editar_arquivo_recusa_trecho_ausente_repetido_ou_que_quebra_o_codigo(pasta, guardado):
    (pasta / "a.py").write_text("x = 1\nx = 1\n", encoding="utf-8")
    tools = _tools(pasta)
    tools.new_request()
    assert "não aparece" in tools.dispatch("editar_arquivo", {"nome": "a.py", "trecho_atual": "y = 2",
                                                              "trecho_novo": "y = 3"})
    assert "aparece 2 vezes" in tools.dispatch("editar_arquivo", {"nome": "a.py", "trecho_atual": "x = 1",
                                                                  "trecho_novo": "x = 2"})
    assert "erro de sintaxe" in tools.dispatch("editar_arquivo", {"nome": "a.py", "trecho_atual": "x = 1\nx = 1",
                                                                  "trecho_novo": "x = ("})
    assert (pasta / "a.py").read_text(encoding="utf-8") == "x = 1\nx = 1\n"
    tools.new_request()                           # três erros param o pedido; o próximo começa do zero
    assert "escrever_arquivo" in tools.dispatch("editar_arquivo", {"nome": "novo.py", "trecho_atual": "a",
                                                                   "trecho_novo": "b"})


def test_gravar_nao_pede_aprovacao_e_desfazer_volta_tudo(pasta, guardado):
    (pasta / "src").mkdir()
    (pasta / "src" / "main.py").write_text("print('v1')\n", encoding="utf-8")
    (pasta / "node_modules").mkdir()
    (pasta / "node_modules" / "lib.js").write_text("intocado", encoding="utf-8")
    eventos = []
    tools = _tools(pasta, eventos)
    tools.new_request()
    tools.dispatch("editar_arquivo", {"nome": "src/main.py", "trecho_atual": "v1", "trecho_novo": "v2"})
    tools.dispatch("escrever_arquivo", {"nome": "docs/novo.md", "conteudo": "# novo"})
    assert not [e for e, _ in eventos if e in ("code_proposal", "code_shown")]      # nada para aprovar
    assert (pasta / "docs" / "novo.md").is_file()
    restaurados, apagados = tools.undo()
    assert restaurados == [os.path.join("src", "main.py")] and apagados == [os.path.join("docs", "novo.md")]
    assert (pasta / "src" / "main.py").read_text(encoding="utf-8") == "print('v1')\n"
    assert not (pasta / "docs").exists()
    assert (pasta / "node_modules" / "lib.js").read_text(encoding="utf-8") == "intocado"
    assert tools.undo() is None                                    # só o último pedido
    tipos = [d["tipo"] for e, d in eventos if e == "smart_activity"]
    assert tipos[0] == "restauracao" and tipos[-1] == "desfeito"


def test_script_guarda_tudo_antes_e_o_desfazer_volta_o_que_ele_mudou(pasta, guardado):
    (pasta / "dados.txt").write_text("original", encoding="utf-8")

    def roda(code, stop, **opcoes):
        (pasta / "dados.txt").write_text("estragado", encoding="utf-8")
        (pasta / "saida.csv").write_text("a,b", encoding="utf-8")
        return runner.Result(ok=True, output="feito", files=["dados.txt", "saida.csv"], seconds=0.1)

    eventos = []
    tools = _tools(pasta, eventos, resultado=roda)
    tools.new_request()
    tools.dispatch("executar_python", {"explicacao": "muda tudo", "codigo": "print(1)"})
    assert ("smart_activity", {"tipo": "script", "texto": "muda tudo", "codigo": "print(1)"}) in eventos
    tools.undo()
    assert (pasta / "dados.txt").read_text(encoding="utf-8") == "original"
    assert not (pasta / "saida.csv").exists()


def test_pedido_que_so_le_nao_cria_ponto_de_restauracao(pasta, guardado):
    (pasta / "a.txt").write_text("oi", encoding="utf-8")
    eventos = []
    tools = _tools(pasta, eventos)
    tools.new_request()
    tools.dispatch("ler_arquivo", {"nome": "a.txt"})
    tools.dispatch("listar_pasta", {})
    assert tools.undo() is None
    assert [d["tipo"] for e, d in eventos if e == "smart_activity"] == ["leitura", "lista"]


# ── ponte local: terminal e VS Code ───────────────────────────────────────────

def _chama(porta, metodo, rota, token, corpo=None, extra=None):
    import http.client
    import json

    con = http.client.HTTPConnection("127.0.0.1", porta, timeout=5)
    con.request(metodo, rota, body=json.dumps(corpo or {}).encode() if metodo == "POST" else None,
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json", **(extra or {})})
    resposta = con.getresponse()
    return resposta.status, json.loads(resposta.read() or b"{}")


def test_ponte_aceita_pedidos_com_token_e_transmite_eventos(guardado):
    import http.client
    import json

    from pidreams.smart import bridge as ponte

    pedidos, parou = [], []
    b = ponte.Bridge(submit=lambda t, p: pedidos.append((t, p)) or (None if t != "ocupado" else "O PI está ocupado"),
                     stop=lambda: parou.append(1), undo=lambda: True, state=lambda: {"pasta": "C:/x", "ocupado": False})
    porta = b.start()
    try:
        info = json.loads(ponte.info_file().read_text(encoding="utf-8"))
        assert info["porta"] == porta and len(info["token"]) >= 32
        token = info["token"]
        assert _chama(porta, "POST", "/pedido", "errado", {"texto": "oi"})[0] == 401
        # Páginas da web são recusadas antes da senha, mesmo que tivessem a senha certa.
        assert _chama(porta, "POST", "/pedido", token, {"texto": "oi"}, {"Origin": "https://site.example"})[0] == 403
        assert _chama(porta, "GET", "/estado", token, extra={"Host": f"malicioso.example:{porta}"})[0] == 403
        assert _chama(porta, "OPTIONS", "/pedido", token)[0] == 403
        assert _chama(porta, "POST", "/pedido", token, {"texto": "corrige o app.py", "pasta": "C:/proj"}) == (200, {"ok": True})
        assert pedidos == [("corrige o app.py", "C:/proj")]               # nenhum pedido recusado chegou
        assert _chama(porta, "POST", "/pedido", token, {"texto": "ocupado"}) == (409, {"erro": "O PI está ocupado"})
        assert _chama(porta, "POST", "/pedido", token, {"texto": "  "})[0] == 400
        assert _chama(porta, "POST", "/parar", token) == (200, {"ok": True}) and parou == [1]
        assert _chama(porta, "POST", "/desfazer", token) == (200, {"ok": True})
        assert _chama(porta, "GET", "/estado", token) == (200, {"pasta": "C:/x", "ocupado": False})

        con = http.client.HTTPConnection("127.0.0.1", porta, timeout=5)
        con.request("GET", "/eventos", headers={"Authorization": f"Bearer {token}"})
        fluxo = con.getresponse()
        assert fluxo.status == 200
        assert fluxo.fp.readline().startswith(b": conectado")
        fluxo.fp.readline()
        b.publish("status", "não vai")                           # fora da lista: não vai para o VS Code
        b.publish("smart_activity", {"tipo": "pesquisa", "texto": "ollama"})
        assert fluxo.fp.readline() == b"event: smart_activity\n"
        assert json.loads(fluxo.fp.readline()[6:]) == {"tipo": "pesquisa", "texto": "ollama"}
    finally:
        b.stop()
    assert not ponte.info_file().exists()                       # fechado o PI, ninguém acha a porta velha


def test_pacote_do_painel_do_vscode_tem_manifesto_e_extensao(tmp_path):
    import zipfile

    from pidreams.smart import vscode

    nomes = zipfile.ZipFile(vscode.build_vsix(tmp_path / "p.vsix")).namelist()
    assert {"[Content_Types].xml", "extension.vsixmanifest", "extension/package.json", "extension/extension.js",
            "extension/media/panel.html"} <= set(nomes)


def test_comando_pi_em_powershell_tem_bom_para_o_windows_powershell():
    from pidreams.smart import vscode

    assert (vscode.INTEGRATIONS / "pi.ps1").read_bytes().startswith(b"\xef\xbb\xbf")

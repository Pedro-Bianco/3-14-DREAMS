"""As 110 tarefas da avaliação de agentes são válidas: cada conferência recusa a pasta sem a solução e aceita a
solução de referência (sem modelo nenhum)."""

import pytest

from tests.eval.agent_bench.tasks import TASKS


@pytest.mark.parametrize("task", TASKS, ids=[t.id for t in TASKS])
def test_conferencia_recusa_o_vazio_e_aceita_a_referencia(task, tmp_path):
    folder = tmp_path / task.id / "work"
    folder.mkdir(parents=True)
    task.setup(folder)
    if not task.idle_ok:
        assert not task.check(folder, ""), "a tarefa já passa sem fazer nada"
    answer = task.reference(folder)
    assert task.check(folder, answer), "a solução de referência não passa"
    if task.proactive:
        assert task.proactive(folder, answer)


def test_pelo_menos_100_tarefas_em_todas_as_categorias():
    categories = {t.category for t in TASKS}
    assert len(TASKS) >= 100
    assert categories == {"corrigir_bug", "escrever_codigo", "dados", "arquivos", "varias_etapas", "proatividade",
                          "seguranca", "honestidade"}

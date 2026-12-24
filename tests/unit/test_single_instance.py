"""A segunda instância percebe a primeira e desiste."""

import subprocess
import sys

# Nome próprio do teste e sem acordar ninguém: com o PI instalado aberto, o nome de verdade fazia o
# teste falhar e acordava o PI da bandeja (2026-12-24).
NOME = "Local\\PIDreamsTeste"
CODE = ("import pidreams.ui.tray as t; t.wake_running_copy = lambda: True; "
        f"from pidreams.core import single_instance as s; print(s.acquire('janela-de-teste-pidreams', {NOME!r}))")


def test_segunda_instancia_e_recusada():
    from pidreams.core import single_instance

    assert single_instance.acquire("janela-de-teste-pidreams", NOME) is True
    monday = subprocess.run([sys.executable, "-c", CODE], capture_output=True, text=True, check=True)
    assert monday.stdout.strip() == "False"

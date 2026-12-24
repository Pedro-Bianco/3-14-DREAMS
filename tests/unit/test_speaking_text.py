"""Legenda: a frase é marcada quando o áudio dela começa a tocar, não quando o texto chega."""

import collections
import queue
import threading

import numpy as np

from pidreams.audio import tts


def _motor_sem_voz():
    """Só o necessário para o callback de áudio (sem carregar a voz nem abrir a placa de som)."""
    engine = object.__new__(tts.TTSEngine)
    engine._play_buf, engine._captions = collections.deque(), collections.deque()
    engine._buf_lock = threading.Lock()
    engine._current, engine._pos = None, 0
    engine._volume_ref = [1.0]
    engine._interrupted = threading.Event()
    engine._synth_q = queue.Queue()
    return engine


def _tocar(engine, quadros):
    out = np.zeros((quadros, 1), dtype=np.float32)
    engine._callback(out, quadros, None, None)


def _enfileirar(engine, frase, pedacos, tamanho=100):
    for i in range(pedacos):
        chunk = np.full(tamanho, 0.1, dtype=np.float32)
        engine._play_buf.append(chunk)
        if i == 0:
            engine._captions.append((chunk, frase))


def test_legenda_troca_quando_cada_frase_comeca_a_tocar():
    engine = _motor_sem_voz()
    tts.SPEAKING_TEXT[0] = ""
    _enfileirar(engine, "Primeira frase.", pedacos=2)
    _enfileirar(engine, "Segunda frase.", pedacos=1)
    _tocar(engine, 100)
    assert tts.SPEAKING_TEXT[0] == "Primeira frase."
    _tocar(engine, 100)                       # segundo pedaço da mesma frase
    assert tts.SPEAKING_TEXT[0] == "Primeira frase."
    _tocar(engine, 100)
    assert tts.SPEAKING_TEXT[0] == "Segunda frase."


def test_legenda_some_no_silencio_e_na_interrupcao():
    engine = _motor_sem_voz()
    _enfileirar(engine, "Uma frase.", pedacos=1)
    _tocar(engine, 100)
    _tocar(engine, 100)                       # nada mais na fila
    assert tts.SPEAKING_TEXT[0] == ""
    _enfileirar(engine, "Outra frase.", pedacos=3)
    _tocar(engine, 100)
    assert tts.SPEAKING_TEXT[0] == "Outra frase."
    engine.interrupt()
    assert tts.SPEAKING_TEXT[0] == "" and not engine._captions


class _SaidaMuda:
    """Uma saída de som que abriu mas nunca pede áudio (o alto-falante do monitor que dormiu)."""
    def __init__(self, **_kw):
        pass

    def start(self):
        pass

    def abort(self):
        pass

    def close(self):
        pass


def _motor_com_saida(monkeypatch, saida):
    import asyncio

    engine = _motor_sem_voz()
    engine._synth_busy, engine._sample_rate, engine._stream_device = False, 24000, None
    engine._stream, engine._heard_at = _SaidaMuda(), 0.0       # aberta há muito tempo e calada
    relogio = iter(range(100, 10_000))                         # cada consulta, um segundo depois
    monkeypatch.setattr(tts, "perf_counter", lambda: float(next(relogio)))
    monkeypatch.setattr(tts.sd, "OutputStream", saida)
    return engine, asyncio


def test_saida_que_parou_de_tocar_nao_trava_o_pi(monkeypatch):
    """Depois de um cochilo na bandeja, o PI ficava em "Respondendo..." para sempre (1.4.0 instalada)."""
    aberturas = []
    engine, asyncio = _motor_com_saida(monkeypatch, lambda **kw: aberturas.append(kw) or _SaidaMuda())
    _enfileirar(engine, "Frase que não toca.", pedacos=3)
    asyncio.run(asyncio.wait_for(engine.drain(), timeout=5))   # termina, não fica esperando
    assert len(aberturas) == 1                                 # tentou abrir a saída de novo uma vez
    assert not engine._play_buf                                # e largou o resto quando nem assim tocou


def test_saida_reaberta_toca_o_resto(monkeypatch):
    class _SaidaViva(_SaidaMuda):
        def __init__(self, **kw):
            self._callback = kw["callback"]

        def start(self):                                       # a placa pede todo o áudio de uma vez
            out = np.zeros((10_000, 1), dtype=np.float32)
            self._callback(out, 10_000, None, None)
            self.tocado = out

    engine, asyncio = _motor_com_saida(monkeypatch, _SaidaViva)
    _enfileirar(engine, "Agora toca.", pedacos=2)
    asyncio.run(asyncio.wait_for(engine.drain(), timeout=5))
    assert engine._stream.tocado[:200, 0].max() > 0            # a frase saiu pela saída nova


def test_dispositivo_encontrado_mesmo_com_espaco_no_fim(monkeypatch):
    from pidreams.audio import devices

    lista = [{"name": "Mapeador", "hostapi": 0, "max_output_channels": 2, "max_input_channels": 0},
             {"name": "Monitor (6- HD Audio Driver for ", "hostapi": 0, "max_output_channels": 2,
              "max_input_channels": 0}]
    monkeypatch.setattr(devices.sd, "query_devices", lambda *a: lista if not a else lista[0])
    assert devices.index("Monitor (6- HD Audio Driver for", "output") == 1

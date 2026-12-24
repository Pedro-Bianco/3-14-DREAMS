"""A task in steps for the Desenvolvimento mode: plan → each step in turn → summary.

Fixed steps in code with the model at set points, like the Pesquisa profunda (research/job.py): the
model writes a short plan, then does ONE step at a time with the mode's tools (every script and file
still waits for the person's approval), and a step only counts as done when one of its actions worked.
A step that fails stops the task: the next ones would build on nothing.
"""

import asyncio
import logging
import re

log = logging.getLogger(__name__)

MAX_STEPS = 6
PLAN_PROMPT = """\
Pedido do usuário: {request}

{context}

Divida o pedido em 2 a {max_steps} passos curtos, na ordem em que serão feitos. Cada passo faz uma coisa só e
termina com algo concreto: ver a estrutura de um arquivo, calcular e imprimir números, criar uma planilha, um
gráfico ou um arquivo do projeto, escrever o LEIA-ME. Nada de passos como "entender o pedido" ou "revisar".
Responda só com as linhas, neste formato:
P: passo"""

STEP_REQUEST = """\
Tarefa: {goal}
Plano:
{plan}
{done}
Agora faça SÓ o passo {number}: {step}
Use as ferramentas para fazer o passo. Quando ele estiver feito, diga em uma frase o que fez."""


def parse_plan(text: str) -> list[str]:
    steps = [m.strip(" .") for m in re.findall(r"^\s*P\s*\d*\s*[:.)-]\s*(.+)$", text, re.M)]
    return [s for s in steps if s][:MAX_STEPS]


def plan(request: str, context: str, cancel) -> list[str]:
    """The model's plan for the request (empty when it gave none)."""
    from pidreams.research.agent import chat

    text = chat(PLAN_PROMPT.format(request=request, context=context, max_steps=MAX_STEPS), 400, cancel)
    steps = parse_plan(text)
    log.info("task plan: %d step(s)", len(steps))
    return steps


def step_request(goal: str, steps: list[str], index: int, done: list[str]) -> str:
    listing = "\n".join(f"{i}. {s}" for i, s in enumerate(steps, start=1))
    finished = ("Feito até aqui:\n" + "\n".join(f"- passo {i}: {d}" for i, d in enumerate(done, start=1))
                if done else "")
    return STEP_REQUEST.format(goal=goal, plan=listing, done=finished, number=index + 1, step=steps[index])


def run_step(prompt: str, schemas, dispatch, context: str, request: str, think: bool, max_tokens: int) -> str:
    """One step as a fresh conversation with the mode's tools; returns what the model said."""
    from pidreams.agent.llm import LLMAgent

    agent = LLMAgent(system_prompt=prompt, tools=lambda: schemas, dispatch=dispatch, think=think,
                     max_tokens=max_tokens)

    async def answer() -> str:
        return " ".join([s async for s in agent.chat_streaming(request, context=context)])

    return asyncio.run(answer())      # the tool thread has no event loop of its own

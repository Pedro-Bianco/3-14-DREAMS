<h1 align="center">PI dreams</h1>

<p align="center"><a href="README.md">Português</a> · <b>English</b></p>

<p align="center"><img src="docs/orb.gif" alt="The PI dreams orb listening, thinking and speaking" width="300"></p>

<p align="center">
  <b>A free, local voice assistant for Windows, in the style of sci-fi AI assistants.</b><br>
  It talks in Brazilian Portuguese, sees through your webcam when you ask and remembers what you
  told it. The AI runs on your own computer: your voice, your image and your conversations never
  go to the cloud.
</p>

<p align="center">
  <a href="https://github.com/Pedro-Bianco/3-14-DREAMS/actions/workflows/tests.yml"><img src="https://github.com/Pedro-Bianco/3-14-DREAMS/actions/workflows/tests.yml/badge.svg" alt="Tests"></a>
</p>

<p align="center">
  <a href="../../releases/latest"><img src="https://img.shields.io/badge/⬇%20Download%20for%20Windows-0078D4?style=for-the-badge" alt="Download for Windows" height="40"></a>
</p>

<p align="center">
  <a href="https://github.com/Pedro-Bianco/3-14-DREAMS/releases/download/v1.2.0/PI-dreams-demo.mp4"><img src="docs/demo.jpg" width="720" alt="Two-minute video of PI dreams in use: voice chat, memory, reminders, documents, routines and the Monitoring globe"></a><br>
  <sub><b>See PI in 2 minutes</b> (with sound, in Portuguese), on a fictitious profile.</sub>
</p>

> The assistant speaks and understands **Brazilian Portuguese only**. Its interface is in Portuguese too.

## Features

- **Voice and text chat**, with barge-in (you can talk over it), six voices to choose from and an
  optional assistant voice effect. Answers [stream](#from-the-end-of-your-speech-to-the-answer): it speaks
  the first sentence while still writing the rest.
- **Four [appearances](#appearances)**, drawn by the app itself and switched live: a 3D holographic
  face that follows the mouse pointer with its eyes and moves its mouth with the speech, an energy
  core, a 3D holographic digital brain and an orb. All of them show listening, thinking and
  speaking, and react to the voice volume without using the GPU.
- **A window that adapts** from a laptop to an ultrawide monitor: the appearance grows with the
  space, the spoken sentence shows as a caption and, on wide screens, cards show the weather,
  today's calendar, reminders and unread e-mail.
- **Camera on demand**: "can you see me?", "what am I holding?".
- **[Long-term memory](#memory-and-document-base)**: remembers what you tell it (name,
  preferences, work, family) and uses it in any request, understands short answers like "yes, since
  2019" and forgets what is no longer true ("I sold the car").
- **[Document base](#memory-and-document-base)**: store PDF, Word, spreadsheets, slides and text;
  it answers from them, finding by meaning or by the exact word (codes, order numbers), and says
  which file and page it came from.
- **[Memory map](#memory-map)**: under the assistant, everything it stored shows as a graph grouped
  by topic (family, work, hobbies...), together with the documents; what it used in the last answer
  is highlighted, so you can see why it answered that way.
- **[Development mode](#development-mode)**: PI writes Python scripts for calculations, spreadsheets and charts;
  each script shows on screen and only runs after you click Executar.
- **[Smart PI](#smart-pi)**: a local copilot for a project folder. It plans, reads, edits, runs
  Python and checks the result on its own, shows everything live in a mission-control tab and undoes
  a request with one click. Also usable from VS Code and the terminal (`pi`).
- **[Deep research](#deep-research)**: clears up the topic with multiple-choice questions,
  researches it on Wikipedia and in the news, reads the sources and writes a report with
  citations, stored in the document base.
- **[Monitoring](#monitoring)**: a 3D globe you spin with the mouse, with the 16,000+ satellites in
  orbit in real time, today's earthquakes, radios from around the world and live aircraft with trails. Click a country or ask
  ("what is happening in Japan?") and a dedicated agent sums up the news there citing the outlets,
  plus weather, flights and live radio. Uses the internet, with free sources; the rest stays local.
- **Tools**: opens apps, searches the web, reads pages and uses the clipboard.
- **PC control**: volume, mute and media (pause, next, previous), open windows (list, bring to
  front, minimize, maximize, close), screen brightness, lock, shut down and restart. Closing,
  locking, shutting down and restarting only happen after your "yes".
- **Daily briefing** when it opens (date, weather, today's events, unread e-mail, reminders) and
  **reminders** by voice.
- **Connections via [MCP](https://modelcontextprotocol.io/)**, each off until you turn it on:
  files (only in folders you allow), a separate Edge browser, Gmail, Google Calendar (read-only)
  and any local MCP server. Anything that **changes** something waits for your "yes".

## Appearances

All drawn by the app itself, with no GPU and no third-party art, and switched live in Configurações →
Geral. Each one shows the same states: idle, listening, thinking and speaking (following the rhythm
and volume of the voice).

| Appearance | What it looks like |
|---|---|
| **Face** | A 3D hologram of points and lines built on MediaPipe's open face geometry (Apache-2.0). Turns its head and eyes towards the mouse pointer, blinks and moves its mouth and jaw on every syllable |
| **Energy core** | A blue, sci-fi style energy ring with spinning arcs that pulses with the voice |
| **Digital brain** | A 3D hologram with two hemispheres, folds, cerebellum and brainstem, generated by code, slowly drifting on its own. Thinking, light pulses run along its links; speaking, waves of light leave the centre with the voice |
| **Orb** | A minimal sphere of light with a wave around it that follows the real voice volume |

<table>
  <tr>
    <td align="center"><img src="docs/face.gif" width="170" alt="Face"><br><b>Face</b></td>
    <td align="center"><img src="docs/core.gif" width="170" alt="Energy core"><br><b>Energy core</b></td>
    <td align="center"><img src="docs/brain.gif" width="170" alt="Digital brain"><br><b>Digital brain</b></td>
    <td align="center"><img src="docs/orb.gif" width="170" alt="Orb"><br><b>Orb</b></td>
  </tr>
</table>

## Memory and document base

PI has two memories, both kept only on your PC:

**Long-term memory: what you told it.** Every 4 messages, or right away when you say something
about yourself ("I work with...", "I moved to..."), it rereads the recent conversation and writes down
the new facts as short sentences. Your name, what to call you and how you like it to answer go to the
**profile**, which is always present; the rest become **facts**, looked up by meaning on every
question (the 3 closest). Before storing, it compares with similar memories and decides whether the
fact is new, already known, replaces an old one ("I work somewhere else now") or deletes one that is no
longer true ("I sold the car"); when in doubt, it keeps rather than deletes. The full list is in the
**Memória** tab, where you can delete one by one or everything; its **Como funciona** button shows
this whole flow as a diagram, from what is stored to what is recalled.

<p align="center"><img src="docs/memory-flow.png" width="720" alt="Memory flow: on the left, how a fact is stored; on the right, how it is recalled to answer; both end in the local database"><br><sub>The <b>Como funciona</b> window of the Memória tab (the app is in Portuguese). Left: storing, from the conversation to comparing with what it already knows. Right: recalling, from the question to the answer.</sub></p>

**Document base: what you handed it.** In the **Base** tab, pick files (PDF, Word, PowerPoint, Excel,
CSV, TXT, Markdown) or paste a text with a title. Each file is split into pieces that remember where
they came from (PDF page, slide, spreadsheet sheet). On every question it searches the pieces two
ways at once, by **meaning** ("late fee" finds "penalty for delay") and by the **exact word** (it tells
contract "2024-0815" from "2024-0816"), and answers naming the file and the place ("p. 3", "slide 5").
Deep-research reports go here too. In the tab, each document opens to show its pieces.

A question almost identical to one asked earlier the same day is answered at once, without waiting
for the model.

## Memory map

Under the appearance, the **Mapa da memória** draws everything PI knows as a graph:

<p align="center"><img src="docs/memory-map.png" width="560" alt="Memory map with fictitious memories grouped by topic and documents from the base"><br><sub>Fictitious memories and documents.</sub></p>

- **topics** (family, work, health, routine, hobbies, pets, home, finances, studies) at the centre of
  each group. The model itself tags each memory's topic, a few at a time and only while idle;
- **profile** in violet, **facts** in cyan, each linked to the most similar one of the same topic;
- **documents** from the base in peach, with their pieces when the document is opened;
- a **yellow ring** around what it used in the last answer (memories and pieces), so you can see why
  it answered that way.

Drag to move, use the wheel to zoom and click a point to read the full text or delete that memory.
**Minimizar** folds the map away; it costs nothing while hidden.

## Monitoring

<p align="center"><img src="docs/monitor.gif" width="360" alt="Monitoring globe spinning with the satellites in orbit"></p>

The **Monitoramento** button (or "abra o monitoramento" by voice) swaps the appearance for a dotted
globe that spins with the mouse and zooms with the wheel. Around it, the **16,000+ active
satellites** move in real time at their altitude, with the ISS highlighted. Today's earthquakes show
as circles sized by magnitude and radios around the world as violet dots. **Aircraft** show up live
when you zoom into a region (see [below](#live-aircraft)).

When it opens, the camera starts close to the surface and pulls back to the whole globe, filling the
window, and the menus fade back in once it is in place. The globe is drawn by the graphics card
(OpenGL, any GPU): at 120 frames per second, each frame takes 2–7 ms in a 2330×926 window. Without
OpenGL (a remote session, an old driver) the CPU draws it.

While it is open, a **dedicated agent** takes over the conversation with monitoring functions
only. Click a country or ask about a place and the globe turns there while it answers:

<table>
  <tr>
    <td align="center"><img src="docs/monitor-terremotos.png" width="270" alt="Today's earthquakes in the Pacific"><br><b>Today's earthquakes</b><br>click for place, magnitude and time</td>
    <td align="center"><img src="docs/monitor-navegacao.png" width="270" alt="Navigation constellations around the Earth"><br><b>Satellite filter</b><br>here, navigation only (GPS, Galileo, GLONASS)</td>
    <td align="center"><img src="docs/monitor-radios.png" width="270" alt="European radios with one playing"><br><b>Live radio</b><br>plays inside PI and pauses while it speaks</td>
  </tr>
</table>

### Live aircraft

<p align="center"><img src="docs/monitor-avioes.png" width="640" alt="Live aircraft over London, with trails, on the zoomed-in globe"></p>

Turn on **Aviões** in the Monitoring bar and zoom in over a region (or say "mostra os aviões sobre
Londres", or ask for a flight by number, "onde está o voo GLO1808?"): the aircraft flying within ~460 km show up, refreshed every ~10 s and moving smoothly in
between by their speed and heading. Each one leaves a **trail** of the path it flew since you started
watching. Click a plane for flight, type, registration, altitude and speed, plus a line of its heading
for the next 10 minutes. Zoomed in, coastlines and borders are drawn in detail. Data from
[adsb.lol](https://adsb.lol) (ODbL); PI only queries it with the layer on and a region on screen, and
shows a notice if the source does not answer.

Ask (in Portuguese) for the news of a place, the weather, today's earthquakes, flights overhead (or to
show them live), a local radio or where the ISS is; it sums up the news citing the outlets. Sources, all free and
keyless: the news feeds the outlets publish (Agência Brasil, BBC News Brasil, DW Brasil, ONU News, RTP), [Open-Meteo](https://open-meteo.com),
[USGS](https://earthquake.usgs.gov), [adsb.lol](https://adsb.lol) (ODbL),
[CelesTrak](https://celestrak.org) orbits (positions computed on your PC),
[Radio Browser](https://www.radio-browser.info) and [Natural Earth](https://www.naturalearthdata.com)
outlines. It uses the internet only while open; saved orbits keep the satellites moving offline. No
cameras.

## Deep research

The **Pesquisa profunda** button (or "abra a pesquisa profunda" by voice) opens a mode where a dedicated
agent researches a topic: when the topic is vague it first asks 1–3 multiple-choice questions (you click,
answer by voice or skip), then splits it into 3–5 questions, searches Wikipedia (Portuguese and English)
and the news, reads up to 12 sources taking notes only of what answers the questions, and writes a
report with numbered citations of the sources it read (with the stronger research model, if you
downloaded it in Configurações → Hardware). It speaks a summary and stores the report in the
document base, so you can ask about it later. Takes 1–3 minutes, with progress; "cancelar pesquisa"
stops it. Free sources only, no account; very narrow topics may yield fewer sources.

<table>
  <tr>
    <td align="center"><img src="docs/pesquisa-opcoes.png" width="270" alt="Multiple-choice questions before researching"><br><b>1. Understand the request</b><br>option questions: click, answer by voice or skip</td>
    <td align="center"><img src="docs/pesquisa-lendo.png" width="270" alt="The plan's questions and the sources being read"><br><b>2. Plan and read</b><br>the plan's questions and each source ticked once read</td>
    <td align="center"><img src="docs/pesquisa-relatorio.png" width="270" alt="Report with sections and numbered citations"><br><b>3. Report</b><br>one section per question, citations [1], [2]… and the file in the base</td>
  </tr>
</table>

<sub>A real research on "baterias de sódio" (sodium batteries), run by PI itself; the app is in Portuguese.</sub>

## Development mode

The **Desenvolvimento** button (or "modo de desenvolvimento" by voice) opens a mode where PI answers by writing a Python
script: calculations, dates, conversions, spreadsheets (`.xlsx`, `.csv`), charts (`.png`) and text
files. The model reasons before writing (10–30 seconds per request) and you stay in control: the
script shows on screen and **only runs after you click Executar** (or Recusar); **Parar** stops a
running script at once and makes PI give up retrying. The output shows live, a program that asks
for input (a calculator, a menu) gets what you type in the box under it, **Rodar de novo** runs the
last program again and **Ver código** shows what ran (with **Copiar**). It runs in a separate process **with no
internet and no other programs**, limited to 60 s and 2 GB, writes only to the **work folder**
(`%LOCALAPPDATA%\PIDreams\trabalho`) and reads only that and the folders you allowed for the Files
connection; **Adicionar arquivo** copies one of your files into the work folder for PI to use (the
original stays where it was). Requests with several parts become a **task in steps**: PI shows a plan of 2 to 6 steps and does one
at a time, checking each before the next, and stops at a step that fails. Programs that need the internet
or an API are **written, not run**: PI writes the project files (code, `requirements.txt`, `.env.exemplo`,
a README), each one approved by you, and explains how to run them. These guards stop the model's mistakes, not code written to defeat them, which is why
approval is always yours. Available libraries: numpy, pandas, openpyxl, matplotlib and Pillow.

## Smart PI

The **Smart PI** button (or "abre o smart pi" by voice) turns PI into a multi-step copilot in the
style of coding agents, with the model running on your PC. On first use you pick (or create) the
**project folder**: inside it PI works without asking for approval at every step; outside it, it
touches nothing.

- **Does the whole job**: makes a plan, reads the files, creates files or edits exact snippets (the
  rest of the file stays the same), runs Python to test and checks the result before answering. If
  the answer names a file it never created, it goes back to finish.
- **Mission control**: the tab shows the plan with the steps done, the live activity (including the
  charts and images it makes), the project tree with what changed marked and the time spent.
  **Abrir no VS Code** opens the folder to follow along, and **Trocar projeto** remembers recent folders.
- **Undo a request**: before touching any file PI saves a restore point; one click brings the project
  back to how it was before the last request (the last 5 are kept).
- **Answers like an AI chat**: says one short sentence and shows the details on screen, with headings,
  lists, tables, clickable links and a suggested next step.

From **Smart PI → Conectar** you can install **the VS Code panel** (a π icon in the side bar opens
the conversation; each request shows the plan, the activity and the answer, and changed files open
in the editor; **Ctrl+Alt+P** asks from anywhere and right-clicking a selection asks about it) and
**the `pi` terminal command** (`pi "fix the failing test"` shows the work live; `pi parar`,
`pi desfazer` and `pi estado` do the rest).

<p align="center"><img src="docs/smart-vscode.png" width="360" alt="Smart PI panel in VS Code fixing a bug: request, plan, activity and an answer with a table"></p>

Both talk to the PI open on your computer through a local bridge (`127.0.0.1`) with a password that
changes every time PI starts. Requests from web pages are refused, even with the password.

Under the hood, Smart PI uses the ideas of coding agents such as the Codex CLI, adapted to a small
model: a prompt that always starts the same (Ollama reuses its cache, so each step is fast), history
summarized when it grows too long, tool output cut at the start and end, and a visible plan.
`tests/eval/agent_bench` has 110 tasks (bugs, code, data, files, multi-step, proactivity, safety and
honesty) to compare Smart PI with the Codex CLI.

## Privacy

| Stays on your PC | Uses the internet, only when you ask or connect it |
|---|---|
| Your voice (audio is never written to disk) | Weather ([Open-Meteo](https://open-meteo.com)) |
| Conversations and the AI that answers, including Smart PI requests from VS Code and the terminal (the bridge only accepts this PC) | Web search (opens in your browser; PI checks Wikipedia and the news feeds) and reading the pages you ask for |
| Camera images | Gmail and Google Calendar, if connected |
| Memory, document base and reminders | The browser, on the sites you ask for |
| Settings and passwords (encrypted) | One-time downloads of models and Node |
| Deep-research reports (in the document base) | Deep research, when you ask: the topic goes to Wikipedia and, when the news feeds have nothing, to GDELT |
| The globe and the satellite position math | Monitoring, while open: the places you ask about or click go to the weather and flight sources; the news feeds, orbits, earthquakes and the radio list are downloaded; a playing radio connects straight to the station |

No account, no subscription, no telemetry.

## Requirements

Windows 10 or 11 (64-bit), 16 GB of RAM and 15 GB of free disk space. A GPU (NVIDIA, Intel Arc
or AMD) is optional but makes answers much faster. Internet is needed during installation to
download the AI models; after that, chat works offline.

## Install

Download `PIDreams-Setup-<version>.exe` from the [latest release](../../releases/latest) and run
it. The installer is not code-signed yet, so Windows SmartScreen may warn you: click **More info →
Run anyway**. It checks the requirements, installs [Ollama](https://ollama.com) if needed and
downloads the models. No administrator rights required.

## AI models

Downloaded during installation, each under its author's license. The chat model (via Ollama) is
picked from your hardware and can be changed in the settings:

| Your PC | Chat model |
|---|---|
| No dedicated GPU, or less than 6 GB | Qwen3 4B Instruct |
| GPU with 6 to 16 GB | Qwen3 8B |
| GPU with 16 GB or more | Qwen 2.5 14B |

Plus Whisper (speech recognition), `multilingual-e5-large` (memory and document base) and, the first
time you turn the camera on, Qwen3-VL 2B (vision). All chat and vision models are Apache-2.0.

The default voice, a formal baritone, runs on Kyutai's [Pocket TTS](https://github.com/kyutai-labs/pocket-tts)
(CC-BY-4.0 weights, ~210 MB). It was made for PI dreams from a text description with
[VoxCPM2](https://huggingface.co/openbmb/VoxCPM2), without recording anyone's voice. It runs without a GPU and
streams: the first sound comes about 0.2 s after a sentence starts, 3.8 times faster than real time.

Configurações → Áudio e voz also offers the [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M) voices (Alex,
Santa, Dora, Onyx or an Alex + Santa blend; Apache-2.0, ~340 MB, downloaded the first time one is chosen)
and an optional assistant effect (light, medium or strong).

Deep research can write its report with a stronger model, Qwen 2.5 14B (~9 GB, optional, in
Configurações → Hardware). It is slower, but the research runs in the background; without it, the
chat model is used.

### From the end of your speech to the answer

PI dreams does not wait for the whole answer before it starts talking:

1. **End of speech**: 1.2 s of silence ends your turn.
2. **Transcription**: Whisper transcribes the whole sentence at once, on the CPU.
3. **Memory and documents**: related memories and document pieces are looked up.
4. **Streaming chat model**: the answer comes from Ollama piece by piece, and each sentence goes to the
   voice as soon as it is finished, while the model keeps writing the next ones.
5. **Streaming voice**: each sentence starts playing while it is still being generated, and the next one
   is prepared while the previous one plays, in one continuous audio stream with no gap between them.
   You can talk over it: PI dreams tells your voice apart from the echo of its own voice in the speakers.

The app logs how long each stage took on every turn. Measured in real conversations with Qwen3 8B on a
12 GB GPU (Intel Arc B580) and the default voice:

| Stage | Measured |
|---|---|
| Silence that ends your turn | 1.2 s |
| Transcription (Whisper small, CPU) | 1.2–1.6 s |
| Memory and document base | 0.1–0.3 s |
| First sentence from the chat model | 0.5–0.8 s in conversation; 2–3 s when it uses a tool (news, flights, search) |
| Voice until it plays | 0.11–0.20 s |
| **Total, from the end of the silence to hearing the answer** | **2.0–4.3 s** |

Before these optimizations the same PC took 8–12 s. What mattered most:

| Change | Before | After |
|---|---|---|
| Chat model on a 12 GB GPU | Qwen 2.5 14B spilled into system memory: 2.6 tokens/s | Qwen3 8B fully on the GPU: 44–58 tokens/s |
| Answer | waited for the whole text | streaming: speaks the 1st sentence while writing the rest |
| Document pieces in small talk | 5 pieces (+1,800 tokens), 1st sentence in 5–9 s | 2 pieces when the match is weak |
| Silence that ends the turn | 1.8 s | 1.2 s |
| Transcription | 4 cores: 1.56 s per sentence | one per physical core: ~1.35 s |
| Voice until it plays | 0.4–1.8 s (whole sentence generated first) | 0.11–0.20 s (streaming) |

Voice speed on the CPU: the default voice (Pocket TTS) generates speech 3.8 times faster than real time;
the Kokoro voices 5 times, but they only play once the whole sentence is ready.

## For developers

Requires [Python 3.12 from python.org](https://www.python.org/downloads/) and [Ollama](https://ollama.com).

```powershell
python -m venv .venv-dev
.venv-dev\Scripts\pip install -r requirements\build.txt
.venv-dev\Scripts\python -m pidreams
.venv-dev\Scripts\python -m pytest -q        # tests
```

`tests/unit` and `tests/smoke` run without network, GPU or models (fake sources, chat model and sound;
the few that need the downloaded models skip themselves) and run on every push in GitHub Actions. One
of them searches every tracked file for personal data and secrets. `tests/eval` holds the evaluations
with the real models and sources (tool choice, memory, monitoring, deep research, the 110 Smart PI tasks), run by hand:
`python -m tests.eval.<name>`.

Contributing (in Portuguese): [CONTRIBUTING.md](CONTRIBUTING.md) for the project rules,
[CHANGELOG.md](CHANGELOG.md) for what changed in each version and [SECURITY.md](SECURITY.md) to
report a vulnerability privately.

## Built with

[Ollama](https://ollama.com) and [Qwen](https://github.com/QwenLM) models,
[faster-whisper](https://github.com/SYSTRAN/faster-whisper), [pocket-tts](https://github.com/kyutai-labs/pocket-tts), [kokoro-onnx](https://github.com/thewh1teagle/kokoro-onnx), [VoxCPM2](https://github.com/OpenBMB/VoxCPM) (default voice design),
[Qdrant](https://qdrant.tech) and [FastEmbed](https://github.com/qdrant/fastembed),
[pypdf](https://github.com/py-pdf/pypdf), [sgp4](https://github.com/brandon-rhodes/python-sgp4), [miniaudio](https://github.com/irmen/pyminiaudio),
[Model Context Protocol](https://modelcontextprotocol.io/), [OpenCV](https://opencv.org) and
[LangChain Text Splitters](https://github.com/langchain-ai/langchain).

Monitoring data, fetched only while in use: [Natural Earth](https://www.naturalearthdata.com) (outlines, public domain), [CelesTrak](https://celestrak.org), [USGS](https://earthquake.usgs.gov), [Open-Meteo](https://open-meteo.com) (place names from [GeoNames](https://www.geonames.org)), [adsb.lol](https://adsb.lol) (ODbL), [Radio Browser](https://www.radio-browser.info), the news feeds of [Agência Brasil](https://agenciabrasil.ebc.com.br), [BBC News Brasil](https://www.bbc.com/portuguese), [DW Brasil](https://www.dw.com/pt-br), [ONU News](https://news.un.org/pt) and [RTP](https://www.rtp.pt/noticias). Deep research also uses [GDELT](https://www.gdeltproject.org).

## License

The PI dreams code is [MIT](LICENSE). The Windows installer bundles eSpeak NG and phonemizer (voice
pronunciation, GPL-3.0), so the
installer as a whole is distributed under the [GPL-3.0](LICENSES/GPL-3.0.txt). See
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

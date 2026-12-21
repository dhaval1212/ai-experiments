# Image Context

Turns screenshots into a structured interview question bank and writes a Word document.

## Prerequisites

- Python 3.10 or newer
- [Ollama](https://ollama.com) running at `http://localhost:11434`
- The vision and text models named in `.env` (these are the defaults):

```bash
ollama pull qwen2.5vl:7b
ollama pull qwen2.5:14b
```

The text model is large. If `qwen2.5:14b` does not fit in memory, set `TEXT_MODEL` in `.env` to a smaller Ollama model you have already pulled.

Input images can be `.png`, `.jpg`, `.jpeg`, or `.webp`. Optional `.txt`, `.url`, and `.webloc` files are scanned for URLs. Those links are listed in the document and are not opened.

## Setup

From the `image-context/` directory:

```bash
cd image-context
python3 -m venv image-context-venv
source image-context-venv/bin/activate
pip install -e .
```

The virtualenv folder name is your choice. `image-context-venv` is only an example. Use the same name when you activate it later.

## Configure

Copy `.env.example` to `.env` in `image-context/` and edit it as needed:

```bash
cp .env.example .env
```

| Variable | Purpose |
|---|---|
| `INPUT_FOLDER` | Screenshot folder. Leave empty to open the folder picker. |
| `USE_PICKER` | `true` opens the picker. Set `false` when `INPUT_FOLDER` is set. |
| `OUTPUT_DOCX` | Where the Word file is written. Relative paths use the directory you start the command from. |
| `OLLAMA_HOST` | Ollama address. |
| `VLM_MODEL` | Vision model used to read screenshots. |
| `TEXT_MODEL` | Text model used to consolidate questions. |
| `BATCH_SIZE` | Raw questions sent to the text model in one chunk. |

## Run

From the `image-context/` directory (so relative paths like `./output/Interview_Question_Bank.docx` and `output/.agent_cache/` resolve inside `image-context/`):

```bash
cd image-context
source image-context-venv/bin/activate
image-context
```

The first run installs nothing extra if setup already finished. Activate the virtualenv, then run `image-context`.

The document defaults to `./output/Interview_Question_Bank.docx`. Extracted screenshots are cached in `output/.agent_cache/`, so a later run skips images that were already processed.

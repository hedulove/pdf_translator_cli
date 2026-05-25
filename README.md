# PDF Translator (console + DeepSeek / OpenAI)

Python console app to:

- Select a PDF (CLI arguments or interactive prompts)
- Detect the source language
- Choose a target language
- Translate with DeepSeek or OpenAI
- Generate a translated PDF while preserving layout where possible

## API provider switch

Edit `src/settings.py`:

```python
# True = OpenAI, False = DeepSeek
USE_OPENAI = False
```

Set the matching API key in `.env`:

- `DEEPSEEK_API_KEY` when `USE_OPENAI = False`
- `OPENAI_API_KEY` when `USE_OPENAI = True`

## How it works

1. Text regions are extracted per page (PyMuPDF).
2. Source language is inferred from the first pages.
3. Each region is translated via the selected provider.
4. Pages are cloned visually, original text is covered, and translated text is drawn in the same boxes.

## Requirements

- Python 3.10+
- DeepSeek and/or OpenAI API key (depending on the flag)

## Setup

```bash
pip install -r requirements.txt
copy .env.example .env
```

Edit `.env` with your key(s).

## Run

**Interactive** (no arguments):

```bash
python app.py
```

**CLI**:

```bash
python app.py -i document.pdf -t Spanish
python app.py -i document.pdf -t English -o output/my_doc.pdf
python app.py -i document.pdf --detect-only
```

Translated PDFs are saved to `output/` by default.

## Project structure

- `app.py` — console interface
- `src/settings.py` — `USE_OPENAI` provider flag
- `src/llm_client.py` — DeepSeek / OpenAI translation client
- `src/pdf_translator.py` — PDF pipeline and language detection
- `output/` — generated PDFs

## Layout notes

- Keeps page size and non-text elements.
- Shrinks font size so text fits each region.
- Scanned PDFs without a text layer may need OCR first.

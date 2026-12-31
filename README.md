# Resume Intelligence System

Extracts structured data from resumes (text PDFs, scanned PDFs, JPG/PNG) and answers questions about
candidates, citing the resume and page. Resumes and questions can be in English or Vietnamese.
Results are in [REPORT.md](REPORT.md), use of AI tools in [AI_USAGE.md](AI_USAGE.md).

## Setup

Put your API key (`GROQ_API_KEY`) in `.env`, build the image, and open a shell in it:

```bash
cp .env.example .env
docker build -t resume-intelligence .
docker run --rm -it -u "$(id -u):$(id -g)" -v "$PWD:/app" --entrypoint bash resume-intelligence
```

On Windows, use WSL, or replace the last command in PowerShell with:

```powershell
docker run --rm -it -v "${PWD}:/app" --entrypoint bash resume-intelligence
```

The image contains everything else: Python, Tesseract and the embedding model. The shell sees only this
repository, so keep input and output folders inside it.

<details>
<summary>Without Docker</summary>

Needs Python 3.12 and Tesseract with English and Vietnamese data. On Windows, use Docker or WSL (follow
the Ubuntu line).

```bash
cp .env.example .env
sudo apt-get install tesseract-ocr tesseract-ocr-vie   # Ubuntu
brew install python@3.12 tesseract tesseract-lang      # macOS
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

The first `index` or `eval` then downloads the embedding model (490 MB) to `.ris/models`.

</details>

Tested on Linux and WSL. The macOS and PowerShell commands have not been tested.

## Run

In that shell:

```bash
# 1. Extract: one JSON file per resume, valid against resume.schema.json
python run.py extract --input <dir> --output <dir>

# 2. Index: the extracted JSON folder or the original resumes
python run.py index --input <dir>

# 3. Ask: one JSON line per question
python run.py ask --questions <file.jsonl> --output <answers.jsonl>

# 4. Evaluate: measures the metrics in REPORT.md
python run.py eval --labels labels/ --output metrics.json
```

To run one command from a script, without opening a shell:

```bash
docker run --rm -u "$(id -u):$(id -g)" -v "$PWD:/app" resume-intelligence extract --input <dir> --output <dir>
```

- A question line looks like `{"id": "q1", "question": "Who knows Python?"}`. An answer line has `id`,
  `answer`, `citations` (`resume_id`, `page`, `quote`) and `answerable`.
- Questions about an open position use `job_description.md`.
- `eval` reuses recorded model answers in `.ris/cache`; add `--fresh` to ask the models again. A new run
  gives numbers close to the report, not identical ones.

## Models

All language and vision models run on Groq.

| Job | Model |
|---|---|
| Read scanned pages and photos | `qwen/qwen3.8-27b` |
| Extract fields, answer questions | `openai/gpt-oss-120b` |
| Judge answers in `eval` | `qwen/qwen3.8-27b` |

Two more run locally without an API:
[`multilingual-e5-small`](https://huggingface.co/intfloat/multilingual-e5-small) for search, and
Tesseract when the vision model cannot read a page.

## Expected cost

Measured as token counts times list prices of 2026-12-29:

| Work | Cost |
|---|---|
| One resume (extraction) | USD 0.0033 |
| One question | USD 0.0021 |
| **30 resumes** | **about USD 0.10** |
| 50 questions | about USD 0.10 |
| One complete `eval` | about USD 0.70 |

Repeating a command reuses the recorded answers and does not pay twice. Set `RIS_MAX_COST_USD` in `.env`
to stop before a limit.

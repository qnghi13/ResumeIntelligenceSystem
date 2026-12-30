# Resume Intelligence System

Extracts structured data from resumes (text PDFs, scanned PDFs, JPG/PNG) and answers questions
about candidates, citing the resume and page. Resumes and questions can be in English or
Vietnamese.

Results, experiments and limits are in [REPORT.md](REPORT.md). How AI tools were used is in
[AI_USAGE.md](AI_USAGE.md).

## Setup

Copy the settings file first, then choose Docker or Python.

```bash
cp .env.example .env      # then fill in one API key
```

**Docker**

```bash
docker build -t resume-intelligence .
```

**Python 3.12**

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

## Run

```bash
# 1. Extract: one JSON file per resume, valid against resume.schema.json
python run.py extract --input <dir> --output <dir>

# 2. Index: accepts the extracted JSON folder or the original resumes
python run.py index --input <dir>

# 3. Ask: one JSON line per question
python run.py ask --questions <file.jsonl> --output <answers.jsonl>

# 4. Evaluate: measures every metric in REPORT.md
python run.py eval --labels labels/ --output metrics.json
```

With Docker, replace `python run.py` with the command below. It mounts the repository, so inputs,
outputs and the index (`.ris/`) stay on your machine between runs. Keep input folders inside the
repository, or mount them with another `-v`.

```bash
docker run --rm --env-file .env -u "$(id -u):$(id -g)" -v "$PWD:/app" resume-intelligence <command>
```

Each line of the questions file looks like `{"id": "q1", "question": "Who knows Python?"}`.

A resume that cannot be read still gets a valid, empty JSON file with the reason in `meta.errors`.
Values that do not appear in the resume text are listed in `meta.warnings`.

Exit codes: `0` success, `1` every resume or question failed or the evaluation could not be finished,
`2` missing input, no index, no API key for `eval`, or wrong arguments.

## Search index

`index` replaces the previous index only after everything has worked. Original resumes are extracted
first, reusing recorded model answers. If a folder holds both a resume and its up-to-date JSON, the
JSON is used.

Text is turned into vectors by [`multilingual-e5-small`](https://huggingface.co/intfloat/multilingual-e5-small)
(MIT), which runs on the CPU without an API. The Docker image contains it. Outside Docker it is
downloaded once (490 MB) to `.ris/models`, or to `RIS_MODEL_DIR`. To download it in advance, run
`python -m ris.model_files`.

## Answering questions

Each output line has `id`, `answer`, `citations` (`resume_id`, `page`, `quote`) and `answerable`.

1. A model call turns the question into conditions on the extracted fields, such as "certificate
   from 2023". Full names are matched by code, ignoring accents and letter case.
2. Code selects at most ten candidates: those the question names, or those who meet the conditions.
   If there are no conditions or nobody meets them, it takes the ten most similar to the question.
3. The model gets the extracted fields and the whole text of these candidates. It answers in the
   language of the question and quotes the resumes.
4. Code looks up every quote and finds its page. Quotes that are not in the resume are dropped. If
   none is left, the model gets one more try, and after that the answer is a refusal.

The model also gets `job_description.md`, for questions about the open position. Replace that file to
use another one.
A question that fails for a technical reason still gets a line, with `answerable: false`, and the
reason is printed to stderr. The questions file may also use `query` or `text` instead of
`question`.

## Evaluation

`eval` runs the whole system on the labeled resumes and questions, with its own index, and writes
the metrics to one file. It calls the models with your API key: about USD 0.70 and 11 minutes for
24 resumes and 80 questions in five configurations. The test split is measured only when `test_locked`
in `labels/splits.json` is `true`, as it is now.

- **Extraction:** precision, recall and F1, by field, file type, layout and language
- **Search:** recall@1/3/5/10 and MRR over (resume, page) pairs, by question type
- **Answers:** correct, partial or incorrect according to a judge model, by question type; citation
  accuracy; correct and false refusals
- **Judge:** agreement with the author's own grades in `labels/judge_human.jsonl`
- **Cost and time** per resume and per question

Models do not answer in exactly the same way every time, so expect numbers close to the report, not
identical. A repeated run reuses the answers in `.ris/cache`; add `--fresh` to ask the models again.
Extracted records, answers and search results of the last run are in `.ris/eval`.

## Expected cost

Measured with the default Groq models: about USD 0.0033 per resume and USD 0.0021 per question. That is
**about USD 0.10 for 30 resumes**, plus USD 0.10 for 50 questions. Set `RIS_MAX_COST_USD` in `.env` to stop
before a limit.

## Models

| Job | Groq (default) | Gemini |
|---|---|---|
| Read scanned pages and photos | `qwen/qwen3.8-27b` | `gemini-3.5-flash-lite` |
| Extract fields, answer questions | `openai/gpt-oss-120b` | `gemini-3.5-flash-lite` |
| Judge answers in `eval` | `qwen/qwen3.8-27b` | `gemini-3.5-flash-lite` |

Set `LLM_PROVIDER` in `.env` to switch. Only the Groq models have been tested so far.

To check a key, its rate limits and the reading quality for about USD 0.01, run
`uv run python -m tools.probe_limits`. On 2026-12-29 our Groq Developer key reported 500,000
requests per day and 250,000 tokens per minute for each model. Smaller limits also work: the client
waits and retries when the provider asks it to.

Answers are cached in `.ris/cache`, so repeating a command does not pay twice.

## Development

```bash
uv sync
uv run pytest
uv run ruff check . && uv run ruff format --check .
```

After a new `eval`, run `uv run python -m tools.report_tables` to rewrite the tables of `REPORT.md`.

After changing `ris/schema.py`, run `uv run python -m ris.schema` to regenerate
`resume.schema.json`.

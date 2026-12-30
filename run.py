"""Command line entry point: extract, index, ask, eval."""

import argparse
import logging
import sys
from datetime import date
from pathlib import Path

from ris import stubs
from ris.answer import answer_file
from ris.config import FINAL, Settings
from ris.embed import Embedder
from ris.extract import extract_dir
from ris.index import IndexMissing, NothingToIndex, build_index, load_index, require_index
from ris.llm import LLMClient

JOB_DESCRIPTION = Path(__file__).resolve().parent / "job_description.md"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="run.py", description="Resume Intelligence System")
    commands = parser.add_subparsers(dest="command", required=True)

    extract = commands.add_parser("extract", help="write one JSON file per resume")
    extract.add_argument("--input", type=Path, required=True)
    extract.add_argument("--output", type=Path, required=True)

    index = commands.add_parser("index", help="index extracted JSON files or original resumes")
    index.add_argument("--input", type=Path, required=True)

    ask = commands.add_parser("ask", help="answer a JSONL file of questions")
    ask.add_argument("--questions", type=Path, required=True)
    ask.add_argument("--output", type=Path, required=True)

    evaluate = commands.add_parser("eval", help="reproduce every metric in REPORT.md")
    evaluate.add_argument("--labels", type=Path, required=True)
    evaluate.add_argument("--output", type=Path, required=True)
    return parser


def require(condition: bool, message: str) -> None:
    if not condition:
        raise FileNotFoundError(message)


def run_extract(input_dir: Path, output_dir: Path) -> int:
    settings = Settings.load()
    llm = LLMClient(settings)
    summary = extract_dir(input_dir, output_dir, llm, FINAL, settings.concurrency)
    if not summary.ok + summary.failed:
        print(f"no resumes (.pdf, .jpg, .jpeg, .png) found in {input_dir}", file=sys.stderr)
        return 0
    print(
        f"{summary.ok} resumes extracted, {summary.failed} failed, "
        f"model cost ${summary.cost_usd:.4f}",
        file=sys.stderr,
    )
    return 0 if summary.ok else 1


def run_index(input_dir: Path) -> int:
    settings = Settings.load()
    llm = LLMClient(settings)
    embedder = Embedder(FINAL.embedding)
    try:
        count = build_index(
            input_dir, settings.index_dir, llm, FINAL, embedder, settings.concurrency
        )
    except NothingToIndex as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    print(f"{count} resumes indexed in {settings.index_dir}", file=sys.stderr)
    return 0


def run_ask(questions: Path, output: Path) -> int:
    settings = Settings.load()
    require_index(settings.index_dir)
    index = load_index(settings.index_dir, Embedder(FINAL.embedding))
    jd = None
    if JOB_DESCRIPTION.exists():
        jd = JOB_DESCRIPTION.read_text(encoding="utf-8-sig", errors="replace")
    today = date.today().strftime("%B %Y")
    llm = LLMClient(settings)
    traces = answer_file(questions, output, index, llm, FINAL, jd, today, settings.concurrency)
    failed = sum(trace.error is not None for trace in traces)
    print(
        f"{len(traces) - failed} questions answered, {failed} failed, "
        f"model cost ${sum(trace.cost_usd for trace in traces):.4f}",
        file=sys.stderr,
    )
    return 1 if traces and failed == len(traces) else 0


def main(argv: list[str]) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "extract":
            require(args.input.is_dir(), f"input folder not found: {args.input}")
            return run_extract(args.input, args.output)
        if args.command == "index":
            require(args.input.is_dir(), f"input folder not found: {args.input}")
            return run_index(args.input)
        if args.command == "ask":
            require(args.questions.is_file(), f"questions file not found: {args.questions}")
            return run_ask(args.questions, args.output)
        require(args.labels.is_dir(), f"labels folder not found: {args.labels}")
        return stubs.evaluate(args.labels, args.output)
    except (FileNotFoundError, IndexMissing) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    from dotenv import load_dotenv

    load_dotenv()
    logging.basicConfig(level=logging.WARNING, format="%(message)s")
    logging.getLogger("ris").setLevel(logging.INFO)
    sys.exit(main(sys.argv[1:]))

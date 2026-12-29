"""Command line entry point: extract, index, ask, eval."""

import argparse
import sys
from pathlib import Path

from ris import stubs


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


def main(argv: list[str]) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "extract":
            require(args.input.is_dir(), f"input folder not found: {args.input}")
            return stubs.extract(args.input, args.output)
        if args.command == "index":
            require(args.input.is_dir(), f"input folder not found: {args.input}")
            return stubs.index(args.input)
        if args.command == "ask":
            require(args.questions.is_file(), f"questions file not found: {args.questions}")
            return stubs.ask(args.questions, args.output)
        require(args.labels.is_dir(), f"labels folder not found: {args.labels}")
        return stubs.evaluate(args.labels, args.output)
    except FileNotFoundError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    from dotenv import load_dotenv

    load_dotenv()
    sys.exit(main(sys.argv[1:]))

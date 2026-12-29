"""Render the fictional people in data/personas/ to clean PDFs in data/originals/.

Our own designs are HTML printed by Chromium. Third-party designs are LaTeX templates, fetched at
a pinned commit into .ris/templates and compiled with Tectonic (https://tectonic-typesetting.github.io).

Usage: uv run python -m tools.make_resumes [cv_01 ...]
"""

import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import jinja2
from PIL import Image, ImageDraw

from tools.dataset import SLOTS
from tools.personas import load_personas

TEMPLATES = Path(__file__).parent / "templates"
CHECKOUTS = Path(".ris/templates")
ORIGINALS = Path("data/originals")
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


@dataclass(frozen=True)
class LatexTemplate:
    repo: str
    commit: str
    license: str
    folder: str = "."  # where the class file and fonts live
    preamble: str = ""  # file whose preamble is reused when the design is not a class
    patches: tuple[tuple[str, str, str], ...] = ()  # file, pattern, replacement


LATEX = {
    "jakegut": LatexTemplate(
        "jakegut/resume",
        "3e64a93",
        "MIT",
        preamble="resume.tex",
        # pdfTeX-only commands; Tectonic is XeTeX and embeds Unicode text anyway
        patches=(("resume.tex", r"\\input\{glyphtounicode\}|\\pdfgentounicode=1", ""),),
    ),
    "billryan": LatexTemplate(
        "billryan/resume",
        "eadc395",
        "MIT",
        preamble="resume.tex",
        # The small caps font has no Vietnamese letters
        patches=(("resume.cls", r"\\scshape", r"\bfseries"),),
    ),
    "deedy": LatexTemplate(
        "deedy/Deedy-Resume",
        "6d06ba7",
        "Apache-2.0",
        folder="OpenFonts",
        preamble="deedy_resume-openfont.xtx",
    ),
    "awesome": LatexTemplate(
        "posquit0/Awesome-CV",
        "6701180",
        "LPPL-1.3c",
        # Use fonts that are installed here and have Vietnamese letters
        patches=(
            ("awesome-cv.cls", r"(?s)\s*FontFace=\{l\}\{\w+\}\{[^}]*\},", ""),
            ("awesome-cv.cls", r"Source Sans 3|\{Roboto\}", "{Liberation Sans}"),
            ("awesome-cv.cls", r"\{\{Liberation Sans\}\}", "{Liberation Sans}"),
            ("awesome-cv.cls", r"\s*Renderer=HarfBuzz,", ""),
            ("awesome-cv.cls", r"fontawesome6", "fontawesome5"),
        ),
    ),
    "twenty": LatexTemplate(
        "spagnuolocarmine/TwentySecondsCurriculumVitae-LaTex", "f7815bd", "MIT"
    ),
    "latexcv": LatexTemplate(
        "jankapunkt/latexcv", "c4284b2", "MIT", folder="sidebar", preamble="main.tex"
    ),
}


def format_date(value: str | None, style: str) -> str:
    if not value or "-" not in value:
        return value or ""
    year, month = value.split("-")
    return {
        "mon": f"{MONTHS[int(month) - 1]} {year}",
        "num": f"{month}/{year}",
        "vi": f"Tháng {int(month)}/{year}",
    }[style]


def format_range(item: dict, style: str, present: str | None = "Present", dash: str = "–") -> str:
    """`present` is printed for current jobs; other items without an end date show the start."""
    start, end = item.get("start_date"), item.get("end_date")
    last = format_date(end, style) if end else (present if item.get("is_current") else None)
    return f" {dash} ".join(part for part in (format_date(start, style), last) if part)


def escape_tex(text: str) -> str:
    return re.sub(r"[&%$#_{}]", lambda m: "\\" + m.group(), str(text))


def _env(folder: str, **options) -> jinja2.Environment:
    env = jinja2.Environment(
        loader=jinja2.FileSystemLoader(TEMPLATES / folder),
        trim_blocks=True,
        lstrip_blocks=True,
        **options,
    )
    env.filters.update(tex=escape_tex, date=format_date, dates=format_range)
    return env


def checkout(template: LatexTemplate) -> Path:
    target = CHECKOUTS / template.repo.replace("/", "_")
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        url = f"https://github.com/{template.repo}"
        subprocess.run(["git", "clone", "-q", url, str(target)], check=True)
        subprocess.run(["git", "-C", str(target), "checkout", "-q", template.commit], check=True)
    return target


def draw_art(folder: Path) -> None:
    """A drawn portrait and an abstract banner, so no real person's photo is needed."""
    avatar = Image.new("RGB", (400, 400), "#dfe8ec")
    draw = ImageDraw.Draw(avatar)
    draw.ellipse((130, 80, 270, 230), fill="#6b7f8a")
    draw.ellipse((60, 250, 340, 560), fill="#6b7f8a")
    avatar.save(folder / "avatar.png")
    banner = Image.new("RGB", (1400, 420), "#f3ead7")
    draw = ImageDraw.Draw(banner)
    for i, color in enumerate(["#d8572a", "#f7b538", "#780116", "#2a7f8e", "#c32f27"]):
        draw.pieslice((i * 290 - 40, 60, i * 290 + 300, 400), 180 + i * 35, 360 + i * 35, color)
    banner.save(folder / "banner.png")


def render_latex(resume_id: str, name: str, persona: dict) -> None:
    template = LATEX[name]
    source = checkout(template)
    build = Path(".ris/build") / resume_id
    shutil.rmtree(build, ignore_errors=True)
    shutil.copytree(source / template.folder, build, ignore=shutil.ignore_patterns(".git"))
    draw_art(build)
    for file, pattern, replacement in template.patches:
        path = build / file
        path.write_text(
            re.sub(pattern, lambda _, r=replacement: r, path.read_text("utf-8")), "utf-8"
        )
    env = _env(
        "latex",
        undefined=jinja2.StrictUndefined,
        block_start_string="((*",
        block_end_string="*))",
        variable_start_string="(((",
        variable_end_string=")))",
        comment_start_string="((=",
        comment_end_string="=))",
    )
    body = env.get_template(f"{name}.tex.j2").render(p=persona)
    preamble = ""
    if template.preamble:
        preamble = (build / template.preamble).read_text("utf-8").split(r"\begin{document}")[0]
    (build / f"{resume_id}.tex").write_text(preamble + body, encoding="utf-8")
    tectonic = os.getenv("TECTONIC", "tectonic")
    run = subprocess.run(
        [tectonic, "-X", "compile", f"{resume_id}.tex"], cwd=build, capture_output=True, text=True
    )
    if run.returncode:
        raise RuntimeError(f"{resume_id} ({name}): {run.stderr[-1500:]}")
    shutil.copy(build / f"{resume_id}.pdf", ORIGINALS)


def render_html(jobs: list[tuple[str, str, dict]]) -> None:
    from playwright.sync_api import sync_playwright

    env = _env("html", autoescape=True)  # optional fields are simply left out
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        for resume_id, name, persona in jobs:
            page.set_content(env.get_template(f"{name}.html.j2").render(p=persona))
            page.pdf(
                path=ORIGINALS / f"{resume_id}.pdf",
                prefer_css_page_size=True,
                print_background=True,
            )
        browser.close()


def main(chosen: list[str]) -> int:
    ORIGINALS.mkdir(parents=True, exist_ok=True)
    personas = {k: v for k, v in load_personas().items() if not chosen or k in chosen}
    jobs = [(i, SLOTS[i].template, persona) for i, persona in personas.items()]
    render_html([job for job in jobs if job[1] not in LATEX])
    failed = 0
    with ThreadPoolExecutor(3) as pool:
        futures = [pool.submit(render_latex, *job) for job in jobs if job[1] in LATEX]
        for future in futures:
            if error := future.exception():
                failed = 1
                print(error, file=sys.stderr)
    return failed


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

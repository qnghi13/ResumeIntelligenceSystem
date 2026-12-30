"""Answer questions about the indexed candidates, with checked citations."""

import copy
import json
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Literal, get_args

from pydantic import BaseModel, ValidationError

from ris import prompts
from ris.chunking import ENTRY_KEYS, Chunk, entry_lines
from ris.config import PipelineConfig
from ris.filters import CONDITION_SCHEMA, Condition, Selection, describe, facts, select, usable
from ris.grounding import find_quote
from ris.index import Hit, Index
from ris.llm import LLMClient, LLMUnavailable, Meter
from ris.normalize import fold
from ris.schema import PageText, Resume

log = logging.getLogger(__name__)

Kind = Literal["single", "multi", "compare", "jd"]
MAX_FILTERED = 10  # candidates whose fields are read after filtering
SEARCH_DEPTH = 10  # results reported for filtered candidates; the model does not see them
MAX_RERANKED = 5  # with `rerank`, unless more people meet the conditions
MAX_CONTEXT_CHARS = 150_000  # about 50,000 tokens, or 80 one-page resumes
# Candidates screened in one call. Reading all 12 dev resumes at once, the model named exactly the
# right people for 8 of 15 questions; screening them in groups of 4 it did for 13 of 14
GROUP = 4
_VIETNAMESE = re.compile(r"[ăâđêôơưạảấầẩẫậắằẳẵặẹẻẽếềểễệỉịọỏốồổỗộớờởỡợụủứừửữựỳỵỷỹ]", re.IGNORECASE)
# Common words of questions, without accents. Left out are words that exist in both languages or are
# also names, such as "an", "do", "so" and "nam"
_VIETNAMESE_WORDS = (
    "ai bao biet cac cho co cua cung dang dau duoc gi hien hoc hon khong kinh la lam nao nghiem "
    "nguoi nhat nhieu nhung o sanh tai theo truong tu tung ung va vao vi viec vien voi"
)
_ENGLISH_WORDS = (
    "a and are as at been by compare did does for from has have her his how in is list many most "
    "of on or that the their they to was what when where which who whose why with"
)
NOT_FOUND = {
    "en": "This information was not found in the resumes.",
    "vi": "Không tìm thấy thông tin này trong các CV.",
}
TECHNICAL_ERROR = {
    "en": "This question could not be answered because of a technical error.",
    "vi": "Không trả lời được câu hỏi này do lỗi kỹ thuật.",
}

PLAN_SCHEMA = {
    "type": "object",
    "properties": {
        "language": {"type": "string", "enum": ["en", "vi"]},
        "kind": {"type": "string", "enum": list(get_args(Kind))},
        "resume_ids": {"type": "array", "items": {"type": "string"}},
        "queries": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["language", "kind", "resume_ids", "queries"],
    "additionalProperties": False,
}
FILTER_SCHEMA = {
    "type": "object",
    "properties": {
        "resume_ids": {"type": "array", "items": {"type": "string"}},
        "everyone": {"type": "boolean"},
        "conditions": {"type": "array", "items": CONDITION_SCHEMA},
    },
    "required": ["resume_ids", "everyone", "conditions"],
    "additionalProperties": False,
}
ANSWER_SCHEMA = {
    "type": "object",
    "properties": {
        "citations": {  # first, so the answer follows from the evidence
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"resume_id": {"type": "string"}, "quote": {"type": "string"}},
                "required": ["resume_id", "quote"],
                "additionalProperties": False,
            },
        },
        "answer": {"type": "string"},
        "answerable": {"type": "boolean"},
    },
    "required": ["citations", "answer", "answerable"],
    "additionalProperties": False,
}

ENTRY_ANSWER_SCHEMA = copy.deepcopy(ANSWER_SCHEMA)
_CITED = ENTRY_ANSWER_SCHEMA["properties"]["citations"]["items"]
_CITED["properties"] = {name: {"type": "string"} for name in ("resume_id", "entry", "quote")}
_CITED["required"] = ["resume_id", "entry", "quote"]

_GAP = re.compile(r"\.{3,}|…|\n")
_JSON_VALUE = re.compile(r'"\w+":\s*"([^"]+)"')


@dataclass(frozen=True)
class QuestionPlan:
    kind: Kind
    resume_ids: list[str]  # the candidates the question names
    queries: list[str]  # searched in addition to the question itself
    language: Literal["en", "vi"] = "en"
    certain: bool = False  # the question gives the full name of every one of them
    conditions: list[Condition] = field(default_factory=list)  # on the extracted fields


@dataclass(frozen=True)
class AnswerTrace:
    answer: dict  # the output line
    plan: QuestionPlan | None = None
    hits: list[Hit] = field(default_factory=list)  # the search result, best first
    context: list[tuple[str, int]] = field(default_factory=list)  # (resume, page) the model saw
    error: str | None = None
    cost_usd: float = 0.0
    latency_s: float = 0.0  # of the model calls, so a replay reports the recorded time


class _Finding(BaseModel):
    finding: str
    matches: bool


class _Quote(BaseModel):
    resume_id: str
    quote: str
    entry: str = ""  # the extracted entry that holds it, when the model was asked for one


class _Reply(BaseModel):
    citations: list[_Quote]
    answer: str
    answerable: bool


def answer_file(
    questions: Path,
    output: Path,
    index: Index,
    llm: LLMClient,
    cfg: PipelineConfig,
    jd: str | None,
    today: str,
    workers: int = 4,
) -> list[AnswerTrace]:
    """Write one line per question, in order, as soon as it is ready."""
    asked = read_questions(questions)
    output.parent.mkdir(parents=True, exist_ok=True)
    traces = []
    with ThreadPoolExecutor(workers) as pool, output.open("w", encoding="utf-8") as out:
        for trace in pool.map(
            lambda item: answer_question(*item, index, llm, cfg, jd, today), asked
        ):
            out.write(json.dumps(trace.answer, ensure_ascii=False) + "\n")
            out.flush()
            traces.append(trace)
            log.info("[%d/%d] %s: %s", len(traces), len(asked), trace.answer["id"],
                     trace.error or "ok")  # fmt: skip
    return traces


def read_questions(path: Path) -> list[tuple[str | int, str]]:
    """(id, question) of every line that is a JSON object. The question is empty when missing."""
    questions = []
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    for number, line in enumerate(text.split("\n"), 1):  # splitlines() also cuts inside strings
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            item = None
        if not isinstance(item, dict):
            log.warning("%s line %d is not a JSON object, skipped", path.name, number)
            continue
        question = next((item[key] for key in ("question", "query", "text") if item.get(key)), "")
        questions.append((item.get("id", str(number)), str(question)))
    return questions


def answer_question(
    qid: str | int,
    question: str,
    index: Index,
    llm: LLMClient,
    cfg: PipelineConfig,
    jd: str | None,
    today: str,
) -> AnswerTrace:
    """Never raises: a technical problem is written to `error` of the trace."""
    meter = Meter(llm)
    plan, evidence, error = None, _Evidence([], []), None
    try:
        if not question.strip():
            raise ValueError("the line has no question")
        if cfg.planning == "llm":
            plan = make_plan(question, index, meter, jd)
        elif cfg.planning == "filter":
            plan = plan_by_conditions(question, index, meter)
        else:
            plan = plan_by_names(question, index)
        reply, evidence = _reply(question, plan, index, meter, cfg, jd, today)
        citations = _verified(reply, evidence, index)
        if reply.answerable and not citations:
            reply = _Reply(citations=[], answer=NOT_FOUND[plan.language], answerable=False)
    except Exception as problem:  # one bad question must not stop the others
        log.debug("question %s failed", qid, exc_info=True)
        error = f"{type(problem).__name__}: {problem}"
        citations = []
        language = plan.language if plan else question_language(question)
        reply = _Reply(citations=[], answer=TECHNICAL_ERROR[language], answerable=False)
    line = {
        "id": qid,
        "answer": reply.answer,
        "citations": citations if reply.answerable else [],
        "answerable": reply.answerable,
    }
    context = list(dict.fromkeys((c.resume_id, c.page) for c in evidence.passages))
    return AnswerTrace(line, plan, evidence.hits, context, error, meter.cost_usd, meter.latency_s)


# Planning


def plan_by_names(question: str, index: Index) -> QuestionPlan:
    """Without a model: search with the question itself, in the resumes of the people it names."""
    named = _full_names(question, index)
    kind = "single" if len(named) == 1 else "compare" if named else "multi"
    return QuestionPlan(kind, named, [], question_language(question), certain=bool(named))


def plan_by_conditions(question: str, index: Index, llm: LLMClient) -> QuestionPlan:
    """A model turns the question into conditions that code can check."""
    plan = plan_by_names(question, index)
    try:
        data = llm.complete(
            "text",
            prompts.FILTER_SYSTEM,
            prompts.plan_user(
                question, _names(index), None, _similar_names(question, index, plan.resume_ids)
            ),
            schema=FILTER_SCHEMA,
        ).data
        conditions = usable(Condition(**item) for item in data["conditions"])
    except (LLMUnavailable, ValidationError) as error:
        log.warning("no conditions (%s); ranking everyone by similarity", error)
        return plan
    guessed = [resume_id for resume_id in data["resume_ids"] if resume_id in index.resumes]
    resume_ids = list(dict.fromkeys(plan.resume_ids + guessed))
    everyone = data["everyone"] or not resume_ids
    kind = "multi" if everyone else "single" if len(resume_ids) == 1 else "compare"
    certain = plan.certain and set(guessed) <= set(plan.resume_ids)
    return QuestionPlan(kind, resume_ids, [], plan.language, certain, conditions)


def _similar_names(question: str, index: Index, named: list[str]) -> list[str]:
    """Candidates whose name shares a word with the question. A single shared word proves nothing:
    without accents "tiếng Anh" contains the name Anh, and "Hà Nội" the name Hà. So the model
    decides, but it is told where to look."""
    words = set(_words(question))
    return [
        resume_id
        for resume_id, name in _names(index).items()
        if resume_id not in named and any(len(w) > 1 and w in words for w in _words(name or ""))
    ]


def make_plan(question: str, index: Index, llm: LLMClient, jd: str | None) -> QuestionPlan:
    named = _full_names(question, index)
    names = _names(index)
    similar = _similar_names(question, index, named)
    try:
        data = llm.complete(
            "text",
            prompts.PLAN_SYSTEM,
            prompts.plan_user(question, names, jd, similar),
            schema=PLAN_SCHEMA,
        ).data
    except LLMUnavailable as error:
        log.warning("planning failed (%s); searching with the question itself", error)
        return plan_by_names(question, index)
    guessed = [resume_id for resume_id in data["resume_ids"] if resume_id in index.resumes]
    resume_ids = list(dict.fromkeys(named + guessed))
    certain = bool(named) and set(guessed) <= set(named)
    return QuestionPlan(data["kind"], resume_ids, data["queries"], data["language"], certain)


def _full_names(question: str, index: Index) -> list[str]:
    """Candidates whose whole name is in the question."""
    words = _words(question)
    places: dict[str, tuple[int, int]] = {}
    for resume_id, resume in index.resumes.items():
        name = _words(resume.name or "")
        # "Vikram S. Nair" is also "Vikram Nair", but the last letter of "Nguyễn Văn B" counts
        short = [w for n, w in enumerate(name) if len(w) > 1 or n in (0, len(name) - 1)]
        for form in (name, short):
            if len(form) < 2 or resume_id in places:
                continue
            for start in range(len(words) - len(form) + 1):
                if words[start : start + len(form)] == form:
                    places[resume_id] = (start, start + len(form))
                    break
    return [
        resume_id
        for resume_id, (start, end) in places.items()
        # "Minh Anh Tran" inside "Minh Anh Tran Le" is another person
        if not any(a <= start and end <= b and (a, b) != (start, end) for a, b in places.values())
    ]


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", fold(text))


# Evidence


def retrieve(question: str, plan: QuestionPlan, index: Index, cfg: PipelineConfig) -> list[Hit]:
    """The best chunks, best first. Only questions about named people are limited to them."""
    if cfg.retrieval != "dense" or cfg.rerank:
        raise NotImplementedError(f"retrieval={cfg.retrieval!r}, rerank={cfg.rerank}")
    limited = plan.resume_ids and plan.kind != "multi"
    return index.search(
        [question, *plan.queries], cfg.top_k, set(plan.resume_ids) if limited else None
    )


@dataclass(frozen=True)
class _Evidence:
    """What the answering call gets to see."""

    hits: list[Hit]
    passages: list[Chunk]  # in reading order, so a small change of the scores changes nothing
    about: list[str] = field(default_factory=list)  # the candidates the question names
    findings: dict[str, _Finding] | None = None  # for questions about everyone
    profiles: str = ""  # the extracted fields of the people who matter
    selection: Selection | None = None  # of the metadata filter


def _gather(
    question: str,
    plan: QuestionPlan,
    index: Index,
    llm: Meter,
    cfg: PipelineConfig,
    jd: str | None,
    today: str,
) -> _Evidence:
    """The search results. For questions about several people, `cfg.candidates` can add their
    extracted fields or their whole text."""
    if cfg.candidates in ("filtered", "filtered_full_text"):
        return _filtered(question, plan, index, llm, cfg, jd, today)
    hits = retrieve(question, plan, index, cfg)
    found = sorted((hit.chunk for hit in hits), key=_position)
    named = plan.resume_ids
    if plan.kind == "single" or cfg.candidates == "none":
        return _Evidence(hits, found, named)
    if cfg.candidates == "table":
        return _Evidence(hits, found, named, profiles=_profiles(list(index.resumes), index))
    findings, people = None, named
    if plan.kind == "multi" or not named:
        findings = _screen(question, found, index, llm, jd, today)
        best_first = dict.fromkeys([*(hit.chunk.resume_id for hit in hits), *findings])
        people = [resume_id for resume_id in best_first if findings[resume_id].matches]
    if cfg.candidates == "groups":
        return _Evidence(hits, found, named, findings, _profiles(people, index))
    # The model leaves out a candidate it cannot quote. The findings or the profiles say what the
    # text means, such as that "điểm trung bình" is a GPA
    text = _full_text(people, index) or found
    return _Evidence(hits, text, named, findings, "" if findings else _profiles(people, index))


def _filtered(
    question: str,
    plan: QuestionPlan,
    index: Index,
    llm: Meter,
    cfg: PipelineConfig,
    jd: str | None,
    today: str,
) -> _Evidence:
    """The fields of at most `MAX_FILTERED` people: those the question names, or those who fit its
    conditions. The search only decides who comes first. With `rerank`, a model chooses
    `MAX_RERANKED` of them when no condition could."""
    ranked = index.search([question], len(index.chunks))
    by_similarity = list(dict.fromkeys(hit.chunk.resume_id for hit in ranked))
    selection = None
    people = plan.resume_ids
    if plan.kind == "multi" or not people:
        if plan.conditions:
            selection = select(index.resumes, plan.conditions, today)
        chosen = by_similarity
        if selection and selection.meet + selection.mention:
            chosen = [
                resume_id
                for group in (selection.meet, selection.mention, selection.unknown)
                for resume_id in sorted(group, key=by_similarity.index)
            ]
        fitting = selection.meet + selection.mention if selection else []
        people = list(dict.fromkeys([*people, *chosen]))[:MAX_FILTERED]
        if cfg.rerank and fitting:
            keep = max(MAX_RERANKED, len({*plan.resume_ids, *fitting}))
            people = people[:keep]
            checked = [resume_id for resume_id in selection.unknown if resume_id in people]
            selection = replace(selection, unknown=checked)
        elif cfg.rerank and len(people) > MAX_RERANKED:
            ranked_people = _rerank(question, people, index, llm, jd, today)
            order = dict.fromkeys([*plan.resume_ids, *ranked_people, *people])
            people = list(order)[: max(MAX_RERANKED, len(plan.resume_ids))]
    hits = [hit for hit in ranked if hit.chunk.resume_id in people][:SEARCH_DEPTH]
    text = _full_text(people, index) if cfg.candidates == "filtered_full_text" else []
    profiles = _profiles(people, index, today, with_ids=cfg.citing == "entries")
    return _Evidence(hits, text, plan.resume_ids, profiles=profiles, selection=selection)


def _rerank(
    question: str, people: list[str], index: Index, llm: Meter, jd: str | None, today: str
) -> list[str]:
    """The candidates a model finds most relevant, best first. Nobody when the call fails."""
    ids = {"type": "array", "items": {"type": "string"}}
    schema = {
        "type": "object",
        "properties": {"resume_ids": ids},
        "required": ["resume_ids"],
        "additionalProperties": False,
    }
    system = prompts.RERANK_SYSTEM.format(count=MAX_RERANKED)
    user = prompts.screen_user(
        question, [], _names(index), today, _profiles(people, index, today), jd
    )
    try:
        chosen = llm.complete("text", system, user, schema=schema).data["resume_ids"]
    except LLMUnavailable as error:
        log.warning("no reranking (%s); keeping the order of the search", error)
        return []
    return [resume_id for resume_id in chosen if resume_id in people]


def _full_text(resume_ids: list[str], index: Index) -> list[Chunk]:
    """The pages of these candidates, as far as they fit. The first ones are kept."""
    pages, size = [], 0
    for number, resume_id in enumerate(resume_ids):
        resume = index.resumes[resume_id]
        size += sum(len(page.text) for page in resume.source.pages)
        if size > MAX_CONTEXT_CHARS and pages:
            log.warning("the text of %d of %d candidates fits", number, len(resume_ids))
            break
        pages += [
            Chunk(f"{resume_id}:{page.page}:0", resume_id, page.page, "", page.text)
            for page in resume.source.pages
        ]
    return sorted(pages, key=_position)


def _screen(
    question: str, passages: list[Chunk], index: Index, llm: Meter, jd: str | None, today: str
) -> dict[str, _Finding]:
    """What each candidate has to do with the question, read a few candidates at a time."""
    findings = {}
    everyone = list(index.resumes)
    for start in range(0, len(everyone), GROUP):
        group = everyone[start : start + GROUP]
        user = prompts.screen_user(
            question,
            [chunk for chunk in passages if chunk.resume_id in group],
            _names(index),
            today,
            _profiles(group, index),
            jd,
        )
        data = llm.complete(
            "text", prompts.SCREEN_SYSTEM, user, schema=_screening_schema(group)
        ).data
        findings |= {resume_id: _Finding.model_validate(data[resume_id]) for resume_id in group}
    return findings


def _profiles(
    resume_ids: list[str], index: Index, today: str | None = None, with_ids: bool = False
) -> str:
    """The extracted fields, one JSON line per candidate, without the empty ones. With `today`, also
    what code has counted. `with_ids` names every entry, such as "experience.0"."""

    def compact(value):
        if isinstance(value, dict):
            return {key: small for key, child in value.items() if (small := compact(child))}
        return [compact(child) for child in value] if isinstance(value, list) else value

    lines = []
    for resume_id in resume_ids:
        fields = index.resumes[resume_id].model_dump(exclude={"source", "meta"})
        if with_ids:
            for section in ENTRY_KEYS:
                fields[section] = [
                    {"id": f"{section}.{number}"} | entry
                    for number, entry in enumerate(fields[section])
                ]
        if today:
            fields["counted"] = facts(index.resumes[resume_id], today)
        lines.append(json.dumps({"resume_id": resume_id} | compact(fields), ensure_ascii=False))
    return "\n".join(lines)


def _screening_schema(resume_ids: list[str]) -> dict:
    """Every candidate is a required key, so the model cannot leave anyone out."""
    finding = {
        "type": "object",
        "properties": {"finding": {"type": "string"}, "matches": {"type": "boolean"}},
        "required": ["finding", "matches"],
        "additionalProperties": False,
    }
    return {
        "type": "object",
        "properties": {resume_id: finding for resume_id in resume_ids},
        "required": resume_ids,
        "additionalProperties": False,
    }


def _position(chunk: Chunk) -> tuple[str, int, int]:
    return chunk.resume_id, chunk.page, int(chunk.chunk_id.rsplit(":", 1)[1])


def _names(index: Index) -> dict[str, str | None]:
    return {resume_id: resume.name for resume_id, resume in index.resumes.items()}


# Answering


def _reply(
    question: str,
    plan: QuestionPlan,
    index: Index,
    llm: Meter,
    cfg: PipelineConfig,
    jd: str | None,
    today: str,
) -> tuple[_Reply, _Evidence]:
    """Ask once, and once more when no quote is real or when the wrong person was searched."""
    # Without a planning model nobody knows which questions are about the job, so all of them get it
    about_job = plan.kind == "jd" or cfg.planning != "llm"
    jd = (jd or prompts.NO_JOB_DESCRIPTION) if about_job else None
    evidence = _gather(question, plan, index, llm, cfg, jd, today)
    reply = _ask_model(question, plan, evidence, index, llm, cfg, jd, today)
    if reply.answerable and _verified(reply, evidence, index):
        return reply, evidence
    guessed = bool(plan.resume_ids) and not plan.certain and plan.kind != "multi"
    if not reply.answerable and not guessed:
        return reply, evidence
    if guessed:
        evidence = _gather(question, replace(plan, resume_ids=[]), index, llm, cfg, jd, today)
    rejected = [item.quote for item in reply.citations] if reply.answerable else None
    return _ask_model(question, plan, evidence, index, llm, cfg, jd, today, rejected), evidence


def _ask_model(
    question: str,
    plan: QuestionPlan,
    evidence: _Evidence,
    index: Index,
    llm: Meter,
    cfg: PipelineConfig,
    jd: str | None,
    today: str,
    rejected: list[str] | None = None,
) -> _Reply:
    findings = evidence.findings
    user = prompts.answer_user(
        question,
        evidence.passages,
        _names(index),
        today,
        plan.language,
        about=evidence.about,
        profiles=evidence.profiles,
        findings=findings and {i: (item.matches, item.finding) for i, item in findings.items()},
        jd=jd,
        rejected=rejected,
        selected=_selection_text(plan, evidence.selection, index) if evidence.selection else "",
    )
    schema = ENTRY_ANSWER_SCHEMA if cfg.citing == "entries" else ANSWER_SCHEMA
    result = llm.complete("text", prompts.answer_system(cfg.citing), user, schema=schema)
    return _Reply.model_validate(result.data)


def _selection_text(plan: QuestionPlan, selection: Selection, index: Index) -> str:
    names = _names(index)

    def people(resume_ids: list[str]) -> str:
        listed = ", ".join(f"{i} ({names[i] or 'unknown'})" for i in resume_ids) or "nobody"
        return f"({len(resume_ids)}): {listed}"

    return prompts.SELECTION.format(
        total=len(index.resumes),
        conditions=describe(plan.conditions),
        meet=people(selection.meet),
        mention=people(selection.mention),
        unknown=people(selection.unknown),
    )


def _verified(reply: _Reply, evidence: _Evidence, index: Index) -> list[dict]:
    """The quotes that are printed in the resume, each with the page found by code."""
    read = {(chunk.resume_id, chunk.page) for chunk in evidence.passages}
    citations = []
    for item in reply.citations:
        resume = index.resumes.get(item.resume_id)
        if resume is None:
            continue
        page, line = _entry_line(item.entry, resume) if item.entry else (None, "")
        # The same words may be printed twice; prefer the page the model has read or pointed to
        pages = sorted(
            resume.source.pages,
            key=lambda p: (p.page != page, (item.resume_id, p.page) not in read),
        )
        found = [(part, find_quote(part, pages)) for part in _quote_parts(item.quote, pages)]
        if line and not any(match for _, match in found):  # such as 2023-05 for "May 2023"
            found = [(line, find_quote(line, pages))]
        for part, match in found:
            if match is None:
                log.debug("quote not found in %s: %s", item.resume_id, part)
                continue
            citation = {"resume_id": item.resume_id, "page": match.page, "quote": part}
            if citation not in citations:
                citations.append(citation)
    return citations


def _entry_line(entry: str, resume: Resume) -> tuple[int | None, str]:
    """The page and the printed lines of an entry of the record."""
    if entry == "name":
        return None, resume.name or ""
    page, line = entry_lines(resume).get(entry, (None, ""))
    return page, "" if entry == "skills" else line  # one skill does not prove another


def _quote_parts(quote: str, pages: list[PageText]) -> list[str]:
    """The quote itself or, when it is not printed like that, the pieces the model put together:
    places joined by "..." or a line break, or a line of JSON with its keys."""
    quote = quote.strip()
    if find_quote(quote, pages):
        return [quote]
    values = _JSON_VALUE.findall(quote) or [quote]
    pieces = [piece.strip(' "“”') for value in values for piece in _GAP.split(value)]
    return [piece for piece in pieces if piece]


def question_language(question: str) -> Literal["en", "vi"]:
    """Decided by the question's own words. Names are skipped: they have accents in English too."""
    words = re.findall(r"\w+", question)
    if not any(word[0].islower() for word in words):
        words = [word.lower() for word in words]
    own = [
        word
        for n, word in enumerate(words)
        if (n == 0 or not word[0].isupper()) and not (len(word) > 1 and word.isupper())
    ]
    vietnamese = sum(
        bool(_VIETNAMESE.search(w)) or fold(w) in _VIETNAMESE_WORDS.split() for w in own
    )
    english = sum(word.lower() in _ENGLISH_WORDS.split() for word in own)
    return "vi" if vietnamese > english else "en"

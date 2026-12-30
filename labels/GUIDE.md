# Labeling guide

Labels record **what is printed on the resume**, nothing else.

## Fields (`ie_gold.json`)

- Copy the original wording and language. Do not translate, correct or complete it.
- Missing single values are `null`; missing lists are `[]`.
- Dates are `YYYY-MM`, or `YYYY` when only a year is printed.
- A job that is still held has `is_current: true` and `end_date: null`.
- `phone` keeps the printed format. Scoring ignores spaces, dots and brackets.
- `skills` has one entry per listed skill, without its group heading or level. Spoken languages
  count only if the resume lists them under skills.
- A line such as `Payroll, benefits` is two skills. A heading that is itself a tool
  (`Excel: PivotTable, XLOOKUP`) also counts as a skill.
- Student clubs and volunteering in their own section are not `experience`.
- A named language test with a score (`IELTS 6.5`, `TOEIC 750`) is a certification wherever it is
  printed. A level without a named test (`English (C1)`, `Japanese: N4`) is not.
- `description` is the text or bullets of the entry, one bullet per line.
- `role` and `issuer` are filled only when the resume states them.
- `gpa` is copied as printed, including the scale (`3.12/4.0`) or a grade such as `Khá`.
  When both are printed, use the number.

## Questions (`qa_gold.jsonl`)

- `sources` lists every resume page needed to support the expected answer.
- A question is **unanswerable** when no resume contains the information. This includes "which
  candidate has X" when nobody has X, and questions built on a false premise.
- A candidate may be named without accents, as people type them.

- When the resumes hold only part of the information, the question is answerable and the answer says
  what is missing (one of two candidates gives no GPA).
- `jd` questions are answered against `job_description.md`. If it changes, check them again.

Each split has 40 questions, `d01` to `d40` and `t01` to `t40`: 7 `single`, 15 `multi`, 8 `compare`,
6 `jd` and 4 `unanswerable`. Scores are reported by type. The two splits ask the same kinds of
question about different people. The test questions were written from the resumes and labels before
the system ran on any test resume. Most of the dev questions `d30` to `d40` were used while the
answering step was being fixed, so dev scores on them are optimistic.

## Process

1. A script drafts labels from the data used to render each generated resume, or converts the
   labels of the public dataset.
2. The author opens every file in `data/resumes/` and corrects the draft. Corrections are committed
   separately.
3. `uv run python -m tools.check_labels` lists label values that do not appear in the resume text.
4. Labels are frozen when `test_locked` in `splits.json` becomes `true`.

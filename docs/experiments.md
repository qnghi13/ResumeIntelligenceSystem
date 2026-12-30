# Task 2 experiments on dev

The weakest part of the baseline is questions about all candidates: 3 of 15 are answered correctly,
because five search results do not cover everyone (see `error-analysis.md`). Each variant changes one
setting of the baseline. All four were measured in the same `eval --fresh` run and share its extracted
records, so a difference comes from the changed setting or from the models' own variation.

| Variant | Change |
|---|---|
| `table` | Questions about several people also get the extracted fields of every candidate, in one table |
| `section_chunks` | One chunk per entry of the extracted record, with the original text, instead of 200 words |
| `groups` | The model first screens the extracted fields of all candidates, four at a time; the answer is written from the search results, the findings and the fields of those who match |

In `table` and `groups`, a question with exactly one full name gets only the search results.

## Before and after

40 questions, from `metrics.json`. An earlier run is in brackets.

| | baseline | table | section_chunks | groups |
|---|---|---|---|---|
| Correct | 24 (23) | 28 (30) | 20 | **34 (34)** |
| Partly correct | 12 (13) | 11 (10) | 11 | 6 (5) |
| Incorrect | 4 (4) | 1 (0) | 9 | 0 (1) |
| Correct, `multi` (n = 15) | 3 (3) | 7 (8) | 3 | **11 (12)** |
| Correct, `jd` (n = 6) | 3 (2) | 3 (4) | 3 | 5 (4) |
| Correct, `compare` (n = 8) | 7 (7) | 7 (7) | 3 | 7 (7) |
| Better / worse than baseline | – | 6 / 1 (8 / 0) | 3 / 7 | 12 / 0 (13 / 0) |
| Recall@3 | 0.713 | 0.713 | 0.708 | 0.713 |
| MRR | 0.822 | 0.822 | 0.854 | 0.822 |
| Citation accuracy | 0.909 | 0.957 | 0.983 | 0.943 |
| Share of labeled sources cited | 0.678 | 0.826 | 0.637 | 0.944 |
| False refusals (n = 36) | 2 | 2 | 7 | 0 |
| USD per question | 0.0007 | 0.0015 | 0.0004 | 0.0021 |
| Seconds per question, mean / max | 0.9 / 1.9 | 1.3 / 2.7 | 0.7 / 3.9 | 2.1 / 4.8 |

`section_chunks` has no earlier value: some of its chunks began at the wrong line in that run (18
correct). The cuts were fixed before this run. "Better" and "worse" count changes between incorrect,
partly correct and correct.

Single verdicts move between runs: 1 for the baseline, 6 for `table`, 3 for `groups`. `groups` beats
`table` by 4 and by 6 questions.

## Why

- **`table` helps.** The model sees everyone, so it no longer depends on the search for questions such
  as "who graduated before 2015?" (d39). But it overlooks people in a table of 20,000 characters: in
  both runs it missed someone in d30, d34, d35 and d38 although the table lists them.
- **`groups` helps most.** Each call reads four people and must return a finding for every one of them,
  so nobody can be skipped silently. d34, d35 and d38 are correct in both runs. It costs three times
  as much per question as the baseline and takes about a second longer.
- **`section_chunks` hurts.** Its chunks are short, so five of them hold much less text (829 against
  2,957 characters on average, before the fix). Every chunk also starts with the candidate's name; in a
  comparison, all five can come from one person (d12, d14, d25). Five results were kept so that only
  one setting changed. A larger number might help, but was not tested.

## What `groups` still gets wrong

| Question | Problem |
|---|---|
| d24 | Leaves out that both degrees are in the same field and year |
| d28 | All four points are given; the judge says partly correct |
| d30 | Missed one of three people with a TOEIC score, in one run of two |
| d32 | Names cv_05 as not working, although its record has a current job |
| d37 | Gives the right name without the three companies; the judge says partly correct |
| d40 | Adds cv_09, whose grade was lost in extraction, and once cv_12 |

## Limits

- Dev was used to find the weakness and to compare the variants, so these numbers are optimistic. The
  locked test set gives the final ones.
- `groups` reads everyone's fields for each question about several people, so its cost and time grow
  with the number of resumes. It suits dozens of resumes, not thousands.

# Task 2 experiments on dev

The weakest part of the baseline is questions about all candidates: 3 of 15 are answered correctly,
because five search results do not cover everyone (see `error-analysis.md`). The first
three variants change one setting of the baseline each. `metadata_filter` is a different way to answer
and changes several. All five were measured in the same `eval --fresh` run and share its extracted
records, so a difference comes from the changed settings or from the models' own variation.

| Variant | Change |
|---|---|
| `table` | Questions about several people also get the extracted fields of every candidate, in one table |
| `section_chunks` | One chunk per entry of the extracted record, with the original text, instead of 200 words |
| `groups` | The model first screens the extracted fields of all candidates, four at a time; the answer is written from the search results, the findings and the fields of those who match |
| `metadata_filter` | The model turns the question into conditions on the extracted fields; code selects at most ten people; the answer is written from their fields and the job description, without original text |

In `table` and `groups`, a question with exactly one full name gets only the search results.

## Before and after

40 questions, from the latest run in `metrics.json`. The first row also gives the two earlier runs.

| | baseline | table | section_chunks | groups | metadata_filter |
|---|---|---|---|---|---|
| Correct, runs 1 / 2 / 3 | 23 / 24 / 23 | 30 / 28 / 28 | – / 20 / 19 | **34 / 34 / 35** | – / – / 32 |
| Partly correct | 12 | 11 | 12 | 5 | 4 |
| Incorrect | 5 | 1 | 9 | 0 | 4 |
| Correct, `single` (n = 7) | 7 | 7 | 7 | 7 | 6 |
| Correct, `multi` (n = 15) | 3 | 7 | 3 | **12** | **12** |
| Correct, `compare` (n = 8) | 6 | 7 | 3 | 7 | 5 |
| Correct, `jd` (n = 6) | 3 | 3 | 2 | 5 | 5 |
| Correct, `unanswerable` (n = 4) | 4 | 4 | 4 | 4 | 4 |
| Better / worse than baseline | – | 8 / 1 | 3 / 7 | 14 / 0 | 13 / 4 |
| Recall@3 | 0.713 | 0.713 | 0.708 | 0.713 | 0.838 |
| MRR | 0.822 | 0.822 | 0.854 | 0.822 | 0.965 |
| Citation accuracy | 0.917 | 0.968 | 0.982 | 0.952 | 0.970 |
| Share of labeled sources cited | 0.701 | 0.839 | 0.600 | 0.925 | 0.835 |
| False refusals (n = 36) | 2 | 2 | 8 | 0 | 4 |
| USD per question | 0.0007 | 0.0015 | 0.0005 | 0.0022 | 0.0013 |
| Seconds per question, mean / max | 1.0 / 2.1 | 1.6 / 6.8 | 0.8 / 1.8 | 2.9 / 10.2 | 14.0 / 69.3 |

`section_chunks` has no value for run 1: some of its chunks began at the wrong line (18 correct). The
cuts were fixed before run 2. `metadata_filter` was added for run 3, so its variation between runs is
not known. "Better" and "worse" count changes between incorrect, partly correct and correct.

Between two runs, 1 verdict moves for the baseline, 4 to 6 for `table` and 1 to 3 for `groups`.
`groups` beats `table` by 4, 6 and 7 questions.

The times include waiting and retrying when the API is busy or the connection fails. The time of
`metadata_filter` is probably inflated by this; it was not investigated.

## Why

- **`table` helps.** The model sees everyone, so it no longer depends on the search for questions such
  as "who graduated before 2015?" (d39). But it overlooks people in a table of 20,000 characters: in
  all three runs it missed someone in d30, d34, d35 and d38 although the table lists them.
- **`groups` helps most.** Each call reads four people and must return a finding for every one of them,
  so nobody can be skipped silently. d34, d35 and d38 are correct in all three runs. It costs three times
  as much per question as the baseline and takes about two seconds longer.
- **`section_chunks` hurts.** Its chunks are short, so five of them hold much less text (829 against
  2,957 characters on average, before the fix). Every chunk also starts with the candidate's name; in a
  comparison, all five can come from one person (d12, d14, d25). Five results were kept so that only
  one setting changed. A larger number might help, but was not tested.

- **`metadata_filter` finds the right people, then loses answers for lack of original text.** It equals
  `groups` on `multi` at 60% of its cost. It is worse than the baseline on four questions:
  - d12, d14, d38: asked again with logging, the model answered all three correctly but quoted dates
    from the fields, such as `2023-05`. The resume prints them differently, so code rejected every
    quote twice and returned a refusal. The prompt forbids quoting dates; the model did it anyway.
  - d05: asks for an expiry date, which the extraction schema does not have.

## What `groups` still gets wrong

| Question | Problem |
|---|---|
| d24 | Leaves out that both degrees are in the same field and year |
| d28 | All four points are given; the judge says partly correct |
| d30 | Missed one of three people with a TOEIC score, in one run of three |
| d32 | Names cv_05 as not working, although its record has a current job |
| d37 | Gives the right name without the three companies; the judge says partly correct |
| d40 | Adds cv_09, whose grade was lost in extraction, and once cv_12 |

## Limits

- Dev was used to find the weakness and to compare the variants, so these numbers are optimistic. The
  locked test set gives the final ones.
- `groups` reads everyone's fields for each question about several people, so its cost and time grow
  with the number of resumes. It suits dozens of resumes, not thousands.
- `metadata_filter` sends at most ten people however many there are, so it is the way to scale. With 12
  resumes on dev, this advantage could not be measured.

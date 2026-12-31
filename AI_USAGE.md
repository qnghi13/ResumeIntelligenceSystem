# AI usage

Claude Code (Claude Opus 5.6) helped with the design, the plan, the code and the tests.
I approved the design and the plan, and reviewed each task before the next one started.

## How it was used

- **Tools:** Claude Code in VS Code, with written project instructions, rules for data and evaluation, and a
  log of decisions. These notes, the tests and the scripts that made the dataset are not part of this
  submission; they are in the git history.
- **Way of working:** one task at a time, a failing test first, then the code. I chose the
  baseline, the experiments and the final version, and graded 20 answers by hand.

## Key prompts

These are the prompts where I asked the AI to analyze options and then made the choice. They are translated
from Vietnamese and shortened.

**From the first baseline to metadata filtering**

1. *"Leave the retrieval experiments aside. From the schema, the data and the assignment alone, propose a
   baseline: indexing, retrieval, generation. Give several approaches, with the pros and cons of each."*
   I chose the simplest one first: search for five passages of about 200 words, then one model call.
   Measured on dev, it was weak on questions about all candidates, because five passages rarely cover
   everyone.
2. *"So the five passages hardly matter in this variant? It does well because it reads everybody."*
   This was about a variant that reads all candidates in groups of four. It scored best on dev, but its
   cost grows with every resume added.
3. *"With a few hundred resumes, we would have to narrow them down. If similarity is weak, we can use
   metadata filtering, right? I think it makes sense."* The model now turns a question into conditions on
   the extracted fields, and code selects at most ten people.
4. *"No, metadata filtering will be the baseline for Task 1. Next, analyze its errors and propose new
   experiments."* It scored clearly higher than the first baseline and a little lower than reading
   everybody. I chose it because the amount of text the model reads stays limited.

**From the baseline to the final version**

5. *"Letting the model read whole resumes can come later, as an experiment."* This kept the baseline
   simple. The experiment became `full_text`, the version handed in.
6. *"Should we add a rerank step that keeps five? Ten seems wide."* It was measured and not used: it gained
   almost nothing on dev and sometimes removed a person the answer needed.
7. *"`cite_entries` does not look like an experiment to me, more like a repair. What do you think?"* It was
   replaced in the report by the comparison of the vision model with OCR.

## Where the AI was wrong

The mistakes I pointed out that had the largest effect:

| What was wrong | What I said | What changed |
|---|---|---|
| It improved the answering step before any baseline was measured. | I need numbers first, then improvements. | The simple version was measured first, and each improvement became a separate variant. |
| Its planned baseline sent the extracted data of every candidate to the model, so the search had almost no purpose. | How is this different from just giving it all the JSON? | The table was removed from the baseline. |
| It planned to commit recorded model answers so that `eval` would repeat the report exactly. | That is storing the results, not reproducing them. | `eval` calls the models with the key of whoever runs it. |
| It planned to add resumes after measuring the baseline. | Would that affect the earlier measurements? | The development set stayed fixed, so results can be compared. |
| Its labeling rule dropped IELTS and TOEIC scores printed under "Languages". | The candidate would lose a certificate. | The rule and six labels were corrected before the system first ran. |

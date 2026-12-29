# AI usage

Claude Code (Claude Opus 5.6) helped with the design, the plan, the code and the tests.
The author approved the design and the plan, and reviews each task before the next one starts.

## Where the AI was wrong

| Date | What was wrong | How it was noticed |
|---|---|---|
| 2026-12-29 | Claimed that pydantic's serialization mode marks every field as required. The generated schema accepted resumes without `name` or `email`. | A test comparing the schema's `required` list with the assignment's eight keys failed. |
| 2026-12-29 | Planned to add resumes to the evaluation set after measuring the baseline, which would have made before/after numbers incomparable. | The author asked whether the second batch would affect earlier measurements. New resumes now go only to the locked test set. |
| 2026-12-29 | The first LLM client left the cost of cut-off answers out of the reported cost, and hid the provider's message on HTTP 400. | Re-reading the code after all tests had passed. Both now have a test. |

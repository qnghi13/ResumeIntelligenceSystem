# Data sources

Every person in the generated and template resumes is fictional. Email addresses use the reserved
domain `example.com`. `data/originals/` keeps the clean version of each resume before scanning.

| Resumes | Source | License |
|---|---|---|
| cv_02, 05, 09, 10, 12, 13, 18, 19, 22 | Our own designs in `tools/templates/html/`, content in `data/personas/` | This repository |
| cv_04, 07, 17, 20, 24 | [sukhrobnurali/resume-parsing-vision](https://huggingface.co/datasets/sukhrobnurali/resume-parsing-vision), validation split: r00816, r00503, r00472, r00520, r00201 | CC BY 4.0 |
| cv_01 | [jakegut/resume](https://github.com/jakegut/resume) at `3e64a93` | MIT |
| cv_06 | [TwentySecondsCurriculumVitae-LaTex](https://github.com/spagnuolocarmine/TwentySecondsCurriculumVitae-LaTex) at `f7815bd` | MIT |
| cv_11 | [billryan/resume](https://github.com/billryan/resume) at `eadc395` | MIT |
| cv_14 | [deedy/Deedy-Resume](https://github.com/deedy/Deedy-Resume) at `6d06ba7` | Apache 2.0 |
| cv_15 | [jankapunkt/latexcv](https://github.com/jankapunkt/latexcv) at `c4284b2`, `sidebar` | MIT |
| cv_23 | [posquit0/Awesome-CV](https://github.com/posquit0/Awesome-CV) at `6701180` | LPPL 1.3c |
| cv_03, 21 | Designed by the author in Word, fictional content | This repository |
| cv_08, 16 | Real resumes, contact details replaced; a GitHub link was erased from the cv_16 scan | Used with permission |

Changes made to the public dataset: labels were converted to our schema, and cv_04 and cv_17 were
turned into simulated scans. The template resumes contain our own fictional content; small changes
to fonts and compiler settings are listed in `tools/make_resumes.py`.

Scans and photos: cv_04, 05, 17, 18 are simulated scans and cv_09 is a simulated photo
(`tools/degrade.py`). cv_06, 08, 11, 16, 21 are printed and photographed by hand.

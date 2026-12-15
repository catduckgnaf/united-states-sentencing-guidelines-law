# United States Sentencing Guidelines (law corpus)

Part of [lexifina/global-law](https://github.com/lexifina/global-law), one git history for every country's law: global-law reads this repository at `united-states/federal/sentencing-guidelines/`. It is a repository of its own for now and will be merged into another federal repository later. Contributed by [catduckgnaf](https://github.com/catduckgnaf/united-states-sentencing-guidelines-law) (global-law issue #46).

The U.S. Sentencing Guidelines Manual, one Markdown file per guideline section, in the layout that
[lexifina/global-law](https://github.com/lexifina/global-law) reads as a corpus. Cite a guideline as `USSG §2D1.1`.

Publisher: U.S. Sentencing Commission, <https://www.ussc.gov/guidelines/2026-guidelines-manual>.
This repository is a copy of the Commission's published text, built by `build.py`. It is not the official manual: check the
Commission's edition before relying on a citation.

## What is here

- `chapter-N/part-x/<section>.md`: Chapters One to Eight, one file per guideline section (for example `chapter-2/part-d/2D1.1.md`).
  Each file separates the guideline text (`## Guideline`), the commentary and application notes (`## Commentary`), the background,
  the Commission's historical note, and the amendment history it prints for each provision.
- `chapter-N/part-x/introductory-commentary.md`: a part's introductory commentary where the page has one.
- `appendix-a/statutory-index.md`: Appendix A, the statutory index (statute to guideline sections), with its historical notes.
- `corpus.json`: how global-law describes and cites this corpus.

Edition: 2026 Guidelines Manual, amendments effective 2026-11-01. Current text only. Not included: Appendix B, Appendix C
(amendments), Appendices D to G. The Sentencing Table of §5A1.1(c) is a Markdown table read from the Commission's Chapter Five PDF (the annotated page shows it as a picture); its zones are not shaded.
Sections 7A1.1 to 7A1.4 are deleted.

Tables in the text (the loss table of §2B1.1, the career offender tables of §4B1.1 and the others) keep one row per
line with ` | ` between cells. The source link of each file is in its commit's `Source:` trailer, not in the text, so a
new edition changes only the words the Commission changed.

## Citation form

`USSG §2D1.1`, a policy statement `USSG §5K2.0, p.s.`, commentary `USSG §2D1.1, comment. (n.1)`, an amendment `USSG App. C, amend. 123`.

## Licence

The Commission's manual is a work of the U.S. Government and is public. The builder in this repository is MIT licensed
(see LICENSE).

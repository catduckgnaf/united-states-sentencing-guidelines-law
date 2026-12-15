# How this repository was made

`build.py` (standard library only; `pdftotext` from poppler for Appendix A):

    python3 build.py --edition 2026 --effective 2026-11-01 --out ./out --cache ./cache --docs . --builder "Your Name <you@example.org>"

1. It reads `https://www.ussc.gov/robots.txt` and refuses any URL it disallows, then fetches, three seconds apart, the eleven annotated
   chapter pages `https://www.ussc.gov/guidelines/2026-guidelines-manual/annotated-2026-chapter-{1,2-c,2-d,2-e-k,2-l-x,3,4,5,6,7,8}` and
   `https://www.ussc.gov/sites/default/files/pdf/guidelines-manual/2026/APPENDIX_A.pdf`.
2. It reads the page body, turns the Commission's "Historical Note" popups into an amendment history per provision, and writes one file per
   `§` heading. Text is copied as the Commission prints it; no OCR is used.
   A page that is not the manual (a bot check or an error page) stops the build: nothing is written from it, and it is
   never worked around. Appendix A is read with `pdftotext -enc UTF-8 -raw`. The Sentencing Table, which the page shows
   as a picture, is read from `CHAPTER_5.pdf` with `pdftotext -layout`: 43 rows of six ranges, checked to rise along each
   row and down each column, or the build stops.
3. It commits one version per file with git fast-import: author `U.S. Sentencing Commission <publisher@www.ussc.gov.invalid>`,
   dated noon in Washington on the in-force day, committer the person running the build (`--builder`), `In-force:` the day the edition took effect,
   `In-force-basis:` the manual edition, `Source:` the page (with a section anchor) the text was copied from, `Kind: baseline`.
   A last documentation commit adds this file, the README, the builder and `corpus.json`.

To check a file against its source, open the URL in its `Source:` trailer. Check the result with `python tools/check_corpus.py <this repo>`
from a clone of lexifina/global-law.

Appendix A rows come from the PDF text layer. An entry runs from a line opening with `<title> U.S.C.` to the next such line,
once its brackets are closed, so statutes and notes the layout wrapped over several lines are read whole; the index's
historical notes are kept as notes. Lines that fit no row would be kept as printed at the end of the file (none in 2026).

## Changes in the global-law copy (2026-12-15)

The history as contributed was kept, with two changes to identities only: the Commission's commits are authored
`U.S. Sentencing Commission <publisher@www.ussc.gov.invalid>` on the in-force day, and the contributor's address is their
GitHub one (the builder had written an address that GitHub credits to an unrelated account). A correction commit then:
kept table cells apart, cut the site's footer (HelpLine, address) off the last section of each page, added the Sentencing Table of §5A1.1(c) from the Chapter Five PDF (the page shows it as a picture), read Appendix A whole (1,236 rows: 4 entries had been dropped, 6 had run into the next, and one row was made from a fragment; the closing
historical note was split between the last row and the unread lines), and took the `## Source` block out of the text.
The Commission's Chapter Two, Part D page answered with a bot check on 2026-12-15, so its 23 files keep the contributed
text (its table rows run the row number into the first line); the next build refreshes them.

# How this repository was made

`build.py` (standard library only; `pdftotext` from poppler for Appendix A):

    python3 build.py --edition 2026 --effective 2026-11-01 --out ./out --cache ./cache --docs .

1. It reads `https://www.ussc.gov/robots.txt` and refuses any URL it disallows, then fetches, three seconds apart, the eleven annotated
   chapter pages `https://www.ussc.gov/guidelines/2026-guidelines-manual/annotated-2026-chapter-{1,2-c,2-d,2-e-k,2-l-x,3,4,5,6,7,8}` and
   `https://www.ussc.gov/sites/default/files/pdf/guidelines-manual/2026/APPENDIX_A.pdf`.
2. It reads the page body, turns the Commission's "Historical Note" popups into an amendment history per provision, and writes one file per
   `§` heading. Text is copied as the Commission prints it; no OCR is used.
3. It commits one version per file with git fast-import: author `U.S. Sentencing Commission`, `In-force:` the day the edition took effect,
   `In-force-basis:` the manual edition, `Source:` the page (with a section anchor) the text was copied from, `Kind: baseline`.
   A last documentation commit adds this file, the README, the builder and `corpus.json`.

To check a file against its source, open the URL in its `Source:` trailer. Check the result with `python tools/check_corpus.py <this repo>`
from a clone of lexifina/global-law.

Appendix A rows come from the PDF text layer. A few rows the layout split over several lines are joined by rule; lines that fit no row are
kept as printed at the end of `appendix-a/statutory-index.md`.

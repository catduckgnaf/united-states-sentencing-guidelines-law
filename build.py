#!/usr/bin/env python3
"""Build the U.S. Sentencing Guidelines corpus from the Commission's annotated Guidelines Manual (HTML).

  python3 build.py --edition 2026 --effective 2026-11-01 --out ./out [--cache ./cache] [--no-fetch]

Fetches the eleven annotated chapter pages and Appendix A (PDF) from www.ussc.gov at a paced rate (robots.txt is read
first and every URL is checked against it), writes one Markdown file per guideline section, and commits one
version per file with git fast-import (author the Commission, In-force and Source trailers).
Standard library only; Appendix A needs `pdftotext` (poppler) unless the cache already holds appendix-a.txt.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request
import urllib.robotparser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _htmlparse import parse  # noqa: E402

UA = 'Mozilla/5.0 (compatible; united-states-sentencing-guidelines-law builder; +https://github.com/catduckgnaf/united-states-sentencing-guidelines-law)'
BASE = 'https://www.ussc.gov'
PAGES = ['1', '2-c', '2-d', '2-e-k', '2-l-x', '3', '4', '5', '6', '7', '8']  # tails of annotated-<edition>-chapter-<tail>
SECTION = re.compile(r'^§(\d)([A-Z])(\d+\.\d+)\.\s+(.*)$')
HEADING = re.compile(r'^(CHAPTER|PART|SUBPART)\b|^\d+\. [A-Z][A-Z ,–—\'’()/&-]+$')
PUBLISHER = 'U.S. Sentencing Commission'


def fetch(url: str, dest: Path, robots: urllib.robotparser.RobotFileParser, delay: float) -> None:
    if dest.exists() and dest.stat().st_size:
        return
    if not robots.can_fetch('*', url):
        raise SystemExit(f'robots.txt disallows {url}')
    time.sleep(delay)
    req = urllib.request.Request(url, headers={'User-Agent': UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        dest.write_bytes(r.read())


def acquire(edition: str, cache: Path, fetch_ok: bool, delay: float = 3.0) -> dict[str, str]:
    cache.mkdir(parents=True, exist_ok=True)
    urls = {}
    for tail in PAGES:
        urls[f'ch{tail}.html'] = f'{BASE}/guidelines/{edition}-guidelines-manual/annotated-{edition}-chapter-{tail}'
    urls['appendix-a.pdf'] = f'{BASE}/sites/default/files/pdf/guidelines-manual/{edition}/APPENDIX_A.pdf'
    if fetch_ok:
        robots = urllib.robotparser.RobotFileParser()
        robots.set_url(f'{BASE}/robots.txt')
        robots.read()
        for name, url in urls.items():
            fetch(url, cache / name, robots, delay)
    if not (cache / 'appendix-a.txt').exists() and (cache / 'appendix-a.pdf').exists():
        text = subprocess.run(['pdftotext', '-raw', str(cache / 'appendix-a.pdf'), '-'], capture_output=True,
                              encoding='utf-8', check=True).stdout
        (cache / 'appendix-a.txt').write_text(text, encoding='utf-8')
    return urls


def md_notes(notes: list[list[str]]) -> str:
    out = []
    for date, amend in notes:
        d = re.sub(r'\s+', ' ', date).strip()
        a = re.sub(r'\s+', ' ', amend).strip()
        if d or a:
            out.append(f'{d} {a}'.strip())
    return '; '.join(out)


def parse_chapter(path: Path, page_url: str) -> tuple[list[dict], dict[str, list[str]]]:
    """Sections (and part introductions) of one chapter page, in page order."""
    lines, pops = parse(str(path))
    items: list[dict] = []
    cur: dict | None = None
    pending_heads: list[str] = []
    chapter = None
    for kind, v in lines:
        if kind == 'A':
            continue
        if kind == 'P':
            pop = pops[v]
            label = (pop.get('label') or '').strip()
            note = md_notes(pop.get('notes') or [])
            if cur is not None and label and note:
                cur['pops'].append((label, note))
            if cur is not None:
                cur['body'].append(('pop', label))
            continue
        m = SECTION.match(v)
        if m:
            chapter = m.group(1)
            cur = {'type': 'section', 'chapter': m.group(1), 'part': m.group(2).lower(), 'num': m.group(1) + m.group(2) + m.group(3),
                   'title': re.sub(r'\s+', ' ', m.group(4)).strip(), 'body': [], 'pops': [], 'heads': pending_heads,
                   'url': f"{page_url}#{(m.group(1) + m.group(2) + m.group(3)).lower().replace('.', '')}"}
            pending_heads = []
            items.append(cur)
            continue
        if HEADING.match(v):
            pending_heads.append(v)
            pm = re.match(r'PART ([A-Z])\b', v)
            if pm and chapter is None:
                pass
            if pm:
                cur = {'type': 'intro', 'part': pm.group(1).lower(), 'body': [], 'pops': [], 'heads': pending_heads, 'chapter': None}
                pending_heads = []
                items.append(cur)
            elif v.startswith('CHAPTER'):
                cur = None
            continue
        if cur is not None:
            cur['body'].append(('t', v))
    return items


def render_section(it: dict, edition: str, effective: str) -> str:
    out = [f"# §{it['num']}. {it['title']}", '']
    if it['heads']:
        out += ['Part: ' + ' / '.join(it['heads']), '']
    mode = 'guideline'
    out += ['## Guideline', '']
    pops = it['pops']
    for kind, v in it['body']:
        if kind == 'pop':
            continue
        if v == 'Commentary':
            out += ['', '## Commentary', '']
            mode = 'commentary'
            continue
        if re.match(r'^Application Notes?:?$', v):
            out += ['### Application Notes', '']
            continue
        if re.match(r'^Background:', v):
            out += ['### Background', '', v[len('Background:'):].strip(), '']
            continue
        if v.startswith('Historical Note:'):
            out += ['', '## Historical Note', '', v[len('Historical Note:'):].strip(), '']
            continue
        out += [v, '']
    if pops:
        out += ['## Amendment history by provision', '']
        seen = set()
        for label, note in pops:
            if (label, note) in seen:
                continue
            seen.add((label, note))
            out.append(f'- {label}: {note}')
        out.append('')
    out += ['## Source', '', f"U.S. Sentencing Commission, Guidelines Manual ({edition} edition, effective {effective}), annotated: {it['url']}", '']
    return re.sub(r'\n{3,}', '\n\n', '\n'.join(out)).rstrip() + '\n'


def render_intro(it: dict, ch: str, edition: str, effective: str, url: str) -> str:
    out = [f"# Chapter {ch}, Part {it['part'].upper()}: introduction", '']
    if it['heads']:
        out += [' / '.join(it['heads']), '']
    for kind, v in it['body']:
        if kind == 't':
            out += [v, '']
    out += ['## Source', '', f'U.S. Sentencing Commission, Guidelines Manual ({edition} edition, effective {effective}), annotated: {url}', '']
    return '\n'.join(out).rstrip() + '\n'


GL = r'\d[A-Z]\d\.\d+\*?'
ROW = re.compile(r'^(\d+ U\.S\.C\. §§? ?.+?)\s+(' + GL + r'(?:,\s*' + GL + r')*,?)(?:\s+(\(.*))?$')
CONT = re.compile(r'^(' + GL + r'(?:,\s*' + GL + r')*,?|[A-Z][a-z]+ \d+, \d{4}\)|\(.*|[a-z].*)$')


def render_appendix(text: str, edition: str, effective: str, url: str) -> tuple[str, int]:
    """Appendix A rows (statute -> guideline sections), and the lines that did not fit a row, kept as printed."""
    rows, rest = [], []
    started = False
    pending = ''
    for raw in text.splitlines():
        v = raw.strip().replace('\f', '')
        if v == 'INDEX':
            started = True
            continue
        if not started or not v or v.startswith(('APPENDIX A', 'Statute Guideline', 'Guidelines Manual')) or '║' in v:
            continue
        if pending:  # a row the PDF split over two lines: "8 U.S.C. §" then "1375a(d)(5)(B)(i) 2H3.1"
            v, pending = f'{pending} {v}', ''
        m = ROW.match(v)
        if m:
            rows.append([m.group(1), m.group(2), (m.group(3) or '').strip()])
        elif re.search(r'U\.S\.C\. §§?$', v) or re.fullmatch(r'\d+ U\.S\.C\. §§? ?\S+', v):
            pending = v
        elif rows and CONT.match(v):
            rows[-1][1 if re.match(GL, v) else 2] += (' ' + v)  # the guideline list or its note, run on to the next line
        else:
            rest.append(v)
    out = ['# Appendix A: Statutory Index', '',
           'This index specifies the offense guideline section(s) in Chapter Two (Offense Conduct) applicable to the statute of conviction. '
           'If more than one guideline section is referenced for the particular statute, use the guideline most appropriate for the offense '
           'conduct charged in the count of which the defendant was convicted. See USSG §1B1.2 (Applicable Guidelines).', '',
           '| Statute | Guideline |', '| --- | --- |']
    for stat, gl, note in map(tuple, rows):
        out.append(f'| {stat} | {" ".join(gl.split())}{(" " + " ".join(note.split())) if note.strip() else ""} |')
    if rest:
        out += ['', '## Lines of the printed index not read as table rows', '',
                'The following lines of the Commission\'s PDF were not read as a row (continuation lines of a note, or an entry whose '
                'statute and guideline were split by the PDF layout). They are kept as printed.', '']
        out += [f'- {r}' for r in rest]
    out += ['', '## Source', '', f'U.S. Sentencing Commission, Guidelines Manual ({edition} edition, effective {effective}), Appendix A: {url}', '']
    return '\n'.join(out), len(rows)


def fast_import(out: Path, commits: list[dict]) -> None:
    if not (out / '.git').exists():
        subprocess.run(['git', 'init', '-q', '-b', 'main', str(out)], check=True)
    stream = bytearray()
    now = int(time.time())
    for i, c in enumerate(commits):
        msg = c['message'].encode('utf-8')
        stream += b'commit refs/heads/main\n'
        stream += f'mark :{i + 1}\n'.encode()
        stream += f"committer {c['author']} <usfleet@users.noreply.github.com> {now} +0000\n".encode()
        stream += f'data {len(msg)}\n'.encode() + msg + b'\n'
        if i == 0:
            stream += b'deleteall\n'
        else:
            stream += f'from :{i}\n'.encode()
        for path, data in c['files'].items():
            b = data.encode('utf-8')
            stream += f'M 100644 inline {path}\n'.encode() + f'data {len(b)}\n'.encode() + b + b'\n'
        stream += b'\n'
    subprocess.run(['git', '-C', str(out), 'fast-import', '--quiet', '--force'], input=bytes(stream), check=True)
    subprocess.run(['git', '-C', str(out), 'reset', '-q', '--hard', 'main'], check=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument('--edition', default='2026')
    ap.add_argument('--effective', default='2026-11-01')
    ap.add_argument('--out', default='out')
    ap.add_argument('--cache', default='cache')
    ap.add_argument('--no-fetch', action='store_true')
    ap.add_argument('--docs', default='.', help='folder holding README.md, REPRODUCE.md, LICENSE and corpus.json to commit last')
    a = ap.parse_args()
    cache, out = Path(a.cache), Path(a.out)
    urls = acquire(a.edition, cache, not a.no_fetch)
    manual = f'{BASE}/guidelines/{a.edition}-guidelines-manual'
    files: dict[str, tuple[str, str, str]] = {}  # path -> (text, title, source url)
    for tail in PAGES:
        page_url = urls[f'ch{tail}.html']
        items = parse_chapter(cache / f'ch{tail}.html', page_url)
        chapter_of_page = tail.split('-')[0]
        for it in items:
            if it['type'] == 'section':
                p = f"chapter-{it['chapter']}/part-{it['part']}/{it['num']}.md"
                if p in files:
                    raise SystemExit(f'duplicate section {p}')
                files[p] = (render_section(it, a.edition, a.effective), f"USSG §{it['num']}: {it['title']}", it['url'])
            elif any(k == 't' for k, _ in it['body']):
                p = f"chapter-{chapter_of_page}/part-{it['part']}/introductory-commentary.md"
                files[p] = (render_intro(it, chapter_of_page, a.edition, a.effective, page_url), f"USSG Chapter {chapter_of_page}, Part {it['part'].upper()}: introduction", page_url)
    appx_url = urls['appendix-a.pdf']
    text, nrows = render_appendix((cache / 'appendix-a.txt').read_text(encoding='utf-8'), a.edition, a.effective, appx_url)
    files['appendix-a/statutory-index.md'] = (text, 'USSG Appendix A: Statutory Index', appx_url)
    commits = []
    for p, (text, title, url) in sorted(files.items()):
        msg = (f"{title}, {a.edition} edition (in force {a.effective})\n\n{title.split(':', 1)[0]}: {title.split(':', 1)[-1].strip()}\n\n"
               f"Kind: baseline\nIn-force: {a.effective}\nAct: {title.split(':', 1)[0]}\nText-as-of: {a.effective}\n"
               f"In-force-basis: Guidelines Manual {a.edition} edition, amendments effective {a.effective} (Commission's annotated manual)\n"
               f"Source: {url}\nPublisher: {PUBLISHER}\nCorpus-standard: 1\n")
        commits.append({'author': PUBLISHER, 'message': msg, 'files': {p: text}})
    docs = {}
    for name in ('README.md', 'REPRODUCE.md', 'LICENSE', 'corpus.json', 'build.py', '_htmlparse.py'):
        f = Path(a.docs) / name
        if f.exists():
            docs[name] = f.read_text(encoding='utf-8')
    cj = json.loads(docs['corpus.json'])
    n_sec = sum(1 for p in files if re.search(r'/\d[A-Z]\d+\.\d+\.md$', p))
    cj['coverage'] = (f'{len(files)} files dated {a.effective}: {n_sec} guideline sections (Chapters One to Eight), '
                      f'{len(files) - n_sec - 1} part introductions, Appendix A statutory index ({nrows} rows)')
    docs['corpus.json'] = json.dumps(cj, indent=2, ensure_ascii=False) + '\n'
    commits.append({'author': 'catduckgnaf', 'message': 'Documentation: builder, README, REPRODUCE.md and corpus.json\n\nKind: documentation\n', 'files': docs})
    # fast-import commits cannot delete: the first commit starts from an empty tree, later ones add files.
    fast_import(out, commits)
    print(f'{len(files)} files, {n_sec} sections, {nrows} appendix rows, {len(commits)} commits in {out}')


if __name__ == '__main__':
    main()

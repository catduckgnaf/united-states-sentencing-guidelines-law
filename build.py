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
PUBLISHER_EMAIL = 'publisher@www.ussc.gov.invalid'


def noon_eastern(day: str) -> str:
    """git's date for noon in Washington on a day (the in-force day), with its offset."""
    from datetime import datetime
    from zoneinfo import ZoneInfo
    d = datetime.fromisoformat(day + 'T12:00:00').replace(tzinfo=ZoneInfo('America/New_York'))
    s = int(d.utcoffset().total_seconds())
    return f"{int(d.timestamp())} {'+' if s >= 0 else '-'}{abs(s) // 3600:02d}{abs(s) % 3600 // 60:02d}"


def fetch(url: str, dest: Path, robots: urllib.robotparser.RobotFileParser, delay: float) -> None:
    if dest.exists() and dest.stat().st_size:
        return
    if not robots.can_fetch('*', url):
        raise SystemExit(f'robots.txt disallows {url}')
    time.sleep(delay)
    req = urllib.request.Request(url, headers={'User-Agent': UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        body = r.read()
    if url.endswith('.pdf') and not body.startswith(b'%PDF'):
        raise SystemExit(f'{url} did not return a PDF; nothing written')
    if not url.endswith('.pdf') and b'field--name-body' not in body:
        raise SystemExit(f'{url} did not return the manual page (a bot check or an error page?); nothing written. '
                         'Do not try to get past a check: wait and run again, or ask the Commission.')
    dest.write_bytes(body)


def acquire(edition: str, cache: Path, fetch_ok: bool, delay: float = 3.0) -> dict[str, str]:
    cache.mkdir(parents=True, exist_ok=True)
    urls = {}
    for tail in PAGES:
        urls[f'ch{tail}.html'] = f'{BASE}/guidelines/{edition}-guidelines-manual/annotated-{edition}-chapter-{tail}'
    urls['appendix-a.pdf'] = f'{BASE}/sites/default/files/pdf/guidelines-manual/{edition}/APPENDIX_A.pdf'
    urls['chapter-5.pdf'] = f'{BASE}/sites/default/files/pdf/guidelines-manual/{edition}/CHAPTER_5.pdf'  # the Sentencing Table
    if fetch_ok:
        robots = urllib.robotparser.RobotFileParser()
        robots.set_url(f'{BASE}/robots.txt')
        robots.read()
        for name, url in urls.items():
            fetch(url, cache / name, robots, delay)
    if not (cache / 'appendix-a.txt').exists() and (cache / 'appendix-a.pdf').exists():
        text = subprocess.run(['pdftotext', '-enc', 'UTF-8', '-raw', str(cache / 'appendix-a.pdf'), '-'], capture_output=True,
                              encoding='utf-8', check=True).stdout
        (cache / 'appendix-a.txt').write_text(text, encoding='utf-8')
    if not (cache / 'chapter-5.txt').exists() and (cache / 'chapter-5.pdf').exists():
        text = subprocess.run(['pdftotext', '-enc', 'UTF-8', '-layout', str(cache / 'chapter-5.pdf'), '-'], capture_output=True,
                              encoding='utf-8', check=True).stdout
        (cache / 'chapter-5.txt').write_text(text, encoding='utf-8')
    return urls


def sentencing_table(text: str) -> str:
    """The Sentencing Table of §5A1.1(c), which the annotated page shows as a picture, from the chapter's PDF text: its
    43 rows of six ranges, in order (the PDF's offense-level labels are not aligned with its rows, so the rows are
    numbered 1 to 43 here). Checked: 43 rows, level 1 all 0–6, level 43 all life, ranges rising along each row and
    down each column; the build stops if any check fails."""
    i = text.index('SENTENCING TABLE')
    rows = [v for v in (re.findall(r'\d+–(?:\d+|life)|\blife\b', ln) for ln in text[i:].splitlines()[:120]) if len(v) == 6][:43]
    low = lambda c: 10 ** 6 if c == 'life' else int(c.split('–')[0])  # noqa: E731
    if (len(rows) != 43 or rows[0] != ['0–6'] * 6 or rows[42] != ['life'] * 6
            or any(low(r[k]) > low(r[k + 1]) for r in rows for k in range(5))
            or any(low(rows[n][k]) > low(rows[n + 1][k]) for n in range(42) for k in range(6))):
        raise SystemExit('the Sentencing Table in the Chapter Five PDF did not read as 43 rising rows; check it by hand')
    out = ['(c) SENTENCING TABLE (in months of imprisonment)', '',
           '| Offense Level | I (0 or 1) | II (2 or 3) | III (4, 5, 6) | IV (7, 8, 9) | V (10, 11, 12) | VI (13 or more) |',
           '| ---: | --- | --- | --- | --- | --- | --- |']
    out += [f'| {n} | ' + ' | '.join(r) + ' |' for n, r in enumerate(rows, 1)]
    out += ['', 'Zones A to D are shown on the published table by shading; subsection (b) and the Sentencing Options above say '
            'which ranges each zone covers.']
    return '\n'.join(out)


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
        if kind == 'T' and v == 'HelpLine':  # the site's footer (HelpLine, address, email sign-up): the page's text ends here
            break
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
    return re.sub(r'\n{3,}', '\n\n', '\n'.join(out)).rstrip() + '\n'


def render_intro(it: dict, ch: str, edition: str, effective: str, url: str) -> str:
    out = [f"# Chapter {ch}, Part {it['part'].upper()}: introduction", '']
    if it['heads']:
        out += [' / '.join(it['heads']), '']
    for kind, v in it['body']:
        if kind == 't':
            out += [v, '']
    return '\n'.join(out).rstrip() + '\n'


GL = r'\d[A-Z]\d\.\d+\*?'
ROW = re.compile(r'^(\d+ U\.S\.C\.(?: App\.)? §§? ?.+?)\s+(' + GL + r'(?:,\s*' + GL + r')*,?)(?:\s+(\(.*))?$')
START = re.compile(r'^\d+ U\.S\.C\.')


def _join(lines: list[str]) -> str:
    """Lines of the PDF joined, a word hyphenated at a line end ("amend-" + "ments") made whole."""
    out = ''
    for v in lines:
        out = out[:-1] + v if out.endswith('-') and re.match(r'^[a-z]', v) else (out + ' ' + v).strip()
    return out


def parse_appendix(text: str) -> tuple[list[list[str]], list[str], str, str]:
    """(rows [statute, guidelines, note], lines read as no row, the introduction's historical note, the index's).
    An entry runs from a line opening with "<title> U.S.C." to the next such line, once its brackets are closed and
    it reads as a row: the PDF wraps long statutes and notes over several lines."""
    rows, rest, intro_note, note = [], [], [], []
    started, in_note, buf = False, None, []

    def flush():
        if buf:
            cand = _join(buf)
            m = ROW.match(cand)
            if m:
                rows.append([m.group(1), ' '.join(m.group(2).split()), ' '.join((m.group(3) or '').split())])
            else:
                rest.append(cand)
            buf.clear()
    for raw in text.splitlines():
        v = raw.strip().replace('\f', '')
        if not v or v.startswith(('APPENDIX A', 'Statute Guideline', 'Guidelines Manual')) or '║' in v:
            continue
        if v == 'Historical':
            flush()
            in_note = 'end' if started else 'intro'
            continue
        if v == 'Note' and in_note:
            continue
        if v == 'INDEX':
            if not started:
                started, in_note = True, None
            continue
        if in_note:
            (note if in_note == 'end' else intro_note).append(v)
            continue
        if not started:
            continue
        if START.match(v):
            cand = _join(buf)
            if not buf or (ROW.match(cand) and cand.count('(') <= cand.count(')')):
                flush()
        buf.append(v)
    flush()
    return rows, rest, _join(intro_note), _join(note)


def render_appendix(text: str, edition: str, effective: str, url: str) -> tuple[str, int]:
    """Appendix A rows (statute -> guideline sections), its historical notes, and any line that fit no row, as printed."""
    rows, rest, intro_note, note = parse_appendix(text)
    out = ['# Appendix A: Statutory Index', '',
           'This index specifies the offense guideline section(s) in Chapter Two (Offense Conduct) applicable to the statute of conviction. '
           'If more than one guideline section is referenced for the particular statute, use the guideline most appropriate for the offense '
           'conduct charged in the count of which the defendant was convicted. See USSG §1B1.2 (Applicable Guidelines).', '']
    if intro_note:
        out += ['Historical Note: ' + intro_note, '']
    out += ['| Statute | Guideline |', '| --- | --- |']
    for stat, gl, extra in rows:
        out.append(f'| {stat} | {gl}{(" " + extra) if extra else ""} |')
    if note:
        out += ['', '## Historical Note', '', note]
    if rest:
        out += ['', '## Lines of the printed index not read as table rows', '',
                'The following lines of the Commission\'s PDF were not read as a row. They are kept as printed.', '']
        out += [f'- {r}' for r in rest]
    return '\n'.join(out).rstrip() + '\n', len(rows)


def fast_import(out: Path, commits: list[dict]) -> None:
    if not (out / '.git').exists():
        subprocess.run(['git', 'init', '-q', '-b', 'main', str(out)], check=True)
    stream = bytearray()
    now = int(time.time())
    for i, c in enumerate(commits):
        msg = c['message'].encode('utf-8')
        stream += b'commit refs/heads/main\n'
        stream += f'mark :{i + 1}\n'.encode()
        stream += f"author {c['author']} {c.get('date', f'{now} +0000')}\n".encode()
        stream += f"committer {c['committer']} {now} +0000\n".encode()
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
    ap.add_argument('--builder', required=True, help='"Name <email>" of whoever runs the build (the committer)')
    ap.add_argument('--files-only', help='write the files into this folder instead of committing them')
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
    k = 'chapter-5/part-a/5A1.1.md'
    if k in files and (cache / 'chapter-5.txt').exists():
        text, title, url = files[k]
        table = sentencing_table((cache / 'chapter-5.txt').read_text(encoding='utf-8'))
        head, sep, tail = text.partition('\n## Commentary')
        head = re.sub(r'\n\(c\)\n*$', '\n', head.rstrip('\n') + '\n')
        files[k] = (head.rstrip('\n') + '\n\n' + table + '\n' + sep + tail, title, url)
    appx_url = urls['appendix-a.pdf']
    text, nrows = render_appendix((cache / 'appendix-a.txt').read_text(encoding='utf-8'), a.edition, a.effective, appx_url)
    files['appendix-a/statutory-index.md'] = (text, 'USSG Appendix A: Statutory Index', appx_url)
    commits = []
    for p, (text, title, url) in sorted(files.items()):
        msg = (f"{title}, {a.edition} edition (in force {a.effective})\n\n{title.split(':', 1)[0]}: {title.split(':', 1)[-1].strip()}\n\n"
               f"Kind: baseline\nIn-force: {a.effective}\nAct: {title.split(':', 1)[0]}\nText-as-of: {a.effective}\n"
               f"In-force-basis: Guidelines Manual {a.edition} edition, amendments effective {a.effective} (Commission's annotated manual)\n"
               f"Source: {url}\nPublisher: {PUBLISHER}\nCorpus-standard: 1\n")
        commits.append({'author': f'{PUBLISHER} <{PUBLISHER_EMAIL}>', 'date': noon_eastern(a.effective), 'committer': a.builder,
                        'message': msg, 'files': {p: text}})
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
    commits.append({'author': a.builder, 'committer': a.builder, 'message': 'Documentation: builder, README, REPRODUCE.md and corpus.json\n\nKind: documentation\n', 'files': docs})
    if a.files_only:
        for p, (text, _t, _u) in files.items():
            f = Path(a.files_only) / p
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(text.encode('utf-8'))
        print(f'{len(files)} files written to {a.files_only}')
        return
    # fast-import commits cannot delete: the first commit starts from an empty tree, later ones add files.
    fast_import(out, commits)
    print(f'{len(files)} files, {n_sec} sections, {nrows} appendix rows, {len(commits)} commits in {out}')


if __name__ == '__main__':
    main()

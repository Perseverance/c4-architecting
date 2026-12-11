#!/usr/bin/env python3
"""Show the open changes to the architecture documents, as difference pictures.

usage: change-report.py [--dir docs/architecture] [--cards cards.md] [--all] [--passages]
                        [--restructured a.md,b.md] [--title "..."] [--no-check]
                        <baseline> <out.md>

Run it inside the repository. It compares every Markdown document of the directory at the
baseline, the commit that holds the agreed documents, with the working tree, so a proposal that
is only drafted is included. It writes one Markdown file whose pictures are Mermaid, to be read
in any viewer that draws Mermaid.

The report holds only what is still to be decided or built. Its content is the cards file: one
card per open change. A change that is decided, built and agreed in its wording has its card
removed, and the report shrinks; when nothing is open the baseline moves to the new agreed
commit and the report is empty.

A picture is a difference picture: the agreed diagram and the proposed or current one laid over
each other. Green and "[new]" mark what was added. Red and "[removed]" mark what the agreed
version had and this one does not. Amber and "[changed]" mark what is worded differently. The
same differences are listed in words under the picture, and the two diagrams follow, unmarked,
to unfold.

The cards file is Markdown:

    # Waiting for your decision             (a group heading; optional)
    Free text is kept as a paragraph.

    ## A sync gives up after a minute       (one card; the title is the change)
    - State: proposed
    - Before: the app waits for the answer, with no limit.
    - Now: it waits one minute, then keeps the batch for the next sync.
    - Why: a lost answer left the app showing "syncing" for good.
    - Where: Sync service › Flows, note 4
    - Diagram: 03-components-sync.md › Sync one device

  Any "- Key: text" line is shown as written, and a line may wrap. A state that starts with
  "proposed", "open", "pending" or "waiting", that contains "draft", or that is missing, counts
  as waiting for the human's decision. Any other state, such as "decided by you, 12 March; to
  build", is open work that waits for nobody.

  "Diagram" names a document and a heading that holds a diagram ("#2" after the heading picks
  the second one under it). Its difference picture is shown under the card. Give several
  "Diagram" lines for several pictures.

  To show a change that no diagram of the documents shows, sketch it in the card: a paragraph
  "Before:" with a Mermaid block under it, then a paragraph "Now:" with another of the same
  kind. The two are laid over each other like any changed diagram. A single Mermaid block, or
  one with another caption, is kept as it is.

Diagrams that differ from the baseline and that no card names are counted in one closing line of
the report and listed on standard output: each belongs to a settled change, and then the
baseline should move, or to an open one, and then it needs a card. --all shows them all, with a
table of the documents that differ and the new and removed documents. With no card at all, --all
is the default.

--passages adds an appendix: the old and new wording of every sentence and table row that
differs. A document that was reordered is compared sentence by sentence (--restructured forces
that for the documents it names). Status and date lines are left out.

Every marked picture is drawn once with the Mermaid CLI to make sure it draws: mmdc on the PATH,
or npx (Node.js), which fetches it on first use. A difference picture that does not draw is
replaced by the two marked pictures, before and now, and those by the unmarked ones. Without the
CLI, or with --no-check, nothing is checked: draw the report yourself before you hand it over.
Needs Python 3.8 or later and git.
"""
import argparse
import concurrent.futures
import datetime
import difflib
import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap

REPO = ''
TOKEN = re.compile(r'\s+|\w+|[^\w\s]')


def git(*args):
    return subprocess.run(['git', '-C', REPO, *args], capture_output=True, text=True)


# ---- comparing text ----

def tidy(s):
    """A table row without its outer pipes, for reading."""
    s = s.strip()
    if s.startswith('|') and s.endswith('|') and len(s) > 2:
        s = s[1:-1].strip()
    return s


def word_diff(a, b, keep=220):
    """The two texts as one, old words struck through and new words bold; returns (markdown,
    similarity). Changes separated only by a space or one short word are shown as one change,
    and a long unchanged stretch is cut to an ellipsis."""
    ta, tb = TOKEN.findall(a), TOKEN.findall(b)
    sm = difflib.SequenceMatcher(None, ta, tb, autojunk=False)
    ops = []
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        short = op == 'equal' and ops and len(''.join(ta[i1:i2]).strip()) <= 3 and i2 < len(ta)
        ops.append(['bridge' if short else op, i1, i2, j1, j2])
    merged = []
    for op in ops:
        if merged and merged[-1][0] != 'equal' and op[0] != 'equal':
            merged[-1] = ['replace', merged[-1][1], op[2], merged[-1][3], op[4]]
        else:
            merged.append(['equal' if op[0] == 'bridge' else op[0]] + op[1:])
    out = []
    for k, (op, i1, i2, j1, j2) in enumerate(merged):
        x, y = ''.join(ta[i1:i2]), ''.join(tb[j1:j2])
        if op == 'equal':
            if len(x) > keep:
                head, tail = x[:keep // 2].rsplit(' ', 1)[0], x[-keep // 2:].split(' ', 1)[-1]
                x = ('… ' + tail) if k == 0 else (head + ' …') if k == len(merged) - 1 else (head + ' … ' + tail)
            out.append(x)
            continue
        lead = ' ' if (x[:1].isspace() or y[:1].isspace()) else ''
        trail = ' ' if (x[-1:].isspace() or y[-1:].isspace()) else ''
        xs, ys = x.strip(), y.strip()
        out.append(lead + ' '.join(p for p in [f'~~{xs}~~' if xs else '', f'**{ys}**' if ys else ''] if p) + trail)
    return ''.join(out), sm.ratio()


def headings(lines):
    """For each line, the path of headings it sits under."""
    path, out, fence = [], [], False
    for line in lines:
        if line.lstrip().startswith('```'):
            fence = not fence
        m = None if fence else re.match(r'(#+)\s+(.*)', line)
        if m:
            level = len(m.group(1))
            path = [p for p in path if p[0] < level] + [(level, re.sub(r'[`*]', '', m.group(2)))]
        out.append(' › '.join(p[1] for p in path if p[0] > 1) or 'Introduction')
    return out


def skip(line):
    s = line.strip()
    return (not s or s.startswith('- Status:') or s.startswith('- Date:')
            or re.fullmatch(r'\|[\s:|-]+\|', s) is not None)


def pair_up(olds, news, floor):
    """Pair old and new passages by similarity, best pairs first."""
    scored = []
    for i, a in enumerate(olds):
        for j, b in enumerate(news):
            sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
            if sm.quick_ratio() >= floor:
                scored.append((sm.ratio(), i, j))
    scored.sort(reverse=True)
    used_o, used_n, pairs = set(), set(), {}
    for r, i, j in scored:
        if r < floor or i in used_o or j in used_n:
            continue
        used_o.add(i)
        used_n.add(j)
        pairs[j] = i
    return pairs, used_o


def unwrap(text):
    """The document with each wrapped paragraph or list item on one line, so that a paragraph
    that was only wrapped again does not show as changed. Diagrams are left out: they are
    compared as pictures."""
    out, fence, joinable = [], False, False
    for line in text.split('\n'):
        s = line.strip()
        if s.startswith('```'):
            fence, joinable = not fence, False
            continue
        if fence:
            continue
        starts = not s or s.startswith(('#', '|', '>')) or re.match(r'(\d+\.|[-*+])\s', s) is not None
        if joinable and not starts:
            out[-1] = out[-1].rstrip() + ' ' + s
        else:
            out.append(line)
            joinable = bool(s) and not s.startswith(('#', '|'))
    return '\n'.join(out)


def passage(where, kind, old, new):
    """One changed passage as a Markdown list item."""
    def quote(label, text):
        return f'  > {label}{tidy(text)}'
    if old is None:
        return f'- **{where}**, added {kind}:\n{quote("", new)}'
    if new is None:
        return f'- **{where}**, removed {kind}:\n{quote("", old)}'
    markup, ratio = word_diff(tidy(old), tidy(new))
    if ratio < 0.45:
        return f'- **{where}**, rewritten {kind}:\n{quote("was: ", old)}\n  >\n{quote("now: ", new)}'
    return f'- **{where}**, changed {kind}:\n  > {markup}'


def line_doc(old, new):
    """Changed passages of a document that kept its order: line against line."""
    a, b = old.split('\n'), new.split('\n')
    where_a, where_b = headings(a), headings(b)
    kind = lambda line: 'table row' if line.lstrip().startswith('|') else 'text'
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op == 'equal':
            continue
        olds = [(i, a[i]) for i in range(i1, i2) if not skip(a[i])]
        news = [(j, b[j]) for j in range(j1, j2) if not skip(b[j])]
        pairs, used_o = pair_up([x[1] for x in olds], [x[1] for x in news], 0.3)
        for k, (j, text) in enumerate(news):
            out.append(passage(where_b[j], kind(text), olds[pairs[k]][1] if k in pairs else None, text))
        for k, (i, text) in enumerate(olds):
            if k not in used_o:
                out.append(passage(where_a[i], kind(text), text, None))
    return out


def units(text):
    """The sentences, table rows and list items of a document, each with its section."""
    lines = text.split('\n')
    where = headings(lines)
    out = []
    for idx, line in enumerate(lines):
        if skip(line) or line.startswith('#'):
            continue
        s = line.strip()
        if s.startswith('|'):
            out.append((where[idx], 'table row', s))
            continue
        m = re.match(r'(\d+\.|[-*])\s+(.*)', s)
        if m:
            s = m.group(2)
        for sent in re.split(r'(?<=[.!?:])\s+(?=[A-Z`*\[(])', s):
            if len(sent.strip()) > 3:
                out.append((where[idx], 'text', sent.strip()))
    return out


def norm(s):
    return re.sub(r'\s+', ' ', re.sub(r'\[([^\]]*)\]\([^)]*\)', r'\1', s)).strip().lower()


def sentence_doc(old, new):
    """Changed passages of a document that was reordered: every sentence, list item and table
    row that is not word for word in the old version, wherever it now sits."""
    olds, news = units(old), units(new)
    old_set, new_set = {norm(u[2]) for u in olds}, {norm(u[2]) for u in news}
    gone = [u for u in olds if norm(u[2]) not in new_set]
    fresh = [u for u in news if norm(u[2]) not in old_set]
    pairs, used_o = pair_up([u[2] for u in gone], [u[2] for u in fresh], 0.55)
    entries = []
    for k, (where, kind, text) in enumerate(fresh):
        old_text = gone[pairs[k]][2] if k in pairs else None
        last = entries[-1] if entries else None
        if (old_text is None and kind == 'text' and last and last[2] is None
                and last[1] == 'text' and last[0] == where):
            last[3] += ' ' + text  # neighbouring new sentences of one section read as one passage
        else:
            entries.append([where, kind, old_text, text])
    out = [passage(*e) for e in entries]
    out += [passage(where, kind, text, None) for k, (where, kind, text) in enumerate(gone) if k not in used_o]
    return out


def reordered(old, new):
    """True when so few lines kept their place that a line comparison would be unreadable."""
    a = [l for l in old.split('\n') if not skip(l)]
    b = [l for l in new.split('\n') if not skip(l)]
    return bool(a and b) and difflib.SequenceMatcher(None, a, b, autojunk=False).ratio() < 0.5


def title_of(text, name):
    m = re.search(r'^#\s+(.*)$', text, flags=re.M)
    return re.sub(r'[`*]', '', m.group(1)).strip() if m else name


# ---- comparing diagrams ----

STROKE = {'add': '#2e9e4f', 'chg': '#d49a00', 'rem': '#d0453d'}
FILL = {'add': '#d9f5df', 'chg': '#fff0c2', 'rem': '#ffe1e0'}
RECT = {'add': 'rgba(46, 158, 79, 0.25)', 'chg': 'rgba(212, 154, 0, 0.25)', 'rem': 'rgba(208, 69, 61, 0.25)'}
TAG = {'add': '[new]', 'chg': '[changed]', 'rem': '[removed]'}
FLOW_WORDS = {'end', 'direction', 'style', 'linkStyle', 'classDef', 'class', 'click', 'flowchart', 'graph',
              'subgraph'}
ARROW = re.compile(r'<?(?:-{2,}>|-{3,}|-\.+->?|\.+-+>|={2,}>|={3,}|-{2,}[ox]\b)')
SEQ_MSG = re.compile(r'\s*([\w .-]+?)\s*(?:<<)?(--?>>|--?>|--?x|--?\))[+-]?\s*([\w .-]+?)\s*:\s*(.*)$')
SEQ_NOTE = re.compile(r'\s*note\s+(?:over|left of|right of)\s+[^:]+:', re.I)
SEQ_WHO = re.compile(r'\s*(?:participant|actor)\s+(\S+)(?:\s+as\s+(.+))?')
STATE_MOVE = re.compile(r'\s*(\S+)\s*-->\s*([^\s:]+)\s*(?::\s*(.*))?$')
KIND_NAMES = {'flow': 'structure', 'sequence': 'flow', 'state': 'states', 'other': 'diagram'}


def diagram_kind(src):
    for line in src.split('\n'):
        s = line.strip()
        if not s or s.startswith('%%') or s == '---':
            continue
        if s.startswith(('flowchart', 'graph')):
            return 'flow'
        if s.startswith('sequenceDiagram'):
            return 'sequence'
        if s.startswith('stateDiagram'):
            return 'state'
        return 'other'
    return 'other'


def diagrams(text):
    """The Mermaid diagrams of a document, each with the section it sits in."""
    lines = text.split('\n')
    where = headings(lines)
    out, cur, start, seen = [], None, 0, {}
    for i, line in enumerate(lines):
        s = line.strip()
        if cur is None and re.fullmatch(r'```\s*mermaid', s):
            cur, start = [], i
        elif cur is not None and s.startswith('```'):
            w = where[start]
            seen[w] = seen.get(w, 0) + 1
            src = textwrap.dedent('\n'.join(cur)).strip('\n')
            out.append({'where': w, 'n': seen[w], 'src': src, 'kind': diagram_kind(src)})
            cur = None
        elif cur is not None:
            cur.append(line)
    return out


def match_diagrams(olds, news):
    """Pairs of (old, new) diagrams; an unmatched side is None."""
    pairs, left_o, left_n = [], list(olds), []
    for n in news:
        o = next((x for x in left_o if (x['where'], x['n'], x['kind']) == (n['where'], n['n'], n['kind'])), None)
        if o:
            left_o.remove(o)
            pairs.append((o, n))
        else:
            left_n.append(n)
    for n in left_n:  # a diagram whose heading changed: the most similar one of the same kind
        best, score = None, 0.4
        for o in left_o:
            r = difflib.SequenceMatcher(None, o['src'], n['src'], autojunk=False).ratio()
            if o['kind'] == n['kind'] and r >= score:
                best, score = o, r
        if best:
            left_o.remove(best)
        pairs.append((best, n))
    pairs.sort(key=lambda p: news.index(p[1]))
    return pairs + [(o, None) for o in left_o]


def body_lines(src):
    return [(i, l.strip()) for i, l in enumerate(src.split('\n')) if l.strip() and not l.strip().startswith('%%')]


def diagram_diff(old, new, kind):
    """Lines added, removed and changed between two versions of a diagram, as (index, text)."""
    a, b = body_lines(old), body_lines(new)
    gone, fresh = [], []
    if kind == 'sequence':  # in a flow the order is the content
        sm = difflib.SequenceMatcher(None, [x[1] for x in a], [x[1] for x in b], autojunk=False)
        for op, i1, i2, j1, j2 in sm.get_opcodes():
            if op != 'equal':
                gone += a[i1:i2]
                fresh += b[j1:j2]
    else:  # in a structure the order of the lines means nothing
        for src, other, into in ((a, b, gone), (b, a, fresh)):
            count = {}
            for _, t in other:
                count[t] = count.get(t, 0) + 1
            for item in src:
                if count.get(item[1], 0):
                    count[item[1]] -= 1
                else:
                    into.append(item)
    pairs, _ = pair_up([g[1] for g in gone], [f[1] for f in fresh], 0.6)
    # a box or a participant is "changed" only if it is the same one: another ID is another element
    pairs = {j: i for j, i in pairs.items() if element_id(gone[i][1], kind) == element_id(fresh[j][1], kind)}
    changed = [(gone[i], fresh[j]) for j, i in sorted(pairs.items())]
    added = [f for j, f in enumerate(fresh) if j not in pairs]
    removed = [g for i, g in enumerate(gone) if i not in pairs.values()]
    return added, removed, changed


def element_id(line, kind):
    """The ID of the box, group or participant a line declares; None for any other line."""
    if kind == 'sequence':
        m = SEQ_WHO.match(line)
        return m.group(1) if m else None
    if kind == 'flow' and not links_in(line):
        m = re.match(r'\s*(?:subgraph\s+)?([A-Za-z_][\w-]*)', line)
        return m.group(1) if m and (m.group(1) not in FLOW_WORDS or line.split()[0] == 'subgraph') else None
    return None


def strip_labels(line):
    return re.sub(r'\|[^|]*\|', '', re.sub(r'"[^"]*"', '""', line))


def links_in(line):
    s = strip_labels(line).strip()
    if not s or s.startswith('%%') or s.split()[0] in FLOW_WORDS:
        return 0
    return len(ARROW.findall(s))


INLINE_BOX = re.compile(r'([A-Za-z_][\w-]*)(\[\(".*?"\)\]|\(\[".*?"\]\)|\[\[".*?"\]\]|\(\(".*?"\)\)|\[".*?"\]|\(".*?"\)'
                        r'|\{".*?"\}|\[[^\[\]"]+\]|\([^()"]+\)|\{[^{}"]+\})')


def split_boxes(src):
    """A structure diagram with every box declared on its own line, so that a box whose label
    changed is not mistaken for a changed arrow. "a["A"] --> b["B"]" becomes three lines."""
    out, seen = [], set()
    for line in src.split('\n'):
        if not links_in(line):
            m = re.match(r'\s*([A-Za-z_][\w-]*)\s*[\[\(\{]', line)
            if m:
                seen.add(m.group(1))
            out.append(line)
            continue
        indent = re.match(r'\s*', line).group(0)
        for m in INLINE_BOX.finditer(line):
            if m.group(1) not in seen and m.group(1) not in FLOW_WORDS:
                seen.add(m.group(1))
                out.append(indent + m.group(0))
        out.append(INLINE_BOX.sub(lambda m: m.group(1), line))
    return '\n'.join(out)


def drawable(line, kind):
    """Whether a removed line can be put back into the picture without breaking its structure."""
    s = line.strip()
    if kind == 'flow':
        return bool(s) and s.split()[0] not in FLOW_WORDS
    if kind == 'sequence':
        return bool(SEQ_MSG.match(s) or SEQ_NOTE.match(s) or SEQ_WHO.match(s))
    if kind == 'state':
        return bool(STATE_MOVE.match(s))
    return False


def tagged(line, kind, mark):
    """The line with "[new]", "[removed]" or "[changed]" in its label, where it has one."""
    tag = TAG[mark]
    if kind == 'state':  # an arrow between states cannot be coloured, so its label carries the colour
        tag = {'add': '🟩', 'chg': '🟨', 'rem': '🟥'}[mark] + ' ' + tag
    if kind == 'sequence':
        if SEQ_MSG.match(line) or SEQ_NOTE.match(line):
            return re.sub(r':\s*', f': {tag} ', line, count=1)
    elif kind == 'state':
        m = STATE_MOVE.match(line)
        if m:
            return re.sub(r':\s*', f': {tag} ', line, count=1) if m.group(3) is not None else line.rstrip() + f': {tag}'
    elif kind == 'flow' and line.strip() and line.strip().split()[0] not in FLOW_WORDS:
        if links_in(line):
            return re.sub(r'((?:-{2,}|-\.+|={2,})\s*")', lambda m: m.group(1) + tag + ' ', line, count=1)
        return re.sub(r'((?:\[\(|\(\[|\[\[|\(\(|\[|\(|\{)\s*")', lambda m: m.group(1) + tag + ' ', line, count=1)
    return line


def colour_flow(lines, marks):
    fan = any('&' in strip_labels(l) for l in lines)  # "a & b --> c" makes several links: do not count
    link, extra = 0, []
    for i, line in enumerate(lines):
        n = links_in(line)
        col = marks.get(i)
        if col and n and not fan:
            ids = ','.join(str(link + k) for k in range(n))
            extra.append(f'  linkStyle {ids} stroke:{STROKE[col]},stroke-width:3px,color:{STROKE[col]}')
        elif col and not n:
            m = re.match(r'\s*([A-Za-z_][\w-]*)\s*(?:\[|\(|\{|>|$)', line)
            if m and m.group(1) not in FLOW_WORDS:
                extra.append(f'  style {m.group(1)} fill:{FILL[col]},stroke:{STROKE[col]},stroke-width:2px,color:#1a1d21')
        link += n
    return lines + extra


def colour_sequence(lines, marks):
    out, open_col = [], None
    for i, line in enumerate(lines):
        if not line.strip():
            continue
        col = marks.get(i) if (SEQ_MSG.match(line) or SEQ_NOTE.match(line)) else None
        if col != open_col:
            if open_col:
                out.append('  end')
            if col:
                out.append(f'  rect {RECT[col]}')
            open_col = col
        out.append(line)
    return out + (['  end'] if open_col else [])


def states_of(src):
    found = set()
    for line in src.split('\n'):
        m = STATE_MOVE.match(line)
        if m:
            found |= {m.group(1), m.group(2)}
    return {s for s in found if re.fullmatch(r'\w+', s)}


def colour_state(lines, marks, versions):
    """A state only today's diagram has is green, one only the agreed diagram has is red. A
    transition cannot be coloured: its tag says what happened to it."""
    old, new = (states_of(v) for v in versions)
    here = states_of('\n'.join(lines))
    extra = []
    for col, only in (('add', sorted((new - old) & here)), ('rem', sorted((old - new) & here))):
        if only:
            extra += [f'  classDef cr_{col} fill:{FILL[col]},stroke:{STROKE[col]},stroke-width:2px,color:#1a1d21',
                      f'  class {",".join(only)} cr_{col}']
    return lines + extra


def marked(lines, kind, marks, versions):
    """Mermaid source with the marked lines tagged and coloured. `marks` maps a line index to
    'add', 'rem' or 'chg'; `versions` is the agreed and the current source."""
    if not marks or kind == 'other':
        return '\n'.join(lines)
    lines = [tagged(l, kind, marks[i]) if i in marks else l for i, l in enumerate(lines)]
    if kind == 'state':
        return '\n'.join(colour_state(lines, marks, versions))
    return '\n'.join({'flow': colour_flow, 'sequence': colour_sequence}[kind](lines, marks))


def overlay(old, new, kind, added, removed, changed):
    """The two versions as one picture: today's diagram, with what was removed put back where it
    was, and every difference marked."""
    a, b = old.split('\n'), new.split('\n')
    ka, kb = body_lines(old), body_lines(new)
    rem = {i for i, _ in removed}
    marks_new = {i: 'add' for i, _ in added}
    marks_new.update({n[0]: 'chg' for _, n in changed})
    lines, marks = [], {}
    sm = difflib.SequenceMatcher(None, [t for _, t in ka], [t for _, t in kb], autojunk=False)
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op in ('delete', 'replace'):
            for i, _ in ka[i1:i2]:
                if i in rem and drawable(a[i], kind):
                    marks[len(lines)] = 'rem'
                    lines.append(a[i])
        if op != 'delete':
            for j, _ in kb[j1:j2]:
                if j in marks_new:
                    marks[len(lines)] = marks_new[j]
                lines.append(b[j])
    return marked(lines, kind, marks, (old, new))


def plain(s):
    return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', s)).strip()


def names_of(*sources):
    """Display names of the IDs a diagram uses: participant aliases and box labels."""
    names = {}
    for src in sources:
        for line in (src or '').split('\n'):
            m = SEQ_WHO.match(line)
            if m and m.group(2):
                names[m.group(1)] = plain(m.group(2))
                continue
            for m in re.finditer(r'([A-Za-z_][\w-]*)\s*(?:\[\(|\(\[|\[\[|\(\(|\[|\(|\{)\s*"([^"]*)"', line):
                bold = re.search(r'<b>(.*?)</b>', m.group(2))
                names.setdefault(m.group(1), plain(bold.group(1) if bold else re.split(r'<br\s*/?>', m.group(2))[0]))
    return names


def describe(line, kind, names):
    """A diagram line in words: "Receiver → Merger: revisions of one note"."""
    def nm(x):
        x = x.strip()
        return {'[*]': 'start or end'}.get(x, names.get(x, x))
    s = line.strip()
    if kind == 'sequence':
        m = SEQ_MSG.match(s)
        if m:
            return f'{nm(m.group(1))} → {nm(m.group(3))}: {plain(m.group(4))}'
        m = SEQ_WHO.match(s)
        if m:
            return 'participant: ' + plain(m.group(2) or m.group(1))
        m = re.match(r'note\s+(?:over|left of|right of)\s+([^:]+):\s*(.*)', s, re.I)
        if m:
            return f'note at {", ".join(nm(x) for x in m.group(1).split(","))}: {plain(m.group(2))}'
    elif kind == 'state':
        m = STATE_MOVE.match(s)
        if m:
            return f'{nm(m.group(1))} → {nm(m.group(2))}' + (f': {plain(m.group(3))}' if m.group(3) else '')
    elif kind == 'flow':
        node = r'([A-Za-z_][\w-]*)(?:\s*(?:\[.*?\]|\(.*?\)|\{.*?\}))?'
        m = re.match(node + r'\s*<?(?:-{2,}|-\.+|={2,})\s*"(.*?)"\s*(?:-{2,}>|\.+-+>|={2,}>|-{3,}|={3,})\s*' + node + r'\s*$', s)
        if m:
            return f'{nm(m.group(1))} → {nm(m.group(3))}: {plain(m.group(2))}'
        m = re.match(node + r'\s*<?[-.=]+[>ox]?\s*(?:\|([^|]*)\|)?\s*' + node + r'\s*$', s)
        if m and links_in(s):
            return f'{nm(m.group(1))} → {nm(m.group(3))}' + (f': {plain(m.group(2))}' if m.group(2) else '')
        m = re.match(r'subgraph\s+([A-Za-z_][\w-]*)(?:\s*\[\s*"?(.*?)"?\s*\])?', s)
        if m:
            return 'group: ' + plain(m.group(2) or names.get(m.group(1), m.group(1)))
        m = re.match(r'([A-Za-z_][\w-]*)\s*[\[\(\{>]+\s*"?(.*?)"?\s*[\]\)\}]+$', s)
        if m and not links_in(s):
            return 'box: ' + plain(re.sub(r'<br\s*/?>', ': ', m.group(2), count=1))
    return plain(s)


def md(s):
    """Text made safe to stand in Markdown prose."""
    return s.replace('\\', '\\\\').replace('*', '\\*').replace('<', '&lt;').replace('`', '\\`')


def fence(src):
    return '```mermaid\n' + src.strip('\n') + '\n```'


class DiagramChange:
    """One diagram of a document, before and now, with what differs."""

    def __init__(self, doc, old, new):
        self.doc, self.old, self.new = doc, old, new
        d = new or old
        self.where, self.kind, self.n = d['where'], d['kind'], d['n']
        self.words, self.shown_with_card = [], None
        self.overlay = self.before = self.after = None  # marked sources, where there is something to mark
        if not (old and new):
            self.label = 'new diagram' if new else 'removed diagram'
            return
        self.label = 'changed'
        was, now = old['src'], new['src']
        if self.kind == 'flow':
            was, now = split_boxes(was), split_boxes(now)
        added, removed, changed = diagram_diff(was, now, self.kind)
        names = names_of(was, now)
        for head, items in (('Added', [md(describe(t, self.kind, names)) for _, t in added]),
                            ('Removed', [md(describe(t, self.kind, names)) for _, t in removed]),
                            ('Changed', [word_diff(md(describe(o[1], self.kind, names)),
                                                   md(describe(n[1], self.kind, names)))[0] for o, n in changed])):
            if items:
                self.words.append((head, items))
        if self.kind != 'other':
            self.overlay = overlay(was, now, self.kind, added, removed, changed)
            old_marks = {i: 'rem' for i, _ in removed}
            old_marks.update({o[0]: 'chg' for o, _ in changed})
            new_marks = {i: 'add' for i, _ in added}
            new_marks.update({n[0]: 'chg' for _, n in changed})
            self.before = marked(was.split('\n'), self.kind, old_marks, (was, now))
            self.after = marked(now.split('\n'), self.kind, new_marks, (was, now))

    def to_check(self):
        return [s for s in (self.overlay, self.before, self.after) if s]

    def settle(self, draws):
        """Keep the best form that draws: the overlay, else the two marked pictures, else unmarked."""
        if self.overlay and not draws(self.overlay):
            self.overlay = None
            self.before = self.before if self.before and draws(self.before) else None
            self.after = self.after if self.after and draws(self.after) else None

    def markdown(self, level, title=None):
        head = title or (self.where + (f' (diagram {self.n})' if self.n > 1 else ''))
        out = [f'{"#" * level} {head}', f'*{KIND_NAMES[self.kind]}, {self.label}*']
        if not (self.old and self.new):
            out.append(fence((self.new or self.old)['src']))
            return '\n\n'.join(out)
        if self.overlay:
            out.append(fence(self.overlay))
        else:
            note = '' if (self.before or self.after) else ' The differences could not be marked in the pictures.'
            out.append('The two versions could not be drawn as one picture, so they follow one after the other.' + note)
            out += ['**Before**', fence(self.before or self.old['src']), '**Now**', fence(self.after or self.new['src'])]
        for h, items in self.words:
            out.append(f'**{h}**\n\n' + '\n'.join(f'- {i}' for i in items))
        if self.overlay:
            out.append('<details>\n<summary>Before and now, unmarked</summary>\n\n**Before**\n\n'
                       + fence(self.old['src']) + '\n\n**Now**\n\n' + fence(self.new['src']) + '\n\n</details>')
        return '\n\n'.join(out)


def find_mmdc():
    if shutil.which('mmdc'):
        return ['mmdc']
    if shutil.which('npx'):
        return ['npx', '-y', '-p', '@mermaid-js/mermaid-cli', 'mmdc']
    return None


def check_all(sources):
    """Which of the Mermaid sources draw, as a dict; None when there is no Mermaid CLI."""
    cmd = find_mmdc()
    if not cmd:
        return None
    sources = list(dict.fromkeys(sources))
    subprocess.run(cmd + ['--version'], capture_output=True, text=True)  # fetch it once, not in parallel
    with tempfile.TemporaryDirectory() as tmp:
        def one(job):
            k, src = job
            path, svg = os.path.join(tmp, f'{k}.mmd'), os.path.join(tmp, f'{k}.svg')
            with open(path, 'w', encoding='utf-8') as f:
                f.write(src + '\n')
            try:
                r = subprocess.run(cmd + ['-i', path, '-o', svg, '-q'], capture_output=True, text=True, timeout=240)
            except subprocess.TimeoutExpired:
                return False
            return r.returncode == 0 and os.path.isfile(svg) and os.path.getsize(svg) > 0
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            return dict(zip(sources, pool.map(one, enumerate(sources))))


# ---- the cards ----

def waiting(state):
    s = state.lower()
    return not s or s.startswith(('open', 'proposed', 'pending', 'waiting')) or 'draft' in s


def read_cards(text):
    """The cards file as a list of ('heading', text), ('text', text) and ('card', dict)."""
    items, card, para, last, block, lines = [], None, [], None, None, text.split('\n')

    def flush():
        if para:
            if card is not None:
                card['parts'].append(('text', ' '.join(para)))
            else:
                items.append(('text', ' '.join(para)))
            para.clear()

    for line in lines:
        s = line.strip()
        if block is not None:
            if s.startswith('```'):
                (card['parts'] if card is not None else items).append(('mermaid', '\n'.join(block)))
                block = None
            else:
                block.append(line)
        elif re.fullmatch(r'```\s*mermaid', s):
            flush()
            block, last = [], None
        elif s.startswith('## '):
            flush()
            card = {'title': s[3:].strip(), 'fields': [], 'parts': []}
            items.append(('card', card))
            last = None
        elif s.startswith('# '):
            flush()
            card, last = None, None
            items.append(('heading', s[2:].strip()))
        elif card is not None and re.match(r'-\s+[A-Za-z][A-Za-z ,]{0,39}:(\s|$)', s):
            flush()
            key, value = s[1:].split(':', 1)
            card['fields'].append([key.strip(), value.strip()])
            last = card['fields'][-1]
        elif not s:
            flush()
            last = None
        elif re.match(r'[-*]\s', s) and (card is None or last is None):
            flush()  # a list outside the fields keeps its lines
            para.append(s)
            flush()
        elif last is not None:
            last[1] += ' ' + s  # a wrapped field goes on
        else:
            para.append(s)
    flush()
    return items


def sketch_of(card):
    """A card's two sketches, captioned "Before" and "Now", as one difference; else None."""
    parts = card['parts']
    for k in range(len(parts) - 3):
        (t1, c1), (t2, m1), (t3, c2), (t4, m2) = parts[k:k + 4]
        if ((t1, t2, t3, t4) == ('text', 'mermaid', 'text', 'mermaid')
                and c1.lower().startswith('before') and c2.lower().startswith('now')):
            pair = [{'where': card['title'], 'n': 1, 'src': textwrap.dedent(m).strip('\n'),
                     'kind': diagram_kind(m)} for m in (m1, m2)]
            if pair[0]['kind'] == pair[1]['kind']:
                del parts[k:k + 4]
                return DiagramChange('card', pair[0], pair[1])
    return None


def find_diagram(ref, changes, current):
    """The diagram a card's "Diagram" line names: a change, or an unchanged diagram's source."""
    parts = [p.strip() for p in re.split(r'[›>]', ref) if p.strip()]
    if not parts:
        return None
    doc = parts[0] if parts[0].endswith('.md') else parts[0] + '.md'
    want, n = ' › '.join(parts[1:]), 1
    m = re.search(r'#(\d+)\s*$', want)
    if m:
        want, n = want[:m.start()].strip(' ›'), int(m.group(1))
    fits = lambda where: not want or want.lower() in where.lower()
    hits = [c for c in changes if c.doc == doc and fits(c.where)]
    exact = [c for c in hits if c.n == n and c.where.lower().endswith(want.lower())]
    if exact or hits:
        return (exact or hits)[0]
    same = [d for d in current.get(doc, []) if fits(d['where'])]
    exact = [d for d in same if d['n'] == n and d['where'].lower().endswith(want.lower())]
    return (exact or same or [None])[0]


def main():
    global REPO
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
                                 usage='change-report.py [options] <baseline> <out.md>')
    ap.add_argument('baseline', help='the commit, tag or branch that holds the agreed documents')
    ap.add_argument('out', help='the Markdown report to write')
    ap.add_argument('--dir', default='docs/architecture', help='the documents, relative to the repository root')
    ap.add_argument('--cards', help='Markdown file of the changes in how the system works, shown first')
    ap.add_argument('--passages', action='store_true', help='add the old and new wording of every changed passage')
    ap.add_argument('--restructured', default='', help='comma-separated documents to compare sentence by sentence')
    ap.add_argument('--title', help='heading of the report')
    ap.add_argument('--all', action='store_true', help='also show every difference that no card names')
    ap.add_argument('--no-check', action='store_true', help='do not draw the marked pictures to check them')
    args = ap.parse_args()

    top = subprocess.run(['git', 'rev-parse', '--show-toplevel'], capture_output=True, text=True)
    if top.returncode != 0:
        sys.exit('run this inside a git repository')
    REPO = top.stdout.strip()
    if git('rev-parse', '--verify', '--quiet', args.baseline + '^{commit}').returncode != 0:
        sys.exit(f'no such commit: {args.baseline}')
    if args.cards and not os.path.isfile(args.cards):
        sys.exit(f'no such cards file: {args.cards}')
    arch = args.dir.strip('/')
    forced = {n.strip() for n in args.restructured.split(',') if n.strip()}

    listed = git('ls-tree', '--name-only', args.baseline, arch + '/').stdout.split('\n')
    before = {os.path.basename(p) for p in listed if p.endswith('.md')}
    now = {os.path.basename(p) for p in glob.glob(os.path.join(REPO, arch, '*.md'))}
    if not before and not now:
        sys.exit(f'no Markdown documents in {arch}, at {args.baseline} or now')

    changes, current, docs, added_docs, dropped = [], {}, [], [], []
    for name in sorted(before | now):
        new = open(os.path.join(REPO, arch, name), encoding='utf-8').read() if name in now else None
        old = git('show', f'{args.baseline}:{arch}/{name}').stdout if name in before else None
        if new is not None:
            current[name] = diagrams(new)
        if old is None:
            added_docs.append((name, title_of(new, name), len(new.splitlines())))
            continue
        if new is None:
            dropped.append((name, title_of(old, name)))
            continue
        if old == new:
            continue
        mine = [DiagramChange(name, o, n) for o, n in match_diagrams(diagrams(old), current[name])
                if not (o and n) or [t for _, t in body_lines(o['src'])] != [t for _, t in body_lines(n['src'])]]
        old_u, new_u = unwrap(old), unwrap(new)
        by_sentence = name in forced or reordered(old_u, new_u)
        passages = sentence_doc(old_u, new_u) if by_sentence else line_doc(old_u, new_u)
        if mine or passages:
            docs.append({'name': name, 'title': title_of(new, name), 'diagrams': mine, 'passages': passages,
                         'by_sentence': by_sentence})
            changes += mine

    cards = read_cards(open(args.cards, encoding='utf-8').read()) if args.cards else []
    total = sum(1 for kind, _ in cards if kind == 'card')
    show_all = args.all or not total  # with no card to go by, everything that differs is shown
    sketches, named = [], []
    for kind, item in cards:
        if kind == 'card':
            item['sketch'] = sketch_of(item)
            if item['sketch']:
                sketches.append(item['sketch'])
            item['refs'] = [(v, find_diagram(v, changes, current)) for k, v in item['fields']
                            if k.lower() == 'diagram']
            named += [hit for _, hit in item['refs'] if isinstance(hit, DiagramChange) and hit not in named]
    drawn = (changes if show_all else named) + sketches

    # check that the marked pictures draw, and fall back where one does not
    unchecked = True
    if drawn and not args.no_check:
        result = check_all([s for c in drawn for s in c.to_check()])
        if result is None:
            print('no Mermaid CLI (mmdc, or npx to fetch it): the pictures were not checked', file=sys.stderr)
        else:
            unchecked = False
            for c in drawn:
                c.settle(lambda s: result.get(s, False))
            lost = sum(1 for c in drawn if c.old and c.new and c.kind != 'other' and not c.overlay)
            if lost:
                print(f'{lost} difference pictures did not draw; before and now are shown instead', file=sys.stderr)

    base_line = git('log', '-1', '--format=%h, %ad', '--date=format:%-d %B %Y', args.baseline).stdout.strip()
    head = git('log', '-1', '--format=%h').stdout.strip()
    dirty = bool(git('status', '--porcelain', '--', arch).stdout.strip())
    today = datetime.date.today().strftime('%-d %B %Y')
    out = [f'# {args.title or "Architecture: open changes"}',
           f'Agreed version: commit `{base_line}`. Compared with: the working tree on {today}, at commit `{head}`'
           f'{" with uncommitted changes" if dirty else ""}. This report holds only what is still to be decided '
           'or built: a change leaves it once it is decided, built and its wording agreed.']

    open_cards = 0
    if drawn:
        out.append('**How to read a picture.** Each one is the agreed diagram and the proposed or current one laid '
                   'over each other. Green, tagged `[new]`: added. Red, tagged `[removed]`: in the agreed version, '
                   'gone now. Amber, tagged `[changed]`: worded differently. Under each picture the same '
                   'differences are listed in words, and the two diagrams follow unmarked, to unfold.')
    if not (docs or added_docs or dropped or total):
        out.append('**Nothing is open.** The documents are word for word the agreed version, apart from status '
                   'and date lines.')

    if cards:
        k = 0
        body = []
        for kind, item in cards:
            if kind == 'heading':
                body.append(f'## {item}')
            elif kind == 'text':
                body.append(item)
            elif kind == 'mermaid':
                body.append(fence(item))
            else:
                k += 1
                fields = {f[0].lower(): f[1] for f in item['fields']}
                state = fields.get('state', '')
                open_cards += waiting(state)
                body.append(f'### {k}. {item["title"]}')
                lines = [f'**State:** {state or "open"}']
                lines += [f'**{key}:** {value}' for key, value in item['fields']
                          if key.lower() not in ('state', 'diagram', 'where')]
                if 'where' in fields:
                    lines.append(f'*Where: {fields["where"]}*')
                body.append('  \n'.join(lines))
                if item['sketch']:
                    body.append(item['sketch'].markdown(4, 'How it works, before and now'))
                for kind2, part in item['parts']:
                    body.append(fence(part) if kind2 == 'mermaid' else part)
                for ref, hit in item['refs']:
                    if isinstance(hit, DiagramChange):
                        if hit.shown_with_card is None:
                            hit.shown_with_card = k
                            body.append(hit.markdown(4, f'{hit.doc} › {hit.where}'))
                        else:
                            body.append(f'*Picture: see card {hit.shown_with_card}, {hit.doc} › {hit.where}.*')
                    elif hit:
                        doc = ref.split('›')[0].strip()
                        is_new = (doc if doc.endswith('.md') else doc + '.md') in {n for n, _, _ in added_docs}
                        note = 'from a new document: nothing to compare with' if is_new else 'unchanged since the agreed version'
                        body.append(f'#### {ref}\n\n*{note}*\n\n' + fence(hit['src']))
                    else:
                        print(f'card {k}: no diagram found for "{ref}"', file=sys.stderr)
                        body.append(f'*No diagram found for "{ref}".*')
        if total:
            if not any(kind == 'heading' for kind, _ in cards):
                out.append('## Open changes')
            out.append(f'{total} open change{"" if total == 1 else "s"}, {open_cards} waiting for your decision.')
        out += body

    loose = [c for c in changes if c.shown_with_card is None]
    if show_all:
        with_pictures = [d for d in docs if any(c.shown_with_card is None for c in d['diagrams'])]
        if with_pictures:
            out.append('## Diagrams that differ' + (', not shown with a card' if total else ''))
            for d in with_pictures:
                out.append(f'### {d["title"]} (`{d["name"]}`)')
                out += [c.markdown(4) for c in d['diagrams'] if c.shown_with_card is None]
        if docs or added_docs or dropped:
            out.append('## Documents')
        if docs:
            rows = ['| Document | File | Diagrams that differ | Passages that differ |', '| --- | --- | --- | --- |']
            rows += [f'| {d["title"]} | `{d["name"]}` | {len(d["diagrams"]) or "—"} | {len(d["passages"]) or "—"}'
                     f'{" (reordered)" if d["by_sentence"] and d["passages"] else ""} |' for d in docs]
            out.append('\n'.join(rows))
        if added_docs:
            out.append('### New documents\n\nNot in the agreed version, so there is nothing to compare: read them '
                       'whole. Each is shown with its first diagram.')
            for name, title, n in added_docs:
                out.append(f'#### {title} (`{name}`, {n} lines)')
                if current.get(name):
                    out.append(fence(current[name][0]['src']))
        if dropped:
            out.append('### Removed documents\n\n' + '\n'.join(f'- {t} (`{n}`)' for n, t in dropped))
    elif loose or added_docs or dropped:
        def count(n, word):
            return f'{n} {word}{"" if n == 1 else "s"}'
        parts = [count(len(loose), 'diagram') + f' in {count(len({c.doc for c in loose}), "document")}'] if loose else []
        parts += [count(len(added_docs), 'new document')] if added_docs else []
        parts += [count(len(dropped), 'removed document')] if dropped else []
        out.append('## Also different from the agreed commit\n\n' + ', '.join(parts) + '. None of it is part of an '
                   'open change above, so it is not shown. It stops being counted when the agreed commit moves '
                   'forward.')

    if args.passages and any(d['passages'] for d in docs):
        out.append('## Appendix: the wording of every passage that differs\n\n~~Struck through~~ is the agreed '
                   'wording that went, **bold** is what came. Status and date lines are left out.')
        for d in docs:
            if d['passages']:
                note = ('\n\nThis document was reordered, so listed is every sentence, list item and table row that '
                        'is not word for word in the agreed version, wherever it now sits.') if d['by_sentence'] else ''
                out.append(f'### {d["title"]} (`{d["name"]}`){note}')
                out.append('\n'.join(d['passages']))

    folder = os.path.dirname(os.path.abspath(args.out))
    os.makedirs(folder, exist_ok=True)
    with open(args.out, 'w', encoding='utf-8') as f:
        f.write('\n\n'.join(out) + '\n')

    for d in docs:
        print(f'{d["name"]}: {len(d["diagrams"])} diagrams, {len(d["passages"])} passages differ')
    for name, _, n in added_docs:
        print(f'{name}: new, {n} lines')
    for name, _ in dropped:
        print(f'{name}: removed')
    if total:
        print(f'cards: {total}, waiting for the human: {open_cards}')
        if loose:
            print(f'differ from the baseline, and no card names them ({len(loose)}):')
            for c in loose:
                print(f'  {c.doc} › {c.where}' + (f' #{c.n}' if c.n > 1 else '') + f' ({c.label})')
            print('Where the change is settled, the baseline should move past it; where it is not, it needs a card. '
                  '--all shows them.')
    if drawn and unchecked:
        print('the marked pictures were not checked: draw the report before you hand it over')
    print(f'wrote {args.out}')

if __name__ == '__main__':
    main()

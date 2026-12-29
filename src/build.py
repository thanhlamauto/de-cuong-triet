import sys, json, re, html
import xml.etree.ElementTree as ET

W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
data = json.load(open(sys.argv[1]))
numxml = ET.parse(sys.argv[2]).getroot()
out_path = sys.argv[3]

# numId -> format of level 0
absfmt = {}
for a in numxml.findall(W + 'abstractNum'):
    for l in a.findall(W + 'lvl'):
        if l.get(W + 'ilvl') == '0':
            f = l.find(W + 'numFmt')
            absfmt[a.get(W + 'abstractNumId')] = f.get(W + 'val') if f is not None else 'decimal'
numfmt = {}
for n in numxml.findall(W + 'num'):
    a = n.find(W + 'abstractNumId')
    numfmt[n.get(W + 'numId')] = absfmt.get(a.get(W + 'val'), 'decimal')

SCORE = re.compile(r'\(\s*(\d+(?:[.,]\d+)?)\s*đ\s*\)\s*z?|\(\s*(\d+(?:[.,]\d+)?)\s*điểm\s*\)', re.I)


def ptext(p):
    return ''.join(r[0] for r in p['runs'])


def render_runs(runs, strip_re=None):
    runs = [list(r) for r in runs]
    if strip_re:
        # strip leading marker across first runs
        joined = ''.join(r[0] for r in runs)
        m = re.match(strip_re, joined)
        cut = m.end() if m else 0
        for r in runs:
            if cut <= 0:
                break
            take = min(cut, len(r[0]))
            r[0] = r[0][take:]
            cut -= take
    # merge adjacent runs with same format
    merged = []
    for r in runs:
        if not r[0]:
            continue
        if merged and merged[-1][1:] == r[1:]:
            merged[-1][0] += r[0]
        else:
            merged.append(r)
    s = ''
    for t, b, i, u in merged:
        e = html.escape(t).replace('\t', ' ').replace('\n', '<br>')
        e = re.sub(r' {2,}', ' ', e)
        if not e.strip():
            s += e
            continue
        if b:
            e = '<strong>' + e + '</strong>'
        if i:
            e = '<em>' + e + '</em>'
        s += e
    s = s.strip()
    s = SCORE.sub(lambda m: f'<span class="score">{(m.group(1) or m.group(2)).replace(",", ".")}đ</span>', s)
    return s


def is_bold(p):
    rs = [r for r in p['runs'] if r[0].strip()]
    return bool(rs) and all(r[1] for r in rs)


Q_RE = re.compile(r'^Câu\s*(\d+)\s*[:.]?\s*(.*)$', re.S)
SEC_RE = re.compile(r'^Câu\s*(hỏi\s*)?(\d+)\s*điểm\s*$', re.I)
BAILAM = re.compile(r'^\s*Bài\s*làm\s*:?\s*$', re.I)

# ---- group into sections / questions ----
sections = []  # {title, qs:[{num,title,rubric:[],answer:[]}]}
cur_sec = None
cur_q = None
mode = None
for el in data:
    if el['k'] == 'tbl':
        if cur_q:
            cur_q[mode].append(el)
        continue
    t = ptext(el).strip()
    if not t:
        continue
    if t.upper().endswith('CÂU HỎI ÔN TẬP'):
        continue
    m = SEC_RE.match(t)
    if m:
        cur_sec = {'title': f'Câu hỏi {m.group(2)} điểm', 'pts': m.group(2), 'qs': []}
        sections.append(cur_sec)
        cur_q = None
        continue
    m = Q_RE.match(t)
    if m and len(t) > 12:
        cur_q = {'num': m.group(1), 'el': el, 'rubric': [], 'answer': []}
        cur_sec['qs'].append(cur_q)
        mode = 'rubric'
        continue
    if cur_q is None:
        continue
    if BAILAM.match(t):
        mode = 'answer'
        continue
    cur_q[mode].append(el)

# rubric content that is really answer material (tables, "*" headings) moves to the answer
for s in sections:
    for q in s['qs']:
        rid = next((e['num'][0] for e in q['rubric'] if e['k'] == 'p' and e.get('num')), None)
        for k, el in enumerate(q['rubric']):
            if k > 0 and (el['k'] == 'tbl' or (el.get('num') and el['num'][0] != rid) or re.match(r'^(\*|\d+\.\s)', ptext(el).strip())):
                print('split rubric', s['pts'], q['num'], k)
                q['answer'] = q['rubric'][k:] + q['answer']
                q['rubric'] = q['rubric'][:k]
                break
# questions without "Bài làm": rubric is actually answer
for s in sections:
    for q in s['qs']:
        if q['answer'] == [] and q['rubric']:
            q['answer'], q['rubric'] = q['rubric'], []


def render_block(items, rubric=False):
    outl = []
    counters = {}
    for el in items:
        if el['k'] == 'tbl':
            rows = el['rows']
            h = '<div class="tbl-wrap"><table>'
            for ri, row in enumerate(rows):
                tag = 'th' if ri == 0 else 'td'
                h += '<tr>' + ''.join(
                    f'<{tag}>' + '<br>'.join(x for x in (render_runs(p['runs']) for p in cell) if x) + f'</{tag}>'
                    for cell in row) + '</tr>'
            h += '</table></div>'
            outl.append(h)
            continue
        t = ptext(el).strip()
        if el.get('num'):
            nid = el['num'][0]
            fmt = numfmt.get(nid, 'decimal')
            counters[nid] = counters.get(nid, 0) + 1
            body = render_runs(el['runs'])
            if fmt == 'bullet':
                outl.append(f'<p class="li l1">{body}</p>')
            else:
                c = counters[nid]
                lab = chr(96 + c) if fmt == 'lowerLetter' else str(c)
                if len(t) > 160:
                    outl.append(f'<p><strong class="n">{lab}.</strong> {body}</p>')
                else:
                    outl.append(f'<h4><span class="n">{lab}.</span> {body}</h4>')
            continue
        if rubric:
            body = render_runs(el['runs'], r'^\s*[-+•]\s*')
            lvl = 'l2' if re.match(r'^\s*[+(]', t) else 'l1'
            outl.append(f'<li class="{lvl}">{body}</li>')
            continue
        if re.match(r'^(=>|=&gt;|→|⇒)', t):
            outl.append('<p class="concl">' + render_runs(el["runs"], r"^\s*(=>|→|⇒)\s*") + '</p>')
        elif re.match(r'^(Ví dụ|VD|Vd)\b', t):
            outl.append(f'<p class="ex">{render_runs(el["runs"])}</p>')
        elif t.startswith('*'):
            outl.append('<h4>' + render_runs(el["runs"], r"^\s*\*\s*") + '</h4>')
        elif re.match(r'^([a-dđ]|\d{1,2}|[IVX]{1,4})\s*[.)]\s*\S', t) and (len(t) < 110 or is_bold(el)):
            outl.append(f'<h4>{render_runs(el["runs"])}</h4>')
        elif t.startswith('+'):
            outl.append('<p class="li l2">' + render_runs(el["runs"], r"^\s*\+\s*") + '</p>')
        elif re.match(r'^[-–•]\s*', t):
            outl.append('<p class="li l1">' + render_runs(el["runs"], r"^\s*[-–•]\s*") + '</p>')
        elif is_bold(el) and len(t) < 140:
            outl.append(f'<h4>{render_runs(el["runs"])}</h4>')
        else:
            outl.append(f'<p>{render_runs(el["runs"])}</p>')
    return '\n'.join(outl)


# ================= assemble page by this term's structure =================
docq = {(s['pts'], q['num']): q for s in sections for q in s['qs']}


def inline(t):
    e = html.escape(t)
    e = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', e)
    return SCORE.sub(lambda m: f'<span class="score">{(m.group(1) or m.group(2)).replace(",", ".")}đ</span>', e)


def render_md(lines):
    o = []
    for ln in lines:
        ln = ln.rstrip()
        if not ln.strip():
            continue
        s = ln.strip()
        if s.startswith('## '):
            o.append(f'<h4>{inline(s[3:])}</h4>')
        elif s.startswith('=> '):
            o.append(f'<p class="concl">{inline(s[3:])}</p>')
        elif s.startswith('VD: '):
            o.append(f'<p class="ex vd">{inline(s[4:])}</p>')
        elif s.startswith('- '):
            o.append(f'<p class="li l1">{inline(s[2:])}</p>')
        elif s.startswith('+ '):
            o.append(f'<p class="li l2">{inline(s[2:])}</p>')
        elif s.startswith('* '):
            o.append(f'<p class="li l3">{inline(s[2:])}</p>')
        else:
            o.append(f'<p>{inline(s)}</p>')
    return '\n'.join(o)


# parse term file
term = []
cur = None
for ln in open(sys.argv[5], encoding='utf-8'):
    ln = ln.rstrip('\n')
    if ln.startswith('#') and cur is None:
        continue
    if ln.startswith('@@'):
        pts, num, src = [x.strip() for x in ln[2:].split('|')]
        cur = {'pts': pts, 'num': num, 'src': src, 'q': '', 's': '', 'r': [], 'm': [], 'a': [], 'in_a': False}
        term.append(cur)
    elif cur is None:
        continue
    elif cur['in_a']:
        cur['a'].append(ln)
    elif ln.startswith('Q:'):
        cur['q'] = ln[2:].strip()
    elif ln.startswith('S:'):
        cur['s'] = ln[2:].strip()
    elif ln.startswith('M:'):
        cur['m'].append(ln[2:])
    elif ln.startswith('R:'):
        cur['r'].append(ln[2:].strip())
    elif ln.strip() == '---':
        cur['in_a'] = True

used = set()
nav, main = [], []


def mindmap(lines):
    if not lines:
        return ''
    root, rest = lines[0].strip(), lines[1:]
    branches = []
    for ln in rest:
        lvl = (len(ln) - len(ln.lstrip(' '))) // 2
        txt = inline(ln.strip())
        if lvl <= 1:
            branches.append([txt, []])
        elif lvl == 2:
            branches[-1][1].append([txt, []])
        else:
            branches[-1][1][-1][1].append(txt)
    h = f'<details class="mm" open><summary>Sơ đồ tư duy</summary><div class="mm-root"><span>{inline(root)}</span></div><div class="mm-grid">'
    for i, (t, kids) in enumerate(branches):
        h += f'<div class="mm-b c{i % 6}"><div class="mm-h">{t}</div><ul>'
        for kt, gk in kids:
            h += f'<li>{kt}' + (('<ul>' + ''.join(f'<li>{g}</li>' for g in gk) + '</ul>') if gk else '') + '</li>'
        h += '</ul></div>'
    return h + '</div></details>'


def article(qid, num, pts, title_html, rubric_html, ans_html, extra_cls='', badge='', mm=''):
    plain = re.sub('<[^>]+>', '', title_html)
    nav.append(f'<a href="#{qid}" data-q="{qid}" class="{extra_cls}"><span class="qn">{num}</span><span class="qt">{plain}</span></a>')
    rub = (f'<details class="rubric" open><summary>Dàn ý chấm điểm</summary><ul>{rubric_html}</ul></details>'
           if rubric_html else '')
    main.append(
        f'<article class="q {extra_cls}" id="{qid}" data-pts="{pts}">'
        f'<header class="qhead"><span class="qnum" aria-hidden="true">{num}</span><div>'
        f'<p class="qmeta">Câu {num}, {pts} điểm{badge}</p><h3>{title_html}</h3></div></header>'
        f'{mm}{rub}<h4 class="ans-label">Bài làm</h4><div class="ans">{ans_html}</div>'
        f'<a class="top" href="#top">Về đầu trang</a></article>')


for pts in ['6', '4']:
    nav.append(f'<div class="nav-sec">Câu {pts} điểm</div>')
    main.append(f'<h2 class="sec" id="k{pts}">Câu {pts} điểm</h2>')
    if pts == '4':
        main.append('<p class="sec-note">Câu 8 trong danh sách của thầy trùng với câu 2 nên không lặp lại ở đây.</p>')
    for t in [t for t in term if t['pts'] == pts]:
        rub = ''.join(f'<li class="{"l2" if r.startswith("+") else "l1"}">{inline(r.lstrip("-+ ").strip())}</li>' for r in t['r'])
        badge = ''
        if t['src'].startswith('doc:'):
            _, dp, dn = t['src'].split(':')
            used.add((dp, dn))
            # bài làm đã được sắp lại trong ky-nay.txt; nếu trống thì lấy nguyên văn từ file Word
            ans = render_md(t['a']) if any(x.strip() for x in t['a']) else render_block(docq[(dp, dn)]['answer'])
            if dn != t['num']:
                badge = f' <span class="src">(câu {dn} trong đề cương)</span>'
        else:
            ans = ('<p class="note">Câu này không có trong file đề cương. Bài làm được soạn theo dàn ý của thầy, phần lý thuyết đã đối chiếu với slide bài giảng; '
                   'một số ví dụ và phần liên hệ thực tế là soạn thêm.</p>' + render_md(t['a']))
            badge = ' <span class="new">bổ sung</span>'
        article(f'k{pts}-c{t["num"]}', t['num'], pts, inline(t['q']), rub, ans, badge=badge, mm=mindmap(t['m']))

# remaining questions from the Word file
nav.append('<div class="nav-sec">Không có trong danh sách kỳ này</div>')
main.append('<h2 class="sec" id="khac">Các câu khác trong đề cương</h2><p class="sec-note">Những câu này không có trong danh sách ôn tập kỳ này, giữ lại để tham khảo.</p>')
for s in sections:
    for q in s['qs']:
        if (s['pts'], q['num']) in used:
            continue
        title = re.sub(r'</?strong>', '', render_runs(q['el']['runs'], r'^\s*Câu\s*\d+\s*[:.]?\s*'))
        rub = render_block(q['rubric'], rubric=True) if q['rubric'] else ''
        article(f'x{s["pts"]}-c{q["num"]}', q['num'], s['pts'], title, rub, render_block(q['answer']), extra_cls='extra')

hero = []
for pts in ['6', '4']:
    hero.append(f'<li class="board-sec">Câu {pts} điểm</li>')
    for t in [t for t in term if t['pts'] == pts]:
        hero.append(f'<li><a href="#k{pts}-c{t["num"]}" data-q="k{pts}-c{t["num"]}"><span class="bn">{t["num"]}.</span> {html.escape(t["s"])}</a></li>')
tpl = open(sys.argv[4]).read()
open(out_path, 'w').write(tpl.replace('{{NAV}}', '\n'.join(nav)).replace('{{MAIN}}', '\n'.join(main)).replace('{{HERO}}', '\n'.join(hero)))
print('term', [(t['pts'], t['num'], t['src']) for t in term], 'extra', len(docq) - len(used))

"""Audit the book PDF: overlaps, content outside margins, and large empty areas.

usage: .venv/bin/python tools/audit_book.py book/output/igriva-igralnica.pdf
Prints one line per finding and writes book/output/audit.json.
"""
import sys, json
import pypdfium2 as pdfium
import pypdfium2.raw as R

MM = 72 / 25.4
pdf = pdfium.PdfDocument(sys.argv[1])
n = len(pdf)
# trim box (A4) inside the bleed box
x0, y0, x1, y1 = pdf[0].get_trimbox()
L, Rm, T, B = x0 + 18 * MM, x1 - 18 * MM, y1 - 20 * MM, y0 + 22 * MM   # content box (margins from book.css)
H = T - B
SECTIONS = ('IGRALNICA', 'PRVI KORAKI', 'TELOVADNICA', 'DELAVNICA')


def boxes(page):
    out = []
    for o in page.get_objects(max_depth=3):
        if o.type not in (R.FPDF_PAGEOBJ_TEXT, R.FPDF_PAGEOBJ_IMAGE, R.FPDF_PAGEOBJ_PATH):
            continue
        a, b, c, d = o.get_bounds()
        out.append((o.type, a, b, c, d))
    return out


def inter(p, q):
    w = min(p[3], q[3]) - max(p[1], q[1]); h = min(p[4], q[4]) - max(p[2], q[2])
    return w * h if w > 0 and h > 0 else 0


texts_all = [pdf[i].get_textpage().get_text_range() for i in range(n)]
findings = []
for i in range(n):
    page = pdf[i]
    bx = boxes(page)
    tp = page.get_textpage()
    # text rectangles (more precise than text objects)
    trs = []
    for k in range(tp.count_rects()):
        a, b, c, d = tp.get_rect(k)
        trs.append((R.FPDF_PAGEOBJ_TEXT, a, b, c, d))
    body = [t for t in trs if B - 2 < t[2] and t[4] < T + 2]        # skip running header/footer
    imgs = [b for b in bx if b[0] == R.FPDF_PAGEOBJ_IMAGE and (b[3] - b[1]) > 15 and (b[4] - b[2]) > 15]
    # 1. text over a picture
    for t in body:
        for im in imgs:
            ov = inter(t, im)
            if ov > 0.3 * (t[3] - t[1]) * (t[4] - t[2]) and ov > 20:
                findings.append((i + 1, 'text-over-picture', f'text at y={round((T - t[4]) / MM)}mm overlaps a picture'))
                break
    # 2. pictures over pictures
    for a_ in range(len(imgs)):
        for b_ in range(a_ + 1, len(imgs)):
            ov = inter(imgs[a_], imgs[b_])
            small = min((imgs[a_][3] - imgs[a_][1]) * (imgs[a_][4] - imgs[a_][2]), (imgs[b_][3] - imgs[b_][1]) * (imgs[b_][4] - imgs[b_][2]))
            if ov > 0.1 * small:
                findings.append((i + 1, 'picture-over-picture', f'two pictures overlap at y={round((T - imgs[a_][4]) / MM)}mm'))
    # 3. outside the content box (ignores full-bleed pink pages)
    pink = 'POGLAVJE' in texts_all[i].upper() or i == 0
    if not pink:
        for t in body + imgs:
            if t[1] < L - 1.5 * MM or t[3] > Rm + 1.5 * MM:
                findings.append((i + 1, 'outside-margin', f'{"picture" if t[0] == R.FPDF_PAGEOBJ_IMAGE else "text"} runs past the side margin by {round(max(L - t[1], t[3] - Rm) / MM)}mm'))
                break
    # 4. empty space
    if pink or i == n - 1:
        continue
    content = [t for t in body + imgs + [b for b in bx if b[0] == R.FPDF_PAGEOBJ_PATH and B < b[2] and b[4] < T]]
    if not content:
        continue
    lowest = min(c[2] for c in content)
    empty_bottom = (lowest - B) / H
    nxt = texts_all[i + 1] if i + 1 < n else ''
    nxt_lines = [l for l in nxt.split('\r\n') if l.strip() and l.strip().upper() not in SECTIONS]
    next_is_new_post = any(' · ' in l and any(s.title() in l or s.capitalize() in l for s in ('Igralnica', 'Prvi koraki', 'Telovadnica', 'Delavnica')) for l in nxt_lines[:2]) \
        or 'POGLAVJE' in nxt.upper() or 'Kazalo' in nxt
    if empty_bottom > 0.30 and not next_is_new_post:
        findings.append((i + 1, 'empty-bottom', f'{round(empty_bottom * 100)}% of the page empty at the bottom, post continues on p. {i + 2}'))
    # interior gaps
    spans = sorted((T - c[4], T - c[2]) for c in content)
    cur = spans[0][1]
    for top, bot in spans[1:]:
        if top - cur > 55 * MM:
            findings.append((i + 1, 'gap', f'{round((top - cur) / MM)}mm empty gap at y={round(cur / MM)}mm'))
        cur = max(cur, bot)

seen = set()
uniq = []
for f in findings:
    if f not in seen:
        seen.add(f); uniq.append(f)
json.dump(uniq, open('book/output/audit.json', 'w'), indent=1, ensure_ascii=False)
from collections import Counter
print('pages', n, '| findings', len(uniq), dict(Counter(k for _, k, _ in uniq)))
for f in uniq:
    print(f'p.{f[0]:>3}  {f[1]:22} {f[2]}')

"""Build the printable book (A4 PDF) from the website content.

usage:  tools/make_book.sh [section ...]     (e.g. `tools/make_book.sh telovadnica` for one chapter)

Steps: builds the site with BOOK=1 (src/book.njk), then
- links to printable materials (/s/*.pdf, download pages, other PDFs) get a box with a QR code + address,
- videos become a QR code to the video,
- layout markup is adapted for print, and WeasyPrint writes book/output/igriva-igralnica.pdf.
"""
import os, re, sys, subprocess, html, base64
from urllib.parse import urlparse, parse_qs
from bs4 import BeautifulSoup
import segno

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE_URL = 'https://www.igrivaigralnica.com'
BUILD = os.path.join(ROOT, 'book', 'output', 'site')
OUT_DIR = os.path.join(ROOT, 'book', 'output')
FONTS = os.path.join(ROOT, 'book', 'fonts')
only = sys.argv[1:]

# Pages that exist only to offer a download (everything except the about pages).
DOWNLOAD_PAGES = {os.path.splitext(f)[0] for f in os.listdir(os.path.join(ROOT, 'src'))
                  if f.endswith('.md') and f[:-3] not in ('o-meni', 'o-projektu')}

subprocess.run(['npx', 'eleventy', '--quiet', f'--output={BUILD}'], cwd=ROOT, check=True,
               env={**os.environ, 'BOOK': '1', 'PATH_PREFIX': '/'})
soup = BeautifulSoup(open(os.path.join(BUILD, 'book', 'index.html'), encoding='utf-8').read(), 'html.parser')

if only:
    for ch in soup.select('section.chapter'):
        if not any(ch.select_one(f'#ch-{k}') for k in only):
            ch.decompose()
    for li in soup.select('.toc-chapter'):
        if li.a['href'][4:] not in only:
            li.decompose()


def qr_img(url):
    svg = segno.make(url, error='m').svg_inline(scale=4, border=1, dark='#111')
    return f'<img alt="" src="data:image/svg+xml;base64,{base64.b64encode(svg.encode()).decode()}">'


def qr_box(url, label, what):
    shown = re.sub(r'^https?://(www\.)?', '', url)
    return BeautifulSoup(
        f'<div class="qr-box">{qr_img(url)}<div><p class="qr-label">{html.escape(label)}</p>'
        + (f'<p class="qr-what">{html.escape(what)}</p>' if what else '')
        + f'<p class="qr-url">{html.escape(shown)}</p></div></div>', 'html.parser').find('div', class_='qr-box')


def printable_url(href):
    """Full address if the link points to printable material, else None."""
    if not href:
        return None
    p = urlparse(href)
    if not p.netloc:
        path = p.path
        if path.startswith('/s/') or path.lower().endswith('.pdf'):
            return SITE_URL + path
        if path.strip('/') in DOWNLOAD_PAGES:
            return SITE_URL + '/' + path.strip('/') + '/'
        return None
    if p.path.lower().endswith('.pdf'):
        return href
    return None


# Posts without a title (all of Delavnica) take it from their first heading.
for post in soup.select('article.post'):
    title = post.select_one('.post-title')
    if title.get_text(strip=True):
        continue
    h = post.select_one('.content h2, .content h3')
    if not h:
        continue
    text = re.sub(r'\s+', ' ', h.get_text(' ', strip=True))
    text = text[:1].upper() + text[1:].lower()
    title.string = text
    toc = soup.select_one(f'.toc a[href="#{post["id"]}"]')
    if toc:
        toc.string = text
    h.decompose()

# O projektu: no picture; section links become page references ("V zavihku Igralnica (stran 5)").
about = soup.select_one('section.about')
if about:
    for fig in about.select('figure'):
        fig.decompose()
    sections = {'/': 'igralnica', '/igralnica': 'igralnica', '/prvi-koraki': 'prvi-koraki',
                '/telovadnica': 'telovadnica', '/delavnica': 'delavnica'}
    # "V zavihku igralnica" becomes "V Igralnici (stran 5)"
    titles = {'igralnica': 'Igralnici', 'prvi-koraki': 'Prvih Korakih', 'telovadnica': 'Telovadnici', 'delavnica': 'Delavnici'}
    for a in about.select('a[href]'):
        key = sections.get(a['href'].rstrip('/') or '/')
        before = a.previous_sibling if isinstance(a.previous_sibling, str) else ''
        if not key or not before.rstrip().endswith('zavihku') or not soup.select_one(f'#ch-{key}'):
            continue  # stays a link, so it gets a QR code below
        # keep the website link (QR code below) and add the page number in the book
        a.string = titles[key]
        a.previous_sibling.replace_with(re.sub(r'zavihku\s*$', '', str(a.previous_sibling)))
        a['href'] = f'/{key}/'
        a.insert_after(soup.new_tag('a', href=f'#ch-{key}', attrs={'class': 'page-ref'}))

# A picture that links to the same address as the text just after it (e.g. a book cover above
# "Priporočam – knjiga …") moves under that text, so picture and text stay together.
moved_figs = 0
for fig in soup.select('article.post .content figure'):
    a = fig.find('a', href=True)
    if not a or not a['href'].startswith('http'):
        continue
    target = a['href'].rstrip('/')
    nxt, steps, found, sources = fig, 0, None, []
    while steps < 8:
        nxt = nxt.find_next(['p', 'li', 'h2', 'h3', 'h4', 'figure'])
        if nxt is None or nxt.find_parent('article') is not fig.find_parent('article'):
            break
        steps += 1
        if nxt.name == 'figure':
            break
        if nxt.name in ('p', 'li') and nxt.get_text(' ', strip=True).lower().startswith('vir slike'):
            sources.append(nxt)
            continue
        if any(x.get('href', '').rstrip('/') == target for x in nxt.find_all('a')) or target in nxt.get_text():
            if steps > 1:
                found = nxt
            break
    if found is not None:
        fig['class'] = fig.get('class', []) + ['moved-fig']
        found.insert_after(fig.extract())
        for src in sources:   # "Vir slike" of the same page is the same link: not needed twice
            if target in src.get_text() or any(x.get('href', '').rstrip('/') == target for x in src.find_all('a')):
                src.decompose()
        moved_figs += 1
print('pictures moved under their recommendation text:', moved_figs)

# Not in the book: the podcast tip ("Pravljico lahko poslušate tudi v vaši najljubši podcast aplikaciji ...").
removed_podcast = 0
for p in soup.select('article.post p'):
    text = p.get_text(' ', strip=True)
    if 'podcast aplikacij' not in text:
        continue
    if text.startswith('Pravljico lahko poslušate tudi'):
        p.decompose(); removed_podcast += 1
        continue
    inner = re.sub(r'\s*Lahko pa jo najdete tudi na vaši najljubši podcast aplikaciji.*$', '', p.decode_contents(), flags=re.S)
    p.clear(); p.append(BeautifulSoup(inner, 'html.parser')); removed_podcast += 1


def any_url(href):
    """Full address for any link worth a QR code, else None."""
    if not href or href.startswith(('#', 'mailto:', 'tel:', 'javascript:')):
        return None
    p = urlparse(href)
    if p.scheme in ('http', 'https'):
        return href
    if not p.netloc and href.startswith('/'):
        return SITE_URL + href
    return None


# Addresses typed as plain text (not links) become links, so they get a QR code too.
URL_RE = re.compile(r'(https?://[^\s<>"«»]+|www\.[a-z0-9-]+\.[a-z]{2,}[^\s<>"«»]*)', re.I)
from bs4 import NavigableString
for node in list(soup.select('article.post .content, section.about .content')):
    for s in list(node.find_all(string=URL_RE)):
        if s.find_parent(['a', 'script', 'style']) or s.find_parent(class_='qr-box'):
            continue
        parts, last = [], 0
        for m in URL_RE.finditer(s):
            url = m.group(0).rstrip('.,;:!?)')
            parts.append(html.escape(s[last:m.start()]))
            href = url if url.lower().startswith('http') else 'https://' + url
            parts.append(f'<a class="bare" href="{html.escape(href)}">{html.escape(url)}</a>')
            last = m.start() + len(url)
        parts.append(html.escape(s[last:]))
        s.replace_with(BeautifulSoup(''.join(parts), 'html.parser'))

def drop_plain_url(a):
    """Replace an address written out in the text by a pointer to its QR code."""
    nxt = a.next_sibling
    a.replace_with(' (glej QR kodo)')


stats = {'printables': 0, 'links': 0, 'videos': 0, 'podcast_removed': removed_podcast}
for post in soup.select('article.post, section.about'):
    seen = set()
    for a in list(post.select('.content a[href]')):
        if a.find_parent(class_='qr-box'):
            continue
        printable = printable_url(a['href'])
        url = printable or any_url(a['href'])
        if not url:
            continue
        text = a.get_text(' ', strip=True)
        button = a.find_parent(class_='button')
        anchor = button or a.find_parent(['p', 'li', 'figure', 'h4', 'h3', 'h2']) or a
        plain = not button and (bool(re.match(r'^(https?://|www\.)', text)) or 'bare' in (a.get('class') or []))
        if url.rstrip('/') in seen:
            if button:
                button.decompose()
            elif plain:
                para = a.find_parent(['p', 'li'])
                lead = para.get_text(' ', strip=True).replace(text, '').strip() if para else ''
                if para is not None and re.fullmatch(r'(Vir slike|Vir)\s*:?', lead, re.I):
                    para.decompose()
                else:
                    drop_plain_url(a)
            continue
        seen.add(url.rstrip('/'))
        looks_like_url = not text or re.match(r'^(https?://|www\.)', text) or text.rstrip('/') in url
        if printable:
            label = 'Natisljiv material: ' + text if (button and text) else 'Natisljiv material'
            what = '' if button or looks_like_url else text
            stats['printables'] += 1
        else:
            label = 'Povezava' + (': ' + text if button and text else '')
            what = '' if button or looks_like_url else text
            stats['links'] += 1
        if anchor.name == 'li':
            anchor = anchor.find_parent(['ul', 'ol']) or anchor
        # several links in one paragraph: keep their boxes in reading order
        while anchor.next_sibling is not None and getattr(anchor.next_sibling, 'get', lambda *_: None)('class') == ['qr-box']:
            anchor = anchor.next_sibling
        box = qr_box(url, label, what)
        card_text = anchor.find_parent(class_='card').select_one('.card-text') if (anchor.name == 'figure' and anchor.find_parent(class_='card')) else None
        if card_text is not None:
            card_text.append(box)      # picture card: text beside the picture, QR code below the text
        else:
            anchor.insert_after(box)
        if button:
            button.decompose()
        elif plain:
            # the address is shown in the QR box; drop it from the text
            para = a.find_parent(['p', 'li'])
            lead = (para.get_text(' ', strip=True).replace(text, '').strip() if para else '')
            if para is not None and re.fullmatch(r'(Vir slike|Vir|Povezava|Link)\s*:?', lead, re.I):
                box.select_one('.qr-label').string = 'Vir slike' if lead.lower().startswith('vir') else 'Povezava'
                if para is anchor or para.find_parent() is not None:
                    para.decompose()
            else:
                drop_plain_url(a)
    for v in post.select('.video'):
        ifr = v.find('iframe')
        src = ifr.get('src', '') if ifr else ''
        m = re.search(r'youtube(?:-nocookie)?\.com/embed/([\w-]+)', src)
        vm = re.search(r'player\.vimeo\.com/video/(\d+)', src)
        if m:
            url = f'https://www.youtube.com/watch?v={m.group(1)}'
        elif vm:
            url = f'https://vimeo.com/{vm.group(1)}'
        elif 'dailymotion' in src:
            url = 'https://www.dailymotion.com/video/' + src.rstrip('/').rsplit('/', 1)[-1]
        else:
            url = src
        v.replace_with(qr_box(url, 'Video', 'Posnetek si oglejte s telefonom.'))
        stats['videos'] += 1

# Moved pictures come before the QR code of their text: heading → text → picture → QR code.
for fig in soup.select('figure.moved-fig'):
    prev = fig.find_previous_sibling()
    if prev is not None and ('qr-box' in (prev.get('class') or []) or 'qr-grid' in (prev.get('class') or [])):
        prev.insert_before(fig.extract())

# Not in the book: "Pravljico lahko najdete na povezavi: … ali pa jo preberete spodaj."
# The QR code to the story stays, labelled "Pravljica".
story_sentences = 0
for p in soup.select('article.post p'):
    if not p.get_text(' ', strip=True).startswith('Pravljico lahko najdete na povezavi'):
        continue
    box = p.find_next_sibling()
    if box is not None and 'qr-box' in (box.get('class') or []):
        box.select_one('.qr-label').string = 'Pravljica'
    rest = re.sub(r'^\s*Pravljico lahko najdete na povezavi.*?spodaj\.\s*', '', p.decode_contents(), flags=re.S)
    if BeautifulSoup(rest, 'html.parser').get_text(strip=True):
        p.clear(); p.append(BeautifulSoup(rest, 'html.parser'))
    else:
        p.decompose()
    story_sentences += 1
stats['story_sentences'] = story_sentences

# O projektu: QR boxes titled with the name of the place they lead to.
ABOUT_QR_TITLES = {'': 'Igriva igralnica', 'igralnica': 'Igralnica', 'telovadnica': 'Telovadnica',
                   'prvi-koraki': 'Prvi koraki', 'delavnica': 'Delavnica'}
for box in soup.select('section.about .qr-box'):
    url = box.select_one('.qr-url').get_text(strip=True)
    path = re.sub(r'^(www\.)?igrivaigralnica\.com/?', '', url).strip('/')
    if path in ABOUT_QR_TITLES:
        box.select_one('.qr-label').string = ABOUT_QR_TITLES[path]
        what = box.select_one('.qr-what')
        if what:
            what.decompose()

# Picture sources are not needed in a book: "Vir slike" boxes go entirely.
for box in soup.select('.qr-box'):
    label = box.select_one('.qr-label')
    if label is not None and label.get_text(strip=True).startswith('Vir slike'):
        box.decompose()

# No "Povezava" and no "Natisljiv material": "Povezava: X" / "Natisljiv material: X" becomes "X";
# a description takes the title's place; otherwise the box shows only the address.
for box in soup.select('.qr-box'):
    label = box.select_one('.qr-label')
    if label is not None and label.get_text(strip=True) == 'Povezava do knjižice':
        label.string = 'Knjižica'
        continue
    if label is None or not label.get_text(strip=True).startswith(('Povezava', 'Natisljiv material')):
        continue
    rest = re.sub(r'^(Povezava|Natisljiv material)\s*:?\s*', '', label.get_text(strip=True))
    if rest == 'Povezava do knjižice':
        rest = 'Knjižica'
    what = box.select_one('.qr-what')
    if rest:
        label.string = rest
    elif what is not None and what.get_text(strip=True):
        label.string = what.get_text(strip=True)
        what.decompose()
    else:
        label.decompose()

# layout classes for print (WeasyPrint does not read the website's CSS variables)
orig_span = {}
for col in soup.select('.col[style]'):
    m = re.search(r'--span:\s*(\d+)', col['style'])
    span = int(m.group(1)) if m else 12
    orig_span[id(col)] = span
    parent = col.find_parent(class_='col')
    if parent is not None and orig_span.get(id(parent), 12) < 12:
        span = max(1, min(12, round(span * 12 / orig_span[id(parent)])))
    col['class'] = col.get('class', []) + [f'span-{span}']
    del col['style']
for g in soup.select('.gallery[style]'):
    m = re.search(r'--per-row:\s*(\d+)', g['style'])
    if m:
        g['class'] = g.get('class', []) + [f'per-{m.group(1)}']
    del g['style']
for img in soup.find_all('img', loading=True):
    del img['loading']

# Rows with long text are stacked (side-by-side blocks cannot split across pages);
# short rows (photos, short captions) stay side by side.
# (decided below, once heights can be estimated)

# Video/QR-only rows that follow each other become one row of QR codes (up to 4 per row).
def qr_only(el):
    kids = [c for c in el.find_all(recursive=False)]
    return bool(kids) and all('qr-box' in (c.get('class') or []) for c in kids)


for row in list(soup.select('.row')):
    if row.parent is None or not row.find_all(class_='col', recursive=False):
        continue
    if not all(qr_only(c) for c in row.find_all(class_='col', recursive=False)):
        continue
    group = [row]
    nxt = row.find_next_sibling()
    while nxt is not None and 'row' in (nxt.get('class') or []) and nxt.find_all(class_='col', recursive=False) \
            and all(qr_only(c) for c in nxt.find_all(class_='col', recursive=False)):
        group.append(nxt); nxt = nxt.find_next_sibling()
    grid = soup.new_tag('div', attrs={'class': 'qr-grid'})
    for r in group:
        for box in r.select('.qr-box'):
            grid.append(box.extract())
    row.insert_before(grid)
    for r in group:
        r.decompose()


# Keep sections together: a heading (h2–h4 or a bold-only line such as "Pogovor z otrokom")
# stays with what follows it; short sections are kept on one page as a whole.
HEADINGS = {'h2', 'h3', 'h4', 'h5'}


def is_label(el):
    if not getattr(el, 'name', None):
        return False
    if el.name in HEADINGS:
        return True
    if el.name == 'p':
        t = el.get_text(' ', strip=True)
        bold = ''.join(x.get_text('', strip=True) for x in el.find_all(['strong', 'b']))
        return 0 < len(t) < 100 and bold.replace(' ', '') == t.replace(' ', '')
    return False


def est_mm(els):
    """Rough height on the page, in mm."""
    h = 0
    for e in els:
        if not getattr(e, 'name', None):
            continue
        txt = len(e.get_text(' ', strip=True))
        h += txt / 95 * 5.6 + 2
        h += 5.6 * len(e.find_all('li')) if e.name in ('ul', 'ol') else 0
        figs = ([e] if e.name == 'figure' else []) + e.find_all('figure')
        h += sum(70 if f.find_parent(class_='row') else 110 for f in figs)
        h += 30 * (('qr-box' in (e.get('class') or [])) + len(e.select('.qr-box')))
        h += 45 * len(e.select('.gallery')) + (45 if 'gallery' in (e.get('class') or []) else 0)
    return h


def wrap(els, cls):
    box = soup.new_tag('div', attrs={'class': cls})
    els[0].insert_before(box)
    for e in els:
        box.append(e.extract())
    return box


def keep_together(container, level_tags, limit):
    kids = [k for k in container.children if getattr(k, 'name', None)]
    i = 0
    while i < len(kids):
        k = kids[i]
        if (k.name in level_tags) or (level_tags == 'label' and is_label(k)):
            j = i + 1
            while j < len(kids) and not ((kids[j].name in HEADINGS) or (level_tags == 'label' and is_label(kids[j]))):
                j += 1
            section = kids[i:j]
            if len(section) > 1 and est_mm(section) <= limit:
                wrap(section, 'keep')
            i = j
        else:
            i += 1


def set_span(col, n):
    col['class'] = [c for c in col.get('class', []) if not c.startswith('span-')] + [f'span-{n}']


def new_col(n, *children):
    c = soup.new_tag('div', attrs={'class': f'col span-{n}'})
    for ch in children:
        c.append(ch.extract())
    return c


# Pisatelj: the notebook photos sit with what they show.
pis = soup.select_one('#igralnica-pisatelj')
if pis:
    big = next((f for f in pis.select('figure') if 'IMG_20200322_185030' in str(f)), None)
    row1 = next((r for r in pis.select('.row') if not r.select('.row') and 'IMG_20200322_184657' in str(r) and 'Potrebujete' in r.get_text()), None)
    if big and row1:
        cols = row1.find_all(class_='col', recursive=False)
        for c in cols:
            set_span(c, 4)
        row1.append(new_col(4, big))
        row1['class'] = ['row', 'keep-side', 'photos-big']
    row2 = next((r for r in pis.select('.row') if not r.select('.row') and 'IMG_20200322_184801' in str(r)), None)
    label = next((p for p in pis.select('p') if p.get_text(strip=True).startswith('Navodila za izdelavo')), None)
    if row2 and label:
        items = [label]
        nxt = label.find_next_sibling()
        while nxt is not None and nxt is not row2:
            items.append(nxt); nxt = nxt.find_next_sibling()
        figs = row2.select('figure')
        new_row = soup.new_tag('div', attrs={'class': 'row keep-side photos-column'})
        label.insert_before(new_row)
        new_row.append(new_col(7, *items))
        new_row.append(new_col(5, *figs))
        row2.decompose()

# Delavnica: the photo column moves under "CILJI IGRE/IGRAČE", photos side by side, two per row.
for post in soup.select('article.post[id^="delavnica-"]'):
    content = post.select_one('.content')
    row = content.find(class_='row', recursive=False) if content else None
    if row is None:
        continue
    cols = row.find_all(class_='col', recursive=False)
    photo_cols = [c for c in cols if c.find('figure') and all(
        ch.name == 'figure' for ch in c.find_all(recursive=False))]
    text_cols = [c for c in cols if c not in photo_cols]
    if not photo_cols or len(text_cols) != 1:
        continue
    text = text_cols[0]
    figs = [f for c in photo_cols for f in c.find_all('figure', recursive=False)]
    kids = [k for k in text.find_all(recursive=False)]
    goal = next((i for i, k in enumerate(kids) if k.get_text(' ', strip=True).upper().startswith('CILJI')), None)
    if goal is None:
        where = None
    else:
        nxt = next((k for k in kids[goal + 1:] if is_label(k)), None)
        where = nxt
    for i in range(0, len(figs), 2):
        pair = soup.new_tag('div', attrs={'class': 'row keep-side photos-pair'})
        for f in figs[i:i + 2]:
            pair.append(new_col(6 if len(figs[i:i + 2]) == 2 else 12, f))
        if where is not None:
            where.insert_before(pair)
        else:
            text.append(pair)
    for c in photo_cols:
        c.decompose()
    set_span(text, 12)
    row['class'] = ['row', 'stack']

# TOP 3 dejavnosti: the frog picture on the left, like the other two.
for card in soup.select('#igralnica-toptri .card.card-right'):
    card['class'] = [c for c in card['class'] if c != 'card-right'] + ['card-left']

# Prvi koraki: activities one below the other, no columns.
for post in soup.select('article.post[id^="prvi-koraki-"]'):
    for row in post.select('.row'):
        row['class'] = ['row', 'stack']

# Side by side only when the whole row fits comfortably on one page (columns split
# across a page break come out broken); otherwise the columns are stacked.
for row in soup.select('.row'):
    cls = row.get('class', [])
    if 'stack' in cls or 'keep-side' in cls:
        row['class'] = ['row', 'side' if 'keep-side' in cls else 'stack'] + [c for c in cls if c.startswith('photos-')]
        continue
    cols = row.find_all(class_='col', recursive=False)
    lens = [len(c.get_text(' ', strip=True)) for c in cols]
    tallest = max([est_mm(list(c.children)) for c in cols] or [0])
    long = max(lens or [0]) > 700 or sum(lens) > 1200 or tallest > 120
    row['class'] = ['row', 'stack' if long else 'side']

# QR codes inside side-by-side columns move below the row, side by side and centred.
for row in soup.select('.row.side'):
    boxes = row.select('.qr-box')
    if not boxes:
        continue
    grid = soup.new_tag('div', attrs={'class': 'qr-grid'})
    row.insert_after(grid)
    for b in boxes:
        grid.append(b.extract())
    for c in row.find_all(class_='col', recursive=False):
        if not c.get_text(strip=True) and not c.find(['img', 'figure']):
            c.decompose()
    if not row.find(['img', 'figure']) and not row.get_text(strip=True):
        row.decompose()

# Two or more QR codes in a row become one centred row of QR codes.
for box in soup.select('.qr-box'):
    if box.parent is None or 'qr-grid' in (box.parent.get('class') or []):
        continue
    run = [box]
    nxt = box.find_next_sibling()
    while nxt is not None and 'qr-box' in (nxt.get('class') or []):
        run.append(nxt); nxt = nxt.find_next_sibling()
    if len(run) < 2:
        continue
    grid = soup.new_tag('div', attrs={'class': 'qr-grid'})
    box.insert_before(grid)
    for b in run:
        grid.append(b.extract())
# merge neighbouring QR rows, then split into rows of at most 4
for grid in soup.select('.qr-grid'):
    nxt = grid.find_next_sibling()
    while nxt is not None and 'qr-grid' in (nxt.get('class') or []):
        for b in nxt.select('.qr-box'):
            grid.append(b.extract())
        nxt.decompose(); nxt = grid.find_next_sibling()
for grid in list(soup.select('.qr-grid')):
    boxes = grid.select('.qr-box')
    while len(boxes) > 4:
        extra = soup.new_tag('div', attrs={'class': 'qr-grid'})
        grid.insert_after(extra)
        for b in boxes[4:]:
            extra.append(b.extract())
        boxes = boxes[:4]
        grid['class'] = ['qr-grid', 'qr-n4']
        grid, boxes = extra, extra.select('.qr-box')
    grid['class'] = ['qr-grid', f'qr-n{max(2, len(boxes))}']

containers = soup.select('article.post .content, section.about .content, .card-text, .col, .caption, .center')
for c in containers:
    keep_together(c, HEADINGS, 200)          # whole sections (heading → next heading)
for c in containers + soup.select('.keep'):
    if c.find_parent(class_='keep') is None and 'keep' not in (c.get('class') or []):
        keep_together(c, 'label', 150)       # smaller blocks (bold label → next label)

# Photos for print: PNG photos without transparency become JPEG, very large files are scaled down.
from PIL import Image
import hashlib
CACHE = os.path.join(OUT_DIR, 'img')
os.makedirs(CACHE, exist_ok=True)


def print_copy(path):
    try:
        size = os.path.getsize(path)
        im = Image.open(path)
    except Exception:
        return path
    has_alpha = im.mode in ('RGBA', 'LA') or (im.mode == 'P' and 'transparency' in im.info)
    if has_alpha:
        alpha = im.convert('RGBA').getchannel('A')
        has_alpha = alpha.getextrema()[0] < 255
    if has_alpha or (im.format == 'JPEG' and size < 700_000 and max(im.size) <= 2000):
        return path
    dest = os.path.join(CACHE, hashlib.md5(path.encode()).hexdigest()[:12] + '.jpg')
    if not os.path.exists(dest):
        im = im.convert('RGB')
        if max(im.size) > 2000:
            im.thumbnail((2000, 2000))
        im.save(dest, 'JPEG', quality=88, optimize=True)
    return dest


for img in soup.find_all('img'):
    v = img.get('src', '')
    if v.startswith('/'):
        img['src'] = print_copy(BUILD + v)

# point site paths at the local build
for tag, attr in (('img', 'src'), ('a', 'href')):
    for el in soup.find_all(tag):
        v = el.get(attr, '')
        if v.startswith('/') and not v.startswith(BUILD) and not v.startswith(CACHE):
            el[attr] = 'file://' + BUILD + v
        elif v.startswith('/'):
            el[attr] = 'file://' + v

css = open(os.path.join(ROOT, 'book', 'book.css'), encoding='utf-8').read().replace('FONTDIR', 'file://' + FONTS)
style = soup.new_tag('style'); style.string = css
soup.head.append(style)

# Short lists (up to 10 items) never split across pages.
for lst in soup.select('article.post ul, article.post ol'):
    if len(lst.find_all('li', recursive=False)) <= 10:
        lst['class'] = lst.get('class', []) + ['keep-list']

# Tag the blocks that are kept together, so the layout check below can loosen them.
for k, el in enumerate(soup.select('.keep, .row.side')):
    el['data-k'] = str(k)

name = 'igriva-igralnica' + ('-' + '-'.join(only) if only else '')
html_path = os.path.join(OUT_DIR, name + '.html')

from weasyprint import HTML
from weasyprint.text.fonts import FontConfiguration

PX_MM = 25.4 / 96
GAP_MM = 70   # a kept-together block that jumped to the next page and left this much empty space is loosened


def boxes_with(page):
    out = []
    def walk(b):
        el = getattr(b, 'element', None)
        if el is not None and hasattr(b, 'position_y') and type(b).__name__ in ('LineBox', 'InlineReplacedBox', 'BlockReplacedBox'):
            out.append(b)
        for c in getattr(b, 'children', []):
            walk(c)
    for c in page._page_box.children:
        if type(c).__name__ != 'MarginBox':
            walk(c)
    return out


def first_boxes(page):
    """data-k of kept blocks whose first fragment starts at the top of this page."""
    seen = {}
    def walk(b):
        el = getattr(b, 'element', None)
        if el is not None and el.get('data-k') is not None and el.get('data-k') not in seen and hasattr(b, 'position_y'):
            seen[el.get('data-k')] = b.position_y
        for c in getattr(b, 'children', []):
            walk(c)
    for c in page._page_box.children:
        if type(c).__name__ != 'MarginBox':
            walk(c)
    return seen


def loosen_gaps(doc):
    keys = set()
    for i in range(1, len(doc.pages)):
        prev, page = doc.pages[i - 1], doc.pages[i]
        pb = prev._page_box
        bottom = pb.content_box_y() + pb.height
        leaves = boxes_with(prev)
        if not leaves:
            continue
        free_mm = (bottom - max(b.position_y + b.height for b in leaves)) * PX_MM
        if free_mm < GAP_MM:
            continue
        top = page._page_box.content_box_y()
        for k, y in first_boxes(page).items():
            if (y - top) * PX_MM < 8:
                keys.add(k)
    return keys


font_config = FontConfiguration()
for rnd in range(4):
    open(html_path, 'w', encoding='utf-8').write(str(soup))
    doc = HTML(filename=html_path).render(font_config=font_config)
    keys = loosen_gaps(doc)
    print(f'layout pass {rnd + 1}: {len(doc.pages)} pages, {len(keys)} blocks leave a gap')
    if not keys:
        break
    for k in keys:
        el = soup.select_one(f'[data-k="{k}"]')
        if el is None:
            continue
        cls = el.get('class', [])
        if 'keep' in cls:
            el['class'] = [c for c in cls if c != 'keep'] + ['kept-loose']
        elif 'side' in cls:
            el['class'] = [c for c in cls if c != 'side'] + ['stack']
        del el['data-k']

pdf_path = os.path.join(OUT_DIR, name + '.pdf')
doc.write_pdf(pdf_path, optimize_images=True, jpeg_quality=88, dpi=300)
print(f'{pdf_path}\npages={len(doc.pages)} printables={stats["printables"]} links={stats["links"]} videos={stats["videos"]} podcast_removed={stats["podcast_removed"]} story_sentence_removed={stats.get("story_sentences")} size={os.path.getsize(pdf_path)/1e6:.1f}MB')

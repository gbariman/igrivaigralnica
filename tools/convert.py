"""Convert crawled Squarespace pages into Eleventy Markdown + local assets.

Keeps the original layout: side-by-side columns, image cards (photo beside text)
and centred text. Images/files already on disk are not downloaded again.

usage: python convert.py RAW_PAGES_DIR CRAWL_JSON OUT_SRC_DIR
"""
import sys, os, re, json, html, time, hashlib
from urllib.parse import urlparse, unquote, parse_qs, urljoin
import requests
from bs4 import BeautifulSoup, Tag
from markdownify import markdownify as md

RAW, CRAWL, SRC = sys.argv[1:4]
H = {'User-Agent': 'Mozilla/5.0'}
BASE = 'https://www.igrivaigralnica.com'
COLLECTIONS = ['igralnica', 'prvi-koraki', 'telovadnica', 'delavnica']
DROP_PAGES = {'narocilo', 'pogoji-poslovanja'}
REMOVED_LINKS = ('/narocilo', '/pogoji-poslovanja', '/mojaigralnica')
SHOP_RE = re.compile(r'naravoslovn\w* igralnic|podpre\w* z nakupom|Vsebine na tej strani so brezpla', re.I)
report = {'images': 0, 'files': {}, 'warnings': [], 'pages': [], 'dropped_blocks': []}
img_cache = {}


def yaml_str(s):
    return json.dumps(s or '', ensure_ascii=False)


def safe_name(name):
    name = unquote(name).replace('+', ' ')
    base, ext = os.path.splitext(name)
    base = re.sub(r'[^A-Za-z0-9._-]+', '-', base).strip('-') or 'img'
    return base + ext.lower()


def fetch(url, dest):
    for _ in range(3):
        try:
            r = requests.get(url, headers=H, timeout=60)
            if r.status_code == 200:
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                open(dest, 'wb').write(r.content)
                return r
            report['warnings'].append(f'HTTP {r.status_code} for {url}')
            return None
        except requests.RequestException:
            time.sleep(2)
    report['warnings'].append(f'failed {url}')
    return None


def local_image(url, folder):
    if not url:
        return None
    if url.startswith('//'):
        url = 'https:' + url
    url = url.split('?')[0]
    if url in img_cache:
        return img_cache[url]
    name = safe_name(url.rsplit('/', 1)[-1])
    if not os.path.splitext(name)[1]:
        name += '.jpg'
    rel = f'images/{folder}/{name}'
    if any(v == '/' + rel for v in img_cache.values()):
        b, e = os.path.splitext(name)
        rel = f'images/{folder}/{b}-{hashlib.md5(url.encode()).hexdigest()[:6]}{e}'
    dest = os.path.join(SRC, rel)
    if not os.path.exists(dest):
        if fetch(url + '?format=1500w', dest) is None:
            return None
        report['images'] += 1
    img_cache[url] = '/' + rel
    return '/' + rel


def local_file(url):
    p = urlparse(urljoin(BASE, url))
    if p.netloc.endswith('igrivaigralnica.com') and p.path.startswith('/s/'):
        path, src_url = p.path, BASE + p.path
    else:
        path, src_url = '/s/' + safe_name(p.path.rsplit('/', 1)[-1]), url
    dest = os.path.join(SRC, unquote(path).lstrip('/'))
    if path not in report['files']:
        if not os.path.exists(dest):
            fetch(src_url, dest)
        report['files'][path] = os.path.getsize(dest) if os.path.exists(dest) else 'MISSING'
    return path


def fix_href(href):
    if not href:
        return href
    href = href.strip()
    p = urlparse(href)
    if p.netloc in ('www.igrivaigralnica.com', 'igrivaigralnica.com'):
        href = (p.path or '/') + (('?' + p.query) if p.query else '') + (('#' + p.fragment) if p.fragment else '')
        p = urlparse(href)
    if (not p.netloc and p.path.startswith('/s/')) or ('squarespace.com' in p.netloc and re.search(r'\.(pdf|zip|docx?|pptx?|xlsx?)$', p.path, re.I)):
        return local_file(href)
    if href.rstrip('/') == '/igralnica/mojprijateljzdrugegaplaneta':
        return '/igralnica/moj-prijatelj-z-drugega-planeta'
    return href


def links_removed_page(el):
    return any(a.get('href', '').rstrip('/').endswith(REMOVED_LINKS) for a in el.find_all('a'))


def strip_shop_paragraphs(el, page_key):
    removed = False
    for p in el.find_all(['p', 'li', 'h1', 'h2', 'h3', 'h4']):
        if p.parent is None:
            continue
        if SHOP_RE.search(p.get_text(' ', strip=True)) or links_removed_page(p):
            report['dropped_blocks'].append((page_key, 'paragraph', p.get_text(' ', strip=True)[:80]))
            p.decompose()
            removed = True
    return removed


def prepare(el, folder):
    for s in el.find_all(['style', 'script', 'noscript']):
        s.decompose()
    for a in el.find_all('a'):
        a['href'] = fix_href(a.get('href'))
    for img in el.find_all('img'):
        src = img.get('data-src') or img.get('data-image') or img.get('src')
        img['src'] = local_image(src, folder) or src
    return el


def md_of(fragment_html):
    out = md(fragment_html, heading_style='ATX', bullets='-', escape_underscores=False, escape_misc=False)
    return re.sub(r'\n{3,}', '\n\n', out).strip()


def align_of(el):
    for e in [el] + el.find_all(['p', 'h1', 'h2', 'h3', 'h4'], limit=1):
        m = re.search(r'text-align:\s*(center|right)', e.get('style', ''))
        if m:
            return m.group(1)
    return None


def rich_text(el, folder):
    """Markdown for a rich-text element, wrapping centred runs in <div class="center">."""
    prepare(el, folder)
    out, run, cur = [], [], None

    def flush():
        if not run:
            return
        text = md_of(''.join(str(x) for x in run))
        if text:
            out.append(f'<div class="{cur}">\n\n{text}\n\n</div>' if cur else text)

    for ch in el.children:
        if isinstance(ch, Tag):
            a = align_of(ch)
        else:
            if not str(ch).strip():
                continue
            a = cur
        if a != cur:
            flush(); run, cur = [], a
        run.append(ch)
    flush()
    return '\n\n'.join(out)


def image_tag(b, folder):
    img = b.find('img')
    if not img:
        return None
    src = local_image(img.get('data-src') or img.get('data-image') or img.get('src'), folder)
    tag = f'<img src="{src}" alt="{html.escape((img.get("alt") or "").strip())}" loading="lazy">'
    a = b.find('a', href=True)
    # Squarespace copied the bee-craft link onto photos in many posts; it only belongs to Čebelji dan.
    if a and 'paper-roll-bee-craft' in a['href'] and 'cebeljidan' not in folder:
        a = None
    if a:
        tag = f'<a href="{html.escape(fix_href(a["href"]))}">{tag}</a>'
    return tag


class Converter:
    def __init__(self, folder, page_key):
        self.folder, self.key, self.shop_tail = folder, page_key, False

    def block(self, b):
        classes = b.get('class', [])
        kind = next((c for c in classes if c.endswith('-block') and c not in ('sqs-block', 'website-component-block')), 'unknown')
        if kind in ('newsletter-block', 'code-block', 'spacer-block'):
            return None
        if kind == 'html-block':
            content = b.select_one('.sqs-html-content') or b
            if strip_shop_paragraphs(content, self.key) and not content.get_text(strip=True):
                self.shop_tail = True
                return None
            self.shop_tail = False
            return rich_text(content, self.folder) or None
        if kind in ('image-block', 'button-block') and self.shop_tail:
            report['dropped_blocks'].append((self.key, kind))
            return None
        if kind == 'image-block':
            return self.image(b)
        if kind == 'button-block':
            a = b.find('a', href=True)
            if not a or links_removed_page(b) or SHOP_RE.search(b.get_text(' ', strip=True)):
                return None
            return f'<p class="button"><a href="{html.escape(fix_href(a["href"]))}">{html.escape(a.get_text(" ", strip=True))}</a></p>'
        if kind == 'horizontalrule-block':
            return '<hr>'
        if kind == 'video-block':
            w = b.select_one('[data-html]')
            m = re.search(r'src="([^"]+)"', html.unescape(w['data-html'])) if w else None
            if not m:
                report['warnings'].append(f'{self.key}: video without src'); return None
            src = m.group(1)
            src = (('https:' + src) if src.startswith('//') else src).replace('&amp;', '&')
            if 'embedly.com' in src:
                src = parse_qs(urlparse(src).query).get('src', [src])[0]
            src = src.split('?')[0]
            return f'<div class="video"><iframe src="{src}" title="Video" loading="lazy" allowfullscreen></iframe></div>'
        if kind == 'embed-block':
            ifr = b.find('iframe')
            src = (ifr.get('src') or ifr.get('data-src') or '') if ifr else ''
            q = parse_qs(urlparse(src).query)
            src = q['src'][0] if 'src' in q else src
            if not src:
                report['warnings'].append(f'{self.key}: embed without iframe'); return None
            return f'<div class="video"><iframe src="{src}" title="Video" loading="lazy" allowfullscreen></iframe></div>'
        if kind == 'gallery-block':
            imgs = []
            for img in b.select('img.thumb-image, .slide img'):
                src = local_image(img.get('data-src') or img.get('data-image') or img.get('src'), self.folder)
                if src and src not in imgs:
                    imgs.append(src)
            per_row = 2
            m = re.search(r'"thumbnails-per-row":(\d+)', b.get('data-block-json', ''))
            if m:
                per_row = int(m.group(1))
            return f'<div class="gallery" style="--per-row:{per_row}">' + ''.join(f'<img src="{s}" alt="" loading="lazy">' for s in imgs) + '</div>' if imgs else None
        report['warnings'].append(f'{self.key}: unhandled block {kind}')
        return rich_text(b, self.folder) or None

    def image(self, b):
        tag = image_tag(b, self.folder)
        if not tag:
            return None
        fig = b.select_one('figure') or b
        fcls = fig.get('class', [])
        cap = b.select_one('.image-subtitle') or b.select_one('.image-caption') or b.select_one('figcaption')
        title = b.select_one('.image-title')
        cap_text = cap.get_text(strip=True) if cap else ''
        layout = 'card' if 'design-layout-card' in fcls else 'collage' if 'design-layout-collage' in fcls else 'inline'
        hidden = 'layout-caption-hidden' in fcls
        if cap is not None and cap_text:
            if strip_shop_paragraphs(cap, self.key) and not cap.get_text(strip=True):
                self.shop_tail = True
                return None
        text_parts = []
        if title is not None and title.get_text(strip=True):
            text_parts.append(rich_text(title, self.folder))
        if cap is not None and cap.get_text(strip=True) and not hidden:
            if cap.name == 'figcaption':
                inner = cap.select_one('.image-caption') or cap
                text_parts.append(rich_text(inner, self.folder))
            else:
                text_parts.append(rich_text(cap, self.folder))
        text = '\n\n'.join(t for t in text_parts if t)
        if layout in ('card', 'collage') and text:
            side = 'right' if 'image-position-right' in fcls else 'left'
            return (f'<div class="card card-{side}">\n<figure>{tag}</figure>\n<div class="card-text">\n\n'
                    f'{text}\n\n</div>\n</div>')
        out = f'<figure>{tag}</figure>'
        return out + (f'\n\n<div class="caption">\n\n{text}\n\n</div>' if text else '')

    def walk(self, el):
        """Return a list of markdown chunks for el, keeping rows/columns."""
        parts = []
        for ch in el.children:
            if not isinstance(ch, Tag):
                continue
            cls = ch.get('class', [])
            if 'sqs-block' in cls:
                r = self.block(ch)
                if r:
                    parts.append(r)
            elif 'row' in cls:
                cols = [c for c in ch.find_all(recursive=False) if 'col' in (c.get('class') or [])]
                rendered = []
                for c in cols:
                    span = next((int(x.split('-')[-1]) for x in c.get('class', []) if x.startswith('sqs-col-')), 12)
                    body = self.walk(c)
                    if body:
                        rendered.append((span, body))
                if len(rendered) == 1:
                    parts.extend(rendered[0][1])
                elif rendered:
                    inner = '\n'.join(f'<div class="col" style="--span:{s}">\n\n' + '\n\n'.join(b) + '\n\n</div>' for s, b in rendered)
                    parts.append(f'<div class="row">\n{inner}\n</div>')
            else:
                parts.extend(self.walk(ch))
        return parts


EMAIL_CHANGES = {'tanja@igrivaigralnica.com': 'tanja.holcar@gmail.com'}


def convert(container, folder, key):
    out = '\n\n'.join(Converter(folder, key).walk(container)) + '\n'
    for old, new in EMAIL_CHANGES.items():
        out = out.replace(old, new)
    return out


def ld_json(soup):
    out = {}
    for s in soup.find_all('script', type='application/ld+json'):
        try:
            d = json.loads(s.string)
            if 'datePublished' in d:
                out = d
        except Exception:
            pass
    return out


def main():
    crawl = json.load(open(CRAWL))
    soup = None
    for f in sorted(os.listdir(RAW)):
        if not f.endswith('.html'):
            continue
        path = f[:-5].replace('__', '/')
        soup = BeautifulSoup(open(os.path.join(RAW, f), encoding='utf-8').read(), 'html.parser')
        title = (soup.title.string or '').split(' — ')[0].strip() if soup.title else path
        desc_el = soup.find('meta', attrs={'name': 'description'})
        desc = html.unescape(desc_el['content']).strip() if desc_el and desc_el.get('content') else ''
        og = soup.find('meta', property='og:image')
        segs = path.split('/')
        if path in DROP_PAGES:
            report['pages'].append((path, 'dropped')); continue
        article = soup.select_one('.blog-item-content')
        if article and len(segs) == 2 and segs[0] in COLLECTIONS:
            coll, slug = segs
            folder = f'{coll}/{slug}'
            ld = ld_json(soup)
            date = (ld.get('datePublished') or '')[:10] or (soup.find('time') or {}).get('datetime', '')
            t = soup.select_one('.blog-item-title')
            title = t.get_text(' ', strip=True) if t else title
            thumb = local_image(og['content'], folder) if og and og.get('content') else ''
            body = convert(article, folder, path)
            fm = ['---', f'title: {yaml_str(title)}', f'date: {date}', f'description: {yaml_str(desc)}']
            if thumb:
                fm.append(f'thumbnail: {thumb}')
            fm.append('---')
            dest = os.path.join(SRC, coll, slug + '.md')
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            open(dest, 'w', encoding='utf-8').write('\n'.join(fm) + '\n\n' + body)
            report['pages'].append((path, 'post'))
        elif path in COLLECTIONS or path == 'index':
            intro_parts = []
            for sec in soup.find('main').select('section.page-section'):
                if sec.select_one('article, .blog-item-wrapper, [class*="blog-"]'):
                    continue
                txt = convert(sec, 'site', path).strip()
                if txt:
                    intro_parts.append(txt)
            name = 'index' if path == 'index' else path
            json.dump({'intro': '\n\n'.join(intro_parts), 'title': title},
                      open(os.path.join(SRC, '_data', f'intro_{name.replace("-", "_")}.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
            report['pages'].append((path, 'collection'))
        else:
            body = convert(soup.find('main'), f'pages/{path}', path)
            fm = ['---', 'layout: page.njk', f'title: {yaml_str(title)}', f'description: {yaml_str(desc)}', f'permalink: /{path}/', '---']
            dest = os.path.join(SRC, path + '.md')
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            open(dest, 'w', encoding='utf-8').write('\n'.join(fm) + '\n\n' + body)
            report['pages'].append((path, 'page'))
    for u in crawl['files']:
        local_file(u)
    logo = soup.select_one('header img') if soup else None
    if logo:
        report['logo'] = local_image(logo.get('data-src') or logo.get('src'), 'site')
    json.dump(report, open(os.path.join(SRC, '..', 'migration-report.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('pages', len(report['pages']), 'new images', report['images'], 'files', len(report['files']), 'warnings', len(report['warnings']))
    for w in report['warnings']:
        print('  ', w)


if __name__ == '__main__':
    os.makedirs(os.path.join(SRC, '_data'), exist_ok=True)
    main()

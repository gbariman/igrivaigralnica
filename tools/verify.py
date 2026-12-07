"""Verify the built site: every crawled page and file exists, files are intact, internal links resolve.

usage: python verify.py CRAWL_JSON SITE_DIR
"""
import sys, os, re, json
from urllib.parse import urlparse, unquote
from bs4 import BeautifulSoup

CRAWL, SITE = sys.argv[1:3]
crawl = json.load(open(CRAWL))
DROPPED = {'/narocilo', '/pogoji-poslovanja', '/cart', '/mojaigralnica'}
problems = []


def target(path):
    path = unquote(path.split('#')[0].split('?')[0])
    p = os.path.join(SITE, path.lstrip('/'))
    if path.endswith('/') or os.path.isdir(p):
        p = os.path.join(p, 'index.html')
    return p


# 1. every old page address still answers
for u in crawl['pages']:
    path = urlparse(u).path.rstrip('/') or '/'
    if 'freepik' in path:
        continue
    if not os.path.exists(target(path + ('/' if path != '/' else ''))):
        problems.append(f'missing page {path}')

# 2. every downloadable file exists and is intact
magic = {'.pdf': b'%PDF', '.png': b'\x89PNG', '.jpg': b'\xff\xd8', '.jpeg': b'\xff\xd8'}
total = 0
for u in crawl['files']:
    path = urlparse(u).path
    f = target(path)
    if not os.path.exists(f):
        problems.append(f'missing file {path}'); continue
    head = open(f, 'rb').read(8)
    ext = os.path.splitext(f)[1].lower()
    if ext in magic and not head.startswith(magic[ext]):
        problems.append(f'corrupt file {path} starts with {head!r}')
    total += os.path.getsize(f)
print(f'files checked: {len(crawl["files"])} ({total/1e6:.1f} MB)')

# 3. every internal link / image in the built HTML resolves
pages = 0
for root, _, names in os.walk(SITE):
    for n in names:
        if not n.endswith('.html'):
            continue
        pages += 1
        fp = os.path.join(root, n)
        s = BeautifulSoup(open(fp, encoding='utf-8').read(), 'html.parser')
        for tag, attr in (('a', 'href'), ('img', 'src'), ('link', 'href'), ('iframe', 'src')):
            for el in s.find_all(tag):
                v = el.get(attr)
                if not v or v.startswith(('http:', 'https:', 'mailto:', 'tel:', '#', '//', 'data:')):
                    if v and 'squarespace' in v and tag != 'a':
                        problems.append(f'{fp[len(SITE):]}: still loads from Squarespace {v[:80]}')
                    continue
                if (v.rstrip('/') or '/') in DROPPED:
                    continue
                if not v.startswith('/'):
                    problems.append(f'{fp[len(SITE):]}: relative link {v}'); continue
                if not os.path.exists(target(v)):
                    problems.append(f'{fp[len(SITE):]}: broken {tag} {v}')
        for el in s.find_all('a', href=True):
            if 'squarespace' in el['href']:
                problems.append(f'{fp[len(SITE):]}: link to Squarespace {el["href"][:80]}')
print(f'html pages checked: {pages}')
print(f'problems: {len(problems)}')
for p in sorted(set(problems)):
    print('  ', p)

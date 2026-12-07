"""Add Squarespace post excerpts (from <section>?format=json feeds) to each post's front matter as `excerpt`."""
import json, glob, re, html, os

def plain(h):
    paras = [re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', p))).strip() for p in re.split(r'</p>|<br\s*/?>', h or '')]
    return '\n'.join(p for p in paras if p)

found = missing = 0
for f in sorted(glob.glob('.migration/excerpts/*.json')):
    for it in json.load(open(f)).get('items', []):
        path = it['fullUrl'].strip('/')
        md = f'src/{path}.md'
        if not os.path.exists(md):
            print('no file for', path); missing += 1; continue
        text = plain(it.get('excerpt'))
        src = open(md, encoding='utf-8').read()
        head, body = src.split('\n---\n', 1)
        head = re.sub(r'\nexcerpt: .*', '', head)
        if text:
            head += '\nexcerpt: ' + json.dumps(text, ensure_ascii=False)
            found += 1
        open(md, 'w', encoding='utf-8').write(head + '\n---\n' + body)
print('posts with excerpt', found, 'missing files', missing)

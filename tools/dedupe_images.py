"""Remove byte-identical duplicate images within the same folder and point references at the kept copy."""
import os, hashlib, glob
seen, dups = {}, {}
for f in sorted(glob.glob('src/images/**/*', recursive=True), key=lambda p: (len(p), p)):
    if not os.path.isfile(f):
        continue
    h = hashlib.md5(open(f, 'rb').read()).hexdigest()
    key = (h, os.path.dirname(f))
    if key in seen:
        dups['/' + f[4:]] = '/' + seen[key][4:]
    else:
        seen[key] = f
texts = {}
for p in glob.glob('src/**/*.md', recursive=True) + glob.glob('src/_data/*.json'):
    t = open(p, encoding='utf-8').read(); n = t
    for a, b in dups.items():
        for end in ('"', ')', '\n'):
            n = n.replace(a + end, b + end)
    if n != t:
        open(p, 'w', encoding='utf-8').write(n)
    texts[p] = n
alltext = '\n'.join(texts.values())
removed = 0
for a in dups:
    if a not in alltext:
        os.remove('src' + a); removed += 1
print('duplicates', len(dups), 'removed', removed)

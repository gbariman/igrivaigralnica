import sys, os, re, json, time, requests
from urllib.parse import urljoin, urlparse
from bs4 import BeautifulSoup
OUT=sys.argv[1]; SITEMAP=sys.argv[2]
H={'User-Agent':'Mozilla/5.0'}
BASE='https://www.igrivaigralnica.com'
seeds=[l.strip() for l in open(SITEMAP)]
seeds=[BASE+'/']+seeds
seen=set(); queue=list(seeds); files=set(); external=set(); notfound=[]
def norm(u):
    p=urlparse(u); path=p.path.rstrip('/') or '/'
    return BASE+path
while queue:
    u=norm(queue.pop(0))
    if u in seen: continue
    seen.add(u)
    path=urlparse(u).path
    if path.startswith('/s/') or re.search(r'\.(pdf|zip|docx?|pptx?|xlsx?|png|jpe?g|mp3|mp4)$',path,re.I):
        files.add(u); continue
    if any(path.startswith(x) for x in ('/cart','/checkout','/account','/commerce','/api','/config','/search')): continue
    r=requests.get(u,headers=H,timeout=30)
    if r.status_code!=200 or 'text/html' not in r.headers.get('content-type',''):
        notfound.append((u,r.status_code)); continue
    fn=(path.strip('/') or 'index').replace('/','__')+'.html'
    open(os.path.join(OUT,fn),'w',encoding='utf-8').write(r.text)
    soup=BeautifulSoup(r.text,'html.parser')
    for a in soup.find_all('a',href=True):
        h=urljoin(u,a['href']).split('#')[0].split('?')[0]
        pu=urlparse(h)
        if pu.netloc in ('www.igrivaigralnica.com','igrivaigralnica.com'):
            if pu.path.startswith('/s/'): files.add(BASE+pu.path)
            else: queue.append(h)
        elif 'squarespace.com' in pu.netloc and re.search(r'\.(pdf|zip|docx?)$',pu.path,re.I):
            files.add(h)
        elif pu.scheme in('http','https'): external.add(h)
    time.sleep(0.15)
json.dump({'pages':sorted(seen-files),'files':sorted(files),'notfound':notfound,'external':sorted(external)},open(os.path.join(OUT,'..','crawl.json'),'w'),indent=1,ensure_ascii=False)
print('pages',len(seen-files),'files',len(files),'notfound',notfound[:20])

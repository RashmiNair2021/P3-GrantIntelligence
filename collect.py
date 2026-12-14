"""Official listing adapters. All timestamps use Indian standard time."""
import os, re, sqlite3, json, datetime as dt, hashlib, subprocess, io
from pathlib import Path
from urllib.parse import urljoin,urlsplit
from zoneinfo import ZoneInfo
import requests
from bs4 import BeautifulSoup
import pymupdf
from dateutil.parser import parse

IST=ZoneInfo('Asia/Kolkata')
def now(): return dt.datetime.now(IST).replace(microsecond=0)
BASE='https://www.anrfonline.in/ANRF/'
FEED=BASE+'resources/app_srv/serb/gl/jssrc/'
sources={'ANRF':BASE,'DST':'https://www.dst.gov.in/call-for-proposals','DBT':'https://dbtindia.gov.in/whats-new/call-for-proposals'}
DATA=Path(os.getenv('P3_DATA','data'))
DATA.mkdir(exist_ok=True)
def db():
    c=sqlite3.connect(DATA/'calls.db',timeout=30)
    c.executescript(Path('schema.sql').read_text())
    return c

def get(url):
    for _ in range(5):
        u=urlsplit(url)
        if u.scheme!='https' or u.hostname not in ('www.anrfonline.in','www.dst.gov.in','dst.gov.in','dbtindia.gov.in','www.dbtindia.gov.in') or u.port not in (443,None):
            raise ValueError('Outside official source list')
        with requests.get(url,timeout=18,stream=True,allow_redirects=False) as r:
            if r.is_redirect:
                url=urljoin(url,r.headers['Location'])
                continue
            if r.status_code==503:
                return subprocess.check_output(["curl","-fsS","--max-time","25","--max-filesize","24000000",url])
            r.raise_for_status()
            data=bytearray()
            for b in r.iter_content(65536):
                data.extend(b)
                if len(data)>24000000: raise ValueError('Document over 24 MB')
            return bytes(data)
    raise ValueError('Redirect loop')

def pages(raw):
    with pymupdf.open(stream=raw,filetype='pdf') as pdf:
        for i,p in enumerate(pdf):
            text=p.get_text()
            if len(text.strip())<35:
                pix=p.get_pixmap(matrix=pymupdf.Matrix(2,2))
                text=subprocess.run(['tesseract','stdin','stdout','-l',os.getenv('OCR_LANG','eng')],
                    input=pix.tobytes('png'),capture_output=True,check=True,timeout=60).stdout.decode()
            yield f'Page {i+1} • {text.strip()}'

def stamp(s):
    return parse(s,dayfirst=not bool(re.match(r'^\d{4}',s))).replace(tzinfo=IST).isoformat()

def anrf(file='schemeinterval'):
    url=FEED+file+'.js'
    raw=get(url).decode('utf-8-sig')
    data=json.loads(raw[raw.index('{'):raw.rindex('}')+1])
    for item in data['items']:
        title,code,start,end,path,*extra=next(iter(item.values()))
        if not start or not end: continue
        link=urljoin(BASE,path) if str(path).startswith('/ANRF/') else BASE
        yield dict(agency='ANRF',title=title,start=stamp(start),end=stamp(end),url=link,listing=url)

def table(agency,raw=None):
    url=sources[agency]
    soup=BeautifulSoup(raw or get(url),'html.parser')
    found=0
    for row in soup.select('tr'):
        cells=[c.get_text(' ',strip=True) for c in row.select('td')]
        dates=re.findall(r'\b(?:\d{1,2}[-/. ](?:\d{1,2}|[A-Za-z]{3,9})[-/. ]\d{4}|\d{4}-\d\d-\d\d)\b',' '.join(cells))
        a=row.select_one('a[href]')
        if not a or len(dates)!=2 or any(x in row.get_text().lower() for x in ('withdrawn','cancelled','closed')): continue
        link=urljoin(url,a['href'])
        if urlsplit(link).hostname not in (agency.lower()+'.gov.in','www.'+agency.lower()+'.gov.in',urlsplit(url).hostname,'www.dbtindia.gov.in') or not link.startswith('https://'): continue
        found+=1
        yield dict(agency=agency,title=max(cells,key=len),url=link,listing=url,start=stamp(dates[0]),end=stamp(dates[1]))
    if not found: raise ValueError('No dated rows parsed. Check portal layout or JavaScript.')
def active(g):
    return g['start']<=now().isoformat()<g['end'] and now()-dt.datetime.fromisoformat(g['checked'])<dt.timedelta(hours=24)

def enrich(g):
    g['url']=g['url'].replace('mahaRE_anrf','mahare_anrf')
    raw=get(g['url'])
    if raw.startswith(b'%PDF'):
        body=list(pages(raw))
    else:
        soup=BeautifulSoup(raw,'html.parser')
        body=[' '.join(p.stripped_strings) for p in soup.select('p,li') if not p.find_parent(['nav','header','footer'])]
        if 'mahaRE_anrf' in g['url'] and not any('A46:' in s for s in body):
            g['url']=g['url'].replace('mahaRE','mahare')
            return enrich(g)
    evidence=[s for s in body if re.search(r'^A(?:1|2|3|4|11|24|28|41|46|51|61|66):|^Page |^Maximum financial support|^Evidence of technology|^Track [AB]:|^Up to Rs|^In exceptional cases',s,re.I)]
    if not evidence: evidence=[s for s in body if re.search('eligib|applicant|mandatory|documents|funding',s,re.I)]
    text=' '.join(evidence)
    g.update(checked=now().isoformat(),evidence=evidence,docs=[s for s in evidence if re.search('^A28: Other Technical|^Evidence of technology|^A11:.*endorsement',s)],
             excluded=bool(re.search('does not entail funding to Industry Partners/Startups',text,re.I)),
             limit=1000 if 'Maximum financial support for a single project' in text and re.search('single project.*?10 crore',text,re.I) else None)
    return g
def refresh():
    with db() as c:
        for source,adapter in [('ANRF',anrf),('ANRF special',lambda:anrf('SpecialCall')),('DST',lambda:table('DST')),('DBT',lambda:table('DBT'))]:
            total=0
            errors=[]
            try:
                items=list(adapter())
                for g in items:
                    if not g['start']<=now().isoformat()<g['end']: continue
                    key=hashlib.sha256((source+g['title']+g['start']).encode()).hexdigest()[:20]
                    try: g=enrich(g)
                    except Exception as e:
                        errors.append(str(e)[:130]); continue
                    g['id']=key
                    previous=c.execute('select payload from calls where id=?',(key,)).fetchone()
                    old=json.loads(previous[0]) if previous else {}
                    changed=[k for k in ('end','evidence','limit','excluded') if old.get(k)!=g[k]]
                    if changed:c.execute('insert into events values(?,?,?)',(now().isoformat(),key,'New listing' if not old else 'Changed '+', '.join(changed)))
                    c.execute('insert or replace into calls values(?,?,?)',(key,source,json.dumps(g)))
                    total+=1
                if not errors:
                    live={(i['title'],i['start']) for i in items if i['start']<=now().isoformat()<i['end']}
                    for key,payload in c.execute('select id,payload from calls where source=?',(source,)).fetchall():
                        x=json.loads(payload)
                        if (x['title'],x['start']) not in live:c.execute('delete from calls where id=?',(key,))
            except Exception as e: errors.append(str(e)[:160])
            status='; '.join(errors) or 'OK'
            print(source,total,status,flush=True)
            c.execute('insert into runs values(?,?,?,?)',(now().isoformat(),source,total,status))
            c.commit()

def calls():
    with db() as c:
        rows=c.execute('select payload from calls').fetchall()
        if not rows and not c.execute('select 1 from runs').fetchone() and Path('snapshot.json').exists():
            return [g for g in json.loads(Path('snapshot.json').read_text()) if active(g)]
        return [g for (s,) in rows if active(g:=json.loads(s))]
if __name__=='__main__': refresh()

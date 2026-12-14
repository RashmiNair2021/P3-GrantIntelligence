import pandas as pd,io,json,os
from fpdf import FPDF
from datetime import datetime,timezone

def export(rows,kind):
    if kind=='json':return json.dumps(rows,ensure_ascii=False,indent=2).encode()
    if kind=='ics':
        lines=['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//P3//Grants//EN']
        for g in rows:
            end=datetime.fromisoformat(g['end']).astimezone(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
            stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
            title=g['title'].replace(',','\\,').replace('\n',' ')
            lines+=['BEGIN:VEVENT','UID:'+g['id']+'@p3','DTSTAMP:'+stamp,'DTSTART:'+end,'SUMMARY:Deadline - '+title,'URL:'+g['url'],'DESCRIPTION:Checked '+g['checked']+' '+g['url'],'BEGIN:VALARM','TRIGGER:-P1D','ACTION:DISPLAY','DESCRIPTION:Deadline tomorrow','END:VALARM','END:VEVENT']
        return ('\r\n'.join(lines+['END:VCALENDAR'])+'\r\n').encode()
    if kind=='pdf':
        doc=FPDF()
        doc.add_font('Sans',fname=os.getenv('FONT','/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'))
        for g in rows:
            doc.add_page()
            for k,v in g.items():
                if k in ('evidence','id'):continue
                doc.set_font('Sans',size=16 if k=='title' else 10)
                doc.multi_cell(0,7,k.upper()+'   '+str(v).lstrip('🔴🟡🟠⚪ '),new_x='LMARGIN')
        return bytes(doc.output())
    df=pd.DataFrame(rows).drop(columns=['evidence'],errors='ignore')
    for col in df:
        df[col]=df[col].map(lambda v:"'"+v if isinstance(v,str) and v.startswith(('=','+','-','@')) else v)
    if kind=='csv':return df.to_csv(index=False).encode('utf-8-sig')
    buffer=io.BytesIO();df.to_excel(buffer,index=False);return buffer.getvalue()

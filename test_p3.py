import collect
import unittest, json
from unittest.mock import patch
from collect import *
from engine import rank
from reports import export
PROFILE=dict(idea='AI for life sciences',role='Startup',host='Unknown',stage='',amount=0,purpose='',place='')
class TestP3(unittest.TestCase):
    def setUp(self):
        self.sample=json.loads(Path('snapshot.json').read_text())
        frozen=dt.datetime.fromisoformat(max(x['checked'] for x in self.sample))
        clock=patch('collect.now',return_value=frozen)
        clock.start();self.addCleanup(clock.stop)
    def test_eligibility(self):
        r=rank(PROFILE,self.sample)
        self.assertTrue(r[0]['status'].startswith('🔴'))
        self.assertTrue(all(0<=x['score']<=100 for x in r))
    def test_expiry(self):
        self.assertFalse(active(dict(self.sample[0],end=collect.now().isoformat())))
        self.assertFalse(active(dict(self.sample[0],checked=(collect.now()-dt.timedelta(days=2)).isoformat())))
    def test_export(self):
        for kind in ['xlsx','csv','pdf','json','ics']:
            self.assertGreater(len(export(rank(PROFILE,self.sample),kind)),100)
    def test_pdf_and_ocr(self):
        doc=pymupdf.open()
        page=doc.new_page()
        page.insert_text((40,60),'Evidence for the official research call and eligibility',fontsize=18)
        image=page.get_pixmap().tobytes('png')
        page=doc.new_page()
        page.insert_image(page.rect,stream=image)
        result=list(pages(doc.tobytes()))
        self.assertTrue(all('research' in x for x in result))
    def test_tables(self):
        for agency in ['DST','DBT']:
            html='<table><tr><td><a href="/notice">Parser test only</a></td><td>10/03/2020</td><td>12/03/2020</td></tr></table>'
            self.assertEqual(next(table(agency,html))['end'][:10],'2020-03-12')
    def test_dashboard(self):
        from streamlit.testing.v1 import AppTest
        app=AppTest.from_file('app.py',default_timeout=45).run()
        app.text_area[0].set_value(PROFILE['idea'])
        app.selectbox[0].select('Startup')
        app.button[0].click().run()
        self.assertFalse(app.exception)
if __name__=='__main__':unittest.main()

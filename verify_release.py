"""Offline reproducible release verification: Python, PyMuPDF, Pillow, NumPy, OpenCV, Playwright and Chromium."""
from pathlib import Path
from zipfile import ZipFile
import base64, functools, hashlib, http.server, io, json, re, threading
import fitz, cv2, numpy as np
from PIL import Image
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parent
HTML=ROOT/'workbook_adventure.html'; PDF=ROOT/'2027_workbook_print.pdf'; DOCX=next(ROOT.glob('*.docx'))
URL='https://knishiura777-dotcom.github.io/d/workbook_adventure.html'
S=HTML.read_text(); CH=json.loads(re.search(r'const CH=(.*?);\n',S)[1]); PAGES=json.loads(re.search(r'const PAGES=(.*?);\n',S)[1]); PN=json.loads(re.search(r'const PAGE_NAMES=(.*?);',S)[1]); results=[]
def check(n,v):
 results.append({'test':n,'pass':bool(v)})
 if not v: print('FAIL:',n,flush=True)
check('6 chapters and 138 scenes',len(CH)==6 and sum(len(c['steps']) for c in CH)==138)
check('36 page images and names',len(PAGES)==36 and set(PN)=={str(i) for i in range(1,37)})
check('all scene reference pages within chapter',all(c['start']<=s['page']<=c['end'] for c in CH for s in c['steps']))
check('all workbook task pages within chapter',all(c['start']<=p<=c['end'] for c in CH for p in c['workpages']))
check('embedded PDF identical',base64.b64decode(re.search(r'const PDF64="([^"]+)";',S)[1])==PDF.read_bytes())
check('stable filename and no old address',HTML.name=='workbook_adventure.html' and 'workbook_adventure_v0.4_personas.html' not in S)
check('meta version 0.6.6','<meta name="app-version" content="0.6.6">' in S)
with ZipFile(DOCX) as z:
 check('DOCX integrity',z.testzip() is None)
 check('DOCX all links updated',not any(b'workbook_adventure_v0.4_personas.html' in z.read(n) for n in z.namelist() if n.endswith(('.xml','.rels'))) and URL.encode() in z.read('word/_rels/document.xml.rels'))
 from lxml import etree
 ns={'wp':'http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing','a':'http://schemas.openxmlformats.org/drawingml/2006/main','r':'http://schemas.openxmlformats.org/officeDocument/2006/relationships'}
 root=etree.fromstring(z.read('word/document.xml')); panel=root.xpath('//wp:anchor[wp:docPr[@name="Web app QR"]]',namespaces=ns)[0];rid=panel.xpath('.//a:blip/@r:embed',namespaces=ns)[0];rels=etree.fromstring(z.read('word/_rels/document.xml.rels')); target=next(r.get('Target') for r in rels if r.get('Id')==rid);cover_media=target.rsplit('/',1)[-1]
 for media,rect in [(cover_media,None),('image36.png',None)]:
  im=Image.open(io.BytesIO(z.read('word/media/'+media))).convert('RGB'); im=im.crop(rect) if rect else im
  check('DOCX QR '+media,cv2.QRCodeDetector().detectAndDecode(np.array(im))[0]==URL)
 for i,x in enumerate([140,450,760]):
  im=Image.open(io.BytesIO(z.read('word/media/image27.png'))).convert('RGB').crop((x,1240,x+160,1420)); a=cv2.resize(np.array(im),None,fx=3,fy=3,interpolation=cv2.INTER_NEAREST)
  check('DOCX support QR '+str(i+1),cv2.QRCodeDetector().detectAndDecode(a)[0]==['https://www.mgu.ac.jp/campus/support/soudan/','https://www.mgu.ac.jp/campus/support/shien/','https://www.mgu.ac.jp/campus/health/'][i])
with fitz.open(PDF) as pdf:
 check('PDF 36 A4 pages',len(pdf)==36 and all(abs(p.rect.width-595.3)<1 and abs(p.rect.height-841.9)<1 for p in pdf))
 check('p36 colophon and university submission confirmation',all(v in pdf[-1].get_text() for v in ['奥付','提出確認（大学記入欄）','提出確認日','検印','学生は記入不要']) and all(v not in pdf[-1].get_text() for v in ['クラス担任','保護者']))
 check('p36 viewer label includes university submission field','提出確認（大学記入欄）' in PN['36'])
 links=[l.get('uri','') for p in pdf for l in p.get_links()];check('4 PDF app hyperlinks including clickable cover',links.count(URL)==4 and any(l.get('uri')==URL for l in pdf[0].get_links()) and not any('workbook_adventure_v0.4_personas.html' in l for l in links))
 for pg,rect in [(1,fitz.Rect(360,110,540,338)),(3,fitz.Rect(441,625,542,725))]:
  pix=pdf[pg-1].get_pixmap(matrix=fitz.Matrix(4,4),clip=rect);a=np.frombuffer(pix.samples,np.uint8).reshape(pix.height,pix.width,pix.n)
  check('PDF QR page '+str(pg),cv2.QRCodeDetector().detectAndDecode(a)[0]==URL)
  im=Image.open(io.BytesIO(base64.b64decode(PAGES[pg-1]))).convert('RGB');a=np.array(im.crop(tuple(int(v*2) for v in rect)))
  check('app image QR page '+str(pg),cv2.QRCodeDetector().detectAndDecode(a)[0]==URL)
 for i,p in enumerate(pdf):
  im=Image.open(io.BytesIO(base64.b64decode(PAGES[i])));pix=p.get_pixmap(matrix=fitz.Matrix(2,2),alpha=False);b=np.frombuffer(pix.samples,np.uint8).reshape(pix.height,pix.width,3).astype(np.int16);a=np.array(im.convert('RGB'),dtype=np.int16)
  check(f'app page {i+1} matches current PDF render (MAE < 2)',a.shape==b.shape and np.mean(np.abs(a-b))<2)
print('Static checks:',sum(x['pass'] for x in results),'/',len(results),flush=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*args):pass
server=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Quiet,directory=str(ROOT)));threading.Thread(target=server.serve_forever,daemon=True).start()
base=f'http://127.0.0.1:{server.server_port}/';errors=[]
try:
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox','--disable-dev-shm-usage']);ctx=browser.new_context(viewport={'width':1280,'height':900},accept_downloads=True);page=ctx.new_page();page.on('pageerror',lambda e:errors.append(str(e)));page.set_default_timeout(5000);page.set_content('<script>window.__testStore={};Object.defineProperty(window,"localStorage",{value:{getItem:k=>window.__testStore[k]??null,setItem:(k,v)=>window.__testStore[k]=String(v),removeItem:k=>delete window.__testStore[k]}});</script>'+S,wait_until='load');page.wait_for_selector('#start')
  check('home version labels',page.locator('[data-app-version]').all_text_contents()==['Ver.0.6.6','Ver.0.6.6']);check('6 chapter cards',page.locator('[data-ch]').count()==6)
  page.screenshot(path=str(ROOT/'preview_home.png'),full_page=True)
  page.locator('#openBookHome').click();check('home workbook opens cover',page.locator('#pgSelect').input_value()=='1');page.screenshot(path=str(ROOT/'preview_cover.png'));page.locator('#bookGuide').click();check('cover guide button opens p3',page.locator('#pgSelect').input_value()=='3');page.locator('#closeModal').click();page.locator('#openBookGuide').click();check('home guide opens p3',page.locator('#pgSelect').input_value()=='3');page.locator('#closeModal').click();page.locator('#pdfTop').click();check('top workbook opens cover',page.locator('#pgSelect').input_value()=='1');page.locator('#closeModal').click()
  page.locator('#history').click();check('history displays 0.6.2–0.6.6',all('Ver.'+v in page.locator('#modalInner').inner_text() for v in ['0.6.2','0.6.3','0.6.4','0.6.5','0.6.6']));page.screenshot(path=str(ROOT/'preview_history.png'));page.keyboard.press('Escape');check('history close and restore focus',page.locator('#modal').is_hidden() and page.evaluate('document.activeElement.id')=='history')
  page.locator('#about').click();check('about no obsolete stamp requirement','確認印' not in page.locator('#modalInner').inner_text());page.locator('#closeModal').click()
  page.locator('#meetCast').click();check('3 character cards',page.locator('.persona-card').count()==3);page.locator('#castStart').click();check('start chapter',page.locator('.speech').is_visible())
  # Trigger actual DOM click handlers throughout the complete story, including every possible choice.
  rr=page.evaluate('''()=>{let r=[];const t=(test,pass)=>r.push({test,pass:!!pass});for(let ci=0;ci<CH.length;ci++){const c=CH[ci];openChapter(ci,true);for(let si=0;si<c.steps.length;si++){const s=c.steps[si],prefix=`chapter ${ci+1} scene ${si+1}`;t(prefix+' text and quotation',document.querySelector('.speech').textContent===formatSpeech(s.text,s.speaker)&&document.querySelector('.speaker').textContent===s.speaker);$('sourcePage').click();t(prefix+' source page',$('pgSelect').value===String(s.page)&&!!$('pageView').querySelector('img'));$('backToStory').click();if(s.options){t(prefix+' waits for answer',$('next').disabled);for(let j=0;j<s.options.length;j++){document.querySelector(`[data-opt="${j}"]`).click();t(prefix+' choice '+(j+1),document.querySelector('.response').textContent.includes(formatSpeech(s.options[j].reply,'先生'))&&!$('next').disabled)}}$('next').click()}t('chapter '+(ci+1)+' complete',document.querySelector('.completion-panel')!==null);for(let p of c.workpages){document.querySelector(`[data-page="${p}"]`).click();t('chapter '+(ci+1)+' task p'+p,$('pgSelect').value===String(p));$('backToStory').click()}}t('all chapters complete',saved.done.length===6);return r}''');results.extend(rr);print('Story checks:',sum(x['pass'] for x in rr),'/',len(rr),flush=True)
  page.evaluate('home()');page.locator('#pdfTop').click();page.locator('#pgSelect').select_option('1');check('first page previous disabled',page.locator('#prevPg').is_disabled())
  for i in range(1,37):
   page.locator('#pgSelect').select_option(str(i));page.locator('#pageView img').evaluate('(el)=>el.decode()');check(f'viewer page {i}',page.locator('#pgSelect').input_value()==str(i) and page.locator('#pageView img').evaluate('(el)=>el.naturalWidth>0'))
  check('last page title and next disabled','参考文献・奥付・提出確認（大学記入欄）' in page.locator('#modalInner').inner_text() and page.locator('#nextPg').is_disabled())
  page.locator('#prevPg').click();check('previous page focus',page.locator('#pgSelect').input_value()=='35' and page.evaluate('document.activeElement.id')=='prevPg');page.locator('#nextPg').click();check('next page boundary focus',page.locator('#pgSelect').input_value()=='36' and page.evaluate('document.activeElement.id')=='pgSelect')
  page.locator('#zoomPage').click();check('zoom on',page.locator('#pageView').evaluate('(el)=>el.classList.contains("zoomed")'));page.locator('#zoomPage').click();check('zoom off',not page.locator('#pageView').evaluate('(el)=>el.classList.contains("zoomed")'));page.screenshot(path=str(ROOT/'preview_page36.png'))
  with page.expect_download() as dl:page.locator('#downloadPDF').click()
  check('actual browser PDF download identical',Path(dl.value.path()).read_bytes()==PDF.read_bytes());page.locator('#closeModal').click()
  page.locator('#font').click();check('font toggle',page.locator('body').evaluate('(el)=>el.classList.contains("large")'));check('progress and font written to storage',page.evaluate('JSON.parse(localStorage.getItem(STORE)).done.length===6&&JSON.parse(localStorage.getItem(STORE)).large'))
  page.locator('#reset').click();page.locator('#closeModal').click();check('cancel reset',page.evaluate('saved.done.length===6'));page.locator('#reset').click();page.locator('#confirmReset').click();check('confirmed reset',page.evaluate('saved.done.length===0&&Object.keys(saved.pos).length===0'))
  page.evaluate('localStorage.setItem(STORE,JSON.stringify({done:[0,0,999],pos:{1:2,2:999},answers:{1:{999:2}},last:1,large:false}))');check('storage test fixture written',page.evaluate('JSON.parse(localStorage.getItem(STORE)).last===1'))
  page.evaluate('location.hash="section-06";routeHash()');check('section deep link',page.evaluate('active')==5);page.evaluate('location.hash="page-36";routeHash()');check('page deep link',page.locator('#pgSelect').input_value()=='36');page.locator('#closeModal').click()
  for width in [320,390,768,1280]:
   page.set_viewport_size({'width':width,'height':844 if width<768 else 900});page.evaluate('home()')
   for name,action in [('home',None),('cast','showCast(0)'),('scene','openChapter(1,true)'),('history','showHistory()'),('book','openPage(3)')]:
    if action:page.evaluate(action)
    check(f'{width}px {name} no horizontal document overflow',page.evaluate('document.documentElement.scrollWidth <= innerWidth+1'))
    if width==390 and name in ['home','scene','history']:page.screenshot(path=str(ROOT/f'preview_mobile_{name}.png'),full_page=name=='home')
    if name in ['history','book']:page.evaluate('closeModal()')
  check('no browser JS errors',not errors);ctx.close();browser.close()
except Exception as e:
 import traceback;traceback.print_exc();check('browser suite finished',False);errors.append(str(e))
finally:
 server.shutdown();res={'version':'0.6.6','environment':'Chromium set_content; storage test double; no live URL navigation','total':len(results),'passed':sum(x['pass'] for x in results),'failed':[x['test'] for x in results if not x['pass']],'browser_errors':errors,'pdf_sha256':hashlib.sha256(PDF.read_bytes()).hexdigest(),'html_sha256':hashlib.sha256(HTML.read_bytes()).hexdigest(),'tests':results};(ROOT/'test_results.json').write_text(json.dumps(res,ensure_ascii=False,indent=2));print(json.dumps({k:v for k,v in res.items() if k!='tests'},ensure_ascii=False,indent=2),flush=True)

import sys,os,json,threading,http.server,functools
from playwright.sync_api import sync_playwright
WEB=os.path.abspath(sys.argv[1]);OUT=sys.argv[2]
class Q(http.server.SimpleHTTPRequestHandler):
    def __init__(s,*a,**k):super().__init__(*a,directory=WEB,**k)
    def log_message(self,*a):pass
srv=http.server.ThreadingHTTPServer(('127.0.0.1',0),Q);PORT=srv.server_address[1]
threading.Thread(target=srv.serve_forever,daemon=True).start()
URL=f'http://127.0.0.1:{PORT}/index.html';res=[]
def rec(n,ok,d=''):res.append({'name':n,'status':'PASS' if ok else 'FAIL','detail':str(d)[:300]});print(('PASS' if ok else 'FAIL'),n,d)
def keys(p):return p.evaluate("Object.keys(localStorage).sort()")
def seed(p):
    p.evaluate("""()=>{db.draft['0']={i:0,n:0,a:['тест 1','тест2','тест3'],checks:[]};save();
      localStorage.setItem(BACKUP_KEY+'import-1-x',JSON.stringify({log:[],draft:{},study:{}}))}""")
with sync_playwright() as pw:
    b=pw.chromium.launch(channel='chrome');errs=[]
    c=b.new_context(accept_downloads=True);p=c.new_page();p.on('pageerror',lambda e:errs.append(str(e)))
    p.goto(URL);p.wait_for_function('lockHeld===true');seed(p);k0=keys(p)
    rec('F0 передумова: є стан і захисна копія','pitchLab1' in k0 and len(k0)==2,k0)
    p.evaluate('portfolio()')
    rec('F1 у «Портфоліо» є розділ «Завершення курсу» і кнопка',p.get_by_role('button',name='Завершити курс і очистити дані').count()==1)
    msgs=[]
    def dismiss(d):msgs.append(d.message);d.dismiss()
    p.once('dialog',dismiss);p.get_by_role('button',name='Завершити курс і очистити дані').click();p.wait_for_timeout(300)
    rec('F2 скасування нічого не видаляє',keys(p)==k0,keys(p))
    rec('F3 без резервної копії попередження про неї',msgs and msgs[0].startswith('Ви ще не завантажили резервну копію'),msgs)
    with p.expect_download() as dl:p.get_by_role('button',name='Завантажити резервну копію').click()
    path=dl.value.path();bk=json.load(open(path))
    rec('F4 резервна копія містить відповіді',bk['state']['draft']['0']['a'][0]=='тест 1')
    msgs.clear()
    def accept(d):msgs.append(d.message);d.accept()
    p.once('dialog',accept)
    with p.expect_navigation():p.get_by_role('button',name='Завершити курс і очистити дані').click()
    p.wait_for_load_state()
    rec('F5 після резервної копії підтвердження без зайвого попередження',msgs and msgs[0].startswith('Буде видалено'),msgs)
    rec('F6 стан і захисні копії видалено',not [k for k in keys(p) if k.startswith('pitchLab1')],keys(p))
    rec('F7 після перезавантаження показано повідомлення',('очищено' in p.locator('#warn').inner_text()),p.locator('#warn').inner_text())
    rec('F8 курс починається з чистого аркуша',p.evaluate("JSON.stringify(db.draft)")=='{}')
    p.reload();rec('F9 повідомлення не повторюється',('очищено' not in p.locator('#warn').inner_text()))
    p.once('dialog',lambda d:d.accept());p.evaluate('portfolio()');p.set_input_files('input[type=file]',path);p.wait_for_timeout(500)
    p.evaluate('portfolio()') if False else None
    rec('F10 відновлення з резервної копії повертає відповіді',p.evaluate("db.draft['0']&&db.draft['0'].a[0]")=='тест 1',p.evaluate("JSON.stringify(db.draft)"))
    # two tabs
    p2=c.new_page();p2.goto(URL);p2.wait_for_timeout(500);k1=keys(p2)
    p2.evaluate('portfolio()');n=[]
    p2.on('dialog',lambda d:(n.append(d.message),d.accept()))
    p2.get_by_role('button',name='Завершити курс і очистити дані').click();p2.wait_for_timeout(500)
    rec('F11 друга вкладка не очищує дані, поки відкрита перша',keys(p2)==k1 and not n,(keys(p2),n,p2.locator('#warn').inner_text()))
    rec('F12 помилок JavaScript немає',not errs,errs)
    b.close()
json.dump({'browser':'Google Chrome','results':res},open(OUT,'w'),ensure_ascii=False,indent=1)
print(sum(r['status']=='PASS' for r in res),'/',len(res))

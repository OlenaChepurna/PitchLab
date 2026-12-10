import sys,os,json,threading,http.server
from playwright.sync_api import sync_playwright
WEB=os.path.abspath(sys.argv[1]);OUT=sys.argv[2]
class Q(http.server.SimpleHTTPRequestHandler):
    def __init__(s,*a,**k):super().__init__(*a,directory=WEB,**k)
    def log_message(self,*a):pass
srv=http.server.ThreadingHTTPServer(('127.0.0.1',0),Q);threading.Thread(target=srv.serve_forever,daemon=True).start()
URL=f'http://127.0.0.1:{srv.server_address[1]}/index.html';res=[]
def rec(n,ok,d=''):res.append({'name':n,'status':'PASS' if ok else 'FAIL','detail':str(d)[:300]});print(('PASS' if ok else 'FAIL'),n,d if not ok else '')
LS="Object.keys(localStorage).sort()";SS="Object.keys(sessionStorage).sort()"
def ready(p):p.wait_for_function('lockHeld===true||blocked===true')
def type1(p,txt):p.evaluate("t=>{start(0);d.a[0]=t;save()}",txt)
with sync_playwright() as pw:
    b=pw.chromium.launch(channel='chrome');errs=[]
    c=b.new_context(accept_downloads=True);p=c.new_page();p.on('pageerror',lambda e:errs.append(str(e)))
    p.goto(URL);ready(p)
    rec('M1 перший запуск: екран вибору режиму',p.locator('h1').inner_text()=='Де ви працюєте з курсом?')
    p.get_by_role('button',name='Мій пристрій').click()
    rec('M2 «Мій пристрій»: головна, режим own, без банера',p.evaluate("localStorage.getItem('pitchLab1.mode')")=='own' and p.locator('p.strip[role=note]').count()==0 and 'Комунікація' in p.locator('h1').inner_text())
    type1(p,'own-1');p2=c.new_page();p2.goto(URL);p2.wait_for_timeout(400)
    rec('M3 «Мій пристрій»: дані видно в новій вкладці',p2.evaluate("db.draft['0']&&db.draft['0'].a[0]")=='own-1');p2.close()
    # M4 existing user without flag: no choice screen
    c2=b.new_context();q=c2.new_page();q.goto(URL);ready(q);q.evaluate("()=>{localStorage.setItem('pitchLab1',JSON.stringify({log:[],draft:{},study:{0:{w0:'old'}}}))}");q.reload();ready(q)
    rec('M4 наявний користувач без режиму: вибір не показується',q.locator('h1').inner_text()!='Де ви працюєте з курсом?' and q.evaluate("localStorage.getItem('pitchLab1.mode')") is None);c2.close()
    # switch own -> shared
    p.evaluate('portfolio()');p.once('dialog',lambda d:d.accept())
    with p.expect_navigation():p.get_by_role('button',name='Перейти в режим «Спільний комп’ютер»').click()
    ready(p)
    rec('M5 перехід у «Спільний комп’ютер»: дані перенесено в сеанс, з пристрою прибрано',p.evaluate(LS)==['pitchLab1.mode'] and p.evaluate("db.draft['0']&&db.draft['0'].a[0]")=='own-1',(p.evaluate(LS),p.evaluate(SS)))
    rec('M6 банер «Спільний комп’ютер» видно',p.locator('p.strip[role=note]').count()==1)
    type1(p,'shared-1')
    rec('M7 у спільному режимі нічого не пишеться на пристрій',p.evaluate(LS)==['pitchLab1.mode'] and 'pitchLab1' in p.evaluate(SS))
    dlg=[];p.once('dialog',lambda d:(dlg.append(d.type),d.accept()))
    p.reload();ready(p)
    rec('M8 перезавантаження: попередження перед виходом і дані на місці',dlg==['beforeunload'] and p.evaluate("db.draft['0'].a[0]")=='shared-1',dlg)
    dl=[];p.on('dialog',lambda d:(dl.append(d.type),d.dismiss()))
    p.close(run_before_unload=True);p.wait_for_timeout(500)
    rec('M9 закриття вікна з даними: браузер питає підтвердження',dl==['beforeunload'],dl)
    p.close()
    p=c.new_page();p.on('pageerror',lambda e:errs.append(str(e)));p.goto(URL);ready(p)
    rec('M10 після закриття вікна робіт немає, вибору режиму не питає',p.evaluate("JSON.stringify(db.draft)")=='{}' and p.locator('h1').inner_text()!='Де ви працюєте з курсом?' and p.locator('p.strip[role=note]').count()==1)
    type1(p,'shared-2')
    p.evaluate('portfolio()')
    with p.expect_download() as d:p.get_by_role('button',name='Завантажити резервну копію').click()
    path=d.value.path()
    p.once('dialog',lambda d:d.accept())
    with p.expect_navigation():p.get_by_role('button',name='Завершити курс і очистити дані').click()
    ready(p)
    rec('M11 «Завершити курс» у спільному режимі очищує сеанс',not [k for k in p.evaluate(SS) if k.startswith('pitchLab1.') and k!='pitchLab1.cleared' or k=='pitchLab1'] and p.evaluate("JSON.stringify(db.draft)")=='{}',p.evaluate(SS))
    p.evaluate('portfolio()');p.once('dialog',lambda d:d.accept());p.set_input_files('#restoreFile',path);p.wait_for_timeout(500)
    rec('M12 відновлення з резервної копії у спільному режимі',p.evaluate("db.draft['0']&&db.draft['0'].a[0]")=='shared-2')
    p.evaluate('portfolio()');p.once('dialog',lambda d:d.accept())
    with p.expect_navigation():p.get_by_role('button',name='Перейти в режим «Мій пристрій»').click()
    ready(p)
    rec('M13 перехід у «Мій пристрій»: дані на пристрої, сеанс порожній',p.evaluate("localStorage.getItem('pitchLab1.mode')")=='own' and 'pitchLab1' in p.evaluate(LS) and 'pitchLab1' not in p.evaluate(SS) and p.locator('p.strip[role=note]').count()==0)
    p.close();p=c.new_page();p.goto(URL);ready(p)
    rec('M14 «Мій пристрій»: після закриття дані лишаються',p.evaluate("db.draft['0']&&db.draft['0'].a[0]")=='shared-2')
    # second tab blocked from switching
    p2=c.new_page();p2.goto(URL);p2.wait_for_timeout(400);p2.evaluate('portfolio()');n=[]
    p2.on('dialog',lambda d:(n.append(d.message),d.accept()))
    p2.get_by_role('button',name='Перейти в режим «Спільний комп’ютер»').click();p2.wait_for_timeout(300)
    rec('M15 друга вкладка не змінює режим',not n and p2.evaluate("localStorage.getItem('pitchLab1.mode')")=='own')
    rec('M16 помилок JavaScript немає',not errs,errs)
    b.close()
json.dump({'browser':'Google Chrome','results':res},open(OUT,'w'),ensure_ascii=False,indent=1)
print(sum(r['status']=='PASS' for r in res),'/',len(res))

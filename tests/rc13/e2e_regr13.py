"""PitchLab E2E tests in real Google Chrome (Playwright). Usage: python3 -I e2e.py <web_dir> <out_json> [label]"""
import sys, json, time, threading, os, http.server, functools, socketserver, pathlib, re
from playwright.sync_api import sync_playwright

WEB = os.path.abspath(sys.argv[1]); OUT = sys.argv[2]; LABEL = sys.argv[3] if len(sys.argv) > 3 else ''
PORT = 8765 + (hash(WEB) % 200)

class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = socketserver.TCPServer(('127.0.0.1', 0), functools.partial(Q, directory=WEB)); PORT = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f'http://127.0.0.1:{PORT}/index.html'
results = []

def rec(name, ok, detail=''):
    results.append({'name': name, 'status': 'PASS' if ok else 'FAIL', 'detail': str(detail)[:600]})
    print(('PASS ' if ok else 'FAIL ') + name + ' :: ' + str(detail)[:300], flush=True)

NO_LOCKS = "Object.defineProperty(Navigator.prototype,'locks',{get(){return undefined},configurable:true});"

def new_ctx(b, init=None, **kw):
    c = b.new_context(accept_downloads=True, **kw)
    if init: c.add_init_script(init)
    return c

def page(c, errs=None, url=URL):
    p = c.new_page()
    p.on('dialog', lambda d: d.accept())
    if errs is not None:
        p.on('pageerror', lambda e: errs.append('pageerror: ' + str(e)))
        p.on('console', lambda m: errs.append('console.' + m.type + ': ' + m.text) if m.type in ('error', 'warning') else None)
    p.goto(url); p.wait_for_timeout(300)
    return p

def ls(p):
    return p.evaluate("()=>{let o={};for(let i=0;i<localStorage.length;i++){let k=localStorage.key(i);o[k]=localStorage.getItem(k)};return o}")

def warn(p): return p.evaluate("document.querySelector('#warn').textContent")

def type_w0(p, module, text):
    p.evaluate(f"unit({module},2)"); p.wait_for_timeout(100)
    ta = p.locator('main textarea').first
    ta.fill(text); p.wait_for_timeout(100)

def run(b):
    # E1 load, console, network
    c = new_ctx(b); errs = []; reqs = []
    c.on('request', lambda r: reqs.append(r.url[:80]))
    p = page(c, errs)
    for fn in ['home()', 'library()', 'portfolio()', 'historyView()', 'unit(2,0)', 'guide(0)', 'start(0)']:
        p.evaluate(fn); p.wait_for_timeout(150)
    ext = [u for u in reqs if not u.startswith(f'http://127.0.0.1:{PORT}/index.html') and not u.startswith('data:') and not u.startswith('blob:')]
    rec('E1 завантаження і навігація без помилок JS і порушень CSP', not [e for e in errs if ('pageerror' in e or 'console.error' in e or 'Content Security' in e) and 'favicon' not in e and '404' not in e], errs[:5])
    rec('E1 відсутні зовнішні мережеві запити', not ext, ext[:5])
    rec('E1 Web Locks: перша вкладка отримала блокування', p.evaluate('lockHeld') is True, p.evaluate('[lockHeld,blocked]'))
    c.close()

    # E2 two tabs with real Web Locks
    c = new_ctx(b); a = page(c); bb = page(c)
    type_w0(a, 0, 'TAB_A'); type_w0(bb, 1, 'TAB_B')
    st = ls(a); prim = json.loads(st.get('pitchLab1', '{}'))
    rec_b = [k for k, v in st.items() if 'recovery' in k and 'TAB_B' in v]
    rec('E2 дві вкладки (Web Locks): зміна A у основному стані', prim.get('study', {}).get('0', {}).get('w0') == 'TAB_A', prim.get('study'))
    rec('E2 дві вкладки: зміна B збережена у захисній копії і вкладку B попереджено', bool(rec_b) and ('іншій' in warn(bb).lower() or 'інша' in warn(bb).lower()), (rec_b, warn(bb)))
    c.close()

    # E3 fallback without Web Locks
    c = new_ctx(b, NO_LOCKS); a = page(c); bb = page(c)
    type_w0(a, 0, 'FA'); type_w0(bb, 1, 'FB')
    st = ls(a); prim = json.loads(st.get('pitchLab1', '{}'))
    ok = prim.get('study', {}).get('0', {}).get('w0') == 'FA' and any('FB' in v for k, v in st.items() if 'recovery' in k)
    rec('E3 fallback без Web Locks: основний стан A не перезаписано, B у захисній копії', ok, (prim.get('study'), warn(bb)))
    c.close()

    # E4 recovery copies accumulation (fallback) and quota
    c = new_ctx(b, NO_LOCKS)
    big = 'Ж' * 99000
    p = page(c); p.evaluate(f"put(0,'w0','{big}');put(0,'w1','{big}');put(0,'w2','{big}')"); p.close()
    n_ok = 0; first_fail = None
    for s in range(40):
        p = page(c); p.evaluate(f"put(1,'w0','session {s}')"); w = warn(p)
        st = ls(p)
        saved = json.loads(st['pitchLab1'])['study'].get('1', {}).get('w0') == f'session {s}'
        p.close()
        if saved: n_ok += 1
        elif first_fail is None: first_fail = (s, w); break
    p = page(c); keys = [k for k in ls(p) if 'recovery' in k]; p.close(); c.close()
    rec('E4 fallback: захисні копії не накопичуються до відмови збереження', first_fail is None and len(keys) <= 12,
        f'успішних сеансів {n_ok}; перша відмова {first_fail}; ключів копій {len(keys)}')

    # E4b same with Web Locks, second tab opened in each session
    c = new_ctx(b)
    p = page(c); p.evaluate(f"put(0,'w0','{big}');put(0,'w1','{big}');put(0,'w2','{big}')")
    first_fail = None
    for s in range(30):
        q = page(c); q.evaluate(f"put(1,'w0','tab {s}')"); q.close()
        p.evaluate(f"put(2,'w0','main {s}')")
        if json.loads(ls(p)['pitchLab1'])['study'].get('2', {}).get('w0') != f'main {s}':
            first_fail = (s, warn(p)); break
    keys = [k for k in ls(p) if 'recovery' in k]; c.close()
    rec('E4b Web Locks: другі вкладки не вичерпують сховище основної', first_fail is None, f'перша відмова {first_fail}; ключів {len(keys)}')

    # E5 corrupt / foreign state
    for raw in ['{}', '[]', 'broken', '{"log":[],"draft":{},"study":{"0":{"w0":"keep me","extra":1}}}']:
        c = new_ctx(b); p = page(c)
        p.evaluate("r=>localStorage.setItem('pitchLab1',r)", raw); p.reload(); p.wait_for_timeout(300)
        w1 = warn(p)
        p.evaluate('portfolio()'); p.wait_for_timeout(100)
        bt = p.get_by_text('Відновити придатні записи й продовжити')
        if bt.count(): bt.click(); p.wait_for_timeout(300)
        type_w0(p, 3, 'after corrupt'); p.reload(); p.wait_for_timeout(300)
        persisted = p.evaluate("db.study?.[3]?.w0")
        orig_kept = any(v == raw for k, v in ls(p).items() if 'corrupt' in k or 'before' in k) or ls(p).get('pitchLab1') == raw
        salvage = p.evaluate("db.study?.[0]?.w0")
        rec(f'E5 пошкоджений стан {raw[:20]!r}: запуск, оригінал збережено', bool(w1) and orig_kept, w1)
        rec(f'E5 пошкоджений стан {raw[:20]!r}: можна продовжити роботу без резервної копії', persisted == 'after corrupt',
            f'після перезавантаження нові записи: {persisted!r}; придатні старі записи: {salvage!r}')
        c.close()

    # E6 calculator via UI
    c = new_ctx(b); p = page(c); p.evaluate('unit(2,0)'); p.wait_for_timeout(200)
    out = p.locator('#out').inner_text()
    rec('E6 калькулятор: контрольний приклад 600 000 / 100 000 / 20 % / 20 %', all(x in out.replace(' ', ' ') for x in ['600 000', '100 000', 'ROSI 20 %', 'ROI 20 %']), out)
    inputs = p.locator('input[type=number]')
    cases_ = [(['1e13', '0', '1', '1'], None), (['1', '0', '0', '1'], None), (['', '0', '1', '1'], None), (['-5', '0', '1', '1'], None),
              (['900000', '500000', '500000', '400000'], 'ROSI -20 %'), (['1000000000000', '0', '0.01', '0'], 'ROSI')]
    for vals, exp in cases_:
        for j, v in enumerate(vals): inputs.nth(j).fill(v)
        p.wait_for_timeout(50); o = p.locator('#out').inner_text().replace(' ', ' ')
        good = ('Вкажіть коректні' in o) if exp is None else (exp in o and '∞' not in o and 'NaN' not in o)
        rec(f'E6 калькулятор UI {vals}', good, o)
    for j, v in enumerate(['900000', '300000', '500000', '600000']): inputs.nth(j).fill(v)
    p.reload(); p.wait_for_timeout(300); p.evaluate('unit(2,0)'); p.wait_for_timeout(100)
    rec('E6 калькулятор: значення зберігаються після перезавантаження', p.locator('#out').inner_text().replace(' ', ' ').count('20 %') == 2, p.locator('#out').inner_text())
    c.close()

    # E7 export / backup / import across profiles
    c = new_ctx(b); p = page(c); type_w0(p, 4, 'Мій запис <b>"x"</b>'); p.evaluate("start(1)"); p.locator('main textarea').fill('відповідь'); p.wait_for_timeout(100)
    p.evaluate('portfolio()'); p.wait_for_timeout(100)
    with p.expect_download() as d: p.get_by_text('Завантажити портфоліо TXT').click()
    txt = pathlib.Path(d.value.path()).read_text('utf-8-sig')
    rec('E7 TXT містить записи, фінансові входи і результати', 'Мій запис' in txt and 'ROSI 20 %' in txt and 'Очікувані втрати до заходу · 900000' in txt, txt[-300:])
    with p.expect_download() as d: p.get_by_text('Завантажити резервну копію').click()
    bpath = os.path.join(os.path.dirname(OUT), 'backup'+LABEL+'.json'); d.value.save_as(bpath); bjson = json.loads(pathlib.Path(bpath).read_text('utf-8'))
    rec('E7 резервна копія JSON з версією схеми', bjson.get('format') == 'PitchLab-backup' and bjson.get('schema') == 1, list(bjson))
    c.close()
    c = new_ctx(b); p = page(c); p.evaluate('portfolio()'); p.wait_for_timeout(100)
    p.locator('input[type=file]').set_input_files(bpath); p.wait_for_timeout(500)
    p.reload(); p.wait_for_timeout(300)
    rec('E7 відновлення з копії у чистому профілі зберігається після перезавантаження',
        p.evaluate("db.study?.[4]?.w0") == 'Мій запис <b>"x"</b>' and p.evaluate("db.draft?.[1]?.a?.[0]") == 'відповідь', warn(p))
    p.evaluate('unit(4,2)'); p.wait_for_timeout(100)
    rec('E7 відновлений HTML-подібний текст відображається як текст (без ін’єкції)', p.locator('main b:has-text("x")').count() == 0 and 'Мій запис <b>' in p.locator('main textarea').first.input_value(), '')
    c.close()

    # E7b Android-like: native bridge present, WebView without WebChromeClient -> confirm() returns false
    c = new_ctx(b, "window.PitchNative={save(n,t){window.__saved=t},openBackup(){},printPage(){}};window.confirm=()=>false;")
    p = page(c); p.evaluate("put(0,'w0','before')")
    payload = json.dumps({'format': 'PitchLab-backup', 'schema': 1, 'state': {'log': [], 'draft': {}, 'study': {'0': {'w0': 'restored'}}}})
    p.evaluate("t=>restoreBackupText(t)", payload); p.wait_for_timeout(200)
    st0, w0 = p.evaluate("db.study[0].w0"), warn(p)
    rec('E7b емуляція WebView без діалогів: дані не змінено і користувача повідомлено', st0 == 'before' and bool(w0), f"стан: {st0!r}; повідомлення: {w0!r}")
    c.close()
    # E7c WebView with WebChromeClient (RC6 native shell shows confirm dialog -> user taps "Так")
    c = new_ctx(b, "window.PitchNative={save(n,t){window.__saved=t},openBackup(){},printPage(){}};window.confirm=()=>true;")
    p = page(c); p.evaluate("put(0,'w0','before')"); p.evaluate("t=>restoreBackupText(t)", payload); p.wait_for_timeout(200)
    rec('E7c емуляція WebView з діалогом підтвердження: відновлення з копії через нативний шлях', p.evaluate("db.study[0].w0") == 'restored', warn(p))
    p.evaluate("downloadBackup()"); sv = p.evaluate("window.__saved")
    rec('E7c експорт резервної копії через нативний bridge містить валідний JSON', json.loads(sv).get('format') == 'PitchLab-backup', sv[:60])
    c.close()

    # E8 video
    c = new_ctx(b); p = page(c); p.evaluate('unit(0,0)'); p.wait_for_timeout(300)
    v = p.evaluate("""async()=>{const v=document.querySelector('video');await new Promise(r=>{if(v.readyState>=1)r();v.onloadedmetadata=r;v.onerror=r;setTimeout(r,5000)});
      let played=false;try{v.muted=true;await v.play();await new Promise(r=>setTimeout(r,700));played=v.currentTime>0;v.pause()}catch(e){played='err '+e}
      return {rs:v.readyState,dur:v.duration,w:v.videoWidth,h:v.videoHeight,err:v.error&&v.error.code,played}}""")
    rec('E8 вбудоване відео модуля 1 декодується і відтворюється', v['dur'] and v['dur'] > 5 and v['played'] is True, v)
    durs = []
    for k in range(5):
        p.evaluate(f'unit({k},0)'); p.wait_for_timeout(200)
        durs.append(p.evaluate("new Promise(r=>{const v=document.querySelector('video');if(v.readyState>=1)return r(v.duration);v.onloadedmetadata=()=>r(v.duration);v.onerror=()=>r('err');setTimeout(()=>r('timeout'),5000)})"))
    rec('E8 відео всіх п’яти модулів мають метадані', all(isinstance(x, (int, float)) and x > 5 for x in durs), durs)
    c.close()

    # E9 mobile layout
    c = new_ctx(b, viewport={'width': 360, 'height': 780}, device_scale_factor=2, is_mobile=True, has_touch=True)
    p = page(c); bad = []
    for fn in ['home()', 'library()', 'portfolio()', 'unit(2,0)', 'unit(0,3)', 'guide(9)', 'start(0)']:
        p.evaluate(fn); p.wait_for_timeout(120)
        sw = p.evaluate('[document.documentElement.scrollWidth,document.documentElement.clientWidth]')
        if sw[0] > sw[1] + 1: bad.append((fn, sw))
    p.evaluate('home()'); p.screenshot(path=os.path.join(os.path.dirname(OUT), f'mobile_home{LABEL}.png'))
    rec('E9 мобільний екран 360 px без горизонтального прокручування', not bad, bad)
    c.close()

    # E10 keyboard
    c = new_ctx(b); p = page(c); fwd = []; back = []
    for _ in range(4):
        p.keyboard.press('Tab'); fwd.append(p.evaluate("document.activeElement.textContent.trim().slice(0,20)"))
    p.evaluate("document.querySelector('main').focus()")
    for _ in range(4):
        p.keyboard.press('Shift+Tab'); back.append(p.evaluate("document.activeElement.textContent.trim().slice(0,20)"))
    rec('E10 клавіатура: Tab веде до вмісту, Shift+Tab до меню', any('Почати' in x or 'Мій пристрій' in x for x in fwd) and 'Спроби' in back and 'Курс' in back, (fwd, back))
    c.close()

    # E11 CSP / XSS surface: inject via restored backup field values in every rendered view
    c = new_ctx(b); p = page(c); errs = []
    p.on('dialog', lambda d: errs.append('dialog ' + d.message))
    x = '<img src=x onerror=alert(1)>\"\'><svg onload=alert(2)>'
    st = {'log': [{'i': 0, 'n': 3, 'a': [x, x, x], 'checks': [True], 'date': x}], 'draft': {'1': {'i': 1, 'n': 0, 'a': [x, '', ''], 'checks': []}},
          'study': {'0': {'w0': x, 'notes': x, 'edit': x}, 'tools': {'0': x}, 'guide0': {'rows': [{'0': x}]}, 'feedback': {'text': x}, 'calc': {'0': x}}}
    p.evaluate("s=>{localStorage.setItem('pitchLab1',JSON.stringify(s))}", st); p.reload(); p.wait_for_timeout(300)
    for fn in ['home()', 'historyView()', 'report(0)', 'start(1)', 'unit(0,0)', 'unit(0,1)', 'unit(0,2)', 'guide(0)', 'portfolio()', 'library()', 'unit(2,0)']:
        p.evaluate(fn); p.wait_for_timeout(120)
    imgs = p.evaluate("document.querySelectorAll('main img[src=x], main svg[onload]').length")
    rec('E11 користувацькі дані у всіх екранах не виконуються як HTML', not errs and imgs == 0, (errs, imgs))
    c.close()

    # E12 file:// origin (Windows launcher opens a local file in the default browser)
    c = new_ctx(b); p = page(c, url='file://' + os.path.join(WEB, 'index.html'))
    type_w0(p, 0, 'file-origin'); p.reload(); p.wait_for_timeout(300)
    rec('E12 file:// (сценарій Windows): збереження після перезавантаження і Web Locks', p.evaluate("db.study[0].w0") == 'file-origin' and p.evaluate('lockHeld') is True,
        p.evaluate("[isSecureContext,!!navigator.locks,lockHeld]"))
    c.close()

with sync_playwright() as pw:
    b = pw.chromium.launch(executable_path='/usr/bin/google-chrome', args=['--autoplay-policy=no-user-gesture-required'])
    ver = b.version
    try: run(b)
    finally: b.close(); srv.shutdown()
json.dump({'browser': 'Google Chrome ' + ver, 'results': results}, open(OUT, 'w'), ensure_ascii=False, indent=1)
print(sum(r['status'] == 'PASS' for r in results), '/', len(results))

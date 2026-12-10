"""PitchLab storage stress tests in real Google Chrome. Usage: python3 -I e2e_storage.py <web_dir> <out_json>"""
import sys, json, os, threading, http.server, functools, socketserver, pathlib
from playwright.sync_api import sync_playwright

WEB = os.path.abspath(sys.argv[1]); OUT = sys.argv[2]
PORT = 9100 + (sum(map(ord, WEB)) % 300)
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = socketserver.TCPServer(('127.0.0.1', 0), functools.partial(Q, directory=WEB)); PORT = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f'http://127.0.0.1:{PORT}/index.html'
NO_LOCKS = "Object.defineProperty(Navigator.prototype,'locks',{get(){return undefined},configurable:true});"
R = []
def rec(name, ok, detail=''):
    R.append({'name': name, 'status': 'PASS' if ok else 'FAIL', 'detail': str(detail)[:700]})
    print(('PASS ' if ok else 'FAIL ') + name + ' :: ' + str(detail)[:350], flush=True)

def ctx(b, locks=True):
    c = b.new_context(accept_downloads=True)
    if not locks: c.add_init_script(NO_LOCKS)
    return c
def page(c):
    p = c.new_page(); p.on('dialog', lambda d: d.accept()); p.goto(URL); p.wait_for_timeout(250); return p
def ls(p): return p.evaluate("()=>{let o={};for(let i=0;i<localStorage.length;i++){let k=localStorage.key(i);o[k]=localStorage.getItem(k)};return o}")
def copies(p): return {k: v for k, v in ls(p).items() if '.recovery.' in k}
def prim(p):
    try: return json.loads(ls(p).get('pitchLab1') or 'null')
    except Exception: return 'INVALID'
def warn(p): return p.evaluate("document.querySelector('#warn').textContent")
def put(p, m, f, v): p.evaluate("([m,f,v])=>put(m,f,v)", [m, f, v]); p.wait_for_timeout(30)
def fill_quota(p, unit=200000):
    """Fill storage with unique recovery-like entries until the next write of `unit` chars fails. Returns count."""
    return p.evaluate("""(unit)=>{let n=0;const pad='Ж'.repeat(unit);
      for(;;){try{localStorage.setItem('pitchLab1.rc5.recovery.s-1700000000'+String(n).padStart(3,'0')+'-fill',JSON.stringify({log:[],draft:{},study:{0:{w0:'fill'+n+pad}}}));n++}catch(e){break}}
      // top up with smaller pieces so very little room is left
      let m=0;for(const sz of [50000,10000,2000]){for(;;){try{localStorage.setItem('pitchLab1.rc5.recovery.s-1700000001'+String(m).padStart(3,'0')+'-top',JSON.stringify({log:[],draft:{},study:{0:{w0:'t'+m+'Ж'.repeat(sz)}}}));m++}catch(e){break}}}
      return n+m}""", unit)

def run(b):
    for locks in (True, False):
        mode = 'Web Locks' if locks else 'без Web Locks'
        # S1 unique conflict copy survives later sessions
        c = ctx(b, locks); a = page(c); bb = page(c)
        put(a, 0, 'w0', 'A1'); put(bb, 1, 'w0', 'UNSAVED_UNIQUE'); bb.close()
        for s in range(12):
            q = page(c); put(q, 2, 'w0', f'later {s}'); q.close()
        a.close(); p = page(c)
        kept = any('UNSAVED_UNIQUE' in v for v in copies(p).values())
        rec(f'S1 [{mode}] унікальна конфліктна копія зберігається після 12 сеансів', kept, f'копій: {len(copies(p))}')
        c.close()

        # S2 a second tab without own changes must not leave permanent copies
        c = ctx(b, locks); a = page(c)
        put(a, 0, 'w0', 'Ж' * 60000)
        for s in range(25):
            q = page(c); q.wait_for_timeout(50)
            put(a, 1, 'w0', f'main {s}'); q.wait_for_timeout(50); q.close()
        cur = ls(a)['pitchLab1']; mirror = sum(v == cur for v in copies(a).values()); n = len(copies(a)) - mirror; ok_main = prim(a)['study']['1']['w0'] == 'main 24'
        rec(f'S2 [{mode}] 25 відкритих і закритих других вкладок без змін не лишають постійних копій', n == 0 and ok_main, f'копій, відмінних від основного стану: {n}; дзеркальних копій поточного сеансу: {mirror}; основний стан актуальний: {ok_main}')
        c.close()

        # S3 interleaved real writes in two tabs: no typed value is lost
        c = ctx(b, locks); a = page(c); bb = page(c)
        for i in range(20):
            put(a, 0, 'w0', f'A{i}'); put(bb, 1, 'w0', f'B{i}')
        pr = prim(a); allv = json.dumps(pr, ensure_ascii=False) + ''.join(copies(a).values())
        okp = pr != 'INVALID' and pr is not None
        rec(f'S3 [{mode}] 20 переплетених записів у двох вкладках: останні значення A і B збережені', okp and '"A19"' in allv and '"B19"' in allv,
            f'основний: {pr["study"] if okp else pr}; копій: {len(copies(a))}; попередження B: {warn(bb)[:80]}')
        c.close()

        # S4 storage overflow: primary untouched, clear message, recovery via deleting a copy in the UI
        c = ctx(b, locks); a = page(c); put(a, 0, 'w0', 'BEFORE_OVERFLOW')
        nfill = fill_quota(a)
        before = ls(a)['pitchLab1']
        put(a, 0, 'w1', 'Ж' * 90000)
        after = ls(a)['pitchLab1']; w = warn(a)
        actionable = any(x in w for x in ['видал', 'звільн', 'місц'])
        rec(f'S4 [{mode}] переповнення: основний стан не пошкоджено, повідомлення пояснює дію', after == before and json.loads(after)['study']['0']['w0'] == 'BEFORE_OVERFLOW' and actionable,
            f'заповнювачів {nfill}; повідомлення: {w}')
        a.evaluate('portfolio()'); a.wait_for_timeout(150)
        dels = a.get_by_role('button', name='Видалити')
        for i in range(min(3, dels.count())):
            a.get_by_role('button', name='Видалити').first.click(); a.wait_for_timeout(100)
        put(a, 0, 'w1', 'Ж' * 90000 + 'X')
        ok2 = json.loads(ls(a)['pitchLab1'])['study']['0'].get('w1', '').endswith('X')
        rec(f'S4 [{mode}] після видалення копій у «Портфоліо» збереження відновлюється', ok2, warn(a))
        c.close()

    # S5 recovery copy export is byte-exact; deletion addresses the exact key even if the list changed
    c = ctx(b); a = page(c); bb = page(c); put(bb, 3, 'w0', 'EXPORT_ME «лапки» "q" \'s\''); bb.close()
    a.evaluate('portfolio()'); a.wait_for_timeout(150)
    raw = [v for k, v in copies(a).items() if 'EXPORT_ME' in v][0]
    with a.expect_download() as d: a.get_by_role('button', name='Завантажити', exact=True).first.click()
    path = os.path.join(os.path.dirname(OUT), 'rec_export.json'); d.value.save_as(path)
    rec('S5 завантаження захисної копії побайтово збігається зі сховищем', pathlib.Path(path).read_bytes().decode('utf-8').lstrip('﻿') == raw)
    target = [k for k in copies(a)][0]
    a.evaluate("()=>localStorage.setItem('pitchLab1.rc5.recovery.s-0000000000001-aaa','{\"log\":[],\"draft\":{},\"study\":{}}')")
    a.get_by_role('button', name='Видалити').first.click(); a.wait_for_timeout(150)
    left = set(copies(a))
    rec('S5 видалення після зміни списку стосується саме показаної копії', target not in left and 'pitchLab1.rc5.recovery.s-0000000000001-aaa' in left, left)
    c.close()

    # S6 import with no room for the pre-import copy is refused and leaves state intact
    c = ctx(b); a = page(c); put(a, 0, 'w0', 'KEEP'); fill_quota(a, 100000)
    before = ls(a)['pitchLab1']
    payload = json.dumps({'format': 'PitchLab-backup', 'schema': 1, 'state': {'log': [], 'draft': {}, 'study': {'0': {'w0': 'Ж' * 30000}}}})
    a.evaluate("t=>restoreBackupText(t)", payload); a.wait_for_timeout(200)
    rec('S6 відновлення без місця для попередньої копії відхилено, стан незмінний', ls(a)['pitchLab1'] == before and a.evaluate("db.study[0].w0") == 'KEEP', warn(a))
    c.close()

    # S7 UTF-8 size limit
    c = ctx(b); a = page(c); put(a, 0, 'w0', 'SMALL')
    big = a.evaluate("()=>{for(let r=0;r<22;r++){db.study['guide'+(r%11)]??={rows:[]};db.study['guide'+(r%11)].rows.push({0:'Ж'.repeat(99000)})}return save()}")
    rec('S7 стан понад межу UTF-8 відхиляється без пошкодження основного стану', big is False and json.loads(ls(a)['pitchLab1'])['study']['0']['w0'] == 'SMALL', warn(a))
    c.close()

with sync_playwright() as pw:
    b = pw.chromium.launch(executable_path='/usr/bin/google-chrome')
    ver = b.version
    try: run(b)
    finally: b.close(); srv.shutdown()
json.dump({'browser': 'Google Chrome for Testing ' + ver, 'results': R}, open(OUT, 'w'), ensure_ascii=False, indent=1)
print(sum(r['status'] == 'PASS' for r in R), '/', len(R))

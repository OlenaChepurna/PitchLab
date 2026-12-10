"""RC9 regression scenarios in real Google Chrome (real quota, real Web Locks, real storage events).
Usage: python3 -I e2e_rc9.py <web_dir> <out_json>"""
import sys, json, os, threading, http.server, functools, socketserver, shutil, tempfile
from playwright.sync_api import sync_playwright
SRC = os.path.abspath(sys.argv[1]); OUT = sys.argv[2]
WEB = tempfile.mkdtemp(prefix='pl9-'); shutil.copy(os.path.join(SRC, 'index.html'), WEB)
open(os.path.join(WEB, 'blank.html'), 'w').write('<!doctype html><title>foreign</title>')
PORT = 9500 + (sum(map(ord, SRC)) % 300)
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
socketserver.TCPServer.allow_reuse_address = True
srv = socketserver.TCPServer(('127.0.0.1', 0), functools.partial(Q, directory=WEB)); PORT = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f'http://127.0.0.1:{PORT}/index.html'; BLANK = f'http://127.0.0.1:{PORT}/blank.html'
R = []
def rec(n, ok, d=''):
    R.append({'name': n, 'status': 'PASS' if ok else 'FAIL', 'detail': str(d)[:700]}); print(('PASS ' if ok else 'FAIL ') + n + ' :: ' + str(d)[:350], flush=True)
def page(c, url=URL):
    p = c.new_page(); p.on('dialog', lambda d: d.accept()); p.goto(url); p.wait_for_timeout(250); return p
def ls(p): return p.evaluate("()=>{let o={};for(let i=0;i<localStorage.length;i++){let k=localStorage.key(i);o[k]=localStorage.getItem(k)};return o}")
def copies(p): return {k: v for k, v in ls(p).items() if '.recovery.' in k}
def put(p, m, f, v): p.evaluate("([m,f,v])=>put(m,f,v)", [m, f, v]); p.wait_for_timeout(40)
FILL = """(sizes)=>{let n=0;for(const sz of sizes){const pad='Ж'.repeat(sz);for(;;){try{localStorage.setItem('zz-fill-'+n,pad);n++}catch(e){break}}}return n}"""
UNFILL = "()=>{for(const k of Object.keys(localStorage))if(k.startsWith('zz-fill-'))localStorage.removeItem(k)}"

def run(b):
    # N1: failed primary write must not mark the current state as superseded
    c = b.new_context(); a = page(c); put(a, 0, 'w0', 'ONLY_ORIGINAL')
    orig = ls(a)['pitchLab1']
    watcher = page(c)  # unchanged tab (blocked by Web Locks), holds ONLY_ORIGINAL as baseline
    a.evaluate(FILL, [200000, 20000, 2000, 200])
    put(a, 0, 'w1', 'Ж' * 60000)  # real quota failure of the primary write
    failed = ls(a)['pitchLab1'] == orig
    a.close()                       # editor closed after the failed save
    f = page(c, BLANK); f.evaluate(UNFILL)
    f.evaluate("()=>localStorage.setItem('pitchLab1',JSON.stringify({log:[],draft:{},study:{1:{w0:'FOREIGN'}}}))")
    watcher.wait_for_timeout(600)
    kept = any(v == orig for v in copies(f).values())
    rec('N1 відмова основного запису (реальна квота) не позначає стан заміненим; незмінена вкладка зберігає ONLY_ORIGINAL перед стороннім перезаписом',
        failed and kept, f'основний запис відхилено: {failed}; копія ONLY_ORIGINAL: {kept}; копій: {len(copies(f))}')
    c.close()

    # N2: metadata write failure must not block a save that itself fits (shrinking edit at zero free space)
    c = b.new_context(); a = page(c); put(a, 0, 'w0', 'Ж' * 30000); put(a, 0, 'w1', 'keep')
    n = a.evaluate(FILL, [200000, 20000, 2000, 200, 20, 1])
    room = a.evaluate("()=>{try{localStorage.setItem('zz-probe','x'.repeat(40));localStorage.removeItem('zz-probe');return true}catch(e){return false}}")
    put(a, 0, 'w0', 'SHRUNK')
    st = json.loads(ls(a)['pitchLab1'])['study']['0']
    rec('N2 за нульового вільного місця зменшувальне редагування зберігається попри відмову службового запису',
        not room and st.get('w0') == 'SHRUNK', f'заповнювачів {n}; вільне місце: {room}; w0 збережено: {st.get("w0","")[:10]!r}; повідомлення: {a.evaluate("document.querySelector(\'#warn\').textContent")!r}')
    c.close()

    # N3: legacy RC8 superseded marks are ignored
    c = b.new_context(); a = page(c); put(a, 0, 'w0', 'LEGACY_TARGET'); cur = ls(a)['pitchLab1']; a.close()
    p0 = page(c)
    fp = p0.evaluate("s=>fingerprint(s)", cur)
    p0.evaluate("f=>localStorage.setItem('pitchLab1.rc8.superseded',JSON.stringify([f]))", fp); p0.close()
    watcher = page(c)  # unchanged tab, owns the lock
    f = page(c, BLANK)
    f.evaluate("()=>localStorage.setItem('pitchLab1',JSON.stringify({log:[],draft:{},study:{2:{w0:'FOREIGN'}}}))")
    watcher.wait_for_timeout(600)
    kept = any(v == cur for v in copies(f).values())
    rec('N3 старі позначки RC8 ігноруються: перед стороннім перезаписом створено захисну копію', kept, f'копій: {len(copies(f))}')
    c.close()

    # N4: ordering of storage events (metadata written after the primary state): no stale copies from unchanged tabs
    for locks in (True, False):
        c = b.new_context()
        if not locks: c.add_init_script("Object.defineProperty(Navigator.prototype,'locks',{get(){return undefined},configurable:true});")
        a = page(c); put(a, 0, 'w0', 'Ж' * 60000)
        extra = []
        for s in range(40):
            q = page(c); q.wait_for_timeout(30)
            put(a, 1, 'w0', f'main {s}'); q.wait_for_timeout(120); q.close()
        cur = ls(a)['pitchLab1']
        stale = [k for k, v in copies(a).items() if v != cur]
        rec(f'N4 [{"Web Locks" if locks else "без Web Locks"}] 40 других вкладок без змін за нового порядку запису позначки: застарілих копій немає',
            not stale, f'застарілих копій: {len(stale)}')
        c.close()

def run_n2(b):
    # N2: metadata write failure must not block a save that itself fits (shrinking edit at zero free space)
    c = b.new_context(); a = page(c); put(a, 0, 'w0', 'Ж' * 30000); put(a, 0, 'w1', 'keep')
    n = a.evaluate(FILL, [200000, 20000, 2000, 200, 20, 1])
    room = a.evaluate("()=>{try{localStorage.setItem('zz-probe','x'.repeat(40));localStorage.removeItem('zz-probe');return true}catch(e){return false}}")
    put(a, 0, 'w0', 'SHRUNK')
    st = json.loads(ls(a)['pitchLab1'])['study']['0']
    rec('N2 за нульового вільного місця зменшувальне редагування зберігається попри відмову службового запису',
        not room and st.get('w0') == 'SHRUNK', f'заповнювачів {n}; вільне місце: {room}; w0 збережено: {st.get("w0","")[:10]!r}; повідомлення: {a.evaluate("document.querySelector(\'#warn\').textContent")!r}')
    c.close()


def run_n5(b):
    for locks in (True, False):
        c = b.new_context()
        if not locks: c.add_init_script("Object.defineProperty(Navigator.prototype,'locks',{get(){return undefined},configurable:true});")
        a = page(c); put(a, 0, 'w0', 'start'); q = page(c)
        for n in range(70): put(a, 1, 'w0', f'm{n}')
        q.wait_for_timeout(500); cur = ls(a)['pitchLab1']
        stale = [k for k, v in copies(a).items() if v != cur]
        rec(f'N5 [{"Web Locks" if locks else "без Web Locks"}] відкрита незмінена вкладка під час 70 записів поспіль: застарілих копій немає', not stale, f'застарілих копій: {len(stale)}')
        c.close()

with sync_playwright() as pw:
    b = pw.chromium.launch(executable_path='/usr/bin/google-chrome'); ver = b.version
    try:
        if os.environ.get('ONLY_N2'): run_n2(b)
        else: run(b); run_n5(b)
    finally: b.close(); srv.shutdown()
json.dump({'browser': 'Google Chrome for Testing ' + ver, 'results': R}, open(OUT, 'w'), ensure_ascii=False, indent=1)
print(sum(r['status'] == 'PASS' for r in R), '/', len(R))

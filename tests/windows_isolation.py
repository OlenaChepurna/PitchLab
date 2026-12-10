"""Isolation test of the RC8 launcher mechanism with real Google Chrome (Linux).
Starts Chrome exactly with the launcher's arguments (+ headless and a debugging port) and inspects storage via CDP.
Usage: python3 -I iso_test.py <argtool_dir> <web_index.html> <out_json>"""
import sys, json, os, shutil, subprocess, time, socket, pathlib
from playwright.sync_api import sync_playwright
ARGTOOL, INDEX, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
ROOT = os.path.abspath(os.environ.get('ISO_ROOT', 'iso-test')); shutil.rmtree(ROOT, ignore_errors=True); os.makedirs(ROOT)
LAD = os.path.join(ROOT, 'LocalAppData')
cfg = json.loads(subprocess.check_output(['go', 'run', '.', LAD], cwd=ARGTOOL))
os.makedirs(os.path.dirname(cfg['page'])); shutil.copy(INDEX, cfg['page'])
NORMAL = os.path.join(ROOT, 'normal-profile'); FOREIGN = os.path.join(ROOT, 'foreign.html')
pathlib.Path(FOREIGN).write_text("<script>document.title=JSON.stringify({seen:localStorage.getItem('pitchLab1'),keys:Object.keys(localStorage)});localStorage.setItem('pitchLab1','{\"hijack\":1}')</script>")
R = []
def rec(n, ok, d=''):
    R.append({'name': n, 'status': 'PASS' if ok else 'FAIL', 'detail': str(d)[:500]}); print(('PASS ' if ok else 'FAIL ') + n + ' :: ' + str(d)[:300], flush=True)
def port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p
def start(args):
    p = port()
    proc = subprocess.Popen(['/usr/bin/google-chrome', f'--remote-debugging-port={p}', '--no-sandbox', '--password-store=basic'] + args,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(100):
        try: socket.create_connection(('127.0.0.1', p), 0.2).close(); break
        except OSError: time.sleep(0.1)
    time.sleep(1.0); return proc, p
def fpage(b):
    for _ in range(80):
        for c in b.contexts:
            for x in c.pages:
                if x.url.startswith('file://'): x.wait_for_load_state(); return x
        time.sleep(0.1)
    raise RuntimeError('no file:// page: ' + str([x.url for c in b.contexts for x in c.pages]))
def close(b):
    try: b.new_browser_cdp_session().send('Browser.close')
    except Exception: pass
def stop(proc):
    try: proc.wait(15); return
    except Exception: pass
    proc.terminate()
    try: proc.wait(10)
    except Exception: proc.kill()
    time.sleep(0.5)

with sync_playwright() as pw:
    # 1. Normal browser profile: user works with an old file:// copy and has a foreign local page
    proc, p = start([f'--user-data-dir={NORMAL}', '--no-first-run', 'file://' + cfg['page']])
    b = pw.chromium.connect_over_cdp(f'http://127.0.0.1:{p}'); pg = fpage(b)
    pg.wait_for_timeout(500); pg.evaluate("put(0,'w0','NORMAL_PROFILE')")
    close(b); stop(proc)

    # 2. Launcher arguments: isolated app profile
    proc, p = start(cfg['args'])
    b = pw.chromium.connect_over_cdp(f'http://127.0.0.1:{p}'); pg = fpage(b); pg.wait_for_timeout(700)
    url = pg.url; seen = pg.evaluate("db.study?.[0]?.w0 ?? null")
    rec('I1 оболонка відкриває курс з App\\index.html', url == 'file://' + cfg['page'], url)
    rec('I2 ізольований профіль не бачить даних звичайного профілю', seen is None, seen)
    pg.evaluate("put(0,'w0','ISOLATED_WORK')")
    rec('I3 запис і Web Locks в ізольованому профілі', pg.evaluate("[lockHeld,blocked]") == [True, False] and pg.evaluate("JSON.parse(localStorage.pitchLab1).study[0].w0") == 'ISOLATED_WORK')
    # second launch with the same profile while the first is running (double-click on the EXE twice)
    proc2 = subprocess.Popen(['/usr/bin/google-chrome', '--no-sandbox', '--password-store=basic'] + cfg['args'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try: rc2 = proc2.wait(15)
    except Exception: rc2 = 'running'; proc2.kill()
    pg.wait_for_timeout(1500)
    pages = [x for x in b.contexts[0].pages if x.url.startswith('file://')]
    states = [x.evaluate("[lockHeld,blocked]") for x in pages]
    rec('I4 повторний запуск із тим самим профілем: друге вікно, лише одне має право запису',
        len(pages) == 2 and sorted(map(tuple, states)) == [(False, True), (True, False)], f'код другого процесу {rc2}; вікна {len(pages)}; стани {states}')
    close(b); stop(proc)

    # 3. Restart: data persists in the isolated profile
    proc, p = start(cfg['args'])
    b = pw.chromium.connect_over_cdp(f'http://127.0.0.1:{p}'); pg = fpage(b); pg.wait_for_timeout(700)
    rec('I5 дані зберігаються після перезапуску оболонки', pg.evaluate("db.study?.[0]?.w0") == 'ISOLATED_WORK')
    close(b); stop(proc)

    # 4. Foreign local HTML in the normal profile cannot reach isolated data
    proc, p = start([f'--user-data-dir={NORMAL}', '--no-first-run', 'file://' + FOREIGN])
    b = pw.chromium.connect_over_cdp(f'http://127.0.0.1:{p}'); pg = fpage(b); pg.wait_for_timeout(500)
    t = json.loads(pg.title())
    rec('I6 сторонній локальний HTML у звичайному профілі бачить лише дані звичайного профілю (ізоляцію підтверджено)',
        'ISOLATED_WORK' not in (t['seen'] or ''), t)
    rec('I6b контроль: у звичайному профілі file:// спільний для всіх локальних файлів (проблема RC7 відтворюється)', 'NORMAL_PROFILE' in (t['seen'] or ''), 'стара схема RC7 вразлива' if 'NORMAL_PROFILE' in (t['seen'] or '') else t)
    close(b); stop(proc)
    proc, p = start(cfg['args'])
    b = pw.chromium.connect_over_cdp(f'http://127.0.0.1:{p}'); pg = fpage(b); pg.wait_for_timeout(700)
    rec('I7 перезапис стороннім файлом не зачепив ізольований профіль', pg.evaluate("db.study?.[0]?.w0") == 'ISOLATED_WORK' and not pg.evaluate("blocked"))
    close(b); stop(proc)
    ver = subprocess.check_output(['/usr/bin/google-chrome', '--version']).decode().strip()
json.dump({'browser': ver, 'platform': 'Linux (механізм профілю Chromium; Windows і Edge не запускались)', 'results': R}, open(OUT, 'w'), ensure_ascii=False, indent=1)
print(sum(r['status'] == 'PASS' for r in R), '/', len(R))

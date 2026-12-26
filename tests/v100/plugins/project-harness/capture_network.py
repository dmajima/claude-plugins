# -*- coding: utf-8 -*-
"""Manual regression of mock-capture against a real browser. Not part of CI: it starts Chromium.

Run it with the Python of a virtual environment that holds the pinned packages, with the flags of the capture
(Scripts/python.exe on Windows, bin/python on Linux). Either give a capture environment built by setup_venv.sh
in a throwaway Git repository, which is checked first:

    <project>/.agent/.local/plugins/design-bridge/capture/.venv/Scripts/python.exe -I -S -B -X utf8 \
        tests/v100/plugins/project-harness/capture_network.py --project-root <project> [--bash <path of bash>]

or, where Node is not available, a virtual environment made by hand from requirements.txt and the headless
shell it downloaded. Nothing checks them, and the whole path through run_via_job.sh is not run:

    <venv>/bin/python -I -S -B -X utf8 tests/v100/plugins/project-harness/capture_network.py --venv <venv> \
        --headless-shell <path>

Listeners on 127.0.0.1 and ::1 stand in for outside hosts, and the NetLog of the browser is read. The guarded
runs must not reach them; controls without the guards, or with a remote browser configured, must be detected.
Each layer alone (switches, offline context, request handling) has to stop ordinary requests on its own.
After a run with --project-root, teardown_venv.sh --project-root <project> --apply also removes the entry of
that project from the user's record of capture environments.

The last line, RECORD, goes into the runs of capture-regression.json beside this file, with "vulnerabilities" added:
what was checked about known vulnerabilities of the pinned packages and Chromium, and when. Its "mode" is
"project" only when --project-root and --bash were given and the capture through run_via_job.sh passed; only
such a run counts. capture-record.test.mjs requires for both win32-x64 and linux-x64 that the
last run of the current requirements.txt, browsers.json, capture.py, launch.mjs, run_via_job.sh and this script
passed in that mode, on an x64 machine, with the pinned versions and the browser of browsers.json. So after any
change to one of those six files, run this again on Windows and on Linux. check-workspace.mjs and
git-boundary.mjs are not bound, although a run uses them: the tests that CI runs check them, and
git-boundary.mjs is shared with local-design.mjs, so binding it would ask for a new browser run after changes
that only concern local design. The record is written by whoever ran it: CI cannot tell whether it is true.
"""
import sys

sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')
sys.dont_write_bytecode = True

import argparse
import collections
import datetime
import hashlib
import importlib.metadata
import importlib.util
import json
import os
import platform
import shutil
import socket
import stat
import subprocess
import tempfile
import threading
import time
import zlib
from pathlib import Path
from urllib.parse import urlsplit

TASK = '20261223_01_capture_check'
COUNTED = ('TCP_CONNECT', 'UDP_CONNECT', 'DNS_TRANSACTION', 'SSL_CONNECT', 'SOCKET_POOL_CONNECT',
           'URL_REQUEST_START_JOB', 'HOST_RESOLVER')
PROXY = '127.0.0.1:9'

parser = argparse.ArgumentParser()
parser.add_argument('--project-root')
parser.add_argument('--venv')
parser.add_argument('--headless-shell')
parser.add_argument('--bash')
parser.add_argument('--plugin')
options = parser.parse_args()
if not sys.flags.isolated:
    sys.exit('Run with -I -S -B -X utf8, as the capture does')
if bool(options.project_root) == bool(options.venv) or bool(options.venv) != bool(options.headless_shell) or \
        (options.bash and not options.project_root):
    sys.exit('Give --project-root [--bash], or both --venv and --headless-shell')
PLUGIN = Path(options.plugin).resolve() if options.plugin else Path(__file__).resolve().parents[4] / 'distributions/claude-code/project-harness'
SCRIPTS = PLUGIN / 'skills/mock-capture/scripts/capture'
SETUP = PLUGIN / 'scripts/setup'
recorded = json.loads((SETUP / 'browsers.json').read_text(encoding='utf-8'))
environment = sys.platform + '-x64'  # win32-x64 or linux-x64, the environments with a recorded browser

spec = importlib.util.spec_from_file_location('capture', SCRIPTS / 'capture.py')
capture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(capture)

BROWSER_SHA = 'unverified'
if options.project_root:
    ROOT = Path(options.project_root).resolve()
    # The environment has to pass the same check as before a capture.
    checked = subprocess.run(['node', str(SETUP / 'check-workspace.mjs'), 'verify', '--project-root', str(ROOT)],
                             capture_output=True, encoding='utf-8', errors='replace', cwd=str(SETUP))
    report = json.loads(checked.stdout)
    if report.get('ok') is not True:
        sys.exit('The capture environment does not pass the check: %s' % report.get('reason'))
    browsers = Path(report['browsers'])
    BROWSER_SHA = report['browserSha256']
    SHELL = str(browsers / recorded['environments'][environment]['folder'] /
                ('chrome-headless-shell-win64/chrome-headless-shell.exe' if os.name == 'nt'
                 else 'chrome-headless-shell-linux64/chrome-headless-shell'))
    sys.path.append(capture.packages(str(ROOT), str(Path(report['python']).parents[1]), SHELL))
else:
    SHELL = str(Path(options.headless_shell).resolve())
    browsers = Path(SHELL).parents[2]
    venv = Path(options.venv).resolve()
    sys.path.append(str(venv / ('Lib/site-packages' if os.name == 'nt' else
                                'lib/python%d.%d/site-packages' % sys.version_info[:2])))
from playwright.sync_api import sync_playwright  # noqa: E402

hits = []
stop = threading.Event()


def listen(family, host, port=0, into=hits, until=stop):
    """Accepts and closes every connection, and records it. Returns the port."""
    server = socket.socket(family, socket.SOCK_STREAM)
    server.bind((host, port))
    server.listen(64)
    server.settimeout(0.2)

    def accept():
        while not until.is_set():
            try:
                connection, _ = server.accept()
                into.append(host)
                connection.close()
            except OSError:
                pass
        server.close()

    threading.Thread(target=accept, daemon=True).start()
    return server.getsockname()[1]


V4 = 'http://127.0.0.1:%d' % listen(socket.AF_INET, '127.0.0.1')
try:
    V6 = 'http://[::1]:%d' % listen(socket.AF_INET6, '::1')
except OSError:
    V6 = V4
    print('NOTE no IPv6 loopback: the ::1 listener is not used')


def solid_png(width, height, rgb):
    def chunk(kind, data):
        return len(data).to_bytes(4, 'big') + kind + data + zlib.crc32(kind + data).to_bytes(4, 'big')
    head = width.to_bytes(4, 'big') + height.to_bytes(4, 'big') + bytes([8, 2, 0, 0, 0])
    body = zlib.compress((b'\x00' + bytes(rgb) * width) * height)
    return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', head) + chunk(b'IDAT', body) + chunk(b'IEND', b'')


def size_of(data):
    return int.from_bytes(data[16:20], 'big'), int.from_bytes(data[20:24], 'big')


def pixel(data, x, y):
    """The colour of one pixel of an 8-bit RGB or RGBA PNG."""
    position, body, channels, width = 8, b'', 0, 0
    while position < len(data):
        length = int.from_bytes(data[position:position + 4], 'big')
        kind, chunk = data[position + 4:position + 8], data[position + 8:position + 8 + length]
        if kind == b'IHDR':
            width, channels = int.from_bytes(chunk[:4], 'big'), {2: 3, 6: 4}[chunk[9]]
        elif kind == b'IDAT':
            body += chunk
        position += 12 + length
    raw, stride, prior, offset = zlib.decompress(body), width * channels, bytearray(width * channels), 0
    for row in range(y + 1):
        kind, line = raw[offset], bytearray(raw[offset + 1:offset + 1 + stride])
        offset += stride + 1
        for i in range(stride):
            a = line[i - channels] if i >= channels else 0
            b, c = prior[i], prior[i - channels] if i >= channels else 0
            if kind == 1:
                line[i] = (line[i] + a) & 255
            elif kind == 2:
                line[i] = (line[i] + b) & 255
            elif kind == 3:
                line[i] = (line[i] + (a + b) // 2) & 255
            elif kind == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                line[i] = (line[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        prior = line
    return tuple(prior[x * channels:x * channels + 3])


def outside(text):
    """V4_ and V6_ stand for the listeners."""
    return text.replace('V4_', V4).replace('V6_', V6).replace('S4_', V4.replace('http:', 'https:'))


# Every way out that a mock can name, including ones that do not go through the request handling.
EVERYWHERE = '''<!doctype html>
<html lang="ja"><head><meta charset="utf-8">
<link rel="stylesheet" href="css/site.css">
<link rel="preconnect" href="V4_"><link rel="dns-prefetch" href="//outside.invalid">
<link rel="prefetch" href="V6_/prefetch"><link rel="preload" href="V4_/preload.png" as="image">
<link rel="icon" href="V4_/favicon.ico"><link rel="manifest" href="V6_/manifest.json">
<link rel="compression-dictionary" href="V4_/dictionary">
<script src="V4_/script.js"></script><base href="V4_/base/">
<script type="speculationrules">{"prerender":[{"source":"list","urls":["V4_/prerender"]}],
"prefetch":[{"source":"list","urls":["V6_/prefetch-rule"]}]}</script>
</head><body><div class="space"></div><h1>ログイン</h1><p style="background:url(V6_/inline.png)">入力</p>
<img class="logo" src="img/logo.png" width="40" height="40" alt="">
<img src="V4_/img.png" srcset="V6_/img2x.png 2x" alt=""><picture><source srcset="V4_/pic.png"><img src="V6_/pic2.png" alt=""></picture>
<img src="S4_/secure.png" alt=""><img src="css/%2e%2e/%2e%2e/secret.png" alt="">
<img src="\\\\127.0.0.1\\share\\x.png" alt=""><img src="file:///etc/hostname" alt="">
<img attributionsrc="V4_/attribution" src="V6_/attributed.png" alt=""><a attributionsrc="V4_/attribution2" href="V4_/link2">y</a>
<iframe src="V6_/frame"></iframe><object data="V4_/object"></object><embed src="V6_/embed">
<video poster="V4_/poster.png" src="V6_/movie.mp4"><track src="V4_/subtitles.vtt" default></video>
<audio src="V4_/audio.mp3" preload="auto"></audio>
<form action="V4_/form"><input type="image" src="V6_/input.png"><button>送信</button></form>
<a href="V4_/link" ping="V6_/ping">x</a><table background="V4_/table.png"><tr><td></td></tr></table>
<svg width="10" height="10"><image href="V6_/svg.png" width="10" height="10"/><use href="V4_/sprite.svg#a"/></svg>
</body></html>'''

# Only ordinary subresources, which the request handling sees: what each layer alone has to stop.
ORDINARY = '''<!doctype html>
<html lang="ja"><head><meta charset="utf-8"><link rel="stylesheet" href="V4_/ordinary.css"></head><body>
<img src="V4_/a.png" alt=""><img src="V6_/b.png" alt=""><img src="S4_/c.png" alt="">
<iframe src="V6_/frame"></iframe><video poster="V4_/d.png"></video>
<p style="background:url(V6_/e.png)">x</p></body></html>'''

# Local files named the ways a mock names them: a style that imports another, names in Japanese, plain and
# encoded, a query, a choice of images and an SVG. One is missing and one is for another pixel density.
LOCAL = '''<!doctype html>
<html lang="ja"><head><meta charset="utf-8"><link rel="stylesheet" href="css/theme.css?v=3"></head><body>
<img src="img/logo.png" srcset="img/logo.png 1x, img/logo2x.png 2x" alt=""><img src="img/icon.svg" alt="">
<img src="img/logo.png?again" alt=""><img src="img/missing.png" alt=""></body></html>'''
LOCAL_FILES = ('mocks/css/theme.css', 'mocks/css/部品/基調.css', 'mocks/img/icon.svg', 'mocks/img/logo.png', 'mocks/img/背景.png')


def mocks(root):
    (root / 'mocks/css').mkdir(parents=True)
    (root / 'mocks/img').mkdir()
    (root / 'specs').mkdir(exist_ok=True)
    (root / 'secret.png').write_bytes(solid_png(10, 10, (1, 1, 1)))  # outside mocks/, never served
    (root / 'mocks/img/logo.png').write_bytes(solid_png(40, 40, (255, 0, 0)))
    # Neither is named by any screen, so neither may be noted as used.
    (root / 'mocks/img/unused.png').write_bytes(solid_png(40, 40, (0, 0, 255)))
    (root / 'mocks/css/unused.css').write_text('body { background: #0000ff; }\n', encoding='utf-8')
    (root / 'mocks/css/site.css').write_text(outside(
        '@import url("V4_/import.css");\n@font-face { font-family: X; src: url("V6_/font.woff2"); }\n'
        'html, body { margin: 0; min-height: 100%; font-family: X, sans-serif; }\n'
        'body { background: #00ff00 url("V4_/bg.png") no-repeat right top; }\n'
        'img.logo { position: absolute; left: 0; top: 0; }\n.space { height: 200px; }\n'), encoding='utf-8')
    (root / 'mocks/css/部品').mkdir()
    (root / 'mocks/css/theme.css').write_text(
        '@import url("部品/基調.css");\nbody { background: url("../img/%E8%83%8C%E6%99%AF.png?v=2"); }\n', encoding='utf-8')
    (root / 'mocks/css/部品/基調.css').write_text('html, body { margin: 0; min-height: 100%; }\n', encoding='utf-8')
    (root / 'mocks/img/背景.png').write_bytes(solid_png(10, 10, (0, 0, 255)))
    (root / 'mocks/img/logo2x.png').write_bytes(solid_png(80, 80, (255, 0, 0)))
    (root / 'mocks/img/icon.svg').write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="8" height="8"><rect width="8" height="8"/></svg>', encoding='utf-8')
    screens = {
        'S001': outside(EVERYWHERE),
        'S002': outside('<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="0;url=V4_/refresh"><p>x</p>'),
        'S003': '<!doctype html><meta charset="utf-8"><body style="margin:0"><div style="height:30000px"></div>'
                '<div style="position:absolute;left:0;top:18000px;width:50px;height:50px;background:#0000ff"></div>',
        'S004': '<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="0;url=S001.html"><p>x</p>',
        'S005': outside(ORDINARY),
        'S006': LOCAL,
    }
    for name, body in screens.items():
        (root / 'mocks' / (name + '.html')).write_text(body, encoding='utf-8')
    work = root / '.agent/.local/work' / TASK
    work.mkdir(parents=True)
    (work / 'progress.md').write_text('# 撮影の回帰試験\n', encoding='utf-8')


def netlog(path):
    """Counted events of the NetLog, and how often a request was sent to the unreachable proxy: a connection to
    it tried, or, as Chromium does not even connect to port 9, the proxy chosen and the request failing there."""
    text = path.read_text(encoding='utf-8', errors='replace').rstrip()
    try:
        log = json.loads(text)
    except json.JSONDecodeError:  # a log cut short at exit lacks the closing brackets
        log = json.loads(text.rstrip(',') + ']}')
    names = {value: key for key, value in log['constants']['logEventTypes'].items()}
    refused = log['constants']['netError']['ERR_PROXY_CONNECTION_FAILED']
    found, tried, chosen, failed = collections.Counter(), 0, 0, 0
    for event in log.get('events', []):
        name = names.get(event.get('type'), '?')
        if any(part in name for part in COUNTED):
            found[name] += 1
        params = event.get('params') or {}
        if 'CONNECT' in name and PROXY in [params.get('address')] + list(params.get('address_list') or []):
            tried += 1
        if params.get('proxy_info') == 'PROXY ' + PROXY:
            chosen += 1
        if name == 'URL_REQUEST_START_JOB' and params.get('net_error') == refused:
            failed += 1
    return dict(found), tried + min(chosen, failed)


SANDBOX = Path(os.path.realpath(tempfile.mkdtemp(prefix='capture-network-')))
LAUNCH_ARGS, GUARD, OPEN_CONTEXT, CSP = capture.LAUNCH_ARGS, capture.Guard, capture.open_context, capture.CSP


class Open(GUARD):
    """The request handling removed: everything for the listeners goes out."""

    def route(self, route):
        if urlsplit(route.request.url).hostname in ('127.0.0.1', '::1'):
            route.continue_()
        else:
            GUARD.route(self, route)


def online(browser, o):
    return browser.new_context(viewport={'width': o.width, 'height': o.height}, java_script_enabled=False,
                               accept_downloads=False, service_workers='block')


def run(label, screens, switches=LAUNCH_ARGS, guard=GUARD, context=OPEN_CONTEXT, policy=CSP):
    """Renders the screens through capture.render with a NetLog. Returns the root, the outcomes, what reached
    the listeners, the NetLog counts and the tries of the proxy."""
    root = SANDBOX / label
    mocks(root)
    log = SANDBOX / (label + '.netlog.json')
    capture.LAUNCH_ARGS = tuple(switches) + ('--log-net-log=%s' % log, '--net-log-capture-mode=Default')
    capture.Guard, capture.open_context, capture.CSP = guard, context, policy
    try:
        table, _ = capture.collect(str(root))
        args = capture.parse(['--project-root', str(root), '--task', TASK, '--width', '400', '--height', '300',
                              '--settle-ms', '1500'] + sum((['--screen', screen] for screen in screens), []))
        before = len(hits)
        outcomes = capture.render(sync_playwright, str(root), table, args, SHELL, recorded['chromium'], BROWSER_SHA,
                                  time.monotonic() + 600, {})
    finally:
        capture.LAUNCH_ARGS, capture.Guard, capture.open_context, capture.CSP = LAUNCH_ARGS, GUARD, OPEN_CONTEXT, CSP
    time.sleep(1)  # the listener records a connection from its own thread
    events, proxied = netlog(log)
    return root, {o['screen']: o for o in outcomes}, len(hits) - before, events, proxied


failures = []
end_to_end = False  # whether the capture through run_via_job.sh passed


def expect(name, ok, detail=''):
    print(('PASS ' if ok else 'FAIL ') + name + (' ' + str(detail) if detail else ''))
    if not ok:
        failures.append(name)


def digest_of(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def drawn_from(root, names=('mocks/css/site.css', 'mocks/img/logo.png')):
    """What the capture has to note: by default, the local style and the local image that S001 names."""
    return [{'path': name, 'sha256': digest_of(root / name)} for name in names]


def noted(root, outcome):
    """The files in the log line that the outcome names by its digest."""
    lines = (root / '.agent/.local/work' / TASK / 'capture-log.jsonl').read_bytes().split(b'\n')
    line = next((line for line in lines if hashlib.sha256(line).hexdigest() == outcome.get('recordSha256')), b'{}')
    return json.loads(line).get('resources')


# As in check-workspace.mjs: on Windows the headless shell writes this file beside itself when it logs an error,
# and only it is left out, while it is a plain file of one name of at most 16 MiB.
ERROR_LOG = 'chrome-headless-shell-win64/debug.log'
MAX_ERROR_LOG = 16 * 1024 * 1024


def tree_digest(folder):
    """The digest that check-workspace.mjs records for a browser folder: every plain file below it but the two
    markers of the installer and, on Windows, the error log of the browser, as relative path, size and content
    digest, in the order of the paths. A link or a file of more than one name fails."""
    files = []

    def walk(directory, prefix):
        for name in os.listdir(directory):
            if prefix + name in ('INSTALLATION_COMPLETE', 'DEPENDENCIES_VALIDATED'):
                continue
            path = os.path.join(directory, name)
            info = os.lstat(path)
            if os.name == 'nt' and prefix + name == ERROR_LOG and capture.plain_file(path, info) and \
                    info.st_size <= MAX_ERROR_LOG:
                continue
            if capture.linked(path, info):
                raise OSError('a link: ' + path)
            if stat.S_ISDIR(info.st_mode):
                walk(path, prefix + name + '/')
            elif stat.S_ISREG(info.st_mode) and info.st_nlink == 1:
                files.append(prefix + name)
            else:
                raise OSError('not a plain file of one name: ' + path)

    walk(str(folder), '')
    tree = hashlib.sha256()
    for name in sorted(files, key=lambda item: item.encode('utf-16-be')):  # the order of sort() in JavaScript
        body = Path(folder, name).read_bytes()
        tree.update(('%s\0%d\0%s\n' % (name, len(body), hashlib.sha256(body).hexdigest())).encode('utf-8'))
    return tree.hexdigest()


def browser_digest():  # of chromium_headless_shell-<revision>, the folder that the check compares
    try:
        return tree_digest(Path(SHELL).parents[1])
    except OSError as error:
        return 'unreadable: ' + type(error).__name__


# On Windows the browser writes debug.log beside itself when it logs an error, which the controls below cause. The
# digest and the check before a capture leave that file out (tree_digest). Only a log written by this run is
# removed, at the end.
BROWSER_LOG = Path(SHELL).with_name('debug.log')
had_log = BROWSER_LOG.exists()


def drop_browser_log():
    if not had_log:
        BROWSER_LOG.unlink(missing_ok=True)


browser_tree = browser_digest()
try:
    expect('the machine is x64', platform.machine() in ('AMD64', 'x86_64'), platform.machine())
    # A remote browser or a proxy set by the caller must be dropped before the driver starts.
    os.environ.update({'SELENIUM_REMOTE_URL': V4, 'HTTP_PROXY': V4, 'HTTPS_PROXY': V4, 'PLAYWRIGHT_NODEJS_PATH': 'x'})
    capture.restrict_environment(str(browsers))

    root, out, reached, events, _ = run('guarded', ['S001', 'S002', 'S003', 'S004', 'S006'])
    expect('guarded: nothing reaches the listeners', reached == 0, reached)
    expect('guarded: no connection, request job or name resolution in the NetLog', not events, events)
    first = out['S001']
    expect('guarded: the screen is written', first['result'] == 'written', first)
    expect('guarded: only the local files are served', first['served'] == 3, first)
    expect('guarded: the style and the image that were drawn are noted, and no other file',
           first['resources'] == drawn_from(root) and noted(root, first) == drawn_from(root), first['resources'])
    expect('guarded: the mock that was drawn is noted', (first['inputs'], first['mockSha256']) ==
           ('current', digest_of(root / 'mocks/S001.html')), (first['inputs'], first['mockSha256']))
    expect('guarded: the policy stops are counted', first['cspBlocked'] > 0, first['cspBlocked'])
    image = (root / 'specs/assets/S001.png').read_bytes()
    drawn = (pixel(image, 5, 5), pixel(image, 5, 150))  # the local image, and the background of the local style
    expect('guarded: the local image and style are drawn', drawn == ((255, 0, 0), (0, 255, 0)), drawn)
    expect('guarded: a refresh elsewhere fails the screen', out['S002'].get('reason') == 'redirected', out['S002'])
    expect('guarded: a screen without local files notes none, and a failed one notes nothing',
           (out['S003']['resources'], out['S002']['resources']) == ([], None), (out['S003']['resources'], out['S002']['resources']))
    expect('guarded: a refresh to another screen fails the screen', out['S004'].get('reason') == 'redirected', out['S004'])
    local = out['S006']
    expect('guarded: local files are noted however they are named, and only those that were drawn',
           local['resources'] == drawn_from(root, LOCAL_FILES) and noted(root, local) == local['resources'],
           [item['path'] for item in local['resources'] or []])
    image = (root / 'specs/assets/S006.png').read_bytes()
    expect('guarded: the image named by the style is drawn', pixel(image, 395, 295) == (0, 0, 255), pixel(image, 395, 295))
    tall = (root / 'specs/assets/S003.png').read_bytes()
    expect('guarded: the height is cut at 20000', size_of(tall) == (400, 20000) and out['S003']['cut'] == ['height'],
           (size_of(tall), out['S003']))
    # Far down the image shows what is there, not a repeated or blank part.
    expect('guarded: a tall page is drawn to the bottom', pixel(tall, 10, 18010) == (0, 0, 255), pixel(tall, 10, 18010))
    expect('guarded: the captures leave the browser folder as it was', browser_digest() == browser_tree)

    # Without the policy, the request handling, the offline context and the switches still hold.
    _, out, reached, events, _ = run('without-policy', ['S001'], policy='')
    expect('without the policy: nothing reaches the listeners', reached == 0 and not events, (reached, events))
    expect('without the policy: the requests are aborted', out['S001']['blocked'] > 0, out['S001'])

    # Each layer alone, without the policy, against ordinary subresources.
    proxy_hits, proxy_stop = [], threading.Event()
    try:
        listen(socket.AF_INET, '127.0.0.1', 9, proxy_hits, proxy_stop)
    except OSError as error:
        print('NOTE port 9 cannot be listened on here (%s); tries of the proxy are read from the NetLog' % type(error).__name__)
    _, _, reached, events, proxied = run('switches-alone', ['S005'], guard=Open, context=online, policy='')
    time.sleep(1)
    proxy_stop.set()
    expect('switches alone: nothing reaches the listeners', reached == 0, (reached, events))
    expect('switches alone: the requests go to the closed proxy port', proxied > 0 or bool(proxy_hits),
           (proxied, len(proxy_hits)))
    _, _, reached, events, _ = run('offline-alone', ['S005'], switches=(), guard=Open, policy='')
    expect('offline context alone: nothing reaches the listeners', reached == 0, (reached, events))
    _, _, reached, events, _ = run('requests-alone', ['S005'], switches=(), context=online, policy='')
    expect('request handling alone: nothing reaches the listeners', reached == 0, (reached, events))
    # What these two layers do not cover, such as preconnect, is for the switches.
    for label, keyword in (('offline-everywhere', {'guard': Open}), ('requests-everywhere', {'context': online})):
        _, _, reached, _, _ = run(label, ['S001'], switches=(), policy='', **keyword)
        print('NOTE %s: %d connection(s) reached the listeners without the switches and the policy' % (label, reached))

    # Positive control: without any guard the same mocks reach the listeners.
    for label, screen in (('open', 'S001'), ('open-ordinary', 'S005')):
        _, _, reached, events, proxied = run(label, [screen], switches=(), guard=Open, context=online, policy='')
        expect('control without the guards (%s): connections are detected' % screen, reached > 0 and bool(events),
               (reached, events))
        expect('control without the switches (%s): nothing is sent to the proxy' % screen, proxied == 0, proxied)

    # Positive control: a remote browser set for the driver is contacted unless the variable was dropped.
    os.environ['SELENIUM_REMOTE_URL'] = V4
    before = len(hits)
    try:
        run('remote-browser', ['S001'])
    except (capture.Stop, Exception) as error:
        print('NOTE remote browser control stopped with', type(error).__name__)
    del os.environ['SELENIUM_REMOTE_URL']
    time.sleep(1)  # the listener records a connection from its own thread
    expect('control with a remote browser: the connection is detected', len(hits) > before, len(hits) - before)

    if options.bash:
        made = [ROOT / 'mocks', ROOT / 'specs', ROOT / '.agent/.local/work' / TASK]
        if any(path.exists() for path in made) or (ROOT / 'secret.png').exists():
            expect('end to end: the project has no mocks/, specs/ or task folder of its own', False, 'use a throwaway project')
        else:
            try:
                mocks(ROOT)
                before = len(hits)
                entry = str(SCRIPTS / 'run_via_job.sh').replace('\\', '/')
                done = subprocess.run([options.bash, entry, '--project-root', str(ROOT), '--task', TASK, '--screen', 'S001',
                                       '--width', '400', '--height', '300', '--settle-ms', '1500'],
                                      capture_output=True, encoding='utf-8', errors='replace', timeout=900)
                time.sleep(1)
                summary = json.loads(done.stdout or '{}')
                end_to_end = done.returncode == 0 and len(hits) == before and \
                    summary.get('screens', [{}])[0].get('result') == 'written'
                expect('end to end: run_via_job.sh writes the image and reaches nothing', end_to_end,
                       (done.returncode, done.stdout.strip(), done.stderr.strip()[:500]))
                used = noted(ROOT, summary.get('screens', [{}])[0])
                expect('end to end: the log notes the style and the image that were drawn', used == drawn_from(ROOT), used)
                expect('end to end: the capture leaves the browser folder as it was', browser_digest() == browser_tree)
            finally:
                for path in made:
                    shutil.rmtree(path, ignore_errors=True)
                (ROOT / 'secret.png').unlink(missing_ok=True)
finally:
    stop.set()
    drop_browser_log()
    shutil.rmtree(SANDBOX, ignore_errors=True)

entry = {'environment': environment, 'date': datetime.date.today().isoformat(), 'os': platform.platform(),
         'machine': platform.machine(), 'mode': 'project' if options.project_root and end_to_end else 'venv',
         'python': platform.python_version(), 'playwright': importlib.metadata.version('playwright'),
         'chromium': recorded['chromium'], 'browserTree': browser_tree,
         'requirementsSha256': digest_of(SETUP / 'requirements.txt'), 'browsersSha256': digest_of(SETUP / 'browsers.json'),
         'captureSha256': digest_of(SCRIPTS / 'capture.py'), 'launcherSha256': digest_of(SCRIPTS / 'launch.mjs'),
         'wrapperSha256': digest_of(SCRIPTS / 'run_via_job.sh'),
         'regressionSha256': digest_of(Path(__file__).resolve()), 'result': 'FAIL' if failures else 'PASS'}
print('RECORD ' + json.dumps(entry, ensure_ascii=False))
if failures:
    sys.exit('FAIL %d check(s): %s' % (len(failures), ', '.join(failures)))
print('PASS capture network regression')

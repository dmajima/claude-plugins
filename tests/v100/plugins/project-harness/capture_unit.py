# -*- coding: utf-8 -*-
"""Offline checks of the capture script of project-harness (skill mock-capture).

The browser driver is replaced by a recording stand-in inside throwaway virtual environments, so no browser,
no network and no third-party package take part. Positive controls change one defense in a copy of capture.py
and expect the matching check to fail.

Run with: python -I -B tests/v100/plugins/project-harness/capture_unit.py [plugin directory]
"""
import sys

sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')
sys.dont_write_bytecode = True

import contextlib
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import tempfile
import venv
from pathlib import Path
from types import SimpleNamespace

WINDOWS = os.name == 'nt'
REPO = Path(__file__).resolve().parents[4]
PLUGIN = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else REPO / 'distributions' / 'claude-code' / 'project-harness'
SCRIPT = PLUGIN / 'skills' / 'mock-capture' / 'scripts' / 'capture' / 'capture.py'
VERSION = '161.0.8219.4'
BROWSER_SHA = 'b' * 64
TASK = '20261223_01_撮影'
SECRET = '秘密の文言-SECRET-TEXT'
PNG = 'PNG stand-in of S001'
# Real paths: a short name in TEMP (as on Windows runners) would differ from what capture.py resolves.
SANDBOX = Path(os.path.realpath(tempfile.mkdtemp(prefix='capture-unit-')))
checked = []


def passed(name):
    checked.append(name)


def digest(data):
    return hashlib.sha256(data.encode('utf-8') if isinstance(data, str) else data).hexdigest()


def load(path, name='capture_under_test'):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


capture = load(SCRIPT)


def stops(call, error, **detail):
    try:
        call()
    except capture.Stop as stop:
        assert stop.error == error, (stop.error, stop.detail, error)
        for key, value in detail.items():
            assert stop.detail.get(key) == value, (stop.detail, key, value)
        return stop
    raise AssertionError('expected Stop ' + error)


def raised(call, kind):
    try:
        call()
    except kind as error:
        return error
    raise AssertionError('expected ' + kind.__name__)


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data, str):
        path.write_text(data, encoding='utf-8', newline='')
    else:
        path.write_bytes(data)


def link_folder(target, link):
    """A junction on Windows (no privilege needed), a symbolic link elsewhere."""
    if WINDOWS:
        import _winapi
        _winapi.CreateJunction(str(target), str(link))
    else:
        os.symlink(target, link, target_is_directory=True)


def unlink_folder(link):
    if WINDOWS:
        os.rmdir(link)
    else:
        os.unlink(link)


# The stand-in driver. It records every call into record.jsonl and answers from scenario.json.
FAKE_API = (Path(__file__).resolve().parent / 'support' / 'capture_driver.py').read_text(encoding='utf-8')


def site_packages(venv_folder):
    if WINDOWS:
        return venv_folder / 'Lib' / 'site-packages'
    return venv_folder / 'lib' / ('python%d.%d' % sys.version_info[:2]) / 'site-packages'


def shell_path(root):
    folder = 'chrome-headless-shell-win64/chrome-headless-shell.exe' if WINDOWS else \
        'chrome-headless-shell-linux64/chrome-headless-shell'
    return root / '.agent/.local/plugins/design-bridge/capture/ms-playwright/chromium_headless_shell-1260' / folder


def venv_path(root):
    return root / '.agent/.local/plugins/design-bridge/capture/.venv'


def venv_python(root):
    return venv_path(root) / ('Scripts/python.exe' if WINDOWS else 'bin/python')


MOCK = ('<!doctype html><meta charset="utf-8"><title>' + SECRET + '</title>'
        '<link rel="stylesheet" href="css/site.css"><img src="img/logo.png" alt="">')


def make_project(name, driver=True, environment=True):
    root = SANDBOX / name
    write(root / '.agent/.local/work' / TASK / 'progress.md', '# 進捗\n- 対象 S001\n')
    write(root / 'specs/screens/S001.md', '# S001\n')
    write(root / 'mocks/S001.html', MOCK)
    write(root / 'mocks/S002.html', MOCK)
    write(root / 'mocks/css/site.css', 'body { color: #111 }\n')
    write(root / 'mocks/img/logo.png', b'\x89PNG logo')
    write(root / 'mocks/img/icon.svg', '<svg xmlns="http://www.w3.org/2000/svg"/>')
    if not environment:
        return root
    write(shell_path(root), 'stand-in browser')
    venv.create(venv_path(root), with_pip=False, symlinks=not WINDOWS)
    if driver:
        write(site_packages(venv_path(root)) / 'playwright' / '__init__.py', '')
        write(site_packages(venv_path(root)) / 'playwright' / 'sync_api.py', FAKE_API)
    return root


ORIGIN = 'http://mock.invalid/mocks/'
NOISY = {'SELENIUM_REMOTE_URL': 'http://127.0.0.1:9', 'PLAYWRIGHT_NODEJS_PATH': 'x', 'NODE_OPTIONS': '--no-warnings',
         'PWDEBUG': '1', 'HTTP_PROXY': 'http://127.0.0.1:9', 'HTTPS_PROXY': 'http://127.0.0.1:9',
         'PYTHONPATH': str(SANDBOX), 'PLAYWRIGHT_DOWNLOAD_HOST': 'x', 'PLAYWRIGHT_BROWSERS_PATH': 'elsewhere',
         'DEBUG': 'pw:*', 'DEBUGP': '1', 'SSL_CERT_FILE': 'x'}


def run(root, *options, screens=None, script=SCRIPT, flags=('-I', '-S', '-B', '-X', 'utf8'), extra=None,
        scenario_extra=None, seconds='1000', interpreter=None):
    """Starts capture.py the way launch.mjs does, with the stand-in driver answering from a scenario."""
    venv_folder = venv_path(root)
    site = site_packages(venv_folder)
    write(site / 'scenario.json', json.dumps({'screens': screens or {}, **(scenario_extra or {})}))
    if (site / 'record.jsonl').exists():
        (site / 'record.jsonl').unlink()
    environment = dict(os.environ, **NOISY, **(extra or {}))
    result = subprocess.run([str(interpreter or venv_python(root)), *flags, str(script), str(venv_folder),
                             str(shell_path(root)), VERSION, BROWSER_SHA, seconds, *options],
                            capture_output=True, encoding='utf-8', errors='replace', env=environment,
                            cwd=str(SANDBOX), timeout=120)
    assert result.stderr == '', result.stderr
    summary = json.loads(result.stdout)
    assert summary['tool'] == 'mock-capture' and summary['exitCode'] == result.returncode, result.stdout
    assert SECRET not in result.stdout and 'http' not in result.stdout, result.stdout
    records = []
    if (site / 'record.jsonl').exists():
        records = [json.loads(line) for line in (site / 'record.jsonl').read_text(encoding='utf-8').splitlines()]
    return result.returncode, summary, records


def base(root, *screens, more=()):
    options = ['--project-root', str(root), '--task', TASK]
    for screen in screens or ('S001',):
        options += ['--screen', screen]
    return options + list(more)


def of(records, kind):
    return [item for item in records if item['kind'] == kind]


def work(root):
    return root / '.agent/.local/work' / TASK


def log_lines(root):
    path = work(root) / 'capture-log.jsonl'
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()] if path.is_file() else []


def last_line(root):
    """The last line of the log as it was written, without its line break."""
    return (work(root) / 'capture-log.jsonl').read_bytes().split(b'\n')[-2]


def record_of(root, screen='S001'):
    return work(root) / 'capture-pending' / (screen + '.json')


def temporaries(folder):
    return [name for name in os.listdir(folder) if name.endswith('.tmp')] if folder.is_dir() else []


def names_and_options():
    table = json.loads((Path(__file__).resolve().parent / 'specimens' / 'design-ids.json').read_text(encoding='utf-8'))
    for name, check in (('screens', capture.screen_id), ('tasks', capture.task_id)):
        assert all(map(check, table[name]['accepted'])), [n for n in table[name]['accepted'] if not check(n)]
        assert not any(map(check, table[name]['refused'])), [n for n in table[name]['refused'] if check(n)]
    passed('screen and task IDs follow the table shared with local-design')

    good = ['--project-root', 'x', '--task', TASK, '--screen', 'S001']
    args = capture.parse(good)
    assert (args.width, args.height, args.settle_ms, args.timeout_ms, args.full_page, args.approved) == \
        (1280, 800, 200, 10000, True, {})
    args = capture.parse(good + ['--screen', 'S002', '--width', '4096', '--height', '1', '--no-full-page',
                                 '--settle-ms', '0', '--timeout-ms', '60000',
                                 '--replace', 'S002=' + 'a' * 64 + ':' + 'c' * 64])
    assert (args.screen, args.width, args.height, args.full_page, args.approved) == \
        (['S001', 'S002'], 4096, 1, False, {'S002': ('a' * 64, 'c' * 64)})
    old, new = 'a' * 64, 'c' * 64
    for more in (['--width', '0'], ['--width', '4097'], ['--width', '-1'], ['--width', '1e3'], ['--width', '１'],
                 ['--height', '4097'], ['--settle-ms', '10001'], ['--timeout-ms', '999'], ['--timeout-ms', '60001'],
                 ['--width', '10', '--width', '20'], ['--task', TASK], ['--project-root', 'y'], ['--screen', 'S001'],
                 ['--replace', 'S001=' + old], ['--replace', 'S002=' + old + ':' + new],
                 ['--replace', 'S001=' + old.upper() + ':' + new], ['--replace', 'S001=abc:def'], ['--replace', 'S001'],
                 ['--replace', 'S001=' + old + ':' + new, '--replace', 'S001=' + new + ':' + old],
                 ['--out-dir', 'x'], ['--proj', 'y'], ['extra'], ['--help']):
        stops(lambda: capture.parse(good + more), 'usage')
    for missing in ([], good[:2], good[:4], ['--project-root', 'x', '--screen', 'S001']):
        stops(lambda: capture.parse(missing), 'usage')
    stops(lambda: capture.parse(good[:2] + ['--task', '../x', '--screen', 'S001']), 'task', reason='invalid-id')
    stops(lambda: capture.parse(good[:4] + ['--screen', '../S001']), 'screen', reason='invalid-id')
    many = sum((['--screen', 'S%d' % i] for i in range(100)), [])
    assert len(capture.parse(good[:4] + many).screen) == 100
    stops(lambda: capture.parse(good[:4] + many + ['--screen', 'S100']), 'usage')
    passed('options are limited to 100 screens and refused without repeating the input')


def request_decisions():
    table = {'S001.html': (capture.HTML, b''), 'S002.html': (capture.HTML, b''), 'css/site.css': ('text/css', b''),
             'i.svg': (capture.SVG, b''), '../x.png': ('image/png', b'')}

    def answer(url, kind='image', method='GET', main=True):
        return capture.decide(table, 'S001.html', method, url, kind, main)

    assert answer(ORIGIN + 'S001.html', 'document') == 'S001.html'
    assert answer(ORIGIN + 'css/site.css?v=1', 'stylesheet') == 'css/site.css'
    assert answer(ORIGIN + 'css%2Fsite.css', 'stylesheet') == 'css/site.css'
    assert answer(ORIGIN + 'i.svg', 'image') == 'i.svg'
    for url, kind, method, main in [
            (ORIGIN + 'S002.html', 'document', 'GET', True), (ORIGIN + 'S001.html', 'document', 'GET', False),
            (ORIGIN + 'S001.html?x=1', 'document', 'GET', True), (ORIGIN + 'i.svg', 'document', 'GET', True),
            (ORIGIN + 'S001.html', 'document', 'POST', True), (ORIGIN + 'css/site.css', 'stylesheet', 'HEAD', True),
            ('https://mock.invalid/mocks/css/site.css', 'stylesheet', 'GET', True),
            ('http://mock.invalid:80/mocks/css/site.css', 'stylesheet', 'GET', True),
            ('http://user@mock.invalid/mocks/css/site.css', 'stylesheet', 'GET', True),
            ('http://127.0.0.1:9/mocks/css/site.css', 'stylesheet', 'GET', True),
            ('file:///etc/passwd', 'image', 'GET', True), ('http://mock.invalid/css/site.css', 'stylesheet', 'GET', True),
            ('http://mock.invalid/mocks/', 'image', 'GET', True), (ORIGIN + '%2e%2e/x.png', 'image', 'GET', True),
            (ORIGIN + '..%2fx.png', 'image', 'GET', True), (ORIGIN + 'css%5csite.css', 'stylesheet', 'GET', True),
            (ORIGIN + 'css//site.css', 'stylesheet', 'GET', True), (ORIGIN + 'css/./site.css', 'stylesheet', 'GET', True),
            (ORIGIN + 'css/site.css%3a', 'stylesheet', 'GET', True), (ORIGIN + 'css/site.css%00', 'stylesheet', 'GET', True),
            (ORIGIN + 'CSS/site.css', 'stylesheet', 'GET', True), (ORIGIN + 'missing.css', 'stylesheet', 'GET', True),
            (ORIGIN + 'i.svg', 'other', 'GET', True)]:
        assert answer(url, kind, method, main) is None, (url, kind, method, main)
    assert capture.address('画面.html') == ORIGIN + '%E7%94%BB%E9%9D%A2.html'
    assert capture.is_target(capture.address('画面.html'), '画面.html')
    for url in ('chrome-error://chromewebdata/', ORIGIN + 'S002.html', ORIGIN + 'S001.html?x', ORIGIN + 'S001.html#a',
                'http://other.invalid/mocks/S001.html', 'https://mock.invalid/mocks/S001.html', 'about:blank'):
        assert not capture.is_target(url, 'S001.html'), url
    passed('requests are answered only from the listed files')


def listing():
    root = make_project('listing', environment=False)
    mocks = root / 'mocks'
    write(mocks / '_tokens.html', '<style></style>')
    write(mocks / 'note.md', 'not served')
    write(mocks / 'data.xml', '<a/>')
    write(mocks / 'broken.html', b'\xff\xfe')
    write(mocks / 'img/LOGO2.PNG', b'upper')
    write(mocks / 'img/ロゴ.jpg', b'japanese')
    table, unreadable = capture.collect(str(root))
    assert sorted(table) == ['S001.html', 'S002.html', '_tokens.html', 'css/site.css', 'img/LOGO2.PNG', 'img/icon.svg',
                             'img/logo.png', 'img/ロゴ.jpg']
    assert table['img/LOGO2.PNG'][0] == 'image/png' and table['img/ロゴ.jpg'][0] == 'image/jpeg'
    assert unreadable == {'broken.html'}
    assert table['S001.html'] == (capture.HTML, MOCK.encode('utf-8'))
    # A Japanese file name is asked for percent-encoded.
    assert capture.decide(table, 'S001.html', 'GET', capture.address('img/ロゴ.jpg'), 'image', True) == 'img/ロゴ.jpg'
    write(mocks / 'nul.html', b'a\0b')
    assert capture.collect(str(root))[1] == {'broken.html', 'nul.html'}
    (mocks / 'nul.html').unlink()

    outside = SANDBOX / 'outside'
    write(outside / 'secret.css', 'secret')
    link_folder(outside, mocks / 'linked')
    stops(lambda: capture.collect(str(root)), 'mocks', reason='link')
    unlink_folder(mocks / 'linked')
    os.link(outside / 'secret.css', mocks / 'hard.css')
    stops(lambda: capture.collect(str(root)), 'mocks', reason='hard-link')
    (mocks / 'hard.css').unlink()
    os.link(mocks / 'note.md', mocks / 'css' / 'twice.md')
    stops(lambda: capture.collect(str(root)), 'mocks', reason='hard-link')
    (mocks / 'css' / 'twice.md').unlink()
    if not WINDOWS:
        os.symlink(outside / 'secret.css', mocks / 'file.css')
        stops(lambda: capture.collect(str(root)), 'mocks', reason='link')
        (mocks / 'file.css').unlink()
        os.mkfifo(mocks / 'pipe.css')
        stops(lambda: capture.collect(str(root)), 'mocks', reason='special-file')
        (mocks / 'pipe.css').unlink()
    else:
        import ctypes
        cloud = mocks / 'cloud.png'
        write(cloud, b'x')
        assert capture.CLOUD == 0x441000
        looked = []
        for attribute in (0x1000, 0x00040000, 0x00400000):
            if ctypes.windll.kernel32.SetFileAttributesW(str(cloud), attribute) and \
                    os.lstat(cloud).st_file_attributes & attribute:
                stops(lambda: capture.collect(str(root)), 'mocks', reason='not-downloaded')
                looked.append(attribute)
                passed('a file that is not on this disk (attribute %#x) is refused' % attribute)
        # A system may keep the two recall attributes to itself. OFFLINE can be set on any NTFS file, so this
        # check never passes without having looked at a file.
        assert 0x1000 in looked, looked
        ctypes.windll.kernel32.SetFileAttributesW(str(cloud), 0x80)
        cloud.unlink()

    for name, value, reason in (('MAX_FILE', 3, 'too-large'), ('MAX_TOTAL', 100, 'too-large'),
                                ('MAX_ENTRIES', 3, 'too-many'), ('MAX_DEPTH', 0, 'too-deep')):
        old = getattr(capture, name)
        setattr(capture, name, value)
        stops(lambda: capture.collect(str(root)), 'mocks', reason=reason)
        setattr(capture, name, old)
    moved = root / 'moved'
    mocks.rename(moved)
    stops(lambda: capture.collect(str(root)), 'mocks', reason='missing')
    link_folder(moved, mocks)
    stops(lambda: capture.collect(str(root)), 'mocks', reason='link')
    unlink_folder(mocks)
    write(mocks, 'a file')
    stops(lambda: capture.collect(str(root)), 'mocks', reason='link')
    passed('mocks/ with a link, a hard link, a special or too large file is refused')


def work_and_files():
    root = make_project('files', environment=False)
    folder = work(root)
    assert capture.project(str(root)) == str(root)
    stops(lambda: capture.project('relative'), 'project', reason='not-absolute')
    stops(lambda: capture.project(str(root / 'missing')), 'project', reason='not-a-real-folder')
    alias = SANDBOX / 'alias'
    link_folder(root, alias)
    stops(lambda: capture.project(str(alias)), 'project', reason='not-a-real-folder')
    unlink_folder(alias)
    assert capture.task_folder(str(root), TASK) == str(folder)
    stops(lambda: capture.task_folder(str(root), '20261223_09_none'), 'task', reason='missing')
    for content in ('', '\ufeff  \n', b'\xff', b'a\0', b'x' * (capture.MAX_TEXT + 1)):
        write(folder / 'progress.md', content)
        stops(lambda: capture.task_folder(str(root), TASK), 'task', reason='progress')
    (folder / 'progress.md').unlink()
    stops(lambda: capture.task_folder(str(root), TASK), 'task', reason='progress')
    write(folder / 'progress.md', '# 進捗\n')
    write(root / 'log-target', 'x')
    os.link(root / 'log-target', folder / 'capture-log.jsonl')
    stops(lambda: capture.task_folder(str(root), TASK), 'task', reason='log-not-plain')
    stops(lambda: capture.append_log(str(root), TASK, {}), 'task', reason='log-not-plain')
    (folder / 'capture-log.jsonl').unlink()
    capture.append_log(str(root), TASK, {'screen': 'S001'})
    capture.append_log(str(root), TASK, {'screen': 'S002'})
    assert log_lines(root) == [{'screen': 'S001'}, {'screen': 'S002'}]

    # A file that is swapped between the listing and the opening is not read or appended to.
    write(root / 'other.bin', b'other')
    write(root / 'listed.bin', b'listed')
    real_open = os.open

    def swapped(path, flags, *mode):
        os.replace(root / 'other.bin', path)
        return real_open(path, flags, *mode)

    os.open = swapped
    try:
        raised(lambda: capture.read_bytes(str(root / 'listed.bin'), 100), OSError)
        write(root / 'other.bin', '{}\n')
        raised(lambda: capture.append_log(str(root), TASK, {'screen': 'S003'}), OSError)
    finally:
        os.open = real_open
    write(folder / 'capture-log.jsonl', '')
    (root / '.agent/.local/work-real').mkdir()
    (root / '.agent/.local/work').rename(root / '.agent/.local/work-real/work')
    link_folder(root / '.agent/.local/work-real/work', root / '.agent/.local/work')
    stops(lambda: capture.task_folder(str(root), TASK), 'task', reason='link')
    stops(lambda: capture.append_log(str(root), TASK, {}), 'task', reason='link')
    unlink_folder(root / '.agent/.local/work')
    (root / '.agent/.local/work-real/work').rename(root / '.agent/.local/work')
    passed('the task needs its own progress file and log, reached without links and not swapped while opening')

    image, other = b'\x89PNG one', b'\x89PNG two'
    target = root / 'specs/assets/S001.png'
    assert capture.save(str(root), 'S001', image) == ('written', None)
    assert target.read_bytes() == image
    one, two = digest(image), digest(other)
    assert capture.save(str(root), 'S001', image) == ('unchanged', one)
    assert capture.save(str(root), 'S001', other) == ('confirm', one)
    assert target.read_bytes() == image and not (folder / 'capture-pending').exists()
    # Held back after a stale approval, even a missing image waits; an equal one stays as it is.
    assert capture.save(str(root), 'S004', other, True) == ('confirm', None)
    assert not (root / 'specs/assets/S004.png').exists()
    assert capture.save(str(root), 'S001', image, True) == ('unchanged', one)

    # The waiting image is kept in the work folder and put in place only while both sides still match.
    pending = folder / 'capture-pending/S001.png'
    assert capture.keep_pending(str(root), TASK, 'S001', other) == \
        '.agent/.local/work/' + TASK + '/capture-pending/S001.png'
    assert pending.read_bytes() == other and temporaries(pending.parent) == []
    assert not pending.with_suffix('.json').exists()
    record = capture.waiting_record(TASK, 'S001', one, two, 'a' * 64, [])
    capture.keep_pending(str(root), TASK, 'S001', other, record)
    assert pending.read_bytes() == other and pending.with_suffix('.json').read_bytes() == record
    assert temporaries(pending.parent) == []
    assert capture.apply_approval(str(root), TASK, 'S001', 'e' * 64, two) is None
    assert capture.apply_approval(str(root), TASK, 'S001', one, 'e' * 64) is None
    write(pending, b'changed')
    assert capture.apply_approval(str(root), TASK, 'S001', one, two) is None
    write(pending, other)
    assert target.read_bytes() == image
    assert capture.apply_approval(str(root), TASK, 'S001', one, two) == ('written', one)
    assert target.read_bytes() == other and os.listdir(pending.parent) == []
    assert capture.apply_approval(str(root), TASK, 'S001', one, two) == ('unchanged', two)
    pending.parent.rmdir()
    elsewhere = SANDBOX / 'elsewhere-pending'
    elsewhere.mkdir()
    link_folder(elsewhere, pending.parent)
    stops(lambda: capture.keep_pending(str(root), TASK, 'S001', image), 'pending', reason='link')
    unlink_folder(pending.parent)
    assert os.listdir(elsewhere) == []

    # An image that changes while it is being written over is left as the other writer made it.
    real_state = capture.output_state
    for write_it in (lambda: capture.save(str(root), 'S002', image),
                     lambda: capture.apply_approval(str(root), TASK, 'S001', two, one)):
        calls = []

        def changing(at, screen):
            calls.append(screen)
            if len(calls) == 2:
                (root / 'specs/assets' / (screen + '.png')).write_bytes(b'written by someone else')
            return real_state(at, screen)

        if calls == [] and not (folder / 'capture-pending').exists():
            capture.keep_pending(str(root), TASK, 'S001', image)
        capture.output_state = changing
        try:
            assert str(raised(write_it, capture.Failed)) == 'image-changed'
        finally:
            capture.output_state = real_state
    assert (root / 'specs/assets/S002.png').read_bytes() == b'written by someone else'
    assert target.read_bytes() == b'written by someone else' and temporaries(target.parent) == []

    write(target.parent / '.capture-0123456789abcdef.tmp', b'left')
    write(target.parent / 'note.tmp', b'not ours')
    assert capture.leftovers(str(root)) == ['specs/assets/.capture-0123456789abcdef.tmp']
    (target.parent / '.capture-0123456789abcdef.tmp').unlink()

    outside = SANDBOX / 'outside-image'
    write(outside, b'keep me')
    target.unlink()
    os.link(outside, target)
    stops(lambda: capture.save(str(root), 'S001', image), 'output', reason='image-not-plain')
    assert outside.read_bytes() == b'keep me'
    target.unlink()
    if not WINDOWS:
        os.symlink(outside, target)
        stops(lambda: capture.save(str(root), 'S001', image), 'output', reason='image-not-plain')
        target.unlink()
    target.mkdir()
    stops(lambda: capture.output_state(str(root), 'S001'), 'output', reason='image-not-plain')
    target.rmdir()
    elsewhere = SANDBOX / 'elsewhere-assets'
    elsewhere.mkdir()
    shutil.rmtree(root / 'specs/assets')
    link_folder(elsewhere, root / 'specs/assets')
    stops(lambda: capture.save(str(root), 'S001', image), 'output', reason='link')
    unlink_folder(root / 'specs/assets')
    (root / 'specs').rename(root / 'specs-moved')
    stops(lambda: capture.output_state(str(root), 'S001'), 'output', reason='no-specs-folder')
    link_folder(root / 'specs-moved', root / 'specs')
    stops(lambda: capture.output_state(str(root), 'S001'), 'output', reason='link')
    unlink_folder(root / 'specs')
    assert os.listdir(elsewhere) == [] and outside.read_bytes() == b'keep me'
    passed('images are written only under specs/assets, and a different one only after approval')


def checks_of_one_run(script):
    """One full run of a screen whose requests try to leave the listed files."""
    root = make_project('run-' + digest(str(script))[:8])
    requests = [['GET', ORIGIN + 'css/site.css', 'stylesheet', 'main'], ['GET', ORIGIN + 'img/logo.png', 'image', 'main'],
                ['GET', 'http://127.0.0.1:8/x.png', 'image', 'main'], ['GET', 'https://example.invalid/a.css', 'stylesheet', 'main'],
                ['GET', ORIGIN + '%2e%2e/%2e%2e/secret.css', 'stylesheet', 'main'], ['POST', ORIGIN + 'S001.html', 'other', 'main'],
                ['GET', ORIGIN + 'S001.html', 'document', 'child'], ['GET', ORIGIN + 'S002.html', 'document', 'main'],
                ['GET', ORIGIN + 'img/icon.svg', 'other', 'main'],
                ['GET', 'http://other.invalid/mocks/css/site.css', 'stylesheet', 'main'],
                ['GET', 'https://mock.invalid/mocks/css/site.css', 'stylesheet', 'main']]
    console = ['Refused to load the image because it violates the following Content Security Policy directive', 'warning']
    screens = {'S001.html': {'requests': requests, 'console': console, 'png': PNG}}
    code, summary, records = run(root, *base(root), screens=screens, script=script)
    outcome = summary.get('screens', [{}])[0]
    launch = of(records, 'launch')
    contexts = of(records, 'new-context')
    fulfilled = of(records, 'fulfill')
    environment = of(records, 'environment')[0]['variables'] if of(records, 'environment') else {}
    upper = {name.upper() for name in environment}
    image = root / 'specs/assets/S001.png'
    return root, records, {
        'written': code == 0 and image.is_file() and image.read_bytes() == PNG.encode() and
        outcome.get('result') == 'written' and outcome.get('pngSha256') == digest(PNG),
        'launch arguments': [item.get('args') for item in launch] == [[
            '--host-resolver-rules=MAP * ~NOTFOUND', '--proxy-server=http://127.0.0.1:9', '--proxy-bypass-list=<-loopback>']],
        'sandbox': len(launch) == 1 and launch[0].get('chromium_sandbox') is True and launch[0].get('headless') is True,
        'executable': len(launch) == 1 and launch[0].get('executable_path') == str(shell_path(root)) and
        sorted(launch[0]) == ['args', 'chromium_sandbox', 'executable_path', 'headless', 'kind'],
        'context': contexts == [{'kind': 'new-context', 'viewport': {'width': 1280, 'height': 800}, 'offline': True,
                                 'java_script_enabled': False, 'accept_downloads': False, 'service_workers': 'block'}],
        'screenshot': of(records, 'screenshot') == [{'kind': 'screenshot', 'type': 'png', 'full_page': True,
                                                     'clip': {'x': 0, 'y': 0, 'width': 1280, 'height': 900},
                                                     'animations': 'disabled'}],
        'only listed files': [item['url'] for item in fulfilled] == [ORIGIN + 'S001.html', ORIGIN + 'css/site.css',
                                                                   ORIGIN + 'img/logo.png'],
        'the rest aborted': len(of(records, 'abort')) == 9 and all(item['code'] is None for item in of(records, 'abort')),
        'policy headers': len(fulfilled) == 3 and fulfilled[0]['headers'] == {
            'Content-Type': 'text/html; charset=utf-8', 'X-DNS-Prefetch-Control': 'off',
            'Content-Security-Policy': "default-src 'none'; img-src 'self' data:; style-src 'self' data: 'unsafe-inline'; "
            "font-src 'self' data:; frame-src 'none'; form-action 'none'; base-uri 'none'"} and
        fulfilled[1]['headers'] == {'Content-Type': 'text/css; charset=utf-8'},
        'counts': outcome.get('served') == 3 and outcome.get('blocked') == 9 and outcome.get('cspBlocked') == 1,
        'environment': bool(environment) and not any(name.upper() in upper for name in NOISY if name != 'PLAYWRIGHT_BROWSERS_PATH') and
        environment.get('PLAYWRIGHT_BROWSERS_PATH') == str(shell_path(root).parents[2]) and
        environment.get('NODEFAULTCURRENTDIRECTORYINEXEPATH' if WINDOWS else 'NoDefaultCurrentDirectoryInExePath') == '1',
        'log': [{key: line.get(key) for key in ('screen', 'result', 'served', 'blocked', 'cspBlocked', 'chromium',
                                                'browserSha256', 'existingSha256', 'replaced')}
                for line in log_lines(root)] == [{'screen': 'S001', 'result': 'written', 'served': 3, 'blocked': 9,
                                                  'cspBlocked': 1, 'chromium': VERSION, 'browserSha256': BROWSER_SHA,
                                                  'existingSha256': None, 'replaced': False}],
    }


def whole_runs():
    root, records, results = checks_of_one_run(SCRIPT)
    assert all(results.values()), [name for name, ok in results.items() if not ok]
    line = log_lines(root)[0]
    assert line['mockSha256'] == digest(MOCK) and line['time'].endswith('Z')
    assert SECRET not in (work(root) / 'capture-log.jsonl').read_text(encoding='utf-8')
    assert [item['kind'] for item in records if item['kind'] in ('route', 'new-page')] == ['route', 'new-page']
    assert of(records, 'route')[0]['pattern'] == '**/*'
    passed('a run renders only listed files with the fixed launch, context and environment')

    root = make_project('several')
    screens = {'S002.html': {'url': 'chrome-error://chromewebdata/'}, 'S001.html': {'png': PNG}}
    code, summary, records = run(root, *base(root, 'S002', 'S001'), screens=screens)
    assert code == 1, summary
    assert [(item['screen'], item['result'], item.get('reason')) for item in summary['screens']] == \
        [('S002', 'failed', 'redirected'), ('S001', 'written', None)]
    assert not (root / 'specs/assets/S002.png').exists() and (root / 'specs/assets/S001.png').exists()
    assert [line['result'] for line in log_lines(root)] == ['failed', 'written']
    assert len(of(records, 'screenshot')) == 1
    passed('a refresh away from the target fails only that screen (exit 1)')

    root = make_project('redirect-late')
    code, summary, _ = run(root, *base(root), screens={'S001.html': {'urlAfter': ORIGIN + 'S002.html'}})
    assert code == 1 and summary['screens'][0]['reason'] == 'redirected' and not (root / 'specs/assets').exists()
    code, summary, records = run(root, *base(root, more=['--timeout-ms', '5000', '--settle-ms', '0']),
                                 screens={'S001.html': {'error': 'timeout'}})
    assert code == 1 and summary['screens'][0]['reason'] == 'timeout' and summary['screens'][0]['type'] == 'TimeoutError'
    assert of(records, 'goto')[0]['timeout'] == 5000 and of(records, 'default-timeout')[0]['ms'] == 5000
    code, summary, records = run(root, *base(root, more=['--settle-ms', '1234']))
    assert code == 0 and of(records, 'wait')[0]['ms'] == 1234
    passed('the timeout and settle wait reach the driver, and a late change or a timeout fails the screen')

    root = make_project('raising')
    quoting = 'the page says ' + SECRET
    for plan in ({'raise': {'at': 'goto', 'message': quoting}}, {'raise': {'at': 'evaluate', 'message': quoting}},
                 {'raise': {'at': 'screenshot', 'message': quoting}}):
        code, summary, _ = run(root, *base(root), screens={'S001.html': plan})
        assert code == 1 and summary['screens'][0]['reason'] == 'error' and summary['screens'][0]['type'] == 'RuntimeError'
    code, summary, _ = run(root, *base(root), scenario_extra={'raiseContext': quoting})
    assert code == 1 and summary['screens'][0]['type'] == 'RuntimeError', summary
    assert SECRET not in (work(root) / 'capture-log.jsonl').read_text(encoding='utf-8')
    assert not (root / 'specs/assets').exists()
    passed('exception messages that quote the mocks are never printed or logged')

    root = make_project('sizes')
    for size, more, cut, height, width in (([1280, 300], [], [], 800, 1280), ([1280, 20000], [], [], 20000, 1280),
                                           ([1281, 20001], [], ['width', 'height'], 20000, 1280),
                                           ([900, 25000], ['--width', '640', '--height', '480'], ['width', 'height'],
                                            20000, 640)):
        shutil.rmtree(root / 'specs/assets', ignore_errors=True)
        code, summary, records = run(root, *base(root, more=more), screens={'S001.html': {'size': size}})
        assert code == 0 and summary['screens'][0]['cut'] == cut, (size, summary)
        assert of(records, 'screenshot')[0]['clip'] == {'x': 0, 'y': 0, 'width': width, 'height': height}
        assert of(records, 'screenshot')[0]['full_page'] is True and of(records, 'evaluate')[0]['expression'] == capture.SIZE
    shutil.rmtree(root / 'specs/assets')
    code, summary, records = run(root, *base(root, more=['--no-full-page']))
    assert code == 0 and of(records, 'screenshot')[0] == {'kind': 'screenshot', 'type': 'png', 'animations': 'disabled'}
    assert not of(records, 'evaluate')
    code, summary, _ = run(root, *base(root), screens={'S001.html': {'size': 'tall', 'png': 'other'}})
    assert code == 1 and summary['screens'][0]['reason'] == 'render', summary
    code, summary, _ = run(root, *base(root), screens={'S001.html': {'pngSize': 64 * 1024 * 1024 + 1}})
    assert code == 1 and summary['screens'][0]['reason'] == 'image-too-large', summary
    passed('the height is cut at 20000 pixels and the width at the viewport, and a huge image fails')

    root = make_project('many')
    for extra, expected in ((499, 0), (500, 1)):
        shutil.rmtree(root / 'specs/assets', ignore_errors=True)
        requests = [['GET', 'http://192.0.2.1/%d.png' % i, 'image', 'main'] for i in range(extra)]
        code, summary, records = run(root, *base(root), screens={'S001.html': {'requests': requests}})
        assert code == expected, (extra, summary)
        assert summary['screens'][0]['served'] + summary['screens'][0]['blocked'] == extra + 1
        assert len(of(records, 'fulfill')) == 1
    assert summary['screens'][0]['reason'] == 'too-many-requests' and not (root / 'specs/assets').exists()
    # Far past the limit even a listed file is not answered any more: only the document was fulfilled.
    requests = [['GET', 'http://192.0.2.1/%d.png' % i, 'image', 'main'] for i in range(600)]
    requests.append(['GET', ORIGIN + 'css/site.css', 'stylesheet', 'main'])
    code, summary, records = run(root, *base(root), screens={'S001.html': {'requests': requests}})
    assert code == 1 and summary['screens'][0]['reason'] == 'too-many-requests', summary
    assert summary['screens'][0]['served'] + summary['screens'][0]['blocked'] == 602
    assert len(of(records, 'fulfill')) == 1 and not (root / 'specs/assets').exists()
    passed('a page with up to 500 requests is rendered, and one more fails it')

    root = make_project('existing')
    old_image = root / 'specs/assets/S001.png'
    pending = work(root) / 'capture-pending/S001.png'
    write(old_image, b'old image')
    old, new = digest(b'old image'), digest(PNG)
    code, summary, _ = run(root, *base(root), screens={'S001.html': {'png': PNG}})
    outcome = summary['screens'][0]
    assert code == 3 and (outcome['result'], outcome['existingSha256'], outcome['pngSha256']) == ('confirm', old, new), summary
    assert outcome['pendingImage'] == '.agent/.local/work/' + TASK + '/capture-pending/S001.png'
    assert pending.read_bytes() == PNG.encode() and old_image.read_bytes() == b'old image'
    assert log_lines(root)[-1]['result'] == 'confirm' and log_lines(root)[-1]['existingSha256'] == old
    approval = ['--replace', 'S001=' + old + ':' + new]
    # A waiting image that changed is not used: the screen is rendered again and waits again.
    write(pending, b'tampered')
    code, summary, records = run(root, *base(root, more=approval), screens={'S001.html': {'png': PNG}})
    assert code == 3 and summary['screens'][0]['approval'] == 'stale' and of(records, 'goto'), summary
    assert old_image.read_bytes() == b'old image' and pending.read_bytes() == PNG.encode()
    # The approved bytes are put in place without rendering, even though the mock would look different now.
    code, summary, records = run(root, *base(root, more=approval), screens={'S001.html': {'png': 'changed since'}})
    outcome = summary['screens'][0]
    assert code == 0 and (outcome['result'], outcome['replaced'], outcome['pngSha256'], outcome['mockSha256'],
                          outcome['inputs']) == ('written', True, new, digest(MOCK), 'current'), summary
    assert records == [] and old_image.read_bytes() == PNG.encode() and not pending.exists()
    assert (log_lines(root)[-1]['replaced'], log_lines(root)[-1]['existingSha256']) == (True, old)
    code, summary, records = run(root, *base(root, more=approval))
    assert code == 0 and summary['screens'][0]['result'] == 'unchanged' and records == []
    # An approval of an image that was since changed by someone else waits again.
    write(old_image, b'changed by someone else')
    code, summary, records = run(root, *base(root, more=approval), screens={'S001.html': {'png': PNG}})
    assert code == 3 and summary['screens'][0]['approval'] == 'stale', summary
    assert summary['screens'][0]['existingSha256'] == digest(b'changed by someone else')
    assert old_image.read_bytes() == b'changed by someone else' and pending.read_bytes() == PNG.encode()
    # One approval and one new screen: only the new one is rendered, in one browser.
    again = ['--replace', 'S001=' + digest(b'changed by someone else') + ':' + new]
    code, summary, records = run(root, *base(root, 'S001', 'S002', more=again), screens={'S002.html': {'png': 'two'}})
    assert code == 0 and [item['result'] for item in summary['screens']] == ['written', 'written'], summary
    assert len(of(records, 'launch')) == 1 and len(of(records, 'goto')) == 1
    # A failed screen next to a waiting one gives exit 1.
    code, summary, _ = run(root, *base(root, 'S001', 'S002'), screens={'S001.html': {'png': 'changed'}, 'S002.html': {'error': 'timeout'}})
    assert code == 1 and [item['result'] for item in summary['screens']] == ['confirm', 'failed'], summary
    assert old_image.read_bytes() == PNG.encode() and (root / 'specs/assets/S002.png').read_bytes() == b'two'
    # An approval whose image there is gone writes nothing, though the waiting image is the approved one; the
    # fresh render waits, and only a run without the approval writes it.
    old_image.unlink()
    gone = ['--replace', 'S001=' + new + ':' + digest('changed')]
    code, summary, records = run(root, *base(root, more=gone), screens={'S001.html': {'png': 'later'}})
    outcome = summary['screens'][0]
    assert code == 3 and (outcome['result'], outcome['approval'], outcome['existingSha256'], outcome['pngSha256']) == \
        ('confirm', 'stale', None, digest('later')), summary
    assert outcome['pendingImage'] == '.agent/.local/work/' + TASK + '/capture-pending/S001.png'
    assert not old_image.exists() and pending.read_bytes() == b'later' and of(records, 'goto')
    assert (log_lines(root)[-1]['result'], log_lines(root)[-1]['existingSha256']) == ('confirm', None)
    code, summary, _ = run(root, *base(root), screens={'S001.html': {'png': 'later'}})
    assert code == 0 and summary['screens'][0]['result'] == 'written' and old_image.read_bytes() == b'later'
    passed('an existing image is replaced only with the approved bytes (exit 3 until then)')

    root = make_project('precheck')
    outside = SANDBOX / 'precheck-outside'
    write(outside, b'outside')
    (root / 'specs/assets').mkdir(parents=True)
    os.link(outside, root / 'specs/assets/S002.png')
    code, summary, records = run(root, *base(root, 'S001', 'S002'))
    assert (code, summary['error'], summary['reason'], summary['screens']) == (2, 'output', 'image-not-plain', ['S002'])
    assert records == [] and not (root / 'specs/assets/S001.png').exists() and outside.read_bytes() == b'outside'
    (root / 'specs/assets/S002.png').unlink()
    write(root / 'specs/assets/.capture-00112233445566ff.tmp', b'left')
    code, summary, _ = run(root, *base(root))
    assert code == 0 and summary['leftovers'] == ['specs/assets/.capture-00112233445566ff.tmp'], summary
    passed('an unusable output stops the whole run before anything is rendered, and leftovers are reported')

    root = make_project('meanwhile')
    write(root / 'specs/assets/S001.png', b'first')
    code, summary, _ = run(root, *base(root), screens={'S001.html': {'writeFile': str(root / 'specs/assets/S001.png')}})
    assert code == 3 and summary['screens'][0]['existingSha256'] == digest(b'written by someone else'), summary
    assert (root / 'specs/assets/S001.png').read_bytes() == b'written by someone else'
    shutil.rmtree(root / 'specs/assets')
    code, summary, _ = run(root, *base(root), screens={'S001.html': {'makeFolder': str(root / 'specs/assets/S001.png')}})
    assert code == 1 and (summary['screens'][0]['reason'], summary['screens'][0]['detail']) == ('output', 'image-not-plain')
    shutil.rmtree(root / 'specs/assets')
    (work(root) / 'capture-log.jsonl').unlink()
    code, summary, _ = run(root, *base(root), screens={'S001.html': {'makeFolder': str(work(root) / 'capture-log.jsonl')}})
    assert code == 0 and summary['screens'][0]['result'] == 'written' and summary['screens'][0]['log'] == 'failed', summary
    assert 'recordSha256' not in summary['screens'][0] and summary['screens'][0]['inputs'] == 'current', summary
    passed('a change while rendering is kept, an unusable output fails the screen, and a failed log line is reported')

    root = make_project('deadline')
    code, summary, records = run(root, *base(root, 'S001', 'S002'), seconds='0')
    assert code == 1 and [item['reason'] for item in summary['screens']] == ['deadline', 'deadline'], summary
    assert not of(records, 'goto') and [line['reason'] for line in log_lines(root)] == ['deadline', 'deadline']
    passed('a run with no time left starts no screen')

    root = make_project('stops')
    code, summary, records = run(root, *base(root), scenario_extra={'launchError': SECRET})
    assert (code, summary['error'], summary['reason'], summary['type']) == (2, 'browser', 'launch', 'RuntimeError'), summary
    assert len(of(records, 'launch')) == 1 and of(records, 'launch')[0]['chromium_sandbox'] is True
    code, summary, records = run(root, *base(root), scenario_extra={'version': '1.0.0.0'})
    assert (code, summary['error'], summary['reason']) == (2, 'browser', 'version') and not of(records, 'new-context')
    assert of(records, 'browser-closed') and not (root / 'specs/assets').exists() and log_lines(root) == []
    # Approvals applied before the browser failed are reported with the stop.
    write(root / 'specs/assets/S001.png', b'first')
    capture.keep_pending(str(root), TASK, 'S001', b'second')
    code, summary, _ = run(root, *base(root, 'S001', 'S002', more=['--replace', 'S001=' + digest(b'first') + ':' + digest(b'second')]),
                           scenario_extra={'launchError': 'x'})
    assert code == 2 and [(item['screen'], item['result']) for item in summary['done']] == [('S001', 'written')], summary
    passed('without the sandbox or with another browser version nothing is rendered')

    root = make_project('input')
    for screen, more, error, reason in (('S999', (), 'screen', 'no-mock'), ('con', (), 'screen', 'invalid-id'),
                                        ('S001', ('--width', '0'), 'usage', None)):
        code, summary, records = run(root, *base(root, screen, more=more))
        assert (code, summary['error'], summary.get('reason'), records) == (2, error, reason, []), summary
    write(root / 'mocks/S005.HTML', MOCK)
    code, summary, _ = run(root, *base(root, 'S005'))
    assert (summary['error'], summary['reason']) == ('screen', 'no-mock'), summary
    write(root / 'mocks/S003.html', b'\xff')
    code, summary, records = run(root, *base(root, 'S001', 'S003'))
    assert (code, summary['error'], summary['reason'], summary['screens']) == (2, 'screen', 'encoding', ['S003'])
    code, summary, _ = run(root, '--project-root', str(root), '--task', '20261223_02_none', '--screen', 'S001')
    assert (summary['error'], summary['reason']) == ('task', 'missing'), summary
    code, summary, _ = run(root, '--project-root', str(SANDBOX / 'several'), '--task', TASK, '--screen', 'S001')
    assert (summary['error'], summary['reason']) == ('environment', 'location'), summary
    passed('wrong input stops with exit 2 before the browser starts')

    for flags in (('-I', '-B', '-X', 'utf8'), ('-S', '-B', '-X', 'utf8'), ('-I', '-S', '-X', 'utf8'), ('-I', '-S', '-B', '-X', 'utf8=0')):
        code, summary, records = run(root, *base(root), flags=flags)
        assert (code, summary['error'], records) == (2, 'launch', []), (flags, summary)
    # Another interpreter, even with the same flags, is not the one of the verified environment.
    code, summary, records = run(root, *base(root), interpreter=sys.executable)
    assert (code, summary['error'], records) == (2, 'launch', []), summary
    bare = make_project('no-driver', driver=False)
    code, summary, _ = run(bare, *base(bare))
    assert (code, summary['error'], summary['reason']) == (2, 'environment', 'packages'), summary
    broken = make_project('broken-driver')
    write(site_packages(venv_path(broken)) / 'playwright' / 'sync_api.py', 'import missing_module_of_the_driver\n')
    code, summary, _ = run(broken, *base(broken))
    assert (code, summary['error'], summary['reason']) == (2, 'environment', 'import'), summary
    passed('only the interpreter of the environment with the fixed flags is accepted')


CSS, LOGO = 'body { color: #111 }\n', b'\x89PNG logo'  # as make_project writes them
STYLE_AND_LOGO = [['GET', ORIGIN + 'css/site.css', 'stylesheet', 'main'], ['GET', ORIGIN + 'img/logo.png', 'image', 'main']]
USED = [{'path': 'mocks/css/site.css', 'sha256': digest(CSS)}, {'path': 'mocks/img/logo.png', 'sha256': digest(LOGO)}]


def checks_of_used_files(script):
    """The files that a page was answered with are noted once each, and only in the log."""
    root = make_project('used-' + digest(str(script))[:8])
    write(root / 'mocks/img/ロゴ 一覧.png', b'japanese')
    write(root / 'mocks/css/unused.css', 'b { color: red }\n')
    requests = [['GET', ORIGIN + 'img/logo.png', 'image', 'main'], ['GET', ORIGIN + 'css/site.css?v=1', 'stylesheet', 'main'],
                ['GET', ORIGIN + 'css%2Fsite.css', 'stylesheet', 'main'], ['GET', ORIGIN + 'css/site.css', 'stylesheet', 'main'],
                ['GET', ORIGIN + 'img/%E3%83%AD%E3%82%B4%20%E4%B8%80%E8%A6%A7.png', 'image', 'main'],
                ['GET', ORIGIN + 'S001.html', 'image', 'main'],  # the screen itself is the mock, not one of its files
                # None of these is answered: missing, of another host, not an image, a document in a frame.
                ['GET', ORIGIN + 'css/missing.css', 'stylesheet', 'main'],
                ['GET', 'http://other.invalid/mocks/css/unused.css', 'stylesheet', 'main'],
                ['GET', ORIGIN + 'img/icon.svg', 'other', 'main'], ['GET', ORIGIN + 'S002.html', 'document', 'child']]
    code, summary, records = run(root, *base(root), screens={'S001.html': {'requests': requests, 'png': PNG}}, script=script)
    outcome, line = summary['screens'][0], json.loads(last_line(root))
    printed = json.dumps(summary, ensure_ascii=False)
    return {
        'served': code == 0 and outcome.get('served') == 7 and outcome.get('blocked') == 4 and len(of(records, 'fulfill')) == 7,
        'used files': line.get('resources') == USED + [{'path': 'mocks/img/ロゴ 一覧.png', 'sha256': digest('japanese')}],
        'names only in the log': 'resources' not in outcome and
        not any(name in printed for name in ('mocks/', 'site.css', 'logo.png', 'ロゴ', 'missing', 'other.invalid')),
        'inputs': (outcome.get('inputs'), line.get('inputs'), line.get('mockSha256')) == ('current', 'current', digest(MOCK)),
        'digest of the line': outcome.get('recordSha256') == digest(last_line(root)),
    }


WAITING = {  # what happens between the capture and the approval, and what the approval then says about the inputs
    'same': (lambda root: None, 'current'),
    'unused': (lambda root: write(root / 'mocks/img/icon.svg', '<svg/>'), 'current'),
    'html': (lambda root: write(root / 'mocks/S001.html', MOCK + '<p>'), 'changed'),
    'style': (lambda root: write(root / 'mocks/css/site.css', 'body { color: #222 }\n'), 'changed'),
    'part gone': (lambda root: (root / 'mocks/img/logo.png').unlink(), 'changed'),
    'no record': (lambda root: record_of(root).unlink(), 'unrecorded'),
    'broken record': (lambda root: write(record_of(root), '{"version":1'), 'unrecorded'),
    'record of another screen': (lambda root: write(record_of(root), capture.waiting_record(
        TASK, 'S002', digest('old image'), digest(PNG), digest(MOCK), USED)), 'unrecorded'),
}


def checks_of_waiting(script, names=tuple(WAITING)):
    """From a waiting image to its approval. The approved image is put in place in every case, without rendering,
    and the outcome names what it was rendered from, not what is there now."""
    old, new = digest('old image'), digest(PNG)
    results = {}
    for name in names:
        root = make_project('waiting-%s-%s' % (name.replace(' ', '-'), digest(str(script))[:8]))
        image, pending = root / 'specs/assets/S001.png', work(root) / 'capture-pending'
        write(image, 'old image')
        screens = {'S001.html': {'requests': STYLE_AND_LOGO, 'png': PNG}}
        code, summary, _ = run(root, *base(root), screens=screens, script=script)
        written = code == 3 and summary['screens'][0]['inputs'] == 'current' and record_of(root).is_file() and \
            record_of(root).read_bytes() == capture.waiting_record(TASK, 'S001', old, new, digest(MOCK), USED)
        change, inputs = WAITING[name]
        if record_of(root).exists():
            change(root)
        code, summary, records = run(root, *base(root, more=['--replace', 'S001=' + old + ':' + new]), screens=screens,
                                     script=script)
        outcome, line = summary['screens'][0], json.loads(last_line(root))
        known = inputs != 'unrecorded'
        results[name] = written and code == 0 and records == [] and image.read_bytes() == PNG.encode() and \
            (outcome['result'], outcome['replaced'], outcome['inputs'], outcome['mockSha256']) == \
            ('written', True, inputs, digest(MOCK) if known else None) and 'resources' not in outcome and \
            (line['inputs'], line['mockSha256']) == (inputs, outcome['mockSha256']) and \
            line['resources'] == (USED if known else None) and \
            outcome['recordSha256'] == digest(last_line(root)) and os.listdir(pending) == []
    return results


def refused_records(module):
    """Whatever does not have exactly the form of waiting_record for this approval is no record."""
    root = make_project('records-' + module.__name__, environment=False)
    old, new, mock = digest('old'), digest('new'), digest(MOCK)
    path = record_of(root)

    def read():
        return module.read_waiting(str(root), TASK, 'S001', old, new)

    def built(resources=USED, task=TASK, screen='S001', existing=old, image=new, html=mock):
        return module.waiting_record(task, screen, existing, image, html, resources)

    def used(name, value=digest(CSS)):
        return built([{'path': name, 'sha256': value}])

    good = built()
    text = good.decode('utf-8')
    for resources in ([], USED):
        write(path, built(resources))
        assert read() == (mock, resources)
    many = [{'path': 'mocks/%06d.css' % i, 'sha256': digest(CSS)} for i in range(45000)]
    assert len(built(many)) > 4 * 1024 * 1024
    refused = {
        'empty': b'', 'not JSON': b'{', 'not UTF-8': b'\xff\xfe', 'a list': b'[]\n', 'null': b'null\n', 'a number': b'1\n',
        'no line break': good[:-1], 'more after it': good + b' ', 'a byte order mark': b'\xef\xbb\xbf' + good,
        'indented': json.dumps(json.loads(text), ensure_ascii=False, indent=1).encode() + b'\n',
        'another version': good.replace(b'"version":1', b'"version":2'),
        'a true version': good.replace(b'"version":1', b'"version":true'),
        'no version': good.replace(b'"version":1,', b''), 'one more key': good.replace(b'"version":1', b'"version":1,"x":1'),
        'a repeated key': good.replace(b'"version":1', b'"version":1,"version":1'),
        'another task': built(task='20261223_02_x'), 'another screen': built(screen='S002'),
        'another image there': built(existing=digest('x')), 'no image there': built(existing=None),
        'another waiting image': built(image=digest('x')),
        'an upper case digest': built(html=mock.upper()), 'a short digest': built(html=mock[:-1]),
        'a longer digest': built(html=mock + '0'), 'no digest': built(html=None), 'a number as digest': built(html=1),
        'no list': built(None), 'an object': built({}), 'a text': built('x'), 'no objects': built([1]),
        'one more key of a file': built([{**USED[0], 'x': 1}]), 'a file without a digest': built([{'path': 'mocks/a.css'}]),
        'a wrong digest of a file': used('mocks/a.css', 'x'), 'a number as name': used(1),
        'out of order': built(USED[::-1]), 'twice': built([USED[0], USED[0]]), 'the screen itself': used('mocks/S001.html'),
        'a lone surrogate': good.replace(b'site.css', b'\\ud800.css'), 'NaN': good.replace(b'"version":1', b'"version":NaN'),
        'deeply nested': b'[' * 200000, 'too large': built(many),
        **{'the name ' + name: used(name) for name in (
            'specs/a.css', 'mocks', 'mocks/', '/mocks/a.css', 'mocks/../a.css', 'mocks/./a.css', 'mocks//a.css',
            'mocks/a\\b.css', 'mocks/C:a.css', 'mocks/a\0.css', 'Mocks/a.css', '../mocks/a.css')}}
    for name, data in refused.items():
        write(path, data)
        assert read() is None, name
    write(path, good)
    assert read() == (mock, USED)

    # The file itself: missing, a folder, a second name of another file, or reached through a link.
    path.unlink()
    assert read() is None
    path.mkdir()
    assert read() is None
    path.rmdir()
    outside = SANDBOX / ('record-outside-' + module.__name__)
    write(outside, good)
    os.link(outside, path)
    assert read() is None and outside.read_bytes() == good
    # Nor is anything written over it: the capture that has to wait fails, with the waiting image as it was.
    write(path.with_suffix('.png'), b'waiting')
    stops(lambda: module.keep_pending(str(root), TASK, 'S001', b'image', good), 'pending', reason='not-plain')
    assert path.with_suffix('.png').read_bytes() == b'waiting' and os.lstat(outside).st_nlink == 2
    path.unlink()
    if not WINDOWS:
        os.symlink(outside, path)
        assert read() is None
        path.unlink()
    path.with_suffix('.png').unlink()
    path.parent.rmdir()
    elsewhere = SANDBOX / ('records-elsewhere-' + module.__name__)
    write(elsewhere / 'S001.json', good)
    link_folder(elsewhere, path.parent)
    assert read() is None
    unlink_folder(path.parent)


def inputs_of_images():
    results = checks_of_used_files(SCRIPT)
    assert all(results.values()), [name for name, ok in results.items() if not ok]
    # The order is the one of JavaScript, by UTF-16 units: a character past U+FFFF comes before U+FF9B.
    assert sorted(['\uff9b', '\U00020bb7', 'a'], key=capture.listed_order) == ['a', '\U00020bb7', '\uff9b']
    passed('the files that went into an image are noted once each in the log, bound by the digest of its line')

    results = checks_of_waiting(SCRIPT)
    assert all(results.values()), [name for name, ok in results.items() if not ok]
    passed('an approval says whether the mock or a file it used changed since the capture, or that no record is there')

    refused_records(capture)
    passed('a record that is not exactly what the capture writes is not used, and nothing is written over a link')

    # An older version left a waiting image without a record, and one of an older image may still lie beside it.
    root = make_project('older-version')
    write(root / 'specs/assets/S001.png', 'old image')
    approval = ['--replace', 'S001=' + digest('old image') + ':' + digest(PNG)]
    for left in (None, capture.waiting_record(TASK, 'S001', digest('old image'), digest('older'), digest(MOCK), USED)):
        write(root / 'specs/assets/S001.png', 'old image')
        capture.keep_pending(str(root), TASK, 'S001', PNG.encode())
        if left:
            write(record_of(root), left)
        code, summary, records = run(root, *base(root, more=approval))
        outcome = summary['screens'][0]
        assert code == 0 and records == [] and (outcome['result'], outcome['inputs'], outcome['mockSha256']) == \
            ('written', 'unrecorded', None), summary
        assert os.listdir(record_of(root).parent) == [] and json.loads(last_line(root))['resources'] is None
    # Approved again: the image is there already, and nothing is known about it any more.
    code, summary, _ = run(root, *base(root, more=approval))
    assert (code, summary['screens'][0]['result'], summary['screens'][0]['inputs']) == (0, 'unchanged', 'unrecorded'), summary
    # A run that was stopped between the image and the clean-up left both, and the record still counts.
    capture.keep_pending(str(root), TASK, 'S001', PNG.encode(), capture.waiting_record(
        TASK, 'S001', digest('old image'), digest(PNG), digest(MOCK), USED))
    code, summary, _ = run(root, *base(root, more=approval))
    assert (code, summary['screens'][0]['result'], summary['screens'][0]['inputs']) == (0, 'unchanged', 'current'), summary
    passed('a waiting image of an older version is put in place with unknown inputs')

    # Each screen has its own line and its own files, whatever happens to the others.
    root = make_project('mixed')
    write(root / 'mocks/S003.html', '<p>three')
    for name in ('S001', 'S002'):
        write(root / 'specs/assets' / (name + '.png'), 'old image')
    screens = {'S001.html': {'requests': STYLE_AND_LOGO, 'png': PNG}, 'S002.html': {'requests': STYLE_AND_LOGO[:1], 'png': 'two'},
               'S003.html': {'error': 'timeout'}}
    code, summary, _ = run(root, *base(root, 'S001'), screens=screens)
    assert code == 3, summary
    write(root / 'mocks/css/site.css', 'body { color: #222 }\n')
    code, summary, _ = run(root, *base(root, 'S003', 'S002', 'S001', more=approval), screens=screens)
    lines = (work(root) / 'capture-log.jsonl').read_bytes().split(b'\n')[1:-1]
    logged = {json.loads(line)['screen']: line for line in lines}
    changed = [{'path': 'mocks/css/site.css', 'sha256': digest('body { color: #222 }\n')}]
    assert code == 1 and len(lines) == 3, summary
    assert [(item['screen'], item['result'], item['inputs']) for item in summary['screens']] == \
        [('S003', 'failed', None), ('S002', 'confirm', 'current'), ('S001', 'written', 'changed')], summary
    assert [json.loads(logged[name])['resources'] for name in ('S001', 'S002', 'S003')] == [USED, changed, None]
    assert all(item['recordSha256'] == digest(logged[item['screen']]) for item in summary['screens'])
    assert os.listdir(record_of(root).parent) != [] and not record_of(root).exists() and record_of(root, 'S002').is_file()
    passed('each screen of a run has its own line and files, also beside a failed one')

    # Before a stop, what was done is in the summary without the names of the files.
    root = with_faults(make_project('stopped-inputs'), 'exit')
    code, summary, _ = run(root, *base(root), screens={'S001.html': {'requests': STYLE_AND_LOGO, 'png': PNG}})
    done = summary.get('done', [{}])[0]
    assert code == 2 and (done.get('result'), done.get('inputs')) == ('written', 'current') and 'resources' not in done, summary
    assert done['recordSha256'] == digest(last_line(root)) and json.loads(last_line(root))['resources'] == USED
    passed('a stopped run names no files in its summary either')

    # A record that cannot be kept fails the screen, as a waiting image that cannot be kept does.
    root = make_project('unusable-record')
    write(root / 'specs/assets/S001.png', 'old image')
    outside = SANDBOX / 'record-behind-a-link'
    write(outside, 'keep me')
    record_of(root).parent.mkdir()
    os.link(outside, record_of(root))
    code, summary, _ = run(root, *base(root), screens={'S001.html': {'png': PNG}})
    outcome = summary['screens'][0]
    assert code == 1 and (outcome['result'], outcome['reason'], outcome['detail'], outcome['inputs']) == \
        ('failed', 'pending', 'not-plain', None), summary
    assert 'pendingImage' not in outcome and os.listdir(record_of(root).parent) == ['S001.json']
    assert outside.read_bytes() == b'keep me' and (root / 'specs/assets/S001.png').read_bytes() == b'old image'
    passed('a record behind a link is not written over, and the screen fails')


def deadline_rule(module):
    """One more screen starts only while two loads, the settle wait and 5 seconds still fit. The clock is
    replaced, so the limit is checked to the millisecond whatever the speed of this machine."""
    root = make_project('deadline-rule-' + module.__name__, environment=False)
    options = module.parse(['--project-root', str(root), '--task', TASK, '--screen', 'S001', '--screen', 'S002',
                            '--timeout-ms', '4000', '--settle-ms', '1500'])  # 2 * 4 + 1.5 + 5 = 14.5 seconds
    real, clock = (module.time, module.capture_screen), [100.0]

    def one_screen(browser, root, task, table, screen, options):
        clock[0] += 0.001  # one more screen is now a millisecond too late
        return {'screen': screen, 'result': 'written'}

    browser = SimpleNamespace(version=VERSION, close=lambda: None)
    playwright = SimpleNamespace(chromium=SimpleNamespace(launch=lambda **given: browser))
    module.time, module.capture_screen = SimpleNamespace(monotonic=lambda: clock[0]), one_screen
    try:
        assert module.time_for_screen(114.5, options) is True
        assert module.time_for_screen(114.4999, options) is False
        table = {name + '.html': (module.HTML, b'') for name in ('S001', 'S002')}
        outcomes = module.render(lambda: contextlib.nullcontext(playwright), str(root), table, options, 'no browser',
                                 VERSION, BROWSER_SHA, 114.5, {})
    finally:
        module.time, module.capture_screen = real
    assert [(item['screen'], item['result'], item.get('reason')) for item in outcomes] == \
        [('S001', 'written', None), ('S002', 'failed', 'deadline')], outcomes


def with_faults(root, *names):
    """A stand-in driver of this project alone that fails at the named steps, quoting the secret."""
    faults = {
        'close': "def _close(self):\n    record('browser-closed')\n    raise OSError('cannot close ' + %r)\n"
                 "Browser.close = _close\n",
        'exit': "def _exit(self, *exception):\n    raise RuntimeError('cannot stop ' + %r)\n"
                "sync_playwright.__exit__ = _exit\n",
        'enter': "def _enter(self):\n    raise RuntimeError('cannot start ' + %r)\n"
                 "sync_playwright.__enter__ = _enter\n",
        'import': "raise RuntimeError('cannot import ' + %r)\n",
    }
    write(site_packages(venv_path(root)) / 'playwright' / 'sync_api.py',
          FAKE_API + ''.join('\n\n' + faults[name] % SECRET for name in names))
    return root


def checks_of_faults(script):
    """A browser that fails to close, and a driver that fails before or after the screens were done: what was
    done, and the temporary images left in specs/assets, stay in the summary."""
    tag = digest(str(script))[:8]
    left = 'specs/assets/.capture-00112233445566ff.tmp'

    def prepared(name, *faults):
        root = with_faults(make_project(name + '-' + tag), *faults)
        write(root / left, b'left')
        return root

    def done(summary):
        return [(item['screen'], item['result'], item['replaced']) for item in summary.get('done', [])]

    root = prepared('close-fails', 'close')
    code, summary, _ = run(root, *base(root, 'S001', 'S002'), script=script)
    closed = code == 0 and summary.get('browserClose') == 'OSError' and summary.get('leftovers') == [left] and \
        [item['result'] for item in summary.get('screens', [])] == ['written', 'written']
    root = prepared('exit-fails', 'exit')
    code, summary, _ = run(root, *base(root, 'S001', 'S002'), script=script)
    exited = code == 2 and (summary.get('error'), summary.get('type')) == ('unexpected', 'RuntimeError') and \
        done(summary) == [('S001', 'written', False), ('S002', 'written', False)] and \
        summary.get('leftovers') == [left] and (root / 'specs/assets/S002.png').is_file()
    root = prepared('launch-fails')
    code, summary, _ = run(root, *base(root), script=script, scenario_extra={'launchError': 'x'})
    launched = code == 2 and summary.get('error') == 'browser' and summary.get('leftovers') == [left]
    root = prepared('import-fails', 'import')
    code, summary, _ = run(root, *base(root), script=script)
    imported = code == 2 and (summary.get('error'), summary.get('type')) == ('unexpected', 'RuntimeError') and \
        summary.get('leftovers') == [left]
    root = prepared('enter-fails', 'enter')
    write(root / 'specs/assets/S001.png', b'first')
    capture.keep_pending(str(root), TASK, 'S001', b'second')
    approval = ['--replace', 'S001=' + digest(b'first') + ':' + digest(b'second')]
    code, summary, _ = run(root, *base(root, 'S001', 'S002', more=approval), script=script)
    entered = code == 2 and summary.get('error') == 'unexpected' and done(summary) == [('S001', 'written', True)]
    root = prepared('close-and-version', 'close')
    code, summary, _ = run(root, *base(root), script=script, scenario_extra={'version': '1.0.0.0'})
    both = code == 2 and \
        (summary.get('error'), summary.get('reason'), summary.get('browserClose')) == ('browser', 'version', 'OSError')
    return {'close': closed, 'exit': exited, 'launch': launched, 'import': imported, 'enter': entered,
            'close and version': both}


def approval_faults(module):
    """A failure while an approved image is put in place fails that screen only."""
    root = make_project('applying-' + module.__name__, environment=False)
    names = ('S001', 'S002', 'S003')
    images = {name: root / 'specs/assets' / (name + '.png') for name in names}
    more = []
    for name in names:
        write(images[name], 'old ' + name)
        module.keep_pending(str(root), TASK, name, ('new ' + name).encode())
        more += ['--screen', name, '--replace', name + '=' + digest('old ' + name) + ':' + digest('new ' + name)]
    options = module.parse(['--project-root', str(root), '--task', TASK] + more)
    real_state, real_replace, looks = module.output_state, os.replace, []

    def changing(at, screen):  # the second look is the one right before the rename
        looks.append(screen)
        if screen == 'S001' and looks.count(screen) == 2:
            write(images[screen], 'written by someone else')
        return real_state(at, screen)

    def refusing(source, target):
        if os.path.basename(target) == 'S002.png':
            raise PermissionError('refused ' + SECRET)
        return real_replace(source, target)

    module.output_state, os.replace = changing, refusing
    try:  # only approvals: no driver is started
        outcomes = module.render(None, str(root), {}, options, 'no browser', VERSION, BROWSER_SHA, 0, {})
    finally:
        module.output_state, os.replace = real_state, real_replace
    assert [(item['screen'], item['result'], item.get('reason'), item.get('type'), item['replaced'])
            for item in outcomes] == [('S001', 'failed', 'image-changed', None, False),
                                      ('S002', 'failed', 'error', 'PermissionError', False),
                                      ('S003', 'written', None, None, True)], outcomes
    assert [images[name].read_bytes() for name in names] == [b'written by someone else', b'old S002', b'new S003']
    assert temporaries(root / 'specs/assets') == [] and (work(root) / 'capture-pending/S002.png').is_file()
    assert SECRET not in json.dumps(outcomes, ensure_ascii=False)
    assert [line['result'] for line in log_lines(root)] == ['failed', 'failed', 'written']


def stops_and_approvals():
    deadline_rule(capture)
    passed('one more screen starts only while two loads, the settle wait and 5 seconds fit')

    results = checks_of_faults(SCRIPT)
    assert all(results.values()), [name for name, ok in results.items() if not ok]
    # An error of another kind between two approvals: what was already applied is in the stop.
    root = make_project('stop-between', environment=False)
    for name in ('S001', 'S002'):
        write(root / 'specs/assets' / (name + '.png'), b'old')
        capture.keep_pending(str(root), TASK, name, b'new')
    options = capture.parse(['--project-root', str(root), '--task', TASK] + sum(
        (['--screen', name, '--replace', name + '=' + digest(b'old') + ':' + digest(b'new')]
         for name in ('S001', 'S002')), []))
    real_record, seen = capture.record_outcome, []

    def failing(*given):
        seen.append(given)
        if len(seen) == 2:
            raise RuntimeError(SECRET)
        return real_record(*given)

    capture.record_outcome = failing
    try:
        stop = stops(lambda: capture.render(None, str(root), {}, options, 'x', VERSION, BROWSER_SHA, 0, {}),
                     'unexpected', type='RuntimeError')
    finally:
        capture.record_outcome = real_record
    assert [(item['screen'], item['result']) for item in stop.detail['done']] == [('S001', 'written')], stop.detail
    passed('a failed close or a failing driver keeps the screens done and the leftovers in the summary')

    root = make_project('pending-lost')
    target, pending = root / 'specs/assets/S001.png', work(root) / 'capture-pending/S001.png'
    write(target, b'old image')
    approval = ['--replace', 'S001=' + digest(b'old image') + ':' + digest(PNG)]
    screens = {'S001.html': {'png': PNG}}
    assert run(root, *base(root), screens=screens)[0] == 3 and pending.is_file()
    pending.unlink()
    code, summary, records = run(root, *base(root, more=approval), screens=screens)
    outcome = summary['screens'][0]
    assert code == 3 and (outcome['result'], outcome['approval'], outcome['existingSha256']) == \
        ('confirm', 'stale', digest(b'old image')), summary
    assert of(records, 'goto') and target.read_bytes() == b'old image' and pending.read_bytes() == PNG.encode()
    passed('an approval whose waiting image is gone renders again and leaves the image there')

    # The approved bytes under a second name of a file outside the project are not used.
    outside = SANDBOX / 'approved-outside'
    write(outside, PNG)
    pending.unlink()
    os.link(outside, pending)
    code, summary, _ = run(root, *base(root, more=approval), screens=screens)
    outcome = summary['screens'][0]
    assert code == 1 and (outcome['result'], outcome['reason'], outcome['detail'], outcome['approval']) == \
        ('failed', 'pending', 'not-plain', 'stale'), summary
    assert target.read_bytes() == b'old image' and outside.read_bytes() == PNG.encode()
    assert os.lstat(pending).st_nlink == 2
    passed('a waiting image with a hard link is not used, and the file behind it stays as it was')

    approval_faults(capture)
    passed('a failure while an approved image is put in place fails that screen only')


def positive_controls():
    """Each change removes one defense. The matching check has to fail on the changed copy."""
    source = SCRIPT.read_text(encoding='utf-8')

    def changed_copy(before, after, name):
        assert source.count(before) >= 1, before
        copy = SANDBOX / name / 'capture.py'
        write(copy, source.replace(before, after))
        return copy

    changes = [
        ('launch arguments', "'--proxy-server=http://127.0.0.1:9',\n               ", ''),
        ('sandbox', 'chromium_sandbox=True', 'chromium_sandbox=False'),
        ('executable', 'executable_path=shell, ', ''),
        ('context', 'offline=True', 'offline=False'),
        ('context', 'java_script_enabled=False', 'java_script_enabled=True'),
        ('context', "service_workers='block'", "service_workers='allow'"),
        ('screenshot', ", animations='disabled')\n        else:", ')\n        else:'),
        ('only listed files', " or parts.scheme != 'http' or parts.netloc != ORIGIN:", ':'),
        ('the rest aborted', "if resource_type == 'document' and", 'if False and'),
        ('policy headers', "; base-uri 'none'", ''),
        ('policy headers', "'X-DNS-Prefetch-Control': 'off'", "'X-DNS-Prefetch-Control': 'on'"),
        ('counts', "if 'Content Security Policy' in message.text:", 'if False:'),
        ('environment', 'del os.environ[name]', 'pass'),
        ('log', "        outcome['recordSha256'] = append_log(root, task, record)\n", '        pass\n'),
    ]
    for index, (check, before, after) in enumerate(changes):
        assert source.count(before) == 1, (before, source.count(before))
        results = checks_of_one_run(changed_copy(before, after, 'changed-%d' % index))[2]
        assert results[check] is False, (index, check, before)
    caught = len(changes)
    # What is noted about the files of an image, and what an approval makes of it.
    noted = [
        ('used files', '            self.used.add(name)\n', ''),
        ('used files', 'sorted(guard.used - {guard.key}, key', 'sorted(guard.used, key'),
        ('used files', 'sorted(guard.used - {guard.key}, key', 'sorted(set(guard.table) - {guard.key}, key'),
        ('names only in the log', " in outcome.items() if name != 'resources'}", ' in outcome.items()}'),
        ('digest of the line', '    return sha256(line)\n', "    return sha256(line + b'\\n')\n"),
    ]
    for index, (check, before, after) in enumerate(noted):
        assert source.count(before) == 1, (before, source.count(before))
        results = checks_of_used_files(changed_copy(before, after, 'noted-%d' % index))
        assert results[check] is False and results['served'], (index, check, results)
    answers = [
        ('html', "wanted = [(PREFIX[1:] + screen + '.html', mock)] + [", 'wanted = ['),
        ('style', ", mock)] + [(item['path'], item['sha256']) for item in resources]\n", ', mock)]\n'),
        ('part gone', 'return all(name in table and sha256(', 'return all(name not in table or sha256('),
        ('no record', "                       inputs='unrecorded')\n", "                       inputs='current')\n"),
        ('record of another screen', 'data != waiting_record(task, screen, old, new, mock, resources) or', 'False or'),
        ('html', 'outcome.update(mockSha256=mock, resources=resources,',
         "outcome.update(mockSha256=sha256(table[screen + '.html'][1]), resources=resources,"),
        ('same', "    for name in (screen + '.png', screen + '.json'):\n", "    for name in (screen + '.png',):\n"),
        ('same', "        files.append((os.path.join(base, screen + '.json'), record))\n", '        pass\n'),
        ('same', '    waiting = read_waiting(root, task, screen, old, new)  # before', '    waiting = None  # before'),
    ]
    for index, (name, before, after) in enumerate(answers):
        assert source.count(before) == 1, (before, source.count(before))
        results = checks_of_waiting(changed_copy(before, after, 'answers-%d' % index), (name,))
        assert results == {name: False}, (index, results)
    caught += len(noted) + len(answers)

    def module(before, after, name):
        assert source.count(before) == 1, (before, source.count(before))
        return load(changed_copy(before, after, name), name.replace('-', '_'))

    # Each part of the check of a record, its size and the refusal of a link in its place.
    for index, (before, after) in enumerate((
            ('data != waiting_record(task, screen, old, new, mock, resources) or', 'False or'),
            ("not all(DIGEST.fullmatch(value) for value in [mock] + [item['sha256'] for item in resources]) or", 'False or'),
            ('not all(resource_name(name) for name in names) or ', 'False or '),
            ("PREFIX[1:] + screen + '.html' in names or", 'False or'),
            ('names != sorted(set(names), key=listed_order)', 'False'),
            ('MAX_RECORD = 4 * 1024 * 1024', 'MAX_RECORD = 64 * 1024 * 1024'),
            ("data = read_bytes(os.path.join(base, screen + '.json'), MAX_RECORD)",
             "data = open(os.path.join(base, screen + '.json'), 'rb').read(MAX_RECORD)"),
            ('    for target, _ in files:\n', '    for target, _ in files[:1]:\n'))):
        raised(lambda: refused_records(module(before, after, 'control-record-%d' % index)), AssertionError)
        caught += 1

    root = make_project('control-files', environment=False)
    write(SANDBOX / 'control-outside', b'outside')
    # A file that is not served is only checked while listing; a served one is checked again when read.
    os.link(SANDBOX / 'control-outside', root / 'mocks/hard.md')
    assert 'S001.html' in module('if info.st_nlink != 1:\n', 'if False:\n', 'control-nlink').collect(str(root))[0]
    (root / 'mocks/hard.md').unlink()
    changed = module('    if previous is not None or hold:\n        return', '    if False:\n        return', 'control-confirm')
    write(root / 'specs/assets/S001.png', b'old')
    assert changed.save(str(root), 'S001', b'new') == ('written', digest(b'old'))
    changed = module('if previous != old or data is None or sha256(data) != new:', 'if data is None:', 'control-approval')
    changed.keep_pending(str(root), TASK, 'S001', b'unapproved')
    assert changed.apply_approval(str(root), TASK, 'S001', 'e' * 64, 'f' * 64)[0] == 'written'
    changed = module('return stat.S_ISREG(opened.st_mode) and opened.st_nlink == 1 and os.path.samestat(listed, opened)',
                     'return True', 'control-swap')
    write(root / 'other.bin', b'other!')
    write(root / 'listed.bin', b'listed')
    real_open = os.open

    def swapped(path, flags, *mode):
        os.replace(root / 'other.bin', path)
        return real_open(path, flags, *mode)

    os.open = swapped
    try:
        assert changed.read_bytes(str(root / 'listed.bin'), 100) == b'other!'
    finally:
        os.open = real_open
    changed = module('        if output_state(root, screen)[1] != previous:\n            raise Failed',
                     '        if False:\n            raise Failed', 'control-meanwhile')
    real_state = changed.output_state
    calls = []

    def changing(at, screen):
        calls.append(screen)
        if len(calls) == 2:
            write(root / 'specs/assets/S002.png', b'written by someone else')
        return real_state(at, screen)

    changed.output_state = changing
    assert changed.save(str(root), 'S002', b'mine') == ('written', None)
    assert (root / 'specs/assets/S002.png').read_bytes() == b'mine'
    caught += 5
    if WINDOWS:  # elsewhere lstat already reports a link as something other than a folder
        changed = module('if linked(path, info) or not stat.S_ISDIR(info.st_mode):',
                         'if not stat.S_ISDIR(info.st_mode):', 'control-folder')
        shutil.rmtree(root / 'specs/assets')
        target = SANDBOX / 'control-assets'
        target.mkdir()
        link_folder(target, root / 'specs/assets')
        changed.save(str(root), 'S001', b'escaped')
        assert (target / 'S001.png').read_bytes() == b'escaped'
        unlink_folder(root / 'specs/assets')
        caught += 1

    for name, before, after, screens, options, check in (
            ('control-redirect', "if not is_target(page.url, guard.key):\n            raise Failed('redirected')", 'pass',
             {'S001.html': {'url': 'chrome-error://chromewebdata/'}}, {}, lambda code, summary, root: code == 0),
            ('control-deadline', 'return time.monotonic() + ', 'return True or time.monotonic() + ',
             {}, {'seconds': '0'}, lambda code, summary, root: code == 0),
            ('control-interpreter', 'if not interpreter_of(venv):', 'if False:',
             {}, {'interpreter': sys.executable}, lambda code, summary, root: summary.get('error') != 'launch'),
    ):
        copy = changed_copy(before, after, name)
        project = make_project(name + '-project')
        code, summary, _ = run(project, *base(project), screens=screens, script=copy, **options)
        assert check(code, summary, project), (name, summary)
        caught += 1

    # Without holding back after a stale approval, a fresh render is written over a removed image.
    before = 'save(root, screen, image, screen in options.approved)'
    assert source.count(before) == 1, before
    project = make_project('control-stale-project')
    code, summary, _ = run(project, *base(project, more=['--replace', 'S001=' + 'e' * 64 + ':' + 'f' * 64]),
                           script=changed_copy(before, 'save(root, screen, image)', 'control-stale'))
    assert code == 0 and (project / 'specs/assets/S001.png').is_file(), summary
    caught += 1
    # Without the check of every output before the start, the first image is written and the second fails late.
    before = '        for screen in options.screen:\n            output_state(root, screen)\n'
    assert source.count(before) == 1, before
    project = make_project('control-precheck-project')
    (project / 'specs/assets').mkdir(parents=True)
    os.link(SANDBOX / 'control-outside', project / 'specs/assets/S002.png')
    code, summary, _ = run(project, *base(project, 'S001', 'S002'),
                           script=changed_copy(before, '', 'control-precheck'))
    assert code == 1 and (project / 'specs/assets/S001.png').is_file(), summary
    assert (SANDBOX / 'control-outside').read_bytes() == b'outside'
    caught += 1

    # A deadline rule with one term weakened is caught at the limit.
    for name, before, after in (('control-load', '2 * options.timeout_ms', '1 * options.timeout_ms'),
                                ('control-settle', ' + options.settle_ms', '')):
        changed = module(before, after, name)
        raised(lambda: deadline_rule(changed), AssertionError)
        caught += 1
    # Each way a stop keeps what was done, and a failed close of the browser.
    for name, before, after, check in (
            ('control-close', '                    try:\n                        browser.close()\n'
             '                    except Exception as error:  # nothing more is rendered, so the results stand\n'
             "                        notes['browserClose'] = type(error).__name__\n",
             '                    browser.close()\n', 'close'),
            ('control-done', '    except Exception as error:  # only the type: a message may quote the mocks\n        stop =',
             '    except Stop as error:\n        stop =', 'exit'),
            ('control-stop-notes', 'return report(2, error=stop.error, **stop.detail, **noted())',
             'return report(2, error=stop.error, **stop.detail)', 'launch'),
            ('control-error-notes', 'type=type(error).__name__, **noted())', 'type=type(error).__name__)', 'import'),
    ):
        assert source.count(before) == 1, (name, source.count(before))
        results = checks_of_faults(changed_copy(before, after, name))
        assert results[check] is False, (name, results)
        caught += 1
    # Without the handling of a failed rename, one approval would stop the whole run.
    changed = module("    except OSError as error:\n        outcome.update(reason='error', type=type(error).__name__)\n"
                     '    else:\n', '    else:\n', 'control-apply')
    raised(lambda: approval_faults(changed), changed.Stop)
    caught += 1
    passed('positive controls: %d changed copies were caught' % caught)


try:
    names_and_options()
    request_decisions()
    listing()
    work_and_files()
    whole_runs()
    inputs_of_images()
    stops_and_approvals()
    positive_controls()
finally:
    shutil.rmtree(SANDBOX, ignore_errors=True)
print('PASS capture script:', len(checked), 'groups')
for name in checked:
    print(' -', name)

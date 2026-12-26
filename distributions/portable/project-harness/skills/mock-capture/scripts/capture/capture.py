# -*- coding: utf-8 -*-
"""Render the HTML mocks of a project into specs/assets/<screen ID>.png without any network connection.

launch.mjs is the only caller. It starts this file after check-workspace.mjs verified the capture environment:

    python -I -S -B -X utf8 capture.py <venv> <headless shell> <Chromium version> <browser SHA-256>
        <seconds> <options>

Options: --project-root <path> --task <task ID> --screen <screen ID> (once for each screen)
--width <px> --height <px> --no-full-page --settle-ms <ms> --timeout-ms <ms>
--replace <screen ID>=<SHA-256 of the image there>:<SHA-256 of the image waiting for approval>

An approval puts the waiting image in place only while both images are still the approved ones; when the approved
image is already there, nothing changes. Otherwise, the image there being gone included, the screen is rendered
again and specs/assets is not written by itself.

The log line of a screen names the mock and the files of mocks/ that went into its image, each with its SHA-256,
and the summary gives the SHA-256 of that line. A waiting image has the same beside it (<screen ID>.json), so an
approval can say whether they changed since. That record is a file that anyone may have written: it says how
fresh the image is and never stands for an approval.

The checks of the interpreter flags and of the environment only stop an accidental direct start. They are not
a boundary against a caller that imitates launch.mjs.

Standard output is one JSON summary. Text of the mocks, the names of their files, addresses and exception
messages are never printed.
Exit codes: 0 every screen done, 1 a screen failed, 2 stopped for a wrong input or environment,
3 a screen waits for confirmation.
"""
import sys

sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')

import argparse
import hashlib
import json
import os
import re
import secrets
import stat
import time
import unicodedata
from datetime import datetime, timezone
from urllib.parse import quote, unquote, urlsplit

WINDOWS = os.name == 'nt'
# The only variables the browser driver gets. All others are dropped right after the start: some of them
# would render in a remote browser, send the page through a proxy or start another Node.
ALLOWED_ENV = ('PATH', 'SystemRoot', 'SystemDrive', 'TEMP', 'TMP', 'TMPDIR', 'HOME', 'USERPROFILE', 'APPDATA',
               'LOCALAPPDATA', 'LANG', 'LC_ALL')
# Mocks are served from a name that never resolves. Nothing is ever sent there.
ORIGIN = 'mock.invalid'
PREFIX = '/mocks/'
HTML = 'text/html; charset=utf-8'
SVG = 'image/svg+xml'
# Only these files are served, with these types. Everything else, XML and XSL included, is refused.
TYPES = {'.html': HTML, '.css': 'text/css; charset=utf-8', '.png': 'image/png', '.jpg': 'image/jpeg',
         '.jpeg': 'image/jpeg', '.gif': 'image/gif', '.webp': 'image/webp', '.svg': SVG, '.ico': 'image/x-icon',
         '.woff': 'font/woff', '.woff2': 'font/woff2'}
CSP = ("default-src 'none'; img-src 'self' data:; style-src 'self' data: 'unsafe-inline'; font-src 'self' data:; "
       "frame-src 'none'; form-action 'none'; base-uri 'none'")
# The only switches added to the browser: no name resolves, and every connection goes to a closed port.
LAUNCH_ARGS = ('--host-resolver-rules=MAP * ~NOTFOUND', '--proxy-server=http://127.0.0.1:9',
               '--proxy-bypass-list=<-loopback>')
# The only script run in a page. It reads the size of the document.
SIZE = '() => [document.documentElement.scrollWidth, document.documentElement.scrollHeight]'
LOG = 'capture-log.jsonl'
PENDING = 'capture-pending'  # images waiting for approval and their records, in the work folder of the task
TEMPORARY = re.compile(r'\.capture-[0-9a-f]{16}\.tmp')  # the names of write_beside

MAX_ENTRIES = 2000  # files and folders below mocks/
MAX_DEPTH = 16
MAX_FILE = 16 * 1024 * 1024
MAX_TOTAL = 128 * 1024 * 1024
MAX_TEXT = 8 * 1024 * 1024  # progress.md
MAX_IMAGE = 64 * 1024 * 1024
MAX_RECORD = 4 * 1024 * 1024  # of a waiting image
MAX_SCREENS = 100
MAX_REQUESTS = 500  # of one page
MAX_VIEWPORT = 4096
MAX_HEIGHT = 20000
MAX_LEFTOVERS = 20

REPARSE_POINT = 0x400
# OFFLINE, RECALL_ON_OPEN and RECALL_ON_DATA_ACCESS: reading such a file would download it.
CLOUD = 0x1000 | 0x40000 | 0x400000
APPROVAL = re.compile('([0-9a-f]{64}):([0-9a-f]{64})')
DIGEST = re.compile('[0-9a-f]{64}')
# The task, screen and reserved names of local-design.mjs.
TASK = re.compile(r'[0-9]{8}_(?!00)[0-9]{2}_(.+)')
RESERVED = re.compile('(?:con|prn|aux|nul|(?:com|lpt)[0-9\u00b9\u00b2\u00b3])', re.IGNORECASE)


class Stop(Exception):
    """Ends the whole run with exit code 2."""

    def __init__(self, error, **detail):
        super().__init__(error)
        self.error = error
        self.detail = detail


class Failed(Exception):
    """Fails one screen. The message is a fixed reason."""


def word(value, extra):
    """Letters and numbers of any script. The first character is one of them, the rest may also be extra."""
    def letter(c):
        return unicodedata.category(c)[0] in 'LN'
    return 1 <= len(value) <= 80 and letter(value[0]) and all(letter(c) or c in extra for c in value[1:])


def task_id(value):
    found = TASK.fullmatch(value)
    return bool(found) and word(found[1], '._-') and not value.endswith('.')


def screen_id(value):
    return word(value, '_-') and not RESERVED.fullmatch(value)


class Parser(argparse.ArgumentParser):
    def error(self, message):  # the default message repeats the input
        raise Stop('usage')


class Once(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest) is not None:
            parser.error('repeated')
        setattr(namespace, self.dest, values)


def number(value, default, low, high):
    if value is None:
        return default
    if not re.fullmatch('[0-9]{1,6}', value) or not low <= int(value) <= high:
        raise Stop('usage')
    return int(value)


def parse(argv):
    parser = Parser(prog='capture', add_help=False, allow_abbrev=False)
    for name in ('--project-root', '--task', '--width', '--height', '--settle-ms', '--timeout-ms'):
        parser.add_argument(name, action=Once)
    parser.add_argument('--screen', action='append', default=[])
    parser.add_argument('--replace', action='append', default=[])
    parser.add_argument('--no-full-page', action='store_true')
    args = parser.parse_args(argv)
    if not args.project_root or args.task is None or not args.screen:
        raise Stop('usage')
    args.width = number(args.width, 1280, 1, MAX_VIEWPORT)
    args.height = number(args.height, 800, 1, MAX_VIEWPORT)
    args.settle_ms = number(args.settle_ms, 200, 0, 10000)
    args.timeout_ms = number(args.timeout_ms, 10000, 1000, 60000)
    args.full_page = not args.no_full_page
    if not task_id(args.task):
        raise Stop('task', reason='invalid-id')
    if len(args.screen) > MAX_SCREENS or len(set(args.screen)) != len(args.screen):
        raise Stop('usage')
    if not all(map(screen_id, args.screen)):
        raise Stop('screen', reason='invalid-id')
    args.approved = {}
    for item in args.replace:
        screen, _, approval = item.partition('=')
        found = APPROVAL.fullmatch(approval)
        if screen not in args.screen or screen in args.approved or not found:
            raise Stop('usage')
        args.approved[screen] = found.groups()
    return args


def restrict_environment(browsers):
    """Keeps only the allowed variables of the caller and sets the two fixed ones."""
    allowed = {name.upper() if WINDOWS else name for name in ALLOWED_ENV}
    for name in list(os.environ):
        if (name.upper() if WINDOWS else name) not in allowed:
            del os.environ[name]
    os.environ['PLAYWRIGHT_BROWSERS_PATH'] = browsers
    os.environ['NoDefaultCurrentDirectoryInExePath'] = '1'


def interpreter_of(venv):
    """Whether this interpreter belongs to the verified environment. With -S, Python 3.14 sets sys.prefix to
    it while 3.12 and 3.13 leave the base prefix, so the path of the interpreter counts too."""
    expected = os.path.normcase(os.path.abspath(venv))
    return expected in (os.path.normcase(os.path.abspath(sys.prefix)),
                        os.path.normcase(os.path.dirname(os.path.dirname(os.path.abspath(sys.executable)))))


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def entry(path):
    try:
        return os.lstat(path)
    except FileNotFoundError:
        return None


def linked(path, info):
    """A symbolic link, a junction or any other reparse point."""
    return (stat.S_ISLNK(info.st_mode) or bool(getattr(info, 'st_file_attributes', 0) & REPARSE_POINT) or
            os.path.isjunction(path))


def plain_file(path, info):
    return not linked(path, info) and stat.S_ISREG(info.st_mode) and info.st_nlink == 1


def same_file(listed, opened):
    """The opened file is the listed one, still a plain file of one name."""
    return stat.S_ISREG(opened.st_mode) and opened.st_nlink == 1 and os.path.samestat(listed, opened)


def folder(base, *names, code):
    """The folder reached through real folders only, or None when a level is missing."""
    path = base
    for name in names:
        path = os.path.join(path, name)
        info = entry(path)
        if info is None:
            return None
        if linked(path, info) or not stat.S_ISDIR(info.st_mode):
            raise Stop(code, reason='link')
    return path


def read_bytes(path, limit):
    """The content of a plain file of at most limit bytes. No link is followed, and the file must not change."""
    info = os.lstat(path)
    if not plain_file(path, info) or info.st_size > limit:
        raise OSError('not a small plain file')
    handle = os.open(path, os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0))
    with os.fdopen(handle, 'rb') as stream:
        if not same_file(info, os.fstat(stream.fileno())):
            raise OSError('changed while opening')
        data = stream.read(limit + 1)
    if len(data) != info.st_size:
        raise OSError('changed while reading')
    return data


def utf8(data):
    try:
        return '\0' not in data.decode('utf-8')
    except UnicodeDecodeError:
        return False


def project(value):
    """The project root, reached without links."""
    if not os.path.isabs(value):
        raise Stop('project', reason='not-absolute')
    root = os.path.abspath(value)
    info = entry(root)
    if (info is None or linked(root, info) or not stat.S_ISDIR(info.st_mode) or
            os.path.normcase(os.path.realpath(root)) != os.path.normcase(root)):
        raise Stop('project', reason='not-a-real-folder')
    return root


def work_folder(root, task):
    """The existing work folder of the task, reached through real folders only."""
    base = folder(root, '.agent', '.local', 'work', task, code='task')
    if base is None:
        raise Stop('task', reason='missing')
    return base


def check_log(base):
    path = os.path.join(base, LOG)
    info = entry(path)
    if info is not None and not plain_file(path, info):
        raise Stop('task', reason='log-not-plain')


def task_folder(root, task):
    """The work folder of the task, with its progress file."""
    base = work_folder(root, task)
    try:
        data = read_bytes(os.path.join(base, 'progress.md'), MAX_TEXT)
    except OSError:
        raise Stop('task', reason='progress') from None
    if not utf8(data) or not data.decode('utf-8-sig').strip():
        raise Stop('task', reason='progress')
    check_log(base)
    return base


def packages(root, venv, shell):
    """The site-packages of the environment. Both paths have to be inside the capture folder of the project."""
    capture = os.path.join(root, '.agent', '.local', 'plugins', 'design-bridge', 'capture')
    inside = os.path.normcase(os.path.join(capture, 'ms-playwright') + os.sep)
    if (os.path.normcase(os.path.abspath(venv)) != os.path.normcase(os.path.join(capture, '.venv')) or
            not os.path.normcase(os.path.abspath(shell)).startswith(inside) or not os.path.isfile(shell)):
        raise Stop('environment', reason='location')
    if WINDOWS:
        found = os.path.join(venv, 'Lib', 'site-packages')
    else:
        found = os.path.join(venv, 'lib', 'python%d.%d' % sys.version_info[:2], 'site-packages')
    if not os.path.isfile(os.path.join(found, 'playwright', '__init__.py')):
        raise Stop('environment', reason='packages')
    return found


def collect(root):
    """Lists mocks/ before anything starts. Requests are answered from this table only."""
    mocks = os.path.join(root, 'mocks')
    info = entry(mocks)
    if info is None:
        raise Stop('mocks', reason='missing')
    if linked(mocks, info) or not stat.S_ISDIR(info.st_mode):
        raise Stop('mocks', reason='link')
    table, unreadable = {}, set()
    pending, count, total = [''], 0, 0
    try:
        while pending:
            prefix = pending.pop()
            with os.scandir(os.path.join(mocks, prefix)) as scan:
                found = sorted(scan, key=lambda item: item.name)
            for item in found:
                count += 1
                if count > MAX_ENTRIES:
                    raise Stop('mocks', reason='too-many')
                # Windows takes this from the directory listing, so a file kept in the cloud is not fetched.
                if getattr(item.stat(follow_symlinks=False), 'st_file_attributes', 0) & CLOUD:
                    raise Stop('mocks', reason='not-downloaded')
                info = os.lstat(item.path)
                if linked(item.path, info):
                    raise Stop('mocks', reason='link')
                if stat.S_ISDIR(info.st_mode):
                    if prefix.count('/') >= MAX_DEPTH:
                        raise Stop('mocks', reason='too-deep')
                    pending.append(prefix + item.name + '/')
                    continue
                if not stat.S_ISREG(info.st_mode):
                    raise Stop('mocks', reason='special-file')
                if info.st_nlink != 1:
                    raise Stop('mocks', reason='hard-link')
                total += info.st_size
                if info.st_size > MAX_FILE or total > MAX_TOTAL:
                    raise Stop('mocks', reason='too-large')
                kind = TYPES.get(os.path.splitext(item.name)[1].lower())
                if kind is None:
                    continue
                data = read_bytes(item.path, MAX_FILE)
                if kind == HTML and not utf8(data):
                    unreadable.add(prefix + item.name)
                else:
                    table[prefix + item.name] = (kind, data)
    except OSError as error:
        raise Stop('mocks', reason='unreadable', type=type(error).__name__) from None
    return table, unreadable


def decide(table, key, method, url, resource_type, main_frame):
    """The listed name that answers a request, or None to abort it. A request never names a file to read."""
    parts = urlsplit(url)
    if method != 'GET' or parts.scheme != 'http' or parts.netloc != ORIGIN:
        return None
    path = unquote(parts.path)
    if not path.startswith(PREFIX):
        return None
    name = path[len(PREFIX):]
    if any(part in ('', '.', '..') or any(c in part for c in '\\:\0') for part in name.split('/')):
        return None
    if name not in table:
        return None
    # Only the target screen is a document, and only in the main frame. Frames are refused.
    if resource_type == 'document' and not (main_frame and name == key and not parts.query):
        return None
    if table[name][0] == SVG and resource_type != 'image':
        return None
    return name


def address(key):
    return 'http://' + ORIGIN + PREFIX + quote(key)


def is_target(url, key):
    parts = urlsplit(url)
    return (parts.scheme == 'http' and parts.netloc == ORIGIN and not parts.query and not parts.fragment and
            unquote(parts.path) == PREFIX + key)


class Guard:
    """Answers the requests of one page from the listed files. It only fulfills or aborts."""

    def __init__(self, table, key):
        self.table, self.key, self.page = table, key, None
        self.served = self.blocked = self.csp_blocked = 0
        self.overflow = False
        self.used = set()  # the listed files that were answered with

    def route(self, route):
        name = None
        try:
            request = route.request
            if self.served + self.blocked >= MAX_REQUESTS:
                self.overflow = True
            else:
                name = decide(self.table, self.key, request.method, request.url, request.resource_type,
                              request.frame == self.page.main_frame)
        except Exception:  # anything unexpected is refused
            name = None
        try:
            if name is None:
                self.blocked += 1
                route.abort()
                return
            kind, body = self.table[name]
            headers = {'Content-Type': kind}
            if kind == HTML:
                headers.update({'Content-Security-Policy': CSP, 'X-DNS-Prefetch-Control': 'off'})
            self.served += 1
            self.used.add(name)
            route.fulfill(status=200, headers=headers, body=body)
        except Exception:  # the page may be gone; nothing is sent either way
            pass

    def console(self, message):
        # What the content security policy stops never reaches the route; the browser reports it here.
        if 'Content Security Policy' in message.text:
            self.csp_blocked += 1


def listed_order(name):
    """The order of sort() in JavaScript, which writes and checks the same lists."""
    return name.encode('utf-16-be')


def resources_of(guard):
    """The files of mocks/ that went into a page beside the screen itself, each one once."""
    return [{'path': PREFIX[1:] + name, 'sha256': sha256(guard.table[name][1])}
            for name in sorted(guard.used - {guard.key}, key=listed_order)]


def open_context(browser, options):
    return browser.new_context(viewport={'width': options.width, 'height': options.height}, offline=True,
                               java_script_enabled=False, accept_downloads=False, service_workers='block')


def extent(page):
    size = page.evaluate(SIZE)
    if not (isinstance(size, list) and len(size) == 2 and
            all(isinstance(value, (int, float)) and 0 <= value < 10 ** 9 for value in size)):
        raise Failed('render')
    return int(size[0]), int(size[1])


def shoot(browser, guard, options):
    """The PNG of the target screen, and the sides that were cut."""
    context = open_context(browser, options)
    try:
        context.set_default_timeout(options.timeout_ms)
        context.route('**/*', guard.route)
        page = context.new_page()
        guard.page = page
        page.on('console', guard.console)
        page.goto(address(guard.key), wait_until='load', timeout=options.timeout_ms)
        page.wait_for_timeout(options.settle_ms)
        # A refresh to another page leaves that page, or an error page, on the screen.
        if not is_target(page.url, guard.key):
            raise Failed('redirected')
        cut = []
        if options.full_page:
            width, height = extent(page)
            if width > options.width:
                cut.append('width')
            if height > MAX_HEIGHT:
                cut.append('height')
            clip = {'x': 0, 'y': 0, 'width': options.width, 'height': min(max(height, options.height), MAX_HEIGHT)}
            image = page.screenshot(type='png', full_page=True, clip=clip, animations='disabled')
        else:
            image = page.screenshot(type='png', animations='disabled')
        if not is_target(page.url, guard.key):
            raise Failed('redirected')
        if len(image) > MAX_IMAGE:
            raise Failed('image-too-large')
        return image, cut
    finally:
        context.close()


def output_state(root, screen):
    """The image path and the SHA-256 of the image already there, or None. Links are refused."""
    if folder(root, 'specs', code='output') is None:
        raise Stop('output', reason='no-specs-folder')
    assets = folder(root, 'specs', 'assets', code='output')
    path = os.path.join(root, 'specs', 'assets', screen + '.png')
    info = None if assets is None else entry(path)
    if info is None:
        return path, None
    if not plain_file(path, info) or info.st_size > MAX_IMAGE:
        raise Stop('output', reason='image-not-plain', screens=[screen])
    try:
        return path, sha256(read_bytes(path, MAX_IMAGE))
    except OSError:
        raise Stop('output', reason='unreadable', screens=[screen]) from None


def leftovers(root):
    """Temporary images that a stopped run left in specs/assets. They are reported, not removed."""
    assets = folder(root, 'specs', 'assets', code='output')
    if assets is None:
        return []
    return ['specs/assets/' + name for name in sorted(os.listdir(assets)) if TEMPORARY.fullmatch(name)][:MAX_LEFTOVERS]


def write_beside(path, data, check=None):
    """Writes through a temporary file in the same folder, created exclusively, and renames it over path."""
    temporary = os.path.join(os.path.dirname(path), '.capture-' + secrets.token_hex(8) + '.tmp')
    handle = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_BINARY', 0), 0o666)
    try:
        with os.fdopen(handle, 'wb') as stream:
            stream.write(data)
        if check:
            check()
        os.replace(temporary, path)
    finally:
        if entry(temporary) is not None:
            os.unlink(temporary)


def write_image(root, screen, path, data, previous):
    """Writes the image of a screen, as long as the one there is still the one that was compared."""
    assets = os.path.dirname(path)
    if entry(assets) is None:
        os.mkdir(assets)

    def unchanged():  # right before the rename: no link in the way, and still the image that was compared
        if output_state(root, screen)[1] != previous:
            raise Failed('image-changed')

    write_beside(path, data, unchanged)


def save(root, screen, image, hold=False):
    """Writes the image unless a different one is there; that one waits for approval. With hold, set after an
    approval that no longer holds, a missing image waits too: a fresh render is never put in place by itself."""
    path, previous = output_state(root, screen)
    if previous == sha256(image):
        return 'unchanged', previous
    if previous is not None or hold:
        return 'confirm', previous
    write_image(root, screen, path, image, previous)
    return 'written', previous


def pending_folder(root, task, create=False):
    """The folder of images waiting for approval, a real folder in the work folder, or None."""
    base = work_folder(root, task)
    found = folder(base, PENDING, code='pending')
    if found is None and create:
        os.mkdir(os.path.join(base, PENDING))
        found = folder(base, PENDING, code='pending')
    return found


def waiting_record(task, screen, existing, image, mock, resources):
    """What a waiting image was compared with and rendered from, in the only form that is read again."""
    record = {'version': 1, 'task': task, 'screen': screen, 'existingSha256': existing, 'pngSha256': image,
              'mockSha256': mock, 'resources': resources}
    return (json.dumps(record, ensure_ascii=False, separators=(',', ':')) + '\n').encode('utf-8')


def keep_pending(root, task, screen, image, record=None):
    """Keeps the image that waits for approval, so the approved bytes are the ones put in place, and its record.
    A record that stays behind from another image does not match this one, so it is not taken for it."""
    base = pending_folder(root, task, create=True)
    files = [(os.path.join(base, screen + '.png'), image)]
    if record is not None:
        files.append((os.path.join(base, screen + '.json'), record))
    for target, _ in files:
        info = entry(target)
        if info is not None and not plain_file(target, info):
            raise Stop('pending', reason='not-plain')
    for target, data in files:
        write_beside(target, data)
    return '.agent/.local/work/' + task + '/' + PENDING + '/' + screen + '.png'


def resource_name(path):
    """A path below mocks/ as resources_of writes it."""
    return path.startswith(PREFIX[1:]) and all(
        part not in ('', '.', '..') and not any(c in part for c in '\\:\0') for part in path.split('/'))


def read_waiting(root, task, screen, old, new):
    """The mock and the files that the approved waiting image was rendered from, or None without a record of
    this task, screen and pair of images in the form of waiting_record. The file can come from someone else."""
    try:
        base = pending_folder(root, task)
        data = read_bytes(os.path.join(base, screen + '.json'), MAX_RECORD)
        record = json.loads(data.decode('utf-8'))
        mock = record['mockSha256']
        resources = [{'path': item['path'], 'sha256': item['sha256']} for item in record['resources']]
        names = [item['path'] for item in resources]
        if (data != waiting_record(task, screen, old, new, mock, resources) or
                not all(DIGEST.fullmatch(value) for value in [mock] + [item['sha256'] for item in resources]) or
                not all(resource_name(name) for name in names) or PREFIX[1:] + screen + '.html' in names or
                names != sorted(set(names), key=listed_order)):
            return None
        return mock, resources
    except Exception:  # whatever is wrong with it, it is no record
        return None


def same_inputs(table, screen, mock, resources):
    """Whether the mock and every file that went into an image are still what they were."""
    wanted = [(PREFIX[1:] + screen + '.html', mock)] + [(item['path'], item['sha256']) for item in resources]
    names = [(path[len(PREFIX) - 1:], digest) for path, digest in wanted]
    return all(name in table and sha256(table[name][1]) == digest for name, digest in names)


def apply_approval(root, task, screen, old, new):
    """Puts the approved image in place without rendering again. None when the approval no longer holds: the
    image there is not the old one, or the waiting image is not the approved one."""
    path, previous = output_state(root, screen)
    if previous == new:
        return 'unchanged', previous
    found = pending_folder(root, task)
    try:
        data = None if found is None else read_bytes(os.path.join(found, screen + '.png'), MAX_IMAGE)
    except OSError:
        data = None
    if previous != old or data is None or sha256(data) != new:
        return None
    write_image(root, screen, path, data, previous)
    for name in (screen + '.png', screen + '.json'):
        try:
            os.unlink(os.path.join(found, name))
        except OSError:  # the image is in place; only the waiting copy or its record stays behind
            pass
    return 'written', previous


def new_outcome(screen, mock):
    return {'screen': screen, 'result': 'failed', 'image': 'specs/assets/' + screen + '.png', 'mockSha256': mock,
            'pngSha256': None, 'existingSha256': None, 'replaced': False, 'inputs': None, 'resources': None}


def brief(outcome):
    """An outcome for the summary. The names of the files that went into an image are text of the project and
    can be many, so only the log has them."""
    return {name: value for name, value in outcome.items() if name != 'resources'}


def approve_screen(root, task, screen, old, new, table):
    """The outcome of an approval that still holds, or None to render the screen again. It names the mock and
    files of the time of the capture, and inputs says how they compare with the ones there now."""
    outcome = new_outcome(screen, None)
    waiting = read_waiting(root, task, screen, old, new)  # before the approval takes it away
    try:
        applied = apply_approval(root, task, screen, old, new)
    except Stop as stop:
        outcome.update(reason=stop.error, detail=stop.detail.get('reason'))
    except Failed as failure:
        outcome['reason'] = str(failure)
    except OSError as error:
        outcome.update(reason='error', type=type(error).__name__)
    else:
        if applied is None:
            return None
        result, previous = applied
        outcome.update(result=result, pngSha256=new, existingSha256=previous, replaced=result == 'written',
                       inputs='unrecorded')
        if waiting:
            mock, resources = waiting
            outcome.update(mockSha256=mock, resources=resources,
                           inputs='current' if same_inputs(table, screen, mock, resources) else 'changed')
    outcome.update(served=0, blocked=0, cspBlocked=0)
    return outcome


def capture_screen(browser, root, task, table, screen, options):
    key = screen + '.html'
    guard = Guard(table, key)
    outcome = new_outcome(screen, sha256(table[key][1]))
    try:
        image, cut = shoot(browser, guard, options)
        if guard.overflow:
            raise Failed('too-many-requests')
        resources = resources_of(guard)
        result, previous = save(root, screen, image, screen in options.approved)  # approved here: it was stale
        if result == 'confirm':
            outcome['pendingImage'] = keep_pending(root, task, screen, image, waiting_record(
                task, screen, previous, sha256(image), outcome['mockSha256'], resources))
        outcome.update(result=result, pngSha256=sha256(image), existingSha256=previous, cut=cut, inputs='current',
                       resources=resources)
    except Stop as stop:  # the output changed after it was checked; earlier screens stay written
        outcome.update(reason=stop.error, detail=stop.detail.get('reason'))
    except Failed as failure:
        outcome['reason'] = str(failure)
    except Exception as error:  # only the type: the message may quote the mock
        outcome['reason'] = 'timeout' if type(error).__name__ == 'TimeoutError' else 'error'
        outcome['type'] = type(error).__name__
    outcome.update(served=guard.served, blocked=guard.blocked, cspBlocked=guard.csp_blocked)
    return outcome


def append_log(root, task, record):
    """One line in the log of the task, and the SHA-256 of it without its line break. The way there is checked
    again right before the write, and the file that is opened has to be the one looked at."""
    base = work_folder(root, task)
    check_log(base)
    path = os.path.join(base, LOG)
    listed = entry(path)
    line = json.dumps(record, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    flags = os.O_WRONLY | os.O_APPEND | os.O_CREAT | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0)
    with os.fdopen(os.open(path, flags, 0o600), 'ab') as stream:
        if not same_file(os.lstat(path) if listed is None else listed, os.fstat(stream.fileno())):
            raise OSError('the log changed while opening')
        stream.write(line + b'\n')
    return sha256(line)


def record_outcome(root, task, outcome, version, browser_sha):
    record = {'time': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'chromium': version,
              'browserSha256': browser_sha}
    for name in ('screen', 'result', 'reason', 'detail', 'approval', 'mockSha256', 'pngSha256', 'existingSha256',
                 'replaced', 'inputs', 'served', 'blocked', 'cspBlocked', 'resources'):
        if name in outcome:
            record[name] = outcome[name]
    try:
        outcome['recordSha256'] = append_log(root, task, record)
    except (Stop, OSError):  # the screen is done; only its line is missing, and the summary says so
        outcome['log'] = 'failed'


def time_for_screen(deadline, options):
    """Whether one more screen fits before the deadline: loading, the settle wait and the screenshot."""
    return time.monotonic() + (2 * options.timeout_ms + options.settle_ms) / 1000 + 5 <= deadline


def render(start, root, table, options, shell, version, browser_sha, deadline, notes):
    """Applies the approvals that still hold, then renders the other screens in one browser. What stops the run
    carries the screens done before it. A browser that fails to close only leaves its error type in notes."""
    outcomes, waiting = {}, []
    try:
        for screen in options.screen:
            outcome = None
            if screen in options.approved:
                outcome = approve_screen(root, options.task, screen, *options.approved[screen], table)
            if outcome is None:
                waiting.append(screen)
            else:
                record_outcome(root, options.task, outcome, version, browser_sha)
                outcomes[screen] = outcome
        if waiting:
            with start() as playwright:
                try:
                    browser = playwright.chromium.launch(executable_path=shell, headless=True, chromium_sandbox=True,
                                                         args=list(LAUNCH_ARGS))
                except Exception as error:  # never start it without the sandbox instead
                    raise Stop('browser', reason='launch', type=type(error).__name__) from None
                try:
                    if browser.version != version:
                        raise Stop('browser', reason='version')
                    for screen in waiting:
                        if time_for_screen(deadline, options):
                            outcome = capture_screen(browser, root, options.task, table, screen, options)
                        else:
                            outcome = new_outcome(screen, sha256(table[screen + '.html'][1]))
                            outcome.update(reason='deadline', served=0, blocked=0, cspBlocked=0)
                        if screen in options.approved:
                            outcome['approval'] = 'stale'
                        record_outcome(root, options.task, outcome, version, browser_sha)
                        outcomes[screen] = outcome
                finally:
                    try:
                        browser.close()
                    except Exception as error:  # nothing more is rendered, so the results stand
                        notes['browserClose'] = type(error).__name__
    except Exception as error:  # only the type: a message may quote the mocks
        stop = error if isinstance(error, Stop) else Stop('unexpected', type=type(error).__name__)
        if outcomes:  # images written and approvals applied are reported with the stop
            stop.detail['done'] = [brief(outcome) for outcome in outcomes.values()]
        raise stop
    return [outcomes[screen] for screen in options.screen]


def report(code, **fields):
    print(json.dumps({'tool': 'mock-capture', 'exitCode': code, **fields}, ensure_ascii=False))
    return code


def main(argv):
    notes, left = {}, []  # reported whether the run ends normally or is stopped

    def noted():
        return dict(notes, **({'leftovers': left} if left else {}))

    try:
        flags = sys.flags
        if not (flags.isolated and flags.no_site and sys.dont_write_bytecode and flags.utf8_mode) or len(argv) < 5:
            raise Stop('launch', reason='use run_via_job.sh')
        venv, shell, version, browser_sha, seconds = argv[:5]
        if not interpreter_of(venv):
            raise Stop('launch', reason='use run_via_job.sh')
        deadline = time.monotonic() + number(seconds, 0, 0, 999999)
        restrict_environment(os.path.dirname(os.path.dirname(os.path.dirname(shell))))
        options = parse(argv[5:])
        root = project(options.project_root)
        task_folder(root, options.task)
        site_packages = packages(root, venv, shell)
        table, unreadable = collect(root)
        wrong = [screen for screen in options.screen if screen + '.html' in unreadable]
        if wrong:
            raise Stop('screen', reason='encoding', screens=wrong)
        wrong = [screen for screen in options.screen if screen + '.html' not in table]
        if wrong:
            raise Stop('screen', reason='no-mock', screens=wrong)
        for screen in options.screen:
            output_state(root, screen)
        left = leftovers(root)
        sys.path.append(site_packages)
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as error:
            raise Stop('environment', reason='import', type=type(error).__name__) from None
        results = render(sync_playwright, root, table, options, shell, version, browser_sha, deadline, notes)
        kinds = {outcome['result'] for outcome in results}
        code = 1 if 'failed' in kinds else 3 if 'confirm' in kinds else 0
        summary = {'chromium': version, 'log': '.agent/.local/work/' + options.task + '/' + LOG,
                   'screens': [brief(outcome) for outcome in results]}
        return report(code, **summary, **noted())
    except Stop as stop:
        return report(2, error=stop.error, **stop.detail, **noted())
    except Exception as error:  # a message may quote the mocks, so only the type is printed
        return report(2, error='unexpected', type=type(error).__name__, **noted())


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))

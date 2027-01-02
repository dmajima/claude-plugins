# -*- coding: utf-8 -*-
"""Static check of capture.py of project-harness: what it imports, which browser calls it makes and with what.

It guards against an accidental change; a deliberate or obfuscated one is for review to stop.
Positive controls change one line of a copy and expect a finding. Standard library only.

Run with: python -I -B tests/v100/plugins/project-harness/capture_static.py [plugin directory]
"""
import sys

sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')
sys.dont_write_bytecode = True

import ast
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
PLUGIN = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else REPO / 'distributions' / 'claude-code' / 'project-harness'
SCRIPT = PLUGIN / 'skills' / 'mock-capture' / 'scripts' / 'capture' / 'capture.py'

IMPORTS = sorted(['import sys', 'import argparse', 'import hashlib', 'import json', 'import os', 'import re',
                  'import secrets', 'import stat', 'import time', 'import unicodedata',
                  'from datetime import datetime, timezone',
                  'from urllib.parse import quote, unquote, urlsplit', 'from playwright.sync_api import sync_playwright'])
# Names that would run other code or read and write files past the checks of this script.
BANNED_NAMES = {'eval', 'exec', 'compile', '__import__', 'globals', 'vars', 'open', 'input', 'breakpoint'}
# Ways for a page or the script to reach beyond the listed files, or to start programs.
BANNED_ATTRIBUTES = {'fetch', 'continue_', 'fallback', 'connect', 'connect_over_cdp', 'launch_persistent_context',
                     'route_from_har', 'route_web_socket', 'new_cdp_session', 'new_browser_cdp_session',
                     'add_init_script', 'add_script_tag', 'add_style_tag', 'set_content', 'expose_function',
                     'expose_binding', 'set_extra_http_headers', 'evaluate_handle', 'eval_on_selector',
                     'eval_on_selector_all', 'system', 'popen', 'startfile', 'urlopen', 'fork', 'posix_spawn',
                     'execv', 'execve', 'execl', 'execlp', 'execvp', 'spawnl', 'spawnv', 'spawnve', 'bind', 'unbind'}
# The attributes used on these two names.
ALLOWED_ON = {'route': {'request', 'fulfill', 'abort'}, 'request': {'method', 'url', 'resource_type', 'frame'}}
CONSTANTS = {
    'LAUNCH_ARGS': ('--host-resolver-rules=MAP * ~NOTFOUND', '--proxy-server=http://127.0.0.1:9',
                    '--proxy-bypass-list=<-loopback>'),
    'ALLOWED_ENV': ('PATH', 'SystemRoot', 'SystemDrive', 'TEMP', 'TMP', 'TMPDIR', 'HOME', 'USERPROFILE', 'APPDATA',
                    'LOCALAPPDATA', 'LANG', 'LC_ALL'),
    'CSP': ("default-src 'none'; img-src 'self' data:; style-src 'self' data: 'unsafe-inline'; font-src 'self' data:; "
            "frame-src 'none'; form-action 'none'; base-uri 'none'"),
    'SIZE': '() => [document.documentElement.scrollWidth, document.documentElement.scrollHeight]',
    'ORIGIN': 'mock.invalid',
    'HTML': 'text/html; charset=utf-8',
    'SVG': 'image/svg+xml',
}
# The limits and the served types, as written.
WRITTEN = {
    'MAX_ENTRIES': '2000', 'MAX_DEPTH': '16', 'MAX_FILE': '16 * 1024 * 1024', 'MAX_TOTAL': '128 * 1024 * 1024',
    'MAX_TEXT': '8 * 1024 * 1024', 'MAX_IMAGE': '64 * 1024 * 1024', 'MAX_RECORD': '4 * 1024 * 1024',
    'MAX_SCREENS': '100', 'MAX_REQUESTS': '500',
    'MAX_VIEWPORT': '4096', 'MAX_HEIGHT': '20000', 'MAX_LEFTOVERS': '20',
    'TYPES': "{'.html': HTML, '.css': 'text/css; charset=utf-8', '.png': 'image/png', '.jpg': 'image/jpeg', "
             "'.jpeg': 'image/jpeg', '.gif': 'image/gif', '.webp': 'image/webp', '.svg': SVG, '.ico': 'image/x-icon', "
             "'.woff': 'font/woff', '.woff2': 'font/woff2'}",
}
FULFILL = {'status': '200', 'headers': 'headers', 'body': 'body'}
# Fixed keyword arguments of the two browser calls that decide what a page can do.
LAUNCH = {'executable_path': 'shell', 'headless': 'True', 'chromium_sandbox': 'True', 'args': 'list(LAUNCH_ARGS)'}
CONTEXT = {'viewport': "{'width': options.width, 'height': options.height}", 'offline': 'True',
           'java_script_enabled': 'False', 'accept_downloads': 'False', 'service_workers': "'block'"}
# getattr is used for optional attributes of the platform, and by the action that refuses a repeated option.
GETATTR = {"'st_file_attributes'", "'O_BINARY'", "'O_NOFOLLOW'", 'self.dest'}


def findings(source):
    tree = ast.parse(source)
    found = []
    nodes = list(ast.walk(tree))
    imports = sorted(ast.unparse(node) for node in nodes if isinstance(node, (ast.Import, ast.ImportFrom)))
    if imports != IMPORTS:
        found.append('imports: %s' % imports)
    calls = [node for node in nodes if isinstance(node, ast.Call)]
    attributes = [node for node in nodes if isinstance(node, ast.Attribute)]
    for node in nodes:
        if isinstance(node, ast.Name) and node.id in BANNED_NAMES:
            found.append('name: ' + node.id)
    for node in attributes:
        if node.attr in BANNED_ATTRIBUTES:
            found.append('attribute: ' + node.attr)
        if node.attr == 'request' and not (isinstance(node.value, ast.Name) and node.value.id == 'route'):
            found.append('attribute: request of ' + ast.unparse(node.value))
        if isinstance(node.value, ast.Name) and node.value.id in ALLOWED_ON and node.attr not in ALLOWED_ON[node.value.id]:
            found.append('attribute: %s.%s' % (node.value.id, node.attr))
        if ast.unparse(node.value) in ('sys.stdout', 'sys.stderr') and node.attr != 'reconfigure':
            found.append('output: ' + ast.unparse(node))

    def method(name):
        return [call for call in calls if isinstance(call.func, ast.Attribute) and call.func.attr == name]

    def keywords(call):
        return {keyword.arg: ast.unparse(keyword.value) for keyword in call.keywords}

    for name, expected in (('launch', LAUNCH), ('new_context', CONTEXT)):
        matched = method(name)
        if len(matched) != 1 or matched[0].args or keywords(matched[0]) != expected:
            found.append('%s: %s' % (name, [ast.unparse(call) for call in matched]))
    if [ast.unparse(call) for call in method('new_page')] != ['context.new_page()']:
        found.append('new_page')
    goto = method('goto')
    if len(goto) != 1 or ast.unparse(goto[0].args[0]) != 'address(guard.key)':
        found.append('goto: %s' % [ast.unparse(call) for call in goto])
    for call in method('screenshot'):
        given = keywords(call)
        if call.args or set(given) - {'type', 'full_page', 'clip', 'animations'} or given.get('animations') != "'disabled'":
            found.append('screenshot: ' + ast.unparse(call))
    answered = method('fulfill')
    if len(answered) != 1 or answered[0].args or keywords(answered[0]) != FULFILL:
        found.append('fulfill: %s' % [ast.unparse(call) for call in answered])
    # One route for every address, to the guard, and the one listener for the console.
    routed = [ast.unparse(call) for call in method('route') if ast.unparse(call.func) != 'guard.route']
    if routed != ["context.route('**/*', guard.route)"] or \
            [ast.unparse(call) for call in method('on')] != ["page.on('console', guard.console)"]:
        found.append('route: %s' % routed)
    if [ast.unparse(call) for call in method('evaluate')] != ['page.evaluate(SIZE)']:
        found.append('evaluate: %s' % [ast.unparse(call) for call in method('evaluate')])
    if [ast.unparse(call) for call in calls if ast.unparse(call.func).startswith('sys.path.')] != ['sys.path.append(site_packages)']:
        found.append('sys.path')

    stores = [node.id for node in nodes if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store)]
    top = {node.targets[0].id: node.value for node in tree.body
           if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)}
    for name, expected in CONSTANTS.items():
        try:
            value = ast.literal_eval(top[name])
        except (KeyError, ValueError):
            value = None
        if stores.count(name) != 1 or value != expected:
            found.append('constant: ' + name)
    for name, expected in WRITTEN.items():
        if stores.count(name) != 1 or name not in top or ast.unparse(top[name]) != expected:
            found.append('constant: ' + name)

    functions = {node.name: node for node in tree.body if isinstance(node, ast.FunctionDef)}
    printed = [call for call in calls if isinstance(call.func, ast.Name) and call.func.id == 'print']
    if len(printed) != 1 or 'report' not in functions or printed[0] not in list(ast.walk(functions['report'])):
        found.append('output: print')
    changed = [node for node in nodes if isinstance(node, ast.Subscript) and ast.unparse(node.value) == 'os.environ'
               and not isinstance(node.ctx, ast.Load)]
    inside = list(ast.walk(functions['restrict_environment'])) if 'restrict_environment' in functions else []
    if not changed or any(node not in inside for node in changed):
        found.append('environment')
    for call in calls:
        if isinstance(call.func, ast.Name) and call.func.id == 'getattr' and \
                not (len(call.args) > 1 and ast.unparse(call.args[1]) in GETATTR):
            found.append('getattr: ' + ast.unparse(call))
    for node in nodes:
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and node is not tree.body[0].value:
            text = node.value
            if ('://' in text and text not in ('http://', CONSTANTS['LAUNCH_ARGS'][1])) or 'file:' in text:
                found.append('address: ' + text)
    return found


source = SCRIPT.read_text(encoding='utf-8')
assert findings(source) == [], findings(source)

# Each entry: the finding expected, the text to replace once, and its replacement.
CONTROLS = [
    ('imports', 'import argparse\n', 'import argparse\nimport socket\n'),
    ('imports', 'from urllib.parse import quote, unquote, urlsplit', 'from urllib.request import urlopen'),
    ('attribute: route.continue_', 'route.abort()\n', 'route.continue_()\n'),
    ('attribute: fetch', 'route.abort()\n', 'route.fetch()\n'),
    ('attribute: request of page', 'page.on(', 'page.request.get(address(guard.key))\n        page.on('),
    ('attribute: request of context', 'page.on(', 'context.request\n        page.on('),
    ('launch', 'headless=True,', 'headless=False,'),
    ('launch', 'chromium_sandbox=True', 'chromium_sandbox=False'),
    ('launch', 'args=list(LAUNCH_ARGS)', "args=list(LAUNCH_ARGS), channel='chrome'"),
    ('launch', 'args=list(LAUNCH_ARGS)', 'args=list(LAUNCH_ARGS), ignore_default_args=True'),
    ('constant: LAUNCH_ARGS', "'--proxy-bypass-list=<-loopback>')", "'--proxy-bypass-list=<-loopback>', '--no-sandbox')"),
    ('constant: LAUNCH_ARGS', 'MAX_ENTRIES = 2000', 'LAUNCH_ARGS = ()\nMAX_ENTRIES = 2000'),
    ('new_context', "service_workers='block'", "service_workers='allow'"),
    ('new_context', 'offline=True,', 'offline=False,'),
    ('new_context', 'java_script_enabled=False', 'java_script_enabled=True'),
    ('new_context', 'accept_downloads=False,', 'accept_downloads=True,'),
    ('constant: CSP', "base-uri 'none'", "base-uri 'self'"),
    ('constant: ORIGIN', "ORIGIN = 'mock.invalid'", "ORIGIN = 'example.invalid'"),
    ('constant: TYPES', "'.svg': SVG,", "'.svg': SVG, '.js': 'text/javascript',"),
    ('constant: ALLOWED_ENV', "'LOCALAPPDATA', 'LANG', 'LC_ALL')", "'LOCALAPPDATA', 'LANG', 'LC_ALL', 'SELENIUM_REMOTE_URL')"),
    ('goto', 'page.goto(address(guard.key),', "page.goto('http://example.invalid/',"),
    ('screenshot', "image = page.screenshot(type='png', animations='disabled')",
     "image = page.screenshot(type='png', animations='disabled', path='x.png')"),
    ('evaluate', 'page.evaluate(SIZE)', 'page.evaluate(options.script)'),
    ('screenshot', ", animations='disabled')\n        else:", ')\n        else:'),
    ('fulfill', 'route.fulfill(status=200, headers=headers, body=body)', "route.fulfill(status=200, headers=headers, path='x')"),
    ('route', "context.route('**/*', guard.route)", "context.route('http://mock.invalid/**', guard.route)"),
    ('route', "context.route('**/*', guard.route)", "context.route('**/*', guard.route)\n        context.route('**/x', guard.console)"),
    ('route', "page.on('console', guard.console)", "page.on('request', guard.console)"),
    ('attribute: bind', 'def sha256(data):\n', "def sha256(data):\n    data.bind('shared')\n"),
    ('constant: MAX_HEIGHT', 'MAX_HEIGHT = 20000', 'MAX_HEIGHT = 200000'),
    ('constant: MAX_REQUESTS', 'MAX_REQUESTS = 500  # of one page', 'MAX_REQUESTS = 10 ** 9'),
    ('constant: MAX_IMAGE', 'MAX_IMAGE = 64 * 1024 * 1024', 'MAX_IMAGE = 64 * 1024 * 1024 * 1024'),
    ('constant: MAX_RECORD', 'MAX_RECORD = 4 * 1024 * 1024', 'MAX_RECORD = 4 * 1024 * 1024 * 1024'),
    ('constant: TYPES', "'.svg': SVG,", "'.svg': 'text/xml',"),
    ('attribute: set_content', 'page.on(', "page.set_content('<p>')\n        page.on("),
    ('sys.path', 'sys.path.append(site_packages)', 'sys.path.insert(0, root)'),
    ('name: open', 'def sha256(data):\n', 'def sha256(data):\n    open(data)\n'),
    ('name: eval', 'def sha256(data):\n', 'def sha256(data):\n    eval(data)\n'),
    ('attribute: system', 'def sha256(data):\n', 'def sha256(data):\n    os.system(data)\n'),
    ('output: print', 'def report(code, **fields):\n', 'def report(code, **fields):\n    print(fields)\n'),
    ('output: sys.stdout.write', 'def report(code, **fields):\n', 'def report(code, **fields):\n    sys.stdout.write(fields)\n'),
    ('environment', 'def sha256(data):\n', "def sha256(data):\n    os.environ['X'] = data\n"),
    ('getattr', 'def sha256(data):\n', "def sha256(data):\n    getattr(os, data)\n"),
    ('address', 'def sha256(data):\n', "def sha256(data):\n    data = 'https://example.invalid/'\n"),
    ('address', 'def sha256(data):\n', "def sha256(data):\n    data = 'file:///etc/passwd'\n"),
]
for index, (expected, before, after) in enumerate(CONTROLS):
    assert source.count(before) >= 1, (index, before)
    result = findings(source.replace(before, after, 1))
    assert any(expected in line for line in result), (index, expected, result)
print('PASS static check of capture.py:', len(CONTROLS), 'positive controls')

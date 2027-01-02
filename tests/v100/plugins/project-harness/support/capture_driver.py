# -*- coding: utf-8 -*-
"""Stand-in for playwright.sync_api in the offline tests of mock-capture. The tests install it as
playwright/sync_api.py of a throwaway environment; it never starts a browser.

With scenario.json beside the package, it answers as the scenario says and appends every call to record.jsonl
there. Without it, it writes nothing, so the installed packages stay as they were recorded.
"""
import sys

sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')

import json
import os
import time
from pathlib import Path
from urllib.parse import unquote, urlsplit

SITE = Path(__file__).resolve().parents[1]
PLANNED = (SITE / 'scenario.json').is_file()
SCENARIO = json.loads((SITE / 'scenario.json').read_text(encoding='utf-8')) if PLANNED else {'screens': {}}


def record(kind, **data):
    if not PLANNED:
        return
    with open(SITE / 'record.jsonl', 'a', encoding='utf-8') as stream:
        stream.write(json.dumps({'kind': kind, **data}, ensure_ascii=False) + '\n')


def plan_of(screen):
    return SCENARIO['screens'].get(screen, {})


def fail(plan, step, detail=''):
    """Raises at the named step with a message that quotes the page, which must never be printed."""
    error = plan.get('raise')
    if error and error['at'] == step:
        raise RuntimeError(error['message'] + ' ' + detail)


class Request:
    def __init__(self, method, url, resource_type, frame):
        self.method, self.url, self.resource_type, self.frame = method, url, resource_type, frame


class Route:
    def __init__(self, request):
        self.request = request

    def fulfill(self, status=None, headers=None, body=None):
        record('fulfill', url=self.request.url, status=status, headers=headers, size=len(body))

    def abort(self, error_code=None):
        record('abort', url=self.request.url, code=error_code)


class Message:
    def __init__(self, text):
        self.text = text


class Page:
    def __init__(self, context):
        self.context = context
        self.main_frame = object()
        self.url = 'about:blank'
        self.listeners = []
        self.screen = None

    def on(self, event, handler):
        assert event == 'console'
        self.listeners.append(handler)

    def goto(self, url, wait_until=None, timeout=None):
        record('goto', url=url, wait_until=wait_until, timeout=timeout)
        self.screen = unquote(urlsplit(url).path.rsplit('/', 1)[1])
        plan = plan_of(self.screen)
        if plan.get('sleep'):
            time.sleep(plan['sleep'])
        fail(plan, 'goto', url)
        if plan.get('error') == 'timeout':
            class TimeoutError(Exception):
                pass
            raise TimeoutError('navigation to ' + url + ' timed out')
        requests = [['GET', url, 'document', 'main']] + plan.get('requests', [])
        for method, target, kind, frame in requests:
            main = self.main_frame if frame == 'main' else object()
            self.context.handler(Route(Request(method, target, kind, main)))
        for text in plan.get('console', []):
            for listener in self.listeners:
                listener(Message(text))
        self.url = plan.get('url') or url

    def wait_for_timeout(self, ms):
        record('wait', ms=ms)

    def evaluate(self, expression):
        record('evaluate', expression=expression)
        fail(plan_of(self.screen), 'evaluate', self.url)
        return plan_of(self.screen).get('size', [1280, 900])

    def screenshot(self, **options):
        record('screenshot', **options)
        plan = plan_of(self.screen)
        # Changes that someone else makes while the screen is being rendered.
        if plan.get('makeFolder'):
            os.makedirs(plan['makeFolder'], exist_ok=True)
        if plan.get('writeFile'):
            Path(plan['writeFile']).write_bytes(b'written by someone else')
        fail(plan, 'screenshot', self.url)
        if plan.get('urlAfter'):
            self.url = plan['urlAfter']
        if plan.get('pngSize'):
            return b'x' * plan['pngSize']
        return plan.get('png', 'PNG ' + self.screen).encode('utf-8')


class Context:
    def __init__(self):
        self.handler = None

    def set_default_timeout(self, ms):
        record('default-timeout', ms=ms)

    def route(self, pattern, handler):
        record('route', pattern=pattern)
        self.handler = handler

    def new_page(self):
        record('new-page')
        return Page(self)

    def close(self):
        record('context-closed')


class Browser:
    version = SCENARIO.get('version', '161.0.8219.4')

    def new_context(self, **options):
        record('new-context', **options)
        if SCENARIO.get('raiseContext'):
            raise RuntimeError(SCENARIO['raiseContext'])
        return Context()

    def close(self):
        record('browser-closed')


class Chromium:
    def launch(self, **options):
        record('launch', **options)
        if SCENARIO.get('launchError'):
            raise RuntimeError('cannot start the sandbox ' + SCENARIO['launchError'])
        return Browser()


class Playwright:
    chromium = Chromium()


class sync_playwright:
    def __enter__(self):
        record('environment', variables=dict(os.environ))
        return Playwright()

    def __exit__(self, *exception):
        return False

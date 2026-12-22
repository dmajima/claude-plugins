"""Render the same missing-data variations in both installed hosts."""
import sys
sys.stdout.reconfigure(encoding='utf-8')
import json
import runpy
from pathlib import Path
from docx import Document

base = Path(__file__).resolve().parents[3] / '.agent/.local/work'
run = base / sys.argv[1]
assert run.name.startswith('biz-') and run.resolve().parent == base
reports = []
for host in ('claude', 'codex'):
    cache = run / 'local' / (host + '-run') / 'home' / ('.' + host) / 'plugins/cache' / (
        'dmajima-' + host + '-plugins') / 'meeting-minutes'
    package, = cache.iterdir()
    skills = package / 'skills'
    md, word = [runpy.run_path(str(skills / (f + '-renderer') / 'references/scripts/output' /
                                    ('generate_' + f + '.py'))) for f in ('md', 'docx')]
    for time, expected in [({}, '2027-12-27'), ({'startTime': '不明', 'endTime': '13:09'}, '2027-12-27  不明 - 13:09'),
                           ({'startTime': '10:01'}, '2027-12-27  10:01 - 不明'),
                           ({'durationMinutes': '不明'}, '2027-12-27'), ({'durationMinutes': 0.32}, '2027-12-27（0.32分）')]:
        meta = {'date': '2027-12-27', 'title': '会議', 'participants': [
            {'name': '青木', 'role': 'host', 'organization': '不明'}, {'name': '岡田'}], **time}
        assert md['format_time_display'](meta) == expected
        for mod in (md, word):
            assert mod['arrange_participants'](meta['participants']) == ['青木', '岡田']
        for date, agendas, marker in [('', [], '未定'), ('不明', [], '未定'), ('未定', ['調整'], '調整'), ('月曜', [], '月曜')]:
            next_meeting = {'date': date, 'plannedAgendas': agendas, 'preparations': []}
            text = md['render']({'metadata': meta, 'nextMeeting': next_meeting})
            doc = Document()
            word['add_meta_table'](doc, meta)
            word['add_next_meeting'](doc, next_meeting)
            body = '\n'.join([p.text for p in doc.paragraphs] +
                             [c.text for t in doc.tables for r in t.rows for c in r.cells])
            assert '場所: 不明' in text and '不明' in body
            for content in (text, body):
                assert marker in content and expected in content and 'オンライン会議' not in content
            reports.append((host, time, marker))
print(json.dumps(reports, ensure_ascii=False))

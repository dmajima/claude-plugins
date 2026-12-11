"""出典台帳の検査（AC-33・付録 B の 9.2・9.3・9.10 の ①②・provenance.md の 4 章）。正本は references/provenance/provenance.json。

- check_ledger（台帳と引き継いだファイルの双方向）:
  1. entries の各 file があり、display の種類どおりの表示がある。Markdown は H1 の直下の 2 行（「出典: 」と「改変: 」で始まり、
     1 行目に行の upstreams のコミット〔短い形〕と著作権者の名前、2 行目に「SPDX: 」と SPDX 式）。H1 は、種類 h1_two_lines では
     ファイルの 1 行目、種類 frontmatter_h1_two_lines（frontmatter で始まるエージェントなど。LD-90 の (1)）では frontmatter の閉じの
     「---」の後の、空行を除いた最初の行。JSON は attribution か notices.attribution の source・modification・spdx
  2. 逆向き: 2 行目が「出典: 」・3 行目が「改変: 」の Markdown と、frontmatter の後の H1 の直下の 2 行が「出典: 」と「改変: 」で始まる
     Markdown と、source が「出典: 」で始まる attribution を持つ JSON には entries の行がある
  3. 方式 2・3 の display は none でない。方式 3 の分類は A・B だけ。community 由来の素材は方式 1 だけ（分類 C の行は classc の検査）
  4. licenses の逐語の行は sha256 と upstream_sha256 が一致し、ファイルの実際の SHA-256 とも一致する。URI だけの行は URI を本文に持つ
  5. 上流の URL は移転先を正とし、旧 URL は former_urls に持つ（URL と旧 URL が重ならない）。コミットは 40 桁で、短い形はその先頭 7 桁
  あわせて、ID の重なり・参照先（上流・ライセンス・行・ファイル）の実在と、items・candidates の形を確かめる
- check_quotes（引用の上限・付録 B の 9.3 の 3・4）: 引用符で囲み直後に出典を付けた引用は 1 箇所 100 字以内・1 ファイル 5 箇所以内。
  IPA 由来のファイル（台帳の ipa.files）では「」の中が 100 字を超えない。ipa.files は AI の要約の注記を持つ
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import hashlib
import json
import re

from checks import distribution, fixed_text

LEDGER = "references/provenance/provenance.json"
METHODS = (1, 2, 3)
CANDIDATE_STATUSES = ("planned", "adopted", "deferred", "done", "rejected")
SOURCE_PREFIX = "出典: "
MODIFICATION_PREFIX = "改変: "
# Markdown の表示の種類（H1 の直下の 2 行）。frontmatter で始まるファイルは、frontmatter の後の H1 の直下に置く（LD-90 の (1)）
H1_KIND = "h1_two_lines"
FRONTMATTER_KIND = "frontmatter_h1_two_lines"
MD_KINDS = (H1_KIND, FRONTMATTER_KIND)
FRONTMATTER = "---"
COMMIT = re.compile(r"[0-9a-f]{40}")
COPYRIGHT = re.compile(r"Copyright \(c\) [0-9]{4}(?:-[0-9]{4})? (.+)")
QUOTE_MAX = 100
QUOTES_PER_FILE = 5
AI_NOTICE = "IPA の公開資料を基に AI が要約"
QUOTE_PAIRS = (("「", "」"), ("“", "”"), ('"', '"'))
ATTRIBUTION_AFTER = re.compile(r"\s*[（(]出典")
QUOTE_EXCLUDE = (distribution.SCRIPTS, "references/licenses/", fixed_text.BOOK)


def load(root=None):
    root = distribution.pin(root)
    text = distribution.text_of(root, LEDGER)
    if text is None:
        return None, [distribution.violation(LEDGER, 0, "provenance.ledger", "出典台帳が無い")]
    try:
        data = json.loads(text)
    except ValueError:
        return None, [distribution.violation(LEDGER, 0, "provenance.ledger", "出典台帳を JSON として読めない")]
    problems = []
    for key in ("upstreams", "licenses", "entries", "items", "candidates", "classc_names", "hash_lists"):
        if key not in data:
            problems.append(distribution.violation(LEDGER, 0, "provenance.ledger", "出典台帳に %s が無い" % key))
    return data, problems


def _v(detail, path=LEDGER, line=0, rule="provenance.ledger"):
    return distribution.violation(path, line, rule, detail)


def _dig(data, key):
    value = data
    for part in key.split("."):
        if not isinstance(value, dict) or part not in value:
            return None
        value = value[part]
    return value


def holder(copyright_text):
    match = COPYRIGHT.fullmatch(copyright_text or "")
    return match.group(1) if match else None


def _unique(rows, label, problems):
    seen = set()
    for row in rows:
        row_id = row.get("id") if isinstance(row, dict) else None
        if not row_id:
            problems.append(_v("%s に id の無い行がある" % label))
        elif row_id in seen:
            problems.append(_v("%s の id %s が重なっている" % (label, row_id)))
        seen.add(row_id)
    return seen


def _check_upstreams(data, problems):
    upstreams = {}
    for row in data.get("upstreams") or []:
        upstreams[row.get("id")] = row
        commit = row.get("commit") or ""
        if not COMMIT.fullmatch(commit) or row.get("commit_short") != commit[:7]:
            problems.append(_v("上流 %s のコミットが 40 桁でないか、短い形が先頭 7 桁でない" % row.get("id")))
        url = row.get("url") or ""
        former = row.get("former_urls")
        if not url.startswith("https://") or not isinstance(former, list) or url in former:
            problems.append(_v("上流 %s の URL は移転先を正とし、旧 URL は former_urls に持つ" % row.get("id")))
        if holder(row.get("copyright")) is None:
            problems.append(_v("上流 %s の著作権表示が「Copyright (c) 年 名前」の形でない" % row.get("id")))
    _unique(data.get("upstreams") or [], "upstreams", problems)
    return upstreams


def _check_licenses(root, data, upstreams, problems):
    for row in data.get("licenses") or []:
        path = row.get("path") or ""
        item = distribution.entry(root, path)
        if item is None or item.data is None:
            problems.append(_v("ライセンスの本文 %s が無い" % path))
            continue
        actual = hashlib.sha256(item.data).hexdigest()
        if actual != row.get("sha256"):
            problems.append(_v("ライセンスの本文 %s の SHA-256 が台帳と違う（本文を変えたら台帳も改める）" % path, path=path))
        if row.get("form") == "verbatim" and row.get("sha256") != row.get("upstream_sha256"):
            problems.append(_v("逐語のライセンス %s の sha256 と upstream_sha256 が一致しない" % path))
        if row.get("form") == "uri_only" and (not row.get("uri") or row.get("uri") not in (item.text or "")):
            problems.append(_v("URI だけのライセンス %s の本文に URI が無い" % path))
        if row.get("upstream") not in upstreams:
            problems.append(_v("ライセンス %s の上流 %s が upstreams に無い" % (path, row.get("upstream"))))


def _frontmatter_end(lines):
    """1 行目が「---」の frontmatter の、閉じの「---」の行の位置（0 始まり）。frontmatter で始まらない・閉じていなければ None"""
    if not lines or lines[0] != FRONTMATTER:
        return None
    for number in range(1, len(lines)):
        if lines[number] == FRONTMATTER:
            return number
    return None


def h1_index(lines, kind):
    """表示を置く H1 の行の位置（0 始まり）。h1_two_lines は 1 行目、frontmatter_h1_two_lines は frontmatter の後の空行を除いた
    最初の行。その行が「# 」で始まらない・frontmatter の形でなければ None"""
    if kind == H1_KIND:
        return 0 if lines and lines[0].startswith("# ") else None
    end = _frontmatter_end(lines)
    if end is None:
        return None
    number = end + 1
    while number < len(lines) and not lines[number].strip():
        number += 1
    return number if number < len(lines) and lines[number].startswith("# ") else None


def _display_problems(root, entry, upstreams):
    """entries の 1 行の表示の違反"""
    problems = []
    rel = entry.get("file") or ""
    display = entry.get("display") or {}
    kind = display.get("kind")
    method = entry.get("method")
    text = distribution.text_of(root, rel)
    if text is None:
        return [_v("行 %s のファイル %s が無い" % (entry.get("id"), rel))]
    if method in (2, 3) and kind in (None, "none"):
        problems.append(_v("方式 %s の行 %s の表示が none（表示が必須）" % (method, entry.get("id"))))
    rows = [upstreams.get(up) for up in entry.get("upstreams") or []]
    if None in rows:
        problems.append(_v("行 %s の upstreams に台帳に無い上流がある" % entry.get("id")))
        rows = [row for row in rows if row is not None]
    needed = [row.get("commit_short") for row in rows] + [holder(row.get("copyright")) for row in rows]
    if kind in MD_KINDS:
        lines = text.split("\n")
        head = h1_index(lines, kind) if rel.endswith(".md") else None
        if head is None or len(lines) < head + 3:
            where = "frontmatter の後の H1" if kind == FRONTMATTER_KIND else "H1"
            return problems + [_v("%s の %s の直下の 2 行が無い" % (rel, where), path=rel, line=1 if head is None else head + 1)]
        source_no, modification_no = head + 2, head + 3  # 1 始まりの行の番号（h1_two_lines では 2 行目と 3 行目）
        if not lines[head + 1].startswith(SOURCE_PREFIX) or not all(value and value in lines[head + 1] for value in needed):
            problems.append(_v("%d 行目が「出典: 」で始まり、上流のコミットと著作権者の名前を持つ形でない" % source_no, path=rel, line=source_no))
        if not lines[head + 2].startswith(MODIFICATION_PREFIX) or ("SPDX: " + (entry.get("spdx") or "")) not in lines[head + 2]:
            problems.append(_v("%d 行目が「改変: 」で始まり、SPDX 式を持つ形でない" % modification_no, path=rel, line=modification_no))
        for key, number in (("source_line", source_no), ("modification_line", modification_no)):
            if display.get(key) is not None and display[key] != lines[number - 1]:
                problems.append(_v("%d 行目が台帳の %s と逐語で一致しない" % (number, key), path=rel, line=number))
    elif kind in ("json_attribution", "json_notices_attribution"):
        try:
            block = _dig(json.loads(text), display.get("key") or "")
        except ValueError:
            block = None
        if not isinstance(block, dict):
            return problems + [_v("%s に表示（%s）が無い" % (rel, display.get("key")), path=rel)]
        source = block.get("source") or ""
        if not source.startswith(SOURCE_PREFIX) or not all(value and value in source for value in needed):
            problems.append(_v("表示の source が「出典: 」で始まり、上流のコミットと著作権者の名前を持つ形でない", path=rel))
        if not (block.get("modification") or "").startswith(MODIFICATION_PREFIX) or block.get("spdx") != entry.get("spdx"):
            problems.append(_v("表示の modification が「改変: 」で始まらないか、spdx が台帳と違う", path=rel))
    elif kind not in (None, "none"):
        problems.append(_v("行 %s の表示の種類 %s を知らない" % (entry.get("id"), kind)))
    return problems


def _check_entries(root, data, upstreams, problems):
    files = set()
    ids = _unique(data.get("entries") or [], "entries", problems)
    copyrights = set(row.get("copyright") for row in upstreams.values())
    for entry in data.get("entries") or []:
        files.add(entry.get("file"))
        method = entry.get("method")
        classes = entry.get("class") if isinstance(entry.get("class"), list) else [entry.get("class")]
        if method not in METHODS:
            problems.append(_v("行 %s の方式が 1〜3 でない" % entry.get("id")))
        if method == 3 and not set(classes) <= {"A", "B"}:
            problems.append(_v("方式 3 の行 %s の分類は A・B だけ" % entry.get("id")))
        for source in entry.get("sources") or []:
            # 素材ごとの方式（source.method）があればそれで見る（群のファイルは方式 2 の行の中に方式 1 の素材を持つ）
            source_method = source.get("method", method) if isinstance(source, dict) else method
            if isinstance(source, dict) and source.get("origin") == "community" and source_method != 1:
                problems.append(_v("行 %s の community 由来の素材 %s は方式 1 だけ" % (entry.get("id"), source.get("path"))))
        for path in entry.get("license_texts") or []:
            if distribution.entry(root, path) is None:
                problems.append(_v("行 %s のライセンスの本文 %s が無い" % (entry.get("id"), path)))
        if not set(entry.get("copyright") or []) <= copyrights:
            problems.append(_v("行 %s の著作権表示が上流の表示と逐語で一致しない" % entry.get("id")))
        problems.extend(_display_problems(root, entry, upstreams))
    return ids, files


def _check_reverse(root, files, problems):
    for item in distribution.text_entries(root):
        if item.rel in files or distribution.is_test(item.rel):
            continue
        if item.rel.endswith(".md"):
            lines = item.text.split("\n")
            if len(lines) >= 3 and lines[1].startswith(SOURCE_PREFIX) and lines[2].startswith(MODIFICATION_PREFIX):
                problems.append(_v("引き継ぎの表示を持つが台帳の entries に行が無い", path=item.rel, line=2))
                continue
            head = h1_index(lines, FRONTMATTER_KIND)
            if head is not None and len(lines) >= head + 3 and lines[head + 1].startswith(SOURCE_PREFIX) and \
                    lines[head + 2].startswith(MODIFICATION_PREFIX):
                problems.append(_v("frontmatter の後に引き継ぎの表示を持つが台帳の entries に行が無い", path=item.rel, line=head + 2))
        elif item.rel.endswith(".json"):
            try:
                data = json.loads(item.text)
            except ValueError:
                continue
            for key in ("attribution", "notices.attribution"):
                block = _dig(data, key) if isinstance(data, dict) else None
                if isinstance(block, dict) and str(block.get("source") or "").startswith(SOURCE_PREFIX):
                    problems.append(_v("引き継ぎの表示（%s）を持つが台帳の entries に行が無い" % key, path=item.rel))


def _check_items(root, data, entry_ids, problems):
    _unique(data.get("items") or [], "items", problems)
    for row in data.get("items") or []:
        if row.get("entry") not in entry_ids:
            problems.append(_v("項目の行 %s の entry %s が entries に無い" % (row.get("id"), row.get("entry"))))
        if row.get("method") not in METHODS:
            problems.append(_v("項目の行 %s の方式が 1〜3 でない" % row.get("id")))
        if row.get("origin") == "community" and row.get("method") != 1:
            problems.append(_v("community 由来の項目の行 %s は方式 1 だけ" % row.get("id")))
        for path in row.get("files") or []:
            if distribution.entry(root, path) is None:
                problems.append(_v("項目の行 %s のファイル %s が無い" % (row.get("id"), path)))


def _check_candidates(data, problems):
    _unique(data.get("candidates") or [], "candidates", problems)
    for row in data.get("candidates") or []:
        if row.get("status") not in CANDIDATE_STATUSES:
            problems.append(_v("候補の行 %s の status が %s のどれでもない" % (row.get("id"), "・".join(CANDIDATE_STATUSES))))
        if row.get("class") not in ("A", "B"):
            problems.append(_v("候補の行 %s の分類は A・B だけ（C は候補にしない）" % row.get("id")))
        if not row.get("target") or not row.get("owner"):
            problems.append(_v("候補の行 %s に行き先か担当が無い" % row.get("id")))


def check_ledger(root=None):
    root = distribution.pin(root)
    data, problems = load(root)
    if data is None:
        return problems
    upstreams = _check_upstreams(data, problems)
    _check_licenses(root, data, upstreams, problems)
    entry_ids, files = _check_entries(root, data, upstreams, problems)
    _check_reverse(root, files, problems)
    _check_items(root, data, entry_ids, problems)
    _check_candidates(data, problems)
    for key in ("classc", "ipa_teststrings"):
        path = _dig(data, "hash_lists.%s.path" % key)
        if not path or distribution.entry(root, path) is None:
            problems.append(_v("hash_lists.%s のファイルが無い" % key))
    return problems


# ---- 引用の上限 ----

def quoted_spans(text):
    """[(開始の位置, 中身, 閉じの次の位置)]。「」は入れ子を数え、“” と "" は同じ行の中の組"""
    spans = []
    index = 0
    size = len(text)
    while index < size:
        char = text[index]
        if char == "「":
            found = fixed_text.quoted_after(text, index)
            if found is not None:
                spans.append((index, found[0], found[1]))
                index = found[1]
                continue
        else:
            for open_mark, close_mark in QUOTE_PAIRS[1:]:
                if char == open_mark:
                    end = text.find(close_mark, index + 1)
                    newline = text.find("\n", index + 1)
                    if end != -1 and (newline == -1 or end < newline):
                        spans.append((index, text[index + 1:end], end + 1))
                        index = end + 1
                        break
            else:
                index += 1
                continue
            continue
        index += 1
    return spans


def _ipa_files(data):
    files = (data.get("ipa") or {}).get("files") if isinstance(data, dict) else None
    return list(files) if isinstance(files, list) else []


def check_quotes(root=None):
    root = distribution.pin(root)
    data, problems = load(root)
    if data is not None:
        problems = []  # 台帳の形の欠けは check_ledger が報告する（ここでは ipa の欄だけを使う）
    ipa_files = _ipa_files(data) if data is not None else []
    if data is not None and not ipa_files:
        problems.append(_v("出典台帳の ipa.files が無いか空", rule="provenance.notice"))
    for rel in ipa_files:
        text = distribution.text_of(root, rel)
        if text is None:
            problems.append(_v("ipa.files の %s が無い" % rel, rule="provenance.notice"))
        elif AI_NOTICE not in text:
            problems.append(_v("IPA 由来のファイルに「%s」の注記が無い（付録 B の 9.3 の 4）" % AI_NOTICE, path=rel, rule="provenance.notice"))
    for item in distribution.text_entries(root, suffixes=(".md", ".json"), exclude=QUOTE_EXCLUDE):
        text = item.text
        if item.rel.endswith(".md"):
            text = re.sub(r"`[^`\n]*`", lambda match: " " * len(match.group(0)), text)
        ipa_derived = item.rel in ipa_files
        attributed = 0
        for start, body, end in quoted_spans(text):
            line = distribution.line_of(text, start)
            if ATTRIBUTION_AFTER.match(text, end):
                attributed += 1
                if len(body) > QUOTE_MAX:
                    problems.append(distribution.violation(item.rel, line, "provenance.quote", "引用が %d 字で 1 箇所 100 字を超える" % len(body)))
            elif ipa_derived and len(body) > QUOTE_MAX and text[start] == "「":
                problems.append(distribution.violation(item.rel, line, "provenance.quote",
                                                       "IPA 由来のファイルの「」の中が %d 字（引用なら 1 箇所 100 字以内。語の言及なら短くする）" % len(body)))
        if attributed > QUOTES_PER_FILE:
            problems.append(distribution.violation(item.rel, 0, "provenance.quote", "出典つきの引用が %d 箇所で 1 ファイル 5 箇所を超える" % attributed))
    return problems

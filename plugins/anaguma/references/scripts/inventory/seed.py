"""seed 走査（08-impl-contracts の 2.3 の inventory/seed.py・LD-37・LD-51・AC-51）。対象を読むだけで、ファイルを開かない
（本文は呼び手の inventory.py が safe_io で読んで渡す）。

- 規則の正本は knowledge/viewpoints-seeds.json（seeds.items は言語の seed、seeds.file_items は言語に依存しない seed）。欄の
  名前は core/knowledge.py の論理名の対応（LD-51）で引く。照合は Python の re で 1 行ずつ re.search（flags が i なら大文字と
  小文字を区別しない）。一致は指摘ではなく判定の候補で、候補はすべて判定する（未判定は blocked。SC-11）
- 言語の seed は、その言語の globs のファイルと、uses_rules_of にその言語を持つ言語のファイル（typescript には javascript、
  vue には javascript と typescript）に当てる。.vue は script と script setup の中だけ（symbols.vue_script_view。行番号は
  元のまま）。file_items は globs のファイルの全体に当てる
- 一致した値（秘密など）を記録しない。残すのは所在（行・桁）・規則・種別・一致の長さだけ（seeds.rules.no_values）
- 行は LINE_MAX_CHARS で切って照合し、1 ファイル 1 規則の候補は MAX_HITS_PER_RULE_FILE 件まで。切った行の数と超えた
  件数を返し、在庫の「読めなかった・注意」に出す（黙って省かない）
- 版の範囲（viewpoints.json の release が 0.1.0）に当たる観点を 1 つも持たない seed は当てない（excluded に理由つきで残す）
- B24（retest static）の静的の再検査も scan_text(only=[規則の ID]) で同じ規則を当て直す
"""
import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import fnmatch
import re

from core import BBError, knowledge
from inventory import symbols

RELEASE = "0.1.0"
LINE_MAX_CHARS = 4096          # 照合する 1 行の長さの上限（本モジュールで決定。正規表現の所要を抑える）
MAX_HITS_PER_RULE_FILE = 20    # 1 ファイル 1 規則の候補の上限（本モジュールで決定。超えた数は記録する）
CANDIDATE_AREAS = ("static", "config")
KINDS = ("code", "config", "secret")
_RULE_ID = re.compile(r"[A-Z0-9][A-Z0-9_-]{1,63}")
_BACKREF = re.compile(r"\\[1-9]|\(\?P=")
_FLAGS = {"": 0, "i": re.IGNORECASE}


class SeedError(BBError):
    """seed の表が読めない・形が違う（内部エラー。終了コード 1）"""

    def __init__(self, message):
        BBError.__init__(self, message, exit_code=1)


def path_parts(relpath):
    """glob と比べるための小文字のパスの要素の並び。"""
    return relpath.lower().split("/")


class GlobSet(object):
    """glob の並びを前もって組み立てたもの。/ を含まない glob は名前（最後の要素）と、/ を含む glob は末尾の同じ数の
    要素と 1 つずつ比べる（fnmatch。大文字小文字を区別しない）。"""

    def __init__(self, globs):
        singles = []
        self.multi = []
        for glob in globs:
            parts = glob.lower().split("/")
            if len(parts) == 1:
                singles.append(fnmatch.translate(parts[0]))
            else:
                self.multi.append([re.compile(fnmatch.translate(part)) for part in parts])
        self.single = re.compile("|".join(singles)) if singles else None

    def match_parts(self, parts):
        if not parts:
            return False
        if self.single is not None and self.single.match(parts[-1]) is not None:
            return True
        for globs in self.multi:
            count = len(globs)
            if count <= len(parts) and all(glob.match(part) is not None
                                           for glob, part in zip(globs, parts[len(parts) - count:])):
                return True
        return False

    def match(self, relpath):
        return self.match_parts(path_parts(relpath))


def glob_match(relpath, pattern):
    """パス（/ 区切り）が 1 つの glob に合うか（GlobSet と同じ意味）。"""
    return GlobSet([pattern]).match(relpath)


def release_viewpoints(viewpoints_doc=None):
    """観点の ID → {title・areas・coverage_scope・p_level・release・in_release}（viewpoints.json の全件）。"""
    doc = knowledge.load("viewpoints") if viewpoints_doc is None else viewpoints_doc
    table = {}
    for item in knowledge.items("viewpoints", doc):
        vid = knowledge.field("viewpoints", item, "id")
        if not isinstance(vid, str) or not vid:
            continue
        areas = knowledge.field("viewpoints", item, "area", default=[])
        table[vid] = {
            "title": knowledge.field("viewpoints", item, "name", default=""),
            "areas": [area for area in areas if isinstance(area, str)] if isinstance(areas, list) else [],
            "coverage_scope": item.get("coverage_scope"),
            "p_level": knowledge.field("viewpoints", item, "p_level"),
            "release": item.get("release"),
            "in_release": item.get("release") == RELEASE,
            "detection": item.get("detection"),
        }
    return table


class SeedRule(object):
    """1 つの seed。language は言語の seed の言語（file_items は None）、globs は file_items の globs（言語の seed は None）。"""

    __slots__ = ("rule_id", "kind", "language", "globs", "globset", "regex", "pattern", "icase", "viewpoints", "hint",
                 "fp_note", "order")

    def __init__(self, rule_id, kind, language, globs, regex, pattern, icase, viewpoints, hint, fp_note, order):
        self.rule_id = rule_id
        self.kind = kind
        self.language = language
        self.globs = globs
        self.globset = GlobSet(globs) if globs is not None else None
        self.regex = regex
        self.pattern = pattern
        self.icase = icase
        self.viewpoints = viewpoints
        self.hint = hint
        self.fp_note = fp_note
        self.order = order

    def public(self):
        """packet に載せる形（パターンの本文は載せない）。"""
        return {"id": self.rule_id, "kind": self.kind, "language": self.language, "globs": self.globs,
                "viewpoints": list(self.viewpoints), "hint": self.hint, "fp_note": self.fp_note}


class RuleSet(object):
    """seed の表（言語の globs と規則）。seeds_doc・viewpoints_doc を渡さなければ知識資産を読む。"""

    def __init__(self, seeds_doc=None, viewpoints_doc=None):
        self.seeds_doc = knowledge.load("viewpoints-seeds") if seeds_doc is None else seeds_doc
        self.viewpoints = release_viewpoints(viewpoints_doc)
        table = knowledge.seed_languages(self.seeds_doc)
        self.languages = []
        self.uses = {}
        for language, entry in table.items():
            if language not in knowledge.SEED_LANGUAGES or not isinstance(entry, dict):
                continue
            globs = [glob.lower() for glob in entry.get("globs") or [] if isinstance(glob, str) and glob]
            self.languages.append((language, globs, GlobSet(globs)))
            self.uses[language] = knowledge.rule_languages(language, self.seeds_doc)
        seeds = self.seeds_doc.get("seeds") if isinstance(self.seeds_doc.get("seeds"), dict) else {}
        self.version = seeds.get("version")
        self.rules = []
        self.by_id = {}
        self.excluded = []
        self.errors = []
        self._seen = set()
        order = 0
        for group in ("items", "file_items"):
            entries = seeds.get(group)
            if not isinstance(entries, list):
                raise SeedError("seed の表に %s がありません" % group)
            for index, item in enumerate(entries):
                rule = self._rule(group, index, item, order)
                order += 1
                if rule is not None:
                    self.rules.append(rule)
                    self.by_id[rule.rule_id] = rule
        self._language_rules = {}
        self._prefilters = {}

    # ---- 規則の読み込み

    def _error(self, rule_id, error):
        self.errors.append({"rule_id": rule_id, "error": error})
        return None

    def _rule(self, group, index, item, order):
        name = "viewpoints-seeds"
        if not isinstance(item, dict):
            return self._error("%s#%d" % (group, index), "not_object")
        rule_id = knowledge.field(name, item, "rule_id")
        if not isinstance(rule_id, str) or not _RULE_ID.fullmatch(rule_id):
            return self._error("%s#%d" % (group, index), "rule_id")
        if rule_id in self._seen:
            return self._error(rule_id, "duplicate")
        self._seen.add(rule_id)
        language = None
        globs = None
        if group == "items":
            language = knowledge.field(name, item, "language")
            if language not in self.uses:
                return self._error(rule_id, "language")
            kind = "code"
        else:
            kind = item.get("kind")
            globs = item.get("globs")
            if kind not in ("secret", "config"):
                return self._error(rule_id, "kind")
            if not isinstance(globs, list) or not globs or not all(isinstance(g, str) and g for g in globs):
                return self._error(rule_id, "globs")
            globs = [glob.lower() for glob in globs]
        pattern = knowledge.field(name, item, "pattern")
        flags = knowledge.field(name, item, "flags", default="")
        flags = "" if flags is None else flags
        if flags not in _FLAGS:
            return self._error(rule_id, "flags")
        if not isinstance(pattern, str) or not pattern:
            return self._error(rule_id, "pattern")
        try:
            regex = re.compile(pattern, _FLAGS[flags])
        except re.error:
            return self._error(rule_id, "pattern")
        viewpoints = knowledge.field(name, item, "viewpoints", default=[])
        if not isinstance(viewpoints, list) or not all(isinstance(v, str) for v in viewpoints):
            return self._error(rule_id, "viewpoints")
        unknown = [vid for vid in viewpoints if vid not in self.viewpoints]
        if unknown:
            self.errors.append({"rule_id": rule_id, "error": "unknown_viewpoint", "viewpoints": unknown})
        in_release = [vid for vid in viewpoints if vid in self.viewpoints and self.viewpoints[vid]["in_release"]]
        if not in_release:
            self.excluded.append({"rule_id": rule_id, "reason": "viewpoints_out_of_release"})
            return None
        hint = knowledge.field(name, item, "note")
        fp_note = knowledge.field(name, item, "fp_note")
        return SeedRule(rule_id, kind, language, globs, regex, pattern, flags == "i", in_release,
                        hint if isinstance(hint, str) else None, fp_note if isinstance(fp_note, str) else None, order)

    # ---- ファイルと規則

    def language_of(self, relpath, parts=None):
        """seed の言語（knowledge の globs。大文字小文字を区別しない）。どれにも合わなければ None。"""
        parts = path_parts(relpath) if parts is None else parts
        for language, _globs, globset in self.languages:
            if globset.match_parts(parts):
                return language
        return None

    def language_globs(self):
        """言語 → globs（小文字。知識資産の並びのまま）。"""
        return dict((language, list(globs)) for language, globs, _globset in self.languages)

    def language_rules(self, language):
        if language is None:
            return []
        cached = self._language_rules.get(language)
        if cached is None:
            uses = self.uses.get(language, [])
            cached = [rule for rule in self.rules if rule.language is not None and rule.language in uses]
            self._language_rules[language] = cached
        return cached

    def file_rules(self, relpath, parts=None):
        parts = path_parts(relpath) if parts is None else parts
        return [rule for rule in self.rules if rule.globset is not None and rule.globset.match_parts(parts)]

    def rules_for(self, relpath, language):
        return self.language_rules(language), self.file_rules(relpath)

    def _prefilter(self, rules):
        """規則のどれかが一致する行だけを残すための 1 本の正規表現（どれかに一致 ⇔ 合わせた式に一致）。作れなければ None。"""
        key = tuple(rule.rule_id for rule in rules)
        if key in self._prefilters:
            return self._prefilters[key]
        combined = None
        if rules and not any(_BACKREF.search(rule.pattern) for rule in rules):
            parts = [("(?i:%s)" if rule.icase else "(?:%s)") % rule.pattern for rule in rules]
            try:
                combined = re.compile("|".join(parts))
            except re.error:
                combined = None
        self._prefilters[key] = combined
        return combined

    # ---- 照合

    def _scan_lines(self, rules, lines, line_max, hit_max, hits, counts, truncated):
        prefilter = self._prefilter(rules)
        for index, line in enumerate(lines, 1):
            if line.endswith("\r"):
                line = line[:-1]
            if len(line) > line_max:
                line = line[:line_max]
                truncated.add(index)
            if not line or (prefilter is not None and prefilter.search(line) is None):
                continue
            for rule in rules:
                matched = rule.regex.search(line)
                if matched is None:
                    continue
                total = counts.get(rule.rule_id, 0) + 1
                counts[rule.rule_id] = total
                if total <= hit_max:
                    hits.append({"rule_id": rule.rule_id, "line": index, "column": matched.start() + 1,
                                 "length": matched.end() - matched.start(), "kind": rule.kind,
                                 "language": rule.language, "order": rule.order})

    def scan_text(self, relpath, text, language, line_max=LINE_MAX_CHARS, hit_max=MAX_HITS_PER_RULE_FILE, only=None):
        """1 ファイルの本文に seed を当てる。戻り値 {hits: [{rule_id・line・column・length・kind・language}],
        line_truncated: [行], capped: {規則の ID: 一致した行の数}}（hits は行・桁・規則の順）。only は当てる規則の ID の並び。"""
        language_rules, file_rules = self.rules_for(relpath, language)
        if only is not None:
            wanted = set(only)
            language_rules = [rule for rule in language_rules if rule.rule_id in wanted]
            file_rules = [rule for rule in file_rules if rule.rule_id in wanted]
        hits = []
        counts = {}
        truncated = set()
        lines = text.split("\n")
        if language_rules:
            view_lines = symbols.vue_script_view(text).split("\n") if language == "vue" else lines
            self._scan_lines(language_rules, view_lines, line_max, hit_max, hits, counts, truncated)
        if file_rules:
            self._scan_lines(file_rules, lines, line_max, hit_max, hits, counts, truncated)
        hits.sort(key=lambda hit: (hit["line"], hit["column"], hit["order"]))
        for hit in hits:
            del hit["order"]
        capped = dict((rule_id, total) for rule_id, total in sorted(counts.items()) if total > hit_max)
        return {"hits": hits, "line_truncated": sorted(truncated), "capped": capped}

    def candidates(self, relpath, text, language, hits, first_number):
        """照合の結果を候補にする（ID は c + 4 桁以上の連番。first_number から）。囲むシンボルは seed の言語のファイルだけ。"""
        table = symbols.symbol_table(language, text) if hits and language in symbols.LANGUAGES else None
        out = []
        number = first_number
        for hit in hits:
            rule = self.by_id[hit["rule_id"]]
            areas = set()
            for vid in rule.viewpoints:
                areas.update(area for area in self.viewpoints[vid]["areas"] if area in CANDIDATE_AREAS)
            out.append({
                "id": candidate_id(number),
                "path": relpath,
                "line": hit["line"],
                "column": hit["column"],
                "length": hit["length"],
                "rule_id": rule.rule_id,
                "kind": rule.kind,
                "language": language,
                "viewpoint_ids": list(rule.viewpoints),
                "areas": sorted(areas),
                "symbol": table.at(hit["line"]) if table is not None else "",
            })
            number += 1
        return out

    def summary(self):
        return {"version": self.version, "rules": len(self.rules), "excluded": list(self.excluded),
                "errors": list(self.errors)}


def candidate_id(number):
    return "c%04d" % number


CANDIDATE_ID = r"c[0-9]{4,6}"

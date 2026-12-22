"""Keyword tokeniser shared by the indexer and the router.

``build_index`` tokenises each skill's description to build the inverted index;
``route`` tokenises the user's prompt to look candidates up in it.  The two
must therefore agree exactly - a difference in the minimum kanji run length, or
in the English stopword set, makes prompt tokens miss postings that were
written under different rules.

The tokeniser lives here rather than in ``build_index`` so that the prompt path
does not have to import the indexer (and, through it, everything the indexer
needs) just to split a string.  The rules are deliberately fixed constants
rather than configuration: two processes reading the same knob from different
places is precisely the failure this module exists to prevent.
"""
from __future__ import annotations

import re
from functools import lru_cache

# 漢字は 2 文字以上、カタカナは 4 文字以上を 1 語とみなす。短い連なりは助詞や
# 一般語に寄りすぎて、逆引き索引で overgeneric として捨てられるだけになる。
_KW_KANJI_RE = re.compile(r"[一-鿿]{2,}")
_KW_KATAKANA_RE = re.compile(r"[ァ-ヺー]{4,}")
_KW_ASCII_RE = re.compile(r"[A-Za-z][A-Za-z0-9_-]{1,}")
_STOPWORDS_EN: frozenset[str] = frozenset(
    {"the", "and", "for", "with", "this", "that", "from", "into", "use"}
)

# Indexing and scoring must recognise the same vocabulary in both languages.
# Preserve the original Japanese verb and upper-case format keys in old indexes.
_SKIP = re.compile(r"\bSKIP\s+(?:when|if|for)\b", re.IGNORECASE)
_TRIGGER_PHRASE_RE = re.compile(r'[「『]([^」』]+)[」』]|"([^"\n]{2,})"')
_VERBS = {
    "変換": "convert converting conversion", "生成": "generate generating generation",
    "出力": "output export exporting", "作成": "create creating creation author authoring build building",
    "修正": "edit editing change changing modify modifying fix fixing",
    "レビュー": "review reviewing", "削除": "delete deleting remove removing removal cleanup",
    "更新": "update updating updates", "確認": "check checking verify verifying inspect inspecting",
    "実行": "run running execute executing", "公開": "publish publishing", "起動": "launch launching",
    "追加": "add adding", "同期": "sync syncing synchronize synchronizing", "設計": "design designing",
    "保存": "save saving", "投稿": "post posting", "取得": "fetch fetching retrieve retrieving",
    "導入": "install installing setup", "分析": "analyze analyzing analysis", "実装": "implement implementing",
    "移行": "migrate migrating", "転送": "transfer transferring", "見積": "estimate estimating",
}
_NOUNS = {
    "HTML": "", "PDF": "", "PPTX": "powerpoint", "MD": "markdown", "DOCX": "word", "XLSX": "excel",
    "PLUGIN": "plugins プラグイン", "AGENT": "agents エージェント", "COMMAND": "commands コマンド",
    "SKILL": "skills スキル", "HOOK": "hooks フック", "MARKETPLACE": "マーケットプレイス",
    "TEST": "tests テスト", "CODE": "コード", "SETTINGS": "configuration 設定",
    "FILE": "files ファイル", "DESIGN": "デザイン", "THEME": "テーマ", "MOCK": "モック",
    "DOCUMENT": "documents 文書 資料", "MINUTES": "議事録", "MEETING": "meetings 会議",
    "HARNESS": "ハーネス", "CREDENTIALS": "認証情報", "ROUTING": "推薦", "HISTORY": "履歴",
}
_NOUNS.update(dict.fromkeys("PNG JPEG JPG SVG JSON YAML CSV GITHUB BACKLOG AZURE SLACK PR LICENSE README".split(), ""))
_VERB_KEYS = {alias: key for key, forms in _VERBS.items() for alias in forms.split()}
_NOUN_KEYS = {alias: key for key, forms in _NOUNS.items() for alias in [key.lower(), *forms.split()]}
_JA_NOUN_KEYS = {alias: key for alias, key in _NOUN_KEYS.items() if not alias.isascii()}


def split_description(text: str) -> tuple[str, str]:
    """Keep the entire exclusion, including filenames and sentences without a final dot."""
    positive, *negative = _SKIP.split(text, maxsplit=1)
    return positive.strip(), negative[0].strip().rstrip(".。") if negative else ""


def quoted_phrases(text: str) -> list[str]:
    """Return quoted examples once, in declaration order."""
    phrases = ((match[1] or match[2]).strip() for match in _TRIGGER_PHRASE_RE.finditer(text or ""))
    return list(dict.fromkeys(phrase for phrase in phrases if phrase))


@lru_cache(maxsize=256)
def skip_keys(tokens: tuple[str, ...]) -> tuple[frozenset[str], frozenset[str]]:
    verbs: set[str] = set()
    nouns: set[str] = set()
    for token in tokens:
        word = token.lower()
        if word in _VERB_KEYS:
            verbs.add(_VERB_KEYS[word])
        elif word in _NOUN_KEYS:
            nouns.add(_NOUN_KEYS[word])
        elif not word.isascii():
            verbs.update(v for v in _VERBS if v in word)
            nouns.update(key for alias, key in _JA_NOUN_KEYS.items() if alias in word)
    return frozenset(verbs), frozenset(nouns)


def skip_tokens(text: str) -> tuple[str, ...]:
    # カタカナの「スキル」「テスト」等は短くても除外判定には必要。
    return tuple(re.findall(r"[A-Za-z][A-Za-z0-9_-]+|[一-鿿]{2,}|[ァ-ヺー]{2,}", text))


_TEST_KINDS = (
    r"\bunit[ -]tests?\b|(?:単体|ユニット)テスト",
    r"\bintegration[ -]tests?\b|結合テスト",
    r"\bfunctional[ -]tests?\b|機能テスト",
    r"\bperformance[ -]tests?\b|性能テスト",
    r"\bsecurity[ -]tests?\b|セキュリティテスト",
    r"\b(?:acceptance|system|scenario)[ -]tests?\b|(?:受入|システム|シナリオ)テスト",
)


def excluded_combination(
    prompt: str, verbs: frozenset[str], nouns: frozenset[str], exclusion: str
) -> bool:
    """Require the same action and target within one exclusion alternative."""
    for clause in re.split(r"\bor\b|または|もしくは|[,;、。]", exclusion, flags=re.I):
        actions, targets = skip_keys(skip_tokens(clause))
        if not actions.intersection(verbs):
            continue
        common = targets.intersection(nouns)
        if common - {"TEST"}:
            return True
        if "TEST" in common:
            # "running unit tests" must not exclude a functional test.
            kinds = [kind for kind in _TEST_KINDS if re.search(kind, clause, re.I)]
            if not kinds or any(re.search(kind, prompt, re.I) for kind in kinds):
                return True
    return False


def extract_keywords(*texts: str) -> list[str]:
    """Return the de-duplicated keyword list for ``texts``, order preserved.

    ASCII tokens are lowercased (so ``PDF`` and ``pdf`` collapse); CJK tokens
    are kept verbatim.
    """
    seen: dict[str, None] = {}
    for text in texts:
        if not text:
            continue
        for token in _KW_KANJI_RE.findall(text):
            seen.setdefault(token, None)
        for token in _KW_KATAKANA_RE.findall(text):
            seen.setdefault(token, None)
        for token in _KW_ASCII_RE.findall(text):
            lower = token.lower()
            if lower in _STOPWORDS_EN:
                continue
            seen.setdefault(lower, None)
    return list(seen)

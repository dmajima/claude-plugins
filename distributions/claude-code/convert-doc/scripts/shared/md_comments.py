"""Find the HTML comments of a Markdown document and leave its code alone.

Shared by the HTML and PowerPoint converters. Comments hold notes that are not meant for the
reader, so they go before anything else reads the text: a heading, a table separator or a blank
line inside a comment must not take part in the document.

python-markdown, which makes the HTML, and CommonMark, which GitHub follows, disagree about some
indented lines and backticks. Those are code only if both say so: a note that one of them hides
must not appear in the output. For fences, which python-markdown finds only at the start of a
line, CommonMark decides.
"""
import re

_FENCE_RE = re.compile(
    r"(?P<fence>```+(?=[^`\n]*\n)|~~~+)[^\n]*\n.*?^ {0,3}(?P=fence)[ \t]*$"
    # In an item or a quote, as long as its lines are as deep as the fence.
    r"|(?![`~])(?P<deep>[ \t>]*)(?P<item>(?:[-*+]|\d+[.)])[ \t]+)?(?P<inner>```+(?=[^`\n]*\n)|~~~+)[^\n]*\n"
    r"(?:(?![ \t>]*(?P=inner)[ \t]*$)(?:(?P=deep)(?(item)[ \t])[^\n]*|[ \t>]*)\n)*+[ \t>]*(?P=inner)[ \t]*$",
    re.DOTALL | re.MULTILINE,
)
# The start of a line that does not go on with the text above: a blank line, a heading, a quote, a
# tag, an item, a rule, a fence or a table row.
_NEXT = r"[ \t]*(?:$|[#><]|(?:[-*+]|\d+[.)])[ \t]|[-=]+[ \t]*$|(?:[*_][ \t]*){3,}+$|```|~~~)|[^\n]*\|"
# Possessive repeats (++, *+ and }+) keep no way back, so a large data URI costs no extra memory.
_TOKEN_RE = re.compile(
    r"\\[\\`]"  # An escaped backslash or backtick.
    # A code span, in one paragraph: up to the next backticks of the same number.
    r"|(?<!`)(?P<ticks>`++)(?:[^`\n]++|\n(?!" + _NEXT + r")|(?!(?P=ticks)(?!`))`++)*+(?P=ticks)(?!`)"
    r"|(?P<comment><!--)|(?P<end>\n)",
    re.MULTILINE,
)
# A heading or a table row: its text ends with the line.
_ONE_LINE_RE = re.compile(r"[ \t>]*(?:(?:[-*+]|\d+[.)])[ \t]+)*+#|[^\n]*\|")
# What may precede a comment that starts its line: indentation and the marks of items and quotes.
_LINE_START_RE = re.compile(r"[ \t]*(?:(?:[-*+>]|\d+[.)])[ \t]+)*+")
_COMMENT_LINE_RE = re.compile(r" {0,3}<!--")
_LINE_REST_RE = re.compile(r"[ \t]*$", re.MULTILINE)
_BLANK_LINE_RE = re.compile(r"\n[ \t]*\n")


def replace_comments(text: str, alone: str, inline: str | None = None) -> str:
    """Put a sign in the place of every comment outside code.

    ``alone`` stands for a comment that starts its line, ``inline`` for one after other text. They
    are the same if ``inline`` is left out.
    """
    if "<!--" not in text:  # Most documents.
        return text
    out = []
    copied = 0
    for start, end, first in _comments(text + "\n"):
        before, sign = text[copied:start], alone if first or inline is None else inline
        if not sign and _LINE_REST_RE.match(text, end):
            # Two blanks at the end of a line are a line break. Those before the comment go with it.
            while not (before := before.rstrip(" \t")) and out:
                before = out.pop()
        out += [before, sign]
        copied = end
    return "".join([*out, text[copied:]])


def _comments(text: str):
    """Yield the start and the end of every comment, and whether it starts its line.

    A comment that starts its line may contain blank lines. After text or the mark of a heading it
    has to end in the same paragraph; otherwise, and without a "-->", the "<!--" is text.
    """
    blocks = _Blocks()
    at = 0
    while at < len(text):
        begin, stop = at, text.index("\n", at)
        if blocks.is_code(text[at:stop].expandtabs(4)):
            at = stop + 1
            continue
        if fence := _FENCE_RE.match(text, at):
            if fence["fence"]:
                blocks.is_code("")  # No text goes on below it.
            at = fence.end() + 1
            continue
        one_line = _ONE_LINE_RE.match(text, at)
        passed = at  # The end of the last comment that started the line.
        while token := _TOKEN_RE.search(text, at, stop + 1 if one_line else len(text)):
            at = token.end()
            if token["end"]:
                break
            if not token["comment"]:
                continue
            start = token.start()
            end = text.find("-->", start + 2) + len("-->")  # "<!-->" is a whole comment.
            if end < at:
                return  # No comment ends after this point.
            first = _LINE_START_RE.fullmatch(text, passed, start)
            if not first and _BLANK_LINE_RE.search(text, start, end):
                continue
            yield start, end, bool(first)
            at, stop = end, text.index("\n", end)
            if first:
                passed = end
        if _COMMENT_LINE_RE.match(text, begin) and not text[passed:at].strip():
            blocks.is_code("")
            blocks.note = True


_MARK_RE = re.compile(r"(?:[-*+]|\d+(?P<kind>[.)]))(?: {1,4}(?! )| )")
_HEADING_RE = re.compile(r"#{1,6}(?: |$)|([-*_])(?: *\1){2,}+ *$")  # Or a rule. No text goes on after them.
_QUOTE_RE = re.compile(r"(?: {0,3}> ?)++")
_TAG_RE = re.compile(r"</?[A-Za-z]")


class _Blocks:
    """Follows the items and quotes of a document to tell code made by indentation from text."""

    def __init__(self, quoted: bool = False):
        self.quoted = quoted
        self.quote = None  # Follows the text of the quote above.
        # Right below a comment, or after a tag at the start of a line, indentation is only for looks.
        self.note = self.html = False
        # python-markdown: the lists around the last line ("." for numbers, "-" for others), how many
        # of them are around its block (None: the next line starts a block), whether a paragraph, a
        # list or code can begin here, and whether the block goes on with a list.
        self.lists = ""
        self.around = None
        self.begins = self.tight = False
        # CommonMark: the columns where the texts of the items around start, and whether the last
        # line leaves a text open.
        self.items = []
        self.open = False

    def is_code(self, line: str) -> bool:
        """Read the next line, with spaces for tabs. Returns whether indentation makes it code."""
        text = line.lstrip(" ")
        at = columns = len(line) - len(text)
        starts = self.around is None
        if not text:
            self.around, self.open, self.note = None, False, False
            if self.quote:
                self.quote.is_code("")
            return False
        heading = _HEADING_RE.match(text)
        items, kinds = [], ""  # The marks of items: the column after each, and what it is.
        while not heading and (mark := _MARK_RE.match(line, at)):
            at = mark.end()
            items.append(at)
            kinds += mark["kind"] or "-"
        if columns < 4 and not text.startswith("<!--"):  # A tag has effect up to the next block of text.
            self.html = bool(_TAG_RE.match(text)) or self.html and not starts
        code = self._commonmark(columns, items, heading)
        code &= self._python_markdown(columns, kinds.partition(")")[0], heading)  # It has no "1)".
        if code:
            return not (self.html or self.note)
        self.note = False
        quote = None if self.quoted else _QUOTE_RE.match(line, at)
        if quote:
            self.quote = self.quote or _Blocks(quoted=True)
            return self.quote.is_code(line[quote.end():])
        if starts:
            self.quote = None
        elif self.quote:
            self.quote.is_code(line)  # It can go on with the text of the quote above.
        return False

    def _python_markdown(self, columns: int, kinds: str, heading) -> bool:
        """Takes a whole block into the item where it starts. Every list around takes four columns."""
        if self.around is None:
            self.around, self.begins = min(columns // 4, len(self.lists)), True
        deep = columns - self.around * 4 if columns >= self.around * 4 else columns
        level = self.around + deep // 4
        if self.begins and deep >= 4:
            self.lists = self.lists[:self.around]
            return True
        if heading and not deep:
            self.lists, self.begins = self.lists[:self.around], True
        elif self.begins:
            self.lists = self.lists[:self.around] + kinds
            self.begins, self.tight = False, bool(kinds)
        elif self.tight and kinds and level <= len(self.lists) and self.lists[level:level + 1] in ("", kinds[0]):
            self.lists = self.lists[:level] + kinds
        return False

    def _commonmark(self, columns: int, items: list, heading) -> bool:
        """Goes line by line. An item takes the columns up to its text."""
        around = [column for column in self.items if column <= columns]
        if columns - (around[-1] if around else 0) >= 4:
            if not self.open:
                self.items = around
            return not self.open
        if items or heading or not self.open:
            self.items, self.open = around + items, not heading
        return False

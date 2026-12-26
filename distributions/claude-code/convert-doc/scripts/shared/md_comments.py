"""Find the HTML comments of a Markdown document and leave its code alone.

Shared by the HTML and PowerPoint converters. Comments hold notes that are not meant for the
reader, so they go before anything else reads the text: a heading, a table separator or a blank
line inside a comment must not take part in the document.
"""
import re

# The leftmost match wins: a comment can hold a code fence, and code can hold a comment.
_CODE_OR_COMMENT_RE = re.compile(
    r"^(?P<fence>```+(?=[^`\n]*\n)|~~~+)[^\n]*\n.*?^(?P=fence)[ \t]*$"  # Fenced code.
    r"|\\[\\`]"  # An escaped backslash or backtick.
    r"|(?<!`)(?P<ticks>`++)(?:(?!\n[ \t]*\n).)+?(?<!`)(?P=ticks)(?!`)"  # A code span, in one paragraph.
    r"|(?P<comment><!--)",
    re.DOTALL | re.MULTILINE,
)
# What may precede a comment that starts its line: indentation and the marks of items and quotes.
_LINE_START_RE = re.compile(r"[ \t]*(?:(?:[-*+>]|\d+\.)[ \t]+)*")
_BLANK_LINE_RE = re.compile(r"\n[ \t]*\n")
_ITEM_RE = re.compile(r"[ \t]*(?:[-*+]|\d+\.)[ \t]")
_HEADING_RE = re.compile(r"#{1,6}[ \t]")


def replace_comments(text: str, mark: str) -> str:
    """Put ``mark`` in the place of every comment outside code.

    A comment that starts its line may contain blank lines. In the middle of a line it has to end
    in the same paragraph; otherwise, and without a "-->", the "<!--" is text.
    """
    out = []
    copied = at = 0
    indented = None  # The lines of indented code, looked up once a comment needs them.
    while match := _CODE_OR_COMMENT_RE.search(text, at):
        at = match.end()
        if match["comment"] is None:
            continue
        end = text.find("-->", at) + len("-->")
        if end < at:
            break  # No comment ends after this point.
        start = match.start()
        line = text.rfind("\n", 0, start) + 1
        if text[line] in " \t":
            if indented is None:
                indented = _indented_code(text)
            if line in indented:
                at = text.find("\n", start) + 1 or len(text)  # The next line answers for itself.
                continue
        if _LINE_START_RE.fullmatch(text, line, start) or not _BLANK_LINE_RE.search(text, start, end):
            out += [text[copied:start], mark]
            copied = at = end
    return "".join([*out, text[copied:]])


def _indented_code(text: str) -> set:
    """Where the lines of the code blocks made by indentation start.

    Such a block follows a blank line or a heading, four columns deeper than the text around it.
    An item takes four of them for its own paragraphs. A line that is not deep enough ends the code.
    """
    found = set()
    around = []  # (Columns, columns that code needs below it) of the lines above, each deeper than the last.
    code = None  # The columns that make the current block code, or 0 for text. None between blocks.
    start = 0
    for line in text.split("\n"):
        if not line.strip():
            code = None
        else:
            spread = line.expandtabs(4)
            columns = len(spread) - len(spread.lstrip(" "))
            while around and around[-1][0] >= columns:
                around.pop()
            if code is None:
                code = around[-1][1] if around else 4
            if columns < code:
                code = 0
            if code:
                found.add(start)
            around.append((columns, columns // 4 * 4 + (8 if _ITEM_RE.match(line) else 4)))
            if _HEADING_RE.match(line):
                code = None
        start += len(line) + 1
    return found

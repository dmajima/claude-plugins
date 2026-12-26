"""Find the HTML comments of a Markdown document and leave its code alone.

Shared by the HTML and PowerPoint converters. Comments hold notes that are not meant for the
reader, so they go before anything else reads the text: a heading, a table separator or a blank
line inside a comment must not take part in the document.
"""
import re

# The leftmost match wins: a comment can hold a code fence, and code can hold a comment. The
# possessive repeats (++ and *+) keep no way back, so a large data URI costs no extra memory.
_CODE_OR_COMMENT_RE = re.compile(
    r"^(?P<fence>```+(?=[^`\n]*\n)|~~~+)[^\n]*\n.*?^(?P=fence)[ \t]*$"  # Fenced code.
    # The same in an item, as long as its lines are as deep as the fence.
    r"|^(?P<deep>[ \t]+)(?P<inner>```+(?=[^`\n]*\n)|~~~+)[^\n]*\n"
    r"(?:(?![ \t]*(?P=inner)[ \t]*$)(?:(?P=deep)[^\n]*|[ \t]*)\n)*+[ \t]*(?P=inner)[ \t]*$"
    r"|\\[\\`]"  # An escaped backslash or backtick.
    # A code span, in one paragraph: up to the next backticks of the same number.
    r"|(?<!`)(?P<ticks>`++)(?:[^`\n]++|\n(?![ \t]*\n)|(?!(?P=ticks)(?!`))`++)*+(?P=ticks)(?!`)"
    r"|(?P<comment><!--)",
    re.DOTALL | re.MULTILINE,
)
# What may precede a comment that starts its line: indentation and the marks of items, quotes and headings.
_LINE_START_RE = re.compile(r"[ \t]*(?:(?:[-*+>]|\d+\.)[ \t]+)*(?P<heading>#{1,6}[ \t]+)?")
_BLANK_LINE_RE = re.compile(r"\n[ \t]*\n")
_ITEM_RE = re.compile(r" *(?:[-*+]|\d+\.) ")
_HEADING_RE = re.compile(r"#{1,6}[ \t]")


def replace_comments(text: str, alone: str, inline: str | None = None) -> str:
    """Put a sign in the place of every comment outside code.

    ``alone`` stands for a comment that starts its line, ``inline`` for one after other text. They
    are the same if ``inline`` is left out.

    A comment that starts its line may contain blank lines. After a heading mark or other text it
    has to end in the same paragraph; otherwise, and without a "-->", the "<!--" is text.
    """
    out = []
    copied = at = 0
    passed = 0  # The end of the last comment that started its line.
    indented = None  # The lines of indented code, looked up once a comment needs them.
    while match := _CODE_OR_COMMENT_RE.search(text, at):
        at = match.end()
        if match["comment"] is None:
            continue
        start = match.start()
        end = text.find("-->", start + 2) + len("-->")  # "<!-->" is a whole comment.
        if end < at:
            break  # No comment ends after this point.
        line = text.rfind("\n", 0, start) + 1
        if text[line] in " \t":
            if indented is None:
                indented = _indented_code(text)
            if line in indented:
                at = text.find("\n", start) + 1 or len(text)  # The next line answers for itself.
                continue
        first = _LINE_START_RE.fullmatch(text, max(line, passed), start)
        if (not first or first["heading"]) and _BLANK_LINE_RE.search(text, start, end):
            continue
        out += [text[copied:start], alone if first or inline is None else inline]
        copied = at = end
        if first:
            passed = end
    return "".join([*out, text[copied:]])


def _indented_code(text: str) -> set:
    """Where the lines of the code blocks made by indentation start.

    Such a block follows a blank line or a heading, four columns deeper than the text around it. In an
    item, python-markdown and CommonMark (GitHub) count differently. It is code if both say so: a
    note that one of them hides must not appear in the output. A line that is not deep enough ends
    the code.
    """
    found = set()
    around = []  # The depth so far, each deeper than the last: columns, columns of code below, columns of the item's text.
    code = None  # The columns that make the current block code, or 0 for text. None between blocks.
    start = 0
    for line in text.split("\n"):
        if not line.strip():
            code = None
        else:
            spread = line.expandtabs(4)
            columns = len(spread) - len(spread.lstrip(" "))
            item, heading = _ITEM_RE.match(spread), _HEADING_RE.match(line)
            # A wrapped line says nothing about the depth.
            if code is None or item or heading:
                while around and around[-1][0] >= columns:
                    around.pop()
                _, below, inner = around[-1] if around else (0, 4, 0)
                if code is None:
                    code = below
                inner = item.end() if item else inner if columns >= inner else 0
                around.append((columns, max(columns // 4 * 4 + (8 if item else 4), inner + 4), inner))
            if columns < code:
                code = 0
            if code:
                found.add(start)
            if heading:
                code = None
        start += len(line) + 1
    return found

"""Split a cleaned page by heading, then pack blocks into parts of at most N tokens (plan 4.3)."""

import html
import re
from collections.abc import Callable
from dataclasses import dataclass

Count = Callable[[str], int]

HEADING = re.compile(r"^(#{2,4})\s+(.*?)\s*#*\s*$")
EXPLICIT_ANCHOR = re.compile(r"\s*\{[^}]*#([\w.:-]+)[^}]*\}\s*$")
FENCE = re.compile(r"^\s*(`{3,}|~{3,})")
LIST_ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")
HTML_TAG = re.compile(
    r"</?(?:table|tbody|thead|tr|td|th|div|span|p|br|hr|a|ul|ol|li|dl|dt|dd|b|i|u|em|strong|code|"
    r"sup|sub|h[1-6]|img|details|summary|caption|pre|center|iframe|video|kbd|blockquote|figure|"
    r"figcaption|svg|object)\b[^<>]*>",
    re.IGNORECASE,
)
# A full stop that does not end a sentence.
ABBREVIATIONS = ("e.g.", "i.e.", "etc.", "vs.", "cf.", "approx.", "no.", "Fig.", "incl.")


@dataclass(frozen=True)
class Block:
    kind: str  # text | code | table
    text: str


@dataclass(frozen=True)
class PagePart:
    anchor: str
    part: int
    trail: list[str]
    blocks: list[Block]

    @property
    def body(self) -> str:
        return "\n\n".join(b.text for b in self.blocks)

    def sentences(self) -> list[str]:
        return [s for block in self.blocks for s in block_sentences(block)]


def slug(heading: str) -> str:
    """Hugo's "blackfriday" anchor style, which kubernetes.io uses."""
    return re.sub(r"[^\w]+|_+", "-", heading.lower()).strip("-")


def inline(text: str) -> str:
    """Drop Markdown and HTML markup from one line, leaving code spans untouched."""
    spans: list[str] = []

    def hide(found: re.Match[str]) -> str:
        spans.append(found[0])
        return f"\x00{len(spans) - 1}\x00"

    text = re.sub(r"`[^`]*`", hide, text)
    text = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = HTML_TAG.sub("", text)
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"(?<![\w*])\*(?!\s)([^*]+?)\*(?![\w*])", r"\1", text)
    text = re.sub(r"(?<!\w)_(?!\s)([^_]+?)_(?!\w)", r"\1", text)
    text = html.unescape(text)
    text = re.sub(r"\[((?:[^\[\]]|\[[^\]]*\])*)\]\((?:[^()]|\([^()]*\))*\)", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\[[^\]]*\]", r"\1", text)
    text = re.sub(r"\x00(\d+)\x00", lambda m: spans[int(m[1])], text)
    return re.sub(r"[ \t]+", " ", text).strip()


def _html_rows(text: str) -> str:
    text = re.sub(r"(?i)\s*</t[dh]>\s*(?=<t[dh])", " | ", text)
    return re.sub(r"(?i)</tr>", "\n", text)


def parse_blocks(lines: list[str]) -> list[Block]:
    blocks: list[Block] = []
    paragraph: list[str] = []
    table: list[str] = []
    fence: list[str] = []
    marker = ""

    def flush() -> None:
        if paragraph:
            text = inline(" ".join(x.strip() for x in paragraph))
            if text and not re.fullmatch(r"[|\s:-]*|\[[^\]]+\]:\s*\S+", text):
                blocks.append(Block("text", text))
            paragraph.clear()
        if table:
            rows = [inline(r) for r in table if not re.fullmatch(r"[|\s:-]+", r)]
            if rows:
                blocks.append(Block("table", "\n".join(r for r in rows if r)))
            table.clear()

    for line in lines:
        if marker:
            fence.append(line)
            found = FENCE.match(line)
            if found and found[1].startswith(marker):
                indent = len(fence[0]) - len(fence[0].lstrip())
                body = [x[indent:] if x[:indent].isspace() else x for x in fence]
                if len(body) > 2:
                    blocks.append(Block("code", "\n".join(body).strip()))
                marker, fence = "", []
            continue
        if found := FENCE.match(line):
            flush()
            marker, fence = found[1], [line]
            continue
        stripped = line.strip()
        if not stripped:
            flush()
        elif re.match(r"^\[[^\]]+\]:\s*\S+", stripped):
            continue
        elif stripped.startswith("|"):
            if paragraph:
                flush()
            table.append(stripped)
        elif LIST_ITEM.match(line) or stripped.startswith("#"):
            flush()
            paragraph.append(stripped.lstrip("#"))
        else:
            if table:
                flush()
            paragraph.append(stripped)
    flush()
    if fence:  # an unclosed fence still holds text worth keeping
        blocks.append(Block("code", "\n".join(fence).strip()))
    return blocks


def split_sentences(text: str) -> list[str]:
    """Sentences that are exact substrings of the text."""
    out: list[str] = []
    start = 0
    for found in re.finditer(r"[.!?][\"')\]]*(?=\s+[\"'`(\[]?[A-Z0-9`\-])", text):
        end = found.end()
        head = text[start:end]
        if head.endswith(ABBREVIATIONS) or head.count("`") % 2:
            continue
        out.append(head.strip())
        start = end
    out.append(text[start:].strip())
    return [s for s in out if s]


def block_sentences(block: Block) -> list[str]:
    if block.kind == "code":
        return [block.text]
    if block.kind == "table":
        return block.text.split("\n")
    return split_sentences(block.text)


def shrink(block: Block, limit: int, count: Count) -> list[Block]:
    """Split a block that alone exceeds the limit: code and tables by line, text by sentence."""
    if count(block.text) <= limit:
        return [block]
    if block.kind == "text":
        units, joiner = split_sentences(block.text), " "
    else:
        units, joiner = block.text.split("\n"), "\n"
    pieces: list[str] = []
    for unit in units:
        if count(unit) > limit:  # one enormous line: fall back to words
            words = unit.split(" ")
            step = max(len(words) * limit // count(unit) - 1, 1)
            pieces += [" ".join(words[i : i + step]) for i in range(0, len(words), step)]
        else:
            pieces.append(unit)
    out: list[str] = []
    for piece in pieces:
        if out and count(out[-1] + joiner + piece) <= limit:
            out[-1] = out[-1] + joiner + piece
        else:
            out.append(piece)
    return [Block(block.kind, text) for text in out if text.strip()]


def pack(blocks: list[Block], limit: int, count: Count) -> list[list[Block]]:
    parts: list[list[Block]] = []
    size = 0
    for block in (piece for b in blocks for piece in shrink(b, limit, count)):
        tokens = count(block.text)
        if parts and size + tokens <= limit:
            parts[-1].append(block)
            size += tokens
        else:
            parts.append([block])
            size = tokens
    return parts


def sections(text: str) -> list[tuple[str, list[str], list[str]]]:
    """(anchor, headings below the page title, lines) for each level 2 to 4 heading."""
    found: list[tuple[str, list[str], list[str]]] = [("_intro", [], [])]
    stack: list[tuple[int, str]] = []
    used: dict[str, int] = {}
    marker = ""
    for line in _html_rows(text).split("\n"):
        fence = FENCE.match(line)
        if marker:
            if fence and fence[1].startswith(marker):
                marker = ""
        elif fence:
            marker = fence[1]
        elif heading := HEADING.match(line):
            level, raw = len(heading[1]), heading[2]
            explicit = EXPLICIT_ANCHOR.search(raw)
            title = inline(EXPLICIT_ANCHOR.sub("", raw)).replace("`", "")
            anchor = explicit[1] if explicit else slug(title)
            seen = used.get(anchor, 0)
            used[anchor] = seen + 1
            if seen:
                anchor = f"{anchor}-{seen}"
            stack = [(n, t) for n, t in stack if n < level] + [(level, title)]
            found.append((anchor, [t for _, t in stack], []))
            continue
        found[-1][2].append(line)
    return found


def split_page(title: str, text: str, limit: int, count: Count) -> list[PagePart]:
    parts: list[PagePart] = []
    for anchor, trail, lines in sections(text):
        for index, blocks in enumerate(pack(parse_blocks(lines), limit, count)):
            parts.append(PagePart(anchor, index, [title, *trail], blocks))
    return parts

"""A tiny, dependency-free HTML DOM with a practical CSS selector subset.

It is intentionally small but handles the messy HTML found on download sites:
unclosed tags, implicit ``<p>``/``<li>``/``<td>`` closing, malformed nesting.

Supported selectors::

    div
    .class
    #id
    div.class#id[attr]
    [attr], [attr=value], [attr*=value], [attr^=value], [attr$=value]
    div a            (descendant)
    div > a          (child)
    a.one, a.two     (comma separated groups)
    :first-child, :last-child, :nth-child(2), :not(.x)
"""

from __future__ import annotations

import re
from html.parser import HTMLParser
from typing import Iterable, Iterator

VOID_TAGS = {
    "area", "base", "br", "col", "embed", "hr", "img", "input", "link",
    "meta", "param", "source", "track", "wbr",
}

BLOCK_TAGS = {
    "address", "article", "aside", "blockquote", "details", "div", "dl",
    "fieldset", "figcaption", "figure", "footer", "form", "h1", "h2", "h3",
    "h4", "h5", "h6", "header", "hr", "main", "menu", "nav", "ol", "p", "pre",
    "section", "table", "ul",
}

# tag -> tags that implicitly close it when opened
AUTO_CLOSE = {
    "p": {"p"},
    "li": {"li"},
    "dt": {"dt", "dd"},
    "dd": {"dt", "dd"},
    "td": {"td", "th", "tr"},
    "th": {"td", "th", "tr"},
    "tr": {"tr"},
    "option": {"option"},
    "a": {"a"},
}

_SELECTOR_SPLIT = re.compile(r"\s*>\s*|\s+")
_COMPOUND = re.compile(
    r"""
    (?P<tag>[a-zA-Z][\w-]*|\*)?                 # tag
    (?P<rest>(?:\#[-\w]+|\.[-\w]+|\[[^\]]*\]|:[-\w]+(?:\([^)]*\))?)*)
    """,
    re.X,
)
_PART = re.compile(r"\#([-\w]+)|\.([-\w]+)|\[([^\]]*)\]|:([-\w]+)(?:\(([^)]*)\))?")


class Node:
    """A DOM element.  ``children`` contains ``Node`` objects and text strings."""

    __slots__ = ("tag", "attrs", "children", "parent")

    def __init__(self, tag: str = "#document", attrs: Iterable[tuple[str, str | None]] | None = None,
                 parent: "Node | None" = None) -> None:
        self.tag = (tag or "").lower()
        self.attrs: dict[str, str] = {}
        if attrs:
            for key, value in attrs:
                self.attrs[key.lower()] = value if value is not None else ""
        self.children: list[Node | str] = []
        self.parent = parent

    # ------------------------------------------------------------------ basics
    def __repr__(self) -> str:
        return f"<Node {self.tag} {self.attrs.get('class', '')!r}>"

    def __iter__(self) -> Iterator["Node"]:
        return iter(self.elements())

    def elements(self) -> list["Node"]:
        return [c for c in self.children if isinstance(c, Node)]

    @property
    def classes(self) -> set[str]:
        return set((self.attrs.get("class") or "").split())

    @property
    def id(self) -> str:
        return self.attrs.get("id", "")

    def get(self, name: str, default: str | None = None) -> str | None:
        return self.attrs.get(name.lower(), default)

    def has_class(self, name: str) -> bool:
        return name in self.classes

    def descendants(self) -> Iterator["Node"]:
        for child in self.elements():
            yield child
            yield from child.descendants()

    # ------------------------------------------------------------------- text
    @property
    def text(self) -> str:
        """Visible text of this node and its descendants (script/style skipped)."""
        parts: list[str] = []

        def walk(node: Node) -> None:
            for child in node.children:
                if isinstance(child, Node):
                    if child.tag in ("script", "style", "noscript", "template"):
                        continue
                    walk(child)
                else:
                    parts.append(child)

        walk(self)
        return re.sub(r"\s+", " ", " ".join(parts)).strip()

    @property
    def own_text(self) -> str:
        return re.sub(r"\s+", " ", " ".join(c for c in self.children if isinstance(c, str))).strip()

    # --------------------------------------------------------------- selectors
    def select(self, selector: str) -> list["Node"]:
        results: list[Node] = []
        seen: set[int] = set()
        for group in _split_groups(selector):
            steps = _parse_group(group)
            if not steps:
                continue
            found: list[Node] = []
            for node in self.descendants():
                _collect_matches(node, steps, 0, found)
            for node in found:
                if id(node) not in seen:
                    seen.add(id(node))
                    results.append(node)
        return results

    def find(self, selector: str) -> "Node | None":
        found = self.select(selector)
        return found[0] if found else None

    def find_all(
        self,
        tag: str | None = None,
        class_: str | None = None,
        id: str | None = None,
        attrs: dict[str, str] | None = None,
    ) -> list["Node"]:
        out = []
        for node in self.descendants():
            if tag and node.tag != tag.lower():
                continue
            if class_ and class_ not in node.classes:
                continue
            if id and node.id != id:
                continue
            if attrs and any(node.get(k) != v for k, v in attrs.items()):
                continue
            out.append(node)
        return out

    def closest(self, selector: str) -> "Node | None":
        node: Node | None = self
        while node is not None:
            if node._matches_selector(selector):
                return node
            node = node.parent
        return None

    def _matches_selector(self, selector: str) -> bool:
        for group in _split_groups(selector):
            steps = _parse_group(group)
            if steps and len(steps) == 1 and steps[0][1](self):
                return True
        return False


def _split_groups(selector: str) -> list[str]:
    groups, buf, depth = [], [], 0
    for ch in selector:
        if ch in "[(":
            depth += 1
        elif ch in "])":
            depth = max(0, depth - 1)
        if ch == "," and depth == 0:
            groups.append("".join(buf).strip())
            buf = []
        else:
            buf.append(ch)
    groups.append("".join(buf).strip())
    return [g for g in groups if g]


def _parse_group(group: str) -> list[tuple[str, callable]]:
    """Return [(combinator, matcher), ...] for one selector group."""
    # split on whitespace and '>' but not inside brackets/parens
    tokens: list[str] = []
    buf: list[str] = []
    depth = 0
    for ch in group:
        if ch in "[(":
            depth += 1
        elif ch in "])":
            depth = max(0, depth - 1)
        if depth == 0 and ch.isspace():
            if buf:
                tokens.append("".join(buf))
                buf = []
            tokens.append(" ")
        elif depth == 0 and ch == ">":
            if buf:
                tokens.append("".join(buf))
                buf = []
            tokens.append(">")
        else:
            buf.append(ch)
    if buf:
        tokens.append("".join(buf))

    # collapse runs of spaces, mark combinators
    steps: list[tuple[str, callable]] = []
    combinator = " "
    for token in tokens:
        if token in (" ", ">"):
            combinator = token if token == ">" else " "
            continue
        matcher = _compile_compound(token)
        if matcher:
            steps.append((combinator, matcher))
            combinator = " "
    return steps


def _compile_compound(compound: str):
    match = _COMPOUND.fullmatch(compound)
    if not match:
        return None
    tag = (match.group("tag") or "*").lower()
    parts: list[tuple[str, str, str | None]] = []
    for m in _PART.finditer(match.group("rest") or ""):
        if m.group(1):
            parts.append(("id", m.group(1), None))
        elif m.group(2):
            parts.append(("class", m.group(2), None))
        elif m.group(3) is not None:
            raw = m.group(3).strip()
            for candidate in ("*=", "^=", "$=", "="):
                if candidate in raw:
                    name, value = raw.split(candidate, 1)
                    parts.append(("attr", name.strip().lower(), (candidate, value.strip().strip("'\""))))
                    break
            else:
                parts.append(("attr", raw.lower(), None))
        elif m.group(4):
            parts.append(("pseudo", m.group(4).lower(), m.group(5)))

    def matcher(node: Node) -> bool:
        if tag != "*" and node.tag != tag:
            return False
        for kind, value, extra in parts:
            if kind == "id" and node.id != value:
                return False
            if kind == "class" and value not in node.classes:
                return False
            if kind == "attr":
                if value not in node.attrs:
                    return False
                if extra:
                    op, expected = extra
                    actual = node.attrs.get(value, "")
                    if op == "=" and actual != expected:
                        return False
                    if op == "*=" and expected not in actual:
                        return False
                    if op == "^=" and not actual.startswith(expected):
                        return False
                    if op == "$=" and not actual.endswith(expected):
                        return False
            if kind == "pseudo":
                if value == "first-child":
                    parent = node.parent
                    if not parent or (parent.elements() and parent.elements()[0] is not node):
                        return False
                elif value == "last-child":
                    parent = node.parent
                    if not parent or (parent.elements() and parent.elements()[-1] is not node):
                        return False
                elif value == "nth-child":
                    try:
                        index = int((extra or "1").strip())
                    except ValueError:
                        index = 1
                    parent = node.parent
                    if not parent or len(parent.elements()) < index or parent.elements()[index - 1] is not node:
                        return False
                elif value == "not":
                    if extra and _compile_compound(extra.strip())(node):
                        return False
        return True

    return matcher


def _collect_matches(node: Node, steps: list[tuple[str, callable]], index: int, out: list[Node]) -> None:
    combinator, matcher = steps[index]
    if not matcher(node):
        return
    if index == len(steps) - 1:
        out.append(node)
        return
    next_comb, _ = steps[index + 1]
    if next_comb == ">":
        for child in node.elements():
            _collect_matches(child, steps, index + 1, out)
    else:
        for descendant in node.descendants():
            _collect_matches(descendant, steps, index + 1, out)


class _Builder(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = Node("#document")
        self.stack: list[Node] = [self.root]

    def _close(self, tags: set[str]) -> None:
        while len(self.stack) > 1 and self.stack[-1].tag in tags:
            self.stack.pop()

    def handle_starttag(self, tag: str, attrs) -> None:
        tag = tag.lower()
        if tag in AUTO_CLOSE:
            self._close(AUTO_CLOSE[tag])
        node = Node(tag, attrs, self.stack[-1])
        self.stack[-1].children.append(node)
        if tag not in VOID_TAGS:
            self.stack.append(node)

    def handle_startendtag(self, tag: str, attrs) -> None:
        tag = tag.lower()
        node = Node(tag, attrs, self.stack[-1])
        self.stack[-1].children.append(node)

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                return

    def handle_data(self, data: str) -> None:
        if data:
            self.stack[-1].children.append(data)


def parse(html_text: str) -> Node:
    """Parse an HTML document and return the root node."""
    builder = _Builder()
    try:
        builder.feed(html_text or "")
        builder.close()
    except Exception:
        # HTMLParser is forgiving, but never let a broken page kill the app.
        pass
    return builder.root

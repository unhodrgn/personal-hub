from markdown_it import MarkdownIt
from mdit_py_plugins.front_matter import front_matter_plugin
from mdit_py_plugins.footnote import footnote_plugin
from mdit_py_plugins.tasklists import tasklists_plugin
from pygments import highlight
from pygments.lexers import get_lexer_by_name, guess_lexer
from pygments.formatters import HtmlFormatter
from pygments.util import ClassNotFound


def _highlight(code: str, lang: str, _attrs) -> str:
    try:
        lexer = get_lexer_by_name(lang) if lang else guess_lexer(code)
    except ClassNotFound:
        return ""
    formatter = HtmlFormatter(cssclass="codehilite", nowrap=False)
    return highlight(code, lexer, formatter)


md = (
    MarkdownIt("commonmark", {"html": False, "linkify": True, "typographer": True, "highlight": _highlight})
    .enable("table")
    .enable("strikethrough")
    .use(front_matter_plugin)
    .use(footnote_plugin)
    .use(tasklists_plugin)
)


def render_markdown(text: str) -> str:
    return md.render(text or "")


def make_excerpt(text: str, max_len: int = 240) -> str:
    plain = " ".join((text or "").split())
    if len(plain) <= max_len:
        return plain
    return plain[:max_len].rsplit(" ", 1)[0] + "…"

import re
from html import escape

_HEADING_RE = re.compile(r"^#{1,6}[ \t]*(.+?)[ \t]*#*[ \t]*$", re.MULTILINE)
_BOLD_RE = re.compile(r"\*\*(.+?)\*\*", re.DOTALL)
_BOLD2_RE = re.compile(r"__(.+?)__", re.DOTALL)
_CODE_RE = re.compile(r"`([^`\n]+)`")
_ITALIC_RE = re.compile(r"(?<!\*)\*([^*\n]+?)\*(?!\*)")
_HR_RE = re.compile(r"^\s*(?:[-*_]\s*){3,}$", re.MULTILINE)


def markdown_to_telegram_html(text: str) -> str:
    """Convert markdown report text to Telegram-safe HTML."""
    text = escape(text, quote=False)
    text = _HR_RE.sub("", text)
    text = _HEADING_RE.sub(r"<b>\1</b>", text)
    text = _BOLD_RE.sub(r"<b>\1</b>", text)
    text = _BOLD2_RE.sub(r"<b>\1</b>", text)
    text = _CODE_RE.sub(r"<code>\1</code>", text)
    text = _ITALIC_RE.sub(r"<i>\1</i>", text)
    return text.strip()

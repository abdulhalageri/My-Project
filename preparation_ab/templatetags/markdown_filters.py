
"""Secure Markdown rendering for user and AI-generated content."""

import markdown
import nh3

from django import template
from django.utils.html import escape
from django.utils.safestring import mark_safe


register = template.Library()


# Only explicitly approved HTML elements are permitted.
ALLOWED_TAGS = {
    "p",
    "br",
    "hr",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "strong",
    "b",
    "em",
    "i",
    "blockquote",
    "ul",
    "ol",
    "li",
    "pre",
    "code",
    "table",
    "thead",
    "tbody",
    "tr",
    "th",
    "td",
    "a",
    "del",
    "s",
}


# Restrict HTML attributes to safe, necessary values.
ALLOWED_ATTRIBUTES = {
    "a": {"href", "title"},
    "code": {"class"},
    "ol": {"start"},
}


# Block dangerous URL schemes such as javascript and data.
ALLOWED_URL_SCHEMES = {
    "http",
    "https",
    "mailto",
}


# Remove dangerous elements together with their contents.
CLEAN_CONTENT_TAGS = {
    "script",
    "style",
    "iframe",
    "object",
    "embed",
    "svg",
    "math",
    "template",
}


@register.filter(name="render_markdown")
def render_markdown(value):
    """Convert Markdown into sanitized, safe HTML."""

    if not value:
        return ""

    # Layer 1: Escape raw HTML supplied by users or AI.
    safe_text = escape(str(value))

    # Layer 2: Convert Markdown into HTML.
    rendered_html = markdown.markdown(
        safe_text,
        extensions=[
            "fenced_code",
            "tables",
        ],
        output_format="html5",
    )

    # Layer 3: Sanitize generated HTML using strict allowlists.
    sanitized_html = nh3.clean(
        rendered_html,
        tags=ALLOWED_TAGS,
        attributes=ALLOWED_ATTRIBUTES,
        url_schemes=ALLOWED_URL_SCHEMES,
        clean_content_tags=CLEAN_CONTENT_TAGS,
        strip_comments=True,
        link_rel="noopener noreferrer",
    )

    # Trust only the final sanitized HTML.
    return mark_safe(sanitized_html)

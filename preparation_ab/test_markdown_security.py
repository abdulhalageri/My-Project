
"""Security and formatting tests for Markdown rendering."""

from html.parser import HTMLParser

from django.test import SimpleTestCase
from django.utils.safestring import SafeString

from preparation_ab.templatetags.markdown_filters import render_markdown


class HTMLInspector(HTMLParser):

    def __init__(self, html):
        super().__init__()
        self.elements = []
        self.feed(str(html))

    def handle_starttag(self, tag, attrs):
        self.elements.append((tag, dict(attrs)))

    def get_tags(self):
        return [tag for tag, attrs in self.elements]

    def get_links(self):
        return [
            attrs.get("href")
            for tag, attrs in self.elements
            if tag == "a"
        ]


class MarkdownSecurityTests(SimpleTestCase):

    def test_empty_input(self):
        self.assertEqual(render_markdown(""), "")

    def test_none_input(self):
        self.assertEqual(render_markdown(None), "")

    def test_output_is_safe_string(self):
        self.assertIsInstance(
            render_markdown("Hello"),
            SafeString,
        )

    def test_bold_formatting(self):
        html = render_markdown("**PlacementHub**")
        self.assertIn("<strong>PlacementHub</strong>", html)

    def test_italic_formatting(self):
        html = render_markdown("*Practice*")
        self.assertIn("<em>Practice</em>", html)

    def test_heading_formatting(self):
        html = render_markdown("## Coding Practice")
        self.assertIn("<h2>Coding Practice</h2>", html)

    def test_list_formatting(self):
        html = render_markdown("- Python\n- Java")
        tags = HTMLInspector(html).get_tags()

        self.assertIn("ul", tags)
        self.assertEqual(tags.count("li"), 2)

    def test_fenced_code_block(self):
        html = render_markdown(
            "```python\nprint('Hello')\n```"
        )
        tags = HTMLInspector(html).get_tags()

        self.assertIn("pre", tags)
        self.assertIn("code", tags)

    def test_table_formatting(self):
        html = render_markdown(
            "| Language | Score |\n"
            "| --- | --- |\n"
            "| Python | 100 |"
        )
        tags = HTMLInspector(html).get_tags()

        self.assertIn("table", tags)
        self.assertIn("th", tags)
        self.assertIn("td", tags)

    def test_safe_https_link_preserved(self):
        html = render_markdown(
            "[Example](https://example.com)"
        )
        self.assertIn(
            "https://example.com",
            HTMLInspector(html).get_links(),
        )

    def test_safe_http_link_preserved(self):
        html = render_markdown(
            "[Example](http://example.com)"
        )
        self.assertIn(
            "http://example.com",
            HTMLInspector(html).get_links(),
        )

    def test_javascript_url_blocked(self):
        html = render_markdown(
            "[Click](javascript:alert(1))"
        )
        self.assertNotIn(
            "javascript:alert(1)",
            HTMLInspector(html).get_links(),
        )
        self.assertEqual(
            HTMLInspector(html).get_links(),
            [None],
        )

    def test_mixed_case_javascript_blocked(self):
        html = render_markdown(
            "[Click](JaVaScRiPt:alert(1))"
        )
        self.assertEqual(
            HTMLInspector(html).get_links(),
            [None],
        )

    def test_data_url_blocked(self):
        html = render_markdown(
            "[Click](data:text/html;base64,SGVsbG8=)"
        )
        self.assertEqual(
            HTMLInspector(html).get_links(),
            [None],
        )

    def test_vbscript_url_blocked(self):
        html = render_markdown(
            "[Click](vbscript:msgbox(1))"
        )
        self.assertEqual(
            HTMLInspector(html).get_links(),
            [None],
        )

    def test_raw_script_blocked(self):
        html = render_markdown(
            "<script>alert(1)</script>"
        )
        self.assertNotIn(
            "script",
            HTMLInspector(html).get_tags(),
        )

    def test_raw_iframe_blocked(self):
        html = render_markdown(
            '<iframe src="https://example.com"></iframe>'
        )
        self.assertNotIn(
            "iframe",
            HTMLInspector(html).get_tags(),
        )

    def test_raw_svg_blocked(self):
        html = render_markdown(
            '<svg onload="alert(1)"></svg>'
        )
        self.assertNotIn(
            "svg",
            HTMLInspector(html).get_tags(),
        )

    def test_event_handler_attributes_blocked(self):
        html = render_markdown(
            '<img src="x" onerror="alert(1)">'
            '<p onclick="alert(1)">Hello</p>'
        )

        for tag, attrs in HTMLInspector(html).elements:
            for attribute in attrs:
                self.assertFalse(
                    attribute.lower().startswith("on")
                )

    def test_markdown_image_blocked(self):
        html = render_markdown(
            "![Image](https://example.com/image.png)"
        )
        self.assertNotIn(
            "img",
            HTMLInspector(html).get_tags(),
        )

    def test_inline_style_blocked(self):
        html = render_markdown(
            '<p style="color:red">Hello</p>'
        )

        for tag, attrs in HTMLInspector(html).elements:
            self.assertNotIn("style", attrs)

    def test_link_security_attributes(self):
        html = render_markdown(
            "[Example](https://example.com)"
        )

        links = [
            attrs
            for tag, attrs in HTMLInspector(html).elements
            if tag == "a"
        ]

        self.assertEqual(len(links), 1)

        rel = links[0].get("rel", "").split()

        self.assertIn("noopener", rel)
        self.assertIn("noreferrer", rel)

    def test_code_does_not_execute_html(self):
        html = render_markdown(
            "```html\n<script>alert(1)</script>\n```"
        )

        tags = HTMLInspector(html).get_tags()

        self.assertIn("code", tags)
        self.assertNotIn("script", tags)

html_text = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>Sample Image Display</title>
</head>
<body>

    <h1>Image 1</h1>
    <p>Public Domain icon from Wikimedia Commons (should display correctly):</p>
    <img src="https://pub-99019d5e65d44129a12bd0448a6b6e64.r2.dev/image/example-1.png" alt="PD icon">

    <h1>Image 2</h1>
    <p>Pixel red stop sign (should display correctly):</p>
    <img src="https://pub-99019d5e65d44129a12bd0448a6b6e64.r2.dev/image/example-3.jpeg" alt="Pixel Stop Sign">

    <h1>Image 3</h1>
    <p>Broken image (connection will likely be refused):</p>
    <img src="http://badlocalwebsite.net.crap.bad/not_an_image.txt" alt="Broken image (connection refused)">

    <h1>Image 4</h1>
    <p>Link to a Wikimedia Commons page that likely returns 404 (not an image URL):</p>
    <img src="relative/path/file-that-definitely-does-not-exist.jpg" alt="Broken image (404)">

</body>
</html>

"""
md_output_basic = '''
Sample Image Display


Image 1
=======

Public Domain icon from Wikimedia Commons (should display correctly):

![PD icon](0_image_0.png)

Image 2
=======

Pixel red stop sign (should display correctly):

![Pixel Stop Sign](0_image_1.png)

Image 3
=======

Broken image (connection will likely be refused):

![Broken image (connection refused)](http://badlocalwebsite.net.crap.bad/not_an_image.txt)

Image 4
=======

Link to a Wikimedia Commons page that likely returns 404 (not an image URL):

![Broken image (404)](https://pub-99019d5e65d44129a12bd0448a6b6e64.r2.dev/image/relative/path/file-that-definitely-does-not-exist.jpg)
'''
md_output_article = '''
Image 1
=======

Public Domain icon from Wikimedia Commons (should display correctly):

![PD icon](0_image_0.png)

Image 2
=======

Pixel red stop sign (should display correctly):

![Pixel Stop Sign](0_image_1.png)

Image 3
=======

Broken image (connection will likely be refused):

![Broken image (connection refused)](http://badlocalwebsite.net.crap.bad/not_an_image.txt)

Image 4
=======

Link to a Wikimedia Commons page that likely returns 404 (not an image URL):

![Broken image (404)](https://pub-99019d5e65d44129a12bd0448a6b6e64.r2.dev/image/relative/path/file-that-definitely-does-not-exist.jpg)
'''


from pathlib import Path
from typing import Type
import pytest
from unittest.mock import patch
from file2txt.parsers.html_file_parser import HtmlArticleFileParser, HtmlFileParser


@pytest.mark.parametrize(
    "parser_cls,expected_output",
    [
        (HtmlFileParser, md_output_basic),
        (HtmlArticleFileParser, md_output_article),
    ],
)
def test_extract_text(tmp_path, parser_cls: Type[HtmlArticleFileParser], expected_output):
    path = tmp_path/"html-sample.html"
    path.write_text(html_text)
    parser = parser_cls(path, "html", False, True)
    parser.processed_image_base_url = "https://pub-99019d5e65d44129a12bd0448a6b6e64.r2.dev/image/"
    out = parser.extract_text()
    assert out == [expected_output.strip()]


def test_escaped_text_cannot_become_markdown_markup(tmp_path):
    from bs4 import BeautifulSoup
    from mistune import create_markdown

    path = tmp_path / "literal-text.html"
    path.write_text(
        "<h1>Example</h1>"
        "<p>Names: &lt;example-name&gt; and &lt;/example-name&gt;.</p>"
        "<p>Compare 1 &lt; 2. Read &lt;sample@example.test&gt; literally.</p>"
        r"<p>Keep the original slashes: \&lt;example-name&gt; and \&lt;example-name&gt;.</p>"
        "<p><strong>Bold</strong> and <em>emphasis</em>.</p>"
        "<p><code>&lt;sample&gt;</code> and "
        '<a href="https://example.test">https://example.test</a>.</p>'
        "<pre>&lt;preformatted&gt;</pre>",
        encoding="utf-8",
    )
    markdown, = HtmlFileParser(path, "html", False, None).extract_text()
    html = create_markdown(escape=False)(markdown)
    rendered = BeautifulSoup(html, "html.parser")
    paragraphs = rendered.find_all("p")
    assert paragraphs[0].get_text() == "Names: <example-name> and </example-name>."
    assert paragraphs[1].get_text() == "Compare 1 < 2. Read <sample@example.test> literally."
    assert not paragraphs[1].find("a")
    assert rendered.h1.get_text() == "Example"
    assert paragraphs[2].get_text() == r"Keep the original slashes: \<example-name> and \<example-name>."
    assert paragraphs[3].strong.get_text() == "Bold"
    assert paragraphs[3].em.get_text() == "emphasis"
    assert paragraphs[4].code.get_text() == "<sample>"
    assert paragraphs[4].a["href"] == "https://example.test"
    assert rendered.pre.get_text(strip=True) == "<preformatted>"


def test_literal_text_does_not_change_image_resolution(tmp_path):
    path = tmp_path / "literal-with-images.html"
    path.write_text(
        "<p>Image &lt;label&gt;</p>"
        '<img data-src="/saved.png" alt="Saved">'
        '<img src="/unavailable.png" alt="Unavailable">',
        encoding="utf-8",
    )
    parser = HtmlFileParser(path, "html", False, None, base_url="https://example.test/")
    parser.processed_image_base_url = None
    with patch(
        "file2txt.parsers.html_file_parser.ImageProcessor._image_from_uri",
        side_effect=[object(), OSError("unavailable")],
    ) as load_image:
        markdown, = parser.extract_text()

    assert r"Image \<label>" in markdown
    assert "![Saved](0_image_0.png)" in markdown
    assert "![Unavailable](https://example.test/unavailable.png)" in markdown
    assert [c.args[0] for c in load_image.call_args_list] == [
        "https://example.test/saved.png",
        "https://example.test/unavailable.png",
    ]
    assert list(parser.images) == ["0_image_0.png"]


@pytest.mark.parametrize("line_break", ["\n\n", "\r\n\t\r\n", "\r"])
def test_multiline_link_title_preserves_clickable_destination(tmp_path, line_break):
    from bs4 import BeautifulSoup
    from mistune import create_markdown

    path = tmp_path / "links.html"
    path.write_text(
        '<p>Read <a href="/archive?view=full&amp;mode=text" '
        f'title="Original URL   {line_break}   Click to follow">'
        '<em>the guidelines</em></a> before continuing. '
        '<a href="#related" title="Unchanged  spacing">Related</a> '
        '<a href="#contact">Contact</a>.</p>',
        encoding="utf-8",
    )
    parser = HtmlFileParser(path, "html", False, None, base_url="https://example.test/post")
    markdown, = parser.extract_text()
    rendered = BeautifulSoup(create_markdown(escape=False)(markdown), "html.parser")
    guidelines, related, contact = rendered.find_all("a")

    assert guidelines["href"] == "https://example.test/archive?view=full&mode=text"
    assert guidelines["title"] == "Original URL Click to follow"
    assert guidelines.em.get_text() == "the guidelines"
    assert related["href"] == "https://example.test/post#related"
    assert related["title"] == "Unchanged  spacing"
    assert contact["href"] == "https://example.test/post#contact"
    assert "title" not in contact.attrs
    assert "before continuing." in rendered.get_text()

def test_structured_html_layout_is_opt_in(tmp_path):
    from bs4 import BeautifulSoup
    from mistune import create_markdown
    from file2txt import convert_file

    path = tmp_path / "heading-boundaries.html"
    path.write_text(
        '<p>Before the first heading.</p><h2>First heading</h2>'
        '<p><a href="https://example.test/details">Read the details</a>.</p>'
        '<h2>Second heading</h2><p>Closing article text.</p>',
        encoding="utf-8",
    )
    legacy = convert_file("html", path, None, process_raw_image_urls=False, defang=False)
    scoped = convert_file("html_structured", path, None, process_raw_image_urls=False, defang=False)

    assert "First heading\n-------------" in legacy
    assert "[comment]: <> (===START_PAGE 1===)\nBefore" in legacy
    assert "[comment]: <> (===END_PAGE 1===)\n----------------" in legacy
    assert scoped.startswith("[comment]: <> (===START_PAGE 1===)\n\n")
    rendered = BeautifulSoup(create_markdown(escape=False)(scoped), "html.parser")
    assert [h.get_text(strip=True) for h in rendered.select("h1,h2,h3")] == ["First heading", "Second heading"]
    assert "Before the first heading." in [p.get_text(strip=True) for p in rendered.find_all("p")]
    assert rendered.a["href"] == "https://example.test/details"
    assert len(rendered.find_all("hr")) == 1

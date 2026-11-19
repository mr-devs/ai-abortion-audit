"""
Unit tests for toolkit.page_templates: filling a page template with its shared
files and its data.

The templates are small files written to a temporary directory.

Run with: uv run pytest code/tests
"""

import pytest

from toolkit.page_templates import render_template


def write_templates(tmp_path, page):
    """Write a page template and the two files it may inline."""
    (tmp_path / "shared").mkdir()
    (tmp_path / "shared" / "style.css").write_text("body { margin: 0; }")
    (tmp_path / "shared" / "code.js").write_text('var s = "</script>";')
    (tmp_path / "page.html").write_text(page)


def test_inlines_files_and_data(tmp_path):
    write_templates(
        tmp_path,
        "<!-- @inline shared/style.css -->\n<!-- @data -->\n"
        "<!-- @inline shared/code.js -->",
    )
    html = render_template(tmp_path, "page.html", {"n": 1, "name": "café"})
    assert "<style>\nbody { margin: 0; }\n</style>" in html
    assert '<script>window.PAGE_DATA = {"n":1,"name":"café"};</script>' in html
    assert "@inline" not in html and "@data" not in html


def test_closing_script_tags_are_escaped(tmp_path):
    write_templates(tmp_path, "<!-- @data -->\n<!-- @inline shared/code.js -->")
    html = render_template(tmp_path, "page.html", {"text": "</script>"})
    # Only the two script elements' own closing tags remain.
    assert html.count("</script>") == 2
    assert html.count("<\\/script>") == 2


def test_missing_data_marker_raises(tmp_path):
    write_templates(tmp_path, "<p>No marker</p>")
    with pytest.raises(ValueError, match="no data marker"):
        render_template(tmp_path, "page.html", {})


def test_nan_raises(tmp_path):
    write_templates(tmp_path, "<!-- @data -->")
    with pytest.raises(ValueError):
        render_template(tmp_path, "page.html", {"x": float("nan")})

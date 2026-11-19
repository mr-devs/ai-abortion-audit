"""
Fills the HTML templates of the self-contained interactive pages: inlines the
shared style and script files a template names, and embeds the page's data.
"""

import json
import re
from pathlib import Path

#: A template names a file to inline with `<!-- @inline path -->` (the path is
#: relative to the templates directory).
INLINE_PATTERN = re.compile(r"<!-- @inline (\S+) -->")

#: A template marks where its data goes with this comment.
DATA_MARKER = "<!-- @data -->"


def render_template(templates_dir, template, data):
    """
    Fill a page template: inline its shared files and its data.

    A `.css` file becomes a `<style>` block and any other file a `<script>`
    block. The data is embedded as `window.PAGE_DATA`, so the finished page
    opens without a server or an internet connection.

    Parameters
    ----------
    templates_dir : str or pathlib.Path
        The directory that holds the templates and the files they inline.
    template : str
        Path of the template, relative to `templates_dir`.
    data : dict
        The page's data. It must be JSON-serializable and hold no NaN.

    Returns
    -------
    str
        The finished HTML.

    Raises
    ------
    ValueError
        If the template has no data marker, or the data holds a NaN.
    """
    templates_dir = Path(templates_dir)
    html = (templates_dir / template).read_text(encoding="utf-8")

    def inline(match):
        path = templates_dir / match.group(1)
        body = path.read_text(encoding="utf-8")
        if path.suffix == ".css":
            return f"<style>\n{body}\n</style>"
        return "<script>\n" + body.replace("</script", "<\\/script") + "\n</script>"

    html = INLINE_PATTERN.sub(inline, html)
    payload = json.dumps(
        data, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    )
    # "</" inside the JSON would end the script element early.
    payload = payload.replace("</", "<\\/")
    if DATA_MARKER not in html:
        raise ValueError(f"{template} has no data marker")
    return html.replace(DATA_MARKER, f"<script>window.PAGE_DATA = {payload};</script>")

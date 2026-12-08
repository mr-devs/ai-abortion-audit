# Templates

This directory contains the page templates and the vendored JavaScript libraries they inline, so built pages work offline.
The pilot-4cities templates and their build script are archived in [`../archive-pilot-4cities/`](../archive-pilot-4cities/).

## Contents

- [`pilot-scenarios/`](pilot-scenarios/): The template of the pilot-scenarios explorer, with its styles and helpers.
- [`city-sample/`](city-sample/): The template of the city-sample explorer; it reuses the pilot-scenarios styles and helpers.
- [`matched-sample/`](matched-sample/): The template of the matched-sample explorer; it reuses the pilot-scenarios styles and helpers.
- [`vendor/`](vendor/): Pinned, minified copies of the JavaScript libraries the pages inline, so the built pages work offline.

## Other instructions

A template marks where a shared file goes with `<!-- @inline path -->` (relative to this directory; a `.css` file becomes a `<style>` block and a `.js` file a `<script>` block) and where the page's data goes with `<!-- @data -->`; `toolkit.page_templates.render_template` fills both.

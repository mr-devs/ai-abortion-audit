# Templates

This directory contains the vendored JavaScript libraries that page templates inline, so built pages work offline.
The pilot-4cities templates and their build script are archived in [`../archive-pilot-4cities/`](../archive-pilot-4cities/).

## Contents

- [`vendor/`](vendor/): Pinned, minified copies of the JavaScript libraries the pages inline, so the built pages work offline.

## Other instructions

A template marks where a shared file goes with `<!-- @inline path -->` (relative to this directory; a `.css` file becomes a `<style>` block and a `.js` file a `<script>` block) and where the page's data goes with `<!-- @data -->`.

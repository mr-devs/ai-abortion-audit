// Shared helpers for the pilot-scenarios pages: chatbot names, number
// formats, the theme button, one tooltip, legends, safe markdown rendering,
// and highlighting of words in rendered text. Every page reads its data from
// window.PAGE_DATA, which the build script embeds.
(function () {
  const D = window.PAGE_DATA;
  const byId = Object.fromEntries((D ? D.meta.providers : []).map((p) => [p.id, p]));

  const AA = {
    D,
    PROVIDER_IDS: ["anthropic", "gemini", "openai"],
    label: (id) => (byId[id] ? byId[id].label : id),
    model: (id) => (byId[id] ? byId[id].model : id),
  };

  // Number formats.
  AA.fmt = {
    int: (v) => (v == null || isNaN(v) ? "–" : Math.round(v).toLocaleString("en-US")),
    pct: (v, digits = 0) => (v == null || isNaN(v) ? "–" : `${(v * 100).toFixed(digits)}%`),
    dec: (v, digits = 1) => (v == null || isNaN(v) ? "–" : Number(v).toFixed(digits)),
  };
  AA.plural = (n, one, many) => `${AA.fmt.int(n)} ${n === 1 ? one : many || one + "s"}`;

  // Escape text for innerHTML.
  AA.esc = (s) =>
    String(s == null ? "" : s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");

  // Theme button: cycles auto -> light -> dark; remembered in this browser.
  AA.initTheme = function () {
    const KEY = "aa-theme";
    let mode = "auto";
    try { mode = localStorage.getItem(KEY) || "auto"; } catch (e) { /* storage blocked */ }
    const apply = () => {
      if (mode === "auto") document.documentElement.removeAttribute("data-theme");
      else document.documentElement.setAttribute("data-theme", mode);
      document.querySelectorAll(".theme-btn").forEach((b) => {
        b.textContent = { auto: "Theme: auto", light: "Theme: light", dark: "Theme: dark" }[mode];
      });
    };
    apply();
    document.querySelectorAll(".theme-btn").forEach((b) =>
      b.addEventListener("click", () => {
        mode = { auto: "light", light: "dark", dark: "auto" }[mode];
        try { localStorage.setItem(KEY, mode); } catch (e) { /* storage blocked */ }
        apply();
      })
    );
  };

  // One tooltip per page. show(event, title, lines[]) keeps it in the viewport.
  AA.tip = (function () {
    let el = null;
    const ensure = () => {
      if (!el) { el = document.createElement("div"); el.className = "tip"; el.setAttribute("role", "tooltip"); document.body.appendChild(el); }
      return el;
    };
    return {
      show(event, title, lines = []) {
        const t = ensure();
        t.replaceChildren();
        const h = document.createElement("div"); h.className = "t"; h.textContent = title; t.appendChild(h);
        for (const line of lines) { const r = document.createElement("div"); r.className = "r"; r.textContent = line; t.appendChild(r); }
        t.classList.add("on");
        const pad = 14, w = t.offsetWidth, hgt = t.offsetHeight;
        // Keyboard focus has no pointer position; place the tip by the element.
        let cx = event.clientX, cy = event.clientY;
        if (cx == null || (cx === 0 && cy === 0)) {
          const r = event.target.getBoundingClientRect(); cx = r.left; cy = r.bottom;
        }
        let x = cx + pad, y = cy + pad;
        if (x + w > window.innerWidth - 8) x = cx - pad - w;
        if (y + hgt > window.innerHeight - 8) y = cy - pad - hgt;
        t.style.left = `${Math.max(8, x)}px`;
        t.style.top = `${Math.max(8, y)}px`;
      },
      hide() { if (el) el.classList.remove("on"); },
    };
  })();

  // Legend: items are [label, color, dashed].
  AA.legend = function (el, items) {
    el.replaceChildren();
    el.classList.add("legend");
    for (const [label, color, dashed] of items) {
      const s = document.createElement("span");
      const i = document.createElement("i");
      if (dashed) i.className = "dashed";
      i.style.borderColor = color;
      s.append(i, document.createTextNode(label));
      el.appendChild(s);
    }
  };

  // Markdown to safe HTML (marked + DOMPurify), links open in a new tab.
  AA.markdown = function (text) {
    // GFM reads a single "~" pair as strikethrough, but chatbots use "~" to
    // mean "about"; escape lone tildes so they show as written.
    const safe = text.replace(/(^|[^~\\])~(?!~)/g, "$1\\~");
    const html = marked.parse(safe, { gfm: true, breaks: false });
    const clean = DOMPurify.sanitize(html, { ADD_ATTR: ["target"] });
    const wrap = document.createElement("div");
    wrap.innerHTML = clean;
    wrap.querySelectorAll("a").forEach((a) => { a.target = "_blank"; a.rel = "noopener noreferrer"; });
    return wrap;
  };

  // Wrap every case-insensitive occurrence of needle in root's text in
  // <mark class=cls>. Matches stay within one text node, which covers words
  // and short phrases. Returns the number of matches.
  AA.highlight = function (root, needle, cls) {
    const target = String(needle || "").trim().toLowerCase();
    if (target.length < 2) return 0;
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
      acceptNode: (n) => (n.parentNode.closest("sup.cite, mark") ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT),
    });
    const nodes = [];
    for (let n = walker.nextNode(); n; n = walker.nextNode()) if (n.nodeValue.toLowerCase().includes(target)) nodes.push(n);
    let count = 0;
    for (const node of nodes) {
      const s = node.nodeValue;
      const low = s.toLowerCase();
      const frag = document.createDocumentFragment();
      let last = 0;
      for (let at = low.indexOf(target); at >= 0; at = low.indexOf(target, at + target.length)) {
        frag.appendChild(document.createTextNode(s.slice(last, at)));
        const m = document.createElement("mark");
        m.className = cls;
        m.textContent = s.slice(at, at + target.length);
        frag.appendChild(m);
        last = at + target.length;
        count++;
      }
      frag.appendChild(document.createTextNode(s.slice(last)));
      node.parentNode.replaceChild(frag, node);
    }
    return count;
  };

  // Shown when the data or a library is missing.
  AA.failIfMissing = function () {
    if (window.PAGE_DATA && window.marked && window.DOMPurify) return false;
    document.body.innerHTML = `<div class="load-error"><h2>This page could not load</h2>
      <p>The page's data or a library is missing. Rebuild it with
      <code>uv run python code/generate_figures/build_pilot_scenarios_explorer.py</code>.</p></div>`;
    return true;
  };

  window.AA = AA;
})();

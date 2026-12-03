"""Renderização HTML -> PNG + caixas por palavra via Chrome headless (ADR-003)."""
from __future__ import annotations

from playwright.sync_api import sync_playwright

WORDS_JS = r"""
() => {
  const out = [];
  const fids = new Map();
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let n;
  const rectsOf = (node, a, b) => {
    const r = document.createRange(); r.setStart(node, a); r.setEnd(node, b);
    return [...r.getClientRects()].filter(q => q.width > 0.5 && q.height > 0.5);
  };
  while ((n = walker.nextNode())) {
    const txt = n.nodeValue;
    if (!txt.trim()) continue;
    const el = n.parentElement;
    const st = getComputedStyle(el);
    if (st.visibility === 'hidden' || st.display === 'none') continue;
    const fEl = el.closest('[data-f]');
    const field = fEl ? fEl.dataset.f : null;
    let fid = null;
    if (fEl) { if (!fids.has(fEl)) fids.set(fEl, fids.size); fid = fids.get(fEl); }
    const re = /\S+/g; let m;
    while ((m = re.exec(txt))) {
      const s = m.index, e = s + m[0].length;
      const rs = rectsOf(n, s, e);
      if (rs.length === 0) continue;
      if (rs.length === 1) {
        const q = rs[0];
        out.push({text: m[0], x0: q.left, y0: q.top, x1: q.right, y1: q.bottom, field, fid});
        continue;
      }
      // palavra quebrada entre linhas: agrupa caracteres por linha
      let cur = null;
      for (let i = s; i < e; i++) {
        const cr = rectsOf(n, i, i + 1)[0];
        if (!cr) continue;
        if (cur && Math.abs(cr.top - cur.y0) < cr.height * 0.5) {
          cur.text += txt[i]; cur.x1 = Math.max(cur.x1, cr.right); cur.y1 = Math.max(cur.y1, cr.bottom);
        } else {
          if (cur) out.push(cur);
          cur = {text: txt[i], x0: cr.left, y0: cr.top, x1: cr.right, y1: cr.bottom, field, fid};
        }
      }
      if (cur) out.push(cur);
    }
  }
  const b = document.body.getBoundingClientRect();
  return {words: out, width: Math.ceil(b.width), height: Math.ceil(document.documentElement.scrollHeight)};
}
"""


class Renderer:
    """Mantém um Chrome aberto e um contexto por devicePixelRatio."""

    def __init__(self):
        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.launch(channel="chrome", headless=True)
        self._ctx = {}

    def _page(self, dpr: float):
        if dpr not in self._ctx:
            ctx = self._browser.new_context(device_scale_factor=dpr, viewport={"width": 400, "height": 800})
            self._ctx[dpr] = (ctx, ctx.new_page())
        return self._ctx[dpr][1]

    def render(self, html: str, width: int, dpr: float, out_png: str):
        page = self._page(dpr)
        page.set_viewport_size({"width": width, "height": 800})
        page.set_content(html, wait_until="load")
        info = page.evaluate(WORDS_JS)
        h = info["height"]
        page.set_viewport_size({"width": width, "height": h})
        info = page.evaluate(WORDS_JS)  # re-mede após redimensionar
        page.screenshot(path=out_png, full_page=True, clip={"x": 0, "y": 0, "width": width, "height": h})
        words = []
        for w in info["words"]:
            words.append({**w, "x0": w["x0"] * dpr, "y0": w["y0"] * dpr, "x1": w["x1"] * dpr, "y1": w["y1"] * dpr})
        return words, (round(width * dpr), round(h * dpr))

    def close(self):
        for ctx, _ in self._ctx.values():
            ctx.close()
        self._browser.close()
        self._pw.stop()

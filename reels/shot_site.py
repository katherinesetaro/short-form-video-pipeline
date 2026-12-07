"""Screenshot the REAL live site as a phone view with every price removed. Needs: pip install playwright; playwright install chrome.
usage: shot_site.py <url> <out.png> <out_text.txt>"""
import re, sys
from playwright.sync_api import sync_playwright
url, out, out_txt = sys.argv[1:4]
JS = """() => {
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let n; while ((n = w.nextNode())) n.nodeValue = n.nodeValue.replace(/\s*[·|-]?\s*\$\s?\d[\d,.]*/g, '');
  document.querySelectorAll('[class*=cookie],[id*=cookie]').forEach(e => e.remove());
}"""
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome")
    pg = b.new_context(viewport={"width": 430, "height": 900}, device_scale_factor=2.5, is_mobile=True).new_page()
    pg.goto(url, wait_until="networkidle")
    pg.wait_for_timeout(1500)
    pg.evaluate(JS)
    pg.wait_for_timeout(500)
    pg.screenshot(path=out)
    txt = pg.evaluate("() => document.body.innerText")
    txt = re.sub(r"\s*[·|-]?\s*\$\s?\d[\d,.]*", "", txt)
    open(out_txt, "w", encoding="utf-8").write(re.sub(r"\s+", " ", txt))
    b.close()

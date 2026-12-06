# -*- coding: utf-8 -*-
"""抓 1 页 AWS 文档，落盘并打印结构探查结果（供定抽取规则用）。"""
import sys, os, ssl, json, io, re, urllib.request
from urllib.parse import urljoin, urlparse

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "raw")
os.makedirs(OUT, exist_ok=True)
CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,*/*"})
    with urllib.request.urlopen(req, context=CTX, timeout=40) as r:
        return r.status, r.geturl(), r.read()


def main(url):
    st, final, body = fetch(url)
    html = body.decode("utf-8", "replace")
    name = re.sub(r"[^0-9A-Za-z]+", "_", urlparse(url).path)[-90:] or "index"
    p = os.path.join(OUT, "probe_" + name + ".html")
    with io.open(p, "w", encoding="utf-8") as f:
        f.write(html)
    print("status=%s final=%s bytes=%s -> %s" % (st, final, len(body), p))
    from lxml import html as LH
    doc = LH.fromstring(body)
    classes = {}
    for el in doc.iter("section", "div", "article", "main"):
        c = el.get("class")
        if c:
            classes[c] = classes.get(c, 0) + 1
    print("\n-- container classes (count) --")
    for c, n in sorted(classes.items(), key=lambda x: -x[1])[:40]:
        print("  %-60s %d" % (c, n))
    print("\n-- h1/h2/h3 sample --")
    for tag in ("h1", "h2", "h3"):
        for el in doc.iter(tag):
            t = " ".join(el.text_content().split())
            if t:
                print("  <%s> %s" % (tag, t[:80]))
    print("\n-- code blocks --")
    for i, el in enumerate(doc.iter("pre")):
        t = el.text_content()
        print("  pre[%d] lang=%s len=%d first=%r" % (i, el.get("class"), len(t), t[:70].replace("\n", " ")))
        if i > 6:
            break
    print("\n-- sample <a href> in nav --")
    n = 0
    for el in doc.iter("a"):
        h = el.get("href") or ""
        if h and not h.startswith("#") and "doclet" not in h:
            print("  %s -> %s" % (" ".join(el.text_content().split())[:40], h[:110]))
            n += 1
            if n > 25:
                break


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "https://docs.awspaas.com/help/reference_guide/README.html")

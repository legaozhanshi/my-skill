# -*- coding: utf-8 -*-
"""
抓 AWS PaaS Java SDK JavaDoc（老式 frameset 站），只保留流程/BPM 开发要用的包。
产出: corpus/javadoc.jsonl
  每行 = 一个类: {cls, pkg, url, extends, desc, methods:[{sig, desc}], fields:[...]}
用途: 官方文档只讲“怎么用”，签名精确性靠 javadoc。检索命中类名后可直接看签名。
"""
import io, json, os, re, ssl, time, urllib.request, urllib.error
import html as HTML

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "raw", "javadoc")
OUT = os.path.join(ROOT, "corpus")
BASE = "https://docs.awspaas.com/api/aws-api-javadoc/"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
CTX = ssl.create_default_context(); CTX.check_hostname = False; CTX.verify_mode = ssl.CERT_NONE

# 只抓这些包：流程引擎 + SDK + 常用基础
PKG_PREFIX = (
    "com/actionsoft/sdk/local/api",
    "com/actionsoft/sdk/local/",
    "com/actionsoft/bpms/bpmn/",
    "com/actionsoft/bpms/commons/mvc",
    "com/actionsoft/bpms/commons/org",
    "com/actionsoft/bpms/commons/db",
    "com/actionsoft/bpms/commons/bo",
    "com/actionsoft/bpms/util",
    "com/actionsoft/bpms/server",
    "com/actionsoft/bpms/expression",
    "com/actionsoft/exception",
    "com/actionsoft/apps/resource",
    "com/actionsoft/apps/bo",
)


def fetch(url, cache=None, tries=3):
    if cache and os.path.exists(cache) and os.path.getsize(cache) > 500:
        with io.open(cache, "rb") as f:
            return f.read()
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, context=CTX, timeout=45) as r:
                b = r.read()
            if cache:
                os.makedirs(os.path.dirname(cache), exist_ok=True)
                with io.open(cache, "wb") as f:
                    f.write(b)
            return b
        except urllib.error.HTTPError as e:
            if e.code in (404, 403):
                return b""
        except Exception:
            pass
        time.sleep(0.7 * (i + 1))
    return b""


def all_classes():
    """该 javadoc 站是精简版（约 92 类），两个索引都读一遍合并。"""
    out, seen = [], set()
    for fn in ("allclasses-frame.html", "allclasses-noframe.html"):
        b = fetch(BASE + fn, os.path.join(RAW, fn))
        if not b:
            continue
        h = b.decode("utf-8", "replace")
        for m in re.finditer(r'<a[^>]+href="([^"]+\.html)"[^>]*>([^<]+)</a>', h):
            href, name = m.group(1), m.group(2).strip()
            if href.startswith("http") or "package-summary" in href or "class-use" in href:
                continue
            if href in seen:
                continue
            seen.add(href)
            out.append((href, name))
    return out


def parse_class(href, name):
    url = BASE + href
    cache = os.path.join(RAW, href.replace("/", os.sep))
    b = fetch(url, cache)
    if not b:
        return None
    h = b.decode("utf-8", "replace")
    pkg = href.rsplit("/", 1)[0].replace("/", ".")
    # 说明
    desc = ""
    m = re.search(r'<div class="block">(.*?)</div>', h, re.S)
    if m:
        desc = re.sub(r"\s+", " ", HTML.unescape(re.sub(r"<[^>]+>", " ", m.group(1)))).strip()[:900]
    # 继承
    ext = ""
    m = re.search(r"<dt><pre>(?:public |protected |abstract |final )*(?:class|interface|enum)\s+\S+?(?:\s+extends\s+([\w.<>, ]+))?(?:\s+implements\s+([\w.<>, ]+))?</pre>", h)
    if m:
        ext = " / ".join(x for x in m.groups() if x)
    # 方法：老 javadoc 用 <pre>签名</pre> 紧跟 <div class="block">
    methods = []
    for mm in re.finditer(r'<h4>([^<]+)</h4>\s*<pre>(.*?)</pre>\s*(?:<div class="block">(.*?)</div>)?', h, re.S):
        anchor, sig, mdesc = mm.group(1), mm.group(2), mm.group(3) or ""
        sig = re.sub(r"\s+", " ", HTML.unescape(re.sub(r"<[^>]+>", "", sig))).strip()
        mdesc = re.sub(r"\s+", " ", HTML.unescape(re.sub(r"<[^>]+>", " ", mdesc))).strip()[:400]
        if sig:
            methods.append(dict(sig=sig, desc=mdesc, anchor=anchor))
    # 字段
    fields = []
    for mm in re.finditer(r'<h4>([^<]+)</h4>\s*<pre>((?:public|protected|static|final|volatile|\s)*[\w.<>\[\]]+ +[\w.]+)\s*</pre>', h):
        fields.append(dict(sig=re.sub(r"\s+", " ", mm.group(2)).strip(), name=mm.group(1)))
    return dict(cls=name, pkg=pkg, url=url, extends=ext, desc=desc,
                methods=methods, fields=fields,
                n_methods=len(methods))


def main():
    os.makedirs(OUT, exist_ok=True)
    cls = all_classes()
    print("allclasses: %d" % len(cls))
    keep = list(cls)
    print("in whitelist: %d" % len(keep))
    rows, bad = [], 0
    for i, (href, name) in enumerate(keep, 1):
        c = parse_class(href, name)
        if not c:
            bad += 1
            continue
        rows.append(c)
        if i % 40 == 0:
            print("  %d/%d  %s" % (i, len(keep), c["cls"]))
        time.sleep(0.05)
    with io.open(os.path.join(OUT, "javadoc.jsonl"), "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print("javadoc classes=%d bad=%d" % (len(rows), bad))
    tot = sum(r["n_methods"] for r in rows)
    print("methods total=%d" % tot)


if __name__ == "__main__":
    main()

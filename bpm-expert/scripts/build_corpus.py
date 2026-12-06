# -*- coding: utf-8 -*-
"""
raw/*.html -> corpus/chunks.jsonl
- 正文容器: div.page-inner > section[1]
- 保留: 代码块(原样) / 表格(管道表) / 标题层级 / 链接 / 图片 alt
- 每页额外产出: 书名、版本、侧栏编号路径(如 "2.1.")、h2/h3 列表
- 切块: 按 h2/h3 分段, 每段 <=1200 字符并带 200 字符重叠
"""
import io, json, os, re, sys
from urllib.parse import urlparse, unquote

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "raw")
OUT = os.path.join(ROOT, "corpus")
MANIFEST = os.path.join(ROOT, "manifest.jsonl")

from lxml import html as LH
import lxml.etree as ET

CHUNK_MAX = 1200
CHUNK_OVERLAP = 200

SKIP_TAGS = {"script", "style", "nav", "footer", "noscript", "svg"}
SKIP_CLASS = re.compile(r"(sharing-link|font-settings|color-theme-list|book-search|dropdown|page-footer|aws_|gitbook-link|hidden)")


def txt(el):
    return " ".join((el.text_content() or "").split())


def is_skipped(el):
    if not isinstance(el.tag, str):
        return True
    if el.tag.lower() in SKIP_TAGS:
        return True
    c = el.get("class") or ""
    if c and SKIP_CLASS.search(c):
        return True
    return False


def md_inline(el):
    """行内元素的 markdown 化。"""
    out = []
    if el.text:
        out.append(el.text)
    for ch in el:
        if not isinstance(ch.tag, str):
            if ch.tail:
                out.append(ch.tail)
            continue
        tag = ch.tag.lower()
        inner = md_inline(ch)
        if tag in ("strong", "b"):
            out.append("**%s**" % inner.strip() if inner.strip() else "")
        elif tag in ("em", "i"):
            out.append("*%s*" % inner.strip() if inner.strip() else "")
        elif tag == "code":
            out.append("`%s`" % inner.replace("`", "'"))
        elif tag == "a":
            href = ch.get("href") or ""
            out.append("[%s](%s)" % (inner.strip(), href) if inner.strip() else "")
        elif tag == "br":
            out.append("\n")
        elif tag == "img":
            out.append("![%s](%s)" % (ch.get("alt") or "", ch.get("src") or ""))
        else:
            out.append(inner)
        if ch.tail:
            out.append(ch.tail)
    return "".join(out)


def clean_md(s):
    s = s.replace("\u00a0", " ")
    s = re.sub(r"[ \t]+\n", "\n", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()


def table_md(tbl):
    rows = []
    for tr in tbl.iter("tr"):
        cells = []
        for c in tr:
            if not isinstance(c.tag, str):
                continue
            if c.tag.lower() in ("td", "th"):
                cells.append(re.sub(r"\s+", " ", md_inline(c)).strip().replace("|", "\\|"))
        if cells:
            rows.append(cells)
    if not rows:
        return ""
    w = max(len(r) for r in rows)
    rows = [r + [""] * (w - len(r)) for r in rows]
    lines = ["| " + " | ".join(rows[0]) + " |",
             "|" + "|".join([" --- "] * w) + "|"]
    for r in rows[1:]:
        lines.append("| " + " | ".join(r) + " |")
    return "\n".join(lines)


def block_md(el, codes):
    """块级元素 -> markdown 片段。"""
    tag = el.tag.lower()
    if tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
        lvl = int(tag[1])
        t = clean_md(md_inline(el))
        return ("#" * lvl) + " " + t if t else ""
    if tag == "p":
        return clean_md(md_inline(el))
    if tag == "pre":
        code = el.text_content().replace("\r\n", "\n").replace("\r", "\n").strip("\n")
        cls = (el.get("class") or "")
        lang = ""
        m = re.search(r"language-([\w+#]+)", cls) or re.search(r"lang-([\w+#]+)", cls)
        if m:
            lang = m.group(1)
        codes.append({"lang": lang, "code": code})
        return "```%s\n%s\n```" % (lang, code)
    if tag in ("ul", "ol"):
        lines, i = [], 1
        for li in el:
            if not isinstance(li.tag, str) or li.tag.lower() != "li":
                continue
            body = clean_md(md_inline(li)).replace("\n", " ")
            bullet = ("%d. " % i) if tag == "ol" else "- "
            lines.append("  " * 0 + bullet + body)
            i += 1
        return "\n".join(lines)
    if tag == "table":
        return table_md(el)
    if tag == "blockquote":
        inner = "\n\n".join(filter(None, (block_md(c, codes) for c in el if isinstance(c.tag, str))))
        return "\n".join("> " + l for l in inner.split("\n"))
    if tag == "hr":
        return "---"
    if tag in ("div", "section", "article", "main", "span", "dl", "figure"):
        parts = []
        if el.text and el.text.strip():
            parts.append(" ".join(el.text.split()))
        for c in el:
            if not isinstance(c.tag, str) or is_skipped(c):
                continue
            b = block_md(c, codes)
            if b.strip():
                parts.append(b)
            if c.tail and c.tail.strip():
                parts.append(" ".join(c.tail.split()))
        return "\n\n".join(parts)
    # 其它：当行内文本
    return clean_md(md_inline(el))


def extract_page(path, url, book, version, priority, sidebar_map):
    with io.open(path, "rb") as f:
        body = f.read()
    doc = LH.fromstring(body)

    raw_title = txt(doc.find("head/title")) if doc.find("head/title") is not None else ""
    page_title = raw_title.split("|")[0].strip() or url

    # 正文容器
    secs = doc.xpath("//div[contains(@class,'page-inner')]/section")
    if not secs:
        return None
    sec = secs[0]

    codes = []
    parts = []
    for c in sec:
        if not isinstance(c.tag, str) or is_skipped(c):
            continue
        b = block_md(c, codes)
        if b.strip():
            parts.append(b)
    md = clean_md("\n\n".join(parts))

    heads = [t for t in (txt(h) for h in sec.iter("h2", "h3", "h4")) if t]
    level_path, num = sidebar_map.get(url, ("", ""))

    return dict(
        url=url, book=book, version=version, priority=priority,
        page_title=page_title, sidebar_path=level_path, section_no=num,
        headings=heads, markdown=md, codes=codes,
        n_chars=len(md), n_codes=len(codes),
    )


def split_chunks(page):
    """按 h2/h3 切段，再按长度硬切。"""
    md = page["markdown"]
    blocks = re.split(r"\n(?=#{2,3} )", md)
    chunks, buf = [], ""
    def flush():
        nonlocal buf
        if buf.strip():
            chunks.append(buf.strip())
        buf = ""
    for b in blocks:
        if len(buf) + len(b) > CHUNK_MAX and buf:
            flush()
        buf = (buf + "\n\n" + b) if buf else b
        while len(buf) > CHUNK_MAX * 1.6:
            chunks.append(buf[:CHUNK_MAX].strip())
            buf = buf[CHUNK_MAX - CHUNK_OVERLAP:]
    flush()

    out = []
    for i, ch in enumerate(chunks):
        head = ""
        m = re.match(r"(#{2,3}) (.+)", ch)
        if m:
            head = m.group(2).strip()
        out.append(dict(
            id="%s#%d" % (page["url"], i),
            url=page["url"], book=page["book"], version=page["version"],
            priority=page["priority"], page_title=page["page_title"],
            sidebar_path=page["sidebar_path"], section_no=page["section_no"],
            heading=head, headings=page["headings"],
            text=ch,
            code_langs=sorted({c["lang"] for c in page["codes"] if c["lang"]}),
            has_code=("```" in ch),
            n=len(ch),
        ))
    return out


def build_sidebar_maps():
    """从每本书任取一页, 读侧栏 li[data-level] 得到 url -> (编号路径, 编号)。"""
    maps = {}
    for sid in os.listdir(RAW):
        d = os.path.join(RAW, sid)
        if not os.path.isdir(d):
            continue
        m = {}
        for root, _, files in os.walk(d):
            got = False
            for fn in files:
                if not fn.endswith(".html"):
                    continue
                p = os.path.join(root, fn)
                try:
                    with io.open(p, "rb") as f:
                        doc = LH.fromstring(f.read())
                except Exception:
                    continue
                for li in doc.xpath("//div[contains(@class,'book-summary')]//li[@data-level]"):
                    a = li.find("a")
                    if a is None:
                        continue
                    h = a.get("href")
                    if not h:
                        continue
                    u = unquote(h).replace("\\", "/")
                    # 归一成绝对站内路径形式后匹配
                    chap = a.get("data-level") or li.get("data-level") or ""
                    m[u] = (" ".join(txt(a).split())[:120], chap)
                if m:
                    got = True
                    break
            if got:
                break
        maps[sid] = m
    return maps


def norm_key(u):
    return unquote(urlparse(u).path)


def main():
    os.makedirs(OUT, exist_ok=True)
    books = {}
    rows = []
    with io.open(MANIFEST, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            r = json.loads(line)
            if r.get("status") == 200 and r.get("path"):
                rows.append(r)
    # 去重（同一 url 只留最后一次）
    uniq = {}
    for r in rows:
        uniq[r["url"]] = r
    rows = list(uniq.values())

    smaps = build_sidebar_maps()
    print("sidebar maps: %s" % {k: len(v) for k, v in smaps.items()})

    pages, chunks = [], []
    bad = 0
    for r in rows:
        sid = r["book"]
        smap = smaps.get(sid, {})
        key = norm_key(r["url"])
        sp = smap.get(key) or smap.get("./" + key.lstrip("./")) or ("", "")
        p = extract_page(os.path.join(ROOT, r["path"]), r["url"], sid,
                         r.get("version", ""), r.get("priority", 9),
                         {r["url"]: sp, key: sp})
        if not p or p["n_chars"] < 40:
            bad += 1
            continue
        # 侧栏编号兜底
        if not p["section_no"]:
            for k, v in smap.items():
                if k.endswith(key):
                    p["sidebar_path"], p["section_no"] = v
                    break
        pages.append(p)
        chunks.extend(split_chunks(p))

    for p in pages:
        p.pop("markdown_raw", None)

    with io.open(os.path.join(OUT, "pages.jsonl"), "w", encoding="utf-8") as f:
        for p in pages:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")
    with io.open(os.path.join(OUT, "chunks.jsonl"), "w", encoding="utf-8") as f:
        for c in chunks:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")

    stat = {}
    for p in pages:
        stat[p["book"]] = stat.get(p["book"], 0) + 1
    print("pages=%d chunks=%d bad=%d" % (len(pages), len(chunks), bad))
    for k, v in sorted(stat.items(), key=lambda x: -x[1]):
        print("  %-22s %4d pages" % (k, v))


if __name__ == "__main__":
    main()

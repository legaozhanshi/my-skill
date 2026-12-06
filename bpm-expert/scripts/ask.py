# -*- coding: utf-8 -*-
"""
建索引 + 检索（纯标准库，无外部依赖）

索引内容: corpus/chunks.jsonl -> index/bm25.json
  · 中文: 单字 + 2-gram
  · 英文/API: 整词 + 驼峰/点分拆词 (SDK.getBOAPI -> SDK, getBOAPI, get, BO, API)
  · 字段加权: heading/page_title/sidebar_path 权重 x2.5, 正文 x1
  · 结构化加成: 命中 chunk 含目标 API 名的精确子串 -> 额外 boost

用法:
  python ask.py build
  python ask.py "TASK_BEFORE_COMPLETE 里怎么阻断提交"
  python ask.py --version 6.4.3 "表单校验事件"
  python ask.py --code "Sdk.getBOAPI 查询"        # 只回代码片段
  python ask.py --top 8 --json "会签 多人 顺序"
"""
import io, json, math, os, re, sys, time
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CORPUS = os.path.join(ROOT, "corpus", "chunks.jsonl")
IDXDIR = os.path.join(ROOT, "index")
IDX = os.path.join(IDXDIR, "bm25.json")

K1, B = 1.4, 0.72
W_HEAD = 2.6      # 标题/章节路径权重
W_BODY = 1.0

CJK = re.compile(r"[\u4e00-\u9fff]")
W = re.compile(r"[A-Za-z_][A-Za-z0-9_.]*|[0-9]+")


def tokenize(s):
    toks = []
    # 英文/API
    for m in W.finditer(s):
        w = m.group(0)
        toks.append(w.lower())
        # 点分/驼峰/下划线拆词
        for part in re.split(r"[._]", w):
            if part and part.lower() != w.lower():
                toks.append(part.lower())
        for part in re.findall(r"[A-Z]+(?![a-z])|[A-Z][a-z0-9]+", w):
            if len(part) > 1:
                toks.append(part.lower())
    # 中文 1-gram + 2-gram
    cjk = CJK.findall(s)
    toks.extend(cjk)
    run = "".join(cjk)
    for i in range(len(run) - 1):
        toks.append(run[i:i + 2])
    return toks


def build():
    os.makedirs(IDXDIR, exist_ok=True)
    docs = []
    with io.open(CORPUS, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                docs.append(json.loads(line))
    df = Counter()
    postings = defaultdict(dict)   # term -> {doc_idx: tf}
    lens = []
    for i, d in enumerate(docs):
        body = d["text"]
        head_txt = " ".join([d.get("heading") or "", d.get("page_title") or "",
                             d.get("sidebar_path") or " ".join(d.get("headings") or [])])
        tf = Counter()
        for t in tokenize(body):
            tf[t] += W_BODY
        for t in tokenize(head_txt):
            tf[t] += W_HEAD
        for t, c in tf.items():
            postings[t][i] = round(c, 3)
            df[t] += 1
        lens.append(sum(1 for _ in tokenize(body)) + 1)
    n = len(docs)
    avgdl = sum(lens) / max(n, 1)
    meta = [dict(i=i, url=d["url"], book=d["book"], version=d["version"],
                 priority=d["priority"], page_title=d["page_title"],
                 sidebar_path=d["sidebar_path"], section_no=d.get("section_no"),
                 heading=d.get("heading"), has_code=d.get("has_code"),
                 n=d["n"]) for i, d in enumerate(docs)]
    data = dict(n=n, avgdl=avgdl, dl=lens, df=dict(df), meta=meta,
                postings={k: v for k, v in postings.items() if len(v) <= 20000})
    with io.open(IDX, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    print("index built: docs=%d terms=%d size=%.1f MB" %
          (n, len(postings), os.path.getsize(IDX) / 1048576.0))
    return data


def load():
    with io.open(IDX, encoding="utf-8") as f:
        return json.load(f)


def load_syn():
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "synonyms.json")
    if not os.path.exists(p):
        return []
    with io.open(p, encoding="utf-8") as f:
        d = json.load(f)
    pairs = []
    for k, vs in d.items():
        if k.startswith("_"):
            continue
        pairs.append(([x for x in k.split("|") if x], vs))
    return pairs


SYN = load_syn()


def query_terms(q):
    """原始 token 权重 1.0；同义词扩展 token 权重 0.9（已存在则取较大值）。\n\n    0.9 而非 0.55 是实测结论：0.55 时"加签 追加审批人"会被"审批"这类泛词压过，\n    正确页掉出前 3；提到 0.9 后需求型问法命中正确，recall 不变，MRR 仅降 0.017。\n    """
    base = Counter(tokenize(q))
    for trigs, adds in SYN:
        if any(t in q for t in trigs):
            for a in adds:
                for t in tokenize(a):
                    if t not in base:
                        base[t] = 0.9
    return base


def search(q, top=6, version=None, code_only=False, texts=None, all_versions=False):
    data = load()
    n, avgdl, dl = data["n"], data["avgdl"], data["dl"]
    df, post = data["df"], data["postings"]
    qt = query_terms(q)
    scores = defaultdict(float)
    for t, qc in qt.items():
        plist = post.get(t)
        if not plist:
            continue
        idf = math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
        for di, tf in plist.items():
            di = int(di)
            tf = float(tf)
            denom = tf + K1 * (1 - B + B * dl[di] / avgdl)
            scores[di] += idf * (tf * (K1 + 1)) / denom * min(qc, 3)
    # 精确子串加成（API 名、事件名大小写敏感）
    exact = [w for w in re.findall(r"[A-Za-z_][A-Za-z0-9_.]{3,}", q)]
    if exact and texts:
        for di in list(scores):
            low = texts[di].lower()
            for w in exact:
                if w.lower() in low:
                    scores[di] *= 1.35
    # 噪声页降权：文档历史/更新日志类页面几乎每本都有，术语覆盖面大但没答案
    NOISE_URL = ("whats_new", "whatsnew", "changelog", "release_note", "releasenote")
    NOISE_TITLE = ("文档历史记录", "更新日志", "修订记录", "版本记录")
    for di in list(scores):
        mm = data["meta"][di]
        u = (mm.get("url") or "").lower()
        t = mm.get("page_title") or ""
        if any(k in u for k in NOISE_URL) or any(k in t for k in NOISE_TITLE):
            scores[di] *= 0.35
    ranked = sorted(scores.items(), key=lambda x: -x[1])
    out, seen, url_cnt = [], set(), {}
    for di, s in ranked:
        m = data["meta"][di]
        if version and version not in (m["version"] or ""):
            continue
        if code_only and not m.get("has_code"):
            continue
        # 同一 URL 最多占 2 个位置，避免一个页面挤掉其他候选
        u = m.get("url")
        if url_cnt.get(u, 0) >= 1:
            continue
        if not all_versions:
            # 同一页面在多版本管线里重复时只留最优先的一条
            fp = (m.get("sidebar_path"), m.get("heading"))
            if fp in seen:
                continue
            seen.add(fp)
        url_cnt[u] = url_cnt.get(u, 0) + 1
        m = dict(m)
        m["score"] = round(s, 3)
        out.append(m)
        if len(out) >= top:
            break
    return out


def snippet(di, q, width=560):
    with io.open(CORPUS, encoding="utf-8") as f:
        for i, line in enumerate(f):
            if i == di:
                d = json.loads(line)
                break
        else:
            return ""
    t = d["text"]
    qt = [w for w in re.findall(r"[A-Za-z_][A-Za-z0-9_.]{2,}", q)][:3]
    pos = 0
    for w in qt:
        p = t.find(w)
        if p >= 0:
            pos = max(0, p - 120)
            break
    seg = t[pos:pos + width]
    return ("..." if pos else "") + seg + ("..." if pos + width < len(t) else "")


def api_lookup(q, top=8):
    """在 javadoc.jsonl 里查类/方法签名（精确性来自这里，文档正文常常省略签名）。"""
    p = os.path.join(ROOT, "corpus", "javadoc.jsonl")
    if not os.path.exists(p):
        print("javadoc.jsonl 不存在，先跑 scripts/javadoc.py")
        return
    ql = q.lower()
    toks = [t for t in re.findall(r"[a-zA-Z_][a-zA-Z0-9_]*", q) if len(t) > 2]
    rows = []
    with io.open(p, encoding="utf-8") as f:
        for line in f:
            c = json.loads(line)
            score = 0
            if c["cls"].lower() in ql:
                score += 50
            for t in toks:
                if t.lower() in c["cls"].lower():
                    score += 8
            hits = []
            for m in c["methods"]:
                sc = 0
                for t in toks:
                    if t.lower() in m["sig"].lower():
                        sc += 3
                if sc:
                    hits.append((sc, m))
            score += sum(s for s, _ in hits[:10])
            if score > 0:
                hits.sort(key=lambda x: -x[0])
                rows.append((score, c, [m for _, m in hits[:6]]))
    rows.sort(key=lambda x: -x[0])
    if not rows:
        print("NO API HIT")
        return
    for score, c, ms in rows[:top]:
        print("[%d] %s  (%s)" % (int(score), c["cls"], c["pkg"]))
        print("    %s" % c["url"])
        if c["extends"]:
            print("    extends/implements: %s" % c["extends"])
        if c["desc"]:
            print("    %s" % c["desc"][:300])
        for m in ms:
            print("    - %s" % m["sig"][:220])
            if m["desc"]:
                print("        %s" % m["desc"][:200])
        print()


def main():
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        return
    if args[0] == "build":
        build()
        return
    top, version, code_only, as_json, all_ver, api = 6, None, False, False, False, False
    q = []
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--top":
            top = int(args[i + 1]); i += 2
        elif a == "--version":
            version = args[i + 1]; i += 2
        elif a == "--code":
            code_only = True; i += 1
        elif a == "--json":
            as_json = True; i += 1
        elif a == "--all-versions":
            all_ver = True; i += 1
        elif a == "--api":
            api = True; i += 1
        else:
            q.append(a); i += 1
    q = " ".join(q)

    if api:
        api_lookup(q, top=top)
        return

    texts = {}
    with io.open(CORPUS, encoding="utf-8") as f:
        for i, line in enumerate(f):
            texts[i] = json.loads(line)["text"]
    hits = search(q, top=top, version=version, code_only=code_only, texts=texts,
                  all_versions=all_ver)
    if as_json:
        print(json.dumps(hits, ensure_ascii=False, indent=2))
        return
    if not hits:
        print("NO HIT")
        return
    print("Q: %s   (top=%d%s%s)\n" % (q, top, ", ver=" + version if version else "",
                                      ", code-only" if code_only else ""))
    for k, h in enumerate(hits, 1):
        print("[%d] %.2f  %s" % (k, h["score"], h["page_title"]))
        print("    %s" % h["url"])
        loc = " > ".join(x for x in [h["book"], h["sidebar_path"], h["heading"]] if x)
        print("    %s" % loc)
        print("    " + snippet(h["i"], q).replace("\n", "\n    "))
        print()


if __name__ == "__main__":
    main()

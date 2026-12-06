# -*- coding: utf-8 -*-
"""
AWS6 BPM 专家语料抓取器
- 从每本书的 seed 页解析 book-summary(TOC) 得到该书全部页面
- 逐页抓取 raw/<book>/<path>.html，写 manifest.jsonl（可断点续抓）
- 拒绝跨出 docs.awspaas.com / 白名单前缀的链接

用法:
  python crawl.py --list                 # 只列书单
  python crawl.py --book process_listener
  python crawl.py --all --workers 6
  python crawl.py --all --force
"""
import argparse, hashlib, io, json, os, random, re, ssl, sys, threading, time
import urllib.request, urllib.error
from queue import Queue
from urllib.parse import urljoin, urlparse, urldefrag

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "raw")
META = os.path.join(ROOT, "manifest.jsonl")
LOG = os.path.join(ROOT, "_out", "crawl.log")

HOST = "docs.awspaas.com"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36")

CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE

_lock = threading.Lock()
_logf = None


def log(msg):
    global _logf
    line = "%s %s" % (time.strftime("%H:%M:%S"), msg)
    with _lock:
        if _logf is None:
            os.makedirs(os.path.dirname(LOG), exist_ok=True)
            _logf = io.open(LOG, "a", encoding="utf-8")
        _logf.write(line + "\n")
        _logf.flush()
        try:
            print(line)
        except Exception:
            pass


# ---------------------------------------------------------------- 书单
# version: 该套文档对应的平台大版本/tag，检索时用来做版本分桶
# priority: 1=核心(流程开发必查) 2=重要 3=参考 4=低(可后抓)
BOOKS = [
    # ---- 流程开发主线 ----
    dict(id="process_listener", title="AWS 流程事件开发参考指南",
         seed="https://docs.awspaas.com/reference-guide/aws-paas-process-listener-reference-guide/index.html",
         version="6.x", priority=1),
    dict(id="process_listener_vue", title="AWS 流程事件开发参考指南(6.4.3/6.4.AGA)",
         seed="https://docs.awspaas.com/reference-guide/aws-paas-process-listener-reference-guide-vue/index.html",
         version="6.4.3+", priority=1),
    dict(id="api_guide", title="AWS API 参考指南",
         seed="https://docs.awspaas.com/reference-guide/aws-paas-api-guide/index.html",
         version="6.x", priority=1),
    dict(id="at_guide", title="AWS @公式参考指南",
         seed="https://docs.awspaas.com/reference-guide/aws-paas-at-reference-guide/index.html",
         version="6.x", priority=1),
    dict(id="bpmn_process", title="AWS BPMN2 Process 参考指南",
         seed="https://docs.awspaas.com/reference-guide/aws-paas-process-reference-guide/index.html",
         version="6.x", priority=1),
    dict(id="bpmn_activity", title="AWS BPMN2 Activity 参考指南",
         seed="https://docs.awspaas.com/reference-guide/aws-paas-process-activity-reference-guide/index.html",
         version="6.x", priority=1),
    dict(id="bpmn_event", title="AWS BPMN2 Event 参考指南",
         seed="https://docs.awspaas.com/reference-guide/aws-paas-process-event-reference-guide/index.html",
         version="6.x", priority=1),
    dict(id="bpmn_gateway", title="AWS BPMN2 Gateway 参考指南",
         seed="https://docs.awspaas.com/reference-guide/aws-paas-process-gateway-reference-guide/index.html",
         version="6.x", priority=1),
    dict(id="job_guide", title="AWS 定时器开发参考指南",
         seed="https://docs.awspaas.com/reference-guide/aws-paas-job-reference-guide/index.html",
         version="6.x", priority=1),
    dict(id="mvc_guide", title="AWS MVC 框架参考指南",
         seed="https://docs.awspaas.com/reference-guide/aws-paas-mvc-reference-guide/index.html",
         version="6.x", priority=1),
    # ---- 建模/控制台 ----
    dict(id="console_process", title="控制台-流程模型",
         seed="https://docs.awspaas.com/user-manual/aws-pass-console-user-manual-process-64ga/index.html",
         version="6.4GA", priority=1),
    dict(id="console_bo", title="控制台-存储模型BO",
         seed="https://docs.awspaas.com/user-manual/aws-pass-console-user-manual-bo-vue/index.html",
         version="6.x", priority=2),
    dict(id="console_form", title="控制台-表单模型",
         seed="https://docs.awspaas.com/user-manual/aws-pass-console-user-manual-form-vue-64ga/index.html",
         version="6.4GA", priority=2),
    dict(id="console_dw", title="控制台-数据窗口DW",
         seed="https://docs.awspaas.com/user-manual/aws-pass-console-user-manual-dw-vue3.0-64ga/index.html",
         version="6.4GA", priority=2),
    dict(id="console_dmn", title="控制台-决策模型DMN",
         seed="https://docs.awspaas.com/user-manual/aws-pass-console-user-manual-dmn/index.html",
         version="6.x", priority=3),
    dict(id="console_amc", title="控制台-应用管理",
         seed="https://docs.awspaas.com/user-manual/aws-pass-console-user-manual-amc-vue/index.html",
         version="6.x", priority=2),
    # ---- 周边 ----
    dict(id="cc_guide", title="AWS CC 连接中心参考指南",
         seed="https://docs.awspaas.com/reference-guide/aws-paas-cc-reference-guide/index.html",
         version="6.x", priority=2),
    dict(id="ui_guide", title="AWS UI 组件参考指南",
         seed="https://docs.awspaas.com/reference-guide/aws-paas-ui-reference-guide/index.html",
         version="6.x", priority=3),
    dict(id="app_design", title="应用开发规范与设计原则",
         seed="https://docs.awspaas.com/reference-guide/aws-paas-app-design-guide/index.html",
         version="6.x", priority=2),
    dict(id="dev_env", title="AWS 开发环境搭建",
         seed="https://docs.awspaas.com/reference-guide/aws-paas-dev-env-guide/index.html",
         version="6.x", priority=2),
    dict(id="plugin_dev", title="AWS 插件扩展开发参考指南",
         seed="https://docs.awspaas.com/reference-guide/aws-paas-plugin-development-reference-guide/index.html",
         version="6.x", priority=3),
    dict(id="mobile_dev", title="AWS 移动开发参考指南",
         seed="https://docs.awspaas.com/reference-guide/aws-paas-mobile-development-refrence-guide/index.html",
         version="6.x", priority=3),
    dict(id="sla_guide", title="AWS SLA 参考指南",
         seed="https://docs.awspaas.com/reference-guide/aws-paas-sla-reference-guide/index.html",
         version="6.x", priority=3),
    dict(id="log_guide", title="AWS LOG 日志参考指南",
         seed="https://docs.awspaas.com/reference-guide/aws-paas-log-reference-guide/index.html",
         version="6.x", priority=2),
    dict(id="container_guide", title="应用容器与资源控制",
         seed="https://docs.awspaas.com/reference-guide/aws-paas-container-reference-guide/index.html",
         version="6.x", priority=4),
    dict(id="pal_bpms", title="AWS PAL 流程梳理到执行",
         seed="https://docs.awspaas.com/reference-guide/aws-paas-pal-to-bpms-reference-guide/index.html",
         version="6.x", priority=3),
    # ---- 文档中心 ----
    dict(id="help_hub", title="AWS PaaS 文档中心(主站)",
         seed="https://docs.awspaas.com/help/index.html",
         version="6.x", priority=2),
    dict(id="faq", title="FAQ 常见问题",
         seed="https://docs.awspaas.com/help/faq/README.html",
         version="6.x", priority=2),
    dict(id="faq_concept", title="FAQ 词汇定义",
         seed="https://docs.awspaas.com/help/faq/concept-faq.html",
         version="6.x", priority=2),
    dict(id="install", title="部署方案",
         seed="https://docs.awspaas.com/help/install/README.html",
         version="6.x", priority=3),
    dict(id="getting_started", title="快速入门",
         seed="https://docs.awspaas.com/help/getting_started/README.html",
         version="6.x", priority=3),
]

BY_ID = {b["id"]: b for b in BOOKS}


# ---------------------------------------------------------------- 抓取
def fetch(url, tries=3):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": UA, "Accept": "text/html,application/xhtml+xml,*/*",
                "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8"})
            with urllib.request.urlopen(req, context=CTX, timeout=45) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            if e.code in (404, 403, 410):
                return e.code, b""
            last = e
        except Exception as e:
            last = e
        time.sleep(0.8 * (i + 1) + random.random() * 0.5)
    log("  FAIL %s -> %s" % (url, last))
    return 0, b""


def local_path(book_id, url):
    p = urlparse(url).path
    if p.endswith("/"):
        p += "index.html"
    if not p.endswith(".html"):
        return None
    rel = p.lstrip("/")
    rel = re.sub(r"[\\:*?\"<>|]", "_", rel)
    return os.path.join(RAW, book_id, rel)


def toc_links(html_text, base_url):
    """从 GitBook book-summary 里取该书全部页面链接（去重保序）。"""
    from lxml import html as LH
    out, seen = [], set()
    try:
        doc = LH.fromstring(html_text)
    except Exception:
        return out
    for a in doc.xpath("//div[contains(@class,'book-summary')]//a"):
        h = a.get("href")
        if not h or h.startswith("#"):
            continue
        u = urldefrag(urljoin(base_url, h))[0]
        if urlparse(u).netloc != HOST:
            continue
        if u not in seen:
            seen.add(u)
            out.append(u)
    # 兜底：正文里的站内链接
    if not out:
        for a in doc.xpath("//a"):
            h = a.get("href")
            if not h:
                continue
            u = urldefrag(urljoin(base_url, h))[0]
            if urlparse(u).netloc == HOST and u.endswith(".html") and u not in seen:
                seen.add(u)
                out.append(u)
    return out


def crawl_book(book, force=False, delay=0.12):
    bid = book["id"]
    seed = book["seed"]
    log("== BOOK %s  %s" % (bid, bang(book["title"])))
    st, body = fetch(seed)
    if st != 200:
        log("  seed failed status=%s" % st)
        return []
    html_text = body.decode("utf-8", "replace")
    urls = [seed] + [u for u in toc_links(html_text, seed) if u != seed]
    log("  toc -> %d urls" % len(urls))

    done = []
    for u in urls:
        lp = local_path(bid, u)
        if not lp:
            log("  skip(non-html) %s" % u)
            continue
        if not force and os.path.exists(lp) and os.path.getsize(lp) > 2000:
            done.append(dict(url=u, path=os.path.relpath(lp, ROOT), book=bid,
                             title=book["title"], version=book["version"],
                             priority=book["priority"], status=200, bytes=os.path.getsize(lp), cached=1))
            continue
        if u == seed and st == 200:
            s2, b2 = st, body
        else:
            s2, b2 = fetch(u)
            time.sleep(delay + random.random() * 0.1)
        if s2 != 200 or len(b2) < 500:
            log("  miss %s (%s)" % (u, s2))
            done.append(dict(url=u, path="", book=bid, title=book["title"],
                             version=book["version"], priority=book["priority"],
                             status=s2, bytes=0))
            continue
        os.makedirs(os.path.dirname(lp), exist_ok=True)
        with io.open(lp, "wb") as f:
            f.write(b2)
        done.append(dict(url=u, path=os.path.relpath(lp, ROOT), book=bid,
                         title=book["title"], version=book["version"],
                         priority=book["priority"], status=200, bytes=len(b2),
                         sha1=hashlib.sha1(b2).hexdigest()[:12]))
    log("  book %s done: %d pages" % (bid, len(done)))
    return done


def bang(s):
    """中文安全打印（控制台 GBK 时降级）。"""
    try:
        s.encode("gbk")
        return s
    except Exception:
        return re.sub(r"[^\x00-\x7f]", "?", s)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--book", action="append", default=[])
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--max-priority", type=int, default=4)
    a = ap.parse_args()

    if a.list:
        for b in BOOKS:
            print("%-20s p%d %-12s %s" % (b["id"], b["priority"], b["version"], bang(b["title"])))
        return

    books = [BY_ID[x] for x in a.book] if a.book else [
        b for b in BOOKS if b["priority"] <= a.max_priority]
    books.sort(key=lambda b: b["priority"])

    all_rows, t0 = [], time.time()
    for b in books:
        rows = crawl_book(b, force=a.force)
        all_rows += rows
        with io.open(META, "a", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    ok = sum(1 for r in all_rows if r.get("status") == 200)
    log("ALL DONE books=%d pages=%d ok=%d elapsed=%.1fs" % (len(books), len(all_rows), ok, time.time() - t0))


if __name__ == "__main__":
    main()

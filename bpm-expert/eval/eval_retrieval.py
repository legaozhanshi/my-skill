# -*- coding: utf-8 -*-
"""
检索回归评测：eval/questions.jsonl -> recall@3 / recall@6 / MRR
判准: 命中 chunk 的 url 或 heading 包含任一 expect token（不区分大小写）
用法: python eval_retrieval.py [--top 6]
"""
import io, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import ask  # noqa


def main():
    top = int(sys.argv[sys.argv.index("--top") + 1]) if "--top" in sys.argv else 6
    qs = []
    with io.open(os.path.join(HERE, "questions.jsonl"), encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                qs.append(json.loads(line))

    texts = {}
    with io.open(os.path.join(ROOT, "corpus", "chunks.jsonl"), encoding="utf-8") as f:
        for i, line in enumerate(f):
            texts[i] = json.loads(line)["text"]

    hit3 = hit6 = 0
    rr = 0.0
    fails = []
    for q in qs:
        hits = ask.search(q["q"], top=top, texts=texts)
        rank = None
        for k, h in enumerate(hits, 1):
            blob = " ".join([(h.get("url") or ""), (h.get("heading") or ""),
                             (h.get("page_title") or ""), (h.get("sidebar_path") or "")]).lower()
            if any(t.lower() in blob for t in q["expect"]):
                rank = k
                break
        if rank and rank <= 3:
            hit3 += 1
        if rank and rank <= 6:
            hit6 += 1
        if rank:
            rr += 1.0 / rank
        else:
            fails.append((q["id"], q["q"], [h["url"] for h in hits[:3]]))
    n = len(qs)
    print("N=%d  recall@3=%.1f%%  recall@6=%.1f%%  MRR=%.3f" %
          (n, 100.0 * hit3 / n, 100.0 * hit6 / n, rr / n))
    if fails:
        print("\nMISS:")
        for fid, fq, urls in fails:
            print("  %s %s" % (fid, fq))
            for u in urls:
                print("      %s" % u)


if __name__ == "__main__":
    main()

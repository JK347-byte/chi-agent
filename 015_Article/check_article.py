#!/usr/bin/env python3
"""015 長文發布前檢查。

把記憶庫裡「可以機械判斷」的 015 規則變成檢查，push 前跑。
用法：
  python3 015_Article/check_article.py notes/xxx.html [更多檔案]
  python3 015_Article/check_article.py --staged      # 只查這次 commit 有動到的文章
  python3 015_Article/check_article.py --all         # 全站掃描（看現況用，不擋）
  加 --links 會用 curl 實際打每個參考文獻連結（慢，約每篇 10–30 秒）

結束碼：有 ERROR 回 1（擋下），只有 WARN 回 0。
規則來源（memory/）：
  toc        feedback_015_toc_subtitle
  dash/enum  feedback_015_deaiify
  visual/ref feedback_015_visual_richness
  ogimage    feedback_015_no_stock_photos
  domain     project_015_seo_indexing_decision
  para       feedback_015_paragraph_length
"""
import html
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NOTES = ROOT / "notes"
SKIP = {"_article-template.html"}

MAX_CHARTS = 2
MAX_TABLES = 2
PARA_WARN_CHARS = 90  # 1–2 行約 40–70 字，給一點緩衝


def strip_tags(s):
    s = re.sub(r"<[^>]+>", "", s)
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def section(doc, start_pat, end_pat):
    m = re.search(start_pat, doc)
    if not m:
        return ""
    rest = doc[m.end():]
    e = re.search(end_pat, rest)
    return rest[: e.start()] if e else rest


def prose_blocks(body):
    """文章內文裡會被讀者當散文讀的段落：<p>、重點框、FAQ 回答。不含列點、表格、圖說、參考文獻。"""
    body = re.sub(r"<!--.*?-->", "", body, flags=re.S)
    body = re.sub(r"<(svg|table|style|script)\b.*?</\1>", "", body, flags=re.S)
    body = re.sub(r'<ol class="ref-list".*?</ol>', "", body, flags=re.S)
    out = []
    for m in re.finditer(r"<p\b[^>]*>(.*?)</p>", body, flags=re.S):
        out.append(("p", strip_tags(m.group(1))))
    for m in re.finditer(r'<span class="highlight-text">(.*?)</span>\s*</div>', body, flags=re.S):
        out.append(("highlight", strip_tags(m.group(1))))
    for m in re.finditer(r'<div class="faq-a">(.*?)</div>', body, flags=re.S):
        out.append(("faq", strip_tags(m.group(1))))
    return out


def check(path, check_links=False):
    doc = path.read_text(encoding="utf-8")
    errs, warns = [], []

    # domain：不能殘留 github.io
    for m in re.finditer(r"[\w.-]*github\.io[^\s\"'<]*", doc):
        errs.append(f"[domain] 殘留舊網址 {m.group(0)}（現行網域 rihe-clinic.tw）")
    canon = re.search(r'<link rel="canonical" href="([^"]+)"', doc)
    if canon and "rihe-clinic.tw" not in canon.group(1):
        errs.append(f"[domain] canonical 不是 rihe-clinic.tw：{canon.group(1)}")

    # ogimage：不放封面圖
    if re.search(r'<meta[^>]+property="og:image"', doc):
        errs.append("[ogimage] 有 og:image（015 不放封面圖）")

    # toc：目錄要跟 H2 一字不差
    toc = section(doc, r'<ol class="toc-list">', r"</ol>")
    h2s = {m.group(1): strip_tags(m.group(2))
           for m in re.finditer(r'<h2 id="([^"]+)"[^>]*>(.*?)</h2>', doc, flags=re.S)}
    for m in re.finditer(r'<a href="#([^"]+)">(.*?)</a>', toc, flags=re.S):
        anchor, text = m.group(1), strip_tags(m.group(2))
        if anchor not in h2s:
            # 結論/FAQ 的 h2 沒有 id，掛在外層容器上
            continue
        if text != h2s[anchor]:
            errs.append(f"[toc] 目錄「{text}」≠ H2「{h2s[anchor]}」")

    body = section(doc, r'<div class="article-body">', r'<ol class="ref-list"')

    # visual：最多 2 圖 + 2 表
    charts = len(re.findall(r'<div class="chart-box"', body))
    tables = len(re.findall(r'<table class="data-table"', body))
    # 逐篇豁免：HTML 裡放 <!-- check: visual-exempt 理由 --> 可把超量降級為提醒
    exempt = re.search(r"<!--\s*check:\s*visual-exempt\s*(.*?)-->", doc)
    sink = warns if exempt else errs
    why = f"（已豁免：{exempt.group(1).strip()}）" if exempt else ""
    if charts > MAX_CHARTS:
        sink.append(f"[visual] 圖 {charts} 張，上限 {MAX_CHARTS}{why}")
    if tables > MAX_TABLES:
        sink.append(f"[visual] 表 {tables} 個，上限 {MAX_TABLES}{why}")

    # ref：每條文獻要有可點標題，加 DOI 或 PMID
    refs = section(doc, r'<ol class="ref-list">', r"</ol>")
    for i, m in enumerate(re.finditer(r"<li>(.*?)</li>", refs, flags=re.S), 1):
        li = m.group(1)
        if not re.search(r'<a href="https?://', li):
            # UpToDate 這類付費來源本來就沒有公開連結，只提醒不擋
            warns.append(f"[ref] 第 {i} 條沒有可點標題")
        if not re.search(r"(DOI|PMID)：", li):
            warns.append(f"[ref] 第 {i} 條沒有 DOI／PMID 行")

    if check_links:
        for url in sorted(set(re.findall(r'<a href="(https?://[^"]+)"', refs))):
            code = subprocess.run(
                ["curl", "-s", "-o", "/dev/null", "-L", "--max-time", "15",
                 "-A", "Mozilla/5.0", "-w", "%{http_code}", url],
                capture_output=True, text=True).stdout
            if code == "403":
                warns.append(f"[ref] 403（多半是擋 curl，請人工點一次）{url}")
            elif not code.startswith(("2", "3")):
                errs.append(f"[ref] 連結打不開（{code or '逾時'}）{url}")

    # dash / enum / para：散文腔調
    for kind, text in prose_blocks(body):
        snippet = text[:28] + ("…" if len(text) > 28 else "")
        if "——" in text:
            warns.append(f"[dash] 破折號連句（{kind}）：{snippet}")
        if re.search(r"第一種.*第二種", text):
            warns.append(f"[enum] 第一種／第二種機械列舉：{snippet}")
        if kind == "p" and len(text) > PARA_WARN_CHARS:
            warns.append(f"[para] 段落 {len(text)} 字：{snippet}")

    return errs, warns


def staged_articles():
    out = subprocess.run(["git", "diff", "--cached", "--name-only", "--diff-filter=AM"],
                         cwd=ROOT, capture_output=True, text=True).stdout.split()
    return [ROOT / p for p in out
            if p.startswith("notes/") and p.endswith(".html") and Path(p).name not in SKIP]


def main(argv):
    links = "--links" in argv
    args = [a for a in argv if not a.startswith("--")]
    if "--all" in argv:
        files = sorted(p for p in NOTES.glob("*.html") if p.name not in SKIP)
    elif "--staged" in argv:
        files = staged_articles()
    else:
        files = [Path(a).resolve() for a in args]
    if not files:
        print("沒有要檢查的文章。")
        return 0

    failed = False
    for f in files:
        errs, warns = check(f, links)
        mark = "✗" if errs else ("△" if warns else "✓")
        print(f"{mark} {f.name}  錯誤 {len(errs)}／提醒 {len(warns)}")
        for e in errs:
            print(f"    ERROR {e}")
        for w in warns:
            print(f"    WARN  {w}")
        failed |= bool(errs)
    if "--all" in argv:
        return 0
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

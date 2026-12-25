#!/usr/bin/env python3
"""Edexcel IAL Physics (WPH) past papers from Pearson's own site.

    python3 pipeline/fetch/fetch_pearson.py list              # raw/wph/manifest.json + the checklist
    python3 pipeline/fetch/fetch_pearson.py get --units 1 [--docs qp ms er] [--series j23 ...]
    python3 pipeline/fetch/fetch_pearson.py table             # checklist: unit x series
    python3 pipeline/fetch/fetch_pearson.py mirror --series j26 s26 [--units 1 2 3]

The past-paper search page of qualifications.pearson.com loads its file list in the
browser from Algolia (host l639t95u5a-dsn.algolia.net; the read-only search key is
written into the page). Filtering on the specification code ial18-physics and the
category Exam-materials gives every question paper, mark scheme, examiner report
("pef") and modified paper of the 2018 specification. The files themselves are on
qualifications.pearson.com; those tagged secure-content/silver download without a
login all the same (checked 2026-12-08).

Names: Pearson's wph11-01-que-20230111.pdf becomes WPH_j23_qp_11.pdf (series j/s/o
for January/June/October, then qp / ms / er). Some series have a second paper per
unit, wph11-01a-...: the "1A" paper sat in other time zones; it is variant "a",
WPH_s26_qp_11a.pdf. Modified papers (zip, enlarged formats) are listed, not fetched.
Files land in raw/wph/<doc>/ (lib/paths.py: paths.RAW).

--spec 2013 does the same for the previous specification (ial-physics, units WPH01-WPH06,
2014-2019), whose papers the Student Books' Exam practice questions come from:
manifest raw/wph/manifest2013.json, files WPH01_01_que_20190515.pdf named
WPH_s19_qp_01.pdf. They are for matching those questions to their schemes
(pipeline/books/wph_exam_practice.py), not for the bank.

mirror: the 2026 series are secure content on Pearson's site (401 without a login). Their
question papers and mark schemes, 1A papers included, are on edephy.alevelclouds.com as
26_06_QP_U1A.pdf; they are Pearson's own files (the January 2026 ones byte for byte the
same as dynamicpapers.com's copies, no watermark, Adobe PDF Library as producer).
Examiner reports are not there. Same names as get: WPH_s26_qp_11a.pdf.
"""
import argparse, json, os, re, sys, time, urllib.parse, urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from lib import paths  # noqa: E402

APP, KEY = "L639T95U5A", "f79c7a8352e9ffbdaec387bf43612ee6"     # the page's public search-only key
INDEX = "qualifications-uk_LIVE_master-content"
SEARCH = f"https://{APP.lower()}-dsn.algolia.net/1/indexes/{INDEX}/query"
SITE = "https://qualifications.pearson.com"
SPECS = {"2018": ("ial18-physics", "manifest.json", "1"), "2013": ("ial-physics", "manifest2013.json", "0")}
FILTER = ('category:"Pearson-UK:Specification-Code/{code}" '
          'AND category:"Pearson-UK:Category/Exam-materials"')
OUT = os.path.join(paths.RAW, "wph")
MANIFEST = os.path.join(OUT, "manifest.json")
CODE = "ial18-physics"
PREFIX = "1"                    # unit 1 is WPH11 (2018 specification), WPH01 (2013)
DOCS = {"question-paper": "qp", "mark-scheme": "ms", "examiner-report": "er",
        "modified-question-paper": "mod"}
SEASON = {"January": "j", "June": "s", "October": "o"}
FILE = re.compile(r"wph[01](\d)[-_]01(a?)[-_](que|rms|ms|pef|msc)[-_](\d{8})\.pdf$", re.I)


def search():
    hits, page = [], 0
    while True:
        body = json.dumps({"query": "", "filters": FILTER.format(code=CODE), "hitsPerPage": 1000,
                           "page": page}).encode()
        req = urllib.request.Request(SEARCH, body, {"X-Algolia-Application-Id": APP,
                                                   "X-Algolia-API-Key": KEY})
        r = json.load(urllib.request.urlopen(req, timeout=60))
        hits += r["hits"]
        page += 1
        if page >= r["nbPages"]:
            return hits


def cat(h, prefix):
    return next((c.split("/", 1)[1] for c in h["category"] if c.startswith(prefix + "/")), None)


def entry(h):
    doc = DOCS.get((cat(h, "Pearson-UK:Document-Type") or "").lower())
    s = cat(h, "Pearson-UK:Exam-Series") or ""
    m = re.match(r"(January|June|October)-(\d{4})$", s)
    unit = cat(h, "Pearson-UK:Unit")
    name = h["url"].rsplit("/", 1)[-1]
    f = FILE.search(name)
    e = {"title": h["title"], "url": h["url"], "file": name, "doc": doc, "unit": None, "variant": "",
         "series": None, "secure": any("secure-content" in c for c in h["category"])}
    if m:
        e["series"] = SEASON[m.group(1)] + m.group(2)[2:]
    if unit and re.fullmatch(r"Unit-\d", unit):      # (2013 also has "Unit-3B")
        e["unit"] = int(unit[5:])
    if f:
        e["unit"], e["variant"] = int(f.group(1)), f.group(2).lower()
    # 2013 specification: up to three different papers in one series - the UK's 6PH0n ("g" from 2014,
    # when the WPH0n began), its replacement paper 1R ("r") and the international WPH0n (no letter)
    if PREFIX == "0" and re.search(r"6PH0\d[)_-]", name + h["title"]):
        e["variant"] = "r" if re.search(r"01R_|Paper-1R|Paper 1R", name + h["title"]) else "g" if (e["series"] or "")[1:] >= "14" else ""
    if h["title"].startswith("Unused"):            # January 2022 units 3, 5, 6: a spare paper, never sat
        e["variant"] = "u"
    if h["title"].startswith("Provisional"):       # June 2021: superseded by the final mark scheme
        e["superseded"] = True
    elif "Erratum" in h["title"]:
        pass
    elif doc in ("qp", "ms", "er") and e["series"] and e["unit"] and name.endswith(".pdf"):
        e["name"] = f"WPH_{e['series']}_{doc}_{PREFIX}{e['unit']}{e['variant']}.pdf"
    return e


def do_list():
    os.makedirs(OUT, exist_ok=True)
    rows = sorted(map(entry, search()), key=lambda e: (e["unit"] or 0, e["series"] or "", e["doc"] or ""))
    names = [e["name"] for e in rows if e.get("name")]
    dup = {n for n in names if names.count(n) > 1}
    if dup:
        print("同名文件(检查是否是重复上传):", sorted(dup))
    json.dump(rows, open(MANIFEST, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"{len(rows)} 个文件 -> {MANIFEST}")
    do_table(rows)


def series_key(s):
    return (int(s[1:]), "jso".index(s[0]))


def do_table(rows=None):
    rows = rows or json.load(open(MANIFEST, encoding="utf-8"))
    papers = {}
    for e in rows:
        if e.get("name"):
            papers.setdefault((e["unit"], e["variant"], e["series"]), set()).add(e["doc"])
    series = sorted({k[2] for k in papers}, key=series_key)
    print("考季   " + "  ".join(f"U{u}" + " " * 4 for u in range(1, 7)))
    for s in series:
        cells = []
        for u in range(1, 7):
            got = [v for (uu, v, ss) in papers if uu == u and ss == s]
            cell = "/".join("".join(d[0] for d in ("qp", "ms", "er") if d in papers[(u, v, s)]) + v
                            for v in sorted(got))
            cells.append(f"{cell or '-':7}")
        print(f"{s:6} " + " ".join(cells))
    for u in range(1, 7):
        qp = sum(1 for (uu, v, s), d in papers.items() if uu == u and "qp" in d)
        ms = sum(1 for (uu, v, s), d in papers.items() if uu == u and "ms" in d)
        print(f"WPH{PREFIX}{u}: 试卷 {qp} 份，评分方案 {ms} 份")
    print("q = 试卷，m = 评分方案，e = 考官报告;a = 1A 平行卷")


def do_get(units, docs, series):
    rows = json.load(open(MANIFEST, encoding="utf-8"))
    want = [e for e in rows if e.get("name") and e["unit"] in units and e["doc"] in docs
            and (not series or e["series"] in series)]
    got = bad = 0
    for e in want:
        dst = os.path.join(OUT, e["doc"], e["name"])
        if os.path.exists(dst) and os.path.getsize(dst) > 1000:
            continue
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        url = SITE + urllib.parse.quote(e["url"])
        for k in range(4):
            try:
                data = urllib.request.urlopen(url, timeout=120).read()
                break
            except OSError as err:
                if k == 3:
                    print(f"下载失败 {e['file']}: {err}"); data = b""
                time.sleep(2 * (k + 1))
        if not data.startswith(b"%PDF"):
            print(f"不是 PDF:{e['file']}(可能需要登录)"); bad += 1
            continue
        open(dst, "wb").write(data)
        got += 1
    print(f"{len(want)} 个文件，新下载 {got},失败 {bad} -> {OUT}")


MIRROR = "https://edephy.alevelclouds.com/{yy}_{mm}_{doc}_U{unit}{var}.pdf"
MONTH = {"j": "01", "s": "06", "o": "10"}


def do_mirror(units, docs, series):
    got = miss = 0
    for s in sorted(series, key=series_key):
        for u in sorted(units):
            for var in ("", "a"):
                for doc in sorted(set(docs) & {"qp", "ms"}):
                    dst = os.path.join(OUT, doc, f"WPH_{s}_{doc}_{PREFIX}{u}{var}.pdf")
                    if os.path.exists(dst) and os.path.getsize(dst) > 1000:
                        continue
                    url = MIRROR.format(yy=s[1:], mm=MONTH[s[0]], doc=doc.upper(), unit=u, var=var.upper())
                    try:
                        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})   # 403 to urllib's
                        data = urllib.request.urlopen(req, timeout=120).read()
                    except OSError:
                        data = b""
                    if not data.startswith(b"%PDF"):
                        miss += 1
                        continue
                    os.makedirs(os.path.dirname(dst), exist_ok=True)
                    open(dst, "wb").write(data)
                    got += 1
    print(f"新下载 {got},没有 {miss} -> {OUT}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["list", "get", "table", "mirror"])
    ap.add_argument("--units", type=int, nargs="+", default=[1, 2, 3, 4, 5, 6])
    ap.add_argument("--docs", nargs="+", default=["qp", "ms", "er"])
    ap.add_argument("--series", nargs="*")
    ap.add_argument("--spec", choices=sorted(SPECS), default="2018")
    a = ap.parse_args()
    global CODE, MANIFEST, PREFIX
    CODE, man, PREFIX = SPECS[a.spec]
    MANIFEST = os.path.join(OUT, man)
    if a.cmd == "list":
        do_list()
    elif a.cmd == "table":
        do_table()
    elif a.cmd == "mirror":
        do_mirror(set(a.units), set(a.docs), set(a.series or []))
    else:
        do_get(set(a.units), set(a.docs), set(a.series or []))


if __name__ == "__main__":
    main()

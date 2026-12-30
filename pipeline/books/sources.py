#!/usr/bin/env python3
"""Source material under data/sources/, readable page by page (qb.py / qbank.py pages).

    python3 -I pipeline/books/sources.py build [--id ID ...] [--no-images]
    python3 pipeline/books/sources.py sections
    python3 pipeline/books/sources.py check

The sources are listed in pipeline/books/sources.json: revision notes, a scanned
student book, a scanned workbook (its chapters from tables/<table>.json, which
cie_workbook.py writes), and the practice PDFs whose questions are in the bank. For each
one `build` writes, under data/sources/<dir>/:

    pages/<id>/p0045.jpg      every page, 150 dpi JPEG (quality 60)
    imgs/<id>/p0045_....jpg   figures the OCR cut out of the page text
    <id>.pages.json           {"pages": [{"pdf", "printed", "text", "image"}]}

and the list of all of them, with each source's sections (chapter, section,
exam practice, checkpoint, worked example; for question sheets the bank ids on
each page), to data/sources/index.json. Paths inside are relative to data/.

`sections` only rewrites the sections and tag of the PMT topic files in index.json, after
topic_questions.py add; it needs no OCR cache.

Page text is PaddleOCR markdown (pipeline/books/ocr_book_pages.py, kept under
raw/book_ocr/<ocr>/pages/). For a source with "book" the body pages come from
the proofread chapters in data/books/<book>/ (split at their <!-- page N -->
marks, N + book_shift being the page of this PDF) and only the front and back
matter from its own OCR. The PDF of a source with "file": null is not kept in
data/ (over GitHub's 100 MB file limit): it is read from raw/textbooks/<pdf>.
Read downloaded PDFs with `python3 -I`.
"""
import argparse, glob, json, os, re, shutil, sqlite3, sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from lib import paths  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
CONF = os.path.join(HERE, "sources.json")
SRC = os.path.join(paths.DATA, "sources")
INDEX = os.path.join(SRC, "index.json")
DPI, QUALITY = 150, 60
PAGE_MARK = re.compile(r"<!-- page (\d+) -->")
LINK = re.compile(r'(<img [^>]*src=")([^"]+)(")|(!\[[^\]]*\]\()([^)\s]+)(\))')


def conf():
    return json.load(open(CONF, encoding="utf-8"))["sources"]


def rel(path):
    return os.path.relpath(path, paths.DATA).replace(os.sep, "/")


def roman(n):
    out = ""
    for v, s in ((10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i")):
        while n >= v:
            out, n = out + s, n - v
    return out


def printed(s, pdf_no):
    """The page number printed on PDF page pdf_no, as a string, or None."""
    if "printed_offset" not in s:
        return None
    n = pdf_no - s["printed_offset"]
    if n >= 1:
        return str(n)
    if s.get("roman_offset") is not None and pdf_no - s["roman_offset"] >= 1:
        return roman(pdf_no - s["roman_offset"])
    return None


def pdf_path(s):
    if s.get("file"):
        return os.path.join(SRC, *s["dir"].split("/"), s["file"])
    return os.path.join(paths.TEXTBOOKS, s["pdf"])


def relink(text, mapping):
    """Rewrite image links with mapping(old) -> new (None keeps the link)."""
    def sub(m):
        if m.group(1):
            new = mapping(m.group(2))
            return m.group(0) if new is None else m.group(1) + new + m.group(3)
        new = mapping(m.group(5))
        return m.group(0) if new is None else m.group(4) + new + m.group(6)
    return LINK.sub(sub, text)


def ocr_pages(s, outdir):
    """{pdf page: text} from raw/book_ocr/<ocr>/pages, figures copied to imgs/<id>/."""
    src = os.path.join(paths.RAW, "book_ocr", s["ocr"], "pages")
    if not os.path.isdir(src):
        return {}
    figs = os.path.join(outdir, "imgs", s["id"])
    out = {}
    for f in sorted(glob.glob(os.path.join(src, "page_*.md"))):
        no = int(re.search(r"page_(\d+)", f).group(1))
        text = open(f, encoding="utf-8").read()

        def move(link):
            if not link.startswith("imgs/"):
                return None
            name = link[len("imgs/"):]
            if os.path.exists(os.path.join(src, "imgs", name)):
                os.makedirs(figs, exist_ok=True)
                shutil.copy2(os.path.join(src, "imgs", name), os.path.join(figs, name))
            return rel(os.path.join(figs, name))
        out[no] = relink(text, move).strip()
    return out


def book_pages(s):
    """{pdf page of this source: text} from the chapters of data/books/<book>/."""
    folder = os.path.join(paths.BOOKS, s["book"])
    out = {}
    for f in sorted(glob.glob(os.path.join(folder, f"{s['book']}_ch*.md"))):
        parts = PAGE_MARK.split(open(f, encoding="utf-8").read())
        for i in range(1, len(parts), 2):
            text = relink(parts[i + 1], lambda link: None if "://" in link or link.startswith("/")
                          else rel(os.path.join(folder, link)))
            out[int(parts[i]) + s.get("book_shift", 0)] = text.strip()
    return out


def render(pdf, outdir, sid, pages):
    import pymupdf
    pymupdf.TOOLS.mupdf_display_errors(False)
    d = pymupdf.open(pdf)
    dst = os.path.join(outdir, "pages", sid)
    os.makedirs(dst, exist_ok=True)
    for no in pages:
        d[no - 1].get_pixmap(dpi=DPI).save(os.path.join(dst, f"p{no:04d}.jpg"), jpg_quality=QUALITY)
    return d.page_count


def page_count(pdf):
    import pymupdf
    pymupdf.TOOLS.mupdf_display_errors(False)
    return pymupdf.open(pdf).page_count


# ---- sections ---------------------------------------------------------------

def span(s, kind, title, a, z, **extra):
    d = {"kind": kind, "title": title, "from": a, "to": z,
         "printed_from": printed(s, a), "printed_to": printed(s, z)}
    d.update(extra)
    return d


# "# 1A 1 VELOCITY AND ACCELERATION", "## 3 ADDING FORCES", "# 4B 1 SERIES ... 2.4.67(a)": the first
# word in capitals, so that numbered exam questions ("## 12 The diagram ...") are not taken
SEC = re.compile(r"^#{1,2} (?:(\d[A-D]) )?(\d{1,2}) ([A-Z][A-Z'’\-]+\b[^\n]*)$", re.M)
SMALL = {"and", "of", "in", "the", "for", "to", "a", "an", "on"}


def heading_title(t):
    t = re.sub(r"\s+(\d+\.\d+\.\d+.*|CP\d+\b.*)$", "", " ".join(t.split()))   # spec refs, lab book note
    words = t.lower().split()
    return " ".join(w if i and w in SMALL else w[:1].upper() + w[1:] for i, w in enumerate(words))


def book_sections(s, texts):
    """Chapters, numbered sections, exam practice, checkpoints and worked examples."""
    table = json.load(open(os.path.join(HERE, "tables", s["book"] + ".json"), encoding="utf-8"))
    shift = s.get("book_shift", 0)
    out = []
    for ch in table:
        a, z = ch["page_from"] + shift, ch["page_to"] + shift
        out.append(span(s, "chapter", ch["title"], a, z, chapter=ch["chapter"]))
        code = re.match(r"(\d[A-D]) ", ch["title"])
        code = code.group(1) if code else None
        secs, last, ep, tb = [], 0, None, None
        for no in range(a, z + 1):
            t = texts.get(no, "")
            for m in SEC.finditer(t):
                n = int(m.group(2))
                if n == last + 1:                    # only the next number: lists and stray numbers are not sections
                    title = heading_title(m.group(3))
                    secs.append((f"{code}.{n} {title}" if code else f"{ch['title']} {n} {title}", no,
                                 not t[:m.start()].strip()))       # heading at the top of its page
                    last = n
            if ep is None and re.search(r"^#{1,2} (\S+ )?EXAM PRACTICE\s*$", t, re.M):
                ep = no
            if tb is None and re.search(r"^#{1,2} (\S+ )?THINKING BIGGER\s*$", t, re.M):
                tb = no
            for kind, pat in (("checkpoint", r"^## CHECKPOINT\s*$|>CHECKPOINT<"),
                              ("worked_example", r"^## WORKED EXAMPLE\s*$")):
                if re.search(pat, t, re.M):
                    cur = secs[-1][0] if secs else ch["title"]
                    out.append(span(s, kind, f"{cur}", no, no))
        tail = min([p for p in (tb, ep) if p] or [z + 1]) - 1     # Thinking Bigger and Exam practice start a page
        for i, (title, start, _) in enumerate(secs):
            if i + 1 < len(secs):
                _, nxt, top = secs[i + 1]
                stop = nxt - 1 if top else nxt
            else:
                stop = tail
            out.append(span(s, "section", title, start, max(start, stop)))
        if tb:
            out.append(span(s, "thinking_bigger", f"{code or ch['title']} Thinking Bigger", tb, (ep or z + 1) - 1))
        if ep:
            out.append(span(s, "exam_practice", f"{code or ch['title']} Exam practice", ep, z))
    return sort_sections(out)


def workbook_sections(s):
    """Chapters and their exam-style questions from tables/<table>.json (cie_workbook.py),
    and the bank's questions cut from the book."""
    table = json.load(open(os.path.join(HERE, "tables", s["table"] + ".json"), encoding="utf-8"))
    out = []
    for ch in table:
        title = f"{ch['chapter'].lstrip('0')} {ch['title']}"
        out.append(span(s, "chapter", title, ch["page_from"], ch["page_to"], chapter=ch["chapter"]))
        if ch.get("exam_from"):
            out.append(span(s, "exam_practice", f"{title} Exam-style questions", ch["exam_from"], ch["page_to"]))
    con = sqlite3.connect(paths.DB)
    for qid, q, marks, pages in con.execute("SELECT id, q, marks, qp_pages FROM questions WHERE qp_pdf = ? "
                                            "ORDER BY id", (s["pdf"],)):
        ps = [p + 1 for p in json.loads(pages or "[]")]
        if ps:
            ex = re.search(r"_ch0?(\w+?)_x(\d+)_q", qid)          # an exercise: 9702_pwb_ch09_x1_q03
            title = f"Exercise {ex.group(1)}.{ex.group(2)} 第 {q} 题" if ex else f"第 {q} 题"
            out.append(span(s, "question", title, min(ps), max(ps), qid=qid, marks=marks))
    return sort_sections(out)


def notes_sections(s, texts, pdf):
    """Save My Exams notes: the sections listed on the contents page, and worked examples."""
    import pymupdf
    pymupdf.TOOLS.mupdf_display_errors(False)
    first = pymupdf.open(pdf)[0].get_text().splitlines()
    titles = []
    if "Contents" in [x.strip() for x in first]:
        for ln in first[[x.strip() for x in first].index("Contents") + 1:]:
            if ln.strip() in ("Your notes", "") or ln.startswith("©"):
                break
            titles.append(ln.strip())
    n = max(texts) if texts else 0
    starts = []
    for title in titles:
        key = title.lower()
        for no in range(2, n + 1):
            heads = [h.strip().lower() for h in re.findall(r"^#{1,2} (.+)$", texts.get(no, ""), re.M)]
            if any(h == key or h.startswith(key) for h in heads) and all(no >= p for _, p in starts):
                starts.append((title, no))
                break
    out = [span(s, "section", t, a, (starts[i + 1][1] - 1 if i + 1 < len(starts) else n))
           for i, (t, a) in enumerate(starts)]
    for no in range(1, n + 1):
        if re.search(r"^#{1,2} Worked Example\s*$", texts.get(no, ""), re.M | re.I):
            cur = [t for t, a in starts if a <= no]
            out.append(span(s, "worked_example", cur[-1] if cur else s["title"], no, no))
    return sort_sections(out)


def topic_table(s):
    """The entry of tables/pmt_topics.json (topic_questions.py) for this file, or None."""
    for t in json.load(open(os.path.join(HERE, "tables", "pmt_topics.json"), encoding="utf-8")):
        if t["file"] == s.get("file"):
            return t


def question_sections(s):
    """The bank's questions cut from this PDF, or for a PMT topic file the bank's questions it
    reprints, in the file's order, with their pages."""
    table = topic_table(s)
    if table:
        return [span(s, "question", f"第 {q['q']} 题", q["from"], q["to"], qid=q["id"], marks=q["marks"])
                for q in table["questions"]]
    con = sqlite3.connect(paths.DB)
    rows = con.execute("SELECT id, q, marks, qp_pages FROM questions WHERE qp_pdf = ? ORDER BY id",
                       (s["file"],)).fetchall()
    out = []
    for qid, q, marks, pages in rows:
        ps = [p + 1 for p in json.loads(pages or "[]")]
        if ps:
            out.append(span(s, "question", f"第 {q} 题", min(ps), max(ps), qid=qid, marks=marks))
    return out


ORDER = {"chapter": 0, "section": 1, "thinking_bigger": 2, "exam_practice": 2, "question": 1,
         "worked_example": 3, "checkpoint": 3}


def sort_sections(out):
    return sorted(out, key=lambda d: (d["from"], ORDER[d["kind"]], -d["to"]))


# ---- build ------------------------------------------------------------------

def build_one(s, images=True):
    outdir = os.path.join(SRC, *s["dir"].split("/"))
    pdf = pdf_path(s)
    if not os.path.exists(pdf):
        sys.exit(f"{s['id']}: 缺 {pdf}" + ("" if s.get("file") else
                                          "(原件不在 data/,见该目录 README.md 的下载地址)"))
    n = page_count(pdf)
    texts = ocr_pages(s, outdir)
    if s.get("book"):
        texts.update(book_pages(s))
    if images:
        render(pdf, outdir, s["id"], range(1, n + 1))
    pages = [{"pdf": no, "printed": printed(s, no), "text": texts.get(no, ""),
              "image": rel(os.path.join(outdir, "pages", s["id"], f"p{no:04d}.jpg"))}
             for no in range(1, n + 1)]
    with open(os.path.join(outdir, f"{s['id']}.pages.json"), "w", encoding="utf-8") as f:
        json.dump({"id": s["id"], "pages": pages}, f, ensure_ascii=False, indent=0)
    if s.get("table"):
        secs = workbook_sections(s)
    elif s["kind"] == "book":
        secs = book_sections(s, texts)
    elif s["kind"] == "notes":
        secs = notes_sections(s, texts, pdf)
    else:
        secs = question_sections(s)
    entry = {k: s.get(k) for k in ("id", "exam", "kind", "title", "added")}
    entry.update({
        "dir": "sources/" + s["dir"],
        "file": "sources/" + s["dir"] + "/" + s["file"] if s.get("file") else None,
        "pages": n,
        "printed_offset": s.get("printed_offset"),
        "pages_json": rel(os.path.join(outdir, f"{s['id']}.pages.json")),
        "no_text": [p["pdf"] for p in pages if not p["text"]],
        "sections": secs,
    })
    if s.get("book"):
        entry["textbook"] = s["book"]
    if topic_table(s):
        entry["tag"] = topic_table(s)["tag"]       # lib/db.tag_orders
    missing = [p["pdf"] for p in pages if not os.path.exists(os.path.join(paths.DATA, p["image"]))]
    print(f"{s['id']}: {n} 页，有文本 {n - len(entry['no_text'])} 页，分节 {len(secs)} 个"
          + (f",缺页图 {len(missing)} 张" if missing else ""))
    return entry


def build(ids=None, images=True):
    old = {e["id"]: e for e in json.load(open(INDEX, encoding="utf-8"))["sources"]} \
        if os.path.exists(INDEX) else {}
    out = []
    for s in conf():
        if ids and s["id"] not in ids:
            if s["id"] in old:
                out.append(old[s["id"]])
            continue
        out.append(build_one(s, images))
    write_index(out)


def write_index(out):
    with open(INDEX, "w", encoding="utf-8") as f:
        json.dump({"doc": "原始材料按页索引，由 pipeline/books/sources.py 生成;路径相对 data/",
                   "sources": out}, f, ensure_ascii=False, indent=1)
    print(f"-> {rel(INDEX)}  ({len(out)} 份)")


def sections():
    out = json.load(open(INDEX, encoding="utf-8"))["sources"]
    by_id = {s["id"]: s for s in conf()}
    for e in out:
        s = by_id.get(e["id"], {})
        if topic_table(s):
            e["sections"], e["tag"] = question_sections(s), topic_table(s)["tag"]
            print(f"{e['id']}: {len(e['sections'])} 题")
    write_index(out)


def check():
    """Every page has its image, every link in the text resolves, sections are in range."""
    idx = json.load(open(INDEX, encoding="utf-8"))["sources"]
    bad = 0
    for e in idx:
        pages = json.load(open(os.path.join(paths.DATA, e["pages_json"]), encoding="utf-8"))["pages"]
        for p in pages:
            if not os.path.exists(os.path.join(paths.DATA, p["image"])):
                print(f"{e['id']} p{p['pdf']}: 缺页图"); bad += 1
            for m in LINK.finditer(p["text"]):
                link = m.group(2) or m.group(5)
                if "://" not in link and not os.path.exists(os.path.join(paths.DATA, link)):
                    print(f"{e['id']} p{p['pdf']}: 图 {link} 不存在"); bad += 1
        for sec in e["sections"]:
            if not 1 <= sec["from"] <= sec["to"] <= e["pages"]:
                print(f"{e['id']}: 分节页码越界 {sec}"); bad += 1
    print(f"{len(idx)} 份材料，问题 {bad} 处")
    return bad


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["build", "sections", "check"])
    ap.add_argument("--id", action="append", help="只重建这几份(其余沿用 index.json 里的)")
    ap.add_argument("--no-images", action="store_true", help="不重画页图")
    a = ap.parse_args()
    if a.cmd == "build":
        build(a.id, not a.no_images)
    elif a.cmd == "sections":
        sections()
    else:
        sys.exit(1 if check() else 0)


if __name__ == "__main__":
    main()

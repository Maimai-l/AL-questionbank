#!/usr/bin/env python3
"""The Exam practice questions of the Edexcel IAL Physics Student Books 1 and 2, with the
mark schemes of the past papers they come from. `--book 2` for Student Book 2.

    python3 -I pipeline/books/ocr_book_pages.py ocr raw/textbooks/edx_ial_phy1.pdf ep_edx_ial_phy1 --from 43 --to 44
        (and so on for each Exam practice: raw/wph/ep_ocr.sh)
    python3 pipeline/fetch/fetch_pearson.py list --spec 2013
    python3 pipeline/fetch/fetch_pearson.py get --spec 2013 --units 1 2 --docs qp ms
    python3 -I pipeline/books/wph_exam_practice.py extract [--book 2]
    python3 pipeline/books/wph_exam_practice.py add [--book 2] [--write]

Book 1 (raw/textbooks/edx_ial_phy1.pdf, the clean scan; the annotated copy in
data/sources carries the user's handwriting) ends each of its eleven chapters 1A-4B
with two pages of "Exam practice", in two columns. The scan has no text layer, so the
pages are read by PaddleOCR-VL (ocr_book_pages.py, book id ep_edx_ial_phy1), whose
layout blocks give each paragraph, figure and right-aligned "[2]" a box. Their pages
are the Exam practice sections of data/sources/index.json, one PDF page earlier
(the annotated copy has one more page at the front). Book 2 (raw/textbooks/edx_ial_phy2.pdf,
a clean scan as well; book id ep_edx_ial_phy2) has them on the last two pages of its
thirteen chapters 5A-11B, and its questions are matched to units 4 and 5.

extract  reads the blocks of each page column by column (left, then right, each top
         to bottom). A question starts at a text block "N ..." (N in order) and ends at
         "(Total for Question N = n marks)", which may share a block with the next
         question's first line; such a block is cut between its lines. Each "[n]"
         box is put after the paragraph it stands beside. The crop of a question is
         its blocks' rows in each column it uses, stacked (150 dpi, 16-level grey,
         data/imgWPH/WPH_sb1_ch02_q01.png); figures and graphs are saved as
         data/imgWPH/fig/WPH_sb1_ch02_q01_01.jpg and linked from the text, tables
         kept as HTML. The question is then matched to the past papers of units 1
         and 2 (2013 specification, WPH01/WPH02, 2009-2019, and 2018 specification,
         WPH11/WPH12) by the words they share: the paper question with the highest
         Jaccard similarity, when it is at least MATCH (one-mark questions are not matched), gives the mark scheme
         (wph_papers.split_ms), the source and the paper's marks.
         Writes raw/book_questions/ep_edx_ial_phy1/questions.json.
add      writes the rows: id WPH_sb1_ch02_q01, series sb1, component = chapter, tags
         精选 + the book; topic_note names the source paper and question. Matched mark
         schemes' PDFs are copied to data/papers/. Dry run unless --write.
match    matches the rows already in the database again, after more papers were
         downloaded; needs neither the book nor its OCR. Dry run unless --write.
"""
import argparse, glob, json, os, re, shutil, sqlite3, sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from lib import db, paths, png16  # noqa: E402

IMG = os.path.join(paths.DATA, "imgWPH")


def use_book(n):
    """The names of Student Book n (1 or 2)."""
    global N, KEY, PDF, OCR, OUT, SERIES, YEAR, TITLE, TAGS, UNITS
    N, KEY, SERIES = n, f"edx_ial_phy{n}", f"sb{n}"
    PDF = os.path.join(paths.TEXTBOOKS, f"{KEY}.pdf")
    OCR = os.path.join(paths.RAW, "book_ocr", f"ep_{KEY}", "parts")
    OUT = os.path.join(paths.RAW, "book_questions", f"ep_{KEY}", "questions.json")
    YEAR = {1: 2018, 2: 2019}[n]
    TITLE = f"Pearson Edexcel International {'AS' if n == 1 else 'A Level'} Physics Student Book {n}"
    TAGS = ["精选", f"Edexcel IAL Student Book {n}"]
    UNITS = {1: "12", 2: "45"}[n]


use_book(1)
ZOOM = 150 / 72
PAD = 6                         # image px around a piece
MATCH = 0.6                     # least word overlap (Jaccard) for a past-paper question
# one-mark questions are not matched: their stems are short and generic, and where a stem
# does match a paper's the options differ (momentum: the paper's A is the book's B)
SKIP = {"header", "number", "doc_title", "footer_image", "header_image", "vision_footnote", "aside_text"}
QSTART = re.compile(r"^\s*(\d{1,2})\s+(?=\S)")
QTOTAL = re.compile(r"\(\s*Total\s+(?:marks\s+)?for\s+Question\s+(\d+)\s*=\s*(\d+)\s*marks?\s*\)", re.I)
MARK = re.compile(r"^\[\s*(\d{1,2})\s*\]$")
LABEL = re.compile(r"^(?:\*|\$\s*\^\{\*\}\s*\$)?\(\s*([a-h]|i{1,3}|iv|vi{0,3}|ix|x)\s*\)\s*")
# parts and marks read from the page itself, where neither reading adds up to the total
TARIFFS = {"WPH_sb2_ch02_q05": "a2 b3 c3 d2 e2", "WPH_sb2_ch06_q05": "a2 b3",
           "WPH_sb2_ch06_q06": "a i1 ii1 b2 c i1 ii2 iii2", "WPH_sb2_ch06_q08": "a1 b i1 ii2 iii1 iv2 c3",
           "WPH_sb2_ch06_q09": "a i3 ii3 b2", "WPH_sb2_ch10_q07": "a3 b6 c1 d5 e2", "WPH_sb2_ch10_q08": "a2 b3",
           "WPH_sb2_ch11_q05": "a2 b i2 ii3 iii2", "WPH_sb2_ch11_q06": "a2 b3 c3",
           "WPH_sb2_ch11_q07": "a1 b3 c1 d i2 ii5 iii2", "WPH_sb2_ch13_q05": "a2 b2",
           "WPH_sb2_ch13_q09": "a i1 ii2 iii1 iv1 b i2 ii1"}
WORD = re.compile(r"[a-z]{3,}|\d+(?:\.\d+)?")
STOP = set("the and for with that this which what from are was were has have its into not "
           "you your use show their there then than when how why".split())


def sections():
    """[(chapter, title, [pdf pages 1-based])] of the Exam practice sections of the book."""
    if N == 2:
        chs = json.load(open(os.path.join(paths.DATA, "books", KEY, "_index.json"), encoding="utf-8"))
        return [(c["chapter"], c["title"].split()[0], [c["page_to"] - 1, c["page_to"]])
                for c in chs if re.match(r"\d+[A-D] ", c["title"])]
    ix = json.load(open(os.path.join(paths.DATA, "sources", "index.json"), encoding="utf-8"))
    src = next(s for s in ix["sources"] if s["id"] == "edx_ial_phy1")
    chs = json.load(open(os.path.join(paths.DATA, "books", KEY, "_index.json"), encoding="utf-8"))
    out = []
    for sec in src["sections"]:
        if sec["kind"] != "exam_practice":
            continue
        pages = list(range(sec["from"] - 1, sec["to"]))          # annotated copy -> clean scan
        ch = next(c for c in chs if c["page_from"] <= pages[0] + 1 <= c["page_to"] + 1)
        out.append((ch["chapter"], sec["title"].replace(" Exam practice", ""), pages))
    return out


def ocr_pages():
    """{pdf page: (width, height, blocks)} from the saved API answers."""
    out = {}
    for f in sorted(glob.glob(os.path.join(OCR, "*", "_raw.jsonl"))):
        a = int(re.search(r"_p(\d{4})-\d{4}$", os.path.dirname(f)).group(1))
        k = 0
        for line in open(f, encoding="utf-8"):
            for pr in json.loads(line)["result"]["layoutParsingResults"]:
                r = pr["prunedResult"]
                out[a + k] = (r["width"], r["height"], r["parsing_res_list"])
                k += 1
    return out


def stream(pages, ocr):
    """The section's blocks in reading order: [(page, col, x0, y0, x1, y1, label, text)]."""
    items = []
    for p in pages:
        w, h, blocks = ocr[p]
        cols = ([], [])
        for b in blocks:
            if b["block_label"] in SKIP:
                continue
            x0, y0, x1, y1 = b["block_bbox"]
            t = (b.get("block_content") or "").strip()
            if b["block_label"] == "footer" and not QTOTAL.search(t):
                continue
            cols[0 if (x0 + x1) / 2 < w / 2 else 1].append((p, 0 if (x0 + x1) / 2 < w / 2 else 1,
                                                             x0, y0, x1, y1, b["block_label"], t))
        for c in cols:
            items += sorted(c, key=lambda r: (r[3], r[2]))
    # the first question of the right column read into the last block of the left one (its own
    # block is then empty): back to its place
    for i in range(len(items) - 1):
        lines, nxt = items[i][7].split("\n"), items[i + 1]
        if (len(lines) > 1 and items[i][6] == nxt[6] == "text" and not nxt[7] and nxt[1] != items[i][1]
                and re.search(r"\[\d+\]\s*$", lines[-2]) and QSTART.match(lines[-1])):
            items[i] = (*items[i][:7], "\n".join(lines[:-1]))
            items[i + 1] = (*nxt[:7], lines[-1])
    # a block that holds the end of one question and the start of the next is cut between
    # its lines (the cut's height in proportion)
    out = []
    for it in items:
        p, c, x0, y0, x1, y1, lab, t = it
        lines = t.split("\n")
        cut = next((k for k in range(1, len(lines)) if QTOTAL.search(lines[k - 1])
                    and QSTART.match(lines[k])), None)
        if lab == "text" and cut:
            ym = y0 + (y1 - y0) * cut / len(lines)
            gap = PAD + 4                         # keep the other line's ink out of the crop
            out.append((p, c, x0, y0, x1, ym - gap, lab, "\n".join(lines[:cut])))
            out.append((p, c, x0, ym + gap, x1, y1, lab, "\n".join(lines[cut:])))
        else:
            out.append(it)
    return out


def segment(items):
    """[(n, total, [items])] in order; items outside any question are dropped. A question
    ends at "(Total for Question ...)" or, where the OCR has dropped that line, where the
    next question starts (total None). Where it has dropped the number itself, the question
    is what lies between the last end (or the "[Note: ...]") and its own Total line."""
    qs, cur, expect, loose = [], None, 1, []
    for it in items:
        t = it[7]
        m = QSTART.match(t)
        if it[6] == "text" and m and int(m.group(1)) == expect:
            if cur:
                qs.append(tuple(cur))
            cur = [expect, None, []]
            expect += 1
        e = QTOTAL.search(t)
        if cur is None:
            loose = [] if t.startswith("[Note") else loose + [it]
            if not (e and int(e.group(1)) == expect and len(loose) > 1):
                continue
            cur, loose = [expect, None, loose[:-1]], []
            expect += 1
        cur[2].append(it)
        if e:
            cur[1] = int(e.group(2))
            qs.append(tuple(cur))
            cur, loose = None, []
    if cur:
        qs.append(tuple(cur))
    return qs


def book_tokens(ch):
    """{n: (tokens, total)} of the chapter's Exam practice in the textbook's own OCR
    (data/books/, a separate reading of the same pages), whose "[n]" marks are
    often where this reading lost them."""
    chs = json.load(open(os.path.join(paths.DATA, "books", KEY, "_index.json"), encoding="utf-8"))
    f = next(c["file"] for c in chs if c["chapter"] == ch)
    t = open(os.path.join(paths.DATA, "books", KEY, f), encoding="utf-8").read()
    k = t.upper().find("EXAM PRACTICE")
    if k < 0:
        return {}
    out, n, lines = {}, 0, []
    for line in t[k:].split("\n"):
        line = re.sub(r"^#+\s*|\*\*", "", line).strip()
        m = QSTART.match(line)
        if m and int(m.group(1)) == n + 1:
            n, lines = n + 1, []
            line = line[m.end():]
        if not n:
            continue
        lines.append(line)
        e = QTOTAL.search(line)
        if e:
            toks = []
            for l in lines:
                s2 = l
                while (mm := LABEL.match(s2)):
                    toks.append(("label", mm.group(1)))
                    s2 = s2[mm.end():]
                toks += [("marks", int(v)) for v in re.findall(r"\[\s*(\d{1,2})\s*\]", QTOTAL.sub("", l))]
            out[n] = (toks, int(e.group(2)))
    return out


def columns(ocr):
    """{(page, col): (x0, x1)}: the extent of each column's blocks."""
    out = {}
    for p, (w, h, blocks) in ocr.items():
        for b in blocks:
            if b["block_label"] in SKIP or b["block_label"] == "doc_title":
                continue
            x0, y0, x1, y1 = b["block_bbox"]
            if x1 - x0 > 0.6 * w:
                continue
            c = 0 if (x0 + x1) / 2 < w / 2 else 1
            a, z = out.get((p, c), (x0, x1))
            out[(p, c)] = (min(a, x0), max(z, x1))
    return out


def render(doc, ocr, cols, items, path):
    """The question's rows in each (page, column) it uses, stacked, as a 16-level PNG."""
    import pymupdf
    groups = []
    for it in items:
        key = (it[0], it[1])
        if groups and groups[-1][0] == key:
            groups[-1][1].append(it)
        else:
            groups.append((key, [it]))
    tiles = []
    for (p, c), its in groups:
        w, h, _ = ocr[p]
        page = doc[p - 1]
        k = page.rect.width / w
        x0, x1 = cols[(p, c)]
        y0, y1 = min(i[3] for i in its), max(i[5] for i in its)
        clip = pymupdf.Rect((x0 - PAD) * k, (y0 - PAD) * k, (x1 + PAD) * k, (y1 + PAD) * k) & page.rect
        tiles.append(page.get_pixmap(matrix=pymupdf.Matrix(ZOOM, ZOOM), alpha=False,
                                     colorspace=pymupdf.csGRAY, clip=clip))
    gap = int(12 * ZOOM)
    wd, ht = max(t.width for t in tiles), sum(t.height for t in tiles) + gap * (len(tiles) - 1)
    out = pymupdf.Pixmap(pymupdf.csGRAY, pymupdf.IRect(0, 0, wd, ht), False)
    out.clear_with(255)
    y = 0
    for t in tiles:
        t.set_origin(0, y)
        out.copy(t, t.irect)
        y += t.height + gap
    png16.save_pixmap(out, path)
    return [p for (p, c), _ in groups]


def figure(doc, ocr, it, path):
    import pymupdf
    p, c, x0, y0, x1, y1 = it[:6]
    w, h, _ = ocr[p]
    page = doc[p - 1]
    k = page.rect.width / w
    pix = page.get_pixmap(matrix=pymupdf.Matrix(ZOOM, ZOOM), alpha=False,
                          clip=pymupdf.Rect(x0 * k, y0 * k, x1 * k, y1 * k) & page.rect)
    pix.save(path, jpg_quality=80)
    return round(100 * (x1 - x0) / w)


def text_of(doc, ocr, qid, n, items):
    """The question as markdown (figures linked), its tokens [("label", "a"), ("marks", 2)]
    and whether it has a figure."""
    paras, toks, nfig = [], [], 0
    for it in items:
        lab, t = it[6], it[7]
        if lab in ("image", "chart"):
            nfig += 1
            name = f"{qid}_{nfig:02d}.jpg"
            pc = figure(doc, ocr, it, os.path.join(IMG, "fig", name))
            paras.append(f'<div style="text-align: center;"><img src="imgWPH/fig/{name}" alt="Image" '
                         f'width="{pc}%" /></div>')
            continue
        if MARK.match(t) and lab in ("formula_number", "text"):
            v = int(MARK.match(t).group(1))
            toks.append(("marks", v))
            if paras:
                paras[-1] = paras[-1].rstrip() + f" [{v}]"
            continue
        if lab == "display_formula":
            paras.append(t)
            continue
        if not t:
            continue
        for line in t.split("\n"):
            s = QSTART.sub("", line, count=1) if not toks and not paras else line
            while (m := LABEL.match(s)):
                toks.append(("label", m.group(1)))
                s = s[m.end():]
            for v in re.findall(r"\[\s*(\d{1,2})\s*\]\s*$", line):
                toks.append(("marks", int(v)))
        paras.append(t)
    body = "\n\n".join(paras)
    body = QSTART.sub("", body, count=1)
    return body.strip(), toks, nfig > 0


def options(body):
    opts = {}
    for line in body.split("\n"):
        m = re.match(r"^\s*([A-D])\s+(.+)$", line.strip())
        if m:
            opts[m.group(1)] = m.group(2).strip()
    return opts if set(opts) == set("ABCD") else None


def words(t):
    t = re.sub(r"<[^>]+>|\\[a-z]+|[{}$^_]", " ", (t or "").lower())
    return {w for w in WORD.findall(t) if w not in STOP}


def paper_text(path):
    """{n: (text, total)} of a question paper from its text layer: what lies between one
    "(Total for Question ...)" and the next (any page size or layout; for matching only)."""
    import pymupdf
    from pipeline.split.wph_papers import decode
    t = "\n".join(p.get_text() for p in pymupdf.open(path))
    if "\x03" in t:
        t = decode(t)
    t = "\n".join(l for l in t.split("\n")
                  if not re.search(r"DO NOT WRITE|^\s*\*[A-Z0-9]+\*\s*$|^\s*Turn over|^\s*\d{1,2}\s*$|\.{6,}", l))
    out, at = {}, 0
    for e in QTOTAL.finditer(t):
        out[int(e.group(1))] = (t[at:e.start()], int(e.group(2)))
        at = e.end()
    return out


def paper_questions(f):
    """The questions of one paper that have a mark scheme, and a message."""
    from pipeline.split import wph_papers as wp
    name = os.path.basename(f)
    ms = os.path.join(paths.RAW, "wph", "ms", name.replace("_qp_", "_ms_"))
    if not os.path.exists(ms):
        return [], None
    try:
        scheme = wp.split_ms(ms)
    except Exception as e:                       # noqa: BLE001  a few old layouts
        return [], f"  跳过 {name}: {e}"
    try:                                         # the 2011-2019 layouts: the cleaner text
        qs = {q["n"]: (q["text"], q["total"]) for q in wp.split_qp(f, name[-5])[1]}
    except Exception:                            # noqa: BLE001
        qs = {}
    if len(qs) < 5:                              # 2009-2010 (A3 pages) and a few others
        qs = paper_text(f)
    return [{"paper": name[:-4].replace("_qp_", "_"), "qp": name, "ms_pdf": os.path.basename(ms), "n": n,
             "total": total, "words": words(text), "ms": scheme[n], "agree": scheme[n]["total"] in (None, total)}
            for n, (text, total) in qs.items() if n in scheme], None


def past_questions():
    """Questions of the units' papers (UNITS) that have a mark scheme: [{paper, n, words, total, ms}]."""
    from multiprocessing import Pool
    out = []
    with Pool(max(1, (os.cpu_count() or 2) - 1)) as pool:
        files = sorted(glob.glob(os.path.join(paths.RAW, "wph", "qp", f"WPH_*_qp_[01][{UNITS}]*.pdf")))
        for qs, note in pool.imap(paper_questions, files):
            out += qs
            if note:
                print(note)
    return out


def extract():
    import pymupdf
    from pipeline.split import wph_papers as wp
    from pipeline.split.wph_papers import parts_of
    doc = pymupdf.open(PDF)
    ocr = ocr_pages()
    cols = columns(ocr)
    past = past_questions()
    print(f"真题 {len(past)} 题(有评分方案)用于匹配")
    os.makedirs(os.path.join(IMG, "fig"), exist_ok=True)
    out, problems = [], []
    for ch, title, pages in sections():
        missing = [p for p in pages if p not in ocr]
        if missing:
            problems.append(f"{title}: 第 {missing} 页没有 OCR")
            continue
        qs = segment(stream(pages, ocr))
        other = book_tokens(ch)
        for n, total, items in qs:
            qid = f"WPH_{SERIES}_ch{ch:02d}_q{n:02d}"
            used = render(doc, ocr, cols, items, os.path.join(IMG, qid + ".png"))
            body, toks, fig = text_of(doc, ocr, qid, n, items)
            o_toks, o_total = other.get(n, ([], None))
            if qid in TARIFFS:
                toks = []
                for lab, mk in re.findall(r"([a-z]+)(\d*)", TARIFFS[qid]):
                    toks += [("label", lab)] + ([("marks", int(mk))] if mk else [])
            total = total or o_total
            # the parts and marks from whichever reading adds up to the total
            labels, marks = None, None
            for tk in (toks, o_toks):
                lb, mk = parts_of(n, tk)
                if lb and total and sum(mk) == total:
                    labels, marks = lb, mk
                    break
            if total is None and not labels and options(body):
                total = 1
            if total is None:
                problems.append(f"{qid}: 两次 OCR 都没有读到总分")
                continue
            if not labels:
                lb, mk = parts_of(n, toks)
                if lb:
                    problems.append(f"{qid}: 小问分值合计 {sum(mk)} ≠ {total},只记总分")
                labels, marks = [], [total]
            if any(QTOTAL.search(i[7]) for i in items):
                pass
            else:
                problems.append(f"{qid}: OCR 漏了 Total 行，题末按下一题题号截")
            opts = options(body) if total == 1 and not labels else None
            best, score = best_match(body, past)
            rec = {"id": qid, "chapter": ch, "section": title, "q": n, "marks": total,
                   "parts": [l.replace(str(n), "", 1) for l in labels] if labels else [],
                   "labels": labels, "marks_parts": marks, "text": body, "has_diagram": fig,
                   "options": opts, "pages": used, "image": f"imgWPH/{qid}.png",
                   "match": None, "score": round(score, 2)}
            if best and score >= MATCH and total > 1:
                rec["match"] = match_of(best, score)
            out.append(rec)
        print(f"{title}: {len(qs)} 题")
    for p in problems:
        print(p)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump({"pdf": os.path.basename(PDF), "questions": out}, open(OUT, "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    got = sum(1 for r in out if r["match"])
    print(f"共 {len(out)} 题，对上原卷 {got} 题 -> {OUT}")


def best_match(body, past):
    """(paper question, similarity): of equally similar questions (a paper and its replacement
    share some), one whose mark scheme has the question's total."""
    w = words(body)
    score = lambda q: len(w & q["words"]) / max(1, len(w | q["words"]))      # noqa: E731
    best = max(past, key=lambda q: (score(q), q["agree"]), default=None)
    return best, score(best) if best else 0


def match_of(best, score):
    from pipeline.split import wph_papers as wp
    m = best["ms"]
    return {"paper": best["paper"], "n": best["n"], "total": best["total"], "ms_pdf": best["ms_pdf"],
            "answer": m["answer"], "ms_text": wp.scheme_text(m), "best_score": round(score, 2)}


def session(paper):
    """'WPH_s16_01' -> ('WPH01', 'June 2016'); before 2014 and with "g" the UK's 6PH01, "r" its paper 1R."""
    m = re.match(r"WPH_([jso])(\d\d)_(\d)(\d)([gr]?)", paper)
    month = {"j": "January", "s": "June", "o": "October"}[m.group(1)]
    uk = m.group(3) == "0" and (m.group(5) or m.group(2) < "14")
    code = f"{'6PH' if uk else 'WPH'}{m.group(3)}{m.group(4)}" + ("/01R" if m.group(5) == "r" else "")
    return code, f"{month} 20{m.group(2)}"


def source_fields(r, mcq):
    """topic_note and the mark-scheme columns of a question from its match."""
    mt = r["match"]
    note = f"Student Book {N} {r['section']} Exam practice 第 {r['q']} 题"
    if not mt:
        return note, {"ms_text": None, "ms_total": None, "totals_agree": None, "ms_quality": "missing",
                      "ms_pdf": None, "answer": None}
    code, when = session(mt["paper"])
    note += f";出处 {code} {when} 第 {mt['n']} 题(相似度 {mt['best_score']:.2f})"
    agree = mt["total"] == r["marks"]
    # the scheme's rows numbered as in the book ("18(a)" -> "5(a)"), so that its parts
    # line up with the book's (split_parts.py); the paper's number is in topic_note
    text = re.sub(rf"(?m)^{mt['n']}(?=\(|\s)", str(r["q"]), mt["ms_text"])
    return note, {"ms_text": text, "ms_total": mt["total"], "totals_agree": int(agree),
                  "ms_quality": "ok" if agree else "partial", "ms_pdf": mt["ms_pdf"],
                  "answer": mt["answer"] if mcq else None}


def parts_from_text(n, text):
    """Labels and marks from a reviewed question_latex, for a question whose OCR gave only the total."""
    from pipeline.split.wph_papers import parts_of
    toks = []
    for ln in text.split("\n"):
        ln = re.sub(rf"^\s*{n}\s+(?=\()", "", ln.strip())
        while LABEL.match(ln):
            toks.append(("label", LABEL.match(ln).group(1)))
            ln = ln[LABEL.match(ln).end():]
        toks += [("marks", int(v)) for v in re.findall(r"\[(\d{1,2})\]\s*$", ln)]
    return parts_of(n, toks)


def rematch(write):
    """Match the book's rows already in the database again (new papers, or a paper replaced), from
    their text: no book PDF or OCR needed. A question whose source changes loses its ms_latex.
    Also fills in the parts of the questions that had only a total, now that the text is reviewed."""
    past = past_questions()
    con = db.connect()
    print(f"真题 {len(past)} 题(有评分方案)用于匹配")
    changed = []
    for r in con.execute("SELECT * FROM questions WHERE series = ? ORDER BY id", (SERIES,)).fetchall():
        if (r["marks"] or 0) <= 1:
            continue
        best, score = best_match(r["question_latex"], past)
        rec = {"section": re.search(r"Student Book \d (\w+) Exam", r["topic_note"]).group(1), "q": r["q"],
               "marks": r["marks"], "match": match_of(best, score) if score >= MATCH else None}
        note, ms = source_fields(rec, r["qtype"] == "mcq")
        old = re.search(r"出处 (.*?)\(", r["topic_note"] or "")
        new = re.search(r"出处 (.*?)\(", note)
        a, b = words(ms["ms_text"]), words(r["ms_text"])      # the same scheme, whatever the parser made of it
        same = ms["ms_pdf"] == r["ms_pdf"] and len(a & b) >= 0.6 * len(a | b)
        if not same:
            changed.append(r["id"])
            print(f"{r['id']} {r['marks']} 分: {old and old.group(1)} -> {new and new.group(1)} "
                  f"({score:.2f},{rec['match'] and rec['match']['total']} 分)")
            ms["ms_latex"] = None
        else:
            ms = {}
        labels, marks = parts_from_text(r["q"], r["question_latex"]) if len(json.loads(r["marks_parts"])) == 1 else (None, None)
        if labels and marks != json.loads(r["marks_parts"]) and sum(marks) == r["marks"]:
            print(f"{r['id']}: 小问 {labels} {marks}")
            ms |= {"parts": json.dumps(labels), "marks_parts": json.dumps(marks)}
        if write:
            ms["topic_note"] = note
            con.execute(f"UPDATE questions SET {', '.join(k + ' = ?' for k in ms)} WHERE id = ?",
                        [*ms.values(), r["id"]])
            if "ms_text" in ms:
                con.execute("UPDATE q_fts SET ms_text = ? WHERE id = ?", (ms["ms_text"], r["id"]))
            if ms.get("ms_pdf"):
                shutil.copy(os.path.join(paths.RAW, "wph", "ms", ms["ms_pdf"]), os.path.join(paths.PAPERS, ms["ms_pdf"]))
    con.commit()
    print(f"评分方案有变 {len(changed)} 题" + ("" if write else ";未写入,加 --write 写入"))


def rows_for(data):
    chs = {c["chapter"]: c["title"] for c in json.load(open(
        os.path.join(paths.DATA, "books", KEY, "_index.json"), encoding="utf-8"))}
    rows = []
    for r in data["questions"]:
        mt = r["match"]
        mcq = bool(r["options"]) or (r["marks"] == 1 and not r["parts"] and bool(mt and mt["answer"]))
        note, ms = source_fields(r, mcq)
        rows.append({
            "id": r["id"], "syllabus": "WPH", "component": str(r["chapter"]),
            "component_name": chs.get(r["chapter"]), "paper": f"WPH/{r['chapter']}", "variant": "",
            "year": YEAR, "month": 0, "session": TITLE, "series": SERIES, "q": r["q"],
            "parts": json.dumps(r["labels"]) if r["labels"] else None,
            "marks": r["marks"], "marks_parts": json.dumps(r["marks_parts"]),
            "topic_note": note, "question_text": r["text"], "question_latex": r["text"],
            "q_quality": "ok", "image": r["image"], "qp_pdf": f"{KEY}.pdf",
            "qp_pages": json.dumps([p - 1 for p in r["pages"]]), "has_diagram": int(r["has_diagram"]),
            "qtype": "mcq" if mcq else None,
            "options": json.dumps(sorted(r["options"]) if r["options"] else list("ABCD")) if mcq else None,
            "option_texts": json.dumps(r["options"], ensure_ascii=False) if mcq and r["options"] else None,
            "mark_codes": "[]" if mt else None, "tags": json.dumps(TAGS, ensure_ascii=False), **ms})
    return rows


def add(write):
    data = json.load(open(OUT, encoding="utf-8"))
    rows = rows_for(data)
    con = db.connect()
    pattern = f"WPH\\_{SERIES}\\_%"
    old = con.execute("SELECT COUNT(*) FROM questions WHERE id LIKE ? ESCAPE '\\'", (pattern,)).fetchone()[0]
    got = sum(1 for r in rows if r["ms_text"])
    print(f"{len(rows)} 题(库里已有 {old} 题，将替换);有原卷评分方案 {got} 题，"
          f"其中分值与原卷一致 {sum(1 for r in rows if r['totals_agree'])} 题")
    if not write:
        print("未写入;加 --write 写入")
        return
    db.ensure_tags(con)
    con.execute("DELETE FROM questions WHERE id LIKE ? ESCAPE '\\'", (pattern,))
    con.execute("DELETE FROM q_fts WHERE id LIKE ? ESCAPE '\\'", (pattern,))
    cols = list(rows[0])
    con.executemany(f"INSERT INTO questions ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                    [[r[c] for c in cols] for r in rows])
    con.executemany("INSERT INTO q_fts (id, question_text, ms_text, topic_name) VALUES (?, ?, ?, ?)",
                    [(r["id"], r["question_text"], r["ms_text"], r.get("topic_name")) for r in rows])
    con.commit()
    for name in {r["ms_pdf"] for r in rows if r["ms_pdf"]}:
        shutil.copy(os.path.join(paths.RAW, "wph", "ms", name), os.path.join(paths.PAPERS, name))
    print(f"写入 {len(rows)} 题;主题由 pipeline/tags/wph_topics.py questions --write 按章标注")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["extract", "add", "match"])
    ap.add_argument("--book", type=int, choices=[1, 2], default=1)
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    use_book(a.book)
    {"extract": extract, "add": lambda: add(a.write), "match": lambda: rematch(a.write)}[a.cmd]()


if __name__ == "__main__":
    main()

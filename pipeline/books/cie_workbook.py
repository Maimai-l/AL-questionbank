#!/usr/bin/env python3
"""The exam-style questions and the exercises of the Cambridge 9702 Physics Workbook (Sang & Jones).

    python3 -I pipeline/books/ocr_book_pages.py ocr raw/textbooks/cie_phy_wb.pdf cie_phy_wb --from 1 --to 289 --chunk 73
    python3 -I pipeline/books/cie_workbook.py patch-pdf
    python3 -I pipeline/books/ocr_book_pages.py ocr raw/book_questions/cie_phy_wb/cie_phy_wb_patch.pdf cie_phy_wb_patch --from 1 --to 1
    python3 -I pipeline/books/cie_workbook.py extract [--exercises]
    python3 pipeline/books/cie_workbook.py add [--exercises] --write
    python3 pipeline/text/split_parts.py --syllabus 9702 --write

"Physics for Cambridge International AS & A Level Workbook" (David Sang, Graham Jones,
Cambridge University Press, 2020; for the 2022 syllabus) is a 289-page scan without a
text layer (raw/textbooks/cie_phy_wb.pdf, the user's copy; book page n is PDF page
n + 11). Each of its 31 chapters and the two practical-skills chapters P1, P2 has
exercises (no marks) and ends with "EXAM-STYLE QUESTIONS" in a shaded box: questions
numbered 1, 2, ..., parts "a", "b", "i", "ii" at the start of a line, marks "[2]" at
the right of the box and "[Total: 9]" under each question. A sidebar to the right of
the box (COMMAND WORDS, TIP) is not part of the questions. The book prints no answers.

patch-pdf  finds the tall text blocks the OCR left (nearly) empty on the exam-style
         pages and puts each area alone on a page of PATCH_PDF for a second reading;
         ocr_pages() then uses that reading's blocks for the area.
extract  reads PaddleOCR-VL's layout blocks of each chapter's exam-style pages
         (ocr_book_pages.py, book id cie_phy_wb) top to bottom, from the
         EXAM-STYLE QUESTIONS heading to the chapter's last page, leaving out the
         sidebar (blocks from SIDEBAR of the page width rightwards, but for marks), a
         block of several lines cut into its lines. The OCR reads about a quarter of the
         "[n]", so the marks are read from the page image (scan_marks): on each row whose
         ink reaches the box's right edge, the glyphs from "]" back to "[", the digits
         recognised by templates from the "[n]" the OCR did read. A block's lines take the
         printed lines of the page image by their lengths (lines_of). A question starts at
         a text block "N ..." (N in order), or where the OCR lost the number, at the text
         after a "[Total]", and ends at "[Total: n]". A part label is taken only when it
         is the next one expected (Labels; also the plain cases of a lost label: see
         there and text_of), so that a line that happens to begin with "a" is not a part.
         Each "[n]" goes after the line beside it. The crop of a question is its rows on each page, stacked
         (150 dpi, 16-level grey, data/img9702/9702_pwb_ch01_q01.png); figures are saved
         as data/img9702/fig/9702_pwb_ch01_q01_01.jpg and linked from the text, which
         writes the labels as "(a)", "(i)" like the papers. The parts and marks are those
         of the image's marks where each lowest-level part has one and they add up to the
         total, else of the OCR's; where neither does, only the total is recorded. Writes
         raw/book_questions/cie_phy_wb/questions.json and the chapter table
         pipeline/books/tables/cie_phy_wb.json (for sources.py).
extract --exercises  the exercises "Exercise 9.1 <title>" before the exam-style questions:
         the same block stream from the chapter's first page to that heading, plus the
         sidebar figures (placed beside their text, cropped as a tile of their own). A
         question runs from "N ..." (or a line with a number in front that the OCR lost,
         lost_number; or a margin number read as aside_text) to the next; the exercise's
         opening text goes with question 1; an exercise with no numbered question is one.
         No marks. Writes raw/book_questions/cie_phy_wb/exercises.json and the crops
         data/img9702/9702_pwb_ch09_x1_q01.png.
add      writes the rows: id 9702_pwb_ch01_q01 (chP1, chP2 for the practical chapters),
         series pwb, component 2 for the AS chapters (1-15, P1) and 4 for the A Level
         ones (16-31, P2), tags 精选 + the workbook. The topic is the chapter's syllabus
         section(s) (CHAPTERS); where a chapter covers more than one, physics_topics'
         classifier chooses among them, and the subtopic is the syllabus model's best
         inside the section (topic_source 'workbook', which physics_topics.py leaves
         alone). No mark scheme. With --exercises the exercises' rows: id
         9702_pwb_ch09_x1_q03 (exercise 9.1, question 3), no marks, tags + "练习册 Exercise",
         the exercise's number and title in topic_note. Dry run unless --write.
"""
import argparse, collections, glob, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from lib import db, paths, png16  # noqa: E402

BOOK = "cie_phy_wb"
PDF = os.path.join(paths.TEXTBOOKS, f"{BOOK}.pdf")
OCR = os.path.join(paths.RAW, "book_ocr", BOOK, "parts")
OUT = os.path.join(paths.RAW, "book_questions", BOOK, "questions.json")
TABLE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tables", f"{BOOK}.json")
IMG = os.path.join(paths.DATA, "img9702")
SERIES, YEAR = "pwb", 2020
TITLE = "Physics for Cambridge International AS & A Level Workbook"
TAGS = ["精选", "CIE Physics 练习册"]
OFFSET = 11                     # PDF page = book page + OFFSET
ZOOM = 150 / 72
PAD = 6
SIDEBAR = 0.70                  # blocks starting this far right (of the page width) are the sidebar
GH, GW = 20, 12                 # size of a normalised digit
BRACKET = 4                     # px width of "[" (bar and arms) at this scale
PATCH_BOOK = f"{BOOK}_patch"
PATCH_PDF = os.path.join(paths.RAW, "book_questions", BOOK, f"{PATCH_BOOK}.pdf")
PATCH_MAP = os.path.join(paths.RAW, "book_questions", BOOK, f"{PATCH_BOOK}.json")
S = 2                           # page images for the marks at S times the OCR's scale (the scan's own)
INK = 128                       # grey level below which a pixel is ink
BOX = 0.3                       # share of light-grey rows that marks a column of the shaded box
# (code, title, first book page, syllabus sections in order of weight)
CHAPTERS = [
    ("01", "Kinematics: describing motion", 1, ["2", "1"]),
    ("02", "Accelerated motion", 8, ["2"]),
    ("03", "Dynamics: explaining motion", 16, ["3"]),
    ("04", "Forces: vectors and moments", 23, ["4", "1"]),
    ("05", "Work, energy and power", 30, ["5"]),
    ("06", "Momentum", 38, ["3"]),
    ("07", "Matter and materials", 44, ["6", "4"]),
    ("08", "Electric current, potential difference and resistance", 50, ["9"]),
    ("09", "Kirchhoff's laws", 56, ["10"]),
    ("10", "Resistance and resistivity", 64, ["9"]),
    ("11", "Practical circuits", 71, ["10"]),
    ("12", "Waves", 81, ["7"]),
    ("13", "Superposition of waves", 91, ["8"]),
    ("14", "Stationary waves", 101, ["8"]),
    ("15", "Atomic structure and particle physics", 112, ["11"]),
    ("P1", "Practical skills at AS Level", 122, ["1"]),
    ("16", "Circular motion", 133, ["12"]),
    ("17", "Gravitational fields", 141, ["13"]),
    ("18", "Oscillations", 151, ["17"]),
    ("19", "Thermal physics", 163, ["16", "14"]),
    ("20", "Ideal gases", 174, ["15"]),
    ("21", "Uniform electric fields", 180, ["18"]),
    ("22", "Coulomb's law", 185, ["18"]),
    ("23", "Capacitance", 193, ["19"]),
    ("24", "Magnetic fields and electromagnetism", 203, ["20"]),
    ("25", "Motion of charged particles", 209, ["20"]),
    ("26", "Electromagnetic induction", 220, ["20"]),
    ("27", "Alternating currents", 228, ["21"]),
    ("28", "Quantum physics", 234, ["22"]),
    ("29", "Nuclear physics", 242, ["23"]),
    ("30", "Medical imaging", 250, ["24"]),
    ("31", "Astronomy and cosmology", 259, ["25"]),
    ("P2", "Practical skills at A Level", 265, ["1"]),
]
GLOSSARY = 272
A_LEVEL = {c for c, *_ in CHAPTERS[16:]}
SKIP = {"header", "doc_title", "footer_image", "header_image", "vision_footnote", "aside_text"}
QSTART = re.compile(r"^\s*(\d{1,2})\s+(?=\S)")
TOTAL = re.compile(r"\[\s*Total\s*[:;]?\s*(\d{1,2})\s*\]", re.I)
MARK = re.compile(r"^\[\s*(\d{1,2})\s*\]$")
LABEL = re.compile(r"^(?:\(\s*)?([a-h]|i{1,4}|iv|vi{0,3}|ix)(?:\s*\))?\s+(?=\S)")
ROMAN = ["i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix"]
# OCR text checked against the page and corrected by hand: {id: [(old, new)]}
TEXT_FIXES = {
    "9702_pwb_ch22_q02": [(r"$ (e = 1.6 \times 10^{-19} $ C $", r"($ e = 1.6 \times 10^{-19} $ C)")],
}


def pdf_range(i):
    """First and last PDF page of chapter i (CHAPTERS index)."""
    a = CHAPTERS[i][2] + OFFSET
    z = (CHAPTERS[i + 1][2] if i + 1 < len(CHAPTERS) else GLOSSARY) + OFFSET - 1
    return a, z


def read_parts(folder):
    """[(width, height, blocks)] of the pages of the saved API answers under folder, in order."""
    out = []
    for f in sorted(glob.glob(os.path.join(folder, "*", "_raw.jsonl"))):
        for line in open(f, encoding="utf-8"):
            for pr in json.loads(line)["result"]["layoutParsingResults"]:
                r = pr["prunedResult"]
                out.append((r["width"], r["height"], r["parsing_res_list"]))
    return out


def ocr_pages():
    """{pdf page: (width, height, blocks)} from the saved API answers, with the blocks the
    first reading lost (a tall block with next to no text: see degenerate) replaced by those
    of the second reading of that area (PATCH_PDF)."""
    out = {}
    for f in sorted(glob.glob(os.path.join(OCR, "*", "_raw.jsonl"))):
        a = int(re.search(r"_p(\d{4})-\d{4}$", os.path.dirname(f)).group(1))
        k = 0
        for line in open(f, encoding="utf-8"):
            for pr in json.loads(line)["result"]["layoutParsingResults"]:
                r = pr["prunedResult"]
                out[a + k] = (r["width"], r["height"], r["parsing_res_list"])
                k += 1
    if os.path.exists(PATCH_MAP):
        patches = json.load(open(PATCH_MAP))
        got = read_parts(os.path.join(paths.RAW, "book_ocr", PATCH_BOOK, "parts"))
        for (p, x0, y0, x1, y1), (pw, ph, blocks) in zip(patches, got):
            w, h, old = out[p]
            k = (x1 - x0) / pw
            keep = [b for b in old if not (x0 - 2 <= b["block_bbox"][0] and b["block_bbox"][2] <= x1 + 2
                                           and y0 - 2 <= b["block_bbox"][1] and b["block_bbox"][3] <= y1 + 2)]
            new = [dict(b, block_bbox=[x0 + b["block_bbox"][0] * k, y0 + b["block_bbox"][1] * k,
                                       x0 + b["block_bbox"][2] * k, y0 + b["block_bbox"][3] * k]) for b in blocks]
            out[p] = (w, h, keep + new)
    return out


def degenerate(ocr, pages):
    """[(page, x0, y0, x1, y1)] of the tall text blocks the OCR left (nearly) empty."""
    out = []
    for p in pages:
        w, h, blocks = ocr[p]
        for b in blocks:
            x0, y0, x1, y1 = b["block_bbox"]
            t = b.get("block_content") or ""
            if b["block_label"] in ("text", "content") and y1 - y0 > 120 and len(t) < (y1 - y0) / 4 \
                    and x0 < SIDEBAR * w:
                out.append((p, x0 - 6, y0 - 6, x1 + 6, y1 + 6))
    return out


def patch_pdf():
    """PATCH_PDF: one page for each block the OCR left empty, the area of the page alone,
    for a second reading (ocr_book_pages.py ocr PATCH_PDF PATCH_BOOK)."""
    import pymupdf
    doc = pymupdf.open(PDF)
    if os.path.exists(PATCH_MAP):
        os.remove(PATCH_MAP)
    ocr = ocr_pages()
    areas = degenerate(ocr, exam_page_list(ocr)[0])
    out = pymupdf.open()
    for p, x0, y0, x1, y1 in areas:
        w = ocr[p][0]
        page = doc[p - 1]
        k = page.rect.width / w
        clip = pymupdf.Rect(x0 * k, y0 * k, x1 * k, y1 * k)
        np_ = out.new_page(width=clip.width, height=clip.height)
        np_.show_pdf_page(np_.rect, doc, p - 1, clip=clip)
    out.save(PATCH_PDF)
    json.dump(areas, open(PATCH_MAP, "w"))
    print(f"{len(areas)} 处 -> {PATCH_PDF}")


def is_heading(b):
    return re.match(r"^\s*EXAM[\s\-–]*STYLE\s+QUESTIONS\s*$", b.get("block_content") or "", re.I)


def exam_pages(ocr, i):
    """(first page, y of the heading, [pages]) of chapter i's exam-style questions."""
    a, z = pdf_range(i)
    for p in range(a, z + 1):
        if p not in ocr:
            continue
        for b in ocr[p][2]:
            if is_heading(b):
                return p, b["block_bbox"][3], list(range(p, z + 1))
    return None, None, []


TEXTY = ("text", "paragraph_title", "content")
INLINE = re.compile(r"\s*\[\s*(\d{1,2})?\s*\]?\s*$")


ROWS = None                     # Ink of the pages, when lines_of may look at them


def text_rows(p, x0, y0, x1, y1):
    """[(y0, y1, width)] of the printed lines inside the block (OCR px): runs of rows with
    ink in its left 60 % (not the marks and "[Total]" at the right), a run under 6 px (a
    sub- or superscript, a dot) joined to the nearer one; width is the ink's extent in the
    left 85 %."""
    img = ROWS(p)[max(0, int(y0)):int(y1) + 1, max(0, int(x0)):int(x0 + 0.85 * (x1 - x0)) + 1]
    left = img[:, :int(0.6 * (x1 - x0)) + 1]
    out = []
    for r in [list(r) for r in runs(left.any(axis=1), gap=2)]:
        if out and (r[1] - r[0] < 6 or out[-1][1] - out[-1][0] < 6) and r[0] - out[-1][1] < 8:
            out[-1][1] = r[1]
        else:
            out.append(r)
    rows = []
    for a, z in out:
        cols = img[a:z].any(axis=0).nonzero()[0]
        rows.append((y0 + a, y0 + z, int(cols[-1] - cols[0]) if len(cols) else 0))
    return rows


def assign_rows(lens, widths):
    """Cut the printed lines (their widths) into len(lens) runs, one per text line, each
    run's width nearest its text's length (both in proportion to their totals); [first row]."""
    L, R = len(lens), len(widths)
    cw = sum(widths) / max(1, sum(lens))
    acc = [0]
    for w in widths:
        acc.append(acc[-1] + w)
    INF = float("inf")
    best = [[INF] * (R + 1) for _ in range(L + 1)]
    back = [[0] * (R + 1) for _ in range(L + 1)]
    best[0][0] = 0
    for k in range(1, L + 1):
        for j in range(k, R - (L - k) + 1):
            want = lens[k - 1] * cw
            for i in range(k - 1, j):
                if best[k - 1][i] == INF:
                    continue
                c = best[k - 1][i] + (acc[j] - acc[i] - want) ** 2 / (want + 50)
                if c < best[k][j]:
                    best[k][j], back[k][j] = c, i
    starts, j = [], R
    for k in range(L, 0, -1):
        j = back[k][j]
        starts.append(j)
    return starts[::-1]


def lines_of(item):
    """A text block cut into its lines (OCR joins a paragraph's wrapped lines into one).
    The lines take the printed lines of the page (text_rows) by their lengths (assign_rows),
    or, where the page shows fewer than it has lines or ROWS is not set, a share of the
    block's height in proportion to their lengths."""
    p, x0, y0, x1, y1, lab, t = item
    lines = [l for l in t.split("\n") if l.strip()]
    if lab not in TEXTY or len(lines) < 2:
        return [item]
    wts = [max(1, -(-len(re.sub(r"\$[^$]*\$", "xxxx", l)) // 75)) for l in lines]
    rows = text_rows(p, x0, y0, x1, y1) if ROWS else []
    # "[Total: 9]" or "[2]" alone stands at the right, beside the line before it
    alone = [bool(TOTAL.fullmatch(l.strip()) or MARK.match(l.strip())) for l in lines]
    if rows and len(rows) >= len(lines) - sum(alone) and not alone[0]:
        text = [k for k, a in enumerate(alone) if not a]
        lens = [len(re.sub(r"\[\s*(Total\s*:?\s*)?\d{1,2}\s*\]", "", re.sub(r"\$[^$]*\$", "xxxx", lines[k])))
                for k in text]
        starts = assign_rows(lens, [w for _a, _z, w in rows]) + [len(rows)]
        span = {k: (rows[starts[j]][0], rows[starts[j + 1] - 1][1]) for j, k in enumerate(text)}
        for k in range(len(lines)):                 # alone: the space after the line before
            if k not in span:
                nxt = min([span[j][0] for j in span if j > k] + [y1 + 1])
                span[k] = (span[k - 1][1] + 1, nxt - 1)
        return [(p, x0, *span[k][:1], x1, span[k][1], lab, l) for k, l in enumerate(lines)]
    out, y = [], y0
    for l, wt in zip(lines, wts):
        dy = (y1 - y0) * wt / sum(wts)
        out.append((p, x0, y, x1, y + dy, lab, l))
        y += dy
    return out


def stream(ocr, first, y_head, pages, strip=None, side=None):
    """The blocks in reading order: [(page, x0, y0, x1, y1, label, text)], each text block
    cut into lines, marks after the line beside them. With strip ({page: [(y0, y1, kind,
    value)]}, the second reading), the marks are that reading's and "[n]" are taken off
    the text lines; its "[Total]" are added where this reading has none. side(label, text):
    which sidebar blocks to keep all the same."""
    out = []
    for p in pages:
        w, h, blocks = ocr[p]
        body, marks = [], []
        for b in blocks:
            lab = b["block_label"]
            x0, y0, x1, y1 = b["block_bbox"]
            t = (b.get("block_content") or "").strip()
            if lab in SKIP or (p == first and y1 <= y_head):
                continue
            if MARK.match(t) and x0 < 0.8 * w:
                marks.append((p, x0, y0, x1, y1, "mark", t))
                continue
            if lab == "number":                          # the page number
                continue
            if TOTAL.fullmatch(t):
                body.append((p, x0, y0, x1, y1, "total", t))
                continue
            if lab == "footer":
                continue
            if x0 >= SIDEBAR * w and not (side and side(lab, t)):
                continue
            if lab == "paragraph_title" and re.match(r"^\s*(CONTINUED|EXAM[\s\-–]*STYLE QUESTIONS)\s*$", t, re.I):
                continue
            body += lines_of((p, x0, y0, x1, y1, lab, t))
        if strip is not None:
            # the totals of both readings, once each (the OCR's value where both have one:
            # it reads digits more surely); "[Total]" taken off the text lines
            ocr_tot, rest = [], []
            for it in body:
                e = TOTAL.search(it[6])
                if it[5] == "total" or (it[5] in TEXTY and e):
                    ocr_tot.append((it[2], it[4], int(e.group(1))))
                    left = TOTAL.sub("", it[6]).strip()
                    if it[5] != "total" and left:
                        rest.append((*it[:6], left))
                else:
                    rest.append(it)
            body, marks, tots = rest, [], []
            for y0, y1, kind, v, xz in strip.get(p, []):
                if p == first and y1 <= y_head:
                    continue
                if kind == "mark":
                    marks.append((p, xz - 26, y0, xz, y1, "mark", f"[{v}]"))
                else:
                    tots.append([y0, y1, v, xz])
            for y0, y1, v in ocr_tot:
                near = [t for t in tots if abs(t[0] - y0) < 30]
                if near:
                    near[0][2] = v
                else:
                    tots.append([y0, y1, v, w * 0.69])
            body += [(p, xz - 86, y0, xz, y1, "total", f"[Total: {v}]") for y0, y1, v, xz in tots]
            body = [(*it[:6], INLINE.sub("", it[6]) if it[5] in TEXTY and INLINE.search(it[6])
                     else it[6]) for it in body]
            body = [it for it in body if it[6].strip() or it[5] not in TEXTY]
        body.sort(key=lambda r: (r[2], r[1]))
        for m in sorted(marks, key=lambda r: r[2]):
            cy = (m[2] + m[4]) / 2
            at, best = None, None                        # the line beside it: of those around
            for k, it in enumerate(body):                # its middle, the one whose middle is nearest
                if it[5] in TEXTY + ("display_formula", "figure_title") and it[2] - 6 <= cy <= it[4] + 6:
                    d = abs((it[2] + it[4]) / 2 - cy)
                    if best is None or d <= best:
                        at, best = k, d
            if at is None:                               # the nearest block above
                above = [k for k, it in enumerate(body) if it[2] <= cy and it[5] != "total"]
                at = above[-1] if above else -1
            near = body[at] if at >= 0 else None
            if near and near[5] in TEXTY and re.search(rf"\[\s*{m[6][1:-1]}\s*\]\s*$", near[6]):
                continue                                 # the same "[n]" read twice
            body.insert(at + 1, m)
        out += body
    return out




def segment(items):
    """[(n, total, [items], number_read)]: a question from "N ..." to "[Total: n]". Where the
    OCR lost the number, the text after the heading or after a "[Total]" starts the next
    question all the same."""
    qs, cur, expect = [], None, 1
    for it in items:
        t = it[6]
        m = QSTART.match(t)
        if it[5] in TEXTY and m and int(m.group(1)) == expect:
            if cur:
                qs.append(tuple(cur))
            cur = [expect, None, [], True]
            expect += 1
        elif cur is None and it[5] in TEXTY + ("image", "chart", "display_formula"):
            cur = [expect, None, [], False]
            expect += 1
        if cur is None:
            continue
        if not cur[3] and it[5] in TEXTY and m and int(m.group(1)) == cur[0]:
            cur[3] = True                                # the number after some data lines
            it = (*it[:6], QSTART.sub("", t, count=1))
        e = TOTAL.search(t)
        if e and it[5] != "total":                      # "... [2] [Total: 9]" inside a text block
            cur[2].append((*it[:6], TOTAL.sub("", t).rstrip()))
        else:
            cur[2].append(it)
        if e:
            cur[1] = int(e.group(1))
            qs.append(tuple(cur))
            cur = None
    if cur:
        qs.append(tuple(cur))
    return qs


class Labels:
    """Accepts a part label only when it is the next one expected, and fills in the one
    the OCR lost where that is plain: "b" as the first label (so "a" came before it), "i"
    after "ii" (so a new letter came before it), and, before a capital (a sentence, not
    "c = 3.0 ..."), the label after the next one (so the next one was lost). A repeated
    roman numeral, or "iiii", is the next one (the OCR reads "iii" as "ii"). take() returns
    the labels to record, a lost one marked "?"; refused and repeated keep the others."""

    def __init__(self):
        self.letter, self.roman = None, None
        self.refused, self.repeated, self.lost = [], [], []

    def take(self, v, sentence=False):
        nxt_letter = "a" if self.letter is None else chr(ord(self.letter) + 1)
        nxt_roman = "i" if self.roman is None else ROMAN[ROMAN.index(self.roman) + 1] \
            if self.roman in ROMAN[:-1] else None
        if v == "iiii" or (v == self.roman and self.roman in ROMAN[1:-1]):
            if nxt_roman and self.roman:
                self.repeated.append(v)
                v = nxt_roman
        if v == nxt_roman and (self.letter or v != "i" or self.roman is None):
            if v == "i" and nxt_letter == "i" and self.letter == "h":
                self.letter, self.roman = "i", None      # the ninth part, not a sub-part
                return ["i"]
            self.roman = v
            return [v]
        if v == nxt_letter:
            self.letter, self.roman = v, None
            return [v]
        if v == "b" and self.letter is None:
            self.letter, self.roman = "b", None
            return ["a?", "b"]                           # "a" goes before the marks already read
        if v == "i" and self.roman and self.letter and nxt_letter <= "h":
            self.letter, self.roman = nxt_letter, "i"
            return [nxt_letter, "i"]
        if sentence and self.letter and nxt_letter < "h" and v == chr(ord(nxt_letter) + 1):
            self.letter, self.roman = v, None
            return [nxt_letter + "?", v]
        if sentence and self.roman in ROMAN[:-2] and v == ROMAN[ROMAN.index(self.roman) + 2]:
            self.roman = v
            return [nxt_roman + "?", v]
        if sentence and self.letter and self.roman is None and v == "ii":
            self.roman = v
            return ["i?", v]
        if v not in (self.letter, self.roman):           # not "(a) a force ..."
            self.refused.append(v)
        return []


def columns(ocr, pages):
    """(x0, x1) of the box: the extent of its blocks on these pages (sidebar left out)."""
    xs = [(it[1], it[3]) for it in stream_all(ocr, pages)]
    return (min(x for x, _ in xs), max(x for _, x in xs)) if xs else (0, 0)


def stream_all(ocr, pages):
    out = []
    for p in pages:
        w, h, blocks = ocr[p]
        for b in blocks:
            x0, y0, x1, y1 = b["block_bbox"]
            if b["block_label"] in SKIP | {"number", "footer"} or x0 >= SIDEBAR * w:
                continue
            out.append((p, x0, y0, x1, y1))
    return out


def render(doc, ocr, items, path, side=False):
    """The question's rows on each page, stacked, as a 16-level PNG; the pages used. With
    side, the items in the sidebar (a figure there) are a tile of their own after their page's."""
    import pymupdf
    groups = []
    if side:
        main = [it for it in items if it[1] < 0.65 * ocr[it[0]][0]]     # the main column starts
        extra = [it for it in items if it[1] >= 0.65 * ocr[it[0]][0]]   # far left of this
        items = []
        for p in dict.fromkeys(it[0] for it in main + extra):
            items += [it for it in main if it[0] == p]
            items += [(f"side{p}", *it[1:]) for it in extra if it[0] == p]
    for it in items:
        if groups and groups[-1][0] == it[0]:
            groups[-1][1].append(it)
        else:
            groups.append((it[0], [it]))
    tiles = []
    for p, its in groups:
        alone = isinstance(p, str)                     # a sidebar tile: its items only
        p = int(p[4:]) if alone else p
        w, h, _ = ocr[p]
        page = doc[p - 1]
        k = page.rect.width / w
        x0, x1 = (min(i[1] for i in its), max(i[3] for i in its)) if alone else columns(ocr, [p])
        x0 = min([x0] + [i[1] for i in its])
        x1 = max([x1] + [i[3] for i in its])
        if side and not alone:                         # the question's own width: not into the sidebar
            x1 = max(i[3] for i in its)
        y0, y1 = min(i[2] for i in its), max(i[4] for i in its)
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
    return list(dict.fromkeys(int(p[4:]) if isinstance(p, str) else p for p, _ in groups))


def figure(doc, ocr, it, path):
    import pymupdf
    p, x0, y0, x1, y1 = it[:5]
    w, h, _ = ocr[p]
    page = doc[p - 1]
    k = page.rect.width / w
    pix = page.get_pixmap(matrix=pymupdf.Matrix(ZOOM, ZOOM), alpha=False,
                          clip=pymupdf.Rect(x0 * k, y0 * k, x1 * k, y1 * k) & page.rect)
    pix.save(path, jpg_quality=80)
    return round(100 * (x1 - x0) / w)


def text_of(doc, ocr, qid, items, number=True, loose=False):
    """The question as markdown (labels as "(a)", figures linked), its tokens
    [("label", "a"), ("marks", 2)], whether it has a figure and the Labels that read it.
    number: take the question number off the first line. A label the OCR lost goes before
    the first paragraph after the previous part's first mark, or, with no mark to go by,
    into the tokens only (just before the next label). loose (no marks: the exercises): a
    label after the next one is taken before any word, not only before a capital, and the
    lost one goes before the text paragraph just before it, if that has no label."""
    paras, toks, nfig, lab, first_mark, since, mpos = [], [], 0, Labels(), None, None, []
    px, at_x = [], {}                                  # x of each paragraph; of the last letter, roman line
    for it in items:
        kind, t = it[5], it[6]
        if kind in ("image", "chart"):
            nfig += 1
            name = f"{qid}_{nfig:02d}.jpg"
            pc = figure(doc, ocr, it, os.path.join(IMG, "fig", name))
            px.append(it[1])
            paras.append(f'<div style="text-align: center;"><img src="img9702/fig/{name}" alt="Image" '
                         f'width="{pc}%" /></div>')
            continue
        if kind == "mark":
            v = int(MARK.match(t).group(1))
            toks.append(("marks", v))
            mpos.append(len(paras) - 1)
            if paras:
                paras[-1] = paras[-1].rstrip() + f" [{v}]"
                first_mark = first_mark if first_mark is not None else len(paras) - 1
                since = since or (len(paras) - 1, len(toks) - 1)
            continue
        if kind == "total" or not t:
            continue
        if kind == "display_formula":
            px.append(it[1])
            paras.append(t)
            continue
        lines = []
        for line in t.split("\n"):
            s = line.strip()
            if number and not paras and not lines:
                s = QSTART.sub("", s, count=1)
            head = ""
            while (m := LABEL.match(s)):
                rest = s[m.end():]                      # a sentence, or a sub-part "c i A ..."
                got = lab.take(m.group(1), rest[:1].isupper() or bool(re.match(r"i\s+[A-Z]", rest))
                               or (loose and rest[:1].isalpha()))
                if not got:
                    break
                if not head:
                    at_x["roman" if lab.roman and got[0] != lab.letter else "letter"] = it[1]
                for v in got:
                    if v == "a?":                       # before the first mark (or label) read so far
                        k = next((i for i, tk in enumerate(toks) if tk[0] in ("marks", "label")), len(toks))
                        toks.insert(k, ("label", "a"))
                        if first_mark is not None:
                            paras[first_mark] = "(a) " + paras[first_mark]
                        continue
                    if v.endswith("?"):                 # lost: after the previous part's first mark
                        v = v[:-1]
                        lab.lost.append(v)
                        if v == "i" and since and since[0] < len(paras):  # the first sub-part: at its mark
                            toks.insert(since[1], ("label", v))
                            paras[since[0]] = f"({v}) " + paras[since[0]]
                        elif loose and not lines and paras and not re.match(r"^\s*(\(|<|\$)", paras[-1]):
                            toks.append(("label", v))
                            paras[-1] = f"({v}) " + paras[-1]
                        elif since and since[0] + 1 < len(paras):
                            toks.insert(since[1] + 1, ("label", v))
                            paras[since[0] + 1] = f"({v}) " + paras[since[0] + 1]
                        else:
                            toks.append(("label", v))
                        continue
                    toks.append(("label", v))
                    since = None
                    head += f"({v}) "
                s = s[m.end():]
            for v in re.findall(r"\[\s*(\d{1,2})\s*\]", s):
                toks.append(("marks", int(v)))
                mpos.append(len(paras))
                since = since or (len(paras), len(toks) - 1)
            lines.append(head + s)
        px.append(it[1])
        paras.append("\n".join(lines))
    # marks in two paragraphs after the last label: the part after the first lost its label
    while lab.letter and (lab.roman in ROMAN[:-1] or (lab.roman is None and lab.letter < "h")):
        last = max(i for i, tk in enumerate(toks) if tk[0] == "label")
        mk = [i for i, tk in enumerate(toks) if tk[0] == "marks" and i > last]
        if len(mk) < 2:
            break
        order = [i for i, tk in enumerate(toks) if tk[0] == "marks"]
        p0, p1 = mpos[order.index(mk[0])], mpos[order.index(mk[1])]
        if not p0 < p1 or p0 + 1 >= len(paras) or re.match(r"^\d\.\s", paras[p0 + 1]):
            break                                       # not "1. derive ... [2] 2. state ... [1]"
        # a sub-part if the paragraph stands where the last sub-part's line does, else a part
        sub = lab.roman and ("letter" not in at_x or "roman" in at_x and
                             abs(px[p0 + 1] - at_x["roman"]) <= abs(px[p0 + 1] - at_x["letter"]))
        if lab.roman and not sub and lab.letter >= "h":
            break
        v = ROMAN[ROMAN.index(lab.roman) + 1] if sub else chr(ord(lab.letter) + 1)
        lab.take(v)
        toks.insert(mk[0] + 1, ("label", v))
        paras[p0 + 1] = f"({v}) " + paras[p0 + 1]
        lab.lost.append(v)
    return "\n\n".join(p for p in paras if p.strip()).strip(), toks, nfig > 0, lab


def exam_page_list(ocr):
    """([pages], {first page: y of the heading}) of all the exam-style questions."""
    out, tops = [], {}
    for i in range(len(CHAPTERS)):
        first, y, pages = exam_pages(ocr, i)
        out += pages
        if first:
            tops[first] = y
    return out, tops


def ink(doc, p, top=0):
    """Page p as a boolean array of dark pixels at S times the OCR's scale (the scan's own
    resolution), and the right edge of the shaded box in OCR px (the last column that is
    light grey on BOX of the rows below top), or None."""
    import numpy as np
    import pymupdf
    pix = doc[p - 1].get_pixmap(matrix=pymupdf.Matrix(2 * S, 2 * S), colorspace=pymupdf.csGRAY, alpha=False)
    a = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width)
    grey = ((a[top * S:] > 195) & (a[top * S:] < 245)).mean(axis=0)
    cols = np.where(grey > BOX)[0]
    return a < INK, int(cols.max()) // S if len(cols) else None


def runs(v, gap=1):
    """[(a, z)] of the runs of True in v, runs closer than gap merged."""
    out = []
    for k in [i for i, x in enumerate(v) if x]:
        if out and k - out[-1][1] <= gap:
            out[-1][1] = k
        else:
            out.append([k, k])
    return [(a, z + 1) for a, z in out]


def crop(g):
    r = runs(g.any(axis=1))
    return g[r[0][0]:r[-1][1]]


def glyphs(img):
    """The glyphs of a token, left to right, each cropped to its ink."""
    return [crop(img[:, a:z]) for a, z in runs(img.any(axis=0))]


def is_bracket(g, left):
    """"[" or "]": a tall bar with arms at the top and bottom on one side."""
    h, w = g.shape
    if h < 14 * S or not 3 * S <= w <= 9 * S:
        return False
    k = max(2, -(-2 * w // 3))
    j = max(2, w // 3)                                   # the bar is at the very side ("1" is not)
    bar = g[:, :j] if left else g[:, w - j:]
    mid = g[h // 4:3 * h // 4]
    arm = mid[:, k:] if left else mid[:, :w - k]
    return (bar.any(axis=1).mean() > 0.85 and max(r.sum() for r in g[:3 * S]) >= 2 * S
            and max(r.sum() for r in g[-3 * S:]) >= 2 * S and arm.sum() <= S * S)


def is_colon(g):
    h, w = g.shape
    return w <= 4 * S and h >= 8 * S and not g[h // 2 - S:h // 2 + S].any()


def norm_glyph(g):
    """The glyph scaled to GH rows, keeping its width in proportion, centred in GW columns."""
    import numpy as np
    h, w = g.shape
    ys = (np.arange(GH) * h / GH).astype(int)
    nw = min(GW, max(1, round(w * GH / h)))
    xs = (np.arange(nw) * w / nw).astype(int)
    out = np.zeros((GH, GW))
    a = (GW - nw) // 2
    out[:, a:a + nw] = g[ys][:, xs]
    return out


def edge_tokens(doc, ocr, pages, tops=None):
    """{page: [(y0, y1, kind, [digit glyphs], x1)]} (OCR px): the "[n]" and "[Total: n]" at
    the right edge of the box, found in the page image: on a row whose ink reaches the edge,
    the glyphs from the closing "]" back to the "[" that opens it. The edge is where the
    OCR's own "[n]" end, or else the shaded box's edge."""
    out = {}
    for p in pages:
        top = (tops or {}).get(p, 0)
        img, edge = ink(doc, p, top)
        w, h, blocks = ocr[p]
        xs = sorted(b["block_bbox"][2] for b in blocks
                    if MARK.match((b.get("block_content") or "").strip())
                    or TOTAL.fullmatch((b.get("block_content") or "").strip()))
        if xs:
            edge = int(xs[len(xs) // 2]) + 14
        elif edge is None:
            edge = int(max(x1 for _p, _x0, y0, x1, _y1 in stream_all(ocr, [p]) if y0 >= top)) + 14
        x0 = (edge - 150) * S
        reg = img[:, x0:edge * S]
        toks = []
        for y0, y1 in runs(reg.any(axis=1), gap=2 * S):
            if y0 < top * S or not 14 * S <= y1 - y0 <= 40 * S:
                continue
            band = reg[y0:y1]
            cols = runs(band.any(axis=0), gap=1)
            if not cols or cols[-1][1] < reg.shape[1] - 32 * S:
                continue
            # glyphs from the right: "]" last, then back to the "[" that opens the token
            gl = []
            for a, z in reversed(cols):
                g = crop(band[:, a:z])
                if g.shape[1] > 9 * S and g.shape[0] >= 14 * S and is_bracket(g[:, :BRACKET * S], True):
                    gl = glyphs(g[:, BRACKET * S:]) + gl  # "[" touching the next letter
                    g = g[:, :BRACKET * S]
                gl.insert(0, g)
                if len(gl) > 1 and is_bracket(g, True):
                    break
                if reg.shape[1] - a > 140 * S:
                    break
            if len(gl) < 3 or not is_bracket(gl[0], True) or not is_bracket(gl[-1], False):
                continue
            inner = gl[1:-1]
            ya, yz, xz = y0 / S, y1 / S, (x0 + cols[-1][1]) / S
            if len(inner) <= 2:
                toks.append((ya, yz, "mark", inner, xz))
            else:                                       # "Total:" then the digits
                colon = next((k for k, g in enumerate(inner) if is_colon(g)), None)
                if colon is not None:
                    toks.append((ya, yz, "total", inner[colon + 1:], xz))
        out[p] = toks
    return out


def scan_marks(doc, ocr, pages, tops=None):
    """{page: [(y0, y1, kind, value, x1)]}: edge_tokens read by digit templates taken from the
    tokens whose value the OCR read (a "[2]" block, a "[Total: 9]" block on the same row)."""
    import numpy as np
    toks = edge_tokens(doc, ocr, pages, tops)
    known = collections.defaultdict(list)
    for p, ts in toks.items():
        w, h, blocks = ocr[p]
        for y0, y1, kind, digs, _x in ts:
            for b in blocks:
                t = (b.get("block_content") or "").strip()
                m = MARK.match(t) if kind == "mark" else TOTAL.fullmatch(t)
                by0, by1 = b["block_bbox"][1], b["block_bbox"][3]
                if m and abs((by0 + by1) / 2 - (y0 + y1) / 2) < 10 and len(m.group(1)) == len(digs):
                    for ch, g in zip(m.group(1), digs):
                        known[ch].append(norm_glyph(g))
                    break
    tmpl = {ch: np.mean(gs, axis=0) for ch, gs in known.items()}
    out, low = {}, 0
    for p, ts in toks.items():
        out[p] = []
        for y0, y1, kind, digs, xz in ts:
            val = ""
            for g in digs:
                d = sorted((((norm_glyph(g) - t) ** 2).mean(), ch) for ch, t in tmpl.items())
                val += d[0][1]
                low += len(d) > 1 and d[1][0] - d[0][0] < 0.02
            if val:
                out[p].append((y0, y1, kind, int(val), xz))
    return out, {ch: len(gs) for ch, gs in sorted(known.items())}, low


def extract():
    global ROWS
    import pymupdf
    doc = pymupdf.open(PDF)
    ocr = ocr_pages()
    ROWS = Ink(doc, ocr)
    strip, nt, low = scan_marks(doc, ocr, *exam_page_list(ocr))
    print(f"页图上找到分值 {sum(len(v) for v in strip.values())} 处;数字模板 {nt},难分 {low} 个")
    os.makedirs(os.path.join(IMG, "fig"), exist_ok=True)
    for f in glob.glob(os.path.join(IMG, "fig", f"9702_{SERIES}_*")):
        if not EX_ID.search(f):                         # the exercises' figures are exercises()'s
            os.remove(f)
    out, problems, table = [], [], []
    for i, (code, title, start, secs) in enumerate(CHAPTERS):
        a, z = pdf_range(i)
        first, y_head, pages = exam_pages(ocr, i)
        table.append({"chapter": code, "title": title, "page_from": a, "page_to": z,
                      "exam_from": first})
        if not pages:
            problems.append(f"第 {code} 章：没有找到 EXAM-STYLE QUESTIONS")
            continue
        qs = [q for q in segment(stream(ocr, first, y_head, pages, strip or None)) if q[1] or q[3]]
        main = {q[0]: q for q in segment(stream(ocr, first, y_head, pages)) if q[1] or q[3]}
        for n, total, items, numbered in qs:
            qid = f"9702_{SERIES}_ch{code}_q{n:02d}"
            used = render(doc, ocr, items, os.path.join(IMG, qid + ".png"))
            # the parts and marks of whichever reading adds up to the total: the marks
            # strip first, then the page itself
            readings = [(items, None)] + ([(main[n][2], main[n][1])] if n in main else [])
            body = toks = fig = labels = marks = lab = None
            for its, tot in readings:
                b_, t_, f_, l_ = text_of(doc, ocr, qid, its)
                lb, mk, lv = exam_parts(n, t_)
                if body is None:
                    body, toks, fig, labels, marks, lab = b_, t_, f_, lb, mk, l_
                total = total or tot
                # each lowest-level part has its own marks, and they add up to the total
                whole = lb and sum(mk) == total and len(lb) == len(lv)
                if total and (whole or (not lv and (sum(v for k, v in t_ if k == "marks") or total) == total)):
                    body, toks, fig, labels, marks, lab = b_, t_, f_, lb, mk, l_
                    break
            for a_, b_ in TEXT_FIXES.get(qid, []):
                body = body.replace(a_, b_)
            note = None
            if not numbered:
                problems.append(f"{qid}: OCR 漏了题号，按 [Total] 之后的内容算作下一题")
            if total is None:
                problems.append(f"{qid}: 没有读到 [Total],题末按下一题题号截")
                total = sum(v for k, v in toks if k == "marks") or None
                note = "no_total"
            leaves = exam_parts(n, toks)[2]
            if lab.repeated:
                problems.append(f"{qid}: 小问标号 {lab.repeated} 重复或读错，按下一个读")
            if lab.lost:
                problems.append(f"{qid}: 补回 OCR 漏读的小问标号 {lab.lost}")
            if labels and total and sum(marks) != total:
                problems.append(f"{qid}: 小问分值合计 {sum(marks)} ≠ {total},只记总分")
                marks = None
                note = note or "parts_marks"
            if leaves and marks and len(leaves) != len(marks):
                problems.append(f"{qid}: 最低一级小问 {len(leaves)} 个，分值 {len(marks)} 个，只记总分")
                marks = None
            if leaves and not marks:                     # only the total: the parts all the same
                labels = leaves
                note = note or "parts_marks"
            if not labels and total:
                marks = [total]
            out.append({"id": qid, "chapter": code, "chapter_title": title, "q": n, "marks": total,
                        "labels": labels or [], "marks_parts": marks, "text": body,
                        "has_diagram": fig, "pages": used, "image": f"img9702/{qid}.png",
                        "sections": secs, "note": note})
        print(f"{code} {title}: {len(qs)} 题(PDF {first}–{z})")
    for p in problems:
        print(p)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump({"pdf": os.path.basename(PDF), "questions": out}, open(OUT, "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    json.dump(table, open(TABLE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    full = sum(1 for r in out if r["marks_parts"] and (len(r["marks_parts"]) == len(r["labels"]) or not r["labels"]))
    print(f"共 {len(out)} 题，小问分值齐全 {full} 题 -> {OUT}")


EX_OUT = os.path.join(paths.RAW, "book_questions", BOOK, "exercises.json")
EX_TAGS = TAGS + ["练习册 Exercise"]
EX_ID = re.compile(r"9702_pwb_ch\w\w_x\d+_")
EXERCISE = re.compile(r"^\s*Exercise\s+(P?\d{1,2})\s*[.,]\s*(\d{1,2})\b\s*(.*)$", re.I | re.S)
NUMBER = re.compile(r"^\s*(\d{1,2})\s*$")
BOXES = re.compile(r"KEY\s+WORDS?|KEY\s+EQUATIONS?|CHAPTER\s+OUTLINE|WORKED\s+EXAMPLE|COMMAND\s+WORDS?|\bTIPS?\b")
GAP = 14                        # px between a question number and its text (a word space is under 10)
# blocks the OCR lost, read from the page: {pdf page: [(bbox, label, text)]}
EX_ADD = {
    45: [([90, 985, 700, 1040], "paragraph_title", "Exercise 5.3 Energy efficiency")],
}
# blocks the OCR misread, read from the page: {(pdf page, y0 of the block): text or [(old, new)]}
EX_FIXES = {
    (136, 259): "2 A student times a number of oscillations of a ball along a curved track.",
    (179, 152): "2 This graph shows how the resistance of a thermistor changes with temperature:",
    (58, 982): [("\nThis diagram shows a method", "\n5 This diagram shows a method")],
    (240, 831): [("\nAn electrical device", "\n6 An electrical device")],
}
# exercises that are one task: numbered steps for each row of a table printed after them
EX_WHOLE = {("P2", 3)}
FIG_FOR = re.compile(r"^\s*(?:Figure|Table)\s+P?\d{1,2}\.\d{1,2}\s*:?\s*(?:Data\s+)?For\s+Questions?\s+(\d{1,2})", re.I)


def side_figure(lab, t):
    """A figure in the sidebar (and its caption): it belongs to the question beside it."""
    return lab in ("image", "chart") or (lab in TEXTY + ("figure_title",) and bool(FIG_FOR.match(t)))


def exercise_ocr(ocr, pages, left):
    """The pages' blocks with EX_ADD added and EX_FIXES applied, and the "aside_text" the
    OCR made of a question number in the margin (at left) put in front of the text block
    beside it (a part letter likewise, "9" being a "g"); [(page, text)] of those."""
    out, moved = {}, []
    for p in pages:
        w, h, blocks = ocr[p]
        blocks = [dict(b) for b in blocks] + [{"block_label": lab, "block_bbox": list(bb), "block_content": t}
                                              for bb, lab, t in EX_ADD.get(p, [])]
        for b in blocks:
            fix = EX_FIXES.get((p, int(b["block_bbox"][1])))
            if isinstance(fix, str):
                b["block_content"] = fix
            for old, new in fix if isinstance(fix, list) else []:
                assert old in b["block_content"], (p, old)
                b["block_content"] = b["block_content"].replace(old, new)
        # the heading of a sidebar box ("TIP") that starts left of SIDEBAR: not the question's
        blocks = [b for b in blocks if not (b["block_bbox"][0] > 0.5 * w and
                                            BOXES.fullmatch((b.get("block_content") or "").strip()))]
        lx = left[p % 2]
        for b in blocks:
            t = (b.get("block_content") or "").strip()
            x0, y0, x1, y1 = b["block_bbox"]
            if b["block_label"] != "aside_text":
                continue
            if NUMBER.match(t) and lx - 25 <= x0 <= lx + 14:
                head = t
            elif re.fullmatch(r"[a-h9]", t) and lx + 25 <= x0 <= lx + 60:
                head = t.replace("9", "g")
            else:
                continue
            near = [c for c in blocks if c["block_label"] in TEXTY and x1 <= c["block_bbox"][0] < SIDEBAR * w
                    and abs(c["block_bbox"][1] - y0) < 20]
            if near:
                c = min(near, key=lambda c: abs(c["block_bbox"][1] - y0))
                ct = (c.get("block_content") or "").lstrip()
                if not (QSTART if head.isdigit() else LABEL).match(ct):
                    c["block_content"] = f"{head} {ct}"
                    moved.append((p, head))
        out[p] = (w, h, blocks)
    return out, moved


def exercise_stream(ocr, i, left):
    """(blocks, items, margin numbers) of chapter i from its first page to the
    EXAM-STYLE QUESTIONS heading, in reading order (stream: sidebar left out)."""
    a, z = pdf_range(i)
    first, y_head, _ = exam_pages(ocr, i)
    pages = list(range(a, (first or z) + 1))
    eo, moved = exercise_ocr(ocr, pages, left)
    items = [it for it in stream(eo, a, 0, pages, side=side_figure)
             if (first is None or it[0] < first or it[2] < y_head)
             and not BOXES.fullmatch(it[6].strip())]      # "TIP" read into a question's block
    # a sidebar figure goes after the text beside its middle, its caption after it
    main = [it for it in items if it[1] < SIDEBAR * eo[it[0]][0]]
    pic = None
    for it in [it for it in items if it[1] >= SIDEBAR * eo[it[0]][0]]:
        if it[5] not in ("image", "chart") and pic and pic[0] == it[0]:
            at = main.index(pic)
        else:
            cy = (it[2] + it[4]) / 2
            at = max([k for k, m in enumerate(main) if m[0] == it[0] and m[2] <= cy]
                     or [k for k, m in enumerate(main) if m[0] < it[0]] or [-1])
        main.insert(at + 1, it)
        pic = it
    return eo, main, moved


def number_x(ocr):
    """{0: x, 1: x}: where the question numbers stand on even and odd PDF pages (the median
    x0 of the text blocks that start "N ...")."""
    xs = collections.defaultdict(list)
    for i in range(len(CHAPTERS)):
        a, z = pdf_range(i)
        for p in range(a, z + 1):
            w = ocr[p][0]
            xs[p % 2] += [b["block_bbox"][0] for b in ocr[p][2] if b["block_label"] == "text"
                          and QSTART.match(b.get("block_content") or "") and b["block_bbox"][0] < SIDEBAR * w]
    return {k: sorted(v)[len(v) // 2] for k, v in xs.items()}


class Ink:
    """Dark pixels of the pages at the OCR's scale, one page at a time."""

    def __init__(self, doc, ocr):
        self.doc, self.ocr, self.p, self.a = doc, ocr, None, None

    def __call__(self, p):
        if p != self.p:
            import numpy as np
            import pymupdf
            page = self.doc[p - 1]
            k = self.ocr[p][0] / page.rect.width
            pix = page.get_pixmap(matrix=pymupdf.Matrix(k, k), colorspace=pymupdf.csGRAY, alpha=False)
            self.p = p
            self.a = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width) < INK
        return self.a


def lost_number(ink, it, left):
    """Whether the page shows a question number in front of this text line that the OCR did
    not read: on the line's first rows, a short group of glyphs where the numbers stand,
    then a gap of GAP px or more."""
    p, x0, y0, x1, y1, lab, t = it
    if lab not in TEXTY or QSTART.match(t) or re.match(r"^\s*[$•·\-–]", t):
        return False
    lx = left[p % 2]
    if x0 > lx + 45:
        return False
    band = ink(p)[int(y0) + 2:int(y0 + min(24, y1 - y0)) - 2, max(0, int(lx) - 12):int(lx) + 70]
    groups = []
    for a, z in runs(band.any(axis=0), gap=1):
        if groups and a - groups[-1][1] < 10:
            groups[-1][1] = z
        else:
            groups.append([a, z])
    return (len(groups) >= 2 and groups[0][0] <= 26 and groups[0][1] - groups[0][0] <= 24
            and groups[1][0] - groups[0][1] >= GAP)


def exercises(items, code, ink, left):
    """[{"n", "title", "intro": [items], "qs": [[n, [items], number read]]}]: an exercise
    from its heading "Exercise 9.1 <title>" to the next; a question from "N ..." (N the
    next number), or from a line with a number in front that the OCR lost (lost_number),
    to the next; the text between the heading and question 1 is the intro."""
    num, out, cur, head, prev = code.lstrip("0"), [], None, None, None
    for it in items:
        t = it[6]
        first_line = not (prev and prev[0] == it[0] and prev[1] == it[1] and prev[3] == it[3] and prev[5] == it[5])
        prev = it
        m = EXERCISE.match(t) if it[5] in TEXTY else None
        if m and m.group(1).upper() == num:
            cur = {"n": int(m.group(2)), "title": " ".join(m.group(3).split()), "intro": [], "qs": []}
            out.append(cur)
            head = it
            continue
        if cur is None:
            continue
        if head and it[5] == "paragraph_title" and it[0] == head[0] and it[1] == head[1] and it[3] == head[3]:
            cur["title"] = " ".join((cur["title"] + " " + t).split())   # the title's next line
            continue
        head = None
        qm = QSTART.match(t)
        n = len(cur["qs"]) + 1
        if it[5] in TEXTY and qm and int(qm.group(1)) == n:
            cur["qs"].append([n, [(*it[:6], QSTART.sub("", t, count=1))], True])
        elif first_line and lost_number(ink, it, left):
            cur["qs"].append([n, [it], False])
        elif cur["qs"]:
            cur["qs"][-1][1].append(it)
        else:
            cur["intro"].append(it)
    return out


def ocr_headings(ocr, i):
    """The numbers of chapter i's Exercise headings in the OCR text (any block)."""
    a, z = pdf_range(i)
    first, y_head, _ = exam_pages(ocr, i)
    num, out = CHAPTERS[i][0].lstrip("0"), []
    for p in range(a, (first or z) + 1):
        for b in ocr[p][2]:
            m = EXERCISE.match((b.get("block_content") or "").strip())
            if m and m.group(1).upper() == num and (p != first or b["block_bbox"][1] < y_head):
                out.append(int(m.group(2)))
    return out


def exam_parts(n, toks):
    """parts_of's labels and marks, and the lowest-level labels (leaf_labels); where a letter's
    sub-parts share one mark, at the last of them ("d i ..., ii ..., iii ... [3]"), the letter
    is the part."""
    from pipeline.split.wph_papers import parts_of
    lb, mk = parts_of(n, toks)
    lv = leaf_labels(n, toks)
    for letter in dict.fromkeys(l.split(")")[0] + ")" for l in lv if l.count("(") == 2):
        subs = [l for l in lv if l.startswith(letter + "(")]
        if lb and len(subs) > 1 and [l for l in lb if l.startswith(letter + "(")] == [subs[-1]]:
            lb = [letter if l == subs[-1] else l for l in lb]
            k = lv.index(subs[0])
            lv = lv[:k] + [letter] + [l for l in lv[k:] if l not in subs]
    return lb, mk, lv


def leaf_labels(n, toks):
    """["3(a)", "3(b)(i)", "3(b)(ii)"]: the lowest-level labels in order, read as parts_of
    reads them but without the marks (a letter with sub-parts is not one)."""
    out, letter, roman = [], None, None
    for k, v in toks:
        if k != "label":
            continue
        if re.fullmatch(r"i{1,3}|iv|vi{0,3}|ix|x", v) and (letter or v != "i" or roman) \
                and not (v == "i" and letter == "h" and roman is None):   # the ninth part
            roman = v
            if letter and out and out[-1] == f"{n}({letter})":
                out.pop()
        else:
            letter, roman = v, None
        lab = f"{n}" + (f"({letter})" if letter else "") + (f"({roman})" if roman else "")
        if lab not in out:
            out.append(lab)
    return out


def extract_exercises():
    global ROWS
    import pymupdf
    doc = pymupdf.open(PDF)
    ocr = ocr_pages()
    ROWS = Ink(doc, ocr)
    left = number_x(ocr)
    ink = ROWS
    os.makedirs(os.path.join(IMG, "fig"), exist_ok=True)
    for f in glob.glob(os.path.join(IMG, f"9702_{SERIES}_*")) + glob.glob(os.path.join(IMG, "fig", f"9702_{SERIES}_*")):
        if EX_ID.search(f):
            os.remove(f)
    out, problems, summary, lost, margin, lost_labels = [], [], [], [], [], []
    for i, (code, title, start, secs) in enumerate(CHAPTERS):
        eo, items, moved = exercise_stream(ocr, i, left)
        margin += [f"{code}:{p}:{t}" for p, t in moved]
        exs = exercises(items, code, ink, left)
        heads, got = ocr_headings(ocr, i), [e["n"] for e in exs]
        if got != heads:
            problems.append(f"第 {code} 章:OCR 中的 Exercise 标题 {heads},切出 {got}(标题见 EX_ADD)")
        if got != list(range(1, len(got) + 1)):
            problems.append(f"第 {code} 章:Exercise 编号不连续 {got}")
        counts = []
        for e in exs:
            ex = f"{code.lstrip('0')}.{e['n']}"
            qs = e["qs"] or [[1, [], False]]             # no numbered question: the exercise is one
            if (code, e["n"]) in EX_WHOLE and qs:          # one question, the steps numbered "1." ...
                whole = []
                for n_, its_, _ in qs:
                    whole += [(*its_[0][:6], f"{n_}. {its_[0][6]}")] + its_[1:]
                qs = [[1, whole, True]]
                problems.append(f"Exercise {code}.{e['n']}: 各步骤共用其后的表格，整个 Exercise 算 1 题")
            counts.append(len(qs))
            if not e["qs"]:
                problems.append(f"Exercise {ex}: 没有编号的题，整个 Exercise 算 1 题")
            for n, its, numbered in qs:
                qid = f"9702_{SERIES}_ch{code}_x{e['n']}_q{n:02d}"
                # the intro (the exercise's opening text) goes with question 1, above which it stands
                its = (e["intro"] if n == 1 else []) + its
                if not numbered and e["qs"]:
                    lost.append(qid)
                body, toks, fig, lab = text_of(doc, eo, qid, its, number=False, loose=True)
                labels = leaf_labels(n, toks)
                if lab.repeated:
                    problems.append(f"{qid}: 小问标号重复 {lab.repeated},按下一个读(OCR 把 iii 读成 ii)")
                if lab.refused:
                    problems.append(f"{qid}: 未采用的小问标号 {lab.refused}")
                if lab.lost:
                    lost_labels.append(f"{qid[9:]}:{''.join(lab.lost)}")
                for it in its:
                    f = FIG_FOR.match(it[6]) if it[5] in TEXTY + ("figure_title",) else None
                    if f and int(f.group(1)) != n and (code, e["n"]) not in EX_WHOLE:
                        problems.append(f"{qid}: 图题写的是第 {f.group(1)} 题 {it[6][:40]!r}")
                if not body.strip():
                    problems.append(f"{qid}: 题干为空")
                if BOXES.search(body):
                    problems.append(f"{qid}: 题干含侧栏/方框标题 {BOXES.search(body).group(0)!r}")
                for it in its[1:]:
                    m = QSTART.match(it[6])
                    if m and it[5] in TEXTY and abs(it[1] - left[it[0] % 2]) < 15 and int(m.group(1)) > n:
                        problems.append(f"{qid}: 题内有题号样的行 {it[6][:40]!r}")
                used = render(doc, eo, its, os.path.join(IMG, qid + ".png"), side=True)
                out.append({"id": qid, "chapter": code, "chapter_title": title, "exercise": e["n"],
                            "exercise_title": e["title"], "q": n, "marks": None, "labels": labels,
                            "marks_parts": None, "text": body, "has_diagram": fig, "pages": used,
                            "image": f"img9702/{qid}.png", "sections": secs,
                            "note": None if numbered or not e["qs"] else "number_from_page"})
        summary.append(f"{code}:" + "/".join(map(str, counts)))
    nex = sum(1 for s in summary for _ in s.split(":")[1].split("/"))
    print(f"Exercise {nex} 个，题 {len(out)} 道;各章每个 Exercise 的题数:")
    print(" ".join(summary))
    print(f"OCR 漏读、按页图补的题号 {len(lost)} 处:", " ".join(q[9:] for q in lost))
    print(f"页边题号/小问字母(OCR 读成 aside_text)并入 {len(margin)} 处:", " ".join(margin))
    print(f"OCR 漏读、按前后标号补回的小问标号 {len(lost_labels)} 处:", " ".join(lost_labels))
    for p in problems:
        print(p)
    os.makedirs(os.path.dirname(EX_OUT), exist_ok=True)
    json.dump({"pdf": os.path.basename(PDF), "questions": out}, open(EX_OUT, "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(f"-> {EX_OUT}")


def topics(rows):
    """topic, topic_name, topic_all, subtopic, subtopic_name for each row, among its chapter's sections."""
    from pipeline.tags import physics_topics as pt
    clf = pt.Classifier()
    out = []
    for r in rows:
        secs, text = r["sections"], r["text"]
        if len(secs) == 1:
            sec, ranked = secs[0], secs
        else:
            q = clf._unit(collections.Counter(pt.tokens(text)))
            terms = pt.term_scores(text)
            score = {s: sum(x * clf.vec[s].get(k, 0) for k, x in q.items()) + pt.TERM_WEIGHT * terms.get(s, 0)
                     for s in secs}
            ranked = sorted(secs, key=lambda s: -score[s])
            sec = ranked[0]
        comp = "4" if r["chapter"] in A_LEVEL else "2"
        subs = [c for _s, c, _h in clf.model.score(text, comp, "") if c.split(".")[0] == sec]
        sub = subs[0] if subs else None
        out.append({"topic": sec, "topic_name": clf.sec_name.get(sec), "topic_all": json.dumps(ranked),
                    "subtopic": sub, "subtopic_name": clf.sub_name.get(sub)})
    return out


def rows_for(data):
    """The rows of the exam-style questions, or of the exercises (ids "_xM_"): those have no
    marks, the tag "练习册 Exercise", and the exercise's number and title in topic_note."""
    qs = data["questions"]
    tops = topics(qs)
    rows = []
    for r, tp in zip(qs, tops):
        alevel = r["chapter"] in A_LEVEL
        comp = "4" if alevel else "2"
        ch = r["chapter"].lstrip("0")
        where = (f"Exercise {ch}.{r['exercise']} {r['exercise_title']}" if "exercise" in r else "Exam-style")
        rows.append({
            "id": r["id"], "syllabus": "9702", "component": comp,
            "component_name": "A Level Structured Questions" if alevel else "AS Level Structured Questions",
            "paper": f"9702/{comp}", "variant": "", "year": YEAR, "month": 0,
            "session": "CIE Physics 练习册", "series": SERIES, "q": r["q"],
            "parts": json.dumps(r["labels"]) if r["labels"] else None,
            "marks": r["marks"],
            "marks_parts": json.dumps(r["marks_parts"]) if r["marks_parts"] else None,
            **tp, "topic_source": "workbook",
            "topic_note": f"练习册第 {ch} 章 {r['chapter_title']} {where} 第 {r['q']} 题"
                          f"(书内第 {r['pages'][0] - OFFSET} 页)",
            "question_text": r["text"], "question_latex": r["text"], "q_quality": "ok",
            "ms_quality": "missing", "image": r["image"], "qp_pdf": f"{BOOK}.pdf",
            "qp_pages": json.dumps([p - 1 for p in r["pages"]]), "has_diagram": int(r["has_diagram"]),
            "tags": json.dumps(EX_TAGS if "exercise" in r else TAGS, ensure_ascii=False)})
    return rows


def add(write, exercises=False):
    data = json.load(open(EX_OUT if exercises else OUT, encoding="utf-8"))
    rows = rows_for(data)
    con = db.connect()
    ex = f"9702\\_{SERIES}\\_ch%\\_x%"
    where = "id LIKE ? ESCAPE '\\'" if exercises else "id LIKE ? ESCAPE '\\' AND id NOT LIKE ? ESCAPE '\\'"
    args = (ex,) if exercises else (f"9702\\_{SERIES}\\_%", ex)
    old = con.execute(f"SELECT COUNT(*) FROM questions WHERE {where}", args).fetchone()[0]
    print(f"{len(rows)} 题(库里已有 {old} 题，将替换)")
    print("主题:", collections.Counter(r["topic"] for r in rows).most_common())
    print("有小问的题:", sum(1 for r in rows if r["parts"]), ";有图:", sum(r["has_diagram"] for r in rows))
    if not write:
        print("未写入;加 --write 写入")
        return
    db.ensure_tags(con)
    con.execute(f"DELETE FROM q_fts WHERE id IN (SELECT id FROM questions WHERE {where})", args)
    con.execute(f"DELETE FROM questions WHERE {where}", args)
    cols = list(rows[0])
    con.executemany(f"INSERT INTO questions ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                    [[r[c] for c in cols] for r in rows])
    con.executemany("INSERT INTO q_fts (id, question_text, ms_text, topic_name) VALUES (?, ?, ?, ?)",
                    [(r["id"], r["question_text"], None, r["topic_name"]) for r in rows])
    con.commit()
    print(f"写入 {len(rows)} 题")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["patch-pdf", "extract", "add"])
    ap.add_argument("--exercises", action="store_true", help="the in-chapter exercises instead of the exam-style questions")
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    if a.cmd == "patch-pdf":
        patch_pdf()
    elif a.cmd == "extract":
        extract_exercises() if a.exercises else extract()
    else:
        add(a.write, a.exercises)


if __name__ == "__main__":
    main()

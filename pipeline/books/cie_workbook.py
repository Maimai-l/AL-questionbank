#!/usr/bin/env python3
"""The exam-style questions of the Cambridge 9702 Physics Workbook (Sang & Jones).

    python3 -I pipeline/books/ocr_book_pages.py ocr raw/textbooks/cie_phy_wb.pdf cie_phy_wb --from 1 --to 289 --chunk 73
    python3 -I pipeline/books/cie_workbook.py patch-pdf
    python3 -I pipeline/books/ocr_book_pages.py ocr raw/book_questions/cie_phy_wb/cie_phy_wb_patch.pdf cie_phy_wb_patch --from 1 --to 1
    python3 -I pipeline/books/cie_workbook.py extract
    python3 pipeline/books/cie_workbook.py add --write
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
         recognised by templates from the "[n]" the OCR did read. A question starts at
         a text block "N ..." (N in order), or where the OCR lost the number, at the text
         after a "[Total]", and ends at "[Total: n]". A part label is taken only when it
         is the next one expected (Labels; also two plain cases of a lost label), so that
         a line that happens to begin with "a" is not a part. Each "[n]" goes after the
         line beside it. The crop of a question is its rows on each page, stacked
         (150 dpi, 16-level grey, data/img9702/9702_pwb_ch01_q01.png); figures are saved
         as data/img9702/fig/9702_pwb_ch01_q01_01.jpg and linked from the text, which
         writes the labels as "(a)", "(i)" like the papers. The parts and marks are those
         of the image's marks where they add up to the total, else of the OCR's; where
         neither does, only the total is recorded. Writes
         raw/book_questions/cie_phy_wb/questions.json and the chapter table
         pipeline/books/tables/cie_phy_wb.json (for sources.py).
add      writes the rows: id 9702_pwb_ch01_q01 (chP1, chP2 for the practical chapters),
         series pwb, component 2 for the AS chapters (1-15, P1) and 4 for the A Level
         ones (16-31, P2), tags 精选 + the workbook. The topic is the chapter's syllabus
         section(s) (CHAPTERS); where a chapter covers more than one, physics_topics'
         classifier chooses among them, and the subtopic is the syllabus model's best
         inside the section (topic_source 'workbook', which physics_topics.py leaves
         alone). No mark scheme. Dry run unless --write.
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
LABEL = re.compile(r"^(?:\(\s*)?([a-h]|i{1,3}|iv|vi{0,3}|ix)(?:\s*\))?\s+(?=\S)")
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


def lines_of(item):
    """A text block cut into its lines, each with a share of the block's height in
    proportion to its length (OCR joins a paragraph's wrapped lines into one)."""
    p, x0, y0, x1, y1, lab, t = item
    lines = [l for l in t.split("\n") if l.strip()]
    if lab not in TEXTY or len(lines) < 2:
        return [item]
    wts = [max(1, -(-len(re.sub(r"\$[^$]*\$", "xxxx", l)) // 75)) for l in lines]
    out, y = [], y0
    for l, wt in zip(lines, wts):
        dy = (y1 - y0) * wt / sum(wts)
        out.append((p, x0, y, x1, y + dy, lab, l))
        y += dy
    return out


def stream(ocr, first, y_head, pages, strip=None):
    """The blocks in reading order: [(page, x0, y0, x1, y1, label, text)], each text block
    cut into lines, marks after the line beside them. With strip ({page: [(y0, y1, kind,
    value)]}, the second reading), the marks are that reading's and "[n]" are taken off
    the text lines; its "[Total]" are added where this reading has none."""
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
            if x0 >= SIDEBAR * w:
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
            at = None
            for k, it in enumerate(body):
                if it[5] in TEXTY + ("display_formula", "figure_title") and it[2] - 6 <= cy <= it[4] + 6:
                    at = k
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
    the OCR lost where that is plain: "b" as the first label (so "a" came before it) and
    "i" after "ii" (so a new letter came before it). take() returns the labels to record."""

    def __init__(self):
        self.letter, self.roman = None, None

    def take(self, v):
        nxt_letter = "a" if self.letter is None else chr(ord(self.letter) + 1)
        nxt_roman = "i" if self.roman is None else ROMAN[ROMAN.index(self.roman) + 1] \
            if self.roman in ROMAN[:-1] else None
        if v == nxt_roman and (self.letter or v != "i" or self.roman is None):
            if v == "i" and nxt_letter == "i" and self.letter == "h":
                self.letter, self.roman = "i", None      # the ninth part, not a sub-part
                return ["i"]
            self.roman = v
            return [v]
        if v == nxt_letter:
            self.letter, self.roman = v, None
            return [v]
        if v == "b" and self.letter is None and self.roman is None:
            self.letter = "b"
            return ["a?", "b"]                           # "a" goes before the marks already read
        if v == "i" and self.roman and self.letter and nxt_letter <= "h":
            self.letter, self.roman = nxt_letter, "i"
            return [nxt_letter, "i"]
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


def render(doc, ocr, items, path):
    """The question's rows on each page, stacked, as a 16-level PNG; the pages used."""
    import pymupdf
    groups = []
    for it in items:
        if groups and groups[-1][0] == it[0]:
            groups[-1][1].append(it)
        else:
            groups.append((it[0], [it]))
    tiles = []
    for p, its in groups:
        w, h, _ = ocr[p]
        page = doc[p - 1]
        k = page.rect.width / w
        x0, x1 = columns(ocr, [p])
        x0 = min([x0] + [i[1] for i in its])
        x1 = max([x1] + [i[3] for i in its])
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
    return [p for p, _ in groups]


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


def text_of(doc, ocr, qid, items):
    """The question as markdown (labels as "(a)", figures linked), its tokens
    [("label", "a"), ("marks", 2)] and whether it has a figure."""
    paras, toks, nfig, lab, first_mark = [], [], 0, Labels(), None
    for it in items:
        kind, t = it[5], it[6]
        if kind in ("image", "chart"):
            nfig += 1
            name = f"{qid}_{nfig:02d}.jpg"
            pc = figure(doc, ocr, it, os.path.join(IMG, "fig", name))
            paras.append(f'<div style="text-align: center;"><img src="img9702/fig/{name}" alt="Image" '
                         f'width="{pc}%" /></div>')
            continue
        if kind == "mark":
            v = int(MARK.match(t).group(1))
            toks.append(("marks", v))
            if paras:
                paras[-1] = paras[-1].rstrip() + f" [{v}]"
                first_mark = first_mark if first_mark is not None else len(paras) - 1
            continue
        if kind == "total" or not t:
            continue
        if kind == "display_formula":
            paras.append(t)
            continue
        lines = []
        for line in t.split("\n"):
            s = line.strip()
            if not paras and not lines:
                s = QSTART.sub("", s, count=1)
            head = ""
            while (m := LABEL.match(s)):
                got = lab.take(m.group(1))
                if not got:
                    break
                for v in got:
                    if v == "a?":                       # before the first mark read so far
                        k = next((i for i, tk in enumerate(toks) if tk[0] == "marks"), len(toks))
                        toks.insert(k, ("label", "a"))
                        if first_mark is not None:
                            paras[first_mark] = "(a) " + paras[first_mark]
                        continue
                    toks.append(("label", v))
                    head += f"({v}) "
                s = s[m.end():]
            for v in re.findall(r"\[\s*(\d{1,2})\s*\]", s):
                toks.append(("marks", int(v)))
            lines.append(head + s)
        paras.append("\n".join(lines))
    return "\n\n".join(p for p in paras if p.strip()).strip(), toks, nfig > 0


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
    import pymupdf
    from pipeline.split.wph_papers import parts_of
    doc = pymupdf.open(PDF)
    ocr = ocr_pages()
    strip, nt, low = scan_marks(doc, ocr, *exam_page_list(ocr))
    print(f"页图上找到分值 {sum(len(v) for v in strip.values())} 处;数字模板 {nt},难分 {low} 个")
    os.makedirs(os.path.join(IMG, "fig"), exist_ok=True)
    for f in glob.glob(os.path.join(IMG, "fig", f"9702_{SERIES}_*")):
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
            body = toks = fig = labels = marks = None
            for its, tot in readings:
                b_, t_, f_ = text_of(doc, ocr, qid, its)
                lb, mk = parts_of(n, t_)
                if body is None:
                    body, toks, fig, labels, marks = b_, t_, f_, lb, mk
                total = total or tot
                if total and ((lb and sum(mk) == total) or (not lb and (sum(v for k, v in t_ if k == "marks") or total) == total)):
                    body, toks, fig, labels, marks = b_, t_, f_, lb, mk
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
            if labels and total and sum(marks) != total:
                problems.append(f"{qid}: 小问分值合计 {sum(marks)} ≠ {total},只记总分")
                marks = None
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
    qs = data["questions"]
    tops = topics(qs)
    rows = []
    for r, tp in zip(qs, tops):
        alevel = r["chapter"] in A_LEVEL
        comp = "4" if alevel else "2"
        rows.append({
            "id": r["id"], "syllabus": "9702", "component": comp,
            "component_name": "A Level Structured Questions" if alevel else "AS Level Structured Questions",
            "paper": f"9702/{comp}", "variant": "", "year": YEAR, "month": 0,
            "session": "CIE Physics 练习册", "series": SERIES, "q": r["q"],
            "parts": json.dumps(r["labels"]) if r["labels"] else None,
            "marks": r["marks"],
            "marks_parts": json.dumps(r["marks_parts"]) if r["marks_parts"] else None,
            **tp, "topic_source": "workbook",
            "topic_note": f"练习册第 {r['chapter'].lstrip('0')} 章 {r['chapter_title']} Exam-style 第 {r['q']} 题"
                          f"(书内第 {r['pages'][0] - OFFSET} 页)",
            "question_text": r["text"], "question_latex": r["text"], "q_quality": "ok",
            "ms_quality": "missing", "image": r["image"], "qp_pdf": f"{BOOK}.pdf",
            "qp_pages": json.dumps([p - 1 for p in r["pages"]]), "has_diagram": int(r["has_diagram"]),
            "tags": json.dumps(TAGS, ensure_ascii=False)})
    return rows


def add(write):
    data = json.load(open(OUT, encoding="utf-8"))
    rows = rows_for(data)
    con = db.connect()
    pattern = f"9702\\_{SERIES}\\_%"
    old = con.execute("SELECT COUNT(*) FROM questions WHERE id LIKE ? ESCAPE '\\'", (pattern,)).fetchone()[0]
    print(f"{len(rows)} 题(库里已有 {old} 题，将替换)")
    print("主题:", collections.Counter(r["topic"] for r in rows).most_common())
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
                    [(r["id"], r["question_text"], None, r["topic_name"]) for r in rows])
    con.commit()
    print(f"写入 {len(rows)} 题")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["patch-pdf", "extract", "add"])
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    {"patch-pdf": patch_pdf, "extract": extract}.get(a.cmd, lambda: add(a.write))()


if __name__ == "__main__":
    main()

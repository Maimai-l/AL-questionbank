#!/usr/bin/env python3
"""Edexcel IAL Physics (WPH) past papers into the bank.

    python3 pipeline/fetch/fetch_pearson.py list && python3 pipeline/fetch/fetch_pearson.py get --units 1
    python3 -I pipeline/split/wph_papers.py extract [--units 1] [--series j23 ...]
    python3 pipeline/ocr/ocr.py raw/wph/work/ocr_input.json data/imgWPH raw/ocr/q_WPH_papers.jsonl 4 \\
        --pack 10 --figures data/imgWPH/fig
    python3 pipeline/split/wph_papers.py add [--units 1] [--write]
    python3 pipeline/text/split_parts.py --syllabus WPH --write
    python3 pipeline/split/wph_papers.py schemes [--units 1] [--write]    # after a change to split_ms

Papers come from raw/wph/qp/WPH_j23_qp_11.pdf, schemes from raw/wph/ms/ (fetch_pearson.py).

extract  splits each question paper and its mark scheme, checks them against each other,
         crops one image per question (150 dpi, 16-level grey, as 9702) to
         data/imgWPH/WPH_j23_11_q05.png and writes raw/wph/work/<paper>.json and
         raw/wph/work/ocr_input.json (the images ocr.py has not read yet).
add      writes the rows (replacing those of the same papers) and copies the PDFs to
         data/papers/ (with the examiner report, raw/wph/er/WPH_j23_er_14.pdf, where there is one). Dry run unless --write.
schemes  rewrites ms_text of the rows already in the bank from the papers extract has just
         split, where the scheme parser now reads them differently; nothing else of the row
         changes, so the corrections and topics written since stay. Papers with problems and
         rows whose marks or answer would change are listed and left alone. Run
         split_parts.py --syllabus WPH afterwards. Dry run unless --write.

Question paper. Section A of units 1, 2, 4 and 5 is ten multiple-choice questions; the
rest are structured. A question starts at its number in the left margin ("11<tab>A stone
...", x < 50) and ends at "(Total for Question 11 = 3 marks)", over pages; pages that say
BLANK PAGE are skipped. The crop is x 28-562 (the margins hold "DO NOT WRITE IN THIS
AREA"), y 45-792 (the barcode is below), each piece trimmed to its ink. Part labels
("(a)", "(i)") open a line at x < 130; a part's marks "(2)" stand alone at the right
(x > 450). The numbers must run 1, 2, 3 ... and the Totals must add up to the paper's
80 / 50 / 90 marks.

Mark scheme. A table: Question Number (x < 112; the answer column starts near 115) | Answer | the marks "(1)" of each
point (x 455-500) | the part's total (x > 500), with "Total for question 13 | 8" closing
a question. Stored as lib/scheme.py rows: "13(a)(i)  Zero resultant force  |  (1)";
lines without a mark (examples of calculation, notes) continue the row above. The parts'
totals must add up to the question's Total in the paper. Multiple choice: "The correct
answer is C" gives `answer`; the reasons for A, B, D follow as continuation lines.

Text layers keep superscripts and subscripts as smaller spans off the baseline; they are
written as Unicode (10², m s⁻¹) where every character has a form, else as ^{...} / _{...}.
"""
import argparse, glob, json, os, re, shutil, sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from lib import db, paths, png16  # noqa: E402

RAW = os.path.join(paths.RAW, "wph")
WORK = os.path.join(RAW, "work")
IMG = os.path.join(paths.DATA, "imgWPH")
OCR_CACHE = os.path.join(paths.RAW, "ocr", "q_WPH_papers.jsonl")
DPI = 150
ZOOM = DPI / 72.0
X0, X1, TOP, BOTTOM = 28, 562, 45, 792
UNITS = {"1": "Mechanics and Materials", "2": "Waves and Electricity", "3": "Practical Skills in Physics I",
         "4": "Further Mechanics, Fields and Particles",
         "5": "Thermodynamics, Radiation, Oscillations and Cosmology", "6": "Practical Skills in Physics II"}
PAPER_TOTAL = {"1": 80, "2": 80, "3": 50, "4": 90, "5": 90, "6": 50}
MCQ_UNITS = "1245"
MONTH = {"j": (1, "January"), "s": (6, "June"), "o": (10, "October")}
NAME = re.compile(r"WPH_([jso]\d\d)_(qp|ms)_1(\d)([au]?)\.pdf$")
QSTART = re.compile(r"^\*?\s*(\d{1,2})(?:\s+(?=\S)|$)")   # "*14\t": the whole question assesses writing
QTOTAL = re.compile(r"\(\s*Total\s+for\s+Question\s+\*?\s*(\d+)\s*=\s*(\d+)\s*marks?\s*\)", re.I)   # "Question *15"
LEAD = re.compile(r"^\*?\s*\((?:[a-h]|i{1,3}|iv|vi{0,3}|ix|x)\)\s*\*?\s*")   # "*(c)": a quality-of-writing part
PMARK = re.compile(r"^\((\d{1,2})\)$")

SUP = dict(zip("0123456789+-−–=()n", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁻⁻⁼⁽⁾ⁿ"))
SUB = dict(zip("0123456789+-−=()", "₀₁₂₃₄₅₆₇₈₉₊₋₋₌₍₎"))


def script(text, table, mark):
    t = text.strip()
    if t and all(c in table for c in t):
        return "".join(table[c] for c in t)
    return f"{mark}{{{t}}}" if t else ""


def decode(t):
    """A span of the 2019 papers whose font has lost its ToUnicode map: every code is the
    glyph's index, 29 below the character ("$Q\\x03HOHFWULF" = "An electric"); its spaces
    are \\x03, and a real space (0x20) stays one. Characters above 0x5f are left as they are."""
    return "".join(chr(ord(c) + 29) if ord(c) < 0x60 and c != " " else c for c in t)


_SHIFTED = {}


def shifted_doc(doc):
    """Whether some page of the document has a font that lost its map (the 2019 papers)."""
    if doc.name not in _SHIFTED:
        _SHIFTED[doc.name] = any("\x03" in p.get_text() for p in doc)
    return _SHIFTED[doc.name]


def page_dict(page):
    d = page.get_text("dict")
    spans = [sp for b in d["blocks"] for l in b.get("lines", []) for sp in l["spans"]]
    # a span of a font that lost its map: "\x03" spaces, or (the superscript "\xed\x14" = "−1")
    # other codes below 0x20 in a font that has "\x03" spans on the page, or a span of nothing
    # else in a paper that has such fonts; the font's spans of plain characters are right, and
    # the control codes of the other years' papers are symbols, not shifted text
    bad = {sp["font"] for sp in spans if "\x03" in sp["text"]}
    for sp in spans:
        t = sp["text"].strip()
        if "\x03" in t or sp["font"] in bad and any(ord(c) < 0x20 for c in t) or \
                t and all(ord(c) < 0x20 or c == "\xed" for c in t) and shifted_doc(page.parent):   # "\xed\x15": "−2"
            sp["text"] = decode(sp["text"]).replace("\xed", "−")
    return d


def line_text(line):
    """A text line with its superscripts and subscripts written out (10², m s⁻¹, Ek_{max})."""
    spans = [s for s in line["spans"] if s["text"].strip()]
    if not spans:
        return ""
    main = max(spans, key=lambda s: len(s["text"].strip()))
    base, size = main["origin"][1], main["size"]
    out = ""
    for s in line["spans"]:
        t = s["text"]
        if t.strip() and s["size"] < 0.85 * size:
            if s["origin"][1] < base - 1:
                t = script(t, SUP, "^")
            elif s["origin"][1] > base + 1:
                t = script(t, SUB, "_")
        out += t
    return out.translate(MATH_GLYPHS)


def merged_lines(page):
    """The page's horizontal text lines, with a superscript or subscript that the PDF keeps
    as a line of its own ("–1" after "3.8 m s") put back into the line it belongs to:
    a line in smaller type that overlaps a larger line vertically and starts at most
    2 pt before or 30 pt after its end."""
    ls = []
    for b in page_dict(page)["blocks"]:
        if b["type"]:
            continue
        for l in b["lines"]:
            spans = [s for s in l["spans"] if s["text"].strip()]
            if spans and abs(l["dir"][0] - 1) <= 0.01:
                ls.append({"bbox": list(l["bbox"]), "spans": list(l["spans"]),
                           "size": max(spans, key=lambda s: len(s["text"].strip()))["size"]})
    ls.sort(key=lambda l: -l["size"])
    big = []
    for l in ls:
        x0, y0, x1, y1 = l["bbox"]
        host = next((h for h in big if l["size"] < 0.85 * h["size"]
                     and min(y1, h["bbox"][3]) - max(y0, h["bbox"][1]) > 0.3 * (y1 - y0)
                     and h["bbox"][0] - 2 <= x0 <= h["bbox"][2] + 30), None)
        if host:
            host["spans"] = sorted(host["spans"] + l["spans"], key=lambda s: s["bbox"][0])
            host["bbox"][2] = max(host["bbox"][2], x1)
        else:
            big.append(l)
    return big


def page_lines(page):
    """(x0, y0, x1, y1, text) of the horizontal text lines inside the content area."""
    out = []
    fx0, fx1, top, bottom = frame(page)
    for l in merged_lines(page):
        x0, y0, x1, y1 = l["bbox"]
        t = line_text(l).strip()
        if t and top <= y0 and y1 <= bottom and fx0 <= x0 and x1 <= fx1 + 10:
            out.append((x0, y0, x1, y1, t))
    return sorted(out, key=lambda r: (round(r[1]), r[0]))


FOOT = re.compile(r"^(\*[A-Z0-9]+\*|Turn over|\d{1,2})$")


def frame(page):
    """(x0, x1, top, bottom) of the page's content: inside X0..X1 and TOP..BOTTOM, and also
    clear of the margins printed upright ("DO NOT WRITE IN THIS AREA", which some papers
    put at x 547-590) and above the footer (barcode, page number, "Turn over")."""
    key = (page.parent.name, page.number)
    if key in _FRAMES:
        return _FRAMES[key]
    w, h = page.rect.width, page.rect.height
    x0, x1, bottom = X0, X1, BOTTOM
    for b in page.get_text("dict")["blocks"]:
        for l in b.get("lines", []):
            t = "".join(sp["text"] for sp in l["spans"]).strip()
            bx0, by0, bx1, by1 = l["bbox"]
            if abs(l["dir"][0]) < 0.5 and "DO NOT WRITE" in t:
                if bx1 < w / 2:
                    x0 = max(x0, bx1 + 3)
                else:
                    x1 = min(x1, bx0 - 3)
            elif by0 > 0.9 * h and FOOT.match(t):       # page number, barcode: below y 758 (barcode at 768
                                                             # in January 2019; a "2" of a fraction at 752 is not one)
                bottom = min(bottom, by0 - 3)
    _FRAMES[key] = (x0, x1, TOP, bottom)
    return _FRAMES[key]


_FRAMES = {}


def ink_rows(page, y0, y1):
    import pymupdf
    y0, y1 = max(0, y0), min(page.rect.height, y1)
    if y1 - y0 < 2:
        return None
    x0, x1, _, _ = frame(page)
    pix = page.get_pixmap(clip=pymupdf.Rect(x0, y0, x1, y1), colorspace=pymupdf.csGRAY, alpha=False)
    w, h, s = pix.width, pix.height, pix.samples
    rows = [y for y in range(h) if min(s[y * w:(y + 1) * w]) < 160]
    if not rows:
        return None
    k = (y1 - y0) / h
    return y0 + rows[0] * k, y0 + (rows[-1] + 1) * k


def render(doc, pieces, path):
    """Stack the pieces [(page, y0, y1)] (page 0-based) into one PNG, 12 pt apart."""
    import pymupdf
    gap = int(12 * ZOOM)
    tiles = [doc[p].get_pixmap(matrix=pymupdf.Matrix(ZOOM, ZOOM), alpha=False, colorspace=pymupdf.csGRAY,
                               clip=pymupdf.Rect(frame(doc[p])[0], y0, frame(doc[p])[1], y1))
             for p, y0, y1 in pieces]
    w, h = max(t.width for t in tiles), sum(t.height for t in tiles) + gap * (len(tiles) - 1)
    out = pymupdf.Pixmap(pymupdf.csGRAY, pymupdf.IRect(0, 0, w, h), False)
    out.clear_with(255)
    y = 0
    for t in tiles:
        t.set_origin(0, y)
        out.copy(t, t.irect)
        y += t.height + gap
    png16.save_pixmap(out, path)


# ------------------------------------------------------------------ question paper

SHARED = re.compile(r"^Questions (\d+) and (\d+) (?:both )?(?:refer|relate)\b")


def split_qp(path, unit):
    """[{n, total, pieces[(page, y0, y1)], lines[...], tokens[...]}] of one question paper."""
    import pymupdf
    doc = pymupdf.open(path)
    pages = [page_lines(p) for p in doc]
    blank = {i for i, ls in enumerate(pages) if any(t.strip().upper() == "BLANK PAGE" for *_, t in ls)}
    marks = []                     # ("start", page, y, n) / ("end", page, y, n, total)
    expect = 1
    # the question-number column: where "1" starts (x 42 on most papers, 65 on January 2019)
    # (the last "1" at the left before "(Total for Question 1 = ...)")
    qcol = 42
    for ls in pages:
        for x0, y0, x1, y1, t in ls:
            if x0 < 100 and (m := QSTART.match(t)) and m.group(1) == "1":
                qcol = x0
            if (e := QTOTAL.search(t)) and e.group(1) == "1":
                break
        else:
            continue
        break
    for i, ls in enumerate(pages):
        for x0, y0, x1, y1, t in ls:
            m = QSTART.match(t)
            if m and x0 < qcol + 8 and int(m.group(1)) == expect:
                marks.append(("start", i, y0, expect))
                expect += 1
            for e in QTOTAL.finditer(t):
                marks.append(("end", i, y1, int(e.group(1)), int(e.group(2))))

    def cut(p0, top, p1, bottom):
        """[(page, y0, y1)] of what is printed from top of page p0 to bottom of page p1."""
        pieces = []
        for p in range(p0, p1 + 1):
            if p in blank:
                continue
            y0 = top if p == p0 else frame(doc[p])[2]
            y1 = bottom if p == p1 else frame(doc[p])[3]
            ink = ink_rows(doc[p], y0, y1)
            # text lines count as well as ink: some marks are printed in light grey ("(2)" at
            # grey 169 on October 2019 unit 2 p. 25), lighter than the ink threshold
            txt = [r for r in pages[p] if r[1] >= y0 - 1 and r[3] <= y1 + 1
                   and (not ink or r[1] + r[3] > 2 * ink[1] or r[1] + r[3] < 2 * ink[0])   # only lines the ink missed,
                   and re.sub(r"[.\s…]", "", r[4])]                      # not the dotted answer lines
            if txt:
                lo, hi = min(r[1] for r in txt), max(r[3] for r in txt)
                ink = (min(ink[0], lo), max(ink[1], hi)) if ink else (lo, hi)
            if ink:
                pieces.append((p, max(y0, ink[0] - 4), min(y1, ink[1] + 4)))
        return pieces

    def plain(pieces):
        return "\n".join(re.sub(r"\.{6,}", "", r[4]).rstrip() for p, y0, y1 in pieces for r in pages[p]
                         if r[3] > y0 and r[1] < y1 and re.sub(r"[.\s…]", "", r[4]))      # answer lines left out

    # "Questions 9 and 10 refer to the following information. ...": what is printed from there to
    # the start of the first of them belongs to each
    shared = {}
    for i, ls in enumerate(pages):
        for x0, y0, x1, y1, t in ls:
            if h := SHARED.match(t):
                a, b = int(h.group(1)), int(h.group(2))
                at = next((m for m in marks if m[0] == "start" and m[3] == a), None)
                if not at or (at[1], at[2]) < (i, y0):
                    raise ValueError(f"{os.path.basename(path)}: 第 {a}、{b} 题的共用题干不在第 {a} 题之前")
                shared.update(dict.fromkeys(range(a, b + 1), cut(i, y0 - 3, at[1], at[2] - 3)))
    qs = []
    for k, m in enumerate(marks):
        if m[0] != "start":
            continue
        end = next((e for e in marks[k + 1:] if e[0] == "end" and e[3] == m[3]), None)
        if end is None:
            raise ValueError(f"{os.path.basename(path)}: 第 {m[3]} 题找不到 Total")
        nxt = next((e for e in marks[k + 1:] if e[0] == "start"), None)
        if nxt and (end[1], end[2]) > (nxt[1], nxt[2]):
            raise ValueError(f"{os.path.basename(path)}: 第 {m[3]} 题的 Total 在第 {nxt[3]} 题开始之后")
        pieces = cut(m[1], m[2] - 3, end[1], end[2] + 3)
        lines = [(p, r) for p, y0, y1 in pieces for r in pages[p] if r[3] > y0 and r[1] < y1]
        qs.append({"n": m[3], "total": end[4], "pieces": shared.get(m[3], []) + pieces,
                   "text": "\n".join(plain(c) for c in (shared.get(m[3], []), pieces) if c),
                   "tokens": tokens([r for _, r in lines], m[3])})
    return doc, qs


def tokens(rows, n):
    """Part labels and printed marks in reading order: [("label", "a"), ("label", "i"), ("marks", 2)]."""
    out = []
    for k, (x0, y0, x1, y1, t) in enumerate(rows):
        if k == 0:
            t = QSTART.sub("", t)                 # the question's own number
        elif x0 < 130:                            # "17 (b) (i)": the number printed again with each part
            t = re.sub(rf"^\*?\s*{n}\s+(?=\*?\s*\()", "", t)   # (1A paper, June 2026)
        if x0 < 130:
            while True:
                m = LEAD.match(t)
                if not m:
                    break
                out.append(("label", re.search(r"\(([a-z]+)\)", m.group(0)).group(1)))
                t = t[m.end():]
        if x0 > 450 and PMARK.match(t):
            out.append(("marks", int(PMARK.match(t).group(1))))
    return out


def parts_of(n, toks):
    """(["13(a)(i)", "13(a)(ii)", ...], [2, 1, ...]) from the labels and marks; (None, None)
    when the question has no labels. A roman numeral after a letter is a sub-part; "(i)" with
    no letter open is a part of its own."""
    labels, marks, letter, roman = [], [], None, None
    for k, v in toks:
        if k == "label":
            if re.fullmatch(r"i{1,3}|iv|vi{0,3}|ix|x", v) and (letter or v != "i" or roman):
                roman = v
            else:
                letter, roman = v, None
            continue
        if letter is None and roman is None:
            continue
        lab = f"{n}" + (f"({letter})" if letter else "") + (f"({roman})" if roman else "")
        if labels and labels[-1] == lab:
            marks[-1] += v
        else:
            labels.append(lab)
            marks.append(v)
    return (labels, marks) if labels else (None, None)


def mcq_options(text):
    """{"A": "displacement", ...} from the text layer's option lines."""
    opts, cur = {}, None
    for ln in text.splitlines():
        m = re.match(r"^([A-D])(?:\t|\s+)(.*)$", ln)
        if m and (cur is None or ord(m.group(1)) == ord(cur) + 1) and (m.group(1) == "A" or cur):
            cur = m.group(1)
            opts[cur] = m.group(2).strip()
        elif cur and not QTOTAL.search(ln):
            opts[cur] = (opts[cur] + " " + ln.strip()).strip()
    return opts if list(opts) == list("ABCD") else None


# ------------------------------------------------------------------ mark scheme

# "15(b) (i)" too, and "11a", "11bii" (some 2019-2023 unit 2 schemes print no brackets)
_SUB = (r"(?:\s?\([a-z]+\))*|[a-h](?:\s?\(?(?:i{1,3}|iv|vi{0,3}|ix|x)\)?)?"
        r"|\s?\((?:[a-h])\)\s?(?:i{1,3}|iv|vi{0,3})")             # also "17b(ii)", "(b)ii"
QN = re.compile(r"^\*?\s*(\d{1,2})(" + _SUB + r")\s*\*?$")
QN_SPLIT = re.compile(r"^\*?\s*(\d{1,2})((?:\([a-z]+\))*)\s*\*?\s+(.+)$")


def sub_label(t):
    """"(b) (i)", "bii", "b ii", "(b)ii", "b(ii)" -> "(b)(ii)"."""
    t = t.replace(" ", "")
    m = re.fullmatch(r"\(?([a-h])\)?\(?(i{1,3}|iv|vi{0,3}|ix|x)?\)?", t)
    if m and not re.fullmatch(r"(?:\([a-z]+\))+", t):
        return f"({m.group(1)})" + (f"({m.group(2)})" if m.group(2) else "")
    return t
QN_SUB = re.compile(r"^\(([ivx]+)\)$")        # "(ii)" on its own under "15(b)": 15(b)(ii)


MCQ_ANSWER = re.compile(r"(?:The\s+)?(?:only\s+)?correct\s+answer\s+(?:is\s+)?([A-D])\b"
                        r"|([A-D])\s+is\s+the\s+(?:only\s+)?correct\s+answer", re.I)
QNX = 112   # question-number column until a header row gives it; a number at the start of an answer line (x ≈ 128) is not one


MATH_ALNUM = re.compile(r"[\U0001D400-\U0001D7FF]+")


def math_doubled(doc):
    """True when the scheme writes each letter of its equations twice ("𝑚𝑚𝑔𝑔ℎ" for "mgh"):
    some years' schemes do so throughout, the others never."""
    runs = [m for page in doc for m in MATH_ALNUM.findall(page.get_text())]
    return bool(runs) and all(len(m) % 2 == 0 and m[::2] == m[1::2] for m in runs)


def fold_math(t, doubled):
    """Equation letters (𝑣, 𝑭, 𝟐) as plain ones, once each."""
    import unicodedata

    def one(m):
        x = m.group(0)[::2] if doubled and len(m.group(0)) % 2 == 0 else m.group(0)
        return unicodedata.normalize("NFKC", x)
    t = t.translate(MATH_GLYPHS)
    return MATH_ALNUM.sub(one, t)


# large brackets and the root sign of Word equations, which the text layer maps to
# unrelated letters
# unrelated letters; and the Symbol font's private-use codes
MATH_GLYPHS = str.maketrans({"ቀ": "(", "ቁ": ")", "ඥ": "√", "൫": "(", "൯": ")",
                             "\uf0b4": "×", "\uf0cd": "×", "\uf02d": "−", "\uf044": "Δ", "\uf071": "θ",
                             "\uf0b0": "°", "\uf0b7": "•", "\uf070": "π", "\uf072": "ρ", "\uf053": "Σ",
                             "\uf066": "φ", "\uf073": "σ", "\uf0b1": "±", "\uf06c": "λ", "\uf06d": "μ",
                             "\uf068": "η", "\uf077": "ω", "\uf057": "Ω", "\uf0a3": "≤", "\uf0b3": "≥",
                             "\uf0bb": "≈", "\uf0ae": "→"})


def stem_line(l):
    """A line of the question repeated in the scheme, in shaded rows above each part's answer
    (purple PlusJakartaSans, the scheme's heading style; WPH14 January 2026 1A)."""
    sp = [x for x in l["spans"] if x["text"].strip()]
    return bool(sp) and all(x["color"] == 0x512EAB and x["font"].startswith("PlusJakartaSans") for x in sp)


MCQ_CELL = re.compile(r"(?m)^\s*(\d{1,2})[ \t]*\n+\s*((?:The\s+)?(?:only\s+)?correct\s+answer\s+(?:is\s+)?([A-D])\b|([A-D])[ \t]*$)", re.I)


def mcq_cells(doc):
    """{n: (letter, [line, ...])} of questions 1-10 in the order the file stores the text. Where the
    number is centred in a cell of several lines (WPH14 October 2021, January and June 2022), the
    rows by height give each question the reasons, and so the answer, of the next one."""
    text = "\n".join(p.get_text() for p in doc)
    found, n, end = {}, 1, 0
    marks = list(MCQ_CELL.finditer(text))
    for k, m in enumerate(marks):
        if int(m.group(1)) != n or n > 10:
            continue
        stop = marks[k + 1].start() if k + 1 < len(marks) else len(text)
        lines = [m.group(2)] if m.group(3) else []
        lines += [x.strip() for x in text[m.end():stop].split("\n")] if m.group(3) else []
        keep = []
        for x in lines:
            if re.fullmatch(r"\(?1\)?|Question.*|Number|Answer|Mark", x):
                break
            if x:
                keep.append(x)
        found[n] = ((m.group(3) or m.group(4)).upper(), keep)
        n += 1
    return found if n == 11 else {}


def split_ms(path, mcq=False):
    """{n: {"parts": {label: total}, "rows": [...], "total": int|None, "answer": letter|None}}."""
    import pymupdf
    doc = pymupdf.open(path)
    doubled = math_doubled(doc)
    out, cur, curq = {}, None, None
    qnx, mkx = QNX, 500
    hm_prev = None
    carry = None
    started = False
    for i, page in enumerate(doc):
        ls = []
        for b in page_dict(page)["blocks"]:
            if b["type"]:
                continue
            for l in b["lines"]:
                t = fold_math(line_text(l), doubled).strip()
                if t and stem_line(l) and not re.match(r"(Questio|Number|Answer|Additional|Marks?$|Total for|\(?\d{1,2}\)?$)", t):
                    continue
                if t == str(i + 1) and l["bbox"][1] > page.rect.height - 45:
                    continue                   # the page number, under "Mark" (unit 5, October 2020)
                if t:
                    t = re.sub(r"^(\*?\s*\d{1,2})\(([a-h])\(", r"\1(\2)(", t)    # "12(b(i)" (June 2022)
                    t = re.sub(r"^(\*?\s*\d{1,2}\([a-h]\))\(\s+([ivx]+)\)", r"\1(\2)", t)   # "17(b)( i)" (June 2026)
                    t = re.sub(r"^(\*?\s*\d{1,2})([a-h])\)", r"\1(\2)", t)    # "19d)" (January 2026 1A)
                    t = re.sub(r"^(\d{1,2})I\(i\)(\(ii\))?$", lambda m: m[1] + "(c)" + (m[2] or "(i)"), t)   # "18I(i)(ii)" (ditto, unit 5)
                    if t.replace(" ", "") in ("Question", "QuestionNumber"):   # "Questio n" (October 2021)
                        t = t.replace(" ", "").replace("nN", "n N")
                    ls.append((l["bbox"][0], l["bbox"][1], l["bbox"][2], l["bbox"][3], t))
        ls.sort(key=lambda r: (round(r[1]), r[0]))
        if not started:
            started = any(t.startswith("Questio") for x0, *_, t in ls if x0 < 140) and \
                any(t in ("Answer", "Acceptable Answer") for *_, t in ls)
            if not started:
                continue
        # the columns, from the header row where the page has one: the question number starts
        # under "Question" (answers start 40+ pt to its right); a "(1)" left of "Mark" is one
        # mark, a "(3)" or "3" under "Mark" is the part's total (x 442-520 over the years)
        # (the first header of the page: tables inside an answer have their own "Mark")
        # ("Questio" / "n" / "Number" in a narrow column, WPH14 January 2026 1A)
        hq = next((x0 for x0, y0, x1, y1, t in ls if t in ("Question", "Question Number", "Questio") and x0 < 200), None)
        hm = next((x0 for x0, y0, x1, y1, t in ls if t in ("Mark", "Marks") and x0 > 300), None)
        xs = sorted({round(x0) for x0, y0, x1, y1, t in ls if x0 > 380 and re.fullmatch(r"\(?\d{1,2}\)?", t)})
        if hq is not None and hm is not None:
            qnx, mkx, hm_prev = hq + 25, hm - 6, hm
        elif hm_prev and any(abs(x - hm_prev) < 25 for x in xs):
            if xs[-1] < mkx and abs(xs[-1] - hm_prev) < 25:
                mkx = xs[-1] - 3      # the same columns a few points to the left (unit 6, January 2021)
            # a total under the last page's "Mark": same columns (the numbers of a table
            #             inside the answer, the 6-mark question's marking grid, June 2026, are not totals)
        else:
            # no header on this page (October 2019 p. 12 moves its columns left): split the
            # numbers on the right into the marks and the totals where they form two columns
            if xs and xs[-1] - xs[0] > 15:
                gap = max(range(len(xs) - 1), key=lambda k: xs[k + 1] - xs[k])
                mkx = (xs[gap] + xs[gap + 1]) / 2
        # a label broken over two lines, "13(b)(iii" above ") Time = 10 s" (October 2021)
        for k, (x0, y0, x1, y1, t) in enumerate(ls):
            if x0 < qnx and re.fullmatch(r"\*?\d{1,2}(?:\([a-z]+\))*\([a-z]+", t):
                nxt = next((j for j in range(k + 1, len(ls)) if ls[j][0] < qnx and ls[j][4].startswith(")")
                            and ls[j][1] - y1 < 20), None)
                if nxt is not None:
                    ls[k] = (x0, y0, x1, y1, t + ")")
                    a = ls[nxt]
                    ls[nxt] = (a[0], a[1], a[2], a[3], a[4][1:].strip())
        ls = [r for r in ls if r[4]]
        # an answer holding a built-up fraction ("The only correct answer is A (40 × 2π / 360)",
        # WPH14 June 2025) is as tall as the fraction and starts above the number of its row,
        # even level with the column headings: move it, and the other pieces of the fraction
        # (the lines that also start above that number and end below it), to the number it spans
        for x0, y0, x1, y1, t in list(ls):
            if y1 - y0 > 25 and MCQ_ANSWER.match(t):
                ny = next((r[1] for r in ls if r[0] < qnx and y0 + 3 < r[1] < y1 and QN.match(r[4])), None)
                if ny is not None:
                    ls = [(r[0], ny, r[2], r[3], r[4]) if r[0] >= x0 and y0 - 3 <= r[1] < ny - 3 and r[3] > ny + 3
                          else r for r in ls]
        ls.sort(key=lambda r: (round(r[1]), r[0]))
        # group into visual rows: lines whose tops are within 3 pt
        rows = []
        for r in ls:
            if rows and abs(rows[-1][0][1] - r[1]) < 3:
                rows[-1].append(r)
            else:
                rows.append([r])
        for row in rows:
            row.sort(key=lambda r: r[0])
            texts = [r[4] for r in row]
            if texts[0] in ("Question", "Number") or texts in (["Answer"], ["Mark"]) or \
                    set(texts) <= {"Question", "Answer", "Mark", "Number", "Question Number"}:
                continue
            qn = None
            body, pmarks, total = [], [], None
            for x0, y0, x1, y1, t in row:
                if x0 < qnx and QN_SUB.match(t) and curq is not None and cur and not qn:
                    base = re.sub(r"\([ivx]+\)$", "", cur)
                    if base != cur or "(" in cur:
                        old_lab, cur = cur, base + t
                        curq["parts"][cur] = curq["parts"].pop(old_lab)
                        for r in reversed(curq["rows"]):
                            if r[0] == old_lab:
                                r[0] = cur
                                break
                    continue
                if x0 < qnx and QN.match(t):
                    qn = QN.match(t)
                elif x0 < qnx and QN_SPLIT.match(t):
                    m = QN_SPLIT.match(t)
                    qn = QN.match(m.group(1) + m.group(2))
                    body.append(m.group(3))
                elif 300 <= x0 < mkx and re.fullmatch(r"\(\d\)", t):   # (landscape schemes, 2025: at x 435, Mark at 753)
                    pmarks.append(int(t[1:-1]))
                elif x0 >= mkx - 8 and re.fullmatch(r"\(?\d{1,2}\)?|Max\.?\s*\d{1,2}", t, re.I):
                    total = int(re.search(r"\d+", t).group())          # "Max 2" (unit 3, January 2022)
                else:
                    body.append(t)
            text = " ".join(body).strip()
            mt = re.match(r"^Total for question\s*(\d+)", text, re.I)
            if mt:
                n = int(mt.group(1))
                if out.get(n, {}).get("total") is not None and curq is not None and curq is not out[n]:
                    curq["total"] = total      # "Total for question 17" printed again under 18 (January 2024)
                else:
                    out.setdefault(n, {"parts": {}, "rows": [], "total": None, "answer": None})["total"] = total
                continue
            ry = (i, min(r[1] for r in row), max(r[3] for r in row))
            if qn:
                n = int(qn.group(1))
                label = qn.group(1) + sub_label(qn.group(2))
                curq = out.setdefault(n, {"parts": {}, "rows": [], "total": None, "answer": None})
                cur = label
                curq["parts"].setdefault(label, 0)
                curq["rows"].append([label, text, pmarks])
                curq.setdefault("spans", []).append(ry)
                if carry:
                    prev, k, letter = carry
                    if prev is not curq:
                        curq["rows"] += prev["rows"][k:]
                        del prev["rows"][k:]
                        curq["answer"] = curq["answer"] or letter
                    carry = None
            elif curq is None:
                continue
            elif text or pmarks:
                curq["rows"].append([None, text, pmarks])
                curq.setdefault("spans", []).append(ry)
            if total is not None and curq is not None:
                if not qn and curq["parts"].get(cur):
                    curq["total"] = total      # a second total under the last part: the question's
                else:
                    curq["parts"][cur] = total
            # (line by line: "A is not correct ..." can share the row, October 2025)
            ma = next((m2 for r in row if (m2 := MCQ_ANSWER.match(r[4]))), None)
            if ma and curq is not None:
                if curq["answer"] is None:
                    curq["answer"] = ma.group(1) or ma.group(2)
                elif not qn:
                    # a second answer before the next number: the next question's cell starts
                    # above its number, which is centred in the cell (January 2025)
                    carry = (curq, len(curq["rows"]) - 1, ma.group(1) or ma.group(2))
    # a part whose total is not printed under "Mark" (one "(6)" for a 6-mark extended answer,
    # October 2019): the sum of its marks; where it is the only such part and the question's
    # Total is printed, what the Total leaves (its marks would count both routes of an
    # EITHER / OR answer, June 2026 1A, which prints "17(b)" in the Mark column)
    for q in out.values():
        lab, got = None, {}
        for r in q["rows"]:
            lab = r[0] or lab
            got[lab] = got.get(lab, 0) + sum(r[2])
        missing = [lab for lab, v in q["parts"].items() if not v and got.get(lab)]
        rest = q["total"] - sum(q["parts"].values()) if q["total"] else 0
        for lab in missing:
            q["parts"][lab] = rest if len(missing) == 1 and 0 < rest < got[lab] else got[lab]
    # the 6-mark question whose "6" is not printed under "Mark" (unit 5, June 2022 and January 2026
    # 1A), or whose marking grid was read as its total
    for q in out.values():
        if len(q["parts"]) == 1 and any("fully-sustained reasoning" in r[1] for r in q["rows"]):
            lab, v = next(iter(q["parts"].items()))
            if v < 6 and (q["total"] or 6) == 6:
                q["parts"][lab] = 6
    if mcq and any(not out.get(n, {}).get("answer") for n in range(1, 11)):
        for n, (letter, lines) in mcq_cells(doc).items():
            rows = [[str(n), " ".join(lines[:1]), []]] + [[None, x, []] for x in lines[1:]]
            out[n] = {"parts": {str(n): 1}, "rows": rows, "total": None, "answer": letter}
    return out


def scheme_text(q):
    """lib/scheme.py rows: "13(a)(i)  Zero resultant force  |  (1)"; other lines continue."""
    lines, held = [], None
    for label, text, pm in q["rows"]:
        if label and not text and not pm and not q["answer"]:
            held = label                 # nothing beside the number: the label goes with the next line
            continue
        label, held = label or held, None
        head = f"{label}  " if label else "  "
        if q["answer"] and label:
            lines.append(f"{label}  {q['answer']}  |  1")
            m = MCQ_ANSWER.match(text)
            rest = text[m.end():].strip(" .") if m else text
            if rest:
                lines.append(f"  {rest}")
            continue
        if pm:
            lines.append(f"{head}{text}  |  " + " ".join(f"({m})" for m in pm))
        elif text:
            lines.append(f"{head}{text}")
    return "\n".join(lines)


# ------------------------------------------------------------------ extract

def paper_files(units, series):
    for f in sorted(glob.glob(os.path.join(RAW, "qp", "WPH_*_qp_*.pdf"))):
        m = NAME.search(os.path.basename(f))
        if m and m.group(3) in units and (not series or m.group(1) in series):
            yield f, m.group(1), m.group(3), m.group(4)


def pid(series, unit, var):
    return f"WPH_{series}_1{unit}{var}"


# differences between a paper and its scheme that are in the printed documents themselves
# (checked against the pages): reported, but they do not hold the paper back. The paper's marks
# are kept.
SOURCE_DIFFERS = {
    "WPH_o25_14a_q14": "评分方案写明 14(c) 满分为 2、合计 6;试卷印 14(c) (3)、合计 7",
    "WPH_j26_15a_q12": "评分方案的小问分值与试卷都是 3,题末合计印作 2",
}


def extract_one(f, series, unit, var):
    msf = os.path.join(RAW, "ms", os.path.basename(f).replace("_qp_", "_ms_"))
    doc, qs = split_qp(f, unit)
    ms = split_ms(msf, unit in MCQ_UNITS) if os.path.exists(msf) else {}
    problems, notes = [], []
    nums = [q["n"] for q in qs]
    if nums != list(range(1, len(nums) + 1)):
        problems.append(f"题号不连续 {nums}")
    tot = sum(q["total"] for q in qs)
    if tot != PAPER_TOTAL[unit]:
        problems.append(f"总分 {tot} ≠ {PAPER_TOTAL[unit]}")
    base = pid(series, unit, var)
    os.makedirs(IMG, exist_ok=True)
    for q in qs:
        q["id"] = f"{base}_q{q['n']:02d}"
        q["image"] = f"{q['id']}.png"
        render(doc, q["pieces"], os.path.join(IMG, q["image"]))
        q["mcq"] = unit in MCQ_UNITS and q["n"] <= 10
        q["options"] = mcq_options(q["text"]) if q["mcq"] else None
        q["parts"], q["marks_parts"] = (None, None) if q["mcq"] else parts_of(q["n"], q["tokens"])
        if q["parts"] and sum(q["marks_parts"]) != q["total"]:
            problems.append(f"第 {q['n']} 题小问分值之和 {sum(q['marks_parts'])} ≠ {q['total']}")
            q["parts"] = q["marks_parts"] = None
        m = ms.get(q["n"])
        if not m:
            if ms:
                problems.append(f"第 {q['n']} 题评分方案缺失")
            continue
        q["answer"] = m["answer"]
        q["ms_text"] = scheme_text(m)
        q["ms_total"] = 1 if q["mcq"] else (sum(m["parts"].values()) or None)
        if q["id"] in SOURCE_DIFFERS:
            notes.append(f"第 {q['n']} 题(原件如此):{SOURCE_DIFFERS[q['id']]}")
            continue
        if q["mcq"] and not m["answer"]:
            problems.append(f"第 {q['n']} 题评分方案没有答案字母")
        if not q["mcq"] and q["ms_total"] != q["total"]:
            problems.append(f"第 {q['n']} 题评分方案合计 {q['ms_total']} ≠ {q['total']}")
        if m["total"] is not None and not q["mcq"] and m["total"] != q["total"]:
            problems.append(f"第 {q['n']} 题评分方案 Total {m['total']} ≠ {q['total']}")
    paper = {"paper": base, "series": series, "unit": unit, "variant": var, "qp": os.path.basename(f),
             "ms": os.path.basename(msf) if ms else None, "questions": qs, "problems": problems, "notes": notes}
    os.makedirs(WORK, exist_ok=True)
    json.dump(paper, open(os.path.join(WORK, base + ".json"), "w"), ensure_ascii=False, indent=1)
    return paper


def extract(units, series):
    from concurrent.futures import ProcessPoolExecutor
    files = list(paper_files(units, series))
    with ProcessPoolExecutor(max_workers=4) as ex:
        papers = list(ex.map(extract_one, *zip(*files))) if files else []
    bad = 0
    for p in papers:
        n, tot = len(p["questions"]), sum(q["total"] for q in p["questions"])
        flag = "  ".join(p["problems"] + [f"[注] {x}" for x in p.get("notes", [])])
        print(f"{p['paper']:16} {n:2} 题 {tot:3} 分  评分方案 {'有' if p['ms'] else '无'}  {flag}")
        bad += bool(p["problems"])
    print(f"{len(papers)} 份卷，有问题 {bad} 份")
    done = set()
    if os.path.exists(OCR_CACHE):
        for ln in open(OCR_CACHE, encoding="utf-8"):
            d = json.loads(ln)
            if d.get("latex"):
                done.add(d["id"])
    todo = [{"image": q["image"]} for p in papers for q in p["questions"] if q["id"] not in done]
    json.dump(todo, open(os.path.join(WORK, "ocr_input.json"), "w"))
    print(f"待 OCR {len(todo)} 张 -> {os.path.join(WORK, 'ocr_input.json')}")


# ------------------------------------------------------------------ add

def ocr_cache():
    got = {}
    if os.path.exists(OCR_CACHE):
        for ln in open(OCR_CACHE, encoding="utf-8"):
            d = json.loads(ln)
            if d.get("latex"):
                got[d["id"]] = d
    return got


ANSWER_DOTS = re.compile(r"\n*[ \t]*\$+\s*\\begin\{array\}(?:(?!\\end\{array\}).)*?(?:\\cdots.*?){2,}"
                         r"\\end\{array\}\s*\$+[ \t]*|^[ \t]*[.…·]{8,}[ \t]*$", re.S | re.M)


def put_marks(latex, toks, total):
    """Write each printed "(2)" as "[2]" at the end of its part in the OCR text: a mark
    belongs to the last label before it and goes just before the next label's place in the
    text, the labels being found in order. A question with no printed part marks gets its
    Total at the end. False when a label is not found (nothing is changed then)."""
    if not any(k == "marks" for k, _ in toks):
        return latex.rstrip() + f" [{total}]", True
    labels, owner = [], {}
    for k, v in toks:
        if k == "label":
            labels.append(v)
        else:
            owner.setdefault(len(labels) - 1, []).append(v)      # -1: before any label
    pos, at = [], 0
    for lab in labels:
        m = re.compile(r"(?m)(?:^|(?<=[\s)]))\*?\s*\(" + re.escape(lab) + r"\)").search(latex, at)   # ")": "(b)(ii)"
        if not m:
            return latex, False
        pos.append(m.start())
        at = m.end()
    ends = pos[1:] + [len(latex)]
    for i in sorted(owner, reverse=True):
        end = ends[i] if i >= 0 else (pos[0] if pos else len(latex))
        stamp = " ".join(f"[{v}]" for v in owner[i])
        latex = latex[:end].rstrip() + f" {stamp}\n\n" + latex[end:].lstrip()
    return latex.strip(), True


# "*(c)": the star marks a part that also assesses the quality of the written answer
# (the scheme says so); drop it so that "(c)" reads as a part label.
STAR = re.compile(r"(?m)^[ \t]*(?:\*|\$\s*\^\{\*\}\s*\$)[ \t]*\(")       # "*(b)", OCR " $ ^{*} $(b)"


def tidy(latex, n):
    t = re.sub(r"^\s*\*?\s*" + str(n) + r"[\s.]+", "", latex or "")
    t = ANSWER_DOTS.sub("\n\n", t)
    t = re.sub(r"(?m)^[ \t]*[☐□▢◻■☒⊠][ \t]*", "", t)      # the answer boxes before A-D
    t = t.replace("\\textsc{", "\\text{")
    t = re.sub(r"(?m)^[ \t]*\*?[ \t]*" + str(n) + r"[ \t]+(?=\*?[ \t]*\([a-h]\))", "", t)   # "17 (b) (i)" (1A, June 2026)
    t = STAR.sub("(", t)
    t = re.sub(r"\\,\s*\^", r"\\,{}^", t)        # "65\,^{\circ}": a superscript needs a base in KaTeX
    return re.sub(r"\n{3,}", "\n\n", t).strip()


WORD = re.compile(r"[a-z]{3,}|\d+")


def reads_whole(latex, text):
    """Whether the OCR has every word and number of the paper's own text layer. The quality
    check counts single characters, and a short question whose options are symbols ("A n → p +
    β⁻ + ν") is mostly those; it is a good reading when no word is missing."""
    want = WORD.findall(re.sub(r"\(Total for.*?\)", "", text or "", flags=re.S).lower())
    got = set(WORD.findall(latex.lower()))
    return bool(want) and all(w in got for w in want)


def rows_for(paper, cache, topics):
    from pipeline.ocr.apply_reocr import normalise
    from pipeline.text.audit_text import classify_q
    s, unit, var = paper["series"], paper["unit"], paper["variant"]
    month, mname = MONTH[s[0]]
    year = 2000 + int(s[1:])
    session = f"{mname} {year}" + {"a": " (1A paper)", "u": " (unused paper)"}.get(var, "")
    out = []
    for q in paper["questions"]:
        o = cache.get(q["id"])
        latex = tidy(normalise(o["latex"]), q["n"]) if o else None
        if latex and not q["mcq"]:
            # the OCR drops the right-aligned "(2)": put each part's marks back as "[2]"
            latex, ok = put_marks(latex, [tuple(t) for t in q["tokens"]], q["total"])
            if not ok:
                print(f"  {q['id']}: 小问标号在 OCR 文字里对不上，分值没放回")
        grade = classify_q(latex) if latex else None
        if grade == "degraded" and reads_whole(latex, q["text"]):
            grade = "ok"
        t = topics.get(q["id"], {})
        mcq = q["mcq"]
        out.append({
            "id": q["id"], "syllabus": "WPH", "component": unit, "component_name": UNITS[unit],
            "paper": f"WPH/1{unit}{var}", "variant": f"1{var}", "year": year, "month": month,
            "session": session, "series": s, "q": q["n"],
            "parts": json.dumps(q["parts"] or []), "marks": q["total"],
            "marks_parts": json.dumps(q["marks_parts"] or [q["total"]]),
            "topic": t.get("topic"), "topic_name": t.get("topic_name"),
            "topic_all": json.dumps(t.get("topic_all") or []) if t else None,
            "topic_source": t.get("source"), "topic_note": None,
            "subtopic": t.get("subtopic"), "subtopic_name": t.get("subtopic_name"),
            "question_text": STAR.sub("(", q["text"]), "question_latex": latex,   # kept when poor too: it carries the figures, and the review rewrites it
            "q_quality": (grade if grade in ("ok", "partial") else "partial"),
            "ms_text": q.get("ms_text"), "ms_latex": None,
            "ms_quality": "ok" if q.get("ms_text") and (q.get("ms_total") == q["total"] or q["mcq"])
            else ("partial" if q.get("ms_text") else "missing"),
            "mark_codes": "[]", "ms_total": q.get("ms_total"),
            "totals_agree": int(q.get("ms_total") == q["total"]) if q.get("ms_text") else None,
            "image": f"imgWPH/{q['image']}", "qp_pdf": paper["qp"], "ms_pdf": paper["ms"],
            "qp_pages": json.dumps(sorted({p for p, _, _ in q["pieces"]})),
            "has_diagram": int(bool(o and o.get("figures"))),
            "answer": q.get("answer") if mcq else None, "qtype": "mcq" if mcq else None,
            "options": json.dumps(list("ABCD")) if mcq else None,
            "option_texts": json.dumps(q["options"], ensure_ascii=False) if mcq and q.get("options") else None,
            "tags": None})
    return out


def add(units, series, write):
    from pipeline.tags import wph_topics
    cache = ocr_cache()
    papers = [json.load(open(f)) for f in sorted(glob.glob(os.path.join(WORK, "WPH_*.json")))]
    papers = [p for p in papers if p["unit"] in units and (not series or p["series"] in series)]
    skip = [p["paper"] for p in papers if p["problems"]]
    papers = [p for p in papers if not p["problems"]]
    qs = [dict(q, unit=p["unit"]) for p in papers for q in p["questions"]]
    topics = wph_topics.tag_questions(qs, cache)
    rows = [r for p in papers for r in rows_for(p, cache, topics)]
    no_ocr = sum(1 for r in rows if not r["question_latex"])
    print(f"{len(papers)} 份卷 {len(rows)} 题;未 OCR {no_ocr};有评分方案 {sum(1 for r in rows if r['ms_text'])};"
          f"选择题 {sum(1 for r in rows if r['qtype'])}")
    if skip:
        print(f"有问题、不写入的卷 {len(skip)} 份:{' '.join(skip)}")
    if not write:
        print("未写入;加 --write 写入")
        return
    con = db.connect()
    db.ensure_tags(con)
    cols = list(rows[0])
    for p in papers:
        con.execute("DELETE FROM questions WHERE id LIKE ? ESCAPE '\\'", (p["paper"].replace("_", "\\_") + "\\_q%",))
        con.execute("DELETE FROM q_fts WHERE id LIKE ?", (p["paper"] + "_q%",))
    con.executemany(f"INSERT INTO questions ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                    [[r[c] for c in cols] for r in rows])
    con.executemany("INSERT INTO q_fts (id, question_text, ms_text, topic_name) VALUES (?, ?, ?, ?)",
                    [(r["id"], r["question_latex"] or r["question_text"], r["ms_text"], r["topic_name"]) for r in rows])
    con.commit()
    os.makedirs(paths.PAPERS, exist_ok=True)
    ers = 0
    for p in papers:
        for kind in ("qp", "ms"):
            if p[kind]:
                shutil.copy2(os.path.join(RAW, kind, p[kind]), os.path.join(paths.PAPERS, p[kind]))
        # the examiner report, where Pearson has one (a file beside the paper; not in the rows)
        er = p["qp"].replace("_qp_", "_er_")
        if os.path.exists(os.path.join(RAW, "er", er)):
            shutil.copy2(os.path.join(RAW, "er", er), os.path.join(paths.PAPERS, er))
            ers += 1
    print(f"写入 {len(rows)} 题，原卷与评分方案 PDF 复制到 {paths.PAPERS}(考官报告 {ers} 份)")


def schemes(units, series, write):
    con = db.connect()
    upd, kept, absent = [], [], 0
    for f in sorted(glob.glob(os.path.join(WORK, "WPH_*.json"))):
        p = json.load(open(f))
        if p["unit"] not in units or series and p["series"] not in series:
            continue
        if p["problems"]:
            kept.append(p["paper"])
            continue
        for q in p["questions"]:
            r = con.execute("SELECT ms_text, ms_total, answer, topic_name, question_latex, question_text "
                            "FROM questions WHERE id = ?", (q["id"],)).fetchone()
            if r is None:
                absent += 1
                continue
            if r["ms_text"] == q.get("ms_text"):
                continue
            answer = q.get("answer") if q["mcq"] else None
            if not q.get("ms_text") or (r["ms_total"], r["answer"]) != (q.get("ms_total"), answer):
                kept.append(q["id"])
                continue
            upd.append((q["ms_text"], q["id"], r["question_latex"] or r["question_text"], r["topic_name"]))
    print(f"评分方案改写 {len(upd)} 题;不在库中 {absent} 题")
    if kept:
        print(f"未改(卷有问题，或分值、答案会变){len(kept)}:{' '.join(kept)}")
    if not write:
        print("未写入;加 --write 写入")
        return
    con.executemany("UPDATE questions SET ms_text = ? WHERE id = ?", [u[:2] for u in upd])
    con.executemany("DELETE FROM q_fts WHERE id = ?", [(u[1],) for u in upd])
    con.executemany("INSERT INTO q_fts (id, question_text, ms_text, topic_name) VALUES (?, ?, ?, ?)",
                    [(i, qt, ms, topic) for ms, i, qt, topic in upd])
    con.commit()
    print("已写入;接着运行 split_parts.py --syllabus WPH --write")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["extract", "add", "schemes"])
    ap.add_argument("--units", nargs="+", default=["1"])
    ap.add_argument("--series", nargs="*")
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    if a.cmd == "extract":
        extract(set(a.units), set(a.series or []))
    else:
        {"add": add, "schemes": schemes}[a.cmd](set(a.units), set(a.series or []), a.write)


if __name__ == "__main__":
    main()

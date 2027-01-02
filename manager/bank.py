"""Read-only views of the bank for the data manager (docs/data-manager.md, F1 and F2)."""
import functools
import json
import os
import re
import struct
import unicodedata

from lib import db, paths, scheme

EXAMS = [("9709", "9709 Mathematics"), ("9231", "9231 Further Mathematics"),
         ("9618", "9618 Computer Science"), ("9702", "9702 Physics"),
         ("WPH", "WPH Edexcel Physics · 精选")]      # textbook exercises, tagged (questions.tags)
CIE = {"9709", "9231", "9618", "9702"}
SEASON = {"m": "F/M", "s": "M/J", "w": "O/N"}
MONTH = {"m": 3, "s": 6, "w": 11}


WPH_SEASON = {"j": "Jan", "s": "Jun", "o": "Oct"}


def paper_code(r):
    """9709/12/M/J/23 for CAIE; WPH/11/Jan/23 for an Edexcel paper (WPH/11a/Oct/25 the 1A
    paper); WPH/3/HB1 for chapter 3 of a textbook (series hb1, sb1);
    WPH/KMCQ for a practice collection (paper WPH/<series>, pipeline/books/kinematics_questions.py);
    TMUA/1/2016 for the admissions tests."""
    if r["syllabus"] in CIE:
        return f'{r["paper"]}/{SEASON.get(r["series"][0], "?")}/{r["series"][1:]}'
    if re.match(r"(hb|sb)\d", r["series"] or ""):
        return f'{r["paper"]}/{r["series"].upper()}'
    if r["syllabus"] == "WPH" and re.fullmatch(r"[jso]\d\d", r["series"] or ""):
        return f'{r["paper"]}/{WPH_SEASON[r["series"][0]]}/{r["series"][1:]}'
    if r["series"] and r["paper"] == f'{r["syllabus"]}/{r["series"]}':
        return f'{r["syllabus"]}/{r["series"].upper()}'
    return f'{r["paper"]}/{r["year"]}'


def sat(r):
    """True for a paper that was sat, False for practice material (a textbook's chapter, a
    workbook, a practice collection) kept in the same table."""
    return bool(re.fullmatch(r"[msw]\d\d" if r["syllabus"] in CIE else r"[jso]\d\d", r["series"] or ""))


def component_of(r):
    """The component a question is filtered by. In WPH the practice material numbers its
    chapters, which are not the exam's units 1-6: all of it is one choice, wb (练习题)."""
    return str(r["component"]) if r["syllabus"] in CIE or sat(r) else "wb"


SYMBOL = {"alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "theta": "θ", "lambda": "λ", "mu": "μ",
          "pi": "π", "sigma": "σ", "phi": "φ", "omega": "ω", "Delta": "Δ", "Sigma": "Σ", "times": "×",
          "div": "÷", "pm": "±", "leq": "≤", "le": "≤", "geq": "≥", "ge": "≥", "neq": "≠", "ne": "≠",
          "infty": "∞", "circ": "°", "cdot": "·", "approx": "≈", "leqslant": "≤", "geqslant": "≥", "equiv": "≡", "to": "→", "rightarrow": "→", "int": "∫"}


def stem(text, n=120):
    """The start of a question's text for the table, on one line: without the question
    number, and with the TeX written out (fractions as a/b, symbols as characters)."""
    t = unicodedata.normalize("NFKC", text or "").replace("$", "")
    t = t.replace("^{\\circ}", "°").replace("^\\circ", "°")
    t = re.sub(r"\\[,;:! ]", " ", t)          # thin spaces
    t = re.sub(r"([\^_])\{([^{}]{1,4})\}", r"\1\2", t)     # x^{3}: no braces left inside a fraction's
    for _ in range(3):
        t = re.sub(r"\\[dt]?frac\s*\{([^{}]*)\}\s*\{([^{}]*)\}", r"(\1)/(\2)", t)
        t = re.sub(r"\\sqrt\s*\{([^{}]*)\}", r"√(\1)", t)
    t = re.sub(r"\(([\w.^]+)\)/", r"\1/", t)
    t = re.sub(r"/\(([\w.^]+)\)", r"/\1", t)
    t = re.sub(r"√\((\w+)\)", r"√\1", t.replace("[DIAGRAM]", ""))
    t = re.sub(r"\\([a-zA-Z]+)\s*", lambda m: SYMBOL.get(m.group(1), m.group(1) + " ")
               if m.group(1) not in ("left", "right", "mathrm", "text", "mathbf", "quad", "displaystyle") else "", t)
    t = re.sub(r"\s+([,.;:?])", r"\1", re.sub(r"\s+", " ", re.sub(r"[{}]", "", t))).strip()
    return re.sub(r"^\d{1,2}\s+(?=\S)", "", t)[:n]


def _part_topics(part_data):
    """Topics of the parts, when the parts are tagged separately."""
    try:
        parts = json.loads(part_data or "{}").get("parts", [])
    except ValueError:
        return []
    return [p["topic"] for p in parts if p.get("topic")]


def _tasks(part_data):
    if not part_data:
        return []
    try:
        parts = json.loads(part_data).get("parts", [])
    except ValueError:
        return []
    return sorted({p["task"] for p in parts if p.get("task")})


def rows(exam):
    """Every question of one exam, as the query table needs it."""
    con = db.connect()
    qs = con.execute(
        "SELECT id, syllabus, component, paper, series, year, month, q, marks, parts, topic, "
        "topic_name, subtopic, has_diagram, part_data, COALESCE(question_latex, question_text) AS qtext, "
        f"explanation IS NOT NULL AND explanation != '' AS has_expl, {db.tags_column(con)} "
        "FROM questions WHERE syllabus = ?", (exam,)).fetchall()
    last = {}
    for r in qs:
        key = (r["paper"], r["series"])
        last[key] = max(last.get(key, 0), r["q"])
    out = []
    for r in qs:
        parts = json.loads(r["parts"] or "[]")
        out.append({
            "id": r["id"], "code": paper_code(r), "component": r["component"],
            "paper": r["paper"].split("/")[-1], "year": r["year"],
            "month": MONTH.get(r["series"][0], r["month"]) if r["syllabus"] in CIE else r["month"],
            "q": r["q"], "marks": r["marks"] or 0, "parts": len(parts) or 1,
            "position": round(r["q"] / last[(r["paper"], r["series"])], 3),
            "topic": r["topic"], "subtopic": r["subtopic"], "stem": stem(r["qtext"]),
            "tasks": _tasks(r["part_data"]),
            "diagram": bool(r["has_diagram"]), "explanation": bool(r["has_expl"]),
            "topics": sorted({t for t in [r["topic"]] + _part_topics(r["part_data"]) if t}),
            "tags": db.tags_of(r["tags"]),
        })
    return out


def meta():
    """What the condition panel offers for each exam, with counts."""
    con = db.connect()
    orders = db.tag_orders()
    out = []
    for exam, label in EXAMS:
        comps = {}
        for r in con.execute("SELECT syllabus, component, series, COUNT(*) n FROM questions WHERE syllabus = ? "
                             "GROUP BY component, series", (exam,)):
            comps[component_of(r)] = comps.get(component_of(r), 0) + r["n"]
        topics = con.execute(
            "SELECT component, topic, topic_name, COUNT(*) n FROM questions WHERE syllabus = ? "
            "AND topic IS NOT NULL GROUP BY component, topic ORDER BY topic", (exam,)).fetchall()
        years = [r[0] for r in con.execute(
            "SELECT DISTINCT year FROM questions WHERE syllabus = ? ORDER BY year", (exam,))]
        # each paper, newest first (the page 试卷): its code, the question that opens its PDFs, and
        # which PDFs are here; sat false for practice material, with its source and title
        papers = {}
        for r in con.execute("SELECT syllabus, component, component_name, paper, series, year, month, COUNT(*) n, "
                             f"MIN(q) q, qp_pdf, ms_pdf, {db.tags_column(con)} FROM questions WHERE syllabus = ? "
                             "GROUP BY paper, series", (exam,)):
            x = papers.setdefault(paper_code(r), {
                "code": paper_code(r), "component": str(r["component"]), "year": r["year"],
                "month": MONTH.get(r["series"][0], r["month"]) if exam in CIE else r["month"],
                "variant": r["paper"].split("/")[-1][-1:] if exam in CIE else "", "n": 0, "q": r["q"],
                "part": r["paper"].split("/")[-1], "sat": sat(r),
                **({} if sat(r) else {"source": (db.tags_of(r["tags"])[1:2] or [""])[0], "title": r["component_name"]}),
                "qid": None, "qp": bool(_pdf(r["qp_pdf"])), "ms": bool(_pdf(r["ms_pdf"]))})
            x["n"] += r["n"]                 # an admissions paper is one code for its year
            if r["q"] <= x["q"] or x["qid"] is None:
                x["q"] = r["q"]
                x["qid"] = con.execute("SELECT id FROM questions WHERE syllabus = ? AND paper = ? AND series = ? AND q = ?",
                                       (exam, r["paper"], r["series"], r["q"])).fetchone()[0]
        tags = {}
        for (t,) in con.execute(f"SELECT {db.tags_column(con)} FROM questions WHERE syllabus = ?", (exam,)):
            for x in db.tags_of(t):
                tags[x] = tags.get(x, 0) + 1
        out.append({
            "exam": exam, "label": label, "cie": exam in CIE, "years": years,
            # order: a question sheet's tag, {id: place in the sheet}
            "tags": [{"value": t, "label": t, "n": n, **({"order": orders[t]} if t in orders else {})}
                     for t, n in sorted(tags.items())],
            "components": [{"value": c, "label": _component_label(exam, c), "n": n}
                           for c, n in sorted(comps.items())],
            "topics": [{"component": r["component"], "value": r["topic"],
                        "label": f'{r["topic"]} {r["topic_name"]}', "n": r["n"]} for r in topics],
            "papers": sorted(papers.values(), key=lambda x: (-x["year"], -x["month"], x["code"])),
        })
    return out


def _component_label(exam, c):
    return f"Paper {c}" if exam in CIE else "练习题" if c == "wb" else f"Unit {c}"


# ------------------------------------------------------------------ one question

def _png_size(path):
    with open(path, "rb") as f:
        head = f.read(24)
    return struct.unpack(">II", head[16:24]) if head[:8] == b"\x89PNG\r\n\x1a\n" else None


def _image(path):
    if not path:
        return None
    size = _png_size(path)
    rel = paths.relative_to_data(path)
    return {"src": "/q/" + rel, "width": size[0], "height": size[1]} if size else None


MARK = re.compile(r"^(\*|D|SC\s*)?[A-Z]{1,2}\d")
PART = re.compile(r"^\s*(\d+(?:\([a-z]+\))?(?:\([ivx]+\))?)\s+")
CODES = re.compile(r"(?:(?:\*|D|SC\s*)?[A-Z]{1,2}\d+(?:\s*FT|ft)?\*?\s*)+")
LABEL = re.compile(r"^\s*\d+(?:\([a-z]+\)(?:\([ivx]+\))?\s|\s{2}\S)")   # 3(b) , or a bare 5 and two spaces


def _breaks(text):
    """<br> (a line break inside a table cell) as a newline, for plain-text display."""
    return text.replace("<br>", "\n") if text else text


def scheme_rows(ms):
    """Mark-scheme text (rows of `answer  |  marks  |  guidance`, lib/scheme.py) as a
    list of rows. A line that opens a part (`3(b)`) without marks starts a row whose
    answer runs on, line by line, to the line that carries the marks (9618 writes each
    part so); other lines that are not rows continue the answer or the guidance of the row
    above (scheme.continues_answer). A bare number is the part total and is dropped. The maths schemes, written line by line
    with the codes at the ends, are read by lib/scheme.award_rows."""
    if scheme.is_award_lines(ms):
        return scheme.award_rows(ms)
    out, last, open_row, width = [], None, False, 0
    for line in (ms or "").splitlines():
        if not line.strip():
            continue
        if open_row and not LABEL.match(line):
            # a part written over several lines (9618): the answer runs on until the
            # line that carries the marks; code keeps its indentation
            if scheme.is_row(line):
                cells = [_breaks(c) for c in scheme.cells(line)]
                out[-1]["answer"] = (out[-1]["answer"] + "\n" + cells[0]).strip("\n")
                out[-1]["code"] = cells[1] if len(cells) > 1 else ""
                out[-1]["guide"] = " | ".join(cells[2:]) if len(cells) > 2 else ""
                open_row = False
            else:
                out[-1]["answer"] = (out[-1]["answer"] + "\n" + _breaks(line.rstrip())).strip("\n")
            continue
        open_row = False
        if not scheme.is_row(line) and not LABEL.match(line):
            if re.fullmatch(r"\s*\d+\s*", line) or not out:
                continue
            to = "answer" if scheme.continues_answer(line, width) and not out[-1]["guide"] else "guide"
            out[-1][to] = (out[-1][to] + "\n" + _breaks(line.strip())).strip()
            continue
        width = len(scheme.cells(line))
        cells = [_breaks(c) for c in scheme.cells(line)]
        opens = not scheme.is_row(line)           # a label line without marks yet
        if len(cells) > 1 and CODES.fullmatch(cells[0]) and not CODES.fullmatch(cells[1]):
            cells.insert(0, "")              # the answer cell was empty
        answer, code = cells[0], cells[1] if len(cells) > 1 else ""
        guide = " | ".join(cells[2:]) if len(cells) > 2 else ""
        m = PART.match(answer)
        part = m.group(1) if m and not re.fullmatch(r"\d+", answer.strip()) else ""
        if part:
            answer = answer[m.end():]
        if not part and re.fullmatch(r"\d+", answer.strip()) and not MARK.match(code):
            if out and code:                 # part total, then guidance that ran on
                out[-1]["guide"] = (out[-1]["guide"] + "\n" + code).strip()
            continue
        if part and part == last:        # the label repeated at the top of a new page
            part = ""
        last = part or last
        out.append({"part": part, "answer": answer, "code": code, "guide": guide})
        open_row = opens
    return out


def detail(qid):
    con = db.connect()
    r = con.execute("SELECT * FROM questions WHERE id = ?", (qid,)).fetchone()
    if not r:
        return None
    img = paths.resolve(r["image"])
    expl = json.loads(r["explanation"]) if r["explanation"] else None
    return {
        "id": r["id"], "exam": r["syllabus"], "code": paper_code(r), "q": r["q"],
        "marks": r["marks"], "topic": r["topic"], "topic_name": r["topic_name"],
        "diagram": bool(r["has_diagram"]), "tags": db.tags_of(r["tags"]) if "tags" in r.keys() else [],
        "image": _image(img), "image_space": _image(paths.answer_space(r["image"])),
        "text": _breaks(r["question_latex"] or r["question_text"]),
        "scheme": scheme_rows(r["ms_latex"] or r["ms_text"]) if r["syllabus"] in CIE else None,
        "solution": None if r["syllabus"] in CIE else _breaks(r["ms_latex"] or r["ms_text"]),
        "answer": r["answer"],
        "options": json.loads(r["option_texts"]) if r["option_texts"] else None,
        "explanation": expl,
        "pages": json.loads(r["qp_pages"] or "[]"),
        "paper_pdf": bool(paper_pdf(r)), "ms_pdf": bool(ms_pdf(r)),
    }


def _pdf(name):
    """A paper's PDF by its name in the bank (questions.qp_pdf, ms_pdf), if it is on this machine."""
    if not name:
        return None
    for base in (paths.PAPERS, os.path.join(paths.RAW, "pdf"), paths.RAW):
        p = os.path.join(base, name)
        if os.path.exists(p):
            return p
    return None


def paper_pdf(r):
    """The original question paper, if it is on this machine."""
    return _pdf(r["qp_pdf"])


def ms_pdf(r):
    """The paper's mark scheme (剑桥考试), if it is on this machine."""
    return _pdf(r["ms_pdf"])


ANSWERS = re.compile(r"Question\s*(Number)?\s*(Answer|Scheme|Acceptable|Key|Marks)", re.I)


@functools.lru_cache(maxsize=256)
def _pdf_info(path, stamp, start):
    import pymupdf
    with pymupdf.open(path) as d:
        if start is None:                    # a mark scheme: past the general marking notes, to its first table
            start = next((n for n in range(min(12, d.page_count)) if ANSWERS.search(d[n].get_text())), 0)
        return {"pages": d.page_count, "start": min(start, d.page_count - 1)}


def pdf_info(path, start=None):
    """A PDF's page count and the page to show first (from 0)."""
    return _pdf_info(path, os.path.getmtime(path), start)


def exists(ids):
    con = db.connect()
    found = set()
    for i in range(0, len(ids), 500):
        chunk = ids[i:i + 500]
        found |= {r[0] for r in con.execute(
            f"SELECT id FROM questions WHERE id IN ({','.join('?' * len(chunk))})", chunk)}
    return found

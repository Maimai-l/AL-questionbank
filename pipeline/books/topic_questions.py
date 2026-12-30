#!/usr/bin/env python3
"""PMT "Questions by Topic" files (Edexcel IAL Physics) as questions.

    python3 -I pipeline/books/topic_questions.py extract
    python3 pipeline/books/topic_questions.py add [--write]
    python3 pipeline/tags/wph_topics.py questions --write
    python3 pipeline/text/split_parts.py --syllabus WPH --write

The files (SETS, under data/sources/WPH/<dir>/) are scans printed to PDF without a
text layer, in the layout kinematics_questions.py reads as "ktop": "Q1." in the left
margin, part labels "(a)", "(i)", marks "(5)" at the right, "(Total for question = n
marks)" after each question, the footer "Edexcel (IAL) Physics A-level". No year or
paper is printed. A set's mark scheme, where the site has one ("ms"), is kept beside it
and only read by eye: a question already in the bank has its paper's own scheme.

extract  reads each file's pages once with PaddleOCR keeping the layout boxes
         (kinematics_questions.ocr_job; raw/book_ocr/<dir>/<file>_pages.jsonl, kept)
         and takes the blocks in page order. A question starts at "Qn." or, where the
         OCR lost the number, at the first block after a "(Total ...)"; it ends at
         "(Total for question = n marks)". The crop is the question's rows on each
         page, stacked (150 dpi, 16-level grey, data/imgWPH/WPH_<series>_qNN.png);
         figures are saved as data/imgWPH/fig/WPH_<series>_qNN_01.jpg. The text is the
         blocks' OCR: "(n)" blocks are the marks of the part before them, rows of dots
         (answer lines) and the cross-in-the-box instruction are left out. Multiple
         choice ("A ... D" after a box) keeps its options; the files give no key.
         A question whose words match a WPH question already in the bank (Jaccard >= DUP)
         is not added again: the set's tags go on that row, and the crop is deleted. Of
         several matches (a question set again in a later paper, or reprinted in a
         textbook) match() takes the past paper whose text is closest. Writes
         raw/book_questions/topic/questions.json.
add      writes the rows (replacing the sets' own), and the tags of the duplicates.
         id WPH_<series>_qNN, one "paper" per file, year = the year the file was
         supplied, tags 精选 + WPH <topic> + the file. Dry run unless --write.
         Also writes tables/pmt_topics.json: the bank id of every question of every file,
         in the file's order. sources.py puts it into data/sources/index.json, from which
         a list narrowed to the file's tag takes its order (lib/db.tag_orders).
"""
import argparse
import difflib
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from lib import db, paths  # noqa: E402

IMG = os.path.join(paths.DATA, "imgWPH")
WORK = os.path.join(paths.RAW, "book_questions", "topic")
OUT = os.path.join(WORK, "questions.json")
TABLE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tables", "pmt_topics.json")
SUPPLIED = 2026
DUP = 0.5
X0, X1 = 50, 566                    # crop width (pt)
FOOT = 748                          # the footer's top (pt)
SETS = {
    "fluq": {"dir": "fluids", "pdf": "fluids_pmt_qp.pdf", "added": "2026-12-12",
             "name": "PMT IAL Questions by Topic: Fluids",
             "tags": ["精选", "WPH Fluids", "PMT IAL Questions by Topic: Fluids"]},
    "dupq": {"dir": "fluids", "pdf": "density_upthrust_pmt_qp.pdf", "added": "2026-12-12",
             "name": "PMT IAL Questions by Topic: Density and Upthrust",
             "tags": ["精选", "WPH Fluids", "PMT IAL Questions by Topic: Density and Upthrust"]},
    "hkq": {"dir": "materials", "pdf": "hooke_youngs_pmt_qp.pdf", "added": "2026-12-12",
            "name": "PMT IAL Questions by Topic: Hooke's Law and Young's Modulus",
            "tags": ["精选", "WPH Materials", "PMT IAL Questions by Topic: Hooke's Law and Young's Modulus"]},
    "difq": {"dir": "waves_light", "pdf": "diffraction_pmt_qp.pdf", "ms": "diffraction_pmt_ms.pdf",
             "added": "2026-12-30", "name": "PMT IAL Questions by Topic: Diffraction",
             "tags": ["精选", "WPH Waves and Light", "PMT IAL Questions by Topic: Diffraction"]},
    "intq": {"dir": "waves_light", "pdf": "intensity_pmt_qp.pdf", "ms": "intensity_pmt_ms.pdf",
             "added": "2026-12-30", "name": "PMT IAL Questions by Topic: Intensity of Radiation",
             "tags": ["精选", "WPH Waves and Light", "PMT IAL Questions by Topic: Intensity of Radiation"]},
    "phoq": {"dir": "waves_light", "pdf": "photons_pmt_qp.pdf", "ms": "photons_pmt_ms.pdf",
             "added": "2026-12-30", "name": "PMT IAL Questions by Topic: Photons",
             "tags": ["精选", "WPH Waves and Light", "PMT IAL Questions by Topic: Photons"]},
}
QNUM = re.compile(r"^\s*Q(\d{1,2})\.\s*")
TOTAL = re.compile(r"\(\s*Total\s+for\s+question\s*=\s*(\d+)\s*marks?\s*\)", re.I)
MARK = re.compile(r"^[(（]\s*(\d{1,2})\s*[)）]$")
LABEL = re.compile(r"^\(\s*([a-h]|i{1,3}|iv|vi{0,3})\s*\)\s*")
DOTS = re.compile(r"^[.\s…·]+$")
CROSS = re.compile(r"Answer the question with a cross in the box.*?(?:new answer with a cross\s*\S*\.?|$)", re.S)
OPTION = re.compile(r"^\s*(?:[☐☑☒□]\s*)?(?:\$\s*\\mathbf\{)?([A-D])(?:\}\s*\$)?\s+(.+)$")
SKIP = {"header", "footer_image", "header_image", "number", "doc_title"}


def pdf_of(s):
    return os.path.join(paths.DATA, "sources", "WPH", s["dir"], s["pdf"])


def blocks(s):
    """[(page index, x0, y0, x1, y1, label, text)] in pt, page order, page furniture out."""
    from pipeline.books.kinematics_questions import ocr_job
    out = []
    cache = os.path.join(paths.RAW, "book_ocr", s["dir"], s["pdf"][:-4] + "_pages.jsonl")
    for p, res in enumerate(ocr_job(pdf_of(s), cache)):
        pr = res["prunedResult"]
        k = 612 / pr["width"]
        page = []
        for b in pr["parsing_res_list"]:
            t = (b.get("block_content") or "").strip()
            lab = b["block_label"]
            if lab in SKIP or (lab == "footer" and not TOTAL.search(t)):
                continue
            x0, y0, x1, y1 = (v * k for v in b["block_bbox"])
            page.append((p, x0, y0, x1, y1, lab, t))
        out += sorted(page, key=lambda r: (r[2], r[1]))
    return out


def segment(items):
    """[(n, total, [items], number_read)]."""
    qs, cur, expect = [], None, 1
    for it in items:
        m = QNUM.match(it[6])
        if m and int(m.group(1)) == expect:
            if cur:
                qs.append(tuple(cur))
            cur, expect = [expect, None, [], True], expect + 1
        elif cur is None and it[5] != "vision_footnote":
            cur, expect = [expect, None, [], False], expect + 1
        if cur is None:
            continue
        cur[2].append(it)
        e = TOTAL.search(it[6])
        if e:
            cur[1] = int(e.group(1))
            qs.append(tuple(cur))
            cur = None
    if cur:
        qs.append(tuple(cur))
    return qs


def crop(doc, items, path):
    from pipeline.books.kinematics_questions import ink_rows, render
    pieces = []
    for p in sorted({it[0] for it in items}):
        its = [it for it in items if it[0] == p]
        y0, y1 = min(it[2] for it in its), max(it[4] for it in its)
        ink = ink_rows(doc[p], X0, X1, y0 - 4, y1 + 4)
        if ink:
            pieces.append((p, X0, ink[0] - 3, X1, ink[1] + 3))
    render(doc, pieces, path)
    return [p for p, *_ in pieces]


def figure(doc, it, path):
    import pymupdf
    p, x0, y0, x1, y1 = it[:5]
    doc[p].get_pixmap(matrix=pymupdf.Matrix(150 / 72, 150 / 72), alpha=False,
                      clip=pymupdf.Rect(x0, y0, x1, y1)).save(path, jpg_quality=80)
    return round(100 * (x1 - x0) / 612)


def text_of(doc, qid, items):
    """(markdown, tokens [("label", "a"), ("marks", 2)], options, has_figure)."""
    paras, toks, nfig = [], [], 0
    for it in items:
        lab, t = it[5], it[6]
        if lab in ("image", "chart"):
            nfig += 1
            name = f"{qid}_{nfig:02d}.jpg"
            pc = figure(doc, it, os.path.join(IMG, "fig", name))
            paras.append(f'<div style="text-align: center;"><img src="imgWPH/fig/{name}" alt="Image" '
                         f'width="{pc}%" /></div>')
            continue
        t = TOTAL.sub("", QNUM.sub("", t)).strip()
        t = CROSS.sub("", t).strip()
        if not t or DOTS.match(t):
            continue
        if MARK.match(t):
            v = int(MARK.match(t).group(1))
            toks.append(("marks", v))
            paras.append(f"({v})")
            continue
        lines = []
        for line in t.split("\n"):
            s = line.strip()
            if DOTS.match(s or "."):
                continue
            rest = s
            while (m := LABEL.match(rest)):
                toks.append(("label", m.group(1)))
                rest = rest[m.end():]
            lines.append(s)
        if lines:
            paras.append("\n".join(lines))
    body = "\n\n".join(paras)
    opts = {}
    for line in body.split("\n"):
        m = OPTION.match(line)
        if m:
            opts[m.group(1)] = m.group(2).strip()
    opts = opts if set(opts) == set("ABCD") else None
    if opts:                                         # "☐ A smaller ..." -> "A smaller ..."
        body = "\n".join(re.sub(r"^\s*[☐☑☒□]\s*", "", ln) for ln in body.split("\n"))
    return re.sub(r"\n{3,}", "\n\n", body).strip(), toks, opts, nfig > 0


WORD = re.compile(r"[a-z]{3,}|\d+(?:\.\d+)?")


def words(t):
    t = re.sub(r"<[^>]+>|\\[a-z]+|[{}$^_]", " ", (t or "").lower())
    return set(WORD.findall(t))


def bank_wph(skip):
    con = db.connect()
    return [(i, words(t or l), plain_words(l or t), bool(month), year) for i, t, l, month, year in con.execute(
        "SELECT id, question_text, question_latex, month, year FROM questions WHERE syllabus = 'WPH'")
        if not any(i.startswith(f"WPH_{s}_") for s in skip)]


def plain_words(t):
    """The text's words and numbers in order, without markup, figures and the total line."""
    t = re.sub(r"<[^>]+>|\(Total [^)]*\)|\\[a-zA-Z]+|\[\d+\]|\(\d+\)", " ", t or "")
    return re.findall(r"[a-z]+|\d+(?:\.\d+)?", t.lower())


def match(body, bank):
    """(id, Jaccard score) of the bank question this one repeats, or the closest one. The word
    sets of a question and its later reuse can be equal (WPH_o19_12_q07 and WPH_o25_12a_q05
    differ in one option), so among the scores near the best a past paper (month > 0) goes
    before a textbook row, then the text with the most words in the same order, then, when a
    question was set again unchanged, the earlier paper: these files were made in 2020."""
    w, seq = words(body), plain_words(body)
    scored = [(len(w & b[1]) / max(1, len(w | b[1])), b) for b in bank]
    top = max((s for s, _ in scored), default=0)
    near = [(s, b) for s, b in scored if s >= max(top - 0.15, DUP)] or [x for x in scored if x[0] == top][:1]
    if not near:
        return None, 0
    near = [x for x in near if x[1][3]] or near
    alike = [difflib.SequenceMatcher(None, seq, b[2], False).ratio() for _, b in near]
    s, b = min((x for x, r in zip(near, alike) if r >= max(alike) - 0.005), key=lambda x: x[1][4])
    return b[0], s


def extract():
    import pymupdf
    from pipeline.books.forces_questions import parts_of
    os.makedirs(os.path.join(IMG, "fig"), exist_ok=True)
    bank, con = bank_wph(SETS), db.connect()
    out, problems = [], []
    for series, s in SETS.items():
        doc = pymupdf.open(pdf_of(s))
        for f in os.listdir(os.path.join(IMG, "fig")):
            if f.startswith(f"WPH_{series}_"):
                os.remove(os.path.join(IMG, "fig", f))
        qs = segment(blocks(s))
        for n, total, items, numbered in qs:
            qid = f"WPH_{series}_q{n:02d}"
            pages = crop(doc, items, os.path.join(IMG, qid + ".png"))
            body, toks, opts, fig = text_of(doc, qid, items)
            if total is None:
                problems.append(f"{qid}: 没有 Total 行")
                continue
            if not numbered:
                problems.append(f"{qid}: OCR 漏了题号，按 Total 之后的内容算作下一题")
            labels, marks = parts_of(n, toks)
            if labels and sum(marks) != total:
                problems.append(f"{qid}: 小问分值合计 {sum(marks)} ≠ {total},只记总分")
                labels, marks = None, None
            best, score = match(body, bank)
            dup = best if score >= DUP else None
            if dup:                      # the bank's own row has its crop and figures
                os.remove(os.path.join(IMG, qid + ".png"))
                for f in os.listdir(os.path.join(IMG, "fig")):
                    if f.startswith(qid + "_"):
                        os.remove(os.path.join(IMG, "fig", f))
                have = con.execute("SELECT marks, marks_parts FROM questions WHERE id = ?", (dup,)).fetchone()
                if have[0] != total or (marks or [total]) != json.loads(have[1] or "[]"):
                    problems.append(f"{qid}: 分值 {total} {marks} 与 {dup} 的 {have[0]} {have[1]} 不同")
            out.append({"id": qid, "series": series, "q": n, "marks": total, "labels": labels or [],
                        "marks_parts": marks or [total], "text": body, "options": opts,
                        "has_diagram": fig, "pages": pages, "image": f"imgWPH/{qid}.png",
                        "dup": dup, "score": round(score, 2), "best": best})
        print(f"{series} {s['pdf']}: {len(qs)} 题")
    for p in problems:
        print(" ", p)
    for r in out:
        print(f"  {r['id']}  {r['marks']} 分  小问 {r['labels'] or '-'}  最像 {r['best']}({r['score']})"
              + ("  → 重复，不另入库" if r["dup"] else ""))
    os.makedirs(WORK, exist_ok=True)
    json.dump({"questions": out}, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def rows_for(data):
    from pipeline.books.kinematics_questions import plain
    rows = []
    for r in data["questions"]:
        if r["dup"]:
            continue
        s = SETS[r["series"]]
        mcq = bool(r["options"])
        rows.append({
            "id": r["id"], "syllabus": "WPH", "component": r["series"], "component_name": s["name"],
            "paper": f"WPH/{r['series']}", "variant": "", "year": SUPPLIED, "month": 0, "session": s["name"],
            "series": r["series"], "q": r["q"], "parts": json.dumps(r["labels"]) if r["labels"] else None,
            "marks": r["marks"], "marks_parts": json.dumps(r["marks_parts"]),
            "topic_note": f"出处:{s['pdf']} 第 {r['q']} 题(IAL 真题专题汇编，未注年份卷号，{'评分方案见 ' + s['ms'] if s.get('ms') else '未附评分方案'});"
                          f"year 取提供年份 {SUPPLIED}",
            "question_text": plain(r["text"]), "question_latex": r["text"], "q_quality": "ok",
            "image": r["image"], "qp_pdf": s["pdf"], "qp_pages": json.dumps(r["pages"]),
            "has_diagram": int(r["has_diagram"]), "ms_text": None, "ms_latex": None,
            "ms_quality": "missing", "qtype": "mcq" if mcq else None,
            "options": json.dumps(list("ABCD")) if mcq else None,
            "option_texts": json.dumps(r["options"], ensure_ascii=False) if mcq else None,
            "tags": json.dumps(s["tags"], ensure_ascii=False)})
    return rows


def add(write):
    data = json.load(open(OUT, encoding="utf-8"))
    rows = rows_for(data)
    dups = [(r["dup"], SETS[r["series"]]["tags"]) for r in data["questions"] if r["dup"]]
    print(f"新增 {len(rows)} 题;与库中已有题重复 {len(dups)} 题(只给原题加标签)")
    if not write:
        print("未写入;加 --write 写入")
        return
    con = db.connect()
    db.ensure_tags(con)
    for series in SETS:
        con.execute("DELETE FROM questions WHERE id LIKE ? ESCAPE '\\'", (f"WPH\\_{series}\\_%",))
        con.execute("DELETE FROM q_fts WHERE id LIKE ? ESCAPE '\\'", (f"WPH\\_{series}\\_%",))
    if rows:
        cols = list(rows[0])
        con.executemany(f"INSERT INTO questions ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                        [[r[c] for c in cols] for r in rows])
        con.executemany("INSERT INTO q_fts (id, question_text, ms_text, topic_name) VALUES (?, ?, ?, ?)",
                        [(r["id"], r["question_text"], None, None) for r in rows])
    for qid, tags in dups:
        old = json.loads(con.execute("SELECT tags FROM questions WHERE id = ?", (qid,)).fetchone()[0] or "[]")
        con.execute("UPDATE questions SET tags = ? WHERE id = ?",
                    (json.dumps(old + [t for t in tags if t not in old], ensure_ascii=False), qid))
    con.commit()
    table = [{"series": k, "file": s["pdf"], "tag": s["tags"][-1],
              "questions": [{"q": r["q"], "id": r["dup"] or r["id"], "marks": r["marks"],
                             "from": min(r["pages"]) + 1, "to": max(r["pages"]) + 1}
                            for r in sorted(data["questions"], key=lambda r: r["q"]) if r["series"] == k]}
             for k, s in SETS.items()]
    with open(TABLE, "w", encoding="utf-8") as f:
        json.dump(table, f, ensure_ascii=False, indent=1)
        f.write("\n")
    print(f"写入 {len(rows)} 题，给 {len(dups)} 道原题加了标签")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["extract", "add"])
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    extract() if a.cmd == "extract" else add(a.write)


if __name__ == "__main__":
    main()

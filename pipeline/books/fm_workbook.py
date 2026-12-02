#!/usr/bin/env python3
"""The CIE Further Mechanics workbook (「CIE 进阶数学 FM」, 9231 paper 3) as tags on the bank.

    python3 -I pipeline/books/fm_workbook.py parse                 # -> raw/book_questions/fm_wb/items.json
    python3 -I pipeline/books/fm_workbook.py specimen              # crops of the specimen questions
    python3 pipeline/ocr/ocr.py raw/book_questions/fm_wb/ocr_input.json data/img9231 \\
        raw/ocr/q_9231_fmwb.jsonl 2 --figures data/img9231/fig
    python3 pipeline/books/fm_workbook.py add-specimen [--write]
    python3 pipeline/books/fm_workbook.py tag [--write]            # also keeps pipeline/tags/fm_workbook_result.json
    python3 pipeline/books/fm_workbook.py tag --saved --write       # after a rebuild of the database

The workbook (raw/textbooks/cie_fm_wb.pdf, 44 pages; book_blobs release FM._._.logo.pdf,
2026-12-02) lists 67 questions under 6 chapters and 16 sections, each headed by its
source and difficulty ("9231_s20_qp_33 Q6 较难") and printed as a picture of the
paper. Its questions are past-paper questions the bank holds (2021, and 2020 since
the four 2020 papers were added for it), so they are not stored again: the bank's
rows get the tags 精选, CIE FM 练习册, the section ("FM 1.1 Motion in the vertical
plane") and the difficulty ("难度 较难"). A question listed in two sections gets
both sections.

The six questions from the 2020 specimen paper 3 (9231_y20_sp_3), which no
past-paper site serves, are added from the workbook's pictures as rows
9231_sp20_30_qNN (series sp20) without a mark scheme.
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from lib import db, paths  # noqa: E402

PDF = os.path.join(paths.TEXTBOOKS, "cie_fm_wb.pdf")
WORK = os.path.join(paths.RAW, "book_questions", "fm_wb")
CACHE = os.path.join(paths.RAW, "ocr", "q_9231_fmwb.jsonl")
IMG = os.path.join(paths.DATA, "img9231")
RESULT = os.path.join(paths.ROOT, "pipeline", "tags", "fm_workbook_result.json")
TAGS = ["精选", "CIE FM 练习册"]
HEAD = re.compile(r"^(\d)\.(\d)\s+(.*)$")
ITEM = re.compile(r"^(\d{1,2})\.\s*(9231_([msw]\d\d)_qp_(\d)(\d)|9231_y20_sp_3)\s+Q(\d+)\s*(基础|中等|较难)?")
CJK = re.compile(r"[一-鿿]")


def blocks(doc):
    """[(page, y0, y1, kind, text)] in reading order; kind "img" or "text"."""
    out = []
    for pno, page in enumerate(doc, 1):
        for b in page.get_text("dict")["blocks"]:
            if b["type"] == 1:
                out.append((pno, b["bbox"][1], b["bbox"][3], "img", ""))
            else:
                t = " ".join("".join(s["text"] for s in l["spans"]) for l in b["lines"]).strip()
                if t:
                    out.append((pno, b["bbox"][1], b["bbox"][3], "text", t))
    return sorted(out, key=lambda b: (b[0], b[1]))


def bank_id(m):
    if m.group(2) == "9231_y20_sp_3":
        return f"9231_sp20_30_q{int(m.group(6)):02d}"
    return f"9231_{m.group(3)}_{m.group(4)}{m.group(5)}_q{int(m.group(6)):02d}"


def parse():
    import pymupdf
    bl = blocks(pymupdf.open(PDF))
    items, section = [], None
    for k, (p, y0, y1, kind, t) in enumerate(bl):
        h = HEAD.match(t) if kind == "text" and p > 2 else None
        if h:
            title = CJK.split(h.group(3))[0].strip() or h.group(3).strip()
            section = {"code": f"{h.group(1)}.{h.group(2)}", "title": title}
            continue
        m = ITEM.match(t) if kind == "text" else None
        if not m:
            continue
        # the picture(s) after the source line, up to the next source line or heading
        imgs = []
        for p2, a, b, kind2, t2 in bl[k + 1:]:
            if kind2 == "text" and (ITEM.match(t2) or HEAD.match(t2)):
                break
            if kind2 == "img":
                imgs.append((p2, a, b))
        items.append({"no": int(m.group(1)), "source": m.group(2), "q": int(m.group(6)),
                      "difficulty": m.group(7), "id": bank_id(m), "section": section["code"],
                      "title": section["title"], "page": p, "y": y1, "pictures": imgs})
    os.makedirs(WORK, exist_ok=True)
    json.dump(items, open(os.path.join(WORK, "items.json"), "w"), ensure_ascii=False, indent=1)
    print(f"{len(items)} 条，{len({i['id'] for i in items})} 道不同的题，{len({i['section'] for i in items})} 个小节;"
          f"样卷 {sum(1 for i in items if i['id'].startswith('9231_sp20'))} 条")


def specimen():
    """Crop each specimen question: from its source line to the bottom of its pictures."""
    import pymupdf
    from lib import png16
    doc = pymupdf.open(PDF)
    items = json.load(open(os.path.join(WORK, "items.json")))
    todo = []
    for it in items:
        if not it["id"].startswith("9231_sp20") or any(t["id"] == it["id"] for t in todo):
            continue
        pages = {}
        for p, a, b in it["pictures"]:
            lo, hi = pages.get(p, (a, b))
            pages[p] = (min(lo, a), max(hi, b))
        pages.setdefault(it["page"], (it["y"], it["y"] + 20))
        lo, hi = pages[it["page"]]
        pages[it["page"]] = (it["y"] + 1, hi)          # below the source line: the picture above may reach it
        tiles = [doc[p - 1].get_pixmap(matrix=pymupdf.Matrix(150 / 72, 150 / 72), alpha=False,
                                       colorspace=pymupdf.csGRAY, clip=pymupdf.Rect(80, a, 520, b + 4))
                 for p, (a, b) in sorted(pages.items())]
        w, h = max(t.width for t in tiles), sum(t.height for t in tiles)
        out = pymupdf.Pixmap(pymupdf.csGRAY, pymupdf.IRect(0, 0, w, h), False)
        out.clear_with(255)
        y = 0
        for t in tiles:
            t.set_origin(0, y)
            out.copy(t, t.irect)
            y += t.height
        png16.save_pixmap(out, os.path.join(IMG, f"{it['id']}.png"))
        todo.append({"id": it["id"], "image": f"{it['id']}.png", "pages": sorted(pages)})
    json.dump(todo, open(os.path.join(WORK, "specimen.json"), "w"), indent=1)
    json.dump([{"image": t["image"]} for t in todo], open(os.path.join(WORK, "ocr_input.json"), "w"))
    print(f"样卷 {len(todo)} 题已裁图")


def add_specimen(write):
    from pipeline.books.kinematics_questions import ocr_results, plain
    from pipeline.ocr.apply_reocr import normalise
    from pipeline.text.audit_text import classify_q
    todo = json.load(open(os.path.join(WORK, "specimen.json")))
    cache = ocr_results(CACHE)
    rows = []
    for t in todo:
        o = cache.get(t["id"])
        latex = normalise(o["latex"]) if o else None
        latex = re.sub(r"^\s*(?:#+\s*)?\d{1,2}\.\s*9231_y20_sp_3\s+Q\d+\s*\S*\s*", "", latex or "") or None
        marks = sum(int(x) for x in re.findall(r"\[(\d{1,2})\]", latex or "")) or None
        q = int(t["id"][-2:])
        rows.append({"id": t["id"], "syllabus": "9231", "component": "3", "component_name": "Further Mechanics",
                     "paper": "9231/30", "variant": "0", "year": 2020, "month": 0, "session": "Specimen 2020",
                     "series": "sp20", "q": q, "parts": None, "marks": marks, "marks_parts": None,
                     "topic": None, "topic_name": None, "topic_source": "workbook",
                     "topic_note": f"出处 9231 2020 年样卷 3 第 {q} 题，取自「CIE 进阶数学 FM」练习册的题图;样卷未找到，暂无评分细则;"
                                   "分值由 OCR 读到的 [n] 相加，可能不全",
                     "question_text": plain(latex) if latex else None, "question_latex": latex,
                     "q_quality": classify_q(latex) if latex else "missing",
                     "image": f"img9231/{t['image']}", "qp_pdf": None, "qp_pages": json.dumps(t["pages"]),
                     "has_diagram": int(bool(o and o.get("figures"))), "ms_text": None, "ms_latex": None,
                     "ms_quality": "missing", "tags": json.dumps(TAGS, ensure_ascii=False)})
    print(f"样卷 {len(rows)} 题;无分值 {sum(1 for r in rows if not r['marks'])}")
    if not write:
        print("未写入;加 --write 写入")
        return
    con = db.connect()
    db.ensure_tags(con)
    con.execute("DELETE FROM questions WHERE id LIKE '9231\\_sp20\\_%' ESCAPE '\\'")
    con.execute("DELETE FROM q_fts WHERE id LIKE '9231_sp20_%'")
    cols = list(rows[0])
    con.executemany(f"INSERT INTO questions ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                    [[r[c] for c in cols] for r in rows])
    con.executemany("INSERT INTO q_fts (id, question_text, ms_text, topic_name) VALUES (?, ?, ?, ?)",
                    [(r["id"], r["question_latex"] or r["question_text"], None, None) for r in rows])
    con.commit()
    print(f"写入 {len(rows)} 题")


def tag(write, saved):
    if saved:
        want = json.load(open(RESULT, encoding="utf-8"))
    else:
        want = {}
        for it in json.load(open(os.path.join(WORK, "items.json"))):
            w = want.setdefault(it["id"], [])
            for t in TAGS + [f"FM {it['section']} {it['title']}", f"难度 {it['difficulty']}"]:
                if it["difficulty"] or not t.startswith("难度"):
                    if t not in w:
                        w.append(t)
    con = db.connect()
    db.ensure_tags(con)
    upd, missing = [], []
    for qid, tags in sorted(want.items()):
        r = con.execute("SELECT tags FROM questions WHERE id = ?", (qid,)).fetchone()
        if not r:
            missing.append(qid)
            continue
        old = [t for t in json.loads(r["tags"] or "[]") if t not in TAGS and not t.startswith(("FM ", "难度 "))]
        upd.append((json.dumps(old + tags, ensure_ascii=False), qid))
    print(f"{len(want)} 题要打标签，库里有 {len(upd)} 题" + (f";缺 {' '.join(missing)}" if missing else ""))
    if not write:
        print("未写入;加 --write 写入")
        return
    con.executemany("UPDATE questions SET tags = ? WHERE id = ?", upd)
    con.commit()
    if not saved:
        with open(RESULT, "w", encoding="utf-8") as fh:
            fh.write("{\n" + ",\n".join(f'"{k}": {json.dumps(v, ensure_ascii=False)}'
                                        for k, v in sorted(want.items())) + "\n}\n")
    print("已写入")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["parse", "specimen", "add-specimen", "tag"])
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--saved", action="store_true")
    a = ap.parse_args()
    if a.cmd == "parse":
        parse()
    elif a.cmd == "specimen":
        specimen()
    elif a.cmd == "add-specimen":
        add_specimen(a.write)
    else:
        tag(a.write, a.saved)


if __name__ == "__main__":
    main()

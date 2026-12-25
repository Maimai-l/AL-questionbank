#!/usr/bin/env python3
"""Put the figures in place of `[DIAGRAM]`.

Rows whose question_latex came from an OCR run without --figures have `[DIAGRAM]` where the
question has a figure. This takes the figures of a second run (ocr.py --figures) and leaves the
words as they are:

    python3 pipeline/ocr/ocr.py <rows with [DIAGRAM]>.json data/img9702 raw/ocr/fig.jsonl 4 --pack 10 --figures data/img9702/fig
    python3 pipeline/ocr/fill_figures.py raw/ocr/fig.jsonl [more.jsonl ...]          # counts only
    python3 pipeline/ocr/fill_figures.py raw/ocr/fig.jsonl [more.jsonl ...] --write

As many figures as `[DIAGRAM]`: each takes one place, in order. One `[DIAGRAM]` and several
figures: they follow each other there. Otherwise the text of the second run replaces the whole
text; these rows are listed, to be looked at against data/img<syllabus>/<id>.png.
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from lib import db, paths  # noqa: E402

FIGURE = re.compile(r'(?:<div[^>]*>\s*)?<img\s[^>]*src="([^"]+)"[^>]*>(?:\s*</div>)?')


def fill(old, new):
    """(text, how) — how is 'same', 'several' or 'text'."""
    figures = [m.group(0) for m in FIGURE.finditer(new)]
    n = old.count("[DIAGRAM]")
    if not figures:
        return old, "none"
    if len(figures) == n:
        parts = old.split("[DIAGRAM]")
        return parts[0] + "".join(f + p for f, p in zip(figures, parts[1:])), "same"
    if n == 1:
        return old.replace("[DIAGRAM]", "\n\n".join(figures)), "several"
    return new, "text"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("caches", nargs="+")
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    runs = {}
    for f in a.caches:
        with open(f, encoding="utf-8") as fh:
            for line in fh:
                x = json.loads(line)
                if x.get("latex") and (x["id"] not in runs or x.get("figures")):
                    runs[x["id"]] = x["latex"]
    con = db.connect()
    rows = con.execute("SELECT id, question_latex FROM questions WHERE question_latex LIKE '%[DIAGRAM]%'").fetchall()
    count, missing = {}, []
    for r in rows:
        if r["id"] not in runs:
            missing.append(r["id"])
            continue
        text, how = fill(r["question_latex"], runs[r["id"]])
        lost = [s for s in FIGURE.findall(text) if not os.path.exists(os.path.join(paths.DATA, s))]
        if lost:
            how, text = "no file", r["question_latex"]
        count.setdefault(how, []).append(r["id"])
        if a.write and text != r["question_latex"]:
            con.execute("UPDATE questions SET question_latex = ? WHERE id = ?", (text, r["id"]))
    con.commit()
    names = {"same": "图数相同,逐个替换", "several": "一处对应多张图", "text": "图数不同,换成新识别的文本",
             "none": "没有识别出图,未改", "no file": "图片文件不存在,未改"}
    for how, ids in count.items():
        print(f"{names[how]}:{len(ids)}" + ("" if how == "same" else "  " + " ".join(ids)))
    print(f"没有识别结果:{len(missing)}  {' '.join(missing[:40])}")
    print("已写入" if a.write else "未写入;加 --write 写入")


if __name__ == "__main__":
    main()

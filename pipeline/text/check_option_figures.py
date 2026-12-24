#!/usr/bin/env python3
"""Multiple-choice questions whose option pictures may stand under the wrong letter.

    pip install opencv-python-headless
    python3 pipeline/text/check_option_figures.py [--run raw/text_fix/<run>] [ID ...]

OCR numbers the pictures cut from a page in its own reading order, which on a 2 x 2 layout is
sometimes A, C, B, D; a reviewer sees the page and the file names but not the cut pictures, and
labels them A, B, C, D by number. This finds each of the last four pictures of a question on the
question's crop (template matching) and reports the questions where their order on the page is
not their order in the text. With --run the new texts in <run>/api.json are read, else the
database. Compare what it lists with the crop: pictures that look alike are matched to each
other's place, and those already compared are in CHECKED.
"""
import argparse, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from lib import db, paths  # noqa: E402

IMG = re.compile(r'<img src="([^"]+)"[^>]*>')
SCALE, MIN_SCORE = 0.5, 0.7
CHECKED = """9702_s21_12_q09 9702_s23_11_q36 9702_s23_13_q10 9702_s24_13_q19 9702_s24_13_q39
9702_s25_12_q16 9702_s25_13_q14 9702_s26_13_q26 9702_s26_13_q28 9702_w21_12_q04 9702_w21_12_q31
9702_w21_13_q10 9702_w21_13_q21 9702_w21_13_q31 9702_w22_11_q19 9702_w23_11_q38 9702_w23_13_q34
WPH_j20_14_q04 WPH_j21_14_q05 WPH_j21_14_q09 WPH_j21_15_q09 WPH_j21_15_q10 WPH_kmcq_q02 WPH_o19_12_q04 WPH_o21_11_q06 WPH_o22_11_q07""".split()


def place(cv2, page, figure, width):
    """(score, x, y, height) of a picture on the crop; width is its share of the crop's in %."""
    best = None
    small = cv2.resize(page, None, fx=SCALE, fy=SCALE, interpolation=cv2.INTER_AREA)
    for d in (-.7, -.35, 0, .35, .7):                      # the width is rounded to 1 %
        w = (width + d) / 100 * page.shape[1] * SCALE
        h = figure.shape[0] * w / figure.shape[1]
        if w < 8 or h < 8 or w > small.shape[1] or h > small.shape[0]:
            continue
        t = cv2.resize(figure, (round(w), round(h)), interpolation=cv2.INTER_AREA)
        _, score, _, (x, y) = cv2.minMaxLoc(cv2.matchTemplate(small, t, cv2.TM_CCOEFF_NORMED))
        if best is None or score > best[0]:
            best = (score, x, y, h)
    return best


def reading_order(boxes):
    """Indices of the boxes row by row; two are in one row when their middles are close."""
    rows = []
    for i in sorted(range(len(boxes)), key=lambda i: boxes[i][2]):
        mid = boxes[i][2] + boxes[i][3] / 2
        row = next((r for r in rows if abs(r[0] - mid) < boxes[i][3] / 2), None)
        if row:
            row[1].append(i)
        else:
            rows.append((mid, [i]))
    return [i for _, r in rows for i in sorted(r, key=lambda i: boxes[i][1])]


def main():
    import cv2
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ids", nargs="*")
    ap.add_argument("--run", help="a review run: read its new texts")
    a = ap.parse_args()
    new = {}
    if a.run:
        for q, x in json.load(open(os.path.join(a.run, "api.json")))["results"].items():
            new[q] = (x.get("answer") or {}).get("question")
    n = listed = 0
    for r in db.connect().execute("SELECT id, image, question_latex FROM questions WHERE qtype = 'mcq' ORDER BY id"):
        if (a.run and r["id"] not in new) or (a.ids and r["id"] not in a.ids) or (not a.ids and r["id"] in CHECKED):
            continue
        tags = list(IMG.finditer(new.get(r["id"]) or r["question_latex"] or ""))[-4:]
        if len(tags) < 4:
            continue
        n += 1
        page = cv2.imread(os.path.join(paths.DATA, r["image"]), 0)
        boxes = []
        for t in tags:
            w = re.search(r'width="(\d+)%"', t[0])
            boxes.append(place(cv2, page, cv2.imread(os.path.join(paths.DATA, t[1]), 0), float(w[1]) if w else 35))
        names = [re.search(r"_(\d+)\.\w+$", t[1])[1] for t in tags]
        if None in boxes or min(b[0] for b in boxes) < MIN_SCORE:
            print(f"  {r['id']} 有插图在题图上找不到,需目视")
            listed += 1
        elif (o := reading_order(boxes)) != [0, 1, 2, 3]:
            print(f"  {r['id']} 正文中的插图顺序 {' '.join(names)},题图上的顺序 {' '.join(names[i] for i in o)}")
            listed += 1
    print(f"{n} 题有四张以上插图,{listed} 题需对照题图")


if __name__ == "__main__":
    main()

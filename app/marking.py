"""What can be ticked when marking an attempt, part by part.

Three kinds, by the exam:

  codes   9709 / 9231 / 9702: every row of the scheme with award codes in its
          Marks cell ("M1", "A1 B1", "*M1", "DM1", "B2,1,0", "A1FT"; the
          maths schemes have them at the line end, lib/scheme.py) gives
          one item per code, with the row's answer and guidance. An A or DM
          mark depends on the method mark before it in the same part
          (A on the last M, DM on the last *M), which the page enforces.
  points  9618: the marking points of the worked explanation (explain_batches
          .py), each with how it is awarded ("1", "1 per bullet, max 2");
          the part scores at most its marks.
  choice  TMUA / TSA / BMAT and 9702 paper 1: the options and the key; the page
          marks it. (9702 also awards C1, a compensation mark, which depends on nothing.)

Where the scheme lists alternative methods, the items of the first method
are used (the shortest run of rows worth the part's marks).

A part whose scheme gives no items (or items that do not add up to its
marks) is marked by entering a score, "score"; so is every part of a question
with no scheme at all (the textbook exercises tagged 精选), multiple choice included.
"""
import json
import re

from lib import scheme

CODE = r"\*?(?:DM|DB|SC ?B|M|A|B|C)\d(?:,\d)*(?:FT|ft)?"
CODE_CELL = re.compile(rf"(?:{CODE})+")
CODE_TOKEN = re.compile(CODE)


def _clean(cell):
    return re.sub(r"[\$\^\{\}\s]", "", cell)


def code_items(ms):
    """Award-code items of one part's scheme, in order."""
    maths = scheme.is_award_lines(ms)
    if maths:                           # maths: the codes at the line ends
        lines = [(x["answer"], [x["answer"], x["code"], x["guide"]]) for x in scheme.award_rows(ms)]
    else:
        lines = [(line, [c.strip() for c in line.split("|")]) for line in (ms or "").splitlines()]
    items, pending, row = [], [], []    # row: the items of the last row with codes
    for line, cells in lines:
        if maths:
            at = 1 if cells[1] else None
        else:
            at = next((i for i, c in enumerate(cells) if c and CODE_CELL.fullmatch(_clean(c))), None)
        if at is None:
            line = line.strip()
            if row and not maths and line and not re.match(r"\d+\(|\d+$", line):
                to = "answer" if scheme.continues_answer(line, 3 if row[0]["guidance"] else 2) else "guidance"
                for it in row:
                    it[to] = (it[to] + "\n" + line).strip()
            elif line:
                pending.append(line)
            continue
        answer = " ".join(pending + [c for c in cells[:at] if c])
        answer = re.sub(r"^\d+(\([a-z]+\))*\s+", "", answer).strip()
        guidance = " | ".join(c for c in cells[at + 1:] if c)
        pending, row = [], []
        for tok in scheme.codes(cells[at]) if maths else CODE_TOKEN.findall(_clean(cells[at])):
            if maths and tok.startswith("SC"):
                continue                # a special case stands in for the marks above, not beside them
            values = [int(v) for v in re.findall(r"\d", re.split(r"(?i)(?<=\d)(?:ft?|dep)", tok)[0])]
            kind = re.sub(r"[\d,*]|FT|ft", "", tok).replace(" ", "")
            if maths:                   # DDM1, dM1, depM1, M1dep and M1FT*
                letter = re.search(r"[MAB](?=\d)", tok).group()
                dep = re.match(r"\W*(?:D|d)", tok) or "dep" in tok
                kind = "D" + letter if dep else letter
            items.append({"code": tok, "kind": kind, "value": values[0],
                          "partial": values[1:] if len(values) > 1 else [],
                          "star": "*" in tok, "ft": "FT" in tok.upper(),
                          "answer": answer, "guidance": guidance})
            row.append(items[-1])
    # dependencies: A on the last M, DM / DB on the last *M
    last_m = last_star = None
    for i, it in enumerate(items):
        if it["kind"] == "M":
            last_m = i
        elif it["kind"] == "A" and last_m is not None:
            it["depends"] = last_m
        elif it["kind"] in ("DM", "DB", "DA") and last_star is not None:
            it["depends"] = last_star
        if it["star"]:                  # *M1, *B1, and *DM1, which itself depends on one
            last_star = i
    return items


def main_method(items, marks):
    """The items of the first method when the scheme lists alternatives after
    it (Method 2, OR ...): the shortest prefix worth exactly the part's marks."""
    if not marks or sum(i["value"] for i in items) <= marks:
        return items
    total = 0
    for n, it in enumerate(items, 1):
        total += it["value"]
        if total == marks:
            return items[:n]
    return items


def point_items(points):
    out = []
    for p in points or []:
        mark = str(p.get("mark", "1"))
        m = re.match(r"\s*(\d+)", mark)
        out.append({"code": mark, "value": int(m.group(1)) if m else 1,
                    "answer": p.get("point", ""), "guidance": p.get("why", "")})
    return out


def parts(row):
    """[{label, marks, kind, items, max}] for one question row (sqlite3.Row / dict)."""
    syl = row["syllabus"]
    # a multiple-choice question without a key (textbook exercises, syllabus WPH) is
    # marked by entering a score, below
    if syl in ("TMUA", "TSA", "BMAT") or (row["qtype"] == "mcq" and (row["answer"] or "").strip()):
        opts = json.loads(row["option_texts"]) if row["option_texts"] else None
        if opts is None and row["options"]:     # the options are in the image (9702, the WPH kmcq)
            opts = {letter: "" for letter in json.loads(row["options"])}
        return [{"label": "", "marks": 1, "kind": "choice", "options": opts,
                 "answer": (row["answer"] or "").strip()}]
    pd = json.loads(row["part_data"]) if row["part_data"] else {}
    ex = json.loads(row["explanation"]) if row["explanation"] else {}
    ex_by = {p["label"]: p for p in ex.get("parts", [])}
    labels = pd.get("parts") or [{"label": "", "marks": row["marks"], "ms": None}]
    whole_ms = row["ms_latex"] or row["ms_text"]
    out = []
    for p in labels:
        marks = p.get("marks") or (row["marks"] if len(labels) == 1 else None)
        if syl == "9618":
            items = point_items((ex_by.get(p["label"]) or {}).get("points"))
            kind = "points" if items else "score"
        else:
            items = main_method(code_items(p.get("ms") or (whole_ms if len(labels) == 1 else None)),
                                marks)
            full = sum(i["value"] for i in items)
            kind = "codes" if items and (marks is None or full == marks) else "score"
        out.append({"label": p["label"], "marks": marks, "kind": kind,
                    "items": items, "ms": p.get("ms")})
    return out


def by_score(got):
    """True for a part that was marked by a score when its scheme gave no items yet."""
    return "ticks" not in got and got.get("score") is not None


def lost(parts_, marks):
    """The marks an attempt did not get, item by item: [{part, code, kind,
    lost, answer, guidance}]. `marks` is what the page saved for the attempt
    ({part label: {ticks | score | choice}})."""
    out = []
    for p in parts_:
        got = (marks or {}).get(p["label"]) or {}
        if p["kind"] in ("codes", "points") and not by_score(got):
            ticks = got.get("ticks") or []
            for i, it in enumerate(p["items"]):
                t = ticks[i] if i < len(ticks) else None
                short = it["value"] - (t or 0)
                if short > 0:
                    out.append({"part": p["label"], "code": it["code"],
                                "kind": it.get("kind") or "P", "lost": short,
                                "answer": it["answer"], "guidance": it["guidance"]})
        elif p["kind"] == "choice":
            if got.get("choice") != p["answer"]:
                out.append({"part": "", "code": p["answer"], "kind": "choice", "lost": 1,
                            "answer": (p.get("options") or {}).get(p["answer"], ""),
                            "guidance": got.get("choice") or ""})
        else:
            short = (p["marks"] or 0) - (got.get("score") or 0)
            if short > 0:
                out.append({"part": p["label"], "code": "", "kind": "score", "lost": short,
                            "answer": "", "guidance": ""})
    return out

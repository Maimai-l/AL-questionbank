#!/usr/bin/env python3
"""The Edexcel IAL Physics specification (WPH, Issue 3) into syllabus.json.

    python3 -I pipeline/tags/syllabus_wph.py <9781446957783_IAL_Physics_Iss3.pdf> [--write]

Only the WPH entry of syllabus.json is replaced; the CAIE subjects are left as they are.

The specification numbers its 171 content statements 1-171 straight through the
six units, under eleven content topics (1.3 Mechanics ... 5.6 Astrophysics and
Cosmology); 16 of the statements are CORE PRACTICAL 1-16. Units 3 and 6 (the
practical-skills papers) have no numbered statements, only bulleted skills under
3.3-3.5 and 6.3-6.5.

In syllabus.json, as for 9702, a question's `topic` is a group and its `subtopic`
an entry of `topics`:

    topics["1.3.11"] = {"code": "1.3.11", "component": "1.3", "component_name": "Mechanics",
                        "name": "CORE PRACTICAL 1: Determine the acceleration ...",
                        "statement": 11, "cp": 1, "unit": "1", "level": "AS",
                        "outcomes": [...], "notes": []}
    topics["3.3"]    = {"code": "3.3", "component": "3.3", "component_name": "Planning", ...}

so `--topic 1.3` matches every statement of Mechanics by prefix. Pages are read with
PyMuPDF: the statement number sits in the left column (x < 100) and its text to the
right in 9.96 pt; equations are set as loose glyphs in other sizes and are left out
(the statement says "[equation]" where one was dropped).
"""
import argparse, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from lib import paths  # noqa: E402

HEAD = re.compile(r"^(\d)\.(\d) (.+)$")
BODY = 9.96
UNITS = {"1": "Mechanics and Materials", "2": "Waves and Electricity", "3": "Practical Skills I",
         "4": "Further Mechanics, Fields and Particles",
         "5": "Thermodynamics, Radiation, Oscillations and Cosmology", "6": "Practical Skills II"}


def lines(page):
    for b in page.get_text("dict")["blocks"]:
        if b["type"]:
            continue
        for l in b["lines"]:
            t = "".join(s["text"] for s in l["spans"]).strip()
            if t:
                # the size most of the line is set in: an inline symbol (∑) is set larger
                size = max(l["spans"], key=lambda s: len(s["text"].strip()))["size"]
                yield l["bbox"][0], l["bbox"][1], size, t


# statements the column reading puts out of order, checked against the printed page
FIXES = {66: "understand that resistance is defined by R = V/I and that Ohm’s law is a special case "
             "when I ∝ V for constant temperature"}


def parse(pdf):
    import pymupdf
    doc = pymupdf.open(pdf)
    topics, cur, stmt = {}, None, None
    for page in doc:
        rows = list(lines(page))
        # a statement's first line can sit a few points above its number: such a line is read
        # as if it were level with the number, and the number comes first
        nums = [r[1] for r in rows if r[0] < 100 and re.fullmatch(r"\d{1,3}", r[3]) and abs(r[2] - BODY) < 0.2]

        def level(r):
            if r[0] < 100:
                return (round(r[1] / 3) * 3, 0, r[0])
            near = [n for n in nums if 0 < n - r[1] <= 4]
            return (round((near[0] if near else r[1]) / 3) * 3, 1, r[0])   # one visual line, left to right
        rows.sort(key=level)
        for x, y, size, t in rows:
            if y > 780 or y < 50:                               # running header and footer
                continue
            m = HEAD.match(t)
            if m and size > 13:
                unit, sub, name = m.group(1), m.group(2), m.group(3).strip()
                cur = None
                if int(sub) >= 3:                               # x.1, x.2: unit description, assessment
                    cur = {"unit": unit, "code": f"{unit}.{sub}", "name": name, "practical": unit in "36"}
                    if cur["practical"]:
                        topics[cur["code"]] = {"code": cur["code"], "component": cur["code"],
                                               "component_name": name, "name": name, "unit": unit,
                                               "level": "AS" if unit in "123" else "A Level",
                                               "outcomes": [], "notes": []}
                stmt = None
                continue
            if cur is None:
                continue
            if size > 13 and not m:                              # another heading: the content has ended
                cur = stmt = None
                continue
            if cur["practical"]:
                tp = topics[cur["code"]]
                if t.startswith("•"):
                    tp["outcomes"].append(t.lstrip("• ").strip())
                elif tp["outcomes"] and x > 150 and abs(size - BODY) < 0.2:
                    tp["outcomes"][-1] += " " + t
                continue
            if x < 100 and re.fullmatch(r"\d{1,3}", t) and abs(size - BODY) < 0.2:
                n = int(t)
                code = f"{cur['code']}.{n}"
                stmt = topics[code] = {"code": code, "component": cur["code"], "component_name": cur["name"],
                                       "statement": n, "unit": cur["unit"],
                                       "level": "AS" if cur["unit"] in "123" else "A Level",
                                       "_parts": [], "_dropped": False, "notes": []}
                continue
            if stmt is None or x < 100:
                continue
            if abs(size - BODY) < 0.2 and len(t) > 1:
                stmt["_parts"].append(t)
            else:
                stmt["_dropped"] = True
    for tp in topics.values():
        if "_parts" in tp:
            text = " ".join(tp.pop("_parts"))
            text = re.sub(r"(\w)- (\w)", r"\1-\2", text)        # "displacement- time" from a line break
            if tp.pop("_dropped"):
                text += " [equation]"
            text = FIXES.get(tp["statement"], text)
            tp["outcomes"] = [text]
            m = re.match(r"CORE PRACTICAL (\d+):\s*(.+)", text)
            if m:
                tp["cp"] = int(m.group(1))
            tp["name"] = text if len(text) <= 90 else text[:87].rsplit(" ", 1)[0] + " …"
    return topics


def check(topics):
    nums = sorted(t["statement"] for t in topics.values() if "statement" in t)
    cps = sorted(t["cp"] for t in topics.values() if "cp" in t)
    groups = sorted({t["component"] for t in topics.values()})
    print(f"考点 {len(nums)} 条(应为 171),编号 {nums[0]}–{nums[-1]},缺 {sorted(set(range(1, 172)) - set(nums))}")
    print(f"core practical {len(cps)} 个(应为 16):{cps}")
    for g in groups:
        ts = [t for t in topics.values() if t["component"] == g]
        print(f"  {g:4} {ts[0]['component_name'][:40]:40} {len(ts):3} 条"
              + (f"  (技能 {len(ts[0]['outcomes'])} 项)" if "statement" not in ts[0] else ""))
    return len(nums) == 171 and nums == list(range(1, 172)) and cps == list(range(1, 17))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pdf")
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    topics = parse(a.pdf)
    ok = check(topics)
    if not a.write:
        return
    if not ok:
        sys.exit("数量不对，不写入")
    spec = json.load(open(paths.SYLLABUS, encoding="utf-8"))
    order = sorted(topics, key=lambda c: [int(x) for x in c.split(".")])
    spec["WPH"] = {"source": os.path.basename(a.pdf), "name": "Pearson Edexcel International AS/A Level Physics (2018, Issue 3)",
                   "units": UNITS, "topics": {c: topics[c] for c in order},
                   "prerequisites": [], "prior_knowledge": "International GCSE Physics",
                   "levels": ["A Level", "AS"]}
    json.dump(spec, open(paths.SYLLABUS, "w"), ensure_ascii=False, indent=1)
    print(f"-> {paths.SYLLABUS}")


if __name__ == "__main__":
    main()

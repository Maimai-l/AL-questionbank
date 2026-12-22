#!/usr/bin/env python3
"""Screen the WPH (Edexcel IAL Physics) past-paper rows for OCR errors in the question text,
for free, before any sub-agent sees them.

    python3 -I pipeline/text/wph_screen.py screen [--units 1 2 3] [--series s24 j24]     # raw/wph/screen/questions.json
    python3 -I pipeline/text/wph_screen.py batches [--size 20] [--limit N] [--out wph-q1]

The papers have their own text layer (question_text, exact words), and the question text
shown is the OCR of the crop (question_latex). screen checks that every body line of the
text layer, three words or more, appears in the OCR text, comparing letters and digits only
("N m" = "Nm", "10⁻¹" = "10^{-1}"). Lines that are not body text are left out: figure labels
(a body line starts in one of the paper's text columns, where the long lines of the paper
start; a label sits anywhere in a figure), the answer lines ("Mass = ......"), the Total
line, and lines with nothing but numbers. A line counts as missing when its letters and
digits are not a run of the OCR text's.

batches writes the prompts for the rest (raw/text_fix/<out>/batch_NN.md): each question's
crop, the missing lines and the current text; the sub-agent writes out/batch_NN.json, which
fix_batches.py verify checks and fix_batches.py apply records.
"""
import argparse, collections, difflib, glob, importlib.util, json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from lib import db, paths  # noqa: E402

RAW = os.path.join(paths.RAW, "wph")
OUT = os.path.join(RAW, "screen", "questions.json")
SUP = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹₀₁₂₃₄₅₆₇₈₉", "01234567890123456789")


def wph_papers():
    spec = importlib.util.spec_from_file_location("wph_papers", os.path.join(ROOT, "pipeline", "split", "wph_papers.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def norm(t):
    """Letters and digits only, lower case, with LaTeX commands dropped (sin, cos kept)."""
    t = re.sub(r"<img[^>]*>", " ", t or "").translate(SUP)
    t = re.sub(r"\\(sin|cos|tan|log|ln|exp)\b", r" \1 ", t)
    t = re.sub(r"\\[a-zA-Z]+", " ", t)
    return re.sub(r"[^a-z0-9]", "", t.lower())


def columns(pages):
    """The x where the paper's body lines start: the x0 of 15+ lines of 45+ characters."""
    c = collections.Counter(round(x0) for ls in pages for x0, y0, x1, y1, t in ls if len(t) >= 45)
    return sorted(x for x, n in c.items() if n >= 15)


OPTION = re.compile(r"^([A-D])\t\s*(\S.*)$")      # the text layer has a tab after the letter


def option(line, mcq):
    """The text of a multiple-choice option line ("A\t kg m s⁻¹"), else None."""
    m = OPTION.match(line[4].strip()) if mcq else None
    if m and len(norm(m.group(2))) >= 2 and not re.search(r"[\x00-\x08\x0b-\x1f]", m.group(2)):
        return m.group(1) + " " + m.group(2).strip()
    return None


def body(line, cols):
    x0, y0, x1, y1, t = line
    if re.search(r"Total for Question", t, re.I):
        return False
    if not any(abs(x0 - c) <= 3 for c in cols):
        return False                                  # a figure label
    s = re.sub(r"^\*?\s*\d{1,2}\s+", "", t).strip()   # the question number
    if len(re.findall(r"[A-Za-z0-9]+", s)) < 3 or not re.search(r"[A-Za-z]{3}", s):
        return False
    if re.search(r"(=|\.{3,}|…)\s*\S{0,6}\s*$", s):   # an answer line: "Mass = ....... kg"
        return False
    if re.search(r"[\x00-\x08\x0b-\x1f]", s):         # a symbol font's codes
        return False
    return True


def screen_paper(f, latex):
    """{id: {"mcq", "missing"}} of one paper; latex: {id: question_latex}."""
    w = wph_papers()
    import pymupdf
    paper, out = json.load(open(f, encoding="utf-8")), {}
    doc = pymupdf.open(os.path.join(RAW, "qp", paper["qp"]))
    pages = [w.page_lines(p) for p in doc]
    cols = columns(pages)
    for q in paper["questions"]:
        if not latex.get(q["id"]):
            continue
        have = norm(latex[q["id"]])
        miss = []
        for p, y0, y1 in q["pieces"]:
            for line in pages[p]:
                if not (line[3] > y0 and line[1] < y1):
                    continue
                opt = option(line, q["mcq"])
                if opt:     # "A kg m s⁻¹": the letter and the option's text, in a row
                    if norm(opt) not in have:
                        miss.append(opt)
                elif body(line, cols):
                    s = re.sub(r"^\*?\s*\d{1,2}\s+", "", line[4]).strip()
                    s = re.sub(r"\.{6,}", "", s).strip()
                    if norm(s) and norm(s) not in have:
                        miss.append(s)
        if miss:
            out[q["id"]] = {"mcq": q["mcq"], "missing": miss}
    return out


def screen(a):
    from concurrent.futures import ProcessPoolExecutor
    con = db.connect()
    latex = {r["id"]: r["question_latex"] for r in con.execute(
        "SELECT id, question_latex FROM questions WHERE syllabus = 'WPH' AND month > 0")}
    files = [f for f in sorted(glob.glob(os.path.join(RAW, "work", "WPH_*.json")))
             if re.search(r"_1(\d)[au]?\.json$", f).group(1) in a.units
             and (not a.series or os.path.basename(f).split("_")[1] in a.series)]
    out = {}
    with ProcessPoolExecutor(max_workers=4) as ex:
        jobs = [ex.submit(screen_paper, f, {k: v for k, v in latex.items()
                                            if k.startswith(os.path.basename(f)[:-5] + "_q")}) for f in files]
        for j in jobs:
            out.update(j.result())
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    n = sum(len(v["missing"]) for v in out.values())
    print(f"{len(files)} 份卷，{len(out)} 题有 {n} 行在 OCR 文字中找不到 -> {os.path.relpath(OUT, ROOT)}")


TASK = """# WPH 题干校对批次 {n}

题库里 Edexcel IAL 物理真题的题干是题图的 OCR 结果。程序把原卷 PDF 文字层(字词准确)与 OCR 文字逐行比对，
下面每题列出的「对不上的行」在 OCR 文字里找不到。请打开题图逐题核对，改正 OCR 文字中的错误。

## 每题的材料

- 题图：整道题的原卷裁图，是判断的依据。用 Read 打开。
- 对不上的行：原卷文字层中、在当前题干里找不到的行。原因可能是 OCR 漏了句子、读错了字词或单位
  (如把 `kg m s⁻¹` 读成 `kg·m⁻¹`),也可能只是文字层本身把公式拆散了(分式写成 `5³³`、`²²²²` 这类)。
  文字层拆散公式的情况不需要改。
- PDF 文字层：全题文字，字词准确，但公式、分式、表格被打散;核对字词用。
- 当前题干：要改的文本。

## 改法

1. 只改与题图不符之处：漏掉的句子按原位置补上，读错的字词、数字、单位、符号改正，残缺的片段(如单独的 `T`、`1. ases.`)删去或补全。
   其余文字、换行、格式一律保持原样，不要改写、概括或重新排版。
2. 保持现有格式：小问标签 `(a)`、`(i)` 在行首;分值 `[3]` 在小问末尾;公式用 `$...$` 中的 LaTeX;
   单位的上标写成 `$\\mathrm{{m\\,s^{{-1}}}}$` 或 `m s$^{{-1}}$` 一类均可;表格用 Markdown 表格;
   `<img src=...>` 插图标签原样保留，不要增删。选择题的四个选项各占一行，以 `A `、`B `、`C `、`D ` 开头。
3. 原卷本身印错的地方不改。
4. 所有对不上的行都只是文字层拆散公式、当前题干其实正确时，该题写 `null`。

## 输出

把 JSON 数组写到 `{out}`,每题一项：

```json
{{"id": "WPH_o23_11_q02", "question": "完整的新题干,或 null", "scheme": null, "why": "一句中文：改了什么"}}
```

- 改动时写出**完整**的新题干(不是片段)。`scheme` 一律写 `null`。
- 写完后运行 `python3 pipeline/text/fix_batches.py verify {out}`,按报告修改，直到输出「全部通过」。
- 只写这一个 JSON 文件。不改数据库与其他文件，不运行 sync.py 或 git,不启动子 agent。
  最后的回复只报告题数与改动的题数。

## 题目
"""


def batches(a):
    import json as _json
    con = db.connect()
    found = _json.load(open(OUT, encoding="utf-8"))
    ids = sorted(found)
    if a.skip_done:
        fixes = os.path.join(ROOT, "pipeline", "text", "text_fixes.jsonl")
        done = {_json.loads(l)["id"] for l in open(fixes, encoding="utf-8")} if os.path.exists(fixes) else set()
        seen = set()
        for f in glob.glob(os.path.join(paths.RAW, "text_fix", "wph-*", "out", "batch_*.json")):
            seen |= {x["id"] for x in _json.load(open(f, encoding="utf-8"))}
        ids = [i for i in ids if i not in done and i not in seen]
    if a.units:
        ids = [i for i in ids if re.match(r"WPH_[a-z]\d\d_1(\d)", i).group(1) in a.units]
    if a.limit:
        ids = ids[:a.limit]
    out_dir = os.path.join(paths.RAW, "text_fix", a.out)
    os.makedirs(os.path.join(out_dir, "out"), exist_ok=True)
    rel = lambda p: os.path.relpath(p, ROOT)
    n = 0
    for b in range(0, len(ids), a.size):
        n += 1
        out = rel(os.path.join(out_dir, "out", f"batch_{n:02d}.json"))
        text = [TASK.format(n=n, out=out)]
        for i in ids[b:b + a.size]:
            r = con.execute("SELECT * FROM questions WHERE id = ?", (i,)).fetchone()
            crop = paths.resolve(r["image"])
            miss = "\n".join(f"- `{x}`" for x in found[i]["missing"])
            text.append(
                f"\n### {i}(第 {r['q']} 题，共 {r['marks']} 分;各小问分值 {r['marks_parts']})\n\n"
                f"题图:{rel(crop)}\n\n对不上的行:\n\n{miss}\n"
                f"\nPDF 文字层:\n\n````\n{r['question_text'] or ''}\n````\n"
                f"\n当前题干:\n\n````\n{r['question_latex'] or ''}\n````\n")
        with open(os.path.join(out_dir, f"batch_{n:02d}.md"), "w", encoding="utf-8") as f:
            f.write("".join(text))
        print(f"{rel(out_dir)}/batch_{n:02d}.md  {len(ids[b:b + a.size])} 题")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("screen")
    p.add_argument("--units", nargs="+", default=["1", "2", "3"])
    p.add_argument("--series", nargs="+", help="only these series, e.g. s24 j24")
    p.set_defaults(fn=screen)
    p = sub.add_parser("batches")
    p.add_argument("--size", type=int, default=20)
    p.add_argument("--limit", type=int)
    p.add_argument("--out", default="wph-q1")
    p.add_argument("--skip-done", action="store_true")
    p.add_argument("--units", nargs="+", help="only these units, e.g. 1")
    p.set_defaults(fn=batches)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Screen question text OCR'd from scanned book pages for OCR errors, for free, before
any sub-agent sees it.

    python3 -I pipeline/text/book_screen.py ocr --like '9702_pwb_%' [--workers 4] [--pack 10]
    python3 -I pipeline/text/book_screen.py screen --like '9702_pwb_%' [--name pwb]
    python3 -I pipeline/text/book_screen.py batches --like '9702_pwb_%' --out pwb-q1 [--name pwb] [--size 20]

The workbook pages are scans without a text layer, so wph_screen.py's check against the
PDF's exact words is not possible. Instead the question's crop (column image) is read a
second time with PaddleOCR-VL (ocr.py; one crop per page of a packed PDF, where the first
reading was of the whole book page), and the two readings are compared. Where they agree
the text is very probably right; where they differ one of them is wrong, and that row goes
to a proofreader.

ocr     reads each row's crop into raw/ocr/q_book_crops.jsonl (ocr.py's cache: one line per
        crop, {"id": <image file without .png>, "latex"}; figures become [DIAGRAM], nothing
        is written under data/). Rows already cached are skipped; failed crops are tried
        once more.
screen  compares question_latex with the crop's reading, both reduced to letters and digits
        (LaTeX commands dropped but sin, cos ... kept, superscripts made plain, image tags,
        [DIAGRAM], figure captions "Figure 5.7", answer lines of dots dropped). Each text is
        cut into segments at line ends, sentence ends and [n] marks; a segment of three
        words or more that is not a run of the other text is a difference, as is a number
        found in one text and not the other. Rows with a difference are written to
        raw/text_fix/book_screen/<name>.json: {id: {"stored": [...], "crop": [...],
        "numbers": [...], "labels": [...]}} (segments of the stored text missing from the crop's reading,
        and the reverse).
        The stored text is also linted for part labels left as the book prints them ("c By
        considering", "(a) 1 a Explain", "iiii"): "labels" in the same file. Those come from
        the import's label reading, whose marks per part (marks_parts) are then usually merged
        as well, so they are fixed there, not by a proofreader. "marks": where the crop's
        reading shows every part's marks (they add up to its [Total: n]) and they differ from
        marks_parts.
batches writes the proofreading prompts for the rows with a text difference (--labels: also the
        rows flagged for labels or marks only), raw/text_fix/<out>/batch_NN.md;
        the sub-agent writes out/batch_NN.json, which fix_batches.py verify checks and
        fix_batches.py apply records.
"""
import argparse, json, os, re, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from lib import db, paths  # noqa: E402

CACHE = os.path.join(paths.RAW, "ocr", "q_book_crops.jsonl")
SCREEN = os.path.join(paths.RAW, "text_fix", "book_screen")
SUP = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹₀₁₂₃₄₅₆₇₈₉⁺⁻", "01234567890123456789+-")


def rows(like):
    con = db.connect()
    return list(con.execute("SELECT * FROM questions WHERE id LIKE ? AND image IS NOT NULL ORDER BY id", (like,)))


def cache_key(r):
    return os.path.basename(r["image"])[:-4]


def load_cache():
    """{image stem: latex}, the last good reading of each crop."""
    out = {}
    if os.path.exists(CACHE):
        for ln in open(CACHE, encoding="utf-8"):
            try:
                d = json.loads(ln)
            except ValueError:
                continue
            if "latex" in d:
                out[d["id"]] = d["latex"]
    return out


def ocr(a):
    sys.path.insert(0, os.path.join(ROOT, "pipeline", "ocr"))
    import ocr as paddle
    groups = {}
    for r in rows(a.like):
        crop = paths.resolve(r["image"])
        if crop:
            groups.setdefault(os.path.dirname(crop), []).append({"image": os.path.basename(crop)})
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    for attempt in range(2):            # the second pass retries the crops that failed
        for imgdir, qs in groups.items():
            with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
                json.dump(qs, f)
            try:
                paddle.main(f.name, imgdir, CACHE, a.workers, a.pack)
            finally:
                os.unlink(f.name)
    have = load_cache()
    n = sum(len(qs) for qs in groups.values())
    left = sum(1 for qs in groups.values() for q in qs if q["image"][:-4] not in have)
    print(f"{n} 张题图，已读 {n - left},失败 {left} -> {os.path.relpath(CACHE, ROOT)}")


# ---- comparison ----

CAPTION = r"(?:Figure|Fig\.?|Table|Diagram|Graph)\s*[A-Z]?\d+(?:\.\d+)?[a-z]?"


def strip(t):
    """The text without what only one of the two readings has: image tags and [DIAGRAM],
    HTML tags, Markdown headings and table rules, figure captions on a line of their own
    ("Figure 5.7", "Diagram 1"), answer lines of dots."""
    t = re.sub(r"<img[^>]*>|\[DIAGRAM\]", "\n", t or "")
    t = re.sub(r"\\n(?=[A-Z0-9(\s])", "\n", t)              # a table cell's line break, written out
    t = re.sub(r"</?(div|table|tr|td|th|br|p|span|b|i|sup|sub|center)\b[^>]*>", "\n", t, flags=re.I)
    t = re.sub(r"(?m)^[ \t]*#+[ \t]*", "", t)
    t = re.sub(rf"(?mi)^[ \t]*{CAPTION}[ \t]*(?=\[\d+\]|$)", "", t)
    t = re.sub(r"(\.\s*){4,}|…{2,}|_{3,}", "\n", t)
    t = re.sub(r"(?m)^\s*\|?[\s:|-]+\|?\s*$", "\n", t)       # | --- | --- |
    t = re.sub(r"\\nu\b|ν", "v", t)                          # ν and v look the same in the book's italics
    return t.translate(SUP)


def norm(t):
    """Letters and digits only, lower case, LaTeX commands dropped (sin, cos ... kept)."""
    t = re.sub(r"\\(sin|cos|tan|log|ln|exp|lg)\b", r" \1 ", t)
    t = re.sub(r"\\[a-zA-Z]+", " ", t)
    return re.sub(r"[^a-z0-9]", "", t.lower())


LABEL = re.compile(r"^\s*(?:\((?:[a-h]|i{1,3}|iv|vi{0,3}|ix|x)\)\s*|(?:[a-h]|i{1,3}|iv|vi{0,3})\s+(?=\S))+")


def prepare(t, nxt=None):
    """strip(), with hyphenation at line ends joined and the question number at the start
    ("1 a Define speed") taken out. For the crop's reading (nxt: the next question's number),
    what follows "[Total: 7]" or the next question's number is cut off: the crop ran into
    the next question."""
    t = re.sub(r"(\w)-\s*\n\s*(\w)", r"\1\2", t or "")
    t = strip(t).lstrip()
    t = re.sub(r"^\d{1,2}\s+(?=\S)", "", t, count=1)
    if nxt:
        t = re.split(rf"\[\s*Total\s*:?\s*\d+\s*\]|\n[ \t]*{nxt}[ \t]+(?:[a-h][ \t]+)?(?=[A-Z])", t, maxsplit=1)[0]
    t = re.sub(r"\[\s*Total\s*:?\s*\d+\s*\]", "\n", t, flags=re.I)
    t = re.sub(r"(\[\d+\])", r"\1\n", t)                  # the crop's reading runs parts on: "[2] b Tides"
    return "\n".join(LABEL.sub("", line) for line in t.split("\n"))   # labels are compared apart (lint)


def segments(t, nxt=None):
    """The text's pieces to look for in the other: split at line ends, sentence ends and
    [n] marks, part labels taken off; pieces of three words or more. In the crop's reading
    a line of four words or fewer without a full stop is a label inside a figure, and is
    left out."""
    out = []
    for line in prepare(t, nxt).split("\n"):
        if nxt and len(re.findall(r"[A-Za-z0-9]+", line)) <= 4 and not re.search(r"[.?:]\s*$", line):
            continue
        for s in re.split(r"\[\d+\]|[.?!](?=\s+[A-Z(])|[:;](?=\s)", line):
            s = LABEL.sub("", s).strip()
            if len(re.findall(r"[A-Za-z0-9]+", re.sub(r"\\[a-zA-Z]+", " ", s))) >= 3 and norm(s):
                out.append(s)
    return out


def numbers(t, nxt=None):
    """The numbers in the text, as a multiset; marks [n], figure numbers and the
    question number left out, digit groups ("30 000") joined."""
    t = re.sub(rf"\[[^\]\n]{{0,6}}\]|{CAPTION}", " ", prepare(t, nxt))   # marks; "[F1]"
    t = re.sub(r"(\d)(?:\s|\\[,;: ]|~|\{,\}|,)+(?=\d{3}(?!\d))", r"\1", t)
    return sorted(re.findall(r"\d+(?:\.\d+)?", t))


def missing(src, other, nxt=None, other_nxt=None):
    """src's segments not in other; nxt is set when that text is the crop's reading."""
    have = norm(prepare(other, other_nxt))
    return [s for s in segments(src, nxt) if norm(s) not in have]


def compare(stored, crop, q):
    """(stored segments not in the crop's reading, crop segments not in stored, number
    diff); q is the question's number in the book."""
    a, b = missing(stored, crop, None, q + 1), missing(crop, stored, q + 1)
    na, nb = numbers(stored), numbers(crop, q + 1)
    diff = []
    for x in sorted(set(na) | set(nb)):
        if na.count(x) != nb.count(x):
            diff.append(f"{x}: 题干 {na.count(x)} 处，题图 {nb.count(x)} 处")
    return a, b, diff


BARE = re.compile(r"(?m)^[ \t]*(?:\([a-h]\)[ \t]*)?(?:\d{1,2}[ \t]+)?(?:[a-h]|i{1,3}|iv|vi{0,3}|[iv]{4,})[ \t]+(?=[A-Z])")


def lint(stored):
    """Lines of the stored text whose part label was not turned into "(c)": "c By
    considering ...", "(a) 1 a Explain ...", "iiii Explain ..."."""
    return [ln.strip()[:60] for ln in stored.split("\n") if BARE.match(ln)]


def marks_check(r, crop):
    """The marks per part the crop's reading shows ([2] ... [Total: 9]), where they add up
    to its total, when they differ from marks_parts: parts merged on import."""
    tot = re.search(r"\[\s*Total\s*:?\s*(\d+)\s*\]", crop)
    got = [int(x) for x in re.findall(r"\[(\d+)\]", crop[:tot.start()] if tot else "")]
    want = json.loads(r["marks_parts"] or "null")
    if tot and got and sum(got) == int(tot.group(1)) and got != want:
        return [f"分值列表 {want},题图读法 {got}"]
    return []


def screen(a):
    have = load_cache()
    out, nocrop = {}, []
    rs = rows(a.like)
    for r in rs:
        crop = have.get(cache_key(r))
        if crop is None:
            nocrop.append(r["id"])
            continue
        stored = r["question_latex"] or r["question_text"] or ""
        s, c, n = compare(stored, crop, r["q"])
        lab, mk = lint(stored), marks_check(r, crop)
        if s or c or n or lab or mk:
            out[r["id"]] = {"stored": s, "crop": c, "numbers": n, "labels": lab, "marks": mk}
    os.makedirs(SCREEN, exist_ok=True)
    path = os.path.join(SCREEN, f"{a.name}.json")
    json.dump(out, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    kinds = {k: sum(1 for v in out.values() if v[k]) for k in ("stored", "crop", "numbers", "labels", "marks")}
    text = sum(1 for v in out.values() if v["stored"] or v["crop"] or v["numbers"])
    print(f"{len(rs)} 题,{len(out)} 题标出：文字有差异 {text}(题干行缺于题图 {kinds['stored']},题图行缺于题干 "
          f"{kinds['crop']},数字不同 {kinds['numbers']}),小问标签未转写 {kinds['labels']},"
          f"分值列表与题图不同 {kinds['marks']};无题图读法 {len(nocrop)} -> {os.path.relpath(path, ROOT)}")


TASK = """# 练习册题干校对批次 {n}

题库里这些题的题干是扫描书页的 OCR 结果(整页读出后按题切开)。程序又把每道题的题图单独 OCR 了一遍，
两次读法逐行比对，下面每题列出的是两者对不上的地方。两次读法有一次是错的，也可能都没错(只是排版不同)。
请打开题图逐题核对，改正当前题干中真正的 OCR 错误。

## 每题的材料

- 题图：整道题的扫描裁图，是判断的唯一依据。用 Read 打开。
- 当前题干中、题图读法里没有的行：可能是当前题干读错了，也可能是第二次读法读错了。
- 题图读法中、当前题干里没有的行：可能是当前题干漏了或读错了，也可能是第二次读法多读、读错了
  (插图里的标注、页眉页脚、相邻题的文字常被一起读进来，这些不要加进题干)。
- 数字不同：两次读法里某个数出现的次数不同。
- 分值列表：题库记录的各小问分值与题图读法中的 `[n]` 不同(多为两个小问被并成一个，其中一个小问的标签丢了)。
- 小问标签未转写的行：当前题干里写成 `c By considering …`、`(a) 1 a Explain …`、`iiii Explain …` 的行，
  标签应写成 `(c)`、`(iii)` 这样，并去掉多出的题号。
- 题图第二次读法：全题文字，仅供参考，不是标准。
- 当前题干：要改的文本。

## 改法

1. 只改与题图不符之处：读错的字词、数字、单位、符号、上下标改正，漏掉的句子按原位置补上，多出来的残片删去。
   其余文字、换行、格式一律保持原样，不要改写、概括或重新排版，不要因为第二次读法的写法不同就照抄。
2. 保持现有格式：小问标签 `(a)`、`(i)` 在行首;分值 `[3]` 在小问末尾;公式与带上下标的单位用 `$...$` 中的 LaTeX
   (如 `$9.81\\,\\mathrm{{m\\,s^{{-2}}}}$` 或 `m s$^{{-1}}$`);表格用 Markdown 表格或原有的 HTML 表格;
   `<div ...><img src=...></div>` 插图标签与其下的图题(如 `Figure 5.7`)原样保留，不要增删、不要改路径。
   插图里的文字(坐标轴、标注)不要写进题干。
3. 小问标签照题图改成 `(a)`、`(ii)` 的写法，漏掉的标签补上，读错的(如 `iiii`)改正。
4. 原书本身印错的地方不改。看不清时不改。
5. 对不上之处都只是第二次读法的问题、当前题干其实正确时，该题写 `null`。

## 输出

把 JSON 数组写到 `{out}`,每题一项:

```json
{{"id": "9702_pwb_ch01_q01", "question": "完整的新题干，或 null", "scheme": null, "why": "一句中文：改了什么"}}
```

- 改动时写出**完整**的新题干(不是片段)。`scheme` 一律写 `null`。
- 写完后运行 `python3 pipeline/text/fix_batches.py verify {out}`,按报告修改，直到输出「全部通过」。
  报告「最低一级小问 n 个，原卷分值 m 个」而你的小问标签与题图一致时，是题库记录的分值列表有误，不要为此改动标签，
  在 `why` 里写明「分值列表有误」。
- 只写这一个 JSON 文件。不改数据库与其他文件，不运行 sync.py 或 git,不启动子 agent。
  最后的回复只报告题数与改动的题数。

## 题目
"""


def batches(a):
    found = json.load(open(os.path.join(SCREEN, f"{a.name}.json"), encoding="utf-8"))
    have = load_cache()
    text_diff = lambda f: f["stored"] or f["crop"] or f["numbers"]
    rs = [r for r in rows(a.like) if r["id"] in found and (a.labels or text_diff(found[r["id"]]))]
    if a.limit:
        rs = rs[:a.limit]
    out_dir = os.path.join(paths.RAW, "text_fix", a.out)
    os.makedirs(os.path.join(out_dir, "out"), exist_ok=True)
    rel = lambda p: os.path.relpath(p, ROOT)
    bullets = lambda xs: "\n".join(f"- `{x}`" for x in xs) or "(无)"
    n = 0
    for b in range(0, len(rs), a.size):
        n += 1
        out = rel(os.path.join(out_dir, "out", f"batch_{n:02d}.json"))
        text = [TASK.format(n=n, out=out)]
        for r in rs[b:b + a.size]:
            f = found[r["id"]]
            text.append(
                f"\n### {r['id']}(第 {r['q']} 题，共 {r['marks']} 分;各小问分值 {r['marks_parts']})\n\n"
                f"题图:{rel(paths.resolve(r['image']))}\n\n"
                f"当前题干中、题图读法里没有的行:\n\n{bullets(f['stored'])}\n\n"
                f"题图读法中、当前题干里没有的行:\n\n{bullets(f['crop'])}\n\n"
                f"数字不同:\n\n{bullets(f['numbers'])}\n\n"
                f"小问标签未转写的行:\n\n{bullets(f.get('labels', []))}\n\n"
                f"分值列表:\n\n{bullets(f.get('marks', []))}\n"
                f"\n题图第二次读法:\n\n````\n{have.get(cache_key(r), '')}\n````\n"
                f"\n当前题干:\n\n````\n{r['question_latex'] or ''}\n````\n")
        with open(os.path.join(out_dir, f"batch_{n:02d}.md"), "w", encoding="utf-8") as fh:
            fh.write("".join(text))
        print(f"{rel(out_dir)}/batch_{n:02d}.md  {len(rs[b:b + a.size])} 题")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("ocr")
    p.add_argument("--like", required=True, help="SQL LIKE pattern on id, e.g. '9702_pwb_%%'")
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--pack", type=int, default=10)
    p.set_defaults(fn=ocr)
    p = sub.add_parser("screen")
    p.add_argument("--like", required=True)
    p.add_argument("--name", default="pwb", help="raw/text_fix/book_screen/<name>.json")
    p.set_defaults(fn=screen)
    p = sub.add_parser("batches")
    p.add_argument("--like", required=True)
    p.add_argument("--name", default="pwb")
    p.add_argument("--out", required=True)
    p.add_argument("--size", type=int, default=20)
    p.add_argument("--limit", type=int)
    p.add_argument("--labels", action="store_true",
                   help="also the rows flagged only for part labels or marks (by default left to the import script)")
    p.set_defaults(fn=batches)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()

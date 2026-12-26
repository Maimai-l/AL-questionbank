#!/usr/bin/env python3
"""Rewrite CAIE question text and mark schemes against the original pages, through
sub-agents, and keep the result as replayable corrections.

    python3 pipeline/text/fix_batches.py plan --syllabus 9618 [--component 3] [--size 20] [--out run1] [--skip-done] [--focus diagrams|errata] [--notes N.json] [ID ...]
    python3 pipeline/text/fix_batches.py verify raw/text_fix/run1/out/batch_01.json
    python3 pipeline/text/fix_batches.py apply [--write]

plan    writes one prompt file per batch, raw/text_fix/<run>/batch_NN.md, with each
        question's crop, the PDF text layer, the current text and mark scheme, and the
        mark scheme pages (rendered to raw/text_fix/pages/). A general-purpose sub-agent
        writes raw/text_fix/<run>/out/batch_NN.json:
        [{"id", "question": text | null, "scheme": text | null, "why"}], null meaning
        the current text is right. "mechanical": true marks a rewrite made by a
        script (normalize_text.py): only problems the current text does not have are reported.
verify  checks one result file: formulas render (check_latex.py), no [DIAGRAM] is left,
        every scheme block ends with its marks and they add up to the question's marks,
        the parts match the paper's tariffs, the text keeps the text layer's words.
apply   appends what passes to pipeline/text/text_fixes.jsonl and, with --write,
        replays that file into the database. A line is {id, column, base, text, why}:
        it replaces the column only while the column still holds the text whose sha1
        starts with `base`, so a line made from an older text is skipped, not forced.
        Run before split_parts.py; then split_parts.py --write.

The text written is what the pages and the exports read: question_latex (else
question_text) and ms_latex (else ms_text).
"""
import argparse
import collections
import functools
import glob
import hashlib
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import pymupdf  # noqa: E402

from lib import db, paths, scheme  # noqa: E402
from manager import bank  # noqa: E402
from pipeline.ocr.latex_fix_batches import _pdf, scheme_pages, upright  # noqa: E402
from pipeline.text import check_latex  # noqa: E402
from pipeline.text.audit_text import classify_ms, classify_q  # noqa: E402

WORK = os.path.join(paths.RAW, "text_fix")
PAGES = os.path.join(WORK, "pages")
FIXES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "text_fixes.jsonl")
WORD = re.compile(r"[A-Za-z]{4,}")

PHYSICS = """## 9702 评分细则的格式(优先于下文「评分细则的写法」第 1–2 条)

9702 的评分细则保持现有的**行格式**,不要改成分块格式:每个评分点一行,写成 `答案  |  评分码  |  说明`
(两侧各两个空格的竖线;没有说明时省略第二个竖线),评分码照原页写 `B1`、`C1`、`A1`、`M1`(一行有两个码写成 `C1 C1`),
卷 5 写分数(`|  1`)。每个小问的第一行以小问标签加两个空格开头(如 `3(b)(ii)  `),同一评分点的续行与 `or`
另起一行、不带竖线。原页列出几种答法时，各答法之间单独一行写 `OR`。各评分码合计等于题目分值(另一种答法不重复计)。
**当前评分细则格式正确、内容与原页一致时写 `null`,不要只为了改格式而重写。**
题干同样:不要只为了统一公式里的空格、斜体等写法而重写;有错字、漏字、漏分值、公式或表格读错时才写新文本。
选择题的评分细则只有答案字母,一律写 `null`;答案与题干不符时在 `why` 里说明。

"""

WPH = """## WPH(Edexcel)的格式(优先于上文的写法)

题干:小问分值写成 `[3]`,放在小问末尾;题末的 `(Total for Question 15 = 14 marks)` 保留。选择题四个选项各占一行,
以 `A `、`B `、`C `、`D ` 开头。原图的答题横线、`DO NOT WRITE IN THIS AREA` 等页边文字不写;答题行印有名称或单位的,写成 `名称 = ………`。

评分细则:当前文本取自 PDF 文字层,分式、上下标与矢量符号常被拆散。对照原页写出**完整**的新文本:

1. 每个小问第一行以标签加两个空格开头,如 `15(b)(ii)  `,标签与当前文本相同;`*15(a)` 的星号不写。
2. 每个评分点占一行,行末写 `  |  (1)`(两个空格、竖线、两个空格、分值);原页 `(1)` 在哪一个评分点旁就写在哪一行。
   一个评分点有几行时,`(1)` 写在原页所在的那一行。`Or`、`Accept`、`MP2 dependent on MP1`、`allow ecf` 等说明照原页写,另起一行时不带分值。
3. Mark 列的小问合计与 `Total for question` 不写。
4. `Example of calculation` 及其算式写在该小问的评分点之后,每步一行,公式用 LaTeX,不带分值。
5. 六分的论述题:评分说明照写,`IC points` 等表格写成 Markdown 表格,`Indicative content` 的每一点以 `• ` 开头,`Or` 单独一行。
6. 选择题的 `scheme` 写 `null`。

"""

FOCUS = """## 本批是图示复核

这些题已经按下文的规则审校过一轮,文本格式、分值、字词都已核对。本批**只复核图示的文字描述**:题干中的 `Diagram:`
段落,以及评分细则中描述示例图、答案草图的 `Diagram:` 段落。逐题打开题图和评分细则原页,逐项核对:

1. 图中**标出的**数值、坐标、长度、角度、标签、刻度,文字里必须一字不差;漏写的补上,写错的改正。
2. 图中**没有标出、要从网格读取**的值:对着网格线仔细读,读得准的写出;读不准的不要写具体数,
   改为描述位置(如「在 x = 1 与 x = 2 之间」)。凡是读取所得的数,前面写 approximately 或写明「读自网格」。
   不要写出图上不存在、只是推算出来的点。
3. 曲线与草图:形状、经过的标注点、与坐标轴的交点、极值点、渐近线、阴影区域、各段的位置关系,要与原图一致;
   原图没有表现的特征不要写。
4. 图示以外的文字原则上不动;只有看到明显与原图不符之处才一并改正,并在 `why` 里写明。
5. 图示描述全部正确时,该项写 `null`。改动时照常写出**完整**的新文本。

`why` 里写明核对了哪几幅图、改了哪些值。

"""

WORKBOOK = ("练习册的题,评分细则取自真题原卷第 {q} 题;小问标签照评分细则原页写。原页每行右侧有评分码、Guidance 与小计,"
            "`Total:` 行不写。括号里的评分码如 `(B1`、`A1)` 只表示几种方法的起止,写成 `B1`、`A1`。")

PRACTICE = ("练习题,没有评分细则原页:`scheme` 写 null。题号、分值、总分行、答题行都以题图为准,题图上没有印的不要补,"
            "题图上印了而文本没有的补上;上面的「各小问分值」中 null 表示该小问旁没有印分值。")

BOOK_SCHEME = ("教材练习题,评分细则取自 {src}。`scheme` 照评分细则原页改写,但题号沿用当前评分细则的(教材中的题号),"
               "小问标号与教材题面不同时照题面写;教材没有收入的小问不写。题号、分值、总分行以题图为准,题图上没有印的不要补。")

ERRATA = """## 本批是原卷错误更正

这些题已经审校过,文本与原页一致。但原卷本身有印刷错误或笔误,上一轮按原页保留了;每题下面的「已知问题」
是当时的记录。本批**只更正原卷本身的错误**,按下文「原卷本身的错误」一节处理:

1. 逐条核对「已知问题」:先在原页上确认,再通过计算或推导确定正确写法,改正。记录若只是格式说明、
   或该处其实没有错误、或已经改正,就不改。
2. 核对时顺带发现同一题里其他原卷错误,一并改正。
3. 其余文字、格式、评分码、Guidance 一律不动。
4. 题干与评分细则互相矛盾时,先判断哪一边错:题干与题图一致而答案与之不符,改评分细则;
   题干本身印错(与题图、答案和评分细则都不符),改题干。
5. 不需要改的题写 `null`。改动时照常写出**完整**的新文本,`why` 写明原写法、改为什么和依据。

"""

TASK = """# 题干与评分细则更正批次 {n}

题库的题干与评分细则来自 OCR,有大段丢失、乱码、串题,图示只剩 `[DIAGRAM]`。不带图片的导出只给读者这些文本,
所以要让**只读文本的人也能完整作答、按评分细则判分**。请逐题对照原图重写。

## 每题的材料

- 题图:整道题的裁图(可能很长),这是题干的依据。用 Read 打开。
- PDF 文本层:从 PDF 直接取出的文字,字词通常准确,但排版、表格、公式被打散;用来核对字词。
- 当前题干、当前评分细则:要更正的文本。
- 评分细则原页:列出的页可能包含相邻题,按左列题号找到本题。

## 题干的写法

1. 从题号开始,按原图顺序写出全部文字,一个字不漏;不要改写、概括或补充原图没有的内容。
2. 小问标签 `(a)`、`(b)`、`(i)`、`(ii)` 放在各自一行的行首,写法与原图相同;分值 `[3]` 留在原图的位置(行末)。
3. 答题横线、空白答题框不写;需要填写的表格写成 Markdown 表格,空格留空;需要补全的代码或伪代码中的空位写成 `………`。
4. 表格写成 Markdown 表格(`| A | B |`)。代码与伪代码放进 ``` 代码块,保留原图的缩进与换行。
5. 公式用 LaTeX,放在 `$...$` 中;编程语言、伪代码、SQL 里的符号照原样写,不要改成 LaTeX。
   金额等处的美元符号写成只含 `\\$` 的公式 `$\\$$`(如 `$\\$$1.75`);紧接着就是公式时并进同一个公式(如 `$\\$x$`)。
   KaTeX 会把公式外的 `\\$` 当作公式的起点,所以不要单独写 `\\$`,也不要用 `\\char36`、`\\textdollar`。
6. **图示要写成文字**(不要留 `[DIAGRAM]`)。在图的位置写一行 `Diagram:`,接着用以下方式之一写出图中全部信息:
   - 逻辑电路:每个门写成一行表达式,如 `P = A XOR B`,并写出输出 `X = …`;
   - 寄存器、比特位、方框中的数:按顺序写出,如 `ACC: 0 1 1 0 0 1 0 1`;
   - 带权图、网络:每条边一行,如 `Base – Town1: 4`;
   - 连线题:分别列出左列与右列的全部选项(`- …`);
   - 流程图、状态图:按编号写出每个框与每条箭头及其条件;
   - 栈、队列、数组、内存图:写成表格,指针标注写在对应行;
   - 数据库表结构、类图:按原图逐项写出;
   - 坐标图、函数图像:写出坐标轴、曲线的方程或形状、标出的点及其坐标、渐近线、阴影区域的边界;
   - 几何图、三角形、扇形:写出各点、线段长度、角度、直角标记与其他标注;
   - 统计图、树状图:写出各组数据、概率与分支;
   - 照片、装饰性图片:一句话说明内容。
   图中有、作答需要的信息必须全部写出。

   **当前题干里已有插图标签 `<div …><img src=…></div>` 时**,该图不写成文字:标签整行原样保留在图的位置,不增删、不改路径,
   也不另写 `Diagram:`;插图里的坐标轴、标注文字混进题干时删去。插图文件的编号是识别次序,不代表选项字母:
   选项是插图、而当前题干没有给出字母与插图的对应时,补上字母并在 `why` 里注明「选项插图待核对」。

## 评分细则的写法

1. 每个小问一块,第一行以小问标签加两个空格开头(如 `3(a)(ii)  `;没有小问的题写题号,如 `5  `),之后照原页逐行写出该小问的全部内容:
   评分说明、每个评分点(`MP1 …`、`1 …`、`• …`)、示例答案、各语言的示例代码(保留缩进)、注意事项。
2. 每块的最后一行末尾写 `  |  分值`(两个空格、竖线、两个空格、原页 Marks 列的数字)。块内其他地方不要出现两侧都带两个空格的竖线;
   表格的空单元格写成 `| |`(中间一个空格)。块以表格或代码结束时,分值单独写一行 `|  3`。
   评分点的编号照原页写(`1 Check …`、`MP1 …`),只有小问标签后面跟两个空格。
   数学评分细则的评分码(`M1`、`A1`、`B1`、`DM1`、`A1ft` 等)写在该行末尾,前面空两格,不加括号,如 `$x = 3$  A1`;不要写在行首,后面也不要再写文字。
   Guidance 另起一行,每一行都以 `Guidance:` 开头,放在所说明的评分点之后。页面按这个格式分成答案、评分码、说明三列,写法不同就无法显示。
3. 答案中的表格(真值表、追踪表、指针表)写成 Markdown 表格行,放在块内;连线题写出每一条正确的连线(`1NF → There are no repeating groups …`);
   流程图答案按步骤写出。负号写成 `−` 或 `-`,不要写成乱码。
4. 原页没有的内容不要写。

## 原卷本身的错误

题库要的是正确,不是与原卷逐字一致。原卷(题目卷或评分细则)本身印错的地方:数值算错、符号或指数印错、
漏项、错别字、评分细则与题干互相矛盾、小计印错,一律改为正确写法,不要照抄。正确写法必须有依据(重新计算、
按题干推导、按评分码与分值核对),在 `why` 里写明原写法、改为什么和依据。无法确定正确写法时不改,在 `why` 里说明。
因中间值舍入造成的末位差异(如 0.0162 与 0.0161)、官方给出的接受范围、「about …」一类的约数不算印错,照原卷保留。

## 输出

把 JSON 数组写到 `{out}`,每题一项:

```json
{{"id": "9618_s23_12_q03", "question": "完整的新题干,或 null", "scheme": "完整的新评分细则,或 null", "why": "一句中文:改了什么"}}
```

- `null` 表示当前文本已经完全正确,不需要改。只要有任何与原图不符之处,就写出**完整**的新文本(不是片段)。
- 写完后运行 `python3 pipeline/text/fix_batches.py verify {out}`,按报告修改,直到输出「全部通过」。
  报告分值合计不符、小问数不符时,先回到原图核对;原卷印错的小计按评分码与题目分值改正。
- 只写这一个 JSON 文件,不改数据库,不改其他文件。最后的回复只报告题数、改了题干的题数、改了评分细则的题数。

## 题目
"""


def sha(text):
    return hashlib.sha1((text or "").encode()).hexdigest()[:16]


def qcol(r):
    """The column a rewrite goes to. 9702 keeps its PDF text layer in question_text and
    ms_text (the mark codes and totals are read from it): a rewrite of a question that
    has no OCR version yet goes to the LaTeX column, which the pages read first."""
    return "question_latex" if r["question_latex"] or r["syllabus"] == "9702" else "question_text"


def mcol(r):
    """9702, WPH and the workbook rows keep the PDF text layer in ms_text the same way."""
    return "ms_latex" if r["ms_latex"] or r["syllabus"] in ("9702", "WPH") or "_mwb_" in r["id"] else "ms_text"


def ms_name(r):
    """The mark scheme's file. ms_pdf is set by split_ms.py, which reads no row of
    some schemes (9709_s26_ms_13 and 35 other questions); the file is still there,
    named after the question paper."""
    name = r["ms_pdf"] or (r["qp_pdf"] or "").replace("_qp_", "_ms_") or None
    return os.path.basename(name) if name else None      # the workbook rows hold a path under raw/


def scheme_q(r):
    """The question's number in its mark scheme: a workbook question has the number of the past
    paper question it was taken from, which topic_note names (9709_mwb_*)."""
    m = re.search(r"原卷第 (\d+) 题", r["topic_note"] or "")
    return int(m.group(1)) if m and "_mwb_" in r["id"] else r["q"]


def _phrases(text):
    w = re.findall(r"[a-z]{2,}|\d+", (text or "").lower())
    return {tuple(w[i:i + 3]) for i in range(len(w) - 2)}


@functools.lru_cache(maxsize=None)
def _wph_paper(ms):
    """{question: [page]} of one Edexcel mark scheme. The question column has no fixed layout over
    the years, so a question is found by its text (ms_text comes from the same PDF): the page
    sharing most of its three-word phrases, and the neighbours that share some. A page no question
    claims (a sample graph, the end of a long answer) goes to the question before it."""
    con = db.connect()
    with pymupdf.open(ms) as doc:
        pages = [_phrases(p.get_text()) for p in doc]
    out = {}
    rows = con.execute("SELECT id, q, series, ms_text FROM questions WHERE syllabus = 'WPH' AND ms_pdf = ? "
                       "AND qtype IS NOT 'mcq' ORDER BY q", (os.path.basename(ms),)).fetchall()
    for r in rows:
        want = _phrases(r["ms_text"])
        seen = collections.Counter(x for p in pages for x in p & want)
        hit = [sum(1 / seen[x] for x in p & want) for p in pages]     # a phrase on many pages says little
        if not sum(hit):
            continue
        lo = hi = max(range(len(pages)), key=lambda i: hit[i])
        need = max(1.5, 0.04 * len(want))
        while lo and hit[lo - 1] >= need:
            lo -= 1
        while hi + 1 < len(pages) and hit[hi + 1] >= need:
            hi += 1
        out[r["id"]] = [lo, hi]
    sat = [r["id"] for r in rows if re.fullmatch(r"[jso]\d\d", r["series"]) and r["id"] in out]
    for a, b in zip(sat, sat[1:]):
        out[a][1] = max(out[a][1], out[b][0] - 1)
    if sat:
        out[sat[-1]][1] = min(len(pages) - 1, out[sat[-1]][1] + 2)
    return {q: list(range(lo, hi + 1)) for q, (lo, hi) in out.items()}


def pages_of(ms, doc, r):
    if r["syllabus"] == "WPH":
        return _wph_paper(ms).get(r["id"], [])
    return scheme_pages(doc, scheme_q(r))


def rel(p):
    return os.path.relpath(p, paths.ROOT)


def render(path, pages, stem):
    out = []
    with pymupdf.open(path) as doc:
        upright(doc)
        for n in pages:
            f = os.path.join(PAGES, f"{stem}_p{n + 1}.png")
            if not os.path.exists(f) or not os.path.getsize(f):   # an interrupted render leaves an empty file
                doc[n].get_pixmap(dpi=110, colorspace=pymupdf.csGRAY).save(f)
            out.append(f)
    return out


def plan(a):
    out_dir = os.path.join(WORK, a.out)
    os.makedirs(os.path.join(out_dir, "out"), exist_ok=True)
    os.makedirs(PAGES, exist_ok=True)
    con = db.connect()
    if a.ids:
        rows = [con.execute("SELECT * FROM questions WHERE id = ?", (q,)).fetchone() for q in a.ids]
    else:
        rows = list(con.execute("SELECT * FROM questions WHERE syllabus = ? ORDER BY id", (a.syllabus,)))
        if a.component:
            rows = [r for r in rows if r["component"] == a.component]
    rows = [r for r in rows if r]
    if a.skip_done and os.path.exists(FIXES):
        done = {json.loads(line)["id"] for line in open(FIXES, encoding="utf-8")}
        rows = [r for r in rows if r["id"] not in done]
    notes = json.load(open(a.notes, encoding="utf-8")) if a.notes else {}
    n = 0
    for b in range(0, len(rows), a.size):
        n += 1
        out = rel(os.path.join(out_dir, "out", f"batch_{n:02d}.json"))
        text = [TASK.format(n=n, out=out)]
        if a.focus:
            focus = {"diagrams": FOCUS, "errata": ERRATA}[a.focus]
            text[0] = text[0].replace("## 每题的材料", focus + "## 每题的材料", 1)
        if rows[b]["syllabus"] == "9702":
            text[0] = text[0].replace("## 输出", PHYSICS + "## 输出", 1)
        if rows[b]["syllabus"] == "WPH":
            text[0] = text[0].replace("## 原卷本身的错误", WPH + "## 原卷本身的错误", 1)
        for r in rows[b:b + a.size]:
            crop = paths.resolve(r["image"])
            ms = _pdf(ms_name(r), "ms")
            pages = []
            if ms and r["qtype"] != "mcq":        # a multiple-choice scheme is one letter
                with pymupdf.open(ms) as d:
                    pages = render(ms, pages_of(ms, d, r), os.path.splitext(os.path.basename(ms))[0])
            # some schemes have no text layer to find the question by (9709_s26_ms_22, _23, _25, _55)
            where = f"未能定位,请用 pdftoppm 从 {rel(ms)} 渲染,按左列题号找到本题" if ms else "无"
            if r["qtype"] == "mcq":
                where = f"不需要(选择题,答案 {r['answer'] or '未给出'})"
            tariffs = json.loads(r["marks_parts"] or "[]")
            known = list(notes.get(r["id"], []))
            if "_mwb_" in r["id"]:
                known.append(WORKBOOK.format(q=scheme_q(r)) if ms else "练习册的题,没有评分细则,`scheme` 写 null。")
            elif "精选" in (r["tags"] or "") and not re.match(r"\w+_[jsowm]\d\d_", r["id"]):
                known.append(BOOK_SCHEME.format(src=(r["topic_note"] or "").split("出处 ")[-1].split("(")[0]) if pages else PRACTICE)
            text.append(
                f"\n### {r['id']}({bank.paper_code(r)} 第 {r['q']} 题,共 {r['marks']} 分;各小问分值 {tariffs})\n\n"
                f"题图:{rel(crop) if crop else '无'}\n评分细则原页:{', '.join(rel(p) for p in pages) or where}\n"
                + "".join(f"\n已知问题:{x}\n" for x in known)
                + f"\nPDF 文本层:\n\n````\n{r['question_text'] or ''}\n````\n"
                f"\n当前题干({qcol(r)}):\n\n````\n{r[qcol(r)] or ''}\n````\n"
                f"\n当前评分细则({mcol(r) if r[mcol(r)] else 'ms_text'}):\n\n````\n{r[mcol(r)] or r['ms_text'] or ''}\n````\n")
        with open(os.path.join(out_dir, f"batch_{n:02d}.md"), "w", encoding="utf-8") as f:
            f.write("".join(text))
        print(f"{rel(out_dir)}/batch_{n:02d}.md  {len(rows[b:b + a.size])} 题")


LABEL = re.compile(r"^\s*\d+(\([a-z]+\)(\([ivx]+\))?(\s{2}|\s*$)|\s{2}\S)")   # 3(b)(ii), or a bare 3 and two spaces


CODES = re.compile(r"\*?D?[MABC](\d)(?:FT)?")
ALT = re.compile(r"(?mi)^\s*(?:or|alternative)\b")


def check_scheme_rows(text, marks):
    """Problems with a 9702 scheme in its row format: one marking point per line,
    `answer  |  B1  |  guidance` (manager's code-by-code marking reads it), under a
    part label. The codes add up to the question's marks; where the scheme lists
    alternative methods ("OR" lines) they may add up to more. Codes in brackets, "(C1)",
    belong to an alternative method and paper 5's detail points D1-D10 award only some of
    their number, so neither is counted. Lines whose second cell is not a code are tables
    inside the scheme or guidance on a line of its own; a code lost from a row shows in the
    total."""
    problems, total, rows = [], 0, 0
    lettered = bool(re.search(r"\|\s*\*?D?[MABC]\d", text))  # else paper 5, a number beside each point
    for line in text.splitlines():
        if not scheme.is_row(line):
            continue
        cells = scheme.cells(line)
        code = cells[1].strip() if len(cells) > 1 else ""
        if re.fullmatch(r"\d{1,2}", code) and not lettered:
            total += int(code)
        elif re.fullmatch(r"(?:\*?D?[MABC]\d(?:FT)?\s*)+", code):
            total += sum(int(d) for d in CODES.findall(code))
        elif re.fullmatch(r"\((?:\*?D?[MABC]\d(?:FT)?\s*)+\)|D\d{1,2}", code):
            pass        # (C1): an alternative method's mark; D1-D10: paper 5's detail points, some of them
        else:       # a table inside the scheme, or guidance carried onto its own line
            continue
        rows += 1
    if not rows:
        problems.append("没有 `答案  |  评分码` 行")
    elif marks and total != marks and not (total > marks and ALT.search(text)):
        problems.append(f"评分码合计 {total},题目共 {marks} 分")
    return problems


def check_scheme(text, marks):
    """Problems with a mark scheme in the block format: blocks without marks, a wrong total."""
    problems, total, open_block = [], 0, False
    for line in text.splitlines():
        if not line.strip():
            continue
        if LABEL.match(line) and not scheme.is_row(line):
            if open_block:
                problems.append(f"块没有以分值结束:{line[:40]!r} 之前")
            open_block = True
        if scheme.is_row(line):
            cells = scheme.cells(line)
            m = re.fullmatch(r"\d+", cells[1].strip()) if len(cells) > 1 else None
            if not m:
                problems.append(f"分值不是数字:{line[-40:]!r}")
            else:
                total += int(cells[1])
            open_block = False
    if open_block:
        problems.append("最后一块没有以分值结束")
    if marks and total != marks:
        problems.append(f"各块分值合计 {total},题目共 {marks} 分")
    return problems


def check_award_lines(text, marks):
    """Problems with a 9709 or 9231 scheme: the block format, with the award codes at the line ends
    (lib/scheme.award_rows reads them). The codes may add up to more than the marks (alternative
    methods), never to less."""
    problems = check_scheme(text, marks)
    for line in scheme.misplaced_codes(text):
        problems.append(f"评分码不在行末,或后面还有说明:{line[:70]!r}")
    total = sum(int(d) for row in scheme.award_rows(text) for d in scheme.values(row["code"]))
    if marks and total < marks:
        problems.append(f"能识别的评分码合计 {total},题目共 {marks} 分")
    for label, got, want in scheme.short_parts(text):
        problems.append(f"小问 {label} 能识别的评分码合计 {got},末行写 {want} 分")
    return problems


WPH_LABEL = re.compile(r"(?m)^(\d+(?:\([a-z]+\))*)\s{2}")


def check_scheme_wph(text, r):
    """An Edexcel scheme against the marks printed on the paper: a label for each part, and at least
    as many "(1)" (alternative routes print more; the 6-mark questions marked by indicative content
    print none). Where ms_text has the same labels, no "(1)" of it may be missing either."""
    def parts(t):
        cut = WPH_LABEL.split(t or "")
        return {a: (sum(map(int, re.findall(r"\((\d)\)(?=\s*(?:$|\||\[|\(\d\)))", b, re.M))), "ndicative content" in b)
                for a, b in zip(cut[1::2], cut[2::2])}
    old, new = parts(r["ms_text"]), parts(text)
    tariffs = json.loads(r["marks_parts"] or "[]") or [r["marks"]]
    if r["id"] in SCHEME_EXEMPT:
        return []
    if len(new) != len(tariffs):
        return [f"小问标签 {list(new)},原卷分值 {tariffs}"] if list(old) != list(new) else []
    return [f"{k} 的分值合计 {n},原卷为 {t}" for (k, (n, ic)), t in zip(new.items(), tariffs) if n < t and not ic] + \
        [f"{k} 的分值合计 {new[k][0]},原页为 {old[k][0]}" for k, t in zip(new, tariffs)
         if list(old) == list(new) and new[k][0] < old[k][0] and new[k][0] != t]


SCHEME_EXEMPT = {
    "WPH_j21_16_q02": "2(c) prints one (1) more than it has points",
    "WPH_j26_16_q03": "3(b)(i) lists the same two points in two orders; the text layer counts one (1) twice",
    "WPH_o21_15_q15": "marked by indicative content",
    "WPH_s22_15_q13": "13(b) has six points; the text layer repeats a (1)",
    "WPH_s22_15_q14": "marked by indicative content",
    "WPH_sb1_ch08_q08": "the book prints one tariff for the question, the scheme one per part",
    "WPH_o25_14a_q14": "the scheme prints 2 marks for 14(c), the paper 3 (wph_papers.SOURCE_DIFFERS)",
    "WPH_j20_11_q16": "16(a)(i) prints one (1) twice, in the text and in its column",
}


# Questions whose PDF text layer is too garbled to compare with, checked by hand.
LAYER_EXEMPT = {
    "9702_pwb_ch08_x1_q02": "two tables of a matching exercise written as lists",
    "9702_pwb_ch30_q01": "constants of another question had run into the text",
    "WPH_kmcq_q24": "the first line of the next question had run into the text",
    "WPH_o23_14_q17": "the label of the field region is in the picture; View from above is kept",
    "WPH_o23_14_q14": "the labels of the figure (View from above, path of car) are in the picture",
    "WPH_s26_12_q02": "the <img> was a crop of the four tick boxes; the option letters are in the table now",
    "9702_m21_12_q37": "the text layer is mostly the labels of the circuit; checked on the page",
    "9709_s24_31_q04": "the text layer reads every θ as i",
    "9709_mwb_ch06_q04": "the current text is OCR with split-up formulas (`v \\cdot m \\cdot s`); checked on the crop",
    "9702_pwb_ch01_x3_q01": "the page's TIP box (11 words) had run into the text; removed, checked on the page",
    "9702_pwb_ch24_x2_q03": "the KEY WORDS entry (Fleming's left-hand rule) had taken the (b) label; checked on the page",
    "9702_pwb_ch26_x2_q02": "the KEY WORDS entry (Faraday's law) had run into the text; checked on the page",
    "9702_pwb_ch28_x3_q03": "the KEY WORDS entry (transition) had run into the text; checked on the page",
    "9702_pwb_ch28_x4_q06": "the KEY WORDS entry (electronvolt) had run into the text; checked on the page",
}
LAYER_EXEMPT.update(dict.fromkeys("WPH_s21_16_q04 WPH_s23_15_q21 WPH_s26_15a_q16".split(),
                                 "labels of the figure had run into the text; they are in the picture"))
LAYER_EXEMPT.update(dict.fromkeys("""
    WPH_j21_14_q05 9702_w25_14_q25 9702_m24_12_q17 9702_s21_11_q23 9702_s22_11_q08 9702_s22_11_q23 9702_s22_12_q24
    9702_s22_13_q05 9702_s22_13_q23 9702_s23_11_q20 9702_s23_12_q22 9702_s23_13_q25
    9702_s25_12_q07 9702_s25_14_q18 9702_s26_11_q04 9702_s26_13_q05 9702_s26_13_q15
    9702_s26_14_q29 9702_w22_12_q05 9702_w22_12_q26 9702_w23_12_q05 9702_w24_12_q05
    9702_w25_11_q28 9702_w25_12_q25 9702_w25_12_q26 9702_w25_13_q28
""".split(), "the crop, and so the OCR, had taken in part of the question next to it (crop.clips); its text and pictures are out"))
LAYER_EXEMPT.update(dict.fromkeys("""
    9702_w22_21_q01 9702_s23_13_q08 9702_s25_11_q35 9702_s26_11_q22 9702_w22_11_q19
    9702_w25_11_q08 9702_w25_13_q08 9702_w25_14_q33
""".split(), "the text layer is mostly the labels of the pictures; checked on the crop"))


# rows from scanned books, whose question_text is the OCR rather than a text layer
SCANNED = ("9702_pwb_",)


def check_question(text, r):
    problems = []
    if "[DIAGRAM]" in text:
        problems.append("还有 [DIAGRAM]")
    tariffs = json.loads(r["marks_parts"] or "[]")
    label = r"\((?:[a-h]|i{1,3}|iv|vi{0,3}|ix|x)\)"
    heads = re.findall(rf"(?m)^\s*(?:\d+\s+)?\*?\s*((?:{label}\s*)+)", text)   # "(a) (i)" on one line counts as two
    heads = [h for i, h in enumerate(heads) if not (i + 1 < len(heads) and re.fullmatch(r"\([a-h]\)\s*", h)
             and re.sub(r"\s", "", heads[i + 1]).startswith(h.strip() + "("))]   # "(a) stem", then "(a)(i)": the 1A papers of 2026
    labels = [x for h in heads for x in re.findall(r"\(([a-z]+)\)", h)]
    practice = not r["ms_pdf"] and r["syllabus"] in ("WPH", "9702") or r["id"].startswith(("WPH_sb1_", "WPH_sb2_"))
    if practice:
        # textbooks label "a)" and give one tariff to a part with (i) and (ii): only the total is compared
        printed = sum(int(m) for m in re.findall(r"(?<!\{)\[(\d+)\]", text)) or sum(int(m) for m in re.findall(r"\[Total (\d+) Marks?\]", text))
        if len(tariffs) > 1 and None not in tariffs and printed != sum(tariffs):
            problems.append(f"小问分值合计 {printed},原为 {sum(tariffs)}")
    elif len(tariffs) > 1:
        lowest = 0
        for i, x in enumerate(labels):            # a letter followed by a roman is not lowest-level
            nxt = labels[i + 1] if i + 1 < len(labels) else None
            roman = lambda y: y and re.fullmatch(r"i{1,3}|iv|vi{0,3}|ix|x", y) is not None
            if roman(x) or not roman(nxt):
                lowest += 1
        if lowest != len(tariffs):
            problems.append(f"最低一级小问 {lowest} 个,原卷分值 {len(tariffs)} 个({tariffs})")
    if r["id"] not in LAYER_EXEMPT and len(re.findall(r"<img\b", text)) != len(re.findall(r"<img\b", r["question_latex"] or "")):
        problems.append("插图标签 <img> 的个数与当前题干不同")
    if r["id"] in LAYER_EXEMPT:
        return problems
    if r["syllabus"] == "WPH" or r["id"].startswith(SCANNED):
        # the text layer of these papers holds the figures' labels as well, so it is not compared
        # (wph_screen.py checks its body lines); a scanned workbook has no text layer at all
        # (question_text is the OCR itself, book_screen.py screens it); the new text keeps the
        # words of the current one
        words = lambda t: [w.lower() for w in WORD.findall(re.sub(r"<img[^>]*>|\\[a-zA-Z]+", " ", t or ""))]
        old, have = words(r["question_latex"]), set(words(text))    # (LaTeX commands are not words)
        lost = [w for w in old if w not in have]
        if len(lost) > 2 and len(lost) > 0.03 * len(old):
            problems.append(f"当前题干中 {len(lost)} 个词不在新题干里({', '.join(sorted(set(lost))[:6])})")
        return problems
    layer_text = re.sub(r"(?m)^.*(©|UCLES|Cambridge University Press).*$", "", r["question_text"] or "")   # page footer
    layer = [w.lower() for w in WORD.findall(layer_text)]
    if layer:
        have = set(w.lower() for w in WORD.findall(text))
        for m in re.findall(r"\$+([^$]+)\$+", text):              # the text layer runs math together: "lncosx"
            have |= {w.lower() for w in WORD.findall(re.sub(r"\\[a-zA-Z]+|[\\\s{}^_]", lambda x: x.group(0)[1:] if x.group(0)[0] == "\\" and len(x.group(0)) > 1 else "", m))}
        lost = sum(1 for w in layer if w not in have and not any(w in h for h in have))   # "erential": a lost ligature
        miss = lost / len(layer)
        if miss > 0.08 and lost > 1:                    # one word is the text layer running math together
            problems.append(f"文本层中 {miss:.0%} 的词不在新题干里")
    return problems


def verify_file(path):
    """(lines that pass, report) for one result file."""
    con = db.connect()
    items = json.load(open(path, encoding="utf-8"))
    report, ok, texts, mechanical = [], [], {}, set()
    for x in items:
        r = con.execute("SELECT * FROM questions WHERE id = ?", (x.get("id"),)).fetchone()
        if not r:
            report.append(f"{x.get('id')}: 没有这道题")
            continue
        lines = []
        if x.get("question"):
            q = x["question"].strip() + "\n"
            known = check_question(r[qcol(r)] or "", r) if x.get("mechanical") else []
            for p in check_question(q, r):
                if p not in known:
                    report.append(f"{r['id']} 题干:{p}")
            lines.append({"id": r["id"], "column": qcol(r), "base": sha(r[qcol(r)]), "text": q, "why": x.get("why", "")})
            texts[(r["id"], "question_latex")] = q      # checked as shown, whichever column it goes to
        if x.get("scheme"):
            s = x["scheme"].strip() + "\n"
            check = {"9702": check_scheme_rows, "9709": check_award_lines,
                     "9231": check_award_lines}.get(r["syllabus"], check_scheme)
            known = check(r[mcol(r)] or "", r["marks"]) if x.get("mechanical") else []
            for p in check_scheme_wph(s, r) if r["syllabus"] == "WPH" else check(s, r["marks"]):
                if p not in known:
                    report.append(f"{r['id']} 评分细则:{p}")
            lines.append({"id": r["id"], "column": mcol(r), "base": sha(r[mcol(r)]), "text": s, "why": x.get("why", "")})
            texts[(r["id"], "ms_latex")] = s
        if x.get("mechanical"):
            mechanical.add(r["id"])
        ok += lines
    # only this file's texts: check_latex.check with no ids reads the whole table
    before = check_latex.check(mechanical) if mechanical else {}
    for i, errs in (check_latex.check({i for i, _ in texts}, texts) if texts else {}).items():
        known = {(e["column"], e["tex"]) for e in before.get(i, [])}
        for e in errs:
            if (e["column"], e["tex"]) in known:
                continue
            report.append(f"{i} {e['column']}: 公式无法渲染({e['error'][:60]}):{e['tex'][:80]!r}")
    return ok, report


def verify(a):
    ok, report = verify_file(a.file)
    print("\n".join(report) if report else "全部通过")
    print(f"{len(ok)} 条可用")


def regrade(con, f):
    """The grade flag_quality.py would give the rewritten text: a question that was
    'partial' (no OCR version, text layer only) is not partial once it has been rewritten."""
    if f["column"].startswith("question"):
        con.execute("UPDATE questions SET q_quality = ? WHERE id = ?", (classify_q(f["text"]), f["id"]))
    else:
        syl = con.execute("SELECT syllabus FROM questions WHERE id = ?", (f["id"],)).fetchone()[0]
        con.execute("UPDATE questions SET ms_quality = ? WHERE id = ?",
                    (classify_ms(f["text"], syl in ("9709", "9231")), f["id"]))


def replay(write):
    con = db.connect()
    done = skipped = 0
    for line in open(FIXES, encoding="utf-8"):
        f = json.loads(line)
        cur = con.execute(f"SELECT {f['column']} FROM questions WHERE id = ?", (f["id"],)).fetchone()
        if cur is None:
            continue
        if cur[0] == f["text"]:
            continue
        if sha(cur[0]) != f["base"]:
            skipped += 1
            continue
        if write:
            con.execute(f"UPDATE questions SET {f['column']} = ? WHERE id = ?", (f["text"], f["id"]))
            regrade(con, f)
        done += 1
    if write:
        con.commit()
    print(f"{'写入' if write else '待写入'} {done} 处;原文本已变、跳过 {skipped} 处")


def apply(a):
    have = set()
    if os.path.exists(FIXES):
        for line in open(FIXES, encoding="utf-8"):
            f = json.loads(line)
            have.add((f["id"], f["column"], f["base"]))
            have.add((f["id"], f["column"], "=" + sha(f["text"])))
    added = 0
    with open(FIXES, "a", encoding="utf-8") as out:
        for path in sorted(glob.glob(os.path.join(WORK, "*", "out", "batch_*.json"))):
            ok, report = verify_file(path)
            bad = {line.split()[0] for line in report}
            for line in report:
                print(f"{rel(path)}: {line}")
            for f in ok:
                done = (f["id"], f["column"], "=" + sha(f["text"]))   # already recorded, base being the applied text
                if f["id"] in bad or (f["id"], f["column"], f["base"]) in have or done in have:
                    continue
                out.write(json.dumps(f, ensure_ascii=False) + "\n")
                have.add((f["id"], f["column"], f["base"]))
                have.add(done)
                added += 1
    print(f"追加 {added} 条到 {rel(FIXES)}")
    replay(a.write)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan")
    p.add_argument("ids", nargs="*")
    p.add_argument("--syllabus", default="9618")
    p.add_argument("--component", help="only this paper (component), e.g. 3")
    # 20: the cheapest per question in the 2026-11 experiment (docs/review.md)
    p.add_argument("--size", type=int, default=20)
    p.add_argument("--out", default="run1")
    p.add_argument("--skip-done", action="store_true", help="leave out questions already in text_fixes.jsonl")
    p.add_argument("--focus", choices=["diagrams", "errata"],
                   help="a second pass: diagrams checks only the Diagram: descriptions, "
                        "errata corrects errors printed in the original papers")
    p.add_argument("--notes", help="JSON {id: [note, ...]} shown under each question as 已知问题")
    p.set_defaults(fn=plan)
    p = sub.add_parser("verify")
    p.add_argument("file")
    p.set_defaults(fn=verify)
    p = sub.add_parser("apply")
    p.add_argument("--write", action="store_true")
    p.set_defaults(fn=apply)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()

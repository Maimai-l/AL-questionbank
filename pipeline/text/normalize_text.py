#!/usr/bin/env python3
"""Mechanical clean-ups of the reviewed text, written as a fix_batches result file so
that `fix_batches.py apply` checks and records them like any other correction.

    python3 pipeline/text/normalize_text.py      # writes raw/text_fix/normalize/out/batch_01.json

dollar   A literal dollar sign outside a formula is written \\$ by the review rules,
         but KaTeX auto-render does not skip an escaped delimiter: it opens a formula
         at that $ and the rest of the line renders wrongly. Outside a formula \\$
         becomes $\\$$, a formula holding only the sign; inside a formula it stays.
codes    Part of 9231 paper 2 was written before the block rules, with the marks in
         square brackets on the line after the answer: "[M1 A1] guidance". The codes
         move to the end of the answer line and the rest becomes a Guidance line, as
         everywhere else. Codes in round brackets are left alone: the original pages
         print them so for alternative methods.
bare     OCR leaves some LaTeX outside a formula ("340 m s^{-1}", "= 2.8 \\Omega"), which
         the pages show as typed. Each command, superscript and subscript is wrapped in
         $...$ on its own; the words, numbers and row bars around it do not change. A line
         whose $ signs do not pair up is reported and left for a correction by hand.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from lib import db  # noqa: E402
from pipeline.text.fix_batches import WORK, mcol, qcol  # noqa: E402

TOKEN = re.compile(r"\\\$|\$\$|\$")
CODE = r"\*?(?:DM|SC\s?B|M|A|B)\d\*?(?:\s?FT)?"
BRACKET = re.compile(rf"^\[((?:{CODE})(?:\s+{CODE})*)\]\s*(.*)$")


def fix_dollars(text):
    """\\$ outside a formula becomes $\\$$; formulas are tracked by unescaped $ and $$."""
    out, pos, open_, join = [], 0, None, False
    for m in TOKEN.finditer(text):
        out.append(text[pos:m.start()])
        t = m.group()
        if join:                                  # the formula opened by "$\$" already holds this one
            join, pos = False, m.end()
            open_ = "$"
            continue
        if t == "\\$":
            # "\$$x$" would become "$\$$$x$", which auto-render reads as $$ display
            # math; the sign and the formula after it become one formula, "$\$x$"
            join = not open_ and text[m.end():m.end() + 1] == "$" and text[m.end():m.end() + 2] != "$$"
            out.append(t if open_ else "$\\$" if join else "$\\$$")
        else:
            if open_ is None:
                open_ = t
            elif open_ == t:
                open_ = None
            out.append(t)
        pos = m.end()
    out.append(text[pos:])
    return "".join(out)


def fix_codes(text):
    """Move "[M1 A1] guidance" lines onto the answer line above."""
    lines = text.split("\n")
    out = []
    for line in lines:
        m = BRACKET.match(line.strip())
        if not m or not out:
            out.append(line)
            continue
        codes, rest = m.group(1), m.group(2).strip()
        total = ""
        t = re.fullmatch(r"\|\s*(\d+)", rest)
        if t:                                     # "[B1]  |  4": the part ends here
            total, rest = t.group(1), ""
        if rest == "AG":
            codes, rest = codes + " AG", ""
        out[-1] = out[-1].rstrip() + "  " + codes
        if rest:
            out.append("Guidance: " + rest)
        if total:
            out.append("  |  " + total)
    return "\n".join(out)


# text that is not to be touched: formulas, code, image tags
KEEP = re.compile(r"\$\$.*?\$\$|\$(?:\\.|[^$\\])*\$|\\\(.*?\\\)|```.*?```|`[^`\n]*`|<img[^>]*>", re.S)
GROUP = r"\{(?:[^{}\n]|\{(?:[^{}\n]|\{[^{}\n]*\})*\})*\}"        # {...}, braces nested up to three deep
SCRIPT = rf"(?:[\^_]{GROUP}|(?<=[A-Za-z0-9)])\^[A-Za-z0-9](?![A-Za-z0-9_]))"
ONE = r"(?:_[A-Za-z0-9](?![A-Za-z0-9_]))"          # E_K; not "waves_9.jpg", so only after a letter on its own
COMMAND = rf"\\(?!n[A-Z])(?:[a-zA-Z]{{2,}})(?:{GROUP})*{SCRIPT}*"
# x_{1}, 10^{3}, s^{-1}: a letter standing alone goes into the formula with its script, a unit's
# last letter ("ms^{-1}") or a digit stays outside
BARE = re.compile(rf"{COMMAND}|(?<![A-Za-z\\])[A-Za-z](?:{SCRIPT}|{ONE})+|{SCRIPT}+")
POWER = re.compile(r"(?<=\d)\^([-–−]?)(\d+)(?![\d}])")               # 10^-5, 10^–7, 10^12
UNCLOSED = re.compile(r"\^\{(-?\d)\)(\??)\}?")                    # "ms^{-1)?": the OCR read } as )


def fix_bare(text):
    """Wrap LaTeX that stands outside a formula. (new text, lines whose $ do not pair up)"""
    text = UNCLOSED.sub(r"^{\1}\2", text)
    out, pos, odd = [], 0, []

    def plain(t):
        t = POWER.sub(lambda m: "^{" + ("-" if m[1] else "") + m[2] + "}", t)
        for line in t.split("\n"):
            if re.search(r"(?<!\\)\$", line):
                odd.append(line)
        return t if "$" in t else BARE.sub(lambda m: f"${m.group()}$", t).replace("$$", "")
    for m in KEEP.finditer(text):
        out += [plain(text[pos:m.start()]), m.group()]
        pos = m.end()
    out.append(plain(text[pos:]))
    if odd:                     # one unpaired $ turns every later formula on its line inside out
        return text, odd
    new = ""
    for piece in out:           # "$c$" + "$^{2}$" would read as a $$ delimiter: one formula, "$c^{2}$"
        if new.endswith("$") and piece.startswith("$"):
            display = new.endswith("$$") and not new.endswith("\\$$") or piece.startswith("$$")
            new = f"{new} {piece}" if display else new[:-1] + piece[1:]
        else:
            new += piece
    return new, []


def main():
    con = db.connect()
    items, by_hand = [], []
    for r in con.execute("SELECT * FROM questions ORDER BY id"):
        q, s = r[qcol(r)] or "", r[mcol(r)] or ""
        if r["syllabus"] != "9618":             # its underscores and carets are code
            if not r["ms_latex"]:               # the PDF's text layer (WPH), written by wph_papers.py
                s = ""
            (nq, odd), (ns, odd_s) = fix_bare(q), fix_bare(s)
            by_hand += [(r["id"], x) for x in odd + odd_s]
            if (nq, ns) != (q, s):
                items.append({"id": r["id"], "question": nq if nq != q else None,
                              "scheme": ns if ns != s else None, "mechanical": True,
                              "why": "公式外的 LaTeX 命令与上下标放进 $...$,文字不变"})
        if r["syllabus"] not in ("9618", "9709", "9231"):
            continue
        nq = fix_dollars(q)
        ns = fix_codes(fix_dollars(s)) if r["syllabus"] == "9231" else fix_dollars(s)
        why = []
        if nq != q or fix_dollars(s) != s:
            why.append("文本中的美元符号改写成 $\\$$,避免 KaTeX 把 \\$ 当作公式起点")
        if ns != fix_dollars(s):
            why.append("方括号评分码移到答案行末,说明另起 Guidance 行")
        if why:
            items.append({"id": r["id"], "question": nq if nq != q else None,
                          "scheme": ns if ns != s else None, "why": ";".join(why)})
    out = os.path.join(WORK, "normalize", "out")
    os.makedirs(out, exist_ok=True)
    path = os.path.join(out, "batch_01.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, indent=1)
    print(f"{len(items)} 题 -> {os.path.relpath(path)}")
    for i, line in by_hand:
        print(f"$ 不配对,未改:{i}  {line[:150]}")


if __name__ == "__main__":
    main()

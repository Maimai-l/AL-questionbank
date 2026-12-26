"""Rows of the CAIE mark schemes as stored in ms_latex and ms_text.

parse_ms_ocr.py writes each row as `answer  |  marks  |  guidance`: the cells are
joined by a bar with two spaces on each side. Maths uses bare bars too (|x|,
\\left|, P(A|B)), never padded like that, so only the padded bar separates cells.
A line without one continues the row above. A line break inside a cell is <br>.
"""
import re

SEP = re.compile(r"(?:^|\s{2})\|(?=\s{2}|\s*$)")


def cells(line):
    """The cells of one row, stripped; a line that is not a row is one cell."""
    return [c.strip() for c in SEP.split(line)]


def is_row(line):
    return bool(SEP.search(line))


# ---------------------------------------------------------------- maths schemes
#
# The reviewed maths schemes (9709, 9231; rules in pipeline/text/fix_batches.py) are written
# line by line instead: the award codes close the line they belong to, notes follow on lines
# opening with `Guidance:`, and the last line of a part ends in `  |  total`:
#
#     5(a)  $\frac{dx}{x} = \ldots$  M1
#     Guidance: Separate variables.
#     $x = 5(t+1)^4e^{-t}$  A1  |  4

_CODE = (r"\(?(?:\*{1,2}|SC ?|dep ?|(?:FT|ft) ?)?(?:D+M|DB|DA|dM|dB|M|A|B)[1-9](?:, ?\d)*[*†]?"
         r"(?:(?: ?(?:FT|ft|f)| ?dep(?:\*M1)?|\*)(?![A-Za-z]))?\)?")
_SEP = r"(?:\s*[,+]\s*|\s+)?"
_CODES = rf"{_CODE}(?:{_SEP}{_CODE})*"
_TOTAL = re.compile(r"(?:(?:^|\s+)\|\s*|^\s*)(\d+)\s*$")
_END = re.compile(rf"^(?P<a>.*?)(?:^|\s\s+)(?P<c>{_CODES})\s*$")
_LABEL = re.compile(r"^\s*(\d+(?:\([a-z]+\))?(?:\([ivx]+\))?)(?:\s{2,}|(?<=\))(?:\s+|$))")
_METHOD = re.compile(r"(?i)^\**(?:alternative|method \d|special case|(?:first|second|third) method|or\W*$|either\W*$|then\W*$)")
_NOTE = re.compile(r"^Guidance:\s*")


def is_award_lines(ms):
    """Whether a scheme is written line by line with the codes at the ends (maths)."""
    lines = (ms or "").splitlines()
    if any(re.search(rf"\s\s\|\s\s\(?{_CODE}", x) for x in lines):
        return False
    return any(_award(_TOTAL.sub("", x).strip()) for x in lines if not _NOTE.match(x.strip()))


def _math_open(text):
    return text.replace("\\$", "").count("$") % 2


def _award(line):
    """(answer, codes) of a line that closes with award codes, else None."""
    m = _END.match(line)
    return (m["a"].strip(), m["c"].strip()) if m and not _math_open(m["a"]) else None


_REMARK = re.compile(r"\(?(?:Allow|Accept|Ignore|Condone|Do not|Not |Must|Guidance:|Units? (?:not|must)|Penalise|Reject)\b")


def continues_answer(line, cells_above):
    """Whether a line without columns runs on the answer of the row above ("or ...", the next
    step, a bullet) and not its guidance: the row has no guidance cell, and the line is not
    itself a remark to the examiner."""
    return cells_above < 3 and not _REMARK.match(line.strip())


def codes(cell):
    """The codes of one cell: "(M1 A1FT)" -> ["M1", "A1FT"], "B2, 1, 0" -> ["B2,1,0"]."""
    return [re.sub(r"[()\s]", "", x) for x in re.findall(_CODE, cell)]


def values(cell):
    """The marks of the codes in one cell: "M1 A1" -> ["1", "1"], "B2,1,0" -> ["2"]."""
    return [re.search(r"\d", x).group() for x in codes(cell)]


def short_parts(ms):
    """Parts of a maths scheme whose codes add up to less than the total at their end:
    [(label, codes, total)]."""
    out, label, block = [], "", []
    for line in (ms or "").splitlines():
        m = _LABEL.match(line)
        label = m[1] if m else label
        block.append(line)
        total = re.search(r"\s\|\s+(\d+)\s*$", line)
        if total:
            got = sum(int(v) for x in award_rows("\n".join(block)) for v in values(x["code"]))
            if got < int(total[1]):
                out.append((label, got, int(total[1])))
            block = []
    return out


_STRAY = re.compile(rf"^(?=\[?{_CODES}\]?(?:\s*[—–:]\s*|\s+)\S)|(?<=\s)[—–]\s+{_CODES}\s*(?::|$)"
                    rf"|(?<=\s)\[{_CODES}\]|(?<=\S )\({_CODES}\)(?=\s|$)")


def misplaced_codes(ms):
    """Lines of a maths scheme whose codes stand first, in brackets or after a dash."""
    out = []
    for raw in (ms or "").splitlines():
        m = _LABEL.match(raw)
        line = _TOTAL.sub("", raw[m.end():] if m else raw).strip()
        if _NOTE.match(line) or line.startswith("|") or _METHOD.match(line) or re.fullmatch(_CODES, line):
            continue
        m = _STRAY.search(line)
        if m and not _math_open(line[:m.start()]) and not _award(line):
            out.append(line)
    return out


def award_rows(ms):
    """[{part, answer, code, guide}] of a maths scheme written line by line. The lines
    without a code belong to the answer of the next line that has one; the notes to the
    row above them. A heading (Alternative method ..., OR) is a row of its own."""
    out, held, part, last = [], [], "", None

    def add(answer, code, guide=""):
        nonlocal part
        out.append({"part": part, "answer": answer.strip("\n"), "code": code, "guide": guide})
        part = ""

    def flush():
        """Lines no code followed: the end of the last note, else a row without marks."""
        if held and not part and out and out[-1]["code"] and out[-1]["guide"]:
            out[-1]["guide"] += "\n" + "\n".join(held)
        elif held:
            add("\n".join(held), "")
        held.clear()

    for raw in (ms or "").splitlines():
        line = raw.rstrip()
        m = _LABEL.match(line)
        if m:
            flush()
            if m[1] != last:
                part = last = m[1]
            line = line[m.end():]
        if not line.strip().startswith("|") or re.fullmatch(r"\|\s*\d+", line.strip()):
            line = _TOTAL.sub("", line) if re.search(r"\|\s*\d+\s*$|^\s*\d+\s*$", line) else line
        text = line.strip().replace("<br>", "\n")
        if not text:
            continue
        if _NOTE.match(text):
            note = _NOTE.sub("", text)
            m = _END.match(note)
            if m and not _math_open(m["a"]):               # the code stands after the note
                add("\n".join(held), m["c"].strip(), m["a"].strip())
                held.clear()
                continue
            flush()
            if out and not part:
                out[-1]["guide"] = (out[-1]["guide"] + "\n" + note).strip()
            else:
                add("", "", note)
            continue
        hit = _award(text)
        if hit:
            add("\n".join(held + ([hit[0]] if hit[0] else [])), hit[1])
            held.clear()
        elif _METHOD.match(text):
            flush()
            add(text, "")
        else:
            held.append(text)
    flush()
    return out

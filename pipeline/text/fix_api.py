#!/usr/bin/env python3
"""Run the review batches of fix_batches.py through the Claude Message Batches API
instead of sub-agents: one request per question, the pages attached as images, half
the standard price, and no agent system prompt or re-read context to pay for.

    python3 pipeline/text/fix_batches.py plan ... --out run1        # as before
    python3 pipeline/text/fix_api.py submit raw/text_fix/run1 --dry-run
    python3 pipeline/text/fix_api.py submit raw/text_fix/run1 --limit 20 --max-usd 2
    python3 pipeline/text/fix_api.py fetch  raw/text_fix/run1
    python3 pipeline/text/fix_batches.py apply --write              # as before
    python3 pipeline/text/fix_api.py ping                           # is the key usable here?

submit  sends the questions of batch_*.md that are neither answered nor waiting, and
        records the API batch in <run>/api.json. It refuses when the estimate is above
        --max-usd. --retry also sends again the questions whose answer failed
        verification, with the reported problems.
fetch   collects what has finished, writes <run>/out/batch_NN.json in the format of
        fix_batches.py, verifies it, and reports the measured cost per question.
        Run it again until nothing is waiting (the API may take up to 24 hours).

The key is read from QB_CLAUDE_KEY, then from the SDK's own sources (ANTHROPIC_API_KEY,
`ant auth login`); with --ask-key it is typed in without being shown or stored. Cloud
sessions with limited network access are refused by the API (403): run this elsewhere.
"""
import argparse
import base64
import collections
import datetime
import getpass
import glob
import io
import json
import math
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from PIL import Image  # noqa: E402

from lib import db, paths  # noqa: E402
from pipeline.text import fix_batches  # noqa: E402

# USD per million tokens at the standard rate: input, output, cache write (5 min), cache read
PRICES = {"claude-sonnet-5-6": (2, 10, 2.5, 0.10),
          "claude-opus-5-6": (4, 20, 5, 0.20),
          "claude-haiku-5-5": (0.10, 0.50, 0.125, 0.01)}
BATCH_RATE = 0.5
# output tokens with thinking, until the run itself has been measured (Sonnet: 20 questions, 1200 on average)
OUTPUT_GUESS = {"mcq": 1000, "other": 1500}
HAIKU_FACTOR = 3                                # Haiku thinks longer: 2900 at medium, 6000 at high
MAX_TOKENS = 32000
MAX_HEIGHT, OVERLAP = 2400, 80                  # the API shrinks images longer than 2576 px
MAX_BYTES = 200 * 1024 * 1024                   # a batch may hold 256 MB

ITEM = re.compile(r"(?m)^### (?=\S+?\(.*?共 .*? 分)")
OUTPUT = r"""## 输出

本次只给一道题。题图与评分细则原页已作为图片附在消息中,每张图片前有名称;上文所说的「用 Read 打开」就是看这些图片。
按给定的 JSON 结构返回这道题的结果:

- `id`:题号,原样照抄。
- `question`、`scheme`:完整的新题干、新评分细则(不是片段);当前文本已经完全正确时写 `null`。
- `why`:一句中文,写改了什么;没有改动时写「无」。

写 `null` 之前,把当前文本与图片从头到尾逐行比对,下面几项最容易漏看:

- 题干中每个小问末尾的分值 `[n]` 都在,且位置与原图相同;
- 答题行印有名称或单位的,保留成 `名称 = ……… 单位 [n]`,只有纯横线的行才不写;
- 符号上的横线(反粒子 `\bar{q}`)、上下标、正负号、`=` 与 `≈`、下划线强调的词(`$\underline{\text{change}}$`);
- 表格的行列与每个数;题末的 `[Total: n]`;
- 评分细则中另一种答法的评分码带括号,照写 `(C1)`、`(A1)`。

选择题的 `scheme` 写 `null`;四个选项各占一行,以 `A `、`B `、`C `、`D ` 开头,原图是表格的写成 Markdown 表格。
选择题的当前题干内容与原图一致时写 `null`,不要为排版重写。

内容有任何一处不同就写完整的新文本;只是公式的空格、斜体、等价写法不同时写 `null`,不要重写。评分码与它所在的行对应:一个评分点的几种说法(`either … or …`)写在同一行,评分码写在行末。

返回之前自查:小问标签与分值和给出的列表一致;评分细则的分值合计等于题目总分;没有 `[DIAGRAM]`;每个公式都能用 KaTeX 渲染。
"""
SCHEMA = {"type": "object", "additionalProperties": False,
          "required": ["id", "question", "scheme", "why"],
          "properties": {"id": {"type": "string"},
                         "question": {"type": ["string", "null"]},
                         "scheme": {"type": ["string", "null"]},
                         "why": {"type": "string"}}}


def read_batches(run):
    """{batch name: (instructions, [(id, item text)])} from the files fix_batches.py planned."""
    out = {}
    for path in sorted(glob.glob(os.path.join(run, "batch_*.md"))):
        text = open(path, encoding="utf-8").read()
        head, _, body = text.partition("\n## 题目\n")
        before, sep, _ = head.partition("\n## 输出\n")
        if not body or not sep:
            sys.exit(f"{path} 不是 fix_batches.py plan 生成的批次")
        rules = re.sub(r"\A# .*\n", "# 题干与评分细则更正\n", before) + "\n" + OUTPUT
        items = [(re.match(r"[^\s(]+", part).group(0), "### " + part) for part in ITEM.split(body)[1:]]
        out[os.path.splitext(os.path.basename(path))[0]] = (rules, items)
    if not out:
        sys.exit(f"{run} 中没有批次文件,先运行 fix_batches.py plan")
    return out


def item_images(text):
    """[(label, absolute path)] of the crop and the mark scheme pages named in one item."""
    crop = re.search(r"(?m)^题图:(.+)$", text).group(1).strip()
    pages = re.search(r"(?m)^评分细则原页:(.+)$", text).group(1).strip()
    images = [] if crop == "无" else [("题图", os.path.join(paths.ROOT, crop))]
    whole = re.search(r"从 (\S+\.pdf) 渲染", pages)
    if whole:                                     # the question could not be located: every page
        import pymupdf
        pdf = os.path.join(paths.ROOT, whole.group(1))
        with pymupdf.open(pdf) as doc:
            files = fix_batches.render(pdf, range(1, len(doc)), os.path.splitext(os.path.basename(pdf))[0])
    else:
        files = [os.path.join(paths.ROOT, p) for p in pages.split(", ") if p.endswith(".png")]
    return images + [("评分细则原页 " + os.path.basename(f), f) for f in files]


def slices(path):
    """(png bytes, width, height) pieces of an image, none taller than MAX_HEIGHT."""
    with Image.open(path) as im:
        w, h = im.size
        if h <= MAX_HEIGHT and im.format == "PNG":
            return [(open(path, "rb").read(), w, h)]
        out, top = [], 0
        while True:
            bottom = min(h, top + MAX_HEIGHT)
            buf = io.BytesIO()
            im.crop((0, top, w, bottom)).save(buf, "PNG")
            out.append((buf.getvalue(), w, bottom - top))
            if bottom == h:
                return out
            top = bottom - OVERLAP


def text_tokens(text):
    wide = sum(1 for c in text if ord(c) > 0x2E7F)
    return wide + math.ceil((len(text) - wide) / 3)


def build(qid, rules, text, problems, model, effort):
    """(request, estimated input tokens, estimated output tokens)"""
    content, tokens = [], text_tokens(rules)
    for label, path in item_images(text):
        parts = slices(path)
        for i, (data, w, h) in enumerate(parts, 1):
            name = label + (f"(第 {i} 段,共 {len(parts)} 段,相邻两段有重叠)" if len(parts) > 1 else "")
            content += [{"type": "text", "text": name},
                        {"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                                     "data": base64.standard_b64encode(data).decode()}}]
            tokens += math.ceil(w / 28) * math.ceil(h / 28) + 20
    if problems:
        text += "\n上一次的结果没有通过核对,这次请避免:\n\n" + "".join(f"- {p}\n" for p in problems)
    content.append({"type": "text", "text": text})
    tokens += text_tokens(text)
    params = {"model": model, "max_tokens": MAX_TOKENS,
              "system": [{"type": "text", "text": rules, "cache_control": {"type": "ephemeral"}}],
              "output_config": {"effort": effort, "format": {"type": "json_schema", "schema": SCHEMA}},
              "messages": [{"role": "user", "content": content}]}
    kind = "mcq" if "不需要(选择题" in text else "other"
    guess = OUTPUT_GUESS[kind] * (HAIKU_FACTOR if "haiku" in model else 1)
    return {"custom_id": qid, "params": params}, tokens, guess


def state(run):
    path = os.path.join(run, "api.json")
    if os.path.exists(path):
        return json.load(open(path, encoding="utf-8"))
    return {"batches": [], "results": {}, "failed": {}, "problems": {}}


def save(run, st):
    tmp = os.path.join(run, "api.json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=1)
    os.replace(tmp, os.path.join(run, "api.json"))


def client(a):
    try:
        import anthropic
    except ImportError:
        sys.exit("缺少依赖,先运行 pip install anthropic")
    key = getpass.getpass("Claude API key(输入时不显示):").strip() if a.ask_key else os.environ.get("QB_CLAUDE_KEY")
    return anthropic.Anthropic(api_key=key) if key else anthropic.Anthropic()


def dollars(model, usage):
    p_in, p_out, p_write, p_read = PRICES[model]
    return BATCH_RATE * (usage["input"] * p_in + usage["output"] * p_out
                         + usage["write"] * p_write + usage["read"] * p_read) / 1e6


def submit(a):
    st = state(a.run)
    waiting = {q for b in st["batches"] if not b["done"] for q in b["ids"]}
    todo = []
    for rules, items in read_batches(a.run).values():
        for qid, text in items:
            answered = qid in st["results"] and not (a.retry and qid in st["problems"])
            if qid not in waiting and not answered:
                todo.append((qid, rules, text, st["problems"].get(qid)))
    todo = todo[:a.limit] if a.limit else todo
    if not todo:
        print(f"没有需要提交的题(等待结果 {len(waiting)} 题)")
        return
    measured = [r["usage"]["output"] for r in st["results"].values() if r["model"] == a.model]
    groups, size, t_in, t_out = [[]], 0, 0, 0
    for qid, rules, text, problems in todo:
        req, i, o = build(qid, rules, text, problems, a.model, a.effort)
        n = len(json.dumps(req, ensure_ascii=False).encode())
        if groups[-1] and size + n > MAX_BYTES:
            groups.append([])
            size = 0
        groups[-1].append(req)
        size += n
        t_in += i
        t_out += sum(measured) / len(measured) if measured else o
    usd = dollars(a.model, {"input": t_in, "output": t_out, "write": 0, "read": 0})
    print(f"{len(todo)} 题,{a.model},effort {a.effort}:输入约 {t_in / 1000:.0f}K,"
          f"输出约 {t_out / 1000:.0f}K({'按已有结果' if measured else '未实测'}),"
          f"估计 {usd:.2f} 美元,每题 {usd / len(todo):.4f} 美元")
    if a.dry_run:
        print("(没有提交;去掉 --dry-run 提交)")
        return
    if usd > a.max_usd:
        sys.exit(f"估计费用超过 --max-usd {a.max_usd},没有提交")
    api = client(a)
    for group in groups:
        b = api.messages.batches.create(requests=group)
        ids = [r["custom_id"] for r in group]
        st["batches"].append({"id": b.id, "model": a.model, "effort": a.effort, "ids": ids, "done": False,
                              "estimate": round(usd * len(ids) / len(todo), 4),
                              "created": datetime.datetime.now().isoformat(timespec="seconds")})
        for q in ids:
            st["failed"].pop(q, None)
        save(a.run, st)
        print(f"已提交 {b.id}:{len(ids)} 题")


def take(entry, result):
    """(record, None) for a usable answer, (record or None, reason) otherwise. A refused or
    cut-off answer is billed as well, so its usage is kept."""
    kind = result.result.type
    if kind != "succeeded":
        return None, kind + (f":{result.result.error.error.message}" if kind == "errored" else "")
    msg = result.result.message
    u = msg.usage
    rec = {"model": entry["model"], "usage": {
        "input": u.input_tokens, "output": u.output_tokens,
        "write": u.cache_creation_input_tokens or 0, "read": u.cache_read_input_tokens or 0}}
    if msg.stop_reason != "end_turn":
        return rec, f"没有可用结果:{msg.stop_reason}"
    text = next((b.text for b in reversed(msg.content) if b.type == "text"), "")
    try:
        answer = json.loads(text)
    except ValueError:
        return rec, "返回内容不是 JSON"
    for k in ("question", "scheme"):          # KaTeX has no superscript on a space: 34\,^{\circ}
        answer[k] = answer.get(k) and re.sub(r"\\,\s*\^", lambda m: r"\,{}^", answer[k])
    answer["id"] = result.custom_id           # one question per request; the model may return just "10"
    return dict(rec, answer=answer), None


def missing_marks(answers):
    """Problems the sub-agent check does not look for: a part's marks "[3]" that appear in
    neither the new text nor, where the answer kept it, the current one (papers with a mark scheme, CAIE only)."""
    con, out = db.connect(), {}
    for x in answers:
        r = con.execute("SELECT * FROM questions WHERE id = ?", (x["id"],)).fetchone()
        if r["syllabus"] == "WPH" or not r["ms_pdf"] or r["qtype"] == "mcq":
            continue
        text = x["question"] or r[fix_batches.qcol(r)] or ""
        want = collections.Counter(json.loads(r["marks_parts"] or "[]"))
        lost = want - collections.Counter(int(n) for n in re.findall(r"\[(\d+)\]", text))
        if lost:
            out[r["id"]] = [f"{r['id']} 题干:缺少小问分值 " + "、".join(f"[{n}]" for n in lost.elements())]
    return out


def dropped(answers):
    """Words and numbers of the current mark scheme that a rewrite no longer has: often an
    alternative answer left out (9702_s26_23_q05). A list to check by eye, not a failure.
    Against a PDF text layer (no ms_latex yet) only words count, and not its broken ones:
    it writes 4² as 42 and cuts words at the end of a cell."""
    def tokens(t, layer):
        t = re.sub(r"\\(?!(?:arc)?(?:sin|cos|tan)|ln|log|max|min)[a-zA-Z]+", " ", t or "").lower()
        return collections.Counter(re.findall(r"[a-z]{4,}" if layer else r"[a-z]{3,}|\d+(?:\.\d+)?", t))
    con = db.connect()
    for x in answers:
        if x["scheme"]:
            r = con.execute("SELECT * FROM questions WHERE id = ?", (x["id"],)).fetchone()
            old = r[fix_batches.mcol(r)]
            new = tokens(x["scheme"], not old)
            lost = tokens(old or r["ms_text"], not old) - new
            if not old:
                whole = x["scheme"].lower().replace(" ", "")
                lost = {w: n for w, n in lost.items() if w not in whole and w != "total"}
            if lost:
                words = collections.Counter(lost)
                yield f"{x['id']} 评分细则少了:{' '.join(sorted(words.elements()))[:120]}"


def fetch(a):
    st = state(a.run)
    st.setdefault("spent", 0)
    if not st["batches"]:
        sys.exit("还没有提交过")
    api = client(a) if any(not b["done"] for b in st["batches"]) else None
    until = time.time() + 60 * a.wait
    while api:
        for entry in st["batches"]:
            if entry["done"]:
                continue
            b = api.messages.batches.retrieve(entry["id"])
            if b.processing_status != "ended":
                print(f"{entry['id']}:处理中,已完成 {b.request_counts.succeeded},剩余 {b.request_counts.processing}")
                continue
            for r in api.messages.batches.results(entry["id"]):
                rec, reason = take(entry, r)
                if rec:
                    st["spent"] += dollars(entry["model"], rec["usage"])
                if reason:
                    st["failed"][r.custom_id] = reason
                else:
                    st["results"][r.custom_id] = rec
                    st["problems"].pop(r.custom_id, None)
            entry["done"] = True
            save(a.run, st)
        if all(b["done"] for b in st["batches"]) or time.time() > until:
            break
        time.sleep(30)
    os.makedirs(os.path.join(a.run, "out"), exist_ok=True)
    st["problems"] = {}
    for name, (_, items) in read_batches(a.run).items():
        answers = [st["results"][q]["answer"] for q, _ in items if q in st["results"]]
        if not answers:
            continue
        path = os.path.join(a.run, "out", name + ".json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(answers, f, ensure_ascii=False, indent=1)
        for line in fix_batches.verify_file(path)[1]:
            st["problems"].setdefault(line.split()[0].rstrip(":"), []).append(line)
        for q, lines in missing_marks(answers).items():
            st["problems"].setdefault(q, []).extend(lines)
    save(a.run, st)
    done = [r["answer"] for r in st["results"].values()]
    print(f"有结果 {len(done)} 题:改题干 {sum(bool(x['question']) for x in done)},"
          f"改评分细则 {sum(bool(x['scheme']) for x in done)};未通过核对 {len(st['problems'])} 题")
    for lines in st["problems"].values():
        print("  " + "\n  ".join(lines))
    for line in dropped(done):
        print("  需对照原页:" + line)
    for q, reason in st["failed"].items():
        print(f"  {q} 没有结果:{reason}")
    if done:
        print(f"实测费用合计 {st['spent']:.2f} 美元,每题 {st['spent'] / len(done):.4f} 美元")
    if st["problems"] or st["failed"]:
        print("重做未通过与没有结果的题:submit --retry")


def ping(a):
    """One short request and one read of the batches endpoint: can this machine and key be used?"""
    import anthropic
    api = client(a)
    try:
        msg = api.messages.create(model="claude-haiku-5-5", max_tokens=200,
                                  messages=[{"role": "user", "content": "Reply with OK"}])
        api.messages.batches.list(limit=1)
    except anthropic.APIStatusError as e:
        sys.exit(f"不可用:HTTP {e.status_code} {e.message}")
    except (anthropic.AnthropicError, TypeError) as e:         # TypeError: no key found
        sys.exit(f"不可用:{str(e)[:200]}")
    print(f"可用:输入 {msg.usage.input_tokens}、输出 {msg.usage.output_tokens} token,批处理接口可访问")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("submit")
    p.add_argument("run", help="raw/text_fix/<run>")
    p.add_argument("--model", choices=sorted(PRICES), default="claude-sonnet-5-6")
    p.add_argument("--effort", choices=["low", "medium", "high"], default="medium")
    p.add_argument("--limit", type=int, help="at most this many questions")
    p.add_argument("--max-usd", type=float, default=2.0, help="refuse above this estimate (default 2)")
    p.add_argument("--retry", action="store_true", help="also resend answers that failed verification")
    p.add_argument("--dry-run", action="store_true", help="build and estimate only; needs no key")
    p.add_argument("--ask-key", action="store_true", help="type the key in")
    p.set_defaults(fn=submit)
    p = sub.add_parser("fetch")
    p.add_argument("run")
    p.add_argument("--wait", type=float, default=0, help="keep asking for this many minutes")
    p.add_argument("--ask-key", action="store_true", help="type the key in")
    p.set_defaults(fn=fetch)
    p = sub.add_parser("ping")
    p.add_argument("--ask-key", action="store_true", help="type the key in")
    p.set_defaults(fn=ping)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Topic tags and worked explanations through the Claude Message Batches API.

    python3 pipeline/api_tasks.py submit RUN --task tag --syllabus 9702 WPH --dry-run
    python3 pipeline/api_tasks.py submit RUN --task explain --syllabus WPH --component 1 2 --max-usd 5
    python3 pipeline/api_tasks.py fetch  RUN [--wait MINUTES]
    python3 pipeline/api_tasks.py apply  RUN [--write]

tag      9702 and WPH past papers, up to 16 questions of one paper type per request, text only.
         Every part gets a code of syllabus.json (9702 "8.1", WPH "4.4.92"); the question's
         topic is the section with the most marks, its subtopic the code with the most marks there.
explain  9702 papers 2, 4, 5 and the structured WPH questions, one question per request with its
         image: approach, marking points, pitfalls, answer and terms for every part, in the
         format of explain_batches.py (questions.explanation).

Which questions: --syllabus, --component, --ids, --ids-file, --sample N (per component, --seed).
`submit` leaves out what this run has answered or is waiting for, and with --skip-done what the
database already has. --retry also resends answers that failed the checks, with the problems.
The state of a run (batches, answers, cost) is pipeline/text/api_runs/RUN.json, committed; the
runs are started on GitHub Actions, see docs/review.md. The key is read as in fix_api.py.
"""
import argparse
import base64
import collections
import datetime
import functools
import json
import os
import random
import re
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lib import db, paths  # noqa: E402
from pipeline.explain import explain_batches  # noqa: E402
from pipeline.tags.physics_topics import OLD_NOTE  # noqa: E402
from pipeline.tags.wph_topics import UNIT_TOPICS  # noqa: E402
from pipeline.text import check_latex, fix_api  # noqa: E402

RUNS = os.path.join(paths.ROOT, "pipeline", "text", "api_runs")
PAST = re.compile(r"^(?:9702|WPH)_[a-z]\d\d_")
GROUP = 16
# parts whose content the paper's own part of the syllabus does not list, tagged by hand: {id: {"codes": {label or "*": code}, "why"}}
TAG_FIXES = os.path.join(paths.ROOT, "pipeline", "tags", "physics_tag_fixes.json")
OUTPUT_GUESS = {"tag": lambda rows: 400 + 180 * len(rows),
                "explain": lambda rows: 500 + 250 * (rows[0]["marks"] or 5)}

TAG_RULES = """你要给 {exam} 真题逐个小问判定考纲主题码。

- 每题按给出的「小问」标签逐个判定，标签原样照抄，不增不减；标签为 "" 表示整题只有一问。
- 每个小问选一个主题码：实际考查的知识点或方法属于哪一条，不按题面出现的词判断。
  只用来求一个中间量的工具（换算单位、解方程）不算。跨两条时选得分点最多的一条。
- 实验、误差与数据处理类的小问：考的是测量方法或不确定度的，选对应条目（有的话）；否则选实验所研究的物理内容。
- 主题码只能取下表中的码，原样照抄。小问只用到表外的先修知识时，选整题所考、与它最接近的码。
- `why`：一句中文，不超过 40 字，写判断依据。
- 每道题都要返回，`id` 原样照抄，顺序与给出的一致。

主题码：
{table}
"""
TAG_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["questions"], "properties": {"questions": {
        "type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["id", "parts", "why"], "properties": {
                "id": {"type": "string"}, "why": {"type": "string"},
                "parts": {"type": "array", "items": {
                    "type": "object", "additionalProperties": False, "required": ["label", "code"],
                    "properties": {"label": {"type": "string"}, "code": {"type": "string"}}}}}}}}}

EXPLAIN_RULES = r"""你要为一道 {exam} 真题逐个小问写详解，供学生自学与背诵。题图已附上；题面文字与题图不一致时以题图为准。

语言：中文；物理术语、关键词保留英文，与评分细则的措辞一致。公式与带单位的量写成 LaTeX，放在 `$...$` 中
(独立成行的式子用 `$$...$$`，首尾的 `$$` 与公式写在同一行)，每个公式都能用 KaTeX 渲染。正文中不用 HTML，不用标题符号。中文句子用全角标点。

每个小问写：

1. `approach`：解题思路，2 至 4 句。考哪个知识点，题面的哪些词或条件决定了答法，按什么顺序作答。
2. `points`：逐个得分点。`mark` 写{mark_rule}；`point` 是拿到这一分的最简表述（英文，贴近细则原文）或式子；
   `why` 用一句中文说明为什么给分、对应题目的哪个条件。细则中几种可选的说法合并为一条，注明可选。
   几个得分点的分值合计应等于小问分值；细则列出的点多于分值时（任选若干点），每个可选点的 `mark` 都写成 `1（任选 3 点）` 的形式；
   带 `*` 的 6 分题写「6 个要点对应 4 分」的规则时，每个要点的 `mark` 写 `要点（6 个共 4 分）`，条理分单列一条，写 `2（条理）`。
3. `pitfalls`：常见失分，1 至 3 条。写具体的错误表述、漏写的条件或算错的步骤，不写「注意审题」这类泛泛的话。
4. `answer`：完整的参考答案，可以拿满分，Markdown。计算题写出公式、代入、结果与单位，有效数字与细则一致；
   一律用英文写成考场上的答案，连接词也用英文；作图题说明图形的关键特征。
5. `terms`：需要背诵的定义、定律或公式，0 至 3 个。`term` 是英文名称（小写），`wording` 是细则认可的英文定义或 LaTeX 公式，
   `topic` 只能从下表取码。没有需要记的就写空数组。

要求：

- 每个小问写在它对应的键下，每个键都要写完整；标签为 "" 表示整题只有一问。
- 以评分细则为准，不写与细则矛盾的答案。细则的数值或符号明显印错时按正确的写，并在 `approach` 末尾说明。
- 写之前自己算一遍，结果与细则一致后再写。
- 内容要短而具体，不重复题面。

考纲码：
{table}
"""
TEXT = {"type": "string"}


def _object(**props):
    return {"type": "object", "additionalProperties": False, "required": list(props), "properties": props}


PART = _object(
    approach=TEXT, points={"type": "array", "items": _object(mark=TEXT, point=TEXT, why=TEXT)},
    pitfalls={"type": "array", "items": TEXT}, answer=TEXT,
    terms={"type": "array", "items": _object(term=TEXT, wording=TEXT, topic=TEXT)})


def explain_schema(n):
    """One required key per part: with an array of parts, 18 % of the answers ended after the first."""
    return {**_object(**{f"part{k}": {"$ref": "#/$defs/part"} for k in range(1, n + 1)}), "$defs": {"part": PART}}


# ------------------------------------------------------------ questions and codes

@functools.lru_cache(None)
def codes(syllabus, component, brief=False):
    """{code: description} a paper's questions may be tagged with."""
    spec = json.load(open(paths.SYLLABUS, encoding="utf-8"))[syllabus]["topics"]
    out = {}
    for code, v in spec.items():
        if syllabus == "WPH":
            if v.get("statement") is None or v["component"] not in UNIT_TOPICS[component]:
                continue
            text = "; ".join(v["outcomes"])
        else:
            if component in ("1", "2") and v["level"] != "AS":
                continue
            text = v["name"] + ("" if brief else " — " + "; ".join(v["outcomes"]))
        out[code] = re.sub(r"\s+", " ", text)
    return out


def section(syllabus, code):
    return code.rsplit(".", 1)[0]


def exam_name(r):
    paper = "Unit" if r["syllabus"] == "WPH" else "Paper"
    name = "Edexcel IAL Physics (WPH)" if r["syllabus"] == "WPH" else "CAIE 9702 Physics"
    return f"{name} {paper} {r['component']}({r['component_name']})"


def load(ids=None):
    rows = db.connect().execute(
        "SELECT id, syllabus, component, component_name, series, paper, q AS qno, qtype, marks, part_data, image, "
        "answer, topic, topic_all, subtopic, topic_source, topic_note, explanation, "
        "COALESCE(question_latex, question_text) AS q, COALESCE(ms_latex, ms_text) AS ms FROM questions "
        "WHERE syllabus IN ('9702', 'WPH') ORDER BY syllabus, component, series, paper, qno").fetchall()
    return [dict(r) for r in rows if PAST.match(r["id"]) and (ids is None or r["id"] in ids)]


def select(a):
    rows = load()
    if a.task == "explain":
        rows = [r for r in rows if r["qtype"] != "mcq"]
    else:                                   # 2021 paper 4 on the old syllabus: no section to choose
        rows = [r for r in rows if r["topic"] or OLD_NOTE != r["topic_note"]]
    if a.syllabus:
        rows = [r for r in rows if r["syllabus"] in a.syllabus]
    if a.component:
        rows = [r for r in rows if r["component"] in a.component]
    if a.skip_done:
        rows = [r for r in rows if not (r["explanation"] if a.task == "explain" else r["topic_source"] == "model")]
    want = set(a.ids or []) | set(open(a.ids_file).read().split() if a.ids_file else [])
    if want:
        rows = [r for r in rows if r["id"] in want]
        if missing := want - {r["id"] for r in rows}:
            sys.exit(f"没有选中这些题:{sorted(missing)[:5]}")
    if a.sample:
        by = collections.defaultdict(list)
        for r in rows:
            by[r["syllabus"], r["component"]].append(r)
        rng = random.Random(a.seed)
        rows = [r for k in sorted(by) for r in rng.sample(by[k], min(a.sample, len(by[k])))]
    return rows


def plain(text):
    """Question text without the image tags, whose file names mean nothing here."""
    return re.sub(r"(?:<div[^>]*>)?\s*<img[^>]*>\s*(?:</div>)?", "[图]", text or "")


# ------------------------------------------------------------ requests

def tag_item(r):
    parts = json.loads(r["part_data"])["parts"]
    labels = ", ".join(f'"{p["label"]}"' + (f"({p['marks']} 分)" if p["marks"] else "") for p in parts)
    ms = f"答案 {r['answer']}" if r["qtype"] == "mcq" else plain(r["ms"]) or "(无)"
    return f"### {r['id']}({r['marks']} 分)\n小问:{labels}\n\n[题干]\n{plain(r['q'])}\n\n[评分细则]\n{ms[:2500]}\n"


def tag_request(rows, problems, a):
    r = rows[0]
    table = "\n".join(f"{k}  {v}" for k, v in codes(r["syllabus"], r["component"]).items())
    text = "\n".join(tag_item(x) for x in rows)
    return TAG_RULES.format(exam=exam_name(r), table=table), [], text, TAG_SCHEMA


def explain_request(rows, problems, a):
    r = rows[0]
    table = "\n".join(f"{k}  {v[:140]}" for k, v in codes(r["syllabus"], r["component"], brief=True).items())
    rule = ("该点的分值,如 `1`" if r["syllabus"] == "WPH" else "评分细则的评分码,如 `B1`、`C1`、`A1`")
    parts = json.loads(r["part_data"])["parts"]
    labels = ", ".join(f'"{p["label"]}"({p["marks"]} 分)' for p in parts)
    text = (f"题号 {r['id']},共 {r['marks']} 分。小问:{labels}\n\n[题面]\n{plain(r['q'])}\n\n"
            f"[评分细则]\n{plain(r['ms']) or '(没有评分细则:按题意写得分点,并在 approach 开头注明「无官方评分细则」)'}\n")
    img = paths.resolve(r["image"])
    images = [("题图", img)] if img else []
    text += "\n输出的键与小问的对应：" + "，".join(f'part{k} = "{p["label"]}"' for k, p in enumerate(parts, 1)) + "。\n"
    return EXPLAIN_RULES.format(exam=exam_name(r), table=table, mark_rule=rule), images, text, explain_schema(len(parts))


BUILD = {"tag": tag_request, "explain": explain_request}


def build(rows, problems, a):
    rules, images, text, schema = BUILD[a.task](rows, problems, a)
    lines = [p for r in rows for p in problems.get(r["id"], [])]
    if lines:
        text += "\n上一次的结果没有通过核对,这次请避免:\n\n" + "".join(f"- {p}\n" for p in lines)
    content, tokens = [], fix_api.text_tokens(rules) + fix_api.text_tokens(text)
    for label, path in images:
        parts = fix_api.slices(path)
        for i, (data, w, h) in enumerate(parts, 1):
            content += [{"type": "text", "text": label + (f"(第 {i} 段,共 {len(parts)} 段)" if len(parts) > 1 else "")},
                        {"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                                     "data": base64.standard_b64encode(data).decode()}}]
            tokens += -(-w // 28) * -(-h // 28) + 20
    content.append({"type": "text", "text": text})
    params = {"model": a.model, "max_tokens": fix_api.MAX_TOKENS,
              "system": [{"type": "text", "text": rules, "cache_control": {"type": "ephemeral"}}],
              "output_config": {"effort": a.effort, "format": {"type": "json_schema", "schema": schema}},
              "messages": [{"role": "user", "content": content}]}
    return {"custom_id": rows[0]["id"], "params": params}, tokens


# ------------------------------------------------------------ checks

def tidy(x):
    """Repairs that need no reading: `\\,^` (KaTeX wants a base for the superscript) and half-width
    punctuation after a Chinese character, outside formulas and code."""
    if isinstance(x, dict):
        return {k: v if k in ("label", "topic") else tidy(v) for k, v in x.items()}
    if isinstance(x, list):
        return [tidy(v) for v in x]
    x = re.sub(r"\\,\s*\^", r"\\,{}^", x)
    out = re.split(r"(\$\$[\s\S]+?\$\$|\$[^$]+\$|`[^`]+`)", x)
    for k in range(0, len(out), 2):
        out[k] = re.sub("(?<=[\u4e00-\u9fff」”）])([,:;?]) ?", lambda m: "，：；？"[",:;?".index(m[1])], out[k])
        out[k] = re.sub("([,:;]) ?(?=[\u4e00-\u9fff「“])", lambda m: "，：；"[",:;".index(m[1])], out[k])
    return "".join(out)


def flatten(ex):
    """Every text of an explanation that is typeset."""
    for p in ex["parts"]:
        yield from (p["approach"], p["answer"], *p["pitfalls"])
        for x in p["points"]:
            yield from (x["point"], x["why"])
        for t in p["terms"]:
            yield t["wording"]


def katex_errors(answers):
    """{id: [error]} for the formulas KaTeX rejects, and for texts with an odd number of `$`."""
    units, out = [], collections.defaultdict(list)
    for i, ex in answers.items():
        for text in flatten(ex):
            units.append([i, "", text])
            if len(re.findall(r"(?<!\\)\$", text)) % 2:
                out[i].append(f"`$` 不成对:{text[:60]}")
    katex = os.path.join(paths.ASSETS, "vendor", "katex", "katex.min.js")
    res = subprocess.run(["node", "-e", check_latex.JS, katex], input=json.dumps(units),
                         capture_output=True, text=True, check=True).stdout
    for i, _, err, tex in json.loads(res):
        out[i].append(f"KaTeX 不能渲染 {tex[:80]}:{err[:80]}")
    return out


def check(task, results, rows):
    """{id: [problem]} of a run's answers."""
    out = collections.defaultdict(list)
    for i, ans in results.items():
        r = rows[i]
        want = explain_batches.labels(r)
        got = [p["label"] for p in ans["parts"]]
        if got != want:
            out[i].append(f"小问标签应为 {want},返回 {got}")
            continue
        allowed = codes(r["syllabus"], r["component"])
        used = [p["code"] for p in ans["parts"]] if task == "tag" else [t["topic"] for p in ans["parts"] for t in p["terms"]]
        if bad := [c for c in used if c not in allowed]:
            out[i].append(f"主题码不在表中:{bad[:3]}")
        if task == "explain":
            for p in ans["parts"]:
                if not p["points"] or not p["answer"].strip() or not p["approach"].strip():
                    out[i].append(f"({p['label']}) 缺少 points、answer 或 approach")
    if task == "explain" and results:
        for i, errs in katex_errors(results).items():
            out[i] += errs[:4]
    return dict(out)


# ------------------------------------------------------------ commands

def path_of(run):
    return os.path.join(RUNS, run + ".json")


def state(run):
    if os.path.exists(path_of(run)):
        return json.load(open(path_of(run), encoding="utf-8"))
    return {"task": None, "batches": [], "results": {}, "failed": {}, "problems": {}, "spent": 0}


def save(run, st):
    os.makedirs(RUNS, exist_ok=True)
    tmp = path_of(run) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=0)
    os.replace(tmp, path_of(run))


def submit(a):
    st = state(a.run)
    if st["task"] not in (None, a.task):
        sys.exit(f"{a.run} 是 {st['task']} 批次")
    st["task"] = a.task
    waiting = {q for b in st["batches"] if not b["done"] for ids in b["groups"].values() for q in ids}
    redo = set(st["problems"]) if a.retry else set()
    rows = [r for r in select(a) if r["id"] not in waiting and (r["id"] not in st["results"] or r["id"] in redo)]
    if not rows:
        print(f"没有需要提交的题(等待结果 {len(waiting)} 题)")
        return
    groups = []
    for r in rows:
        last = groups[-1] if groups else None
        if (a.task == "tag" and last and len(last) < GROUP
                and (last[0]["syllabus"], last[0]["component"]) == (r["syllabus"], r["component"])):
            last.append(r)
        else:
            groups.append([r])
    batches, size, t_in, t_out = [[]], 0, 0, 0
    done = sum(len(ids) for b in st["batches"] if b["done"] for ids in b["groups"].values())
    for g in groups:
        req, tokens = build(g, st["problems"], a)
        n = len(json.dumps(req, ensure_ascii=False).encode())
        if batches[-1] and size + n > fix_api.MAX_BYTES:
            batches.append([])
            size = 0
        batches[-1].append((req, [r["id"] for r in g]))
        size += n
        t_in += tokens
        t_out += OUTPUT_GUESS[a.task](g)
    usd = fix_api.dollars(a.model, {"input": t_in, "output": t_out, "write": 0, "read": 0})
    if done:                                   # measured in this run
        usd = st["spent"] / done * len(rows)
    print(f"{a.task} {len(rows)} 题、{len(groups)} 个请求,{a.model},effort {a.effort}:输入约 {t_in / 1000:.0f}K,"
          f"输出约 {t_out / 1000:.0f}K({'费用按本批次实测' if done else '未实测'}),估计 {usd:.2f} 美元,"
          f"每题 {usd / len(rows):.4f} 美元")
    if a.dry_run:
        return
    if usd > a.max_usd:
        sys.exit(f"估计费用超过上限 {a.max_usd:.2f},没有提交")
    api = fix_api.client(a)
    for batch in batches:
        b = api.messages.batches.create(requests=[req for req, _ in batch])
        n = sum(len(ids) for _, ids in batch)
        st["batches"].append({"id": b.id, "model": a.model, "effort": a.effort, "done": False,
                              "groups": {req["custom_id"]: ids for req, ids in batch},
                              "estimate": round(usd * n / len(rows), 4),
                              "created": datetime.datetime.now().isoformat(timespec="seconds")})
        for _, ids in batch:
            for q in ids:
                st["failed"].pop(q, None)
        save(a.run, st)
        print(f"已提交 {b.id}:{n} 题")


def collect(st, entry, api, rows):
    for res in api.messages.batches.results(entry["id"]):
        ids = entry["groups"][res.custom_id]
        kind = res.result.type
        if kind != "succeeded":
            why = kind + (f":{res.result.error.error.message}" if kind == "errored" else "")
            st["failed"].update({q: why for q in ids})
            continue
        msg = res.result.message
        u = msg.usage
        use = {"input": u.input_tokens, "output": u.output_tokens,
               "write": u.cache_creation_input_tokens or 0, "read": u.cache_read_input_tokens or 0}
        st["spent"] += fix_api.dollars(entry["model"], use)      # refused or cut-off answers are billed too
        total = st.setdefault("usage", {"input": 0, "output": 0, "write": 0, "read": 0})
        for k in use:
            total[k] += use[k]
        text = next((b.text for b in reversed(msg.content) if b.type == "text"), "")
        try:
            if msg.stop_reason != "end_turn":
                raise ValueError(msg.stop_reason)
            ans = json.loads(text)
        except ValueError as e:
            st["failed"].update({q: f"没有可用结果:{str(e)[:80]}" for q in ids})
            continue
        if st["task"] == "tag":
            got = {x["id"]: {"parts": x["parts"], "why": x["why"]} for x in ans["questions"]}
        else:
            labels = explain_batches.labels(rows[ids[0]])
            got = {ids[0]: tidy({"parts": [{"label": lab, **ans[f"part{k}"]} for k, lab in enumerate(labels, 1)]})}
        for q in ids:
            if q in got:
                st["results"][q] = got[q]
                st["problems"].pop(q, None)
            else:
                st["failed"][q] = "返回中没有这道题"


def fetch(a):
    st = state(a.run)
    if not st["batches"]:
        sys.exit("还没有提交过")
    api = fix_api.client(a) if any(not b["done"] for b in st["batches"]) else None
    until = time.time() + 60 * a.wait
    while api:
        for entry in st["batches"]:
            if entry["done"]:
                continue
            b = api.messages.batches.retrieve(entry["id"])
            if b.processing_status != "ended":
                continue
            collect(st, entry, api, {r["id"]: r for r in load({q for g in entry["groups"].values() for q in g})})
            entry["done"] = True
            save(a.run, st)
        if all(b["done"] for b in st["batches"]) or time.time() > until:
            break
        time.sleep(30)
    report(a.run, st)


def report(run, st):
    rows = {r["id"]: r for r in load(set(st["results"]))}
    st["problems"] = check(st["task"], st["results"], rows)
    save(run, st)
    waiting = sum(len(b["groups"]) for b in st["batches"] if not b["done"])
    print(f"{run}:有结果 {len(st['results'])} 题,未通过核对 {len(st['problems'])} 题,"
          f"没有结果 {len(st['failed'])} 题,等待中的请求 {waiting} 个")
    for i, lines in list(st["problems"].items())[:15]:
        print(f"  {i} " + ";".join(lines)[:220])
    for i, why in list(st["failed"].items())[:10]:
        print(f"  {i} 没有结果:{why[:160]}")
    if st["results"]:
        print(f"费用 {st['spent']:.2f} 美元,每题 {st['spent'] / len(st['results']):.4f} 美元;用量 {st.get('usage')}")


def tag_columns(r, ans, names):
    """The topic columns of one question from its parts' codes."""
    parts, by, sub, first = [], collections.Counter(), collections.Counter(), {}
    marks = {p["label"]: p["marks"] for p in json.loads(r["part_data"])["parts"]}
    for k, p in enumerate(ans["parts"]):
        sec, m = section(r["syllabus"], p["code"]), marks[p["label"]] or 0
        parts.append({"part": p["label"], "marks": marks[p["label"]], "topic": sec, "sub": p["code"]})
        by[sec] += m
        sub[p["code"]] += m
        first.setdefault(sec, k)
        first.setdefault(p["code"], k)
    # nearly every paper 5 question has uncertainty parts; it goes under the physics it is about
    main = [t for t in by if t != "1"] if r["syllabus"] == "9702" and r["component"] == "5" else []
    top = min(main or by, key=lambda t: (-by[t], first[t]))
    code = min((c for c in sub if section(r["syllabus"], c) == top), key=lambda c: (-sub[c], first[c]))
    order = [top] + sorted((t for t in by if t != top), key=lambda t: (-by[t], first[t]))
    subs = [code] + sorted((c for c in sub if c != code), key=lambda c: (-sub[c], first[c]))
    # as wph_topics.py and physics_topics.py store them: statements for WPH, sections for 9702
    shortlist = subs[:3] if r["syllabus"] == "WPH" else order[:3]
    return (top, names[r["syllabus"], top], json.dumps(shortlist), code, names[r["syllabus"], code],
            json.dumps(parts, ensure_ascii=False), ans["why"][:200])


def apply(a):
    st = state(a.run)
    rows = {r["id"]: r for r in load(set(st["results"]))}
    bad = check(st["task"], st["results"], rows)
    good = {i: v for i, v in st["results"].items() if i not in bad}
    con = db.connect()
    if st["task"] == "explain":
        upd = [(json.dumps({"parts": v["parts"]}, ensure_ascii=False), i) for i, v in good.items()]
        sql = "UPDATE questions SET explanation = ? WHERE id = ?"
    else:
        names = {}
        for syl, d in json.load(open(paths.SYLLABUS, encoding="utf-8")).items():
            for code, v in d["topics"].items():
                names[syl, code] = v["name"]
                names[syl, section(syl, code)] = v["component_name"]
        for i, fix in json.load(open(TAG_FIXES, encoding="utf-8")).items():
            if i in good:
                for part in good[i]["parts"]:
                    part["code"] = fix["codes"].get(part["label"], fix["codes"].get("*", part["code"]))
                good[i]["why"] = fix["why"]
        upd = [(*tag_columns(rows[i], v, names), i) for i, v in good.items()]
        sql = ("UPDATE questions SET topic = ?, topic_name = ?, topic_all = ?, subtopic = ?, subtopic_name = ?, "
               "topic_parts = ?, topic_note = ?, topic_source = 'model', topic_confident = 1, topic_margin = NULL "
               "WHERE id = ?")
        moved = collections.Counter((rows[u[-1]]["syllabus"], rows[u[-1]]["component"], u[0] != rows[u[-1]]["topic"]) for u in upd)
        for (syl, comp, diff), n in sorted(moved.items()):
            print(f"  {syl} {comp}:主题{'改变' if diff else '不变'} {n} 题")
    print(f"{len(upd)} 题可写入,{len(st['results']) - len(good)} 题未通过核对")
    if a.write:
        con.executemany(sql, upd)
        con.commit()
        print("已写入;主题标注之后运行 split_parts.py --write" if st["task"] == "tag" else "已写入")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("submit")
    p.add_argument("run")
    p.add_argument("--task", choices=["tag", "explain"], required=True)
    p.add_argument("--syllabus", nargs="*", choices=["9702", "WPH"])
    p.add_argument("--component", nargs="*")
    p.add_argument("--ids", nargs="*")
    p.add_argument("--ids-file")
    p.add_argument("--sample", type=int)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--skip-done", action="store_true")
    p.add_argument("--model", choices=sorted(fix_api.PRICES), default="claude-sonnet-5-6")
    p.add_argument("--effort", choices=["low", "medium", "high"], default="medium")
    p.add_argument("--max-usd", type=float, default=2.0, help="refuse above this estimate (default 2)")
    p.add_argument("--retry", action="store_true", help="also resend answers that failed the checks")
    p.add_argument("--dry-run", action="store_true", help="build and estimate only; needs no key")
    p.set_defaults(fn=submit)
    p = sub.add_parser("fetch")
    p.add_argument("run")
    p.add_argument("--wait", type=float, default=0, help="keep asking for this many minutes")
    p.set_defaults(fn=fetch)
    p = sub.add_parser("apply")
    p.add_argument("run")
    p.add_argument("--write", action="store_true")
    p.set_defaults(fn=apply)
    for p in sub.choices.values():
        p.add_argument("--ask-key", action="store_true", help="type the key in")
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()

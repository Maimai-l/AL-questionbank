"""Source material (data/sources/, index.json) page by page: `qb.py sources | source | pages`.

The same code as the source-material part of the claude.ai skill's qbank.py (repository
Maimai-l/study-plugin, shared/qbank.py), which reads the files from GitHub; here `get`
maps a path under data/ to the local file. Change the two together.
"""
import json
import os
import re
import sys


# ---- source material: notes, student books and question sheets, page by page ----

SRC_INDEX = "sources/index.json"
KINDS = {"notes": "笔记", "book": "教材", "questions": "练习题"}
SECTION_KINDS = {"chapter": "章", "section": "节", "exam_practice": "章末练习", "checkpoint": "节末练习",
                 "worked_example": "例题", "thinking_bigger": "拓展阅读", "question": "题"}
LINK = re.compile(r'(<img [^>]*src=")([^"]+)(")|(!\[[^\]]*\]\()([^)\s]+)(\))')


def load_sources(get):
    return json.load(open(get(SRC_INDEX), encoding="utf-8"))["sources"]


def find_source(get, sid):
    for e in load_sources(get):
        if e["id"] == sid:
            return e
    sys.exit(f"没有 {sid}。材料:" + " ".join(e["id"] for e in load_sources(get)))


def page_label(p):
    return f"p.{p['printed']} (PDF {p['pdf']})" if p["printed"] and p["printed"] != str(p["pdf"]) \
        else f"p.{p['pdf']}"


def where(e, no):
    """The narrowest section holding PDF page no."""
    hits = [s for s in e["sections"] if s["from"] <= no <= s["to"] and s["kind"] not in ("checkpoint", "worked_example")]
    hits.sort(key=lambda s: (s["to"] - s["from"], s["kind"] == "chapter"))
    return hits[0]["title"] if hits else ""


def pick_pages(e, pages, specs, use_pdf, section):
    """Page dicts for '32-33', '40', 'iii' (printed numbers unless use_pdf) and sections matching section."""
    want = []
    by_pdf = {p["pdf"]: p for p in pages}
    printed = {} if use_pdf else {p["printed"]: p for p in pages if p["printed"]}
    for spec in specs:
        for tok in str(spec).replace("，", ",").split(","):
            tok = tok.strip()
            if not tok:
                continue
            m = re.fullmatch(r"(\d+)\s*[-–]\s*(\d+)", tok)
            nums = range(int(m.group(1)), int(m.group(2)) + 1) if m else [tok]
            for n in nums:
                key = str(n)
                p = printed.get(key) if printed else None
                if p is None and (use_pdf or not printed or e.get("printed_offset") in (None, 0)):
                    p = by_pdf.get(int(key)) if key.isdigit() else None
                if p is None:
                    sys.exit(f"{e['id']} 没有第 {key} 页" + ("" if use_pdf else
                             "(书内页码;要按 PDF 页码取请加 --pdf)"))
                want.append(p)
    if section:
        key = section.lower()
        secs = [s for s in e["sections"] if key in f"{s['title']} {s['kind']} {SECTION_KINDS[s['kind']]}".lower()]
        if not secs:
            sys.exit(f"{e['id']} 没有名称含「{section}」的分节;python3 qbank.py source {e['id']} 列出分节")
        for s in secs:
            want += [by_pdf[n] for n in range(s["from"], s["to"] + 1)]
    seen, out = set(), []
    for p in want:
        if p["pdf"] not in seen:
            seen.add(p["pdf"]); out.append(p)
    return out


def sources_cmd(get, a):
    """List the source material, or search its page text with --text."""
    rows = [e for e in load_sources(get) if (not a.syllabus or e["exam"] == a.syllabus)]
    if a.text:
        key, hits = a.text.lower(), []
        for e in rows:
            for p in json.load(open(get(e["pages_json"]), encoding="utf-8"))["pages"]:
                i = p["text"].lower().find(key)
                if i >= 0:
                    snip = " ".join(p["text"][max(0, i - 60): i + 80].split())
                    hits.append({"id": e["id"], "pdf": p["pdf"], "printed": p["printed"],
                                 "section": where(e, p["pdf"]), "text": snip})
        if a.json:
            print(json.dumps(hits[:a.limit], ensure_ascii=False, indent=1)); return
        for h in hits[:a.limit]:
            print(f"{h['id']:34} {page_label(h):18} {h['section'][:30]:30}  …{h['text']}…")
        print(f"{len(hits)} 页含「{a.text}」" + (f",只列前 {a.limit} 页(--limit)" if len(hits) > a.limit else ""))
        return
    if a.json:
        print(json.dumps([{k: e[k] for k in ("id", "exam", "kind", "title", "pages", "file")} for e in rows],
                         ensure_ascii=False, indent=1)); return
    for e in rows:
        print(f"{e['id']:34} {e['exam']:4} {KINDS.get(e['kind'], e['kind']):4} {e['pages']:>4} 页  {e['title']}")
    print(f"{len(rows)} 份。分节:python3 qbank.py source <材料>;取页:python3 qbank.py pages <材料> 32-33")


def source_cmd(get, a):
    """The sections of one source, with their pages."""
    e = find_source(get, a.ids[0])
    secs = [s for s in e["sections"] if not a.kind or s["kind"] == a.kind]
    if a.json:
        print(json.dumps(dict(e, sections=secs), ensure_ascii=False, indent=1)); return
    print(f"=== {e['id']}  {e['title']}  {e['pages']} 页")
    if e.get("printed_offset"):
        print(f"页码为书内页码(PDF 页码 = 书内页码 + {e['printed_offset']});--pdf 改用 PDF 页码")
    for s in secs:
        a_, z = (s["printed_from"] or s["from"]), (s["printed_to"] or s["to"])
        pg = f"p.{a_}" if a_ == z else f"p.{a_}-{z}"
        indent = "" if s["kind"] in ("chapter", "question") or e["kind"] != "book" else "  "
        if s["kind"] in ("checkpoint", "worked_example"):
            indent = "    "
        extra = f"  {s['qid']}  [{s['marks'] or '?'} 分]" if s.get("qid") else ""
        print(f"{indent}{SECTION_KINDS[s['kind']]:5} {pg:12} {s['title']}{extra}")
    if e.get("no_text"):
        print(f"没有文字的页(PDF 页码):{compact(e['no_text'])};看页图")


def compact(nums):
    out, i = [], 0
    while i < len(nums):
        j = i
        while j + 1 < len(nums) and nums[j + 1] == nums[j] + 1:
            j += 1
        out.append(str(nums[i]) if i == j else f"{nums[i]}-{nums[j]}")
        i = j + 1
    return ",".join(out)


def pages_cmd(get, a, link):
    """Text and page image of the pages asked for. link(rel) is the address a reader can open."""
    if not a.ids:
        sys.exit("用法:pages <材料> 32-33 [--pdf] [--section 'Exam practice'] [--save DIR]")
    e = find_source(get, a.ids[0])
    pages = json.load(open(get(e["pages_json"]), encoding="utf-8"))["pages"]
    got = pick_pages(e, pages, a.ids[1:], a.pdf, a.section)
    if not got:
        sys.exit("要给页码或 --section。分节:python3 qbank.py source " + e["id"])
    if a.save:
        os.makedirs(os.path.join(a.save, "imgs"), exist_ok=True)

        def keep(rel):
            if "://" in rel:
                return rel
            dst = os.path.join(a.save, "imgs", rel.rsplit("/", 1)[-1])
            with open(get(rel), "rb") as f, open(dst, "wb") as g:
                g.write(f.read())
            return "imgs/" + os.path.basename(dst)
        md = []
        for p in got:
            img = f"{e['id']}_p{p['pdf']:04d}.jpg"
            with open(get(p["image"]), "rb") as f, open(os.path.join(a.save, img), "wb") as g:
                g.write(f.read())
            md.append(f"## {page_label(p)}  {where(e, p['pdf'])}\n\n![page]({img})\n\n"
                      + relink(p["text"], keep))
        name = f"{e['id']}_p{got[0]['pdf']:04d}-{got[-1]['pdf']:04d}.md"
        with open(os.path.join(a.save, name), "w", encoding="utf-8") as f:
            f.write(f"# {e['title']}\n\n" + "\n\n".join(md) + "\n")
        print(f"{os.path.join(a.save, name)}  ({len(got)} 页，页图 {e['id']}_pNNNN.jpg)")
        return
    out = [{"id": e["id"], "pdf": p["pdf"], "printed": p["printed"], "section": where(e, p["pdf"]),
            "image": link(p["image"]), "text": relink(p["text"], link)} for p in got]
    if a.json:
        print(json.dumps(out, ensure_ascii=False, indent=1)); return
    for d in out:
        print(f"=== {d['id']}  {page_label(d)}  {d['section']}\n页图: {d['image']}\n")
        print((d["text"] or "(这一页没有文字，看页图)") + "\n")


def relink(text, fn):
    def sub(m):
        if m.group(1):
            return m.group(1) + fn(m.group(2)) + m.group(3)
        return m.group(4) + fn(m.group(5)) + m.group(6)
    return LINK.sub(sub, text)

#!/usr/bin/env python3
"""Package the study plugin (skills/study/) for claude.ai.

    python3 skills/build.py            exports/study-plugin.zip

skills/study/ is the plugin as claude.ai keeps it: .claude-plugin/plugin.json, README.md and
skills/<name>/SKILL.md for index, learning-planner, after-class, chapter-tutor,
exam-paper-review and exam-bank-pipeline. The scripts in skills/shared/ (get_paper.py,
strip_watermark.py, qbank.py) go into the scripts/ of the two skills that use them. Raise
"version" in plugin.json when the plugin changes; the user uploads the zip on claude.ai.
"""
import json, os, re, sys, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from lib import paths  # noqa: E402

PLUGIN = os.path.join(HERE, "study")
SCRIPTS = {"exam-bank-pipeline": ["get_paper.py", "strip_watermark.py", "qbank.py"],
           "exam-paper-review": ["get_paper.py", "strip_watermark.py", "qbank.py"]}


def check(folder):
    text = open(os.path.join(folder, "SKILL.md"), encoding="utf-8").read()
    m = re.match(r"---\nname: \"?([\w-]+)\"?\ndescription: (.+?)\n(?:[\w-]+: .*\n)*---\n", text, re.S)
    if not m or m.group(1) != os.path.basename(folder):
        sys.exit(f"{folder}/SKILL.md 的开头要有 name 与 description")
    if len(m.group(2)) > 1024:
        sys.exit(f"{folder}: description 超过 1024 字符")


def main():
    meta = json.load(open(os.path.join(PLUGIN, ".claude-plugin", "plugin.json"), encoding="utf-8"))
    skills = sorted(os.listdir(os.path.join(PLUGIN, "skills")))
    for name in skills:
        check(os.path.join(PLUGIN, "skills", name))
    os.makedirs(paths.EXPORTS, exist_ok=True)
    out = os.path.join(paths.EXPORTS, f"{meta['name']}-plugin.zip")
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for root, dirs, files in os.walk(PLUGIN):
            dirs[:] = sorted(d for d in dirs if d != "__pycache__")
            for f in sorted(files):
                if f.endswith(".pyc") or f == ".DS_Store":
                    continue
                full = os.path.join(root, f)
                z.write(full, os.path.relpath(full, PLUGIN))
        for name, files in SCRIPTS.items():
            for f in files:
                z.write(os.path.join(HERE, "shared", f), f"skills/{name}/scripts/{f}")
    print(f"{out}  {meta['name']} {meta.get('version')}  {len(skills)} 个 skill  {os.path.getsize(out) // 1024} KB")


if __name__ == "__main__":
    main()

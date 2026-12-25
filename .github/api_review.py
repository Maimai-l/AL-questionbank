#!/usr/bin/env python3
"""The step of workflows/api-review.yml: submit the runs of api-review.json, wait, and commit their states."""
import json
import os
import shutil
import subprocess
import sys

CONFIG = json.load(open(".github/api-review.json", encoding="utf-8"))
CONFIG = CONFIG if isinstance(CONFIG, list) else [CONFIG]
TASKS = "pipeline/api_tasks.py"
TOTAL_USD = 97                   # all runs together: the monthly credit is 100 dollars (2026-12-25)


def notice(title, text):
    """An annotation on the run: the part of the output that can be read through the API."""
    text = text.strip()[-3500:].replace("%", "%25").replace("\r", "").replace("\n", "%0A")
    print(f"::notice title={title}::{text}", flush=True)


def run(title, *cmd):
    r = subprocess.run([sys.executable, *cmd], text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    print(r.stdout, flush=True)
    if title or r.returncode:
        notice(title or cmd[0], r.stdout)
    if r.returncode:
        sys.exit(r.returncode)


def kept(c):
    return f"pipeline/text/api_runs/{c['run']}.json"


def keep(c, message):
    """Commit the state (batch ids, answers, cost) to the branch that started the run."""
    if c["task"] == "review":        # fix_api.py keeps its state beside the batch files
        if not os.path.exists(f"raw/text_fix/{c['run']}/api.json"):
            return
        os.makedirs(os.path.dirname(kept(c)), exist_ok=True)
        shutil.copy(f"raw/text_fix/{c['run']}/api.json", kept(c))
    if not os.path.exists(kept(c)):
        return
    git = ["git", "-c", "user.name=github-actions[bot]",
           "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com"]
    subprocess.run([*git, "add", kept(c)], check=True)
    if subprocess.run([*git, "diff", "--cached", "--quiet"]).returncode == 0:
        return
    subprocess.run([*git, "commit", "-qm", message], check=True)
    for _ in range(4):
        # the checkout is shallow; 50 commits reach back past anything pushed meanwhile
        subprocess.run([*git, "fetch", "-q", "--depth", "50", "origin", os.environ["GITHUB_REF_NAME"]], check=True)
        subprocess.run([*git, "rebase", "-q", "FETCH_HEAD"], check=True)
        if subprocess.run([*git, "push", "-q", "origin", "HEAD:" + os.environ["GITHUB_REF_NAME"]]).returncode == 0:
            return
    sys.exit("结果没有推送成功")


def left():
    """What the total limit still allows: measured cost of finished batches, estimates of the others."""
    git = ["git", "fetch", "-q", "--depth", "1", "origin", os.environ["GITHUB_REF_NAME"]]
    subprocess.run(git, check=True)
    names = subprocess.run(["git", "ls-tree", "-r", "--name-only", "FETCH_HEAD", "pipeline/text/api_runs/"],
                           check=True, text=True, stdout=subprocess.PIPE).stdout.split()
    used = 0
    for name in names:
        st = json.loads(subprocess.run(["git", "show", f"FETCH_HEAD:{name}"], check=True,
                                       stdout=subprocess.PIPE).stdout)
        used += st.get("spent", 0) + sum(b.get("estimate", 0) for b in st["batches"] if not b["done"])
    return TOTAL_USD - used


def submit(c):
    options = ["--model", c["model"], "--effort", c["effort"], "--max-usd", str(min(c["max_usd"], left())),
               *(["--retry"] if c.get("retry") else [])]
    if c["task"] == "review":
        folder = f"raw/text_fix/{c['run']}"
        run("", "pipeline/text/fix_batches.py", "plan", "--out", c["run"], *map(str, c["plan"]))
        if os.path.exists(kept(c)):
            shutil.copy(kept(c), f"{folder}/api.json")
        run("submit", "pipeline/text/fix_api.py", "submit", folder, *options)
    else:
        run("submit", TASKS, "submit", c["run"], "--task", c["task"], *map(str, c["plan"]), *options)
    keep(c, f"API {c['run']}：已提交")


def fetch(c):
    if c["task"] == "review":
        run("fetch", "pipeline/text/fix_api.py", "fetch", f"raw/text_fix/{c['run']}", "--wait", "300")
    else:
        run("fetch", TASKS, "fetch", c["run"], "--wait", "300")
    keep(c, f"API {c['run']}：结果")


for one in CONFIG:
    one.setdefault("task", "review")
    submit(one)
for one in CONFIG:
    fetch(one)

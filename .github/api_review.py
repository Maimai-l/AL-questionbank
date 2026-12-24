#!/usr/bin/env python3
"""The review step of workflows/api-review.yml: plan, submit, wait, and commit the state."""
import json
import os
import shutil
import subprocess
import sys

CONFIG = json.load(open(".github/api-review.json", encoding="utf-8"))
NAME = CONFIG["run"]
RUN = f"raw/text_fix/{NAME}"
KEPT = f"pipeline/text/api_runs/{NAME}.json"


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


def keep(message):
    """Commit the state (batch ids, answers, cost) to the branch that started the run."""
    if not os.path.exists(f"{RUN}/api.json"):
        return
    os.makedirs(os.path.dirname(KEPT), exist_ok=True)
    shutil.copy(f"{RUN}/api.json", KEPT)
    git = ["git", "-c", "user.name=github-actions[bot]",
           "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com"]
    subprocess.run([*git, "add", KEPT], check=True)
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


run("", "pipeline/text/fix_batches.py", "plan", "--out", NAME, *map(str, CONFIG["plan"]))
if os.path.exists(KEPT):
    shutil.copy(KEPT, f"{RUN}/api.json")
run("submit", "pipeline/text/fix_api.py", "submit", RUN, "--model", CONFIG["model"], "--effort", CONFIG["effort"],
    "--max-usd", str(CONFIG["max_usd"]), *(["--retry"] if CONFIG.get("retry") else []))
keep(f"API 审校 {NAME}：已提交")
run("fetch", "pipeline/text/fix_api.py", "fetch", RUN, "--wait", "300")
keep(f"API 审校 {NAME}：结果")

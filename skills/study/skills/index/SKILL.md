---
name: index
description: Read first, before any other skill in this plugin, for any task in the user's own study (plans, classes, chapters, papers, recall, the question bank). Says which skill handles each task and where the study records live.
---

# Study index

## Where the records live

- All records are Markdown files in the private GitHub repo Maimai-l/learn-memory: add it with add_repo (push access) and clone it, or pull; commit and push what you change. Its README lists what is where.
- Student memory: `学生记忆.md` in that repo; read it in full at the start of a session. Its section 工作惯例 holds the user's standing conventions.
- Recall items and daily recall lists: the db of the 每日背诵 page, https://claude.ai/artifact/WBHKwmgyyuowYaT9zBrfHr
- Take the current state from these records, not from past chats.

## Which skill does the work

Skills in this plugin are invoked as `study:<name>`.

| Situation | Skill |
| --- | --- |
| What to learn, goals, pace, today's list, what is left today | study:learning-planner |
| A class with the teacher just ended (9709 M1, 9231 FP2 and Further Mechanics, Edexcel physics) | study:after-class |
| A chapter learned without a teacher (9618, 9709 P3 gaps): preparing it or teaching it | study:chapter-tutor |
| A full past paper done, to be marked; a practice paper to make | study:exam-paper-review |
| Questions, mark schemes, textbook chapters | study:exam-bank-pipeline, used by the others |

Load only the skill the task needs; read its body and the files it names, nothing more.

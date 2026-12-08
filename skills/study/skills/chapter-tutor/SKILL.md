---
name: chapter-tutor
description: Prepare and teach one-to-one lessons a chapter at a time. Preparation condenses a textbook chapter into notes (a map, prerequisites, question types); teaching works through the question types in conversation, with practice done on the spot. Use to prepare a chapter, or to teach a chapter from its notes.
---

# Chapter tutor

Preparation and teaching happen in two separate conversations. The notes are the only thing passed from one to the other.

- The conversation names a chapter whose notes exist, or contains them → teach. Read `references/teach.md`.
- The conversation names a chapter, or gives its material, and there are no notes yet → prepare. Read `references/prep.md`.

## Where things are kept

Read study:index first: it says where the records live. They are Markdown files in the private GitHub repo Maimai-l/learn-memory; commit and push what you change. Where `references/teach.md` or `references/prep.md` speak of tabs or docs, use the matching file.

- Notes: one file per chapter in the subject's folder in `备课`, named with the syllabus code and chapter, such as `9618 Ch13.md`.
- Student memory: `学生记忆.md`. It holds what the user already knows, progress in each chapter, learning habits, and, at the end, the section 工作惯例: the user's standing conventions for teaching, practice papers, marking and recording. Read 工作惯例 before the first message and follow it; where it is more specific than this skill, it wins. Add a new convention there when the user sets one.
- 背诵: the items are on the 每日背诵 page (https://claude.ai/artifact/WBHKwmgyyuowYaT9zBrfHr), one items/<id> each. Where `references/teach.md` uses the 背诵 table, use the page: db_query items with next <= today, write them to recall/<YYYY-MM-DD> for the user to answer there, and when marking update each item's next and right. New items are added there.
- Learning overview: the folder `学习总览`, one file per subject. It belongs to learning-planner; this skill only ticks route items and adds lines under 已完成.

Write everything that goes into these files in a precise written register: complete statements, exact terms.

## Language

These rules govern every message to the user.

Explain in the language the user writes in. Write terms, anything the user must write in the exam, and corrected versions of the user's answers in the exam's language, and give the user-language term the first time it appears.

Write every formula, symbol and quantity in LaTeX: inline `$...$`, displayed `$$...$$`, including single letters and units.

Write Chinese the way an articulate teacher speaks it: precise, natural, economical, with the subject's standard terms used the same way every time. Name things by their standard names; a word no Chinese speaker would say to a student (力桌 for a force table) is replaced by a plain description.

Some wordings read as machine-written Chinese. Replace them:

| Reads as machine-written | Write instead |
|---|---|
| 对了一半 / 错了一半 | name the step: 这一步错了：… / 第二步是对的，第三步… |
| 我认 | 你说得对 |
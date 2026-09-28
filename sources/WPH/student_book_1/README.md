# Pearson Edexcel International AS/A Level Physics Student Book 1(2026-12-02 用户提供)

| 文件 | 原文件名 | 内容 |
|---|---|---|
| (不在本目录) | PHYSICS.pdf(release book_blobs,119 MB) | 228 页扫描本，无文字层，部分页有手写批注(红笔)。Miles Hudson 著,2018 |

原件超过 GitHub 单文件 100 MB 上限，不放进 data 分支;本目录只存 150 dpi 的页图(`pages/edx_ial_phy1/p0001.jpg`…,约 44 MB)
与页文本(`edx_ial_phy1.pages.json`)。重建时把原件放到 `raw/textbooks/edx_ial_phy1_annotated.pdf`。

- 与教材页已有的 `edx_ial_phy1`(另一份扫描)是同一版本：本 PDF 页码 = 那份扫描的页码 + 1,书内页码 = 本 PDF 页码 - 12
  (前言 iii–x 为 PDF 5–12)。正文页(PDF 14–216)的文本取自教材页已校对的章节;PDF 1–13 与 217–228(封面、目录、
  Command words、Glossary、Index)为本扫描的 PaddleOCR。
- 分节(`data/sources/index.json`):14 章、45 小节(与目录页页码一致)、11 处章末 Exam practice、45 处 Checkpoint、38 处 Worked example、
  11 处 Thinking Bigger。书中没有答案。
- 取页:`python3 qb.py pages edx_ial_phy1 32-33`(书内页码;`--pdf` 用 PDF 页码;`--section "1A Exam"` 按分节取;`--save DIR` 存页图)。

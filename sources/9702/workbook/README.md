# Physics for Cambridge International AS & A Level Workbook(2026-12-11 用户提供)

| 文件 | 原文件名 | 内容 |
|---|---|---|
| (不在本目录) | Physics.workbook.2_.pdf(release book_blobs,151 MB) | 289 页扫描本，只有 27 页带文字层。David Sang、Graham Jones 著，剑桥大学出版社 2020 年版，对应 9702 的 2022 年起考纲 |

原件超过 GitHub 单文件 100 MB 上限，不放进 data 分支;本目录只存 150 dpi 的页图(`pages/cie_phy_wb/p0012.jpg`…)
与页文本(`cie_phy_wb.pages.json`,PaddleOCR)。重建时把原件放到 `raw/textbooks/cie_phy_wb.pdf`。

- 页码：书内页码 = PDF 页码 - 11(第 1 页是 PDF 第 12 页)。
- 结构：31 章，加两章实验技能(P1 在第 15、16 章之间，P2 在第 31 章之后)。每章先是不计分的 Exercise,章末是
  EXAM-STYLE QUESTIONS(灰底框，题后有 `[n]` 分值和 `[Total: n]`)。框右侧的 COMMAND WORDS、TIP 不属于题目。
- 书中没有答案。
- 入库：章末 EXAM-STYLE QUESTIONS 共 108 题，id `9702_pwb_chNN_qNN`(实验章为 `chP1`、`chP2`),
  标签「精选」「CIE Physics 练习册」,脚本 `pipeline/books/cie_workbook.py`。
- 章内 Exercise 已入库(2026-12-18):120 个 Exercise 共 529 题，id `9702_pwb_chNN_xM_qNN`(第 M 个 Exercise 的第 NN 题),
  标签另加「练习册 Exercise」;没有分值，小问不单独拆分。按题号从题库取(`qb.py show 9702_pwb_ch01_x1_q01`),也可按页阅读。
- 分节(`data/sources/index.json`):33 章、33 处章末练习、108 道题。
- 取页:`python3 qb.py pages cie_phy_wb 6-7`(书内页码;`--pdf` 用 PDF 页码;`--section "1 Kinematics"` 按分节取)。

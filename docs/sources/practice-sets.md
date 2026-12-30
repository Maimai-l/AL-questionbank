# 练习题（标签「精选」）

真题以外的练习题与真题存在同一张表里，`tags` 含「精选」与来源标签。刷题页、练习工作台与数据管理页都能按标签筛选。

| 来源 | 科目 | 题号 | 脚本（`pipeline/books/`） |
|---|---|---|---|
| Hodder Edexcel A Level Physics 1，章末练习 | WPH | `WPH_hb1_chNN_qNN` | `book_questions.py` |
| Edexcel IAL Student Book 1、2，Exam practice | WPH | `WPH_sb1_chNN_qNN`、`WPH_sb2_chNN_qNN` | `wph_exam_practice.py` |
| Kinematics 练习三份 | WPH | `WPH_kpmt_`、`WPH_ktop_`、`WPH_kmcq_` | `kinematics_questions.py` |
| Edexcel Force Questions | WPH | `WPH_frc_qNN` | `forces_questions.py` |
| PMT 专题汇编 | WPH | 沿用原真题 | `topic_questions.py` |
| CIE Mechanics 练习册 | 9709 | `9709_mwb_chNN_qNN` | `workbook_questions.py` |
| CIE FM 练习册 | 9231 | 沿用原真题；样卷为 `9231_sp20_30_qNN` | `fm_workbook.py` |
| CIE Physics 练习册 | 9702 | 章末 `9702_pwb_chNN_qNN`，Exercise `9702_pwb_chNN_xM_qNN` | `cie_workbook.py` |

题数与评分细则的情况见 [status.md](../status.md)。

## 1. 共用规则

- **原件**先放 `data/sources/<考试>/<主题>/` 并写 README.md，按 [textbooks.md](textbooks.md) 第 2 节登记。版权书籍的 PDF 放 `raw/textbooks/`。
- **去重**：新题先与库中同科目的题按词集重合度（Jaccard）比较。达到 0.5 视为同一题，只给库中的题加标签，不另存。
- **字段**：一章或一份材料当作一卷，`paper` 为 `<科目>/<章号或 series>`，`variant` 为空，`month` 为 0；
  `topic_source` 为 `book` 或 `workbook`，`topic_note` 写明出处与页码。`paper` 等于 `<科目>/<series>` 表示练习合集。
- **小问分值**：几个小问合印一个分值时，没印的记 `null`，印的那个记在最后一个小问上。没有答案的选择题 `answer` 为空，页面改为填分。
- **题图**与真题相同：150 dpi、16 级灰度；OCR 用 `ocr.py --figures` 保留插图。
- **没有评分细则**时 `ms_quality='missing'`。
- 每个脚本的 `add --write` 只替换自己来源的行，随后运行 `fix_batches.py apply --write` 重放更正，再按
  [pipeline.md](../pipeline.md) 第 2 节收尾。

OCR 会把右对齐的分值 `[n]`、`(n)` 当作页面装饰丢掉。有文字层的按文字层放回；没有文字层的在页图上找方括号。
各脚本的做法写在文件开头的说明里。

## 2. 各来源的命令与要点

### Hodder Edexcel A Level Physics 1

原件在 `Maimai-l/blender-workspace` 的 release `temp-blobs`：`as1.Edexcel.A.Level.Physics.Student.pdf`，存为 `raw/textbooks/hodder_edx_al1.pdf`。

```bash
python3 -I pipeline/books/book_questions.py extract raw/textbooks/hodder_edx_al1.pdf --book hodder_edx_al1
python3 pipeline/books/book_questions.py add --write
```

随后 OCR、`marks`（放回分值）、`apply_reocr.py --check-text`、`fixes`（套用 `hodder_edx_al1_ocr_fixes.jsonl`），完整命令见脚本开头。

- 收第 1、3–17 章的 Exam practice questions 与 Stretch and challenge，共 220 题；第 2、18、19 章没有这两节。
- 电子书把图表排在 `[Total]` 之后，因此 `[Total]` 与下一题之间的内容归前一题；写明题号的材料归它点名的题。
- 第 6 章第 3 题的选项原书印成 A、B、C、C，照印。第 11 章第 16 题没有印分值，`marks` 为空。

### Edexcel IAL Student Book 1、2 Exam practice

原件下载地址见 [textbooks.md](textbooks.md) 第 1 节，存为 `raw/textbooks/edx_ial_phy1.pdf`、`edx_ial_phy2.pdf`。以第二册为例，
第一册去掉 `--book 2`、单元改为 `1 2`：

```bash
python3 -I pipeline/books/ocr_book_pages.py ocr raw/textbooks/edx_ial_phy2.pdf ep_edx_ial_phy2 --from <页> --to <页>
python3 pipeline/fetch/fetch_pearson.py list --spec 2013
python3 pipeline/fetch/fetch_pearson.py get --spec 2013 --units 4 5 --docs qp ms
python3 -I pipeline/books/wph_exam_practice.py extract --book 2
python3 pipeline/books/wph_exam_practice.py add --book 2 --write
```

- 每节的 Exam practice 占两页，第二册 13 节共 26 页，每节各运行一次 OCR。
- 版面分析后按栏切题，从题号到「(Total for Question N = n marks)」。分值用两份 OCR 互补；仍对不上的，第二册照原页写在 `TARIFFS`，
  第一册先只记总分，审校之后由 `match` 从题干补出小问。
- 题图裁切后要确认末尾有总分行：图片之后的设问可能被切掉。
- 评分方案按题干词集的 Jaccard 相似度匹配旧规格与现行规格同单元的真题，门槛 0.6。单分选择题不匹配，因为对上题干的题选项顺序与原卷不同。
  出处写在 `topic_note`。
- `match --book N --write` 用库中的题干重新匹配，不需要教材 PDF 与 OCR。下载了更多旧卷，或发现试卷与评分方案不配套时使用。
- 旧规格同一考季有两到三套不同的卷，文件名以后缀区分：英国卷 6PH0n 从 2014 年起为 `g`（2013 年及以前没有后缀），1R 卷为 `r`，国际卷 WPH0n 没有后缀。
- 第二册第 11A 节第 5、6 题的总分行原书印错题号，文本已改正。

### Kinematics、Forces

```bash
python3 -I pipeline/books/kinematics_questions.py extract
python3 pipeline/ocr/ocr.py raw/book_questions/kinematics/ocr_input.json data/imgWPH raw/ocr/q_WPH_kin_fig.jsonl 4 --pack 10 --figures data/imgWPH/fig
python3 pipeline/books/kinematics_questions.py marks
python3 pipeline/books/kinematics_questions.py add --write
```

```bash
python3 -I pipeline/books/forces_questions.py extract
python3 pipeline/ocr/ocr.py raw/book_questions/forces/ocr_input.json data/imgWPH raw/ocr/q_WPH_frc_fig.jsonl 4 --pack 8 --figures data/imgWPH/fig
python3 pipeline/books/forces_questions.py add --write
```

- `kpmt` 31 题是剑桥 9702 卷 2 式的结构题，分值从页图上的方括号读出，漏认会使总分偏小。
- `kmcq` 56 题有答案表，按 9702 卷 1 的方式存放。
- Forces 第 8–19 题没有小问；第 20 题有小问分值，题干未按小问切开。

### PMT 专题汇编

```bash
python3 -I pipeline/books/topic_questions.py extract
python3 pipeline/books/topic_questions.py add --write
python3 pipeline/books/sources.py sections
```

- 六份共 26 题全部是库中已有的真题，只加标签：Fluids、Density and Upthrust、Hooke's Law 三份 15 题在 WPH11，
  Diffraction、Intensity of Radiation、Photons 三份 11 题在 WPH12。以后同类文件照此处理，匹配不上的才作为新题入库。
- 同一题在后来的卷中重出时，取文字最接近的一卷；文字相同时取较早的一卷。
- `add --write` 把每份的题号与题目 id 写入 `pipeline/books/tables/pmt_topics.json`，`sources.py sections` 再写入
  `data/sources/index.json`。按来源标签筛选时，`qb.py find --tag`、数据管理页、刷题页与 `/api/questions` 都按原件的题序排列；
  练习工作台的总览仍按卷分组。
- 有评分标准 PDF 的，一并放入同一目录，逐题与库中的评分细则对照。

### CIE Mechanics 练习册

原件由用户上传，存为 `raw/textbooks/cie_mech_wb.pdf`。

```bash
python3 pipeline/books/workbook_questions.py --write
python3 pipeline/books/workbook_questions.py --schemes --write
```

- 140 题是 2016–2020 年的 9709 卷 4 真题，另 5 题出自教材。`--schemes` 按出处从原卷补评分细则，每题在三种读法中取合计等于原卷分值的一种。
- 练习册可能只印原题的一部分小问，因此有 6 题的题面分值与评分细则合计不同。
- 练习册的 9 章也用作分类标准，题库 292 道 9709 卷 4 题都打了「力学 N …」标签。标签表是 `pipeline/tags/labels_mech.json`，
  结果存在 `labels_mech_result.json`；重建数据库后用 `chapter_labels.py apply pipeline/tags/labels_mech.json --saved --write` 重放。

### CIE FM 练习册

原件由用户上传，存为 `raw/textbooks/cie_fm_wb.pdf`。重建数据库后只需 `tag --saved --write` 重放标签，不需要原件。

```bash
python3 -I pipeline/books/fm_workbook.py parse
python3 pipeline/books/fm_workbook.py tag --write
```

- 67 处引用对应 62 道不同的题，标签含小节与难度，存在 `pipeline/tags/fm_workbook_result.json`。
- 其中 28 题来自 2020 年的 4 份卷，按 [caie-papers.md](caie-papers.md) 补收；6 题来自 2020 年样卷 3，各站都没有原卷，
  用 `specimen` 与 `add-specimen --write` 从练习册题图入库，没有评分细则。

### CIE Physics 练习册

原件是本仓库 release `book_blobs` 中的 `Physics.workbook.2_.pdf`，存为 `raw/textbooks/cie_phy_wb.pdf`。

```bash
python3 -I pipeline/books/ocr_book_pages.py ocr raw/textbooks/cie_phy_wb.pdf cie_phy_wb --from 1 --to 289 --chunk 73
python3 -I pipeline/books/cie_workbook.py patch-pdf
python3 -I pipeline/books/ocr_book_pages.py ocr raw/book_questions/cie_phy_wb/cie_phy_wb_patch.pdf cie_phy_wb_patch --from 1 --to 1
python3 -I pipeline/books/cie_workbook.py extract
python3 pipeline/books/cie_workbook.py add --write
python3 -I pipeline/books/cie_workbook.py extract --exercises
python3 pipeline/books/cie_workbook.py add --exercises --write
```

- 章末题 108 道，分值从页图识别，107 题的小问分值齐全；`ch27_q01` 只记总分。
- 章内 Exercise 120 个共 529 题，没有分值。Exercise 开头的说明只并入第 1 题。
- OCR 漏掉的题号与小问标号按页图和前后标号补回，手工修正写在 `EX_ADD`、`EX_FIXES`、`EX_WHOLE`。
- 考点按章对应 9702 考纲的节。

扫描页没有文字层，筛查时把题图再 OCR 一次，两次读法不一致的题才交给子 agent：

```bash
python3 -I pipeline/text/book_screen.py ocr --like '9702_pwb_%'
python3 -I pipeline/text/book_screen.py screen --like '9702_pwb_%'
python3 -I pipeline/text/book_screen.py batches --like '9702_pwb_%' --out <批次名>
```

标出的题约一半确有错误。两次 OCR 错成同一结果时查不出。小问标号或分值有误的题先改 `cie_workbook.py`，不进校对批次。

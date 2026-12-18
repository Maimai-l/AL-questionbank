## WPH14 真题第一批(2026-12-17)

- 阶段 3 按每周一批进行(约 6 个考季，从最近往前):本批 2026 年六月、一月，2025 年十月、六月、一月，2024 年十月，
  含 1A 卷共 9 份 174 题(选择题 90 道)入库，全部通过核对，题库 WPH14 现有 174 题。考官报告有 5 份(2025 年一月、六月、十月、
  十月 1A,2024 年十月)随卷复制到 `data/papers/`。
- 2025 年十月 1A 卷第 14 题：评分方案写明 14(c) 满分 2、合计 6,试卷印 3 分、合计 7;按原件记录，保留试卷分值。
- 余下 WPH14:2024 年六月、一月，2023 年十月、六月、一月，2022 年十月、六月、一月，2021 年十月、六月、一月，2020 年十月、一月
  (13 份),下周一起按批继续，之后是 WPH15、WPH16。
- 待办:2026 年一月 WPH11、WPH12 的 1A 卷评分方案里混有重复印的题干(本批已在解析时去掉),题库中这两份的 `ms_text` 尚未重写。

## PMT 真题专题汇编(2026-12-12)

- 用户提供的三份 PMT「Questions by Topic」(Fluids、Density and Upthrust、Hooke's Law and Young's Modulus)共 15 题，
  全部是题库已有的 WPH11 2019–2020 年真题，未新增题目，只给原题加了「精选」「WPH Fluids」/「WPH Materials」与文件标签；
  三份文件按页可读(`data/sources/WPH/fluids/`、`data/sources/WPH/materials/`)。

## CIE Physics 练习册：章内 Exercise 与题干校对(2026-12-18)

- 章内 Exercise 入库:120 个 Exercise 共 529 题(`9702_pwb_chNN_xM_qNN`,标签加「练习册 Exercise」),题图、OCR 题干(带插图)、
  按章的考点;没有分值，小问不单独拆分。全书现有 637 题。
- 章末 108 题修正：小问标签与分值 27 题(原来有把两个小问并成一个的),题图 6 张重切。
- 题干校对：题图再免费 OCR 一次与题干比对(`book_screen.py`),标出 180 题;Haiku 对照题图改正 68 题，其余判定原文无误。
  多数改动是删去混进题干的侧栏文字(TIP、KEY WORDS)、补回漏掉的小问标签、改正公式与表格。9 批实测共约 3M 当量(每题约 1.6 万)。
- 局限：两次 OCR 错成同一个样子时筛查查不出;未标出的 457 题没有逐题校对。书中没有答案，仍无评分方案。

## CIE Physics 练习册(2026-12-11)

- 用户在 release 上传的 9702 练习册(Sang & Jones,2020,289 页扫描，无答案)入库：33 章的章末 EXAM-STYLE QUESTIONS 共 108 题，
  题图、OCR 题干(带插图)、总分与小问分值(107 题小问齐全)、按章标注的考点，标签「精选」「CIE Physics 练习册」。
  做法见 `docs/pipeline.md`「CIE Physics 练习册」。
- 全书按页可读(`data/sources/9702/workbook/`,`qb.py pages cie_phy_wb`),章内 Exercise 没有入库。
- 题干筛查与校对、章内 Exercise 见上一节(2026-12-18);没有评分方案(书中无答案，也未与真题匹配)。

## Edexcel IAL 物理考纲与 WPH11–13 真题(2026-12-08)

按 `docs/wph-plan.md` 完成阶段 0、1、2(做法见 `docs/pipeline.md` 的「Edexcel IAL 物理真题(2026-12-08)」):

- WPH 考纲 171 条考点、16 个 CP 进 `syllabus.json`;教材 24 章与 330 道精选题标了主题与考点(规则法，考点一级只是近似)。
- 真题(2019 年一月至 2026 年六月，含 1A 卷与 2022 年一月未启用卷):WPH11 25 份 470 题、WPH12 24 份 445 题、
  WPH13 25 份 104 题入库，题图、OCR 题干(带插图)、评分方案、选择题答案、小问拆分齐全，全部通过核对。
  2026 年一月、六月官网需要登录，从 edephy.alevelclouds.com 取得 Pearson 原件;2026 年十月卷尚未公开。
- Student Book 1 的 11 章 Exam practice 共 109 题入库(`WPH_sb1_chNN_qNN`,标签「精选」「Edexcel IAL Student Book 1」),
  33 题从 2009–2012 年旧规格原卷找到评分方案。
- 单元 1–6 的试卷、评分方案与考官报告已全部下载到 `raw/wph/`(2019–2025 年 428 个、2026 年 48 个，均为原件，无第三方水印);WPH14–16 留给阶段 3。
- 校对(阶段 4):题干免费筛查标出 80 题，已用 Haiku 校对 56 题(39 题改正，实测每题约 2 万当量),WPH11 已全部校完;WPH12、WPH13 余 24 题。
  评分方案下一步先 OCR(免费)再筛查。
- 待办：tagger 复核主题与考点(估算约 225 万当量，等用户决定)。

## 原始材料按页可取(2026-12-02)

release book_blobs 的三份 PDF 已归置到 `data/sources/WPH/`(各目录有 README.md):Save My Exams 笔记两份(`fluids/`
Density/Upthrust/Viscous Drag 17 页，`work_energy/` Work/Energy/Power 20 页)与 Pearson Edexcel IAL Physics Student Book 1
扫描本(`student_book_1/`,228 页，带手写批注;原件 119 MB 超过 GitHub 单文件上限，只存 150 dpi 页图，原件留在 release)。
`pipeline/books/sources.py` 为每份材料生成页图、页文本(PaddleOCR;书的正文页取教材页已校对的 `edx_ial_phy1` 章节)与分节索引
`data/sources/index.json`;`qb.py` 与 skill 的 `qbank.py` 新增 `sources`、`source`、`pages` 三个命令，按书内页码或分节取页。

- 书的章末 Exam practice 已入库(2026-12-08,109 题，见本文件开头);Checkpoint(45 处)与笔记的 Worked Example 还没有拆成题库题目;书中没有答案。
- forces、kinematics 三份练习题 PDF 也已加入(`source` 列出每题的页码与题号);书的封面、目录、Glossary、Index 已 OCR。
  共 7 份材料，`data/sources/` 约 80 MB。kinematics_pmt_questions 有 5 页没有文字(空白或纯图页)。
- skill 已改(`qbank.py` 与 exam-bank-pipeline 的 SKILL.md),需要重新上传。

## CIE FM 练习册(2026-12-02)

「CIE 进阶数学 FM」(9231 卷 3,44 页,release book_blobs 的 FM._._.logo.pdf)67 处引用、62 道不同的题，按 13 个小节与难度打标签
(「精选」「CIE FM 练习册」「FM 1.1 Motion in the vertical plane」「难度 较难」),标签存于 `pipeline/tags/fm_workbook_result.json`。
为它补入 2020 年 4 份卷(s20_31、s20_33、w20_31、w20_32,28 题，有评分细则，题干与评分细则已 OCR)与 2020 年样卷 3 的 6 题
(9231_sp20_30_qNN,样卷各站都没有，取练习册题图，无评分细则，分值可能不全)。`pipeline/books/fm_workbook.py`。

# 下一步(2026-12-02 汇总，接手时先看)

按用户的安排排列。标「等用户」的不要自行启动。

1. **Edexcel IAL 物理(WPH)**:阶段 0、1、2 已完成(2026-12-08)。阶段 3(WPH14–16 与 Book 2 Exam practice)
   每周一批(约 6 个考季),2026-12-17 完成 WPH14 第一批;WPH14 争取在一月初前做完，，沿用 `wph_papers.py`(`qb.py` 记单元 4、5 总分 90、单元 6 总分 50);tagger 复核与阶段 4 审校的额度等用户决定(`docs/wph-plan.md` §5、§6)。
2. **9702 带图题补插图**(已承诺，未做):用 `ocr.py --figures` 只取 OCR 切出的插图替换题干里的 `[DIAGRAM]`(约 1271 题),
   已有文字不动，已审校的 100 题不动。PaddleOCR 免费，不占 Claude 额度。做完后再继续审校，可减少子 agent 写图示的输出。
3. **9702 审校**(等用户定额度):剩卷 2/4/5 的 27 道 partial(约 2 批)与其余 675 题(约 34 批),卷 1 的 22 道 partial。
   `9702_s26_52_q01`、`9702_s26_54_q01` 的评分细则未分行，审校时重写。
4. **9702 其他**:22 题 KaTeX 无法渲染(`latex_fix_batches.py`,约 3 批);主题准确率约 86%,需要时用 tagger 复核。
5. **精选题**:Kinematics 的 WPH_kpmt 是 CIE 9702 卷 2 式题，原卷未认出(题库 9702 只有 2021 年起);需要时可像力学练习册那样
   下载早年 9702 原卷按文字匹配补评分细则。Hodder、ktop、frc 原件没有答案。
6. **skill**:study 插件 2026-12-11 迁出到私有仓库 Maimai-l/study-plugin(连同历史),本仓库不再存放插件。

## Forces 练习题(2026-11-26)

`data/sources/WPH/forces/forces_1_3_2.pdf`(旧版 Edexcel「Force Questions」第 8–23 题)已入库为 WPH_frc_q08–q23,
16 题、124 分，标签「精选」「WPH Forces」;15 题带插图，没有评分细则。`pipeline/books/forces_questions.py`。

# 数据现状与待办(2026-11-25)

## 精选题:Hodder Edexcel A Level Physics 1(2026-11-19 加入)

Hodder 版 Edexcel A Level Physics Student Book 1(英国 9PH0 Year 1)16 章的章末 Exam practice(202 题)与
Stretch and challenge(18 题)共 220 题进了题库:syllabus `WPH`,`tags` 为 `["精选", "Hodder Edexcel A Level Physics 1"]`,
一章一「卷」(`component` 为章号)。题图在 `data/imgWPH/`,题干已 OCR 成 LaTeX 并保留插图(`data/imgWPH/fig/`,102 张;
220 题 ok,10 题对照题图核对过),
`part_data` 已切。书中没有答案，所以没有评分细则(`ms_quality='missing'`),也没有选择题答案;主题为空，等 WPH 考纲。
标签机制(`questions.tags`)与各页面的标签筛选见 `docs/pipeline.md` 的「精选题:Hodder Edexcel A Level Physics 1」。

- 待办:WPH 考纲加入后给这些题打主题(现在 `topic_note` 写着「按教材章节分组」)。
- 待办(可选):自己写参考答案或评分要点;5 道题引用前面的题(如第 8 章第 15 题要用第 3 题的数据表),题图里没有被引用的题。

## Kinematics 练习题(2026-11-25 入库)

`data/sources/WPH/kinematics/` 的 3 份 Edexcel IAL 物理 Kinematics 练习 PDF 已切题入库，共 94 题(syllabus `WPH`,标签「精选」
「WPH Kinematics」加来源标签):PMT 扫描汇编 31 题(`WPH_kpmt_q01`–`q31`)、PMT Questions by Topic 7 题(`WPH_ktop_q01`–`q07`,
与前者没有重复)、选择题 56 题(`WPH_kmcq_q01`–`q56`,2002–2010 年考季，答案取文末答案表，刷题页可判对错)。题图在
`data/imgWPH/`,题干为 OCR(插图 142 张),小问已切。做法见 `docs/pipeline.md` 的「Kinematics 练习题(2026-11-25)」。

- 前两份没有评分细则(`ms_quality='missing'`);ktop 的 4 道选择题没有答案。
- kpmt 的分值是从题图里找方括号读出来的(OCR 丢掉了右对齐的 [n]),没有原卷可对，可能偏小;第 30、31 题没拆小问。
- kpmt 是剑桥 9702 卷 2 式结构题，原卷没有认出，`topic` 为空。

## Edexcel IAL 物理教材(2026-11-18 加入)

Pearson Edexcel International A Level Physics(WPH)Student Book 1(`edx_ial_phy1`,14 章)与 Book 2(`edx_ial_phy2`,
15 章)已 OCR 成带插图、公式为 LaTeX 的 Markdown,进了教材页与 chapters 表(syllabus 为 WPH,主题等考纲字段为空)。
题库里没有 Edexcel 的考纲和试卷。做法与已知的识别问题见 `docs/pipeline.md` 的「Edexcel 物理教材(2026-11)」;
有公式的 304 页已由 Haiku 子 agent 对照原页校对(2026-11-18),310 处改正记在 `pipeline/books/book_fixes.jsonl`,教材页 KaTeX 无报错。没有公式的 115 页未校对。

## 9709 卷 4 力学章节标签(2026-11-23)

练习册本身的 145 题(140 道 2016–2020 年卷 4 真题、5 道教材练习)已入库：`9709_mwb_ch05_q03` 这样的题号，题图从练习册裁出，
题干为 OCR(插图在 img9709/fig/),标签「精选」「CIE Mechanics 练习册」与所在章节，主题按章节对应考纲。
评分细则(2026-11-23)按出处从 31 份原卷补上:140 道真题中 139 题有评分细则，133 题合计与原卷分值一致;分值改用原卷的。
没有评分细则的:9709_mwb_ch06_q20(w19_43 第 6 题，评分细则切不出)与第 2 章 5 道教材练习。合计不一致的 6 题多是练习册只截了
原题的几个小问(评分细则是整题的)。原卷 PDF 在 raw/mwb_papers(不在 data/)。
292 道卷 4 题按「CIE Mechanics 练习册」的 9 章打了标签(`力学 1 Velocity and acceleration` 等，可多个，主章节在前),
刷题页可按标签筛选。练习册题测试主章节准确率 91%。做法见 `docs/pipeline.md` 的「力学章节标签」。

## 9702 物理(2026-11-14 加入)

卷 1、2、4、5,2021–2026 年 168 份试卷、2482 题(卷 1 选择题 1680 题、卷 2 281 题、卷 4 437 题、卷 5 84 题),
题图、原卷 PDF、评分细则、主题(按节)与按小问拆分的数据都已入库;物理教材 26 章已入教材页。做法见
`docs/pipeline.md` 的「新增 9702 物理」。OCR 已做:2423 题题干与 759 题评分细则为 LaTeX(含下面审校写入的)。下面几项还没做完:

- **对照原卷审校只做了 100 题(2026-11-14)。** 用 `fix_batches.py`,Haiku 子 agent,每批 20 题(批次大小实验见
  `docs/pipeline.md`):批次实验的 40 题与 `raw/text_fix/9702-r1/` 的 3 批 60 题，都是卷 2/4/5 中题干只有文本层
  (partial)的题。9702 的审校结果写入 `question_latex`、`ms_latex`,文本层留在 `question_text`、`ms_text`。
  还剩：卷 2/4/5 的 27 道 partial 题(约 2 批)与其余 675 题(约 34 批);卷 1 的 22 道 partial 选择题。
  子 agent 报告的「原卷印错」要逐条核对原页：第 1 批报告的 3 处只有 9702_m26_52_q02 的 261²(应为 261^n)属实，
  另两处是 OCR 读坏。
- **22 题公式 KaTeX 无法渲染**(`check_latex.py`),用 `latex_fix_batches.py` 对照原页更正(约 3 批)。
- 2021 年卷 4 有 14 道旧考纲题(通信、电子学),主题置空。
- **主题准确率约 86%。** 人工抽查 100 题 86 题节号正确，错的多是两节交界的题(驻波与波、功与动量、电路与电流)。
  需要更准时用 `tag_batches.py` 交给 tagger 子 agent 复核。
- `9702_s26_ms_21` 三个站点都没有，该卷 5 题没有评分细则。`9702_s26_52_q01`、`9702_s26_54_q01` 的评分细则仍是
  未分行的文本层，审校时一并重写。其余卷 2/4/5 题的评分码合计都与题面分值一致(`check_scheme_rows`)。
- 卷 2、4 的任务类型(`part_data` 的 task)沿用数学的分类(find / explain / prove / sketch / other)。

## 已完成

剑桥三门考试(9618、9709、9231)的题干与评分细则已全部对照原卷核对:

| 工作 | 范围 | 结果 |
|---|---|---|
| 全量审校 | 409 批,4041 题 | 题干改 3688 题,评分细则改 3880 题 |
| 图示复核(重点) | 492 题:全部评分细则草图与带近似读数的题干图 | 211 题有更正 |
| 图示复核(其余) | 476 题:其余题干图示 | 41 题有更正 |
| 原卷错误更正 | 92 题:上一轮按原页保留的印刷错误 | 73 处改为正确写法 |

规则以正确为准:原卷印错的地方改为正确写法,依据写在 `pipeline/text/text_fixes.jsonl` 各行的 `why`
里(见 `pipeline/text/fix_batches.py` 的「原卷本身的错误」一节)。更正全部记在 `text_fixes.jsonl`,
写回数据库后已同步到 data 分支。

## 待办

按优先级排列。

### 0. 9618 详解

970 题中 968 题有详解(2026-10-03):卷 1–3 的 874 题已对照审校后的评分细则复核(`--recheck`),
卷 4 新写 94 题,小问标签与 `part_data` 全部一致。

- 缺 2 题:9618_w25_41_q03、9618_w25_42_q01(卷 4 批次 046 没有交回)。补做:
  `explain_batches.py plan --out DIR --syllabus 9618 --components 4 --skip-done`,交给 explainer,再 `apply`、`write --write`。
- 卷 4 原卷评分细则有几处示例代码本身有错,详解按正确写法写并在 pitfalls 中说明,评分细则文本未改:
  s23_42_q01 c 冒泡循环上界、s22_43_q03 c 回绕条件、s22_41_q03 b NumberItems 应为 BYREF、
  s21_43_q01 d(i) addNode 顺序、s21_42/43_q03 b "4 elements"、s24_43_q01 冒泡与二分查找、
  s24_42_q03 c(i) 插入排序、w21_41 q03 缩进、w22_41 q01/q02 循环范围;
  w21_41_q02、w21_42_q02 的 (e) 细则分值合计 9,题面为 8。
- 9709、9231 不做详解(用户决定)。`raw/explain_9709`、`raw/explain_9231` 各有 1 批试做,未写入。

### 1. 入学考已归档

TMUA、TSA、BMAT 于 2026-11-14 从题库移出(用户决定不再使用),原来的第 1–4 项(BMAT 共用材料、TMUA 整体核对、
应用抽查改正、再次抽查)不再处理，原文见 `attic/admissions/docs/` 与 `archive-admissions` 分支。

### 2. 需要人看一眼的更正

- 9618_w24_23_q04:评分细则备选代码原本有逻辑错误,子 agent 改了代码结构(内层循环前先置 FALSE、删去 ELSE)。
- 9709_w22_31_q05:评分细则中未定义的 `v` 改成了 `u²/w`,属于记号更正。
- 9709_s26_52_q04:评分细则保留了原页的 `(M1`、`B1)` 括号写法,与其他题去掉括号的做法不一致。

## 继续工作的步骤

```
python3 sync.py pull                                   # 取回 data/
python3 pipeline/text/fix_batches.py plan ...          # 生成批次,交给子 agent
python3 pipeline/text/fix_batches.py verify <结果>      # 子 agent 自查
python3 pipeline/text/fix_batches.py apply --write     # 写回,记入 text_fixes.jsonl
python3 pipeline/text/split_parts.py --write
python3 pipeline/text/check_latex.py
python3 pipeline/export/build_site.py
python3 sync.py push -m "<说明>"
```

然后提交 `pipeline/text/text_fixes.jsonl`。

## 不在仓库里的内容

云端沙盒中还有 `raw/`(约 1.7 GB)与 `exports/`(约 460 MB),按约定不进仓库,容器回收后会消失:

| 内容 | 位置 | 丢失后的影响 |
|---|---|---|
| 原卷与评分细则 PDF | `raw/pdf`、`raw/ms`、`raw/bank` | 无:已复制到 data 分支的 `papers/` |
| 入学考逐页 OCR | `raw/bank_ocr`(574 MB) | 只有从头重新切分入学考时才需要,可用 `ocr_bank.py` 重新识别(要调用 OCR 接口) |
| 审校批次与子 agent 结果 | `raw/text_fix`、`raw/latex_fix` 等 | 无:通过检查的更正都记在 `text_fixes.jsonl`、`ms_fixes.jsonl` |
| 9618 详解批次 | `raw/explain_9618` | 无:结果已写入数据库(data 分支);重做时重新生成批次 |
| 入学考抽查批次 | `raw/adm_check` | 无:结果存在 `spot_check_results.json` |
| 导出 ZIP | `exports/` | 无:由 `pipeline/export/` 的脚本重新生成 |
| 教材与练习册 PDF | `raw/textbooks/`(edx_ial_phy1/2、hodder_edx_al1、cie_mech_wb、9702 等) | Edexcel 教材与 Hodder 书在 release(Maimai-l/blender-workspace 的 temp-blobs,见 `docs/pipeline.md`);力学练习册是用户上传的，重做时要请用户再给 |
| 教材 OCR 页与校对批次 | `raw/book_ocr/`、`raw/book_proof/` | 无:章节在 data 分支，校对改正记在 `pipeline/books/book_fixes.jsonl`,可重放 |
| 力学练习册的原卷 | `raw/mwb_papers/`(2016–2020 年 31 份 qp/ms) | 无:用 study-plugin 的 `shared/get_paper.py` 重新下载;评分细则已写入数据库 |
| 分类与 OCR 缓存 | `raw/labels/`、`raw/ocr/` | 无:标签存在 `pipeline/tags/labels_mech_result.json`;OCR 结果已写入数据库 |

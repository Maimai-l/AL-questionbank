> 归档文档，内容停留在当时的状态，只供查证。现行说明见 docs/sources/wph-papers.md。

# Edexcel IAL 物理(WPH)题库构建计划

2026-12-08 制定。目标：把 Pearson Edexcel International AS/A Level Physics(规格 XPH11 / YPH11,2018 版，Issue 3)
六个单元的真题与评分方案按 CAIE 四科的标准入库，供刷题页、练习工作台、`qb.py` / `qbank.py`、组卷与 exam-paper-review 批改使用。
现有 WPH 内容：两本教材(教材页 29 章)、7 份按页可取的原始材料(`data/sources/`)、330 道精选题(Hodder 220、Kinematics 94、
Forces 16;均无主题，多数无评分方案)。没有考纲，也没有真题。

## 1. 依据

| 项目 | 内容 | 出处 |
|---|---|---|
| 考纲 | Issue 3(2021-07),87 页;考点 1–171 全书连续编号;CORE PRACTICAL 1–16 | 规格 PDF(qualifications.pearson.com),2026-12-08 下载核对 |
| 单元 | WPH11 Mechanics and Materials、WPH12 Waves and Electricity:各 80 分、1 小时 30 分;WPH13、WPH16 实验技能：各 50 分、1 小时 20 分;WPH14 Further Mechanics, Fields and Particles、WPH15 Thermodynamics, Radiation, Oscillations and Cosmology:各 90 分、1 小时 45 分 | 规格各单元的 Assessment information |
| 内容主题 | 1.3 Mechanics、1.4 Materials、2.3 Waves and Particle Nature of Light、2.4 Electric Circuits、4.3 Further Mechanics、4.4 Electric and Magnetic Fields、4.5 Nuclear and Particle Physics、5.3 Thermodynamics、5.4 Nuclear Decay、5.5 Oscillations、5.6 Astrophysics and Cosmology;实验单元为 3.3–3.5、6.3–6.5(Planning、Implementation and measurements、Analysis / Processing results) | 规格目录 |
| 考季 | 每年一月、六月、十月。首考：WPH11 2019 年一月;WPH12/13 2019 年六月;WPH14 2020 年一月;WPH15/16 2020 年六月(该季因疫情取消) | 规格 First assessment |
| 卷量 | 2026-12-08 实测(Pearson 检索服务，规格代码 ial18-physics):试卷 125 份(WPH11 23、WPH12 22、WPH13 22、WPH14 20、WPH15 19、WPH16 19,2019 年一月至 2026 年十月),评分方案 119 份(2026 年十月季尚未发布);另有考官报告 130 份、改编版试卷(modified papers,ZIP)17 份。估计约 1700 题(理论卷每份约 18–19 题，实验卷约 5 题)。文件标有 `secure-content/silver`,但不登录也能下载 | `l639t95u5a-dsn.algolia.net` 查询、`qualifications.pearson.com` 下载 |
| 考试日期(2027 年夏) | WPH11 5 月 7 日;WPH12 5 月 12 日;WPH13 5 月 19 日;WPH14 5 月 28 日;WPH15 6 月 3 日;WPH16 6 月 8 日。学习顺序 Unit 1 → 2 → 4 → 5,实验单元随对应单元学 | learn-memory「学习总览/物理 IAL.md」 |

## 2. 数据设计(技术决定)

- **科目与题号。** 沿用 `syllabus = 'WPH'`。真题题号 `WPH_<季><年>_<单元>_q<NN>`,季为 `j`(一月)、`s`(六月)、`o`(十月),
  例：`WPH_j23_11_q05`。`component` 为单元号 `1`–`6`,`component_name` 为单元名，`series` 为季。原卷与评分方案存
  `data/papers/WPH_j23_qp_11.pdf`、`WPH_j23_ms_11.pdf`,与 CAIE 的命名一致，现有页面与导出不必区分。真题不带「精选」标签;
  `qb.py` 的科目名由「Edexcel Physics (textbook, 精选)」改为「Edexcel IAL Physics」。
- **主题。** `syllabus.json` 加 WPH:`topic` 为上表的内容主题(如 1.3),`subtopic` 为考点号 1–171;实验单元按 CP1–CP16 与
  实验技能小节标注。教材两本的章与 `data/sources/index.json` 的分节对应到主题，`qbank.py chapter --syllabus WPH --topic 1.3` 可用。
- **选择题。** 按 9702 卷 1 的存法：`qtype='mcq'`、`options`、`answer`(取评分方案开头的答案)。理论卷每份前 10 题为选择题。
- **评分方案。** Edexcel 评分方案是表格(Question Number / Answer / Additional guidance / Mark),入库时转成每行一个得分点
  (`11(a)  … (1)`),保留 Additional guidance;每题合计应等于试卷上的「Total for Question N = n marks」。
- **题图与文本。** 与 9702 相同：150 dpi、16 级灰度的整题题图为准;题干与评分方案用 PaddleOCR 转 LaTeX,`--figures` 保留插图，
  不写 `[DIAGRAM]`;`split_parts.py` 按小问拆分。
- **分数线。** 各考季的分数线 PDF 一并存入，供 exam-paper-review 判断 A 线。
- **考官报告。** 原卷 PDF 一并存，暂不拆题(阶段 4)。

## 3. 校验(不变量)

| 不变量 | 违反时说明 |
|---|---|
| 每份卷各题分值之和 = 80 / 50 / 90(按单元) | 有题切丢或重复 |
| 每题评分方案合计 = 「Total for Question N = n marks」 | 评分方案行切错或漏行 |
| 理论卷选择题 10 题，题号连续，答案字母属于 A–D | 题号偏移，后面的答案全部错位 |
| 「the diagram / the graph」类题干有插图 | 图被分到相邻的题 |
| OCR 页数 = PDF 页数 | 结果解析错误 |
| 清单中的每个考季 × 单元都有试卷与评分方案，或写明缺失原因 | 收集遗漏 |
| CAIE 四科与已有 330 道精选题的行与备份逐行一致 | 新科目改坏了旧数据 |

## 4. 阶段

### 阶段 0:考纲与清单(不需要真题)

1. 解析规格 PDF,生成 WPH 的 11 个内容主题、171 条考点、16 个 core practical 与实验技能小节，写入 `syllabus.json`;
   核对考点总数为 171、CP 为 16。
2. 两本教材的章与小节对应到主题，写入 chapters 表与 `data/sources/index.json`。
3. 330 道精选题由 tagger 子 agent(Haiku,每批 20 题)补主题与考点。
4. 生成真题清单(单元 × 考季，应有的试卷、评分方案、分数线、考官报告),作为收集与核对的依据。

### 阶段 1:WPH11(Unit 1,正在学，5 月 7 日考)

1. 试做一份(2023 年一月):切题、题图、评分方案转行、选择题答案、OCR、拆小问，全部校验通过后再批量处理。
2. 其余约 21 份照同一流程处理;主题先按考点关键词与教材章节规则标注，拿不准的交给 tagger 复核。
3. 课本 Book 1 的章末 Exam practice(11 处)拆成题，按文字与真题匹配：能对上原卷的题取原卷评分方案(与 CIE 力学练习册、
   FM 练习册的做法相同),对不上的标「无评分方案」。用户的作业多出自这里，补上评分方案后可以直接批改。
4. 页面与工具：刷题页、练习工作台、数据管理页、`qb.py`、`qbank.py paper WPH_j23_11` 可用;`tests/` 补 WPH 真题的流程;
   重建两个 skill。
5. 交付后可用于 Unit 1 的作业卷、模拟卷与 exam-paper-review 批改。

### 进度(2026-12-08)

阶段 0 与阶段 1 已完成，做法与核对结果见 `docs/pipeline.md` 的「Edexcel IAL 物理真题(2026-12-08)」。

- 考纲：171 条考点、16 个 CP 进 `syllabus.json`(`pipeline/tags/syllabus_wph.py`)。
- 教材 24 章写入主题与主考点;精选题(330 题)与真题按 TF-IDF 规则标主题与考点(`pipeline/tags/wph_topics.py`)。
  主题(1.3、1.4 等)由单元或章节决定，基本可靠;考点一级只是近似，抽查有明显错配。tagger 复核尚未运行(估算见 §5)。
- 清单：`python3 pipeline/fetch/fetch_pearson.py table`。2026 年各考季需要登录，下载不到。
- WPH11:2019 年一月至 2025 年十月共 21 份(含 2025 年十月 1A 卷)393 题入库，全部通过总分、小问分值、评分方案合计、
  选择题答案的核对;题干 OCR 带插图。
- Book 1 Exam practice:11 章 109 题入库(`WPH_sb1_chNN_qNN`)。按文字匹配 2009–2025 年 Unit 1、2 的新旧规格真题，
  33 道多分题找到原卷评分方案(其中 31 题分值与原卷一致);单分选择题不匹配(选项顺序与原卷不同)。

- WPH12、WPH13(阶段 2,2026-12-08 完成):WPH12 20 份 367 题，WPH13 21 份 88 题入库，全部通过同样的核对;
  新遇到的版式差异(小问标号写法、灰色分值、带星号的 Total 等)已在 `wph_papers.py` 处理，见 `docs/pipeline.md`。
  真题合计 WPH11–13 共 848 题，题库 WPH 总计 1287 题(含精选)。
- 下载：单元 1–6 的 2019–2025 年试卷、评分方案与考官报告已全部下载(428 个文件);2026 年一月、六月从镜像站取得(48 个，见 `docs/network.md`),
  WPH11–13 已入库：合计 WPH11 470 题、WPH12 445 题、WPH13 104 题。

### 阶段 2:WPH12、WPH13(已完成)

沿用阶段 1 的脚本。WPH13 是笔试形式的实验卷，题目以设计实验、读表、作图、不确定度为主，评分方案中的作图点需要对照原卷看;
主题按 core practical 标注。在用户开始学 Unit 2 之前完成。

### 阶段 3:WPH14、WPH15、WPH16

同上，Book 2 的 Exam practice 一并处理。在用户开始学 Unit 4 之前完成。

进度：按用户安排每周一批(约 6 个考季，qp + ms,有考官报告一并复制),单元内从最近的考季往前，顺序 WPH14 → WPH15 → WPH16。
- 2026-12-17 第一批:WPH14 2026 年六月、一月，2025 年十月、六月、一月，2024 年十月(含 1A 卷)9 份 174 题。

### 阶段 4(按额度决定，可选)

- 对照原卷校对题干与评分方案文本。题图是原卷裁切的，页面上看到的题目不会错;要校对的是供检索、批改与导出用的文字。
  WPH 的原卷有原生文字层，所以先用程序筛查，只把筛出的题交给子 agent(2026-12-08 定):
  1. **题干筛查(免费)**:文字层每行(3 个词以上，去掉插图标注、答题横线行、Total 行)须在 OCR 文本中连续出现(只比字母数字)。
     原型在 1019 道真题上标出约 205 题(20%),其中约一半是插图里的标注，其余是真问题，例如 2023 年十月 WPH11 第 2 题
     选项 A「kg m s⁻¹」被读成「kg·m⁻¹」(正确答案因此错了),2025 年十月 WPH11 第 14 题「kg m s⁻¹」漏了 s。
     做成脚本时用原卷的插图位置排除标注行;只差纯文字或简单单位的行由程序按文字层改正。
  2. **评分方案(免费)**:文字层的字词是准的，问题在公式被拉平(分式、根号)。对评分方案页做 PaddleOCR 得到 `ms_latex`,
     再按第 1 步的方法与文字层比对。
  3. **子 agent(Haiku,每批 20 题)**:只处理前两步剩下的题，给出题图、文字层中对不上的行与当前文本，写回改正后的文本。
     估计每题约 4 万当量(比 9702 的整题重写 7.2 万少，因为只看对不上的行),约 200 题约 800 万;对照全部 1019 题逐题审校约 7300 万。
     结果先 verify,再抽查约 5%;报告的「原卷印错」逐条对照原页。
  第 1、2 步不占额度，随时可做;第 3 步等用户确定额度。

  **进度(2026-12-08)**:
  - 第 1 步已做(`pipeline/text/wph_screen.py screen`):正文行按原卷的排版列判定，插图标注不算;选择题选项按
    「字母 + 内容」比对。WPH11–13 的 1019 道真题中 80 题共 118 行对不上(原型的 205 题多为插图标注，已排除)。
  - 第 3 步试跑 2 批 40 题(`raw/text_fix/wph-q1/`):29 题有改动，11 题判为无误(文字层拆散分式造成的误报)。
    按子 agent 记录的用量：第 1 批 48.6 万当量，第 2 批 32.2 万，合计 81 万，平均每题约 2 万(估计时按 4 万)。
    抽查 6 题，5 题正确;1 题把「Fy sinθ」改成了下标「F_y sinθ」,已手改。改动经 verify 后写入 `text_fixes.jsonl`。
  - 额度：两批前后 5 小时窗口从 21% 到 22%,7 天额度保持 5%(会话的 rate_limit_event,精度 1%)。
  - 2026-12-09:WPH11 余下 16 题一批(`raw/text_fix/wph-q2/`),28.6 万当量，10 题改正。WPH11 筛出的 35 题全部校完(24 题改正)。
    其中 2025 年十月 1A 卷第 7 题的 OCR 缓存是旧裁图(另一题)的结果，已删去缓存重新 OCR;全库按文字层词覆盖率查过，只有这一题。
  - 剩余 WPH12 20 题、WPH13 4 题，约 50 万当量。评分方案先做第 2 步(OCR,免费;试验 7 题，分式、表格读得完整),
    再按同样方法筛查，筛出的题另估用量。
- 考官报告按题摘取常见失分，供批改与讲解参考。
- 旧考纲(WPH01–06,2014–2018)只作为精选补充，不与新考纲真题混排。

## 5. 用量估计

按以往实测折算(输入 token 当量：输入 1、写缓存 1.25、读缓存 0.1、输出 5)。

| 工作 | 执行者 | 估计 |
|---|---|---|
| 阶段 0–3 的脚本与入库 | 主会话(Opus) | 阶段 0+1 约一个会话;阶段 2、3 多为复用脚本，各约半个会话 |
| OCR | PaddleOCR | 不占 Claude 额度;约 5000 页，后台运行数小时 |
| 主题复核 | tagger(Haiku) | 每题约 2.7k(力学章节标签实测 292 题约 80 万);真题与精选题共约 2000 题，约 550 万 |
| 对照原卷审校(阶段 4) | Haiku | 每题约 7.2 万(9702 批次实验,20 题一批);Unit 1 约 400 题约 2900 万，六单元约 1.2 亿 |

## 6. 需要用户决定的事项

1. **开始时间。** 建议现在开始阶段 0 与阶段 1(Unit 1 正在学，5 月 7 日考)。
2. **真题来源(已解决，2026-12-08)。** 环境已放行 `l639t95u5a-dsn.algolia.net`。脚本用 Pearson 检索页内置的公开只读 key 按
   规格代码 `ial18-physics` 与 `Category/Exam-materials` 列出全部文件(445 个),从 `qualifications.pearson.com` 下载。
   文件名形如 `wph11-01-que-20230111.pdf`(试卷)、`wph11-01-rms-20220818.pdf`(评分方案)。
3. **阶段 4 的审校额度。** 默认不做;需要时可先做 Unit 1。
4. **旧考纲试卷。** 默认不入库。WPH01、WPH02(2009–2019)已下载到 `raw/wph/`,只用于给课本练习题找原卷评分方案。
5. **tagger 复核主题与考点。** WPH 现有 832 题，按每题约 2.7k 当量估计约 225 万;只复核真题(393 题)约 106 万。等用户决定。

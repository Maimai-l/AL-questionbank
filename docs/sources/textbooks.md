# 教材与按页可取的原始材料

## 1. 教材正文

章节是 Markdown，在 `data/books/<书>/`，索引在 `chapters` 表，教材页与章节包使用。

| 书 id | 教材 | 章 | 文字来源 |
|---|---|---:|---|
| `9709_p1`、`9709_p23`、`9709_p4`、`9709_p5` | 剑桥 9709 教材 | 37 | OCR |
| `9231` | 剑桥 9231 教材 | 24 | OCR |
| `9618` | 剑桥 9618 教材 | 20 | OCR |
| `9702` | Crundell & Goodwin 物理，第 3 版 | 26 | PDF 文字层 |
| `edx_ial_phy1` | Edexcel IAL Physics Student Book 1 | 14 | OCR，已对照原页校对有公式的页 |
| `edx_ial_phy2` | Edexcel IAL Physics Student Book 2 | 15 | 同上 |

Edexcel 两册的 PDF 在 `Maimai-l/blender-workspace` 仓库的 release `temp-blobs`：Book 1 为
`edexcel-international-a-level-physics-student-book-.pdf.zip`，Book 2 为 `physics2.zip`。

### 路线一：OCR

```bash
python3 -I pipeline/books/ocr_book_pages.py ocr raw/textbooks/<书>.pdf <书> --from <页> --to <页> --chunk 70
python3 -I pipeline/books/split_chapters.py raw/textbooks/<书>.pdf raw/book_ocr/<书>/pages data/books/<书> --prefix <书> [--table pipeline/books/tables/<书>.json]
python3 pipeline/books/chapters.py index data/caie.db data/books/<书> --syllabus <科目> [--components 2,3] [--no-topics]
```

- `ocr_book_pages.py` 把页码范围切成不超过 `--chunk` 页的子 PDF 分别提交，页文件与插图按 PDF 页码命名。
  接口原始返回存为 `_raw.jsonl`，应当保留：`pages` 子命令可以由它重建页文件，不再调用接口。
- PDF 书签可用时按书签切章；不可用时按目录页手工写章节表 `pipeline/books/tables/<书>.json`。
- 节标题有时被识别为页眉而丢失，`--keep-header <正则>` 把匹配的行放回页首。Edexcel 两册用的规则是
  `^(\d{1,2}[A-D] )?[1-9] [A-Z][^.]*$` 与 `^(\d{1,2}[A-D] )?(THINKING BIGGER|EXAM PRACTICE)$`。
- `--strip <正则>` 去掉逐页的水印文字。
- 9709 各书必须带 `--components`：「Integration」在卷 1 是 1.8，卷 2 是 2.5，卷 3 是 3.5，仅凭正文无法区分。
- WPH 的章用 `--no-topics` 入库，主题由 `wph_topics.py chapters --write` 写入。

### 路线二：PDF 文字层

```bash
python3 -m pipeline.books.text_layer chapters <pdf> <chapters.json>
python3 -m pipeline.books.text_layer pages <pdf> <页面目录> --from 17 --to 451
python3 -m pipeline.books.split_chapters <pdf> <页面目录> data/books/9702 --prefix 9702 --table <chapters.json>
python3 -m pipeline.books.chapters index data/caie.db data/books/9702 --syllabus 9702 --components 2,4
```

按字体、字号与基线读出文字，上下标转 LaTeX，叠排分式重建为 `\frac`。根号读不到，并排的两张表会合成一张。
9702 第 26 章 Practical work 在考纲中没有对应的节，重新 `index` 后要把主题置空。

### 校对

`proof_batches.py` 取有公式的页（`--all-pages` 取全部页），每批 20 页交给 Haiku 子 agent，只交回逐处的 `old → new`。
`verify` 要求 `old` 在页内唯一、不动插图、不新增 KaTeX 错误；`apply --write` 把更正记入 `pipeline/books/book_fixes.jsonl` 并重放。
重新切章后再运行一次 `apply --write`。实测每页约 3.2 万当量（算法见 [review.md](../review.md)）。

已知不足：个别关键词被读成下标；侧栏的标题与正文顺序会被隔开；部分分值行与引文出处被识别为页脚而丢失。

## 2. 按页可取的原始材料

`data/sources/<考试>/<主题>/` 存放用户提供的材料，每个目录有 README.md 说明来源。登记在
`pipeline/books/sources.json` 后可以按页取文字与页图：

```bash
python3 qb.py sources
python3 qb.py source edx_ial_phy1 --kind exam_practice
python3 qb.py pages edx_ial_phy1 32-33
```

现有材料：

| id | 内容 |
|---|---|
| `edx_ial_phy1` | Student Book 1 扫描本，带手写批注 |
| `cie_phy_wb` | CIE Physics 练习册 |
| `sme_density_upthrust_viscous_drag`、`sme_work_energy_power` | Save My Exams 笔记 |
| `forces_1_3_2` | Edexcel Force Questions |
| `kinematics_pmt_questions`、`kinematics_pmt_qp`、`kinematics_mcq` | Kinematics 练习题 |
| `fluids_pmt_qp`、`density_upthrust_pmt_qp`、`hooke_youngs_pmt_qp` | PMT 专题汇编 |
| `diffraction_pmt_qp`、`intensity_pmt_qp`、`photons_pmt_qp`（评分标准为 `…_pmt_ms`） | PMT 专题汇编 |

加入新材料：

```bash
python3 -I pipeline/books/ocr_book_pages.py ocr data/sources/<考试>/<主题>/<文件>.pdf src_<id>
python3 -I pipeline/books/sources.py build --id <id>
python3 pipeline/books/sources.py check
```

- 生成物在材料目录下：`pages/<id>/pNNNN.jpg`（150 dpi）、`imgs/<id>/`、`<id>.pages.json`；`data/sources/index.json` 列出全部材料与分节。
- 页码：`printed_offset` 为 PDF 页码减书内页码，`roman_offset` 给前言的罗马页码。`pages` 默认按书内页码取，`--pdf` 按 PDF 页码取。
- 有 `book` 字段的材料，正文页的文字取 `data/books/<书>/` 中已校对的章节。
- 超过 100 MB 的 PDF 不进 `data` 分支，`file` 为 null，重建页图时从 `raw/textbooks/` 读取。
- `lib/source_pages.py` 与 study-plugin 仓库的 `shared/qbank.py` 中按页取材料的部分一起改。

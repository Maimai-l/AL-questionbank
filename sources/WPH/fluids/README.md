# Edexcel IAL 物理笔记:Density, Upthrust & Viscous Drag(2026-12-02 用户提供)

| 文件 | 原文件名 | 内容 |
|---|---|---|
| sme_density_upthrust_viscous_drag.pdf | density.viscous.1.pdf(release book_blobs) | 17 页,Save My Exams「Edexcel International AS Physics」复习笔记，有文字层：Density、Upthrust、Viscous Drag、Core Practical 2 |

按页可取(`qb.py pages sme_density_upthrust_viscous_drag 3`):页图在 `pages/`,页文本为 PaddleOCR(公式为 LaTeX,插图在 `imgs/`),
分节与 3 道 Worked Example 的页码见 `data/sources/index.json`。由 `pipeline/books/sources.py` 生成，未拆成题库题目。

## 真题专题汇编(2026-12-12 用户提供)

| 文件 | 原文件名 | 内容 |
|---|---|---|
| fluids_pmt_qp.pdf | Fluids_真题.pdf | 4 页,PMT「Fluids - Questions by Topic」(Edexcel IAL),扫描图，无文字层，不注年份卷号，无评分方案 |
| density_upthrust_pmt_qp.pdf | density_uptrust_真题.pdf | 6 页,PMT「Density and Upthrust - Questions by Topic」,同上 |

两份共 8 题，全部是题库已有的 WPH11 真题(按文字重合度对上，分值一致),所以不另入库，只给原题加标签
「精选」「WPH Fluids」与文件标签(`PMT IAL Questions by Topic: Fluids` / `...: Density and Upthrust`)。
原题有官方评分方案。脚本 `pipeline/books/topic_questions.py`。

| 汇编中的题(fluq = Fluids,dupq = Density and Upthrust) | 题库中的原题 | 分值 |
|---|---|---|
| fluq 第 1 题 | `WPH_o19_11_q15` | 16 |
| fluq 第 2 题 | `WPH_s19_11_q05` | 1 |
| fluq 第 3 题 | `WPH_j20_11_q12` | 6 |
| fluq 第 4 题 | `WPH_j19_11_q03` | 1 |
| dupq 第 1 题 | `WPH_j19_11_q14` | 6 |
| dupq 第 2 题 | `WPH_j19_11_q10` | 1 |
| dupq 第 3 题 | `WPH_o19_11_q14` | 11 |
| dupq 第 4 题 | `WPH_s19_11_q03` | 1 |

按页可取(`qb.py pages fluids_pmt_qp 1`、`qb.py pages density_upthrust_pmt_qp 1`)。

# Edexcel IAL 物理：波与光(Unit 2，2026-12-30 收入)

PMT「Questions by Topic」三份专题汇编与各自的评分标准，下载自
`https://pmt.physicsandmathstutor.com/download/Physics/A-level/Topic-Qs/Edexcel-IAL/Unit-2/Set-N/`。
扫描图，正文无文字层，不注年份卷号。

| 文件 | 原文件名 | 页数 | sha256 前 16 位 |
|---|---|---:|---|
| diffraction_pmt_qp.pdf | Diffraction QP.pdf | 3 | ad90875f9171b1e6 |
| diffraction_pmt_ms.pdf | Diffraction MS.pdf | 1 | de4513e11324b4c5 |
| intensity_pmt_qp.pdf | Intensity of Radiation QP.pdf | 3 | 915a4688d35c24b5 |
| intensity_pmt_ms.pdf | Intensity of Radiation MS.pdf | 2 | a12afbd437be6eb4 |
| photons_pmt_qp.pdf | Photons QP.pdf | 6 | c7d9922bed59393a |
| photons_pmt_ms.pdf | Photons MS.pdf | 3 | e01f8be2e8c6cac9 |

三份共 11 题，全部是题库已有的 WPH12 真题，不另入库，只给原题加标签「精选」「WPH Waves and Light」与文件标签
(`PMT IAL Questions by Topic: Diffraction` / `...: Intensity of Radiation` / `...: Photons`)。
题文、题图、分值与评分标准已逐题对照页面。脚本 `pipeline/books/topic_questions.py`。

| 汇编中的题 | 题库中的原题 | 分值 |
|---|---|---|
| Diffraction 第 1 题 | `WPH_j20_12_q09` | 1 |
| Diffraction 第 2 题 | `WPH_o19_12_q10` | 1 |
| Diffraction 第 3 题 | `WPH_j20_12_q16` | 5 |
| Intensity of Radiation 第 1 题 | `WPH_s19_12_q13` | 6 |
| Intensity of Radiation 第 2 题 | `WPH_o19_12_q07` | 1 |
| Intensity of Radiation 第 3 题 | `WPH_j20_12_q12` | 6 |
| Photons 第 1 题 | `WPH_s19_12_q14` | 6 |
| Photons 第 2 题 | `WPH_o19_12_q11` | 3 |
| Photons 第 3 题 | `WPH_s19_12_q16` | 9 |
| Photons 第 4 题 | `WPH_j20_12_q14` | 10 |
| Photons 第 5 题 | `WPH_j20_12_q06` | 1 |

- Intensity 第 2 题在 2025 年 10 月卷 `WPH_o25_12a_q05` 重出，选项 C 不同，汇编用的是 2019 年的版本。
- Photons 第 3 题 (c) 评分标准的算例写作「1 / 3.33 × 10⁻³ m」，单位应为 mm，库中已改正。

按页可取(`qb.py pages photons_pmt_qp 1`、`qb.py pages photons_pmt_ms 1`)。

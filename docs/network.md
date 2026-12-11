# 流水线需要访问的站点

云端沙盒的网络访问受环境的网络策略限制。下表列出流水线用到的全部外部站点,
新增数据来源时同步更新本表。"沙盒状态"为 2026-09-28 的实测结果。
入学考归档(2026-11)后，它的三个来源(`uat-wp.s3.eu-west-2.amazonaws.com`、`esat-tmua.ac.uk`、`www.uat-uk.org`)
已从本表和白名单中去掉，见 `attic/admissions/`。

| 站点 | 用途 | 使用它的脚本 | 沙盒状态 |
|---|---|---|---|
| `dynamicpapers.com` | CAIE 9709/9618 试卷与评分细则 PDF | `pipeline/fetch/fetch_any.py`、`fetch.py` | 可访问 |
| `paddleocr.aistudio-app.com` | PaddleOCR-VL 接口,全部 OCR 依赖它 | `pipeline/ocr/paddle.py`、`pipeline/ocr/ocr_books.py` | 可访问 |
| `cie.fraft.cn` | CAIE 试卷与评分细则(Frank 的 CIE 工坊)。接口已改到 `obj/Common/` 下:`Subject/combo` 学科列表,`Fetch/renum` 按学科、年份、季度检索(POST `subject=9709&year=2024&season=Jun`),`Fetch/redir/<文件名>` 下载,直接返回 PDF、不跳转,缺卷返回 404。参考代码 github.com/iewnfod/get_paper_rs 用的是旧接口 `obj/Fetch/...`,已失效 | `fetch_any.py --url-template` | 可访问(2026-09-29) |
| `*.bj.bcebos.com`(如 `paddleocr-store-3.bj.bcebos.com`) | PaddleOCR 结果与插图的下载地址:任务提交到 aistudio,结果 JSON 与图片由这里下发 | `pipeline/ocr/*.py` | 可访问(2026-09-29 加入白名单后) |
| `pastpapers.papacambridge.com` | 9231 试卷与评分细则 PDF(dynamicpapers 没有 9231);9709 2025 年 6 月的评分细则(dynamicpapers 返回 404);cie.fraft.cn 上文本层不可读的 2025–2026 年文件。2026 年的文件带水印,下载后运行 `strip_watermark.py` | `fetch_any.py --url-template`、`fetch_fraft.py` | 可访问 |
| `bestexamhelp.com` | 9231 的旧来源,已由 papacambridge 取代 | — | 被拦截 |
| `www.cambridgeinternational.org` | CAIE 大纲 PDF(9709/9231/9618/9702 syllabus;9702 用 2025–2027 版 664565) | `pipeline/tags/syllabus.py` 的输入,手动下载 | 可访问(2026-09-29 加入白名单后) |
| `pypi.org` `files.pythonhosted.org` | 安装 PyMuPDF、requests | `pip` | 默认放行 |
| `archive.ubuntu.com` `security.ubuntu.com` | 安装 poppler-utils(`pdftotext`) | `apt-get` | 默认放行 |
| `github.com` | 推送 `main` 与 `data` 分支;Edexcel IAL 物理教材 PDF(`Maimai-l/blender-workspace` 的 release `temp-blobs`:Book 1 为 `edexcel-international-a-level-physics-student-book-.pdf.zip`,Book 2 为 `physics2.zip`;Hodder Edexcel A Level Physics 1 为 `as1.Edexcel.A.Level.Physics.Student.pdf`,跳转到 `*.githubusercontent.com` 下载),手动下载 | `git`;Edexcel IAL 教材是 `ocr_book_pages.py` 的输入，Hodder 一册是 `book_questions.py` 的输入 | 可访问(2026-11-18) |
| `qualifications.pearson.com` | Edexcel IAL 物理(WPH)规格 PDF;真题、评分方案、考官报告、分数线 PDF(`/content/dam/pdf/International Advanced Level/Physics/2018/Exam-materials/`,不登录可下载) | WPH 真题下载(计划见 `wph-plan.md`) | 可访问(2026-12-08) |
| `l639t95u5a-dsn.algolia.net` | Pearson 官网真题检索页背后的 Algolia 检索服务：按规格代码列出全部真题文件(页面内置公开只读 key,索引 `qualifications-uk_LIVE_master-content`) | WPH 真题清单 | 可访问(2026-12-08 加入白名单后) |
| `edephy.alevelclouds.com` | WPH 2026 年一月、六月的试卷与评分方案(含 1A 卷),文件名 `26_06_QP_U1A.pdf`;官网这两季需要登录。文件即 Pearson 原件(一月卷与 dynamicpapers.com 的副本逐字节相同，无水印);脚本请求需带浏览器 User-Agent,否则 403;没有考官报告 | `fetch_pearson.py mirror` | 可访问(2026-12-08 加入白名单后) |
| `www.exampaperspractice.co.uk` | 同上的备选来源(文件名带时间戳，如 `IAL_PHYSICS_2026_June_U1_QP_1787503211433.pdf`),目前不用 | — | 可访问(2026-12-08 加入白名单后) |
| `papafy.com` `pmt.physicsandmathstutor.com` `www.physicsandmathstutor.com` | Edexcel 资料的备选来源;对脚本请求返回的页面没有 IAL 物理 PDF 链接，目前不用 | — | 可访问 |
| `cdn.jsdelivr.net` | KaTeX 的备用加载源,页面已内置离线副本 | `assets/*.html` | 可访问 |
| `raw.githubusercontent.com` | 复习页嵌入的字体(google/fonts 仓库的 Noto Sans SC、JetBrains Mono 与 OFL 许可),首次 build 时下载到 `raw/fonts/`;claude.ai 的 skill 从本仓库 data 分支取 `caie.db` 与 `papers/` | `pipeline/explain/concept_pages.py`、study-plugin 的 `shared/get_paper.py`、`shared/qbank.py` | 可访问(2026-10-10) |

白名单在 [allowed-domains.txt](allowed-domains.txt):一行一个域名(不是 URL),`*` 为通配,
可整份复制到环境设置的允许域名中。上表增删站点时同步修改该文件。`bestexamhelp.com` 虽已由
papacambridge 取代,仍是技能文档记载的来源,核对缺卷时要用,故保留。

9231 的下载命令:

```bash
python3 pipeline/fetch/fetch_any.py 9231 raw/pdf --years 21 22 23 24 25 --papers 1 2 3 4 --series s w \
  --url-template "https://pastpapers.papacambridge.com/directories/CAIE/CAIE-pastpapers/upload/{name}"
```

从 cie.fraft.cn 下载(与 dynamicpapers 同样的文件名,缺卷返回 404):

```bash
python3 pipeline/fetch/fetch_any.py 9709 raw/ms --years 24 --papers 3 --series s \
  --url-template "https://cie.fraft.cn/obj/Common/Fetch/redir/{name}"
```

9709 2025 年 6 月的评分细则(dynamicpapers 上没有):

```bash
python3 pipeline/fetch/fetch_any.py 9709 raw/ms --years 25 --papers 1 3 4 5 --series s \
  --url-template "https://pastpapers.papacambridge.com/directories/CAIE/CAIE-pastpapers/upload/{name}"
```

`rebuild_ms.py` 读 `raw/ms/` 中全部评分细则,其余卷子的评分细则用默认来源下载到同一目录。

## 环境变量

| 变量 | 用途 |
|---|---|
| `PADDLE_TOKEN` | PaddleOCR 接口的 token。不设时脚本使用代码中写死的默认值 |
| `CAIE_ROOT` `CAIE_DATA` `CAIE_DB` `CAIE_IMG_ROOT` `CAIE_RAW` | 覆盖 `lib/paths.py` 中的默认路径 |

## Python 依赖

查询与页面只用标准库。流水线另需:

```bash
pip install pymupdf requests
```

`pipeline/split/split_ms.py` 还需要 `pdftotext`(poppler-utils)。

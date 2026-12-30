# 流水线需要访问的站点

云端沙盒的网络访问受环境的网络策略限制。白名单在 [allowed-domains.txt](allowed-domains.txt)：一行一个域名，`*` 为通配，
可以整份复制到环境设置的允许域名中。新增外部来源时同时更新本表与白名单。

## 使用中的站点

| 站点 | 用途 | 使用它的脚本 |
|---|---|---|
| `dynamicpapers.com` | 9709、9618 试卷与评分细则 | `fetch/fetch_any.py`（默认来源）、`fetch/fetch.py` |
| `pastpapers.papacambridge.com` | 9231、9702 试卷与评分细则；dynamicpapers 缺的文件；fraft 上文字层不可读的文件。2026-12-22 起对脚本请求返回浏览器验证页，暂时不能用脚本下载 | `fetch_any.py --url-template`、`fetch_fraft.py` |
| `cie.fraft.cn` | CAIE 各科清单与补缺。`obj/Common/Fetch/renum` 按学科、年份、季度检索（POST `subject=9709&year=2024&season=Jun`），`obj/Common/Fetch/redir/<文件名>` 直接返回 PDF，缺卷返回 404 | `fetch_fraft.py`、`fetch_any.py --url-template` |
| `www.cambridgeinternational.org` | CAIE 考纲 PDF，手动下载 | `tags/syllabus.py` 的输入 |
| `qualifications.pearson.com` | WPH 考纲、试卷、评分方案、考官报告 | `fetch/fetch_pearson.py` |
| `l639t95u5a-dsn.algolia.net` | Pearson 官网检索页的服务，按规格代码列出全部真题文件，使用页面内置的公开只读 key | `fetch_pearson.py list` |
| `edephy.alevelclouds.com` | WPH 2026 年一月、六月的试卷与评分方案（官网需登录）。请求需带浏览器 User-Agent；没有考官报告 | `fetch_pearson.py mirror` |
| `pmt.physicsandmathstutor.com` | PMT 专题汇编与评分标准（`…/Topic-Qs/Edexcel-IAL/`），手动下载，请求需带浏览器 User-Agent | `books/topic_questions.py` 的输入 |
| `paddleocr.aistudio-app.com` | PaddleOCR-VL 接口，全部 OCR 依赖它 | `ocr/*.py`、`books/ocr_book_pages.py` |
| `*.bcebos.com` | OCR 结果与插图的下载地址 | 同上 |
| `github.com`、`*.githubusercontent.com` | 推送代码与数据；教材 PDF（release）；复习页的字体 | `git`、`explain/concept_pages.py` |
| `api.anthropic.com` | 审校题目的 Message Batches API；从云端会话调用会被拒绝，在 GitHub Actions 上运行，不列入白名单 | `text/fix_api.py` |
| `cdn.jsdelivr.net` | KaTeX 的备用加载源，页面已内置离线副本 | `assets/*.html` |
| `pypi.org`、`files.pythonhosted.org` | Python 依赖 | `pip` |
| `archive.ubuntu.com`、`security.ubuntu.com` | poppler-utils | `apt-get` |

脚本路径省略了 `pipeline/`。

## 备用站点

在白名单中，目前没有脚本使用；核对缺卷时可以查找。

| 站点 | 内容 |
|---|---|
| `bestexamhelp.com` | CAIE 试卷与评分细则 |
| `www.exampaperspractice.co.uk` | WPH 2026 年的试卷与评分方案 |
| `papafy.com`、`www.physicsandmathstutor.com` | Edexcel 资料 |

## CAIE 下载命令

9231（papacambridge，恢复脚本访问后可用）：

```bash
python3 pipeline/fetch/fetch_any.py 9231 raw/pdf --years 21 22 23 24 25 --papers 1 2 3 4 --series s w \
  --url-template "https://pastpapers.papacambridge.com/directories/CAIE/CAIE-pastpapers/upload/{name}"
```

从 cie.fraft.cn 下载，文件名相同：

```bash
python3 pipeline/fetch/fetch_any.py 9709 raw/ms --years 24 --papers 3 --series s \
  --url-template "https://cie.fraft.cn/obj/Common/Fetch/redir/{name}"
```

papacambridge 与 dynamicpapers 的文件带水印，下载后运行 `strip_watermark.py`，见 [sources/caie-papers.md](sources/caie-papers.md)。
9709 2025 年 6 月的评分细则在 dynamicpapers 上没有，从 papacambridge 取。

## 环境变量

| 变量 | 用途 |
|---|---|
| `PADDLE_TOKEN` | PaddleOCR 接口的 token。不设时使用代码中的默认值 |
| `CAIE_ROOT`、`CAIE_DATA`、`CAIE_DB`、`CAIE_IMG_ROOT`、`CAIE_RAW`、`CAIE_EXPORTS`、`QB_WORK` | 覆盖 `lib/paths.py` 中的默认路径 |

流水线的依赖见 [pipeline.md](pipeline.md) 第 1 节。

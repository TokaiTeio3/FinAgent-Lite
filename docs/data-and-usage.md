# 数据与 MinerU 处理

## 输入布局

~~~text
input/
  financial_reports/report.pdf
  financial_contracts/contract.pdf
  insurance/policy.pdf
  regulatory/rule.txt
  research/research.md
~~~

支持 PDF、Markdown、TXT、HTML、MinerU Content List v1 JSON。每个文档只能提供一种输入，重复 doc_id 会失败。输入 JSON 必须是内容块数组，不是 MinerU 的任务状态响应。

## 解析与产物

~~~powershell
python -m pip install -r requirements-mineru.txt
python finagent.py preprocess --input input --output output/preprocessed --parse-pdf
~~~

输出必须新建或为空，不覆盖既有结果，也不写入输入目录。PDF 通过 MinerU 4.x 的 mineru-kit parse 解析全部页；依赖和模型权重需在实际机器上准备。未安装命令或解析超时会报错，不静默退回另一个解析器。

产物包括 processed_data/<domain>/*.md、sections.jsonl、index.sqlite3 和 manifest.json。章节按 Markdown 标题层级保存，表格保留整体；长正文分块可有 overlap。已知页码来自 Markdown 页标记或 Content List 的 page_idx；无页码时保存空集合，不编造页号。大型表格超过软字符上限时，后续证据装配仍要控制模型预算。

正式原始数据包可使用 run_preprocess.py --input <目录或ZIP> --output <新目录>，默认 MinerU；原 PyMuPDF4LLM 代码保留，使用 --parser pymupdf4llm。ZIP 解压复用现有路径穿越检查。

MinerU 格式参考：[输出契约](https://opendatalab.github.io/MinerU/reference/output_files/)、[安装与解析](https://opendatalab.github.io/MinerU/quick_start/)。

## 数据与模型边界

examples 是合成数据，可公开用于离线回归。完整比赛语料、标注、提交答案、日志和索引不上传。使用自己的数据前需确认授权；模型调用会发送问题与选定证据到配置的服务。

同义资源恢复自已有 Financial-QA/query_resources/synonyms.yaml，用于检索扩展；同义组不代表财务口径严格相等。规则裁决必须绑定原始证据，不按实体名或题号预设答案。

代码公开不改变第三方数据与依赖的许可。API Key 只放本地环境，不进入 Git。通用 Python 计算器不是安全隔离沙箱，不应将本地 CLI 直接作为公网任意代码执行服务。

# FinAgent-Lite

低 Token 开销的金融长文本检索与问答 Agent。

天池 AFAC 竞赛赛题四参赛作品，B 榜得分 **93.11**，排名 **18**，榜单最高分 **93.50**。面向年报、债券募集说明书、保险条款、监管法规及行业研报，通过规则化语义扩展、混合检索、形式化命题和程序裁决控制模型推理负担，支持跨文档核验、金融计算与结构化回答。

<img width="1144" height="271" alt="AFAC competition result" src="https://github.com/user-attachments/assets/77e21168-183e-46e8-8ed0-257795661cc1" />

## 技术方案

~~~text
PDF / TXT / HTML / Markdown / MinerU Content List
    → MinerU PDF 解析与文本标准化
    → 章节层级、物理页来源与结构化分块
    → SQLite FTS5 倒排索引
    → BM25 稀疏召回 + 规则化同义扩展 + 信息锚点过滤
    → 文档绑定与证据胶囊
    → 固定角色协作：规划 → 检索 → 核验 / 计算 → 格式化与审计
    → 结构化答案、证据链与 Token 统计
~~~

### 规则化语义扩展与混合检索

使用公司和产品别名、指标同义表达扩展查询，结合年份、数字、条款和例外条件构造锚点。SQLite FTS5 建立真正的倒排表，以 BM25 召回候选章节片段，再对命中的原始约束加权。查询参数绑定，支持领域和文档范围过滤，不使用 embedding 模型或向量数据库。

同义组取自项目已有的 `query_resources/synonyms.yaml`，扩展只作用于当前查询触发的分组，并限制新增词数量。扩展用于召回候选，不替换证据中的原始指标、单位和业务口径。适配器保留竞赛检索的 `DocumentIndex / Page / SearchHit` 接口，已有查询规划、补证、计算和审计流程继续使用。

### 问题分流与确定性裁决

按照问题格式、数字关系、跨文档结构与证据状态分流，选择联合判断、逐选项核验或计算。对显式形式化的数字和规则命题，提供比较、四则运算及 `all / any` 组合判定，使用 Decimal 和有界 AST 解释执行，不调用 `eval / exec`。

事实必须关联实际检索证据中的原文引用。缺失事实、非法表达式、除零或来源校验失败返回 `unknown`，回到语义核验路径。自然语言问题沿用竞赛的规划和裁决模块；调用方可通过题目中的 `formal` 字段提交已结构化命题，进入本地零模型调用的裁决节点。

### 固定工作流与上下文预算

保留竞赛时的任务规划、文档绑定、证据整理、选项裁决、计算和审计代码，以职责固定、上下文按任务隔离的方式协作。仅需要原文的节点加载精选证据，计算节点接收变量和公式，格式化节点处理输出契约，避免各节点重复接收完整文档。

证据数量、片段字符数、输出长度、补检索轮次及总 Token 预算由配置统一控制。模型请求前预留预算，响应后以服务返回的 usage 汇总消耗。计算和规则类任务优先由确定性执行承担，可复用同题已出现的可审计数值；尚不提供通用共享 FactStore。

### MinerU 解析与章节索引

PDF 默认调用 MinerU 4.x 的 `mineru-kit parse`，文本材料复用已有 TXT / HTML 处理函数。章节分块保留：

- `domain / doc_id / chunk_id`：领域、文档与片段标识。
- `section`：完整标题层级。
- `pages`：来源中存在页码时记录真实页码；不推测未知页码。
- `source / sha256`：源文件定位与片段内容指纹。

普通正文按章节和长度分块，长段落采用滑动 overlap；表格作为原子块保留，允许超过软字符预算。分块写入 `sections.jsonl`，同时写入 SQLite 的片段元数据表和 FTS5 倒排表。MinerU Content List v1 的零基页码转为一基页码，Markdown 的页标记也可直接读取。

## 比赛运行结果

提交报告记录的 100 题全量运行，五个领域各 20 题：

| 指标 | 结果 |
|---|---|
| 模型 | Qwen3.7-Max 固定快照 |
| 并发 | 4 workers |
| API 调用 | 248 次成功，0 次错误 |
| 索引就绪后的推理耗时 | 24 分 14.296 秒 |
| 输入 / 输出 Token | 540,656 / 32,149 |
| 总 Token | 572,805，题均约 5,728 |

API 调用成功率是运行指标，B 榜得分为赛事评价结果。更多信息见 [运行说明](docs/competition-reproduction.md) 和 [真实失败复盘](docs/bad-cases.md)。

## 安装与快速验证

Python 3.11+，SQLite 需要启用 FTS5。问答依赖与 MinerU 解析环境分别安装，密钥放入本地 `.env` 或环境变量，不提交 Git。

~~~powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 无需模型密钥：合成文档 → 章节分块 → 倒排索引
.\.venv\Scripts\python.exe finagent.py preprocess --input examples/corpus --output output/preprocessed
.\.venv\Scripts\python.exe finagent.py search --database output/preprocessed/index.sqlite3 --domain financial_reports --query "经营现金流"
.\.venv\Scripts\python.exe finagent.py judge --input examples/rule.json
~~~

MinerU 建议使用独立环境安装 `requirements-mineru.txt`，并将其 `Scripts` / `bin` 加入 PATH，使问答进程能够调用 `mineru-kit`。首次解析会下载模型权重；安装和资源需求见 [MinerU 官方指南](https://opendatalab.github.io/MinerU/quick_start/)。

~~~powershell
# input/<domain>/document.pdf；处理全部 PDF 页
.\.venv\Scripts\python.exe finagent.py preprocess --input input --output output/preprocessed --parse-pdf

# 输入符合题目 Schema 的 JSON，调用真实问答流程
$env:DASHSCOPE_API_KEY="your-api-key"
.\.venv\Scripts\python.exe finagent.py ask --question-file examples/question.json --config config/finagent.yaml
~~~

批量入口继续提供 `generate_answer.py`、`run_preprocess.py` 和 `run_reproduce.py`。`run_preprocess.py` 默认走 MinerU，可显式选择 `--parser pymupdf4llm` 使用保留的预处理器。格式化结果、调用证据和原始 usage 随任务输出。

## 代码结构

~~~text
finagent.py                         # 统一 CLI
src/preprocess/                     # 原预处理器 + MinerU + 章节分块
src/finqa_agent/core/                # 实体、约束和问题分流
src/finqa_agent/retrieval/           # 原检索 + 同义扩展 + FTS5 适配
src/finqa_agent/reasoning/           # 原竞赛编排、裁决、补证及形式化节点
src/finqa_agent/calculation/         # 原计算器 + Decimal / AST 规则执行器
src/finqa_agent/runtime/             # API、Token 预算、日志与原子落盘
query_resources/                    # 规则化语义扩展资源
config/config.ultra.yaml            # 保留的竞赛配置
config/finagent.yaml                # FinAgent-Lite 章节索引配置
examples/                           # 合成语料和规则输入
tests/                              # 离线回归测试
~~~

~~~powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe scripts/audit_public_release.py
~~~

架构和字段说明见 [工作流与接口](docs/architecture.md)，数据处理见 [数据说明](docs/data-and-usage.md)。公开仓库不分发比赛完整数据、题库、答案、运行日志、索引数据库或模型密钥。

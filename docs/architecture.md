# FinAgent Lite 工作流与接口

## 主干职责

任务规划、文档绑定、检索、证据压缩、联合或逐项裁决、计算、输出审计均沿用 `src/finqa_agent` 中的竞赛模块，不再依赖 LangChain 或 LangGraph。固定角色使用独立 messages 和证据预算；多角色不是开放式自主循环。

`CleanFinancialQAAgent` 保留导入路径。配置 `retrieval.backend=sqlite_fts5` 时加载 `SparseDocumentIndex`，否则使用原 `DocumentIndex`。新增适配层不改变 `search(domain,doc_ids,queries,top_k)` 调用约定。

## 检索数据

MinerU / 原始 Markdown → `SectionChunk` → SQLite FTS5。`chunks` 保存元数据和正文，`postings` 保存预分词文本及倒排索引。查询先经过有上限的同义组扩展，用参数化 MATCH 过滤领域和文档，再按 BM25 与原始锚点重排。候选集上限 500；尚未提供分页与大规模检索性能保证。

数据库构建采用单事务替换，避免源文档删除后残留倒排记录。Agent 加载时校验当前片段与持久化记录，匹配则复用，否则重建；并发检索使用独立连接，不跨线程共享 SQLite 连接。适配后的 Page 以 chunk_id 为证据标识，正文附带章节路径与物理页集合，不能将 chunk 序号当作物理页。

## 形式化规则

题目可增加：

~~~json
{
  "formal": {
    "facts": {
      "revenue": {
        "value": "120",
        "source": "demo/chunk_000001",
        "quote": "营业收入为120亿元"
      }
    },
    "claims": {
      "A": {"op": "ge", "left": "revenue", "right": "100", "unit": "亿元"}
    }
  }
}
~~~

每个选项都必须有命题。事实 quote 必须出现在实际检索结果中，value 必须出现在 quote 中。任一结果 unknown，返回原语义裁决流程。形式化字段由模型上游或调用方提供，不用正则把所有自然语言问题强行转成数值命题。

规则支持 eq/ne/gt/ge/lt/le 和 all/any。表达式只解释数值、已绑定变量、四则运算及正负号，限制字符数、AST 节点数、深度和数值量级，采用 Decimal。不调用通用 Python。来源匹配证明文本出现，不证明主体口径或量纲自动正确；这些仍需要上游绑定。

比赛计算路径的 `RestrictedPythonExecutor` 保留，使用受限 builtins 和子进程超时，不把它描述为 AST 沙箱。新的 AST 规则工具和旧执行器分别测试。

## Token 与审计

`QwenClient` 复用原调用、重试、预算预留和 usage 统计。证据预算控制在任务 prompt 组装阶段生效，完整原文留在本地。形式化节点成功时无额外模型请求，写入 formal_rule_judged 事件；unknown 不伪装成 false。

Trace 使用 run_id / qid / call_id 关联 API 与 EvidenceTable。CLI ask 默认将审计输出至 output/finagent_trace.jsonl。批处理使用原运行器的独立输出目录和原子保存。

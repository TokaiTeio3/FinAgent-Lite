import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from src.preprocess.sections import chunk_markdown,content_list_markdown
from src.preprocess.mineru_pipeline import build
from src.finqa_agent.retrieval.sparse_store import SparseStore
from src.finqa_agent.retrieval.sparse_adapter import SparseDocumentIndex
from src.finqa_agent.retrieval.expansion import SemanticExpander
from src.finqa_agent.calculation.rules import judge,expression
from src.finqa_agent.reasoning.formal_workflow import formal_answer
from types import SimpleNamespace
from src.finqa_agent.agent import CleanFinancialQAAgent
from src.finqa_agent.runtime.io import load_config

ROOT=Path(__file__).resolve().parents[1]

class FinAgentLiteTest(unittest.TestCase):
    def test_sections_and_pages(self):
        rows=chunk_markdown("<!-- page: 3 -->\n# 总则\n## 适用范围\n\n条件甲\n\n<!-- page: 4 -->\n\n条件乙",
                            domain="insurance",doc_id="x",source="x")
        self.assertEqual(rows[0].section,["总则","适用范围"])
        self.assertEqual(rows[0].pages,[3,4])
    def test_table_not_cut(self):
        table="<table>"+"<tr><td>123</td></tr>\n\n"*100+"</table>"
        rows=chunk_markdown("# 表格\n\n"+table,domain="research",doc_id="x",source="x",max_chars=100,overlap=0)
        self.assertEqual(rows[0].text,table)
    def test_bad_chunk_budget(self):
        with self.assertRaises(ValueError):
            chunk_markdown("x",domain="x",doc_id="x",source="x",overlap=1200)
    def test_content_list_pages(self):
        text=content_list_markdown([{"type":"text","text":"经营情况","text_level":1,"page_idx":0},
                                   {"type":"table","table_body":"<table>收入120</table>","page_idx":1}])
        self.assertIn("page: 2",text)
        self.assertIn("# 经营情况",text)
    def test_fts_pipeline_and_adapter(self):
        with tempfile.TemporaryDirectory() as tmp:
            output=Path(tmp)/"result"
            manifest=build(ROOT/"examples/corpus",output)
            self.assertEqual(manifest["documents"],1)
            store=SparseStore(output/"index.sqlite3")
            expansion=SemanticExpander(ROOT/"query_resources/synonyms.yaml")
            hits=store.search("financial_reports","经营现金流",expander=expansion)
            self.assertTrue(hits)
            self.assertIn("现金流",hits[0]["section"])
            index=SparseDocumentIndex(output/"processed_data",Path(tmp)/"cache",
                Path(tmp)/"adapter.sqlite3",ROOT/"query_resources/synonyms.yaml")
            index.load()
            self.assertTrue(index.search("financial_reports",["demo"],["营业收入"],3))
            self.assertFalse(store.search("insurance","营业收入"))
            self.assertFalse(store.search("financial_reports","营业收入",doc_ids=["absent"]))
    def test_expansion_bounded(self):
        expander=SemanticExpander(ROOT/"query_resources/synonyms.yaml")
        self.assertIn("营业收入",expander.expand("financial_reports","营收"))
        self.assertEqual(expander.expand("financial_reports","完全未知概念"),[])
        self.assertLessEqual(len(expander.expand("financial_reports","营收",2)),2)
    def test_rule_and_unknown(self):
        data=json.loads((ROOT/"examples/rule.json").read_text(encoding="utf-8"))
        self.assertEqual(judge(data["rule"],data["facts"],data["evidence"])["verdict"],"supported")
        self.assertEqual(judge(data["rule"],data["facts"],{})["verdict"],"unknown")
        self.assertEqual(expression("0.1+0.2",{}),expression("0.3",{}))
        data["facts"]["current"]["value"]="12"
        self.assertEqual(judge(data["rule"],data["facts"],data["evidence"])["verdict"],"unknown")
    def test_ast_rejects_execution_and_large_values(self):
        for code in ["__import__('os')","x.real","2**99999","[1][0]"]:
            with self.assertRaises(ValueError):
                expression(code,{})
    def test_rule_logic_unknown(self):
        result=judge({"op":"all","children":[{"op":"eq","left":"1","right":"1","unit":"元"},
                                           {"op":"eq","left":"missing","right":"1","unit":"元"}]}, {},{})
        self.assertEqual(result["verdict"],"unknown")
    def test_rebuild_removes_stale_documents(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=SparseStore(Path(tmp)/"index.db")
            rows=chunk_markdown("营业收入",domain="financial_reports",doc_id="x",source="x")
            store.replace(rows)
            store.replace([])
            self.assertEqual(store.search("financial_reports","营业收入"),[])
    def test_mineru_invocation_without_downloading_models(self):
        with tempfile.TemporaryDirectory() as tmp:
            inputs=Path(tmp)/"input/insurance"
            inputs.mkdir(parents=True)
            (inputs/"x.pdf").write_bytes(b"%PDF-test")
            def fake_run(command,**kwargs):
                Path(command[command.index("-o")+1]).write_text("# 保险责任\n\n等待期为90日",encoding="utf-8")
            with patch("src.preprocess.mineru_pipeline.shutil.which",return_value="mineru-kit"),patch(
                    "src.preprocess.mineru_pipeline.subprocess.run",side_effect=fake_run):
                result=build(inputs.parent,Path(tmp)/"out",parse_pdf=True)
            self.assertEqual(result["chunks"],1)
    def test_output_inside_source_rejected(self):
        with self.assertRaises(ValueError):
            build(ROOT/"examples/corpus",ROOT/"examples/corpus/out")

    def test_formal_node_uses_retrieved_facts_and_falls_back_on_unknown(self):
        page=SimpleNamespace(doc_id="demo",page_id="chunk_000001",text="营业收入120亿元")
        hit=SimpleNamespace(page=page,to_dict=lambda **kwargs: {})
        index=SimpleNamespace(locate_docs=lambda *a,**k:{"inferred_doc_ids":["demo"]},
            question_text=lambda q:q["question"],search=lambda *a,**k:[hit])
        agent=SimpleNamespace(index=index,_event=lambda *a,**k:None)
        question={"qid":"synthetic","domain":"financial_reports","question":"营业收入",
            "options":{"A":"至少100亿元"},"formal":{
                "facts":{"revenue":{"value":"120","source":"demo/chunk_000001","quote":"营业收入120亿元"}},
                "claims":{"A":{"op":"ge","left":"revenue","right":"100","unit":"亿元"}}}}
        answer=formal_answer(agent,question)
        self.assertEqual(answer.answer,"A")
        self.assertEqual(answer.usage.total_tokens,0)
        question["formal"]["facts"]["revenue"]["value"]="999"
        self.assertIsNone(formal_answer(agent,question))

    def test_markdown_injection_and_doc_filter_are_query_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=SparseStore(Path(tmp)/"index.db")
            store.replace(chunk_markdown("营业收入100",domain="financial_reports",doc_id="x",source="x"))
            self.assertFalse(store.search("financial_reports","营业收入",doc_ids=["x' OR 1=1 --"]))

    def test_txt_preprocessing(self):
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp)/"raw/regulatory"
            source.mkdir(parents=True)
            (source/"rules.txt").write_text("应当披露真实信息",encoding="utf-8")
            result=build(source.parent,Path(tmp)/"out")
            self.assertEqual(result["documents"],1)

    def test_agent_integration_offloads_formal_claim_without_model_call(self):
        with tempfile.TemporaryDirectory() as tmp:
            config=load_config(ROOT/"config/finagent.yaml")
            config["data"].update(docs_dir=str(ROOT/"examples/corpus"),
                runtime_index_dir=tmp,sparse_database=str(Path(tmp)/"index.db"),
                synonyms=str(ROOT/"query_resources/synonyms.yaml"))
            with patch("src.finqa_agent.agent.QwenClient") as model:
                agent=CleanFinancialQAAgent(config,"reproduction")
                question={"qid":"demo","domain":"financial_reports","question":"营业收入",
                    "options":{"A":"至少100亿元"},"formal":{
                    "facts":{"revenue":{"value":"120","source":"demo/chunk_000001","quote":"营业收入为120亿元"}},
                    "claims":{"A":{"op":"ge","left":"revenue","right":"100","unit":"亿元"}}}}
                result=agent.answer_question(question)
                self.assertEqual(result.answer,"A")
                model.return_value.chat.assert_not_called()

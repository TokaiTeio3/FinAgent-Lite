"""FinAgent-Lite CLI: preprocess, search, ask, deterministic judge."""
import argparse
import json
from pathlib import Path
from src.preprocess.mineru_pipeline import build
from src.finqa_agent.retrieval.sparse_store import SparseStore
from src.finqa_agent.retrieval.expansion import SemanticExpander
from src.finqa_agent.calculation.rules import judge
from src.finqa_agent.runtime.io import load_config, load_env
from src.finqa_agent.runtime.audit import RunAuditLogger

def main():
    load_env()
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="command",required=True)
    prep=sub.add_parser("preprocess")
    prep.add_argument("--input",required=True,type=Path)
    prep.add_argument("--output",required=True,type=Path)
    prep.add_argument("--parse-pdf",action="store_true")
    search=sub.add_parser("search")
    search.add_argument("--database",required=True)
    search.add_argument("--domain",required=True)
    search.add_argument("--query",required=True)
    search.add_argument("--top-k",type=int,default=5)
    search.add_argument("--synonyms",default="query_resources/synonyms.yaml")
    ask=sub.add_parser("ask")
    ask.add_argument("--question-file",required=True,type=Path)
    ask.add_argument("--config",default="config/finagent.yaml")
    ask.add_argument("--profile",default="reproduction")
    ask.add_argument("--audit",default="output/finagent_trace.jsonl")
    rule=sub.add_parser("judge")
    rule.add_argument("--input",required=True,type=Path)
    args=p.parse_args()
    if args.command=="preprocess":
        result=build(args.input,args.output,parse_pdf=args.parse_pdf)
    elif args.command=="search":
        result=SparseStore(args.database).search(args.domain,args.query,top_k=args.top_k,
                                                expander=SemanticExpander(args.synonyms))
    elif args.command=="judge":
        payload=json.loads(args.input.read_text(encoding="utf-8"))
        result=judge(payload["rule"],payload["facts"],payload["evidence"])
    else:
        from src.finqa_agent.agent import CleanFinancialQAAgent
        question=json.loads(args.question_file.read_text(encoding="utf-8"))
        agent=CleanFinancialQAAgent(load_config(args.config),args.profile,
                                  audit_logger=RunAuditLogger(args.audit))
        answer=agent.answer_question(question)
        result={"qid":answer.qid,"answer":answer.answer,"reasoning":answer.reasoning,
                "usage":answer.usage.to_dict(),"metadata":answer.metadata}
    print(json.dumps(result,ensure_ascii=False,indent=2))
if __name__=="__main__":
    main()

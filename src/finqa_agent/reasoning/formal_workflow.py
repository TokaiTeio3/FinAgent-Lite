"""Optional deterministic node, sharing the competition Agent's retrieval and audit."""
from ..calculation.rules import judge
from ..core.agent_types import AnswerResult
from ..runtime.llm import Usage

def formal_answer(agent,question):
    specification=question.get("formal")
    if not isinstance(specification,dict) or not question.get("options") or not specification.get("facts"):
        return None
    claims=specification.get("claims",{})
    if set(claims)!=set(question["options"]):
        return None
    discovery=agent.index.locate_docs(question,max_docs=8)
    hits=agent.index.search(str(question["domain"]),discovery.get("inferred_doc_ids",[]),
                            [agent.index.question_text(question)],top_k=12)
    evidence={f"{hit.page.doc_id}/{hit.page.page_id}":hit.page.text for hit in hits}
    results={key:judge(rule,specification.get("facts",{}),evidence) for key,rule in claims.items()}
    agent._event("formal_rule_judged",str(question.get("qid","")),results=results,
                 evidence=[hit.to_dict(chars=0) for hit in hits])
    if any(result["verdict"]=="unknown" for result in results.values()):
        return None
    selected="".join(sorted(key for key,value in results.items() if value["verdict"]=="supported"))
    if not selected:
        return None
    return AnswerResult(str(question.get("qid","")),selected,
        "确定性规则执行结果："+str(results),Usage(),metadata={"route":"formal_rules","judgments":results})

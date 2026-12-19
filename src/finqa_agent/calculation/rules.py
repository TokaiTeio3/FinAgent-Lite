"""Bounded Decimal expressions and declarative predicates. No eval/exec."""
from __future__ import annotations
import ast
from decimal import Decimal, InvalidOperation, localcontext
import operator
import re

OPS={"eq":operator.eq,"ne":operator.ne,"gt":operator.gt,"ge":operator.ge,
     "lt":operator.lt,"le":operator.le}
BINARY={ast.Add:operator.add,ast.Sub:operator.sub,ast.Mult:operator.mul,ast.Div:operator.truediv}

def number(value):
    if isinstance(value,bool) or len(str(value))>64:
        raise ValueError("Invalid numeric literal")
    result=Decimal(str(value).replace(",",""))
    if not result.is_finite() or (result and abs(result.adjusted())>100):
        raise ValueError("Numeric magnitude outside budget")
    return result

def expression(text,facts):
    if not isinstance(text,str) or len(text)>512:
        raise ValueError("Expression exceeds budget")
    tree=ast.parse(text,mode="eval")
    if sum(1 for _ in ast.walk(tree))>64:
        raise ValueError("AST exceeds budget")
    def visit(node,depth=0):
        if depth>16:
            raise ValueError("Expression nesting exceeds budget")
        if isinstance(node,ast.Expression):
            return visit(node.body,depth+1)
        if isinstance(node,ast.Constant) and type(node.value) in (int,float):
            return number(ast.get_source_segment(text,node))
        if isinstance(node,ast.Name) and node.id in facts:
            return number(facts[node.id]["value"])
        if isinstance(node,ast.BinOp) and type(node.op) in BINARY:
            return number(BINARY[type(node.op)](visit(node.left,depth+1),visit(node.right,depth+1)))
        if isinstance(node,ast.UnaryOp) and isinstance(node.op,(ast.USub,ast.UAdd)):
            value=visit(node.operand,depth+1)
            return -value if isinstance(node.op,ast.USub) else value
        raise ValueError("Forbidden AST node: "+type(node).__name__)
    with localcontext() as ctx:
        ctx.prec=28
        return visit(tree)

def judge(rule,facts,evidence,depth=0):
    """Facts need exact source quotes and numeric values; unknown never becomes false."""
    if depth>8:
        raise ValueError("Rule nesting exceeds budget")
    try:
        for fact in facts.values():
            quote=str(fact["quote"])
            literal=re.escape(str(fact["value"]))
            if not quote or quote not in evidence[fact["source"]] or not re.search(r"(?<![\d.,+\-])"+literal+r"(?![\d.,])",quote):
                raise ValueError("Unverified fact provenance")
            number(fact["value"])
        op=rule["op"]
        if op in {"all","any"}:
            children=rule["children"]
            if not 1<=len(children)<=20:
                raise ValueError("Invalid predicate arity")
            values=[judge(child,facts,evidence,depth+1)["verdict"] for child in children]
            if op=="all":
                verdict="refuted" if "refuted" in values else ("unknown" if "unknown" in values else "supported")
            else:
                verdict="supported" if "supported" in values else ("unknown" if "unknown" in values else "refuted")
            return {"verdict":verdict,"children":values}
        left=expression(rule["left"],facts)
        right=expression(rule["right"],facts)
        # Caller must bind a consistent business scope and unit; no guessed conversion.
        if not rule.get("unit"):
            raise ValueError("Explicit common unit required")
        ok=OPS[op](left,right)
        return {"verdict":"supported" if ok else "refuted","left":str(left),"right":str(right),
                "unit":rule["unit"],"sources":sorted({f["source"] for f in facts.values()})}
    except (KeyError,ValueError,SyntaxError,InvalidOperation,ZeroDivisionError,TypeError) as exc:
        return {"verdict":"unknown","error":str(exc)}

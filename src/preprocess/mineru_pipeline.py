"""MinerU 4.x PDF parsing -> section chunks -> SQLite FTS5.
Also imports Markdown and MinerU v1 content lists without running a model."""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
from .sections import chunk_markdown, content_list_markdown
from ..finqa_agent.retrieval.sparse_store import SparseStore
from .helpers import read_text_with_fallback, html_to_text

def build(input_root,output,*,parse_pdf=False,max_chars=1200,overlap=120,timeout=1800):
    input_root,output=Path(input_root).resolve(),Path(output).resolve()
    if output==input_root or input_root in output.parents:
        raise ValueError("Output must not be inside input")
    if not input_root.is_dir():
        raise ValueError("Input directory not found")
    if output.exists() and any(output.iterdir()):
        raise ValueError("Output directory must be new or empty")
    paths=[p for p in sorted(input_root.rglob("*")) if p.suffix.lower() in {".pdf",".md",".json",".txt",".html",".htm"}]
    output.mkdir(parents=True,exist_ok=True)
    rows, seen=[],set()
    for path in paths:
        if not path.resolve().is_relative_to(input_root):
            raise ValueError("Source symlink escapes input directory")
        relative=path.relative_to(input_root)
        if len(relative.parts)<2:
            raise ValueError("Input requires domain/document.ext layout")
        domain=relative.parts[0]
        if domain not in {"financial_reports","financial_contracts","insurance","regulatory","research"}:
            raise ValueError("Unknown domain: "+domain)
        doc_id="__".join(relative.with_suffix("").parts[1:])
        if (domain,doc_id) in seen:
            raise ValueError("Duplicate document ID: "+doc_id)
        seen.add((domain,doc_id))
        if path.suffix.lower()==".pdf":
            if not parse_pdf:
                raise ValueError("PDF found: pass --parse-pdf to invoke MinerU")
            executable=shutil.which("mineru-kit")
            if not executable:
                raise RuntimeError("Install MinerU 4.x separately; mineru-kit executable not found")
            destination=output/"mineru"/domain/(doc_id+".md")
            destination.parent.mkdir(parents=True,exist_ok=True)
            subprocess.run([executable,"parse",str(path),"-o",str(destination),"--tier","standard"],
                check=True,timeout=timeout,env={**os.environ,"MINERU_TELEMETRY_DISABLED":"1"})
            text=destination.read_text(encoding="utf-8")
        elif path.suffix.lower()==".json":
            content=json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(content,list) or not all(isinstance(x,dict) for x in content):
                raise ValueError("Expected MinerU content-list v1, not an API status response")
            text=content_list_markdown(content)
        elif path.suffix.lower() in {".txt",".html",".htm"}:
            text=read_text_with_fallback(path)
            if path.suffix.lower() in {".html",".htm"}:
                text=html_to_text(text)
            text="# "+doc_id+"\n\n"+text
        else:
            text=path.read_text(encoding="utf-8")
        target=output/"processed_data"/domain/(doc_id+".md")
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_text(text,encoding="utf-8")
        rows.extend(chunk_markdown(text,domain=domain,doc_id=doc_id,source=str(relative),
                    max_chars=max_chars,overlap=overlap))
    if not rows:
        raise ValueError("No indexable content")
    SparseStore(output/"index.sqlite3").replace(rows)
    with (output/"sections.jsonl").open("w",encoding="utf-8") as stream:
        for row in rows:
            stream.write(json.dumps(row.to_dict(),ensure_ascii=False)+"\n")
    manifest={"documents":len(seen),"chunks":len(rows),"max_chars":max_chars,"overlap":overlap,
              "index":"sqlite-fts5","pdf_documents":sum(p.suffix.lower()==".pdf" for p in paths),
              "parser":"MinerU 4.x" if any(p.suffix.lower()==".pdf" for p in paths) else "structured-import"}
    (output/"manifest.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
    return manifest

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input",required=True,type=Path)
    p.add_argument("--output",required=True,type=Path)
    p.add_argument("--parse-pdf",action="store_true")
    p.add_argument("--max-chars",type=int,default=1200)
    p.add_argument("--overlap",type=int,default=120)
    args=p.parse_args()
    print(json.dumps(build(args.input,args.output,parse_pdf=args.parse_pdf,
                          max_chars=args.max_chars,overlap=args.overlap),ensure_ascii=False))
if __name__=="__main__":
    main()

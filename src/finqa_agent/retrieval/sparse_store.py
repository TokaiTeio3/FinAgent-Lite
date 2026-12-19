"""SQLite FTS5 inverted index over section chunks. No embedding dependency."""
from __future__ import annotations
import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from .index import DocumentIndex
from .expansion import SemanticExpander
from ..core.entities import extract_constraint_terms

def lexical(text):
    return " ".join(DocumentIndex._tokens(text))

class SparseStore:
    def __init__(self, path):
        self.path = Path(path)
    @contextmanager
    def connect(self):
        db=sqlite3.connect(self.path, timeout=30)
        try:
            with db:
                yield db
        finally:
            db.close()
    def replace(self, chunks):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute("CREATE TABLE IF NOT EXISTS chunks(id INTEGER PRIMARY KEY, domain TEXT, doc_id TEXT, chunk_id TEXT, metadata TEXT, body TEXT)")
            db.execute("CREATE VIRTUAL TABLE IF NOT EXISTS postings USING fts5(terms, tokenize='unicode61')")
            db.execute("DELETE FROM chunks")
            db.execute("DELETE FROM postings")
            for item in chunks:
                row = db.execute("INSERT INTO chunks(domain,doc_id,chunk_id,metadata,body) VALUES(?,?,?,?,?)",
                    (item.domain,item.doc_id,item.chunk_id,json.dumps(item.to_dict(),ensure_ascii=False),item.text)).lastrowid
                db.execute("INSERT INTO postings(rowid,terms) VALUES(?,?)",
                    (row,lexical(" ".join(item.section)+" "+item.text)))
            db.execute("CREATE INDEX IF NOT EXISTS chunk_doc ON chunks(domain,doc_id)")
    def records(self):
        with self.connect() as db:
            return [json.loads(row[0]) for row in db.execute("SELECT metadata FROM chunks ORDER BY id")]
    def search(self, domain, query, *, top_k=10, doc_ids=(), expander=None):
        if not 1 <= top_k <= 100:
            raise ValueError("top_k must be 1..100")
        expansions = expander.expand(domain,query) if expander else []
        tokens = list(dict.fromkeys(DocumentIndex._tokens(query+" "+" ".join(expansions))))[:80]
        if not tokens:
            return []
        expression = " OR ".join('"'+term.replace('"','""')+'"' for term in tokens)
        filters, params = "c.domain=?", [expression,domain]
        if doc_ids:
            filters += " AND c.doc_id IN ("+",".join("?" for _ in doc_ids)+")"
            params.extend(doc_ids)
        with self.connect() as db:
            rows = db.execute(
                "SELECT c.metadata,c.body,bm25(postings) FROM postings JOIN chunks c ON c.id=postings.rowid "
                "WHERE postings MATCH ? AND "+filters+" ORDER BY bm25(postings),c.id LIMIT 500",params).fetchall()
        anchors = extract_constraint_terms(query,domain)
        output = []
        for metadata, body, rank in rows:
            item = json.loads(metadata)
            matched = [a for a in anchors if a in body]
            item.update(score=-float(rank)+sum(1+min(len(a),20)/20 for a in matched),
                        matched_anchors=matched, expanded_terms=expansions)
            output.append(item)
        return sorted(output,key=lambda r:(-r["score"],r["doc_id"],r["chunk_id"]))[:top_k]

"""Adapter retains the competition Agent's DocumentIndex/SearchHit contract."""
from pathlib import Path
from .index import DocumentIndex, Page, SearchHit
from .sparse_store import SparseStore
from .expansion import SemanticExpander
from ...preprocess.sections import chunk_markdown

class SparseDocumentIndex(DocumentIndex):
    def __init__(self, docs_dir, cache_dir, database, synonym_path):
        super().__init__(docs_dir,cache_dir)
        self.store=SparseStore(database)
        self.expander=SemanticExpander(synonym_path)
    def load(self):
        super().load()
        chunks=[]
        for domain, docs in self.doc_texts.items():
            for doc_id,text in docs.items():
                chunks.extend(chunk_markdown(text,domain=domain,doc_id=doc_id,
                    source=str(self.docs_dir/domain/(doc_id+".md"))))
        # Reuse matching persisted postings; edited/deleted documents trigger one transaction.
        expected=[chunk.to_dict() for chunk in chunks]
        if not self.store.path.exists() or self.store.records()!=expected:
            self.store.replace(chunks)
        self.chunk_pages={}
        for row in self.store.records():
            aliases=self.doc_aliases.get(row["domain"],{}).get(row["doc_id"],[])
            context="章节："+ " > ".join(row["section"])+"\n物理页："+str(row["pages"])+"\n"+row["text"]
            self.chunk_pages[(row["domain"],row["doc_id"],row["chunk_id"])]=Page(
                row["domain"],row["doc_id"],row["chunk_id"],context,row["source"],aliases)
    def search(self,domain,doc_ids,queries,top_k=20):
        unique={}
        for query in queries[:80]:
            for row in self.store.search(domain,query,top_k=min(100,top_k),doc_ids=doc_ids,expander=self.expander):
                key=(domain,row["doc_id"],row["chunk_id"])
                hit=SearchHit(self.chunk_pages[key],row["score"],query)
                if key not in unique or unique[key].score<hit.score:
                    unique[key]=hit
        return sorted(unique.values(),key=lambda hit:hit.score,reverse=True)[:top_k]

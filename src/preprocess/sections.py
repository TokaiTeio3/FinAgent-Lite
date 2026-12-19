"""Section-preserving chunks, shared by MinerU and existing Markdown corpora."""
from __future__ import annotations
import hashlib
import re
from dataclasses import asdict, dataclass
from pathlib import Path

@dataclass(frozen=True)
class SectionChunk:
    domain: str
    doc_id: str
    chunk_id: str
    section: list[str]
    pages: list[int]
    text: str
    source: str
    sha256: str
    def to_dict(self):
        return asdict(self)

def chunk_markdown(text: str, *, domain: str, doc_id: str, source: str,
                   max_chars: int = 1200, overlap: int = 120) -> list[SectionChunk]:
    if max_chars < 100 or not 0 <= overlap < max_chars:
        raise ValueError("Require max_chars>=100 and 0<=overlap<max_chars")
    chunks, headings, blocks, pages = [], [], [], set()
    current_page = None
    def emit():
        nonlocal blocks, pages
        body = "\n".join(blocks).strip()
        if body:
            serial = len(chunks) + 1
            chunks.append(SectionChunk(domain, doc_id, f"chunk_{serial:06d}",
                list(headings), sorted(pages), body, source,
                hashlib.sha256(body.encode()).hexdigest()))
        blocks, pages = [], set()
    # Keep contiguous Markdown/HTML tables as atomic blocks, even beyond soft length limit.
    atoms = re.split(r"((?is:<table\b.*?</table>)|\n?<!--\s*page:.*?-->\s*\n?|^#{1,6} .*$|\n\s*\n)", text,
                     flags=re.M)
    for atom in atoms:
        atom = atom.strip()
        if not atom:
            continue
        marker = re.fullmatch(r"<!--\s*page:\s*(\d+).*?-->", atom, re.S)
        if marker:
            current_page = int(marker.group(1))
            continue
        title = re.fullmatch(r"(#{1,6})\s+(.+)", atom)
        if title:
            emit()
            level = len(title.group(1))
            headings = headings[:level - 1] + [title.group(2)]
            continue
        is_table = "<table" in atom.lower() or "|" in atom
        pieces = [atom] if is_table else [atom[i:i+max_chars] for i in range(0,len(atom),max_chars-overlap)]
        for piece in pieces:
            if blocks and sum(map(len, blocks)) + len(piece) > max_chars:
                emit()
            blocks.append(piece)
            if current_page is not None:
                pages.add(current_page)
    emit()
    return chunks

def content_list_markdown(items: list[dict]) -> str:
    """MinerU content-list v1: page_idx is zero-based; text_level marks headings."""
    lines, page = [], None
    for item in items:
        if "page_idx" in item and item["page_idx"] != page:
            page = item["page_idx"]
            lines.append(f"\n<!-- page: {int(page)+1} -->\n")
        kind = item.get("type")
        if kind == "text":
            value = str(item.get("text", ""))
            if item.get("text_level"):
                value = "#" * max(1, min(6, int(item["text_level"]))) + " " + value
            lines.append(value + "\n")
        elif kind == "table":
            lines.append("\n".join(item.get("table_caption", [])))
            lines.append(str(item.get("table_body", "")) + "\n")
            lines.append("\n".join(item.get("table_footnote", [])))
    return "\n\n".join(lines)

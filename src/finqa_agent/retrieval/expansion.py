"""Bounded lexical query expansion from grouped aliases; never rewrites source facts."""
from pathlib import Path
import yaml

class SemanticExpander:
    def __init__(self, path: str | Path):
        self.groups = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    def expand(self, domain: str, query: str, limit: int = 16) -> list[str]:
        output = []
        def visit(value):
            if isinstance(value, dict):
                for item in value.values():
                    visit(item)
            elif isinstance(value, list) and all(isinstance(x, str) for x in value):
                # Trigger only an existing alias, never expand every field in the domain.
                if any(len(term) >= 2 and term.casefold() in query.casefold() for term in value):
                    for term in value:
                        if term.casefold() not in query.casefold() and term not in output:
                            output.append(term)
        domain_data = self.groups.get(domain, {})
        for name, group in domain_data.items():
            if name.endswith("_aliases"):
                visit(group)
        return output[:limit]

"""### Build an offline expedition through the SDK's import graph.

Read source with AST rather than loading SDK modules or their dependencies.
"""

import ast
import json
import sys
from pathlib import Path


def describe(path: Path) -> dict:
    """Extract module narration and top-level planets without executing code."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    planets = []
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            bases = [ast.unparse(base) for base in node.bases]
            bases.extend(ast.unparse(keyword) for keyword in node.keywords)
            signature = f"class {node.name}({', '.join(bases)})"
        elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
            signature = f"{prefix} {node.name}({ast.unparse(node.args)})"
            if node.returns:
                signature += f" -> {ast.unparse(node.returns)}"
        else:
            continue
        if node.type_params:
            signature = signature.replace(
                node.name,
                f"{node.name}[{', '.join(map(ast.unparse, node.type_params))}]",
                1,
            )
        doc = ast.get_docstring(node) or ""
        planets.append(
            {
                "name": node.name,
                "kind": "class" if isinstance(node, ast.ClassDef) else "function",
                "signature": signature,
                "summary": doc.splitlines()[0] if doc else "",
                "docstring": doc,
            }
        )
    return {"docstring": ast.get_docstring(tree) or "", "planets": planets}


def atlas(dependencies: dict, root: Path) -> dict:
    """Join pydeps lanes with source descriptions, retaining isolated modules."""
    modules = {}
    for path in sorted((root / "src/stargazer").rglob("*.py")):
        parts = list(path.relative_to(root / "src").with_suffix("").parts)
        package = parts[-1] == "__init__"
        if package:
            parts.pop()
        name = ".".join(parts)
        modules[name] = {
            **describe(path),
            "path": path.relative_to(root).as_posix(),
            "sector": name if package else name.rpartition(".")[0],
            "imports": [],
            "imported_by": [],
        }
    # Both fields describe the same directed edges. Union them to retain lanes
    # when pydeps omits an empty field, and exclude non-SDK or phantom nodes.
    edges = set()
    for name, record in dependencies.items():
        edges.update((name, target) for target in record.get("imports", []))
        edges.update((source, name) for source in record.get("imported_by", []))
    for source, target in sorted(edges):
        if source in modules and target in modules and source != target:
            modules[source]["imports"].append(target)
            modules[target]["imported_by"].append(source)
    return modules


def main() -> None:
    """Inline the atlas, renderer, and interface into one portable HTML file."""
    directory = Path(__file__).resolve().parent
    root = directory.parent.parent
    dependencies = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    data = json.dumps(atlas(dependencies, root), ensure_ascii=True).replace(
        "<", "\\u003c"
    )
    vendor = Path(sys.argv[2]).read_text(encoding="utf-8")
    script = (directory / "explore.js").read_text(encoding="utf-8")
    template = (directory / "explore.html").read_text(encoding="utf-8")
    # Escaping closing tags prevents source docstrings or vendor text from
    # terminating inline script elements inside the HTML parser.
    page = template.replace(
        "<!-- ATLAS -->", f'<script id="atlas" type="application/json">{data}</script>'
    )
    page = page.replace(
        "<!-- SCRIPTS -->",
        "<script>"
        + (vendor + "\n" + script).replace("</script", "<\\/script")
        + "</script>",
    )
    (root / "diagrams/explore.html").write_text(page, encoding="utf-8")


if __name__ == "__main__":
    main()

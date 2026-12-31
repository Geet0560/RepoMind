import ast
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Symbol:
    name: str
    qualified_name: str
    kind: str
    path: str
    start_line: int
    end_line: int
    imports: tuple[str, ...] = ()
    parent: str | None = None


@dataclass
class ParsedModule:
    path: str
    source: str
    symbols: list[Symbol]
    imports: list[str]
    calls: list[tuple[str, str, int, str]]
    syntax_error: str | None = None
    # local name -> (module, imported attribute or None, relative level)
    bindings: dict[str, tuple[str, str | None, int]] = field(default_factory=dict)
    class_bases: dict[str, list[str]] = field(default_factory=dict)
    # functions and classes passed as values, e.g. Depends(check_permissions)
    references: list[tuple[str, str, int]] = field(default_factory=list)


class _Visitor(ast.NodeVisitor):
    def __init__(self, path: str, source: str):
        self.path = path
        self.source = source
        self.symbols: list[Symbol] = []
        self.imports: list[str] = []
        self.calls: list[tuple[str, str, int, str]] = []
        self.bindings: dict[str, tuple[str, str | None, int]] = {}
        self.class_bases: dict[str, list[str]] = {}
        self.references: list[tuple[str, str, int]] = []
        self._scope: list[str] = []

    def visit_Import(self, node: ast.Import):
        for alias in node.names:
            self.imports.append(alias.name)
            if alias.asname:
                self.bindings[alias.asname] = (alias.name, None, 0)
            else:
                head = alias.name.split(".")[0]
                self.bindings[head] = (head, None, 0)

    def visit_ImportFrom(self, node: ast.ImportFrom):
        module = "." * (node.level or 0) + (node.module or "")
        for alias in node.names:
            self.imports.append(f"{module}.{alias.name}" if module else alias.name)
            self.bindings[alias.asname or alias.name] = (node.module or "", alias.name, node.level or 0)

    def visit_ClassDef(self, node: ast.ClassDef):
        qname = ".".join([*self._scope, node.name])
        parent = ".".join(self._scope) if self._scope else None
        self.symbols.append(Symbol(node.name, qname, "class", self.path,
                                   _first_line(node), getattr(node, "end_lineno", node.lineno),
                                   parent=parent))
        self.class_bases[qname] = [name for base in node.bases if (name := _call_name(base))]
        self._scope.append(node.name)
        self.generic_visit(node)
        self._scope.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef):
        self._visit_function(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef):
        self._visit_function(node)

    def _visit_function(self, node: ast.FunctionDef | ast.AsyncFunctionDef):
        qname = ".".join([*self._scope, node.name])
        parent = ".".join(self._scope) if self._scope else None
        kind = "method" if parent in self.class_bases else "function"
        self.symbols.append(Symbol(node.name, qname, kind, self.path,
                                   _first_line(node), getattr(node, "end_lineno", node.lineno),
                                   parent=parent))
        self._scope.append(node.name)
        self.generic_visit(node)
        self._scope.pop()

    def visit_Call(self, node: ast.Call):
        owner = ".".join(self._scope) if self._scope else "<module>"
        name = _call_name(node.func)
        if name:
            confidence = "medium" if name.startswith("?.") else "high"
            self.calls.append((owner, name, node.lineno, confidence))
        for argument in [*node.args, *(keyword.value for keyword in node.keywords)]:
            if isinstance(argument, (ast.Name, ast.Attribute)) and (value := _call_name(argument)):
                self.references.append((owner, value, argument.lineno))
        self.generic_visit(node)


def _first_line(node) -> int:
    """Decorators (routes, permissions, caching) are part of a definition."""
    return min([node.lineno, *(decorator.lineno for decorator in node.decorator_list)])


def _call_name(node: ast.expr) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = _call_name(node.value)
        if base:
            return f"{base}.{node.attr}"
        if isinstance(node.value, ast.Call) and _call_name(node.value.func) == "super":
            return f"super().{node.attr}"
        return f"?.{node.attr}"
    return ""


def parse_python_file(path: Path, repo_root: Path) -> ParsedModule:
    relative = path.relative_to(repo_root).as_posix()
    try:
        source = path.read_text(encoding="utf-8-sig")
        tree = ast.parse(source, filename=relative)
    except SyntaxError as exc:
        return ParsedModule(relative, "", [], [], [], f"{exc.msg} at line {exc.lineno}")
    except UnicodeDecodeError as exc:
        return ParsedModule(relative, "", [], [], [], str(exc))
    visitor = _Visitor(relative, source)
    visitor.visit(tree)
    return ParsedModule(
        relative, source, visitor.symbols, visitor.imports, visitor.calls,
        bindings=visitor.bindings, class_bases=visitor.class_bases, references=visitor.references,
    )

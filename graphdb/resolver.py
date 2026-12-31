"""Static call, reference and inheritance resolution.

A link is only drawn when scope, imports or the class hierarchy justify it.
The one exception, a method name that is unique in the repository called on an
unknown object, is marked with low confidence.
"""

from pathlib import PurePosixPath

# Names too generic to link on name alone (dict.get, list.append, file.read ...).
COMMON_NAMES = {
    "add", "all", "any", "append", "clear", "close", "commit", "copy", "count", "create", "decode", "delete",
    "encode", "execute", "extend", "filter", "find", "first", "format", "get", "index", "items", "join",
    "keys", "load", "loads", "dump", "dumps", "open", "pop", "read", "remove", "replace", "run", "save",
    "search", "send", "set", "sort", "split", "start", "stop", "strip", "update", "values", "write",
}


class Resolver:
    def __init__(self, modules):
        self.modules = {m.path: m for m in modules}
        self.symbols = {(m.path, s.qualified_name): s for m in modules for s in m.symbols}
        self.by_name: dict[str, list[tuple[str, str]]] = {}
        for path, qualified in self.symbols:
            self.by_name.setdefault(qualified.split(".")[-1], []).append((path, qualified))
        self.module_names = self._module_names()

    def _module_names(self) -> dict[str, str]:
        """Dotted name to path, including unambiguous suffixes for src/ layouts."""
        exact, suffixes = {}, {}
        for path in self.modules:
            parts = list(PurePosixPath(path).with_suffix("").parts)
            if parts[-1] == "__init__":
                parts = parts[:-1]
            if not parts:
                continue
            exact[".".join(parts)] = path
            for start in range(1, len(parts)):
                suffixes.setdefault(".".join(parts[start:]), set()).add(path)
        unique = {name: next(iter(paths)) for name, paths in suffixes.items() if len(paths) == 1}
        return {**unique, **exact}

    def module_path(self, importer: str, module: str, level: int) -> str | None:
        if level:
            base = list(PurePosixPath(importer).parent.parts)
            base = base[: len(base) - (level - 1)] if level > 1 else base
            module = ".".join([*base, *filter(None, module.split("."))])
        return self.module_names.get(module)

    def _lookup(self, path: str, name: str, depth: int = 0) -> tuple[str, str | None] | None:
        """A name as seen at module level: (path, symbol) or (path, None) for a module."""
        if (path, name) in self.symbols:
            return path, name
        binding = self.modules[path].bindings.get(name)
        if not binding or depth > 3:
            return None
        module, attribute, level = binding
        if attribute is None:
            target = self.module_path(path, module, level)
            return (target, None) if target else None
        submodule = self.module_path(path, f"{module}.{attribute}" if module else attribute, level)
        if submodule:
            return submodule, None
        target = self.module_path(path, module, level)
        return self._lookup(target, attribute, depth + 1) if target else None

    def method(self, path: str, class_name: str, name: str, seen=None, inherited_only=False):
        seen = set() if seen is None else seen
        if (path, class_name) in seen:
            return None
        seen.add((path, class_name))
        if not inherited_only and (path, f"{class_name}.{name}") in self.symbols:
            return path, f"{class_name}.{name}"
        for base in self.bases(path, class_name):
            found = self.method(base[0], base[1], name, seen)
            if found:
                return found
        return None

    def bases(self, path: str, class_name: str) -> list[tuple[str, str]]:
        found = []
        for base in self.modules[path].class_bases.get(class_name, []):
            target = self.dotted(path, base)
            if target and target[1] and self.symbols[target].kind == "class":
                found.append(target)
        return found

    def dotted(self, path: str, expression: str) -> tuple[str, str | None] | None:
        head, *rest = expression.split(".")
        current = self._lookup(path, head)
        for part in rest:
            if current is None:
                return None
            module, symbol = current
            if symbol is None:
                current = self._lookup(module, part)
            elif self.symbols[current].kind == "class":
                current = self.method(module, symbol, part)
            else:
                return None
        return current

    def enclosing_class(self, path: str, owner: str) -> str | None:
        parts = owner.split(".")
        while parts:
            symbol = self.symbols.get((path, ".".join(parts)))
            if symbol and symbol.kind == "class":
                return symbol.qualified_name
            parts.pop()
        return None

    def resolve(self, path: str, owner: str, target: str) -> tuple[tuple[str, str], str] | None:
        """Returns ((path, symbol), confidence) or None when it cannot be justified."""
        parts = target.split(".")
        name = parts[-1]
        if parts[0] in {"self", "cls", "super()"}:
            own = self.enclosing_class(path, owner)
            if own and len(parts) == 2:
                found = self.method(path, own, name, inherited_only=parts[0] == "super()")
                return (found, "high") if found else None
            return self._unique(name) if len(parts) > 2 else None

        if len(parts) == 1:
            scope = owner.split(".") if owner != "<module>" else []
            while scope:
                key = (path, ".".join([*scope, name]))
                if key in self.symbols and self.symbols[(path, ".".join(scope))].kind != "class":
                    return key, "high"
                scope.pop()

        found = self.dotted(path, target) if parts[0] != "?" else None
        if found and found[1]:
            return found, "high"
        # An imported module or package we do not have: never guess by name.
        if len(parts) == 1 or parts[0] in self.modules[path].bindings:
            return None
        return self._unique(name)

    def _unique(self, name: str) -> tuple[tuple[str, str], str] | None:
        matches = self.by_name.get(name, [])
        if len(matches) != 1 or name in COMMON_NAMES or name.startswith("__"):
            return None
        return (matches[0], "low") if self.symbols[matches[0]].kind == "method" else None

"""Static counts of the Studio package, so that "better" in the D-0 measuring net is measurable.

Refs #1612 (architecture option D, package D-0 part iii). Reads source files only; nothing is
imported from ``commander_lab``, nothing is written unless ``--out`` is given. Every count is
defined in the docstring of the function that computes it; the recorded values and the command
that produced them are in ``docs/research/studio_architecture_counts_20261119.md``.

The import graph functions (``studio_import_graph``, ``cyclic_components``,
``qualification_imports``) are also what ``tests/architecture/test_layer_boundaries.py`` checks
against its recorded baseline, so the counts here and the architecture test measure the same way.

Usage::

    python scripts/studio_architecture_counts.py [--repo PATH] [--out FILE]
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import io
import json
import re
import subprocess
import sys
import tokenize
from collections.abc import Iterable, Mapping, Sequence
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STUDIO_PACKAGE = "commander_lab.studio"
QUALIFICATION_PACKAGE = "commander_lab.qualification"
SQL_METHODS = frozenset({"execute", "executemany", "executescript"})
DUPLICATION_WINDOW = 6
DUPLICATION_MIN_LINE = 8


def line_count(path: Path) -> int:
    """Lines as ``wc -l`` counts them for a file that ends in a newline (``str.splitlines``)."""
    return len(path.read_text(encoding="utf-8", errors="replace").splitlines())


def _module_name(root: Path, path: Path) -> str:
    return ".".join(path.relative_to(root).with_suffix("").parts)


@lru_cache(maxsize=512)
def _parse_source(source: str) -> ast.Module:
    return ast.parse(source)


def _parse(path: Path) -> ast.Module:
    """The tree of a file, shared between equal sources: callers read it, none changes it."""
    try:
        return _parse_source(path.read_text(encoding="utf-8"))
    except SyntaxError as exc:
        exc.filename = str(path)
        raise


def _import_targets(module: str, node: ast.AST, package: str) -> list[str]:
    """Package-internal targets (dotted, relative to ``package``) of one import statement.

    ``from . import x`` and ``from commander_lab.studio import x`` name ``x`` as a target (it may
    be a submodule; ``studio_import_graph`` drops names that are not modules). Imports of other
    packages give no target here.
    """
    parts = module.split(".")
    targets: list[str] = []
    if isinstance(node, ast.ImportFrom):
        if node.level > 0:
            base = parts[:-1]
            if node.level > 1:
                if node.level - 1 > len(base):
                    return []
                base = base[: len(base) - (node.level - 1)]
            if node.module:
                targets.append(".".join([*base, *node.module.split(".")]))
            else:
                targets.extend(".".join([*base, alias.name]) for alias in node.names)
        elif node.module and (node.module == package or node.module.startswith(package + ".")):
            sub = node.module[len(package) :].lstrip(".")
            if sub:
                targets.append(sub)
            else:
                targets.extend(alias.name for alias in node.names)
    elif isinstance(node, ast.Import):
        targets.extend(
            alias.name[len(package) + 1 :]
            for alias in node.names
            if alias.name.startswith(package + ".")
        )
    return [target.strip(".") for target in targets if target.strip(".")]


@lru_cache(maxsize=1024)
def _studio_import_targets_in_source(
    source: str, module: str, package: str
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    tree = _parse_source(source)
    top_nodes = set(map(id, tree.body))
    all_targets: dict[str, None] = {}
    top_targets: dict[str, None] = {}
    for node in ast.walk(tree):
        if not isinstance(node, ast.Import | ast.ImportFrom):
            continue
        is_top = id(node) in top_nodes
        for target in _import_targets(module, node, package):
            all_targets[target] = None
            if is_top:
                top_targets[target] = None
    return tuple(all_targets), tuple(top_targets)


def studio_import_graph(
    studio_root: Path, package: str = STUDIO_PACKAGE
) -> tuple[dict[str, set[str]], int]:
    """Module-level import graph of the ``studio`` package and the number of lazy edges.

    A node is a module under ``studio_root`` (``builder``, ``web``, a subpackage module as
    ``a.b``). Every import statement found by ``ast.walk`` counts, so an import inside a function
    body or under ``if TYPE_CHECKING:`` is an edge as well. A target that is not a module is
    reduced to its longest module prefix (``from .store import X`` -> ``store``); a name that
    is no module at all is dropped (``from commander_lab.studio import StudioStore``). Self
    edges are dropped. The second value counts the distinct edges that exist only through an
    import that is not a top-level statement of its module.
    """
    sources = sorted(studio_root.rglob("*.py"))
    known = {_module_name(studio_root, path) for path in sources}

    def resolve(target: str) -> str:
        while target and target not in known:
            target = target.rsplit(".", 1)[0] if "." in target else ""
        return target

    graph: dict[str, set[str]] = {name: set() for name in known}
    top_level: dict[str, set[str]] = {name: set() for name in known}
    for path in sources:
        module = _module_name(studio_root, path)
        try:
            all_targets, top_targets = _studio_import_targets_in_source(
                path.read_text(encoding="utf-8"), module, package
            )
        except SyntaxError as exc:
            exc.filename = str(path)
            raise
        for target in all_targets:
            resolved = resolve(target)
            if resolved and resolved != module:
                graph[module].add(resolved)
        for target in top_targets:
            resolved = resolve(target)
            if resolved and resolved != module:
                top_level[module].add(resolved)
    lazy_only = sum(len(graph[name] - top_level[name]) for name in known)
    return graph, lazy_only


def cyclic_components(graph: Mapping[str, Iterable[str]]) -> list[list[str]]:
    """Strongly connected components with more than one module, each sorted, largest first.

    Iterative Tarjan, so a deep graph cannot hit the recursion limit. Ties in size are ordered
    by the first module name, so the result is deterministic.
    """
    edges = {node: sorted(set(targets)) for node, targets in graph.items()}
    for targets in list(edges.values()):
        for target in targets:
            edges.setdefault(target, [])
    index: dict[str, int] = {}
    low: dict[str, int] = {}
    on_stack: set[str] = set()
    stack: list[str] = []
    components: list[list[str]] = []
    counter = 0
    for start in sorted(edges):
        if start in index:
            continue
        work: list[tuple[str, int]] = [(start, 0)]
        while work:
            node, position = work.pop()
            if position == 0:
                index[node] = low[node] = counter
                counter += 1
                stack.append(node)
                on_stack.add(node)
            targets = edges[node]
            if position < len(targets):
                work.append((node, position + 1))
                target = targets[position]
                if target not in index:
                    work.append((target, 0))
                elif target in on_stack:
                    low[node] = min(low[node], index[target])
                continue
            if low[node] == index[node]:
                component: list[str] = []
                while True:
                    member = stack.pop()
                    on_stack.discard(member)
                    component.append(member)
                    if member == node:
                        break
                if len(component) > 1:
                    components.append(sorted(component))
            if work:
                parent = work[-1][0]
                low[parent] = min(low[parent], low[node])
    return sorted(components, key=lambda members: (-len(members), members[0]))


@lru_cache(maxsize=1024)
def _qualification_imports_in_source(
    source: str, module: str, package: str
) -> tuple[tuple[str, int], ...]:
    full = f"{STUDIO_PACKAGE}.{module}".split(".")
    tree = _parse_source(source)
    aliases = _import_function_aliases(tree)
    found: dict[str, int] = {}
    for node in ast.walk(tree):
        names: list[str] = []
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            import_source: str | None = None
            if node.level == 0:
                import_source = node.module
            elif node.level < len(full):
                base = full[: len(full) - node.level]
                import_source = ".".join([*base, *([node.module] if node.module else [])])
            if import_source and (
                import_source == package or import_source.startswith(package + ".")
            ):
                names = [import_source]
            elif import_source:
                names = [f"{import_source}.{alias.name}" for alias in node.names]
        elif isinstance(node, ast.Call):
            names = _dynamic_import_names(node, aliases, full[:-1], package)
        for name in names:
            if name == package or name.startswith(package + "."):
                key = f"{module} -> {name}"
                found[key] = found.get(key, 0) + 1
    return tuple(sorted(found.items()))


def qualification_imports(
    studio_root: Path, package: str = QUALIFICATION_PACKAGE
) -> dict[str, int]:
    """Import statements under ``studio_root`` that reach the qualification package.

    Key ``"<studio module> -> <imported module>"``, value the number of such statements (an
    import in a function body counts). Matches ``commander_lab.qualification`` and its
    submodules exactly; ``commander_lab.bridge_qualification`` is a different module and does
    not match. Also matched: ``from commander_lab import qualification`` (a parent package
    importing the name), the relative forms ``from ..qualification import x`` and
    ``from .. import qualification``, and the dynamic forms of ``_dynamic_import_names``:
    ``importlib.import_module("commander_lab.qualification…")`` / ``__import__(...)`` with a
    constant string, ``__import__("commander_lab", fromlist=["qualification"])``,
    ``import_module(".qualification", "commander_lab")`` (relative name, constant or
    ``__package__`` package) and the same calls through a local alias (``from importlib import
    import_module as im``, ``import importlib as il``, ``im2 = importlib.import_module``).

    Static boundaries, not seen: a module name or package built at run time (a variable or an
    f-string), ``getattr(importlib, "import_module")``, an import function passed as an
    argument or stored in a container, ``exec``/``eval`` of import text, and attribute access on
    an imported parent package (``import commander_lab`` then ``commander_lab.qualification``).
    The studio import
    graph (``studio_import_graph``) follows import statements only, no dynamic import at all.
    """
    found: dict[str, int] = {}
    for path in sorted(studio_root.rglob("*.py")):
        module = _module_name(studio_root, path)
        try:
            items = _qualification_imports_in_source(
                path.read_text(encoding="utf-8"), module, package
            )
        except SyntaxError as exc:
            exc.filename = str(path)
            raise
        for key, count in items:
            found[key] = found.get(key, 0) + count
    return dict(sorted(found.items()))


IMPORT_FUNCTIONS = frozenset({"import_module", "__import__"})
_IMPORT_FUNCTION_SOURCES = frozenset({"importlib", "builtins"})


def _import_function_kind(expression: ast.expr, aliases: Mapping[str, str]) -> str | None:
    """``"import_module"`` or ``"__import__"`` if the expression names one of them: the bare name
    or an attribute of that name on any receiver, or a local alias from ``aliases``."""
    if isinstance(expression, ast.Attribute) and expression.attr in IMPORT_FUNCTIONS:
        return expression.attr
    if isinstance(expression, ast.Name):
        if expression.id in IMPORT_FUNCTIONS:
            return expression.id
        return aliases.get(expression.id)
    return None


def _import_function_aliases(tree: ast.Module) -> dict[str, str]:
    """Local names bound to an import function of ``importlib``/``builtins``: ``from importlib
    import import_module as im`` and plain assignments such as ``im = importlib.import_module``
    (also ``a = b`` of an alias). Per file, not per scope."""
    aliases: dict[str, str] = {}
    assignments: list[ast.Assign] = []
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.ImportFrom)
            and node.level == 0
            and node.module in _IMPORT_FUNCTION_SOURCES
        ):
            for alias in node.names:
                if alias.name in IMPORT_FUNCTIONS and alias.asname:
                    aliases[alias.asname] = alias.name
        elif isinstance(node, ast.Assign):
            assignments.append(node)
    changed = True
    while changed:
        changed = False
        for assignment in assignments:
            kind = _import_function_kind(assignment.value, aliases)
            if kind is None:
                continue
            for target in assignment.targets:
                if isinstance(target, ast.Name) and aliases.get(target.id) != kind:
                    aliases[target.id] = kind
                    changed = True
    return aliases


def _constant_text(node: ast.expr | None, package: Sequence[str]) -> str | None:
    """The string a constant expression denotes; ``__package__`` is the package of the module
    being read (``package``), everything else that is not a string constant is unknown."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.Name) and node.id == "__package__":
        return ".".join(package)
    return None


def _call_argument(node: ast.Call, position: int, keyword: str) -> ast.expr | None:
    if len(node.args) > position and not isinstance(node.args[position], ast.Starred):
        return node.args[position]
    return next((item.value for item in node.keywords if item.arg == keyword), None)


def _dynamic_import_names(
    node: ast.Call, aliases: Mapping[str, str], package: Sequence[str], watched: str
) -> list[str]:
    """Absolute module names a call of ``import_module`` / ``__import__`` with constant
    arguments imports (empty: no such call, or an argument that is not constant).

    ``import_module("a.b")`` and ``__import__("a.b")`` give ``a.b``; ``import_module(".b", "a")``
    resolves the relative name against the constant package (``__package__`` means ``package``,
    the package of the module being read); ``__import__("a", fromlist=["b"])`` gives ``a.b``
    (``fromlist`` as constant list or tuple of strings), or ``a`` alone if ``a`` is already
    ``watched`` or inside it, as ``from a import b`` counts there.
    """
    kind = _import_function_kind(node.func, aliases)
    if kind is None:
        return []
    name = _constant_text(_call_argument(node, 0, "name"), package)
    if name is None:
        return []
    if kind == "import_module":
        if not name.startswith("."):
            return [name]
        anchor = _constant_text(_call_argument(node, 1, "package"), package)
        level = len(name) - len(name.lstrip("."))
        if not anchor or level > len(anchor.split(".")):
            return []
        parts = anchor.split(".")
        base = parts[: len(parts) - (level - 1)]
        rest = name[level:]
        return [".".join([*base, rest]) if rest else ".".join(base)]
    fromlist = _call_argument(node, 3, "fromlist")
    if isinstance(fromlist, ast.List | ast.Tuple) and not (
        name == watched or name.startswith(watched + ".")
    ):
        return [
            f"{name}.{item.value}"
            for item in fromlist.elts
            if isinstance(item, ast.Constant) and isinstance(item.value, str)
        ]
    return [name]


def any_uses(paths: Iterable[Path]) -> int:
    """``ast.Name`` with id ``Any`` plus ``ast.Attribute`` with attr ``Any`` (as in
    ``tests/unit/test_any_usage_ratchet.py``; import statements are not counted)."""
    total = 0
    for path in paths:
        for node in ast.walk(_parse(path)):
            if (isinstance(node, ast.Name) and node.id == "Any") or (
                isinstance(node, ast.Attribute) and node.attr == "Any"
            ):
                total += 1
    return total


def function_return_annotations(paths: Iterable[Path]) -> tuple[int, int]:
    """(functions with a return annotation, all functions); nested functions and methods count."""
    annotated = total = 0
    for path in paths:
        for node in ast.walk(_parse(path)):
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                total += 1
                annotated += node.returns is not None
    return annotated, total


def type_ignores(path: Path) -> int:
    """Comments that contain ``type: ignore`` (found by ``tokenize``, so a string is no hit)."""
    source = path.read_text(encoding="utf-8")
    tokens = tokenize.generate_tokens(io.StringIO(source).readline)
    return sum(
        1 for token in tokens if token.type == tokenize.COMMENT and "type: ignore" in token.string
    )


def sql_calls(path: Path) -> int:
    """Calls of a method named ``execute``, ``executemany`` or ``executescript`` (any receiver)."""
    return sum(
        1
        for node in ast.walk(_parse(path))
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in SQL_METHODS
    )


def keyword_uses(path: Path, keyword: str) -> int:
    """Call keywords with this name (``response_model=...``)."""
    return sum(
        1
        for node in ast.walk(_parse(path))
        if isinstance(node, ast.Call) and any(item.arg == keyword for item in node.keywords)
    )


#: The full-game runner's modules under ``engine/rules`` (``private_runner_accesses``).
RUNNER_MODULES = ("full_game.py", "full_game_batch.py")


def _private(name: str) -> bool:
    return name.startswith("_") and not name.startswith("__")


@lru_cache(maxsize=1024)
def _defined_names_in_source(source: str) -> frozenset[str]:
    names: set[str] = set()
    for node in ast.walk(_parse_source(source)):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            names.add(node.name)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    names.add(target.id)
                elif isinstance(target, ast.Attribute):
                    names.add(target.attr)
        elif isinstance(node, ast.AnnAssign | ast.AugAssign):
            if isinstance(node.target, ast.Name):
                names.add(node.target.id)
            elif isinstance(node.target, ast.Attribute):
                names.add(node.target.attr)
    return frozenset(names)


def _defined_names(paths: Iterable[Path]) -> set[str]:
    names: set[str] = set()
    for path in paths:
        try:
            names.update(_defined_names_in_source(path.read_text(encoding="utf-8")))
        except SyntaxError as exc:
            exc.filename = str(path)
            raise
    return names


def private_engine_accesses(studio_paths: list[Path], engine_paths: list[Path]) -> list[str]:
    """Places where Studio code reaches a private name of the engine package.

    A hit is (a) ``from commander_lab.engine... import _name``, (b) an attribute access
    ``obj._name`` or (c) a ``getattr``/``hasattr`` call with the constant ``"_name"``, (b) and
    (c) only in a Studio module that imports from ``commander_lab.engine``, where ``obj`` is not
    ``self``/``cls``/``super()`` and ``_name`` (single leading underscore, not a dunder) is
    defined in the engine package (def, class or assignment) and not defined in any Studio
    module. A Studio subclass that overrides an engine method is not an access here (see
    ``private_engine_overrides``); a call of an engine method on an engine object is. Returns
    ``"<file>:<line> <name>"`` entries.
    """
    engine_names = {name for name in _defined_names(engine_paths) if _private(name)}
    studio_names = _defined_names(studio_paths)
    hits: list[str] = []
    for path in studio_paths:
        tree = _parse(path)
        imports_engine = False
        for node in ast.walk(tree):
            module = (
                node.module
                if isinstance(node, ast.ImportFrom)
                else (node.names[0].name if isinstance(node, ast.Import) else None)
            )
            if module and module.startswith("commander_lab.engine"):
                imports_engine = True
                if isinstance(node, ast.ImportFrom):
                    hits.extend(
                        f"{path.name}:{node.lineno} {alias.name}"
                        for alias in node.names
                        if _private(alias.name)
                    )
        if not imports_engine:
            continue
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Attribute) and _private(node.attr)):
                continue
            receiver = node.value
            if isinstance(receiver, ast.Name) and receiver.id in {"self", "cls"}:
                continue
            if (
                isinstance(receiver, ast.Call)
                and isinstance(receiver.func, ast.Name)
                and receiver.func.id == "super"
            ):
                continue
            if node.attr in engine_names and node.attr not in studio_names:
                hits.append(f"{path.name}:{node.lineno} {node.attr}")
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id in {"getattr", "hasattr"}
                and len(node.args) >= 2
                and isinstance(node.args[1], ast.Constant)
                and isinstance(node.args[1].value, str)
                and _private(node.args[1].value)
                and node.args[1].value in engine_names
                and node.args[1].value not in studio_names
            ):
                hits.append(f"{path.name}:{node.lineno} {node.args[1].value}")
    return sorted(hits, key=_site_key)


#: Built-ins that reach an attribute by a constant name.
_NAME_ACCESS_CALLS = frozenset({"getattr", "hasattr", "setattr", "delattr"})


@lru_cache(maxsize=1024)
def _private_runner_hits_in_source(
    source: str, runner_names: frozenset[str], runner_modules: frozenset[str]
) -> tuple[tuple[int, str], ...]:
    hits: list[tuple[int, str]] = []
    for node in ast.walk(_parse_source(source)):
        if isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if module.rsplit(".", 1)[-1] in runner_modules and (
                node.level > 0 or module.startswith("commander_lab.engine")
            ):
                hits.extend(
                    (node.lineno, alias.name) for alias in node.names if _private(alias.name)
                )
        elif isinstance(node, ast.Attribute) and node.attr in runner_names:
            receiver = node.value
            if isinstance(receiver, ast.Name) and receiver.id in {"self", "cls"}:
                continue
            if (
                isinstance(receiver, ast.Call)
                and isinstance(receiver.func, ast.Name)
                and receiver.func.id == "super"
            ):
                continue
            hits.append((node.lineno, node.attr))
        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in _NAME_ACCESS_CALLS
            and len(node.args) >= 2
            and isinstance(node.args[1], ast.Constant)
            and isinstance(node.args[1].value, str)
            and node.args[1].value in runner_names
        ):
            hits.append((node.lineno, node.args[1].value))
    return tuple(hits)


def private_runner_accesses(paths: list[Path], runner_paths: list[Path]) -> list[str]:
    """Places in ``paths`` that reach a private name of the full-game runner modules (D-3, #1663).

    ``runner_paths`` are the runner's modules (``engine/rules/full_game.py`` and
    ``full_game_batch.py``); a runner name is a single-underscore name defined there (def,
    class or assignment, ``self._x = ...`` included). A hit is (a) ``from <runner module> import
    _name`` (absolute or relative; a module counts by its last dotted part, so
    ``from .full_game_pilot.common import _StrictModel`` is not a runner import), (b) an
    attribute ``obj._name``, read or written, where ``obj`` is not ``self``/``cls``/``super()``,
    or (c) ``getattr``/``hasattr``/``setattr``/``delattr`` with the constant ``"_name"``.
    Stricter than ``private_engine_accesses``: a runner name is a hit even when the scanned
    file defines the same name itself (that exclusion hid ``runner._validated_policy`` in
    ``play.py``). ``"<file>:<line> <name>"`` entries.
    """
    runner_names = frozenset(name for name in _defined_names(runner_paths) if _private(name))
    runner_modules = frozenset(path.stem for path in runner_paths)
    hits: list[str] = []
    for path in paths:
        try:
            file_hits = _private_runner_hits_in_source(
                path.read_text(encoding="utf-8"), runner_names, runner_modules
            )
        except SyntaxError as exc:
            exc.filename = str(path)
            raise
        hits.extend(f"{path.name}:{lineno} {name}" for lineno, name in file_hits)
    return sorted(hits, key=_site_key)


def _site_key(site: str) -> tuple[str, int, str]:
    place, name = site.split(" ", 1)
    file_name, line = place.rsplit(":", 1)
    return file_name, int(line), name


@lru_cache(maxsize=1024)
def _override_classes_in_source(
    source: str,
) -> tuple[tuple[str, frozenset[str], bool, tuple[tuple[int, str], ...]], ...]:
    tree = _parse_source(source)
    engine_imports = {
        alias.asname or alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        and node.module
        and node.module.startswith("commander_lab.engine")
        for alias in node.names
    }
    found: list[tuple[str, frozenset[str], bool, tuple[tuple[int, str], ...]]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            bases = frozenset(
                base.id if isinstance(base, ast.Name) else base.attr
                for base in node.bases
                if isinstance(base, ast.Name | ast.Attribute)
            )
            direct = bool(bases & engine_imports) or any(
                isinstance(base, ast.Attribute)
                and "commander_lab.engine" in ast.unparse(base.value)
                for base in node.bases
            )
            private_methods = tuple(
                (item.lineno, item.name)
                for item in node.body
                if isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef) and _private(item.name)
            )
            found.append((node.name, bases, direct, private_methods))
    return tuple(found)


def private_engine_overrides(studio_paths: list[Path], engine_paths: list[Path]) -> list[str]:
    """Private methods (single underscore) of Studio classes derived from an engine class, whose
    name the engine package also defines: a Studio subclass that overrides engine internals.
    A class is engine-derived if a base (bare name or ``module.Name``) is imported from
    ``commander_lab.engine``, or, transitively, is an engine-derived Studio class (by class
    name across all Studio modules, so a subclass of ``play._RecordingRunner`` in another module
    counts). ``"<file>:<line> <name>"``.
    """
    engine_names = {name for name in _defined_names(engine_paths) if _private(name)}
    classes: list[tuple[Path, str, frozenset[str], bool, tuple[tuple[int, str], ...]]] = []
    for path in studio_paths:
        try:
            entries = _override_classes_in_source(path.read_text(encoding="utf-8"))
        except SyntaxError as exc:
            exc.filename = str(path)
            raise
        for name, bases, direct, private_methods in entries:
            classes.append((path, name, bases, direct, private_methods))
    derived = {name for _path, name, _bases, direct, _methods in classes if direct}
    changed = True
    while changed:
        changed = False
        for _path, name, bases, _direct, _methods in classes:
            if name not in derived and bases & derived:
                derived.add(name)
                changed = True
    hits: list[str] = []
    for path, name, _bases, _direct, private_methods in classes:
        if name not in derived:
            continue
        hits.extend(
            f"{path.name}:{lineno} {method_name}"
            for lineno, method_name in private_methods
            if method_name in engine_names
        )
    return sorted(hits, key=_site_key)


def duplication(paths: Iterable[Path]) -> dict[str, object]:
    """Exact clone share: windows of ``DUPLICATION_WINDOW`` normalised significant lines that
    occur more than once. A significant line is at least ``DUPLICATION_MIN_LINE`` characters
    after stripping, is not a comment (``#`` for Python, ``//`` otherwise), with whitespace runs
    collapsed. Every line inside a repeated window counts once as duplicated."""
    occurrences: dict[str, list[tuple[str, int]]] = {}
    total = 0
    for path in paths:
        comment = "#" if path.suffix == ".py" else "//"
        lines = []
        for raw in path.read_text(encoding="utf-8", errors="replace").split("\n"):
            stripped = raw.strip()
            if stripped.startswith(comment) or len(stripped) < DUPLICATION_MIN_LINE:
                continue
            lines.append(re.sub(r"\s+", " ", stripped))
        total += len(lines)
        for start in range(len(lines) - DUPLICATION_WINDOW + 1):
            window = "\n".join(lines[start : start + DUPLICATION_WINDOW])
            digest = hashlib.sha256(window.encode("utf-8")).hexdigest()
            occurrences.setdefault(digest, []).append((str(path), start))
    duplicated: set[tuple[str, int]] = set()
    cross_file: set[tuple[str, int]] = set()
    for places in occurrences.values():
        if len(places) < 2:
            continue
        files = {name for name, _ in places}
        for name, start in places:
            for offset in range(start, start + DUPLICATION_WINDOW):
                duplicated.add((name, offset))
                if len(files) > 1:
                    cross_file.add((name, offset))
    share = round(100 * len(duplicated) / total, 1) if total else 0.0
    cross = round(100 * len(cross_file) / total, 1) if total else 0.0
    return {
        "significant_lines": total,
        "duplicated_lines": len(duplicated),
        "duplicated_percent": share,
        "cross_file_percent": cross,
    }


def _calls_which_node(function: ast.AST) -> bool:
    for node in ast.walk(function):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "which"
            and node.args
            and isinstance(node.args[0], ast.Constant)
            and node.args[0].value == "node"
        ):
            return True
    return False


def js_executing_tests(test_paths: Iterable[Path]) -> list[str]:
    """Test functions that run JavaScript with ``node``.

    A function "runs node" if its body calls ``<x>.which("node")`` (the repository's way to
    find the binary before ``subprocess.run``), or calls by bare name a module-level function
    of the same file that runs node (transitively). Counted are the ``test_*`` functions that
    run node, as ``"<file>::<test>"``.
    """
    found: list[str] = []
    for path in test_paths:
        tree = _parse(path)
        functions = {
            node.name: node
            for node in tree.body
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
        }
        runs = {name for name, node in functions.items() if _calls_which_node(node)}
        changed = True
        while changed:
            changed = False
            for name, node in functions.items():
                if name in runs:
                    continue
                called = {
                    call.func.id
                    for call in ast.walk(node)
                    if isinstance(call, ast.Call) and isinstance(call.func, ast.Name)
                }
                if called & runs:
                    runs.add(name)
                    changed = True
        found.extend(f"{path.name}::{name}" for name in sorted(runs) if name.startswith("test_"))
    return sorted(found)


def _files(root: Path, pattern: str) -> list[Path]:
    return sorted(path for path in root.glob(pattern) if path.is_file())


def _size(paths: list[Path]) -> dict[str, int]:
    return {"files": len(paths), "lines": sum(line_count(path) for path in paths)}


def _git_head(repo: Path) -> str:
    try:
        return subprocess.run(
            ["git", "-C", str(repo), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "UNKNOWN"


def collect(repo: Path) -> dict[str, object]:
    """All counts for the checkout at ``repo``."""
    source = repo / "src" / "commander_lab"
    studio = source / "studio"
    studio_py = _files(studio, "**/*.py")
    studio_js = _files(studio / "static", "**/*.js")
    engine_py = _files(source / "engine", "**/*.py")
    studio_tests = _files(repo / "tests" / "unit", "test_studio*.py")
    graph, lazy_only = studio_import_graph(studio)
    components = cyclic_components(graph)
    annotated, functions = function_return_annotations(studio_py)
    sql = {_module_name(studio, path): sql_calls(path) for path in studio_py}
    ignores = {_module_name(studio, path): type_ignores(path) for path in studio_py}
    js_tests = js_executing_tests(_files(repo / "tests", "**/test_*.py"))
    private = private_engine_accesses(studio_py, engine_py)
    overrides = private_engine_overrides(studio_py, engine_py)
    runner_py = [source / "engine" / "rules" / name for name in RUNNER_MODULES]
    series_runner = private_runner_accesses(
        [source / "engine" / "rules" / "full_game_series.py"], runner_py
    )
    studio_runner = private_runner_accesses(studio_py, runner_py)
    return {
        "repo_head": _git_head(repo),
        "sizes": {
            "src_commander_lab_py": _size(_files(source, "**/*.py")),
            "studio_py": _size(studio_py),
            "studio_static_js": _size(studio_js),
            "engine_py": _size(engine_py),
            "qualification_src_py": _size(_files(source / "qualification", "**/*.py")),
            "tests_unit_py": _size(_files(repo / "tests" / "unit", "**/*.py")),
            "tests_unit_test_studio_py": _size(studio_tests),
        },
        "studio_any_uses": any_uses(studio_py),
        "studio_functions": functions,
        "studio_functions_with_return_annotation": annotated,
        "studio_type_ignore_comments": sum(ignores.values()),
        "studio_type_ignore_by_module": {k: v for k, v in sorted(ignores.items()) if v},
        "studio_sql_calls": sum(sql.values()),
        "studio_modules_with_sql_calls": sum(1 for value in sql.values() if value),
        "studio_sql_calls_by_module": {
            k: v for k, v in sorted(sql.items(), key=lambda kv: (-kv[1], kv[0])) if v
        },
        "studio_web_response_model_keywords": keyword_uses(studio / "web.py", "response_model"),
        "studio_private_engine_accesses": len(private),
        "studio_private_engine_access_sites": private,
        "studio_private_engine_overrides": len(overrides),
        "studio_private_engine_override_sites": overrides,
        "full_game_series_private_runner_access_sites": series_runner,
        "studio_private_runner_accesses": len(studio_runner),
        "studio_private_runner_access_sites": studio_runner,
        "studio_import_graph": {
            "modules": len(graph),
            "edges": sum(len(targets) for targets in graph.values()),
            "edges_only_through_nested_imports": lazy_only,
            "cyclic_components": len(components),
            "largest_cyclic_component": len(components[0]) if components else 0,
            "cyclic_component_members": components,
        },
        "studio_qualification_imports": qualification_imports(studio),
        "duplication_window_6": {
            "studio_py": duplication(studio_py),
            "studio_static_js": duplication(studio_js),
            "engine_py": duplication(engine_py),
            "tests_unit_test_studio_py": duplication(studio_tests),
        },
        "js_executing_test_functions": len(js_tests),
        "js_executing_test_function_names": js_tests,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--repo", type=Path, default=ROOT, help="checkout to measure")
    parser.add_argument("--out", type=Path, help="write the JSON here instead of stdout")
    args = parser.parse_args(argv)
    text = json.dumps(collect(args.repo.resolve()), indent=1, ensure_ascii=False) + "\n"
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

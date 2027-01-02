"""Conservative AST audit for direct phonemization output literals."""

from __future__ import annotations

import argparse
import ast
import json
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass
from pathlib import Path

PUBLIC_CALLS = frozenset({"phonemize_prepared", "phonemize"})
PHONEMIZE_METHODS = frozenset({"phonemize", "phonemize_prepared"})
# Exact reviewed exceptions keyed by path, function, and assertion expression.
ALLOWLIST: dict[tuple[str, str, str], str] = {}


@dataclass(frozen=True)
class Finding:
    path: str
    function: str
    line: int
    expression: str
    reason: str


def _call_name(node: ast.AST) -> str | None:
    if not isinstance(node, ast.Call):
        return None
    func = node.func
    if isinstance(func, ast.Name) and func.id in PUBLIC_CALLS:
        return func.id
    if isinstance(func, ast.Attribute):
        if func.attr in PHONEMIZE_METHODS:
            return f".{func.attr}"
        if isinstance(func.value, ast.Name) and func.value.id in PUBLIC_CALLS:
            return f"{func.value.id}.{func.attr}"
    return None


def _is_result_expression(node: ast.AST, results: set[str]) -> bool:
    if isinstance(node, ast.Name) and node.id in results:
        return True
    if isinstance(node, ast.Attribute) and node.attr == "phonemes":
        return _is_result_expression(node.value, results) or bool(
            _call_name(node.value)
        )
    if isinstance(node, ast.Call):
        name = _call_name(node)
        if name in PUBLIC_CALLS or name in {f".{m}" for m in PHONEMIZE_METHODS}:
            return True
        if name in {f"{c}.phonemes" for c in PUBLIC_CALLS}:
            return True
    return False


def _assigned_result_names(node: ast.AST) -> set[str]:
    names: set[str] = set()
    for child in ast.walk(node):
        if isinstance(child, ast.Assign) and _is_result_expression(child.value, names):
            for target in child.targets:
                if isinstance(target, ast.Name):
                    names.add(target.id)
    return names


def _literal_comparison(node: ast.AST, results: set[str]) -> ast.Constant | None:
    if not isinstance(node, ast.Compare) or len(node.ops) != 1:
        return None
    if not isinstance(node.ops[0], (ast.Eq, ast.NotEq)):
        return None
    left, right = node.left, node.comparators[0]
    if (
        isinstance(right, ast.Constant)
        and isinstance(right.value, str)
        and _is_result_expression(left, results)
    ):
        return right
    if (
        isinstance(left, ast.Constant)
        and isinstance(left.value, str)
        and _is_result_expression(right, results)
    ):
        return left
    return None


def audit_source(
    source: str,
    *,
    path: str,
    allowlist: Mapping[tuple[str, str, str], str] = ALLOWLIST,
) -> list[Finding]:
    tree = ast.parse(source, filename=path)
    findings: list[Finding] = []
    for function in ast.walk(tree):
        if not isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        results = _assigned_result_names(function)
        for statement in ast.walk(function):
            if not isinstance(statement, ast.Assert):
                continue
            literal = _literal_comparison(statement.test, results)
            if literal is None:
                continue
            expression = ast.unparse(statement.test)
            key = (path, function.name, expression)
            if key in allowlist:
                continue
            findings.append(
                Finding(
                    path=path,
                    function=function.name,
                    line=statement.lineno,
                    expression=expression,
                    reason=(
                        f"direct equality against output literal {literal.value!r} "
                        "from a public phonemization call"
                    ),
                )
            )
    return sorted(findings, key=lambda item: (item.path, item.line, item.expression))


def stale_allowlist_entries(
    findings: Iterable[Finding],
    *,
    allowlist: Mapping[tuple[str, str, str], str] = ALLOWLIST,
) -> list[tuple[str, str, str]]:
    observed = {(item.path, item.function, item.expression) for item in findings}
    return sorted(key for key in allowlist if key not in observed)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="*", type=Path)
    parser.add_argument("--blocking", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    paths = args.paths or [Path("tests")]
    findings: list[Finding] = []
    for path in paths:
        files = [path] if path.is_file() else sorted(path.rglob("*.py"))
        for file_path in files:
            relative = file_path.as_posix()
            findings.extend(
                audit_source(
                    file_path.read_text(encoding="utf-8"),
                    path=relative,
                    allowlist=ALLOWLIST,
                )
            )
    stale = stale_allowlist_entries(findings, allowlist=ALLOWLIST)
    if args.json:
        print(
            json.dumps(
                {
                    "findings": [asdict(item) for item in findings],
                    "stale_allowlist": [list(item) for item in stale],
                },
                ensure_ascii=False,
                indent=2,
                sort_keys=True,
            )
        )
    else:
        for item in findings:
            print(f"{item.path}:{item.line}: {item.function}: {item.expression}")
        for key in stale:
            print(f"stale allowlist entry: {key!r}")
    if stale or (args.blocking and findings):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

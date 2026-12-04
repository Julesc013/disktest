#!/usr/bin/env python3
"""Reproducible static inventory; counts are review leads, not defect scores."""
import argparse
import ast
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import platform
import subprocess


def digest(data):
    return hashlib.sha256(data).hexdigest()


def owned_nodes(node):
    yield node
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            continue
        yield from owned_nodes(child)


class Inventory(ast.NodeVisitor):
    def __init__(self):
        self.scope = []
        self.functions = []
        self.classes = []
        self.clones = defaultdict(list)

    def visit_ClassDef(self, node):
        name = '.'.join(self.scope + [node.name])
        self.classes.append({'symbol': name, 'line': node.lineno,
            'end_line': node.end_lineno, 'span_lines': node.end_lineno - node.lineno + 1,
            'direct_methods': sum(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) for n in node.body),
            'annotated_fields': [n.target.id for n in node.body
                                 if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name)]})
        self.scope.append(node.name)
        self.generic_visit(node)
        self.scope.pop()

    def visit_FunctionDef(self, node):
        name = '.'.join(self.scope + [node.name])
        nodes = list(owned_nodes(node))
        row = {'symbol': name, 'line': node.lineno, 'end_line': node.end_lineno,
               'span_lines': node.end_lineno - node.lineno + 1,
               'owned_ast_nodes': len(nodes),
               'owned_if_nodes': sum(isinstance(n, ast.If) for n in nodes),
               'owned_loop_nodes': sum(isinstance(n, (ast.For, ast.AsyncFor, ast.While)) for n in nodes),
               'owned_handlers': sum(isinstance(n, ast.ExceptHandler) for n in nodes),
               'return_annotation': node.returns is not None}
        self.functions.append(row)
        body = node.body
        if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) and isinstance(body[0].value.value, str):
            body = body[1:]
        if len(body) >= 3:
            fingerprint = digest('\n'.join(ast.dump(n, include_attributes=False) for n in body).encode())
            self.clones[fingerprint].append({'symbol': name, 'line': node.lineno})
        self.scope.append(node.name)
        self.generic_visit(node)
        self.scope.pop()

    visit_AsyncFunctionDef = visit_FunctionDef


def inspect(path):
    raw = path.read_bytes()
    text = raw.decode('utf-8')
    tree = ast.parse(text)
    inventory = Inventory()
    inventory.visit(tree)
    nodes = list(ast.walk(tree))
    calls = Counter(n.func.id for n in nodes if isinstance(n, ast.Call) and isinstance(n.func, ast.Name))
    handlers = Counter('bare' if n.type is None else ast.dump(n.type, include_attributes=False)
                       for n in nodes if isinstance(n, ast.ExceptHandler))
    strings = Counter(n.value for n in nodes if isinstance(n, ast.Constant)
                      and isinstance(n.value, str) and len(n.value) >= 12)
    return {'file': path.name, 'sha256': digest(raw), 'bytes': len(raw),
            'physical_lines': len(text.splitlines()),
            'top_level_functions': sum(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) for n in tree.body),
            'top_level_classes': sum(isinstance(n, ast.ClassDef) for n in tree.body),
            'total_function_definitions': len(inventory.functions),
            'lambda_expressions': sum(isinstance(n, ast.Lambda) for n in nodes),
            'global_statements': [{'line': n.lineno, 'names': n.names} for n in nodes if isinstance(n, ast.Global)],
            'dynamic_access_calls': {name: calls[name] for name in ('getattr', 'setattr', 'hasattr', 'globals')},
            'exception_handler_types': dict(handlers),
            'classes': sorted(inventory.classes, key=lambda n: -n['span_lines']),
            'functions': sorted(inventory.functions, key=lambda n: -n['span_lines']),
            'identical_body_candidates': [rows for rows in inventory.clones.values() if len(rows) > 1],
            'repeated_long_string_candidates': [{'value': value, 'occurrences': count}
                 for value, count in strings.most_common() if count >= 5][:50]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path.cwd())
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--baseline-ref', default='HEAD', help='Git source revision to verify against')
    args = parser.parse_args()
    root = args.root.resolve()
    paths = ('disktest.py', 'install.py', 'tools/disktest_launcher.py',
             'tools/capture_startup.py', 'tools/verify_release08.py')
    records = [dict(inspect(root / name), file=name) for name in paths]
    commit = subprocess.check_output(['git', '-C', str(root), 'rev-parse', 'HEAD']).decode().strip()
    baseline = subprocess.check_output(['git', '-C', str(root), 'rev-parse', args.baseline_ref]).decode().strip()
    unchanged = all(digest((root / row['file']).read_bytes()) == row['sha256'] for row in records)
    matches = {row['file']: digest(subprocess.check_output(['git', '-C', str(root), 'show',
                baseline + ':' + row['file']])) == row['sha256'] for row in records}
    if not unchanged or not all(matches.values()):
        raise SystemExit('Source changed during inventory or differs from the requested baseline')
    report = {'schema': 1, 'scope': 'Static AST inventory; no code execution or physical access',
              'python': platform.python_version(), 'checkout_commit': commit,
              'audited_source_commit': baseline, 'source_unchanged': unchanged,
              'files_match_baseline': matches,
              'generator_sha256': digest(Path(__file__).read_bytes()),
              'method': {'spans': 'Physical lines, inclusive; function spans include nested definitions.',
                         'owned_counts': 'Exclude nested definitions; these are not cyclomatic-complexity scores.',
                         'clones': 'Exact AST bodies after removing a leading docstring, at least three top-level statements; semantics still need review.',
                         'strings': 'Repeated literals are candidates, not proof that a constant or data file is needed.'},
              'files': records}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    runtime = records[0]
    print(json.dumps({key: runtime[key] for key in ('bytes', 'physical_lines', 'top_level_functions',
         'top_level_classes', 'total_function_definitions', 'lambda_expressions', 'dynamic_access_calls')}))


if __name__ == '__main__':
    main()

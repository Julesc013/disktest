"""Compare the structure of two authored applications without executing either.

Counts include comments and blank lines. Decisions count explicit if/loop,
conditional expression, exception handler and Boolean connector nodes. Local
imports appear separately from load-time dependencies. Matching bodies are
review leads, never authority to merge separate policies or evidence readers.
"""
import ast
from collections import defaultdict
import json
from pathlib import Path
import subprocess
import sys


def sources(ref):
    root = Path(__file__).resolve().parents[1]
    def git(*args):
        return subprocess.check_output(("git", *args), cwd=root)
    revision = git("rev-parse", "--verify", ref+"^{commit}").decode().strip()
    names = git("ls-tree", "-r", "--name-only", revision, "source/disktest", "install.py").decode()
    for path in names.splitlines():
        if path.endswith(".py"):
            yield path, git("show", revision+":"+path).decode()


def audit(ref):
    modules = {}
    matches = defaultdict(list)
    imports = defaultdict(set)
    for path, source in sources(ref):
        name = path.split("source/")[-1][:-3].replace("/", ".")
        tree = ast.parse(source)
        counts = dict(lines=len(source.splitlines()), statements=0, branches=0,
                      nesting=0, handlers=0, assignments=0, functions=0, local_imports=0)

        def visit(node, depth=0, local=False):
            if isinstance(node, ast.If) and isinstance(node.test, ast.Name) and node.test.id == "TYPE_CHECKING":
                for child in node.orelse:
                    visit(child, depth, local)
                return
            counts["statements"] += isinstance(node, ast.stmt)
            counts["assignments"] += isinstance(node, (ast.Assign, ast.AugAssign, ast.AnnAssign))
            counts["handlers"] += isinstance(node, ast.ExceptHandler)
            if isinstance(node, (ast.If, ast.For, ast.While, ast.IfExp, ast.ExceptHandler)):
                depth += 1
                counts["branches"] += 1
            if isinstance(node, ast.BoolOp):
                counts["branches"] += len(node.values)-1
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                local = True
                depth = 0
                counts["functions"] += 1
                if node.end_lineno-node.lineno >= 5:
                    matches[tuple(map(ast.dump, node.body))].append([name, node.name, node.lineno])
            if isinstance(node, ast.ImportFrom) and node.level:
                prefix = name.split(".")[:-node.level]
                targets = [node.module] if node.module else [item.name for item in node.names]
                if local:
                    counts["local_imports"] += 1
                else:
                    imports[name].update(".".join(prefix+[target]) for target in targets)
            counts["nesting"] = max(depth, counts["nesting"])
            for child in ast.iter_child_nodes(node):
                visit(child, depth, local)

        visit(tree)
        modules[name] = counts
    # Compute mutual reachability, retaining only non-singleton groups.
    closure = {key: set(imports[key]) for key in modules}
    for via in modules:
        for targets in closure.values():
            if via in targets:
                targets.update(closure[via])
    cycles = {tuple(sorted(n for n in modules if n in deps and key in closure[n]))
              for key, deps in closure.items() if key in deps}
    runtime = [row for name, row in modules.items() if name != "install"]
    totals = {k: (max if k == "nesting" else sum)(row[k] for row in runtime) for k in runtime[0]}
    return dict(input=ref, application=totals, modules=modules,
                matching_bodies=[group for group in matches.values() if len(group)>1],
                load_cycles=sorted(cycles))


if __name__ == "__main__":
    print(json.dumps([audit(ref) for ref in sys.argv[1:] or ["HEAD"]], indent=2))

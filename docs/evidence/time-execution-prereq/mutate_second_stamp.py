"""Mutation check of the second-stamp decision logic: every mutant of second_stamp.py, and of the block of check_t3_readiness.py that wires it in, runs selftest_second_stamp.py on a copy of docs/. A mutant is KILLED when the
self-test does not report 'all as expected'. Operators: a need() guard made true, and/or swapped, an operand dropped, a comparison inverted, a `not` removed, a returned state changed, a True/False/int constant changed.
Usage: mutate_second_stamp.py [--jobs N]. Exit: 0 every mutant killed, 1 survivors, 2 the unmutated control failed."""
import ast, concurrent.futures, copy, os, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
REL = os.path.relpath(HERE, ROOT)
STATES = ["NOT_DECLARED", "PREPARED_FOR_OWNER_GO", "GO_RECORDED", "ATTEMPTED", "RESPONSE_RECORDED", "FAILED_CHECK_RECORDED", "PASSED_CHECK_RECORDED", "OWNER_ACCEPTANCE_RECORDED", "INVALID"]
INVERSE = {ast.Eq: ast.NotEq, ast.NotEq: ast.Eq, ast.Is: ast.IsNot, ast.IsNot: ast.Is, ast.In: ast.NotIn, ast.NotIn: ast.In, ast.Lt: ast.GtE, ast.GtE: ast.Lt, ast.Gt: ast.LtE, ast.LtE: ast.Gt, ast.LtE: ast.Gt}


def mutations(node):
    """the changes this node allows, as (description, function that returns the replacement)"""
    if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "need":
        yield "guard removed", lambda n: ast.Call(n.func, [ast.Constant(True), n.args[1]], [])
    if isinstance(node, ast.BoolOp):
        yield "and/or swapped", lambda n: ast.BoolOp(ast.Or() if isinstance(n.op, ast.And) else ast.And(), n.values)
        for i in range(len(node.values)):
            yield "operand %d dropped" % i, lambda n, i=i: (lambda v: v[0] if len(v) == 1 else ast.BoolOp(n.op, v))([x for j, x in enumerate(n.values) if j != i])
    if isinstance(node, ast.Compare):
        for i, op in enumerate(node.ops):
            if type(op) in INVERSE:
                yield "comparison inverted", lambda n, i=i: ast.Compare(n.left, [INVERSE[type(o)]() if j == i else o for j, o in enumerate(n.ops)], n.comparators)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        yield "not removed", lambda n: n.operand
    if isinstance(node, ast.IfExp):
        yield "branches swapped", lambda n: ast.IfExp(n.test, n.orelse, n.body)
    if isinstance(node, ast.Constant):
        v = node.value
        if v in STATES:
            yield "state changed", lambda n: ast.Constant(STATES[(STATES.index(n.value) + 1) % len(STATES)])
        elif v is True or v is False:
            yield "bool flipped", lambda n: ast.Constant(not n.value)
        elif type(v) is int:
            yield "int changed", lambda n: ast.Constant(n.value + 1)


def variants(source, keep=lambda node: True):
    tree = ast.parse(source)
    sites = [(i, d) for i, node in enumerate(ast.walk(tree)) if keep(node) for d, _ in mutations(node)]
    for index, desc in sites:
        t = ast.parse(source)
        target = list(ast.walk(t))[index]
        make = dict(mutations(target))[desc]

        class Swap(ast.NodeTransformer):
            def visit(self, node):
                if node is target:
                    return ast.copy_location(make(node), node)
                return self.generic_visit(node)

        yield "line %d: %s" % (getattr(target, "lineno", 0), desc), ast.unparse(ast.fix_missing_locations(Swap().visit(t)))


def run(files):
    """the self-test on a copy of docs/ with the given files replaced; True when it passed"""
    with tempfile.TemporaryDirectory() as d:
        shutil.copytree(os.path.join(ROOT, "docs"), os.path.join(d, "docs"), ignore=shutil.ignore_patterns("__pycache__"))
        for name, text in files.items():
            with open(os.path.join(d, REL, name), "w", encoding="utf-8") as f:
                f.write(text)
        scratch = os.path.join(d, "tmp")                      # a killed self-test cannot clean up: its temporary trees go with this directory
        os.mkdir(scratch)
        p = subprocess.Popen([sys.executable, "-u", os.path.join(d, REL, "selftest_second_stamp.py")], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=dict(os.environ, TMPDIR=scratch))
        passed = False
        for line in p.stdout:
            if " FAIL " in line:                                  # one failed case kills the mutant: do not run the rest
                p.kill(); break
            passed = passed or line.startswith("self-test: all as expected")
        return p.wait() == 0 and passed


def unlisted_states(source):
    """states the module returns that STATES does not know: no state-change mutant would be made for them"""
    values = [n.value for n in ast.walk(ast.parse(source)) if isinstance(n, ast.Return) and n.value is not None]
    values = [v.elts[0] if isinstance(v, ast.Tuple) and v.elts else v for v in values]                              # state(...) returns (state, defect, digest)
    returned = {v.value for v in values if isinstance(v, ast.Constant) and isinstance(v.value, str)}
    return sorted(returned - set(STATES))


def main():
    jobs = int(sys.argv[sys.argv.index("--jobs") + 1]) if "--jobs" in sys.argv else (os.cpu_count() or 2)
    module = open(os.path.join(HERE, "second_stamp.py"), encoding="utf-8").read()
    check = open(os.path.join(HERE, "check_t3_readiness.py"), encoding="utf-8").read()
    if unlisted_states(module):
        print("CONTROL FAILED: states without a state-change mutant: %s" % ", ".join(unlisted_states(module))); return 2
    lines = check.splitlines()
    first = next(i for i, l in enumerate(lines, 1) if l.strip() == "import second_stamp")
    last = next(i for i, l in enumerate(lines, 1) if i > first and l.strip() == 'if "--first-stamp" in argv:') - 1
    control = {"second_stamp.py": ast.unparse(ast.parse(module)), "check_t3_readiness.py": ast.unparse(ast.parse(check))}
    if not run(control):
        print("CONTROL FAILED: the unmutated, re-printed sources do not pass"); return 2
    mutants = [("second_stamp.py", d, t) for d, t in variants(module)]
    mutants += [("check_t3_readiness.py", d, t) for d, t in variants(check, lambda n: first <= getattr(n, "lineno", 0) <= last)]
    with concurrent.futures.ThreadPoolExecutor(jobs) as pool:
        passed = list(pool.map(lambda m: run({m[0]: m[2]}), mutants))
    survivors = [(f, d) for (f, d, _), ok in zip(mutants, passed) if ok]
    for f in ("second_stamp.py", "check_t3_readiness.py"):
        total = sum(1 for m in mutants if m[0] == f)
        print("%s: %d mutants, %d killed, %d survived" % (f, total, total - sum(1 for s in survivors if s[0] == f), sum(1 for s in survivors if s[0] == f)))
    for f, d in survivors:
        print("SURVIVED %s %s" % (f, d))
    return 1 if survivors else 0


if __name__ == "__main__":
    sys.exit(main())

"""Mutation check of the second-stamp decision logic: every mutant of second_stamp.py, and of the block of check_t3_readiness.py that wires it in, runs selftest_second_stamp.py on a copy of docs/. A mutant is KILLED when the
self-test does not report 'all as expected'. Operators: a need() guard made true, and/or swapped, an operand dropped, a comparison inverted, a `not` removed, a returned state changed, a True/False/int constant changed.
Usage: mutate_second_stamp.py [--jobs N] [--shard I/N --out FILE | --merge DIR]. Exit: 0 every mutant killed, 1 survivors, 2 the unmutated control failed."""
import ast, concurrent.futures, contextlib, copy, glob, hashlib, json, os, shutil, signal, subprocess, sys, tempfile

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


running = set()


def kill(p):
    with contextlib.suppress(ProcessLookupError, PermissionError):
        os.killpg(p.pid, signal.SIGKILL)


@contextlib.contextmanager
def workspace():
    """the one directory everything of this run lies in; it goes away at the end, also when the run is interrupted or terminated (not after SIGKILL)"""
    def stop(*_):
        for p in list(running):
            kill(p)
        sys.exit(2)

    before = {s: signal.signal(s, stop) for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)}
    with tempfile.TemporaryDirectory(prefix="cic-mutation-") as d:
        try:
            yield d
        finally:
            for p in list(running):
                kill(p)
            for s, handler in before.items():
                signal.signal(s, handler)


def run(files, root, rel=REL, selftest="selftest_second_stamp.py"):
    """the self-test on a copy of docs/ (under root) with the given files replaced; True when it passed"""
    with tempfile.TemporaryDirectory(dir=root) as d:
        shutil.copytree(os.path.join(ROOT, "docs"), os.path.join(d, "docs"), ignore=shutil.ignore_patterns("__pycache__"))     # a recorded preflight is part of the records the self-test reads
        for name, text in files.items():
            with open(os.path.join(d, rel, name), "w", encoding="utf-8") as f:
                f.write(text)
        scratch, home = os.path.join(d, "tmp"), os.path.join(d, "home")   # a killed self-test cannot clean up: its trees go with this directory
        os.mkdir(scratch)
        os.mkdir(home)                                                    # no mutant writes into the real home
        env = dict(os.environ, TMPDIR=scratch, HOME=home, XDG_STATE_HOME=os.path.join(home, "state"), PYTHONDONTWRITEBYTECODE="1")
        p = subprocess.Popen([sys.executable, "-u", os.path.join(d, rel, selftest)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env, start_new_session=True)
        running.add(p)
        passed = False
        try:
            for line in p.stdout:
                if " FAIL " in line:                                  # one failed case kills the mutant: do not run the rest
                    break
                passed = passed or line.startswith("self-test: all as expected")
            else:
                p.wait()
        finally:
            failed_early = p.poll() is None
            kill(p)                                                   # with everything it started
            p.wait()
            running.discard(p)
        return passed and not failed_early and p.returncode == 0


def unlisted_states(source):
    """states the module returns that STATES does not know: no state-change mutant would be made for them"""
    values = [n.value for n in ast.walk(ast.parse(source)) if isinstance(n, ast.Return) and n.value is not None]
    values = [v.elts[0] if isinstance(v, ast.Tuple) and v.elts else v for v in values]                              # state(...) returns (state, defect, digest)
    returned = {v.value for v in values if isinstance(v, ast.Constant) and isinstance(v.value, str)}
    return sorted(returned - set(STATES))


def option(name):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else None


def fingerprint(mutants):
    return hashlib.sha256(json.dumps(mutants).encode("utf-8")).hexdigest()


def merged(mutants, folder):
    """the survivors of a run split into shards; None unless EVERY mutant of this very list ran exactly once"""
    parts = []
    for path in sorted(glob.glob(os.path.join(folder, "**", "shard-*.json"), recursive=True)):
        with open(path, encoding="utf-8") as f:
            parts.append(json.load(f))
    of = parts[0]["of"] if parts else 0
    ran = [i for p in parts for i in p["ran"]]
    if not parts or sorted(p["shard"] for p in parts) != list(range(of)) or any(p["of"] != of or p["fingerprint"] != fingerprint(mutants) for p in parts) or sorted(ran) != list(range(len(mutants))):
        print("CONTROL FAILED: the shards do not cover this list of mutants exactly once (%d parts)" % len(parts))
        return None
    return sorted(i for p in parts for i in p["survived"])


def evaluate(mutants, control, one):
    """(survivors as indices, exit code). --shard i/n --out FILE runs a part and writes it; --merge DIR judges the parts; neither: everything here"""
    jobs = int(option("--jobs") or os.cpu_count() or 2)
    if option("--merge"):
        survivors = merged(mutants, option("--merge"))
        return survivors, 2 if survivors is None else 0
    shard, of = (int(v) for v in (option("--shard") or "0/1").split("/"))
    ran = list(range(len(mutants)))[shard::of]
    with workspace() as root:
        if not one(control, root):
            print("CONTROL FAILED: the unmutated, re-printed sources do not pass")
            return None, 2
        with concurrent.futures.ThreadPoolExecutor(jobs) as pool:
            passed = list(pool.map(lambda i: one({mutants[i][0]: mutants[i][-1]}, root), ran))
    survivors = [i for i, ok in zip(ran, passed) if ok]
    if option("--shard"):
        with open(option("--out"), "w", encoding="utf-8") as f:
            json.dump({"shard": shard, "of": of, "fingerprint": fingerprint(mutants), "ran": ran, "survived": survivors}, f)
        print("shard %d of %d: %d mutants run, %d survived (judged by the merge)" % (shard, of, len(ran), len(survivors)))
        return None, 0
    return survivors, 0


def main():
    module = open(os.path.join(HERE, "second_stamp.py"), encoding="utf-8").read()
    check = open(os.path.join(HERE, "check_t3_readiness.py"), encoding="utf-8").read()
    if unlisted_states(module):
        print("CONTROL FAILED: states without a state-change mutant: %s" % ", ".join(unlisted_states(module))); return 2
    lines = check.splitlines()
    first = next(i for i, l in enumerate(lines, 1) if l.strip() == "import second_stamp")
    last = next(i for i, l in enumerate(lines, 1) if i > first and l.strip() == 'if "--first-stamp" in argv:') - 1
    control = {"second_stamp.py": ast.unparse(ast.parse(module)), "check_t3_readiness.py": ast.unparse(ast.parse(check))}
    mutants = [("second_stamp.py", d, t) for d, t in variants(module)]
    mutants += [("check_t3_readiness.py", d, t) for d, t in variants(check, lambda n: first <= getattr(n, "lineno", 0) <= last)]
    alive, rc = evaluate(mutants, control, run)
    if alive is None:
        return rc
    survivors = [(mutants[i][0], mutants[i][1]) for i in alive]
    for f in ("second_stamp.py", "check_t3_readiness.py"):
        total = sum(1 for m in mutants if m[0] == f)
        print("%s: %d mutants, %d killed, %d survived" % (f, total, total - sum(1 for s in survivors if s[0] == f), sum(1 for s in survivors if s[0] == f)))
    for f, d in survivors:
        print("SURVIVED %s %s" % (f, d))
    return 1 if survivors else 0


if __name__ == "__main__":
    sys.exit(main())

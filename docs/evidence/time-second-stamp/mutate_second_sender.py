"""Mutation check of send_second_stamp.py and verify_second_stamp.py: every mutant runs selftest_second_sender.py on a copy of docs/ (same operators, isolation and clean-up as ../time-execution-prereq/mutate_second_stamp.py; the
self-test itself keeps every process on 127.0.0.1). A survivor is accepted only if mutants-accepted.json names it (by file, kind and the text of its line) with the reason why it cannot weaken a decision. Exit: 0 every mutant killed or
accepted, 1 an unaccepted survivor, 2 the unmutated control failed."""
import ast, concurrent.futures, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "time-execution-prereq"))
import mutate_second_stamp as shared

FILES = ("send_second_stamp.py", "verify_second_stamp.py")


def main():
    jobs = int(sys.argv[sys.argv.index("--jobs") + 1]) if "--jobs" in sys.argv else (os.cpu_count() or 2)
    rel = os.path.relpath(HERE, shared.ROOT)
    with open(os.path.join(HERE, "mutants-accepted.json"), encoding="utf-8") as f:
        accepted = json.load(f)
    mutants, control = [], {}
    for name in FILES:
        with open(os.path.join(HERE, name), encoding="utf-8") as f:
            source = f.read()
        control[name] = ast.unparse(ast.parse(source))
        lines = source.splitlines()
        for description, text in shared.variants(source):
            number, kind = description.split(": ", 1)
            mutants.append((name, kind, lines[int(number.split()[1]) - 1].strip(), int(number.split()[1]), text))
    with shared.workspace() as root:
        one = lambda files: shared.run(files, root, rel, "selftest_second_sender.py")
        if not one(control):
            print("CONTROL FAILED: the unmutated, re-printed sources do not pass"); return 2
        with concurrent.futures.ThreadPoolExecutor(jobs) as pool:
            passed = list(pool.map(lambda m: one({m[0]: m[4]}), mutants))
    survivors = [m for m, ok in zip(mutants, passed) if ok]
    unaccepted, used = [], set()
    for name, kind, line, number, _ in survivors:
        hit = [i for i, a in enumerate(accepted) if a["file"] == name and a["kind"] == kind and a["line"] in line]
        used.update(hit)
        if not hit:
            unaccepted.append("%s line %d: %s | %s" % (name, number, kind, line))
    for name in FILES:
        total = sum(1 for m in mutants if m[0] == name)
        alive = sum(1 for m in survivors if m[0] == name)
        print("%s: %d mutants, %d killed, %d survived" % (name, total, total - alive, alive))
    print("accepted survivors: %d, unaccepted: %d" % (len(survivors) - len(unaccepted), len(unaccepted)))
    for line in unaccepted:
        print("SURVIVED " + line)
    for i, a in enumerate(accepted):
        if i not in used:
            print("NOTE not needed this run: %s %s | %s" % (a["file"], a["kind"], a["line"]), file=sys.stderr)
    return 1 if unaccepted else 0


if __name__ == "__main__":
    sys.exit(main())

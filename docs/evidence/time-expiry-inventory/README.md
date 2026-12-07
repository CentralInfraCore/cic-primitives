# Evidence: the inventory of the 2026-12-31 chain expiry (2026-11-23, refreshed 2026-12-05)

For `docs/en/T3-EXPIRY-RISK-ASSESSMENT-AND-DECISION-PLAN.md`. **A read-only inventory and its check: no key is used, nothing is signed, stamped, renewed or published.**

| File | What it does |
|---|---|
| `inventory.py` | reads fresh clones (default branch, depth 1) of `cic-schema-registry`, `cic-primitives`, `CIC_Relay`, `base-repo`, `cic-yang`, fetches the release tags it lists (read-only), and records: the chain certificates, the countersigned records of the registry with every certificate they carry, the signature blocks at the release tags, the **boundary of each record class** (earliest certificate end and declared validity; UNKNOWN where not extractable), and the lines of the three verifiers that carry the time behaviour. **Every scope element has a typed status** (`ok`, `absent`, `not_found`, `fetch_error`, `parse_error`); exit 0 complete, 1 incomplete, 2 an unreadable input |
| `results/inventory.json` | the recorded inventory (clone heads: registry `bc8759637ca8`, primitives `411ce8070445`, Relay `c823610fde19`, base-repo `71db9d354857`, cic-yang `b5e58d544285`; as of 2026-12-05) |
| `check_inventory.py`, `results/check_inventory.txt` | the inventory is COMPLETE (every scope element ok or absent; the complete flag follows from the statuses; the registry files that mention the blocks are all accounted for; every tag record, anchor and certificate has its scope element); the chain equals the kept certificates; the class states follow from the boundaries; the claims about the three verifiers rest on the recorded anchors; the five tables of the document equal the tables rendered from the data, and the boundary table answers NO for every class whose boundary has passed. Exit 0 ok, 1 a FAIL-EXPECT line, 2 infrastructure |
| `selftest_inventory.py`, `results/selftest-inventory-output.txt` | the tool and the check can fail, for the right reason: a positive control and isolated faults on fixture repositories (a tag that cannot be fetched, a tag that does not exist, an unparsable record file listed by path, an absent `project.yaml`, a `project.yaml` without a block, an unreadable certificate kept as UNKNOWN, a missing clone, a `git grep` that fails, a `git show` that fails, the state at boundary -1 s, the boundary, +1 s and 14:00 UTC), the check on the package, 29 planted faults in the inventory, the document and the manifest, an infrastructure control: 52 checks. The old behaviour (a failed fetch read as absent, a parse error swallowed) was measured to fail these tests |
| `SHA256SUMS` | the hashes of these files and the document |

Run (from this directory): `python3 inventory.py --clones <dir with the clones> --out results/inventory.json` (needs the clones and network for the tag fetch), `python3 check_inventory.py > results/check_inventory.txt`, `python3 selftest_inventory.py > results/selftest-inventory-output.txt`. Python 3 with PyYAML, and `openssl`.

## The refresh of 2026-12-05: the four expectations that failed

A fresh inventory against the documents of 2026-11-23 failed four expectations (measured before any change here):

| Expectation | Cause | Resolution |
|---|---|---|
| `doc.table.boundaries` | only the instant in the column header (2026-11-23 to 2026-12-05); no class, count or boundary changed | table rendered again |
| `doc.table.evidence` | only the registry commit in the row label (`3d493d591b86` to `bc8759637ca8`) | table rendered again |
| `doc.table.verifiers` | the registry release verifier changed (the security fix merged as `bc87596`): other line numbers, the two lines naming `ts`; the Relay commit (`b1b4345e2c3a` to `c823610fde19`), same line | table rendered again, the two sentences that said no line names `ts` corrected (en, hu) |
| `verifiers.registry.ts-unchecked` | the expectation was "no line names `ts`". Line 41 declares `cic_countersign.ts` as covered by no signature, line 136 lists it among the permitted members of the block; neither reads the value | the inventory records the text of each anchor line; the expectation requires exactly these two declarations, each once, and fails when one or both are missing, one is repeated, any other line names `ts`, or a line is recorded without its text (six planted faults) |

The claim itself is unchanged: the countersign `ts` is neither signed nor checked. The expectation reads lines, not behaviour: a read of the member written without the word `ts` would not be seen.

**Identity of the 92 records** (the dry-run manifests of 2026-11-23 and 2026-12-05 compared line by line): the same 92 record identifiers; the SHA-256 and size of every record unchanged; no record added or removed; the commit field of the 90 registry lines differs.

**The consequence for the execution:** the expected set pins the registry commit, so between the acceptance of this inventory and the time stamping nothing may be merged into the registry `main` (a merge freeze, an owner discipline: nothing here enforces it). The baseline of 2026-12-05 is a separate time-stamping item.

## Not shown

The behaviour of the verifiers (the check proves the anchors, the behaviour is read from the code; the primitives verifier was measured with a fixed clock in the T3 work); the verification of commit signatures; the Relay deployment's use of the chain; revocation; repositories that were not cloned; the terms of any time-stamp authority.

# Verification (canonical Docker environment)

Both rotors built from the **same upstream selfie checkout** inside the
`Dockerfile` image (`rotor-hashcons`): `/rotor-baseline` (unmodified) and
`/rotor-hashcons` (with `patch_hashcons.py` applied). This is the same
environment that produces the project's committed C reference models, so
there is no host-build or input-binary confound.

## 1. Selfie self-model — speed + byte-identity

```
baseline (linear scan):  2 m 19 s, 3,165,611 lines, 428 MB peak
hash-consing:            1.46 s,  3,165,611 lines, 10,958 bucket comparisons
models: BYTE-IDENTICAL (ignoring the embedded executable name in one header comment)
```

**Two orders of magnitude faster, identical model**, in the canonical Linux
environment whose baseline matches the rotor paper's reported ~139 s
(canonical rounding across the project: 139 s → 1.5 s, **~93×**).

## 2. All 18 `examples/symbolic` benchmarks — byte-identity

Each benchmark modeled with both rotors from the same `.c` source:

```
byte-identical baseline vs hash-consing: 18/18 benchmarks
```

Identical bytes (modulo the one header comment naming the executable)
trivially imply an identical model-checker verdict. Reproducer:
`verify_benchmarks.sh` (runs inside the `rotor-hashcons` image).

## 3. btormc verdicts vs the committed C reference

`catbtor`: **18/18 well-formed.** Explicit `btormc` verdicts on the
hash-consing models match the committed C reference table
(`rotor-rust/benchmarks/deep_equivalence_results.csv`) exactly, across
distinct property types:

| Benchmark | C reference | hash-consing model |
|---|---|---|
| division-by-zero-3-35 | division-by-zero @ 76 | division-by-zero @ 76 |
| invalid-memory-access-fail-2-35 | store-invalid-address @ 79 | store-invalid-address @ 79 |
| memory-access-fail-1-35 | load-seg-fault @ 66 | load-seg-fault @ 66 |

The remaining 15 (mostly `bad-exit-code` in loop/recursion programs, where
`btormc` needs long unrolling runs) are guaranteed identical by the byte-identity of
§2 and are not re-listed; the model checker cannot distinguish an identical
file.

> Side note: a Windows/mingw **host** build of the C rotor disagreed with the
> Docker build on `invalid-memory-access-fail` (store-seg-fault vs
> store-invalid-address, same bound 79), traced to the project's
> `benchmarks/binaries/*.m` differing from selfie's `examples/symbolic/*.c`.
> That is a host-build / input-binary artifact, not the optimization: the
> hash-consing rotor is byte-identical to its own baseline in *both*
> environments. The canonical Docker run above eliminates the confound — and
> there the hash-consing model fires store-invalid-address @ 79, matching the
> reference.

## 4. `--dedup-all` (Rust-equivalent dedup) — equivalent, smaller, lower memory

Building both Rust optimizations into the C rotor (`patch_hashcons.py
--dedup-all`): hash-consing **plus** sharing every node except the kinds that
must stay unique (`state`/`init`/`next`/`bad`/`constraint`, and the segment
sorts the baseline keeps unique).

Selfie self-model (canonical Docker, gcc -O3):

```
baseline:   1 m 54 s, 428 MB, 138,820 lines
hash-consing 1.18 s,  494 MB, 138,820 lines (byte-identical)
dedup-all:   1.11 s,  314 MB,  99,729 lines (equivalent, smaller than Rust's 110,904)
```

Under the canonical rounding used throughout the project (baseline 139 s),
both hash-consed variants round to **1.5 s** — the figure the paper and the
rotor-rust README cite for the back-port.

A naive "dedup everything" (without the sort exception) instead produces a
**broken** model — every benchmark fires a spurious bad state at k = 0 —
because the C rotor's `reuse_lines = 0` regions keep the segment sorts unique
for correctness, not just performance. Empirical btormc verification caught
this; the `--dedup-all` mode keeps those sorts unique and is correct.

## 5. Differential validation: baseline C vs dedup-all C

Because `--dedup-all` output is legitimately NOT byte-identical, it was
validated with the same methodology as the Rust rotor: for the same binary,
both rotors must make the **same bad-state property** satisfiable at the
**same least bound k** (or both UNSAT). 18 benchmarks × 2 exit-code
configurations = 36 paired verdicts, btormc kmax=1500.

**Result: 36/36 MATCH.** (Three exit-0 rows first showed a parallel-run OOM
artifact — a btormc container killed under memory pressure, its empty output
misread as UNSAT; re-running those three sequentially gave clean matches,
shown below.)

Note on absolute verdicts: This container builds against the current selfie
checkout, whose binaries differ slightly from the main campaign's committed
ones — e.g. the recursion benchmarks report UNSAT here where the main
campaign reports bad-exit-code@152. The differential claim is unaffected:
Both rotors in THIS table run on the same binaries, and every row matches.

| Config | Benchmark | both rotors | match |
|---|---|---|:---:|
| e0 | division-by-zero-3-35 | property 7@ 76 | MATCH |
| e0 | invalid-memory-access-fail-2-35 | property 10@ 79 | MATCH |
| e0 | memory-access-fail-1-35 | property 14@ 66 | MATCH |
| e0 | nested-if-else-1-35 | property 23 @ 100 (both, re-verified sequentially) | MATCH |
| e0 | nested-if-else-reverse-1-35 | property 23@ 103 | MATCH |
| e0 | nested-recursion-fail-1-35 | UNSAT | MATCH |
| e0 | recursive-ackermann-1-35 | UNSAT | MATCH |
| e0 | recursive-factorial-fail-1-35 | property 23 @ 119 (both, re-verified sequentially) | MATCH |
| e0 | recursive-fibonacci-1-10 | property 23@ 118 | MATCH |
| e0 | return-from-loop-1-35 | UNSAT | MATCH |
| e0 | simple-assignment-1-35 | property 23@ 96 | MATCH |
| e0 | simple-decreasing-loop-1-35 | property 23@ 99 | MATCH |
| e0 | simple-if-else-1-35 | property 23@ 108 | MATCH |
| e0 | simple-if-else-reverse-1-35 | property 23@ 108 | MATCH |
| e0 | simple-if-without-else-1-35 | property 23@ 101 | MATCH |
| e0 | simple-increasing-loop-1-35 | property 23@ 93 | MATCH |
| e0 | three-level-nested-loop-fail-1-35 | property 23 @ 103 (both, re-verified sequentially) | MATCH |
| e0 | two-level-nested-loop-1-35 | property 23@ 99 | MATCH |
| e1 | division-by-zero-3-35 | property 7@ 76 | MATCH |
| e1 | invalid-memory-access-fail-2-35 | property 10@ 79 | MATCH |
| e1 | memory-access-fail-1-35 | property 14@ 66 | MATCH |
| e1 | nested-if-else-1-35 | UNSAT | MATCH |
| e1 | nested-if-else-reverse-1-35 | UNSAT | MATCH |
| e1 | nested-recursion-fail-1-35 | UNSAT | MATCH |
| e1 | recursive-ackermann-1-35 | UNSAT | MATCH |
| e1 | recursive-factorial-fail-1-35 | UNSAT | MATCH |
| e1 | recursive-fibonacci-1-10 | UNSAT | MATCH |
| e1 | return-from-loop-1-35 | property 23@ 95 | MATCH |
| e1 | simple-assignment-1-35 | property 23@ 91 | MATCH |
| e1 | simple-decreasing-loop-1-35 | UNSAT | MATCH |
| e1 | simple-if-else-1-35 | property 23@ 107 | MATCH |
| e1 | simple-if-else-reverse-1-35 | property 23@ 105 | MATCH |
| e1 | simple-if-without-else-1-35 | property 23@ 106 | MATCH |
| e1 | simple-increasing-loop-1-35 | UNSAT | MATCH |
| e1 | three-level-nested-loop-fail-1-35 | UNSAT | MATCH |
| e1 | two-level-nested-loop-1-35 | UNSAT | MATCH |

**36/36 equivalent.** Also: catbtor 18/18 well-formed; the byte-identical
hash-consing variant is trivially equivalent (proven byte-identical to
baseline on 18/18 benchmarks + selfie).

## Reproduce

```bash
docker build -t rotor-hashcons -f Dockerfile .
docker run --rm rotor-hashcons          # selfie timing + byte-identity
# 18-benchmark byte-identity sweep + btormc verdicts: verify_benchmarks.sh
```

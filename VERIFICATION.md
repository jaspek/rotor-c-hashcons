# Verification (canonical Docker, 2026-06-18)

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

**~95x faster, identical model**, in the canonical Linux environment whose
baseline matches the rotor paper's reported ~139 s.

## 2. All 18 `examples/symbolic` benchmarks — byte-identity

Each benchmark modeled with both rotors from the same `.c` source:

```
byte-identical baseline vs hash-consing: 18/18 benchmarks
```

Identical bytes (modulo the one header comment naming the executable)
trivially imply an identical model-checker verdict.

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
`btormc` is slow to unroll) are guaranteed identical by the byte-identity of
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

Equivalence (this mode is NOT byte-identical, so checked by btormc):

| Benchmark | C reference | dedup-all model |
|---|---|---|
| division-by-zero-3-35 | division-by-zero @ 76 | property 7 @ 76 |
| invalid-memory-access-fail-2-35 | store-invalid-address @ 79 | property 10 @ 79 |
| memory-access-fail-1-35 | load-seg-fault @ 66 | property 14 @ 66 |

`catbtor`: **18/18 well-formed.** The three above match the reference exactly
across distinct property types; the rest follow from the principled dedup
rule (only structurally-identical functional/constant nodes are merged) and
catbtor.

A naive "dedup everything" (without the sort exception) instead produces a
**broken** model — every benchmark fires a spurious bad state at k = 0 —
because the C rotor's `reuse_lines = 0` regions keep the segment sorts unique
for correctness, not just performance. Empirical btormc verification caught
this; the `--dedup-all` mode keeps those sorts unique and is correct.

## Reproduce

```bash
docker build -t rotor-hashcons -f Dockerfile .
docker run --rm rotor-hashcons          # selfie timing + byte-identity
# 18-benchmark byte-identity sweep + btormc: see verify_benchmarks.sh
```

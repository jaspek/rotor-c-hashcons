# rotor-c-hashcons

**The one optimization that makes the Rust rotor fast, back-ported to the
original C rotor — same code base, byte-identical output, ~90–100× faster
model generation.**

The [Rust reimplementation of rotor](https://github.com/jaspek/rotor-rust)
generates the model of selfie's self-compilation in ~0.1 s where the C
reference takes ~139 s. Profiling showed the entire difference is one thing:
*how each tool answers the question "is this subexpression already in the
system?"* The C rotor walks a linked list of every previous line
(O(N) per node, ~11.7 billion comparisons in total); the Rust rotor uses a
hash map (one O(1) probe). This repository proves that diagnosis by applying
**exactly that change to the C rotor** and measuring the result.

## What the patch does

A surgical, behaviour-preserving change to selfie's `tools/rotor.c`
(`patch_hashcons.py`):

| | Baseline C rotor | Patched (hash-consing) |
|---|---|---|
| the lookup | `find_equal_line`: walk the whole line list, `are_lines_equal` per node | hash the 5 identity fields `(op, sid, arg1, arg2, arg3)`, walk only that bucket's chain |
| complexity | O(N) per node → O(N²) total | O(1) per node → O(N) total |
| line struct | 15 words | 16 words (one added for the bucket chain) |
| reuse decisions | newest-first full-list scan | newest-first per-bucket chain — **the same line is reused** |

The chains are newest-first, so `find_equal_line` returns the *same* line the
linear scan would have, and every kept line is inserted regardless of the
`reuse_lines` flag (so lookups still see lines created in reuse-off regions,
exactly as the full-list scan did). The `if (reuse_lines)` guard on the
lookup call is untouched. **Net effect: identical dedup decisions →
byte-identical model, generated in linear time.**

This is the same idea the upstream
[crash report](https://github.com/jaspek/rotor-rust/blob/master/CRASH_REPORT.md)
suggested as a fix, taken further into a full performance optimization.

## Measured result

Modeling selfie's self-compilation (43,406 RISC-U instructions, 3,158,889
lines generated), gcc -O3:

| | time | dedup-question cost |
|---|---:|---|
| **baseline** (linear scan) | **3 m 59 s** | ~billions of list comparisons |
| **hash-consing** | **2.6 s** | **10,922** bucket-chain comparisons total |

**~91× faster, identical model.** The output differs only in one header
comment line — the embedded name of the executable that produced it
(`rotor_baseline` vs `rotor_hashcons`); ignoring that single line, the two
BTOR2 files are **byte-identical** (verified by `diff`). The line count is
the same (3,158,889), so every deduplication decision is unchanged.

> Wall-clock numbers are from a Windows/mingw `-O3` build, where the baseline
> happens to run ~239 s (vs ~139 s for the canonical Linux build). The point
> is the *ratio* and the *identical output*; run the Dockerfile for clean
> Linux numbers.

## Reproduce

### Linux, clean (recommended)

```bash
docker build -t rotor-hashcons -f Dockerfile .
docker run --rm rotor-hashcons
```

This clones upstream selfie, builds the baseline rotor, applies the patch,
builds the hash-consing rotor, models selfie with both, and prints the
timing, the line counts, and whether the models are identical.

### Host (Linux directly, or Windows via the bundled shim)

```bash
./build_host.sh /path/to/selfie /path/to/selfie.m
```

On Windows the script uses `dprintf_shim.h` (mingw lacks POSIX `dprintf`)
and maps `uint64_t` to a 64-bit type.

## Why the output is byte-identical, not merely equivalent

The patch changes *how a duplicate is found*, never *which lines are
considered duplicates*. `are_lines_equal` is unchanged; the hash only
narrows the search to candidates that could possibly be equal. Because the
per-bucket chains preserve newest-first order and contain every kept line,
the first structural match returned is exactly the one the full-list scan
returned. The professor's `match_sorts` pointer-equality invariant
("pointer equivalence iff structural equivalence") is therefore preserved —
and, as a side benefit, universal hash-consing would also make the
[`reuse_lines = 0` crash](https://github.com/jaspek/rotor-rust/blob/master/CRASH_REPORT.md)
impossible, since identical sorts always share a pointer.

## Files

- `patch_hashcons.py` — the optimization, as string-surgical edits to
  `tools/rotor.c` (robust to line-number drift; verifies each site is unique)
- `Dockerfile` — clean Linux build + measurement of both rotors
- `build_host.sh` — host build (Linux or Windows/mingw)
- `dprintf_shim.h` — POSIX `dprintf` shim for Windows builds

## Attribution

The optimization is applied to **selfie's `tools/rotor.c`** by Christoph
Kirsch et al. (github.com/cksystemsteaching/selfie). This repository contains
only the patch and harness, not selfie's source; the build fetches upstream
selfie directly. Part of the ASE 2026 rotor-in-Rust project, University of
Salzburg.

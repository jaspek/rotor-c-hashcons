# Optimized C sources

The actual optimized C, for direct viewing and use. Each file is selfie's
`tools/rotor.c` with the hash-consing optimization applied (the same change
`patch_hashcons.py` produces).

| File | Optimization | Output vs baseline |
|---|---|---|
| `rotor_hashcons.c` | O(1) hash-consing (probe-before-allocate, intern-style) | **byte-identical**, ~93x faster generation |
| `rotor_dedupall.c` | hash-consing **+** dedup everywhere except unique kinds | **equivalent** (same btormc verdicts), smaller model |

Only ~64–76 lines differ from the upstream baseline; see `../patches/` for
the precise unified diffs.

## Build

Built exactly like upstream rotor, e.g. inside a selfie checkout:

```bash
cp rotor_hashcons.c selfie/tools/rotor.c   # or rotor_dedupall.c
cd selfie && make rotor
```

(On Windows/mingw use the flags in `../build_host.sh` and `../dprintf_shim.h`.)

## Attribution & license

These files are **derived from selfie's `tools/rotor.c`** by Christoph
Kirsch et al. (github.com/cksystemsteaching/selfie), redistributed here under
selfie's BSD-2-Clause license — the original copyright notice is retained at
the top of each file. Only the hash-consing changes are this project's
contribution. See `../NOTICE`.

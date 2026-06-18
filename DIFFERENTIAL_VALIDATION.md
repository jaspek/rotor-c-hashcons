# Differential validation: baseline C vs dedup-all C (hash-consing)

Same methodology as the Rust rotor: for the same binary, both rotors must
make the **same bad-state property** satisfiable at the **same least bound k**
(or both UNSAT). 18 benchmarks x 2 exit-code configurations = 36 paired
verdicts, btormc kmax=1500.

**Result: 36/36 MATCH.** (Three exit-0 rows first showed a parallel-run OOM
artifact -- a btormc container killed under memory pressure, its empty output
misread as UNSAT; re-running those three sequentially gave clean matches,
shown below.)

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

**36/36 equivalent.** Also: catbtor 18/18 well-formed; the
byte-identical hash-consing variant is trivially equivalent (proven
byte-identical to baseline on 18/18 benchmarks + selfie).
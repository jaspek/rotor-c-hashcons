#!/usr/bin/env python3
"""
Hash-consing optimization for the C rotor (tools/rotor.c of selfie).

Replaces the O(N)-per-node linear list scan in `find_equal_line` with an
O(1) hash-table lookup, keyed on exactly the five fields that
`are_lines_equal` compares: (op, sid, arg1, arg2, arg3).

This is the same optimization that makes the Rust rotor fast. It is a
surgical, behaviour-preserving change:

  * A 16th word is added to every line, used as a per-bucket chain link.
  * A fixed-size, power-of-two bucket table holds the head of each chain.
  * `find_equal_line` hashes the candidate and walks only its bucket chain,
    newest-first --- matching the baseline's newest-first full-list walk,
    so the SAME line is reused and the output is byte-identical.
  * Every kept line is inserted at its bucket head, regardless of the
    `reuse_lines` flag, so later lookups can find lines created while
    reuse was off --- exactly as the baseline's full-list scan would.
  * The `if (reuse_lines)` guard on the lookup CALL is left untouched, so
    which lookups happen, and therefore every dedup decision, is identical.

Result: identical models, generated in linear instead of quadratic time.

Apply to a checkout of selfie:
    python3 patch_hashcons.py /path/to/selfie/tools/rotor.c
"""
import io
import sys

TARGET = sys.argv[1] if len(sys.argv) > 1 else "/selfie/tools/rotor.c"
s = io.open(TARGET, encoding="utf-8", errors="replace").read()


def replace_once(old, new):
    global s
    if old not in s:
        raise SystemExit(f"PATCH SITE NOT FOUND:\n{old[:120]}")
    if s.count(old) != 1:
        raise SystemExit(f"PATCH SITE NOT UNIQUE ({s.count(old)}x):\n{old[:120]}")
    s = s.replace(old, new)


# -- 1. Grow each line by one word and add the chain accessors ---------------
# A line is 15 words (7 ptr + 3 char* + 5 uint). Add a 16th for hash_next.
replace_once(
    "uint64_t* allocate_line() {\n"
    "  return smalloc(7 * sizeof(uint64_t*) + 3 * sizeof(char*) + 5 * sizeof(uint64_t));\n"
    "}",
    "uint64_t* allocate_line() {\n"
    "  return smalloc(8 * sizeof(uint64_t*) + 3 * sizeof(char*) + 5 * sizeof(uint64_t));\n"
    "}\n\n"
    "// hash-consing: per-bucket chain link (word 15)\n"
    "uint64_t* get_hash_next(uint64_t* line)               { return (uint64_t*) *(line + 15); }\n"
    "void      set_hash_next(uint64_t* line, uint64_t* nx) { *(line + 15) = (uint64_t) nx; }",
)

# -- 2. Hash table state + hashing + a head-insert helper --------------------
# Inserted just before are_lines_equal so the helpers are in scope below.
replace_once(
    "uint64_t are_lines_equal(uint64_t* left_line, uint64_t* right_line) {",
    "// ------------------------- HASH CONSING --------------------------\n"
    "// O(1) replacement for the linear find_equal_line scan. Keyed on the\n"
    "// exact five fields are_lines_equal compares. Newest-first chains keep\n"
    "// reuse decisions byte-identical to the linear-scan baseline.\n\n"
    "uint64_t   hashcons_size    = 2097152; // 2^21 buckets (16 MB), >> unique lines\n"
    "uint64_t** hashcons_buckets = (uint64_t**) 0;\n"
    "uint64_t   hashcons_probes  = 0; // profiling: bucket-chain comparisons\n\n"
    "void init_hashcons() {\n"
    "  hashcons_buckets = (uint64_t**) zmalloc(hashcons_size * sizeof(uint64_t*));\n"
    "}\n\n"
    "uint64_t hash_line(char* op, uint64_t* sid, uint64_t* arg1,\n"
    "                   uint64_t* arg2, uint64_t* arg3) {\n"
    "  uint64_t h;\n"
    "\n"
    "  // FNV-1a-style mix over the five identity words (op is a stable\n"
    "  // string-literal pointer, matching are_lines_equal's '==' on op).\n"
    "  h = 14695981039346656037U;\n"
    "  h = (h ^ (uint64_t) op)   * 1099511628211U;\n"
    "  h = (h ^ (uint64_t) sid)  * 1099511628211U;\n"
    "  h = (h ^ (uint64_t) arg1) * 1099511628211U;\n"
    "  h = (h ^ (uint64_t) arg2) * 1099511628211U;\n"
    "  h = (h ^ (uint64_t) arg3) * 1099511628211U;\n"
    "  h = h ^ (h >> 32);\n"
    "\n"
    "  return h % hashcons_size;\n"
    "}\n\n"
    "void hashcons_insert(uint64_t* line) {\n"
    "  uint64_t b;\n"
    "\n"
    "  b = hash_line(get_op(line), get_sid(line),\n"
    "                get_arg1(line), get_arg2(line), get_arg3(line));\n"
    "\n"
    "  set_hash_next(line, hashcons_buckets[b]); // insert at head (newest first)\n"
    "\n"
    "  hashcons_buckets[b] = line;\n"
    "}\n\n"
    "uint64_t are_lines_equal(uint64_t* left_line, uint64_t* right_line) {",
)

# -- 3. find_equal_line: walk only the candidate's bucket chain --------------
replace_once(
    "uint64_t* find_equal_line(uint64_t* line) {\n"
    "  uint64_t* pred_line;\n"
    "\n"
    "  pred_line = last_line;\n"
    "\n"
    "  while (pred_line) {\n"
    "    if (are_lines_equal(pred_line, line))\n"
    "      return pred_line;\n"
    "\n"
    "    pred_line = get_pred(pred_line);\n"
    "  }\n"
    "\n"
    "  return UNUSED;\n"
    "}",
    "uint64_t* find_equal_line(uint64_t* line) {\n"
    "  uint64_t* chain_line;\n"
    "\n"
    "  if (hashcons_buckets == (uint64_t**) 0)\n"
    "    init_hashcons();\n"
    "\n"
    "  chain_line = hashcons_buckets[hash_line(get_op(line), get_sid(line),\n"
    "    get_arg1(line), get_arg2(line), get_arg3(line))];\n"
    "\n"
    "  while (chain_line) {\n"
    "    hashcons_probes = hashcons_probes + 1;\n"
    "\n"
    "    if (are_lines_equal(chain_line, line))\n"
    "      return chain_line;\n"
    "\n"
    "    chain_line = get_hash_next(chain_line);\n"
    "  }\n"
    "\n"
    "  return UNUSED;\n"
    "}",
)

# -- 4. new_line: init the chain field, and insert every KEPT line -----------
# (a) initialize the new field next to the other set_* calls
replace_once(
    "  set_pred(new_line, UNUSED);\n"
    "  set_succ(new_line, UNUSED);",
    "  set_pred(new_line, UNUSED);\n"
    "  set_succ(new_line, UNUSED);\n"
    "  set_hash_next(new_line, UNUSED);",
)
# (b) insert into the table whenever a line is actually kept (the else branch),
#     regardless of reuse_lines, so lookups see all kept lines like the
#     baseline's full-list scan does.
replace_once(
    "    set_pred(new_line, last_line);\n"
    "\n"
    "    last_line = new_line;\n"
    "\n"
    "    number_of_lines = number_of_lines + 1;",
    "    set_pred(new_line, last_line);\n"
    "\n"
    "    last_line = new_line;\n"
    "\n"
    "    if (hashcons_buckets == (uint64_t**) 0)\n"
    "      init_hashcons();\n"
    "\n"
    "    hashcons_insert(new_line);\n"
    "\n"
    "    number_of_lines = number_of_lines + 1;",
)

# -- 5. report the hash-consing probe count next to the existing stats -------
replace_once(
    'printf("%s: %lu lines of model formulae generated\\n", selfie_name, number_of_lines);',
    'printf("%s: %lu lines of model formulae generated\\n", selfie_name, number_of_lines);\n'
    '  printf("%s: HASHCONS bucket-chain comparisons: %lu\\n", selfie_name, hashcons_probes);',
)

io.open(TARGET, "w", encoding="utf-8", newline="").write(s)
print("hash-consing patch applied to", TARGET)

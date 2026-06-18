#!/usr/bin/env python3
"""
Hash-consing optimization for the C rotor (tools/rotor.c of selfie),
mirroring the Rust rotor's Btor2Builder::intern().

The Rust generator's hot path is:

    fn intern(&mut self, op) -> NodeId {
        if let Some(&id) = self.dedup.get(&op) { return id; }  // probe FIRST
        let id = self.alloc_id();                              // build on miss only
        self.nodes.push(...);
        self.dedup.insert(op, id);
        id
    }

i.e. probe a hash map BEFORE allocating, so a duplicate node is never
constructed. This patch makes the C `new_line` do exactly that:

  * The dedup question --- "is this subexpression already present?" ---
    is answered by an O(1) hash lookup keyed on the five identity fields
    `are_lines_equal` compares (op, sid, arg1, arg2, arg3), replacing the
    baseline's O(N) walk of the entire line list.
  * The probe happens BEFORE `allocate_line`: on a hit, no line is
    allocated and no fields are filled (matching `intern`'s early return).
  * On a miss, the line is built once and inserted at its bucket head.
  * Chains are newest-first and every kept line is inserted regardless of
    `reuse_lines`, so the line returned is exactly the one the baseline's
    newest-first full-list scan returned --- the model is byte-identical.

Net effect: identical models, generated in linear instead of quadratic time.

Apply to a checkout of selfie:
    python3 patch_hashcons.py /path/to/selfie/tools/rotor.c
"""
import io
import sys

# --dedup-all : deduplicate aggressively like the Rust rotor. Keep unique only
# the node kinds that must stay distinct (state, input, init, next, bad,
# constraint), and for SORTS respect the baseline's reuse_lines flag so the
# segment address/array sorts the C rotor intentionally keeps unique are NOT
# merged (merging them corrupts the model -- a spurious bad state at k=0).
# Everything else (constants and all combinational logic) is always safe to
# share. Produces a SMALLER but semantically EQUIVALENT model (verified by
# btormc). Without the flag the patch stays byte-identical to the baseline.
DEDUP_ALL = "--dedup-all" in sys.argv
_args = [a for a in sys.argv[1:] if not a.startswith("--")]
TARGET = _args[0] if _args else "/selfie/tools/rotor.c"
s = io.open(TARGET, encoding="utf-8", errors="replace").read()


def replace_once(old, new):
    global s
    if old not in s:
        raise SystemExit(f"PATCH SITE NOT FOUND:\n{old[:160]}")
    if s.count(old) != 1:
        raise SystemExit(f"PATCH SITE NOT UNIQUE ({s.count(old)}x):\n{old[:160]}")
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

# -- 2. Update the forward declaration of find_equal_line (new signature) ----
replace_once(
    "uint64_t* find_equal_line(uint64_t* line);",
    "uint64_t* find_equal_line(char* op, uint64_t* sid, uint64_t* arg1, uint64_t* arg2, uint64_t* arg3);",
)

# -- 3. Hash-table state + hashing + insert + arg-wise equality ---------------
# Inserted just before are_lines_equal so the helpers are in scope below.
replace_once(
    "uint64_t are_lines_equal(uint64_t* left_line, uint64_t* right_line) {",
    "// ------------------------- HASH CONSING --------------------------\n"
    "// O(1) replacement for the linear find_equal_line scan, mirroring the\n"
    "// Rust rotor's intern(): probe before allocating. Keyed on the exact\n"
    "// five fields are_lines_equal compares; newest-first chains keep reuse\n"
    "// decisions byte-identical to the linear-scan baseline.\n\n"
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
    "uint64_t are_line_equal_args(uint64_t* line, char* op, uint64_t* sid,\n"
    "                             uint64_t* arg1, uint64_t* arg2, uint64_t* arg3) {\n"
    "  if (get_op(line) == op)\n"
    "    if (get_sid(line) == sid)\n"
    "      if (get_arg1(line) == arg1)\n"
    "        if (get_arg2(line) == arg2)\n"
    "          if (get_arg3(line) == arg3)\n"
    "            return 1;\n"
    "\n"
    "  return 0;\n"
    "}\n\n"
    "uint64_t are_lines_equal(uint64_t* left_line, uint64_t* right_line) {",
)

# -- 4. find_equal_line: probe a single bucket chain, by the raw args --------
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
    "uint64_t* find_equal_line(char* op, uint64_t* sid, uint64_t* arg1,\n"
    "                          uint64_t* arg2, uint64_t* arg3) {\n"
    "  uint64_t* chain_line;\n"
    "\n"
    "  if (hashcons_buckets == (uint64_t**) 0)\n"
    "    init_hashcons();\n"
    "\n"
    "  chain_line = hashcons_buckets[hash_line(op, sid, arg1, arg2, arg3)];\n"
    "\n"
    "  while (chain_line) {\n"
    "    hashcons_probes = hashcons_probes + 1;\n"
    "\n"
    "    if (are_line_equal_args(chain_line, op, sid, arg1, arg2, arg3))\n"
    "      return chain_line;\n"
    "\n"
    "    chain_line = get_hash_next(chain_line);\n"
    "  }\n"
    "\n"
    "  return UNUSED;\n"
    "}",
)

# -- 5. new_line: probe BEFORE allocating (the intern() structure) -----------
replace_once(
    "uint64_t* new_line(char* op, uint64_t* sid, uint64_t* arg1, uint64_t* arg2, uint64_t* arg3, char* comment) {\n"
    "  uint64_t* new_line;\n"
    "  uint64_t* old_line;\n"
    "\n"
    "  // invariant: pointer equivalence iff structural equivalence\n"
    "\n"
    "  if (unused_line)\n"
    "    new_line = unused_line;\n"
    "  else\n"
    "    new_line = allocate_line();\n"
    "\n"
    "  set_nid(new_line, 0);\n"
    "  set_op(new_line, op);\n"
    "  set_sid(new_line, sid);\n"
    "  set_arg1(new_line, arg1);\n"
    "  set_arg2(new_line, arg2);\n"
    "  set_arg3(new_line, arg3);\n"
    "  set_comment(new_line, comment);\n"
    "  set_symbolic(new_line, NONSYMBOLIC);\n"
    "  set_state(new_line, 0);\n"
    "  set_step(new_line, UNINITIALIZED);\n"
    "  set_reuse(new_line, 0);\n"
    "  set_prefix(new_line, (char*) 0);\n"
    "  set_sat(new_line, SAT_UNKNOWN);\n"
    "  set_pred(new_line, UNUSED);\n"
    "  set_succ(new_line, UNUSED);\n"
    "\n"
    "  if (reuse_lines)\n"
    "    old_line = find_equal_line(new_line);\n"
    "  else\n"
    "    old_line = UNUSED;\n"
    "\n"
    "  if (old_line) {\n"
    "    unused_line = new_line;\n"
    "\n"
    "    set_reuse(old_line, get_reuse(old_line) + 1);\n"
    "\n"
    "    // invariant: pointer equivalence iff structural equivalence\n"
    "\n"
    "    return old_line;\n"
    "  } else {\n"
    "    unused_line = UNUSED;\n"
    "\n"
    "    set_pred(new_line, last_line);\n"
    "\n"
    "    last_line = new_line;\n"
    "\n"
    "    number_of_lines = number_of_lines + 1;\n"
    "\n"
    "    // invariant: pointer equivalence iff structural equivalence\n"
    "\n"
    "    return new_line;\n"
    "  }\n"
    "}",
    "uint64_t* new_line(char* op, uint64_t* sid, uint64_t* arg1, uint64_t* arg2, uint64_t* arg3, char* comment) {\n"
    "  uint64_t* new_line;\n"
    "  uint64_t* old_line;\n"
    "\n"
    "  // hash-consing, mirroring the Rust rotor's intern(): probe the hash\n"
    "  // table BEFORE allocating, so a duplicate line is never constructed.\n"
    "\n"
    "  if (reuse_lines) {\n"
    "    old_line = find_equal_line(op, sid, arg1, arg2, arg3);\n"
    "\n"
    "    if (old_line) {\n"
    "      set_reuse(old_line, get_reuse(old_line) + 1);\n"
    "\n"
    "      // invariant: pointer equivalence iff structural equivalence\n"
    "\n"
    "      return old_line;\n"
    "    }\n"
    "  }\n"
    "\n"
    "  // miss: this is the only place a line is allocated and filled\n"
    "\n"
    "  new_line = allocate_line();\n"
    "\n"
    "  set_nid(new_line, 0);\n"
    "  set_op(new_line, op);\n"
    "  set_sid(new_line, sid);\n"
    "  set_arg1(new_line, arg1);\n"
    "  set_arg2(new_line, arg2);\n"
    "  set_arg3(new_line, arg3);\n"
    "  set_comment(new_line, comment);\n"
    "  set_symbolic(new_line, NONSYMBOLIC);\n"
    "  set_state(new_line, 0);\n"
    "  set_step(new_line, UNINITIALIZED);\n"
    "  set_reuse(new_line, 0);\n"
    "  set_prefix(new_line, (char*) 0);\n"
    "  set_sat(new_line, SAT_UNKNOWN);\n"
    "  set_pred(new_line, last_line);\n"
    "  set_succ(new_line, UNUSED);\n"
    "  set_hash_next(new_line, UNUSED);\n"
    "\n"
    "  last_line = new_line;\n"
    "\n"
    "  if (hashcons_buckets == (uint64_t**) 0)\n"
    "    init_hashcons();\n"
    "\n"
    "  hashcons_insert(new_line);\n"
    "\n"
    "  number_of_lines = number_of_lines + 1;\n"
    "\n"
    "  // invariant: pointer equivalence iff structural equivalence\n"
    "\n"
    "  return new_line;\n"
    "}",
)

# -- 6. report the hash-consing probe count next to the existing stats -------
replace_once(
    'printf("%s: %lu lines of model formulae generated\\n", selfie_name, number_of_lines);',
    'printf("%s: %lu lines of model formulae generated\\n", selfie_name, number_of_lines);\n'
    '  printf("%s: HASHCONS bucket-chain comparisons: %lu\\n", selfie_name, hashcons_probes);',
)

if DEDUP_ALL:
    # should_dedup(op): dedup all functional/constant nodes always; keep the
    # unique kinds unique; for sorts defer to reuse_lines so the segment sorts
    # the baseline marks unique stay unique (merging them breaks the model).
    replace_once(
        "void hashcons_insert(uint64_t* line) {",
        "uint64_t should_dedup(char* op) {\n"
        "  if (op == OP_STATE)      return 0;\n"
        "  if (op == OP_INPUT)      return 0;\n"
        "  if (op == OP_INIT)       return 0;\n"
        "  if (op == OP_NEXT)       return 0;\n"
        "  if (op == OP_BAD)        return 0;\n"
        "  if (op == OP_CONSTRAINT) return 0;\n"
        "  if (op == OP_SORT)       return reuse_lines; // segment sorts stay unique\n"
        "\n"
        "  return 1; // constants and all combinational logic: always share\n"
        "}\n\n"
        "void hashcons_insert(uint64_t* line) {",
    )
    replace_once(
        "  if (reuse_lines) {\n"
        "    old_line = find_equal_line(op, sid, arg1, arg2, arg3);",
        "  if (should_dedup(op)) {\n"
        "    old_line = find_equal_line(op, sid, arg1, arg2, arg3);",
    )

io.open(TARGET, "w", encoding="utf-8", newline="").write(s)
mode = "dedup-everywhere (Rust-equivalent)" if DEDUP_ALL else "byte-identical"
print(f"hash-consing patch ({mode}) applied to", TARGET)

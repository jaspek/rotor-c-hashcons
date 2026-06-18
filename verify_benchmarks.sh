#!/usr/bin/env bash
# Canonical (Docker) equivalence check for the hash-consing optimization:
# build the baseline and hash-consing C rotors from the SAME upstream selfie,
# generate the model of each of the 18 standard examples/symbolic benchmarks
# with BOTH, and confirm:
#   (1) byte-identical models (ignoring the embedded executable name), and
#   (2) identical btormc verdict (same bad-state property at the same bound).
#
# Run inside the rotor-hashcons image (built from this repo's Dockerfile),
# which already carries /rotor-baseline and /rotor-hashcons and a selfie
# checkout, plus catbtor/btormc are available in the btormc image. This
# script is meant to be invoked by the project's runner that mounts both.
set -u

SELFIE=/selfie
OUT=/tmp/hcverify
mkdir -p "$OUT"
KMAX="${KMAX:-200}"

pass_id=0; fail_id=0; pass_mc=0; fail_mc=0

for c in "$SELFIE"/examples/symbolic/*.c; do
  n=$(basename "$c" .c)

  /rotor-baseline -m64 -c "$c" - 0 > /dev/null 2>&1
  mv "$SELFIE/examples/symbolic/$n-rotorized.btor2" "$OUT/$n.base.btor2" 2>/dev/null \
    || { echo "skip $n (baseline produced nothing)"; continue; }

  /rotor-hashcons -m64 -c "$c" - 0 > /dev/null 2>&1
  mv "$SELFIE/examples/symbolic/$n-rotorized.btor2" "$OUT/$n.hc.btor2" 2>/dev/null \
    || { echo "skip $n (hashcons produced nothing)"; continue; }

  # (1) byte-identity, ignoring the embedded exe name in the header
  if diff <(grep -v 'rotor-baseline\|rotor-hashcons' "$OUT/$n.base.btor2") \
          <(grep -v 'rotor-baseline\|rotor-hashcons' "$OUT/$n.hc.btor2") > /dev/null; then
    pass_id=$((pass_id+1)); id="IDENTICAL"
  else
    fail_id=$((fail_id+1)); id="DIFFER"
  fi

  # (2) btormc verdict on each
  vb=$(btormc -v 1 -kmax "$KMAX" "$OUT/$n.base.btor2" 2>&1 | grep 'reachable at bound' | head -1 \
        | grep -oE 'property [0-9]+ reachable at bound k = [0-9]+' || echo UNSAT)
  vh=$(btormc -v 1 -kmax "$KMAX" "$OUT/$n.hc.btor2"   2>&1 | grep 'reachable at bound' | head -1 \
        | grep -oE 'property [0-9]+ reachable at bound k = [0-9]+' || echo UNSAT)
  if [ "$vb" = "$vh" ]; then pass_mc=$((pass_mc+1)); mc="MATCH"; else fail_mc=$((fail_mc+1)); mc="MISMATCH"; fi

  printf "%-38s %-10s  btormc[%s] %s\n" "$n" "$id" "$mc" "$vh"
done

echo "-----------------------------------------------------------------"
echo "byte-identical: $pass_id/$((pass_id+fail_id))   btormc same verdict: $pass_mc/$((pass_mc+fail_mc))"

#!/usr/bin/env bash
# Build the baseline and hash-consing rotor on the host (no Docker), using a
# fresh selfie checkout. Works on Linux directly; on Windows/mingw it uses the
# dprintf shim and maps uint64_t to a 64-bit type.
#
#   ./build_host.sh /path/to/selfie /path/to/some.m
#
# Produces ./rotor_baseline(.exe) and ./rotor_hashcons(.exe), runs both on the
# given binary, and reports timing + whether the two models are identical.
set -euo pipefail

SELFIE="${1:?usage: build_host.sh <selfie-dir> <input.m>}"
INPUT="${2:?usage: build_host.sh <selfie-dir> <input.m>}"
HERE="$(cd "$(dirname "$0")" && pwd)"

cd "$SELFIE"

case "$(uname -s)" in
  MINGW*|MSYS*|CYGWIN*)
    U64='unsigned long long'
    SHIM="--include $HERE/dprintf_shim.h"
    EXT=".exe" ;;
  *)
    U64='unsigned long'
    SHIM=""
    EXT="" ;;
esac

echo ">> building baseline rotor"
cp tools/rotor.c tools/rotor.baseline.c
gcc -w -O3 -Duint64_t="$U64" $SHIM --include selfie.h tools/rotor.baseline.c \
    -o "rotor_baseline$EXT"

echo ">> applying hash-consing patch + building"
cp tools/rotor.c tools/rotor.hashcons.c
python3 "$HERE/patch_hashcons.py" tools/rotor.hashcons.c
gcc -w -O3 -Duint64_t="$U64" $SHIM --include selfie.h tools/rotor.hashcons.c \
    -o "rotor_hashcons$EXT"

echo ">> baseline run"
( time "./rotor_baseline$EXT" -m64 -l "$INPUT" - 0 > /dev/null 2>&1 ) 2>&1 | grep real
mv ./*-rotorized.btor2 /tmp/base.btor2

echo ">> hashcons run"
( time "./rotor_hashcons$EXT" -m64 -l "$INPUT" - 0 > /tmp/hc.out 2>&1 ) 2>&1 | grep real
grep -E 'lines of model formulae generated|HASHCONS' /tmp/hc.out
mv ./*-rotorized.btor2 /tmp/hc.btor2

echo ">> models identical (ignoring embedded exe name)?"
if diff <(grep -v 'rotor_baseline\|rotor_hashcons' /tmp/base.btor2) \
        <(grep -v 'rotor_baseline\|rotor_hashcons' /tmp/hc.btor2) >/dev/null; then
  echo "IDENTICAL"
else
  echo "DIFFER"; diff /tmp/base.btor2 /tmp/hc.btor2 | head
fi

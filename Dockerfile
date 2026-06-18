# Reproducible build + measurement of the hash-consing optimization for the
# C rotor, in a clean Linux environment (matching how selfie/rotor is
# normally built). Produces two rotor binaries from the SAME upstream source
# --- one unmodified (linear scan), one with the hash-consing patch applied
# --- runs both on selfie's self-compilation, and reports the result.
#
#   docker build -t rotor-hashcons -f Dockerfile .
#   docker run --rm rotor-hashcons
FROM ubuntu:24.04

RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc libc6-dev make git python3 ca-certificates time \
    && rm -rf /var/lib/apt/lists/*

ARG SELFIE_REPO=https://github.com/cksystemsteaching/selfie.git
RUN git clone --depth 1 ${SELFIE_REPO} /selfie
WORKDIR /selfie

COPY patch_hashcons.py /patch_hashcons.py

# Baseline rotor (unmodified upstream).
RUN make selfie && make rotor && cp rotor /rotor-baseline

# Hash-consing rotor (same source + the patch).
RUN python3 /patch_hashcons.py tools/rotor.c && make rotor && cp rotor /rotor-hashcons

# Self-compile selfie to a binary, then model it with both rotors.
# NOTE: rotor writes the model next to its INPUT, i.e. /tmp/selfie-rotorized.btor2.
RUN ./selfie -c selfie.c -o /tmp/selfie.m \
 && echo "=== BASELINE (linear scan) ===" \
 && /usr/bin/time -v /rotor-baseline -m64 -l /tmp/selfie.m - 0 \
      > /tmp/base.out 2> /tmp/base.time ; mv /tmp/selfie-rotorized.btor2 /tmp/base.btor2 \
 && echo "=== HASHCONS (hash table) ===" \
 && /usr/bin/time -v /rotor-hashcons -m64 -l /tmp/selfie.m - 0 \
      > /tmp/hc.out 2> /tmp/hc.time ; mv /tmp/selfie-rotorized.btor2 /tmp/hc.btor2 ; true

CMD ["bash","-lc","\
echo '== generation time ==';\
echo -n 'baseline: '; grep -E 'Elapsed|Maximum resident' /tmp/base.time | tr '\\n' '  '; echo;\
echo -n 'hashcons: '; grep -E 'Elapsed|Maximum resident' /tmp/hc.time | tr '\\n' '  '; echo;\
echo '== lines generated ==';\
grep 'lines of model formulae generated' /tmp/base.out /tmp/hc.out;\
grep 'HASHCONS' /tmp/hc.out;\
echo '== models identical (ignoring the embedded exe name in the header)? ==';\
if diff <(grep -v 'rotor-baseline\\|rotor-hashcons' /tmp/base.btor2) \
        <(grep -v 'rotor-baseline\\|rotor-hashcons' /tmp/hc.btor2) >/dev/null;\
then echo 'IDENTICAL'; else echo 'DIFFER'; diff /tmp/base.btor2 /tmp/hc.btor2 | head; fi"]

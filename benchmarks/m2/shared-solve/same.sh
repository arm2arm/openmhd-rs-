#!/bin/bash
# same.sh DIR: compare DIR/k-MOTION-RANKS.bin. RANKS 0 is the plain program.
# A checkpoint names its executable in bytes 105-136 and ends with a checksum.
body() { head -c $(($(stat -c %s "$1") - 32)) "$1" | tail -c +137; }
r=0
for m in fixed sampled; do
  for n in 1 2 4 8; do
    f=$1/k-$m-$n.bin
    [ -s "$f" ] || { echo "MISSING $m $n"; r=1; continue; }
    cmp -s "$1/k-$m-1.bin" "$f" && a=same || { a=DIFFERENT; r=1; }
    cmp -s <(body "$1/k-$m-0.bin") <(body "$f") && b=same || { b=DIFFERENT; r=1; }
    echo "$m ranks $n: file against one rank $a, state against the plain program $b"
  done
done
exit $r

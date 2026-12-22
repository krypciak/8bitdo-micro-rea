#!/bin/bash
# Import a decrypted YiChip image into a fresh Ghidra project and decompile all
# functions to a text file.
#
# Usage: tools/ghidra_analyze.sh <image.bin> <project_dir> <project_name> <output.c>
#
# Requires Ghidra headless (GHIDRA_HOME, default /opt/ghidra) and Java >= 25
# (set JAVA_HOME if the default `java` is older, e.g. /usr/lib/jvm/java-25-openjdk).
set -euo pipefail
IMAGE=$(readlink -f "$1")
PROJDIR=$(readlink -m "$2")
PROJ=$3
OUT=$(readlink -m "$4")
SELF=$(cd "$(dirname "$0")" && pwd)
GHIDRA_HOME=${GHIDRA_HOME:-/opt/ghidra}

mkdir -p "$PROJDIR"
"$GHIDRA_HOME/support/analyzeHeadless" "$PROJDIR" "$PROJ" \
  -import "$IMAGE" -processor ARM:LE:32:v7 -loader BinaryLoader \
  -loader-baseAddr 0x01018000 \
  -preScript SetThumbContext.java -scriptPath "$SELF/ghidra_scripts" > "${OUT}.import.log" 2>&1

DECOMP_OUT="$OUT" "$GHIDRA_HOME/support/analyzeHeadless" "$PROJDIR" "$PROJ" \
  -process "$(basename "$IMAGE")" -noanalysis -scriptPath "$SELF/ghidra_scripts" \
  -postScript DecompileList.java > "${OUT}.decompile.log" 2>&1

echo "functions: $(grep -c '// ===== FUNC' "$OUT")  lines: $(wc -l < "$OUT")  out: $OUT"

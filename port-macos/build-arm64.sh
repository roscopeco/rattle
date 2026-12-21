#!/bin/bash
# Builds the arm64 compiler, which writes macOS executables itself, as build/rattle-a64. build.sh has to have run first:
# its compiler, which goes through LLVM, compiles this one.
set -euo pipefail
cd "$(dirname "$0")"
python3 ../rattle/compiler/backend/arm64/layer.py > /dev/null
python3 self.py "${RATTLE:-dist/bin/rattle}" build/self-a64 build/arm64/rattle
LTO= ./compiler.sh build/self-a64 build/rattle-a64; rm -rf build/rattle-a64.modules

#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# Builds the gate, which runs a program that `--baseline` compiled: build.sh OUTPUT, then OUTPUT PROGRAM [ARGUMENT]...
set -euo pipefail
out=$(realpath "$(dirname "$1")")/$(basename "$1"); cd "$(dirname "$0")"; t=$(mktemp -d); trap 'rm -r "$t"' EXIT
python3 make_calls.py > "$t/calls.inc"
clang -O1 -g -I"$t" -Wno-return-type -o "$out" gate.c

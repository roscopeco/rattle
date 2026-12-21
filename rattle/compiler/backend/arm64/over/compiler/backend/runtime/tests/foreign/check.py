#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""check.py ANTT: compares the routines of `foreign.rt` with what clang makes of the same assembly, for each function.

It compiles the module into a small program, which runs here and prints each routine's words. Run it in the laid out
logic/macos/calls, whose table says how each function is called."""
import os, re, struct, subprocess, sys, tempfile
here = os.path.dirname(os.path.realpath(__file__)); antt = os.path.abspath(sys.argv[1])
repo = os.path.realpath(f"{here}/" + "../" * 10)
text = " ".join(subprocess.run([antt, "nf", "--whole", "src/Calls.antt", "rows"], capture_output=True, text=True, check=True).stdout.split())
rows = [(re.match(r'"(\w+)"', r)[1], re.search(r'symbol = "(\w+)"', r)[1], re.search(r"fixed = (?:none|some (\d+))", r)[1],
         re.search(r"result = [\w.]*\b(\w+);", r)[1]) for r in re.split(r"record \{name = ", text)[1:]]
if len(rows) < 60: sys.exit(f"read only {len(rows)} rows")
symbols = sorted({r[1] for r in rows}) + ["__error"]
ANSWER = {"wide": "Long", "small": "Int", "zero": "Int", "unsigned": "Unsigned"}

def assembly(fixed, answer, slot, error):
    call = lambda n: f"adrp x16, table@PAGE\nadd x16, x16, table@PAGEOFF\nldr x16, [x16, #{8 * n}]\nblr x16\n"
    text = "sub sp, sp, #96\nstp x3, x4, [sp, #32]\nstp x5, x12, [sp, #48]\nstp x13, x14, [sp, #64]\nstr x15, [sp, #80]\n"
    text += "mov x3, x1\nmov x0, x7\nmov x1, x6\nmov x4, x8\nmov x5, x9\n"
    if fixed: text += {"2": "stp x2, x3, [sp]\n", "3": "stp x3, x4, [sp]\n"}[fixed]
    text += call(slot)
    if answer == "Unsigned": text += "mov w0, w0\n"
    else:
        if answer == "Int": text += "sxtw x0, w0\n"
        text += "cmn x0, #1\nb.ne 1f\n" + call(error) + "ldrsw x0, [x0]\nneg x0, x0\n1:\n"
    return text + ("ldp x3, x4, [sp, #32]\nldp x5, x12, [sp, #48]\nldp x13, x14, [sp, #64]\nldr x15, [sp, #80]\n"
                   "add sp, sp, #96\nldr x30, [x4], #8\nret\n")

with tempfile.TemporaryDirectory() as folder:
    wanted = ".text\n"; program = "#![dialect(Rust)]\nmod foreign {\n" + "\n".join(
        l for l in open(f"{here}/../../src/foreign.rt").read().splitlines() if not l.startswith("//!")) + "\n}\nuse foreign::{Answer, Foreign, routine};\n"
    program += ("fn show(slot: u32, fixed: Option<u32>, answer: Answer) {\n    let it = routine(Foreign { slot, error_slot: %d, fixed, answer });\n"
                "    for word in &it.words { print!(\"{} \", word); }\n    print!(\":\");\n    for at in &it.tables { print!(\" {}\", at); }\n    println!();\n}\nfn main() {\n") % (len(symbols) - 1)
    for name, symbol, fixed, result in rows:
        slot = symbols.index(symbol); answer = ANSWER[result]
        wanted += assembly(fixed, answer, slot, len(symbols) - 1) + "udf #0xffff\n"
        program += f"    show({slot}, {f'Some({fixed})' if fixed else 'None'}, Answer::{answer});\n"
    open(f"{folder}/w.s", "w").write(wanted + ".data\ntable: .quad 0\n"); open(f"{folder}/words.rt", "w").write(program + "}\n")
    subprocess.run(["clang", "-c", f"{folder}/w.s", "-o", f"{folder}/w.o"], check=True)
    subprocess.run([f"{repo}/port-macos/compile.sh", f"{folder}/words.rt", f"{folder}/words"], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    lines = subprocess.run([f"{folder}/words"], capture_output=True, text=True, check=True).stdout.splitlines()
    data = open(f"{folder}/w.o", "rb").read(); at = 32
    for _ in range(struct.unpack_from("<I", data, 16)[0]):
        kind, size = struct.unpack_from("<II", data, at)
        if kind == 0x19: start, length = struct.unpack_from("<I", data, at + 72 + 48)[0], struct.unpack_from("<Q", data, at + 72 + 40)[0]
        at += size
code = list(struct.unpack_from(f"<{length // 4}I", data, start)); routines = [[]]
for word in code: routines.append([]) if word == 0xFFFF else routines[-1].append(word)
wrong = 0
for row, line, want in zip(rows, lines, routines):
    got, tables = line.split(":"); got = [int(w) for w in got.split()]
    places = [i for i, w in enumerate(want) if w & 0x9F00001F == 0x90000010]
    if got != want or [int(t) for t in tables.split()] != places: wrong += 1; print(row, [(i, hex(a), hex(b)) for i, (a, b) in enumerate(zip(got, want)) if a != b][:4], tables, places)
print(f"{len(lines)} routines of {len(rows)}, {sum(map(len, routines))} words, {wrong} wrong")
sys.exit(bool(wrong or len(lines) != len(rows)))

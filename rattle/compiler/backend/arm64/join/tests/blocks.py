#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""blocks.py Routines.antt Launch.antt: writes the `-blocks` lemmas of `lemmas/Built.antt`, which read each runtime block's
place from its fragment's witness. Run it in `over/compiler/backend/runtime/specs`."""
import re, sys
files = sys.argv[1:]
text = "\n".join(open(f).read() for f in files)
SKIP = {"ClaimsStack"}
defs = {}
for m in re.finditer(r"^abbrev pub (\w+)\s*:((?:[^\n]|\n    )*?)Fragment\n(\w+)((?: [\w{}]+)*) =(.*?)(?=\n\n|\n--|\nabbrev|\npub|\Z)", text, re.S | re.M):
    name, sig, again, params, body = m.groups()
    if name != again: continue
    names = params.split()
    binders = re.findall(r"\(([^():]+):\s*([^()]+)\)", sig)
    types = []
    for ns, t in binders:
        for _ in ns.split(): types.append(t.strip())
    if not binders:
        types = [t.strip() for t in " ".join(sig.split()).split("→") if t.strip()]
    defs[name] = (list(zip(names, types)), " ".join(body.split()))
def elements(body):
    prefix = ""
    while True:
        mm = re.match(r"WithLabel λ (\w+)\.\s*(.*)", body)
        if not mm: break
        prefix += ".code"; body = mm.group(2)
    parts, depth, cur = [], 0, ""
    for ch in body:
        if ch in "([": depth += 1
        if ch in ")]": depth -= 1
        if ch == "▹" and depth == 0: parts.append(cur.strip()); cur = ""
        else: cur += ch
    parts.append(cur.strip())
    return prefix, parts
def args(s):
    out, depth, cur = [], 0, ""
    for ch in s:
        if ch == "(": depth += 1
        if ch == ")": depth -= 1
        if ch == " " and depth == 0:
            if cur: out.append(cur); cur = ""
        else: cur += ch
    if cur: out.append(cur)
    return out
memo = {}
def has(name):
    if name in SKIP or name not in defs: return False
    if name in memo: return memo[name]
    memo[name] = False
    _, parts = elements(defs[name][1])
    r = any(p.startswith("CallsHost ") or (args(p)[0] in defs and has(args(p)[0])) for p in parts)
    memo[name] = r; return r
order, done = [], set()
def visit(n):
    if n in done or not has(n): return
    done.add(n)
    for p in elements(defs[n][1])[1]:
        visit(args(p)[0])
    order.append(n)
for n in defs: visit(n)
out = []
for n in order:
    params, body = defs[n]
    prefix, parts = elements(body)
    last = len(parts) - 1
    def rest(k): return "w" + prefix + ".rest" * k
    items = []
    for k, p in enumerate(parts):
        code = rest(k) + ".first" if k < last else rest(last)
        start = "from" if k == 0 else rest(k - 1) + ".middle"
        end = rest(k) + ".middle" if k < last else "to"
        a = args(p)
        if p.startswith("CallsHost "):
            items.append(f"[ ({a[1]}, record {{ start = {start}; to = {end}; code = {code} }}) ]")
        elif a[0] in defs and has(a[0]):
            cp = defs[a[0]][0]
            named = " ".join(f"{{{pn} = {av}}}" for (pn, _), av in zip(cp, a[1:]))
            items.append(f"{a[0]}-blocks {named} {{at = at}} {{from = {start}}} {{to = {end}}} {code}".replace("  ", " "))
    imp = " ".join(f"{{{pn} : {pt}}}" for pn, pt in params)
    bind = " ".join(f"{{{pn}}}" for pn, _ in params)
    app = " ".join(pn for pn, _ in params)
    out.append(f"pub {n}-blocks : {imp} {{at : Placement}} {{from to : ℕ}}\n    → {n} {app} at from to → Blocks at".replace("  ", " ").replace(":  {", ": {").replace(" :  →", " :\n    →"))
    out.append(f"{n}-blocks {bind} {{at}} {{from}} {{to}} w =\n    " + "\n    ++ ".join(items) + "\n")
print("\n".join(out).replace("pub  ", "pub ").replace("-blocks  {", "-blocks {"))
print("-- " + ", ".join(order))

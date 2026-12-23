# SPDX-License-Identifier: Apache-2.0
"""The logic that the arm64 compiler is built with: upstream's libraries, and then macOS's.

The compiler keeps each library's hash, and a step refuses any other logic. Its language's prelude names macOS's
calls, so macOS's libraries are among them."""
import hashlib, os, struct
here = os.path.dirname(os.path.realpath(__file__))
repo = os.path.realpath(f"{here}/../../../..")

# The prelude names macOS's calls, so these are among the libraries that statements may name.
STATED = [("RattleMacos", "logic/macos/calls/src"), ("RattleMacosSignatures", "logic/macos/signatures/src")]
# And what only crates' proofs import.
MORE = [("RattleMacosHost", "logic/macos/host/src"), ("RattleMacosDescriptors", "logic/macos/descriptors/src")]

def seed():
    folders = [tuple(line.split()[1:3]) for line in open(f"{repo}/port-macos/seed/logic.txt") if line.startswith("FOLDER")]
    built = open(f"{repo}/port-macos/seed/generated/build/compiler/proving/logic-hashes/src/lib.rt").read()
    return folders, len(built.split('"', 1)[1].rsplit('"', 1)[0].splitlines())

def libraries():
    """Each library's name and folder, in the tree that `layer.py` lays out. The stated ones come first, and each
    library may import only those before it, so macOS's are just before the prelude's."""
    folders, stated = seed()
    at = [name for name, _ in folders].index("RattleGenerated")
    return folders[:at] + STATED + folders[at:stated] + folders[stated:] + MORE

def stated():
    return seed()[1] + len(STATED)

def line(tree, name, folder):
    """A library's line, as Rattle's own build writes it: a hash of its `.antt` files, and their names."""
    at = f"{tree}/{folder}"
    names = sorted((os.path.relpath(os.path.join(d, f), at) for d, _, ff in os.walk(at, followlinks=True)
                    for f in ff if f.endswith(".antt")), key=lambda s: s.encode())
    data = b"".join(open(f"{at}/{f}", "rb").read() + b"\0" for f in names)
    return f'{name} {hashlib.sha256(struct.pack("<Q", len(data)) + data).hexdigest()} {" ".join(names)}\n'

def hashes(tree, more=()):
    return "".join(line(tree, n, p) for n, p in libraries() + list(more))

def built(tree):
    """The crate that the compiler keeps the stated logic's hashes in, as `logic-hashes/quote.sh` writes it."""
    lines = "".join(line(tree, n, p) for n, p in libraries()[:stated()])
    return f'#![dialect(Rust)]\npub const HASHES: &str = "{lines}";\n'

# One compiler for x86-64 Linux and arm64 macOS

This branch began as an overlay: `over/` holds 257 files that replace upstream's, 51 more, and a list of 13 to leave
out, and `layer.py` lays them over upstream's tree. That makes a compiler for arm64 macOS only. The aim now is one
compiler that targets both, chosen when it builds, with each target's proofs. This is the plan for getting there.

## What upstream already has

- `BuildTarget` (`resolve/src/collect/options.rt`), with one value, `X64Linux`, and `#![targets(..)]` on crates.
- `ThisTarget`, an instance that every contract and goal takes, so a proof can't assume its target.
- `Target` (`logic/semantics/language/src/Target.antt`), a record of what a target is, with one value, `x86_64`.
- The verdict's `Host`: a target, limits and a table of system calls. `known_linux` and `known_macos` are two.
- `cfg(target_os = ..)` and `cfg(target_arch = ..)`, which parse, but hold only for `linux` and `x86_64`.

## The shape

- **A target is chosen once**, by `--target x86_64-linux` (the default) or `--target aarch64-macos`. It decides
  `cfg`, `ThisTarget`, the generator's encoder, the runtime, the link's output and the verdict's host.
- **What differs by target is a choice, not a replacement.** Where upstream's file and the overlay's differ, both
  stay, selected by the target: an `enum` dispatch in code, a `Target` or a system in the logic, `cfg` in std.
- **What only arm64 needs is added beside x86's**, in its own crates and libraries: the model, the encoder of A64,
  the runtime's routines for macOS, the Mach-O writer, the macOS tables and host.
- **Each target keeps its own proofs.** x86 keeps upstream's. arm64 keeps the ones in this folder. A crate that
  serves both is proved for both.

## Order

Each phase leaves both targets building and proved, as far as each was before it.

1. **The choice.** `BuildTarget::Arm64Macos`, `--target`, `cfg` keys from it, and a `Target` for arm64 macOS: 16 KiB
   pages, which the arm64 proofs have borrowed `x86_64`'s 4 KiB for until now. `ThisTarget` says which system too.
2. **The logic.** The prelude's calls and signatures come from the target's table, through `ThisTarget`, so both
   tables are in the stated logic. The macOS libraries stop replacing Linux's.
3. **The backend.** The assembler's encoder, the runtime's calls, the adapters, the link's stubs (x86's after
   2 GiB, none on arm64) and the CLI's writer (ELF, or Mach-O) each choose by target. The relocation fields are
   already a union of both.
4. **The standard library.** `os::linux` and `os::macos` side by side, chosen by `cfg`, and its proofs for each.
5. **The verdict.** Its host from the target: `linux_host` and `known_linux`, or `macos_host` and `known_macos`.
6. **The build.** One compiler binary that targets both, its proofs run for each target, and tests of each target's
   executables: arm64's here, x86's on a Linux machine.

`over/` shrinks as each area moves; when it is empty, `layer.py` goes.

## Done

- **The choice, in the compiler.** `BuildTarget::Arm64Macos`, named `aarch64-macos`; `--target`; `cfg`'s `target_arch`,
  `target_os` and `target_vendor` from it. Crates that list `x86_64-linux` list `aarch64-macos` too, and a crate that
  lists none has both, since it assumes nothing of its target. The arm64 build is for `aarch64-macos` now, and the
  suite is the same.
- **The bootstrap.** The LLVM port's compiler predates `aarch64-macos`, so `port-macos/build-arm64.sh` gives it a
  copy of the tree whose crate roots list only x86-64 Linux. The compiler that it makes builds the native one from the
  tree itself, which builds itself the same, byte for byte.


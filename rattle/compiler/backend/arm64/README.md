# A verified arm64 backend, so far

The baseline generator's proof is about a small abstract machine (`../x86/assembler/specs/Machine.antt`), for any processor that follows it. On this branch each of that machine's instructions is a few words of A64, and AnTT checks that an arm64 processor follows them.

| Folder | What it has |
|---|---|
| `model/` | What A64 instructions do: 50 or so that the baseline generator uses, and in `Richer` what only optimized code does. **It is trusted.** Floats follow `logic/semantics/ieee`, and the choice of NaNs Arm's manual. `model/tests/compare.py ANTT` compares it with this Mac's processor, on random instructions and special values, one thread at a time (add `COUNT richer` for the second kind) |
| `performs/` | The start of a proof that a processor does what the optimizing generator's instructions say, by the same model |
| `theory/` | `Chip`: that model as a processor. `Follows`: the proof that it follows the small machine. `AddChecked`: the theorem about one function's code. `Example`: a processor that meets that theorem's assumptions |
| `linking/` | `arm64_implements`: in any loaded program that holds what upstream's `HoldsCode` asks, laid out as `specs/Mapped.antt` says, every function's code implements its MIR |
| `loading/` | `linked_implements`: the file that the linker writes, loaded as its contract says and started as `specs/Started.antt` says, is such a program. `specs/Runs.antt` has `HasCodeOf`, which is what the compiler promises of an executable |
| `witness/` | A program that meets all of that, so the theorem isn't about nothing. It has every routine of the runtime, and `add_checked` |
| `gate/` | `gate.c` stands in for Linux's kernel, by way of macOS's own library, for the linker's own ELF files. Executables no longer have it. **It is trusted** |
| `tests/` | Compiles `add_checked` and runs its code here, for every input that its contract allows |

## Beside upstream's x86-64

`rattle/` as it stands is upstream's x86-64 compiler, byte for byte, so its own bootstrap and proofs still apply to it. The arm64 compiler is the same sources with the files in `over/` in place of upstream's at the same paths, and without those that `over/absent` names. `layer.py` lays that tree out as links in `port-macos/build/arm64`. `prove.py` calls it. To build the arm64 compiler's MIR, run `layer.py`, then `port-macos/self.py COMPILER FOLDER port-macos/build/arm64/rattle`. Edit a file in `over/`, or upstream's if both compilers should change.

The assembler in `over/compiler/backend/x86/assembler` writes A64, and is proved to. `prove.py logic`, then `iface`, `contracts` and `theorem` with the crates' names, proves it all on a Mac.

## What is proved

- **The compiler's own link step keeps that promise.** `link_pieces`, `executable_beside` and the rest of `../codegen` have contracts about arm64 code: for any crates that they accept, the bytes that they return have code for each function that does what its MIR says (`HasCodeOf`). `codegen`, `witness` and all that they rest on, 46 crates from `core` up, pass their theorems here. That includes the runtime for macOS: its contracts say which words each routine has, each call to macOS's library among them (`over/compiler/backend/runtime/specs/Macos.antt`). The slot of each of a program's calls comes from `logic/macos/calls`' table by computation. They don't say what those words do; that is the next section. This is true of any executable that the link step writes, such as the compiler itself. What it leaves to others is the next section. The front end's crates, the interpreter and the writer of sparse files pass too, 23 crates more; the CLI's doesn't yet, as the last section says.
- **The standard library calls macOS directly, and its theorem passes.** Its wrappers of macOS's functions, `os::macos`, and their proofs are made from the table by `over/library/std/generate-macos.sh`, as Linux's are from Linux's. Each function's signature is proved against the table in `over/logic/macos/host`, and what crates assume of it is proved to be the same, by computation. The language's prelude knows macOS's calls, so a contract or a claim can name only those. Files, directories, sockets, pipes, clocks, signals and errors use macOS's numbers, flags and structures, and the contracts about them say so: `open` passes only flags that macOS's table allows, for example, and a directory is read with `getattrlistbulk`. Which calls give or take a descriptor is `over/logic/macos/descriptors`. No `std::os::linux` is left in it.
- **`arm64_follows`: the model follows every instruction of the small machine.** `Syscall` is `BLR X28`, which the model doesn't run: the kernel, or what stands in for it, takes over there. That includes locked updates, floats, and division of 128 bits by 64, which is a loop of 64 steps. The generator's own proof, and that of the tables' code, hold on top of it.
- **`arm64_implements`: every function of a loaded program implements its MIR**, if the program's definitions and layout are what `linking/specs` says. Optimized code and foreign functions may take part, if they come with a proof about arm64. None do yet.
- `a_host` and `add_checked_implements`: there is such a program, with no premise left. The prover assembles the copy, fill, compare and remainder routines and all of the tables' runtime, lays them out, and checks that each is what the generator's specification asks for. The program's one function is `add_checked`, and `is_what_the_compiler_wrote` says that its code is the compiler's, byte for byte. Its MIR there was written by hand. Nothing checks that the compiler's own MIR for it is the same.
- `linked_implements`: what the linker writes is laid out that way. It takes the contract of `link` as it stands, and that theorem passes here too. It leaves the start code to show `Started`: that it fills in the constants' pointers and writes down where the tables go. `can_be_started` says that this can be done for any image.
- `add_checked_returns`: the 41 words that the compiler writes for `add_checked` return `a + b` whenever `a + b < 256`, restore the caller's frame, and change no memory but 104 bytes of stack.

## What runs

These are tests, and no proof.

- **The compiler writes ordinary macOS executables, which macOS's own loader starts.** They are signed with no identity, stand alone, and take no tool of Apple's to make. The linker's three segments are three segments of the file, with the bytes and the distances that its proof is about (`over/compiler/cli/src/mac.rt` and `mac/macho.rt`). There is no launcher in them. The runtime calls macOS's library, through a table of pointers that macOS's loader fills in at the linker's `LocalsEnd` (`over/compiler/backend/runtime/src/macos.rt`): `mmap`, `pthread_create`, `os_sync_wait_on_address` and the like. A program's own calls go to the functions of `over/logic/macos/calls`, a table that `tests/headers.py` compares with Apple's headers. `runtime/tests/macos/check.py` compares the words of each routine, and of each of the runtime's own calls, with clang's. `cli/tests/macho/check.py` runs what the writer makes of five layouts. `port-macos/build-arm64.sh` builds the compiler, and `port-macos/compile.sh [--proved] FILE` compiles a program with the whole standard library.
- `gate/build.sh` builds the gate, which runs the linker's own ELF files.
- Of the 748 test programs of `port-macos/differ.py`, 729 print what they do on x86-64 Linux and end the same way, with `-O3`. Of the rest, 10 use `std::os::linux`, which macOS has no more than Rust's std does. The others print macOS's own numbers or texts for errors, the path that a Unix socket's address holds on macOS (104 bytes, not 108), or `aarch64`; or they ask macOS for what it refuses, as a multicast from a socket on the loopback is (C gets the same error); or the x86 run they are compared with failed under Rosetta.
- The bootstrap compiler, compiled this way, compiles itself again: 76 crates, and all 229 files are the same as from a native compiler.
- `build --unproved -O3` uses upstream's whole optimizing generator, and writes each of its instructions as words of A64 that do the same (`over/compiler/backend/x86/encode`). **That code has no proof yet.** So any other step takes the baseline generator for `-O3`, after all of upstream's passes over MIR.
- The same 739 tests pass that way. The bootstrap compiler, built so, compiles itself again with the same 229 files.

| Seconds | LLVM port | `--baseline` | `-O3`, proved generator | `build -O3` |
|---|---|---|---|---|
| The bootstrap compiler, on 8 crates | 6.8 to 7.6 | 140 | 33 | 3.3 to 3.9 |
| A sieve and integer arithmetic | 0.20 | 1.56 | 0.98 | 0.23 |
| Hash maps, B-trees and formatting | 0.13 | 5.96 | 1.20 | 0.14 |
| A product of matrices | 0.026 | 2.22 | 0.79 | 0.029 |

The LLVM port compiles each crate alone, with no optimization across them, which the last column has. That matters most for the first row.

## What isn't

- **The runtime.** Its contracts say what code each routine is, and nothing says what that code does. No start code is shown to give `Started`, and no routine to do what the theorem about a process needs. Upstream's proofs of that are in `../runtime/theory`, over Linux's kernel as an interface, and about Linux's routines, so they don't apply to these. `WAITS` in `prove.py` leaves them out, and nothing that is proved here uses them. What is needed is the same over macOS's library: a model of what `mmap`, `pthread_create`, `os_sync_wait_on_address` and the rest do, which would be trusted as Linux's interface is, and proofs that the routines meet it.
- **The process.** Upstream's theorem is about all that a process does, and so about `main`'s contract. `HasCodeOf` is about each function's code.
- **The loader is the model of x86's Linux**, the one that the linker's contract uses. It takes only ELF files for x86. `loading/specs/Image.antt` is all that the proof needs of a loader, and names no system, but nothing gives it for arm64's Linux or for macOS yet.
- **The passes over MIR.** With `-O3`, each function's code does what the *optimized* MIR says. That this MIR does only what the program's own may is proved in `../passes`, and the logic for it checks here. But upstream joins the two by what a whole process does, so `../build` and the passes' crates don't check here yet.
- **The optimizing generator.** Upstream's proofs about it reason about each instruction as a function on numbers, `exec` in `x86/inst/specs/Exec.antt`. What has to be proved here is that the words of each do that (`performs/`), which is done for two so far: a move and an addition of 64 bits. Then the encoder has to be shown to write those words, `emit/src/flags.rt` to keep every flag that something reads, and the proofs in `emission/` to go by arm64's processor.
- The generator for quick builds still writes x86, so a build with no level is optimized as `-O3` is. The compiler refuses a program with 128 MiB of code or more, which is how far a call in optimized code reaches.
- **The CLI's theorem fails.** `mac.rt`, `mac/macho.rt` and `mac/sha256.rt`, which write the Mach-O file, are listed as unproved in `over/compiler/cli/BUILD.bazel`. But `disk` calls `mac::executable`, so their code still has to be shown never to overflow or index out of bounds, which it isn't yet: about 60 goals are open.
- **The macOS file.** `mac.rt` and `macho.rt` are trusted, and so is the table of macOS's functions, as Linux's table is upstream. Nothing proves yet that the Mach-O file loads as the linker's ELF does, or what the runtime's calls to macOS's library do.
- **The table is trusted**, as Linux's is: what each function of macOS's does with a program's memory, and what it may answer. `tests/headers.py` checks each row's arguments, sizes and numbers against Apple's headers, and nothing checks what the functions do. `sendmsg` and `recvmsg` take Linux's meaning, which macOS's 48-byte `struct msghdr` fits; the comment in `SystemCalls.antt` says why that is only ever stricter.
- **No program's whole claim can be checked yet.** The verdict that joins a crate's theorem to a claim about a whole process still names Linux's host and loader (`../../proving/prover/src/verdict`), so on this branch a build checks each crate's proofs, and a program builds with `--unproved`.
- A few of Linux's own functions are left out on macOS: `read_vectored_with` and `write_vectored_with`, which take Linux's `RWF_` flags, abstract names of Unix sockets, and `statx`. `env::home_dir` reads `/etc/passwd` when `HOME` is unset, and macOS keeps most users elsewhere.
- **The compiler binary** is built through LLVM, by `port-macos/build-arm64.sh`. Its own calls go through `port-macos/rattle-arm64/src/runtime-macos.c`, which passes each to libSystem and is made from the same table by `macos-calls.py`. No proof covers that path, which is how the compiler is built, not how it builds programs.
- The target in the MIR's declarations is still `x86_64`, which is where its layouts and its page size come from.
- **Threads.** `refinement/threads` assumes x86's memory order. Plain `LDUR` and `STUR` don't give that. The proof that a locked update is atomic is about the model, which the comparison with the processor doesn't test.

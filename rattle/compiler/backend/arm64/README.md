# A verified arm64 backend, so far

The baseline generator's proof is about a small abstract machine (`../x86/assembler/specs/Machine.antt`), for any processor that follows it. On this branch each of that machine's instructions is a few words of A64, and AnTT checks that an arm64 processor follows them.

| Folder | What it has |
|---|---|
| `model/` | What 50 or so A64 instructions do. **It is trusted.** Floats follow `logic/semantics/ieee`, and the choice of NaNs Arm's manual. `model/tests/compare.py ANTT` compares it with this Mac's processor, on random instructions and special values, one thread at a time |
| `theory/` | `Chip`: that model as a processor. `Follows`: the proof that it follows the small machine. `AddChecked`: the theorem about one function's code. `Example`: a processor that meets that theorem's assumptions |
| `linking/` | `arm64_implements`: in any loaded program that holds what upstream's `HoldsCode` asks, laid out as `specs/Mapped.antt` says, every function's code implements its MIR |
| `loading/` | `linked_implements`: the file that the linker writes, loaded as its contract says and started as `specs/Started.antt` says, is such a program. `specs/Runs.antt` has `HasCodeOf`, which is what the compiler promises of an executable |
| `witness/` | A program that meets all of that, so the theorem isn't about nothing. It has every routine of the runtime, and `add_checked` |
| `tests/` | Compiles `add_checked` and runs its code here, for every input that its contract allows |

The assembler in `../x86/assembler` writes A64 here, and is proved to. `prove.py logic`, then `iface`, `contracts` and `theorem` with the crates' names, proves it all on a Mac.

## What is proved

- **The compiler's own link step keeps that promise.** `link_pieces`, `executable_beside` and the rest of `../codegen` have contracts about arm64 code: for any crates that they accept, the bytes that they return have code for each function that does what its MIR says. `codegen`, `witness` and all that they rest on, 54 crates from `core` up, pass their theorems here. **No real program meets its conditions yet, though.** One is `HasWords`, that each instruction has an encoding, and the runtime makes system calls, which have none. So for now this says that the compiler is right about everything above the runtime, and nothing about an executable that you could run.
- **`arm64_follows`: the model follows every instruction of the small machine that has an encoding, which is all but `Syscall`.** That includes locked updates, floats, and division of 128 bits by 64, which is a loop of 64 steps. The generator's own proof, and that of the tables' code, hold on top of it.
- **`arm64_implements`: every function of a loaded program implements its MIR**, if the program's definitions and layout are what `linking/specs` says. Optimized code and foreign functions may take part, if they come with a proof about arm64. None do yet.
- `a_host` and `add_checked_implements`: there is such a program, with no premise left. The prover assembles the copy, fill, compare and remainder routines and all of the tables' runtime, lays them out, and checks that each is what the generator's specification asks for. The program's one function is `add_checked`, and `is_what_the_compiler_wrote` says that its code is the compiler's, byte for byte. Its MIR there was written by hand. Nothing checks that the compiler's own MIR for it is the same.
- `linked_implements`: what the linker writes is laid out that way. It takes the contract of `link` as it stands, and that theorem passes here too. It leaves the start code to show `Started`: that it fills in the constants' pointers and writes down where the tables go. `can_be_started` says that this can be done for any image.
- `add_checked_returns`: the 41 words that the compiler writes for `add_checked` return `a + b` whenever `a + b < 256`, restore the caller's frame, and change no memory but 104 bytes of stack.

The baseline generator compiles all 209 crates of this repository to A64 this way. That shows that it needs no other instruction. The code has not been run as a program, as there is no start code for it.

## What isn't

- **The runtime.** Its system calls have no A64 encoding, its trap is x86's, and no start code is shown to give `Started`. Upstream's proofs about it are in `../runtime/theory`. Five of its modules fail here: three take an instruction to be one step of the processor, where here it is several, one lacks `HasWords`, and one reads x86's bytes. Some that rest on those may fail too. `WAITS` in `prove.py` lists what is left out until then. Nothing that is proved here uses it.
- **The process.** Upstream's theorem is about all that a process does, and so about `main`'s contract. `HasCodeOf` is about each function's code.
- **The loader is the model of x86's Linux**, the one that the linker's contract uses. It takes only ELF files for x86. `loading/specs/Image.antt` is all that the proof needs of a loader, and names no system, but nothing gives it for arm64's Linux or for macOS yet.
- The optimizing generators still write x86, so only `--baseline` is for arm64. An executable can't be larger than 2 GiB.
- The target in the MIR's declarations is still `x86_64`, which is where its layouts and its page size come from.
- **Threads.** `refinement/threads` assumes x86's memory order. Plain `LDUR` and `STUR` don't give that. The proof that a locked update is atomic is about the model, which the comparison with the processor doesn't test.

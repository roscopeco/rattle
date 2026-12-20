# A verified arm64 backend, so far

The baseline generator's proof is about a small abstract machine (`../x86/assembler/specs/Machine.antt`), for any processor that follows it. On this branch each of that machine's instructions is a few words of A64, and AnTT checks that an arm64 processor follows them.

| Folder | What it has |
|---|---|
| `model/` | What 50 or so A64 instructions do. **It is trusted.** Floats follow `logic/semantics/ieee`, and the choice of NaNs Arm's manual. `model/tests/compare.py ANTT` compares it with this Mac's processor, on random instructions and special values, one thread at a time |
| `theory/` | `Chip`: that model as a processor. `Follows`: the proof that it follows the small machine. `AddChecked`: the theorem about one function's code. `Example`: a processor that meets that theorem's assumptions |
| `linking/` | `arm64_host`, `arm64_implements`: in any loaded program that holds what `specs/Objects.antt` asks, laid out as `specs/Mapped.antt` says, every function's code implements its MIR |
| `loading/` | `linked_implements`: the file that the linker writes, loaded as its contract says and started as `specs/Started.antt` says, is such a program |
| `witness/` | A program that meets all of that, so the theorem isn't about nothing. It has every routine of the runtime, and `add_checked` |
| `tests/` | Compiles `add_checked` and runs its code here, for every input that its contract allows |

The assembler in `../x86/assembler` writes A64 here, and is proved to. `prove.py logic`, then `iface`, `contracts` and `theorem` with the crates' names, proves it all on a Mac.

## What is proved

- **`arm64_follows`: the model follows every instruction of the small machine that has an encoding, which is all but `Syscall`.** That includes locked updates, floats, and division of 128 bits by 64, which is a loop of 64 steps. The generator's own proof, and that of the tables' code, hold on top of it.
- **`arm64_implements`: every function of a loaded program implements its MIR**, if the program's definitions and layout are what `linking/specs` says. It has no foreign code and no code from the optimizer.
- `a_host` and `add_checked_implements`: there is such a program, with no premise left. The prover assembles the copy, fill, compare and remainder routines and all of the tables' runtime, lays them out, and checks that each is what the generator's specification asks for. The program's one function is `add_checked`, and `is_what_the_compiler_wrote` says that its code is the compiler's, byte for byte. Its MIR there was written by hand. Nothing checks that the compiler's own MIR for it is the same.
- `linked_implements`: what the linker writes is laid out that way. It takes the contract of `link` as it stands, and that theorem passes here too. It leaves the start code to show `Started`: that it fills in the constants' pointers and writes down where the tables go. `can_be_started` says that this can be done for any image.
- `add_checked_returns`: the 41 words that the compiler writes for `add_checked` return `a + b` whenever `a + b < 256`, restore the caller's frame, and change no memory but 104 bytes of stack.

The baseline generator compiles all 209 crates of this repository to A64 this way. That shows that it needs no other instruction. The code has not been run as a program, as there is no start code for it.

## What isn't

- **The loader is the model of x86's Linux**, the one that the linker's contract uses. It takes only ELF files for x86. `loading/specs/Image.antt` is all that the proof needs of a loader, and names no system, but nothing gives it for arm64's Linux or for macOS yet. No start code is shown to give `Started`, and nothing connects what the driver links to `HoldsCode` or `CanStart`.
- The target in the MIR's declarations is still `x86_64`, which is where its layouts and its page size come from.
- **Threads.** `refinement/threads` assumes x86's memory order. Plain `LDUR` and `STUR` don't give that. The proof that a locked update is atomic is about the model, which the comparison with the processor doesn't test.
- The start code, system calls, the linker's far jumps and Linux itself. In `runtime`, some limits on the size of code are still x86's, so its theorem fails here, and the crates that join those to the x86 model aren't checked.
- `prove.py` can't check the theorem of `abi/tables`, as it doesn't do what Bazel's `const_eval` does. Five goals fail, and the same five fail without any of this. The crate's lemmas pass.

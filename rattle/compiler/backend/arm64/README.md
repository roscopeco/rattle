# A verified arm64 backend, so far

The baseline generator's proof is about a small abstract machine (`../x86/assembler/specs/Machine.antt`), for any processor that follows it. On this branch each of that machine's instructions is a few words of A64, and AnTT checks that an arm64 processor follows them.

| Folder | What it has |
|---|---|
| `model/` | What 50 or so A64 instructions do. **It is trusted.** Floats follow `logic/semantics/ieee`, and the choice of NaNs Arm's manual. `model/tests/compare.py ANTT` compares it with this Mac's processor, on random instructions and special values, one thread at a time |
| `theory/` | `Chip`: that model as a processor. `Follows`: the proof that it follows the small machine. `AddChecked`: the theorem about one function's code. `Example`: a processor that meets that theorem's assumptions |
| `tests/` | Compiles `add_checked` and runs its code here, for every input that its contract allows |

The assembler in `../x86/assembler` writes A64 here, and is proved to. `prove.py logic`, then `iface`, `contracts` and `theorem` with the crates' names, proves it all on a Mac.

## What is proved

- **`arm64_follows`: the model follows every instruction of the small machine that has an encoding, which is all but `Syscall`.** That includes locked updates, floats, and division of 128 bits by 64, which is a loop of 64 steps. The generator's own proof, and that of the tables' code, hold on top of it.
- `add_checked_returns`: the 41 words that the compiler writes for `add_checked` return `a + b` whenever `a + b < 256`, restore the caller's frame, and change no memory but 104 bytes of stack.

The baseline generator compiles all 209 crates of this repository to A64 this way. That shows that it needs no other instruction. The code has not been run as a program, as there is no start code for it.

## What isn't

- **The general theorem may still say nothing.** `compiled_implements` is about a `Host`: a linked program with the routines that copy, fill and compare memory, the float remainder and the tables' runtime. No instruction is missing for them any more, but nobody has built a `Host` for arm64 yet. Until then, `add_checked_returns` is the only theorem here about code that is known to exist, and it states its contract again by hand.
- **Threads.** `refinement/threads` assumes x86's memory order. Plain `LDUR` and `STUR` don't give that. The proof that a locked update is atomic is about the model, which the comparison with the processor doesn't test.
- The start code, system calls, the linker's far jumps and Linux itself. In `runtime`, some limits on the size of code are still x86's, so its theorem fails here, and the crates that join those to the x86 model aren't checked.
- `prove.py` can't check the theorem of `abi/tables`, as it doesn't do what Bazel's `const_eval` does. Five goals fail, and the same five fail without any of this. The crate's lemmas pass.

# A verified arm64 backend, so far

The baseline generator's proof is about a small abstract machine (`../x86/assembler/specs/Machine.antt`), for any processor that follows it. On this branch each of that machine's instructions is a few words of A64, and AnTT checks that an arm64 processor follows them.

| Folder | What it has |
|---|---|
| `model/` | What 25 or so A64 instructions do. **It is trusted.** `model/tests/compare.py ANTT` compares it with this Mac's processor, on random instructions |
| `theory/` | `Chip`: that model as a processor. `Follows`: the proof that it follows the small machine. `AddChecked`: the theorem about one function's code. `Example`: a processor that meets that theorem's assumptions |
| `tests/` | Compiles `add_checked` and runs its code here, for every input that its contract allows |

The assembler in `../x86/assembler` writes A64 here, and is proved to. `prove.py logic`, then `iface`, `contracts` and `theorem` with the crates' names, proves it all on a Mac.

## What is proved

`add_checked_returns`: the 41 words that the compiler writes for `add_checked` return `a + b` whenever `a + b < 256`, restore the caller's frame, and change no memory but 104 bytes of stack.

## What isn't

- **That theorem states the contract again by hand.** It doesn't follow from the proof of the Rattle source. The backend's general theorem (`compiled_implements`) would join the two, and it holds here, but says nothing yet: its `Host` has to have the routine that copies memory, which needs instructions that have no encoding here. So no `Host` exists for arm64.
- The instructions without an encoding: `Div` (128 bits by 64), `Popcnt`, locked updates and float arithmetic. Loads and stores reach only 256 bytes from their base. The assembler refuses code that needs more, so the generator does too. The routines that copy, fill and compare memory need none of these; the float remainder and the tables' runtime do.
- **Threads.** `refinement/threads` assumes x86's memory order. Plain `LDUR` and `STUR` don't give that.
- The start code, system calls, the linker's far jumps and Linux itself. The crates that join those to the x86 model don't check on this branch.
- `abi/tables/lemmas/Running/Shared.antt` still has the old form of `Follows`.

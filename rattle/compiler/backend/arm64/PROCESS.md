# A macOS process, and what it does

On x86-64 Linux, upstream proves `IsCompiledFrom`: every fair run of an executable looks like a fair run of its
MIR. It rests on a trusted model of an x86 user process under Linux (`X86User`, in `x86-model/`), and on about
70,000 lines of proof that the runtime, start code and linked program follow it (`../refinement/linux`,
`../runtime/theory`). arm64 has the level below that: each function's code does what its MIR says
(`HasCodeOf`). This is the plan for the rest, on arm64 macOS.

## What can be shared

`X86User.Machine` separates what a system supplies from the processor. `Interface` (the types of requests,
replies, notices and acts) and `World` (the outside world as an automaton) name nothing of x86, and the model of
macOS uses them as they are. The user machine, its steps, the kernel's view of a thread's registers, and the
properties of runs (`Run`, fairness, `Defined`) are x86's, so macOS has its own of each, over `model/`'s state.

## What is trusted

- `model/`, the A64 instructions, as now.
- **New:** the process. One thread to start with (see below). Memory is a map from addresses to bytes, with
  the pages that are mapped and their rights.
- **New:** dyld, as far as our executables need it. It maps the Mach-O file's segments, fills the table of
  pointers that `link/macho.rt` asks for with the addresses of libSystem's functions, and starts the thread at
  `LC_MAIN` with Apple's arguments.
- **New:** libSystem, as a kernel in `Interface`'s sense: a call is a branch to one of those addresses, with
  arguments in the registers of Apple's convention. What each call does is its row in `logic/macos/calls`,
  which is already trusted, and the world answers it as `World` says.

Each of these is tested on this Mac, as `model/tests/compare.py` tests `model/`: programs that the compiler
writes are run, and what they do is compared with what the model says that they may do.

## The order

1. The model's statement: the user machine, its steps, libSystem's calls and dyld's loading, for one thread.
2. Its tests on this Mac.
3. `link/macho.rt` writes what that dyld loads (step 3b of the plan).
4. The runtime's routines do what their contracts name, on the model (step 3c), and the start code gives
   `Started` (3d).
5. The join (3e): `IsCompiledFrom` for macOS, `MeetsClaim` from it, and `IsBuiltFrom.meets` on arm64. Then
   `beside` and `inlined` say on each target what they build.

## Review

The work lands on `arm64-verified` as it is done. PR roscopeco/rattle#1, from it into `review-base` (where step 3
began), is the review window: the review agent reads its diff at each checkpoint. It isn't meant to merge.

## Found on the way

- **A panic's report looked like a `write`.** The runtime sent a panic's message through the same function of
  libSystem as a program's own `write`, so a process couldn't show a `report` as MIR's trace does. It now sends it
  with `write$NOCANCEL`, which is `write` without the point where a thread may be cancelled, which Apple's headers
  name with `__DARWIN_NOCANCEL`, and which no program calls. It writes every byte, zeros too. The model shows it as
  MIR's `report`. `fwrite` to `stderr` would have had to read libSystem's memory, and `dprintf` stops at a zero.
- **Only a result's size is checked against Apple's headers.** `logic/macos/calls/tests/headers.py` checks that
  a result has 8 bytes if its row says `wide`, and 4 otherwise. That a `uid_t` is unsigned isn't checked.

- **The ledger counted pages, not what MIR's budget counts** (found by the review of fef0cd551..289d9cb83). The model
  added a map's 16 KiB pages to what the runtime asked for, and counted a refusal by them; MIR's budget, which the
  theorem's bounds are about, and threads' machine count `bytes_for` of the size. Now the model does too. It also no
  longer lets `mmap` return page zero, which `__PAGEZERO` reserves and threads' `grants_pages` rules out.
- **A shallow stack.** `Starts` allows dyld's stack to be too shallow for the claim. The claim's service then is
  `ends_process overflowed` (`Prepares.gives_up`), and the runtime's room check, which now counts the probe's page
  as threads' `stack_above` does, jumps to the overflow trap.

## Done

- `process/src/Calls.antt`: a call of a row's function. What it reads of the registers, the stack and memory, as
  MIR's request; what the reply leaves in X0, `errno`, memory and the registers that Apple's convention keeps.
- `process/src/Process.antt`: one thread's steps, the runtime's own functions, and the `Snapshot` that it shows.
- `process/src/Loading.antt`: dyld's start of the files that `macho.rt` writes, and nothing else.
- `process/src/Runs.antt`: runs, fair ones, what a process reaches, and what is defined.
- `process/src/Theorem.antt`: `IsCompiledFrom` for macOS, as Linux's is stated.

So step 1 is done. Each of these is trusted, and assumes:

- A function of libSystem uses at most 16 KiB of the stack below SP (`frame_room_bound`).
- macOS accepts the file's signature, dyld keeps the image below 2^47, and the first stack has 64 KiB below SP.
- MIR's layouts are x86-64's (`../MULTI-TARGET.md`).

Step 2 tests what can be tested of these on this Mac: the registers that each function keeps, how much stack
each uses, and that the loader's reading of our files is what dyld does with them.

- `process/tests/frames/run.sh` calls each function that a program may call, and the runtime's own but `_exit` and
  the threads', with arguments that do real work, on a stack of its own. Each kept X19 to X28 and D8 to D15, and
  none changed its arguments on the stack, which Apple's convention would allow and the model says doesn't happen.
  The deepest went 5,416 bytes below SP (`fcopyfile`), a third of `frame_room_bound`. That shows the bound for
  these calls, not for all that a function may do.
- `process/tests/start/check.py FILE` reads an executable as `executable_of` does, starts it under lldb with ASLR
  on, and checks the process at its entry against `Starts`: the slide, each segment's place, rights and bytes,
  nothing of the process's below the image, each slot's function, X0 to X2, SP, the 64 KiB below it, and X30. All
  248 checks pass for a program that returns 0. The reading of the file is a copy in Python of the AnTT, checked
  against it only by reading: AnTT can't evaluate the parser over a file of 200 KB.
- `process/tests/answers/run.sh` checks what a reply leaves: -1 in X0 as wide as C's result, with the error in
  `errno`, on a failure; a buffer written no further than what it received, and nothing around it. Seven cases
  pass, of `read`, `close`, `fstat` and `getsockname`.

## Step 3: the file

The linker is proved to write an ELF file of three segments. `cli/src/mac.rt` makes a Mach-O file of them with
`mac/macho.rt`, and both were `unproved` in the CLI's crate; neither is now. What they have to show: for an ELF laid out as the
linker's contract says, `executable_of` reads the Mach-O file as the same three segments, each with its bytes at
the same distance from the base, then the table's segment, one bind for each slot of the table, naming `_` and
its import, and the entry a page past the base. With `Starts.places` that gives `loading/specs/Image`'s `Image`,
whose `ram` is the process's memory, for the join.

1. `macho_file image`, in AnTT: the file that `write` builds, as lists end to end.
2. Contracts on `macho.rt`'s helpers, so that `write` ensures that it gives `macho_file image`, and `mac-macho`
   leaves the CLI's `unproved` list. The signature's bytes need nothing proved: the model reads only its length.
3. A lemma that `executable_of (macho_file image)` is that executable, from lemmas that read little-endian numbers
   out of lists end to end.
4. The same for `mac.rt`'s `executable`, from the ELF to the image.

Done of it: 1 and 2. `macho/` is the crate `arm64_macho`, which only allocates and never panics, and whose `write`
is proved to return `specs.file_of`, byte for byte, but for the UUID's 16 bytes and what follows where the
signature starts. A segment, the table's chain, the fixups and every command are each stated in `macho/specs`, and
each helper is proved to write its own (`macho/proofs`).

3 is done too, in `macho/reads`, the crate `arm64_macho_reads`, which only arm64 builds since it reads the file
with `Arm64Process`. Its `loads` says that `executable_of` of `file_of`, with no other library, is the seven
segments from the header at 2^32, the entry 16 KiB past the header plus the image's, and each import bound to its
slot of the table, 8 bytes apart, by C's name for it. It takes what `write` promises when it succeeds, and
`write` now promises all that it checks: each segment's bytes fit its memory, the file and the memory end in 64
bits, the headers' 32-bit fields hold their numbers, there is at least one import and at most 2048, with no
library there is no other library's import, and each import's name `names_fit`.

Proving it found two things that `write` didn't check, which it now does. `__LINKEDIT`'s memory could end past
2^64 from the base, and a name could have a zero byte, so that dyld would bind the wrong name. A name with a zero
now makes `write` fail, and so does one of 4095 bytes or more, which is a limit of the model of dyld, not of dyld.

4 is done as far as `mac.rt` goes. `write`'s promise is now `specs.Writes`, over plain lists and numbers, and
`writes-loads` takes it to what dyld reads. `mac.rt`'s `executable` calls `made_of`, which reads the ELF with
`arm64_macho`'s reads and promises that its file is `Writes` of the three `PT_LOAD` segments' bytes, sizes and the
entry. `linker-loads` says that a file with `link`'s headers at its start has the entry and the three segments of
its layout, each at its address in the file.

`link` now also promises `LaidOut` (`specs/Shape.antt`): its layout, each section's contents, its headers at 0 and
the body at 16384, which name nothing of Linux.

From those, `elf-memory` (`macho/reads/lemmas/Image.antt`) reads the image in a process that dyld starts of
`made_of`'s file. Each of the linker's addresses up to the image's end, 16 KiB past the header at 2^32 and the
slide, holds the linker's byte there below the zeros, and zero past them. That is the macOS side of what Linux's
`MapsBody` gives `link`'s `has_program`.

`link`'s `HasProgram` is now `HasImage`, over how a system holds bytes, and the entry's registers; `has_image` is its
proof over `MapsImage`. `mac-image` (`macho/reads/lemmas/Maps.antt`) is `HasImage` for macOS: in a process that dyld
starts of `made_of`'s file, the linker's program with each byte and its page's rights, 16 KiB past the header, by
`link`'s own proof. `elf-entry` gives the entry. On the way, `mac.rt` now refuses an ELF whose loads ask for more
than a page's alignment, which dyld wouldn't have kept.

What the join still needs of this step:

- The CLI writes the ELF to disk, as it streams a large link, and reads it back before `made_of`. The join takes
  the file system to give back what was written, which upstream's claim also trusts when it writes the executable.
- **Done:** the runtime's list of imports was a constant slice of strings, which doesn't reach AnTT. It is now
  `runtime::macos_imports()` (generated by `table.py`), whose contract is `map (λ it. it.now) result ≡
  spec.imports`, proved by computation (a misspelt name is refused). `mac.rt`'s `executable` passes it to
  `made_of`, whose contract names `macho.texts imports.now`; `executable` can carry that on when the top-level
  assembly needs it.

From the review of this step (roscopeco/rattle#1):

- Programs with foreign code are outside the end-to-end theorem. `writes-loads` covers no other library, and the
  model takes one `LC_LOAD_DYLIB` and binds only libSystem's ordinal. Covering them changes the trusted model.
- The model accepted some files that dyld refuses. It now checks that the commands fit in the file and `__TEXT`,
  that a library's path ends inside its command, and that the fixups lie in the file with what they point to inside
  their size. It still doesn't read segments' names, which needs a field that `Segment` hasn't.

## Step 3c: the runtime

The runtime is written in the baseline generator's assembler, whose instructions are the abstract machine of
`../x86/assembler/specs/Machine.antt`; on arm64 each is a few words of A64 that an arm64 processor is proved to
follow. `../runtime/theory`'s proofs (51 lemma files, 16,000 lines) are mostly about that machine: its most used
modules are the assembler's `Machine`, `Follows`, `Loaded` and `Assembler`. 24 of its files name x86 or Linux: the
x86 chip that follows the machine (`assembler_theory`'s `Chip`), Linux's `execve` and ELF loading, and Linux's
settings, clock and call operands.

But the runtime for macOS (`over/compiler/backend/runtime`) isn't Linux's with other calls. Its routines are its
own: each request is `macos::call`, a few raw A64 words (save, the arguments, `blr` through the table's slot, the
answer, restore) that aren't the machine's instructions, and some of Linux's work, such as advice on huge pages, is
gone. `runtime_theory`'s `IsLinux` is parametric in the chip and the kernel, but its routines' proofs are about
Linux's routines. So:

1. **A request.** A lemma that `call`'s words, run by the A64 model in a process of `process/src`, are the call of
   the slot's row (`Calls.antt`), with the arguments from the registers that the runtime's convention names, and
   leave the answer and the registers as `call`'s contract says. Every routine's proof uses it at each request.
2. **The routines.** Each of macOS's routines, from its words, over the machine where it is the machine's
   instructions (the encoder's A64 is proved to follow them) and with 1 at each request, does what the theorem about
   a process needs. `runtime_theory`'s lemmas about memory and the machine that name no system are shared, after
   they are split out of it, which x86's 209 of 209 checks.
3. **The start.** The routines that run before `main`, from what `Starts` gives, to `Started`.

Done of it, in `hosted/` (the crate `arm64_hosted`):

- The bridge (`lemmas/Steps.antt`): where a process holds an image's code and its pages let the thread do what the
  chip's rights let it (`Agrees`), the chip's runs over the image are the process's runs (`bridge`), over all 20
  kinds of step; `set_bytes-outside` (`lemmas/Bridge.antt`) shows each instruction of the model writes only its
  own bytes. `own-call` is a call of one of the runtime's own functions, as a step.
- Found on the way: the model of A64 has no `stp`, no `ldp` and no `add` or `sub` of SP, and the runtime's calls
  to libSystem used them, so each would have been undefined in the model. They are now single loads and stores
  (`over/compiler/backend/runtime/src/macos.rt`), checked against clang and on a program, and the suite and the
  native compiler's fixed point are as before.
- Of a request (1), for a host whose answer has no words (`Kind::Ignored`): done, as `ignored-call`
  (`lemmas/Host.antt`). From a process where the chip stands for the caller's core at the call's first word, the
  call's words run, as the process's steps, to the call of the slot's row, and then to a process that agrees again,
  where the chip stands for `returned`, the shape of `runtime_theory`'s `resume`: the result in `rax`; `rcx`, `r11`,
  the vectors, the flags and memory as they come out; every other register the caller's; SP as it was. Or the pipe
  breaks, or the world kills the process. Its pieces:
  - on the chip (`lemmas/Calling.antt`): the save (`save-runs`), the moves of the arguments (`arguments-runs`),
    `LoadAddress` step by step (`load-address-exact`, `load-address-stands`), the slot's load and `blr`
    (`slot-call-runs`), joined in `request-runs`; the restore (`restore-runs`, `restored-stands`). Each names its state,
    so SP and X30 are known by computation (`request-sp`, `request-x30`).
  - in the process (`lemmas/Request.antt`, `lemmas/Steps.antt`): the request arrives where PC is the function that the
    table's slot holds (`request-arrives`), by the bridge, which keeps all but registers and memory (`bridge-keeps`);
    then libSystem's two steps (`system-call`), all 17 of the model's other steps ruled out.
  - after the answer (`lemmas/Answer.antt`): the process agrees again (`answered-agrees`): the image's bytes are on
    pages the thread can't write and apart from `errno` (`Agrees.fixed`), so outside the frame and every buffer
    (`filled-outside`); and the save's slots are as they were, apart from `errno` (`Agrees.errno_apart`) and missed by
    every buffer (`filled-misses`).
- Found on the way: `call_slot` found the table with `adrp`, whose page is known only at link time, so its decoding
  would have been a proof of its own. It now uses the machine's `LoadAddress` into R11, which a call may change.
- **Assumed**, in the model: memory holds bytes where it comes from outside, at the start and after a call
  (`Starts.holds_bytes`, `ReturnsFrom`, `Answers.are_bytes`); and the world's received lists are bytes that fit the
  buffers (`Answers.received_fit`), as threads' `replies` asks (`fills` already assumed each list's length).
- A call's result, in MIR's terms, is what the program reads of the function's X0 and `errno` (`result_of`): minus
  `errno` on C's -1, X0's value otherwise. `errno`'s four bytes are the function's to set on any call
  (`Answers.errno`). So a negative success, as `lseek`'s on a device, and a success that sets `errno`, as
  `proc_pidpath`'s can, are described as they run (the review of a428abbde..66e4c3371, which found that the bounds
  that this replaced left both out). The join proves the answer's words compute it (`Resume.long-gives`,
  `int-gives`, `unsigned-gives`), and that it fits in 64 bits (`result-fits`).
- The slot's word decodes by `refl` where the slot is a number, as at each call site; over a variable slot `grind_qf`
  runs out of steps, so the lemmas take it as `IsSlotLoad`.

Since then, also done in `lemmas/Host.antt`: the call for any callee, `call-runs`, which takes the callee's part as a
hypothesis (it returns with SP and the save's bytes kept, or it ends); the callee as one of libSystem's rows
(`row-callee`, the shape the routines need) and as one of the runtime's own functions (`own-callee`, the shape
`macos::call` needs, as its 14 hosts bind to `Own` functions); and the answers `no-answer`, `status-answer`,
`wide-answer` and `narrow-answer`. Wide's failure path calls `__error` (`error-call`) and reads errno in the process
(`errno-read`).

Found and fixed in the model: errno is on a page of the system's (dyld's `__DATA_DIRTY` for the first thread, `rw-`),
and the system's pages were no page of the thread's, so the runtime's read of errno would have been undefined. A read
within errno's four bytes is now allowed (`reads_errno`, `may_reach`).

The own functions, each by its steps (that the model describes one, and that each returns as `OwnReturns` says, with
`Same` of the process, or ends): `__error`, `yield`, `wake_one`, `wake_all`, `wait`, `wait_at_most` (which may stay
stuck), `exit`, `signal` (`handle`), `getrlimit` (`stack_limit`) and `mmap` (fresh, zeroed pages, or ENOMEM).

Also fixed in the model: `getrlimit`'s step said only that the pages were kept, so the bound functions, the system's
pages, errno and the rest could have been anything after it. It now pins them as every other step does.

Not covered, by the model's choice: `pthread_create`, `pthread_detach` and `pthread_exit` have no step, so a program
that calls them is undefined; the first theorem is for one thread (see Threads).

From the second review of PR #1, fixed: errno is a 4-aligned word below 2^47 (`Starts.errno_word`), every bound
address is on a system page (`bound_system`), the first stack is readable (`stack_readable`). `tests/start/check.py` checks on a real
process the stack's room and errno's address at the entry (its alignment, bound, and that it is outside the image and
the stack, in a module of the system's); of `bound_system` it checks the file's slots, not that nothing else is bound; and `call-runs` passes the answer's words where the callee returned, with
`Same` and `Did`, and ties the result to the answer's (`view f ≡ after_restore (view b)`). Since done: the answer's words keep the trace,
and `call-runs` passes it on; `Host::Write` is the model's report, not an own step (`report-call`, `write-callee`). The
reach of `LoadAddress`'s 32-bit distance is `IsLoaded.reaches` (`x86/assembler/specs/Loaded.antt`), which every near
relocation of loaded code meets, so `call_slot`'s with the rest. Still to do from it: that a normal reply exists for
each row, where the routines name their rows (`row-callee` covers every reply the model allows, but the progress it
shows while waiting is the kill); and, for the join, the save's slots readable and room for 128 bytes and the
callee's frame below SP.

Of the routines (2), in `lemmas/Routine.antt`: a routine through which a program calls one of libSystem's functions,
whole (`routine-runs`): `ENTER`'s stores and moves (`enter-saves-runs`, `entered-k`, `enter-moves-runs`, C's arguments
by `c_arguments`), the variadic stores (`after-two-runs`, `after-three-runs`, or none), the slot's call, the callee and
the answer as in `call-runs`, and `LEAVE` (`leave-runs`), back to the program as `HasReturned` needs: PC the address
on its stack, that stack 8 higher, `rbx`, `rbp` and `r12` to `r15` read back from their slots, X0 the answer's.
`unsigned-answer` is `Unsigned`'s; `Long`'s and `Int`'s are `wide-answer` and `narrow-answer`. And `Agrees` at the
start, from `Starts` (`start-agrees`, `lemmas/Start.antt`), with any rights within the start's (`fewer-rights`).

Found and fixed in the runtime's spec for macOS, on the way to applying these to its real code:
- `Words` didn't say where it ends, so a routine's layout wasn't fixed by `ForeignCode` or `CallsHost`. It does now.
- `CallsSlot`'s reference to the table may be far, a jump to the linker's stub, whose end the spec didn't give. `refer`
  now promises its exact size, and the reference is `Sized 20`. The table's load is a hypothesis, `LoadsTable`, of
  every call through the table; `near-table` and `far-table` (`lemmas/Far.antt`, each of the stub's words run exactly)
  meet it, and `table-of` (`lemmas/Fragments.antt`) picks by the spec's fragment.
- `foreign-layout`, `host-layout` and `reads-error-layout` read where each piece's words are from the spec's fragments.

A whole host call from the runtime's code: `yield-call` (`lemmas/Code.antt`). From a process where the chip stands for
the caller's core at code that meets `CallsHost Yield`, the call runs to where the chip stands for `returned` at its
end, with SP as it was, through every piece above: the layout from the spec, the table's load near or far, the own
function's steps, `Narrow`'s answer with its own call of `__error`, and the restore. Left to the caller, for the join:
the table's slots in the image, what they are bound to, room for the frame, and `errno` outside it. The other hosts
follow it, each with its own function's steps.

The host calls by their answer's kind, from the runtime's code (`lemmas/Code.antt`): `narrow-own-call` (Unmap, the waits,
the wakes, Yield, Limit), `wide-own-call` (Map), `ignored-own-call` (Exit, Signal, EndThread) and `write-call` (Write, by
the model's report). Each takes the function's steps as a hypothesis about the state where the request arrives, which
the own functions' step lemmas give; `yield-call` is `narrow-own-call` for Yield, with its result. Spawn and Detach, of
kind Status, and EndThread call functions that the model gives no step, so a program that calls them is undefined
(one thread). Munmap's steps wait on the rights following the heap, as below.

The routines from the runtime's code, by their answer: `foreign-unsigned-call`, `foreign-long-call` and
`foreign-int-call` (`lemmas/Code.antt`), each `foreign-call` (`routine-runs` from `ForeignCode`, with `after-fixed` for
the variadic stores) with `row-callee` and the answer. Left to the caller for each of the 86: the row and its buffers
where the request arrives, its slot in the image, the room, and the return word apart from the room.

For the join: the table of pointers is in `__DATA_CONST`, which macOS fills and then makes read-only (`SG_READ_ONLY`,
checked by `tests/start/check.py`). So the chip's image there can hold the table's bound bytes too, and every process
that agrees holds them (`slot-holds`, `lemmas/Code.antt`): each call's "the slot holds its function" follows, with no
invariant of its own.

Next of 1: `munmap`. It removes pages, so `Agrees` after it holds only where the range misses the code, the image and
what the chip's rights reach; as those rights are fixed for a run, this waits on how the routines' proofs let rights
follow the heap. Then each row's reading from the argument registers; and, for the join, `Agrees` at the start from
`Starts` and that the table's slots keep dyld's binds.

## The join's shape (3e), as planned

`../refinement/threads` proves a program from its functions on an abstract machine whose system is a `Kernel`
(`threads/src/Kernel.antt`): `service_at` names the service that a thread asks for at its registers, `Resumes before
result after` what it leaves. `Stubs.are_not_run` asks that no service is where the processor may run an instruction of
the abstract image, and `Stubs.do_routines` that each of the runtime's routines `Requests` its service and, resumed,
returns as MIR's call does (`threads/src/Stubs.antt`). `../refinement/linux` then shows that a Linux process follows
that machine (`Follows/`), and `IsLinkedAt` is what is left for the linker.

On macOS, a service is each piece of the runtime that runs on dyld's stack: a `macos::call` block (`CallsHost`: the
save, the arguments, the slot's call, the restore), and a routine for a row (`ForeignCode`) from ENTER up to LEAVE's
last two words. Those two, `ldr x30, [x4], #8` and `ret x30`, take the return address from the program's stack, so the
abstract machine runs them: `Resumes` sees only registers, and can't name a return address that is in memory (the
review of 9d18fc806..d2f0d8ad7 found that the plan's first version did). Linux's `syscall` instruction and its vDSO clock are its counterparts: the vDSO is
foreign code run over many steps (`linux/specs/Lemmas/Clock.antt`, `linux/lemmas/Follows/Vdso`).

This is sound because of where these pieces run. `claim_stack` maps a new region for the program's stack (`rsp`, X4,
`over/compiler/backend/runtime/src/launch.rt`), and SP stays on the stack that dyld gave. Every room, save and libSystem
frame is on dyld's stack, and nothing else of the program or the runtime addresses it (the `macos::raw` words in
`thread.rt` use X0 to X13 only). So the abstract machine's memory is the program's: its image and what it maps. dyld's
stack, `errno` and libSystem's pages are outside it. A service then writes of the program's memory only what its
service may (`kernel_writes`): a row's filled buffers, and `getrlimit`'s answer (`reads_size`, 16 bytes in the
settings, which `Prepares.asks_for_size` asks to be loaded and writable). None needs to lend stack, which only
`transfers` may (`Transfer.lent`).

Why not a larger or smaller piece:

- A whole routine of the runtime's own, such as `map_pages`, can't be one service. `Stubs.DoesMap` asks it to
  release cached regions after a refusal, by atomic instructions that the abstract machine runs after the service
  (`MakesRoom`, `Takes`). The words around a block are ordinary code, and may write only the routine's scratch, the
  program's stack below its frame (`Stubs.RunsWithin`, `scratch_of`). They don't touch dyld's stack.
- The libSystem function alone can't be one either: the save and ENTER write dyld's stack, which the abstract machine
  doesn't have, and the answer, with `errno`, is known only after `__error`.

The pieces:

- **The abstract image** holds the program's code and the runtime's, without the services' words, so `are_not_run`
  holds at each service's start.
- **`service_at`**: at a block's or a row's routine's start, the service that its host or row names, from the
  registers that the chip keeps for x86's (`rdi` in X7, and so on; `arrival-arguments` has C's in X0 to X5 where the
  request arrives). A row is `finds_transfer` (`DoesTransfer`, no lent stack), `Exit` is `ends_process`, `Yield`
  `yields`, the futex hosts `waits` and `wakes`, `Map` `maps`, `Unmap` `unmaps`, `Limit` `reads_size`, and so on.
- **`Resumes`**: what the piece leaves, as a function of its registers (`join/specs/Kernel.antt`): PC its end, SP as
  it was, X0 the answer, and the registers that it keeps. A block keeps all of x86's but `rax`, `rcx` and `r11`
  (`call-runs`, `returned`); a row's routine keeps `rbx`, `rsp`, `rbp` and `r12` to `r15`, and the abstract machine
  then pops the return address. So `do_routines` for a row is `Requests` with no step before the service, then
  `ReturnsValue` through the two words; for the runtime's own routines it is their words around the blocks, as
  upstream's are around `syscall`.
- **What the simulation needs of each piece's lemma**: the memory and SP that it leaves, and not only its registers.
  `routine-runs`, `call-runs` and their wrappers pass on that the request saw the bytes outside the save or the room as
  they were, that the end has the answer's bytes outside libSystem's frame, and the final SP (the same review).
- **The simulation**, a counterpart of `linux/lemmas/Follows` for one thread and no store buffers: an ordinary step is
  the chip's step (the bridge, `lemmas/Steps.antt`); while a routine runs, the abstract thread is `in_kernel`, and the
  relation carries the rest of the routine's `ProcRuns`, so each step of the process consumes one `advances`; the
  request and the answer move the phase to `asking` and `copying`, and `arrives` answers. Memory agrees on the
  program's memory. SP is dyld's stack's, with room for a routine, at every step outside a routine.
- **The start**: `IsStart` from `Starts`, with `start-agrees`; the start code (3d) is `prepares`.
- **The end**: `FollowsSource` of the abstract machine gives `RunsAs` for the process, as `linux/lemmas/Executable.antt`
  does.

### The join so far (`join/`, the crate `arm64_join`)

- `specs/Services.antt`: each host's service, from Linux's syscall registers as the blocks move them.
- `specs/Kernel.antt`: the pieces (a block, a row's routine without LEAVE's last two words, the start's claim),
  their lengths, `Resumes` as a function of registers, a row's transfer from the model's `row_for` and `reading_of`
  at the arrival, `macos_kernel` and `macos_host`.
- `lemmas/Frame.antt`: an instruction's registers depend on memory only through what it reads, and what it writes
  only on the registers and those bytes (`same-reads`, `same-writes`), for every instruction of the model.
- `lemmas/Retire.antt`: an instruction's action, `Permits` from the chip's `Allows`, and `may-retire`:
  `MayRetire` for the model's own `execute`.
- `lemmas/Relation.antt`: what an access reads or writes, its rights allow (`reads-allowed`, `writes-allowed`);
  `Matches`, the relation between instructions; `fetches`, `reaches` and `only-runs`: where threads' machine may run
  an instruction, the process's only steps are that instruction's `Step.runs` and the world's kill.
- `lemmas/Ordinary.antt`: `ordinary-follows`, done: from `Matches p A`, where no service starts and threads' machine
  is sound at the begun task (`IsSound`, which `FollowsSource.is_sound` gives at every state it reaches), a step of
  the process is the kill, or a run of threads' machine (`begins`, `retires`, and `flushes` for a store) to a process
  that `Matches` the next.
- `lemmas/Traps.antt`: a panic's or an overflow's trap: the process's only steps are the trap's signal and the kill,
  and threads' machine enters `ends_process` and ends.
- `lemmas/Pieces.antt`: while a piece runs, the relation is a `ProcRuns` of `Catches`: every way of the process
  through the piece ends where threads' machine can step to a process that `Matches` it (`piece-step`).
- `lemmas/Blocks.antt`: `block-keeps` (a block keeps x86's registers but `rax`, `rcx` and `r11`), and each
  block that nothing sees as threads' service: `yield-follows` (`yields`), `exit-follows` (`ends_process`, by
  `exit-call`), `signal-follows` (`sets_up`, by `signal-call`), `wake-follows` (`wakes`, which with one thread wakes
  no one, by `plain-narrow-call`), `limit-follows` (`reads_size`, by `limit-call`; `lemmas/Limits.antt` reads the
  answer back), `wait-follows` (`waits`: a return is `skips_sleep`, a wait stuck for good is `sleeps` and `settles`,
  deadlocked in both: `StuckAs`), `timed-wait-follows` (`yields`), and `map-follows` (`lemmas/MapBlock.antt`, with
  `lemmas/Maps.antt`): granted, `reserves_pages` and `grants_pages` at the first page's address (threads' 4 KiB pages
  of the region lie in the model's 16 KiB ones, which were free, and nothing is leaving), with zeros in both and both
  ledgers counting the bytes asked; refused, `refuses_pages`, -12, both counting the refused size alike.
- `lemmas/Rows.antt`: `rows-low` (every row of the table reads among the first 8 arguments, by computation), and
  `transfer_at-same`: two register files that agree on X0 to X7 and SP give the same row, reading and transfer. So a
  row's request that threads' kernel finds at the routine's start is the model's at the arrival.
- The blocks' hypotheses are still
  `yield-call`'s, and two of the join's: the kernel's `Resumes` there is the block's, and the program's memory is apart
  from the save and libSystem's frame. They come from the load's layout next.

Next, in this order:

1. `Matches p A`: one task; no stores in the buffer; the abstract memory is the process's where the host has loaded
   or the machine has mapped; those addresses are the process's to read (and to write, where writable) and not the
   system's; the image's code is the process's; the same trace; the ledger within `LooksLike`'s bounds; running;
   the task `ready` at the process's registers, or `in_kernel` with the rest of its piece's `ProcRuns`.
2. An ordinary step: done (above).
3. The pieces: `enters`, the kernel's steps by phase, and `resumes`, from `routine-runs`, `call-runs` and their
   instances; the panic and overflow stubs as `ends_process` (done). As the review of fef0cd551..289d9cb83 found,
   the `ProcRuns` tree relates only work that nothing sees. A piece with a visible step is cut there, and threads'
   machine moves at each cut. For a row: `gathers` and `sends` into `asking` when `Step.calls` appends the request,
   `replies` into `copying` when the reply's event appears, then the answer. An untimed wait that is stuck is
   `asleep false`, with every task stuck for `deadlocked`. At each cut the relation carries `LooksLike`, that the
   process is defined, and the kill's prefix. When `piece-step` arrives, the same step of the process is handed on
   from the `Matches` that threads' machine has caught up to. Done: `Yield`, `Exit`, `Signal`, the wakes, `Limit`,
   `Wait`, `WaitAtMost`, `Map`. Left: `Unmap` (macOS unmaps whole 16 KiB pages and threads 4 KiB ones, so it needs
   that threads' maps lie in distinct 16 KiB pages), the claim, the report and the rows (visible requests and
   replies), and `Spawn`, `Detach` and `EndThread`, which the model has no step for.
   - `Unmap`: threads' `removes_pages` unmaps `whole_pages` of the range, in 4 KiB pages; macOS unmaps whole 16 KiB
     pages. Distinct 16 KiB pages per map aren't enough (the review of 289d9cb83..eecaab8f4): map 8192 bytes at S and
     unmap `range S 4096`, and threads keeps `[S+4096, S+8192)` while macOS removes its page. And threads' service takes
     a 4 KiB-aligned start that the model's `unmaps` refuses. So the second invariant carries each live map's extent,
     and an unmap is shown to remove a whole map, from its start, or a rounded tail with none of the program's bytes.
   - A row: `routine-runs`' tree hides the request and the reply inside `system-call`. So the row is simulated in
     phases, from hosted's parts. The words up to the arrival (`request-arrives`) are invisible. At the arrival, the
     model's `calls` appends the request, and threads' `gathers` and `sends` do the same. While `calling`, the
     process may be killed, break a pipe, or be answered (`replies`, then threads' `replies`, `copies` and
     `has_copied`). The answer's words and LEAVE are invisible again, to `resumes`. One obligation first: the
     transfer that threads' kernel finds at the routine's start (`Kernel.transfer_of`, from `arrival_of`) is the
     model's reading at the real arrival. The two register files differ in X11, X16, X30 and PC, and `row_for` and
     `reading_of` read registers only through `argument`: X0 to X7, and stack words at SP. So it needs every index that
     a row uses, in its test and its kinds' extents, to be below 8, which a check over `rows` gives by computation
     (done: `lemmas/Rows.antt`). The words up to the arrival are `routine-arrives` (done, `hosted/lemmas/Routine.antt`).
     At the request, threads' `sends` shows `request_for` of the transfer and the model's `calls` shows `request_of`:
     the same name and arguments, and the same sent bytes if the reading's `sent` is the bytes of its `reads` ranges
     (a lemma about `read_all`) and threads' memory holds the process's bytes there (the ranges are readable by the
     model's `AllReadable`, and in the program's memory by `IsSound`). Done: `request-same`, from `read_all-sends`
     and `bytes-at-in`. At the reply, threads' `replies` asks that MIR's row allows the event; the model's
     `MayReply` says so only where the row accepts what was sent, and allows anything otherwise. So the reply's phase
     needs `accepts` of the sent bytes, which a sound thread's request should give (MIR's call would be undefined
     otherwise); and the reply's event is the model's by `Answers.is_its_reply` and `request-same`.
     Done so far, in `join/lemmas/`: `RowSteps.request-steps` (gathers and sends, with the model's request event);
     `RowReply.reply-steps` (replies with the model's reply as its event, one store of what the call wanted over its
     buffers, its flush, and has_copied), with `replied-ram` and `Fills.filled-is`: threads' memory after it is the
     model's `filled_in`; `Replies.received-fit` and `may-reply-allows`; `Rows.rows-named` and `call-of-row` (every
     row is one of MIR's calls). The model's `Answers` gained `result_fits` and `received_fit` for this (see the
     assumptions). The resume: `hosted/lemmas/Routine.antt`'s `routine-serves` cuts the routine after LEAVE's eighth
     word, and `foreign-call-serves` and its answers' versions after it (each full version is its serving version and
     `leave-tail-done`, so no proof is kept twice); `Resume.antt` has `Resumes`' parts: `wide-gives`, `narrow-gives`
     and `unsigned-gives` (X0 is the world's result, `errno-answer-of` for a failure), `stores-length` (with
     `ForeignLayout.lands`, `is_next`) and `row-keeps` (`keeps_others`). Still to do: the piece's whole run as
     `Catches`, joining `routine-arrives`, `request-steps`, `reply-steps` and the resume, with `Matches` again at its
     end (memory apart from the frame and `errno`).
     The shape (after the review of a428abbde..66e4c3371): three lemmas, each a tree whose leaves come right after a
     visible step, so no state between a visible step and threads' catching up is left unrelated. (1) From the
     routine's start, `routine-arrives` to the arrival, then the model's `calls` (hosted's `asks-cases`), whose leaf is
     `asked` with threads after `enters`, `gathers` and `sends` (`request-steps`). (2) From `asked`, the model's
     `replies` (`answers-cases`, `row-replied`), whose leaf is the answered process with threads after `reply-steps`;
     a kill; a broken pipe is excluded, as threads' `IsSound.is_set_up` at the entered state says the process ignores SIGPIPE by any transfer (carried back to the arrival by the second invariant), and the model's `breaks_pipe` checks no row name. (3) From there, `foreign-*-call-returns`, whose leaf is LEAVE's
     eighth word with threads after `resumes` (`Resume.antt`), in `Matches`.
     At `enters`, threads' kernel resolves the row's transfer from its own memory (`found_in`, through `arrival_of`),
     so the transfer is the model's where the two memories agree on what the reading reads: the bytes it sends (a
     lemma over `read_all`, `string_at` included, like threads' `IsFound`), and the argument words at SP. Those are the
     variadic stores' (`rows-stored`, by computation: every row reads only the arguments in registers and the two
     words stored after a `fixed` of 2 or 3; a bound of none stored fails), which `arrival_of` and the model both
     compute from the same registers.
     Done, in `lemmas/Found.antt` and `Rows.antt`: `reading-agrees` (a reading over two memories that agree on its
     argument words below `row_end` and on its ranges), `arrival-bytes` (`arrival_of`'s memory depends on the start's
     only pointwise), `two-stored`/`three-stored` and `arrival-args` (the argument words agree at two arrivals from
     the same registers), `row_in-bytes` (the same row is chosen), `rows-fixed` (rows with one name share `fixed`).
     Left for the transfer at `enters`: that the reading's ranges are in the program's memory, where threads' memory
     is the model's (from threads' soundness of the thread's request, or `IsFound`), and that the piece's `fixed` is
     its rows' (the layout's, with `MACOS_IMPORTS`, task 5).
     Done, in `lemmas/RowPhases.antt`: (1) `request-phase` (leaf `RowAsked`), with `request-phase-steps` (enters,
     gathers, sends); (2) `reply-phase` (leaf `RowReplied`), whose hypotheses still to discharge are that MIR's row
     accepts the request (threads' soundness), that threads' memory holds bytes on the filled ranges, and
     `ignores_broken_pipes` (the second invariant). Left: (3) the answer, `foreign-*-call-returns` from the answered
     process with a `ServedDone` that resumes threads' thread (`Resumes`, from `Resume.antt`) and gives `Matches` at
     LEAVE's eighth word: memory on the program's is `replied-ram`'s `filled_with`, which is the model's `filled_in`
     (`filled-is`), apart from libSystem's frame and `errno`, which the answer's words and LEAVE leave as they were.
     Done: `resumed-matches` (the end's `Matches`, from what `f` and threads' state kept). Found on the way: a
     `ServedDone` callback is typed for any `a` with `RowDid`, so it can't know that `a` is the answered process that
     threads matched; hosted's `foreign-*-call-returns` now take `Extra`, and their `Did` is `RowDid × Extra`. The
     answer phase sets `Extra a` to `a ≡ t` (the RowReplied leaf's process), and its callback: `Resumes` from
     `pc_f` with `ForeignLayout.lands` and `stores-length` (`is_next`), `long-gives`/`int-gives`/`unsigned-gives`
     with `errno-answer-of` and `errno-answer-same` over `Answers.memory` (`gives`), `row-keeps` with `Stands`'
     registers (`keeps_others`), `sp_f`; memory: `post`, `Answers.memory`, `with-errno-outside`, `filled-is`, and
     `filled_with` pointwise in its old memory, back to `pre` and `Matches.bytes`; then `resumed-matches`.
     From the review of 66e4c3371..d45e355ee, for the composition: `reply-phase`'s acceptance comes from threads'
     soundness (`Proofs/Steps/Calling.antt`'s `was_accepted`, exported at `asking sent` for the actual `request_for`,
     then rewritten by `request-same`), not from the world. The transfer at `enters` is best taken from threads'
     side: `enters` first, then `FollowsSource.is_sound` at that reachable state, whose `pins` put the sent ranges
     in loaded or mapped memory, where `Matches.bytes` gives agreement, and `IsFound` instantiated with the model's
     memory before ENTER identifies the transfer with `transfer_with r it`. Two obligations stay explicit there: the
     saves and the variadic stores miss the program's memory, and the ranges don't wrap (threads' `in_range` adds
     without wrapping; the model's reads wrap), from a bound on loaded and mapped addresses.
     Done since: `row-done` (the answer's `ServedDone`, generic in the answer, with its `Gives` as a hypothesis, and
     `Matches` at threads' resume), `answer-memory` and `filled_with-at`, and `long-row-gives`, `int-row-gives` and
     `unsigned-row-gives` (each answer's `Gives`, with `errno-at-answer`). Left for the answer phase: applying
     `foreign-*-call-returns` at the RowReplied leaf's process `t`, with `Extra a = (a ≡ t)`, `row-replied`'s
     `Returns` (its `Did` paired with `refl`), and `row-done`; then the three phases joined for each answer kind.
     Done since: `answer-phase`, which takes `foreign-*-call-returns` partially applied (the use site gives the layout
     facts and `Extra a = (a ≡ t)`) with `row-done` and `row-replied`'s `Returns`. So a row has all three phases as
     lemmas (`request-phase`, `reply-phase`, `answer-phase`); joining them, and discharging their hypotheses
     (acceptance, `is_set_up`, the transfer at `enters`, memory's bounds and apartness), is the composition's (5).
   - The report (`Host::Write`, `write$NOCANCEL` to fd 2): `service_of_host Write` was `none`. It is a row in
     the model (`report_row`, `Step.reports`), with a visible request and reply, so it is done as the rows are: its
     service `finds_transfer` of `report_reading` (from X0 to X2 at the block's arrival), and three phases. A block
     ends at its restore, which leaves nothing to the program, so no tail is cut; `call-runs` needs the same two cuts
     as `routine-runs` had: to the arrival (`call-arrives`) and from where the function returns (`call-returns`).
     Done: `service_of_host Write` (`finds_transfer` of `report_transfer`, at `c_registers`); hosted's `call-returns`
     and `call-serves` (`call-runs` is the two, with `request-arrives` its arrival part), `write-call-returns` (with
     `Extra`; `write-call` is `call-serves` with it) and `write-callee` by `row-replied`; the join's
     `report-request-phase`, `reply-phase` with `report_row` (`report-named`), and `report-done`, which
     `write-call-returns` takes at the answered process with `Extra a = (a ≡ t)`. Left for the composition, as for
     rows: the transfer at `enters` (`report_transfer` at `c_registers` against the model's reading at the arrival)
     and the phases' hypotheses. From the review of d45e355ee..1bf96013b: a wrong fd, where the model may take
     `reports_badly` and threads' `none` lets the thread `begins`, is excluded at a reachable Write start by
     `IsSound.instruction` on `executing start []` against `MayBeAlone` (the abstract image has no instruction at a
     piece's start). The program's memory must be apart from `[S−d−frame_room, S)` for entry SP `S` (`d` 96 or 128),
     not only from the callee's frame, for `q0.bytes = p.bytes` on it; `errno_apart` and the writable non-system
     stack give the rest. `IsSound.fills` is taken before the answer (`is_being_filled` ends with it), and with
     `Matches.code_fixed` keeps code out of the fills; non-wrap from the last byte and the address bound, or the
     pointer word's for an empty fill. `row-done` and `report-done` close into `Catches`, whose success branch
     carries only `Matches`: the second invariant (3b) has to ride there too.
     Done: the second invariant's first field, `Matches.pipes` (set up implies SIGPIPE ignored), kept by every step,
     so it rides in `Catches`' success branch. Next field, the stack's: the program's memory apart from
     `[S−128−frame_room, S)` for the SP that the pieces see. That needs SP fixed between pieces, which nothing states
     yet: `Stands` relates x86's core, which has no SP, so the theory's lemmas for the translated code don't say they
     keep it. Two ways: give the theory's template lemmas an SP conjunct (each runs with SP as it was), or state
     `KeepsSp image` (no word of the abstract image writes SP) and prove it of what the code generator emits. The
     first follows the proofs that already exist, instruction by instruction, so it is the one planned.
     Done instead, as directly provable: `KeepsSp image` stated on the model's instructions (only `with_base` writes
     SP, by writeback loads, stores and moves), an obligation on the code generator like the linker's, which
     `ordinary-follows` takes. With it, `Matches.stack` (the program's memory apart from `[SP−128−frame_room, SP)`)
     and `Matches.errno` are kept by every step (a new map is of free pages, which `map-follows`' hypothesis puts
     apart from the save, the frame and errno). `pieces-apart` gives from them every piece's apartness, so the
     blocks', the rows' and the report's lemmas no longer take it.
     The start: `begin-matches` (`lemmas/Parse.antt`) gives `Matches` from threads' `IsStart` and the model's
     `Starts`, through `start-matches` (`Begin.antt`) and `start-loader`: threads' host loads `loaded_by` and
     `loaded_writable_by` of the segments after `__PAGEZERO` (`Loaded.antt`: readable, writable, off the system's
     pages, apart from the stack below SP), and `parse-shape` inverts `executable_of` for the segments' shape and
     layout. The model gained `Starts.stack_deep` (dyld's stack reaches 64 KiB below the entry's SP; `check.py`
     tests it: 8369440 bytes on a real process). Left for the start: `ImageLoaded` (the abstract image's code is
     what dyld loaded, from the linker's `LaidOut`), and the loaded memory's bytes, registers, nothing mapped, no
     refusals and not set up at threads' first process. Done since: `image-loaded` gives `ImageLoaded` from
     `elf-pages`' and `elf-memory`'s conclusions, for the abstract image being the ELF's code where dyld put it.
   - The composition (5), begun in `lemmas/Stage.antt`: `Stage`, the simulation's relation (`Done`: threads' machine
     reaches a state that matches the process, has ended as it has, or is stuck as it is; or a tree of up to three
     phases), `stage-step` and `stage-path` (every reachable state is in `Stage`, but for a kill), given `FromDone`
     (a step from a matched process: the ordinary step's and the pieces' lemmas, by the service at its registers),
     and `done-looks` (a matched process's snapshot `LooksLike` threads' state, for `FollowsSource.is_explained`).
     Found: `is_explained` asks the same of a node inside a tree, where threads' machine hasn't caught up. That holds
     where every step before a leaf keeps the snapshot (trace, status, ledger), so the tree's nodes look like its
     root. The model's `maps` and `unmaps` change the ledger inside their blocks' trees, so those blocks are to be
     cut at their own step, as the rows are at theirs, with the leaf right after it and threads' kernel caught up;
     `Exit`'s own step ends the process, where its tree arrives. The trees then carry that their steps keep the
     snapshot (a quiet variant of `ProcRuns`, or a lemma per piece). `QuietRuns` is defined, with `quiet-step` and
     `runs-quiet`; the pieces' trees are still `ProcRuns`.
     `FromDone`'s cases so far: `ordinary-from` (no service at the registers: `ordinary-follows`), `block-from`
     (threads' `enters`, then the block's tree, `piece-from`; every block's tree now carries `Past`, so no leaf is its
     root, `not-at-root`), and `row-from` with `row-later` (the request, reply and answer trees into `Stage`'s three
     levels, `phased-from`; `asked-not-root`). Done since, each a whole case of the step from a matched process:
     every block (`yield-`, `exit-`, `signal-`, `wake-`, `timed-wait-`, `limit-`, `wait-` and `map-from`: the block's
     `-follows` under the pieces' rights, with what `Matches` gives filled in: Agrees by `matches-agrees`, SP's depth,
     the save's room, libSystem's frame and errno by `room-at`, `frame-at` and `errno-at`, which `Matches.deep` and
     errno's bound now carry); the traps (`trap-from`, by `trap-steps` and `traps-follow`); the rows of each answer
     kind (`long-`, `int-` and `unsigned-row-from`: hosted's `foreign-arrives` and `foreign-arrival` for the arrival,
     `request-phase-with`, then `asked-run`, which is `row-replies` and `row-answering`, with hosted's
     `foreign-*-call-returns` and `row-replied`); and the report (`report-from`, with hosted's `host-arrives`,
     `report-request-phase-with`, `asked-run`, `write-call-returns` and `report-done`). The arrival's Agrees is known
     only at the arrival tree's leaves, so the request phase carries a fact `E` from them to the answer. A stopped
     process: `step-activity` (every step starts running or calling, but the kill of a stuck one), so an ended one
     takes no step and a stuck one only the kill, and `FromDone` is `from-matched` of the matched case.
     `resumes-at` and `service-at`: at a piece, `macos_kernel`'s `Resumes` and service are the piece's.
     Done since, from threads' soundness (`Entered.antt`, `Sound` = `FollowsSource.is_sound`), at the state right
     after `enters`: `entered-set-up` (the transfer is the process's, so `is_set_up`), `entered-found` (by `IsFound`,
     threads' kernel finds in its memory what it finds in the model's, since the bytes it sends are pinned, so loaded
     or mapped, where `Matches.bytes` agrees), and `entered-fills-*` (threads lets its kernel fill only what the
     thread may write: so the fills hold bytes, miss the image, and with `reading-starts` don't wrap). The model's
     side of the transfer: `row-transfer` (hosted's arrival keeps X0 to X7, `slot-arrival-regs`, and memory, so
     `enters-transfer` applies). MIR's call is the row's (`call-of-row`, `named-call`). So a row's case takes, beyond
     its layout facts, only that the rows of its name fix its count of fixed arguments, and acceptance.
     Acceptance (done, by the review of 1bf96013b..6d7dbe7b4's route): MIR's call is undefined unless it accepts what
     is sent, and threads proved this of a sound source (`was_accepted`) without exporting it. `HasRequested` now
     records it for the visible request (`request_for transfer sent`, which drops the unshown header and list), and
     `IsSound.accepted` exports it at `entered`, for `sent_from (seen_by now.memory id) it`; Rehost, Unveil and Boot
     pass it on. The join's `entered-accepted` takes it, and `request-same` turns it into the model's request.
     The report's transfer (done): `report-args` (X0 to X2 at the arrival are `c_registers`'), and
     `entered-found-at` with the arrival's memory, which agrees with the model's on the program's (the save writes
     only below SP, apart from it by `Matches.stack`).
     Fixed-argument counts (done): the rows' cases took a fact over every `Row` value, which can't be given; it is
     now `FixedFits` over `rows`, a Bool, and `routines-fixed` checks it for every routine the runtime makes.
     The return word (done): the word at X4 that LEAVE's `ldr x30, [x4], #8` reads after a row's piece.
     `return-word` (`Return.antt`): threads' machine gets through the call by itself (the reply `can_answer` gives,
     which fills nothing), resumes after the piece, and begins the load there; `IsSound.instruction` then gives its
     rights, so the word is loaded or mapped and ends below 2^47. Hosted asked more: that the call keeps the word,
     which needs the call's fills to miss it, and no fact of threads gives that. The join never used it (`row-done`
     ignores it), so hosted now gives it only under `RetKept`, which only the path that runs LEAVE's tail supplies,
     and K's bytes need only be apart from errno, not writable. The row cases take instead two layout facts: no
     piece starts after the piece, and the image holds the load there.
     `ordinary-sound` (done): where no service is at the registers, `UserStep.begins` and `Sound` give the
     `IsSound` that `ordinary-from` asks.
     The dispatch (`Dispatch.antt`, `matched-from`, a `FromBound`: `FromDone` for processes with the start's
     bindings and stack limits, which no step changes, `path-bound`, `path-limit`). Done: the ordinary step, the
     traps, and every block but `Write` and `Unmap`: Yield, Exit, Signal, Wait, the wakes, the timed wait, Limit,
     Map, each from its `-from` with `Laid`'s facts. A block whose service has a guard meets it, and one that names
     no service (Spawn, Detach, EndThread, the thread queries) is never reached: `quiet-piece`, as threads' thread
     would run an instruction there and the abstract image has none (`Laid.absent`). From threads at the entered
     state: the waited word (`entered-waits-word`), the place a size goes (`entered-fills-place`). Found on the way:
     `free_apart` in Map's lemmas asked errno apart from every page the process doesn't have, which can't hold of
     errno's own page; it now takes that the page isn't the system's, as `maps` gives (`free-apart` proves it);
     and Limit's place may lie above SP as well as below the save.
     Since, from threads at the entered state, the rows and the report no longer take what a call reads and fills:
     `reading-sends` and `entered-reads-fine` (the reads agree with threads' memory: they are pinned, so loaded or
     mapped, and start below 2^64), `entered-reads-readable` and `entered-fills-writable` (the process's rights over
     them). hosted's `foreign-arrival` gives the arrival's memory (ENTER and the stores write only below SP).
     Done since: the rows and the report. `entered-finds` (threads' kernel always finds a transfer, by `IsFound` over
     its own memory) and `entered-sent-agrees` give the model's row and reading at the arrival (`arrival-transfer`,
     `enters-transfer` read the other way; `row-at-arrival`, `report-at-arrival`). `RowLaid` is a row piece's facts;
     `long-`, `int-` and `unsigned-row-case` derive the rest: the table's load (hosted's `foreign-table`), the
     slot's word after the stores (`foreign-keeps-image`, `image-slot-holds`), the bytes kept (the save's window,
     apart from the frame, errno and the fills: `entered-fills-miss`), and the answer's kind (`AnswerFits`, checked
     for the runtime's table by `routines-answer`). The report's case is in `matched-from` itself.
     Left of it: two named hypotheses of `matched-from`, `unmaps` (the Unmap block) and `claims` (the claim of the
     stack); then `QuietRuns`, and `Laid` proved of the linked file as the macOS `HasProgram`.
     **Found by the review of a6b11cdb1..45e5b672a, blocking: `Laid` is unsatisfiable.** `matched-from` used one image
     for two things: threads' masked image, which has none of the pieces' words (`Sound`, `quiet-piece`, `KeepsSp`,
     `Laid.absent`), and the image that holds them (`TrapLaid.has_word`, `BlockLaid.code`/`fragment`, `RowLaid.lay`,
     the hosted lemmas' `Agrees`). So `absent` contradicts every piece's own words, and `KeepsSp` fails on the
     saves' pre-indexed stores, which move SP. The theorem was vacuous for any layout with a piece. The fix
     (decided): `Matches host full p A`, with `full` the loaded image: its code and image fields are about `full`,
     with a field that every byte of the masked image is `full`'s; the pieces' lemmas run on `full`; `Laid`'s code
     facts are about `full`, and `absent` and `KeepsSp` about the masked image. **Done (844b84fe9)**: `Matches host
     full p A` and the relation's types after it; `masked`/`masked_code` fields (`masked-word` takes threads' word
     to the full image for `fetches`); the row's return word after the piece is ordinary code, so `RowLaid.word` is
     about threads' image; `image-loaded` takes the images' relation as hypotheses, for the link to prove.
     `one-trap-laid` checks that `Laid` and `KeepsSp` hold together for a layout with a trap. The same for a block
     needs the runtime's whole `HasCode`, which is what proving `Laid` of the linked file gives; that proof is the
     real test, and is next after Unmap and the claim.
     **Unmap, decided**: macOS removes whole 16 KiB pages and threads' kernel 4 KiB ones (`whole_pages`), so the two
     remove the same bytes only for a 16 KiB-aligned start and a size that is a multiple of 16 KiB. The host's
     service now asks for exactly that (`Services.antt`). A thread whose unmap fails the test would run into the
     piece's words, which threads' soundness for this host rules out, so **the program is to unmap so: a new
     obligation on the runtime**, with the other premises of threads' soundness for this host. macOS's `pages.rt`
     passes the caller's start and size straight to `munmap`, so today it holds only where the callers ask for whole
     pages. **Decided, after the review of 45e5b672a..25130a5b5**: threads' `grants_pages` may
     give a start that is only 4 KiB-aligned, so even freeing exactly what was mapped can fail the guard, and
     `Sound` covers every such prefix. So macOS's `pages::unmap` rounds inward before the block: the start up to
     16 KiB, the leading gap taken from the size first so nothing overflows, then the rest down, skipping an empty
     interior (`unmap_whole`, 89becdf30). Its proof: `unmap_whole`'s appends by the default tactic, its size bound
     2048, and `pages::unmap`'s proof rewritten (`proofs/Answers/Pages.antt`); `release`, `make_room` and thread's
     `unmap` got larger bounds for it. The full check after 89becdf30 found `runtime`'s theorem failing: its contracts
     are proved by the theorem step, which that commit's message wrongly said they weren't (a planted wrong spec
     passes `contracts`, which doesn't read the proofs, and is refused by `theorem`). Unmapping less refines
     MIR, where touching unmapped memory is undefined. Left to the runtime's threads-level proof: that the kept
     fragments meet the upstream memory and resource contracts. The direct `Host::Unmap` uses in `slots.rt` and
     `thread.rt` go through it too. The join's side: `Same` keeps only the callee's
     frame writable (f5dc21a5c), hosted's `unmap-block` (6f58c9dfc), and `Matches.mapped_apart` (f1d6eb55c), as the
     pages removed must miss the loaded program and the code's range. **Done (b6247e4b0)**: `unmap-follows` and `unmap-from`
     (`lemmas/UnmapBlock.antt`), at the block's rights less threads' range (`agrees-fewer`), with the model's pages
     removed exactly threads' range (`unmapped-exact`) and what is unmapped threads' mapped memory from threads'
     soundness (`entered-unmaps-mapped`). The dispatch's one open case is now the claim of the stack (`claims`).
     **The claim, as planned.** Its piece (`ClaimsStack` up to `Mov Rsi R13`) is three blocks of kind `Ignored`
     (`ThreadSelf`, `StackTop`, `StackSize`, each hosted's `ignored-own-call` with the model's `names_self`,
     `gives_stack_address` and `gives_stack_size`), with x86 moves between (`rdi ← rax`, `r13 ← rax`,
     `r13 -= rax`), the two words that put SP less 32 KiB in `rsp` (X4), and `rsi ← r13`. Hosted: a `claim-call`
     chaining the three with the theory's `sets` for each move, ending with the probe (the region's start, from
     `Starts`) in `rsi` and `r13` and `rsp` 32 KiB below SP: `Gives (claim probe top _ true)`. A shallow stack
     (`deep` false) is `ends_process overflowed`, which the piece never resumes from. The join: threads'
     `grants_stack`, with dyld's bytes as `bytes` and mapped memory then `stack_above probe` alone; `Matches` again
     needs that region readable and writable (`Starts.stack_writable`, `stack_readable_all`), off the system's pages,
     apart from the image (`stack_apart`) and from the room below SP (32 KiB is more than 128 and
     `frame_room_bound`), and `mapped_apart` for it. Threads' mapped memory before the claim is none (`start-matches`),
     so nothing of it is lost.
     **Hosted side done (08b566136)**: `claim-call`, 556 bytes from `pthread_self`'s call to `rsi ← r13`. Two
     findings on the way. The model couldn't decode `mov x4, sp` (`add x4, sp, #0`): its constant add left out
     register 31 as the source, which is SP there, so the macOS start was undefined in the model at that word;
     the decoder now reads SP for it (fb5e89012). And the theory's `HasExecuted` says nothing of SP, which the
     blocks after a move need kept, so the claim's moves and subtract run at the chip level from their words
     (`rdi-rax-runs`, `sub-r13-rax-runs` and the rest), where SP is kept by computation. Next: the join's case,
     with threads' `grants_stack`.
     **The join's case needs the start's facts**, which `Matches` doesn't carry: that the model's pages over
     dyld's region are readable and writable and off the system's (`Starts.stack_writable`, `stack_readable_all`),
     that the piece's `probe` is the process's `stack_top - stack_bytes` and its `top` SP less 32 KiB (so SP is
     still the entry's), and that threads has mapped nothing yet (`grants_stack` makes mapped memory the claimed
     region alone). All hold where the start reaches the claim and nowhere else. So the plan: not a case of the
     steady state's `matched-from`, but a lemma of the start's own run, from `start-matches` through the limit's
     block to the claim, with `Starts` at hand; `claims` in `matched-from` is then discharged by `Laid` saying the
     claim's piece is the start's alone, reached only there (as the image's other words never jump to it).
     **The review of 25130a5b5..9b7a710c6 found that this doesn't discharge `claims`**: `matched-from` quantifies
     over every reachable state and every matching process, and `Matches` doesn't pin `stack_bytes` or
     `thread_self`, so even the start's own first visit doesn't give the facts for an arbitrary such process. To
     do instead: carry a start phase with the process's facts through the limit's block and the ordinary steps,
     then a post-claim invariant that the simulation keeps (or root the steady state's reachability after the
     claim and compose the prefix back), and prove that no path re-enters the claim in that domain, by fall-through,
     indirect jumps or resumptions. The shallow path needs the check and the branch to the overflow, not a return.
     It also found `claim-call` gave no kept registers, which `Resumes.keeps_others` needs (X12 above all, which
     `RecordsSettings` stores): now `claim-keeps` says every register the claim doesn't write is the entry core's.
     **The plan, then (decided)**: threads' soundness already says a claim is entered only without a stack
     (`IsSound.claims_once`: `has_stack ≡ false`), and that pages change only with one (`IsSound.has_stack`:
     `maps` and `unmaps` need `has_stack ≡ true`). And SP never leaves dyld's entry SP but inside a piece
     (`KeepsSp`, and every piece restores it), while `thread_self`, `stack_top` and `stack_bytes` are the
     process's constants. So `Matches` is to carry, always, that SP and those three are the values the host knows
     from `Starts`; and, while threads' machine has no stack, that it has mapped nothing and the model's pages over
     dyld's region are as `Starts` gives them. Each step keeps both: no step before the claim changes pages. Then
     `matched-from`'s claim case is a lemma like the others, from `claims_once` at the entered state, with no
     start phase apart and no re-entry argument: a second claim is ruled out by `has_stack`. **The fields are in (a491e8b1a,
     412cba755)**: `sp_room`, `room_start`, `claim_words`, `unclaimed` and `frame_bound`, kept by every step (Map and
     Unmap by `IsSound.has_stack`), and taken at the start as hypotheses of `start-matches`/`begin-matches`, to be
     given where the host is built from `Starts`. Next: `claim-from`, with threads' `grants_stack` filling the region
     with the model's bytes, and a `ClaimLaid` in `Laid` (the piece's `probe` and `top` the room's ends, its length
     556, its slots). A shallow stack (`deep` false) stays a hypothesis for now. **Done (the claim with a deep
     enough stack)**: `claim-follows` (`lemmas/ClaimBlock.antt`) and `matched-from`'s case, from `claims_once` at the
     entered state, with `ClaimLaid` in `Laid` (which now takes the host's room). `matched-from`'s one hypothesis
     left is the shallow claim, which ends the process with an overflow. The review of 9b7a710c6..2cea73e55 found no new blocker:
     `claims_once` and `unclaimed` cover every matching process at a claim, and no new field is stronger than every
     step keeps. `ClaimLaid` is satisfiable from the linked image with `Starts` and dyld's bindings, not from the
     static file alone.
     **The shallow claim, as planned.** threads ends the process at the claim (`ends_process overflowed`), while the
     model runs on: the claim's 556 bytes (`claim-call`, as deep), then `ClaimsStack`'s check (`lea rcx, [r13 +
     reserve]`, `add rcx, 4112`, `cmp rcx, rsp`, `ja failed`), which is taken when the room is too small, then at
     `failed` `GivesUp`'s jump to `Overflow`, whose code is the breakpoint (`overflow_word`), and the trap. All of it
     is one tree under `block-from` with the ending service, with `EndsAs` at its leaf, as `trap-from` builds it. The
     check and the jumps run by `is-runs` (no SP needed after the claim). `ClaimLaid` for it adds: the check's
     result is the jump's (the host's `deep` false is exactly `r13 + reserve + 4112 > rsp` with the claim's values),
     `failed`'s place holding `GivesUp`, and `Overflow`'s address holding the breakpoint word, a trap of `Laid`. **Done**: hosted's
     `claim-shallow-call` (fe3c203c2), the join's `claim-shallow-follows` (20d9f3716), and `ShallowLaid` in `Laid`, so
     **`matched-from` now has no case taken as a hypothesis**: every piece is its lemma with `Laid`'s facts. What
     remains of step 5: `Laid` (with `ClaimLaid`, `ShallowLaid`) proved of the linked image with `Starts` and dyld's
     bindings; `start-matches`' room facts from `Starts`; `QuietRuns`; ARM memory order. The review of 2cea73e55..e3f52421a found the
     shallow simulation sound, and two duties for the linked witness: the host's `deep` flag is to be equivalent to the
     check (`Laid` asks only that false gives the failing check), and `ShallowLaid.gives_up` is the near jump, which the
     arm64 assembler's not stubbing `GivesUp` gives, to be carried through its contract. **`start-matches`' room facts are now
     derived** from `Starts` (dyld's stack readable and writable, system pages unmapped, the stack apart from what is
     loaded: `LoaderAgrees.off_stack`), given two hypotheses for the host and the link: the host's room is from
     dyld's stack's start to 32 KiB below SP, and the code's range is loaded.
     **`is_explained`, analysed.** `RunsAs.is_explained` asks it of every reachable state, so of every node inside a
     piece's tree, where threads' machine hasn't caught up. `LooksLike` asks the model's asked ledger within threads'
     and threads' refusals within the model's, with the same trace and status. So a node is explained by the tree's
     root's threads state while its snapshot is the root's, and only then. Plan (decided): the trees become
     `QuietRuns`, every step of which keeps the snapshot or reaches a leaf. Inside the blocks, the chip's steps keep it
     (`runs-quiet`), the own calls but Map's, Unmap's and Exit's keep it, the world's kill is a `killed` node; Map's and
     Unmap's own steps change the ledger, so their trees end right after that step, as the rows' do at their request,
     with a phase after it in `Stage`'s levels, and threads' kernel caught up there. Work: a quiet `bridge-keeps`,
     `own-call` and `call-runs` in hosted, giving `QuietRuns`; the blocks' and rows' lemmas on them; Map's and Unmap's
     phases; then `is_explained` from `stage-path` with `done-looks` at the leaves and `quiet-step` within.
     **Tried, and refined**: putting the quiet fact into `ProcRuns.advances` itself (every step keeps the snapshot or is
     the world's kill) touches only 16 places that build a step, and the instructions' steps and the quiet own calls
     meet it (`quiet-run`, an `own-quiet` beside `own-cases`). But the join's row phases take the request's step
     inside a tree (`RowPhases.antt`, the step into `asked`), and the hosted whole-routine lemmas (`foreign-*-call`,
     `write-call`, through `row-callee` and `write-callee`, which the join doesn't use) take the request and the reply
     inside one. So the rule is to be: each step keeps the snapshot, or is the world's kill (the killed process shows
     what its parent did, but killed), or lands where threads' machine has caught up with a `LooksLike` witness of its
     own, a phase's leaf carrying that witness, as `Done` does by `done-looks`. The rows' phase after the request
     (`asked`: threads has gathered and sent) and Map's and Unmap's phase after their own step then each carry such a
     witness, and the whole-routine lemmas go. Reverted for now; to be done with that design.
     **Design, decided (supersedes the above):** a killed process shows `Status.running` with its trace and ledger, so
     a kill keeps the snapshot; but a stuck wait, Map's, Unmap's and Exit's own steps, and the rows' request, reply
     and broken pipe change it, inside hosted's trees. Cutting those trees would restructure most of hosted. Instead
     `ProcRuns E Then` takes an explanation `E`: each step is `Quiet` (the snapshot kept, or the world's kill) or lands
     where `E` holds. Every hosted lemma is generic in `E` (its first implicit) and takes `E` facts as hypotheses for
     its few non-quiet steps; the join gives `E q` as a reachable threads state that `LooksLike` `q`'s snapshot. Then
     `is_explained` follows by induction over the trees from `done-looks`.
     **Done (the trees):** `ProcRuns E Then` is in place in hosted and the join. The join's trees are in
     `Witnessed host A` (a state `Reach`ed from the root that `LooksLike` the process's snapshot), from the pieces'
     `ExplainsFrom` (any state reached from threads' entered state that looks like the process), which
     `entered-explains` gives. Exit's, Map's (granted and refused), Unmap's and a stuck wait's own steps, the shallow
     claim's trap, and the rows' and the report's request (`asked-explains`) and reply each give threads' state after
     the same step, with `looks-running` for those that still run. A broken pipe can't happen in the reply phase (the
     process ignores SIGPIPE there).
     **Done (`is_explained`):** `Stage`'s tree nodes carry their witness, and so do the phases' leaves, which are the
     next phases' roots (`phased-from`'s `leaf_seen`; `asked-explains` and the reply's witness for rows).
     `tree-step-w` passes the witness down a step: by the step's `E`, by the snapshot for a quiet one, or through the
     world's kill. Only `is_killed` sets `killed` (`step-killed`), and a killed process shows `running` with its
     trace and ledger, which threads' state still shows (`kill-looks`; a stuck one's deadlocked state hasn't ended
     either). `explained-path` follows a path with `Reached` (killed, explained and ended, or alive in `Stage`), and
     `explained-shown` gives `RunsAs.is_explained` from threads' `FollowsSource.is_explained`. What it takes: the
     dispatch's `FromDone` (from `Laid`), `Stage` at the start (`start-matches`), that the start isn't killed, and
     threads' `FollowsSource` from `A`. `stage-path` and `QuietRuns` are gone.
     **`is_allowed`, analysed.** Threads' `is_allowed` takes one `FairRun`: a threads state at each time, with
     `ProcessSteps` from each to the next (any number, so it may stutter), that `LooksLike` the model's snapshot then,
     and fair. A witness per state isn't enough: consecutive ones must chain. Upstream's Linux join tracks the middle
     state explicitly (`Follows/Stages.antt`: a `Stage` holds a `Summary` whose `process` is the middle state, and
     each step gives `Next` with a `Link` of `ProcessSteps` from the old to the new). Every witness here does extend
     its parent's: the phases' one changing step is reached from the phase's root (blocks from threads' entered state,
     the request from the matched state, the reply from the asking state), and the leaves are reached through it.
     But `ProcRuns`' `E : Process → Type 0` can't say so. **Decided:** hosted's trees take an index of threads'
     state, generic in its type: `ProcRuns {S} (E : S → Process → S → Type 0) (Then : S → Process → Type 0) s p`,
     where a quiet step keeps `s` and a changing one moves to an `s'` with `E s q s'`. The continuations quantify over
     `s`, so a leaf must be built from whatever state reaches it: the join's `S` packs a threads state with what
     builds the phase's leaves from it (its `Catches` from that state). `E s q s'` is `ProcessSteps` from `s`'s state
     to `s'`'s with `LooksLike s'`'s state `(snapshot q)`. A phase's root is its entered state, whose leaf-builder is
     today's `Catches`; each piece's `-follows` lemma adds the builder from the state after its changing step, by
     splitting its threads steps there.
     Then a step from a tracked state gives the next with its `ProcessSteps`, and the run follows by recursion on
     time. Fairness: the trees are inductive, so a run that keeps stepping leaves each phase in finitely many steps,
     where threads advances; a run that stands still waits on a hanging call, is stuck or has ended, which threads'
     `may_stay` or its end allows.
     **Done (the state index):** hosted and the join check. `ProcRuns {Sv} E Then sv p`'s `advances` has a
     `move` (a `Move`: the step's state, kept by a quiet step or moved by `E`) and the subtree at that state;
     `advances-by` builds it from `Moves`. Quiet runs are `ProcRuns Still`, continued by `then-runs-still` at the
     same state. Continuations after an own call get the state and its evidence. Found while doing the join: the
     evidence must name the process the move landed at, or a piece can't rule out the impossible case (a returned
     wait with the stuck state's witness). So the composition lemmas (`call-serves`, `routine-serves` and kin) are
     generic in `M : Sv → Process → Type 0`, the callee's leaves carry `M sv' a`, own calls give `MovedAt E sv a sv'`
     and rows `RowMovedAt`; the quiet Code lemmas keep a `Trail`, which the join's quiet pieces take at `E := Still`.
     The join: `Explains host s q s'` (steps from `s` to `s'`, with `LooksLike s'`), `Stage`'s nodes
     `(w : Witnessed host A q) × ProcRuns (Explains host) Leaf2 w.0 q` with leaves `Catches` from the leaf's own state,
     `tree-step-w` by `moved-on`. Changing pieces take `E := AimedAt T host` (`Explains` with `T q s'` naming the
     piece's state after the step to `q`), mapped to `Explains` by `explain-runs`. Done in the join: the core, every
     block (the quiet ones at `Still`; Exit, Wait, Map, Unmap and the shallow claim by `Aimed`, each leaf built from
     the root's state or the step's, the impossible case refuted by the process: a returned wait runs, a granted map's
     result isn't `-1`; `unmap-block` now gives `f`'s result 0, so a leaf from the removal's state needs only the
     resume), and the rows (`RowPhases`, `RowCases`: the request and reply moves are the join's own, to the asking and
     replied states, each leaf carrying its state; the arrival and the answer are hosted's quiet runs at `Still`, the
     answer's `M` saying its state is the replied one). Each tree node's witness now extends its parent's by the move's
     `ProcessSteps` (`moved-on`), which is what a fair threads run needs. Left: `is_allowed` from it.
     **`is_allowed`, planned.** The dispatch (`matched-from`) is generic in its base state, given `Sound` there, and
     `Sound` holds at every state reached from `A` (`sound-at`). So a run is tracked by a base state `Z`, the threads
     state now, with `Stage host full Z q` tight at `Z` (a `Done` at `Z` itself, or a node whose witness is `Z`):
     `stage-step` with `matched-from` at base `Z` gives the next `Stage` at base `Z`, which `tighten` moves to its own
     witness state `Z'`, with `ProcessSteps` from `Z` to `Z'`. A run that waits keeps `Z`. By recursion on time this is
     the `FairRun`'s states and steps, and `LooksLike` holds at each time. Then fairness: a run that keeps stepping
     leaves each tree in finitely many steps (the trees are inductive), and each piece starts with threads' `enters`
     and each ordinary step is threads' own, both advances of thread 0; a run that stands still from some time is
     waiting where `IsFair` allows (a hanging call, stuck, ended), where threads' task may stay or threads has ended;
     the buffers are drained at every tracked state.
     **Done:** `Track.antt`: `sound-at`, `tighten` (with what the state shows), `tracked-step` (the dispatch run from the
     current state), `Tracking`, `tracking-next` (a step or a wait), `track` and `track-steps` (the run's states and
     threads' steps between them). **Left, fairness**, in three parts. (1) Drained buffers at every tracked state:
     `Explains` and the ending and stuck leaves to carry `buffers 0 ≡ []` (each site's state is a task or ledger update
     of a drained one), and the other tasks absent (`Matches.alone`), so `to_stores` holds at every time. (2) Progress:
     by induction on the tree at a node (the tracked stage at the next time is the subtree that `tree-step-w` picked,
     so the induction follows the run), a run that keeps stepping reaches a `Done` again; from a `Done`, the dispatch's
     first threads step is an advance of thread 0 (`enters`, or the ordinary step's own). (3) Waiting: a run that stands
     still from some time waits where `IsFair` allows, and threads' task there may stay (`may_stay`: the asking call
     that may hang, the deadlocked sleep) or threads has ended.
     **Fairness, decided in detail.** (a) `Solo Z`: thread 0's buffer is empty, and every other task is absent with
     an empty buffer. Matches gains the other buffers (`alone` has the tasks; about 12 sites build a Matches, most by
     computation from the last one's, the ordinary step through `settled.buffers`, `resumed-matches` from the
     state's buffers), and every `Explains` target and tree witness carries `Solo`. Then `to_stores` and
     `to_threads` for the other threads hold at the same time (`is_stuck absent`, `length [] = 0`), or the run has
     ended. (b) A waiting shape: where the model's process calls (the asked process), threads' task 0 asks for the
     same request, so `may_stay` is the model's `MayWait`; where it is stuck, threads' task is the deadlocked sleep;
     carried by `Explains` at the rows' request and Wait's stuck step, and by `Done`'s `StuckAs` and `EndsAs`.
     (c) The dispatch states that its first threads steps from a matched state contain an advance of thread 0
     (`enters` for every piece, the ordinary step's own), mostly by computation in each `-from` lemma. (d) Progress:
     by induction on a node's tree along the run, a run that keeps stepping reaches a `Done` again. With (c), thread 0
     advances infinitely often unless the run waits for good, where (b) and `IsFair` give `may_stay`.
     **Done:** (a), as `Solo` (Matches' `others_stored`; `Witnessed`, `Explains`, `EndsAs`, `StuckAs` and `Tracking`
     carry it), with `solo-stores` and `solo-others` giving `to_stores` and the other threads' `to_threads` at every
     time. **Left: thread 0's `to_threads`.** For (d) the tracked run must follow the tree: `track (suc t)`'s stage is
     the subtree that the step picked, but nothing states it, and the induction is on the tree at time `t`. So
     `tracking-next` is to return a descent fact with the next tracking, an inductive relation between the two
     stages: from a `Done` (the dispatch's step, whose labels hold an advance of thread 0, (c)), down a node to the
     subtree `next q step`, or from a node's leaf to the next phase's tree (one level lower: `Leaf2` to `Leaf1` to
     `Catches`). The progress lemma is then by induction on the level and the tree, generalised over the time,
     taking that relation as given at each step; a wait at the time instead gives (b) by `IsFair`.
     Found for (c): a row's first model step is a chip step and threads' `enters` comes only with the request move, so
     the advance isn't at the first step from a `Done` there. **Decided:** rows' root witness is threads' entered
     state, as the blocks' is (`request-phase-steps` split after `enters`; the request move then goes from the entered
     state to the asking state), so every piece's first step from a `Done` has the advance in its witness's reach, and
     `stage-labels` with `tighten-labels` read it off the next tracking. The ordinary step's and the traps' `Done`
     carry theirs in the `Done`'s own steps.
     **Done (c):** rows rooted at the entered state (`row-enters`); `FromDone`, `FromBound` and every `-from` lemma give
     `Advanced` (the stage with `Advanced0 (stage-labels st)`); `moved-on` keeps labels and `tree-step-w` carries the
     advance. Next: `tracked-step` to return the advance of its reach when it steps from a `Done` (tighten's reach is
     the stage's), then (b) the waiting shape and (d) progress. **Done:** `tracked-step` and `tracking-next` give
     `IsStep moving → IsDone now.stage → Advanced0 reach.0`. **(d), how:** an accessibility predicate on `ProcRuns`
     trees (each is accessible under "is `next q step` of", by structural induction), extended to the levels
     (`Leaf2` trees, then `Leaf1`, then `Catches`, lexicographically), and `tracked-step` on a node returning that the
     next stage is a subtree of this one, a lower level's tree at its leaf, or came through a `Done` (whose dispatch
     step advances thread 0: claim the advance there too). Well-founded induction along the run then gives, from any
     time, a later time that steps from a `Done` (an advance), or waits (then (b)), or has ended.
     **Done, all of fairness and `is_allowed` (Track.antt):** (b) `WaitShape` rides in every witness (`asked-shape`
     at the request, `calls-not` elsewhere) and in `Tracking`; `waits-fair` gives `to_threads` for thread 0 where the
     model may wait (a hanging call by `WaitShape`, stuck and ended by `LooksLike`'s status, undefined by
     `stage-defined`). (d) Instead of an accessibility predicate, a Brouwer-style `Rank` (`up p (λ q step. …)`):
     `stage-rank` ranks a stage by its tree, a tree arrived at a lower tree as that tree, a `Done` or caught leaf at
     the base; `stage-step` and `tracked-step` say each step advances thread 0 or lands at an immediate subtree's
     rank (`Lt`), and `progress` is structural induction on the rank. `fair-run` is threads' `FairRun`, and
     `allowed` is `RunsAs.is_allowed`, given `FollowsSource` from the first tracking's state. **Left for
     `is_allowed`:** the first `Tracking` at threads' initial state, from the start (with task 3d), and the
     hypotheses that every lemma here shares (`Sound`, `KeepsSp`, `Laid` and the start's bindings and limits).
     **Done, `runs-as`:** `RunsAs` whole, from `Matches` at the start (`start-matches` gives it; `start-tracking` is
     the first tracking, at threads' matching state), `FollowsSource` there, and those shared hypotheses. **Decided:**
     it is of a source with instances (`join/specs/Internal.antt`'s `RunsAs`, the model's word for word), because
     threads' theorem follows that one, as on Linux, where `Internal/Executable.antt` is the backend's statement and
     the passes' theorem (`passes/quick-specialize/executable`) takes it to the source as written. macOS needs the
     same step at the top, with `IsCompiledFrom`.
     **Done, `started-runs-as` (`lemmas/Whole.antt`):** the join whole. From threads' `IsStart` at `A`, `IsLinked` at
     each place and `IsSafe` (threads' `threads_are_correct` gives `FollowsSource`), the model's `Starts`, and
     `begin-matches`' facts, to `RunsAs`; `Sound` is `FollowsSource.is_sound`. **What is left is exactly its hypotheses:** `IsStart`'s `prepares` (the
     start code, 3d) and its other fields of threads' first state; `IsLinked` (the code generator's theorem, at
     macOS's layouts); `KeepsSp` and `Laid` (code generator and linker); `ImageLoaded` and the code's
     range (linker and loader); and the first state's memory, maps, ledger and room. Then the passes' theorem to the
     source as written, and `IsCompiledFrom`.
     **Next, decided: one foundation for `Laid` and `IsStart.prepares`.** Both read where the runtime's code is in
     the linked image, word for word: `Laid` its pieces' words (each `macos::call` block, each row's `ForeignCode`,
     the claim, the traps), and `prepares` the start's routines run over threads' machine (`AsksForLimit`,
     `PicksSize`, `ClaimsStack`, the settings, up to `sets_up`). Linux has this as `runtime_theory`'s `IsBuilt` with
     `HasRoutines` (each routine's fragment at its symbol's linked address), proved of the link's output from the
     code generator's theorem. macOS gets its own record of the same shape over `Macos.antt`'s fragments, proved the
     same way; then `pieces` is defined from it (each block and row where its routine is), `Laid` is read off it, and
     `prepares` is the start's run with it, as `runtime_theory`'s `Prepare.antt` is on Linux.
     **Done:** `runtime-fragment` (`lemmas/Built.antt`): a routine that the runtime's object `Provides`, at its
     symbol's address in `arm64_linking`'s `Mapped` image. **`pieces` from it, decided:** a fragment is a predicate,
     but its witness is data: each `▹` holds its midpoint and `WithLabel` its label's offset. So a lemma for each
     routine reads, from its `HasFragment`, each `CallsHost h` in it (22 in `Routines.antt`, `Launch.antt` and
     `Macos.antt`) as `(start, to, CallsHost h at start to)`; the rows' routines are `ForeignCode` whole; the claim
     and the traps likewise. `pieces` is then a finite list of `(pc, piece)` from those witnesses, `pieces.at`
     its lookup, and the masked image the full one without the listed pieces' words, so `Laid.absent` holds by
     construction and each `-Laid` record's placed fragment is the witness's. Left as obligations of the layout:
     no two listed pieces overlap; the word after a row's piece is no piece's; and the slots' words and bindings
     (`ImageHolds`, `binds`), which are dyld's.
     **Done (`lemmas/Built.antt`):** the `-blocks` lemmas for the 21 fragments that hold a block (generated by
     `tests/blocks.py`), `runtime-blocks` and `report-blocks` (each block with its routine's placement),
     `row-routines` (each called row's `ForeignCode` at its symbol), `start-claim` (the claim, its `failed` label
     and the `GivesUp` after it), `panic-laid` and `overflow-laid` (`TrapLaid`), `block-aligned`, `block-low`, and
     `block-laid` (`BlockLaid`, given `SlotBound` for its slot and `__error`'s: dyld's word and binding). And the
     generic end: `pieces_of`, `masked_of` and `laid-of`, which gives `Laid` from `EachLaid` (each listed piece's
     `PieceLaid`), with `absent` by construction. **Next:** the runtime's list (blocks, rows, claim, traps), each
     entry's `PieceLaid` (`RowLaid` and `ClaimLaid`/`ShallowLaid` still to build), then `EachLaid` given that no two
     entries share a start and no piece starts right after a row.
     **Done: `runtime-laid`** gives `Laid` for `runtime_pieces` (every block, called row, the claim and the traps of
     the linked runtime) with threads' image the full one without their bytes. On the way: `table-fits` and
     `slot-loads` (the table's agreement by symbol and each row's slot load, by computation over the 92 rows),
     `row-laid`, `claim-laid`, `shallow-laid` (the claim deep exactly where its check passes), `reads-error-ends`.
     **Its hypotheses are the obligations left of `Laid`:** HasCode of the full image over `arm64_linking`'s linked
     one (the linker); `SlotBound` for each host's slot, `__error`'s and each row's (dyld's binding); the room's top
     (`Starts`); the claim's `GivesUp` near, and its label's and the overflow's heights (the assembler); no piece
     covering or starting at the word after a row's piece (the layout: routines are apart, `Mapped.are_apart`).
     **The full image, decided:** `arm64_linking`'s `image_of` (whose `image_has_code` is the `HasCode` asked) holds
     only constant bytes, and the table's slots aren't: dyld fills them, then makes them read-only. So the full image
     is `image_of` with dyld's table words added; `HasCode` carries over (the table is outside the code), and each
     `SlotBound` is then the loader's binding of that slot.
     **`SlotBound`'s source, planned:** `Starts.binds` (`BindsAll`) gives, for each bind of the file, the word dyld
     loaded at its slot and that `bound` names `callee_named` of its name. The file's binds are `made_of`'s, at
     `LocalsEnd + 8 * i` for the `i`th of `imports()`, now proved `Macos.imports`; so each host's, `__error`'s and
     each row's slot is a bind, and its callee is `callee_named` of that import, by computation over the list.
     **Done:** `with_table`, `table-code`, `table-holds` (with `load8-byte`), `bind-at` and `slot-bound` (from
     `Starts.binds` over macho reads' `binds_from`), `row-callees`, `host-callee`, `error-callee`, `rows-below`,
     `host-below` (by computation: no row's symbol is shadowed by one of the runtime's own), `dyld-slots`, and
     **`dyld-runs-as`** (`lemmas/Whole.antt`): `RunsAs` with the runtime's pieces, the full image `dyld_image`
     (`image_of` with dyld's table) and `binds` the process's. `runtime-laid` now asks a row's binding only of the
     table's rows. **Left of `Laid`'s side:** the table apart from the linked code and where the file's is (the
     link's layout), the file's binds being `binds_from … imports` (macho reads' `loads` for the written file), the
     claim's `GivesUp` near (the assembler), and the rows' tails apart (the layout).
     **Done since:** `written-binds` (a file that `Writes` gives has `binds_from` of its imports, by macho reads'
     `writes-loads`), and the CLI's `executable_alone` (`mac.rt`), whose contract is `made_of`'s with
     `Macos.imports` for a program that names no other library (refused with no imports), so the written file's
     binds are the ones `dyld-runs-as` asks. A stage1 build compiles and runs a program with both generators. The
     full check at 39df60454 matched the baseline (172/39/6 known, 729, fixed point, x86 209).
     **Found, open: `KeepsSp` may be false of a real image.** It asks that no decodable word of threads' image writes
     SP, and quantifies over every word, data too. The abstract machine's stack is X4 (`push_word`, `pop_word`), so
     `Mov Rsp` and the code's pushes are not SP writes, and the runtime writes SP only inside pieces. But a
     `LoadAddress` or a far jump leaves its distance as a data word in the code, jumped over (`relative_words`), and a
     negative distance's top byte is `F8`–`FF`, the class of A64's 64-bit loads and stores, some with writeback to
     their base: a large enough program may hold a distance that decodes as a write of SP, which makes the theorem
     vacuous for it. **To do:** ask `KeepsSp` only of words that threads' machine may run (the instructions that
     `Implements` runs, not data), and check which distances the model decodes as SP writes.
     **Sized:** the arm64 chip's `MayRun` lets any decodable next word run, so threads' facts don't keep data out,
     and the model decodes pre- and post-indexed loads and stores with any base, SP included (`indexed`,
     `with_base`). Code is under 128 MiB (the CLI refuses more), so a distance is in `(-2^27, 2^27)`: a positive
     one's top byte is `00`–`07`, which A64 leaves unallocated; a negative one's is `F8`–`FF`, and `F8` (the 64-bit
     load and store class, which writes back to SP with base 31 and mode pre or post) only for a reference more than
     112 MiB back. A first fix, a cap on the code at 112 MiB, is not
     enough: a `LoadAddress` also reaches the constants and the variables, so a distance spans the whole image, which
     near references allow up to `2^31` (`Mapped`'s `reaches`), and positive distances from `0x38000000` are the
     byte, half and word loads and stores, which write back too; a cap on the whole image would refuse programs with
     large statics. **Decided:** keep the CLI's cap, and ask `KeepsSp` only of the words that threads' machine runs,
     which are the instructions' own: the code generator's theorem is to say that every word a run executes is one of
     an instruction's `words_of`, never a distance; `KeepsSp` of those is then a computation over `words_of`.
     **Found on looking:** neither the chip's `MayRun` (any decodable next word) nor threads' `IsSound` (the step is
     allowed: `MayBeAlone`) says the word is an instruction's, so that fact would have to come out of the code
     generator's theorem through threads' (an upstream change). The other way is an encoding whose data words never
     decode: each distance as two half-words, each in the low 16 bits of a word whose top half is zero (`UDF`), joined
     by the loads; it costs a word and an instruction per reference, and changes the encoder's and the linker's proofs.
     Not yet chosen; it is the next soundness item after the layout's.
     **Found, worse, and fixed:** `HasWord` has no alignment, so `KeepsSp` asked it of every 4-byte window, and one
     that straddles two instructions can decode as anything: as stated it was false of almost any real image. It now
     asks only of aligned words, which is all that `ordinary-follows` uses (`IsNext.is_aligned`). Left is the data
     words. A third way to close that, found while looking: making the arm64 chip's `MayRun` ask that the next
     instruction keeps SP (which `IsSound` would then hand the join) breaks hosted, whose blocks' saves write SP on
     the same chip; it would need a stricter chip for threads alone, with `Follows` proved again for it.
     **Decided: that stricter chip.** It states the very fact the join needs, of the words a run executes, and changes
     no code: the generated code never writes SP (its stack is X4), only the pieces' saves do, and those run on the
     lax chip in hosted. Theory builds every `MayRun` through `may_run` (`theory/lemmas/Steps.antt`), so its step
     lemmas take a flag: `arm64_chip` stays the lax one for hosted, and threads' processor gets the strict one, whose
     `MayRun` adds that the next instruction keeps SP (a computable `keeps_sp` on the model's instructions, with a
     lemma that it means `set_registers` keeps SP). Each of theory's ~70 steps in its `Follows` proof gives that of
     its instruction; then `IsSound` hands it to `ordinary-follows`, and `KeepsSp` goes.
     **Done:** `keeps_sp` and `arm64_strict` (`theory/specs/Chip.antt`), `keeps-sp` (it means `set_registers` keeps SP,
     over the whole model; refused if `keeps_sp` is wrong), `loosen`, `loosen-then`, `shows-loosen`/`-tighten`
     (`theory/lemmas/Strict.antt`). Theory's lemmas, `arm64_linking`, `arm64_loading`, `arm64_performs`, the
     optimizer's interface and the join now use the strict chip, whose step module asks `(is_predictable i &&
     keeps_sp i) ≡ true`; every one of theory's steps meets it by computation, so `arm64_follows : Follows
     arm64_strict`. hosted keeps the lax chip for the pieces (its own `runs-word`), loosening theory's runs.
     `ordinary-follows` takes SP's keeping from `Runnable.keeps`, which is `IsSound`'s, and **`KeepsSp` is gone**.
     **Since:** `table-apart` (the table after the layout's end is apart from the code), `first_of` (threads' first
     process, made from the model's) and `first-start` (its `IsStart` but for what is left), `requests-not-run`
     (`IsStart.requests_are_not_run` for the runtime's pieces). **`dyld-runs-as` now takes exactly:**
     1. *The start:* the image's code in memory (`Holds p.bytes (code_bytes …)`), the loader's facts of what is loaded
        and writable, the statics' placement and initial memory, and the start code's run (`Prepares`, 3d).
     2. *The code generator and the source:* `IsLinked` at each place (`arm64_implements`, at macOS's layouts), and
        `IsSafe`.
     3. *The layout:* the table at or after the layout's end, where the file's is and below `2^47`; the file's binds
        (`written-binds` and `executable_alone` give them); the room's top; the claim's `GivesUp` near, with its
        label's and the overflow's heights; no piece covering or starting at the word after a row's piece.
     4. *The loader:* `ImageLoaded`, and the code's range loaded.
     5. *Definitions in disguise:* `binds`, `limits`, `limit`, `loaded`, `loaded_writable` and `room` are each fixed
        by an equation; they are to be defined from `p` and `Starts` when the signature is reordered.
     **Since:** `start-code`, `start-fixed` (from `ImageLoaded`) and `writable-loaded` discharge `IsStart`'s code and
     loading facts, so of the start only the statics' placement and `Prepares` are left.
     **`Prepares`, planned (3d):** the start's fragments (`StartCode`) run on the strict chip over threads' image, as
     `runtime_theory`'s `Prepare.antt` runs Linux's: `Words` and `CopiesStrings`, `RecordsBounds` (ordinary steps,
     `Prepares.runs`, by `arm64_follows.executes` for each `Is` and the chip's runs for raw words, the strings' loops by
     induction on their lengths), `AsksForLimit`'s block as `asks_for_size` (`reads_size`), `PicksSize`, the claim as
     `asks_for_stack` (deep) or `gives_up` (shallow, by `fails_claim`), `RecordsSettings` and `FillsInPointers` and
     the tables' filling, and `IgnoresBrokenPipes`' block as `has_prepared` (`sets_up (range 0 0)`), after which
     `WithStack` hands over to the program's `IsPreparedIn`.
     **Found, blocking `Prepares`:** the start copies the arguments and the environment into memory it maps
     (`CopiesStrings`, with a `CallsMmap`) before it claims its stack, and `Prepares` has no `maps` step: before the
     claim the start may only run instructions, ask sizes, claim, or give up. Nor may threads' machine read dyld's
     strings, which are above SP, neither loaded nor claimed. Linux has neither problem: its kernel lays the strings
     out as MIR's input statics are (`input_statics`: the strings, then the pointers, then six bounds) at the top of
     the stack that the start claims. **Decided: do as Linux.** threads' host counts dyld's area above SP as loaded and
     read-only (nothing writes there: libSystem's frames are below SP, and `LoaderAgrees.off_stack` holds); the start
     counts the inputs, claims its stack, then copies them, in MIR's layout, to the top of the claimed stack, just
     below `SP - 32 KiB`, moves X4 below them, and gives up if they don't fit (an ordinary jump to `GivesUp`, which
     `Prepares.gives_up` allows). The claim's piece is unchanged; `CallsMmap` goes from the start.
     **Done:** the runtime does so (78b052713: `copy_inputs` after the claim, the environment's list kept in x14, the
     lists' nulls stored), tested on programs; and threads' host counts dyld's area above SP as loaded
     (`loaded_with`, `inputs-facts`, `loader-agrees`; ac2e42289).
     **`Prepares`, step by step (planned):**
     1. The two raw words (`sub x3, x1, #8`; `mov x14, x2`): `prepares_more` twice on the strict chip, their words in
        threads' image.
     2. `AsksForLimit`'s moves by the small machine (`AbstractBridge.before_run`, with `before_step` =
        `prepares_more`), then its block: `asks_for_size` (`reads_size stack_limit rsi`), resuming as the block's
        `ResumesAt` gives, with the answer's bytes in the settings.
     3. `PicksSize` by the small machine.
     4. The claim: `asks_for_stack` where its check passes (the refusal is never resumed: `Resumes` holds only of the
        grant), `gives_up` where it fails; then the check after it, by the small machine.
     5. `CopiesInputs`: the small machine, with each `PassesList` by induction on its list and each string's bytes,
        reading the area that threads now counts loaded, and writing the claimed stack's top; or the jump to `failed`.
     6. `RecordsBounds`, `RecordsSettings`, `FillsInPointers` (its list, empty where dyld fixes the pointers), the
        moves, and `Fills`: the table runtime's calls, by `prepares_within` and `HasTableRuntime`, as on Linux.
     7. `IgnoresBrokenPipes`' block: `has_prepared` (`sets_up (range 0 0)`), then `WithStack` and `IsPreparedIn`: a place
        whose pages are the claimed stack, the statics (the inputs where step 5 put them), and `IsPrepared`.
     **So far** (`join/lemmas/Prepare.antt`, `StartRuns.antt`, `InputRuns.antt`): `runs_safely` (the small machine to
     `Prepares`); the pieces' steps (`asks_limit`, `claims_deep`, `claims_shallow`, `ignores_pipes`); `copies_inputs`
     (step 5 whole: both lists counted, the fit checked, both copied, `HasCopied`); `records_bounds`,
     `records_settings`, `runs_start` (pointers, then the moves) and `gets_ready` (to signal's block). Left: the raw
     words, `AsksForLimit`'s moves, `PicksSize`, the claim's check, `GivesUp` to the overflow's trap, and the
     composition, with `CanFinish`'s `fills` and `is_prepared` taken as Linux's `Prepare` takes them.
     Obligations that these lemmas name: each start block is the piece that `find_piece` finds there; the environment's
     list is nonzero (dyld passes `envp`); the walk's reads (dyld's area) are apart from its writes (the claimed stack).
     **Found while composing, blocking: the small machine can't run on threads' masked image.** Its `Site` needs
     `HasCode image linked`, every byte of the linked text in the image, and the masked image lacks the pieces' bytes.
     Running it on the full image instead would need, for every instruction the start runs, that it lies outside the
     pieces: a positional fact about the whole layout. **Decided:** threads' image is the full one. The mask was there
     so that threads can't run at a piece (`Laid.absent`, used by `quiet-piece`); the strict chip already can't, as
     every piece's first word is a store that moves SP (a block's save, a row's ENTER, the claim's first block) or is
     no instruction (the traps' words, `overflow-unknown`). So `Laid.absent` becomes `Laid.refuses`: at a piece, any
     word that decodes doesn't keep SP; `quiet-piece` refutes `Runnable.keeps` with it.
     **Done** (`Laid.refuses`, then `masked_of full _ = full`; `requests-not-run` refutes `keeps_sp` with it).
     **Next, how the composition knows a block's piece.** A run of the small machine hands its continuation the address
     where it stopped as a variable, so the continuation can't tell that it is the start's own Limit block, where
     `pieces` has the piece. So the fragments the runs are about pin each block's address: `Pinned a F` is `F` from `a`,
     the address that the start's witness puts the block at; the start's witness gives the pinned one by `refl`, and the
     hypothesis that the piece is there names that address. The failed label's and the overflow's addresses are the
     placement's, so need no pin; `Fills` is a hypothesis that takes the witness, as in Linux's `CanFinish.fills`.
     **Done (2026-12-31):** `join/lemmas/StartPrepares.antt` proves the start's `Prepares` from dyld's state (`begins`),
     by stages: G the two words and the moves (`begins`), F the limit's block, the size and the claim (`at_limit`),
     E the claim's grant (`at_claim`), C the check, the copy, the bounds, the settings and the pointers (`stage_c`),
     D that run as `Prepares` (`after_check`), and the table runtime and signal's block (`after_entered`,
     `at_signal`). `pin-start` gives `begins`' code from the start's witness. What `begins` takes, to discharge:
     - from the layout: the start's blocks and claim are the pieces at their pinned addresses, and the overflow's
       trap; the failed label's near jump (`runtime-laid`'s hypothesis already);
     - from dyld (`Starts`): the lists in memory (`ListAt` of argv and envp, envp nonzero), the claim's room;
     - from the link: the bounds and settings writable, the linker's pointer list (`HasEntries`), the settings low;
     - the read set R (dyld's inputs, the pointer list) and write set W (the claimed stack, the bounds, the settings,
       the pointers' places) apart from each other, from the granted pages and from the image;
     - as Linux's `Prepare` takes them: `fills` (the table runtime's run), `final` (what MIR begins with, threads'
       `IsPreparedIn`) and `Entered` of the memory in closed form, for any answer of getrlimit and any size.
     Next: a wrapper that instantiates the modules from `pin-start`, then `dyld-runs-as` taking these in place of its
     `Prepares` hypothesis, discharging those that `Starts`, `LoaderAgrees` and `runtime-laid` already give.
     **Discharging, so far:** `start-image` (the image's three facts, from `ImageLoaded`), `off-granted` (the granted
     pages within the room), `start_reads`/`start_writes` with `reads-loaded`, `reads-off-pages` and `writes-apart`
     (R and W apart, from four premises that `Starts` and the loader give), `segments-apart`.
     **Found: the model doesn't say enough of dyld's inputs.** `Launch.arguments` says in a comment that its strings
     have no zero inside, but nothing states it, and the copy's loop needs it (a string's end is its first zero). And
     `Starts` says the lists and strings are readable, but not where: the start may read only what threads' host
     counts loaded, dyld's area above SP. Both hold of macOS (C strings; dyld puts `argv`, `envp` and their strings on
     the first stack above SP). **Decided:** `Starts` states both, as facts of dyld's, and `../tests/start/check.py`
     checks the second; then a lemma from `HoldsStrings` to `ListAt`.
     **Done:** `Starts.c_strings`, `inputs_above`, `inputs_fit` (the inputs take no more room than SP to the stack's
     end: else aliased strings would leave their total unbounded) and `stack_low` (the stack ends below 2^47, which
     a user address must); the test checks the last three (281 checks pass). `list-of` and `string-of` take
     `HoldsStrings` to `ListAt`; `items-size` gives the walk's counts as the model's.
     **Next: the pieces at the start's addresses.** `find_piece` returns a list's first entry at an address, so
     the start's blocks and claim are found where `pin-start` puts them if any two entries at one address are the same
     piece. Their contents should settle it: a block's first word is the save, a row's ENTER, a trap's no instruction,
     and the claim starts with a ThreadSelf block, while two blocks at one address have the same slot word, so the same
     host. That needs each entry's layout, not only each found one's (`EachLaid` has the found ones).
     **Done:** `find-past` (an entry is found if every entry before it at its address is the same piece, `SameAt`),
     `same-at`, `same-at-claim`; `slot-host`/`slot-injective` (a slot names its host), `calls-save-word` and
     `calls-slot-word` (a block's first word and its slot's word, 104 bytes in), and the agreements: `agree-block`
     (at a block of a host the claim doesn't call first), `agree-trap` (at the overflow's trap), `agree-claim` (at the
     claim, for entries that aren't claims or ThreadSelf blocks, `NotLikeClaim`). Next: `runtime-laid`'s `AllLaid`
     exposed and split over the list's parts, that no listed block is ThreadSelf (by computing the generated lists),
     and then the four pieces found at `pin-start`'s addresses.
     The dispatch's design (decided): a record `Laid host pieces`, the linker's obligation as `IsLinkedAt` is on
     Linux, with for each place where `pieces.at` names a piece the facts that its `-from` lemma still takes, but
     those of the process. They have two sources. The link's layout: where the runtime's code is (`HasCode`,
     `CallsHost`, `ForeignLayout` from `ForeignCode`, the words' bounds, that no piece starts after one, LEAVE's
     load there), from the runtime's spec and `link`. dyld's binding: each slot's word in the abstract image
     (`ImageHolds`, which holds dyld's addresses) and what `p.bound` binds it to, from the loader
     (`arm64_macho_reads`' `loads`) carried by `Matches` (`p.bound` doesn't change). The dispatch is then one lemma
     from `Sound`, `KeepsSp` and `Laid` to `FromDone`, and `Laid` is proved of the linked file as the macOS
     `HasProgram`.
   - The claim: it runs in the start, so it is a step of `Prepares` (`asks_for_stack`), which `IsStart.prepares`
     asks of threads' machine from the first state; and a step of the simulation, where `grants_stack` makes threads'
     mapped memory the claimed stack alone, with dyld's bytes there. Its hosted side is three `ignored-own-call`s for
     the pthread functions and the words between.
3b. Beside `Matches`, a second invariant that every step keeps: `ignores_broken_pipes` with `is_set_up`, the private
   code and slots, the bindings, SP and the frames apart from the program's memory, and each live map's extent. It
   rides in `Catches`' successful branch, or each piece's continuation is strengthened to keep it: `Signal`'s sets both
   flags, but `Matches` alone doesn't pass that on. Found by the same review: `Starts` left `pthread_self`'s handle and
   the launch's stack limits unbounded, which made the claim undefined and the limits' words differ from the
   theorem's numbers; `self_word` and `limits_words` bound them, and `check.py` tests both. `EndsAs` now excludes a
   kill, which shows as running. `IsSound` is taken at each
   reachable kernel phase, with the run's prefix kept alongside.
4. The start: `IsStart`, with `Prepares` through `claim_stack`, `getrlimit` and `signal`.
5. `RunsAs` from `FollowsSource`: reachable states, fair runs, `Defined`.

## The start's stack (3d), as planned

threads' `Prepares` (`threads/src/Start.antt`) lets the start code claim its stack only by `claims_stack`, from the
host's `stack_room`, from the top down, as Linux's runtime claims the stack that the kernel gave. It has no `maps`.
The macOS runtime maps a new region for the stack instead (`claim_stack`, `pages::map_stack`). To let `Prepares` map
one, threads would have to change in its booting proofs, and the main stack would count in the ledger of memory asked
for, which is what the theorem's bounds are about. So the macOS start takes the program's stack from dyld's, as Linux's
does from its kernel's:

- **What macOS does, measured on this Mac** (`port-macos/build/logs/stack/probe2.py`, at LC_MAIN's entry):
  dyld's stack is one region, readable and writable, of exactly the soft `RLIMIT_STACK` (8176, 1024 and 65520 KiB
  were tried; `unlimited` is the hard limit). It ends a little above SP: 2,416 bytes with few arguments, 607,808 with
  600 KB of them. `pthread_get_stackaddr_np(pthread_self())` is that end, and `pthread_get_stacksize_np` that size, in
  every case. Below the region nothing is mapped.
- **The model**: `Starts` names the region, and two own functions give its end and its size. `check.py` tests both.
- **The runtime** (`claim_stack`, done): the start asks libSystem for the thread, the end and the size, puts the
  region's start in `r13` and `rsi`, and `rsp` at `SYSTEM_ROOM`, 32 KiB, below the live SP. The arguments, the
  environment and dyld's frames are above SP, and the routines' rooms and libSystem's frames, at most
  `frame_room_bound` and 224 bytes, are in the 32 KiB. Then the room check as before. No `mmap`, so the start is
  shorter too.
- **The join**: that piece is the `claims_stack` service. Its probe is the region's start, which the host knows from
  `Starts`. `stack_room` runs from there to 32 KiB below the entry's SP. `Machine.stack_above` starts at the page
  after the probe's, so the claimed stack is from there, and the room check has to count that page too. `Resumes`
  for the claim holds only of the grant, `negsuc 21`, as macOS has mapped the whole region before the process
  starts; so `asks_for_stack`'s refusal, `negsuc 13`, is never resumed.
- **The model** (done): `Starts` names the region (`dyld_stack`, `stack_writable`, `stack_readable_all`,
  `stack_apart` from the image), and `pthread_self`, `pthread_get_stackaddr_np` and `pthread_get_stacksize_np` are
  own functions. `check.py` tests all of it at the entry. Also found: the model let a wait with a time limit get
  `stuck` forever, though it returns by its time on macOS; now only the untimed wait may.

## Threads

`../refinement/threads` proves the program from its functions on a machine with store buffers, which is x86's
order. arm64's is weaker. So the first theorem is for programs with one thread: the model has one, and a
program that spawns isn't covered. Threads need either a proof that the code that the compiler writes keeps
x86's order where it matters, or a theorem for arm64's own order. That is step 5, and it needs a choice that
costs speed or proof; it comes with a comparison of the two.

Thread locals (checked 2026-12-28, after punnerud's port found the case): threads' `Loaded` asks that their size and
alignment are multiples of 4 KiB, which fit macOS's 16 KiB pages. What macOS can't keep is an alignment above 16 KiB:
dyld slides the image by whole pages, and the main thread uses the executable's own copy. `mac.rt` refuses an ELF
whose loads ask for more than a page's alignment, so a `HasProgram` for macOS is to get `locals_fit` from that
refusal; it is to be stated there, not assumed. Spawned threads' locals come with threads.

Other premises from that port's list, to check when their piece comes: a stack limit below 128 KiB (`Starts` asks
64 KiB below SP at the start, which a low `ulimit -s` may not give), statics whose tables the start builds (`dyn`
pointers), `munmap` of 0 bytes (for Unmap), and that the arguments' and environment's strings lie one after another.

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

## Found on the way

- **A panic's report looked like a `write`.** The runtime sent a panic's message through the same function of
  libSystem as a program's own `write`, so a process couldn't show a `report` as MIR's trace does. It now sends it
  with `write$NOCANCEL`, which is `write` without the point where a thread may be cancelled, which Apple's headers
  name with `__DARWIN_NOCANCEL`, and which no program calls. It writes every byte, zeros too. The model shows it as
  MIR's `report`. `fwrite` to `stderr` would have had to read libSystem's memory, and `dprintf` stops at a zero.
- **Only a result's size is checked against Apple's headers.** `logic/macos/calls/tests/headers.py` checks that
  a result has 8 bytes if its row says `wide`, and 4 otherwise. That a `uid_t` is unsigned isn't checked.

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
`mac/macho.rt`, and both are `unproved` in the CLI's crate. What they have to show: for an ELF laid out as the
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

Next, 3: a crate that only arm64 builds, beside `arm64_loading`, since it reads the file with `Arm64Process`,
which x86 doesn't have. Its lemma reads `file_of` as `executable_of` does: a number at the start of
`little_endian`'s bytes, a read past a list that is before it, each command, the chain and the imports' names. It
needs of `write` what it checks and doesn't yet promise: the headers fit their page, there are at most 2048 imports,
and there is no other library.

## Threads

`../refinement/threads` proves the program from its functions on a machine with store buffers, which is x86's
order. arm64's is weaker. So the first theorem is for programs with one thread: the model has one, and a
program that spawns isn't covered. Threads need either a proof that the code that the compiler writes keeps
x86's order where it matters, or a theorem for arm64's own order. That is step 5, and it needs a choice that
costs speed or proof; it comes with a comparison of the two.

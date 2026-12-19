// Runs one A64 instruction from a given state on this processor, and prints the state after it.
// Input lines: WORD NZCV X0..X29 (hex), where a register given as `D+n` points n bytes into the data.
#include <libkern/OSCacheControl.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
struct state { uint64_t x[31], nzcv; } st;
uint8_t data[256] __attribute__((aligned(64)));
extern void enter(struct state *, void *target);
extern char leave[];
__asm__(".globl _enter\n.globl _leave\n.p2align 2\n_enter:\n"
  "stp x29,x30,[sp,#-16]!\nstp x27,x28,[sp,#-16]!\nstp x25,x26,[sp,#-16]!\nstp x23,x24,[sp,#-16]!\nstp x21,x22,[sp,#-16]!\nstp x19,x20,[sp,#-16]!\n"
  "str x0,[sp,#-16]!\nmov x30,x1\nldr x1,[x0,#248]\nmsr nzcv,x1\n"
  "ldp x2,x3,[x0,#16]\nldp x4,x5,[x0,#32]\nldp x6,x7,[x0,#48]\nldp x8,x9,[x0,#64]\nldp x10,x11,[x0,#80]\nldp x12,x13,[x0,#96]\nldp x14,x15,[x0,#112]\nldp x16,x17,[x0,#128]\n"
  "ldr x19,[x0,#152]\nldp x20,x21,[x0,#160]\nldp x22,x23,[x0,#176]\nldp x24,x25,[x0,#192]\nldp x26,x27,[x0,#208]\nldp x28,x29,[x0,#224]\nldp x0,x1,[x0]\nbr x30\n"
  "_leave:\nstp x0,x1,[sp,#-16]!\nldr x0,[sp,#16]\nstp x2,x3,[x0,#16]\nstp x4,x5,[x0,#32]\nstp x6,x7,[x0,#48]\nstp x8,x9,[x0,#64]\nstp x10,x11,[x0,#80]\nstp x12,x13,[x0,#96]\nstp x14,x15,[x0,#112]\nstp x16,x17,[x0,#128]\n"
  "str x19,[x0,#152]\nstp x20,x21,[x0,#160]\nstp x22,x23,[x0,#176]\nstp x24,x25,[x0,#192]\nstp x26,x27,[x0,#208]\nstp x28,x29,[x0,#224]\nstr x30,[x0,#240]\nmrs x1,nzcv\nstr x1,[x0,#248]\n"
  "ldp x2,x3,[sp],#16\nstp x2,x3,[x0]\nadd sp,sp,#16\n"
  "ldp x19,x20,[sp],#16\nldp x21,x22,[sp],#16\nldp x23,x24,[sp],#16\nldp x25,x26,[sp],#16\nldp x27,x28,[sp],#16\nldp x29,x30,[sp],#16\nret\n");
enum { SLOTS = 512, AT = 256 };
int main(void) {
  uint32_t *code = mmap((void *)0x300000000, 16384, PROT_READ | PROT_WRITE | PROT_EXEC, MAP_PRIVATE | MAP_ANON | MAP_JIT, -1, 0);
  if (code == MAP_FAILED) { perror("mmap"); return 1; }
  char line[4096];
  while (fgets(line, sizeof line, stdin)) {
    char *t = strtok(line, " \n"); uint32_t word = strtoul(t, 0, 16);
    st.nzcv = strtoull(strtok(0, " \n"), 0, 16) << 28;
    for (int i = 0; i < 30; i++) {
      t = strtok(0, " \n");
      st.x[i] = t[0] == 'D' ? (uint64_t)data + atoi(t + 2) : t[0] == 'C' ? (uint64_t)(code + atoi(t + 2)) : strtoull(t, 0, 16);
    }
    st.x[18] = 0;
    for (int i = 0; i < 256; i++) data[i] = i * 37 + 11;
    uint64_t before[31]; memcpy(before, st.x, sizeof before);
    pthread_jit_write_protect_np(0);
    for (int i = 0; i < SLOTS; i++) code[i] = 0xD503201F; // NOP
    // Every other slot calls `leave` by way of a literal at the end, which keeps all registers but X30.
    for (int i = 0; i < SLOTS; i++) code[i] = 0x94000000 | (SLOTS + 4 - i); // BL
    code[SLOTS + 4] = 0x94000000 | 0; // replaced below
    code[AT] = word;
    // At SLOTS+4, with X30 the return address: go to `leave` through X18, which no test uses.
    code[SLOTS + 4] = 0x58000052; code[SLOTS + 5] = 0xD61F0240; // LDR X18, +8; BR X18
    *(uint64_t *)(code + SLOTS + 6) = (uint64_t)leave;
    pthread_jit_write_protect_np(1);
    sys_icache_invalidate(code, 16384);
    uint32_t literals[SLOTS]; memcpy(literals, code, sizeof literals);
    enter(&st, code + AT);
    printf("%x %llx %llx %llx", word, (uint64_t)(code + AT), (uint64_t)data, st.x[30] - 4);
    printf(" %llx", st.nzcv >> 28);
    for (int i = 0; i < 30; i++) printf(" %llx", before[i]);
    for (int i = 0; i < 30; i++) printf(" %llx", i == 18 ? 0 : st.x[i]);
    printf(" ");
    for (int i = 0; i < 256; i++) printf("%02x", data[i]);
    printf("\n");
  }
}

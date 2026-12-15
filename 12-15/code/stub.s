.section .text
.globl _start
_start:
    mov $meta_segments, %rbx
    mov meta_num_segments, %r12

    # payload開始位置 = meta_segments + num_segments*32 + entry_point(8)
    mov %r12, %r13
    shl $5, %r13          # r13 = num_segments * 32
    add $meta_segments, %r13
    add $8, %r13          # r13 = payloadの先頭アドレス

.loop:
    test %r12, %r12
    jz .done

    mov (%rbx), %rdi    # target_vaddr
    mov 16(%rbx), %r8   # memsz
    
    mov %rdi, %r15
    and $-0x1000, %r15  # ページ境界に切り下げる

    mov %rdi, %rsi
    add %r8, %rsi
    sub %r15, %rsi

    # mmap(target_vaddr, memsz, PROT_READ|PROT_WRITE, MAP_FIXED|MAP_PRIVATE|MAP_ANONYMOUS, -1, 0)
    mov $9, %rax
    mov %r15, %rdi 
    mov $3, %rdx
    mov $0x32, %r10
    mov $-1, %r8
    xor %r9, %r9
    syscall

    mov 8(%rbx), %rcx
    mov (%rbx), %r14

.decode:
    test %rcx, %rcx
    jz .decode_done
    movb (%r13), %al
    xor meta_key, %al
    movb %al, (%r14)
    inc %r13
    inc %r14
    dec %rcx

    jmp .decode

.decode_done:
    # mprotect(target_vaddr, memsz, PROT_READ|PROT_EXEC)
    mov $0x0a, %rax
    mov %r15, %rdi
    mov 16(%rbx), %rsi
    mov 24(%rbx), %rdx
    syscall

    add $32, %rbx
    dec %r12
    jmp .loop


.done:
    mov (%rbx), %rax    # rbx = entry_point
    jmp *%rax


.section .data
msg:
    .ascii "Hello, World!\n"
msg_len = . - msg

.section .text
.globl _start
_start:
    mov $1, %rax        # sys_write
    mov $1, %rdi        # fd = stdout
    mov $msg, %rsi
    mov $msg_len, %rdx
    syscall

    mov $60, %rax        # sys_exit
    xor %rdi, %rdi
    syscall
    

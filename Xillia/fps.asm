bits 64
default rel
org 0x18082bee0
; TO11Script.GetFPS(SCRIPT_ARG arg), rewritten in place: 60 for gadget (effect) scripts, host 7
    cmp dword [rcx+0x10], 7
    jne .orig
    mov eax, 60
    ret
.orig:
    sub rsp, 0x28
    cmp byte [rel $$ + (0x1837cff6f - 0x18082bee0)], 0
    jnz .init
    lea rcx, [rel $$ + (0x1835d8318 - 0x18082bee0)]
    call 0x180456960
    mov byte [rel $$ + (0x1837cff6f - 0x18082bee0)], 1
.init:
    mov rcx, [rel $$ + (0x1835d8318 - 0x18082bee0)]
    cmp dword [rcx+0xe0], 0
    jnz .cctor
    call 0x18042f450
.cctor:
    xor edx, edx
    xor ecx, ecx
    add rsp, 0x28
    jmp 0x180aca430

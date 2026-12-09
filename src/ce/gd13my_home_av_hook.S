.syntax unified
.arch armv4t
.arm
.text
.global _start
_start:
    push    {r5,lr}
    mov     r5, sp
    bic     sp, sp, #7
    bl      i30_home_publish_radio
    mov     sp, r5
    pop     {r5,lr}
    mov     r0, r8
    b       av_resume

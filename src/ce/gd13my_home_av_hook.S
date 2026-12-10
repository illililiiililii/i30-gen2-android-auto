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

.global av_clock_short
av_clock_short:
    push    {r0-r3,r4,lr}
    mov     r4, sp
    bic     sp, sp, #7
    mov     r0, r5
    bl      i30_home_clock_key
    mov     sp, r4
    cmp     r0, #0
    pop     {r0-r3,r4,lr}
    bne     av_dispatch_end
    ldr     r3, =stock_clock_power_iat
    b       av_clock_resume

.global av_usb_load_status
av_usb_load_status:
    push    {r0-r3,ip,lr}
    bl      i30_home_usb_load
    pop     {r0-r3,ip,lr}
    ldr     r3, [r4, #0x5c]
    b       av_usb_load_resume

.syntax unified
.arch armv4t
.arm
.text
.global _start
.global home_viewport
_start:
    ldr     ip, =home_state
    ldr     ip, [ip]
    cmp     ip, #0
    bne     existing_menu
    push    {r0-r3,r5,lr}
    mov     r5, sp
    bic     sp, sp, #7
    ldr     r0, [sb]
    ldr     r1, [sb, #4]
    ldr     r2, [sb, #12]
    mov     r3, fp
    bl      i30_home_message
    mov     sp, r5
    cmp     r0, #0
    pop     {r0-r3,r5,lr}
    beq     existing_menu
    mvn     r7, #0
    b       stock_consumed
home_viewport:
    ldr     ip, =home_state
    ldr     ip, [ip]
    mov     r7, r2
    cmp     ip, #1
    cmpeq   r0, #0
    cmpeq   r1, #0
    cmpeq   r2, #800
    cmpeq   r3, #480
    moveq   r7, #400
    moveq   r1, #86
    ldreq   r6, =334
    tst     r6, r6
    b       stock_viewport_resume

.global home_preprocess
home_preprocess:
    push    {r0-r3,r5,lr}
    mov     r5, sp
    bic     sp, sp, #7
    mov     r0, sb
    bl      i30_home_preprocess
    mov     sp, r5
    cmp     r0, #0
    pop     {r0-r3,r5,lr}
    mvnne   r7, #0
    bne     stock_consumed
    ldr     r2, [sb, #4]
    b       stock_preprocess_resume
/* Use the live CMAP instance and the existing hardware-key handlers. */
.global stock_home_navigation
stock_home_navigation:
    mov     r1, r0
    ldr     ip, =0x7baa40
    ldr     r2, [ip, #0x24]
    cmp     r2, #0
    ldrne   r2, [r2, #0xc]
    cmp     r2, #0
    ldrne   r2, [r2, #0x34]
    cmp     r2, #0
    ldrne   r2, [r2]
    cmp     r2, #0
    bxeq    lr
    ldr     r3, [r2]
    ldr     ip, =0x3075e8
    cmp     r3, ip
    bxne    lr
    mov     r0, r2
    cmp     r1, #2
    beq     stock_menu_key
    cmp     r1, #3
    beq     stock_destination_key
    cmp     r1, #4
    beq     stock_position_key
    bx      lr
.global stock_home_map_window
stock_home_map_window:
    mov     r1, #0
    b       home_shot_window
.global stock_home_current_window
stock_home_current_window:
    mvn     r1, #0
home_shot_window:
    ldr     ip, =0x7baa40
    ldr     r0, [ip, #0x24]
    cmp     r0, #0
    ldrne   r0, [r0, #0xc]
    cmp     r0, #0
    bxeq    lr
    b       stock_shot_window
.global stock_home_refresh_map
stock_home_refresh_map:
    ldr     ip, =0x7baa40
    ldr     r0, [ip, #0x24]
    cmp     r0, #0
    bxeq    lr
    ldr     ip, =0x4dd88c
    ldr     r2, [ip]
    cmp     r0, r2
    bxne    lr
    mov     r1, #0
    b       stock_update_map

/* TPEG covers the map without changing the current navigation shot. */
.global stock_home_tpeg_visible
stock_home_tpeg_visible:
    ldr     ip, =0x4dd88c
    ldr     r1, [ip]
    cmp     r1, #0
    ldrne   r1, [r1, #0x1c]
    cmp     r1, #0
    moveq   r0, #0
    addne   r1, r1, #0x36000
    ldrne   r0, [r1, #0xee4]
    bx      lr

.global stock_home_active_shot
stock_home_active_shot:
    ldr     ip, =0x7baa40
    ldr     r0, [ip, #0x24]
    cmp     r0, #0
    ldrne   r0, [r0, #0xc]
    cmp     r0, #0
    mvneq   r0, #0
    bxeq    lr
    b       stock_active_shot

#ifdef I30_NATIVE_CLOCK
.global clock_list_alloc
clock_list_alloc:
    mov     r0, #0x2f00
    b       stock_clock_alloc_resume
.global clock_list_append
clock_list_append:
    push    {r0-r3,r4,lr}
    mov     r0, r5
    bl      i30_home_append_clock_row
    pop     {r0-r3,r4,lr}
    ldr     r2, [r5, #0x44]
    b       stock_clock_append_resume
.global clock_list_paint
clock_list_paint:
    bl      stock_clock_refresh_selection
    mov     r0, r5
    bl      i30_home_paint_clock_row
    b       stock_clock_paint_resume
#endif

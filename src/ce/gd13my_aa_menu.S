#include "ce_startup_pref.h"

/* ARM trampoline before GD13MY Korean .061 CNaviMain dispatches touch.
 * fp is the active shot ID, sb is MSG, and r8 is the stock state base.
 * The native main-menu control uses an unbound GCF ID. Stock input paints its
 * own pressed state and clears it; only an armed release starts projection.
 * The legacy settings control keeps its existing input handling.
 */
.syntax unified
.arch armv4t
.arm
.text
.global _start
_start:
    ldr     r3, [sb, #4]              @ Displaced load of MSG.message
#ifdef I30_NATIVE_PROJECTION
    cmp     r3, #0x0f                @ WM_PAINT / WM_TIMER wakes boot-auto on the visible map.
    beq     auto_start
    ldr     r1, =0x200               @ The bounded startup helper uses the normal input dispatch path.
    cmp     r3, r1
    beq     auto_start
    ldr     r1, =0x113
    cmp     r3, r1
    bne     route_touch
auto_start:
    push    {r0-r3, r5, lr}
    mov     r5, sp
    bic     sp, sp, #7
    adrl    r0, native_module
    bl      stock_get_module
    cmp     r0, #0
    bne     resolve_auto
    bl      auto_load_requested
    cmp     r0, #0
    beq     auto_done
    adrl    r0, native_path
    bl      stock_load_library
    cmp     r0, #0
    beq     auto_done
resolve_auto:
    adrl    r1, native_auto_entry
    adrl    ip, get_proc_delta
    ldr     r2, [ip]
    ldr     ip, [ip, r2]
    mov     lr, pc
    bx      ip
    cmp     r0, #0
    beq     auto_done
    mov     ip, r0
    ldr     r0, [sb]
    mov     lr, pc
    bx      ip
auto_done:
    mov     sp, r5
    pop     {r0-r3, r5, lr}
route_touch:
    sub     ip, r3, #512
    cmp     ip, #2                   @ WM_MOUSEMOVE, WM_LBUTTONDOWN, WM_LBUTTONUP
    bhi     menu_touch
    push    {r0-r3, r5, lr}
    mov     r5, sp
    bic     sp, sp, #7
    adrl    r0, projection_class
    mov     r1, #0
    bl      stock_find_window
    cmp     r0, #0
    beq     touch_done               @ With no projection popup, leave stock input alone.
    ldr     r1, [sb]
    cmp     r0, r1
    bne     route_map_touch
    @ The stock preprocessor consumes mouse edges addressed to its owned popup.
    @ Dispatch those messages once through the stock CoreDLL import.
    adrl    ip, dispatch_delta
    ldr     r2, [ip]
    ldr     ip, [ip, r2]
    mov     r0, sb
    mov     lr, pc
    bx      ip
    mov     r0, #1
    cmp     r0, #0
    b       touch_done
route_map_touch:
    adrl    r0, native_module        @ Do not load a module from the normal input path.
    bl      stock_get_module
    cmp     r0, #0
    beq     touch_done
    adrl    r1, native_touch_entry
    adrl    ip, get_proc_delta
    ldr     r2, [ip]
    ldr     ip, [ip, r2]
    mov     lr, pc
    bx      ip
    cmp     r0, #0
    beq     touch_done
    mov     ip, r0
    ldr     r0, [sb]
    ldr     r1, [sb, #4]
    ldr     r2, [sb, #12]
    mov     lr, pc
    bx      ip
    cmp     r0, #0
touch_done:
    mov     sp, r5
    pop     {r0-r3, r5, lr}
    bne     consumed

menu_touch:
    push    {r0, r1}
    adrl    r0, press_state_delta
    ldr     r1, [r0]
    add     r0, r0, r1
    cmp     fp, #24
    bne     clear_press
    sub     ip, r3, #512
    cmp     ip, #2
    bhi     menu_non_pointer
    ldrh    ip, [sb, #0xc]
    sub     ip, ip, #(I30_MENU_X & ~3)
    sub     ip, ip, #(I30_MENU_X & 3)
    cmp     ip, #I30_MENU_W
    bhs     clear_press
    ldrh    ip, [sb, #0xe]
    sub     ip, ip, #(I30_MENU_Y & ~3)
#if (I30_MENU_Y & 3)
    sub     ip, ip, #(I30_MENU_Y & 3)
#endif
    cmp     ip, #I30_MENU_H
    bhs     clear_press
    tst     r3, #1                   @ WM_LBUTTONDOWN inside the new item
    movne   r1, #1
    strne   r1, [r0]
    bne     menu_resume
    tst     r3, #2                   @ WM_LBUTTONUP, with the press still armed
    beq     menu_resume
    ldr     r1, [r0]
    mov     ip, #0
    str     ip, [r0]
    cmp     r1, #0
    pop     {r0, r1}
    bne     manual_launch
    b       resume
menu_non_pointer:
    cmp     r3, #0x1f                @ WM_CANCELMODE
    beq     clear_press
    ldr     ip, =0x215              @ WM_CAPTURECHANGED
    cmp     r3, ip
    bne     menu_resume
clear_press:
    mov     r1, #0
    str     r1, [r0]
    cmp     fp, #24
    pop     {r0, r1}
    beq     resume
    b       legacy_touch
menu_resume:
    pop     {r0, r1}
    b       resume
legacy_touch:
#endif
    sub     ip, r3, #512
    sub     ip, ip, #1
    cmp     ip, #1                   @ WM_LBUTTONDOWN or WM_LBUTTONUP
    bhi     resume
    cmp     fp, #101                 @ SHOT_NMN09, Navigation Settings > Other
    beq     settings_hit
#ifdef I30_NATIVE_PROJECTION
    b       resume
#else
    cmp     fp, #24                  @ SHOT_NMN01, Navigation Menu
    bne     resume
    ldrh    ip, [sb, #0xc]
    sub     ip, ip, #(I30_MENU_X & ~3)
    sub     ip, ip, #(I30_MENU_X & 3)
    cmp     ip, #I30_MENU_W
    bhs     resume
    ldrh    ip, [sb, #0xe]
    sub     ip, ip, #(I30_MENU_Y & ~3)
#if (I30_MENU_Y & 3)
    sub     ip, ip, #(I30_MENU_Y & 3)
#endif
    cmp     ip, #I30_MENU_H
    bhs     resume
    tst     r3, #1
    bne     consumed                @ Down: prevent the underlying stock hit
    b       manual_launch
#endif
settings_hit:
    ldrh    ip, [sb, #0xc]
    sub     ip, ip, #656
    sub     ip, ip, #2
    cmp     ip, #129
    bhs     resume
    ldrh    ip, [sb, #0xe]
    sub     ip, ip, #155
    cmp     ip, #53
    bhs     resume
    tst     r3, #1
    bne     consumed

    /* Preserve caller inputs and align SP for calls from the stock frame. */
    push    {r0-r3, r5, lr}
    mov     r5, sp
    bic     sp, sp, #7

    mov     r0, #0
    adrl    r1, dialog_title
    bl      stock_find_window
    cmp     r0, #0
    beq     create_process
    bl      stock_foreground
    b       launch_done

manual_launch:
    push    {r0-r3, r5, lr}
    mov     r5, sp
    bic     sp, sp, #7

#ifdef I30_NATIVE_PROJECTION
    adrl    r0, native_module
    bl      stock_get_module
    cmp     r0, #0
    bne     resolve_native
    adrl    r0, safe_pref
    bl      preference_exists
    cmp     r0, #0
    bne     launch_done
    adrl    r0, native_path
    bl      stock_load_library
    cmp     r0, #0
    beq     launch_done
resolve_native:
    adrl    r1, native_entry
    adrl    ip, get_proc_delta
    ldr     r2, [ip]
    ldr     ip, [ip, r2]
    mov     lr, pc
    bx      ip
    cmp     r0, #0
    beq     launch_done
    mov     ip, r0
    ldr     r0, [sb]                  @ MSG.hwnd, in the original navigation UI thread
    mov     lr, pc
    bx      ip
    b       launch_done
#endif

    /* CreateProcessW takes ten arguments. PROCESS_INFORMATION is four words. */
create_process:
    sub     sp, sp, #80
    mov     r1, #0
    mov     r2, #0
    mov     r3, #0
    stmia   sp, {r1-r3}
    str     r1, [sp, #12]
    str     r1, [sp, #16]
    add     ip, sp, #24
    str     ip, [sp, #20]
    stmia   ip, {r1-r3}
    str     r1, [ip, #12]
#ifndef I30_NATIVE_PROJECTION
    cmp     fp, #24
    bne     launch
    adr     ip, manual_args
    ldmia   ip, {r0-r3}
    add     ip, sp, #40
    stmia   ip!, {r0-r3}
    ldr     r0, [sb]                  @ MSG.hwnd of the menu that received the tap
    mov     r1, #8
encode_owner:
    mov     r2, r0, lsr #28
    cmp     r2, #9
    addls   r2, r2, #48
    addhi   r2, r2, #87
    strh    r2, [ip], #2
    mov     r0, r0, lsl #4
    subs    r1, r1, #1
    bne     encode_owner
    mov     r2, #0
    strh    r2, [ip]
    add     r1, sp, #40
    mov     r2, #0
    mov     r3, #0
launch:
#endif
    adrl    r0, app_path
    bl      stock_create_process
    cmp     r0, #0
    beq     launch_done
    ldr     r0, [sp, #28]
    cmp     r0, #0
    blne    stock_close_handle
    ldr     r0, [sp, #24]
    cmp     r0, #0
    blne    stock_close_handle
launch_done:
    mov     sp, r5
    pop     {r0-r3, r5, lr}
#ifdef I30_NATIVE_PROJECTION
    cmp     fp, #24                  @ Let the original control process the release.
    beq     resume
#endif
consumed:
    mvn     r7, #0                   @ Stock handled-message return
    b       stock_consumed
resume:
    b       stock_resume
#ifdef I30_NATIVE_PROJECTION
/* Poll only while the optional DLL is unloaded. An ordinary map paint must
 * not load Android Auto, and an enabled but broken DLL is retried at most once per second. */
auto_load_requested:
    push    {r4, r5, r6, lr}
    adrl    ip, tick_delta
    ldr     r1, [ip]
    ldr     ip, [ip, r1]
    mov     lr, pc
    bx      ip
    adrl    r4, auto_poll_delta
    ldr     r1, [r4]
    add     r4, r4, r1
    ldr     r1, [r4]
    sub     r1, r0, r1
    cmp     r1, #1000
    movlo   r0, #0
    poplo   {r4, r5, r6, pc}
    str     r0, [r4]
    adrl    r0, safe_pref
    bl      preference_exists
    cmp     r0, #0
    movne   r0, #0
    popne   {r4, r5, r6, pc}
    adrl    r0, boot_pref
    bl      preference_exists
    cmp     r0, #0
    popne   {r4, r5, r6, pc}
    adrl    r0, auto_pref
    bl      preference_exists
    pop     {r4, r5, r6, pc}

preference_exists:
    push    {r4, lr}
    adrl    ip, attributes_delta
    ldr     r1, [ip]
    ldr     ip, [ip, r1]
    mov     lr, pc
    bx      ip
    cmn     r0, #1                   @ INVALID_FILE_ATTRIBUTES
    moveq   r0, #0
    popeq   {r4, pc}
    tst     r0, #0x10                @ FILE_ATTRIBUTE_DIRECTORY
    moveq   r0, #1
    movne   r0, #0
    pop     {r4, pc}
#endif
dialog_title:
    .string16 "Android Auto"
app_path:
    .string16 "\\DiskA\\Application\\NAVI\\i30aa.exe"
#ifdef I30_NATIVE_PROJECTION
native_module:
    .string16 "i30nav.dll"
native_path:
    .string16 "\\DiskA\\Application\\NAVI\\i30nav.dll"
native_entry:
    .string16 "I30ToggleProjection"
native_auto_entry:
    .string16 "I30AutoStartProjection"
native_touch_entry:
    .string16 "I30RouteProjectionTouch"
projection_class:
    .string16 "I30.GD13MY.NavigationProjection.1"
safe_pref:
    .string16 I30_SAFE_MODE_PREF
boot_pref:
    .string16 I30_BOOT_AUTO_PREF
auto_pref:
    .string16 I30_USB_STARTUP_PREF
    .balign 4
get_proc_delta:
    .word stock_get_proc_iat - get_proc_delta
dispatch_delta:
    .word stock_dispatch_iat - dispatch_delta
press_state_delta:
    .word menu_press_state - press_state_delta
tick_delta:
    .word stock_tick_iat - tick_delta
attributes_delta:
    .word stock_attributes_iat - attributes_delta
auto_poll_delta:
    .word auto_poll_state - auto_poll_delta
#else
    .balign 4
manual_args:
    .string16 I30_PROJECTION_COMMAND
#endif

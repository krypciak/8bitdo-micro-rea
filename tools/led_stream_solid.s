.syntax unified
.cpu cortex-m0
.thumb
.text

// Cortex-M0 / Thumb-1-only wrapper for FUN_0101db70 (the stock main-LED
// state machine). Only called from FUN_0101c4a0. If the Glassly custom BLE
// stream session is active (state + 12 != 0) and the BLE link is up
// (*0x020682 == 2), keep the main LED on and skip the stock
// "link up but no HID" blink branch. Otherwise run the stock function.
//
// Uses literal function pointers + blx and saves lr in the stack frame, so
// lr is never clobbered and r4 is preserved. No Thumb-2 instructions.
.org 0x12fb0
.Lled_stream_wrapper:
    push    {r4, lr}
    ldr     r0, .Lstate_ptr
    ldrb    r0, [r0, #12]
    cmp     r0, #0
    beq     .Lstock
    ldr     r0, .Lble_ptr
    ldrb    r0, [r0]
    cmp     r0, #2
    bne     .Lstock

    // Custom stream active and BLE-connected: force main LED on and clear
    // the blink timer (the stock connected-path action).
    movs    r0, #2
    movs    r1, #4
    ldr     r2, .Lled_on_fn
    blx     r2
    ldr     r2, .Lclear_timer_fn
    blx     r2
    pop     {r4, pc}

.Lstock:
    ldr     r2, .Ldb70_fn
    blx     r2
    pop     {r4, pc}

.align 2
.Lstate_ptr:        .word 0x000225dc  // Glassly stream state (byte +12 = enabled)
.Lble_ptr:          .word 0x00020682  // BLE link state (2 = connected)
.Lled_on_fn:        .word 0x0101c0f9  // FUN_0101c0f8 | Thumb bit
.Lclear_timer_fn:   .word 0x01023c89  // FUN_01023c88 | Thumb bit
.Ldb70_fn:          .word 0x0101db71  // FUN_0101db70 | Thumb bit

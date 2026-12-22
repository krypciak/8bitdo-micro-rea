.syntax unified
.cpu cortex-m0
.thumb
.text

// Cortex-M0 / Thumb-1-only wrapper for FUN_01023c94 (the tri-color status LED
// pattern setter).
//
// While the Glassly custom BLE stream session is active (state + 12 != 0) and
// the BLE link is up (*0x020682 == 2):
//   - latch that a custom stream link was active (flag byte at 0x00022640,
//     in the reserved [0x225dc,0x22834) block past Glassly's 88-byte state);
//   - force the stock Classic-BT connected LED pattern (mask 7, pattern 4 =
//     channel 2 steady on).
// If the latch is set and the BLE link is no longer up, call the stock
// power-off routine FUN_01023c68 (same behavior as a regular Classic
// connection when the host turns Bluetooth off).
// Otherwise run the stock FUN_01023c94 call unchanged.
//
// Every BL to FUN_01023c94 is redirected here. lr is saved on the stack
// because the stock call is made with blx and would otherwise clobber lr.
.org 0x12fb0
.Lled_status_wrapper:
    push    {r4, lr}
    ldr     r3, .Lble_ptr
    ldrb    r4, [r3]            // r4 = BLE link state
    ldr     r3, .Lflag_ptr
    ldrb    r2, [r3]            // r2 = stream-active latch
    cmp     r4, #2
    bne     .Lnot_connected

    // BLE link up: latch only while the custom stream is enabled.
    ldr     r1, .Lstate_ptr
    ldrb    r1, [r1, #12]
    cmp     r1, #0
    beq     .Lstock
    movs    r2, #1
    strb    r2, [r3]
    movs    r0, #7
    movs    r1, #4
    b       .Lstock

.Lnot_connected:
    cmp     r2, #0
    beq     .Lstock
    // Custom stream link dropped: behave like Classic disconnect -> power off.
    movs    r2, #0
    strb    r2, [r3]
    ldr     r2, .Lpoweroff_fn
    blx     r2
    pop     {r4, pc}

.Lstock:
    ldr     r2, .Lstock_fn
    blx     r2
    pop     {r4, pc}

.align 2
.Lstate_ptr:                .word 0x000225dc  // Glassly stream state (+12 enabled)
.Lble_ptr:                  .word 0x00020682  // BLE link state (2 = connected)
.Lflag_ptr:                 .word 0x00022640  // latch in reserved Glassly pool block
.Lstock_fn:                 .word 0x01023c95  // FUN_01023c94 | Thumb bit
.Lpoweroff_fn:              .word 0x01023c69  // FUN_01023c68 | Thumb bit

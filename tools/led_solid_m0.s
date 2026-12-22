.syntax unified
.cpu cortex-m0
.thumb
.text

// Cortex-M0 / Thumb-1 only. Placed in the 80-byte free tail after the
// Glassly button-stream code. All BL sites to FUN_0101c1c4 are redirected
// here with a Thumb-1 BL (within +-4 MB), so lr remains the caller's return
// address throughout.
.org 0x12fb0
.Lled_solid_m0:
    push    {r0, r1, r2, r3, lr}
    ldr     r0, .Lenabled_ptr
    ldrb    r0, [r0]
    cmp     r0, #0
    beq     .Lorig
    ldr     r0, .Lconn_ptr
    ldrb    r0, [r0]
    cmp     r0, #2
    bne     .Lorig
    movs    r0, #7
    movs    r1, #0
    ldr     r2, .Lled_set_fn
    blx     r2
    movs    r0, #2
    movs    r1, #4
    ldr     r2, .Lled_on_fn
    blx     r2
    pop     {r0, r1, r2, r3}
    bx      lr
.Lorig:
    pop     {r0, r1, r2, r3}
    ldr     r2, .Lled_off_fn
    bx      r2

.align 2
.Lenabled_ptr: .word 0x0225e8   // Glassly stream state +12 = enabled
.Lconn_ptr:    .word 0x02017a   // app connection state (2 = connected)
.Lled_set_fn:  .word 0x01023c95 // FUN_01023c94 | Thumb bit
.Lled_on_fn:   .word 0x0101c0f9 // FUN_0101c0f8 | Thumb bit
.Lled_off_fn:  .word 0x0101c1c5 // FUN_0101c1c4 | Thumb bit

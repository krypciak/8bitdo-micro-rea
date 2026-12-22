.syntax unified
.cpu cortex-m3
.thumb
.text

// Hook first 4 bytes of FUN_0101c1c4 (LED-off) with a non-linking branch.
.org 0x41c4
    b.w .Lled_solid_stub

// Free tail space after the Glassly button-stream code (0x12fb0..0x13000).
.org 0x12fb0
.Lled_solid_stub:
    push    {r0, r1, r4, r5, r6, lr}
    ldr     r0, .Lenabled_ptr
    ldrb    r0, [r0]
    cmp     r0, #0
    beq     .Lorig
    ldr     r0, .Lconn_ptr
    ldrb    r0, [r0]
    cmp     r0, #2
    bne     .Lorig
    // Custom BLE session active: force all host LED outputs on and skip off.
    movs    r0, #7
    movs    r1, #0
    ldr     r2, .Lled_set_fn
    blx     r2
    movs    r0, #2
    movs    r1, #4
    ldr     r2, .Lled_on_fn
    blx     r2
    pop     {r0, r1, r4, r5, r6, pc}
.Lorig:
    pop     {r0, r1}
    mov     r6, r0              // relocated 2nd original instruction
    ldr     r2, .Lorig_cont
    bx      r2

.align 2
.Lenabled_ptr: .word 0x0225e8   // Glassly stream state +12 = enabled
.Lconn_ptr:    .word 0x02017a   // app connection state (2 = connected)
.Lled_set_fn:  .word 0x01023c95 // FUN_01023c94 | Thumb bit
.Lled_on_fn:   .word 0x0101c0f9 // FUN_0101c0f8 | Thumb bit
.Lorig_cont:   .word 0x0101c1c9 // 0x0101c1c8 | Thumb bit

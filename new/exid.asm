.section ".text"

.symbol dummy
.label dummy
    ebreak  ; Display the environment to show that a monitor is active (or not).

    li $1.l, 69
    div $2.l, $1.l, zero    ; Trigger the "division by zero" exception.

    ; Add the result of division by zero to the signed 69 loaded earlier.
    add $3.l, $1.l, $2.l

    ; ebreak  ; Display the environment again to see that register $3.l is not
            ; void, but a signed 68.

    return void

; Passing exception IDs and other arguments to the monitors is not implemented
; yet, so the only thing the minitor can do is to provide a hardcoded value.
; This is good enough for a proof-of-concept, though.
.symbol [[monitor]] ohnoes
.label ohnoes
    li $1.l, -1
    ebreak
    return $1.l

.symbol [[entry_point]] main
.label main
    ; Load the ID of the "division by zero" exception.
    li $1.l, 1u
    lexi $1.l, void, $1.l

    ; Load the address of the monitor for that exception.
    atxtp $5.l, @ohnoes

    [[monitored]] frame $0.a
    mexi $1.l, $5.l, void   ; Register the monitor in the frame and
    call void, dummy        ; call a function in a monitored frame.

    return void

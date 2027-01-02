.section ".text"


.symbol make_ex_id
.label make_ex_id
    li $1.l, 0u
    li $2.l, 42u
    lexi $0.l, $1.l, $2.l
    return $0.l


.symbol catch_42
.label catch_42
    li $1.l, 666
    return $1.l


.symbol faulting
.label faulting
    frame $0.a
    call $1.l, make_ex_id

    ; trigger a fault that the monitor deeper on the stack should handle
    fault $2.l, $1.l, void
    ebreak

    return $2.l


.symbol intermediate
.label intermediate
    if $0.p, intermediate_deepen

    frame $0.a
    call $1.l, faulting
    return $1.l

.label intermediate_deepen
    frame $1.a
    subi $0.a, $0.p, 1
    call $1.l, intermediate
    return $1.l


.symbol first
.label first
    frame $1.a
    li $0.a, 4
    call $1.l, intermediate
    return $1.l


.symbol [[entry_point]] main
.label main
    frame $0.a
    call $1.l, make_ex_id

    [[monitored]] frame $0.a
    atxtp $2.l, @catch_42
    mexi $1.l, $2.l, void
    call $3.l, first

    ebreak

    return void

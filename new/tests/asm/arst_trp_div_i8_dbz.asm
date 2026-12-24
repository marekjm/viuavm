.section ".text"


.symbol catch_division_by_zero
.label catch_division_by_zero
    li $1.l, 21
    return $1.l


.symbol test_impl
.label test_impl
    ; Limit the arithmetic to 8 bits. Why? If the algoritmhs are correct they
    ; will work on any bit width, but using 8 bits means it is easier to write
    ; the tests as -128 is much easier to remember than whatever most negative
    ; 64-bit number is.
    li $1.l, 8u
    earithmeticwidth void, $1.l

    li $1.l, 127
    li $2.l, 0
    div.trap $3.l, $1.l, $2.l

    ebreak
    return


.symbol [[entry_point]] main
.label main
    ; id of division by zero
    li $1.l, 0x1u
    lexi $1.l, void, $1.l

    frame $0.a
    ; watch for division by zero
    atxtp $2.l, @catch_division_by_zero
    mexi $1.l, $2.l, void
    ; test with monitors active
    call void, test_impl

    return void

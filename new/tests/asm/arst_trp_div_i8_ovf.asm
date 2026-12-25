.section ".text"


.symbol catch_overflow
.label catch_overflow
    li $1.l, 37
    return $1.l


.symbol test_impl
.label test_impl
    ; Limit the arithmetic to 8 bits. Why? If the algoritmhs are correct they
    ; will work on any bit width, but using 8 bits means it is easier to write
    ; the tests as -128 is much easier to remember than whatever most negative
    ; 64-bit number is.
    li $1.l, 8u
    earithmeticwidth void, $1.l

    li $1.l, -128
    li $2.l, -1
    div.trap $3.l, $1.l, $2.l

    ebreak
    return


.symbol [[entry_point]] main
.label main
    ; id of overflow
    li $1.l, 0x2u
    lexi $1.l, void, $1.l

    [[monitored]] frame $0.a
    ; watch for overflow
    atxtp $2.l, @catch_overflow
    mexi $1.l, $2.l, void
    ; test with monitors active
    call void, test_impl

    return void

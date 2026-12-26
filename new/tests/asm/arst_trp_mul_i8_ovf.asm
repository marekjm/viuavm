.section ".text"


.symbol [[extern]] catch_overflow


.symbol test_impl
.label test_impl
    ; Limit the arithmetic to 8 bits. Why? If the algoritmhs are correct they
    ; will work on any bit width, but using 8 bits means it is easier to write
    ; the tests as -128 is much easier to remember than whatever most negative
    ; 64-bit number is.
    li $1.l, 8u
    earithmeticwidth void, $1.l

    li $1.l, 64
    li $2.l, 2
    mul.trap $3.l, $1.l, $2.l

    li $1.l, -64
    li $2.l, -2
    mul.trap $4.l, $1.l, $2.l

    li $1.l, 32
    li $2.l, 4
    mul.trap $5.l, $1.l, $2.l

    li $1.l, -32
    li $2.l, -4
    mul.trap $6.l, $1.l, $2.l

    li $1.l, 127
    li $2.l, 2
    mul.trap $7.l, $1.l, $2.l

    li $1.l, -128
    li $2.l, -1
    mul.trap $8.l, $1.l, $2.l

    ebreak
    return


.symbol [[entry_point]] main
.label main
    ; id of overflow
    li $2.l, 0x2u
    lexi $2.l, void, $2.l

    [[monitored]] frame $0.a
    ; watch for overflow
    atxtp $4.l, @catch_overflow
    mexi $2.l, $4.l, void
    ; test with monitors active
    call void, test_impl

    return void

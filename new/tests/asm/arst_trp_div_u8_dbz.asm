.section ".text"


.symbol catch_division_by_zero
.label catch_division_by_zero
    ; First, get a zero of the appropriate signedness to get a value "neutral"
    ; with regard to addition that can be later used to produce a substitute
    ; value of the signedness that the faulting instruction should have
    ; produced.
    ;
    ; Technically, the value in $3.p could be divided by itself to produce a 1,
    ; which is also a "neutral" value (just with regard to multiplication, not
    ; addition), but: multiplication is cheaper, and multiplication BY ZERO is
    ; the cheapest operation that can be used to produce a "neutral" value.
    mul $1.l, $3.p, zero

    ; Then, add the desired result to that zero.
    ; Due to the "cast to sign of lhs" rule, this operation will produce a value
    ; of the appropriate signedness, inherited from the operands of the faulting
    ; operation.
    addi $1.l, $1.l, 21

    return $1.l


.symbol test_impl
.label test_impl
    ; Limit the arithmetic to 8 bits. Why? If the algoritmhs are correct they
    ; will work on any bit width, but using 8 bits means it is easier to write
    ; the tests as -128 is much easier to remember than whatever most negative
    ; 64-bit number is.
    li $1.l, 8u
    earithmeticwidth void, $1.l

    li $1.l, 127u
    li $2.l, 0u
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

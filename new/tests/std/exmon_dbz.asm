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

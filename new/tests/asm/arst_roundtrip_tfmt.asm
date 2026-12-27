.section ".text"

.symbol [[entry_point]] main
.label main
    li $1.l, 6u
    earithmeticwidth void, $1.l

    li $0.l, 42

    add $1.l, zero, $0.l
    add.wrap $2.l, zero, $0.l
    add.saturate $3.l, zero, $0.l
    ; no trap test because it would abort during operand construction

    ebreak
    return void

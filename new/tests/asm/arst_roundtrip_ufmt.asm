.section ".text"

.symbol [[entry_point]] main
.label main
    li $1.l, 6u
    earithmeticwidth void, $1.l

    addi $1.l, zero, 42
    addi.wrap $2.l, zero, 42
    addi.saturate $3.l, zero, 42
    ; no trap test because it would abort during operand construction

    ebreak
    return void

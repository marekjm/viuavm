.section ".text"

.symbol dummy
.label dummy
    ebreak

    li $1.l, 1
    div $2.l, $1.l, zero

    add $3.l, $2.l, $1.l

    ebreak

    return void

.symbol ohnoes
.label ohnoes
    li $1.l, -1
    ; return void
    return $1.l

.symbol [[entry_point]] main
.label main
    li $1.l, 0x0000'dead'beef'2137u
    li $2.l, 0x0000'3133'73c0'ffeeu

    lexi $3.l, $1.l, void   ; user namespace, wildcard ID
    lexi $4.l, $1.l, $2.l   ; user namespace, precise ID
    lexi $5.l, uzero, void  ; user namespace (special), wildcard ID
    lexi $6.l, uzero, uzero ; user namespace (special), precise ID (special)

    lexi $7.l, void, void   ; VM namespace, wildcard ID
    lexi $8.l, void, $1.l   ; VM namespace, precise ID
    lexi $9.l, void, uzero  ; VM namespace, precise ID (special)

    ebreak

    atxtp $5.l, @ohnoes

    li $1.l, 1u
    lexi $1.l, void, $1.l

    frame $0.a
    ; mexi $4.l, $5.l, void   ; set the precise monitor (takes precedence over
    ;                         ; wildcard, no matter the ordering of registrations)
    ; mexi $3.l, $5.l, void   ; set the wildcard monitor
    ; mexi $4.l, void, void   ; remove the precise monitor
    mexi $1.l, $5.l, void
    call void, dummy

    return void

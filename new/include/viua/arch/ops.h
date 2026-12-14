/*
 *  Copyright (C) 2021-2022 Marek Marecki
 *
 *  This file is part of Viua VM.
 *
 *  Viua VM is free software: you can redistribute it and/or modify
 *  it under the terms of the GNU General Public License as published by
 *  the Free Software Foundation, either version 3 of the License, or
 *  (at your option) any later version.
 *
 *  Viua VM is distributed in the hope that it will be useful,
 *  but WITHOUT ANY WARRANTY; without even the implied warranty of
 *  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 *  GNU General Public License for more details.
 *
 *  You should have received a copy of the GNU General Public License
 *  along with Viua VM.  If not, see <http://www.gnu.org/licenses/>.
 */

#ifndef VIUA_ARCH_OPS_H
#define VIUA_ARCH_OPS_H

#include <stdint.h>

#include <stdexcept>
#include <string>

#include <viua/arch/arch.h>


namespace viua::arch::ops {
constexpr auto FORMAT_N = opcode_type{ 0b000 << 13 };
constexpr auto FORMAT_T = opcode_type{ 0b001 << 13 };
constexpr auto FORMAT_D = opcode_type{ 0b010 << 13 };
constexpr auto FORMAT_S = opcode_type{ 0b011 << 13 };
constexpr auto FORMAT_I = opcode_type{ 0b100 << 13 };
constexpr auto FORMAT_U = opcode_type{ 0b101 << 13 };
constexpr auto FORMAT_M = opcode_type{ 0b110 << 13 };

/*
 * Create an enum to make use of switch statement's exhaustiveness checks.
 * Without an enum the compiler will not perform them. The intended usage
 * is:
 *
 *  - FORMAT::X whenever a strong check is needed (ie, in switch statement)
 *  - FORMAT_X whenever an integer is needed
 *
 * static_cast between them as appropriate.
 */
enum class FORMAT : opcode_type
{
    N = FORMAT_N,
    T = FORMAT_T,
    D = FORMAT_D,
    S = FORMAT_S,
    M = FORMAT_M,
    I = FORMAT_I,
    U = FORMAT_U,
};
auto to_string(FORMAT const) -> std::string;

/*
 * No operands.
 */
struct N {
    viua::arch::opcode_type opcode;

    N(viua::arch::opcode_type const);

    static auto decode(instruction_type const) -> N;
    auto encode() const -> instruction_type;

    auto to_string() const -> std::string;
};

/*
 * Three-way (triple) register access.
 */
struct T {
    viua::arch::opcode_type opcode;
    Register_access const out;
    Register_access const lhs;
    Register_access const rhs;

    T(viua::arch::opcode_type const,
      Register_access const,
      Register_access const,
      Register_access const);

    static auto decode(instruction_type const) -> T;
    auto encode() const -> instruction_type;

    auto to_string() const -> std::string;
};

/*
 * Two-way (double) register access.
 */
struct D {
    viua::arch::opcode_type opcode;
    Register_access const out;
    Register_access const in;

    D(viua::arch::opcode_type const,
      Register_access const,
      Register_access const);

    static auto decode(instruction_type const) -> D;
    auto encode() const -> instruction_type;

    auto to_string() const -> std::string;
};

/*
 * One-way (single) register access.
 */
struct S {
    viua::arch::opcode_type opcode;
    Register_access const out;

    S(viua::arch::opcode_type const, Register_access const);

    static auto decode(instruction_type const) -> S;
    auto encode() const -> instruction_type;

    auto to_string() const -> std::string;
};

/*
 * Two-way register access, with 32-bit memory offset specifier.
 * "M" because it is used for loads and stored, which interact with "memory".
 */
struct M {
    viua::arch::opcode_type opcode;
    Register_access const out;
    Register_access const in;
    uint32_t const immediate;

    M(viua::arch::opcode_type const,
      Register_access const,
      Register_access const,
      uint32_t const);

    static auto decode(instruction_type const) -> M;
    auto encode() const -> instruction_type;

    auto to_string() const -> std::string;

    auto get_spec() const -> opcode_type;
    auto get_shift_size() const -> size_t;
};

/*
 * One-way register access with 32-bit wide immediate value.
 * "I" because it is the primary format with an "immediate" value.
 */
struct I {
    viua::arch::opcode_type opcode;
    Register_access const out;
    uint32_t const immediate;

    I(viua::arch::opcode_type const op,
      Register_access const o,
      uint32_t const i);

    template<typename T>
    static auto make(
        viua::arch::opcode_type const op,
        Register_access const o,
        T const v) -> I
    {
        static_assert(sizeof(T) == sizeof(uint32_t));
        auto imm = uint32_t{};
        memcpy(&imm, &v, sizeof(imm));
        return I{ op, o, imm };
    }

    static auto decode(instruction_type const) -> I;
    auto encode() const -> instruction_type;

    auto to_string() const -> std::string;
};

/*
 * Two-way register access with 32-bit wide immediate value.
 * "U" because it is a "useful" format.
 */
struct U {
    viua::arch::opcode_type opcode;
    Register_access const out;
    Register_access const in;
    uint32_t const immediate;

    U(viua::arch::opcode_type const,
      Register_access const,
      Register_access const,
      uint32_t const);

    static auto decode(instruction_type const) -> U;
    auto encode() const -> instruction_type;

    auto to_string() const -> std::string;
};

constexpr auto OPCODE_FMT_MASK = opcode_type{ 0b1110'0000'0000'0000 };
constexpr auto OPCODE_FLG_MASK = opcode_type{ 0b0001'1100'0000'0000 };
constexpr auto OPCODE_OPR_MASK = opcode_type{ 0b0000'0011'1111'1111 };
constexpr auto OPCODE_OPC_MASK =
    opcode_type{ OPCODE_FMT_MASK | OPCODE_OPR_MASK };

/*
 * How about something different:
 *
 *      OPCODE_FMT_MASK     e0'00   1110'0000'0000'0000
 *      FLAGS_MASK      1e'00   0001'1110'0000'0000
 *      OPCODE_MASK     11'ff   0001'0001'1111'1111
 *      INSTR_MASK      1f'ff   0001'1111'1111'1111
 *
 * CPU would only dispatch on OPCODE_MASK bits, which looks like we only have 10
 * bits available for instructions. However, it is 10 bits time three bits for
 * every format, so actually 13 bits.
 *
 * Given that flags are only relevant to M-format we could also count those bits
 * for every other instruction format to gain even more bits.
 *
 * Memory instructions would have to be a little bit different because of the
 * unit flags, but other instructions do not need flags... except for maybe the
 * "styled arithmetic" instructions with their styles, but the units would not
 * work there: styled arithmetic can use single bit resolution widths, which is
 * a much finer level of control than the word resolution used by memory
 * instructions.
 *
 * Maybe have an 8-bit ememoryunit register to specify the unit for memory
 * instructions, and a group of E[LSM]M instructions--Environment
 * Load|Store|Move Memory--that would take their unit from that register:
 *
 *      ; Load Byte Immediate
 *      lbi void, $src.l, <offset>
 *
 *      ; Load Byte
 *      lb void, $src.l, $offset.l
 *
 *      ; Environment Load Memory Immediate
 *      elmi void, $src.l, <offset>
 *
 *      ; Environment Load Memory
 *      elm void, $src.l, $offset.l
 *
 * Having the ExM instructions means that only the most useful units need to be
 * encoded directly into the instruction ie, ones that represent units up to the
 * width of a register; which is 64 bits (16 bytes) ie, a quad-word. For such a
 * design we need three bits for the flags, so we may as well go up to the
 * duotrigesimal word. (This would also bring us to a nice, round 1024-bit wide
 * register, which could be useful for page tables with 1024 entries.)
 *
 * But wait, there is more! Having whole three bits for flags means that we
 * could actually embed the arithmetic style into an instruction! So
 *
 *      earithmeticstyle void, <saturating>
 *      stdadd ...
 *
 * can become
 *
 *      add.saturate ...
 *
 * or even (if we go the attributes route)
 *
 *      add [[style=saturate]] ...
 *
 * There is no space to encode all the possible widths of the integer, but we
 * can leave that in an environment register. (As we would for the vector
 * registers.)
 *
 * Loading vector registers would be done with the usual memory instructions,
 * but could be made incredibly easy by the ELM instruction: everything could be
 * detected and configured at runtime, and nothing would be hardcoded.
 *
 *      ; Notice the similarity to stdadd. The vecxyz instructions would use the
 *      ; earithmeticwidth register for the size of their elements.
 *      vecadd [[style=saturate]] ...
 *
 * I think the design is shaping up nicely, after all.
 */

namespace OPCODE_FLAGS {
constexpr auto FLAGS_SHIFT = size_t{ 10 };

/*
 * Used for memory operations (instructions in M format).
 *
 * The SM, LM, MM, and AA instructions are all encoded on the lowest nibble of
 * the opcode. The highest nibble is reserved for the format and the unsigned
 * flag, but the second nibble could be used to encode the unit of the memory
 * instruction.
 *
 * See https://www.numberbases.com/terms/basename1.html for the origin of the
 * "duotrigesimal" name and the UNIT_DUOTRI_WORD flag.
 */
constexpr auto UNIT_BYTE        = opcode_type{ 0b000 << FLAGS_SHIFT };
constexpr auto UNIT_HALF_WORD   = opcode_type{ 0b001 << FLAGS_SHIFT };
constexpr auto UNIT_WORD        = opcode_type{ 0b010 << FLAGS_SHIFT };
constexpr auto UNIT_DOUBLE_WORD = opcode_type{ 0b011 << FLAGS_SHIFT };
constexpr auto UNIT_QUAD_WORD   = opcode_type{ 0b100 << FLAGS_SHIFT };
constexpr auto UNIT_OCTA_WORD   = opcode_type{ 0b101 << FLAGS_SHIFT };
constexpr auto UNIT_HEXA_WORD   = opcode_type{ 0b110 << FLAGS_SHIFT };
constexpr auto UNIT_DUOTRI_WORD = opcode_type{ 0b111 << FLAGS_SHIFT };

/*
 * Used for arithmetic instructions.
 */
constexpr auto ARITHMETIC_STYLE_NATIVE   = opcode_type{ 0b000 << FLAGS_SHIFT };
constexpr auto ARITHMETIC_STYLE_WRAP     = opcode_type{ 0b001 << FLAGS_SHIFT };
constexpr auto ARITHMETIC_STYLE_SATURATE = opcode_type{ 0b010 << FLAGS_SHIFT };
constexpr auto ARITHMETIC_STYLE_TRAP     = opcode_type{ 0b011 << FLAGS_SHIFT };
/*
 * Unsigned MUST NOT conflict with any of the other arithmetic flags.
 *
 * The unsigned flag is used to denote instructions constructing unsigned
 * values, but is actually irrelevant for arithmetic, since the arithmetic
 * instructions' output type depends on the type of their left-hand side
 * operand.
 *
 * The flag is necessary for constructors because the VM must have some way of
 * creating an unsigned value, without being able to construct unsigned integers
 * the lhs-derived type trickery would not be possible.
 *
 * But. This means that the flag is not really a flag, and could be rolled into
 * the operation mask proper ie, into the lowest 9 bits. If it were, the bit
 * reserved for it would be freed and the opcode encoding could be changed to:
 *
 *  - 3 bits for the format
 *  - 3 bits for the flags
 *  - 10 bits for the operation
 *
 * I think this is reasonable. What is more, I think that the only two
 * instructions that have to be explicitly-unsigned are LUIU and ADDIU, as they
 * are the means of loading unsigned and 64-bit values. But the SUBIU, MULIU,
 * and DIVIU? They could all be replaced be a combination of ADDIU and the
 * non-unsigned variant; for example
 *
 *      subiu a, b, 42
 *
 * might be written as:
 *
 *      addi c, uzero, 42
 *      sub a, b, c
 *
 * The same transformation is also valid for multiplication and division.
 */
constexpr auto UNSIGNED = opcode_type{ 0x02'00 };
}  // namespace OPCODE_FLAGS

enum class OPCODE : opcode_type
{
#include "opcode_enum_body"
};
auto to_string(opcode_type const) -> std::string;
auto parse_opcode(std::string_view) -> opcode_type;
auto is_format(FORMAT const, opcode_type const) -> bool;
auto is_format(FORMAT const, OPCODE const) -> bool;

/*
 * These are helper enums to provide exhaustiveness checks for switch
 * statements on opcodes of one format.
 */
#define Make_entry(OP) OP = static_cast<opcode_type>(OPCODE::OP)
#include "per_format_enums"
#undef Make_entry
}  // namespace viua::arch::ops

namespace viua {
template<typename Sub, size_t Offset, typename T>
constexpr auto carve_bits_out(
    T const v) -> Sub
{
    constexpr auto mask = static_cast<T>(static_cast<Sub>(-1)) << Offset;
    return static_cast<Sub>((v & mask) >> Offset);
}

constexpr inline auto carve_opcode_out(
    viua::arch::instruction_type const i) -> viua::arch::opcode_type
{
    return carve_bits_out<viua::arch::opcode_type, 0>(i);
}

constexpr inline auto carve_just_opcode_out(
    viua::arch::instruction_type const i) -> viua::arch::ops::OPCODE
{
    return static_cast<viua::arch::ops::OPCODE>(
        carve_opcode_out(i) & viua::arch::ops::OPCODE_OPC_MASK);
}

constexpr inline auto carve_format_out(
    viua::arch::opcode_type const o) -> viua::arch::ops::FORMAT
{
    return static_cast<viua::arch::ops::FORMAT>(
        o & viua::arch::ops::OPCODE_FMT_MASK);
}
constexpr inline auto carve_format_out(
    viua::arch::ops::OPCODE const o) -> viua::arch::ops::FORMAT
{
    return carve_format_out(static_cast<viua::arch::opcode_type>(o));
}

constexpr inline auto carve_flags_out(
    viua::arch::opcode_type const o) -> viua::arch::opcode_type
{
    return static_cast<viua::arch::opcode_type>(
        o & viua::arch::ops::OPCODE_FLG_MASK);
}
constexpr inline auto carve_flags_out(
    viua::arch::ops::OPCODE const o) -> viua::arch::opcode_type
{
    return carve_flags_out(static_cast<viua::arch::opcode_type>(o));
}

struct compose_filler {
    size_t const size;
};

template<typename Into, typename Last>
constexpr auto compose_bits_into_impl(
    Into const accumulator,
    size_t const offset,
    Last const last) -> Into
{
    if ((sizeof(Into) * 8) != (offset + (sizeof(Last) * 8))) {
        throw std::logic_error{
            "compose_bits_into: parts do not fill the output type"
        };
    }
    return accumulator | (static_cast<Into>(last) << offset);
}
template<typename Into>
constexpr auto compose_bits_into_impl(
    Into const accumulator,
    size_t const offset,
    compose_filler const last) -> Into
{
    if ((sizeof(Into) * 8) != (offset + last.size)) {
        throw std::logic_error{
            "compose_bits_into: parts do not fill the output type"
        };
    }
    return accumulator;
}
template<typename Into, typename... Args>
constexpr auto compose_bits_into_impl(
    Into const accumulator,
    size_t const offset,
    compose_filler const filler,
    Args const... args) -> Into
{
    return compose_bits_into_impl(accumulator, offset + filler.size, args...);
}
template<typename Into, typename First, typename... Args>
constexpr auto compose_bits_into_impl(
    Into const accumulator,
    size_t const offset,
    First const first,
    Args const... args) -> Into
{
    return compose_bits_into_impl(
        accumulator | (static_cast<Into>(first) << offset),
        offset + (sizeof(First) * 8),
        args...);
}

template<typename Into, typename... Args>
constexpr auto compose_bits_into(
    Args const... args) -> Into
{
    return compose_bits_into_impl(Into{}, 0, args...);
}
}  // namespace viua

#endif

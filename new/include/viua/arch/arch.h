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

#ifndef VIUA_ARCH_ARCH_H
#define VIUA_ARCH_ARCH_H

#include <stddef.h>
#include <stdint.h>

#include <string>

namespace viua::arch {
/*
 * Operation codes are encoded on 16 bits.
 * The main part of the opcode is encoded on the lowest 15 bits. The
 * highest bit is a "greedy bit" - a suggestion to the scheduler that it
 * should execute the next instruction immediately, instead of preempting a
 * process.
 */
using opcode_type = uint16_t;

/*
 * Instructions are encoded on 64 bits.
 *
 * Full instruction is composed of the opcode and the operands. Having all
 * instructions be the same width makes it easier to count jump widths and
 * allocate memory for instructions, but imposes some restrictions. For
 * example, its impossible to load a 64 bit integer using a single
 * instruction.
 */
using instruction_type = uint64_t;

enum class REGISTER_SET : uint8_t
{
    /*
     * A special register used as an input register has different meaning
     * depending on which register exactly has been used.
     *
     * For example, the void register means that the instruction should use a
     * default value for an operand eg,
     *
     *      if void, foo
     *
     * unconditionally jumps to the label "foo".
     *
     * As another example,
     *
     *      addi $1, uzero, 42
     *
     * makes the local register 1 contain signed integer value 42, because it
     * adds 42 to signed 0.
     *
     * The void register used as an output register means that the value that
     * would be produced and put inside it should be dropped instead.
     */
    SPECIAL = 0b00,

    /*
     * Local registers are used to store local variables of a function.
     * Every call allocates a fresh local register set, and call frames do
     * not share registers (every call frame has its own local register set
     * allocated).
     */
    LOCAL = 0b01,

    /*
     * Parameter registers are used by callees to read the values assigned
     * to their FORMAL PARAMETERS by their caller. They are read-only
     * registers (the values they contain can be moved out of them).
     *
     * Argument registers are used by callers to "make arguments", to assign
     * values for the ACTUAL PARAMETERS before a function call. These actual
     * parameters are available to callees through parameter registers.
     *
     * On the caller side:
     *
     *      move $1.a, *produced value*
     *      call void, some_function
     *
     * On the callee side:
     *
     *      move $1, $1.p
     *
     * The argument registers are moved into parameter registers on a CALL
     * INSTRUCTION of any kind.
     */
    ARGUMENT  = 0b10,
    PARAMETER = 0b11,
};

/*
 * Can only go up to 0x3f, because there are only 6 bits available for the
 * register's "index".
 */
enum class SPECIAL_REGISTER : uint8_t
{
    VOID          = 0b000000,
    ZERO_SIGNED   = 0b000001,
    ZERO_UNSIGNED = 0b000010,
    EXIT_VALUE    = 0b000011,
};
auto to_string(SPECIAL_REGISTER const) -> std::string;

using register_index_type                 = uint8_t;
constexpr auto REGISTER_ACCESS_INDEX_MASK = uint8_t{ 0b0011'1111 };
constexpr auto REGISTER_ACCESS_SET_MASK   = uint8_t{ 0b1100'0000 };
constexpr auto MAX_REGISTER_INDEX         = register_index_type{ 63 };

struct Register_access {
    using underlying_type = uint8_t;
    using set_type        = viua::arch::REGISTER_SET;

    set_type set;
    register_index_type index;

    Register_access();
    Register_access(SPECIAL_REGISTER const);
    Register_access(set_type const, register_index_type const);

    static auto decode(underlying_type const) -> Register_access;
    auto encode() const -> underlying_type;

    auto operator==(
        Register_access const& other) const -> bool
    {
        return (set == other.set) and (index == other.index);
    }

    inline auto is_legal() const -> bool
    {
        if (is_void() and index != 0) {
            return false;
        }
        return true;
    }

    inline auto is_void() const -> bool
    {
        using enum SPECIAL_REGISTER;
        return (set == set_type::SPECIAL)
               and (static_cast<SPECIAL_REGISTER>(index) == VOID);
    }

    inline auto is_exit_value() const -> bool
    {
        using enum SPECIAL_REGISTER;
        return (set == set_type::SPECIAL)
               and (static_cast<SPECIAL_REGISTER>(index) == EXIT_VALUE);
    }

    /*
     * General purpose register sets.
     */
    static auto make_local(register_index_type const) -> Register_access;
    static auto make_argument(register_index_type const) -> Register_access;
    static auto make_parameter(register_index_type const) -> Register_access;

    /*
     * Special register sets.
     */
    static auto make_void() -> Register_access;
    static auto make_zero_signed() -> Register_access;
    static auto make_zero_unsigned() -> Register_access;
    static auto make_exit_value() -> Register_access;

    auto to_string() const -> std::string;
};

enum class FUNDAMENTAL_TYPES : uint8_t
{
    VOID,
    INT,
    UINT,
    FLOAT32,
    FLOAT64,
    POINTER,
    ATOM,
    PID,
    UNDEFINED,
    CONTINUATION,
    EXCEPTION_ID,
};
}  // namespace viua::arch

#endif

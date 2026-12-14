/*
 *  Copyright (C) 2021-2026 Marek Marecki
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

#include <endian.h>
#include <stdint.h>

#include <viua/arch/arch.h>
#include <viua/arch/ops.h>


namespace viua::arch::ops {
N::N(
    viua::arch::opcode_type const op)
    : opcode{ op }
{}
auto N::decode(
    instruction_type const raw) -> N
{
    auto const opcode = carve_opcode_out(raw);

    return N{ opcode };
}
auto N::encode() const -> instruction_type
{
    return viua::compose_bits_into<instruction_type>(
        opcode, viua::compose_filler{ 48 });
}
auto N::to_string() const -> std::string
{
    return viua::arch::ops::to_string(opcode & viua::arch::ops::OPCODE_OPC_MASK);
}
}  // namespace viua::arch::ops

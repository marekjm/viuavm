/*
 *  Copyright (C) 2021-2025 Marek Marecki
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

#include <print>

#include <viua/arch/arch.h>
#include <viua/support/fdstream.h>
#include <viua/vm/backtrace.h>
#include <viua/vm/ins.h>


namespace viua {
extern viua::support::fdstream TRACE_STREAM;
}

namespace viua::vm::ins {
using namespace viua::arch::ins;
using viua::vm::Stack;

#define Work(FORMAT, OP)                       \
    case OPCODE_##FORMAT::OP:                  \
        execute(OP{ instruction }, stack, ip); \
        break

#define Flow(FORMAT, OP)      \
    case OPCODE_##FORMAT::OP: \
        return execute(OP{ instruction }, stack, ip)

#define Intro(FORMAT)                                           \
    auto instruction = viua::arch::ops::FORMAT::decode(raw);    \
    if constexpr (VIUA_TRACE_CYCLES) {                          \
        viua::TRACE_STREAM << "    " << instruction.to_string() \
                           << viua::TRACE_STREAM.endl;          \
    }                                                           \
    using viua::arch::ops::OPCODE_##FORMAT;                     \
    switch (static_cast<OPCODE_##FORMAT>(opcode))

auto execute(
    viua::vm::Stack& stack,
    viua::arch::instruction_type const* const ip)
    -> viua::arch::instruction_type const*
{
    auto const raw = *ip;

    auto const opcode = carve_just_opcode_out(raw);
    auto const format = carve_format_out(opcode);

    switch (format) {
        using viua::vm::ins::execute;
        using namespace viua::arch::ins;
        using enum viua::arch::ops::FORMAT;
#include "opcode_dispatch"
        default:
            std::println(stderr,
                         "unimplemented instruction: {}",
                         viua::arch::ops::to_string(
                             static_cast<viua::arch::opcode_type>(opcode)));
            return nullptr;
    }

    return (ip + 1);
}
}  // namespace viua::vm::ins

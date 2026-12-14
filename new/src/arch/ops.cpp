/*
 *  Copyright (C) 2021-2023 Marek Marecki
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

#include <string>
#include <string_view>

#include <viua/arch/ops.h>

namespace viua::arch::ops {
auto to_string(
    FORMAT const raw) -> std::string
{
    switch (raw) {
        case FORMAT::N:
            return "N";
        case FORMAT::T:
            return "T";
        case FORMAT::D:
            return "D";
        case FORMAT::S:
            return "S";
        case FORMAT::I:
            return "I";
        case FORMAT::U:
            return "U";
        case FORMAT::M:
            return "M";
    }

    return "<unknown format>";
}

namespace {
auto to_string_impl(
    opcode_type const opcode) -> std::string
{
    switch (static_cast<OPCODE>(opcode)) {
#include "opcode_to_str_cases"
    }
    return "<unknown opcode>";
}
}  // namespace

auto to_string(
    opcode_type const raw) -> std::string
{
    auto const opcode = (raw & OPCODE_OPC_MASK);
    return to_string_impl(static_cast<opcode_type>(opcode));
}
auto parse_opcode(
    std::string_view const raw) -> opcode_type
{
    auto sv = raw;

#include "str_to_opcode_ifs"
    else {
        throw std::invalid_argument{ "viua::arch::ops::parse_opcode: "
                                     + std::string{ raw } };
    }
}

auto is_format(
    FORMAT const fmt,
    opcode_type const op) -> bool
{
    return static_cast<FORMAT>(op & OPCODE_FMT_MASK) == fmt;
}
auto is_format(
    FORMAT const fmt,
    OPCODE const op) -> bool
{
    return is_format(fmt, static_cast<opcode_type>(op));
}
}  // namespace viua::arch::ops

/*
 *  Copyright (C) 2026 Marek Marecki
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

#ifndef VIUA_VM_EXCEPTIONS_H
#define VIUA_VM_EXCEPTIONS_H

namespace viua::vm {
using exception_half_type = uint64_t;

enum EXID_FLAGS_HIGH : uint8_t {
    EXID_ORIGIN_VM   = 0b0000'0000,
    EXID_ORIGIN_USER = 0b1000'0000,
    EXID_WILDCARD    = 0b0100'0000,
};

inline constexpr auto EXID_ID_NAMESPACE_BIT = uint64_t{0x8000'0000'0000'0000};
inline constexpr auto EXID_ID_MASK          = uint64_t{0x0000'ffff'ffff'ffff};
inline constexpr auto EXID_FLAGS_MASK       = uint64_t{0xffff'0000'0000'0000};

enum Exception : exception_half_type {
    Division_by_zero    = 0x0000'0000'0001,
    Arithmetic_overflow = 0x0000'0000'0002,
};
}

#endif

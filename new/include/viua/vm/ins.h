/*
 *  Copyright (C) 2021-2022, 2026-2027 Marek Marecki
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

#ifndef VIUA_VM_INS_H
#define VIUA_VM_INS_H

#include <viua/arch/ins.h>
#include <viua/vm/core.h>

namespace viua::vm::ins {
#define Base_instruction(it)                \
    auto execute(viua::arch::ins::it const, \
                 Stack&,                    \
                 viua::arch::instruction_type const* const)

#define Work_instruction(it) Base_instruction(it)->void
#define Flow_instruction(it) \
    Base_instruction(it)->viua::arch::instruction_type const*

#include "instruction_impl_declarations"

constexpr auto VIUA_TRACE_CYCLES = true;

using ip_type       = viua::arch::instruction_type const*;
using access_type   = viua::arch::Register_access;
using register_type = viua::vm::Register;

auto execute(viua::vm::Stack&, ip_type const) -> ip_type;

struct Immutable_proxy {
    register_type const& target;

    Immutable_proxy(
        register_type const& t)
        : target{ t }
    {}

    template<typename T>
    auto holds() const -> bool
    {
        return target.holds<T>();
    }
    template<typename T>
    auto cast_to() const
    {
        return target.cast_to<T>();
    }
    template<typename T>
    auto get() const
    {
        return target.get<T>();
    }
    auto type_name() const
    {
        return target.type_name();
    }
    auto is_void() const
    {
        return target.is_void();
    }
    auto to() const -> register_type const&
    {
        return target;
    }
};
struct Mutable_proxy {
    register_type* const target;

    template<typename T>
    auto holds() const -> bool
    {
        if (target == nullptr) {
            return false;
        }
        return target->holds<T>();
    }
    template<typename T>
    auto cast_to() const -> std::optional<T>
    {
        if (target == nullptr) {
            return std::nullopt;
        }
        return target->cast_to<T>();
    }
    template<typename T>
    auto get() const -> std::optional<T>
    {
        if (target == nullptr) {
            return std::nullopt;
        }
        return target->get<T>();
    }
    auto type_name() const
    {
        if (target == nullptr) {
            return std::string_view{ "void" };
        }
        return target->type_name();
    }
    auto is_void() const
    {
        return target ? target->is_void() : true;
    }
    auto to() const -> std::optional<std::reference_wrapper<register_type>>
    {
        if (target) {
            return *target;
        }
        return std::nullopt;
    }

    auto operator=(
        Immutable_proxy const& fp) const -> Mutable_proxy const&
    {
        if (target) {
            *target = fp.target;
        }
        return *this;
    }
    template<typename T>
    auto operator=(
        T&& value) const -> Mutable_proxy const&
    {
        /*
         * If the target is not set it means that the save proxy refers to the
         * void register set. Saves to void just drop the value.
         */
        if (target) {
            *target = std::move(value);
        }
        return *this;
    }

    inline auto reset() const -> void
    {
        if (target) {
            target->reset();
        }
    }
};
auto mutable_proxy(viua::vm::Stack&, access_type const) -> Mutable_proxy;
auto immutable_proxy(viua::vm::Stack const&, access_type const)
    -> Immutable_proxy;
auto immutable_proxy(viua::vm::Frame const&,
                     access_type const,
                     viua::vm::Stack const&) -> Immutable_proxy;
auto immutable_proxy(viua::vm::Stack const&, viua::arch::SPECIAL_REGISTER const)
    -> Immutable_proxy;
}  // namespace viua::vm::ins

#endif

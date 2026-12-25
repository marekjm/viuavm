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

#include <memory>

#include <viua/support/fdstream.h>
#include <viua/support/memory.h>
#include <viua/vm/core.h>
#include <viua/vm/io/sched.hh>

namespace viua {
extern viua::support::fdstream TRACE_STREAM;
}

namespace viua::vm {
auto Core::find(
    pid_type const p) -> viua::view_ptr<Process>
{
    return flock.count(p) ? viua::view_ptr{ flock.at(p).get() } : nullptr;
}

auto Core::spawn(
    std::string mod_name,
    uint64_t const entry) -> pid_type
{
    auto const& mod = modules.at(mod_name);

    auto const pid = pids.emit();
    auto proc      = std::make_unique<Process>(pid, this, mod);
    proc->push_frame(256, (mod.ip_base + entry), nullptr);

    run_queue.push(viua::view_ptr<Process>(proc.get()));
    flock.insert({ pid, std::move(proc) });

    return pid;
}

auto Register::as_memory() const -> undefined_type
{
    if (std::holds_alternative<undefined_type>(value)) {
        return std::get<undefined_type>(value);
    }

    auto raw = undefined_type{};
    if (std::holds_alternative<void_type>(value)) {
        /* do nothing */
    } else if (std::holds_alternative<int_type>(value)) {
        auto v = std::get<int_type>(value);
        v      = static_cast<int_type>(htole64(v));
        memcpy(raw.data(), &v, sizeof(v));
    } else if (std::holds_alternative<uint_type>(value)) {
        auto v = std::get<uint_type>(value);
        v      = htole64(v);
        memcpy(raw.data(), &v, sizeof(v));
    } else if (std::holds_alternative<float_type>(value)) {
        auto const v = std::get<float_type>(value);
        memcpy(raw.data(), &v, sizeof(v));
    } else if (std::holds_alternative<double_type>(value)) {
        auto const v = std::get<double_type>(value);
        memcpy(raw.data(), &v, sizeof(v));
    } else if (std::holds_alternative<pointer_type>(value)) {
        auto const v = htole64(std::get<pointer_type>(value).ptr);
        memcpy(raw.data(), &v, sizeof(v));
    } else if (std::holds_alternative<atom_type>(value)) {
        auto const v = htole64(std::get<atom_type>(value).key);
        memcpy(raw.data(), &v, sizeof(v));
    } else if (std::holds_alternative<pid_type>(value)) {
        auto const v = std::get<pid_type>(value);
        memcpy(raw.data(), &v, sizeof(v));
    }

    return raw;
}

auto Register::exid_type::match(exid_type const e) const -> bool
{
    auto const only_category = static_cast<bool>(id.s6_addr[0] & EXID_WILDCARD);

    auto category = uint64_t{};
    memcpy(&category, id.s6_addr, sizeof(category));
    category = be64toh(category) & (EXID_ID_MASK | EXID_ID_NAMESPACE_BIT);

    auto e_category = uint64_t{};
    memcpy(&e_category, e.id.s6_addr, sizeof(e_category));
    e_category = be64toh(e_category) & (EXID_ID_MASK | EXID_ID_NAMESPACE_BIT);

    if (category != e_category) {
        return false;
    }
    if (only_category) {
        return true;
    }

    auto name = uint64_t{};
    memcpy(&name, id.s6_addr + 8, sizeof(name));
    auto const cmp_name = be64toh(name) & EXID_ID_MASK;

    auto e_name = uint64_t{};
    memcpy(&e_name, e.id.s6_addr + 8, sizeof(e_name));
    auto const cmp_e_name = be64toh(e_name) & EXID_ID_MASK;

    return (cmp_name == cmp_e_name);
}

auto Frame::monitor_for(Register::exid_type const e) const
    -> std::optional<std::pair<Register::exid_type, addr_type>>
{
    for (auto const& [ pattern, m ] : monitors) {
        if (pattern.match(e)) {
            return {{ pattern, m }};
        }
    }

    return std::nullopt;
}

auto Process::memory_at(
    size_t const ptr) -> uint8_t*
{
    if (ptr < stack_break) {
        return nullptr;
    }

    auto const offset = (MEM_FIRST_STACK_BREAK - ptr);
    if (offset >= (MEM_PAGE_SIZE * memory.size())) {
        return nullptr;
    }

    auto& page = memory.front();
    return (page.data() + page.size() - 1) - offset;
}
auto Process::record_pointer(
    Pointer ptr) -> void
{
    pointers[ptr.id()] = ptr;
}
auto Process::forget_pointer(
    Pointer ptr) -> void
{
    pointers.erase(ptr.id());
}
auto Process::get_pointer(
    uint64_t addr) const -> std::optional<Pointer>
{
    if (pointers.contains(addr)) {
        return pointers.at(addr);
    }
    return std::nullopt;
}
auto Process::prune_pointers() -> void
{
    auto tmp = decltype(pointers){};
    for (auto& [k, v] : pointers) {
        /*
         * Forget all pointers whose base is greater than current stack
         * break. They are invalid because they point to deallocated memory.
         */
        if ((not v.foreign) and v.ptr < stack_break) {
            continue;
        }
        tmp[k] = v;
    }
    pointers = std::move(tmp);
}

auto Process::spawn_stack() -> stack_type&
{
    auto const new_stack_id = ++stacks_counter;
    auto const [it, _] = stacks.try_emplace(
          new_stack_id
        , *this
        , new_stack_id);
    stack = &it->second;
    return *stack;
}
auto Process::switch_stack_to(stack_type& s) -> void
{
    stack = &s;
}
}  // namespace viua::vm

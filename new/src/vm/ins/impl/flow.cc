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

#include <stdint.h>

#include <viua/arch/arch.h>
#include <viua/vm/ins.h>


namespace viua::vm::ins {
using namespace viua::arch::ins;
using viua::vm::Stack;
using ip_type = viua::arch::instruction_type const*;

auto execute(
    FRAME const op,
    Stack& stack,
    ip_type const) -> void
{
    auto const index = op.instruction.out.index;
    auto const rs    = op.instruction.out.set;

    auto capacity = viua::arch::register_index_type{};
    switch (rs) {
        case viua::arch::REGISTER_SET::LOCAL:
            if (auto v =
                    immutable_proxy(stack, op.instruction.out).get<uint64_t>();
                v) {
                capacity = static_cast<viua::arch::register_index_type>(*v);
            } else {
                throw abort_execution{
                    stack, "dynamic args count must be an unsigned integer"
                };
            }
            break;
        case viua::arch::REGISTER_SET::ARGUMENT:
            capacity = index;
            break;
        default:
            throw abort_execution{
                stack,
                "args count must come from local or argument register set"
            };
    }

    stack.args = std::vector<register_type>(capacity);
}

auto execute(
    CALL const op,
    Stack& stack,
    ip_type const) -> ip_type
{
    auto fn_addr = size_t{};
    if (auto fn = mutable_proxy(stack, op.instruction.in)
                      .get<register_type::pointer_type>();
        fn) {
        fn_addr = fn->ptr;
        fn.reset();
    } else {
        throw abort_execution{ stack,
                               "invalid src operand to call instruction" };
    }

    if (fn_addr % sizeof(viua::arch::instruction_type)) {
        throw abort_execution{ stack, "invalid IP after synchronous call" };
    }

    /*
     * Save:
     *
     *  - frame pointer ie, pointer to where the frames memory area begins
     *  - stack break ie, pointer to where next unallocated pointer is on the
     *    stack memory
     *
     * They should be restored when the frame is popped.
     */
    stack.frames.back().saved.fp   = stack.proc->frame_pointer;
    stack.frames.back().saved.sbrk = stack.proc->stack_break;

    auto const fr_return = (stack.ip + 1);
    auto const fr_entry  = (stack.proc->module.ip_base
                            + (fn_addr / sizeof(viua::arch::instruction_type)));

    stack.frames.emplace_back(
        viua::arch::MAX_REGISTER_INDEX, fr_entry, fr_return);
    stack.frames.back().parameters = std::move(stack.args);
    stack.frames.back().result_to  = op.instruction.out;
    stack.frames.back().monitors = std::move(stack.monitors);

    /*
     * Set the frame pointer to stack break. Usually, one of the first
     * instructions in the callee is AMA which will increase the stack break
     * giving the function some memory to work with.
     */
    stack.proc->frame_pointer      = stack.proc->stack_break;
    stack.frames.back().saved.fp   = stack.proc->frame_pointer;
    stack.frames.back().saved.sbrk = stack.proc->stack_break;

    return fr_entry;
}

auto execute(
    RETURN const op,
    Stack& stack,
    ip_type const) -> ip_type
{
    auto fr = std::move(stack.frames.back());
    stack.frames.pop_back();

    if (auto const rt = fr.result_to; not rt.is_void()) {
        // FIXME detect trying to return a dereference and throw an exception.
        // The following code is invalid and should be rejected:
        //
        //      return *1
        //
        // It would be best if the static analysis phase during assembly caught
        // such errors and refused to produce the ELF output.
        auto const ret = immutable_proxy(fr, op.instruction.out, stack);
        if (ret.holds<void>()) {
            throw abort_execution{
                stack, "return value requested from function returning void"
            };
        }

        mutable_proxy(stack, rt) = ret;
    }

    if (stack.frames.empty()) {
        return fr.return_address;
    }

    stack.proc->frame_pointer = stack.frames.back().saved.fp;
    stack.proc->stack_break   = stack.frames.back().saved.sbrk;
    stack.proc->prune_pointers();

    return fr.return_address;
}

auto execute(
    IF const op,
    Stack& stack,
    ip_type const ip) -> ip_type
{
    auto const condition = immutable_proxy(stack, op.instruction.out);

    auto const take_branch =
        (condition.holds<void>() or *condition.cast_to<bool>());

    auto target_offset = size_t{};
    if (auto jmp = mutable_proxy(stack, op.instruction.in)
                       .get<register_type::pointer_type>();
        jmp) {
        target_offset = jmp->ptr;
        jmp.reset();
    } else {
        throw abort_execution{ stack, "invalid src operand to if instruction" };
    }

    auto const target_addr =
        target_offset / sizeof(viua::arch::instruction_type);
    auto const target =
        take_branch ? (stack.proc->module.ip_base + target_addr) : (ip + 1);

    return target;
}

auto execute(
    MOVEIF const op,
    Stack& stack,
    ip_type const) -> void
{
    auto const condition = immutable_proxy(stack, op.instruction.lhs);

    auto const move_lhs =
        (not condition.holds<void>()) and *condition.cast_to<bool>();

    if ((not move_lhs)
        and immutable_proxy(stack, op.instruction.rhs).holds<void>()) {
        throw abort_execution{ stack,
                               "invalid rhs operand to moveif instruction" };
    }

    auto move_from = move_lhs ? mutable_proxy(stack, op.instruction.lhs)
                              : mutable_proxy(stack, op.instruction.rhs);

    mutable_proxy(stack, op.instruction.out) = std::move(*move_from.target);
}

auto execute(
    CONTINUE const,
    Stack&,
    ip_type const ip) -> ip_type
{
    // FIXME implement this
    return (ip + 1);
}

auto execute(
    LEXI const op,
    Stack& stack,
    ip_type const) -> void
{
    constexpr auto legal_user_exid_bits = EXID_ID_MASK;
    auto exid = register_type::exid_type{};

    auto const prefix = immutable_proxy(stack, op.instruction.lhs);
    if (not (prefix.is_void() or prefix.holds<uint64_t>())) {
        throw abort_execution{ stack, "invalid prefix type for exception ID" };
    }
    auto const prefix_value = htobe64(prefix.cast_to<uint64_t>().value_or(0));

    if (prefix_value & htobe64(~legal_user_exid_bits)) {
        throw abort_execution{ stack, "illegal prefix for exception ID" };
    }
    memcpy(exid.id.s6_addr + 0, &prefix_value, sizeof(prefix_value));

    auto flags = prefix.is_void()
        ? uint8_t{EXID_ORIGIN_VM}
        : uint8_t{EXID_ORIGIN_USER};

    auto const suffix = immutable_proxy(stack, op.instruction.rhs);
    if (suffix.is_void()) {
        flags = flags | EXID_WILDCARD;
    } else {
        if (not suffix.holds<uint64_t>()) {
            throw abort_execution{ stack, "invalid suffix type for exception ID" };
        }
        auto const suffix_value = htobe64(suffix.cast_to<uint64_t>().value());
        if (suffix_value & htobe64(~legal_user_exid_bits)) {
            throw abort_execution{ stack, "illegal suffix for exception ID" };
        }
        memcpy(exid.id.s6_addr + 8, &suffix_value, sizeof(suffix_value));
    }

    exid.id.s6_addr[0] = flags;

    mutable_proxy(stack, op.instruction.out) = exid;
}

auto execute(
    MEXI const op,
    Stack& stack,
    ip_type const) -> void
{

    auto const exid = immutable_proxy(stack, op.instruction.out);
    if (not exid.holds<Register::exid_type>()) {
        throw abort_execution{ stack, "invalid exception ID operand to mexi instruction" };
    }
    auto const exid_value = exid.get<Register::exid_type>().value();

    auto const monitor = immutable_proxy(stack, op.instruction.lhs);
    if (monitor.is_void()) {
        stack.monitors.erase(exid_value);
    } else {
        auto m_addr = size_t{};

        if (auto const m = monitor.get<Register::pointer_type>(); m) {
            m_addr = m->ptr;
        } else {
            throw abort_execution{ stack, "invalid monitor operand to mexi instruction" };
        }

        if (m_addr % sizeof(viua::arch::instruction_type)) {
            throw abort_execution{ stack, "invalid address for monitor" };
        }

        auto const m_entry  = (stack.proc->module.ip_base
                                + (m_addr / sizeof(viua::arch::instruction_type)));

        stack.monitors[exid_value] = m_entry;
    }
}

[[noreturn]] auto execute(
    FAULT const op,
    Stack& stack,
    ip_type const) -> void
{
    auto const exid = immutable_proxy(stack, op.instruction.lhs);
    auto const extra = immutable_proxy(stack, op.instruction.rhs);

    using R = viua::vm::Register;
    throw salvage_execution{
        stack,
        op.instruction.out,
        exid.get<Register::exid_type>().value(),
        { R{extra.to()}, },
    };
}
}  // namespace viua::vm::ins

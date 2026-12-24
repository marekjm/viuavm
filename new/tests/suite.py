#!/usr/bin/env python3

import datetime
import enum
import glob
import io
import math
import os
import pathlib
import re
import random
import shutil
import selectors
import subprocess
import sys
import time
import traceback

try:
    import colored
except ImportError:
    colored = None


def colorise(color, s):
    if colored is None:
        return f"{s}"
    return "{}{}{}".format(colored.fg(color), s, colored.attr("reset"))


DEFAULT_QUOTE_STYLE = "square"


def colorise_repr(color, s, style=DEFAULT_QUOTE_STYLE):
    styles = {
        "square": ("⌞", "⌝"),
        "bracket": (
            "⟨",  # U+27e8
            "⟩",  # U+27e9
        ),
        "quote": (
            "‘",  # U+2018
            "’",  # U+2019
        ),
    }
    left_quote = styles[style][0]
    right_quote = styles[style][1]
    c = colorise(color, repr(s)[1:-1])
    return f"{left_quote}{c}{right_quote}"


# CASE_RUNTIME_COLOUR = 'light_gray'
CASE_RUNTIME_COLOUR = "grey_42"
AVG_COLOUR = "chartreuse_2a"
MED_COLOUR = "chartreuse_3b"
MIN_COLOUR = "dark_slate_gray_2"
MAX_COLOUR = "red_1"


# The test suite is designed to output report lines with width of at least 80
# characters. Where did the 80 came from? It is the "standard" terminal width.
REPORT_LINE_WIDTH = max(
    80,
    shutil.get_terminal_size(
        (
            80,
            0,
        )
    )[0],
)


# Adjust this to the number of digits of the total operations count of the
# longest test.
OPS_COUNTER_WIDTH = 6

VM_TIME_WIDTH = 8
VM_FREQ_WIDTH = 10


TWO_DOT_PUNCTUATION = "\u205a"  # change of speaker
VERTICAL_FOUR_DOTS = "\u205e"  # legal, but undesirable word break
CIRCLED_DIVISION_SIGN = "\u2298"
MULTIPLICATION_X = "\u2715"
VERTICAL_ELLIPSIS = "\u22ee"
MIDLINE_HORIZONTAL_ELLIPSIS = "\u22ef"
UP_RIGHT_DIAGONAL_ELLIPSIS = "\u22f0"
DOWN_RIGHT_DIAGONAL_ELLIPSIS = "\u22f1"

SUBSET = "\u2282"
DEGREE = "\u00b0"
CYLINDRICITY = "\u232d"

BOX_DRAWINGS_LIGHT_HORIZONTAL = "\u2500"


def format_run_time_us(run_time):
    if run_time < 1e3:
        return f"{run_time:7.2f}us"
    if run_time < 1e6:
        ms = run_time / 1e3
        return f"{ms:7.2f}ms"
    return "{:7.2f}s ".format(run_time / 1e6)


def format_run_time(run_time):
    if not run_time.seconds:
        return format_run_time_us(run_time.microseconds)

    us = (run_time.seconds * 1e6) + run_time.microseconds
    return format_run_time_us(us)


def format_freq(hz):
    unit = " "
    if 1e3 <= hz < 1e6:
        unit = "k"
        hz = hz / 1e3
    elif 1e6 <= hz < 1e9:
        unit = "M"
        hz = hz / 1e6
    return "{:7.2f} {}Hz".format(hz, unit)


ENCODING = "utf-8"

DEFAULT_PREFIX = "./build"
PREFIX = os.path.abspath(
    os.path.expanduser(os.environ.get("test_prefix", DEFAULT_PREFIX))
)
EXEC_PREFIX = os.path.abspath(
    os.path.expanduser(os.environ.get("test_exec_prefix", PREFIX))
)
LIBEXECDIR = os.path.join(EXEC_PREFIX, "libexec")
EXEDIR = os.path.join(LIBEXECDIR, "viua")


def env_is_truthy(v):
    return v.lower() in {
        "true",
        "1",
    }


def getenv_bool(name, *, default):
    return env_is_truthy(os.environ.get(name, default))


USE_TOOLCHAIN_SCRIPT = getenv_bool("USE_TOOLCHAIN_SCRIPT", default="false")
exe = lambda what: os.path.join(EXEDIR, what)
INTERPRETER = (
    (
        "viua",
        "vm",
    )
    if USE_TOOLCHAIN_SCRIPT
    else (exe("vm"),)
)
ASSEMBLER = (
    (
        "viua",
        "asm",
    )
    if USE_TOOLCHAIN_SCRIPT
    else (exe("asm"),)
)
LINKER = (
    (
        "viua",
        "ld",
    )
    if USE_TOOLCHAIN_SCRIPT
    else (exe("ld"),)
)
DISASSEMBLER = (
    (
        "viua",
        "dis",
    )
    if USE_TOOLCHAIN_SCRIPT
    else (exe("dis"),)
)

DIS_EXTENSION = "~"


SKIP_DISASSEMBLER_TESTS = getenv_bool("SKIP_DISASSEMBLER_TESTS", default="false")

PROGRESS_INDICATORS = getenv_bool("PROGRESS_INDICATORS", default="true")
PROGRESS_INDICATOR_ERASER = "\b" * (len("[ ~~ ]") + (2 * (1 + 10)))

PAUSE_60_FPS = 0.016
PROGRESS_INDICATOR_PAUSE = 0
IO_MONITORING_INDICATOR_PAUSE = PAUSE_60_FPS


SUITE_START_TIMEPOINT: datetime.datetime = None
SUITE_STOP_TIMEPOINT: datetime.datetime = None


SHOW_PERFORMANCE_DETAILS = getenv_bool("SHOW_PERFORMANCE_DETAILS", default="false")


def indicate_progress(start_timepoint, message, *, erase=True):
    if not PROGRESS_INDICATORS:
        return
    erase = PROGRESS_INDICATOR_ERASER if erase else ""
    suite_run_time = format_run_time(
        datetime.datetime.now() - SUITE_START_TIMEPOINT
    ).strip()
    suite_run_time = f"({suite_run_time})".ljust(10)
    case_run_time = format_run_time(datetime.datetime.now() - start_timepoint)
    print(
        f"{erase}[ {message} ] {case_run_time:10s} {suite_run_time}", end="", flush=True
    )
    time.sleep(PROGRESS_INDICATOR_PAUSE)


EBREAK_LINE_PRIMITIVE = re.compile(
    r"\[(\d+)\.([lap])\] (is|iu|fl|db|atom|pid|raw|ptr|exid) (.*)"
)
EBREAK_LINE_SPECIAL = re.compile(r"\[(fptr|sbrk)\] (is|iu|fl|db) (.*)")
EBREAK_LINE_MONITOR = re.compile(r"monitor (\[[0-9a-f:]+\]) with (.+) at (.+)\[(.+)\]")
EBREAK_MEMORY_LINE = re.compile(
    r"([0-9a-f]{16}-[0-9a-f]{2}) ((?: [0-9a-f]{8}){4}) \| (.{16})"
)
EBREAK_GLOBALS_LINE = re.compile(r"([a-z_][a-zA-Z0-9_]*) = (is|iu|fl|db) (.*)")
EBREAK_ENVIRONMENT_LINE = re.compile(r"\[([a-z_][a-zA-Z0-9_]*)\] (.+)")
PERF_OPS_AND_RUNTIME = re.compile(r"\[vm:perf\] executed ops (\d+), run time (.+)")
PERF_HIT_RATE = re.compile(r"\[vm:perf:hit-rate\] (\d+) (.+)")

# Why use ".?s" instead of just "us"?
#
# First, because the C++ standard library implementation used on FreeBSD prints
# "µs" for microseconds instead of "us" and "." handles both cases.
# Second, if I am engaging in regex shenanigans I may as well use ".?" to handle
# a case where an instruction takes more than a second to execute on average.
PERF_TIMER = re.compile(r"\[vm:perf:timer\] (\d+).?s (.+)")
PERF_APPROX_FREQ = re.compile(r"\[vm:perf\] approximate frequency (.+ [kMG]?Hz)")


class uint(int):
    def typename(self):
        return "uint"


class atom:
    def __init__(self, x):
        self._value = '"{}"'.format(repr(x)[1:-1])

    def __str__(self):
        return self._value

    def __repr__(self):
        return repr(self._value)

    def __eq__(self, other):
        return self._value == other

    def typename(self):
        return "atom"


# FIXME This may be useful for future pointers, where every pointer will have a
# layout description assigned. Register dump will be able to show the address,
# and pointed-to value.
class ref:
    def __init__(self, value):
        self._value = value

    def __str__(self):
        return f"*{type(self._value).__name__}{{{self._value}}}"

    def __repr__(self):
        return repr(self._value)

    def value(self):
        return self._value

    def typename(self):
        return f"*{self.value().typename()}"


class Test_error(Exception):
    pass


class Type_mismatch(Test_error):
    pass


class Value_mismatch(Test_error):
    pass


class Suite_error(Exception):
    pass


class No_check_file_for(Suite_error):
    pass


class Borked_ebreak(Suite_error):
    pass


class Status(enum.Enum):
    Normal = 0
    Skip = 1


class Case_tag(enum.Enum):
    Ok = "green"
    Fail = "yellow"
    Skip = "red"
    Bork = "purple_1b"

    def colorise(self):
        return colorise(self.value, self.name.lower())


def make_local(idx):
    return (
        "l",
        idx,
    )


def make_argument(idx):
    return (
        "a",
        idx,
    )


def make_parameter(idx):
    return (
        "p",
        idx,
    )


def check_register_impl(ebreak, access, expected):
    regset, idx = access
    got_type, got_value = ebreak["registers"][regset][idx]

    want_type, want_value = expected

    if want_type != got_type:
        raise Type_mismatch(
            (
                want_type,
                got_type,
            )
        )
    if want_value != got_value:
        raise Value_mismatch(
            (
                want_value,
                got_value,
            )
        )


def check_register(ebreak, access, expected):
    if type(expected) is int:
        return check_register_impl(
            ebreak,
            access,
            (
                "is",
                f"{expected:016x} {expected}",
            ),
        )
    elif type(expected) is uint:
        return check_register_impl(
            ebreak,
            access,
            (
                "iu",
                f"{expected:016x} {expected}",
            ),
        )
    elif type(expected) is atom:
        return check_register_impl(
            ebreak,
            access,
            (
                "atom",
                expected,
            ),
        )
    elif type(expected) is ref:
        return check_register_impl(
            ebreak,
            access,
            (
                expected.typename(),
                str(expected.value()),
            ),
        )
    else:
        t = type(expected).__name__
        raise TypeError(f"invalid value to check for: {t}{{{expected}}}")


def make_ebreak():
    return {
        "registers": {
            "l": {},  # local
            "a": {},  # arguments
            "p": {},  # parameters
        },
    }


EBREAK_BEGIN = re.compile(r"^begin ebreak in process (\[[a-f0-9:]+\])")
EBREAK_END = re.compile(r"^end ebreak in process (\[[a-f0-9:]+\])")
EBREAK_BACKTRACE_ENTRY = re.compile(
    r"^#\d+  (.*?[\.text\+0x[a-f0-9]{8}\]) "
    r"return to (.*?\[\.text\+0x[a-f0-9]{8}\]|null)"
)
EBREAK_CONTENTS_OF = re.compile(r"^of #(\d+|last)")
EBREAK_SELECT = re.compile(r"^ebreak (-?\d+) in proc(?:ess)? (\[[a-f0-9:]+\])")

EBREAK_LINE_VOID = re.compile(r"\[(\d+)\.([lap])\] void")


class Missing_value(Exception):
    @staticmethod
    def to_string():
        return "missing value"


class Unexpected_type(Exception):
    @staticmethod
    def to_string():
        return "unexpected type"


class Unexpected_value(Exception):
    @staticmethod
    def to_string():
        return "unexpected value"


class Bad_ebreak_script(Exception):
    pass


def walk_ebreak_test(errors, want_ebreak, live_ebreak):
    pid = "[{}]".format(os.environ["VIUA_VM_PID_SEED"])
    frame = -1
    ebreak_index = 0

    for i, line in enumerate(want_ebreak):
        if not line.strip():
            continue

        if select := EBREAK_SELECT.fullmatch(line):
            if (ebreak_index := select.group(1)) == "last":
                ebreak_index = -1
            ebreak_index = int(ebreak_index)

            pid = select.group(2)

            if len(live_ebreak[pid]) <= ebreak_index:
                raise Bad_ebreak_script(i + 1)

            frame - 1

            continue

        if frame_no := EBREAK_CONTENTS_OF.fullmatch(line):
            if (frame := frame_no.group(1)) == "last":
                frame = -1
            frame = int(frame)
            continue

        if mem := EBREAK_MEMORY_LINE.fullmatch(line):
            addr, want_bin, want_ascii = mem.groups()

            def get_bin_view(addr):
                mem = live_ebreak[pid][ebreak_index]["memory"]
                if addr not in mem:
                    return "00 " * 16
                return mem[addr][0]

            def get_ascii_view(addr):
                mem = live_ebreak[pid][ebreak_index]["memory"]
                if addr not in mem:
                    return "." * 16
                return mem[addr][1]

            live_bin = get_bin_view(addr)
            live_ascii = get_ascii_view(addr)
            if (want_bin != live_bin) or (want_ascii != live_ascii):
                leader = f"    memory line {addr}"
                errors.write(
                    "{} actual   {} | {}\n".format(
                        leader,
                        colorise("red", live_bin),
                        colorise("red", live_ascii),
                    )
                )
                errors.write(
                    "{} expected {} | {}\n".format(
                        (len(leader) * " "),
                        colorise("green", want_bin),
                        colorise("green", want_ascii),
                    )
                )
                raise Unexpected_value()

            continue

        if global_slot := EBREAK_GLOBALS_LINE.fullmatch(line):
            want_name, want_type, want_value = global_slot.groups()

            if want_name not in live_ebreak[pid][ebreak_index]["globals"]:
                leader = f"    global {want_name}"
                errors.write(f"{leader} is void\n")
                errors.write(
                    "{} expected = {} {}\n".format(
                        (len(leader) * " "),
                        want_type,
                        want_value,
                    )
                )
                raise Missing_value()

            live_type = live_ebreak[pid][ebreak_index]["globals"][want_name][0]
            live_value = live_ebreak[pid][ebreak_index]["globals"][want_name][1]

            if want_type != live_type:
                leader = f"    global {want_name}"
                errors.write(
                    "{} contains {} = {}\n".format(
                        leader,
                        colorise(
                            "red", live_type.ljust(max(len(want_type), len(live_type)))
                        ),
                        live_value,
                    )
                )
                errors.write(
                    "{} expected {} = {}\n".format(
                        (len(leader) * " "),
                        colorise(
                            "green",
                            want_type.ljust(max(len(want_type), len(live_type))),
                        ),
                        want_value,
                    )
                )
                errors.write(
                    "{}          {}\n".format(
                        (len(leader) * " "),
                        colorise("red", (max(len(want_type), len(live_type)) * "^")),
                    )
                )
                raise Unexpected_type()

            if want_value != live_value:
                leader = f"    global {want_name}"
                errors.write(
                    "{} contains {} = {}\n".format(
                        leader,
                        live_type.ljust(max(len(want_type), len(live_type))),
                        colorise("red", live_value),
                    )
                )
                errors.write(
                    "{} expected {} = {}\n".format(
                        (len(leader) * " "),
                        want_type.ljust(max(len(want_type), len(live_type))),
                        colorise("green", want_value),
                    )
                )
                raise Unexpected_value()

            continue

        if void_slot := EBREAK_LINE_VOID.fullmatch(line):
            m = void_slot
            index = int(m.group(1))
            register_set = m.group(2)

            ebreak = live_ebreak[pid][ebreak_index]["backtrace"]
            live_frame = ebreak[frame]

            want_type = "void"

            if index in live_frame["registers"][register_set]:
                live_cell = live_frame["registers"][register_set][index]
                live_type, live_value = live_cell

                leader = f"    register {index}.{register_set}"
                errors.write(
                    "{} contains {} = {}\n".format(
                        leader,
                        colorise(
                            "red", live_type.ljust(max(len(want_type), len(live_type)))
                        ),
                        live_value,
                    )
                )
                errors.write(
                    "{} expected {}\n".format(
                        (len(leader) * " "),
                        colorise(
                            "green",
                            want_type.ljust(max(len(want_type), len(live_type))),
                        ),
                    )
                )
                errors.write(
                    "{}          {}\n".format(
                        (len(leader) * " "),
                        colorise("red", (max(len(want_type), len(live_type)) * "^")),
                    )
                )
                raise Unexpected_type()

            continue

        p = EBREAK_LINE_PRIMITIVE.fullmatch(line)
        if not p:
            raise Borked_ebreak(line)

        m = p
        index = int(m.group(1))
        register_set = m.group(2)
        want_type = m.group(3)
        want_value = m.group(4)

        ebreak = live_ebreak[pid][ebreak_index]["backtrace"]
        live_frame = ebreak[frame]

        if index not in live_frame["registers"][register_set]:
            leader = f"    register {index}.{register_set}"
            errors.write(f"{leader} is void\n")
            errors.write(
                "{} expected {} = {}\n".format(
                    (len(leader) * " "),
                    want_type,
                    want_value,
                )
            )
            raise Missing_value()

        live_cell = live_frame["registers"][register_set][index]
        live_type, live_value = live_cell

        if want_type != live_type:
            leader = f"    register {index}.{register_set}"
            errors.write(
                "{} contains {} = {}\n".format(
                    leader,
                    colorise(
                        "red", live_type.ljust(max(len(want_type), len(live_type)))
                    ),
                    live_value,
                )
            )
            errors.write(
                "{} expected {} = {}\n".format(
                    (len(leader) * " "),
                    colorise(
                        "green", want_type.ljust(max(len(want_type), len(live_type)))
                    ),
                    want_value,
                )
            )
            errors.write(
                "{}          {}\n".format(
                    (len(leader) * " "),
                    colorise("red", (max(len(want_type), len(live_type)) * "^")),
                )
            )
            raise Unexpected_type()

        if want_value != live_value:
            leader = f"    register {index}.{register_set}"
            errors.write(
                "{} contains {} = {}\n".format(
                    leader,
                    live_type.ljust(max(len(want_type), len(live_type))),
                    colorise("red", live_value),
                )
            )
            errors.write(
                "{} expected {} = {}\n".format(
                    (len(leader) * " "),
                    want_type.ljust(max(len(want_type), len(live_type))),
                    colorise("green", want_value),
                )
            )
            raise Unexpected_value()


class Missing_frame_content_open(Exception):
    pass


class Invalid_ebreak_line(Exception):
    pass


def consume_register_contents(ebreak_lines):
    contents = {}

    if ebreak_lines and not EBREAK_CONTENTS_OF.fullmatch(ebreak_lines[0]):
        raise Missing_frame_content_open()

    while ebreak_lines and (frame := EBREAK_CONTENTS_OF.fullmatch(ebreak_lines[0])):
        frame = frame.group(1)
        frame = -1 if frame == "last" else int(frame)
        ebreak_lines.pop(0)

        registers = {
            "l": {},
            "a": {},
            "p": {},
            "monitor": {},
        }

        while ebreak_lines:
            p = EBREAK_LINE_PRIMITIVE.fullmatch(ebreak_lines[0])

            if m := p:
                index = int(m.group(1))
                register_set = m.group(2)
                object_type = m.group(3)
                object_value = m.group(4)
                registers[register_set][index] = (
                    object_type,
                    object_value,
                )

                ebreak_lines.pop(0)
                continue
            elif m := EBREAK_LINE_SPECIAL.fullmatch(ebreak_lines[0]):
                special_register = m.group(1)
                object_type = m.group(2)
                object_value = m.group(3)
                registers[special_register] = (
                    object_type,
                    object_value,
                )

                ebreak_lines.pop(0)
                continue
            elif m := EBREAK_LINE_MONITOR.fullmatch(ebreak_lines[0]):
                monitor_pattern, monitor_fn_name, monitor_fn_file, monitor_fn_address = m.groups()
                registers["monitor"][monitor_pattern] = {
                    "name": monitor_fn_name,
                    "file": monitor_fn_file,
                    "address": monitor_fn_address,
                }

                ebreak_lines.pop(0)
                continue

            break

        contents[frame] = registers

    return contents


def consume_memory_contents(ebreak_lines):
    contents = {}

    while ebreak_lines and (line := EBREAK_MEMORY_LINE.fullmatch(ebreak_lines[0])):
        ebreak_lines.pop(0)
        contents[line.group(1)] = (
            line.group(2),
            line.group(3),
        )

    return contents


def consume_globals_contents(ebreak_lines):
    contents = {}

    while ebreak_lines and (line := EBREAK_GLOBALS_LINE.fullmatch(ebreak_lines[0])):
        ebreak_lines.pop(0)
        contents[line.group(1)] = (
            line.group(2),
            line.group(3),
        )

    return contents


def consume_environment_contents(ebreak_lines):
    contents = {}

    while ebreak_lines and (line := EBREAK_ENVIRONMENT_LINE.fullmatch(ebreak_lines[0])):
        ebreak_lines.pop(0)
        contents[line.group(1)] = line.group(2)

    return contents


def consume_live_ebreak_lines(ebreak_lines):
    ebreak = {
        "pid": None,
        "backtrace": [],
        "memory": {},
    }

    if pid := EBREAK_BEGIN.fullmatch(ebreak_lines[0]):
        ebreak["pid"] = pid.group(1)
        ebreak_lines.pop(0)
    else:
        raise Exception("missing ebreak begin")

    if ebreak_lines[0] == "backtrace:":
        ebreak_lines.pop(0)

        while be := EBREAK_BACKTRACE_ENTRY.fullmatch(ebreak_lines[0]):
            ret = be.group(2)
            ebreak["backtrace"].append(
                {
                    "fn": be.group(1),
                    "return": (None if ret == "null" else ret),
                }
            )
            ebreak_lines.pop(0)
    else:
        raise Exception("invalid ebreak snapshot (expected backtrace)")

    if ebreak_lines[0] == "register contents:":
        ebreak_lines.pop(0)

        for frame, registers in consume_register_contents(ebreak_lines).items():
            ebreak["backtrace"][frame]["registers"] = registers
    else:
        raise Exception("invalid ebreak snapshot (expected register contents)")

    if ebreak_lines[0] == "memory:":
        ebreak_lines.pop(0)

        ebreak["memory"] = consume_memory_contents(ebreak_lines)
    else:
        raise Exception("invalid ebreak snapshot (expected memory contents)")

    if ebreak_lines[0] == "globals:":
        ebreak_lines.pop(0)

        ebreak["globals"] = consume_globals_contents(ebreak_lines)
    else:
        raise Exception("invalid ebreak snapshot (expected gloabls)")

    if ebreak_lines[0] == "environment:":
        ebreak_lines.pop(0)

        ebreak["environment"] = consume_environment_contents(ebreak_lines)
    else:
        raise Exception("invalid ebreak snapshot (expected environment)")

    if pid := EBREAK_END.fullmatch(ebreak_lines[0]):
        ebreak_lines.pop(0)
    else:
        if not ebreak_lines:
            raise Exception("missing ebreak end")
        else:
            line = ebreak_lines[0]
            raise Exception(f"invalid ebreak snapshot (expected end): {line}")

    return ebreak


def run_and_capture(start_timepoint, interpreter, executable, *, args=(), stdin=None):
    (
        read_fd,
        write_fd,
    ) = os.pipe()

    env = dict(os.environ)
    env["VIUA_VM_TRACE_FD"] = str(write_fd)
    proc = subprocess.Popen(
        args=interpreter + (executable,) + args,
        stdin=(subprocess.DEVNULL if stdin is None else subprocess.PIPE),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        pass_fds=(write_fd,),
        env=env,
        text=True,
    )
    os.close(write_fd)

    monitor = selectors.DefaultSelector()
    monitor.register(read_fd, selectors.EVENT_READ)
    monitor.register((stdout_fd := proc.stdout.fileno()), selectors.EVENT_READ)
    monitor.register((stderr_fd := proc.stderr.fileno()), selectors.EVENT_READ)
    if stdin is not None:
        monitor.register((stdin_fd := proc.stdin.fileno()), selectors.EVENT_WRITE)
    else:
        stdin_fd = None

    trace = b""
    stdin_written = 0
    stdout = b""
    stderr = b""
    BUF_SIZE = 4096 // 8

    SPINNER = (
        "-",
        "\\",
        "|",
        "/",
    )

    stdin = stdin.encode(ENCODING) if stdin else None

    MONITOR_IO = False
    if MONITOR_IO and False:
        print(f"trace_fd = {read_fd}")
        print(f"stdout_fd = {stdout_fd}")
        print(f"stderr_fd = {stderr_fd}")
        print(f"stdin_fd = {stdin_fd}")
        print(f"EPOLLIN = {select.EPOLLIN}")
        print(f"EPOLLOUT = {select.EPOLLOUT}")
        print(f"EPOLLERR = {select.EPOLLERR}")
        print(f"EPOLLHUP = {select.EPOLLHUP}")
        print("start monitoring...")

    n = 0
    eof = False
    while not eof:
        fds = monitor.select(timeout=0.016)
        if MONITOR_IO:
            if n:
                print("\b" * 79)
            print(
                " {} in={:<4} ot={:<4} er={:<4} tr={:<4} {}".format(
                    SPINNER[n % len(SPINNER)],
                    stdin_written,
                    len(stdout),
                    len(stderr),
                    len(trace),
                    fds,
                ),
                end="",
            )
            time.sleep(IO_MONITORING_INDICATOR_PAUSE * 2)

        sp = SPINNER[n % len(SPINNER)]
        indicate_progress(start_timepoint, f"{sp}{sp}")
        n += 1

        for key, events in fds:
            fd = key.fd
            if fd == read_fd and events & selectors.EVENT_READ:
                chunk = os.read(fd, BUF_SIZE)
                if len(chunk) == 0:
                    # We are done with trace output.
                    eof = True
                    continue

                trace += chunk
            elif fd == stdout_fd and events & selectors.EVENT_READ:
                chunk = os.read(fd, BUF_SIZE)
                stdout += chunk
            elif fd == stderr_fd and events & selectors.EVENT_READ:
                chunk = os.read(fd, BUF_SIZE)
                stderr += chunk
            elif fd == stdin_fd and events & selectors.EVENT_WRITE:
                if stdin_written >= len(stdin):
                    continue
                chunk = os.write(fd, stdin[stdin_written:])
                stdin_written += chunk

    if MONITOR_IO:
        print("end monitoring")
    result = proc.wait()

    stdout = stdout.decode(ENCODING)
    stderr = stderr.decode(ENCODING)
    buffer = trace.decode(ENCODING)

    lines = list(map(str.strip, buffer.splitlines()))

    ebreaks = []
    abort = None
    i = 0
    while i < len(lines):
        if EBREAK_BEGIN.fullmatch(lines[i]):
            ebreak_lines = []
            while i < len(lines):
                ebreak_lines.append(lines[i])
                i += 1

                if EBREAK_END.fullmatch(lines[i - 1]):
                    break

            ebreaks.append(consume_live_ebreak_lines(ebreak_lines))

        i += 1

    for line in stderr.splitlines():
        ABORTED = "Aborted: "
        ABORTED_IP = "Aborted IP: "
        ABORTED_IN = "Aborted instruction: "

        if line.startswith(ABORTED):
            abort = {}
            abort["message"] = line[len(ABORTED) :].strip()
        if line.startswith(ABORTED_IP):
            abort["ip"] = line[len(ABORTED_IP) :].strip()
        if line.startswith(ABORTED_IN):
            abort["instruction"] = line[len(ABORTED_IN) :].strip()

    perf = {
        "ops": 0,
        "run_time": None,
        "freq": None,
        "hit-rate": {},
        "timers": {
            "ops": {},
        },
    }

    for each in lines[::-1]:
        if m := PERF_OPS_AND_RUNTIME.fullmatch(each):
            perf["ops"] = int(m.group(1))
            perf["run_time"] = m.group(2)
        elif m := PERF_APPROX_FREQ.fullmatch(each):
            perf["freq"] = m.group(1)
        elif m := PERF_HIT_RATE.fullmatch(each):
            counter = int(m.group(1))
            opcode = m.group(2)
            perf["hit-rate"][opcode] = counter
        elif m := PERF_TIMER.fullmatch(each):
            microseconds = int(m.group(1))
            opcode = m.group(2)
            perf["timers"]["ops"][opcode] = microseconds
        else:
            break

    if ebreaks:
        es = {}
        for each in ebreaks:
            pid = each["pid"]
            if pid not in es:
                es[pid] = []

            del each["pid"]
            es[pid].append(each)

        ebreaks = es

    return (
        {
            "exit": result,
            "fd": {
                "stdout": stdout,
                "stderr": stderr,
                "trace": buffer,
                1: stdout,
                2: stderr,
            },
        },
        (ebreaks if ebreaks else None),
        abort,
        perf,
    )


CHECK_KINDS = (
    "stdout",  # check standard output
    "stderr",  # check standard error
    "ebreak",  # check ebreak output
    "py",  # use Python script to check test result
    "abort",  # check if aborted at the expected point
)


def detect_check_kind(test_path):
    base_path = os.path.splitext(test_path)[0]

    for ck in CHECK_KINDS:
        if os.path.isfile(f"{base_path}.{ck}"):
            return ck

    raise No_check_file_for(test_path)


def test_case_impl_asm(reporting, out_path, asm_path):
    start_timepoint, case_log = reporting

    asm_args = ASSEMBLER + (
        "--comment=",
        "-o",
        out_path,
        asm_path,
    )
    case_log.write(" ".join(asm_args))
    case_log.write("\n")
    proc = subprocess.Popen(
        args=asm_args,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    def wait():
        try:
            return proc.wait(timeout=PAUSE_60_FPS)
        except subprocess.TimeoutExpired:
            return None

    while (r := wait()) is None:
        indicate_progress(start_timepoint, "as")
    return None if r == 0 else asm_args


def test_case_impl_ld(reporting, exe_path, reloc_path, extras=()):
    start_timepoint, case_log = reporting

    ld_args = LINKER + (
        "--build-id=blake2b",
        "--build-id-size=160",
        "--comment=",
        "-o",
        exe_path,
        reloc_path,
        *extras,
    )
    case_log.write(" ".join(ld_args))
    case_log.write("\n")
    proc = subprocess.Popen(
        args=ld_args,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    def wait():
        try:
            return proc.wait(timeout=PAUSE_60_FPS)
        except subprocess.TimeoutExpired:
            return None

    while (r := wait()) is None:
        indicate_progress(start_timepoint, "as")

    return None if r == 0 else ld_args


def test_case_impl_checks(
    reporting,
    errors,
    count_runtime,
    base_path,
    check_kind,
    result,
    ebreak,
    abort_report,
    during_rerun=False,
):
    start_timepoint, case_log = reporting

    r_exit = result["exit"]

    during_rerun = " (during rerun)" if during_rerun else ""

    if r_exit == -6 and check_kind == "abort":
        pass
    elif r_exit != 0:
        case_log.write(f"test program crashed\n")
        case_log.write(f"]$ gdb --args ./build/bin/vm {base_path}.elf\n")
        return (
            Status.Normal,
            False,
            f"crashed with non-zero return: {r_exit}{during_rerun}",
            count_runtime(),
            None,
            None,
        )

    if check_kind == "ebreak":
        ebreak_dump = f"{base_path}.ebreak"
        with open(ebreak_dump, "r") as ifstream:
            ebreak_dump = ifstream.read().splitlines()

        if not ebreak_dump:
            return (
                Status.Normal,
                False,
                f"empty ebreak file{during_rerun}",
                count_runtime(),
                None,
                None,
            )

        if ebreak is None:
            return (
                Status.Normal,
                False,
                f"program did not emit ebreak{during_rerun}",
                count_runtime(),
                None,
                None,
            )

        try:
            walk_ebreak_test(errors, ebreak_dump, ebreak)
        except (
            Missing_value,
            Unexpected_type,
            Unexpected_value,
        ) as e:
            return (
                Status.Normal,
                False,
                f"{e.to_string()}{during_rerun}",
                count_runtime(),
                None,
                None,
            )
        except Bad_ebreak_script as e:
            return (
                Status.Normal,
                False,
                f"bad ebreak script, error on line {e.args[0]}{during_rerun}",
                count_runtime(),
                None,
                None,
            )
    elif check_kind == "abort":
        abort_test = f"{base_path}.abort"
        with open(abort_test, "r") as ifstream:
            abort_test = ifstream.read().splitlines()

        if not abort_test:
            return (
                Status.Normal,
                False,
                f"empty abort file{during_rerun}",
                count_runtime(),
                None,
                None,
            )

        if abort_report is None:
            return (
                Status.Normal,
                False,
                f"program did not abort{during_rerun}",
                count_runtime(),
                None,
                None,
            )

        if (want_value := abort_test[0]) != (live_value := abort_report["ip"]):
            leader = f"    aborted IP"
            errors.write(
                "{} actual   {}\n".format(
                    leader,
                    live_value,
                    colorise("red", live_value),
                )
            )
            errors.write(
                "{} expected {}\n".format(
                    (len(leader) * " "),
                    want_value,
                    colorise("green", want_value),
                )
            )
            return (
                Status.Normal,
                False,
                f"unexpected IP{during_rerun}",
                count_runtime(),
                None,
                None,
            )
        if (want_value := abort_test[1]) != (live_value := abort_report["instruction"]):
            leader = f"    aborted instruction"
            errors.write(
                "{} actual   {}\n".format(
                    leader,
                    live_value,
                    colorise("red", live_value),
                )
            )
            errors.write(
                "{} expected {}\n".format(
                    (len(leader) * " "),
                    want_value,
                    colorise("green", want_value),
                )
            )
            return (
                Status.Normal,
                False,
                f"unexpected instruction{during_rerun}",
                count_runtime(),
                None,
                None,
            )
        if (want_value := abort_test[2]) != (live_value := abort_report["message"]):
            leader = f"    abort message"
            errors.write(
                "{} actual   {}\n".format(
                    leader,
                    live_value,
                    colorise("red", live_value),
                )
            )
            errors.write(
                "{} expected {}\n".format(
                    (len(leader) * " "),
                    want_value,
                    colorise("green", want_value),
                )
            )
            return (
                Status.Normal,
                False,
                f"unexpected abort message{during_rerun}",
                count_runtime(),
                None,
                None,
            )
    elif check_kind == "stdout":
        stdout_test = f"{base_path}.stdout"
        want_stdout: str
        with open(stdout_test, "r") as ifstream:
            want_stdout = ifstream.read()

        if not want_stdout:
            return (
                Status.Normal,
                False,
                f"empty stdout file{during_rerun}",
                count_runtime(),
                None,
                None,
            )

        live_stdout = result["fd"]["stdout"]
        if live_stdout != want_stdout:
            errors.write(
                "      want = {}\n".format(
                    colorise_repr("green", want_stdout),
                )
            )
            errors.write(
                "      got =  {}\n".format(
                    colorise_repr("red", live_stdout),
                )
            )
            return (
                Status.Normal,
                False,
                f"bad stdout{during_rerun}",
                count_runtime(),
                None,
                None,
            )

    # Nothing bad to report. Let's return None to signal that we did not detect
    # anything unexpected, and let the main test-case function create an OK
    # report.
    return None


def test_case_impl(case_log, case_name, test_program, errors):
    start_timepoint = datetime.datetime.now()
    count_runtime = lambda: (datetime.datetime.now() - start_timepoint)

    indicate_progress(start_timepoint, "su", erase=False)

    # Detect what kind of check the test requires. Some programs need to have
    # their register or memory contents checked, others must produce something
    # on standard output, and some are expected to just crash.
    check_kind = None
    try:
        check_kind = detect_check_kind(test_program)
        case_log.write(f"using check kind: {check_kind}\n\n")
    except No_check_file_for:
        return (
            Status.Normal,
            False,
            "no check file",
            None,
            None,
            None,
        )

    # All files describing a test share a common base path eg, "tests/asm/foo".
    # Sources are stored in "foo.asm" and "foo.*.s" files; checks in "foo.xyz";
    # etc.
    base_path = os.path.splitext(test_program)[0]

    # Some tests (usually for I/O) expect to receive some data on standard
    # input. The test suite is responsible for supplying it.
    # This is IMPORTANT, because otherwise they may just hang forever.
    test_stdin = None
    if os.path.isfile(stdin_path := f"{base_path}.stdin"):
        with open(stdin_path, "r") as ifstream:
            test_stdin = ifstream.read()

    test_relocatable = f"{base_path}.o"
    test_executable = f"{base_path}.elf"

    case_log.write("First run\n")
    indicate_progress(start_timepoint, "r1")

    toolchain_perf = {
        "asm": {
            "time": datetime.timedelta(),
        },
        "ld": {
            "time": datetime.timedelta(),
        },
        "vm": {
            "time": datetime.timedelta(),
        },
    }

    def asm(out_reloc, in_asm):
        asm_start_timepoint = datetime.datetime.now()
        r = test_case_impl_asm(
            (start_timepoint, case_log),
            out_reloc,
            in_asm,
        )
        toolchain_perf["asm"]["time"] += datetime.datetime.now() - asm_start_timepoint
        return r

    # Some tests (usually for the linker) have their source split over several
    # files. Gather and assemble them all here, before the main file is
    # processed because we need to know what files to pass to the linker as
    # extra relocatables.
    extra_source_files = glob.glob(f"{base_path}.*.s")
    extra_relocatable_files = []
    for extra_source in extra_source_files:
        extra_base_name = os.path.splitext(extra_source)[0]
        extra_relocatable = f"{extra_base_name}.o"
        match asm(extra_relocatable, extra_source):
            case None:
                pass
            case asm_args:
                return (
                    Status.Normal,
                    False,
                    ("failed to assemble: " + " ".join(asm_args)),
                    count_runtime(),
                    None,
                    None,
                )

        extra_relocatable_files.append(extra_relocatable)

    # Some tests also have dependencies on "standard" modules. This is different
    # than split-source tests as the dependencies do not have to be assembled;
    # they are assumbed to be ALWAYS PRESENT (because they are part of the
    # "standard library").
    if (test_deps := pathlib.Path(f"{base_path}.deps")).is_file():
        for dep_o in load_dependencies_from(test_deps, suffix="o"):
            if dep_o.is_file():
                extra_relocatable_files.append(str(dep_o))
            else:
                return (
                    Status.Normal,
                    False,
                    f"could not locate dependency: {dep.with_suffix()}",
                    None,
                    None,
                    None,
                )

    # This should fuzz linker bugs related to bad offset calculations and
    # dependent on the order of input files.
    random.shuffle(extra_relocatable_files)

    def ld(out_exec, in_reloc, extras=()):
        ld_start_timepoint = datetime.datetime.now()
        r = test_case_impl_ld((start_timepoint, case_log), out_exec, in_reloc, extras)
        toolchain_perf["ld"]["time"] += datetime.datetime.now() - ld_start_timepoint
        return r

    def run_test():
        vm_start_timepoint = datetime.datetime.now()
        r = run_and_capture(
            start_timepoint,
            INTERPRETER,
            test_executable,
            stdin=test_stdin,
        )
        toolchain_perf["vm"]["time"] += datetime.datetime.now() - vm_start_timepoint
        return r

    run_checks = lambda r, e, a, d: test_case_impl_checks(
        (start_timepoint, case_log),
        errors,
        count_runtime,
        base_path,
        check_kind,
        r,
        e,
        a,
        d,
    )

    # FIRST RUN
    #
    # The first run should assemble, link, and execute the test program, and
    # then ensure that it produced the expected result.
    indicate_progress(start_timepoint, "as")
    match asm(test_relocatable, test_program):
        case None:
            pass
        case asm_args:
            return (
                Status.Normal,
                False,
                ("failed to assemble: " + " ".join(asm_args)),
                count_runtime(),
                None,
                None,
            )

    # The extra relocatables (including "standard library" moduels) are only
    # passed to the linker during the first run, because during the second one
    # all the necessary code will be present in the single disassembled source
    # file (due to static linking).
    indicate_progress(start_timepoint, "ld")
    match ld(test_executable, test_relocatable, extra_relocatable_files):
        case None:
            pass
        case ld_args:
            return (
                Status.Normal,
                False,
                ("failed to link: " + " ".join(ld_args)),
                count_runtime(),
                None,
                None,
            )

    indicate_progress(start_timepoint, "ex")
    result, ebreak, abort_report, perf = run_test()

    indicate_progress(start_timepoint, "ch")
    if (fail := run_checks(result, ebreak, abort_report, False)) is not None:
        return fail

    make_good_report = lambda: (
        Status.Normal,
        True,
        None,
        count_runtime(),
        (None if check_kind == "abort" else perf),
        toolchain_perf,
    )

    if SKIP_DISASSEMBLER_TESTS:
        return make_good_report()

    case_log.write("Second run\n")
    indicate_progress(start_timepoint, "r2")

    # SECOND RUN
    #
    # The second run is not strictly necessary, as the result produced MUST be
    # EXACTLY the same as what the first run produced so we run the same set of
    # checks twice. Why?
    #
    # To test the disassembler and linker. The first run uses manually written
    # sources, sometimes spread over several files, manually specified
    # dependencies, etc. The second run uses code "produced" by the disassembler
    # in which the symbols, objects, and code may eg, appear in a different
    # order.
    #
    # If both runs succeed we can be reasonably sure that the WHOLE TOOLCHAIN
    # works as intended, and that the code can be assembled, linked,
    # disassembled, and relinked without loss of quality and function.
    test_disassembled_program = test_program + DIS_EXTENSION
    dis_args = DISASSEMBLER + (
        "-o",
        test_disassembled_program,
        test_executable,
    )
    case_log.write("{}\n".format(" ".join(dis_args)))
    dis_return = subprocess.call(
        args=dis_args,
        stdin=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
    )
    if dis_return != 0:
        return (
            Status.Normal,
            False,
            "failed to disassemble",
            count_runtime(),
            None,
            None,
        )

    indicate_progress(start_timepoint, "as")
    match asm(test_relocatable, test_disassembled_program):
        case None:
            pass
        case asm_args:
            return (
                Status.Normal,
                False,
                ("failed to reassemble: " + " ".join(asm_args)),
                count_runtime(),
                None,
                None,
            )

    indicate_progress(start_timepoint, "ld")
    match ld(test_executable, test_relocatable):
        case None:
            pass
        case ld_args:
            return (
                Status.Normal,
                False,
                ("failed to relink: " + " ".join(ld_args)),
                count_runtime(),
                None,
                None,
            )

    indicate_progress(start_timepoint, "ex")
    result, ebreak, abort_report, _ = run_test()

    indicate_progress(start_timepoint, "ch")
    if (fail := run_checks(result, ebreak, abort_report, True)) is not None:
        return fail

    return make_good_report()


def test_case(case_name, test_program, errors):
    case_path = os.path.splitext(test_program)[0]

    if os.path.isfile(skip_file := f"{case_path}.skip"):
        skip_reason: str = None
        with open(skip_file, "r") as stream:
            skip_reason = stream.read().strip() or "skipped"
        return (
            Status.Skip,
            False,
            skip_reason,
            None,
            None,
            None,
        )

    with open(f"{case_path}.log", "w") as case_log:
        return test_case_impl(case_log, case_name, test_program, errors)


def load_dependencies_from(path: pathlib.Path, *, suffix: str = None) -> set[str]:
    deps = set()
    for dep in path.open("r"):
        dep = dep.strip()

        # ignore empty lines
        if not dep:
            continue

        # ignore comment lines
        if dep.startswith("#"):
            continue

        dep = pathlib.Path(dep)
        if suffix is not None:
            dep = dep.with_suffix(f".{suffix}")

        deps.add(dep)
    return deps

def prepare_dependencies(cases_dir):
    dep_files = pathlib.Path(cases_dir).glob("*.deps")

    dep_sources = set()
    for each in dep_files:
        dep_sources.update(load_dependencies_from(each, suffix="asm"))

    print("preparing dependencies for:")
    print(
        "  {} (found {})".format(
            cases_dir,
            (len(dep_sources) or "none"),
        )
    )

    for dep_src in sorted(dep_sources):
        base_name = dep_src.name
        dep_relocatable = dep_src.with_suffix(".o")

        asm_args = ASSEMBLER + (
            "--comment=",
            "-o",
            dep_relocatable,
            dep_src,
        )
        asm_return = subprocess.call(
            args=asm_args,
            stderr=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
        )

        symptom = None
        tag: Case_tag = None
        if asm_return != 0:
            tag = Case_tag.Fail
            symptom = " ".join(map(str, asm_args))
        else:
            tag = Case_tag.Ok
        print(
            "    dep {}: [{}]".format(
                colorise("white", base_name),
                colorise(tag.value, f"{tag.name.lower():^4s}")
                + ((" => " + colorise("light_red", symptom)) if symptom else ""),
            )
        )

        if tag == Case_tag.Fail:
            return False

    return True


def report_suite_totals(run_time, cases_run, cases_successful, cases_skipped):
    run_color: str = None
    if cases_successful == cases_run:
        run_color = "green"
    elif (cases_successful + cases_skipped) == cases_run:
        run_color = "yellow"
    else:
        run_color = "red"

    print(
        "\nrun {} test case{} with {}% success rate{}".format(
            colorise("white", (cases_run or "no")),
            ("s" if cases_run != 1 else ""),
            colorise(
                run_color,
                "{:.2f}".format((cases_successful / (cases_run - cases_skipped)) * 100),
            ),
            (
                " (with {} skipped case{})".format(
                    cases_skipped,
                    ("s" if cases_skipped > 1 else ""),
                )
                if cases_skipped
                else ""
            ),
        )
    )
    print(
        "suite run time was {}".format(
            colorise(
                "white",
                format_run_time(run_time).strip(),
            ),
        )
    )


def main(args):
    DEFAULT_CASES_DIR = "./tests/asm"
    CASES_DIR = os.environ.get("VIUA_VM_TEST_CASES_DIR", DEFAULT_CASES_DIR)
    raw_cases = glob.glob(f"{CASES_DIR}/*.asm")
    cases = [
        (
            os.path.split(os.path.splitext(each)[0])[1],
            each,
        )
        for each in sorted(raw_cases)
    ]

    CACHE_DIR = os.path.join(CASES_DIR, ".cache")

    if len(args) > 1:
        run_only_these_cases = set(args[1:])
        d = dict(cases)
        if "@fail" in run_only_these_cases:
            run_only_these_cases.remove("@fail")
            with open(os.path.join(CACHE_DIR, "fail"), "r") as ifstream:
                run_only_these_cases.update(ifstream.read().splitlines())

        if invalid_test_cases := (run_only_these_cases - set(d.keys())):
            case_name = invalid_test_cases.pop()
            sys.stderr.write(
                "{}: no such test case: {}\n".format(
                    colorise("red", "error"),
                    colorise("white", case_name),
                )
            )
            case_source_path = os.path.join(CASES_DIR, f"{case_name}.asm")
            sys.stderr.write(
                "{}: ...because source file does not exist: {}\n".format(
                    colorise("blue", "note"),
                    colorise("white", case_source_path),
                )
            )
            return 1

        cases = list(
            map(
                lambda each: (
                    each,
                    d[each],
                ),
                run_only_these_cases,
            )
        )
    cases.sort()

    print("using toolchain in:")
    print(f"  prefix={PREFIX}")
    print(f"  exec_prefix={EXEC_PREFIX}")

    print("invocations:")
    print("  asm: {}".format(" ".join(ASSEMBLER)))
    print("  ld:  {}".format(" ".join(LINKER)))
    print("  vm:  {}".format(" ".join(INTERPRETER)))
    print("  dis: {}".format(" ".join(DISASSEMBLER)))

    print("looking for test programs in:")
    print(
        "  {} (found {} test program{})".format(
            CASES_DIR,
            (len(cases) or "no"),
            ("s" if len(cases) != 1 else ""),
        )
    )

    global SUITE_START_TIMEPOINT
    SUITE_START_TIMEPOINT = datetime.datetime.now()

    if not prepare_dependencies(CASES_DIR):
        print("failed to prepare test dependencies")
        return 2

    # Set a known PID seed. This makes test checks much easier to write, as the
    # PID values can be statically determined. Without setting VIUA_VM_PID_SEED
    # the PIDs would be semi-random ie, would start from a randomly generated
    # address in the fe80::/10 subnet.
    #
    # Why fe80::42? Because the fe80::/10 subnet denotes a link-local IPv6
    # address (which is a suitable choice for process IDs, as we don't want them
    # to be globally valid addresses), and 42 is the answer to the question of
    # life, universe, and everything.
    os.environ["VIUA_VM_PID_SEED"] = os.environ.get("VIUA_VM_PID_SEED", "fe80::42")

    success_cases = 0
    skip_cases = 0
    pad_case_no = len(str(len(cases) + 1))
    pad_case_name = max(map(lambda _: len(_[0]), cases))

    run_times = []
    perf_stats = []
    toolchain_perf_stats = []

    os.makedirs(CACHE_DIR, exist_ok=True)
    list_of_ok = []
    list_of_fail = []
    list_of_skip = []
    list_of_bork = []
    run_list = {
        Case_tag.Ok: list_of_ok,
        Case_tag.Fail: list_of_fail,
        Case_tag.Skip: list_of_skip,
        Case_tag.Bork: list_of_bork,
    }

    print("running cases")

    def print_header(*, sep_above=False, sep_below=False, sep_prefix=""):
        sep_prefix = f" {sep_prefix} " if sep_prefix else " "
        separator_line = REPORT_LINE_WIDTH - len(sep_prefix)
        separator_line = BOX_DRAWINGS_LIGHT_HORIZONTAL * separator_line
        separator_line = f"{sep_prefix}{separator_line}"

        if sep_above:
            print(separator_line)

        print(
            "  {} {} [{}]  {}  {} {} {} @ {}".format(
                colorise(CASE_RUNTIME_COLOUR, f"0{DEGREE}".rjust(pad_case_no + 1)),
                colorise("white", "case name".ljust(pad_case_name)),
                colorise(CASE_RUNTIME_COLOUR, "stat"),
                colorise(CASE_RUNTIME_COLOUR, "run time"),
                colorise(CASE_RUNTIME_COLOUR, "ops".center(OPS_COUNTER_WIDTH)),
                SUBSET,
                colorise(CASE_RUNTIME_COLOUR, "vm time".rjust(VM_TIME_WIDTH)),
                colorise(CASE_RUNTIME_COLOUR, "vm freq Hz"),
            )
        )

        if sep_below:
            print(separator_line)

    print_header(sep_below=True, sep_prefix=f"(from {CASES_DIR})")
    for case_no, (
        case_name,
        test_program,
    ) in enumerate(cases, start=1):
        error_stream = io.StringIO()

        print(
            "  {} {} ".format(
                colorise(
                    CASE_RUNTIME_COLOUR, f"{case_no}{DEGREE}".rjust(pad_case_no + 1)
                ),
                colorise("white", case_name.ljust(pad_case_name)),
            ),
            end="",
            flush=True,
        )

        rc = lambda: test_case(case_name, test_program, error_stream)

        tag: Case_tag = None

        internal_test_suite_failure: Exception = None
        skipped = False

        result = None
        perf = None
        run_time = datetime.timedelta()

        try:
            if type(result := rc()) is tuple:
                status, result, symptom, run_time, perf, toolchain_perf = result
                if status == Status.Normal:
                    if run_time:
                        run_times.append(run_time)
                    if perf:

                        def make_vm_time(s):
                            if s.endswith("us"):
                                return float(s[:-2])
                            elif s.endswith("ms"):
                                return float(s[:-2]) * 1_000
                            elif s.endswith("s"):
                                return float(s[:-1]) * 1_000_000
                            else:
                                raise

                        vm_time = make_vm_time(perf["run_time"])

                        def make_hz(s):
                            n, hz = s.split()
                            multiplier = {
                                "Hz": 1e0,
                                "kHz": 1e3,
                                "MHz": 1e6,
                            }[hz]
                            return int(float(n) * multiplier)

                        freq = make_hz(perf["freq"])

                        perf_stats.append(
                            (
                                perf["ops"],
                                vm_time,
                                freq,
                                perf["hit-rate"],
                                perf["timers"],
                            )
                        )

                    if toolchain_perf:
                        toolchain_perf_stats.append(toolchain_perf)

                    if result:
                        tag = Case_tag.Ok
                        success_cases += 1
                    else:
                        tag = Case_tag.Fail
                elif status == Status.Skip:
                    tag = Case_tag.Skip
                    skip_cases += 1
                    skipped = True
        except Exception as e:
            internal_test_suite_failure = e
            tag = Case_tag.Bork
            symptom = "internal test suite failure"

        run_list[tag].append(case_name)

        ops_counter_fmt = f"{{:{OPS_COUNTER_WIDTH}}}"
        perf_report = (
            (
                "{} {} {} @ {}".format(
                    colorise(CASE_RUNTIME_COLOUR, ops_counter_fmt.format(perf["ops"])),
                    SUBSET,
                    colorise(
                        CASE_RUNTIME_COLOUR, perf["run_time"].rjust(VM_TIME_WIDTH)
                    ),
                    colorise(CASE_RUNTIME_COLOUR, perf["freq"].rjust(VM_FREQ_WIDTH)),
                )
            )
            if (result and perf)
            else (11 * " ")
        )
        print(
            "{}[{}] {}  {}".format(
                (
                    PROGRESS_INDICATOR_ERASER
                    if (PROGRESS_INDICATORS and not skipped)
                    else ""
                ),
                colorise(tag.value, f"{tag.name.lower():^4s}")
                + ((" => " + colorise("light_red", symptom)) if symptom else ""),
                (
                    colorise(CASE_RUNTIME_COLOUR, format_run_time(run_time))
                    if run_time
                    else ""
                ),
                perf_report,
            )
        )

        error_stream.seek(0)
        if error_report := error_stream.read(None):
            sys.stderr.write(error_report)
            sys.stderr.write("\n")

        if internal_test_suite_failure:
            traceback.print_exception(
                internal_test_suite_failure, limit=None, chain=True
            )

    print_header(sep_above=True)

    global SUITE_STOP_TIMEPOINT
    SUITE_STOP_TIMEPOINT = datetime.datetime.now()

    for result_tag, tagged_cases in run_list.items():
        with open(os.path.join(CACHE_DIR, result_tag.name.lower()), "w") as ofstream:
            ofstream.write("\n".join(tagged_cases))

    acceptable_cases = success_cases + skip_cases

    run_exit_code: int = 0
    if acceptable_cases != len(cases):
        run_exit_code = 1

    suite_run_time = SUITE_STOP_TIMEPOINT - SUITE_START_TIMEPOINT

    if not success_cases:
        report_suite_totals(suite_run_time, len(cases), success_cases, skip_cases)
        return run_exit_code

    # If all tests failed, then we do not have anything in the run statistics
    # lists. This breaks the code in many places, so let's just put dummy values
    # where necessary to avoid crashes.
    #
    # Sure, the report may look weird, but at least the test suite will run to
    # completion.
    if not run_times:
        run_times = [datetime.timedelta()]

    total_run_time = sum(run_times[1:], start=run_times[0])
    print(
        "\ncases run time was {} ({} ~ {} per case)".format(
            colorise("white", format_run_time(total_run_time).strip()),
            colorise(MIN_COLOUR, format_run_time(min(run_times)).strip()),
            colorise(MAX_COLOUR, format_run_time(max(run_times)).strip()),
        )
    )
    run_times = sorted(run_times)
    middle = len(run_times) // 2

    # If we have only run two cases, we need to handle it with extra care. Otherwise, the
    # code will crash later when it tries to access index 2 in a two-element list during
    # median calculation.
    if middle == 1:
        middle = 0

    print(
        "  median  {}".format(
            colorise(
                MED_COLOUR,
                format_run_time(
                    (
                        run_times[middle]
                        if (len(run_times) % 2)
                        else ((run_times[middle] + run_times[middle + 1]) / 2)
                    )
                ),
            ),
        )
    )
    print(
        "  average {}".format(
            colorise(
                MED_COLOUR,
                format_run_time(
                    sum(run_times[1:], start=run_times[0]) / len(run_times)
                ),
            ),
        )
    )

    perf_ops = sorted(map(lambda x: x[0], perf_stats))
    perf_time = sorted(map(lambda x: x[1], perf_stats))
    perf_freq = sorted(map(lambda x: x[2], perf_stats))
    avg = lambda seq: (sum(seq) / len(seq)) if seq else 0
    med_impl = lambda seq: (
        lambda m: (seq[m] if (len(seq) % 2) else (seq[m] + seq[m]))
    )(len(seq) // 2)
    med = lambda seq: med_impl(seq) if seq else 0

    if not perf_ops:
        perf_ops.append(0)
    if not perf_time:
        perf_time.append(0)
    if not perf_freq:
        perf_freq.append(0.0)

    perf_ops_avg = avg(perf_ops)
    perf_ops_med = med(perf_ops)
    perf_ops_min = min(perf_ops)
    perf_ops_max = max(perf_ops)

    perf_time_avg = avg(perf_time)
    perf_time_med = med(perf_time)
    perf_time_min = min(perf_time)
    perf_time_max = max(perf_time)

    perf_freq_avg = avg(perf_freq)
    perf_freq_med = med(perf_freq)
    perf_freq_min = min(perf_freq)
    perf_freq_max = max(perf_freq)

    def draw_bar(size: int, fill: float = 1.0) -> str:
        blocks = size * fill

        full_blocks = int(blocks)
        part_blocks = blocks - full_blocks

        FULL_BLOCK = "\u2588"
        LEFT_SEVEN_EIGHTHS_BLOCK = "\u2589"
        LEFT_THREE_QUARTERS_BLOCK = "\u258a"
        LEFT_FIVE_EIGHTS_BLOCK = "\u258b"
        LEFT_HALF_BLOCK = "\u258c"
        LEFT_THREE_EIGHTHS_BLOCK = "\u258d"
        LEFT_ONE_QUARTER_BLOCK = "\u258e"
        LEFT_ONE_EIGHT_BLOCK = "\u258f"

        def get_part_block(n):
            one_eight = 0.125
            if n >= (7 * one_eight):
                return LEFT_SEVEN_EIGHTHS_BLOCK
            if n >= 0.75:
                return LEFT_THREE_QUARTERS_BLOCK
            if n >= (5 * one_eight):
                return LEFT_FIVE_EIGHTS_BLOCK
            if n >= 0.5:
                return LEFT_HALF_BLOCK
            if n >= (3 * one_eight):
                return LEFT_THREE_EIGHTHS_BLOCK
            if n >= 0.25:
                return LEFT_ONE_QUARTER_BLOCK
            if n >= (1 * one_eight):
                return LEFT_ONE_EIGHT_BLOCK
            return LEFT_ONE_EIGHT_BLOCK

        return (full_blocks * FULL_BLOCK) + get_part_block(part_blocks)

    time_spent_in_asm = sum(
        map(lambda e: e["asm"]["time"], toolchain_perf_stats),
        start=datetime.timedelta(),
    )
    time_spent_in_ld = sum(
        map(lambda e: e["ld"]["time"], toolchain_perf_stats), start=datetime.timedelta()
    )
    time_spent_in_vm = sum(
        map(lambda e: e["vm"]["time"], toolchain_perf_stats), start=datetime.timedelta()
    )
    time_spent_total = sum(
        (
            time_spent_in_asm,
            time_spent_in_ld,
            time_spent_in_vm,
        ),
        start=datetime.timedelta(),
    )
    time_spent_longest = max(
        time_spent_in_asm,
        time_spent_in_ld,
        time_spent_in_vm,
    )

    toolchain_times = sorted(
        (
            (
                "asm",
                time_spent_in_asm,
            ),
            (
                "ld",
                time_spent_in_ld,
            ),
            (
                "vm",
                time_spent_in_vm,
            ),
        ),
        key=lambda i: i[1],
        reverse=True,
    )
    toolchain_time_bar_size = REPORT_LINE_WIDTH - 24
    print("\ntoolchain time")
    for tool_name, time_spent in toolchain_times:
        print(
            "  {:3} {} {:5.2f}% {}".format(
                tool_name,
                format_run_time(time_spent),
                ((time_spent / time_spent_total) * 100),
                draw_bar(toolchain_time_bar_size, (time_spent / time_spent_longest)),
            )
        )

    print(
        "\nperf counter      {}    /  {}     ({} ~        {}):".format(
            colorise(AVG_COLOUR, "average"),
            colorise(MED_COLOUR, "median"),
            colorise(MIN_COLOUR, "min".ljust(11)),
            colorise(MAX_COLOUR, "max"),
        )
    )
    print(
        "  ops executed:  {}     / {}     ({} ~ {})".format(
            colorise(AVG_COLOUR, "{:7.2f}".format(avg(perf_ops))),
            colorise(MED_COLOUR, "{:7.2f}".format(med(perf_ops))),
            colorise("white", f"{min(perf_ops):7.2f}".ljust(11)) if perf_ops else "--",
            colorise("white", f"{max(perf_ops):7.2f}") if perf_ops else "--",
        )
    )
    print(
        "  VM run time:   {}   / {}   ({} ~ {})".format(
            colorise(AVG_COLOUR, format_run_time_us(perf_time_avg)),
            colorise(MED_COLOUR, format_run_time_us(perf_time_med)),
            (
                colorise("white", format_run_time_us(perf_time_min).ljust(11))
                if perf_time
                else "--"
            ),
            colorise("white", format_run_time_us(perf_time_max)) if perf_time else "--",
        )
    )
    print(
        "  VM frequency:  {} / {} ({} ~ {})".format(
            colorise(AVG_COLOUR, format_freq(perf_freq_avg)),
            colorise(MED_COLOUR, format_freq(perf_freq_med)),
            (
                colorise(MIN_COLOUR, format_freq(perf_freq_min).ljust(11))
                if perf_time
                else "--"
            ),
            colorise(MAX_COLOUR, format_freq(perf_freq_max)) if perf_time else "--",
        )
    )

    perf_hit_rates = {}
    for hit_rates in map(lambda x: x[3], perf_stats):
        for opcode, counter in hit_rates.items():
            perf_hit_rates.setdefault(opcode, 0)
            perf_hit_rates[opcode] += counter

    if SHOW_PERFORMANCE_DETAILS:
        total_hits = sum(perf_hit_rates.values())
        perf_hit_rates_srt = sorted(
            perf_hit_rates.items(), key=lambda x: x[1], reverse=True
        )
        highest_share = perf_hit_rates_srt[0][1] if perf_hit_rates_srt else 0

        ihr_bar_size = REPORT_LINE_WIDTH - 35

        if perf_hit_rates:
            print(
                "\ninstruction hit rate (total instructions executed: {})".format(
                    total_hits,
                )
            )
        for i, (
            opcode,
            counter,
        ) in enumerate(perf_hit_rates_srt):
            share_of_total = (counter / total_hits) * 100.0

            fillchar = " "
            op_connecting_char = " "
            cr_connecting_char = " "
            if colored is None:
                fillchar = "–" if (i % 2) else " "
                op_connecting_char = ">" if (i % 2) else " "
                cr_connecting_char = "<" if (i % 2) else " "

            hit_report = "{}{} {:5.2f}%".format(
                (f"{opcode} {op_connecting_char}").ljust(18, fillchar),
                (f"{cr_connecting_char} {counter}").rjust(6, fillchar),
                share_of_total,
            )
            if colored is not None:
                fg = i % 2
                bg = int(not fg)

                colors = (
                    "white",
                    "black",
                )
                fg = colored.fg(colors[fg])
                bg = colored.bg(colors[bg])

                hit_report = fg + bg + hit_report + colored.attr("reset")

            bar = draw_bar(ihr_bar_size, (counter / highest_share))
            print(f"  {hit_report} {bar}")

    perf_op_timers = {}
    for timers in map(lambda x: x[4], perf_stats):
        for opcode, time in timers["ops"].items():
            perf_op_timers.setdefault(opcode, 0)
            perf_op_timers[opcode] += time

    if SHOW_PERFORMANCE_DETAILS:
        total_op_time = sum(perf_op_timers.values())
        perf_op_timers_srt = sorted(
            perf_op_timers.items(), key=lambda x: x[1], reverse=True
        )
        highest_share = perf_op_timers_srt[0][1] if perf_op_timers_srt else 0

        otr_bar_size = REPORT_LINE_WIDTH - 40

        if perf_op_timers:
            print("\ninstruction time averages")
        for i, (
            opcode,
            timer,
        ) in enumerate(perf_op_timers_srt):
            share_of_total = (timer / total_op_time) * 100.0

            fillchar = " "
            op_connecting_char = " "
            cr_connecting_char = " "
            if colored is None:
                fillchar = "–" if (i % 2) else " "
                op_connecting_char = ">" if (i % 2) else " "
                cr_connecting_char = "<" if (i % 2) else " "

            timer_str = format_run_time(datetime.timedelta(microseconds=timer))

            hit_report = "{}{} {:5.2f}%".format(
                (f"{opcode} {op_connecting_char}").ljust(18, fillchar),
                (f"{cr_connecting_char} {timer_str}").rjust(8, fillchar),
                share_of_total,
            )
            if colored is not None:
                fg = i % 2
                bg = int(not fg)

                colors = (
                    "white",
                    "black",
                )
                fg = colored.fg(colors[fg])
                bg = colored.bg(colors[bg])

                hit_report = fg + bg + hit_report + colored.attr("reset")

            bar = draw_bar(otr_bar_size, (timer / highest_share))
            print(f"  {hit_report} {bar}")

    perf_op_impact = {}
    for opcode, timer in perf_op_timers.items():
        counter = perf_hit_rates.get(opcode, 0)
        impact = timer * counter
        perf_op_impact[opcode] = (
            impact,
            counter,
            timer,
        )

    total_op_impact = sum(map(lambda x: x[0], perf_op_impact.values()))
    perf_op_impact = sorted(perf_op_impact.items(), key=lambda x: x[1], reverse=True)
    highest_share = perf_op_impact[0][1][0] if perf_op_impact else 0

    oit_bar_size = REPORT_LINE_WIDTH - (45 + OPS_COUNTER_WIDTH)

    if perf_op_impact:
        print(f"\ninstruction impact (hit rate {MULTIPLICATION_X} average time)")
    for i, (
        opcode,
        (
            impact,
            counter,
            timer,
        ),
    ) in enumerate(perf_op_impact):
        share_of_total = (impact / total_op_impact) * 100.0

        fillchar = " "
        op_connecting_char = " "
        cr_connecting_char = " "
        if colored is None:
            fillchar = "–" if (i % 2) else " "
            op_connecting_char = ">" if (i % 2) else " "
            cr_connecting_char = "<" if (i % 2) else " "

        timer_str = format_run_time(datetime.timedelta(microseconds=timer))

        counter_fmt = f"{{:{OPS_COUNTER_WIDTH}d}}"
        counter_str = counter_fmt.format(counter)
        hit_report = "{}{} {:7.4f}%".format(
            (f"{opcode} {op_connecting_char}").ljust(18, fillchar),
            f"{cr_connecting_char} {counter_str} {MULTIPLICATION_X} {timer_str}",
            share_of_total,
        )
        if colored is not None:
            fg = i % 2
            bg = int(not fg)

            colors = (
                "white",
                "black",
            )
            fg = colored.fg(colors[fg])
            bg = colored.bg(colors[bg])

            hit_report = fg + bg + hit_report + colored.attr("reset")

        bar = draw_bar(oit_bar_size, (impact / highest_share))
        print(f"  {hit_report} {bar}")

    if not SHOW_PERFORMANCE_DETAILS:
        print()
        print("  to show detailed performance report:")
        print("    export SHOW_PERFORMANCE_DETAILS=true")
        print("  before running tests")

    report_suite_totals(suite_run_time, len(cases), success_cases, skip_cases)

    return run_exit_code


if __name__ == "__main__":
    exit(main(sys.argv))

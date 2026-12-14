#!/usr/bin/env bats
# _common/relayed_text.py — the prints of the text an area's sessions relayed: what is kept, for how long, and how much.
#
# A throwaway marks folder (AREA_GUARD_STATE); the prints are made-up numbers, as the module takes any.

load ../_internal/helpers

setup() {
    export AREA_GUARD_STATE="${BATS_TEST_TMPDIR}/marks"
    unset AGENT_PLATFORM_ROOT
}

# probe <python> — run <python> with relayed_text imported as `r`, and `time`; the output is what it prints.
probe() {
    run python3 -I -c "import sys, time
sys.path.insert(0, '${GUARD_ROOT}/_common')
import relayed_text as r
$1"
    [ "${status}" -eq 0 ]
}

@test "relayed text: what an area recorded is read back sorted, and another area's is not in it" {
    probe 'r.record("client", [30, 10, 20, 10]); r.record("company", [99])
print(list(r.load(["client"])), list(r.load(["company"])), list(r.load(["client", "company"])), list(r.load(["other"])))'
    [ "${output}" = "[10, 20, 30] [99] [10, 20, 30, 99] []" ]
}

@test "relayed text: only the numbers are kept, eight bytes each, in the marks folder" {
    probe 'print(r.record("client", range(1000, 1010)))'
    [ "${output}" = "10" ]
    [ "$(cat "${AREA_GUARD_STATE}"/relayed/client/*.q | wc -c)" -eq 80 ]
}

@test "relayed text: a day holds no more than its cap, and the rest of the text is left out" {
    probe 'r.DAY_CAP_PRINTS = 5
print(r.record("client", range(8)), r.record("client", range(100, 103)), len(r.load(["client"])))'
    [ "${output}" = "5 0 5" ]
}

@test "relayed text: a day past the retention is not read and is removed when the area is next recorded" {
    probe 'now = time.time(); old = now - (r.RETAIN_DAYS + 1) * r.DAY_SECONDS; fresh = now - (r.RETAIN_DAYS - 1) * r.DAY_SECONDS
r.record("client", [1], now=old); r.record("client", [2], now=fresh)
print(list(r.load(["client"], now=now)))
r.record("client", [3], now=now)
print(sorted(p.name for p in r.folder_of("client").iterdir()).__len__(), list(r.load(["client"], now=now)))'
    [ "${lines[0]}" = "[2]" ]
    [ "${lines[1]}" = "2 [2, 3]" ]
}

@test "relayed text: a torn last value is left out, not read as a number" {
    probe 'r.record("client", [7, 8])'
    printf 'abc' >> "${AREA_GUARD_STATE}"/relayed/client/*.q
    probe 'print(list(r.load(["client"])))'
    [ "${output}" = "[7, 8]" ]
}

@test "relayed text: an area name cannot lead out of the folder of prints" {
    probe 'r.record("../../escape", [5]); r.record(".hidden", [6])
print(r.folder_of("../../escape").parent == r.guard_places.relayed_folder(), r.folder_of(".hidden").name)'
    [ "${output}" = "True hidden" ]
    [ ! -e "${BATS_TEST_TMPDIR}/escape" ]
}

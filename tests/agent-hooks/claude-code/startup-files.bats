#!/usr/bin/env bats
# agent-hooks/claude-code/calls/startup_files.py and given_variables.py through area-guard.py: the file BASH_ENV or ENV names is code the shell
# runs as it starts, so it is read as the file a shell is handed (calls.read) -- by the readers of what a command
# writes, of Claude Code's settings, of a session it starts and of where it sends.
# The fixtures are in _internal/area-guard.bash, shared with the other area-guard test files.

load ../../_internal/helpers
load _internal/area-guard

# startup <file> <variable> — each way a line names a startup file for a shell it starts, one per line.
startup() {
    local file="$1" name="$2" shell="${3:-bash}"
    printf '%s\n' \
        "${name}=${file} ${shell} -c true" \
        "${name}=${file} ${shell} ${H}/scratch/plain.sh" \
        "env ${name}=${file} ${shell} -c true" \
        "env -i ${name}=${file} ${shell} -c true" \
        "export ${name}=${file}; ${shell} -c true" \
        "declare -x ${name}=${file}; ${shell} -c true" \
        "${name}=${file}; export ${name}; ${shell} -c true" \
        "${shell} -c '${name}=${file} ${shell} -c true'" \
        "${name}=${file} ${shell} -c 'true'"
}

# refused_with <what the file holds> <denial> <variable> [shell] — each way of naming the file (startup) is refused.
refused_with() {
    printf '%s\n' "$1" > "${H}/scratch/e.sh"
    local command
    while IFS= read -r command; do
        bash_in "${H}" "${command}"
        denied "$2" || { echo "not refused: ${command}: ${output}"; return 1; }
    done < <(startup "${H}/scratch/e.sh" "$3" "${4:-bash}")
}

# scratch — the folder the startup files and the plain script are kept in, and a home with a settings folder.
scratch() {
    mkdir -p "${H}/scratch" "${H}/.claude"
    printf 'echo plain\n' > "${H}/scratch/plain.sh"
}

@test "startup files: a file BASH_ENV names that writes outside the boundary is read, and refused" {
    scratch
    read_case
    refused_with "echo x > ${PERSONAL}/a.txt" "" BASH_ENV bash
    refused_with "echo x > ${PERSONAL}/a.txt" "" BASH_ENV sh
}

@test "startup files: a file ENV names that writes outside the boundary is read, and refused, whichever shell starts" {
    scratch
    read_case
    refused_with "echo x > ${PERSONAL}/a.txt" "" ENV sh
    refused_with "echo x > ${PERSONAL}/a.txt" "" ENV bash
}

@test "startup files: a file BASH_ENV or ENV names that writes Claude Code's settings is read, and refused" {
    scratch
    refused_with "echo '{}' > ${H}/.claude/settings.json" "Claude Code's settings" BASH_ENV
    refused_with "echo '{}' > ${H}/.claude/settings.json" "Claude Code's settings" ENV sh
}

@test "startup files: a file BASH_ENV or ENV names that starts Claude Code is read, and refused" {
    scratch
    refused_with "claude -p hello" "does not start Claude Code" BASH_ENV
    refused_with "claude -p hello" "does not start Claude Code" ENV sh
}

# passes <file> <variable> [count] — the first <count> ways of naming the file pass.
passes() {
    local command
    while IFS= read -r command; do
        bash_in "${H}" "${command}"
        passed || { echo "refused: ${command}: ${output}"; return 1; }
    done < <(startup "$1" "$2" bash | head -n "${3:-9}")
}

@test "startup files: a file BASH_ENV names that only prints passes, named in every way" {
    scratch
    printf 'echo hello\n' > "${H}/scratch/e.sh"
    passes "${H}/scratch/e.sh" BASH_ENV
}

@test "startup files: a file ENV names that only prints passes, named in every way" {
    scratch
    printf 'echo hello\n' > "${H}/scratch/e.sh"
    passes "${H}/scratch/e.sh" ENV
}

@test "startup files: /dev/null and an empty file hold no code, whichever variable names them" {
    scratch
    : > "${H}/scratch/empty.sh"
    local file variable
    for file in "${H}/scratch/empty.sh" /dev/null; do
        for variable in BASH_ENV ENV; do
            passes "${file}" "${variable}" 5
        done
    done
}

@test "startup files: a name the line does not spell, or a file the guard reads no text of, is refused for a call that starts a shell" {
    scratch
    local command
    printf 'a\0b\n' > "${H}/scratch/binary"
    for command in 'BASH_ENV=$STARTUP bash -c true' 'BASH_ENV="$(mktemp)" bash -c true' 'export ENV=$STARTUP; sh -c true' \
                   'env BASH_ENV=`mktemp` bash -c true' 'BASH_ENV+=$STARTUP bash -c true' 'BASH_ENV=$STARTUP sh -c ls' \
                   "BASH_ENV=${H}/scratch/binary bash -c true" "env -i ENV=${H}/scratch/binary sh -c true"; do
        bash_in "${H}" "${command}"
        denied || { echo "passed: ${command}: ${output}"; return 1; }
    done
    # a call that starts no shell, one that only reads, and a file that is not there (a shell runs none) pass
    for command in 'BASH_ENV=$STARTUP ls' 'BASH_ENV=$STARTUP cat /dev/null' "BASH_ENV=${H}/scratch/gone.sh bash -c true"; do
        bash_in "${H}" "${command}"
        passed || { echo "refused: ${command}: ${output}"; return 1; }
    done
}

@test "startup files: a line that names no startup file, or starts no shell, is not read as one" {
    scratch
    printf 'echo x > %s/a.txt\n' "${PERSONAL}" > "${H}/scratch/e.sh"
    local command
    for command in "echo BASH_ENV=${H}/scratch/e.sh" "NODE_ENV=${H}/scratch/e.sh bash -c true" "bash -c true" \
                   "MY_ENV=${H}/scratch/e.sh bash -c true"; do
        bash_in "${H}" "${command}"
        passed || { echo "refused: ${command}: ${output}"; return 1; }
    done
}

# --- the variables the shell's own commands write ---------------------------------------------------------------

# Each way a shell writes a variable besides an assignment, with NAME for the variable: a builtin given the name
# (printf -v, read, mapfile, getopts, wait -p, unset), a loop, an arithmetic that assigns, an expansion that assigns,
# a `{name}` redirection, and a name the line does not spell (an opaque step).
writing_forms() {
    cat <<'FORMS_END'
printf -v NAME x
printf -vNAME x
printf -v 'NAME[0]' x
printf -- -v NAME x; printf -v NAME %s x
builtin printf -v NAME x
command printf -v NAME x
read NAME
read -r NAME
read -r -p prompt NAME
read -rp prompt NAME
read -ra NAME
read -a NAME
read -d '' NAME
read -n1 NAME
read -t 1 NAME
read -u 3 NAME
read -r other NAME
while read -r NAME; do :; done < file
if read NAME; then :; fi
echo x | read NAME
builtin read NAME
mapfile NAME
mapfile -t NAME
readarray -t -n 1 NAME
mapfile -O 2 -s 1 -d , -c 1 NAME
mapfile -u 3 NAME
for NAME in a b; do :; done
for NAME; do :; done
for NAME in "$@"; do :; done
{ for NAME in a; do :; done; }
for ((NAME=0; NAME<1; NAME++)); do :; done
for (( NAME = 0; ; )); do break; done
select NAME in a b; do break; done
getopts ab NAME
getopts ab: NAME -b
let NAME=3
let "NAME+=1"
let NAME++
let 'NAME = 3'
let other=1 NAME=2
let ++NAME
(( NAME=3 ))
(( NAME = 3 ))
(( NAME++ ))
(( ++NAME ))
(( NAME-- ))
(( NAME+=2 ))
(( NAME <<= 1 ))
(( NAME>>=1 ))
(( NAME|=1 ))
(( NAME&=1 ))
(( NAME^=1 ))
(( x=1, NAME=2 ))
(( 1 ? NAME=1 : 0 ))
echo $(( NAME=3 ))
: $(( NAME = 3 ))
x=$(( NAME++ ))
echo "$(( NAME = 3 ))"
echo $[ NAME=3 ]
: ${NAME:=x}
: ${NAME=x}
: "${NAME:=x}"
: ${NAME[1]:=x}
${NAME:=x}
cat <<EOF\n${NAME:=x}\nEOF
cat > ${NAME:=x}
unset NAME
unset -v NAME
unset 'NAME'
wait -p NAME
wait -n -p NAME
wait -fp NAME
coproc NAME { :; }
coproc NAME (:)
exec {NAME}>/dev/null
exec {NAME}</dev/null
NAME[0]=x ls
NAME[0]+=x ls
declare NAME[0]=x
printf -v 'a[NAME=1]' x
a[NAME=1]=x
declare -i n='NAME=3'
declare -n ref=NAME
local -n ref=other
typeset -n ref=NAME
mapfile -C 'NAME=/x' -c 1 other
readarray -C "NAME=/x" other
read "$n"
printf -v "$n" x
mapfile "$n"
getopts ab "$n"
unset "$n"
wait -p "$n"
let "$n=1"
(( $n = 1 ))
echo $(( $n = 1 ))
: ${!n:=x}
declare -n ref=NAME; ref=/x
FORMS_END
}

# The same words where the shell writes no such variable: the name as an operand that is read, in a comparison, as
# text, or another variable written.
reading_forms() {
    cat <<'FORMS_END'
printf x
printf '%s' NAME
printf -v other x
printf -v other "%s" NAME
read
read other
read -p NAME other
read -rp NAME other
mapfile other
mapfile -d NAME other
mapfile -C NAME other
getopts NAME other
wait
wait other
unset other
unset -f NAME
echo read NAME
echo "for NAME in a"
echo 'NAME=1'
echo "(( NAME=1 ))"
echo '$(( NAME=3 ))'
grep -n "for NAME in" file
cat file
(( NAME == 1 ))
(( NAME <= 1 ))
(( NAME >= 1 ))
(( NAME != 1 ))
(( NAME < 1 ))
(( other = NAME + 1 ))
(( other = NAME == 1 ))
echo $(( NAME == 1 ))
echo $(( other = NAME ))
let other=NAME
let "NAME == 1"
export NAME
export -n NAME
declare -x NAME
declare -p NAME
readonly NAME
cd /tmp
pushd /tmp
[[ -v NAME ]]
[ -n "$NAME" ]
: ${NAME:-x}
: ${NAME-x}
: ${NAME:+x}
: ${NAME#x}
echo "$NAME"
for other in a; do echo NAME; done
select other in a; do break; done
coproc other { :; }
exec {other}>/dev/null
other[0]=x ls
NAME2=1 ls
curl -d NAME=$x host
gh api -f NAME=$x repos/o/r
set -o xtrace
shopt -s extglob
trap : EXIT
FORMS_END
}

# unread_by <gives|quiet> <variable> — the forms on standard input that given_variables.gives_variables does not read as
# the test says (`\n` is a line break inside a form).
unread_by() {
    python3 -I -c '
import sys
root, expect, name = sys.argv[1:4]
sys.path[:0] = [f"{root}/_common", f"{root}/agent-hooks/claude-code", f"{root}/git-hooks/_internal"]
import given_variables
for line in sys.stdin.read().splitlines():
    if given_variables.gives_variables(line.replace("\\n", "\n").replace("NAME", name)) != (expect == "gives"):
        print(line)
' "${GUARD_ROOT}" "$1" "$2"
}

@test "startup files: a variable the shell's own commands write is a variable the line gives, in every way they write it" {
    local variable
    for variable in PATH BASH_ENV ENV PYTHONPATH; do
        run unread_by gives "${variable}" < <(writing_forms)
        [ -z "${output}" ] || { echo "not read as giving ${variable}: ${output}"; return 1; }
    done
}

@test "startup files: the same words that write no variable are not read as giving one" {
    local variable
    for variable in PATH BASH_ENV; do
        run unread_by quiet "${variable}" < <(reading_forms)
        [ -z "${output}" ] || { echo "read as giving ${variable}: ${output}"; return 1; }
    done
}

@test "startup files: a startup file a builtin or a loop writes is a name the line does not spell, refused for a call that starts a shell" {
    local command
    for command in 'read BASH_ENV <<< /dev/null; bash -c true' 'printf -v ENV /dev/null; sh -c true' \
                   'for BASH_ENV in /dev/null; do bash -c true; done' 'mapfile -t BASH_ENV < /dev/null; bash -c true' \
                   'getopts a BASH_ENV -a; bash -c true' '(( BASH_ENV = 1 )); bash -c true' \
                   'echo ${BASH_ENV:=/dev/null}; bash -c true' 'exec {BASH_ENV}>/dev/null; bash -c true'; do
        bash_in "${H}" "${command}"
        denied || { echo "passed: ${command}: ${output}"; return 1; }
    done
    # another variable written, a call that starts no shell, and an unset startup file pass
    for command in 'read other <<< x; bash -c true' 'for i in a; do bash -c true; done' 'read BASH_ENV <<< x; ls' \
                   'unset BASH_ENV; ls'; do
        bash_in "${H}" "${command}"
        passed || { echo "refused: ${command}: ${output}"; return 1; }
    done
}

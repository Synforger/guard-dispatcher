#!/usr/bin/env bats
# _common/shell_tree.py and _common/shfmt_tree.py — the steps of a Bash command line, read from shfmt's syntax tree.
#
# Each test hands the tree reader one command line and reads back one JSON line per step: its words,
# redirections, here-string, the operator that ends it, how deep it stands, whether it stands inside a
# substitution and its heredocs. The words a test expects for a form where the guard's own reader and
# the tree disagree are the words bash itself handed the program, seen with `set -x` and a function that
# prints its arguments. shfmt is required: without it these tests fail, they are not skipped.

load ../_internal/helpers

TREE="${GUARD_ROOT}/_common/shfmt_tree.py"

setup() {
    command -v shfmt >/dev/null || { echo "shfmt is not installed: brew install shfmt (or the release binary)" >&2; return 1; }
}

# read_line <command> — the tree reader's lines for one command line; it must read the line.
read_line() {
    run python3 "${TREE}" "$1"
    [ "${status}" -eq 0 ]
}
# commands — the words of each step that has words, one step a line, joined by `|`.
commands() { jq -r 'select(.words | length > 0) | .words | join("|")' <<< "${output}"; }
# step <n> <jq filter> — a field of the n-th step (from 1), counting the empty steps too.
step() { sed -n "$1p" <<< "${output}" | jq -c "$2"; }
# shape — each step as `<words>/<ended_by>/<depth>/<in_substitution>`, one a line.
shape() { jq -r '"\(.words | join("|"))/\(.ended_by)/\(.depth)/\(.in_substitution)"' <<< "${output}"; }

# --- the forms where the guard's reader and bash disagree: the tree reads them as bash runs them ----

@test "shell_tree: a heredoc's closing line is no word, before a pipe or not, and its body is the heredoc's" {
    # bash hands args no word, then the one word x.
    read_line $'args <<\'EOF\'\nhello\nEOF'
    [ "$(commands)" = "args" ]
    [ "$(step 1 '.redirects')" = '[["<<","EOF"]]' ]
    [ "$(step 1 '.heredocs')" = '[{"body":"hello\n","quoted":true,"holder":null}]' ]
    read_line $'cat <<\'EOF\' | args x\nhello\nEOF'
    [ "$(commands)" = $'cat\nargs|x' ]
    [ "$(step 1 '.ended_by')" = '"|"' ]
}

@test "shell_tree: a command inside a substitution is one step, ahead of what holds it, and is read once" {
    # bash runs `echo ran >> count.txt` once (count.txt has one line).
    read_line 'X=$(echo ran >> count.txt; echo y); args "$X"; wc -l < count.txt'
    [ "$(shape)" = "$(printf '%s\n' '/(/1/true' 'echo|ran/;/1/true' 'echo|y/;/1/true' '/)/1/true' \
        'X=$(echo ran >> count.txt; echo y)/;/0/false' 'args|$X/;/0/false' 'wc|-l//0/false')" ]
    [ "$(step 2 '.redirects')" = '[[">>","count.txt"]]' ]
    [ "$(step 7 '.redirects')" = '[["<","count.txt"]]' ]
}

@test "shell_tree: a word holding a substitution keeps the quotes inside the substitution, and stays one word" {
    # bash hands args the one word <a b>; then a b c d as one word.
    read_line "d='a b'; args \"\$(printf '<%s>' \"\$d\")\""
    [ "$(commands)" = "$(printf '%s\n' "d=a b" "printf|<%s>|\$d" "args|\$(printf '<%s>' \"\$d\")")" ]
    read_line 'args "a $(echo "b c") d"'
    [ "$(commands)" = $'echo|b c\nargs|a $(echo "b c") d' ]
    [ "$(step 4 '.expands')" = '[false,true]' ]
}

@test "shell_tree: a substitution, a process substitution or arithmetic does not split the word that holds it" {
    # bash hands args 3 words; 2 words (/dev/fd/63 /dev/fd/62); the 1 word gui/1/tail; the 1 word 2.
    read_line 'args x $(echo y) z'
    [ "$(commands)" = $'echo|y\nargs|x|$(echo y)|z' ]
    read_line 'args <(echo a 2>/dev/null) <(echo b)'
    [ "$(commands)" = $'echo|a\necho|b\nargs|<(echo a 2>/dev/null)|<(echo b)' ]
    [ "$(step 2 '.redirects')" = '[[">","/dev/null"]]' ]
    read_line 'args gui/$(echo 1)/tail'
    [ "$(commands)" = $'echo|1\nargs|gui/$(echo 1)/tail' ]
    read_line 'S=1; args $(( $(echo 3) - S ))'
    [ "$(commands)" = $'S=1\necho|3\nargs|$(( $(echo 3) - S ))' ]
}

@test "shell_tree: a function's name is no command; its body is read as if it ran" {
    # bash runs only echo: g is defined, never called.
    read_line 'g() { args in; }; echo defined'
    [ "$(commands)" = $'args|in\necho|defined' ]
    read_line 'function h { rm -rf x; }'
    [ "$(commands)" = "rm|-rf|x" ]
}

@test "shell_tree: \$'...' is read as bash reads it, and a backslash inside double quotes goes where bash takes it" {
    # bash hands args a<TAB>b; then x=$y.
    read_line "args \$'a\\tb' \$'\\x41\\101\\u00e9\\cA'"
    [ "$(step 1 '.words')" = '["args","a\tb","AAé\u0001"]' ]
    read_line 'args "x=\$y" "a\b"'
    [ "$(step 1 '.words')" = '["args","x=$y","a\\b"]' ]
}

@test "shell_tree: a number after a space is an argument, and escaped operators are words" {
    # bash hands args 2 words (--n 30); then 5 words (a ( b ) ;).
    read_line 'args --n 30 > out.txt; cat out.txt'
    [ "$(commands)" = $'args|--n|30\ncat|out.txt' ]
    [ "$(step 1 '.redirects')" = '[[">","out.txt"]]' ]
    read_line 'args a \( b \) \;'
    [ "$(commands)" = "args|a|(|b|)|;" ]
    read_line 'find . \( -name a \) -exec rm {} \;'
    [ "$(commands)" = "find|.|(|-name|a|)|-exec|rm|{}|;" ]
}

@test "shell_tree: the elements of an array list are words of the assignment, not commands" {
    # bash runs only echo.
    read_line $'F=(\nargs\nb\n); echo listed'
    [ "$(commands)" = $'F=(\nargs\nb\n)\necho|listed' ]
    [ "$(step 1 '.expands')" = '[true]' ]
}

# --- each node of the tree -------------------------------------------------------------------------

@test "shell_tree: the operators between commands end the step on their left; & ends a background one" {
    read_line 'a && b || c | d |& e; f & ! g'
    [ "$(shape)" = "$(printf '%s\n' 'a/&&/0/false' 'b/||/0/false' 'c/|/0/false' 'd/|&/0/false' 'e/;/0/false' \
        'f/&/0/false' 'g//0/false')" ]
}

@test "shell_tree: a redirection names its file; one that copies a descriptor is left out; a here-string is its own field" {
    read_line 'cmd 2>&1 >out <in 3<>both >>log <<< "word $x"'
    [ "$(step 1 '.redirects')" = '[[">","out"],["<","in"],["<>","both"],[">>","log"]]' ]
    [ "$(step 1 '.here')" = '"word $x"' ]
}

@test "shell_tree: a heredoc whose delimiter is not quoted is marked so, and a lone cat in a substitution names its holder" {
    read_line $'eval "$(cat <<EOF\nrm -rf $d\nEOF\n)"'
    [ "$(commands)" = $'cat\neval|$(cat <<EOF\nrm -rf $d\nEOF\n)' ]
    [ "$(step 2 '.heredocs')" = '[{"body":"rm -rf $d\n","quoted":false,"holder":["eval","$(cat <<EOF\nrm -rf $d\nEOF\n)"]}]' ]
    read_line $'python3 - <<-\\EOF\n\tprint(1)\n\tEOF'
    [ "$(step 1 '.heredocs[0].quoted')" = "true" ]
}

@test "shell_tree: a subshell is a ( step and a ) step around commands one deeper; a block opens nothing" {
    read_line '( cd a && make ); { rm b; }'
    [ "$(shape)" = "$(printf '%s\n' '/(/1/false' 'cd|a/&&/1/false' 'make/;/1/false' '/)/1/false' '/;/0/false' \
        'rm|b/;/0/false' '//0/false')" ]
}

@test "shell_tree: a compound command's redirections are a step after its body" {
    read_line '( a ) > f | b'
    [ "$(shape)" = "$(printf '%s\n' '/(/1/false' 'a/;/1/false' '/)/1/false' '/|/0/false' 'b//0/false')" ]
    [ "$(step 4 '.redirects')" = '[[">","f"]]' ]
}

@test "shell_tree: if, while and for are their commands; their keywords and a for's header are no steps" {
    read_line 'if test -f a; then rm a; elif b; then c; else d; fi'
    [ "$(commands)" = $'test|-f|a\nrm|a\nb\nc\nd' ]
    read_line 'while read l; do echo "$l"; done < f'
    [ "$(commands)" = $'read|l\necho|$l' ]
    [ "$(step 3 '.redirects')" = '[["<","f"]]' ]
    read_line 'for x in a $(ls d) c; do rm "$x"; done'
    [ "$(commands)" = $'ls|d\nrm|$x' ]
    [ "$(step 2 '.in_substitution')" = "true" ]
}

@test "shell_tree: case reads the substitutions of its word and patterns, then each item's commands" {
    read_line 'case $(uname) in Darwin|$(echo L)) brew x;; *) apt y;; esac'
    [ "$(commands)" = $'uname\necho|L\nbrew|x\napt|y' ]
}

@test "shell_tree: declare, export, local and let are one step each, with their assignments as words" {
    read_line 'export A=1 B "C=$(id -u)"; local -a arr; let x=1+2 y++'
    [ "$(commands)" = "$(printf '%s\n' 'id|-u' 'export|A=1|B|C=$(id -u)' 'local|-a|arr' 'let|x=1+2|y++')" ]
}

@test "shell_tree: arithmetic commands give only their substitutions; [[ ]] is one step of its words" {
    read_line '(( n = $(wc -l < f) + 1 )); [[ -f a && $b == c* || ( ! -d e ) ]]'
    [ "$(step 2 '.words')" = '["wc","-l"]' ]
    [ "$(step 5 '.words')" = '["[[","-f","a","&&","$b","==","c*","||","(","!","-d","e",")","]]"]' ]
    [ "$(commands | wc -l | tr -d ' ')" = "2" ]
    [ "$(step 2 '.redirects')" = '[["<","f"]]' ]
    read_line '[[ ( -n $x ) ]]'
    [ "$(commands)" = '[[|(|-n|$x|)|]]' ]
}

@test "shell_tree: coproc and time stand before the command they run" {
    read_line 'coproc nc -l 80; time -p make all'
    [ "$(commands)" = $'nc|-l|80\nmake|all' ]
}

@test "shell_tree: a parameter expansion stays as written, and a substitution in its default runs ahead" {
    read_line 'echo ${x:-$(pwd)} ${#y} "${z[@]}" ~/a/*.txt'
    [ "$(commands)" = $'pwd\necho|${x:-$(pwd)}|${#y}|${z[@]}|~/a/*.txt' ]
    [ "$(step 4 '.expands')" = '[false,true,true,true,false]' ]
    [ "$(step 4 '.globs')" = '[false,false,false,false,true]' ]
}

@test "shell_tree: quotes come off: single quotes keep everything, double quotes fill in, a bare backslash escapes" {
    read_line "printf '%s \$a' \"b \$c\" d\\ e 'f'\"g\"h"
    [ "$(step 1 '.words')" = '["printf","%s $a","b $c","d e","fgh"]' ]
    [ "$(step 1 '.expands')" = '[false,false,true,false,false]' ]
}

# --- the lines the tree cannot read: each says why, so a caller can refuse them ---------------------

@test "shell_tree: a line bash cannot read, zsh's expansion flags and its split among them, is refused as syntax" {
    # bash refuses both forms as it runs them (a bad substitution): no command of theirs runs.
    local line
    for line in 'x=1; args ${(f)x}' "d='a b'; args \${=d}" 'if then fi' 'echo "open'; do
        run python3 "${TREE}" "${line}"
        [ "${status}" -eq 1 ]
        [ "$(jq -r '.refused' <<< "${output}")" = "syntax" ]
    done
}

@test "shell_tree: a machine without shfmt, and a shfmt that does not answer, are refused each with its own reason" {
    local bare="${BATS_TEST_TMPDIR}/bare" slow="${BATS_TEST_TMPDIR}/slow" python
    python="$(command -v python3)"
    mkdir -p "${bare}" "${slow}"
    run env PATH="${bare}" "${python}" "${TREE}" "ls"
    [ "${status}" -eq 1 ]
    [ "$(jq -r '.refused' <<< "${output}")" = "missing" ]
    printf '#!/bin/sh\nexec sleep 5\n' > "${slow}/shfmt"
    chmod +x "${slow}/shfmt"
    run env PATH="${slow}:${PATH}" "${python}" "${TREE}" "ls"
    [ "${status}" -eq 1 ]
    [ "$(jq -r '.refused' <<< "${output}")" = "timeout" ]
}

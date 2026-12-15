#!/usr/bin/env bats
# agent-hooks/claude-code/programs/ — the table of what each program does with its arguments: one TOML file
# per program, read by registry.py, asked by the readers of the guard instead of lists of names of their own.
#
# Each test works on a copy of the folder, so a file it adds or edits is no file of the real table.

load ../../_internal/helpers

PROGRAMS="${GUARD_ROOT}/agent-hooks/claude-code/programs"

setup() {
    COPY="${BATS_TEST_TMPDIR}/claude-code"
    mkdir -p "${COPY}"
    cp -R "${PROGRAMS}" "${COPY}/programs"
    rm -rf "${COPY}/programs/__pycache__"
}

# ask <python> — the answer of registry.py in the copy.
ask() {
    run python3 -I -c "import sys; sys.path.insert(0, '${COPY}'); from programs import registry as R; $1"
}

@test "programs: the table loads, every row is named, and no name is in two files" {
    ask "rows = R.load(); assert len(rows) > 100; assert all(r.names for r in rows); print(len(rows))"
    [ "${status}" -eq 0 ]
}

@test "programs: a table that is not one of the kinds is refused" {
    printf 'names = ["teleport"]\n\n[[teleports]]\noperand = "all"\n' > "${COPY}/programs/teleport.toml"
    ask "R.load()"
    [ "${status}" -ne 0 ]
    [[ "${output}" == *"teleport.toml: not a kind: teleports"* ]]
}

@test "programs: a file that gives no name, or both kinds of name, is refused" {
    printf '[[reads]]\noperand = "all"\n' > "${COPY}/programs/nameless.toml"
    ask "R.load()"
    [ "${status}" -ne 0 ]
    [[ "${output}" == *"nameless.toml: write \`names\`"* ]]
}

@test "programs: a name two files claim is refused" {
    printf 'names = ["rm"]\n\n[[removes]]\noperand = "all"\n' > "${COPY}/programs/remove.toml"
    ask "R.row('rm')"
    [ "${status}" -ne 0 ]
    [[ "${output}" == *"rm is in two files"* ]]
}

@test "programs: an edited file is read again, and the saved table is never served stale" {
    ask "print(sorted(R.names_with('removes', operand='all')))"
    [ "${status}" -eq 0 ]
    [[ "${output}" == *"'rm'"* ]]
    printf 'names = ["vanish"]\n\n[[removes]]\noperand = "all"\n' > "${COPY}/programs/vanish.toml"
    ask "print(sorted(R.names_with('removes', operand='all')))"
    [ "${status}" -eq 0 ]
    [[ "${output}" == *"'vanish'"* ]]
}

@test "programs: the table answers what the readers ask of it" {
    ask "
assert R.names_with('removes', operand='all') == {'rm', 'srm', 'unlink', 'rmdir', 'shred', 'trash'}
assert R.words_of('find', 'runs_rest', 'option') == {'-exec', '-execdir', '-ok', '-okdir'}
assert R.words_of('timeout', 'runs_rest', 'options_with_value') >= {'-s', '-k'}
assert R.row('gtimeout') is R.row('timeout')
assert R.row('gcp') is R.row('cp') and R.row('gmv') is R.row('mv')
assert R.entries('gcp', 'walks') and R.entries('gmv', 'reads')
assert R.calls_with(['walks'], language='python', descends=True) == {'os.walk', 'os.fwalk', 'shutil.copytree', 'shutil.make_archive'}
assert R.row('nothing-of-the-kind') is None
print('ok')"
    [ "${status}" -eq 0 ]
    [ "${output}" = "ok" ]
}

@test "programs: a long option written as the start of one is written out as getopt_long reads it, and an ambiguous or unknown one stays" {
    ask "
forms = lambda *words: R.long_forms('ln', 'writes', words)
assert forms('--sy', 'a', 'b') == ['--symbolic', 'a', 'b']
assert R.long_forms('gln', 'writes', ['--symb', '--rel']) == ['--symbolic', '--relative']
assert forms('--target=dir', '--no-d', '--no-t') == ['--target-directory=dir', '--no-dereference', '--no-target-directory']
assert forms('--symbolic', '--s', '--no', '--ver', '--zz') == ['--symbolic', '--s', '--no', '--ver', '--zz']
assert forms('--suf', '--sy', '--symbolic') == ['--suffix', '--sy', '--symbolic']
assert forms('-S', '--sy', '-t', '--rel', '-sS', '--rel') == ['-S', '--sy', '-t', '--rel', '-sS', '--rel']
assert forms('-sr', '--', '--sy') == ['-sr', '--', '--sy']
assert R.long_forms('rm', 'writes', ['--sy']) == ['--sy']
print('ok')"
    [ "${status}" -eq 0 ]
    [ "${output}" = "ok" ]
}

@test "programs: the template is a file of the same kinds, and no file begins a kind it does not have" {
    ask "
import tomllib, pathlib
template = tomllib.loads((pathlib.Path(R.FOLDER) / '_template.toml').read_text())
assert set(template) <= set(R.KINDS) | set(R.FIELDS), set(template) - set(R.KINDS) - set(R.FIELDS)
print('ok')"
    [ "${status}" -eq 0 ]
    [ "${output}" = "ok" ]
}

@test "programs: a program that is handed code by an option lists the short options that take a value, for code_options.py to read a bundle" {
    ask "
for name in sorted(R.names_with('code', interpreter=True) | R.names_with('code', shell_option='-c')):
    valued = R.words_of(name, 'code_file', 'options_with_value') | R.words_of(name, 'code', 'options_with_value')
    assert any(len(word) == 2 for word in valued), name
assert {'-W', '-X', '-m'} <= R.words_of('python', 'code_file', 'options_with_value')
assert {'-o', '-O'} <= R.words_of('bash', 'code_file', 'options_with_value')
print('ok')"
    [ "${status}" -eq 0 ]
    [ "${output}" = "ok" ]
}

@test "programs: the programs that only carry text are rows of the table, and git and gh carry it in some subcommands only" {
    ask "
assert R.names_with('carries_text') >= {'echo', 'printf', 'cat', 'grep', 'head', 'tail', 'tr', 'cut', 'wc', 'date', 'basename', 'dirname', 'tabs', 'git', 'gh'}
git = R.words_of('git', 'carries_text', 'subcommands')
assert {'commit', 'tag', 'notes', 'log', 'show'} <= git and not {'grep', 'ls-remote', 'config', 'push', 'fetch', 'clone'} & git
assert R.words_of('git', 'carries_text', 'options_with_value') == {'-C'} and '-c' not in R.words_of('git', 'carries_text', 'options_before')
gh = R.words_of('gh', 'carries_text', 'subcommands')
assert {'pr', 'issue', 'release', 'api'} <= gh and not {'alias', 'extension', 'config', 'codespace', 'repo'} & gh
assert R.words_of('gh', 'carries_text', 'except_words') == {'--'}
print('ok')"
    [ "${status}" -eq 0 ]
    [ "${output}" = "ok" ]
}

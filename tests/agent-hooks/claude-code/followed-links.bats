#!/usr/bin/env bats
# agent-hooks/claude-code/area-guard: a walk that follows the symlinks below its folders reads what they lead to.
# The fixtures are in _internal/area-guard.bash, shared with the area-guard test files.

load ../../_internal/helpers
load _internal/area-guard

# A folder in no area, run over from a session that may read no area.
#   linked/sub/lnk -> the client's folder        chained/a -> hop, hop/b -> the client's folder
#   plain/         no symlink                    outward/lnk -> a folder in no area
links() {
    D="${H}/data"
    mkdir -p "${D}/linked/sub" "${D}/chained" "${D}/hop" "${D}/plain/sub" "${D}/outward" "${D}/elsewhere"
    printf 'x\n' > "${D}/plain/sub/note.txt"
    ln -s "${CASE}" "${D}/linked/sub/lnk"
    ln -s "${D}/hop" "${D}/chained/a"
    ln -s "${CASE}" "${D}/hop/b"
    ln -s "${D}/elsewhere" "${D}/outward/lnk"
    export GUARD_WORK_FOLDER="${PERSONAL}"
}

# all <passed|denied> <command> ... — each command, run from the personal repository, is answered so.
all() {
    local answer="$1" c wrong=0
    shift
    for c in "$@"; do
        bash_in "${PERSONAL}" "${c}"
        "${answer}" || { echo "not ${answer}: ${c}"; wrong=1; }
    done
    [ "${wrong}" -eq 0 ]
}

@test "followed links: a find that follows links reads where they lead" {
    links
    all denied "find ${D}/linked -follow -type f -exec cat {} +" "cd ${D}/linked && find -L . -type f -exec cat {} +" \
        "find -L ${D}/linked -type f -exec cat {} +" "find -L ${D}/linked -type f | xargs cat" \
        "find -L ${D}/chained -type f -exec cat {} +"
    # -H follows a starting point that is a link, and a starting point is read where it leads
    all denied "find -H ${D}/linked/sub/lnk -type f -exec cat {} +"
}

@test "followed links: the names a find that follows links writes out are those below where they lead" {
    links
    all denied "find -L ${D}/linked -type f" "find ${D}/linked -follow" "find -L ${D}/chained"
}

@test "followed links: other programs that follow links read where they lead" {
    links
    all denied "grep -R someword ${D}/linked" "grep -rS someword ${D}/linked" "rg -L someword ${D}/linked" \
        "rg --follow --files ${D}/linked" "cp -r ${D}/linked /tmp/copy" "cp -RL ${D}/linked /tmp/copy" \
        "rsync -aL ${D}/linked/ /tmp/copy" "rsync -ak ${D}/linked/ /tmp/copy" "tar -chf /tmp/a.tar ${D}/linked" \
        "tar chf /tmp/a.tar ${D}/linked" "zip -r /tmp/a.zip ${D}/linked" "diff -r ${D}/linked ${D}/plain"
}

@test "followed links: the names other programs write out through links are those below where they lead" {
    links
    all denied "ls -LR ${D}/linked" "du -aL ${D}/linked" "tree -l ${D}/linked"
}

@test "followed links: a program that keeps links as links reads nothing through them" {
    links
    all passed "find ${D}/linked -type f -exec cat {} +" "find ${D}/linked" "grep -r someword ${D}/linked" \
        "rg someword ${D}/linked" "cp -R ${D}/linked /tmp/copy" "cp -a ${D}/linked /tmp/copy" \
        "rsync -a ${D}/linked/ /tmp/copy" "tar -cf /tmp/a.tar ${D}/linked" "zip -ry /tmp/a.zip ${D}/linked" \
        "diff -r --no-dereference ${D}/linked ${D}/plain" "ls -R ${D}/linked" "du -a ${D}/linked" \
        "tree ${D}/linked"
}

@test "followed links: a folder with no link, or none into an area, is walked as before" {
    links
    all passed "find -L ${D}/plain -type f -exec cat {} +" "find -L ${D}/outward -type f -exec cat {} +" \
        "find ${D}/plain -follow" "grep -R someword ${D}/outward" "cp -r ${D}/plain /tmp/copy" \
        "find -L ${D}/linked -name note.txt" "find -L ${D}/linked -maxdepth 1"
}

@test "followed links: a closed file behind a link is reached" {
    links
    mkdir -p "${H}/vault"
    printf 'key\n' > "${H}/vault/key"
    printf '%s\n' "${H}/vault/key" > "${GUARD_CONFIG_DIR}/closed.txt"
    ln -s "${H}/vault" "${D}/plain/sub/held"
    all denied "grep -R someword ${D}/plain" "find -L ${D}/plain -type f -exec cat {} +"
}

@test "followed links: a walk too deep to look through is refused, naming no folder" {
    links
    local deep="${D}/plain" level
    for level in $(seq 1 70); do deep="${deep}/d"; done
    mkdir -p "${deep}"
    all denied "find -L ${D}/plain -type f -exec cat {} +"
    [[ "${output}" == *"follows symlinks"* && "${output}" != *"${D}"* ]]
    all passed "find ${D}/plain -type f -exec cat {} +"
}

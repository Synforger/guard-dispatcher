#!/usr/bin/env bats
# agent-hooks/claude-code/area-guard: a `make` call hands the guards' variables to the recipes of the makefile it reads, and
# a `docker run` / `exec` / `compose run` (or podman's) runs its command in a container, where the guard's git hooks do not
# reach. A recipe that spells a send is refused with the variables the call sets; a send a container runs is refused
# whatever stands before it. A makefile or a container command that spells no send passes.
# Each call of the hook takes a quarter of a second or more and a test has a limit of seconds, so the tables are split.
# The fixtures are in _internal/area-guard.bash, shared with the other area-guard test files.

load ../../_internal/helpers
load _internal/area-guard

# makefiles — a Makefile whose `push` recipe sends, one in `sub`, one named `other.mk`, and one that sends nowhere.
makefiles() {
    printf 'push:\n\t@git push origin main\n\ntest:\n\t-echo hi\n' > "${PERSONAL}/Makefile"
    mkdir -p "${PERSONAL}/sub"
    printf 'push:\n\tgit push origin main\n' > "${PERSONAL}/sub/Makefile"
    printf 'push:\n\t+git commit -m x && \\\n\t  git push origin main\n' > "${PERSONAL}/other.mk"
}

@test "make: a variable the call hands to the recipe of a send is a send with the variable set" {
    makefiles
    local command
    for command in "make push GUARD_X=1" "GUARD_X=1 make push" "env GUARD_X=1 make push" \
                   "make -f other.mk push GUARD_X=1" "make -C sub push GUARD_X=1" "MAKEFLAGS=GUARD_X=1 make push" \
                   "gmake push HUSKY=0" "make --file=other.mk push GUARD_X=1"; do
        bash_in "${PERSONAL}" "${command}"
        denied "sends with" || { echo "not refused: ${command}"; return 1; }
    done
}

@test "make: a recipe that sets the variable of its own send is refused, with the variable in or out of the call" {
    printf 'push:\n\tGUARD_X=1 git push origin main\n' > "${PERSONAL}/Makefile"
    local command
    for command in "make push" "GUARD_X=1 make push" "make push GUARD_X=1" "bash -c 'make push'" "make -n push"; do
        bash_in "${PERSONAL}" "${command}"
        denied "sends with GUARD_X set" || { echo "not refused: ${command}"; return 1; }
    done
}

@test "make: a makefile whose recipes send nowhere passes with a variable set, and a send passes where no variable is set" {
    makefiles
    printf 'test:\n\t@echo hi\n\tgo test ./...\nlist:\n\tgit log --oneline\n' > "${PERSONAL}/clean.mk"
    local command
    for command in "make -f clean.mk test GUARD_X=1" "GUARD_X=1 make -f clean.mk list" "env GUARD_X=1 make -f clean.mk test" \
                   "make push" "make -C sub push" "make -f other.mk push" "make -f missing.mk push GUARD_X=1" \
                   "make -f clean.mk -n test MAKEFLAGS=GUARD_X=1"; do
        bash_in "${PERSONAL}" "${command}"
        passed || { echo "refused: ${command}"; return 1; }
    done
}

@test "make: a folder with no makefile passes with a variable set" {
    mkdir -p "${PERSONAL}/empty"
    bash_in "${PERSONAL}/empty" "make test GUARD_X=1"
    passed
}

@test "container: a send run in a container is refused whatever stands before it, a variable or none" {
    local command
    for command in "docker run -e GUARD_X=1 img git push" \
                   "docker run -v \"\$PWD\":/w -w /w img git push origin main" \
                   "docker exec c git commit -m x" \
                   "docker compose run svc sh -c 'git push'" \
                   "podman run img git push" \
                   "docker container run --rm img git commit -m x" \
                   "docker run --rm -it --env-file f.env --name n -u 1000 --network host img bash -c 'git add . && git commit -m x'" \
                   "docker run --entrypoint git img push origin main"; do
        bash_in "${PERSONAL}" "${command}"
        denied "git hooks do not reach" || { echo "not refused: ${command}"; return 1; }
    done
}

@test "container: a gh call and the other spellings of the programs that run a command in a container are refused" {
    local command
    for command in "docker run img gh pr create --title t" \
                   "docker exec -it -e A=1 c env B=2 git push" \
                   "docker-compose run --rm svc git push" \
                   "docker compose -f x.yml --project-name p run svc git commit -m x" \
                   "docker --context c run img git push" \
                   "podman exec -u root c sh -lc 'make && git push'" \
                   "bash -c 'docker run img git push'" \
                   "docker run -itv /a:/w img git -C /w push"; do
        bash_in "${PERSONAL}" "${command}"
        denied "git hooks do not reach" || { echo "not refused: ${command}"; return 1; }
    done
}

@test "container: where an option the table does not know hides the image, a send spelled anywhere in the call is refused" {
    local command
    for command in "docker run --not-an-option img git push" "docker run --not-an-option x img sh -c 'git commit -m m'" \
                   "docker run -Z img gh pr create"; do
        bash_in "${PERSONAL}" "${command}"
        denied "git hooks do not reach" || { echo "not refused: ${command}"; return 1; }
    done
    bash_in "${PERSONAL}" "docker run --not-an-option img echo hi"
    passed
}

@test "container: a command that is no send passes, the variable or the words of a send as a value included" {
    local command
    for command in "docker run -e GUARD_X=1 img echo hi" "docker run img git status" "docker run img git log --oneline" \
                   "docker run -e 'M=git push' img echo hi" "docker run img echo git push" \
                   "docker exec c ls -l" "docker compose run svc pytest" "podman run -e GUARD_X=1 img true" \
                   "docker build --build-arg GUARD_X=1 -t x ." "docker compose up -d" "docker ps"; do
        bash_in "${PERSONAL}" "${command}"
        passed || { echo "refused: ${command}"; return 1; }
    done
}

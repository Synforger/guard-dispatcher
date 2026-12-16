# shellcheck shell=bash
# The fixture of the tests of what a command writes into an area while it names an agent's folder: a platform
# with one agent (`handlename`), whose name the company's word list holds, and a session that works in the company's
# repository. Loaded after _internal/area-guard by agent-folder-args.bats and link-targets.bats.

# agent_words — set the platform up inside the shared fixture's home.
#   AGENT  the agent's folder (its name is the listed word)    C  the company's repository, where the session works
#   LINKED a symbolic link to the agent's folder
agent_words() {
    PLATFORM="${H}/platform"
    AGENT="${PLATFORM}/agents/handlename"
    C="${COMPANY_REPO}"
    LINKED="${H}/linked-agent"
    mkdir -p "${AGENT}/_scratch" "${H}/.config/anon-words"
    printf 'agent note\n' > "${AGENT}/_scratch/in.txt"
    printf 'print(1)\n' > "${AGENT}/_scratch/tool.py"
    ln -s "${AGENT}" "${LINKED}"
    printf 'handlename\n' > "${H}/.config/anon-words/master.txt"
    printf 'handlename\n' > "${H}/.config/anon-words/company.txt"
    export ANON_TRUTH_PATH="${H}/.config/anon-words/master.txt"
    export AGENT_PLATFORM_ROOT="${PLATFORM}"
    export GUARD_WORK_FOLDER="${C}"
}

# every <passed|denied> <command> ... — each command, run from the company's repository, is answered so.
every() {
    local answer="$1" command wrong=0
    shift
    for command in "$@"; do
        bash_in "${C}" "${command}"
        "${answer}" || { echo "not ${answer}: ${command}"; wrong=1; }
    done
    [ "${wrong}" -eq 0 ]
}

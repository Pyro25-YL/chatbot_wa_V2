#!/bin/sh
set -eu

ollama serve &
server_pid=$!
init_pid=
trap 'kill "$server_pid" ${init_pid:+"$init_pid"} 2>/dev/null || true' TERM INT

while ! ollama list >/dev/null 2>&1; do
    kill -0 "$server_pid" 2>/dev/null || exit 1
    sleep 1
done

init_model.sh &
init_pid=$!
if ! wait "$init_pid"; then
    kill "$server_pid" 2>/dev/null || true
    wait "$server_pid" || true
    exit 1
fi
init_pid=
wait "$server_pid"

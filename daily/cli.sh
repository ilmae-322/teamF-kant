#!/bin/bash
set -eu
docker run --rm --network "${NET:-none}" -e N8N_DIAGNOSTICS_ENABLED=false -e GENERIC_TIMEZONE=Asia/Seoul -e TZ=Asia/Seoul -e N8N_VERSION_NOTIFICATIONS_ENABLED=false -v commerce_a_n8n:/home/node/.n8n -v "$PWD/n8n/daily-1300.json:/tmp/workflow.json:ro" -v "$PWD/artifacts/clock/cred.json:/tmp/auth.json:ro" n8nio/n8n:stable "$@"

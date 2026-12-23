#!/usr/bin/env bash
# Delete every lab Droplet and the lab SSH key, then show what is left.
set -euo pipefail
doctl compute droplet delete --tag-name latlab --force || true
KEY_ID=$(doctl compute ssh-key list --format ID,Name --no-header | awk '$2=="latlab"{print $1}')
[ -n "$KEY_ID" ] && doctl compute ssh-key delete "$KEY_ID" --force
sleep 5
echo "droplets left:"; doctl compute droplet list --tag-name latlab --format Name --no-header
echo "keys left:"; doctl compute ssh-key list --format Name --no-header | grep -c '^latlab$' || true

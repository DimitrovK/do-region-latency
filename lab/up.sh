#!/usr/bin/env bash
# Create one Droplet per region listed in lab/regions.txt, tagged latlab.
set -euo pipefail
cd "$(dirname "$0")/.."
SIZE=${SIZE:-s-1vcpu-1gb}
IMAGE=${IMAGE:-ubuntu-24-04-x64}
[ -f lab/key ] || ssh-keygen -q -t ed25519 -N '' -C latlab -f lab/key
KEY_ID=$(doctl compute ssh-key list --format ID,Name --no-header | awk '$2=="latlab"{print $1}')
[ -n "$KEY_ID" ] || KEY_ID=$(doctl compute ssh-key import latlab --public-key-file lab/key.pub --format ID --no-header)
while read -r region size; do
  [ -z "$region" ] && continue
  doctl compute droplet create "lat-$region" --region "$region" --size "${size:-$SIZE}" --image "$IMAGE" \
    --ssh-keys "$KEY_ID" --tag-name latlab --user-data-file lab/cloud-init.yaml --format ID --no-header &
done < lab/regions.txt
wait

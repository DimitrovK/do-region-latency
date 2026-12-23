#!/usr/bin/env bash
# Write results/hosts.tsv (name region public_ip) and an ssh_config for the lab Droplets.
set -euo pipefail
cd "$(dirname "$0")/.."
doctl compute droplet list --tag-name latlab --format Name,Region,PublicIPv4,Status --no-header \
  | awk '{print $1"\t"$2"\t"$3"\t"$4}' | sort -k2 > results/hosts.tsv
{
  echo "Host *"
  echo "  User root"
  echo "  IdentityFile $PWD/lab/key"
  echo "  IdentitiesOnly yes"
  echo "  UserKnownHostsFile $PWD/lab/known_hosts"
  echo "  StrictHostKeyChecking accept-new"
  echo "  ConnectTimeout 10"
  echo "  LogLevel ERROR"
  awk -F'\t' '{print "Host "$2"\n  HostName "$3}' results/hosts.tsv
} > lab/ssh_config
cat results/hosts.tsv

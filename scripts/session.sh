#!/bin/sh
set -eu

repo_root=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)

container() {
    sh "$repo_root/scripts/container.sh" "$@"
}

containers=$(container compose ps -q) || {
    printf 'Cannot read the training containers. Run `mise run setup` first.\n' >&2
    exit 1
}

services=
for id in $containers; do
    service=$(container inspect --format '{{.State.Running}} {{index .Config.Labels "com.docker.compose.service"}}' "$id")
    services="${services}
$service"
done
for service in floci floci-ui postgres; do
    printf '%s\n' "$services" | grep -Fx "true $service" >/dev/null ||
        {
            printf 'Service %s is not running. Run `mise run setup` first.\n' "$service" >&2
            exit 1
        }
done

if [ ! -f "$repo_root/.env" ]; then
    printf 'Missing %s/.env. Run `cp .env.example .env` first.\n' "$repo_root" >&2
    exit 1
fi
set -a
. "$repo_root/.env"
set +a

case ":$PATH:" in
    *":$repo_root/scripts/bin:"*) ;;
    *) PATH="$repo_root/scripts/bin:$PATH" ;;
esac
export PATH

printf 'Katas session active: tfw is on PATH, .env is loaded, run `exit` to leave.\n'

exec bash

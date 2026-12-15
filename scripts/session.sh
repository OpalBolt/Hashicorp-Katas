#!/usr/bin/env bash
# Sourced into the learner's shell: source scripts/session.sh from the repo root.

[ -n "${BASH_VERSION:-}" ] || {
    printf 'tfw session needs bash: source scripts/session.sh\n' >&2
    return 1
}

if [ "${BASH_SOURCE[0]}" = "$0" ]; then
    printf 'source this from the repo root: source scripts/session.sh\n' >&2
    exit 1
fi

katas_start() {
    local repo_root containers services id service line key value
    local setup_hint='Run `mise run setup` first.'
    local inspect_format missing
    local -a found=() found_values=()
    local index
    KATAS_AWS_VARS="AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY"
    KATAS_AWS_VARS="$KATAS_AWS_VARS AWS_REGION AWS_ENDPOINT_URL"
    repo_root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
    inspect_format='{{.State.Running}} '
    inspect_format+='{{index .Config.Labels "com.docker.compose.service"}}'

    # shortcut: KATAS_SKIP_GATE skips the container check for tests only, since
    # the test suite has no training containers.
    if [ "${KATAS_SKIP_GATE:-0}" != 1 ]; then
        containers=$(sh "$repo_root/scripts/container.sh" compose ps -q) || {
            printf 'Cannot read the training containers. %s\n' "$setup_hint" >&2
            return 1
        }
        services=
        for id in $containers; do
            service=$(sh "$repo_root/scripts/container.sh" inspect \
                --format "$inspect_format" "$id")
            services="${services}
$service"
        done
        for service in floci floci-ui postgres; do
            printf '%s\n' "$services" | grep -Fx "true $service" >/dev/null || {
                printf 'Service %s is not running. %s\n' "$service" "$setup_hint" >&2
                return 1
            }
        done
    fi

    if [ ! -f "$repo_root/.env" ]; then
        printf 'Missing %s/.env. Run `cp .env.example .env` first.\n' "$repo_root" >&2
        return 1
    fi

    while IFS= read -r line || [ -n "$line" ]; do
        key=${line%%=*}
        [ "$key" != "$line" ] || continue
        case " $KATAS_AWS_VARS " in
            *" $key "*) ;;
            *) continue ;;
        esac
        value=${line#*=}
        case $value in
            \"*\")
                value=${value#\"}
                value=${value%\"}
                ;;
            \'*\')
                value=${value#\'}
                value=${value%\'}
                ;;
        esac
        found+=("$key")
        found_values+=("$value")
    done < "$repo_root/.env"

    missing=
    for key in $KATAS_AWS_VARS; do
        case " ${found[*]} " in
            *" $key "*) ;;
            *) missing="$missing $key" ;;
        esac
    done
    if [ -n "$missing" ]; then
        printf '.env at %s is missing:%s\n' "$repo_root/.env" "$missing" >&2
        return 1
    fi

    # Save the four values once so re-sourcing keeps the learner's originals.
    if [ -z "${KATAS_SESSION_ACTIVE:-}" ]; then
        for key in $KATAS_AWS_VARS; do
            [ -z "${!key+x}" ] || {
                printf -v "KATAS_SAVED_$key" '%s' "${!key}"
                case "$(declare -p "$key")" in
                    declare\ -x*) printf -v "KATAS_SAVED_${key}_X" '%s' 1 ;;
                esac
            }
        done
        KATAS_SESSION_ACTIVE=1
    fi

    for index in "${!found[@]}"; do
        export "${found[index]}=${found_values[index]}"
    done

    KATAS_SESSION_BIN=$repo_root/scripts/bin
    case ":$PATH:" in
        *":$KATAS_SESSION_BIN:"*) ;;
        *) PATH="$KATAS_SESSION_BIN:$PATH" ;;
    esac
    export PATH

    katas-off() {
        local key saved exported bin=$KATAS_SESSION_BIN
        for key in $KATAS_AWS_VARS; do
            saved="KATAS_SAVED_$key"
            exported="KATAS_SAVED_${key}_X"
            if [ -z "${!saved+x}" ]; then
                unset "$key"
            elif [ -n "${!exported:-}" ]; then
                export "$key=${!saved}"
            else
                # declare +x inside a function would localize the variable.
                export -n "$key=${!saved}"
            fi
            unset "$saved" "$exported"
        done
        case ":$PATH:" in
            *":$bin:"*)
                PATH=":$PATH:"
                PATH=${PATH//":$bin:"/:}
                PATH=${PATH#:}
                PATH=${PATH%:}
                export PATH
                ;;
        esac
        unset KATAS_SESSION_BIN KATAS_SESSION_ACTIVE KATAS_AWS_VARS
        printf 'katas session off\n'
        unset -f katas-off
    }

    printf 'Katas session active in this shell: tfw is on PATH, .env is loaded.\n'
    printf 'Run `katas-off` to deactivate.\n'
}

katas_start || {
    unset -f katas_start
    [ -z "${KATAS_SESSION_ACTIVE:-}" ] && unset KATAS_AWS_VARS
    return 1
}
unset -f katas_start

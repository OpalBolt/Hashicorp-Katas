#!/usr/bin/env bash
# Sourced into the learner's shell: source scripts/session.sh from the repo root.

katas_shell=
if [ -n "${BASH_VERSION:-}" ]; then
    katas_shell=bash
elif [ -n "${ZSH_VERSION:-}" ]; then
    katas_shell=zsh
fi
if [ -z "$katas_shell" ]; then
    printf 'tfw session needs bash or zsh: source scripts/session.sh\n' >&2
    # return keeps a shell that sourced this alive; exit covers the executed case.
    # shellcheck disable=SC2317
    return 1 2>/dev/null || exit 1
fi

# Both shells parse the whole file, so shell-specific syntax stays inside eval.
katas_source_file=
katas_executed=0
case $katas_shell in
    bash)
        eval 'katas_source_file=${BASH_SOURCE[0]}'
        eval '[ "$0" = "$katas_source_file" ] && katas_executed=1'
        ;;
    zsh)
        eval 'katas_source_file=${(%):-%x}'
        eval 'case $ZSH_EVAL_CONTEXT in *:file*) ;; *) katas_executed=1 ;; esac'
        ;;
esac
if [ "$katas_executed" = 1 ]; then
    printf 'source this from the repo root: source scripts/session.sh\n' >&2
    exit 1
fi
unset katas_executed

# Reads .env, then saves the four current AWS values and exports the .env ones.
# .env values and environment values never reach an eval string: only the four
# script-owned variable names are ever eval-indirected.
katas_apply_env() {
    local line key value missing seen=''
    local access_key='' secret_key='' region='' endpoint=''
    local exported
    while IFS= read -r line || [ -n "$line" ]; do
        line=${line#"${line%%[![:space:]]*}"}
        case $line in ''|'#'*) continue ;; esac
        line=${line#export[[:space:]]}
        line=${line#"${line%%[![:space:]]*}"}
        line=${line%"${line##*[![:space:]]}"}
        key=${line%%=*}
        [ "$key" != "$line" ] || continue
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
        case $key in
            AWS_ACCESS_KEY_ID) access_key=$value ;;
            AWS_SECRET_ACCESS_KEY) secret_key=$value ;;
            AWS_REGION) region=$value ;;
            AWS_ENDPOINT_URL) endpoint=$value ;;
            *) continue ;;
        esac
        seen="$seen $key"
    done < "$1/.env"

    missing=
    for key in AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_REGION AWS_ENDPOINT_URL; do
        case " $seen " in
            *" $key "*) ;;
            *) missing="$missing $key" ;;
        esac
    done
    if [ -n "$missing" ]; then
        printf '.env at %s/.env is missing:%s\n' "$1" "$missing" >&2
        return 1
    fi

    # Save the four values once so re-sourcing keeps the learner's originals.
    if [ -z "${KATAS_SESSION_ACTIVE:-}" ]; then
        for key in AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_REGION AWS_ENDPOINT_URL; do
            eval "[ -n \"\${$key+x}\" ]" || continue
            eval "value=\${$key}"
            eval "KATAS_SAVED_$key=\$value"
            exported=
            case $katas_shell in
                bash) eval 'case "$(declare -p "$key")" in declare\ -x*) exported=1 ;; esac' ;;
                zsh) eval 'case ${(tP)key} in *export*) exported=1 ;; esac' ;;
            esac
            [ -z "$exported" ] || eval "KATAS_SAVED_${key}_X=1"
        done
        KATAS_SESSION_ACTIVE=1
    fi

    export "AWS_ACCESS_KEY_ID=$access_key" "AWS_SECRET_ACCESS_KEY=$secret_key"
    export "AWS_REGION=$region" "AWS_ENDPOINT_URL=$endpoint"
}

katas_start() {
    local repo_root containers services id service
    local setup_hint='Run `mise run setup` first.'
    local inspect_format
    if [ "$katas_shell" = zsh ]; then
        eval 'repo_root=${katas_source_file:a:h:h}'
    else
        repo_root=$(cd -- "$(dirname -- "$katas_source_file")/.." && pwd)
    fi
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
        while IFS= read -r id; do
            [ -n "$id" ] || continue
            service=$(sh "$repo_root/scripts/container.sh" inspect \
                --format "$inspect_format" "$id")
            services="${services}
$service"
        done <<KATAS_CONTAINERS
$containers
KATAS_CONTAINERS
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

    katas_apply_env "$repo_root" || return 1

    KATAS_SESSION_BIN=$repo_root/scripts/bin
    case ":$PATH:" in
        *":$KATAS_SESSION_BIN:"*) ;;
        *) PATH="$KATAS_SESSION_BIN:$PATH" ;;
    esac
    export PATH

    katas-off() {
        local key value exported bin=$KATAS_SESSION_BIN
        for key in AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_REGION AWS_ENDPOINT_URL; do
            if eval "[ -z \"\${KATAS_SAVED_$key+x}\" ]"; then
                unset "$key"
            else
                eval "value=\${KATAS_SAVED_$key}"
                eval "exported=\${KATAS_SAVED_${key}_X:-}"
                if [ -n "$exported" ]; then
                    export "$key=$value"
                else
                    case $katas_shell in
                        bash) eval 'export -n "$key=$value"' ;;
                        zsh) eval 'typeset -g +x "$key=$value"' ;;
                    esac
                fi
            fi
            unset "KATAS_SAVED_$key" "KATAS_SAVED_${key}_X"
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
        unset KATAS_SESSION_BIN KATAS_SESSION_ACTIVE katas_shell
        printf 'katas session off\n'
        unset -f katas-off
    }

    printf 'Katas session active in this shell: tfw is on PATH, .env is loaded.\n'
    printf 'Run `katas-off` to deactivate.\n'
}

katas_start || {
    unset -f katas_start katas_apply_env
    unset katas_source_file
    [ -z "${KATAS_SESSION_ACTIVE:-}" ] && unset katas_shell
    return 1
}
unset -f katas_start katas_apply_env
unset katas_source_file

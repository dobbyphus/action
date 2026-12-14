#!/bin/bash
set -uo pipefail

ACTION_PATH="${ACTION_PATH:-.}"
PROMPT_PATH="${PROMPT_PATH:-.github/prompts}"
NATIVE_DIR="${DOBBYPHUS_NATIVE_DIR:-}"

is_truthy() {
  local value="${1:-}"
  local lowered
  lowered=$(printf '%s' "$value" | tr '[:upper:]' '[:lower:]')
  [[ "$lowered" == "true" ]] || [[ "$value" == "1" ]]
}

should_print_logs() {
  is_truthy "${OPENCODE_PRINT_LOGS:-false}" \
    || is_truthy "${RUNNER_DEBUG:-}" \
    || is_truthy "${ACTIONS_STEP_DEBUG:-false}" \
    || is_truthy "${ACTIONS_RUNNER_DEBUG:-false}"
}

VARS_SCRIPT="$ACTION_PATH/scripts/vars.py"
PROMPT_SCRIPT="$ACTION_PATH/scripts/prompt.py"
SUBSTITUTE_SCRIPT="$ACTION_PATH/scripts/substitute.py"

VARS=$("$VARS_SCRIPT" "$ACTION_PATH" "$PROMPT_PATH" "${PROMPT_VARS:-}")

PROMPT_APPEND=""
for base in github_env comment_formatting file_changes; do
  BASE_FILE="$ACTION_PATH/prompts/base/${base}.md"
  if [[ -f "$BASE_FILE" ]]; then
    CONTENT=$("$SUBSTITUTE_SCRIPT" "$VARS" < "$BASE_FILE")
    PROMPT_APPEND="${PROMPT_APPEND}${CONTENT}"$'\n\n'
  fi
done

OMO_FILE=""
if [[ -n "$NATIVE_DIR" ]]; then
  export OPENCODE_CONFIG_DIR="$NATIVE_DIR/.config/opencode"
  export XDG_DATA_HOME="$NATIVE_DIR/.local/share"
elif [[ "${OH_MY_OPENCODE_VERSION:-}" =~ ^v?([0-9]+)(\.|$) ]] && (( BASH_REMATCH[1] >= 5 )); then
  python3 "$ACTION_PATH/scripts/omo_config.py" "$PROMPT_APPEND" || exit 1
else
  OMO_FILE="$HOME/.config/opencode/oh-my-openagent.json"
  OPENCODE_FILE="$HOME/.config/opencode/opencode.json"
  if [[ -f "$HOME/.config/opencode/dobbyphus-plugins.json" ]]; then
    OPENCODE_FILE="$HOME/.config/opencode/dobbyphus-plugins.json"
  fi
  OMO_PACKAGE=""
  if [[ -f "$OPENCODE_FILE" ]]; then
    OMO_PACKAGE=$(jq -r '
      [.plugin[]? | select(type == "string") | split("@")[0]]
      | if index("oh-my-openagent") then "oh-my-openagent"
        elif index("oh-my-opencode") then "oh-my-opencode"
        else empty end
    ' "$OPENCODE_FILE")
  fi
  if [[ "$OMO_PACKAGE" == "oh-my-opencode" ]]; then
    OMO_FILE="$HOME/.config/opencode/oh-my-opencode.json"
  elif [[ -z "$OMO_PACKAGE" && ! -f "$OMO_FILE" \
    && -f "$HOME/.config/opencode/oh-my-opencode.json" ]]; then
    OMO_FILE="$HOME/.config/opencode/oh-my-opencode.json"
  fi
fi

if [[ -n "$PROMPT_APPEND" ]]; then
  if [[ -f "$OMO_FILE" ]]; then
    OMO_DIR=$(dirname "$OMO_FILE")
    REFREEZE=false
    if [[ -n "${DOBBYPHUS_RUNTIME_DIR:-}" && ! -w "$OMO_DIR" ]]; then
      chmod u+w "$OMO_DIR" "$OMO_FILE" || exit 1
      REFREEZE=true
    fi
    APPEND_STATUS=0
    jq --arg append "$PROMPT_APPEND" \
      '.agents.sisyphus = ((.agents.sisyphus // {}) + {prompt_append: $append})' \
      "$OMO_FILE" > "${OMO_FILE}.tmp" && mv "${OMO_FILE}.tmp" "$OMO_FILE" || APPEND_STATUS=$?
    (( APPEND_STATUS == 0 )) || rm -f "${OMO_FILE}.tmp"
    if [[ "$REFREEZE" == "true" ]]; then
      chmod a-w "$OMO_DIR" "$OMO_FILE" || exit 1
    fi
    (( APPEND_STATUS == 0 )) || exit "$APPEND_STATUS"
  fi
fi

if [[ -f "$OMO_FILE" ]]; then
  jq -r '
    .agents.sisyphus
    | select(type == "object" and (.model | type == "string"))
    | (.model | split("/")) as $model
    | "Runtime config: agent=sisyphus provider=\($model[0]) model=\($model[1:] | join("/")) variant=\(.variant // "default")"
  ' "$OMO_FILE"
fi

if [[ -n "${PROMPT:-}" ]]; then
  TEMPLATE=$("$PROMPT_SCRIPT" --prompt "$PROMPT")
else
  TEMPLATE=$("$PROMPT_SCRIPT" "$ACTION_PATH" "$PROMPT_PATH" "${MODE:-}")
fi

# Prepend mode-specific keywords to trigger oh-my-opencode modes
KEYWORDS=""
if [[ "${MODE:-}" == "agent" ]]; then
  KEYWORDS="${AGENT_KEYWORDS:-}"
elif [[ "${MODE:-}" == "review" ]]; then
  KEYWORDS="${REVIEW_KEYWORDS:-}"
fi

if [[ -n "$NATIVE_DIR" ]]; then
  # Without Sisyphus there is no prompt_append hook.
  TEMPLATE="${PROMPT_APPEND}${TEMPLATE}"
elif [[ -n "$KEYWORDS" ]]; then
  KEYWORDS=$("$SUBSTITUTE_SCRIPT" "$VARS" <<< "$KEYWORDS")
  TEMPLATE="${KEYWORDS}"$'\n'"${TEMPLATE}"
fi

FINAL=$("$SUBSTITUTE_SCRIPT" "$VARS" <<< "$TEMPLATE")
FORMAT_SCRIPT="$ACTION_PATH/scripts/format_output.py"
PRINT_LOGS=false
RUN_LOG="$(mktemp -t dobbyphus-run.XXXXXX)"

provider_error_summary() {
  local log_file="$1"

  if grep -Eiq 'credit balance|insufficient[_ ]quota' "$log_file"; then
    printf '%s\n' 'LLM provider quota or credit check failed.'
    return 0
  fi

  if grep -Eiq 'invalid x-api-key|incorrect api key|api key[^[:cntrl:]]*invalid' "$log_file"; then
    printf '%s\n' 'LLM provider API key authentication failed.'
    return 0
  fi

  return 1
}

if should_print_logs; then
  export OPENCODE_PRINT_LOGS=true
  PRINT_LOGS=true
fi

if [[ "${FORMAT_OUTPUT:-true}" == "true" ]] && [[ "${GITHUB_ACTIONS:-}" == "true" ]] && [[ -f "$FORMAT_SCRIPT" ]]; then
  RUN_CMD=(python3 "$FORMAT_SCRIPT" "$FINAL")
else
  RUN_CMD=(opencode run)
  [[ -z "$NATIVE_DIR" ]] || RUN_CMD+=(--standalone)
  [[ "$PRINT_LOGS" != "true" ]] || RUN_CMD+=(--print-logs)
  RUN_CMD+=("$FINAL")
fi

# A pipeline, unlike a process substitution, waits for tee to finish
# writing RUN_LOG before provider_error_summary reads it. It also waits
# for any descendant still holding the agent's stderr.
set +e
exec 3>&1
"${RUN_CMD[@]}" 2>&1 >&3 3>&- | tee "$RUN_LOG" >&2 3>&-
EXIT_CODE=${PIPESTATUS[0]}
exec 3>&-
set -e

ERROR_SUMMARY=""
if ERROR_SUMMARY=$(provider_error_summary "$RUN_LOG"); then
  jq -n --arg summary "$ERROR_SUMMARY" \
    '{error_summary: $summary, failed: true}' > .dobbyphus-state.json
  if [[ $EXIT_CODE -eq 0 ]]; then
    EXIT_CODE=1
  fi
fi

rm -f "$RUN_LOG"

if [[ "$PRINT_LOGS" == "true" && -z "$NATIVE_DIR" ]]; then
  OMO_LOG_FILE="$(python3 -c 'import tempfile; print(tempfile.gettempdir() + "/oh-my-opencode.log")')"
  if [[ -f "$OMO_LOG_FILE" ]]; then
    if [[ "${GITHUB_ACTIONS:-}" == "true" ]]; then
      echo "::group::oh-my-opencode internal log"
    fi
    cat "$OMO_LOG_FILE"
    if [[ "${GITHUB_ACTIONS:-}" == "true" ]]; then
      echo "::endgroup::"
    fi
  fi
fi

if [[ $EXIT_CODE -ne 0 ]]; then
  if [[ -f .dobbyphus-state.json ]]; then
    jq '. + {failed: true}' .dobbyphus-state.json > .dobbyphus-state.tmp \
      && mv .dobbyphus-state.tmp .dobbyphus-state.json
  fi
fi

exit "$EXIT_CODE"

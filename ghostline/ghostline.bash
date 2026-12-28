# Ghostline <-> ble.sh glue. Printed by `ghostline init bash`.

__ghostline_session=$$-$RANDOM$RANDOM
__ghostline_reply=
__ghostline_cmd=

# Send one request to the background process; the answer lands in __ghostline_reply.
# Uses only bash builtins, so nothing is launched per keypress.
__ghostline_ask() {
  __ghostline_reply=
  local port token fd
  { read -r port token < "$__ghostline_addr"; } 2>/dev/null || return 1
  { exec {fd}<>"/dev/tcp/127.0.0.1/$port"; } 2>/dev/null || return 1
  printf '%s\0' "$token" "$@" >&"$fd" 2>/dev/null
  IFS= read -r -d '' -t 0.1 __ghostline_reply <&"$fd"
  local status=$?
  exec {fd}>&-
  return "$status"
}

__ghostline_preexec() {
  __ghostline_cmd=$1 __ghostline_cwd=$PWD __ghostline_t0=${EPOCHREALTIME/[.,]/}
}

__ghostline_postexec() {
  local code=$?
  [[ $__ghostline_cmd ]] || return 0
  local ms=$(((${EPOCHREALTIME/[.,]/} - __ghostline_t0) / 1000))
  __ghostline_ask log "$__ghostline_session" "$__ghostline_cwd" "$code" "$ms" "$__ghostline_cmd"
  __ghostline_cmd=
  return 0
}

__ghostline_setup() {
  # Suggest the best command for what is typed so far (possibly nothing).
  function ble/complete/auto-complete/source:ghostline {
    ((_ble_edit_ind == ${#_ble_edit_str})) || return 1
    __ghostline_ask predict "$__ghostline_session" "$PWD" "$_ble_edit_str" || return 1
    local full=$__ghostline_reply
    [[ $full && $full != "$_ble_edit_str" ]] || return 1
    ble/complete/auto-complete/enter h 0 "${full:${#_ble_edit_str}}" '' "$full"
  }

  # ble.sh only suggests after you type something; this covers the empty prompt.
  function ble/complete/ghostline-empty.idle {
    ble/util/idle.wait-user-input
    [[ ! $_ble_edit_str && ! $_ble_edit_mark_active ]] || return 0
    [[ $_ble_decode_keymap == emacs || $_ble_decode_keymap == vi_imap ]] || return 0
    [[ $_ble_decode_widget_last != ble/widget/auto_complete/cancel ]] || return 0  # you dismissed it
    ble/complete/auto-complete/source:ghostline
    return 0
  }
  ble/util/idle.push-background ble/complete/ghostline-empty.idle

  # Replaces ble.sh's own history source, which knows nothing about the secret filter.
  # "syntax" (file names, options) is the fallback when Ghostline has no guess.
  _ble_complete_auto_source=(ghostline syntax)

  ble-face auto_complete="${GHOSTLINE_COLOR:-fg=243}"  # faint grey text, no background
}

# In the Ghostline app, name the tab after the folder, or the command while one runs.
__ghostline_title() { printf '\e]0;%s\a' "${1//[[:cntrl:]]/ }" >/dev/tty; }
__ghostline_title_prompt() {
  local name=${PWD##*/}
  [[ $PWD == "$HOME" ]] && name='~'
  __ghostline_title "${name:-/}"
}
__ghostline_title_run() { __ghostline_title "${1:0:60}"; }

# Show "repo (branch)" at the start of the prompt when inside a git repository.
# Reads git's own files with bash builtins, so no git process runs at each prompt.
# Set GHOSTLINE_REPO=0 in ~/.bashrc, before the ghostline block, to turn it off.
__ghostline_find_repo() {
  __ghostline_repo= __ghostline_branch=
  local dir=$PWD git head
  while [[ ! -e $dir/.git ]]; do
    [[ $dir == */* ]] || return 0
    dir=${dir%/*}
  done
  git=$dir/.git
  if [[ -f $git ]]; then  # worktrees and submodules keep a pointer file instead of a folder
    { IFS= read -r git < "$git"; } 2>/dev/null
    git=${git#gitdir: }
    [[ $git == /* ]] || git=$dir/$git
  fi
  { IFS= read -r head < "$git/HEAD"; } 2>/dev/null
  [[ $head ]] || return 0
  if [[ $head == "ref: "* ]]; then
    head=${head#ref: }
    head=${head#refs/heads/}
  else
    head=${head:0:7}  # not on a branch: show the short commit id
  fi
  dir=${dir##*/}
  __ghostline_repo="${dir//[[:cntrl:]]/?} "
  __ghostline_branch="(${head//[[:cntrl:]]/?}) "
}
__ghostline_repo_prompt() {
  __ghostline_find_repo
  # Added in front of whatever prompt is set, and again if something replaces it.
  [[ $PS1 == *__ghostline_repo* ]] ||
    PS1='\[\e[1;36m\]${__ghostline_repo}\[\e[0;35m\]${__ghostline_branch}\[\e[0m\]'$PS1
}

if [[ ${BLE_VERSION-} ]]; then
  ble/util/import/eval-after-load core-complete __ghostline_setup
  blehook PREEXEC!=__ghostline_preexec
  blehook POSTEXEC!=__ghostline_postexec
  [[ ${GHOSTLINE_REPO-1} == 0 ]] || blehook PRECMD!=__ghostline_repo_prompt
  if [[ ${TERM_PROGRAM-} == Ghostline ]]; then
    blehook PRECMD!=__ghostline_title_prompt
    blehook PREEXEC!=__ghostline_title_run
  fi
elif [[ $- == *i* ]]; then
  echo "ghostline: ble.sh is not loaded, so there is no ghost text. Load it earlier in ~/.bashrc." >&2
fi

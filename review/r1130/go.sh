#!/usr/bin/env bash
# 査読r1130を起動する: スナップショットを出し直し、3本を別プロセスで切り離して走らせる。
# 使い方: bash review/r1130/go.sh <opus|carbon|argon|snap>
set -u
cd "/c/Users/naota/Documents/hard pancakes motor driver/固いパンケーキ"
D=review/r1130
case "$1" in
  snap)   bash $D/snap.sh > $D/snap.log 2>&1 ;;
  # claude-run.sh は --settings を渡せないので直接叩く（ultracode は過去に claude-ds で使っていた設定キー）
  opus)   export MSYS_NO_PATHCONV=1 DELEGATE_NESTED=1
          env -u ANTHROPIC_API_KEY claude -p "$(cat $D/prompt_opus${P2:-}.md)" --model claude-opus-5-5 --effort max \
            --settings '{"ultracode":true}' --dangerously-skip-permissions --add-dir "$(cygpath -m "$PWD")" \
            < /dev/null > $D/log_opus.log 2>&1
          echo "=== CODEX DONE (exit $?) model=claude-opus-5-5 effort=max ultracode ===" >> $D/log_opus.log ;;
  carbon) : > $D/log_carbon.log; bash ~/bin/agy-run.sh -m gemini-4-carbon-high -C . -f $D/prompt_carbon${P2:-}.md -o $D/log_carbon.log ;;
  argon)  bash ~/bin/agy-run.sh -m gemini-4-argon-high -C . -f $D/prompt_argon.md -o $D/log_argon.log ;;
esac

#!/usr/bin/env bash
# Параллельный перевод новых строк через MiniMax M3.1 Flash.
# Чанки режутся на N шардов, каждый шард гоняет свой аккаунт mm.
#
#   ./run_translate_parallel.sh quests_new 14
#
# Состояние каждого воркера — свой файл work/mm_state_<src>_w<акк>_<шард>.json,
# поэтому воркеры не мешают друг другу. Сборка всех состояний — merge_states.py.
set -u
cd "$(dirname "$0")"

SRC="${1:-quests_new}"
SHARDS="${2:-14}"
ACCOUNTS=(1 2 3 4 5 7 6)
LOG_DIR="work/mm_logs"
mkdir -p "$LOG_DIR"

SEED="work/mm_seed_${SRC}.json"
STATE="work/mm_state_${SRC}.json"
if [ ! -f "$SEED" ]; then
  # сид = текущее общее состояние, чтобы воркеры не переделывали готовое
  if [ -f "$STATE" ]; then
    cp "$STATE" "$SEED"
  else
    printf '{"done": {}, "failed": []}' > "$SEED"
  fi
fi

echo "=== параллельный перевод: $SRC | шардов $SHARDS | аккаунты ${ACCOUNTS[*]} ==="
START=$(date +%s)
PIDS=()
for k in $(seq 0 $((SHARDS - 1))); do
  acct="${ACCOUNTS[$((k % ${#ACCOUNTS[@]}))]}"
  python3 translate_via_mcode.py \
    --source "$SRC" --limit 0 \
    --chunk-chars 16000 --chunk-items 100 --new-session-every 25 \
    --shards "$SHARDS" --shard "$k" --account "$acct" \
    --state-file "work/mm_state_${SRC}_w${acct}_${k}.json" \
    --seed-file "$SEED" \
    > "$LOG_DIR/parallel_${SRC}_w${acct}_${k}.log" 2>&1 &
  PIDS+=("$!")
done
echo "  запущено воркеров: ${#PIDS[@]}"

FAIL=0
for pid in "${PIDS[@]}"; do
  wait "$pid" || FAIL=1
done

END=$(date +%s)
echo "=== $SRC завершён за $((END - START)) с (код $FAIL) ==="

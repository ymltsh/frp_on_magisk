#!/system/bin/sh
# Magisk late_start is already asynchronous. Keep the lock until our client exits.
MODDIR=${0%/*}
[ "$MODDIR" != "$0" ] || MODDIR=.
cd "$MODDIR" || exit 1
umask 077
. ./common.sh

record() {
  # Only a bounded, module-generated status. Never log client output or TOML.
  printf '%s %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$1" > .status.new &&
    mv -f .status.new .status
}

enabled() {
  [ ! -e disable ] && [ ! -e remove ]
}

exec 9>.service.lock
flock -n 9 || exit 0
rm -f .client.pid
enabled || exit 0
if ! check_config; then
  record "$result"
  exit 0
fi

record "等待系统启动"
remaining=60
while [ "$(getprop sys.boot_completed)" != 1 ]; do
  enabled || exit 0
  if [ "$remaining" -eq 0 ]; then
    record "等待系统启动超时"
    exit 1
  fi
  sleep 2
  remaining=$((remaining - 1))
done
enabled || exit 0
./frpc -c "$CONFIG" </dev/null >/dev/null 2>&1 &
client=$!
printf '%s\n' "$client" > .client.pid
record "已启动客户端进程 PID $client"
wait "$client"
code=$?
rm -f .client.pid
record "客户端已退出，退出码 $code"
exit "$code"

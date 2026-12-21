#!/system/bin/sh
# Read-only diagnostics. A running process is not proof of server connectivity.
MODDIR=${0%/*}
[ "$MODDIR" != "$0" ] || MODDIR=.
cd "$MODDIR" || exit 1
umask 077
. ./common.sh

echo "frp on Magisk"
printf '配置文件：%s/%s\n' "$(pwd)" "$CONFIG"
pid=
if [ -f .client.pid ]; then
  read -r pid < .client.pid
fi
case "$pid" in
  ''|*[!0-9]*) pid= ;;
esac
if [ -n "$pid" ] && [ "/proc/$pid/exe" -ef ./frpc ]; then
  echo "进程运行中（PID $pid），未检测服务器连接"
else
  echo "客户端未运行"
fi
[ ! -f .status ] || cat .status
[ ! -f config/frpc.v1.toml ] || echo "旧配置备份：config/frpc.v1.toml"
check_config
rc=$?
echo "$result"
exit "$rc"

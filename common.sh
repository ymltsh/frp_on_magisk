# Both callers run with the module directory as their working directory.
CONFIG=config/frpc.toml

check_config() {
  if [ -L config ] || [ -L "$CONFIG" ]; then
    result="配置目录或文件不能是符号链接"
  elif [ ! -f "$CONFIG" ]; then
    result="未配置，请创建 $CONFIG"
  elif [ ! -s "$CONFIG" ] || ! grep -q '^[[:space:]]*[^#[:space:]]' "$CONFIG"; then
    result="配置为空"
  elif grep -Fq -e 'replace-me.invalid' -e 'REPLACE_WITH_YOUR_TOKEN' "$CONFIG"; then
    result="请替换示例中的服务器和令牌"
  elif [ ! -x ./frpc ]; then
    result="客户端缺失或不可执行"
  elif ! timeout 15 ./frpc verify -c "$CONFIG" >/dev/null 2>&1; then
    result="配置校验失败或超时，请在本机执行 frpc verify"
  else
    result="配置校验通过"
    return 0
  fi
  return 1
}

# Magisk sources this file after extracting the module and setting default modes.
[ "$BOOTMODE" = true ] || abort "! 请通过 Magisk 应用安装"
[ "$ARCH" = arm64 ] || abort "! 此安装包仅支持 Android ARM64"
case "$MODPATH" in
  */modules_update/andfrp) ;;
  *) abort "! 非预期的模块安装目录" ;;
esac

ui_print "- 校验模块文件"
(cd "$MODPATH" && sha256sum -c SHA256SUMS >/dev/null) ||
  abort "! 文件缺失或损坏，请重新下载安装包"
set_perm "$MODPATH" 0 0 0700 || abort "! 无法设置模块目录权限"
for file in frpc service.sh action.sh; do
  set_perm "$MODPATH/$file" 0 0 0700 || abort "! 无法设置 $file 权限"
done
"$MODPATH/frpc" --version >/dev/null 2>&1 || abort "! 此设备无法运行 frpc"
command -v flock >/dev/null || abort "! Magisk BusyBox 缺少 flock"

# Only use the installed module as a migration source. Never trust shell-writable tmp.
previous=${MODPATH%/modules_update/andfrp}/modules/andfrp
target=$MODPATH/config
[ ! -L "$previous" ] && [ ! -L "$previous/config" ] || abort "! 旧配置目录不能是符号链接"
[ ! -e "$target" ] && mkdir "$target" || abort "! 无法新建配置目录"
set_perm "$target" 0 0 0700 || abort "! 无法保护配置目录"

copy_setting() {
  [ ! -L "$1" ] || abort "! 不能迁移符号链接 $2"
  [ -e "$1" ] || return 0
  [ -f "$1" ] && [ ! -e "$target/$2" ] && cp "$1" "$target/$2" ||
    abort "! 不能安全迁移 $2，请先备份"
  set_perm "$target/$2" 0 0 0600 || abort "! 无法保护 $2"
}

for name in frpc.toml frpc.v1.toml ca.pem; do
  copy_setting "$previous/config/$name" "$name"
done
copy_setting "$previous/frpc.toml" frpc.v1.toml
if [ -f "$target/frpc.toml" ]; then
  ui_print "- 已保留现有配置，重启前请勿修改旧目录"
elif [ -f "$target/frpc.v1.toml" ]; then
  ui_print "- 旧配置已备份为 config/frpc.v1.toml，不会自动启用"
  ui_print "- 请核对旧代理规则，检查并清理旧版 /data/local/tmp/frp 副本"
else
  ui_print "- 已安装，尚未配置，默认不联网"
fi
ui_print "- 重启后配置 $previous/config/frpc.toml，详见 README"

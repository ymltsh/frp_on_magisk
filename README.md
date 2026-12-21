# frp on Magisk

在 Android ARM64 设备上通过 Magisk 管理 [frpc](https://github.com/fatedier/frp)。保留原模块 ID `andfrp`。首次安装默认不联网，不修改 ADB 和系统属性，也不预置任何端口转发。

**升级 v1 前请备份。** v1 的代理规则不会自动启用，详见[升级与卸载](#升级与卸载)。旧版 Release 中的 ZIP 仍然是旧脚本。

## 安装

1. 在 [Actions](https://github.com/ymltsh/frp_on_magisk/actions/workflows/module.yml) 选择成功的构建，下载 `andfrp-arm64`，解压外层归档。也可[自行构建](#自行构建)。
2. 用同目录的 `.sha256` 核对内层 `andfrp-v2.0.0-arm64.zip`。在 Magisk 应用中选择该 ZIP 并重启。GitHub 源码压缩包不能直接安装。
3. 用有 root 权限的本地编辑器，将模块目录下的 `frpc.example.toml` 复制为 `config/frpc.toml`，文件权限设为 `0600`。替换服务器地址和令牌，按 [frp 客户端文档](https://gofrp.org/en/docs/reference/client-configures/) 添加自己获准使用的服务。请勿将真实配置提交到仓库或放进安装包。
4. 在 Magisk 中点模块的「操作」检查配置。校验通过后重启，模块会在系统启动完成后运行。后续修改配置也需要重启生效。

安装包仅面向 Android ARM64、支持标准模块安装和 BusyBox `flock` 的 Magisk 应用。不支持 Recovery 刷入。模块以 root 身份运行，只使用自己信任的配置。示例启用了 TLS 和系统 CA 校验，要求服务端证书受信任且域名匹配。使用私有 CA 时，将证书保存为 `config/ca.pem`，配置 `transport.tls.trustedCaFile = "config/ca.pem"`。所有相对路径均以模块目录为基准。

## 状态与排错

模块目录为 `/data/adb/modules/andfrp`。没有「操作」按钮时，可在设备本机的 root 终端执行以下只读检查。

```sh
cd /data/adb/modules/andfrp
sh ./action.sh
```

| 状态 | 处理方式 |
| --- | --- |
| 未配置或仍有占位符 | 确认配置文件路径和示例中的两个占位符 |
| 校验失败 | 在模块目录执行 `./frpc verify -c config/frpc.toml`，仅在本机查看详细报错 |
| 等待系统启动超时 | 模块最多等待约 120 秒，检查系统是否正常完成启动 |
| 进程运行中 | 只确认本模块的进程身份，实际连接状态请在自己的服务端核对 |
| 客户端已退出 | 检查网络、证书、版本兼容性和认证设置。示例设置首次登录失败即退出 |

`.status` 仅保留最近一次状态，模块不保存客户端标准输出或错误输出。自定义配置指定的日志文件由 frpc 自行管理。模块不启动额外的重启守护进程，也不会停止其他应用的 frpc。

## 升级与卸载

- **从 v1 升级**时，原模块目录中的 `frpc.toml` 会备份到新模块的 `config/frpc.v1.toml`。先检查旧版代理、认证和证书设置，再根据新版示例创建配置。模块不会读取或删除 `/data/local/tmp/frp` 下的旧副本。若曾用过 v1，请自行确认文件归属后清理残留，必要时轮换令牌并检查设备的调试设置。
- **v2 覆盖安装**会复制当前模块 `config/` 中的 `frpc.toml`、`frpc.v1.toml` 和 `ca.pem`。请在安装前备份其他自定义文件。安装后到重启前不要编辑旧模块目录。
- **停用**后重启即可停止本模块。**卸载**后重启，Magisk 会移除模块目录及其中的配置。请提前备份。新版不向模块目录外投放客户端或启动脚本。

## 自行构建

需要 Python 3.11+。构建脚本下载 [frp v0.72.1](https://github.com/fatedier/frp/releases/tag/v0.72.1) 的官方 Android ARM64 归档，先验证固定的 SHA-256，再读入客户端和上游许可证。设备安装时无需下载。输出目录为 `dist/`。

```sh
python3 build.py
# 已下载官方归档时可离线构建
python3 build.py --archive frp_0.72.1_android_arm64.tar.gz
```

Linux 下可运行离线测试。测试使用临时目录、模拟 Magisk 安装器和模拟客户端，不需要 root 或真实服务器。

```sh
python3 -m unittest discover -s tests -v
MODULE_SHELL="busybox ash" python3 -m unittest discover -s tests -v
```

CI 还会使用同版本 Linux x86-64 客户端验证示例语法。构建和离线测试不能替代 Android 真机安装、升级与重启验证。

## 许可证

原创模块脚本和文档采用 [双重许可](LICENSE)。所有人均可选择 [AGPL-3.0-only](LICENSES/AGPL-3.0-only.txt)。符合条件的使用者也可选择 [MITNC-1.0](LICENSES/MITNC-1.0.txt)。MITNC 的限制不适用于 AGPL 授权。

官方 frpc 保留 [Apache-2.0](https://github.com/fatedier/frp/blob/v0.72.1/LICENSE) 许可，安装包内附 `LICENSE.frp`。

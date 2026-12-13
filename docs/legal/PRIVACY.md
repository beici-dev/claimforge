# 隐私说明

版本 1.0 · 2026-12-14

## 一句话

claimforge 在本地处理你的论文与数据，**没有遥测、没有账号、没有云端**。
唯一的网络请求是"检查更新"，它只访问 GitHub。

## 本软件会读写什么

| 位置 | 内容 | 用途 |
|---|---|---|
| 你的项目目录 | `spec.md`、`manifest.json`、`allowlist.txt`、`results/`、`build/` | 论文与结果，只在本机 |
| `%APPDATA%\claimforge-studio\settings.json` | 最近项目、字号、窗口位置、试用起始日、许可证串 | 记住你的偏好 |
| `%APPDATA%\claimforge-studio\studio.log` | 构建与错误的本地日志（轮转，最多约 4 MB） | 排查问题 |
| `%APPDATA%\claimforge-studio\spec.autosave.md`（项目内） | 自动保存的草稿 | 崩溃恢复 |

这些文件不会上传到任何地方。

## 网络请求

1. **检查更新**：访问 `https://github.com/beici-dev/claimforge/releases/latest`，
   读取重定向后的版本号。请求只包含 User-Agent，不包含你的数据。
   失败时界面会给出 releases 页面，由你决定是否打开。
2. **你主动打开链接**：例如点击"打开下载页"，会用系统浏览器访问 GitHub。

除此之外没有网络调用。

## 许可证

许可证串是一段签名文本，其中**可能包含你购买时提供的邮箱**。它保存在本地
`settings.json` 里，用于离线校验，不会发送给授权方。

## 日志与诊断

日志只写本地文件，不自动发送。若你主动把日志发给支持邮箱，那是你的选择。

## 删除数据

卸载程序会删除安装目录；`%APPDATA%\claimforge-studio` 需要手动删除，
其中包含设置、日志与许可证。项目目录由你自行管理。

## 联系

[填写你的支持邮箱]

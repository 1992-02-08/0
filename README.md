# ☁️ 合并订阅

把 4 个机场订阅合并成一条订阅链接：**节点全部保留（重复不删除，仅删除剩余流量/套餐到期这类提示节点）**、**策略组只有手动选择**，每天 00:00（UTC+8）自动更新。

## 📥 订阅链接

| 客户端 | 链接 |
|---|---|
| Clash / Mihomo / ClashX | `https://raw.githubusercontent.com/1992-02-08/0/main/clash.yaml` |
| v2rayNG / Shadowrocket / NekoBox / sing-box | `https://raw.githubusercontent.com/1992-02-08/0/main/base64.txt` |
| 纯节点列表（明文 URI） | `https://raw.githubusercontent.com/1992-02-08/0/main/nodes.txt` |
| 仅 vless（Clash） | `https://raw.githubusercontent.com/1992-02-08/0/main/vless.yaml` |
| 仅 vless（base64） | `https://raw.githubusercontent.com/1992-02-08/0/main/vless_base64.txt` |
| 仅 vless（明文 URI） | `https://raw.githubusercontent.com/1992-02-08/0/main/vless.txt` |

> 仓库是公开的，直接复制上面的链接导入即可，无需 token。

## 🧩 订阅源（4 个）

| 标记 | 订阅 |
|---|---|
| PQJC | dasho.pqjc.site |
| CX | 吹雪云 |
| LX | 良心云 |
| YFJC | 一分机场 |

订阅地址与 token 在 `merge.py` 的 `SOURCES` 里维护，换源 / 换 token 只改这里。

## ✨ 合并规则

- **策略组**：只生成一个手动选择分组 `🚀 节点选择`，成员为全部节点 + `DIRECT`；不生成 url-test / fallback / load-balance 等任何自动分组
- **节点**：4 个来源的真实节点全部保留，重复、雷同、不可用节点都不删除、不去重；仅重名时依次加 ` (2)`、` (3)`… 后缀区分
- **提示节点**（剩余流量 / 套餐到期 / 到期时间等）直接删除，不进入配置和节点列表
- **规则**：合并 4 个来源的规则并统一指向 `🚀 节点选择`，原广告拦截组对应的规则保留为 `REJECT`，末尾 `MATCH,🚀 节点选择`
- **顺序**：按来源顺序（PQJC → CX → LX → YFJC）原样排列
- **通用订阅**：`nodes.txt` / `base64.txt` 使用服务端返回的原生分享链接，节点名与顺序与 Clash 版完全一致

## 📊 当前内容

见 `meta.json`：更新时间、节点总数、各来源抓取数量、规则数、全部节点名。

## 🔄 自动更新

GitHub Actions 每天 00:00（UTC+8）运行一次，也可手动 `workflow_dispatch`：
抓取 4 个源 → 合并 → 写 `clash.yaml` / `nodes.txt` / `base64.txt` / `meta.json` / `index.html` → 提交。

安全保护：任一源抓取失败只跳过该源；**全部失败或抓到节点数 < 20 时脚本直接非零退出，不覆盖仓库里上一次的正常产物**。

## 🛠 本地运行

```bash
pip install pyyaml
python3 merge.py
```

## 📁 产物说明

| 文件 | 说明 |
|---|---|
| `clash.yaml` | 完整 Clash/Mihomo 配置，仅手动分组 `🚀 节点选择` |
| `nodes.txt` | 全部节点（不含提示节点）的明文分享链接 |
| `base64.txt` | `nodes.txt` 的 Base64，通用订阅格式 |
| `vless.yaml` | 仅 vless 节点的 Clash 配置（同样只有手动分组 `🚀 节点选择`） |
| `vless_base64.txt` | 仅 vless 的通用 base64 订阅 |
| `vless.txt` | 仅 vless 的明文分享链接 |
| `meta.json` | 元信息（节点数、来源统计、更新时间、节点名列表） |
| `index.html` | 订阅链接与来源统计的展示页 |
| `merge.py` | 合并脚本 |

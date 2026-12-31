#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
多机场 Clash 订阅合并器
- 抓取 4 个订阅源（Clash YAML 版本 + 通用 base64 节点列表版本）
- 合并节点：真实节点全部保留（重复不删除、不去重），仅重名时加 " (2)" 之类后缀
- 删除提示/信息节点（剩余流量、套餐到期等）
- 策略组只生成一个手动选择组：🚀 节点选择（全部节点 + DIRECT）
- 规则合并并统一指向 🚀 节点选择（广告拦截规则 → REJECT）
- 输出：clash.yaml / nodes.txt / base64.txt / meta.json / index.html
"""
import base64
import json
import os
import subprocess
import sys
import time

import yaml
from urllib.parse import quote, unquote

ROOT = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(ROOT, "raw")
os.makedirs(RAW, exist_ok=True)

SOURCES = [
    ("PQJC", "https://dasho.pqjc.site/api/v1/pq/06d6e90af02820a454a704e31a4d97d4"),
    ("CX", "https://xn--9kqs1lo79d.cc/api/v1/chuixue?token=c69518e8f8e1a1c81ce434e134359778"),
    ("LX", "https://liangxin.xyz/api/v1/liangxin?OwO=f98d6149f622ec62b657b88ed2f76df7"),
    ("YFJC", "https://www.yfjc.xyz/api/v1/client/subscribe?token=3c52594235029becc13395c6a136679f"),
]

CLASH_UA = "clash-verge/v1.7.7"
BROWSER_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")

GROUP = "🚀 节点选择"

# 原订阅里的策略组名 / 机场名 -> 统一指向唯一的手动选择组
REMAP = {
    "🚀节点选择": GROUP, "♻️自动选择": GROUP, "🐟漏网之鱼": GROUP,
    "🎬媒体解锁": GROUP, "🤖AI网站": GROUP,
    "吹雪云": GROUP, "良心云": GROUP, "一分机场": GROUP,
    "🛑广告拦截": "REJECT",
}
# 各订阅末尾的兜底直连规则，统一挪到最后
TAIL_RULES = {
    "DOMAIN-SUFFIX,cn,DIRECT", "DOMAIN-KEYWORD,-cn,DIRECT",
    "GEOIP,CN,DIRECT", "GEOIP,cn,DIRECT,resolve",
}
INFO_WORDS = ("剩余流量", "套餐到期", "到期时间", "过期时间",
              "距离下次重置", "重置剩余", "流量：", "流量:")


def log(*a):
    print(*a, flush=True)


# ---------------- 抓取 ----------------
def fetch(url, ua, path, tag, tries=3):
    for i in range(1, tries + 1):
        cmd = ["curl", "-sL", "--http1.1", "-m", "40", "-A", ua,
               "-H", "Accept: */*", "-o", path, "-w", "%{http_code}", url]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
            code = r.stdout.strip()
        except Exception as e:
            code = "ERR:" + str(e)
        size = os.path.getsize(path) if os.path.exists(path) else 0
        log(f"  [{tag}] try{i} http={code} size={size}")
        if code == "200" and size > 100:
            return True
        time.sleep(2)
    return False


def b64d(s):
    s = "".join(s.split())
    s = s.replace("-", "+").replace("_", "/")
    s += "=" * (-len(s) % 4)
    try:
        return base64.b64decode(s).decode("utf-8", "ignore")
    except Exception:
        return ""


def read_uris(path):
    """base64 或明文分享链接 -> [uri, ...]"""
    if not os.path.exists(path):
        return []
    body = open(path, "r", encoding="utf-8", errors="ignore").read().strip()
    if not body:
        return []
    txt = b64d(body)
    if "://" not in txt:
        txt = body
    return [l.strip() for l in txt.splitlines() if "://" in l]


def uri_name(uri):
    if "#" in uri:
        return unquote(uri.split("#", 1)[1]).strip()
    return ""


# ---------------- 规则合并 ----------------
def split_rule(rule):
    parts = [x.strip() for x in rule.split(",")]
    if parts[0].upper() == "MATCH":
        return [parts[0]], parts[1], []
    opts = []
    while len(parts) > 2 and parts[-1] in ("no-resolve", "resolve", "src"):
        opts.insert(0, parts.pop())
    return parts[:-1], parts[-1], opts


def merge_rules(configs):
    rules, seen, tail = [], set(), []

    def add(r):
        if r not in seen:
            seen.add(r)
            rules.append(r)

    for cfg in configs:
        for raw in cfg.get("rules") or []:
            head, target, opts = split_rule(raw)
            if target is None:            # MATCH 统一重写到末尾
                continue
            target = REMAP.get(target, target)
            r = ",".join(head + [target] + opts)
            if r in TAIL_RULES:
                if r not in tail:
                    tail.append(r)
                continue
            add(r)
    for r in tail:
        add(r)
    add(f"MATCH,{GROUP}")
    return rules


def is_info(name):
    return any(w in str(name) for w in INFO_WORDS)


class Dumper(yaml.SafeDumper):
    def increase_indent(self, flow=False, indentless=False):
        return super().increase_indent(flow, False)


# ---------------- 主流程 ----------------
def main():
    log("== 1. 抓取订阅 ==")
    data, stats, failed = [], {}, []
    for tag, url in SOURCES:
        ypath = os.path.join(RAW, tag + ".yaml")
        upath = os.path.join(RAW, tag + ".uri")
        ok_y = fetch(url, CLASH_UA, ypath, tag + ":yaml")
        ok_u = fetch(url, BROWSER_UA, upath, tag + ":uri")
        cfg = {}
        if ok_y:
            try:
                cfg = yaml.safe_load(open(ypath, "r", encoding="utf-8")) or {}
            except Exception as e:
                log(f"  !! [{tag}] YAML 解析失败: {e}")
        if not isinstance(cfg, dict):
            cfg = {}
        proxies = cfg.get("proxies") or []
        uris = read_uris(upath) if ok_u else []
        stats[tag] = {"proxies": len(proxies), "uris": len(uris)}
        log(f"  [{tag}] proxies={len(proxies)} uris={len(uris)}")
        if not proxies:
            failed.append(tag)
            continue
        data.append((tag, cfg, proxies, uris))

    if not data:
        raise SystemExit("!! 所有订阅源均抓取失败，保留仓库中上一次的产物不变")
    total = sum(len(d[2]) for d in data)
    if total < 20:
        raise SystemExit(f"!! 仅抓到 {total} 个节点，疑似抓取异常，放弃本次更新")

    log("== 2. 合并节点（全部保留，重复不删除）==")
    proxies, used, renamed = [], set(), []

    def uniq(name):
        if name not in used:
            used.add(name)
            return name
        k = 2
        while f"{name} ({k})" in used:
            k += 1
        new = f"{name} ({k})"
        used.add(new)
        renamed.append((name, new))
        return new

    merged, dropped = [], []
    for tag, cfg, ps, uris in data:
        for p in ps:
            p = dict(p)
            name = str(p.get("name", "")).strip() or str(p.get("server", "node"))
            if is_info(name):              # 提示/信息节点（剩余流量、套餐到期等）直接删除
                dropped.append(name)
                continue
            p["name"] = uniq(name)
            merged.append((tag, p))
    for n in dropped:
        log(f"  删除提示节点: {n}")
    for a, b in renamed:
        log(f"  重名保留: {a} -> {b}")
    log(f"  删除提示节点 {len(dropped)} 个；保留节点 {len(merged)} 个"
        f"（重名改名 {len(renamed)} 个，均保留）")
    ordered = merged

    log("== 3. 合并规则 ==")
    rules = merge_rules([d[1] for d in data])
    log(f"  规则数: {len(rules)}")

    log("== 4. 生成产物 ==")
    proxies_out = [{k: v for k, v in p.items()} for _, p in ordered]
    names = [p["name"] for p in proxies_out]

    out_cfg = {
        "mixed-port": 7890,
        "allow-lan": False,
        "bind-address": "*",
        "mode": "rule",
        "log-level": "info",
        "external-controller": "127.0.0.1:9090",
        "unified-delay": True,
        "tcp-concurrent": True,
        "ipv6": bool(data[0][1].get("ipv6", False)),
        "dns": data[0][1].get("dns"),
        "proxies": proxies_out,
        "proxy-groups": [{"name": GROUP, "type": "select", "proxies": names + ["DIRECT"]}],
        "rules": rules,
    }
    with open(os.path.join(ROOT, "clash.yaml"), "w", encoding="utf-8", newline="\n") as f:
        f.write(f"# 合并订阅 · 来源 {len(data)} 个 · 节点 {len(proxies_out)} 个 · 仅手动选择策略组 · 重复节点不删除 · 已剔除提示节点\n")
        yaml.dump(out_cfg, f, Dumper=Dumper, allow_unicode=True, sort_keys=False,
                  default_flow_style=False, width=10 ** 6)

    # 通用订阅（优先用服务端返回的原生分享链接；缺失的来源回退为空）
    uri_lines, used_uri = [], set()

    def uniq_uri_name(name):
        if name not in used_uri:
            used_uri.add(name)
            return name
        k = 2
        while f"{name} ({k})" in used_uri:
            k += 1
        new = f"{name} ({k})"
        used_uri.add(new)
        log(f"  URI 重名保留: {name} -> {new}")
        return new

    for tag, cfg, ps, uris in data:
        if uris:
            for u in uris:
                if "#" in u:
                    base, frag = u.split("#", 1)
                else:
                    base, frag = u, ""
                if frag:
                    name = unquote(frag).strip() or base.split("://", 1)[1][:32]
                else:
                    name = base.split("://", 1)[1][:32]
                if is_info(name):          # 提示/信息节点不写入
                    continue
                uri_lines.append(base + "#" + quote(uniq_uri_name(name), safe=""))
        else:
            log(f"  !! [{tag}] 原生 URI 获取失败，base64 订阅将缺少该来源")
    plain = "\n".join(uri_lines) + ("\n" if uri_lines else "")
    open(os.path.join(ROOT, "nodes.txt"), "w", encoding="utf-8", newline="\n").write(plain)
    open(os.path.join(ROOT, "base64.txt"), "w", encoding="utf-8", newline="\n").write(
        base64.b64encode(plain.encode("utf-8")).decode() + "\n")

    # ---- 仅 vless 节点的三份产物（明文 / base64 / Clash 配置）----
    vless_uris = [u for u in uri_lines if u.startswith("vless://")]
    vless_plain = "\n".join(vless_uris) + ("\n" if vless_uris else "")
    open(os.path.join(ROOT, "vless.txt"), "w", encoding="utf-8", newline="\n").write(vless_plain)
    open(os.path.join(ROOT, "vless_base64.txt"), "w", encoding="utf-8", newline="\n").write(
        base64.b64encode(vless_plain.encode("utf-8")).decode() + "\n")
    vless_names = [unquote(u.split("#", 1)[1]) for u in vless_uris if "#" in u]
    vless_proxies = [p for p in proxies_out if p["name"] in set(vless_names) and p.get("type") == "vless"]
    vless_cfg = dict(out_cfg)
    vless_cfg["proxies"] = vless_proxies
    vless_cfg["proxy-groups"] = [{"name": GROUP, "type": "select",
                                  "proxies": [p["name"] for p in vless_proxies] + ["DIRECT"]}]
    with open(os.path.join(ROOT, "vless.yaml"), "w", encoding="utf-8", newline="\n") as f:
        f.write(f"# 仅 vless 节点 · {len(vless_proxies)} 个 · 仅手动选择策略组\n")
        yaml.dump(vless_cfg, f, Dumper=Dumper, allow_unicode=True, sort_keys=False,
                  default_flow_style=False, width=10 ** 6)
    log(f"  vless 节点: clash {len(vless_proxies)} / uri {len(vless_uris)}")

    now = time.strftime("%Y-%m-%d %H:%M:%S")
    meta = {
        "updated": now,
        "total": len(proxies_out),
        "group": GROUP,
        "rules": len(rules),
        "sources": stats,
        "failed": failed,
        "uris": len(uri_lines),
        "vless": len(vless_uris),
        "hysteria2": len(uri_lines) - len(vless_uris),
        "names": names,
    }
    json.dump(meta, open(os.path.join(ROOT, "meta.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)

    rows = "\n".join(
        f"<tr><td>{t}</td><td>{stats[t]['proxies']}</td><td>{stats[t]['uris']}</td>"
        f"<td>{'失败' if t in failed else '正常'}</td></tr>" for t, _ in SOURCES)
    html = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>合并订阅</title><style>
body{{font-family:-apple-system,Segoe UI,Roboto,sans-serif;max-width:780px;margin:0 auto;padding:24px;background:#0f1115;color:#e6e6e6;line-height:1.7}}
h1{{font-size:22px}}code{{background:#1b1f27;border-radius:6px;padding:10px 12px;display:block;word-break:break-all;white-space:pre-wrap}}
a{{color:#5fa8ff}}.m{{color:#8b949e;font-size:13px}}table{{border-collapse:collapse;width:100%}}
td,th{{border-bottom:1px solid #262c36;padding:6px 8px;text-align:left;font-size:14px}}
</style></head><body>
<h1>☁️ 合并订阅</h1>
<p class="m">更新时间：{now} · 来源 {len(data)} 个 · 节点 {len(proxies_out)} 个 · 策略组仅手动选择 · 重复节点不删除 · 已剔除提示节点</p>
<h2>订阅链接</h2>
<p>Clash / Mihomo：</p><code>https://raw.githubusercontent.com/1992-02-08/0/main/clash.yaml</code>
<p>通用 base64（v2rayNG / Shadowrocket / NekoBox）：</p><code>https://raw.githubusercontent.com/1992-02-08/0/main/base64.txt</code>
<p>纯节点列表：</p><code>https://raw.githubusercontent.com/1992-02-08/0/main/nodes.txt</code>
<h2>仅 vless 节点（{len(vless_proxies)} 个）</h2>
<p>Clash / Mihomo：</p><code>https://raw.githubusercontent.com/1992-02-08/0/main/vless.yaml</code>
<p>通用 base64：</p><code>https://raw.githubusercontent.com/1992-02-08/0/main/vless_base64.txt</code>
<p>明文列表：</p><code>https://raw.githubusercontent.com/1992-02-08/0/main/vless.txt</code>
<h2>来源统计</h2><table><tr><th>来源</th><th>节点</th><th>URI</th><th>状态</th></tr>
{rows}
</table></body></html>
"""
    open(os.path.join(ROOT, "index.html"), "w", encoding="utf-8", newline="\n").write(html)

    log(f"== 完成: 节点 {len(proxies_out)} / 规则 {len(rules)} / URI {len(uri_lines)} ==")
    if failed:
        log(f"!! 失败来源: {failed}")


if __name__ == "__main__":
    main()

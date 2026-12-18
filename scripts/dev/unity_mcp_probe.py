#!/usr/bin/env python3
"""Unity MCP 端点探针：确认 `http://127.0.0.1:8090/mcp` 是活的、能握手、能列工具。

用法：
    python3 scripts/dev/unity_mcp_probe.py
    python3 scripts/dev/unity_mcp_probe.py --url http://127.0.0.1:8090/mcp

只做 initialize + tools/list（不调用任何会改 Unity 工程的工具），因此对编辑器无副作用。
退出码 0 = 端点正常且拿到工具列表；1 = 连不上 / 握手失败。
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request

DEFAULT_URL = "http://127.0.0.1:8090/mcp"


def _post(url: str, payload: dict, sid: str | None = None, timeout: float = 30.0):
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }
    if sid:
        headers["mcp-session-id"] = sid
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST"
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.headers.get("mcp-session-id"), resp.read().decode("utf-8", "replace")


def _json_from_sse_or_json(body: str):
    """服务端按 Streamable HTTP 回 SSE；这里兼容纯 JSON 与 SSE 两种形态。"""
    out = []
    for line in body.splitlines():
        if line.startswith("data:"):
            out.append(json.loads(line[5:].strip()))
    if out:
        return out
    try:
        return [json.loads(body)]
    except Exception:
        return []


def probe(url: str) -> int:
    health_url = url.rsplit("/mcp", 1)[0] + "/health" if url.endswith("/mcp") else None
    if health_url:
        try:
            with urllib.request.urlopen(health_url, timeout=5) as r:
                print("[health]", r.read().decode("utf-8", "replace").strip())
        except Exception as e:
            print("[health] 失败：%s（服务端没起？看 Unity 窗口 Window > MCP for Unity）" % e)
            return 1

    try:
        sid, body = _post(
            url,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "unity-mcp-probe", "version": "1"},
                },
            },
        )
    except urllib.error.URLError as e:
        print("[mcp] initialize 连不上：%s" % e)
        return 1
    except Exception as e:
        print("[mcp] initialize 失败：%s" % e)
        return 1

    if not sid:
        print("[mcp] 服务端没有返回 mcp-session-id（不是 Streamable HTTP 端点？）")
        return 1
    print("[mcp] session =", sid)

    try:
        _post(url, {"jsonrpc": "2.0", "method": "notifications/initialized"}, sid)
        _, body = _post(url, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, sid)
    except Exception as e:
        print("[mcp] tools/list 失败：%s" % e)
        return 1

    tools = []
    for d in _json_from_sse_or_json(body):
        tools.extend(d.get("result", {}).get("tools", []))
    if not tools:
        print("[mcp] 没有拿到工具列表；原始响应片段：", body[:300])
        return 1
    print("[mcp] 工具数 =", len(tools))
    for t in tools:
        print("  -", t.get("name"))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="探针：Unity MCP Streamable HTTP 端点")
    ap.add_argument("--url", default=DEFAULT_URL, help="MCP 端点 URL（默认 %s）" % DEFAULT_URL)
    args = ap.parse_args()
    return probe(args.url)


if __name__ == "__main__":
    sys.exit(main())

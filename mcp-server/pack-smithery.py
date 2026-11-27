"""
Smithery 发布管线：mcpb pack → 注入 tools[].inputSchema → smithery mcp publish

为什么需要注入：MCPB 0.3 规范的 tools 项是 strictObject({name, description?})，
不接受 inputSchema；而 Smithery 服务端要求 serverCard.tools 每项携带 inputSchema
（object），否则 release 报 400 "expected object, received undefined" ×N。
两边规范当前不兼容，故在 pack 产物（zip）侧注入——仓库内 manifest.json 保持规范合规。

用法（在 mcp-server/ 目录，需先 npx @anthropic-ai/mcpb pack .）：
  python pack-smithery.py            # 仅注入
  python pack-smithery.py --publish  # 注入并发布（需已 npx smithery auth login）

inputSchema 来源：同目录 tools-surface.json（从 dist 产物经 tools/list 实测提取，
2026-11-27 起替代手写 SCHEMAS 表——手写表在 0.1.3+ 新增工具后即过时）。
"""

import io
import json
import sys
import zipfile


def inject(mcpb_path: str) -> int:
    with open("tools-surface.json", encoding="utf-8") as f:
        schemas = {t["name"]: t["inputSchema"] for t in json.load(f)}
    zin = zipfile.ZipFile(mcpb_path, "r")
    items = {i.filename: zin.read(i.filename) for i in zin.infolist()}
    zin.close()
    man = json.loads(items["manifest.json"].decode("utf-8"))
    missing = []
    for t in man.get("tools", []):
        schema = schemas.get(t["name"])
        if schema is None:
            missing.append(t["name"])
            schema = {"type": "object", "properties": {}, "required": []}
        t["inputSchema"] = schema
    if missing:
        raise SystemExit(f"tools-surface.json 缺工具 schema: {missing}（先重跑提取）")
    items["manifest.json"] = json.dumps(man, ensure_ascii=False, indent=2).encode("utf-8")
    zout = zipfile.ZipFile(mcpb_path, "w", zipfile.ZIP_DEFLATED)
    for name, data in items.items():
        zout.writestr(name, data)
    zout.close()
    return len(man.get("tools", []))


if __name__ == "__main__":
    n = inject("mcp-server.mcpb")
    print(f"mcpb patched: {n} tools with inputSchema")
    if "--publish" in sys.argv:
        import subprocess
        r = subprocess.run(
            ["npx", "-y", "smithery@latest", "mcp", "publish", "./mcp-server.mcpb", "-n", "26048608982lp/gamenumerics"],
            shell=(sys.platform == "win32"),
        )
        sys.exit(r.returncode)

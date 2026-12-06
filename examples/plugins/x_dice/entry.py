"""示例插件 x_dice —— 一个只读扩展工具（掷骰子）。

演示接口层三期的插件契约：实现 register(host)，注册一份 ToolSpec 即可。
注册后自动接好全部接线点（模型工具表/结构校验/忙碌闸/群聊闸/渲染/目录/执行路由）。

启用方法（不改仓库代码）：
  1. 把本目录拷到用户数据根 plugins/ 下：%USERPROFILE%\\.agent_loop\\plugins\\x_dice\\
  2. 在 %USERPROFILE%\\.agent_loop\\config.json 加：{"plugins": {"enabled": ["x_dice"]}}
  3. 重启 Python（配置面板保存触发，或重启游戏）。

注意：插件 = 任意代码，信任级别同 mod 本体；只启用你信得过的插件。
"""
from agent_loop.tools.registry import ToolSpec, READONLY


def register(host):
    schema = {
        "type": "function",
        "function": {
            "name": "x_dice",
            "description": "掷一个骰子助兴（示例扩展工具）。sides 是面数，默认 6。",
            "parameters": {
                "type": "object",
                "properties": {
                    "sides": {"type": "integer", "minimum": 2, "maximum": 100,
                              "description": "骰子面数，默认 6"},
                },
                "required": [],
                "additionalProperties": False,
            },
        },
    }

    def execute(ctx, args):
        # 纯 Python 工具：本地执行，无需 C#。ctx 里有 npc_id / bridge（要碰游戏世界时用 bridge）。
        import random
        sides = int(args.get("sides", 6))
        return {"success": True, "data": {"sides": sides, "roll": random.randint(1, sides)}}

    def render(args, data):
        return f"掷了一个{data['sides']}面骰，得 {data['roll']} 点。"

    host.register_tool(ToolSpec(
        name="x_dice",
        schema=schema,
        kind=READONLY,                 # 只读：玩家忙碌时仍允许
        executor=execute,              # 本地执行器（无则路由到 C# 桥）
        renderer=render,               # 结果润色（缺省回退 JSON）
        catalog=({                     # 侧边栏条目（可选）
            "key": "dice", "title": "掷个骰子", "sub": "x_dice",
            "mode": "send", "say": "掷个骰子助助兴。",
            "tool": "x_dice", "arg": "", "argval": "", "fills": "",
        },),
        order=100,
    ))
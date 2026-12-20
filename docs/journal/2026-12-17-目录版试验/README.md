# Nuitka 目录版：独立本地试验

默认发行流水线仍是原来的 onefile。这次只验证普通目录分发，不迁移 Python 大脑，不改变 WebSocket、存档、配置、工具或游戏侧代码。

目录版入口放在 `ModAssets/AgentLoop/AgentLoopServer.exe`。游戏侧现有候选列表已经支持这个路径，也会给它设置与 onefile 相同的数据根、端口、父进程环境。根层 onefile 仍然优先，不能将两者叠加在同一个安装目录。

## 本地构建和暂存

在 Windows 上用已有的 Nuitka 构建环境运行。`--out` 和 `--stage` 都选尚不存在的独立路径：

```powershell
$python = 'F:\.agent_loop_build\pybuild\venv-nuitka\Scripts\python.exe'
$pilot = 'F:\.agent_loop_build\standalone-pilot-local'
& $python F:\agent_loop\scripts\build_exe_nuitka.py --standalone --out $pilot --jobs 4 --low-memory
& $python F:\agent_loop\scripts\pack_release.py --standalone-dir "$pilot\server.dist" `
    --stage "$pilot\stage" --zip --out "$pilot\zip"
```

- Build 输出的 `.dist` 应整棵复制，不单独分发 exe；临时编译文件和 XML 报告不进暂存包。
- 试验打包不允许直接装进现有游戏或编辑器，不覆盖已有暂存树和 ZIP，不放宽原有泄漏检查。模板来自 `config.example.json`；不会从个人配置复制 API Key。未指定游戏来源时，暂存包不含完整游戏资源。
- 本地试验只检查打包、依赖自检、隔离数据根和回环协议。不代替干净 Windows 实机、模组编辑器导出、工坊下载/升级链路验证，也不代表安全软件会给出某个判定。

## 本次验证结果

- Windows 实际构建：Nuitka 4.2.1 / CPython 3.12.2 / MSVC，构建与 PE 元数据自检均通过。产物位于 `F:\.agent_loop_build\standalone-pilot-20261217-155817`。
- `server.dist` 共有 39 个运行时文件、74,218,738 字节；试验 ZIP 为 26,861,854 字节（不含完整游戏资源）。逐文件比较源码构建产物、暂存树、ZIP 内的 SHA-256 全部一致；既有泄漏检查通过，模板 API Key 为空。
- 新构建 exe 的 SHA-256：`034a858eb0e335af65bb6969f6ae04f0659ae91e0a47f8c99fe9e09a596ea797`。
- 只启动新构建的暂存 exe：`--selftest` 返回 0，正确识别隔离的用户提示词和包内提示词；回环 `read_prompt` 读到指定测试内容，`shutdown` 应答并以 0 退出。未调用模型。
- 打包回归测试：44 通过、2 跳过。未启动真实游戏或编辑器，未上传/发布，也未做反病毒检测对照。

## 对外使用前的验证点

1. 在独立游戏/编辑器副本验证 `ModAssets/AgentLoop` 递归导出，核对整树哈希并确认没有旧的根层 onefile。
2. 在无开发环境的 Windows 上验证游戏内实际启动、对话、存档和退出。保留已测试的发行版本与签名、依赖许可和发布校验信息。

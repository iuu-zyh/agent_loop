using System;
using System.Collections.Generic;
using System.Threading.Tasks;
using Newtonsoft.Json.Linq;

namespace AgentLoopBridge
{
    public static class ExtensionTools
    {
        public const int ProtocolVersion = 1;
        private static readonly ExtensionToolRegistryCore Registry = new ExtensionToolRegistryCore();
        private static WsClient _client;
        private static MainThreadDispatcher _dispatcher;
        private static int _mainThreadId;
        public static bool IsReady { get; private set; }
        public static string SyncError { get; private set; } = "宿主尚未连接";
        static ExtensionTools() { Registry.Changed += Sync; }

        public static ExtensionToolRegistration Register(string owner, IEnumerable<ExtensionToolDefinition> tools)
        { return Registry.Register(owner, tools); }

        internal static void Attach(WsClient client, MainThreadDispatcher dispatcher)
        {
            Detach();
            _client = client; _dispatcher = dispatcher;
            _mainThreadId = System.Threading.Thread.CurrentThread.ManagedThreadId;
            client.Connected += Sync;
            client.Disconnected += OnDisconnect;
            Sync();
        }

        internal static void Detach()
        {
            if (_client != null) { _client.Connected -= Sync; _client.Disconnected -= OnDisconnect; }
            OnDisconnect();
            _client = null; _dispatcher = null;
        }

        private static void OnDisconnect()
        {
            IsReady = false; SyncError = "宿主连接已断开";
            Registry.RenewSession("宿主断连或退出世界，扩展调用已取消");
        }

        public static void Sync()
        {
            IsReady = false;
            var client = _client;
            if (client == null || !client.IsConnected) return;
            var tools = Registry.Snapshot();
            client.SendRequest("extension_tools_sync", new JObject { ["protocol"] = ProtocolVersion, ["tools"] = tools }, response =>
            {
                if (_client != client || !JToken.DeepEquals(tools, Registry.Snapshot())) return;
                IsReady = response?["ok"]?.Value<bool>() == true;
                SyncError = IsReady ? "" : response?["error"]?.ToString() ?? "扩展协议无响应";
                ModMain.P("[ExtensionTools] 工具同步 " + (IsReady ? "成功" : "失败：" + SyncError) + "，工具数=" + tools.Count);
            });
        }

        public static async Task<JObject> Invoke(ExtensionToolRegistration registration, string name, JObject arguments,
                                                 string npcName, string unitId, string callId)
        {
            var dispatcher = _dispatcher;
            if (dispatcher == null) return ExtensionToolRegistryCore.Fail("宿主尚未就绪");
            bool continuation;
            string token = Registry.OwnedToken(registration, name, out continuation);
            if (token.Length == 0) return ExtensionToolRegistryCore.Fail("工具不属于当前注册句柄");
            var job = await dispatcher.Enqueue(() => {
                if (dispatcher != _dispatcher || (!continuation && !IsReady))
                    return Task.FromResult(ExtensionToolRegistryCore.Fail("宿主世界已变化"));
                // 续接的是已经挂起的原动作，不能再被它自身造成的忙碌状态挡住。
                if (!continuation && Registry.IsAction(name) && DeferredActionQueue.ShouldQueue())
                    return Task.FromResult(ExtensionToolRegistryCore.Fail("玩家当前忙碌，工具未执行"));
                return Registry.Begin(name, token, callId, npcName, unitId, arguments,
                    action => dispatcher.Enqueue(() => { action(); return null; }));
            });
            return job is Task<JObject> pending ? await pending : ExtensionToolRegistryCore.Fail("宿主已退出世界");
        }

        public static Task<JObject> InvokeOnMainThread(ExtensionToolRegistration registration, string name,
                                                       JObject arguments, string npcName, string unitId, string callId)
        {
            if (_dispatcher == null || _mainThreadId != System.Threading.Thread.CurrentThread.ManagedThreadId)
                return Task.FromResult(ExtensionToolRegistryCore.Fail("该调用必须在宿主游戏主线程执行"));
            bool continuation;
            string token = Registry.OwnedToken(registration, name, out continuation);
            if (token.Length == 0 || (!continuation && !IsReady))
                return Task.FromResult(ExtensionToolRegistryCore.Fail("注册句柄无效或宿主尚未就绪"));
            if (!continuation && Registry.IsAction(name) && DeferredActionQueue.ShouldQueue())
                return Task.FromResult(ExtensionToolRegistryCore.Fail("玩家当前忙碌，工具未执行"));
            var dispatcher = _dispatcher;
            return Registry.Begin(name, token, callId, npcName, unitId, arguments,
                action => dispatcher.Enqueue(() => { action(); return null; }));
        }

        internal static Task<JObject> Execute(string method, JObject p, MainThreadDispatcher dispatcher)
        {
            string token = (string)p["registration"] ?? "", id = (string)p["call_id"] ?? "";
            if (method == "extension_tool_cancel")
                return Task.FromResult(new JObject { ["success"] = true,
                    ["data"] = new JObject { ["cancelled"] = Registry.Cancel(token, id, (string)p["unit_id"] ?? "") } });
            string name = (string)p["name"] ?? "";
            if (!IsReady || dispatcher != _dispatcher)
                return Task.FromResult(ExtensionToolRegistryCore.Fail("扩展工具尚未完成同步"));
            if (Registry.IsAction(name) && DeferredActionQueue.ShouldQueue())
                return Task.FromResult(ExtensionToolRegistryCore.Fail("玩家当前忙碌，扩展行动未执行，请空闲后重新决策"));
            return Registry.Begin(name, token, id, (string)p["npc_id"] ?? "", (string)p["unit_id"] ?? "",
                p["arguments"] as JObject, action => dispatcher.Enqueue(() => { action(); return null; }));
        }
    }
}

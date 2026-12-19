using System;
using System.Threading;
using System.Threading.Tasks;
using Newtonsoft.Json.Linq;

namespace AgentLoopBridge
{
    public static class ExtensionHost
    {
        public const int ProtocolVersion = 2;
        private static WsClient _client;
        private static MainThreadDispatcher _dispatcher;
        private static long _generation;
        private static readonly ExtensionPreparationCore ChatPreparation = new ExtensionPreparationCore();
        private static readonly ExtensionPreparationCore PersonaGeneration = new ExtensionPreparationCore();
        public static bool HasChatPreparation => ChatPreparation.Registered;
        public static IDisposable RegisterChatPreparation(Func<string, CancellationToken, Task> prepare) => ChatPreparation.Register(prepare);
        public static Task PrepareNpcChat(string unitId, CancellationToken cancel) => ChatPreparation.Prepare(unitId, cancel);
        public static bool HasPersonaGenerator => PersonaGeneration.Registered;
        public static IDisposable RegisterPersonaGenerator(Func<string, CancellationToken, Task> generate) => PersonaGeneration.Register(generate);
        internal static Task GenerateNpcPersona(string unitId, CancellationToken cancel) => PersonaGeneration.Prepare(unitId, cancel);
        public static long Generation => Interlocked.Read(ref _generation);
        public static string DataRoot => ModPaths.DataRoot;
        public static bool IsWorldActive => ModMain.WorldEntered;
        public static bool IsReady => _client != null && _client.IsConnected && ModMain.WorldEntered;

        internal static void Attach(WsClient client, MainThreadDispatcher dispatcher)
        { _client = client; _dispatcher = dispatcher; Invalidate(); }
        internal static void Invalidate() { Interlocked.Increment(ref _generation); ChatPreparation.Invalidate(); PersonaGeneration.Invalidate(); }
        internal static void Detach() { Invalidate(); _client = null; _dispatcher = null; }

        public static async Task Post(Action action)
        {
            await Dispatch(() => { action(); return null; });
        }

        private static async Task<object> Dispatch(Func<object> action)
        {
            var dispatcher = _dispatcher;
            long generation = Generation;
            if (dispatcher == null) return null;
            int pending = 1;
            var work = dispatcher.Enqueue(() => {
                if (Interlocked.Exchange(ref pending, 0) == 0 || generation != Generation || dispatcher != _dispatcher)
                    return null;
                return action();
            });
            if (await Task.WhenAny(work, Task.Delay(12000)) == work) return await work;
            // 队列停摆后即使恢复，也不能执行调用方已经放弃的旧请求。
            Interlocked.Exchange(ref pending, 0);
            return null;
        }

        public static Task<JObject> ReadNpcContext(string unitId) => ReadNpcMemory(unitId, false);
        internal static Task<JObject> ReadNpcPersona(string unitId) => ReadNpcMemory(unitId, true);

        private static async Task<JObject> ReadNpcMemory(string unitId, bool preview)
        {
            var dispatcher = _dispatcher;
            long generation = Generation;
            if (dispatcher == null || !IsReady) return Fail("宿主世界尚未就绪");
            var value = await Dispatch(() => {
                if (generation != Generation || !IsReady) return null;
                var npc = g.world.unit.GetUnit(unitId);
                var player = g.world.playerUnit;
                if (npc == null || player == null || npc.data.unitData.unitID != unitId) return null;
                string name = npc.data.unitData.propertyData.GetName();
                var identity = new JObject { ["world_id"] = player.data.unitData.unitID,
                    ["npc_name"] = name, ["unit_id"] = unitId, ["host_generation"] = generation };
                if (!preview) identity["snapshot"] = new GameContext().GetL1(name, npcUnitId: unitId);
                return identity;
            });
            var context = value as JObject;
            if (context == null) return Fail("人物不存在或世界已变化");
            var response = await Request("extension_memory_read", new JObject {
                ["world_id"] = context["world_id"], ["npc_name"] = context["npc_name"], ["unit_id"] = unitId,
                ["persona_preview"] = preview });
            if (generation != Generation) return Fail("读取期间世界已重载");
            if (response?["ok"]?.Value<bool>() != true) return Fail(response?["error"]?.ToString() ?? "读取共享记忆失败");
            context["memory"] = response["data"];
            return new JObject { ["success"] = true, ["data"] = context };
        }

        public static async Task<JObject> AppendMemory(JObject context, string eventId, string text)
        {
            if (context == null || context["host_generation"]?.Value<long>() != Generation)
                return Fail("记忆上下文已失效");
            var response = await Request("extension_memory_append", new JObject {
                ["world_id"] = context["world_id"], ["npc_name"] = context["npc_name"],
                ["unit_id"] = context["unit_id"], ["memory_epoch"] = context["memory"]?["memory_epoch"],
                ["event_id"] = eventId, ["text"] = text });
            return response?["ok"]?.Value<bool>() == true
                ? new JObject { ["success"] = true, ["data"] = response["data"] }
                : Fail(response?["error"]?.ToString() ?? "追加共享记忆失败");
        }

        public static async Task<JObject> CommitPersona(JObject context, string eventId, string expectedEtag, string text, JObject card)
        {
            long generation = Generation;
            if (context == null || context["host_generation"]?.Value<long>() != generation || !IsReady)
                return Fail("角色卡上下文已失效");
            var response = await Request("extension_persona_commit", new JObject {
                ["world_id"] = context["world_id"], ["npc_name"] = context["npc_name"],
                ["unit_id"] = context["unit_id"], ["memory_epoch"] = context["memory"]?["memory_epoch"],
                ["event_id"] = eventId, ["expected_etag"] = expectedEtag, ["text"] = text, ["card"] = card });
            if (generation != Generation) return Fail("角色卡提交期间世界已变化");
            return response?["ok"]?.Value<bool>() == true
                ? new JObject { ["success"] = true, ["data"] = response["data"] }
                : Fail(response?["error"]?.ToString() ?? "提交角色卡失败");
        }

        private static async Task<JObject> Request(string method, JObject args)
        {
            var client = _client;
            var dispatcher = _dispatcher;
            if (client == null || dispatcher == null) return null;
            var completion = new TaskCompletionSource<JObject>(TaskCreationOptions.RunContinuationsAsynchronously);
            await Dispatch(() => {
                if (client != _client) completion.TrySetResult(null);
                else client.SendRequest(method, args, reply => completion.TrySetResult(reply), 10000);
                return null;
            });
            if (await Task.WhenAny(completion.Task, Task.Delay(12000)) != completion.Task)
                return new JObject { ["ok"] = false, ["error"] = "共享记忆接口超时" };
            return await completion.Task;
        }
        private static JObject Fail(string text) => ExtensionToolRegistryCore.Fail(text);
    }
}

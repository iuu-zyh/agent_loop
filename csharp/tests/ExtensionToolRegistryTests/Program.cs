using System;
using System.Collections.Generic;
using System.Threading.Tasks;
using Newtonsoft.Json.Linq;
using AgentLoopBridge;

class Program
{
    static int checks;
    static void Check(bool condition, string reason)
    { checks++; if (!condition) throw new Exception(reason); }
    static void Reject(Action action)
    {
        try { action(); } catch (ArgumentException) { checks++; return; }
        catch (InvalidOperationException) { checks++; return; }
        throw new Exception("应拒绝无效注册");
    }
    static ExtensionToolDefinition Tool(Action<ExtensionToolContext, JObject, Action<JObject>> execute = null)
    {
        return new ExtensionToolDefinition { Name = "ext_MOD_bsV3s2_observe", Description = "查询扩展信息", ReadOnly = true,
            Parameters = JObject.Parse("{\"type\":\"object\",\"properties\":{},\"additionalProperties\":false}"),
            Execute = execute ?? ((ctx, args, done) => done(new JObject { ["success"] = true, ["data"] = ctx.UnitId })) };
    }
    static string Token(ExtensionToolRegistryCore registry) { return (string)registry.Snapshot()[0]["registration"]; }
    static Task<JObject> Begin(ExtensionToolRegistryCore registry, string token, string id, Action<Action> post = null)
    { return registry.Begin("ext_MOD_bsV3s2_observe", token, id, "林婉清", "NPC01", new JObject(), post ?? (action => action())); }

    static async Task Main()
    {
        var registry = new ExtensionToolRegistryCore();
        int executed = 0;
        var definition = Tool((ctx, args, done) => { executed++; done(new JObject { ["success"] = true, ["data"] = ctx.UnitId }); });
        var handle = registry.Register("MOD_bsV3s2", new[] { definition });
        string token = Token(registry);
        definition.ReadOnly = false;
        definition.Execute = null;
        Check(!registry.IsAction(definition.Name), "注册定义必须冻结");
        var snapshot = registry.Snapshot(); snapshot.Clear();
        Check(registry.Snapshot().Count == 1, "外部修改不能影响清单");
        Reject(() => registry.Register("MOD_bsV3s2", new[] { Tool() }));
        var result = await Begin(registry, token, "1");
        Check((bool)result["success"] && (string)result["data"] == "NPC01", "返回真实调用身份");
        Check(JToken.DeepEquals(result, await Begin(registry, token, "1")), "重复调用返回原结果");
        Check(executed == 1, "重复调用只执行一次");
        Check(!(bool)(await Begin(registry, "old", "2"))["success"], "旧注册不能执行");
        Check(!(bool)(await registry.Begin(definition.Name, token, "3", "名字", "", new JObject(), a => a()))["success"], "缺少准确身份拒绝执行");
        registry.RenewSession("换世界");
        Check(Token(registry) != token, "换世界必须撤销旧执行权限");
        handle.Dispose(); handle.Dispose();
        Check(registry.Snapshot().Count == 0, "换世界后旧句柄仍能正确注销");

        foreach (var variant in new[] { "owner", "name", "schema", "reserved", "timeout" })
        {
            var bad = Tool();
            if (variant == "name") bad.Name = "inspect_unit";
            if (variant == "schema") bad.Parameters["oneOf"] = new JArray();
            if (variant == "reserved") bad.Parameters["properties"] = JObject.Parse("{\"initiator_id\":{\"type\":\"string\"}}");
            if (variant == "timeout") bad.TimeoutMs = 1;
            Reject(() => registry.Register(variant == "owner" ? "bad-owner" : "MOD_bsV3s2", new[] { bad }));
            Check(registry.Snapshot().Count == 0, "无效注册不能部分生效");
        }

        ExtensionToolContext context = null;
        Action<JObject> complete = null;
        var pendingTool = Tool((ctx, args, done) => { context = ctx; complete = done; });
        using (registry.Register("MOD_bsV3s2", new[] { pendingTool }))
        {
            token = Token(registry);
            var pending = Begin(registry, token, "cancel");
            Check(!pending.IsCompleted, "异步工具不得立即报告成功");
            Check(!registry.Cancel("wrong", "cancel", "NPC01"), "不能取消其它注册的调用");
            Check(registry.Cancel(token, "cancel", "NPC01"), "显式取消");
            complete(new JObject { ["success"] = true });
            Check(!(bool)(await pending)["success"], "迟到成功不得覆盖取消");
            Check(context.Cancellation.IsCancellationRequested, "执行器收到取消信号");
            bool touched = false;
            context.Post(() => touched = true);
            Check(!touched, "取消后的主线程工作不得继续执行");
        }
        using (registry.Register("MOD_bsV3s2", new[] { Tool((c, a, d) => c.Post(() => throw new Exception("post failed"))) }))
            Check(!(bool)(await Begin(registry, Token(registry), "post-throws"))["success"], "主线程异步回调异常立即回传");
        var pendingHandle = registry.Register("MOD_bsV3s2", new[] { pendingTool });
        token = Token(registry);
        var unloaded = Begin(registry, token, "unload");
        pendingHandle.Dispose();
        Check(!(bool)(await unloaded)["success"], "卸载结束未完成调用");
        complete(new JObject { ["success"] = true });
        Check(!(bool)unloaded.Result["success"], "卸载后迟到结果无效");

        pendingTool.TimeoutMs = 100;
        using (registry.Register("MOD_bsV3s2", new[] { pendingTool }))
        {
            var timed = Begin(registry, Token(registry), "timeout");
            var winner = await Task.WhenAny(timed, Task.Delay(3000));
            Check(winner == timed && !(bool)timed.Result["success"], "异步等待有明确超时");
        }
        using (registry.Register("MOD_bsV3s2", new[] { Tool((c, a, d) => throw new Exception("boom")) }))
            Check(!(bool)(await Begin(registry, Token(registry), "throw"))["success"], "执行异常回传失败");
        using (registry.Register("MOD_bsV3s2", new[] { Tool((c, a, d) => d(new JObject())) }))
            Check(!(bool)(await Begin(registry, Token(registry), "invalid"))["success"], "无效返回不能伪装成功");

        var client = new WsClient(); var dispatcher = new MainThreadDispatcher();
        ExtensionTools.Attach(client, dispatcher);
        using (ExtensionTools.Register("MOD_bsV3s2", new[] { Tool() }))
        {
            Check(ExtensionTools.IsReady && client.LastTools.Count == 1, "注册同步到 Python");
            token = (string)client.LastTools[0]["registration"];
            var request = new JObject { ["name"] = "ext_MOD_bsV3s2_observe", ["registration"] = token,
                ["call_id"] = "rpc", ["unit_id"] = "NPC01", ["npc_id"] = "林婉清", ["arguments"] = new JObject() };
            Check((bool)(await ExtensionTools.Execute("call_extension_tool", request, dispatcher))["success"], "宿主调用接线");
            client.Disconnect();
            Check(!ExtensionTools.IsReady, "断线禁用执行");
            client.Connect();
            Check(ExtensionTools.IsReady && (string)client.LastTools[0]["registration"] != token, "重连同步新权限");
            Check(!(bool)(await ExtensionTools.Execute("call_extension_tool", request, dispatcher))["success"], "旧请求不能跨连接重放");
        }
        Check(client.LastTools.Count == 0, "卸载同步空清单");
        using (var example = new MOD_bsV3s2.SmartWorldToolExample())
        {
            example.Init(); example.Init();
            Check(ExtensionTools.IsReady && client.LastTools.Count == 1, "独立扩展示例可注册且可重复初始化");
        }
        var action = Tool(); action.ReadOnly = false;
        using (ExtensionTools.Register("MOD_bsV3s2", new[] { action }))
        {
            DeferredActionQueue.Busy = true;
            var request = new JObject { ["name"] = action.Name, ["registration"] = client.LastTools[0]["registration"],
                ["call_id"] = "busy", ["unit_id"] = "NPC01", ["arguments"] = new JObject() };
            Check(!(bool)(await ExtensionTools.Execute("call_extension_tool", request, dispatcher))["success"], "主线程忙碌时行动工具不执行");
            DeferredActionQueue.Busy = false;
            Check((bool)(await ExtensionTools.Execute("call_extension_tool", request, dispatcher))["success"], "空闲后可重新决策执行");
        }
        int continued = 0;
        var native = Tool((c, a, done) => { continued++; done(new JObject { ["success"] = true }); });
        native.ExposeToModel = false; native.NativeContinuation = true; native.ReadOnly = false;
        using (var owned = ExtensionTools.Register("MOD_bsV3s2", new[] { native }))
        {
            Check(client.LastTools.Count == 0, "原生续接工具不得进入模型清单");
            DeferredActionQueue.Busy = true;
            client.Disconnect();
            var first = await ExtensionTools.InvokeOnMainThread(owned, native.Name, new JObject(), "云含", "NPC01", "native1");
            Check((bool)first["success"], "断线和自身忙碌仍能交回原版");
            await ExtensionTools.InvokeOnMainThread(owned, native.Name, new JObject(), "云含", "NPC01", "native1");
            Check(continued == 1, "内部续接重试只执行一次");
            var crossThread = await Task.Run(() => ExtensionTools.InvokeOnMainThread(owned, native.Name, new JObject(), "云含", "NPC01", "native2"));
            Check(!(bool)crossThread["success"] && continued == 1, "后台线程不能执行原生动作");
            // 测试恢复到当前线程，模拟宿主在游戏主线程重新接线。
            ExtensionTools.Attach(client, dispatcher);
            owned.Dispose();
            Check(!(bool)(await ExtensionTools.InvokeOnMainThread(owned, native.Name, new JObject(), "云含", "NPC01", "disposed"))["success"], "已卸载句柄不能继续执行");
            DeferredActionQueue.Busy = false;
            client.Connect();
        }
        native.ExposeToModel = true;
        Reject(() => registry.Register("MOD_bsV3s2", new[] { native }));
        native.ExposeToModel = false;
        using (var own = registry.Register("MOD_bsV3s2", new[] { native }))
        {
            bool continuation;
            string before = registry.OwnedToken(own, native.Name, out continuation);
            Check(before.Length > 0 && continuation, "只有所属句柄能取得隐藏工具权限");
            registry.RenewSession("重读");
            Check(registry.OwnedToken(own, native.Name, out continuation) != before, "重读撤销旧调用令牌");
            Check(!(bool)(await registry.Begin(native.Name, before, "stale", "云含", "NPC01", new JObject(), a => a()))["success"], "旧令牌不能跨读档执行");
            Check(registry.OwnedToken(null, native.Name, out continuation) == "", "缺少所属句柄无法执行");
        }
        ExtensionTools.Detach();
        Console.WriteLine("ExtensionToolRegistryTests: " + checks + " checks passed");
    }
}

namespace AgentLoopBridge
{
    public class WsClient
    {
        public bool IsConnected = true;
        public event Action Connected, Disconnected;
        public JArray LastTools;
        public void SendRequest(string method, JObject p, Action<JObject> done)
        { LastTools = (JArray)p["tools"].DeepClone(); done(new JObject { ["ok"] = true }); }
        public void Disconnect() { IsConnected = false; Disconnected?.Invoke(); }
        public void Connect() { IsConnected = true; Connected?.Invoke(); }
    }
    public class MainThreadDispatcher
    {
        public Task<object> Enqueue(Func<object> action) { return Task.FromResult(action()); }
    }
    public static class DeferredActionQueue { public static bool Busy; public static bool ShouldQueue() { return Busy; } }
    public static class ModMain { public static void P(string text) { } }
}

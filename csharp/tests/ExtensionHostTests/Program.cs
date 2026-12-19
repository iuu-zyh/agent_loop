using System;
using System.Collections.Concurrent;
using System.Threading;
using System.Threading.Tasks;
using AgentLoopBridge;
using Newtonsoft.Json.Linq;

class Program
{
    static int checks;
    static void Check(bool ok, string why) { checks++; if (!ok) throw new Exception(why); }
    static T Pump<T>(Task<T> task, MainThreadDispatcher dispatcher)
    {
        var until = DateTime.UtcNow.AddSeconds(3);
        while (!task.IsCompleted && DateTime.UtcNow < until) { dispatcher.Pump(); Thread.Sleep(1); }
        if (!task.IsCompleted) throw new Exception("主线程调度没有完成");
        return task.GetAwaiter().GetResult();
    }
    static void Main()
    {
        var dispatcher = new MainThreadDispatcher();
        var preparation = new ExtensionPreparationCore();
        Check(preparation.Prepare("NPC01", CancellationToken.None).IsCompleted, "没有扩展时聊天不等待");
        var completion = new TaskCompletionSource<bool>();
        string preparedId = null;
        var registration = preparation.Register((id, token) => { preparedId = id; return completion.Task; });
        var preparing = preparation.Prepare("NPC01", CancellationToken.None);
        Check(!preparing.IsCompleted && preparedId == "NPC01", "准确身份交给扩展，原聊天等资料准备结束");
        completion.SetResult(true); preparing.GetAwaiter().GetResult();
        registration.Dispose();
        Check(!preparation.Registered, "卸载取消准备入口");
        var ignoredCancellation = new TaskCompletionSource<bool>();
        using (preparation.Register((id, token) => ignoredCancellation.Task))
        {
            var waiting = preparation.Prepare("NPC01", CancellationToken.None);
            preparation.Invalidate();
            bool canceled = false;
            try { waiting.GetAwaiter().GetResult(); } catch (OperationCanceledException) { canceled = true; }
            Check(canceled, "扩展忽略取消时读档也不被旧请求拖住");
        }
        using (preparation.Register((id, token) => Task.CompletedTask))
        using (var stopped = new CancellationTokenSource())
        {
            stopped.Cancel();
            bool canceled = false;
            try { preparation.Prepare("NPC01", stopped.Token).GetAwaiter().GetResult(); } catch (OperationCanceledException) { canceled = true; }
            Check(canceled, "关窗后不再启动资料准备");
        }
        var late = new TaskCompletionSource<bool>();
        var disposable = preparation.Register((id, token) => late.Task);
        var pendingPreparation = preparation.Prepare("NPC01", CancellationToken.None);
        disposable.Dispose();
        bool unloaded = false;
        try { pendingPreparation.GetAwaiter().GetResult(); } catch (OperationCanceledException) { unloaded = true; }
        Check(unloaded, "扩展卸载取消已有准备，旧注册释放不干扰新注册");
        using (preparation.Register((id, token) => Task.CompletedTask)) { disposable.Dispose(); Check(preparation.Registered, "重复卸载不移除新注册"); }
        var client = new WsClient();
        ExtensionHost.Attach(client, dispatcher);
        Check(ExtensionHost.IsReady && ExtensionHost.IsWorldActive, "世界与连接均就绪");
        Check(!ExtensionHost.HasChatPreparation && !ExtensionHost.HasPersonaGenerator,
            "独立运行时两类扩展均为可选能力");
        int requestsWithoutExtension = client.Requests;
        ExtensionHost.PrepareNpcChat("NPC01", CancellationToken.None).GetAwaiter().GetResult();
        ExtensionHost.GenerateNpcPersona("NPC01", CancellationToken.None).GetAwaiter().GetResult();
        Check(client.Requests == requestsWithoutExtension, "独立运行没有扩展时不会请求生成或等待资料");
        var reading = ExtensionHost.ReadNpcContext("NPC01");
        Check(client.Requests == 0, "后台入口不能直接读游戏或请求记忆");
        var read = Pump(reading, dispatcher);
        var context = (JObject)read["data"];
        Check((bool)read["success"] && (string)context["unit_id"] == "NPC01", "准确身份构建快照");
        Check((string)context["npc_name"] == "云含" && (string)context["world_id"] == "PLAYER01", "人物与当前存档配对");
        Check((string)context["memory"]["persona"] == "已有角色卡", "共用Python角色文本");
        Check(client.Method == "extension_memory_read" && (string)client.Args["unit_id"] == "NPC01", "薄接口传递准确人物身份");
        var preview = Pump(ExtensionHost.ReadNpcPersona("NPC01"), dispatcher);
        Check((bool)preview["success"] && preview["data"]["snapshot"] == null &&
              (bool)client.Args["persona_preview"] && (string)client.Args["unit_id"] == "NPC01",
            "提示词页按编号读共享卡预览，无需抓取实时游戏快照");
        string requestedId = null;
        var generating = new TaskCompletionSource<bool>();
        using (ExtensionHost.RegisterPersonaGenerator((id, token) => { requestedId = id; return generating.Task; }))
        {
            var generation = ExtensionHost.GenerateNpcPersona("NPC01", CancellationToken.None);
            Check(requestedId == "NPC01" && !generation.IsCompleted && !ExtensionHost.HasChatPreparation,
                "手动建卡按编号触发，和聊天预检独立");
            ExtensionHost.Invalidate();
            try { generation.GetAwaiter().GetResult(); throw new Exception("应取消旧档生成"); }
            catch (OperationCanceledException) { Check(true, "读档取消面板的旧档生成"); }
            generating.TrySetResult(true);
        }
        Check(!ExtensionHost.HasPersonaGenerator, "扩展卸载后面板可识别生成入口已移除");
        context = (JObject)Pump(ExtensionHost.ReadNpcContext("NPC01"), dispatcher)["data"];
        var appended = Pump(ExtensionHost.AppendMemory(context, "event1", "实际拒绝"), dispatcher);
        Check((bool)appended["success"] && client.Method == "extension_memory_append", "结果使用同一记忆入口");
        Check((int)client.Args["memory_epoch"] == 4 && (string)client.Args["event_id"] == "event1", "回传读时的记忆代次和事件号");
        var card = Pump(ExtensionHost.CommitPersona(context, "card1", "etag1", "自动角色卡", new JObject { ["traits"] = "谨慎" }), dispatcher);
        Check((bool)card["success"] && client.Method == "extension_persona_commit", "扩展提交角色卡走共享存取边界");
        Check((string)client.Args["world_id"] == "PLAYER01" && (string)client.Args["unit_id"] == "NPC01", "角色卡绑定准确存档和人物");
        Check((string)client.Args["expected_etag"] == "etag1" && (int)client.Args["memory_epoch"] == 4, "角色卡提交携带修订及加载代次");
        int before = client.Requests;
        var queued = ExtensionHost.ReadNpcContext("NPC01");
        ExtensionHost.Invalidate();
        Check(!(bool)Pump(queued, dispatcher)["success"] && client.Requests == before, "读档撤销排队的旧世界快照");
        Check(!(bool)ExtensionHost.AppendMemory(context, "late", "旧结果").Result["success"], "旧上下文不能写入新世界");
        Check(!(bool)ExtensionHost.CommitPersona(context, "late-card", "etag1", "旧卡", new JObject()).Result["success"], "旧上下文不能提交新角色卡");
        bool ran = false;
        var post = ExtensionHost.Post(() => ran = true);
        ExtensionHost.Invalidate();
        Pump(post.ContinueWith(_ => true), dispatcher);
        Check(!ran, "旧世界回调不会在重读后执行");
        Check(!(bool)Pump(ExtensionHost.ReadNpcContext("OTHER"), dispatcher)["success"], "不按名字猜测缺失单位");
        ModMain.WorldEntered = false;
        Check(!ExtensionHost.IsReady && !ExtensionHost.IsWorldActive, "离开世界后停止新决策");
        ModMain.WorldEntered = true;
        client.IsConnected = false;
        Check(!(bool)ExtensionHost.ReadNpcContext("NPC01").Result["success"], "断线读取立即失败");
        ExtensionHost.Detach();
        Check(!(bool)ExtensionHost.ReadNpcContext("NPC01").Result["success"], "卸载后不再调度");
        Console.WriteLine("ExtensionHostTests: " + checks + " checks passed");
    }
}

namespace AgentLoopBridge
{
    public class MainThreadDispatcher
    {
        readonly ConcurrentQueue<Action> queue = new ConcurrentQueue<Action>();
        public Task<object> Enqueue(Func<object> action)
        {
            var tcs = new TaskCompletionSource<object>(TaskCreationOptions.RunContinuationsAsynchronously);
            queue.Enqueue(() => { try { tcs.SetResult(action()); } catch (Exception e) { tcs.SetException(e); } });
            return tcs.Task;
        }
        public void Pump() { if (queue.TryDequeue(out var action)) action(); }
    }
    public class WsClient
    {
        public bool IsConnected = true;
        public int Requests;
        public string Method;
        public JObject Args;
        public void SendRequest(string method, JObject args, Action<JObject> done, int timeout)
        {
            Requests++; Method = method; Args = args;
            done(new JObject { ["ok"] = true, ["data"] = new JObject { ["persona"] = "已有角色卡", ["memory_epoch"] = 4 } });
        }
    }
    public static class ModMain { public static bool WorldEntered = true; }
    public static class ModPaths { public static string DataRoot => "fixture"; }
    public static class ExtensionToolRegistryCore { public static JObject Fail(string text) => new JObject { ["success"] = false, ["error"] = text }; }
    public class GameContext { public JObject GetL1(string name, string npcUnitId) => new JObject { ["name"] = name, ["id"] = npcUnitId }; }
}
class PropertyData { public string GetName() => "云含"; }
class UnitData { public string unitID; public PropertyData propertyData = new PropertyData(); }
class Data { public UnitData unitData = new UnitData(); }
class Unit { public Data data = new Data(); public Unit(string id) { data.unitData.unitID = id; } }
class UnitManager { public Unit GetUnit(string id) => id == "NPC01" ? new Unit(id) : null; }
class World { public Unit playerUnit = new Unit("PLAYER01"); public UnitManager unit = new UnitManager(); }
static class g { public static World world = new World(); }

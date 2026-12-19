using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;
using Newtonsoft.Json.Linq;

namespace AgentLoopBridge
{
    public sealed class ExtensionToolDefinition
    {
        public string Name { get; set; }
        public string Description { get; set; }
        public JObject Parameters { get; set; }
        public bool ReadOnly { get; set; }
        public bool ExposeToModel { get; set; } = true;
        public bool NativeContinuation { get; set; }
        public int TimeoutMs { get; set; } = 30000;
        public Action<ExtensionToolContext, JObject, Action<JObject>> Execute { get; set; }
    }

    public sealed class ExtensionToolContext
    {
        public string CallId { get; internal set; }
        public string NpcName { get; internal set; }
        public string UnitId { get; internal set; }
        public CancellationToken Cancellation { get; internal set; }
        internal Action<Action> Dispatch;
        internal Action<Exception> Fault;
        public void Post(Action action)
        {
            Dispatch(() => {
                if (Cancellation.IsCancellationRequested) return;
                try { action(); } catch (Exception e) { Fault(e); }
            });
        }
    }

    public sealed class ExtensionToolRegistration : IDisposable
    {
        private ExtensionToolRegistryCore _registry;
        internal string Owner;
        internal string Token;
        internal ExtensionToolRegistration(ExtensionToolRegistryCore registry, string owner, string token)
        { _registry = registry; Owner = owner; Token = token; }
        internal bool IsDisposed => _registry == null;
        public void Dispose()
        {
            var registry = Interlocked.Exchange(ref _registry, null);
            registry?.Unregister(Owner, Token);
        }
    }

    public sealed class ExtensionToolRegistryCore
    {
        private sealed class Entry
        {
            public string Owner, OwnerToken, Token;
            public ExtensionToolDefinition Definition;
            public JObject Schema;
        }
        private sealed class Call
        {
            public string Token;
            public readonly CancellationTokenSource Cancellation = new CancellationTokenSource();
            public readonly TaskCompletionSource<JObject> Result = new TaskCompletionSource<JObject>(TaskCreationOptions.RunContinuationsAsynchronously);
        }
        private readonly object _gate = new object();
        private readonly Dictionary<string, Entry> _tools = new Dictionary<string, Entry>(StringComparer.Ordinal);
        private readonly Dictionary<string, Call> _calls = new Dictionary<string, Call>(StringComparer.Ordinal);
        public event Action Changed;

        public ExtensionToolRegistration Register(string owner, IEnumerable<ExtensionToolDefinition> definitions)
        {
            if (owner == null || !Regex.IsMatch(owner, @"\A[A-Za-z0-9_]{1,32}\z")) throw new ArgumentException("扩展标识无效");
            var items = definitions?.ToArray();
            if (items == null || items.Length == 0) throw new ArgumentException("工具清单不能为空");
            var token = Guid.NewGuid().ToString("N");
            var pending = new Dictionary<string, Entry>(StringComparer.Ordinal);
            foreach (var d in items)
            {
                if (d == null || d.Name == null || !Regex.IsMatch(d.Name, @"\A[A-Za-z0-9_]{1,64}\z")
                    || !d.Name.StartsWith("ext_" + owner + "_", StringComparison.Ordinal)
                    || string.IsNullOrWhiteSpace(d.Description) || d.Parameters == null
                    || (string)d.Parameters["type"] != "object" || d.Execute == null
                    || d.TimeoutMs < 100 || d.TimeoutMs > 120000)
                    throw new ArgumentException("工具名称、说明、参数、执行器或超时无效");
                if (d.NativeContinuation && d.ExposeToModel)
                    throw new ArgumentException("原生续接工具必须仅供扩展内部调用");
                ValidateSchema(d.Parameters);
                // 调用方可能复用并修改定义对象，注册后必须冻结它，保证声明与执行始终对应。
                var frozen = new ExtensionToolDefinition { Name = d.Name, Description = d.Description,
                    Parameters = (JObject)d.Parameters.DeepClone(), ReadOnly = d.ReadOnly,
                    ExposeToModel = d.ExposeToModel, NativeContinuation = d.NativeContinuation,
                    TimeoutMs = d.TimeoutMs, Execute = d.Execute };
                pending.Add(d.Name, new Entry { Owner = owner, OwnerToken = token, Token = token, Definition = frozen,
                    Schema = new JObject { ["type"] = "function", ["function"] = new JObject {
                        ["name"] = frozen.Name, ["description"] = frozen.Description, ["parameters"] = frozen.Parameters } } });
            }
            lock (_gate)
            {
                if (_tools.Values.Any(e => e.Owner == owner)) throw new InvalidOperationException("扩展已注册，请先释放旧句柄");
                if (_tools.Count + pending.Count > 128) throw new InvalidOperationException("扩展工具数量超过 128");
                foreach (var item in pending) if (_tools.ContainsKey(item.Key)) throw new InvalidOperationException("工具名称冲突");
                foreach (var item in pending) _tools.Add(item.Key, item.Value);
            }
            Changed?.Invoke();
            return new ExtensionToolRegistration(this, owner, token);
        }

        internal void Unregister(string owner, string token)
        {
            string[] tokens;
            lock (_gate)
            {
                var entries = _tools.Where(x => x.Value.Owner == owner && x.Value.OwnerToken == token).ToArray();
                tokens = entries.Select(x => x.Value.Token).Distinct().ToArray();
                foreach (var entry in entries) _tools.Remove(entry.Key);
            }
            foreach (var executionToken in tokens) CancelToken(executionToken, "扩展已卸载，未完成调用已取消");
            lock (_gate)
                foreach (var id in _calls.Where(x => tokens.Contains(x.Value.Token)).Select(x => x.Key).ToArray()) _calls.Remove(id);
            Changed?.Invoke();
        }

        public JArray Snapshot()
        {
            lock (_gate) return new JArray(_tools.Where(x => x.Value.Definition.ExposeToModel).OrderBy(x => x.Key, StringComparer.Ordinal).Select(x => new JObject {
                ["owner"] = x.Value.Owner, ["registration"] = x.Value.Token,
                ["read_only"] = x.Value.Definition.ReadOnly, ["timeout_ms"] = x.Value.Definition.TimeoutMs,
                ["schema"] = x.Value.Schema.DeepClone() }));
        }

        internal string OwnedToken(ExtensionToolRegistration registration, string name, out bool continuation)
        {
            continuation = false;
            lock (_gate)
            {
                if (registration == null || registration.IsDisposed || !_tools.TryGetValue(name, out var entry)
                    || entry.Owner != registration.Owner || entry.OwnerToken != registration.Token) return "";
                continuation = entry.Definition.NativeContinuation;
                return entry.Token;
            }
        }

        public bool IsAction(string name)
        { lock (_gate) return !_tools.TryGetValue(name, out var entry) || !entry.Definition.ReadOnly; }

        public Task<JObject> Begin(string name, string token, string callId, string npc, string unitId,
                                   JObject args, Action<Action> post)
        {
            Entry entry;
            Call call;
            string key = token + ":" + unitId + ":" + callId;
            lock (_gate)
            {
                if (!_tools.TryGetValue(name, out entry) || entry.Token != token)
                    return Task.FromResult(Fail("扩展工具已撤销或注册版本不匹配"));
                if (string.IsNullOrEmpty(callId) || callId.Length > 128 || string.IsNullOrEmpty(unitId))
                    return Task.FromResult(Fail("扩展调用缺少调用编号或准确的 NPC 身份"));
                if (_calls.TryGetValue(key, out call)) return call.Result.Task;
                // 保留本次注册的执行结果，重试只能读取旧结果，不能再次产生游戏效果。
                if (_calls.Count >= 4096) return Task.FromResult(Fail("扩展调用记录已满，请重新注册扩展"));
                call = new Call { Token = token };
                _calls.Add(key, call);
            }
            var context = new ExtensionToolContext { CallId = callId, NpcName = npc, UnitId = unitId,
                Cancellation = call.Cancellation.Token, Dispatch = post,
                Fault = error => Finish(call, Fail("扩展主线程回调异常：" + error.Message)) };
            var delay = Task.Delay(entry.Definition.TimeoutMs, call.Cancellation.Token);
            delay.ContinueWith(t => { if (!t.IsCanceled) post(() => Finish(call, Fail("扩展工具执行超时"))); }, TaskScheduler.Default);
            try
            {
                entry.Definition.Execute(context, args == null ? new JObject() : (JObject)args.DeepClone(),
                    result => Finish(call, Normalize(result)));
            }
            catch (Exception e) { Finish(call, Fail("扩展执行异常：" + e.Message)); }
            return call.Result.Task;
        }

        public bool Cancel(string token, string callId, string unitId)
        {
            Call call;
            lock (_gate) _calls.TryGetValue(token + ":" + unitId + ":" + callId, out call);
            return call != null && Finish(call, Fail("扩展调用已取消"));
        }

        private void CancelToken(string token, string reason)
        {
            Call[] calls;
            lock (_gate) calls = _calls.Values.Where(c => token == null || c.Token == token).ToArray();
            foreach (var call in calls) Finish(call, Fail(reason));
        }

        public void RenewSession(string reason)
        {
            CancelToken(null, reason);
            lock (_gate)
            {
                _calls.Clear();
                foreach (var entry in _tools.Values) entry.Token = Guid.NewGuid().ToString("N");
            }
        }

        private static void ValidateSchema(JObject spec)
        {
            string type = (string)spec["type"];
            string[] types = { "object", "array", "string", "integer", "number", "boolean", "null" };
            string[] keys = { "type", "description", "properties", "required", "items", "enum", "additionalProperties" };
            if (!types.Contains(type) || spec.Properties().Any(p => !keys.Contains(p.Name)))
                throw new ArgumentException("扩展参数含不支持的类型或规则");
            if (spec["description"] != null && spec["description"].Type != JTokenType.String)
                throw new ArgumentException("参数说明必须是字符串");
            if (spec["enum"] != null && (!(spec["enum"] is JArray values) || values.Count == 0))
                throw new ArgumentException("enum 必须是非空数组");
            if (type == "array")
            {
                if (!(spec["items"] is JObject item)) throw new ArgumentException("数组缺少 items 定义");
                ValidateSchema(item);
            }
            if (type != "object") return;
            if (spec["additionalProperties"] != null && spec["additionalProperties"].Type != JTokenType.Boolean)
                throw new ArgumentException("additionalProperties 必须是布尔值");
            var properties = spec["properties"] as JObject ?? new JObject();
            if (spec["properties"] != null && !(spec["properties"] is JObject)) throw new ArgumentException("properties 必须是对象");
            if (spec["required"] != null && (!(spec["required"] is JArray required) || required.Any(x => x.Type != JTokenType.String || properties[(string)x] == null)))
                throw new ArgumentException("required 必须引用已有属性");
            foreach (var property in properties.Properties())
            {
                if (property.Name.StartsWith("__", StringComparison.Ordinal) || property.Name == "initiator" || property.Name == "initiator_id")
                    throw new ArgumentException("参数使用了宿主保留字段");
                if (!(property.Value is JObject child)) throw new ArgumentException("属性定义必须是对象");
                ValidateSchema(child);
            }
        }

        private static bool Finish(Call call, JObject result)
        {
            // 结果先定案，随后才通知取消回调，防止回调中的迟到完成反过来覆盖结果。
            if (!call.Result.TrySetResult(result)) return false;
            try { call.Cancellation.Cancel(); } catch { }
            return true;
        }
        private static JObject Normalize(JObject result)
        {
            if (result == null || result["success"]?.Type != JTokenType.Boolean)
                return Fail("扩展必须返回明确的 success 结果");
            bool ok = (bool)result["success"];
            return new JObject { ["success"] = ok, ["data"] = ok ? result["data"]?.DeepClone() : null,
                ["error"] = ok ? null : result["error"]?.Type == JTokenType.String ? (string)result["error"] : "扩展执行失败" };
        }
        public static JObject Fail(string error) { return new JObject { ["success"] = false, ["error"] = error }; }
    }
}

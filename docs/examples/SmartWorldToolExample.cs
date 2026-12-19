using System;
using AgentLoopBridge;
using Newtonsoft.Json.Linq;

namespace MOD_bsV3s2
{
    public sealed class SmartWorldToolExample : IDisposable
    {
        private ExtensionToolRegistration _registration;

        public void Init()
        {
            if (_registration != null) return;
            _registration = ExtensionTools.Register("MOD_bsV3s2", new[] {
                new ExtensionToolDefinition {
                    Name = "ext_MOD_bsV3s2_extension_info",
                    Description = "查询八荒真实世界扩展的身份和协议版本，不执行游戏行动。",
                    ReadOnly = true,
                    TimeoutMs = 30000,
                    Parameters = JObject.Parse("{\"type\":\"object\",\"properties\":{},\"additionalProperties\":false}"),
                    Execute = (context, arguments, complete) => {
                        complete(new JObject { ["success"] = true, ["data"] = new JObject {
                            ["extension"] = "MOD_bsV3s2", ["protocol"] = ExtensionTools.ProtocolVersion,
                            ["actor_unit_id"] = context.UnitId } });
                    }
                }
            });
        }

        public void Dispose()
        {
            _registration?.Dispose();
            _registration = null;
        }
    }
}

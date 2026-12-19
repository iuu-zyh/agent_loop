"""扩展工具清单与参数校验；清单只随当前游戏连接存活。"""
from copy import deepcopy
import re


_entries = {}
_KEYS = {"type", "description", "properties", "required", "items", "enum", "additionalProperties"}
_TYPES = {"object": dict, "array": list, "string": str, "integer": int,
          "number": (int, float), "boolean": bool, "null": type(None)}


def _check_schema(spec):
    if not isinstance(spec, dict) or spec.get("type") not in _TYPES:
        raise ValueError("扩展参数必须声明受支持的 type")
    if set(spec) - _KEYS:
        raise ValueError("暂不支持的参数规则: " + ", ".join(sorted(set(spec) - _KEYS)))
    if "description" in spec and not isinstance(spec["description"], str):
        raise ValueError("description 必须是字符串")
    if "enum" in spec and (not isinstance(spec["enum"], list) or not spec["enum"]):
        raise ValueError("enum 必须是非空数组")
    if spec["type"] == "object":
        props = spec.get("properties", {})
        required = spec.get("required", [])
        if not isinstance(props, dict) or not isinstance(required, list):
            raise ValueError("properties/required 类型无效")
        if any(not isinstance(k, str) or k not in props for k in required):
            raise ValueError("required 必须引用已有属性")
        # 发起方身份来自宿主，不能让模型用同名字段覆盖它。
        if any(k.startswith("__") or k in {"initiator", "initiator_id"} for k in props):
            raise ValueError("参数使用了宿主保留字段")
        if "additionalProperties" in spec and not isinstance(spec["additionalProperties"], bool):
            raise ValueError("additionalProperties 必须是布尔值")
        for child in props.values():
            _check_schema(child)
    if spec["type"] == "array":
        _check_schema(spec.get("items"))


def replace_snapshot(entries):
    """先验证整份清单再替换，避免部分注册污染正在使用的工具表。"""
    from .schemas import TOOL_ORDER
    if not isinstance(entries, list) or len(entries) > 128:
        raise ValueError("扩展工具清单必须是数组，最多 128 项")
    pending = {}
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("扩展工具定义必须是对象")
        owner, token = entry.get("owner"), entry.get("registration")
        if not isinstance(owner, str) or not re.fullmatch(r"[A-Za-z0-9_]{1,32}", owner):
            raise ValueError("扩展标识无效")
        if not isinstance(token, str) or not token or len(token) > 64:
            raise ValueError("工具注册版本无效")
        schema = entry.get("schema", {})
        fn = schema.get("function", {}) if isinstance(schema, dict) else {}
        name = fn.get("name", "")
        if (schema.get("type") != "function" or not isinstance(name, str)
                or not re.fullmatch(r"[A-Za-z0-9_]{1,64}", name)
                or not name.startswith("ext_" + owner + "_")
                or name in TOOL_ORDER or name in pending):
            raise ValueError("扩展工具名无效、重复或不属于该扩展")
        if not isinstance(fn.get("description"), str) or not fn["description"].strip():
            raise ValueError("工具必须提供用途说明")
        params = fn.get("parameters")
        _check_schema(params)
        if params["type"] != "object" or not isinstance(entry.get("read_only"), bool):
            raise ValueError("参数根类型必须是 object，read_only 必须明确为布尔值")
        timeout = entry.get("timeout_ms")
        if type(timeout) is not int or not 100 <= timeout <= 120000:
            raise ValueError("工具超时范围为 100 至 120000 毫秒")
        pending[name] = deepcopy(entry)
    _entries.clear()
    _entries.update(pending)
    return {"protocol": 1, "tools": len(pending)}


def clear():
    _entries.clear()


def snapshot():
    return deepcopy(_entries)


def get(name):
    return deepcopy(_entries.get(name))


def is_action(name):
    entry = _entries.get(name)
    # 被撤销的旧模型调用也不能绕过忙碌闸。
    return name.startswith("ext_") and (entry is None or not entry["read_only"])


def argument_error(entry, args):
    def check(spec, value, path):
        kind = spec["type"]
        if not isinstance(value, _TYPES[kind]) or (kind in {"integer", "number"} and isinstance(value, bool)):
            return f"参数 {path} 应为 {kind}"
        if "enum" in spec and value not in spec["enum"]:
            return f"参数 {path} 不在允许取值中"
        if kind == "object":
            props = spec.get("properties", {})
            if any(k not in value for k in spec.get("required", [])):
                return f"参数 {path} 缺少必填项"
            if spec.get("additionalProperties") is False and set(value) - set(props):
                return f"参数 {path} 含未声明的字段"
            for key in props.keys() & value.keys():
                error = check(props[key], value[key], path + "." + key)
                if error:
                    return error
        if kind == "array":
            for i, item in enumerate(value):
                error = check(spec["items"], item, f"{path}[{i}]")
                if error:
                    return error
        return ""
    return check(entry["schema"]["function"]["parameters"], args, "arguments")

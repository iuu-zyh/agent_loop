"""Contracts for real serialized settings prefab and presenter ownership, not a C# visual fallback."""
import json
import os
import re
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT/"csharp"/"UI"
CONTENT = "BG/PageLlm/Scroll/Viewport/Content/"
GGBH = Path("E:/SteamLibrary/steamapps/common/鬼谷八荒")
WSL = Path("/mnt/e/SteamLibrary/steamapps/common/鬼谷八荒")
PROJECT = Path("Mod/modFQA/资源修改教程/ResBuildABProject")
PREFAB = Path(os.environ["AGENT_LOOP_CONFIG_PREFAB"]) if "AGENT_LOOP_CONFIG_PREFAB" in os.environ else (
    (GGBH if os.name == "nt" else WSL) / PROJECT / "Assets/Resources/UI/UIConfigAi.prefab"
)
ROWS={
    "Connection": ("BaseUrl", "ApiKey", "Model", "Headers", "Image", "Reasoning"),
    "Interaction": ("InitiativeEnabled", "DailyChance", "NpcCooldownDays", "NpcCooldownReal",
        "MinInterval", "LowThresh", "LowHalve", "RoomSpeakers", "Portrait"),
    "Memory": ("CompactionEnabled", "CtxWindow", "ThresholdRatio", "RetainRatio"),
    "Advanced": ("Port", "Timeout", "LlmTimeout", "LlmTimeoutNs", "LlmBudget", "LlmRetries"),
}
TOGGLES = set(("Image","InitiativeEnabled","LowHalve","Portrait","CompactionEnabled"))
SCRIPT = {
    "Text":"5f7201a12d95ffc409449d95f23cf332",
    "InputField":"d199490a83bb2b844b9695cbf13b01ef",
    "Button":"4e29b1a8efbd4b44bb3f3716e73f07ff",
    "ScrollRect":"1aa08ab6e0800fa44ae55d278d1423e3",
    "Image":"fe87c0e1cc204ed48ad3b37840f39efc",
    "Toggle":"9085046f02f69544eb97fd06b6048fe2",
    "Fitter":"3245ec927659c4140ac4f8d17403cc18",
    "Vlg":"59f8146938fff824cb5fd77236b75775",
}

class Asset:
    def __init__(self,path):
        self.raw=path.read_text(encoding="utf-8-sig")
        self.docs={num:(kind,body) for kind,num,body in re.findall(
            r"(?ms)^--- !u!(\d+) &(-?\d+)(?: stripped)?\n(.*?)(?=^--- !u!|\Z)",self.raw)}
        self.tree={}
        for id,(kind,body) in self.docs.items():
            if kind=="224" and self.ref(body,"m_Father")=="0":
                self.walk(id,"")
    @staticmethod
    def value(body,key):
        m=re.search(r"(?m)^  "+re.escape(key)+r": *(.*)$",body)
        return m[1] if m else ""
    @classmethod
    def ref(cls,body,key):
        m=re.search(r"fileID: (-?\d+)",cls.value(body,key))
        return m[1] if m else "0"
    def walk(self,rid,prefix):
        r=self.docs[rid][1]
        go=self.docs[self.ref(r,"m_GameObject")][1]
        name=self.value(go,"m_Name")
        p=f"{prefix}/{name}" if prefix else name
        assert p not in self.tree, f"duplicate path {p}"
        self.tree[p]=(go,r)
        block=re.search(r"(?m)^  m_Children:.*\n((?:  - \{fileID: -?\d+\}\n)*)",r)[1]
        for c in re.findall(r"fileID: (-?\d+)",block):
            self.walk(c,p)
    def g_r(self,p):
        return self.tree["UIConfigAi/"+p]
    def active(self,p):
        return self.value(self.g_r(p)[0],"m_IsActive")=="1"
    def comp(self,p,kind):
        go,_=self.g_r(p)
        for id in re.findall(r"component: \{fileID: (-?\d+)\}",go):
            doc=self.docs[id][1]
            if ("guid: "+SCRIPT[kind]) in self.value(doc,"m_Script"):
                return doc
        raise KeyError((p,kind))
    def text(self,p):
        raw=self.value(self.comp(p,"Text"),"m_Text")
        return json.loads(re.sub(r"\\x([\da-fA-F]{2})", lambda m: "\\u00" + m[1], raw)) if raw.startswith('"') else raw

@pytest.fixture
def config_prefab():
    if not PREFAB.is_file():
        pytest.skip("配置预制件不可用；可指定 AGENT_LOOP_CONFIG_PREFAB")
    return Asset(PREFAB)

def test_settings_runtime_binds_only():
    cfg="\n".join((UI/x).read_text(encoding="utf-8") for x in
                  ("AbConfigPanel.cs","ConfigPresenter.cs","HoverTip.cs"))
    for banned in ("new GameObject(", "AddComponent<Image>", "AddComponent<Text>", "AddComponent<Button>",
                   "BuildTooltipTemplate(", "EnsureDecimalInput(", "EnsureScrollInputTarget(", "RelabelRow(",
                   ".fontSize =", ".color ="):
        assert banned not in cfg
    assert not (UI/"ConfigUiBuilder.cs").exists()
    assert 'UnityEngine.Object.Instantiate(template)' in cfg
    assert 'ClickUtils.Attach(GetButton(_refs?.NoticeButton)' in cfg

def test_every_existing_field_is_still_in_the_asset(config_prefab):
    for section,rows in ROWS.items():
        assert config_prefab.active(CONTENT+section)==(section=="Connection")
        for row in rows:
            p=CONTENT+section+"/"+row+"Row/"
            kind="Toggle" if row in TOGGLES else "InputField"
            config_prefab.comp(p+("ToggleBg" if row in TOGGLES else "Input"),kind)
            assert config_prefab.text(p+"Label")
            if kind=="InputField":
                assert not config_prefab.active(p+"Input/ErrorState"),p
    assert not config_prefab.active(CONTENT+"Connection/ReasoningRow")
    assert not config_prefab.active("BG/PagePrompt")
    assert not config_prefab.active("BG")
    assert not config_prefab.active("BG/FileItem")
    assert not config_prefab.active("Tooltip")
    assert config_prefab.value(config_prefab.comp(CONTENT+"Connection/ApiKeyRow/Input","InputField"),"m_ContentType")=="7"

def test_decimal_fields_keep_fractional_data(config_prefab):
    for section,row in (("Interaction","MinInterval"),("Memory","RetainRatio"),("Memory","ThresholdRatio"),
        ("Advanced","Timeout"),("Advanced","LlmTimeout"),("Advanced","LlmTimeoutNs"),("Advanced","LlmBudget")):
        item=config_prefab.comp(CONTENT+section+"/"+row+"Row/Input","InputField")
        assert config_prefab.value(item,"m_ContentType")=="3"
        assert config_prefab.value(item,"m_CharacterValidation")=="2"
    for section,row in (("Advanced","Port"),("Advanced","LlmRetries"),("Interaction","RoomSpeakers")):
        item=config_prefab.comp(CONTENT+section+"/"+row+"Row/Input","InputField")
        assert config_prefab.value(item,"m_ContentType")=="2"

def test_settings_nav_actions_and_prompts_own_visual_components(config_prefab):
    for i,t in enumerate(("TabLlmBtn","TabInteractionBtn","TabMemoryBtn","TabAdvancedBtn","TabPromptBtn")):
        p="BG/Tabs/"+t
        assert config_prefab.active(p+"/Selected")==(i==0)
        config_prefab.comp(p,"Button")
    for p in ("BG/Title/NoticeBtn","BG/ConfigActions/TestLlmBtn","BG/ConfigActions/SaveLlmBtn",
        "BG/PagePrompt/NewNpcBtn","BG/PagePrompt/SavePromptBtn","BG/PagePrompt/ResetPromptBtn",
        "BG/PagePrompt/DeletePromptBtn","BG/FileItem"):
        config_prefab.comp(p,"Button")
    for p in ("BG/PageLlm/Scroll","BG/PagePrompt/FileScroll","BG/PagePrompt/PromptInput"):
        d=config_prefab.comp(p,"ScrollRect")
        assert config_prefab.ref(d,"m_Content")!="0"
        assert config_prefab.ref(d,"m_Viewport")!="0"
        assert config_prefab.value(config_prefab.comp(p,"Image"),"m_RaycastTarget")=="1"
    for p in ("BG/Status","BG/StatusOk","BG/StatusWarn","Tooltip/TooltipText"):
        config_prefab.comp(p,"Text")
    for kind in ("Vlg","Fitter"):
        with pytest.raises(KeyError):
            config_prefab.comp("BG/PagePrompt/PromptInput/Viewport/Content",kind)

def test_label_contract_is_serialized(config_prefab):
    assert config_prefab.text("BG/Title/TitleLabel")=="智能体设置"
    assert "首字" in config_prefab.text(CONTENT+"Advanced/LlmTimeoutRow/Label")
    assert "整" in config_prefab.text(CONTENT+"Advanced/LlmBudgetRow/Label") or "总" in config_prefab.text(CONTENT+"Advanced/LlmBudgetRow/Label")
    assert "0 = 不设限" in config_prefab.text(CONTENT+"Advanced/LlmBudgetRow/Input/Placeholder")
    assert config_prefab.text("BG/PagePrompt/ResetPromptBtn/Label")=="重置为默认"
    for p in config_prefab.tree:
        try:
            txt=config_prefab.text(p.split("/",1)[1])
        except (KeyError, IndexError):
            continue
        assert not re.search(r"(?<![A-Za-z])AI(?![A-Za-z])",txt), (p,txt)

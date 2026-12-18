"""The same production prefab consumed by AbContactPanel must satisfy its serialized contract."""

import os
import re
from pathlib import Path

import pytest

from test_contact_ui_contract import _go_at, _mod, PREFAB


def production():
    p = Path(os.getenv("AGENTLOOP_CONTACT_PREFAB", str(PREFAB)))
    if not p.is_file():
        pytest.skip("Unity AB project not available")
    return _mod().Prefab(p.read_text(encoding="utf-8-sig"))


def test_real_relation_prefab_owns_controls_selection_and_data_templates():
    pf = production()
    rel = "/UIContactAi/BG/ContactRelations"
    for name in ("All", "Friend", "Partner", "Family", "Sworn", "Master", "Disciple", "Enemy", "Manage"):
        for path in ("", "/Label", "/Selected", "/Selected/Label"):
            _go_at(pf, rel + "/" + name + path)
    for path in ("Compact", "Expanded", "Actions/Builtin/Import", "Actions/Builtin/Add",
                 "Actions/Custom/Add", "Actions/Custom/Delete", "Input/Field",
                 "Input/Confirm", "Input/Cancel", "Create"):
        _go_at(pf, rel + "/" + path)
    for root, paths in {
        "ContactRelationMenu": ("List/Empty", "RowTemplate/Label", "RowTemplate/Selected/Label",
                                "Page/Prev", "Page/Label", "Page/Next", "Create"),
        "ContactRelationImport": ("Title", "List/Overflow", "RowTemplate/Name", "RowTemplate/Check",
                                  "All", "Confirm/Label", "Cancel"),
    }.items():
        prefix = "/UIContactAi/BG/" + root
        assert pf.field(_go_at(pf, prefix), "m_IsActive") == "0"
        assert pf.field(_go_at(pf, prefix + "/RowTemplate"), "m_IsActive") == "0"
        for path in paths:
            _go_at(pf, prefix + "/" + path)
    for capacity, count in (("MenuCapacity", 6), ("ImportCapacity", 10)):
        obj = _go_at(pf, "/UIContactAi/BG/ContactRelationLayout/" + capacity)
        assert len(pf.children(pf.rt_of_go(obj))) == count
    for layout in ("ListDefault", "ListFilters", "ListActions", "MenuCompact", "MenuExpanded", "StatusGroup"):
        _go_at(pf, "/UIContactAi/BG/ContactRelationLayout/" + layout)


def pair(s):
    m = re.fullmatch(r"\{x: ([-\d.]+), y: ([-\d.]+)\}", s)
    assert m, s
    return tuple(map(float, m.groups()))


def test_production_prefab_main_tab_and_contact_row_geometry():
    pf = production()
    bg = "/UIContactAi/BG"
    rt = pf.rt_of_go(_go_at(pf, bg))
    assert pair(pf.field(rt, "m_SizeDelta")) == (500, 800)
    marker = _go_at(pf, bg + "/ContactRelationLayout/StatusGroup")
    assert pair(pf.field(pf.rt_of_go(marker), "m_AnchoredPosition"))[1] == 44
    for i, name in enumerate(("TabFriendBtn", "TabRecentBtn", "TabTempBtn", "TabGroupBtn")):
        tab = pf.rt_of_go(_go_at(pf, bg + "/Tabs/" + name))
        left = pair(pf.field(tab, "m_AnchorMin"))[0]
        right = pair(pf.field(tab, "m_AnchorMax"))[0]
        # The historical prefab used stretch segments; the known alternate is fixed 75px slots.
        if left != right:
            assert (left, right) == (i / 4, (i + 1) / 4)
        else:
            assert pair(pf.field(tab, "m_AnchoredPosition"))[0] in (75 * i, 75 * i + 37.5)
            assert pair(pf.field(tab, "m_SizeDelta"))[0] == 75
    remove = _go_at(pf, bg + "/ContactItem/RemoveBtn")
    assert pf.field(remove, "m_IsActive") == "0"
    assert pf.field(_go_at(pf, bg + "/ContactItem/RemoveBtn/ConfirmIcon"), "m_IsActive") == "0"
    timestamp = _go_at(pf, bg + "/ContactItem/RowTime")
    assert pf.field(timestamp, "m_IsActive") == "0"
    text = _mod().find_text_comp(pf, timestamp)
    assert pf.field(text, "m_RaycastTarget") == "0"

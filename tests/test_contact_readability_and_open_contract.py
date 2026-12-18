"""Runtime UI wiring; visual appearance/IL2CPP timing still need actual game testing."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "csharp" / "UI"


def method(file, signature):
    source = (ROOT / file).read_text(encoding="utf-8")
    start = source.index("{", source.index(signature))
    depth = 0
    for i in range(start, len(source)):
        depth += (source[i] == "{") - (source[i] == "}")
        if depth == 0:
            return source[start:i + 1]
    raise AssertionError(signature)


def test_live_category_shares_row_direction_without_resurrecting_removed_people():
    category = method("ContactPresenter.cs", "private List<ContactEntry> BuildCategoryRows()")
    assert "ContactStore.CategoryMembers(_catFilter)" in category
    assert "ContactStore.CategoryRemoved(_catFilter)" in category
    assert "ContactStore.IsHidden(c.Name)" in category
    assert "TryCurrentRowRelation(c, currentPlayer" in category
    assert "ShowLiveMatch(_catFilter" in category
    assert "shown.Add(c.Name)" in category
    assert "byId.TryGetValue(unitId, out found)" in category
    assert "byName.TryGetValue(name, out found)" in category
    assert "TryCurrentRowRelation(e, g.world.playerUnit" in method("ContactPresenter.cs", "private static string SubOf(")


def test_first_paint_and_batched_rows_do_not_keep_a_stale_plan():
    show = method("ContactPresenter.cs", "public void Show()")
    assert "Time.frameCount + 1" in show
    assert "BuildRelations()" not in show
    assert "RestoreWarmContacts()" in show and "PumpContactRows()" in show
    assert show.index("RestoreWarmContacts()") < show.index("RenderCurrent()")
    assert "ContactContent.gameObject.SetActive(false)" not in show
    restore = method("ContactPresenter.cs", "private bool RestoreWarmContacts()")
    assert "ModMain.WorldIdentityAvailable" in restore
    assert "_warmWorld != _viewWorld" in restore
    assert "_warmRevision != ContactStore.ViewRevision" in restore
    assert "CopyPreviewEntry" in restore
    assert "ContactStore.ManualLoaded" in restore and "ContactStore.ManualContactNames" in restore
    assert "ContactStore.WorldUnknown" in restore
    pump = method("ContactPresenter.cs", "private void PumpContactRows()")
    assert "RowBatchMax" in pump and "Stopwatch.GetTimestamp()" in pump
    assert "RenderContactRow(" in pump
    clear = method("ContactPresenter.cs", "private void ClearContentRows(")
    retire = method("ContactPresenter.cs", "private static void RetireContactRow(")
    assert "_queuedRows = null;" in clear and "RetireContactRow(" in clear
    assert "SetParent(null, false)" in retire
    assert "_queuedRows = null;" in method("ContactPresenter.cs", "public void Hide()")
    on_open = method("ContactPresenter.cs", "private void RefreshAfterOpen()")
    assert on_open.count("_avatarWarmupPending = true;") == 1
    assert "QueueAvatarWarmup(" not in on_open


def test_typography_uses_readable_text_from_the_same_panel():
    font = method("ChatUiBuilder.cs", "public static Font ResolveReadableFont(")
    assert "SupportsChinese(bodySample.font)" in font
    assert "Microsoft YaHei UI" in font and "SimHei" in font
    contact = method("ContactPresenter.cs", "private void BindCategoryUi()")
    assert "new ContactRelationRefs(" in contact
    for source in ("private void BindCategoryUi", "private bool UpdateRelationChoices",
                   "private void RebuildCatDropdown", "private void RebuildImportRows"):
        assert "ApplyReadableFont(" not in method("ContactPresenter.cs", source)
    chat = method("ChatItemViews.cs", "public static void Bind(ChatWindowRefs refs)")
    assert 'Find("NpcBubble")' in chat
    for panel in ("refs.StepGroupTemplate", "ThinkGroup", "SummaryGroup", "refs.ToolPanel"):
        assert "ApplyReadableFont(" + panel in chat


def test_authored_filters_own_all_controls_and_layout():
    bind = method("ContactPresenter.cs", "private void BindCategoryUi()")
    assert "ContactCategoryCore.BuiltinNames.Length + 2" in bind
    assert "ClickUtils.Attach(GetButton(view.Manage)" in bind
    assert "ClickUtils.Attach(GetButton(view.Create)" in bind
    update = method("ContactPresenter.cs", "private void UpdateFilterBar()")
    assert "CloseCatDropdown()" in update
    assert "r.ListDefault" in update and "r.ListActions" in update and "r.ListFilters" in update
    assert "top.y = marker.anchoredPosition.y" in update
    refs = (ROOT / "ContactRelationRefs.cs").read_text(encoding="utf-8")
    assert '"Actions/Builtin' in refs and '"Actions/Custom' in refs
    assert 'Visible(active, selected)' in refs
    pick = method("ContactPresenter.cs", "private bool UpdateRelationChoices()")
    assert not any(s in bind + pick for s in ("Instantiate(", "MakeImage(", "new GameObject(", "new Color("))


def test_custom_filter_menu_uses_template_and_keeps_full_names_without_mask():
    drop = method("ContactPresenter.cs", "private void RebuildCatDropdown()")
    assert "r.MenuCapacity" in drop
    assert "string cat = customs[i];" in drop and "SetFilter(cat)" in drop
    assert "Instantiate(r.MenuRow)" in drop
    assert "ContactRelationRefs.Label(row, cat)" in drop
    assert "prev.interactable" in drop and "next.interactable" in drop
    clear = method("ContactPresenter.cs", "private static void ClearRelationRows(")
    assert "row.SetActive(false);" in clear and "SetParent(null, false)" in clear
    assert "ScrollRect" not in drop and "RectMask2D" not in drop


def test_import_confirmation_uses_template_and_full_set_for_select_all():
    rows = method("ContactPresenter.cs", "private void RebuildImportRows()")
    assert "Instantiate(r.ImportRow)" in rows and "r.ImportCapacity" in rows
    assert "r.ImportOverflow" in rows and 'Go(row.transform, "Check")' in rows
    select = method("ContactPresenter.cs", "private void ImportSelectAll()")
    assert "_importChecked.AddRange(_importNeed)" in select


def test_mirror_updates_keep_present_rows_and_do_not_refresh_contacts_from_rooms():
    rebuild = method("ContactPresenter.cs", "private void RebuildRows(")
    assert rebuild.index("if (_rowMode != mode)") < rebuild.index("ClearContentRows(")
    assert rebuild.index("if (!desired.Contains(pair.Key))") < rebuild.index("RetireContactRow(")
    pump = method("ContactPresenter.cs", "private void PumpContactRows()")
    assert pump.index("if (!_contactRows.TryGetValue(key") < pump.index("RenderContactRow(")
    assert "UpdateContactRow(row, entry" in pump
    rooms = method("ContactPresenter.cs", "private void RequestRooms()")
    assert "world != ContactStore.WorldRevision" in rooms
    assert "request != _roomRequestSeq" in rooms
    assert "if (ShowingRoomRows()) RenderCurrent()" in rooms


def test_world_change_discards_live_rows_before_reacquiring_new_world():
    update = method("ContactPresenter.cs", "private void Update()")
    assert update.index("_viewWorld != ContactStore.WorldRevision") < update.index("ResetRows()")
    assert update.index("ResetRows()") < update.index("_openRefreshFrame = Time.frameCount + 1")
    assert "MergeHeardIntoContacts()" not in method("ContactPresenter.cs", "private void MergeVisibleContacts()")
    render = method("ContactPresenter.cs", "private void RenderCurrent()")
    assert render.index("_tab == Tab.Temp") < render.index("MergeHeardIntoContacts()")

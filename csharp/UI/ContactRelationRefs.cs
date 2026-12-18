using UnityEngine;
using UnityEngine.UI;

namespace AgentLoopBridge
{
    /// <summary>Only names, types, and state for the authored contacts prefab.</summary>
    internal sealed class ContactRelationRefs
    {
        internal static readonly string[] ChoicePaths = {
            "All", "Friend", "Partner", "Family", "Sworn", "Master", "Disciple", "Enemy"
        };

        internal readonly GameObject Bar, Compact, Expanded, Actions, Builtin, Custom, InputRow;
        internal readonly GameObject Manage, Create, Import, AddBuiltin, AddCustom, Delete;
        internal readonly GameObject OkButton, CancelButton;
        internal readonly InputField Input;
        internal readonly GameObject[] Choices;
        internal readonly GameObject Menu, MenuRow, MenuEmpty, MenuPage, MenuPrev, MenuNext, MenuCreate;
        internal readonly RectTransform MenuRt, MenuCompact, MenuExpanded, ListDefault, ListFilters, ListActions, StatusGroup;
        internal readonly Transform MenuList;
        internal readonly Text MenuPageLabel;
        internal readonly int MenuCapacity, ImportCapacity;
        internal readonly GameObject ImportPanel, ImportRow, ImportAll, ImportConfirm, ImportCancel;
        internal readonly Transform ImportList;
        internal readonly Text ImportTitle, ImportOverflow, ImportConfirmText;

        internal ContactRelationRefs(Transform bg)
        {
            var bar = bg.Find("ContactRelations");
            Bar = Go(bar); Compact = Go(bar, "Compact"); Expanded = Go(bar, "Expanded");
            Actions = Go(bar, "Actions"); Builtin = Go(bar, "Actions/Builtin"); Custom = Go(bar, "Actions/Custom");
            InputRow = Go(bar, "Input"); Input = Comp<InputField>(bar, "Input/Field");
            OkButton = Go(bar, "Input/Confirm"); CancelButton = Go(bar, "Input/Cancel");
            Manage = Go(bar, "Manage"); Create = Go(bar, "Create");
            Import = Go(bar, "Actions/Builtin/Import"); AddBuiltin = Go(bar, "Actions/Builtin/Add");
            AddCustom = Go(bar, "Actions/Custom/Add"); Delete = Go(bar, "Actions/Custom/Delete");
            Choices = new GameObject[ChoicePaths.Length];
            for (int i = 0; i < Choices.Length; i++) Choices[i] = Go(bar, ChoicePaths[i]);

            var layout = bg.Find("ContactRelationLayout");
            ListDefault = Rect(layout, "ListDefault"); ListFilters = Rect(layout, "ListFilters");
            ListActions = Rect(layout, "ListActions"); MenuCompact = Rect(layout, "MenuCompact");
            MenuExpanded = Rect(layout, "MenuExpanded");
            StatusGroup = Rect(layout, "StatusGroup");
            MenuCapacity = layout?.Find("MenuCapacity")?.childCount ?? 0;
            ImportCapacity = layout?.Find("ImportCapacity")?.childCount ?? 0;

            var menu = bg.Find("ContactRelationMenu");
            Menu = Go(menu); MenuRt = menu == null ? null : UiRects.Of(menu);
            MenuList = menu?.Find("List"); MenuRow = Go(menu, "RowTemplate"); MenuEmpty = Go(menu, "List/Empty");
            MenuPage = Go(menu, "Page"); MenuPrev = Go(menu, "Page/Prev"); MenuNext = Go(menu, "Page/Next");
            MenuPageLabel = Comp<Text>(menu, "Page/Label"); MenuCreate = Go(menu, "Create");

            var import = bg.Find("ContactRelationImport");
            ImportPanel = Go(import); ImportList = import?.Find("List"); ImportRow = Go(import, "RowTemplate");
            ImportTitle = Comp<Text>(import, "Title"); ImportOverflow = Comp<Text>(import, "List/Overflow");
            ImportAll = Go(import, "All"); ImportConfirm = Go(import, "Confirm"); ImportCancel = Go(import, "Cancel");
            ImportConfirmText = Comp<Text>(import, "Confirm/Label");
        }

        internal bool Ready
        {
            get
            {
                if (Bar == null || Compact == null || Expanded == null || Actions == null || Builtin == null ||
                    Custom == null || Input == null || Manage == null || Create == null || Import == null ||
                    AddBuiltin == null || AddCustom == null || Delete == null || OkButton == null ||
                    CancelButton == null || ListDefault == null || ListFilters == null || ListActions == null ||
                    Menu == null || MenuList == null || MenuRow == null || MenuCapacity <= 0 ||
                    MenuPage == null || MenuPrev == null || MenuNext == null || MenuCreate == null ||
                    MenuPageLabel == null || MenuEmpty == null || MenuCompact == null || MenuExpanded == null ||
                    ImportPanel == null || ImportList == null || ImportRow == null || ImportCapacity <= 0 ||
                    ImportAll == null || ImportConfirm == null || ImportCancel == null || ImportTitle == null ||
                    ImportConfirmText == null || ImportOverflow == null)
                    return false;
                for (int i = 0; i < Choices.Length; i++) if (Choices[i] == null) return false;
                return true;
            }
        }

        internal static GameObject Go(Transform parent, string path = null) =>
            parent == null ? null : (path == null ? parent : parent.Find(path))?.gameObject;

        internal static T Comp<T>(Transform parent, string path) where T : Component =>
            parent == null ? null : parent.Find(path)?.GetComponent<T>();

        private static RectTransform Rect(Transform parent, string path)
        {
            var node = parent?.Find(path);
            return node == null ? null : UiRects.Of(node);
        }

        internal static void Visible(GameObject obj, bool show)
        {
            if (obj != null && obj.activeSelf != show) obj.SetActive(show);
        }

        internal static void Select(GameObject obj, bool selected)
        {
            if (obj == null) return;
            var active = Go(obj.transform, "Selected");
            if (active == null) return;
            Visible(Go(obj.transform, "Label"), !selected);
            Visible(active, selected);
        }

        internal static void Label(GameObject obj, string label)
        {
            if (obj == null) return;
            var normal = Comp<Text>(obj.transform, "Label");
            var selected = Comp<Text>(obj.transform, "Selected/Label");
            if (normal != null) normal.text = label;
            if (selected != null) selected.text = label;
        }
    }
}

# Unity UI 源文件覆盖层

在已有资源工程（Unity 2020.3.9f1）内，将本目录下的 Assets/Resources/UI 合并到同名目录。保留 prefab 的 .meta，以维持资源 GUID。这里不包含原资源工程、贴图、字体、脚本包或构建后的 AssetBundle；预制件依赖原项目已有的资源和 GUID，不能单独导入空项目使用。应用后先检查 Unity 中有无丢失引用，再按 docs/release/rebuild-ab-checklist.md 构建对应 Windows 资源包。

- UIChatAi：工具、输入/编辑、气泡等组件；「可做的事」使用矩形裁切。
- UIConfigAi：设置布局，保留原模型配置读写与连接检查。
- UIContactAi：关系筛选、分类按钮和名单模板。
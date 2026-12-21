# Windows 桌面应用

桌面包使用 pywebview 加载 React 生产构建，并包含独立的后端和维护工具。正常启动时只需双击 `ItemTrackingSystem.exe`，应用会启动它自己打包的后台；关闭窗口时请求安全关闭，并且只等待/管理本应用创建的后台进程。

普通打包默认使用 MockCamera 和 FakeDetector。加入独立 YOLO 识别程序、模型与 connection.json 后，可以使用真实摄像头和原 YOLOv8n 模型。真实桌面版可在“设置 → 摄像头连接”保存视频地址，不必编辑随包配置。

地址按“启动环境变量 → 本机用户配置 → 随包 connection.json”优先级读取。本机地址保存在 `%LOCALAPPDATA%\ItemTrackingSystem\desktop.camera.json`，与数据目录偏好、检测记录分开。保存只验证地址格式，不连接设备、不改变当前画面；手动停止后台再启动，或重开软件后生效。日志导出的临时重启继续使用原地址。存在启动环境变量覆盖时，界面会说明原因并禁止覆盖。

类别设置仅列出当前模型支持的类别，可按名称筛选；不提供任意新增类别。旧配置中不支持的类别会提示处理，未经用户确认不会写回。最后出现查询以类别为单位，不区分同类个体、不预测消失位置。

## 构建环境

- Windows x64。
- 使用项目 `.venv` 中的 Python；若不存在，构建脚本会通过 `py -3.12` 创建。也可通过 `-PythonExe` 显式指定 Python 3.12 环境。仓库当前锁定依赖以 Python 3.12 Windows x64 为测试基线。
- Node.js/npm。
- 目标电脑须安装 Microsoft Edge WebView2 Runtime；应用包暂不内嵌该 Runtime。

在仓库根目录 PowerShell 执行：

```powershell
.\scripts\Build-Desktop.ps1
```

脚本执行 `npm ci`、React 生产构建、安装固定后端及桌面构建依赖，并用 PyInstaller 分别生成桌面主程序、后台程序和维护工具。完整目录输出为：

```text
desktop\dist\ItemTrackingSystem\
  ItemTrackingSystem.exe
  frontend\
  runtime\ItemTrackingBackend\
  runtime\ItemTrackingMaintenance\
  README.md
```

把整个 `ItemTrackingSystem` 文件夹复制到目标 Windows 电脑，双击其中的 `ItemTrackingSystem.exe`。这是一种免安装目录包，不是单文件 exe 或安装向导。为避免覆盖已有交付物，若目标输出目录已存在，脚本会停止；请先手动移动或删除该次生成的旧包。

也可显式指定 Python 或输出位置：

```powershell
.\scripts\Build-Desktop.ps1 -PythonExe '.\.venv\Scripts\python.exe' -OutputDirectory '.\artifacts'
```

已安装全部依赖时可跳过依赖安装（仍会执行前端构建和打包）：

```powershell
.\scripts\Build-Desktop.ps1 -SkipInstall
```

不要把 `.venv`、`node_modules` 或个人运行数据复制到交付包中。真实识别包通过显式 ModelPath 参数包含原模型，模型和运行库不计作原创代码，也不上传代码仓库。PyInstaller 打包不等同于最终安装程序；快捷方式、卸载器和签名仍需另行制作安装器。

## 真实 YOLO 目录包

识别程序使用已有 YOLO 环境单独构建，主后台保留 Python 3.12。先在隔离的 YOLO 打包环境中安装 PyInstaller，再执行：

```powershell
.\scripts\Build-YoloWorker.ps1 -PythonExe '<YOLO打包环境的python.exe>' -OutputDirectory '<识别程序输出目录>'
.\scripts\Build-Desktop.ps1 -PythonExe '<后端打包环境的python.exe>' -OutputDirectory '<桌面包输出目录>' -SkipInstall -YoloWorkerDirectory '<识别程序输出目录>\ItemTrackingYolo' -ModelPath '.\models\yolov8n.pt' -CameraSource 'http://<树莓派IP>:8080/video'
```

真实识别包额外包含 runtime/ItemTrackingYolo、models/yolov8n.pt 和 connection.json；不需要原来的 Python 环境。支持的显卡可由独立识别程序自动选择，CUDA 不可用时使用 CPU，性能需要在目标电脑复测。connection.json 中 camera_kind 为 opencv、camera_source 为实际视频地址；无此配置时默认仍是模拟模式。完整适配说明见 docs/YOLO_INTEGRATION.md。

## 使用及控制器合同

桌面操作区调用 `start()`、`stop()`、`open_data_dir()`、`export_logs(destination)`、`set_data_dir(path)` 和 `shutdown()`，返回格式统一为 `{ok, message, data}`。目录选择和日志保存位置选择由原生对话框提供。预览和识别启停仍由 HTTP API 控制。

- 打包模式下 `start()` 启动随包提供的后台进程；`stop()` 向该后台请求 `/api/shutdown`，等待进程正常退出。不会按端口查找或终止其他程序。
- 开发模式不创建后台进程，也不接管手动启动的服务。需要另开终端运行后端进行开发联调。
- 默认数据目录为 `%LOCALAPPDATA%\ItemTrackingSystem\data`。选择其他已存在目录后，路径保存在 `%LOCALAPPDATA%\ItemTrackingSystem\desktop.json`，下次启动应用时生效；不会在线迁移数据库。
- 日志导出会先安全停止本应用后台，再调用随包维护工具获取数据目录锁完成导出，之后按原状态重启后台。导出应选择数据目录以外的新 `.zip` 文件。
- 后台启动后会固定本次的数据目录。修改目录偏好不会改变当前的打开目录、日志导出和日志维护重启；只有下次手动启动后台或重新打开软件时才应用新目录。旧数据不会自动迁移。
- 桌面已启用 CSV 下载，历史页点击“导出 CSV”后由 WebView2 弹出保存对话框，取消对话框不会保存文件。实际原生对话框行为需在 Windows 桌面人工确认。
- 如需更改演示源，可在启动应用前设置 `TRACKING_CAMERA_KIND`（`mock` 或 `opencv`）、`TRACKING_CAMERA_SOURCE` 和 `TRACKING_PORT`。当前包的实际摄像头、模型适配器能力仍取决于打包时包含的后端实现。

## 验证

### 时间显示与导出

检测历史、最近记录及类别最后出现查询统一显示北京时间（UTC+8），不依赖目标电脑的时区设置。历史页开始/结束时间也按北京时间解释，再转换为 UTC 查询；跨日、跨年自动换算。

数据库、API 与 CSV 的原始时间不因此改写。CSV 保留带时区的 ISO 时间：`+00:00` 或 `Z` 表示 UTC，换算北京时间需加 8 小时；`+08:00` 已是北京时间，不要重复加 8 小时。无时区的第一版历史时间按原后端合同解释为北京时间；无法解析的界面时间显示 `—`。

前端测试和类型检查见仓库根目录 README。`python -m pytest desktop/test_bridge.py -q` 验证控制器；只有在 Windows 图形桌面环境中双击打包 exe 并检查 1366×768 窗口、预览、目录选择、日志导出和安全关闭，才算完成桌面烟雾验收。

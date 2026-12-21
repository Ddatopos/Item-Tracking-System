# 基于神经网络的物品示踪系统 V1.0

## 教师评审入口

本分支对应 V1.0 本地集成版，包含 Windows 桌面应用、React 界面、检测记录、历史导出、类别最后出现查询及树莓派视频接入。桌面界面可通过评审演示包打开。

- 界面入口是 [App.tsx](frontend/src/App.tsx)。[总览](frontend/src/components/OverviewPage.tsx)、[识别设置](frontend/src/components/SettingsPage.tsx)、[检测历史](frontend/src/components/EventHistory.tsx) 和 [类别最后出现](frontend/src/components/ItemTracking.tsx) 对应用主要界面的操作。
- [后台启动](backend/run.py)、[视频与推理调度](backend/tracking/runtime.py)、[API](backend/tracking/api.py) 和 [事件存储](backend/tracking/repository.py) 对应从取帧到记录、查询和导出的处理流程。
- [YOLO 适配](backend/tracking/yolo_detector.py)、[桌面启动器](desktop/app.py)、[桌面控制桥接](desktop/bridge.py) 与 [树莓派采集服务](device/raspberry_pi/server.py) 说明设备、识别进程和桌面应用的连接方式。

Windows 离线评审包中的模拟摄像头和演示检测器会生成杯子记录。用具有 WebView2 Runtime 的 Windows x64 电脑解压后，双击 ItemTrackingSystem.exe。可在「历史」中查询 cup 最近一次出现，并尝试导出 CSV。真实识别接入见 [YOLOv8n 接入说明](docs/YOLO_INTEGRATION.md)。

[Windows 评审包下载页](https://github.com/Ddatopos/Item-Tracking-System/releases)

![当前历史查询界面，模拟数据](docs/review-ui.png)


家庭本地物品检测与最后出现记录系统。后端提供摄像头运行控制、MJPEG 预览、后台推理、SQLite 检测事件、类别查询和 CSV 兼容；React + TypeScript 前端提供运行总览、实时预览、识别设置、检测历史和最后出现查询。

系统通过统一 HTTP API 与后端交互。前端不直接访问摄像头、运行检测模型或读取后端数据库/CSV。真实摄像头和真实检测模型是否可用，取决于本机设备及后端适配器配置；Mock 演示不代表真实硬件或模型已完成验收。

## 本机启动

### 后端

在仓库根目录打开 PowerShell：

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements-lock.txt
.\.venv\Scripts\python.exe backend/run.py --camera mock --demo --start --infer --dev-proxy
```

这会启动模拟摄像头和显式启用的演示检测器，并信任 CRA 开发代理。默认服务地址为 `http://127.0.0.1:5000`。关闭服务可在终端按 `Ctrl+C`；API 也提供 `POST /api/shutdown`。

真实设备/模型由后端通过配置或工厂适配器接入，具体选项参阅[后端操作手册](docs/OPERATIONS.md)和[API 文档](docs/API.md)。不带 `--demo` 且未配置检测器时，推理启动会明确报错，而不是模拟成功。

### 前端

另开 PowerShell 终端：

```powershell
cd frontend
npm install
npm start
```

浏览器打开 `http://localhost:3000`。CRA proxy 将 `/api/...` 请求转发到本地 Flask 服务；后端开发联调时需启用 `--dev-proxy`。

前端默认请求真实后端。若只需演示界面，可在启动前显式启用 Mock：

```powershell
$env:REACT_APP_USE_MOCK = "true"
npm start
```

关闭 Mock 或修改环境变量后，需重启前端开发服务器。Mock 模式使用本地模拟状态、设置、事件和图片，不验证后端连通性、真实视频源或检测器。

### 前端验证命令

在 `frontend` 目录运行：

```powershell
npx tsc --noEmit
npm test -- --watchAll=false
npm run build
```

### Windows 桌面演示

Windows 免安装桌面包构建脚本会生成包含 React 生产资源、pywebview 桌面主程序、受控后台进程和维护工具的目录包：

```powershell
.\scripts\Build-Desktop.ps1
```

构建完成后双击 `desktop\dist\ItemTrackingSystem\ItemTrackingSystem.exe` 即可启动，不需要额外打开后端终端。目标电脑需安装 Microsoft Edge WebView2 Runtime。构建环境、输出目录、桌面控制器、安全关闭及当前演示能力说明见[桌面应用说明](desktop/README.md)。


## 前端功能

- **总览**：后端、摄像头、预览和推理状态；MJPEG 预览启停、错误反馈和重试；最近事件自动刷新。
- **设置**：检测类别、置信度阈值、推理频率、事件合并间隔和模型输入尺寸；显示只读模型/摄像头配置；控制后台识别。
- **历史**：类别、摄像头和时间筛选；分页浏览检测事件；查看原图/标注图；导出 CSV。
- **寻物查询**：按类别查询最后一次出现记录和图片。

详细接口以[后端 API 文档](docs/API.md)为准；前端接口说明见[前端 HTTP 接口说明](frontend/docs/HTTP接口协议草案.md)。

## 其他文档

| 文档 | 内容 |
| --- | --- |
| [操作手册](docs/OPERATIONS.md) | 安装、启动、数据管理、备份和故障排查 |
| [API](docs/API.md) | 路由、字段、错误格式和兼容说明 |
| [架构](docs/ARCHITECTURE.md) | 视频链路、线程、数据库和关闭流程 |
| [交付报告](docs/DELIVERY.md) | 交付状态、测试结果和未完成事项 |
| [依赖说明](docs/DEPENDENCIES.md) | 固定版本、第三方许可和原创边界 |
| [历史 README](docs/README-v1-reference.md) | 第一版基线参考 |

运行数据保存在默认 `runtime` 目录或 `--data-dir` 指定目录，不应提交到仓库。旧 CSV 和图片迁移方式见[操作手册](docs/OPERATIONS.md)。

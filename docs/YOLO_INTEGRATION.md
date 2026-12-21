# YOLOv8n 实际识别接入

本地版本复用孙正群原来的 yolov8n.pt，不训练或更换模型。原 main_system.py 和 process_service.py 保留原样，新的适配器直接接收电脑后端的 BGR 视频帧，返回唯一公共 DetectionEvent；后端统一保存 SQLite、原图、标注图并导出 CSV。

## 进程与环境

后台保留 Python 3.12 和已有锁定依赖；原识别环境为 Python 3.9.25、Ultralytics 8.3.232、PyTorch 2.0.0+cu118、TorchVision 0.15.1+cu118、NumPy 1.26.4、OpenCV 4.8.1。它们通过专属标准输入输出管道通信，不开放额外推理网络端口，不把不同 Python 版本的 site-packages 混在一起。

模型在识别进程中加载并预热一次。默认自动选择 CUDA 或 CPU，可用 TRACKING_YOLO_DEVICE 指定。后台只发送当前待识别帧，传递类别、阈值和输入尺寸；识别进程不访问摄像头、数据库或 CSV。进程响应和管道写入均有超时；失败会停止本软件创建的识别进程，并显示推理异常，需要重新启动后台加载模型。普通退出使用关闭消息并等待进程结束。

模型 SHA256 为 31e20dde3def09e2cf938c7be6fe23d9150bbbe503982af13345706515f2ef95，模型版本字段为 yolov8n.pt@31e20dde3def。模型支持的 80 类来自 model.names；选择或输入类别只做过滤，不会让模型学习新的类别。

## 源码启动

在项目根目录设置实际路径后，用后端环境启动：

```powershell
$env:TRACKING_YOLO_PYTHON = '<原YOLO环境的python.exe>'
$env:TRACKING_MODEL_PATH = '<本地yolov8n.pt完整路径>'
$env:TRACKING_YOLO_DEVICE = 'auto'
<后端环境的python.exe> backend/run.py --camera opencv --source http://<树莓派IP>:8080/video --room 宿舍 --port 17520 --data-dir <独立数据目录> --frontend-dir frontend/build --detector-factory tracking.yolo_detector:create_yolo_detector --start --infer
```

省略 --infer 可先预览再从界面启动识别。不要给真实识别启动命令加 --demo。生产源码安装与最终目录包构建分开；打包步骤见 desktop/README.md。

## 接口与文件

- GET /api/model/classes 返回真实类别、available=true 和 simulated=false。
- /api/status 返回模型哈希标识、实际推理次数、推理耗时和错误，不把模拟结果当作真实检测。
- 事件复用原帧的 frame_id、camera_id、room、captured_at，坐标采用原图像素 xyxy；输出框限定在原图内。
- 检测器源码为 backend/tracking/yolo_detector.py、yolo_worker.py 和 yolo_protocol.py。
- .pt、运行配置、verification/ 测试数据和打包文件由 gitignore 排除；第三方库和权重不计作原创代码。

## 验证范围

适配器自动测试不依赖 CUDA，验证协议、真实类别过滤、帧元数据、框边界、异常启动、超时、进程关闭和重复调用复用。真实模型在原猫图片及树莓派画面上另行测试。一次样例识别通过不代表所有类别的准确率或同类个体区分能力。测试照片和 CSV 只保存在本地 verification/，不上传 GitHub。

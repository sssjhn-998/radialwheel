# 快捷轮盘 RadialWheel

快捷轮盘是 Windows 上的双环快捷启动工具。按住 Ctrl，静止长按鼠标左键约 350 毫秒，内环选择分类，外环选择快捷项。松开左键执行，移回中心可取消。

- 可配置程序、Windows 快捷方式、组合键和截图操作。
- 双击系统托盘图标打开控制中心，管理分类、快捷项、外观和登录自启动。
- 默认配置保存在 `%APPDATA%\RadialWheel\config.json`，也可以用 `--config` 指定另一个文件。首次运行会读取默认配置，仓库提供了 [配置示例](config.example.json)。

## 从源码运行

在 Windows 10 或 11 的 PowerShell 中运行以下命令。建议使用 64 位 Python 3.13，与原版构建环境一致。

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

## 构建 Windows x64 便携版

```powershell
.\.venv\Scripts\python.exe -m pip install PyInstaller==6.19.0
.\.venv\Scripts\python.exe branding.py
.\.venv\Scripts\python.exe -m PyInstaller --noconsole --onefile --name RadialWheel --icon icons\radialwheel.ico app.py
```

构建输出为 `dist\RadialWheel.exe`。使用 `--preview <PNG 路径>` 或 `--settings-preview <PNG 路径>` 可以导出界面预览。

## 源码来源

这份源码从原版 `RadialWheel.exe` 中的 Python 3.13 字节码恢复。12 个模块重新编译后，230 个代码对象与原版的指令、操作数和异常处理结构一致。比较时忽略源码行号以及编译器合并指令的差异。原始注释和格式在编译时已丢失。

原版 EXE 的 SHA-256 为 `aa41231e7a9563bad79fb9f076a053f69f20e8a5a0a805d0f7eb0ae984f91a59`。

## 许可证

本项目采用 [GNU GPL v3.0](LICENSE)。图形界面使用 [PySide6](https://doc.qt.io/qtforpython-6/)。

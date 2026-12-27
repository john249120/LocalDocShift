# LocalDocShift · 文档转档助手

[![Windows 基础检查](https://github.com/john249120/LocalDocShift/actions/workflows/windows.yml/badge.svg?branch=main)](https://github.com/john249120/LocalDocShift/actions/workflows/windows.yml) · **v1.4.0** · Windows x64 · [AGPL-3.0-or-later](LICENSE)

在同一个队列里批量转换文档、表格、幻灯片、PDF、图片和音频。每个文件可以选择不同的输出格式，也可以把多份 PDF 和图片合成一本手册。

[下载源码 ZIP](https://github.com/john249120/LocalDocShift/archive/refs/heads/main.zip) · [开发环境与构建](docs/环境配置.md) · [使用说明](docs/使用说明.md) · [报告问题](https://github.com/john249120/LocalDocShift/issues/new/choose)

> **便携版尚未发布。** 当前公开的是源码，解压后没有可直接运行的 EXE。第三方组件的[再分发核对](docs/第三方许可说明.md)仍在进行。便携版发布后可在 [Releases](https://github.com/john249120/LocalDocShift/releases) 下载。

![同一批次将简报、手册和封面转为三份文件](assets/results.png)

*当前版本的真实界面。演示目录和三个输入文件均为本次测试创建。DOCX → PDF、PDF → DOCX、PNG → PDF 在这一批中均已完成。*

## 第一次使用

**只有源码**　先看[环境配置](docs/环境配置.md)。使用 D 盘上的 Python 3.14 和锁定依赖启动 `app.py`。完整构建还需要自行准备三套外部工具，源码压缩包不含这些引擎。

### 便携版发布后如何安装

<details>
<summary>展开查看校验、解压和快捷方式设置</summary>


1. 发布后在 [Releases](https://github.com/john249120/LocalDocShift/releases) 的 v1.4.0 附件中 选择 `LocalDocShift-v1.4.0-portable.zip`。GitHub 的 Source code 归档不含运行环境。
2. 对照可信发布说明验证 SHA-256。本次候选包摘要为 `e3faede7714b59295051362024051825851e33054cec1f7bc4ba30600f7fbfab`。不同构建不能沿用此值。
3. 首次安装把 ZIP 解压到 D 盘根目录，得到 `D:\LocalDocShift\LocalDocShift.exe`。不要在 C 盘运行。已有安装时，先确认是否更新，关闭并备份整个旧目录，保留 data 和 output。
4. 在当前用户桌面新建“文档转档助手”快捷方式，目标和图标选上述 EXE，起始位置设为 `D:\LocalDocShift`。双击启动，无需另装 Python、Office、WPS 或转换引擎。

[校验、安装与升级步骤](docs/环境配置.md) · [给部署 Agent 的指令](docs/发布说明.md)

</details>

### 开始转换

1. 等待引擎检测，拖入文件或文件夹。左栏按行调整“转为”，中栏打开“完整计划”检查顺序和跳过项。
2. 确认输出位置，按 Ctrl+Enter。默认写到程序旁的 `output`，同名文件自动加编号，默认不覆盖。
3. 双击右栏结果检查内容。失败时点“详情”，解决问题后重试。扫描页、复杂表格和特殊字体请逐页核对。

<details>
<summary>查看主界面、逐文件选择和整理窗口</summary>

![等待添加文件](assets/home.png)

![每行独立选择目标](assets/queue.png)

![调整合并顺序和导出参数](assets/organize.png)

</details>

## 哪些文件可以处理

下表来自格式规则。目标列表排除源格式和别名，能识别扩展名不保证所有文件变体都能转换。专用音频的真实平台流程未验证。

|类型|输入|输出|
|---|---|---|
|文字|DOC DOCX WPS ODT RTF TXT HTML HTM|PDF DOCX DOC ODT RTF TXT HTML|
|表格|XLS XLSX ET ODS CSV|PDF XLSX XLS ODS CSV|
|演示|PPT PPTX DPS ODP|PDF PPTX PPT ODP|
|PDF|PDF|DOCX TXT JPG PNG|
|单帧图片|JPG JPEG PNG WebP BMP TIF TIFF|PDF JPG PNG WebP BMP TIFF|
|普通音频|MP3 FLAC M4A M4B AAC OGG OGA OPUS WAV AIFF AIF WMA APE ALAC|MP3 FLAC WAV M4A OGG OPUS|
|专用音频|MGG、MFLAC、QMC 系列、NCM、KGG 等，详见[格式表](localdocshift/formats.py)|同普通音频，取决于授权和客户端|

“图片 / PDF 整理”可混排合并、拆分、提取指定页和无损压缩。压缩没有收益时不生成更大的副本。带密码 PDF 需要合法打开密码，**输出不加密**。

不提供扫描 OCR、PDF 转 PPT/Excel、Word 与 PPT 互排、宏启用或带密码 Office 文档转换。CSV 导出仅保留首表。WPS 原生格式只作输入。更多边界见[常见问题](docs/常见问题.md)。

## 隐私与迁移

> 文档在本机处理。**专用音频可能联网，默认未禁用。** 新版 QQ 音乐文件可能涉及读取客户端登录配置和进程内存，向平台发送账号认证信息及歌曲标识。其他平台可能读取本机客户端数据库。底栏常驻提示，转换前不逐次确认。仅处理有权转换的材料，使用前核对服务条款。可在设置禁用专用音频和账号访问。

程序、设置、缓存和输出放在 D 盘。部署脚本另涉及 C 盘桌面快捷方式，系统与外部查看器可能保留历史。关闭程序再整目录复制，升级前备份 `data` 和 `output`。自选绝对路径会保留，点“恢复默认”可跟随新目录。不要把用过的目录发给别人。

## 自动化检查

[Windows 工作流](https://github.com/john249120/LocalDocShift/actions/workflows/windows.yml) 在推送与拉取请求时检查 Python 语法、版本、文档相对链接，并用合成文件验证清单和便携包。绿色状态只代表这些检查通过。实际转换、签名和升级仍需在带引擎的 Windows 环境中验收。

## 从哪里继续

|目标|入口|
|---|---|
|操作与排错|[使用说明](docs/使用说明.md) · [配置与参数](docs/配置与参数说明.md) · [常见问题](docs/常见问题.md)|
|了解实现|[项目架构](docs/项目架构.md) · [二次开发指南](docs/二次开发指南.md)|
|构建与核验|[环境配置](docs/环境配置.md) · [变更记录](CHANGELOG.md)|
|参与和报告|[贡献指南](CONTRIBUTING.md) · [安全说明](SECURITY.md)|

`app.py` 启动 PySide6 界面，`localdocshift/` 负责队列和独立任务。LibreOffice 处理办公文档，PyMuPDF、pdf2docx、Pillow 处理 PDF 和图片，FFmpeg 处理普通音频。`tests/` 提供合成测试，`scripts/` 负责 PyInstaller 构建与校验。以上链接和预览图面向源码仓库，便携包内另有[离线使用说明](docs/便携版.md)、许可证和第三方来源资料。

## 许可与致谢

感谢上述项目以及 mflac2mp3、Unlock Music CLI 等上游贡献者。参见[第三方许可说明](docs/第三方许可说明.md)与[原始来源记录](THIRD_PARTY_NOTICES.md)。第三方组件保留各自许可。项目自有代码采用 [AGPL-3.0-or-later](LICENSE)。第三方的许可证及平台授权条件仍需分别遵守。

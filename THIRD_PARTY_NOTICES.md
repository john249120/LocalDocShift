# 第三方组件、版本与来源

本包面向本机使用。以下信息来自本机后端说明及发行包内的原始许可证与元数据。重新分发时请同时审查各组件的许可、对应源码及告知义务。

* LibreOffice 26.8.4.1 来自已部署的 [The Document Foundation Windows x64 发行包](https://download.documentfoundation.org/libreoffice/stable/26.8.4/win/x86_64/)，使用便携解包目录。[源码](https://github.com/LibreOffice/core)。保留 engine/libreoffice/LICENSE.html、license.txt、NOTICE、CREDITS.fodt 等原始文件，包括 MPL 2.0 及其列出的其他组件许可。
* [Artifex pdf2docx](https://github.com/ArtifexSoftware/pdf2docx) 0.5.13，MIT。原文见 _internal/pdf2docx-0.5.13.dist-info/licenses/LICENSE。
* [Artifex PyMuPDF](https://github.com/pymupdf/PyMuPDF) 2.3 和 MuPDF，GNU AGPL v3 或 Artifex 商业许可。原文见 _internal/pymupdf-2.3.dist-info/licenses/GNU_AFFERO_GPL_3.0.txt 及 _internal/pymupdf-2.3.dist-info/COPYING。
* [StructuralRecomposition/mflac2mp3](https://github.com/StructuralRecomposition/mflac2mp3) 的 QQ 音乐解密核心 `qqmusic_decrypt.py`（AGPL-3.0-or-later；上游 [dylan121322/qqmusic-decrypt](https://github.com/dylan121322/qqmusic-decrypt)）。随附许可证和 NOTICE 见 engine/audio/mflac2mp3-LICENSE.txt、mflac2mp3-NOTICE.txt；该组件的源码副本位于 engine/audio/source/qqmusic_decrypt.py。
* FFmpeg（本机 GPL 构建版本 N-127054-g9d3f0f2c58-20261001，[ffmpeg.org](https://ffmpeg.org/)），随附 engine/ffmpeg/bin/ffmpeg.exe 和 ffprobe.exe，用于音频格式转换；许可证见 engine/ffmpeg/FFmpeg-LICENSE.txt，构建参数见 engine/compliance/FFmpeg-build.txt，尚未取得可确认匹配的完整对应源码。
* [Unlock Music CLI](https://git.um-react.app/um/cli) v0.2.20（本机二进制内嵌版本，未独立验证官方发行包），MIT。随附 engine/unlock-music/um.exe 与 LICENSE。它负责其他平台加密音频（NCM、KGM/KGG、KWM、XM、X2M/X3M 等）的解密；历史材料记录的 Windows amd64 压缩包 SHA-256 为 `a539b4f0ccb2c3238f977218693a99682d170eb700b012cf447f6f1cfe82cf88`。
* [Python 3.14.8](https://www.python.org/)，PSF。使用 [Qt for Python / PySide6](https://www.qt.io/qt-for-python) 6.12.1 的动态库及 Shiboken，开源版按相应模块的 LGPL/GPL 等条款提供。[PyInstaller](https://pyinstaller.org/) 6.22.3 用于构建，包含引导程序例外条款。
* 转换依赖包括 python-docx、lxml、NumPy、OpenCV、fontTools、pywin32 等。项目 requirements.lock 记录开发与测试环境的精确版本，部分仅用于构建或测试。
* 本包未随附 WPS Office、wps-cli、Microsoft Office 或任何原桌面应用的素材与代码。WPS 仅用于本机测试生成样本，正式转换不调用其 COM 接口。

## 本机核验补充

* 图片处理使用 Pillow 13.0.0（MIT-CMU，含第三方编解码依赖），见 https://github.com/python-pillow/Pillow 及 engine/compliance/Pillow。
* engine/compliance/components.json 列出实际程序、运行库和主要引擎的 SHA-256，以及构建环境组件版本、项目来源和已收集的许可文本位置。构建环境条目不代表所有模块都会在运行时加载。随包 FFmpeg 的版本及构建参数见 FFmpeg-build.txt。
* Qt / PySide6 动态库的发行元数据列出 LGPL-3.0 或 GPL 选项。LGPL-3.0.txt 取自随包 LibreOffice 许可汇编，GPL v3 见 engine/ffmpeg/FFmpeg-LICENSE.txt。商业许可引用文件不代表已取得商业授权。用户可在相应许可允许范围内替换兼容的动态库。
* QQ 组件包含本地 TLS 安全修订，见随附 NOTICE。现有源码、许可和本机散列不证明官方发行包来源。FFmpeg 及其依赖的对应源码、Qt 相关源码交付、Unlock Music 压缩包到本机文件的对应关系及 AGPL 整体分发条件均需发布前单独核实。本包尚未完成公开再分发审核。

## F12 核验范围与待办

engine/compliance/inventory.json 覆盖程序、运行库、引擎、许可资料与根目录发行说明，不包含清单自身、用户输出、日志或设置。清单的 SHA-256 须从可信渠道独立核对。components.json 另列本机 ZIP 文件比对结果、CLI 内嵌 Go 模块和提交标识。仅有版本声明或本机散列不足以鉴别上游发布者。requirements.lock 是本次使用的依赖锁定表，环境依赖不等于全部静态链接库。
 
* FFmpeg 与 FFprobe 各自的编译参数见 FFmpeg-build.txt、FFprobe-build.txt。archive_evidence.ffmpeg 存在时，表示两项 EXE 及许可文件已与本地 ZIP 比对。还应从构建提供方取得对应源码、补丁、依赖和构建说明，核对 GPL 分发条件。https://ffmpeg.org/legal.html
* Unlock Music CLI 的版本和提交取自二进制元数据。archive_evidence.um 缺失表示尚未核对历史记录所指的发行包。Go 依赖列表只记录内嵌标识，第三方依赖许可另需核对。
* PyMuPDF/MuPDF 与随附 AGPL 组件需根据实际分发方式评估源码交付和许可兼容性。Artifex 授权仅适用于合同列明的组件。https://artifex.com/licensing
* Qt / PySide6 的许可、动态库替换和对应源码交付见 https://www.qt.io/development/open-source-lgpl-obligations 。LibreOffice 许可汇编见 engine/libreoffice/license.txt。安装前的完整性检查不限制用户依法替换兼容库。
* 组件清单标记 pending 表示没有完成对外分发审查。代码签名也不代表已经获得第三方分发许可。

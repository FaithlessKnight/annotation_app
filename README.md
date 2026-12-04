# Annota · 本地图像标注工作台

一个基于本人在图像标注工作中编写的脚本集合中实现的桌面浏览器应用。把「导入图片 → 标注 → 统一标签 → 检查 → 导出」串在一个界面里。界面使用中文，采用低饱和绿色和三栏画布布局。

## 启动

Windows 下双击仓库根目录的 **启动标注工作台.bat**。保持终端窗口打开，在浏览器访问：

**http://127.0.0.1:8765/**

启动脚本会寻找 Python 3.10 及以上版本；无需 pip、Node.js 或联网安装依赖。若未找到 Python，可设置环境变量 `ANNOTAPYTHON` 为实际的 `python.exe` 路径。

也可以手动运行：

```powershell
python annotation_app/server.py
# 换端口或指定工作数据目录
python annotation_app/server.py --port 8766 --data "D:/annotation-data"
```

按 Ctrl+C 停止服务。重新启动后，应用会自动载入最近创建的项目；其他项目可从左侧「数据」页面打开。仅监听本机 127.0.0.1，不依赖外部图片、字体、API 或 CDN。

## 使用流程

1. 点击「导入数据集」，选择图片文件夹，或一次选择多张图片和对应的 LabelMe JSON。支持中文路径与子文件夹。
2. 选择类别，在画布上使用矩形、多边形或关键点工具。选择工具可移动对象、拖动顶点；右侧可改类别和删除对象。
3. 按 Ctrl+S 保存；切换图片、切换页面前会保存已有对象。未闭合的多边形需先 Enter 完成或 Esc 取消。关闭网页前请保存。
4. 点击「完成复核并下一张」推进进度。空标注也可复核，作为负样本。
5. 在「工具」预览并执行标签改名，或使用「质检」定位问题；点击问题会返回对应图片。
6. 点击「导出标注」，选择格式和可选标签筛选条件，下载包含图片、标注和报告的 ZIP。

欢迎页的「用库里的手掌图片试一试」使用库内 `ImgTurnUp/images/images0403` 的三张图片建立工作副本。当前体验项目中的标注仅用于交互验证，不能作为训练真值。

## 导入规则

- 图片支持浏览器可解码的 JPG、JPEG、PNG、WebP、BMP、GIF。GIF 仅适合静态图片；TIFF 和视频暂不支持。
- 标注格式为 LabelMe JSON；YOLO TXT、COCO、CVAT XML 的导入尚未实现。
- 优先使用同目录同名 JSON，再匹配 JSON 的 `imagePath`，最后尝试唯一文件主名。`images/` 与 `json/` 分目录可通过路径或唯一主名配对。
- 多个候选、同名不同扩展名、损坏 JSON 或无法匹配的文件不会强行配对，原文件保留并在质检页提示。
- 图片实际尺寸由浏览器读取。若 JSON 尺寸不同，不自动缩放坐标，提示人工核对；完成复核表示已核对此提示。带 EXIF 旋转的旧数据应额外核对图像方向和坐标。
- 保留原 JSON 自定义字段、对象 flags 和 group_id；工作副本重写 `imagePath`，去掉冗余的 `imageData`。纯 imageData、没有独立图片的 JSON 暂不支持。
- 单个文件最多 100 MB，依次上传；首版适合个人中小规模数据集，尚无缩略图缓存、分页和后台任务队列。

## 导出格式

| 格式 | 行为 |
| --- | --- |
| LabelMe | 保留全部已载入形状和自定义字段，每张图片与 JSON 位于独立目录，可重新导入本应用或 LabelMe |
| YOLO detection | 只转换有效且未越界的 rectangle，坐标归一化；类别编号顺序见 classes.txt；其他类型写入跳过报告 |
| Label Studio | 转换 rectangle / polygon / point；提供 tasks.json、label_config.xml 和本地文件服务配置说明；其他形状写入跳过报告 |

标签筛选针对**包含该类别的图片**，该图片内的其他对象也会保留，避免漏掉训练对象。所有图片按 UUID 隔离，`export_report.json` 保存 UUID 与源路径的对应关系。

YOLO 包是检测框交换格式，尚未生成训练集划分或训练 YAML；训练前需自行整理 images / labels。Label Studio 需要在其自身配置本地文件根目录与标注界面，解压包中的 README.txt 提供说明。

## 数据与恢复

```text
annotation_app/data/<project-id>/
  project.json                 项目、标签类别、状态、版本、最近操作
  uploads/                     按导入相对路径保存的原始副本
  annotations/<image-id>.json  当前工作标注
  backups/<timestamp>/         保存前的工作标注版本
  backups/rename_<timestamp>/  批量改名前的工作标注版本
```

应用只修改自己的工作副本，源文件留在原位置。保存、批量改名前自动备份；多个窗口写同一图片时会检查版本，旧页面会收到错误而不是覆盖更新。

需要恢复某张标注时，先停止服务并备份整个项目目录，再将所需备份复制到 `annotations/` 中对应 UUID 的 JSON。项目计数与状态也需同步更新；首版尚未提供图形化历史恢复，建议日常直接备份整个 `data/` 目录。删除项目、任务协作、用户权限和云同步未实现。

## 已复用的库内代码

- `批量更改label名.py` 的 `rename_labels_in_file`：在已备份的工作副本中改名。
- `重复标签查询.py` 的 `find_duplicate_labels`：同名多实例提示，而非直接判定错误。
- `convert_labelme_to_labelstudio.py` 的 `_convert_shape`：复用矩形、多边形和关键点转换；重新组织任务，不引用原脚本中的固定账号字段。
- 标签统计、图片配对、筛选打包、JSON 可视化和质量检查围绕现有脚本的工作方式重新实现为应用服务。

视频抽帧、感知哈希相似分组、清晰度分类、MediaPipe 手掌转正和 AI 图像编辑暂未接入，工具页明确标识为后续能力，原有脚本保持原样。

## 验证

```powershell
python -m unittest discover -s annotation_app -p "test_*.py" -v
```

7 项集成测试覆盖导入配对、中文路径、歧义与损坏 JSON、原始副本保留、版本冲突、保存备份、标签合并、未使用类别持久化、负样本复核、重复图片、坐标异常、三类导出及 HTTP 主流程。

还通过浏览器验证了矩形、关键点、多边形绘制、顶点调整、选择、撤销重做、切图保存、复核、标签批处理和质检交互。

产品结构与下一阶段设计见 [DESIGN.md](DESIGN.md)。

演示图[preview1.png](preview/preview1.png)、[preview2.png](preview/preview2.png)、[preview3.png](preview/preview3.png)、[preview4.png](preview/preview4.png)
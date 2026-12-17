# 弹幕绘画机器人

基于抖音直播弹幕/礼物输入，驱动悬挂式墙画机（V-plotter）自动绘制简笔画。

## 功能特性

- **功能一：刷礼物触发** — 观众刷指定礼物（默认：小心心/玫瑰/棒棒糖）→ 系统激活 → 发弹幕点画 → 机器自动绘制
- **画幅双规格**：A4（210×297mm）/ A3（297×420mm），弹幕带"A3"字样自动切换
- **素材双来源**：
  1. 预置 50 个分类简笔画素材（动物/自然/食物/物品/图形）
  2. AI 生成图片 → 自动转为线条 → 入库为可绘制素材
- **串口直连**：USB 连接 Arduino 固件，实时逐行发送 GCode，每行确认流控
- **Web 控制台**：实时弹幕流、任务队列、绘制进度、串口探测、素材管理

## 硬件要求

- 悬挂式墙画机（V-plotter），双 28BYJ-48 步进电机 + 舵机抬笔/落笔
- Arduino UNO + CNC Shield（或等效驱动板）
- USB 数据线连接电脑

## 固件刷写

使用 `firmware/Walldraw_Serial.ino`（原版固件升级串口模式）：

1. 打开 Arduino IDE，加载 `Walldraw_Serial.ino`
2. 安装依赖库：TinyStepper_28BYJ_48 / Servo / SD / U8g2（与原固件一致）
3. 选择板子：Arduino Uno，端口：对应 COM 口
4. 上传

固件新增 M 指令（与后端握手）：
- `M100` → 回复 `OK READY`
- `M101` → 开始一单
- `M102` → 结束/中止
- `M110` → 回零抬笔
- `M120` → 蜂鸣提示

## 环境准备

要求：**Windows 10/11**（串口驱动在 Windows 上最省事）、**Python 3.10+**、可选 **Node.js 18+**。

### 1. Python 依赖

```bash
# 建议使用虚拟环境（可选）
python -m venv .venv
.venv\Scripts\activate

pip install -r requirements.txt
```

`requirements.txt` 包含：fastapi / uvicorn / pydantic / pillow / numpy / requests / pyserial / websocket-client / websockets / python-multipart。

### 2. Node.js + jsdom（连接抖音直播间才需要）

抖音弹幕的 `X-Bogus` 签名由 `danmaku/sign.js` 在 Node 环境中完成，需要 jsdom：

```bash
# 1. 安装 Node.js 18+（https://nodejs.org），安装时保持默认"加入 PATH"
# 2. 在项目根目录（danmu_painter）执行
npm install jsdom
```

脚本按以下顺序自动查找 Node，通常无需配置：

1. 环境变量 `DANMU_PAINTER_NODE`（node.exe 完整路径）、`DANMU_PAINTER_NODE_PATH`（jsdom 所在 node_modules 目录）
2. 系统 PATH 中的 `node`
3. 常见安装目录（`C:\Program Files\nodejs\node.exe` 等）
4. 项目根目录下的 `node_modules`

只做本地绘图（模拟弹幕、素材导入、串口绘制）时不装 Node 也能用，只是连不上直播间。

### 3. 配置文件

首次运行 `start.bat` 会自动把 `config.example.json` 复制为 `config.json`。手工部署时也可直接复制：

```bash
copy config.example.json config.json
```

然后填写 `live_url`（直播间地址或数字 ID）、`douyin_cookie`（抖音网页登录后的 Cookie）、`port`（串口号，如 `COM5`，留空则自动探测）。`config.json` 属于本地私有配置，已被 `.gitignore` 排除，不要提交到代码仓库。

## 快速启动

```bash
# 方式一：双击 start.bat（Windows，自动找 Python、检查 Node、缺配置时生成 config.json）
start.bat

# 方式二：命令行
cd danmu_painter
python -m uvicorn web.server:app --host 127.0.0.1 --port 8000
```

打开浏览器访问 `http://127.0.0.1:8000`。

若 Python 不在 PATH 里，可显式指定：`set DANMU_PAINTER_PYTHON=D:\Python311\python.exe`。

## 使用流程

1. **连接墙画机**：点击"探测串口" → 系统自动识别墙画机 COM 口
2. **连接直播间**：输入抖音直播间地址（如 `live.douyin.com/123456`）→ 点击"连接直播间"
3. **刷礼物激活**：观众刷指定礼物 → 系统提示"已激活，请发弹幕点画"
4. **弹幕点画**：观众发弹幕如"画一只猫 A3" → 匹配素材 → 排队 → 绘制
5. **查看进度**：Web 控制台实时显示任务队列、绘制进度、GCode 预览

## 项目结构

```
danmu_painter/
├── core/              # 配置、流水线、状态机
│   ├── config.py      # 配置管理（config.json）
│   └── painter.py     # 核心：礼物激活 → 素材匹配 → 任务队列 → 串口绘制
├── danmaku/           # 抖音直播弹幕协议
│   ├── proto_wire.py  # 手写 protobuf 解析器
│   ├── douyin_live.py # WebSocket 直连客户端
│   ├── sign.js        # 抖音签名算法（混淆 JS）
│   └── sign_driver.js # Node 驱动脚本
├── draw/              # 绘图转换引擎
│   ├── svg_path.py    # SVG → 折线（支持全 path 命令）
│   ├── image_to_gcode.py  # 图片 → 骨架/轮廓 → 折线
│   ├── gcode.py       # 折线 → GCode（居中缩放）
│   ├── preview.py     # 折线 → SVG 预览
│   └── material.py    # 素材库管理
├── serial_io/         # 串口通信
│   └── plotter.py     # 墙画机串口驱动（握手 + 逐行确认）
├── firmware/          # Arduino 固件
│   └── Walldraw_Serial.ino
├── web/               # FastAPI 后端 + 前端
│   ├── server.py      # REST API + WebSocket
│   └── static/
│       └── index.html # 操作控制台
├── static/materials/  # 50 个预置 SVG 素材
├── tools/             # 素材生成 / 备份回滚工具
│   ├── gen_materials.py    # 素材索引生成
│   └── backup_restore.py   # 一键备份 / 回滚
├── requirements.txt   # Python 依赖清单
├── config.example.json # 配置模板（复制为 config.json 再填写）
├── start.bat          # Windows 启动脚本
├── backup.bat         # 一键备份
├── restore.bat        # 一键回滚
└── config.json        # 运行时配置（首次启动自动生成，不随代码分发）
```

## 配置项

编辑 `config.json` 或 Web 控制台"设置"面板：

| 配置 | 说明 | 默认值 |
|---|---|---|
| `live_url` | 直播间地址或 ID | 空 |
| `douyin_cookie` | 抖音网页登录 Cookie（匿名连接收不到礼物消息） | 空 |
| `trigger_gifts` | 触发礼物列表 | ["小心心", "玫瑰", "棒棒糖"] |
| `gift_enabled` | 是否启用礼物激活 | true |
| `direct_draw_enabled` | 弹幕直接触发（调试用） | false |
| `command_window_seconds` | 激活窗口时长 | 60 |
| `default_paper` | 默认画幅 | A4 |
| `draw_scale` | 绘图内容占纸面比例 | 1.0 |
| `draw_offset_x/y` | 纸张没贴正时的平移补偿（mm） | 0 |
| `scale_x/y` | 圆变椭圆时的比例补偿 | 1 |
| `home_x_mm` / `home_y_mm` | 画完归位坐标（mm） | 0 |
| `port` | 串口（空则自动探测） | 空 |
| `baud` | 波特率 | 115200 |
| `out_dir` | 任务输出目录 | out |

## 素材导入

在 Web 控制台"素材库"区域上传图片：
- 支持 AI 生成图片、线稿、照片等
- 自动二值化 → 骨架提取 → 转为可绘制折线
- 填写关键词（如"小狗, dog"），弹幕即可触发

## 调试模式

无需真实直播间即可测试完整链路：

1. 打开 Web 控制台
2. 点击"模拟"按钮发送礼物 + 弹幕
3. 观察任务队列、GCode 预览、串口探测状态

## 注意事项

- 抖音协议可能因平台更新而失效，需关注签名算法（sign.js）的兼容性
- `draw/potrace_convert.py` 是可选的高质量描图通道，需要自行下载 potrace for Windows（https://potrace.sourceforge.net/），把 `potrace.exe` 放到 `tools/potrace/` 下；缺失时该模块不会被主流程调用，不影响基本绘图
- 墙画机绘制范围：X ±150mm，Y ±250mm（超出会自动等比缩放）
- 首次使用建议先通过"模拟"测试完整链路，再连接真实直播间
- 串口通信使用 115200 波特率，确保 USB 线稳定连接

## 协议与依赖

- 抖音直播 WebSocket 协议参考：douyinLiveWebFetcher（开源项目）
- Arduino 固件基于：Walldraw（YZHRobot 墙画机开源固件）
- 签名算法：jsdom + 混淆 JS（X-Bogus）

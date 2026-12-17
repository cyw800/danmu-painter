# 弹幕绘画机器人 —— 全面测试报告

测试时间：2026-08-14
测试范围：danmaku（抖音协议） / draw（绘图流水线） / core（状态机） / serial（串口驱动） / web（后端 API + 前端 WebSocket） / firmware（固件） / 启动脚本

---

## 一、测试结果总览

| 模块 | 断言数 | 通过 | 结果 |
|---|---|---|---|
| danmaku 抖音协议 | 16 | 16 | ✅ 全过 |
| draw 绘图流水线 | 45 | 45 | ✅ 全过 |
| core + serial | 28 | 28 | ✅ 全过 |
| web 端到端（真实服务） | 23 | 23 | ✅ 全过 |
| firmware 固件静态检查 | — | — | ✅ 协议对齐 |
| start.bat 启动脚本 | — | — | ✅ 可用（含已知限制） |
| **合计** | **112** | **112** | **全部通过** |

另有 2 组真实素材回归：AI 生成小狗图 sketch 模式 64 条折线、outline 模式 509 条折线（修复前 sketch 仅 5 条、outline 直接卡死）。

---

## 二、本轮发现并修复的 Bug（3 个）

### 1. `direct_draw_enabled` 默认值为 True（配置语义错误）
- **现象**：新建机器人未刷礼物时，弹幕"画只猫"也会被直接接受并开始绘制，导致"礼物激活"机制形同虚设。
- **根因**：`core/config.py` 中 `direct_draw_enabled: bool = True`（调试便利遗留在默认值里）。
- **修复**：默认值改为 `False`。直连模式仅作调试开关，Web 控制台"设置"面板可随时打开。README 配置表同步更新。
- **影响**：功能一（先刷礼物、再发弹幕点画）现在为系统默认行为。

### 2. `draw_gcode` 未连接/掉线时抛异常而非返回 False（串口驱动契约 bug）
- **现象**：串口未连接或绘制中途拔掉 USB 时，`PlotterSerial.draw_gcode()` 直接抛 `ConnectionError("串口未连接")`，与"失败返回 False"的文档契约不符。
- **根因**：`start_job()`（发送 M101）位于 `try` 块之外，异常直接冒泡。
- **修复**：`start_job()` 移入 `try` 内，`TimeoutError / ConnectionError / InterruptedError` 统一捕获并返回 `False`，`end_job` 的清理逻辑仍在 `finally` 中执行。

### 3. `Config.save()` 默认参数在定义时绑定路径（可测试性隐患）
- **现象**：测试中替换 `CONFIG_PATH` 后 `save()` 仍写旧路径，导致测试写入真实 `config.json`（写入的是测试用的假串口名）。
- **根因**：`def save(self, path: str = CONFIG_PATH)` 在函数定义时求值绑定。
- **修复**：默认参数改为 `None`，运行时解析 `path or CONFIG_PATH`，save 始终跟随当前配置路径。

---

## 三、本轮之前已修复的 Bug（累计 11 个，回归均通过）

| # | 模块 | Bug | 修复 |
|---|---|---|---|
| 1 | danmaku | PushFrame 字段号错误（logId/payload 用 1/2/3，实际 2/8） | 按 douyin.proto 同步为 2/6/7/8，双向一致 |
| 2 | danmaku | 对所有 payload 无条件 gzip 解压，非压缩消息抛异常丢消息 | 按 `payload_encoding=="gzip"` 或魔数 `\x1f\x8b` 判断 |
| 3 | danmaku | roomId 正则不匹配标准 JSON 形态 `"roomId":"7319..."` | 正则覆盖 var/JSON/HTML 转义/单引号 5 种形态 |
| 4 | draw | SVG transform 不支持 rotate/组合变换，素材旋转被静默忽略 | 操作序从右向左应用，支持 matrix/translate/scale/rotate |
| 5 | draw | Otsu 阈值在双峰图（0/255）时返回 0，全图变背景 | `var > best` 改 `>=`，双峰图返回 254 |
| 6 | draw | Zhang-Suen 骨架闭合环丢失（环起点被交叉点规则误断） | 端点优先追踪 + 剩余环单独追踪（ring=True） |
| 7 | draw | outline 模式 O(N²) 全图扫描，1024×1024 图卡死被杀 | deque 前景像素队列，O(N) |
| 8 | draw | 素材缺"向日葵"关键词，弹幕无法命中 | index.json flower 补关键词 |
| 9 | core | 双重边距：素材缩放扣 10mm 后再扣 5mm，总扣 30mm | 只在一处传 margin_mm=10 |
| 10 | core | `stop()` 不关闭串口，资源泄漏 | 补 `plotter.close()` |
| 11 | serial | G 行阻塞执行（长线段数十秒），6 秒超时误断 | `_send_cmd` 增加 timeout 参数，G 行用 120s |

---

## 四、测试覆盖明细

### danmaku（16 项）
- PushFrame 构造/解析回环（gzip + 非 gzip）
- ChatMessage / GiftMessage 模拟真实字节流解码（user/content/combo/gift id/name）
- wss URL 31 参数构造、13 个签名参数存在性
- X-Bogus 签名链路（Node 真实执行）+ 缺 node/脚本失败两条失败路径容错
- ttwid/room_id/ms_token 提取（ms_token 107 位）

### draw（45 项）
- SVG 全 path 命令：M/L/H/V/C/S/Q/T/A/Z 及相对命令
- transform：matrix/translate/scale/rotate 任意组合（rotate(90) 位移数学验证）
- GCode 格式：G00/G01/Z 抬落笔、注释行、坐标范围（机器范围 X±150 / Y±250）
- 素材匹配：50 素材索引、"画向日葵"命中、"图3的猫"不会误判 A3
- 图像链路：Otsu 阈值、骨架化、闭合环、Douglas-Peucker、sketch/outline 双模式、非法 mode 报错

### core + serial（28 项）
- Config 默认值（触发礼物、窗口、画幅、直连默认关）
- 状态机：未激活拦截（blocked 事件）、礼物激活（armed/armed_by/倒计时）、点画入队（A3 画幅）、激活状态消耗、非触发礼物不激活
- 直连模式显式开启后弹幕直接触发
- 队列上限（QUEUE_LIMIT=10，第 11 个 rejected 事件）
- 画幅检测 6 组边界用例（A3/a3/A3在前/图3不误判）
- 串口：open 握手、close、draw_gcode 成功、G 行挂起超时抛 TimeoutError、未连接返回 False、probe 命中、find_ports 缓存
- 事件流完整性：armed/job/chat/info/rejected 五类事件齐全

### web 端到端（23 项，真实 uvicorn 进程 + WebSocket）
- 首页 / 静态资源 / 素材静态目录
- GET/POST /api/config（更新 + 持久化回读）
- /api/state 结构、/api/materials 数量
- /api/test_draw 有效素材成功、不存在素材 404
- /api/abort、/api/simulate（未激活拦截、礼物激活、礼物后点画入队）
- /api/ports、/api/douyin/status、空地址校验 400
- 上传非图片返回 500（不崩溃）
- WebSocket：连接即推 state 帧、礼物事件实时广播 armed

### firmware（静态检查）
- M100→"OK READY"、M101→"OK START"、M102→"OK STOP"、M110→抬笔+逻辑回零+"OK HOME"、M120→蜂鸣+"OK BEEP"、未知 M→"ER UNKNOWN"
- G 代码行阻塞执行完成后回 "OK"（每行一确认流控，与主机 120s 超时对齐）
- 空行回 OK 防主机卡死、`\r` 忽略、超长行清空防内存溢出、开机广播 "OK READY" 供主机探测

### start.bat
- UTF-8（chcp 65001）、uvicorn 启动 `web.server:app`、Node 环境变量注入、自动开浏览器

---

## 五、剩余风险与已知限制（非阻断）

1. **M110 为"逻辑回零"**：固件只更新内部坐标，不实际移动电机到 (0,0)。任务开始前的回零依赖主机发送的坐标本身从原点出发，属设计行为。
2. **M120 蜂鸣后电机 disable**：`beep()` 调用 `m1/m2.disableMotor()` 后未重新 enable，仅影响蜂鸣之后继续绘图（当前协议中 M120 只在任务结束时发送，无实际影响）。
3. **启动脚本的路径解析**（已改进）：start.bat 按「环境变量 DANMU_PAINTER_PYTHON → 项目内 .venv/venv → PATH 中的 python」查找解释器；Node 由 `danmaku/douyin_live.py` 的 resolve_node() 按「环境变量 → PATH → 常见安装目录」解析，无需修改脚本内的绝对路径。
4. **串口探测依赖真实枚举**：无墙画机连接时 worker 对每个 COM 口做 ~0.6s 探测后失败，任务标记 failed 并提示"未找到墙画机固件串口"，属预期行为。
5. **上传素材仅支持 sketch 模式**：`/api/upload_material` 固定 `mode="sketch"`，照片类图片可能提取不到线条（返回 400"未识别出线条"），可用 AI 线稿/简笔画输入。

---

## 六、当前状态

- 服务已用**修复后代码**重启并通过人工验证（`direct_draw_enabled: false` 已生效）
- 50 个素材索引完好；AI 生图示例输出为临时产物，不随代码提交
- 全部临时测试脚本已删除，`config.json` 为干净默认配置（port 为空，首次连接墙画机后自动保存）

## 七、复测方法

```bash
# 一键启动（含 Node 签名环境）
start.bat

# 手动复测各模块（脚本已删，可重新生成）：
python -c "from core.config import Config; print(Config.load().as_dict())"
```

# 浏览器抓帧阻塞与截图布局回归 · 2026-10-27

## 现场与边界

用户截图显示AI窗口与右侧Save me界面不一致。日志停在9821帧（17:20:44），17:22:59检查Python仍在而Windows Responding=false。py-spy采样显示主线程位于grab/frame.evaluate/Playwright同步桥，另一采样为asyncio等待浏览器响应；不是进程退出异常。堆栈证据 artifacts/performance/browser-hang-stack.txt。底层浏览器RPC为何不返回未完全复现，不能宣称浏览器引擎死锁已治愈。

旧toDataURL只取canvas位图，不能显示覆盖在其上的其他网页层。初次修复使用element.screenshot，随后用户观察到网页反复切换宽窄布局；本地真实Chromium复现中元素截图触发resize事件。已删除该路径：固定视口page.screenshot(full_page=False,scale=css)，在本地按canvas可见交集裁剪，不滚动/扩展页面。复现脚本 tools/verify_composite_capture.py，新方式连续5次截图零resize事件且能看到绿色DOM覆盖层。证据 artifacts/performance/composite-capture-verification.json。

## 已实现

- BrowserSessionWorker复用原有浏览器适配器，Playwright由专用进程持有；主窗口等待抓帧最多250ms，同一时刻仅一个请求在途。
- 超时显示采集不可用、控制暂停和最后画面，继续泵GUI事件；不继续向忙碌浏览器排队动作。
- 超过300ms的迟到画面丢弃，capture时间由工作进程返回；动作JS携带250ms有效期，迟到不会执行。
- 正常关闭结束本实例浏览器；若其已卡住，仅释放本实例创建的工作进程及后代。
- 非running阶段显示固定视口的合成截图（含覆盖层），暂停YOLO与输入；局内仍用Canvas快速抓帧。
- 原有实跑脚本其他调用者未统一迁移到该隔离层；本次接入的是play_subway_surfers_sandbox.py。

## 验证与当前运行

- 全量104项测试通过，随后新增采集失败仍刷新HUD/不派发动作的定向测试1项通过。
- 模拟工作进程阻塞、迟到帧丢弃、无动作排队、关闭被阻塞工作进程均有测试。
- 固定视口截图包含覆盖层、裁剪边界与不调用元素截图有测试及真实无界面浏览器验证。
- 修复后真实双视图记录 artifacts/live-view/20261027-173957；采样检查567条记录、0采集异常，Windows主AI窗口Responding=true。这不是永久不会再超时的保证。
- 该轮游戏34个局内采样帧后碰撞，属于未完成的决策业务问题，不算托管成功；本切片没有修改模型或策略。
- 保留用户run_ai_sandbox.bat和根目录三个检查脚本的改动；tests/test_dual_view.py纯换行脏状态未覆盖。

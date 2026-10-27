# 启动尺寸与刷新重连 · 2026-10-27

## 用户现象与本次核验

用户报告打开后持续抖动，刷新后正常，但脚本报Frame was detached。先前仅确认重启抓帧、未确认刷新后重绑，验收不足。

真实游戏分阶段诊断（tools/diagnose_game_capture.py）：空闲、Canvas位图、固定视口截图、窗口布局后截图、碰撞阶段截图均未测到持续resize；不能继续把所有抖动归因于截图。与正式UI一致的独立工作进程首次启动记录到游戏加载后两次视口变化：[824,811]、[827,766]；连续24次固定视口截图没有增加resize事件。

## 修正

1. initial_window_bounds在page.goto之前设置，游戏在最终视口尺寸下初始化；主流水线不再在引擎加载后改两次尺寸。
2. 重新定位iframe时要求window.game、controller、onGameover、tutorial及Canvas同时存在，跳过广告等其他Canvas。
3. grab发现旧frame detached时从现有游戏页面重新查找画布；找不到时报告等待刷新，不继续使用旧Locator。
4. 游戏对象变化时重新绑定状态信号和相机投影闭包，同一个游戏对象不重复绑定；binding_generation用于核验。
5. 采集失效后决策/跟踪在恢复时重置；保留控制暂停和过期动作拒绝，不把恢复中的旧图当成当前局内画面。

## 已验证

- tools/verify_browser_refresh.py使用与真实AI相同的BrowserSessionWorker、尺寸配置和共享游戏存档：游戏初始化后连续24次截图，外层视口827×766，resize事件0；真实page.reload后binding_generation从1变2，菜单画面恢复，继续10次截图无resize。
- artifacts/performance/browser-refresh-verification.json保存结果；game-capture-layout-probe.json记录分阶段诊断。
- 全量109项单测通过，含广告Canvas排除、detached重绑、绑定幂等和采集失败后策略重置。
- 已重新打开修正后的新模型双视图。自动重连通过不等于托管稳定，也不能保证任意手动缩放/浏览器自身异常永久不会引发布局问题。

import base64
import json
from pathlib import Path

art_dir = Path(r"C:\Users\Yhx06\.gemini\antigravity\brain\404e5f29-8608-44f9-bf61-5bd18776810b")
report = json.loads((art_dir / "self_eval_report.json").read_text(encoding="utf-8"))

snapshots_b64 = {}
for i in range(1, 6):
    img_p = art_dir / f"self_eval_critical_{i}.jpg"
    if img_p.is_file():
        snapshots_b64[f"incident_{i}"] = base64.b64encode(img_p.read_bytes()).decode("utf-8")

final_p = art_dir / "self_eval_final_frame.jpg"
if final_p.is_file():
    snapshots_b64["final"] = base64.b64encode(final_p.read_bytes()).decode("utf-8")

gif_p = art_dir / "flight_highlights.gif"
gif_b64 = base64.b64encode(gif_p.read_bytes()).decode("utf-8") if gif_p.is_file() else ""

html_template = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Subway Surfers AI Flight Telemetry Dashboard</title>
  <script src="https://www.gstatic.com/antigravity/web/dev/tailwindcss.min.js"></script>
</head>
<body class="bg-[var(--background)] text-[var(--foreground)] p-4 font-sans text-sm">
  <div class="max-w-4xl mx-auto space-y-4">
    
    <!-- Top Header Banner -->
    <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-4 shadow-sm flex flex-wrap items-center justify-between gap-3">
      <div class="flex items-center gap-3">
        <div class="w-10 h-10 rounded-lg bg-emerald-500/10 text-emerald-500 flex items-center justify-center font-bold text-lg">
          🛸
        </div>
        <div>
          <h1 class="text-base font-bold text-[var(--foreground)] flex items-center gap-2">
            地铁跑酷 AI 自主巡检黑匣子遥测台
            <span class="px-2 py-0.5 rounded-full text-xs font-semibold bg-emerald-500/20 text-emerald-400 border border-emerald-500/30">
              ● 45.11s 零伤亡通关
            </span>
          </h1>
          <p class="text-xs text-[var(--muted-foreground)]">Playwright 独立沙盒内存抓帧 · YOLO11n 跑酷连续避障闭环验证</p>
        </div>
      </div>
      <div class="flex items-center gap-2 text-xs">
        <span class="px-2.5 py-1 rounded-md bg-[var(--sidebar)] border border-[var(--border)] text-[var(--muted-foreground)]">
          总帧数: <b class="text-[var(--foreground)]">337 帧</b>
        </span>
        <span class="px-2.5 py-1 rounded-md bg-[var(--sidebar)] border border-[var(--border)] text-[var(--muted-foreground)]">
          采样率: <b class="text-[var(--foreground)]">7.5 FPS</b>
        </span>
      </div>
    </div>

    <!-- Quick Stats Cards -->
    <div class="grid grid-cols-2 sm:grid-cols-4 gap-3">
      <div class="bg-[var(--card)] border border-[var(--border)] rounded-lg p-3 text-center">
        <div class="text-xs text-[var(--muted-foreground)]">存活时间</div>
        <div class="text-xl font-extrabold text-emerald-400 mt-1">45.11s</div>
        <div class="text-[11px] text-[var(--muted-foreground)] mt-0.5">目标 45s (100% 达成)</div>
      </div>
      <div class="bg-[var(--card)] border border-[var(--border)] rounded-lg p-3 text-center">
        <div class="text-xs text-[var(--muted-foreground)]">成功变道避险</div>
        <div class="text-xl font-extrabold text-cyan-400 mt-1">11 次</div>
        <div class="text-[11px] text-[var(--muted-foreground)] mt-0.5">6左切 / 5回中</div>
      </div>
      <div class="bg-[var(--card)] border border-[var(--border)] rounded-lg p-3 text-center">
        <div class="text-xs text-[var(--muted-foreground)]">钻越与跳跃</div>
        <div class="text-xl font-extrabold text-amber-400 mt-1">56 次</div>
        <div class="text-[11px] text-[var(--muted-foreground)] mt-0.5">48下滚 / 8翻跃</div>
      </div>
      <div class="bg-[var(--card)] border border-[var(--border)] rounded-lg p-3 text-center">
        <div class="text-xs text-[var(--muted-foreground)]">撞车与暴毙率</div>
        <div class="text-xl font-extrabold text-emerald-400 mt-1">0 次</div>
        <div class="text-[11px] text-[var(--muted-foreground)] mt-0.5">零抽搐 / 零误撞</div>
      </div>
    </div>

    <!-- Main Interactive Area: Viewer and Telemetry -->
    <div class="grid grid-cols-1 md:grid-cols-3 gap-4">
      
      <!-- Left 2 Cols: High-Resolution Snapshot Viewer -->
      <div class="md:col-span-2 bg-[var(--card)] border border-[var(--border)] rounded-xl p-4 flex flex-col justify-between">
        <div>
          <div class="flex items-center justify-between mb-3">
            <div class="font-bold text-sm text-[var(--foreground)] flex items-center gap-2">
              <span id="viewer-badge" class="px-2 py-0.5 rounded text-xs bg-cyan-500/20 text-cyan-400 font-semibold">
                切片 #1 (第 3.18 秒)
              </span>
              <span id="viewer-title" class="text-xs text-[var(--muted-foreground)]">避开中路列车，切向安全左道</span>
            </div>
            <div class="text-xs text-[var(--muted-foreground)]" id="viewer-threats">
              威胁度: 左:[0.00] 中:[0.43] 右:[1.00]
            </div>
          </div>
          
          <!-- Image Viewport -->
          <div class="relative rounded-lg overflow-hidden bg-black aspect-[16/9] flex items-center justify-center border border-[var(--border)] shadow-inner">
            <img id="main-viewer-img" src="data:image/jpeg;base64,{IMG_1}" class="w-full h-full object-contain" alt="Telemetry Snapshot">
          </div>
        </div>

        <!-- Interactive Stepper Selector -->
        <div class="mt-4 grid grid-cols-6 gap-2">
          <button onclick="selectIncident(1)" id="btn-inc-1" class="inc-btn p-1.5 rounded-lg border border-cyan-500 bg-cyan-500/10 text-center transition">
            <div class="text-[11px] font-bold text-cyan-400">#1 避车</div>
            <div class="text-[10px] text-[var(--muted-foreground)]">3.18s</div>
          </button>
          <button onclick="selectIncident(2)" id="btn-inc-2" class="inc-btn p-1.5 rounded-lg border border-[var(--border)] hover:bg-[var(--sidebar)] text-center transition">
            <div class="text-[11px] font-bold text-[var(--foreground)]">#2 回中</div>
            <div class="text-[10px] text-[var(--muted-foreground)]">3.78s</div>
          </button>
          <button onclick="selectIncident(3)" id="btn-inc-3" class="inc-btn p-1.5 rounded-lg border border-[var(--border)] hover:bg-[var(--sidebar)] text-center transition">
            <div class="text-[11px] font-bold text-[var(--foreground)]">#3 绝杀</div>
            <div class="text-[10px] text-[var(--muted-foreground)]">5.53s</div>
          </button>
          <button onclick="selectIncident(4)" id="btn-inc-4" class="inc-btn p-1.5 rounded-lg border border-[var(--border)] hover:bg-[var(--sidebar)] text-center transition">
            <div class="text-[11px] font-bold text-[var(--foreground)]">#4 避障</div>
            <div class="text-[10px] text-[var(--muted-foreground)]">7.40s</div>
          </button>
          <button onclick="selectIncident(5)" id="btn-inc-5" class="inc-btn p-1.5 rounded-lg border border-[var(--border)] hover:bg-[var(--sidebar)] text-center transition">
            <div class="text-[11px] font-bold text-[var(--foreground)]">#5 连续</div>
            <div class="text-[10px] text-[var(--muted-foreground)]">8.71s</div>
          </button>
          <button onclick="selectIncident('final')" id="btn-inc-final" class="inc-btn p-1.5 rounded-lg border border-[var(--border)] hover:bg-[var(--sidebar)] text-center transition">
            <div class="text-[11px] font-bold text-emerald-400">收刀</div>
            <div class="text-[10px] text-[var(--muted-foreground)]">45.11s</div>
          </button>
        </div>
      </div>

      <!-- Right 1 Col: Live Animated Highlights & Decision Logs -->
      <div class="space-y-4">
        <!-- Animated Highlights Card -->
        <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-3 shadow-sm">
          <div class="text-xs font-bold text-[var(--foreground)] mb-2 flex items-center justify-between">
            <span>🎞️ 连环避障实录动图</span>
            <span class="text-[10px] text-emerald-400 font-normal">6帧高燃循环</span>
          </div>
          <div class="rounded-lg overflow-hidden border border-[var(--border)] bg-black aspect-[16/10]">
            <img src="data:image/gif;base64,{GIF_DATA}" class="w-full h-full object-cover" alt="Animated Highlights">
          </div>
        </div>

        <!-- Telemetry Action Distribution -->
        <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-3 shadow-sm space-y-2">
          <div class="text-xs font-bold text-[var(--foreground)]">📊 动作执行频率占比</div>
          
          <div class="space-y-1.5 text-xs">
            <div>
              <div class="flex justify-between text-[11px] mb-0.5">
                <span class="text-[var(--muted-foreground)]">疾驰 (NOOP)</span>
                <span class="font-medium">270 次 (80.1%)</span>
              </div>
              <div class="w-full h-2 rounded-full bg-[var(--sidebar)] overflow-hidden">
                <div class="h-full bg-emerald-500 rounded-full" style="width: 80.1%"></div>
              </div>
            </div>

            <div>
              <div class="flex justify-between text-[11px] mb-0.5">
                <span class="text-[var(--muted-foreground)]">下滚 (DOWN)</span>
                <span class="font-medium">48 次 (14.2%)</span>
              </div>
              <div class="w-full h-2 rounded-full bg-[var(--sidebar)] overflow-hidden">
                <div class="h-full bg-amber-500 rounded-full" style="width: 14.2%"></div>
              </div>
            </div>

            <div>
              <div class="flex justify-between text-[11px] mb-0.5">
                <span class="text-[var(--muted-foreground)]">变道规避 (LEFT / RIGHT)</span>
                <span class="font-medium">11 次 (3.3%)</span>
              </div>
              <div class="w-full h-2 rounded-full bg-[var(--sidebar)] overflow-hidden">
                <div class="h-full bg-cyan-500 rounded-full" style="width: 3.3%"></div>
              </div>
            </div>

            <div>
              <div class="flex justify-between text-[11px] mb-0.5">
                <span class="text-[var(--muted-foreground)]">起跳腾跃 (UP)</span>
                <span class="font-medium">8 次 (2.4%)</span>
              </div>
              <div class="w-full h-2 rounded-full bg-[var(--sidebar)] overflow-hidden">
                <div class="h-full bg-purple-500 rounded-full" style="width: 2.4%"></div>
              </div>
            </div>
          </div>
        </div>

      </div>

    </div>

  </div>

  <script>
    const data = {
      1: {
        img: 'data:image/jpeg;base64,' + '{IMG_1}',
        badge: '切片 #1 (第 3.18 秒)',
        title: '避开中路列车，切向安全左道',
        threats: '威胁度: 左:[0.00] 中:[0.43] 右:[1.00]'
      },
      2: {
        img: 'data:image/jpeg;base64,' + '{IMG_2}',
        badge: '切片 #2 (第 3.78 秒)',
        title: '避开左道列车(train)，顺滑回中',
        threats: '威胁度: 左:[0.64] 中:[0.00] 右:[1.00]'
      },
      3: {
        img: 'data:image/jpeg;base64,' + '{IMG_3}',
        badge: '切片 #3 (第 5.53 秒)',
        title: '中右双道均满额列车封死，精准切入左侧唯一生路',
        threats: '威胁度: 左:[0.00] 中:[1.00] 右:[1.00]'
      },
      4: {
        img: 'data:image/jpeg;base64,' + '{IMG_4}',
        badge: '切片 #4 (第 7.40 秒)',
        title: '避开左道障碍，回中安全轨道',
        threats: '威胁度: 左:[0.62] 中:[0.00] 右:[1.00]'
      },
      5: {
        img: 'data:image/jpeg;base64,' + '{IMG_5}',
        badge: '切片 #5 (第 8.71 秒)',
        title: '避开中路列车，再次切向安全左道',
        threats: '威胁度: 左:[0.00] 中:[0.46] 右:[1.00]'
      },
      'final': {
        img: 'data:image/jpeg;base64,' + '{IMG_FINAL}',
        badge: '收刀时刻 (第 45.11 秒)',
        title: '45秒无伤疾驰收官，Jake 完好奔跑在铁轨上',
        threats: '最终状态: 存活通关 (is_game_over: false)'
      }
    };

    function selectIncident(id) {
      const item = data[id];
      if (!item) return;

      document.getElementById('main-viewer-img').src = item.img;
      document.getElementById('viewer-badge').innerText = item.badge;
      document.getElementById('viewer-title').innerText = item.title;
      document.getElementById('viewer-threats').innerText = item.threats;

      document.querySelectorAll('.inc-btn').forEach(btn => {
        btn.classList.remove('border-cyan-500', 'bg-cyan-500/10');
        btn.classList.add('border-[var(--border)]');
      });

      const activeBtn = document.getElementById('btn-inc-' + id);
      if (activeBtn) {
        activeBtn.classList.remove('border-[var(--border)]');
        activeBtn.classList.add('border-cyan-500', 'bg-cyan-500/10');
      }
    }
  </script>
</body>
</html>
"""

html_out = (html_template
    .replace("{IMG_1}", snapshots_b64.get("incident_1", ""))
    .replace("{IMG_2}", snapshots_b64.get("incident_2", ""))
    .replace("{IMG_3}", snapshots_b64.get("incident_3", ""))
    .replace("{IMG_4}", snapshots_b64.get("incident_4", ""))
    .replace("{IMG_5}", snapshots_b64.get("incident_5", ""))
    .replace("{IMG_FINAL}", snapshots_b64.get("final", ""))
    .replace("{GIF_DATA}", gif_b64)
)

out_file = art_dir / "flight_telemetry_dashboard.html"
out_file.write_text(html_out, encoding="utf-8")
print(f"Generated {out_file.name}: {out_file.stat().st_size} bytes")

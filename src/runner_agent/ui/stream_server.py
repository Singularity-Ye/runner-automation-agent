import time
import threading
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from typing import Optional
import cv2
import numpy as np

STREAM_HTML = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>🔴 地铁跑酷 AI 实时投屏直播间</title>
  <style>
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      background-color: #0b0f19;
      color: #e2e8f0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      display: flex;
      flex-direction: column;
      align-items: center;
      min-height: 100vh;
      padding: 16px;
    }
    .header {
      width: 100%;
      max-width: 960px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      padding: 12px 20px;
      background: #1e293b;
      border: 1px solid #334155;
      border-radius: 12px;
      margin-bottom: 16px;
      box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.2);
    }
    .live-badge {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      background: rgba(239, 68, 68, 0.15);
      color: #ef4444;
      border: 1px solid rgba(239, 68, 68, 0.3);
      padding: 4px 10px;
      border-radius: 9999px;
      font-size: 12px;
      font-weight: 700;
      letter-spacing: 0.05em;
    }
    .live-dot {
      width: 8px;
      height: 8px;
      background-color: #ef4444;
      border-radius: 50%;
      animation: pulse 1.5s infinite;
    }
    @keyframes pulse {
      0%, 100% { opacity: 1; transform: scale(1); }
      50% { opacity: 0.4; transform: scale(0.85); }
    }
    .screen-container {
      width: 100%;
      max-width: 960px;
      background: #000;
      border-radius: 14px;
      overflow: hidden;
      border: 1px solid #334155;
      box-shadow: 0 20px 25px -5px rgba(0, 0, 0, 0.5);
      position: relative;
      display: flex;
      justify-content: center;
      align-items: center;
      min-height: 480px;
    }
    .stream-img {
      width: 100%;
      height: auto;
      max-height: 75vh;
      object-fit: contain;
      display: block;
    }
    .hud-overlay {
      position: absolute;
      top: 12px;
      right: 12px;
      background: rgba(15, 23, 42, 0.85);
      backdrop-filter: blur(8px);
      border: 1px solid rgba(51, 65, 85, 0.6);
      padding: 6px 14px;
      border-radius: 8px;
      font-size: 12px;
      font-family: monospace;
      color: #38bdf8;
    }
    .footer {
      width: 100%;
      max-width: 960px;
      margin-top: 14px;
      display: flex;
      justify-content: space-between;
      color: #94a3b8;
      font-size: 13px;
      padding: 0 4px;
    }
  </style>
</head>
<body>
  <div class="header">
    <div style="display: flex; align-items: center; gap: 12px;">
      <span class="live-badge"><span class="live-dot"></span>LIVE 实时投屏</span>
      <h1 style="font-size: 16px; font-weight: 600;">Subway Surfers · 反重力 AI 自动驾驶第一视界</h1>
    </div>
    <div style="font-size: 13px; color: #94a3b8;">
      TUN代理免疫 · 30-45 FPS · 零物理键鼠干扰
    </div>
  </div>

  <div class="screen-container">
    <img id="stream-img" class="stream-img" src="" alt="等待 AI 画面连接中..." />
    <div class="hud-overlay" id="fps-badge">Stream: 连接中...</div>
  </div>

  <div class="footer">
    <div>🚀 感知内核: YOLO11n | 决策引擎: 3D 梯形透视连续威胁评估</div>
    <div>松果仙术工坊 · 自治智能体实验室</div>
  </div>

  <script>
    const img = document.getElementById('stream-img');
    const fpsBadge = document.getElementById('fps-badge');
    let frameCount = 0;
    let lastFpsTime = performance.now();
    let currentFps = 0;

    async function streamPump() {
      while (true) {
        try {
          const startTime = performance.now();
          const resp = await fetch('/frame.jpg?t=' + Date.now(), { cache: 'no-store' });
          if (resp.ok) {
            const blob = await resp.blob();
            const oldUrl = img.src;
            img.src = URL.createObjectURL(blob);
            if (oldUrl.startsWith('blob:')) {
              URL.revokeObjectURL(oldUrl);
            }

            frameCount++;
            const now = performance.now();
            if (now - lastFpsTime >= 1000) {
              currentFps = Math.round((frameCount * 1000) / (now - lastFpsTime));
              frameCount = 0;
              lastFpsTime = now;
              fpsBadge.innerText = 'Live: ' + currentFps + ' FPS | 延迟: ' + Math.round(now - startTime) + 'ms';
            }
          }
        } catch (e) {
          fpsBadge.innerText = '等待信号重连中...';
        }
        await new Promise(resolve => requestAnimationFrame(resolve));
      }
    }
    streamPump();
  </script>
</body>
</html>
"""

class LiveStreamBroadcaster:
    """
    High-concurrency, TUN/Proxy-immune HTTP streaming server.
    Uses ThreadingHTTPServer and short-poll frame blobs to avoid proxy stream buffering.
    """
    def __init__(self, host: str = "127.0.0.1", port: int = 18765):
        self.host = host
        self.port = port
        self.current_jpeg: Optional[bytes] = None
        self.lock = threading.Lock()
        self.httpd: Optional[ThreadingHTTPServer] = None
        self.server_thread: Optional[threading.Thread] = None
        self.is_running = False

    def update_frame(self, frame_bgr: np.ndarray, quality: int = 75):
        success, buffer = cv2.imencode(".jpg", frame_bgr, [cv2.IMWRITE_JPEG_QUALITY, quality])
        if success:
            with self.lock:
                self.current_jpeg = buffer.tobytes()

    def start(self):
        broadcaster = self

        class StreamHandler(BaseHTTPRequestHandler):
            def log_message(self, format, *args):
                pass  # Suppress console log spam

            def do_GET(self):
                # 1. Main Live Dashboard HTML
                if self.path == "/" or self.path.startswith("/index"):
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
                    self.end_headers()
                    self.wfile.write(STREAM_HTML.encode("utf-8"))

                # 2. TUN-immune Single Frame (Short HTTP 200 with Content-Length)
                elif self.path.startswith("/frame.jpg"):
                    with broadcaster.lock:
                        jpeg = broadcaster.current_jpeg

                    if jpeg:
                        self.send_response(200)
                        self.send_header("Content-Type", "image/jpeg")
                        self.send_header("Content-Length", str(len(jpeg)))
                        self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
                        self.end_headers()
                        try:
                            self.wfile.write(jpeg)
                        except (ConnectionResetError, ConnectionAbortedError, BrokenPipeError, OSError):
                            pass
                    else:
                        self.send_response(503)
                        self.end_headers()

                # 3. Traditional MJPEG stream (Fallback)
                elif self.path.startswith("/stream.mjpg"):
                    self.send_response(200)
                    self.send_header("Age", "0")
                    self.send_header("Cache-Control", "no-cache, private, no-store, must-revalidate")
                    self.send_header("Pragma", "no-cache")
                    self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=FRAME")
                    self.end_headers()

                    try:
                        while broadcaster.is_running:
                            with broadcaster.lock:
                                jpeg = broadcaster.current_jpeg

                            if jpeg:
                                self.wfile.write(b"--FRAME\r\n")
                                self.wfile.write(b"Content-Type: image/jpeg\r\n")
                                self.wfile.write(f"Content-Length: {len(jpeg)}\r\n\r\n".encode("utf-8"))
                                self.wfile.write(jpeg)
                                self.wfile.write(b"\r\n")
                            time.sleep(0.02)
                    except (ConnectionResetError, ConnectionAbortedError, BrokenPipeError, OSError):
                        pass
                else:
                    self.send_error(404)

        self.httpd = ThreadingHTTPServer((self.host, self.port), StreamHandler)
        self.httpd.daemon_threads = True
        self.is_running = True
        self.server_thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.server_thread.start()
        print(f"[+] 🔴 投屏直播服务已就绪: http://{self.host}:{self.port} (TUN代理免疫多线程引擎)")

    def stop(self):
        self.is_running = False
        if self.httpd:
            try:
                self.httpd.shutdown()
                self.httpd.server_close()
            except Exception:
                pass

import time
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler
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
    }
    .stream-img {
      width: 100%;
      height: auto;
      max-height: 75vh;
      object-fit: contain;
      display: block;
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
      沙盒自治 · 30-45 FPS · 零物理键鼠干扰
    </div>
  </div>

  <div class="screen-container">
    <img src="/stream.mjpg" class="stream-img" alt="AI Live Video Stream" />
  </div>

  <div class="footer">
    <div>🚀 感知内核: YOLO11n | 决策引擎: 3D 梯形透视连续威胁评估</div>
    <div>松果仙术工坊 · 自治智能体实验室</div>
  </div>
</body>
</html>
"""

class LiveStreamBroadcaster:
    """
    High-performance, multi-client MJPEG live streaming server.
    Allows real-time streaming of AI driving frames to any web browser at 30-45 FPS.
    """
    def __init__(self, host: str = "127.0.0.1", port: int = 18765):
        self.host = host
        self.port = port
        self.current_jpeg: Optional[bytes] = None
        self.lock = threading.Lock()
        self.httpd: Optional[HTTPServer] = None
        self.server_thread: Optional[threading.Thread] = None
        self.is_running = False

    def update_frame(self, frame_bgr: np.ndarray, quality: int = 75):
        """
        Encodes BGR numpy frame into JPEG and stores it in the atomic broadcast buffer.
        """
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
                if self.path == "/" or self.path == "/index.html":
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.end_headers()
                    self.wfile.write(STREAM_HTML.encode("utf-8"))

                elif self.path == "/stream.mjpg":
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
                            time.sleep(0.02)  # ~50 FPS ceiling
                    except (ConnectionResetError, BrokenPipeError):
                        pass
                else:
                    self.send_error(404)

        self.httpd = HTTPServer((self.host, self.port), StreamHandler)
        self.is_running = True
        self.server_thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.server_thread.start()
        print(f"[+] 🔴 投屏直播服务已就绪: http://{self.host}:{self.port}")

    def stop(self):
        self.is_running = False
        if self.httpd:
            try:
                self.httpd.shutdown()
                self.httpd.server_close()
            except Exception:
                pass

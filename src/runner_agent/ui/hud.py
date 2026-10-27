"""Independent AI observer panel. The raw capture is never drawn on."""
import time
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont


class RunnerHUD:
    LANE_NAMES = ['左车道', '中车道', '右车道']
    ACTION_NAMES = {'NOOP':'保持', 'LEFT':'左移', 'RIGHT':'右移', 'UP':'起跳', 'DOWN':'翻滚'}

    def __init__(self, window_name='Runner AI View [Space: Auto/Observe | Q: Quit]',
                 screen_w=1920, screen_h=1080, preview_width=460, window_bounds=None):
        self.window_name = window_name
        self.screen_w, self.screen_h = screen_w, screen_h
        self.preview_width, self.window_bounds = preview_width, window_bounds
        self.fps_count, self.fps_start, self.current_fps = 0, None, 0.0
        self._window_initialized = False
        self.toggle_requested = False
        self.manual_action = None
        self.restart_requested = False
        self._last_sent = None
        self._sent_counts = dict.fromkeys(('LEFT','UP','DOWN','RIGHT'),0)
        self._fonts = {}
        self._cached_panel = None
        self._panel_at = float("-inf")
        self._panel_key = None

    def _font(self, size):
        if size not in self._fonts:
            path = Path('C:/Windows/Fonts/msyh.ttc')
            self._fonts[size] = ImageFont.truetype(str(path) if path.is_file() else 'DejaVuSans.ttf', size)
        return self._fonts[size]

    def update_fps(self):
        now = time.monotonic()
        if self.fps_start is None:
            self.fps_start = now
        self.fps_count += 1
        if now-self.fps_start >= 1:
            self.current_fps = self.fps_count/(now-self.fps_start)
            self.fps_start, self.fps_count = now, 0
        return self.current_fps

    @lru_cache(maxsize=256)
    def _wrap_lines(self, text, width):
        font, line, lines = self._font(17), '', []
        for char in text:
            if font.getlength(line+char) > width and line:
                lines.append(line)
                line = char
            else:
                line += char
        lines.append(line)
        return lines[:2]

    def _wrapped_text(self, draw, text, xy, width):
        for row, line in enumerate(self._wrap_lines(text, width)):
            draw.text((xy[0],xy[1]+row*23),line,font=self._font(17),fill='#c1ccdc')

    def render(self, base_frame, decision, mapper=None, danger_threshold_y=.68,
               *, runtime=None, latency_ms=None, autopilot=True, telemetry=None):
        image = base_frame.copy()
        h, w = image.shape[:2]
        movement = (runtime or {}).get('movement_phase', 'ground')
        airborne = movement in {'flight','descent'}
        if mapper is not None and not airborne:
            y0 = max(0, mapper.horizon_y+.02)
            for side in (0,1):
                a, b = mapper.get_lane_boundaries(y0)[side], mapper.get_lane_boundaries(1)[side]
                cv2.line(image,(round(a*w),round(y0*h)),(round(b*w),h-1),(220,210,40),2)
        py = round(danger_threshold_y*h)
        for x in range(0,w,20) if not airborne else []:
            cv2.line(image,(x,py),(min(w-1,x+10),py),(50,150,245),1)
        now = time.monotonic()
        fps = self.update_fps()
        roof_mode = bool((runtime or {}).get('roof_support')) and not airborne
        if decision.dispatched and decision.action != 'NOOP':
            self._last_sent = decision.action,now
            if decision.action in self._sent_counts:
                self._sent_counts[decision.action] += 1
        key = (h,w,autopilot,decision.action,decision.source_lane,
               (runtime or {}).get('phase'),bool(decision.dispatched),roof_mode,movement)
        # Refresh labels at 5 Hz; every camera frame still gets fresh pixels/boxes.
        if self._cached_panel is not None and key == self._panel_key and now-self._panel_at < .2:
            panel = self._cached_panel.copy()
            panel[56:56+h] = image
            return panel
        # Status lives outside the image, so it cannot hide an obstacle.
        panel = np.full((h+374,w,3),(28,18,11),dtype=np.uint8)
        panel[56:56+h] = image
        pil = Image.fromarray(cv2.cvtColor(panel,cv2.COLOR_BGR2RGB))
        draw = ImageDraw.Draw(pil)
        draw.text((14,13),'AI 观察视角',font=self._font(22),fill='#e9f0fb')
        mode = '自动托管' if autopilot else '手动模式 · AI建议'
        if roof_mode:
            mode += ' · 车顶状态辅助'
        elif airborne:
            mode += ' · 高空飞行' if movement == 'flight' else ' · 下降待落地'
        if (runtime or {}).get('phase') in {'menu','collision','game_over','paused'}:
            mode = '非局内 · 画布预览（不含网页弹窗）'
        elif (runtime or {}).get('phase')=='capture_unavailable':
            mode = '采集异常 · 控制暂停'
        draw.text((w-16-draw.textlength(mode,font=self._font(17)),17),mode,
                  font=self._font(17),fill='#58ddbe' if autopilot else '#78baff')
        y = h+68
        cell = (w-40)/3
        for lane,threat in enumerate(decision.lane_threats):
            x = 12+lane*(cell+8)
            color = '#92a4be' if airborne else '#fb9c69' if threat >= .4 else '#58ddbe'
            draw.rounded_rectangle((x,y,x+cell,y+61),radius=7,fill='#172538')
            label = ('地面 ' if roof_mode or airborne else '') + self.LANE_NAMES[lane]
            if decision.lane_ttc and decision.lane_ttc[lane] is not None:
                label += f' · {decision.lane_ttc[lane]:.1f}s'
            draw.text((x+10,y+5),label,font=self._font(14),fill='#92a4be')
            draw.text((x+10,y+24),'未评估' if airborne else f'{threat:.2f}',font=self._font(23),fill=color)
        action = self.ACTION_NAMES.get(decision.action,decision.action)
        source = self.LANE_NAMES[decision.source_lane] if decision.source_lane in (0,1,2) else '车道未知'
        draw.text((14,y+72),f'{source}  ·  建议 {action}',font=self._font(21),fill='#edf4ff')
        sent = ('已派发' if decision.dispatched else '仅观察' if not autopilot else
                '待命' if decision.action=='NOOP' else '未派发')
        draw.text((w-18-draw.textlength(sent,font=self._font(17)),y+77),sent,
                  font=self._font(17),fill='#58ddbe' if decision.dispatched else '#92a4be')
        self._wrapped_text(draw,decision.reason,(14,y+106),w-28)
        previous = (f'最近派发 {self._last_sent[0]} · {now-self._last_sent[1]:.1f} 秒前'
                    if self._last_sent else '尚无派发动作')
        draw.text((14,y+155),previous,font=self._font(15),fill='#78baff')
        timing = f'{fps:.1f} FPS' if fps else 'FPS 统计中'
        if latency_ms is not None:
            timing += f' · {latency_ms:.0f} ms'
        if runtime:
            timing += f" · {runtime.get('phase','unknown')}"
        draw.text((14,y+181),timing,font=self._font(14),fill='#92a4be')
        telemetry = telemetry or {}
        state = '本帧已识别' if telemetry.get('inferred') else '识别暂停'
        draw.text((14,y+205),f"YOLO #{telemetry.get('inference_frames',0)} · {state} · 目标 {telemetry.get('target_count',0)}",
                  font=self._font(15),fill='#58ddbe')
        keys = {'LEFT':'A ←','UP':'W ↑','DOWN':'S ↓','RIGHT':'D →','NOOP':'N 保持'}
        key_text = keys.get(decision.action,decision.action)
        draw.text((14,y+230),f'动作键 [{key_text}] · {sent}（非动作概率）',font=self._font(15),fill='#edf4ff')
        if runtime:
            measured = f"人物 X={runtime.get('hero_x')} · 跳={runtime.get('jumping')} · 滚={runtime.get('rolling')}"
            draw.text((14,y+258),measured,font=self._font(13),fill='#92a4be')
        draw.text((14,y+285),'WASD/方向键：手动操作  R：开局  空格：托管  Q：退出',
                  font=self._font(13),fill='#71849e')
        panel = cv2.cvtColor(np.asarray(pil),cv2.COLOR_RGB2BGR)
        self._cached_panel,self._panel_at,self._panel_key = panel,now,key
        return panel

    def show(self, frame):
        h,w = frame.shape[:2]
        if self.window_bounds is not None:
            b = self.window_bounds
            width,height = max(100,b.width-16),max(100,b.height-40)
            display = frame
            position = b.left,b.top
        else:
            width = self.preview_width
            display = cv2.resize(frame,(width,round(h*width/w)))
            position = max(0,self.screen_w-width-25),round(self.screen_h*.05)
        if not self._window_initialized:
            cv2.namedWindow(self.window_name,cv2.WINDOW_NORMAL | cv2.WINDOW_KEEPRATIO)
            cv2.resizeWindow(self.window_name,width,height if self.window_bounds is not None else display.shape[0])
            cv2.moveWindow(self.window_name,*position)
            self._window_initialized = True
        cv2.imshow(self.window_name,display)
        key = cv2.waitKeyEx(1)
        self.manual_action = {ord('a'):'LEFT',ord('d'):'RIGHT',ord('w'):'UP',ord('s'):'DOWN',
                              2424832:'LEFT',2555904:'RIGHT',2490368:'UP',2621440:'DOWN',
                              81:'LEFT',83:'RIGHT',82:'UP',84:'DOWN'}.get(key)
        self.restart_requested = key == ord('r')
        if key == 32:
            self.toggle_requested = True
        try:
            return key not in (ord('q'),27) and cv2.getWindowProperty(self.window_name,cv2.WND_PROP_VISIBLE) >= 1
        except cv2.error:
            return False

    def close(self):
        if self._window_initialized:
            try:
                cv2.destroyWindow(self.window_name)
            except cv2.error:
                pass
            self._window_initialized = False

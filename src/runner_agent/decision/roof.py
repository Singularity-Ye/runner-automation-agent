"""Roof support planning, separate from ground obstacle policy and game I/O.

This first adapter consumes explicit browser physics observations. It does not
infer a roof or gap from a train detection rectangle.
"""
import math
from dataclasses import dataclass


@dataclass(frozen=True)
class RoofAssessment:
    action: str
    reason: str
    support_id: str | None = None
    edge_seconds: float | None = None
    gap: float | None = None
    landing_id: str | None = None


class RoofPlanner:
    # Measured normal jump: ~20 world units high, ~0.88 s to same-height landing.
    flight_seconds = .86
    jump_height = 20.
    edge_lead_seconds = .18

    def __init__(self):
        self.previous = None
        self.handled_support = None

    def assess(self, observation, *, frame_age=0.):
        if not observation or observation.get('source') != 'browser-physics-v1':
            self.previous = None
            return None
        q = observation
        required = ('sample_ms', 'x', 'z', 'foot_y', 'half_depth', 'half_width', 'height')
        if any(not isinstance(q.get(k), (int, float)) or not math.isfinite(q[k]) for k in required):
            self.previous = None
            return None
        if q['foot_y'] < 20 or min(q['half_depth'], q['half_width'], q['height']) <= 0:
            self.previous = None
            return None
        old = self.previous
        self.previous = q
        if q.get('jumping') is not False or q.get('rolling') is not False:
            return RoofAssessment('NOOP', '车顶：腾空或翻滚中，等待落地')
        if q.get('boosted') is not False or q.get('jump_height') != self.jump_height:
            return RoofAssessment('NOOP', '车顶：特殊跳跃参数尚未校准')
        solids = q.get('solids', [])
        keys = ('front', 'back', 'top', 'bottom', 'left', 'right', 'velocity_z')
        if not isinstance(solids, list) or any(
            not isinstance(b, dict) or 'id' not in b or any(
                not isinstance(b.get(k), (int, float)) or not math.isfinite(b[k]) for k in keys)
            or b['front'] >= b['back'] or b['left'] >= b['right'] for b in solids):
            return None
        roofs = [b for b in solids if b['left']+q['half_width'] <= q['x'] <= b['right']-q['half_width']
                 and b['back']-b['front'] >= 20 and b['right']-b['left'] >= 8
                 and abs(b['top']-q['foot_y']) <= .5]
        supports = [b for b in roofs if b['front'] <= q['z'] <= b['back']]
        if not supports or q.get('can_jump') is not True:
            return RoofAssessment('NOOP', '车顶：未确认脚下支撑，禁止盲跳')
        support = min(supports, key=lambda b: b['front'])
        # Contiguous/tiny seams do not require a jump. Extend the support runway.
        while True:
            adjoining = [b for b in roofs if b['front'] < support['front']
                         and 0 <= support['front']-b['back'] <= 3
                         and abs(b['velocity_z']-support['velocity_z']) < 1]
            if not adjoining:
                break
            support = min(adjoining, key=lambda b: b['front'])
        ident = str(support['id'])
        if old is None:
            return RoofAssessment('NOOP', '车顶：采样接近速度', ident)
        dt = (q['sample_ms']-old['sample_ms'])/1000
        if not .015 <= dt <= .3 or abs(q['x']-old['x']) > 1:
            return RoofAssessment('NOOP', '车顶：位置变化，重新确认速度', ident)
        speed = (old['z']-q['z'])/dt
        closing = speed+support['velocity_z']
        if not 20 <= speed <= 400 or closing <= 0:
            return RoofAssessment('NOOP', '车顶：接近速度不可靠', ident)
        edge = (q['z']-support['front']-q['half_depth'])/closing-max(0., frame_age)
        next_roofs = [b for b in roofs if b['back'] < support['front']-3]
        landing = max(next_roofs, key=lambda b: b['back']) if next_roofs else None
        gap = support['front']-landing['back'] if landing else None
        if edge > self.edge_lead_seconds:
            return RoofAssessment('NOOP', '车顶：保持支撑，等待边缘起跳窗口', ident, edge, gap)
        if self.handled_support == ident:
            return RoofAssessment('NOOP', '车顶：此边缘已派发起跳，等待反馈', ident, edge, gap)
        if edge < .03 or landing is None:
            return RoofAssessment('NOOP', '车顶：窗口已过或缺少落脚面，禁止盲跳', ident, edge, gap)
        total = self.flight_seconds+max(0., frame_age)
        z_land = q['z']-speed*total
        margin = q['half_depth']+2
        if not (landing['front']+landing['velocity_z']*total+margin < z_land <
                landing['back']+landing['velocity_z']*total-margin):
            return RoofAssessment('NOOP', '车顶：预计落点不在下一支撑面内', ident, edge, gap)
        # Check the entire arc against solid geometry, including overhead objects.
        for step in range(1, 25):
            t = self.flight_seconds*step/24
            elapsed = t+max(0., frame_age)
            z = q['z']-speed*elapsed
            foot = q['foot_y']+4*self.jump_height*(t/self.flight_seconds)*(1-t/self.flight_seconds)
            for b in solids:
                if (b['left'] < q['x']+q['half_width'] and b['right'] > q['x']-q['half_width'] and
                    b['front']+b['velocity_z']*elapsed < z+q['half_depth'] and
                    b['back']+b['velocity_z']*elapsed > z-q['half_depth'] and
                    b['top'] > foot+.5 and b['bottom'] < foot+q['height']):
                    return RoofAssessment('NOOP', '车顶：跳跃轨迹被实体阻挡', ident, edge, gap)
        return RoofAssessment('UP', '车顶断档：边缘起跳，落点已确认',
                              ident, edge, gap, str(landing['id']))

    def acknowledge(self, assessment, sent):
        if sent and assessment and assessment.action == 'UP':
            self.handled_support = assessment.support_id

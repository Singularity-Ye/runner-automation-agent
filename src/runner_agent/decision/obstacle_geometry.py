"""Detection footprint and scenery filtering using the calibrated mapper."""

class ObstacleGeometry:
    def __init__(self, mapper):
        self.mapper = mapper

    @staticmethod
    def same_ramp(obs, ramps):
        """Class-aware detector NMS can label one ramp as both ramp and boxtrain."""
        if obs.name != 'boxtrain':
            return False
        x1, y1, x2, y2 = obs.box
        area = max(0, x2-x1)*max(0, y2-y1)
        for ramp in ramps:
            if ramp.confidence < obs.confidence:
                continue
            a, b, c, d = ramp.box
            intersection = max(0, min(x2,c)-max(x1,a))*max(0, min(y2,d)-max(y1,b))
            union = area+max(0,c-a)*max(0,d-b)-intersection
            if union > 0 and intersection/union >= .8:
                return True
        return False

    @staticmethod
    def background_wall(obs):
        """A full-height wall attached to the viewport edge is scene context.

        Forward wall/portal detections that do not reach the top edge still
        participate in collision checks. Do not erase trains using this rule.
        """
        if obs.name != 'wall' or obs.norm_w <= 0 or obs.norm_bottom_y < .97:
            return False
        x1, y1, x2, y2 = obs.box
        width = (x2-x1)/obs.norm_w
        height = y2/obs.norm_bottom_y
        return (width > 0 and height > 0 and y1 <= .01*height
                and (x1 <= .01*width or x2 >= .99*width))

    def off_road_near_box(self, obs):
        """Near scenery must not become a full-width in-lane obstacle.

        Require camera-ground calibration, a box wider than one lane, its
        midpoint outside the road with margin, and little road overlap.
        """
        if obs.norm_bottom_y < .85 or obs.norm_w <= 0:
            return False
        left,right = self.mapper.get_lane_boundaries(obs.norm_bottom_y)
        pitch = right-left
        if pitch <= 0 or obs.norm_w <= pitch:
            return False
        outer_left,outer_right = left-pitch,right+pitch
        margin = .15*pitch
        if outer_left-margin <= obs.norm_center_x <= outer_right+margin:
            return False
        lo,hi = obs.norm_center_x-obs.norm_w/2,obs.norm_center_x+obs.norm_w/2
        overlap = max(0,min(hi,outer_right)-max(lo,outer_left))
        return overlap < .35*obs.norm_w

    def locate_obstacle(self, obs):
        """Return the same lane/footprint used by policy and blackbox telemetry."""
        lane = self.mapper.classify_lane(obs.norm_center_x, obs.norm_bottom_y)
        occupancy = self.mapper.occupied_lanes(obs.norm_center_x, obs.norm_bottom_y, obs.norm_w)
        if obs.name in {'train','boxtrain'} and obs.norm_bottom_y >= .97 and obs.norm_w > .30:
            left_clipped = obs.norm_center_x-obs.norm_w/2 <= .01
            right_clipped = obs.norm_center_x+obs.norm_w/2 >= .99
            # A clipped side train's visible-box midpoint is not its ground center.
            if left_clipped != right_clipped:
                lane = 0 if left_clipped else 2
                occupancy = (lane,)
        return lane, occupancy

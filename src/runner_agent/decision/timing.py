"""Action trigger timing, separate from which action the policy selects."""

from .tracking import EncounterMemory

class ActionTiming:
    def __init__(self, config, mapper, encounters, lane, now, sample_at,
                 predicted, eta_for, safe_window):
        self.config, self.mapper, self.encounters = config, mapper, encounters
        self.lane, self.now, self.sample_at = lane, now, sample_at
        self.predicted, self.eta_for, self.safe_window = predicted, eta_for, safe_window

    def due(self, obs):
        encounter = self.encounters[EncounterMemory.key(self.lane, obs)]
        # Uncertain merged boxes can suddenly cover the empty corridor
        # between side trains. They veto destinations immediately, but need
        # temporal confirmation before forcing the player out of its lane.
        # A tracked single-lane box still needs three samples, but must not pay
        # the longer confirmation delay intended for merged multi-lane boxes.
        single_lane = (obs.track_id is not None and len(self.mapper.occupied_lanes(
            obs.norm_center_x, obs.norm_bottom_y, obs.norm_w)) == 1)
        confirmation = (self.config.single_lane_lethal_confirmation_seconds if single_lane
                        else self.config.uncertain_lethal_confirmation_seconds)
        if obs.is_lethal and obs.confidence < .65 and (
                len(encounter.samples) < 3 or
                encounter.samples[-1][0]-encounter.samples[0][0] < confirmation):
            return False
        if obs.is_lethal:
            eta = self.eta_for(self.lane,obs)
            if eta is not None:
                return eta <= self.safe_window
        line = (self.config.lethal_trigger_y if obs.is_lethal else
                self.config.dual_barrier_trigger_y if obs.name == "jump-roll-barrier" else
                self.config.roll_trigger_y if obs.is_roll else self.config.jump_trigger_y)
        if encounter.ident in self.predicted:
            return obs.norm_bottom_y >= line
        projected = encounter.projected_y(self.now + self.config.input_lead_seconds,
                                           self.mapper.horizon_y)
        if not obs.is_lethal and projected is not None:
            projected = min(projected, obs.norm_bottom_y+self.config.max_prediction_y)
            return projected >= line
        compensation = min(self.config.max_prediction_y, encounter.velocity *
                           (max(0.0, self.now - self.sample_at) + self.config.input_lead_seconds))
        return obs.norm_bottom_y + compensation >= line

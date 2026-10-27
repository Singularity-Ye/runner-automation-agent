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
        if obs.is_lethal and obs.confidence < .65 and (
                len(encounter.samples) < 3 or
                encounter.samples[-1][0]-encounter.samples[0][0] < .15):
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

"""Prioritization engine: AHP score, execution order, feedback loop."""

from __future__ import annotations

from typing import Dict, List

from .config import TIEBREAK_ANOMALIES, TIEBREAK_MODIFIED, ProjectConfig
from .db import Database, TestCase


class PriorityEngine:

    def __init__(self, config: ProjectConfig, db: Database):
        self.config = config
        self.db = db

    # ---------- score ----------

    def score(self, values: Dict[str, float]) -> float:
        """Weighted sum of the criterion values (missing criteria count as 0)."""
        return round(sum(c.weight * float(values.get(name, 0))
                         for name, c in self.config.criteria.items()), 4)

    def prioritize(self, cases: List[TestCase]) -> List[TestCase]:
        """Absolute-priority features first (in declared order), then by
        descending score, ties broken by the 'tiebreaker' keys."""
        for case in cases:
            case.score = self.score(case.criteria)

        absolute = self.config.absolute_priority
        first = sorted((c for c in cases if c.feature in absolute),
                       key=lambda c: (absolute.index(c.feature), -c.score))
        others = [c for c in cases if c.feature not in absolute]

        def key(c: TestCase):
            extra = []
            for t in self.config.tiebreaker:
                if t == TIEBREAK_ANOMALIES:
                    extra.append(c.anomalies)
                elif t == TIEBREAK_MODIFIED:
                    extra.append(c.updated_at or "")
                else:
                    extra.append(c.criteria.get(t, 0))
            return tuple([c.score] + extra)

        others.sort(key=key, reverse=True)
        return first + others

    def is_critical(self, score: float) -> bool:
        return score >= self.config.critical_threshold

    # ---------- feedback loop ----------

    def adjust(self, case: TestCase, failed: bool, environment: str) -> dict:
        """Failure: the feedback criterion goes up (capped at max).
        Success: it goes down every N consecutive passes, never below the
        expert's initial score nor the global minimum.
        Only the given environment is affected."""
        fb = self.config.feedback
        crit = fb.criterion
        value, initial = self.db.criterion(case.id, crit, environment)
        values = self.db.criteria_of(case.id, environment)
        score_before = self.score(values)
        new_value = value

        if failed:
            new_value = min(fb.max, value + fb.increment)
            reason_changed = f"failure → {crit} +{fb.increment}"
            reason_unchanged = f"failure, {crit} already at its maximum ({fb.max})"
        else:
            streak = self.db.consecutive_passes(case.id, environment) + 1   # + the current run
            floor = max(fb.min, initial if initial is not None else fb.min)
            reason_changed = f"{streak} consecutive passes → {crit} -{fb.decrement}"
            if streak % fb.stability_runs == 0:
                new_value = max(floor, value - fb.decrement)
                reason_unchanged = f"{streak} consecutive passes, {crit} already at its floor ({floor})"
            elif value <= floor:
                reason_unchanged = f"pass, {crit} at its floor ({floor}): no decrease possible"
            else:
                done = streak % fb.stability_runs
                reason_unchanged = (f"pass ({done}/{fb.stability_runs}), decrease after "
                                    f"{fb.stability_runs - done} more passing campaign(s)")

        if new_value == value:
            return {"type": "none", "reason": reason_unchanged, "criterion": crit,
                    "value_before": value, "value_after": value,
                    "score_before": score_before, "score_after": score_before}

        values[crit] = new_value
        score_after = self.score(values)
        self.db.set_criterion(case.id, crit, new_value, score_before, score_after,
                              "Feedback loop: " + ("failure detected" if failed
                                                   else "stability confirmed"),
                              environment)
        return {"type": "up" if new_value > value else "down", "reason": reason_changed,
                "criterion": crit, "value_before": value, "value_after": new_value,
                "score_before": score_before, "score_after": score_after}

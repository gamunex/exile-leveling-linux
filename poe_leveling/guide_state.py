"""
GuideState: the brain. Holds the parsed steps and a current index.
When the player enters an area, we advance to the matching `enter` step.

Matching strategy:
- Build an index: areaId -> list of step indices that 'enter' that area (in order).
- On arrival(area_name): resolve name->areaId via AreaDB, then advance the current
  index to the *next* enter-step for that areaId at or after the current position.
  Falling back to the nearest matching enter-step anywhere if none ahead (handles
  backtracking / portals).
- Manual nudges (next/prev) are always allowed; the watcher just automates the common case.

This keeps us robust against:
- revisiting the same zone (we pick the next occurrence forward when possible)
- entering a zone not in the route (ignored; current step unchanged)
"""


class GuideState:
    def __init__(self, steps, area_db):
        self.steps = steps
        self.area_db = area_db
        self.idx = 0
        self.listeners = []           # callbacks invoked on any change
        # areaId -> sorted list of step indices that are 'enter' for it
        self._enter_index = {}
        for i, s in enumerate(steps):
            if s.enter_area:
                self._enter_index.setdefault(s.enter_area, []).append(i)

    def subscribe(self, cb):
        self.listeners.append(cb)

    def _notify(self):
        for cb in self.listeners:
            cb(self)

    # ---- navigation ----
    def next(self):
        if self.idx < len(self.steps) - 1:
            self.idx += 1
            self._notify()

    def prev(self):
        if self.idx > 0:
            self.idx -= 1
            self._notify()

    def jump_to(self, i):
        i = max(0, min(i, len(self.steps) - 1))
        if i != self.idx:
            self.idx = i
            self._notify()

    # ---- automated arrival ----
    def on_area(self, area_name):
        aids = self.area_db.ids_for_name(area_name)
        if not aids:
            return  # zone not recognized in our area DB; ignore
        # Collect all enter-step indices for any areaId sharing this name
        # (PoE reuses zone names across acts, e.g. "The Southern Forest").
        candidates = []
        for aid in aids:
            candidates.extend(self._enter_index.get(aid, []))
        if not candidates:
            return  # zone name known but not part of this route; ignore
        candidates.sort()
        # prefer the first matching enter-step at or after current idx
        ahead = [i for i in candidates if i >= self.idx]
        target = ahead[0] if ahead else candidates[-1]
        if target != self.idx:
            self.idx = target
            self._notify()

    # ---- views ----
    def current(self):
        return self.steps[self.idx] if self.steps else None

    def window(self, before=0, after=4):
        """Return list of (offset, step) around current for display."""
        lo = max(0, self.idx - before)
        hi = min(len(self.steps), self.idx + after + 1)
        return [(i - self.idx, self.steps[i]) for i in range(lo, hi)]

    def progress(self):
        return (self.idx + 1, len(self.steps))

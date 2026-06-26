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
    def on_area(self, area_name, area_id=None):
        """Advance to the next matching step. Forward-only — never jumps backward.

        area_id (the internal PoE ID from "Generating level" lines) is used when
        available for unambiguous lookup.  Falls back to name-based lookup when the
        watcher couldn't pair a Generating-line with the You-have-entered line.
        """
        if area_id:
            # Direct, unambiguous lookup — same approach as Exile-UI's vars.log.areaID
            candidates = sorted(self._enter_index.get(area_id, []))
        else:
            # Fallback: name → ID (may be ambiguous for zones reused across acts)
            aids = self.area_db.ids_for_name(area_name)
            if not aids:
                return
            candidates = sorted(
                i for aid in aids for i in self._enter_index.get(aid, [])
            )
        if not candidates:
            return

        # Forward-only: never jump backward.
        # Revisiting an old zone (e.g. a town while in Act 5) is silently ignored.
        ahead = [i for i in candidates if i >= self.idx]
        if not ahead:
            return
        target = ahead[0]

        # Advance PAST the enter-step (Exile-UI model):
        # The enter-step ("➞ The Wetlands") is meant to be shown BEFORE arriving,
        # as the upcoming destination.  Once you arrive, show what comes after it.
        next_idx = min(target + 1, len(self.steps) - 1)
        if next_idx != self.idx:
            self.idx = next_idx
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

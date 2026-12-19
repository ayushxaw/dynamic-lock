"""Deterministic presence decisions. Times are monotonic milliseconds.

No clock, Bluetooth, desktop, or locking side effects live here. UNKNOWN is a
loss of evidence, never evidence of departure. Bluetooth thresholds are Classic
RSSI; the optional connection mode accepts distinct connected/disconnected events.
"""

from collections import deque
from statistics import median


class PresenceMachine:
    def __init__(self, *, near_threshold=-5, away_threshold=-10, stale_seconds=15,
                 away_seconds=30, return_seconds=5, arm_seconds=10, connection_mode=False):
        if away_threshold >= near_threshold:
            raise ValueError('away threshold must be lower than near threshold')
        self.near_threshold = near_threshold
        self.away_threshold = away_threshold
        self.stale_ms = stale_seconds * 1000
        self.away_ms = away_seconds * 1000
        self.return_ms = return_seconds * 1000
        self.arm_ms = arm_seconds * 1000
        self.connection_mode = connection_mode
        self.reset()

    def reset(self, reason=None):
        self.history = deque(maxlen=3)
        self.last_sample_at = None
        self.raw = self.filtered = None
        self.armed = False
        self.near_since = self.return_since = self.away_since = None
        self.near_count = self.away_count = 0
        self.away_kind = None
        self.locked_once = self.lock_in_flight = False
        self.lock_unconfirmed = False
        self.state = 'WAITING_FOR_NEAR'
        self.reason = reason or ('Waiting for three fresh connected checks spanning at least ten seconds.' if self.connection_mode else
                                 'Waiting for three fresh near readings spanning at least ten seconds.')
        self.kind = 'unknown'

    def unknown(self, reason):
        self.reset(reason)
        self.state = 'UNKNOWN'

    def _cancel_away(self):
        self.away_since = None
        self.away_count = 0
        self.away_kind = None

    def observe(self, rssi, now_ms):
        return self.accept('measured', now_ms, rssi)

    def retain_presence(self, now_ms, reason):
        """A paired reply vetoes departure without fabricating a BLE RSSI."""
        if self.last_sample_at is None or not 0 < now_ms - self.last_sample_at <= self.stale_ms:
            self.unknown(reason)
            return
        self.last_sample_at = now_ms
        self.history.clear()
        self.raw = self.filtered = None
        self.near_since = self.return_since = None
        self.near_count = 0
        self._cancel_away()
        self.state = 'PAIRED_REACHABLE' if self.armed else 'WAITING_FOR_NEAR'
        self.reason = reason

    def accept(self, kind, now_ms, rssi=None, reason='', *, paired_handoff=False):
        valid_kinds = ('connected', 'disconnected') if self.connection_mode else ('measured', 'absent')
        if kind not in valid_kinds or (kind == 'measured' and
                (type(rssi) is not int or not -127 <= rssi <= 126)):
            self.unknown(reason or 'No usable connection measurement; fresh arming required.')
            return self.state
        if self.last_sample_at is not None:
            gap = now_ms - self.last_sample_at
            if gap <= 0:
                self.unknown('Duplicate or out-of-order reading; fresh arming required.')
                return self.state
            if gap > self.stale_ms:
                if paired_handoff and kind == 'absent':
                    # Keep the arm, but count only the new paired check
                    # towards departure. Expired readings never count.
                    self._cancel_away()
                else:
                    self.unknown('Readings expired; fresh arming required.')
        self.last_sample_at = now_ms
        self.kind = kind
        self.raw = rssi if kind == 'measured' else None
        if self.connection_mode:
            self.history.clear()
            self.filtered = self.raw = None
            classification = 'near' if kind == 'connected' else 'away'
        elif kind == 'absent':
            self.history.clear()
            self.filtered = None
            classification = 'away'
        else:
            self.history.append((now_ms, rssi))
            while self.history and now_ms - self.history[0][0] > self.stale_ms:
                self.history.popleft()
            self.filtered = median(value for _, value in self.history) if len(self.history) == 3 else None
            # A single non-away reading immediately cancels pending departure,
            # even when the median still reflects earlier weak readings.
            classification = 'band'
            if rssi >= self.near_threshold:
                classification = 'near' if self.filtered is not None and self.filtered >= self.near_threshold else 'warming'
            elif rssi <= self.away_threshold and self.filtered is not None and self.filtered <= self.away_threshold:
                classification = 'away'

        if not self.armed:
            if classification in ('near', 'warming'):
                if self.near_since is None:
                    self.near_since = now_ms
                self.near_count = min(3, self.near_count + 1)
                if (classification == 'near' and self.near_count >= 3
                        and now_ms - self.near_since >= self.arm_ms):
                    self.armed = True
                    self.state = 'NEAR_ARMED'
                    self.reason = ('GSConnect connection confirmed; ready to detect a disconnect.' if self.connection_mode else
                                   'Fresh nearby connection readings; ready to detect departure.')
                    return self.state
            else:
                self.near_since = None
                self.near_count = 0
            self.state = 'WAITING_FOR_NEAR'
            self.reason = ('Startup/recovery requires fresh connected checks; disconnection alone cannot arm.' if self.connection_mode else
                           'Startup/recovery requires fresh near readings; absence alone cannot arm.')
            return self.state

        if classification == 'away':
            self.return_since = None
            if self.away_since is None or self.away_kind != kind:
                self.away_since = now_ms
                self.away_count = 0
                self.away_kind = kind
            self.away_count = min(3, self.away_count + 1)
            if self.locked_once:
                self._away_after_request()
            else:
                self.state = 'AWAY_PENDING'
                self.reason = ('Confirming a sustained phone disconnect while the local network remains healthy.' if self.connection_mode else
                               'Waiting for sustained weak signal or repeated healthy-controller connection timeouts.')
        else:
            self._cancel_away()
            if classification == 'near':
                if self.state == 'NEAR_ARMED' and not self.locked_once:
                    self.return_since = None
                    return self.state
                if self.return_since is None:
                    self.return_since = now_ms
                if now_ms - self.return_since >= self.return_ms:
                    self.locked_once = False
                    self.lock_unconfirmed = False
                    self.state = 'NEAR_ARMED'
                    self.reason = ('GSConnect reconnection confirmed; ready for the next disconnect.' if self.connection_mode else
                                   'Nearby return confirmed; ready for the next departure.')
                else:
                    self.state = 'RETURN_PENDING'
                    self.reason = ('Confirming a stable GSConnect reconnection; no unlock is performed.' if self.connection_mode else
                                   'Confirming a stable nearby return; no unlock is performed.')
            else:
                self.return_since = None
                self.state = 'SIGNAL_UNCERTAIN'
                self.reason = 'Signal between thresholds or warming filter; pending transitions cancelled.'
        return self.state

    def eligible(self, now_ms):
        if self.last_sample_at is not None and now_ms - self.last_sample_at > self.stale_ms:
            self.unknown('Readings expired; no lock without fresh evidence.')
        return (self.armed and self.away_since is not None and self.away_count >= 3
                and self.last_sample_at - self.away_since >= self.away_ms
                and not self.locked_once and not self.lock_in_flight)

    def tick(self, now_ms, is_idle):
        should_lock = False
        if self.eligible(now_ms):
            if is_idle:
                self.lock_in_flight = True
                self.state = 'LOCK_REQUESTED'
                self.reason = 'Fresh departure evidence and GNOME idle confirmation; lock requested.'
                should_lock = True
            else:
                self.state = 'AWAY_WAITING_FOR_IDLE'
                self.reason = 'Departure confirmed; waiting for GNOME idle confirmation.'
        return {'state': self.state, 'should_lock': should_lock}

    def _away_after_request(self):
        if self.lock_unconfirmed:
            self.state = 'LOCK_UNCONFIRMED'
            self.reason = 'Lock was requested but could not be verified. A stable phone return is required before another request.'
            return
        self.state = 'LOCKED_AWAY'
        self.reason = ('Lock confirmed (or dry-run decision); waiting for a stable GSConnect reconnection.' if self.connection_mode else
                       'Lock confirmed (or dry-run decision); waiting for a stable nearby return.')

    def lock_succeeded(self, confirmed=True):
        self.lock_in_flight = False
        self.locked_once = True
        self.lock_unconfirmed = not confirmed
        self._away_after_request()

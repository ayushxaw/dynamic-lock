"""Authenticated Android BLE advertisements received through BlueZ."""

import hashlib
import hmac
import threading
import time

from gi.repository import Gio, GLib

from dynamic_lock_bluetooth import Sample

UUID = 'b27c93ba-f166-4761-8a21-67bdf5353761'
BLUEZ = 'org.bluez'
ADAPTER = BLUEZ + '.Adapter1'
DEVICE = BLUEZ + '.Device1'
PROPERTIES = 'org.freedesktop.DBus.Properties'


def beacon_token(key, slot):
    return hmac.digest(key, b'DynamicLock/1:' + str(slot).encode('ascii'), hashlib.sha256)[:8]


def valid_token(key, data, now):
    slot = int(now) // 5
    return len(data) == 8 and any(hmac.compare_digest(data, beacon_token(key, slot + offset))
                                   for offset in (0, -1, 1))


class CompanionSensor:
    def __init__(self, bus, key):
        self.bus, self.key = bus, bytes.fromhex(key)
        self.adapter = None
        self.lock = threading.Lock()
        self.latest = None

    def observe(self, path, props):
        with self.lock:
            if not self.adapter or not path.startswith(self.adapter + '/'):
                return
            data = props.get('ServiceData', {}).get(UUID, ())
            if valid_token(self.key, bytes(data), time.time()):
                self.latest = (time.monotonic(), path, props.get('RSSI'))

    def call(self, path, interface, method, args=None):
        return self.bus.call_sync(BLUEZ, path, interface, method, args, None,
                                  Gio.DBusCallFlags.NO_AUTO_START, 2500, None).unpack()

    def close(self):
        with self.lock:
            adapter, self.adapter = self.adapter, None
            self.latest = None
        if adapter:
            try:
                self.call(adapter, ADAPTER, 'StopDiscovery')
            except GLib.Error:
                pass

    def sample(self):
        try:
            objects = self.call('/', 'org.freedesktop.DBus.ObjectManager', 'GetManagedObjects')[0]
            if not self.adapter:
                adapters = sorted(path for path, interfaces in objects.items()
                                  if interfaces.get(ADAPTER, {}).get('Powered'))
                if not adapters:
                    return Sample('unknown', 'No powered Bluetooth adapter for the Android companion.')
                adapter = adapters[0]
                # UUID filtering can miss packets that carry the UUID only in
                # Service Data. Verify that field in the received event instead.
                self.call(adapter, ADAPTER, 'SetDiscoveryFilter', GLib.Variant('(a{sv})', ({
                    'Transport': GLib.Variant('s', 'le'),
                    'DuplicateData': GLib.Variant('b', True),
                },)))
                self.call(adapter, ADAPTER, 'StartDiscovery')
                with self.lock:
                    self.adapter = adapter
                return Sample('unknown', 'BLE scan starting; waiting for the Android companion.')
            properties = objects.get(self.adapter, {}).get(ADAPTER, {})
            if not properties.get('Powered') or not properties.get('Discovering'):
                self.close()
                return Sample('unknown', 'Local BLE scan stopped; retrying with fresh arming.')
            with self.lock:
                event = self.latest
                self.latest = None
            if event and time.monotonic() - event[0] <= 9:
                _, path, rssi = event
                if rssi is None:
                    rssi = objects.get(path, {}).get(DEVICE, {}).get('RSSI')
                if isinstance(rssi, int) and -127 <= rssi < 0:
                    return Sample('measured', 'Authenticated Android BLE advertisement.', rssi)
                return Sample('unknown', 'Android advertisement received without usable RSSI.')
            return Sample('absent', 'No recent authenticated Android advertisement; local BLE scan active.')
        except GLib.Error:
            self.close()
            return Sample('unknown', 'BlueZ BLE scan unavailable; check laptop Bluetooth and permissions.')

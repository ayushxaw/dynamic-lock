"""Nonblocking GNOME idle, lock verification, and desktop notifications."""

import logging
import shlex
import time

from gi.repository import Gio, GLib

MUTTER_IDLE = 'org.gnome.Mutter.IdleMonitor'
MUTTER_PATH = '/org/gnome/Mutter/IdleMonitor/Core'
SAVER = 'org.gnome.ScreenSaver'
SAVER_PATH = '/org/gnome/ScreenSaver'
LOGIN = 'org.freedesktop.login1'
LOGIN_SESSION = LOGIN + '.Session'
PROPERTIES = 'org.freedesktop.DBus.Properties'
NOTIFICATIONS = 'org.freedesktop.Notifications'
LOG = logging.getLogger(__name__)


def lock_settings_problem():
    source = Gio.SettingsSchemaSource.get_default()
    for schema, key, required in (
            ('org.gnome.desktop.screensaver', 'lock-enabled', True),
            ('org.gnome.desktop.lockdown', 'disable-lock-screen', False)):
        found = source.lookup(schema, True) if source else None
        if found is None or not found.has_key(key):
            return 'GNOME lock settings unavailable; use an Ubuntu GNOME session.'
        settings = Gio.Settings.new_full(found, None, None)
        if settings.get_boolean(key) != required:
            return 'GNOME screen locking is disabled in Settings or by policy; enable it before activation.'
    return None


class Desktop:
    def __init__(self, bus, system_bus=None):
        self.bus = bus
        self.system_bus = system_bus
        self.unlock_subscription = None

    def call(self, destination, path, interface, method, callback, parameters=None, *, bus=None):
        def done(connection, result):
            try:
                value = connection.call_finish(result).unpack()
            except GLib.Error:
                value = None
            callback(value)
        connection = self.bus if bus is None else bus
        connection.call(destination, path, interface, method, parameters, None,
                        Gio.DBusCallFlags.NO_AUTO_START, 1500, None, done)

    def idle(self, callback):
        def done(value):
            # Mutter GetIdletime is already in milliseconds (not microseconds).
            callback(float(value[0]) if value and type(value[0]) is int else None)
        self.call(MUTTER_IDLE, MUTTER_PATH, MUTTER_IDLE, 'GetIdletime', done)

    def active(self, callback):
        self.call(SAVER, SAVER_PATH, SAVER, 'GetActive',
                  lambda value: callback(value[0] if value and type(value[0]) is bool else None))

    def _login_property(self, path, interface, property_name, callback):
        self.call(LOGIN, path, PROPERTIES, 'Get',
                  lambda value: callback(value[0] if value else None),
                  GLib.Variant('(ss)', (interface, property_name)), bus=self.system_bus)

    def _display_session(self, callback):
        # The monitor runs under user systemd, so its own PID need not belong
        # to the GNOME login session. Use logind's primary display session.
        def found(display):
            session = display[1] if isinstance(display, tuple) and len(display) == 2 else None
            callback(session if isinstance(session, str) and session.startswith('/org/freedesktop/login1/session/') else None)
        self._login_property('/org/freedesktop/login1/user/self', LOGIN + '.User', 'Display', found)

    def _locked_hint(self, session, callback):
        self._login_property(session, LOGIN_SESSION, 'LockedHint',
                             lambda value: callback(value if type(value) is bool else None))

    def close(self):
        if self.unlock_subscription is not None:
            self.system_bus.signal_unsubscribe(self.unlock_subscription)
            self.unlock_subscription = None

    def _notify_after_unlock(self, session):
        if self.unlock_subscription is not None:
            return

        def notified(reply):
            if reply and type(reply[0]) is int and reply[0] > 0:
                LOG.info('GNOME accepted the Dynamic Lock notification.')
            else:
                LOG.warning('The desktop did not accept the Dynamic Lock notification.')

        def unlocked(locked):
            if locked is not False or self.unlock_subscription != subscription:
                return
            self.close()
            self.call(NOTIFICATIONS, '/org/freedesktop/Notifications', NOTIFICATIONS,
                      'Notify', notified, GLib.Variant('(susssasa{sv}i)', (
                          'Dynamic Lock', 0, 'system-lock-screen-symbolic',
                          'Laptop locked by Dynamic Lock',
                          'Your phone’s Bluetooth signal indicated it was away.', [], {}, -1)))

        def changed(_bus, _sender, _path, _interface, _signal, parameters):
            _, properties, invalidated = parameters.unpack()
            unlocked(properties.get('LockedHint'))
            if 'LockedHint' in invalidated and self.unlock_subscription == subscription:
                self._locked_hint(session, unlocked)

        subscription = self.system_bus.signal_subscribe(LOGIN, PROPERTIES, 'PropertiesChanged',
            session, LOGIN_SESSION, Gio.DBusSignalFlags.NONE, changed)
        self.unlock_subscription = subscription
        # Also cover an unlock between confirmation and the subscription.
        self._locked_hint(session, unlocked)

    def lock(self, command, guard, callback):
        """Report True if verified, False if dispatched, or None if cancelled before dispatch."""
        completed = False
        dispatched = False
        session = None
        was_locked = None

        def finish(success, confirmed_session=None):
            nonlocal completed
            if not completed:
                completed = True
                if confirmed_session:
                    self._notify_after_unlock(confirmed_session)
                callback(success)

        def verify(acknowledged):
            # A Lock reply can fail even though GNOME actually locked. Require
            # a fresh unlocked-to-locked transition for attribution in that case.
            check_hint = session is not None and was_locked is False
            if not check_hint and not acknowledged:
                finish(False)
                return
            deadline = time.monotonic() + (6 if check_hint else 3)
            readable_hint = False

            def check():
                if completed:
                    return GLib.SOURCE_REMOVE

                def result(locked):
                    nonlocal readable_hint
                    if check_hint and locked is not None:
                        readable_hint = True
                    if locked is True:
                        finish(True, session if check_hint else None)
                    elif time.monotonic() >= deadline:
                        if check_hint and not readable_hint and acknowledged:
                            self.active(lambda value: finish(value is True))
                        else:
                            finish(False)
                    else:
                        GLib.timeout_add(200, check)
                if check_hint:
                    self._locked_hint(session, result)
                else:
                    self.active(result)
                return GLib.SOURCE_REMOVE
            check()

        def gnome():
            nonlocal dispatched
            if not guard() or lock_settings_problem():
                if dispatched:
                    verify(False)
                else:
                    finish(None)
                return
            # GetActive alone can mean idle blanking. Only use it as fallback
            # after an acknowledged request. Prefer the login lock state.
            dispatched = True
            self.call(SAVER, SAVER_PATH, SAVER, 'Lock',
                      lambda value: verify(value is not None))

        def start(baseline=None):
            nonlocal dispatched, was_locked
            was_locked = baseline
            if not guard() or lock_settings_problem():
                finish(None)
                return
            if not command:
                gnome()
                return
            try:
                process = Gio.Subprocess.new(shlex.split(command),
                    Gio.SubprocessFlags.STDOUT_SILENCE | Gio.SubprocessFlags.STDERR_SILENCE)
            except (GLib.Error, ValueError):
                gnome()
                return
            dispatched = True
            timed_out = False

            def timeout():
                nonlocal timed_out
                timed_out = True
                process.force_exit()
                return GLib.SOURCE_REMOVE
            # Keep enough of the monitor's three-second evidence freshness
            # budget for the GNOME request, even if the helper hangs.
            timer = GLib.timeout_add(1000, timeout)

            def exited(child, result):
                if not timed_out:
                    GLib.source_remove(timer)
                try:
                    child.wait_check_finish(result)
                except GLib.Error:
                    pass
                # A custom command's exit status is not proof of locking.
                # Use the same verified GNOME path as the built-in action.
                gnome()
            process.wait_check_async(None, exited)

        def session_found(path):
            nonlocal session
            session = path
            if session:
                self._locked_hint(session, start)
            else:
                start()

        if self.system_bus is not None:
            self._display_session(session_found)
        else:
            start()

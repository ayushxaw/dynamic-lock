import unittest
from unittest.mock import Mock, patch

from gi.repository import GLib

from dynamic_lock_desktop import Desktop, LOGIN_SESSION, NOTIFICATIONS


class DesktopTests(unittest.TestCase):
    def test_mutter_idle_is_milliseconds(self):
        desktop = Desktop(Mock())
        desktop.call = lambda dest, path, interface, method, callback: callback((1250,))
        received = Mock()
        desktop.idle(received)
        received.assert_called_once_with(1250.0)

    def test_confirmation_required_not_just_successful_method_call(self):
        desktop = Desktop(Mock())
        desktop.call = Mock(side_effect=lambda dest, path, interface, method, callback: callback(()))
        desktop.active = Mock(side_effect=lambda callback: callback(False))
        result = Mock()
        with patch('dynamic_lock_desktop.lock_settings_problem', return_value=None), patch('dynamic_lock_desktop.time.monotonic', side_effect=[0, 4]):
            desktop.lock('', lambda: True, result)
        result.assert_called_once_with(False)
        self.assertEqual(desktop.call.call_args.args[3], 'Lock')

    def test_reports_success_only_when_screen_saver_active(self):
        desktop = Desktop(Mock())
        desktop.call = Mock(side_effect=lambda dest, path, interface, method, callback: callback(()))
        desktop.active = Mock(side_effect=lambda callback: callback(True))
        result = Mock()
        with patch('dynamic_lock_desktop.lock_settings_problem', return_value=None):
            desktop.lock('', lambda: True, result)
        result.assert_called_once_with(True)

    def test_cancelled_guard_or_disabled_lock_never_invokes_method(self):
        for guard, problem in ((False, None), (True, 'disabled')):
            desktop = Desktop(Mock())
            desktop.call = Mock()
            with patch('dynamic_lock_desktop.lock_settings_problem', return_value=problem):
                desktop.lock('', lambda: guard, Mock())
            desktop.call.assert_not_called()

    def test_custom_command_has_bounded_timeout_and_no_shell(self):
        desktop = Desktop(Mock())
        child = Mock()
        result = Mock()
        with patch('dynamic_lock_desktop.lock_settings_problem', return_value=None), patch('dynamic_lock_desktop.Gio.Subprocess.new', return_value=child) as spawn, patch('dynamic_lock_desktop.GLib.timeout_add', return_value=8) as timer:
            desktop.lock('my-lock "two words"', lambda: True, result)
            self.assertEqual(spawn.call_args.args[0], ['my-lock', 'two words'])
            self.assertEqual(timer.call_args.args[0], 1000)
            timer.call_args.args[1]()
        child.force_exit.assert_called_once()


if __name__ == '__main__':
    unittest.main()


class LockAcknowledgementTests(unittest.TestCase):
    def test_failed_lock_call_is_not_success_when_screen_is_already_blank(self):
        desktop = Desktop(Mock())
        desktop.call = Mock(side_effect=lambda dest, path, interface, method, callback: callback(None))
        desktop.active = Mock(side_effect=lambda callback: callback(True))
        result = Mock()
        with patch('dynamic_lock_desktop.lock_settings_problem', return_value=None):
            desktop.lock('', lambda: True, result)
        result.assert_called_once_with(False)
        desktop.active.assert_not_called()

    def test_custom_command_still_requires_explicit_gnome_lock(self):
        desktop = Desktop(Mock())
        desktop.call = Mock(side_effect=lambda dest, path, interface, method, callback: callback(()))
        desktop.active = Mock(side_effect=lambda callback: callback(True))
        child = Mock()
        child.wait_check_finish.return_value = True
        child.wait_check_async.side_effect = lambda cancellable, callback: callback(child, object())
        result = Mock()
        with patch('dynamic_lock_desktop.lock_settings_problem', return_value=None), patch('dynamic_lock_desktop.Gio.Subprocess.new', return_value=child), patch('dynamic_lock_desktop.GLib.timeout_add', return_value=8), patch('dynamic_lock_desktop.GLib.source_remove'):
            desktop.lock('true', lambda: True, result)
        self.assertEqual(desktop.call.call_args.args[3], 'Lock')
        result.assert_called_once_with(True)


class LockNotificationTests(unittest.TestCase):
    session = '/org/freedesktop/login1/session/_38'

    def setUp(self):
        self.system_bus = Mock()
        self.system_bus.signal_subscribe.return_value = 17
        self.desktop = Desktop(Mock(), self.system_bus)
        self.desktop._display_session = lambda callback: callback(self.session)
        self.result = Mock()

    def test_lost_lock_reply_can_notify_once_after_confirmed_unlock(self):
        states = iter((False, True, True))
        self.desktop._locked_hint = lambda _path, callback: callback(next(states))
        calls = []

        def call(destination, path, interface, method, callback, parameters=None):
            calls.append((destination, method, parameters))
            if method == 'Lock':
                callback(None)  # GNOME did lock, but the method returned an error.
        self.desktop.call = call

        with patch('dynamic_lock_desktop.lock_settings_problem', return_value=None):
            self.desktop.lock('', lambda: True, self.result)

        self.result.assert_called_once_with(True)
        self.assertEqual([method for _, method, _ in calls], ['Lock'])
        subscription = self.system_bus.signal_subscribe.call_args.args
        self.assertEqual(subscription[3:5], (self.session, LOGIN_SESSION))
        changed = subscription[-1]
        for locked in (True, False, False):
            changed(None, None, self.session, None, None, GLib.Variant('(sa{sv}as)', (
                LOGIN_SESSION, {'LockedHint': GLib.Variant('b', locked)}, [])))
        self.system_bus.signal_unsubscribe.assert_called_once_with(17)
        self.assertEqual([method for _, method, _ in calls], ['Lock', 'Notify'])
        self.assertEqual(calls[-1][0], NOTIFICATIONS)
        self.assertEqual(calls[-1][2].unpack()[3], 'Laptop locked by Dynamic Lock')

    def test_already_locked_session_does_not_get_a_notification(self):
        self.desktop._locked_hint = lambda _path, callback: callback(True)
        self.desktop.active = lambda callback: callback(True)
        self.desktop.call = lambda dest, path, interface, method, callback: callback(())
        with patch('dynamic_lock_desktop.lock_settings_problem', return_value=None):
            self.desktop.lock('', lambda: True, self.result)
        self.result.assert_called_once_with(True)
        self.system_bus.signal_subscribe.assert_not_called()

    def test_acknowledged_request_without_a_lock_transition_does_not_notify(self):
        self.desktop._locked_hint = lambda _path, callback: callback(False)
        self.desktop.call = lambda dest, path, interface, method, callback: callback(())
        with patch('dynamic_lock_desktop.lock_settings_problem', return_value=None), \
                patch('dynamic_lock_desktop.time.monotonic', side_effect=(0, 7)):
            self.desktop.lock('', lambda: True, self.result)
        self.result.assert_called_once_with(False)
        self.system_bus.signal_subscribe.assert_not_called()

    def test_temporary_unavailable_hint_does_not_end_verification_early(self):
        states = iter((False, None, True, True))
        self.desktop._locked_hint = lambda _path, callback: callback(next(states))
        self.desktop.active = Mock()
        self.desktop.call = lambda dest, path, interface, method, callback: callback(())
        with patch('dynamic_lock_desktop.lock_settings_problem', return_value=None), \
                patch('dynamic_lock_desktop.time.monotonic', side_effect=(0, 1)), \
                patch('dynamic_lock_desktop.GLib.timeout_add') as retry:
            self.desktop.lock('', lambda: True, self.result)
            self.result.assert_not_called()
            retry.call_args.args[1]()
        self.result.assert_called_once_with(True)
        self.desktop.active.assert_not_called()


class CustomHelperIntegrationTests(unittest.TestCase):
    def test_hanging_helper_is_killed_before_fresh_evidence_budget_expires(self):
        import time
        from gi.repository import Gio, GLib
        desktop = Desktop(Mock())
        desktop.call = Mock(side_effect=lambda dest, path, interface, method, callback: callback(()))
        desktop.active = Mock(side_effect=lambda callback: callback(True))
        loop = GLib.MainLoop()
        outcomes = []
        started = time.monotonic()
        expired = False
        processes = []
        original_spawn = Gio.Subprocess.new

        def spawn(*args):
            process = original_spawn(*args)
            processes.append(process)
            return process

        def watchdog():
            nonlocal expired
            expired = True
            loop.quit()
            return GLib.SOURCE_REMOVE

        def finished(success):
            outcomes.append(success)
            loop.quit()

        timer = GLib.timeout_add(4000, watchdog)
        try:
            with patch('dynamic_lock_desktop.lock_settings_problem', return_value=None), patch('dynamic_lock_desktop.Gio.Subprocess.new', side_effect=spawn):
                desktop.lock('/usr/bin/sleep 10', lambda: time.monotonic() - started < 3, finished)
                loop.run()
            self.assertFalse(expired)
            self.assertEqual(outcomes, [True])
            self.assertLess(time.monotonic() - started, 3)
            self.assertEqual(desktop.call.call_args.args[3], 'Lock')
        finally:
            if not expired:
                GLib.source_remove(timer)
            for process in processes:
                process.force_exit()
                process.wait(None)

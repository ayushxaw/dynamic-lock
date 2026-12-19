import time
import unittest
from unittest.mock import Mock, patch

from dynamic_lock_bluetooth import Sample
from dynamic_lock_companion import ADAPTER, UUID, CompanionSensor, PairedCrossCheck, beacon_token, valid_token


class CompanionTests(unittest.TestCase):
    key = bytes(range(16))
    adapter = '/org/bluez/hci0'

    def test_token_protocol_and_expiration(self):
        token = beacon_token(self.key, 123456)
        self.assertEqual(token.hex(), 'e9df7ccb84e813e0')
        self.assertTrue(valid_token(self.key, token, 123457 * 5))
        self.assertFalse(valid_token(self.key, token, 123458 * 5))
        self.assertFalse(valid_token(bytes(16), token, 123456 * 5))

    def test_live_event_only_and_local_scan_failure(self):
        sensor = CompanionSensor(Mock(), self.key.hex())
        sensor.adapter = self.adapter
        state = {'Powered': True, 'Discovering': True}
        sensor.call = Mock(return_value=({self.adapter: {ADAPTER: state}},))
        token = beacon_token(self.key, int(time.time()) // 5)
        props = {'ServiceData': {UUID: token}, 'RSSI': -55}
        sensor.observe('/org/bluez/hci1/dev_phone', props)
        self.assertEqual(sensor.sample().kind, 'absent')
        sensor.observe(self.adapter + '/dev_phone', props)
        self.assertEqual(sensor.sample().rssi, -55)
        self.assertEqual(sensor.sample().kind, 'pending')
        sensor.last_beacon_at -= 9
        self.assertEqual(sensor.sample().kind, 'absent')
        state['Discovering'] = False
        self.assertEqual(sensor.sample().kind, 'unknown')
        self.assertIsNone(sensor.adapter)

    def test_wall_clock_jump_invalidates_the_scan_before_it_can_report_absence(self):
        sensor = CompanionSensor(Mock(), self.key.hex())
        sensor.adapter = self.adapter
        sensor.clock_offset = 100
        sensor.call = Mock()
        with patch('dynamic_lock_companion.time.time', return_value=130), \
                patch('dynamic_lock_companion.time.monotonic', return_value=20):
            self.assertEqual(sensor.sample().kind, 'unknown')
        self.assertIsNone(sensor.adapter)
        sensor.call.assert_called_once_with(self.adapter, ADAPTER, 'StopDiscovery')


class PairedCrossCheckTests(unittest.TestCase):
    def setUp(self):
        self.near = Sample('measured', 'Nearby beacon.', -64)
        self.missing = Sample('absent', 'No beacon.')
        self.reply = Sample('reachable', 'Paired phone replied.')
        self.timeout = Sample('absent', 'Paired phone timed out.')
        self.beacon = Mock()
        self.classic = Mock()
        self.sensor = PairedCrossCheck(self.beacon, self.classic, -83, 30)

    def establish(self):
        self.beacon.sample.return_value = self.near
        self.classic.reachability.return_value = self.reply
        self.assertEqual(self.sensor.sample(), self.near)
        self.assertIsNotNone(self.sensor.verified_at)
        self.beacon.sample.return_value = self.missing

    def test_startup_silence_requires_previous_proof(self):
        self.beacon.sample.return_value = self.missing
        self.assertEqual(self.sensor.sample(), self.missing)
        self.classic.reachability.assert_not_called()

    def test_reply_vetoes_silence_and_timeout_can_corroborate(self):
        self.establish()
        self.assertEqual(self.sensor.sample().kind, 'classic_present')
        self.classic.reachability.return_value = self.timeout
        self.assertEqual(self.sensor.sample().kind, 'corroborated_absent')

    def test_fresh_beacon_during_timeout_vetoes_departure(self):
        self.establish()
        self.classic.reachability.return_value = self.timeout
        self.beacon.sample.side_effect = [self.missing, self.near]
        self.assertEqual(self.sensor.sample(), self.near)

    def test_local_check_failure_discards_verification(self):
        self.establish()
        self.classic.reachability.return_value = Sample('unknown', 'Local controller failed.')
        self.assertEqual(self.sensor.sample().kind, 'unknown')
        self.assertEqual(self.sensor.sample(), self.missing)
        self.assertEqual(self.classic.reachability.call_count, 2)

    def test_old_verification_cannot_confirm_absence(self):
        self.establish()
        self.sensor.verified_at -= 91
        self.assertEqual(self.sensor.sample(), self.missing)
        self.assertEqual(self.classic.reachability.call_count, 1)

    def test_unsuccessful_refresh_under_near_beacon_preserves_proof_for_new_check(self):
        for failed_refresh in (self.timeout, Sample('unknown', 'Unusable response.')):
            with self.subTest(refresh=failed_refresh.kind):
                self.sensor.close()
                self.establish()
                verified = self.sensor.verified_at
                self.sensor.next_check = 0
                self.classic.reachability.return_value = failed_refresh
                self.beacon.sample.return_value = self.near
                self.assertEqual(self.sensor.sample(), self.near)
                self.assertEqual(self.sensor.verified_at, verified)
                self.beacon.sample.return_value = self.missing
                self.classic.reachability.return_value = self.timeout
                self.assertEqual(self.sensor.sample().kind, 'corroborated_absent')

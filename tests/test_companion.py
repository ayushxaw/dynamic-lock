import time
import unittest
from unittest.mock import Mock, patch

from dynamic_lock_companion import ADAPTER, UUID, CompanionSensor, beacon_token, valid_token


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

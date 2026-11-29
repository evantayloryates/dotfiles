"""Observer state transitions are tested without real network or notifications."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('observer', Path(__file__).with_name('observer.py'))
observer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(observer)


class ObserverTests(unittest.TestCase):
    def test_outage_requires_three_samples_and_recovery_two(self):
        state = {'state': 'healthy'}
        for i in range(2):
            state, alert = observer.advance(state, 'carter-unreachable', i * 60)
            self.assertEqual(state['state'], 'healthy')
            self.assertFalse(alert)
        state, alert = observer.advance(state, 'carter-unreachable', 120)
        self.assertTrue(alert)
        state, alert = observer.advance(state, 'carter-unreachable', 180)
        self.assertFalse(alert)
        state, alert = observer.advance(state, 'healthy', 240)
        self.assertFalse(alert)
        state, alert = observer.advance(state, 'healthy', 300)
        self.assertTrue(alert)
        self.assertEqual(len(state['events']), 2)

    def test_local_disconnect_and_observation_gap_do_not_prove_outage(self):
        state = {'state': 'healthy', 'candidate': 'carter-unreachable', 'candidate_count': 2, 'checked_at': 10}
        state, alert = observer.advance(state, 'carter-unreachable', 1000)
        self.assertEqual(state['candidate_count'], 1)
        self.assertFalse(alert)
        for i in range(5):
            state, alert = observer.advance(state, 'observer-offline', 1060 + i * 60)
            self.assertFalse(alert)
            self.assertEqual(state['candidate_count'], 0)

    def test_recovery_survives_observer_network_gap(self):
        state = {'state': 'carter-unreachable'}
        state, alert = observer.advance(state, 'observer-offline', 1000)
        self.assertFalse(alert)
        state, alert = observer.advance(state, 'healthy', 1060)
        self.assertFalse(alert)
        state, alert = observer.advance(state, 'healthy', 1120)
        self.assertTrue(alert)

    def test_remote_failure_with_healthy_local_tailnet_is_not_observer_offline(self):
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(observer, 'STATE', Path(directory)), \
             patch.object(observer.carter, 'host_config', return_value={}), \
             patch.object(observer.carter, 'guard'), \
             patch.object(observer, 'own_tailnet_online', return_value=True), \
             patch.object(observer, 'candidate', side_effect=observer.RemoteProbeError('service-degraded', True)):
            result = observer.tick(1000)
            self.assertEqual(result['candidate'], 'service-degraded')
            self.assertTrue(result['authenticated_ssh'])

    def test_failed_alert_is_retried_with_bounded_backoff(self):
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(observer, 'STATE', Path(directory)), \
             patch.object(observer.carter, 'host_config', return_value={}), \
             patch.object(observer.carter, 'guard'), \
             patch.object(observer, 'candidate', return_value=('carter-unreachable', {}, False)), \
             patch.object(observer, 'notification', side_effect=[{'accepted': False}, {'accepted': True}]) as notify:
            for tick in (1000, 1060, 1120, 1180):
                observer.tick(tick)
            self.assertEqual(notify.call_count, 1)
            observer.tick(1240)
            self.assertEqual(notify.call_count, 2)
            self.assertNotIn('pending_notification', observer.read_json(Path(directory)/'state.json', {}))

    def test_carter_cannot_host_its_own_observer(self):
        with patch.object(observer.carter, 'local_names', return_value={'carter'}):
            with self.assertRaises(RuntimeError):
                observer.require_penelope()

    def test_boot_lock_verified_once_does_not_alert_on_later_maintenance_unlock(self):
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(observer, 'STATE', Path(directory)), \
             patch.object(observer.carter, 'host_config', return_value={}), \
             patch.object(observer.carter, 'guard'), \
             patch.object(observer, 'notification') as notify:
            base = {'schema': 1, 'boot_epoch': 1, 'screen_state': 'locked'}
            with patch.object(observer, 'candidate', return_value=('healthy', {'health': base}, True)):
                observer.tick(1000)
                observer.tick(1060)
            base['screen_state'] = 'unlocked'
            with patch.object(observer, 'candidate', return_value=('healthy', {'health': base}, True)):
                state = observer.tick(1500)
            self.assertEqual(state['state'], 'healthy')
            notify.assert_not_called()

    def test_failing_boot_lock_obeys_grace_period_and_failure_threshold(self):
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(observer, 'STATE', Path(directory)), \
             patch.object(observer.carter, 'host_config', return_value={}), \
             patch.object(observer.carter, 'guard'), \
             patch.object(observer, 'notification', return_value={'accepted': True}) as notify, \
             patch.object(observer, 'candidate', return_value=('healthy', {'health': {'boot_epoch': 2, 'screen_state': 'unlocked'}}, True)):
            observer.private_json(Path(directory) / 'state.json', {'boot_epoch': 1, 'state': 'healthy'})
            for tick in (1000, 1060, 1120, 1180):
                observer.tick(tick)
            notify.assert_not_called()
            for tick in (1240, 1300, 1360):
                state = observer.tick(tick)
            self.assertEqual(state['state'], 'startup-unlocked')
            notify.assert_called_once_with('startup-unlocked')

    def test_first_observation_during_existing_unlocked_session_does_not_alarm(self):
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(observer, 'STATE', Path(directory)), \
             patch.object(observer.carter, 'host_config', return_value={}), \
             patch.object(observer.carter, 'guard'), \
             patch.object(observer, 'notification') as notify, \
             patch.object(observer, 'candidate', return_value=('healthy', {'health': {'boot_epoch': 9, 'screen_state': 'unlocked'}}, True)):
            for tick in (1000, 1060, 1120, 1180, 1240, 1300, 1360):
                result = observer.tick(tick)
            self.assertEqual(result['state'], 'healthy')
            notify.assert_not_called()


if __name__ == '__main__':
    unittest.main()

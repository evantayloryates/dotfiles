import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

import plex


def section(desired, key='1', location=None):
    node = ET.Element('Directory', title=desired[0], type=desired[1], key=key)
    ET.SubElement(node, 'Location', path=location or desired[-1])
    return node


class PlexTests(unittest.TestCase):
    def test_existing_exact_libraries_do_not_create_or_rescan(self):
        root = ET.Element('MediaContainer')
        for desired in plex.LIBRARIES:
            root.append(section(desired))
        with patch.object(plex, 'api', return_value=root) as api:
            self.assertEqual(plex.ensure_libraries(), [])
        self.assertTrue(all(call.args == ('/library/sections',) for call in api.call_args_list))

    def test_late_layout_conflict_prevents_earlier_creation(self):
        root = ET.Element('MediaContainer')
        root.append(section(plex.LIBRARIES[1], location='/Volumes/Other'))
        with patch.object(plex, 'api', return_value=root) as api:
            with self.assertRaises(RuntimeError):
                plex.ensure_libraries()
        api.assert_called_once_with('/library/sections')

    def test_duplicate_name_is_rejected(self):
        root = ET.Element('MediaContainer')
        root.extend([section(plex.LIBRARIES[0]), section(plex.LIBRARIES[0], key='2')])
        with patch.object(plex, 'api', return_value=root):
            with self.assertRaises(RuntimeError):
                plex.ensure_libraries()

    def test_only_explicit_safe_roots_are_created_and_scanned(self):
        stored = ET.Element('MediaContainer')
        calls = []

        def api(path, method='GET', params=None):
            calls.append((path, method, params))
            if method == 'POST':
                desired = next(x for x in plex.LIBRARIES if x[0] == params['name'])
                stored.append(section(desired, key=str(len(stored) + 1)))
            return stored

        with patch.object(plex, 'api', side_effect=api):
            self.assertEqual(plex.ensure_libraries(), ['Movies', 'TV Shows'])
        created = [params['location'] for _, method, params in calls if method == 'POST']
        self.assertEqual(created, ['/Volumes/Media/plex-media/cinemas', '/Volumes/Media/plex-media/series'])
        self.assertEqual([p for p, _, _ in calls if p.endswith('/refresh')],
                         ['/library/sections/1/refresh', '/library/sections/2/refresh'])

    def test_missing_or_wrong_volume_is_not_accepted(self):
        from types import SimpleNamespace
        import plistlib
        for result in (SimpleNamespace(returncode=1, stdout=b''),
                       SimpleNamespace(returncode=0, stdout=plistlib.dumps({
                           'MountPoint': plex.VOLUME, 'VolumeUUID': 'different-drive'}))):
            with patch.object(plex.subprocess, 'run', return_value=result):
                self.assertFalse(plex.volume_status()['expected_volume'])


if __name__ == '__main__':
    unittest.main()

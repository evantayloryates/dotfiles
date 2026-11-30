import io
import unittest
import urllib.error
from unittest.mock import patch
import xml.etree.ElementTree as ET

import plex


def section(desired, key='1', location=None):
    node = ET.Element('Directory', title=desired[0], type=desired[1], key=key,
                      agent=desired[3], scanner=desired[4])
    ET.SubElement(node, 'Location', path=location or desired[-1])
    return node


class PlexTests(unittest.TestCase):
    def test_gateway_refuses_anonymous_success_before_touching_native_settings(self):
        with patch.object(plex.urllib.request, 'build_opener') as opener, \
                patch.object(plex, 'api') as api:
            with self.assertRaises(RuntimeError):
                plex.advertise_gateway()
            request = opener.return_value.open.call_args.args[0]
            self.assertEqual(request.full_url, plex.GATEWAY_URL + '/library/sections')
            self.assertNotIn('x-plex-token', {k.lower() for k in request.headers})
            self.assertNotIn('authorization', {k.lower() for k in request.headers})
            api.assert_not_called()

    def test_gateway_refuses_redirect_or_non_json_denial(self):
        for code, content_type in ((302, 'text/html'), (401, 'text/html')):
            error = urllib.error.HTTPError(plex.GATEWAY_URL, code, 'rejected',
                {'Content-Type': content_type}, io.BytesIO(b''))
            with patch.object(plex.urllib.request, 'build_opener') as opener, \
                    patch.object(plex, 'api') as api:
                opener.return_value.open.side_effect = error
                with self.assertRaises(RuntimeError):
                    plex.advertise_gateway()
                api.assert_not_called()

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

    def test_adult_online_agent_conflict_prevents_any_creation_or_scan(self):
        root = ET.Element('MediaContainer')
        adult = section(plex.LIBRARIES[2])
        adult.set('agent', 'tv.plex.agents.movie')
        root.append(adult)
        with patch.object(plex, 'api', return_value=root) as api:
            with self.assertRaises(RuntimeError):
                plex.ensure_libraries()
        api.assert_called_once_with('/library/sections')

    def test_only_explicit_safe_roots_are_created_and_scanned(self):
        stored = ET.Element('MediaContainer')
        calls = []

        def api(path, method='GET', params=None):
            calls.append((path, method, params))
            if method == 'POST' and path == '/library/sections':
                desired = next(x for x in plex.LIBRARIES if x[0] == params['name'])
                stored.append(section(desired, key=str(len(stored) + 1)))
            return stored

        with patch.object(plex, 'api', side_effect=api):
            self.assertEqual(plex.ensure_libraries(), ['Movies', 'TV Shows', 'Adult'])
        created = [params['location'] for path, method, params in calls
                   if method == 'POST' and path == '/library/sections']
        self.assertEqual(created, ['/Volumes/Media/plex-media/cinemas', '/Volumes/Media/plex-media/series',
                                   '/Volumes/Media/plex-media/adult'])
        adult = next(params for path, _, params in calls
                     if path == '/library/sections' and params and params.get('name') == 'Adult')
        self.assertEqual(adult['agent'], 'com.plexapp.agents.none')
        self.assertEqual(adult['scanner'], 'Plex Video Files Scanner')
        self.assertEqual(adult['language'], 'xn')
        self.assertEqual(adult['prefs[hidden]'], '2')
        self.assertEqual(adult['prefs[enableBIFGeneration]'], '0')
        self.assertEqual([p for p, _, _ in calls if p.endswith('/refresh')],
                         ['/library/sections/1/refresh', '/library/sections/2/refresh',
                          '/library/sections/3/refresh'])
        self.assertTrue(all(method == 'POST' for path, method, _ in calls if path.endswith('/refresh')))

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

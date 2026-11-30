#!/usr/bin/env python3
"""Carter's opted-in Plex service. Native account authorization stays outside Git."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

from always_on import install_plist, require_carter
from server_mode import job_status, private_json

APP = Path('/Applications/Plex Media Server.app')
STATE = Path.home() / '.local/state/carter-plex'
LABEL = 'com.taylor.carter-plex'
VOLUME = '/Volumes/Media'
VOLUME_UUID = '064B4C1E-F2A7-43DA-ACA0-781C35D58B12'
GATEWAY_URL = 'https://plex.yates.live:443'
LIBRARIES = (
    ('Movies', 'movie', '1', 'tv.plex.agents.movie', 'Plex Movie', VOLUME + '/plex-media/cinemas'),
    ('TV Shows', 'show', '2', 'tv.plex.agents.series', 'Plex TV Series', VOLUME + '/plex-media/series'),
    ('Adult', 'movie', '1', 'com.plexapp.agents.none', 'Plex Video Files Scanner', VOLUME + '/plex-media/adult'),
)
SETTINGS = {'FriendlyName': 'Carter', 'autoEmptyTrash': '0', 'allowMediaDeletion': '0',
            'FSEventLibraryUpdatesEnabled': '1', 'FSEventLibraryPartialScanEnabled': '1',
            'ScheduledLibraryUpdatesEnabled': '1', 'ScheduledLibraryUpdateInterval': '3600',
            'HardwareAcceleratedCodecs': '1', 'secureConnections': '1',
            'PublishServerOnPlexOnlineKey': '0', 'RelayEnabled': '0',
            'DlnaEnabled': '0', 'allowedNetworks': ''}


def native_preferences():
    path = Path.home() / 'Library/Preferences/com.plexapp.plexmediaserver.plist'
    return plistlib.loads(path.read_bytes()) if path.exists() else {}


def api(path, method='GET', params=None, token=None):
    token = token or native_preferences().get('PlexOnlineToken')
    if not token:
        raise RuntimeError('Plex must first be signed into the intended account on Carter.')
    if params:
        path += '?' + urllib.parse.urlencode(params, doseq=True)
    request = urllib.request.Request('http://127.0.0.1:32400' + path, method=method,
        headers={'X-Plex-Token': token, 'X-Plex-Client-Identifier': 'dotfiles-carter-setup'})
    with urllib.request.urlopen(request, timeout=30) as response:
        return ET.fromstring(response.read() or b'<ok/>')


def advertise_gateway():
    """Opt in to discovery of the deployed gateway; never open a router port."""
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, request, fp, code, message, headers, newurl):
            return None

    # Probe without the native management credential. A healthy public route
    # must enforce authentication, with normal HTTPS certificate validation.
    request = urllib.request.Request(GATEWAY_URL + '/library/sections',
        headers={'Accept': 'application/json'})
    try:
        with urllib.request.build_opener(NoRedirect()).open(request, timeout=20):
            raise RuntimeError('The public gateway must reject anonymous catalog access.')
    except urllib.error.HTTPError as response:
        try:
            if response.code != 401 or not response.headers.get('Content-Type', '').startswith('application/json'):
                raise RuntimeError('The public gateway is not ready for authenticated discovery.')
        finally:
            response.close()
    settings = {x.get('id'): x.get('value') for x in api('/:/prefs')}
    urls = [x.strip() for x in (settings.get('customConnections') or '').split(',') if x.strip()]
    changed = GATEWAY_URL not in urls
    if changed:
        api('/:/prefs', 'PUT', {'customConnections': ','.join([*urls, GATEWAY_URL])})
    saved = {x.get('id'): x.get('value') for x in api('/:/prefs')}
    if GATEWAY_URL not in [x.strip() for x in (saved.get('customConnections') or '').split(',')]:
        raise RuntimeError('Plex gateway discovery setting did not persist.')
    return {'changed': changed, 'gateway_advertised': True,
            'discovery_url': GATEWAY_URL, 'client_discovery_verified': False}


def volume_status():
    result = subprocess.run(['/usr/sbin/diskutil', 'info', '-plist', VOLUME], capture_output=True)
    if result.returncode:
        return {'mounted': False, 'expected_volume': False}
    info = plistlib.loads(result.stdout)
    return {'mounted': info.get('MountPoint') == VOLUME,
            'expected_volume': info.get('VolumeUUID') == VOLUME_UUID}


def library_matches(section, desired):
    name, kind, _, agent, scanner, location = desired
    return (section.get('title') == name and section.get('type') == kind and
            section.get('agent') == agent and section.get('scanner') == scanner and
            [x.get('path') for x in section.findall('Location')] == [location])


def ensure_libraries():
    sections = list(api('/library/sections').findall('Directory'))
    # Preflight the complete layout before creating anything.
    for desired in LIBRARIES:
        matches = [s for s in sections if s.get('title') == desired[0]]
        if matches and (len(matches) != 1 or not library_matches(matches[0], desired)):
            raise RuntimeError(f'{desired[0]} already exists with a different layout; review it before changing it.')
    created = []
    for desired in LIBRARIES:
        name, kind, code, agent, scanner, location = desired
        matches = [s for s in sections if s.get('title') == name]
        if matches:
            continue
        params = {'name': name, 'type': code, 'agent': agent,
            'scanner': scanner, 'language': 'xn' if agent == 'com.plexapp.agents.none' else 'en-US', 'location': location,
            'prefs[enableBIFGeneration]': '0'}
        if name == 'Adult':
            # Local Personal Media agent; no online title matching. Keep this
            # separate library out of home recommendations and global search.
            params.update({'prefs[hidden]': '2', 'prefs[enableCinemaTrailers]': '0'})
        api('/library/sections', 'POST', params)
        created.append(name)
    # Scan only newly created, explicitly configured roots, never their parent.
    for section in api('/library/sections').findall('Directory'):
        if section.get('title') in created:
            api('/library/sections/' + section.get('key') + '/refresh', 'POST')
    return created


def service_definition():
    return {'Label': LABEL, 'RunAtLoad': True, 'KeepAlive': True, 'ThrottleInterval': 30,
            'ProcessType': 'Background',
            # open -W supervises the native app, including when it was already running.
            'ProgramArguments': ['/usr/bin/open', '-g', '-W', str(APP)],
            'StandardOutPath': str(STATE / 'startup.log'),
            'StandardErrorPath': str(STATE / 'startup.log')}


def install_service():
    STATE.mkdir(parents=True, exist_ok=True, mode=0o700)
    log = STATE / 'startup.log'
    log.touch(mode=0o600, exist_ok=True)
    log.chmod(0o600)
    destination = Path.home() / 'Library/LaunchAgents' / (LABEL + '.plist')
    changed = install_plist(destination, service_definition())
    domain = f'gui/{os.getuid()}'
    loaded = job_status(LABEL)['loaded']
    subprocess.run(['/bin/launchctl', 'enable', domain + '/' + LABEL], check=True)
    # Never interrupt a running server/playback merely to reapply setup.
    if not loaded:
        subprocess.run(['/bin/launchctl', 'bootstrap', domain, str(destination)], check=True)
    return {'definition_changed': changed, 'reload_deferred': changed and loaded}


def install_app():
    if APP.exists():
        return False
    with urllib.request.urlopen('https://plex.tv/api/downloads/5.json', timeout=30) as response:
        release = json.load(response)['computer']['MacOS']['releases'][0]
    if not release['url'].startswith('https://downloads.plex.tv/'):
        raise RuntimeError('Unexpected Plex download host.')
    with tempfile.TemporaryDirectory(prefix='carter-plex-install-') as directory:
        stage = Path(directory)
        archive = stage / 'plex.zip'
        urllib.request.urlretrieve(release['url'], archive)
        if hashlib.sha1(archive.read_bytes()).hexdigest() != release['checksum']:
            raise RuntimeError('Plex download checksum mismatch.')
        subprocess.run(['/usr/bin/ditto', '-x', '-k', str(archive), str(stage)], check=True)
        bundle = stage / APP.name
        for args in (['/usr/bin/codesign', '--verify', '--deep', '--strict', str(bundle)],
                     ['/usr/sbin/spctl', '--assess', '--type', 'execute', str(bundle)]):
            result = subprocess.run(args, capture_output=True)
            if result.returncode:
                raise RuntimeError('Plex application signature/Gatekeeper verification failed.')
        if APP.exists():
            raise RuntimeError('Plex appeared during install; refusing to overwrite it.')
        subprocess.run(['/usr/bin/ditto', str(bundle), str(APP)], check=True)
    return True


def check():
    identity = api('/identity')
    settings = {x.get('id'): x.get('value') for x in api('/:/prefs')}
    sections = list(api('/library/sections').findall('Directory'))
    libraries = []
    for desired in LIBRARIES:
        matching = [x for x in sections if library_matches(x, desired)]
        item_count = 0
        if len(matching) == 1:
            result = api('/library/sections/' + matching[0].get('key') + '/all', params={
                'X-Plex-Container-Start': '0', 'X-Plex-Container-Size': '0'})
            item_count = int(result.get('totalSize', result.get('size', '0')))
        libraries.append({'title': desired[0], 'layout_matches': len(matching) == 1,
                          'items': item_count})
    volume = volume_status()
    job = job_status(LABEL)
    result = {'version': identity.get('version'), 'claimed': identity.get('claimed') == '1',
              'volume': volume, 'service': job, 'libraries': libraries,
              'settings_match': all(settings.get(k) == v for k, v in SETTINGS.items()),
              'gateway_advertised': GATEWAY_URL in [x.strip() for x in (settings.get('customConnections') or '').split(',')],
              'private_media': 'Adult indexing configured; content never opened or used in playback tests',
              'public_endpoint': 'gateway routing and authorization managed by yates.live'}
    result['ready'] = (result['claimed'] and all(volume.values()) and job.get('state') == 'running'
        and result['settings_match'] and all(x['layout_matches'] for x in libraries)
        and sum(x['items'] for x in libraries) > 0)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['setup', 'check', 'gateway'])
    args = parser.parse_args()
    require_carter()
    if args.action == 'gateway':
        print(json.dumps(advertise_gateway(), indent=2))
        return 0
    if args.action == 'setup':
        if not all(volume_status().values()):
            raise RuntimeError('The expected Media drive is not mounted; no library changes made.')
        install_app()
        existing = {x.get('id'): x.get('value') for x in api('/:/prefs')}
        changed = {k: v for k, v in SETTINGS.items() if existing.get(k) != v}
        if changed:
            api('/:/prefs', 'PUT', changed)
        created = ensure_libraries()
        service = install_service()
        private_json(STATE / 'configured.json', {'volume_uuid': VOLUME_UUID,
            'library_roots': [x[-1] for x in LIBRARIES],
            'gateway_advertised': GATEWAY_URL in [x.strip() for x in (existing.get('customConnections') or '').split(',')]})
        print(json.dumps({'created_libraries': created, 'changed_settings': list(changed),
                          'service': service}, indent=2))
    else:
        result = check()
        print(json.dumps(result, indent=2))
        return 0 if result['ready'] else 1
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except urllib.error.HTTPError as exc:
        print(f'Carter Plex API returned HTTP {exc.code}.', file=sys.stderr)
        sys.exit(2)
    except (OSError, RuntimeError, ValueError, ET.ParseError, subprocess.SubprocessError) as exc:
        # Avoid exception URLs/headers: authorization is never placed in arguments or output.
        print(f'Carter Plex: {type(exc).__name__}. Check native sign-in, drive access and service state.', file=sys.stderr)
        sys.exit(2)

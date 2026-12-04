"""Docker-save archivum konfiguracio-digestje; fuggetlen a Docker tarolotipusatol."""
import argparse
import hashlib
import json
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def archive_identity(path, reference):
    """A nyers config bajtjait hash-eli, nem a scanner altal kozolt erteket veszi at.

    Ez a projekt egyplatformos image-et ad ki. Tobb image-et tartalmazo archivum
    eseten nem talalgatunk, melyiket vizsgalta a Trivy. Nem bontunk fajlokat lemezre.
    """
    def normalized_tag(tag):
        return tag.removeprefix('docker.io/library/')

    try:
        with tarfile.open(path, 'r:*') as archive:
            members = archive.getmembers()

            def read_json(name):
                if not isinstance(name, str):
                    raise ValueError('Ervenytelen image-metaadat fajlnev.')
                matches = [item for item in members if item.name == name]
                if (len(matches) != 1 or not matches[0].isfile()
                        or matches[0].size > 4 * 1024 * 1024):
                    raise ValueError('Hianyzo, tobbszoros vagy ervenytelen image-metaadat: ' + name)
                with archive.extractfile(matches[0]) as stream:
                    raw = stream.read()
                return raw, json.loads(raw)

            _, manifest = read_json('manifest.json')
            if not isinstance(manifest, list) or len(manifest) != 1:
                raise ValueError('Egyetlen image-et tartalmazo docker-save archivum szukseges.')
            entry = manifest[0]
            if not isinstance(entry, dict):
                raise ValueError('Hibas docker-save manifest.')
            tags = entry.get('RepoTags') or []
            if not isinstance(tags, list) or not all(isinstance(tag, str) for tag in tags):
                raise ValueError('Hibas image tag lista.')
            if normalized_tag(reference) not in [normalized_tag(tag) for tag in tags]:
                raise ValueError('Az archivumban nincs meg a vart image tag: ' + reference)
            raw, config = read_json(entry['Config'])
            config_hash = hashlib.sha256(raw).hexdigest()
            # Klasszikus Docker es containerd docker-save formatum.
            if entry['Config'] not in (config_hash + '.json', 'blobs/sha256/' + config_hash):
                raise ValueError('Az archivum konfiguraciofajljanak neve es SHA-256 hash-e elter.')
            if (not isinstance(config, dict) or not isinstance(config.get('os'), str)
                    or not isinstance(config.get('architecture'), str)
                    or not isinstance(config.get('rootfs'), dict)
                    or config['rootfs'].get('type') != 'layers'
                    or not isinstance(config['rootfs'].get('diff_ids'), list)):
                raise ValueError('Hianyos image konfiguracio.')
            layers = entry.get('Layers')
            if not isinstance(layers, list) or len(layers) != len(config['rootfs']['diff_ids']):
                raise ValueError('Hianyos image reteglista.')
            for name in layers:
                matches = [item for item in members if item.name == name]
                if len(matches) != 1 or not matches[0].isfile():
                    raise ValueError('Hianyzo vagy ervenytelen image reteg: ' + name)
            runtime = config.get('config') or {}
            if not isinstance(runtime, dict) or not isinstance(runtime.get('Labels') or {}, dict):
                raise ValueError('Hibas image runtime konfiguracio vagy cimkek.')
            return {'image_id': 'sha256:' + config_hash,
                    'platform': config['os'] + '/' + config['architecture'],
                    'config_file': entry['Config'],
                    'labels': runtime.get('Labels') or {}}
    except tarfile.TarError as exc:
        raise ValueError('Nem olvashato docker-save archivum: ' + str(exc)) from exc


def docker_identity(reference, run):
    """A helyi tag altal jelolt tenyleges tartalmat ellenorzi, uj build nelkul."""
    with tempfile.TemporaryDirectory(prefix='turanyom-image-check-') as directory:
        path = Path(directory) / 'image.tar'
        run(['docker', 'image', 'save', '--output', str(path), reference])
        return archive_identity(path, reference)


def verify_archive(path, metadata):
    if sha256_file(path) != metadata['archive_sha256']:
        raise ValueError('Az image archivum SHA-256 osszege elter.')
    identity = archive_identity(path, metadata['image_ref'])
    if identity['image_id'] != metadata['image_id']:
        raise ValueError('Az archivum konfiguracio-digestje nem egyezik a release image_id ertekevel.')
    if identity['platform'] != metadata['platform']:
        raise ValueError('Az archivum platformja nem egyezik a release metaadataival.')
    for label, key in [('revision', 'source_commit'), ('version', 'version')]:
        if identity['labels'].get('org.opencontainers.image.' + label) != metadata[key]:
            raise ValueError('Az image OCI cimkeje nem egyezik a release metaadataival: ' + label)
    return identity


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('archive')
    p.add_argument('path')
    p.add_argument('reference')
    p = sub.add_parser('docker')
    p.add_argument('reference')
    args = parser.parse_args(argv)
    try:
        if args.command == 'archive':
            result = archive_identity(args.path, args.reference)
        else:
            result = docker_identity(args.reference, lambda command: subprocess.run(command, check=True))
        print(json.dumps(result, indent=2))
        return 0
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as exc:
        print('Image identity check failed:', exc, file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())

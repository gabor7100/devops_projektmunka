import hashlib
import json

import pytest

from scripts.k8s import read_release, runtime_identity, select_values


def candidate(tmp_path, image_archive):
    archive = tmp_path / 'turanyom-image.tar.gz'
    identity = image_archive(archive, layout='containerd')
    image = identity['image_id']
    names = ['Flask', 'gunicorn', 'psycopg', 'defusedxml']
    scan = {'SchemaVersion': 2, 'ArtifactType': 'container_image', 'Metadata': {'ImageID': image},
            'Results': [{'Class': 'os-pkgs', 'Packages': [{'Name': 'libc6'}]},
                        {'Type': 'python-pkg', 'Packages': [{'Name': n} for n in names]}]}
    reports = {'vulnerabilities.json': scan,
               'sbom.cdx.json': {'bomFormat': 'CycloneDX', 'components': [{'name': n} for n in names]},
               'secrets-summary.json': {'status': 'PASS', 'count': 0}, 'policy.json': {}}
    metadata = {'version': '0.1.0', 'source_commit': 'b' * 40, 'image_id': image,
                'docker_image_id': identity['docker_image_id'], 'platform': 'linux/amd64',
                'image_ref': 'turanyom:v0.1.0-' + 'b' * 40, 'archive': archive.name,
                'archive_sha256': hashlib.sha256(archive.read_bytes()).hexdigest(),
                'postgres_test_image': 'postgres@sha256:' + 'c' * 64, 'workflow_run': 'https://example.invalid/test',
                'report_sha256': {}}
    for name, content in reports.items():
        path = tmp_path / name
        path.write_text(json.dumps(content))
        metadata['report_sha256'][name] = hashlib.sha256(path.read_bytes()).hexdigest()
    (tmp_path / 'metadata.json').write_text(json.dumps(metadata))
    return metadata


def test_valid_release_keeps_original_image_identity(tmp_path, image_archive):
    metadata = candidate(tmp_path, image_archive)
    key, values, _, decision = read_release(tmp_path)
    assert values['image']['id'] == metadata['image_id']
    assert values['release']['sourceCommit'] == metadata['source_commit']
    assert decision['status'] == 'PASS_AUTOMATED'
    assert key == '0.1.0-bbbbbbbbbbbb-' + metadata['image_id'][7:19]
    assert metadata['image_id'] != metadata['docker_image_id']


@pytest.mark.parametrize('name', ['turanyom-image.tar.gz', 'vulnerabilities.json', 'sbom.cdx.json'])
def test_changed_artifact_or_report_rejected(tmp_path, image_archive, name):
    candidate(tmp_path, image_archive)
    with (tmp_path / name).open('ab') as stream:
        stream.write(b'changed')
    with pytest.raises(ValueError):
        read_release(tmp_path)


def test_report_path_cannot_escape_bundle(tmp_path, image_archive):
    metadata = candidate(tmp_path, image_archive)
    metadata['report_sha256']['../elsewhere'] = '0' * 64
    (tmp_path / 'metadata.json').write_text(json.dumps(metadata))
    with pytest.raises(ValueError, match='fajlnev'):
        read_release(tmp_path)


@pytest.mark.parametrize('kind', ['vulnerability', 'secret'])
def test_current_scan_is_checked_even_if_old_decision_says_pass(tmp_path, image_archive, kind):
    metadata = candidate(tmp_path, image_archive)
    (tmp_path / 'decision.json').write_text(json.dumps({'status': 'PASS_AUTOMATED'}))
    name = 'vulnerabilities.json' if kind == 'vulnerability' else 'secrets-summary.json'
    report = json.loads((tmp_path / name).read_text())
    if kind == 'vulnerability':
        report['Results'][1]['Vulnerabilities'] = [
            {'VulnerabilityID': 'CVE-DEMO', 'PkgName': 'Flask', 'InstalledVersion': '1.0', 'Severity': 'HIGH'}]
    else:
        report.update(status='BLOCKED', count=1)
    (tmp_path / name).write_text(json.dumps(report))
    metadata['report_sha256'][name] = hashlib.sha256((tmp_path / name).read_bytes()).hexdigest()
    (tmp_path / 'metadata.json').write_text(json.dumps(metadata))
    with pytest.raises(ValueError):
        read_release(tmp_path)


@pytest.mark.parametrize('field,value', [('image_id', 'sha256:' + 'd' * 64),
                                         ('platform', 'linux/arm64'), ('source_commit', 'e' * 40)])
def test_archive_must_independently_match_release_metadata(tmp_path, image_archive, field, value):
    metadata = candidate(tmp_path, image_archive)
    metadata[field] = value
    if field == 'source_commit':
        metadata['image_ref'] = 'turanyom:v0.1.0-' + value
    (tmp_path / 'metadata.json').write_text(json.dumps(metadata))
    with pytest.raises(ValueError):
        read_release(tmp_path)


def test_existing_database_digest_is_preserved_during_app_release():
    current = {'environment': 'staging', 'database': {'image': 'postgres@sha256:old', 'storage': '1Gi'},
               'image': {'reference': 'old-app'}}
    release = {'database': {'image': 'postgres@sha256:new'}, 'image': {'reference': 'new-app'}}
    selected = select_values(current, release)
    assert selected['database'] == current['database']
    assert selected['image']['reference'] == 'new-app'
    assert current['image']['reference'] == 'old-app'


def test_pod_manifest_digest_can_map_to_verified_config_id():
    runtime_identity('docker-pullable://turanyom@sha256:manifest',
                     {'id': 'sha256:config', 'repoDigests': ['turanyom@sha256:manifest']}, 'sha256:config')


@pytest.mark.parametrize('runtime,pod', [('sha256:wrong', 'sha256:config'), ('sha256:config', 'sha256:wrong')])
def test_runtime_or_pod_identity_mismatch_is_rejected(runtime, pod):
    with pytest.raises(ValueError):
        runtime_identity(pod, {'id': runtime, 'repoDigests': []}, 'sha256:config')

import json
import shutil
from pathlib import Path

import pytest

from scripts.image_identity import archive_identity, docker_identity


@pytest.mark.parametrize('layout', ['docker', 'containerd'])
@pytest.mark.parametrize('extension', ['.tar', '.tar.gz'])
def test_config_digest_is_stable_across_stores_and_compression(tmp_path, image_archive, layout, extension):
    path = tmp_path / ('image' + extension)
    expected = image_archive(path, layout=layout)
    actual = archive_identity(path, expected['image_ref'])
    assert actual['image_id'] == expected['image_id']
    assert actual['platform'] == 'linux/amd64'
    if layout == 'containerd':
        assert actual['image_id'] != expected['docker_image_id']


def test_different_tag_is_rejected(tmp_path, image_archive):
    path = tmp_path / 'image.tar'
    image_archive(path)
    with pytest.raises(ValueError, match='tag'):
        archive_identity(path, 'turanyom:wrong')


def test_fully_qualified_docker_hub_tag_is_recognized(tmp_path, image_archive):
    path = tmp_path / 'image.tar'
    expected = image_archive(path, reference='docker.io/library/turanyom:example')
    assert archive_identity(path, 'turanyom:example')['image_id'] == expected['image_id']


@pytest.mark.parametrize('change', ['config', 'missing-layer', 'multiple-images', 'invalid-manifest'])
def test_modified_or_ambiguous_archive_is_rejected(tmp_path, image_archive, change):
    def mutate(files, entry):
        if change == 'config':
            files[entry['Config']] += b' '
        elif change == 'missing-layer':
            del files[entry['Layers'][0]]
        elif change == 'multiple-images':
            files['manifest.json'] = json.dumps([entry, entry]).encode()
        else:
            files['manifest.json'] = b'not JSON'
    path = tmp_path / 'image.tar'
    expected = image_archive(path, mutate=mutate)
    with pytest.raises(ValueError):
        archive_identity(path, expected['image_ref'])


def test_local_image_check_uses_exported_content_and_removes_temporary_file(tmp_path, image_archive):
    path = tmp_path / 'image.tar'
    expected = image_archive(path, layout='containerd')
    exported = []

    def fake_docker_save(argv):
        assert argv[:4] == ['docker', 'image', 'save', '--output']
        assert argv[-1] == expected['image_ref']
        exported.append(Path(argv[4]))
        shutil.copyfile(path, exported[-1])

    actual = docker_identity(expected['image_ref'], fake_docker_save)
    assert actual['image_id'] == expected['image_id']
    assert not exported[0].exists()

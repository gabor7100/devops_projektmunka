"""Szintetikus docker-save archivumok; nem helyettesitik a valos Docker-probat."""
import hashlib
import io
import json
import tarfile

import pytest


@pytest.fixture
def image_archive():
    def create(path, reference='turanyom:v0.1.0-' + 'b' * 40, layout='docker', mutate=None):
        layer = b'synthetic layer content for identity tests only'
        layer_hash = hashlib.sha256(layer).hexdigest()
        config = {'os': 'linux', 'architecture': 'amd64',
                  'config': {'Labels': {'org.opencontainers.image.revision': 'b' * 40,
                                        'org.opencontainers.image.version': '0.1.0'}},
                  'rootfs': {'type': 'layers', 'diff_ids': ['sha256:' + layer_hash]}}
        raw_config = json.dumps(config, indent=3).encode() + b'\n'
        config_hash = hashlib.sha256(raw_config).hexdigest()
        config_id = 'sha256:' + config_hash
        config_path = config_hash + '.json' if layout == 'docker' else 'blobs/sha256/' + config_hash
        layer_path = 'layer/layer.tar' if layout == 'docker' else 'blobs/sha256/' + layer_hash
        entry = {'Config': config_path, 'RepoTags': [reference], 'Layers': [layer_path]}
        files = {config_path: raw_config, layer_path: layer, 'manifest.json': json.dumps([entry]).encode()}
        docker_id = config_id
        if layout == 'containerd':
            manifest = {'schemaVersion': 2, 'mediaType': 'application/vnd.oci.image.manifest.v1+json',
                        'config': {'mediaType': 'application/vnd.oci.image.config.v1+json',
                                   'digest': config_id, 'size': len(raw_config)},
                        'layers': [{'mediaType': 'application/vnd.oci.image.layer.v1.tar',
                                    'digest': 'sha256:' + layer_hash, 'size': len(layer)}]}
            raw_manifest = json.dumps(manifest).encode()
            manifest_hash = hashlib.sha256(raw_manifest).hexdigest()
            files['blobs/sha256/' + manifest_hash] = raw_manifest
            image_index = {'schemaVersion': 2, 'mediaType': 'application/vnd.oci.image.index.v1+json',
                           'manifests': [{'mediaType': manifest['mediaType'], 'digest': 'sha256:' + manifest_hash,
                                          'size': len(raw_manifest),
                                          'platform': {'os': 'linux', 'architecture': 'amd64'}}]}
            raw_index = json.dumps(image_index).encode()
            index_hash = hashlib.sha256(raw_index).hexdigest()
            files['blobs/sha256/' + index_hash] = raw_index
            files['index.json'] = json.dumps({'schemaVersion': 2, 'manifests': [
                {'mediaType': image_index['mediaType'], 'digest': 'sha256:' + index_hash,
                 'size': len(raw_index), 'annotations': {'org.opencontainers.image.ref.name': reference}}]}).encode()
            files['oci-layout'] = b'{"imageLayoutVersion":"1.0.0"}'
            docker_id = 'sha256:' + index_hash
        if mutate:
            mutate(files, entry)
        with tarfile.open(path, 'w:gz' if path.name.endswith('.gz') else 'w') as archive:
            for name, content in files.items():
                item = tarfile.TarInfo(name)
                item.size = len(content)
                archive.addfile(item, io.BytesIO(content))
        return {'image_id': config_id, 'docker_image_id': docker_id, 'platform': 'linux/amd64',
                'image_ref': reference, 'config_path': config_path}
    return create

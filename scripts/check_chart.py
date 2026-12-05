"""Valodi Helm render + szerkezeti ellenorzes; nem helyettesit futo Kubernetes probat."""
import json
import subprocess
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def main():
    helm = ROOT / '.local/bin/helm'
    chart = ROOT / 'deploy/chart'
    output = ROOT / '.local/chart-check'
    output.mkdir(parents=True, exist_ok=True)
    fixture = output / 'fixture.json'
    values = {'image': {'reference': 'turanyom:v0.0.0-' + '0' * 40,
                        'id': 'sha256:' + '0' * 64, 'version': '0.0.0'},
              'release': {'sourceCommit': '0' * 40},
              'database': {'image': 'postgres@sha256:' + '0' * 64}}
    fixture.write_text(json.dumps(values))
    for environment, replicas, nodeport in [('staging', 1, 30086), ('production-like', 2, 30087)]:
        env = ROOT / 'deploy/environments' / (environment + '.json')
        namespace = 'turanyom-' + environment
        flags = ['-n', namespace, '-f', str(env), '-f', str(fixture)]
        subprocess.run([str(helm), 'lint', '--strict', str(chart), *flags], check=True)
        rendered = subprocess.run([str(helm), 'template', 'turanyom', str(chart), *flags],
                                  text=True, capture_output=True, check=True).stdout
        (output / (environment + '.yaml')).write_text(rendered)
        objects = [item for item in yaml.safe_load_all(rendered) if item]
        assert len(objects) == 6
        assert all(item['metadata']['namespace'] == namespace for item in objects)
        by_name = {(item['kind'], item['metadata']['name']): item for item in objects}
        for role, count in [('web', replicas), ('worker', 1)]:
            dep = by_name['Deployment', 'turanyom-' + role]
            assert dep['spec']['replicas'] == count
            pod = dep['spec']['template']['spec']
            container = pod['containers'][0]
            assert container['image'] == values['image']['reference']
            assert container['imagePullPolicy'] == 'Never'
            assert container['securityContext']['readOnlyRootFilesystem'] is True
            assert container['securityContext']['capabilities']['drop'] == ['ALL']
            assert pod['securityContext']['runAsNonRoot'] is True
            assert pod['automountServiceAccountToken'] is False
            assert container['env'][0]['valueFrom']['secretKeyRef']['name'] == 'turanyom-db-auth'
            assert pod['initContainers'][0]['image'] == container['image']
            if role == 'web':
                assert container['readinessProbe']['httpGet']['path'] == '/readyz'
                assert container['livenessProbe']['httpGet']['path'] == '/healthz'
        service = by_name['Service', 'turanyom-web']['spec']
        assert service['ports'][0] == {'name': 'http', 'port': 8080, 'targetPort': 'http', 'nodePort': nodeport}
        assert service['selector'] == by_name['Deployment', 'turanyom-web']['spec']['selector']['matchLabels']
        worker_metrics = by_name['Service', 'turanyom-worker-metrics']['spec']
        assert worker_metrics['type'] == 'ClusterIP'
        assert worker_metrics['ports'] == [
            {'name': 'metrics', 'port': 9091, 'targetPort': 9091, 'protocol': 'TCP'}
        ]
        assert worker_metrics['selector'] == by_name[
            'Deployment', 'turanyom-worker'
        ]['spec']['selector']['matchLabels']
        db = by_name['StatefulSet', 'turanyom-db']['spec']
        assert db['volumeClaimTemplates'][0]['spec']['accessModes'] == ['ReadWriteOnce']
        assert db['template']['spec']['containers'][0]['image'] == values['database']['image']
        assert 'kind: Secret' not in rendered
        print('PASS Helm render:', environment, '- kornyezet, artifact, Service, probe, PVC, secretRef')
    result = subprocess.run([str(helm), 'template', 'turanyom', str(chart)], capture_output=True, text=True)
    assert result.returncode != 0, 'Hianyzo release nem lehet ervenyes telepites'
    print('PASS negative control: release nelkul a render megbukik')
    (output / 'summary.json').write_text(json.dumps({'status': 'PASS', 'kind': 'static Helm render with synthetic image IDs',
                                                   'live_deployment_tested': False}, indent=2) + '\n')


if __name__ == '__main__':
    main()

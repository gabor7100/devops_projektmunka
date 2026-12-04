"""Helyi kind + Helm labor. Nincs build, globalis kubeconfig-valtas vagy cloud kapcsolat."""
import argparse
import hashlib
import json
import os
import re
import secrets
import shlex
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.release_checks import evaluate, load, save
from scripts.image_identity import docker_identity, verify_archive

CLUSTER = 'turanyom-devops'
LOCAL = ROOT / '.local/k8s'
ENVIRONMENTS = ('staging', 'production-like')
EVIDENCE = None


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def run(argv, capture=False, input_text=None, check=True):
    argv = [str(x) for x in argv]
    print('+', shlex.join(argv), flush=True)
    result = subprocess.run(argv, cwd=ROOT, input=input_text, text=True, capture_output=True,
                            env={**os.environ, 'KIND_EXPERIMENTAL_PROVIDER': 'docker'})
    if EVIDENCE:
        with (EVIDENCE / 'commands.txt').open('a', encoding='utf-8') as out:
            out.write('+ ' + shlex.join(argv) + '\n' + result.stdout + result.stderr)
            out.write(f'Exit: {result.returncode}\n')
    if not capture:
        print(result.stdout, end='')
    print(result.stderr, end='', file=sys.stderr)
    if check and result.returncode:
        raise RuntimeError(f'Command failed ({result.returncode}): {shlex.join(argv)}')
    return result


def tool(name):
    path = ROOT / '.local/bin' / name
    require(path.is_file(), 'Eloszor: python3 scripts/install_tools.py')
    return path


def kubectl(*args, **kwargs):
    return run([tool('kubectl'), '--kubeconfig', LOCAL / 'kubeconfig',
                '--context', 'kind-' + CLUSTER, *args], **kwargs)


def helm(*args, **kwargs):
    return run([tool('helm'), '--kubeconfig', LOCAL / 'kubeconfig',
                '--kube-context', 'kind-' + CLUSTER, *args], **kwargs)


def ns(environment):
    return 'turanyom-' + environment


def obj(environment, kind, name=None):
    args = ['-n', ns(environment), 'get', kind]
    if name:
        args.append(name)
    return json.loads(kubectl(*args, '-o', 'json', capture=True).stdout)


def daemon():
    return run(['docker', 'info', '--format', '{{.ID}}'], capture=True).stdout.strip()


def ownership():
    owner = load(LOCAL / 'owner.json')
    require(owner['root'] == str(ROOT) and owner['daemon'] == daemon(),
            'Mas munkakonyvtarhoz vagy Docker daemonhoz tartozo klaszter.')
    node_id = run(['docker', 'inspect', CLUSTER + '-control-plane', '--format', '{{.Id}}'], capture=True).stdout.strip()
    require(owner.get('node_id') == node_id, 'A kind node azonossaga megvaltozott.')


def bootstrap():
    LOCAL.mkdir(parents=True, exist_ok=True)
    current = {'root': str(ROOT), 'daemon': daemon()}
    names = run([tool('kind'), 'get', 'clusters'], capture=True).stdout.split()
    owner_file = LOCAL / 'owner.json'
    if owner_file.exists():
        owner = load(owner_file)
        require(all(owner.get(k) == v for k, v in current.items()), 'Masik munkapeldany/daemon tulajdona.')
        if CLUSTER in names and owner.get('node_id'):
            ownership()
    else:
        require(CLUSTER not in names, 'Mar van ilyen klaszter; nincs ehhez a munkapeldanyhoz tartozo tulajdonosi adat.')
        save(owner_file, current)
    if CLUSTER not in names:
        run([tool('kind'), 'create', 'cluster', '--name', CLUSTER, '--config', ROOT / 'deploy/kind.yaml',
             '--image', load(ROOT / 'deploy/tools.json')['node_image'], '--kubeconfig', LOCAL / 'kubeconfig', '--wait', '180s'])
    else:
        run([tool('kind'), 'export', 'kubeconfig', '--name', CLUSTER, '--kubeconfig', LOCAL / 'kubeconfig'])
    current['node_id'] = run(['docker', 'inspect', CLUSTER + '-control-plane', '--format', '{{.Id}}'], capture=True).stdout.strip()
    save(owner_file, current)
    versions = {
        'docker': run(['docker', 'version', '--format', '{{.Server.Version}}'], capture=True).stdout.strip(),
        'kind': run([tool('kind'), 'version'], capture=True).stdout.strip(),
        'helm': run([tool('helm'), 'version', '--short'], capture=True).stdout.strip(),
        'kubernetes': json.loads(kubectl('version', '-o', 'json', capture=True).stdout),
        'tools': load(ROOT / 'deploy/tools.json'),
        'verified_downloads': load(ROOT / '.local/bin/installed.json'),
    }
    save(EVIDENCE / 'versions.json', versions)
    print('READY', CLUSTER)


def read_release(directory):
    directory = Path(directory)
    metadata = load(directory / 'metadata.json')
    version, commit = metadata['version'], metadata['source_commit']
    require(re.fullmatch(r'\d+\.\d+\.\d+', version) and len(version) <= 32, 'Hibas release verzio.')
    require(re.fullmatch(r'[0-9a-f]{40}', commit), 'Hibas forrascommit.')
    require(re.fullmatch(r'sha256:[0-9a-f]{64}', metadata['image_id']), 'Hibas image ID.')
    require(metadata['image_ref'] == f'turanyom:v{version}-{commit}', 'Varatlan image referencia.')
    require(metadata['archive'] == 'turanyom-image.tar.gz', 'Varatlan archivumnev.')
    archive = directory / metadata['archive']
    verify_archive(archive, metadata)
    hashes = metadata['report_sha256']
    require({'vulnerabilities.json', 'sbom.cdx.json', 'secrets-summary.json', 'policy.json'} <= hashes.keys(),
            'Hianyos release metaadat.')
    for name, expected in hashes.items():
        require(Path(name).name == name and name not in ('.', '..'), 'Hibas report fajlnev.')
        require(sha(directory / name) == expected, 'Megvaltozott report: ' + name)
    secrets_result = load(directory / 'secrets-summary.json')
    require(secrets_result['status'] == 'PASS' and secrets_result['count'] == 0, 'Blokkolo titoklelet.')
    decision = evaluate(load(directory / 'vulnerabilities.json'), load(directory / 'sbom.cdx.json'),
                        metadata['image_id'], load(ROOT / 'policy/release.json'))
    require(decision['status'] == 'PASS_AUTOMATED', 'A jelolt nem teljesiti a jelenlegi kiadasi szabalyt.')
    require(re.fullmatch(r'(?:docker.io/library/)?postgres@sha256:[0-9a-f]{64}', metadata['postgres_test_image']),
            'Digesttel rogzitett PostgreSQL image szukseges.')
    key = f"{version}-{commit[:12]}-{metadata['image_id'][7:19]}"
    values = {'releaseKey': key,
              'image': {'reference': metadata['image_ref'], 'id': metadata['image_id'], 'version': version},
              'release': {'sourceCommit': commit, 'workflow': metadata['workflow_run'],
                          'archiveSha256': metadata['archive_sha256']},
              'database': {'image': metadata['postgres_test_image']}}
    return key, values, metadata, decision


def import_release(directory):
    key, values, metadata, decision = read_release(directory)
    arch = run(['docker', 'info', '--format', '{{.Architecture}}'], capture=True).stdout.strip()
    arch = {'x86_64': 'amd64', 'aarch64': 'arm64'}.get(arch, arch)
    require(metadata['platform'] == 'linux/' + arch, 'Az artifact platformja nem egyezik a Docker hosttal.')
    image = values['image']
    existing = run(['docker', 'image', 'ls', '--quiet', '--no-trunc', image['reference']], capture=True).stdout.strip()
    if existing:
        require(docker_identity(image['reference'], run)['image_id'] == image['id'],
                'Ugyanaz a tag mar mas image-et jelol. Kerj uj verzioszamot a Release candidate futasban.')
    run(['docker', 'load', '-i', Path(directory).resolve() / metadata['archive']])
    actual = docker_identity(image['reference'], run)
    require(actual['image_id'] == image['id'], 'A betoltott image nem egyezik a vizsgalt image-dzsel.')
    dest = ROOT / 'evidence/releases' / key
    dest.mkdir(parents=True, exist_ok=True)
    for name in set(metadata['report_sha256']) | {'metadata.json'}:
        shutil.copyfile(Path(directory) / name, dest / name)
    save(dest / 'import-decision.json', decision)
    save(EVIDENCE / 'loaded-image-identity.json', actual)
    save(ROOT / 'deploy/releases' / (key + '.json'), values)
    LOCAL.mkdir(parents=True, exist_ok=True)
    (LOCAL / 'last-release').write_text(key)
    print('IMPORTED', key)


def select_values(current, release):
    # Az alkalmazas kiadasa nem frissiti vagy downgradeli automatikusan a tartos adatbazis binaryjat.
    selected = {**current, **release}
    if current.get('database', {}).get('image'):
        selected['database'] = current['database']
    return selected


def ensure_namespace_and_secret(environment):
    namespace = ns(environment)
    manifest = {'apiVersion': 'v1', 'kind': 'Namespace', 'metadata': {'name': namespace}}
    kubectl('apply', '-f', '-', input_text=json.dumps(manifest))
    found = kubectl('-n', namespace, 'get', 'secret', 'turanyom-db-auth', '--ignore-not-found', '-o', 'name', capture=True)
    if found.stdout.strip():
        return
    require(not obj(environment, 'pvc')['items'], 'Hianyzik a DB Secret, de van tartos adat. Allj meg, es allitsd vissza a Secretet.')
    password = secrets.token_hex(24)
    # Az stdin tartalma nem kerul a naploba vagy Helm values-ba.
    manifest = {'apiVersion': 'v1', 'kind': 'Secret', 'metadata': {'name': 'turanyom-db-auth', 'namespace': namespace},
                'type': 'Opaque', 'stringData': {'POSTGRES_PASSWORD': password,
                'DATABASE_URL': f'postgresql://turanyom:{password}@turanyom-db:5432/turanyom'}}
    kubectl('create', '-f', '-', input_text=json.dumps(manifest))


def http(environment, path, expected_status=200):
    code = """import json,sys,urllib.request,urllib.error
try:
    response=urllib.request.urlopen('http://turanyom-web:8080'+sys.argv[1],timeout=5)
    print(json.dumps({'status':response.status,'body':json.load(response)}))
except urllib.error.HTTPError as error:
    print(json.dumps({'status':error.code}))
"""
    result = json.loads(kubectl('-n', ns(environment), 'exec', 'deployment/turanyom-worker', '--',
                              'python', '-c', code, path, capture=True).stdout)
    require(result['status'] == expected_status, 'Varatlan Service HTTP-valasz: ' + str(result))
    return result.get('body')


def runtime_identity(pod_id, inspected, expected):
    pod_id = pod_id.removeprefix('containerd://').removeprefix('docker-pullable://')
    require(inspected['id'] == expected, 'A node-on tarolt image elter az artifacttol.')
    require(pod_id in {inspected['id'], *inspected.get('repoDigests', [])}, 'A futo Pod mas image-et hasznal.')


def verify(environment):
    ownership()
    values = load(ROOT / 'deploy/environments' / (environment + '.json'))
    require('image' in values, 'Eloszor telepits ebbe a kornyezetbe.')
    out = EVIDENCE / environment
    out.mkdir(exist_ok=True)
    save(out / 'effective-values.json', values)
    for role in ('web', 'worker'):
        kubectl('-n', ns(environment), 'rollout', 'status', 'deployment/turanyom-' + role, '--timeout=180s')
    inspected = json.loads(run(['docker', 'exec', CLUSTER + '-control-plane', 'crictl', 'inspecti',
                                values['image']['reference']], capture=True).stdout)['status']
    pods = obj(environment, 'pods')
    for role, count in (('web', values['webReplicas']), ('worker', values['workerReplicas'])):
        deployment = obj(environment, 'deployment', 'turanyom-' + role)
        save(out / (role + '-deployment.json'), deployment)
        require(deployment['spec']['replicas'] == count, 'Eltero replika kivant allapot.')
        require(deployment['spec']['template']['spec']['containers'][0]['image'] == values['image']['reference'], 'Eltero Deployment image.')
        require(deployment['spec']['template']['metadata']['annotations']['turanyom/source-commit'] == values['release']['sourceCommit'], 'Eltero Deployment forrascommit.')
        active = [p for p in pods['items'] if p['metadata'].get('labels', {}).get('app.kubernetes.io/component') == role
                  and not p['metadata'].get('deletionTimestamp')]
        require(len(active) == count, 'Eltero aktiv Pod-szam.')
        for pod in active:
            require(any(c['type'] == 'Ready' and c['status'] == 'True' for c in pod['status'].get('conditions', [])), 'Nem Ready Pod.')
            runtime_identity(pod['status']['containerStatuses'][0]['imageID'], inspected, values['image']['id'])
    save(out / 'pods.json', pods)
    save(out / 'runtime-image.json', inspected)
    services = obj(environment, 'services')
    save(out / 'services.json', services)
    web_service = next(item for item in services['items'] if item['metadata']['name'] == 'turanyom-web')
    port = web_service['spec']['ports'][0]
    require(port['nodePort'] == values['nodePort'] and port['port'] == 8080 and port['targetPort'] == 'http', 'Eltero Service port.')
    database = obj(environment, 'statefulset', 'turanyom-db')
    save(out / 'database-statefulset.json', database)
    require(database['spec']['template']['spec']['containers'][0]['image'] == values['database']['image'], 'Eltero adatbazis image.')
    save(out / 'endpointslices.json', obj(environment, 'endpointslices'))
    pvc = obj(environment, 'pvc', 'data-turanyom-db-0')
    save(out / 'pvc.json', pvc)
    require(pvc['status']['phase'] == 'Bound', 'Nincs Bound adatbazis PVC.')
    health = http(environment, '/healthz')
    require(health['version'] == values['image']['version'], 'Eltero futo alkalmazasverzio.')
    smoke = kubectl('-n', ns(environment), 'exec', 'deployment/turanyom-worker', '--',
                    'python', 'scripts/smoke.py', '--base', 'http://turanyom-web:8080', capture=True).stdout
    (out / 'smoke.txt').write_text(smoke, encoding='utf-8')
    print(smoke, end='')
    canary_file = LOCAL / ('canary-' + environment + '.json')
    had_canary = canary_file.exists()
    if had_canary:
        canary = load(canary_file)
        require(canary['pvc_uid'] == pvc['metadata']['uid'] and canary['volume'] == pvc['spec']['volumeName'], 'A tartos tarolo azonossaga megvaltozott.')
        old = http(environment, '/api/tracks/' + canary['track']['id'])
        require(all(old[k] == canary['track'][k] for k in ('id', 'sha256', 'result', 'status')), 'A korabbi GPX eredmenye megvaltozott vagy elveszett.')
    else:
        checks = [json.loads(line) for line in smoke.splitlines() if line.startswith('{')]
        track_id = next(x['job_id'] for x in checks if x['check'] == 'tura.gpx')
        canary = {'pvc_uid': pvc['metadata']['uid'], 'volume': pvc['spec']['volumeName'],
                  'track': http(environment, '/api/tracks/' + track_id)}
        save(canary_file, canary)
    save(out / 'persistent-record.json', canary)
    summary = {'status': 'PASS', 'environment': environment, 'releaseKey': values['releaseKey'],
               'image_id': values['image']['id'], 'source_commit': values['release']['sourceCommit'], 'health': health,
               'pvc_uid': pvc['metadata']['uid'], 'volume': pvc['spec']['volumeName'],
               'persistent_record_check': 'preserved' if had_canary else 'initialized'}
    save(out / 'verification.json', summary)
    print('PASS', environment, ': image azonossag, Service, GPX, tartos adat')
    return summary


def deploy(environment, release_key):
    ownership()
    release_key = release_key or (LOCAL / 'last-release').read_text().strip()
    require(re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+-[0-9a-f]{12}-[0-9a-f]{12}', release_key), 'Hibas release-kulcs.')
    release = load(ROOT / 'deploy/releases' / (release_key + '.json'))
    if environment == 'production-like':
        staging = verify('staging')
        require(staging['releaseKey'] == release_key and staging['image_id'] == release['image']['id'],
                'Eloszor ezt az artifactot ellenorizd staging-ben.')
    current_file = ROOT / 'deploy/environments' / (environment + '.json')
    values = select_values(load(current_file), release)
    actual = docker_identity(values['image']['reference'], run)
    require(actual['image_id'] == values['image']['id'], 'Hianyzo vagy eltero Docker image; importald a release-archivumot.')
    save(EVIDENCE / 'local-image-identity.json', actual)
    run([tool('kind'), 'load', 'docker-image', '--name', CLUSTER, values['image']['reference']])
    ensure_namespace_and_secret(environment)
    save(current_file, values)
    rendered = run([tool('helm'), 'template', 'turanyom', ROOT / 'deploy/chart', '-n', ns(environment), '-f', current_file], capture=True).stdout
    (EVIDENCE / 'rendered.yaml').write_text(rendered, encoding='utf-8')
    helm('upgrade', '--install', 'turanyom', ROOT / 'deploy/chart', '-n', ns(environment), '-f', current_file,
         '--wait', '--timeout', '240s', '--history-max', '10')
    (EVIDENCE / 'helm-history.json').write_text(helm('history', 'turanyom', '-n', ns(environment), '-o', 'json', capture=True).stdout)
    verify(environment)


def compare():
    staging, production = verify('staging'), verify('production-like')
    require(staging['image_id'] == production['image_id'], 'A ket kornyezet artifactja elter.')
    require(staging['volume'] != production['volume'] and staging['pvc_uid'] != production['pvc_uid'], 'A ket kornyezet taroloja nem kulonul el.')
    for source, destination in (('staging', 'production-like'), ('production-like', 'staging')):
        canary = load(LOCAL / ('canary-' + source + '.json'))
        http(destination, '/api/tracks/' + canary['track']['id'], expected_status=404)
    save(EVIDENCE / 'promotion.json', {'status': 'PASS', 'same_image_id': staging['image_id'],
                                      'separate_volumes': True, 'cross_environment_lookup': 404})
    print('PASS promotion: azonos image, kulon adatbazisok; masik kornyezet GPX-e 404')


def main(argv=None):
    global EVIDENCE
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('bootstrap')
    sub.add_parser('import').add_argument('directory')
    p = sub.add_parser('deploy')
    p.add_argument('environment', choices=ENVIRONMENTS)
    p.add_argument('release_key', nargs='?')
    sub.add_parser('verify').add_argument('environment', choices=ENVIRONMENTS)
    sub.add_parser('compare')
    sub.add_parser('status')
    sub.add_parser('cleanup').add_argument('--confirm', required=True, choices=[CLUSTER])
    args = parser.parse_args(argv)
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    EVIDENCE = ROOT / 'evidence/k8s' / (stamp + '-' + args.command)
    EVIDENCE.mkdir(parents=True)
    source = run(['git', 'rev-parse', 'HEAD'], capture=True, check=False).stdout.strip()
    diff = run(['git', 'diff', '--', 'deploy', 'scripts/k8s.py', 'scripts/install_tools.py'], capture=True, check=False).stdout
    (EVIDENCE / 'source-diff.patch').write_text(diff, encoding='utf-8')
    snapshot = {}
    for directory in (ROOT / 'deploy', ROOT / 'scripts'):
        for path in directory.rglob('*'):
            if path.is_file() and '__pycache__' not in path.parts:
                snapshot[str(path.relative_to(ROOT))] = sha(path)
    save(EVIDENCE / 'source-hashes.json', snapshot)
    exit_code, error = 0, None
    try:
        if args.command == 'bootstrap':
            bootstrap()
        elif args.command == 'import':
            import_release(args.directory)
        elif args.command == 'deploy':
            deploy(args.environment, args.release_key)
        elif args.command == 'verify':
            verify(args.environment)
        elif args.command == 'compare':
            compare()
        elif args.command == 'status':
            ownership()
            for environment in ENVIRONMENTS:
                kubectl('-n', ns(environment), 'get', 'deployment,statefulset,pods,service,pvc')
                kubectl('-n', ns(environment), 'get', 'events', '--sort-by=.metadata.creationTimestamp')
        elif args.command == 'cleanup':
            ownership()
            run([tool('kind'), 'delete', 'cluster', '--name', CLUSTER])
            shutil.rmtree(LOCAL)
    except Exception as exc:
        # CLI-hatar: a varatlan hiba is nemnulla kodot es visszakeresheto bizonyitekot kap.
        exit_code, error = 1, str(exc)
        print('FAIL:', error, file=sys.stderr)
    save(EVIDENCE / 'run.json', {'time_utc': stamp, 'command': vars(args), 'source_commit': source,
                               'exit_code': exit_code, 'error': error})
    print('Evidence:', EVIDENCE.relative_to(ROOT))
    return exit_code


if __name__ == '__main__':
    raise SystemExit(main())

"""Projektlokalis kind/kubectl/Helm, hivatalos HTTPS letoltes + SHA-256 ellenorzes."""
import argparse
import hashlib
import io
import json
import platform
import re
import tarfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def get(url):
    print('Download:', url, flush=True)
    with urllib.request.urlopen(url, timeout=60) as response:
        return response.read()


def install(name, version, arch, directory):
    if name == 'kind':
        url = f'https://github.com/kubernetes-sigs/kind/releases/download/{version}/kind-linux-{arch}'
        checksum_url = url + '.sha256sum'
    elif name == 'kubectl':
        url = f'https://dl.k8s.io/release/{version}/bin/linux/{arch}/kubectl'
        checksum_url = url + '.sha256'
    else:
        url = f'https://get.helm.sh/helm-{version}-linux-{arch}.tar.gz'
        checksum_url = url + '.sha256sum'
    expected = get(checksum_url).decode().split()[0]
    if not re.fullmatch(r'[0-9a-f]{64}', expected):
        raise ValueError('Hibas SHA-256 ellenorzoosszeg')
    data = get(url)
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError('A letoltes SHA-256 osszege elter: ' + name)
    if name == 'helm':
        with tarfile.open(fileobj=io.BytesIO(data), mode='r:gz') as archive:
            member = archive.getmember(f'linux-{arch}/helm')
            if not member.isfile():
                raise ValueError('Nem szabalyos Helm binary')
            data = archive.extractfile(member).read()
    target = directory / name
    temporary = directory / (name + '.partial')
    temporary.write_bytes(data)
    temporary.chmod(0o755)
    temporary.replace(target)
    return {'version': version, 'url': url, 'download_sha256': expected,
            'binary_sha256': hashlib.sha256(data).hexdigest()}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--only', choices=['kind', 'kubectl', 'helm'])
    args = parser.parse_args()
    if platform.system() != 'Linux':
        parser.error('WSL/Ubuntu terminalban futtasd.')
    arch = {'x86_64': 'amd64', 'aarch64': 'arm64'}.get(platform.machine())
    if not arch:
        parser.error('Tamogatott: Linux amd64 vagy arm64')
    versions = json.loads((ROOT / 'deploy/tools.json').read_text())
    directory = ROOT / '.local/bin'
    directory.mkdir(parents=True, exist_ok=True)
    receipt = directory / 'installed.json'
    installed = json.loads(receipt.read_text()) if receipt.exists() else {}
    for name in [args.only] if args.only else ['kind', 'kubectl', 'helm']:
        existing = installed.get(name, {})
        target = directory / name
        if (existing.get('version') == versions[name] and target.exists()
                and hashlib.sha256(target.read_bytes()).hexdigest() == existing.get('binary_sha256')):
            print('Already verified:', name, versions[name])
            continue
        installed[name] = install(name, versions[name], arch, directory)
        receipt.write_text(json.dumps(installed, indent=2) + '\n')
    print('PASS project-local tools')


if __name__ == '__main__':
    main()

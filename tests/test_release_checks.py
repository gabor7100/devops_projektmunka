import json
import hashlib

import pytest

from scripts.release_checks import evaluate, main, secret_summary

IMAGE = "sha256:" + "a" * 64
POLICY = {"blocked_severities": ["HIGH", "CRITICAL"],
          "required_python_packages": ["flask", "defusedxml"], "manual_review_required": True}


def sample():
    scan = {"SchemaVersion": 2, "ArtifactType": "container_image", "Metadata": {"ImageID": IMAGE},
            "Results": [{"Class": "os-pkgs", "Packages": [{"Name": "libc6"}]},
                        {"Class": "lang-pkgs", "Type": "python-pkg", "Target": "Python",
                         "Packages": [{"Name": "Flask"}, {"Name": "defusedxml"}], "Vulnerabilities": []}]}
    sbom = {"bomFormat": "CycloneDX", "components": [{"name": "Flask"}, {"name": "defusedxml"}]}
    return scan, sbom


def test_clean_scan_passes_but_still_requires_review():
    scan, sbom = sample()
    decision = evaluate(scan, sbom, IMAGE, POLICY)
    assert decision["status"] == "PASS_AUTOMATED"
    assert decision["manual_review_required"] is True


@pytest.mark.parametrize("severity,fixed", [("HIGH", "2.0"), ("HIGH", ""), ("CRITICAL", "")])
def test_high_or_critical_blocks_even_without_fixed_version(severity, fixed):
    scan, sbom = sample()
    scan["Results"][1]["Vulnerabilities"] = [{"VulnerabilityID": "CVE-DEMO", "PkgName": "Flask",
        "InstalledVersion": "1.0", "FixedVersion": fixed, "Severity": severity}]
    decision = evaluate(scan, sbom, IMAGE, POLICY)
    assert decision["status"] == "BLOCKED"
    assert decision["counts"][severity] == 1
    assert decision["blocking_findings"][0]["fixed"] == fixed


def test_medium_finding_is_preserved_in_counts():
    scan, sbom = sample()
    scan["Results"][1]["Vulnerabilities"] = [{"VulnerabilityID": "CVE-DEMO", "PkgName": "Flask",
        "InstalledVersion": "1.0", "Severity": "MEDIUM"}]
    decision = evaluate(scan, sbom, IMAGE, POLICY)
    assert decision["status"] == "PASS_AUTOMATED"
    assert decision["counts"] == {"MEDIUM": 1}


def test_different_image_is_rejected():
    scan, sbom = sample()
    with pytest.raises(ValueError, match="imageID"):
        evaluate(scan, sbom, "sha256:" + "b" * 64, POLICY)


@pytest.mark.parametrize("missing", ["results", "os", "python", "sbom"])
def test_missing_scan_coverage_is_not_a_pass(missing):
    scan, sbom = sample()
    if missing == "results":
        scan["Results"] = []
    elif missing == "os":
        scan["Results"][0]["Packages"] = []
    elif missing == "python":
        scan["Results"][1]["Packages"] = []
    else:
        sbom["components"] = []
    with pytest.raises(ValueError):
        evaluate(scan, sbom, IMAGE, POLICY)


def test_secret_value_is_not_copied_to_summary():
    raw = {"SchemaVersion": 2, "ArtifactName": "/src", "Results": [{"Target": "config.txt", "Secrets": [
        {"RuleID": "test-rule", "StartLine": 3, "Severity": "HIGH", "Match": "do-not-copy-this-value",
         "Code": {"Lines": [{"Content": "do-not-copy-this-value"}]}}]}]}
    decision = secret_summary(raw)
    assert decision["status"] == "BLOCKED"
    assert "do-not-copy-this-value" not in json.dumps(decision)


def test_no_secret_findings_is_valid():
    assert secret_summary({"SchemaVersion": 2, "ArtifactName": "/src"})["status"] == "PASS"


def test_malformed_secret_evidence_cannot_pass():
    with pytest.raises(ValueError):
        secret_summary({})


def test_missing_report_causes_nonzero_exit(tmp_path):
    assert main(["gate", str(tmp_path)]) == 2


@pytest.mark.parametrize('layout', ['docker', 'containerd'])
def test_gate_accepts_archive_config_identity_and_rejects_another_scan(tmp_path, image_archive, layout):
    archive = tmp_path / 'turanyom-image.tar.gz'
    identity = image_archive(archive, layout=layout)
    reports = tmp_path / 'reports'
    reports.mkdir()
    metadata = {**identity, 'archive': archive.name,
                'archive_sha256': hashlib.sha256(archive.read_bytes()).hexdigest(),
                'source_commit': 'b' * 40, 'version': '0.1.0'}
    (reports / 'metadata.json').write_text(json.dumps(metadata))
    scan, sbom = sample()
    scan['Metadata']['ImageID'] = identity['image_id']
    (reports / 'vulnerabilities.json').write_text(json.dumps(scan))
    (reports / 'sbom.cdx.json').write_text(json.dumps(sbom))
    policy_path = reports / 'policy.json'
    policy_path.write_text(json.dumps(POLICY))
    args = ['gate', str(reports), '--policy', str(policy_path)]
    assert main(args) == 0
    assert json.loads((reports / 'decision.json').read_text())['status'] == 'PASS_AUTOMATED'
    scan['Metadata']['ImageID'] = 'sha256:' + 'f' * 64
    (reports / 'vulnerabilities.json').write_text(json.dumps(scan))
    assert main(args) == 2

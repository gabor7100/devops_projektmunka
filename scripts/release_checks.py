"""Kis, standard konyvtaras ellenorzo: titoklelet-szures es kiadasi dontesi osszesito."""
import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.image_identity import verify_archive


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save(path, data):
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def normalize(name):
    return str(name).lower().replace("_", "-")


def secret_summary(report):
    if report.get("SchemaVersion") != 2 or not isinstance(report.get("ArtifactName"), str):
        raise ValueError("Hianyos vagy ismeretlen titokvizsgalati jelentés.")
    # Ures Results szabalyos, ha nem talalt titkot. A scanner exit statuszat a workflow ellenorzi.
    results = report.get("Results") or []
    if not isinstance(results, list):
        raise ValueError("Hibas Results a titokvizsgalatban.")
    findings = []
    for result in results:
        for finding in result.get("Secrets") or []:
            # Match, Code es minden nyers tartalom szandekosan kimarad a publikus osszesitobol.
            findings.append({"file": result.get("Target"), "rule": finding.get("RuleID"),
                             "line": finding.get("StartLine"), "severity": finding.get("Severity")})
    return {"status": "BLOCKED" if findings else "PASS", "count": len(findings), "findings": findings,
            "scope": "Current source files, pattern-based detection; not Git history."}


def evaluate(scan, sbom, image_id, policy):
    if scan.get("SchemaVersion") != 2 or scan.get("ArtifactType") != "container_image":
        raise ValueError("Nem tamogatott vagy hianyos image scan.")
    observed_id = scan.get("Metadata", {}).get("ImageID")
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", image_id) or observed_id != image_id:
        raise ValueError(f"A scan imageID-ja elter az archivum konfiguracio-digestjetol: "
                         f"vart={image_id}, mert={observed_id}.")
    results = scan.get("Results")
    if not isinstance(results, list) or not results:
        raise ValueError("Ures image scan: ez nem bizonyit serulekenyseg-mentesseget.")
    if not any(x.get("Class") == "os-pkgs" and x.get("Packages") for x in results):
        raise ValueError("Az operacios rendszer csomaglistaja hianyzik.")
    python_names = {normalize(p["Name"]) for r in results if r.get("Type") == "python-pkg"
                    for p in (r.get("Packages") or [])}
    required = {normalize(x) for x in policy["required_python_packages"]}
    if not required <= python_names:
        raise ValueError("Hianyzo Python-csomagok a scanben: " + ", ".join(sorted(required - python_names)))
    components = sbom.get("components") or []
    if sbom.get("bomFormat") != "CycloneDX" or not components:
        raise ValueError("Hianyzo vagy ures CycloneDX SBOM.")
    sbom_names = {normalize(x.get("name", "")) for x in components}
    if not required <= sbom_names:
        raise ValueError("A vart Python-csomagok nem szerepelnek az SBOM-ban.")
    findings = []
    for result in results:
        for item in result.get("Vulnerabilities") or []:
            findings.append({"target": result.get("Target"), "id": item["VulnerabilityID"],
                             "package": item["PkgName"], "installed": item["InstalledVersion"],
                             "fixed": item.get("FixedVersion", ""), "severity": item.get("Severity", "UNKNOWN"),
                             "advisory": item.get("PrimaryURL", "")})
    blocked = [x for x in findings if x["severity"] in policy["blocked_severities"]]
    return {"status": "BLOCKED" if blocked else "PASS_AUTOMATED",
            "manual_review_required": policy["manual_review_required"], "image_id": image_id,
            "counts": dict(sorted(Counter(x["severity"] for x in findings).items())),
            "blocked_count": len(blocked), "blocking_findings": blocked,
            "sbom_components": len(components), "python_packages": len(python_names),
            "limits": "Known vulnerabilities at scan time; does not establish that the image is risk-free."}


def markdown(decision):
    lines = ["# Kiadasi ellenorzes", "", f"Eredmeny: **{decision['status']}**", "",
             f"Image ID: `{decision['image_id']}`", "",
             f"SBOM-komponensek: {decision['sbom_components']}; blokkoló leletek: {decision['blocked_count']}.", "",
             "Sulyossag szerinti darabszam: " + json.dumps(decision["counts"], ensure_ascii=False), "",
             "A zold automatikus ellenorzes utan is szukseges a teljes jelentés szakmai ertekelese.", ""]
    if decision["blocking_findings"]:
        lines += ["| Lelet | Csomag | Telepitett | Javitott | Sulyossag |", "|---|---|---|---|---|"]
        for item in decision["blocking_findings"][:30]:
            fields = (item["id"], item["package"], item["installed"], item["fixed"] or "nincs megadva", item["severity"])
            lines.append("| " + " | ".join(str(x).replace("|", "/").replace("\n", " ") for x in fields) + " |")
        lines += ["", "A teljes lista a decision.json es vulnerabilities.json fajlban talalhato."]
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    secret = sub.add_parser("secrets")
    secret.add_argument("raw_report")
    secret.add_argument("output")
    gate = sub.add_parser("gate")
    gate.add_argument("reports")
    gate.add_argument("--policy", default="policy/release.json")
    args = parser.parse_args(argv)
    try:
        if args.command == "secrets":
            summary = secret_summary(load(args.raw_report))
            save(args.output, summary)
            print(f"Secret check: {summary['status']}; findings: {summary['count']}")
            return 1 if summary["count"] else 0
        reports = Path(args.reports)
        metadata = load(reports / "metadata.json")
        if metadata["archive"] != "turanyom-image.tar.gz":
            raise ValueError("Varatlan image-archivumnev.")
        identity = verify_archive(reports.parent / metadata["archive"], metadata)
        image_id = identity["image_id"]
        print(f"Verified archive config ID: {image_id}; Docker store ID: {metadata.get('docker_image_id')}")
        decision = evaluate(load(reports / "vulnerabilities.json"), load(reports / "sbom.cdx.json"),
                            image_id, load(args.policy))
        save(reports / "decision.json", decision)
        (reports / "decision.md").write_text(markdown(decision), encoding="utf-8")
        print(f"Release gate: {decision['status']}; blocking findings: {decision['blocked_count']}")
        return 1 if decision["blocked_count"] else 0
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"Release evidence check failed: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

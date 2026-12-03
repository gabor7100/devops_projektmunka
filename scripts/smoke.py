"""Valodi HTTP feltoltes -> worker -> eredmeny, csak Python standard konyvtarral."""
import argparse
import json
import time
import urllib.request
import uuid
from pathlib import Path


def request(base, path, body=None, headers=None):
    req = urllib.request.Request(base + path, data=body, headers=headers or {})
    with urllib.request.urlopen(req, timeout=5) as response:
        return json.load(response)


def upload(base, path):
    boundary = uuid.uuid4().hex
    body = (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{path.name}"\r\n'
            'Content-Type: application/gpx+xml\r\n\r\n').encode() + path.read_bytes() + f'\r\n--{boundary}--\r\n'.encode()
    return request(base, "/api/tracks", body, {"Content-Type": f"multipart/form-data; boundary={boundary}"})["id"]


def wait_for_result(base, track_id, timeout):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        track = request(base, f"/api/tracks/{track_id}")
        if track["status"] != "queued":
            return track
        time.sleep(.5)
    raise AssertionError(f"A feladat {timeout} masodpercen belul nem keszult el: {track_id}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:18086")
    parser.add_argument("--timeout", type=int, default=30)
    args = parser.parse_args()
    samples = Path(__file__).resolve().parents[1] / "samples"
    for filename, expected in (("tura.gpx", "done"), ("hibas.gpx", "failed")):
        track_id = upload(args.base, samples / filename)
        track = wait_for_result(args.base, track_id, args.timeout)
        assert track["status"] == expected, track
        if expected == "done":
            assert track["result"]["elevation_gain_m"] == 50, track
            assert track["result"]["elevation_loss_m"] == 50, track
            assert .5 < track["result"]["distance_km"] < 3, track
            assert request(args.base, f"/api/tracks/{track_id}/result")["id"] == track_id
        else:
            assert "koordináta" in track["error"], track
        print(json.dumps({"check": filename, "status": "PASS", "job_id": track_id,
                          "result": track.get("result"), "error": track.get("error")}, ensure_ascii=False))
    print("PASS HTTP feltoltes, hatterfeldolgozas, letoltes es hibas fajl kezelese")


if __name__ == "__main__":
    main()

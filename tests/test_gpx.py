from pathlib import Path

import pytest

from turanyom.gpx import InvalidGPX, MAX_BYTES, MAX_POINTS, summarize

SAMPLES = Path(__file__).resolve().parents[1] / "samples"


def document(body, version="1.1"):
    ns = "http://www.topografix.com/GPX/" + version.replace(".", "/")
    return f'<gpx xmlns="{ns}" version="{version}" creator="test">{body}</gpx>'.encode()


def track(points):
    return document(f"<trk><trkseg>{points}</trkseg></trk>")


def test_equator_degree_has_known_distance():
    result = summarize(track('<trkpt lat="0" lon="0"/><trkpt lat="0" lon="1"/>'))
    assert result["distance_km"] == pytest.approx(111.195, abs=.002)


def test_multiple_segments_are_not_bridged():
    data = document('<trk><trkseg><trkpt lat="0" lon="0"/><trkpt lat="0" lon="1"/></trkseg>'
                    '<trkseg><trkpt lat="0" lon="100"/><trkpt lat="0" lon="101"/></trkseg></trk>')
    result = summarize(data)
    assert result["distance_km"] == pytest.approx(222.390, abs=.002)
    assert result["segment_count"] == 2


def test_ascent_descent_and_points_from_sample():
    result = summarize((SAMPLES / "tura.gpx").read_bytes())
    assert result["point_count"] == 6
    assert result["elevation_gain_m"] == 50
    assert result["elevation_loss_m"] == 50
    assert result["min_elevation_m"] == 300
    assert result["max_elevation_m"] == 350


def test_missing_elevation_is_not_a_zero_measurement():
    result = summarize(track('<trkpt lat="0" lon="0"><ele>100</ele></trkpt><trkpt lat="0" lon="1"/>'))
    assert result["elevation_gain_m"] is None
    assert result["elevation_loss_m"] is None
    assert not result["elevation_complete"]
    assert result["elevation_points"] == 1
    assert result["distance_km"] > 0


@pytest.mark.parametrize("version", ["1.0", "1.1"])
def test_route_supported(version):
    result = summarize(document('<rte><name>Útvonal</name><rtept lat="0" lon="0"/>'
                                '<rtept lat="0" lon="1"/></rte>', version))
    assert result["source"] == "route"
    assert result["distance_km"] == pytest.approx(111.195, abs=.002)


def test_track_and_route_are_not_double_counted():
    result = summarize(document('<trk><trkseg><trkpt lat="0" lon="0"/><trkpt lat="0" lon="1"/></trkseg></trk>'
                                '<rte><rtept lat="0" lon="0"/><rtept lat="0" lon="10"/></rte>'))
    assert result["source"] == "track"
    assert result["point_count"] == 2
    assert result["distance_km"] == pytest.approx(111.195, abs=.002)


@pytest.mark.parametrize("bad", [b"", b"not xml", b"<gpx>", b"<gpx/>", document(""),
    track('<trkpt lat="0" lon="0"/>'),
    track('<trkpt lat="91" lon="0"/><trkpt lat="0" lon="0"/>'),
    track('<trkpt lat="0" lon="181"/><trkpt lat="0" lon="0"/>'),
    track('<trkpt lat="NaN" lon="0"/><trkpt lat="0" lon="0"/>'),
    track('<trkpt lat="0"/><trkpt lat="0" lon="0"/>'),
    track('<trkpt lat="0" lon="0"><ele>Infinity</ele></trkpt><trkpt lat="0" lon="1"/>'),
    track('<trkpt lat="0" lon="0"><ele>-1e308</ele></trkpt><trkpt lat="0" lon="1"><ele>1e308</ele></trkpt>'),
    b"x" * (MAX_BYTES + 1)])
def test_invalid_input_rejected(bad):
    with pytest.raises(InvalidGPX):
        summarize(bad)


def test_external_entity_and_dtd_rejected():
    data = b'<!DOCTYPE gpx [<!ENTITY x SYSTEM "file:///etc/passwd">]>' + document('<trk><name>&x;</name></trk>')
    with pytest.raises(InvalidGPX, match="DTD"):
        summarize(data)


def test_point_limit():
    data = track('<trkpt lat="0" lon="0"/>' * (MAX_POINTS + 1))
    assert len(data) < MAX_BYTES
    with pytest.raises(InvalidGPX, match="50 000"):
        summarize(data)

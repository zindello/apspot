"""Tests for the spots_ausparks lambda: AUSParks spots from OnTheAir's /ALL feed."""
import json

import requests
import spots_ausparks
from conftest import FakeResponse

FEED = [
    {"actClass": "AUSP", "actCallsign": "VK1JIM", "actSiteID": "AUS-6308", "actFreq": "7.0", "actMode": "AM"},
    {"actClass": "SOTA", "actCallsign": "VK2XX", "actSiteID": "VK2/CT-001", "actFreq": "7.090", "actMode": "SSB"},
    {"actClass": "AUSP", "actCallsign": "VK2MES", "actSiteID": "AUS-5495", "actFreq": "146.5", "actMode": "FM"},
]


def _body(event_qs):
    return json.loads(spots_ausparks.lambda_handler({"queryStringParameters": event_qs}, None)["body"])["response"]


def test_lists_only_ausparks(http):
    http(spots_ausparks, get=FakeResponse(200, json_body=FEED))
    assert _body({"numSpots": "3"}) == ["SPOT 1: VK1JIM | AUS-6308 | 7.0 | AM", "SPOT 2: VK2MES | AUS-5495 | 146.5 | FM"]


def test_mode_filter_and_count(http):
    http(spots_ausparks, get=FakeResponse(200, json_body=FEED))
    assert _body({"numSpots": "3", "mode": "FM"}) == ["SPOT 1: VK2MES | AUS-5495 | 146.5 | FM"]
    assert _body({"numSpots": "1"}) == ["SPOT 1: VK1JIM | AUS-6308 | 7.0 | AM"]
    assert _body({"numSpots": "3", "mode": "CW"}) == ["No current CW AUSParks spots in OnTheAir"]


def test_no_spots(http):
    http(spots_ausparks, get=FakeResponse(200, json_body=[FEED[1]]))
    assert _body({"numSpots": "3"}) == ["No current AUSParks spots in OnTheAir"]


def test_unreachable(monkeypatch):
    def boom(*a, **k):
        raise requests.exceptions.SSLError("hostname mismatch")
    monkeypatch.setattr(spots_ausparks.requests, "get", boom)
    assert _body({"numSpots": "3"}) == ["ERROR: ONTHEAIR NOT REACHABLE, TRY AGAIN LATER"]

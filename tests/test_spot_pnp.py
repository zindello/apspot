"""Tests for the spot_pnp lambda against the new On The Air platform API."""
import json

import spot_pnp
from conftest import FakeResponse


def asset(asset_type="wwff park", code="VKFF-1929", is_active=True):
    return FakeResponse(200, json_body=[
        {"asset_type": asset_type, "code": code, "is_active": is_active}])


def test_mhz_to_khz():
    assert spot_pnp.mhz_to_khz("7.144") == "7144"
    assert spot_pnp.mhz_to_khz("14.0745") == "14074.5"
    assert spot_pnp.mhz_to_khz("garbage") == "garbage"


def sent_fields(captured):
    # sendpnpspot posts multipart via files={field: (None, value)}.
    return {k: v[1] for k, v in captured["files"].items()}


def test_sendpnpspot_success(http):
    captured = {}

    def fake_post(url, files=None, **kw):
        captured["url"] = url
        captured["files"] = files
        return FakeResponse(200, json_body={"success": True, "message": "Thanks for the data!"})

    http(spot_pnp, post=fake_post)
    result = spot_pnp.sendpnpspot("WWFF", "VK1ABC", "VKFF-1929", "SSB", "7.144", "CQ")
    fields = sent_fields(captured)
    assert captured["url"].endswith("/spots")
    assert fields["userID"] == "APSPOT"
    assert fields["APIKey"] == "TESTKEY"
    assert fields["activator"] == "VK1ABC"
    assert fields["spotter"] == "VK1ABC"
    assert fields["reference"] == "VKFF-1929"
    assert fields["frequency"] == "7144"
    assert fields["comments"] == "CQ"
    assert "SUCCESSFULLY SPOTTED" in result


def test_sendpnpspot_aptest_adds_debug_comment(http):
    captured = {}

    def fake_post(url, files=None, **kw):
        captured["url"] = url
        captured["files"] = files
        return FakeResponse(200, json_body={"success": True, "message": "Thanks for the data!"})

    http(spot_pnp, post=fake_post)
    result = spot_pnp.sendpnpspot("WWFF", "VK1ABC", "VKFF-1929", "SSB", "7.144", "APTEST")
    assert captured["url"].endswith("/spots")
    assert "DEBUG" in sent_fields(captured)["comments"]
    assert "TEST SPOTTED" in result


def test_sendpnpspot_failure_response(http):
    http(spot_pnp, post=FakeResponse(200, json_body={"success": False, "message": "Authentication failed!"}))
    result = spot_pnp.sendpnpspot("WWFF", "VK1ABC", "VKFF-1929", "SSB", "7.144", "CQ")
    assert "ERRPNP" in result


def test_handler_wwff_happy_path(http):
    def fake_get(url, *a, **k):
        if url.endswith("/assets"):
            return asset("wwff park", "VKFF-1929")
        return FakeResponse(404)

    http(spot_pnp, get=fake_get,
         post=FakeResponse(200, json_body={"success": True, "message": "Thanks for the data!"}))
    event = {"queryStringParameters": {
        "pnpSpotType": "WWFF", "callsign": "VK1ABC", "ref": "VKFF-1929",
        "freq": "7.144", "mode": "SSB", "comment": "CQ"}}
    result = spot_pnp.lambda_handler(event, None)
    body = json.loads(result["body"])
    assert "SUCCESSFULLY SPOTTED" in body["response"]


def test_handler_sota_ref_slash_sent_as_underscore(http):
    captured = {}

    def fake_get(url, params=None, **k):
        captured["params"] = params
        return asset("summit", "VK3/VC-001")

    http(spot_pnp, get=fake_get,
         post=FakeResponse(200, json_body={"success": True, "message": "Thanks for the data!"}))
    event = {"queryStringParameters": {
        "pnpSpotType": "SOTA", "callsign": "VK1ABC", "ref": "VK3/VC-001",
        "freq": "7.090", "mode": "CW", "comment": "CQ"}}
    result = spot_pnp.lambda_handler(event, None)
    body = json.loads(result["body"])
    assert captured["params"]["code"] == "VK3_VC-001"
    assert "SUCCESSFULLY SPOTTED" in body["response"]


def test_handler_ref_of_wrong_type_rejected(http):
    # A POTA park code must not validate a WWFF spot.
    http(spot_pnp, get=asset("pota park", "AU-0001"),
         post=FakeResponse(200, json_body={"success": True}))
    event = {"queryStringParameters": {
        "pnpSpotType": "WWFF", "callsign": "VK1ABC", "ref": "AU-0001",
        "freq": "7.144", "mode": "SSB", "comment": "CQ"}}
    result = spot_pnp.lambda_handler(event, None)
    body = json.loads(result["body"])
    assert "NOT IN DB" in body["response"]


def test_handler_inactive_ref_rejected(http):
    http(spot_pnp, get=asset("wwff park", "VKFF-1929", is_active=False),
         post=FakeResponse(200, json_body={"success": True}))
    event = {"queryStringParameters": {
        "pnpSpotType": "WWFF", "callsign": "VK1ABC", "ref": "VKFF-1929",
        "freq": "7.144", "mode": "SSB", "comment": "CQ"}}
    result = spot_pnp.lambda_handler(event, None)
    body = json.loads(result["body"])
    assert "NOT IN DB" in body["response"]


def test_handler_unknown_ref_rejected(http):
    http(spot_pnp, get=FakeResponse(200, text='[]'),
         post=FakeResponse(200, json_body={"success": True}))
    event = {"queryStringParameters": {
        "pnpSpotType": "WWFF", "callsign": "VK1ABC", "ref": "VKFF-9999",
        "freq": "7.144", "mode": "SSB", "comment": "CQ"}}
    result = spot_pnp.lambda_handler(event, None)
    body = json.loads(result["body"])
    assert "NOT IN DB" in body["response"]


def test_handler_unknown_spot_type(http):
    http(spot_pnp, get=FakeResponse(200, text='[]'), post=FakeResponse(200))
    event = {"queryStringParameters": {
        "pnpSpotType": "BOGUS", "callsign": "VK1ABC", "ref": "X",
        "freq": "7.144", "mode": "SSB", "comment": "CQ"}}
    result = spot_pnp.lambda_handler(event, None)
    body = json.loads(result["body"])
    assert "NOT IN DB" in body["response"]


# --- OnTheAir unreachable: timeouts, refused connections, certificate errors ----

import requests as _requests


def _raise(exc):
    def _f(*a, **k):
        raise exc
    return _f


def _pnp_event(comment="CQ [APSPOT]"):
    return {"queryStringParameters": {
        "pnpSpotType": "WWFF", "callsign": "VK1ABC", "ref": "VKFF-1929",
        "freq": "7.144", "mode": "SSB", "comment": comment}}


def test_calls_carry_a_timeout(monkeypatch):
    seen = []

    def fake_get(url, **kw):
        seen.append(kw.get("timeout"))
        return FakeResponse(200, json_body=[{"asset_type": "wwff park", "is_active": True}])

    def fake_post(url, **kw):
        seen.append(kw.get("timeout"))
        return FakeResponse(200, json_body={"success": True})

    monkeypatch.setattr(spot_pnp.requests, "get", fake_get)
    monkeypatch.setattr(spot_pnp.requests, "post", fake_post)
    spot_pnp.lambda_handler(_pnp_event(), None)
    assert seen == [spot_pnp.TIMEOUT, spot_pnp.TIMEOUT]


def test_reference_check_unreachable_answers_cleanly(monkeypatch):
    for exc in [_requests.exceptions.SSLError("hostname mismatch"),
                _requests.exceptions.ConnectTimeout("timed out"),
                _requests.exceptions.ConnectionError("refused")]:
        monkeypatch.setattr(spot_pnp.requests, "get", _raise(exc))
        monkeypatch.setattr(spot_pnp.requests, "post", _raise(AssertionError("must not post")))
        result = spot_pnp.lambda_handler(_pnp_event(), None)
        assert result["statusCode"] == 200
        assert json.loads(result["body"])["response"] == spot_pnp.ONTHEAIR_UNREACHABLE


def test_spot_post_unreachable_answers_cleanly(monkeypatch):
    monkeypatch.setattr(spot_pnp.requests, "get",
                        lambda *a, **k: FakeResponse(200, json_body=[{"asset_type": "wwff park", "is_active": True}]))
    monkeypatch.setattr(spot_pnp.requests, "post", _raise(_requests.exceptions.ReadTimeout("slow")))
    result = spot_pnp.lambda_handler(_pnp_event(), None)
    assert json.loads(result["body"])["response"] == spot_pnp.ONTHEAIR_UNREACHABLE


def test_body_is_valid_json_with_quotes_in_the_reply(monkeypatch):
    monkeypatch.setattr(spot_pnp.requests, "get",
                        lambda *a, **k: FakeResponse(200, json_body=[{"asset_type": "wwff park", "is_active": True}]))
    monkeypatch.setattr(spot_pnp.requests, "post",
                        lambda *a, **k: FakeResponse(200, json_body={"success": False, "message": 'bad "mode"'}))
    body = json.loads(spot_pnp.lambda_handler(_pnp_event(), None)["body"])
    assert body["response"].startswith("ERRPNP: UNABLE TO POST SPOT")


def test_ausparks_reference_checked_as_ausparks_park(monkeypatch):
    seen = {}

    def fake_get(url, params=None, **kw):
        seen["code"] = params["code"]
        return FakeResponse(200, json_body=[{"asset_type": "ausparks park", "is_active": True}])

    monkeypatch.setattr(spot_pnp.requests, "get", fake_get)
    assert spot_pnp.validateref_pnp("AUSPARKS", "AUS-5495") is True
    assert seen["code"] == "AUS-5495"

"""Tests for the central processmessage lambda: pure helpers + routing."""
import json

import processmessage as pm
from conftest import FakeResponse


# --- pure helpers -----------------------------------------------------------

def test_isfloat():
    assert pm.isfloat("7.144") is True
    assert pm.isfloat("14") is True
    assert pm.isfloat("SSB") is False


def test_getcomment_appends_tag():
    msg = "POTA AU-3024 7.195 SSB HELLO THERE".split()
    assert pm.getcomment(msg) == "HELLO THERE [APSPOT]"


def test_getcomment_no_comment():
    msg = "POTA AU-3024 7.195 SSB".split()
    assert pm.getcomment(msg) == " [APSPOT]"


def test_get_val_default():
    assert pm.get_val(["a"], 5, "NONE") == "NONE"
    assert pm.get_val(["a", "b"], 1, "NONE") == "b"


# --- message validation -----------------------------------------------------

def test_validatemessage_valid():
    assert pm.validatemessage(["POTA", "AU-3024", "7.195", "SSB", "CQCQ"]) is True


def test_validatemessage_too_short():
    result = pm.validatemessage(["POTA", "AU-3024", "7.195"])
    assert "INVALID SPOT" in result


def test_validatemessage_dots_not_spaces():
    # A single dot-delimited blob should get the "use spaces not dots" hint.
    result = pm.validatemessage(["POTA.AU-3024.7.195.SSB.CQCQ"])
    assert "SPACES NOT DOTS" in result


def test_validatemessage_bad_frequency():
    result = pm.validatemessage(["POTA", "AU-3024", "SEVEN", "SSB", "CQ"])
    assert "INVALID FREQUENCY" in result


def test_validatemessage_bad_mode():
    result = pm.validatemessage(["POTA", "AU-3024", "7.195", "BOGUS", "CQ"])
    assert "INVALID MODE" in result


def test_validatemessage_ft8_only_for_pota():
    # message[0] is the activity, message[1] the reference (the "!" is stripped before this).
    assert pm.validatemessage(["POTA", "AU-3024", "14.074", "FT8", "CQ"]) is True
    assert pm.validatemessage(["POTA", "AU-3024", "14.074", "FT8"]) is True
    for activity in ["SOTA", "WWFF", "SIOTA"]:
        assert "INVALID MODE" in pm.validatemessage([activity, "VK2/CT-001", "14.074", "FT8", "CQ"])


def test_validatemessage_comment_optional():
    assert pm.validatemessage(["POTA", "AU-3024", "7.195", "SSB"]) is True


# --- usage lookup -----------------------------------------------------------

def test_usage_known_target():
    assert pm.usage("USAGE POTA") == ['EXAMPLE: "! POTA AU-3024 7.195 SSB CQCQ"']


def test_usage_lists_the_types():
    # apspot.radio's Usage page: "usage" replies with the list of usage types.
    result = pm.usage("USAGE")
    assert "APRS, SMS, WINLINK" in result[0]


def test_usage_each_type():
    # "usage <type>": basic usage for aprs, sms and winlink.
    assert any("APSPOT IN THE CALLSIGN FIELD" in line for line in pm.usage("USAGE APRS"))
    sms = pm.usage("USAGE SMS")
    assert any(line.startswith('TO SPOT SEND: "!<CALLSIGN> ') for line in sms)
    assert any("NO SPACE" in line for line in sms)
    assert any("APSPOT@APSPOT.RADIO" in line for line in pm.usage("USAGE WINLINK"))


def test_usage_type_and_activity():
    # "usage <type> <activity>": an example spot for that activity.
    assert pm.usage("USAGE APRS SOTA") == ['EXAMPLE: "! SOTA VK3/VN-030 7.090 SSB CQCQ"']
    assert pm.usage("USAGE WINLINK WWFF") == ['EXAMPLE: "! WWFF VKFF-1929 7.144 SSB CQCQ"']
    assert pm.usage("USAGE SMS POTA") == ['EXAMPLE: "!VK2MES POTA AU-3024 7.195 SSB CQCQ"']


def test_usage_test_keyword_matches_the_spotters():
    # The replies name the keyword the spotters actually check for.
    assert any('"APTEST"' in line for line in pm.usage("USAGE APRS"))


def test_usage_lines_fit_an_aprs_message():
    for key, lines in pm.USAGESTRING.items():
        if key.startswith("USAGE SMS"):
            continue
        for line in lines:
            assert len(line) <= 67, (key, line)


def test_usage_unknown_target():
    result = pm.usage("USAGE BOGUS")
    assert '"USAGE BOGUS" NOT SUPPORTED' in result[0]
    assert "SEND \"USAGE\" FOR MORE INFO" in result[1]


# --- routing (lambda_handler) ----------------------------------------------

def _event(action, message, activator=None):
    qs = {"action": action, "message": message}
    if activator is not None:
        qs["activator"] = activator
    return {"queryStringParameters": qs}


def test_handler_spots_routes_to_api(http):
    http(pm, get=FakeResponse(200, json_body={"response": ["SPOT 1: X"]}))
    result = pm.lambda_handler(_event("spots", "POTA"), None)
    assert result["statusCode"] == 200
    body = json.loads(result["body"])
    assert body["response"] == ["SPOT 1: X"]


def test_handler_spots_api_error(http):
    http(pm, get=FakeResponse(500, text=""))
    result = pm.lambda_handler(_event("spots", "POTA"), None)
    body = json.loads(result["body"])
    assert body["response"] == ["Error connecting to APSPOT API"]


def test_handler_usage_default(http):
    result = pm.lambda_handler(_event("usage", ""), None)
    body = json.loads(result["body"])
    assert body["response"] == pm.USAGESTRING["USAGE"]


def test_handler_usage_from_aprs_gateway(http):
    # The APRS gateway strips the leading "USAGE " word itself.
    result = pm.lambda_handler(_event("usage", "SMS"), None)
    body = json.loads(result["body"])
    assert body["response"] == pm.USAGESTRING["USAGE SMS"]


def test_handler_usage_from_sms_gateway(http):
    # The SMS lambda passes the whole message plus a transport tag.
    result = pm.lambda_handler(_event("usage", "USAGE [SMS]"), None)
    body = json.loads(result["body"])
    assert body["response"] == pm.USAGESTRING["USAGE"]

    result = pm.lambda_handler(_event("usage", "USAGE SMS [SMS]"), None)
    body = json.loads(result["body"])
    assert body["response"] == pm.USAGESTRING["USAGE SMS"]

    result = pm.lambda_handler(_event("usage", "usage sms sota [SMS]"), None)
    body = json.loads(result["body"])
    assert body["response"] == pm.USAGESTRING["USAGE SMS SOTA"]


def test_handler_usage_from_inreach(http):
    result = pm.lambda_handler(_event("usage", "USAGE WWFF [InReach]"), None)
    body = json.loads(result["body"])
    assert body["response"] == pm.USAGESTRING["USAGE WWFF"]


def test_handler_usage_from_email_subject(http):
    # The email lambda passes the whole subject with no tag.
    result = pm.lambda_handler(_event("usage", "USAGE POTA"), None)
    body = json.loads(result["body"])
    assert body["response"] == pm.USAGESTRING["USAGE POTA"]

    result = pm.lambda_handler(_event("usage", "USAGE  WINLINK  POTA"), None)
    body = json.loads(result["body"])
    assert body["response"] == pm.USAGESTRING["USAGE WINLINK POTA"]


def test_handler_usage_random_text_not_supported(http):
    result = pm.lambda_handler(_event("usage", "HELLO [SMS]"), None)
    body = json.loads(result["body"])
    assert "NOT SUPPORTED" in body["response"][0]
    assert "SEND \"USAGE\" FOR MORE INFO" in body["response"][1]


def test_callapspotapi_unsupported_target():
    resp = pm.callapspotapi("spot", ["BOGUS", "REF", "7.1", "SSB", "CQ"], "VK1ABC")
    assert resp == ["Target not supported"]


# --- the ParksNPeaks switch and POTA's route --------------------------------

def _record_gets(monkeypatch, body):
    urls = []

    def fake_get(url, *args, **kwargs):
        urls.append(url)
        return FakeResponse(200, json_body={"response": body})

    monkeypatch.setattr(pm.requests, "get", fake_get)
    return urls


def test_pnp_target_disabled_sends_nothing(monkeypatch):
    monkeypatch.setattr(pm, "PNP_ENABLED", False)
    for target in ["WWFF", "SOTA", "SIOTA"]:
        urls = _record_gets(monkeypatch, "SHOULD NOT BE CALLED")
        resp = pm.callapspotapi("spot", [target, "VKFF-1929", "7.144", "SSB", "CQ"], "VK2MES")
        assert resp == ["Spotting to ParksNPeaks/OnTheAir disabled"]
        assert urls == []


def test_pnp_target_enabled_goes_to_pnp(monkeypatch):
    monkeypatch.setattr(pm, "PNP_ENABLED", True)
    urls = _record_gets(monkeypatch, "SUCCESSFULLY SPOTTED FOR VKFF-1929 TO PNP")
    resp = pm.callapspotapi("spot", ["WWFF", "VKFF-1929", "7.144", "SSB", "CQ"], "VK2MES")
    assert resp == ["SUCCESSFULLY SPOTTED FOR VKFF-1929 TO PNP"]
    assert len(urls) == 1 and "/spot/pnp?" in urls[0]


def test_vk_pota_goes_to_pota_app_only(monkeypatch):
    for enabled in [False, True]:
        monkeypatch.setattr(pm, "PNP_ENABLED", enabled)
        urls = _record_gets(monkeypatch, "SUCCESSFULLY SPOTTED FOR AU-3024 TO pota.app")
        resp = pm.callapspotapi("spot", ["POTA", "AU-3024", "7.195", "SSB", "CQ"], "VK2MES")
        assert resp == ["SUCCESSFULLY SPOTTED FOR AU-3024 TO pota.app"]
        assert len(urls) == 1 and "/spot/pota?" in urls[0]


def test_pnp_switch_reads_the_stage_config(monkeypatch):
    import importlib
    for value, expected in [("true", True), ("TRUE", True), ("false", False), ("", False)]:
        monkeypatch.setenv("pnp_enabled", value)
        assert importlib.reload(pm).PNP_ENABLED is expected
    monkeypatch.delenv("pnp_enabled")
    assert importlib.reload(pm).PNP_ENABLED is False


# --- bad-format spots answer with the validation message, not a crash ---------

def _spot(message):
    result = pm.lambda_handler(_event("spot", message, "VK2MES"), None)
    assert result["statusCode"] == 200
    return json.loads(result["body"])["response"]


def test_bad_format_spots_reply_with_the_reason(monkeypatch):
    def no_calls(*a, **k):
        raise AssertionError("an invalid spot must not reach the API")
    monkeypatch.setattr(pm.requests, "get", no_calls)
    assert _spot("POTA AU-3024") == [pm.validatemessage(["POTA", "AU-3024"])]
    assert "INVALID SPOT - FORMAT" in _spot("POTA AU-3024")[0]
    assert "INVALID SPOT - FORMAT" in _spot("POTA")[0]
    assert "INVALID SPOT - FORMAT" in _spot("")[0]
    assert _spot("POTA.AU-3024.7.195.SSB.CQ") == ["INVALID SPOT - PLEASE USE SPACES NOT DOTS"]
    assert "INVALID FREQUENCY" in _spot("POTA AU-3024 SEVEN SSB CQ")[0]
    assert "INVALID MODE" in _spot("POTA AU-3024 7.195 XYZ CQ")[0]
    assert "INVALID MODE" in _spot("SOTA VK2/CT-001 14.074 FT8 CQ")[0]


def test_ft8_pota_spot_reaches_pota_app(monkeypatch):
    urls = _record_gets(monkeypatch, "SUCCESSFULLY SPOTTED FOR AU-3024 TO pota.app")
    assert _spot("pota au-3024 14.074 ft8 CQ") == ["SUCCESSFULLY SPOTTED FOR AU-3024 TO pota.app"]
    assert len(urls) == 1 and "/spot/pota?" in urls[0] and "mode=FT8" in urls[0]


# --- multi-park POTA ----------------------------------------------------------

def test_collectpotarefs_space_comma_plus():
    expect = ["POTA", "AU-3024,AU-3025,AU-3026", "7.195", "SSB", "CQ"]
    assert pm.collectpotarefs("POTA AU-3024 AU-3025 AU-3026 7.195 SSB CQ".split()) == expect
    assert pm.collectpotarefs("POTA AU-3024,AU-3025+AU-3026 7.195 SSB CQ".split()) == expect
    assert pm.collectpotarefs("pota au-3024 au-3025,au-3026 7.195 SSB CQ".split()) == expect


def test_collectpotarefs_leaves_single_and_other_activities():
    assert pm.collectpotarefs("POTA AU-3024 7.195 SSB CQ".split()) == ["POTA", "AU-3024", "7.195", "SSB", "CQ"]
    msg = "SOTA VK2/CT-001 VK2/CT-002 7.090 SSB".split()
    assert pm.collectpotarefs(msg) == msg


def test_collectpotarefs_stops_at_other_prefix_and_dedupes():
    # A different prefix is not taken as a park; the message then fails on its frequency.
    assert pm.collectpotarefs("POTA AU-3024 US-1234 7.195 SSB".split())[:3] == ["POTA", "AU-3024", "US-1234"]
    assert pm.collectpotarefs("POTA AU-3024 AU-3024 7.195 SSB".split())[:2] == ["POTA", "AU-3024"]
    # A comment that looks like a park, after the mode, stays a comment.
    assert pm.collectpotarefs("POTA AU-3024 7.195 SSB AU-3025".split()) == ["POTA", "AU-3024", "7.195", "SSB", "AU-3025"]


def test_validatemessage_multi_park():
    assert pm.validatemessage(["POTA", "AU-3024,AU-3025", "7.195", "SSB"]) is True
    assert "SHARE A PREFIX" in pm.validatemessage(["POTA", "AU-3024,US-1234", "7.195", "SSB"])
    many = ",".join("AU-%04d" % n for n in range(1, 23))
    assert "TOO MANY PARKS" in pm.validatemessage(["POTA", many, "7.195", "SSB"])


def test_multi_park_spot_reaches_pota_with_all_parks(monkeypatch):
    urls = _record_gets(monkeypatch, "SUCCESSFULLY SPOTTED FOR AU-3024 +1 TO pota.app")
    assert _spot("POTA AU-3024 AU-3025 7.195 SSB 2-FER") == ["SUCCESSFULLY SPOTTED FOR AU-3024 +1 TO pota.app"]
    assert len(urls) == 1 and "ref=AU-3024%2CAU-3025" in urls[0] and "freq=7.195" in urls[0]
    assert "comment=2-FER" in urls[0]


# --- AUSParks, through OnTheAir --------------------------------------------------

def test_ausparks_goes_to_ontheair(monkeypatch):
    monkeypatch.setattr(pm, "PNP_ENABLED", True)
    for activity in ["AUSPARKS", "ausparks", "AUSP"]:
        urls = _record_gets(monkeypatch, "SUCCESSFULLY SPOTTED FOR AUS-5495 TO PNP")
        assert _spot(activity + " AUS-5495 146.500 FM CQ") == ["SUCCESSFULLY SPOTTED FOR AUS-5495 TO PNP"]
        assert len(urls) == 1 and "/spot/pnp?" in urls[0] and "pnpSpotType=AUSPARKS" in urls[0]


def test_ausparks_obeys_the_pnp_switch(monkeypatch):
    monkeypatch.setattr(pm, "PNP_ENABLED", False)
    urls = _record_gets(monkeypatch, "SHOULD NOT BE CALLED")
    assert _spot("AUSPARKS AUS-5495 146.500 FM CQ") == [pm.PNP_DISABLED_MESSAGE]
    assert urls == []


def test_ausparks_allows_ft8():
    assert pm.validatemessage(["AUSPARKS", "AUS-5495", "14.074", "FT8"]) is True


def test_wwff_still_goes_to_ontheair(monkeypatch):
    monkeypatch.setattr(pm, "PNP_ENABLED", True)
    urls = _record_gets(monkeypatch, "SUCCESSFULLY SPOTTED FOR VKFF-1929 TO PNP")
    assert _spot("WWFF VKFF-1929 7.144 SSB CQ") == ["SUCCESSFULLY SPOTTED FOR VKFF-1929 TO PNP"]
    assert "pnpSpotType=WWFF" in urls[0]


def test_spots_ausp_alias_reads_ausparks(monkeypatch):
    urls = _record_gets(monkeypatch, ["SPOT 1: X"])
    pm.lambda_handler(_event("spots", "AUSP 3"), None)
    assert "/spots/ausparks?" in urls[0]


def test_usage_ausparks_example():
    assert pm.usage("USAGE AUSPARKS") == ['EXAMPLE: "! AUSPARKS AUS-0133 7.144 SSB CQCQ"']

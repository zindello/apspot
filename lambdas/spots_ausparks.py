import logging
import requests
import json
import os

logging.basicConfig(
    format='%(asctime)s %(levelname)-8s %(message)s',
    level=logging.INFO,
    datefmt='%Y-%m-%d %H:%M:%S')

pnp_api_url = os.environ['pnp_api_url']

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
TIMEOUT = 8
MODES = ["SSB", "CW", "AM", "FM", "DATA", "PSK", "RTTY", "FT8"]


def ausparksspots(numSpots, mode):
    # AUSParks spots, as OnTheAir lists them: class AUSP in its /ALL feed.
    try:
        apiresponse = requests.get(pnp_api_url + '/ALL', headers=HEADERS, timeout=TIMEOUT)
    except requests.RequestException as error:
        logging.info('Unable to reach OnTheAir: ' + repr(error))
        return ['ERROR: ONTHEAIR NOT REACHABLE, TRY AGAIN LATER']
    if apiresponse.status_code != 200:
        return ['ERROR: ONTHEAIR NOT REACHABLE, TRY AGAIN LATER']
    try:
        allspots = json.loads(apiresponse.text)
    except ValueError:
        return ['ERROR: UNEXPECTED RESPONSE FROM ONTHEAIR']
    found = [x for x in allspots if x.get('actClass') == 'AUSP']
    if mode in MODES:
        found = [x for x in found if x.get('actMode') == mode]
        if not found:
            return ['No current ' + mode + ' AUSParks spots in OnTheAir']
    if not found:
        return ['No current AUSParks spots in OnTheAir']
    return ['SPOT ' + str(index + 1) + ': ' + spot['actCallsign'] + ' | ' + spot['actSiteID'] + ' | ' + str(spot['actFreq']) + ' | ' + spot['actMode']
            for index, spot in zip(range(int(numSpots)), found)]


def lambda_handler(event, context):
    numSpots = event["queryStringParameters"]["numSpots"]
    mode = event["queryStringParameters"].get("mode", "ALL")
    response = {
        "statusCode": 200,
        "headers": {
            "Access-Control-Allow-Headers": 'Content-Type',
            "Access-Control-Allow-Origin": '*',
            "Access-Control-Allow-Methods": 'OPTIONS,GET'
        },
        "body": json.dumps({"response": ausparksspots(numSpots, mode)})
    }
    return response

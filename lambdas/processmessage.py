import logging
import requests
import json
import os
import urllib.parse
import re

logging.basicConfig(
    format='%(asctime)s %(levelname)-8s %(message)s',
    level=logging.INFO,
    datefmt='%Y-%m-%d %H:%M:%S')

pota_api_url = os.environ['pota_api_url']
pota_api_dev_url = os.environ['pota_api_dev_url']

APSPOTAPIURL = os.getenv('APSPOTAPIURL')

# The ParksNPeaks switch. Off unless the stage config sets pnp_enabled to "true". While it is
# off, a spot to a ParksNPeaks-only target (WWFF, SOTA, SIOTA) gets PNP_DISABLED_MESSAGE back
# and nothing is sent. POTA goes to pota.app only, whatever the switch says.
PNP_ENABLED = os.getenv('pnp_enabled', 'false').strip().lower() == 'true'
PNP_DISABLED_MESSAGE = "Spotting to ParksNPeaks/OnTheAir disabled"

# Multi-park POTA spots: pota.app takes a main park plus up to 20 more (its spot form's limit).
POTA_MAX_PARKS = 21

# The usage replies, as apspot.radio's Usage page sets them out: "USAGE" lists the types,
# "USAGE <TYPE>" (APRS, SMS, WINLINK) gives that type's basics, and "USAGE <TYPE> <ACTIVITY>"
# an example spot. "USAGE <ACTIVITY>" (the older form) still answers with the APRS example.
# Lines are kept within APRS's 67-character message limit (SMS-only lines may run longer).
USAGE_EXAMPLES = {
    "WWFF": "WWFF VKFF-1929 7.144 SSB CQCQ",
    "SOTA": "SOTA VK3/VN-030 7.090 SSB CQCQ",
    "SIOTA": "SIOTA VK-YNE5 7.090 SSB CQCQ",
    "POTA": "POTA AU-3024 7.195 SSB CQCQ",
    "AUSPARKS": "AUSPARKS AUS-0133 7.144 SSB CQCQ",
}

# The activities posted through OnTheAir (ParksNPeaks' successor), each to its asset type
# there (spot_pnp.PNP_ASSET_TYPES). AUSParks spots go there as OnTheAir's AUSP class.
PNP_ACTIVITIES = ["WWFF", "SOTA", "SIOTA", "AUSPARKS"]
# Other names accepted for an activity.
ACTIVITY_ALIASES = {"AUSP": "AUSPARKS"}

USAGE_COMMON = [
    "ACTIVITIES: WWFF, SOTA, POTA, SIOTA, AUSPARKS | CASE INSENSITIVE",
    "MODES: SSB, CW, FM, AM, DATA, AND FT8 FOR POTA AND AUSPARKS",
    "INCLUDE \"APTEST\" IN THE COMMENT AND THE SPOT WILL NOT BE POSTED",
    "POTA MULTI-PARK: LIST THE PARKS EG \"! POTA AU-3024 AU-3025 ...\"",
]

USAGESTRING = {
    "USAGE": [
        "APSPOT USAGE TYPES: APRS, SMS, WINLINK",
        "FOR A TYPE SEND \"USAGE <TYPE>\" EG: \"USAGE APRS\"",
        "FOR AN EXAMPLE SEND \"USAGE <TYPE> <ACTIVITY>\" EG: \"USAGE APRS SOTA\"",
        "FULL INSTRUCTIONS: APSPOT.RADIO",
    ],
    "USAGE APRS": [
        "APRS: SEND MESSAGES TO APSPOT IN THE CALLSIGN FIELD",
        "TO SPOT SEND: \"! <ACTIVITY> <REF> <FREQ MHZ> <MODE> <COMMENT>\"",
        "TO GET SPOTS SEND: \"SPOTS <ACTIVITY> <MODE> <COUNT>\" (3 BY DEFAULT)",
    ] + USAGE_COMMON,
    "USAGE SMS": [
        "SMS: TEXT YOUR REGIONAL APSPOT NUMBER (SEE APSPOT.RADIO)",
        "TO SPOT SEND: \"!<CALLSIGN> <ACTIVITY> <REF> <FREQ MHZ> <MODE> <COMMENT>\"",
        "NO SPACE BETWEEN \"!\" AND YOUR CALLSIGN",
        "TO GET SPOTS SEND: \"SPOTS <ACTIVITY> <MODE> <COUNT>\" (3 BY DEFAULT)",
        "TO SEARCH FOR A PARK OR REF SEND: \"? <SEARCH TERMS>\"",
    ] + USAGE_COMMON,
    "USAGE WINLINK": [
        "WINLINK: SEND TO APSPOT@APSPOT.RADIO, THE COMMAND IN THE SUBJECT",
        "TO SPOT: \"! <ACTIVITY> <REF> <FREQ MHZ> <MODE> <COMMENT>\"",
        "TO GET SPOTS: \"SPOTS <ACTIVITY> <MODE> <COUNT>\" (10 BY DEFAULT)",
    ] + USAGE_COMMON,
}

for _activity, _example in USAGE_EXAMPLES.items():
    USAGESTRING["USAGE " + _activity] = ["EXAMPLE: \"! " + _example + "\""]
    USAGESTRING["USAGE APRS " + _activity] = ["EXAMPLE: \"! " + _example + "\""]
    USAGESTRING["USAGE WINLINK " + _activity] = ["EXAMPLE: \"! " + _example + "\""]
    USAGESTRING["USAGE SMS " + _activity] = ["EXAMPLE: \"!VK2MES " + _example + "\""]

def isfloat(num):
    try:
        float(num)
        return True
    except ValueError:
        return False

def getcomment(message):
    try:
        return ' '.join(message[4:]) + " [APSPOT]"
    except:
        return "[APSPOT]"

def get_val(myList, idx, default):
    try:
        return myList[idx]
    except IndexError:
        return default

def callapspotapi(action, message, callsign=None):
    response = []
    if action == "spot":
        print('Got a SPOT request for the API, checking destination')
        if message[0] in ["POTA"] + PNP_ACTIVITIES:
            if message[0] == "POTA":
                print('Message destination is POTA, setting up the call to the API to send to pota')
                pota_full_url = APSPOTAPIURL + '/spot/pota' + '?callsign=' + callsign + '&ref=' + urllib.parse.quote_plus(message[1]) + '&freq=' + urllib.parse.quote_plus(message[2]) + '&mode=' + message[3] + '&comment=' + urllib.parse.quote_plus(getcomment(message))
                print(pota_full_url)
                potaspot = requests.get(pota_full_url, timeout=10)
                if potaspot.status_code == 200:
                    print('Got a 200 response from the API, add response message')
                    print(potaspot.text)
                    response.append(json.loads(potaspot.text)['response'])
                else:
                    print('Got a non 200 response from the API, error out')
                    print(potaspot)
                    response.append("Failed posting spot to pota.app")
            if message[0] in PNP_ACTIVITIES and not PNP_ENABLED:
                print('ParksNPeaks is switched off, not sending the spot')
                response.append(PNP_DISABLED_MESSAGE)
            elif message[0] in PNP_ACTIVITIES:
                pnp_full_url = APSPOTAPIURL + '/spot/pnp' + '?pnpSpotType=' + message[0] + '&callsign=' + callsign + '&ref=' + urllib.parse.quote_plus(message[1]) + '&freq=' + urllib.parse.quote_plus(message[2]) + '&mode=' + message[3] + '&comment=' + urllib.parse.quote_plus(getcomment(message))
                print(pnp_full_url)
                pnpspot = requests.get(pnp_full_url, timeout=10)
                if pnpspot.status_code == 200:
                    print('Got a 200 response from the API, add response message')
                    response.append(json.loads(pnpspot.text)['response'])
                else:
                    print('Got a non 200 response from the API, error out')
                    response.append("Failed posting spot to parksnpeaks.org")
        else:
            response.append("Target not supported")
    elif action == "spots":
        print(message)
        print(message[0].lower())

        numSpots = 3
        mode = "ALL"   

        secondCommand = get_val(message, 1, "NONE")
        if secondCommand != "NONE":
            try:
                numSpots = int(secondCommand)
                if int(numSpots) > 5: numSpots = 5
            except:
                mode = secondCommand
                thirdCommand = get_val(message, 2, "NONE")
                try:
                    numSpots = int(thirdCommand)
                    if int(numSpots) > 5: numSpots = 5
                except:
                    pass

        spots = requests.get(APSPOTAPIURL + '/spots/' + message[0].lower() + '?numSpots=' + str(numSpots) + '&mode=' + mode, timeout=10)
        if spots.status_code == 200:
            print(json.loads(spots.text)['response'])
            response.extend(json.loads(spots.text)['response'])
        else:
            response.append('Error connecting to APSPOT API')

    elif action == "search":
        if message[0] == "POTA":
            results = requests.get(APSPOTAPIURL + '/search/' + message[0].lower() + '?search=' + str(' '.join(message[1:])), timeout=10)
            if results.status_code == 200:
                response.extend(json.loads(results.text)['response'])
            else:
                response.append('Error connecting to APSPOT API')
        else:
            response.append('Search not supported for ' + message[0])
    return response

def usage(message):
    response = []
    try:
        for usagemessage in USAGESTRING[message]:
            response.append(usagemessage)
    except:
        response.append("ERROR: \"" + message + "\" NOT SUPPORTED")
        response.append("SEND \"USAGE\" FOR MORE INFO")
    return response

def splitrefs(token):
    return [ref for ref in re.split(r"[,+]", token.upper()) if ref]

def collectpotarefs(message):
    # A POTA spot can name several parks: after the first, every token whose parks share its
    # prefix ("AU-" for AU-3024) is another park, until the frequency. Commas or plus signs
    # also separate parks ("AU-3024,AU-3025"). The parks are folded into message[1] as a comma
    # list, so the rest of the message keeps its usual positions.
    if len(message) < 2 or message[0].upper() != "POTA":
        return message
    refs = splitrefs(message[1])
    if not refs:
        return message
    prefix = refs[0].split('-')[0] + '-'
    index = 2
    while index < len(message):
        more = splitrefs(message[index])
        if not more or not all(ref.startswith(prefix) for ref in more):
            break
        refs.extend(more)
        index += 1
    refs = list(dict.fromkeys(refs))
    return [message[0].upper(), ",".join(refs)] + message[index:]

def validatemessage(message):
    print('Validating Message')
    logging.debug(message)
    #Check we have the right number of strings: <Activity> <Ref> <Freq> <Mode>, the comment optional
    if len(message) >= 4:
        print("Valid Spot Message Length")
    else:
        # message is the already-split token list. If it arrived as a single
        # dot-delimited blob (e.g. "POTA.AU-3024.7.195.SSB.CQCQ"), it collapses
        # to one token with several dots - flag that the user used dots not
        # spaces; otherwise it's just a malformed/too-short spot.
        if len(message) == 1 and message[0].count('.') > 1:
            print('ERROR: VALIDATION FAILED: USER USING DOTS NOT SPACES')
            return "INVALID SPOT - PLEASE USE SPACES NOT DOTS"
        else:
            print('ERROR: VALIDATION FAILED: INVALID SPOT MESSAGE')
            return "INVALID SPOT - FORMAT: \"! <Target> <Ref> <Freq> <Mode> <Comment>\""
    #Check we have a valid frequency - This could do with some work to verify within HAM bands      
    if isfloat(message[2]):
        print("Valid Frequency " + message[2])
    else:
        print('ERROR: VALIDATION FAILED: INVALID FREQUENCY')
        return "ERROR: INVALID FREQUENCY - MUST BE DECIMAL"
    #Check to see if the modes are within the expected modes
    if message[3] in ["SSB", "CW", "AM", "FM", "DATA", "PSK", "RTTY"]:
        print('Valid Mode ' + message[3])
    elif message[3] in ["FT8"] and message[0] in ["POTA", "AUSPARKS"]:
        print('Valid mode ' + message[3] + ' for POTA')
    else:
        print('ERROR: VALIDATION FAILED: INVALID MODE')
        return "ERROR: INVALID MODE - MUST BE SSB|CW|AM|FM|DATA"
    if message[0] == "POTA":
        refs = message[1].split(",")
        prefix = refs[0].split('-')[0] + '-'
        if not all(ref.startswith(prefix) for ref in refs):
            print('ERROR: VALIDATION FAILED: MULTI-PARK REFS WITH DIFFERENT PREFIXES')
            return "ERROR: MULTI-PARK REFS MUST SHARE A PREFIX EG AU-"
        if len(refs) > POTA_MAX_PARKS:
            print('ERROR: VALIDATION FAILED: TOO MANY PARKS')
            return "ERROR: TOO MANY PARKS - MAX " + str(POTA_MAX_PARKS)
    print('Valid Message')
    return True

def sendspot(message, callsign):
    print('Now we need to see if we got a valid SPOT message')
    # Activity, ref and mode upper-cased; a short message has fewer of them (validatemessage
    # then says what's missing).
    message = collectpotarefs(message)
    message = [token.upper() if index in (0, 1, 3) else token for index, token in enumerate(message)]
    if message:
        message[0] = ACTIVITY_ALIASES.get(message[0], message[0])
    messagecheck = validatemessage(message)
    if messagecheck == True:
        print('Got a valid SPOT message so process the message')
        print('Sending spot to API')
        response = callapspotapi("spot", message, callsign)
        print('Got response from API:')
        print(response)
        return response
    else:
        print('ERROR: Invalid spot message, send result of message validation check to user')
        return [messagecheck]

def sendspots(message):
    print('Sending spots request to API')
    if message:
        message[0] = ACTIVITY_ALIASES.get(message[0].upper(), message[0])
    response = callapspotapi("spots", message)
    print('Got response from API:')
    print(response)
    return response

def search(message):
    print('Sending search request to API')
    response = callapspotapi("search", message)
    print('Got response from API:')
    print(response)
    print('Sending response over APRS')
    return response

def lambda_handler(event, context):
    action=event["queryStringParameters"]["action"]

    if action == 'spot':
        response = sendspot(urllib.parse.unquote(event["queryStringParameters"]["message"]).split(), event["queryStringParameters"]["activator"].upper())
    elif action == 'spots':
        response = sendspots(urllib.parse.unquote(event["queryStringParameters"]["message"]).split())
    elif action == 'search':
        response = search(urllib.parse.unquote(event["queryStringParameters"]["message"]).split())
    else:
        msg = urllib.parse.unquote(event["queryStringParameters"]["message"]).upper()
        # The gateways disagree on what they send here: the APRS gateway strips
        # the leading "USAGE " word, while the SMS/email lambdas pass the whole
        # message (the SMS one with a trailing [SMS]/[InReach] transport tag).
        # Normalise so a usage lookup works from every transport.
        msg = " ".join(msg.replace("[SMS]", "").replace("[INREACH]", "").split())
        if msg == "USAGE" or msg.startswith("USAGE "):
            msg = msg[len("USAGE"):].strip()
        if msg == "":
            usagestring = "USAGE"
        else:
            usagestring = "USAGE " + msg
        response = usage(usagestring)

    response = {
        "statusCode": 200,
        "headers": {
            "Access-Control-Allow-Headers": 'Content-Type',
            "Access-Control-Allow-Origin": '*',
            "Access-Control-Allow-Methods": 'OPTIONS,GET'
        },
        "body": "{ \"response\":" + json.dumps(response) + " }"
    }
    return response
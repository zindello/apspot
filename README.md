APRS Daemon (apspot-aprs) - runs on zindello's Kubernetes cluster (cluster-02)

Monitors APRS-IS for incoming messages and calls API. Handles sending messages back to APRS-IS.
The code is `docker/fargate_handler.py`; its image is `docker/DockerfileAPSPOT`.

- **Image:** `.github/workflows/image-aprs.yml`, on each pull request into `dev` or `main` that
  changes `docker/`, builds the image on GitHub's runners, pushes it to
  `ghcr.io/zindello/apspot-aprs` tagged with the PR's head commit, and writes that tag into
  `deploy/values.yaml` on the PR's branch.
- **Deploy:** `deploy/` is its Helm chart. Argo CD deploys it into the `dmz-apspot-aprs`
  namespace as two instances: `apspot-aprs` (callsign APSPOT) from `main`, with
  `deploy/values.yaml`, and `apspot-aprs-dev` (callsign APSPO7) from `dev`, with
  `deploy/values-dev.yaml` over it. Both deploy themselves when their branch changes.
- **Dev, then main:** a change goes into `dev` by pull request, which deploys `apspot-aprs-dev`;
  promoting `dev` to `main` (a pull request from `dev` into `main`) deploys the same image, tag
  and all, as `apspot-aprs`. The promotion builds nothing.


Email Receive/Response - Lambda

Receives an incoming email. Handles sending messages back via email. Maybe restrict to winlink email addresses?


API:

/spot/wwff?callsign=<callsign>&ref=<ref>&freq=<freq>&mode=<mode>(&comment=<comment>)
/spot/pota?callsign=<callsign>&ref=<ref>&freq=<freq>&mode=<mode>(&comment=<comment>)
/spot/sota?callsign=<callsign>&ref=<ref>&freq=<freq>&mode=<mode>(&comment=<comment>)
/spot/siota?callsign=<callsign>&ref=<ref>&freq=<freq>&mode=<mode>(&comment=<comment>)
/spot/{proxy+}
/spots/pota(?numSpots=<integer>)
/spots/wwff(?numSpots=<integer>)
/spots/sota(?numSpots=<integer>)
/spots/siota(?numSpots=<integer>)
/search/wwff?search=<string>
/search/pota?search=<string>
/search/sota?search=<string>
/search/siota?search=<string>
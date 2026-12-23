"""Post the reel with Instagram's official API, or renew the access token.

python instagram.py publish <public base URL>
python instagram.py renew      (prints the renewed token, for piping into `gh secret set`)
"""
import json
import os
import sys
import time

import requests

HOST = os.environ.get("IG_HOST", "https://graph.instagram.com")
API = HOST + "/v27.0"
POLL = float(os.environ.get("IG_POLL", "10"))


def call(method, url, **kw):
    r = requests.request(method, url, timeout=60, headers={"Authorization": "Bearer " + os.environ["IG_ACCESS_TOKEN"]}, **kw)
    try:
        body = r.json()
    except ValueError:
        body = {}
    if not r.ok or "error" in body:
        e = body.get("error", {})
        raise RuntimeError(f"Instagram said {r.status_code}: {e.get('message', 'no details')} (code {e.get('code')})")
    return body


def wait_public(url):
    for _ in range(30):
        r = requests.head(url, timeout=30, allow_redirects=True)
        if r.ok and r.headers.get("content-type", "").startswith("video/"):
            return
        time.sleep(POLL)
    raise RuntimeError("the video never became reachable at its public link")


def publish(base):
    with open("out/post.json") as f:
        post = json.load(f)
    url = base.rstrip("/") + "/" + post["file"]
    wait_public(url)
    me = call("GET", f"{API}/me", params={"fields": "user_id,username"})
    box = call("POST", f"{API}/{me['user_id']}/media", data={
        "media_type": "REELS", "video_url": url, "caption": post["caption"],
        "share_to_feed": "true", "is_ai_generated": "true"})["id"]
    for _ in range(60):
        s = call("GET", f"{API}/{box}", params={"fields": "status_code,status"})
        if s["status_code"] == "FINISHED":
            break
        if s["status_code"] in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram could not process the video: {s.get('status')}")
        time.sleep(POLL)
    else:
        raise RuntimeError("Instagram took too long to process the video")
    try:
        call("POST", f"{API}/{me['user_id']}/media_publish", data={"creation_id": box})
    except (RuntimeError, requests.RequestException):
        # The post may have gone out even if the reply was lost. Never send it twice.
        time.sleep(POLL)
        if call("GET", f"{API}/{box}", params={"fields": "status_code"})["status_code"] != "PUBLISHED":
            raise
    print("Posted to @" + me["username"])


def renew():
    r = requests.get(f"{HOST}/refresh_access_token", timeout=60,
                     params={"grant_type": "ig_refresh_token", "access_token": os.environ["IG_ACCESS_TOKEN"]})
    if not r.ok:
        sys.exit(f"Token renewal failed with status {r.status_code}")
    sys.stdout.write(r.json()["access_token"])


if __name__ == "__main__":
    publish(sys.argv[2]) if sys.argv[1] == "publish" else renew()

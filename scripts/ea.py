"""Shared EA match conversion for scripts/collect.py."""

from curl_cffi import requests
from fc_clubs_api import FC27API
from fc_clubs_api._http import build_url
from fc_clubs_api.assets import crest_url_candidates
from fc_clubs_api.events import decode_events
from fc_clubs_api.exceptions import FC27ConnectionError, FC27HTTPError, FC27ResponseError

CLUB_ID = "654106"
PLATFORM = "common-gen5"
MATCH_TYPES = {"leagueMatch": "Lig", "playoffMatch": "Playoff", "friendlyMatch": "Hazırlık"}

INT_FIELDS = {
    "goals": "goals", "assists": "assists", "shots": "shots", "passattempts": "passAtt",
    "passesmade": "passMade", "tackleattempts": "tklAtt", "tacklesmade": "tklMade",
    "mom": "mom", "redcards": "red", "saves": "saves", "secondsPlayed": "sec",
}


class BrowserAPI(FC27API):
    """FC27API over curl_cffi: Akamai blocks Python's TLS fingerprint with 403 since 2026-11-28."""

    def get_json(self, endpoint, params=None):
        url = build_url(endpoint, {"platform": self.platform, **(params or {})})
        try:
            resp = requests.get(url, impersonate="chrome", timeout=self.timeout,
                                headers={"referer": "https://proclubs.ea.com/", "sec-fetch-site": "same-origin"})
        except requests.RequestsError as error:
            raise FC27ConnectionError(f"Could not reach EA ({error}) for {url}", url) from None
        if resp.status_code >= 400:
            raise FC27HTTPError(resp.status_code, url)
        try:
            data = resp.json()
        except ValueError:
            raise FC27ResponseError(f"EA did not send JSON for {url}", url) from None
        return [] if data is None else data


def crests(details, team=None):
    kit = details.get("customKit", {})
    return crest_url_candidates(
        team=team,
        team_id=details.get("teamId"),
        crest_asset_id=kit.get("crestAssetId"),
        selected_kit_type=kit.get("selectedKitType"),
    )


def player(raw):
    row = {"name": raw.get("playername", "?"), "pos": raw.get("pos", ""), "arch": raw.get("archetypeid", ""),
           "rating": float(raw.get("rating") or 0)}
    for src, dst in INT_FIELDS.items():
        row[dst] = int(float(raw.get(src) or 0))
    row["ev"] = {k: v for k, v in decode_events(raw).items() if v}
    return row


def convert(m, match_type=None):
    clubs = m["clubs"]
    if CLUB_ID not in clubs or len(clubs) < 2:
        return None
    opp_id = next(c for c in clubs if c != CLUB_ID)
    us, them = clubs[CLUB_ID], clubs[opp_id]
    opp_details = them.get("details") or {}
    return {
        "id": m["matchId"],
        "ts": int(m["timestamp"]),
        "type": MATCH_TYPES.get(match_type or m.get("_matchType"), "Lig"),
        "gf": int(us.get("goals") or 0),
        "ga": int(them.get("goals") or 0),
        "dnf": "1" in (us.get("winnerByDnf"), them.get("winnerByDnf")),
        "opp": {"id": opp_id, "name": opp_details.get("name", "?"), "crest": crests(opp_details, them.get("TEAM"))},
        "us": [player(p) for p in m["players"].get(CLUB_ID, {}).values()],
        "them": [player(p) for p in m["players"].get(opp_id, {}).values()],
    }

import json
import sys

from curl_cffi import requests

sys.stdout.reconfigure(encoding="utf-8")

session = requests.Session(impersonate="chrome")
HEADERS = {
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9,ar;q=0.8",
    "Origin": "https://www.sofascore.com",
    "Referer": "https://www.sofascore.com/",
    "Sec-Fetch-Dest": "empty",
    "Sec-Fetch-Mode": "cors",
    "Sec-Fetch-Site": "same-origin",
}


def get_sofa(path: str) -> dict:
    url = f"https://www.sofascore.com/api/v1/{path.lstrip('/')}"
    r = session.get(url, headers=HEADERS, timeout=15)
    r.raise_for_status()
    return r.json()


try:
    # 1. زيارة الصفحة الرئيسية أولاً للحصول على كوكيز الجلسة
    session.get("https://www.sofascore.com/", timeout=15)

    # 2. جلب بيانات فريق واحد بالكامل (Mainz 05 = 2556) + كل لاعبيه
    team_details = get_sofa("team/2556")
    team_squad = get_sofa("team/2556/players")

    # 3. جلب بيانات لاعب واحد بالكامل (Mohamed Salah = 159665)
    player_details = get_sofa("player/159665")

    full_data = {
        "source": "sofascore",
        "team_logo_url": "https://api.sofascore.com/api/v1/team/2556/image",
        "team_details": team_details,
        "team_squad": team_squad,
        "player_photo_url": "https://api.sofascore.com/api/v1/player/159665/image",
        "player_details": player_details,
    }
    with open("sofascore_sample.json", "w", encoding="utf-8") as f:
        json.dump(full_data, f, ensure_ascii=False, indent=2)

    tm = team_details.get("team", {})
    pl = player_details.get("player", {})
    players_list = team_squad.get("players", [])

    print("✔ نجح الاتصال بـ SofaScore!")
    print(f"الفريق: {tm.get('name')} | المدرب: {(tm.get('manager') or {}).get('name')} | الملعب: {(tm.get('venue') or {}).get('name')}")
    print(f"عدد اللاعبين: {len(players_list)}")
    for item in players_list[:5]:
        p = item.get("player", {})
        print(f"  - #{p.get('jerseyNumber', '-')} {p.get('name')} ({p.get('position')}) -> https://api.sofascore.com/api/v1/player/{p.get('id')}/image")

    print(f"\nاللاعب: {pl.get('name')} | النادي: {(pl.get('team') or {}).get('name')} | القميص: #{pl.get('jerseyNumber')} | الطول: {pl.get('height')} سم")
    print("تم حفظ كل البيانات الخام في: sofascore_sample.json")

except Exception as e:
    print(f"⚠ SofaScore حظر الطلب ({e}) — جاري التجربة على LiveScore + ESPN المفتوحين بدون حظر...\n")
    ls_live = requests.get("https://prod-public-api.livescore.com/v1/api/app/live/soccer/0.00?MD=1", timeout=15).json()
    espn_roster = requests.get("https://site.api.espn.com/apis/site/v2/sports/soccer/eng.1/teams/364/roster", timeout=15).json()

    fallback_data = {"livescore_live": ls_live, "espn_liverpool_roster": espn_roster}
    with open("free_sports_sample.json", "w", encoding="utf-8") as f:
        json.dump(fallback_data, f, ensure_ascii=False, indent=2)

    athletes = espn_roster.get("athletes", [])
    print(f"✔ نجح LiveScore + ESPN! تم جلب {len(athletes)} لاعب لليفربول:")
    for a in athletes[:5]:
        print(f"  - #{a.get('jersey', '-')} {a.get('displayName')} -> {(a.get('headshot') or {}).get('href', 'بدون صورة')}")
    print("تم حفظ البيانات في: free_sports_sample.json")
"""Management command: seed realistic demo data + 5 providers + 10 default SyncJobs."""

from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.leagues.models import League, Season, Standing
from apps.matches.models import LineupPlayer, Match, MatchEvent
from apps.matches.services.event_service import apply_event
from apps.matches.services.lineup_service import save_lineup
from apps.players.models import Player
from apps.sync.models import PendingMapping, ProviderConfig, SyncJob
from apps.teams.models import Team, Venue


class Command(BaseCommand):
    help = "Seed demo sports data, 5 providers, 10 default SyncJobs, and demo superuser."

    @transaction.atomic
    def handle(self, *args, **options) -> None:
        user_model = get_user_model()
        if not user_model.objects.filter(username="admin").exists():
            user_model.objects.create_superuser("admin", "admin@hazazisport.com", "Hazazi@2026")

        self._seed_providers_and_jobs()
        leagues_map = self._seed_leagues()
        teams_map = self._seed_teams()
        players_map = self._seed_players(teams_map)
        self._seed_standings(leagues_map, teams_map)
        self._seed_matches(leagues_map, teams_map, players_map)
        self._seed_pending_mapping(teams_map)
        self.stdout.write(self.style.SUCCESS("Seeded Hazazi Sport demo data successfully!"))

    def _seed_providers_and_jobs(self) -> None:
        providers = [
            ("thesportsdb", "TheSportsDB", True),
            ("football_data", "Football-Data.org", True),
            ("espn", "ESPN Public", True),
            ("api_football", "API-Football v3", True),
            ("sportmonks", "Sportmonks v3", True),
        ]
        for key, label, enabled in providers:
            ProviderConfig.objects.get_or_create(
                provider=key, defaults={"display_name": label, "is_enabled": enabled}
            )

        jobs = [
            ("tsdb_teams_venues", "جلب الأندية والملاعب", "thesportsdb", "fetch_teams", True, 1209600),
            ("tsdb_players_photos", "جلب اللاعبين وصورهم", "thesportsdb", "fetch_players", True, 1209600),
            ("fd_major_matches", "مباريات البطولات الـ 12 الكبرى", "football_data", "fetch_fixtures", True, 600),
            ("fd_standings", "جداول الترتيب الكبرى", "football_data", "fetch_standings", True, 3600),
            ("espn_arab_matches", "مباريات الدوريات العربية", "espn", "fetch_fixtures", True, 60),
            ("af_daily_fixtures", "مباريات اليوم لكل العالم", "api_football", "fetch_fixtures", True, 86400),
            ("af_featured_lineups", "التشكيلات للمباريات المميّزة", "api_football", "fetch_lineups", True, 600),
            ("af_live_events", "الأحداث المباشرة والتبديلات", "api_football", "fetch_events", True, 180),
            ("sm_plan_sync", "دوريات ومباريات وترتيب Sportmonks", "sportmonks", "fetch_fixtures", False, 3600),
            ("sm_lineups_events", "تشكيلات وأحداث Sportmonks", "sportmonks", "fetch_lineups", False, 600),
        ]
        for key, name_ar, prov, task, enabled, interval in jobs:
            SyncJob.objects.get_or_create(
                key=key,
                defaults={"name_ar": name_ar, "provider": prov, "task": task, "is_enabled": enabled, "interval_seconds": interval},
            )

    def _seed_leagues(self) -> dict[str, tuple[League, Season]]:
        specs = [
            ("saudi-pro", "Saudi Pro League", "دوري روشن السعودي", "SA", "espn"),
            ("egypt-pl", "Egyptian Premier League", "الدوري المصري الممتاز", "EG", "espn"),
            ("epl", "Premier League", "الدوري الإنجليزي الممتاز", "GB", "football_data"),
            ("laliga", "La Liga", "الدوري الإسباني", "ES", "football_data"),
        ]
        out = {}
        for slug, en, ar, country, src in specs:
            lg, _ = League.objects.get_or_create(
                slug=slug,
                defaults={"name": en, "name_ar": ar, "country": country, "source": src, "is_featured": True},
            )
            season, _ = Season.objects.get_or_create(league=lg, label="2026/27", defaults={"is_current": True})
            out[slug] = (lg, season)
        return out

    def _seed_teams(self) -> dict[str, Team]:
        specs = [
            ("hilal", "Al Hilal", "الهلال", "HIL", "SA", "#1D4ED8", "Kingdom Arena", "جورجي جيسوس", 1957),
            ("nassr", "Al Nassr", "النصر", "NAS", "SA", "#EAB308", "Al-Awwal Park", "ستيفانو بيولي", 1955),
            ("ittihad", "Al Ittihad", "الاتحاد", "ITT", "SA", "#D97706", "King Abdullah Sports City", "لوران بلان", 1927),
            ("ahli-sa", "Al Ahli", "الأهلي السعودي", "AHL", "SA", "#059669", "Alinma Stadium", "ماتياس يايسله", 1937),
            ("ahly-eg", "Al Ahly SC", "الأهلي المصري", "ASC", "EG", "#DC2626", "Cairo International Stadium", "مارسيل كولر", 1907),
            ("zamalek", "Zamalek SC", "الزمالك", "ZSC", "EG", "#E11D48", "Cairo International Stadium", "جوزيه بيسيرو", 1911),
            ("liverpool", "Liverpool FC", "ليفربول", "LIV", "GB", "#C8102E", "Anfield", "أرني سلوت", 1892),
            ("mancity", "Manchester City", "مانشستر سيتي", "MCI", "GB", "#38BDF8", "Etihad Stadium", "بيب غوارديولا", 1880),
            ("realmadrid", "Real Madrid", "ريال مدريد", "RMA", "ES", "#4F46E5", "Santiago Bernabéu", "كارلو أنشيلوتي", 1902),
            ("barcelona", "FC Barcelona", "برشلونة", "BAR", "ES", "#A50044", "Spotify Camp Nou", "هانز فليك", 1899),
        ]
        out = {}
        for slug, en, ar, short, country, color, stad, coach, founded in specs:
            venue, _ = Venue.objects.get_or_create(name=stad, defaults={"country": country, "capacity": 55000})
            team, _ = Team.objects.get_or_create(
                slug=slug,
                defaults={
                    "name": en, "name_ar": ar, "short_name": short, "country": country,
                    "colors": [color], "venue": venue, "coach_name": coach, "founded": founded,
                    "source": "thesportsdb", "is_featured": slug in ("hilal", "ahly-eg", "liverpool", "realmadrid"),
                },
            )
            out[slug] = team
        return out

    def _seed_players(self, teams: dict[str, Team]) -> dict[str, Player]:
        specs = [
            ("bounou", "Yassine Bounou", "ياسين بونو", "hilal", "GK", 37, "MA", date(1991, 4, 5)),
            ("koulibaly", "Kalidou Koulibaly", "كاليدو كوليبالي", "hilal", "DF", 3, "SN", date(1991, 6, 20)),
            ("bulayhi", "Ali Al-Bulayhi", "علي البليهي", "hilal", "DF", 5, "SA", date(1989, 11, 21)),
            ("neves", "Ruben Neves", "روبن نيفيز", "hilal", "MF", 8, "PT", date(1997, 3, 13)),
            ("savic", "Sergej Milinkovic-Savic", "سافيتش", "hilal", "MF", 22, "RS", date(1995, 2, 27)),
            ("salem", "Salem Al-Dawsari", "سالم الدوسري", "hilal", "FW", 29, "SA", date(1991, 8, 19)),
            ("mitrovic", "Aleksandar Mitrovic", "ميتروفيتش", "hilal", "FW", 9, "RS", date(1994, 9, 16)),
            ("kanno", "Mohamed Kanno", "محمد كنو", "hilal", "MF", 28, "SA", date(1994, 9, 22)),
            ("nasser", "Nasser Al-Dawsari", "ناصر الدوسري", "hilal", "MF", 16, "SA", date(1998, 12, 19)),
            ("ronaldo", "Cristiano Ronaldo", "كريستيانو رونالدو", "nassr", "FW", 7, "PT", date(1985, 2, 5)),
            ("mane", "Sadio Mane", "ساديو ماني", "nassr", "FW", 10, "SN", date(1992, 4, 10)),
            ("salah", "Mohamed Salah", "محمد صلاح", "liverpool", "FW", 11, "EG", date(1992, 6, 15)),
            ("ashour", "Emam Ashour", "إمام عاشور", "ahly-eg", "MF", 22, "EG", date(1998, 2, 20)),
            ("zizo", "Ahmed Sayed Zizo", "أحمد سيد زيزو", "zamalek", "FW", 25, "EG", date(1996, 1, 10)),
            ("mbappe", "Kylian Mbappe", "كيليان مبابي", "realmadrid", "FW", 9, "FR", date(1998, 12, 20)),
            ("yamal", "Lamine Yamal", "لامين يامال", "barcelona", "FW", 19, "ES", date(2007, 7, 13)),
        ]
        out = {}
        for key, en, ar, tslug, pos, num, nat, bdate in specs:
            p, _ = Player.objects.get_or_create(
                name=en,
                team=teams[tslug],
                defaults={
                    "name_ar": ar, "position": pos, "shirt_number": num,
                    "nationality": nat, "birth_date": bdate, "height": "182 cm", "weight": "76 kg",
                    "source": "thesportsdb",
                },
            )
            out[key] = p
        return out

    def _seed_standings(self, leagues: dict, teams: dict) -> None:
        _, sa_season = leagues["saudi-pro"]
        sa_rows = [
            ("hilal", 1, 22, 18, 3, 1, 58, 16, 57, "WWDWW", "ucl"),
            ("ittihad", 2, 22, 16, 4, 2, 49, 20, 52, "WWLWW", "ucl"),
            ("nassr", 3, 22, 14, 5, 3, 47, 22, 47, "WDWLW", "uel"),
            ("ahli-sa", 4, 22, 13, 4, 5, 41, 25, 43, "WWDDL", "uel"),
        ]
        for slug, rk, pl, w, d, lo, gf, ga, pts, fm, zn in sa_rows:
            Standing.objects.get_or_create(
                season=sa_season,
                team=teams[slug],
                defaults={"rank": rk, "played": pl, "won": w, "drawn": d, "lost": lo, "goals_for": gf, "goals_against": ga, "goal_diff": gf - ga, "points": pts, "form": fm, "zone": zn, "source": "espn"},
            )

    def _seed_matches(self, leagues: dict, teams: dict, players: dict) -> None:
        now = timezone.now()
        sa_lg, sa_se = leagues["saudi-pro"]
        eg_lg, eg_se = leagues["egypt-pl"]
        epl_lg, epl_se = leagues["epl"]
        ll_lg, ll_se = leagues["laliga"]

        derby, created = Match.objects.get_or_create(
            league=sa_lg, home_team=teams["hilal"], away_team=teams["nassr"],
            defaults={
                "season": sa_se, "round": "الجولة 14", "kickoff_at": now - timedelta(minutes=70),
                "status": Match.StatusChoices.LIVE, "minute": 74, "home_score": 2, "away_score": 1,
                "venue": teams["hilal"].venue, "referee": "سلمان الفهد", "is_featured": True,
                "source": "api_football",
                "stats": [
                    {"label": "الاستحواذ %", "home": 57, "away": 43},
                    {"label": "التسديدات على المرمى", "home": 7, "away": 4},
                    {"label": "الركنيات", "home": 8, "away": 3},
                ],
            },
        )
        if created:
            save_lineup(
                derby, teams["hilal"], "4-3-3", "جورجي جيسوس",
                [
                    {"player": players["bounou"], "shirt_number": 37, "position": "GK", "role": LineupPlayer.RoleChoices.STARTER, "grid_row": 1, "grid_col": 3},
                    {"player": players["koulibaly"], "shirt_number": 3, "position": "DF", "role": LineupPlayer.RoleChoices.STARTER, "grid_row": 2, "grid_col": 2},
                    {"player": players["bulayhi"], "shirt_number": 5, "position": "DF", "role": LineupPlayer.RoleChoices.STARTER, "grid_row": 2, "grid_col": 4},
                    {"player": players["neves"], "shirt_number": 8, "position": "MF", "role": LineupPlayer.RoleChoices.STARTER, "grid_row": 3, "grid_col": 2},
                    {"player": players["savic"], "shirt_number": 22, "position": "MF", "role": LineupPlayer.RoleChoices.STARTER, "grid_row": 3, "grid_col": 3},
                    {"player": players["kanno"], "shirt_number": 28, "position": "MF", "role": LineupPlayer.RoleChoices.STARTER, "grid_row": 3, "grid_col": 4},
                    {"player": players["salem"], "shirt_number": 29, "position": "FW", "role": LineupPlayer.RoleChoices.STARTER, "grid_row": 5, "grid_col": 2},
                    {"player": players["mitrovic"], "shirt_number": 9, "position": "FW", "role": LineupPlayer.RoleChoices.STARTER, "grid_row": 5, "grid_col": 3},
                    {"player": players["nasser"], "shirt_number": 16, "position": "MF", "role": LineupPlayer.RoleChoices.BENCH},
                ],
            )
            apply_event(derby, {"minute": 18, "type": MatchEvent.EventType.GOAL, "team": teams["hilal"], "player": players["savic"], "related_player": players["neves"], "detail": "رأسية متقنة", "source_event_key": "demo:derby:18:goal"})
            apply_event(derby, {"minute": 41, "type": MatchEvent.EventType.GOAL, "team": teams["nassr"], "player": players["ronaldo"], "related_player": players["mane"], "detail": "تسديدة قوية", "source_event_key": "demo:derby:41:goal"})
            apply_event(derby, {"minute": 63, "type": MatchEvent.EventType.SUBST, "team": teams["hilal"], "player": players["kanno"], "related_player": players["nasser"], "detail": "تبديل تكتيكي", "source_event_key": "demo:derby:63:subst"})

        extras = [
            (eg_lg, eg_se, "ahly-eg", "zamalek", now - timedelta(minutes=50), Match.StatusChoices.LIVE, 54, 1, 1, "espn", True),
            (epl_lg, epl_se, "liverpool", "mancity", now + timedelta(hours=3), Match.StatusChoices.SCHEDULED, None, None, None, "football_data", True),
            (ll_lg, ll_se, "realmadrid", "barcelona", now + timedelta(days=1), Match.StatusChoices.SCHEDULED, None, None, None, "sportmonks", True),
            (sa_lg, sa_se, "ittihad", "ahli-sa", now - timedelta(days=1), Match.StatusChoices.FINISHED, 90, 2, 0, "espn", False),
        ]
        for lg, se, h, a, ko, st, mn, hs, as_, src, feat in extras:
            Match.objects.get_or_create(
                league=lg, home_team=teams[h], away_team=teams[a],
                defaults={"season": se, "kickoff_at": ko, "status": st, "minute": mn, "home_score": hs, "away_score": as_, "venue": teams[h].venue, "source": src, "is_featured": feat},
            )

    def _seed_pending_mapping(self, teams: dict[str, Team]) -> None:
        PendingMapping.objects.get_or_create(
            entity_type="team",
            provider="sportmonks",
            external_id="sm-99881",
            defaults={
                "payload": {"name": "Al Hilal Riyadh", "country": "SA", "short_name": "HIL"},
                "candidates": [{"id": teams["hilal"].pk, "name": str(teams["hilal"]), "score": 81.5}],
                "best_score": 81.5,
                "status": PendingMapping.StatusChoices.PENDING,
            },
        )

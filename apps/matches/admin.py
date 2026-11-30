from django.contrib import admin

from apps.matches.models import Lineup, LineupChange, LineupPlayer, Match, MatchEvent

admin.site.register(Match)
admin.site.register(Lineup)
admin.site.register(LineupPlayer)
admin.site.register(LineupChange)
admin.site.register(MatchEvent)

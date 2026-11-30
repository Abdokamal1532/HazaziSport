from django.contrib import admin

from apps.teams.models import Team, Venue

admin.site.register(Venue)
admin.site.register(Team)

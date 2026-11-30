from django.contrib import admin

from apps.leagues.models import League, Season, Standing

admin.site.register(League)
admin.site.register(Season)
admin.site.register(Standing)

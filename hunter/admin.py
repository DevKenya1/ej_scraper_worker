from django.contrib import admin
from .models import Job, Lead, ScrapeRun

admin.site.register(Lead)
admin.site.register(Job)
admin.site.register(ScrapeRun)

from django.urls import path
from . import api

urlpatterns = [
    path("health/", api.health),
    path("stats/", api.stats),
    path("leads/", api.leads_list),
    path("leads/<int:pk>/", api.lead_update),
    path("leads/<int:pk>/pitch/", api.lead_pitch),
    path("jobs/", api.jobs_list),
    path("jobs/<int:pk>/", api.job_update),
    path("jobs/<int:pk>/proposal/", api.job_proposal),
    path("run/", api.run_now),
]

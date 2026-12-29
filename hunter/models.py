from django.db import models


class Lead(models.Model):
    class Status(models.TextChoices):
        NEW = "new", "New"
        CONTACTED = "contacted", "Contacted"
        REPLIED = "replied", "Replied"
        WON = "won", "Won"
        SKIPPED = "skipped", "Skipped"
        OPTED_OUT = "opted_out", "Opted out"

    class Source(models.TextChoices):
        OSM = "osm", "OpenStreetMap"
        MANUAL = "manual", "Manual"
        TIKTOK = "tiktok", "TikTok"
        INSTAGRAM = "instagram", "Instagram"
        FACEBOOK = "facebook", "Facebook"
        ONLINE = "online", "Online"
        REFERRAL = "referral", "Referral"
        HACKERNEWS = "hackernews", "Hacker News"
        REDDIT = "reddit", "Reddit"

    class Offer(models.TextChoices):
        WEBSITE = "website", "Website"
        CONSULTING = "consulting", "Consulting"
        SECURITY = "security", "Security"
        AI = "ai", "AI"

    source = models.CharField(max_length=40, choices=Source.choices, default=Source.OSM)
    source_id = models.CharField(max_length=60)
    name = models.CharField(max_length=200)
    category = models.CharField(max_length=80, blank=True)
    area = models.CharField(max_length=120, blank=True)
    address = models.CharField(max_length=300, blank=True)
    phone = models.CharField(max_length=40, blank=True)       # normalised 2547XXXXXXXX when possible
    email = models.CharField(max_length=200, blank=True)
    website = models.CharField(max_length=300, blank=True)     # empty = no website = good lead
    lat = models.FloatField(null=True, blank=True)
    lon = models.FloatField(null=True, blank=True)
    score = models.PositiveSmallIntegerField(default=0)
    pitch = models.TextField(blank=True)                        # drafted message, never auto-sent
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.NEW)
    notes = models.TextField(blank=True)
    description = models.TextField(blank=True)                  # what the business does or needs
    offer = models.CharField(max_length=20, choices=Offer.choices, default=Offer.WEBSITE)
    url = models.CharField(max_length=500, blank=True)          # post or profile where we found them
    first_seen = models.DateTimeField(auto_now_add=True)
    last_seen = models.DateTimeField(auto_now=True)
    digest_sent = models.BooleanField(default=False)

    class Meta:
        unique_together = ("source", "source_id")
        ordering = ["-score", "-first_seen"]

    def __str__(self):
        return f"{self.name} ({self.category})"


class Job(models.Model):
    class Status(models.TextChoices):
        NEW = "new", "New"
        SAVED = "saved", "Saved"
        APPLIED = "applied", "Applied"
        SKIPPED = "skipped", "Skipped"

    class EmploymentType(models.TextChoices):
        FULL_TIME = "full_time", "Full time"
        PART_TIME = "part_time", "Part time"

    class Kind(models.TextChoices):
        EMPLOYMENT = "employment", "Employment"
        CONTRACT = "contract", "Contract"

    source = models.CharField(max_length=40)
    url = models.CharField(max_length=500, unique=True)
    title = models.CharField(max_length=250)
    company = models.CharField(max_length=200, blank=True)
    location = models.CharField(max_length=200, blank=True)
    tags = models.CharField(max_length=300, blank=True)
    salary = models.CharField(max_length=120, blank=True)
    posted_at = models.DateTimeField(null=True, blank=True)
    score = models.PositiveSmallIntegerField(default=0)
    summary = models.TextField(blank=True)
    employment_type = models.CharField(max_length=12, choices=EmploymentType.choices, blank=True)
    flexible = models.BooleanField(default=False)
    kind = models.CharField(max_length=12, choices=Kind.choices, default=Kind.EMPLOYMENT)
    proposal = models.TextField(blank=True)                     # drafted reply, never auto-sent
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.NEW)
    first_seen = models.DateTimeField(auto_now_add=True)
    digest_sent = models.BooleanField(default=False)

    class Meta:
        ordering = ["-score", "-first_seen"]

    def __str__(self):
        return f"{self.title} @ {self.company}"


class ScrapeRun(models.Model):
    task = models.CharField(max_length=30)
    started = models.DateTimeField(auto_now_add=True)
    new_items = models.PositiveIntegerField(default=0)
    ok = models.BooleanField(default=True)
    message = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["-started"]

from django.db import models
from django.db.models import Q
from django.utils.functional import cached_property
import uuid

class Project(models.Model):
    STATUS_CHOICES = [
        ('active', 'Active'),
        ('beta', 'Beta'),
        ('deprecated', 'Deprecated'),
    ]
    name = models.CharField(max_length=255)
    slug = models.SlugField(unique=True)
    description = models.TextField(blank=True)
    owner_team = models.CharField(max_length=255, blank=True, null=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='active')
    api_token = models.CharField(max_length=255, unique=True, blank=True, null=True)
    clients = models.ManyToManyField('Client', related_name='projects', blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        if not self.api_token:
            import secrets
            self.api_token = f"proj_{secrets.token_urlsafe(24)}"
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name

    @property
    def masked_token(self):
        if not self.api_token: return "—"
        return f"{self.api_token[:8]}••••••••{self.api_token[-4:]}"

    @property
    def api_key_count(self):
        return self.all_api_keys().count()

    def version_api_keys(self):
        return ApiKey.objects.filter(version__project=self).distinct()

    def linked_api_keys(self):
        # Return API keys linked to this project that are not owned by this project's versions.
        # This includes shared pool keys and external keys linked from other projects.
        return self.api_keys.exclude(version__project=self).distinct()

    def all_api_keys(self):
        return ApiKey.objects.filter(
            Q(version__project=self) | Q(projects=self)
        ).distinct()

    @property
    def version_count(self):
        return self.versions.count()

class Version(models.Model):
    STATUS_CHOICES = [
        ('active', 'Active'),
        ('deprecated', 'Deprecated'),
        ('beta', 'Beta'),
    ]
    project = models.ForeignKey(Project, related_name='versions', on_delete=models.CASCADE)
    label = models.CharField(max_length=20)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='active')
    is_primary = models.BooleanField(default=False)
    release_notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        if self.is_primary:
            # Set all other versions of this project to NOT primary
            Version.objects.filter(project=self.project).exclude(pk=self.pk).update(is_primary=False)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.project.name} - {self.label} {'(Primary)' if self.is_primary else ''}"

class Config(models.Model):
    TYPE_CHOICES = [
        ('integer', 'Integer'),
        ('string', 'String'),
        ('boolean', 'Boolean'),
    ]
    version = models.ForeignKey(Version, related_name='configs', on_delete=models.CASCADE)
    group_name = models.CharField(max_length=100, blank=True, null=True, help_text="e.g. DATABASE, RABBITMQ")
    key = models.CharField(max_length=255)
    value = models.TextField()
    masked_value = models.CharField(max_length=255, null=True, blank=True)
    is_sensitive = models.BooleanField(default=False)
    type = models.CharField(max_length=20, choices=TYPE_CHOICES, default='string')
    description = models.TextField(blank=True)

    def __str__(self):
        return f"{self.key} ({self.version})"

class ApiKey(models.Model):
    ENVIRONMENT_CHOICES = [
        ('production', 'Production'),
        ('staging', 'Staging'),
        ('development', 'Development'),
    ]
    PLAN_CHOICES = [
        ('free', 'Free'),
        ('paid', 'Paid'),
    ]
    
    # Keep version for backward compatibility and specific version management
    version = models.ForeignKey(Version, related_name='api_keys', on_delete=models.CASCADE, null=True, blank=True)
    
    # Core fields
    service = models.CharField(max_length=100)
    key_name = models.CharField(max_length=255)
    key_value = models.TextField(blank=True)
    masked_value = models.CharField(max_length=255, null=True, blank=True)
    
    # Configuration
    environment = models.CharField(max_length=20, choices=ENVIRONMENT_CHOICES, default='production')
    status = models.CharField(max_length=20, default='active')
    plan = models.CharField(max_length=20, choices=PLAN_CHOICES, default='free')
    client_name = models.CharField(max_length=255, default='Internal')
    limit = models.CharField(max_length=100, default='Unlimited')
    notes = models.TextField(blank=True)
    
    # Enhanced project mapping - many-to-many relationship
    projects = models.ManyToManyField('Project', related_name='api_keys', blank=True)
    
    # Metadata
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.key_name} - {self.service}"

    @property
    def project_count(self):
        return self.projects.count()

    @property
    def primary_project(self):
        """Get the primary project (first one) for display purposes"""
        return self.projects.first()

    @property
    def project_names(self):
        """Get comma-separated list of project names"""
        return ", ".join([p.name for p in self.projects.all()])

    @cached_property
    def usage_projects(self):
        """
        Merge explicit many-to-many project mappings with the legacy
        version->project relationship so older keys still show their
        original project after being linked elsewhere.
        """
        project_map = {project.id: project for project in self.projects.all()}

        if self.version_id and self.version and self.version.project_id:
            project_map.setdefault(self.version.project.id, self.version.project)

        return sorted(project_map.values(), key=lambda p: (p.name or '').lower())

    @property
    def usage_project_count(self):
        return len(self.usage_projects)

    def save(self, *args, **kwargs):
        # Auto-generate masked value if key_value is provided
        if self.key_value and not self.masked_value:
            from .views import mask_secret
            self.masked_value = mask_secret(self.key_value)

        super().save(*args, **kwargs)

        # If version is specified, automatically add that version's project
        if self.version and not self.projects.exists():
            self.projects.add(self.version.project)

class Client(models.Model):
    STATUS_CHOICES = [
        ('active', 'Active'),
        ('suspended', 'Suspended'),
        ('inactive', 'Inactive'),
    ]
    name = models.CharField(max_length=255)
    email = models.EmailField()
    phone = models.CharField(max_length=20, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='active')
    token = models.CharField(max_length=255, unique=True, default=uuid.uuid4)
    request_limit = models.IntegerField(null=True, blank=True)
    requests_used = models.IntegerField(default=0)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name

class AuditLog(models.Model):
    SEVERITY_CHOICES = [
        ('info', 'Info'),
        ('warning', 'Warning'),
        ('danger', 'Danger'),
        ('success', 'Success'),
    ]
    action = models.CharField(max_length=50)     # created, updated, deleted
    entity = models.CharField(max_length=100)    # Config, ApiKey, Version, etc.
    detail = models.TextField()
    user = models.CharField(max_length=255)
    timestamp = models.DateTimeField(auto_now_add=True)
    severity = models.CharField(max_length=20, choices=SEVERITY_CHOICES, default='info')

    # ── Change Diff Fields ──────────────────────────────────────────────────
    project = models.ForeignKey(
        'Project', null=True, blank=True,
        on_delete=models.SET_NULL, related_name='activity_logs'
    )
    version = models.ForeignKey(
        'Version', null=True, blank=True,
        on_delete=models.SET_NULL, related_name='activity_logs'
    )
    # The config/apikey key name that changed (e.g. "DB_HOST")
    field_name  = models.CharField(max_length=255, blank=True, null=True)
    old_value   = models.TextField(blank=True, null=True)
    new_value   = models.TextField(blank=True, null=True)
    is_sensitive = models.BooleanField(default=False)  # mask in UI if True

    class Meta:
        ordering = ['-timestamp']

    def __str__(self):
        return f"{self.action} {self.entity} - {self.timestamp}"

    @property
    def has_diff(self):
        return self.old_value is not None or self.new_value is not None

    @property
    def masked_old(self):
        if self.is_sensitive and self.old_value:
            return '••••••••'
        return self.old_value or '—'

    @property
    def masked_new(self):
        if self.is_sensitive and self.new_value:
            v = self.new_value
            return f"{v[:4]}••••{v[-4:]}" if len(v) > 8 else '••••••••'
        return self.new_value or '—'

class ConfigTemplate(models.Model):
    name = models.CharField(max_length=100, unique=True)
    group_name = models.CharField(max_length=100, help_text="e.g. DATABASE, AWS, etc.")
    description = models.TextField(blank=True)
    fields_schema = models.JSONField(default=list, help_text="List of fields: [{'key': '...', 'label': '...', 'type': 'string|integer|boolean', 'default_value': '...', 'sensitive': true|false}]")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name

class SiteCredential(models.Model):
    CATEGORY_CHOICES = [
        ('ai', 'AI Services'),
        ('cloud', 'Cloud Services'),
        ('database', 'Database'),
        ('payment', 'Payment'),
        ('communication', 'Communication'),
        ('storage', 'Storage'),
        ('analytics', 'Analytics'),
        ('other', 'Other'),
    ]
    
    name = models.CharField(max_length=100, unique=True)
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, default='other')
    description = models.TextField(blank=True)
    service_name = models.CharField(max_length=100, help_text="e.g. OpenAI, Mistral AI, AWS S3")
    
    # NEW: Account & Subscription Details
    account_email = models.EmailField(blank=True, null=True, help_text="The email used to register for this service")
    account_password = models.TextField(blank=True, null=True, help_text="Encrypted password for the service account")
    subscription_plan = models.CharField(max_length=100, blank=True, null=True, help_text="e.g. Pro Plan, Pay-as-you-go")
    expiry_date = models.DateField(blank=True, null=True, help_text="Deadline/Expiry date for subscription renewal")
    notify_email = models.EmailField(blank=True, null=True, help_text="Optional: Email to receive deadline notifications")

    credential_key = models.CharField(max_length=255, help_text="e.g. API_KEY, SECRET_KEY", db_index=True)
    credential_value = models.TextField()  # Stored encrypted
    masked_value = models.CharField(max_length=255, null=True, blank=True)
    is_sensitive = models.BooleanField(default=True)
    environment = models.CharField(max_length=20, choices=ApiKey.ENVIRONMENT_CHOICES, default='production', db_index=True)
    status = models.CharField(max_length=20, default='active', db_index=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        # 1. Handle Masking for UI
        if self.is_sensitive and self.credential_value:
            from .views import mask_secret
            # Check if it's already masked (to avoid double processing)
            if not self.credential_value.startswith('sk-') and len(self.credential_value) > 30:
                pass # Already likely encrypted or processed
            self.masked_value = mask_secret(self.credential_value)
        else:
            self.masked_value = None

        # 2. Handle Encryption @ Rest (Production Level)
        from .utils import encrypt_value, decrypt_value
        # If it's already encrypted (starts with fernet prefix), don't re-encrypt
        # Note: Fernet strings typically start with 'gAAAA'
        if self.credential_value and not self.credential_value.startswith('gAAAA'):
            self.credential_value = encrypt_value(self.credential_value)
            
        if self.account_password and not self.account_password.startswith('gAAAA'):
            self.account_password = encrypt_value(self.account_password)

        super().save(*args, **kwargs)

    @property
    def decrypted_value(self):
        from .utils import decrypt_value
        return decrypt_value(self.credential_value)
        
    @property
    def decrypted_password(self):
        if not self.account_password:
            return ""
        from .utils import decrypt_value
        return decrypt_value(self.account_password)

    @property
    def masked_display(self):
        """
        Returns the persistent masked_value, or generates one if missing.
        Ensures a secure fallback if credential_value was somehow not masked on save.
        """
        if self.masked_value:
            return self.masked_value
        if self.credential_value:
            from .views import mask_secret
            return mask_secret(self.credential_value)
        return "No value"

    def __str__(self):
        return f"{self.service_name} - {self.name}"


class ProjectUsage(models.Model):
    """
    High-performance Atomic Counter model for Production Level API stats.
    Tracks total consumption per project/service without scanning AuditLogs.
    """
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name='usage_stats')
    service = models.CharField(max_length=100) # e.g. OpenAI, Mistral
    total_hits = models.BigIntegerField(default=0)
    last_hit_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('project', 'service')
        verbose_name_plural = "Project Usage Stats"

    def __str__(self):
        return f"{self.project.name} - {self.service}: {self.total_hits} hits"

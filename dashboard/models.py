from django.db import models
from django.db.models import Q
from django.utils.functional import cached_property
from django.contrib.auth.models import User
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
    external_id = models.CharField(max_length=255, blank=True, null=True, help_text="ID in external provider (OpenAI/Anthropic)")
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

    class Meta:
        unique_together = ('version', 'key')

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
    key_name = models.CharField(max_length=255, unique=True)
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
    
    # Security & Compliance
    rotation_duration_days = models.IntegerField(null=True, blank=True, help_text="Number of days before this key should be rotated")
    last_rotated_at = models.DateTimeField(auto_now_add=True, null=True, blank=True)
    alert_email = models.EmailField(blank=True, null=True, help_text="Email to notify for rotation alerts")
    last_rotation_alert_sent_at = models.DateTimeField(null=True, blank=True)
    
    @property
    def next_rotation_date(self):
        if not self.rotation_duration_days:
            return None
        from datetime import timedelta
        base_date = self.last_rotated_at or self.created_at
        return base_date + timedelta(days=self.rotation_duration_days)

    @property
    def rotation_days_remaining(self):
        next_date = self.next_rotation_date
        if not next_date:
            return None
        from django.utils import timezone
        diff = next_date - timezone.now()
        return diff.days

    @property
    def rotation_compliance_status(self):
        """
        Returns: 
        - 'healthy' ( > 15 days)
        - 'warning' ( <= 15 days)
        - 'overdue' ( <= 0 days)
        - 'none' (No duration set)
        """
        remaining = self.rotation_days_remaining
        if remaining is None:
            return 'none'
        if remaining <= 0:
            return 'overdue'
        if remaining <= 15:
            return 'warning'
        return 'healthy'
    
    @property
    def rotation_display_text(self):
        status = self.rotation_compliance_status
        if status == 'healthy':
            days = self.rotation_days_remaining
            return f"{days} DAYS LEFT" if days > 0 else "ROTATE TODAY"
        elif status == 'warning':
            return f"{self.rotation_days_remaining} DAYS LEFT"
        elif status == 'overdue':
            days = abs(self.rotation_days_remaining)
            return f"OVERDUE {days}D"
        return "N/A"
    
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
    total_cost = models.DecimalField(max_digits=15, decimal_places=6, default=0.00)
    last_hit_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('project', 'service')
        verbose_name_plural = "Project Usage Stats"

    def __str__(self):
        return f"{self.project.name} - {self.service}: {self.total_hits} hits"


class ProviderModelUsage(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name='model_usage')
    service = models.CharField(max_length=100) # e.g. OpenAI, Anthropic
    model_name = models.CharField(max_length=255) # e.g. claude-3-5-sonnet-20240620
    date = models.DateField(db_index=True)
    input_tokens = models.BigIntegerField(default=0)
    output_tokens = models.BigIntegerField(default=0)
    cost = models.DecimalField(max_digits=15, decimal_places=6, default=0.00)

    class Meta:
        unique_together = ('project', 'service', 'model_name', 'date')

    def __str__(self):
        return f"{self.project.name} - {self.service}: {self.model_name} on {self.date}"


class ProjectMember(models.Model):
    """
    Production-grade Role-Based Access Control (RBAC) for Project Members.
    
    - Manager / Team Lead: Full access to everything in the project.
    - Developer: Granular permissions granted by admin on invite.
    """
    ROLE_CHOICES = [
        ('manager',   'Manager'),
        ('team_lead', 'Team Lead'),
        ('developer', 'Developer'),
    ]

    project   = models.ForeignKey(Project, on_delete=models.CASCADE, related_name='members')
    user      = models.ForeignKey('auth.User', on_delete=models.CASCADE, related_name='project_memberships')
    role      = models.CharField(max_length=20, choices=ROLE_CHOICES, default='developer')
    invited_by = models.ForeignKey('auth.User', on_delete=models.SET_NULL, null=True, blank=True, related_name='invites_sent')
    joined_at  = models.DateTimeField(auto_now_add=True)

    # --- Granular Permissions (Developer-only, ignored for Manager/TL) ---
    can_add_edit_config  = models.BooleanField(default=False, verbose_name='Add / Edit Config Keys')
    can_view_config      = models.BooleanField(default=True,  verbose_name='View Config Keys (masked)')
    can_reveal_secrets   = models.BooleanField(default=False, verbose_name='Reveal Secret Values')
    can_view_hit_counts  = models.BooleanField(default=False, verbose_name='View API Hit Counts')
    can_view_audit_logs  = models.BooleanField(default=False, verbose_name='View Audit Logs')

    class Meta:
        unique_together = ('project', 'user')
        verbose_name = "Project Member"
        verbose_name_plural = "Project Members"

    def __str__(self):
        return f"{self.user.get_full_name() or self.user.username} — {self.get_role_display()} @ {self.project.name}"

    # ── Helper: does this member have full access? ─────────────────────────
    @property
    def is_privileged(self):
        """Managers and TLs have full access — no granular checks needed."""
        return self.role in ('manager', 'team_lead')

    def has_permission(self, perm: str) -> bool:
        """
        Check if this member holds a given permission.
        Privileged roles (Manager, TL) always return True.
        Developers are checked against their granted flags.
        """
        if self.is_privileged:
            return True
        return getattr(self, perm, False)

class DailyUsageMetric(models.Model):
    """
    Stores historical daily usage for charting and cost analysis.
    """
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name='daily_metrics')
    service = models.CharField(max_length=100) # e.g. OpenAI, Anthropic
    date = models.DateField(db_index=True)
    hits = models.BigIntegerField(default=0)
    input_tokens = models.BigIntegerField(default=0)
    output_tokens = models.BigIntegerField(default=0)
    cost = models.DecimalField(max_digits=15, decimal_places=6, default=0.00)
    
    class Meta:
        unique_together = ('project', 'service', 'date')
        ordering = ['-date']

    def __str__(self):
        return f"{self.project.name} - {self.service} ({self.date}): ${self.cost}"

# ==========================================
# ANTHROPIC ADMIN ANALYTICS MODELS
# ==========================================

class AnthropicOrganization(models.Model):
    name = models.CharField(max_length=255, default="Anthropic Org")
    total_users = models.IntegerField(default=0)
    total_api_keys = models.IntegerField(default=0)
    total_workspaces = models.IntegerField(default=0)
    total_input_tokens = models.BigIntegerField(default=0)
    total_output_tokens = models.BigIntegerField(default=0)
    total_web_searches = models.BigIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

class AnthropicUser(models.Model):
    user_id = models.CharField(max_length=255, unique=True)
    name = models.CharField(max_length=255, null=True, blank=True)
    email = models.CharField(max_length=255, null=True, blank=True)
    role = models.CharField(max_length=100, null=True, blank=True)
    added_date = models.DateTimeField(null=True, blank=True)

class AnthropicWorkspace(models.Model):
    workspace_id = models.CharField(max_length=255, unique=True)
    name = models.CharField(max_length=255)
    created_at = models.DateTimeField(null=True, blank=True)

class AnthropicAPIKey(models.Model):
    key_id = models.CharField(max_length=255, unique=True)
    name = models.CharField(max_length=255)
    status = models.CharField(max_length=50)
    created_by = models.ForeignKey(AnthropicUser, on_delete=models.SET_NULL, null=True, blank=True, related_name="api_keys")
    workspace = models.ForeignKey(AnthropicWorkspace, on_delete=models.SET_NULL, null=True, blank=True, related_name="api_keys")
    created_at = models.DateTimeField(null=True, blank=True)

class AnthropicUsageAnalytics(models.Model):
    date = models.DateField()
    api_key = models.ForeignKey(AnthropicAPIKey, on_delete=models.CASCADE, null=True, blank=True, related_name="usage")
    model = models.CharField(max_length=255)
    input_tokens = models.BigIntegerField(default=0)
    output_tokens = models.BigIntegerField(default=0)
    cache_read_tokens = models.BigIntegerField(default=0)
    cache_creation_tokens = models.BigIntegerField(default=0)
    web_search_requests = models.BigIntegerField(default=0)

    class Meta:
        unique_together = ('date', 'api_key', 'model')


class AnthropicRateLimit(models.Model):
    """Stores org-level rate limits fetched from /organizations/rate_limits."""
    model_tier = models.CharField(max_length=255, unique=True, help_text="e.g. claude-opus-4-5")
    requests_per_minute = models.IntegerField(default=0)
    tokens_per_minute = models.BigIntegerField(default=0)
    tokens_per_day = models.BigIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.model_tier}: {self.requests_per_minute} RPM / {self.tokens_per_minute} TPM"


class AnthropicCostReport(models.Model):
    """Stores ACTUAL billing cost from /organizations/cost_report (real $, not estimated)."""
    period_start = models.DateField()
    period_end = models.DateField()
    model = models.CharField(max_length=255)
    input_tokens = models.BigIntegerField(default=0)
    output_tokens = models.BigIntegerField(default=0)
    cache_read_tokens = models.BigIntegerField(default=0)
    cache_write_tokens = models.BigIntegerField(default=0)
    actual_cost = models.DecimalField(max_digits=15, decimal_places=6, default=0)
    currency = models.CharField(max_length=10, default='USD')
    synced_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('period_start', 'period_end', 'model')
        ordering = ['-period_start']

    def __str__(self):
        return f"{self.period_start}→{self.period_end} | {self.model} | ${self.actual_cost}"


class AnthropicClaudeCodeUsage(models.Model):
    """Stores Claude Code specific usage from /organizations/usage_report/claude_code."""
    date = models.DateField()
    api_key = models.ForeignKey(
        AnthropicAPIKey, on_delete=models.CASCADE,
        null=True, blank=True, related_name='claude_code_usage'
    )
    model = models.CharField(max_length=255)
    input_tokens = models.BigIntegerField(default=0)
    output_tokens = models.BigIntegerField(default=0)
    cache_read_tokens = models.BigIntegerField(default=0)
    cache_creation_tokens = models.BigIntegerField(default=0)

    class Meta:
        unique_together = ('date', 'api_key', 'model')
        ordering = ['-date']

    def __str__(self):
        return f"CC | {self.date} | {self.model}"


# ==========================================
# COST & ALERT SYSTEM MODELS
# ==========================================

class ModelPricing(models.Model):
    """Stores Anthropic published pricing per model family."""
    model_family = models.CharField(max_length=100, unique=True, help_text="e.g. claude-opus-4, claude-sonnet-4, claude-haiku-4")
    input_per_million = models.DecimalField(max_digits=10, decimal_places=4)
    output_per_million = models.DecimalField(max_digits=10, decimal_places=4)
    cache_write_per_million = models.DecimalField(max_digits=10, decimal_places=4, default=0)
    cache_read_per_million = models.DecimalField(max_digits=10, decimal_places=4, default=0)
    web_search_per_request = models.DecimalField(max_digits=10, decimal_places=6, default=0)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.model_family} (${self.input_per_million}/${self.output_per_million} per M)"


class DailyCostSummary(models.Model):
    """Stores calculated daily cost per model per API key."""
    date = models.DateField(db_index=True)
    model = models.CharField(max_length=255)
    api_key = models.ForeignKey(AnthropicAPIKey, on_delete=models.SET_NULL, null=True, blank=True, related_name='daily_costs')
    input_tokens = models.BigIntegerField(default=0)
    output_tokens = models.BigIntegerField(default=0)
    cache_read_tokens = models.BigIntegerField(default=0)
    cache_write_tokens = models.BigIntegerField(default=0)
    web_searches = models.BigIntegerField(default=0)
    input_cost = models.DecimalField(max_digits=15, decimal_places=6, default=0)
    output_cost = models.DecimalField(max_digits=15, decimal_places=6, default=0)
    cache_read_cost = models.DecimalField(max_digits=15, decimal_places=6, default=0)
    cache_write_cost = models.DecimalField(max_digits=15, decimal_places=6, default=0)
    web_search_cost = models.DecimalField(max_digits=15, decimal_places=6, default=0)
    total_cost = models.DecimalField(max_digits=15, decimal_places=6, default=0)

    class Meta:
        unique_together = ('date', 'model', 'api_key')
        ordering = ['-date']

    def __str__(self):
        return f"{self.date} | {self.model} | ${self.total_cost}"


class ApiKeyCostSummary(models.Model):
    """Monthly rollup cost per API key."""
    year_month = models.CharField(max_length=7, db_index=True, help_text="e.g. 2026-05")
    api_key = models.ForeignKey(AnthropicAPIKey, on_delete=models.SET_NULL, null=True, blank=True, related_name='monthly_costs')
    api_key_name = models.CharField(max_length=255, default='Unknown')
    total_input_tokens = models.BigIntegerField(default=0)
    total_output_tokens = models.BigIntegerField(default=0)
    total_cost = models.DecimalField(max_digits=15, decimal_places=6, default=0)

    class Meta:
        unique_together = ('year_month', 'api_key')
        ordering = ['-year_month', '-total_cost']

    def __str__(self):
        return f"{self.year_month} | {self.api_key_name} | ${self.total_cost}"


class ProviderSubscription(models.Model):
    """Manually configured budget/subscription info per provider."""
    PROVIDER_CHOICES = [
        ('anthropic', 'Anthropic'),
        ('openai', 'OpenAI'),
        ('mistral', 'Mistral AI'),
    ]
    provider_name = models.CharField(max_length=50, choices=PROVIDER_CHOICES)
    subscription_label = models.CharField(max_length=100, default="Primary", help_text="e.g. 'Development', 'Production Org'")
    monthly_budget = models.DecimalField(max_digits=12, decimal_places=2, help_text="USD monthly budget limit")
    
    class Meta:
        unique_together = ('provider_name', 'subscription_label')
    renewal_date = models.DateField(help_text="Next billing renewal date (admin-entered)", null=True, blank=True)
    warning_threshold_percent = models.IntegerField(default=80, help_text="% budget usage to trigger warning alert")
    critical_threshold_percent = models.IntegerField(default=95, help_text="% budget usage to trigger critical alert")
    alert_email = models.EmailField(help_text="Email address to receive alerts")
    is_active = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.get_provider_name_display()} — ${self.monthly_budget}/mo"

    @property
    def days_until_renewal(self):
        if not self.renewal_date:
            return None
        from django.utils import timezone
        delta = self.renewal_date - timezone.now().date()
        return delta.days


class UsageAlert(models.Model):
    """Records every alert fired by the alert system."""
    SEVERITY_CHOICES = [
        ('info', 'Info'),
        ('warning', 'Warning'),
        ('critical', 'Critical'),
    ]
    ALERT_TYPE_CHOICES = [
        ('budget_warning', 'Budget Warning'),
        ('budget_critical', 'Budget Critical'),
        ('budget_exceeded', 'Budget Exceeded'),
        ('renewal_reminder', 'Renewal Reminder'),
        ('usage_spike', 'Usage Spike'),
        ('opus_heavy_usage', 'Heavy Opus Usage'),
        ('key_abuse', 'API Key Abuse'),
        ('key_rotation_due', 'Key Rotation Due'),
    ]
    alert_type = models.CharField(max_length=50, choices=ALERT_TYPE_CHOICES)
    severity = models.CharField(max_length=20, choices=SEVERITY_CHOICES, default='warning')
    title = models.CharField(max_length=255)
    message = models.TextField()
    provider = models.CharField(max_length=50, default='anthropic')
    email_sent = models.BooleanField(default=False)
    email_sent_to = models.EmailField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"[{self.severity.upper()}] {self.title} — {self.created_at:%Y-%m-%d %H:%M}"


# ==========================================
# OPENAI SPECIFIC MODELS (Separated)
# ==========================================

class OpenAIOrganization(models.Model):
    name = models.CharField(max_length=255)
    org_id = models.CharField(max_length=255, unique=True)
    total_users = models.IntegerField(default=0)
    total_projects = models.IntegerField(default=0)
    total_cost_90d = models.DecimalField(max_digits=15, decimal_places=6, default=0)
    synced_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.name

class OpenAIProject(models.Model):
    project_id = models.CharField(max_length=255, unique=True)
    name = models.CharField(max_length=255)
    status = models.CharField(max_length=50, default='active')
    created_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return self.name

class OpenAIAPIKey(models.Model):
    key_id = models.CharField(max_length=255, unique=True)
    name = models.CharField(max_length=255, default='Unknown')
    redacted_value = models.CharField(max_length=255)
    project = models.ForeignKey(OpenAIProject, on_delete=models.CASCADE, related_name='api_keys', null=True, blank=True)
    created_at = models.DateTimeField(null=True, blank=True)
    last_used_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.name} ({self.redacted_value})"

class OpenAIUsageAnalytics(models.Model):
    date = models.DateField(db_index=True)
    project = models.ForeignKey(OpenAIProject, on_delete=models.CASCADE, related_name='usage', null=True, blank=True)
    model = models.CharField(max_length=255)
    num_requests = models.IntegerField(default=0)
    input_tokens = models.BigIntegerField(default=0)
    output_tokens = models.BigIntegerField(default=0)
    cached_tokens = models.BigIntegerField(default=0)
    audio_input_tokens = models.BigIntegerField(default=0)
    audio_output_tokens = models.BigIntegerField(default=0)
    
    class Meta:
        unique_together = ('date', 'project', 'model')
        ordering = ['-date']

class OpenAICostReport(models.Model):
    date = models.DateField(db_index=True)
    project = models.ForeignKey(OpenAIProject, on_delete=models.CASCADE, related_name='costs', null=True, blank=True)
    line_item = models.CharField(max_length=255)  # model name or feature
    cost = models.DecimalField(max_digits=15, decimal_places=6, default=0)
    
    class Meta:
        unique_together = ('date', 'project', 'line_item')
        ordering = ['-date']

class ApiKeyRotationHistory(models.Model):
    """
    Audit log for tracking every time an API key is rotated.
    """
    api_key = models.ForeignKey('ApiKey', related_name='rotation_history', on_delete=models.CASCADE)
    rotated_at = models.DateTimeField(auto_now_add=True)
    rotated_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    old_masked_value = models.CharField(max_length=255)
    new_masked_value = models.CharField(max_length=255)
    rotation_duration_days = models.IntegerField(null=True, blank=True)
    
    class Meta:
        verbose_name_plural = "API Key Rotation Histories"
        ordering = ['-rotated_at']

    def __str__(self):
        return f"{self.api_key.key_name} rotated on {self.rotated_at.strftime('%Y-%m-%d')}"

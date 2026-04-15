"""
dashboard/signals.py
─────────────────────────────────────────────────────────────────────
Auto-log every meaningful change to Config and ApiKey with full diff.
These signals fire on pre_save (to capture old value) and post_save /
post_delete so every developer action is transparently recorded.
"""

from django.db.models.signals import pre_save, post_save, post_delete
from django.dispatch import receiver
from .models import Config, ApiKey, AuditLog, Version


# ── Helpers ──────────────────────────────────────────────────────────

def _get_user():
    """
    Returns a display name for the actor.
    When RBAC is implemented this will pull from the request context.
    For now returns 'System' as a safe placeholder.
    """
    return "System"


def _log(action, entity, detail, project=None, version=None,
         field_name=None, old_value=None, new_value=None,
         is_sensitive=False, severity='info'):
    AuditLog.objects.create(
        action=action,
        entity=entity,
        detail=detail,
        user=_get_user(),
        project=project,
        version=version,
        field_name=field_name,
        old_value=old_value,
        new_value=new_value,
        is_sensitive=is_sensitive,
        severity=severity,
    )


# ── Config Signals ────────────────────────────────────────────────────

@receiver(pre_save, sender=Config)
def config_pre_save(sender, instance, **kwargs):
    """Capture the old value before the record is written."""
    if not instance.pk:
        return  # New record — nothing to diff
    try:
        old = Config.objects.get(pk=instance.pk)
        instance._old_value = old.value
        instance._old_key   = old.key
    except Config.DoesNotExist:
        instance._old_value = None
        instance._old_key   = None


@receiver(post_save, sender=Config)
def config_post_save(sender, instance, created, **kwargs):
    project = instance.version.project if instance.version else None
    version = instance.version

    if created:
        _log(
            action='created',
            entity='Config',
            detail=f"Added config key '{instance.key}' to {version}",
            project=project,
            version=version,
            field_name=instance.key,
            old_value=None,
            new_value=instance.value if not instance.is_sensitive else None,
            is_sensitive=instance.is_sensitive,
            severity='success',
        )
    else:
        old_val = getattr(instance, '_old_value', None)
        if old_val != instance.value:
            _log(
                action='updated',
                entity='Config',
                detail=f"Updated config '{instance.key}' in {version}",
                project=project,
                version=version,
                field_name=instance.key,
                old_value=old_val if not instance.is_sensitive else None,
                new_value=instance.value if not instance.is_sensitive else None,
                is_sensitive=instance.is_sensitive,
                severity='info',
            )


@receiver(post_delete, sender=Config)
def config_post_delete(sender, instance, **kwargs):
    project = instance.version.project if instance.version else None
    version = instance.version
    _log(
        action='deleted',
        entity='Config',
        detail=f"Deleted config key '{instance.key}' from {version}",
        project=project,
        version=version,
        field_name=instance.key,
        is_sensitive=instance.is_sensitive,
        severity='danger',
    )


# ── ApiKey Signals ────────────────────────────────────────────────────

@receiver(pre_save, sender=ApiKey)
def apikey_pre_save(sender, instance, **kwargs):
    """Capture old status/environment before record is written."""
    if not instance.pk:
        return
    try:
        old = ApiKey.objects.get(pk=instance.pk)
        instance._old_status      = old.status
        instance._old_environment = old.environment
        instance._old_key_value   = old.key_value
    except ApiKey.DoesNotExist:
        instance._old_status      = None
        instance._old_environment = None
        instance._old_key_value   = None


@receiver(post_save, sender=ApiKey)
def apikey_post_save(sender, instance, created, **kwargs):
    project = instance.version.project if instance.version else None
    version = instance.version

    if created:
        _log(
            action='created',
            entity='ApiKey',
            detail=f"Added API key '{instance.key_name}' ({instance.service}) to {version}",
            project=project,
            version=version,
            field_name=instance.key_name,
            is_sensitive=True,
            severity='success',
        )
    else:
        changes = []

        # Status change
        old_status = getattr(instance, '_old_status', None)
        if old_status and old_status != instance.status:
            changes.append(('status', old_status, instance.status, False))

        # Environment change
        old_env = getattr(instance, '_old_environment', None)
        if old_env and old_env != instance.environment:
            changes.append(('environment', old_env, instance.environment, False))

        # Key value change (sensitive)
        old_key = getattr(instance, '_old_key_value', None)
        if old_key and old_key != instance.key_value:
            changes.append(('key_value', old_key, instance.key_value, True))

        for field, old_v, new_v, sensitive in changes:
            _log(
                action='updated',
                entity='ApiKey',
                detail=f"Updated API key '{instance.key_name}' — {field} changed",
                project=project,
                version=version,
                field_name=f"{instance.key_name}.{field}",
                old_value=old_v if not sensitive else None,
                new_value=new_v if not sensitive else None,
                is_sensitive=sensitive,
                severity='info',
            )


@receiver(post_delete, sender=ApiKey)
def apikey_post_delete(sender, instance, **kwargs):
    project = instance.version.project if instance.version else None
    version = instance.version
    _log(
        action='deleted',
        entity='ApiKey',
        detail=f"Deleted API key '{instance.key_name}' ({instance.service}) from {version}",
        project=project,
        version=version,
        field_name=instance.key_name,
        is_sensitive=True,
        severity='danger',
    )

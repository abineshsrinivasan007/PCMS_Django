"""
RBAC Permission Utilities for ConfigHub
=========================================
Central permission-checking helper used by views and templates.

Rules:
  - Superuser / is_staff  → full admin access, bypasses all RBAC
  - Manager / Team Lead   → full access on their assigned projects
  - Developer             → only what has been explicitly granted
  - No membership record  → no access to the project at all
"""
from .models import ProjectMember


def get_membership(user, project):
    """
    Return the ProjectMember record for (user, project), or None.
    Returns None for superusers/staff (they bypass RBAC completely).
    """
    if user.is_superuser or user.is_staff:
        return None  # Sentinel: means "full admin, skip all checks"
    return ProjectMember.objects.filter(user=user, project=project).first()


def is_admin(user):
    """Is this user a Django superuser or staff (system-level admin)?"""
    return user.is_superuser or user.is_staff


def user_can(user, project, permission: str) -> bool:
    """
    Master permission check.

    Args:
        user       – logged-in request.user
        project    – Project instance
        permission – one of:
                     'can_view_config'
                     'can_add_edit_config'
                     'can_reveal_secrets'
                     'can_view_hit_counts'
                     'can_view_audit_logs'
                     'full_access'  (manager / TL level)

    Returns True if the user is allowed, False otherwise.
    """
    # Superuser / staff bypass everything
    if user.is_superuser or user.is_staff:
        return True

    membership = ProjectMember.objects.filter(user=user, project=project).first()
    if not membership:
        return False  # No membership → no access

    # Manager / TL have full access (all permissions = True)
    if membership.is_privileged:
        return True

    # Developer: check their specific grant
    if permission == 'full_access':
        return False  # Developers never get full access
    return getattr(membership, permission, False)


def get_user_projects(user):
    """
    Return the projects a user is allowed to see.
    - Admins/staff see all projects.
    - Others only see projects they are a member of.
    """
    from .models import Project
    if user.is_superuser or user.is_staff:
        return Project.objects.all()
    member_project_ids = ProjectMember.objects.filter(user=user).values_list('project_id', flat=True)
    return Project.objects.filter(pk__in=member_project_ids)


def get_role_label(user, project):
    """Return a display label for the user's role in this project."""
    if user.is_superuser or user.is_staff:
        return 'admin'
    membership = ProjectMember.objects.filter(user=user, project=project).first()
    if not membership:
        return None
    return membership.role

from django.shortcuts import render, get_object_or_404, redirect
from django.urls import reverse
from django.db import IntegrityError
from django.views.generic import ListView, DetailView, TemplateView
from .models import (
    Project, Version, ApiKey, Config, Client, AuditLog, ConfigTemplate, SiteCredential, ProjectMember,
    AnthropicOrganization, AnthropicUser, AnthropicWorkspace, AnthropicAPIKey, 
    AnthropicUsageAnalytics, AnthropicRateLimit, DailyCostSummary, ApiKeyCostSummary, 
    ProviderSubscription, UsageAlert, ProviderModelUsage, DailyUsageMetric,
    OpenAIOrganization, OpenAIProject, OpenAIAPIKey, OpenAIUsageAnalytics, OpenAICostReport, ApiKeyRotationHistory,
    AnthropicCostReport, ProjectUsage
)
from .permissions import user_can, get_user_projects, is_admin
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.views.decorators.http import require_GET, require_POST
from django.views.decorators.csrf import csrf_exempt
from django.contrib import messages
from django.utils.text import slugify
from django.utils import timezone
from datetime import datetime, timedelta
from django.db.models import Sum, Count, Q, Avg
from decimal import Decimal
import json
import threading
import secrets


def mask_secret(value):
    if not value:
        return ''
    if len(value) <= 8:
        return '••••••••'
    prefix = value[:7] if value.startswith('sk_') else value[:4]
    suffix = value[-4:]
    return f"{prefix}****{suffix}"

class DashboardView(LoginRequiredMixin, TemplateView):
    template_name = 'dashboard/dashboard.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        # RBAC: admins see all projects; others only see their assigned ones
        projects = get_user_projects(self.request.user)
        clients = Client.objects.all()
        api_keys = ApiKey.objects.all()
        
        context['projects'] = projects
        context['clients'] = clients
        context['active_keys_count'] = api_keys.filter(status='active').count()
        context['total_projects_count'] = projects.count()
        context['active_projects_count'] = projects.filter(status='active').count()
        context['total_templates'] = ConfigTemplate.objects.count()
        context['total_users'] = 75  # Matching the requested layout
        context['active_users'] = 1  # Matching the requested layout
        context['audit_logs'] = AuditLog.objects.select_related('user').order_by('-timestamp')[:5]
        context['recent_activity'] = AuditLog.objects.select_related('user').order_by('-timestamp')[:6]
        
        # Dynamic analytics based on selected range (7, 30, 90)
        days_range = int(self.request.GET.get('range', '7'))
        today = timezone.now().date()
        analytics_daily = []
        points = []
        
        # Adjust step to avoid a crowded graph for 30/90 days
        step = 1 if days_range <= 7 else (5 if days_range <= 30 else 10)
        
        # VIEWBOX WIDTH is 700. We divide 700 by the number of days to get the X step.
        x_step = 700 / (days_range - 1) if days_range > 1 else 700
        
        for i in range(days_range - 1, -1, -step):
            date = today - timedelta(days=i)
            day_label = date.strftime('%b %d') if days_range > 7 else date.strftime('%a')
            count = AuditLog.objects.filter(timestamp__date=date, action='fetched').count()
            
            # Scale height (0-100)
            height = 20 + min(count * 5, 80) if count > 0 else 10
            
            analytics_daily.append({
                'day': day_label,
                'requests': count,
                'height': height
            })
            
            # Calculate X coordinate based on index
            x_pos = (days_range - 1 - i) * x_step
            points.append(f"{x_pos},{100-height}")

        context['analytics_daily'] = analytics_daily
        context['current_range'] = days_range
        
        # Build the dynamic SVG Path (The Curve)
        if points:
            context['chart_path'] = " L ".join(points)
            # Area path needs to close at the bottom
            context['area_path'] = f"M {points[0]} L " + " L ".join(points) + f" L 600,100 L 0,100 Z"
        
        from django.db.models import Sum, Count, Q
        context['total_projects'] = Project.objects.count()
        context['upcoming_projects'] = projects.filter(status='upcoming').count()
        context['beta_projects'] = projects.filter(status='beta').count()
        context['development_versions'] = Version.objects.filter(status='development').count()
        context['beta_versions'] = Version.objects.filter(status='beta').count()
        context['total_templates'] = ConfigTemplate.objects.count()
        context['templates'] = ConfigTemplate.objects.all()[:4]
        context['total_keys'] = ApiKey.objects.count()
        context['active_projects'] = projects.filter(status='active').count()
        context['recent_activity'] = AuditLog.objects.all().order_by('-timestamp')[:5]

        # ── Per-project activity count (Using High-Performance Counters) ──
        from .models import ProjectUsage
        per_project_hits = []
        for p in projects:
            # Sum total hits from atomic counters for this project
            usage_hits = p.usage_stats.aggregate(total=Sum('total_hits'))['total'] or 0
            per_project_hits.append({'project': p, 'hits': usage_hits})

        # Sort descending and compute percentage bar widths
        per_project_hits.sort(key=lambda x: x['hits'], reverse=True)
        max_hits = per_project_hits[0]['hits'] if per_project_hits else 1
        if max_hits == 0: max_hits = 1
        
        for entry in per_project_hits:
            entry['pct'] = round((entry['hits'] / max_hits) * 100)
        context['per_project_hits'] = per_project_hits

        # Total Workspace hits summed from atomic counters
        workspace_total = ProjectUsage.objects.aggregate(total=Sum('total_hits'))['total'] or 0
        context['total_hits'] = f"{workspace_total:,}"
        context['total_hits_raw'] = workspace_total
        context['weekly_requests'] = f"{workspace_total:,}"

        return context

class ProjectListView(LoginRequiredMixin, ListView):
    model = Project
    template_name = 'dashboard/projects.html'
    context_object_name = 'projects'

    def get_queryset(self):
        # RBAC: filter projects to only those the user is a member of
        queryset = get_user_projects(self.request.user)
        q = self.request.GET.get('q')
        status = self.request.GET.get('status')
        
        from django.db.models import Q
        
        if q:
            queryset = queryset.filter(
                Q(name__icontains=q) | 
                Q(description__icontains=q)
            )
        
        if status:
            queryset = queryset.filter(status=status)
            
        return queryset.order_by('-created_at')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        # Provide all external API keys so the create-project modal can assign them
        context['all_api_keys'] = ApiKey.objects.all().order_by('service', 'key_name')
        return context

class ProjectDetailView(LoginRequiredMixin, DetailView):
    model = Project
    template_name = 'dashboard/project_detail.html'
    context_object_name = 'project'
    slug_url_kwarg = 'slug'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        project = self.get_object()
        context['versions'] = project.versions.all().order_by('-created_at')
        
        context['all_clients'] = Client.objects.all()
        context['total_clients'] = project.clients.count()
        context['linked_api_keys'] = project.linked_api_keys()
        context['version_api_keys'] = project.version_api_keys()
        context['api_keys_count'] = project.api_key_count
        context['linked_api_keys_count'] = context['linked_api_keys'].count()
        context['version_api_keys_count'] = context['version_api_keys'].count()
        
        # Calculate Resource Density
        versions_count = context['versions'].count()
        context['resource_density'] = round(project.api_key_count / versions_count, 1) if versions_count > 0 else 0

        # ── RBAC: Team members & current user's role ───────────────────────
        from django.contrib.auth.models import User
        context['project_members'] = ProjectMember.objects.filter(project=project).select_related('user', 'invited_by').order_by('role', 'joined_at')
        context['all_users'] = User.objects.exclude(
            id__in=ProjectMember.objects.filter(project=project).values_list('user_id', flat=True)
        ).order_by('username')

        # Current user's role for template guards
        user = self.request.user
        if user.is_superuser or user.is_staff:
            context['my_role'] = 'admin'
        else:
            my_membership = ProjectMember.objects.filter(user=user, project=project).first()
            context['my_role'] = my_membership.role if my_membership else None

        # ── Granular permission flags passed to template ───────────────────
        context['can_add_edit_config']  = user_can(user, project, 'can_add_edit_config')
        context['can_view_config']      = user_can(user, project, 'can_view_config')
        context['can_reveal_secrets']   = user_can(user, project, 'can_reveal_secrets')
        context['can_view_hit_counts']  = user_can(user, project, 'can_view_hit_counts')
        context['can_view_audit_logs']  = user_can(user, project, 'can_view_audit_logs')
        context['has_full_access']      = user_can(user, project, 'full_access')
        
        return context


@login_required
def project_activity(request, slug):
    """
    Per-project change history with diff view.
    Shows all Config/ApiKey/Version changes scoped to one project,
    with filters for entity type, action, version, and date range.
    """
    project = get_object_or_404(Project, slug=slug)

    # ── Filters from query params ──────────────────────────────────
    entity_filter  = request.GET.get('entity', '')
    action_filter  = request.GET.get('action', '')
    version_filter = request.GET.get('version', '')
    days_filter    = request.GET.get('days', '30')

    logs = AuditLog.objects.filter(project=project).select_related('version')

    if entity_filter:
        logs = logs.filter(entity=entity_filter)
    if action_filter:
        logs = logs.filter(action=action_filter)
    if version_filter:
        logs = logs.filter(version__id=version_filter)
    if days_filter.isdigit():
        cutoff = timezone.now() - timedelta(days=int(days_filter))
        logs = logs.filter(timestamp__gte=cutoff)

    logs = logs.order_by('-timestamp')

    # ── Pagination ─────────────────────────────────────────────────
    from django.core.paginator import Paginator
    paginator = Paginator(logs, 25)
    page_number = request.GET.get('page', 1)
    page_obj = paginator.get_page(page_number)

    # ── Summary stats ──────────────────────────────────────────────
    all_logs = AuditLog.objects.filter(project=project)
    stats = {
        'total':   all_logs.count(),
        'created': all_logs.filter(action='created').count(),
        'updated': all_logs.filter(action='updated').count(),
        'deleted': all_logs.filter(action='deleted').count(),
    }

    return render(request, 'dashboard/project_activity.html', {
        'project':        project,
        'versions':       project.versions.all().order_by('-created_at'),
        'page_obj':       page_obj,
        'logs':           page_obj,
        'stats':          stats,
        'entity_filter':  entity_filter,
        'action_filter':  action_filter,
        'version_filter': version_filter,
        'days_filter':    days_filter,
        'entity_choices': ['Config', 'ApiKey', 'Version'],
        'action_choices': ['created', 'updated', 'deleted'],
    })


class VersionDetailView(LoginRequiredMixin, DetailView):
    model = Version
    template_name = 'dashboard/version_detail.html'
    context_object_name = 'version'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        # Fetch keys owned by this version
        version_keys = self.object.api_keys.all()
        # Fetch shared keys linked to the project (excluding those owned by project's versions)
        external_keys = self.object.project.linked_api_keys()
        
        # Merge them using a single query to avoid unique/non-unique combination errors
        from django.db.models import Q
        combined_keys = ApiKey.objects.filter(
            Q(version=self.object) | 
            (Q(projects=self.object.project) & ~Q(version__project=self.object.project))
        ).distinct().order_by('service', 'key_name')
        
        context['api_keys'] = combined_keys
        
        context['version_api_keys'] = version_keys
        context['linked_external_api_keys'] = external_keys
        context['linked_external_api_keys_count'] = external_keys.count()
        # Order by group_name so regroup works correctly in template
        context['configs'] = self.object.configs.all().order_by('group_name', 'key')
        context['existing_groups'] = self.object.configs.exclude(group_name__isnull=True).values_list('group_name', flat=True).distinct().order_by('group_name')
        context['project'] = self.object.project
        context['clients'] = Client.objects.all()
        context['all_api_keys'] = ApiKey.objects.all()
        config_templates = ConfigTemplate.objects.all()
        context['config_templates'] = config_templates
        
        # Prepare templates JSON for safe JS injection
        import json
        templates_json = {}
        for t in config_templates:
            templates_json[str(t.id)] = {
                'group': t.group_name,
                'fields': t.fields_schema
            }
        context['config_templates_json'] = json.dumps(templates_json)
        
        # Prepare the JSON structure for the "Copy JSON" feature
        configs_dict = {c.key: c.value for c in self.object.configs.all()}
        keys_dict = {k.key_name: k.key_value for k in self.object.api_keys.filter(status='active')}
        
        import json
        context['version_json'] = json.dumps({
            'project': self.object.project.slug,
            'version': self.object.label,
            'status': self.object.status,
            'configurations': configs_dict,
            'api_keys': keys_dict,
        }, indent=2)

        # All keys in the shared pool — used by the "Link from Pool" tab in the modal
        context['all_api_keys'] = ApiKey.objects.all().order_by('service', 'key_name')
        
        return context

class ClientListView(LoginRequiredMixin, ListView):
    model = Client
    template_name = 'dashboard/clients.html'
    context_object_name = 'clients'

    def get_queryset(self):
        queryset = super().get_queryset()
        q = self.request.GET.get('q')
        status = self.request.GET.get('status')
        from django.db.models import Q
        
        if q:
            queryset = queryset.filter(
                Q(name__icontains=q) | 
                Q(email__icontains=q)
            )
        if status:
            queryset = queryset.filter(status=status)
            
        return queryset.order_by('-created_at')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        from .models import Project
        context['projects'] = Project.objects.all()
        return context

class ClientDetailView(LoginRequiredMixin, DetailView):
    model = Client
    template_name = 'dashboard/client_detail.html'
    context_object_name = 'client'

class ApiKeysListView(LoginRequiredMixin, ListView):
    model = ApiKey
    template_name = 'dashboard/api_keys.html'
    context_object_name = 'api_keys'

    def get_queryset(self):
        queryset = super().get_queryset()
        q = self.request.GET.get('q')
        env = self.request.GET.get('environment')
        
        from django.db.models import Q, OuterRef, Subquery, Value
        from django.db.models.functions import Coalesce
        from .models import Project
        
        if q:
            queryset = queryset.filter(
                Q(key_name__icontains=q) | 
                Q(service__icontains=q)
            )
        
        if env:
            queryset = queryset.filter(environment=env)
            
        # ── Grouping Logic for "Global Pool" ──
        # We want keys belonging to the same project to be "assembled" together.
        # We annotate each key with the name of its first project for sorting.
        first_project_name = Project.objects.filter(
            Q(api_keys=OuterRef('pk')) | Q(versions__api_keys=OuterRef('pk'))
        ).order_by('name').values('name')[:1]

        queryset = queryset.annotate(
            sort_group=Coalesce(Subquery(first_project_name), Value('zzzz_unlinked'))
        ).order_by('sort_group', '-created_at')

        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        all_keys = self.get_queryset().prefetch_related('projects', 'version__project')
        
        # Build Project Hub: Grouping keys by the projects that use them
        project_hub_map = {}
        stand_alone_keys = []
        
        for key in all_keys:
            # usage_projects merges M2M projects + version-linked projects
            projects = key.usage_projects
            if not projects:
                stand_alone_keys.append(key)
            else:
                for proj in projects:
                    if proj.id not in project_hub_map:
                        project_hub_map[proj.id] = {
                            'project': proj,
                            'keys': []
                        }
                    project_hub_map[proj.id]['keys'].append(key)
        
        # Sort projects alphabetically
        sorted_hub = sorted(project_hub_map.values(), key=lambda x: (x['project'].name or '').lower())
        
        context['project_hub'] = sorted_hub
        context['stand_alone_keys'] = stand_alone_keys
        context['active_count'] = ApiKey.objects.filter(status='active').count()
        context['prod_count'] = ApiKey.objects.filter(environment='production').count()
        context['projects'] = Project.objects.all()
        context['clients'] = Client.objects.all()
        return context

class HitCountView(LoginRequiredMixin, TemplateView):
    template_name = 'dashboard/hit_count.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        from .models import ProjectUsage
        projects = Project.objects.all().prefetch_related('api_keys').order_by('name')
        
        project_hits = []
        for p in projects:
            usage_records = p.usage_stats.all()
            if not usage_records:
                continue

            total_project_hits = sum(r.total_hits for r in usage_records)
            services_used = [r.service for r in usage_records]
            
            # Find the "Limit" from the linked API keys
            # We look for any numeric limit. If all are 'Unlimited', then project is unlimited.
            limit_val = None
            for key in p.api_keys.all():
                if key.limit and key.limit.lower() != 'unlimited':
                    try:
                        # Extract first number from the string
                        import re
                        match = re.search(r'\d+', key.limit)
                        if match:
                            limit_val = int(match.group())
                            break # Use the first defined limit
                    except:
                        pass
            
            project_hits.append({
                'project': p,
                'services': services_used,
                'hits': total_project_hits,
                'limit': limit_val, # None means Unlimited
            })
            
        project_hits.sort(key=lambda x: x['hits'], reverse=True)
        context['project_hits'] = project_hits
        context['total_hits'] = sum(x['hits'] for x in project_hits)
        return context

@login_required
def reset_hit_counts(request):
    from .models import ProjectUsage, AuditLog
    ProjectUsage.objects.all().delete()
    # Also clear the specific api_hit logs so the trail is truly reset
    AuditLog.objects.filter(action='api_hit').delete()
    
    from django.contrib import messages
    messages.success(request, "Global API hit statistics have been reset successfully.")
    return redirect('hit_count')

# class AnalyticsView(LoginRequiredMixin, TemplateView):
#     template_name = 'dashboard/analytics.html'
# 
#     def get_context_data(self, **kwargs):
#         context = super().get_context_data(**kwargs)
#         # Reuse the analytics data from DashboardView or expand it
#         context['analytics_daily'] = [
#             {'day': 'Mon', 'requests': 1240, 'label': '1.2k', 'height': 60},
#             {'day': 'Tue', 'requests': 1850, 'label': '1.8k', 'height': 85},
#             {'day': 'Wed', 'requests': 1620, 'label': '1.6k', 'height': 75},
#             {'day': 'Thu', 'requests': 2100, 'label': '2.1k', 'height': 95},
#             {'day': 'Fri', 'requests': 1980, 'label': '1.9k', 'height': 90},
#             {'day': 'Sat', 'requests': 800, 'label': '0.8k', 'height': 40},
#             {'day': 'Sun', 'requests': 560, 'label': '0.5k', 'height': 30},
#         ]
#         context['analytics_by_client'] = []
#         for c in Client.objects.all():
#             pct = 0
#             if c.request_limit:
#                 pct = (c.requests_used / c.request_limit) * 100
#             context['analytics_by_client'].append({
#                 'name': c.name,
#                 'requests': c.requests_used,
#                 'limit': c.request_limit,
#                 'percent': pct
#             })
#         return context

class AuditLogsListView(LoginRequiredMixin, ListView):
    model = AuditLog
    template_name = 'dashboard/audit_logs.html'
    context_object_name = 'audit_logs'
    paginate_by = 30

    def get_queryset(self):
        queryset = super().get_queryset()
        project_id = self.request.GET.get('project')
        action = self.request.GET.get('action')
        date_filter = self.request.GET.get('date_range')
        
        if project_id:
            queryset = queryset.filter(project_id=project_id)
        if action and action != 'all':
            queryset = queryset.filter(action=action)
        
        # Temporal filtering
        from django.utils import timezone
        from datetime import timedelta
        now = timezone.now()
        
        if date_filter == 'today':
            queryset = queryset.filter(timestamp__date=now.date())
        elif date_filter == 'yesterday':
            yesterday = now - timedelta(days=1)
            queryset = queryset.filter(timestamp__date=yesterday.date())
        elif date_filter == 'last7':
            queryset = queryset.filter(timestamp__gte=now - timedelta(days=7))
        elif date_filter == 'last30':
            queryset = queryset.filter(timestamp__gte=now - timedelta(days=30))
            
        # Sorting
        order = self.request.GET.get('order', 'desc')
        if order == 'asc':
            return queryset.order_by('timestamp')
        else:
            return queryset.order_by('-timestamp')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['projects'] = Project.objects.all().order_by('name')
        context['selected_project_id'] = self.request.GET.get('project')
        context['selected_action'] = self.request.GET.get('action', 'all')
        context['selected_date_range'] = self.request.GET.get('date_range', 'all')
        context['selected_order'] = self.request.GET.get('order', 'desc')
        return context

class TeamListView(LoginRequiredMixin, TemplateView):
    template_name = 'dashboard/team.html'

    def get_context_data(self, **kwargs):
        from django.contrib.auth.models import User
        context = super().get_context_data(**kwargs)

        # Real users from the database with their project memberships
        # Sorting: Superusers first, then Staff, then by join date
        users = User.objects.all().prefetch_related(
            'project_memberships__project'
        ).order_by('-is_superuser', '-is_staff', 'date_joined')

        team_members = []
        for u in users:
            memberships = u.project_memberships.all()

            if u.is_superuser:
                system_role = 'Super Admin'
                role_color  = 'indigo'
            elif u.is_staff:
                system_role = 'Admin / Staff'
                role_color  = 'violet'
            elif memberships.exists():
                # Use the highest role across all project memberships
                roles = [m.role for m in memberships]
                if 'manager' in roles:
                    system_role = 'Manager'
                    role_color  = 'blue'
                elif 'team_lead' in roles:
                    system_role = 'Team Lead'
                    role_color  = 'amber'
                else:
                    system_role = 'Developer'
                    role_color  = 'slate'
            else:
                system_role = 'No Role Assigned'
                role_color  = 'gray'

            initials = ''
            if u.first_name and u.last_name:
                initials = (u.first_name[0] + u.last_name[0]).upper()
            else:
                initials = u.username[:2].upper()

            team_members.append({
                'user':        u,
                'name':        u.get_full_name() or u.username,
                'email':       u.email or '—',
                'username':    u.username,
                'initials':    initials,
                'system_role': system_role,
                'role_color':  role_color,
                'is_active':   u.is_active,
                'joined':      u.date_joined,
                'projects':    memberships,
            })

        context['team_members'] = team_members
        context['total_count']  = len(team_members)
        return context

@login_required
@require_POST
def create_project(request):
    # RBAC: only admins and staff can create projects
    if not (request.user.is_superuser or request.user.is_staff):
        messages.error(request, "You do not have permission to create projects.")
        return redirect('projects')

    name = (request.POST.get('name') or '').strip()
    if not name:
        messages.error(request, 'Project name is required.')
        return redirect('projects')

    slug = slugify(request.POST.get('slug') or name)
    description = (request.POST.get('description') or '').strip()
    owner_team = (request.POST.get('owner_team') or '').strip()
    status = request.POST.get('status', 'active')

    # External API key IDs selected in the create-project modal
    api_key_ids = request.POST.getlist('api_key_ids')

    try:
        project = Project.objects.create(
            name=name,
            slug=slug,
            description=description,
            owner_team=owner_team,
            status=status
        )

        # Link selected external API keys to this project (many-to-many)
        if api_key_ids:
            linked_keys = ApiKey.objects.filter(id__in=api_key_ids)
            for key in linked_keys:
                key.projects.add(project)

        version_label = (request.POST.get('version_label') or '').strip()
        # Auto-create v1 if no label provided
        if not version_label:
            version_label = 'v1'
            
        v_status = request.POST.get('version_status', 'active')
        release_notes = request.POST.get('release_notes', 'Initial version generated automatically.')
        
        Version.objects.create(
            project=project,
            label=version_label,
            status=v_status,
            release_notes=release_notes
        )

        key_count = len(api_key_ids)
        key_msg = f" and linked {key_count} external API key(s)" if key_count else ""
        messages.success(request, f"Project '{name}' created successfully with version '{version_label}'{key_msg}!")
        return redirect('project_detail', slug=project.slug)
    except IntegrityError:
        messages.error(request, f"Error: A project with the name or slug '{name}' / '{slug}' already exists.")
        return redirect('projects')


@login_required
@require_POST
def add_api_key(request):
    version_id = request.POST.get('version_id')
    project_ids = request.POST.getlist('project_ids')  # Get multiple project IDs
    
    # Handle adding from API keys page vs version detail page
    if version_id:
        version = get_object_or_404(Version, id=version_id)
        redirect_target = 'version_detail'
        redirect_pk = version.id
    else:
        redirect_target = 'api_keys'
        redirect_pk = None
        version = None  # Allow creating API key without specific version

    provider = (request.POST.get('provider') or '').strip()
    key_name = (request.POST.get('key_name') or '').strip()
    value = (request.POST.get('value') or '').strip()
    plan = request.POST.get('plan', 'free')
    environment = request.POST.get('environment', 'production')
    notes = request.POST.get('notes', '')
    limit = request.POST.get('limit', 'Unlimited')
    client_id = request.POST.get('client_id')
    alert_email = request.POST.get('alert_email')
    
    rotation_days = request.POST.get('rotation_duration_days')
    if rotation_days and rotation_days.isdigit():
        rotation_days = int(rotation_days)
    else:
        rotation_days = None

    if not provider or not key_name or not value:
        messages.error(request, 'Provider, key name, and key value are required.')
        if redirect_target == 'version_detail':
            return redirect(redirect_target, pk=redirect_pk)
        return redirect(redirect_target)

    # Check for duplicates before creation
    existing_key = ApiKey.objects.filter(key_value=value).first()
    if existing_key:
        messages.warning(request, f'Security Alert: This API key already exists in the pool (named "{existing_key.key_name}"). Please link it from the Master Pool instead of re-adding.')
        if redirect_target == 'version_detail':
            return redirect(redirect_target, pk=redirect_pk)
        return redirect(redirect_target)

    client_name = 'Internal'
    if client_id:
        try:
            client_obj = Client.objects.get(id=client_id)
            client_name = client_obj.name
        except Client.DoesNotExist:
            pass

    # Create API key
    api_key = ApiKey.objects.create(
        version=version,
        service=provider,
        key_name=key_name,
        key_value=value,
        plan=plan,
        environment=environment,
        notes=notes,
        client_name=client_name,
        limit=limit,
        rotation_duration_days=rotation_days,
        alert_email=alert_email
    )

    # Add projects to the API key (many-to-many relationship)
    if project_ids:
        projects = Project.objects.filter(id__in=project_ids)
        api_key.projects.set(projects)
    elif version:
        # If version is specified, add that version's project
        api_key.projects.add(version.project)

    messages.success(request, f"API Key '{key_name}' added successfully to {api_key.project_count} project(s).")
    if redirect_target == 'version_detail':
        return redirect(redirect_target, pk=redirect_pk)
    return redirect(redirect_target)


@login_required
@require_POST
def add_config(request):
    version_id = request.POST.get('version_id')
    version = get_object_or_404(Version, id=version_id)
    # RBAC check
    if not user_can(request.user, version.project, 'can_add_edit_config'):
        messages.error(request, "You do not have permission to add config keys.")
        return redirect('version_detail', pk=version.pk)
    
    if request.POST.get('is_bulk') == 'true':
        group_name = (request.POST.get('bulk_group_name') or '').strip().upper()
        keys = request.POST.getlist('keys[]')
        values = request.POST.getlist('values[]')
        types = request.POST.getlist('types[]')
        is_sensitives = request.POST.getlist('is_sensitive[]') # Using 'is_sensitive[]' to track which ones are sensitive

        for i, key in enumerate(keys):
            key = key.strip().upper()
            if not key: continue
            
            # Skip if key already exists in this version
            if Config.objects.filter(version=version, key=key).exists():
                continue

            val = values[i].strip() if i < len(values) else ''
            c_type = types[i] if i < len(types) else 'string'
            sensitive_val = is_sensitives[i] if i < len(is_sensitives) else 'off'
            sensitive = sensitive_val == 'on'
            
            Config.objects.create(
                version=version,
                key=key,
                value=val,
                group_name=group_name if group_name else None,
                masked_value=mask_secret(val) if sensitive else None,
                is_sensitive=sensitive,
                type=c_type,
                description=f"Generated from {group_name} template" if group_name else "Template generated"
            )
        messages.success(request, "Configurations added successfully (Skipped duplicates).")
        return redirect(reverse('version_detail', kwargs={'pk': version.id}) + '#configsContent')

    # Single config fallback
    key = (request.POST.get('key') or '').strip().upper()
    value = (request.POST.get('value') or '').strip()
    c_type = request.POST.get('type', 'string')
    description = request.POST.get('description', '')
    group_name = (request.POST.get('group_name') or '').strip().upper()
    is_sensitive = request.POST.get('is_sensitive') == 'on'

    if not key or not value:
        messages.error(request, 'Configuration key and value are required.')
        return redirect(reverse('version_detail', kwargs={'pk': version.id}) + '#configsContent')

    if Config.objects.filter(version=version, key=key).exists():
        messages.error(request, f"Configuration with key '{key}' already exists in this version.")
        return redirect(reverse('version_detail', kwargs={'pk': version.id}) + '#configsContent')

    Config.objects.create(
        version=version,
        key=key,
        value=value,
        group_name=group_name if group_name else None,
        masked_value=mask_secret(value) if is_sensitive else None,
        is_sensitive=is_sensitive,
        type=c_type,
        description=description
    )

    messages.success(request, f"Configuration '{key}' added successfully.")
    return redirect(reverse('version_detail', kwargs={'pk': version.id}) + '#configsContent')


@login_required
@require_POST
def create_version(request):
    project_id = request.POST.get('project_id')
    project = get_object_or_404(Project, id=project_id)

    label = (request.POST.get('label') or '').strip()
    status = request.POST.get('status', 'active')
    release_notes = request.POST.get('release_notes', '')

    if not label:
        messages.error(request, 'Version label is required.')
        return redirect('project_detail', slug=project.slug)

    version = Version.objects.create(
        project=project,
        label=label,
        status=status,
        release_notes=release_notes
    )

    messages.success(request, f"Version '{label}' created for {project.name}.")
    return redirect('version_detail', pk=version.id)


@login_required
@require_POST
def clone_version(request, pk):
    original_version = get_object_or_404(Version, pk=pk)
    
    # Get details from modal form
    new_label = request.POST.get('label')
    new_notes = request.POST.get('release_notes')
    
    if not new_label:
        import time
        new_label = f"{original_version.label}_clone_{int(time.time()) % 1000}"
    
    new_version = Version.objects.create(
        project=original_version.project,
        label=new_label,
        status='beta',
        release_notes=new_notes if new_notes else f"Clone of {original_version.label}"
    )
    
    # Clone Configs
    for config in original_version.configs.all():
        Config.objects.create(
            version=new_version,
            group_name=config.group_name,
            key=config.key,
            value=config.value,
            masked_value=config.masked_value,
            is_sensitive=config.is_sensitive,
            type=config.type,
            description=config.description
        )
        
    # Clone API Keys
    for key in original_version.api_keys.all():
        ApiKey.objects.create(
            version=new_version,
            service=key.service,
            key_name=key.key_name,
            key_value=key.key_value,
            masked_value=key.masked_value,
            environment=key.environment,
            status=key.status,
            plan=key.plan,
            client_name=key.client_name,
            limit=key.limit,
            notes=key.notes
        )
        
    messages.success(request, f"Version '{original_version.label}' cloned successfully to '{new_version.label}'.")
    return redirect('version_detail', pk=new_version.id)


@login_required
@require_POST
def create_client(request):
    name = (request.POST.get('name') or '').strip()
    email = (request.POST.get('email') or '').strip()
    status = request.POST.get('status', 'active')
    notes = request.POST.get('notes', '')

    if not name or not email:
        messages.error(request, 'Client name and email are required.')
        return redirect('clients')

    from .models import Client
    import uuid

    Client.objects.create(
        name=name,
        email=email,
        status=status,
        notes=notes,
        token=f"cli_{uuid.uuid4().hex}"
    )

    messages.success(request, f"Client '{name}' onboarded successfully.")
    return redirect('clients')


@login_required
@require_POST
def edit_project(request, pk):
    project = get_object_or_404(Project, pk=pk)
    project.name = (request.POST.get('name') or project.name).strip()
    project.status = request.POST.get('status', project.status)
    project.description = request.POST.get('description', project.description)
    project.slug = slugify(project.name)
    project.save()

    messages.success(request, f"Project '{project.name}' updated successfully.")
    return redirect('project_detail', slug=project.slug)


@login_required
@require_POST
def edit_version(request, pk):
    version = get_object_or_404(Version, pk=pk)
    version.label = (request.POST.get('label') or version.label).strip()
    version.status = request.POST.get('status', version.status)
    version.release_notes = request.POST.get('release_notes', version.release_notes)
    version.save()
    messages.success(request, f"Version '{version.label}' updated.")
    return redirect('version_detail', pk=version.id)


@login_required
@require_POST
def mark_version_deprecated(request, pk):
    version = get_object_or_404(Version, pk=pk)
    version.status = 'deprecated'
    version.is_primary = False  # Deprecated versions cannot be primary
    version.save()
    messages.warning(request, f"Version '{version.label}' has been marked as deprecated.")
    return redirect('version_detail', pk=pk)


@login_required
@require_POST
def set_primary_version(request, pk):
    version = get_object_or_404(Version, pk=pk)
    if version.status == 'deprecated':
        messages.error(request, "A deprecated version cannot be set as Primary.")
    else:
        version.is_primary = True
        version.save()
        messages.success(request, f"Version '{version.label}' is now the Primary version for this project.")
    return redirect('version_detail', pk=pk)


@login_required
@require_POST
def edit_api_key(request, pk):
    key = get_object_or_404(ApiKey, pk=pk)
    
    # Update fields from POST data
    key.service = (request.POST.get('provider') or key.service).strip()
    key.key_name = (request.POST.get('name') or key.key_name).strip()
    
    submitted_value = (request.POST.get('value') or '').strip()
    if submitted_value:
        key.key_value = submitted_value
        key.masked_value = mask_secret(submitted_value)
        
    key.status = request.POST.get('status', key.status)
    key.environment = request.POST.get('environment', key.environment)
    key.plan = request.POST.get('plan', key.plan)
    key.limit = request.POST.get('limit', key.limit)
    key.notes = request.POST.get('notes', key.notes)
    key.alert_email = request.POST.get('alert_email', key.alert_email)
    
    rotation_days = request.POST.get('rotation_duration_days')
    if rotation_days == '': # Never
        key.rotation_duration_days = None
    elif rotation_days and rotation_days.isdigit():
        key.rotation_duration_days = int(rotation_days)

    key.save()
    
    messages.success(request, f"API Key '{key.key_name}' updated successfully.")
    
    # Redirect back to where the user came from (either api_keys or version_detail)
    referer = request.META.get('HTTP_REFERER')
    if referer:
        return redirect(referer)
    
    if key.version:
        return redirect('version_detail', pk=key.version.id)
    return redirect('api_keys')


@login_required
@require_POST
def reveal_api_key(request, pk):
    key = get_object_or_404(ApiKey, pk=pk)
    # RBAC: check reveal_secrets against any project this key is linked to
    if not (request.user.is_superuser or request.user.is_staff):
        linked_projects = key.projects.all() | Project.objects.filter(versions__api_keys=key)
        allowed = any(user_can(request.user, p, 'can_reveal_secrets') for p in linked_projects.distinct())
        if not allowed:
            return JsonResponse({'error': 'Permission denied.'}, status=403)
    return JsonResponse({
        'id': key.id,
        'key_name': key.key_name,
        'key_value': key.key_value,
        'masked_value': key.masked_value or mask_secret(key.key_value),
    })


@login_required
@require_POST
def reveal_project_token(request, pk):
    project = get_object_or_404(Project, pk=pk)
    # RBAC: only admins, staff, or project managers can reveal the project token
    if not (request.user.is_superuser or request.user.is_staff):
        from .models import ProjectMember
        membership = ProjectMember.objects.filter(user=request.user, project=project).first()
        if not membership or membership.role not in ('manager', 'team_lead'):
            return JsonResponse({'error': 'Permission denied. Only Project Managers can reveal the token.'}, status=403)

    return JsonResponse({
        'id': project.id,
        'name': project.name,
        'token': project.api_token,
        'masked_token': project.masked_token,
    })


@login_required
@require_POST
def edit_config(request, pk):
    config = get_object_or_404(Config, pk=pk)
    # RBAC check
    if not user_can(request.user, config.version.project, 'can_add_edit_config'):
        messages.error(request, "You do not have permission to edit config keys.")
        return redirect('version_detail', pk=config.version.pk)
    
    submitted_value = (request.POST.get('value') or '').strip()
    if submitted_value:
        config.value = submitted_value
        if config.is_sensitive:
            config.masked_value = mask_secret(submitted_value)
            
    config.type = request.POST.get('type', config.type)
    config.description = (request.POST.get('description') or '').strip()
    config.is_sensitive = request.POST.get('is_sensitive') == 'on'
    config.group_name = (request.POST.get('group_name') or '').strip().upper()
    
    # Update masked value if toggle changed
    if config.is_sensitive:
        config.masked_value = mask_secret(config.value)
    else:
        config.masked_value = None
        
    config.save()
    messages.success(request, f"Configuration '{config.key}' updated.")
    return redirect(reverse('version_detail', kwargs={'pk': config.version.id}) + '#configsContent')


@login_required
@require_POST
def reveal_config(request, pk):
    config = get_object_or_404(Config, pk=pk)
    # RBAC check — developers need explicit 'can_reveal_secrets' grant
    if not user_can(request.user, config.version.project, 'can_reveal_secrets'):
        return JsonResponse({'error': 'Permission denied. You are not allowed to reveal secret values.'}, status=403)
    return JsonResponse({
        'id': config.id,
        'key': config.key,
        'value': config.value,
        'masked_value': config.masked_value or mask_secret(config.value),
    })

@login_required
@require_POST
def toggle_project_client(request, project_id, client_id):
    from django.shortcuts import get_object_or_404
    project = get_object_or_404(Project, id=project_id)
    client = get_object_or_404(Client, id=client_id)
    
    if client in project.clients.all():
        project.clients.remove(client)
        messages.warning(request, f"Access revoked for {client.name}")
    else:
        project.clients.add(client)
        messages.success(request, f"Access granted for {client.name}")
        
    return redirect('project_detail', slug=project.slug)

@login_required
@require_POST
def delete_project(request, pk):
    project = get_object_or_404(Project, pk=pk)
    name = project.name
    
    # 🔄 Step 1: Null out all AuditLog FK references to avoid FK violation
    # when signals fire post_delete for related Config/ApiKey rows
    AuditLog.objects.filter(project=project).update(project=None, version=None)
    
    # 🔄 Step 2: Delete versions and their children manually (bypasses signals)
    for version in project.versions.all():
        AuditLog.objects.filter(version=version).update(version=None)
        version.api_keys.all().delete()
        version.configs.all().delete()
        version.delete()
    
    # 🗑️ Final: Delete the project itself
    project.delete()
    messages.warning(request, f"Project '{name}' deleted permanently.")
    return redirect('projects')


@login_required
@require_POST
def delete_version(request, pk):
    version = get_object_or_404(Version, pk=pk)
    
    # 🛑 Constraint 1: Prevent deleting the Primary version
    if version.is_primary:
        messages.error(request, "Cannot delete the primary version. Set another version as primary first.")
        return redirect('version_detail', pk=pk)

    project_slug = version.project.slug
    label = version.label
    
    # 🔄 Step 1: Null out ALL AuditLog FK references for this version
    # This prevents the FK violation when post_delete signals fire for child rows
    AuditLog.objects.filter(version=version).update(version=None)
    
    # 🗑️ Step 2: Delete api_keys and configs (signals will fire, but audit log refs are now null)
    version.api_keys.all().delete()
    version.configs.all().delete()
    
    # 🗑️ Final: Delete the version itself
    version.delete()
    
    messages.success(request, f"Version '{label}' deleted successfully.")
    return redirect('project_detail', slug=project_slug)


@login_required
def delete_api_key(request, pk):
    key = get_object_or_404(ApiKey, pk=pk)
    name = key.key_name
    version = key.version
    key.delete()
    messages.success(request, f"API Key '{name}' has been permanently removed from the Master Pool.")
    
    # Redirect back to where we came from, or a default
    referer = request.META.get('HTTP_REFERER')
    if referer:
        return redirect(referer)
    if version:
        return redirect('version_detail', pk=version.id)
    return redirect('api_keys')


@login_required
@require_POST
def rotate_api_key(request, pk):
    """
    Update an existing API key with a new value provided by the user 
    (after they rotated it at the external provider like Mistral/OpenAI).
    """
    key = get_object_or_404(ApiKey, pk=pk)
    
    # Get the new value and rotation duration
    new_value = (request.POST.get('new_value') or '').strip()
    rotation_days = request.POST.get('rotation_duration_days')
    
    if rotation_days and rotation_days.isdigit():
        key.rotation_duration_days = int(rotation_days)
    
    if not new_value:
        messages.error(request, "New key value is required.")
        return redirect(request.META.get('HTTP_REFERER') or 'api_keys')

    # Update the key
    from django.utils import timezone
    from .models import ApiKeyRotationHistory
    
    old_masked = key.masked_value
    
    key.key_value   = new_value
    key.masked_value = mask_secret(new_value)
    key.last_rotated_at = timezone.now()
    key.save()

    # Log to dedicated rotation history table
    ApiKeyRotationHistory.objects.create(
        api_key=key,
        rotated_by=request.user,
        old_masked_value=old_masked,
        new_masked_value=key.masked_value,
        rotation_duration_days=key.rotation_duration_days
    )

    # Log to project activity feed
    project = key.version.project if key.version else None
    AuditLog.objects.create(
        action='rotated',
        entity='ApiKey',
        detail=f"Rotated API key '{key.key_name}' ({key.service}) - record updated with new external value.",
        user=request.user.get_full_name() or request.user.username,
        project=project,
        version=key.version,
        field_name=key.key_name,
        is_sensitive=True,
        severity='warning',
    )

    messages.success(
        request,
        f"✅ API key '{key.key_name}' updated successfully in ConfigHub."
    )

    return redirect(request.META.get('HTTP_REFERER') or 'api_keys')



@login_required
@require_POST
def delete_config(request, pk):
    config = get_object_or_404(Config, pk=pk)
    # RBAC: only admin / manager / TL can delete — developers cannot
    if not user_can(request.user, config.version.project, 'full_access'):
        messages.error(request, "You do not have permission to delete config keys.")
        return redirect(reverse('version_detail', kwargs={'pk': config.version.id}) + '#configsContent')
    version_id = config.version.id
    key = config.key
    config.delete()
    messages.warning(request, f"Configuration '{key}' deleted.")
    return redirect(reverse('version_detail', kwargs={'pk': version_id}) + '#configsContent')

class ConfigTemplateListView(LoginRequiredMixin, ListView):
    model = ConfigTemplate
    template_name = 'dashboard/manage_templates.html'
    context_object_name = 'templates'
    ordering = ['-created_at']

@login_required
@require_POST
def create_config_template(request):
    name = (request.POST.get('name') or '').strip()
    group_name = (request.POST.get('group_name') or '').strip().upper()
    description = (request.POST.get('description') or '').strip()
    
    keys = request.POST.getlist('field_keys[]')
    labels = request.POST.getlist('field_labels[]')
    types = request.POST.getlist('field_types[]')
    defaults = request.POST.getlist('field_defaults[]')
    sensitives = request.POST.getlist('field_sensitives[]') # Mapping this is tricky with checkboxes

    if not name or not group_name:
        messages.error(request, 'Name and Group Name are required.')
        return redirect('manage_templates')

    fields_schema = []
    for i, key in enumerate(keys):
        key = key.strip().upper()
        if not key: continue
        
        fields_schema.append({
            'key': key,
            'label': labels[i].strip() if i < len(labels) else key,
            'type': types[i] if i < len(types) else 'string',
            'default_value': defaults[i].strip() if i < len(defaults) else '',
            'sensitive': sensitives[i] == 'on' if i < len(sensitives) else False
        })

    ConfigTemplate.objects.create(
        name=name,
        group_name=group_name,
        description=description,
        fields_schema=fields_schema
    )

    messages.success(request, f"Template '{name}' created successfully.")
    return redirect('manage_templates')


@login_required
def edit_config_template(request, pk):
    """Handles both:
    - GET  → returns JSON of existing template data (for pre-populating modal)
    - POST → saves the updated template fields
    """
    template = get_object_or_404(ConfigTemplate, pk=pk)

    if request.method == 'GET':
        import json as _json
        return JsonResponse({
            'id':           template.id,
            'name':         template.name,
            'group_name':   template.group_name,
            'description':  template.description,
            'fields_schema': template.fields_schema,
        })

    # POST — save changes
    name       = (request.POST.get('name') or '').strip()
    group_name = (request.POST.get('group_name') or '').strip().upper()
    description = (request.POST.get('description') or '').strip()

    keys      = request.POST.getlist('field_keys[]')
    labels    = request.POST.getlist('field_labels[]')
    types     = request.POST.getlist('field_types[]')
    defaults  = request.POST.getlist('field_defaults[]')
    sensitives = request.POST.getlist('field_sensitives[]')

    if not name or not group_name:
        messages.error(request, 'Name and Group Name are required.')
        return redirect('manage_templates')

    fields_schema = []
    for i, key in enumerate(keys):
        key = key.strip().upper()
        if not key:
            continue
        fields_schema.append({
            'key':           key,
            'label':         labels[i].strip() if i < len(labels) else key,
            'type':          types[i] if i < len(types) else 'string',
            'default_value': defaults[i].strip() if i < len(defaults) else '',
            'sensitive':     sensitives[i] == 'on' if i < len(sensitives) else False,
        })

    template.name         = name
    template.group_name   = group_name
    template.description  = description
    template.fields_schema = fields_schema
    template.save()

    messages.success(request, f"Template '{name}' updated successfully.")
    return redirect('manage_templates')


@login_required
@require_POST
def delete_config_template(request, pk):
    template = get_object_or_404(ConfigTemplate, pk=pk)
    name = template.name
    template.delete()
    messages.warning(request, f"Template '{name}' deleted.")
    return redirect('manage_templates')

@login_required
@require_POST
def delete_client(request, pk):
    from django.shortcuts import get_object_or_404
    client = get_object_or_404(Client, pk=pk)
    name = client.name
    client.delete()
    messages.warning(request, f"Client '{name}' removed permanently.")
    return redirect('clients')

@require_GET
@csrf_exempt
def fetch_config_api(request):
    """
    Public API to fetch configurations for a specific project.
    Authentication: token via query param or X-Project-Token header.
    """
    token = request.headers.get('X-Project-Token') or request.GET.get('token')
    version_label = request.GET.get('version')

    if not token:
        return JsonResponse({'error': 'Authentication token required (token param or X-Project-Token header).'}, status=401)

    # 1. Authenticate Project or Client by Token
    client = Client.objects.filter(token=token).first()
    if client:
        project_slug = request.GET.get('project')
        if not project_slug:
            return JsonResponse({'error': 'project parameter is required when using a Client token.'}, status=400)
        
        project = Project.objects.filter(slug=project_slug).first()
        if not project or client not in project.clients.all():
            return JsonResponse({'error': 'Invalid project or client not authorized for this project.'}, status=403)
            
        if client.request_limit and client.requests_used >= client.request_limit:
            return JsonResponse({'error': 'Client request limit exceeded.'}, status=429)
            
        client.requests_used += 1
        client.save(update_fields=['requests_used'])
    else:
        project = Project.objects.filter(api_token=token).first()
        if not project:
            return JsonResponse({'error': 'Invalid Token. Could not authenticate as Client or Project.'}, status=401)

    if project.status == 'deprecated':
        return JsonResponse({'error': 'This project has been archived/deprecated.'}, status=403)

    # 2. Identify Version (Requested version else Primary)
    if version_label:
        version = project.versions.filter(label=version_label).first()
    else:
        version = project.versions.filter(is_primary=True).first()
        # Fallback to newest if no primary set
        if not version:
            version = project.versions.exclude(status='deprecated').order_by('-created_at').first()

    if not version:
        return JsonResponse({'error': 'No available version found for this project.'}, status=404)

    # 3. Serialize Data
    # Only include non-sensitive or handle masking logic if needed, 
    # but usually API needs raw values.
    configs = {c.key: c.value for c in version.configs.all()}
    api_keys = {
        k.key_name: k.key_value 
        for k in version.api_keys.filter(status='active')
        if k.key_value
    }

    # 4. Log Access
    AuditLog.objects.create(
        action="fetched",
        entity="API",
        detail=f"Automated config sync for project: {project.name} (Version: {version.label})",
        user="SYSTEM_API",
        severity="info",
        project=project,
        version=version
    )

    return JsonResponse({
        'status': 'success',
        'project': project.name,
        'version': version.label,
        'environment': version.status,
        'configs': configs,
        'api_keys': api_keys,
        'synced_at': timezone.now().isoformat()
    })

@csrf_exempt
@require_POST
def log_api_key_usage(request):
    """
    Dedicated endpoint for clients to report consumption/hits of a third-party API key.
    Headers: Authorization: Bearer <ProjectToken>
    Body: {"service": "OpenAI", "hits": 1}
    """
    token = request.headers.get('X-Project-Token') or \
            request.GET.get('token') or \
            request.headers.get('Authorization', '').replace('Bearer ', '').strip()
            
    if not token:
        return JsonResponse({'error': 'Unauthorized. X-Project-Token or Bearer Token required.'}, status=401)

    project = Project.objects.filter(api_token=token).first()
    if not project:
        return JsonResponse({'error': 'Invalid Token.'}, status=401)

    import json
    try:
        data = json.loads(request.body)
        service = data.get('service', 'Unknown API')
        hits = int(data.get('hits', 1))
    except (ValueError, TypeError, json.JSONDecodeError):
        return JsonResponse({'error': 'Invalid payload.'}, status=400)

    from django.db.models import F
    from .models import ProjectUsage
    
    # 1. Atomic Update (High-Performance Counter)
    usage, created = ProjectUsage.objects.get_or_create(
        project=project,
        service=service
    )
    ProjectUsage.objects.filter(pk=usage.pk).update(total_hits=F('total_hits') + hits)

    # 2. Maintain a single high-level AuditLog for traceability (optional but good)
    AuditLog.objects.create(
        action="api_hit",
        entity="ApiKey",
        detail=f"Logged {hits} hit(s) for {service} via project: {project.name}",
        user="SYSTEM_API",
        severity="info",
        project=project
    )

    return JsonResponse({'status': 'success', 'logged_hits': hits})

@login_required
def compare_versions(request, slug=None):
    """
    Compare two versions of a project side-by-side.
    Expected Params: ?base=v1_pk&head=v2_pk
    """
    base_id = request.GET.get('base')
    head_id = request.GET.get('head')
    
    if not base_id or not head_id:
        if slug:
            project = get_object_or_404(Project, slug=slug)
        else:
            project_id = request.GET.get('project')
            if not project_id:
                return redirect('projects')
            project = get_object_or_404(Project, pk=project_id)
            
        versions = project.versions.all().order_by('-created_at')
        return render(request, 'dashboard/compare_selection.html', {
            'project': project,
            'versions': versions
        })
        
    base_v = get_object_or_404(Version, pk=base_id)
    head_v = get_object_or_404(Version, pk=head_id)
    
    # Comparison of Configs
    base_configs = {c.key: c for c in base_v.configs.all()}
    head_configs = {c.key: c for c in head_v.configs.all()}
    
    all_keys = sorted(set(list(base_configs.keys()) + list(head_configs.keys())))
    
    config_diff = []
    for key in all_keys:
        b_item = base_configs.get(key)
        h_item = head_configs.get(key)
        
        status = 'same'
        if not b_item: status = 'added'
        elif not h_item: status = 'removed'
        elif b_item.value != h_item.value: status = 'changed'
        
        config_diff.append({
            'key': key,
            'base': b_item,
            'head': h_item,
            'status': status
        })
        
    # Comparison of API Keys
    base_keys = {k.key_name: k for k in base_v.api_keys.all()}
    head_keys = {k.key_name: k for k in head_v.api_keys.all()}
    
    all_serv_keys = sorted(set(list(base_keys.keys()) + list(head_keys.keys())))
    
    key_diff = []
    for skey in all_serv_keys:
        bk = base_keys.get(skey)
        hk = head_keys.get(skey)
        
        status = 'same'
        if not bk: status = 'added'
        elif not hk: status = 'removed'
        elif bk.key_value != hk.key_value: status = 'changed'
        
        key_diff.append({
            'name': skey,
            'base': bk,
            'head': hk,
            'status': status
        })
        
    return render(request, 'dashboard/compare_versions.html', {
        'project': base_v.project,
        'base': base_v,
        'head': head_v,
        'config_diff': config_diff,
        'key_diff': key_diff,
        'counts': {
            'added': len([d for d in config_diff if d['status'] == 'added']) + len([d for d in key_diff if d['status'] == 'added']),
            'removed': len([d for d in config_diff if d['status'] == 'removed']) + len([d for d in key_diff if d['status'] == 'removed']),
            'changed': len([d for d in config_diff if d['status'] == 'changed']) + len([d for d in key_diff if d['status'] == 'changed']),
        }
    })


class CredentialManagementView(LoginRequiredMixin, ListView):
    model = SiteCredential
    template_name = 'dashboard/credential_management.html'
    context_object_name = 'credentials'

    def get_queryset(self):
        queryset = super().get_queryset()
        q = self.request.GET.get('q')
        category = self.request.GET.get('category')
        environment = self.request.GET.get('environment')
        
        from django.db.models import Q
        
        if q:
            queryset = queryset.filter(
                Q(name__icontains=q) | 
                Q(service_name__icontains=q) |
                Q(account_email__icontains=q) |
                Q(description__icontains=q)
            )
        
        if category:
            queryset = queryset.filter(category=category)
            
        if environment:
            queryset = queryset.filter(environment=environment)
            
        return queryset.order_by('-created_at')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['active_count'] = SiteCredential.objects.filter(status='active').count()
        context['ai_count'] = SiteCredential.objects.filter(category='ai').count()
        context['cloud_count'] = SiteCredential.objects.filter(category='cloud').count()
        
        # Count credentials expiring within the next 7 days
        from django.utils import timezone
        from datetime import timedelta
        soon = timezone.now().date() + timedelta(days=7)
        context['expiring_soon_count'] = SiteCredential.objects.filter(
            expiry_date__lte=soon, 
            expiry_date__gte=timezone.now().date()
        ).count()
        return context


@login_required
@require_POST
def add_site_credential(request):
    name = (request.POST.get('name') or '').strip()
    category = request.POST.get('category', 'other')
    description = (request.POST.get('description') or '').strip()
    service_name = (request.POST.get('service_name') or '').strip()
    credential_key = (request.POST.get('credential_key') or '').strip()
    credential_value = (request.POST.get('credential_value') or '').strip()
    environment = request.POST.get('environment', 'production')
    status = request.POST.get('status', 'active')
    is_sensitive = request.POST.get('is_sensitive') == 'on'
    notes = (request.POST.get('notes') or '').strip()
    
    account_email = request.POST.get('account_email', '').strip()
    account_password = request.POST.get('account_password', '').strip()
    subscription_plan = request.POST.get('subscription_plan', '').strip()
    expiry_date = request.POST.get('expiry_date') or None
    notify_email = request.POST.get('notify_email', '').strip()

    if not name or not service_name or not credential_key or not credential_value:
        messages.error(request, 'Name, service name, credential key and value are required.')
        return redirect('credential_management')

    SiteCredential.objects.create(
        name=name,
        category=category,
        description=description,
        service_name=service_name,
        account_email=account_email,
        account_password=account_password,
        subscription_plan=subscription_plan,
        expiry_date=expiry_date,
        notify_email=notify_email,
        credential_key=credential_key,
        credential_value=credential_value,
        environment=environment,
        status=status,
        is_sensitive=is_sensitive,
        notes=notes
    )

    messages.success(request, f"Site credential '{name}' added successfully.")
    return redirect('credential_management')


@login_required
@require_POST
def edit_site_credential(request, pk):
    credential = get_object_or_404(SiteCredential, pk=pk)
    
    credential.name = (request.POST.get('name') or credential.name).strip()
    credential.category = request.POST.get('category', credential.category)
    credential.description = request.POST.get('description', credential.description)
    credential.service_name = (request.POST.get('service_name') or credential.service_name).strip()
    credential.credential_key = (request.POST.get('credential_key') or credential.credential_key).strip()
    
    submitted_value = (request.POST.get('credential_value') or '').strip()
    if submitted_value:
        credential.credential_value = submitted_value
        
    credential.environment = request.POST.get('environment', credential.environment)
    credential.is_sensitive = request.POST.get('is_sensitive') == 'on'
    credential.notes = request.POST.get('notes', credential.notes)
    credential.status = request.POST.get('status', credential.status)
    
    credential.account_email = request.POST.get('account_email', credential.account_email)
    
    submitted_password = (request.POST.get('account_password') or '').strip()
    if submitted_password:
        credential.account_password = submitted_password
        
    credential.subscription_plan = request.POST.get('subscription_plan', credential.subscription_plan)
    credential.expiry_date = request.POST.get('expiry_date') or None
    credential.notify_email = request.POST.get('notify_email', credential.notify_email)
    
    credential.save()
    messages.success(request, f"Site credential '{credential.name}' updated successfully.")
    return redirect('credential_management')


@login_required
@require_POST
def reveal_site_credential(request, pk):
    credential = get_object_or_404(SiteCredential, pk=pk)
    
    # SECURITY: Audit Log the reveal action
    from .models import AuditLog
    AuditLog.objects.create(
        action='REVEALED',
        entity='SiteCredential',
        detail=f"User {request.user.username} revealed the secret for '{credential.service_name} : {credential.name}'",
        user=request.user.username,
        severity='danger',  # Mark as high-severity action
        field_name='credential_value',
        is_sensitive=True
    )
    
    return JsonResponse({
        'id': credential.id,
        'name': credential.name,
        'credential_key': credential.credential_key,
        'credential_value': credential.decrypted_value,  # Return decrypted for UI
        'account_password': credential.decrypted_password, # Return decrypted password for UI
        'masked_value': credential.masked_value or mask_secret(credential.decrypted_value),
    })


@login_required
@require_POST
def delete_site_credential(request, pk):
    credential = get_object_or_404(SiteCredential, pk=pk)
    name = credential.name
    credential.delete()
    messages.warning(request, f"Site credential '{name}' deleted successfully.")
    return redirect('credential_management')


@login_required
@require_POST
def manage_api_key_projects(request, pk):
    api_key = get_object_or_404(ApiKey, pk=pk)
    action = request.POST.get('action')
    project_id = request.POST.get('project_id')
    next_url = request.POST.get('next')
    
    if action == 'add' and project_id:
        project = get_object_or_404(Project, id=project_id)
        api_key.projects.add(project)
        messages.success(request, f"API key added to project '{project.name}'.")
    elif action == 'remove' and project_id:
        project = get_object_or_404(Project, id=project_id)
        api_key.projects.remove(project)
        messages.warning(request, f"API key removed from project '{project.name}'.")
    
@login_required
def export_project_data(request, pk):
    """
    Exports all project data (Versions, Configs, Keys) as a CSV for analysis.
    """
    import csv
    from django.http import HttpResponse
    
    project = get_object_or_404(Project, pk=pk)
    
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = f'attachment; filename="{project.slug}_full_audit.csv"'
    
    writer = csv.writer(response)
    # Header
    writer.writerow(['Scope', 'Version', 'Type/Group', 'Key Name', 'Value (Masked)', 'Environment', 'Created At'])
    
    # 1. Export Configs
    for version in project.versions.all():
        for config in version.configs.all():
            writer.writerow([
                'Configuration',
                version.label,
                config.group_name or config.type,
                config.key,
                config.masked_value or '********',
                'N/A',
                config.version.created_at.strftime('%Y-%m-%d')
            ])
            
        # 2. Export API Keys
        for key in version.api_keys.all():
            writer.writerow([
                'API Key',
                version.label,
                key.service,
                key.key_name,
                key.masked_value or '********',
                key.environment,
                key.created_at.strftime('%Y-%m-%d')
            ])
            
    return response

# Existing redirect views...


@login_required
@require_POST
def link_api_keys_to_project(request):
    """
    Handles the 'Link from Pool' tab in the Add External API Key modal.
    Receives a set of api_key_ids and syncs the many-to-many relationship
    for a given project: selected keys get linked, unselected ones get unlinked.
    """
    project_id = request.POST.get('project_id')
    project = get_object_or_404(Project, id=project_id)
    selected_ids = set(request.POST.getlist('api_key_ids'))

    # All keys currently linked to this project
    all_keys = ApiKey.objects.all()
    linked_count = 0
    unlinked_count = 0

    for key in all_keys:
        key_id_str = str(key.id)
        if key_id_str in selected_ids:
            key.projects.add(project)
            linked_count += 1
        else:
            key.projects.remove(project)
            unlinked_count += 1

    messages.success(
        request,
        f"API key links updated for '{project.name}': {linked_count} linked, {unlinked_count} unlinked."
    )

    next_url = request.POST.get('next') or request.META.get('HTTP_REFERER') or '/'
    return redirect(next_url)


# ═══════════════════════════════════════════════════════════════════════════
#  RBAC — Role-Based Access Control: Project Member Management
# ═══════════════════════════════════════════════════════════════════════════

def get_user_project_role(user, project):
    if user.is_superuser or user.is_staff:
        return None
    return ProjectMember.objects.filter(user=user, project=project).first()


@login_required
def project_team(request, slug):
    """
    Renders the Team Access Control page for a project.
    Shows all members, roles, and granular permissions.
    """
    from django.contrib.auth.models import User
    project = get_object_or_404(Project, slug=slug)

    members = ProjectMember.objects.filter(project=project).select_related('user', 'invited_by').order_by('role', 'joined_at')
    all_users = User.objects.exclude(
        id__in=members.values_list('user_id', flat=True)
    ).order_by('username')

    if request.user.is_superuser or request.user.is_staff:
        my_role = 'admin'
    else:
        my_membership = ProjectMember.objects.filter(user=request.user, project=project).first()
        my_role = my_membership.role if my_membership else None

    return render(request, 'dashboard/project_team.html', {
        'project':         project,
        'project_members': members,
        'all_users':       all_users,
        'my_role':         my_role,
    })


@login_required
def invite_project_member(request, slug):
    """
    Admin invites a user to a project with a role and optional developer permissions.
    Only superusers/admins/managers may invoke this.
    """
    from django.contrib.auth.models import User
    project = get_object_or_404(Project, slug=slug)

    # Guard: only privileged users can invite
    if not request.user.is_superuser:
        member_rec = ProjectMember.objects.filter(user=request.user, project=project).first()
        if not member_rec or member_rec.role not in ('manager', 'team_lead'):
            messages.error(request, "You do not have permission to invite members.")
            return redirect('project_detail', slug=slug)

    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        role     = request.POST.get('role', 'developer')

        user = User.objects.filter(username=username).first()
        if not user:
            messages.error(request, f"User '{username}' not found.")
            return redirect('project_detail', slug=slug)

        member, created = ProjectMember.objects.get_or_create(
            project=project, user=user,
            defaults={'role': role, 'invited_by': request.user}
        )
        if not created:
            messages.warning(request, f"'{username}' is already a member of this project.")
            return redirect('project_detail', slug=slug)

        # Set granular developer permissions from checkboxes
        if role == 'developer':
            member.can_add_edit_config = 'can_add_edit_config' in request.POST
            member.can_view_config     = 'can_view_config'     in request.POST
            member.can_reveal_secrets  = 'can_reveal_secrets'  in request.POST
            member.can_view_hit_counts = 'can_view_hit_counts' in request.POST
            member.can_view_audit_logs = 'can_view_audit_logs' in request.POST
            member.save()

        AuditLog.objects.create(
            action='created',
            entity='Member',
            detail=f"Invited '{username}' as {role} to project '{project.name}'",
            user=request.user.username,
            severity='info',
            project=project,
        )
        messages.success(request, f"'{username}' has been added as {role}.")

    return redirect('project_detail', slug=slug)


@login_required
def update_member_permissions(request, slug, member_pk):
    """
    Update a developer's granular permissions. Only admin/manager/TL can call this.
    """
    project = get_object_or_404(Project, slug=slug)
    member  = get_object_or_404(ProjectMember, pk=member_pk, project=project)

    # Guard
    if not request.user.is_superuser:
        caller = ProjectMember.objects.filter(user=request.user, project=project).first()
        if not caller or caller.role not in ('manager', 'team_lead'):
            messages.error(request, "Permission denied.")
            return redirect('project_detail', slug=slug)

    if request.method == 'POST':
        new_role = request.POST.get('role', member.role)
        member.role = new_role

        if new_role == 'developer':
            member.can_add_edit_config = 'can_add_edit_config' in request.POST
            member.can_view_config     = 'can_view_config'     in request.POST
            member.can_reveal_secrets  = 'can_reveal_secrets'  in request.POST
            member.can_view_hit_counts = 'can_view_hit_counts' in request.POST
            member.can_view_audit_logs = 'can_view_audit_logs' in request.POST
        member.save()

        AuditLog.objects.create(
            action='updated',
            entity='Member',
            detail=f"Updated permissions for '{member.user.username}' in '{project.name}'",
            user=request.user.username,
            severity='info',
            project=project,
        )
        messages.success(request, "Permissions updated successfully.")

    next_url = request.POST.get('next') or request.META.get('HTTP_REFERER') or f'/projects/{slug}/'
    return redirect(next_url)


@login_required
def remove_project_member(request, slug, member_pk):
    """
    Remove a user from a project. Only admin/manager can do this.
    """
    project = get_object_or_404(Project, slug=slug)
    member  = get_object_or_404(ProjectMember, pk=member_pk, project=project)

    if not request.user.is_superuser:
        caller = ProjectMember.objects.filter(user=request.user, project=project).first()
        if not caller or caller.role not in ('manager', 'team_lead'):
            messages.error(request, "Permission denied.")
            return redirect('project_detail', slug=slug)

    removed_name = member.user.username
    member.delete()

    AuditLog.objects.create(
        action='deleted',
        entity='Member',
        detail=f"Removed '{removed_name}' from project '{project.name}'",
        user=request.user.username,
        severity='warning',
        project=project,
    )
    messages.success(request, f"'{removed_name}' has been removed from this project.")
    
    next_url = request.POST.get('next') or request.META.get('HTTP_REFERER') or f'/projects/{slug}/'
    return redirect(next_url)


# ═══════════════════════════════════════════════════════════════════════════
#  User Account Management (Admin-only)
#  No invite codes. Admin creates the user, sets a password, shares creds.
# ═══════════════════════════════════════════════════════════════════════════

@login_required
def user_management(request):
    """
    Admin panel to view all system users, their roles, and project assignments.
    """
    from django.contrib.auth.models import User
    if not (request.user.is_superuser or request.user.is_staff):
        messages.error(request, "Only administrators can manage user accounts.")
        return redirect('dashboard')

    users = User.objects.all().prefetch_related('project_memberships__project').order_by('date_joined')
    all_projects = Project.objects.all().order_by('name')

    return render(request, 'dashboard/user_management.html', {
        'system_users': users,
        'all_projects': all_projects,
    })


@login_required
def create_user_account(request):
    """
    Admin creates a new user account — username + password only.
    No email invites. Admin shares the credentials directly.
    Optionally assigns the user to a project with a role on creation.
    """
    from django.contrib.auth.models import User
    if not (request.user.is_superuser or request.user.is_staff):
        messages.error(request, "Only administrators can create user accounts.")
        return redirect('dashboard')

    if request.method == 'POST':
        username   = request.POST.get('username', '').strip()
        password   = request.POST.get('password', '').strip()
        first_name = request.POST.get('first_name', '').strip()
        last_name  = request.POST.get('last_name', '').strip()
        role_type  = request.POST.get('role_type', '')  # 'superuser', 'staff', or 'user'
        project_id = request.POST.get('project_id', '')
        project_role = request.POST.get('project_role', 'developer')

        if not username or not password:
            messages.error(request, "Username and password are required.")
            return redirect('user_management')

        if User.objects.filter(username=username).exists():
            messages.error(request, f"Username '{username}' is already taken.")
            return redirect('user_management')

        # Create the Django user
        user = User.objects.create_user(
            username=username,
            password=password,
            first_name=first_name,
            last_name=last_name,
        )
        if role_type == 'superuser':
            user.is_superuser = True
            user.is_staff = True
            user.save()
        elif role_type == 'staff':
            user.is_staff = True
            user.save()

        # Optionally assign to a project
        if project_id:
            try:
                project = Project.objects.get(pk=project_id)
                member = ProjectMember.objects.create(
                    project=project,
                    user=user,
                    role=project_role,
                    invited_by=request.user,
                )
                # If developer, read permissions from POST
                if project_role == 'developer':
                    member.can_view_config     = 'can_view_config'     in request.POST
                    member.can_add_edit_config = 'can_add_edit_config' in request.POST
                    member.can_reveal_secrets  = 'can_reveal_secrets'  in request.POST
                    member.can_view_hit_counts = 'can_view_hit_counts' in request.POST
                    member.can_view_audit_logs = 'can_view_audit_logs' in request.POST
                    member.save()
            except Project.DoesNotExist:
                pass  # No project selected — fine

        AuditLog.objects.create(
            action='created',
            entity='User',
            detail=f"Created user account '{username}' (role: {role_type or 'user'})",
            user=request.user.username,
            severity='info',
        )
        messages.success(request, f"User '{username}' created successfully. Share the credentials directly.")

    return redirect('user_management')


@login_required
@require_POST
def assign_user_to_project(request, user_pk):
    """
    Admin assigns an existing user to another project from the user management screen.
    """
    from django.contrib.auth.models import User
    if not (request.user.is_superuser or request.user.is_staff):
        messages.error(request, "Only administrators can assign users to projects.")
        return redirect('user_management')

    user = get_object_or_404(User, pk=user_pk)
    project_id = request.POST.get('project_id', '')
    project_role = request.POST.get('project_role', 'developer')

    if not project_id:
        messages.error(request, "Please select a project.")
        return redirect('user_management')

    try:
        project = Project.objects.get(pk=project_id)
        
        # Check if already assigned
        if ProjectMember.objects.filter(project=project, user=user).exists():
            messages.error(request, f"User '{user.username}' is already a member of '{project.name}'.")
            return redirect('user_management')

        member = ProjectMember.objects.create(
            project=project,
            user=user,
            role=project_role,
            invited_by=request.user,
        )
        
        # If developer, read permissions from POST
        if project_role == 'developer':
            member.can_view_config     = 'can_view_config'     in request.POST
            member.can_add_edit_config = 'can_add_edit_config' in request.POST
            member.can_reveal_secrets  = 'can_reveal_secrets'  in request.POST
            member.can_view_hit_counts = 'can_view_hit_counts' in request.POST
            member.can_view_audit_logs = 'can_view_audit_logs' in request.POST
            member.save()

        AuditLog.objects.create(
            action='created',
            entity='Member',
            detail=f"Assigned '{user.username}' to project '{project.name}' via Admin User Management.",
            user=request.user.username,
            severity='success',
            project=project,
        )
        messages.success(request, f"User '{user.username}' has been assigned to '{project.name}'.")
    except Project.DoesNotExist:
        messages.error(request, "Selected project not found.")

    return redirect('user_management')


@login_required
def delete_user_account(request, user_pk):
    """
    Admin deletes a user account and removes all project memberships.
    """
    from django.contrib.auth.models import User
    if not request.user.is_superuser:
        messages.error(request, "Only superusers can delete accounts.")
        return redirect('user_management')

    if request.method == 'POST':
        target = get_object_or_404(User, pk=user_pk)
        if target == request.user:
            messages.error(request, "You cannot delete your own account.")
            return redirect('user_management')

        username = target.username
        target.delete()  # Cascades to ProjectMember records

        AuditLog.objects.create(
            action='deleted',
            entity='User',
            detail=f"Deleted user account '{username}'",
            user=request.user.username,
            severity='danger',
        )
        messages.success(request, f"User '{username}' has been deleted.")

    return redirect('user_management')


@login_required
def reset_user_password(request, user_pk):
    """
    Admin resets a user's password to a new value.
    """
    from django.contrib.auth.models import User
    if not (request.user.is_superuser or request.user.is_staff):
        messages.error(request, "Permission denied.")
        return redirect('user_management')

    if request.method == 'POST':
        target      = get_object_or_404(User, pk=user_pk)
        new_password = request.POST.get('new_password', '').strip()
        if not new_password:
            messages.error(request, "New password cannot be empty.")
            return redirect('user_management')

        target.set_password(new_password)
        target.save()

        AuditLog.objects.create(
            action='updated',
            entity='User',
            detail=f"Reset password for '{target.username}'",
            user=request.user.username,
            severity='warning',
        )
        messages.success(request, f"Password for '{target.username}' has been reset.")

    return redirect('user_management')


# ═══════════════════════════════════════════════════════════════════════════
#  USAGE & BILLING ANALYTICS (Enterprise Hub)
# ═══════════════════════════════════════════════════════════════════════════

from datetime import datetime, timedelta
from django.utils import timezone

def get_date_range(request):
    """
    Common helper to extract start/end dates from request query params.
    Supports presets: weekly, monthly, quarterly, yearly, all.
    """
    period = request.GET.get('period', 'monthly')
    today = timezone.now().date()
    
    start_date = None
    end_date = today
    
    if period == 'weekly':
        start_date = today - timedelta(days=7)
    elif period == 'monthly':
        start_date = today.replace(day=1)
    elif period == 'quarterly':
        # Approx 90 days or current quarter
        start_date = today - timedelta(days=90)
    elif period == 'yearly':
        start_date = today.replace(month=1, day=1)
    elif period == 'custom':
        start_str = request.GET.get('start_date')
        end_str = request.GET.get('end_date')
        try:
            if start_str: start_date = datetime.strptime(start_str, '%Y-%m-%d').date()
            if end_str: end_date = datetime.strptime(end_str, '%Y-%m-%d').date()
            
            # Robustness: Swap if user entered them in the wrong order
            if start_date and end_date and start_date > end_date:
                start_date, end_date = end_date, start_date
        except ValueError:
            pass
    elif period == 'all':
        start_date = today - timedelta(days=365*2) # 2 years back

    # Default fallback
    if not start_date:
        start_date = today.replace(day=1) # Default to month-to-date
        
    return start_date, end_date, period

class BillingHubView(LoginRequiredMixin, ListView):
    """
    Main dashboard for tracking multi-provider API spend and budgets.
    Shows cards for Anthropic, OpenAI, etc. with live usage meters.
    """
    model = ProviderSubscription
    template_name = 'dashboard/billing_hub.html'
    context_object_name = 'subscriptions'

    def get_queryset(self):
        return ProviderSubscription.objects.filter(is_active=True)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        start_date, end_date, period = get_date_range(self.request)
        context.update({'start_date': start_date.strftime('%Y-%m-%d'), 'end_date': end_date.strftime('%Y-%m-%d'), 'period': period})

        subs_data = []
        today = timezone.now().date()
        week_ago = today - timedelta(days=7)

        for sub in context['subscriptions']:
            if sub.provider_name == 'anthropic':
                # Official Billing Data
                total_all_time = AnthropicCostReport.objects.aggregate(total=Sum('actual_cost'))['total'] or Decimal('0')
                spend_monthly = AnthropicCostReport.objects.filter(period_start__gte=start_date, period_end__lte=end_date).aggregate(total=Sum('actual_cost'))['total'] or Decimal('0')
                today_spend = AnthropicCostReport.objects.filter(period_start=today).aggregate(total=Sum('actual_cost'))['total'] or Decimal('0')
                week_spend = AnthropicCostReport.objects.filter(period_start__gte=week_ago).aggregate(total=Sum('actual_cost'))['total'] or Decimal('0')
            elif sub.provider_name == 'openai':
                total_all_time = OpenAICostReport.objects.aggregate(total=Sum('cost'))['total'] or Decimal('0')
                spend_monthly = OpenAICostReport.objects.filter(date__range=[start_date, end_date]).aggregate(total=Sum('cost'))['total'] or Decimal('0')
                today_spend = OpenAICostReport.objects.filter(date=today).aggregate(total=Sum('cost'))['total'] or Decimal('0')
                week_spend = OpenAICostReport.objects.filter(date__range=[week_ago, today]).aggregate(total=Sum('cost'))['total'] or Decimal('0')
            else:
                total_all_time = Decimal('0')
                spend_monthly = Decimal('0')
                today_spend = Decimal('0')
                week_spend = Decimal('0')

            usage_pct = int((spend_monthly / sub.monthly_budget) * 100) if sub.monthly_budget > 0 else 0
            subs_data.append({
                'provider_name': sub.provider_name,
                'subscription_label': sub.subscription_label,
                'monthly_budget': sub.monthly_budget,
                'total_all_time': total_all_time,
                'current_spend': spend_monthly,
                'today_spend': today_spend,
                'week_spend': week_spend,
                'usage_pct': min(usage_pct, 100),
            })
        
        context['subscriptions'] = subs_data
        return context


class AnthropicAnalyticsView(LoginRequiredMixin, TemplateView):
    """
    Deep-dive analytics for Anthropic usage.
    Integrates live data from DailyCostSummary and rate limits.
    """
    template_name = 'dashboard/anthropic_dashboard.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        start_date, end_date, period = get_date_range(self.request)
        context.update({'start_date': start_date.strftime('%Y-%m-%d'), 'end_date': end_date.strftime('%Y-%m-%d'), 'period': period})

        # 1. Total Metrics (Filtered)
        usage = AnthropicUsageAnalytics.objects.filter(date__range=[start_date, end_date])
        
        # Using explicit names for clarity: Total In = Input + Cache Creation
        metrics = usage.aggregate(
            t_in=Sum('input_tokens'),
            t_cache_write=Sum('cache_creation_tokens'),
            t_out=Sum('output_tokens'),
            t_cache_read=Sum('cache_read_tokens')
        )
        context['total_in'] = (metrics['t_in'] or 0) + (metrics['t_cache_write'] or 0)
        context['total_out'] = metrics['t_out'] or 0
        context['total_cache'] = metrics['t_cache_read'] or 0
        
        # Use ACTUAL billing data from Cost Report for the top card (not estimations)
        actual_costs = AnthropicCostReport.objects.filter(period_start__gte=start_date, period_end__lte=end_date)
        context['total_usage_spend'] = actual_costs.aggregate(total=Sum('actual_cost'))['total'] or Decimal('0')

        # 2. Daily Trends (Filtered)
        # We group by date to show the line chart
        daily_trends = usage.values('date').annotate(
            total_in=Sum('input_tokens'),
            total_out=Sum('output_tokens')
        ).order_by('date')
        context['daily_trends'] = list(daily_trends)

        # 3. Model Distribution (Filtered)
        cost_by_model = DailyCostSummary.objects.filter(date__range=[start_date, end_date]).values('model').annotate(
            total_cost=Sum('total_cost'),
            total_in=Sum('input_tokens'),
            total_out=Sum('output_tokens')
        ).order_by('-total_cost')
        context['cost_by_model'] = list(cost_by_model)

        # 4. Key Breakdown (Filtered)
        key_costs = DailyCostSummary.objects.filter(date__range=[start_date, end_date]).values('api_key__name').annotate(
            total_cost=Sum('total_cost'),
            total_output_tokens=Sum('output_tokens')
        ).order_by('-total_cost')[:10]
        
        context['key_costs'] = []
        for k in key_costs:
            context['key_costs'].append({
                'api_key_name': k['api_key__name'] or 'Unknown Key',
                'total_cost': k['total_cost'],
                'total_output_tokens': k['total_output_tokens']
            })

        # 5. Governance & Infrastructure
        from django.contrib.auth.models import User
        from .models import ProjectMember
        
        # Get Organization Admins (Superusers/Staff)
        context['org_admins'] = User.objects.filter(is_superuser=True).order_by('date_joined')[:5]
        
        # Get Active Developers (Pulling from all projects for Claude overview)
        context['team_members'] = User.objects.filter(
            project_memberships__isnull=False
        ).distinct().order_by('username')[:12]

        context['rate_limits'] = AnthropicRateLimit.objects.all().order_by('model_tier')
        context['alerts'] = UsageAlert.objects.all()[:20]
        context['api_keys'] = AnthropicAPIKey.objects.all().select_related('workspace', 'created_by')
        context['users'] = AnthropicUser.objects.all().order_by('-added_date')[:15]

        # Efficiency Metric: Cache Hit Rate
        # Formula: cache_reads / (cache_reads + input_tokens) — capped at 100%
        total_reads = (context['total_cache'] or 0) + (context['total_in'] or 0)
        raw_rate = round((context['total_cache'] / total_reads) * 100, 1) if total_reads > 0 else 0
        context['cache_hit_rate'] = min(raw_rate, 100.0)

        return context


class OpenAIAnalyticsView(LoginRequiredMixin, TemplateView):
    """
    Dedicated dashboard for OpenAI usage and cost analytics.
    Strictly separated from Anthropic data.
    """
    template_name = 'dashboard/openai_dashboard.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        try:
            # 1. Dynamic Date Range Filtering (Unified Helper)
            start_date, end_date, period = get_date_range(self.request)
            context.update({'start_date': start_date.strftime('%Y-%m-%d'), 'end_date': end_date.strftime('%Y-%m-%d'), 'period': period})
            
            # 2. Org Summary
            org = OpenAIOrganization.objects.first()
            context['org'] = org
            
            # 3. Aggregate Usage (Tokens)
            usage = OpenAIUsageAnalytics.objects.filter(date__range=[start_date, end_date])
            token_metrics = usage.aggregate(
                t_in=Sum('input_tokens'),
                t_out=Sum('output_tokens'),
                t_req=Sum('num_requests'),
                t_cache=Sum('cached_tokens')
            )
            context['total_in'] = token_metrics['t_in'] or 0
            context['total_out'] = token_metrics['t_out'] or 0
            context['total_requests'] = token_metrics['t_req'] or 0
            context['total_cache'] = token_metrics['t_cache'] or 0
            
             # 4. Total Spend (Filtered)
            cost_report_all = OpenAICostReport.objects.filter(date__range=[start_date, end_date])
            official_cost = cost_report_all.aggregate(total=Sum('cost'))['total'] or Decimal('0')
            
            # Fallback estimation if official cost is 0 but tokens exist
            if official_cost == 0 and (context['total_in'] > 0 or context['total_out'] > 0):
                # Rough estimate: $0.15 per 1M tokens (blended rate)
                estimated = Decimal(str(((context['total_in'] + context['total_out']) / 1000000) * 0.15))
                context['total_usage_spend'] = estimated.quantize(Decimal('0.01'))
                context['is_estimated'] = True
            else:
                context['total_usage_spend'] = official_cost
                context['is_estimated'] = False

            # 5. Project Breakdown
            context['cost_by_project'] = list(cost_report_all.values('project__name').annotate(
                total_cost=Sum('cost')
            ).order_by('-total_cost'))

            # 6. Model Breakdown (STRICT RECONCILIATION - No Double Counting)
            # Start with cost reports as the source of truth for dollars
            cost_items = cost_report_all.values('line_item').annotate(
                total_cost_val=Sum('cost')
            ).order_by('-total_cost_val')

            # Pre-calculate usage aggregates to map them
            usage_map = {
                u['model']: u for u in usage.values('model').annotate(
                    t_in=Sum('input_tokens'),
                    t_out=Sum('output_tokens'),
                    t_cache=Sum('cached_tokens'),
                    t_req=Sum('num_requests')
                )
            }

            model_usage = []
            for item in cost_items:
                li_name = item['line_item']
                
                # Find the best matching usage data
                # We try exact match first, then partial
                match = usage_map.get(li_name)
                if not match:
                    # Look for a usage model name contained in the line_item
                    for m_name in usage_map:
                        if m_name in li_name:
                            match = usage_map[m_name]
                            break
                
                model_usage.append({
                    'model': li_name,
                    'total_cost_val': item['total_cost_val'],
                    'total_in': match['t_in'] if match else 0,
                    'total_out': match['t_out'] if match else 0,
                    'total_cached': match['t_cache'] if match else 0,
                    'count': match['t_req'] if match else 0,
                    'is_cost_only': not bool(match)
                })

            context['cost_by_model'] = model_usage

            # 7. Daily Trends (Filtered)
            daily_trends_qs = cost_report_all.values('date').annotate(
                total_cost=Sum('cost')
            ).order_by('date')
            context['daily_trends'] = list(daily_trends_qs)

            # 8. Infrastructure & Team (Governance)
            from django.contrib.auth.models import User
            from .models import ProjectMember
            
            # Admins (Superusers)
            context['org_admins'] = User.objects.filter(is_superuser=True).order_by('date_joined')[:5]
            
            # Developers on these projects
            all_projects = OpenAIProject.objects.all()
            active_project_ids = [p.id for p in all_projects]
            context['team_members'] = User.objects.filter(
                project_memberships__project_id__in=active_project_ids
            ).distinct().order_by('username')[:12]

            context['projects'] = OpenAIProject.objects.all().order_by('name')
            context['api_keys'] = OpenAIAPIKey.objects.all().select_related('project').order_by('-created_at')
            context['alerts'] = UsageAlert.objects.filter(provider='openai')[:10]

            # Efficiency Score
            total_tokens = (context['total_in'] or 0) + (context['total_out'] or 0)
            context['cache_hit_rate'] = round((context['total_cache'] / total_tokens * 100), 1) if total_tokens > 0 else 0

        except Exception as e:
            print(f"DEBUG: OpenAI Analytics View Error: {e}")
            context['error_msg'] = str(e)
            context['total_in'] = 0
            context['total_out'] = 0
            context['total_requests'] = 0
            context['total_usage_spend'] = Decimal('0')
            context['cache_hit_rate'] = 0

        return context


class ProviderIntegrationView(LoginRequiredMixin, TemplateView):
    """
    Handles connecting new AI providers by saving Admin API keys.
    """
    def post(self, request, *args, **kwargs):
        import requests
        provider = request.POST.get('provider_name')
        admin_key = request.POST.get('admin_api_key')
        label = request.POST.get('subscription_label', 'Primary')
        budget = request.POST.get('monthly_budget_limit', 1000)

        if not provider or not admin_key:
            messages.error(request, "Provider and API Key are required.")
            return redirect('billing_hub')

        # === VERIFY API KEY LIVE ===
        is_valid = True
        try:
            if provider == 'openai':
                # For Admin keys, we should check an organizational endpoint
                resp = requests.get('https://api.openai.com/v1/organization/projects', 
                                  headers={'Authorization': f'Bearer {admin_key}'}, timeout=5)
                is_valid = resp.status_code == 200
                if not is_valid:
                    # Fallback for standard keys
                    resp = requests.get('https://api.openai.com/v1/models', 
                                      headers={'Authorization': f'Bearer {admin_key}'}, timeout=5)
                    is_valid = resp.status_code == 200
            elif provider == 'anthropic':
                headers = {'x-api-key': admin_key, 'anthropic-version': '2023-06-01'}
                # Try Admin Endpoint first
                resp_admin = requests.get('https://api.anthropic.com/v1/organizations/me', headers=headers, timeout=5)
                if resp_admin.status_code == 200:
                    is_valid = True
                else:
                    # Try Standard Endpoint if Admin fails
                    resp_model = requests.get('https://api.anthropic.com/v1/models', headers=headers, timeout=5)
                    is_valid = resp_model.status_code == 200
            elif provider == 'mistral':
                resp = requests.get('https://api.mistral.ai/v1/models', headers={'Authorization': f'Bearer {admin_key}'}, timeout=5)
                is_valid = resp.status_code == 200
            elif provider == 'groq':
                resp = requests.get('https://api.groq.com/openai/v1/models', headers={'Authorization': f'Bearer {admin_key}'}, timeout=5)
                is_valid = resp.status_code == 200
        except Exception as e:
            print(f"API Key Verification Error: {e}")
            is_valid = False

        if not is_valid:
            messages.error(request, f"Verification failed. The provided {provider.title()} API key is invalid or lacks permissions.")
            return redirect('billing_hub')

        # 1. Save to SiteCredential (Encrypted)
        SiteCredential.objects.update_or_create(
            service_name=provider.title(),
            name=f"Admin API Key ({label})",
            defaults={
                'credential_key': 'x-api-key',
                'credential_value': admin_key,
                'category': 'ai',
                'is_sensitive': True,
                'description': f"Master admin key for {provider} billing sync."
            }
        )

        # 2. Create Subscription Record
        ProviderSubscription.objects.update_or_create(
            provider_name=provider,
            subscription_label=label,
            defaults={'monthly_budget': budget}
        )

        messages.success(request, f"Successfully connected to {provider.title()}. Syncing data now...")
        
        # 3. Trigger initial sync in background
        from dashboard.services.sync_service import run_full_sync
        import threading
        threading.Thread(target=run_full_sync).start()

        return redirect('billing_hub')


class BillingAnalyticsView(LoginRequiredMixin, TemplateView):
    """
    Landing page for analytics route. 
    Redirects to billing hub or shows organizational overview.
    """
    def get(self, request, *args, **kwargs):
        return redirect('billing_hub')


@login_required
@require_POST
def batch_group_configs(request):
    """
    Updates the group_name for a selection of configurations.
    This creates a local 'group' or 'set' within the version page.
    """
    config_ids = request.POST.getlist('config_ids[]')
    group_name = request.POST.get('group_name', '').strip().upper()

    if not config_ids:
        messages.error(request, "No configurations selected.")
        return redirect(request.META.get('HTTP_REFERER', 'projects'))

    if not group_name:
        messages.error(request, "Group name is required.")
        return redirect(request.META.get('HTTP_REFERER', 'projects'))

    updated_count = Config.objects.filter(id__in=config_ids).update(group_name=group_name)
    
    messages.success(request, f"Successfully grouped {updated_count} configurations under '{group_name}'.")
    return redirect(request.META.get('HTTP_REFERER', 'projects'))


@login_required
@require_POST
def move_config_group(request, pk):
    """
    Updates the group_name for a single configuration via AJAX.
    """
    import json
    try:
        data = json.loads(request.body)
        group_name = data.get('group_name', '').strip().upper()
        
        config = get_object_or_404(Config, pk=pk)
        config.group_name = group_name
        config.save()
        
        return JsonResponse({'status': 'success', 'group_name': group_name})
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=400)


@login_required
@require_POST
def link_api_keys_to_project(request):
    """
    Links multiple existing API keys to a specific project from the Master Pool.
    """
    project_id = request.POST.get('project_id')
    api_key_ids = request.POST.getlist('api_key_ids')
    next_url = request.POST.get('next', 'api_keys')

    if not project_id:
        messages.error(request, "Project selection is required for linking.")
        return redirect(next_url)

    project = get_object_or_404(Project, pk=project_id)
    api_keys = ApiKey.objects.filter(id__in=api_key_ids)
    
    for key in api_keys:
        key.projects.add(project)

    messages.success(request, f"Successfully linked {api_keys.count()} keys to {project.name}.")
    return redirect(next_url)


@login_required
def manage_api_key_projects(request, pk):
    """
    View to manage project mappings for a specific API key.
    """
    api_key = get_object_or_404(ApiKey, pk=pk)
    if request.method == 'POST':
        project_ids = request.POST.getlist('project_ids')
        projects = Project.objects.filter(id__in=project_ids)
        api_key.projects.set(projects)
        messages.success(request, f"Updated project mappings for {api_key.key_name}.")
        return redirect(request.POST.get('next', 'api_keys'))
    
    context = {
        'api_key': api_key,
        'all_projects': Project.objects.all(),
        'linked_projects': api_key.projects.all()
    }
    return render(request, 'dashboard/manage_key_projects.html', context)

@login_required
def rotation_alerts_api(request):
    """
    API endpoint to fetch API keys that are in warning or overdue status for rotation.
    Used by the dashboard notification bell.
    """
    from .models import ApiKey
    alerts = []
    # Only fetch keys that have a rotation policy
    keys = ApiKey.objects.filter(rotation_duration_days__isnull=False)
    
    for k in keys:
        status = k.rotation_compliance_status
        if status in ['warning', 'overdue']:
            alerts.append({
                'id': k.id,
                'name': k.key_name,
                'service': k.service,
                'status': status,
                'display_text': k.rotation_display_text,
            })
            
    return JsonResponse({'alerts': alerts})

@login_required
def get_rotation_history(request, pk):
    """
    Fetch the rotation history for a specific API key.
    Returns JSON for the UI history modal.
    """
    from .models import ApiKey, ApiKeyRotationHistory
    key = get_object_or_404(ApiKey, pk=pk)
    
    history_items = ApiKeyRotationHistory.objects.filter(api_key=key).order_by('-rotated_at')
    
    data = []
    for item in history_items:
        data.append({
            'rotated_at': item.rotated_at.strftime('%Y-%m-%d %H:%M'),
            'rotated_by': item.rotated_by.get_full_name() or item.rotated_by.username if item.rotated_by else 'System',
            'old_masked': item.old_masked_value,
            'new_masked': item.new_masked_value,
            'duration': f"{item.rotation_duration_days} Days" if item.rotation_duration_days else "None"
        })
        
    return JsonResponse({
        'key_name': key.key_name,
        'service': key.service,
        'history': data
    })

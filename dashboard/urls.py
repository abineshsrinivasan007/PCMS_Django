from django.urls import path
from . import views
from django.contrib.auth import views as auth_views

urlpatterns = [
    # The STARTING root URL is now the Login page
    path('', auth_views.LoginView.as_view(template_name='dashboard/login.html', redirect_authenticated_user=True), name='login'),
    
    # Internal Dashboard/Portal
    path('dashboard/', views.DashboardView.as_view(), name='dashboard'),
    path('projects/', views.ProjectListView.as_view(), name='projects'),
    path('projects/create/', views.create_project, name='create_project'),
    path('projects/<int:pk>/edit/', views.edit_project, name='edit_project'),
    path('projects/<int:pk>/export/', views.export_project_data, name='export_project_data'),
    path('projects/<int:pk>/delete/', views.delete_project, name='delete_project'),
    path('projects/<int:project_id>/clients/<int:client_id>/toggle/', views.toggle_project_client, name='toggle_project_client'),
    path('api-keys/<int:pk>/edit/', views.edit_api_key, name='edit_api_key'),
    path('api-keys/<int:pk>/reveal/', views.reveal_api_key, name='reveal_api_key'),
    path('api-keys/<int:pk>/rotate/', views.rotate_api_key, name='rotate_api_key'),
    path('api-keys/<int:pk>/delete/', views.delete_api_key, name='delete_api_key'),
    path('configs/<int:pk>/edit/', views.edit_config, name='edit_config'),
    path('configs/<int:pk>/reveal/', views.reveal_config, name='reveal_config'),
    path('configs/<int:pk>/delete/', views.delete_config, name='delete_config'),
    path('versions/create/', views.create_version, name='create_version'),
    path('versions/<int:pk>/edit/', views.edit_version, name='edit_version'),
    path('versions/<int:pk>/mark-deprecated/', views.mark_version_deprecated, name='mark_version_deprecated'),
    path('versions/<int:pk>/set-primary/', views.set_primary_version, name='set_primary_version'),
    path('versions/<int:pk>/clone/', views.clone_version, name='clone_version'),
    path('versions/compare/', views.compare_versions, name='compare_versions'),
    path('projects/<path:slug>/compare/', views.compare_versions, name='compare_selection'),
    path('versions/<int:pk>/delete/', views.delete_version, name='delete_version'),
    path('api-keys/add/', views.add_api_key, name='add_api_key'),
    path('configs/add/', views.add_config, name='add_config'),
    path('clients/create/', views.create_client, name='create_client'),
    path('clients/<int:pk>/delete/', views.delete_client, name='delete_client'),
    path('api/v1/config/', views.fetch_config_api, name='fetch_config_api'),
    path('api/v1/log-api-hit/', views.log_api_key_usage, name='log_api_key_usage'),
    # ── RBAC: Project Member Management ───────────────────────────────────
    path('projects/<path:slug>/members/', views.project_team, name='project_team'),
    path('projects/<path:slug>/members/add/', views.invite_project_member, name='invite_project_member'),
    path('projects/<path:slug>/members/<int:member_pk>/update/', views.update_member_permissions, name='update_member_permissions'),
    path('projects/<path:slug>/members/<int:member_pk>/remove/', views.remove_project_member, name='remove_project_member'),

    path('projects/<path:slug>/', views.ProjectDetailView.as_view(), name='project_detail'),
    path('projects/<path:slug>/activity/', views.project_activity, name='project_activity'),
    path('versions/<int:pk>/', views.VersionDetailView.as_view(), name='version_detail'),
    path('clients/', views.ClientListView.as_view(), name='clients'),
    path('clients/<int:pk>/', views.ClientDetailView.as_view(), name='client_detail'),
    path('api-keys/', views.ApiKeysListView.as_view(), name='api_keys'),
    path('hit-count/', views.HitCountView.as_view(), name='hit_count'),
    path('hit-count/reset/', views.reset_hit_counts, name='reset_hit_counts'),
    path('analytics/', views.BillingAnalyticsView.as_view(), name='analytics'),
    path('billing/', views.BillingHubView.as_view(), name='billing_hub'),
    path('billing/connect/', views.ProviderIntegrationView.as_view(), name='connect_provider'),
    path('anthropic/', views.AnthropicAnalyticsView.as_view(), name='anthropic_analytics'),
    path('openai/', views.OpenAIAnalyticsView.as_view(), name='openai_analytics'),
    path('audit-logs/', views.AuditLogsListView.as_view(), name='audit_logs'),
    path('team/', views.TeamListView.as_view(), name='team'),
    path('templates/', views.ConfigTemplateListView.as_view(), name='manage_templates'),
    path('templates/create/', views.create_config_template, name='create_config_template'),
    path('configs/batch-group/', views.batch_group_configs, name='batch_group_configs'),
    path('configs/<int:pk>/move/', views.move_config_group, name='move_config_group'),
    path('templates/<int:pk>/edit/', views.edit_config_template, name='edit_config_template'),
    path('templates/<int:pk>/delete/', views.delete_config_template, name='delete_config_template'),
    path('credential-management/', views.CredentialManagementView.as_view(), name='credential_management'),
    path('credentials/add/', views.add_site_credential, name='add_site_credential'),
    path('credentials/<int:pk>/edit/', views.edit_site_credential, name='edit_site_credential'),
    path('credentials/<int:pk>/reveal/', views.reveal_site_credential, name='reveal_site_credential'),
    path('credentials/<int:pk>/delete/', views.delete_site_credential, name='delete_site_credential'),
    path('api-keys/<int:pk>/manage-projects/', views.manage_api_key_projects, name='manage_api_key_projects'),
    path('api-keys/link-to-project/', views.link_api_keys_to_project, name='link_api_keys_to_project'),
    

    # ── User Account Management (Admin only) ──────────────────────────
    path('users/', views.user_management, name='user_management'),
    path('users/create/', views.create_user_account, name='create_user_account'),
    path('users/<int:user_pk>/delete/', views.delete_user_account, name='delete_user_account'),
    path('users/<int:user_pk>/reset-password/', views.reset_user_password, name='reset_user_password'),
    path('users/<int:user_pk>/assign-project/', views.assign_user_to_project, name='assign_user_to_project'),
    
    # Standard Login/Logout
    path('login/', auth_views.LoginView.as_view(template_name='dashboard/login.html', redirect_authenticated_user=True), name='login-alias'),
    path('logout/', auth_views.LogoutView.as_view(next_page='login'), name='logout'),
]

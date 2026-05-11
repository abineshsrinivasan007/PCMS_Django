import requests
import datetime
import urllib.parse
from django.db import transaction
from dashboard.models import (
    SiteCredential, 
    AnthropicOrganization,
    AnthropicUser,
    AnthropicWorkspace,
    AnthropicAPIKey,
    AnthropicUsageAnalytics
)

class AnthropicAdminSyncService:
    @staticmethod
    def get_admin_key():
        cred = SiteCredential.objects.filter(
            service_name__icontains="Anthropic",
            name__icontains="Admin"
        ).first()
        if not cred:
            raise ValueError("No Anthropic Admin credential found in the database.")
        return cred.decrypted_value

    @staticmethod
    def get_headers():
        return {
            "x-api-key": AnthropicAdminSyncService.get_admin_key(),
            "anthropic-version": "2023-06-01",
            "content-type": "application/json"
        }

    @staticmethod
    def sync_all():
        print("[*] Starting Anthropic Admin Sync...")
        with transaction.atomic():
            AnthropicAdminSyncService.sync_users()
            AnthropicAdminSyncService.sync_workspaces()
            AnthropicAdminSyncService.sync_api_keys()
            AnthropicAdminSyncService.sync_organization_and_usage()
        print("[*] Sync complete!")

    @staticmethod
    def sync_users():
        print("[*] Syncing Users...")
        response = requests.get("https://api.anthropic.com/v1/organizations/users?limit=100", headers=AnthropicAdminSyncService.get_headers())
        if response.status_code == 200:
            users = response.json().get("data", [])
            for u in users:
                added_date = u.get("added_at")
                if added_date:
                    try:
                        added_date = datetime.datetime.fromisoformat(added_date.replace('Z', '+00:00'))
                    except ValueError:
                        added_date = None
                
                AnthropicUser.objects.update_or_create(
                    user_id=u["id"],
                    defaults={
                        "name": u.get("name"),
                        "email": u.get("email"),
                        "role": u.get("role"),
                        "added_date": added_date
                    }
                )

    @staticmethod
    def sync_workspaces():
        print("[*] Syncing Workspaces...")
        response = requests.get("https://api.anthropic.com/v1/organizations/workspaces?limit=100", headers=AnthropicAdminSyncService.get_headers())
        if response.status_code == 200:
            workspaces = response.json().get("data", [])
            for w in workspaces:
                created_at = w.get("created_at")
                if created_at:
                    try:
                        created_at = datetime.datetime.fromisoformat(created_at.replace('Z', '+00:00'))
                    except ValueError:
                        created_at = None
                
                AnthropicWorkspace.objects.update_or_create(
                    workspace_id=w["id"],
                    defaults={
                        "name": w.get("name"),
                        "created_at": created_at
                    }
                )

    @staticmethod
    def sync_api_keys():
        print("[*] Syncing API Keys...")
        response = requests.get("https://api.anthropic.com/v1/organizations/api_keys?limit=100", headers=AnthropicAdminSyncService.get_headers())
        if response.status_code == 200:
            keys = response.json().get("data", [])
            for k in keys:
                created_by = None
                if k.get("created_by"):
                    created_by = AnthropicUser.objects.filter(user_id=k.get("created_by")).first()
                
                workspace = None
                if k.get("workspace_id"):
                    workspace = AnthropicWorkspace.objects.filter(workspace_id=k.get("workspace_id")).first()
                
                created_at = k.get("created_at")
                if created_at:
                    try:
                        created_at = datetime.datetime.fromisoformat(created_at.replace('Z', '+00:00'))
                    except ValueError:
                        created_at = None

                AnthropicAPIKey.objects.update_or_create(
                    key_id=k["id"],
                    defaults={
                        "name": k.get("name", "Unknown"),
                        "status": k.get("status", "unknown"),
                        "created_by": created_by,
                        "workspace": workspace,
                        "created_at": created_at
                    }
                )

    @staticmethod
    def sync_organization_and_usage():
        print("[*] Syncing Organization and Usage Analytics...")
        
        # Org Info
        org_response = requests.get("https://api.anthropic.com/v1/organizations/me", headers=AnthropicAdminSyncService.get_headers())
        org_name = "Anthropic Organization"
        if org_response.status_code == 200:
            org_name = org_response.json().get("name", org_name)
        
        org, _ = AnthropicOrganization.objects.get_or_create(id=1)
        org.name = org_name
        org.total_users = AnthropicUser.objects.count()
        org.total_api_keys = AnthropicAPIKey.objects.count()
        org.total_workspaces = AnthropicWorkspace.objects.count()

        # Usage
        end_date = datetime.datetime.now(datetime.timezone.utc)
        start_date = end_date - datetime.timedelta(days=30)
        start_str = start_date.strftime("%Y-%m-%dT00:00:00Z")
        end_str = end_date.strftime("%Y-%m-%dT23:59:59Z")

        base_url = (
            "https://api.anthropic.com/v1/organizations/usage_report/messages"
            f"?starting_at={urllib.parse.quote(start_str)}"
            f"&ending_at={urllib.parse.quote(end_str)}"
            f"&bucket_width=1d"
            f"&group_by[]=api_key_id"
            f"&group_by[]=model"
        )

        page = None
        all_usage_data = []

        while True:
            url = base_url
            if page:
                url += f"&page={page}"
            
            response = requests.get(url, headers=AnthropicAdminSyncService.get_headers())
            if response.status_code != 200:
                print(f"Error fetching usage: {response.text}")
                break

            data = response.json()
            for bucket in data.get("data", []):
                usage_date = datetime.datetime.strptime(bucket["starting_at"][:10], "%Y-%m-%d").date()
                
                for item in bucket.get("results", []):
                    api_key_id = item.get("api_key_id")
                    api_key = AnthropicAPIKey.objects.filter(key_id=api_key_id).first() if api_key_id else None
                    model_name = item.get("model", "unknown-model")
                    
                    input_tokens = item.get("uncached_input_tokens", 0)
                    output_tokens = item.get("output_tokens", 0)
                    cache_read_tokens = item.get("cache_read_input_tokens", 0)
                    cache_creation_tokens = item.get("cache_creation", {}).get("ephemeral_5m_input_tokens", 0) if isinstance(item.get("cache_creation"), dict) else 0
                    web_search_requests = item.get("server_tool_use", {}).get("web_search_requests", 0) if isinstance(item.get("server_tool_use"), dict) else 0

                    if input_tokens == 0 and output_tokens == 0 and cache_read_tokens == 0 and web_search_requests == 0:
                        continue

                    AnthropicUsageAnalytics.objects.update_or_create(
                        date=usage_date,
                        api_key=api_key,
                        model=model_name,
                        defaults={
                            "input_tokens": input_tokens,
                            "output_tokens": output_tokens,
                            "cache_read_tokens": cache_read_tokens,
                            "cache_creation_tokens": cache_creation_tokens,
                            "web_search_requests": web_search_requests
                        }
                    )
            
            if not data.get("has_more"):
                break
            page = data.get("next_page")

        # Update Org totals: sum input + cache creation for total_input_tokens
        from django.db.models import Sum
        totals = AnthropicUsageAnalytics.objects.aggregate(
            in_tokens=Sum('input_tokens'),
            cw_tokens=Sum('cache_creation_tokens'),
            out_tokens=Sum('output_tokens'),
            searches=Sum('web_search_requests')
        )
        
        org.total_input_tokens = (totals['in_tokens'] or 0) + (totals['cw_tokens'] or 0)
        org.total_output_tokens = totals['out_tokens'] or 0
        org.total_web_searches = totals['searches'] or 0
        org.save()

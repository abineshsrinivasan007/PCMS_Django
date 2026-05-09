# 🚀 ConfigHub - User Guide

Welcome to **ConfigHub**! This system is designed to securely manage your application's environment variables (Configs) and API Keys across multiple projects and versions.

---

## 1. Projects & Versions
Think of a **Project** as your main application (e.g., "Legal Document AI").
A **Version** is a specific release (e.g., "v1.0-Beta" or "Production").

*   To create a Project, go to **Manage > Projects**.
*   Inside a project, you can "Clone" a version to quickly copy its stable settings to a new environment.

## 2. Managing Configurations (Configs)
Instead of hardcoding database URLs or ports in your code, save them in ConfigHub.
*   **Groups**: Organize keys by group (e.g., `DATABASE`, `S3_STORAGE`).
*   **Sensitive Configs**: If you check "Is Sensitive," the value will be hidden (masked) in the dashboard so only authorized people see it.

## 3. External API Keys (The Pool)
ConfigHub lets you manage shared API keys (like OpenAI, Mistral, or Stripe).
*   **Create New**: Save a key to the "Shared Pool."
*   **Linking**: You can link the **same** Mistral key to 5 different projects at once. If you rotate the key in the pool, all 5 projects get the update automatically!

## 4. How to Sync with your Application
To get your project settings into your real Python/Node.js app:
1.  **Get the Token**: Go to your Project Detail page and copy the **Project Token**.
2.  **Use the API**: Your app should call our API endpoint:
    `GET http://127.0.0.1:8000/api/v1/config/`
    *Header Required*: `X-Project-Token: YOUR_TOKEN`
3.  **Result**: You get a clean JSON with all your `DATABASE` settings and `API_KEYS`.

*Check the generated `sync_project_demo.py` for a real coding example!*

## 5. Roles & Permissions (RBAC)
ConfigHub keeps your data secure with two main roles:
*   **Admin/Manager**: Can do everything (delete projects, view all reports, manage users).
*   **Developer**: Can see the settings for their assigned projects, but **cannot delete** important things. They can also view the Reports to see if the API is working correctly.

## 6. Monitoring & Reports
*   **Audit Logs**: Every time someone changes a password or updates a DB Host, it's recorded here. You can never "hide" a change!
*   **API Hit Counts**: Watch which of your projects are using the most resources in real-time.

---

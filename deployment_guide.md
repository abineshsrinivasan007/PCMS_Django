# 🚀 Django Deployment Guide (Free Tier on Render)

This guide walks you through deploying this Django project to **Render.com** for free. This will give you a live URL that you can share with HR, hiring managers, and display on your resume/portfolio.

---

## 🛠️ Step 1: Push Your Code to GitHub

Render deploys directly from GitHub. If you haven't pushed this project to GitHub yet, do the following:

1. **Create a new repository** on [GitHub](https://github.com/) (e.g., `pcms-django`). Keep it **Public** so HR can view your repository if they wish.
2. In your terminal, run the following commands:
   ```powershell
   # Initialize Git (if not already done)
   git init

   # Stage and commit your changes
   git add .
   git commit -m "Configure settings and dependencies for Render deployment"

   # Rename branch to main
   git branch -M main

   # Add your GitHub repository as remote (replace with your GitHub URL)
   git remote add origin https://github.com/YOUR_USERNAME/YOUR_REPO_NAME.git

   # Push to GitHub
   git push -u origin main
   ```

---

## 💾 Step 2: Create a Free PostgreSQL Database on Render

Since the SQLite database is reset/deleted every time Render restarts or redeploys, using a PostgreSQL database is recommended for production.

1. Go to the [Render Dashboard](https://dashboard.render.com/) and log in (you can use your GitHub account).
2. Click **New +** (top right) and select **PostgreSQL**.
3. Fill in the details:
   - **Name**: `pcms-db`
   - **Region**: Select the region closest to you.
   - **Database**: Leave blank (Render will auto-generate).
   - **Username**: Leave blank.
4. Scroll down, select the **Free** instance type, and click **Create Database**.
5. Once created, copy the **Internal Database URL** or **External Database URL** (either is fine, but the External URL will let you connect to it from your local machine if you ever need to).

---

## 🌐 Step 3: Create a Free Web Service on Render

Now, let's host the actual Django application:

1. On the Render Dashboard, click **New +** and select **Web Service**.
2. Connect your GitHub account and select your `pcms-django` repository.
3. Configure the settings:
   - **Name**: `pcms-django`
   - **Region**: Select the same region as your database.
   - **Branch**: `main`
   - **Runtime**: `Python`
   - **Build Command**: `./build.sh`
   - **Start Command**: `gunicorn pcms_django.wsgi:application`
4. Select the **Free** instance type.

---

## 🔑 Step 4: Configure Environment Variables

Before clicking create, scroll down to the **Advanced** section or go to the **Environment** tab after creation, and add these environment variables:

| Key | Value | Description |
| :--- | :--- | :--- |
| `DEBUG` | `False` | Disables debug mode for production security. |
| `SECRET_KEY` | *[Your Secret Key]* | A long, secure random string (e.g., `django-insecure-prod-key-xyz-123`). |
| `DATABASE_URL` | *[Your Database URL]* | Paste the **Internal Database URL** you copied in Step 2. |
| `PYTHON_VERSION` | `3.12.0` | Forces Render to use Python 3.12 (matching your environment). |

*Optional:* If you want email alerts to work, also add variables for:
- `EMAIL_HOST_USER`
- `EMAIL_HOST_PASSWORD`

Click **Create Web Service**.

---

## 🔑 Step 5: Create a Superuser Live on Render

Render will now build your project (install packages, collect static files, and migrate the PostgreSQL database automatically). 

- Once the status changes to **Live**, click the URL provided by Render (e.g. `https://pcms-django.onrender.com`).
- To access the admin panel, append `/admin` to the URL.
- Since migrations were run on the new PostgreSQL database, you will need to create a superuser for this live database. You can do this on Render by going to your Web Service dashboard, clicking **Shell** on the left menu, and running:
  ```bash
  python manage.py createsuperuser
  ```
  Follow the prompts in the terminal to set your admin username and password.

---

### 💡 Tips for HR Reviews
1. **Add a Readme**: Update the `README.md` in your GitHub repo with screenshots of the dashboard and links to the live site.
2. **Demo Credentials**: In your `README.md`, provide a read-only or demo account username and password so HR doesn't have to register to view the dashboards.
3. **Render Cold Start**: Note that free web services on Render go to "sleep" after 15 minutes of inactivity. When someone clicks your link, it might take 1–2 minutes to spin back up. Explain this in your README so recruiters know it is normal!

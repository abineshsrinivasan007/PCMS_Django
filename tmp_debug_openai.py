import traceback
from django.test import RequestFactory
from django.contrib.auth.models import AnonymousUser
from dashboard.views import OpenAIAnalyticsView

rf = RequestFactory()
req = rf.get('/openai/')
req.user = AnonymousUser()
view = OpenAIAnalyticsView()
view.setup(req)

try:
    ctx = view.get_context_data()
    print('OK')
    print('Context keys:', sorted(ctx.keys()))
except Exception:
    traceback.print_exc()

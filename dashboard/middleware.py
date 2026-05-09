from django.utils.deprecation import MiddlewareMixin

class DisableClientSideCachingMiddleware(MiddlewareMixin):
    """
    Middleware to prevent the browser from caching sensitive dashboard pages.
    This ensures that when a user logs out and clicks the 'Back' button,
    they don't see a 'ghost' image of the authenticated dashboard.
    """
    def process_response(self, request, response):
        if request.user.is_authenticated:
            response['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
            response['Pragma'] = 'no-cache'
            response['Expires'] = 'Sat, 01 Jan 2000 00:00:00 GMT'
        return response

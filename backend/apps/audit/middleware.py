import threading

_thread_locals = threading.local()


def get_current_request():
    return getattr(_thread_locals, "request", None)


def get_current_user():
    request = get_current_request()
    if request is None:
        return None
    user = getattr(request, "user", None)
    if user is not None and getattr(user, "is_authenticated", False):
        return user
    return None


class CurrentUserMiddleware:
    """
    Stores the current request in a thread-local so model signals,
    which don't receive the request, can still attribute changes to
    the acting user. We store the request itself rather than the user
    because DRF authentication (JWT) resolves request.user lazily,
    inside the view, after this middleware has already run. Reading
    request.user only when a signal actually needs it ensures we see
    the resolved user instead of an anonymous one.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        _thread_locals.request = request
        try:
            response = self.get_response(request)
        finally:
            _thread_locals.request = None
        return response
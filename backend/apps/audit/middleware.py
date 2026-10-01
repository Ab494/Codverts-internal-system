import threading

_thread_locals = threading.local()


def get_current_user():
    return getattr(_thread_locals, "user", None)


def get_current_request():
    return getattr(_thread_locals, "request", None)


class CurrentUserMiddleware:
    """
    Stores the current request's user in a thread-local so model signals,
    which don't receive the request, can still attribute changes to the
    actor who made them.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        _thread_locals.user = getattr(request, "user", None)
        _thread_locals.request = request
        try:
            response = self.get_response(request)
        finally:
            _thread_locals.user = None
            _thread_locals.request = None
        return response
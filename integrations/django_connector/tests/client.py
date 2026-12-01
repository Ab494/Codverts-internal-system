from django.test import Client


class ConnectorTestClient(Client):
    def request(self, **request):
        # Django 4.1 passes the headers keyword through as WSGI environment data.
        for name, value in request.pop("headers", {}).items():
            request["HTTP_" + name.upper().replace("-", "_")] = value
        return super().request(**request)

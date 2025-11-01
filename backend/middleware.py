from urllib.parse import unquote

class DecodeUrlMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # Dekodujemy path
        request.path_info = unquote(request.path_info)
        request.path = unquote(request.path)

        response = self.get_response(request)
        return response
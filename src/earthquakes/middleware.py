from time import perf_counter


class RequestTimingMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        started = perf_counter()
        response = self.get_response(request)
        response["X-Response-Time"] = f"{(perf_counter() - started) * 1000:.2f}ms"

        return response

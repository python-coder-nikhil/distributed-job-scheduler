from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

from app.api.v1.router import router as v1_router
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.logging import configure_logging, get_logger, new_request_id
from app.core.ratelimit import limiter

settings = get_settings()
logger = get_logger("api")


def create_app() -> FastAPI:
    configure_logging()
    app = FastAPI(
        title="Distributed Job Scheduler",
        version="0.1.0",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
    )
    app.state.limiter = limiter
    app.add_exception_handler(
        RateLimitExceeded,
        _rate_limit_exceeded_handler,  # type: ignore[arg-type]  # slowapi handler sig
    )
    app.add_middleware(SlowAPIMiddleware)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def request_id_middleware(request: Request, call_next):
        request_id = request.headers.get("x-request-id") or new_request_id()
        response = await call_next(request)
        response.headers["x-request-id"] = request_id
        return response

    @app.middleware("http")
    async def metrics_middleware(request: Request, call_next):
        response = await call_next(request)
        if request.url.path != "/metrics":
            from app.monitoring import http_requests_total

            route = request.scope.get("route")
            route_path = getattr(route, "path", request.url.path)
            http_requests_total.labels(
                method=request.method, route=route_path, status=response.status_code
            ).inc()
        return response

    @app.get("/metrics", include_in_schema=False)
    async def metrics(request: Request) -> Response:
        if settings.metrics_token:
            auth = request.headers.get("authorization", "")
            if auth != f"Bearer {settings.metrics_token}":
                return JSONResponse(status_code=401, content={"detail": "Unauthorized"})
        from app.monitoring import render_metrics

        body, content_type = await render_metrics()
        return Response(content=body, media_type=content_type)

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
        logger.warning(
            "app_error", path=request.url.path, status=exc.status_code, detail=exc.detail
        )
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})

    app.include_router(v1_router, prefix="/api/v1")
    return app


app = create_app()

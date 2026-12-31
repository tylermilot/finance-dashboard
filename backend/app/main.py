from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware

from app.api import credit, earnings, fire, holdings, investments, live, loans, networth, spending, subscriptions
from app.config import load_settings


def create_app() -> FastAPI:
    settings = load_settings()
    app = FastAPI(title="Personal Finance Dashboard API")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET"],
        allow_headers=["*"],
    )

    # Refuses pages that point their own domain name at this computer to get around the browser's rules.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts)

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    # New panels: add a router module under app/api and include it here.
    app.include_router(networth.router)
    app.include_router(spending.router)
    app.include_router(subscriptions.router)
    app.include_router(earnings.router)
    app.include_router(investments.router)
    app.include_router(fire.router)
    app.include_router(holdings.router)
    app.include_router(credit.router)
    app.include_router(loans.router)
    app.include_router(live.router)
    return app


app = create_app()

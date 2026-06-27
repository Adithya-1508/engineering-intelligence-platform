from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from backend.config import settings
from backend.utils import setup_logging, get_logger
from backend.api.routers import router as api_router

# Initialize unified logging configuration on application load
setup_logging()
logger = get_logger(__name__)

app = FastAPI(
    title=settings.APP_NAME,
    debug=settings.DEBUG,
    version="0.1.0"
)

# CORS configurations to allow frontend integrations (e.g. from Vite dev server on localhost)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Restrict this to settings-controlled domains in production environments
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount the REST API endpoints router
app.include_router(api_router)


@app.on_event("startup")
async def startup_event():
    logger.info(
        f"Booting {settings.APP_NAME}. environment={settings.ENVIRONMENT}, debug={settings.DEBUG}"
    )


@app.get("/")
def read_root():
    """
    Status root endpoint displaying basic application health indicators.
    """
    return {
        "status": "online",
        "app_name": settings.APP_NAME,
        "environment": settings.ENVIRONMENT,
        "debug": settings.DEBUG,
    }

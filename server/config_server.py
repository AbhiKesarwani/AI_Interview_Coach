"""config_server.py — Interview configuration HTTP server.

Runs on port 7861 (CONFIG_SERVER_PORT env var).
Started automatically as a daemon thread by bot.py.

Endpoints:
    POST /api/interview-config  — validate and persist botNature + jd
    GET  /health                — liveness probe

Imports ONLY from config_manager — never from bot.py.
This eliminates the circular-import / double-module-execution bug.
"""

import asyncio
import json
import os
from typing import Optional

from aiohttp import web
from loguru import logger

# ── Shared config logic (no circular import) ──────────────────────────────────
from config_manager import VALID_BOT_NATURES, save_interview_config

CONFIG_SERVER_PORT = int(os.getenv("CONFIG_SERVER_PORT", "7861"))


# ── Request handlers ──────────────────────────────────────────────────────────
async def handle_interview_config(request: web.Request) -> web.Response:
    """POST /api/interview-config — validate and persist interview configuration."""
    try:
        data = await request.json()
    except json.JSONDecodeError:
        logger.warning("[CONFIG-SERVER] Invalid JSON in request body")
        return web.json_response({"error": "Invalid JSON in the request body"}, status=400)
    except Exception:
        logger.exception("[CONFIG-SERVER] Error reading request body")
        return web.json_response({"error": "Could not read request body"}, status=400)

    logger.info(f"[CONFIG-SERVER] Config request received — keys: {list(data.keys())}")

    bot_nature = data.get("botNature", "decent")
    jd = data.get("jd", "")

    # Validate botNature
    if bot_nature not in VALID_BOT_NATURES:
        logger.warning(f"[CONFIG-SERVER] Invalid botNature: '{bot_nature}'")
        return web.json_response(
            {"error": f"Invalid botNature. Must be one of: {', '.join(VALID_BOT_NATURES)}"},
            status=400,
        )

    # Validate jd
    if not jd or not jd.strip():
        logger.warning("[CONFIG-SERVER] Empty JD received — rejecting")
        return web.json_response(
            {"error": "Job description (jd) is required and cannot be empty"},
            status=400,
        )

    jd = jd.strip()
    success = save_interview_config(bot_nature, jd)

    if success:
        logger.info(
            f"[CONFIG-SERVER] Configuration saved — Nature: {bot_nature} | JD: {len(jd)} chars"
        )
        return web.json_response(
            {
                "success": True,
                "message": "Configuration saved successfully",
                "botNature": bot_nature,
                "jdLength": len(jd),
            }
        )
    else:
        logger.error("[CONFIG-SERVER] save_interview_config returned False")
        return web.json_response({"error": "Failed to save configuration"}, status=500)


async def handle_health(request: web.Request) -> web.Response:
    return web.json_response({"status": "ok", "service": "config-server"})


async def handle_preflight(request: web.Request) -> web.Response:
    """Return empty 200 for OPTIONS preflight requests."""
    return web.Response(status=200)


# ── CORS middleware ───────────────────────────────────────────────────────────
@web.middleware
async def cors_middleware(request: web.Request, handler) -> web.Response:
    """Attach CORS headers to every response and short-circuit OPTIONS."""
    if request.method == "OPTIONS":
        response = web.Response(status=200)
    else:
        response = await handler(request)

    allowed_origins = os.getenv("ALLOWED_ORIGINS", "*")
    if allowed_origins == "*":
        response.headers["Access-Control-Allow-Origin"] = "*"
    else:
        origins = [o.strip() for o in allowed_origins.split(",")]
        origin = request.headers.get("Origin", "")
        response.headers["Access-Control-Allow-Origin"] = (
            origin if origin in origins else (origins[0] if origins else "*")
        )

    response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization"
    return response


# ── App factory ───────────────────────────────────────────────────────────────
def create_app() -> web.Application:
    app = web.Application(middlewares=[cors_middleware])
    app.router.add_post("/api/interview-config", handle_interview_config)
    app.router.add_route("OPTIONS", "/api/interview-config", handle_preflight)
    app.router.add_get("/health", handle_health)
    return app


# ── Runner ────────────────────────────────────────────────────────────────────
async def run_config_server(port: Optional[int] = None) -> None:
    """Start the aiohttp config server and block until cancelled."""
    if port is None:
        port = CONFIG_SERVER_PORT

    host = os.getenv("CONFIG_SERVER_HOST", "0.0.0.0")
    app = create_app()
    runner = web.AppRunner(app)
    await runner.setup()

    site = web.TCPSite(runner, host, port)
    await site.start()

    logger.info(f"[CONFIG-SERVER] Listening on http://{host}:{port}")
    logger.info(f"[CONFIG-SERVER] POST http://{host}:{port}/api/interview-config")

    try:
        await asyncio.Event().wait()   # block until loop stops
    except (KeyboardInterrupt, asyncio.CancelledError):
        logger.info("[CONFIG-SERVER] Shutdown signal received")
    finally:
        await runner.cleanup()
        logger.info("[CONFIG-SERVER] Cleanup complete")


# ── Guard — do not run directly ───────────────────────────────────────────────
if __name__ == "__main__":
    logger.warning(
        "config_server.py should not be run directly. "
        "Run 'uv run bot.py' — it starts the config server automatically."
    )
    asyncio.run(run_config_server())
#
# AI Interview Coach — Pipecat Voice Agent
# Transport: SmallWebRTC only (Windows compatible)
#

"""AI Interview Coach — Pipecat Voice Agent

This is the single entrypoint for the backend.

What it starts:
  - port 7861  interview configuration HTTP server  (daemon thread)
  - port 7860  SmallWebRTC + Pipecat server         (main thread / Uvicorn)

Usage::

    uv run bot.py

Do NOT run config_server.py separately.
"""

# ── Windows UTF-8 fix ─────────────────────────────────────────────────────────
# Force UTF-8 I/O before any other import so that emoji printed by pipecat
# (or anywhere else) does not crash Python's default CP-1252 Windows codec.
import os
import sys

if sys.platform == "win32":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    os.environ.setdefault("PYTHONUTF8", "1")
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
# ─────────────────────────────────────────────────────────────────────────────

import asyncio
import threading
import uuid
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from loguru import logger
from PIL import Image

# ── Shared config (no circular import) ───────────────────────────────────────
from config_manager import build_system_prompt, load_interview_config

# ── Pipecat imports ───────────────────────────────────────────────────────────
from pipecat.audio.turn.smart_turn.local_smart_turn_v3 import LocalSmartTurnAnalyzerV3
from pipecat.audio.vad.silero import SileroVADAnalyzer
from pipecat.audio.vad.vad_analyzer import VADParams
from pipecat.frames.frames import (
    BotStartedSpeakingFrame,
    BotStoppedSpeakingFrame,
    ErrorFrame,
    Frame,
    LLMFullResponseEndFrame,
    LLMFullResponseStartFrame,
    LLMRunFrame,
    OutputImageRawFrame,
    SpriteFrame,
    TTSAudioRawFrame,
    TTSStartedFrame,
    TTSStoppedFrame,
    TranscriptionFrame,
    UserStartedSpeakingFrame,
    UserStoppedSpeakingFrame,
)
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.runner import WorkerRunner
from pipecat.pipeline.task import PipelineParams, PipelineWorker
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.processors.aggregators.llm_response_universal import LLMContextAggregatorPair
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor
from pipecat.processors.frameworks.rtvi import RTVIProcessor
from pipecat.services.cartesia.tts import CartesiaTTSService
from pipecat.services.deepgram.stt import DeepgramSTTService
from pipecat.services.groq.llm import GroqLLMService
from pipecat.transports.base_transport import BaseTransport, TransportParams
from pipecat.transports.smallwebrtc.connection import SmallWebRTCConnection
from pipecat.transports.smallwebrtc.request_handler import (
    IceCandidate,
    SmallWebRTCPatchRequest,
    SmallWebRTCRequest,
    SmallWebRTCRequestHandler,
)
from pipecat.transports.smallwebrtc.transport import SmallWebRTCTransport

load_dotenv(override=True)

# ── Sprite animation ──────────────────────────────────────────────────────────
# Loaded lazily on the first WebRTC session — NOT at module import time.
import glob
import re as _re

_script_dir = os.path.dirname(os.path.abspath(__file__))

_sprites: list[OutputImageRawFrame] | None = None  # populated on first call
_quiet_frame:   OutputImageRawFrame | None = None
_talking_frame: SpriteFrame         | None = None


def _load_sprites() -> None:
    """Load robot animation frames exactly once (synchronous, call from thread).

    Dynamically discovers all robot*.png files in assets/, sorted by the
    numeric suffix.  If no files are found a warning is logged and avatar
    animation is disabled — the interview continues normally.
    """
    global _sprites, _quiet_frame, _talking_frame
    if _sprites is not None:
        return  # already loaded

    assets_dir = os.path.join(_script_dir, "assets")
    pattern    = os.path.join(assets_dir, "robot*.png")

    def _numeric_key(path: str) -> int:
        m = _re.search(r"robot(\d+)\.png$", os.path.basename(path), _re.IGNORECASE)
        return int(m.group(1)) if m else 0

    found_paths = sorted(glob.glob(pattern), key=_numeric_key)

    if not found_paths:
        logger.warning(
            "[SPRITES] No robot*.png files found in assets/ — "
            "avatar animation disabled; interview will continue normally"
        )
        _sprites = []  # mark as loaded (empty) so this branch runs only once
        return

    logger.info(
        f"[SPRITES] Discovered {len(found_paths)} sprite file(s): "
        f"{[os.path.basename(p) for p in found_paths]}"
    )

    frames: list[OutputImageRawFrame] = []
    for path in found_paths:
        try:
            with Image.open(path) as img:
                img.load()  # force full decode before the file handle closes
                img_rgb = img.convert("RGB")  # SmallWebRTC requires 3-channel RGB
            frame = OutputImageRawFrame(
                image=img_rgb.tobytes(),
                size=img_rgb.size,
                format="RGB",
            )
            frames.append(frame)
            logger.debug(
                f"[SPRITES] Loaded {os.path.basename(path)} — "
                f"size={frame.size}, mode=RGB"
            )
        except Exception as exc:
            logger.warning(f"[SPRITES] Could not load {path}: {exc} — skipping frame")

    if not frames:
        logger.warning(
            "[SPRITES] All sprite files failed to load — "
            "avatar animation disabled; interview will continue normally"
        )
        _sprites = []
        return

    frames.extend(frames[::-1])  # ping-pong: forward then reverse
    _sprites       = frames
    _quiet_frame   = frames[0]
    _talking_frame = SpriteFrame(images=frames)
    logger.info(
        f"[SPRITES] {len(frames)} total animation frames loaded "
        f"({len(frames) // 2} unique sprites, ping-pong loop of len(sprite_frames)={len(frames)})"
    )


def _animation_enabled() -> bool:
    """Return True only when sprites were loaded successfully."""
    return bool(_sprites)


# Convenience accessors — safe to call only when _animation_enabled() is True
def _get_quiet_frame()   -> OutputImageRawFrame: return _quiet_frame    # type: ignore[return-value]
def _get_talking_frame() -> SpriteFrame:         return _talking_frame  # type: ignore[return-value]


# ── Pipeline diagnostic logger ────────────────────────────────────────────────
class PipelineDiagnosticLogger(FrameProcessor):
    """Logs every significant frame type to trace the full audio pipeline.

    Place this at strategic positions inside the pipeline to verify that
    frames flow correctly through each stage.

    Stage labels:
      [STT]    → after DeepgramSTTService  (TranscriptionFrame)
      [LLM]    → after GroqLLMService      (LLMFullResponseStart/End)
      [TTS]    → after CartesiaTTSService   (TTSAudioRawFrame)
      [WEBRTC] → just before transport.output()
    """

    def __init__(self, stage: str) -> None:
        super().__init__()
        self._stage = stage
        self._tts_frame_count = 0

    async def process_frame(self, frame: Frame, direction: FrameDirection) -> None:
        await super().process_frame(frame, direction)

        stage = self._stage

        # ── STT stage ──────────────────────────────────────────────────────
        if isinstance(frame, TranscriptionFrame):
            logger.info(f"[{stage}] Transcription: '{frame.text}' (finalized={frame.finalized})")

        # ── User speaking events ───────────────────────────────────────────
        elif isinstance(frame, UserStartedSpeakingFrame):
            logger.info(f"[{stage}] User started speaking")

        elif isinstance(frame, UserStoppedSpeakingFrame):
            logger.info(f"[{stage}] User stopped speaking")

        # ── LLM events ────────────────────────────────────────────────────
        elif isinstance(frame, LLMFullResponseStartFrame):
            logger.info(f"[{stage}] LLM response started")

        elif isinstance(frame, LLMFullResponseEndFrame):
            logger.info(f"[{stage}] LLM response ended")

        # ── TTS events ────────────────────────────────────────────────────
        elif isinstance(frame, TTSStartedFrame):
            self._tts_frame_count = 0
            logger.info(f"[{stage}] TTS synthesis started")

        elif isinstance(frame, TTSStoppedFrame):
            logger.info(f"[{stage}] TTS synthesis stopped — {self._tts_frame_count} audio frames generated")

        elif isinstance(frame, TTSAudioRawFrame):
            self._tts_frame_count += 1
            if self._tts_frame_count == 1:
                logger.info(
                    f"[{stage}] First TTS audio frame: {len(frame.audio)} bytes, "
                    f"{frame.sample_rate}Hz, {frame.num_channels}ch"
                )
            elif self._tts_frame_count % 20 == 0:
                logger.debug(f"[{stage}] TTS audio frame #{self._tts_frame_count}")

        # ── Bot speaking events ────────────────────────────────────────────
        elif isinstance(frame, BotStartedSpeakingFrame):
            logger.info(f"[{stage}] Bot started speaking (audio frames flowing to transport)")

        elif isinstance(frame, BotStoppedSpeakingFrame):
            logger.info(f"[{stage}] Bot stopped speaking")

        # ── Error frames ───────────────────────────────────────────────────
        elif isinstance(frame, ErrorFrame):
            logger.error(f"[{stage}] ErrorFrame: {frame.error}")

        await self.push_frame(frame, direction)


# ── TalkingAnimation processor ────────────────────────────────────────────────
class TalkingAnimation(FrameProcessor):
    """Switch between static quiet frame and animated talking frames.

    NOTE: This processor also passes ALL frames through — audio frames from
    TTS flow downstream to transport.output() unmodified.
    """

    def __init__(self) -> None:
        super().__init__()
        self._is_talking = False

    async def process_frame(self, frame: Frame, direction: FrameDirection) -> None:
        await super().process_frame(frame, direction)
        if _animation_enabled():
            if isinstance(frame, BotStartedSpeakingFrame):
                if not self._is_talking:
                    logger.debug("[ANIM] Switching to talking animation")
                    await self.push_frame(_get_talking_frame())
                    self._is_talking = True
            elif isinstance(frame, BotStoppedSpeakingFrame):
                logger.debug("[ANIM] Switching to quiet frame")
                await self.push_frame(_get_quiet_frame())
                self._is_talking = False
        # IMPORTANT: Always push the original frame downstream, including
        # audio frames — they must reach transport.output()
        await self.push_frame(frame, direction)


# ── Core bot pipeline ─────────────────────────────────────────────────────────
async def run_bot(transport: BaseTransport) -> None:
    """Build and run the Pipecat pipeline for one interview session."""
    # Offload synchronous PIL I/O to a thread so the asyncio event loop is
    # not blocked while loading 50 PNG frames.  After the first session the
    # sprites are in memory and the call is a no-op.
    await asyncio.to_thread(_load_sprites)

    config     = load_interview_config()
    bot_nature = config.get("botNature", "decent")
    jd         = config.get("jd", "")

    logger.info(f"[INTERVIEW] Starting — Nature: {bot_nature} | JD: {len(jd)} chars")

    # ── API key validation ────────────────────────────────────────────────────
    _missing_keys = [
        name for name, key in [
            ("DEEPGRAM_API_KEY",  os.getenv("DEEPGRAM_API_KEY")),
            ("CARTESIA_API_KEY",  os.getenv("CARTESIA_API_KEY")),
            ("GROQ_API_KEY",      os.getenv("GROQ_API_KEY")),
        ]
        if not key
    ]
    if _missing_keys:
        logger.error(
            f"[INTERVIEW] FATAL — Missing required API keys: {_missing_keys}. "
            "Set them in .env before starting the server."
        )
        return  # abort — no point building the pipeline without credentials

    # ── STT ──────────────────────────────────────────────────────────────────
    logger.info("[STT] Initialising Deepgram STT service")
    stt = DeepgramSTTService(api_key=os.getenv("DEEPGRAM_API_KEY"))
    logger.info("[STT] Deepgram STT ready")

    # ── TTS ──────────────────────────────────────────────────────────────────
    logger.info("[TTS] Initialising Cartesia TTS service")
    tts = CartesiaTTSService(
        api_key=os.getenv("CARTESIA_API_KEY"),
        settings=CartesiaTTSService.Settings(
            voice="a0e99841-438c-4a64-b679-ae501e7d6091",  # Barbershop Man — warm, clear male
            model="sonic-2",                               # fast, high-quality model
        ),
    )
    logger.info("[TTS] Cartesia TTS ready — voice: a0e99841-438c-4a64-b679-ae501e7d6091, model: sonic-2")

    # ── LLM ──────────────────────────────────────────────────────────────────
    logger.info("[LLM] Initialising Groq LLM service")
    llm = GroqLLMService(
        api_key=os.getenv("GROQ_API_KEY"),
        settings=GroqLLMService.Settings(model="llama-3.3-70b-versatile"),
    )
    logger.info("[LLM] Groq LLM ready — model: llama-3.3-70b-versatile")

    system_prompt = build_system_prompt(bot_nature, jd)
    logger.info(f"[LLM] System prompt: {len(system_prompt)} chars built for voice interview")

    messages           = [{"role": "system", "content": system_prompt}]
    context            = LLMContext(messages)
    context_aggregator = LLMContextAggregatorPair(context)
    rtvi               = RTVIProcessor()
    ta                 = TalkingAnimation()

    # ── Diagnostic loggers at each pipeline stage ─────────────────────────────
    stt_logger    = PipelineDiagnosticLogger("STT")
    llm_logger    = PipelineDiagnosticLogger("LLM")
    tts_logger    = PipelineDiagnosticLogger("TTS")
    webrtc_logger = PipelineDiagnosticLogger("WEBRTC")

    # ── Pipeline ──────────────────────────────────────────────────────────────
    # Flow: transport.input → stt → [STT log] → user_agg → llm → [LLM log]
    #     → tts → [TTS log] → ta (animation) → [WEBRTC log] → transport.output
    #     → assistant_agg
    # RTVIProcessor is prepended by PipelineWorker (via rtvi_processor=rtvi).
    # Audio frames (TTSAudioRawFrame / AudioRawFrame) flow from TTS → ta → transport.
    # ta.process_frame() always calls push_frame(frame, direction) at the end,
    # so audio is NOT swallowed — it reaches transport.output() intact.
    pipeline = Pipeline(
        [
            transport.input(),       # [WEBRTC] SmallWebRTC receives browser audio
            stt,                     # [STT] Deepgram transcribes speech → TranscriptionFrame
            stt_logger,              # [STT] logs TranscriptionFrame text
            context_aggregator.user(),  # accumulates user turns
            llm,                     # [LLM] Groq generates text response
            llm_logger,              # [LLM] logs LLM start/end events
            tts,                     # [TTS] Cartesia synthesises audio → TTSAudioRawFrame
            tts_logger,              # [TTS] logs TTS frames and byte counts
            ta,                      # animation switcher (passes audio through)
            webrtc_logger,           # [WEBRTC] confirms audio frames reach transport
            transport.output(),      # [WEBRTC] sends audio to browser via WebRTC
            context_aggregator.assistant(),  # accumulates assistant turns
        ]
    )

    worker = PipelineWorker(
        pipeline,
        params=PipelineParams(enable_metrics=True, enable_usage_metrics=True),
        rtvi_processor=rtvi,  # PipelineWorker prepends rtvi and auto-creates its observer
    )

    if _animation_enabled():
        await worker.queue_frame(_get_quiet_frame())

    @rtvi.event_handler("on_client_ready")
    async def on_client_ready(rtvi_proc):
        # set_bot_ready() is handled automatically by PipelineWorker.
        # Only queue the initial LLM turn here.
        logger.info("[RTVI] Client ready — triggering initial LLM turn")
        await worker.queue_frames([LLMRunFrame()])
        logger.info("[LLM] LLMRunFrame queued — Alex will speak the opening greeting")

    @transport.event_handler("on_client_connected")
    async def on_client_connected(transport_obj, client):
        # This event fires from _handle_client_connected() AFTER the
        # RawAudioTrack has been created and replace_audio_track() called.
        # If you see this log, the audio output track IS active and the
        # browser WILL receive audio via WebRTC.
        logger.info(
            "[WEBRTC] Browser client connected — "
            "audio output track created, RTP stream active"
        )

    @transport.event_handler("on_client_disconnected")
    async def on_client_disconnected(transport_obj, client):
        logger.info("[WEBRTC] Browser client disconnected — cancelling pipeline")
        await worker.cancel()

    runner = WorkerRunner(handle_sigint=False)
    await runner.add_workers(worker)
    logger.info("[INTERVIEW] Pipeline runner started — waiting for browser to connect")
    await runner.run()
    logger.info("[INTERVIEW] Pipeline runner finished")


async def bot_session(webrtc_connection: SmallWebRTCConnection) -> None:
    """Create SmallWebRTC transport for one call and run the interview."""
    # Diagnostic: log whether the WebRTC peer connection has already reached
    # "connected" state before the pipeline starts.  On fast machines / LAN
    # the ICE handshake often completes before run_bot() processes StartFrame.
    # Pipecat's SmallWebRTCConnection handles this via the _connect_invoked
    # flag — the 'connected' event is deferred until pipeline calls connect().
    import time as _time  # local import to avoid shadowing the top-level os.time
    _t0 = _time.monotonic()
    logger.info(
        f"[SESSION] New session — pc_id: {webrtc_connection.pc_id} | "
        f"pc_state: {webrtc_connection.pc.connectionState}"
    )
    transport = SmallWebRTCTransport(
        webrtc_connection=webrtc_connection,
        params=TransportParams(
            audio_in_enabled=True,       # receive candidate's microphone
            audio_out_enabled=True,      # send Alex's synthesised voice
            video_out_enabled=True,      # send robot animation (optional visual)
            video_out_width=1024,
            video_out_height=576,
            vad_analyzer=SileroVADAnalyzer(params=VADParams(stop_secs=0.2)),
            turn_analyzer=LocalSmartTurnAnalyzerV3(),
        ),
    )
    logger.info(
        f"[WEBRTC] Transport created — audio_in=True, audio_out=True, video_out=True | "
        f"elapsed: {(_time.monotonic()-_t0)*1000:.0f}ms | "
        f"pc_state: {webrtc_connection.pc.connectionState}"
    )
    try:
        await run_bot(transport)
    except Exception:
        logger.exception(f"[SESSION] Unhandled error — pc_id: {webrtc_connection.pc_id}")
    finally:
        logger.info(f"[SESSION] Ended — pc_id: {webrtc_connection.pc_id}")


# ── FastAPI application ───────────────────────────────────────────────────────
def create_webrtc_app():
    """Build the FastAPI application that handles SmallWebRTC connections."""
    from fastapi import BackgroundTasks, FastAPI, Request
    from fastapi.middleware.cors import CORSMiddleware
    from fastapi.responses import JSONResponse

    webrtc_handler = SmallWebRTCRequestHandler(esp32_mode=False, host="localhost")

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        logger.info("[SERVER] Pipecat WebRTC server starting up (port 7860)")
        yield
        logger.info("[SERVER] Pipecat WebRTC server shutting down — closing connections")
        await webrtc_handler.close()

    app = FastAPI(title="AI Interview Coach — WebRTC", lifespan=lifespan)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ── Health / status ───────────────────────────────────────────────────────
    @app.get("/health")
    async def health():
        return {"status": "ok", "service": "pipecat-webrtc"}

    @app.get("/status")
    async def status():
        return {"status": "ready", "transports": ["webrtc"]}

    # ── Session registration ──────────────────────────────────────────────────
    @app.post("/start")
    async def start_session(request: Request):
        """Register a new session.

        The actual bot starts only when the browser sends the WebRTC offer.
        Returns a sessionId (and optionally ICE server config).
        """
        logger.info("[START] New session requested")
        session_id = str(uuid.uuid4())
        try:
            body = await request.json()
        except Exception:
            body = {}

        enable_ice = body.get("enableDefaultIceServers", False)
        result: dict = {"sessionId": session_id}
        if enable_ice:
            result["iceConfig"] = {
                "iceServers": [{"urls": ["stun:stun.l.google.com:19302"]}]
            }
        logger.info(f"[START] Session registered — id: {session_id} | ICE: {enable_ice}")
        return result

    # ── WebRTC offer ──────────────────────────────────────────────────────────
    async def _handle_offer(request: Request, background_tasks: BackgroundTasks):
        """Shared logic for POST /api/offer and the sessions proxy."""
        try:
            data = await request.json()
        except Exception:
            logger.exception("[OFFER] Failed to parse request body")
            return JSONResponse({"error": "Invalid JSON"}, status_code=400)

        logger.info(
            f"[OFFER] Received — type: {data.get('type')} | pc_id: {data.get('pc_id')}"
        )

        webrtc_request = SmallWebRTCRequest(
            sdp=data["sdp"],
            type=data["type"],
            pc_id=data.get("pc_id"),
            restart_pc=data.get("restart_pc"),
            request_data=data.get("request_data") or data.get("requestData"),
        )

        async def connection_callback(connection: SmallWebRTCConnection):
            logger.info(f"[OFFER] WebRTC connection ready — pc_id: {connection.pc_id}")
            background_tasks.add_task(bot_session, connection)

        answer = await webrtc_handler.handle_web_request(
            request=webrtc_request,
            webrtc_connection_callback=connection_callback,
        )
        logger.info(f"[OFFER] Answer sent — pc_id: {answer.get('pc_id') if answer else None}")
        return answer

    @app.post("/api/offer")
    async def offer(request: Request, background_tasks: BackgroundTasks):
        """Handle WebRTC SDP offer — create peer connection, start bot."""
        return await _handle_offer(request, background_tasks)

    # ── ICE candidates ────────────────────────────────────────────────────────
    async def _handle_ice(request: Request):
        """Shared logic for PATCH /api/offer and the sessions proxy."""
        try:
            data = await request.json()
        except Exception:
            logger.exception("[ICE] Failed to parse request body")
            return JSONResponse({"error": "Invalid JSON"}, status_code=400)

        patch = SmallWebRTCPatchRequest(
            pc_id=data["pc_id"],
            candidates=[IceCandidate(**c) for c in data.get("candidates", [])],
        )
        await webrtc_handler.handle_patch_request(patch)
        logger.debug(f"[ICE] Candidates processed — pc_id: {data['pc_id']}")
        return {"status": "success"}

    @app.patch("/api/offer")
    async def ice_candidate(request: Request):
        """Handle ICE candidate trickle."""
        return await _handle_ice(request)

    # ── Sessions proxy ────────────────────────────────────────────────────────
    # @pipecat-ai/small-webrtc-transport constructs the offer URL as:
    #   botStartUrl.replace('/start', `/sessions/${sessionId}/api/offer`)
    # so http://localhost:7860/start → http://localhost:7860/sessions/<id>/api/offer

    @app.post("/sessions/{session_id}/api/offer")
    async def sessions_offer(
        session_id: str, request: Request, background_tasks: BackgroundTasks
    ):
        logger.info(f"[SESSIONS] Offer proxy — session_id: {session_id}")
        return await _handle_offer(request, background_tasks)

    @app.patch("/sessions/{session_id}/api/offer")
    async def sessions_ice(session_id: str, request: Request):
        logger.debug(f"[SESSIONS] ICE proxy — session_id: {session_id}")
        return await _handle_ice(request)

    return app


# ── Config server (daemon thread) ─────────────────────────────────────────────
def _run_config_server_thread() -> None:
    """Entry point for the config-server daemon thread."""
    from config_server import run_config_server  # lazy, safe

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        logger.info("[CONFIG-SERVER] Thread starting")
        loop.run_until_complete(run_config_server())
    except Exception:
        logger.exception("[CONFIG-SERVER] Thread crashed")
    finally:
        loop.close()
        logger.info("[CONFIG-SERVER] Thread exited")


# ── Entrypoint ────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import uvicorn

    # Start config server in a daemon thread so it dies when the main process exits
    _cfg_thread = threading.Thread(
        target=_run_config_server_thread,
        daemon=True,
        name="ConfigServer",
    )
    _cfg_thread.start()
    logger.info("[MAIN] Config server thread started (port 7861)")

    # Build FastAPI app and hand it to Uvicorn
    _app = create_webrtc_app()

    logger.info("[MAIN] ─────────────────────────────────────────────────")
    logger.info("[MAIN] AI Interview Coach backend starting")
    logger.info("[MAIN]   WebRTC server : http://localhost:7860")
    logger.info("[MAIN]   Config server : http://localhost:7861")
    logger.info("[MAIN]   Frontend      : http://localhost:5173")
    logger.info("[MAIN] ─────────────────────────────────────────────────")
    logger.info("[MAIN] Pipeline audio flow:")
    logger.info("[MAIN]   Browser mic → [WEBRTC] → [STT Deepgram] → [LLM Groq]")
    logger.info("[MAIN]              → [TTS Cartesia] → [WEBRTC] → Browser speaker")
    logger.info("[MAIN] ─────────────────────────────────────────────────")

    uvicorn.run(
        _app,
        host="0.0.0.0",
        port=7860,
        log_level="info",
    )
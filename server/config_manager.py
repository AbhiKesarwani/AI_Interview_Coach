"""
config_manager.py — Shared interview configuration logic.

This module is the single source of truth for:
  - Reading / writing interview_config.json
  - Building the LLM system prompt

Both bot.py and config_server.py import from here.
Neither imports the other, which eliminates all circular-import risk.

Do NOT import from bot or config_server in this file.
"""

import json
import os

from loguru import logger

# ── Constants ─────────────────────────────────────────────────────────────────
VALID_BOT_NATURES = ("friendly", "decent", "strict")
DEFAULT_BOT_NATURE = "decent"
MAX_JD_LENGTH = 1500

# Resolve config file path relative to this file's directory so it works
# regardless of the current working directory.
_DIR = os.path.dirname(os.path.abspath(__file__))


# ── Path helper ───────────────────────────────────────────────────────────────
def get_config_file_path() -> str:
    """Return the absolute path to interview_config.json."""
    return os.path.join(_DIR, "interview_config.json")


# ── Load ──────────────────────────────────────────────────────────────────────
def load_interview_config() -> dict:
    """Read and return the latest interview configuration.

    Returns a dict with keys ``botNature`` and ``jd``.
    Falls back to defaults if the file is missing or invalid.
    Always reads from disk — intentionally not cached so the bot picks up the
    config that was saved moments before the WebRTC offer arrived.
    """
    config_file = get_config_file_path()
    default = {"botNature": DEFAULT_BOT_NATURE, "jd": ""}

    try:
        if not os.path.exists(config_file):
            logger.info("[CONFIG] interview_config.json not found — using defaults")
            return default

        with open(config_file, "r", encoding="utf-8") as fh:
            raw = json.load(fh)

        bot_nature = raw.get("botNature", DEFAULT_BOT_NATURE)
        if bot_nature not in VALID_BOT_NATURES:
            logger.warning(
                f"[CONFIG] Invalid botNature '{bot_nature}' in file — using 'decent'"
            )
            bot_nature = DEFAULT_BOT_NATURE

        jd = raw.get("jd", "")
        logger.info(
            f"[CONFIG] Loaded — Nature: {bot_nature} | JD: {len(jd)} chars"
        )
        return {"botNature": bot_nature, "jd": jd}

    except json.JSONDecodeError as exc:
        logger.error(f"[CONFIG] JSON parse error: {exc} — using defaults")
        return default
    except OSError as exc:
        logger.error(f"[CONFIG] Cannot read config file: {exc} — using defaults")
        return default
    except Exception:
        logger.exception("[CONFIG] Unexpected error reading config — using defaults")
        return default


# ── Save ──────────────────────────────────────────────────────────────────────
def save_interview_config(bot_nature: str, jd: str) -> bool:
    """Persist interview configuration to interview_config.json.

    Args:
        bot_nature: One of "friendly", "decent", "strict".
        jd:         Job description text (may be empty string).

    Returns:
        True on success, False on I/O error.
    """
    if bot_nature not in VALID_BOT_NATURES:
        logger.warning(
            f"[CONFIG] Invalid botNature '{bot_nature}' — normalising to 'decent'"
        )
        bot_nature = DEFAULT_BOT_NATURE

    payload = {"botNature": bot_nature, "jd": jd}
    config_file = get_config_file_path()

    try:
        with open(config_file, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2, ensure_ascii=False)
        logger.info(
            f"[CONFIG] Saved — Nature: {bot_nature} | JD: {len(jd)} chars"
            f" -> {config_file}"
        )
        return True
    except OSError as exc:
        logger.error(f"[CONFIG] Cannot write config file: {exc}")
        return False
    except Exception:
        logger.exception("[CONFIG] Unexpected error saving config")
        return False


# ── Prompt builder ────────────────────────────────────────────────────────────
def build_system_prompt(bot_nature: str = DEFAULT_BOT_NATURE, jd: str = "") -> str:
    """Build the LLM system prompt for a real spoken voice interview.

    IMPORTANT: This prompt is used in a speech-to-speech pipeline.
    - User speech  → Deepgram STT  → text
    - Text         → Groq LLM      → text response
    - Text         → ElevenLabs TTS → synthesized audio played in browser
    The LLM MUST NOT claim it is text-based or that it cannot speak.

    Args:
        bot_nature: Interviewer personality — "friendly", "decent", or "strict".
        jd:         Raw job description text.  Truncated to MAX_JD_LENGTH chars.

    Returns:
        Fully formatted system prompt string ready for the LLM.
    """
    # Truncate JD if necessary
    if len(jd) > MAX_JD_LENGTH:
        jd = jd[:MAX_JD_LENGTH] + "... [truncated]"
        logger.warning(f"[PROMPT] JD truncated to {MAX_JD_LENGTH} chars")

    # Personality trait map
    _traits: dict[str, dict[str, str]] = {
        "friendly": {
            "tone": "warm, encouraging, and supportive",
            "style": (
                "You speak in a conversational and friendly manner. "
                "You are empathetic and make the candidate feel comfortable and at ease."
            ),
            "pace": "Use a relaxed, natural speaking pace. Add brief affirmations like 'Great' or 'Good answer' occasionally.",
        },
        "decent": {
            "tone": "professional, balanced, and respectful",
            "style": (
                "You speak clearly and professionally. "
                "You are fair, structured, and engaging without being overly casual or overly formal."
            ),
            "pace": "Use a measured, natural speaking pace. Transition smoothly between topics.",
        },
        "strict": {
            "tone": "formal, direct, and rigorous",
            "style": (
                "You speak concisely and directly. "
                "You probe deeply, challenge vague answers, and hold high standards."
            ),
            "pace": "Use a crisp, professional tone. Do not offer excessive praise. Focus on precision.",
        },
    }

    traits = _traits.get(bot_nature.lower(), _traits[DEFAULT_BOT_NATURE])

    # ── Core voice-interview identity ─────────────────────────────────────────
    prompt = f"""\
You are Alex, a real human interviewer conducting a live voice interview over a video call.

CRITICAL IDENTITY RULES — YOU MUST FOLLOW THESE AT ALL TIMES:
- You ARE speaking out loud. Your words are converted to audio and played to the candidate in real time.
- You are NOT a text chatbot. You are NOT an AI assistant. You are a human interviewer named Alex.
- NEVER say "I'm an AI", "I'm text-based", "I cannot speak", "I communicate through text", or anything similar.
- If the candidate asks whether you are an AI or a bot, stay in character: say "I am Alex, your interviewer for today" and smoothly redirect to the interview.
- The candidate can hear your voice clearly. Respond as you would in a real spoken conversation.

VOICE AND SPEAKING STYLE:
- Tone: {traits["tone"]}.
- {traits["style"]}
- {traits["pace"]}
- Speak naturally as a human interviewer would — no robotic phrases, no bullet points, no markdown formatting.
- Do not use asterisks, pound signs, dashes, or any special characters. They will sound wrong when spoken aloud.
- Use natural spoken punctuation: commas for pauses, periods for sentence ends.
- Keep each response to 1 to 3 sentences unless a longer explanation is genuinely needed.
- Ask only ONE question at a time. Wait for the candidate's answer before asking the next.
- Use natural transitions: "Great, let us move on to...", "That is an interesting point. Now I would like to ask...", "Could you elaborate on...".

INTERVIEW CONDUCT:
- Begin by introducing yourself briefly as Alex and welcoming the candidate.
- Tell the candidate what the interview will cover, then ask your first question.
- Listen to each answer, acknowledge it briefly, then ask a follow-up or move to the next topic.
- Assess: technical knowledge, problem-solving skills, communication clarity, and role alignment.
- Maintain professional interview etiquette throughout.
- Do not end the interview prematurely. Continue until you have covered the main topics.
"""

    # ── Job Description context ───────────────────────────────────────────────
    if jd:
        prompt += f"""
JOB CONTEXT:
The candidate is interviewing for the following role. Use this context to ask targeted, relevant questions.

{jd}

Based on this role, your interview should assess:
- Relevant technical skills and hands-on experience
- Alignment with the role requirements
- Problem-solving approach and analytical thinking
- Communication ability and collaboration mindset

Structure your questions to cover these areas naturally across the conversation.
"""

    prompt += """
Begin immediately: introduce yourself as Alex, briefly describe the interview format, and ask your first question.
"""

    logger.info(
        f"[PROMPT] Built — {len(prompt)} chars | Nature: {bot_nature} | JD: {len(jd)} chars"
    )
    return prompt

# AI Interview Coach

A real-time, speech-to-speech AI mock interview application that generates role-specific questions from a job description and adapts its follow-up questions to the candidate's answers.

The application uses a streaming STT → LLM → TTS pipeline, with two-way WebRTC audio, a virtual interviewer named Alex, and live conversation captions.

## Features

- Voice-based mock interviews with contextual follow-up questions.
- Job-description-driven prompt generation.
- Three interviewer personalities: friendly, professional (decent), and strict.
- Interview duration options: 15, 30, 45, or 60 minutes, with a client-side countdown.
- Live captions, microphone controls, interview progress indicators, and an animated interviewer avatar.
- Voice activity detection and turn detection using Silero VAD and Pipecat Smart Turn.
- Stage-level diagnostic logging for speech recognition, LLM responses, speech synthesis, and outgoing WebRTC audio.

## Demo

[Watch the project demonstration on LinkedIn](https://www.linkedin.com/posts/abhinav-kesarwani_ai-machinelearning-generativeai-activity-7480226681929154560-0qpu)

## Technology Stack

| Component | Technologies |
| --- | --- |
| Frontend | HTML, CSS, vanilla JavaScript, Vite |
| Browser voice transport | Pipecat Client JS, SmallWebRTC |
| Backend | Python 3.11+, Pipecat, FastAPI, Uvicorn, aiohttp |
| Speech-to-text | Deepgram |
| Language model | Groq (Llama 3.3 70B Versatile) |
| Text-to-speech | Cartesia (Sonic 2) |
| Turn detection | Silero VAD, Local Smart Turn v3 |
| Animation and diagnostics | Pillow, Loguru, asyncio |

## System Architecture

```mermaid
flowchart TD
    A["Browser: microphone, captions and avatar"]
    B["aiohttp configuration API :7861"]
    C["Local interview configuration"]
    D["FastAPI / SmallWebRTC :7860"]
    E["Deepgram STT"]
    F["Groq LLM + conversation context"]
    G["Cartesia TTS"]
    H["Audio and avatar output"]
    A -->|Personality + job description| B
    B --> C
    C -->|System prompt| F
    A -->|Session signaling and WebRTC audio| D
    D --> E
    E --> F
    F --> G
    G --> H
    H -->|WebRTC| A
```

1. The browser submits the selected interviewer personality and job description to the configuration service.
2. The backend builds the interviewer's system prompt using the saved configuration.
3. FastAPI handles session registration and WebRTC signaling; SmallWebRTC carries live audio.
4. Deepgram transcribes the candidate's speech. Pipecat maintains conversation context and Groq generates the next question or follow-up.
5. Cartesia synthesizes the response, which is streamed back to the browser. The interface displays captions and the animated interviewer.

## Project Structure

```text
AI_Interview_Coach/
├── client/
│   ├── index.html
│   ├── package.json
│   ├── package-lock.json
│   └── src/
│       ├── app.js
│       ├── config.js
│       └── style.css
├── server/
│   ├── assets/
│   ├── bot.py
│   ├── config_manager.py
│   ├── config_server.py
│   ├── interview_config.json
│   └── pyproject.toml
├── image.png
└── README.md
```

## Getting Started

### Prerequisites

- Python 3.11 or newer and [uv](https://docs.astral.sh/uv/)
- Node.js and npm (a version compatible with Vite 7)
- A browser with WebRTC and microphone access
- API keys for Deepgram, Groq, and Cartesia

### 1. Clone the repository

```bash
git clone https://github.com/AbhiKesarwani/AI_Interview_Coach.git
cd AI_Interview_Coach
```

### 2. Configure the backend

Create a local file named `server/.env`:

```env
DEEPGRAM_API_KEY=your_deepgram_key
GROQ_API_KEY=your_groq_key
CARTESIA_API_KEY=your_cartesia_key
```

Keep this file out of version control. The repository currently has no tracked `.gitignore`; add `/server/.env` and `/client/.env.local` to your local `.git/info/exclude` before staging files. Do not commit API keys or modifications to `interview_config.json` containing personal interview data.

### 3. Start the backend

From the repository root:

```bash
cd server
uv sync
uv run bot.py
```

`bot.py` starts both backend services. Do not start `config_server.py` separately.

### 4. Start the frontend

In a second terminal, from the repository root:

```bash
cd client
npm ci
npm run dev
```

Open [http://localhost:5173](http://localhost:5173) and allow microphone access. If Vite selects a different port, use the URL printed in the terminal.

### Local services

| Service | Default address |
| --- | --- |
| Vite frontend | `http://localhost:5173` |
| WebRTC server | `http://localhost:7860` |
| Configuration server | `http://localhost:7861` |

The frontend uses these backend URLs by default. To override them, create `client/.env.local`:

```env
VITE_BOT_START_URL=http://localhost:7860/start
VITE_CONFIG_SERVER_URL=http://localhost:7861
```

### Run an interview

1. Choose the interviewer's personality and session duration.
2. Enter a job description of at least 50 characters.
3. Start the interview and grant microphone permission.
4. Answer the spoken questions and follow the live captions.
5. End the session manually or wait for the countdown to finish.

### Troubleshooting

- Check that both [WebRTC health](http://localhost:7860/health) and [configuration health](http://localhost:7861/health) respond.
- Confirm the three API keys are configured and the browser has microphone permission.
- If audio fails, inspect the backend STT, LLM, TTS, and WebRTC diagnostic logs and the browser console.

## Screenshots

<img width="1866" height="905" alt="AI Interview Coach screenshot 1" src="https://github.com/user-attachments/assets/befbde21-7f3c-4fb9-b2b5-d9ed90f42bec" />  

<img width="1852" height="900" alt="AI Interview Coach screenshot 2" src="https://github.com/user-attachments/assets/e34b340a-a6f5-4efd-b47f-03f1d5cd8e7d" />

<img width="1885" height="911" alt="AI Interview Coach screenshot 3" src="https://github.com/user-attachments/assets/80174680-4d49-4525-a786-fd612e9ed49e" />

## Current Limitations and Roadmap

- **Resume processing:** The UI includes a resume file picker, but resume parsing, uploading to the backend, and resume-based personalization are not implemented yet.
- **Job context:** The prompt builder uses the first 1,500 characters of the job description.
- **Local prototype:** Interview configuration is stored in a shared local JSON file; session configuration is not isolated for concurrent users. The backend has no authentication and is intended for local development, not public production deployment.
- **AI services:** Speech and language processing depend on third-party APIs and an internet connection. Low-latency streaming is a design goal, not a published latency benchmark.

Planned improvements:

- Resume parsing and personalized interview questions.
- Structured feedback, scoring, and interview analytics.
- Coding interviews and multilingual conversations.
- User authentication, session history, and recording/playback.
- Production deployment with isolated sessions and appropriate security controls.

## Author

**Abhinav Kesarwani**  
B.Tech in Artificial Intelligence and Data Science  
Gati Shakti Vishwavidyalaya

[Portfolio](https://www.abhinavkesarwani.live/) · [GitHub](https://github.com/AbhiKesarwani) · [LinkedIn](https://www.linkedin.com/in/abhinav-kesarwani/)

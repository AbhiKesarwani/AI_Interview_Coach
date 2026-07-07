# 🎤 AI Interview Coach

A real-time **Speech-to-Speech AI Interview Platform** that simulates a realistic technical interview using modern AI technologies. The application conducts voice-based interviews, asks contextual follow-up questions based on a Job Description (and optionally a resume), and responds naturally using AI-generated speech.

Instead of interacting through text, candidates communicate with the interviewer completely through voice, creating an interview experience similar to speaking with a human recruiter.

---

## ✨ Features

* 🎙️ Real-time Speech-to-Speech Interview
* 🤖 AI-powered interviewer with natural conversations
* 📄 Job Description based interview generation
* 📑 Optional Resume Upload for personalized questions
* 🎯 Dynamic follow-up questions based on previous responses
* 🗣️ Natural AI voice responses
* 🎥 Animated interviewer avatar
* ⚡ Low-latency WebRTC communication
* 💬 Context-aware conversation using LLMs

---

## 🛠️ Tech Stack

### Frontend

* React
* Vite
* JavaScript
* WebRTC

### Backend

* Python
* FastAPI
* Pipecat

### AI Services

* Deepgram (Speech-to-Text)
* Groq LLM
* Cartesia (Text-to-Speech)

### Other Technologies

* AsyncIO
* WebSockets
* PIL
* Loguru

---

## 🏗️ System Architecture

```text
Candidate
     │
     ▼
Browser (React + WebRTC)
     │
     ▼
FastAPI Backend
     │
     ▼
Deepgram STT
     │
     ▼
Groq LLM
     │
     ▼
Cartesia TTS
     │
     ▼
WebRTC Audio Stream
     │
     ▼
Candidate hears AI Interviewer
```

---

## 🚀 How It Works

1. Enter the Job Description.
2. (Optional) Upload your resume.
3. Start the interview.
4. Speak naturally with the AI interviewer.
5. Your speech is converted into text using Deepgram.
6. Groq LLM analyzes the conversation and generates contextual interview questions.
7. Cartesia converts the response into natural speech.
8. The interviewer responds in real time while maintaining conversational context.

---

## 📂 Project Structure

```text
AI-Interview-Coach
│
├── client/
│   ├── src/
│   ├── public/
│   └── package.json
│
├── server/
│   ├── assets/
│   ├── bot.py
│   ├── config_manager.py
│   ├── config_server.py
│   ├── interview_config.json
│   ├── requirements.txt
│   └── .env
│
├── README.md
└── .gitignore
```

---

## ⚙️ Installation

### Clone the repository

```bash
git clone https://github.com/your-username/AI-Interview-Coach.git
cd AI-Interview-Coach
```

---

### Backend

```bash
cd server
uv sync
uv run bot.py
```

---

### Frontend

```bash
cd client
npm install
npm run dev
```

---

## 🔑 Environment Variables

Create a `.env` file inside the `server` directory.

```env
DEEPGRAM_API_KEY=your_key

GROQ_API_KEY=your_key

CARTESIA_API_KEY=your_key
```

---

## 🎬 Demo Workflow

1. Select interviewer personality.
2. Paste a Job Description.
3. (Optional) Upload a resume.
4. Start Interview.
5. Answer interview questions through voice.
6. Receive AI-generated spoken responses.

---

## 📸 Screenshots
<img width="1866" height="905" alt="image" src="https://github.com/user-attachments/assets/befbde21-7f3c-4fb9-b2b5-d9ed90f42bec" />  

<img width="1852" height="900" alt="image" src="https://github.com/user-attachments/assets/e34b340a-a6f5-4efd-b47f-03f1d5cd8e7d" />

<img width="1885" height="911" alt="image" src="https://github.com/user-attachments/assets/80174680-4d49-4525-a786-fd612e9ed49e" />

---

## 🎥 Demo Video

Link:- https://www.linkedin.com/posts/abhinav-kesarwani_ai-machinelearning-generativeai-activity-7480226681929154560-0qpu?utm_source=share&utm_medium=member_desktop&rcm=ACoAAEIUa9IB1N78githf0Fv8-dUSg7-hw3D9hI

---

## 🌟 Future Improvements

* Interview feedback and scoring
* Technical coding interviews
* Multi-language support
* Emotion and sentiment analysis
* Interview analytics dashboard
* Authentication and user history
* Interview recording and playback
* Cloud deployment

---

## ⚠️ Note

This project uses third-party AI services (Deepgram, Groq, and Cartesia) that require API keys. For this reason, a public live deployment is not provided. The application can be run locally after configuring the required environment variables.

---

## 👨‍💻 Author

**Abhinav Kesarwani**

B.Tech – Artificial Intelligence & Data Science

Gati Shakti Vishwavidyalaya

GitHub: https://github.com/AbhiKesarwani

LinkedIn: https://www.linkedin.com/in/abhinav-kesarwani/

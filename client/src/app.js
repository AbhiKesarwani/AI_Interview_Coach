/**
 * AI Interview Coach — Frontend Application
 *
 * Architecture: 3-screen SPA (setup → loading → interview)
 * Backend/WebRTC/Pipecat logic: UNCHANGED from original
 * UI additions: 8-state interviewer image map, loading countdown,
 *               4-step loading checklist, mic pulse ring
 */

import { PipecatClient, RTVIEvent } from '@pipecat-ai/client-js';
import {
  DEFAULT_TRANSPORT,
  TRANSPORT_CONFIG,
  createTransport,
} from './config';

/* ─────────────────────────────────────────────────────────────
   Interview stage sequence (for auto-advancing the label)
───────────────────────────────────────────────────────────── */
const STAGES = [
  'Introduction',
  'Technical Discussion',
  'Project Experience',
  'Problem Solving',
  'Behavioural',
  'HR & Culture Fit',
  'Wrap-up',
];

/* ─────────────────────────────────────────────────────────────
   Main Application Class
───────────────────────────────────────────────────────────── */
class VoiceChatClient {
  constructor() {
    /* ── Backend / WebRTC (UNCHANGED) ── */
    this.client       = null;
    this.transportType = DEFAULT_TRANSPORT;
    this.isConnected  = false;

    /* ── UI state ── */
    this.currentScreen      = 'setup';
    this.isMicMuted         = false;
    this.interviewerState   = 'greeting';
    this.interviewDuration  = 30;
    this.stageIndex         = 0;
    this.interviewStartTime = null;
    this.timerInterval      = null;
    this.stageInterval      = null;
    this.messageCount       = 0;
    this.jdDrawerOpen       = false;

    this.setupDOM();
    this.setupEventListeners();
  }

  /* ═══════════════════════════════════════════════════════════
     DOM REFERENCES
  ═══════════════════════════════════════════════════════════ */
  setupDOM() {
    /* ── Legacy hidden elements (preserved for config.js) ── */
    this.transportSelect = document.getElementById('transport-select');
    this.connectBtn      = document.getElementById('connect-btn');
    this.micStatus       = document.getElementById('mic-status');
    this.eventsLog       = document.getElementById('events-log');

    /* ── Legacy sidebar stubs — prevent null-ref errors ── */
    this.sidebar          = document.getElementById('sidebar');
    this.sidebarBackdrop  = document.getElementById('sidebar-backdrop');
    this.sidebarCloseBtn  = document.getElementById('sidebar-close-btn');
    this.hamburgerSetup   = document.getElementById('hamburger-btn-setup');
    this.hamburgerIntview = document.getElementById('hamburger-btn-interview');

    /* ── Setup screen ── */
    this.jdTextarea        = document.getElementById('jd-textarea');
    this.botNatureSelect   = document.getElementById('bot-nature-select');
    this.jobRoleInput      = document.getElementById('job-role-input');
    this.startInterviewBtn = document.getElementById('start-interview-btn');
    this.jdCharCount       = document.getElementById('jd-char-count');
    this.resumeFileInput   = document.getElementById('resume-file-input');
    this.resumeFilename    = document.getElementById('resume-filename');

    /* ── Duration chips ── */
    this.durationChips = document.querySelectorAll('.duration-chip');

    /* ── Loading screen ── */
    this.lstep1          = document.getElementById('lstep-1');
    this.lstep2          = document.getElementById('lstep-2');
    this.lstep3          = document.getElementById('lstep-3');
    this.lstep4          = document.getElementById('lstep-4');
    this.loadingCountdown = document.getElementById('loading-countdown');

    /* ── Interview screen — top bar ── */
    this.stageLabel    = document.getElementById('stage-label');
    this.timeRemaining = document.getElementById('time-remaining');

    /* ── Interview screen — interviewer (8 states) ── */
    this.botVideoContainer = document.getElementById('bot-video-container');
    this.interviewerImgs   = {
      greeting:  document.getElementById('interviewer-img-greeting'),
      listening: document.getElementById('interviewer-img-listening'),
      speaking:  document.getElementById('interviewer-img-speaking'),
      thinking:  document.getElementById('interviewer-img-thinking'),
      smiling:   document.getElementById('interviewer-img-smiling'),
      asking:    document.getElementById('interviewer-img-asking'),
      waiting:   document.getElementById('interviewer-img-waiting'),
      complete:  document.getElementById('interviewer-img-complete'),
    };
    this.interviewerStateBadge = document.getElementById('interviewer-state-badge');
    this.currentQuestionText   = document.getElementById('current-question-text');

    /* ── Interview screen — transcript ── */
    this.conversationLog = document.getElementById('conversation-log');
    this.transcriptCount = document.getElementById('transcript-count');

    /* ── Interview screen — mic / waveform / pulse ── */
    this.micBtn       = document.getElementById('mic-btn');
    this.micIcon      = document.getElementById('mic-icon');
    this.waveform     = document.getElementById('waveform');
    this.micPulseRing = document.getElementById('mic-pulse-ring');

    /* ── JD Drawer ── */
    this.jdDrawer        = document.getElementById('jd-drawer');
    this.jdBackdrop      = document.getElementById('jd-backdrop');
    this.jdCloseBtn      = document.getElementById('jd-close-btn');
    this.jdDrawerContent = document.getElementById('jd-drawer-content');
    this.viewJdBtn       = document.getElementById('view-jd-btn');

    /* ── End interview buttons ── */
    this.endInterviewBtn  = document.getElementById('end-interview-btn');
    this.endInterviewBtn2 = document.getElementById('end-interview-btn-2');

    /* Add welcome placeholder to transcript */
    this.addConversationMessage('Connect to start your interview', 'placeholder');
  }

  /* ═══════════════════════════════════════════════════════════
     EVENT LISTENERS
  ═══════════════════════════════════════════════════════════ */
  setupEventListeners() {

    /* ── Duration chips ── */
    this.durationChips.forEach(chip => {
      chip.addEventListener('click', () => {
        this.durationChips.forEach(c => c.classList.remove('active'));
        chip.classList.add('active');
        this.interviewDuration = parseInt(chip.dataset.duration, 10);
      });
    });

    /* ── JD character counter ── */
    this.jdTextarea.addEventListener('input', () => {
      const len = this.jdTextarea.value.length;
      this.jdCharCount.textContent = `${len} character${len !== 1 ? 's' : ''}`;
    });

    /* ── Resume file picker ── */
    this.resumeFileInput.addEventListener('change', () => {
      const file = this.resumeFileInput.files[0];
      if (file) {
        this.resumeFilename.textContent = `✓ ${file.name}`;
      }
    });

    /* ── Start Interview button ── */
    this.startInterviewBtn.addEventListener('click', () => {
      if (this.validateConfig()) {
        this.startLoadingSequence();
      }
    });

    /* ── Mic button (interview screen) ── */
    this.micBtn.addEventListener('click', () => {
      if (this.client) {
        const newState = !this.client.isMicEnabled;
        this.client.enableMic(newState);
        this.updateMicButton(newState);
      }
    });

    /* ── End Interview buttons ── */
    this.endInterviewBtn.addEventListener('click',  () => this.disconnect());
    this.endInterviewBtn2.addEventListener('click', () => this.disconnect());

    /* ── JD Drawer ── */
    this.viewJdBtn.addEventListener('click',  () => this.toggleJdDrawer());
    this.jdCloseBtn.addEventListener('click', () => this.closeJdDrawer());
    this.jdBackdrop.addEventListener('click', () => this.closeJdDrawer());

    /* ── Keyboard close ── */
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape') {
        this.closeJdDrawer();
      }
    });
  }

  /* ═══════════════════════════════════════════════════════════
     SCREEN MANAGEMENT
  ═══════════════════════════════════════════════════════════ */
  showScreen(name) {
    this.currentScreen = name;
    document.documentElement.dataset.screen = name;
  }

  /* ═══════════════════════════════════════════════════════════
     LOADING SEQUENCE → then CONNECT
  ═══════════════════════════════════════════════════════════ */
  async startLoadingSequence() {
    this.showScreen('loading');

    /* Reset all steps */
    [this.lstep1, this.lstep2, this.lstep3, this.lstep4].forEach(s => {
      if (s) {
        s.classList.remove('done', 'active');
        const icon = s.querySelector('.loading-step-icon');
        if (icon) icon.textContent = '⏳';
      }
    });
    if (this.loadingCountdown) this.loadingCountdown.textContent = '';

    const markDone = (el) => {
      if (!el) return;
      el.classList.remove('active');
      el.classList.add('done');
      const icon = el.querySelector('.loading-step-icon');
      if (icon) icon.textContent = '✓';
    };
    const markActive = (el) => {
      if (el) el.classList.add('active');
    };

    /* Step 1 — 0.7s */
    markActive(this.lstep1);
    await this.delay(700);
    markDone(this.lstep1);

    /* Step 2 — 0.8s */
    markActive(this.lstep2);
    await this.delay(800);
    markDone(this.lstep2);

    /* Step 3 — 0.7s */
    markActive(this.lstep3);
    await this.delay(700);
    markDone(this.lstep3);

    /* Step 4 — fire connect in parallel, wait at least 0.6s */
    markActive(this.lstep4);
    const connectPromise = this.connect();
    await this.delay(600);
    await connectPromise;
    markDone(this.lstep4);

    /* Countdown 3 → 2 → 1 */
    await this.runCountdown(3);
  }

  /* ── Countdown helper ── */
  async runCountdown(from) {
    if (!this.loadingCountdown) return;
    for (let i = from; i >= 1; i--) {
      this.loadingCountdown.textContent = `Starting in ${i}…`;
      await this.delay(900);
    }
    this.loadingCountdown.textContent = 'Starting now!';
    await this.delay(400);
    this.loadingCountdown.textContent = '';
  }

  delay(ms) {
    return new Promise(resolve => setTimeout(resolve, ms));
  }

  /* ═══════════════════════════════════════════════════════════
     CONNECT — UNCHANGED BACKEND LOGIC
  ═══════════════════════════════════════════════════════════ */
  async connect() {
    try {
      const config = this.getConfig();

      this.addEvent('connecting', `Using ${this.transportType} transport`);
      this.addEvent('config', `Bot Nature: ${config.botNature}, JD Length: ${config.jd.length} chars`);

      /* ── Save config to config server (UNCHANGED) ── */
      const configServerUrl = import.meta.env.VITE_CONFIG_SERVER_URL || 'http://localhost:7861';
      try {
        this.addEvent('saving-config', 'Saving interview configuration...');
        const response = await fetch(`${configServerUrl}/api/interview-config`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ botNature: config.botNature, jd: config.jd }),
        });

        if (!response.ok) {
          const errorData = await response.json().catch(() => ({ error: 'Unknown error' }));
          throw new Error(errorData.error || `Failed to save config: ${response.statusText}`);
        }

        const result = await response.json();
        this.addEvent('config-saved', `Configuration saved: ${result.message}`);
      } catch (error) {
        this.addEvent('config-error', `Failed to save config: ${error.message}`);
        console.warn('Config save failed, continuing with defaults:', error);
      }

      /* ── Create transport (UNCHANGED) ── */
      const transport = await createTransport(this.transportType);

      /* ── Create PipecatClient (UNCHANGED callbacks, new UI hooks added) ── */
      this.client = new PipecatClient({
        transport,
        enableMic: true,
        enableCam: false,
        callbacks: {
          onConnected: () => {
            this.onConnected();
          },
          onDisconnected: () => {
            this.onDisconnected();
          },
          onTransportStateChanged: (state) => {
            this.addEvent('transport-state', state);
            if (state === 'connecting' || state === 'authenticating') {
              this.setInterviewerState('thinking');
            }
          },
          onBotReady: () => {
            this.addEvent('bot-ready', 'Bot is ready to talk');
            this.setInterviewerState('greeting');
          },
          onUserTranscript: (data) => {
            if (data.final) {
              this.addConversationMessage(data.text, 'user');
              this.setInterviewerState('listening');
            }
          },
          onBotTranscript: (data) => {
            this.addConversationMessage(data.text, 'bot');
            /* Use 'asking' if text contains a question mark, else 'speaking' */
            const hasQuestion = data.text.includes('?');
            this.setInterviewerState(hasQuestion ? 'asking' : 'speaking');
            this.updateCurrentQuestion(data.text);
            /* After bot finishes, transition to smiling then waiting */
            clearTimeout(this._speakingTimer);
            this._speakingTimer = setTimeout(() => {
              if (this.isConnected) this.setInterviewerState('smiling');
              this._waitingTimer = setTimeout(() => {
                if (this.isConnected) this.setInterviewerState('waiting');
              }, 1200);
            }, 2800);
          },
          onError: (error) => {
            this.addEvent('error', error.message);
            if (!this.isConnected) {
              this.showScreen('setup');
            }
          },
        },
      });

      /* ── Audio / Video (UNCHANGED) ── */
      this.setupAudio();

      /* ── Connect (UNCHANGED) ── */
      const connectParams = TRANSPORT_CONFIG[this.transportType];
      await this.client.connect(connectParams);

    } catch (error) {
      this.addEvent('error', error.message);
      console.error('Connection error:', error);
      this.showScreen('setup');
    }
  }

  /* ═══════════════════════════════════════════════════════════
     DISCONNECT — UNCHANGED
  ═══════════════════════════════════════════════════════════ */
  async disconnect() {
    if (this.client) {
      await this.client.disconnect();
    }
  }

  /* ═══════════════════════════════════════════════════════════
     AUDIO / VIDEO SETUP — UNCHANGED LOGIC
  ═══════════════════════════════════════════════════════════ */
  setupAudio() {
    // Keep a reference so we can reuse the same element across renegotiations.
    this._remoteAudioEl = null;

    this.client.on(RTVIEvent.TrackStarted, (track, participant) => {
      if (!participant?.local) {
        if (track.kind === 'audio') {
          console.log('[Frontend] Remote audio track received — kind:', track.kind, 'id:', track.id, 'readyState:', track.readyState, 'enabled:', track.enabled);
          this.addEvent('track-started', 'Bot audio track received');

          // Reuse existing element if the track is the same to avoid duplicate elements.
          if (this._remoteAudioEl && this._remoteAudioEl.srcObject) {
            const existingTracks = this._remoteAudioEl.srcObject.getAudioTracks();
            if (existingTracks.length > 0 && existingTracks[0].id === track.id) {
              console.log('[Frontend] Audio element already playing this track — skipping duplicate');
              return;
            }
            // Different track on existing element — update it.
            this._remoteAudioEl.srcObject = new MediaStream([track]);
            console.log('[Frontend] Updated existing audio element with new track');
          } else {
            // Create a fresh audio element.
            const audio = document.createElement('audio');
            audio.autoplay = true;
            audio.playsInline = true;
            audio.muted = false;
            audio.srcObject = new MediaStream([track]);
            document.body.appendChild(audio);
            this._remoteAudioEl = audio;
            console.log('[Frontend] Audio element created and appended to DOM');
            this.addEvent('audio-element-created', 'Bot audio element created');
          }

          // Explicitly call play() — autoplay alone is blocked by browser policy
          // when there has been no recent user gesture.  We always call play() so
          // that the rejection promise is visible in the log.
          const playPromise = this._remoteAudioEl.play();
          console.log('[Frontend] Calling audio.play() …');
          this.addEvent('audio-play-called', 'Calling audio.play()');
          if (playPromise !== undefined) {
            playPromise.then(() => {
              console.log('[Frontend] Audio playback started successfully');
              this.addEvent('audio-playback-started', 'Audio playback started');
            }).catch(err => {
              console.error('[Frontend] audio.play() rejected:', err.name, err.message);
              this.addEvent('audio-play-failed', `${err.name}: ${err.message}`);
              // Autoplay policy block — try again muted, then unmute once playing.
              // This satisfies Chrome/Safari which allow muted autoplay.
              if (err.name === 'NotAllowedError') {
                console.warn('[Frontend] Autoplay blocked — retrying muted then unmuting');
                this._remoteAudioEl.muted = true;
                this._remoteAudioEl.play().then(() => {
                  this._remoteAudioEl.muted = false;
                  console.log('[Frontend] Audio unmuted and playing after muted retry');
                  this.addEvent('audio-playback-started', 'Audio playing (muted retry)');
                }).catch(e2 => {
                  console.error('[Frontend] Muted retry also failed:', e2.message);
                  this.addEvent('audio-play-failed', `Muted retry failed: ${e2.message}`);
                });
              }
            });
          }

          // Log track health changes.
          track.addEventListener('ended', () => {
            console.warn('[Frontend] Remote audio track ended unexpectedly');
            this.addEvent('audio-track-ended', 'Bot audio track ended');
          });
          track.addEventListener('mute', () => {
            console.warn('[Frontend] Remote audio track muted');
          });
          track.addEventListener('unmute', () => {
            console.log('[Frontend] Remote audio track unmuted');
          });

        } else if (track.kind === 'video') {
          this.addEvent('track-started', 'Bot video track');
          this.setupVideoTrack(track);
        }
      }
    });

    this.client.on(RTVIEvent.TrackStopped, (track, participant) => {
      if (!participant?.local) {
        if (track.kind === 'audio') {
          console.log('[Frontend] Remote audio track stopped — id:', track.id);
          this.addEvent('track-stopped', 'Bot audio track stopped');
          if (this._remoteAudioEl) {
            this._remoteAudioEl.srcObject = null;
            this._remoteAudioEl.remove();
            this._remoteAudioEl = null;
          }
        } else if (track.kind === 'video') {
          this.addEvent('track-stopped', 'Bot video track');
          this.clearVideoTrack();
        }
      }
    });
  }

  /* ── Video track handling — UNCHANGED logic ── */
  setupVideoTrack(track) {
    const existingVideo = this.botVideoContainer.querySelector('video');
    if (existingVideo?.srcObject) {
      const oldTrack = existingVideo.srcObject.getVideoTracks()[0];
      if (oldTrack?.id === track.id) return;
    }
    Object.values(this.interviewerImgs).forEach(img => img.style.display = 'none');
    const existingEl = this.botVideoContainer.querySelector('video');
    if (existingEl) {
      existingEl.srcObject = new MediaStream([track]);
      return;
    }
    const videoEl = document.createElement('video');
    videoEl.autoplay = true;
    videoEl.playsInline = true;
    videoEl.muted = true;
    videoEl.style.cssText = 'position:absolute;inset:0;width:100%;height:100%;object-fit:cover;object-position:top;';
    videoEl.srcObject = new MediaStream([track]);
    this.botVideoContainer.appendChild(videoEl);
  }

  clearVideoTrack() {
    const video = this.botVideoContainer.querySelector('video');
    if (video?.srcObject) {
      video.srcObject.getTracks().forEach(t => t.stop());
      video.srcObject = null;
      video.remove();
    }
    Object.values(this.interviewerImgs).forEach(img => img.style.display = '');
    this.setInterviewerState('greeting');
  }

  /* ═══════════════════════════════════════════════════════════
     CONNECTED / DISCONNECTED
  ═══════════════════════════════════════════════════════════ */
  onConnected() {
    this.isConnected = true;
    this.addEvent('connected', 'Successfully connected to bot');

    this.showScreen('interview');
    this.setInterviewerState('greeting');

    this.micBtn.disabled = false;
    this.updateMicButton(true);

    this.jdDrawerContent.textContent = this.jdTextarea.value;

    this.startTimer();
    this.startStageAdvance();

    const placeholder = this.conversationLog.querySelector('.chat-bubble.placeholder');
    if (placeholder) placeholder.remove();
  }

  onDisconnected() {
    this.isConnected = false;
    this.addEvent('disconnected', 'Disconnected from bot');

    clearInterval(this.timerInterval);
    clearInterval(this.stageInterval);
    clearTimeout(this._speakingTimer);
    clearTimeout(this._waitingTimer);

    this.micBtn.disabled = true;
    this.isMicMuted = false;
    this.updateMicButton(false);

    this.closeJdDrawer();

    /* Show complete state briefly before returning to setup */
    this.setInterviewerState('complete');

    this.stageIndex   = 0;
    this.messageCount = 0;

    setTimeout(() => {
      this.showScreen('setup');
      this.conversationLog.innerHTML = '';
      this.addConversationMessage('Connect to start your interview', 'placeholder');
      this.transcriptCount.textContent = '0 messages';
    }, 800);
  }

  /* ═══════════════════════════════════════════════════════════
     INTERVIEWER STATE MACHINE — 8 states
  ═══════════════════════════════════════════════════════════ */
  setInterviewerState(state) {
    if (this.interviewerState === state) return;
    this.interviewerState = state;

    /* Fade images */
    Object.values(this.interviewerImgs).forEach(img => img.classList.remove('active'));
    const target = this.interviewerImgs[state];
    if (target) target.classList.add('active');

    /* Update badge */
    const badge = this.interviewerStateBadge;
    if (badge) {
      badge.className = `interviewer-state-badge state-${state}`;
      badge.textContent = state.charAt(0).toUpperCase() + state.slice(1);
    }
  }

  /* ═══════════════════════════════════════════════════════════
     CURRENT QUESTION
  ═══════════════════════════════════════════════════════════ */
  updateCurrentQuestion(text) {
    const sentences = text.match(/[^.!?]+[.!?]+/g) || [text];
    const question  = sentences.find(s => s.includes('?')) || sentences[sentences.length - 1];
    this.currentQuestionText.textContent = question.trim();
  }

  /* ═══════════════════════════════════════════════════════════
     TIMER
  ═══════════════════════════════════════════════════════════ */
  startTimer() {
    this.interviewStartTime = Date.now();
    const totalMs = this.interviewDuration * 60 * 1000;

    const update = () => {
      const elapsed   = Date.now() - this.interviewStartTime;
      const remaining = Math.max(0, totalMs - elapsed);
      const mins = Math.floor(remaining / 60000);
      const secs = Math.floor((remaining % 60000) / 1000);
      this.timeRemaining.textContent = `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
      if (remaining === 0) {
        clearInterval(this.timerInterval);
        this.disconnect();
      }
    };
    update();
    this.timerInterval = setInterval(update, 1000);
  }

  /* ═══════════════════════════════════════════════════════════
     STAGE AUTO-ADVANCE
  ═══════════════════════════════════════════════════════════ */
  startStageAdvance() {
    this.stageIndex = 0;
    this.stageLabel.textContent = STAGES[0];

    const stageMs = (this.interviewDuration * 60 * 1000) / STAGES.length;
    this.stageInterval = setInterval(() => {
      this.stageIndex = Math.min(this.stageIndex + 1, STAGES.length - 1);
      this.stageLabel.textContent = STAGES[this.stageIndex];
      if (this.stageIndex === STAGES.length - 1) clearInterval(this.stageInterval);
    }, stageMs);
  }

  /* ═══════════════════════════════════════════════════════════
     MIC BUTTON
  ═══════════════════════════════════════════════════════════ */
  updateMicButton(enabled) {
    this.isMicMuted = !enabled;
    if (enabled) {
      this.micBtn.classList.remove('muted');
      this.waveform.classList.add('active');
      if (this.micPulseRing) this.micPulseRing.classList.add('active');
    } else {
      this.micBtn.classList.add('muted');
      this.waveform.classList.remove('active');
      if (this.micPulseRing) this.micPulseRing.classList.remove('active');
    }
    this.micStatus.textContent = enabled ? 'Mic is On' : 'Mic is Off';
  }

  /* ═══════════════════════════════════════════════════════════
     SIDEBAR (no-ops — sidebar removed but stubs preserved)
  ═══════════════════════════════════════════════════════════ */
  openSidebar()  { /* sidebar removed */ }
  closeSidebar() { /* sidebar removed */ }

  /* ═══════════════════════════════════════════════════════════
     JD DRAWER
  ═══════════════════════════════════════════════════════════ */
  toggleJdDrawer() {
    this.jdDrawerOpen ? this.closeJdDrawer() : this.openJdDrawer();
  }
  openJdDrawer() {
    this.jdDrawerOpen = true;
    this.jdDrawer.classList.add('open');
    this.jdBackdrop.classList.add('open');
  }
  closeJdDrawer() {
    this.jdDrawerOpen = false;
    this.jdDrawer.classList.remove('open');
    this.jdBackdrop.classList.remove('open');
  }

  /* ═══════════════════════════════════════════════════════════
     CHAT BUBBLES
  ═══════════════════════════════════════════════════════════ */
  addConversationMessage(text, role) {
    const wrap = document.createElement('div');
    wrap.className = `chat-bubble ${role}`;

    if (role === 'placeholder') {
      const p = document.createElement('div');
      p.className = 'chat-text';
      p.textContent = text;
      wrap.appendChild(p);
    } else {
      const meta = document.createElement('div');
      meta.className = 'chat-meta';

      const roleSpan = document.createElement('span');
      roleSpan.className = 'chat-role';
      roleSpan.textContent = role === 'user' ? 'You' : 'Alex';

      const timeSpan = document.createElement('span');
      timeSpan.className = 'chat-time';
      timeSpan.textContent = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });

      meta.appendChild(roleSpan);
      meta.appendChild(timeSpan);

      const bubble = document.createElement('div');
      bubble.className = 'chat-text';
      bubble.textContent = text;

      wrap.appendChild(meta);
      wrap.appendChild(bubble);

      this.messageCount++;
      this.transcriptCount.textContent = `${this.messageCount} message${this.messageCount !== 1 ? 's' : ''}`;
    }

    this.conversationLog.appendChild(wrap);
    this.conversationLog.scrollTop = this.conversationLog.scrollHeight;
  }

  /* ═══════════════════════════════════════════════════════════
     EVENTS LOG (hidden, preserved for debugging)
  ═══════════════════════════════════════════════════════════ */
  addEvent(eventName, data) {
    const entry = document.createElement('div');
    entry.className = 'event-entry';
    entry.textContent = `[${new Date().toLocaleTimeString()}] ${eventName}: ${typeof data === 'string' ? data : JSON.stringify(data)}`;
    this.eventsLog.appendChild(entry);
    this.eventsLog.scrollTop = this.eventsLog.scrollHeight;
  }

  /* ═══════════════════════════════════════════════════════════
     VALIDATE CONFIG
  ═══════════════════════════════════════════════════════════ */
  validateConfig() {
    const jd = this.jdTextarea.value.trim();
    if (!jd) {
      this.jdTextarea.focus();
      this.jdTextarea.style.borderColor = 'var(--red)';
      setTimeout(() => { this.jdTextarea.style.borderColor = ''; }, 2000);
      this.jdCharCount.textContent = 'Please enter a Job Description (required)';
      this.jdCharCount.style.color = 'var(--red)';
      setTimeout(() => {
        this.jdCharCount.style.color = '';
        this.jdCharCount.textContent = `${jd.length} characters`;
      }, 2500);
      return false;
    }
    if (jd.length < 50) {
      this.jdTextarea.focus();
      this.jdTextarea.style.borderColor = 'var(--red)';
      setTimeout(() => { this.jdTextarea.style.borderColor = ''; }, 2000);
      this.jdCharCount.textContent = `Need at least 50 characters (${jd.length} entered)`;
      this.jdCharCount.style.color = 'var(--red)';
      setTimeout(() => {
        this.jdCharCount.style.color = '';
        this.jdCharCount.textContent = `${jd.length} characters`;
      }, 2500);
      return false;
    }
    return true;
  }

  /* ═══════════════════════════════════════════════════════════
     GET CONFIG — UNCHANGED
  ═══════════════════════════════════════════════════════════ */
  getConfig() {
    return {
      botNature: this.botNatureSelect.value,
      jd:        this.jdTextarea.value.trim(),
    };
  }
}

/* ── Bootstrap ── */
window.addEventListener('DOMContentLoaded', () => {
  new VoiceChatClient();
});
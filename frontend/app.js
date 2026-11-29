/* ============================================================
   EDITH - Frontend JavaScript
   WebSocket chat, voice recording, phone commands
   ============================================================ */

const API_HOST = location.hostname || 'localhost';
const API_BASE = `${location.protocol === 'https:' ? 'https' : 'http'}://${API_HOST}:8000`;
const WS_URL = `${location.protocol === 'https:' ? 'wss' : 'ws'}://${API_HOST}:8000/ws/chat`;

let ws = null;
let mediaRecorder = null;
let isRecording = false;
let audioChunks = [];
let recordingStopTimer = null;
let speechInputRecognition = null;
let voiceRepliesEnabled = true;
let activeReplyAudio = null;
let wakeRecognition = null;
let wakeWordEnabled = false;
let awaitingWakeCommand = false;
let clapWakeEnabled = false;
let clapAudioStream = null;
let clapAudioContext = null;
let clapAnimationFrame = null;
let clapCooldownUntil = 0;
let clapRearmTimer = null;
let clapWakeAutoRearm = true;

// ── Init ─────────────────────────────────────────────────────────────────────
document.addEventListener('DOMContentLoaded', () => {
  initWebSocket();
  updateClock();
  setInterval(updateClock, 1000);
  loadStatus();
  refreshSecurityStatus();
  loadKnowledgeFiles();
  startClapWake();

  // Enter to send
  document.getElementById('messageInput').addEventListener('keydown', e => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      sendMessage();
    }
  });
});

// ── Clock ─────────────────────────────────────────────────────────────────────
function updateClock() {
  const now = new Date();
  document.getElementById('clockDisplay').textContent =
    now.toLocaleTimeString('en-IN', { hour12: false });
}

// ── Status ────────────────────────────────────────────────────────────────────
async function loadStatus() {
  try {
    const res = await fetch(`${API_BASE}/api/status`);
    const data = await res.json();

    document.getElementById('aiProvider').textContent = `AI: ${data.ai_provider.toUpperCase()}`;
    document.getElementById('modelInfo').textContent = data.ai_provider.toUpperCase();

    const androidDevices = data.devices?.android?.length || 0;
    const iosDevices = data.devices?.ios?.length || 0;
    const total = androidDevices + iosDevices;

    if (total > 0) {
      document.getElementById('deviceStatus').textContent = `📱 ${total} device(s)`;
      document.getElementById('devicesInfo').textContent =
        `Android: ${androidDevices}, iOS: ${iosDevices}`;
    } else {
      document.getElementById('deviceStatus').textContent = 'No device connected';
      document.getElementById('devicesInfo').textContent = 'None connected';
    }

    const historyRes = await fetch(`${API_BASE}/api/memory/history?limit=1000`);
    if (historyRes.ok) {
      const historyData = await historyRes.json();
      document.getElementById('memoryInfo').textContent = `${historyData.history.length} msgs`;
    }

    // Update greeting
    const hour = new Date().getHours();
    const greeting = hour < 12 ? 'Good Morning' : hour < 18 ? 'Good Afternoon' : 'Good Evening';
    document.getElementById('greeting').textContent = `${greeting}, ${data.user}`;
  } catch (e) {
    console.error('Status error:', e);
  }
}

// ── WebSocket ─────────────────────────────────────────────────────────────────
function initWebSocket() {
  ws = new WebSocket(WS_URL);

  ws.onopen = () => {
    setStatus(true);
    console.log('EDITH WebSocket connected');
  };

  ws.onmessage = (event) => {
    const data = JSON.parse(event.data);
    handleServerMessage(data);
  };

  ws.onclose = () => {
    setStatus(false);
    // Reconnect after 3 seconds
    setTimeout(initWebSocket, 3000);
  };

  ws.onerror = (err) => {
    console.error('WebSocket error:', err);
    setStatus(false);
  };
}

function setStatus(online) {
  const dot = document.getElementById('statusDot');
  const text = document.getElementById('statusText');
  if (online) {
    dot.classList.add('online');
    text.textContent = 'ONLINE';
  } else {
    dot.classList.remove('online');
    text.textContent = 'RECONNECTING...';
  }
}

function setVoiceStatus(message, state = '') {
  const label = document.getElementById('voiceStatus');
  const hud = document.getElementById('voiceHud');
  if (label) label.textContent = message;
  if (hud) {
    hud.classList.remove('is-listening', 'is-speaking', 'is-processing');
    if (state) hud.classList.add(`is-${state}`);
  }
}

// ── Messages ──────────────────────────────────────────────────────────────────
let currentStreamDiv = null;

function handleServerMessage(data) {
  if (data.type === 'text') {
    if (!currentStreamDiv) setVoiceStatus('EDITH IS THINKING', 'processing');
    if (!currentStreamDiv) {
      currentStreamDiv = addMessage('', 'edith', true);
    }
    if (data.content) {
      currentStreamDiv.textContent += data.content;
    }
    if (data.done) {
      const completedReply = currentStreamDiv.textContent.trim();
      currentStreamDiv.classList.remove('streaming');
      currentStreamDiv = null;
      refreshMemoryCount();
      if (completedReply && voiceRepliesEnabled) {
        speakReply(completedReply);
      } else {
        setVoiceStatus('CLAP SENSOR ACTIVE · LISTENING', 'listening');
        scheduleClapWakeRearm(300);
      }
    }
  } else if (data.type === 'search') {
    addMessage(data.content, 'edith', false, true);
  }
  scrollToBottom();
}

function toggleVoiceReplies() {
  voiceRepliesEnabled = !voiceRepliesEnabled;
  const button = document.getElementById('voiceReplyBtn');
  button.classList.toggle('off', !voiceRepliesEnabled);
  button.setAttribute('aria-pressed', String(voiceRepliesEnabled));
  button.title = voiceRepliesEnabled ? 'Turn spoken replies off' : 'Turn spoken replies on';
  if (!voiceRepliesEnabled) {
    if (activeReplyAudio) activeReplyAudio.pause();
    if ('speechSynthesis' in window) window.speechSynthesis.cancel();
  } else if ('speechSynthesis' in window) {
    // A direct click lets browsers unlock speech playback after autoplay blocking.
    speakWithBrowser('Voice replies are on.');
  } else {
    addMessage('This browser does not provide built-in speech. EDITH will try its configured voice service for replies.', 'edith');
  }
}

async function speakReply(text) {
  if (!voiceRepliesEnabled) return;
  // Prefer the browser's built-in voice for replies. It starts immediately
  // after the user's send action and avoids waiting on a network TTS service.
  if ('speechSynthesis' in window) {
    speakWithBrowser(text);
    return;
  }
  try {
    const response = await fetch(`${API_BASE}/api/voice/speak`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message: text })
    });
    if (!response.ok) throw new Error('Text-to-speech request failed');
    const audioUrl = URL.createObjectURL(await response.blob());
    activeReplyAudio = new Audio(audioUrl);
    activeReplyAudio.onended = () => URL.revokeObjectURL(audioUrl);
    activeReplyAudio.onerror = () => {
      URL.revokeObjectURL(audioUrl);
      speakWithBrowser(text);
    };
    await activeReplyAudio.play();
  } catch (e) {
    speakWithBrowser(text);
  }
}

function speakWithBrowser(text, { force = false, rearmClap = true, onend = null, onerror = null } = {}) {
  if ((!voiceRepliesEnabled && !force) || !('speechSynthesis' in window)) return false;
  window.speechSynthesis.cancel();
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.rate = 1;
  utterance.volume = 1;
  utterance.onstart = () => setVoiceStatus('EDITH IS SPEAKING', 'speaking');
  utterance.onend = () => {
    if (clapWakeEnabled) {
      setVoiceStatus('CLAP SENSOR ACTIVE · LISTENING', 'listening');
    } else {
      setVoiceStatus(
        wakeWordEnabled ? 'SPIDEY WAKE WORD ACTIVE' : 'READY · TAP THE SPIDER TO SPEAK',
        wakeWordEnabled ? 'listening' : ''
      );
    }
    if (rearmClap) scheduleClapWakeRearm();
    if (onend) onend();
  };
  utterance.onerror = () => {
    setVoiceStatus('VOICE PLAYBACK NEEDS ATTENTION');
    if (onerror) onerror();
    else addMessage('Your browser could not play the voice reply. Check that device volume is on and a speech voice is available.', 'edith');
    if (rearmClap) scheduleClapWakeRearm();
  };
  window.speechSynthesis.speak(utterance);
  return true;
}

function toggleWakeWord() {
  if (wakeWordEnabled) {
    stopWakeWord();
    return;
  }

  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!Recognition) {
    setVoiceStatus('WAKE WORD NOT SUPPORTED IN THIS BROWSER');
    addMessage('Spidey wake word is not supported in this browser. Try the latest Chrome or Edge, or use the microphone button.', 'edith');
    return;
  }

  wakeRecognition = new Recognition();
  wakeRecognition.continuous = true;
  wakeRecognition.interimResults = true;
  wakeRecognition.lang = navigator.language || 'en-US';
  wakeRecognition.onresult = handleWakeWordResult;
  wakeRecognition.onerror = event => {
    if (event.error === 'not-allowed' || event.error === 'service-not-allowed') {
      stopWakeWord();
      addMessage('Microphone access was blocked. Allow microphone access in your browser, then turn Spidey mode on again.', 'edith');
    } else if (event.error === 'network') {
      stopWakeWord();
      addMessage('The browser speech recognition service is unavailable. Use the microphone button or try again when online.', 'edith');
    } else {
      setVoiceStatus('SPIDEY LISTENING ERROR');
    }
  };
  wakeRecognition.onend = () => {
    if (wakeWordEnabled) {
      setTimeout(() => {
        if (wakeWordEnabled) {
          try { wakeRecognition.start(); } catch (e) { /* It may already be restarting. */ }
        }
      }, 300);
    }
  };

  wakeWordEnabled = true;
  setWakeWordButton(true);
  try {
    wakeRecognition.start();
    speakWithBrowser('Wake word mode is on. I am listening.');
  } catch (e) {
    stopWakeWord();
    addMessage(`Could not start Spidey listening: ${e.message}`, 'edith');
  }
}

async function startClapWake() {
  if (clapWakeEnabled || !clapWakeAutoRearm) return;
  if (!navigator.mediaDevices?.getUserMedia || !window.AudioContext) {
    setVoiceStatus('CLAP WAKE NEEDS CHROME OR EDGE');
    addMessage('Clap wake needs microphone support. Open EDITH at localhost in Chrome or Edge and allow microphone access.', 'edith');
    return;
  }
  // Unlock browser speech from the user's clap-enable click. Later clap events
  // come from the microphone and do not count as browser user gestures.
  unlockBrowserSpeech();
  try {
    // Clap wake runs while this page is open; the microphone is used to detect a sharp clap.
    clapAudioStream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false }
    });
    clapAudioContext = new AudioContext();
    await clapAudioContext.resume();
    const source = clapAudioContext.createMediaStreamSource(clapAudioStream);
    const analyser = clapAudioContext.createAnalyser();
    analyser.fftSize = 1024;
    source.connect(analyser);
    const samples = new Float32Array(analyser.fftSize);
    clapWakeEnabled = true;

    const detectClap = () => {
      if (!clapWakeEnabled) return;
      analyser.getFloatTimeDomainData(samples);
      let peak = 0;
      let sumSquares = 0;
      for (const sample of samples) {
        const magnitude = Math.abs(sample);
        if (magnitude > peak) peak = magnitude;
        sumSquares += sample * sample;
      }
      const rms = Math.sqrt(sumSquares / samples.length);
      // Require a brief, loud transient and a cooldown to reduce accidental triggers.
      if (performance.now() > clapCooldownUntil && peak > 0.35 && rms > 0.045) {
        clapCooldownUntil = performance.now() + 1200;
        stopClapWake();
        setVoiceStatus('CLAP DETECTED · PREPARING GREETING…', 'processing');
        speakClapGreeting();
        return;
      }
      clapAnimationFrame = requestAnimationFrame(detectClap);
    };
    clapAnimationFrame = requestAnimationFrame(detectClap);
    setVoiceStatus('CLAP SENSOR ACTIVE · LISTENING', 'listening');
  } catch (error) {
    stopClapWake();
    const message = error.name === 'NotAllowedError'
      ? 'Microphone access was blocked. Allow it in your browser’s site settings, then reload EDITH to enable clap wake.'
      : `Could not start clap activation: ${error.message}`;
    addMessage(message, 'edith');
    setVoiceStatus('CLAP ACTIVATION NEEDS ATTENTION');
  }
}

function unlockBrowserSpeech() {
  if (!('speechSynthesis' in window)) return;
  const unlock = new SpeechSynthesisUtterance('EDITH');
  unlock.volume = 0;
  unlock.rate = 10;
  window.speechSynthesis.speak(unlock);
  window.speechSynthesis.cancel();
}

async function speakClapGreeting() {
  setVoiceStatus('CLAP DETECTED · ASKING HOW I CAN HELP…', 'speaking');
  try {
    const response = await fetch(`${API_BASE}/api/desktop/wake-prompt`, { method: 'POST' });
    if (!response.ok) throw new Error('Local Windows voice is unavailable');
    setVoiceStatus('GREETING SPOKEN · LISTENING FOR YOUR COMMAND', 'listening');
    setTimeout(startRecording, 500);
  } catch (error) {
    setVoiceStatus('WINDOWS VOICE FAILED · TRYING BROWSER SPEECH', 'processing');
    // Keep clap wake usable in browsers that have already unlocked speech playback.
    const promptStarted = speakWithBrowser('How can I help you?', {
      force: true,
      rearmClap: false,
      onend: () => setTimeout(startRecording, 500),
      onerror: () => setTimeout(startRecording, 500)
    });
    if (!promptStarted) startRecording();
  }
}

function scheduleClapWakeRearm(delay = 1000) {
  if (!clapWakeAutoRearm || clapWakeEnabled) return;
  if (clapRearmTimer !== null) clearTimeout(clapRearmTimer);
  clapRearmTimer = setTimeout(() => {
    clapRearmTimer = null;
    startClapWake();
  }, delay);
}

function stopClapWake() {
  clapWakeEnabled = false;
  if (clapAnimationFrame !== null) cancelAnimationFrame(clapAnimationFrame);
  clapAnimationFrame = null;
  if (clapAudioStream) clapAudioStream.getTracks().forEach(track => track.stop());
  clapAudioStream = null;
  if (clapAudioContext) clapAudioContext.close().catch(() => {});
  clapAudioContext = null;
}

window.addEventListener('pagehide', () => {
  clapWakeAutoRearm = false;
  if (clapRearmTimer !== null) clearTimeout(clapRearmTimer);
  stopClapWake();
});

function stopWakeWord() {
  wakeWordEnabled = false;
  awaitingWakeCommand = false;
  setWakeWordButton(false);
  if (wakeRecognition) wakeRecognition.stop();
}

function setWakeWordButton(active) {
  const button = document.getElementById('wakeWordBtn');
  button.classList.toggle('wake-active', active);
  button.setAttribute('aria-pressed', String(active));
  button.title = active
    ? 'Spidey is listening. Click to turn wake word off.'
    : 'Turn on Spidey wake word. Browser speech recognition may send audio to its speech service.';
  const heroButton = document.getElementById('wakeWordHeroBtn');
  if (heroButton) {
    heroButton.classList.toggle('wake-active', active);
    heroButton.setAttribute('aria-pressed', String(active));
    heroButton.textContent = active ? '🕷  SPIDEY WAKE WORD: ON · TAP TO STOP' : '🕷  ENABLE “SPIDEY” WAKE WORD';
  }
  setVoiceStatus(active ? 'SPIDEY WAKE WORD ACTIVE' : 'READY · TAP THE SPIDER TO SPEAK', active ? 'listening' : '');
}

function handleWakeWordResult(event) {
  for (let index = event.resultIndex; index < event.results.length; index++) {
    const result = event.results[index];
    const transcript = result[0].transcript.trim();
    if (!result.isFinal || !transcript) continue;

    if (awaitingWakeCommand) {
      awaitingWakeCommand = false;
      sendRecognizedCommand(transcript);
      continue;
    }

    const match = transcript.match(/\bspidey\b[,:;.!?\s-]*(.*)$/i);
    if (!match) continue;

    const command = match[1].trim();
    if (command) {
      sendRecognizedCommand(command);
    } else {
      awaitingWakeCommand = true;
      addMessage('I’m listening. What can I help you with?', 'edith');
      speakReply('I’m listening. What can I help you with?');
    }
  }
}

function sendRecognizedCommand(command) {
  if (!ws || ws.readyState !== WebSocket.OPEN) {
    addMessage('I heard you, but EDITH is disconnected. Reconnect and try again.', 'edith');
    return;
  }
  setVoiceStatus('SENDING YOUR COMMAND', 'processing');
  addMessage(command, 'user');
  currentStreamDiv = null;
  ws.send(JSON.stringify({ message: command }));
}

function addMessage(text, sender = 'user', streaming = false, isSearch = false) {
  const container = document.getElementById('chatContainer');
  const msgDiv = document.createElement('div');
  msgDiv.className = `message ${sender === 'edith' ? 'edith-message' : 'user-message'}`;

  const avatarDiv = document.createElement('div');
  avatarDiv.className = 'message-avatar';
  avatarDiv.textContent = sender === 'edith' ? 'E' : 'U';

  const contentDiv = document.createElement('div');
  contentDiv.className = 'message-content';

  const senderDiv = document.createElement('div');
  senderDiv.className = 'message-sender';
  senderDiv.textContent = sender === 'edith' ? 'EDITH' : 'YOU';

  const textDiv = document.createElement('div');
  textDiv.className = `message-text${streaming ? ' streaming' : ''}${isSearch ? ' search-result' : ''}`;
  textDiv.textContent = text;

  contentDiv.appendChild(senderDiv);
  contentDiv.appendChild(textDiv);
  msgDiv.appendChild(avatarDiv);
  msgDiv.appendChild(contentDiv);
  container.appendChild(msgDiv);

  scrollToBottom();
  return textDiv;
}

function scrollToBottom() {
  const container = document.getElementById('chatContainer');
  container.scrollTop = container.scrollHeight;
}

async function refreshMemoryCount() {
  try {
    const res = await fetch(`${API_BASE}/api/memory/history?limit=1000`);
    if (!res.ok) return;
    const data = await res.json();
    document.getElementById('memoryInfo').textContent = `${data.history.length} msgs`;
  } catch (e) {
    console.error('Memory count error:', e);
  }
}

function sendMessage() {
  const input = document.getElementById('messageInput');
  const message = input.value.trim();
  if (!message || !ws || ws.readyState !== WebSocket.OPEN) return;

  setVoiceStatus('EDITH IS THINKING', 'processing');
  addMessage(message, 'user');
  ws.send(JSON.stringify({ message }));
  input.value = '';
  currentStreamDiv = null;
}

function clearChat() {
  const container = document.getElementById('chatContainer');
  container.innerHTML = '';
  addMessage('Chat cleared. How can I help you, Boss?', 'edith');
}

// ── Voice Input ───────────────────────────────────────────────────────────────
async function toggleVoice() {
  if (isRecording) {
    if (speechInputRecognition) speechInputRecognition.stop();
    else stopRecording();
  } else {
    startRecording();
  }
}

async function startRecording() {
  // Prefer browser speech recognition: it avoids depending on the backend's
  // Whisper model, which may not be installed or loaded on this machine.
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (Recognition) {
    try {
      const recognition = new Recognition();
      speechInputRecognition = recognition;
      recognition.lang = navigator.language || 'en-US';
      recognition.continuous = false;
      recognition.interimResults = true;
      let transcript = '';
      let hadError = false;
      let browserSpeechUnavailable = false;

      recognition.onresult = event => {
        for (let i = event.resultIndex; i < event.results.length; i++) {
          if (event.results[i].isFinal) transcript += event.results[i][0].transcript;
        }
      };
      recognition.onerror = event => {
        hadError = true;
        if (event.error === 'network') {
          browserSpeechUnavailable = true;
          setVoiceStatus('BROWSER SPEECH OFFLINE · SWITCHING TO LOCAL MIC', 'processing');
          addMessage('The browser speech service is unavailable. Switching to EDITH’s local microphone recorder.', 'edith');
          return;
        }
        const message = event.error === 'not-allowed' || event.error === 'service-not-allowed'
          ? 'Microphone access is blocked. Allow microphone access for this page, then try again.'
          : 'I could not hear that. Please try again, speaking clearly near the microphone.';
        addMessage(message, 'edith');
      };
      recognition.onend = () => {
        speechInputRecognition = null;
        isRecording = false;
        document.getElementById('voiceBtn').classList.remove('recording');
        document.getElementById('recordingIndicator').classList.remove('active');
        if (transcript.trim()) {
          setVoiceStatus('SENDING YOUR COMMAND', 'processing');
          document.getElementById('messageInput').value = transcript.trim();
          sendMessage();
        } else if (browserSpeechUnavailable) {
          setVoiceStatus('LOCAL MIC ACTIVE · SPEAK NOW', 'listening');
          startMediaRecording({ autoStopMs: 9000 });
        } else if (!hadError) {
          setVoiceStatus('I DIDN’T CATCH THAT · TRY AGAIN');
          addMessage('I didn’t catch any speech. Tap the microphone and try again.', 'edith');
          scheduleClapWakeRearm(1200);
        } else {
          setVoiceStatus('VOICE INPUT NEEDS ATTENTION');
          scheduleClapWakeRearm(1200);
        }
      };
      recognition.start();
      isRecording = true;
      document.getElementById('voiceBtn').classList.add('recording');
      document.getElementById('recordingIndicator').classList.add('active');
      document.querySelector('#recordingIndicator span').textContent = 'Listening… speak now';
      setVoiceStatus('LISTENING · SPEAK NOW', 'listening');
      return;
    } catch (e) {
      speechInputRecognition = null;
      console.warn('Browser speech recognition could not start; using microphone recording.', e);
    }
  }

  await startMediaRecording();
}

async function startMediaRecording({ autoStopMs = 0 } = {}) {
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    audioChunks = [];
    const preferredType = ['audio/webm;codecs=opus', 'audio/ogg;codecs=opus']
      .find(type => MediaRecorder.isTypeSupported(type));
    mediaRecorder = new MediaRecorder(stream, preferredType ? { mimeType: preferredType } : {});

    mediaRecorder.ondataavailable = (e) => {
      if (e.data.size > 0) audioChunks.push(e.data);
    };

    mediaRecorder.onstop = async () => {
      const mimeType = mediaRecorder.mimeType || 'audio/webm';
      const extension = mimeType.includes('ogg') ? 'ogg' : mimeType.includes('mp4') ? 'm4a' : 'webm';
      const audioBlob = new Blob(audioChunks, { type: mimeType });
      await sendAudio(audioBlob, extension);
      stream.getTracks().forEach(t => t.stop());
    };

    mediaRecorder.start();
    isRecording = true;

    document.getElementById('voiceBtn').classList.add('recording');
    document.getElementById('recordingIndicator').classList.add('active');
    document.querySelector('#recordingIndicator span').textContent = 'Recording… tap mic to stop';
    setVoiceStatus('RECORDING · TAP MIC WHEN DONE', 'listening');
    if (autoStopMs > 0) {
      document.querySelector('#recordingIndicator span').textContent = 'Listening… EDITH will finish recording shortly';
      recordingStopTimer = setTimeout(() => stopRecording(), autoStopMs);
    }
  } catch (e) {
    setVoiceStatus('MICROPHONE ACCESS BLOCKED');
    addMessage('Microphone access was blocked. Allow microphone access for this page, then try again.', 'edith');
    console.error('Recording error:', e);
  }
}

function stopRecording() {
  if (recordingStopTimer !== null) {
    clearTimeout(recordingStopTimer);
    recordingStopTimer = null;
  }
  if (mediaRecorder && isRecording) {
    mediaRecorder.stop();
    isRecording = false;
    document.getElementById('voiceBtn').classList.remove('recording');
    document.getElementById('recordingIndicator').classList.remove('active');
  }
}

async function sendAudio(audioBlob, extension) {
  const formData = new FormData();
  formData.append('audio', audioBlob, `voice.${extension}`);

  try {
    const res = await fetch(`${API_BASE}/api/voice/transcribe`, {
      method: 'POST',
      body: formData
    });
    if (!res.ok) throw new Error(`Transcription failed (${res.status})`);
    const data = await res.json();
    if (data.text) {
      setVoiceStatus('SENDING YOUR COMMAND', 'processing');
      document.getElementById('messageInput').value = data.text;
      sendMessage();
    } else {
      setVoiceStatus('COULD NOT TRANSCRIBE · TRY AGAIN');
      addMessage('I couldn’t transcribe that recording. Try speaking again, or check that the speech model is installed.', 'edith');
      scheduleClapWakeRearm(1200);
    }
  } catch (e) {
    console.error('Audio transcription error:', e);
    setVoiceStatus('VOICE TRANSCRIPTION FAILED');
    addMessage('Voice transcription failed. Please try again or type your message.', 'edith');
    scheduleClapWakeRearm(1200);
  }
}

// ── Phone Commands ────────────────────────────────────────────────────────────
async function phoneCommand(command) {
  addMessage(command, 'user');

  try {
    const res = await fetch(`${API_BASE}/api/phone/command`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ command, device_type: 'auto' })
    });
    const data = await res.json();
    addMessage(data.result, 'edith');
  } catch (e) {
    addMessage(`Phone command failed: ${e.message}`, 'edith');
  }
}

async function connectAndroid() {
  const ip = document.getElementById('androidIp').value.trim();
  if (!ip) { alert('Enter Android IP address'); return; }
  const pairingPortText = document.getElementById('androidPairingPort').value.trim();
  const pairingCode = document.getElementById('androidPairingCode').value.trim();
  const connectPortText = document.getElementById('androidConnectPort').value.trim();
  if (Boolean(pairingPortText) !== Boolean(pairingCode)) {
    addMessage('For Android 11+ wireless debugging, enter both the pairing port and six-digit pairing code shown on your phone.', 'edith');
    return;
  }

  addMessage(`Connecting to Android device at ${ip}...`, 'user');

  try {
    const res = await fetch(`${API_BASE}/api/phone/connect/android`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        ip,
        port: connectPortText ? Number(connectPortText) : 5555,
        pairing_port: pairingPortText ? Number(pairingPortText) : null,
        pairing_code: pairingCode || null
      })
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Connection request failed');
    addMessage(data.result, 'edith');
    loadStatus();
  } catch (e) {
    addMessage(`Android connection failed: ${e.message}`, 'edith');
  }
}

async function connectIOS() {
  addMessage('Scanning for iOS devices via USB...', 'user');
  try {
    const res = await fetch(`${API_BASE}/api/phone/devices`);
    if (!res.ok) throw new Error('Could not scan for devices');
    const data = await res.json();
    const iosDevices = data.devices?.ios || [];
    if (iosDevices.length > 0) {
      addMessage(`Found iPhone: ${iosDevices.join(', ')}. Connect it by USB and tap Trust on the phone.`, 'edith');
      loadStatus();
    } else {
      addMessage('No iPhone found. Connect it by USB, unlock it, and tap Trust This Computer. iOS control is limited to supported functions such as battery and screenshots.', 'edith');
    }
  } catch (e) {
    addMessage(`iPhone scan failed: ${e.message}`, 'edith');
  }
}

// ── Research ──────────────────────────────────────────────────────────────────
async function quickResearch() {
  const query = prompt('What do you want to research?');
  if (!query) return;

  addMessage(`Search: ${query}`, 'user');
  if (ws && ws.readyState === WebSocket.OPEN) {
    ws.send(JSON.stringify({ message: `search for ${query}` }));
  }
}

async function getNews() {
  const topic = prompt('News topic? (leave blank for tech news)') || 'technology';
  addMessage(`Get latest news on: ${topic}`, 'user');

  try {
    const res = await fetch(`${API_BASE}/api/research/news?topic=${encodeURIComponent(topic)}`);
    const data = await res.json();
    const newsText = data.news.slice(0, 3).map((n, i) =>
      `${i+1}. ${n.title}\n   ${n.body?.substring(0,100)}...`
    ).join('\n\n');
    addMessage(newsText || 'No news found', 'edith');
  } catch (e) {
    addMessage('Could not fetch news', 'edith');
  }
}

async function showHistory() {
  try {
    const res = await fetch(`${API_BASE}/api/memory/history`);
    const data = await res.json();
    const count = data.history.length;
    addMessage(`Loaded ${count} messages from memory.`, 'edith');
  } catch (e) {
    addMessage('Could not load history', 'edith');
  }
}

// ── Remember ──────────────────────────────────────────────────────────────────
async function rememberFact() {
  const key = document.getElementById('rememberKey').value.trim();
  const value = document.getElementById('rememberValue').value.trim();
  if (!key || !value) { alert('Fill in both key and value'); return; }

  try {
    const res = await fetch(`${API_BASE}/api/memory/remember`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ key, value })
    });
    if (!res.ok) {
      const error = await res.json().catch(() => ({}));
      throw new Error(error.detail || 'The server could not save this fact');
    }
    addMessage(`Got it, Boss. I'll remember that your ${key} is ${value}.`, 'edith');
    document.getElementById('rememberKey').value = '';
    document.getElementById('rememberValue').value = '';
    loadStatus();
  } catch (e) {
    addMessage(`Could not save to memory: ${e.message}`, 'edith');
  }
}

// ── Uploaded reference files ──────────────────────────────────────────────────
async function loadKnowledgeFiles() {
  const list = document.getElementById('knowledgeList');
  if (!list) return;
  try {
    const res = await fetch(`${API_BASE}/api/knowledge`);
    if (!res.ok) throw new Error('Could not load reference files');
    const data = await res.json();
    list.replaceChildren();
    for (const documentInfo of data.documents || []) {
      const row = document.createElement('div');
      row.className = 'knowledge-entry';
      const name = document.createElement('span');
      name.className = 'knowledge-name';
      name.textContent = `${documentInfo.filename} · ${Math.max(1, Math.ceil(documentInfo.characters / 1000))}k chars`;
      const remove = document.createElement('button');
      remove.className = 'knowledge-remove';
      remove.type = 'button';
      remove.textContent = 'Remove';
      remove.setAttribute('aria-label', `Remove ${documentInfo.filename}`);
      remove.addEventListener('click', () => deleteKnowledgeFile(documentInfo.id, documentInfo.filename));
      row.append(name, remove);
      list.appendChild(row);
    }
  } catch (e) {
    const status = document.getElementById('knowledgeStatus');
    if (status) status.textContent = e.message;
  }
}

async function uploadKnowledgeFiles() {
  const picker = document.getElementById('knowledgeFiles');
  const button = document.getElementById('uploadKnowledgeBtn');
  const status = document.getElementById('knowledgeStatus');
  const files = Array.from(picker.files || []);
  if (!files.length) {
    status.textContent = 'Choose one or more files first.';
    return;
  }

  button.disabled = true;
  const results = [];
  for (const file of files) {
    status.textContent = `Adding ${file.name}…`;
    try {
      const formData = new FormData();
      formData.append('file', file);
      const res = await fetch(`${API_BASE}/api/knowledge/upload`, { method: 'POST', body: formData });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || `Upload failed (${res.status})`);
      results.push(`Added ${file.name}`);
    } catch (e) {
      results.push(`${file.name}: ${e.message}`);
    }
  }
  button.disabled = false;
  picker.value = '';
  status.textContent = results.join(' · ');
  await loadKnowledgeFiles();
}

async function deleteKnowledgeFile(id, filename) {
  if (!confirm(`Remove ${filename} from EDITH's reference files?`)) return;
  const status = document.getElementById('knowledgeStatus');
  try {
    const res = await fetch(`${API_BASE}/api/knowledge/${id}`, { method: 'DELETE' });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || 'Could not remove that file');
    status.textContent = `Removed ${filename}.`;
    await loadKnowledgeFiles();
  } catch (e) {
    status.textContent = e.message;
  }
}

// ── Windows Defender ─────────────────────────────────────────────────────────
async function refreshSecurityStatus() {
  const status = document.getElementById('securityStatus');
  if (!status) return;
  status.textContent = 'Checking Microsoft Defender…';
  try {
    const response = await fetch(`${API_BASE}/api/security/status`);
    const data = await response.json();
    if (!data.available) {
      status.textContent = data.message || 'Microsoft Defender status is unavailable on this PC.';
      return;
    }
    if (data.antivirusEnabled && data.realTimeProtectionEnabled) {
      const updated = data.signatureLastUpdated
        ? ` · signatures updated ${new Date(data.signatureLastUpdated).toLocaleString()}`
        : '';
      status.textContent = `Microsoft Defender real-time protection is ON${updated}.`;
    } else {
      status.textContent = data.message || 'Microsoft Defender real-time protection is off. Check Windows Security.';
    }
  } catch (error) {
    status.textContent = `Could not check Windows Defender: ${error.message}`;
  }
}

async function runSecurityQuickScan() {
  const button = document.getElementById('securityQuickScanBtn');
  const result = document.getElementById('securityResult');
  button.disabled = true;
  result.textContent = 'Asking Microsoft Defender to start a quick scan…';
  try {
    const response = await fetch(`${API_BASE}/api/security/quick-scan`, { method: 'POST' });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.detail || 'Windows Defender could not start the scan.');
    result.textContent = data.message;
  } catch (error) {
    result.textContent = error.message;
  } finally {
    button.disabled = false;
  }
}

async function scanSelectedFile() {
  const picker = document.getElementById('securityFile');
  const button = document.getElementById('securityFileScanBtn');
  const result = document.getElementById('securityResult');
  const file = picker.files?.[0];
  if (!file) {
    result.textContent = 'Choose a file first. EDITH sends it only to Windows Defender on this PC for scanning.';
    return;
  }
  if (file.size > 50 * 1024 * 1024) {
    result.textContent = 'Choose a file smaller than 50 MB to scan.';
    return;
  }

  button.disabled = true;
  result.textContent = `Sending ${file.name} to Microsoft Defender for a custom scan…`;
  try {
    const formData = new FormData();
    formData.append('file', file, file.name);
    const response = await fetch(`${API_BASE}/api/security/file-scan`, { method: 'POST', body: formData });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.detail || `File scan failed (${response.status}).`);
    result.textContent = `${file.name}: ${data.message}`;
  } catch (error) {
    result.textContent = error.message;
  } finally {
    button.disabled = false;
  }
}

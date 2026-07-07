/**
 * Project configuration — SmallWebRTC transport only
 */

export const AVAILABLE_TRANSPORTS = ['smallwebrtc'];

export const DEFAULT_TRANSPORT = 'smallwebrtc';

const botStartUrl =
  import.meta.env.VITE_BOT_START_URL || 'http://localhost:7860/start';

if (!import.meta.env.VITE_BOT_START_URL) {
  console.warn(
    'VITE_BOT_START_URL not configured, using default: http://localhost:7860/start'
  );
}

const smallWebRTCConfig = {
  endpoint: botStartUrl,
  requestData: {
    enableDefaultIceServers: true,
    transport: 'webrtc',
  },
};

export const TRANSPORT_CONFIG = {
  smallwebrtc: smallWebRTCConfig,
};

/**
 * Create a SmallWebRTC transport instance.
 */
export async function createTransport(transportType) {
  if (transportType === 'smallwebrtc') {
    const { SmallWebRTCTransport } = await import(
      '@pipecat-ai/small-webrtc-transport'
    );
    return new SmallWebRTCTransport();
  }

  throw new Error(
    `Unsupported transport type: "${transportType}". Only "smallwebrtc" is supported.`
  );
}
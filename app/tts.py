"""Commercially-permitted Tamil TTS only.
Providers: Azure AI Speech / Google Cloud TTS (paid accounts with free tiers, commercial use
under their terms) or the creator's own uploaded voice. OmniVoice is deliberately NOT used
because its weights are CC BY-NC (non-commercial)."""
import base64, httpx
from . import config

class TTSError(RuntimeError):
    pass

def synthesize_tamil(text: str, out_path: str) -> str:
    provider = config.TTS_PROVIDER.lower()
    if provider == "azure":
        if not config.AZURE_SPEECH_KEY:
            raise TTSError("AZURE_SPEECH_KEY not set in environment")
        ssml = (f"<speak version='1.0' xml:lang='ta-IN'><voice name='{config.AZURE_TAMIL_VOICE}'>"
                f"{text}</voice></speak>")
        url = f"https://{config.AZURE_SPEECH_REGION}.tts.speech.microsoft.com/cognitiveservices/v1"
        r = httpx.post(url, content=ssml.encode(), timeout=60, headers={
            "Ocp-Apim-Subscription-Key": config.AZURE_SPEECH_KEY,
            "Content-Type": "application/ssml+xml",
            "X-Microsoft-OutputFormat": "audio-24khz-48kbitrate-mono-mp3"})
        r.raise_for_status()
        open(out_path, "wb").write(r.content)
        return out_path
    if provider == "google":
        if not config.GOOGLE_TTS_API_KEY:
            raise TTSError("GOOGLE_TTS_API_KEY not set in environment")
        r = httpx.post("https://texttospeech.googleapis.com/v1/text:synthesize",
                       params={"key": config.GOOGLE_TTS_API_KEY}, timeout=60, json={
                           "input": {"text": text},
                           "voice": {"languageCode": "ta-IN", "name": config.GOOGLE_TAMIL_VOICE},
                           "audioConfig": {"audioEncoding": "MP3"}})
        r.raise_for_status()
        open(out_path, "wb").write(base64.b64decode(r.json()["audioContent"]))
        return out_path
    raise TTSError("No commercial TTS provider configured. Set TTS_PROVIDER=azure|google with API key, "
                   "or upload your own voice recording for this product.")

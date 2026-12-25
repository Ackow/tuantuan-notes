"""EdgeTTS 神经语音朗读服务：精选自然中英文音色，内置内存 LRU 缓存避免重复合成。"""
import asyncio
import re
from collections import OrderedDict

import edge_tts

from services.config_store import get_config

CURATED_VOICES = [
    {"id": "zh-CN-XiaoxiaoNeural", "label": "晓晓（温暖自然女声）", "lang": "zh"},
    {"id": "zh-CN-YunxiNeural", "label": "云希（阳光清朗男声）", "lang": "zh"},
    {"id": "zh-CN-XiaoyiNeural", "label": "晓伊（活泼轻快女声）", "lang": "zh"},
    {"id": "zh-CN-YunjianNeural", "label": "云健（沉稳播音男声）", "lang": "zh"},
    {"id": "zh-CN-YunyangNeural", "label": "云扬（专业解说男声）", "lang": "zh"},
]

VALID_VOICE_IDS = {v["id"] for v in CURATED_VOICES}
DEFAULT_ZH_VOICE = "zh-CN-XiaoxiaoNeural"
DEFAULT_EN_VOICE = "en-US-AvaNeural"

_AUDIO_CACHE = OrderedDict()
_MAX_CACHE_ITEMS = 40


def clean_speech_text(text):
    cleaned = re.sub(r"```[\s\S]*?```", " 代码片段 ", str(text or ""))
    cleaned = re.sub(r"`([^`]+)`", r"\1", cleaned)
    cleaned = re.sub(r"[#*_~>\[\]()]", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:1200]


async def _synth_async(text, voice, rate):
    communicate = edge_tts.Communicate(text, voice=voice, rate=rate)
    chunks = []
    async for chunk in communicate.stream():
        if chunk.get("type") == "audio":
            chunks.append(chunk["data"])
    return b"".join(chunks)


def synthesize_speech(text, voice=None, lang="zh"):
    cleaned = clean_speech_text(text)
    if not cleaned:
        raise ValueError("没有可朗读的文本内容。")

    if lang == "en":
        chosen_voice = DEFAULT_EN_VOICE
        rate = "-4%"
    else:
        cfg_voice = (voice or get_config().get("tts_voice") or DEFAULT_ZH_VOICE).strip()
        chosen_voice = cfg_voice if cfg_voice in VALID_VOICE_IDS else DEFAULT_ZH_VOICE
        rate = "+4%"

    cache_key = (chosen_voice, rate, cleaned)
    if cache_key in _AUDIO_CACHE:
        _AUDIO_CACHE.move_to_end(cache_key)
        return _AUDIO_CACHE[cache_key]

    audio_bytes = asyncio.run(_synth_async(cleaned, chosen_voice, rate))
    if not audio_bytes:
        raise RuntimeError("EdgeTTS 未返回音频数据。")

    _AUDIO_CACHE[cache_key] = audio_bytes
    while len(_AUDIO_CACHE) > _MAX_CACHE_ITEMS:
        _AUDIO_CACHE.popitem(last=False)
    return audio_bytes

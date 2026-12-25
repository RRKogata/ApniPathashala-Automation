import asyncio
import edge_tts


async def create_audio(script):

    voice = "hi-IN-MadhurNeural"

    communicate = edge_tts.Communicate(
        text=script,
        voice=voice,
        rate="+0%",
        volume="+0%",
        pitch="+0Hz"
    )

    audio_data = bytearray()

    async for chunk in communicate.stream():

        if chunk["type"] == "audio":

            audio_data.extend(chunk["data"])

    if not audio_data:

        raise ValueError(
            "No audio received from voice service."
        )

    return bytes(audio_data)


def generate_audio(script):

    if not script or not script.strip():

        raise ValueError(
            "Script cannot be empty."
        )

    return asyncio.run(
        asyncio.wait_for(
            create_audio(script),
            timeout=120
        )
    )

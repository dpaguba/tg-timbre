TEXTS: dict[str, dict[str, str]] = {
    "en": {
        "start": (
            "🎙 Send me a voice message, video note, audio or video and I'll write out what is said.\n\n"
            "👥 In a group, reply to a voice message with /text.\n\n"
            "⚙️ /settings has languages, model, file format and timestamps."
        ),
        "send_voice": "Send or forward me a voice message, video note, audio or video.",
        "text_hint": "Reply with /text to a voice message, video note, audio or video.",
        "too_long": "I don't transcribe recordings longer than 30 minutes.",
        "too_big": "This file is over 20 MB, and Telegram doesn't let bots download files that large.",
        "no_speech": "I didn't hear any speech in this recording.",
        "error": "Something broke on my side. Try again later.",
        "file_caption": "The transcript is too long for one message, so here it is as a file.",
    },
    "uk": {
        "start": (
            "🎙 Надішли голосове, відеоповідомлення, аудіо чи відео, і я напишу, що там сказано.\n\n"
            "👥 У групі відповідай на голосове командою /text.\n\n"
            "⚙️ У /settings є мови, модель, формат файлу й часові мітки."
        ),
        "send_voice": "Надішли або перешли мені голосове, відеоповідомлення, аудіо чи відео.",
        "text_hint": "Відповідай командою /text на голосове, відеоповідомлення, аудіо чи відео.",
        "too_long": "Записи довші за 30 хвилин я не розшифровую.",
        "too_big": "Файл більший за 20 MB, а Telegram не дає ботам завантажувати такі великі файли.",
        "no_speech": "У цьому записі не чути мовлення.",
        "error": "Щось зламалося з мого боку. Спробуй пізніше.",
        "file_caption": "Розшифровка задовга для одного повідомлення, тому надсилаю її файлом.",
    },
}


def text(key: str, lang: str | None, **values: object) -> str:
    template = TEXTS["uk" if lang == "uk" else "en"][key]
    return template.format(**values)

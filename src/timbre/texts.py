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
        "no_audio": "I couldn't find any sound in this file.",
        "error": "Something broke on my side. Try again later.",
        "file_caption": "The transcript is too long for one message, so here it is as a file.",
        "settings_languages_line": "Languages: {value}",
        "settings_model_line": "Model: {value}",
        "settings_format_line": "File format: {value}",
        "settings_timestamps_line": "Timestamps: {value}",
        "settings_mode_line": "Mode: {value}",
        "settings_auto_detect": "auto-detect",
        "settings_on": "on",
        "settings_off": "off",
        "settings_mode_request": "on request",
        "settings_mode_auto": "automatic",
        "settings_languages_button": "Languages",
        "settings_model_button": "Model",
        "settings_format_button": "File format",
        "settings_any_language_button": "Any language",
        "settings_back_button": "« Back",
        "settings_languages_hint": (
            "Pick the languages spoken in your recordings. "
            "If none is picked, the language is detected automatically."
        ),
        "settings_models_hint": "Pick a model. Smaller models are faster, larger ones are more accurate.",
        "settings_formats_hint": "Pick the file format for transcripts that are too long for one message.",
    },
    "uk": {
        "start": (
            "🎙 Надішли голосове, кружечок, аудіо чи відео, і я напишу, що там сказано.\n\n"
            "👥 У групі відповідай на голосове командою /text.\n\n"
            "⚙️ У /settings є мови, модель, формат файлу й таймкоди."
        ),
        "send_voice": "Надішли або перешли мені голосове, кружечок, аудіо чи відео.",
        "text_hint": "Відповідай командою /text на голосове, кружечок, аудіо чи відео.",
        "too_long": "Записи довші за 30 хвилин я не розшифровую.",
        "too_big": "Файл більший за 20 МБ, а Telegram не дає ботам завантажувати такі великі файли.",
        "no_speech": "У цьому записі не чути мовлення.",
        "no_audio": "Не знайшов у цьому файлі звуку.",
        "error": "Щось зламалося з мого боку. Спробуй пізніше.",
        "file_caption": "Розшифровка задовга для одного повідомлення, тому надсилаю її файлом.",
        "settings_languages_line": "Мови: {value}",
        "settings_model_line": "Модель: {value}",
        "settings_format_line": "Формат файлу: {value}",
        "settings_timestamps_line": "Таймкоди: {value}",
        "settings_mode_line": "Режим: {value}",
        "settings_auto_detect": "автовизначення",
        "settings_on": "увімкнено",
        "settings_off": "вимкнено",
        "settings_mode_request": "за запитом",
        "settings_mode_auto": "автоматично",
        "settings_languages_button": "Мови",
        "settings_model_button": "Модель",
        "settings_format_button": "Формат файлу",
        "settings_any_language_button": "Будь-яка мова",
        "settings_back_button": "« Назад",
        "settings_languages_hint": (
            "Обери мови, якими говорять у твоїх записах. "
            "Якщо не вибрано жодної, мова визначається автоматично."
        ),
        "settings_models_hint": "Обери модель. Менші моделі швидші, більші точніші.",
        "settings_formats_hint": "Обери формат файлу для розшифровок, задовгих для одного повідомлення.",
    },
}


def text(key: str, lang: str | None, **values: object) -> str:
    template = TEXTS["uk" if lang == "uk" else "en"][key]
    return template.format(**values)


NAME = "Timbre: voice messages to text"

PROFILE: dict[str, dict[str, str]] = {
    "en": {
        "short_description": (
            "🎙 Turns voice messages, video notes, audio and video into text. Works in groups too."
        ),
        "description": (
            "🎙 Send or forward me a voice message, a video note, an audio file or a video, "
            "and I'll reply with the text.\n\n"
            "🌐 I recognise the language myself. If you mix languages, pick them in /settings, "
            "and each part will come out in the language it was spoken in.\n\n"
            "⚙️ In /settings: languages, model, file format for long transcripts, timestamps.\n\n"
            "👥 In a group, reply to a voice message with /text, "
            "or turn on automatic mode in the group's /settings.\n\n"
            "Up to 30 minutes and 20 MB per recording."
        ),
    },
    "uk": {
        "short_description": "🎙 Перетворює голосові, кружечки, аудіо й відео на текст. Працює і в групах.",
        "description": (
            "🎙 Надішли або перешли мені голосове, кружечок, аудіо чи відео, і я відповім текстом.\n\n"
            "🌐 Мову визначаю сам. Якщо мішаєш кілька мов, вибери їх у /settings, "
            "і кожну частину я запишу тією мовою, якою її сказали.\n\n"
            "⚙️ У /settings: мови, модель, формат файлу для довгих розшифровок, таймкоди.\n\n"
            "👥 У групі відповідай на голосове командою /text "
            "або ввімкни автоматичний режим у /settings групи.\n\n"
            "До 30 хвилин і 20 МБ на запис."
        ),
    },
}

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    bot_token: str = Field(default="")

    # Групповой чат, куда бот пишет напоминания и сообщения об окончании дедлайнов.
    group_chat_id: int = 0

    # Telegram user id администраторов через запятую.
    admin_ids: str = ""

    # OpenCode Go (OpenAI-совместимый API) для генерации наказаний.
    opencode_api_key: str = ""
    opencode_model: str = "deepseek-v4.1-flash"
    opencode_api_url: str = "https://opencode.ai/inference/go/openai/v1/chat/completions"

    # Ежедневное напоминание в групповой чат.
    reminder_hour: int = 12
    reminder_minute: int = 0

    # Ежедневный квиз по теме ближайшего активного дедлайна.
    quiz_hour: int = 12
    quiz_minute: int = 0

    tz: str = "Europe/Moscow"
    log_level: str = "INFO"
    data_file: str = "data/deadlines.json"
    quiz_state_file: str = "data/quiz_state.json"

    @property
    def admin_id_set(self) -> set[int]:
        ids: set[int] = set()
        for part in self.admin_ids.replace(";", ",").split(","):
            part = part.strip()
            if not part:
                continue
            try:
                ids.add(int(part))
            except ValueError:
                continue
        return ids


settings = Settings()

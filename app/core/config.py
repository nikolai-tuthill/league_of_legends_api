from pydantic_settings import BaseSettings


PLATFORM_TO_REGION: dict[str, str] = {
    "na1": "americas", "br1": "americas", "la1": "americas", "la2": "americas",
    "euw1": "europe", "eun1": "europe", "tr1": "europe", "ru": "europe", "me1": "europe",
    "kr": "asia", "jp1": "asia",
    "sg2": "sea", "th2": "sea", "tw2": "sea", "vn2": "sea", "oc1": "sea",
}


class Settings(BaseSettings):
    riot_api_key: str = ""
    default_region: str = "na1"

    model_config = {"env_file": ".env", "case_sensitive": False}

    def regional_host(self, platform: str | None = None) -> str:
        p = (platform or self.default_region).lower()
        region = PLATFORM_TO_REGION.get(p, "americas")
        return f"https://{region}.api.riotgames.com"

    def platform_host(self, platform: str | None = None) -> str:
        p = (platform or self.default_region).lower()
        return f"https://{p}.api.riotgames.com"


settings = Settings()

from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field

class settings(BaseSettings):
     """
    Single source of truth for all runtime configuration.
    Values are loaded from the .env file, then overridable via environment variables.
    
    LIVE TRADING: Requires TRADING_MODE=live env var AND --live CLI flag.
    Default is paper trading for safety.
    """
     
     model_config = SettingsConfigDict(
          env_file=".env",
            env_file_encoding="utf-8",  
            case_sensitive=False,
     )

     # ------Alpaca Credentials------
     alpaca_api_key: str
     alpaca_secret_key: str
     alpaca_base_url: str = "https://paper-api.alpaca.markets"
     alpaca_data_stream_url: str = "wss://stream.data.alpaca.markets/v2/iex"

     # ------Trading Universe------
     symbols: list[str] = Field(default=["AAPL", "MSFT", "GOOGL"])

     # -------Strategy Parameters------
     fast_ma_period: int = Field(default=5, gt=0)
     slow_ma_period: int = Field(default=20, gt=0)
     rolling_window_size: int = Field(default=50, gt=0)

     #------Order Sizing------
     order_qty: int = Field(default=1, gt=0)

     # -------Trading Mode (Priority 4: Configuration Profiles)------
     trading_mode: str = Field(default="paper", pattern="^(paper|live)$", description="Set to 'live' only with --live CLI flag")
     
     # -------Logging------
     log_level: str = Field(default="INFO")
     log_file: str = Field(default="logs/{YYYY-MM-DD}/trading_bot.log", description="Date-based log file - automatically created per day")

settings = settings()



# Telegram DeFiLlama Searcher

This tool automatically searches for Telegram groups and channels related to DeFi protocols listed on DeFiLlama. It filters for relevant crypto communities, calculates a "scam score" to identify potential risks, and exports the results to CSV. It can also send alerts to a specified Telegram chat when new groups are found.

## Features

-   **DeFiLlama Integration**: Fetches the latest protocol names from DeFiLlama to use as search terms.
-   **Smart Filtering**: Uses regex patterns to identify relevant crypto groups and exclude spam, sports betting, and personal accounts.
-   **Scam Detection**: Calculates a scam score based on keywords in the group description and recent messages.
-   **CSV Export**: Saves discovered groups to a CSV file for easy analysis.
-   **Telegram Alerts**: Optionally sends alerts to a configured Telegram chat/channel.
-   **Resumable Search**: Saves progress so you can restart the search if it's interrupted.
-   **Rate Limit Handling**: Respects Telegram's rate limits and automatically backs off when needed.

## Installation

1.  **Clone the repository:**
    ```bash
    git clone https://github.com/michael-bey/telegram-searcher.git
    cd telegram-searcher
    ```

2.  **Install dependencies:**
    ```bash
    pip install -r requirements.txt
    ```
    *Note: It's recommended to use a virtual environment (e.g., `venv` or `pipenv`).*

## Configuration

1.  **Create a `.env` file** in the project root. You can use the example below as a template:

    ```env
    TELEGRAM_API_ID=your_api_id
    TELEGRAM_API_HASH=your_api_hash
    TELEGRAM_PHONE=+1234567890
    TELEGRAM_SESSION=./data/session
    ALERT_CHAT=https://t.me/+your_invite_link_or_id
    SEARCH_INTERVAL_MIN=60
    JITTER_SEC=120
    REQUEST_DELAY_MS=500
    LOG_LEVEL=INFO
    ```

2.  **Get your Telegram API credentials:**
    -   Go to [https://my.telegram.org/apps](https://my.telegram.org/apps).
    -   Log in with your phone number.
    -   Create a new application to get your `API_ID` and `API_HASH`.

3.  **Configure settings:**
    -   `TELEGRAM_API_ID`: Your Telegram API ID (integer).
    -   `TELEGRAM_API_HASH`: Your Telegram API Hash (string).
    -   `TELEGRAM_PHONE`: Your phone number in international format (e.g., `+1234567890`).
    -   `TELEGRAM_SESSION`: Path to store the Telegram session file (default: `./data/session`).
    -   `ALERT_CHAT`: (Optional) The chat ID, username, or invite link where alerts should be sent.
    -   `SEARCH_INTERVAL_MIN`: Interval in minutes between search runs (default: 60).
    -   `JITTER_SEC`: Random delay in seconds added to the interval to avoid patterns (default: 120).
    -   `REQUEST_DELAY_MS`: Delay in milliseconds between search requests to avoid rate limits (default: 500).
    -   `LOG_LEVEL`: Logging level (DEBUG, INFO, WARNING, ERROR).

## Usage

Run the application:

```bash
python -m src.main
```

On the first run, you will be prompted to enter the Telegram authentication code sent to your phone/app.

## Output

-   **Logs**: stored in `logs/app.log`.
-   **Data**:
    -   `data/seen_groups.json`: Tracks groups that have already been discovered to avoid duplicates.
    -   `data/search_resume_state.json`: Stores the current search progress.
    -   `data/exports/`: CSV files containing the discovered groups.

## Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

## License

[MIT License](LICENSE)

import re
from typing import List, Optional

from telethon import TelegramClient, functions


def _trim(text: str, max_len: int) -> str:
    if len(text) <= max_len:
        return text
    return text[: max_len - 1] + "…"


def _format_alert(
    title: str,
    link: Optional[str],
    chat_type: str,
    member_count: Optional[int],
    description: Optional[str],
    recent_messages: List[str],
    admins: List[str],
) -> str:
    lines = []
    lines.append(f"New {chat_type}: {title}")
    if link:
        lines.append(f"Link: {link}")
    if member_count is not None:
        lines.append(f"Members: {member_count:,}")
    
    if admins:
        admin_str = ", ".join(admins[:5])  # Limit to 5 admins
        lines.append(f"Admins: {admin_str}")
    
    if description:
        lines.append("")
        lines.append(_trim(description, 200))  # Shorter description
    
    if recent_messages:
        lines.append("")
        lines.append("Recent messages with links:")
        for i, msg in enumerate(recent_messages, start=1):
            # Truncate messages more aggressively to keep alert concise
            truncated = _trim(msg, 200)
            lines.append(f"{i}. {truncated}")
            if i >= 5:  # Limit to 5 messages max
                break

    # Avoid Telegram 4096 char limit
    body = "\n".join(lines)
    return _trim(body, 4096)


async def send_alert(
    client: TelegramClient,
    alert_entity,  # Pre-resolved entity, not a string
    *,
    title: str,
    link: Optional[str],
    chat_type: str,
    member_count: Optional[int],
    description: Optional[str],
    recent_messages: List[str],
    admins: List[str],
) -> None:
    """Send an alert with rate limit handling."""
    import asyncio
    import logging
    import re
    from telethon.errors import FloodWaitError
    
    logger = logging.getLogger(__name__)
    
    if not alert_entity:
        return
    
    message = _format_alert(
        title=title,
        link=link,
        chat_type=chat_type,
        member_count=member_count,
        description=description,
        recent_messages=recent_messages,
        admins=admins,
    )
    
    max_retries = 3
    for attempt in range(max_retries):
        try:
            # Send directly to the pre-resolved entity (no need to resolve again)
            await client.send_message(alert_entity, message, link_preview=False)
            # Small delay between alerts to avoid rate limits
            await asyncio.sleep(2)
            return  # Success
        except FloodWaitError as e:
            wait_time = e.seconds
            logger.warning(
                f"Rate limit hit while sending alert for '{title}': "
                f"need to wait {wait_time}s (attempt {attempt + 1}/{max_retries})"
            )
            if attempt < max_retries - 1:
                await asyncio.sleep(wait_time)
                continue
            else:
                raise RuntimeError(f"Rate limit exceeded for alert '{title}': need to wait {wait_time}s")
        except Exception as e:
            error_str = str(e).lower()
            # Check if it's a rate limit error in the message
            if "wait of" in error_str and "seconds" in error_str:
                # Extract wait time from error message
                match = re.search(r"wait of (\d+)", error_str)
                if match:
                    wait_time = int(match.group(1))
                    logger.warning(
                        f"Rate limit detected for '{title}': need to wait {wait_time}s "
                        f"(attempt {attempt + 1}/{max_retries})"
                    )
                    if attempt < max_retries - 1:
                        await asyncio.sleep(wait_time)
                        continue
                    else:
                        raise RuntimeError(f"Rate limit exceeded for alert '{title}': need to wait {wait_time}s")
            # Other errors - raise immediately
            raise RuntimeError(f"Failed to send alert for '{title}': {e}")



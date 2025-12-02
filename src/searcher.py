import asyncio
import csv
import json
import logging
import os
import random
import re
from dataclasses import dataclass
from typing import Iterable, List, Optional, Tuple

from telethon import functions, types
from telethon.client.telegramclient import TelegramClient
from telethon.errors import FloodWaitError

from .seen_store import SeenStore
from .alerter import send_alert
from .constants import (
    CRYPTO_KEYWORDS,
    GROUP_TYPE_KEYWORDS,
    SPORTS_KEYWORDS,
    STRONG_CRYPTO_INDICATORS,
    SCAM_KEYWORDS,
    URL_PATTERNS,
)

logger = logging.getLogger(__name__)

# Resume state file path
RESUME_STATE_FILE = "./data/search_resume_state.json"


def _load_resume_state() -> Optional[int]:
    """Load the last processed term index from resume state file."""
    try:
        if os.path.exists(RESUME_STATE_FILE):
            with open(RESUME_STATE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data.get("last_term_index")
    except Exception as e:
        logger.debug(f"Could not load resume state: {e}")
    return None


def _save_resume_state(term_index: int, term: str) -> None:
    """Save the current term index to resume state file."""
    try:
        os.makedirs(os.path.dirname(RESUME_STATE_FILE), exist_ok=True)
        with open(RESUME_STATE_FILE, "w", encoding="utf-8") as f:
            json.dump({"last_term_index": term_index, "last_term": term}, f)
    except Exception as e:
        logger.warning(f"Could not save resume state: {e}")


def _clear_resume_state() -> None:
    """Clear the resume state file (call when search completes successfully)."""
    try:
        if os.path.exists(RESUME_STATE_FILE):
            os.remove(RESUME_STATE_FILE)
            logger.debug("Cleared resume state file")
    except Exception as e:
        logger.debug(f"Could not clear resume state: {e}")


@dataclass
class DiscoveredGroup:
    """Represents a discovered Telegram group/channel."""
    title: str
    link: Optional[str]
    chat_type: str
    member_count: Optional[int]
    description: Optional[str]
    scam_score: float  # 0.0 to 1.0, where 1.0 is most likely a scam


def _is_relevant_crypto_group(
    title: str,
    description: Optional[str],
    member_count: Optional[int],
) -> bool:
    """Filter groups to keep only relevant crypto-related groups.
    
    Requirements:
    - Must be crypto-related (has crypto keywords in title/description)
    - Must contain support/official/chat/community keywords
    - Prefer >10k members (but not hard requirement if clearly crypto)
    - Exclude personal accounts (small member count + personal names)
    - Exclude sports, non-crypto topics
    """
    title_lower = title.lower()
    desc_lower = (description or "").lower()
    combined = f"{title_lower} {desc_lower}"
    
    has_crypto = any(re.search(kw, combined, re.IGNORECASE) for kw in CRYPTO_KEYWORDS)
    if not has_crypto:
        return False
    
    has_group_type = any(re.search(kw, title_lower, re.IGNORECASE) for kw in GROUP_TYPE_KEYWORDS)
    if not has_group_type:
        return False
    
    has_sports = any(re.search(kw, combined, re.IGNORECASE) for kw in SPORTS_KEYWORDS)
    if has_sports:
        # If it has sports keywords but lacks strong crypto indicators, exclude
        # Allow crypto betting groups (have crypto + sports but strong crypto keywords)
        has_strong_crypto = any(re.search(kw, combined, re.IGNORECASE) for kw in STRONG_CRYPTO_INDICATORS)
        if not has_strong_crypto:
            # Sports but not clearly crypto-related - exclude
            return False
    
    # Exclude personal accounts: very small member count (< 100) and looks like personal name
    if member_count is not None and member_count < 100:
        # Check if title looks like a personal name (short, simple)
        title_words = title.split()
        # Very short titles without crypto context are likely personal
        if len(title_words) <= 2 and len(title) < 20:
            # If it's already passed crypto check, it might be OK, but very small groups are suspicious
            # Let the member count minimum (50) handle this instead
            pass
    
    # Prefer larger groups (>10k is ideal), but allow smaller if clearly crypto + support
    # Hard minimum: at least 50 members for crypto groups
    if member_count is not None and member_count < 50:
        return False
    
    # Exclude if title looks like a username handle (starts with @, very short)
    if title.startswith('@') and len(title) < 15:
        if member_count is not None and member_count < 500:
            return False
    
    return True


def _calculate_scam_score(description: Optional[str], messages: List[str]) -> float:
    """Calculate likelihood that a group is a scam (0.0 to 1.0).
    
    Higher score = more likely to be a scam.
    Checks for common scam keywords in description and messages.
    """
    text_to_check = []
    if description:
        text_to_check.append(description.lower())
    for msg in messages:
        text_to_check.append(msg.lower())
    
    combined_text = ' '.join(text_to_check)
    
    if not combined_text:
        return 0.0
    
    # Count matches
    matches = 0
    for pattern in SCAM_KEYWORDS:
        if re.search(pattern, combined_text, re.IGNORECASE):
            matches += 1
    
    # Calculate score: more matches = higher score, but cap at 1.0
    # Each keyword match adds ~0.15 to the score
    score = min(1.0, matches * 0.15)
    
    # Boost score if multiple keywords appear
    if matches >= 3:
        score = min(1.0, score + 0.2)
    if matches >= 5:
        score = min(1.0, score + 0.2)
    
    return round(score, 2)


def _chat_key(chat: types.TypeChat) -> str:
    if isinstance(chat, types.Channel):
        # Prefer username if present, else id:access_hash
        if chat.username:
            return f"channel:username:{chat.username.lower()}"
        return f"channel:id:{chat.id}:{chat.access_hash}"
    if isinstance(chat, types.Chat):
        return f"chat:id:{chat.id}"
    return f"unknown:{getattr(chat, 'id', 'na')}"


def _chat_type(chat: types.TypeChat) -> Optional[str]:
    if isinstance(chat, types.Channel):
        if chat.broadcast:
            return "channel"
        if chat.megagroup:
            return "group"
        return "channel"
    if isinstance(chat, types.Chat):
        return "group"
    return None


async def _fetch_admins(
    client: TelegramClient, chat: types.TypeChat, max_admins: int = 5
) -> List[str]:
    """Fetch admin usernames or names for a chat."""
    admins = []
    try:
        if isinstance(chat, types.Channel):
            # Fetch admin participants
            result = await client(functions.channels.GetParticipantsRequest(
                channel=chat,
                filter=types.ChannelParticipantsAdmins(),
                offset=0,
                limit=max_admins,
                hash=0
            ))
            for participant in getattr(result, "participants", []):
                if hasattr(participant, "user_id"):
                    try:
                        user = await client.get_entity(participant.user_id)
                        username = getattr(user, "username", None)
                        first_name = getattr(user, "first_name", None)
                        if username:
                            admins.append(f"@{username}")
                        elif first_name:
                            admins.append(first_name)
                    except Exception:
                        pass
    except Exception as e:
        logger.debug("Failed to fetch admins for %s: %s", chat, e)
    return admins[:max_admins]


async def _fetch_full_info(
    client: TelegramClient, chat: types.TypeChat
) -> Tuple[Optional[str], Optional[int], Optional[str]]:
    try:
        if isinstance(chat, types.Channel):
            full = await client(functions.channels.GetFullChannelRequest(channel=chat))
            about = getattr(full.full_chat, "about", None)
            participants = getattr(full.full_chat, "participants_count", None)
            return about, participants, chat.username
        if isinstance(chat, types.Chat):
            full = await client(functions.messages.GetFullChatRequest(chat_id=chat.id))
            about = getattr(full.full_chat, "about", None)
            # messages.GetFullChat doesn't always provide participants_count
            participants = getattr(full.full_chat, "participants_count", None)
            return about, participants, None
    except Exception as e:
        logger.debug("Failed to fetch full info for %s: %s", chat, e)
    return None, None, None


def _contains_link(text: str) -> bool:
    """Check if a message contains a URL/link."""
    for pattern in URL_PATTERNS:
        if re.search(pattern, text, re.IGNORECASE):
            return True
    # Also check for entities with URLs (Telegram message entities)
    return False


async def _fetch_recent_texts(
    client: TelegramClient, chat: types.TypeChat, limit: int = 10
) -> List[str]:
    texts: List[str] = []
    try:
        async for msg in client.iter_messages(chat, limit=100):  # Fetch more to find messages with links
            message_text = getattr(msg, "message", None)
            if message_text:
                # Check if message contains links in text
                has_link = _contains_link(message_text)
                
                # Also check message entities for URLs (Telegram message entities)
                if not has_link and hasattr(msg, "entities"):
                    for entity in getattr(msg, "entities", []):
                        # Check for URL entities or messageEntityUrl type
                        if hasattr(entity, "url") or isinstance(entity, types.MessageEntityUrl):
                            has_link = True
                            break
                
                if has_link:
                    texts.append(message_text)
                    if len(texts) >= limit:
                        break
    except Exception as e:
        logger.debug("Failed to fetch messages for %s: %s", chat, e)
    return texts


async def search_terms_once(
    client: TelegramClient,
    terms: Iterable[str],
    seen_store: SeenStore,
    alert_entity,  # Pre-resolved entity, not a string
    *,
    per_query_delay_ms: int = 500,
) -> List[DiscoveredGroup]:
    seen_in_run = set()
    discovered_groups: List[DiscoveredGroup] = []
    
    # Convert to list for indexing and resume functionality
    terms_list = list(terms)
    total_terms = len(terms_list)
    
    # Check for resume state
    resume_index = _load_resume_state()
    start_index = 0
    if resume_index is not None:
        start_index = resume_index + 1  # Start from the next term after the last processed one
        if start_index < total_terms:
            logger.info(
                f"Resuming search from term {start_index + 1}/{total_terms} "
                f"('{terms_list[start_index]}'). Previous run was interrupted."
            )
        else:
            logger.info("Resume state found but all terms were already processed. Starting fresh.")
            start_index = 0
            _clear_resume_state()
    
    # Telegram rate limits: ~20 requests per minute for SearchRequest
    # Use longer delays between searches to respect limits
    # Convert ms to seconds, ensure at least 5 seconds between searches to avoid rate limits
    delay_seconds = max(5.0, per_query_delay_ms / 1000.0)
    
    for term_index, term in enumerate(terms_list[start_index:], start=start_index):
        # Add jitter to avoid fixed timing patterns
        jitter = random.uniform(0.5, 1.5)
        await asyncio.sleep(delay_seconds + jitter)
        
        # Check if client is connected before making request
        if not client.is_connected():
            try:
                await client.connect()
            except Exception as e:
                logger.warning(f"Failed to reconnect for term '{term}': {e}")
                continue
        
        # Retry logic for database lock and connection issues
        max_retries = 3
        result = None
        
        for attempt in range(max_retries):
            try:
                result = await client(functions.contacts.SearchRequest(q=term, limit=50))
                break  # Success, exit retry loop
            except Exception as e:
                error_str = str(e).lower()
                
                # FIRST check for rate limits (before other checks) - this is the most critical
                # Handle rate limits (FloodWaitError)
                if isinstance(e, FloodWaitError):
                    wait_time = e.seconds
                    logger.warning(
                        f"Rate limit hit for term '{term}': need to wait {wait_time}s "
                        f"({wait_time/3600:.1f} hours) (attempt {attempt + 1}/{max_retries})"
                    )
                    
                    # If wait time is extremely long (> 1 hour), abort the entire search run
                    if wait_time > 3600:
                        logger.error(
                            f"Rate limit wait time too long ({wait_time}s = {wait_time/3600:.1f} hours). "
                            f"Aborting search run. Saving progress to resume later at term {term_index + 1}/{total_terms} ('{term}')."
                        )
                        _save_resume_state(term_index, term)
                        return discovered_groups  # Return what we've found so far
                    
                    # Wait and retry
                    if attempt < max_retries - 1:
                        logger.info(f"Waiting {wait_time}s before retrying...")
                        await asyncio.sleep(wait_time)
                        continue
                    else:
                        logger.error(
                            f"Rate limit exceeded for term '{term}' after {max_retries} attempts. "
                            f"Need to wait {wait_time}s ({wait_time/3600:.1f} hours) before continuing."
                        )
                        # Don't continue with more searches if we hit a long wait time
                        if wait_time > 600:  # > 10 minutes
                            logger.error(
                                f"Aborting search run due to excessive wait time. "
                                f"Saving progress to resume later at term {term_index + 1}/{total_terms} ('{term}')."
                            )
                            _save_resume_state(term_index, term)
                            return discovered_groups
                        break
                
                # Handle rate limits in error messages (fallback - check BEFORE other error types)
                elif "wait of" in error_str and "seconds" in error_str:
                    # Extract wait time from error message: "A wait of 73060 seconds is required"
                    match = re.search(r"wait of (\d+)", error_str)
                    if match:
                        wait_time = int(match.group(1))
                        logger.warning(
                            f"Rate limit detected for term '{term}': need to wait {wait_time}s "
                            f"({wait_time/3600:.1f} hours) (attempt {attempt + 1}/{max_retries})"
                        )
                        
                        # If wait time is extremely long (> 1 hour), abort the entire search run
                        if wait_time > 3600:
                            logger.error(
                                f"Rate limit wait time too long ({wait_time}s = {wait_time/3600:.1f} hours). "
                                f"Aborting search run. Saving progress to resume later at term {term_index + 1}/{total_terms} ('{term}')."
                            )
                            _save_resume_state(term_index, term)
                            return discovered_groups  # Return what we've found so far
                        
                        # Wait and retry
                        if attempt < max_retries - 1:
                            logger.info(f"Waiting {wait_time}s before retrying...")
                            await asyncio.sleep(wait_time)
                            continue
                        else:
                            logger.error(
                                f"Rate limit exceeded for term '{term}' after {max_retries} attempts. "
                                f"Need to wait {wait_time}s ({wait_time/3600:.1f} hours) before continuing."
                            )
                            # Don't continue with more searches if we hit a long wait time
                            if wait_time > 600:  # > 10 minutes
                                logger.error(
                                    f"Aborting search run due to excessive wait time. "
                                    f"Saving progress to resume later at term {term_index + 1}/{total_terms} ('{term}')."
                                )
                                _save_resume_state(term_index, term)
                                return discovered_groups
                            break
                
                # Check if it's a database lock
                elif "database is locked" in error_str:
                    if attempt < max_retries - 1:
                        # Exponential backoff: 5s, 10s, 20s
                        wait_time = 5 * (2 ** attempt)
                        logger.warning(
                            f"Database locked for term '{term}', attempt {attempt + 1}/{max_retries}, "
                            f"waiting {wait_time}s..."
                        )
                        await asyncio.sleep(wait_time)
                        continue
                    else:
                        logger.error(f"Database locked for term '{term}' after {max_retries} attempts, skipping")
                        # Add extra delay before next term to let database unlock
                        await asyncio.sleep(10)
                        break
                
                # Check if disconnected
                elif "disconnected" in error_str or "cannot send requests while disconnected" in error_str:
                    if attempt < max_retries - 1:
                        wait_time = 5 * (2 ** attempt)
                        logger.warning(
                            f"Client disconnected for term '{term}', attempt {attempt + 1}/{max_retries}, "
                            f"waiting {wait_time}s and reconnecting..."
                        )
                        await asyncio.sleep(wait_time)
                        # Try to reconnect
                        try:
                            if not client.is_connected():
                                await client.connect()
                        except Exception as conn_err:
                            logger.debug(f"Reconnect attempt failed: {conn_err}")
                        continue
                    else:
                        logger.error(f"Client disconnected for term '{term}' after {max_retries} attempts, skipping")
                        break
                
                # Other errors - log and break
                logger.warning(f"Search failed for term '{term}': {e}")
                break
        
        if result is None:
            continue  # Skip to next term if all retries failed

        chats = list(result.chats or [])
        logger.info("Term '%s' returned %d chats", term, len(chats))

        for chat in chats:
            if not isinstance(chat, (types.Channel, types.Chat)):
                continue
            ctype = _chat_type(chat)
            if ctype not in {"group", "channel"}:
                continue

            key = _chat_key(chat)
            if key in seen_in_run:
                continue
            seen_in_run.add(key)

            if seen_store.has(key):
                continue

            about, members, username = await _fetch_full_info(client, chat)
            link = f"https://t.me/{username}" if username else None
            
            title = getattr(chat, "title", None) or getattr(chat, "username", None) or str(chat.id)
            
            # Filter: only keep relevant crypto-related groups
            if not _is_relevant_crypto_group(title, about, members):
                logger.debug(
                    f"Skipping non-relevant group: {title} "
                    f"(members: {members}, has_crypto: True, but missing support/official/chat keywords or too small)"
                )
                continue
            
            recent_texts = await _fetch_recent_texts(client, chat, limit=5)  # Reduced to 5 messages
            admins = await _fetch_admins(client, chat, max_admins=5)
            
            # Calculate scam score
            scam_score = _calculate_scam_score(about, recent_texts)

            # Persist discovery
            seen_store.set(
                key,
                {
                    "title": title,
                    "type": ctype,
                    "link": link,
                    "members": members,
                    "about": about,
                    "admins": admins,
                    "scam_score": scam_score,
                },
            )
            
            # Track discovered group for CSV export
            discovered_groups.append(DiscoveredGroup(
                title=title,
                link=link,
                chat_type=ctype,
                member_count=members,
                description=about,
                scam_score=scam_score,
            ))

            # Send alert (with error handling to continue search even if alert fails)
            if alert_entity:
                try:
                    await send_alert(
                        client,
                        alert_entity,
                        title=title,
                        link=link,
                        chat_type=ctype,
                        member_count=members,
                        description=about,
                        recent_messages=recent_texts,
                        admins=admins,
                    )
                    logger.info(f"Alert sent successfully for {title}")
                except Exception as e:
                    logger.error(f"Failed to send alert for {title}: {e}")
                    # Continue searching even if alert fails
        
        # Update resume state after successfully processing each term
        _save_resume_state(term_index, term)
    
    # Clear resume state when search completes successfully
    _clear_resume_state()
    logger.info(f"Search completed successfully. Processed all {total_terms} terms.")
    
    return discovered_groups

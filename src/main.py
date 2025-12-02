import asyncio
import logging
import os
import sys
from typing import List

import httpx
from telethon.errors.rpcerrorlist import AuthKeyDuplicatedError

from .config import load_settings
from .csv_export import export_to_csv
from .defillama import fetch_defillama_terms
from .lockfile import acquire_lock, release_lock
from .seen_store import SeenStore
from .telegram_client import create_client
from .searcher import search_terms_once
from .scheduler import run_hourly
from .utils import cleanup_session_journal, check_session_locks


def _configure_logging(level: str) -> None:
    os.makedirs("./logs", exist_ok=True)
    log_path = os.path.join("./logs", "app.log")
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler(log_path, encoding="utf-8"),
        ],
    )


async def build_terms() -> List[str]:
    async with httpx.AsyncClient() as client:
        return await fetch_defillama_terms(client)


async def run_once() -> None:
    settings = load_settings()
    _configure_logging(settings.log_level)
    logger = logging.getLogger(__name__)
    
    # Check for lock file to prevent multiple instances
    if not acquire_lock():
        logger.error("Another instance is already running. Exiting.")
        sys.exit(1)
    
    try:
        logger.info("Fetching DeFiLlama protocols...")
        terms = await build_terms()
        logger.info(f"Found {len(terms)} search terms from DeFiLlama")
        
        seen_store = SeenStore("./data/seen_groups.json")
        logger.info("Initialized seen groups store")

        # Clean up SQLite journal files that might cause locks
        cleanup_session_journal(settings.telegram_session)
        
        # Check for other processes holding the session file
        check_session_locks(settings.telegram_session)

        client = create_client(settings)
        # Start the client before entering the context manager
        logger.info(f"Starting Telegram client. Phone set: {bool(settings.telegram_phone)}")
        
        # Retry logic for database locks and auth key errors during startup
        max_startup_retries = 5
        startup_retry_delay = 10
        
        for attempt in range(max_startup_retries):
            try:
                if settings.telegram_phone:
                    logger.info("Connecting to Telegram (may prompt for confirmation code if first time)...")
                    await client.start(phone=settings.telegram_phone)
                else:
                    # Don't pass phone=None, let Telethon handle it (will use session if available)
                    logger.info("Connecting to Telegram (may prompt for confirmation code if first time)...")
                    await client.start()
                logger.info("Telegram client connected successfully")
                break  # Success
            except Exception as e:
                error_str = str(e).lower()
                
                # Handle AuthKeyDuplicatedError - session was used from multiple IPs
                if isinstance(e, AuthKeyDuplicatedError) or ("authorization key" in error_str and "two different ip" in error_str):
                    session_file = f"{settings.telegram_session}.session"
                    session_journal_file = f"{settings.telegram_session}.session-journal"
                    
                    logger.error(
                        f"Session key was invalidated (used from multiple IPs). "
                        f"Deleting corrupted session file to allow re-authentication..."
                    )
                    
                    # Delete the corrupted session file
                    for file_path in [session_file, session_journal_file]:
                        if os.path.exists(file_path):
                            try:
                                os.remove(file_path)
                                logger.info(f"Deleted corrupted session file: {file_path}")
                            except Exception as del_err:
                                logger.warning(f"Could not delete session file {file_path}: {del_err}")
                    
                    # Close the client if it exists
                    try:
                        await client.disconnect()
                    except Exception:
                        pass
                    
                    # Create a new client instance for next attempt
                    client = create_client(settings)
                    
                    logger.warning(
                        f"Session deleted. On next attempt, you will need to re-authenticate with Telegram. "
                        f"Attempt {attempt + 1}/{max_startup_retries}"
                    )
                    
                    if attempt < max_startup_retries - 1:
                        await asyncio.sleep(startup_retry_delay)
                        continue
                    else:
                        logger.error(
                            f"Failed to reconnect after deleting session. "
                            f"Please ensure TELEGRAM_PHONE is set and restart the application."
                        )
                        raise
                
                # Handle database locks
                elif "database is locked" in error_str:
                    if attempt < max_startup_retries - 1:
                        wait_time = startup_retry_delay * (attempt + 1)
                        logger.warning(
                            f"Database locked during startup, attempt {attempt + 1}/{max_startup_retries}, "
                            f"waiting {wait_time}s..."
                        )
                        await asyncio.sleep(wait_time)
                        continue
                    else:
                        logger.error(
                            f"Database locked after {max_startup_retries} startup attempts. "
                            f"This usually means another instance is running or the session file is locked. "
                            f"Try: 1) Close other instances, 2) Delete session file if stuck, 3) Wait a few minutes"
                        )
                        raise
                else:
                    # Other errors - raise immediately
                    raise
        
        # Validate alert chat exists if configured
        if settings.alert_chat:
            try:
                # Try multiple methods to resolve the chat
                entity = None
                
                # Check if it's an invite link
                is_invite_link = False
                invite_hash = None
                if settings.alert_chat.startswith("https://t.me/+") or settings.alert_chat.startswith("t.me/+"):
                    is_invite_link = True
                    # Extract hash from invite link (format: t.me/+HASH or https://t.me/+HASH)
                    parts = settings.alert_chat.split("/+")
                    if len(parts) > 1:
                        invite_hash = parts[1].split("/")[0].split("?")[0]
                
                try:
                    # First try direct entity lookup (works for usernames, IDs, and invite links)
                    entity = await client.get_entity(settings.alert_chat)
                except ValueError:
                    # If that fails and it's an invite link, try to check and join it
                    if is_invite_link and invite_hash:
                        try:
                            from telethon import functions
                            # Check the invite
                            invite = await client(functions.messages.CheckChatInviteRequest(hash=invite_hash))
                            if hasattr(invite, 'chat'):
                                entity = invite.chat
                            # If we get here, try to import/join it
                            join_result = await client(functions.messages.ImportChatInviteRequest(hash=invite_hash))
                            # After joining, we can get the entity
                            if hasattr(join_result, 'updates'):
                                for update in join_result.updates:
                                    if hasattr(update, 'message') and hasattr(update.message, 'peer_id'):
                                        entity = await client.get_entity(update.message.peer_id)
                                        break
                        except Exception as e:
                            logger.debug(f"Could not join via invite link: {e}")
                    
                    # If still not found, try parsing as integer (for private groups)
                    if not entity:
                        try:
                            chat_id = int(settings.alert_chat)
                            # Try to find in dialogs
                            async for dialog in client.iter_dialogs():
                                if hasattr(dialog.entity, 'id') and dialog.entity.id == chat_id:
                                    entity = dialog.entity
                                    break
                        except (ValueError, TypeError):
                            pass
                
                if entity:
                    logger.info(f"Alert chat '{settings.alert_chat}' validated successfully")
                else:
                    logger.warning(
                        f"Cannot find alert chat '{settings.alert_chat}'. "
                        f"Try: 1) Make sure you're a member, 2) Open the group in Telegram first, "
                        f"3) Use username like @groupname instead of ID if available. "
                        f"Alerts may fail but search will continue."
                    )
                    entity = None  # Set to None if not found
            except Exception as e:
                logger.warning(
                    f"Error validating alert chat '{settings.alert_chat}': {e}. "
                    f"Alerts may fail but search will continue."
                )
                entity = None
        
        async with client:
            # Pass the resolved entity (or None) to avoid resolving repeatedly
            discovered_groups = await search_terms_once(
                client,
                terms,
                seen_store,
                entity,  # Pass resolved entity, not the string
                per_query_delay_ms=settings.request_delay_ms,
            )
            
            # Export discovered groups to CSV
            if discovered_groups:
                csv_path = export_to_csv(discovered_groups)
                logger.info(f"Exported {len(discovered_groups)} discovered groups to {csv_path}")
                logger.info(f"Scam scores: {sum(1 for g in discovered_groups if g.scam_score >= 0.5)} groups with score >= 0.5")
            else:
                logger.info("No new groups discovered in this run")
    finally:
        # Release lock file (always release, even if there's an error)
        release_lock()


async def main() -> None:
    settings = load_settings()
    _configure_logging(settings.log_level)
    logger = logging.getLogger(__name__)
    
    logger.info("Starting Telegram DeFiLlama Searcher")
    logger.info(f"Search interval: {settings.search_interval_min} minutes with {settings.jitter_sec}s jitter")

    async def scheduled_task() -> None:
        await run_once()

    await run_hourly(
        scheduled_task,
        interval_minutes=settings.search_interval_min,
        jitter_seconds=settings.jitter_sec,
    )


if __name__ == "__main__":
    asyncio.run(main())



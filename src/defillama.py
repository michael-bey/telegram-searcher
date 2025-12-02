import asyncio
import re
from typing import List, Set

import httpx


DEFILLAMA_PROTOCOLS_URL = "https://api.llama.fi/protocols"


def _normalize_term(raw: str) -> str:
    term = raw.strip()
    term = re.sub(r"\s+", " ", term)
    return term


def _extract_search_terms(name: str) -> List[str]:
    """Extract shorter, searchable terms from a full project name.
    
    Examples:
    - "GemSwap by Golden Swan Solutions" -> ["gemswap"]
    - "Alpaca Perpetual Futures Exchange" -> ["alpaca"]
    - "Uniswap V3" -> ["uniswap"]
    - "Compound Finance" -> ["compound"]
    """
    normalized = _normalize_term(name)
    
    # Split by common separators and words that indicate company/descriptors
    # Take the first meaningful word/phrase
    parts = re.split(r'\s+(?:by|from|on|via|for|at|in|the|a|an)\s+', normalized, flags=re.IGNORECASE)
    first_part = parts[0].strip() if parts else normalized
    
    # Remove common suffixes/descriptors in parentheses
    first_part = re.sub(r'\s*\([^)]*\)', '', first_part)
    
    # Take first word or first few words (up to 2 words) if it's a compound
    words = first_part.split()
    if len(words) == 1:
        term = words[0].lower()
    elif len(words) >= 2:
        # If first word is very short, combine with second
        if len(words[0]) <= 3:
            term = (words[0] + words[1]).lower()
        else:
            term = words[0].lower()
    else:
        term = first_part.lower()
    
    # Clean up: remove special chars, keep alphanumeric and hyphens
    term = re.sub(r'[^a-z0-9\-]', '', term)
    
    # Filter out if too short or too long
    if len(term) < 3 or len(term) > 30:
        return []
    
    return [term] if term else []


def _is_valid_symbol(symbol: str) -> bool:
    if not symbol:
        return False
    # Require at least 3 characters for meaningful searches
    if len(symbol) < 3 or len(symbol) > 10:
        return False
    # All letters or alphanum; skip symbols with many punctuation
    if not re.fullmatch(r"[A-Za-z0-9\-\.]+", symbol):
        return False
    # Skip single/double letter codes that are too generic
    if len(symbol) == 2 and symbol.isalpha():
        return False
    # Skip numeric-only or mostly numeric (like '01', '0x')
    if re.match(r"^[0-9]+$", symbol):
        return False
    if symbol.startswith("0x") and len(symbol) <= 4:
        return False
    return True


async def fetch_defillama_terms(client: httpx.AsyncClient) -> List[str]:
    """Fetch DeFiLlama protocols with retry logic for network timeouts."""
    import logging
    logger = logging.getLogger(__name__)
    
    max_retries = 3
    base_timeout = 30
    data = None
    
    for attempt in range(max_retries):
        try:
            # Increase timeout with each retry: 30s, 60s, 90s
            timeout = base_timeout * (attempt + 1)
            resp = await client.get(DEFILLAMA_PROTOCOLS_URL, timeout=timeout)
            resp.raise_for_status()
            data = resp.json()
            break  # Success
        except (httpx.ReadTimeout, httpx.ConnectTimeout, httpx.NetworkError) as e:
            if attempt < max_retries - 1:
                wait_time = 5 * (attempt + 1)
                logger.warning(
                    f"DeFiLlama API timeout (attempt {attempt + 1}/{max_retries}), "
                    f"retrying in {wait_time}s with timeout={base_timeout * (attempt + 2)}s..."
                )
                await asyncio.sleep(wait_time)
                continue
            else:
                # Last attempt failed - raise the error
                logger.error(f"DeFiLlama API failed after {max_retries} attempts: {e}")
                raise
        except httpx.HTTPError as e:
            # Other HTTP errors - raise immediately
            logger.error(f"DeFiLlama API HTTP error: {e}")
            raise
    
    if data is None:
        raise RuntimeError("Failed to fetch DeFiLlama protocols data after all retries")

    terms: Set[str] = set()
    for item in data:
        name = item.get("name")
        # Extract shorter search terms from project names
        if name and isinstance(name, str):
            extracted = _extract_search_terms(name)
            terms.update(extracted)
        # TODO: Add symbols later if needed
        # if symbol and isinstance(symbol, str) and _is_valid_symbol(symbol):
        #     terms.add(_normalize_term(symbol))

    # Blacklist for obviously generic terms
    blacklist = {
        "swap", "dex", "dao", "stake", "bridge", "token", "finance",
        "defi", "crypto", "protocol", "network", "chain", "labs",
    }
    
    # Filter out blacklisted terms, enforce minimum length, and filter out 1-2 char terms
    filtered = [
        t for t in terms 
        if len(t) >= 3 and t.lower() not in blacklist and not (len(t) <= 2 and t.isalpha())
    ]
    # Sort alphabetically for consistent ordering
    filtered.sort(key=lambda s: s.lower())
    return filtered



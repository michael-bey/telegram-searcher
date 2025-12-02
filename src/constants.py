import re

# Crypto-related keywords (must have at least one)
CRYPTO_KEYWORDS = [
    r'\bcrypto\b',
    r'\bcryptocurrency\b',
    r'\bblockchain\b',
    r'\bdefi\b',
    r'\bdex\b',
    r'\bswap\b',
    r'\btoken\b',
    r'\bcoin\b',
    r'\bwallet\b',
    r'\bnft\b',
    r'\bairdrop\b',
    r'\bstaking\b',
    r'\bmining\b',
    r'\btrading\b',
    r'\binvest\b',
    r'\bprotocol\b',
    r'\bdao\b',
    r'\bfinance\b',
    r'\bexchange\b',
    r'\bnetwork\b',
    r'\bchain\b',
    r'\bbridge\b',
    r'\blending\b',
    r'\byield\b',
    r'\bliquidity\b',
]

# Must contain support/official/chat/community keywords
GROUP_TYPE_KEYWORDS = [
    r'\bsupport\b',
    r'\bofficial\b',
    r'\bchat\b',
    r'\bcommunity\b',
    r'\bannouncement\b',
    r'\bgroup\b',
    r'\bchannel\b',
    r'\bdiscussion\b',
    r'\btalk\b',
    r'\bnews\b',
]

# Exclude sports-related
SPORTS_KEYWORDS = [
    r'\bfootball\b',
    r'\bsoccer\b',
    r'\bbasketball\b',
    r'\btennis\b',
    r'\bgolf\b',
    r'\bsports\b',
    r'\bteam\b',
    r'\bmatch\b',
    r'\bgame\b',  # Too generic, but often sports
]

# Allow crypto betting groups (have crypto + sports but strong crypto keywords)
STRONG_CRYPTO_INDICATORS = [
    r'\b(defi|crypto|token|blockchain|swap|dex|wallet|protocol)\b',
]

# Scam/Spam keywords
SCAM_KEYWORDS = [
    # Wallet/phishing related
    r'\bconnect\s+wallet\b',
    r'\bconnect\s+your\s+wallet\b',
    r'\bverify\s+wallet\b',
    r'\bclaim\s+wallet\b',
    r'\bwallet\s+connect\b',
    # Airdrop related
    r'\bairdrop\b',
    r'\bget\s+free\b',
    r'\bfree\s+tokens?\b',
    r'\bclaim\s+airdrop\b',
    r'\bairdrop\s+claim\b',
    # Migration/phishing
    r'\bmigrate\b',
    r'\bmigration\b',
    r'\bupgrade\s+now\b',
    r'\bverify\s+now\b',
    # Urgency/scam tactics
    r'\bact\s+now\b',
    r'\blimited\s+time\b',
    r'\bhurry\b',
    r'\bclaim\s+now\b',
    # Suspicious links
    r'\.app\b',
    r'\.site\b',
    r'\.live\b',
    r'bit\.ly',
    r'tinyurl',
]

# URL Patterns
URL_PATTERNS = [
    r'https?://[^\s]+',  # http:// or https:// URLs
    r't\.me/[^\s]+',     # Telegram links
    r'www\.[^\s]+',      # www. URLs
    r'[a-zA-Z0-9-]+\.[a-zA-Z]{2,}[^\s]*',  # Domain-like patterns
]

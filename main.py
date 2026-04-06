import os
import json
import random
import asyncio
import html
import httpx
from urllib.parse import quote
from dotenv import load_dotenv
from fastapi import FastAPI, Query, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, FileResponse, Response
from fastapi.staticfiles import StaticFiles
from typing import Optional

load_dotenv()

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")

WMO_CODES: dict[int, tuple[str, str]] = {
    0:  ("Clear Sky",            "☀️"),
    1:  ("Mainly Clear",         "🌤️"),
    2:  ("Partly Cloudy",        "⛅"),
    3:  ("Overcast",             "☁️"),
    45: ("Foggy",                "🌫️"),
    48: ("Depositing Rime Fog",  "🌫️"),
    51: ("Light Drizzle",        "🌦️"),
    53: ("Moderate Drizzle",     "🌦️"),
    55: ("Dense Drizzle",        "🌧️"),
    61: ("Slight Rain",          "🌧️"),
    63: ("Moderate Rain",        "🌧️"),
    65: ("Heavy Rain",           "🌧️"),
    66: ("Light Freezing Rain",  "🌨️"),
    67: ("Heavy Freezing Rain",  "🌨️"),
    71: ("Slight Snow",          "❄️"),
    73: ("Moderate Snow",        "❄️"),
    75: ("Heavy Snow",           "❄️"),
    77: ("Snow Grains",          "🌨️"),
    80: ("Slight Showers",       "🌦️"),
    81: ("Moderate Showers",     "🌧️"),
    82: ("Violent Showers",      "⛈️"),
    85: ("Slight Snow Showers",  "🌨️"),
    86: ("Heavy Snow Showers",   "🌨️"),
    95: ("Thunderstorm",         "⛈️"),
    96: ("Thunderstorm w/ Hail", "⛈️"),
    99: ("Thunderstorm w/ Hail", "⛈️"),
}

app = FastAPI(title="AI Cultural Intelligence Map", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_cache: dict[str, dict] = {}

REGION_AVATARS: dict[str, str] = {
    "Asia":     "https://api.dicebear.com/7.x/avataaars/svg?seed=Asian&backgroundColor=b6e3f4&clothingColor=262e33&topType=ShortHairShortFlat&skinColor=ae5d29",
    "Europe":   "https://api.dicebear.com/7.x/avataaars/svg?seed=European&backgroundColor=d1d4f9&clothingColor=3c4f5c&topType=ShortHairDreads01&skinColor=ffdbb4",
    "Africa":   "https://api.dicebear.com/7.x/avataaars/svg?seed=African&backgroundColor=ffd5dc&clothingColor=65c9ff&topType=Afro&skinColor=614335",
    "Americas": "https://api.dicebear.com/7.x/avataaars/svg?seed=Americas&backgroundColor=c0aede&clothingColor=929598&topType=LongHairStraight&skinColor=d08b5b",
    "Oceania":  "https://api.dicebear.com/7.x/avataaars/svg?seed=Oceania&backgroundColor=ade8f4&clothingColor=ff488e&topType=ShortHairShortCurly&skinColor=edb98a",
}

FALLBACK_CULTURE: dict[str, dict] = {
    "japan": {
        "greeting":   "こんにちは (Konnichiwa) — bow slightly when greeting",
        "food":       "Sushi, Ramen, Tempura, Miso Soup, Takoyaki",
        "donts":      "Don't tip (considered rude), don't eat/drink while walking, remove shoes before entering homes",
        "business":   "Exchange business cards with both hands; punctuality is essential; hierarchy is respected deeply",
        "traditions": "Cherry blossom viewing (Hanami), Tea Ceremony, Sumo wrestling, Obon festival",
        "taboos":     "Avoid sticking chopsticks upright in rice (funeral omen); Don't blow your nose in public",
        "local_phrases": "Arigato — thank you; Sumimasen — excuse me / sorry; Onegaishimasu — please; Eigo wa hanasemasu ka — do you speak English?",
        "tourist_mistakes": "Talking loudly on trains; wearing shoes inside traditional spaces; tipping in casual settings; ignoring queue etiquette",
    },
    "india": {
        "greeting":   "नमस्ते (Namaste) — palms together with a gentle bow",
        "food":       "Biryani, Curry, Dosa, Samosa, Butter Chicken, Naan",
        "donts":      "Don't use left hand for eating or greeting; avoid leather products in temples; remove shoes at religious sites",
        "business":   "Personal relationships are key; formal titles are used; decisions may take longer due to hierarchy",
        "traditions": "Diwali, Holi, Yoga, Classical dance forms, Ayurveda healing",
        "taboos":     "Don't point with single finger; avoid touching someone's head; beef is sacred",
        "local_phrases": "Namaste — hello; Dhanyavaad — thank you; Kripya — please; Kitna hai — how much is it?",
        "tourist_mistakes": "Drinking tap water carelessly; dressing too casually at religious sites; ignoring local traffic rhythm; assuming one culture fits all of India",
    },
    "france": {
        "greeting":   "Bonjour! — cheek kisses (la bise) common among friends; handshake in business",
        "food":       "Croissant, Baguette, Coq au Vin, Ratatouille, Crème Brûlée, Brie",
        "donts":      "Don't skip greetings in shops; don't eat on the go; separate personal/professional life",
        "business":   "Formal dress code; meetings are discussion-heavy; hierarchy respected in corporate settings",
        "traditions": "Bastille Day, Fashion Week, Wine culture, Fine dining etiquette, Film appreciation",
        "taboos":     "Don't discuss money or salary; avoid being overly casual; dinner invites mean be on time",
        "local_phrases": "Bonjour — hello; Merci — thank you; S'il vous plaît — please; Parlez-vous anglais — do you speak English?",
        "tourist_mistakes": "Skipping greetings in cafes and shops; being too loud in quiet public spaces; expecting fast meals; dressing too casually for nicer venues",
    },
    "brazil": {
        "greeting":   "Olá! / Oi! — hugs and cheek kisses very common; warm and expressive",
        "food":       "Churrasco, Feijoada, Pão de Queijo, Açaí Bowl, Brigadeiro",
        "donts":      "Don't be overly formal; avoid OK hand gesture (offensive); don't rush conversations",
        "business":   "Build personal rapport first; appointments needed; flexible with time; direct eye contact valued",
        "traditions": "Carnival, Capoeira, Samba, Festa Junina, New Year at Copacabana beach",
        "taboos":     "Avoid thumb/index 'OK' sign; personal space is closer than Western norms; don't skip small talk",
        "local_phrases": "Oi — hi; Obrigado / Obrigada — thank you; Por favor — please; Quanto custa — how much does it cost?",
        "tourist_mistakes": "Flashing valuables openly; using the OK hand sign; expecting rigid timing everywhere; skipping neighborhood safety checks",
    },
    "china": {
        "greeting":   "你好 (Nǐ hǎo) — slight nod or handshake; avoid bear hugs",
        "food":       "Peking Duck, Dim Sum, Hot Pot, Kung Pao Chicken, Mooncakes",
        "donts":      "Don't write in red ink (death omen); avoid clock gifts (bad luck); don't open gifts immediately",
        "business":   "Guanxi (relationships) is everything; business cards exchanged with both hands; save face always",
        "traditions": "Lunar New Year, Dragon Boat Festival, Mid-Autumn Festival, Tai Chi practice",
        "taboos":     "Don't stick chopsticks vertically in food; number 4 is unlucky; don't refuse food offers",
        "local_phrases": "Nǐ hǎo — hello; Xièxie — thank you; Qǐng — please; Duōshǎo qián — how much is it?",
        "tourist_mistakes": "Rejecting food too quickly; giving clocks as gifts; speaking too bluntly in formal contexts; missing mobile payment norms",
    },
    "usa": {
        "greeting":   "Hey! / Hi! — firm handshake in business; casual greetings common",
        "food":       "Burger, BBQ Ribs, Mac and Cheese, Apple Pie, Clam Chowder, Tacos",
        "donts":      "Don't be late (especially business); avoid discussing politics at dinner; no smoking indoors",
        "business":   "Punctuality essential; first names often used immediately; direct communication preferred",
        "traditions": "Thanksgiving, Independence Day, Super Bowl Sunday, Black Friday, Mardi Gras",
        "taboos":     "Avoid asking about salary; personal space valued; tipping (15–20%) is expected",
        "local_phrases": "Hi — hello; Thanks — thank you; Excuse me — polite attention getter; How's it going — casual greeting",
        "tourist_mistakes": "Forgetting restaurant tipping; underestimating travel distances; assuming public transport works the same everywhere; discussing personal pay too early",
    },
    "default": {
        "greeting":   "Hello! Warm greetings are universally appreciated",
        "food":       "Local cuisine varies — explore regional specialties and street food",
        "donts":      "Respect local customs; dress modestly at religious sites; ask before photographing people",
        "business":   "Research local business norms; punctuality and respect for hierarchy are broadly valued",
        "traditions": "Rich cultural heritage — festivals, music, art, and traditional ceremonies",
        "taboos":     "Avoid assumptions; learn a few local phrases; observe before participating in customs",
        "local_phrases": "Hello — greeting; Thank you — appreciation; Please — politeness; Excuse me — respectful attention getter",
        "tourist_mistakes": "Skipping basic etiquette research; dressing inappropriately at sacred sites; assuming everyone speaks English; not carrying some local cash",
    },
}


async def fetch_country_info(country_name: str) -> dict:
    """Fetch basic info from REST Countries API.
    Tries exact match first, falls back to partial search.
    Picks the result whose common name best matches the query.
    """
    async with httpx.AsyncClient(timeout=10) as client:
        r = await client.get(
            f"https://restcountries.com/v3.1/name/{country_name}?fullText=true"
        )
        if r.status_code == 200:
            data = r.json()[0]
        else:
            r2 = await client.get(
                f"https://restcountries.com/v3.1/name/{country_name}"
            )
            if r2.status_code != 200:
                raise HTTPException(
                    status_code=404,
                    detail=f"Country '{country_name}' not found"
                )
            results = r2.json()
            query_lower = country_name.lower()

            def score(c):
                common = c["name"]["common"].lower()
                official = c["name"].get("official", "").lower()
                if common == query_lower or official == query_lower:
                    return 0
                if common.startswith(query_lower):
                    return 1
                return 2

            data = sorted(results, key=score)[0]
    capital_list = data.get("capital", ["Unknown"])
    capital = capital_list[0] if capital_list else "Unknown"
    return {
        "name":       data["name"]["common"],
        "capital":    capital,
        "region":     data.get("region", "Unknown"),
        "subregion":  data.get("subregion", ""),
        "flag":       data.get("flags", {}).get("svg", ""),
        "population": data.get("population", 0),
        "languages":  ", ".join(list(data.get("languages", {}).values())[:3]),
        "currency":   ", ".join([v["name"] for v in data.get("currencies", {}).values()][:2]),
        "timezone":   data.get("timezones", ["UTC"])[0],
        "lat":        data.get("latlng", [0, 0])[0],
        "lon":        data.get("latlng", [0, 0])[1],
    }


async def fetch_weather(capital: str, lat: float, lon: float) -> dict:
    """Fetch live weather from Open-Meteo (no API key required)."""
    url = (
        f"https://api.open-meteo.com/v1/forecast"
        f"?latitude={lat}&longitude={lon}"
        f"&current=temperature_2m,relative_humidity_2m,apparent_temperature"
        f",weather_code,wind_speed_10m,precipitation"
        f"&daily=temperature_2m_max,temperature_2m_min"
        f"&timezone=auto&forecast_days=1"
    )
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            r = await client.get(url)
            if r.status_code != 200:
                raise ValueError(f"HTTP {r.status_code}")
            w = r.json()
        cur  = w["current"]
        day  = w["daily"]
        code = int(cur.get("weather_code", 0))
        desc, emoji = WMO_CODES.get(code, ("Unknown", "🌡️"))
        return {
            "temp":       round(cur["temperature_2m"], 1),
            "temp_min":   round(day["temperature_2m_min"][0], 1),
            "temp_max":   round(day["temperature_2m_max"][0], 1),
            "humidity":   cur["relative_humidity_2m"],
            "feels_like": round(cur["apparent_temperature"], 1),
            "condition":  desc,
            "emoji":      emoji,
            "wind":       round(cur["wind_speed_10m"], 1),
            "source":     "live",
        }
    except Exception:
        return {
            "temp":       round(random.uniform(10, 35), 1),
            "temp_min":   round(random.uniform(5, 18), 1),
            "temp_max":   round(random.uniform(25, 42), 1),
            "humidity":   random.randint(35, 85),
            "feels_like": round(random.uniform(8, 38), 1),
            "condition":  "Partly Cloudy",
            "emoji":      "⛅",
            "wind":       round(random.uniform(2, 18), 1),
            "source":     "simulated",
        }


async def groq_json(prompt: str, max_tokens: int = 800) -> dict:
    """Generic Groq call returning parsed JSON dict."""
    if not GROQ_API_KEY:
        return {}
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            r = await client.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {GROQ_API_KEY}", "Content-Type": "application/json"},
                json={
                    "model": "llama3-8b-8192",
                    "messages": [
                        {"role": "system", "content": "You are a cultural intelligence expert. Always respond with valid JSON only."},
                        {"role": "user", "content": prompt},
                    ],
                    "response_format": {"type": "json_object"},
                    "max_tokens": max_tokens,
                    "temperature": 0.4,
                },
            )
        return json.loads(r.json()["choices"][0]["message"]["content"])
    except Exception:
        return {}


async def fetch_ai_culture(country_name: str) -> dict:
    """Ask Groq LLM for structured cultural insight. Falls back to static data."""
    if not GROQ_API_KEY:
        return get_fallback_culture(country_name)

    prompt = f"""You are a cultural intelligence expert. Give a detailed JSON response for {country_name} with these exact keys:
greeting, food, donts, business, traditions, taboos, local_phrases, tourist_mistakes.

greeting: How people greet (include native language phrase + phonetic).
food: 5 famous dishes or foods, comma separated.
donts: 3-4 key cultural don'ts, semicolon separated.
business: 3-4 business etiquette norms, semicolon separated.
traditions: 4 famous traditions or festivals, comma separated.
taboos: 2-3 cultural taboos, semicolon separated.
local_phrases: 4 useful local phrases with short meaning, semicolon separated.
tourist_mistakes: 4 common mistakes visitors make, semicolon separated.

Return ONLY valid JSON, no markdown."""

    result = await groq_json(prompt, max_tokens=600)
    return result if result else get_fallback_culture(country_name)


async def fetch_ai_extras(country_name: str, region: str) -> dict:
    """Fetch news, music, top economic states, and portrait context via Groq with safe fallback data."""
    prompt = f"""You are creating structured country cards for an educational cultural explorer.

Return one JSON object for {country_name} in {region} with exactly these keys:
news, trending_music, top_states, person_description

Rules:
1. Return valid JSON only. No markdown. No explanation.
2. Every array must contain exactly 5 objects.
3. Keep each string concise and natural.
4. If you are uncertain about a live fact, provide a broad public-interest topic instead of inventing a specific event.
5. Use real subnational regions when possible for top_states.
6. person_description must be one respectful sentence describing likely everyday appearance, clothing style, and portrait mood for a photorealistic image prompt.

Schema:
{{
  "news": [
    {{"title": "short headline or topic", "summary": "one sentence under 24 words"}}
  ],
  "trending_music": [
    {{"title": "song or music style", "artist": "artist or scene"}}
  ],
  "top_states": [
    {{"name": "state/province/region", "gdp": "short economic description"}}
  ],
  "person_description": "one respectful sentence"
}}"""

    result = await groq_json(prompt, max_tokens=900)
    return normalize_extras(result, country_name, region)


def get_fallback_culture(country_name: str) -> dict:
    key = country_name.lower().strip()
    return FALLBACK_CULTURE.get(key, FALLBACK_CULTURE["default"])


def get_fallback_extras(country_name: str, region: str) -> dict:
    key = country_name.lower().strip()
    extras_db: dict[str, dict] = {
        "india": {
            "news": [
                {"title": "Digital Public Infrastructure Expansion", "summary": "Coverage often focuses on payments, identity systems, and public digital services scaling across India."},
                {"title": "Manufacturing and Semiconductor Push", "summary": "Business reporting frequently tracks new factory investment, electronics output, and industrial policy incentives."},
                {"title": "Rail, Metro, and Highway Upgrades", "summary": "Infrastructure stories often highlight transport expansion and its impact on regional growth."},
                {"title": "Startup Funding and AI Adoption", "summary": "Technology coverage commonly follows Indian startups, AI tools, and enterprise digitization."},
                {"title": "Monsoon, Agriculture, and Food Prices", "summary": "Economic reporting often connects seasonal weather patterns to crops, inflation, and rural livelihoods."},
            ],
            "trending_music": [
                {"title": "Kesariya", "artist": "Arijit Singh"},
                {"title": "Naatu Naatu", "artist": "Rahul Sipligunj & Kaala Bhairava"},
                {"title": "Chaleya", "artist": "Arijit Singh & Shilpa Rao"},
                {"title": "Apna Bana Le", "artist": "Arijit Singh & Sachin-Jigar"},
                {"title": "Heeriye", "artist": "Jasleen Royal & Arijit Singh"},
            ],
            "top_states": [
                {"name": "Maharashtra", "gdp": "Largest state economy with finance, services, manufacturing, and Mumbai-led commerce."},
                {"name": "Tamil Nadu", "gdp": "Strong manufacturing base with autos, electronics, textiles, and IT services."},
                {"name": "Uttar Pradesh", "gdp": "Large domestic market with agriculture, manufacturing, logistics, and services growth."},
                {"name": "Karnataka", "gdp": "Technology and startup powerhouse led by Bengaluru and advanced services."},
                {"name": "Gujarat", "gdp": "Major industrial and export hub with ports, chemicals, energy, and manufacturing."},
            ],
            "person_description": "A contemporary Indian portrait may combine regional dress influences, everyday urban style, and warm documentary lighting.",
        },
        "japan": {
            "news": [
                {"title": "Technology and Robotics Investment", "summary": "Coverage often highlights robotics, automation, semiconductors, and export-oriented innovation."},
                {"title": "Tourism Recovery and Regional Travel", "summary": "Travel reporting frequently follows inbound tourism demand and local destination revitalization."},
                {"title": "Energy Security and Green Transition", "summary": "Public discussion often centers on power policy, efficiency, and next-generation energy planning."},
                {"title": "Yen, Exports, and Consumer Prices", "summary": "Economic reporting commonly tracks currency effects on households, trade, and corporate earnings."},
                {"title": "Culture, Anime, and Global Soft Power", "summary": "Media coverage often explores Japan's influence through entertainment, design, and cultural exports."},
            ],
            "trending_music": [
                {"title": "Idol", "artist": "YOASOBI"},
                {"title": "Lemon", "artist": "Kenshi Yonezu"},
                {"title": "Shinunoga E-Wa", "artist": "Fujii Kaze"},
                {"title": "Subtitle", "artist": "Official HIGE DANDism"},
                {"title": "KICK BACK", "artist": "Kenshi Yonezu"},
            ],
            "top_states": [
                {"name": "Tokyo", "gdp": "Largest metropolitan economy with finance, media, technology, and global corporate headquarters."},
                {"name": "Aichi", "gdp": "Industrial center anchored by automotive manufacturing and advanced exports."},
                {"name": "Osaka", "gdp": "Major commercial region with services, retail, logistics, and manufacturing."},
                {"name": "Kanagawa", "gdp": "Large economy driven by ports, industry, research, and proximity to Tokyo."},
                {"name": "Saitama", "gdp": "Strong urban-industrial economy linked to logistics, manufacturing, and commuter services."},
            ],
            "person_description": "A Japanese documentary portrait may show clean modern styling, subtle expression, and clothing shaped by both daily fashion and local tradition.",
        },
    }

    default_news = [
        {"title": f"{country_name} Economy and Investment Watch", "summary": f"Coverage around {country_name} often focuses on business climate, public investment, and private-sector growth."},
        {"title": f"{country_name} Infrastructure and Mobility", "summary": f"Transport, urban development, and connectivity projects are common themes in reporting about {country_name}."},
        {"title": f"{country_name} Technology and Innovation", "summary": f"Stories often follow startups, digital transformation, education, and adoption of new technologies in {country_name}."},
        {"title": f"{country_name} Tourism, Culture, and Heritage", "summary": f"Travel and lifestyle coverage frequently highlights cultural identity, festivals, landmarks, and visitor demand."},
        {"title": f"{country_name} Climate, Agriculture, and Resources", "summary": f"Public-interest reporting often explores weather, natural resources, food systems, and environmental resilience."},
    ]
    default_music = [
        {"title": f"{country_name} Pop Spotlight", "artist": "Regional Pop Artists"},
        {"title": f"{country_name} Folk Classics", "artist": "Traditional Performers"},
        {"title": f"{country_name} Festival Rhythms", "artist": "Local Ensemble"},
        {"title": f"{country_name} Urban Beats", "artist": "Contemporary Musicians"},
        {"title": f"{country_name} Cultural Soundscape", "artist": "National Mix"},
    ]
    regions = {
        "Asia": ["Capital Region", "Western Industrial Belt", "Southern Tech Corridor", "Northern Trade Hub", "Eastern Port Zone"],
        "Europe": ["Capital Region", "Industrial Heartland", "Innovation Corridor", "Port and Trade Region", "Tourism and Services Region"],
        "Africa": ["Capital Region", "Commercial Hub", "Mining and Energy Belt", "Coastal Trade Zone", "Agricultural Growth Region"],
        "Americas": ["Capital Region", "Financial Center", "Industrial Belt", "Energy Region", "Logistics Hub"],
        "Oceania": ["Capital Region", "Mining and Resources Zone", "Tourism Coast", "Agribusiness Region", "Innovation Hub"],
    }
    default_top_states = [
        {"name": name, "gdp": f"One of the stronger economic regions in {country_name} by population, business activity, or strategic importance."}
        for name in regions.get(region, regions["Asia"])
    ]

    return extras_db.get(
        key,
        {
            "news": default_news,
            "trending_music": default_music,
            "top_states": default_top_states,
            "person_description": f"A photorealistic portrait from {country_name} should feel respectful, contemporary, and grounded in everyday local life.",
        },
    )


def normalize_extras(extras: dict, country_name: str, region: str) -> dict:
    fallback = get_fallback_extras(country_name, region)

    def valid_items(items: object, keys: tuple[str, ...], minimum: int = 3) -> list[dict]:
        if not isinstance(items, list):
            return []
        cleaned = []
        for item in items:
            if isinstance(item, dict) and all(str(item.get(key, "")).strip() for key in keys):
                cleaned.append({key: str(item.get(key, "")).strip() for key in keys})
        return cleaned if len(cleaned) >= minimum else []

    news = valid_items(extras.get("news"), ("title", "summary"))
    music = valid_items(extras.get("trending_music"), ("title", "artist"))
    states = valid_items(extras.get("top_states"), ("name", "gdp"))
    person_description = str(extras.get("person_description", "")).strip()

    return {
        "news": news[:5] if news else fallback["news"],
        "trending_music": music[:5] if music else fallback["trending_music"],
        "top_states": states[:5] if states else fallback["top_states"],
        "person_description": person_description or fallback["person_description"],
    }


def get_avatar_url(region: str, country_name: str) -> str:
    return f"/asset/portrait?country={quote(country_name)}&region={quote(region)}"


def get_people_culture_photo_url(country_name: str, region: str) -> str:
    return f"/asset/culture-photo?country={quote(country_name)}&region={quote(region)}"


def build_remote_image_url(kind: str, country_name: str, region: str) -> str:
    if kind == "portrait":
        prompt = (
            f"Photorealistic portrait of an adult person from {country_name}, "
            f"{region}, natural skin texture, realistic face, respectful cultural clothing, "
            f"documentary photography, centered composition, soft studio lighting"
        )
        width, height = 512, 512
        seed_prefix = "avatar"
    else:
        prompt = (
            f"Photorealistic documentary travel photo of people and culture in {country_name}, "
            f"{region}, everyday life, traditional and modern clothing, respectful community scene, "
            f"high detail, natural lighting"
        )
        width, height = 900, 600
        seed_prefix = "culture"

    seed = abs(hash(f"{seed_prefix}:{country_name}:{region}")) % 100000
    return (
        f"https://image.pollinations.ai/prompt/{quote(prompt)}"
        f"?width={width}&height={height}&seed={seed}&nologo=true"
    )


def build_svg_placeholder(title: str, subtitle: str, width: int, height: int) -> str:
    title = html.escape(title)
    subtitle = html.escape(subtitle)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
<defs>
  <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0%" stop-color="#11182b" />
    <stop offset="100%" stop-color="#1f2946" />
  </linearGradient>
</defs>
<rect width="100%" height="100%" fill="url(#bg)" rx="24" ry="24" />
<circle cx="{width // 2}" cy="{height // 2 - 40}" r="{min(width, height) // 6}" fill="#0b1220" stroke="#00d4ff" stroke-width="6" />
<text x="50%" y="{height - 88}" text-anchor="middle" fill="#e8eaf6" font-family="Arial, sans-serif" font-size="28" font-weight="700">{title}</text>
<text x="50%" y="{height - 48}" text-anchor="middle" fill="#9aa4c7" font-family="Arial, sans-serif" font-size="20">{subtitle}</text>
</svg>"""


async def fetch_image_response(url: str, fallback_title: str, fallback_subtitle: str, width: int, height: int) -> Response:
    try:
        async with httpx.AsyncClient(timeout=40, follow_redirects=True) as client:
            r = await client.get(url, headers={"User-Agent": "Mozilla/5.0"})
        content_type = r.headers.get("content-type", "")
        if r.status_code == 200 and content_type.startswith("image/"):
            return Response(content=r.content, media_type=content_type)
    except Exception:
        pass

    svg = build_svg_placeholder(fallback_title, fallback_subtitle, width, height)
    return Response(content=svg, media_type="image/svg+xml")


def get_tourist_highlights(country_name: str, region: str) -> list[str]:
    highlights_db: dict[str, list] = {
        "japan":   ["Mount Fuji", "Tokyo Tower", "Kyoto Temples", "Osaka Castle", "Hiroshima Peace Park"],
        "france":  ["Eiffel Tower", "Louvre Museum", "Palace of Versailles", "Mont Saint-Michel", "French Riviera"],
        "india":   ["Taj Mahal", "Jaipur Pink City", "Kerala Backwaters", "Varanasi Ghats", "Goa Beaches"],
        "brazil":  ["Christ the Redeemer", "Iguaçu Falls", "Amazon Rainforest", "Copacabana Beach", "Pantanal"],
        "china":   ["Great Wall", "Forbidden City", "Li River", "Zhangjiajie", "Terracotta Army"],
        "usa":     ["Grand Canyon", "Statue of Liberty", "Yellowstone", "Times Square", "Walt Disney World"],
        "italy":   ["Colosseum", "Venice Canals", "Leaning Tower of Pisa", "Amalfi Coast", "Sistine Chapel"],
        "egypt":   ["Pyramid of Giza", "Sphinx", "Luxor Temple", "Valley of the Kings", "Nile River Cruise"],
        "default": ["National Museum", "Historic Old Town", "Natural Reserve", "Cultural Heritage Site", "Local Markets"],
    }
    key = country_name.lower().strip()
    return highlights_db.get(key, highlights_db["default"])



@app.get("/get_country_data")
async def get_country_data(name: str = Query(..., min_length=2, description="Country name")):
    cache_key = name.lower().strip()
    if cache_key in _cache:
        cached = _cache[cache_key]
        if all([
            cached.get("news"),
            cached.get("trending_music"),
            cached.get("top_states"),
            cached.get("photo_url"),
            cached.get("avatar"),
        ]):
            return JSONResponse(content={"cached": True, **cached})
        _cache.pop(cache_key, None)

    country   = await fetch_country_info(name)
    weather   = await fetch_weather(country["capital"], country["lat"], country["lon"])
    culture, extras = await asyncio.gather(
        fetch_ai_culture(country["name"]),
        fetch_ai_extras(country["name"], country["region"]),
    )
    extras = normalize_extras(extras, country["name"], country["region"])
    avatar    = get_avatar_url(country["region"], country["name"])
    highlights= get_tourist_highlights(country["name"], country["region"])
    photo_url  = get_people_culture_photo_url(country["name"], country["region"])

    result = {
        "name":       country["name"],
        "capital":    country["capital"],
        "region":     country["region"],
        "subregion":  country["subregion"],
        "flag":       country["flag"],
        "population": f"{country['population']:,}",
        "languages":  country["languages"],
        "currency":   country["currency"],
        "timezone":   country["timezone"],
        "lat":        country["lat"],
        "lon":        country["lon"],
        "weather":    weather,
        "greeting":   culture.get("greeting", "Hello!"),
        "food":       culture.get("food", "Varied local cuisine"),
        "donts":      culture.get("donts", "Respect local customs"),
        "business":   culture.get("business", "Professional conduct"),
        "traditions": culture.get("traditions", "Rich cultural heritage"),
        "taboos":     culture.get("taboos", "Observe local norms"),
        "local_phrases": culture.get("local_phrases", "Hello — greeting; Thank you — appreciation; Please — politeness; Excuse me — respectful attention getter"),
        "tourist_mistakes": culture.get("tourist_mistakes", "Skipping etiquette research; dressing inappropriately at sacred sites; assuming everyone speaks English; not carrying some local cash"),
        "avatar":     avatar,
        "highlights": highlights,
        "photo_url":  photo_url,
        "news":           extras.get("news", []),
        "trending_music": extras.get("trending_music", []),
        "top_states":     extras.get("top_states", []),
        "person_description": extras.get("person_description", ""),
    }

    _cache[cache_key] = result
    return JSONResponse(content={"cached": False, **result})


@app.get("/health")
async def health():
    return {"status": "ok", "cache_size": len(_cache)}


@app.get("/asset/portrait")
async def portrait_asset(
    country: str = Query(..., min_length=2),
    region: str = Query("Unknown"),
):
    url = build_remote_image_url("portrait", country, region)
    return await fetch_image_response(url, country, "Portrait unavailable", 512, 512)


@app.get("/asset/culture-photo")
async def culture_photo_asset(
    country: str = Query(..., min_length=2),
    region: str = Query("Unknown"),
):
    url = build_remote_image_url("culture", country, region)
    return await fetch_image_response(url, country, "People & culture unavailable", 900, 600)


@app.get("/ui")
async def serve_ui():
    """Serve the frontend HTML file."""
    return FileResponse("index.html", media_type="text/html")


@app.get("/")
async def root():
    return FileResponse("index.html", media_type="text/html")

# uvicorn main:app --reload --port 8000
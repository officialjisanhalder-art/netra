import os


BRANDING = {
    "app_name": os.getenv("APP_NAME", "NETRA"),
    "full_title": os.getenv(
        "APP_FULL_TITLE",
        "NETRA | India's Political Transparency & Voter Intelligence Platform",
    ),
    "tagline": os.getenv(
        "APP_TAGLINE",
        "AI-powered political transparency and voter intelligence platform for India.",
    ),
    "motto": os.getenv("APP_MOTTO", "Transparent Records. Accountable Democracy."),
    "api_service": os.getenv("APP_API_SERVICE_NAME", "netra-civic-api"),
    "products": {
        "scan": "Netra Scan",
        "report_card": "Netra Report Card",
        "promise_intelligence": "Netra Promise Intelligence",
        "compare": "Netra Compare",
        "ai": "Netra AI",
        "tracker": "Netra Tracker",
    },
}

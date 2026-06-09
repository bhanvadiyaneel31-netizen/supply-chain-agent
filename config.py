import os
from dotenv import load_dotenv

# Load variables from .env file if it exists
load_dotenv()

NEWS_API_KEY = os.getenv("NEWS_API_KEY")
MONGO_URI = os.getenv("MONGO_URI")
FLASK_SECRET_KEY = os.getenv("FLASK_SECRET_KEY")

# Read RISK_THRESHOLD as integer, defaulting to 70 if not set or invalid
try:
    RISK_THRESHOLD = int(os.getenv("RISK_THRESHOLD", "70"))
except ValueError:
    RISK_THRESHOLD = 70

GMAIL_ADDRESS = os.getenv("GMAIL_ADDRESS")
GMAIL_APP_PASSWORD = os.getenv("GMAIL_APP_PASSWORD")
ALERT_EMAIL = os.getenv("ALERT_EMAIL")

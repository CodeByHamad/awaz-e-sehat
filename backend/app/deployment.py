import os


def railway_origin():
    domain = os.getenv("RAILWAY_PUBLIC_DOMAIN", "").strip()
    return f"https://{domain}" if domain else ""


def production():
    return bool(railway_origin()) or os.getenv("APP_ENV", "").lower() == "production"


def secure_cookies():
    return bool(railway_origin()) or os.getenv("COOKIE_SECURE", "").lower() == "true"

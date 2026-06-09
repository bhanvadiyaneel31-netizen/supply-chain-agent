import smtplib
import logging
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from datetime import datetime, timezone, timedelta
from collections import Counter

from config import GMAIL_ADDRESS, GMAIL_APP_PASSWORD, ALERT_EMAIL
from db.mongo import get_db

# Setup logging configuration
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")

def get_flagged_last_24h():
    """
    Queries MongoDB for articles that are flagged as high risk
    and were created or classified in the last 24 hours.
    """
    try:
        db = get_db()
        cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
        
        # Check both created_at (if it exists) or classified_at (standard pipeline field)
        query = {
            "flagged": True,
            "$or": [
                {"created_at": {"$gte": cutoff}},
                {"classified_at": {"$gte": cutoff}}
            ]
        }
        
        articles = list(db.articles.find(query).sort("risk_score", -1))
        return articles
    except Exception as e:
        logging.error(f"Error querying flagged articles from DB: {e}")
        return []

def build_email_html(articles):
    """
    Returns a complete, mobile-friendly HTML email string with inline CSS
    and hex colors suitable for email clients.
    """
    date_str = datetime.now(timezone.utc).strftime("%A, %d %B %Y")
    
    category_mapping = {
        "port_strike": "Port Strike",
        "weather_event": "Weather Event",
        "price_spike": "Price Spike",
        "factory_shutdown": "Factory Shutdown",
        "no_disruption": "No Disruption"
    }

    # Header styling
    header_html = f"""
    <div style="background-color: #1B3A6B; padding: 24px; text-align: center; color: #ffffff; border-top-left-radius: 12px; border-top-right-radius: 12px;">
        <h1 style="margin: 0; font-size: 24px; font-weight: bold; font-family: Arial, sans-serif;">⚡ Supply Chain Alert Digest</h1>
        <p style="margin: 8px 0 0 0; font-size: 14px; color: #e2e8f0; font-family: Arial, sans-serif;">High-risk disruptions detected in the last 24 hours</p>
        <p style="margin: 12px 0 0 0; font-size: 12px; color: #cbd5e1; font-weight: bold; font-family: Arial, sans-serif;">{date_str}</p>
    </div>
    """

    # Body section
    body_html = ""
    if not articles:
        # Green status banner if no high-risk articles found
        body_html = """
        <div style="padding: 24px; text-align: center;">
            <div style="background-color: #DCFCE7; border: 1px solid #166534; border-radius: 8px; padding: 20px; color: #166534; font-family: Arial, sans-serif; font-size: 14px; font-weight: 500;">
                ✅ No high-risk disruptions detected in the last 24 hours.<br>
                Supply chain appears stable.
            </div>
        </div>
        """
    else:
        # Compute summary box values
        total_alerts = len(articles)
        highest_risk = max(a.get("risk_score", 0) for a in articles)
        
        categories = [a.get("category") for a in articles if a.get("category")]
        top_category_raw = Counter(categories).most_common(1)[0][0] if categories else "N/A"
        top_category_name = category_mapping.get(top_category_raw, top_category_raw).title()

        # Summary Bar table (safe for all email clients)
        summary_html = f"""
        <div style="background-color: #f8fafc; border-bottom: 1px solid #e2e8f0; padding: 16px 12px;">
            <table cellpadding="0" cellspacing="0" width="100%" style="border-collapse: collapse; width: 100%;">
                <tr>
                    <td width="33.33%" align="center" style="border-right: 1px solid #e2e8f0; font-family: Arial, sans-serif;">
                        <div style="font-size: 24px; font-weight: bold; color: #2563EB;">{total_alerts}</div>
                        <div style="font-size: 10px; color: #6B7280; text-transform: uppercase; font-weight: bold; margin-top: 4px;">Total Alerts</div>
                    </td>
                    <td width="33.33%" align="center" style="border-right: 1px solid #e2e8f0; font-family: Arial, sans-serif;">
                        <div style="font-size: 24px; font-weight: bold; color: #DC2626;">{highest_risk}</div>
                        <div style="font-size: 10px; color: #6B7280; text-transform: uppercase; font-weight: bold; margin-top: 4px;">Highest Risk</div>
                    </td>
                    <td width="33.33%" align="center" style="font-family: Arial, sans-serif;">
                        <div style="font-size: 15px; font-weight: bold; color: #0F766E; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; padding: 0 4px;">{top_category_name}</div>
                        <div style="font-size: 10px; color: #6B7280; text-transform: uppercase; font-weight: bold; margin-top: 4px;">Top Category</div>
                    </td>
                </tr>
            </table>
        </div>
        """
        
        # Article List
        articles_list_html = []
        for idx, article in enumerate(articles):
            score = article.get("risk_score", 0)
            category = article.get("category", "no_disruption")
            title = article.get("title", "Untitled Article")
            body_snippet = article.get("body_snippet", "")
            source = article.get("source", "Unknown")
            url = article.get("url", "#")
            
            # Format published date relative/short
            pub_time = "Unknown"
            if article.get("published_at"):
                try:
                    dt = datetime.fromisoformat(article["published_at"].replace("Z", "+00:00"))
                    pub_time = dt.strftime("%d %b %Y, %I:%M %p")
                except:
                    pub_time = str(article["published_at"])

            # Badges inline styling
            risk_style = "background-color: #FEE2E2; color: #DC2626;" if score >= 70 else ("background-color: #FEF3C7; color: #B45309;" if score >= 40 else "background-color: #DCFCE7; color: #15803D;")
            
            cat_styles = {
                "port_strike": "background-color: #DBEAFE; color: #1E40AF;",
                "weather_event": "background-color: #CCFBF1; color: #065F46;",
                "price_spike": "background-color: #FEF3C7; color: #92400E;",
                "factory_shutdown": "background-color: #EDE9FE; color: #4C1D95;",
                "no_disruption": "background-color: #F3F4F6; color: #374151;"
            }
            cat_style = cat_styles.get(category, "background-color: #F3F4F6; color: #374151;")
            category_display = category_mapping.get(category, category).title()

            card_html = f"""
            <div style="padding: 20px; font-family: Arial, sans-serif;">
                <div style="margin-bottom: 10px;">
                    <span style="font-size: 11px; font-weight: bold; padding: 3px 8px; border-radius: 12px; margin-right: 6px; display: inline-block; {risk_style}">Risk: {score}</span>
                    <span style="font-size: 11px; font-weight: bold; padding: 3px 8px; border-radius: 12px; display: inline-block; {cat_style}">{category_display}</span>
                </div>
                <h3 style="margin: 0 0 6px 0; font-size: 15px; font-weight: bold; color: #0F172A; line-height: 1.4;">{title}</h3>
                <p style="margin: 0 0 12px 0; font-size: 13px; color: #4B5563; font-style: italic; line-height: 1.5;">"{body_snippet}"</p>
                
                <table cellpadding="0" cellspacing="0" width="100%" style="width: 100%; font-size: 11px; color: #6B7280;">
                    <tr>
                        <td>Source: <strong>{source}</strong> &middot; {pub_time}</td>
                        <td align="right">
                            <a href="{url}" target="_blank" style="color: #2563EB; text-decoration: none; font-weight: bold;">View Article →</a>
                        </td>
                    </tr>
                </table>
            </div>
            """
            
            if idx > 0:
                articles_list_html.append('<hr style="border: 0; border-top: 1px solid #E2E8F0; margin: 0; padding: 0;">')
            
            articles_list_html.append(card_html)
            
        body_html = summary_html + "".join(articles_list_html)

    # Footer section styling
    footer_html = """
    <div style="background-color: #F8FAFC; padding: 20px; text-align: center; font-size: 12px; color: #6B7280; border-top: 1px solid #E2E8F0; border-bottom-left-radius: 12px; border-bottom-right-radius: 12px; font-family: Arial, sans-serif;">
        <p style="margin: 0 0 6px 0; font-weight: bold;">This digest is sent daily at 8:00 AM</p>
        <p style="margin: 0 0 8px 0;">Powered by Supply Chain Disruption Intelligence Agent</p>
        <p style="margin: 0 0 12px 0; font-size: 11px; color: #9CA3AF;">Python &middot; sklearn &middot; Flask &middot; MongoDB</p>
        <p style="margin: 0; font-size: 10px; color: #9CA3AF; font-style: italic;">To stop receiving alerts, update ALERT_EMAIL in your .env file</p>
    </div>
    """

    # Assemble and return completed email container
    html_container = f"""
    <div style="background-color: #F1F5F9; padding: 24px 12px;">
        <div style="max-width: 600px; margin: 0 auto; background-color: #ffffff; border: 1px solid #E2E8F0; border-radius: 12px; box-shadow: 0 1px 3px rgba(0,0,0,0.1);">
            {header_html}
            {body_html}
            {footer_html}
        </div>
    </div>
    """
    
    return html_container

def send_email(subject, html_body):
    """
    Creates a MIME multipart email, connects to Gmail SMTP server on port 587
    with TLS, and dispatches the message.
    """
    if not GMAIL_ADDRESS or not GMAIL_APP_PASSWORD or not ALERT_EMAIL:
        logging.warning("Skipping email alert: Gmail configuration not fully provided in env variables.")
        return

    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = GMAIL_ADDRESS
        msg["To"] = ALERT_EMAIL
        
        # Attach the HTML body as alternative MIME format
        part = MIMEText(html_body, "html")
        msg.attach(part)
        
        # Setup secure connection to SMTP gmail server
        with smtplib.SMTP("smtp.gmail.com", 587, timeout=15) as server:
            server.starttls()
            server.login(GMAIL_ADDRESS, GMAIL_APP_PASSWORD)
            server.sendmail(GMAIL_ADDRESS, [ALERT_EMAIL], msg.as_string())
            
        logging.info(f"Email digest sent to {ALERT_EMAIL}")
    except Exception as e:
        # Catch and log SMTP exceptions without raising to prevent scheduler failure
        logging.error(f"Failed to send email digest: {e}")

def send_daily_digest():
    """
    Main scheduled task function to retrieve recent disruptions, build
    the subject/HTML payload, and dispatch the alert email.
    """
    logging.info("Starting daily email digest...")
    try:
        articles = get_flagged_last_24h()
        logging.info(f"Found {len(articles)} flagged articles")
        
        date_str = datetime.now().strftime('%d %b %Y')
        if articles:
            subject = f"🚨 {len(articles)} Supply Chain Alert(s) — {date_str}"
        else:
            subject = f"✅ Supply Chain Clear — {date_str}"
            
        html_body = build_email_html(articles)
        send_email(subject, html_body)
        logging.info("Daily digest complete")
    except Exception as e:
        logging.error(f"Error in send_daily_digest process: {e}")

if __name__ == "__main__":
    print("Testing email digest...")
    send_daily_digest()
    print("Done. Check your inbox.")

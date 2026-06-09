import os
import threading
import logging
from datetime import datetime, timezone
from flask import Flask, jsonify, request, render_template
from apscheduler.schedulers.background import BackgroundScheduler

from config import *
from scraper.news_api import fetch_articles
from db.mongo import save_article, get_unclassified, update_article, get_db
from ml.classifier import classify_article, score_article, load_model
import ml.classifier
from alerts.email_digest import send_daily_digest

# Create Flask app
app = Flask(__name__)
app.config["SECRET_KEY"] = FLASK_SECRET_KEY

# Setup logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")

# Load ML model once at startup
try:
    model = load_model()
    # Cache the model globally in the classifier module to avoid reloading
    ml.classifier._model_cache = model
    logging.info("ML model loaded successfully")
except Exception as e:
    logging.error(f"Error loading ML model at startup: {e}")
    model = None

def run_pipeline():
    """
    Automated pipeline function to scrape articles, deduplicate,
    classify, calculate risk scores, and log execution metrics to MongoDB.
    """
    logging.info("Starting supply chain pipeline run...")
    db = get_db()
    
    articles_fetched = 0
    new_articles = 0
    classified_count = 0
    flagged_count = 0
    
    try:
        # Step 1 — Scrape
        articles = fetch_articles()
        articles_fetched = len(articles)
        logging.info(f"Pipeline fetched {articles_fetched} articles.")
        
        # Step 2 — Save + deduplicate
        for article in articles:
            saved = save_article(article)
            if saved:
                new_articles += 1
        logging.info(f"Pipeline saved {new_articles} new articles.")
        
        # Step 3 — Classify all unclassified
        unclassified = get_unclassified()
        for article in unclassified:
            text = article["title"] + " " + article.get("body_snippet", "")
            result = classify_article(text)
            risk = score_article(result["category"], result["confidence"], text)
            flagged = True if risk > int(RISK_THRESHOLD) else False
            
            update_article(article["url"], {
                "classified": True,
                "category": result["category"],
                "ml_confidence": result["confidence"],
                "risk_score": risk,
                "flagged": flagged,
                "classified_at": datetime.now(timezone.utc)
            })
            classified_count += 1
            if flagged:
                flagged_count += 1
        
        # Step 4 — Save run log to MongoDB (Success)
        run_log = {
            "run_at": datetime.now(timezone.utc),
            "articles_fetched": articles_fetched,
            "new_articles": new_articles,
            "classified_count": classified_count,
            "flagged_count": flagged_count,
            "status": "success"
        }
        db.run_logs.insert_one(run_log)
        logging.info(
            f"Pipeline run completed successfully. "
            f"Fetched: {articles_fetched}, New: {new_articles}, "
            f"Classified: {classified_count}, Flagged: {flagged_count}"
        )
        
    except Exception as e:
        logging.error(f"Pipeline run encountered an error: {e}")
        try:
            db.run_logs.insert_one({
                "run_at": datetime.now(timezone.utc),
                "status": "error",
                "error_message": str(e)
            })
        except Exception as db_err:
            logging.error(f"Failed to save pipeline error log to database: {db_err}")

# Create BackgroundScheduler and add pipeline job
scheduler = BackgroundScheduler()
scheduler.add_job(
    run_pipeline, 
    'interval', 
    hours=6,
    id='pipeline_job',
    next_run_time=datetime.now(timezone.utc)
)
scheduler.add_job(
    send_daily_digest,
    'cron',
    hour=8,
    minute=0,
    id='digest_job',
    timezone='Asia/Kolkata'
)
logging.info("Email digest scheduled daily at 8:00 AM IST")
scheduler.start()
logging.info("Scheduler started. Pipeline runs every 6 hours.")

# API Routes

@app.route("/", methods=["GET"])
def index():
    try:
        return render_template("dashboard.html")
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/health", methods=["GET"])
def health():
    try:
        return jsonify({"status": "ok"})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/articles", methods=["GET"])
def get_articles():
    try:
        db = get_db()
        query = {}
        
        category = request.args.get("category")
        flagged = request.args.get("flagged")
        
        if category:
            query["category"] = category
            
        if flagged is not None:
            if flagged.lower() == "true":
                query["flagged"] = True
            elif flagged.lower() == "false":
                query["flagged"] = False
                
        articles = list(db.articles.find(query))
        
        for a in articles:
            a.pop("_id", None)
            if "classified_at" in a and hasattr(a["classified_at"], "isoformat"):
                a["classified_at"] = a["classified_at"].isoformat()
            if "published_at" in a and hasattr(a["published_at"], "isoformat"):
                a["published_at"] = a["published_at"].isoformat()
                
        return jsonify({
            "articles": articles,
            "count": len(articles)
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/high-risk", methods=["GET"])
def get_high_risk():
    try:
        db = get_db()
        threshold = int(RISK_THRESHOLD)
        
        # Fetch articles with risk_score >= threshold, sorted by risk_score descending
        articles = list(db.articles.find({"risk_score": {"$gte": threshold}}).sort("risk_score", -1))
        
        for a in articles:
            a.pop("_id", None)
            if "classified_at" in a and hasattr(a["classified_at"], "isoformat"):
                a["classified_at"] = a["classified_at"].isoformat()
            if "published_at" in a and hasattr(a["published_at"], "isoformat"):
                a["published_at"] = a["published_at"].isoformat()
                
        return jsonify({
            "articles": articles,
            "count": len(articles)
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/stats", methods=["GET"])
def get_stats():
    try:
        db = get_db()
        
        total_articles = db.articles.count_documents({})
        flagged_count = db.articles.count_documents({"flagged": True})
        classified_count = db.articles.count_documents({"classified": True})
        
        categories = ["port_strike", "weather_event", "price_spike", "factory_shutdown", "no_disruption"]
        category_breakdown = {cat: db.articles.count_documents({"category": cat}) for cat in categories}
        
        # Calculate average risk score across classified articles
        classified_articles = list(db.articles.find({"classified": True, "risk_score": {"$exists": True}}))
        scores = [art["risk_score"] for art in classified_articles]
        avg_risk_score = sum(scores) / len(scores) if scores else 0.0
        
        # Get last pipeline run time
        last_log = db.run_logs.find_one(sort=[("run_at", -1)])
        last_run = None
        if last_log and "run_at" in last_log:
            if hasattr(last_log["run_at"], "isoformat"):
                last_run = last_log["run_at"].isoformat()
            else:
                last_run = str(last_log["run_at"])
                
        return jsonify({
            "total_articles": total_articles,
            "flagged_count": flagged_count,
            "classified_count": classified_count,
            "category_breakdown": category_breakdown,
            "avg_risk_score": avg_risk_score,
            "last_run": last_run
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/run-logs", methods=["GET"])
def get_run_logs():
    try:
        db = get_db()
        logs = list(db.run_logs.find().sort("run_at", -1).limit(20))
        
        for log in logs:
            log.pop("_id", None)
            if "run_at" in log and hasattr(log["run_at"], "isoformat"):
                log["run_at"] = log["run_at"].isoformat()
                
        return jsonify({
            "logs": logs,
            "count": len(logs)
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/trigger-run", methods=["POST"])
def trigger_run():
    try:
        threading.Thread(target=run_pipeline).start()
        return jsonify({
            "status": "triggered", 
            "message": "Pipeline run started"
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/map", methods=["GET"])
def map_view():
    try:
        return render_template("map.html")
    except Exception as e:
        return jsonify({"error": str(e)}), 500
 
 
@app.route("/api/map-articles", methods=["GET"])
def get_map_articles():
    """Returns all classified articles for the disruption map."""
    try:
        db = get_db()
        articles = list(
            db.articles.find({"classified": True})
            .sort("risk_score", -1)
            .limit(200)
        )
        for a in articles:
            a.pop("_id", None)
            if "classified_at" in a and hasattr(a["classified_at"], "isoformat"):
                a["classified_at"] = a["classified_at"].isoformat()
            if "published_at" in a and hasattr(a["published_at"], "isoformat"):
                a["published_at"] = a["published_at"].isoformat()
        return jsonify({"articles": articles, "count": len(articles)})
    except Exception as e:
        return jsonify({"error": str(e)}), 500
 

if __name__ == "__main__":
    app.run(
        debug=False, 
        host="0.0.0.0", 
        port=int(os.getenv("PORT", 5000))
    )

import subprocess
import sys
import os
import time
import json
import importlib
import socket
import re
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

# Setup path to import config, db, ml, scraper modules
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.append(BASE_DIR)

results = []

def run_test(section, test_id, name, fn):
    """Runs a test function, captures its status, output, and duration, and prints real-time logs."""
    start = time.time()
    try:
        status, message = fn()
    except Exception as e:
        status, message = "FAIL", f"Exception raised: {str(e)}"
    ms = int((time.time() - start) * 1000)
    
    results.append({
        "section": section,
        "id": test_id,
        "name": name,
        "status": status,
        "message": message,
        "ms": ms
    })
    
    icon = {"PASS": "✓", "FAIL": "✗", "WARN": "⚠", "SKIP": "—"}
    color = {"PASS": "\033[92m", "FAIL": "\033[91m", "WARN": "\033[93m", "SKIP": "\033[90m"}
    reset = "\033[0m"
    
    c = color.get(status, "")
    i = icon.get(status, "?")
    
    print(f"  {c}[{i} {status}]{reset} {test_id} {name} ({ms}ms)"
          + (f" — {message}" if status != "PASS" else ""))

# ==========================================
# SECTION 1: ENVIRONMENT TESTS
# ==========================================

def test_1_1():
    version = sys.version_info
    v_str = f"{version.major}.{version.minor}.{version.micro}"
    if version.major >= 3 and version.minor >= 10:
        return "PASS", f"Python version is {v_str}"
    return "FAIL", f"Python version is {v_str}, requires >= 3.10"

def test_1_2():
    reqs_path = os.path.join(BASE_DIR, "requirements.txt")
    if not os.path.exists(reqs_path):
        return "FAIL", "requirements.txt file not found"
        
    modules_mapping = {
        "requests": "requests",
        "pymongo": "pymongo",
        "python-dotenv": "dotenv",
        "flask": "flask",
        "scikit-learn": "sklearn",
        "pandas": "pandas",
        "numpy": "numpy",
        "apscheduler": "apscheduler",
        "playwright": "playwright",
        "joblib": "joblib"
    }
    
    missing = []
    for line in open(reqs_path, "r"):
        pkg = line.strip().split("==")[0].split(">=")[0].split("<=")[0].strip()
        if not pkg or pkg.startswith("#"):
            continue
        module_name = modules_mapping.get(pkg, pkg)
        try:
            importlib.import_module(module_name)
        except ImportError:
            missing.append(pkg)
            
    if missing:
        return "FAIL", f"Missing packages: {', '.join(missing)}"
    return "PASS", "All packages in requirements.txt imported successfully"

def test_1_3():
    env_path = os.path.join(BASE_DIR, ".env")
    if os.path.exists(env_path):
        return "PASS", ".env file exists"
    return "FAIL", ".env file not found in project root"

def test_1_4():
    try:
        import config
    except ImportError:
        return "FAIL", "Failed to import config.py"
        
    required_vars = [
        "NEWS_API_KEY", "MONGO_URI", "FLASK_SECRET_KEY",
        "GMAIL_ADDRESS", "GMAIL_APP_PASSWORD", "ALERT_EMAIL"
    ]
    
    missing_vars = []
    for var in required_vars:
        val = getattr(config, var, None)
        if val is None or val == "" or "your_" in str(val):
            missing_vars.append(var)
            
    # Check RISK_THRESHOLD specifically
    risk = getattr(config, "RISK_THRESHOLD", None)
    if risk is None:
        missing_vars.append("RISK_THRESHOLD")
        
    if missing_vars:
        return "FAIL", f"Config variables empty/missing: {', '.join(missing_vars)}"
    return "PASS", "All configuration variables loaded successfully"

# ==========================================
# SECTION 2: DATABASE TESTS
# ==========================================

def test_2_1():
    try:
        from db.mongo import get_db
        db = get_db()
        # Ping administrative command to verify round-trip connectivity
        db.client.admin.command('ping')
        return "PASS", f"Connected to MongoDB database: {db.name}"
    except Exception as e:
        return "FAIL", f"Database connection failed: {str(e)}"

def test_2_2():
    try:
        from db.mongo import save_article
        test_doc = {
            "url": "https://verification-test-dummy-url-999.com",
            "title": "Verification Test Document",
            "source": "Verification Suite",
            "published_at": datetime.now(timezone.utc).isoformat(),
            "body_snippet": "This is a temporary document created to verify writing permissions.",
            "classified": False
        }
        res = save_article(test_doc)
        if res:
            return "PASS", "Document written to articles collection"
        return "FAIL", "save_article returned False (duplicate or invalid document)"
    except Exception as e:
        return "FAIL", f"Failed to write test document: {str(e)}"

def test_2_3():
    try:
        from db.mongo import article_exists
        exists = article_exists("https://verification-test-dummy-url-999.com")
        if exists:
            return "PASS", "Test document found via article_exists"
        return "FAIL", "Verification document was written but could not be read back"
    except Exception as e:
        return "FAIL", f"Failed to query database: {str(e)}"

def test_2_4():
    try:
        from db.mongo import get_db
        db = get_db()
        res = db.articles.delete_one({"url": "https://verification-test-dummy-url-999.com"})
        if res.deleted_count > 0:
            return "PASS", "Test document deleted successfully"
        return "FAIL", "Test document was not deleted or did not exist"
    except Exception as e:
        return "FAIL", f"Failed to delete test document: {str(e)}"

# ==========================================
# SECTION 3: SCRAPER TESTS
# ==========================================

def test_3_1():
    try:
        from scraper.news_api import fetch_articles
        articles = fetch_articles()
        if len(articles) > 0:
            return "PASS", f"Scraper returned {len(articles)} articles"
        return "FAIL", "fetch_articles returned 0 articles"
    except Exception as e:
        return "FAIL", f"fetch_articles crashed: {str(e)}"

def test_3_2():
    try:
        from scraper.news_api import fetch_articles
        articles = fetch_articles()
        if not articles:
            return "SKIP", "No articles returned to evaluate"
            
        required_keys = ["url", "title", "source", "published_at", "body_snippet"]
        for idx, art in enumerate(articles[:5]):
            missing = [k for k in required_keys if k not in art or art[k] is None]
            if missing:
                return "FAIL", f"Article at index {idx} is missing fields: {', '.join(missing)}"
        return "PASS", "All evaluated articles contain required keys"
    except Exception as e:
        return "FAIL", f"Evaluation crashed: {str(e)}"

def test_3_3():
    try:
        from scraper.news_api import fetch_articles
        articles = fetch_articles()
        if not articles:
            return "SKIP", "No articles returned to evaluate"
            
        urls = [art.get("url") for art in articles if art.get("url")]
        if len(urls) == len(set(urls)):
            return "PASS", f"All {len(urls)} fetched URLs are unique"
        return "FAIL", "Found duplicate URLs in the scraper response output"
    except Exception as e:
        return "FAIL", f"Evaluation crashed: {str(e)}"

# ==========================================
# SECTION 4: ML MODEL TESTS
# ==========================================

def test_4_1():
    csv_path = os.path.join(BASE_DIR, "data", "training_data.csv")
    if not os.path.exists(csv_path):
        return "FAIL", "training_data.csv not found at data/"
        
    try:
        import pandas as pd
        df = pd.read_csv(csv_path)
        rows_count = len(df)
        if rows_count >= 80:
            return "PASS", f"Dataset contains {rows_count} rows (>= 80)"
        return "FAIL", f"Dataset contains only {rows_count} rows, requires 80 minimum"
    except Exception as e:
        return "FAIL", f"Error reading training CSV: {str(e)}"

def test_4_2():
    csv_path = os.path.join(BASE_DIR, "data", "training_data.csv")
    if not os.path.exists(csv_path):
        return "SKIP", "CSV missing"
    try:
        import pandas as pd
        df = pd.read_csv(csv_path)
        cols = list(df.columns)
        if cols == ["text", "label"]:
            return "PASS", "CSV columns are exactly ['text', 'label']"
        return "FAIL", f"CSV columns are {cols}, expected ['text', 'label']"
    except Exception as e:
        return "FAIL", f"Error evaluating CSV headers: {str(e)}"

def test_4_3():
    csv_path = os.path.join(BASE_DIR, "data", "training_data.csv")
    if not os.path.exists(csv_path):
        return "SKIP", "CSV missing"
    try:
        import pandas as pd
        df = pd.read_csv(csv_path)
        nulls = df.isnull().sum().sum()
        if nulls == 0:
            return "PASS", "0 null values found in training CSV"
        return "FAIL", f"Found {nulls} null values in training dataset"
    except Exception as e:
        return "FAIL", f"Error checking for null values: {str(e)}"

def test_4_4():
    model_path = os.path.join(BASE_DIR, "ml", "model.pkl")
    if os.path.exists(model_path):
        return "PASS", "ml/model.pkl exists"
    return "WARN", "ml/model.pkl does not exist. Run 'python ml/train.py' first."

def test_4_5():
    model_path = os.path.join(BASE_DIR, "ml", "model.pkl")
    if not os.path.exists(model_path):
        return "SKIP", "Model not trained, test skipped"
    try:
        from ml.classifier import classify_article
        test_text = "Major strike halts operations at terminal"
        res = classify_article(test_text)
        
        required_keys = ["category", "confidence", "all_scores"]
        missing = [k for k in required_keys if k not in res]
        if missing:
            return "FAIL", f"Classification response missing keys: {', '.join(missing)}"
            
        valid_labels = ["port_strike", "weather_event", "price_spike", "factory_shutdown", "no_disruption"]
        if res["category"] not in valid_labels:
            return "FAIL", f"Predicted category '{res['category']}' is not one of {valid_labels}"
            
        conf = res["confidence"]
        if not isinstance(conf, (int, float)) or not (0.0 <= conf <= 1.0):
            return "FAIL", f"Confidence '{conf}' is not a float between 0 and 1"
            
        return "PASS", f"Classification works. Category: {res['category']} (conf: {conf:.2f})"
    except Exception as e:
        return "FAIL", f"classify_article failed: {str(e)}"

# ==========================================
# SECTION 5: RISK SCORING TESTS
# ==========================================

def test_5_1():
    try:
        from ml.classifier import score_article
        text = "Major port strike halts Mumbai container terminal operations indefinitely"
        # Since category has no impact on geography/severity word detection, we pass a relevant category
        score = score_article("port_strike", 0.9, text)
        if score >= 60:
            return "PASS", f"High disruption text scored {score} (>= 60)"
        return "FAIL", f"High disruption text scored {score}, expected >= 60"
    except Exception as e:
        return "FAIL", f"score_article failed: {str(e)}"

def test_5_2():
    try:
        from ml.classifier import score_article
        text = "Amazon reports record quarterly earnings"
        # Use weather_event with moderate confidence, verifying base score + low severity/geography stays <= 30
        score = score_article("weather_event", 0.3, text)
        if score <= 30:
            return "PASS", f"Normal text scored {score} (<= 30)"
        return "FAIL", f"Normal text scored {score}, expected <= 30"
    except Exception as e:
        return "FAIL", f"score_article failed: {str(e)}"

def test_5_3():
    try:
        from ml.classifier import score_article
        # Verify no_disruption category overrides everything to return 0
        score = score_article("no_disruption", 0.95, "Major shutdown explosion strike at Delhi port")
        if score == 0:
            return "PASS", "no_disruption category always returns score 0"
        return "FAIL", f"no_disruption category scored {score}, expected 0"
    except Exception as e:
        return "FAIL", f"score_article failed: {str(e)}"

# ==========================================
# SECTION 6: PIPELINE TESTS
# ==========================================

def test_6_1():
    try:
        from app import run_pipeline
        return "PASS", "run_pipeline imported without error from app.py"
    except Exception as e:
        return "FAIL", f"Failed to import run_pipeline: {str(e)}"

def test_6_2():
    try:
        from db.mongo import get_unclassified
        res = get_unclassified()
        if isinstance(res, list):
            return "PASS", f"get_unclassified returned a list of {len(res)} articles"
        return "FAIL", f"get_unclassified returned {type(res)}, expected a list"
    except Exception as e:
        return "FAIL", f"get_unclassified failed: {str(e)}"

def test_6_3():
    try:
        from db.mongo import update_article, get_db
        db = get_db()
        test_url = "https://pipeline-update-test-dummy-99.com"
        # Cleanup first if any residue exists
        db.articles.delete_one({"url": test_url})
        
        # Insert test document
        db.articles.insert_one({
            "url": test_url,
            "title": "Pipeline Test",
            "classified": False
        })
        
        # Update
        update_article(test_url, {"classified": True, "category": "weather_event", "risk_score": 50})
        
        # Read
        doc = db.articles.find_one({"url": test_url})
        db.articles.delete_one({"url": test_url})
        
        if doc and doc.get("classified") is True and doc.get("category") == "weather_event" and doc.get("risk_score") == 50:
            return "PASS", "update_article successfully updated fields in MongoDB"
        return "FAIL", "update_article ran but fields were not updated or document not found"
    except Exception as e:
        return "FAIL", f"update_article failed: {str(e)}"

# ==========================================
# SECTION 7: FLASK APP TESTS
# ==========================================

def test_section_7():
    # Helper structure to run Flask tests using a subprocess
    results_7 = {}
    flask_proc = None
    
    # Kill any existing process on port 5001 before starting
    os.system("lsof -ti:5001 | xargs kill -9 2>/dev/null")
    time.sleep(1)
    
    # Start flask app on port 5001 (avoids conflict with port 5000 held by Section 6 APScheduler)
    env = os.environ.copy()
    env["PORT"] = "5001"
    
    try:
        flask_proc = subprocess.Popen(
            [sys.executable, "app.py"],
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )
        # Give Flask server 8 seconds to start up
        time.sleep(8)
    except Exception as e:
        results_7["7.1"] = ("FAIL", f"Failed to launch app.py subprocess: {e}")
        
    # Check if process is still running or port is active
    is_running = False
    if flask_proc and flask_proc.poll() is None:
        is_running = True
        results_7["7.1"] = ("PASS", "Flask app started in subprocess and is running")
    else:
        # Check if already running on port 5001 externally (robust fallback)
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.settimeout(1.0)
                s.connect(("127.0.0.1", 5001))
                is_running = True
                results_7["7.1"] = ("PASS", "Flask already running on port 5001 externally")
        except Exception:
            err = ""
            if flask_proc:
                try:
                    stdout, stderr = flask_proc.communicate(timeout=1.0)
                    err = stderr.decode()
                except Exception:
                    pass
            results_7["7.1"] = ("FAIL", f"Flask app crashed on startup. Error: {err}")
            
    # Sub-test requests helper
    def request_json(path):
        url = f"http://127.0.0.1:5001{path}"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (VerificationSuite)"})
        proxy_handler = urllib.request.ProxyHandler({})
        opener = urllib.request.build_opener(proxy_handler)
        with opener.open(req, timeout=5) as response:
            if response.status != 200:
                raise ValueError(f"HTTP status code: {response.status}")
            return json.loads(response.read().decode())

    # 7.2: GET /health
    if not is_running:
        results_7["7.2"] = ("SKIP", "Flask app is not running")
        results_7["7.3"] = ("SKIP", "Flask app is not running")
        results_7["7.4"] = ("SKIP", "Flask app is not running")
        results_7["7.5"] = ("SKIP", "Flask app is not running")
    else:
        # Run tests against live server
        try:
            res = request_json("/health")
            if res.get("status") == "ok":
                results_7["7.2"] = ("PASS", "/health responded with status ok")
            else:
                results_7["7.2"] = ("FAIL", f"/health responded: {res}")
        except Exception as e:
            results_7["7.2"] = ("FAIL", f"GET /health failed: {str(e)}")
            
        # 7.3: GET /api/stats
        try:
            res = request_json("/api/stats")
            required = ["total_articles", "flagged_count", "category_breakdown", "avg_risk_score", "last_run"]
            missing = [k for k in required if k not in res]
            if missing:
                results_7["7.3"] = ("FAIL", f"/api/stats missing keys: {', '.join(missing)}")
            else:
                results_7["7.3"] = ("PASS", "/api/stats responded with all required statistics keys")
        except Exception as e:
            results_7["7.3"] = ("FAIL", f"GET /api/stats failed: {str(e)}")
            
        # 7.4: GET /api/articles
        try:
            res = request_json("/api/articles")
            if "articles" in res and isinstance(res["articles"], list):
                results_7["7.4"] = ("PASS", f"/api/articles returned list of {len(res['articles'])} articles")
            else:
                results_7["7.4"] = ("FAIL", "/api/articles response does not contain 'articles' array list")
        except Exception as e:
            results_7["7.4"] = ("FAIL", f"GET /api/articles failed: {str(e)}")
            
        # 7.5: GET /api/run-logs
        try:
            res = request_json("/api/run-logs")
            if "logs" in res and isinstance(res["logs"], list):
                results_7["7.5"] = ("PASS", f"/api/run-logs returned list of {len(res['logs'])} run logs")
            else:
                results_7["7.5"] = ("FAIL", "/api/run-logs response does not contain 'logs' array list")
        except Exception as e:
            results_7["7.5"] = ("FAIL", f"GET /api/run-logs failed: {str(e)}")

    # Cleanup subprocess
    if flask_proc:
        try:
            flask_proc.terminate()
            flask_proc.wait(timeout=5)
        except Exception:
            pass
            
    return results_7

# ==========================================
# SECTION 8: EMAIL CONFIG TESTS
# ==========================================

def test_8_1():
    try:
        import smtplib
        import config
        
        addr = getattr(config, "GMAIL_ADDRESS", None)
        pwd = getattr(config, "GMAIL_APP_PASSWORD", None)
        
        if not addr or not pwd or "your_" in str(addr) or "your_" in str(pwd):
            return "FAIL", "Gmail address or App Password not configured in .env"
            
        # Attempt connection to smtp.gmail.com
        with smtplib.SMTP("smtp.gmail.com", 587, timeout=10) as server:
            server.starttls()
            server.login(addr, pwd)
            
        return "PASS", f"SMTP connection and authentication succeeded for {addr}"
    except Exception as e:
        return "FAIL", f"SMTP login failed: {str(e)}"

def test_8_2():
    try:
        from alerts.email_digest import build_email_html
        html = build_email_html([])
        if html and len(html) > 0:
            if "<html" in html or "<div" in html:
                return "PASS", "build_email_html([]) ran and returned clean HTML"
            return "FAIL", "build_email_html returned plain text instead of HTML string"
        return "FAIL", "build_email_html returned empty string"
    except Exception as e:
        return "FAIL", f"build_email_html crashed: {str(e)}"

# ==========================================
# SECTION 9: SECURITY CONFIG TESTS
# ==========================================

def test_9_1():
    gitignore_path = os.path.join(BASE_DIR, ".gitignore")
    if not os.path.exists(gitignore_path):
        return "FAIL", ".gitignore file not found in project root"
    try:
        content = open(gitignore_path, "r").read()
        if ".env" in content:
            return "PASS", ".env is listed in .gitignore"
        return "FAIL", ".env not found in .gitignore file content"
    except Exception as e:
        return "FAIL", f"Failed to read gitignore: {str(e)}"

def test_9_2():
    gitignore_path = os.path.join(BASE_DIR, ".gitignore")
    if not os.path.exists(gitignore_path):
        return "FAIL", ".gitignore file not found in project root"
    try:
        content = open(gitignore_path, "r").read()
        patterns = ["model.pkl", "ml/model.pkl", "*.pkl", "ml/"]
        found = any(p in content for p in patterns)
        if found:
            return "PASS", "ml/model.pkl (or pickling pattern) is listed in .gitignore"
        return "FAIL", "ml/model.pkl patterns not found in .gitignore"
    except Exception as e:
        return "FAIL", f"Failed to read gitignore: {str(e)}"

def test_9_3():
    try:
        # Check if .env is tracked by git (should not print anything if git is running and file is ignored)
        res = subprocess.run(
            ["git", "ls-files", ".env"],
            cwd=BASE_DIR,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True
        )
        if res.returncode != 0:
            # Not a git repository or git not available
            return "SKIP", "Git not available or project not initialized in git repo"
            
        output = res.stdout.strip()
        if output == "":
            return "PASS", ".env file is not tracked by Git"
        return "FAIL", ".env file is tracked by Git. Run 'git rm --cached .env'"
    except Exception as e:
        return "SKIP", f"Git check skipped: {str(e)}"

# ==========================================
# RUN SECTIONS
# ==========================================

def run_section_1():
    print("\nSection 1: Environment Configuration")
    run_test("1: Environment", "1.1", "Python version >= 3.10", test_1_1)
    run_test("1: Environment", "1.2", "All packages in requirements.txt importable", test_1_2)
    run_test("1: Environment", "1.3", ".env file exists in project root", test_1_3)
    run_test("1: Environment", "1.4", "All config environment variables loaded", test_1_4)

def run_section_2():
    print("\nSection 2: Database Connectivity")
    run_test("2: Database", "2.1", "MongoDB Atlas connection succeeds", test_2_1)
    run_test("2: Database", "2.2", "Write test document to articles collection", test_2_2)
    run_test("2: Database", "2.3", "Read back test document (article_exists)", test_2_3)
    run_test("2: Database", "2.4", "Delete test document (cleanup)", test_2_4)

def run_section_3():
    print("\nSection 3: News API Scraper")
    run_test("3: Scraper", "3.1", "fetch_articles() returns at least 1 article", test_3_1)
    run_test("3: Scraper", "3.2", "All required article fields present", test_3_2)
    run_test("3: Scraper", "3.3", "No duplicate URLs in scraper output", test_3_3)

def run_section_4():
    print("\nSection 4: Machine Learning Classifier")
    run_test("4: ML Model", "4.1", "training_data.csv exists with 80+ rows", test_4_1)
    run_test("4: ML Model", "4.2", "CSV contains correct headers ['text', 'label']", test_4_2)
    run_test("4: ML Model", "4.3", "CSV contains zero null values", test_4_3)
    run_test("4: ML Model", "4.4", "ml/model.pkl artifact exists", test_4_4)
    run_test("4: ML Model", "4.5", "classify_article() returns valid category and confidence", test_4_5)

def run_section_5():
    print("\nSection 5: Risk Scoring Logic")
    run_test("5: Risk Scoring", "5.1", "High disruption text scores >= 60", test_5_1)
    run_test("5: Risk Scoring", "5.2", "Normal text scores <= 30", test_5_2)
    run_test("5: Risk Scoring", "5.3", "no_disruption category overrides score to 0", test_5_3)

def run_section_6():
    print("\nSection 6: Automation Pipeline")
    run_test("6: Pipeline", "6.1", "run_pipeline imports from app.py without error", test_6_1)
    run_test("6: Pipeline", "6.2", "get_unclassified() returns a list from database", test_6_2)
    run_test("6: Pipeline", "6.3", "update_article() successfully updates MongoDB fields", test_6_3)

def run_section_7():
    print("\nSection 7: Flask App Server and REST APIs")
    # Section 7 has complex subprocess handling, we run it and unpack
    res_7 = test_section_7()
    
    # Register results using the runner
    def run_sub_7(tid, name):
        status, msg = res_7.get(tid, ("FAIL", "Test failed to execute or initialize"))
        results.append({
            "section": "7: Flask App",
            "id": tid,
            "name": name,
            "status": status,
            "message": msg,
            "ms": 0
        })
        icon = {"PASS": "✓", "FAIL": "✗", "WARN": "⚠", "SKIP": "—"}
        color = {"PASS": "\033[92m", "FAIL": "\033[91m", "WARN": "\033[93m", "SKIP": "\033[90m"}
        reset = "\033[0m"
        c = color.get(status, "")
        i = icon.get(status, "?")
        print(f"  {c}[{i} {status}]{reset} {tid} {name} (0ms)"
              + (f" — {msg}" if status != "PASS" else ""))
              
    run_sub_7("7.1", "Flask app starts without crashing")
    run_sub_7("7.2", "GET /health returns 200 with status ok")
    run_sub_7("7.3", "GET /api/stats returns 200 with required keys")
    run_sub_7("7.4", "GET /api/articles returns 200 list")
    run_sub_7("7.5", "GET /api/run-logs returns 200 list")

def run_section_8():
    print("\nSection 8: Email Alert Digests")
    run_test("8: Email Alerts", "8.1", "Gmail SMTP connection and login succeeds", test_8_1)
    run_test("8: Email Alerts", "8.2", "build_email_html([]) runs and returns HTML structure", test_8_2)

def run_section_9():
    print("\nSection 9: Security Configuration")
    run_test("9: Security", "9.1", ".env file is listed in .gitignore", test_9_1)
    run_test("9: Security", "9.2", "ml/model.pkl is listed in .gitignore", test_9_2)
    run_test("9: Security", "9.3", ".env file is not tracked by Git", test_9_3)

# ==========================================
# REPORT GENERATOR
# ==========================================

def generate_html_report(results_list):
    passed = sum(1 for r in results_list if r["status"] == "PASS")
    failed = sum(1 for r in results_list if r["status"] == "FAIL")
    warned = sum(1 for r in results_list if r["status"] == "WARN")
    skipped = sum(1 for r in results_list if r["status"] == "SKIP")
    total = len(results_list)
    pass_percent = int((passed / total) * 100) if total > 0 else 0

    now_str = datetime.now().strftime("%d %b %Y, %I:%M %p")

    # Overall Status Banner Selection
    if failed > 0:
        banner_class = "banner-fail"
        banner_text = f"❌ {failed} TESTS FAILED — FIX BEFORE DEPLOYING"
    elif warned > 0:
        banner_class = "banner-warn"
        banner_text = f"⚠️ {warned} WARNINGS — REVIEW BEFORE DEPLOYING"
    else:
        banner_class = "banner-pass"
        banner_text = "✅ ALL TESTS PASSED — READY TO DEPLOY"

    # Group results by section for collapsibles
    sections = {}
    for r in results_list:
        sec = r["section"]
        if sec not in sections:
            sections[sec] = []
        sections[sec].append(r)

    # Troubleshooting guidelines cards generator
    fix_guide_html = ""
    if failed > 0:
        fix_guide_html += """
        <div class="fix-section">
            <h2>🔧 How to Fix Failures</h2>
            <div class="fix-grid">
        """
        
        fix_mapping = {
            "1.2": ("Requirements missing", "Run: <code class='code-cmd'>pip install -r requirements.txt</code> to install all missing dependencies."),
            "1.3": (".env missing", "Copy the template using: <code class='code-cmd'>cp .env.example .env</code> and add your actual API keys and credentials."),
            "1.4": ("Config variables missing", "Open your `.env` file and verify all key-value entries exist with valid values, then save."),
            "2.1": ("MongoDB connection failed", "Verify that your machine's IP (or 0.0.0.0/0) is whitelisted in MongoDB Atlas Network Security settings, and verify the MONGO_URI in your `.env` file is correct."),
            "3.1": ("Scraper returned 0 articles", "Check the `NEWS_API_KEY` configured in `.env`. NewsAPI keys expire or block requests if usage is exceeded. You can sign up for a new key at newsapi.org."),
            "4.4": ("Model pickle missing", "Run the model training command to generate the pickle: <code class='code-cmd'>python ml/train.py</code>."),
            "7.1": ("Flask app crashes on startup", "Run: <code class='code-cmd'>python app.py</code> in a separate terminal to view the trace error directly and fix any initialization crashes."),
            "8.1": ("Gmail SMTP login failed", "Google accounts require setting up 2-Step Verification and generating a 16-character App Password under your Account Security Settings. Do NOT use your primary Google account password.")
        }
        
        for r in results_list:
            if r["status"] == "FAIL":
                tid = r["id"]
                title, desc = fix_mapping.get(tid, ("Test Failure", "Check the failure message in the table row above and debug the source file code accordingly."))
                fix_guide_html += f"""
                <div class="fix-card">
                    <div class="fix-card-header">
                        <span class="fix-badge">ID {tid}</span>
                        <strong style="margin-left: 8px; color: #991B1B;">{r['name']}</strong>
                    </div>
                    <p style="margin: 8px 0 0 0; font-size: 13px; color: #4B5563; line-height: 1.4;">{title}: {desc}</p>
                </div>
                """
        fix_guide_html += "</div></div>"

    # Rendered HTML document
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Supply Chain Agent — Verification Report</title>
    <style>
        body {{
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif;
            background-color: #F8FAFC;
            color: #1E293B;
            margin: 0;
            padding: 24px;
        }}
        .container {{
            max-width: 900px;
            margin: 0 auto;
        }}
        header {{
            margin-bottom: 24px;
            text-align: center;
        }}
        h1 {{
            margin: 0;
            font-size: 28px;
            font-weight: 700;
            color: #0F172A;
        }}
        .generated-at {{
            font-size: 13px;
            color: #64748B;
            margin-top: 6px;
        }}
        
        /* Banner Styles */
        .banner {{
            padding: 16px;
            border-radius: 8px;
            text-align: center;
            font-weight: bold;
            font-size: 16px;
            margin-bottom: 24px;
        }}
        .banner-pass {{ background-color: #DCFCE7; color: #166534; border: 1px solid #166534; }}
        .banner-warn {{ background-color: #FEF3C7; color: #92400E; border: 1px solid #92400E; }}
        .banner-fail {{ background-color: #FEE2E2; color: #991B1B; border: 1px solid #991B1B; }}
        
        /* Stats Grid */
        .stats-grid {{
            display: grid;
            grid-template-columns: repeat(4, 1fr);
            gap: 16px;
            margin-bottom: 24px;
        }}
        .stat-card {{
            background: white;
            border: 1px solid #E2E8F0;
            border-radius: 8px;
            padding: 16px;
            text-align: center;
            box-shadow: 0 1px 3px rgba(0,0,0,0.05);
        }}
        .stat-card.blue {{ border-top: 4px solid #2563EB; }}
        .stat-card.green {{ border-top: 4px solid #166534; }}
        .stat-card.red {{ border-top: 4px solid #991B1B; }}
        .stat-card.amber {{ border-top: 4px solid #92400E; }}
        
        .stat-val {{ font-size: 28px; font-weight: bold; color: #0F172A; }}
        .stat-lbl {{ font-size: 11px; text-transform: uppercase; color: #64748B; margin-top: 4px; font-weight: bold; }}
        
        /* Progress Bar */
        .progress-container {{
            background-color: #E2E8F0;
            border-radius: 12px;
            height: 12px;
            width: 100%;
            margin-bottom: 24px;
            overflow: hidden;
        }}
        .progress-bar {{
            background-color: #166534;
            height: 100%;
            border-radius: 12px;
            transition: width 0.4s ease;
        }}
        
        /* Collapsibles Details */
        details {{
            background: white;
            border: 1px solid #E2E8F0;
            border-radius: 8px;
            margin-bottom: 16px;
            box-shadow: 0 1px 3px rgba(0,0,0,0.05);
            overflow: hidden;
        }}
        summary {{
            padding: 14px 20px;
            font-weight: 600;
            font-size: 15px;
            cursor: pointer;
            background-color: #1B3A6B;
            color: white;
            display: flex;
            justify-content: space-between;
            align-items: center;
            outline: none;
        }}
        summary::-webkit-details-marker {{
            display: none;
        }}
        summary::after {{
            content: "▼";
            font-size: 10px;
            margin-left: 8px;
            transition: transform 0.2s;
        }}
        details[open] summary::after {{
            content: "▲";
        }}
        
        /* Tables */
        table {{
            width: 100%;
            border-collapse: collapse;
        }}
        th {{
            background-color: #F1F5F9;
            color: #475569;
            padding: 10px 16px;
            text-align: left;
            font-size: 12px;
            font-weight: 600;
            border-bottom: 1px solid #E2E8F0;
        }}
        td {{
            padding: 12px 16px;
            border-bottom: 1px solid #F1F5F9;
            font-size: 13px;
        }}
        tr.row-fail {{ background-color: #FFF5F5; }}
        tr.row-warn {{ background-color: #FFFDF0; }}
        tr.row-skip {{ background-color: #FAFAFA; }}
        
        /* Badges */
        .badge {{
            display: inline-block;
            padding: 3px 8px;
            border-radius: 4px;
            font-size: 10px;
            font-weight: bold;
            text-align: center;
        }}
        .badge-pass {{ background-color: #166534; color: white; }}
        .badge-fail {{ background-color: #991B1B; color: white; }}
        .badge-warn {{ background-color: #D97706; color: white; }}
        .badge-skip {{ background-color: #6B7280; color: white; }}
        
        /* Fix guidelines */
        .fix-section {{
            background-color: white;
            border: 1px solid #E2E8F0;
            border-radius: 8px;
            padding: 20px;
            margin-top: 24px;
            box-shadow: 0 1px 3px rgba(0,0,0,0.05);
        }}
        .fix-section h2 {{ margin: 0 0 16px 0; font-size: 18px; color: #991B1B; }}
        .fix-grid {{
            display: grid;
            grid-template-columns: 1fr;
            gap: 12px;
        }}
        .fix-card {{
            border: 1px solid #FCA5A5;
            background-color: #FEF2F2;
            padding: 12px 16px;
            border-radius: 6px;
        }}
        .fix-badge {{
            background-color: #EF4444;
            color: white;
            padding: 2px 6px;
            border-radius: 4px;
            font-size: 10px;
            font-weight: bold;
        }}
        .code-cmd {{
            background-color: #E2E8F0;
            color: #1E293B;
            padding: 2px 6px;
            border-radius: 4px;
            font-family: monospace;
            font-weight: bold;
        }}
        
        /* Footer */
        footer {{
            margin-top: 40px;
            text-align: center;
            padding-bottom: 24px;
            font-size: 12px;
            color: #94A3B8;
        }}
        
        @media print {{
            body {{ background: white; color: black; padding: 0; }}
            .container {{ max-width: 100%; }}
            details {{ display: block !important; border: 1px solid #64748B; page-break-inside: avoid; }}
            details[open] summary::after {{ content: ""; }}
            summary {{ background-color: #F1F5F9; color: #0F172A; border-bottom: 1px solid #64748B; }}
            .fix-section {{ page-break-before: always; }}
        }}
    </style>
</head>
<body>
    <div class="container">
        <header>
            <h1>Supply Chain Agent — Verification Report</h1>
            <div class="generated-at">Verification run completed at {now_str}</div>
        </header>

        <div class="banner {banner_class}">
            {banner_text}
        </div>

        <div class="stats-grid">
            <div class="stat-card blue">
                <div class="stat-val">{total}</div>
                <div class="stat-lbl">Total Tests</div>
            </div>
            <div class="stat-card green">
                <div class="stat-val">{passed}</div>
                <div class="stat-lbl">Passed</div>
            </div>
            <div class="stat-card red">
                <div class="stat-val">{failed}</div>
                <div class="stat-lbl">Failed</div>
            </div>
            <div class="stat-card amber">
                <div class="stat-val">{warned}</div>
                <div class="stat-lbl">Warnings</div>
            </div>
        </div>

        <div class="progress-container" title="{pass_percent}% Passed">
            <div class="progress-bar" style="width: {pass_percent}%;"></div>
        </div>
"""

    # Section collapsibles
    for sec_name, sec_results in sections.items():
        sec_passed = sum(1 for r in sec_results if r["status"] == "PASS")
        sec_total = len(sec_results)
        
        html += f"""
        <details open>
            <summary>
                <span>{sec_name}</span>
                <span style="font-size: 12px; font-weight: 500;">{sec_passed}/{sec_total} passed</span>
            </summary>
            <table cellpadding="0" cellspacing="0">
                <thead>
                    <tr>
                        <th style="width: 80px;">Status</th>
                        <th style="width: 60px;">ID</th>
                        <th style="width: 300px;">Test Name</th>
                        <th>Message</th>
                        <th style="width: 80px; text-align: right;">Time</th>
                    </tr>
                </thead>
                <tbody>
        """
        for r in sec_results:
            row_class = ""
            if r["status"] == "FAIL":
                row_class = 'class="row-fail"'
            elif r["status"] == "WARN":
                row_class = 'class="row-warn"'
            elif r["status"] == "SKIP":
                row_class = 'class="row-skip"'
                
            badge_class = f"badge-{r['status'].lower()}"
            badge_text = {"PASS": "✓ PASS", "FAIL": "✗ FAIL", "WARN": "⚠ WARN", "SKIP": "— SKIP"}[r["status"]]
            
            html += f"""
                    <tr {row_class}>
                        <td><span class="badge {badge_class}">{badge_text}</span></td>
                        <td><strong>{r['id']}</strong></td>
                        <td>{r['name']}</td>
                        <td style="color: #4B5563;">{r['message']}</td>
                        <td style="text-align: right; color: #94A3B8;">{r['ms']}ms</td>
                    </tr>
            """
        html += """
                </tbody>
            </table>
        </details>
        """

    # Fix Guide and Footer
    html += fix_guide_html
    
    footer_deploy_text = "Ready for Part 6 deployment ✅" if failed == 0 else "❌ Fix failures before deploying"
    html += f"""
        <footer>
            <p style="font-weight: bold; color: #475569;">Supply Chain Disruption Intelligence Agent</p>
            <p>Verification completed at {now_str} &middot; <strong>{footer_deploy_text}</strong></p>
        </footer>
    </div>
</body>
</html>
"""
    return html

# ==========================================
# MAIN EXECUTION
# ==========================================

if __name__ == "__main__":
    print("\n" + "="*55)
    print("  Supply Chain Agent — Verification Suite")
    print("="*55 + "\n")
    
    # Run all sections
    run_section_1()
    run_section_2()
    run_section_3()
    run_section_4()
    run_section_5()
    run_section_6()
    run_section_7()
    run_section_8()
    run_section_9()
    
    # Generate HTML report
    html_report = generate_html_report(results)
    report_file = os.path.join(BASE_DIR, "verification_report.html")
    with open(report_file, "w") as f:
        f.write(html_report)
        
    # Print summary counts
    passed = sum(1 for r in results if r["status"] == "PASS")
    failed = sum(1 for r in results if r["status"] == "FAIL")
    warned = sum(1 for r in results if r["status"] == "WARN")
    total = len(results)
    
    print("\n" + "="*55)
    print(f"  Total:   {total} tests")
    print(f"  Passed:  {passed} ✓")
    print(f"  Failed:  {failed} ✗")
    print(f"  Warned:  {warned} ⚠")
    print("="*55)
    
    if failed == 0:
        print("\n  ✅ ALL CLEAR — Ready for deployment!")
    else:
        print(f"\n  ❌ {failed} failure(s) — Fix before deploying")
        
    print(f"\n  Report saved: verification_report.html")
    print("  Open it in your browser to see full details.\n")
    
    sys.exit(1 if failed > 0 else 0)
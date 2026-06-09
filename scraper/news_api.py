import os
import sys
import requests

# Ensure we can import config by adding parent directory to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config

def fetch_articles():
    """
    Fetches articles from NewsAPI v2/everything using supply chain disruption keywords.
    Handles API errors gracefully and returns a list of formatted article dicts.
    """
    if not config.NEWS_API_KEY:
        print("Warning: NEWS_API_KEY is not set.")
        return []

    url = "https://newsapi.org/v2/everything"
    query = '"supply chain" OR "port strike" OR "factory shutdown" OR "shipping delay" OR "commodity price"'
    
    headers = {
        "User-Agent": "SupplyChainAgent/1.0",
        "X-Api-Key": config.NEWS_API_KEY
    }
    
    params = {
        "q": query,
        "language": "en",
        "sortBy": "publishedAt"
    }

    articles_list = []
    
    try:
        response = requests.get(url, headers=headers, params=params, timeout=10)
        response.raise_for_status()
        data = response.json()
        
        if data.get("status") == "ok":
            for article in data.get("articles", []):
                # Ensure fields exist and handle body snippet (first 300 chars of description)
                description = article.get("description") or ""
                body_snippet = description[:300]
                
                source_name = "Unknown"
                if article.get("source") and isinstance(article["source"], dict):
                    source_name = article["source"].get("name") or "Unknown"

                articles_list.append({
                    "url": article.get("url"),
                    "title": article.get("title"),
                    "source": source_name,
                    "published_at": article.get("publishedAt"),
                    "body_snippet": body_snippet
                })
        else:
            print(f"NewsAPI error response: {data.get('message')}")
            
    except Exception as e:
        print(f"Error fetching articles: {e}")

    print(f"Fetched {len(articles_list)} articles")
    return articles_list

if __name__ == "__main__":
    articles = fetch_articles()
    print(f"Fetched {len(articles)} articles")
    for a in articles[:3]:
        print(a['title'])

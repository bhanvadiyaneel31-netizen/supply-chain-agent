import os
import sys
import pymongo
from pymongo import MongoClient

# Ensure we can import config by adding parent directory to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config

def get_db():
    """
    Connects to MongoDB Atlas using MONGO_URI from config.
    Returns the database instance.
    """
    if not config.MONGO_URI:
        raise ValueError("MONGO_URI is not set in environment or config.")
    
    client = MongoClient(config.MONGO_URI)
    try:
        # Attempts to get the default database specified in the connection string
        return client.get_default_database()
    except Exception:
        # Fallback to 'supply_chain_db' if none is specified in connection string
        return client["supply_chain_db"]

def article_exists(url):
    """
    Checks if an article with the given URL already exists in the database.
    Returns True if it exists, False otherwise.
    """
    if not url:
        return False
    db = get_db()
    return db.articles.find_one({"url": url}) is not None

def save_article(doc):
    """
    Inserts one article document into MongoDB.
    Skips insertion if the article URL already exists.
    Returns True if inserted, False if skipped.
    """
    url = doc.get("url")
    if not url:
        return False
    
    if article_exists(url):
        return False

    # Default classified status to False if not specified
    if "classified" not in doc:
        doc["classified"] = False

    db = get_db()
    db.articles.insert_one(doc)
    return True

def get_unclassified():
    """
    Returns all articles where classified=False as a list of dictionaries.
    """
    db = get_db()
    return list(db.articles.find({"classified": False}))

def update_article(url, update_dict):
    """
    Updates fields for the article matched by URL using the provided dictionary.
    """
    if not url:
        return None
    db = get_db()
    return db.articles.update_one({"url": url}, {"$set": update_dict})

if __name__ == "__main__":
    db = get_db()
    print("MongoDB connected:", db.name)

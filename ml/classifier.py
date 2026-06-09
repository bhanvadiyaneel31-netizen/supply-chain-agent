import os
import re
import joblib
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS

# Global cache for the loaded model to avoid reloading on every prediction
_model_cache = None

def clean_text(text):
    """
    Cleans text identically to the training preprocessing:
    converts to lowercase, removes punctuation, and removes English stopwords.
    """
    if not isinstance(text, str):
        return ""
    text = text.lower()
    text = re.sub(r'[^\w\s]', '', text)
    words = text.split()
    cleaned_words = [w for w in words if w not in ENGLISH_STOP_WORDS]
    return " ".join(cleaned_words)

def load_model():
    """
    Loads the serialized model and vectorizer dictionary from disk.
    Raises clear FileNotFoundError if the model doesn't exist.
    """
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    model_path = os.path.join(base_dir, "ml", "model.pkl")
    
    if not os.path.exists(model_path):
        raise FileNotFoundError(
            f"Model file not found at '{model_path}'. "
            "Please run 'python ml/train.py' first to train and save the model."
        )
    
    return joblib.load(model_path)

def get_model():
    """
    Helper function to retrieve cached model or load it if not already cached.
    """
    global _model_cache
    if _model_cache is None:
        _model_cache = load_model()
    return _model_cache

def classify_article(text):
    """
    Standardizes and cleans text, vectorizes it, and returns the predicted
    category, prediction confidence, and the raw probability scores for all classes.
    """
    model_dict = get_model()
    vectorizer = model_dict["vectorizer"]
    model = model_dict["model"]

    # Preprocess text
    cleaned = clean_text(text)
    
    # Transform text to TF-IDF features
    vec = vectorizer.transform([cleaned])
    
    # Get probability distributions
    probabilities = model.predict_proba(vec)[0]
    classes = model.classes_
    
    # Construct score mapping
    all_scores = {cls: float(prob) for cls, prob in zip(classes, probabilities)}
    
    # Identify predicted class and confidence
    max_idx = probabilities.argmax()
    category = classes[max_idx]
    confidence = float(probabilities[max_idx])
    
    return {
        "category": category,
        "confidence": confidence,
        "all_scores": all_scores
    }

def score_article(category, confidence, text):
    """
    Computes a supply chain disruption risk score between 0 and 100 based on
    prediction category, confidence, geography indicators, and severity keywords.
    """
    base_score = confidence * 60
    text_lower = text.lower()

    # Geography score mapping
    india_asia_words = ["india", "gujarat", "mumbai", "chennai",
                        "delhi", "china", "asia", "taiwan", "japan",
                        "bangladesh", "vietnam", "korea"]
    global_words = ["global", "worldwide", "international",
                    "suez", "panama", "strait", "atlantic", "pacific"]

    if any(word in text_lower for word in india_asia_words):
        geography_score = 20
    elif any(word in text_lower for word in global_words):
        geography_score = 15
    else:
        geography_score = 5

    # Severity score mapping
    high_severity = ["shutdown", "halt", "strike", "closure",
                     "ban", "blockage", "collapse", "explosion"]
    med_severity = ["delay", "disruption", "affected",
                    "impacted", "shortage", "rise", "spike"]

    if any(word in text_lower for word in high_severity):
        severity_score = 20
    elif any(word in text_lower for word in med_severity):
        severity_score = 10
    else:
        severity_score = 0

    # Category penalty
    if category == "no_disruption":
        final_score = 0
    else:
        final_score = int(base_score + geography_score + severity_score)
        final_score = min(100, max(0, final_score))

    return final_score

if __name__ == "__main__":
    # Test classify
    test_text = """Major port strike begins at Mumbai port as 
    dockworkers halt all container operations indefinitely"""
    result = classify_article(test_text)
    print("Category:", result["category"])
    print("Confidence:", result["confidence"])
    
    # Test risk score
    score = score_article(
        result["category"], 
        result["confidence"], 
        test_text
    )
    print("Risk Score:", score)

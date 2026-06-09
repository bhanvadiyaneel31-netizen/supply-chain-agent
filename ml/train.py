import os
import re
import pandas as pd
import joblib
from sklearn.model_selection import train_test_split
from sklearn.feature_extraction.text import TfidfVectorizer, ENGLISH_STOP_WORDS
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report, accuracy_score, confusion_matrix

def clean_text(text):
    """
    Cleans text by converting to lowercase, removing punctuation,
    and removing English stopwords.
    """
    if not isinstance(text, str):
        return ""
    # Lowercase
    text = text.lower()
    # Remove punctuation using re
    text = re.sub(r'[^\w\s]', '', text)
    # Remove English stopwords
    words = text.split()
    cleaned_words = [w for w in words if w not in ENGLISH_STOP_WORDS]
    return " ".join(cleaned_words)

def train_and_save():
    # Resolve file paths dynamically based on script location
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    csv_path = os.path.join(base_dir, "data", "training_data.csv")
    model_path = os.path.join(base_dir, "ml", "model.pkl")

    # Step 1 — Load data
    print("Loading training data...")
    df = pd.read_csv(csv_path)
    df = df.dropna(subset=["text", "label"])
    
    print("\nClass distribution:")
    distribution = df["label"].value_counts()
    for category, count in distribution.items():
        print(f"  {category}: {count}")

    # Step 2 — Preprocess text
    df["clean_text"] = df["text"].apply(clean_text)

    # Step 3 — Split
    X = df["clean_text"]
    y = df["label"]
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )

    # Step 4 — Vectorize
    tfidf = TfidfVectorizer(max_features=5000, ngram_range=(1, 2))
    X_train_vec = tfidf.fit_transform(X_train)
    X_test_vec = tfidf.transform(X_test)

    # Step 5 — Train
    try:
        lr = LogisticRegression(
            max_iter=1000, C=1.0, solver='lbfgs',
            multi_class='multinomial', random_state=42
        )
    except TypeError:
        # For newer scikit-learn versions where multi_class has been removed
        lr = LogisticRegression(
            max_iter=1000, C=1.0, solver='lbfgs',
            random_state=42
        )
    lr.fit(X_train_vec, y_train)

    # Step 6 — Evaluate
    y_pred = lr.predict(X_test_vec)
    print("\nClassification Report:")
    print(classification_report(y_test, y_pred))
    
    print(f"Overall Accuracy: {accuracy_score(y_test, y_pred):.4f}")
    
    print("\nConfusion Matrix:")
    print(confusion_matrix(y_test, y_pred))

    # Step 7 — Save model
    joblib.dump({"vectorizer": tfidf, "model": lr}, model_path)
    print(f"\nModel saved to {model_path}")

if __name__ == "__main__":
    train_and_save()

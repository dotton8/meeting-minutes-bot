"""Part C: Azure AI Language analysis (key phrases, entities, sentiment with sentences)."""
import os

from azure.ai.textanalytics import TextAnalyticsApiVersion, TextAnalyticsClient
from azure.core.credentials import AzureKeyCredential

MAX_CHARS = 5120  # per-document limit for synchronous Language calls

_clients = {}


def _get_client(api_version=None) -> TextAnalyticsClient:
    key = api_version or "default"
    if key not in _clients:
        kwargs = {"api_version": api_version} if api_version else {}
        _clients[key] = TextAnalyticsClient(
            endpoint=os.environ["AZURE_LANGUAGE_ENDPOINT"],
            credential=AzureKeyCredential(os.environ["AZURE_LANGUAGE_KEY"]),
            **kwargs,
        )
    return _clients[key]


def analyze_text(text: str) -> dict:
    """Run key phrase extraction, NER and sentiment on one transcript."""
    if not text or not text.strip():
        raise ValueError("Text is empty.")
    doc = [text[:MAX_CHARS]]
    client = _get_client()

    kp = client.extract_key_phrases(doc)[0]
    # Since Dec 3, 2026 the 2022+/2023+ Language API rejects EntityRecognition on this F0
    # resource ("Please use the regional endpoint or create a custom domain"), while key
    # phrases and sentiment still work. The older v3.1 route returns the same entities.
    ner = _get_client(TextAnalyticsApiVersion.V3_1).recognize_entities(doc)[0]
    sent = client.analyze_sentiment(doc)[0]
    for result in (kp, ner, sent):
        if result.is_error:
            raise RuntimeError(f"Language API error: {result.error.code} {result.error.message}")

    return {
        "key_phrases": list(kp.key_phrases),
        "entities": [
            {
                "text": e.text,
                "category": e.category,
                "subcategory": e.subcategory,
                "offset": e.offset,
                "length": e.length,
                "confidence": round(e.confidence_score, 3),
            }
            for e in ner.entities
        ],
        "sentiment": {
            "label": sent.sentiment,
            "scores": {
                "positive": round(sent.confidence_scores.positive, 3),
                "neutral": round(sent.confidence_scores.neutral, 3),
                "negative": round(sent.confidence_scores.negative, 3),
            },
        },
        # Sentence boundaries come back with sentiment; minutes.py uses them.
        "sentences": [
            {"text": s.text, "offset": s.offset, "length": s.length, "sentiment": s.sentiment}
            for s in sent.sentences
        ],
        "truncated": len(text) > MAX_CHARS,
    }

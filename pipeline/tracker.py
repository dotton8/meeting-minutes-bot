"""Track 1: action items that carry across meetings (Azure Cosmos DB, free tier).

Every action item is stored as "open". When a new meeting is processed:
  1. close  - an open item is marked "done" when a completion sentence in the new meeting
              ("Jake finished the slide deck") names the same owner and shares a content word
              with the task ("slide", "deck")
  2. flag   - open items whose due date is before the new meeting's date are "overdue"
  3. store  - the new meeting and its action items are saved
The result ("carried_over") lists every item from earlier meetings that was closed or is still open.
"""
import os
import re
import uuid
from datetime import datetime, timezone

STOPWORDS = {
    "the", "a", "an", "to", "for", "of", "and", "or", "on", "in", "by", "with", "about", "from",
    "this", "that", "it", "its", "is", "are", "was", "be", "will", "can", "you", "your", "we",
    "our", "i", "my", "me", "already", "finished", "completed", "done", "sent", "updated",
    "wrapped", "up", "submitted", "delivered", "shipped", "over", "out", "has", "have", "just",
}


def content_words(text: str) -> set:
    return {w for w in re.findall(r"[a-z]+", (text or "").lower())
            if w not in STOPWORDS and len(w) > 2}


class MemoryStore:
    """In-process store for tests and local runs without Cosmos DB."""

    def __init__(self):
        self.meetings, self.items = {}, {}

    def open_items(self, team):
        return [dict(i) for i in self.items.values() if i["team"] == team and i["status"] == "open"]

    def all_items(self, team):
        return [dict(i) for i in self.items.values() if i["team"] == team]

    def meeting_items(self, team, meeting_id):
        return [dict(i) for i in self.items.values()
                if i["team"] == team and i["meeting_id"] == meeting_id]

    def save_item(self, item):
        self.items[item["id"]] = dict(item)

    def save_meeting(self, meeting):
        self.meetings[meeting["id"]] = dict(meeting)


class CosmosStore:
    """Two containers in one shared-throughput database, both partitioned by /team."""

    def __init__(self, endpoint, key, database="minutes"):
        from azure.cosmos import CosmosClient, PartitionKey
        client = CosmosClient(endpoint, credential=key)
        db = client.create_database_if_not_exists(database, offer_throughput=400)
        self.meetings = db.create_container_if_not_exists("meetings", PartitionKey("/team"))
        self.items = db.create_container_if_not_exists("action_items", PartitionKey("/team"))

    def _query(self, query, team, **params):
        parameters = [{"name": "@team", "value": team}] + [
            {"name": f"@{k}", "value": v} for k, v in params.items()]
        return [self._clean(d) for d in self.items.query_items(
            query, parameters=parameters, partition_key=team)]

    @staticmethod
    def _clean(doc):
        return {k: v for k, v in doc.items() if not k.startswith("_")}

    def open_items(self, team):
        return self._query("SELECT * FROM c WHERE c.team = @team AND c.status = 'open'", team)

    def all_items(self, team):
        return self._query("SELECT * FROM c WHERE c.team = @team", team)

    def meeting_items(self, team, meeting_id):
        return self._query("SELECT * FROM c WHERE c.team = @team AND c.meeting_id = @mid",
                           team, mid=meeting_id)

    def save_item(self, item):
        self.items.upsert_item(item)

    def save_meeting(self, meeting):
        self.meetings.upsert_item(meeting)


_store = None


def get_store():
    """Cosmos DB when COSMOS_ENDPOINT/COSMOS_KEY are set, otherwise None (feature off)."""
    global _store
    if _store is None and os.environ.get("COSMOS_ENDPOINT") and os.environ.get("COSMOS_KEY"):
        _store = CosmosStore(os.environ["COSMOS_ENDPOINT"], os.environ["COSMOS_KEY"])
    return _store


def _matches(item, completion):
    owner = (completion.get("owner") or "").lower()
    if owner and owner != item["owner"].lower():
        return False
    return bool(content_words(completion["sentence"]) & content_words(item["task"]))


def reconcile(store, meeting_id, meeting_date, minutes, transcript, team="default"):
    """Close, flag and store. Returns the carried_over list and counts for telemetry."""
    today = meeting_date.date().isoformat()
    carried, closed = [], 0

    for item in store.open_items(team):
        done_by = next((c for c in minutes["completions"] if _matches(item, c)), None)
        if done_by:
            item.update(status="done", closed_in=meeting_id, closed_by=done_by["sentence"])
            store.save_item(item)
            closed += 1
            label = "done"
        else:
            label = "overdue" if item.get("due_date") and item["due_date"] < today else "open"
        carried.append({"task": item["task"], "owner": item["owner"], "due_date": item.get("due_date"),
                        "status": label, "from_meeting_date": item["meeting_date"]})

    for new in minutes["action_items"]:
        store.save_item({
            "id": uuid.uuid4().hex, "team": team, "meeting_id": meeting_id, "meeting_date": today,
            "task": new["task"], "owner": new["owner"], "due_date": new.get("due_date"),
            "status": "open", "source_sentence": new["source_sentence"],
        })
    store.save_meeting({
        "id": meeting_id, "team": team, "meeting_date": today, "transcript": transcript,
        "decisions": minutes["decisions"], "action_item_count": len(minutes["action_items"]),
        "saved_at": datetime.now(timezone.utc).isoformat(),
    })

    order = {"overdue": 0, "open": 1, "done": 2}
    carried.sort(key=lambda c: (order[c["status"]], c.get("due_date") or ""))
    return carried, {
        "items_closed": closed,
        "items_overdue": sum(c["status"] == "overdue" for c in carried),
        "items_still_open": sum(c["status"] != "done" for c in carried),
    }

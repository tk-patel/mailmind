# How to Test Phase 4: Vector Embeddings

## Quick Start Testing

### 1. Check Available Commands
```bash
source .venv/bin/activate
mailmind --help
```
You should see the new `embed` command listed.

### 2. View Embed Command Options
```bash
mailmind embed --help
```

### 3. Test Batch Embedding
```bash
# Embed 5 emails (make sure you have classified emails first)
mailmind embed --limit 5 --provider lmstudio

# Embed all remaining emails
mailmind embed --all --provider lmstudio

# Try again - should show "No emails need embedding"
mailmind embed --all --provider lmstudio
```

### 4. Test Automatic Embedding During Classification
```bash
# Classify will now automatically generate embeddings
mailmind classify --limit 3 --provider lmstudio

# The embeddings are created during classification - no need to run embed separately
```

### 5. Verify Vector Store (Python)
```bash
python -c "
from mailmind.core.config import get_settings
from mailmind.services.vector.store import VectorStore

settings = get_settings()
store = VectorStore(settings.vector.path)
print(f'Total embeddings in ChromaDB: {store.count()}')
"
```

### 6. Test Semantic Search (Python)
```bash
python << 'EOF'
from mailmind.core.config import get_settings
from mailmind.services.ai.embedder import embed_text
from mailmind.services.ai.provider import get_provider
from mailmind.services.vector.store import VectorStore

# Initialize
settings = get_settings()
provider = get_provider(settings.ai, override_provider="lmstudio")
vector_store = VectorStore(settings.vector.path)

# Search for promotional emails
query = "promotional deals and discounts"
query_embedding = embed_text(query, provider)
results = vector_store.search(query_embedding, n_results=5)

print(f"\nQuery: '{query}'")
print(f"Found {len(results)} results:\n")

for i, result in enumerate(results, 1):
    print(f"{i}. Email ID: {result.email_id}")
    print(f"   From: {result.sender_email}")
    print(f"   Category: {result.category}")
    print(f"   Label: {result.importance_label}")
    print(f"   Distance: {result.distance:.4f}\n")
EOF
```

### 7. Test with Different Queries
Try semantic search with different queries:

```python
python << 'EOF'
from mailmind.core.config import get_settings
from mailmind.services.ai.embedder import embed_text
from mailmind.services.ai.provider import get_provider
from mailmind.services.vector.store import VectorStore

settings = get_settings()
provider = get_provider(settings.ai, override_provider="lmstudio")
vector_store = VectorStore(settings.vector.path)

# Try different queries
queries = [
    "social media notifications",
    "financial statements and receipts",
    "marketing campaigns",
    "password reset and security"
]

for query in queries:
    query_embedding = embed_text(query, provider)
    results = vector_store.search(query_embedding, n_results=3)
    
    print(f"\n{'='*60}")
    print(f"Query: '{query}'")
    print(f"{'='*60}")
    
    for i, result in enumerate(results, 1):
        print(f"{i}. Email {result.email_id}: {result.sender_email} ({result.category})")
EOF
```

### 8. Test Filtered Search (Python)
```python
python << 'EOF'
from mailmind.core.config import get_settings
from mailmind.services.ai.embedder import embed_text
from mailmind.services.ai.provider import get_provider
from mailmind.services.vector.store import VectorStore

settings = get_settings()
provider = get_provider(settings.ai, override_provider="lmstudio")
vector_store = VectorStore(settings.vector.path)

# Search with metadata filters
query = "important updates"
query_embedding = embed_text(query, provider)

# Only search promotional emails
results = vector_store.search(
    query_embedding,
    n_results=5,
    filters={"category": "promotional"}
)

print(f"Query: '{query}' (filtered to promotional emails)")
print(f"Found {len(results)} results\n")
for result in results:
    print(f"- Email {result.email_id}: {result.sender_email}")
EOF
```

### 9. Verify Database Integration
```bash
python -c "
from mailmind.core.database import get_session
from mailmind.models.email import EmailAIMetadata
from sqlalchemy import select, func

with get_session() as db:
    total = db.scalar(select(func.count(EmailAIMetadata.id)))
    with_embeddings = db.scalar(
        select(func.count(EmailAIMetadata.id))
        .where(EmailAIMetadata.embedding_id.is_not(None))
    )
    
    print(f'Total classified emails: {total}')
    print(f'Emails with embeddings: {with_embeddings}')
    print(f'Coverage: {with_embeddings/total*100:.1f}%' if total > 0 else 'N/A')
"
```

### 10. Test ChromaDB Persistence
```bash
# Create embeddings
mailmind embed --limit 5 --provider lmstudio

# Check count
python -c "
from mailmind.services.vector.store import VectorStore
from mailmind.core.config import get_settings
store = VectorStore(get_settings().vector.path)
print(f'Before restart: {store.count()} embeddings')
"

# Simulate restart by creating new VectorStore instance
python -c "
from mailmind.services.vector.store import VectorStore
from mailmind.core.config import get_settings
store = VectorStore(get_settings().vector.path)
print(f'After restart: {store.count()} embeddings')
"

# Should show the same count - proves persistence works
```

---

## Expected Results

### Successful Test Output

**Embedding:**
```
Provider: lmstudio  Vector Store: /Users/you/.mailmind/chroma_db
Found 20 emails to embed.
  Embedding… ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ 20/20 0:00:04

✓ Successfully embedded 20 emails
Total embeddings in store: 20
```

**Search Results:**
```
Query: 'promotional deals and discounts'
Found 5 results:

1. Email ID: 3
   From: cineplex@campaigns.cineplex.com
   Category: promotional
   Distance: 0.4015

2. Email ID: 7
   From: no-reply@mail.instagram.com
   Category: promotional
   Distance: 0.4159
```

**Distance Interpretation:**
- 0.0 - 0.3: Very similar/highly relevant
- 0.3 - 0.5: Somewhat similar/moderately relevant
- 0.5 - 0.7: Loosely related
- 0.7+: Not very related

---

## Common Issues

### Issue: "No emails need embedding"
**Cause:** All classified emails already have embeddings.
**Solution:** 
- Classify new emails first: `mailmind fetch --limit 10 && mailmind classify --all`
- Or use `--reclassify` to force re-embedding

### Issue: ChromaDB shows 0 embeddings
**Cause:** This was fixed in Phase 4 (switched to PersistentClient)
**Solution:** Re-run embed command, embeddings will now persist

### Issue: Database permission errors
**Cause:** Sandbox restrictions when running in IDE
**Solution:** The commands should work normally from terminal. In IDE, may need full permissions.

### Issue: Embedding generation is slow
**Cause:** Local models can be slower than cloud APIs
**Solution:** 
- Use `--limit` to test with fewer emails
- Or switch to OpenAI for faster embedding: `--provider openai`

---

## What to Look For

✅ **Success Indicators:**
1. `mailmind embed --all` eventually shows "No emails need embedding"
2. ChromaDB count matches number of classified emails
3. All `EmailAIMetadata` rows have non-null `embedding_id`
4. Search returns relevant results with low distance scores
5. Embeddings persist across Python interpreter restarts

❌ **Failure Indicators:**
1. ChromaDB count is 0 after embedding
2. Search returns no results
3. `embedding_id` is NULL in database
4. Errors during embedding generation

---

## Next Steps

After verifying Phase 4 works:
1. Keep all emails embedded for Phase 7
2. Try different search queries to understand semantic similarity
3. Experiment with metadata filters
4. Phase 7 will build the AI agent that uses these embeddings to answer questions about your emails

**Phase 5 (Rules Engine) doesn't use embeddings**, so you're good to proceed!

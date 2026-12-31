Hybrid is used over just vector-only search becacuse hybrid covers a weakness of embeddings,
mainly exact identifiers.

Permissions live in the database because we don't want the LLM to be able to see
any data it's not supposed to be able to see, this limits the room for error. The database
has row-level security, so the database refuses the rows even if the filter has a bug.



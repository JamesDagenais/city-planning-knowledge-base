# Chunking and Embeddings
Embeddings are when you take a piece of text and turn it into a vector. This vector
represents the information, and you can use it to compare it to other vectors to
see how similar the information is, key point being that this compares meaning and
not just how similar the text is in terms of characters.

For example in our setback example we searched "how far from the property line"
and the top result was the document containing setbacks. This is because that search
relates closely to the meaning of the planning term "setback", even though it didn't
contain the term explicitly.

But the entire documents aren't embedded, they are first chunked into different
chunks, each about 200 tokens worth. Chunks also contain breadcrumbs which allow
them to make sense on their own, for example in the setbacks test, the chunk has
the chapter and title at the top of the chunk from which the relevant passage came.

The important reason to chunk in the first place is that it splits up a whole 
document which can mix many topics into one vector, which is then not so useful
since the meaning is so loose. So chunking means each chunk contains a much narrower
piece of meaning, which makes it more useful to use when trying to find matches.

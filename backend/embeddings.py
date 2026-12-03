from sentence_transformers import SentenceTransformer


class EmbeddingService:
    def __init__(self, model_name):
        self.model_name = model_name
        self.model = SentenceTransformer(model_name)
        if hasattr(self.model, "get_embedding_dimension"):
            self.dimension = self.model.get_embedding_dimension()
        else:
            self.dimension = self.model.get_sentence_embedding_dimension()

    def encode(self, texts, normalize_embeddings=False):
        if isinstance(texts, str):
            texts = [texts]
        if not texts:
            return []
        vectors = self.model.encode(texts, convert_to_numpy=True, normalize_embeddings=normalize_embeddings)
        return vectors.astype("float32")
